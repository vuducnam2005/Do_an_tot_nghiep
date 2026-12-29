"""Transactional inventory ledger service, opening cutover, stocktakes, transfers, and adjustments."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, time, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import math
import re
import secrets
from typing import Any, Callable, Iterable, Sequence

from sqlalchemy import and_, case, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, object_session, selectinload

from app.core.business_time import VIETNAM_TZ, vietnam_date
from app.core.config import Settings
from app.core.errors import (
    AppServiceError,
    InsufficientStockError,
    InvalidStockOperationError,
    LocationAccessDeniedError,
    RolePermissionDeniedError,
    StockConflictError,
    StockNotFoundError,
)
from app.modules.audit.writer import record_central_audit_event
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.commerce.search_utils import invalidate_catalog_cache, normalize_vi
from app.modules.products.profitability import user_can_view_cost
from app.modules.inventory.models import (
    StockAdjustmentDoc,
    StockAdjustmentDocLine,
    StockBalance,
    StockCutoverLine,
    StockCutoverRun,
    StockLedgerEntry,
    StockTransfer,
    StockTransferLine,
    StockTransferLineLot,
    StockTransferReceipt,
    StockTransferReceiptLine,
    StocktakeLine,
    StocktakeSession,
)
from app.modules.inventory.lot_flow import (
    ArrivedPart,
    LotStock,
    add_lots_in_tx,
    arrived_shares,
    in_transit,
    line_in_transit,
    lot_label,
    lot_stock_map,
    lots_moved_by,
    lots_that_may_leave,
    sellable_units,
    require_same_dates,
    split_arrival,
)
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.lot_service import business_today_vn, reconcile_lots_on_outbound_in_tx
from app.modules.inventory.valuation import (
    StockValuation,
    cumulative_share,
    value_proportional_issue,
    value_receipt,
    value_reversal_out,
)
from app.modules.inventory.schemas import (
    AdjustmentDocLineInput,
    CreateAdjustmentDocRequest,
    CreateStocktakeRequest,
    CancelTransferRequest,
    CreateTransferRequest,
    CutoverResponse,
    DashboardInventoryAlertItem,
    DashboardInventoryOverviewSummary,
    DashboardOverduePurchaseOrderItem,
    DispatchTransferRequest,
    LedgerStockLevelFilter,
    PostStocktakeRequest,
    QuickExecuteTransferRequest,
    QuickExecuteTransferResponse,
    ReceiveTransferRequest,
    TransferLotOption,
    TransferLotOptionsLine,
    TransferLotOptionsResponse,
    TransferReceiptLineInput,
    ReverseAdjustmentDocRequest,
    StageCutoverRequest,
    StockAdjustmentDocItem,
    StockAdjustmentDocLineItem,
    StockAdjustmentDocsListResponse,
    StockBalanceDetailResponse,
    StockBalancePurchaseReceiptLinkItem,
    StockBalanceReceiptLinkItem,
    StockBalanceRow,
    StockBalancesListResponse,
    StockCutoverLineItem,
    StockCutoverRunSummary,
    StockLedgerMovementItem,
    StockLocationOption,
    StockMovementsListResponse,
    StockReconcileLocationCheck,
    StockReconcileResponse,
    StockSnapshotHistoryEntry,
    StockTransferItem,
    StockTransferLineItem,
    StockTransferLotItem,
    StockTransferListResponse,
    StockTransferReceiptItem,
    StockTransferReceiptLineItem,
    StockWorkspaceResponse,
    StocktakeConflict,
    StocktakeConflictLine,
    StocktakeConflictMovement,
    StocktakeLineItem,
    StocktakeListResponse,
    StocktakeSessionItem,
)
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.products.models import (
    InventoryImportBatch,
    InventoryItem,
    InventoryLocationStock,
    InventorySnapshotRecord,
    Product,
    ProductCategory,
)
from app.modules.products.repository import resolve_product_by_identifier
from app.modules.products.schemas import format_decimal_amount
from app.modules.sales.profiles import resolve_sales_source_profile

UNVERIFIED_COST_NOTE_VI = (
    "Số dư mở sổ không tự gắn giá vốn kiểm chứng (chờ hóa đơn nhập từ nhà cung cấp); "
    "giá vốn ở danh mục sản phẩm chỉ mang tính tham chiếu."
)
TURNOVER_DEFERRED_NOTE_VI = (
    "Chỉ số vòng quay tồn kho theo giá vốn sẽ được mở khi có giá vốn nhập thực tế "
    "và sổ xuất bán hàng ở các bước cung ứng – tài chính kế tiếp."
)
SUPPLIER_RECEIPT_DEFERRED_NOTE_VI = (
    "Phân hệ Nhà cung cấp, đơn mua hàng và phiếu nhận hàng nhập kho có giá vốn thực tế đã được kích hoạt tại màn hình Mua hàng & nhà cung cấp."
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _gen_code(prefix: str, now: datetime) -> str:
    return f"{prefix}-{now.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"


def _lock_namespace(session: Session, key_tag: str) -> None:
    digest = hashlib.sha256(key_tag.encode("utf-8")).digest()
    lock_key = int.from_bytes(digest[:8], "big", signed=True)
    session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": lock_key})


def _classify_stock_status(
    qty: int,
    reorder_level: int | None,
) -> str:
    if qty <= 0:
        return "OUT_OF_STOCK"
    if reorder_level is None:
        return "THRESHOLD_NOT_SET"
    if qty <= reorder_level:
        return "LOW_STOCK"
    return "IN_STOCK"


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


def _load_locations_map(
    session: Session,
    *,
    source_namespace: str,
) -> dict[int, OrgLocation]:
    rows = session.scalars(
        select(OrgLocation)
        .where(OrgLocation.source_namespace == source_namespace)
        .order_by(OrgLocation.is_system_unknown.asc(), OrgLocation.location_name.asc(), OrgLocation.id.asc())
    ).all()
    return {loc.id: loc for loc in rows}


def _resolve_location_by_public_id(
    session: Session,
    *,
    source_namespace: str,
    location_id: str,
) -> OrgLocation:
    cleaned = location_id.strip()
    loc = session.scalar(
        select(OrgLocation).where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.public_id == cleaned,
        )
    )
    if loc is None:
        raise StockNotFoundError("Không tìm thấy đơn vị hoặc kho tương ứng.")
    return loc


def _resolve_user_names(
    session: Session,
    user_ids: Iterable[int | None],
) -> dict[int, str]:
    clean_ids = sorted({uid for uid in user_ids if uid is not None})
    if not clean_ids:
        return {}
    rows = session.scalars(select(AuthUser).where(AuthUser.id.in_(clean_ids))).all()
    return {u.id: u.display_name for u in rows}


def _resolve_products_by_refs(
    session: Session,
    *,
    source_namespace: str,
    refs: Sequence[str],
) -> dict[str, Product]:
    resolved: dict[str, Product] = {}
    for ref in refs:
        key = ref.strip()
        if key not in resolved:
            resolved[key] = resolve_product_by_identifier(
                session,
                source_namespace=source_namespace,
                product_ref=key,
            )
    return resolved


def has_applied_cutover(session: Session, *, source_namespace: str) -> bool:
    run = session.scalar(
        select(StockCutoverRun.id).where(
            StockCutoverRun.source_namespace == source_namespace,
            StockCutoverRun.status == "APPLIED",
        )
    )
    return run is not None


def _ensure_and_lock_balances(
    session: Session,
    *,
    source_namespace: str,
    pairs: Sequence[tuple[int, int]],
    now: datetime,
    cutover_snapshot_date: date | None = None,
) -> dict[tuple[int, int], StockBalance]:
    """Ensure rows exist via ON CONFLICT DO NOTHING, then lock in deterministic (location_id, product_id) order."""
    sorted_pairs = sorted(set(pairs))
    if not sorted_pairs:
        return {}

    prod_ids = sorted({pid for _, pid in sorted_pairs})
    prod_rows = session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()
    reorder_by_pid = {p.id: p.reorder_point for p in prod_rows}

    values = [
        {
            "source_namespace": source_namespace,
            "location_id": loc_id,
            "product_id": pid,
            "opening_quantity": 0,
            "posted_movements_net": 0,
            "on_hand_quantity": 0,
            "reserved_quantity": 0,
            "inbound_in_transit_quantity": 0,
            "outbound_in_transit_quantity": 0,
            "pending_po_inbound_quantity": 0,
            "verified_costed_quantity": 0,
            "verified_cost_pool_amount": Decimal("0.00"),
            "latest_verified_unit_cost": None,
            "reorder_level": reorder_by_pid.get(pid),
            "cutover_snapshot_date": cutover_snapshot_date,
            "updated_at": now,
        }
        for loc_id, pid in sorted_pairs
    ]
    session.flush()
    # One row per execution, not one long VALUES list: a stock file may list 10,000 balances of 18 values each, and
    # PostgreSQL takes at most 65,535 values in one statement.
    session.execute(
        pg_insert(StockBalance.__table__).on_conflict_do_nothing(constraint="uq_stock_balances_ns_loc_prod"), values
    )

    pids_by_loc: dict[int, list[int]] = {}
    for loc_id, pid in sorted_pairs:
        pids_by_loc.setdefault(loc_id, []).append(pid)
    filters = [
        and_(StockBalance.location_id == loc_id, StockBalance.product_id.in_(pids)) for loc_id, pids in pids_by_loc.items()
    ]
    locked = (
        session.execute(
            select(StockBalance)
            .where(StockBalance.source_namespace == source_namespace, or_(*filters))
            .order_by(StockBalance.location_id.asc(), StockBalance.product_id.asc())
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        .scalars()
        .all()
    )
    return {(row.location_id, row.product_id): row for row in locked}


_VERIFIED_QTY_TAG_RE = re.compile(r"\(SL giá vốn xác thực:\s*(\d+)/(\d+)\)")


def _parse_verified_qty_ratio(reason: str | None) -> Decimal:
    if not reason:
        return Decimal("1")
    matched = _VERIFIED_QTY_TAG_RE.search(reason)
    if matched:
        num = int(matched.group(1))
        den = int(matched.group(2))
        if den > 0:
            return Decimal(num) / Decimal(den)
    return Decimal("1")


def _value_coming_back(issued: StockLedgerEntry | None, *, already: int, quantity: int) -> StockValuation | None:
    """Cost of units that arrive after an earlier issue (transfer or write-off), taken from what left with them.

    `already` is how many of those units arrived before, so several partial receipts add up to the amount sent.
    """
    if issued is None or issued.cost_basis_status != "VERIFIED_RECEIPT_COST" or issued.unit_cost is None:
        return None
    whole, unit_cost = -int(issued.quantity_delta), Decimal(issued.unit_cost)
    if issued.cost_value_delta is not None and issued.verified_quantity_delta is not None:
        proven, value = -int(issued.verified_quantity_delta), -Decimal(issued.cost_value_delta)
    else:  # rows older than migration 20261231_0064 keep the proven share only in their reason text
        proven = int((whole * _parse_verified_qty_ratio(issued.reason)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        value = proven * unit_cost
    if proven <= 0:
        return None
    before = int(cumulative_share(Decimal(proven), whole, 0, already))
    now = int(cumulative_share(Decimal(proven), whole, already, quantity))
    return value_receipt(
        quantity,
        unit_cost,
        verified_quantity=now,
        value=cumulative_share(value, proven, before, now, Decimal("0.01")),
    )


def _append_ledger_and_apply_balance(
    session: Session,
    *,
    balance: StockBalance,
    movement_type: str,
    quantity_delta: int,
    reference_doc_type: str,
    reference_doc_id: str,
    reference_code: str,
    reason: str,
    actor_user_id: int | None,
    occurred_at: datetime,
    counterparty_location_id: int | None = None,
    idempotency_key: str | None = None,
    unit_cost: Decimal | None = None,
    cost_basis_status: str = "NOT_APPLICABLE_NO_COST",
    valuation: StockValuation | None = None,
    lots_out: Sequence[tuple[int, int]] | None = None,
) -> StockLedgerEntry:
    """Write one ledger row and change the balance with it. Only `valuation` can change the verified cost.

    `lots_out` names the (lot id, quantity) pairs that leave; without it the lot that expires first goes first.
    """
    before_qty = int(balance.on_hand_quantity)
    after_qty = before_qty + int(quantity_delta)
    if after_qty < 0:
        raise InsufficientStockError(
            "Số lượng tồn kho khả dụng tại địa điểm này không đủ để thực hiện giao dịch."
        )
    if after_qty < int(balance.reserved_quantity):
        raise InsufficientStockError(
            "Không thể giảm tồn kho xuống thấp hơn số lượng đang giữ chỗ."
        )

    balance.posted_movements_net = int(balance.posted_movements_net) + int(quantity_delta)
    balance.on_hand_quantity = after_qty
    if quantity_delta:
        balance.last_movement_at = occurred_at
    balance.updated_at = occurred_at

    value_before = Decimal(balance.verified_cost_pool_amount or Decimal("0.00"))
    verified_delta, value_delta, difference = 0, Decimal("0.00"), Decimal("0.00")
    if valuation is not None:
        if valuation.quantity != abs(int(quantity_delta)):
            raise ValueError("The valuation belongs to a different quantity than this ledger row.")
        unit_cost, cost_basis_status = valuation.unit_cost, valuation.status
        difference = valuation.difference
        sign = -1 if quantity_delta < 0 else 1  # a declared cost moves no goods, only money
        verified_delta, value_delta = sign * valuation.verified_quantity, sign * valuation.value
        balance.verified_costed_quantity = int(balance.verified_costed_quantity or 0) + verified_delta
        balance.verified_cost_pool_amount = value_before + value_delta
        if verified_delta > 0 and (valuation.replaces_latest_cost or balance.latest_verified_unit_cost is None):
            balance.latest_verified_unit_cost = unit_cost

    entry_unit_cost = (
        unit_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if unit_cost is not None
        else None
    )

    entry = StockLedgerEntry(
        public_id=_gen_id("sled"),
        source_namespace=balance.source_namespace,
        location_id=balance.location_id,
        product_id=balance.product_id,
        movement_type=movement_type,
        quantity_before=before_qty,
        quantity_delta=int(quantity_delta),
        quantity_after=after_qty,
        unit_cost=entry_unit_cost,
        cost_basis_status=cost_basis_status,
        verified_quantity_delta=verified_delta,
        cost_value_before=value_before,
        cost_value_delta=value_delta,
        cost_value_after=value_before + value_delta,
        cost_difference_amount=difference,
        reference_doc_type=reference_doc_type,
        reference_doc_id=reference_doc_id,
        reference_code=reference_code,
        counterparty_location_id=counterparty_location_id,
        reason=reason[:500],
        idempotency_key=idempotency_key,
        created_by_user_id=actor_user_id,
        occurred_at=occurred_at,
        created_at=occurred_at,
    )
    session.add(entry)
    if int(quantity_delta) < 0:
        session.flush()
        reconcile_lots_on_outbound_in_tx(
            session,
            balance=balance,
            stock_ledger_entry=entry,
            outbound_qty=abs(int(quantity_delta)),
            movement_type=movement_type,
            actor_user_id=actor_user_id,
            occurred_at=occurred_at,
            chosen=lots_out,
        )
    return entry


# Products share this many locks: a stock file may list the whole catalog, and PostgreSQL has room for ~6,400 in all.
_STOCK_TOTAL_LOCKS = 256


def lock_stock_totals_in_tx(session: Session, *, source_namespace: str, product_ids: Iterable[int]) -> None:
    """Hold the totals of these products until commit; everything that writes them comes through here first.

    One transaction takes its locks in this order: StockBalance rows, stock totals (one call, lock number order), the
    sales watermark, the audit chain. Taking them the other way round deadlocks with a sale.
    """
    for number in sorted({pid % _STOCK_TOTAL_LOCKS for pid in product_ids}):
        _lock_namespace(session, f"stock-totals|{source_namespace}|{number}")


def _sync_legacy_projections_for_products_in_tx(
    session: Session,
    *,
    source_namespace: str,
    product_ids: Iterable[int],
    actor_user_id: int | None,
    now: datetime,
) -> None:
    """Keep legacy InventoryLocationStock and InventoryItem synchronized 1:1 from authoritative StockBalance."""
    sorted_pids = sorted(set(product_ids))
    if not sorted_pids:
        return
    lock_stock_totals_in_tx(session, source_namespace=source_namespace, product_ids=sorted_pids)

    loc_map = _load_locations_map(session, source_namespace=source_namespace)
    # Read after the lock and past the session cache: another branch may have committed while this one waited.
    bal_rows = (
        session.execute(
            select(StockBalance)
            .where(
                StockBalance.source_namespace == source_namespace,
                StockBalance.product_id.in_(sorted_pids),
            )
            .order_by(StockBalance.product_id.asc(), StockBalance.location_id.asc())
            .execution_options(populate_existing=True)
        )
        .scalars()
        .all()
    )

    total_by_pid: dict[int, int] = {pid: 0 for pid in sorted_pids}
    by_pid_locname: dict[tuple[int, str], tuple[int, int | None, date | None]] = {}
    for bal in bal_rows:
        total_by_pid[bal.product_id] = total_by_pid.get(bal.product_id, 0) + int(bal.on_hand_quantity)
        loc = loc_map.get(bal.location_id)
        if loc is None:
            continue
        if loc.is_system_unknown:
            # Keep UNKNOWN balance inside StockBalance cleanly; only map legacy_loc if explicit snapshot exists.
            continue
        legacy_name = loc.legacy_inventory_location or loc.location_name
        key = (bal.product_id, legacy_name)
        prev_qty, prev_reorder, prev_date = by_pid_locname.get(key, (0, None, None))
        by_pid_locname[key] = (
            prev_qty + int(bal.on_hand_quantity),
            bal.reorder_level if bal.reorder_level is not None else prev_reorder,
            bal.cutover_snapshot_date or prev_date,
        )

    existing_loc_rows = (
        session.execute(
            select(InventoryLocationStock)
            .where(
                InventoryLocationStock.source_namespace == source_namespace,
                InventoryLocationStock.product_id.in_(sorted_pids),
            )
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        .scalars()
        .all()
    )
    loc_by_pid_name = {(r.product_id, r.location): r for r in existing_loc_rows}

    prod_rows = session.scalars(select(Product).where(Product.id.in_(sorted_pids))).all()
    prod_by_id = {p.id: p for p in prod_rows}

    for (pid, loc_name), (qty_val, reorder_lvl, snap_dt) in by_pid_locname.items():
        existing_row = loc_by_pid_name.get((pid, loc_name))
        if existing_row is not None:
            existing_row.quantity_on_hand = qty_val
            existing_row.updated_at = now
        else:
            prod = prod_by_id.get(pid)
            session.add(
                InventoryLocationStock(
                    source_namespace=source_namespace,
                    product_id=pid,
                    location=loc_name,
                    snapshot_date=snap_dt or vietnam_date(now),
                    quantity_on_hand=qty_val,
                    reorder_level=reorder_lvl if reorder_lvl is not None else (prod.reorder_point if prod else None),
                    unit=prod.unit if prod else None,
                    currency=prod.currency if prod else "VND",
                    updated_at=now,
                )
            )

    locked_invs = (
        session.execute(
            select(InventoryItem)
            .where(
                InventoryItem.source_namespace == source_namespace,
                InventoryItem.product_id.in_(sorted_pids),
            )
            .order_by(InventoryItem.product_id.asc())
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        .scalars()
        .all()
    )
    inv_by_pid = {inv.product_id: inv for inv in locked_invs}

    for pid in sorted_pids:
        new_qty = total_by_pid.get(pid, 0)
        inv = inv_by_pid.get(pid)
        if inv is None:
            session.add(
                InventoryItem(
                    product_id=pid,
                    source_namespace=source_namespace,
                    on_hand_quantity=new_qty,
                    last_adjusted_at=now,
                    last_adjusted_by_user_id=actor_user_id,
                    updated_at=now,
                )
            )
        else:
            inv.on_hand_quantity = new_qty
            inv.last_adjusted_at = now
            inv.last_adjusted_by_user_id = actor_user_id
            inv.updated_at = now


def _cutover_to_summary(run: StockCutoverRun) -> StockCutoverRunSummary:
    return StockCutoverRunSummary(
        cutover_id=run.public_id,
        cutover_code=run.cutover_code,
        status=run.status,  # type: ignore[arg-type]
        reconcile_status=run.reconcile_status,  # type: ignore[arg-type]
        snapshot_date=run.snapshot_date,
        locations_count=run.locations_count,
        products_count=run.products_count,
        total_snapshot_qty=run.total_snapshot_qty,
        total_inventory_item_qty=run.total_inventory_item_qty,
        unmapped_locations_count=run.unmapped_locations_count,
        unknown_bucket_qty=run.unknown_bucket_qty,
        historical_sales_deducted=bool(run.historical_sales_deducted),
        opening_cost_status="UNVERIFIED_OPENING_COST",
        notes=run.notes,
        staged_at=run.staged_at,
        applied_at=run.applied_at,
    )


def _cutover_line_to_item(
    line: StockCutoverLine,
    *,
    loc: OrgLocation | None,
    prod: Product | None,
) -> StockCutoverLineItem:
    return StockCutoverLineItem(
        location_id=loc.public_id if loc else "",
        location_name=loc.location_name if loc else line.raw_snapshot_location,
        product_id=prod.public_id if prod else "",
        external_product_id=prod.external_product_id if prod else str(line.product_id),
        product_name=prod.product_name if prod else str(line.product_id),
        raw_snapshot_location=line.raw_snapshot_location,
        mapping_status=line.mapping_status,  # type: ignore[arg-type]
        snapshot_date=line.snapshot_date,
        opening_quantity=line.opening_quantity,
        reorder_level=line.reorder_level,
        unit_cost=format_decimal_amount(line.unit_cost),
        reference_catalog_cost=format_decimal_amount(line.reference_catalog_cost),
    )


def get_cutover_status(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> CutoverResponse:
    profile = resolve_sales_source_profile(settings, None)
    _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    run = session.scalar(
        select(StockCutoverRun)
        .options(selectinload(StockCutoverRun.lines))
        .where(StockCutoverRun.source_namespace == profile.source_namespace)
        .order_by(
            case((StockCutoverRun.status == "APPLIED", 0), (StockCutoverRun.status == "STAGED", 1), else_=2),
            StockCutoverRun.staged_at.desc(),
            StockCutoverRun.id.desc(),
        )
        .limit(1)
    )
    if run is None:
        return CutoverResponse(cutover=None, lines_preview=[], issues=[])

    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)
    prod_ids = [line.product_id for line in run.lines[:40]]
    prods = (
        {p.id: p for p in session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()}
        if prod_ids
        else {}
    )
    issues: list[str] = []
    if run.reconcile_summary_json:
        try:
            issues = list(json.loads(run.reconcile_summary_json).get("issues", []))
        except (ValueError, TypeError):
            issues = []

    preview = [
        _cutover_line_to_item(line, loc=loc_map.get(line.location_id), prod=prods.get(line.product_id))
        for line in run.lines[:40]
    ]
    return CutoverResponse(cutover=_cutover_to_summary(run), lines_preview=preview, issues=issues)


def stage_opening_cutover(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: StageCutoverRequest,
) -> CutoverResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Chỉ quản trị viên hoặc quản lý phạm vi toàn hệ thống mới có quyền chuẩn bị mở sổ tồn kho."
        )

    _lock_namespace(session, f"cutover:{profile.source_namespace}")
    already_applied = session.scalar(
        select(StockCutoverRun).where(
            StockCutoverRun.source_namespace == profile.source_namespace,
            StockCutoverRun.status == "APPLIED",
        )
    )
    if already_applied is not None:
        raise StockConflictError(
            "Không gian dữ liệu này đã hoàn tất mở sổ tồn kho. Không thể tạo kỳ mở sổ mới đè lên lịch sử.",
            error_code="STOCK_CUTOVER_ALREADY_APPLIED",
        )

    # Cancel earlier STAGED runs cleanly before staging fresh reconciliation
    old_staged = session.scalars(
        select(StockCutoverRun).where(
            StockCutoverRun.source_namespace == profile.source_namespace,
            StockCutoverRun.status == "STAGED",
        )
    ).all()
    for prev in old_staged:
        prev.status = "CANCELLED"

    loc_rows = list(
        session.scalars(
            select(OrgLocation)
            .where(OrgLocation.source_namespace == profile.source_namespace)
            .order_by(OrgLocation.id.asc())
        ).all()
    )
    unknown_loc = next((r for r in loc_rows if bool(r.is_system_unknown)), None)
    by_legacy = {
        r.legacy_inventory_location.strip().casefold(): r
        for r in loc_rows
        if r.legacy_inventory_location
    }
    by_name = {r.location_name.strip().casefold(): r for r in loc_rows}
    by_code = {r.location_code.strip().casefold(): r for r in loc_rows}

    prod_rows = session.execute(
        select(Product, InventoryItem)
        .outerjoin(InventoryItem, InventoryItem.product_id == Product.id)
        .where(Product.source_namespace == profile.source_namespace)
        .order_by(Product.id.asc())
    ).all()
    if not prod_rows:
        raise StockConflictError(
            "Chưa có sản phẩm trong danh mục để chuẩn bị mở sổ tồn kho.",
            error_code="STOCK_CUTOVER_NO_PRODUCTS",
        )

    item_qty_by_pid = {p.id: int(inv.on_hand_quantity) if inv is not None else 0 for p, inv in prod_rows}
    prod_by_id = {p.id: p for p, _ in prod_rows}
    total_item_qty = sum(item_qty_by_pid.values())

    snap_rows = session.scalars(
        select(InventoryLocationStock)
        .where(InventoryLocationStock.source_namespace == profile.source_namespace)
        .order_by(InventoryLocationStock.product_id.asc(), InventoryLocationStock.id.asc())
    ).all()

    aggregated: dict[tuple[int, int], dict[str, object]] = {}
    unmapped_raw: set[str] = set()
    unknown_bucket_qty = 0
    snapshot_sum_by_pid: dict[int, int] = {}
    max_snap_date: date | None = None
    issues: list[str] = []

    for s in snap_rows:
        pid = int(s.product_id)
        qty = int(s.quantity_on_hand)
        raw_loc = str(s.location)
        norm_loc = raw_loc.strip().casefold()
        if max_snap_date is None or s.snapshot_date > max_snap_date:
            max_snap_date = s.snapshot_date

        matched = by_legacy.get(norm_loc) or by_name.get(norm_loc) or by_code.get(norm_loc)
        mapping_status = "VERIFIED_LOCATION"
        if matched is None:
            unmapped_raw.add(raw_loc)
            if unknown_loc is None:
                issues.append(f"Địa điểm '{raw_loc}' chưa ánh xạ vào đơn vị nào và thiếu nhóm UNKNOWN.")
                continue
            matched = unknown_loc
            mapping_status = "UNMAPPED_TO_UNKNOWN"
            unknown_bucket_qty += qty

        snapshot_sum_by_pid[pid] = snapshot_sum_by_pid.get(pid, 0) + qty
        key = (matched.id, pid)
        if key in aggregated:
            aggregated[key]["opening_quantity"] = int(aggregated[key]["opening_quantity"]) + qty  # type: ignore[arg-type]
        else:
            prod = prod_by_id.get(pid)
            aggregated[key] = {
                "location_id": matched.id,
                "product_id": pid,
                "raw_snapshot_location": raw_loc,
                "mapping_status": mapping_status,
                "snapshot_date": s.snapshot_date,
                "opening_quantity": qty,
                "reorder_level": s.reorder_level if s.reorder_level is not None else (prod.reorder_point if prod else None),
                "reference_catalog_cost": prod.cost_price if prod else None,
            }

    for pid, item_qty in item_qty_by_pid.items():
        snap_qty = snapshot_sum_by_pid.get(pid, 0)
        prod = prod_by_id[pid]
        if snap_qty > item_qty:
            issues.append(
                f"Sản phẩm {prod.external_product_id}: tổng tồn theo địa điểm ({snap_qty}) lớn hơn tồn tổng ({item_qty})."
            )
        elif snap_qty < item_qty:
            residual = item_qty - snap_qty
            if unknown_loc is None:
                issues.append(
                    f"Sản phẩm {prod.external_product_id}: còn {residual} đơn vị chưa phân bổ địa điểm nhưng thiếu đơn vị UNKNOWN."
                )
            else:
                unknown_bucket_qty += residual
                snapshot_sum_by_pid[pid] = snap_qty + residual
                key = (unknown_loc.id, pid)
                if key in aggregated:
                    aggregated[key]["opening_quantity"] = int(aggregated[key]["opening_quantity"]) + residual  # type: ignore[arg-type]
                    aggregated[key]["mapping_status"] = "RESIDUAL_TO_UNKNOWN"
                else:
                    aggregated[key] = {
                        "location_id": unknown_loc.id,
                        "product_id": pid,
                        "raw_snapshot_location": "CHUA_PHAN_BO_KHO",
                        "mapping_status": "RESIDUAL_TO_UNKNOWN",
                        "snapshot_date": max_snap_date,
                        "opening_quantity": residual,
                        "reorder_level": prod.reorder_point,
                        "reference_catalog_cost": prod.cost_price,
                    }

    total_snapshot_qty = sum(snapshot_sum_by_pid.values())
    if total_snapshot_qty != total_item_qty:
        issues.append(
            f"Tổng tồn đối soát theo kho ({total_snapshot_qty}) chưa khớp tổng tồn danh mục ({total_item_qty})."
        )
    if not aggregated and not issues:
        issues.append("Chưa có dữ liệu tồn kho theo đơn vị/cửa hàng để khởi tạo sổ kho.")

    reconcile_status = "RECONCILED_OK" if not issues else "MISMATCH_BLOCKED"
    now = _utc_now()
    run = StockCutoverRun(
        public_id=_gen_id("scut"),
        source_namespace=profile.source_namespace,
        cutover_code=_gen_code("CUT", now),
        status="STAGED",
        reconcile_status=reconcile_status,
        snapshot_date=max_snap_date,
        locations_count=len({k[0] for k in aggregated}),
        products_count=len({k[1] for k in aggregated}),
        total_snapshot_qty=total_snapshot_qty,
        total_inventory_item_qty=total_item_qty,
        unmapped_locations_count=len(unmapped_raw),
        unknown_bucket_qty=unknown_bucket_qty,
        historical_sales_deducted=False,
        opening_cost_status="UNVERIFIED_OPENING_COST",
        notes=payload.notes or "Chuẩn bị đối soát số dư mở sổ theo snapshot (không trừ doanh số lịch sử, không bịa giá vốn).",
        reconcile_summary_json=json.dumps({"issues": issues}, ensure_ascii=False),
        staged_by_user_id=current_user.id,
        staged_at=now,
    )
    session.add(run)
    session.flush()

    loc_map = {r.id: r for r in loc_rows}
    preview_items: list[StockCutoverLineItem] = []
    for (loc_id, pid), entry in sorted(aggregated.items()):
        line = StockCutoverLine(
            cutover_run_id=run.id,
            source_namespace=profile.source_namespace,
            product_id=pid,
            location_id=loc_id,
            raw_snapshot_location=str(entry["raw_snapshot_location"]),
            mapping_status=str(entry["mapping_status"]),
            snapshot_date=entry["snapshot_date"] if isinstance(entry["snapshot_date"], date) else None,
            opening_quantity=int(entry["opening_quantity"]),  # type: ignore[arg-type]
            reorder_level=int(entry["reorder_level"]) if entry["reorder_level"] is not None else None,  # type: ignore[arg-type]
            unit_cost=None,
            reference_catalog_cost=entry["reference_catalog_cost"] if isinstance(entry["reference_catalog_cost"], Decimal) else None,
        )
        session.add(line)
        if len(preview_items) < 40:
            preview_items.append(
                _cutover_line_to_item(line, loc=loc_map.get(loc_id), prod=prod_by_id.get(pid))
            )

    session.commit()
    session.expire_all()
    reloaded = session.scalar(select(StockCutoverRun).where(StockCutoverRun.id == run.id))
    assert reloaded is not None
    return CutoverResponse(
        cutover=_cutover_to_summary(reloaded),
        idempotent_replay=False,
        lines_preview=preview_items,
        issues=issues,
    )


def apply_opening_cutover(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    cutover_id: str,
) -> CutoverResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    if scope.enforced and not scope.has_all_access:
        raise LocationAccessDeniedError(
            "Chỉ quản trị viên hoặc quản lý phạm vi toàn hệ thống mới có quyền áp dụng mở sổ tồn kho."
        )

    _lock_namespace(session, f"cutover:{profile.source_namespace}")
    run = session.scalar(
        select(StockCutoverRun)
        .options(selectinload(StockCutoverRun.lines))
        .where(
            StockCutoverRun.source_namespace == profile.source_namespace,
            StockCutoverRun.public_id == cutover_id.strip(),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if run is None:
        raise StockNotFoundError("Không tìm thấy phiên mở sổ tồn kho.")

    if run.status == "APPLIED":
        loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)
        prods = {
            p.id: p
            for p in session.scalars(
                select(Product).where(Product.id.in_([l.product_id for l in run.lines[:40]]))
            ).all()
        } if run.lines else {}
        return CutoverResponse(
            cutover=_cutover_to_summary(run),
            idempotent_replay=True,
            lines_preview=[
                _cutover_line_to_item(l, loc=loc_map.get(l.location_id), prod=prods.get(l.product_id))
                for l in run.lines[:40]
            ],
            issues=[],
        )

    if run.status != "STAGED":
        raise StockConflictError(
            "Chỉ có thể áp dụng phiên mở sổ đang ở trạng thái chờ đối soát.",
            error_code="STOCK_CUTOVER_STATE_CONFLICT",
        )
    if run.reconcile_status != "RECONCILED_OK":
        issues: list[str] = []
        if run.reconcile_summary_json:
            try:
                issues = list(json.loads(run.reconcile_summary_json).get("issues", []))
            except (ValueError, TypeError):
                issues = []
        msg = issues[0] if issues else "Dữ liệu đối soát mở sổ chưa khớp 100%, không thể áp dụng."
        raise StockConflictError(msg, error_code="STOCK_CUTOVER_RECONCILE_FAILED")

    already_applied = session.scalar(
        select(StockCutoverRun.id).where(
            StockCutoverRun.source_namespace == profile.source_namespace,
            StockCutoverRun.status == "APPLIED",
            StockCutoverRun.id != run.id,
        )
    )
    if already_applied is not None:
        raise StockConflictError(
            "Không gian dữ liệu này đã áp dụng kỳ mở sổ khác.",
            error_code="STOCK_CUTOVER_ALREADY_APPLIED",
        )

    # Re-verify current inventory_items total before posting
    live_item_total = int(
        session.scalar(
            select(func.coalesce(func.sum(InventoryItem.on_hand_quantity), 0)).where(
                InventoryItem.source_namespace == profile.source_namespace
            )
        )
        or 0
    )
    if live_item_total != run.total_snapshot_qty:
        raise StockConflictError(
            f"Tồn kho hiện hành ({live_item_total}) đã thay đổi so với kỳ mở sổ chuẩn bị ({run.total_snapshot_qty}). Vui lòng chuẩn bị lại kỳ đối soát.",
            error_code="STOCK_CUTOVER_RECONCILE_FAILED",
        )

    now = _utc_now()
    existing_balances = {
        (b.location_id, b.product_id): b
        for b in session.scalars(
            select(StockBalance)
            .where(StockBalance.source_namespace == profile.source_namespace)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).all()
    }
    for line in run.lines:
        existing_bal = existing_balances.get((line.location_id, line.product_id))
        if existing_bal is not None:
            existing_bal.opening_quantity = line.opening_quantity
            existing_bal.posted_movements_net = 0
            existing_bal.on_hand_quantity = line.opening_quantity
            existing_bal.reorder_level = line.reorder_level
            existing_bal.cutover_snapshot_date = line.snapshot_date
            existing_bal.last_movement_at = now
            existing_bal.updated_at = now
        else:
            bal = StockBalance(
                source_namespace=profile.source_namespace,
                location_id=line.location_id,
                product_id=line.product_id,
                opening_quantity=line.opening_quantity,
                posted_movements_net=0,
                on_hand_quantity=line.opening_quantity,
                reserved_quantity=0,
                inbound_in_transit_quantity=0,
                outbound_in_transit_quantity=0,
                reorder_level=line.reorder_level,
                cutover_snapshot_date=line.snapshot_date,
                last_movement_at=now,
                updated_at=now,
            )
            session.add(bal)
        session.add(
            StockLedgerEntry(
                public_id=_gen_id("sled"),
                source_namespace=profile.source_namespace,
                location_id=line.location_id,
                product_id=line.product_id,
                movement_type="OPENING_CUTOVER",
                quantity_before=0,
                quantity_delta=line.opening_quantity,
                quantity_after=line.opening_quantity,
                unit_cost=None,
                cost_basis_status="UNVERIFIED_OPENING_COST",
                reference_doc_type="CUTOVER",
                reference_doc_id=run.public_id,
                reference_code=run.cutover_code,
                counterparty_location_id=None,
                reason=f"Mở sổ tồn kho đầu kỳ theo snapshot ({line.raw_snapshot_location})"[:500],
                idempotency_key=f"cut:{run.public_id}:{line.location_id}:{line.product_id}"[:64],
                created_by_user_id=current_user.id,
                occurred_at=now,
                created_at=now,
            )
        )

    run.status = "APPLIED"
    run.applied_by_user_id = current_user.id
    run.applied_at = now
    session.commit()
    invalidate_catalog_cache(profile.source_namespace)
    session.expire_all()

    reloaded = session.scalar(
        select(StockCutoverRun)
        .options(selectinload(StockCutoverRun.lines))
        .where(StockCutoverRun.id == run.id)
    )
    assert reloaded is not None
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)
    prods = {
        p.id: p
        for p in session.scalars(
            select(Product).where(Product.id.in_([l.product_id for l in reloaded.lines[:40]]))
        ).all()
    } if reloaded.lines else {}
    return CutoverResponse(
        cutover=_cutover_to_summary(reloaded),
        idempotent_replay=False,
        lines_preview=[
            _cutover_line_to_item(l, loc=loc_map.get(l.location_id), prod=prods.get(l.product_id))
            for l in reloaded.lines[:40]
        ],
        issues=[],
    )


def get_stock_reconciliation(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> StockReconcileResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)

    cutover = session.scalar(
        select(StockCutoverRun)
        .where(
            StockCutoverRun.source_namespace == profile.source_namespace,
            StockCutoverRun.status == "APPLIED",
        )
        .limit(1)
    )
    bal_filters = [StockBalance.source_namespace == profile.source_namespace]
    if scope.enforced and not scope.has_all_access:
        bal_filters.append(StockBalance.location_id.in_(scope.allowed_location_ids))
    balances = session.execute(
        select(
            StockBalance.location_id,
            StockBalance.opening_quantity,
            StockBalance.posted_movements_net,
            StockBalance.on_hand_quantity,
            StockBalance.inbound_in_transit_quantity,
            StockBalance.outbound_in_transit_quantity,
        ).where(*bal_filters)
    ).all()

    legacy_loc_totals: dict[str, int] = {}
    for row in session.execute(
        select(
            InventoryLocationStock.location,
            func.coalesce(func.sum(InventoryLocationStock.quantity_on_hand), 0),
        )
        .where(InventoryLocationStock.source_namespace == profile.source_namespace)
        .group_by(InventoryLocationStock.location)
    ).all():
        legacy_loc_totals[str(row[0])] = int(row[1] or 0)

    by_loc_acc: dict[int, dict[str, object]] = {}
    for bal in balances:
        acc = by_loc_acc.setdefault(
            bal.location_id,
            {"open": 0, "net": 0, "on_hand": 0, "in_tr": 0, "out_tr": 0, "balanced": True},
        )
        acc["open"] = int(acc["open"]) + int(bal.opening_quantity)
        acc["net"] = int(acc["net"]) + int(bal.posted_movements_net)
        acc["on_hand"] = int(acc["on_hand"]) + int(bal.on_hand_quantity)
        acc["in_tr"] = int(acc["in_tr"]) + int(bal.inbound_in_transit_quantity)
        acc["out_tr"] = int(acc["out_tr"]) + int(bal.outbound_in_transit_quantity)
        if bal.on_hand_quantity != bal.opening_quantity + bal.posted_movements_net:
            acc["balanced"] = False

    by_location: list[StockReconcileLocationCheck] = []
    all_balanced = True
    tot_open = 0
    tot_net = 0
    tot_on_hand = 0
    tot_in_tr = 0
    tot_out_tr = 0

    for loc_id in sorted(by_loc_acc.keys()):
        loc = loc_map.get(loc_id)
        acc = by_loc_acc[loc_id]
        balanced = bool(acc["balanced"]) and (int(acc["open"]) + int(acc["net"]) == int(acc["on_hand"]))
        all_balanced = all_balanced and balanced
        tot_open += int(acc["open"])
        tot_net += int(acc["net"])
        tot_on_hand += int(acc["on_hand"])
        tot_in_tr += int(acc["in_tr"])
        tot_out_tr += int(acc["out_tr"])
        legacy_name = (loc.legacy_inventory_location or loc.location_name) if loc else None
        legacy_tot = (
            legacy_loc_totals.get(legacy_name)
            if (legacy_name and loc is not None and not loc.is_system_unknown)
            else None
        )
        by_location.append(
            StockReconcileLocationCheck(
                location_id=loc.public_id if loc else "",
                location_name=loc.location_name if loc else str(loc_id),
                ledger_opening_total=int(acc["open"]),
                ledger_posted_net_total=int(acc["net"]),
                ledger_on_hand_total=int(acc["on_hand"]),
                legacy_snapshot_location_total=legacy_tot,
                inbound_in_transit_total=int(acc["in_tr"]),
                outbound_in_transit_total=int(acc["out_tr"]),
                equation_balanced=balanced,
            )
        )

    total_legacy_items = int(
        session.scalar(
            select(func.coalesce(func.sum(InventoryItem.on_hand_quantity), 0)).where(
                InventoryItem.source_namespace == profile.source_namespace
            )
        )
        or 0
    )
    if scope.enforced and not scope.has_all_access:
        legacy_match = all(
            item.legacy_snapshot_location_total is None
            or item.legacy_snapshot_location_total == item.ledger_on_hand_total
            for item in by_location
        )
    else:
        legacy_match = (tot_on_hand == total_legacy_items) if cutover is not None else True

    return StockReconcileResponse(
        source_namespace=profile.source_namespace,
        cutover_status=cutover.status if cutover else "NOT_APPLIED",
        equation_all_balanced=all_balanced,
        in_transit_symmetrical=(tot_in_tr == tot_out_tr) if not (scope.enforced and not scope.has_all_access) else True,
        legacy_inventory_items_match=legacy_match,
        total_opening_units=tot_open,
        total_posted_net_units=tot_net,
        total_on_hand_units=tot_on_hand,
        total_legacy_items_units=total_legacy_items,
        total_inbound_in_transit_units=tot_in_tr,
        total_outbound_in_transit_units=tot_out_tr,
        total_owned_units=tot_on_hand + tot_out_tr,
        historical_sales_deducted=False,
        opening_cost_status="UNVERIFIED_OPENING_COST",
        by_location=by_location,
    )


def _compute_cost_coverage_status(bal: StockBalance) -> str:
    on_hand = int(bal.on_hand_quantity)
    if on_hand <= 0:
        return "ZERO_ON_HAND"
    verified_qty = int(bal.verified_costed_quantity or 0)
    if verified_qty <= 0:
        return "UNVERIFIED_OPENING_ONLY"
    if verified_qty >= on_hand:
        return "FULL_VERIFIED"
    return "PARTIAL_OPENING_UNVERIFIED"


def _balance_to_row(
    bal: StockBalance,
    *,
    loc: OrgLocation,
    prod: Product,
    can_view_cost: bool = True,
    lots: LotStock = LotStock(),
) -> StockBalanceRow:
    on_hand = int(bal.on_hand_quantity)
    reserved = int(bal.reserved_quantity)
    expired = min(on_hand, lots.expired)
    quarantined = min(on_hand - expired, lots.quarantined)
    non_sellable = expired + quarantined
    sellable = lots.sellable(on_hand, reserved)
    status = _classify_stock_status(sellable, bal.reorder_level)
    verified_qty = int(bal.verified_costed_quantity or 0)
    weighted_avg: Decimal | None = None
    if can_view_cost and verified_qty > 0 and bal.verified_cost_pool_amount is not None:
        weighted_avg = (bal.verified_cost_pool_amount / Decimal(verified_qty)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    latest_cost = (
        bal.latest_verified_unit_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if can_view_cost and bal.latest_verified_unit_cost is not None
        else None
    )
    return StockBalanceRow(
        location_id=loc.public_id,
        location_code=loc.location_code,
        location_name=loc.location_name,
        location_type=loc.location_type,
        is_system_unknown=bool(loc.is_system_unknown),
        product_id=prod.public_id,
        product_code=prod.product_code,
        external_product_id=prod.external_product_id,
        product_name=prod.product_name,
        category=prod.category.name if prod.category else "Chưa phân loại",
        unit=prod.unit,
        opening_quantity=int(bal.opening_quantity),
        posted_movements_net=int(bal.posted_movements_net),
        on_hand_quantity=on_hand,
        reserved_quantity=reserved,
        non_sellable_quantity=non_sellable,
        expired_quantity=expired,
        quarantined_quantity=quarantined,
        unlotted_quantity=max(0, on_hand - lots.tracked),
        sellable_quantity=sellable,
        inbound_in_transit_quantity=int(bal.inbound_in_transit_quantity),
        outbound_in_transit_quantity=int(bal.outbound_in_transit_quantity),
        pending_po_inbound_quantity=int(bal.pending_po_inbound_quantity or 0),
        owned_quantity_at_location=on_hand + int(bal.outbound_in_transit_quantity),
        reorder_level=bal.reorder_level,
        stock_status=status,  # type: ignore[arg-type]
        product_status=str(prod.status or "ACTIVE"),
        opening_cost_status="UNVERIFIED_OPENING_COST",
        verified_costed_quantity=verified_qty,
        latest_verified_unit_cost=format_decimal_amount(latest_cost) if can_view_cost else None,
        verified_weighted_avg_unit_cost=format_decimal_amount(weighted_avg) if can_view_cost else None,
        cost_coverage_status=_compute_cost_coverage_status(bal),  # type: ignore[arg-type]
        reference_catalog_cost=format_decimal_amount(prod.cost_price) if can_view_cost else None,
        cutover_snapshot_date=bal.cutover_snapshot_date,
        last_movement_at=bal.last_movement_at,
    )


def get_inventory_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> StockWorkspaceResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)

    permitted_locs = [
        StockLocationOption(
            location_id=loc.public_id,
            location_code=loc.location_code,
            location_name=loc.location_name,
            location_type=loc.location_type,
            is_system_unknown=bool(loc.is_system_unknown),
        )
        for loc in loc_map.values()
        if scope.has_all_access or loc.id in scope.allowed_location_ids
    ]

    cutover = session.scalar(
        select(StockCutoverRun)
        .where(StockCutoverRun.source_namespace == profile.source_namespace)
        .order_by(case((StockCutoverRun.status == "APPLIED", 0), else_=1), StockCutoverRun.id.desc())
        .limit(1)
    )
    ledger_active = cutover is not None and cutover.status == "APPLIED"

    bal_filters = [StockBalance.source_namespace == profile.source_namespace]
    if scope.enforced and not scope.has_all_access:
        bal_filters.append(StockBalance.location_id.in_(scope.allowed_location_ids))
    balances = session.execute(
        select(
            StockBalance.location_id,
            StockBalance.product_id,
            StockBalance.on_hand_quantity,
            StockBalance.reserved_quantity,
            StockBalance.reorder_level,
            StockBalance.inbound_in_transit_quantity,
            StockBalance.outbound_in_transit_quantity,
            StockBalance.pending_po_inbound_quantity,
        ).where(*bal_filters)
    ).all()

    lots_by_key = lot_stock_map(
        session,
        source_namespace=profile.source_namespace,
        location_ids=scope.allowed_location_ids if (scope.enforced and not scope.has_all_access) else None,
    )
    tot_expired = sum(
        min(int(b.on_hand_quantity), lots_by_key.get((b.location_id, b.product_id), LotStock()).expired)
        for b in balances
    )
    tot_on_hand = sum(int(b.on_hand_quantity) for b in balances)
    tot_reserved = sum(int(b.reserved_quantity) for b in balances)
    tot_non_sellable = sum(
        min(int(b.on_hand_quantity), lots_by_key.get((b.location_id, b.product_id), LotStock()).blocked)
        for b in balances
    )
    tot_sellable = sum(sellable_units(b, lots_by_key) for b in balances)
    tot_in_tr = sum(int(b.inbound_in_transit_quantity) for b in balances)
    tot_out_tr = sum(int(b.outbound_in_transit_quantity) for b in balances)
    tot_pending_po = sum(int(b.pending_po_inbound_quantity or 0) for b in balances)
    distinct_prods = len({b.product_id for b in balances})
    oos_pairs = 0
    low_pairs = 0
    for b in balances:
        sell_q = sellable_units(b, lots_by_key)
        if sell_q <= 0:
            oos_pairs += 1
        elif b.reorder_level is not None and sell_q <= int(b.reorder_level):
            low_pairs += 1
    stockout_rate = round((oos_pairs / len(balances)) * 100, 2) if balances else None

    trf_filters = [
        StockTransfer.source_namespace == profile.source_namespace,
        StockTransfer.status.in_(("IN_TRANSIT", "PARTIALLY_RECEIVED")),
    ]
    if scope.enforced and not scope.has_all_access:
        trf_filters.append(
            or_(
                StockTransfer.source_location_id.in_(scope.allowed_location_ids),
                StockTransfer.destination_location_id.in_(scope.allowed_location_ids),
            )
        )
    active_trf_cnt = int(session.scalar(select(func.count(StockTransfer.id)).where(*trf_filters)) or 0)

    stk_filters = [
        StocktakeSession.source_namespace == profile.source_namespace,
        StocktakeSession.status == "DRAFT",
    ]
    if scope.enforced and not scope.has_all_access:
        stk_filters.append(StocktakeSession.location_id.in_(scope.allowed_location_ids))
    draft_stk_cnt = int(session.scalar(select(func.count(StocktakeSession.id)).where(*stk_filters)) or 0)

    from app.modules.purchasing.models import PurchaseOrder

    po_filters = [
        PurchaseOrder.source_namespace == profile.source_namespace,
        PurchaseOrder.status.in_(("APPROVED", "PARTIALLY_RECEIVED")),
    ]
    if scope.enforced and not scope.has_all_access:
        po_filters.append(PurchaseOrder.destination_location_id.in_(scope.allowed_location_ids))
    open_po_cnt = int(session.scalar(select(func.count(PurchaseOrder.id)).where(*po_filters)) or 0)

    return StockWorkspaceResponse(
        source_namespace=profile.source_namespace,
        ledger_active=ledger_active,
        cutover=_cutover_to_summary(cutover) if cutover else None,
        locations=permitted_locs,
        total_on_hand_units=tot_on_hand,
        total_reserved_units=tot_reserved,
        total_non_sellable_units=tot_non_sellable,
        total_expired_units=tot_expired,
        total_quarantined_units=tot_non_sellable - tot_expired,
        total_sellable_units=tot_sellable,
        total_inbound_in_transit_units=tot_in_tr,
        total_outbound_in_transit_units=tot_out_tr,
        total_owned_units=tot_on_hand + tot_out_tr,
        distinct_products_count=distinct_prods,
        out_of_stock_pairs_count=oos_pairs,
        low_stock_pairs_count=low_pairs,
        stockout_rate_pct=stockout_rate,
        inventory_turnover_status="AWAITING_VERIFIED_COST_AND_SALES_LEDGER",
        inventory_turnover_note_vi=TURNOVER_DEFERRED_NOTE_VI,
        active_transfers_count=active_trf_cnt,
        draft_stocktakes_count=draft_stk_cnt,
        pending_po_inbound_units=tot_pending_po,
        open_purchase_orders_count=open_po_cnt,
        supplier_receipt_capability_status="AVAILABLE_PURCHASE_29",
        supplier_receipt_note_vi=SUPPLIER_RECEIPT_DEFERRED_NOTE_VI,
        opening_cost_note_vi=UNVERIFIED_COST_NOTE_VI,
    )


def list_stock_balances(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    q: str | None = None,
    location_id: str | None = None,
    category: str | None = None,
    stock_level: LedgerStockLevelFilter = "ALL",
    page: int = 1,
    page_size: int = 20,
) -> StockBalancesListResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)

    conditions = [StockBalance.source_namespace == profile.source_namespace]
    if scope.enforced and not scope.has_all_access:
        conditions.append(StockBalance.location_id.in_(scope.allowed_location_ids))
    if location_id and location_id.strip():
        target_loc = _resolve_location_by_public_id(
            session, source_namespace=profile.source_namespace, location_id=location_id
        )
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, target_loc.public_id)
        conditions.append(StockBalance.location_id == target_loc.id)

    if stock_level == "OUT_OF_STOCK":
        conditions.append(StockBalance.on_hand_quantity <= 0)
    elif stock_level == "LOW_STOCK":
        conditions.append(
            and_(
                StockBalance.on_hand_quantity > 0,
                StockBalance.reorder_level.is_not(None),
                StockBalance.on_hand_quantity <= StockBalance.reorder_level,
            )
        )
    elif stock_level == "IN_STOCK":
        conditions.append(StockBalance.on_hand_quantity > 0)
    elif stock_level == "IN_TRANSIT":
        conditions.append(
            or_(
                StockBalance.inbound_in_transit_quantity > 0,
                StockBalance.outbound_in_transit_quantity > 0,
            )
        )

    # Every balance is filtered on a few plain columns; full rows are read for the requested page only.
    # Names are ranked once per product: sorting every balance by text is what takes the time.
    product_order = (
        select(Product.id, func.rank().over(order_by=Product.product_name).label("position"))
        .where(Product.source_namespace == profile.source_namespace)
        .subquery()
    )
    rows = session.execute(
        select(
            StockBalance.id,
            StockBalance.location_id,
            StockBalance.product_id,
            StockBalance.on_hand_quantity,
            StockBalance.reserved_quantity,
            StockBalance.reorder_level,
            Product.product_code,
            Product.external_product_id,
            Product.product_name,
            ProductCategory.name.label("category_name"),
        )
        .join(Product, Product.id == StockBalance.product_id)
        .join(product_order, product_order.c.id == StockBalance.product_id)
        .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
        .where(*conditions)
        .order_by(
            StockBalance.on_hand_quantity.asc(),
            product_order.c.position.asc(),
            StockBalance.location_id.asc(),
            StockBalance.id.asc(),
        )
    ).all()

    can_view_cost = user_can_view_cost(current_user)
    lots_by_key = lot_stock_map(
        session,
        source_namespace=profile.source_namespace,
        location_ids=scope.allowed_location_ids if (scope.enforced and not scope.has_all_access) else None,
    )
    q_norm = normalize_vi(q.strip()) if q and q.strip() else None
    cat_lower = category.strip().lower() if category and category.strip() else None
    matching: list[int] = []
    for bal in rows:
        loc = loc_map.get(bal.location_id)
        if loc is None:
            continue
        cat_name = bal.category_name or "Chưa phân loại"
        if cat_lower and cat_name.lower() != cat_lower:
            continue
        if q_norm:
            haystack = normalize_vi(
                f"{bal.product_code or ''} {bal.external_product_id} {bal.product_name} {loc.location_name} {loc.location_code}"
            )
            if not all(tok in haystack for tok in q_norm.split()[:6]):
                continue
        if stock_level in ("OUT_OF_STOCK", "LOW_STOCK", "IN_STOCK"):
            sellable = sellable_units(bal, lots_by_key)
            if stock_level == "OUT_OF_STOCK" and sellable > 0:
                continue
            if stock_level == "LOW_STOCK" and _classify_stock_status(sellable, bal.reorder_level) != "LOW_STOCK":
                continue
            if stock_level == "IN_STOCK" and sellable <= 0:
                continue
        matching.append(bal.id)

    total = len(matching)
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    offset = (page - 1) * page_size
    wanted = matching[offset : offset + page_size]
    found: dict[int, StockBalanceRow] = {}
    for start in range(0, len(wanted), 5000):
        for bal, prod in session.execute(
            select(StockBalance, Product)
            .join(Product, Product.id == StockBalance.product_id)
            .options(joinedload(Product.category))
            .where(StockBalance.id.in_(wanted[start : start + 5000]))
        ).unique():
            found[bal.id] = _balance_to_row(
                bal,
                loc=loc_map[bal.location_id],
                prod=prod,
                can_view_cost=can_view_cost,
                lots=lots_by_key.get((bal.location_id, bal.product_id), LotStock()),
            )
    return StockBalancesListResponse(
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        items=[found[pk] for pk in wanted if pk in found],
    )


def export_stock_balances_xlsx(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    q: str | None = None,
    location_id: str | None = None,
    category: str | None = None,
    stock_level: LedgerStockLevelFilter = "ALL",
) -> tuple[bytes, str, str]:
    """Export all matching StockBalance rows via the unified XlsxWriter inventory workbook builder."""
    from app.modules.analytics.report_xlsx_builder import build_unified_report_xlsx_bytes
    from app.modules.analytics.reports_schemas import (
        ReportAvailableFilters,
        ReportColumnMeta,
        ReportFilterState,
        ReportInventoryRow,
        ReportInventoryStatusCode,
        ReportPagination,
        ReportPreviewResponse,
        ReportSummaryMetrics,
    )
    from app.modules.analytics.reports_service import build_report_export_artifact
    from app.modules.metrics.registry import METRIC_REGISTRY_VERSION

    profile = resolve_sales_source_profile(settings, None)
    all_bal_resp = list_stock_balances(
        session,
        settings=settings,
        current_user=current_user,
        q=q,
        location_id=location_id,
        category=category,
        stock_level=stock_level,
        page=1,
        page_size=50_000,
    )

    # Graceful fallback to legacy InventoryLocationStock report if ledger cutover hasn't seeded StockBalance yet
    if all_bal_resp.total == 0 and not q and not location_id and not category and stock_level == "ALL":
        has_any_bal = session.scalar(
            select(StockBalance.id)
            .where(StockBalance.source_namespace == profile.source_namespace)
            .limit(1)
        )
        if has_any_bal is None:
            xlsx_bytes, safe_name, _, full_rep = build_report_export_artifact(
                settings,
                report_type="current_inventory",
                export_format="xlsx",
                db_session=session,
                current_user=current_user,
            )
            return xlsx_bytes, safe_name, full_rep.snapshot_token

    status_map: dict[str, tuple[ReportInventoryStatusCode, str]] = {
        "OUT_OF_STOCK": ("OUT_OF_STOCK", "Hết hàng"),
        "LOW_STOCK": ("LOW_STOCK", "Sắp hết"),
        "IN_STOCK": ("IN_STOCK", "Đủ hàng"),
        "THRESHOLD_NOT_SET": ("THRESHOLD_NOT_SET", "Chưa đặt ngưỡng"),
    }
    inv_rows: list[ReportInventoryRow] = []
    code_lookup: dict[str, str] = {}
    latest_updated: datetime | None = None
    cats_set: set[str] = set()
    locs_set: set[str] = set()

    for it in all_bal_resp.items:
        pcode = it.product_code or it.external_product_id
        code_lookup[it.external_product_id] = pcode
        st_code, st_label = status_map.get(it.stock_status, ("IN_STOCK", "Đủ hàng"))
        cats_set.add(it.category)
        locs_set.add(it.location_name)
        if it.last_movement_at and (latest_updated is None or it.last_movement_at > latest_updated):
            latest_updated = it.last_movement_at
        inv_rows.append(
            ReportInventoryRow(
                snapshot_date=it.cutover_snapshot_date,
                product_code=pcode,
                product_id=it.external_product_id,
                product_name=it.product_name,
                category=it.category,
                location=it.location_name,
                unit=it.unit,
                quantity_on_hand=it.on_hand_quantity,
                reorder_level=it.reorder_level,
                stock_status=st_code,
                stock_status_label=st_label,
                product_status=it.product_status,
            )
        )

    import hashlib

    snap_payload = "|".join(
        [
            "inventory_balances_xlsx",
            profile.source_namespace,
            str(len(inv_rows)),
            str(sum(r.quantity_on_hand for r in inv_rows)),
            latest_updated.isoformat() if latest_updated else "none",
            str(location_id or ""),
            str(category or ""),
            str(stock_level),
            str(q or ""),
        ]
    )
    snap_token = hashlib.sha256(snap_payload.encode("utf-8")).hexdigest()[:32]
    filter_stock: Literal["ALL", "OUT_OF_STOCK", "LOW_STOCK", "IN_STOCK"] = (
        stock_level if stock_level in ("ALL", "OUT_OF_STOCK", "LOW_STOCK", "IN_STOCK") else "ALL"
    )
    loc_label = next(iter(locs_set)) if (location_id and len(locs_set) == 1) else location_id
    full_report = ReportPreviewResponse(
        report_type="current_inventory",
        report_title="Báo cáo tồn kho sổ kho theo chi nhánh",
        currency="VND",
        data_classification=profile.data_classification,  # type: ignore[arg-type]
        is_demo=profile.data_classification != "REAL_DATA",
        source_layer="operational_db",
        source_name=f"Sổ kho vận hành ({profile.source_namespace})",
        metric_registry_version=METRIC_REGISTRY_VERSION,
        updated_at=latest_updated,
        snapshot_token=snap_token,
        snapshot_label="Số dư tồn kho thực tế hiện hành",
        applied_filters=ReportFilterState(
            category=category,
            location_id=location_id,
            location=loc_label,
            stock_level=filter_stock,
            q=q,
        ),
        available_filters=ReportAvailableFilters(
            categories=sorted(cats_set),
            locations=sorted(locs_set),
        ),
        summary=ReportSummaryMetrics(
            total_rows=len(inv_rows),
            total_products=len({r.product_id for r in inv_rows}),
            total_locations=len(locs_set),
            total_location_rows=len(inv_rows),
            total_quantity_on_hand=sum(r.quantity_on_hand for r in inv_rows),
            out_of_stock_rows=sum(1 for r in inv_rows if r.stock_status == "OUT_OF_STOCK"),
            low_stock_rows=sum(1 for r in inv_rows if r.stock_status == "LOW_STOCK"),
            missing_threshold_rows=sum(1 for r in inv_rows if r.stock_status == "THRESHOLD_NOT_SET"),
        ),
        columns=[
            ReportColumnMeta(key="product_code", label="Mã sản phẩm", align="left"),
            ReportColumnMeta(key="product_name", label="Tên sản phẩm", align="left"),
            ReportColumnMeta(key="category", label="Danh mục", align="left"),
            ReportColumnMeta(key="location", label="Chi nhánh / Kho", align="left"),
            ReportColumnMeta(key="quantity_on_hand", label="Tồn kho", align="right"),
            ReportColumnMeta(key="reorder_level", label="Ngưỡng bổ sung hàng", align="right"),
            ReportColumnMeta(key="stock_status_label", label="Trạng thái", align="left"),
        ],
        rows=inv_rows,
        pagination=ReportPagination(
            total=len(inv_rows),
            page=1,
            page_size=max(len(inv_rows), 1),
            total_pages=1 if inv_rows else 0,
        ),
    )

    xlsx_bytes = build_unified_report_xlsx_bytes(
        settings,
        full_report=full_report,
        headers=[],
        typed_rows=[],
        db_session=session,
        source_namespace=profile.source_namespace,
        code_lookup=code_lookup,
    )
    stamp = _utc_now().strftime("%Y%m%d")
    return xlsx_bytes, f"ton-kho-chi-nhanh-{stamp}.xlsx", snap_token


def _ledger_to_item(
    entry: StockLedgerEntry,
    *,
    loc_map: dict[int, OrgLocation],
    prod: Product | None,
    actors: dict[int, str],
    can_view_cost: bool = True,
) -> StockLedgerMovementItem:
    loc = loc_map.get(entry.location_id)
    cp = loc_map.get(entry.counterparty_location_id) if entry.counterparty_location_id else None
    return StockLedgerMovementItem(
        ledger_entry_id=entry.public_id,
        location_id=loc.public_id if loc else "",
        location_name=loc.location_name if loc else str(entry.location_id),
        product_id=prod.public_id if prod else "",
        product_code=prod.product_code if prod else None,
        external_product_id=prod.external_product_id if prod else str(entry.product_id),
        product_name=prod.product_name if prod else str(entry.product_id),
        movement_type=entry.movement_type,  # type: ignore[arg-type]
        quantity_before=int(entry.quantity_before),
        quantity_delta=int(entry.quantity_delta),
        quantity_after=int(entry.quantity_after),
        unit_cost=format_decimal_amount(entry.unit_cost) if can_view_cost else None,
        cost_basis_status=entry.cost_basis_status,  # type: ignore[arg-type]
        reference_doc_type=entry.reference_doc_type,
        reference_doc_id=entry.reference_doc_id,
        reference_code=entry.reference_code,
        counterparty_location_id=cp.public_id if cp else None,
        counterparty_location_name=cp.location_name if cp else None,
        reason=entry.reason,
        actor_display_name=actors.get(entry.created_by_user_id) if entry.created_by_user_id else "Hệ thống mở sổ",
        occurred_at=entry.occurred_at,
    )


def get_stock_balance_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str,
    product_ref: str,
) -> StockBalanceDetailResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)
    loc = _resolve_location_by_public_id(
        session, source_namespace=profile.source_namespace, location_id=location_id
    )
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    product = resolve_product_by_identifier(
        session, source_namespace=profile.source_namespace, product_ref=product_ref
    )
    bal = session.scalar(
        select(StockBalance).where(
            StockBalance.source_namespace == profile.source_namespace,
            StockBalance.location_id == loc.id,
            StockBalance.product_id == product.id,
        )
    )
    if bal is None:
        raise StockNotFoundError("Không tìm thấy số dư sổ kho cho sản phẩm tại địa điểm đã chọn.")

    ledger_rows = session.scalars(
        select(StockLedgerEntry)
        .where(
            StockLedgerEntry.source_namespace == profile.source_namespace,
            StockLedgerEntry.location_id == loc.id,
            StockLedgerEntry.product_id == product.id,
        )
        .order_by(StockLedgerEntry.occurred_at.desc(), StockLedgerEntry.id.desc())
        .limit(30)
    ).all()
    actors = _resolve_user_names(session, [r.created_by_user_id for r in ledger_rows])

    loc_names = [n for n in {loc.legacy_inventory_location, loc.location_name} if n]
    snap_rows = session.execute(
        select(InventorySnapshotRecord, InventoryImportBatch)
        .outerjoin(InventoryImportBatch, InventoryImportBatch.id == InventorySnapshotRecord.import_batch_id)
        .where(
            InventorySnapshotRecord.source_namespace == profile.source_namespace,
            InventorySnapshotRecord.product_id == product.id,
            InventorySnapshotRecord.location.in_(loc_names),
        )
        .order_by(InventorySnapshotRecord.snapshot_date.desc(), InventorySnapshotRecord.id.desc())
        .limit(15)
    ).all()

    recv_rows = session.execute(
        select(StockTransferReceiptLine, StockTransferReceipt, StockTransfer)
        .join(StockTransferReceipt, StockTransferReceipt.id == StockTransferReceiptLine.receipt_id)
        .join(StockTransfer, StockTransfer.id == StockTransferReceipt.transfer_id)
        .where(
            StockTransferReceipt.source_namespace == profile.source_namespace,
            StockTransferReceipt.destination_location_id == loc.id,
            StockTransferReceiptLine.product_id == product.id,
        )
        .order_by(StockTransferReceipt.received_at.desc(), StockTransferReceipt.id.desc())
        .limit(15)
    ).all()

    from app.modules.purchasing.models import (
        GoodsReceipt,
        GoodsReceiptLine,
        PurchaseOrder,
        Supplier,
    )

    po_recv_rows = session.execute(
        select(GoodsReceiptLine, GoodsReceipt, PurchaseOrder, Supplier)
        .join(GoodsReceipt, GoodsReceipt.id == GoodsReceiptLine.goods_receipt_id)
        .join(PurchaseOrder, PurchaseOrder.id == GoodsReceipt.purchase_order_id)
        .join(Supplier, Supplier.id == GoodsReceipt.supplier_id)
        .where(
            GoodsReceipt.source_namespace == profile.source_namespace,
            GoodsReceipt.destination_location_id == loc.id,
            GoodsReceiptLine.product_id == product.id,
        )
        .order_by(GoodsReceipt.received_at.desc(), GoodsReceipt.id.desc())
        .limit(15)
    ).all()

    can_view_cost = user_can_view_cost(current_user)
    lots_by_key = lot_stock_map(
        session,
        source_namespace=profile.source_namespace,
        location_ids=[loc.id],
        product_ids=[product.id],
    )
    return StockBalanceDetailResponse(
        balance=_balance_to_row(
            bal,
            loc=loc,
            prod=product,
            can_view_cost=can_view_cost,
            lots=lots_by_key.get((loc.id, product.id), LotStock()),
        ),
        equation_verified=(int(bal.opening_quantity) + int(bal.posted_movements_net) == int(bal.on_hand_quantity)),
        movements=[
            _ledger_to_item(
                r, loc_map=loc_map, prod=product, actors=actors, can_view_cost=can_view_cost
            )
            for r in ledger_rows
        ],
        snapshot_history=[
            StockSnapshotHistoryEntry(
                snapshot_date=snap.snapshot_date,
                raw_location=snap.location,
                quantity_on_hand=int(snap.quantity_on_hand),
                reorder_level=snap.reorder_level,
                import_batch_id=batch.public_id if batch else None,
                created_at=snap.created_at,
            )
            for snap, batch in snap_rows
        ],
        receipts_linkage=[
            StockBalanceReceiptLinkItem(
                receipt_id=rec.public_id,
                receipt_code=rec.receipt_code,
                transfer_id=trf.public_id,
                transfer_code=trf.transfer_code,
                source_location_name=(
                    loc_map[trf.source_location_id].location_name
                    if trf.source_location_id in loc_map
                    else str(trf.source_location_id)
                ),
                received_qty=int(rline.received_qty),
                discrepancy_qty=int(rline.discrepancy_qty),
                discrepancy_resolution=rline.discrepancy_resolution,  # type: ignore[arg-type]
                received_at=rec.received_at,
            )
            for rline, rec, trf in recv_rows
        ],
        purchase_receipts_linkage=[
            StockBalancePurchaseReceiptLinkItem(
                receipt_id=grn.public_id,
                receipt_code=grn.receipt_code,
                purchase_order_id=po.public_id,
                po_code=po.po_code,
                supplier_name=sup.supplier_name,
                accepted_base_qty=int(gline.accepted_base_qty),
                damaged_base_qty=int(gline.damaged_base_qty),
                shortage_base_qty=int(gline.shortage_base_qty),
                actual_unit_cost_base=(
                    format_decimal_amount(
                        gline.actual_unit_cost_base.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                    )
                    or "0.00"
                    if can_view_cost
                    else None
                ),
                received_at=grn.received_at,
            )
            for gline, grn, po, sup in po_recv_rows
        ],
    )


def list_stock_movements(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    product_ref: str | None = None,
    movement_type: str | None = None,
    q: str | None = None,
    page: int = 1,
    page_size: int = 25,
) -> StockMovementsListResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)

    conditions = [StockLedgerEntry.source_namespace == profile.source_namespace]
    if scope.enforced and not scope.has_all_access:
        conditions.append(StockLedgerEntry.location_id.in_(scope.allowed_location_ids))
    if location_id and location_id.strip():
        loc = _resolve_location_by_public_id(
            session, source_namespace=profile.source_namespace, location_id=location_id
        )
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, loc.public_id)
        conditions.append(StockLedgerEntry.location_id == loc.id)
    if product_ref and product_ref.strip():
        ref_clean = product_ref.strip()
        try:
            prod = resolve_product_by_identifier(
                session, source_namespace=profile.source_namespace, product_ref=ref_clean
            )
            conditions.append(StockLedgerEntry.product_id == prod.id)
        except Exception:
            # Allow partial code/name searches without returning HTTP 404
            pat_ref = f"%{ref_clean}%"
            norm_ref = normalize_vi(ref_clean)
            conditions.append(
                or_(
                    Product.product_code.ilike(pat_ref),
                    Product.external_product_id.ilike(pat_ref),
                    Product.product_name.ilike(pat_ref),
                    Product.search_text_normalized.like(f"%{norm_ref}%"),
                )
            )
    if movement_type and movement_type.strip():
        conditions.append(StockLedgerEntry.movement_type == movement_type.strip())
    if q and q.strip():
        pat = f"%{q.strip()}%"
        conditions.append(
            or_(
                StockLedgerEntry.reference_code.ilike(pat),
                StockLedgerEntry.reason.ilike(pat),
                Product.product_code.ilike(pat),
                Product.external_product_id.ilike(pat),
                Product.product_name.ilike(pat),
            )
        )

    total = int(
        session.scalar(
            select(func.count(StockLedgerEntry.id))
            .select_from(StockLedgerEntry)
            .join(Product, Product.id == StockLedgerEntry.product_id)
            .where(*conditions)
        )
        or 0
    )
    offset = (page - 1) * page_size
    rows = session.execute(
        select(StockLedgerEntry, Product)
        .join(Product, Product.id == StockLedgerEntry.product_id)
        .where(*conditions)
        .order_by(StockLedgerEntry.occurred_at.desc(), StockLedgerEntry.id.desc())
        .offset(offset)
        .limit(page_size)
    ).all()
    actors = _resolve_user_names(session, [entry.created_by_user_id for entry, _ in rows])
    can_view_cost = user_can_view_cost(current_user)
    return StockMovementsListResponse(
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
        items=[
            _ledger_to_item(
                entry,
                loc_map=loc_map,
                prod=prod,
                actors=actors,
                can_view_cost=can_view_cost,
            )
            for entry, prod in rows
        ],
    )


def _stocktake_to_item(
    sess: StocktakeSession,
    *,
    loc_map: dict[int, OrgLocation],
    prod_map: dict[int, Product],
    actors: dict[int, str],
    idempotent_replay: bool = False,
) -> StocktakeSessionItem:
    loc = loc_map.get(sess.location_id)
    line_items = [
        StocktakeLineItem(
            product_id=prod_map[l.product_id].public_id if l.product_id in prod_map else "",
            product_code=prod_map[l.product_id].product_code if l.product_id in prod_map else None,
            external_product_id=prod_map[l.product_id].external_product_id if l.product_id in prod_map else str(l.product_id),
            product_name=prod_map[l.product_id].product_name if l.product_id in prod_map else str(l.product_id),
            book_quantity=int(l.book_quantity),
            counted_quantity=int(l.counted_quantity),
            variance_quantity=int(l.variance_quantity),
            posted_delta=int(l.posted_delta) if l.posted_delta is not None else None,
            line_note=l.line_note,
        )
        for l in sess.lines
    ]
    return StocktakeSessionItem(
        stocktake_id=sess.public_id,
        stocktake_code=sess.stocktake_code,
        location_id=loc.public_id if loc else "",
        location_name=loc.location_name if loc else str(sess.location_id),
        status=sess.status,  # type: ignore[arg-type]
        notes=sess.notes,
        created_by_display_name=actors.get(sess.created_by_user_id, "Nhân viên kho"),
        posted_by_display_name=actors.get(sess.posted_by_user_id) if sess.posted_by_user_id else None,
        freeze_book_at=sess.freeze_book_at,
        posted_at=sess.posted_at,
        created_at=sess.created_at,
        total_counted_units=sum(i.counted_quantity for i in line_items),
        total_variance_units=sum(i.variance_quantity for i in line_items),
        idempotent_replay=idempotent_replay,
        lines=line_items,
    )


_STOCKTAKE_MOVEMENTS_SHOWN = 20


def _stocktake_moved_lines(sess: StocktakeSession, balances: dict[int, StockBalance]) -> list[tuple[StocktakeLine, int]]:
    """Lines whose stock is no longer what the book said when the count was saved, with the stock now."""
    pairs = [(l, int(balances[l.product_id].on_hand_quantity) if l.product_id in balances else 0) for l in sess.lines]
    return [(line, current) for line, current in pairs if current != int(line.book_quantity)]


def _stocktake_conflict_token(sess: StocktakeSession, moved: Sequence[tuple[StocktakeLine, int]]) -> str:
    """Changes whenever the stock the user decided on changes, so a later sale cannot be overwritten unseen."""
    seen = ",".join(f"{line.product_id}:{current}" for line, current in sorted(moved, key=lambda m: m[0].product_id))
    return hashlib.sha256(f"{sess.public_id}|{seen}".encode()).hexdigest()[:16]


def _can_keep_difference(moved: Sequence[tuple[StocktakeLine, int]], balances: dict[int, StockBalance]) -> bool:
    return all(
        current + int(line.variance_quantity)
        >= (int(balances[line.product_id].reserved_quantity) if line.product_id in balances else 0)
        for line, current in moved
    )


def _stocktake_conflict(
    session: Session, sess: StocktakeSession, *, prod_map: dict[int, Product]
) -> StocktakeConflict | None:
    """What moved since the count and where each choice leads. Quantities only: no cost and no customer data."""
    if sess.status != "DRAFT":
        return None
    balances = {
        b.product_id: b
        for b in session.scalars(
            select(StockBalance).where(
                StockBalance.source_namespace == sess.source_namespace,
                StockBalance.location_id == sess.location_id,
                StockBalance.product_id.in_([l.product_id for l in sess.lines]),
            )
        )
    }
    moved = _stocktake_moved_lines(sess, balances)
    if not moved:
        return None
    lines = []
    for line, current in moved:
        since = (
            StockLedgerEntry.source_namespace == sess.source_namespace,
            StockLedgerEntry.location_id == sess.location_id,
            StockLedgerEntry.product_id == line.product_id,
            StockLedgerEntry.occurred_at >= sess.freeze_book_at,
        )
        total, explained = session.execute(
            select(func.count(StockLedgerEntry.id), func.coalesce(func.sum(StockLedgerEntry.quantity_delta), 0)).where(*since)
        ).one()
        latest = session.scalars(
            select(StockLedgerEntry).where(*since).order_by(StockLedgerEntry.id.desc()).limit(_STOCKTAKE_MOVEMENTS_SHOWN)
        ).all()
        prod = prod_map.get(line.product_id)
        lines.append(
            StocktakeConflictLine(
                product_id=prod.public_id if prod else "",
                product_code=prod.product_code if prod else None,
                product_name=prod.product_name if prod else str(line.product_id),
                counted_quantity=int(line.counted_quantity),
                book_quantity=int(line.book_quantity),
                current_quantity=current,
                quantity_if_keep_difference=current + int(line.variance_quantity),
                quantity_if_keep_count=int(line.counted_quantity),
                movements=[
                    StocktakeConflictMovement(
                        movement_type=e.movement_type,  # type: ignore[arg-type]
                        quantity_delta=int(e.quantity_delta),
                        reference_code=e.reference_code,
                        occurred_at=e.occurred_at,
                    )
                    for e in latest
                ],
                movements_total=int(total),
                unexplained_delta=current - int(line.book_quantity) - int(explained),
            )
        )
    return StocktakeConflict(
        token=_stocktake_conflict_token(sess, moved),
        can_keep_difference=_can_keep_difference(moved, balances),
        lines=lines,
    )


def list_stocktakes(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> StocktakeListResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)

    conditions = [StocktakeSession.source_namespace == profile.source_namespace]
    if scope.enforced and not scope.has_all_access:
        conditions.append(StocktakeSession.location_id.in_(scope.allowed_location_ids))

    rows = (
        session.scalars(
            select(StocktakeSession)
            .options(selectinload(StocktakeSession.lines))
            .where(*conditions)
            .order_by(StocktakeSession.created_at.desc(), StocktakeSession.id.desc())
            .limit(50)
        )
        .unique()
        .all()
    )
    prod_ids = {line.product_id for row in rows for line in row.lines}
    prod_map = (
        {p.id: p for p in session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()}
        if prod_ids
        else {}
    )
    actors = _resolve_user_names(
        session,
        [uid for row in rows for uid in (row.created_by_user_id, row.posted_by_user_id)],
    )
    return StocktakeListResponse(
        items=[
            _stocktake_to_item(row, loc_map=loc_map, prod_map=prod_map, actors=actors)
            for row in rows
        ],
        total=len(rows),
    )


def create_stocktake_session(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateStocktakeRequest,
) -> StocktakeSessionItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc = _resolve_location_by_public_id(
        session, source_namespace=profile.source_namespace, location_id=payload.location_id
    )
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    prods_by_ref = _resolve_products_by_refs(
        session, source_namespace=profile.source_namespace, refs=[l.product_id for l in payload.lines]
    )
    prod_ids = [p.id for p in prods_by_ref.values()]
    if len(set(prod_ids)) != len(payload.lines):
        raise InvalidStockOperationError("Trong cùng phiếu kiểm kê không được chọn trùng một sản phẩm.")

    bal_rows = session.scalars(
        select(StockBalance).where(
            StockBalance.source_namespace == profile.source_namespace,
            StockBalance.location_id == loc.id,
            StockBalance.product_id.in_(prod_ids),
        )
    ).all()
    bal_by_pid = {b.product_id: b for b in bal_rows}

    now = _utc_now()
    sess = StocktakeSession(
        public_id=_gen_id("stk"),
        source_namespace=profile.source_namespace,
        stocktake_code=_gen_code("KK", now),
        location_id=loc.id,
        status="DRAFT",
        notes=payload.notes,
        created_by_user_id=current_user.id,
        freeze_book_at=now,
        created_at=now,
        updated_at=now,
    )
    session.add(sess)
    session.flush()

    for line_in in payload.lines:
        prod = prods_by_ref[line_in.product_id.strip()]
        book_qty = int(bal_by_pid[prod.id].on_hand_quantity) if prod.id in bal_by_pid else 0
        session.add(
            StocktakeLine(
                stocktake_id=sess.id,
                product_id=prod.id,
                book_quantity=book_qty,
                counted_quantity=int(line_in.counted_quantity),
                variance_quantity=int(line_in.counted_quantity) - book_qty,
                line_note=line_in.line_note,
            )
        )

    session.commit()
    invalidate_catalog_cache(profile.source_namespace)
    session.expire_all()
    reloaded = session.scalar(
        select(StocktakeSession)
        .options(selectinload(StocktakeSession.lines))
        .where(StocktakeSession.id == sess.id)
    )
    assert reloaded is not None
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)
    prod_map = {p.id: p for p in prods_by_ref.values()}
    actors = _resolve_user_names(session, [current_user.id])
    return _stocktake_to_item(reloaded, loc_map=loc_map, prod_map=prod_map, actors=actors)


def get_stocktake_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    stocktake_id: str,
) -> StocktakeSessionItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    sess = session.scalar(
        select(StocktakeSession)
        .options(selectinload(StocktakeSession.lines))
        .where(
            StocktakeSession.source_namespace == profile.source_namespace,
            StocktakeSession.public_id == stocktake_id.strip(),
        )
    )
    if sess is None:
        raise StockNotFoundError("Không tìm thấy phiếu kiểm kê.")
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)
    loc = loc_map.get(sess.location_id)
    if scope.enforced and not scope.has_all_access and loc is not None:
        assert_location_id_permitted(scope, loc.public_id)

    prod_ids = [l.product_id for l in sess.lines]
    prod_map = (
        {p.id: p for p in session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()}
        if prod_ids
        else {}
    )
    actors = _resolve_user_names(session, [sess.created_by_user_id, sess.posted_by_user_id])
    item = _stocktake_to_item(sess, loc_map=loc_map, prod_map=prod_map, actors=actors)
    return item.model_copy(update={"conflict": _stocktake_conflict(session, sess, prod_map=prod_map)})


def post_stocktake_session(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    stocktake_id: str,
    payload: PostStocktakeRequest,
) -> StocktakeSessionItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)

    if payload.idempotency_key:
        replay = session.scalar(
            select(StocktakeSession)
            .options(selectinload(StocktakeSession.lines))
            .where(
                StocktakeSession.source_namespace == profile.source_namespace,
                StocktakeSession.post_idempotency_key == payload.idempotency_key,
            )
        )
        if replay is not None and replay.public_id == stocktake_id.strip():
            loc = loc_map.get(replay.location_id)
            if scope.enforced and not scope.has_all_access and loc is not None:
                assert_location_id_permitted(scope, loc.public_id)
            prod_map = {
                p.id: p
                for p in session.scalars(
                    select(Product).where(Product.id.in_([l.product_id for l in replay.lines]))
                ).all()
            }
            actors = _resolve_user_names(session, [replay.created_by_user_id, replay.posted_by_user_id])
            return _stocktake_to_item(
                replay, loc_map=loc_map, prod_map=prod_map, actors=actors, idempotent_replay=True
            )

    sess = session.scalar(
        select(StocktakeSession)
        .options(selectinload(StocktakeSession.lines))
        .where(
            StocktakeSession.source_namespace == profile.source_namespace,
            StocktakeSession.public_id == stocktake_id.strip(),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if sess is None:
        raise StockNotFoundError("Không tìm thấy phiếu kiểm kê.")

    loc = loc_map.get(sess.location_id)
    if scope.enforced and not scope.has_all_access and loc is not None:
        assert_location_id_permitted(scope, loc.public_id)

    if sess.status == "POSTED":
        if payload.idempotency_key and sess.post_idempotency_key == payload.idempotency_key:
            prod_map = {
                p.id: p
                for p in session.scalars(
                    select(Product).where(Product.id.in_([l.product_id for l in sess.lines]))
                ).all()
            }
            actors = _resolve_user_names(session, [sess.created_by_user_id, sess.posted_by_user_id])
            return _stocktake_to_item(
                sess, loc_map=loc_map, prod_map=prod_map, actors=actors, idempotent_replay=True
            )
        raise StockConflictError(
            "Phiếu kiểm kê này đã được ghi sổ trước đó.",
            error_code="STOCKTAKE_ALREADY_POSTED",
        )

    if sess.status != "DRAFT":
        raise StockConflictError(
            "Chỉ phiếu kiểm kê ở trạng thái Nháp mới được phép ghi sổ.",
            error_code="STOCKTAKE_STATE_CONFLICT",
        )

    now = _utc_now()
    pairs = [(sess.location_id, line.product_id) for line in sess.lines]
    locked_bals = _ensure_and_lock_balances(
        session, source_namespace=profile.source_namespace, pairs=pairs, now=now
    )

    bal_by_pid = {pid: bal for (_, pid), bal in locked_bals.items()}
    moved = _stocktake_moved_lines(sess, bal_by_pid)
    resolution = payload.conflict_resolution
    if moved and resolution is None:
        raise StockConflictError(
            "Tồn kho đã thay đổi sau khi lưu số đếm. Hãy chọn giữ chênh lệch lúc đếm hoặc lấy theo số vừa đếm lại.",
            error_code="STOCKTAKE_BOOK_CHANGED",
        )
    if moved and resolution == "KEEP_COUNT" and payload.conflict_token != _stocktake_conflict_token(sess, moved):
        raise StockConflictError(
            "Tồn kho vừa thay đổi thêm. Hãy xem lại các giao dịch mới rồi chọn lại.",
            error_code="STOCKTAKE_BOOK_CHANGED",
        )
    if moved and resolution == "KEEP_DIFFERENCE" and not _can_keep_difference(moved, bal_by_pid):
        raise StockConflictError(
            "Không đủ tồn để trừ phần chênh lệch lúc đếm. Hãy đếm lại và lập phiếu kiểm kê mới.",
            error_code="STOCKTAKE_DIFFERENCE_NOT_APPLICABLE",
        )
    choice_note = ""
    choice_audit: dict[str, Any] | None = None
    if moved:
        moved_ids = [line.product_id for line, _ in moved]
        codes = dict(session.execute(select(Product.id, Product.public_id).where(Product.id.in_(moved_ids))).all())
        choice_note = {
            "KEEP_DIFFERENCE": " · Tồn đã đổi sau khi đếm: giữ chênh lệch lúc đếm",
            "KEEP_COUNT": " · Tồn đã đổi sau khi đếm: lấy theo số đếm",
        }[resolution or ""]
        # Built from the numbers before the post, written after the totals (see lock_stock_totals_in_tx).
        choice_audit = dict(
            event_domain="OPERATIONS",
            event_action="STOCKTAKE_CONFLICT_RESOLVED",
            severity="WARNING",
            actor_user_id=current_user.id,
            actor_username=current_user.username,
            actor_role=current_user.role,
            location_id=sess.location_id,
            target_type="STOCKTAKE",
            target_id=sess.public_id,
            summary_vi=f"Chốt phiếu kiểm kê {sess.stocktake_code} khi tồn đã thay đổi sau lúc đếm"
            + (": giữ chênh lệch lúc đếm." if resolution == "KEEP_DIFFERENCE" else ": lấy theo số đếm."),
            details={
                "resolution": resolution,
                "counted_at": sess.freeze_book_at.isoformat(),
                "lines_changed": len(moved),
                "lines": [
                    {
                        "product": codes[line.product_id],
                        "counted": int(line.counted_quantity),
                        "book_at_count": int(line.book_quantity),
                        "stock_before": current,
                        "stock_after": (
                            current + int(line.variance_quantity)
                            if resolution == "KEEP_DIFFERENCE"
                            else int(line.counted_quantity)
                        ),
                    }
                    for line, current in moved
                ],
            },
        )

    changed_prods: list[int] = []
    for line in sess.lines:
        bal = locked_bals[(sess.location_id, line.product_id)]
        if resolution != "KEEP_DIFFERENCE":
            line.book_quantity = int(bal.on_hand_quantity)
            line.variance_quantity = int(line.counted_quantity) - line.book_quantity
        line.posted_delta = line.variance_quantity
        if line.variance_quantity != 0:
            changed_prods.append(line.product_id)
            mtype = "STOCKTAKE_GAIN" if line.variance_quantity > 0 else "STOCKTAKE_LOSS"
            reason = (
                line.line_note
                or sess.notes
                or f"Ghi sổ kiểm kê thực tế {sess.stocktake_code}"
            )[: 500 - len(choice_note)] + choice_note
            idemp = (
                f"stk:{payload.idempotency_key}"[:64]
                if payload.idempotency_key
                else f"stk:{sess.public_id}"[:64]
            )
            _append_ledger_and_apply_balance(
                session,
                balance=bal,
                movement_type=mtype,
                quantity_delta=line.variance_quantity,
                reference_doc_type="STOCKTAKE",
                reference_doc_id=sess.public_id,
                reference_code=sess.stocktake_code,
                reason=reason,
                actor_user_id=current_user.id,
                occurred_at=now,
                idempotency_key=idemp,
                valuation=(
                    value_proportional_issue(bal, -int(line.variance_quantity)) if line.variance_quantity < 0 else None
                ),
            )

    sess.status = "POSTED"
    sess.post_idempotency_key = payload.idempotency_key
    sess.posted_by_user_id = current_user.id
    sess.posted_at = now
    sess.updated_at = now

    _sync_legacy_projections_for_products_in_tx(
        session,
        source_namespace=profile.source_namespace,
        product_ids=changed_prods,
        actor_user_id=current_user.id,
        now=now,
    )
    if choice_audit is not None:
        record_central_audit_event(session, source_namespace=profile.source_namespace, now=now, **choice_audit)

    session.commit()
    invalidate_catalog_cache(profile.source_namespace)
    session.expire_all()
    reloaded = session.scalar(
        select(StocktakeSession)
        .options(selectinload(StocktakeSession.lines))
        .where(StocktakeSession.id == sess.id)
    )
    assert reloaded is not None
    prod_map = {
        p.id: p
        for p in session.scalars(
            select(Product).where(Product.id.in_([l.product_id for l in reloaded.lines]))
        ).all()
    }
    actors = _resolve_user_names(session, [reloaded.created_by_user_id, reloaded.posted_by_user_id])
    return _stocktake_to_item(reloaded, loc_map=loc_map, prod_map=prod_map, actors=actors)


def _public_lot_ids(trf: StockTransfer) -> dict[int, str]:
    ids = {p.source_lot_id for l in trf.lines for p in l.lots}
    session = object_session(trf)
    if not ids or session is None:
        return {}
    return {
        int(row.id): row.public_id
        for row in session.execute(select(InventoryLot.id, InventoryLot.public_id).where(InventoryLot.id.in_(ids)))
    }


def _transfer_to_item(
    trf: StockTransfer,
    *,
    loc_map: dict[int, OrgLocation],
    prod_map: dict[int, Product],
    actors: dict[int, str],
    idempotent_replay: bool = False,
    totals: Any = None,
) -> StockTransferItem:
    """With ``totals`` (count and sums from SQL) the lines and receipts are left out and never read."""
    src = loc_map.get(trf.source_location_id)
    dst = loc_map.get(trf.destination_location_id)
    lines_out: list[StockTransferLineItem] = []
    tot_req = 0
    tot_disp = 0
    tot_recv = 0
    tot_tr = 0
    today = business_today_vn()
    lines = trf.lines if totals is None else []
    lot_ids = _public_lot_ids(trf) if totals is None else {}
    for l in lines:
        prod = prod_map.get(l.product_id)
        rem = max(0, int(l.dispatched_qty) - int(l.received_qty) - int(l.returned_to_source_qty) - int(l.transit_loss_qty))
        tot_req += int(l.requested_qty)
        tot_disp += int(l.dispatched_qty)
        tot_recv += int(l.received_qty)
        tot_tr += rem
        lines_out.append(
            StockTransferLineItem(
                product_id=prod.public_id if prod else "",
                product_code=prod.product_code if prod else None,
                external_product_id=prod.external_product_id if prod else str(l.product_id),
                product_name=prod.product_name if prod else str(l.product_id),
                requested_qty=int(l.requested_qty),
                dispatched_qty=int(l.dispatched_qty),
                received_qty=int(l.received_qty),
                returned_to_source_qty=int(l.returned_to_source_qty),
                transit_loss_qty=int(l.transit_loss_qty),
                remaining_in_transit_qty=rem,
                lots=[
                    StockTransferLotItem(
                        **lot_label(p, today),
                        lot_id=lot_ids[p.source_lot_id],
                        dispatched_qty=p.dispatched_qty,
                        received_qty=p.received_qty,
                        returned_to_source_qty=p.returned_to_source_qty,
                        transit_loss_qty=p.transit_loss_qty,
                        remaining_in_transit_qty=in_transit(p),
                    )
                    for p in l.lots
                ],
                unlotted_dispatched_qty=max(0, int(l.dispatched_qty) - sum(p.dispatched_qty for p in l.lots)),
                unlotted_in_transit_qty=max(0, rem - sum(in_transit(p) for p in l.lots)),
                line_note=l.line_note,
            )
        )

    if totals is not None:
        tot_req, tot_disp, tot_recv, tot_tr = (
            int(totals.requested), int(totals.dispatched), int(totals.received), int(totals.on_the_way)
        )

    receipts_out: list[StockTransferReceiptItem] = []
    for rec in trf.receipts if totals is None else []:
        rlines = [
            StockTransferReceiptLineItem(
                product_id=prod_map[rl.product_id].public_id if rl.product_id in prod_map else "",
                product_code=prod_map[rl.product_id].product_code if rl.product_id in prod_map else None,
                external_product_id=prod_map[rl.product_id].external_product_id if rl.product_id in prod_map else str(rl.product_id),
                product_name=prod_map[rl.product_id].product_name if rl.product_id in prod_map else str(rl.product_id),
                received_qty=int(rl.received_qty),
                discrepancy_qty=int(rl.discrepancy_qty),
                discrepancy_resolution=rl.discrepancy_resolution,  # type: ignore[arg-type]
                discrepancy_reason=rl.discrepancy_reason,
                linked_adjustment_doc_id=rl.linked_adjustment_doc_id,
            )
            for rl in rec.lines
        ]
        receipts_out.append(
            StockTransferReceiptItem(
                receipt_id=rec.public_id,
                receipt_code=rec.receipt_code,
                received_by_display_name=actors.get(rec.received_by_user_id, "Nhân viên kho"),
                note=rec.note,
                received_at=rec.received_at,
                lines=rlines,
            )
        )

    return StockTransferItem(
        transfer_id=trf.public_id,
        transfer_code=trf.transfer_code,
        source_location_id=src.public_id if src else "",
        source_location_name=src.location_name if src else str(trf.source_location_id),
        destination_location_id=dst.public_id if dst else "",
        destination_location_name=dst.location_name if dst else str(trf.destination_location_id),
        status=trf.status,  # type: ignore[arg-type]
        note=trf.note,
        created_by_display_name=actors.get(trf.created_by_user_id, "Quản lý"),
        dispatched_by_display_name=actors.get(trf.dispatched_by_user_id) if trf.dispatched_by_user_id else None,
        dispatched_at=trf.dispatched_at,
        completed_at=trf.completed_at,
        created_at=trf.created_at,
        total_requested_units=tot_req,
        total_dispatched_units=tot_disp,
        total_received_units=tot_recv,
        total_in_transit_units=tot_tr,
        idempotent_replay=idempotent_replay,
        line_count=len(lines_out) if totals is None else int(totals.lines),
        lines=lines_out,
        receipts=receipts_out,
    )


def _transfer_totals(session: Session, transfer_ids: list[int]) -> dict[int, Any]:
    if not transfer_ids:
        return {}
    line = StockTransferLine
    settled = line.received_qty + line.returned_to_source_qty + line.transit_loss_qty
    return {
        int(row.transfer_id): row
        for row in session.execute(
            select(
                line.transfer_id,
                func.count(line.id).label("lines"),
                func.sum(line.requested_qty).label("requested"),
                func.sum(line.dispatched_qty).label("dispatched"),
                func.sum(line.received_qty).label("received"),
                func.sum(func.greatest(0, line.dispatched_qty - settled)).label("on_the_way"),
            )
            .where(line.transfer_id.in_(transfer_ids))
            .group_by(line.transfer_id)
        )
    }


def _load_transfer_full(
    session: Session,
    *,
    source_namespace: str,
    transfer_public_id: str,
    for_update: bool = False,
) -> StockTransfer:
    stmt = (
        select(StockTransfer)
        .options(
            selectinload(StockTransfer.lines),
            selectinload(StockTransfer.receipts).selectinload(StockTransferReceipt.lines),
        )
        .where(
            StockTransfer.source_namespace == source_namespace,
            StockTransfer.public_id == transfer_public_id.strip(),
        )
    )
    if for_update:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    trf = session.scalar(stmt)
    if trf is None:
        raise StockNotFoundError("Không tìm thấy phiếu chuyển kho.")
    return trf


def list_transfers(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    finished_lines: bool = True,
) -> StockTransferListResponse:
    """``finished_lines=False`` leaves the lines and receipts out of transfers nobody has to act on any more."""
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)

    conditions = [StockTransfer.source_namespace == profile.source_namespace]
    if scope.enforced and not scope.has_all_access:
        conditions.append(
            or_(
                StockTransfer.source_location_id.in_(scope.allowed_location_ids),
                StockTransfer.destination_location_id.in_(scope.allowed_location_ids),
            )
        )

    found = session.execute(
        select(StockTransfer.id, StockTransfer.status)
        .where(*conditions)
        .order_by(StockTransfer.created_at.desc(), StockTransfer.id.desc())
        .limit(50)
    ).all()
    brief = {int(row.id) for row in found if not finished_lines and row.status in ("RECEIVED", "CANCELLED")}
    totals = _transfer_totals(session, sorted(brief))
    brief &= totals.keys()
    full = [row.id for row in found if row.id not in brief]
    loaded = {
        row.id: row
        for row in [
            *session.scalars(select(StockTransfer).where(StockTransfer.id.in_(brief))),
            *session.scalars(
                select(StockTransfer)
                .options(
                    selectinload(StockTransfer.lines),
                    selectinload(StockTransfer.receipts).selectinload(StockTransferReceipt.lines),
                )
                .where(StockTransfer.id.in_(full))
            ),
        ]
    }
    rows = [loaded[row.id] for row in found if row.id in loaded]
    with_lines = [row for row in rows if row.id not in brief]
    prod_ids = {l.product_id for row in with_lines for l in row.lines}
    prod_map = (
        {p.id: p for p in session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()}
        if prod_ids
        else {}
    )
    actor_ids = [
        uid
        for row in rows
        for uid in (
            row.created_by_user_id,
            row.dispatched_by_user_id,
            *(r.received_by_user_id for r in (() if row.id in brief else row.receipts)),
        )
    ]
    actors = _resolve_user_names(session, actor_ids)
    return StockTransferListResponse(
        items=[
            _transfer_to_item(row, loc_map=loc_map, prod_map=prod_map, actors=actors, totals=totals.get(row.id))
            for row in rows
        ],
        total=len(rows),
    )


def get_transfer_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    transfer_id: str,
) -> StockTransferItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)
    trf = _load_transfer_full(
        session, source_namespace=profile.source_namespace, transfer_public_id=transfer_id
    )
    if scope.enforced and not scope.has_all_access:
        if (
            trf.source_location_id not in scope.allowed_location_ids
            and trf.destination_location_id not in scope.allowed_location_ids
        ):
            raise LocationAccessDeniedError(
                "Bạn không có quyền xem phiếu chuyển kho thuộc các chi nhánh ngoài phạm vi được cấp."
            )
    prod_ids = [l.product_id for l in trf.lines]
    prod_map = (
        {p.id: p for p in session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()}
        if prod_ids
        else {}
    )
    actor_ids = [trf.created_by_user_id, trf.dispatched_by_user_id, *(r.received_by_user_id for r in trf.receipts)]
    actors = _resolve_user_names(session, actor_ids)
    return _transfer_to_item(trf, loc_map=loc_map, prod_map=prod_map, actors=actors)


def assert_may_send_goods_from(
    session: Session, *, current_user: AuthUserPublic, source_namespace: str, source: OrgLocation
) -> None:
    """Asking for a store's goods needs stock permission and access to that store."""
    if "inventory:adjust" not in current_user.permissions:
        raise RolePermissionDeniedError()
    scope = _resolve_scope(session, current_user=current_user, source_namespace=source_namespace)
    assert_location_id_permitted(scope, source.public_id)


