"""Transactional operational sales service: drafts, price snapshots, stock issue, receipt, and Gold publish."""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import io
import json
import math
import os
from pathlib import Path
import secrets
from typing import Callable, Iterable, Sequence
import unicodedata

from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.business_time import vietnam_date
from app.core.config import Settings
from app.core.errors import (
    InsufficientStockError,
    InvalidOperationalSaleError,
    LocationAccessDeniedError,
    OperationalSaleConflictError,
    OperationalSaleNotFoundError,
    SaleBackdateNotAllowedError,
)
from app.data_pipeline.config import PipelinePaths
from app.data_pipeline.gold_manifest import resolve_safe_lakehouse_path
from app.data_pipeline.schemas import LineageRecord
from app.modules.audit.redaction import sanitize_audit_text
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.pack_photos import PhotoStatus
from app.modules.commerce.reservation_service import (
    compute_online_sellable_qty_map,
)
from app.modules.commerce.search_utils import invalidate_catalog_cache
from app.modules.finance.cost_snapshots import add_sale_line_cost_snapshot_in_tx
from app.modules.inventory.lot_flow import lot_stock_map, sellable_units
from app.modules.inventory.models import StockBalance
from app.modules.inventory.service import (
    _append_ledger_and_apply_balance,
    _ensure_and_lock_balances,
    _sync_legacy_projections_for_products_in_tx,
    has_applied_cutover,
)
from app.modules.inventory.valuation import value_sale
from app.modules.jobs.policy import enforce_and_advance_watermark
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import (
    OrgChannelLocationMapping,
    OrgLocation,
    OrganizationProfile,
)
from app.modules.organization.service import ensure_org_baseline_for_namespace
from app.modules.products.models import Product, ProductVariant
from app.modules.products.pricing import is_sold_in_base_unit, load_price_book, missing_price_message
from app.modules.products.profitability import hide_cost_without_permission
from app.modules.products.repository import (
    load_primary_media_by_product,
    resolve_effective_price,
    resolve_product_by_identifier,
)
from app.modules.products.schemas import format_decimal_amount
from app.modules.sales.models import (
    OperationalSaleCollection,
    OperationalSaleEvent,
    OperationalSaleLine,
    OperationalSaleOrder,
    SalesImportBatch,
    SalesImportJob,
    SalesOrder,
    SalesOrderItem,
)
from app.modules.sales.operational_schemas import (
    CancelOperationalSaleRequest,
    ConfirmOperationalSaleRequest,
    CreateOperationalSaleRequest,
    OperationalCatalogProductOption,
    OperationalPublishStatus,
    OperationalSaleEventView,
    OperationalSaleLineInput,
    OperationalSaleLineView,
    OperationalSaleOrderDetail,
    OperationalSaleOrderListResponse,
    OperationalSaleOrderSummaryItem,
    OperationalSaleQuoteResponse,
    OperationalSaleReceiptResponse,
    OperationalSalesWorkspaceResponse,
    OperationalStoreOption,
    OperationalVariantOption,
    QuoteOperationalSaleRequest,
    SaleCollectionView,
    UpdateOperationalSaleRequest,
)
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.sales.publication import queue_publication_in_tx
from app.modules.sales.sale_money import OWED, PAYMENT_STATUS_NOW, SaleMoney, read_sale_money
from app.modules.sales.schemas import format_decimal_vnd

POLICY_NOTE_VI = (
    "Đơn bán mới lưu nháp chưa trừ tồn kho; khi xác nhận chốt đơn mới xuất kho đồng bộ theo số dư sổ kho và xếp hàng cập nhật báo cáo. "
    "Nhập tệp CSV/Excel lịch sử được tách riêng và không tự động xuất lại tồn kho."
)
PAYMENT_DISCLAIMER_VI = (
    "Ghi nhận phương thức và trạng thái thu tiền thủ công tại quầy; "
    "hệ thống không tự động gọi giao dịch ngân hàng hoặc cổng thanh toán trực tuyến."
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _gen_sale_code(now: datetime) -> str:
    return f"HDB-{vietnam_date(now):%Y%m%d}-{secrets.token_hex(3).upper()}"


def _round_vnd_int(val: Decimal) -> Decimal:
    return val.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _format_pct_or_dec(val: Decimal) -> str:
    return format_decimal_amount(val) or "0"


def _atomic_write_bytes(target: Path, payload: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = target.with_name(f".{target.name}.{secrets.token_hex(4)}.tmp")
    with tmp_path.open("wb") as handle:
        handle.write(payload)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(tmp_path, target)


def _resolve_scope(
    session: Session,
    *,
    current_user: AuthUserPublic,
    source_namespace: str,
) -> UserLocationScope:
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=source_namespace,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
        raise LocationAccessDeniedError()
    return scope


def _resolve_store_location(
    session: Session,
    *,
    source_namespace: str,
    location_public_id: str,
    scope: UserLocationScope,
) -> OrgLocation:
    cleaned = location_public_id.strip()
    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.public_id == cleaned,
        )
    )
    if loc is None:
        raise InvalidOperationalSaleError("Không tìm thấy cửa hàng hoặc điểm bán đã chọn.")
    if loc.is_system_unknown:
        raise InvalidOperationalSaleError(
            "Không thể lập đơn bán mới trên nhóm đơn vị chưa xác định (UNKNOWN); vui lòng chọn cửa hàng cụ thể."
        )
    if loc.status != "ACTIVE":
        raise InvalidOperationalSaleError("Cửa hàng đã chọn hiện không ở trạng thái hoạt động.")
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)
    return loc


def _resolve_or_ensure_store_sales_channel(
    session: Session,
    *,
    source_namespace: str,
    loc: OrgLocation,
    actor_user_id: int | None,
    persist_mapping: bool,
) -> str:
    """Resolve a deterministic VERIFIED sales channel for an operational store without hijacking unmapped legacy channels."""
    verified_existing = session.scalar(
        select(OrgChannelLocationMapping)
        .where(
            OrgChannelLocationMapping.source_namespace == source_namespace,
            OrgChannelLocationMapping.location_id == loc.id,
            OrgChannelLocationMapping.mapping_status == "VERIFIED",
        )
        .order_by(OrgChannelLocationMapping.id.asc())
        .limit(1)
    )
    if verified_existing is not None:
        return verified_existing.legacy_channel

    candidate_primary = loc.location_name.strip()
    collision = session.scalar(
        select(OrgChannelLocationMapping).where(
            OrgChannelLocationMapping.source_namespace == source_namespace,
            OrgChannelLocationMapping.legacy_channel == candidate_primary,
        )
    )
    if collision is None:
        chosen_channel = candidate_primary
    else:
        chosen_channel = f"Quầy {loc.location_name.strip()} ({loc.location_code})"[:120]

    if persist_mapping:
        existing_chosen = session.scalar(
            select(OrgChannelLocationMapping).where(
                OrgChannelLocationMapping.source_namespace == source_namespace,
                OrgChannelLocationMapping.legacy_channel == chosen_channel,
            )
        )
        if existing_chosen is None:
            session.add(
                OrgChannelLocationMapping(
                    public_id=f"map_{secrets.token_hex(8)}",
                    source_namespace=source_namespace,
                    legacy_channel=chosen_channel,
                    location_id=loc.id,
                    mapping_status="VERIFIED",
                    confidence_basis="OPERATIONAL_POS_DIRECT_STORE",
                    notes=f"Ánh xạ trực tiếp từ đơn bán vận hành tại {loc.location_name}",
                    updated_by_user_id=actor_user_id,
                )
            )
            session.flush()
        elif existing_chosen.location_id == loc.id and existing_chosen.mapping_status != "VERIFIED":
            existing_chosen.mapping_status = "VERIFIED"
            existing_chosen.confidence_basis = "OPERATIONAL_POS_DIRECT_STORE"
            existing_chosen.updated_by_user_id = actor_user_id
            session.flush()
    return chosen_channel


def _resolve_active_snapshot_id(settings: Settings, source_namespace: str) -> str | None:
    paths = PipelinePaths.from_settings(settings)
    if not paths.published_gold_manifest_path.is_file():
        return None
    try:
        manifest = LineageRecord.model_validate_json(
            paths.published_gold_manifest_path.read_text(encoding="utf-8")
        )
        if manifest.source_namespace and manifest.source_namespace != source_namespace:
            return None
        return manifest.snapshot_id or manifest.gold_run_id
    except Exception:  # noqa: BLE001
        return None


def _resolve_user_names(session: Session, user_ids: Iterable[int | None]) -> dict[int, str]:
    clean_ids = sorted({uid for uid in user_ids if uid is not None})
    if not clean_ids:
        return {}
    rows = session.scalars(select(AuthUser).where(AuthUser.id.in_(clean_ids))).all()
    return {u.id: u.display_name for u in rows}


@dataclass(frozen=True)
class _ComputedSaleLine:
    line_number: int
    product: Product
    variant: ProductVariant | None
    external_product_id_snapshot: str
    product_name_snapshot: str
    category_name_snapshot: str
    variant_sku_snapshot: str | None
    selling_unit_snapshot: str
    base_stock_unit_snapshot: str
    unit_conversion_factor_snapshot: int
    price_source_snapshot: str
    applied_price_list_name_snapshot: str | None
    catalog_unit_price_snapshot: Decimal | None
    unit_price_snapshot: Decimal
    quantity_sold: int
    issued_base_qty: int
    current_sellable_base_qty: int
    line_subtotal_amount: Decimal
    line_discount_type: str
    line_discount_value: Decimal
    line_discount_amount: Decimal
    allocated_order_discount_amount: Decimal
    line_net_revenue_amount: Decimal
    line_tax_amount: Decimal
    line_grand_total_amount: Decimal
    note: str | None


@dataclass(frozen=True)
class _ComputedSaleTotals:
    location: OrgLocation
    sales_channel_snapshot: str
    customer_display_label: str
    lines: list[_ComputedSaleLine]
    total_items_count: int
    total_quantity_sold: int
    total_issued_base_qty: int
    subtotal_amount: Decimal
    line_discount_total_amount: Decimal
    order_discount_amount: Decimal
    total_discount_amount: Decimal
    net_revenue_amount: Decimal
    tax_amount: Decimal
    grand_total_amount: Decimal
    cash_received_amount: Decimal | None
    change_due_amount: Decimal | None
    all_stock_sufficient: bool


# What staff may take off a counter sale: every line discount and the order discount together.
STAFF_DISCOUNT_PCT = Decimal("10")


def _user_can_override_pos_price(current_user: AuthUserPublic | None) -> bool:
    if current_user is None:
        return True
    if current_user.is_admin or current_user.role in ("admin", "manager", "branch_manager"):
        return True
    return "products:write" in (current_user.permissions or [])


def _user_can_backdate_sale(current_user: AuthUserPublic) -> bool:
    """Whoever may load past sales into the books may also date a counter sale in the past (managers and admins)."""
    return "sales:import" in current_user.permissions


def _check_sale_date(sale_date: date, *, now: datetime, reason: str | None, current_user: AuthUserPublic) -> str | None:
    """Refuse a day the sale may not carry; returns the reason to record when the sale is backdated."""
    today = vietnam_date(now)
    if sale_date > today:
        raise InvalidOperationalSaleError(
            "Không thể xác nhận đơn cho ngày trong tương lai.", error_code="SALE_DATE_IN_FUTURE"
        )
    if sale_date == today:
        return None
    if not _user_can_backdate_sale(current_user):
        raise SaleBackdateNotAllowedError()
    if not reason:
        raise InvalidOperationalSaleError("Vui lòng nhập lý do ghi lùi ngày.", error_code="BACKDATE_REASON_REQUIRED")
    return sanitize_audit_text(reason)[0]


def _names_a_customer(label: str | None) -> bool:
    """False for the wording the system fills in by itself, and for text without a single letter."""
    text_label = unicodedata.normalize("NFC", label or "").strip().casefold()
    return (
        any(ch.isalpha() for ch in text_label)
        and text_label not in ("khách lẻ", "khách lẻ tại quầy")
        and not text_label.startswith("khách mã ")
    )


