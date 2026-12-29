"""Parameterized PostgreSQL repository for inventory-aware decision support."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
import secrets

from sqlalchemy import func, inspect as sa_inspect, select
from sqlalchemy.orm import Session, joinedload

from app.modules.auth.models import AuthUser
from app.modules.inventory.lot_flow import LotStock, lot_stock_map
from app.modules.inventory.models import StockBalance, StockCutoverRun
from app.modules.organization.access import UserLocationScope
from app.modules.organization.models import OrgLocation
from app.modules.products.models import (
    InventoryAdjustment,
    InventoryItem,
    InventoryLocationStock,
    InventorySnapshotRecord,
    Product,
    ProductCategory,
)
from app.modules.products.schemas import format_decimal_amount
from app.modules.recommendations.models import (
    DecisionAlertReview,
    DecisionProposal,
)
from app.modules.recommendations.schemas import (
    DecisionExpiryContext,
    DecisionLocationOption,
    DecisionReviewSummary,
    ExpiringLotDecisionItem,
    LinkedDecisionProposalBrief,
)


@dataclass(frozen=True)
class InventoryProductRecord:
    """Read-only projection of a catalog product and its current on-hand stock."""

    public_id: str
    external_product_id: str
    product_name: str
    category: str
    unit: str | None
    selling_price: str | None
    cost_price: str | None
    currency: str
    reorder_point: int | None
    status: str
    data_classification: str
    on_hand_quantity: int | None
    last_adjusted_at: datetime | None
    sellable_quantity: int | None = None
    in_transit_inbound_quantity: int = 0
    pending_po_inbound_quantity: int = 0
    preferred_supplier_name: str | None = None
    preferred_lead_time_days: int | None = None
    preferred_moq_base_units: int | None = None
    preferred_safety_stock_units: int | None = None
    branch_stocks: tuple[tuple[str, str, int], ...] = ()
    surplus_transfer_branch_name: str | None = None


@dataclass(frozen=True)
class InventoryDecisionContext:
    """Snapshot-verified inventory and review state loaded from PostgreSQL."""

    source_namespace: str
    products: list[InventoryProductRecord] = field(default_factory=list)
    has_inventory_snapshot: bool = False
    snapshot_date: date | None = None
    locations_count: int = 0
    ledger_active: bool = False
    total_in_transit_units: int = 0
    total_pending_po_inbound_units: int = 0
    classifications_found: set[str] = field(default_factory=set)
    currencies_found: set[str] = field(default_factory=set)
    reviews_by_target: dict[str, DecisionReviewSummary] = field(default_factory=dict)
    available_locations: list[DecisionLocationOption] = field(default_factory=list)
    selected_location_id: str | None = None
    selected_location_name: str = "Toàn hệ thống"
    active_proposals_by_target: dict[str, LinkedDecisionProposalBrief] = field(
        default_factory=dict
    )
    expiry_context: DecisionExpiryContext = field(default_factory=DecisionExpiryContext)
    pending_approval_count: int = 0
    in_progress_count: int = 0
    completed_in_period_count: int = 0
    open_inbox_alerts_count: int = 0
    active_anomalies_count: int = 0
    open_tasks_count: int = 0


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _review_to_summary(
    review: DecisionAlertReview,
    actor: AuthUser | None,
) -> DecisionReviewSummary:
    return DecisionReviewSummary(
        review_id=review.public_id,
        target_key=review.target_key,
        review_status=review.review_status,  # type: ignore[arg-type]
        alert_type=review.alert_type,
        note=review.note,
        reviewed_by_username=actor.username if actor is not None else "unknown",
        reviewed_by_display_name=(
            actor.display_name if actor is not None else "Quản lý"
        ),
        reviewed_at=review.reviewed_at,
    )


_TABLE_EXISTS_TRUE_CACHE: set[tuple[int, str]] = set()


def _has_table(session: Session, table_name: str) -> bool:
    bind = session.get_bind()
    if bind is None:
        return False
    cache_key = (id(bind), table_name)
    if cache_key in _TABLE_EXISTS_TRUE_CACHE:
        return True
    try:
        exists = bool(sa_inspect(bind).has_table(table_name))
        if exists:
            if len(_TABLE_EXISTS_TRUE_CACHE) > 256:
                _TABLE_EXISTS_TRUE_CACHE.clear()
            _TABLE_EXISTS_TRUE_CACHE.add(cache_key)
        return exists
    except Exception:
        return False


def _proposal_priority_rank(status: str) -> int:
    if status == "PENDING_APPROVAL":
        return 0
    if status == "APPROVED":
        return 1
    if status == "DRAFT":
        return 2
    return 3


def load_inventory_decision_context(
    session: Session,
    *,
    source_namespace: str,
    allowed_inventory_location_names: tuple[str, ...] | None = None,
    location_scope: UserLocationScope | None = None,
    selected_location_id: str | None = None,
    can_view_alerts: bool = False,
    can_view_anomalies: bool = False,
    period_start_date: date | None = None,
) -> InventoryDecisionContext:
    """Load catalog products, on-hand stock, branch breakdown, linked proposals, expiry, and reviews (read-only)."""
    # Pure column-tuple read avoids hydrating 4,800+ ORM Product/Category/Inventory objects per request.
    product_rows = session.execute(
        select(
            Product.id,
            Product.public_id,
            Product.external_product_id,
            Product.product_name,
            ProductCategory.name,
            Product.unit,
            Product.selling_price,
            Product.cost_price,
            Product.currency,
            Product.reorder_point,
            Product.status,
            Product.data_classification,
            InventoryItem.id,
            InventoryItem.on_hand_quantity,
            InventoryItem.last_adjusted_at,
        )
        .outerjoin(ProductCategory, ProductCategory.id == Product.category_id)
        .outerjoin(InventoryItem, InventoryItem.product_id == Product.id)
        .where(Product.source_namespace == source_namespace)
        .order_by(Product.external_product_id.asc())
    ).all()

    is_scoped_restricted = bool(
        location_scope is not None
        and location_scope.enforced
        and not location_scope.has_all_access
    )
    allowed_loc_pub_set: set[str] | None = (
        set(location_scope.allowed_location_public_ids)
        if is_scoped_restricted and location_scope is not None
        else None
    )
    allowed_loc_db_set: set[int] | None = (
        set(location_scope.allowed_location_ids)
        if is_scoped_restricted and location_scope is not None
        else None
    )

    # Load active permitted locations for UI selector and branch names
    available_locations: list[DecisionLocationOption] = []
    loc_by_pub: dict[str, OrgLocation] = {}
    selected_location_name = "Toàn hệ thống"
    if _has_table(session, "org_locations"):
        loc_rows = session.scalars(
            select(OrgLocation)
            .where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.status == "ACTIVE",
            )
            .order_by(OrgLocation.location_name.asc())
        ).all()
        for loc in loc_rows:
            loc_by_pub[loc.public_id] = loc
            if allowed_loc_pub_set is not None and loc.public_id not in allowed_loc_pub_set:
                continue
            if loc.location_name == "Chưa xác định đơn vị" and len(loc_rows) > 1:
                continue
            available_locations.append(
                DecisionLocationOption(
                    location_id=loc.public_id,
                    location_name=loc.location_name,
                    location_type=loc.location_type,
                )
            )
        if selected_location_id and selected_location_id in loc_by_pub:
            selected_location_name = loc_by_pub[selected_location_id].location_name
        elif is_scoped_restricted and len(available_locations) == 1:
            selected_location_name = available_locations[0].location_name
        elif is_scoped_restricted and available_locations:
            selected_location_name = f"Phạm vi phụ trách ({len(available_locations)} chi nhánh)"

    cutover_applied = (
        session.scalar(
            select(StockCutoverRun).where(
                StockCutoverRun.source_namespace == source_namespace,
                StockCutoverRun.status == "APPLIED",
            )
        )
        if _has_table(session, "stock_cutover_runs")
        else None
    )
    ledger_active = cutover_applied is not None
    ledger_on_hand_by_pid: dict[int, int] = {}
    ledger_sellable_by_pid: dict[int, int] = {}
    ledger_inbound_by_pid: dict[int, int] = {}
    ledger_pending_po_by_pid: dict[int, int] = {}
    ledger_loc_ids: set[int] = set()
    branch_stocks_by_pid: dict[int, list[tuple[str, str, int]]] = {}
    sellable_by_branch: dict[int, list[tuple[str, str, int]]] = {}  # every permitted branch: goods it could send
    total_in_transit_units = 0
    total_pending_po_units = 0

    if ledger_active:
        bal_stmt = (
            select(
                StockBalance.product_id,
                StockBalance.on_hand_quantity,
                StockBalance.reserved_quantity,
                StockBalance.inbound_in_transit_quantity,
                StockBalance.pending_po_inbound_quantity,
                OrgLocation.id,
                OrgLocation.public_id,
                OrgLocation.location_name,
                OrgLocation.legacy_inventory_location,
            )
            .join(OrgLocation, OrgLocation.id == StockBalance.location_id)
            .where(
                StockBalance.source_namespace == source_namespace,
                OrgLocation.status == "ACTIVE",
            )
        )
        bal_rows = session.execute(bal_stmt).all()
        lots = lot_stock_map(session, source_namespace=source_namespace)
        allowed_cf = (
            {name.casefold() for name in allowed_inventory_location_names}
            if allowed_inventory_location_names is not None
            else None
        )
        for (
            bal_pid,
            bal_on_hand,
            bal_reserved,
            bal_inbound,
            bal_pending_po,
            loc_db_id,
            loc_pub_id,
            loc_name,
            loc_legacy_name,
        ) in bal_rows:
            if allowed_loc_db_set is not None and loc_db_id not in allowed_loc_db_set:
                continue
            qty_on_hand = int(bal_on_hand or 0)
            qty_sellable = lots.get((loc_db_id, bal_pid), LotStock()).sellable(qty_on_hand, int(bal_reserved or 0))
            sellable_by_branch.setdefault(bal_pid, []).append((loc_pub_id, loc_name, qty_sellable))
            if allowed_cf is not None:
                cand_names = {
                    (loc_legacy_name or "").casefold(),
                    loc_name.casefold(),
                }
                if not (cand_names & allowed_cf):
                    continue
            ledger_loc_ids.add(loc_db_id)
            branch_stocks_by_pid.setdefault(bal_pid, []).append(
                (loc_pub_id, loc_name, qty_on_hand)
            )
            ledger_on_hand_by_pid[bal_pid] = (
                ledger_on_hand_by_pid.get(bal_pid, 0) + qty_on_hand
            )
            ledger_sellable_by_pid[bal_pid] = ledger_sellable_by_pid.get(bal_pid, 0) + qty_sellable
            ledger_inbound_by_pid[bal_pid] = (
                ledger_inbound_by_pid.get(bal_pid, 0) + int(bal_inbound or 0)
            )
            ledger_pending_po_by_pid[bal_pid] = (
                ledger_pending_po_by_pid.get(bal_pid, 0) + int(bal_pending_po or 0)
            )
        if allowed_inventory_location_names is not None:
            product_rows = [row for row in product_rows if row[0] in ledger_on_hand_by_pid]
        total_in_transit_units = sum(ledger_inbound_by_pid.values())
        total_pending_po_units = sum(ledger_pending_po_by_pid.values())

    pref_terms_by_pid: dict[int, tuple[str, int, int, int | None]] = {}
    if _has_table(session, "supplier_product_terms") and _has_table(session, "suppliers"):
        from app.modules.purchasing.models import Supplier, SupplierProductTerm

        for (
            term_pid,
            sup_name,
            lead_days,
            moq_pu,
            conv_factor,
            safety_units,
        ) in session.execute(
            select(
                SupplierProductTerm.product_id,
                Supplier.supplier_name,
                SupplierProductTerm.lead_time_days,
                SupplierProductTerm.moq_purchase_units,
                SupplierProductTerm.unit_conversion_factor,
                SupplierProductTerm.safety_stock_units,
            )
            .join(Supplier, Supplier.id == SupplierProductTerm.supplier_id)
            .where(
                SupplierProductTerm.source_namespace == source_namespace,
                SupplierProductTerm.is_active.is_(True),
                Supplier.status == "ACTIVE",
            )
            .order_by(
                SupplierProductTerm.is_preferred.desc(),
                SupplierProductTerm.lead_time_days.asc(),
                SupplierProductTerm.id.asc(),
            )
        ).all():
            pid_int = int(term_pid)
            if pid_int not in pref_terms_by_pid:
                pref_terms_by_pid[pid_int] = (
                    sup_name,
                    int(lead_days),
                    int(moq_pu) * int(conv_factor),
                    int(safety_units) if safety_units is not None else None,
                )

    scoped_loc_qty_map: dict[int, int] = {}
    if not ledger_active and allowed_inventory_location_names is not None:
        if allowed_inventory_location_names:
            for pid, qsum in session.execute(
                select(
                    InventoryLocationStock.product_id,
                    func.coalesce(func.sum(InventoryLocationStock.quantity_on_hand), 0),
                )
                .where(
                    InventoryLocationStock.source_namespace == source_namespace,
                    InventoryLocationStock.location.in_(allowed_inventory_location_names),
                )
                .group_by(InventoryLocationStock.product_id)
            ).all():
                scoped_loc_qty_map[int(pid)] = int(qsum or 0)
        product_rows = [row for row in product_rows if row[0] in scoped_loc_qty_map]

    snapshot_conditions = [InventorySnapshotRecord.source_namespace == source_namespace]
    if allowed_inventory_location_names is not None:
        if allowed_inventory_location_names:
            snapshot_conditions.append(
                InventorySnapshotRecord.location.in_(allowed_inventory_location_names)
            )
        else:
            snapshot_conditions.append(InventorySnapshotRecord.id == -1)

    snapshot_stats = session.execute(
        select(
            func.count(InventorySnapshotRecord.id),
            func.max(InventorySnapshotRecord.snapshot_date),
        ).where(*snapshot_conditions)
    ).one()
    snapshot_count = int(snapshot_stats[0] or 0)
    latest_snapshot_date: date | None = snapshot_stats[1]

    loc_count_conditions = [InventoryLocationStock.source_namespace == source_namespace]
    if allowed_inventory_location_names is not None:
        if allowed_inventory_location_names:
            loc_count_conditions.append(
                InventoryLocationStock.location.in_(allowed_inventory_location_names)
            )
        else:
            loc_count_conditions.append(InventoryLocationStock.id == -1)

    locations_count = int(
        session.execute(
            select(func.count(func.distinct(InventoryLocationStock.location))).where(
                *loc_count_conditions
            )
        ).scalar_one()
        or 0
    )

    adjustments_count = int(
        session.execute(
            select(func.count(InventoryAdjustment.id)).where(
                InventoryAdjustment.source_namespace == source_namespace
            )
        ).scalar_one()
        or 0
    )

    classifications_found: set[str] = set()
    currencies_found: set[str] = set()
    records: list[InventoryProductRecord] = []
    any_inventory_row = False
    any_nonzero_or_adjusted_stock = False

    for (
        prod_id,
        prod_public_id,
        prod_ext_id,
        prod_name,
        cat_name,
        prod_unit,
        prod_selling_price,
        prod_cost_price,
        prod_currency,
        prod_reorder_point,
        prod_status,
        prod_data_cls,
        inv_id,
        inv_on_hand,
        inv_last_adjusted,
    ) in product_rows:
        classifications_found.add(prod_data_cls)
        norm_currency = prod_currency.strip().upper()
        currencies_found.add(norm_currency)

        on_hand: int | None = None
        sellable_qty: int | None = None
        inbound_tr_qty = 0
        pending_po_qty = ledger_pending_po_by_pid.get(prod_id, 0)
        pref_sup = pref_terms_by_pid.get(prod_id)
        last_adjusted: datetime | None = None
        if ledger_active:
            any_inventory_row = True
            on_hand = ledger_on_hand_by_pid.get(prod_id, 0)
            sellable_qty = ledger_sellable_by_pid.get(prod_id, 0)
            inbound_tr_qty = ledger_inbound_by_pid.get(prod_id, 0)
            last_adjusted = inv_last_adjusted if inv_id is not None else None
            if on_hand > 0 or inbound_tr_qty > 0 or pending_po_qty > 0 or last_adjusted is not None:
                any_nonzero_or_adjusted_stock = True
        elif allowed_inventory_location_names is not None:
            any_inventory_row = True
            on_hand = scoped_loc_qty_map.get(prod_id, 0)
            last_adjusted = inv_last_adjusted if inv_id is not None else None
            if on_hand > 0 or last_adjusted is not None:
                any_nonzero_or_adjusted_stock = True
        elif inv_id is not None:
            any_inventory_row = True
            on_hand = int(inv_on_hand)
            last_adjusted = inv_last_adjusted
            if on_hand > 0 or last_adjusted is not None:
                any_nonzero_or_adjusted_stock = True

        b_stocks = sorted(
            branch_stocks_by_pid.get(prod_id, []),
            key=lambda x: (x[2], x[1]),
        )
        surplus_source: str | None = None
        if ledger_active:
            all_b = sellable_by_branch.get(prod_id, [])
            surplus_min = max(20, (prod_reorder_point or 10) * 2)
            scoped_has_low = any(
                qty == 0 or (prod_reorder_point is not None and qty <= prod_reorder_point)
                for _, _, qty in b_stocks
            )
            if scoped_has_low:
                surplus_candidates = [
                    (loc_name, qty)
                    for loc_pub, loc_name, qty in all_b
                    if qty >= surplus_min
                    and (selected_location_id is None or loc_pub != selected_location_id)
                ]
                if surplus_candidates:
                    surplus_candidates.sort(key=lambda pair: (-pair[1], pair[0]))
                    surplus_source = surplus_candidates[0][0]

        records.append(
            InventoryProductRecord(
                public_id=prod_public_id,
                external_product_id=prod_ext_id,
                product_name=prod_name,
                category=cat_name if cat_name is not None else "Chưa phân loại",
                unit=prod_unit,
                selling_price=format_decimal_amount(prod_selling_price),
                cost_price=format_decimal_amount(prod_cost_price),
                currency=norm_currency,
                reorder_point=prod_reorder_point,
                status=prod_status,
                data_classification=prod_data_cls,
                on_hand_quantity=on_hand,
                last_adjusted_at=last_adjusted,
                sellable_quantity=sellable_qty,
                in_transit_inbound_quantity=inbound_tr_qty,
                pending_po_inbound_quantity=pending_po_qty,
                preferred_supplier_name=pref_sup[0] if pref_sup else None,
                preferred_lead_time_days=pref_sup[1] if pref_sup else None,
                preferred_moq_base_units=pref_sup[2] if pref_sup else None,
                preferred_safety_stock_units=pref_sup[3] if pref_sup else None,
                branch_stocks=tuple(b_stocks),
                surplus_transfer_branch_name=surplus_source,
            )
        )

    has_snapshot = bool(
        product_rows
        and any_inventory_row
        and (ledger_active or snapshot_count > 0 or adjustments_count > 0 or any_nonzero_or_adjusted_stock)
    )

    review_rows = session.execute(
        select(DecisionAlertReview, AuthUser)
        .outerjoin(AuthUser, AuthUser.id == DecisionAlertReview.reviewed_by_user_id)
        .where(DecisionAlertReview.source_namespace == source_namespace)
    ).all()
    reviews_by_target: dict[str, DecisionReviewSummary] = {
        rev.target_key: _review_to_summary(rev, actor)
        for rev, actor in review_rows
    }

    # Load active linked proposals & deduplicated governance work counts (strictly RBAC + location scoped)
    active_proposals_by_target: dict[str, LinkedDecisionProposalBrief] = {}
    pending_approval_count = 0
    in_progress_count = 0
    completed_in_period_count = 0
    open_inbox_alerts_count = 0
    active_anomalies_count = 0
    open_tasks_count = 0
    linked_task_db_ids: set[int] = set()

    if _has_table(session, "decision_proposals"):
        from app.modules.alerts.models import AlertOperationalTask

        prop_rows = (
            session.execute(
                select(DecisionProposal)
                .options(joinedload(DecisionProposal.outcome_evaluation))
                .where(DecisionProposal.source_namespace == source_namespace)
                .order_by(DecisionProposal.updated_at.desc())
            )
            .scalars()
            .unique()
            .all()
        )
        visible_props: list[DecisionProposal] = []
        assignee_ids: set[int] = set()
        prop_task_ids: set[int] = set()
        for prop in prop_rows:
            if is_scoped_restricted:
                if (
                    prop.scope_mode == "ALL_LOCATIONS"
                    or prop.location_public_id is None
                    or (allowed_loc_pub_set is not None and prop.location_public_id not in allowed_loc_pub_set)
                ):
                    continue
            if selected_location_id and prop.location_public_id != selected_location_id:
                continue
            visible_props.append(prop)
            if prop.assignee_user_id:
                assignee_ids.add(int(prop.assignee_user_id))
            if prop.linked_task_id:
                prop_task_ids.add(int(prop.linked_task_id))

        assignee_map: dict[int, str] = {}
        if assignee_ids:
            for uid, dname in session.execute(
                select(AuthUser.id, AuthUser.display_name).where(AuthUser.id.in_(assignee_ids))
            ).all():
                assignee_map[int(uid)] = str(dname)

        task_status_map: dict[int, tuple[str, str]] = {}
        if prop_task_ids and _has_table(session, "alert_operational_tasks"):
            for tid, tpub, tst in session.execute(
                select(
                    AlertOperationalTask.id,
                    AlertOperationalTask.public_id,
                    AlertOperationalTask.status,
                ).where(AlertOperationalTask.id.in_(prop_task_ids))
            ).all():
                task_status_map[int(tid)] = (str(tpub), str(tst))

        for prop in visible_props:
            out = prop.outcome_evaluation
            if prop.linked_task_id:
                linked_task_db_ids.add(int(prop.linked_task_id))
            if prop.status == "PENDING_APPROVAL":
                pending_approval_count += 1
            elif prop.status == "APPROVED":
                if out is not None:
                    if period_start_date is None or out.evaluated_at.date() >= period_start_date:
                        completed_in_period_count += 1
                else:
                    in_progress_count += 1

            if prop.status in ("DRAFT", "PENDING_APPROVAL", "APPROVED"):
                task_info = task_status_map.get(int(prop.linked_task_id)) if prop.linked_task_id else None
                brief = LinkedDecisionProposalBrief(
                    proposal_id=prop.public_id,
                    proposal_code=prop.proposal_code,
                    title=prop.title,
                    status=prop.status,
                    assignee_display_name=(
                        assignee_map.get(int(prop.assignee_user_id))
                        if prop.assignee_user_id
                        else None
                    ),
                    due_date=prop.due_date,
                    linked_task_id=task_info[0] if task_info else None,
                    linked_task_status=task_info[1] if task_info else None,
                    has_outcome=out is not None,
                    outcome_verdict=out.outcome_verdict if out is not None else None,
                )
                candidate_keys: list[str] = []
                if prop.source_alert_target_key:
                    candidate_keys.append(prop.source_alert_target_key)
                if prop.external_product_id:
                    candidate_keys.append(f"PRODUCT:{prop.external_product_id}")
                for k in candidate_keys:
                    existing_brief = active_proposals_by_target.get(k)
                    if existing_brief is None or _proposal_priority_rank(brief.status) < _proposal_priority_rank(existing_brief.status):
                        active_proposals_by_target[k] = brief

    if can_view_alerts and _has_table(session, "alert_operational_tasks"):
        from app.modules.alerts.models import AlertEvent, AlertOperationalTask

        task_rows = session.scalars(
            select(AlertOperationalTask).where(
                AlertOperationalTask.source_namespace == source_namespace
            )
        ).all()
        for t in task_rows:
            if is_scoped_restricted:
                if t.location_public_id is None or (
                    allowed_loc_pub_set is not None and t.location_public_id not in allowed_loc_pub_set
                ):
                    continue
            if selected_location_id and t.location_public_id != selected_location_id:
                continue
            if t.status in ("OPEN", "IN_PROGRESS"):
                open_tasks_count += 1
                if int(t.id) not in linked_task_db_ids:
                    in_progress_count += 1
            elif t.status == "RESOLVED":
                if int(t.id) not in linked_task_db_ids:
                    resolved_day = (t.resolved_at or t.updated_at).date()
                    if period_start_date is None or resolved_day >= period_start_date:
                        completed_in_period_count += 1

        if _has_table(session, "alert_events"):
            ev_rows = session.scalars(
                select(AlertEvent).where(
                    AlertEvent.source_namespace == source_namespace,
                    AlertEvent.lifecycle_status.in_(["OPEN", "ACKNOWLEDGED"]),
                )
            ).all()
            for ev in ev_rows:
                if is_scoped_restricted:
                    if ev.location_public_id is None or (
                        allowed_loc_pub_set is not None and ev.location_public_id not in allowed_loc_pub_set
                    ):
                        continue
                if selected_location_id and ev.location_public_id != selected_location_id:
                    continue
                open_inbox_alerts_count += 1

    if can_view_anomalies and _has_table(session, "anomaly_events") and _has_table(session, "anomaly_detector_runs"):
        from app.modules.anomalies.models import AnomalyDetectorRun, AnomalyEvent

        active_run_id = session.scalar(
            select(AnomalyDetectorRun.id)
            .where(
                AnomalyDetectorRun.source_namespace == source_namespace,
                AnomalyDetectorRun.lifecycle_status == "ACTIVE",
            )
            .order_by(AnomalyDetectorRun.created_at.desc())
        )
        if active_run_id is not None:
            anom_rows = session.scalars(
                select(AnomalyEvent).where(
                    AnomalyEvent.source_namespace == source_namespace,
                    AnomalyEvent.detector_run_pk == active_run_id,
                )
            ).all()
            for aev in anom_rows:
                if is_scoped_restricted:
                    if aev.location_public_id is None or (
                        allowed_loc_pub_set is not None and aev.location_public_id not in allowed_loc_pub_set
                    ):
                        continue
                if selected_location_id and aev.location_public_id != selected_location_id:
                    continue
                active_anomalies_count += 1

    # Load real lot & expiry risk summary from inventory_lots (only enabled when valid lots exist!)
    expiry_context = DecisionExpiryContext()
    if _has_table(session, "inventory_lots") and _has_table(session, "org_locations"):
        from app.modules.inventory.lot_models import InventoryLot
        from app.modules.inventory.lot_service import business_today_vn, classify_expiry_bucket

        lot_stmt = (
            select(InventoryLot, Product, OrgLocation)
            .join(Product, Product.id == InventoryLot.product_id)
            .join(OrgLocation, OrgLocation.id == InventoryLot.location_id)
            .options(joinedload(Product.category))
            .where(
                InventoryLot.source_namespace == source_namespace,
                InventoryLot.remaining_quantity > 0,
                InventoryLot.status.in_(["ACTIVE", "QUARANTINED", "EXPIRED_BLOCKED"]),
                OrgLocation.status == "ACTIVE",
            )
        )
        if allowed_loc_db_set is not None:
            lot_stmt = lot_stmt.where(InventoryLot.location_id.in_(allowed_loc_db_set or {-1}))
        if selected_location_id and selected_location_id in loc_by_pub:
            lot_stmt = lot_stmt.where(InventoryLot.location_id == loc_by_pub[selected_location_id].id)

        lot_rows = session.execute(lot_stmt).unique().all()
        valid_expiry_rows = [
            (lot, prod, loc) for lot, prod, loc in lot_rows if lot.expiry_date is not None
        ]
        if valid_expiry_rows:
            eval_day = business_today_vn()
            expired_c = 0
            today_c = 0
            d7_c = 0
            d30_c = 0
            at_risk_items: list[ExpiringLotDecisionItem] = []
            for lot, prod, loc in valid_expiry_rows:
                bucket, days_left = classify_expiry_bucket(lot.expiry_date, eval_day)
                if bucket == "EXPIRED":
                    expired_c += 1
                elif bucket == "EXPIRING_TODAY":
                    today_c += 1
                elif bucket == "EXPIRING_7D":
                    d7_c += 1
                elif bucket == "EXPIRING_30D":
                    d30_c += 1
                if bucket in ("EXPIRED", "EXPIRING_TODAY", "EXPIRING_7D", "EXPIRING_30D"):
                    tkey = f"PRODUCT:{prod.external_product_id}"
                    at_risk_items.append(
                        ExpiringLotDecisionItem(
                            lot_id=lot.public_id,
                            lot_code=lot.lot_code,
                            product_id=prod.external_product_id,
                            product_name=prod.product_name,
                            category=prod.category.name if prod.category is not None else "Chưa phân loại",
                            unit=prod.unit,
                            location_id=loc.public_id,
                            location_name=loc.location_name,
                            expiry_date=lot.expiry_date,
                            days_left=days_left,
                            bucket=bucket,
                            remaining_quantity=int(lot.remaining_quantity),
                            linked_proposal=active_proposals_by_target.get(tkey),
                        )
                    )
            at_risk_items.sort(
                key=lambda item: (
                    item.days_left if item.days_left is not None else 9999,
                    -item.remaining_quantity,
                    item.lot_code,
                )
            )
            total_at_risk = expired_c + today_c + d7_c + d30_c
            expiry_context = DecisionExpiryContext(
                has_lot_data=True,
                evaluated_date=eval_day,
                expired_count=expired_c,
                expiring_today_count=today_c,
                expiring_7d_count=d7_c,
                expiring_30d_count=d30_c,
                total_at_risk_count=total_at_risk,
                message_vi=(
                    f"Phát hiện {total_at_risk} lô hàng cần ưu tiên kiểm tra hạn dùng trong 30 ngày tới."
                    if total_at_risk > 0
                    else "Đã theo dõi lô hạn dùng và hiện không có lô nào cận hạn trong 30 ngày tới."
                ),
                items=at_risk_items[:30],
            )

    return InventoryDecisionContext(
        source_namespace=source_namespace,
        products=records,
        has_inventory_snapshot=has_snapshot,
        snapshot_date=latest_snapshot_date or (cutover_applied.snapshot_date if cutover_applied is not None else None),
        locations_count=len(ledger_loc_ids) if ledger_active else locations_count,
        ledger_active=ledger_active,
        total_in_transit_units=total_in_transit_units,
        total_pending_po_inbound_units=total_pending_po_units,
        classifications_found=classifications_found,
        currencies_found=currencies_found,
        reviews_by_target=reviews_by_target,
        available_locations=available_locations,
        selected_location_id=selected_location_id,
        selected_location_name=selected_location_name,
        active_proposals_by_target=active_proposals_by_target,
        expiry_context=expiry_context,
        pending_approval_count=pending_approval_count,
        in_progress_count=in_progress_count,
        completed_in_period_count=completed_in_period_count,
        open_inbox_alerts_count=open_inbox_alerts_count,
        active_anomalies_count=active_anomalies_count,
        open_tasks_count=open_tasks_count,
    )


def upsert_decision_alert_review(
    session: Session,
    *,
    source_namespace: str,
    target_key: str,
    external_product_id: str | None,
    alert_type: str,
    window_days: int,
    as_of_date: date | None,
    note: str | None,
    actor: AuthUser,
) -> DecisionReviewSummary:
    """Create or update a manual internal review acknowledgement under row lock."""
    now = _utc_now()
    existing = (
        session.execute(
            select(DecisionAlertReview)
            .where(
                DecisionAlertReview.source_namespace == source_namespace,
                DecisionAlertReview.target_key == target_key,
            )
            .with_for_update()
        )
        .scalars()
        .first()
    )

    if existing is not None:
        existing.external_product_id = external_product_id
        existing.alert_type = alert_type
        existing.window_days = window_days
        existing.as_of_date = as_of_date
        existing.review_status = "ACKNOWLEDGED"
        existing.note = note
        existing.reviewed_by_user_id = actor.id
        existing.reviewed_at = now
        existing.updated_at = now
        session.flush()
        return _review_to_summary(existing, actor)

    created = DecisionAlertReview(
        public_id=f"rev_{secrets.token_hex(10)}",
        source_namespace=source_namespace,
        target_key=target_key,
        external_product_id=external_product_id,
        alert_type=alert_type,
        window_days=window_days,
        as_of_date=as_of_date,
        review_status="ACKNOWLEDGED",
        note=note,
        reviewed_by_user_id=actor.id,
        reviewed_at=now,
        updated_at=now,
    )
    session.add(created)
    session.flush()
    return _review_to_summary(created, actor)