def create_transfer_in_tx(
    session: Session,
    *,
    current_user: AuthUserPublic,
    source_namespace: str,
    source: OrgLocation,
    destination: OrgLocation,
    lines: Sequence[tuple[int, int, str | None]],
    note: str | None,
    commerce_order_id: int | None = None,
) -> StockTransfer:
    """Draft a transfer on the caller's transaction. `lines` holds (product row id, units, line note).

    The one door for a person asking for another store's goods, so every screen checks the same rights.
    """
    if source.id == destination.id:
        raise InvalidStockOperationError("Kho xuất và kho nhận phải khác nhau.")
    if source.is_system_unknown or destination.is_system_unknown:
        raise InvalidStockOperationError("Không thể tạo phiếu chuyển kho trực tiếp từ/đến nhóm chưa xác định đơn vị.")
    assert_may_send_goods_from(session, current_user=current_user, source_namespace=source_namespace, source=source)

    now = _utc_now()
    trf = StockTransfer(
        public_id=_gen_id("trf"),
        source_namespace=source_namespace,
        transfer_code=_gen_code("CK", now),
        source_location_id=source.id,
        destination_location_id=destination.id,
        status="DRAFT",
        note=note,
        commerce_order_id=commerce_order_id,
        created_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(trf)
    session.flush()
    session.add_all(
        StockTransferLine(
            transfer_id=trf.id,
            product_id=product_id,
            requested_qty=quantity,
            dispatched_qty=0,
            received_qty=0,
            returned_to_source_qty=0,
            transit_loss_qty=0,
            line_note=line_note,
        )
        for product_id, quantity, line_note in lines
    )
    return trf


def quick_execute_transfer(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: QuickExecuteTransferRequest,
) -> QuickExecuteTransferResponse:
    """1-click atomic transfer execution (FEFO lot allocation, zero supplier disbursement, immediate stock update)."""
    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    if not has_applied_cutover(session, source_namespace=ns):
        raise StockConflictError(
            "Vui lòng hoàn tất mở sổ tồn kho đầu kỳ trước khi thực hiện điều chuyển kho.",
            error_code="CUTOVER_REQUIRED",
        )

    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    src = _resolve_location_by_public_id(
        session, source_namespace=ns, location_id=payload.source_location_id
    )
    dst = _resolve_location_by_public_id(
        session, source_namespace=ns, location_id=payload.destination_location_id
    )
    if src.id == dst.id:
        raise InvalidStockOperationError("Kho xuất và cơ sở nhận phải khác nhau.")
    if src.is_system_unknown or dst.is_system_unknown:
        raise InvalidStockOperationError("Không thể điều chuyển trực tiếp từ/đến nhóm chưa xác định đơn vị.")

    assert_may_send_goods_from(session, current_user=current_user, source_namespace=ns, source=src)
    if payload.mode == "EXECUTE_IMMEDIATELY" and scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, dst.public_id)

    prods_by_ref = _resolve_products_by_refs(
        session, source_namespace=ns, refs=[line.product_id for line in payload.lines]
    )
    if len({p.id for p in prods_by_ref.values()}) != len(payload.lines):
        raise InvalidStockOperationError("Trong cùng phiếu điều chuyển không được chọn trùng sản phẩm.")
    resolved_lines = [
        (prods_by_ref[line.product_id.strip()], int(line.quantity), line.line_note)
        for line in payload.lines
    ]
    loc_map = _load_locations_map(session, source_namespace=ns)

    # Idempotency check (serialize concurrent retries cleanly via advisory lock)
    if payload.idempotency_key:
        session.execute(
            select(func.pg_advisory_xact_lock(func.hashtextextended(f"qtrf:{ns}:{payload.idempotency_key}", 0)))
        )
        replay = session.scalar(
            select(StockTransfer)
            .options(
                selectinload(StockTransfer.lines).selectinload(StockTransferLine.lots),
                selectinload(StockTransfer.receipts).selectinload(StockTransferReceipt.lines),
            )
            .where(
                StockTransfer.source_namespace == ns,
                StockTransfer.dispatch_idempotency_key == payload.idempotency_key,
            )
        )
        if replay is not None:
            expected_sig = sorted((prod.id, qty) for prod, qty, _ in resolved_lines)
            actual_sig = sorted((int(l.product_id), int(l.requested_qty)) for l in replay.lines)
            expected_status = "RECEIVED" if payload.mode == "EXECUTE_IMMEDIATELY" else "IN_TRANSIT"
            if (
                replay.source_location_id != src.id
                or replay.destination_location_id != dst.id
                or actual_sig != expected_sig
                or replay.status != expected_status
            ):
                raise StockConflictError(
                    "Khóa chống gửi lặp điều chuyển đã được dùng cho nội dung khác.",
                    error_code="IDEMPOTENCY_KEY_CONFLICT",
                )
            prod_map = {p.id: p for p, _, _ in resolved_lines}
            actor_ids = [
                replay.created_by_user_id,
                replay.dispatched_by_user_id,
                *(r.received_by_user_id for r in replay.receipts),
            ]
            item = _transfer_to_item(
                replay,
                loc_map=loc_map,
                prod_map=prod_map,
                actors=_resolve_user_names(session, actor_ids),
                idempotent_replay=True,
            )
            tot_u = sum(qty for _, qty, _ in resolved_lines)
            return QuickExecuteTransferResponse(
                transfer=item,
                mode=payload.mode,
                cash_outflow_vnd="0",
                summary_vi=(
                    f"Đã hoàn tất điều chuyển {item.transfer_code}: {tot_u} đơn vị từ "
                    f"{src.location_name} sang {dst.location_name} (Chi mua mới: 0 ₫)."
                    if payload.mode == "EXECUTE_IMMEDIATELY"
                    else f"Đã xuất kho đang vận chuyển {item.transfer_code}: {tot_u} đơn vị từ "
                    f"{src.location_name} sang {dst.location_name} (Chi mua mới: 0 ₫)."
                ),
                idempotent_replay=True,
            )

    now = _utc_now()
    changed_pids = [prod.id for prod, _, _ in resolved_lines]

    from app.modules.commerce.scheduled_pickup import SupplyDoc, goods_arrived_in_tx, lock_waiting_orders

    waiting_orders = (
        lock_waiting_orders(
            session,
            source_namespace=ns,
            location_id=int(dst.id),
            product_ids=changed_pids,
        )
        if payload.mode == "EXECUTE_IMMEDIATELY"
        else []
    )
    pairs: list[tuple[int, int]] = []
    for prod, _, _ in resolved_lines:
        pairs.append((src.id, prod.id))
        pairs.append((dst.id, prod.id))
    locked_bals = _ensure_and_lock_balances(session, source_namespace=ns, pairs=pairs, now=now)

    lots_at_source = lot_stock_map(
        session,
        source_namespace=ns,
        location_ids=[src.id],
        product_ids=changed_pids,
    )

    # Validate sellable stock for every line BEFORE mutating any row
    for prod, qty, _ in resolved_lines:
        src_bal = locked_bals[(src.id, prod.id)]
        avail = sellable_units(src_bal, lots_at_source)
        if avail < qty:
            unit_lbl = (prod.unit or "đơn vị").strip() or "đơn vị"
            raise InsufficientStockError(
                f"Tồn khả dụng của '{prod.product_name}' tại {src.location_name} chỉ còn {avail} {unit_lbl}, "
                f"không đủ để điều chuyển {qty} {unit_lbl}."
            )

    immediate = payload.mode == "EXECUTE_IMMEDIATELY"
    trf = StockTransfer(
        public_id=_gen_id("trf"),
        source_namespace=ns,
        transfer_code=_gen_code("CK", now),
        source_location_id=src.id,
        destination_location_id=dst.id,
        status="RECEIVED" if immediate else "IN_TRANSIT",
        note=payload.note or f"Điều chuyển nhanh từ {src.location_name} sang {dst.location_name}",
        dispatch_idempotency_key=payload.idempotency_key,
        created_by_user_id=current_user.id,
        dispatched_by_user_id=current_user.id,
        dispatched_at=now,
        completed_at=now if immediate else None,
        created_at=now,
        updated_at=now,
    )
    session.add(trf)
    session.flush()

    rec: StockTransferReceipt | None = None
    if immediate:
        rec = StockTransferReceipt(
            public_id=_gen_id("trcv"),
            source_namespace=ns,
            receipt_code=_gen_code("PNK", now),
            transfer_id=trf.id,
            destination_location_id=dst.id,
            idempotency_key=f"qrcv:{payload.idempotency_key}"[:64] if payload.idempotency_key else None,
            note=payload.note or f"Hoàn tất điều chuyển nhanh {trf.transfer_code}",
            received_by_user_id=current_user.id,
            received_at=now,
        )
        session.add(rec)
        session.flush()

    total_units = 0
    for prod, qty, line_note in resolved_lines:
        total_units += qty
        tline = StockTransferLine(
            transfer_id=trf.id,
            product_id=prod.id,
            requested_qty=qty,
            dispatched_qty=qty,
            received_qty=qty if immediate else 0,
            returned_to_source_qty=0,
            transit_loss_qty=0,
            line_note=line_note,
        )
        session.add(tline)
        session.flush()

        src_bal = locked_bals[(src.id, prod.id)]
        dst_bal = locked_bals[(dst.id, prod.id)]

        moved = value_proportional_issue(src_bal, qty)
        disp_reason = f"Xuất điều chuyển {trf.transfer_code} đến {dst.location_name}"
        if 0 < moved.verified_quantity < qty:
            disp_reason = f"{disp_reason} (SL giá vốn xác thực: {moved.verified_quantity}/{qty})"

        out_entry = _append_ledger_and_apply_balance(
            session,
            balance=src_bal,
            movement_type="TRANSFER_OUT",
            quantity_delta=-qty,
            reference_doc_type="TRANSFER",
            reference_doc_id=trf.public_id,
            reference_code=trf.transfer_code,
            counterparty_location_id=dst.id,
            reason=disp_reason[:500],
            actor_user_id=current_user.id,
            occurred_at=now,
            idempotency_key=f"qtrf_out:{trf.public_id}:{prod.id}"[:64],
            valuation=moved,
            lots_out=None,  # Automatic FEFO lot allocation
        )
        session.flush()

        moved_shares = lots_moved_by(session, [out_entry.id], movement_types=("LOT_TRANSFER_OUT",)).get(out_entry.id, [])
        for share in moved_shares:
            require_same_dates(session, balance=dst_bal, share=share, place=dst.location_name)
            tline.lots.append(
                StockTransferLineLot(
                    source_lot_id=share.lot_id,
                    dispatch_ledger_entry_id=out_entry.id,
                    lot_code=share.lot_code,
                    manufactured_date=share.manufactured_date,
                    expiry_date=share.expiry_date,
                    expiry_date_type=share.expiry_date_type,
                    dispatched_qty=share.quantity,
                    received_qty=share.quantity if immediate else 0,
                )
            )

        if immediate and rec is not None:
            in_entry = _append_ledger_and_apply_balance(
                session,
                balance=dst_bal,
                movement_type="TRANSFER_IN",
                quantity_delta=qty,
                reference_doc_type="TRANSFER_RECEIPT",
                reference_doc_id=rec.public_id,
                reference_code=rec.receipt_code,
                counterparty_location_id=src.id,
                reason=f"Nhận điều chuyển nhanh {trf.transfer_code} từ {src.location_name}"[:500],
                actor_user_id=current_user.id,
                occurred_at=now,
                idempotency_key=f"qtrf_in:{rec.public_id}:{prod.id}"[:64],
                valuation=moved,
            )
            if moved_shares:
                add_lots_in_tx(
                    session,
                    balance=dst_bal,
                    entry=in_entry,
                    shares=moved_shares,
                    movement_type="LOT_TRANSFER_IN",
                    source_type="TRANSFER_RECEIPT",
                    place=dst.location_name,
                    actor_user_id=current_user.id,
                    now=now,
                )
            session.add(
                StockTransferReceiptLine(
                    receipt_id=rec.id,
                    transfer_line_id=tline.id,
                    product_id=prod.id,
                    received_qty=qty,
                    discrepancy_qty=0,
                    discrepancy_resolution=None,
                    discrepancy_reason=None,
                    linked_adjustment_doc_id=None,
                )
            )
        else:
            src_bal.outbound_in_transit_quantity = int(src_bal.outbound_in_transit_quantity) + qty
            dst_bal.inbound_in_transit_quantity = int(dst_bal.inbound_in_transit_quantity) + qty
            dst_bal.updated_at = now

    if immediate and rec is not None:
        goods_arrived_in_tx(
            session,
            orders=waiting_orders,
            location_id=int(dst.id),
            balances=locked_bals,
            supply=SupplyDoc("TRANSFER_RECEIPT", rec.receipt_code),
            now=now,
        )

    _sync_legacy_projections_for_products_in_tx(
        session,
        source_namespace=ns,
        product_ids=changed_pids,
        actor_user_id=current_user.id,
        now=now,
    )

    record_central_audit_event(
        session,
        source_namespace=ns,
        event_domain="OPERATIONS",
        event_action="STOCK_TRANSFER_QUICK_EXECUTED",
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=src.id,
        target_type="STOCK_TRANSFER",
        target_id=trf.public_id,
        summary_vi=(
            f"Điều chuyển nhanh {trf.transfer_code} ({'hoàn tất ngay' if immediate else 'đang vận chuyển'}): "
            f"{total_units} đơn vị từ {src.location_name} sang {dst.location_name} (Chi mua mới: 0 ₫)."
        )[:500],
        details={
            "transfer_code": trf.transfer_code,
            "receipt_code": rec.receipt_code if rec is not None else None,
            "mode": payload.mode,
            "total_units": total_units,
            "cash_outflow_vnd": "0",
        },
        now=now,
    )

    if dst.location_type == "STORE":
        from app.modules.messaging.directive_schemas import DirectiveDocument, DirectiveFact
        from app.modules.messaging.directives import DirectiveDraft, issue_directive_in_tx

        facts = [
            DirectiveFact(
                label=prod.product_name[:280],
                value=f"{qty:,} {prod.unit or 'đơn vị'} từ {src.location_name}".replace(",", "."),
            )
            for prod, qty, _ in resolved_lines[:6]
        ]
        if len(resolved_lines) > 6:
            facts.append(
                DirectiveFact(
                    label="Các mặt hàng khác",
                    value=f"+{len(resolved_lines) - 6} mặt hàng trong phiếu {trf.transfer_code}",
                )
            )
        issue_directive_in_tx(
            session,
            ns=ns,
            actor=current_user,
            draft=DirectiveDraft(
                category="STOCK",
                priority="IMPORTANT",
                title=(
                    f"Đã điều chuyển {total_units} đơn vị từ {src.location_name} về {dst.location_name}"
                    if immediate
                    else f"Hàng đang vận chuyển ({total_units} đơn vị) từ {src.location_name} về {dst.location_name}"
                )[:180],
                body_text=(
                    f"Phiếu điều chuyển {trf.transfer_code} đã hoàn tất cập nhật sổ tồn tại cơ sở (Chi mua mới: 0 ₫). "
                    "Quản lý cơ sở kiểm tra và sắp xếp hàng lên kệ bán."
                    if immediate
                    else f"Phiếu điều chuyển {trf.transfer_code} đã xuất kho đang trên đường vận chuyển. "
                    "Quản lý cơ sở chuẩn bị kiểm đếm và xác nhận nhập kho khi hàng tới."
                ),
                key_metric=f"{total_units} đơn vị · 0 ₫",
                location_ids=[int(dst.id)],
                facts=facts,
                documents=[
                    DirectiveDocument(
                        kind="TRANSFER",
                        code=trf.transfer_code,
                        href=f"/inventory?tab=transfers&transfer={trf.public_id}",
                    )
                ],
                source_type="REPLENISHMENT_PLAN",
                source_key=f"qtrf:{trf.public_id}",
            ),
        )

    session.commit()
    invalidate_catalog_cache(ns)
    from app.modules.messaging.realtime import notify_messaging_subscribers
    from app.modules.realtime.pulse_engine import emit_realtime_pulse

    notify_messaging_subscribers()
    emit_realtime_pulse(
        "inventory",
        "decisions_alerts",
        "products_pricing",
        "messages_directives",
        source_namespace=ns,
    )

    session.expire_all()
    reloaded = _load_transfer_full(session, source_namespace=ns, transfer_public_id=trf.public_id)
    prod_map = {
        p.id: p
        for p in session.scalars(select(Product).where(Product.id.in_(changed_pids))).all()
    }
    actor_ids = [
        reloaded.created_by_user_id,
        reloaded.dispatched_by_user_id,
        *(r.received_by_user_id for r in reloaded.receipts),
    ]
    item = _transfer_to_item(
        reloaded,
        loc_map=loc_map,
        prod_map=prod_map,
        actors=_resolve_user_names(session, actor_ids),
    )
    summary_vi = (
        f"Đã hoàn tất điều chuyển {item.transfer_code}: −{total_units} từ {src.location_name}, "
        f"+{total_units} vào {dst.location_name} (Chi tiền mua mới: 0 ₫)."
        if immediate
        else f"Đã xuất kho đang vận chuyển {item.transfer_code}: {total_units} đơn vị từ "
        f"{src.location_name} sang {dst.location_name} (chờ cơ sở xác nhận nhận hàng · Chi mua mới: 0 ₫)."
    )
    return QuickExecuteTransferResponse(
        transfer=item,
        mode=payload.mode,
        cash_outflow_vnd="0",
        summary_vi=summary_vi,
        idempotent_replay=False,
    )