def _pos_photo(
    photos: dict[int, tuple[str | None, str | None]],
    product: Product,
    variant: ProductVariant | None = None,
) -> tuple[str | None, PhotoStatus]:
    """Photo of exactly what is being sold; the photo of one base unit is not used for a pack."""
    media_id = photos.get(int(product.id), (None, None))[0]
    if media_id is None or not is_sold_in_base_unit(product, variant):
        return None, "WRONG_PACK" if int(product.id) in photos else "MISSING"
    return f"/api/v1/products/media/{media_id}/thumb", "OK"


def _assert_total_unchanged(expected: Decimal | None, actual: Decimal) -> None:
    if expected is not None and expected != actual:
        raise OperationalSaleConflictError(
            f"Tổng tiền vừa đổi từ {int(expected):,} ₫ thành {int(actual):,} ₫ vì bảng giá đã cập nhật. "
            "Vui lòng tính lại đơn rồi lưu lần nữa.".replace(",", "."),
            error_code="PRICE_CHANGED",
        )


def _compute_operational_sale(
    session: Session,
    *,
    source_namespace: str,
    loc: OrgLocation,
    sales_channel: str,
    sale_date: date,
    customer_mode: str,
    external_customer_ref: str | None,
    customer_display_label: str | None,
    order_discount_type: str,
    order_discount_value: Decimal,
    tax_mode: str,
    tax_rate_pct: Decimal,
    payment_method: str,
    payment_status: str,
    cash_received_amount: Decimal | None,
    lines_input: Sequence[OperationalSaleLineInput],
    current_user: AuthUserPublic | None = None,
) -> _ComputedSaleTotals:
    can_override_price = _user_can_override_pos_price(current_user)
    seen_product_ids: set[int] = set()
    raw_lines: list[dict[str, object]] = []

    for idx, line_in in enumerate(lines_input, start=1):
        prod = resolve_product_by_identifier(
            session,
            source_namespace=source_namespace,
            product_ref=line_in.product_id.strip(),
        )
        if prod.status != "ACTIVE":
            raise InvalidOperationalSaleError(
                f"Sản phẩm '{prod.product_name}' đang ngừng kinh doanh nên không thể lập đơn bán mới."
            )
        if prod.id in seen_product_ids:
            raise InvalidOperationalSaleError(
                f"Sản phẩm '{prod.product_name}' đã có trong đơn; vui lòng gộp số lượng. "
                "Nếu cần bán thêm quy cách khác của sản phẩm này, hãy lập đơn riêng."
            )
        seen_product_ids.add(prod.id)

        variant_obj: ProductVariant | None = None
        conv_factor = 1
        if line_in.variant_id and line_in.variant_id.strip():
            variant_obj = session.scalar(
                select(ProductVariant).where(
                    ProductVariant.source_namespace == source_namespace,
                    ProductVariant.product_id == prod.id,
                    ProductVariant.public_id == line_in.variant_id.strip(),
                )
            )
            if variant_obj is None:
                raise InvalidOperationalSaleError(
                    f"Không tìm thấy biến thể thuộc sản phẩm '{prod.product_name}'."
                )
            if variant_obj.status != "ACTIVE":
                raise InvalidOperationalSaleError(
                    f"Biến thể '{variant_obj.variant_name}' đang ngừng kinh doanh."
                )
            if (
                variant_obj.unit_conversion_factor < Decimal("1")
                or variant_obj.unit_conversion_factor != variant_obj.unit_conversion_factor.to_integral_value()
            ):
                raise InvalidOperationalSaleError(
                    f"Hệ số quy đổi tồn kho của biến thể '{variant_obj.variant_name}' phải là số nguyên dương."
                )
            conv_factor = int(variant_obj.unit_conversion_factor)

        eff_price = resolve_effective_price(
            session,
            source_namespace=source_namespace,
            product_ref=prod.public_id,
            effective_on=sale_date,
            channel=sales_channel,
            location_id=loc.public_id,
            variant_id=variant_obj.public_id if variant_obj is not None else None,
            current_user=None,
        )
        catalog_price: Decimal | None = (
            _round_vnd_int(Decimal(eff_price.resolved_price))
            if eff_price.resolved_price is not None
            else None
        )

        if line_in.unit_price_override is not None:
            if not can_override_price:
                raise LocationAccessDeniedError(
                    "Tài khoản thu ngân không có quyền sửa đơn giá bán trực tiếp; vui lòng liên hệ quản lý chi nhánh."
                )
            unit_price = _round_vnd_int(line_in.unit_price_override)
            price_source = "MANUAL_OVERRIDE"
            applied_pl_name = eff_price.applied_price_list_name
        else:
            if catalog_price is None:
                raise InvalidOperationalSaleError(
                    f"{missing_price_message(prod, variant_obj)} Hãy thêm giá cho đúng quy cách này trong mục Sản phẩm."
                )
            unit_price = catalog_price
            price_source = eff_price.price_source
            applied_pl_name = eff_price.applied_price_list_name

        qty_sold = int(line_in.quantity_sold)
        issued_base_qty = qty_sold * conv_factor
        line_subtotal = Decimal(qty_sold) * unit_price

        if line_in.line_discount_type == "NONE":
            line_disc_amt = Decimal("0")
        elif line_in.line_discount_type == "PERCENT":
            if not can_override_price and line_in.line_discount_value > Decimal("10"):
                raise LocationAccessDeniedError(
                    "Nhân viên bán hàng chỉ được áp dụng chiết khấu dòng tối đa 10%; chiết khấu cao hơn cần quản lý xác nhận."
                )
            line_disc_amt = _round_vnd_int(line_subtotal * line_in.line_discount_value / Decimal("100"))
        else:
            line_disc_amt = _round_vnd_int(line_in.line_discount_value)
            if line_disc_amt > line_subtotal:
                raise InvalidOperationalSaleError(
                    f"Chiết khấu dòng của '{prod.product_name}' không được vượt quá thành tiền dòng ({format_decimal_vnd(line_subtotal)} VND)."
                )
            if not can_override_price and line_subtotal > Decimal("0") and (line_disc_amt * Decimal("100") > line_subtotal * Decimal("10")):
                raise LocationAccessDeniedError(
                    "Nhân viên bán hàng chỉ được áp dụng chiết khấu dòng tối đa 10% giá trị dòng."
                )

        after_line_disc = line_subtotal - line_disc_amt
        base_unit = (prod.unit or "đơn vị").strip() or "đơn vị"
        sell_unit = (
            (variant_obj.selling_unit or base_unit).strip()
            if variant_obj is not None
            else base_unit
        ) or base_unit
        cat_name = prod.category.name if prod.category is not None else "Chưa phân loại"
        snap_name = (
            f"{prod.product_name} ({variant_obj.variant_name})"[:255]
            if variant_obj is not None
            else prod.product_name
        )

        raw_lines.append(
            {
                "line_number": idx,
                "product": prod,
                "variant": variant_obj,
                "external_product_id_snapshot": prod.external_product_id,
                "product_name_snapshot": snap_name,
                "category_name_snapshot": cat_name,
                "variant_sku_snapshot": variant_obj.variant_sku if variant_obj is not None else None,
                "selling_unit_snapshot": sell_unit,
                "base_stock_unit_snapshot": base_unit,
                "unit_conversion_factor_snapshot": conv_factor,
                "price_source_snapshot": price_source,
                "applied_price_list_name_snapshot": applied_pl_name,
                "catalog_unit_price_snapshot": catalog_price,
                "unit_price_snapshot": unit_price,
                "quantity_sold": qty_sold,
                "issued_base_qty": issued_base_qty,
                "line_subtotal_amount": line_subtotal,
                "line_discount_type": line_in.line_discount_type,
                "line_discount_value": line_in.line_discount_value,
                "line_discount_amount": line_disc_amt,
                "after_line_disc": after_line_disc,
                "note": line_in.note,
            }
        )

    qty_map = compute_online_sellable_qty_map(
        session,
        source_namespace=source_namespace,
        location_ids=[int(loc.id)],
        product_ids=list(seen_product_ids),
    )
    sellable_by_pid = {
        pid: qty_map.get((int(loc.id), int(pid)), 0)
        for pid in seen_product_ids
    }

    subtotal_amount = sum((Decimal(r["line_subtotal_amount"]) for r in raw_lines), Decimal("0"))
    line_discount_total = sum((Decimal(r["line_discount_amount"]) for r in raw_lines), Decimal("0"))
    after_line_total = subtotal_amount - line_discount_total

    if order_discount_type == "NONE" or after_line_total == Decimal("0"):
        if order_discount_type == "FIXED_AMOUNT" and order_discount_value > Decimal("0") and after_line_total == Decimal("0"):
            raise InvalidOperationalSaleError(
                "Chiết khấu toàn đơn không được vượt quá tổng tiền hàng sau chiết khấu dòng."
            )
        order_discount_amount = Decimal("0")
    elif order_discount_type == "PERCENT":
        if not can_override_price and order_discount_value > Decimal("10"):
            raise LocationAccessDeniedError(
                "Nhân viên bán hàng chỉ được áp dụng chiết khấu toàn đơn tối đa 10%; chiết khấu cao hơn cần quản lý xác nhận."
            )
        order_discount_amount = _round_vnd_int(
            after_line_total * order_discount_value / Decimal("100")
        )
    else:
        order_discount_amount = _round_vnd_int(order_discount_value)
        if not can_override_price and after_line_total > Decimal("0") and (order_discount_amount * Decimal("100") > after_line_total * Decimal("10")):
            raise LocationAccessDeniedError(
                "Nhân viên bán hàng chỉ được áp dụng chiết khấu toàn đơn tối đa 10% giá trị đơn hàng."
            )
        if order_discount_amount > after_line_total:
            raise InvalidOperationalSaleError(
                "Chiết khấu toàn đơn không được vượt quá tổng tiền hàng sau chiết khấu dòng."
            )

    if not can_override_price:
        # Rounding alone may push a plain 10% a few dong over, so the ceiling is the larger of the two ways to round it.
        ceiling = max(
            _round_vnd_int(subtotal_amount * STAFF_DISCOUNT_PCT / 100),
            sum((_round_vnd_int(Decimal(r["line_subtotal_amount"]) * STAFF_DISCOUNT_PCT / 100) for r in raw_lines), Decimal("0")),
        )
        given = line_discount_total + order_discount_amount
        if given > ceiling:
            said, allowed = (f"{int(amount):,}".replace(",", ".") for amount in (given, ceiling))
            raise LocationAccessDeniedError(
                f"Tổng chiết khấu của đơn là {said} ₫, vượt mức 10% giá trị hàng ({allowed} ₫) mà nhân viên được áp dụng. "
                "Hãy giảm chiết khấu hoặc nhờ quản lý lập đơn."
            )

    # Allocate order_discount_amount proportionally with exact 1-VND reconciliation
    allocated_ord_discs: list[Decimal] = [Decimal("0")] * len(raw_lines)
    if order_discount_amount > Decimal("0") and after_line_total > Decimal("0"):
        positive_indices = [
            i for i, r in enumerate(raw_lines) if Decimal(r["after_line_disc"]) > Decimal("0")
        ]
        running = Decimal("0")
        for idx_pos in positive_indices[:-1]:
            base_line_amt = Decimal(raw_lines[idx_pos]["after_line_disc"])
            share = _round_vnd_int(order_discount_amount * base_line_amt / after_line_total)
            share = min(share, base_line_amt, order_discount_amount - running)
            allocated_ord_discs[idx_pos] = share
            running += share
        last_pos = positive_indices[-1]
        allocated_ord_discs[last_pos] = order_discount_amount - running

    net_revenue_amount = after_line_total - order_discount_amount
    if tax_mode == "VAT_EXCLUSIVE" and tax_rate_pct > Decimal("0") and net_revenue_amount > Decimal("0"):
        tax_amount = _round_vnd_int(net_revenue_amount * tax_rate_pct / Decimal("100"))
    else:
        tax_amount = Decimal("0")

    # Allocate tax_amount across lines with exact 1-VND reconciliation so sum(line_tax) == tax_amount
    allocated_taxes: list[Decimal] = [Decimal("0")] * len(raw_lines)
    if tax_amount > Decimal("0") and net_revenue_amount > Decimal("0"):
        net_pos_indices = [
            i
            for i, r in enumerate(raw_lines)
            if (Decimal(r["after_line_disc"]) - allocated_ord_discs[i]) > Decimal("0")
        ]
        tax_running = Decimal("0")
        for idx_pos in net_pos_indices[:-1]:
            line_net = Decimal(raw_lines[idx_pos]["after_line_disc"]) - allocated_ord_discs[idx_pos]
            t_share = _round_vnd_int(tax_amount * line_net / net_revenue_amount)
            t_share = min(t_share, tax_amount - tax_running)
            allocated_taxes[idx_pos] = t_share
            tax_running += t_share
        allocated_taxes[net_pos_indices[-1]] = tax_amount - tax_running

    grand_total_amount = net_revenue_amount + tax_amount

    change_due: Decimal | None = None
    cash_recv_norm: Decimal | None = None
    if cash_received_amount is not None:
        cash_recv_norm = _round_vnd_int(cash_received_amount)
        if payment_method == "CASH_MANUAL" and payment_status == "PAID_MANUAL":
            if cash_recv_norm < grand_total_amount:
                raise InvalidOperationalSaleError(
                    f"Tiền mặt khách đưa ({format_decimal_vnd(cash_recv_norm)} VND) nhỏ hơn tổng thanh toán ({format_decimal_vnd(grand_total_amount)} VND)."
                )
            change_due = cash_recv_norm - grand_total_amount
        else:
            change_due = max(Decimal("0"), cash_recv_norm - grand_total_amount)

    computed_lines: list[_ComputedSaleLine] = []
    all_sufficient = True
    for i, r in enumerate(raw_lines):
        prod_obj: Product = r["product"]  # type: ignore[assignment]
        var_obj: ProductVariant | None = r["variant"]  # type: ignore[assignment]
        issued_qty = int(r["issued_base_qty"])  # type: ignore[arg-type]
        curr_sellable = sellable_by_pid.get(prod_obj.id, 0)
        if curr_sellable < issued_qty:
            all_sufficient = False
        line_net = Decimal(r["after_line_disc"]) - allocated_ord_discs[i]  # type: ignore[arg-type]
        line_tax = allocated_taxes[i]
        computed_lines.append(
            _ComputedSaleLine(
                line_number=int(r["line_number"]),  # type: ignore[arg-type]
                product=prod_obj,
                variant=var_obj,
                external_product_id_snapshot=str(r["external_product_id_snapshot"]),
                product_name_snapshot=str(r["product_name_snapshot"]),
                category_name_snapshot=str(r["category_name_snapshot"]),
                variant_sku_snapshot=r["variant_sku_snapshot"],  # type: ignore[arg-type]
                selling_unit_snapshot=str(r["selling_unit_snapshot"]),
                base_stock_unit_snapshot=str(r["base_stock_unit_snapshot"]),
                unit_conversion_factor_snapshot=int(r["unit_conversion_factor_snapshot"]),  # type: ignore[arg-type]
                price_source_snapshot=str(r["price_source_snapshot"]),
                applied_price_list_name_snapshot=r["applied_price_list_name_snapshot"],  # type: ignore[arg-type]
                catalog_unit_price_snapshot=r["catalog_unit_price_snapshot"],  # type: ignore[arg-type]
                unit_price_snapshot=Decimal(r["unit_price_snapshot"]),  # type: ignore[arg-type]
                quantity_sold=int(r["quantity_sold"]),  # type: ignore[arg-type]
                issued_base_qty=issued_qty,
                current_sellable_base_qty=curr_sellable,
                line_subtotal_amount=Decimal(r["line_subtotal_amount"]),  # type: ignore[arg-type]
                line_discount_type=str(r["line_discount_type"]),
                line_discount_value=Decimal(r["line_discount_value"]),  # type: ignore[arg-type]
                line_discount_amount=Decimal(r["line_discount_amount"]),  # type: ignore[arg-type]
                allocated_order_discount_amount=allocated_ord_discs[i],
                line_net_revenue_amount=line_net,
                line_tax_amount=line_tax,
                line_grand_total_amount=line_net + line_tax,
                note=r["note"],  # type: ignore[arg-type]
            )
        )

    resolved_customer_label = (
        customer_display_label
        if customer_display_label
        else (
            f"Khách mã {external_customer_ref}"
            if customer_mode == "EXTERNAL_REF" and external_customer_ref
            else "Khách lẻ tại quầy"
        )
    )

    return _ComputedSaleTotals(
        location=loc,
        sales_channel_snapshot=sales_channel,
        customer_display_label=resolved_customer_label,
        lines=computed_lines,
        total_items_count=len(computed_lines),
        total_quantity_sold=sum(l.quantity_sold for l in computed_lines),
        total_issued_base_qty=sum(l.issued_base_qty for l in computed_lines),
        subtotal_amount=subtotal_amount,
        line_discount_total_amount=line_discount_total,
        order_discount_amount=order_discount_amount,
        total_discount_amount=line_discount_total + order_discount_amount,
        net_revenue_amount=net_revenue_amount,
        tax_amount=tax_amount,
        grand_total_amount=grand_total_amount,
        cash_received_amount=cash_recv_norm,
        change_due_amount=change_due,
        all_stock_sufficient=all_sufficient,
    )


