"""Transactional inventory ledger service, opening cutover, stocktakes, transfers, and adjustments."""

from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import math
import re
import secrets
from typing import Iterable, Sequence

from sqlalchemy import and_, case, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.config import Settings
from app.core.errors import (
    InsufficientStockError,
    InvalidStockOperationError,
    LocationAccessDeniedError,
    StockConflictError,
    StockNotFoundError,
)
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.models import (
    StockAdjustmentDoc,
    StockAdjustmentDocLine,
    StockBalance,
    StockCutoverLine,
    StockCutoverRun,
    StockLedgerEntry,
    StockTransfer,
    StockTransferLine,
    StockTransferReceipt,
    StockTransferReceiptLine,
    StocktakeLine,
    StocktakeSession,
)
from app.modules.inventory.schemas import (
    AdjustmentDocLineInput,
    CreateAdjustmentDocRequest,
    CreateStocktakeRequest,
    CreateTransferRequest,
    CutoverResponse,
    DashboardInventoryAlertItem,
    DashboardInventoryOverviewSummary,
    DashboardOverduePurchaseOrderItem,
    DispatchTransferRequest,
    LedgerStockLevelFilter,
    PostStocktakeRequest,
    ReceiveTransferRequest,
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
    StockTransferListResponse,
    StockTransferReceiptItem,
    StockTransferReceiptLineItem,
    StockWorkspaceResponse,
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
    stmt = (
        pg_insert(StockBalance)
        .values(values)
        .on_conflict_do_nothing(constraint="uq_stock_balances_ns_loc_prod")
    )
    session.execute(stmt)
    session.flush()

    filters = [
        and_(StockBalance.location_id == loc_id, StockBalance.product_id == pid)
        for loc_id, pid in sorted_pairs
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


def _deduct_proportional_verified_cost_pool(
    balance: StockBalance,
    outflow_qty: int,
) -> tuple[int, Decimal, Decimal | None, str]:
    """Proportionally deduct verified costed qty & pool amount on inventory outflows without going negative."""
    before_on_hand = int(balance.on_hand_quantity)
    before_vqty = int(balance.verified_costed_quantity or 0)
    before_pool = Decimal(balance.verified_cost_pool_amount or Decimal("0.00"))
    if outflow_qty <= 0 or before_on_hand <= 0 or before_vqty <= 0:
        return 0, Decimal("0.00"), None, "NOT_APPLICABLE_NO_COST"

    after_on_hand = max(0, before_on_hand - outflow_qty)
    if before_vqty >= before_on_hand:
        deduct_vqty = min(outflow_qty, before_vqty)
    else:
        raw_prop = int(
            (Decimal(before_vqty) * Decimal(outflow_qty) / Decimal(before_on_hand)).quantize(
                Decimal("1"), rounding=ROUND_HALF_UP
            )
        )
        deduct_vqty = min(before_vqty, max(raw_prop, max(0, before_vqty - after_on_hand)))

    if deduct_vqty <= 0:
        return 0, Decimal("0.00"), None, "UNVERIFIED_OPENING_COST"

    unit_cost = (before_pool / Decimal(before_vqty)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    if deduct_vqty >= before_vqty:
        deduct_pool = before_pool
    else:
        deduct_pool = min(
            before_pool,
            (before_pool * Decimal(deduct_vqty) / Decimal(before_vqty)).quantize(
                Decimal("0.01"), rounding=ROUND_HALF_UP
            ),
        )

    balance.verified_costed_quantity = max(0, before_vqty - deduct_vqty)
    balance.verified_cost_pool_amount = max(
        Decimal("0.00"),
        (before_pool - deduct_pool).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP),
    )
    return deduct_vqty, deduct_pool, unit_cost, "VERIFIED_RECEIPT_COST"


def _add_verified_cost_pool(
    balance: StockBalance,
    add_vqty: int,
    unit_cost: Decimal,
) -> Decimal:
    """Credit verified costed qty & pool amount onto a StockBalance and update latest_verified_unit_cost."""
    if add_vqty <= 0:
        return Decimal("0.00")
    clean_unit_cost = unit_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    add_pool = (Decimal(add_vqty) * clean_unit_cost).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    balance.verified_costed_quantity = max(0, int(balance.verified_costed_quantity or 0) + add_vqty)
    balance.verified_cost_pool_amount = max(
        Decimal("0.00"),
        (Decimal(balance.verified_cost_pool_amount or Decimal("0.00")) + add_pool).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        ),
    )
    balance.latest_verified_unit_cost = clean_unit_cost.quantize(
        Decimal("0.0001"), rounding=ROUND_HALF_UP
    )
    return add_pool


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
) -> StockLedgerEntry:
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
    balance.last_movement_at = occurred_at
    balance.updated_at = occurred_at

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
        from app.modules.inventory.lot_service import reconcile_lots_on_outbound_in_tx

        reconcile_lots_on_outbound_in_tx(
            session,
            balance=balance,
            stock_ledger_entry=entry,
            outbound_qty=abs(int(quantity_delta)),
            movement_type=movement_type,
            actor_user_id=actor_user_id,
            occurred_at=occurred_at,
        )
    return entry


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

    loc_map = _load_locations_map(session, source_namespace=source_namespace)
    bal_rows = (
        session.execute(
            select(StockBalance)
            .where(
                StockBalance.source_namespace == source_namespace,
                StockBalance.product_id.in_(sorted_pids),
            )
            .order_by(StockBalance.product_id.asc(), StockBalance.location_id.asc())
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
                    snapshot_date=snap_dt or now.date(),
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
    balances = session.scalars(select(StockBalance).where(*bal_filters)).all()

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
    if int(bal.opening_quantity) == 0 and verified_qty >= on_hand:
        return "FULL_VERIFIED"
    return "PARTIAL_OPENING_UNVERIFIED"


def _balance_to_row(
    bal: StockBalance,
    *,
    loc: OrgLocation,
    prod: Product,
) -> StockBalanceRow:
    sellable = max(0, int(bal.on_hand_quantity) - int(bal.reserved_quantity))
    status = _classify_stock_status(int(bal.on_hand_quantity), bal.reorder_level)
    verified_qty = int(bal.verified_costed_quantity or 0)
    weighted_avg: Decimal | None = None
    if verified_qty > 0 and bal.verified_cost_pool_amount is not None:
        weighted_avg = (bal.verified_cost_pool_amount / Decimal(verified_qty)).quantize(
            Decimal("0.01"), rounding=ROUND_HALF_UP
        )
    latest_cost = (
        bal.latest_verified_unit_cost.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        if bal.latest_verified_unit_cost is not None
        else None
    )
    return StockBalanceRow(
        location_id=loc.public_id,
        location_code=loc.location_code,
        location_name=loc.location_name,
        location_type=loc.location_type,
        is_system_unknown=bool(loc.is_system_unknown),
        product_id=prod.public_id,
        external_product_id=prod.external_product_id,
        product_name=prod.product_name,
        category=prod.category.name if prod.category else "Chưa phân loại",
        unit=prod.unit,
        opening_quantity=int(bal.opening_quantity),
        posted_movements_net=int(bal.posted_movements_net),
        on_hand_quantity=int(bal.on_hand_quantity),
        reserved_quantity=int(bal.reserved_quantity),
        sellable_quantity=sellable,
        inbound_in_transit_quantity=int(bal.inbound_in_transit_quantity),
        outbound_in_transit_quantity=int(bal.outbound_in_transit_quantity),
        pending_po_inbound_quantity=int(bal.pending_po_inbound_quantity or 0),
        owned_quantity_at_location=int(bal.on_hand_quantity) + int(bal.outbound_in_transit_quantity),
        reorder_level=bal.reorder_level,
        stock_status=status,  # type: ignore[arg-type]
        opening_cost_status="UNVERIFIED_OPENING_COST",
        verified_costed_quantity=verified_qty,
        latest_verified_unit_cost=format_decimal_amount(latest_cost),
        verified_weighted_avg_unit_cost=format_decimal_amount(weighted_avg),
        cost_coverage_status=_compute_cost_coverage_status(bal),  # type: ignore[arg-type]
        reference_catalog_cost=format_decimal_amount(prod.cost_price),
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
    balances = session.scalars(select(StockBalance).where(*bal_filters)).all()

    tot_on_hand = sum(int(b.on_hand_quantity) for b in balances)
    tot_reserved = sum(int(b.reserved_quantity) for b in balances)
    tot_in_tr = sum(int(b.inbound_in_transit_quantity) for b in balances)
    tot_out_tr = sum(int(b.outbound_in_transit_quantity) for b in balances)
    tot_pending_po = sum(int(b.pending_po_inbound_quantity or 0) for b in balances)
    distinct_prods = len({b.product_id for b in balances})
    oos_pairs = sum(1 for b in balances if int(b.on_hand_quantity) <= 0)
    low_pairs = sum(
        1
        for b in balances
        if int(b.on_hand_quantity) > 0 and b.reorder_level is not None and int(b.on_hand_quantity) <= int(b.reorder_level)
    )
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
        total_sellable_units=max(0, tot_on_hand - tot_reserved),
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

    rows = (
        session.execute(
            select(StockBalance, Product)
            .join(Product, Product.id == StockBalance.product_id)
            .options(joinedload(Product.category))
            .where(*conditions)
            .order_by(StockBalance.on_hand_quantity.asc(), Product.product_name.asc(), StockBalance.location_id.asc())
        )
        .unique()
        .all()
    )

    q_lower = q.strip().lower() if q and q.strip() else None
    cat_lower = category.strip().lower() if category and category.strip() else None
    filtered: list[StockBalanceRow] = []
    for bal, prod in rows:
        loc = loc_map.get(bal.location_id)
        if loc is None:
            continue
        cat_name = prod.category.name if prod.category else "Chưa phân loại"
        if cat_lower and cat_name.lower() != cat_lower:
            continue
        if q_lower and not (
            q_lower in prod.external_product_id.lower()
            or q_lower in prod.product_name.lower()
            or q_lower in loc.location_name.lower()
            or q_lower in loc.location_code.lower()
        ):
            continue
        filtered.append(_balance_to_row(bal, loc=loc, prod=prod))

    total = len(filtered)
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    offset = (page - 1) * page_size
    return StockBalancesListResponse(
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
        items=filtered[offset : offset + page_size],
    )


def _ledger_to_item(
    entry: StockLedgerEntry,
    *,
    loc_map: dict[int, OrgLocation],
    prod: Product | None,
    actors: dict[int, str],
) -> StockLedgerMovementItem:
    loc = loc_map.get(entry.location_id)
    cp = loc_map.get(entry.counterparty_location_id) if entry.counterparty_location_id else None
    return StockLedgerMovementItem(
        ledger_entry_id=entry.public_id,
        location_id=loc.public_id if loc else "",
        location_name=loc.location_name if loc else str(entry.location_id),
        product_id=prod.public_id if prod else "",
        external_product_id=prod.external_product_id if prod else str(entry.product_id),
        product_name=prod.product_name if prod else str(entry.product_id),
        movement_type=entry.movement_type,  # type: ignore[arg-type]
        quantity_before=int(entry.quantity_before),
        quantity_delta=int(entry.quantity_delta),
        quantity_after=int(entry.quantity_after),
        unit_cost=format_decimal_amount(entry.unit_cost),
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

    return StockBalanceDetailResponse(
        balance=_balance_to_row(bal, loc=loc, prod=product),
        equation_verified=(int(bal.opening_quantity) + int(bal.posted_movements_net) == int(bal.on_hand_quantity)),
        movements=[
            _ledger_to_item(r, loc_map=loc_map, prod=product, actors=actors)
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
                actual_unit_cost_base=format_decimal_amount(
                    gline.actual_unit_cost_base.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                )
                or "0.00",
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
        prod = resolve_product_by_identifier(
            session, source_namespace=profile.source_namespace, product_ref=product_ref
        )
        conditions.append(StockLedgerEntry.product_id == prod.id)
    if movement_type and movement_type.strip():
        conditions.append(StockLedgerEntry.movement_type == movement_type.strip())
    if q and q.strip():
        pat = f"%{q.strip()}%"
        conditions.append(
            or_(
                StockLedgerEntry.reference_code.ilike(pat),
                StockLedgerEntry.reason.ilike(pat),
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
    return StockMovementsListResponse(
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
        items=[
            _ledger_to_item(entry, loc_map=loc_map, prod=prod, actors=actors)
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
    return _stocktake_to_item(sess, loc_map=loc_map, prod_map=prod_map, actors=actors)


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

    changed_prods: list[int] = []
    for line in sess.lines:
        bal = locked_bals[(sess.location_id, line.product_id)]
        current_book = int(bal.on_hand_quantity)
        if current_book != int(line.book_quantity) and not payload.refresh_book_if_changed:
            raise StockConflictError(
                "Số dư sổ sách đã thay đổi sau khi tạo phiếu kiểm đếm. Hãy bật xác nhận đối chiếu lại theo số thực đếm hiện hành.",
                error_code="STOCKTAKE_BOOK_CHANGED",
            )
        line.book_quantity = current_book
        line.variance_quantity = int(line.counted_quantity) - current_book
        line.posted_delta = line.variance_quantity
        if line.variance_quantity != 0:
            changed_prods.append(line.product_id)
            mtype = "STOCKTAKE_GAIN" if line.variance_quantity > 0 else "STOCKTAKE_LOSS"
            reason = (
                line.line_note
                or sess.notes
                or f"Ghi sổ kiểm kê thực tế {sess.stocktake_code}"
            )
            idemp = (
                f"stk:{payload.idempotency_key}"[:64]
                if payload.idempotency_key
                else f"stk:{sess.public_id}"[:64]
            )
            stk_unit_cost: Decimal | None = None
            stk_cost_status = "NOT_APPLICABLE_NO_COST"
            if line.variance_quantity < 0:
                _, _, stk_unit_cost, stk_cost_status = _deduct_proportional_verified_cost_pool(
                    bal, abs(int(line.variance_quantity))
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
                unit_cost=stk_unit_cost,
                cost_basis_status=stk_cost_status,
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

    session.commit()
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


def _transfer_to_item(
    trf: StockTransfer,
    *,
    loc_map: dict[int, OrgLocation],
    prod_map: dict[int, Product],
    actors: dict[int, str],
    idempotent_replay: bool = False,
) -> StockTransferItem:
    src = loc_map.get(trf.source_location_id)
    dst = loc_map.get(trf.destination_location_id)
    lines_out: list[StockTransferLineItem] = []
    tot_req = 0
    tot_disp = 0
    tot_recv = 0
    tot_tr = 0
    for l in trf.lines:
        prod = prod_map.get(l.product_id)
        rem = max(0, int(l.dispatched_qty) - int(l.received_qty) - int(l.returned_to_source_qty) - int(l.transit_loss_qty))
        tot_req += int(l.requested_qty)
        tot_disp += int(l.dispatched_qty)
        tot_recv += int(l.received_qty)
        tot_tr += rem
        lines_out.append(
            StockTransferLineItem(
                product_id=prod.public_id if prod else "",
                external_product_id=prod.external_product_id if prod else str(l.product_id),
                product_name=prod.product_name if prod else str(l.product_id),
                requested_qty=int(l.requested_qty),
                dispatched_qty=int(l.dispatched_qty),
                received_qty=int(l.received_qty),
                returned_to_source_qty=int(l.returned_to_source_qty),
                transit_loss_qty=int(l.transit_loss_qty),
                remaining_in_transit_qty=rem,
                line_note=l.line_note,
            )
        )

    receipts_out: list[StockTransferReceiptItem] = []
    for rec in trf.receipts:
        rlines = [
            StockTransferReceiptLineItem(
                product_id=prod_map[rl.product_id].public_id if rl.product_id in prod_map else "",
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
        lines=lines_out,
        receipts=receipts_out,
    )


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
) -> StockTransferListResponse:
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

    rows = (
        session.scalars(
            select(StockTransfer)
            .options(
                selectinload(StockTransfer.lines),
                selectinload(StockTransfer.receipts).selectinload(StockTransferReceipt.lines),
            )
            .where(*conditions)
            .order_by(StockTransfer.created_at.desc(), StockTransfer.id.desc())
            .limit(50)
        )
        .unique()
        .all()
    )
    prod_ids = {l.product_id for row in rows for l in row.lines}
    prod_map = (
        {p.id: p for p in session.scalars(select(Product).where(Product.id.in_(prod_ids))).all()}
        if prod_ids
        else {}
    )
    actor_ids = [
        uid
        for row in rows
        for uid in (row.created_by_user_id, row.dispatched_by_user_id, *(r.received_by_user_id for r in row.receipts))
    ]
    actors = _resolve_user_names(session, actor_ids)
    return StockTransferListResponse(
        items=[
            _transfer_to_item(row, loc_map=loc_map, prod_map=prod_map, actors=actors)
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


def create_transfer(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateTransferRequest,
) -> StockTransferItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    src = _resolve_location_by_public_id(
        session, source_namespace=profile.source_namespace, location_id=payload.source_location_id
    )
    dst = _resolve_location_by_public_id(
        session, source_namespace=profile.source_namespace, location_id=payload.destination_location_id
    )
    if src.id == dst.id:
        raise InvalidStockOperationError("Kho xuất và kho nhận phải khác nhau.")
    if src.is_system_unknown or dst.is_system_unknown:
        raise InvalidStockOperationError("Không thể tạo phiếu chuyển kho trực tiếp từ/đến nhóm chưa xác định đơn vị.")
    if scope.enforced and not scope.has_all_access:
        assert_location_id_permitted(scope, src.public_id)

    prods_by_ref = _resolve_products_by_refs(
        session, source_namespace=profile.source_namespace, refs=[l.product_id for l in payload.lines]
    )
    if len({p.id for p in prods_by_ref.values()}) != len(payload.lines):
        raise InvalidStockOperationError("Trong cùng phiếu chuyển kho không được chọn trùng sản phẩm.")

    now = _utc_now()
    trf = StockTransfer(
        public_id=_gen_id("trf"),
        source_namespace=profile.source_namespace,
        transfer_code=_gen_code("CK", now),
        source_location_id=src.id,
        destination_location_id=dst.id,
        status="DRAFT",
        note=payload.note,
        created_by_user_id=current_user.id,
        created_at=now,
        updated_at=now,
    )
    session.add(trf)
    session.flush()

    for line_in in payload.lines:
        prod = prods_by_ref[line_in.product_id.strip()]
        session.add(
            StockTransferLine(
                transfer_id=trf.id,
                product_id=prod.id,
                requested_qty=int(line_in.requested_qty),
                dispatched_qty=0,
                received_qty=0,
                returned_to_source_qty=0,
                transit_loss_qty=0,
                line_note=line_in.line_note,
            )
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

    dst_name = dst.location_name if dst else str(trf.destination_location_id)
    changed_pids: list[int] = []
    for l in trf.lines:
        src_bal = locked_bals[(trf.source_location_id, l.product_id)]
        dst_bal = locked_bals[(trf.destination_location_id, l.product_id)]
        qty = int(l.requested_qty)
        if int(src_bal.on_hand_quantity) - int(src_bal.reserved_quantity) < qty:
            raise InsufficientStockError(
                "Tồn kho khả dụng tại kho xuất không đủ để xuất điều chuyển toàn bộ phiếu."
            )
        l.dispatched_qty = qty
        src_bal.outbound_in_transit_quantity = int(src_bal.outbound_in_transit_quantity) + qty
        dst_bal.inbound_in_transit_quantity = int(dst_bal.inbound_in_transit_quantity) + qty
        dst_bal.updated_at = now
        changed_pids.append(l.product_id)

        moved_vqty, _moved_pool, disp_unit_cost, disp_cost_status = (
            _deduct_proportional_verified_cost_pool(src_bal, qty)
        )
        disp_reason = f"Xuất chuyển kho {trf.transfer_code} đến {dst_name}"
        if disp_cost_status == "VERIFIED_RECEIPT_COST" and 0 < moved_vqty < qty:
            disp_reason = f"{disp_reason} (SL giá vốn xác thực: {moved_vqty}/{qty})"

        _append_ledger_and_apply_balance(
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
            unit_cost=disp_unit_cost,
            cost_basis_status=disp_cost_status,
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


def receive_transfer(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    transfer_id: str,
    payload: ReceiveTransferRequest,
) -> StockTransferItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = _resolve_scope(session, current_user=current_user, source_namespace=profile.source_namespace)
    loc_map = _load_locations_map(session, source_namespace=profile.source_namespace)

    trf = _load_transfer_full(
        session,
        source_namespace=profile.source_namespace,
        transfer_public_id=transfer_id,
        for_update=True,
    )
    src = loc_map.get(trf.source_location_id)
    dst = loc_map.get(trf.destination_location_id)
    if scope.enforced and not scope.has_all_access and dst is not None:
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
        tuple[StockTransferLine, Product, int, str, Decimal | None, str]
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

    for tline, prod, recv_qty, disc_qty, disc_res, disc_reason in resolved_requests:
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

        tline.received_qty = int(tline.received_qty) + recv_qty

        trf_out = trf_out_entries.get(int(tline.product_id))
        has_ver_cost = (
            trf_out is not None
            and trf_out.cost_basis_status == "VERIFIED_RECEIPT_COST"
            and trf_out.unit_cost is not None
        )
        trf_unit_cost = Decimal(trf_out.unit_cost) if (has_ver_cost and trf_out is not None and trf_out.unit_cost is not None) else None
        trf_cost_status = "VERIFIED_RECEIPT_COST" if has_ver_cost else "NOT_APPLICABLE_NO_COST"
        v_ratio = _parse_verified_qty_ratio(trf_out.reason) if (has_ver_cost and trf_out is not None) else Decimal("0")

        if disc_res == "RETURN_TO_SOURCE" and disc_qty > 0:
            tline.returned_to_source_qty = int(tline.returned_to_source_qty) + disc_qty
            if recv_qty > 0:
                if has_ver_cost and trf_unit_cost is not None:
                    recv_vqty = (
                        recv_qty
                        if v_ratio >= Decimal("1")
                        else int((Decimal(recv_qty) * v_ratio).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                    )
                    _add_verified_cost_pool(dst_bal, recv_vqty, trf_unit_cost)
                _append_ledger_and_apply_balance(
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
                    unit_cost=trf_unit_cost,
                    cost_basis_status=trf_cost_status,
                )
            if has_ver_cost and trf_unit_cost is not None:
                ret_vqty = (
                    disc_qty
                    if v_ratio >= Decimal("1")
                    else int((Decimal(disc_qty) * v_ratio).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                )
                _add_verified_cost_pool(src_bal, ret_vqty, trf_unit_cost)
            _append_ledger_and_apply_balance(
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
                unit_cost=trf_unit_cost,
                cost_basis_status=trf_cost_status,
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
        elif disc_res == "WRITE_OFF_TRANSIT_LOSS" and disc_qty > 0:
            tline.transit_loss_qty = int(tline.transit_loss_qty) + disc_qty
            if has_ver_cost and trf_unit_cost is not None and recv_qty > 0:
                recv_vqty = (
                    recv_qty
                    if v_ratio >= Decimal("1")
                    else int((Decimal(recv_qty) * v_ratio).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                )
                _add_verified_cost_pool(dst_bal, recv_vqty, trf_unit_cost)
            # Clear gross arrived batch then write off documented transit shrinkage via linked StockAdjustmentDoc
            _append_ledger_and_apply_balance(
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
                unit_cost=trf_unit_cost,
                cost_basis_status=trf_cost_status,
            )
            write_off_entries.append(
                (
                    tline,
                    prod,
                    disc_qty,
                    disc_reason or f"Hao hụt khi chuyển đến {dst_name}",
                    trf_unit_cost,
                    trf_cost_status,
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
                if has_ver_cost and trf_unit_cost is not None:
                    recv_vqty = (
                        recv_qty
                        if v_ratio >= Decimal("1")
                        else int((Decimal(recv_qty) * v_ratio).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                    )
                    _add_verified_cost_pool(dst_bal, recv_vqty, trf_unit_cost)
                _append_ledger_and_apply_balance(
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
                    unit_cost=trf_unit_cost,
                    cost_basis_status=trf_cost_status,
                )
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

        for tline, _, disc_qty, loss_reason, loss_u_cost, loss_c_status in write_off_entries:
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
                unit_cost=loss_u_cost,
                cost_basis_status=loss_c_status,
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
    trf.status = "RECEIVED" if all_done else "PARTIALLY_RECEIVED"
    if all_done:
        trf.completed_at = now
    trf.updated_at = now

    _sync_legacy_projections_for_products_in_tx(
        session,
        source_namespace=profile.source_namespace,
        product_ids=changed_pids,
        actor_user_id=current_user.id,
        now=now,
    )

    session.commit()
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
        adj_unit_cost: Decimal | None = None
        adj_cost_status = "NOT_APPLICABLE_NO_COST"
        adj_reason = line_in.line_reason or payload.reason
        if delta < 0:
            ded_vqty, _ded_pool, adj_unit_cost, adj_cost_status = (
                _deduct_proportional_verified_cost_pool(bal, abs(delta))
            )
            if adj_cost_status == "VERIFIED_RECEIPT_COST" and 0 < ded_vqty < abs(delta):
                adj_reason = f"{adj_reason} (SL giá vốn xác thực: {ded_vqty}/{abs(delta)})"[:500]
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
            unit_cost=adj_unit_cost,
            cost_basis_status=adj_cost_status,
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
        rev_unit_cost: Decimal | None = None
        rev_cost_status = "NOT_APPLICABLE_NO_COST"
        orig_entry = orig_entries_by_pid.get(int(line.product_id))
        if (
            rev_delta > 0
            and orig_entry is not None
            and orig_entry.cost_basis_status == "VERIFIED_RECEIPT_COST"
            and orig_entry.unit_cost is not None
        ):
            rev_unit_cost = Decimal(orig_entry.unit_cost)
            rev_cost_status = "VERIFIED_RECEIPT_COST"
            v_ratio = _parse_verified_qty_ratio(orig_entry.reason)
            restored_vqty = (
                rev_delta
                if v_ratio >= Decimal("1")
                else int((Decimal(rev_delta) * v_ratio).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
            )
            _add_verified_cost_pool(bal, restored_vqty, rev_unit_cost)
        elif rev_delta < 0:
            after_qty = max(0, before_qty + rev_delta)
            before_vqty = int(bal.verified_costed_quantity or 0)
            if after_qty < before_vqty and before_vqty > 0:
                before_pool = Decimal(bal.verified_cost_pool_amount or Decimal("0.00"))
                rev_unit_cost = (before_pool / Decimal(before_vqty)).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
                rev_cost_status = "VERIFIED_RECEIPT_COST"
                bal.verified_costed_quantity = after_qty
                bal.verified_cost_pool_amount = (
                    Decimal("0.00")
                    if after_qty == 0
                    else (before_pool * Decimal(after_qty) / Decimal(before_vqty)).quantize(
                        Decimal("0.01"), rounding=ROUND_HALF_UP
                    )
                )
        _append_ledger_and_apply_balance(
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
            unit_cost=rev_unit_cost,
            cost_basis_status=rev_cost_status,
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
    oos_cnt = sum(1 for b, _ in scoped_rows if int(b.on_hand_quantity) <= 0)
    low_cnt = sum(
        1
        for b, _ in scoped_rows
        if int(b.on_hand_quantity) > 0 and b.reorder_level is not None and int(b.on_hand_quantity) <= int(b.reorder_level)
    )
    stockout_rate = round((oos_cnt / len(scoped_rows)) * 100, 2) if scoped_rows else None

    alert_candidates: list[DashboardInventoryAlertItem] = []
    for bal, prod in scoped_rows:
        st = _classify_stock_status(int(bal.on_hand_quantity), bal.reorder_level)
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
                reorder_level=bal.reorder_level,
                inbound_in_transit_quantity=int(bal.inbound_in_transit_quantity),
                stock_status=st,  # type: ignore[arg-type]
            )
        )
    alert_candidates.sort(
        key=lambda item: (0 if item.stock_status == "OUT_OF_STOCK" else 1, item.on_hand_quantity, item.product_name)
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

    today_utc = _utc_now().date()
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
    elif profit_ov.verified_net_cogs_vnd is not None:
        turnover_st = "PARTIAL_VERIFIED_LEDGER_COGS"
    else:
        turnover_st = "AWAITING_VERIFIED_COST_AND_SALES_LEDGER"

    return DashboardInventoryOverviewSummary(
        ledger_active=cutover is not None,
        cutover_snapshot_date=cutover.snapshot_date if cutover else None,
        total_on_hand_units=tot_on_hand,
        total_sellable_units=max(0, tot_on_hand - tot_reserved),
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
    leg_u_cost: Decimal | None = None
    leg_c_status = "NOT_APPLICABLE_NO_COST"
    if quantity_delta < 0:
        _, _, leg_u_cost, leg_c_status = _deduct_proportional_verified_cost_pool(
            bal, abs(int(quantity_delta))
        )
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
        unit_cost=leg_u_cost,
        cost_basis_status=leg_c_status,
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


def reconcile_snapshot_import_via_ledger_in_tx(
    session: Session,
    *,
    source_namespace: str,
    batch_public_id: str,
    filename: str,
    imported_rows: Sequence[tuple[int, str, int, int | None, date]],
    actor_user_id: int,
    now: datetime,
) -> bool:
    """When StockCutoverRun is APPLIED, reconcile committed snapshot CSV rows into StockBalance & StockLedgerEntry."""
    if not imported_rows or not has_applied_cutover(session, source_namespace=source_namespace):
        return False

    loc_rows = list(
        session.scalars(
            select(OrgLocation).where(OrgLocation.source_namespace == source_namespace)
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

    mapped_pairs: list[tuple[int, int, int, int | None, str, date]] = []
    for prod_id, raw_loc, target_qty, reorder_lvl, snap_date in imported_rows:
        norm = raw_loc.strip().casefold()
        loc = by_legacy.get(norm) or by_name.get(norm) or by_code.get(norm) or unknown_loc
        if loc is None:
            continue
        mapped_pairs.append((loc.id, prod_id, target_qty, reorder_lvl, raw_loc, snap_date))

    if not mapped_pairs:
        return False

    locked_bals = _ensure_and_lock_balances(
        session,
        source_namespace=source_namespace,
        pairs=[(loc_id, prod_id) for loc_id, prod_id, _, _, _, _ in mapped_pairs],
        now=now,
    )
    changed_pids: list[int] = []
    for loc_id, prod_id, target_qty, reorder_lvl, raw_loc, snap_date in mapped_pairs:
        bal = locked_bals[(loc_id, prod_id)]
        if reorder_lvl is not None:
            bal.reorder_level = reorder_lvl
        delta = int(target_qty) - int(bal.on_hand_quantity)
        if delta != 0:
            changed_pids.append(prod_id)
            snap_u_cost: Decimal | None = None
            snap_c_status = "NOT_APPLICABLE_NO_COST"
            if delta < 0:
                _, _, snap_u_cost, snap_c_status = _deduct_proportional_verified_cost_pool(
                    bal, abs(delta)
                )
            _append_ledger_and_apply_balance(
                session,
                balance=bal,
                movement_type="SNAPSHOT_RECONCILE",
                quantity_delta=delta,
                reference_doc_type="INVENTORY_IMPORT",
                reference_doc_id=batch_public_id,
                reference_code=batch_public_id[:48],
                reason=f"Đối soát từ tệp chốt tồn {filename} ({raw_loc}, mốc {snap_date.isoformat()})"[:500],
                actor_user_id=actor_user_id,
                occurred_at=now,
                idempotency_key=f"imp:{batch_public_id}:{loc_id}:{prod_id}"[:64],
                unit_cost=snap_u_cost,
                cost_basis_status=snap_c_status,
            )

    if changed_pids:
        _sync_legacy_projections_for_products_in_tx(
            session,
            source_namespace=source_namespace,
            product_ids=changed_pids,
            actor_user_id=actor_user_id,
            now=now,
        )
    return True