def create_transfer(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateTransferRequest,
) -> StockTransferItem:
    profile = resolve_sales_source_profile(settings, None)
    src = _resolve_location_by_public_id(
        session, source_namespace=profile.source_namespace, location_id=payload.source_location_id
    )
    dst = _resolve_location_by_public_id(
        session, source_namespace=profile.source_namespace, location_id=payload.destination_location_id
    )
    prods_by_ref = _resolve_products_by_refs(
        session, source_namespace=profile.source_namespace, refs=[l.product_id for l in payload.lines]
    )
    if len({p.id for p in prods_by_ref.values()}) != len(payload.lines):
        raise InvalidStockOperationError("Trong cùng phiếu chuyển kho không được chọn trùng sản phẩm.")

    trf = create_transfer_in_tx(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
        source=src,
        destination=dst,
        lines=[(prods_by_ref[l.product_id.strip()].id, int(l.requested_qty), l.line_note) for l in payload.lines],
        note=payload.note,
    )
    session.commit()
    session.expire_all()
    reloaded = _load_transfer_full(
        session, source_namespace=profile.source_namespace, transfer_public_id=trf.public_id
    )
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)
    prod_map = {p.id: p for p in prods_by_ref.values()}
    actors = _resolve_user_names(session, [current_user.id])
    return _transfer_to_item(reloaded, loc_map=loc_map, prod_map=prod_map, actors=actors)


