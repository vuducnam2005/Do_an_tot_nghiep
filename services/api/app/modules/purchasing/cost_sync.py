"""Idempotent synchronization of logical product cost prices, supplier terms, and uncosted stock balances."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import secrets
from typing import Sequence

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.business_time import vietnam_date
from app.modules.auth.models import AuthUser
from app.modules.commerce.search_utils import invalidate_catalog_cache, normalize_vi
from app.modules.finance.models import StockCostDeclaration
from app.modules.inventory.models import StockBalance
from app.modules.inventory.service import _append_ledger_and_apply_balance
from app.modules.inventory.valuation import value_declared
from app.modules.products.models import Product, ProductPriceAudit
from app.modules.purchasing.models import Supplier, SupplierProductTerm

# Category cost-to-selling-price ratio bands (low, high) matching retail economics:
# - Group A (Staples, Rice, Oil, Seasoning, Milk & Beverages): 75% - 82% cost (18% - 25% gross margin)
# - Group B (Fresh, Frozen, Confectionery, Breakfast, Tea/Coffee): 70% - 77% cost (23% - 30% gross margin)
# - Group C (Personal Care, Oral/Hair, Home Cleaning, Baby, Pet, Household): 64% - 73% cost (27% - 36% gross margin)
_GROUP_C_KEYWORDS: tuple[str, ...] = (
    "cham soc",
    "rang mieng",
    "goi",
    "ve sinh",
    "hoa my pham",
    "me va be",
    "me & be",
    "em be",
    "thu cung",
    "van phong pham",
    "gia dung",
    "nha bep",
    "thoi trang",
    "suc khoe",
    "dien gia dung",
)

_GROUP_B_KEYWORDS: tuple[str, ...] = (
    "thuc pham tuoi",
    "tuoi",
    "dong lanh",
    "banh keo",
    "an nhanh",
    "an sang",
    "sua chua",
    "pho mai",
    "banh tuoi",
    "trai cay say",
    "hat dinh duong",
    "tra va ca phe",
    "ca phe",
    "dac san",
)

_GROUP_A_KEYWORDS: tuple[str, ...] = (
    "luong thuc",
    "gao",
    "ngu coc",
    "dau an",
    "gia vi",
    "xot",
    "sua",
    "do uong",
    "bia",
    "nuoc",
    "mi va thuc pham",
    "an lien",
    "do hop",
    "thuc pham kho",
)

_BAND_A = (Decimal("0.75"), Decimal("0.82"))
_BAND_B = (Decimal("0.70"), Decimal("0.77"))
_BAND_C = (Decimal("0.64"), Decimal("0.73"))
_BAND_DEFAULT = (Decimal("0.72"), Decimal("0.78"))


def resolve_category_cost_ratio_band(category_name: str | None) -> tuple[Decimal, Decimal]:
    """Return realistic retail (min_cost_ratio, max_cost_ratio) for a Vietnamese retail category."""
    norm = normalize_vi(category_name or "")
    if any(kw in norm for kw in _GROUP_C_KEYWORDS):
        return _BAND_C
    if any(kw in norm for kw in _GROUP_B_KEYWORDS):
        return _BAND_B
    if any(kw in norm for kw in _GROUP_A_KEYWORDS):
        return _BAND_A
    return _BAND_DEFAULT


def compute_logical_cost_price(
    selling_price: Decimal,
    *,
    category_name: str | None,
    product_key: str,
) -> Decimal:
    """Compute a deterministic, realistic VND cost price strictly within (0, selling_price)."""
    sell = Decimal(selling_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    if sell <= Decimal("0"):
        raise ValueError("Giá bán phải lớn hơn 0 để tính giá nhập hợp lý.")

    low, high = resolve_category_cost_ratio_band(category_name)
    digest = hashlib.sha256(f"cost-v1:{product_key}".encode("utf-8")).digest()
    fraction = Decimal(int.from_bytes(digest[:4], "big")) / Decimal(0xFFFFFFFF)
    ratio = low + (high - low) * fraction
    raw_cost = sell * ratio

    if sell >= Decimal("50000"):
        step = Decimal("500")
    elif sell >= Decimal("5000"):
        step = Decimal("100")
    elif sell >= Decimal("1000"):
        step = Decimal("50")
    else:
        step = Decimal("1")

    rounded = (raw_cost / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * step
    if rounded >= sell:
        rounded = sell - step
    if rounded <= Decimal("0"):
        rounded = max(Decimal("1"), (sell * Decimal("0.75")).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
    if rounded >= sell:
        rounded = max(Decimal("0.01"), sell - Decimal("1"))
    return rounded.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def suggest_reasonable_selling_price(
    cost_price: Decimal,
    *,
    category_name: str | None = None,
) -> Decimal:
    """Suggest a healthy VND selling price given a unit cost price and category."""
    cost = Decimal(cost_price)
    if cost <= Decimal("0"):
        return Decimal("0.00")
    low, high = resolve_category_cost_ratio_band(category_name)
    target_ratio = (low + high) / Decimal("2")
    raw_sell = cost / target_ratio
    step = Decimal("500") if raw_sell >= Decimal("20000") else Decimal("100")
    suggested = (raw_sell / step).quantize(Decimal("1"), rounding=ROUND_HALF_UP) * step
    if suggested <= cost:
        suggested = cost + step
    return suggested.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


@dataclass(frozen=True)
class LogicalCostSyncReport:
    source_namespace: str
    products_checked: int
    products_cost_updated: int
    terms_created: int
    terms_updated: int
    declarations_created: int
    balances_costed: int
    uncosted_units_declared: int
    skipped_missing_selling_price: int


def _pick_supplier_for_category(
    suppliers: Sequence[Supplier],
    category_name: str | None,
) -> Supplier | None:
    if not suppliers:
        return None
    norm_cat = normalize_vi(category_name or "")
    for sup in suppliers:
        norm_sup = normalize_vi(f"{sup.supplier_code} {sup.supplier_name}")
        for token in norm_cat.split():
            if len(token) >= 3 and token in norm_sup:
                return sup
    return suppliers[0]


def ensure_logical_product_costs(
    session: Session,
    *,
    source_namespace: str,
    actor_user_id: int | None = None,
    declare_uncosted_stock: bool = True,
    dry_run: bool = False,
) -> LogicalCostSyncReport:
    """Ensure every ACTIVE product has logical 0 < cost_price < selling_price, supplier terms, and verified opening cost.

    Idempotent: running again after convergence makes zero mutations.
    """
    now = datetime.now(timezone.utc)
    today = vietnam_date(now)

    resolved_actor_id = actor_user_id
    if resolved_actor_id is None:
        admin_user = session.scalar(
            select(AuthUser)
            .where(AuthUser.is_active.is_(True))
            .order_by(AuthUser.is_admin.desc(), AuthUser.id.asc())
            .limit(1)
        )
        resolved_actor_id = admin_user.id if admin_user is not None else None

    products = (
        session.scalars(
            select(Product)
            .options(joinedload(Product.category))
            .where(
                Product.source_namespace == source_namespace,
                Product.status == "ACTIVE",
            )
            .order_by(Product.id.asc())
        )
        .unique()
        .all()
    )
    active_suppliers = list(
        session.scalars(
            select(Supplier)
            .where(
                Supplier.source_namespace == source_namespace,
                Supplier.status == "ACTIVE",
            )
            .order_by(Supplier.id.asc())
        ).all()
    )

    existing_terms = list(
        session.scalars(
            select(SupplierProductTerm).where(
                SupplierProductTerm.source_namespace == source_namespace,
                SupplierProductTerm.is_active.is_(True),
            )
        ).all()
    )
    terms_by_pid: dict[int, list[SupplierProductTerm]] = {}
    for t in existing_terms:
        terms_by_pid.setdefault(t.product_id, []).append(t)

    products_cost_updated = 0
    terms_created = 0
    terms_updated = 0
    skipped_missing_sell = 0
    valid_cost_by_pid: dict[int, Decimal] = {}

    for prod in products:
        sell = prod.selling_price
        if sell is None or sell <= Decimal("0"):
            skipped_missing_sell += 1
            continue

        cat_name = prod.category.name if prod.category else None
        cur_cost = prod.cost_price
        needs_cost_fix = cur_cost is None or cur_cost <= Decimal("0") or cur_cost >= sell

        if needs_cost_fix:
            logical_cost = compute_logical_cost_price(
                sell,
                category_name=cat_name,
                product_key=f"{source_namespace}:{prod.external_product_id}",
            )
            products_cost_updated += 1
            if not dry_run:
                old_cost = prod.cost_price
                prod.cost_price = logical_cost
                prod.updated_at = now
                if resolved_actor_id is not None:
                    prod.updated_by_user_id = resolved_actor_id
                session.add(
                    ProductPriceAudit(
                        public_id=f"paud_{secrets.token_hex(10)}",
                        source_namespace=source_namespace,
                        product_id=prod.id,
                        price_field="BASE_COST_PRICE",
                        old_price=old_cost,
                        new_price=logical_cost,
                        currency=prod.currency or "VND",
                        reason="Chuẩn hóa giá nhập (giá vốn) hợp lý theo nhóm hàng",
                        changed_by_user_id=resolved_actor_id,
                        created_at=now,
                    )
                )
            effective_cost = logical_cost
        else:
            effective_cost = Decimal(cur_cost).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

        valid_cost_by_pid[prod.id] = effective_cost

        # Sync active supplier terms
        prod_terms = terms_by_pid.get(prod.id, [])
        if not prod_terms and active_suppliers:
            sup = _pick_supplier_for_category(active_suppliers, cat_name)
            if sup is not None:
                conv = (
                    max(1, int(prod.unit_conversion_factor))
                    if prod.purchase_unit and prod.unit_conversion_factor
                    else 1
                )
                p_unit = (prod.purchase_unit or prod.unit or "đơn vị").strip() or "đơn vị"
                b_unit = (prod.unit or "đơn vị").strip() or "đơn vị"
                contract_price = (effective_cost * Decimal(conv)).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                terms_created += 1
                if not dry_run:
                    session.add(
                        SupplierProductTerm(
                            public_id=f"spt_{secrets.token_hex(10)}",
                            source_namespace=source_namespace,
                            supplier_id=sup.id,
                            product_id=prod.id,
                            purchase_unit=p_unit,
                            base_stock_unit=b_unit,
                            unit_conversion_factor=conv,
                            contract_unit_price=contract_price,
                            lead_time_days=int(sup.default_lead_time_days or 2),
                            moq_purchase_units=1,
                            order_multiple_purchase_units=1,
                            is_preferred=True,
                            is_active=True,
                            notes="Đồng bộ giá nhập chuẩn từ danh mục",
                            created_by_user_id=resolved_actor_id,
                            updated_by_user_id=resolved_actor_id,
                            created_at=now,
                            updated_at=now,
                        )
                    )
        else:
            has_preferred = any(t.is_preferred for t in prod_terms)
            if not has_preferred and not dry_run:
                prod_terms[0].is_preferred = True
                prod_terms[0].updated_by_user_id = resolved_actor_id
                prod_terms[0].updated_at = now
                terms_updated += 1
            for term in prod_terms:
                conv = max(1, int(term.unit_conversion_factor))
                term_base = Decimal(term.contract_unit_price) / Decimal(conv)
                if term.contract_unit_price <= Decimal("0") or term_base >= sell:
                    new_contract = (effective_cost * Decimal(conv)).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                    terms_updated += 1
                    if not dry_run:
                        term.contract_unit_price = new_contract
                        term.updated_by_user_id = resolved_actor_id
                        term.updated_at = now

    declarations_created = 0
    balances_costed = 0
    uncosted_units_declared = 0

    if declare_uncosted_stock and resolved_actor_id is not None and valid_cost_by_pid:
        uncosted_balances = list(
            session.scalars(
                select(StockBalance)
                .where(
                    StockBalance.source_namespace == source_namespace,
                    StockBalance.product_id.in_(list(valid_cost_by_pid.keys())),
                    StockBalance.on_hand_quantity > StockBalance.verified_costed_quantity,
                )
                .order_by(StockBalance.product_id.asc(), StockBalance.location_id.asc())
            ).all()
        )
        by_pid: dict[int, list[StockBalance]] = {}
        for bal in uncosted_balances:
            by_pid.setdefault(bal.product_id, []).append(bal)

        prod_by_id = {p.id: p for p in products}
        for pid, bals in by_pid.items():
            unit_cost = valid_cost_by_pid[pid]
            prod = prod_by_id[pid]
            unit_label = (prod.unit or "đơn vị").strip() or "đơn vị"
            total_uncosted = sum(
                int(b.on_hand_quantity) - int(b.verified_costed_quantity or 0) for b in bals
            )
            if total_uncosted <= 0:
                continue
            declarations_created += 1
            balances_costed += len(bals)
            uncosted_units_declared += total_uncosted

            if dry_run:
                continue

            idem_key = f"sync_cost:{source_namespace}:{pid}:{today.isoformat()}:{secrets.token_hex(4)}"[:64]
            req_hash = hashlib.sha256(f"{source_namespace}:{pid}:{unit_cost}:{total_uncosted}".encode("utf-8")).hexdigest()
            decl = StockCostDeclaration(
                public_id=f"scd_{secrets.token_hex(8)}",
                declaration_code=f"KGV-{today:%Y%m%d}-{secrets.token_hex(4).upper()}",
                source_namespace=source_namespace,
                product_id=pid,
                status="POSTED",
                unit_cost=unit_cost,
                evidence_reference="CHUAN-HOA-GIA-VON",
                evidence_date=today,
                reason="Đồng bộ giá vốn xác thực theo bảng giá nhập chuẩn của danh mục sản phẩm",
                idempotency_key=idem_key,
                request_hash=req_hash,
                created_by_user_id=resolved_actor_id,
                created_at=now,
            )
            session.add(decl)
            session.flush()
            for bal in bals:
                uncosted_qty = int(bal.on_hand_quantity) - int(bal.verified_costed_quantity or 0)
                if uncosted_qty <= 0:
                    continue
                _append_ledger_and_apply_balance(
                    session,
                    balance=bal,
                    movement_type="COST_DECLARATION",
                    quantity_delta=0,
                    reference_doc_type="COST_DECLARATION",
                    reference_doc_id=decl.public_id,
                    reference_code=decl.declaration_code,
                    reason=f"Chuẩn hóa giá vốn {uncosted_qty} {unit_label} theo bảng giá nhập chuẩn",
                    actor_user_id=resolved_actor_id,
                    occurred_at=now,
                    valuation=value_declared(uncosted_qty, unit_cost),
                )

    if not dry_run:
        session.commit()
        invalidate_catalog_cache(source_namespace)

    return LogicalCostSyncReport(
        source_namespace=source_namespace,
        products_checked=len(products),
        products_cost_updated=products_cost_updated,
        terms_created=terms_created,
        terms_updated=terms_updated,
        declarations_created=declarations_created,
        balances_costed=balances_costed,
        uncosted_units_declared=uncosted_units_declared,
        skipped_missing_selling_price=skipped_missing_sell,
    )


def ensure_supplier_terms_coverage(
    session: Session,
    *,
    source_namespace: str,
    actor_user_id: int | None = None,
    declare_uncosted_stock: bool = False,
) -> LogicalCostSyncReport:
    """Idempotent helper guaranteeing every ACTIVE product has a preferred SupplierProductTerm & valid cost_price."""
    return ensure_logical_product_costs(
        session,
        source_namespace=source_namespace,
        actor_user_id=actor_user_id,
        declare_uncosted_stock=declare_uncosted_stock,
        dry_run=False,
    )
