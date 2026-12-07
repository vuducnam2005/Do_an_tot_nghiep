"""Parameterized PostgreSQL repository for inventory-aware decision support."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timezone
from decimal import Decimal
import secrets

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.modules.auth.models import AuthUser
from app.modules.inventory.models import StockBalance, StockCutoverRun
from app.modules.organization.models import OrgLocation
from app.modules.products.models import (
    InventoryAdjustment,
    InventoryItem,
    InventoryLocationStock,
    InventorySnapshotRecord,
    Product,
)
from app.modules.products.schemas import format_decimal_amount
from app.modules.recommendations.models import DecisionAlertReview
from app.modules.recommendations.schemas import DecisionReviewSummary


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


def load_inventory_decision_context(
    session: Session,
    *,
    source_namespace: str,
    allowed_inventory_location_names: tuple[str, ...] | None = None,
) -> InventoryDecisionContext:
    """Load catalog products, on-hand stock, snapshot presence, and reviews (read-only)."""
    product_rows = (
        session.execute(
            select(Product)
            .options(joinedload(Product.category), joinedload(Product.inventory))
            .where(Product.source_namespace == source_namespace)
            .order_by(Product.external_product_id.asc())
        )
        .scalars()
        .unique()
        .all()
    )

    cutover_applied = session.scalar(
        select(StockCutoverRun).where(
            StockCutoverRun.source_namespace == source_namespace,
            StockCutoverRun.status == "APPLIED",
        )
    )
    ledger_active = cutover_applied is not None
    ledger_on_hand_by_pid: dict[int, int] = {}
    ledger_reserved_by_pid: dict[int, int] = {}
    ledger_inbound_by_pid: dict[int, int] = {}
    ledger_pending_po_by_pid: dict[int, int] = {}
    ledger_loc_ids: set[int] = set()
    total_in_transit_units = 0
    total_pending_po_units = 0

    if ledger_active:
        bal_stmt = (
            select(StockBalance, OrgLocation)
            .join(OrgLocation, OrgLocation.id == StockBalance.location_id)
            .where(StockBalance.source_namespace == source_namespace)
        )
        bal_rows = session.execute(bal_stmt).all()
        allowed_cf = (
            {name.casefold() for name in allowed_inventory_location_names}
            if allowed_inventory_location_names is not None
            else None
        )
        for bal, org_loc in bal_rows:
            if allowed_cf is not None:
                cand_names = {
                    (org_loc.legacy_inventory_location or "").casefold(),
                    org_loc.location_name.casefold(),
                }
                if not (cand_names & allowed_cf):
                    continue
            ledger_loc_ids.add(org_loc.id)
            ledger_on_hand_by_pid[bal.product_id] = (
                ledger_on_hand_by_pid.get(bal.product_id, 0) + int(bal.on_hand_quantity)
            )
            ledger_reserved_by_pid[bal.product_id] = (
                ledger_reserved_by_pid.get(bal.product_id, 0) + int(bal.reserved_quantity)
            )
            ledger_inbound_by_pid[bal.product_id] = (
                ledger_inbound_by_pid.get(bal.product_id, 0)
                + int(bal.inbound_in_transit_quantity)
            )
            ledger_pending_po_by_pid[bal.product_id] = (
                ledger_pending_po_by_pid.get(bal.product_id, 0)
                + int(getattr(bal, "pending_po_inbound_quantity", 0) or 0)
            )
        if allowed_inventory_location_names is not None:
            product_rows = [prod for prod in product_rows if prod.id in ledger_on_hand_by_pid]
        total_in_transit_units = sum(ledger_inbound_by_pid.values())
        total_pending_po_units = sum(ledger_pending_po_by_pid.values())

    from app.modules.purchasing.models import Supplier, SupplierProductTerm

    pref_terms_by_pid: dict[int, tuple[str, int, int, int | None]] = {}
    for term_row, sup_row in session.execute(
        select(SupplierProductTerm, Supplier)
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
        if term_row.product_id not in pref_terms_by_pid:
            pref_terms_by_pid[int(term_row.product_id)] = (
                sup_row.supplier_name,
                int(term_row.lead_time_days),
                int(term_row.moq_purchase_units) * int(term_row.unit_conversion_factor),
                int(term_row.safety_stock_units) if term_row.safety_stock_units is not None else None,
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
        product_rows = [prod for prod in product_rows if prod.id in scoped_loc_qty_map]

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

    for prod in product_rows:
        classifications_found.add(prod.data_classification)
        currencies_found.add(prod.currency.strip().upper())

        inv: InventoryItem | None = prod.inventory
        on_hand: int | None = None
        sellable_qty: int | None = None
        inbound_tr_qty = 0
        pending_po_qty = ledger_pending_po_by_pid.get(prod.id, 0)
        pref_sup = pref_terms_by_pid.get(prod.id)
        last_adjusted: datetime | None = None
        if ledger_active:
            any_inventory_row = True
            on_hand = ledger_on_hand_by_pid.get(prod.id, 0)
            reserved_q = ledger_reserved_by_pid.get(prod.id, 0)
            sellable_qty = max(0, on_hand - reserved_q)
            inbound_tr_qty = ledger_inbound_by_pid.get(prod.id, 0)
            last_adjusted = inv.last_adjusted_at if inv is not None else None
            if on_hand > 0 or inbound_tr_qty > 0 or pending_po_qty > 0 or last_adjusted is not None:
                any_nonzero_or_adjusted_stock = True
        elif allowed_inventory_location_names is not None:
            any_inventory_row = True
            on_hand = scoped_loc_qty_map.get(prod.id, 0)
            last_adjusted = inv.last_adjusted_at if inv is not None else None
            if on_hand > 0 or last_adjusted is not None:
                any_nonzero_or_adjusted_stock = True
        elif inv is not None:
            any_inventory_row = True
            on_hand = int(inv.on_hand_quantity)
            last_adjusted = inv.last_adjusted_at
            if on_hand > 0 or last_adjusted is not None:
                any_nonzero_or_adjusted_stock = True

        records.append(
            InventoryProductRecord(
                public_id=prod.public_id,
                external_product_id=prod.external_product_id,
                product_name=prod.product_name,
                category=prod.category.name if prod.category is not None else "Chưa phân loại",
                unit=prod.unit,
                selling_price=format_decimal_amount(prod.selling_price),
                cost_price=format_decimal_amount(prod.cost_price),
                currency=prod.currency.strip().upper(),
                reorder_point=prod.reorder_point,
                status=prod.status,
                data_classification=prod.data_classification,
                on_hand_quantity=on_hand,
                last_adjusted_at=last_adjusted,
                sellable_quantity=sellable_qty,
                in_transit_inbound_quantity=inbound_tr_qty,
                pending_po_inbound_quantity=pending_po_qty,
                preferred_supplier_name=pref_sup[0] if pref_sup else None,
                preferred_lead_time_days=pref_sup[1] if pref_sup else None,
                preferred_moq_base_units=pref_sup[2] if pref_sup else None,
                preferred_safety_stock_units=pref_sup[3] if pref_sup else None,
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