def dispatch_transfer(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    transfer_id: str,
    payload: DispatchTransferRequest,
) -> StockTransferItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)

    if payload.idempotency_key:
        replay = session.scalar(
            select(StockTransfer)
            .options(
                selectinload(StockTransfer.lines),
                selectinload(StockTransfer.receipts).selectinload(StockTransferReceipt.lines),
            )
            .where(
                StockTransfer.source_namespace == profile.source_namespace,
                StockTransfer.dispatch_idempotency_key == payload.idempotency_key,
            )
        )
        if replay is not None and replay.public_id == transfer_id.strip():
            src = loc_map.get(replay.source_location_id)
            if scope.enforced and not scope.has_all_access and src is not None:
                assert_location_id_permitted(scope, src.public_id)
            prod_map = {
                p.id: p
                for p in session.scalars(
                    select(Product).where(Product.id.in_([l.product_id for l in replay.lines]))
                ).all()
            }
            actor_ids = [replay.created_by_user_id, replay.dispatched_by_user_id, *(r.received_by_user_id for r in replay.receipts)]
            return _transfer_to_item(
                replay, loc_map=loc_map, prod_map=prod_map, actors=_resolve_user_names(session, actor_ids), idempotent_replay=True
            )

    from app.modules.commerce.scheduled_pickup import let_goods_leave_in_tx, lock_orders_for_transfer

    orders = lock_orders_for_transfer(
        session, source_namespace=profile.source_namespace, transfer_public_id=transfer_id
    )
    trf = _load_transfer_full(
        session,
        source_namespace=profile.source_namespace,
        transfer_public_id=transfer_id,
        for_update=True,
    )
    src = loc_map.get(trf.source_location_id)
    dst = loc_map.get(trf.destination_location_id)
    if scope.enforced and not scope.has_all_access and src is not None:
        assert_location_id_permitted(scope, src.public_id)

    if trf.status != "DRAFT":
        if payload.idempotency_key and trf.dispatch_idempotency_key == payload.idempotency_key:
            prod_map = {
                p.id: p
                for p in session.scalars(
                    select(Product).where(Product.id.in_([l.product_id for l in trf.lines]))
                ).all()
            }
            actor_ids = [trf.created_by_user_id, trf.dispatched_by_user_id, *(r.received_by_user_id for r in trf.receipts)]
            return _transfer_to_item(
                trf, loc_map=loc_map, prod_map=prod_map, actors=_resolve_user_names(session, actor_ids), idempotent_replay=True
            )
        raise StockConflictError(
            "Chỉ phiếu chuyển kho ở trạng thái Nháp mới có thể xuất vận chuyển.",
            error_code="STOCK_TRANSFER_STATE_CONFLICT",
        )

    now = _utc_now()
    pairs: list[tuple[int, int]] = []
    for l in trf.lines:
        pairs.append((trf.source_location_id, l.product_id))
        pairs.append((trf.destination_location_id, l.product_id))

    locked_bals = _ensure_and_lock_balances(
        session, source_namespace=profile.source_namespace, pairs=pairs, now=now
    )
    for order in orders:
        let_goods_leave_in_tx(session, order=order, transfer=trf, balances=locked_bals, now=now)

    lots_at_source = lot_stock_map(
        session,
        source_namespace=profile.source_namespace,
        location_ids=[trf.source_location_id],
        product_ids=[l.product_id for l in trf.lines],
    )
    dst_name = dst.location_name if dst else str(trf.destination_location_id)
    chosen_lots = _chosen_lots_to_send(session, trf=trf, payload=payload, balances=locked_bals)
    changed_pids: list[int] = []
    for l in trf.lines:
        src_bal = locked_bals[(trf.source_location_id, l.product_id)]
        dst_bal = locked_bals[(trf.destination_location_id, l.product_id)]
        qty = int(l.requested_qty)
        if sellable_units(src_bal, lots_at_source) < qty:
            raise InsufficientStockError(
                "Tồn kho khả dụng (đã trừ hàng đặt giữ và lô hết hạn/cách ly) tại kho xuất không đủ để xuất điều chuyển."
            )
        l.dispatched_qty = qty
        src_bal.outbound_in_transit_quantity = int(src_bal.outbound_in_transit_quantity) + qty
        dst_bal.inbound_in_transit_quantity = int(dst_bal.inbound_in_transit_quantity) + qty
        dst_bal.updated_at = now
        changed_pids.append(l.product_id)

        moved = value_proportional_issue(src_bal, qty)
        disp_reason = f"Xuất chuyển kho {trf.transfer_code} đến {dst_name}"
        if 0 < moved.verified_quantity < qty:
            disp_reason = f"{disp_reason} (SL giá vốn xác thực: {moved.verified_quantity}/{qty})"

        entry = _append_ledger_and_apply_balance(
            session,
            balance=src_bal,
            movement_type="TRANSFER_OUT",
            quantity_delta=-qty,
            reference_doc_type="TRANSFER",
            reference_doc_id=trf.public_id,
            reference_code=trf.transfer_code,
            counterparty_location_id=trf.destination_location_id,
            reason=disp_reason[:500],
            actor_user_id=current_user.id,
            occurred_at=now,
            idempotency_key=(
                f"trf_disp:{payload.idempotency_key}"[:64]
                if payload.idempotency_key
                else f"trf_disp:{trf.public_id}"[:64]
            ),
            valuation=moved,
            lots_out=chosen_lots.get(l.product_id),
        )
        session.flush()
        for share in lots_moved_by(session, [entry.id], movement_types=("LOT_TRANSFER_OUT",)).get(entry.id, []):
            # Better to stop here than when the goods stand at the other branch.
            require_same_dates(session, balance=dst_bal, share=share, place=dst_name)
            l.lots.append(
                StockTransferLineLot(
                    source_lot_id=share.lot_id,
                    dispatch_ledger_entry_id=entry.id,
                    lot_code=share.lot_code,
                    manufactured_date=share.manufactured_date,
                    expiry_date=share.expiry_date,
                    expiry_date_type=share.expiry_date_type,
                    dispatched_qty=share.quantity,
                )
            )

    trf.status = "IN_TRANSIT"
    trf.dispatch_idempotency_key = payload.idempotency_key
    trf.dispatched_by_user_id = current_user.id
    trf.dispatched_at = now
    trf.updated_at = now

    _sync_legacy_projections_for_products_in_tx(
        session,
        source_namespace=profile.source_namespace,
        product_ids=changed_pids,
        actor_user_id=current_user.id,
        now=now,
    )

    session.commit()
    invalidate_catalog_cache(profile.source_namespace)
    session.expire_all()
    reloaded = _load_transfer_full(
        session, source_namespace=profile.source_namespace, transfer_public_id=trf.public_id
    )
    prod_map = {
        p.id: p
        for p in session.scalars(select(Product).where(Product.id.in_(changed_pids))).all()
    }
    actor_ids = [reloaded.created_by_user_id, reloaded.dispatched_by_user_id]
    return _transfer_to_item(
        reloaded, loc_map=loc_map, prod_map=prod_map, actors=_resolve_user_names(session, actor_ids)
    )


