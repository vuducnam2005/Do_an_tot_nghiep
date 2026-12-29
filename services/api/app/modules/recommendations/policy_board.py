"""Read side of the policy board: one page of cards, and the evidence behind one card."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import duckdb
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import GoldDatasetNotReadyError, ReplenishmentNotFoundError
from app.data_pipeline.duckdb_rows import insert_rows
from app.ml.source import pin_active_snapshot
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.lot_models import InventoryLot
from app.modules.inventory.lot_service import business_today_vn
from app.modules.inventory.models import StockTransfer
from app.modules.organization.access import UserLocationScope, resolve_user_location_scope_from_session
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.products.models import Product, ProductPriceAudit
from app.modules.purchasing.models import GoodsReceipt
from app.modules.recommendations.models import DecisionOutcomeEvaluation, DecisionProposal
from app.modules.recommendations.policy_cards import (
    SERVICE_LEVEL_PCT,
    build_card,
    is_under_way,
    load_decided_keys,
    load_open_documents,
    load_open_proposals,
    money,
    num,
    policy_key,
)
from app.modules.products.repository import load_primary_media_by_product
from app.modules.recommendations.policy_rows import (
    TARGET_MARGIN_PCT,
    PolicyData,
    PolicyRow,
    load_policy_data,
    load_recent_days,
)
from app.modules.recommendations.policy_schemas import (
    PolicyBoardKpis,
    PolicyBoardLocation,
    PolicyBoardResponse,
    PolicyCard,
    PolicyEvidenceDay,
    PolicyEvidenceLot,
    PolicyEvidenceResponse,
    PolicyFormulaRow,
    PolicyGroup,
    PolicyHorizonDays,
    PolicyKind,
    PolicyLane,
)
from app.modules.replenishment.models import ReplenishmentPlan, ReplenishmentPlanLine
from app.modules.replenishment.schemas import (
    SERVICE_LEVEL_Z_FACTORS,
    ServiceLevelCode,
)
from app.modules.replenishment.service import _load_forecast_context

HISTORY_DAYS = 30
SPARKLINE_DAYS = 14
LANES: tuple[PolicyLane, ...] = ("RESTOCK", "TRANSFER", "CLEAR_STOCK", "REVIEW_PRICE")
FORECAST_METHOD_VI = {
    "croston_sba": "Dự báo cho hàng bán thưa",
    "moving_average": "Trung bình trượt 7 ngày",
    "seasonal_naive": "Lặp lại nhịp cùng thứ tuần trước",
    "naive": "Theo ngày bán gần nhất",
}
LOT_STATUS_VI = {"ACTIVE": "Bán được", "QUARANTINED": "Tạm giữ", "EXPIRED_BLOCKED": "Hết hạn", "DEPLETED": "Đã hết"}


def can_approve_policies(user: AuthUserPublic) -> bool:
    return user.is_admin or {"decisions:approve", "inventory:adjust"} <= set(user.permissions)


def can_submit_policies(user: AuthUserPublic) -> bool:
    return user.is_admin or {"decisions:propose", "inventory:view"} <= set(user.permissions)


def visible_plans(ns: str, scope: UserLocationScope, location_id: str | None = None):
    """Plans this account may see. A branch account sees a plan only when every line is for its own branches."""
    query = select(ReplenishmentPlan.id).where(ReplenishmentPlan.source_namespace == ns)
    if scope.enforced and not scope.has_all_access:
        foreign = select(ReplenishmentPlanLine.plan_id).where(
            ReplenishmentPlanLine.destination_location_id.not_in(list(scope.allowed_location_ids))
        )
        query = query.where(ReplenishmentPlan.id.not_in(foreign))
    if location_id:
        inside = (
            select(ReplenishmentPlanLine.plan_id)
            .join(OrgLocation, OrgLocation.id == ReplenishmentPlanLine.destination_location_id)
            .where(OrgLocation.public_id == location_id)
        )
        query = query.where(ReplenishmentPlan.id.in_(inside))
    return query


def visible_proposals(ns: str, scope: UserLocationScope, location_id: str | None = None):
    query = select(DecisionProposal.id).where(DecisionProposal.source_namespace == ns)
    if scope.enforced and not scope.has_all_access:
        query = query.where(DecisionProposal.location_public_id.in_(list(scope.allowed_location_public_ids)))
    if location_id:
        query = query.where(DecisionProposal.location_public_id == location_id)
    return query


def pending_and_running(
    session: Session, *, ns: str, scope: UserLocationScope, location_id: str | None
) -> tuple[int, int]:
    """(waiting for approval, approved without a recorded outcome). A plan and its linked decision count once."""
    plans = visible_plans(ns, scope, location_id)
    proposals = visible_proposals(ns, scope, location_id)
    linked = select(ReplenishmentPlan.linked_decision_proposal_id).where(
        ReplenishmentPlan.source_namespace == ns, ReplenishmentPlan.linked_decision_proposal_id.is_not(None)
    )
    evaluated = select(DecisionOutcomeEvaluation.proposal_id)

    def count(query) -> int:
        return int(session.scalar(select(func.count()).select_from(query.subquery())) or 0)

    pending = count(plans.where(ReplenishmentPlan.status == "PENDING_APPROVAL")) + count(
        proposals.where(DecisionProposal.status == "PENDING_APPROVAL")
    )
    running = count(
        plans.where(ReplenishmentPlan.status == "APPROVED", ReplenishmentPlan.outcome_summary_json.is_(None))
    ) + count(
        proposals.where(
            DecisionProposal.status == "APPROVED",
            DecisionProposal.id.not_in(linked),
            DecisionProposal.id.not_in(evaluated),
        )
    )
    return pending, running


def cards_for(session: Session, data: PolicyData, rows: list[PolicyRow]) -> list[PolicyCard]:
    documents = load_open_documents(session, ns=data.source_namespace, rows=rows)
    proposals = load_open_proposals(session, ns=data.source_namespace, rows=rows)
    recent = load_recent_days(data, rows, days=SPARKLINE_DAYS)
    images = _thumbnails(session, ns=data.source_namespace, rows=rows)
    return [
        build_card(
            row,
            data,
            documents=documents.get(row.key, []),
            proposal=proposals.get(policy_key(row.kind, row.location_id, row.product_public_id)),
            image_url=images.get(row.product_public_id),
            recent_daily_units=recent.get(row.key),
        )
        for row in rows
    ]


def _thumbnails(session: Session, *, ns: str, rows: list[PolicyRow]) -> dict[str, str]:
    ids = {
        int(pk): str(public_id)
        for pk, public_id in session.execute(
            select(Product.id, Product.public_id).where(
                Product.source_namespace == ns, Product.public_id.in_({row.product_public_id for row in rows})
            )
        )
    }
    media = load_primary_media_by_product(session, source_namespace=ns, product_ids=list(ids))
    return {ids[pk]: f"/api/v1/products/media/{found}/thumb" for pk, (found, _) in media.items() if found}


def under_way_ids(session: Session, *, ns: str, rows: list[PolicyRow]) -> set[int]:
    """Rows (by identity) that already have a document or a decision, so nobody has to decide on them again."""
    documents = load_open_documents(session, ns=ns, rows=[row for row in rows if row.kind == "RESTOCK"])
    decided = load_decided_keys(session, ns=ns)

    def under_way(row: PolicyRow) -> bool:
        if row.kind == "RESTOCK":
            return is_under_way(row, documents.get(row.key, []))
        return policy_key(row.kind, row.location_id, row.product_public_id) in decided

    return {id(row) for row in rows if under_way(row)}


def get_policy_board(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    group: PolicyGroup | None = None,
    lane: PolicyLane | None = None,
    show_minor: bool = False,
    horizon_days: PolicyHorizonDays = 7,
    service_level: ServiceLevelCode = "SL_90",
    search: str | None = None,
    product_id: str | None = None,
    page: int = 1,
    page_size: int = 10,
) -> PolicyBoardResponse:
    data = load_policy_data(
        session,
        settings=settings,
        current_user=current_user,
        location_id=location_id,
        horizon_days=horizon_days,
        service_level=service_level,
    )
    wanted_location = location_id.strip() if location_id and location_id.strip() else None
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=data.source_namespace
    )
    pending, running = pending_and_running(
        session, ns=data.source_namespace, scope=scope, location_id=wanted_location
    )
    groups: list[PolicyGroup] = ["STOCKOUT", "SURGE", "OVERSTOCK_EXPIRY"]
    if data.cost_visible:
        groups.append("THIN_MARGIN")
    counts: dict[PolicyGroup, int] = {g: sum(1 for row in data.rows if g in row.groups) for g in groups}

    under_way = under_way_ids(session, ns=data.source_namespace, rows=data.all_rows)
    undecided = [row for row in data.all_rows if not row.is_minor and id(row) not in under_way]
    here = [row for row in undecided if wanted_location is None or row.location_id == wanted_location]
    lanes = [lane_name for lane_name in LANES if lane_name != "REVIEW_PRICE" or data.cost_visible]
    lane_counts: dict[PolicyLane, int] = {name: sum(1 for row in here if row.lane == name) for name in lanes}

    rows = data.rows
    if lane:
        rows = [row for row in rows if row.lane == lane]
    if group:
        rows = [row for row in rows if group in row.groups]
    hidden_overstock = 0
    if not (show_minor or group or product_id or (search or "").strip()):
        hidden_overstock = sum(1 for row in rows if row.is_minor)
        rows = [row for row in rows if not row.is_minor]
    if product_id:
        rows = [row for row in rows if product_id in (row.product_id, row.product_public_id)]
    text = " ".join((search or "").split()).casefold()
    if text:
        rows = [
            row
            for row in rows
            if text in row.product_name.casefold()
            or text in row.product_id.casefold()
            or text in (row.product_code or "").casefold()
            or text in row.category.casefold()
        ]
    # 4 Executive Command-Center KPI rollups across active (visible) undecided rows
    scoped_rows = [row for row in data.rows if not row.is_minor]
    revenue_at_risk_vnd = sum(
        int(row.financial_impact_vnd or 0)
        for row in scoped_rows
        if row.kind in ("RESTOCK", "RAISE_MIN_STOCK")
    )
    zero_cost_rows = [
        row
        for row in scoped_rows
        if row.kind == "RESTOCK"
        and row.fulfillment_plan is not None
        and row.fulfillment_plan.transfer_qty > 0
    ]
    zero_cost_transfer_count = sum(
        1
        for row in zero_cost_rows
        if row.fulfillment_plan is not None
        and row.fulfillment_plan.mode in ("TRANSFER_FROM_CENTRAL", "TRANSFER_FROM_PEER_STORE")
    )
    zero_cost_capital_saved_vnd = (
        sum(int(row.capital_saved_vnd or 0) for row in zero_cost_rows)
        if data.cost_visible
        else None
    )
    clearance_and_price_rows = [
        row for row in scoped_rows if row.kind in ("CLEAR_STOCK", "REVIEW_PRICE")
    ]
    clearance_and_price_count = len(clearance_and_price_rows)
    clearance_salvage_vnd = sum(
        int(row.financial_impact_vnd or 0) for row in clearance_and_price_rows
    )
    # Lightweight 30-day executed count & protected value summary for KPI #4
    since_30d = datetime.now(timezone.utc) - timedelta(days=30)
    loc_filter_ids: list[int] | None = None
    if wanted_location:
        loc_pk = session.scalar(
            select(OrgLocation.id).where(
                OrgLocation.source_namespace == data.source_namespace,
                OrgLocation.public_id == wanted_location,
            )
        )
        loc_filter_ids = [int(loc_pk)] if loc_pk is not None else []
    elif scope.enforced and not scope.has_all_access:
        loc_filter_ids = list(scope.allowed_location_ids)

    xfer_q = select(func.count(StockTransfer.id)).where(
        StockTransfer.source_namespace == data.source_namespace,
        StockTransfer.status.in_(("RECEIVED", "IN_TRANSIT", "PARTIALLY_RECEIVED")),
        StockTransfer.updated_at >= since_30d,
    )
    grn_q = select(func.count(GoodsReceipt.id), func.coalesce(func.sum(GoodsReceipt.total_actual_cost_amount), 0)).where(
        GoodsReceipt.source_namespace == data.source_namespace,
        GoodsReceipt.status == "POSTED",
        GoodsReceipt.received_at >= since_30d,
    )
    price_q = select(func.count(ProductPriceAudit.id)).where(
        ProductPriceAudit.source_namespace == data.source_namespace,
        ProductPriceAudit.price_field == "BASE_SELLING_PRICE",
        ProductPriceAudit.created_at >= since_30d,
    )
    if loc_filter_ids is not None:
        if not loc_filter_ids:
            exec_xfers, exec_grns, exec_grn_val, exec_prices = 0, 0, 0, 0
        else:
            exec_xfers = int(session.scalar(xfer_q.where(StockTransfer.destination_location_id.in_(loc_filter_ids))) or 0)
            grn_row = session.execute(grn_q.where(GoodsReceipt.destination_location_id.in_(loc_filter_ids))).one()
            exec_grns, exec_grn_val = int(grn_row[0] or 0), round(float(grn_row[1] or 0))
            exec_prices = int(session.scalar(price_q) or 0)
    else:
        exec_xfers = int(session.scalar(xfer_q) or 0)
        grn_row = session.execute(grn_q).one()
        exec_grns, exec_grn_val = int(grn_row[0] or 0), round(float(grn_row[1] or 0))
        exec_prices = int(session.scalar(price_q) or 0)
    executed_recent_count = exec_xfers + exec_grns + exec_prices
    executed_protected_vnd = (exec_grn_val if data.cost_visible else 0) + (
        int(zero_cost_capital_saved_vnd or 0) if exec_xfers > 0 else 0
    )

    # Urgency order stays, but anything that already has a document goes after what still needs a decision
    rows = sorted(rows, key=lambda row: id(row) in under_way)
    start = (page - 1) * page_size
    return PolicyBoardResponse(
        generated_at=datetime.now(timezone.utc),
        as_of_sales_date=data.as_of_sales,
        data_classification=data.data_classification,
        horizon_days=data.horizon_days,
        service_level=data.service_level,
        surge_threshold_pct=data.surge_pct,
        imminent_days=data.imminent_days,
        cost_visible=data.cost_visible,
        can_approve=can_approve_policies(current_user),
        can_submit=can_submit_policies(current_user),
        notice_vi=data.notice_vi,
        kpis=PolicyBoardKpis(
            stockout_count=counts["STOCKOUT"],
            stockout_critical_count=sum(1 for r in data.rows if r.kind == "RESTOCK" and r.severity == "CRITICAL"),
            surge_count=counts["SURGE"],
            pending_approval_count=pending,
            in_progress_count=running,
            revenue_at_risk_vnd=revenue_at_risk_vnd if data.cost_visible else 0,
            zero_cost_transfer_count=zero_cost_transfer_count,
            zero_cost_capital_saved_vnd=zero_cost_capital_saved_vnd,
            clearance_and_price_count=clearance_and_price_count,
            clearance_salvage_vnd=clearance_salvage_vnd if data.cost_visible else 0,
            executed_recent_count=executed_recent_count,
            executed_protected_vnd=executed_protected_vnd if data.cost_visible else 0,
        ),
        group_counts=counts,
        lane_counts=lane_counts,
        undecided_count=len(here),
        chain_undecided_count=len(undecided),
        total=len(rows),
        hidden_overstock_count=hidden_overstock,
        page=page,
        page_size=page_size,
        cards=cards_for(session, data, rows[start : start + page_size]),
        locations=[
            PolicyBoardLocation(
                location_id=place.public_id,
                location_code=place.code,
                location_name=place.name,
                is_store=place.is_store,
                undecided_count=sum(1 for row in undecided if row.location_id == place.public_id),
                urgent_count=sum(
                    1 for row in undecided if row.location_id == place.public_id and row.severity == "CRITICAL"
                ),
            )
            for place in data.locations
        ],
    )


def find_row(
    data: PolicyData, *, kind: PolicyKind, product_id: str, location_id: str | None
) -> PolicyRow | None:
    return next(
        (
            row
            for row in data.rows
            if row.kind == kind
            and product_id in (row.product_id, row.product_public_id)
            and row.location_id == location_id
        ),
        None,
    )


def get_policy_evidence(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    kind: PolicyKind,
    product_id: str,
    location_id: str | None,
    horizon_days: PolicyHorizonDays = 7,
    service_level: ServiceLevelCode = "SL_90",
) -> PolicyEvidenceResponse:
    """Sales history, forecast against stock, lots and the arithmetic of one card. No AI call."""
    data = load_policy_data(
        session,
        settings=settings,
        current_user=current_user,
        location_id=location_id,
        horizon_days=horizon_days,
        service_level=service_level,
    )
    row = find_row(data, kind=kind, product_id=product_id, location_id=location_id)
    if row is None:
        raise ReplenishmentNotFoundError("Mặt hàng này không còn cần quyết định. Vui lòng tải lại danh sách.")
    card = cards_for(session, data, [row])[0]
    days, method = _evidence_days(session, settings=settings, data=data, row=row, horizon_days=horizon_days)
    line = row.line
    return PolicyEvidenceResponse(
        card=card,
        as_of_sales_date=data.as_of_sales,
        data_classification=data.data_classification,
        minimum_stock_units=row.minimum_stock if row.location_id else None,
        target_stock_units=(
            line.target_stock_level_units
            if (line is not None and line.target_stock_level_units is not None)
            else row.target_stock_units
        ),
        days=days,
        lots=_evidence_lots(session, ns=data.source_namespace, row=row),
        formulas=_formulas(row, data),
        forecast_method_vi=FORECAST_METHOD_VI.get(method or "", None),
        forecast_error_pct=line.forecast_wape_pct if line is not None else None,
        verification_note_vi="Số liệu tính theo công thức từ dữ liệu bán và tồn đã lưu, không do AI sinh ra.",
    )


def _evidence_days(
    session: Session,
    *,
    settings: Settings,
    data: PolicyData,
    row: PolicyRow,
    horizon_days: PolicyHorizonDays,
) -> tuple[list[PolicyEvidenceDay], str | None]:
    try:
        snapshot = pin_active_snapshot(settings)
    except (GoldDatasetNotReadyError, ValueError):
        snapshot = None
    if data.as_of_sales is None or (snapshot is None and not data.live_sales_rows):
        return [], None
    source_path = snapshot.silver_valid_parquet if snapshot is not None else None
    if source_path is None and not data.live_sales_rows:
        return [], None
    start = data.as_of_sales - timedelta(days=HISTORY_DAYS - 1)
    # A chain-wide card may only add up the branches this account can see
    visible = [row.location_id] if row.location_id else [place.public_id for place in data.locations]
    channels = list(
        session.scalars(
            select(OrgChannelLocationMapping.legacy_channel)
            .join(OrgLocation, OrgLocation.id == OrgChannelLocationMapping.location_id)
            .where(
                OrgChannelLocationMapping.source_namespace == data.source_namespace,
                OrgChannelLocationMapping.mapping_status == "VERIFIED",
                OrgLocation.public_id.in_(visible),
            )
        )
    )
    con = duckdb.connect(":memory:")
    try:
        if source_path is not None:
            source = str(source_path)
            columns = {str(c[0]) for c in con.execute("DESCRIBE SELECT * FROM read_parquet(?)", [source]).fetchall()}
            location = "COALESCE(TRIM(CAST(location_id AS VARCHAR)), '')" if "location_id" in columns else "''"
            con.execute(
                f"""
                CREATE TEMP TABLE base_ev AS
                SELECT CAST(order_date AS DATE) AS order_date,
                       TRIM(CAST(order_id AS VARCHAR)) AS order_id,
                       TRIM(CAST(product_id AS VARCHAR)) AS product_id,
                       {location} AS location_id,
                       TRIM(CAST(channel AS VARCHAR)) AS channel,
                       CAST(quantity AS BIGINT) AS quantity
                FROM read_parquet(?)
                """,
                [source],
            )
        else:
            con.execute(
                "CREATE TABLE base_ev (order_date DATE, order_id VARCHAR, product_id VARCHAR,"
                " location_id VARCHAR, channel VARCHAR, quantity BIGINT)"
            )
        if data.live_sales_rows:
            con.execute(
                "CREATE TABLE pg_live_ev (order_date DATE, order_id VARCHAR, product_id VARCHAR, product_name VARCHAR,"
                " category VARCHAR, quantity BIGINT, line_revenue BIGINT, channel VARCHAR, line_cogs BIGINT, location_id VARCHAR)"
            )
            insert_rows(con, "pg_live_ev", list(data.live_sales_rows))
            con.execute(
                """
                CREATE VIEW merged_ev AS
                SELECT order_date, product_id, location_id, channel, quantity FROM base_ev
                UNION ALL
                SELECT p.order_date, TRIM(p.product_id), COALESCE(TRIM(p.location_id), ''), COALESCE(TRIM(p.channel), ''), p.quantity
                FROM pg_live_ev p
                WHERE NOT EXISTS (SELECT 1 FROM base_ev b WHERE b.order_id = p.order_id)
                """
            )
        else:
            con.execute("CREATE VIEW merged_ev AS SELECT order_date, product_id, location_id, channel, quantity FROM base_ev")

        sold = {
            day: int(units)
            for day, units in con.execute(
                """
                SELECT order_date, CAST(SUM(quantity) AS BIGINT) FROM merged_ev
                WHERE product_id = $pid AND order_date >= $start AND order_date <= $last
                  AND (list_contains($locs, location_id)
                       OR (location_id = '' AND list_contains($channels, channel)))
                GROUP BY 1
                """,
                {"pid": row.product_id, "start": start, "last": data.as_of_sales, "locs": visible, "channels": channels},
            ).fetchall()
        }
    finally:
        con.close()
    days = [
        PolicyEvidenceDay(date=start + timedelta(days=i), sold_units=sold.get(start + timedelta(days=i), 0))
        for i in range(HISTORY_DAYS)
    ]
    steps: tuple[float, ...] = ()
    method: str | None = None
    if row.location_id and row.daily_basis == "FORECAST":
        ns = data.source_namespace
        locations = {
            int(loc.id): loc
            for loc in session.scalars(
                select(OrgLocation).where(OrgLocation.source_namespace == ns, OrgLocation.public_id == row.location_id)
            )
        }
        signals = _load_forecast_context(
            session,
            settings=settings,
            source_namespace=ns,
            scope_mode="LOCATION",
            horizon=7 if int(horizon_days) == 1 else horizon_days,
            locations_by_id=locations,
            verified_channels_by_loc_id={loc_id: tuple(sorted(channels)) for loc_id in locations},
            external_product_id=row.product_id,
        )[3]
        signal = next((s for (_, external), s in signals.items() if external == row.product_id and s.ready), None)
        if signal is not None:
            steps, method = signal.step_forecasts[: int(horizon_days)], signal.model_type
    elif row.daily_units:
        steps = tuple(row.daily_units for _ in range(int(horizon_days)))
    left = float(row.sellable)
    for offset, units in enumerate(steps, start=1):
        left = max(0.0, left - units)
        days.append(
            PolicyEvidenceDay(
                date=data.as_of_sales + timedelta(days=offset),
                forecast_units=round(units, 2),
                projected_stock_units=round(left, 1),
            )
        )
    return days, method


def _evidence_lots(session: Session, *, ns: str, row: PolicyRow) -> list[PolicyEvidenceLot]:
    if row.location_id is None:
        return []
    today = business_today_vn()
    return [
        PolicyEvidenceLot(
            lot_code=lot.lot_code,
            remaining_units=int(lot.remaining_quantity),
            expiry_date=lot.expiry_date,
            days_left=(lot.expiry_date - today).days if lot.expiry_date else None,
            status_label_vi=(
                "Hết hạn"
                if lot.expiry_date is not None and lot.expiry_date < today
                else LOT_STATUS_VI.get(lot.status, "Khác")
            ),
        )
        for lot in session.scalars(
            select(InventoryLot)
            .join(OrgLocation, OrgLocation.id == InventoryLot.location_id)
            .join(Product, Product.id == InventoryLot.product_id)
            .where(
                InventoryLot.source_namespace == ns,
                OrgLocation.public_id == row.location_id,
                Product.external_product_id == row.product_id,
                InventoryLot.remaining_quantity > 0,
            )
            .order_by(or_(InventoryLot.expiry_date.is_(None)), InventoryLot.expiry_date, InventoryLot.id)
            .limit(20)
        )
    ]


def _formulas(row: PolicyRow, data: PolicyData) -> list[PolicyFormulaRow]:
    unit, line = row.unit, row.line
    out: list[PolicyFormulaRow] = []
    if row.daily_units:
        if row.daily_basis == "FORECAST":
            source = "Dự báo nhu cầu ML"
        elif row.daily_basis == "BENCHMARK":
            source = (
                "Ước tính chuẩn toàn chuỗi của mặt hàng"
                if row.daily_benchmark_source == "CHAIN_AVG"
                else "Ước tính chu kỳ chuẩn từ ngưỡng tồn tối thiểu ÷ 7 ngày"
            )
        else:
            source = f"Nhịp bán thực tế ({row.sales.recent_days_used} ngày mở bán ÷ {row.sales.recent_days_used})"
        out.append(
            PolicyFormulaRow(
                label_vi="Nhịp bán mỗi ngày", expression_vi=source, value_vi=f"{num(row.daily_units, 2)} {unit}/ngày"
            )
        )
        if row.days_of_cover is not None:
            out.append(
                PolicyFormulaRow(
                    label_vi="Ước đủ bán",
                    expression_vi=f"{num(row.sellable)} ÷ {num(row.daily_units, 2)}",
                    value_vi=f"{num(row.days_of_cover)} ngày",
                )
            )
    if row.fulfillment_plan is not None:
        plan = row.fulfillment_plan
        if plan.mode == "TRANSFER_FROM_CENTRAL":
            val_vi = "Điều chuyển Kho tổng (0 ₫)" if data.cost_visible else f"Chuyển {num(plan.transfer_qty, 0)} {unit}"
        elif plan.mode == "TRANSFER_FROM_PEER_STORE":
            val_vi = "Luân chuyển cơ sở dư (0 ₫)" if data.cost_visible else f"Chuyển {num(plan.peer_transfer_qty, 0)} {unit}"
        elif plan.mode == "HYBRID_TRANSFER_AND_BUY":
            val_vi = (
                f"Chuyển {num(plan.transfer_qty, 0)} · Mua {num(plan.buy_qty, 0)} (−{money(plan.estimated_buy_cost_vnd)})"
                if (data.cost_visible and plan.estimated_buy_cost_vnd is not None)
                else f"Chuyển {num(plan.transfer_qty, 0)} · Mua {num(plan.buy_qty, 0)}"
            )
        else:
            val_vi = (
                f"Nhập {num(plan.buy_qty, 0)} {unit} (−{money(plan.estimated_buy_cost_vnd)})"
                if (data.cost_visible and plan.estimated_buy_cost_vnd is not None)
                else f"Nhập {num(plan.buy_qty, 0)} {unit}"
            )
        out.append(
            PolicyFormulaRow(
                label_vi="Ưu tiên nguồn bù hàng",
                expression_vi=plan.summary_vi,
                value_vi=val_vi,
            )
        )
    if row.kind == "RESTOCK" and line is not None and line.target_stock_level_units is not None:
        z = SERVICE_LEVEL_Z_FACTORS[data.service_level]
        window = line.protection_window_days
        out += [
            PolicyFormulaRow(
                label_vi=f"Đệm an toàn {SERVICE_LEVEL_PCT[data.service_level]}%",
                expression_vi=f"{str(z).replace('.', ',')} × độ lệch ngày × √{window} ngày",
                value_vi=f"{num(line.effective_safety_stock_units or 0)} {unit}",
            ),
            PolicyFormulaRow(
                label_vi="Mức tồn cần có",
                expression_vi=f"nhu cầu {window} ngày + đệm an toàn",
                value_vi=f"{num(line.target_stock_level_units)} {unit}",
            ),
            PolicyFormulaRow(
                label_vi="Lượng thiếu",
                expression_vi=(
                    f"{num(line.target_stock_level_units)} − (bán được {num(row.sellable)} + đang về {num(row.inbound)}"
                    f" + phiếu nháp {num(row.open_drafts)})"
                ),
                value_vi=f"{num(line.raw_shortage_base_qty or 0)} {unit}",
            ),
        ]
    if row.reference_units:
        out.append(
            PolicyFormulaRow(
                label_vi="Lượng thiếu ước tính",
                expression_vi="nhu cầu hoặc ngưỡng tồn − (bán được + đang về)",
                value_vi=f"{num(row.reference_units)} {unit}",
            )
        )
    if "SURGE" in row.groups:
        out.append(
            PolicyFormulaRow(
                label_vi=f"Sức mua {data.horizon_days} ngày",
                expression_vi=f"{num(row.sales.current_units)} so với kỳ trước {num(row.sales.previous_units)} {unit}",
                value_vi=f"+{num(row.surge_pct)}%" if row.surge_pct is not None else "Mới phát sinh",
            )
        )
    if row.suggested_minimum:
        out.append(
            PolicyFormulaRow(
                label_vi="Ngưỡng tồn cao điểm",
                expression_vi="nhu cầu trong kỳ + thời gian giao + đệm an toàn 95%",
                value_vi=f"{num(row.suggested_minimum)} {unit}",
            )
        )
    if row.margin_pct is not None and data.cost_visible:
        out.append(
            PolicyFormulaRow(
                label_vi="Biên gộp 30 ngày", expression_vi="(doanh thu − giá vốn) ÷ doanh thu", value_vi=f"{num(row.margin_pct)}%"
            )
        )
    if row.suggested_price and data.cost_visible:
        out.append(
            PolicyFormulaRow(
                label_vi="Giá bán tối thiểu nên giữ",
                expression_vi=f"giá vốn bình quân ÷ (1 − {num(TARGET_MARGIN_PCT)}%), làm tròn lên 500 ₫",
                value_vi=money(row.suggested_price),
            )
        )
    if row.discount_pct and data.cost_visible:
        out.append(
            PolicyFormulaRow(
                label_vi="Mức ưu đãi gợi ý",
                expression_vi=(
                    "toàn bộ biên lãi niêm yết, làm tròn xuống 5%"
                    if row.near_expiry_units
                    else "một nửa biên lãi niêm yết, làm tròn xuống 5%"
                ),
                value_vi=f"đến {row.discount_pct}%",
            )
        )
    return out