def _hash_create_payload(payload: CreateOperationalSaleRequest) -> str:
    body = payload.model_dump(mode="json", exclude={"idempotency_key", "expected_grand_total_amount"})
    serialized = json.dumps(body, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def _hash_operational_sales_order(sale: OperationalSaleOrder, lines: Sequence[OperationalSaleLine]) -> str:
    canonical = {
        "order_id": sale.sale_code,
        "order_date": sale.sale_date.isoformat(),
        "channel": sale.sales_channel_snapshot,
        "currency": sale.currency,
        "items": [
            {
                "product_id": l.external_product_id_snapshot,
                "quantity": int(l.issued_base_qty),
                "line_revenue": str(_round_vnd_int(l.line_net_revenue_amount)),
            }
            for l in sorted(lines, key=lambda item: (item.line_number, item.id))
        ],
    }
    return hashlib.sha256(
        json.dumps(canonical, sort_keys=True, ensure_ascii=False).encode("utf-8")
    ).hexdigest()


def _effective_publish_info(
    sale: OperationalSaleOrder,
    linked_batch: SalesImportBatch | None,
) -> tuple[OperationalPublishStatus, str | None]:
    if sale.status != "CONFIRMED":
        return "NOT_APPLICABLE", None
    if linked_batch is None:
        return sale.publish_status, None  # type: ignore[return-value]
    b_status = linked_batch.publish_status
    if b_status in ("PENDING", "PUBLISHING", "PUBLISHED", "FAILED_PUBLISH"):
        return b_status, linked_batch.snapshot_id  # type: ignore[return-value]
    return "PENDING", linked_batch.snapshot_id


def _sale_to_summary_item(
    sale: OperationalSaleOrder,
    *,
    money: SaleMoney,
    loc: OrgLocation,
    actors: dict[int, str],
    linked_batch: SalesImportBatch | None,
    linked_sales_order_public_id: str | None,
) -> OperationalSaleOrderSummaryItem:
    pub_status, snap_id = _effective_publish_info(sale, linked_batch)
    cust_label = sale.customer_display_label or (
        f"Khách mã {sale.external_customer_ref}"
        if sale.customer_mode == "EXTERNAL_REF" and sale.external_customer_ref
        else "Khách lẻ tại quầy"
    )
    return OperationalSaleOrderSummaryItem(
        sale_id=sale.public_id,
        sale_code=sale.sale_code,
        status=sale.status,  # type: ignore[arg-type]
        location_id=loc.public_id,
        location_code=loc.location_code,
        location_name=loc.location_name,
        sales_channel_snapshot=sale.sales_channel_snapshot,
        sale_date=sale.sale_date,
        currency=sale.currency,
        customer_mode=sale.customer_mode,  # type: ignore[arg-type]
        customer_display_label=cust_label,
        external_customer_ref=sale.external_customer_ref,
        external_campaign_code=sale.external_campaign_code,
        total_items_count=int(sale.total_items_count),
        total_quantity_sold=int(sale.total_quantity_sold),
        total_issued_base_qty=int(sale.total_issued_base_qty),
        subtotal_amount=format_decimal_vnd(sale.subtotal_amount),
        total_discount_amount=format_decimal_vnd(sale.total_discount_amount),
        net_revenue_amount=format_decimal_vnd(sale.net_revenue_amount),
        tax_mode=sale.tax_mode,  # type: ignore[arg-type]
        tax_rate_pct=_format_pct_or_dec(sale.tax_rate_pct),
        tax_amount=format_decimal_vnd(sale.tax_amount),
        grand_total_amount=format_decimal_vnd(sale.grand_total_amount),
        payment_method=sale.payment_method,  # type: ignore[arg-type]
        payment_status=money.payment_status,  # type: ignore[arg-type]
        collection_status=money.collection_status,  # type: ignore[arg-type]
        collected_amount=format_decimal_vnd(money.collected),
        outstanding_amount=format_decimal_vnd(money.owed),
        payment_execution_mode=sale.payment_execution_mode,  # type: ignore[arg-type]
        publish_status=pub_status,
        published_snapshot_id=snap_id,
        linked_sales_order_id=linked_sales_order_public_id,
        created_by_display_name=actors.get(sale.created_by_user_id, "Hệ thống"),
        confirmed_by_display_name=(
            actors.get(sale.confirmed_by_user_id) if sale.confirmed_by_user_id else None
        ),
        created_at=sale.created_at,
        confirmed_at=sale.confirmed_at,
        stock_issued_at=sale.stock_issued_at,
        cancelled_at=sale.cancelled_at,
    )


def _collection_views(session: Session, sale: OperationalSaleOrder) -> list[SaleCollectionView]:
    """Receipts of this sale, newest first."""
    rows = session.scalars(
        select(OperationalSaleCollection)
        .where(OperationalSaleCollection.operational_sale_id == sale.id)
        .order_by(OperationalSaleCollection.id.desc())
    ).all()
    codes = {row.id: row.collection_code for row in rows}
    reversed_ids = {row.reverses_id for row in rows}
    actors = _resolve_user_names(session, [row.created_by_user_id for row in rows])
    return [
        SaleCollectionView(
            collection_id=row.public_id,
            collection_code=row.collection_code,
            collected_on=row.collected_on,
            amount=format_decimal_vnd(row.amount),
            payment_method=row.payment_method,  # type: ignore[arg-type]
            payment_ref=row.payment_ref,
            note=row.note,
            reverses_code=codes[row.reverses_id] if row.reverses_id is not None else None,
            is_reversed=row.id in reversed_ids,
            collected_by_display_name=actors.get(row.created_by_user_id, "Nhân viên"),
            created_at=row.created_at,
        )
        for row in rows
    ]


def _load_sale_detail_response(
    session: Session,
    *,
    source_namespace: str,
    sale_public_id: str,
    scope: UserLocationScope,
    idempotent_replay: bool = False,
) -> OperationalSaleOrderDetail:
    sale = session.scalar(
        select(OperationalSaleOrder)
        .options(
            selectinload(OperationalSaleOrder.lines),
            selectinload(OperationalSaleOrder.events),
        )
        .where(
            OperationalSaleOrder.source_namespace == source_namespace,
            OperationalSaleOrder.public_id == sale_public_id,
        )
    )
    if sale is None:
        raise OperationalSaleNotFoundError()

    loc = session.get(OrgLocation, sale.location_id)
    if loc is None:
        raise OperationalSaleNotFoundError()
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    linked_batch = (
        session.get(SalesImportBatch, sale.linked_import_batch_id)
        if sale.linked_import_batch_id is not None
        else None
    )
    linked_so = (
        session.get(SalesOrder, sale.linked_sales_order_id)
        if sale.linked_sales_order_id is not None
        else None
    )

    pids = [l.product_id for l in sale.lines]
    vids = [l.variant_id for l in sale.lines if l.variant_id is not None]
    prod_rows_by_id = (
        {
            p.id: p
            for p in session.scalars(select(Product).where(Product.id.in_(pids))).all()
        }
        if pids
        else {}
    )
    prod_pub_by_id = {pid: p.public_id for pid, p in prod_rows_by_id.items()}
    photos = load_primary_media_by_product(session, source_namespace=source_namespace, product_ids=pids)
    variants_by_id = (
        {v.id: v for v in session.scalars(select(ProductVariant).where(ProductVariant.id.in_(vids))).all()}
        if vids
        else {}
    )
    sellable_by_pid: dict[int, int] = {}
    if pids:
        qty_map = compute_online_sellable_qty_map(
            session,
            source_namespace=source_namespace,
            location_ids=[int(loc.id)],
            product_ids=[int(pid) for pid in pids],
        )
        for pid in pids:
            sellable_by_pid[int(pid)] = qty_map.get((int(loc.id), int(pid)), 0)

    actor_ids: list[int | None] = [
        sale.created_by_user_id,
        sale.confirmed_by_user_id,
        sale.cancelled_by_user_id,
        *(ev.actor_user_id for ev in sale.events),
    ]
    actors = _resolve_user_names(session, actor_ids)

    summary = _sale_to_summary_item(
        sale,
        money=read_sale_money(session, [sale.id])[sale.id],
        loc=loc,
        actors=actors,
        linked_batch=linked_batch,
        linked_sales_order_public_id=linked_so.public_id if linked_so is not None else None,
    )

    line_views: list[OperationalSaleLineView] = []
    for l in sorted(sale.lines, key=lambda x: (x.line_number, x.id)):
        curr_sell = sellable_by_pid.get(l.product_id, 0)
        sufficient = True if sale.status != "DRAFT" else (curr_sell >= int(l.issued_base_qty))
        prod_obj = prod_rows_by_id.get(l.product_id)
        variant_obj = variants_by_id.get(l.variant_id) if l.variant_id is not None else None
        thumb_url, thumb_status = _pos_photo(photos, prod_obj, variant_obj) if prod_obj is not None else (None, "MISSING")
        line_views.append(
            OperationalSaleLineView(
                line_id=l.public_id,
                line_number=int(l.line_number),
                product_id=prod_pub_by_id.get(l.product_id, l.external_product_id_snapshot),
                product_code=getattr(variant_obj or prod_obj, "product_code", None),
                external_product_id_snapshot=l.external_product_id_snapshot,
                product_name_snapshot=l.product_name_snapshot,
                category_name_snapshot=l.category_name_snapshot,
                thumbnail_url=thumb_url,
                photo_status=thumb_status,
                variant_id=variant_obj.public_id if variant_obj is not None else None,
                variant_sku_snapshot=l.variant_sku_snapshot,
                selling_unit_snapshot=l.selling_unit_snapshot,
                base_stock_unit_snapshot=l.base_stock_unit_snapshot,
                unit_conversion_factor_snapshot=int(l.unit_conversion_factor_snapshot),
                price_source_snapshot=l.price_source_snapshot,  # type: ignore[arg-type]
                applied_price_list_name_snapshot=l.applied_price_list_name_snapshot,
                catalog_unit_price_snapshot=(
                    format_decimal_vnd(l.catalog_unit_price_snapshot)
                    if l.catalog_unit_price_snapshot is not None
                    else None
                ),
                unit_price_snapshot=format_decimal_vnd(l.unit_price_snapshot),
                quantity_sold=int(l.quantity_sold),
                issued_base_qty=int(l.issued_base_qty),
                current_sellable_base_qty=curr_sell,
                stock_sufficient=sufficient,
                line_subtotal_amount=format_decimal_vnd(l.line_subtotal_amount),
                line_discount_type=l.line_discount_type,  # type: ignore[arg-type]
                line_discount_value=_format_pct_or_dec(l.line_discount_value),
                line_discount_amount=format_decimal_vnd(l.line_discount_amount),
                allocated_order_discount_amount=format_decimal_vnd(l.allocated_order_discount_amount),
                line_net_revenue_amount=format_decimal_vnd(l.line_net_revenue_amount),
                line_tax_amount=format_decimal_vnd(l.line_tax_amount),
                line_grand_total_amount=format_decimal_vnd(l.line_grand_total_amount),
                cost_basis_status_at_issue=l.cost_basis_status_at_issue,  # type: ignore[arg-type]
                verified_unit_cost_at_issue=format_decimal_amount(l.verified_unit_cost_at_issue),
                ledger_entry_public_id=l.ledger_entry_public_id,
                note=l.note,
            )
        )

    event_views = [
        OperationalSaleEventView(
            event_id=ev.public_id,
            event_type=ev.event_type,  # type: ignore[arg-type]
            from_status=ev.from_status,  # type: ignore[arg-type]
            to_status=ev.to_status,  # type: ignore[arg-type]
            summary_vi=ev.summary_vi,
            actor_display_name=actors.get(ev.actor_user_id, "Hệ thống") if ev.actor_user_id else "Hệ thống",
            created_at=ev.created_at,
        )
        for ev in sorted(sale.events, key=lambda x: (x.created_at, x.id), reverse=True)
    ]

    return OperationalSaleOrderDetail(
        **summary.model_dump(),
        order_discount_type=sale.order_discount_type,  # type: ignore[arg-type]
        order_discount_value=_format_pct_or_dec(sale.order_discount_value),
        line_discount_total_amount=format_decimal_vnd(sale.line_discount_total_amount),
        order_discount_amount=format_decimal_vnd(sale.order_discount_amount),
        rounding_policy=sale.rounding_policy,  # type: ignore[arg-type]
        cash_received_amount=(
            format_decimal_vnd(sale.cash_received_amount)
            if sale.cash_received_amount is not None
            else None
        ),
        change_due_amount=(
            format_decimal_vnd(sale.change_due_amount)
            if sale.change_due_amount is not None
            else None
        ),
        manual_payment_ref=sale.manual_payment_ref,
        note=sale.note,
        cancel_reason=sale.cancel_reason,
        business_date=vietnam_date(_utc_now()),
        is_immutable=(sale.status == "CONFIRMED"),
        idempotent_replay=idempotent_replay,
        collections=_collection_views(session, sale),
        lines=line_views,
        events=event_views,
    )


def get_operational_sales_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> OperationalSalesWorkspaceResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    ensure_org_baseline_for_namespace(session, source_namespace=ns, settings=settings)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    loc_conds = [
        OrgLocation.source_namespace == ns,
        OrgLocation.status == "ACTIVE",
        OrgLocation.is_system_unknown.is_(False),
    ]
    if scope.enforced and not scope.has_all_access:
        loc_conds.append(OrgLocation.id.in_(scope.allowed_location_ids))
    locs = session.scalars(
        select(OrgLocation).where(*loc_conds).order_by(OrgLocation.location_name.asc(), OrgLocation.id.asc())
    ).all()

    stores = [
        OperationalStoreOption(
            location_id=loc.public_id,
            location_code=loc.location_code,
            location_name=loc.location_name,
            location_type=loc.location_type,
            sales_channel=_resolve_or_ensure_store_sales_channel(
                session,
                source_namespace=ns,
                loc=loc,
                actor_user_id=None,
                persist_mapping=False,
            ),
            address=loc.address,
        )
        for loc in locs
    ]
    loc_pub_by_id = {loc.id: loc.public_id for loc in locs}

    prods = (
        session.execute(
            select(Product)
            .options(joinedload(Product.category), selectinload(Product.variants))
            .where(Product.source_namespace == ns, Product.status == "ACTIVE")
            .order_by(Product.product_name.asc(), Product.id.asc())
        )
        .scalars()
        .unique()
        .all()
    )

    sellable_map: dict[tuple[int, int], int] = {}
    if locs and prods:
        qty_map = compute_online_sellable_qty_map(
            session,
            source_namespace=ns,
            location_ids=[int(l.id) for l in locs],
            product_ids=[int(p.id) for p in prods],
        )
        for (lid, pid), qty in qty_map.items():
            sellable_map[(pid, lid)] = qty

    photos = load_primary_media_by_product(
        session,
        source_namespace=ns,
        product_ids=[int(p.id) for p in prods],
    )
    price_book = load_price_book(session, source_namespace=ns)
    store_channels = [
        (loc.id, loc.public_id, store.sales_channel) for loc, store in zip(locs, stores, strict=True)
    ]

    def _shown_prices(p: Product, v: ProductVariant | None = None) -> tuple[str | None, dict[str, str]]:
        """Chain-wide price plus only the branches that sell at a different one."""

        def _vnd(amount: Decimal | None) -> str | None:
            return format_decimal_vnd(_round_vnd_int(amount)) if amount is not None else None

        chain = _vnd(price_book.resolve(p, v).amount)
        if not (price_book.locations(p) or price_book.channels(p)):
            return chain, {}
        local = {
            loc_pub: _vnd(price_book.resolve(p, v, location_db_id=loc_id, channel=channel).amount)
            for loc_id, loc_pub, channel in store_channels
        }
        return chain, {loc_pub: price for loc_pub, price in local.items() if price is not None and price != chain}

    product_options: list[OperationalCatalogProductOption] = []
    for p in prods:
        variant_opts: list[OperationalVariantOption] = []
        for v in p.variants:
            if v.status != "ACTIVE":
                continue
            if v.unit_conversion_factor < Decimal("1") or v.unit_conversion_factor != v.unit_conversion_factor.to_integral_value():
                continue
            v_price, v_local_prices = _shown_prices(p, v)
            variant_opts.append(
                OperationalVariantOption(
                    variant_id=v.public_id,
                    product_code=v.product_code,
                    variant_sku=v.variant_sku,
                    variant_name=v.variant_name,
                    selling_unit=(v.selling_unit or p.unit or "đơn vị").strip() or "đơn vị",
                    unit_conversion_factor=int(v.unit_conversion_factor),
                    selling_price=v_price,
                    price_by_location=v_local_prices,
                )
            )
        sell_by_loc = {
            loc_pub: sellable_map.get((p.id, loc_id), 0)
            for loc_id, loc_pub in loc_pub_by_id.items()
        }
        p_price, p_local_prices = _shown_prices(p)
        p_thumb, p_photo_status = _pos_photo(photos, p)
        product_options.append(
            OperationalCatalogProductOption(
                product_id=p.public_id,
                product_code=p.product_code,
                external_product_id=p.external_product_id,
                product_name=p.product_name,
                category_name=p.category.name if p.category else "Chưa phân loại",
                brand_name=p.brand_name,
                barcode=p.barcode,
                pack_spec=p.pack_spec,
                thumbnail_url=p_thumb,
                photo_status=p_photo_status,
                base_unit=(p.unit or "đơn vị").strip() or "đơn vị",
                base_selling_price=p_price,
                price_by_location=p_local_prices,
                sellable_by_location=sell_by_loc,
                variants=variant_opts,
            )
        )

    order_conds = [OperationalSaleOrder.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        order_conds.append(OperationalSaleOrder.location_id.in_(scope.allowed_location_ids))

    status_agg_rows = session.execute(
        select(
            OperationalSaleOrder.status,
            func.count(OperationalSaleOrder.id),
            func.coalesce(func.sum(OperationalSaleOrder.net_revenue_amount), 0),
            func.coalesce(func.sum(OperationalSaleOrder.grand_total_amount), 0),
            func.coalesce(func.sum(OperationalSaleOrder.total_issued_base_qty), 0),
        )
        .where(*order_conds)
        .group_by(OperationalSaleOrder.status)
    ).all()
    draft_cnt = 0
    conf_cnt = 0
    canc_cnt = 0
    conf_net = Decimal("0")
    conf_grand = Decimal("0")
    issued_units = 0
    for st, cnt, net_sum, grand_sum, qty_sum in status_agg_rows:
        if st == "DRAFT":
            draft_cnt = int(cnt or 0)
        elif st == "CONFIRMED":
            conf_cnt = int(cnt or 0)
            conf_net = Decimal(net_sum or 0)
            conf_grand = Decimal(grand_sum or 0)
            issued_units = int(qty_sum or 0)
        elif st == "CANCELLED":
            canc_cnt = int(cnt or 0)

    pub_pending_cnt = int(
        session.scalar(
            select(func.count(OperationalSaleOrder.id))
            .outerjoin(
                SalesImportBatch,
                OperationalSaleOrder.linked_import_batch_id == SalesImportBatch.id,
            )
            .where(
                *order_conds,
                OperationalSaleOrder.status == "CONFIRMED",
                or_(
                    SalesImportBatch.id.is_(None),
                    SalesImportBatch.publish_status.in_(
                        ("NOT_STARTED", "PENDING", "PUBLISHING", "FAILED_PUBLISH")
                    ),
                ),
            )
        )
        or 0
    )

    return OperationalSalesWorkspaceResponse(
        source_namespace=ns,
        currency=profile.currency,
        ledger_active=has_applied_cutover(session, source_namespace=ns),
        active_snapshot_id=_resolve_active_snapshot_id(settings, ns),
        stores=stores,
        products=product_options,
        draft_orders_count=draft_cnt,
        confirmed_orders_count=conf_cnt,
        cancelled_orders_count=canc_cnt,
        publish_pending_count=pub_pending_cnt,
        confirmed_net_revenue_vnd=format_decimal_vnd(conf_net),
        confirmed_grand_total_vnd=format_decimal_vnd(conf_grand),
        total_issued_base_units=issued_units,
        can_override_price=_user_can_override_pos_price(current_user),
        business_date=vietnam_date(_utc_now()),
        policy_note_vi=POLICY_NOTE_VI,
    )


def quote_operational_sale(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: QuoteOperationalSaleRequest,
) -> OperationalSaleQuoteResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    loc = _resolve_store_location(
        session,
        source_namespace=ns,
        location_public_id=payload.location_id,
        scope=scope,
    )
    sales_channel = _resolve_or_ensure_store_sales_channel(
        session,
        source_namespace=ns,
        loc=loc,
        actor_user_id=None,
        persist_mapping=False,
    )
    comp = _compute_operational_sale(
        session,
        source_namespace=ns,
        loc=loc,
        sales_channel=sales_channel,
        sale_date=payload.sale_date,
        customer_mode=payload.customer_mode,
        external_customer_ref=payload.external_customer_ref,
        customer_display_label=payload.customer_display_label,
        order_discount_type=payload.order_discount_type,
        order_discount_value=payload.order_discount_value,
        tax_mode=payload.tax_mode,
        tax_rate_pct=payload.tax_rate_pct,
        payment_method=payload.payment_method,
        payment_status=payload.payment_status,
        cash_received_amount=payload.cash_received_amount,
        lines_input=payload.lines,
        current_user=current_user,
    )

    quote_photos = load_primary_media_by_product(
        session,
        source_namespace=ns,
        product_ids=[int(l.product.id) for l in comp.lines],
    )
    line_views = [
        OperationalSaleLineView(
            line_id=f"quote_{l.line_number}",
            line_number=l.line_number,
            product_id=l.product.public_id,
            product_code=(l.variant or l.product).product_code,
            external_product_id_snapshot=l.external_product_id_snapshot,
            product_name_snapshot=l.product_name_snapshot,
            category_name_snapshot=l.category_name_snapshot,
            thumbnail_url=_pos_photo(quote_photos, l.product, l.variant)[0],
            photo_status=_pos_photo(quote_photos, l.product, l.variant)[1],
            variant_id=l.variant.public_id if l.variant is not None else None,
            variant_sku_snapshot=l.variant_sku_snapshot,
            selling_unit_snapshot=l.selling_unit_snapshot,
            base_stock_unit_snapshot=l.base_stock_unit_snapshot,
            unit_conversion_factor_snapshot=l.unit_conversion_factor_snapshot,
            price_source_snapshot=l.price_source_snapshot,  # type: ignore[arg-type]
            applied_price_list_name_snapshot=l.applied_price_list_name_snapshot,
            catalog_unit_price_snapshot=(
                format_decimal_vnd(l.catalog_unit_price_snapshot)
                if l.catalog_unit_price_snapshot is not None
                else None
            ),
            unit_price_snapshot=format_decimal_vnd(l.unit_price_snapshot),
            quantity_sold=l.quantity_sold,
            issued_base_qty=l.issued_base_qty,
            current_sellable_base_qty=l.current_sellable_base_qty,
            stock_sufficient=(l.current_sellable_base_qty >= l.issued_base_qty),
            line_subtotal_amount=format_decimal_vnd(l.line_subtotal_amount),
            line_discount_type=l.line_discount_type,  # type: ignore[arg-type]
            line_discount_value=_format_pct_or_dec(l.line_discount_value),
            line_discount_amount=format_decimal_vnd(l.line_discount_amount),
            allocated_order_discount_amount=format_decimal_vnd(l.allocated_order_discount_amount),
            line_net_revenue_amount=format_decimal_vnd(l.line_net_revenue_amount),
            line_tax_amount=format_decimal_vnd(l.line_tax_amount),
            line_grand_total_amount=format_decimal_vnd(l.line_grand_total_amount),
            note=l.note,
        )
        for l in comp.lines
    ]

    return OperationalSaleQuoteResponse(
        location_id=loc.public_id,
        location_name=loc.location_name,
        sales_channel_snapshot=comp.sales_channel_snapshot,
        sale_date=payload.sale_date,
        currency=profile.currency,
        tax_mode=payload.tax_mode,
        tax_rate_pct=_format_pct_or_dec(payload.tax_rate_pct),
        total_items_count=comp.total_items_count,
        total_quantity_sold=comp.total_quantity_sold,
        total_issued_base_qty=comp.total_issued_base_qty,
        subtotal_amount=format_decimal_vnd(comp.subtotal_amount),
        line_discount_total_amount=format_decimal_vnd(comp.line_discount_total_amount),
        order_discount_amount=format_decimal_vnd(comp.order_discount_amount),
        total_discount_amount=format_decimal_vnd(comp.total_discount_amount),
        net_revenue_amount=format_decimal_vnd(comp.net_revenue_amount),
        tax_amount=format_decimal_vnd(comp.tax_amount),
        grand_total_amount=format_decimal_vnd(comp.grand_total_amount),
        cash_received_amount=(
            format_decimal_vnd(comp.cash_received_amount)
            if comp.cash_received_amount is not None
            else None
        ),
        change_due_amount=(
            format_decimal_vnd(comp.change_due_amount)
            if comp.change_due_amount is not None
            else None
        ),
        all_stock_sufficient=comp.all_stock_sufficient,
        ledger_active=has_applied_cutover(session, source_namespace=ns),
        lines=line_views,
    )


def list_operational_sales(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    status_filter: str | None = None,
    location_id: str | None = None,
    payment_status: str | None = None,
    owed_only: bool = False,
    q: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    page: int = 1,
    page_size: int = 20,
) -> OperationalSaleOrderListResponse:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    conds = [OperationalSaleOrder.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        conds.append(OperationalSaleOrder.location_id.in_(scope.allowed_location_ids))
    if location_id and location_id.strip():
        loc = _resolve_store_location(
            session, source_namespace=ns, location_public_id=location_id, scope=scope
        )
        conds.append(OperationalSaleOrder.location_id == loc.id)
    if status_filter and status_filter.strip():
        conds.append(OperationalSaleOrder.status == status_filter.strip().upper())
    if payment_status and payment_status.strip():
        conds.append(PAYMENT_STATUS_NOW == payment_status.strip().upper())
    if owed_only:
        conds.append(OWED > 0)
    if date_from is not None:
        conds.append(OperationalSaleOrder.sale_date >= date_from)
    if date_to is not None:
        conds.append(OperationalSaleOrder.sale_date <= date_to)
    if q and q.strip():
        cleaned_q = q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        pattern = f"%{cleaned_q}%"
        line_exists = (
            select(OperationalSaleLine.id)
            .where(
                OperationalSaleLine.operational_sale_id == OperationalSaleOrder.id,
                or_(
                    OperationalSaleLine.external_product_id_snapshot.ilike(pattern, escape="\\"),
                    OperationalSaleLine.product_name_snapshot.ilike(pattern, escape="\\"),
                ),
            )
            .exists()
        )
        conds.append(
            or_(
                OperationalSaleOrder.sale_code.ilike(pattern, escape="\\"),
                OperationalSaleOrder.customer_display_label.ilike(pattern, escape="\\"),
                OperationalSaleOrder.external_customer_ref.ilike(pattern, escape="\\"),
                line_exists,
            )
        )

    total, total_owed = session.execute(
        select(func.count(OperationalSaleOrder.id), func.coalesce(func.sum(OWED), 0)).where(*conds)
    ).one()
    offset = (page - 1) * page_size
    rows = session.execute(
        select(OperationalSaleOrder, OrgLocation)
        .join(OrgLocation, OrgLocation.id == OperationalSaleOrder.location_id)
        .where(*conds)
        .order_by(OperationalSaleOrder.sale_date.desc(), OperationalSaleOrder.id.desc())
        .offset(offset)
        .limit(page_size)
    ).all()

    actors = _resolve_user_names(
        session,
        [uid for s, _ in rows for uid in (s.created_by_user_id, s.confirmed_by_user_id)],
    )
    batch_ids = [s.linked_import_batch_id for s, _ in rows if s.linked_import_batch_id is not None]
    batches_by_id = (
        {
            b.id: b
            for b in session.scalars(
                select(SalesImportBatch).where(SalesImportBatch.id.in_(batch_ids))
            ).all()
        }
        if batch_ids
        else {}
    )
    so_ids = [s.linked_sales_order_id for s, _ in rows if s.linked_sales_order_id is not None]
    so_pub_by_id = (
        {
            so.id: so.public_id
            for so in session.scalars(select(SalesOrder).where(SalesOrder.id.in_(so_ids))).all()
        }
        if so_ids
        else {}
    )

    money = read_sale_money(session, [s.id for s, _ in rows])
    items = [
        _sale_to_summary_item(
            s,
            money=money[s.id],
            loc=loc,
            actors=actors,
            linked_batch=batches_by_id.get(s.linked_import_batch_id or -1),
            linked_sales_order_public_id=(
                so_pub_by_id.get(s.linked_sales_order_id) if s.linked_sales_order_id else None
            ),
        )
        for s, loc in rows
    ]
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return OperationalSaleOrderListResponse(
        items=items,
        total_outstanding_amount=format_decimal_vnd(Decimal(total_owed)),
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


@hide_cost_without_permission
def get_operational_sale_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    sale_id: str,
) -> OperationalSaleOrderDetail:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    return _load_sale_detail_response(
        session,
        source_namespace=ns,
        sale_public_id=sale_id.strip(),
        scope=scope,
    )


def create_operational_sale_draft(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateOperationalSaleRequest,
) -> OperationalSaleOrderDetail:
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    payload_hash = _hash_create_payload(payload)
    if payload.idempotency_key:
        existing = session.scalar(
            select(OperationalSaleOrder).where(
                OperationalSaleOrder.source_namespace == ns,
                OperationalSaleOrder.create_idempotency_key == payload.idempotency_key,
            )
        )
        if existing is not None:
            if existing.create_payload_hash != payload_hash:
                raise OperationalSaleConflictError(
                    "Khóa chống gửi lặp đã được dùng cho một đơn bán nháp có nội dung khác.",
                    error_code="IDEMPOTENCY_PAYLOAD_MISMATCH",
                )
            return _load_sale_detail_response(
                session,
                source_namespace=ns,
                sale_public_id=existing.public_id,
                scope=scope,
                idempotent_replay=True,
            )

    loc = _resolve_store_location(
        session,
        source_namespace=ns,
        location_public_id=payload.location_id,
        scope=scope,
    )
    sales_channel = _resolve_or_ensure_store_sales_channel(
        session,
        source_namespace=ns,
        loc=loc,
        actor_user_id=current_user.id,
        persist_mapping=False,
    )
    comp = _compute_operational_sale(
        session,
        source_namespace=ns,
        loc=loc,
        sales_channel=sales_channel,
        sale_date=payload.sale_date,
        customer_mode=payload.customer_mode,
        external_customer_ref=payload.external_customer_ref,
        customer_display_label=payload.customer_display_label,
        order_discount_type=payload.order_discount_type,
        order_discount_value=payload.order_discount_value,
        tax_mode=payload.tax_mode,
        tax_rate_pct=payload.tax_rate_pct,
        payment_method=payload.payment_method,
        payment_status=payload.payment_status,
        cash_received_amount=payload.cash_received_amount,
        lines_input=payload.lines,
        current_user=current_user,
    )
    _assert_total_unchanged(payload.expected_grand_total_amount, comp.grand_total_amount)

    now = _utc_now()
    sale = OperationalSaleOrder(
        public_id=_gen_id("opso"),
        source_namespace=ns,
        sale_code=_gen_sale_code(now),
        location_id=loc.id,
        sales_channel_snapshot=comp.sales_channel_snapshot,
        status="DRAFT",
        sale_date=payload.sale_date,
        currency=profile.currency,
        customer_mode=payload.customer_mode,
        external_customer_ref=payload.external_customer_ref,
        customer_display_label=comp.customer_display_label,
        external_campaign_code=payload.external_campaign_code,
        order_discount_type=payload.order_discount_type,
        order_discount_value=payload.order_discount_value,
        tax_mode=payload.tax_mode,
        tax_rate_pct=payload.tax_rate_pct,
        rounding_policy="VND_INTEGER_HALF_UP",
        subtotal_amount=comp.subtotal_amount,
        line_discount_total_amount=comp.line_discount_total_amount,
        order_discount_amount=comp.order_discount_amount,
        total_discount_amount=comp.total_discount_amount,
        net_revenue_amount=comp.net_revenue_amount,
        tax_amount=comp.tax_amount,
        grand_total_amount=comp.grand_total_amount,
        payment_method=payload.payment_method,
        payment_status=payload.payment_status,
        payment_execution_mode="MANUAL_RECORD_ONLY_NO_LIVE_BANK",
        cash_received_amount=comp.cash_received_amount,
        change_due_amount=comp.change_due_amount,
        manual_payment_ref=payload.manual_payment_ref,
        total_items_count=comp.total_items_count,
        total_quantity_sold=comp.total_quantity_sold,
        total_issued_base_qty=comp.total_issued_base_qty,
        create_idempotency_key=payload.idempotency_key,
        create_payload_hash=payload_hash if payload.idempotency_key else None,
        publish_status="NOT_APPLICABLE",
        note=payload.note,
        created_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(sale)
    session.flush()

    for l in comp.lines:
        session.add(
            OperationalSaleLine(
                public_id=_gen_id("opsl"),
                operational_sale_id=sale.id,
                source_namespace=ns,
                line_number=l.line_number,
                product_id=l.product.id,
                variant_id=l.variant.id if l.variant is not None else None,
                external_product_id_snapshot=l.external_product_id_snapshot,
                product_name_snapshot=l.product_name_snapshot,
                category_name_snapshot=l.category_name_snapshot,
                variant_sku_snapshot=l.variant_sku_snapshot,
                selling_unit_snapshot=l.selling_unit_snapshot,
                base_stock_unit_snapshot=l.base_stock_unit_snapshot,
                unit_conversion_factor_snapshot=l.unit_conversion_factor_snapshot,
                price_source_snapshot=l.price_source_snapshot,
                applied_price_list_name_snapshot=l.applied_price_list_name_snapshot,
                catalog_unit_price_snapshot=l.catalog_unit_price_snapshot,
                unit_price_snapshot=l.unit_price_snapshot,
                quantity_sold=l.quantity_sold,
                issued_base_qty=l.issued_base_qty,
                line_subtotal_amount=l.line_subtotal_amount,
                line_discount_type=l.line_discount_type,
                line_discount_value=l.line_discount_value,
                line_discount_amount=l.line_discount_amount,
                allocated_order_discount_amount=l.allocated_order_discount_amount,
                line_net_revenue_amount=l.line_net_revenue_amount,
                line_tax_amount=l.line_tax_amount,
                line_grand_total_amount=l.line_grand_total_amount,
                cost_basis_status_at_issue="NOT_ISSUED",
                note=l.note,
            )
        )

    session.add(
        OperationalSaleEvent(
            public_id=_gen_id("opse"),
            operational_sale_id=sale.id,
            source_namespace=ns,
            event_type="DRAFT_CREATED",
            from_status=None,
            to_status="DRAFT",
            summary_vi=f"Tạo đơn bán nháp {sale.sale_code} tại {loc.location_name} (chưa trừ tồn kho).",
            actor_user_id=current_user.id,
            created_at=now,
        )
    )

    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if payload.idempotency_key:
            raced = session.scalar(
                select(OperationalSaleOrder).where(
                    OperationalSaleOrder.source_namespace == ns,
                    OperationalSaleOrder.create_idempotency_key == payload.idempotency_key,
                )
            )
            if raced is not None and raced.create_payload_hash == payload_hash:
                return _load_sale_detail_response(
                    session,
                    source_namespace=ns,
                    sale_public_id=raced.public_id,
                    scope=scope,
                    idempotent_replay=True,
                )
        raise OperationalSaleConflictError("Xung đột tạo đơn bán nháp đồng thời.") from exc

    return _load_sale_detail_response(
        session,
        source_namespace=ns,
        sale_public_id=sale.public_id,
        scope=scope,
    )


def update_operational_sale_draft(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    sale_id: str,
    payload: UpdateOperationalSaleRequest,
) -> OperationalSaleOrderDetail:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    sale = session.scalar(
        select(OperationalSaleOrder)
        .options(selectinload(OperationalSaleOrder.lines))
        .where(
            OperationalSaleOrder.source_namespace == ns,
            OperationalSaleOrder.public_id == sale_id.strip(),
        )
        .with_for_update()
    )
    if sale is None:
        raise OperationalSaleNotFoundError()

    cur_loc = session.get(OrgLocation, sale.location_id)
    if cur_loc is not None and scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, cur_loc.public_id)

    if sale.status == "CONFIRMED":
        raise OperationalSaleConflictError(
            "Đơn bán đã xác nhận xuất kho là bất biến và không thể chỉnh sửa.",
            error_code="OPERATIONAL_SALE_IMMUTABLE",
        )
    if sale.status != "DRAFT":
        raise OperationalSaleConflictError(
            "Chỉ đơn bán ở trạng thái nháp (DRAFT) mới được phép chỉnh sửa.",
            error_code="OPERATIONAL_SALE_CANCELLED",
        )

    new_loc = _resolve_store_location(
        session,
        source_namespace=ns,
        location_public_id=payload.location_id,
        scope=scope,
    )
    sales_channel = _resolve_or_ensure_store_sales_channel(
        session,
        source_namespace=ns,
        loc=new_loc,
        actor_user_id=current_user.id,
        persist_mapping=False,
    )
    comp = _compute_operational_sale(
        session,
        source_namespace=ns,
        loc=new_loc,
        sales_channel=sales_channel,
        sale_date=payload.sale_date,
        customer_mode=payload.customer_mode,
        external_customer_ref=payload.external_customer_ref,
        customer_display_label=payload.customer_display_label,
        order_discount_type=payload.order_discount_type,
        order_discount_value=payload.order_discount_value,
        tax_mode=payload.tax_mode,
        tax_rate_pct=payload.tax_rate_pct,
        payment_method=payload.payment_method,
        payment_status=payload.payment_status,
        cash_received_amount=payload.cash_received_amount,
        lines_input=payload.lines,
        current_user=current_user,
    )
    _assert_total_unchanged(payload.expected_grand_total_amount, comp.grand_total_amount)

    now = _utc_now()
    sale.location_id = new_loc.id
    sale.sales_channel_snapshot = comp.sales_channel_snapshot
    sale.sale_date = payload.sale_date
    sale.customer_mode = payload.customer_mode
    sale.external_customer_ref = payload.external_customer_ref
    sale.customer_display_label = comp.customer_display_label
    sale.external_campaign_code = payload.external_campaign_code
    sale.order_discount_type = payload.order_discount_type
    sale.order_discount_value = payload.order_discount_value
    sale.tax_mode = payload.tax_mode
    sale.tax_rate_pct = payload.tax_rate_pct
    sale.subtotal_amount = comp.subtotal_amount
    sale.line_discount_total_amount = comp.line_discount_total_amount
    sale.order_discount_amount = comp.order_discount_amount
    sale.total_discount_amount = comp.total_discount_amount
    sale.net_revenue_amount = comp.net_revenue_amount
    sale.tax_amount = comp.tax_amount
    sale.grand_total_amount = comp.grand_total_amount
    sale.payment_method = payload.payment_method
    sale.payment_status = payload.payment_status
    sale.cash_received_amount = comp.cash_received_amount
    sale.change_due_amount = comp.change_due_amount
    sale.manual_payment_ref = payload.manual_payment_ref
    sale.total_items_count = comp.total_items_count
    sale.total_quantity_sold = comp.total_quantity_sold
    sale.total_issued_base_qty = comp.total_issued_base_qty
    sale.note = payload.note
    sale.updated_at = now

    session.query(OperationalSaleLine).filter(
        OperationalSaleLine.operational_sale_id == sale.id
    ).delete()
    session.flush()

    for l in comp.lines:
        session.add(
            OperationalSaleLine(
                public_id=_gen_id("opsl"),
                operational_sale_id=sale.id,
                source_namespace=ns,
                line_number=l.line_number,
                product_id=l.product.id,
                variant_id=l.variant.id if l.variant is not None else None,
                external_product_id_snapshot=l.external_product_id_snapshot,
                product_name_snapshot=l.product_name_snapshot,
                category_name_snapshot=l.category_name_snapshot,
                variant_sku_snapshot=l.variant_sku_snapshot,
                selling_unit_snapshot=l.selling_unit_snapshot,
                base_stock_unit_snapshot=l.base_stock_unit_snapshot,
                unit_conversion_factor_snapshot=l.unit_conversion_factor_snapshot,
                price_source_snapshot=l.price_source_snapshot,
                applied_price_list_name_snapshot=l.applied_price_list_name_snapshot,
                catalog_unit_price_snapshot=l.catalog_unit_price_snapshot,
                unit_price_snapshot=l.unit_price_snapshot,
                quantity_sold=l.quantity_sold,
                issued_base_qty=l.issued_base_qty,
                line_subtotal_amount=l.line_subtotal_amount,
                line_discount_type=l.line_discount_type,
                line_discount_value=l.line_discount_value,
                line_discount_amount=l.line_discount_amount,
                allocated_order_discount_amount=l.allocated_order_discount_amount,
                line_net_revenue_amount=l.line_net_revenue_amount,
                line_tax_amount=l.line_tax_amount,
                line_grand_total_amount=l.line_grand_total_amount,
                cost_basis_status_at_issue="NOT_ISSUED",
                note=l.note,
            )
        )

    session.add(
        OperationalSaleEvent(
            public_id=_gen_id("opse"),
            operational_sale_id=sale.id,
            source_namespace=ns,
            event_type="DRAFT_UPDATED",
            from_status="DRAFT",
            to_status="DRAFT",
            summary_vi=f"Cập nhật nội dung bản nháp {sale.sale_code} (chưa trừ tồn kho).",
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    session.commit()
    session.expire_all()
    return _load_sale_detail_response(
        session,
        source_namespace=ns,
        sale_public_id=sale.public_id,
        scope=scope,
    )


def _write_operational_sale_bronze_artifact(
    settings: Settings,
    *,
    sale: OperationalSaleOrder,
    lines: Sequence[OperationalSaleLine],
    batch_public_id: str,
) -> tuple[str, str, int]:
    buf = io.StringIO(newline="")
    writer = csv.writer(buf, lineterminator="\r\n")
    writer.writerow(
        [
            "order_id",
            "order_date",
            "product_id",
            "product_name",
            "category",
            "quantity",
            "unit_price",
            "line_revenue",
            "channel",
            "currency",
        ]
    )
    for l in sorted(lines, key=lambda x: (x.line_number, x.id)):
        writer.writerow(
            [
                sale.sale_code,
                sale.sale_date.isoformat(),
                l.external_product_id_snapshot,
                l.product_name_snapshot,
                l.category_name_snapshot,
                str(l.issued_base_qty),
                str(_round_vnd_int(l.unit_price_snapshot)),
                str(_round_vnd_int(l.line_net_revenue_amount)),
                sale.sales_channel_snapshot,
                sale.currency,
            ]
        )
    raw_bytes = buf.getvalue().encode("utf-8")
    checksum = hashlib.sha256(raw_bytes).hexdigest()
    relpath = f"bronze/operational_sales/batch={batch_public_id}/order.csv"
    abs_path = resolve_safe_lakehouse_path(settings.lakehouse_dir, relpath)
    _atomic_write_bytes(abs_path, raw_bytes)
    return relpath, checksum, len(raw_bytes)


@hide_cost_without_permission
def confirm_operational_sale(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    sale_id: str,
    payload: ConfirmOperationalSaleRequest,
    wake_worker: Callable[[], None] | None = None,
) -> OperationalSaleOrderDetail:
    """Confirm DRAFT sale, issue stock atomically under row locks, commit SalesOrder, and enqueue Gold publish."""
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    sale = session.scalar(
        select(OperationalSaleOrder)
        .options(selectinload(OperationalSaleOrder.lines))
        .where(
            OperationalSaleOrder.source_namespace == ns,
            OperationalSaleOrder.public_id == sale_id.strip(),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if sale is None:
        raise OperationalSaleNotFoundError()

    loc = session.get(OrgLocation, sale.location_id)
    if loc is None:
        raise OperationalSaleNotFoundError()
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    if sale.status == "CONFIRMED":
        if payload.idempotency_key and sale.confirm_idempotency_key == payload.idempotency_key:
            session.rollback()
            return _load_sale_detail_response(
                session,
                source_namespace=ns,
                sale_public_id=sale.public_id,
                scope=scope,
                idempotent_replay=True,
            )
        raise OperationalSaleConflictError(
            "Đơn bán đã được xác nhận và xuất kho trước đó (bất biến); không thể xuất kho lần hai.",
            error_code="OPERATIONAL_SALE_IMMUTABLE",
        )

    if sale.status != "DRAFT":
        raise OperationalSaleConflictError(
            "Đơn bán đã hủy không thể xác nhận xuất kho.",
            error_code="OPERATIONAL_SALE_CANCELLED",
        )

    _check_sale_date(sale.sale_date, now=_utc_now(), reason=payload.backdate_reason, current_user=current_user)

    if not has_applied_cutover(session, source_namespace=ns):
        raise OperationalSaleConflictError(
            "Sổ kho chưa áp dụng Mở sổ đầu kỳ nên chưa thể xuất kho bán hàng.",
            error_code="STOCK_LEDGER_NOT_ACTIVE",
        )

    if loc.status != "ACTIVE" or loc.is_system_unknown:
        raise InvalidOperationalSaleError("Cửa hàng của đơn bán hiện không hợp lệ để xuất kho.")

    # Apply optional manual checkout updates before locking/confirming
    eff_payment_method = payload.payment_method or sale.payment_method
    eff_payment_status = payload.payment_status or sale.payment_status
    eff_cash_recv = (
        payload.cash_received_amount
        if payload.cash_received_amount is not None
        else sale.cash_received_amount
    )
    if eff_payment_method != "CASH_MANUAL":
        if payload.cash_received_amount is not None:
            raise InvalidOperationalSaleError(
                "Trường tiền khách đưa chỉ áp dụng cho phương thức tiền mặt tại quầy."
            )
        eff_cash_recv = None
        eff_change_due: Decimal | None = None
    elif eff_cash_recv is not None:
        eff_cash_recv = _round_vnd_int(eff_cash_recv)
        if eff_payment_status == "PAID_MANUAL" and eff_cash_recv < sale.grand_total_amount:
            raise InvalidOperationalSaleError(
                f"Tiền mặt khách đưa ({format_decimal_vnd(eff_cash_recv)} VND) nhỏ hơn tổng thanh toán ({format_decimal_vnd(sale.grand_total_amount)} VND)."
            )
        eff_change_due = max(Decimal("0"), eff_cash_recv - sale.grand_total_amount)
    else:
        eff_change_due = None

    customer_label = payload.customer_display_label or sale.customer_display_label
    if eff_payment_status == "UNPAID_MANUAL" and not _names_a_customer(customer_label):
        raise InvalidOperationalSaleError(
            "Vui lòng nhập tên khách hàng khi bán chưa thu tiền.", error_code="CUSTOMER_NAME_REQUIRED"
        )

    # Validate late-arrival watermark for operational sale date
    enforce_and_advance_watermark(
        session,
        source_namespace=ns,
        min_order_date=sale.sale_date,
        max_order_date=sale.sale_date,
        actor_user_id=current_user.id,
        source_ref=sale.sale_code,
        advance_watermark=True,
    )

    # Ensure verified channel->store mapping exists so Dashboard Overview & Branch growth never drift scope
    verified_channel = _resolve_or_ensure_store_sales_channel(
        session,
        source_namespace=ns,
        loc=loc,
        actor_user_id=current_user.id,
        persist_mapping=True,
    )
    sale.sales_channel_snapshot = verified_channel

    now = _utc_now()
    session.execute(text("SET LOCAL lock_timeout = '8s'"))
    ordered_lines = sorted(sale.lines, key=lambda l: (l.product_id, l.line_number))
    pairs = [(loc.id, l.product_id) for l in ordered_lines]
    locked_balances = _ensure_and_lock_balances(
        session,
        source_namespace=ns,
        pairs=pairs,
        now=now,
    )

    # Waiting for the locks may have crossed midnight: the moment written to the books is the one checked here.
    now = _utc_now()
    backdate_reason = _check_sale_date(
        sale.sale_date, now=now, reason=payload.backdate_reason, current_user=current_user
    )

    # Check every line before anything is written, so a refusal leaves no trace.
    today = vietnam_date(now)
    lots = lot_stock_map(
        session,
        source_namespace=ns,
        location_ids=[int(loc.id)],
        product_ids=[int(l.product_id) for l in ordered_lines],
        today=today,
    )
    for line in ordered_lines:
        sellable = sellable_units(locked_balances[(loc.id, line.product_id)], lots)
        if sellable < int(line.issued_base_qty):
            raise InsufficientStockError(
                f"Tồn kho khả dụng của '{line.product_name_snapshot}' tại {loc.location_name} chỉ còn {sellable} {line.base_stock_unit_snapshot} (cần xuất {line.issued_base_qty})."
            )

    cost_of_goods_by_line: dict[int, Decimal | None] = {}
    for line in ordered_lines:
        bal = locked_balances[(loc.id, line.product_id)]
        issue_qty = int(line.issued_base_qty)
        costed = value_sale(bal, issue_qty)
        ledger_entry = _append_ledger_and_apply_balance(
            session,
            balance=bal,
            movement_type="SALE_ISSUE",
            quantity_delta=-issue_qty,
            reference_doc_type="OPERATIONAL_SALE",
            reference_doc_id=sale.public_id,
            reference_code=sale.sale_code,
            reason=f"Xuất kho bán hàng theo hóa đơn {sale.sale_code}",
            actor_user_id=current_user.id,
            occurred_at=now,
            idempotency_key=f"opso_issue:{sale.public_id}:{line.product_id}"[:64],
            valuation=costed.stock,
        )
        line.cost_basis_status_at_issue = costed.status
        line.verified_unit_cost_at_issue = (
            costed.stock.unit_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if costed.stock.unit_cost is not None
            else None
        )
        cost_of_goods_by_line[line.id] = costed.cost_of_goods
        line.ledger_entry_public_id = ledger_entry.public_id

        add_sale_line_cost_snapshot_in_tx(
            session,
            source_namespace=ns,
            location_id=loc.id,
            product_id=line.product_id,
            quantity_sold=int(line.quantity_sold),
            issued_base_qty=issue_qty,
            cost_status=costed.status,
            unit_cost=costed.stock.unit_cost,
            cost_of_goods=costed.cost_of_goods,
            ledger_entry_public_id=ledger_entry.public_id,
            operational_sale_id=sale.id,
            operational_sale_line_id=line.id,
        )

    _sync_legacy_projections_for_products_in_tx(
        session,
        source_namespace=ns,
        product_ids=[l.product_id for l in ordered_lines],
        actor_user_id=current_user.id,
        now=now,
    )

    # Create committed analytical SalesOrder + internal operational publish batch & job
    session.execute(
        text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
        {"lock_key": f"sales_commit:{ns}"},
    )
    batch_public_id = _gen_id("imp")
    relpath, checksum, size_bytes = _write_operational_sale_bronze_artifact(
        settings,
        sale=sale,
        lines=ordered_lines,
        batch_public_id=batch_public_id,
    )
    op_batch = SalesImportBatch(
        public_id=batch_public_id,
        source_namespace=ns,
        source_profile=profile.profile_id,
        data_classification=profile.data_classification,
        provenance_confirmed_by=profile.provenance_confirmed_by,
        currency=profile.currency,
        original_filename=f"{sale.sale_code.lower()}.csv",
        file_checksum_sha256=checksum,
        file_size_bytes=size_bytes,
        raw_artifact_relpath=relpath,
        import_status="COMMITTED",
        publish_status="PENDING",
        file_format="CSV",
        formula_policy="REJECT",
        total_rows=len(ordered_lines),
        valid_rows=len(ordered_lines),
        error_rows=0,
        warning_count=0,
        total_orders_in_file=1,
        new_orders_count=1,
        duplicate_orders_count=0,
        conflict_orders_count=0,
        inserted_orders_count=1,
        inserted_items_count=len(ordered_lines),
        skipped_duplicate_orders_count=0,
        created_by_user_id=current_user.id,
        committed_at=now,
        created_at=now,
        updated_at=now,
    )
    session.add(op_batch)
    session.flush()

    sales_order_row = SalesOrder(
        public_id=_gen_id("ord"),
        source_namespace=ns,
        external_order_id=sale.sale_code,
        order_date=sale.sale_date,
        channel=verified_channel,
        location_id=loc.id,
        branch_attribution_basis="OPERATIONAL_POS",
        currency=sale.currency,
        data_classification=profile.data_classification,
        item_count=len(ordered_lines),
        total_quantity=int(sale.total_issued_base_qty),
        total_revenue=sale.net_revenue_amount,
        content_hash_sha256=_hash_operational_sales_order(sale, ordered_lines),
        import_batch_id=op_batch.id,
        created_at=now,
    )
    session.add(sales_order_row)
    session.flush()

    prod_catalog_costs: dict[int, Decimal] = {
        int(pid): Decimal(cp).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        for pid, cp in session.execute(
            select(Product.id, Product.cost_price).where(
                Product.id.in_([l.product_id for l in ordered_lines]),
                Product.cost_price.is_not(None),
            )
        ).all()
    }

    for row_idx, line in enumerate(
        sorted(ordered_lines, key=lambda x: (x.line_number, x.id)),
        start=2,
    ):
        eff_base_unit_price = _round_vnd_int(
            Decimal(line.line_net_revenue_amount) / Decimal(line.issued_base_qty)
        )
        if (
            line.cost_basis_status_at_issue == "VERIFIED_WEIGHTED_AVG"
            and line.verified_unit_cost_at_issue is not None
        ):
            item_unit_cost: Decimal | None = Decimal(line.verified_unit_cost_at_issue).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            )
            item_cogs: Decimal | None = cost_of_goods_by_line[line.id]
            item_profit: Decimal | None = Decimal(line.line_net_revenue_amount) - item_cogs
            item_cost_basis = "VERIFIED_LEDGER_WAC"
        elif line.product_id in prod_catalog_costs:
            item_unit_cost = prod_catalog_costs[line.product_id]
            item_cogs = _round_vnd_int(item_unit_cost * Decimal(line.issued_base_qty))
            item_profit = Decimal(line.line_net_revenue_amount) - item_cogs
            item_cost_basis = "CATALOG_REFERENCE_COST"
        else:
            item_unit_cost = None
            item_cogs = None
            item_profit = None
            item_cost_basis = "UNVERIFIED_MISSING_COST"

        session.add(
            SalesOrderItem(
                order_id=sales_order_row.id,
                product_id=line.external_product_id_snapshot,
                product_name=line.product_name_snapshot,
                category=line.category_name_snapshot,
                quantity=int(line.issued_base_qty),
                unit_price=eff_base_unit_price,
                line_revenue=line.line_net_revenue_amount,
                unit_cost_snapshot=item_unit_cost,
                line_cogs=item_cogs,
                line_gross_profit=item_profit,
                cost_basis_source=item_cost_basis,
                source_row_number=row_idx,
            )
        )

    queue_publication_in_tx(session, batch=op_batch, now=now)

    sale.status = "CONFIRMED"
    sale.customer_display_label = customer_label
    sale.payment_method = eff_payment_method
    sale.payment_status = eff_payment_status
    sale.cash_received_amount = eff_cash_recv
    sale.change_due_amount = eff_change_due
    if payload.manual_payment_ref is not None:
        sale.manual_payment_ref = payload.manual_payment_ref
    if payload.note:
        sale.note = f"{sale.note}\n{payload.note}"[:1000] if sale.note else payload.note
    sale.confirm_idempotency_key = payload.idempotency_key
    sale.linked_sales_order_id = sales_order_row.id
    sale.linked_import_batch_id = op_batch.id
    sale.publish_status = "PENDING"
    sale.confirmed_by_user_id = current_user.id
    sale.confirmed_at = now
    sale.stock_issued_at = now
    sale.updated_at = now

    if sale.external_campaign_code and sale.external_campaign_code.strip():
        from app.modules.marketing.service import (
            record_operational_sale_campaign_redemption_in_tx,
        )

        record_operational_sale_campaign_redemption_in_tx(
            session,
            source_namespace=ns,
            sale=sale,
            actor_user_id=current_user.id,
            data_classification=profile.data_classification,
        )

    summary = (
        f"Đã xác nhận đơn {sale.sale_code}, xuất kho {sale.total_issued_base_qty} đơn vị tại {loc.location_name} "
        "và xếp hàng cập nhật số liệu Tổng quan."
    )
    if backdate_reason is not None:
        summary = f"Ghi lùi ngày bán về {sale.sale_date:%d/%m/%Y}. Lý do: {backdate_reason}. {summary}"[:500]
        record_central_audit_event(
            session,
            source_namespace=ns,
            event_domain="OPERATIONS",
            event_action="SALE_BACKDATED",
            severity="WARNING",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            location_id=loc.id,
            target_type="OPERATIONAL_SALE",
            target_id=sale.sale_code,
            summary_vi=f"Ghi lùi ngày bán của đơn {sale.sale_code} về {sale.sale_date:%d/%m/%Y}.",
            details={
                "sale_date": sale.sale_date.isoformat(),
                "business_date": today.isoformat(),
                "business_timezone": "Asia/Ho_Chi_Minh",
                "confirmed_at": now.isoformat(),
                "from_status": "DRAFT",
                "to_status": "CONFIRMED",
                "reason": backdate_reason,
            },
            now=now,
        )
    session.add(
        OperationalSaleEvent(
            public_id=_gen_id("opse"),
            operational_sale_id=sale.id,
            source_namespace=ns,
            event_type="CONFIRMED_AND_ISSUED",
            from_status="DRAFT",
            to_status="CONFIRMED",
            summary_vi=summary,
            actor_user_id=current_user.id,
            created_at=now,
        )
    )

    session.commit()
    invalidate_catalog_cache(ns)
    from app.modules.analytics.live_today import notify_live_sale_recorded

    notify_live_sale_recorded(ns)
    session.expire_all()

    if wake_worker is not None:
        wake_worker()

    return _load_sale_detail_response(
        session,
        source_namespace=ns,
        sale_public_id=sale.public_id,
        scope=scope,
    )


def cancel_operational_sale(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    sale_id: str,
    payload: CancelOperationalSaleRequest,
) -> OperationalSaleOrderDetail:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    sale = session.scalar(
        select(OperationalSaleOrder)
        .where(
            OperationalSaleOrder.source_namespace == ns,
            OperationalSaleOrder.public_id == sale_id.strip(),
        )
        .with_for_update()
    )
    if sale is None:
        raise OperationalSaleNotFoundError()

    loc = session.get(OrgLocation, sale.location_id)
    if loc is not None and scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    if sale.status == "CONFIRMED":
        raise OperationalSaleConflictError(
            "Đơn bán đã xác nhận xuất kho là bất biến và không thể hủy trực tiếp.",
            error_code="OPERATIONAL_SALE_IMMUTABLE",
        )
    if sale.status == "CANCELLED":
        return _load_sale_detail_response(
            session,
            source_namespace=ns,
            sale_public_id=sale.public_id,
            scope=scope,
            idempotent_replay=True,
        )

    now = _utc_now()
    sale.status = "CANCELLED"
    sale.cancel_reason = payload.reason
    sale.cancelled_by_user_id = current_user.id
    sale.cancelled_at = now
    sale.updated_at = now

    session.add(
        OperationalSaleEvent(
            public_id=_gen_id("opse"),
            operational_sale_id=sale.id,
            source_namespace=ns,
            event_type="CANCELLED",
            from_status="DRAFT",
            to_status="CANCELLED",
            summary_vi=f"Đã hủy đơn nháp {sale.sale_code}: {payload.reason}"[:500],
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    session.commit()
    session.expire_all()
    return _load_sale_detail_response(
        session,
        source_namespace=ns,
        sale_public_id=sale.public_id,
        scope=scope,
    )


@hide_cost_without_permission
def request_operational_sale_publish(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    sale_id: str,
    wake_worker: Callable[[], None] | None = None,
) -> OperationalSaleOrderDetail:
    """Idempotently trigger or retry Gold publication for a CONFIRMED operational sale without touching stock."""
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)

    sale = session.scalar(
        select(OperationalSaleOrder)
        .where(
            OperationalSaleOrder.source_namespace == ns,
            OperationalSaleOrder.public_id == sale_id.strip(),
        )
        .with_for_update()
    )
    if sale is None:
        raise OperationalSaleNotFoundError()

    loc = session.get(OrgLocation, sale.location_id)
    if loc is not None and scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    if sale.status != "CONFIRMED" or sale.linked_import_batch_id is None:
        raise OperationalSaleConflictError(
            "Chỉ đơn bán đã xác nhận xuất kho mới có thể đồng bộ lên báo cáo Tổng quan.",
            error_code="OPERATIONAL_SALE_NOT_CONFIRMED",
        )

    batch = session.scalar(
        select(SalesImportBatch)
        .where(SalesImportBatch.id == sale.linked_import_batch_id)
        .with_for_update()
    )
    if batch is None:
        raise OperationalSaleNotFoundError()

    if batch.publish_status == "PUBLISHED":
        session.rollback()
        return _load_sale_detail_response(
            session,
            source_namespace=ns,
            sale_public_id=sale.public_id,
            scope=scope,
            idempotent_replay=True,
        )

    active_job = session.scalar(
        select(SalesImportJob)
        .where(
            SalesImportJob.batch_id == batch.id,
            SalesImportJob.status.in_(("QUEUED", "RUNNING")),
        )
        .order_by(SalesImportJob.id.desc())
        .limit(1)
    )
    now = _utc_now()
    if active_job is None:
        batch.publish_status = "PENDING"
        batch.error_code = None
        batch.error_message = None
        batch.updated_at = now
        session.add(
            SalesImportJob(
                public_id=_gen_id("job"),
                batch_id=batch.id,
                job_type="PUBLISH_ONLY",
                status="QUEUED",
                checkpoint="DB_COMMITTED",
                attempt_count=0,
                max_attempts=3,
                snapshot_watermark=batch.snapshot_watermark,
                created_at=now,
                db_committed_at=now,
                updated_at=now,
            )
        )
        session.add(
            OperationalSaleEvent(
                public_id=_gen_id("opse"),
                operational_sale_id=sale.id,
                source_namespace=ns,
                event_type="PUBLISH_REQUESTED",
                from_status="CONFIRMED",
                to_status="CONFIRMED",
                summary_vi=f"Yêu cầu cập nhật báo cáo Tổng quan cho đơn {sale.sale_code}.",
                actor_user_id=current_user.id,
                created_at=now,
            )
        )
        session.commit()
    else:
        session.rollback()

    if wake_worker is not None:
        wake_worker()

    return _load_sale_detail_response(
        session,
        source_namespace=ns,
        sale_public_id=sale.public_id,
        scope=scope,
    )


def get_operational_sale_receipt(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    sale_id: str,
) -> OperationalSaleReceiptResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    detail = _load_sale_detail_response(
        session,
        source_namespace=ns,
        sale_public_id=sale_id.strip(),
        scope=scope,
    )
    org_prof = session.scalar(
        select(OrganizationProfile).where(OrganizationProfile.source_namespace == ns)
    )
    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == ns,
            OrgLocation.public_id == detail.location_id,
        )
    )
    is_official = detail.status == "CONFIRMED"
    doc_title = (
        "HÓA ĐƠN BÁN LẺ & PHIẾU XUẤT KHO"
        if is_official
        else (
            "PHIẾU BÁO GIÁ TẠM TÍNH (BẢN NHÁP — CHƯA XUẤT KHO)"
            if detail.status == "DRAFT"
            else "ĐƠN BÁN NHÁP ĐÃ HỦY (KHÔNG XUẤT KHO)"
        )
    )
    stock_note = (
        f"Đã xuất kho {len(detail.lines)} mặt hàng tại {detail.location_name}."
        if is_official
        else "Chứng từ chưa chốt xuất kho; tồn kho vật lý chưa thay đổi."
    )
    return OperationalSaleReceiptResponse(
        document_title_vi=doc_title,
        business_name=(
            org_prof.business_name
            if org_prof is not None
            else "Hệ thống bán lẻ Retail Decision AI"
        ),
        sale_id=detail.sale_id,
        sale_code=detail.sale_code,
        status=detail.status,
        is_official_confirmed_receipt=is_official,
        location_code=detail.location_code,
        location_name=detail.location_name,
        location_address=loc.address if loc is not None else None,
        sales_channel_snapshot=detail.sales_channel_snapshot,
        sale_date=detail.sale_date,
        printed_at=_utc_now(),
        confirmed_at=detail.confirmed_at,
        cashier_display_name=detail.confirmed_by_display_name or detail.created_by_display_name,
        customer_mode=detail.customer_mode,
        customer_display_label=detail.customer_display_label,
        external_customer_ref=detail.external_customer_ref,
        external_campaign_code=detail.external_campaign_code,
        currency=detail.currency,
        subtotal_amount=detail.subtotal_amount,
        line_discount_total_amount=detail.line_discount_total_amount,
        order_discount_amount=detail.order_discount_amount,
        total_discount_amount=detail.total_discount_amount,
        net_revenue_amount=detail.net_revenue_amount,
        tax_mode=detail.tax_mode,
        tax_rate_pct=detail.tax_rate_pct,
        tax_amount=detail.tax_amount,
        grand_total_amount=detail.grand_total_amount,
        payment_method=detail.payment_method,
        payment_status=detail.payment_status,
        collection_status=detail.collection_status,
        collected_amount=detail.collected_amount,
        outstanding_amount=detail.outstanding_amount,
        cash_received_amount=detail.cash_received_amount,
        change_due_amount=detail.change_due_amount,
        manual_payment_ref=detail.manual_payment_ref,
        stock_issue_summary_vi=stock_note,
        payment_disclaimer_vi=PAYMENT_DISCLAIMER_VI,
        lines=detail.lines,
    )