def _chosen_lots_to_send(
    session: Session,
    *,
    trf: StockTransfer,
    payload: DispatchTransferRequest,
    balances: dict[tuple[int, int], StockBalance],
) -> dict[int, list[tuple[int, int]]]:
    """{product: [(lot, quantity)]} as picked by staff. Whether each lot can leave is checked with the lot locked."""
    if not payload.lot_allocations:
        return {}
    products = _resolve_products_by_refs(
        session, source_namespace=trf.source_namespace, refs=[c.product_id for c in payload.lot_allocations]
    )
    lot_ids = {
        row.public_id: int(row.id)
        for row in session.execute(
            select(InventoryLot.id, InventoryLot.public_id).where(
                InventoryLot.source_namespace == trf.source_namespace,
                InventoryLot.location_id == trf.source_location_id,
                InventoryLot.product_id.in_([l.product_id for l in trf.lines]),
                InventoryLot.public_id.in_([c.lot_id for c in payload.lot_allocations if c.lot_id]),
            )
        )
    }
    picked: dict[int, dict[int | None, int]] = {}
    for choice in payload.lot_allocations:
        parts = picked.setdefault(products[choice.product_id.strip()].id, {})
        lot_id = None if choice.lot_id is None else lot_ids.get(choice.lot_id.strip())
        if choice.lot_id is not None and lot_id is None:
            raise StockConflictError("Lô được chọn không có tại kho xuất.", error_code="LOT_NOT_AVAILABLE")
        parts[lot_id] = parts.get(lot_id, 0) + int(choice.quantity)

    requested = {l.product_id: int(l.requested_qty) for l in trf.lines}
    names = {p.id: p.product_name for p in products.values()}
    for product_id, parts in picked.items():
        if sum(parts.values()) != requested.get(product_id):
            raise AppServiceError(
                422,
                "LOT_ALLOCATION_TOTAL_MISMATCH",
                f"Tổng số lượng các lô của '{names[product_id]}' phải bằng đúng số lượng chuyển.",
            )
        balance = balances[(trf.source_location_id, product_id)]
        tracked = lot_stock_map(
            session,
            source_namespace=trf.source_namespace,
            location_ids=[trf.source_location_id],
            product_ids=[product_id],
        ).get((trf.source_location_id, product_id), LotStock())
        without_lot = max(0, int(balance.on_hand_quantity) - tracked.tracked)
        if parts.get(None, 0) > without_lot:
            raise StockConflictError(
                f"'{names[product_id]}' chỉ còn {without_lot} đơn vị chưa ghi lô tại kho xuất.",
                error_code="LOT_NOT_AVAILABLE",
            )
    return {pid: [(lot, qty) for lot, qty in parts.items() if lot is not None] for pid, parts in picked.items()}


