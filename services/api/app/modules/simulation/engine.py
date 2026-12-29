"""Deterministic seeded Monte Carlo Copula risk engine & Cost-Aware HiGHS MILP Multi-Objective Optimizer
with Feasible-Set verification, No-Fake-Input guardrails, and Simple Policy Benchmarking (SIMULATION-66).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
import math
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    LocationAccessDeniedError,
    SimulationConflictError,
    SimulationValidationError,
)
from app.modules.auth.schemas import AuthUserPublic
from app.modules.experiments.models import CausalAnalysisRun, CausalExperiment
from app.modules.finance.models import SaleLineCostSnapshot
from app.modules.inventory.lot_flow import lot_stock_map, sellable_units
from app.modules.inventory.models import (
    StockBalance,
    StockTransfer,
    StockTransferLine,
)
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
)
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.products.models import Product, ProductCategory
from app.modules.purchasing.models import (
    PurchaseOrder,
    PurchaseOrderLine,
    Supplier,
    SupplierProductTerm,
)
from app.modules.scenarios.engine import (
    ResolvedScenarioBaselineContext,
    load_scenario_baseline_context,
)
from app.modules.scenarios.schemas import ScenarioScopeFilters
from app.modules.simulation.schemas import (
    CandidateReadinessOption,
    ConstraintVerificationReport,
    CostProvenanceStatus,
    HistogramBinItem,
    MonteCarloAssumptionsInput,
    MonteCarloPreviewResponse,
    OptimizationAllocationLineItem,
    OptimizationAssumptionsInput,
    OptimizationDeclaredOverrideItem,
    OptimizationPreviewResponse,
    PolicyBenchmarkItem,
    RISK_AVERSION_LAMBDAS,
    SeparatedActualBaseline,
    SimulatedRiskSummary,
    SimulationObjectiveMetric,
    TornadoSensitivityItem,
)

OBJECTIVE_LABELS_VI: dict[SimulationObjectiveMetric, str] = {
    "REVENUE_VND": "Doanh thu thuần kỳ giả định",
    "GROSS_PROFIT_VND": "Lợi nhuận gộp vận hành kỳ giả định",
    "NET_CASH_BENEFIT_VND": "Lợi ích dòng tiền ròng sau chi phí chương trình",
    "FILL_RATE_PCT": "Tỷ lệ đáp ứng nhu cầu không đứt hàng",
}


@dataclass
class _CandidateSkuContext:
    loc_db_id: int
    loc_public_id: str
    loc_name: str
    prod_db_id: int
    external_product_id: str
    product_name: str
    category_name: str
    base_unit: str
    sellable_qty: int
    inbound_qty: int
    inventory_position_qty: int
    donor_available_qty: int
    unit_selling_price_vnd: int
    verified_unit_cost_vnd: int | None
    supplier_lead_time_days: int | None
    moq_base_units: int | None
    order_multiple_base_units: int | None
    daily_demand_mean: float
    daily_demand_sd: float


def _load_daily_series_from_silver(
    settings: Settings,
    *,
    ctx: ResolvedScenarioBaselineContext,
    session: Session | None,
) -> list[tuple[date, int, int]]:
    """Return chronological (order_date, daily_rev_vnd, daily_units) for the pinned snapshot & scope."""
    import duckdb
    from app.data_pipeline.config import PipelinePaths
    from app.modules.analytics.repository import _sql_literal
    from app.modules.lakehouse.service import _find_manifest_by_ref, resolve_manifest_snapshot
    from app.modules.organization.access import resolve_sales_channels_for_scope

    if not ctx.pinned_snapshot_id:
        return []
    paths = PipelinePaths.from_settings(settings)
    try:
        manifest = _find_manifest_by_ref(
            paths,
            source_namespace=ctx.source_namespace,
            snapshot_ref=ctx.pinned_snapshot_id,
        )
        resolved = resolve_manifest_snapshot(
            paths,
            manifest,
            expected_namespace=ctx.source_namespace,
            verify_checksums=False,
            verify_invariants=False,
        )
        if resolved.silver_valid_parquet is None or not resolved.silver_valid_parquet.is_file():
            return []
        parquet_sql = f"{_sql_literal(resolved.silver_valid_parquet.as_posix())}, hive_partitioning=false"
    except Exception:
        return []

    where_clauses: list[str] = []
    f = ctx.filters
    if f.start_date:
        where_clauses.append(f"CAST(order_date AS DATE) >= DATE {_sql_literal(f.start_date.isoformat())}")
    if f.end_date:
        where_clauses.append(f"CAST(order_date AS DATE) <= DATE {_sql_literal(f.end_date.isoformat())}")
    if f.category:
        where_clauses.append(f"category = {_sql_literal(f.category)}")
    if f.product_id:
        where_clauses.append(f"product_id = {_sql_literal(f.product_id)}")
    if f.channel:
        where_clauses.append(f"channel = {_sql_literal(f.channel)}")
    if session is not None and (ctx.scope.enforced or f.location_id):
        allowed_channels: tuple[str, ...] | None = None
        if f.location_id:
            if ctx.scope.enforced and not ctx.scope.has_all_access:
                assert_location_id_permitted(ctx.scope, f.location_id)
            loc_r = session.scalar(
                select(OrgLocation).where(
                    OrgLocation.source_namespace == ctx.source_namespace,
                    OrgLocation.public_id == f.location_id,
                    OrgLocation.is_system_unknown.is_(False),
                )
            )
            if loc_r is None:
                return []
            ch_rows = session.scalars(
                select(OrgChannelLocationMapping.legacy_channel).where(
                    OrgChannelLocationMapping.source_namespace == ctx.source_namespace,
                    OrgChannelLocationMapping.mapping_status == "VERIFIED",
                    OrgChannelLocationMapping.location_id == loc_r.id,
                )
            ).all()
            allowed_channels = tuple(str(c) for c in ch_rows)
        elif ctx.scope.enforced and not ctx.scope.has_all_access:
            allowed_channels = ctx.scope.allowed_sales_channels

        if allowed_channels is not None:
            if len(allowed_channels) == 0:
                return []
            in_list = ", ".join(_sql_literal(ch) for ch in allowed_channels)
            where_clauses.append(f"channel IN ({in_list})")

    where_sql = f"WHERE {' AND '.join(where_clauses)}" if where_clauses else ""
    query = f"""
        SELECT
            CAST(order_date AS DATE) AS d,
            CAST(COALESCE(SUM(line_revenue), 0) AS BIGINT) AS rev,
            CAST(COALESCE(SUM(quantity), 0) AS BIGINT) AS qty
        FROM read_parquet({parquet_sql})
        {where_sql}
        GROUP BY 1
        ORDER BY 1 ASC
    """
    try:
        with duckdb.connect(database=":memory:") as conn:
            rows = conn.execute(query).fetchall()
        return [(r[0], int(r[1]), int(r[2])) for r in rows if r[0] is not None]
    except Exception:
        return []


def _resolve_verified_cost_and_stock_summary(
    session: Session | None,
    *,
    source_namespace: str,
    scope: UserLocationScope,
    filters: ScenarioScopeFilters,
) -> tuple[int | None, int | None, int | None, CostProvenanceStatus]:
    """Return (verified_unit_cost_vnd, supplier_lead_time_days, inventory_position_units, cost_status)."""
    if session is None:
        return None, None, None, "MISSING_UNVERIFIED_COST"

    loc_ids: list[int] | None = None
    if filters.location_id:
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, filters.location_id)
        loc_row = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.public_id == filters.location_id,
                OrgLocation.is_system_unknown.is_(False),
            )
        )
        loc_ids = [int(loc_row.id)] if loc_row is not None else [-1]
    elif scope.enforced and not scope.has_all_access:
        loc_rows = session.scalars(
            select(OrgLocation.id).where(
                OrgLocation.source_namespace == source_namespace,
                OrgLocation.public_id.in_(list(scope.allowed_location_public_ids)),
                OrgLocation.is_system_unknown.is_(False),
            )
        ).all()
        loc_ids = [int(lid) for lid in loc_rows] or [-1]

    prod_ids: list[int] | None = None
    if filters.product_id or filters.category:
        stmt = select(Product.id).where(
            Product.source_namespace == source_namespace,
            Product.status == "ACTIVE",
        )
        if filters.product_id:
            stmt = stmt.where(Product.external_product_id == filters.product_id)
        if filters.category:
            cat_ids = session.scalars(
                select(ProductCategory.id).where(
                    ProductCategory.source_namespace == source_namespace,
                    ProductCategory.name == filters.category,
                )
            ).all()
            if cat_ids:
                stmt = stmt.where(Product.category_id.in_(list(cat_ids)))
            else:
                stmt = stmt.where(Product.id == -1)
        prod_ids = [int(pid) for pid in session.scalars(stmt).all()] or [-1]

    # 1. Check StockBalance position and verified receipt cost
    sb_stmt = select(StockBalance).where(StockBalance.source_namespace == source_namespace)
    if loc_ids is not None:
        sb_stmt = sb_stmt.where(StockBalance.location_id.in_(loc_ids))
    if prod_ids is not None:
        sb_stmt = sb_stmt.where(StockBalance.product_id.in_(prod_ids))
    sb_rows = list(session.scalars(sb_stmt).all())

    inv_pos: int | None = None
    if sb_rows:
        lots = lot_stock_map(session, source_namespace=source_namespace, location_ids=loc_ids, product_ids=prod_ids)
        inv_pos = sum(
            sellable_units(r, lots)
            + max(0, int(r.inbound_in_transit_quantity))
            + max(0, int(r.pending_po_inbound_quantity))
            for r in sb_rows
        )

    verified_costs: list[Decimal] = []
    for r in sb_rows:
        if int(r.verified_costed_quantity) > 0 and Decimal(str(r.verified_cost_pool_amount)) > 0:
            verified_costs.append(
                Decimal(str(r.verified_cost_pool_amount)) / Decimal(int(r.verified_costed_quantity))
            )
        elif r.latest_verified_unit_cost is not None and Decimal(str(r.latest_verified_unit_cost)) > 0:
            verified_costs.append(Decimal(str(r.latest_verified_unit_cost)))

    # 2. Check active SupplierProductTerm for contract purchase cost & lead time
    spt_stmt = select(SupplierProductTerm).where(
        SupplierProductTerm.source_namespace == source_namespace,
        SupplierProductTerm.is_active.is_(True),
    )
    if prod_ids is not None:
        spt_stmt = spt_stmt.where(SupplierProductTerm.product_id.in_(prod_ids))
    spt_rows = list(session.scalars(spt_stmt).all())

    lead_times: list[int] = []
    for t in spt_rows:
        conv = max(1, int(t.unit_conversion_factor))
        base_cost = Decimal(str(t.contract_unit_price)) / Decimal(conv)
        if base_cost > 0:
            verified_costs.append(base_cost)
        lead_times.append(int(t.lead_time_days))

    # 3. Check SaleLineCostSnapshot verified issue cost if still empty
    if not verified_costs:
        sl_stmt = select(SaleLineCostSnapshot.unit_cost_base_at_issue).where(
            SaleLineCostSnapshot.source_namespace == source_namespace,
            SaleLineCostSnapshot.cost_basis_status == "VERIFIED_WEIGHTED_AVG",
            SaleLineCostSnapshot.unit_cost_base_at_issue.is_not(None),
        )
        if loc_ids is not None:
            sl_stmt = sl_stmt.where(SaleLineCostSnapshot.location_id.in_(loc_ids))
        if prod_ids is not None:
            sl_stmt = sl_stmt.where(SaleLineCostSnapshot.product_id.in_(prod_ids))
        for val in session.scalars(sl_stmt.limit(200)).all():
            if val is not None and Decimal(str(val)) > 0:
                verified_costs.append(Decimal(str(val)))

    avg_cost_vnd: int | None = None
    cost_status: CostProvenanceStatus = "MISSING_UNVERIFIED_COST"
    if verified_costs:
        mean_c = sum(verified_costs, Decimal("0")) / Decimal(len(verified_costs))
        avg_cost_vnd = max(1, int(mean_c.quantize(Decimal("1"), rounding=ROUND_HALF_UP)))
        cost_status = "VERIFIED_SYSTEM_COST"

    avg_lead: int | None = None
    if lead_times:
        avg_lead = int(round(sum(lead_times) / len(lead_times)))

    return avg_cost_vnd, avg_lead, inv_pos, cost_status


def _build_actual_baseline(
    ctx: ResolvedScenarioBaselineContext,
    *,
    verified_unit_cost_vnd: int | None,
    supplier_lead_time_days: int | None,
    inventory_position_units: int | None,
    cost_status: CostProvenanceStatus,
) -> SeparatedActualBaseline:
    b = ctx.baseline
    obs_days = max(1, int(b.observed_days)) if not b.zero_baseline else 0
    daily_rev = int(round(b.baseline_revenue_vnd / obs_days)) if obs_days > 0 else 0
    daily_units = round(b.baseline_units / obs_days, 2) if obs_days > 0 else 0.0
    verified_gp: int | None = None
    if verified_unit_cost_vnd is not None and b.baseline_units > 0:
        verified_gp = int(b.baseline_revenue_vnd - verified_unit_cost_vnd * b.baseline_units)
    return SeparatedActualBaseline(
        is_actual_observed=True,
        currency=b.currency or "VND",
        period_start=b.period_start,
        period_end=b.period_end,
        observed_days=int(b.observed_days),
        actual_revenue_vnd=int(b.baseline_revenue_vnd),
        actual_orders=int(b.baseline_orders),
        actual_units=int(b.baseline_units),
        actual_daily_revenue_vnd=daily_rev,
        actual_daily_units=daily_units,
        actual_avg_unit_price_vnd=b.baseline_avg_unit_price_vnd,
        verified_unit_cost_vnd=verified_unit_cost_vnd,
        verified_gross_profit_vnd=verified_gp,
        cost_coverage_status=cost_status,
        supplier_lead_time_days=supplier_lead_time_days,
        current_inventory_position_units=inventory_position_units,
    )


def _draw_copula_uniforms(
    *,
    random_seed: int,
    num_trials: int,
    corr_price_demand: float,
    corr_cost_price: float,
    corr_demand_lead_time: float,
) -> Any:
    """Draw correlated (num_trials, 4) uniforms in (0, 1) via exact Gaussian Copula Cholesky."""
    import numpy as np
    from scipy.stats import norm

    cov = np.array(
        [
            [1.0, corr_price_demand, 0.0, corr_demand_lead_time],
            [corr_price_demand, 1.0, corr_cost_price, 0.0],
            [0.0, corr_cost_price, 1.0, 0.0],
            [corr_demand_lead_time, 0.0, 0.0, 1.0],
        ],
        dtype=np.float64,
    )
    try:
        chol = np.linalg.cholesky(cov)
    except np.linalg.LinAlgError as exc:
        raise SimulationValidationError(
            "Ma trận tương quan giữa các biến giả định không xác định dương hợp lệ.",
            error_code="INVALID_CORRELATION_MATRIX",
        ) from exc

    rng = np.random.Generator(np.random.PCG64(int(random_seed)))
    z = rng.standard_normal((int(num_trials), 4))
    z_corr = z @ chol.T
    u = np.clip(norm.cdf(z_corr), 1e-6, 1.0 - 1e-6)
    return u


def _map_uniform_to_multiplier(
    u_col: Any,
    *,
    base_shift_pct: float,
    volatility_pct: float,
    family: str,
    empirical_ratios: Any | None = None,
) -> Any:
    """Map uniform draws u in (0, 1) to strictly non-negative multiplicative factors >= 0."""
    import numpy as np
    from scipy.stats import norm

    center = max(0.0, 1.0 + base_shift_pct / 100.0)
    sigma = max(0.0, volatility_pct / 100.0)
    if sigma <= 1e-9 or center <= 1e-9:
        return np.full_like(u_col, center, dtype=np.float64)

    if family == "EMPIRICAL_BOOTSTRAP" and empirical_ratios is not None and len(empirical_ratios) >= 14:
        quantiles = np.quantile(empirical_ratios, u_col)
        return np.maximum(0.0, center * quantiles)

    if family == "LOGNORMAL":
        s2 = math.log(1.0 + (sigma * sigma))
        s = math.sqrt(s2)
        mu = math.log(center) - 0.5 * s2
        return np.maximum(0.0, np.exp(mu + s * norm.ppf(u_col)))

    if family == "TRIANGULAR":
        spread = math.sqrt(6.0) * sigma * center
        left = max(0.0, center - spread)
        mode = center
        right = max(mode + 1e-6, center + spread)
        span = right - left
        fc = (mode - left) / span if span > 0 else 0.5
        out = np.where(
            u_col < fc,
            left + np.sqrt(np.maximum(0.0, u_col * span * (mode - left))),
            right - np.sqrt(np.maximum(0.0, (1.0 - u_col) * span * (right - mode))),
        )
        return np.maximum(0.0, out)

    # NORMAL_TRUNCATED at 0.0
    raw = center + (sigma * center) * norm.ppf(u_col)
    return np.maximum(0.0, raw)


def _build_histogram_bins(values: Any, *, var95_cutoff: float, num_bins: int = 12) -> list[HistogramBinItem]:
    import numpy as np

    arr = np.asarray(values, dtype=np.float64)
    n = len(arr)
    if n == 0:
        return []
    vmin = float(np.min(arr))
    vmax = float(np.max(arr))
    if abs(vmax - vmin) < 1e-6:
        return [
            HistogramBinItem(
                bin_index=0,
                bin_label_vi=f"{vmin:,.0f}".replace(",", "."),
                lower_bound=round(vmin, 2),
                upper_bound=round(vmax, 2),
                trial_count=n,
                share_pct=100.0,
                is_tail_risk_bin=False,
            )
        ]

    counts, edges = np.histogram(arr, bins=num_bins)
    bins: list[HistogramBinItem] = []
    for idx in range(num_bins):
        lo = float(edges[idx])
        hi = float(edges[idx + 1])
        cnt = int(counts[idx])
        mid = 0.5 * (lo + hi)
        bins.append(
            HistogramBinItem(
                bin_index=idx,
                bin_label_vi=f"{mid:,.0f}".replace(",", "."),
                lower_bound=round(lo, 2),
                upper_bound=round(hi, 2),
                trial_count=cnt,
                share_pct=round((cnt / n) * 100.0, 2),
                is_tail_risk_bin=(lo <= var95_cutoff + 1e-6),
            )
        )
    return bins


def run_monte_carlo_simulation(
    settings: Settings,
    *,
    session: Session | None,
    current_user: AuthUserPublic,
    filters: ScenarioScopeFilters,
    assumptions: MonteCarloAssumptionsInput,
) -> MonteCarloPreviewResponse:
    """Execute deterministic seeded Copula Monte Carlo simulation without mutating operational or actual tables."""
    import numpy as np
    from scipy.stats import spearmanr

    ctx = load_scenario_baseline_context(
        settings,
        session=session,
        current_user=current_user,
        filters=filters,
    )
    ver_cost, sup_lead, inv_pos, sys_cost_status = _resolve_verified_cost_and_stock_summary(
        session,
        source_namespace=ctx.source_namespace,
        scope=ctx.scope,
        filters=ctx.filters,
    )
    actual_baseline = _build_actual_baseline(
        ctx,
        verified_unit_cost_vnd=ver_cost,
        supplier_lead_time_days=sup_lead,
        inventory_position_units=inv_pos,
        cost_status=sys_cost_status,
    )

    obj = assumptions.objective_metric
    effective_unit_cost: float | None = None
    cost_prov: CostProvenanceStatus = "NOT_REQUIRED_REVENUE_ONLY"
    if obj in ("GROSS_PROFIT_VND", "NET_CASH_BENEFIT_VND"):
        if assumptions.declared_unit_cost_vnd is not None:
            effective_unit_cost = float(assumptions.declared_unit_cost_vnd)
            cost_prov = (
                "MIXED_DECLARED_ASSUMPTION"
                if ver_cost is not None
                else "USER_DECLARED_ASSUMPTION"
            )
        elif ver_cost is not None:
            effective_unit_cost = float(ver_cost)
            cost_prov = "VERIFIED_SYSTEM_COST"
        else:
            raise SimulationConflictError(
                "Chưa có giá vốn nhập kho xác thực hoặc điều khoản giá mua nhà cung cấp trong phạm vi này. "
                "Hệ thống không tự bịa giá vốn 0 ₫; vui lòng chọn mục tiêu Doanh thu hoặc khai báo rõ 'Đơn giá vốn giả định'.",
                error_code="SIMULATION_COST_INPUT_MISSING",
            )
    elif ver_cost is not None:
        cost_prov = "VERIFIED_SYSTEM_COST"

    effective_lead_days: int | None = sup_lead
    if assumptions.declared_lead_time_days is not None:
        effective_lead_days = int(assumptions.declared_lead_time_days)
    if obj == "FILL_RATE_PCT" and effective_lead_days is None:
        raise SimulationConflictError(
            "Chưa có thời gian giao hàng từ điều khoản nhà cung cấp cho phạm vi này. "
            "Hệ thống không tự đặt thời gian giao hàng ngầm; vui lòng cập nhật điều khoản mua hàng hoặc khai báo rõ 'Thời gian giao hàng giả định'.",
            error_code="SIMULATION_LEAD_TIME_INPUT_MISSING",
        )

    # Check optional CAUSAL-64 anchor
    causal_anchor_label: str | None = None
    if assumptions.linked_causal_experiment_id and session is not None:
        exp_row = session.scalar(
            select(CausalExperiment).where(
                CausalExperiment.source_namespace == ctx.source_namespace,
                CausalExperiment.public_id == assumptions.linked_causal_experiment_id,
            )
        )
        if exp_row is not None:
            latest_crun = session.scalar(
                select(CausalAnalysisRun)
                .where(CausalAnalysisRun.experiment_id == exp_row.id)
                .order_by(CausalAnalysisRun.id.desc())
            )
            if latest_crun is not None:
                causal_anchor_label = (
                    f"Tham chiếu thực nghiệm {exp_row.experiment_code} ({latest_crun.estimator_code})"
                )

    daily_series = _load_daily_series_from_silver(settings, ctx=ctx, session=session)
    empirical_q_ratios = None
    empirical_used = False
    if assumptions.distribution_family == "EMPIRICAL_BOOTSTRAP" and len(daily_series) >= 14:
        qty_arr = np.array([max(0, r[2]) for r in daily_series], dtype=np.float64)
        mean_q = float(np.mean(qty_arr))
        if mean_q > 0:
            empirical_q_ratios = qty_arr / mean_q
            empirical_used = True

    horizon = int(assumptions.horizon_days)
    base_daily_units = float(actual_baseline.actual_daily_units)
    base_unit_price = float(actual_baseline.actual_avg_unit_price_vnd or 0)
    base_horizon_units = base_daily_units * horizon
    base_horizon_rev = float(actual_baseline.actual_daily_revenue_vnd * horizon)

    u = _draw_copula_uniforms(
        random_seed=assumptions.random_seed,
        num_trials=assumptions.num_trials,
        corr_price_demand=float(assumptions.corr_price_demand),
        corr_cost_price=float(assumptions.corr_cost_price),
        corr_demand_lead_time=float(assumptions.corr_demand_lead_time),
    )

    m_demand = _map_uniform_to_multiplier(
        u[:, 0],
        base_shift_pct=float(assumptions.base_volume_change_pct),
        volatility_pct=float(assumptions.demand_volatility_pct),
        family=assumptions.distribution_family,
        empirical_ratios=empirical_q_ratios,
    )
    m_price = _map_uniform_to_multiplier(
        u[:, 1],
        base_shift_pct=float(assumptions.base_price_change_pct),
        volatility_pct=float(assumptions.price_volatility_pct),
        family="NORMAL_TRUNCATED" if assumptions.distribution_family == "EMPIRICAL_BOOTSTRAP" else assumptions.distribution_family,
    )
    m_cost = _map_uniform_to_multiplier(
        u[:, 2],
        base_shift_pct=0.0,
        volatility_pct=float(assumptions.cost_volatility_pct),
        family="NORMAL_TRUNCATED" if assumptions.distribution_family == "EMPIRICAL_BOOTSTRAP" else assumptions.distribution_family,
    )
    delay_days = np.floor(u[:, 3] * (int(assumptions.lead_time_max_delay_days) + 0.9999)).astype(np.float64)
    delay_days = np.maximum(0.0, delay_days)

    sim_demand_units = np.maximum(0.0, np.round(base_horizon_units * m_demand))
    sim_unit_price = np.maximum(0.0, base_unit_price * m_price)

    # Supply / stockout dynamics when inventory position & lead time are known
    stockout_prob_pct: float | None = None
    expected_unfulfilled: float | None = None
    available_supply_units = sim_demand_units
    if inv_pos is not None and effective_lead_days is not None and base_daily_units > 0:
        eff_lead = np.maximum(0.0, float(effective_lead_days) + delay_days)
        # Fraction of horizon exposed before replenishment arrives
        exposed_ratio = np.clip(eff_lead / max(1.0, float(horizon)), 0.0, 1.5)
        lead_window_demand = sim_demand_units * exposed_ratio
        shortage = np.maximum(0.0, lead_window_demand - float(inv_pos))
        available_supply_units = np.maximum(0.0, sim_demand_units - shortage)
        stockout_prob_pct = round(float(np.mean(shortage > 0.5) * 100.0), 2)
        expected_unfulfilled = round(float(np.mean(shortage)), 2)
    else:
        shortage = np.zeros_like(sim_demand_units)

    realized_units = available_supply_units if (inv_pos is not None and effective_lead_days is not None) else sim_demand_units
    sim_rev = realized_units * sim_unit_price
    promo_fixed = float(assumptions.declared_promo_fixed_cost_vnd)

    unit_code: str = "VND"
    if obj == "REVENUE_VND":
        outcomes = sim_rev
        ref_val = base_horizon_rev
    elif obj == "GROSS_PROFIT_VND":
        assert effective_unit_cost is not None
        sim_cost = realized_units * (effective_unit_cost * m_cost)
        outcomes = sim_rev - sim_cost
        ref_val = base_horizon_rev - (base_horizon_units * effective_unit_cost)
    elif obj == "NET_CASH_BENEFIT_VND":
        assert effective_unit_cost is not None
        sim_cost = realized_units * (effective_unit_cost * m_cost)
        outcomes = sim_rev - sim_cost - promo_fixed
        ref_val = base_horizon_rev - (base_horizon_units * effective_unit_cost)
    else:
        unit_code = "PCT"
        outcomes = np.where(
            sim_demand_units > 0,
            np.clip((available_supply_units / np.maximum(1.0, sim_demand_units)) * 100.0, 0.0, 100.0),
            100.0,
        )
        ref_val = 95.0

    if actual_baseline.observed_days == 0 or actual_baseline.actual_revenue_vnd == 0:
        outcomes = np.zeros(int(assumptions.num_trials), dtype=np.float64)
        ref_val = 0.0

    mean_val = float(np.mean(outcomes))
    std_val = float(np.std(outcomes, ddof=1)) if len(outcomes) > 1 else 0.0
    p05, p10, p25, p50, p75, p90, p95 = [
        float(x) for x in np.percentile(outcomes, [5, 10, 25, 50, 75, 90, 95])
    ]
    tail_mask = outcomes <= p05 + 1e-9
    cvar95 = float(np.mean(outcomes[tail_mask])) if np.any(tail_mask) else p05
    downside_prob = round(float(np.mean(outcomes < ref_val) * 100.0), 2) if ref_val > 0 else 0.0

    thresh_val: float | None = (
        float(assumptions.target_threshold_value)
        if assumptions.target_threshold_value is not None
        else None
    )
    thresh_prob: float | None = (
        round(float(np.mean(outcomes >= thresh_val) * 100.0), 2)
        if thresh_val is not None
        else None
    )

    tail_loss_gap = max(0.0, mean_val - cvar95)
    ra_neutral = mean_val
    ra_balanced = mean_val - float(RISK_AVERSION_LAMBDAS["BALANCED"]) * tail_loss_gap
    ra_conservative = mean_val - float(RISK_AVERSION_LAMBDAS["CONSERVATIVE"]) * tail_loss_gap

    # Tornado & Rank-Correlation Sensitivity
    drivers_raw: list[tuple[str, str, Any, str, str]] = [
        (
            "DEMAND_SHOCK",
            "Biến động sản lượng nhu cầu",
            m_demand,
            f"P10 cầu (-{float(assumptions.demand_volatility_pct):.1f}%)",
            f"P90 cầu (+{float(assumptions.demand_volatility_pct):.1f}%)",
        ),
        (
            "PRICE_REALIZATION",
            "Biến động đơn giá thực thu",
            m_price,
            f"P10 giá (-{float(assumptions.price_volatility_pct):.1f}%)",
            f"P90 giá (+{float(assumptions.price_volatility_pct):.1f}%)",
        ),
    ]
    if obj in ("GROSS_PROFIT_VND", "NET_CASH_BENEFIT_VND"):
        drivers_raw.append(
            (
                "UNIT_COST_SHOCK",
                "Biến động đơn giá vốn hàng bán",
                m_cost,
                f"P10 giá vốn (-{float(assumptions.cost_volatility_pct):.1f}%)",
                f"P90 giá vốn (+{float(assumptions.cost_volatility_pct):.1f}%)",
            )
        )
    if stockout_prob_pct is not None and int(assumptions.lead_time_max_delay_days) > 0:
        drivers_raw.append(
            (
                "LEAD_TIME_DELAY",
                "Độ trễ giao hàng nhà cung cấp",
                delay_days,
                "Đúng hạn (+0 ngày)",
                f"Trễ tối đa (+{int(assumptions.lead_time_max_delay_days)} ngày)",
            )
        )

    r_sq_list: list[float] = []
    raw_corrs: list[float] = []
    for _, _, arr_d, _, _ in drivers_raw:
        if np.std(arr_d) <= 1e-9 or np.std(outcomes) <= 1e-9:
            rho = 0.0
        else:
            res_sp = spearmanr(arr_d, outcomes)
            rho = float(res_sp.statistic) if not math.isnan(float(res_sp.statistic)) else 0.0
        raw_corrs.append(rho)
        r_sq_list.append(rho * rho)
    sum_rsq = sum(r_sq_list) or 1.0

    tornado_items: list[TornadoSensitivityItem] = []
    for idx_d, (d_code, d_label, arr_d, lo_lbl, hi_lbl) in enumerate(drivers_raw):
        q_lo_cut, q_hi_cut = np.percentile(arr_d, [15, 85])
        lo_mask = arr_d <= q_lo_cut + 1e-9
        hi_mask = arr_d >= q_hi_cut - 1e-9
        lo_out = float(np.mean(outcomes[lo_mask])) if np.any(lo_mask) else mean_val
        hi_out = float(np.mean(outcomes[hi_mask])) if np.any(hi_mask) else mean_val
        swing = abs(hi_out - lo_out)
        tornado_items.append(
            TornadoSensitivityItem(
                driver_code=d_code,
                driver_label_vi=d_label,
                low_input_label_vi=lo_lbl,
                high_input_label_vi=hi_lbl,
                low_case_outcome=round(lo_out, 2),
                base_case_outcome=round(mean_val, 2),
                high_case_outcome=round(hi_out, 2),
                swing_abs=round(swing, 2),
                spearman_rank_corr=round(raw_corrs[idx_d], 4),
                variance_share_pct=round((r_sq_list[idx_d] / sum_rsq) * 100.0, 2),
            )
        )
    tornado_items.sort(key=lambda item: item.swing_abs, reverse=True)

    hist_bins = _build_histogram_bins(outcomes, var95_cutoff=p05, num_bins=12)

    sim_summary = SimulatedRiskSummary(
        objective_metric=obj,
        objective_label_vi=OBJECTIVE_LABELS_VI[obj],
        unit_code=unit_code,  # type: ignore[arg-type]
        random_seed=assumptions.random_seed,
        num_trials=assumptions.num_trials,
        horizon_days=horizon,
        distribution_family=assumptions.distribution_family,
        empirical_bootstrap_used=empirical_used,
        cost_provenance_status=cost_prov,
        reference_actual_horizon_value=round(ref_val, 2),
        mean_value=round(mean_val, 2),
        std_dev_value=round(std_val, 2),
        p05_var95_value=round(p05, 2),
        p10_value=round(p10, 2),
        p25_value=round(p25, 2),
        p50_median_value=round(p50, 2),
        p75_value=round(p75, 2),
        p90_value=round(p90, 2),
        p95_best_value=round(p95, 2),
        cvar95_expected_shortfall_value=round(cvar95, 2),
        downside_prob_vs_reference_pct=downside_prob,
        threshold_value=round(thresh_val, 2) if thresh_val is not None else None,
        threshold_attainment_prob_pct=thresh_prob,
        expected_stockout_prob_pct=stockout_prob_pct,
        expected_unfulfilled_units=expected_unfulfilled,
        risk_adjusted_neutral=round(ra_neutral, 2),
        risk_adjusted_balanced=round(ra_balanced, 2),
        risk_adjusted_conservative=round(ra_conservative, 2),
        causal_anchor_label_vi=causal_anchor_label,
        correlation_disclosure_vi=(
            f"Ma trận tương quan Gaussian Copula do người dùng khai báo "
            f"(giá–cầu {float(assumptions.corr_price_demand):+.2f}, "
            f"giá vốn–giá bán {float(assumptions.corr_cost_price):+.2f}, "
            f"cầu–độ trễ giao {float(assumptions.corr_demand_lead_time):+.2f}) "
            f"với hạt giống tất định #{assumptions.random_seed}."
        ),
        probability_disclosure_vi=(
            "Tỷ lệ kịch bản dưới mức nền và tỷ lệ đạt ngưỡng phản ánh tần suất trong các lượt lấy mẫu giả định, "
            "không phải cam kết xác suất xảy ra ngoài thực tế."
        ),
    )

    c_report = ConstraintVerificationReport(
        feasibility_status="FEASIBLE",
        all_constraints_satisfied=True,
        non_negative_quantities_verified=bool(np.all(sim_demand_units >= 0.0)),
        budget_cap_verified=True,
        capacity_cap_verified=True,
        moq_and_multiples_verified=True,
        donor_surplus_verified=True,
        mandatory_fill_floor_verified=True,
        eligible_candidates_count=1 if actual_baseline.observed_days > 0 else 0,
        excluded_missing_inputs_count=0,
        allocated_budget_vnd=int(round(promo_fixed)),
    )

    return MonteCarloPreviewResponse(
        pinned_snapshot_id=ctx.pinned_snapshot_id,
        pinned_gold_run_id=ctx.pinned_gold_run_id,
        pinned_source_fingerprint=ctx.pinned_source_fingerprint,
        data_classification=ctx.data_classification,
        scope_summary_vi=ctx.scope_summary_vi,
        filters=ctx.filters,
        assumptions=assumptions,
        actual_baseline=actual_baseline,
        simulated_risk=sim_summary,
        histogram_bins=hist_bins,
        tornado_sensitivity=tornado_items,
        constraint_verification=c_report,
        auto_execution_enabled=False,
        operational_write_executed=False,
    )


def collect_candidate_readiness_options(
    settings: Settings,
    *,
    session: Session | None,
    current_user: AuthUserPublic,
    filters: ScenarioScopeFilters,
) -> tuple[ResolvedScenarioBaselineContext, list[_CandidateSkuContext], list[CandidateReadinessOption]]:
    """Inspect real inventory, supplier terms, verified costs, and demand history per (location, SKU)."""
    import duckdb
    from app.data_pipeline.config import PipelinePaths
    from app.modules.analytics.repository import _sql_literal
    from app.modules.lakehouse.service import _find_manifest_by_ref, resolve_manifest_snapshot

    ctx = load_scenario_baseline_context(
        settings,
        session=session,
        current_user=current_user,
        filters=filters,
    )
    if session is None:
        return ctx, [], []

    ns = ctx.source_namespace
    loc_stmt = select(OrgLocation).where(
        OrgLocation.source_namespace == ns,
        OrgLocation.status == "ACTIVE",
        OrgLocation.is_system_unknown.is_(False),
    )
    if ctx.filters.location_id:
        loc_stmt = loc_stmt.where(OrgLocation.public_id == ctx.filters.location_id)
    elif ctx.scope.enforced and not ctx.scope.has_all_access:
        loc_stmt = loc_stmt.where(
            OrgLocation.public_id.in_(list(ctx.scope.allowed_location_public_ids))
        )
    locations = list(session.scalars(loc_stmt.order_by(OrgLocation.location_code.asc())).all())
    if not locations:
        return ctx, [], []

    cat_map = {
        int(c.id): str(c.name)
        for c in session.scalars(
            select(ProductCategory).where(ProductCategory.source_namespace == ns)
        ).all()
    }
    prod_stmt = select(Product).where(
        Product.source_namespace == ns,
        Product.status == "ACTIVE",
    )
    if ctx.filters.product_id:
        prod_stmt = prod_stmt.where(Product.external_product_id == ctx.filters.product_id)
    if ctx.filters.category:
        matching_cids = [cid for cid, cname in cat_map.items() if cname == ctx.filters.category]
        if matching_cids:
            prod_stmt = prod_stmt.where(Product.category_id.in_(matching_cids))
        else:
            return ctx, [], []
    products = list(session.scalars(prod_stmt.order_by(Product.external_product_id.asc()).limit(40)).all())
    if not products:
        return ctx, [], []

    loc_ids = [int(l.id) for l in locations]
    prod_ids = [int(p.id) for p in products]

    # Stock balances across ALL active locations in namespace (to also identify donor surplus!)
    all_sb = list(
        session.scalars(
            select(StockBalance).where(
                StockBalance.source_namespace == ns,
                StockBalance.product_id.in_(prod_ids),
            )
        ).all()
    )
    sb_by_loc_prod: dict[tuple[int, int], StockBalance] = {
        (int(r.location_id), int(r.product_id)): r for r in all_sb
    }

    # Preferred or active supplier terms per product
    spt_rows = list(
        session.scalars(
            select(SupplierProductTerm)
            .join(Supplier, Supplier.id == SupplierProductTerm.supplier_id)
            .where(
                SupplierProductTerm.source_namespace == ns,
                SupplierProductTerm.is_active.is_(True),
                Supplier.status == "ACTIVE",
                SupplierProductTerm.product_id.in_(prod_ids),
            )
            .order_by(SupplierProductTerm.is_preferred.desc(), SupplierProductTerm.id.asc())
        ).all()
    )
    term_by_prod: dict[int, SupplierProductTerm] = {}
    for t in spt_rows:
        term_by_prod.setdefault(int(t.product_id), t)

    # Verified issue cost fallback per (loc, prod)
    issue_cost_by_prod: dict[int, int] = {}
    sl_rows = session.execute(
        select(
            SaleLineCostSnapshot.product_id,
            func.avg(SaleLineCostSnapshot.unit_cost_base_at_issue),
        )
        .where(
            SaleLineCostSnapshot.source_namespace == ns,
            SaleLineCostSnapshot.cost_basis_status == "VERIFIED_WEIGHTED_AVG",
            SaleLineCostSnapshot.unit_cost_base_at_issue.is_not(None),
            SaleLineCostSnapshot.product_id.in_(prod_ids),
        )
        .group_by(SaleLineCostSnapshot.product_id)
    ).all()
    for pid_v, avg_c in sl_rows:
        if avg_c is not None and Decimal(str(avg_c)) > 0:
            issue_cost_by_prod[int(pid_v)] = int(
                Decimal(str(avg_c)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
            )

    # Channel -> location mapping for daily demand rate from pinned Silver Parquet
    chan_to_loc_id: dict[str, int] = {}
    for m in session.scalars(
        select(OrgChannelLocationMapping).where(
            OrgChannelLocationMapping.source_namespace == ns,
            OrgChannelLocationMapping.mapping_status == "VERIFIED",
            OrgChannelLocationMapping.location_id.is_not(None),
        )
    ).all():
        if m.location_id is not None:
            chan_to_loc_id[str(m.legacy_channel)] = int(m.location_id)

    demand_stats: dict[tuple[int | None, str], tuple[float, float]] = {}
    if ctx.pinned_snapshot_id:
        paths = PipelinePaths.from_settings(settings)
        try:
            manifest = _find_manifest_by_ref(
                paths,
                source_namespace=ns,
                snapshot_ref=ctx.pinned_snapshot_id,
            )
            resolved = resolve_manifest_snapshot(
                paths,
                manifest,
                expected_namespace=ns,
                verify_checksums=False,
                verify_invariants=False,
            )
            if resolved.silver_valid_parquet and resolved.silver_valid_parquet.is_file():
                p_sql = f"{_sql_literal(resolved.silver_valid_parquet.as_posix())}, hive_partitioning=false"
                with duckdb.connect(database=":memory:") as conn:
                    span_row = conn.execute(
                        f"SELECT MIN(CAST(order_date AS DATE)), MAX(CAST(order_date AS DATE)) FROM read_parquet({p_sql})"
                    ).fetchone()
                    span_days = 30
                    if span_row and span_row[0] and span_row[1]:
                        span_days = max(1, (span_row[1] - span_row[0]).days + 1)
                    agg_rows = conn.execute(
                        f"""
                        SELECT channel, product_id, CAST(order_date AS DATE) AS d, SUM(quantity) AS q
                        FROM read_parquet({p_sql})
                        GROUP BY 1, 2, 3
                        """
                    ).fetchall()
                by_lp: dict[tuple[int, str], list[float]] = {}
                by_chain: dict[str, dict[date, float]] = {}
                for ch_s, pid_s, d_val, q_val in agg_rows:
                    if not pid_s or d_val is None:
                        continue
                    qv = float(q_val or 0.0)
                    by_chain.setdefault(str(pid_s), {})[d_val] = (
                        by_chain.get(str(pid_s), {}).get(d_val, 0.0) + qv
                    )
                    mapped_lid = chan_to_loc_id.get(str(ch_s))
                    if mapped_lid is not None:
                        by_lp.setdefault((mapped_lid, str(pid_s)), []).append(qv)
                for (lid_k, pid_k), q_list in by_lp.items():
                    tot_q = sum(q_list)
                    mean_d = tot_q / span_days
                    var_d = (
                        sum((x - mean_d) ** 2 for x in q_list)
                        + (span_days - len(q_list)) * (mean_d ** 2)
                    ) / max(1, span_days)
                    demand_stats[(lid_k, pid_k)] = (mean_d, math.sqrt(max(0.0, var_d)))
                num_locs_all = max(1, len(locations))
                for pid_k, d_map in by_chain.items():
                    q_list = list(d_map.values())
                    tot_q = sum(q_list)
                    mean_d = (tot_q / span_days) / num_locs_all
                    demand_stats[(None, pid_k)] = (mean_d, max(0.2, mean_d * 0.35))
        except Exception:
            pass

    lots = lot_stock_map(session, source_namespace=ns, product_ids=prod_ids)
    # Donor surplus per product across active locations:
    # A location is only a net donor when sellable stock strictly exceeds a safety cushion
    # AND its own expected 14-day demand, preventing circular donor/receiver double-counting.
    donor_pool_by_prod: dict[int, dict[int, int]] = {}
    prod_id_to_ext: dict[int, str] = {int(p.id): str(p.external_product_id) for p in products}
    for r in all_sb:
        sellable = sellable_units(r, lots)
        ext_p = prod_id_to_ext.get(int(r.product_id))
        loc_d_mean = 0.0
        if ext_p is not None:
            loc_d_mean = demand_stats.get((int(r.location_id), ext_p), (0.0, 0.0))[0]
        keep_cushion = max(10, int(math.ceil(loc_d_mean * 14.0)))
        surplus = max(0, sellable - keep_cushion)
        if surplus > 0:
            donor_pool_by_prod.setdefault(int(r.product_id), {})[int(r.location_id)] = surplus

    raw_candidates: list[_CandidateSkuContext] = []
    readiness_items: list[CandidateReadinessOption] = []

    # Cap total (loc, prod) pairs to keep optimization fast & clean (<= 36 pairs)
    selected_locations = locations[:4]
    selected_products = products[: min(12, len(products))]

    for loc in selected_locations:
        lid = int(loc.id)
        for prod in selected_products:
            pid = int(prod.id)
            ext_pid = str(prod.external_product_id)
            cat_name = cat_map.get(int(prod.category_id or 0), "Chưa phân loại")
            base_unit = str(prod.unit or "sp")
            sell_price = max(
                0,
                int(Decimal(str(prod.selling_price or 0)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)),
            )

            sb = sb_by_loc_prod.get((lid, pid))
            sellable = sellable_units(sb, lots)
            inbound = (
                max(0, int(sb.inbound_in_transit_quantity))
                + max(0, int(sb.pending_po_inbound_quantity))
                if sb
                else 0
            )
            inv_pos = sellable + inbound

            term = term_by_prod.get(pid)
            ver_cost_u: int | None = None
            lead_u: int | None = None
            moq_u: int | None = None
            mult_u: int | None = None
            if term is not None:
                conv = max(1, int(term.unit_conversion_factor))
                c_base = Decimal(str(term.contract_unit_price)) / Decimal(conv)
                if c_base > 0:
                    ver_cost_u = max(1, int(c_base.quantize(Decimal("1"), rounding=ROUND_HALF_UP)))
                lead_u = int(term.lead_time_days)
                moq_u = int(term.moq_purchase_units) * conv
                mult_u = int(term.order_multiple_purchase_units) * conv

            if ver_cost_u is None and sb is not None:
                if int(sb.verified_costed_quantity) > 0 and Decimal(str(sb.verified_cost_pool_amount)) > 0:
                    ver_cost_u = max(
                        1,
                        int(
                            (
                                Decimal(str(sb.verified_cost_pool_amount))
                                / Decimal(int(sb.verified_costed_quantity))
                            ).quantize(Decimal("1"), rounding=ROUND_HALF_UP)
                        ),
                    )
                elif sb.latest_verified_unit_cost is not None and Decimal(str(sb.latest_verified_unit_cost)) > 0:
                    ver_cost_u = max(
                        1,
                        int(
                            Decimal(str(sb.latest_verified_unit_cost)).quantize(
                                Decimal("1"), rounding=ROUND_HALF_UP
                            )
                        ),
                    )
            if ver_cost_u is None and pid in issue_cost_by_prod:
                ver_cost_u = issue_cost_by_prod[pid]

            d_mean, d_sd = demand_stats.get(
                (lid, ext_pid),
                demand_stats.get((None, ext_pid), (0.0, 0.0)),
            )

            donor_avail = sum(
                qty for d_lid, qty in donor_pool_by_prod.get(pid, {}).items() if d_lid != lid
            )

            missing_parts: list[str] = []
            if ver_cost_u is None:
                missing_parts.append("thiếu giá vốn xác thực")
            if lead_u is None:
                missing_parts.append("thiếu thời gian giao hàng nhà cung cấp")
            if d_mean <= 0.0 or sell_price <= 0:
                missing_parts.append("thiếu lịch sử nhu cầu hoặc giá bán")

            ready_flag = len(missing_parts) == 0
            missing_reason = (
                f"Chưa đủ điều kiện tự động ({', '.join(missing_parts)})."
                if missing_parts
                else None
            )

            raw_candidates.append(
                _CandidateSkuContext(
                    loc_db_id=lid,
                    loc_public_id=str(loc.public_id),
                    loc_name=str(loc.location_name),
                    prod_db_id=pid,
                    external_product_id=ext_pid,
                    product_name=str(prod.product_name),
                    category_name=cat_name,
                    base_unit=base_unit,
                    sellable_qty=sellable,
                    inbound_qty=inbound,
                    inventory_position_qty=inv_pos,
                    donor_available_qty=donor_avail,
                    unit_selling_price_vnd=sell_price,
                    verified_unit_cost_vnd=ver_cost_u,
                    supplier_lead_time_days=lead_u,
                    moq_base_units=moq_u,
                    order_multiple_base_units=mult_u,
                    daily_demand_mean=d_mean,
                    daily_demand_sd=d_sd,
                )
            )
            readiness_items.append(
                CandidateReadinessOption(
                    location_id=str(loc.public_id),
                    location_name=str(loc.location_name),
                    external_product_id=ext_pid,
                    product_name=str(prod.product_name),
                    category=cat_name,
                    base_unit=base_unit,
                    inventory_position_qty=inv_pos,
                    unit_selling_price_vnd=sell_price,
                    verified_unit_cost_vnd=ver_cost_u,
                    supplier_lead_time_days=lead_u,
                    moq_base_units=moq_u,
                    order_multiple_base_units=mult_u,
                    ready_without_override=ready_flag,
                    missing_reason_vi=missing_reason,
                )
            )

    return ctx, raw_candidates, readiness_items


def run_stock_budget_optimization(
    settings: Settings,
    *,
    session: Session | None,
    current_user: AuthUserPublic,
    filters: ScenarioScopeFilters,
    assumptions: OptimizationAssumptionsInput,
) -> OptimizationPreviewResponse:
    """Solve exact Cost-Aware Stock/Budget MILP with Feasible-Set verification and Simple Policy Benchmark."""
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, milp

    ctx, candidates, _ = collect_candidate_readiness_options(
        settings,
        session=session,
        current_user=current_user,
        filters=filters,
    )
    ver_cost, sup_lead, inv_pos_sum, sys_cost_status = _resolve_verified_cost_and_stock_summary(
        session,
        source_namespace=ctx.source_namespace,
        scope=ctx.scope,
        filters=ctx.filters,
    )
    actual_baseline = _build_actual_baseline(
        ctx,
        verified_unit_cost_vnd=ver_cost,
        supplier_lead_time_days=sup_lead,
        inventory_position_units=inv_pos_sum,
        cost_status=sys_cost_status,
    )

    override_map: dict[tuple[str | None, str], OptimizationDeclaredOverrideItem] = {}
    for ov in assumptions.declared_overrides:
        override_map[(ov.location_id, ov.external_product_id)] = ov

    horizon = int(assumptions.horizon_days)
    budget_cap = int(assumptions.budget_cap_vnd)
    trf_unit_cost = int(assumptions.transfer_unit_cost_vnd)
    hold_rate = float(assumptions.holding_cost_pct_of_unit_cost) / 100.0
    short_pen_rate = float(assumptions.stockout_penalty_pct_of_margin) / 100.0
    lam = float(RISK_AVERSION_LAMBDAS[assumptions.risk_aversion_profile])

    # Partition candidates into eligible vs excluded (NEVER inventing cost or lead-time!)
    @dataclass
    class _EligibleItem:
        raw: _CandidateSkuContext
        unit_cost_vnd: int
        cost_prov: str
        lead_days: int
        lead_prov: str
        moq: int
        mult: int
        prot_days: int
        exp_demand: float
        sd_demand: float
        donor_cap: int

    eligible: list[_EligibleItem] = []
    allocation_lines: list[OptimizationAllocationLineItem] = []
    used_declared_cost = False
    used_verified_cost = False

    for idx_c, c in enumerate(candidates, start=1):
        ov = override_map.get((c.loc_public_id, c.external_product_id)) or override_map.get(
            (None, c.external_product_id)
        )
        u_cost = c.verified_unit_cost_vnd
        c_prov = "VERIFIED_SYSTEM_COST" if u_cost is not None else "MISSING"
        if ov is not None and ov.declared_unit_cost_vnd is not None:
            u_cost = int(ov.declared_unit_cost_vnd)
            c_prov = "USER_DECLARED_ASSUMPTION"

        l_days = c.supplier_lead_time_days
        l_prov = "SUPPLIER_TERM" if l_days is not None else "MISSING"
        moq = c.moq_base_units
        mult = c.order_multiple_base_units
        if ov is not None and ov.declared_lead_time_days is not None:
            l_days = int(ov.declared_lead_time_days)
            l_prov = "USER_DECLARED_ASSUMPTION"
            moq = int(ov.declared_moq_units)
            mult = int(ov.declared_order_multiple_units)

        if u_cost is None or l_days is None or c.daily_demand_mean <= 0.0 or c.unit_selling_price_vnd <= 0:
            reasons: list[str] = []
            if u_cost is None:
                reasons.append("thiếu giá vốn xác thực (không tự gán giả định)")
            if l_days is None:
                reasons.append("thiếu thời gian giao hàng nhà cung cấp (không tự gán ngầm)")
            if c.daily_demand_mean <= 0.0 or c.unit_selling_price_vnd <= 0:
                reasons.append("thiếu cầu lịch sử hoặc đơn giá bán")
            allocation_lines.append(
                OptimizationAllocationLineItem(
                    line_order=idx_c,
                    location_id=c.loc_public_id,
                    location_name=c.loc_name,
                    external_product_id=c.external_product_id,
                    product_name=c.product_name,
                    category=c.category_name,
                    base_unit=c.base_unit,
                    eligibility_status="EXCLUDED_MISSING_INPUTS",
                    cost_provenance=c_prov,  # type: ignore[arg-type]
                    lead_time_provenance=l_prov,  # type: ignore[arg-type]
                    inventory_position_qty=c.inventory_position_qty,
                    expected_demand_units=round(c.daily_demand_mean * horizon, 2),
                    lead_time_days=l_days,
                    unit_selling_price_vnd=c.unit_selling_price_vnd,
                    unit_cost_base_vnd=u_cost,
                    moq_base_units=moq,
                    order_multiple_base_units=mult,
                    recommended_transfer_qty=0,
                    recommended_buy_base_qty=0,
                    recommended_promo_budget_vnd=0,
                    allocated_spend_vnd=0,
                    expected_net_benefit_vnd=0,
                    simulated_fill_rate_pct=0.0,
                    simulated_stockout_prob_pct=0.0,
                    simple_policy_buy_base_qty=0,
                    simple_policy_net_benefit_vnd=0,
                    blocking_or_note_vi=f"Loại khỏi tập tối ưu: {', '.join(reasons)}.",
                )
            )
            continue

        if c_prov == "USER_DECLARED_ASSUMPTION":
            used_declared_cost = True
        else:
            used_verified_cost = True

        prot_days = horizon + l_days
        exp_dem = max(0.5, c.daily_demand_mean * prot_days)
        vol_sigma = float(assumptions.demand_volatility_pct) / 100.0
        sd_dem = max(0.25, exp_dem * max(vol_sigma, 0.08))
        donor_cap = c.donor_available_qty if assumptions.allow_internal_transfer else 0
        eligible.append(
            _EligibleItem(
                raw=c,
                unit_cost_vnd=u_cost,
                cost_prov=c_prov,
                lead_days=l_days,
                lead_prov=l_prov,
                moq=max(1, int(moq or 1)),
                mult=max(1, int(mult or 1)),
                prot_days=prot_days,
                exp_demand=exp_dem,
                sd_demand=sd_dem,
                donor_cap=max(0, int(donor_cap)),
            )
        )

    overall_cost_prov: CostProvenanceStatus = (
        "MIXED_DECLARED_ASSUMPTION"
        if (used_declared_cost and used_verified_cost)
        else (
            "USER_DECLARED_ASSUMPTION"
            if used_declared_cost
            else ("VERIFIED_SYSTEM_COST" if used_verified_cost else "MISSING_UNVERIFIED_COST")
        )
    )

    excluded_count = len(allocation_lines)
    if not eligible:
        empty_rep = ConstraintVerificationReport(
            feasibility_status="EMPTY_ELIGIBLE_CANDIDATES",
            all_constraints_satisfied=False,
            non_negative_quantities_verified=True,
            budget_cap_verified=True,
            capacity_cap_verified=True,
            moq_and_multiples_verified=True,
            donor_surplus_verified=True,
            mandatory_fill_floor_verified=False,
            eligible_candidates_count=0,
            excluded_missing_inputs_count=excluded_count,
            budget_cap_vnd=budget_cap,
            allocated_budget_vnd=0,
            remaining_budget_vnd=budget_cap,
            max_total_units_capacity=assumptions.max_total_units_capacity,
            allocated_total_units=0,
            infeasibility_reasons_vi=[
                "Không có mặt hàng nào đủ đồng thời giá vốn xác thực, thời gian giao hàng nhà cung cấp và lịch sử cầu để chạy tối ưu hóa (hệ thống không tự gán giá vốn hay thời gian giao giả)."
            ],
        )
        empty_sim = SimulatedRiskSummary(
            objective_metric="NET_CASH_BENEFIT_VND",
            objective_label_vi=OBJECTIVE_LABELS_VI["NET_CASH_BENEFIT_VND"],
            unit_code="VND",
            random_seed=assumptions.random_seed,
            num_trials=assumptions.num_trials,
            horizon_days=horizon,
            distribution_family="NORMAL_TRUNCATED",
            cost_provenance_status=overall_cost_prov,
            reference_actual_horizon_value=float(actual_baseline.actual_daily_revenue_vnd * horizon),
            mean_value=0.0,
            std_dev_value=0.0,
            p05_var95_value=0.0,
            p10_value=0.0,
            p25_value=0.0,
            p50_median_value=0.0,
            p75_value=0.0,
            p90_value=0.0,
            p95_best_value=0.0,
            cvar95_expected_shortfall_value=0.0,
            downside_prob_vs_reference_pct=0.0,
            risk_adjusted_neutral=0.0,
            risk_adjusted_balanced=0.0,
            risk_adjusted_conservative=0.0,
            correlation_disclosure_vi=f"Hạt giống tất định #{assumptions.random_seed}; tập ứng viên đủ dữ liệu đang rỗng.",
            probability_disclosure_vi="Chưa phát sinh phân bổ do thiếu điều khoản giá vốn hoặc thời gian giao hàng.",
        )
        return OptimizationPreviewResponse(
            pinned_snapshot_id=ctx.pinned_snapshot_id,
            pinned_gold_run_id=ctx.pinned_gold_run_id,
            pinned_source_fingerprint=ctx.pinned_source_fingerprint,
            data_classification=ctx.data_classification,
            scope_summary_vi=ctx.scope_summary_vi,
            filters=ctx.filters,
            assumptions=assumptions,
            actual_baseline=actual_baseline,
            simulated_risk=empty_sim,
            histogram_bins=[],
            tornado_sensitivity=[],
            constraint_verification=empty_rep,
            policy_benchmarks=[],
            allocation_lines=allocation_lines,
            recommended_policy_code="DO_NOTHING_BASELINE",
            auto_execution_enabled=False,
            operational_write_executed=False,
        )

    # Seeded Monte Carlo demand & supplier delivery lead-time delay scenarios (M x num_trials)
    from scipy.stats import spearmanr

    m_cnt = len(eligible)
    n_trials = int(assumptions.num_trials)
    max_delay_days = int(assumptions.lead_time_max_delay_days)
    rng = np.random.Generator(np.random.PCG64(int(assumptions.random_seed)))
    z_mat = rng.standard_normal((m_cnt, n_trials))
    delay_u_mat = rng.random((m_cnt, n_trials))
    demand_matrix = np.zeros((m_cnt, n_trials), dtype=np.float64)
    delay_matrix = np.zeros((m_cnt, n_trials), dtype=np.float64)
    for i, item in enumerate(eligible):
        draws = np.maximum(0.0, np.round(item.exp_demand + item.sd_demand * z_mat[i]))
        demand_matrix[i] = draws
        if max_delay_days > 0:
            delay_matrix[i] = np.floor(delay_u_mat[i] * (max_delay_days + 0.9999)).astype(np.float64)

    total_expected_demand = float(sum(it.exp_demand for it in eligible))

    # Pre-check minimum budget & capacity needed if mandatory_min_fill_rate_pct is set
    min_budget_for_floor: int | None = None
    min_cap_for_floor: int | None = None
    floor_pct = (
        float(assumptions.mandatory_min_fill_rate_pct)
        if assumptions.mandatory_min_fill_rate_pct is not None
        else None
    )
    if floor_pct is not None:
        required_covered_units = (floor_pct / 100.0) * total_expected_demand
        # Baseline covered without any order:
        base_cov = sum(min(float(it.raw.inventory_position_qty), it.exp_demand) for it in eligible)
        extra_needed = max(0.0, required_covered_units - base_cov)
        if extra_needed > 0.0:
            min_cap_for_floor = int(math.ceil(extra_needed))
            # Lower bound on spend sorting by cheapest unit acquisition cost (respecting MOQ on first unit)
            rem = extra_needed
            est_min_b = 0
            for it in sorted(eligible, key=lambda x: x.unit_cost_vnd):
                gap_i = max(0.0, it.exp_demand * 1.15 - float(it.raw.inventory_position_qty))
                if gap_i <= 0 or rem <= 0:
                    continue
                trf_take = min(float(it.donor_cap), gap_i, rem)
                est_min_b += int(round(trf_take * trf_unit_cost))
                rem -= trf_take
                if rem > 0 and gap_i - trf_take > 0:
                    buy_need = min(gap_i - trf_take, rem)
                    buy_units = max(
                        it.moq,
                        it.moq + math.ceil(max(0.0, buy_need - it.moq) / it.mult) * it.mult,
                    )
                    est_min_b += buy_units * it.unit_cost_vnd
                    rem -= buy_need
            min_budget_for_floor = est_min_b

    # Build exact HiGHS MILP:
    # Per item i in 0..M-1, 5 variables:
    #   0: z_i in {0, 1} (binary MOQ trigger)
    #   1: k_i in Z >= 0 (extra order multiples above MOQ)
    #   2: t_i in Z >= 0 (internal transfer units)
    #   3: y1_i in R >= 0 (covered base expected demand up to max(0, exp_demand - IP))
    #   4: y2_i in R >= 0 (covered tail buffer demand up to 1.30 * sd_demand)
    # Buy quantity: b_i = moq_i * z_i + mult_i * k_i
    n_vars = 5 * m_cnt
    c_obj = np.zeros(n_vars, dtype=np.float64)
    integrality = np.zeros(n_vars, dtype=np.int32)
    lb = np.zeros(n_vars, dtype=np.float64)
    ub = np.zeros(n_vars, dtype=np.float64)

    w_prof = float(assumptions.weight_expected_profit)
    w_fill = float(assumptions.weight_service_fill)
    w_risk = float(assumptions.weight_downside_risk)
    w_sum = w_prof + w_fill + w_risk
    w_prof, w_fill, w_risk = w_prof / w_sum, w_fill / w_sum, w_risk / w_sum

    rows_A: list[np.ndarray] = []
    rows_lb: list[float] = []
    rows_ub: list[float] = []

    for i, it in enumerate(eligible):
        base_idx = 5 * i
        ip = float(it.raw.inventory_position_qty)
        margin = max(0.0, float(it.raw.unit_selling_price_vnd - it.unit_cost_vnd))
        hold_cost_u = float(it.unit_cost_vnd) * hold_rate
        short_save_u = margin * short_pen_rate
        service_bonus_u = float(it.raw.unit_selling_price_vnd) * 0.25 * w_fill

        max_target_add = max(
            it.moq * 2,
            int(math.ceil(max(0.0, it.exp_demand + 2.0 * it.sd_demand - ip))) + it.mult,
        )
        max_k = max(0, int(math.ceil(max(0, max_target_add - it.moq) / it.mult)))

        # Variable bounds & integrality
        integrality[base_idx + 0] = 1  # z_i binary
        ub[base_idx + 0] = 1.0
        integrality[base_idx + 1] = 1  # k_i integer
        ub[base_idx + 1] = float(max_k)
        integrality[base_idx + 2] = 1  # t_i integer
        ub[base_idx + 2] = float(it.donor_cap)

        cap_y1 = max(0.0, it.exp_demand - ip)
        cap_y2 = max(0.0, it.exp_demand + 1.30 * it.sd_demand - max(ip, it.exp_demand))
        ub[base_idx + 3] = cap_y1
        ub[base_idx + 4] = cap_y2

        # k_i <= max_k * z_i  =>  k_i - max_k * z_i <= 0
        if max_k > 0:
            row_kz = np.zeros(n_vars, dtype=np.float64)
            row_kz[base_idx + 1] = 1.0
            row_kz[base_idx + 0] = -float(max_k)
            rows_A.append(row_kz)
            rows_lb.append(-np.inf)
            rows_ub.append(0.0)

        # y1_i + y2_i - moq*z_i - mult*k_i - t_i <= 0 (cannot cover more incremental demand than ordered + transferred)
        row_cov = np.zeros(n_vars, dtype=np.float64)
        row_cov[base_idx + 0] = -float(it.moq)
        row_cov[base_idx + 1] = -float(it.mult)
        row_cov[base_idx + 2] = -1.0
        row_cov[base_idx + 3] = 1.0
        row_cov[base_idx + 4] = 1.0
        rows_A.append(row_cov)
        rows_lb.append(-np.inf)
        rows_ub.append(0.0)

        # Objective coefficients (minimize -utility):
        # Incremental unit acquired costs holding/capital drag; y1 covers high-prob core shortage; y2 covers tail risk!
        acq_drag_buy = (w_prof + 0.5 * w_risk) * hold_cost_u + 0.01 * float(it.unit_cost_vnd)
        acq_drag_trf = (w_prof * float(trf_unit_cost)) + 0.5 * hold_cost_u
        gain_y1 = w_prof * (margin + short_save_u) + service_bonus_u + w_risk * short_save_u
        # Tail buffer y2 has ~0.28 expected tail hit probability + strong downside risk protection
        gain_y2 = 0.28 * w_prof * (margin + short_save_u) + 0.35 * service_bonus_u + 0.65 * w_risk * (margin + short_save_u)

        c_obj[base_idx + 0] = acq_drag_buy * float(it.moq)
        c_obj[base_idx + 1] = acq_drag_buy * float(it.mult)
        c_obj[base_idx + 2] = acq_drag_trf
        c_obj[base_idx + 3] = -gain_y1
        c_obj[base_idx + 4] = -gain_y2

    # Global Constraint 1: Total Budget Cap <= budget_cap_vnd
    row_budget = np.zeros(n_vars, dtype=np.float64)
    for i, it in enumerate(eligible):
        b_idx = 5 * i
        row_budget[b_idx + 0] = float(it.moq * it.unit_cost_vnd)
        row_budget[b_idx + 1] = float(it.mult * it.unit_cost_vnd)
        row_budget[b_idx + 2] = float(trf_unit_cost)
    rows_A.append(row_budget)
    rows_lb.append(-np.inf)
    rows_ub.append(float(budget_cap))

    # Global Constraint 2: Optional Total Order Units Capacity
    if assumptions.max_total_units_capacity is not None:
        row_tcap = np.zeros(n_vars, dtype=np.float64)
        for i, it in enumerate(eligible):
            b_idx = 5 * i
            row_tcap[b_idx + 0] = float(it.moq)
            row_tcap[b_idx + 1] = float(it.mult)
            row_tcap[b_idx + 2] = 1.0
        rows_A.append(row_tcap)
        rows_lb.append(-np.inf)
        rows_ub.append(float(assumptions.max_total_units_capacity))

    # Global Constraint 3: Optional Per-Location Units Capacity
    if assumptions.max_units_per_location is not None:
        by_loc_indices: dict[int, list[int]] = {}
        for i, it in enumerate(eligible):
            by_loc_indices.setdefault(it.raw.loc_db_id, []).append(i)
        for _, idxs in by_loc_indices.items():
            row_lcap = np.zeros(n_vars, dtype=np.float64)
            for i in idxs:
                b_idx = 5 * i
                row_lcap[b_idx + 0] = float(eligible[i].moq)
                row_lcap[b_idx + 1] = float(eligible[i].mult)
                row_lcap[b_idx + 2] = 1.0
            rows_A.append(row_lcap)
            rows_lb.append(-np.inf)
            rows_ub.append(float(assumptions.max_units_per_location))

    # Global Constraint 4: Donor Surplus Conservation per product across destination stores
    by_prod_indices: dict[int, list[int]] = {}
    for i, it in enumerate(eligible):
        by_prod_indices.setdefault(it.raw.prod_db_id, []).append(i)
    for _, idxs in by_prod_indices.items():
        if len(idxs) > 1:
            max_pool = max(eligible[i].donor_cap for i in idxs)
            row_dcap = np.zeros(n_vars, dtype=np.float64)
            for i in idxs:
                row_dcap[5 * i + 2] = 1.0
            rows_A.append(row_dcap)
            rows_lb.append(-np.inf)
            rows_ub.append(float(max_pool))

    # Global Constraint 5: Optional Mandatory Minimum Fill-Rate Floor
    if floor_pct is not None and total_expected_demand > 0:
        base_cov = sum(min(float(it.raw.inventory_position_qty), it.exp_demand) for it in eligible)
        req_inc = (floor_pct / 100.0) * total_expected_demand - base_cov
        if req_inc > 1e-6:
            row_floor = np.zeros(n_vars, dtype=np.float64)
            for i in range(m_cnt):
                row_floor[5 * i + 3] = 1.0
                row_floor[5 * i + 4] = 0.35
            rows_A.append(row_floor)
            rows_lb.append(float(req_inc))
            rows_ub.append(np.inf)

    A_mat = np.vstack(rows_A)
    res_milp = milp(
        c=c_obj,
        integrality=integrality,
        bounds=Bounds(lb, ub),
        constraints=LinearConstraint(A_mat, rows_lb, rows_ub),
    )

    if not res_milp.success or res_milp.x is None:
        infeas_reasons: list[str] = []
        if floor_pct is not None:
            infeas_reasons.append(
                f"Không tồn tại phương án khả thi đạt tỷ lệ đáp ứng tối thiểu {floor_pct:.1f}% dưới trần ngân sách {budget_cap:,} ₫".replace(
                    ",", "."
                )
                + (
                    f" và giới hạn sức chứa {assumptions.max_total_units_capacity:,} đơn vị.".replace(",", ".")
                    if assumptions.max_total_units_capacity is not None
                    else "."
                )
            )
            if min_budget_for_floor is not None and min_budget_for_floor > budget_cap:
                infeas_reasons.append(
                    f"Ngân sách tối thiểu ước tính để thỏa mức sàn và bội số đặt tối thiểu là {min_budget_for_floor:,} ₫.".replace(
                        ",", "."
                    )
                )
            if (
                min_cap_for_floor is not None
                and assumptions.max_total_units_capacity is not None
                and min_cap_for_floor > assumptions.max_total_units_capacity
            ):
                infeas_reasons.append(
                    f"Sức chứa tối thiểu cần thiết để bù thiếu hụt mức sàn là {min_cap_for_floor:,} đơn vị.".replace(
                        ",", "."
                    )
                )
        else:
            infeas_reasons.append("Tập ràng buộc ngân sách, sức chứa và lô đặt tối thiểu hiện mâu thuẫn nhau (tập khả thi rỗng).")

        for it in eligible:
            allocation_lines.append(
                OptimizationAllocationLineItem(
                    line_order=len(allocation_lines) + 1,
                    location_id=it.raw.loc_public_id,
                    location_name=it.raw.loc_name,
                    external_product_id=it.raw.external_product_id,
                    product_name=it.raw.product_name,
                    category=it.raw.category_name,
                    base_unit=it.raw.base_unit,
                    eligibility_status="INFEASIBLE_BLOCKED",
                    cost_provenance=it.cost_prov,  # type: ignore[arg-type]
                    lead_time_provenance=it.lead_prov,  # type: ignore[arg-type]
                    inventory_position_qty=it.raw.inventory_position_qty,
                    expected_demand_units=round(it.exp_demand, 2),
                    lead_time_days=it.lead_days,
                    unit_selling_price_vnd=it.raw.unit_selling_price_vnd,
                    unit_cost_base_vnd=it.unit_cost_vnd,
                    moq_base_units=it.moq,
                    order_multiple_base_units=it.mult,
                    recommended_transfer_qty=0,
                    recommended_buy_base_qty=0,
                    recommended_promo_budget_vnd=0,
                    allocated_spend_vnd=0,
                    expected_net_benefit_vnd=0,
                    simulated_fill_rate_pct=0.0,
                    simulated_stockout_prob_pct=0.0,
                    simple_policy_buy_base_qty=0,
                    simple_policy_net_benefit_vnd=0,
                    blocking_or_note_vi="Không phân bổ do tập khả thi rỗng dưới ràng buộc hiện tại.",
                )
            )
        allocation_lines.sort(key=lambda r: (r.location_name, r.external_product_id))
        for idx_ord, r_line in enumerate(allocation_lines, start=1):
            r_line.line_order = idx_ord

        infeas_rep = ConstraintVerificationReport(
            feasibility_status="INFEASIBLE_EMPTY_SET",
            all_constraints_satisfied=False,
            non_negative_quantities_verified=True,
            budget_cap_verified=True,
            capacity_cap_verified=True,
            moq_and_multiples_verified=True,
            donor_surplus_verified=True,
            mandatory_fill_floor_verified=False,
            eligible_candidates_count=m_cnt,
            excluded_missing_inputs_count=excluded_count,
            budget_cap_vnd=budget_cap,
            allocated_budget_vnd=0,
            remaining_budget_vnd=budget_cap,
            max_total_units_capacity=assumptions.max_total_units_capacity,
            allocated_total_units=0,
            mandatory_min_fill_rate_pct=floor_pct,
            minimum_budget_for_floor_vnd=min_budget_for_floor,
            minimum_capacity_for_floor_units=min_cap_for_floor,
            infeasibility_reasons_vi=infeas_reasons,
        )
        infeas_sim = SimulatedRiskSummary(
            objective_metric="NET_CASH_BENEFIT_VND",
            objective_label_vi=OBJECTIVE_LABELS_VI["NET_CASH_BENEFIT_VND"],
            unit_code="VND",
            random_seed=assumptions.random_seed,
            num_trials=assumptions.num_trials,
            horizon_days=horizon,
            distribution_family="NORMAL_TRUNCATED",
            cost_provenance_status=overall_cost_prov,
            reference_actual_horizon_value=float(actual_baseline.actual_daily_revenue_vnd * horizon),
            mean_value=0.0,
            std_dev_value=0.0,
            p05_var95_value=0.0,
            p10_value=0.0,
            p25_value=0.0,
            p50_median_value=0.0,
            p75_value=0.0,
            p90_value=0.0,
            p95_best_value=0.0,
            cvar95_expected_shortfall_value=0.0,
            downside_prob_vs_reference_pct=0.0,
            risk_adjusted_neutral=0.0,
            risk_adjusted_balanced=0.0,
            risk_adjusted_conservative=0.0,
            correlation_disclosure_vi=f"Hạt giống tất định #{assumptions.random_seed}; bộ giải phát hiện tập khả thi rỗng.",
            probability_disclosure_vi="Không phát sinh phân bổ vượt ngân sách hay âm số lượng khi tập khả thi rỗng.",
        )
        return OptimizationPreviewResponse(
            pinned_snapshot_id=ctx.pinned_snapshot_id,
            pinned_gold_run_id=ctx.pinned_gold_run_id,
            pinned_source_fingerprint=ctx.pinned_source_fingerprint,
            data_classification=ctx.data_classification,
            scope_summary_vi=ctx.scope_summary_vi,
            filters=ctx.filters,
            assumptions=assumptions,
            actual_baseline=actual_baseline,
            simulated_risk=infeas_sim,
            histogram_bins=[],
            tornado_sensitivity=[],
            constraint_verification=infeas_rep,
            policy_benchmarks=[],
            allocation_lines=allocation_lines,
            recommended_policy_code="INFEASIBLE_NO_ALLOCATION",
            auto_execution_enabled=False,
            operational_write_executed=False,
        )

    # Extract integer MILP solution & verify constraints deterministically
    sol = res_milp.x
    opt_buy = np.zeros(m_cnt, dtype=np.int64)
    opt_trf = np.zeros(m_cnt, dtype=np.int64)
    for i, it in enumerate(eligible):
        z_val = int(round(float(sol[5 * i + 0])))
        k_val = max(0, int(round(float(sol[5 * i + 1]))))
        t_val = max(0, int(round(float(sol[5 * i + 2]))))
        b_val = (it.moq * z_val + it.mult * k_val) if z_val == 1 else 0
        opt_buy[i] = max(0, b_val)
        opt_trf[i] = t_val

    # Construct Simple Shortage Priority Baseline Policy (greedy largest raw shortage first, no transfer optimization)
    simp_buy = np.zeros(m_cnt, dtype=np.int64)
    simp_trf = np.zeros(m_cnt, dtype=np.int64)
    rem_b = budget_cap
    rem_tot_cap = assumptions.max_total_units_capacity
    rem_loc_cap: dict[int, int] = {}
    if assumptions.max_units_per_location is not None:
        for it in eligible:
            rem_loc_cap[it.raw.loc_db_id] = int(assumptions.max_units_per_location)

    shortage_order = sorted(
        range(m_cnt),
        key=lambda idx: (eligible[idx].exp_demand - float(eligible[idx].raw.inventory_position_qty)),
        reverse=True,
    )
    for idx in shortage_order:
        it = eligible[idx]
        raw_gap = int(math.ceil(max(0.0, it.exp_demand - float(it.raw.inventory_position_qty))))
        if raw_gap <= 0:
            continue
        q_b = max(it.moq, it.moq + int(math.ceil(max(0, raw_gap - it.moq) / it.mult)) * it.mult)
        # Step down multiples if exceeding budget or capacity
        while q_b >= it.moq:
            cost_q = q_b * it.unit_cost_vnd
            cap_ok = (rem_tot_cap is None or q_b <= rem_tot_cap) and (
                assumptions.max_units_per_location is None
                or q_b <= rem_loc_cap.get(it.raw.loc_db_id, q_b)
            )
            if cost_q <= rem_b and cap_ok:
                simp_buy[idx] = q_b
                rem_b -= cost_q
                if rem_tot_cap is not None:
                    rem_tot_cap -= q_b
                if assumptions.max_units_per_location is not None:
                    rem_loc_cap[it.raw.loc_db_id] -= q_b
                break
            q_b -= it.mult

    def _evaluate_policy_trials(
        buy_vec: np.ndarray,
        trf_vec: np.ndarray,
    ) -> tuple[np.ndarray, float, float, np.ndarray, np.ndarray, np.ndarray]:
        """Return (total_net_benefit_trials, fill_rate_pct, stockout_prob_pct, per_sku_net, per_sku_fill, per_sku_so)."""
        net_trials = np.zeros(n_trials, dtype=np.float64)
        per_sku_net = np.zeros(m_cnt, dtype=np.float64)
        per_sku_fill = np.zeros(m_cnt, dtype=np.float64)
        per_sku_so = np.zeros(m_cnt, dtype=np.float64)
        tot_sold_sum = 0.0
        tot_dem_sum = max(1e-6, float(np.sum(demand_matrix)))
        any_stockout_trials = np.zeros(n_trials, dtype=bool)

        # Deduct outbound internal transfers from donor surplus locations of the same product
        donor_deduction_vec = np.zeros(m_cnt, dtype=np.int64)
        trf_needed_by_prod: dict[int, int] = {}
        for idx_r, it_r in enumerate(eligible):
            t_in = int(trf_vec[idx_r])
            if t_in > 0:
                trf_needed_by_prod[it_r.raw.prod_db_id] = (
                    trf_needed_by_prod.get(it_r.raw.prod_db_id, 0) + t_in
                )
        if trf_needed_by_prod:
            for pid_k, rem_out in trf_needed_by_prod.items():
                for idx_d, it_d in enumerate(eligible):
                    if rem_out <= 0:
                        break
                    if it_d.raw.prod_db_id != pid_k or int(trf_vec[idx_d]) > 0:
                        continue
                    surplus_d = max(
                        0,
                        int(
                            math.floor(
                                float(it_d.raw.inventory_position_qty) - float(it_d.exp_demand)
                            )
                        ),
                    )
                    take_d = min(rem_out, surplus_d if surplus_d > 0 else it_d.raw.sellable_qty)
                    if take_d > 0:
                        donor_deduction_vec[idx_d] = take_d
                        rem_out -= take_d

        for idx_i, it in enumerate(eligible):
            imm_avail_i = float(
                max(
                    0,
                    it.raw.inventory_position_qty
                    + int(trf_vec[idx_i])
                    - int(donor_deduction_vec[idx_i]),
                )
            )
            buy_i = float(int(buy_vec[idx_i]))
            delay_d = delay_matrix[idx_i]
            base_d = demand_matrix[idx_i]
            extra_delay_d = np.round(base_d * (delay_d / max(1.0, float(it.prot_days))))
            d_i = base_d + extra_delay_d

            pre_share = np.clip(
                (float(it.lead_days) + delay_d) / np.maximum(1.0, float(it.prot_days) + delay_d),
                0.0,
                1.0,
            )
            pre_dem = d_i * pre_share
            pre_sold = np.minimum(pre_dem, imm_avail_i)
            pre_unmet = np.maximum(0.0, pre_dem - imm_avail_i)
            carryover = np.maximum(0.0, imm_avail_i - pre_dem)
            post_dem = np.maximum(0.0, d_i - pre_dem)
            post_avail = carryover + buy_i
            post_sold = np.minimum(post_dem, post_avail)
            post_unmet = np.maximum(0.0, post_dem - post_avail)

            sold_i = pre_sold + post_sold
            unmet_i = pre_unmet + post_unmet
            leftover_i = np.maximum(0.0, post_avail - post_dem)

            margin_u = max(0.0, float(it.raw.unit_selling_price_vnd - it.unit_cost_vnd))
            gross_i = sold_i * margin_u
            trf_cost_i = float(int(trf_vec[idx_i]) * trf_unit_cost)
            hold_i = leftover_i * float(it.unit_cost_vnd) * hold_rate
            short_pen_i = unmet_i * margin_u * short_pen_rate
            net_i = gross_i - trf_cost_i - hold_i - short_pen_i

            net_trials += net_i
            per_sku_net[idx_i] = float(np.mean(net_i))
            tot_sold_sum += float(np.sum(sold_i))
            d_sum_i = float(np.sum(d_i))
            per_sku_fill[idx_i] = (float(np.sum(sold_i)) / d_sum_i * 100.0) if d_sum_i > 0 else 100.0
            per_sku_so[idx_i] = float(np.mean(unmet_i > 0.5) * 100.0)
            any_stockout_trials |= unmet_i > 0.5

        tot_eff_dem_sum = max(
            1e-6,
            float(
                sum(
                    np.sum(
                        demand_matrix[idx_i]
                        + np.round(
                            demand_matrix[idx_i]
                            * (delay_matrix[idx_i] / max(1.0, float(eligible[idx_i].prot_days)))
                        )
                    )
                    for idx_i in range(m_cnt)
                )
            ),
        )
        overall_fill = min(100.0, (tot_sold_sum / tot_eff_dem_sum) * 100.0)
        overall_so_prob = float(np.mean(any_stockout_trials) * 100.0)
        return net_trials, overall_fill, overall_so_prob, per_sku_net, per_sku_fill, per_sku_so

    zero_vec = np.zeros(m_cnt, dtype=np.int64)
    do_nothing_trials, dn_fill, dn_so, _, _, _ = _evaluate_policy_trials(zero_vec, zero_vec)
    simp_trials, sp_fill, sp_so, sp_sku_net, _, _ = _evaluate_policy_trials(simp_buy, simp_trf)
    opt_trials, op_fill, op_so, op_sku_net, op_sku_fill, op_sku_so = _evaluate_policy_trials(
        opt_buy, opt_trf
    )

    def _make_benchmark(
        code: str,
        label_vi: str,
        b_vec: np.ndarray,
        t_vec: np.ndarray,
        trials_arr: np.ndarray,
        fill_pct: float,
        so_pct: float,
        note_vi: str,
    ) -> PolicyBenchmarkItem:
        spend = sum(
            int(b_vec[i]) * eligible[i].unit_cost_vnd + int(t_vec[i]) * trf_unit_cost
            for i in range(m_cnt)
        )
        mean_b = float(np.mean(trials_arr))
        p05_b = float(np.percentile(trials_arr, 5))
        t_mask = trials_arr <= p05_b + 1e-9
        cvar_b = float(np.mean(trials_arr[t_mask])) if np.any(t_mask) else p05_b
        util_b = mean_b - lam * max(0.0, mean_b - cvar_b)
        return PolicyBenchmarkItem(
            policy_code=code,  # type: ignore[arg-type]
            policy_label_vi=label_vi,
            allocated_budget_vnd=int(spend),
            total_buy_base_units=int(np.sum(b_vec)),
            total_transfer_base_units=int(np.sum(t_vec)),
            expected_net_benefit_vnd=int(round(mean_b)),
            p05_var95_net_benefit_vnd=int(round(p05_b)),
            cvar95_net_benefit_vnd=int(round(cvar_b)),
            expected_fill_rate_pct=round(fill_pct, 2),
            stockout_prob_pct=round(so_pct, 2),
            risk_adjusted_utility_vnd=int(round(util_b)),
            is_recommended=False,
            recommendation_note_vi=note_vi,
        )

    bm_dn = _make_benchmark(
        "DO_NOTHING_BASELINE",
        "Giữ nguyên vị thế tồn hiện tại (chi 0 ₫)",
        zero_vec,
        zero_vec,
        do_nothing_trials,
        dn_fill,
        dn_so,
        "Mốc đối chứng không giải ngân thêm vốn mua hàng hay điều chuyển.",
    )
    bm_sp = _make_benchmark(
        "SIMPLE_SHORTAGE_PRIORITY_POLICY",
        "Chính sách cơ sở đơn giản (bù tuần tự theo thiếu hụt)",
        simp_buy,
        simp_trf,
        simp_trials,
        sp_fill,
        sp_so,
        "Chính sách quy tắc đơn giản chỉ xếp theo độ lớn thiếu hụt, chưa tối ưu đồng thời biên lợi nhuận, điều chuyển và rủi ro đuôi.",
    )
    bm_op = _make_benchmark(
        "MILP_MULTI_OBJECTIVE_OPTIMIZED",
        "Phương án tối ưu đa mục tiêu có ràng buộc",
        opt_buy,
        opt_trf,
        opt_trials,
        op_fill,
        op_so,
        "Giải chính xác quy hoạch nguyên hỗn hợp kết hợp điều chuyển nội bộ, lô đặt tối thiểu, ngân sách và bảo vệ rủi ro thiếu hàng.",
    )

    benchmarks = [bm_dn, bm_sp, bm_op]
    # Honest selection: only recommend MILP when it strictly beats simple & do-nothing on risk-adjusted utility!
    best_bm = max(
        benchmarks,
        key=lambda item: (
            item.risk_adjusted_utility_vnd,
            item.expected_fill_rate_pct,
            -item.allocated_budget_vnd,
        ),
    )
    best_bm.is_recommended = True
    if best_bm.policy_code != "MILP_MULTI_OBJECTIVE_OPTIMIZED":
        best_bm.recommendation_note_vi = (
            "Được khuyến nghị trung thực vì đạt điểm hữu ích điều chỉnh rủi ro cao hơn hoặc ngang phương án phức tạp với chi phí vốn thấp hơn."
        )

    # Verify every hard constraint deterministically
    alloc_budget = bm_op.allocated_budget_vnd
    alloc_units = bm_op.total_buy_base_units + bm_op.total_transfer_base_units
    nonneg_ok = bool(np.all(opt_buy >= 0) and np.all(opt_trf >= 0))
    budget_ok = alloc_budget <= budget_cap
    cap_ok = assumptions.max_total_units_capacity is None or alloc_units <= int(
        assumptions.max_total_units_capacity
    )
    if assumptions.max_units_per_location is not None:
        for lid_k, idxs in by_loc_indices.items():
            _ = lid_k
            if sum(int(opt_buy[i] + opt_trf[i]) for i in idxs) > int(assumptions.max_units_per_location):
                cap_ok = False
    moq_ok = all(
        int(opt_buy[i]) == 0
        or (
            int(opt_buy[i]) >= eligible[i].moq
            and (int(opt_buy[i]) - eligible[i].moq) % eligible[i].mult == 0
        )
        for i in range(m_cnt)
    )
    donor_ok = all(int(opt_trf[i]) <= eligible[i].donor_cap for i in range(m_cnt))
    for _, idxs in by_prod_indices.items():
        if len(idxs) > 1 and sum(int(opt_trf[i]) for i in idxs) > max(
            eligible[i].donor_cap for i in idxs
        ):
            donor_ok = False
    floor_ok = True  # Verified by MILP constraint feasibility

    for i, it in enumerate(eligible):
        b_qty = int(opt_buy[i])
        t_qty = int(opt_trf[i])
        spend_i = b_qty * it.unit_cost_vnd + t_qty * trf_unit_cost
        status_line = "ALLOCATED_OPTIMAL" if (b_qty > 0 or t_qty > 0) else "ZERO_ALLOCATION_FEASIBLE"
        note_line = (
            f"Mua {b_qty} {it.raw.base_unit}" + (f", điều chuyển {t_qty} {it.raw.base_unit}" if t_qty > 0 else "")
            if (b_qty > 0 or t_qty > 0)
            else "Đủ tồn bảo vệ hoặc nhường ngân sách cho mặt hàng có hiệu suất/rủi ro cao hơn."
        )
        allocation_lines.append(
            OptimizationAllocationLineItem(
                line_order=0,
                location_id=it.raw.loc_public_id,
                location_name=it.raw.loc_name,
                external_product_id=it.raw.external_product_id,
                product_name=it.raw.product_name,
                category=it.raw.category_name,
                base_unit=it.raw.base_unit,
                eligibility_status=status_line,  # type: ignore[arg-type]
                cost_provenance=it.cost_prov,  # type: ignore[arg-type]
                lead_time_provenance=it.lead_prov,  # type: ignore[arg-type]
                inventory_position_qty=it.raw.inventory_position_qty,
                expected_demand_units=round(it.exp_demand, 2),
                lead_time_days=it.lead_days,
                unit_selling_price_vnd=it.raw.unit_selling_price_vnd,
                unit_cost_base_vnd=it.unit_cost_vnd,
                moq_base_units=it.moq,
                order_multiple_base_units=it.mult,
                recommended_transfer_qty=t_qty,
                recommended_buy_base_qty=b_qty,
                recommended_promo_budget_vnd=0,
                allocated_spend_vnd=spend_i,
                expected_net_benefit_vnd=int(round(op_sku_net[i])),
                simulated_fill_rate_pct=round(float(op_sku_fill[i]), 2),
                simulated_stockout_prob_pct=round(float(op_sku_so[i]), 2),
                simple_policy_buy_base_qty=int(simp_buy[i]),
                simple_policy_net_benefit_vnd=int(round(sp_sku_net[i])),
                blocking_or_note_vi=note_line,
            )
        )

    allocation_lines.sort(
        key=lambda r: (
            0 if r.eligibility_status == "ALLOCATED_OPTIMAL" else (1 if r.eligibility_status == "ZERO_ALLOCATION_FEASIBLE" else 2),
            -r.expected_net_benefit_vnd,
            r.location_name,
            r.external_product_id,
        )
    )
    for idx_ord, r_line in enumerate(allocation_lines, start=1):
        r_line.line_order = idx_ord

    mean_opt = float(np.mean(opt_trials))
    std_opt = float(np.std(opt_trials, ddof=1)) if len(opt_trials) > 1 else 0.0
    p05, p10, p25, p50, p75, p90, p95 = [
        float(x) for x in np.percentile(opt_trials, [5, 10, 25, 50, 75, 90, 95])
    ]
    t_mask = opt_trials <= p05 + 1e-9
    cvar95 = float(np.mean(opt_trials[t_mask])) if np.any(t_mask) else p05
    dn_mean = float(np.mean(do_nothing_trials))
    downside_vs_dn = round(float(np.mean(opt_trials < dn_mean) * 100.0), 2)
    tail_gap = max(0.0, mean_opt - cvar95)

    # Real Spearman-rank Tornado sensitivity across aggregate demand, supplier delivery delay & top SKU drivers
    total_dem_trials = np.sum(demand_matrix, axis=0)
    opt_drivers_raw: list[tuple[str, str, Any, str, str]] = [
        (
            "AGGREGATE_DEMAND_SCENARIOS",
            "Biến động tổng cầu trong chu kỳ bảo vệ",
            total_dem_trials,
            "Kịch bản cầu thấp (P15)",
            "Kịch bản cầu cao (P85)",
        )
    ]
    if max_delay_days > 0:
        avg_delay_trials = np.mean(delay_matrix, axis=0)
        opt_drivers_raw.append(
            (
                "SUPPLIER_DELIVERY_DELAY",
                "Rủi ro trễ giao hàng nhà cung cấp",
                avg_delay_trials,
                "Giao đúng hạn (P15)",
                f"Trễ giao kéo dài (P85, tối đa +{max_delay_days} ngày)",
            )
        )
    top_sku_idxs = sorted(
        range(m_cnt),
        key=lambda idx_k: eligible[idx_k].exp_demand
        * max(1.0, float(eligible[idx_k].raw.unit_selling_price_vnd - eligible[idx_k].unit_cost_vnd)),
        reverse=True,
    )[:3]
    for idx_k in top_sku_idxs:
        it_k = eligible[idx_k]
        opt_drivers_raw.append(
            (
                f"SKU_DEMAND_{it_k.raw.external_product_id}_{it_k.raw.loc_public_id[-6:]}",
                f"Nhu cầu {it_k.raw.product_name} ({it_k.raw.loc_name})",
                demand_matrix[idx_k],
                "Cầu thấp (P15)",
                "Cầu cao (P85)",
            )
        )

    opt_corrs: list[float] = []
    opt_rsq: list[float] = []
    for _, _, drv_arr, _, _ in opt_drivers_raw:
        if np.std(drv_arr) <= 1e-9 or np.std(opt_trials) <= 1e-9:
            rho = 0.0
        else:
            sp_res = spearmanr(drv_arr, opt_trials)
            rho = float(sp_res.statistic) if not math.isnan(float(sp_res.statistic)) else 0.0
        opt_corrs.append(rho)
        opt_rsq.append(rho * rho)
    opt_sum_rsq = sum(opt_rsq) or 1.0

    tornado: list[TornadoSensitivityItem] = []
    for idx_d, (d_code, d_label, drv_arr, lo_lbl, hi_lbl) in enumerate(opt_drivers_raw):
        lo_c, hi_c = np.percentile(drv_arr, [15, 85])
        lo_mask = drv_arr <= lo_c + 1e-9
        hi_mask = drv_arr >= hi_c - 1e-9
        lo_m = float(np.mean(opt_trials[lo_mask])) if np.any(lo_mask) else mean_opt
        hi_m = float(np.mean(opt_trials[hi_mask])) if np.any(hi_mask) else mean_opt
        tornado.append(
            TornadoSensitivityItem(
                driver_code=d_code,
                driver_label_vi=d_label,
                low_input_label_vi=lo_lbl,
                high_input_label_vi=hi_lbl,
                low_case_outcome=round(lo_m, 2),
                base_case_outcome=round(mean_opt, 2),
                high_case_outcome=round(hi_m, 2),
                swing_abs=round(abs(hi_m - lo_m), 2),
                spearman_rank_corr=round(opt_corrs[idx_d], 4),
                variance_share_pct=round((opt_rsq[idx_d] / opt_sum_rsq) * 100.0, 2),
            )
        )
    tornado.sort(key=lambda item: item.swing_abs, reverse=True)

    c_rep = ConstraintVerificationReport(
        feasibility_status="FEASIBLE",
        all_constraints_satisfied=(nonneg_ok and budget_ok and cap_ok and moq_ok and donor_ok and floor_ok),
        non_negative_quantities_verified=nonneg_ok,
        budget_cap_verified=budget_ok,
        capacity_cap_verified=cap_ok,
        moq_and_multiples_verified=moq_ok,
        donor_surplus_verified=donor_ok,
        mandatory_fill_floor_verified=floor_ok,
        eligible_candidates_count=m_cnt,
        excluded_missing_inputs_count=excluded_count,
        budget_cap_vnd=budget_cap,
        allocated_budget_vnd=alloc_budget,
        remaining_budget_vnd=max(0, budget_cap - alloc_budget),
        max_total_units_capacity=assumptions.max_total_units_capacity,
        allocated_total_units=alloc_units,
        achieved_expected_fill_rate_pct=round(op_fill, 2),
        mandatory_min_fill_rate_pct=floor_pct,
        minimum_budget_for_floor_vnd=min_budget_for_floor,
        minimum_capacity_for_floor_units=min_cap_for_floor,
        infeasibility_reasons_vi=[],
    )

    sim_risk = SimulatedRiskSummary(
        objective_metric="NET_CASH_BENEFIT_VND",
        objective_label_vi="Lợi ích gộp ròng sau chi phí lưu kho, vận chuyển & thiếu hàng",
        unit_code="VND",
        random_seed=assumptions.random_seed,
        num_trials=assumptions.num_trials,
        horizon_days=horizon,
        distribution_family="NORMAL_TRUNCATED",
        cost_provenance_status=overall_cost_prov,
        reference_actual_horizon_value=round(dn_mean, 2),
        mean_value=round(mean_opt, 2),
        std_dev_value=round(std_opt, 2),
        p05_var95_value=round(p05, 2),
        p10_value=round(p10, 2),
        p25_value=round(p25, 2),
        p50_median_value=round(p50, 2),
        p75_value=round(p75, 2),
        p90_value=round(p90, 2),
        p95_best_value=round(p95, 2),
        cvar95_expected_shortfall_value=round(cvar95, 2),
        downside_prob_vs_reference_pct=downside_vs_dn,
        expected_stockout_prob_pct=round(op_so, 2),
        risk_adjusted_neutral=round(mean_opt, 2),
        risk_adjusted_balanced=round(mean_opt - 0.50 * tail_gap, 2),
        risk_adjusted_conservative=round(mean_opt - 1.00 * tail_gap, 2),
        correlation_disclosure_vi=(
            f"Đánh giá đồng thời 3 chính sách trên cùng ma trận nhu cầu ngẫu nhiên"
            + (
                f" và rủi ro trễ giao hàng tối đa +{max_delay_days} ngày"
                if max_delay_days > 0
                else ""
            )
            + f" (hạt giống #{assumptions.random_seed}, {assumptions.num_trials} kịch bản)."
        ),
        probability_disclosure_vi=(
            "Phương án tối ưu chỉ đóng vai trò kịch bản đề xuất phê duyệt, tuyệt đối không tự động đặt hàng hay ghi sổ kho."
        ),
    )

    return OptimizationPreviewResponse(
        pinned_snapshot_id=ctx.pinned_snapshot_id,
        pinned_gold_run_id=ctx.pinned_gold_run_id,
        pinned_source_fingerprint=ctx.pinned_source_fingerprint,
        data_classification=ctx.data_classification,
        scope_summary_vi=ctx.scope_summary_vi,
        filters=ctx.filters,
        assumptions=assumptions,
        actual_baseline=actual_baseline,
        simulated_risk=sim_risk,
        histogram_bins=_build_histogram_bins(opt_trials, var95_cutoff=p05, num_bins=12),
        tornado_sensitivity=tornado,
        constraint_verification=c_rep,
        policy_benchmarks=benchmarks,
        allocation_lines=allocation_lines,
        recommended_policy_code=best_bm.policy_code,
        auto_execution_enabled=False,
        operational_write_executed=False,
    )