def get_transfer_lot_options(
    session: Session, *, settings: Settings, current_user: AuthUserPublic, transfer_id: str
) -> TransferLotOptionsResponse:
    """Lots that can leave for this draft, with the split the system would use: first to expire, first to go."""
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    trf = _load_transfer_full(session, source_namespace=ns, transfer_public_id=transfer_id)
    src = _load_locations_map(session, source_namespace=ns)[trf.source_location_id]
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, src.public_id)
    product_ids = [l.product_id for l in trf.lines]
    products = {p.id: p for p in session.scalars(select(Product).where(Product.id.in_(product_ids)))}
    balances = {
        b.product_id: b
        for b in session.scalars(
            select(StockBalance).where(
                StockBalance.source_namespace == ns,
                StockBalance.location_id == src.id,
                StockBalance.product_id.in_(product_ids),
            )
        )
    }
    stock = lot_stock_map(session, source_namespace=ns, location_ids=[src.id], product_ids=product_ids)
    may_leave = lots_that_may_leave(session, source_namespace=ns, location_id=src.id, product_ids=product_ids)
    today = business_today_vn()
    lines = []
    for l in trf.lines:
        balance, lots = balances.get(l.product_id), stock.get((src.id, l.product_id), LotStock())
        on_hand = int(balance.on_hand_quantity) if balance else 0
        left, options = int(l.requested_qty), []
        for lot in may_leave.get(l.product_id, []):
            available = int(lot.remaining_quantity) - int(lot.quarantined_quantity)
            suggested = min(left, available)
            left -= suggested
            options.append(
                TransferLotOption(
                    **lot_label(lot, today), lot_id=lot.public_id, available_qty=available, suggested_qty=suggested
                )
            )
        without_lot = max(0, on_hand - lots.tracked)
        lines.append(
            TransferLotOptionsLine(
                product_id=products[l.product_id].public_id,
                product_code=products[l.product_id].product_code,
                product_name=products[l.product_id].product_name,
                requested_qty=int(l.requested_qty),
                sellable_qty=sellable_units(balance, stock),
                lots=options,
                unlotted_available_qty=without_lot,
                unlotted_suggested_qty=min(left, without_lot),
            )
        )
    return TransferLotOptionsResponse(transfer_id=trf.public_id, lines=lines)


def cancel_draft_transfer_in_tx(
    session: Session, *, transfer: StockTransfer, reason: str, actor_user_id: int | None, now: datetime
) -> None:
    """Drop a draft whose order ended. Nothing left the store, so no stock moves."""
    transfer.note = " · ".join(filter(None, [transfer.note, f"Hủy phiếu: {reason}"]))[:500]
    transfer.status, transfer.completed_at, transfer.updated_at = "CANCELLED", now, now
    record_central_audit_event(
        session,
        source_namespace=transfer.source_namespace,
        now=now,
        event_domain="OPERATIONS",
        event_action="STOCK_TRANSFER_CANCELLED",
        summary_vi=f"Hủy phiếu chuyển kho {transfer.transfer_code}: {reason}",
        severity="INFO",
        actor_user_id=actor_user_id,
        location_id=transfer.source_location_id,
        target_type="STOCK_TRANSFER",
        target_id=transfer.public_id,
        details={"status_before": "DRAFT", "units_called_back": 0},
    )


def cancel_transfer(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    transfer_id: str,
    payload: CancelTransferRequest,
) -> StockTransferItem:
    """Drop a draft, or call back whatever is still on the way. Goods and lots return through new ledger rows."""
    from app.modules.commerce.scheduled_pickup import lock_orders_for_transfer

    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = _resolve_scope(session, current_user=current_user, source_namespace=ns)
    lock_orders_for_transfer(session, source_namespace=ns, transfer_public_id=transfer_id)
    trf = _load_transfer_full(session, source_namespace=ns, transfer_public_id=transfer_id, for_update=True)
    loc_map = _load_locations_map(session, source_namespace=ns)
    src = loc_map[trf.source_location_id]
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, src.public_id)
    if trf.status == "CANCELLED":
        item = get_transfer_detail(session, settings=settings, current_user=current_user, transfer_id=transfer_id)
        return item.model_copy(update={"idempotent_replay": True})
    if trf.status == "RECEIVED":
        raise StockConflictError(
            "Phiếu đã nhận xong nên không thể hủy. Nếu cần chuyển hàng về, hãy lập phiếu chuyển kho mới.",
            error_code="STOCK_TRANSFER_STATE_CONFLICT",
        )

    now = _utc_now()
    trf.note = " · ".join(filter(None, [trf.note, f"Hủy phiếu: {payload.reason}"]))[:500]
    audit = dict(
        event_domain="OPERATIONS",
        event_action="STOCK_TRANSFER_CANCELLED",
        summary_vi=f"Hủy phiếu chuyển kho {trf.transfer_code} từ {src.location_name}: {payload.reason}",
        severity="WARNING",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=src.id,
        target_type="STOCK_TRANSFER",
        target_id=trf.public_id,
        details={"status_before": trf.status, "units_called_back": sum(line_in_transit(l) for l in trf.lines)},
    )
    if trf.status == "DRAFT":
        record_central_audit_event(session, source_namespace=ns, now=now, **audit)
        trf.status, trf.completed_at, trf.updated_at = "CANCELLED", now, now
        session.commit()
        return get_transfer_detail(session, settings=settings, current_user=current_user, transfer_id=transfer_id)

    products = {
        p.id: p.public_id
        for p in session.scalars(select(Product).where(Product.id.in_([l.product_id for l in trf.lines])))
    }
    everything = ReceiveTransferRequest(
        note=payload.reason,
        lines=[
            TransferReceiptLineInput(
                product_id=products[l.product_id],
                received_qty=0,
                discrepancy_qty=line_in_transit(l),
                discrepancy_resolution="RETURN_TO_SOURCE",
                discrepancy_reason=payload.reason,
            )
            for l in trf.lines
            if line_in_transit(l) > 0
        ],
    )
    return _settle_transfer(
        session, settings=settings, current_user=current_user, transfer_id=transfer_id, payload=everything, cancel_audit=audit
    )


def receive_transfer(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    transfer_id: str,
    payload: ReceiveTransferRequest,
) -> StockTransferItem:
    return _settle_transfer(
        session, settings=settings, current_user=current_user, transfer_id=transfer_id, payload=payload
    )


def _settle_transfer(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    transfer_id: str,
    payload: ReceiveTransferRequest,
    cancel_audit: dict[str, Any] | None = None,
) -> StockTransferItem:
    """Close some units on the way: received, lost, or back at the sender. `cancel_audit` marks the sender's own cancel."""
    from app.modules.commerce.scheduled_pickup import (
        SupplyDoc,
        goods_arrived_in_tx,
        goods_came_back_in_tx,
        lock_orders_for_transfer,
    )

    called_back = cancel_audit is not None
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)

    # A call-back brings nothing to the receiving store, and its order is locked already.
    orders = lock_orders_for_transfer(
        session, source_namespace=profile.source_namespace, transfer_public_id=transfer_id, arriving=not called_back
    )
    trf = _load_transfer_full(
        session,
        source_namespace=profile.source_namespace,
        transfer_public_id=transfer_id,
        for_update=True,
    )
    src = loc_map.get(trf.source_location_id)
    dst = loc_map.get(trf.destination_location_id)
    if scope.enforced and not scope.has_all_access and dst is not None and not called_back:
        assert_location_id_permitted(scope, dst.public_id)

    if payload.idempotency_key:
        existing_rec = session.scalar(
            select(StockTransferReceipt).where(
                StockTransferReceipt.transfer_id == trf.id,
                StockTransferReceipt.idempotency_key == payload.idempotency_key,
            )
        )
        if existing_rec is not None:
            prod_map = {
                p.id: p
                for p in session.scalars(
                    select(Product).where(Product.id.in_([l.product_id for l in trf.lines]))
                ).all()
            }
            actor_ids = [trf.created_by_user_id, trf.dispatched_by_user_id, *(r.received_by_user_id for r in trf.receipts)]
            return _transfer_to_item(
                trf, loc_map=loc_map, prod_map=prod_map, actors=_resolve_user_names(session, actor_ids), idempotent_replay=True
            )

    if trf.status not in ("IN_TRANSIT", "PARTIALLY_RECEIVED"):
        raise StockConflictError(
            "Phiếu chuyển kho hiện không ở trạng thái đang vận chuyển để xác nhận nhận hàng.",
            error_code="STOCK_TRANSFER_STATE_CONFLICT",
        )

    prods_by_ref = _resolve_products_by_refs(
        session, source_namespace=profile.source_namespace, refs=[l.product_id for l in payload.lines]
    )
    line_by_pid = {l.product_id: l for l in trf.lines}
    resolved_requests: list[tuple[StockTransferLine, Product, int, int, str | None, str | None]] = []
    arrivals: dict[int, list[ArrivedPart]] = {}
    lot_rows = {public_id: lot_id for lot_id, public_id in _public_lot_ids(trf).items()}

    for rline in payload.lines:
        prod = prods_by_ref[rline.product_id.strip()]
        tline = line_by_pid.get(prod.id)
        if tline is None:
            raise InvalidStockOperationError(
                f"Sản phẩm {prod.external_product_id} không thuộc phiếu chuyển kho này."
            )
        remaining = max(
            0,
            int(tline.dispatched_qty)
            - int(tline.received_qty)
            - int(tline.returned_to_source_qty)
            - int(tline.transit_loss_qty),
        )
        total_settled = int(rline.received_qty) + int(rline.discrepancy_qty)
        if total_settled > remaining:
            raise StockConflictError(
                f"Số lượng nhận và xử lý chênh lệch ({total_settled}) cho {prod.external_product_id} vượt quá số đang đi đường còn lại ({remaining}).",
                error_code="STOCK_TRANSFER_OVER_RECEIVE",
            )
        if rline.lots is not None and any(c.lot_id is not None and c.lot_id not in lot_rows for c in rline.lots):
            raise InvalidStockOperationError(f"Lô được chọn của '{prod.product_name}' không thuộc phiếu chuyển kho này.")
        arrivals[tline.id] = split_arrival(
            tline,
            product_name=prod.product_name,
            received=int(rline.received_qty),
            missing=int(rline.discrepancy_qty),
            chosen=(
                None
                if rline.lots is None
                else [(lot_rows[c.lot_id] if c.lot_id else None, c.received_qty, c.discrepancy_qty) for c in rline.lots]
            ),
        )
        resolved_requests.append(
            (
                tline,
                prod,
                int(rline.received_qty),
                int(rline.discrepancy_qty),
                rline.discrepancy_resolution,
                rline.discrepancy_reason,
            )
        )

    now = _utc_now()
    pairs: list[tuple[int, int]] = []
    for tline, _, _, _, _, _ in resolved_requests:
        pairs.append((trf.source_location_id, tline.product_id))
        pairs.append((trf.destination_location_id, tline.product_id))
    locked_bals = _ensure_and_lock_balances(
        session, source_namespace=profile.source_namespace, pairs=pairs, now=now
    )

    rec = StockTransferReceipt(
        public_id=_gen_id("trcv"),
        source_namespace=profile.source_namespace,
        receipt_code=_gen_code("PNK", now),
        transfer_id=trf.id,
        destination_location_id=trf.destination_location_id,
        idempotency_key=payload.idempotency_key,
        note=payload.note,
        received_by_user_id=current_user.id,
        received_at=now,
    )
    session.add(rec)
    session.flush()

    write_off_entries: list[
        tuple[StockTransferLine, Product, int, str, StockValuation | None]
    ] = []
    changed_pids: list[int] = []
    src_name = src.location_name if src else str(trf.source_location_id)
    dst_name = dst.location_name if dst else str(trf.destination_location_id)

    trf_out_entries = {
        int(entry.product_id): entry
        for entry in session.scalars(
            select(StockLedgerEntry).where(
                StockLedgerEntry.source_namespace == profile.source_namespace,
                StockLedgerEntry.reference_doc_type == "TRANSFER",
                StockLedgerEntry.reference_doc_id == trf.public_id,
                StockLedgerEntry.movement_type == "TRANSFER_OUT",
            )
        ).all()
    }

    recalled = set(
        session.scalars(
            select(InventoryLot.id).where(
                InventoryLot.id.in_([p.source_lot_id for l in trf.lines for p in l.lots]),
                InventoryLot.status == "QUARANTINED",
            )
        )
    )

    def _put_lots(balance: StockBalance, entry: StockLedgerEntry, line: StockTransferLine, *, back: bool) -> None:
        add_lots_in_tx(
            session,
            balance=balance,
            entry=entry,
            shares=arrived_shares(arrivals[line.id], missing=back, held_lots=recalled),
            movement_type="LOT_TRANSFER_RETURN" if back else "LOT_TRANSFER_IN",
            source_type="TRANSFER_RECEIPT",
            place=src_name if back else dst_name,
            actor_user_id=current_user.id,
            now=now,
        )

    for tline, prod, recv_qty, disc_qty, disc_res, disc_reason in resolved_requests:
        for item in arrivals[tline.id]:
            if item.part is not None:
                item.part.received_qty += item.received
                if disc_res == "RETURN_TO_SOURCE":
                    item.part.returned_to_source_qty += item.missing
                else:
                    item.part.transit_loss_qty += item.missing
        src_bal = locked_bals[(trf.source_location_id, tline.product_id)]
        dst_bal = locked_bals[(trf.destination_location_id, tline.product_id)]
        settled = recv_qty + disc_qty
        if int(src_bal.outbound_in_transit_quantity) < settled or int(dst_bal.inbound_in_transit_quantity) < settled:
            raise StockConflictError(
                "Số dư hàng đang vận chuyển không đủ để đối soát phiếu nhận.",
                error_code="STOCK_IN_TRANSIT_MISMATCH",
            )

        src_bal.outbound_in_transit_quantity = int(src_bal.outbound_in_transit_quantity) - settled
        dst_bal.inbound_in_transit_quantity = int(dst_bal.inbound_in_transit_quantity) - settled
        src_bal.updated_at = now
        dst_bal.updated_at = now
        changed_pids.append(tline.product_id)

        settled_before = int(tline.received_qty) + int(tline.returned_to_source_qty) + int(tline.transit_loss_qty)
        tline.received_qty = int(tline.received_qty) + recv_qty

        trf_out = trf_out_entries.get(int(tline.product_id))
        arrived = _value_coming_back(trf_out, already=settled_before, quantity=recv_qty)
        not_arrived = _value_coming_back(trf_out, already=settled_before + recv_qty, quantity=disc_qty)

        if disc_res == "RETURN_TO_SOURCE" and disc_qty > 0:
            tline.returned_to_source_qty = int(tline.returned_to_source_qty) + disc_qty
            if recv_qty > 0:
                came_in = _append_ledger_and_apply_balance(
                    session,
                    balance=dst_bal,
                    movement_type="TRANSFER_IN",
                    quantity_delta=recv_qty,
                    reference_doc_type="TRANSFER_RECEIPT",
                    reference_doc_id=rec.public_id,
                    reference_code=rec.receipt_code,
                    counterparty_location_id=trf.source_location_id,
                    reason=f"Nhận hàng chuyển kho {trf.transfer_code} từ {src_name}"[:500],
                    actor_user_id=current_user.id,
                    occurred_at=now,
                    idempotency_key=f"rec_in:{rec.public_id}:{tline.product_id}"[:64],
                    valuation=arrived,
                )
                _put_lots(dst_bal, came_in, tline, back=False)
            came_back = _append_ledger_and_apply_balance(
                session,
                balance=src_bal,
                movement_type="TRANSFER_RETURN_IN",
                quantity_delta=disc_qty,
                reference_doc_type="TRANSFER_RECEIPT",
                reference_doc_id=rec.public_id,
                reference_code=rec.receipt_code,
                counterparty_location_id=trf.destination_location_id,
                reason=f"Hoàn trả kho xuất từ phiếu {rec.receipt_code} ({disc_reason or 'Chênh lệch vận chuyển'})"[:500],
                actor_user_id=current_user.id,
                occurred_at=now,
                idempotency_key=f"rec_ret:{rec.public_id}:{tline.product_id}"[:64],
                valuation=not_arrived,
            )
            _put_lots(src_bal, came_back, tline, back=True)
            session.add(
                StockTransferReceiptLine(
                    receipt_id=rec.id,
                    transfer_line_id=tline.id,
                    product_id=tline.product_id,
                    received_qty=recv_qty,
                    discrepancy_qty=disc_qty,
                    discrepancy_resolution=disc_res,
                    discrepancy_reason=disc_reason,
                    linked_adjustment_doc_id=None,
                )
            )
        elif disc_res == "WRITE_OFF_TRANSIT_LOSS" and disc_qty > 0:
            tline.transit_loss_qty = int(tline.transit_loss_qty) + disc_qty
            # Clear gross arrived batch then write off documented transit shrinkage via linked StockAdjustmentDoc
            came_in = _append_ledger_and_apply_balance(
                session,
                balance=dst_bal,
                movement_type="TRANSFER_IN",
                quantity_delta=recv_qty + disc_qty,
                reference_doc_type="TRANSFER_RECEIPT",
                reference_doc_id=rec.public_id,
                reference_code=rec.receipt_code,
                counterparty_location_id=trf.source_location_id,
                reason=f"Nhận đối soát chuyển kho {trf.transfer_code} từ {src_name} trước xử lý hao hụt"[:500],
                actor_user_id=current_user.id,
                occurred_at=now,
                idempotency_key=f"rec_gross:{rec.public_id}:{tline.product_id}"[:64],
                valuation=_value_coming_back(trf_out, already=settled_before, quantity=recv_qty + disc_qty),
            )
            _put_lots(dst_bal, came_in, tline, back=False)
            write_off_entries.append(
                (
                    tline,
                    prod,
                    disc_qty,
                    disc_reason or f"Hao hụt khi chuyển đến {dst_name}",
                    not_arrived,
                )
            )
            session.add(
                StockTransferReceiptLine(
                    receipt_id=rec.id,
                    transfer_line_id=tline.id,
                    product_id=tline.product_id,
                    received_qty=recv_qty,
                    discrepancy_qty=disc_qty,
                    discrepancy_resolution=disc_res,
                    discrepancy_reason=disc_reason,
                    linked_adjustment_doc_id=None,
                )
            )
        else:
            if recv_qty > 0:
                came_in = _append_ledger_and_apply_balance(
                    session,
                    balance=dst_bal,
                    movement_type="TRANSFER_IN",
                    quantity_delta=recv_qty,
                    reference_doc_type="TRANSFER_RECEIPT",
                    reference_doc_id=rec.public_id,
                    reference_code=rec.receipt_code,
                    counterparty_location_id=trf.source_location_id,
                    reason=f"Nhận hàng chuyển kho {trf.transfer_code} từ {src_name}"[:500],
                    actor_user_id=current_user.id,
                    occurred_at=now,
                    idempotency_key=f"rec_in:{rec.public_id}:{tline.product_id}"[:64],
                    valuation=arrived,
                )
                _put_lots(dst_bal, came_in, tline, back=False)
            session.add(
                StockTransferReceiptLine(
                    receipt_id=rec.id,
                    transfer_line_id=tline.id,
                    product_id=tline.product_id,
                    received_qty=recv_qty,
                    discrepancy_qty=0,
                    discrepancy_resolution=None,
                    discrepancy_reason=None,
                    linked_adjustment_doc_id=None,
                )
            )

    session.flush()

    if write_off_entries:
        loss_doc = StockAdjustmentDoc(
            public_id=_gen_id("sdoc"),
            source_namespace=profile.source_namespace,
            doc_code=_gen_code("HH", now),
            doc_type="TRANSIT_DISCREPANCY_WRITE_OFF",
            status="POSTED",
            location_id=trf.destination_location_id,
            reason=f"Ghi nhận hao hụt đi đường theo phiếu nhận {rec.receipt_code}"[:500],
            idempotency_key=f"rec_loss_doc:{rec.public_id}"[:64],
            created_by_user_id=current_user.id,
            created_at=now,
        )
        session.add(loss_doc)
        session.flush()

        rec_lines_inserted = session.scalars(
            select(StockTransferReceiptLine).where(StockTransferReceiptLine.receipt_id == rec.id)
        ).all()
        rec_line_by_pid = {rl.product_id: rl for rl in rec_lines_inserted}

        for tline, _, disc_qty, loss_reason, loss_value in write_off_entries:
            dst_bal = locked_bals[(trf.destination_location_id, tline.product_id)]
            before_after_gross = int(dst_bal.on_hand_quantity)
            _append_ledger_and_apply_balance(
                session,
                balance=dst_bal,
                movement_type="DAMAGE_LOSS",
                quantity_delta=-disc_qty,
                reference_doc_type="ADJUSTMENT_DOC",
                reference_doc_id=loss_doc.public_id,
                reference_code=loss_doc.doc_code,
                counterparty_location_id=trf.source_location_id,
                reason=loss_reason,
                actor_user_id=current_user.id,
                occurred_at=now,
                idempotency_key=f"rec_loss:{rec.public_id}:{tline.product_id}"[:64],
                valuation=loss_value,
                lots_out=[],  # the lost units never reached a lot of this branch
            )
            session.add(
                StockAdjustmentDocLine(
                    doc_id=loss_doc.id,
                    product_id=tline.product_id,
                    quantity_before=before_after_gross,
                    quantity_delta=-disc_qty,
                    quantity_after=before_after_gross - disc_qty,
                    line_reason=loss_reason[:300],
                )
            )
            if tline.product_id in rec_line_by_pid:
                rec_line_by_pid[tline.product_id].linked_adjustment_doc_id = loss_doc.public_id

    all_done = all(
        (int(l.received_qty) + int(l.returned_to_source_qty) + int(l.transit_loss_qty)) == int(l.dispatched_qty)
        for l in trf.lines
    )
    nothing_kept = not any(int(l.received_qty) or int(l.transit_loss_qty) for l in trf.lines)
    if all_done and called_back and nothing_kept:
        trf.status = "CANCELLED"
    else:
        trf.status = "RECEIVED" if all_done else "PARTIALLY_RECEIVED"
    if all_done:
        trf.completed_at = now
    trf.updated_at = now

    brought = SupplyDoc("TRANSFER_RECEIPT", rec.receipt_code)
    if any(received for _, _, received, _, _, _ in resolved_requests):
        goods_arrived_in_tx(
            session,
            orders=orders,
            location_id=int(trf.destination_location_id),
            balances=locked_bals,
            supply=brought,
            now=now,
        )
    if any(missing and how == "RETURN_TO_SOURCE" for _, _, _, missing, how, _ in resolved_requests):
        for order in orders:
            if order.id == trf.commerce_order_id:
                goods_came_back_in_tx(session, order=order, transfer=trf, balances=locked_bals, supply=brought, now=now)

    _sync_legacy_projections_for_products_in_tx(
        session,
        source_namespace=profile.source_namespace,
        product_ids=changed_pids,
        actor_user_id=current_user.id,
        now=now,
    )
    if cancel_audit is not None:
        record_central_audit_event(session, source_namespace=profile.source_namespace, now=now, **cancel_audit)

    session.commit()
    invalidate_catalog_cache(profile.source_namespace)
    session.expire_all()
    reloaded = _load_transfer_full(
        session, source_namespace=profile.source_namespace, transfer_public_id=trf.public_id
    )
    prod_map = {
        p.id: p
        for p in session.scalars(select(Product).where(Product.id.in_(changed_pids))).all()
    }
    actor_ids = [
        reloaded.created_by_user_id,
        reloaded.dispatched_by_user_id,
        *(r.received_by_user_id for r in reloaded.receipts),
    ]
    return _transfer_to_item(
        reloaded, loc_map=loc_map, prod_map=prod_map, actors=_resolve_user_names(session, actor_ids)
    )


def _adj_doc_to_item(
    doc: StockAdjustmentDoc,
    *,
    loc_map: dict[int, OrgLocation],
    prod_map: dict[int, Product],
    actors: dict[int, str],
    doc_id_by_pk: dict[int, str],
    idempotent_replay: bool = False,
) -> StockAdjustmentDocItem:
    loc = loc_map.get(doc.location_id)
    return StockAdjustmentDocItem(
        doc_id=doc.public_id,
        doc_code=doc.doc_code,
        doc_type=doc.doc_type,  # type: ignore[arg-type]
        status=doc.status,  # type: ignore[arg-type]
        location_id=loc.public_id if loc else "",
        location_name=loc.location_name if loc else str(doc.location_id),
        reverses_doc_id=doc_id_by_pk.get(doc.reverses_doc_id) if doc.reverses_doc_id else None,
        reversed_by_doc_id=doc_id_by_pk.get(doc.reversed_by_doc_id) if doc.reversed_by_doc_id else None,
        reason=doc.reason,
        created_by_display_name=actors.get(doc.created_by_user_id, "Quản lý"),
        created_at=doc.created_at,
        reversed_at=doc.reversed_at,
        idempotent_replay=idempotent_replay,
        lines=[
            StockAdjustmentDocLineItem(
                product_id=prod_map[l.product_id].public_id if l.product_id in prod_map else "",
                product_code=prod_map[l.product_id].product_code if l.product_id in prod_map else None,
                external_product_id=prod_map[l.product_id].external_product_id if l.product_id in prod_map else str(l.product_id),
                product_name=prod_map[l.product_id].product_name if l.product_id in prod_map else str(l.product_id),
                quantity_before=int(l.quantity_before),
                quantity_delta=int(l.quantity_delta),
                quantity_after=int(l.quantity_after),
                line_reason=l.line_reason,
            )
            for l in doc.lines
        ],
    )


def list_adjustment_docs(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> StockAdjustmentDocsListResponse:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)

    conditions = [StockAdjustmentDoc.source_namespace == profile.source_namespace]
    if scope.enforced and not scope.has_all_access:
        conditions.append(StockAdjustmentDoc.location_id.in_(scope.allowed_location_ids))

    rows = (
        session.scalars(
            select(StockAdjustmentDoc)
            .options(selectinload(StockAdjustmentDoc.lines))
            .where(*conditions)
            .order_by(StockAdjustmentDoc.created_at.desc(), StockAdjustmentDoc.id.desc())
            .limit(50)
        )
        .unique()
        .all()
    )
    prod_ids = {l.product_id for r in rows for l in r.lines}
    prod_map = (
        {p.id: p for p in session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()}
        if prod_ids
        else {}
    )
    ref_pks = {pk for r in rows for pk in (r.reverses_doc_id, r.reversed_by_doc_id) if pk is not None}
    doc_id_by_pk = (
        {
            r.id: r.public_id
            for r in session.scalars(select(StockAdjustmentDoc).where(StockAdjustmentDoc.id.in_(ref_pks))).all()
        }
        if ref_pks
        else {}
    )
    actors = _resolve_user_names(session, [r.created_by_user_id for r in rows])
    return StockAdjustmentDocsListResponse(
        items=[
            _adj_doc_to_item(
                row, loc_map=loc_map, prod_map=prod_map, actors=actors, doc_id_by_pk=doc_id_by_pk
            )
            for row in rows
        ],
        total=len(rows),
    )


def create_adjustment_doc(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateAdjustmentDocRequest,
) -> StockAdjustmentDocItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc = _resolve_location_by_public_id(
        session, source_namespace=profile.source_namespace, location_id=payload.location_id
    )
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, loc.public_id)

    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)
    if payload.idempotency_key:
        existing_doc = session.scalar(
            select(StockAdjustmentDoc)
            .options(selectinload(StockAdjustmentDoc.lines))
            .where(
                StockAdjustmentDoc.source_namespace == profile.source_namespace,
                StockAdjustmentDoc.idempotency_key == payload.idempotency_key,
            )
        )
        if existing_doc is not None:
            ex_loc = loc_map.get(existing_doc.location_id)
            if scope.enforced and not scope.has_all_access and ex_loc is not None:
                assert_location_id_permitted(scope, ex_loc.public_id)
            prod_map = {
                p.id: p
                for p in session.scalars(
                    select(Product).where(Product.id.in_([l.product_id for l in existing_doc.lines]))
                ).all()
            }
            return _adj_doc_to_item(
                existing_doc,
                loc_map=loc_map,
                prod_map=prod_map,
                actors=_resolve_user_names(session, [existing_doc.created_by_user_id]),
                doc_id_by_pk={},
                idempotent_replay=True,
            )

    prods_by_ref = _resolve_products_by_refs(
        session, source_namespace=profile.source_namespace, refs=[l.product_id for l in payload.lines]
    )
    if len({p.id for p in prods_by_ref.values()}) != len(payload.lines):
        raise InvalidStockOperationError("Trong cùng chứng từ kho không được trùng sản phẩm.")

    now = _utc_now()
    pairs = [(loc.id, p.id) for p in prods_by_ref.values()]
    locked_bals = _ensure_and_lock_balances(
        session, source_namespace=profile.source_namespace, pairs=pairs, now=now
    )

    # Atomic check of ALL lines before adding document/entries
    for line_in in payload.lines:
        prod = prods_by_ref[line_in.product_id.strip()]
        bal = locked_bals[(loc.id, prod.id)]
        if int(bal.on_hand_quantity) + int(line_in.quantity_delta) < 0:
            raise InsufficientStockError(
                f"Sản phẩm {prod.external_product_id} tại {loc.location_name} không đủ tồn khả dụng ({bal.on_hand_quantity})."
            )

    prefix = "HH" if payload.doc_type == "DAMAGE_WRITE_OFF" else "DC"
    doc = StockAdjustmentDoc(
        public_id=_gen_id("sdoc"),
        source_namespace=profile.source_namespace,
        doc_code=_gen_code(prefix, now),
        doc_type=payload.doc_type,
        status="POSTED",
        location_id=loc.id,
        reason=payload.reason,
        idempotency_key=payload.idempotency_key,
        created_by_user_id=current_user.id,
        created_at=now,
    )
    session.add(doc)
    try:
        session.flush()
    except IntegrityError:
        if payload.idempotency_key:
            session.rollback()
            replay_doc = session.scalar(
                select(StockAdjustmentDoc)
                .options(selectinload(StockAdjustmentDoc.lines))
                .where(
                    StockAdjustmentDoc.source_namespace == profile.source_namespace,
                    StockAdjustmentDoc.idempotency_key == payload.idempotency_key,
                )
            )
            if replay_doc is not None:
                prod_map = {
                    p.id: p
                    for p in session.scalars(
                        select(Product).where(Product.id.in_([l.product_id for l in replay_doc.lines]))
                    ).all()
                }
                return _adj_doc_to_item(
                    replay_doc,
                    loc_map=loc_map,
                    prod_map=prod_map,
                    actors=_resolve_user_names(session, [replay_doc.created_by_user_id]),
                    doc_id_by_pk={},
                    idempotent_replay=True,
                )
        raise

    changed_pids: list[int] = []
    for line_in in payload.lines:
        prod = prods_by_ref[line_in.product_id.strip()]
        bal = locked_bals[(loc.id, prod.id)]
        before_qty = int(bal.on_hand_quantity)
        delta = int(line_in.quantity_delta)
        changed_pids.append(prod.id)
        if payload.doc_type == "DAMAGE_WRITE_OFF":
            mtype = "DAMAGE_LOSS"
        else:
            mtype = "DISCREPANCY_IN" if delta > 0 else "DISCREPANCY_OUT"

        idemp = (
            f"sdoc:{payload.idempotency_key}"[:64]
            if payload.idempotency_key
            else f"sdoc:{doc.public_id}"[:64]
        )
        issued = value_proportional_issue(bal, -delta) if delta < 0 else None
        adj_reason = line_in.line_reason or payload.reason
        if issued is not None and 0 < issued.verified_quantity < -delta:
            adj_reason = f"{adj_reason} (SL giá vốn xác thực: {issued.verified_quantity}/{-delta})"[:500]
        _append_ledger_and_apply_balance(
            session,
            balance=bal,
            movement_type=mtype,
            quantity_delta=delta,
            reference_doc_type="ADJUSTMENT_DOC",
            reference_doc_id=doc.public_id,
            reference_code=doc.doc_code,
            reason=adj_reason,
            actor_user_id=current_user.id,
            occurred_at=now,
            idempotency_key=idemp,
            valuation=issued,
        )
        session.add(
            StockAdjustmentDocLine(
                doc_id=doc.id,
                product_id=prod.id,
                quantity_before=before_qty,
                quantity_delta=delta,
                quantity_after=before_qty + delta,
                line_reason=line_in.line_reason,
            )
        )

    _sync_legacy_projections_for_products_in_tx(
        session,
        source_namespace=profile.source_namespace,
        product_ids=changed_pids,
        actor_user_id=current_user.id,
        now=now,
    )
    session.commit()
    invalidate_catalog_cache(profile.source_namespace)
    session.expire_all()

    reloaded = session.scalar(
        select(StockAdjustmentDoc)
        .options(selectinload(StockAdjustmentDoc.lines))
        .where(StockAdjustmentDoc.id == doc.id)
    )
    assert reloaded is not None
    prod_map = {p.id: p for p in prods_by_ref.values()}
    return _adj_doc_to_item(
        reloaded,
        loc_map=loc_map,
        prod_map=prod_map,
        actors=_resolve_user_names(session, [current_user.id]),
        doc_id_by_pk={},
    )


def reverse_adjustment_doc(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    doc_id: str,
    payload: ReverseAdjustmentDocRequest,
) -> StockAdjustmentDocItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)

    if payload.idempotency_key:
        existing_rev = session.scalar(
            select(StockAdjustmentDoc)
            .options(selectinload(StockAdjustmentDoc.lines))
            .where(
                StockAdjustmentDoc.source_namespace == profile.source_namespace,
                StockAdjustmentDoc.idempotency_key == payload.idempotency_key,
            )
        )
        if existing_rev is not None:
            ex_loc = loc_map.get(existing_rev.location_id)
            if scope.enforced and not scope.has_all_access and ex_loc is not None:
                assert_location_id_permitted(scope, ex_loc.public_id)
            prod_map = {
                p.id: p
                for p in session.scalars(
                    select(Product).where(Product.id.in_([l.product_id for l in existing_rev.lines]))
                ).all()
            }
            orig_map: dict[int, str] = {}
            if existing_rev.reverses_doc_id:
                orig = session.get(StockAdjustmentDoc, existing_rev.reverses_doc_id)
                if orig:
                    orig_map[orig.id] = orig.public_id
            return _adj_doc_to_item(
                existing_rev,
                loc_map=loc_map,
                prod_map=prod_map,
                actors=_resolve_user_names(session, [existing_rev.created_by_user_id]),
                doc_id_by_pk=orig_map,
                idempotent_replay=True,
            )

    orig_doc = session.scalar(
        select(StockAdjustmentDoc)
        .options(selectinload(StockAdjustmentDoc.lines))
        .where(
            StockAdjustmentDoc.source_namespace == profile.source_namespace,
            StockAdjustmentDoc.public_id == doc_id.strip(),
        )
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    if orig_doc is None:
        raise StockNotFoundError("Không tìm thấy chứng từ kho cần đảo bút toán.")
    orig_loc = loc_map.get(orig_doc.location_id)
    if scope.enforced and not scope.has_all_access and orig_loc is not None:
        assert_location_id_permitted(scope, orig_loc.public_id)

    if orig_doc.doc_type == "REVERSAL":
        raise StockConflictError(
            "Không thể đảo bút toán của một chứng từ đảo khác.",
            error_code="STOCK_DOC_ALREADY_REVERSED",
        )
    if orig_doc.status == "REVERSED":
        raise StockConflictError(
            "Chứng từ kho này đã được đảo bút toán trước đó.",
            error_code="STOCK_DOC_ALREADY_REVERSED",
        )

    now = _utc_now()
    pairs = [(orig_doc.location_id, l.product_id) for l in orig_doc.lines]
    locked_bals = _ensure_and_lock_balances(
        session, source_namespace=profile.source_namespace, pairs=pairs, now=now
    )

    for line in orig_doc.lines:
        bal = locked_bals[(orig_doc.location_id, line.product_id)]
        rev_delta = -int(line.quantity_delta)
        if int(bal.on_hand_quantity) + rev_delta < 0:
            raise InsufficientStockError(
                "Tồn kho khả dụng hiện tại không đủ để đảo bút toán làm giảm tồn kho."
            )

    rev_doc = StockAdjustmentDoc(
        public_id=_gen_id("sdoc"),
        source_namespace=profile.source_namespace,
        doc_code=_gen_code("DB", now),
        doc_type="REVERSAL",
        status="POSTED",
        location_id=orig_doc.location_id,
        reverses_doc_id=orig_doc.id,
        reason=f"Đảo bút toán cho {orig_doc.doc_code}: {payload.reason}"[:500],
        idempotency_key=payload.idempotency_key,
        created_by_user_id=current_user.id,
        created_at=now,
    )
    session.add(rev_doc)
    session.flush()

    orig_entries_by_pid = {
        int(entry.product_id): entry
        for entry in session.scalars(
            select(StockLedgerEntry).where(
                StockLedgerEntry.source_namespace == profile.source_namespace,
                StockLedgerEntry.reference_doc_type == "ADJUSTMENT_DOC",
                StockLedgerEntry.reference_doc_id == orig_doc.public_id,
            )
        ).all()
    }

    changed_pids: list[int] = []
    for line in orig_doc.lines:
        bal = locked_bals[(orig_doc.location_id, line.product_id)]
        before_qty = int(bal.on_hand_quantity)
        rev_delta = -int(line.quantity_delta)
        changed_pids.append(line.product_id)
        mtype = "REVERSAL_IN" if rev_delta > 0 else "REVERSAL_OUT"
        reversal = (
            _value_coming_back(orig_entries_by_pid.get(int(line.product_id)), already=0, quantity=rev_delta)
            if rev_delta > 0
            else value_reversal_out(bal, -rev_delta)
        )
        rev_entry = _append_ledger_and_apply_balance(
            session,
            balance=bal,
            movement_type=mtype,
            quantity_delta=rev_delta,
            reference_doc_type="ADJUSTMENT_DOC",
            reference_doc_id=rev_doc.public_id,
            reference_code=rev_doc.doc_code,
            reason=rev_doc.reason,
            actor_user_id=current_user.id,
            occurred_at=now,
            idempotency_key=(
                f"srev:{payload.idempotency_key}"[:64]
                if payload.idempotency_key
                else f"srev:{rev_doc.public_id}"[:64]
            ),
            valuation=reversal,
        )
        undone = orig_entries_by_pid.get(int(line.product_id))
        if rev_delta > 0 and undone is not None:
            add_lots_in_tx(
                session,
                balance=bal,
                entry=rev_entry,
                shares=lots_moved_by(session, [undone.id]).get(undone.id, []),
                movement_type="LOT_ADJUSTMENT",
                source_type="OPENING_ASSIGNMENT",
                place=orig_loc.location_name if orig_loc else "kho này",
                actor_user_id=current_user.id,
                now=now,
            )
        session.add(
            StockAdjustmentDocLine(
                doc_id=rev_doc.id,
                product_id=line.product_id,
                quantity_before=before_qty,
                quantity_delta=rev_delta,
                quantity_after=before_qty + rev_delta,
                line_reason=payload.reason[:300],
            )
        )

    orig_doc.status = "REVERSED"
    orig_doc.reversed_by_doc_id = rev_doc.id
    orig_doc.reversed_at = now

    _sync_legacy_projections_for_products_in_tx(
        session,
        source_namespace=profile.source_namespace,
        product_ids=changed_pids,
        actor_user_id=current_user.id,
        now=now,
    )
    session.commit()
    invalidate_catalog_cache(profile.source_namespace)
    session.expire_all()

    reloaded = session.scalar(
        select(StockAdjustmentDoc)
        .options(selectinload(StockAdjustmentDoc.lines))
        .where(StockAdjustmentDoc.id == rev_doc.id)
    )
    assert reloaded is not None
    prod_map = {
        p.id: p
        for p in session.scalars(select(Product).where(Product.id.in_(changed_pids))).all()
    }
    return _adj_doc_to_item(
        reloaded,
        loc_map=loc_map,
        prod_map=prod_map,
        actors=_resolve_user_names(session, [current_user.id]),
        doc_id_by_pk={orig_doc.id: orig_doc.public_id},
    )


def get_dashboard_inventory_overview_summary(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    category: str | None = None,
    start_date: date | None = None,
    end_date: date | None = None,
) -> DashboardInventoryOverviewSummary:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)

    cutover = session.scalar(
        select(StockCutoverRun)
        .where(
            StockCutoverRun.source_namespace == profile.source_namespace,
            StockCutoverRun.status == "APPLIED",
        )
        .limit(1)
    )

    conditions = [StockBalance.source_namespace == profile.source_namespace]
    if scope.enforced and not scope.has_all_access:
        conditions.append(StockBalance.location_id.in_(scope.allowed_location_ids))
    if location_id and location_id.strip():
        loc = _resolve_location_by_public_id(
            session, source_namespace=profile.source_namespace, location_id=location_id
        )
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, loc.public_id)
        conditions.append(StockBalance.location_id == loc.id)

    rows = (
        session.execute(
            select(StockBalance, Product)
            .join(Product, Product.id == StockBalance.product_id)
            .options(joinedload(Product.category))
            .where(*conditions)
        )
        .unique()
        .all()
    )
    cat_lower = category.strip().lower() if category and category.strip() else None
    scoped_rows = [
        (bal, prod)
        for bal, prod in rows
        if not cat_lower or (prod.category and prod.category.name.lower() == cat_lower)
    ]

    tot_on_hand = sum(int(b.on_hand_quantity) for b, _ in scoped_rows)
    tot_reserved = sum(int(b.reserved_quantity) for b, _ in scoped_rows)
    tot_in_tr = sum(int(b.inbound_in_transit_quantity) for b, _ in scoped_rows)
    tot_out_tr = sum(int(b.outbound_in_transit_quantity) for b, _ in scoped_rows)
    in_transit_display = tot_out_tr
    lots = lot_stock_map(
        session,
        source_namespace=profile.source_namespace,
        location_ids=list({b.location_id for b, _ in scoped_rows}),
    )
    statuses = [
        _classify_stock_status(sellable_units(b, lots), b.reorder_level) for b, _ in scoped_rows
    ]
    oos_cnt = statuses.count("OUT_OF_STOCK")
    low_cnt = statuses.count("LOW_STOCK")
    stockout_rate = round((oos_cnt / len(scoped_rows)) * 100, 2) if scoped_rows else None

    alert_candidates: list[DashboardInventoryAlertItem] = []
    for (bal, prod), st in zip(scoped_rows, statuses, strict=True):
        if st not in ("OUT_OF_STOCK", "LOW_STOCK"):
            continue
        loc = loc_map.get(bal.location_id)
        if loc is None:
            continue
        alert_candidates.append(
            DashboardInventoryAlertItem(
                location_id=loc.public_id,
                location_name=loc.location_name,
                product_id=prod.public_id,
                external_product_id=prod.external_product_id,
                product_name=prod.product_name,
                category=prod.category.name if prod.category else "Chưa phân loại",
                on_hand_quantity=int(bal.on_hand_quantity),
                sellable_quantity=sellable_units(bal, lots),
                reorder_level=bal.reorder_level,
                inbound_in_transit_quantity=int(bal.inbound_in_transit_quantity),
                stock_status=st,  # type: ignore[arg-type]
            )
        )
    alert_candidates.sort(
        key=lambda item: (0 if item.stock_status == "OUT_OF_STOCK" else 1, item.sellable_quantity, item.product_name)
    )

    trf_conds = [
        StockTransfer.source_namespace == profile.source_namespace,
        StockTransfer.status.in_(("IN_TRANSIT", "PARTIALLY_RECEIVED")),
    ]
    if location_id and location_id.strip():
        loc = _resolve_location_by_public_id(
            session, source_namespace=profile.source_namespace, location_id=location_id
        )
        trf_conds.append(
            or_(
                StockTransfer.source_location_id == loc.id,
                StockTransfer.destination_location_id == loc.id,
            )
        )
    elif scope.enforced and not scope.has_all_access:
        trf_conds.append(
            or_(
                StockTransfer.source_location_id.in_(scope.allowed_location_ids),
                StockTransfer.destination_location_id.in_(scope.allowed_location_ids),
            )
        )
    active_trfs = (
        session.scalars(
            select(StockTransfer)
            .options(
                selectinload(StockTransfer.lines),
                selectinload(StockTransfer.receipts).selectinload(StockTransferReceipt.lines),
            )
            .where(*trf_conds)
            .order_by(StockTransfer.dispatched_at.desc(), StockTransfer.id.desc())
            .limit(5)
        )
        .unique()
        .all()
    )
    trf_pids = {l.product_id for t in active_trfs for l in t.lines}
    trf_prod_map = (
        {p.id: p for p in session.scalars(select(Product).where(Product.id.in_(trf_pids))).all()}
        if trf_pids
        else {}
    )
    trf_actors = _resolve_user_names(
        session,
        [uid for t in active_trfs for uid in (t.created_by_user_id, t.dispatched_by_user_id)],
    )

    stk_conds = [
        StocktakeSession.source_namespace == profile.source_namespace,
        StocktakeSession.status == "DRAFT",
    ]
    if scope.enforced and not scope.has_all_access:
        stk_conds.append(StocktakeSession.location_id.in_(scope.allowed_location_ids))
    draft_stk = int(session.scalar(select(func.count(StocktakeSession.id)).where(*stk_conds)) or 0)

    from app.modules.purchasing.models import (
        PurchaseOrder,
        PurchaseOrderLine,
        Supplier,
        SupplierProductTerm,
    )

    pending_po_units = sum(int(b.pending_po_inbound_quantity or 0) for b, _ in scoped_rows)
    verified_cost_pairs = sum(
        1 for b, _ in scoped_rows if int(b.verified_costed_quantity or 0) > 0
    )

    po_conds = [
        PurchaseOrder.source_namespace == profile.source_namespace,
        PurchaseOrder.status.in_(("APPROVED", "PARTIALLY_RECEIVED")),
    ]
    if location_id and location_id.strip():
        loc = _resolve_location_by_public_id(
            session, source_namespace=profile.source_namespace, location_id=location_id
        )
        po_conds.append(PurchaseOrder.destination_location_id == loc.id)
    elif scope.enforced and not scope.has_all_access:
        po_conds.append(PurchaseOrder.destination_location_id.in_(scope.allowed_location_ids))

    open_po_rows = (
        session.execute(
            select(PurchaseOrder, Supplier)
            .join(Supplier, Supplier.id == PurchaseOrder.supplier_id)
            .where(*po_conds)
            .order_by(PurchaseOrder.expected_delivery_date.asc(), PurchaseOrder.id.asc())
        )
        .unique()
        .all()
    )
    open_po_ids = [int(po.id) for po, _ in open_po_rows]
    po_remaining_by_id: dict[int, int] = {}
    if open_po_ids:
        for po_id_fk, rem_sum in session.execute(
            select(
                PurchaseOrderLine.purchase_order_id,
                func.coalesce(func.sum(PurchaseOrderLine.remaining_base_qty), 0),
            )
            .where(PurchaseOrderLine.purchase_order_id.in_(open_po_ids))
            .group_by(PurchaseOrderLine.purchase_order_id)
        ).all():
            po_remaining_by_id[int(po_id_fk)] = int(rem_sum or 0)

    today_utc = vietnam_date(_utc_now())
    late_pos: list[DashboardOverduePurchaseOrderItem] = []
    for po, sup in open_po_rows:
        if po.expected_delivery_date < today_utc:
            days_over = (today_utc - po.expected_delivery_date).days
            dest_loc = loc_map.get(po.destination_location_id)
            late_pos.append(
                DashboardOverduePurchaseOrderItem(
                    purchase_order_id=po.public_id,
                    po_code=po.po_code,
                    supplier_name=sup.supplier_name,
                    destination_location_name=(
                        dest_loc.location_name if dest_loc is not None else str(po.destination_location_id)
                    ),
                    expected_delivery_date=po.expected_delivery_date,
                    days_overdue=max(1, days_over),
                    remaining_base_units=po_remaining_by_id.get(int(po.id), 0),
                )
            )

    replenish_ready_cnt = int(
        session.scalar(
            select(func.count(func.distinct(SupplierProductTerm.product_id))).where(
                SupplierProductTerm.source_namespace == profile.source_namespace,
                SupplierProductTerm.is_active.is_(True),
            )
        )
        or 0
    )

    from app.modules.finance.service import compute_dashboard_profit_overview

    profit_ov = compute_dashboard_profit_overview(
        session,
        settings=settings,
        current_user=current_user,
        start_date=start_date,
        end_date=end_date,
        location_id=location_id,
        category=category,
    )
    if profit_ov.cost_coverage_status == "FULL_VERIFIED":
        turnover_st = "VERIFIED_LEDGER_COGS_READY"
    elif profit_ov.cost_coverage_status == "PARTIAL_VERIFIED":
        turnover_st = "PARTIAL_VERIFIED_LEDGER_COGS"
    else:
        turnover_st = "AWAITING_VERIFIED_COST_AND_SALES_LEDGER"

    return DashboardInventoryOverviewSummary(
        ledger_active=cutover is not None,
        cutover_snapshot_date=cutover.snapshot_date if cutover else None,
        total_on_hand_units=tot_on_hand,
        total_sellable_units=sum(sellable_units(b, lots) for b, _ in scoped_rows),
        total_in_transit_units=in_transit_display,
        total_owned_units=tot_on_hand + in_transit_display,
        out_of_stock_count=oos_cnt,
        low_stock_count=low_cnt,
        stockout_rate_pct=stockout_rate,
        in_transit_transfers_count=len(active_trfs),
        draft_stocktakes_count=draft_stk,
        open_purchase_orders_count=len(open_po_rows),
        pending_po_inbound_units=pending_po_units,
        overdue_purchase_orders_count=len(late_pos),
        verified_cost_pairs_count=verified_cost_pairs,
        replenishment_ready_products_count=replenish_ready_cnt,
        inventory_turnover_status=turnover_st,  # type: ignore[arg-type]
        opening_cost_status="UNVERIFIED_OPENING_COST",
        profit_overview=profit_ov,
        low_stock_items=alert_candidates[:6],
        active_transfers=[
            _transfer_to_item(t, loc_map=loc_map, prod_map=trf_prod_map, actors=trf_actors)
            for t in active_trfs
        ],
        late_purchase_orders=late_pos[:5],
    )


def record_legacy_adjustment_via_ledger_in_tx(
    session: Session,
    *,
    source_namespace: str,
    product: Product,
    quantity_delta: int,
    reason: str,
    idempotency_key: str | None,
    actor_user_id: int,
    location_id_ref: str | None,
    scope: UserLocationScope,
    now: datetime,
) -> tuple[int, int, int, int] | None:
    """When StockCutoverRun is APPLIED, route legacy POST /inventory/adjustments cleanly through StockBalance & StockLedgerEntry."""
    if not has_applied_cutover(session, source_namespace=source_namespace):
        return None

    loc_map = _load_locations_map(session, source_namespace=source_namespace)
    target_loc: OrgLocation | None = None
    if location_id_ref and location_id_ref.strip():
        target_loc = _resolve_location_by_public_id(
            session, source_namespace=source_namespace, location_id=location_id_ref.strip()
        )
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, target_loc.public_id)
    elif scope.enforced and not scope.has_all_access:
        if len(scope.allowed_location_ids) == 1:
            target_loc = loc_map.get(scope.allowed_location_ids[0])
        else:
            candidates = (
                session.scalars(
                    select(StockBalance)
                    .where(
                        StockBalance.source_namespace == source_namespace,
                        StockBalance.product_id == product.id,
                        StockBalance.location_id.in_(scope.allowed_location_ids),
                    )
                    .order_by(StockBalance.on_hand_quantity.desc(), StockBalance.location_id.asc())
                ).all()
            )
            if candidates:
                target_loc = loc_map.get(candidates[0].location_id)
            elif scope.allowed_location_ids:
                target_loc = loc_map.get(scope.allowed_location_ids[0])
    else:
        existing_bals = (
            session.scalars(
                select(StockBalance)
                .where(
                    StockBalance.source_namespace == source_namespace,
                    StockBalance.product_id == product.id,
                )
                .order_by(StockBalance.on_hand_quantity.desc(), StockBalance.location_id.asc())
            ).all()
        )
        if quantity_delta < 0 and existing_bals:
            for b in existing_bals:
                if int(b.on_hand_quantity) + quantity_delta >= 0:
                    target_loc = loc_map.get(b.location_id)
                    break
            if target_loc is None:
                target_loc = loc_map.get(existing_bals[0].location_id)
        elif existing_bals:
            target_loc = loc_map.get(existing_bals[0].location_id)
        else:
            for loc in loc_map.values():
                if not loc.is_system_unknown:
                    target_loc = loc
                    break
            if target_loc is None and loc_map:
                target_loc = next(iter(loc_map.values()))

    if target_loc is None:
        return None

    locked_bals = _ensure_and_lock_balances(
        session, source_namespace=source_namespace, pairs=[(target_loc.id, product.id)], now=now
    )
    bal = locked_bals[(target_loc.id, product.id)]
    if int(bal.on_hand_quantity) + int(quantity_delta) < 0:
        raise InsufficientStockError()

    legacy_idemp = f"leg:{idempotency_key}"[:64] if idempotency_key else None
    _append_ledger_and_apply_balance(
        session,
        balance=bal,
        movement_type="LEGACY_ADJUSTMENT",
        quantity_delta=quantity_delta,
        reference_doc_type="LEGACY_ADJUSTMENT",
        reference_doc_id=f"leg_{secrets.token_hex(8)}",
        reference_code=f"DC-LEG-{now.strftime('%Y%m%d')}",
        reason=f"[{target_loc.location_name}] {reason}"[:500],
        actor_user_id=actor_user_id,
        occurred_at=now,
        idempotency_key=legacy_idemp,
        valuation=value_proportional_issue(bal, -int(quantity_delta)) if quantity_delta < 0 else None,
    )
    _sync_legacy_projections_for_products_in_tx(
        session,
        source_namespace=source_namespace,
        product_ids=[product.id],
        actor_user_id=actor_user_id,
        now=now,
    )
    inv_row = session.scalar(select(InventoryItem).where(InventoryItem.product_id == product.id))
    total_qty = int(inv_row.on_hand_quantity) if inv_row is not None else int(bal.on_hand_quantity)
    total_before = max(0, total_qty - int(quantity_delta))
    return int(bal.on_hand_quantity), total_qty, target_loc.id, total_before


def initialize_new_product_balance_in_tx(
    session: Session,
    *,
    source_namespace: str,
    product: Product,
    initial_stock: int,
    actor_user_id: int,
    now: datetime,
) -> None:
    """Ensure a newly created catalog product initializes a matching StockBalance when ledger is active."""
    if initial_stock <= 0 or not has_applied_cutover(session, source_namespace=source_namespace):
        return
    loc = session.scalar(
        select(OrgLocation)
        .where(OrgLocation.source_namespace == source_namespace)
        .order_by(
            OrgLocation.is_system_unknown.asc(),
            case((OrgLocation.location_type == "WAREHOUSE", 0), (OrgLocation.location_type == "STORE", 1), else_=2),
            OrgLocation.id.asc(),
        )
        .limit(1)
    )
    if loc is None:
        return
    locked_bals = _ensure_and_lock_balances(
        session, source_namespace=source_namespace, pairs=[(loc.id, product.id)], now=now
    )
    bal = locked_bals[(loc.id, product.id)]
    _append_ledger_and_apply_balance(
        session,
        balance=bal,
        movement_type="LEGACY_ADJUSTMENT",
        quantity_delta=initial_stock,
        reference_doc_type="LEGACY_ADJUSTMENT",
        reference_doc_id=product.public_id,
        reference_code=f"NEW-{product.external_product_id}"[:48],
        reason=f"[{loc.location_name}] Khai báo tồn đầu khi thêm sản phẩm mới"[:500],
        actor_user_id=actor_user_id,
        occurred_at=now,
        idempotency_key=f"new_prd:{product.public_id}:{loc.id}"[:64],
    )
    _sync_legacy_projections_for_products_in_tx(
        session,
        source_namespace=source_namespace,
        product_ids=[product.id],
        actor_user_id=actor_user_id,
        now=now,
    )


def _snapshot_location_resolver(session: Session, *, source_namespace: str) -> Callable[[str], OrgLocation | None]:
    """Find the place a stock file means by its old name, name or code; the unknown place when nothing matches."""
    loc_rows = session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == source_namespace)).all()
    unknown_loc = next((r for r in loc_rows if r.is_system_unknown), None)
    by_legacy = {
        r.legacy_inventory_location.strip().casefold(): r
        for r in loc_rows
        if r.legacy_inventory_location
    }
    by_name = {r.location_name.strip().casefold(): r for r in loc_rows}
    by_code = {r.location_code.strip().casefold(): r for r in loc_rows}

    def _resolve(raw_loc: str) -> OrgLocation | None:
        norm = raw_loc.strip().casefold()
        return by_legacy.get(norm) or by_name.get(norm) or by_code.get(norm) or unknown_loc

    return _resolve


def lock_stock_for_snapshot_import_in_tx(
    session: Session, *, source_namespace: str, rows: Sequence[tuple[int, str]], now: datetime
) -> None:
    """Take the locks a stock file needs before it touches the totals, in the same order as a sale."""
    if has_applied_cutover(session, source_namespace=source_namespace):
        place = _snapshot_location_resolver(session, source_namespace=source_namespace)
        found = [(place(raw_loc), pid) for pid, raw_loc in rows]
        _ensure_and_lock_balances(
            session,
            source_namespace=source_namespace,
            pairs=[(loc.id, pid) for loc, pid in found if loc is not None],
            now=now,
        )
    lock_stock_totals_in_tx(session, source_namespace=source_namespace, product_ids=[pid for pid, _ in rows])


# Written by the ledger opening and by stock files: the book was set, no goods moved.
_BOOK_ONLY_MOVES = ("OPENING_CUTOVER", "SNAPSHOT_RECONCILE", "COST_DECLARATION")
# Someone already set the book right by hand. Whether goods moved with it, and whether the count saw it, is unknown.
_HAND_CORRECTIONS = frozenset(
    ("STOCKTAKE_GAIN", "STOCKTAKE_LOSS", "DISCREPANCY_IN", "DISCREPANCY_OUT", "REVERSAL_IN", "REVERSAL_OUT", "LEGACY_ADJUSTMENT")
)


def goods_moved_since_count(
    session: Session,
    *,
    source_namespace: str,
    rows: Sequence[tuple[int, str, date, int]],
    counted_at: datetime | None,
) -> dict[tuple[int, str], int]:
    """{(product, place as the file names it): units that came in (+) or left (-) after the goods were counted}.

    `rows` holds (product, place, day of the count, units counted); the caller holds the locks on their stock. A file
    knows the day but not the hour, so stock that moved on or after that day needs `counted_at` before the file can be
    used: a sale made before the count is already in it, a sale made afterwards is not.
    """
    if not rows or not has_applied_cutover(session, source_namespace=source_namespace):
        return {}
    place = _snapshot_location_resolver(session, source_namespace=source_namespace)
    counts: dict[tuple[int, int], tuple[datetime, bool, str, int]] = {}
    for pid, raw_loc, day, counted in rows:
        loc = place(raw_loc)
        if loc is None:
            continue
        known = counted_at is not None and vietnam_date(counted_at) == day
        since = counted_at if known else datetime.combine(day, time.min, tzinfo=VIETNAM_TZ)
        assert since is not None
        counts[(loc.id, pid)] = (since, known, raw_loc, counted)
    if not counts:
        return {}

    net: dict[tuple[int, int], int] = defaultdict(int)
    unknown, corrected = set[tuple[int, int]](), set[tuple[int, int]]()
    for loc_id, pid, move, delta, moved_at in session.execute(
        select(
            StockLedgerEntry.location_id,
            StockLedgerEntry.product_id,
            StockLedgerEntry.movement_type,
            StockLedgerEntry.quantity_delta,
            StockLedgerEntry.occurred_at,
        ).where(
            StockLedgerEntry.source_namespace == source_namespace,
            StockLedgerEntry.location_id.in_({loc_id for loc_id, _ in counts}),
            StockLedgerEntry.occurred_at >= min(since for since, *_ in counts.values()),
            StockLedgerEntry.movement_type.not_in(_BOOK_ONLY_MOVES),
        )
    ):
        key = (int(loc_id), int(pid))
        if key not in counts or moved_at < counts[key][0]:
            continue
        if not counts[key][1]:
            unknown.add(key)
        elif move in _HAND_CORRECTIONS:
            corrected.add(key)
        else:
            net[key] += int(delta)

    def _refuse(keys: Iterable[tuple[int, int]], error_code: str, message: str) -> None:
        found = sorted(keys)
        names = dict(
            session.execute(select(Product.id, Product.product_name).where(Product.id.in_({pid for _, pid in found[:3]}))).all()
        )
        examples = "; ".join(f"{names[pid]} tại {counts[(loc_id, pid)][2]}" for loc_id, pid in found[:3])
        more = f" và {len(found) - 3} dòng khác" if len(found) > 3 else ""
        raise StockConflictError(f"{message} Gồm: {examples}{more}.", error_code=error_code)

    if unknown:
        _refuse(
            unknown,
            "INVENTORY_IMPORT_STOCK_MOVED",
            "Có hàng nhập, xuất hoặc bán từ ngày chốt đến nay. Hãy cho biết giờ đếm hàng để không mất các giao dịch đó; "
            "nếu tệp có nhiều ngày chốt thì tách mỗi ngày một tệp.",
        )
    if corrected:
        _refuse(
            corrected,
            "INVENTORY_IMPORT_CORRECTED_LATER",
            "Tồn kho đã được kiểm kê hoặc điều chỉnh sau giờ đếm. Hãy đếm lại các mặt hàng này rồi nhập tệp mới.",
        )
    too_low = [key for key, delta in net.items() if counts[key][3] + delta < 0]
    if too_low:
        _refuse(
            too_low,
            "INVENTORY_IMPORT_COUNT_TOO_LOW",
            "Số đếm ít hơn số đã xuất sau giờ đếm. Hãy kiểm tra lại số lượng hoặc giờ đếm.",
        )
    return {(pid, counts[(loc_id, pid)][2]): delta for (loc_id, pid), delta in net.items() if delta}


def reconcile_snapshot_import_via_ledger_in_tx(
    session: Session,
    *,
    source_namespace: str,
    batch_public_id: str,
    filename: str,
    imported_rows: Sequence[tuple[int, str, int, int | None, date]],
    actor_user_id: int,
    now: datetime,
    counted_at: datetime | None = None,
) -> bool:
    """When StockCutoverRun is APPLIED, reconcile committed snapshot CSV rows into StockBalance & StockLedgerEntry."""
    if not imported_rows or not has_applied_cutover(session, source_namespace=source_namespace):
        return False

    place = _snapshot_location_resolver(session, source_namespace=source_namespace)
    mapped_pairs: list[tuple[int, int, int, int | None, str, date]] = []
    for prod_id, raw_loc, target_qty, reorder_lvl, snap_date in imported_rows:
        loc = place(raw_loc)
        if loc is None:
            continue
        mapped_pairs.append((loc.id, prod_id, target_qty, reorder_lvl, raw_loc, snap_date))

    if not mapped_pairs:
        return False
    count_note = f", đếm lúc {counted_at.astimezone(VIETNAM_TZ):%H:%M %d/%m/%Y}" if counted_at else ""

    locked_bals = _ensure_and_lock_balances(
        session,
        source_namespace=source_namespace,
        pairs=[(loc_id, prod_id) for loc_id, prod_id, _, _, _, _ in mapped_pairs],
        now=now,
    )
    for loc_id, prod_id, target_qty, reorder_lvl, raw_loc, snap_date in mapped_pairs:
        bal = locked_bals[(loc_id, prod_id)]
        if reorder_lvl is not None:
            bal.reorder_level = reorder_lvl
        delta = int(target_qty) - int(bal.on_hand_quantity)
        if delta != 0:
            _append_ledger_and_apply_balance(
                session,
                balance=bal,
                movement_type="SNAPSHOT_RECONCILE",
                quantity_delta=delta,
                reference_doc_type="INVENTORY_IMPORT",
                reference_doc_id=batch_public_id,
                reference_code=batch_public_id[:48],
                reason=f"Đối soát từ tệp chốt tồn {filename} ({raw_loc}, mốc {snap_date.isoformat()}{count_note})"[:500],
                actor_user_id=actor_user_id,
                occurred_at=now,
                idempotency_key=f"imp:{batch_public_id}:{loc_id}:{prod_id}"[:64],
                valuation=value_proportional_issue(bal, -delta) if delta < 0 else None,
            )

    # Every listed product, moved or not: the import summed only the places it knows by name.
    _sync_legacy_projections_for_products_in_tx(
        session,
        source_namespace=source_namespace,
        product_ids=[prod_id for _, prod_id, _, _, _, _ in mapped_pairs],
        actor_user_id=actor_user_id,
        now=now,
    )
    return True

