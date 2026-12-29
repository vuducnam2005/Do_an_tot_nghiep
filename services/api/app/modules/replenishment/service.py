"""Deterministic inventory-position, transfer-vs-buy, budget-constrained replenishment service (REPLENISH-34)."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import math
import secrets
import threading
from typing import Any, Iterable

import duckdb
import numpy as np
import pandas as pd
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.core.business_time import vietnam_date
from app.core.config import Settings
from app.core.errors import (
    GoldDatasetNotReadyError,
    InvalidReplenishmentOperationError,
    LocationAccessDeniedError,
    ReplenishmentConflictError,
    ReplenishmentNotFoundError,
)
from app.ml.features import compute_causal_croston_sba
from app.ml.scoped import ScopedForecastRepository
from app.ml.scoped_schemas import ScopedForecastResponse
from app.ml.source import pin_active_snapshot
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.inventory.lot_flow import lot_stock_map, sellable_units
from app.modules.inventory.models import (
    StockBalance,
    StockCutoverRun,
    StockTransfer,
    StockTransferLine,
)
from app.modules.messaging.directive_sources import issue_for_plan
from app.modules.messaging.realtime import notify_messaging_subscribers
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import (
    OrgBusinessCalendarDay,
    OrgChannelLocationMapping,
    OrgLocation,
)
from app.modules.organization.service import ensure_org_baseline_for_namespace
from app.modules.products.models import Product
from app.modules.products.profitability import cost_note, hide_cost_without_permission
from app.modules.products.schemas import format_decimal_amount
from app.modules.purchasing.models import (
    PurchaseOrder,
    PurchaseOrderEvent,
    PurchaseOrderLine,
    Supplier,
    SupplierProductTerm,
)
from app.modules.recommendations.decision_schemas import (
    DecisionActionPlan,
    DecisionConfounderItem,
    DecisionEvidenceBundle,
    DecisionOutcomeDeltaSummary,
    DecisionRankingBreakdown,
    DecisionScopeFilters,
    DecisionWindowMetrics,
)
from app.modules.recommendations.models import (
    DecisionAuditEvent,
    DecisionOutcomeEvaluation,
    DecisionProposal,
    DecisionProposalVersion,
)
from app.modules.replenishment.models import (
    ReplenishmentPlan,
    ReplenishmentPlanEvent,
    ReplenishmentPlanLine,
    ReplenishmentPlanVersion,
)
from app.modules.replenishment.schemas import (
    AdjustReplenishmentPlanRequest,
    ApproveReplenishmentPlanRequest,
    CreateReplenishmentDraftsRequest,
    CreateReplenishmentPlanRequest,
    DashboardReplenishmentCandidateItem,
    DoubleCountIntegritySummary,
    EvaluateReplenishmentOutcomeRequest,
    ForecastScopeKind,
    GeneratedPurchaseOrderDraftSummary,
    GeneratedTransferDraftSummary,
    PriorityTierCode,
    REFERENCE_SHORTFALL_NOTE_VI,
    ReferenceShortfallBasis,
    RejectReplenishmentPlanRequest,
    ReplenishmentBlockingReason,
    ReplenishmentComputationResult,
    ReplenishmentEligibilityStatus,
    ReplenishmentEvaluatedLine,
    ReplenishmentHorizonDays,
    ReplenishmentLocationOption,
    ReplenishmentOutcomeSummary,
    ReplenishmentOverviewSummaryResponse,
    ReplenishmentPlanDetailResponse,
    ReplenishmentPlanEventItem,
    ReplenishmentPlansListResponse,
    ReplenishmentPlanSummaryItem,
    ReplenishmentPlanVersionItem,
    ReplenishmentPolicyAssumptions,
    ReplenishmentPolicyRequest,
    ReplenishmentRiskFlag,
    ReplenishmentWorkspaceResponse,
    RiskLevelCode,
    SERVICE_LEVEL_Z_FACTORS,
    ServiceLevelAssumptionOption,
    ServiceLevelCode,
    SubmitReplenishmentPlanRequest,
    UnitCostBasisSource,
)
from app.modules.sales.profiles import resolve_sales_source_profile

MIN_STORE_SKU_OBSERVED_DAYS = 14
MIN_STORE_SKU_ACTIVE_SALES_DAYS = 5
INTERNAL_TRANSFER_LEAD_TIME_DAYS = 1

NO_AUTO_ORDER_DISCLOSURE_VI = (
    "Hệ thống không tự động gửi đơn đặt hàng cho nhà cung cấp và không tự động xuất chuyển kho. "
    "Sau khi quản lý rà soát, điều chỉnh và phê duyệt, hệ thống chỉ sinh đơn mua hàng nháp (DMH-...) "
    "và phiếu chuyển kho nháp (CK-...) có chống tạo trùng để bộ phận mua hàng/kho kiểm duyệt bước tiếp theo."
)

SAME_SCOPE_FORECAST_DISCLOSURE_VI = (
    "Đề xuất bổ sung chỉ sử dụng dự báo sản lượng (đơn vị hàng tồn) đúng cùng phạm vi địa điểm – mặt hàng "
    "hoặc cấp chuỗi; tuyệt đối không chia dự báo doanh thu xuống mặt hàng và tự động từ chối gợi ý số lượng "
    "khi thiếu ánh xạ kênh bán, lịch sử sản lượng hoặc điều khoản cung ứng."
)

OUTCOME_DISCLOSURE_VI = (
    "Theo dõi kết quả sau phê duyệt đối chiếu tỷ lệ thực nhận trên các đơn mua/phiếu chuyển kho nháp đã sinh "
    "cùng biến động sản lượng bán trước–sau trên cửa sổ ngày không chồng lấn (quan sát trước–sau phi nhân quả); "
    "không diễn giải là tác động nhân quả có nhóm đối chứng."
)

SERVICE_LEVEL_OPTIONS: list[ServiceLevelAssumptionOption] = [
    ServiceLevelAssumptionOption(
        code="SL_80",
        label_vi="Mức đệm an toàn chuẩn (80% — z = 0,8416)",
        nominal_coverage_pct=80,
        safety_factor_z="0.8416",
        assumption_note_vi="Giả định đệm sai số dự báo mức tiết kiệm vốn (z = 0,8416); không phải cam kết tỷ lệ đủ hàng tuyệt đối.",
    ),
    ServiceLevelAssumptionOption(
        code="SL_90",
        label_vi="Mức đệm an toàn cân bằng (90% — z = 1,2816)",
        nominal_coverage_pct=90,
        safety_factor_z="1.2816",
        assumption_note_vi="Giả định đệm sai số dự báo cân bằng vận hành bán lẻ (z = 1,2816); không phải cam kết tỷ lệ đủ hàng tuyệt đối.",
    ),
    ServiceLevelAssumptionOption(
        code="SL_95",
        label_vi="Mức đệm an toàn cao (95% — z = 1,6449)",
        nominal_coverage_pct=95,
        safety_factor_z="1.6449",
        assumption_note_vi="Giả định đệm sai số dự báo ưu tiên hạn chế đứt hàng (z = 1,6449); yêu cầu vốn tồn kho cao hơn.",
    ),
]


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _gen_code(prefix: str, now: datetime) -> str:
    return f"{prefix}-{now.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"


def _round_vnd_int(val: Decimal | int) -> Decimal:
    return Decimal(val).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _fmt_vnd_int(val: Decimal | int) -> str:
    return str(int(_round_vnd_int(val)))


def _clamp_dec(val: Decimal, low: Decimal, high: Decimal) -> Decimal:
    return max(low, min(high, val))


def _resolve_user_names(session: Session, user_ids: Iterable[int | None]) -> dict[int, str]:
    ids = sorted({int(uid) for uid in user_ids if uid is not None})
    if not ids:
        return {}
    rows = session.execute(
        select(AuthUser.id, AuthUser.display_name, AuthUser.username).where(AuthUser.id.in_(ids))
    ).all()
    return {int(uid): (dname or uname) for uid, dname, uname in rows}


@dataclass(frozen=True)
class _ForecastSignal:
    ready: bool
    scope_kind: ForecastScopeKind
    blocking_reason: ReplenishmentBlockingReason | None
    model_type: str | None
    horizon_days: int
    step_forecasts: tuple[float, ...]
    window_total_units: float | None
    daily_rate: float | None
    daily_sd: float | None
    wape_pct: float | None
    is_intermittent: bool


_LINE_GROUP_BY_STATUS = {
    "ABSTAINED_MISSING_INPUTS": "missing",
    "SUFFICIENT_INVENTORY_POSITION": "enough",
}


@dataclass
class _DraftCandidate:
    dest_loc: OrgLocation
    prod: Product
    cat_name: str
    base_unit: str
    on_hand_qty: int
    reserved_qty: int
    sellable_qty: int
    inbound_in_transit_qty: int
    confirmed_open_po_qty: int
    open_draft_po_qty: int
    open_draft_transfer_qty: int
    inventory_position_qty: int
    verified_wavg_cost: Decimal | None
    has_unverified_opening_cost: bool
    has_overdue_open_po: bool
    forecast: _ForecastSignal
    term: SupplierProductTerm | None
    supplier: Supplier | None
    eligibility_status: ReplenishmentEligibilityStatus
    blocking_reasons: list[ReplenishmentBlockingReason]
    lead_time_days: int | None = None
    protection_window_days: int | None = None
    configured_safety_stock: int | None = None
    computed_buffer_safety_stock: int | None = None
    effective_safety_stock: int | None = None
    target_stock_level: int | None = None
    raw_shortage_base_qty: int | None = None
    donor_loc: OrgLocation | None = None
    donor_surplus_before: int | None = None
    suggested_transfer_base_qty: int | None = None
    unconstrained_buy_purchase_qty: int | None = None
    suggested_buy_purchase_qty: int | None = None
    suggested_buy_base_qty: int | None = None
    rounding_uplift_base_qty: int | None = None
    unit_cost_source: UnitCostBasisSource = "UNAVAILABLE"
    contract_purchase_price: Decimal | None = None
    estimated_buy_cost_vnd: Decimal | None = None
    priority_score: Decimal = Decimal("0.00")
    priority_tier: PriorityTierCode = "P3_MODERATE"
    risk_level: RiskLevelCode = "LOW"
    risk_flags: list[ReplenishmentRiskFlag] | None = None
    explanation_vi: str = ""
    reference_shortfall_units: int | None = None
    reference_shortfall_basis: ReferenceShortfallBasis | None = None


def _build_policy_assumptions(
    *,
    scope_mode: str,
    review_horizon_days: ReplenishmentHorizonDays,
    target_service_level: ServiceLevelCode,
    budget_cap_vnd: Decimal | None,
    include_open_drafts: bool,
    allow_transfer_first: bool,
) -> ReplenishmentPolicyAssumptions:
    z_dec = SERVICE_LEVEL_Z_FACTORS[target_service_level]
    ip_formula = (
        "Vị thế tồn kho hiệu dụng (đơn vị tồn) = (Tồn thực tế tại quầy - Đã giữ chỗ) "
        "+ Hàng đang vận chuyển đến + Đơn mua đã duyệt chờ nhận (tính đúng 1 lần)"
        + (
            " + Đơn mua/chuyển kho nháp đang mở"
            if include_open_drafts
            else ""
        )
    )
    target_formula = (
        f"Cửa sổ bảo vệ P = Kỳ rà soát ({review_horizon_days} ngày) + Thời gian giao hàng L (ngày); "
        f"Tồn an toàn hiệu dụng = max(Tồn an toàn điều khoản, ceil({z_dec} × độ lệch chuẩn ngày × sqrt(P))); "
        "Mức tồn mục tiêu S = ceil(Dự báo sản lượng trong P ngày + Tồn an toàn hiệu dụng)."
    )
    round_formula = (
        "Thiếu hụt thuần = max(0, S - Vị thế tồn kho); "
        + (
            "ưu tiên phân bổ từ kho/cửa hàng có tồn dư vượt ngưỡng tự bảo vệ trước, "
            if allow_transfer_first
            else "không phân bổ điều chuyển nội bộ, "
        )
        + "phần mua ngoài quy đổi theo hệ số đóng gói và làm tròn lên theo mức đặt tối thiểu & bội số đặt hàng; "
        + (
            f"áp trần ngân sách {_fmt_vnd_int(budget_cap_vnd)} VND theo thứ tự điểm ưu tiên giảm dần."
            if budget_cap_vnd is not None
            else "không giới hạn trần ngân sách."
        )
    )
    return ReplenishmentPolicyAssumptions(
        scope_mode=scope_mode,  # type: ignore[arg-type]
        review_horizon_days=review_horizon_days,
        target_service_level=target_service_level,
        safety_factor_z=str(z_dec),
        budget_cap_vnd=_fmt_vnd_int(budget_cap_vnd) if budget_cap_vnd is not None else None,
        include_open_drafts_in_position=include_open_drafts,
        allow_internal_transfer_before_buy=allow_transfer_first,
        inventory_position_formula_vi=ip_formula,
        target_stock_formula_vi=target_formula,
        rounding_and_budget_formula_vi=round_formula,
    )


def _forecast_store_sku_quantity_causal(
    y: np.ndarray,
    *,
    horizon: int,
) -> tuple[str, tuple[float, ...], float, float | None, bool]:
    """Causal walk-forward quantity forecaster on a single (location, product) daily UNITS series.

    Strictly uses observations <= origin t0 (zero future leakage) and never touches revenue.
    Returns (champion_name, h_step_forecasts, residual_daily_sd, val_wape_pct, is_intermittent).
    """
    n = int(len(y))
    nonzero_cnt = int(np.sum(y > 0))
    nonzero_ratio = nonzero_cnt / n if n > 0 else 0.0
    is_intermittent = nonzero_ratio < 0.60

    def _pred_candidate(cand: str, hist: np.ndarray, h_steps: int) -> np.ndarray:
        m = len(hist)
        if cand == "croston_sba":
            tail = hist[max(0, m - 28) :]
            rate = max(0.0, float(compute_causal_croston_sba(tail, alpha=0.20)))
            return np.full(h_steps, rate, dtype=float)
        if cand == "moving_average":
            tail = hist[max(0, m - 7) :]
            rate = max(0.0, float(np.mean(tail)))
            return np.full(h_steps, rate, dtype=float)
        if cand == "seasonal_naive" and m >= 7:
            last7 = hist[m - 7 : m]
            return np.array([max(0.0, float(last7[(step) % 7])) for step in range(h_steps)], dtype=float)
        return np.full(h_steps, max(0.0, float(hist[-1])), dtype=float)

    candidates = ["croston_sba", "moving_average", "seasonal_naive", "naive"]
    eval_step_len = min(horizon, max(1, n - 8))
    max_origin = n - eval_step_len - 1
    min_origin = max(6, max_origin - 6)
    origins = list(range(min_origin, max_origin + 1)) if max_origin >= 6 else [n - 2]

    best_cand = "croston_sba" if is_intermittent else "moving_average"
    best_mae = float("inf")
    best_sq_errors: list[float] = []
    best_abs_sum = 0.0
    best_act_sum = 0.0

    for cand in candidates:
        abs_errs: list[float] = []
        sq_errs: list[float] = []
        act_vals: list[float] = []
        for t0 in origins:
            hist_slice = y[: t0 + 1]
            actual_future = y[t0 + 1 : t0 + 1 + eval_step_len]
            if len(actual_future) == 0:
                continue
            preds = _pred_candidate(cand, hist_slice, len(actual_future))
            diffs = actual_future - preds
            abs_errs.extend(np.abs(diffs).tolist())
            sq_errs.extend((diffs**2).tolist())
            act_vals.extend(actual_future.tolist())
        if not abs_errs:
            continue
        mae = float(np.mean(abs_errs))
        # Slight tie-breaker preference for Croston-SBA on intermittent series
        adj_mae = mae * (0.995 if (is_intermittent and cand == "croston_sba") else 1.0)
        if adj_mae < best_mae:
            best_mae = adj_mae
            best_cand = cand
            best_sq_errors = sq_errs
            best_abs_sum = float(np.sum(abs_errs))
            best_act_sum = float(np.sum(act_vals))

    final_preds = _pred_candidate(best_cand, y, horizon)
    daily_sd = float(np.sqrt(np.mean(best_sq_errors))) if best_sq_errors else float(np.std(y[-min(n, 14) :]))
    wape = round((best_abs_sum / best_act_sum) * 100.0, 2) if best_act_sum > 0 else None
    return (
        best_cand,
        tuple(round(max(0.0, float(v)), 4) for v in final_preds.tolist()),
        round(max(0.0, daily_sd), 4),
        wape,
        is_intermittent,
    )


_STORE_FORECAST_CACHE_LOCK = threading.Lock()
_STORE_FORECAST_CACHE_MAX = 24
_STORE_FORECAST_CACHE: OrderedDict[
    tuple[Any, ...], tuple[dict[tuple[int, str], _ForecastSignal], set[int]]
] = OrderedDict()


def _load_forecast_context(
    session: Session,
    *,
    settings: Settings,
    source_namespace: str,
    scope_mode: str,
    horizon: ReplenishmentHorizonDays,
    locations_by_id: dict[int, OrgLocation],
    verified_channels_by_loc_id: dict[int, tuple[str, ...]],
    external_product_id: str | None = None,
) -> tuple[
    str | None,
    str | None,
    str | None,
    dict[tuple[int, str], _ForecastSignal],
    dict[str, _ForecastSignal],
    set[int],
]:
    """Load snapshot identity and strictly same-scope QUANTITY forecasts (UNITS only, zero revenue usage).

    A sale belongs to the location recorded on it. Only sales without one fall back to the verified channel mapping.
    The last element is the set of locations whose sales carry their own location.
    """
    scoped_svc = ScopedForecastRepository(settings=settings)
    loaded_suite = scoped_svc.load_verified_suite()
    suite_run_id = loaded_suite[1].get("suite_run_id") if loaded_suite is not None else None

    try:
        snapshot = pin_active_snapshot(settings)
    except (GoldDatasetNotReadyError, ValueError):
        return None, None, suite_run_id, {}, {}, set()

    snap_id = snapshot.manifest.snapshot_id or snapshot.manifest.gold_run_id
    snap_fp = snapshot.manifest.data_fingerprint

    # 1. Chain-level product quantity forecasts from FORECAST-33B verified suite
    chain_signals: dict[str, _ForecastSignal] = {}
    if scope_mode == "CHAIN_SKU":
        if loaded_suite is not None and loaded_suite[1].get("data_fingerprint") == snap_fp:
            run_dir, suite_manifest = loaded_suite
            slots = suite_manifest.get("slots", {})
            for skey, slot_meta in slots.items():
                if not isinstance(slot_meta, dict):
                    continue
                if (
                    slot_meta.get("scope_type") != "product"
                    or slot_meta.get("target_metric") != "quantity"
                    or int(slot_meta.get("horizon") or 0) != int(horizon)
                ):
                    continue
                ext_pid = str(slot_meta.get("segment_key") or "").strip()
                if not ext_pid:
                    continue
                if slot_meta.get("status") != "READY":
                    chain_signals[ext_pid] = _ForecastSignal(
                        ready=False,
                        scope_kind="PRODUCT_CHAIN_QUANTITY",
                        blocking_reason="INSUFFICIENT_QUANTITY_FORECAST_HISTORY",
                        model_type=None,
                        horizon_days=horizon,
                        step_forecasts=(),
                        window_total_units=None,
                        daily_rate=None,
                        daily_sd=None,
                        wape_pct=None,
                        is_intermittent=False,
                    )
                    continue
                try:
                    slot_dir = scoped_svc._verify_slot_artifacts(run_dir, slot_meta)
                    fc = ScopedForecastResponse.model_validate_json(
                        (slot_dir / "forecast.json").read_text(encoding="utf-8")
                    )
                    if fc.target_metric != "quantity" or fc.unit_code != "UNITS" or not fc.predictions:
                        continue
                    wape_val: float | None = None
                    if fc.holdout_wape is not None:
                        raw_wape = float(fc.holdout_wape)
                        wape_val = round(raw_wape * 100.0 if raw_wape <= 2.0 else raw_wape, 2)
                    steps = tuple(max(0.0, float(pt.predicted_value)) for pt in fc.predictions)
                    tot_u = round(sum(steps), 2)
                    d_rate = round(tot_u / len(steps), 4)
                    # Derive daily SD from split-conformal bounds (nominal ~80% -> z=1.2816) or historical context
                    widths = [
                        max(0.0, float(pt.upper_bound) - float(pt.lower_bound)) / (2.0 * 1.2816)
                        for pt in fc.predictions
                        if pt.upper_bound is not None and pt.lower_bound is not None
                    ]
                    if widths:
                        d_sd = round(float(np.mean(widths)), 4)
                    elif fc.historical_context:
                        d_sd = round(
                            float(np.std([float(h.actual_value) for h in fc.historical_context])),
                            4,
                        )
                    else:
                        d_sd = 0.0
                    chain_signals[ext_pid] = _ForecastSignal(
                        ready=True,
                        scope_kind="PRODUCT_CHAIN_QUANTITY",
                        blocking_reason=None,
                        model_type=str(fc.model_type.value if fc.model_type else "scoped_quantity"),
                        horizon_days=horizon,
                        step_forecasts=steps,
                        window_total_units=tot_u,
                        daily_rate=d_rate,
                        daily_sd=d_sd,
                        wape_pct=wape_val,
                        is_intermittent=fc.demand_regime in ("intermittent", "lumpy", "low_count_sparse"),
                    )
                except Exception:
                    continue

    # 2. Store-SKU same-scope quantity forecasts from Silver valid_sales.parquet (ONLY quantity column read!)
    store_signals: dict[tuple[int, str], _ForecastSignal] = {}
    direct_loc_ids: set[int] = set()
    if snapshot.silver_valid_parquet is not None and snapshot.silver_valid_parquet.is_file():
        closed_global: set[date] = set()
        closed_by_loc: dict[int, set[date]] = {}
        for cday in session.scalars(
            select(OrgBusinessCalendarDay).where(
                OrgBusinessCalendarDay.source_namespace == source_namespace,
                OrgBusinessCalendarDay.day_status.in_(("CLOSED", "HOLIDAY")),
            )
        ).all():
            if cday.location_id is None:
                closed_global.add(cday.calendar_date)
            else:
                closed_by_loc.setdefault(int(cday.location_id), set()).add(cday.calendar_date)

        # The forecasts only change with the snapshot, the calendar or the location mapping, not with stock
        cache_key = (
            str(snapshot.silver_valid_parquet),
            snapshot.silver_valid_parquet.stat().st_mtime_ns,
            snap_fp,
            int(horizon),
            external_product_id,
            tuple(sorted((loc_id, loc.public_id) for loc_id, loc in locations_by_id.items())),
            tuple(sorted(verified_channels_by_loc_id.items())),
            frozenset(closed_global),
            tuple(sorted((loc_id, frozenset(days)) for loc_id, days in closed_by_loc.items())),
        )
        with _STORE_FORECAST_CACHE_LOCK:
            cached = _STORE_FORECAST_CACHE.get(cache_key)
            if cached is not None:
                _STORE_FORECAST_CACHE.move_to_end(cache_key)
        if cached is not None:
            return snap_id, snap_fp, suite_run_id, cached[0], chain_signals, cached[1]

        con = duckdb.connect(":memory:")
        try:
            daily_bounds = con.execute(
                "SELECT CAST(MIN(date) AS DATE), CAST(MAX(date) AS DATE) FROM read_parquet(?)",
                [str(snapshot.daily_parquet)],
            ).fetchone()
            if daily_bounds and daily_bounds[0] and daily_bounds[1]:
                store_start: date = daily_bounds[0]
                store_end: date = daily_bounds[1]
                span = (store_end - store_start).days + 1
                all_dates = np.array(
                    [store_start + timedelta(days=i) for i in range(span)],
                    dtype=object,
                )

                silver_cols = {
                    str(col[0])
                    for col in con.execute(
                        "DESCRIBE SELECT * FROM read_parquet(?)", [str(snapshot.silver_valid_parquet)]
                    ).fetchall()
                }
                loc_expr = (
                    "COALESCE(TRIM(CAST(location_id AS VARCHAR)), '')" if "location_id" in silver_cols else "''"
                )
                pid_filter = "AND TRIM(CAST(product_id AS VARCHAR)) = ?" if external_product_id else ""
                chan_sku_df = con.execute(
                    f"""
                    SELECT
                        {loc_expr} AS location_id,
                        COALESCE(TRIM(CAST(channel AS VARCHAR)), '') AS channel,
                        TRIM(CAST(product_id AS VARCHAR)) AS product_id,
                        CAST(order_date AS DATE) AS date,
                        CAST(COALESCE(SUM(quantity), 0) AS BIGINT) AS quantity
                    FROM read_parquet(?)
                    WHERE product_id IS NOT NULL AND TRIM(CAST(product_id AS VARCHAR)) <> ''
                      {pid_filter}
                    GROUP BY 1, 2, 3, 4
                    ORDER BY 1 ASC, 2 ASC, 3 ASC, 4 ASC
                    """,
                    [str(snapshot.silver_valid_parquet)] + ([external_product_id] if external_product_id else []),
                ).df()
                direct_pubs = {
                    str(row[0])
                    for row in con.execute(
                        f"SELECT DISTINCT {loc_expr} FROM read_parquet(?)", [str(snapshot.silver_valid_parquet)]
                    ).fetchall()
                    if row[0]
                }
                direct_loc_ids = {
                    loc_id for loc_id, loc in locations_by_id.items() if loc.public_id in direct_pubs
                }

                if not chan_sku_df.empty:
                    chan_sku_df["date"] = pd.to_datetime(chan_sku_df["date"]).dt.date
                    for loc_id, loc in locations_by_id.items():
                        chans = verified_channels_by_loc_id.get(loc_id, ())
                        if not chans and loc_id not in direct_loc_ids:
                            continue
                        loc_sub = chan_sku_df[
                            (chan_sku_df["location_id"] == loc.public_id)
                            | ((chan_sku_df["location_id"] == "") & chan_sku_df["channel"].isin(chans))
                        ]
                        if loc_sub.empty:
                            continue

                        # Check store-level active dates vs business calendar
                        loc_active_dates = set(loc_sub[loc_sub["quantity"] > 0]["date"].tolist())
                        if not loc_active_dates:
                            continue
                        loc_first = min(loc_active_dates)
                        loc_closed = closed_global | closed_by_loc.get(loc_id, set())
                        # Aggregate per (product_id, date) for this store
                        sku_daily = (
                            loc_sub.groupby(["product_id", "date"], as_index=False)["quantity"]
                            .sum()
                        )
                        for ext_pid, grp in sku_daily.groupby("product_id", sort=False):
                            ext_pid_str = str(ext_pid)
                            pos_grp = grp[grp["quantity"] > 0]
                            if pos_grp.empty:
                                continue
                            first_act: date = max(loc_first, pos_grp["date"].min())
                            in_life_mask = all_dates >= first_act
                            in_life_dates = all_dates[in_life_mask]
                            obs_days = int(len(in_life_dates))
                            act_days = int(len(pos_grp))
                            if (
                                obs_days < MIN_STORE_SKU_OBSERVED_DAYS
                                or act_days < MIN_STORE_SKU_ACTIVE_SALES_DAYS
                            ):
                                store_signals[(loc_id, ext_pid_str)] = _ForecastSignal(
                                    ready=False,
                                    scope_kind="STORE_PRODUCT_QUANTITY",
                                    blocking_reason="INSUFFICIENT_QUANTITY_FORECAST_HISTORY",
                                    model_type=None,
                                    horizon_days=horizon,
                                    step_forecasts=(),
                                    window_total_units=None,
                                    daily_rate=None,
                                    daily_sd=None,
                                    wape_pct=None,
                                    is_intermittent=True,
                                )
                                continue

                            q_map = dict(zip(grp["date"].tolist(), grp["quantity"].tolist()))
                            # Respect closed days by not distorting active series; build contiguous daily demand spine
                            y_arr = np.array(
                                [
                                    0.0 if d in loc_closed else float(q_map.get(d, 0))
                                    for d in in_life_dates.tolist()
                                ],
                                dtype=float,
                            )
                            champ, steps, d_sd, wape_pct, is_interm = _forecast_store_sku_quantity_causal(
                                y_arr, horizon=int(horizon)
                            )
                            tot_u = round(float(sum(steps)), 2)
                            d_rate = round(tot_u / len(steps), 4)
                            store_signals[(loc_id, ext_pid_str)] = _ForecastSignal(
                                ready=True,
                                scope_kind="STORE_PRODUCT_QUANTITY",
                                blocking_reason=None,
                                model_type=champ,
                                horizon_days=horizon,
                                step_forecasts=steps,
                                window_total_units=tot_u,
                                daily_rate=d_rate,
                                daily_sd=d_sd,
                                wape_pct=wape_pct,
                                is_intermittent=is_interm,
                            )
        finally:
            con.close()

        with _STORE_FORECAST_CACHE_LOCK:
            _STORE_FORECAST_CACHE[cache_key] = (store_signals, direct_loc_ids)
            while len(_STORE_FORECAST_CACHE) > _STORE_FORECAST_CACHE_MAX:
                _STORE_FORECAST_CACHE.popitem(last=False)

    return snap_id, snap_fp, suite_run_id, store_signals, chain_signals, direct_loc_ids


def _compute_protection_demand(signal: _ForecastSignal, protection_days: int) -> float:
    if protection_days <= 0 or not signal.step_forecasts:
        return 0.0
    steps = signal.step_forecasts
    if protection_days <= len(steps):
        return float(sum(steps[:protection_days]))
    extra_days = protection_days - len(steps)
    rate = float(signal.daily_rate or 0.0)
    return float(sum(steps)) + extra_days * rate


def _score_candidate_priority_and_risk(
    *,
    eligible_actionable: bool,
    abstained: bool,
    sellable_qty: int,
    inventory_position_qty: int,
    daily_demand_rate: float | None,
    raw_shortage_qty: int | None,
    target_stock_qty: int | None,
    rounding_uplift_qty: int | None,
    is_intermittent: bool,
    contract_base_cost: Decimal | None,
    verified_wavg_cost: Decimal | None,
    has_unverified_opening: bool,
    has_overdue_po: bool,
    budget_deferred_or_trimmed: bool,
) -> tuple[Decimal, PriorityTierCode, RiskLevelCode, list[ReplenishmentRiskFlag]]:
    flags: list[ReplenishmentRiskFlag] = []
    days_cover = (
        (sellable_qty / daily_demand_rate)
        if (daily_demand_rate is not None and daily_demand_rate > 0.01)
        else None
    )
    if sellable_qty == 0 or (days_cover is not None and days_cover <= 2.0):
        if eligible_actionable or abstained:
            flags.append("STOCKOUT_IMMINENT")
    if is_intermittent:
        flags.append("INTERMITTENT_OR_SPARSE_DEMAND")
    if (
        rounding_uplift_qty is not None
        and raw_shortage_qty is not None
        and raw_shortage_qty > 0
        and rounding_uplift_qty > max(3, int(math.ceil(raw_shortage_qty * 0.5)))
    ):
        flags.append("HIGH_MOQ_OR_MULTIPLE_ROUNDING_UPLIFT")
    if (
        contract_base_cost is not None
        and verified_wavg_cost is not None
        and verified_wavg_cost > Decimal("0")
        and contract_base_cost > (verified_wavg_cost * Decimal("1.15"))
    ):
        flags.append("CONTRACT_PRICE_ABOVE_VERIFIED_AVG_COST")
    if has_unverified_opening:
        flags.append("UNVERIFIED_OPENING_STOCK_COST")
    if has_overdue_po:
        flags.append("OPEN_OVERDUE_SUPPLIER_PO")
    if budget_deferred_or_trimmed:
        flags.append("BUDGET_TRIMMED_OR_DEFERRED")

    if abstained:
        base_score = Decimal("35.00") if "STOCKOUT_IMMINENT" in flags else Decimal("20.00")
        risk: RiskLevelCode = "HIGH" if "STOCKOUT_IMMINENT" in flags else "MEDIUM"
        return base_score, "P3_MODERATE", risk, flags

    if not eligible_actionable or not raw_shortage_qty or raw_shortage_qty <= 0:
        return Decimal("12.00"), "P3_MODERATE", "LOW", flags

    # Deterministic priority score in [0, 100] (NEVER a probability of success!)
    shortage_ratio = (
        min(Decimal("1.0"), Decimal(raw_shortage_qty) / Decimal(max(1, target_stock_qty or 1)))
    )
    urgency = Decimal("92") if "STOCKOUT_IMMINENT" in flags else (
        Decimal("76") if (days_cover is not None and days_cover <= 5.0) else Decimal("58")
    )
    impact = _clamp_dec(Decimal("35") + shortage_ratio * Decimal("60"), Decimal("0"), Decimal("100"))
    evidence_score = Decimal("92") if not has_unverified_opening else Decimal("78")
    penalty = Decimal("0")
    if "HIGH_MOQ_OR_MULTIPLE_ROUNDING_UPLIFT" in flags:
        penalty += Decimal("12")
    if "OPEN_OVERDUE_SUPPLIER_PO" in flags:
        penalty += Decimal("10")
    if "INTERMITTENT_OR_SPARSE_DEMAND" in flags:
        penalty += Decimal("8")

    score = _clamp_dec(
        Decimal("0.45") * impact
        + Decimal("0.40") * urgency
        + Decimal("0.15") * evidence_score
        - Decimal("0.35") * penalty,
        Decimal("5"),
        Decimal("99"),
    ).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

    tier: PriorityTierCode = (
        "P1_CRITICAL"
        if score >= Decimal("75")
        else ("P2_HIGH" if score >= Decimal("50") else "P3_MODERATE")
    )
    risk_lvl: RiskLevelCode = (
        "HIGH"
        if ("STOCKOUT_IMMINENT" in flags or "OPEN_OVERDUE_SUPPLIER_PO" in flags or len(flags) >= 3)
        else ("MEDIUM" if len(flags) >= 1 else "LOW")
    )
    return score, tier, risk_lvl, flags


def _BlockingReasonLabelVi(code: ReplenishmentBlockingReason) -> str:
    labels: dict[ReplenishmentBlockingReason, str] = {
        "STOCK_LEDGER_NOT_APPLIED": "chưa áp dụng Mở sổ tồn kho đầu kỳ",
        "PRODUCT_INACTIVE": "mặt hàng đang ngừng kinh doanh",
        "UNKNOWN_SYSTEM_LOCATION": "đơn vị thuộc nhóm hệ thống chưa xác định địa điểm",
        "MISSING_VERIFIED_LOCATION_MAPPING": "cửa hàng chưa có ánh xạ kênh bán đã xác minh để tính dự báo cùng phạm vi",
        "INSUFFICIENT_QUANTITY_FORECAST_HISTORY": "chưa đủ lịch sử ngày bán sản lượng để dự báo tin cậy",
        "FORECAST_NOT_READY_OR_MISMATCH": "bộ dự báo sản lượng cấp chuỗi chưa huấn luyện hoặc lệch phiên bản dữ liệu",
        "MISSING_SUPPLIER_TERMS": "chưa khai báo điều khoản nhà cung cấp (thời gian giao, mức đặt tối thiểu, quy đổi đơn vị, giá nhập)",
        "UNEXPLAINED_STORE_CALENDAR_GAPS": "chuỗi ngày cửa hàng thiếu dữ liệu chưa có lịch nghỉ xác nhận",
    }
    return labels.get(code, code)


def compute_replenishment_evaluation(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: ReplenishmentPolicyRequest,
    skip_lines_without_evidence: bool = False,
    ensure_baseline: bool = True,
    lines_per_group: int | None = None,
) -> ReplenishmentComputationResult:
    """Pure read-only replenishment & transfer-vs-buy computation (zero DB mutations).

    `skip_lines_without_evidence` leaves out the lines that have neither a usable forecast nor a stock below its
    threshold, so a whole-chain read does not build tens of thousands of lines that say nothing.
    `ensure_baseline=False` is for a caller inside its own transaction: creating the branch baseline commits, which
    would release the caller's locks halfway.
    `lines_per_group` returns only the first lines of each group (to order, missing inputs, enough stock); the totals
    still describe everything in scope. A whole chain would otherwise be 100 MB of lines.
    """
    ns = resolve_sales_source_profile(settings, None).source_namespace
    if ensure_baseline:
        ensure_org_baseline_for_namespace(session, source_namespace=ns, settings=settings)
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )

    if scope.enforced and not scope.has_all_access and payload.scope_mode == "CHAIN_SKU":
        raise LocationAccessDeniedError(
            "Tài khoản giới hạn theo chi nhánh không được lập kế hoạch bổ sung cấp toàn chuỗi."
        )

    all_locs = session.scalars(
        select(OrgLocation)
        .where(OrgLocation.source_namespace == ns, OrgLocation.status == "ACTIVE")
        .order_by(OrgLocation.id.asc())
    ).all()
    locs_by_id = {int(l.id): l for l in all_locs}
    locs_by_pub = {l.public_id: l for l in all_locs}

    if payload.target_location_id:
        target_loc = locs_by_pub.get(payload.target_location_id.strip())
        if target_loc is None:
            raise ReplenishmentNotFoundError("Không tìm thấy kho hoặc cửa hàng đích đã chọn.")
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, target_loc.public_id)
        eval_locs = [target_loc]
    else:
        eval_locs = [
            l
            for l in all_locs
            if not l.is_system_unknown
            and (
                not scope.enforced
                or scope.has_all_access
                or l.id in scope.allowed_location_ids
            )
        ]

    # A branch account may ask the central warehouse for goods, so that surplus counts as a source.
    # Every other store outside its scope stays out.
    donor_locs = [
        l
        for l in all_locs
        if not l.is_system_unknown
        and (
            not scope.enforced
            or scope.has_all_access
            or l.id in scope.allowed_location_ids
            or l.location_type == "WAREHOUSE"
        )
    ]

    # Verified channel mappings per location
    verified_chans_by_loc: dict[int, list[str]] = {}
    for m in session.scalars(
        select(OrgChannelLocationMapping).where(
            OrgChannelLocationMapping.source_namespace == ns,
            OrgChannelLocationMapping.mapping_status == "VERIFIED",
            OrgChannelLocationMapping.location_id.is_not(None),
        )
    ).all():
        if m.location_id is not None:
            verified_chans_by_loc.setdefault(int(m.location_id), []).append(m.legacy_channel)
    verified_chans_tuple = {k: tuple(sorted(set(v))) for k, v in verified_chans_by_loc.items()}

    cutover_applied = (
        session.scalar(
            select(StockCutoverRun.id).where(
                StockCutoverRun.source_namespace == ns,
                StockCutoverRun.status == "APPLIED",
            )
        )
        is not None
    )

    prod_stmt = (
        select(Product)
        .options(joinedload(Product.category))
        .where(Product.source_namespace == ns)
        .order_by(Product.external_product_id.asc())
    )
    if payload.product_id:
        pref = payload.product_id.strip()
        prod_stmt = prod_stmt.where(
            or_(Product.public_id == pref, Product.external_product_id == pref)
        )
    all_prods = session.scalars(prod_stmt).unique().all()
    if payload.category:
        cat_cf = payload.category.strip().casefold()
        all_prods = [
            p
            for p in all_prods
            if (p.category.name if p.category else "Chưa phân loại").casefold() == cat_cf
        ]

    # Stock balances across all relevant locations (eval + donor, or all locations in CHAIN_SKU)
    balances_by_pair: dict[tuple[int, int], Any] = {}
    chain_balances_by_pid: dict[int, list[Any]] = {}
    blocked_lots = lot_stock_map(session, source_namespace=ns)
    if cutover_applied:
        # Plain columns: a whole-chain read touches tens of thousands of balances and changes none of them
        for b in session.execute(
            select(
                StockBalance.location_id,
                StockBalance.product_id,
                StockBalance.on_hand_quantity,
                StockBalance.reserved_quantity,
                StockBalance.reorder_level,
                StockBalance.inbound_in_transit_quantity,
                StockBalance.pending_po_inbound_quantity,
                StockBalance.verified_costed_quantity,
                StockBalance.verified_cost_pool_amount,
            ).where(StockBalance.source_namespace == ns)
        ).all():
            balances_by_pair[(int(b.location_id), int(b.product_id))] = b
            loc_obj = locs_by_id.get(int(b.location_id))
            if loc_obj is not None:
                chain_balances_by_pid.setdefault(int(b.product_id), []).append(b)

    # Reconcile open POs & separate DRAFT/SUBMITTED POs (zero double counting!)
    today_utc = vietnam_date(_utc_now())
    confirmed_po_by_pair: dict[tuple[int, int], int] = {}
    draft_po_by_pair: dict[tuple[int, int], int] = {}
    overdue_po_pairs: set[tuple[int, int]] = set()
    for po, pol in session.execute(
        select(PurchaseOrder, PurchaseOrderLine)
        .join(PurchaseOrderLine, PurchaseOrderLine.purchase_order_id == PurchaseOrder.id)
        .where(
            PurchaseOrder.source_namespace == ns,
            PurchaseOrder.status.in_(("DRAFT", "SUBMITTED", "APPROVED", "PARTIALLY_RECEIVED")),
        )
    ).all():
        pair_key = (int(po.destination_location_id), int(pol.product_id))
        if po.status in ("APPROVED", "PARTIALLY_RECEIVED"):
            confirmed_po_by_pair[pair_key] = confirmed_po_by_pair.get(pair_key, 0) + int(
                pol.remaining_base_qty
            )
            if po.expected_delivery_date < today_utc and int(pol.remaining_base_qty) > 0:
                overdue_po_pairs.add(pair_key)
        else:
            draft_po_by_pair[pair_key] = draft_po_by_pair.get(pair_key, 0) + int(
                pol.ordered_base_qty
            )

    open_po_reconciled = True
    for pair_key, bal in balances_by_pair.items():
        if int(bal.pending_po_inbound_quantity) != confirmed_po_by_pair.get(pair_key, 0):
            open_po_reconciled = False
            break

    # Separate DRAFT stock transfers (inbound to destination & outbound from donor)
    draft_trf_in_by_pair: dict[tuple[int, int], int] = {}
    draft_trf_out_by_pair: dict[tuple[int, int], int] = {}
    for trf, trfl in session.execute(
        select(StockTransfer, StockTransferLine)
        .join(StockTransferLine, StockTransferLine.transfer_id == StockTransfer.id)
        .where(
            StockTransfer.source_namespace == ns,
            StockTransfer.status == "DRAFT",
        )
    ).all():
        in_key = (int(trf.destination_location_id), int(trfl.product_id))
        out_key = (int(trf.source_location_id), int(trfl.product_id))
        draft_trf_in_by_pair[in_key] = draft_trf_in_by_pair.get(in_key, 0) + int(trfl.requested_qty)
        draft_trf_out_by_pair[out_key] = draft_trf_out_by_pair.get(out_key, 0) + int(
            trfl.requested_qty
        )

    # Best active SupplierProductTerm per product (preferred first, then lowest base unit cost, then shortest lead time)
    best_term_by_pid: dict[int, tuple[SupplierProductTerm, Supplier]] = {}
    for term, sup in session.execute(
        select(SupplierProductTerm, Supplier)
        .join(Supplier, Supplier.id == SupplierProductTerm.supplier_id)
        .where(
            SupplierProductTerm.source_namespace == ns,
            SupplierProductTerm.is_active.is_(True),
            Supplier.status == "ACTIVE",
        )
        .order_by(
            SupplierProductTerm.is_preferred.desc(),
            (SupplierProductTerm.contract_unit_price / SupplierProductTerm.unit_conversion_factor).asc(),
            SupplierProductTerm.lead_time_days.asc(),
            SupplierProductTerm.id.asc(),
        )
    ).all():
        pid_int = int(term.product_id)
        if pid_int not in best_term_by_pid:
            best_term_by_pid[pid_int] = (term, sup)

    snap_id, snap_fp, suite_run_id, store_fc_map, chain_fc_map, direct_loc_ids = _load_forecast_context(
        session,
        settings=settings,
        source_namespace=ns,
        scope_mode=payload.scope_mode,
        horizon=payload.review_horizon_days,
        locations_by_id=locs_by_id,
        verified_channels_by_loc_id=verified_chans_tuple,
        external_product_id=(
            all_prods[0].external_product_id if payload.product_id and len(all_prods) == 1 else None
        ),
    )

    z_dec = SERVICE_LEVEL_Z_FACTORS[payload.target_service_level]
    z_float = float(z_dec)

    # Read from the products once: the loops below visit every product at every location
    facts = [
        (
            prod,
            int(prod.id),
            prod.external_product_id,
            prod.status == "ACTIVE",
            prod.category.name if prod.category else "Chưa phân loại",
            prod.unit or "Đơn vị",
            int(prod.reorder_point or 0),
        )
        for prod in all_prods
    ]

    def no_forecast(
        scope_kind: ForecastScopeKind, reason: ReplenishmentBlockingReason, *, is_intermittent: bool = False
    ) -> _ForecastSignal:
        return _ForecastSignal(
            ready=False,
            scope_kind=scope_kind,
            blocking_reason=reason,
            model_type=None,
            horizon_days=payload.review_horizon_days,
            step_forecasts=(),
            window_total_units=None,
            daily_rate=None,
            daily_sd=None,
            wape_pct=None,
            is_intermittent=is_intermittent,
        )

    no_chain_forecast = no_forecast("PRODUCT_CHAIN_QUANTITY", "FORECAST_NOT_READY_OR_MISMATCH")
    no_channel = no_forecast("UNAVAILABLE", "MISSING_VERIFIED_LOCATION_MAPPING")
    no_history = no_forecast("STORE_PRODUCT_QUANTITY", "INSUFFICIENT_QUANTITY_FORECAST_HISTORY", is_intermittent=True)

    # Precompute donor protection thresholds & free surplus per (donor_loc_id, product_id)
    donor_surplus: dict[tuple[int, int], int] = {}
    if cutover_applied and payload.scope_mode == "LOCATION" and payload.allow_internal_transfer_before_buy:
        for dloc in donor_locs:
            donor_pk = int(dloc.id)
            for _, pid_int, external_id, active, _, _, reorder_point in facts:
                if not active:
                    continue
                b = balances_by_pair.get((donor_pk, pid_int))
                if b is None:
                    continue
                sellable_d = sellable_units(b, blocked_lots)
                draft_out_d = draft_trf_out_by_pair.get((donor_pk, pid_int), 0)
                net_avail_d = max(0, sellable_d - draft_out_d)
                if net_avail_d <= 0:
                    continue

                fc_d = store_fc_map.get((donor_pk, external_id))
                term_pair = best_term_by_pid.get(pid_int)
                lead_d = int(term_pair[0].lead_time_days) if term_pair else INTERNAL_TRANSFER_LEAD_TIME_DAYS
                prot_d = int(payload.review_horizon_days) + lead_d
                if fc_d is not None and fc_d.ready:
                    dem_d = _compute_protection_demand(fc_d, prot_d)
                    ss_stat_d = int(
                        math.ceil(z_float * float(fc_d.daily_sd or 0.0) * math.sqrt(max(1, prot_d)))
                    )
                    ss_cfg_d = int(term_pair[0].safety_stock_units or 0) if term_pair else 0
                    keep_d = max(
                        int(math.ceil(dem_d + max(ss_cfg_d, ss_stat_d))),
                        int(b.reorder_level or 0),
                    )
                else:
                    # Warehouse or unmapped store: protect explicit reorder_level / reorder_point floor
                    keep_d = max(int(b.reorder_level or 0), reorder_point)
                surplus_d = max(0, net_avail_d - keep_d)
                if surplus_d > 0:
                    donor_surplus[(donor_pk, pid_int)] = surplus_d

    candidates: list[_DraftCandidate] = []
    for dest_loc in eval_locs:
        loc_int = int(dest_loc.id)
        for prod, pid_int, external_id, active, cat_name, base_unit, reorder_point in facts:
            if payload.scope_mode == "CHAIN_SKU":
                bals = chain_balances_by_pid.get(pid_int, [])
                on_hand = sum(int(x.on_hand_quantity) for x in bals)
                reserved = sum(int(x.reserved_quantity) for x in bals)
                sellable = sum(sellable_units(x, blocked_lots) for x in bals)
                # Note: at chain level, internal in-transit between own locations IS already owned in transit,
                # counted once via inbound_in_transit_quantity (never added to source on_hand since dispatch deducted it!)
                in_transit = sum(int(x.inbound_in_transit_quantity) for x in bals)
                conf_po = sum(
                    confirmed_po_by_pair.get((int(x.location_id), pid_int), int(x.pending_po_inbound_quantity))
                    for x in bals
                )
                draft_po = sum(
                    v for (lid, p_k), v in draft_po_by_pair.items() if p_k == pid_int
                )
                draft_trf = 0  # Internal transfer within chain does not add net external supply!
                ver_qty = sum(int(x.verified_costed_quantity) for x in bals)
                ver_pool = sum((Decimal(x.verified_cost_pool_amount) for x in bals), Decimal("0.00"))
                wavg_cost = (
                    (ver_pool / Decimal(ver_qty)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                    if ver_qty > 0
                    else None
                )
                has_unver = on_hand > ver_qty
                has_overdue = any(p_k == pid_int for (_, p_k) in overdue_po_pairs)
            else:
                bal = balances_by_pair.get((loc_int, pid_int))
                on_hand = int(bal.on_hand_quantity) if bal else 0
                reserved = int(bal.reserved_quantity) if bal else 0
                sellable = sellable_units(bal, blocked_lots)
                in_transit = int(bal.inbound_in_transit_quantity) if bal else 0
                conf_po = confirmed_po_by_pair.get(
                    (loc_int, pid_int),
                    int(bal.pending_po_inbound_quantity) if bal else 0,
                )
                draft_po = draft_po_by_pair.get((loc_int, pid_int), 0)
                draft_trf = draft_trf_in_by_pair.get((loc_int, pid_int), 0)
                wavg_cost = (
                    (Decimal(bal.verified_cost_pool_amount) / Decimal(bal.verified_costed_quantity)).quantize(
                        Decimal("0.0001"), rounding=ROUND_HALF_UP
                    )
                    if (bal is not None and int(bal.verified_costed_quantity) > 0)
                    else None
                )
                has_unver = bool(bal is not None and int(bal.on_hand_quantity) > int(bal.verified_costed_quantity))
                has_overdue = (loc_int, pid_int) in overdue_po_pairs

            inv_pos = (
                sellable
                + in_transit
                + conf_po
                + ((draft_po + draft_trf) if payload.include_open_drafts_in_position else 0)
            )

            blocking: list[ReplenishmentBlockingReason] = []
            if not cutover_applied:
                blocking.append("STOCK_LEDGER_NOT_APPLIED")
            if not active:
                blocking.append("PRODUCT_INACTIVE")
            if dest_loc.is_system_unknown:
                blocking.append("UNKNOWN_SYSTEM_LOCATION")

            # Resolve same-scope quantity forecast
            if payload.scope_mode == "CHAIN_SKU":
                fc_sig = chain_fc_map.get(external_id, no_chain_forecast)
                if not fc_sig.ready and fc_sig.blocking_reason:
                    blocking.append(fc_sig.blocking_reason)
            else:
                if loc_int not in verified_chans_tuple and loc_int not in direct_loc_ids:
                    fc_sig = no_channel
                    blocking.append("MISSING_VERIFIED_LOCATION_MAPPING")
                else:
                    fc_sig = store_fc_map.get((loc_int, external_id), no_history)
                    if not fc_sig.ready and fc_sig.blocking_reason:
                        blocking.append(fc_sig.blocking_reason)

            if skip_lines_without_evidence and blocking and payload.scope_mode == "LOCATION":
                floor = max(int(bal.reorder_level or 0), reorder_point) if bal is not None else 0
                if inv_pos >= floor:
                    continue

            term_pair = best_term_by_pid.get(pid_int)
            term = term_pair[0] if term_pair else None
            sup = term_pair[1] if term_pair else None

            cand = _DraftCandidate(
                dest_loc=dest_loc,
                prod=prod,
                cat_name=cat_name,
                base_unit=base_unit,
                on_hand_qty=on_hand,
                reserved_qty=reserved,
                sellable_qty=sellable,
                inbound_in_transit_qty=in_transit,
                confirmed_open_po_qty=conf_po,
                open_draft_po_qty=draft_po,
                open_draft_transfer_qty=draft_trf,
                inventory_position_qty=inv_pos,
                verified_wavg_cost=wavg_cost,
                has_unverified_opening_cost=has_unver,
                has_overdue_open_po=has_overdue,
                forecast=fc_sig,
                term=term,
                supplier=sup,
                eligibility_status="ABSTAINED_MISSING_INPUTS",
                blocking_reasons=blocking,
                unit_cost_source=(
                    "SUPPLIER_CONTRACT_TERM"
                    if term is not None
                    else ("VERIFIED_WEIGHTED_AVG_STOCK" if wavg_cost is not None else "UNAVAILABLE")
                ),
                contract_purchase_price=Decimal(term.contract_unit_price) if term is not None else None,
            )

            if blocking:
                p_score, p_tier, r_lvl, r_flags = _score_candidate_priority_and_risk(
                    eligible_actionable=False,
                    abstained=True,
                    sellable_qty=sellable,
                    inventory_position_qty=inv_pos,
                    daily_demand_rate=fc_sig.daily_rate,
                    raw_shortage_qty=None,
                    target_stock_qty=None,
                    rounding_uplift_qty=None,
                    is_intermittent=fc_sig.is_intermittent,
                    contract_base_cost=None,
                    verified_wavg_cost=wavg_cost,
                    has_unverified_opening=has_unver,
                    has_overdue_po=has_overdue,
                    budget_deferred_or_trimmed=False,
                )
                cand.priority_score = p_score
                cand.priority_tier = p_tier
                cand.risk_level = r_lvl
                cand.risk_flags = r_flags
                # A place that never held this item has no shortage of it
                if payload.scope_mode == "LOCATION" and bal is not None and active:
                    threshold = max(int(bal.reorder_level or 0), reorder_point)
                    if threshold > inv_pos:
                        cand.reference_shortfall_units = threshold - inv_pos
                        cand.reference_shortfall_basis = "STOCK_THRESHOLD"
                reasons_txt = "; ".join(_BlockingReasonLabelVi(b) for b in blocking)
                cand.explanation_vi = (
                    f"Chưa đề xuất số lượng bổ sung do {reasons_txt}. "
                    "Hệ thống giữ trống số lượng (không chia doanh thu hoặc ước đoán tham số thiếu)."
                )
                candidates.append(cand)
                continue

            # Forecast is READY! Check lead time & protection window
            lead_days = int(term.lead_time_days) if term is not None else INTERNAL_TRANSFER_LEAD_TIME_DAYS
            prot_days = int(payload.review_horizon_days) + lead_days
            dem_prot = _compute_protection_demand(fc_sig, prot_days)
            ss_cfg = int(term.safety_stock_units) if (term is not None and term.safety_stock_units is not None) else 0
            ss_stat = int(
                math.ceil(z_float * float(fc_sig.daily_sd or 0.0) * math.sqrt(max(1, prot_days)))
            )
            ss_eff = max(ss_cfg, ss_stat)
            target_level = int(math.ceil(dem_prot + ss_eff))
            raw_shortage = max(0, target_level - inv_pos)

            cand.lead_time_days = lead_days if term is not None else None
            cand.protection_window_days = prot_days
            cand.configured_safety_stock = ss_cfg if term is not None else None
            cand.computed_buffer_safety_stock = ss_stat
            cand.effective_safety_stock = ss_eff
            cand.target_stock_level = target_level
            cand.raw_shortage_base_qty = raw_shortage

            if raw_shortage == 0:
                cand.eligibility_status = "SUFFICIENT_INVENTORY_POSITION"
                cand.suggested_transfer_base_qty = 0
                cand.unconstrained_buy_purchase_qty = 0
                cand.suggested_buy_purchase_qty = 0
                cand.suggested_buy_base_qty = 0
                cand.rounding_uplift_base_qty = 0
                cand.estimated_buy_cost_vnd = Decimal("0")
                p_score, p_tier, r_lvl, r_flags = _score_candidate_priority_and_risk(
                    eligible_actionable=False,
                    abstained=False,
                    sellable_qty=sellable,
                    inventory_position_qty=inv_pos,
                    daily_demand_rate=fc_sig.daily_rate,
                    raw_shortage_qty=0,
                    target_stock_qty=target_level,
                    rounding_uplift_qty=0,
                    is_intermittent=fc_sig.is_intermittent,
                    contract_base_cost=None,
                    verified_wavg_cost=wavg_cost,
                    has_unverified_opening=has_unver,
                    has_overdue_po=has_overdue,
                    budget_deferred_or_trimmed=False,
                )
                cand.priority_score = p_score
                cand.priority_tier = p_tier
                cand.risk_level = r_lvl
                cand.risk_flags = r_flags
                cand.explanation_vi = (
                    f"Vị thế tồn kho hiệu dụng ({inv_pos} {base_unit}) đã đáp ứng mức tồn mục tiêu "
                    f"{target_level} {base_unit} cho {prot_days} ngày tới; chưa cần nhập thêm."
                )
                candidates.append(cand)
                continue

            # Positive shortage > 0: check Transfer-vs-Buy!
            tentative_donor: OrgLocation | None = None
            tentative_donor_surplus_before: int | None = None
            trf_qty = 0
            if payload.scope_mode == "LOCATION" and payload.allow_internal_transfer_before_buy:
                donor_options = [
                    (dloc, donor_surplus.get((int(dloc.id), pid_int), 0))
                    for dloc in donor_locs
                    if int(dloc.id) != loc_int and donor_surplus.get((int(dloc.id), pid_int), 0) > 0
                ]
                donor_options.sort(
                    key=lambda x: (0 if x[0].location_type == "WAREHOUSE" else 1, -x[1], int(x[0].id))
                )
                if donor_options:
                    tentative_donor, avail_surp = donor_options[0]
                    tentative_donor_surplus_before = avail_surp
                    trf_qty = min(raw_shortage, avail_surp)

            rem_buy_base = raw_shortage - trf_qty
            if rem_buy_base > 0 and term is None:
                # No supplier terms: state how much is still missing as a reference, never as an order quantity.
                cand.reference_shortfall_units = rem_buy_base
                cand.reference_shortfall_basis = "FORECAST_DEMAND"
            if rem_buy_base > 0 and term is None and trf_qty == 0:
                # Nothing can be moved or ordered yet -> strict abstain, do NOT fabricate quantity!
                cand.eligibility_status = "ABSTAINED_MISSING_INPUTS"
                cand.blocking_reasons.append("MISSING_SUPPLIER_TERMS")
                cand.lead_time_days = None
                cand.protection_window_days = None
                cand.target_stock_level = None
                cand.raw_shortage_base_qty = None
                p_score, p_tier, r_lvl, r_flags = _score_candidate_priority_and_risk(
                    eligible_actionable=False,
                    abstained=True,
                    sellable_qty=sellable,
                    inventory_position_qty=inv_pos,
                    daily_demand_rate=fc_sig.daily_rate,
                    raw_shortage_qty=None,
                    target_stock_qty=None,
                    rounding_uplift_qty=None,
                    is_intermittent=fc_sig.is_intermittent,
                    contract_base_cost=None,
                    verified_wavg_cost=wavg_cost,
                    has_unverified_opening=has_unver,
                    has_overdue_po=has_overdue,
                    budget_deferred_or_trimmed=False,
                )
                cand.priority_score = p_score
                cand.priority_tier = p_tier
                cand.risk_level = r_lvl
                cand.risk_flags = r_flags
                cand.explanation_vi = (
                    "Dự báo sản lượng phát sinh nhu cầu nhập thêm nhưng mặt hàng chưa có điều khoản nhà cung cấp "
                    "(thời gian giao hàng, mức đặt tối thiểu, quy đổi đơn vị, giá hợp đồng) nên hệ thống không đề xuất số lượng mua."
                )
                candidates.append(cand)
                continue

            # Commit donor deduction in memory so no other store double-counts it!
            if tentative_donor is not None and trf_qty > 0:
                d_key = (int(tentative_donor.id), pid_int)
                donor_surplus[d_key] = max(0, donor_surplus[d_key] - trf_qty)
                cand.donor_loc = tentative_donor
                cand.donor_surplus_before = tentative_donor_surplus_before

            cand.suggested_transfer_base_qty = trf_qty
            if rem_buy_base > 0 and term is not None:
                assert sup is not None
                conv = int(term.unit_conversion_factor)
                moq_p = int(term.moq_purchase_units)
                mult_p = int(term.order_multiple_purchase_units)
                raw_purch = int(math.ceil(rem_buy_base / conv))
                moq_applied = max(raw_purch, moq_p)
                ord_purch = int(math.ceil(moq_applied / mult_p) * mult_p)
                ord_base = ord_purch * conv
                uplift_base = max(0, ord_base - rem_buy_base)
                line_cost = _round_vnd_int(Decimal(ord_purch) * Decimal(term.contract_unit_price))
                base_contract_cost = (
                    Decimal(term.contract_unit_price) / Decimal(conv)
                ).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

                cand.unconstrained_buy_purchase_qty = ord_purch
                cand.suggested_buy_purchase_qty = ord_purch
                cand.suggested_buy_base_qty = ord_base
                cand.rounding_uplift_base_qty = uplift_base
                cand.estimated_buy_cost_vnd = line_cost
                cand.eligibility_status = (
                    "RECOMMENDED_MIXED" if trf_qty > 0 else "RECOMMENDED_BUY"
                )
            else:
                base_contract_cost = (
                    (Decimal(term.contract_unit_price) / Decimal(term.unit_conversion_factor)).quantize(
                        Decimal("0.0001"), rounding=ROUND_HALF_UP
                    )
                    if term is not None
                    else None
                )
                cand.unconstrained_buy_purchase_qty = 0
                cand.suggested_buy_purchase_qty = 0
                cand.suggested_buy_base_qty = 0
                cand.rounding_uplift_base_qty = 0
                cand.estimated_buy_cost_vnd = Decimal("0")
                cand.eligibility_status = "RECOMMENDED_TRANSFER"

            p_score, p_tier, r_lvl, r_flags = _score_candidate_priority_and_risk(
                eligible_actionable=True,
                abstained=False,
                sellable_qty=sellable,
                inventory_position_qty=inv_pos,
                daily_demand_rate=fc_sig.daily_rate,
                raw_shortage_qty=raw_shortage,
                target_stock_qty=target_level,
                rounding_uplift_qty=cand.rounding_uplift_base_qty,
                is_intermittent=fc_sig.is_intermittent,
                contract_base_cost=base_contract_cost,
                verified_wavg_cost=wavg_cost,
                has_unverified_opening=has_unver,
                has_overdue_po=has_overdue,
                budget_deferred_or_trimmed=False,
            )
            cand.priority_score = p_score
            cand.priority_tier = p_tier
            cand.risk_level = r_lvl
            cand.risk_flags = r_flags
            candidates.append(cand)

    # Apply Budget Cap Constraint across buy lines in priority order!
    if payload.budget_cap_vnd is not None:
        rem_budget = Decimal(payload.budget_cap_vnd)
        buy_cands = [
            c
            for c in candidates
            if c.eligibility_status in ("RECOMMENDED_BUY", "RECOMMENDED_MIXED")
            and (c.suggested_buy_purchase_qty or 0) > 0
        ]
        buy_cands.sort(
            key=lambda c: (-float(c.priority_score), c.prod.external_product_id, int(c.dest_loc.id))
        )
        for bc in buy_cands:
            assert bc.term is not None
            unit_p = Decimal(bc.term.contract_unit_price)
            conv = int(bc.term.unit_conversion_factor)
            moq_p = int(bc.term.moq_purchase_units)
            mult_p = int(bc.term.order_multiple_purchase_units)
            curr_cost = bc.estimated_buy_cost_vnd or Decimal("0")
            if curr_cost <= rem_budget:
                rem_budget -= curr_cost
                continue

            # Try stepping down in valid order_multiple increments >= MOQ
            if unit_p <= Decimal("0"):
                continue
            max_affordable_purch = int(rem_budget // unit_p)
            valid_purch = 0
            if max_affordable_purch >= moq_p:
                steps_above_moq = (max_affordable_purch - moq_p) // mult_p
                # Find largest multiple of mult_p <= max_affordable_purch and >= moq_p
                cand_q = (max_affordable_purch // mult_p) * mult_p
                if cand_q >= moq_p:
                    valid_purch = cand_q
                elif moq_p % mult_p == 0 and moq_p <= max_affordable_purch:
                    valid_purch = moq_p
                else:
                    _ = steps_above_moq

            if valid_purch >= moq_p:
                new_base = valid_purch * conv
                new_cost = _round_vnd_int(Decimal(valid_purch) * unit_p)
                bc.suggested_buy_purchase_qty = valid_purch
                bc.suggested_buy_base_qty = new_base
                rem_short = max(0, (bc.raw_shortage_base_qty or 0) - (bc.suggested_transfer_base_qty or 0))
                bc.rounding_uplift_base_qty = max(0, new_base - rem_short)
                bc.estimated_buy_cost_vnd = new_cost
                rem_budget -= new_cost
                if bc.risk_flags is not None and "BUDGET_TRIMMED_OR_DEFERRED" not in bc.risk_flags:
                    bc.risk_flags.append("BUDGET_TRIMMED_OR_DEFERRED")
            else:
                bc.suggested_buy_purchase_qty = 0
                bc.suggested_buy_base_qty = 0
                bc.rounding_uplift_base_qty = 0
                bc.estimated_buy_cost_vnd = Decimal("0")
                if (bc.suggested_transfer_base_qty or 0) > 0:
                    bc.eligibility_status = "RECOMMENDED_TRANSFER"
                else:
                    bc.eligibility_status = "BUDGET_DEFERRED"
                if bc.risk_flags is not None and "BUDGET_TRIMMED_OR_DEFERRED" not in bc.risk_flags:
                    bc.risk_flags.append("BUDGET_TRIMMED_OR_DEFERRED")

    # Build final Vietnamese explanations for non-abstained actionable/deferred lines
    for c in candidates:
        if c.eligibility_status in ("ABSTAINED_MISSING_INPUTS", "SUFFICIENT_INVENTORY_POSITION"):
            continue
        parts: list[str] = [
            f"Vị thế tồn {c.inventory_position_qty} {c.base_unit} (tại quầy {c.sellable_qty}, đang chuyển {c.inbound_in_transit_qty}, chờ đơn mua đã duyệt {c.confirmed_open_po_qty}"
            + (
                f", nháp mở {c.open_draft_po_qty + c.open_draft_transfer_qty}"
                if payload.include_open_drafts_in_position and (c.open_draft_po_qty + c.open_draft_transfer_qty) > 0
                else ""
            )
            + f") thấp hơn mức mục tiêu {c.target_stock_level} {c.base_unit} (thiếu {c.raw_shortage_base_qty} {c.base_unit})."
        ]
        if (c.suggested_transfer_base_qty or 0) > 0 and c.donor_loc is not None:
            parts.append(
                f"Ưu tiên điều chuyển nội bộ {c.suggested_transfer_base_qty} {c.base_unit} từ {c.donor_loc.location_name} (dư khả dụng {c.donor_surplus_before} {c.base_unit})."
            )
        if c.reference_shortfall_units:
            parts.append(
                f"Sau điều chuyển còn thiếu ước tính {c.reference_shortfall_units} {c.base_unit}; "
                "cần cấu hình điều khoản nhà cung cấp để chốt quy cách đặt hàng."
            )
        if c.eligibility_status == "BUDGET_DEFERRED":
            parts.append(
                f"Nhu cầu đặt mua {c.unconstrained_buy_purchase_qty} {c.term.purchase_unit if c.term else c.base_unit} tạm hoãn do vượt trần ngân sách khả dụng."
            )
        elif (c.suggested_buy_purchase_qty or 0) > 0 and c.term is not None and c.supplier is not None:
            parts.append(
                f"Đặt mua {c.suggested_buy_purchase_qty} {c.term.purchase_unit} ({c.suggested_buy_base_qty} {c.base_unit}) từ {c.supplier.supplier_name} "
                f"(tối thiểu {c.term.moq_purchase_units}, bội số {c.term.order_multiple_purchase_units}, làm tròn cộng thêm {c.rounding_uplift_base_qty} {c.base_unit}) "
                f"{cost_note(f'ước tính {_fmt_vnd_int(c.estimated_buy_cost_vnd or 0)} VND')}."
            )
            if (
                c.unconstrained_buy_purchase_qty is not None
                and c.suggested_buy_purchase_qty < c.unconstrained_buy_purchase_qty
            ):
                parts.append(
                    f"Đã giảm từ {c.unconstrained_buy_purchase_qty} xuống {c.suggested_buy_purchase_qty} {c.term.purchase_unit} để vừa trần ngân sách."
                )
        c.explanation_vi = " ".join(parts)

    # Sort lines: actionable first by priority_score DESC, then budget_deferred, then abstained, then sufficient
    status_rank: dict[ReplenishmentEligibilityStatus, int] = {
        "RECOMMENDED_MIXED": 0,
        "RECOMMENDED_BUY": 1,
        "RECOMMENDED_TRANSFER": 2,
        "BUDGET_DEFERRED": 3,
        "ABSTAINED_MISSING_INPUTS": 4,
        "SUFFICIENT_INVENTORY_POSITION": 5,
    }
    candidates.sort(
        key=lambda c: (
            status_rank.get(c.eligibility_status, 9),
            -float(c.priority_score),
            c.dest_loc.location_code,
            c.prod.external_product_id,
        )
    )

    out_lines: list[ReplenishmentEvaluatedLine] = []
    tot_trf_base = 0
    tot_buy_base = 0
    tot_buy_cost = Decimal("0")
    act_cnt = 0
    trf_cnt = 0
    buy_cnt = 0
    suff_cnt = 0
    abst_cnt = 0
    bdef_cnt = 0
    shown: dict[str, int] = {}

    for c in candidates:
        if c.eligibility_status in ("RECOMMENDED_BUY", "RECOMMENDED_TRANSFER", "RECOMMENDED_MIXED"):
            act_cnt += 1
        if (c.suggested_transfer_base_qty or 0) > 0:
            trf_cnt += 1
            tot_trf_base += int(c.suggested_transfer_base_qty or 0)
        if (c.suggested_buy_base_qty or 0) > 0:
            buy_cnt += 1
            tot_buy_base += int(c.suggested_buy_base_qty or 0)
            tot_buy_cost += c.estimated_buy_cost_vnd or Decimal("0")
        if c.eligibility_status == "SUFFICIENT_INVENTORY_POSITION":
            suff_cnt += 1
        elif c.eligibility_status == "ABSTAINED_MISSING_INPUTS":
            abst_cnt += 1
        elif c.eligibility_status == "BUDGET_DEFERRED":
            bdef_cnt += 1

        if lines_per_group is not None:
            group = _LINE_GROUP_BY_STATUS.get(c.eligibility_status, "todo")
            if shown.get(group, 0) >= lines_per_group:
                continue
            shown[group] = shown.get(group, 0) + 1

        eff_cost_str = (
            _fmt_vnd_int(c.estimated_buy_cost_vnd)
            if c.estimated_buy_cost_vnd is not None
            else None
        )
        out_lines.append(
            ReplenishmentEvaluatedLine(
                line_id=None,
                destination_location_id=c.dest_loc.public_id,
                destination_location_code=c.dest_loc.location_code,
                destination_location_name=c.dest_loc.location_name,
                product_id=c.prod.public_id,
                external_product_id=c.prod.external_product_id,
                product_name=c.prod.product_name,
                category=c.cat_name,
                base_unit=c.base_unit,
                eligibility_status=c.eligibility_status,
                blocking_reasons=list(c.blocking_reasons),
                on_hand_qty=c.on_hand_qty,
                reserved_qty=c.reserved_qty,
                sellable_qty=c.sellable_qty,
                inbound_in_transit_qty=c.inbound_in_transit_qty,
                confirmed_open_po_inbound_qty=c.confirmed_open_po_qty,
                open_draft_po_inbound_qty=c.open_draft_po_qty,
                open_draft_transfer_inbound_qty=c.open_draft_transfer_qty,
                inventory_position_qty=c.inventory_position_qty,
                forecast_scope_kind=c.forecast.scope_kind,
                forecast_horizon_days=c.forecast.horizon_days,
                forecast_model_type=c.forecast.model_type,
                forecast_window_units=c.forecast.window_total_units,
                forecast_daily_demand_rate=c.forecast.daily_rate,
                forecast_daily_uncertainty_sd=c.forecast.daily_sd,
                forecast_wape_pct=c.forecast.wape_pct,
                supplier_id=c.supplier.public_id if c.supplier else None,
                supplier_code=c.supplier.supplier_code if c.supplier else None,
                supplier_name=c.supplier.supplier_name if c.supplier else None,
                supplier_term_id=c.term.public_id if c.term else None,
                purchase_unit=c.term.purchase_unit if c.term else None,
                unit_conversion_factor=int(c.term.unit_conversion_factor) if c.term else None,
                moq_purchase_units=int(c.term.moq_purchase_units) if c.term else None,
                moq_base_units=(
                    int(c.term.moq_purchase_units) * int(c.term.unit_conversion_factor)
                    if c.term
                    else None
                ),
                order_multiple_purchase_units=(
                    int(c.term.order_multiple_purchase_units) if c.term else None
                ),
                lead_time_days=c.lead_time_days,
                protection_window_days=c.protection_window_days,
                configured_safety_stock_units=c.configured_safety_stock,
                computed_buffer_safety_stock_units=c.computed_buffer_safety_stock,
                effective_safety_stock_units=c.effective_safety_stock,
                target_stock_level_units=c.target_stock_level,
                raw_shortage_base_qty=c.raw_shortage_base_qty,
                donor_location_id=c.donor_loc.public_id if c.donor_loc else None,
                donor_location_name=c.donor_loc.location_name if c.donor_loc else None,
                donor_surplus_available_qty=c.donor_surplus_before,
                system_suggested_transfer_base_qty=c.suggested_transfer_base_qty,
                unconstrained_buy_purchase_qty=c.unconstrained_buy_purchase_qty,
                system_suggested_buy_purchase_qty=c.suggested_buy_purchase_qty,
                system_suggested_buy_base_qty=c.suggested_buy_base_qty,
                rounding_uplift_base_qty=c.rounding_uplift_base_qty,
                unit_cost_basis_source=c.unit_cost_source,
                verified_weighted_avg_base_cost_vnd=(
                    format_decimal_amount(c.verified_wavg_cost)
                    if c.verified_wavg_cost is not None
                    else None
                ),
                contract_purchase_unit_price_vnd=(
                    format_decimal_amount(c.contract_purchase_price)
                    if c.contract_purchase_price is not None
                    else None
                ),
                estimated_buy_cost_vnd=eff_cost_str,
                effective_transfer_base_qty=c.suggested_transfer_base_qty,
                effective_buy_purchase_qty=c.suggested_buy_purchase_qty,
                effective_buy_base_qty=c.suggested_buy_base_qty,
                effective_buy_cost_vnd=eff_cost_str,
                priority_score=float(c.priority_score),
                priority_tier=c.priority_tier,
                risk_level=c.risk_level,
                risk_flags=list(c.risk_flags or []),
                explanation_vi=c.explanation_vi,
                reference_shortfall_units=c.reference_shortfall_units,
                reference_shortfall_basis=c.reference_shortfall_basis,
                reference_shortfall_note_vi=(
                    REFERENCE_SHORTFALL_NOTE_VI if c.reference_shortfall_units else None
                ),
            )
        )

    assumptions = _build_policy_assumptions(
        scope_mode=payload.scope_mode,
        review_horizon_days=payload.review_horizon_days,
        target_service_level=payload.target_service_level,
        budget_cap_vnd=payload.budget_cap_vnd,
        include_open_drafts=payload.include_open_drafts_in_position,
        allow_transfer_first=payload.allow_internal_transfer_before_buy,
    )
    guards = DoubleCountIntegritySummary(open_po_balance_reconciled=open_po_reconciled)

    budget_rem_str: str | None = None
    budget_util_pct: float | None = None
    if payload.budget_cap_vnd is not None:
        rem_b = max(Decimal("0"), Decimal(payload.budget_cap_vnd) - tot_buy_cost)
        budget_rem_str = _fmt_vnd_int(rem_b)
        if payload.budget_cap_vnd > Decimal("0"):
            budget_util_pct = float(
                ((tot_buy_cost / Decimal(payload.budget_cap_vnd)) * Decimal("100")).quantize(
                    Decimal("0.01"), rounding=ROUND_HALF_UP
                )
            )
        else:
            budget_util_pct = 0.0

    return ReplenishmentComputationResult(
        source_namespace=ns,
        snapshot_id=snap_id,
        data_fingerprint=snap_fp,
        forecast_suite_run_id=suite_run_id,
        assumptions=assumptions,
        double_count_guards=guards,
        evaluated_lines_count=len(candidates),
        actionable_lines_count=act_cnt,
        transfer_recommended_lines_count=trf_cnt,
        buy_recommended_lines_count=buy_cnt,
        sufficient_stock_lines_count=suff_cnt,
        abstained_missing_data_lines_count=abst_cnt,
        budget_deferred_lines_count=bdef_cnt,
        total_recommended_transfer_base_qty=tot_trf_base,
        total_recommended_buy_base_qty=tot_buy_base,
        estimated_total_buy_cost_vnd=_fmt_vnd_int(tot_buy_cost),
        budget_cap_vnd=_fmt_vnd_int(payload.budget_cap_vnd) if payload.budget_cap_vnd is not None else None,
        budget_remaining_vnd=budget_rem_str,
        budget_utilization_pct=budget_util_pct,
        lines=out_lines,
    )


def _lines_to_save(lines: list[ReplenishmentEvaluatedLine], *, without_order: int = 300) -> list[ReplenishmentEvaluatedLine]:
    """Every line to order or move, and enough of the others to show what was looked at.

    A whole chain has tens of thousands of lines with nothing to order. Writing them all took minutes;
    the plan's own counts still cover every line.
    """
    kept: list[ReplenishmentEvaluatedLine] = []
    seen: dict[str, int] = {}
    for line in lines:
        status = line.eligibility_status
        if status in ("ABSTAINED_MISSING_INPUTS", "SUFFICIENT_INVENTORY_POSITION"):
            seen[status] = seen.get(status, 0) + 1
            if seen[status] > without_order:
                continue
        kept.append(line)
    return kept


def _hash_create_plan(payload: CreateReplenishmentPlanRequest) -> str:
    raw = json.dumps(
        {
            "title": payload.title,
            "scope_mode": payload.scope_mode,
            "target_location_id": payload.target_location_id,
            "category": payload.category,
            "product_id": payload.product_id,
            "horizon": payload.review_horizon_days,
            "sl": payload.target_service_level,
            "budget": str(payload.budget_cap_vnd) if payload.budget_cap_vnd is not None else None,
            "drafts_in_pos": payload.include_open_drafts_in_position,
            "trf_first": payload.allow_internal_transfer_before_buy,
            "submit": payload.submit_immediately,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _ensure_plan_scope_permitted(
    session: Session,
    *,
    plan: ReplenishmentPlan,
    scope: UserLocationScope,
    locs_by_id: dict[int, OrgLocation],
) -> None:
    if not scope.enforced or scope.has_all_access:
        return
    if plan.scope_mode == "CHAIN_SKU":
        raise LocationAccessDeniedError(
            "Tài khoản giới hạn theo chi nhánh không có quyền truy cập kế hoạch bổ sung toàn chuỗi."
        )
    if plan.target_location_id is not None:
        tloc = locs_by_id.get(int(plan.target_location_id))
        if tloc is not None:
            assert_location_id_permitted(scope, tloc.public_id)
    for ln in plan.lines:
        dloc = locs_by_id.get(int(ln.destination_location_id))
        if dloc is not None:
            assert_location_id_permitted(scope, dloc.public_id)


def _effective_line_quantities(
    ln: ReplenishmentPlanLine,
) -> tuple[int | None, int | None, int | None, Decimal | None]:
    if ln.eligibility_status == "ABSTAINED_MISSING_INPUTS":
        return None, None, None, None
    eff_trf = (
        int(ln.manager_transfer_base_qty)
        if ln.manager_transfer_base_qty is not None
        else (int(ln.system_suggested_transfer_base_qty or 0))
    )
    eff_buy_p = (
        int(ln.manager_buy_purchase_qty)
        if ln.manager_buy_purchase_qty is not None
        else (int(ln.system_suggested_buy_purchase_qty or 0))
    )
    conv = int(ln.unit_conversion_factor_snapshot or 1)
    eff_buy_b = (
        int(ln.manager_buy_base_qty)
        if ln.manager_buy_base_qty is not None
        else eff_buy_p * conv
    )
    if eff_buy_p > 0 and ln.contract_purchase_unit_price_vnd is not None:
        eff_cost = _round_vnd_int(Decimal(eff_buy_p) * Decimal(ln.contract_purchase_unit_price_vnd))
    else:
        eff_cost = Decimal("0")
    return eff_trf, eff_buy_p, eff_buy_b, eff_cost


def _serialize_plan_detail(
    session: Session,
    *,
    settings: Settings,
    plan: ReplenishmentPlan,
    idempotent_replay: bool = False,
) -> ReplenishmentPlanDetailResponse:
    ns = plan.source_namespace
    locs_by_id = {
        int(l.id): l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }
    prods_by_id = {
        int(p.id): p
        for p in session.scalars(
            select(Product).where(Product.id.in_([ln.product_id for ln in plan.lines]))
        ).all()
    } if plan.lines else {}
    sups_by_id = {
        int(s.id): s
        for s in session.scalars(
            select(Supplier).where(
                Supplier.id.in_([ln.supplier_id for ln in plan.lines if ln.supplier_id is not None])
            )
        ).all()
    } if any(ln.supplier_id is not None for ln in plan.lines) else {}
    terms_by_id = {
        int(t.id): t
        for t in session.scalars(
            select(SupplierProductTerm).where(
                SupplierProductTerm.id.in_(
                    [ln.supplier_term_id for ln in plan.lines if ln.supplier_term_id is not None]
                )
            )
        ).all()
    } if any(ln.supplier_term_id is not None for ln in plan.lines) else {}

    po_ids = sorted({int(ln.generated_po_id) for ln in plan.lines if ln.generated_po_id is not None})
    pos_by_id: dict[int, PurchaseOrder] = {}
    if po_ids:
        for po in (
            session.scalars(
                select(PurchaseOrder)
                .options(selectinload(PurchaseOrder.lines))
                .where(PurchaseOrder.id.in_(po_ids))
            )
            .unique()
            .all()
        ):
            pos_by_id[int(po.id)] = po

    trf_ids = sorted(
        {int(ln.generated_transfer_id) for ln in plan.lines if ln.generated_transfer_id is not None}
    )
    trfs_by_id: dict[int, StockTransfer] = {}
    if trf_ids:
        for trf in (
            session.scalars(
                select(StockTransfer)
                .options(selectinload(StockTransfer.lines))
                .where(StockTransfer.id.in_(trf_ids))
            )
            .unique()
            .all()
        ):
            trfs_by_id[int(trf.id)] = trf

    linked_dec_pub: str | None = None
    if plan.linked_decision_proposal_id is not None:
        linked_dec_pub = session.scalar(
            select(DecisionProposal.public_id).where(
                DecisionProposal.id == plan.linked_decision_proposal_id
            )
        )

    active_snap_id: str | None = None
    try:
        snap = pin_active_snapshot(settings)
        active_snap_id = snap.manifest.snapshot_id or snap.manifest.gold_run_id
    except Exception:
        active_snap_id = None

    is_stale = bool(
        plan.pinned_snapshot_id
        and active_snap_id
        and plan.pinned_snapshot_id != active_snap_id
    )

    user_ids: list[int | None] = [
        plan.created_by_user_id,
        plan.submitted_by_user_id,
        plan.decided_by_user_id,
        plan.executed_by_user_id,
        *(v.created_by_user_id for v in plan.versions),
        *(e.actor_user_id for e in plan.events),
    ]
    actors = _resolve_user_names(session, user_ids)

    line_items: list[ReplenishmentEvaluatedLine] = []
    for ln in plan.lines:
        dloc = locs_by_id.get(int(ln.destination_location_id))
        donor_loc = locs_by_id.get(int(ln.donor_location_id)) if ln.donor_location_id else None
        prod = prods_by_id.get(int(ln.product_id))
        sup = sups_by_id.get(int(ln.supplier_id)) if ln.supplier_id else None
        term = terms_by_id.get(int(ln.supplier_term_id)) if ln.supplier_term_id else None
        po_obj = pos_by_id.get(int(ln.generated_po_id)) if ln.generated_po_id else None
        trf_obj = trfs_by_id.get(int(ln.generated_transfer_id)) if ln.generated_transfer_id else None

        eff_trf, eff_buy_p, eff_buy_b, eff_cost = _effective_line_quantities(ln)
        conv = ln.unit_conversion_factor_snapshot
        moq_p = ln.moq_purchase_units_snapshot
        line_items.append(
            ReplenishmentEvaluatedLine(
                line_id=ln.public_id,
                destination_location_id=dloc.public_id if dloc else "",
                destination_location_code=dloc.location_code if dloc else "",
                destination_location_name=dloc.location_name if dloc else "",
                product_id=prod.public_id if prod else "",
                external_product_id=ln.external_product_id_snapshot,
                product_name=ln.product_name_snapshot,
                category=ln.category_snapshot,
                base_unit=ln.base_unit_snapshot,
                eligibility_status=ln.eligibility_status,  # type: ignore[arg-type]
                blocking_reasons=json.loads(ln.blocking_reasons_json or "[]"),
                on_hand_qty=int(ln.on_hand_qty),
                reserved_qty=int(ln.reserved_qty),
                sellable_qty=int(ln.sellable_qty),
                inbound_in_transit_qty=int(ln.inbound_in_transit_qty),
                confirmed_open_po_inbound_qty=int(ln.confirmed_open_po_inbound_qty),
                open_draft_po_inbound_qty=int(ln.open_draft_po_inbound_qty),
                open_draft_transfer_inbound_qty=int(ln.open_draft_transfer_inbound_qty),
                inventory_position_qty=int(ln.inventory_position_qty),
                forecast_scope_kind=ln.forecast_scope_kind,  # type: ignore[arg-type]
                forecast_horizon_days=int(ln.forecast_horizon_days),
                forecast_model_type=ln.forecast_model_type,
                forecast_window_units=(
                    float(ln.forecast_window_units) if ln.forecast_window_units is not None else None
                ),
                forecast_daily_demand_rate=(
                    float(ln.forecast_daily_demand_rate)
                    if ln.forecast_daily_demand_rate is not None
                    else None
                ),
                forecast_daily_uncertainty_sd=(
                    float(ln.forecast_daily_uncertainty_sd)
                    if ln.forecast_daily_uncertainty_sd is not None
                    else None
                ),
                forecast_wape_pct=(
                    float(ln.forecast_wape_pct) if ln.forecast_wape_pct is not None else None
                ),
                supplier_id=sup.public_id if sup else None,
                supplier_code=sup.supplier_code if sup else None,
                supplier_name=sup.supplier_name if sup else None,
                supplier_term_id=term.public_id if term else None,
                purchase_unit=ln.purchase_unit_snapshot,
                unit_conversion_factor=conv,
                moq_purchase_units=moq_p,
                moq_base_units=(moq_p * conv) if (moq_p is not None and conv is not None) else None,
                order_multiple_purchase_units=ln.order_multiple_purchase_units_snapshot,
                lead_time_days=ln.lead_time_days,
                protection_window_days=ln.protection_window_days,
                configured_safety_stock_units=ln.configured_safety_stock_units,
                computed_buffer_safety_stock_units=ln.computed_buffer_safety_stock_units,
                effective_safety_stock_units=ln.effective_safety_stock_units,
                target_stock_level_units=ln.target_stock_level_units,
                raw_shortage_base_qty=ln.raw_shortage_base_qty,
                donor_location_id=donor_loc.public_id if donor_loc else None,
                donor_location_name=donor_loc.location_name if donor_loc else None,
                donor_surplus_available_qty=ln.donor_surplus_available_qty,
                system_suggested_transfer_base_qty=ln.system_suggested_transfer_base_qty,
                unconstrained_buy_purchase_qty=ln.unconstrained_buy_purchase_qty,
                system_suggested_buy_purchase_qty=ln.system_suggested_buy_purchase_qty,
                system_suggested_buy_base_qty=ln.system_suggested_buy_base_qty,
                rounding_uplift_base_qty=ln.rounding_uplift_base_qty,
                unit_cost_basis_source=ln.unit_cost_basis_source,  # type: ignore[arg-type]
                verified_weighted_avg_base_cost_vnd=(
                    format_decimal_amount(ln.verified_weighted_avg_base_cost_vnd)
                    if ln.verified_weighted_avg_base_cost_vnd is not None
                    else None
                ),
                contract_purchase_unit_price_vnd=(
                    format_decimal_amount(ln.contract_purchase_unit_price_vnd)
                    if ln.contract_purchase_unit_price_vnd is not None
                    else None
                ),
                estimated_buy_cost_vnd=(
                    _fmt_vnd_int(ln.estimated_buy_cost_vnd)
                    if ln.estimated_buy_cost_vnd is not None
                    else None
                ),
                manager_transfer_base_qty=ln.manager_transfer_base_qty,
                manager_buy_purchase_qty=ln.manager_buy_purchase_qty,
                manager_buy_base_qty=ln.manager_buy_base_qty,
                manager_override_reason=ln.manager_override_reason,
                effective_transfer_base_qty=eff_trf,
                effective_buy_purchase_qty=eff_buy_p,
                effective_buy_base_qty=eff_buy_b,
                effective_buy_cost_vnd=_fmt_vnd_int(eff_cost) if eff_cost is not None else None,
                priority_score=float(ln.priority_score),
                priority_tier=ln.priority_tier,  # type: ignore[arg-type]
                risk_level=ln.risk_level,  # type: ignore[arg-type]
                risk_flags=json.loads(ln.risk_flags_json or "[]"),
                explanation_vi=ln.explanation_vi,
                generated_po_id=po_obj.public_id if po_obj else None,
                generated_po_code=po_obj.po_code if po_obj else None,
                generated_po_status=po_obj.status if po_obj else None,
                generated_transfer_id=trf_obj.public_id if trf_obj else None,
                generated_transfer_code=trf_obj.transfer_code if trf_obj else None,
                generated_transfer_status=trf_obj.status if trf_obj else None,
            )
        )

    po_summaries: list[GeneratedPurchaseOrderDraftSummary] = []
    for po_id_k in po_ids:
        po_row = pos_by_id.get(po_id_k)
        if po_row is None:
            continue
        sup_row = session.get(Supplier, po_row.supplier_id)
        dloc_row = locs_by_id.get(int(po_row.destination_location_id))
        po_summaries.append(
            GeneratedPurchaseOrderDraftSummary(
                purchase_order_id=po_row.public_id,
                po_code=po_row.po_code,
                supplier_name=sup_row.supplier_name if sup_row else "",
                destination_location_name=dloc_row.location_name if dloc_row else "",
                status=po_row.status,
                total_ordered_base_qty=sum(int(pl.ordered_base_qty) for pl in po_row.lines),
                total_ordered_amount_vnd=_fmt_vnd_int(po_row.total_ordered_amount),
            )
        )

    trf_summaries: list[GeneratedTransferDraftSummary] = []
    for trf_id_k in trf_ids:
        trf_row = trfs_by_id.get(trf_id_k)
        if trf_row is None:
            continue
        sloc_row = locs_by_id.get(int(trf_row.source_location_id))
        dloc_row = locs_by_id.get(int(trf_row.destination_location_id))
        trf_summaries.append(
            GeneratedTransferDraftSummary(
                transfer_id=trf_row.public_id,
                transfer_code=trf_row.transfer_code,
                source_location_name=sloc_row.location_name if sloc_row else "",
                destination_location_name=dloc_row.location_name if dloc_row else "",
                status=trf_row.status,
                total_requested_qty=sum(int(tl.requested_qty) for tl in trf_row.lines),
            )
        )

    tloc = locs_by_id.get(int(plan.target_location_id)) if plan.target_location_id else None
    assumptions = _build_policy_assumptions(
        scope_mode=plan.scope_mode,
        review_horizon_days=int(plan.review_horizon_days),  # type: ignore[arg-type]
        target_service_level=plan.target_service_level,  # type: ignore[arg-type]
        budget_cap_vnd=plan.budget_cap_vnd,
        include_open_drafts=bool(plan.include_open_drafts_in_position),
        allow_transfer_first=bool(plan.allow_internal_transfer_before_buy),
    )
    outcome_obj: ReplenishmentOutcomeSummary | None = None
    if plan.outcome_summary_json:
        try:
            outcome_obj = ReplenishmentOutcomeSummary.model_validate_json(plan.outcome_summary_json)
        except Exception:
            outcome_obj = None

    return ReplenishmentPlanDetailResponse(
        plan_id=plan.public_id,
        plan_code=plan.plan_code,
        title=plan.title,
        status=plan.status,  # type: ignore[arg-type]
        execution_status=plan.execution_status,  # type: ignore[arg-type]
        scope_mode=plan.scope_mode,  # type: ignore[arg-type]
        target_location_id=tloc.public_id if tloc else None,
        target_location_name=tloc.location_name if tloc else None,
        review_horizon_days=int(plan.review_horizon_days),  # type: ignore[arg-type]
        target_service_level=plan.target_service_level,  # type: ignore[arg-type]
        current_version=int(plan.current_version),
        pinned_snapshot_id=plan.pinned_snapshot_id,
        is_snapshot_stale=is_stale,
        actionable_lines_count=int(plan.actionable_lines_count),
        abstained_lines_count=int(plan.abstained_lines_count),
        recommended_transfer_base_qty=int(plan.recommended_transfer_base_qty),
        recommended_buy_base_qty=int(plan.recommended_buy_base_qty),
        estimated_total_buy_cost_vnd=_fmt_vnd_int(plan.estimated_total_buy_cost_vnd),
        budget_cap_vnd=_fmt_vnd_int(plan.budget_cap_vnd) if plan.budget_cap_vnd is not None else None,
        linked_decision_proposal_id=linked_dec_pub,
        created_by_display_name=actors.get(plan.created_by_user_id, "Người lập"),
        decided_by_display_name=(
            actors.get(plan.decided_by_user_id) if plan.decided_by_user_id else None
        ),
        decided_at=plan.decided_at,
        executed_at=plan.executed_at,
        created_at=plan.created_at,
        updated_at=plan.updated_at,
        assumptions=assumptions,
        double_count_guards=DoubleCountIntegritySummary(open_po_balance_reconciled=True),
        notes=plan.notes,
        decision_reason=plan.decision_reason,
        idempotent_replay=idempotent_replay,
        lines=line_items,
        generated_po_drafts=po_summaries,
        generated_transfer_drafts=trf_summaries,
        versions=[
            ReplenishmentPlanVersionItem(
                version_id=v.public_id,
                version_number=int(v.version_number),
                change_kind=v.change_kind,  # type: ignore[arg-type]
                pinned_snapshot_id=v.pinned_snapshot_id,
                change_note=v.change_note,
                created_by_display_name=actors.get(v.created_by_user_id, "Người dùng"),
                created_at=v.created_at,
            )
            for v in plan.versions
        ],
        events=[
            ReplenishmentPlanEventItem(
                event_id=e.public_id,
                version_number=int(e.version_number),
                event_type=e.event_type,  # type: ignore[arg-type]
                note=e.note,
                actor_display_name=actors.get(e.actor_user_id, "Hệ thống") if e.actor_user_id else "Hệ thống",
                created_at=e.created_at,
            )
            for e in plan.events
        ],
        outcome=outcome_obj,
    )


def _load_plan_full(
    session: Session,
    *,
    source_namespace: str,
    plan_public_id: str,
    for_update: bool = False,
) -> ReplenishmentPlan:
    stmt = (
        select(ReplenishmentPlan)
        .options(
            selectinload(ReplenishmentPlan.lines),
            selectinload(ReplenishmentPlan.versions),
            selectinload(ReplenishmentPlan.events),
        )
        .where(
            ReplenishmentPlan.source_namespace == source_namespace,
            ReplenishmentPlan.public_id == plan_public_id.strip(),
        )
    )
    if for_update:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    plan = session.scalar(stmt)
    if plan is None:
        raise ReplenishmentNotFoundError("Không tìm thấy kế hoạch bổ sung hàng.")
    return plan


@hide_cost_without_permission
def get_replenishment_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> ReplenishmentWorkspaceResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    ensure_org_baseline_for_namespace(session, source_namespace=ns, settings=settings)
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )

    locs = session.scalars(
        select(OrgLocation)
        .where(
            OrgLocation.source_namespace == ns,
            OrgLocation.status == "ACTIVE",
            OrgLocation.is_system_unknown.is_(False),
        )
        .order_by(OrgLocation.location_name.asc())
    ).all()
    if scope.enforced and not scope.has_all_access:
        locs = [l for l in locs if l.id in scope.allowed_location_ids]

    chans_by_loc: dict[int, list[str]] = {}
    for m in session.scalars(
        select(OrgChannelLocationMapping).where(
            OrgChannelLocationMapping.source_namespace == ns,
            OrgChannelLocationMapping.mapping_status == "VERIFIED",
            OrgChannelLocationMapping.location_id.is_not(None),
        )
    ).all():
        if m.location_id is not None:
            chans_by_loc.setdefault(int(m.location_id), []).append(m.legacy_channel)

    loc_opts = [
        ReplenishmentLocationOption(
            location_id=l.public_id,
            location_code=l.location_code,
            location_name=l.location_name,
            location_type=l.location_type,
            mapping_verified=bool(chans_by_loc.get(int(l.id))),
            mapped_channels=sorted(set(chans_by_loc.get(int(l.id), []))),
        )
        for l in locs
    ]

    categories = sorted(
        {
            (p.category.name if p.category else "Chưa phân loại")
            for p in session.scalars(
                select(Product)
                .options(joinedload(Product.category))
                .where(Product.source_namespace == ns, Product.status == "ACTIVE")
            )
            .unique()
            .all()
        }
    )

    ledger_active = (
        session.scalar(
            select(StockCutoverRun.id).where(
                StockCutoverRun.source_namespace == ns,
                StockCutoverRun.status == "APPLIED",
            )
        )
        is not None
    )
    sup_cnt = int(
        session.scalar(
            select(func.count(Supplier.id)).where(
                Supplier.source_namespace == ns, Supplier.status == "ACTIVE"
            )
        )
        or 0
    )
    term_cnt = int(
        session.scalar(
            select(func.count(SupplierProductTerm.id)).where(
                SupplierProductTerm.source_namespace == ns,
                SupplierProductTerm.is_active.is_(True),
            )
        )
        or 0
    )

    snap_id: str | None = None
    snap_fp: str | None = None
    try:
        snap = pin_active_snapshot(settings)
        snap_id = snap.manifest.snapshot_id or snap.manifest.gold_run_id
        snap_fp = snap.manifest.data_fingerprint
    except Exception:
        pass

    suite_loaded = ScopedForecastRepository(settings=settings).load_verified_suite()
    suite_id = suite_loaded[1].get("suite_run_id") if suite_loaded is not None else None

    plan_conds = [ReplenishmentPlan.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        plan_conds.append(ReplenishmentPlan.scope_mode == "LOCATION")
        plan_conds.append(ReplenishmentPlan.target_location_id.in_(scope.allowed_location_ids))
    all_plans = session.scalars(select(ReplenishmentPlan).where(*plan_conds)).all()

    draft_cnt = sum(1 for p in all_plans if p.status == "DRAFT")
    pend_cnt = sum(1 for p in all_plans if p.status == "PENDING_APPROVAL")
    appr_cnt = sum(1 for p in all_plans if p.status == "APPROVED")
    exec_cnt = sum(1 for p in all_plans if p.execution_status == "DRAFTS_CREATED")
    stale_cnt = sum(
        1
        for p in all_plans
        if p.status in ("DRAFT", "PENDING_APPROVAL")
        and p.pinned_snapshot_id
        and snap_id
        and p.pinned_snapshot_id != snap_id
    )

    return ReplenishmentWorkspaceResponse(
        source_namespace=ns,
        ledger_active=ledger_active,
        active_snapshot_id=snap_id,
        active_data_fingerprint=snap_fp,
        active_forecast_suite_run_id=suite_id,
        no_auto_order_disclosure_vi=NO_AUTO_ORDER_DISCLOSURE_VI,
        same_scope_forecast_disclosure_vi=SAME_SCOPE_FORECAST_DISCLOSURE_VI,
        locations=loc_opts,
        categories=categories,
        service_level_options=SERVICE_LEVEL_OPTIONS,
        active_suppliers_count=sup_cnt,
        active_terms_count=term_cnt,
        draft_plans_count=draft_cnt,
        pending_approval_plans_count=pend_cnt,
        approved_plans_count=appr_cnt,
        drafts_created_plans_count=exec_cnt,
        stale_pending_plans_count=stale_cnt,
    )


@hide_cost_without_permission
def get_replenishment_overview_summary(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    review_horizon_days: ReplenishmentHorizonDays = 7,
) -> ReplenishmentOverviewSummaryResponse:
    """Fast deterministic D10 summary (0 passive LLM calls, verified priority/quantities only)."""
    ns = resolve_sales_source_profile(settings, None).source_namespace
    ensure_org_baseline_for_namespace(session, source_namespace=ns, settings=settings)
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    if location_id and location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if loc is None:
            raise ReplenishmentNotFoundError("Không tìm thấy đơn vị đã chọn.")
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, loc.public_id)

    comp = compute_replenishment_evaluation(
        session,
        settings=settings,
        current_user=current_user,
        payload=ReplenishmentPolicyRequest(
            scope_mode="LOCATION",
            target_location_id=location_id.strip() if (location_id and location_id.strip()) else None,
            review_horizon_days=review_horizon_days,
            target_service_level="SL_90",
            include_open_drafts_in_position=True,
            allow_internal_transfer_before_buy=True,
        ),
    )

    plan_conds = [ReplenishmentPlan.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        plan_conds.append(ReplenishmentPlan.scope_mode == "LOCATION")
        plan_conds.append(ReplenishmentPlan.target_location_id.in_(scope.allowed_location_ids))
    plans = session.scalars(select(ReplenishmentPlan).where(*plan_conds)).all()

    actionable_lines = [
        ln
        for ln in comp.lines
        if ln.eligibility_status in ("RECOMMENDED_BUY", "RECOMMENDED_TRANSFER", "RECOMMENDED_MIXED")
    ]
    top_cands = [
        DashboardReplenishmentCandidateItem(
            destination_location_id=ln.destination_location_id,
            destination_location_name=ln.destination_location_name,
            external_product_id=ln.external_product_id,
            product_name=ln.product_name,
            base_unit=ln.base_unit,
            eligibility_status=ln.eligibility_status,
            priority_tier=ln.priority_tier,
            priority_score=ln.priority_score,
            inventory_position_qty=ln.inventory_position_qty,
            forecast_window_units=ln.forecast_window_units,
            recommended_transfer_base_qty=ln.effective_transfer_base_qty,
            recommended_buy_base_qty=ln.effective_buy_base_qty,
            recommended_buy_purchase_qty=ln.effective_buy_purchase_qty,
            purchase_unit=ln.purchase_unit,
            donor_location_name=ln.donor_location_name,
            supplier_name=ln.supplier_name,
            estimated_buy_cost_vnd=ln.effective_buy_cost_vnd,
            evidence_summary_vi=ln.explanation_vi,
        )
        for ln in actionable_lines[:4]
    ]

    if actionable_lines:
        note = (
            f"Có {len(actionable_lines)} dòng mặt hàng – địa điểm đủ căn cứ dự báo sản lượng và điều khoản cung ứng để đề xuất lượng bổ sung."
        )
    elif comp.abstained_missing_data_lines_count > 0:
        note = (
            f"Có {comp.abstained_missing_data_lines_count} dòng chưa đề xuất số lượng do thiếu ánh xạ kênh cửa hàng hoặc điều khoản nhà cung cấp (không tự suy số lượng)."
        )
    else:
        note = "Vị thế tồn kho hiện hành đáp ứng nhu cầu dự báo trong kỳ rà soát."

    return ReplenishmentOverviewSummaryResponse(
        source_namespace=ns,
        ledger_active=comp.abstained_missing_data_lines_count < comp.evaluated_lines_count
        or bool(
            session.scalar(
                select(StockCutoverRun.id).where(
                    StockCutoverRun.source_namespace == ns, StockCutoverRun.status == "APPLIED"
                )
            )
        ),
        pending_approval_plans_count=sum(1 for p in plans if p.status == "PENDING_APPROVAL"),
        approved_plans_count=sum(1 for p in plans if p.status == "APPROVED"),
        drafts_created_plans_count=sum(1 for p in plans if p.execution_status == "DRAFTS_CREATED"),
        actionable_candidates_count=len(actionable_lines),
        abstained_missing_inputs_count=comp.abstained_missing_data_lines_count,
        status_note_vi=note,
        top_candidates=top_cands,
    )


def create_replenishment_plan(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateReplenishmentPlanRequest,
    commit: bool = True,
) -> tuple[ReplenishmentPlanDetailResponse, bool]:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    if commit:
        ensure_org_baseline_for_namespace(session, source_namespace=ns, settings=settings)
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    req_hash = _hash_create_plan(payload)

    if payload.idempotency_key:
        existing = session.scalar(
            select(ReplenishmentPlan).where(
                ReplenishmentPlan.source_namespace == ns,
                ReplenishmentPlan.create_idempotency_key == payload.idempotency_key,
            )
        )
        if existing is not None:
            if existing.create_payload_hash and existing.create_payload_hash != req_hash:
                raise ReplenishmentConflictError(
                    "Khóa chống gửi lặp kế hoạch bổ sung đã dùng cho nội dung khác.",
                    error_code="IDEMPOTENCY_KEY_CONFLICT",
                )
            full_ex = _load_plan_full(session, source_namespace=ns, plan_public_id=existing.public_id)
            locs_map = {
                int(l.id): l
                for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
            }
            _ensure_plan_scope_permitted(session, plan=full_ex, scope=scope, locs_by_id=locs_map)
            return _serialize_plan_detail(
                session, settings=settings, plan=full_ex, idempotent_replay=True
            ), True

    # Auto-pin single allowed location for SCOPED user if target_location_id was omitted
    effective_target_loc_pub = payload.target_location_id
    if (
        not effective_target_loc_pub
        and scope.enforced
        and not scope.has_all_access
        and len(scope.allowed_location_public_ids) == 1
    ):
        effective_target_loc_pub = next(iter(scope.allowed_location_public_ids))

    comp = compute_replenishment_evaluation(
        session,
        settings=settings,
        current_user=current_user,
        payload=ReplenishmentPolicyRequest(
            scope_mode=payload.scope_mode,
            target_location_id=effective_target_loc_pub,
            category=payload.category,
            product_id=payload.product_id,
            review_horizon_days=payload.review_horizon_days,
            target_service_level=payload.target_service_level,
            budget_cap_vnd=payload.budget_cap_vnd,
            include_open_drafts_in_position=payload.include_open_drafts_in_position,
            allow_internal_transfer_before_buy=payload.allow_internal_transfer_before_buy,
        ),
        ensure_baseline=commit,
    )

    if payload.submit_immediately and comp.actionable_lines_count == 0:
        raise ReplenishmentConflictError(
            "Kế hoạch chưa có dòng bổ sung hoặc điều chuyển khả thi nào để gửi phê duyệt (vui lòng kiểm tra dữ liệu thiếu hoặc lưu nháp).",
            error_code="REPLENISHMENT_PLAN_NO_ACTIONABLE_LINES",
        )

    locs_by_pub = {
        l.public_id: l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }
    prods_by_pub = {
        p.public_id: p
        for p in session.scalars(select(Product).where(Product.source_namespace == ns)).all()
    }
    sups_by_pub = {
        s.public_id: s
        for s in session.scalars(select(Supplier).where(Supplier.source_namespace == ns)).all()
    }
    terms_by_pub = {
        t.public_id: t
        for t in session.scalars(
            select(SupplierProductTerm).where(SupplierProductTerm.source_namespace == ns)
        ).all()
    }

    now = _utc_now()
    target_loc_row = locs_by_pub.get(effective_target_loc_pub) if effective_target_loc_pub else None
    init_status = "PENDING_APPROVAL" if payload.submit_immediately else "DRAFT"

    plan = ReplenishmentPlan(
        public_id=_gen_id("rpln"),
        source_namespace=ns,
        plan_code=_gen_code("DBH", now),
        title=payload.title,
        status=init_status,
        scope_mode=payload.scope_mode,
        target_location_id=target_loc_row.id if target_loc_row else None,
        category_filter=payload.category,
        formula_version="replenish-policy-v1.0",
        review_horizon_days=int(payload.review_horizon_days),
        target_service_level=payload.target_service_level,
        safety_factor_z=SERVICE_LEVEL_Z_FACTORS[payload.target_service_level],
        budget_cap_vnd=payload.budget_cap_vnd,
        include_open_drafts_in_position=payload.include_open_drafts_in_position,
        allow_internal_transfer_before_buy=payload.allow_internal_transfer_before_buy,
        pinned_snapshot_id=comp.snapshot_id,
        pinned_data_fingerprint=comp.data_fingerprint,
        pinned_forecast_suite_run_id=comp.forecast_suite_run_id,
        evaluated_lines_count=comp.evaluated_lines_count,
        actionable_lines_count=comp.actionable_lines_count,
        abstained_lines_count=comp.abstained_missing_data_lines_count,
        budget_deferred_lines_count=comp.budget_deferred_lines_count,
        recommended_transfer_base_qty=comp.total_recommended_transfer_base_qty,
        recommended_buy_base_qty=comp.total_recommended_buy_base_qty,
        estimated_total_buy_cost_vnd=Decimal(comp.estimated_total_buy_cost_vnd),
        current_version=1,
        execution_status="NOT_EXECUTED",
        create_idempotency_key=payload.idempotency_key,
        create_payload_hash=req_hash if payload.idempotency_key else None,
        notes=payload.notes,
        created_by_user_id=current_user.id,
        submitted_by_user_id=current_user.id if payload.submit_immediately else None,
        submitted_at=now if payload.submit_immediately else None,
        created_at=now,
        updated_at=now,
    )
    session.add(plan)
    session.flush()

    saved_lines = _lines_to_save(comp.lines)
    for idx, ln in enumerate(saved_lines, start=1):
        dloc = locs_by_pub[ln.destination_location_id]
        prod = prods_by_pub[ln.product_id]
        sup = sups_by_pub.get(ln.supplier_id) if ln.supplier_id else None
        term = terms_by_pub.get(ln.supplier_term_id) if ln.supplier_term_id else None
        donor = locs_by_pub.get(ln.donor_location_id) if ln.donor_location_id else None

        session.add(
            ReplenishmentPlanLine(
                public_id=_gen_id("rpll"),
                plan_id=plan.id,
                line_order=idx,
                destination_location_id=dloc.id,
                product_id=prod.id,
                external_product_id_snapshot=ln.external_product_id,
                product_name_snapshot=ln.product_name,
                category_snapshot=ln.category,
                base_unit_snapshot=ln.base_unit,
                eligibility_status=ln.eligibility_status,
                blocking_reasons_json=json.dumps(ln.blocking_reasons, ensure_ascii=False),
                on_hand_qty=ln.on_hand_qty,
                reserved_qty=ln.reserved_qty,
                sellable_qty=ln.sellable_qty,
                inbound_in_transit_qty=ln.inbound_in_transit_qty,
                confirmed_open_po_inbound_qty=ln.confirmed_open_po_inbound_qty,
                open_draft_po_inbound_qty=ln.open_draft_po_inbound_qty,
                open_draft_transfer_inbound_qty=ln.open_draft_transfer_inbound_qty,
                inventory_position_qty=ln.inventory_position_qty,
                forecast_scope_kind=ln.forecast_scope_kind,
                forecast_horizon_days=ln.forecast_horizon_days,
                forecast_model_type=ln.forecast_model_type,
                forecast_window_units=(
                    Decimal(str(ln.forecast_window_units))
                    if ln.forecast_window_units is not None
                    else None
                ),
                forecast_daily_demand_rate=(
                    Decimal(str(ln.forecast_daily_demand_rate))
                    if ln.forecast_daily_demand_rate is not None
                    else None
                ),
                forecast_daily_uncertainty_sd=(
                    Decimal(str(ln.forecast_daily_uncertainty_sd))
                    if ln.forecast_daily_uncertainty_sd is not None
                    else None
                ),
                forecast_wape_pct=(
                    Decimal(str(ln.forecast_wape_pct)) if ln.forecast_wape_pct is not None else None
                ),
                supplier_id=sup.id if sup else None,
                supplier_term_id=term.id if term else None,
                purchase_unit_snapshot=ln.purchase_unit,
                unit_conversion_factor_snapshot=ln.unit_conversion_factor,
                moq_purchase_units_snapshot=ln.moq_purchase_units,
                order_multiple_purchase_units_snapshot=ln.order_multiple_purchase_units,
                lead_time_days=ln.lead_time_days,
                protection_window_days=ln.protection_window_days,
                configured_safety_stock_units=ln.configured_safety_stock_units,
                computed_buffer_safety_stock_units=ln.computed_buffer_safety_stock_units,
                effective_safety_stock_units=ln.effective_safety_stock_units,
                target_stock_level_units=ln.target_stock_level_units,
                raw_shortage_base_qty=ln.raw_shortage_base_qty,
                donor_location_id=donor.id if donor else None,
                donor_surplus_available_qty=ln.donor_surplus_available_qty,
                system_suggested_transfer_base_qty=ln.system_suggested_transfer_base_qty,
                unconstrained_buy_purchase_qty=ln.unconstrained_buy_purchase_qty,
                system_suggested_buy_purchase_qty=ln.system_suggested_buy_purchase_qty,
                system_suggested_buy_base_qty=ln.system_suggested_buy_base_qty,
                rounding_uplift_base_qty=ln.rounding_uplift_base_qty,
                unit_cost_basis_source=ln.unit_cost_basis_source,
                verified_weighted_avg_base_cost_vnd=(
                    Decimal(ln.verified_weighted_avg_base_cost_vnd)
                    if ln.verified_weighted_avg_base_cost_vnd is not None
                    else None
                ),
                contract_purchase_unit_price_vnd=(
                    Decimal(ln.contract_purchase_unit_price_vnd)
                    if ln.contract_purchase_unit_price_vnd is not None
                    else None
                ),
                estimated_buy_cost_vnd=(
                    Decimal(ln.estimated_buy_cost_vnd)
                    if ln.estimated_buy_cost_vnd is not None
                    else None
                ),
                priority_score=Decimal(str(ln.priority_score)),
                priority_tier=ln.priority_tier,
                risk_level=ln.risk_level,
                risk_flags_json=json.dumps(ln.risk_flags, ensure_ascii=False),
                explanation_vi=ln.explanation_vi,
            )
        )

    session.add(
        ReplenishmentPlanVersion(
            public_id=_gen_id("rpvr"),
            plan_id=plan.id,
            version_number=1,
            change_kind="INITIAL_COMPUTATION",
            pinned_snapshot_id=comp.snapshot_id,
            pinned_data_fingerprint=comp.data_fingerprint,
            assumptions_json=comp.assumptions.model_dump_json(),
            summary_json=json.dumps(
                {
                    "actionable_lines_count": comp.actionable_lines_count,
                    "abstained_lines_count": comp.abstained_missing_data_lines_count,
                    "recommended_transfer_base_qty": comp.total_recommended_transfer_base_qty,
                    "recommended_buy_base_qty": comp.total_recommended_buy_base_qty,
                    "estimated_total_buy_cost_vnd": comp.estimated_total_buy_cost_vnd,
                },
                ensure_ascii=False,
            ),
            lines_snapshot_json=json.dumps(
                [l.model_dump(mode="json") for l in saved_lines],
                ensure_ascii=False,
            ),
            change_note="Khởi tạo kế hoạch bổ sung và phân bổ hàng v1",
            created_by_user_id=current_user.id,
            created_at=now,
        )
    )
    session.add(
        ReplenishmentPlanEvent(
            public_id=_gen_id("rpev"),
            plan_id=plan.id,
            version_number=1,
            event_type="SUBMITTED" if payload.submit_immediately else "CREATED_DRAFT",
            note=(
                "Tạo và gửi phê duyệt kế hoạch bổ sung hàng"
                if payload.submit_immediately
                else "Lưu bản nháp kế hoạch bổ sung hàng"
            ),
            actor_user_id=current_user.id,
            created_at=now,
        )
    )

    try:
        if commit:
            session.commit()
        else:
            session.flush()
    except IntegrityError as exc:
        session.rollback()
        if payload.idempotency_key:
            raced = session.scalar(
                select(ReplenishmentPlan).where(
                    ReplenishmentPlan.source_namespace == ns,
                    ReplenishmentPlan.create_idempotency_key == payload.idempotency_key,
                )
            )
            if raced is not None:
                if raced.create_payload_hash and raced.create_payload_hash != req_hash:
                    raise ReplenishmentConflictError(
                        "Khóa chống gửi lặp kế hoạch bổ sung đã dùng cho nội dung khác.",
                        error_code="IDEMPOTENCY_KEY_CONFLICT",
                    ) from exc
                full_r = _load_plan_full(session, source_namespace=ns, plan_public_id=raced.public_id)
                return _serialize_plan_detail(
                    session, settings=settings, plan=full_r, idempotent_replay=True
                ), True
        raise ReplenishmentConflictError(
            "Không thể tạo kế hoạch bổ sung do xung đột đồng thời; vui lòng thử lại."
        ) from exc

    session.expire_all()
    created_full = _load_plan_full(session, source_namespace=ns, plan_public_id=plan.public_id)
    return _serialize_plan_detail(session, settings=settings, plan=created_full), False


@hide_cost_without_permission
def list_replenishment_plans(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    status_filter: str | None = None,
    location_id: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> ReplenishmentPlansListResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    locs_by_id = {
        int(l.id): l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }

    conds = [ReplenishmentPlan.source_namespace == ns]
    if scope.enforced and not scope.has_all_access:
        conds.append(ReplenishmentPlan.scope_mode == "LOCATION")
        conds.append(ReplenishmentPlan.target_location_id.in_(scope.allowed_location_ids))
    if location_id and location_id.strip():
        loc = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == location_id.strip(),
            )
        )
        if loc is None:
            raise ReplenishmentNotFoundError("Không tìm thấy đơn vị lọc.")
        if scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, loc.public_id)
        conds.append(ReplenishmentPlan.target_location_id == loc.id)
    if status_filter and status_filter.strip():
        conds.append(ReplenishmentPlan.status == status_filter.strip().upper())

    total = int(
        session.scalar(select(func.count(ReplenishmentPlan.id)).where(*conds)) or 0
    )
    rows = session.scalars(
        select(ReplenishmentPlan)
        .where(*conds)
        .order_by(ReplenishmentPlan.created_at.desc(), ReplenishmentPlan.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    active_snap_id: str | None = None
    try:
        snap = pin_active_snapshot(settings)
        active_snap_id = snap.manifest.snapshot_id or snap.manifest.gold_run_id
    except Exception:
        pass

    actors = _resolve_user_names(
        session,
        [uid for r in rows for uid in (r.created_by_user_id, r.decided_by_user_id)],
    )
    dec_ids = [r.linked_decision_proposal_id for r in rows if r.linked_decision_proposal_id is not None]
    dec_pub_by_id = (
        {
            int(did): dpub
            for did, dpub in session.execute(
                select(DecisionProposal.id, DecisionProposal.public_id).where(
                    DecisionProposal.id.in_(dec_ids)
                )
            ).all()
        }
        if dec_ids
        else {}
    )

    items = [
        ReplenishmentPlanSummaryItem(
            plan_id=r.public_id,
            plan_code=r.plan_code,
            title=r.title,
            status=r.status,  # type: ignore[arg-type]
            execution_status=r.execution_status,  # type: ignore[arg-type]
            scope_mode=r.scope_mode,  # type: ignore[arg-type]
            target_location_id=(
                locs_by_id[int(r.target_location_id)].public_id
                if r.target_location_id and int(r.target_location_id) in locs_by_id
                else None
            ),
            target_location_name=(
                locs_by_id[int(r.target_location_id)].location_name
                if r.target_location_id and int(r.target_location_id) in locs_by_id
                else "Toàn bộ đơn vị được cấp"
            ),
            review_horizon_days=int(r.review_horizon_days),  # type: ignore[arg-type]
            target_service_level=r.target_service_level,  # type: ignore[arg-type]
            current_version=int(r.current_version),
            pinned_snapshot_id=r.pinned_snapshot_id,
            is_snapshot_stale=bool(
                r.pinned_snapshot_id and active_snap_id and r.pinned_snapshot_id != active_snap_id
            ),
            actionable_lines_count=int(r.actionable_lines_count),
            abstained_lines_count=int(r.abstained_lines_count),
            recommended_transfer_base_qty=int(r.recommended_transfer_base_qty),
            recommended_buy_base_qty=int(r.recommended_buy_base_qty),
            estimated_total_buy_cost_vnd=_fmt_vnd_int(r.estimated_total_buy_cost_vnd),
            budget_cap_vnd=_fmt_vnd_int(r.budget_cap_vnd) if r.budget_cap_vnd is not None else None,
            linked_decision_proposal_id=(
                dec_pub_by_id.get(int(r.linked_decision_proposal_id))
                if r.linked_decision_proposal_id
                else None
            ),
            created_by_display_name=actors.get(r.created_by_user_id, "Người lập"),
            decided_by_display_name=(
                actors.get(r.decided_by_user_id) if r.decided_by_user_id else None
            ),
            decided_at=r.decided_at,
            executed_at=r.executed_at,
            created_at=r.created_at,
            updated_at=r.updated_at,
        )
        for r in rows
    ]
    return ReplenishmentPlansListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=math.ceil(total / page_size) if total > 0 else 0,
    )


@hide_cost_without_permission
def get_replenishment_plan_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    plan_id: str,
) -> ReplenishmentPlanDetailResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    locs_by_id = {
        int(l.id): l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }
    plan = _load_plan_full(session, source_namespace=ns, plan_public_id=plan_id)
    _ensure_plan_scope_permitted(session, plan=plan, scope=scope, locs_by_id=locs_by_id)
    return _serialize_plan_detail(session, settings=settings, plan=plan)


def adjust_replenishment_plan(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    plan_id: str,
    payload: AdjustReplenishmentPlanRequest,
    commit: bool = True,
) -> ReplenishmentPlanDetailResponse:
    """Create a new immutable version (v2, v3, ...) from manager adjustments or active snapshot refresh."""
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    locs_by_id = {
        int(l.id): l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }
    plan = _load_plan_full(session, source_namespace=ns, plan_public_id=plan_id, for_update=True)
    _ensure_plan_scope_permitted(session, plan=plan, scope=scope, locs_by_id=locs_by_id)

    if plan.status not in ("DRAFT", "PENDING_APPROVAL"):
        raise ReplenishmentConflictError(
            "Chỉ có thể điều chỉnh hoặc làm mới kế hoạch đang ở trạng thái Bản nháp hoặc Chờ phê duyệt.",
            error_code="REPLENISHMENT_PLAN_IMMUTABLE",
        )
    if int(plan.current_version) != int(payload.expected_version):
        raise ReplenishmentConflictError(
            f"Phiên bản kế hoạch hiện tại là v{plan.current_version} (khác v{payload.expected_version}); vui lòng tải lại trước khi lưu.",
            error_code="REPLENISHMENT_VERSION_CONFLICT",
        )

    now = _utc_now()
    if payload.clear_budget_cap:
        plan.budget_cap_vnd = None
    elif payload.budget_cap_vnd is not None:
        plan.budget_cap_vnd = payload.budget_cap_vnd

    change_kind = "MANAGER_ADJUSTMENT"
    if payload.refresh_from_active_snapshot:
        change_kind = "SNAPSHOT_REFRESH"
        tloc = locs_by_id.get(int(plan.target_location_id)) if plan.target_location_id else None
        comp = compute_replenishment_evaluation(
            session,
            settings=settings,
            current_user=current_user,
            payload=ReplenishmentPolicyRequest(
                scope_mode=plan.scope_mode,  # type: ignore[arg-type]
                target_location_id=tloc.public_id if tloc else None,
                category=plan.category_filter,
                review_horizon_days=int(plan.review_horizon_days),  # type: ignore[arg-type]
                target_service_level=plan.target_service_level,  # type: ignore[arg-type]
                budget_cap_vnd=plan.budget_cap_vnd,
                include_open_drafts_in_position=bool(plan.include_open_drafts_in_position),
                allow_internal_transfer_before_buy=bool(plan.allow_internal_transfer_before_buy),
            ),
        )
        plan.pinned_snapshot_id = comp.snapshot_id
        plan.pinned_data_fingerprint = comp.data_fingerprint
        plan.pinned_forecast_suite_run_id = comp.forecast_suite_run_id
        locs_by_pub = {l.public_id: l for l in locs_by_id.values()}
        sups_by_pub = {
            s.public_id: s
            for s in session.scalars(select(Supplier).where(Supplier.source_namespace == ns)).all()
        }
        terms_by_pub = {
            t.public_id: t
            for t in session.scalars(
                select(SupplierProductTerm).where(SupplierProductTerm.source_namespace == ns)
            ).all()
        }
        comp_by_pair = {
            (ln.destination_location_id, ln.external_product_id): ln for ln in comp.lines
        }
        for pline in plan.lines:
            dloc = locs_by_id.get(int(pline.destination_location_id))
            refreshed = comp_by_pair.get(
                (dloc.public_id if dloc else "", pline.external_product_id_snapshot)
            )
            if refreshed is None:
                continue
            pline.eligibility_status = refreshed.eligibility_status
            pline.blocking_reasons_json = json.dumps(refreshed.blocking_reasons, ensure_ascii=False)
            pline.on_hand_qty = refreshed.on_hand_qty
            pline.reserved_qty = refreshed.reserved_qty
            pline.sellable_qty = refreshed.sellable_qty
            pline.inbound_in_transit_qty = refreshed.inbound_in_transit_qty
            pline.confirmed_open_po_inbound_qty = refreshed.confirmed_open_po_inbound_qty
            pline.open_draft_po_inbound_qty = refreshed.open_draft_po_inbound_qty
            pline.open_draft_transfer_inbound_qty = refreshed.open_draft_transfer_inbound_qty
            pline.inventory_position_qty = refreshed.inventory_position_qty
            pline.forecast_scope_kind = refreshed.forecast_scope_kind
            pline.forecast_model_type = refreshed.forecast_model_type
            pline.forecast_window_units = (
                Decimal(str(refreshed.forecast_window_units))
                if refreshed.forecast_window_units is not None
                else None
            )
            pline.forecast_daily_demand_rate = (
                Decimal(str(refreshed.forecast_daily_demand_rate))
                if refreshed.forecast_daily_demand_rate is not None
                else None
            )
            pline.forecast_daily_uncertainty_sd = (
                Decimal(str(refreshed.forecast_daily_uncertainty_sd))
                if refreshed.forecast_daily_uncertainty_sd is not None
                else None
            )
            pline.forecast_wape_pct = (
                Decimal(str(refreshed.forecast_wape_pct))
                if refreshed.forecast_wape_pct is not None
                else None
            )
            rsup = sups_by_pub.get(refreshed.supplier_id) if refreshed.supplier_id else None
            rterm = terms_by_pub.get(refreshed.supplier_term_id) if refreshed.supplier_term_id else None
            rdonor = locs_by_pub.get(refreshed.donor_location_id) if refreshed.donor_location_id else None
            pline.supplier_id = rsup.id if rsup else None
            pline.supplier_term_id = rterm.id if rterm else None
            pline.purchase_unit_snapshot = refreshed.purchase_unit
            pline.unit_conversion_factor_snapshot = refreshed.unit_conversion_factor
            pline.moq_purchase_units_snapshot = refreshed.moq_purchase_units
            pline.order_multiple_purchase_units_snapshot = refreshed.order_multiple_purchase_units
            pline.lead_time_days = refreshed.lead_time_days
            pline.protection_window_days = refreshed.protection_window_days
            pline.configured_safety_stock_units = refreshed.configured_safety_stock_units
            pline.computed_buffer_safety_stock_units = refreshed.computed_buffer_safety_stock_units
            pline.effective_safety_stock_units = refreshed.effective_safety_stock_units
            pline.target_stock_level_units = refreshed.target_stock_level_units
            pline.raw_shortage_base_qty = refreshed.raw_shortage_base_qty
            pline.donor_location_id = rdonor.id if rdonor else None
            pline.donor_surplus_available_qty = refreshed.donor_surplus_available_qty
            pline.system_suggested_transfer_base_qty = refreshed.system_suggested_transfer_base_qty
            pline.unconstrained_buy_purchase_qty = refreshed.unconstrained_buy_purchase_qty
            pline.system_suggested_buy_purchase_qty = refreshed.system_suggested_buy_purchase_qty
            pline.system_suggested_buy_base_qty = refreshed.system_suggested_buy_base_qty
            pline.rounding_uplift_base_qty = refreshed.rounding_uplift_base_qty
            pline.unit_cost_basis_source = refreshed.unit_cost_basis_source
            pline.verified_weighted_avg_base_cost_vnd = (
                Decimal(refreshed.verified_weighted_avg_base_cost_vnd)
                if refreshed.verified_weighted_avg_base_cost_vnd is not None
                else None
            )
            pline.contract_purchase_unit_price_vnd = (
                Decimal(refreshed.contract_purchase_unit_price_vnd)
                if refreshed.contract_purchase_unit_price_vnd is not None
                else None
            )
            pline.estimated_buy_cost_vnd = (
                Decimal(refreshed.estimated_buy_cost_vnd)
                if refreshed.estimated_buy_cost_vnd is not None
                else None
            )
            pline.priority_score = Decimal(str(refreshed.priority_score))
            pline.priority_tier = refreshed.priority_tier
            pline.risk_level = refreshed.risk_level
            pline.risk_flags_json = json.dumps(refreshed.risk_flags, ensure_ascii=False)
            pline.explanation_vi = refreshed.explanation_vi
            if refreshed.eligibility_status == "ABSTAINED_MISSING_INPUTS":
                pline.manager_transfer_base_qty = None
                pline.manager_buy_purchase_qty = None
                pline.manager_buy_base_qty = None

    lines_by_pub = {ln.public_id: ln for ln in plan.lines}
    for adj in payload.adjustments:
        ln = lines_by_pub.get(adj.line_id.strip())
        if ln is None:
            raise ReplenishmentNotFoundError(f"Không tìm thấy dòng kế hoạch '{adj.line_id}'.")
        if ln.eligibility_status == "ABSTAINED_MISSING_INPUTS":
            raise ReplenishmentConflictError(
                f"Dòng '{ln.product_name_snapshot}' đang thiếu dữ liệu căn cứ nên không được phép gán số lượng thủ công.",
                error_code="REPLENISHMENT_LINE_MISSING_INPUTS",
            )

        if adj.manager_transfer_base_qty is not None:
            q_trf = int(adj.manager_transfer_base_qty)
            if q_trf > 0:
                if ln.donor_location_id is None:
                    raise InvalidReplenishmentOperationError(
                        f"Dòng '{ln.product_name_snapshot}' không có kho dư nguồn hợp lệ để điều chuyển nội bộ.",
                        error_code="INVALID_DONOR_TRANSFER",
                    )
                max_surp = int(ln.donor_surplus_available_qty or 0)
                if q_trf > max_surp:
                    raise ReplenishmentConflictError(
                        f"Số lượng điều chuyển ({q_trf}) vượt mức tồn dư khả dụng của kho nguồn ({max_surp}).",
                        error_code="TRANSFER_EXCEEDS_DONOR_SURPLUS",
                    )
            ln.manager_transfer_base_qty = q_trf

        if adj.manager_buy_purchase_qty is not None:
            q_buy_p = int(adj.manager_buy_purchase_qty)
            if q_buy_p > 0:
                if ln.supplier_id is None or ln.supplier_term_id is None:
                    raise InvalidReplenishmentOperationError(
                        f"Dòng '{ln.product_name_snapshot}' chưa có điều khoản nhà cung cấp để đặt mua.",
                        error_code="MISSING_SUPPLIER_TERMS",
                    )
                moq_p = int(ln.moq_purchase_units_snapshot or 1)
                mult_p = int(ln.order_multiple_purchase_units_snapshot or 1)
                conv = int(ln.unit_conversion_factor_snapshot or 1)
                if q_buy_p < moq_p:
                    raise InvalidReplenishmentOperationError(
                        f"Số lượng đặt mua '{ln.product_name_snapshot}' ({q_buy_p}) thấp hơn mức đặt tối thiểu ({moq_p} {ln.purchase_unit_snapshot}).",
                        error_code="PO_MOQ_VIOLATION",
                    )
                if q_buy_p % mult_p != 0:
                    raise InvalidReplenishmentOperationError(
                        f"Số lượng đặt mua '{ln.product_name_snapshot}' ({q_buy_p}) phải là bội số của {mult_p} {ln.purchase_unit_snapshot}.",
                        error_code="PO_ORDER_MULTIPLE_VIOLATION",
                    )
                ln.manager_buy_purchase_qty = q_buy_p
                ln.manager_buy_base_qty = q_buy_p * conv
            else:
                ln.manager_buy_purchase_qty = 0
                ln.manager_buy_base_qty = 0

        ln.manager_override_reason = adj.override_reason

    # Recompute effective totals, donor group surplus caps & validate budget cap!
    tot_trf = 0
    tot_buy_b = 0
    tot_cost = Decimal("0")
    act_cnt = 0
    donor_group_totals: dict[tuple[int, int], tuple[int, int]] = {}
    for ln in plan.lines:
        eff_trf, eff_buy_p, eff_buy_b, eff_cost = _effective_line_quantities(ln)
        if eff_trf is None:
            continue
        if eff_trf > 0 and ln.donor_location_id is not None:
            g_key = (int(ln.donor_location_id), int(ln.product_id))
            prev_sum, prev_cap = donor_group_totals.get(
                g_key, (0, int(ln.donor_surplus_available_qty or 0))
            )
            new_sum = prev_sum + int(eff_trf)
            eff_cap = max(prev_cap, int(ln.donor_surplus_available_qty or 0))
            if new_sum > eff_cap:
                raise ReplenishmentConflictError(
                    f"Tổng lượng điều chuyển mặt hàng '{ln.product_name_snapshot}' từ cùng kho nguồn ({new_sum}) vượt mức tồn dư khả dụng ({eff_cap}).",
                    error_code="TRANSFER_EXCEEDS_DONOR_SURPLUS",
                )
            donor_group_totals[g_key] = (new_sum, eff_cap)
        if eff_trf > 0 or (eff_buy_b or 0) > 0:
            act_cnt += 1
        tot_trf += eff_trf
        tot_buy_b += int(eff_buy_b or 0)
        tot_cost += eff_cost or Decimal("0")
        if eff_trf > 0 and (eff_buy_b or 0) > 0:
            ln.eligibility_status = "RECOMMENDED_MIXED"
        elif (eff_buy_b or 0) > 0:
            ln.eligibility_status = "RECOMMENDED_BUY"
        elif eff_trf > 0:
            ln.eligibility_status = "RECOMMENDED_TRANSFER"
        elif (ln.raw_shortage_base_qty or 0) == 0:
            ln.eligibility_status = "SUFFICIENT_INVENTORY_POSITION"
        else:
            ln.eligibility_status = "BUDGET_DEFERRED"

    if plan.budget_cap_vnd is not None and tot_cost > Decimal(plan.budget_cap_vnd):
        raise ReplenishmentConflictError(
            f"Tổng giá trị đặt mua sau điều chỉnh ({_fmt_vnd_int(tot_cost)} VND) vượt trần ngân sách ({_fmt_vnd_int(plan.budget_cap_vnd)} VND).",
            error_code="BUDGET_CAP_EXCEEDED",
        )

    next_ver = int(plan.current_version) + 1
    plan.current_version = next_ver
    plan.actionable_lines_count = act_cnt
    plan.recommended_transfer_base_qty = tot_trf
    plan.recommended_buy_base_qty = tot_buy_b
    plan.estimated_total_buy_cost_vnd = tot_cost
    plan.updated_at = now

    assumptions = _build_policy_assumptions(
        scope_mode=plan.scope_mode,
        review_horizon_days=int(plan.review_horizon_days),  # type: ignore[arg-type]
        target_service_level=plan.target_service_level,  # type: ignore[arg-type]
        budget_cap_vnd=plan.budget_cap_vnd,
        include_open_drafts=bool(plan.include_open_drafts_in_position),
        allow_transfer_first=bool(plan.allow_internal_transfer_before_buy),
    )
    session.add(
        ReplenishmentPlanVersion(
            public_id=_gen_id("rpvr"),
            plan_id=plan.id,
            version_number=next_ver,
            change_kind=change_kind,
            pinned_snapshot_id=plan.pinned_snapshot_id,
            pinned_data_fingerprint=plan.pinned_data_fingerprint,
            assumptions_json=assumptions.model_dump_json(),
            summary_json=json.dumps(
                {
                    "actionable_lines_count": act_cnt,
                    "recommended_transfer_base_qty": tot_trf,
                    "recommended_buy_base_qty": tot_buy_b,
                    "estimated_total_buy_cost_vnd": _fmt_vnd_int(tot_cost),
                },
                ensure_ascii=False,
            ),
            lines_snapshot_json=json.dumps(
                [
                    {
                        "line_id": ln.public_id,
                        "product": ln.external_product_id_snapshot,
                        "manager_transfer_base_qty": ln.manager_transfer_base_qty,
                        "manager_buy_purchase_qty": ln.manager_buy_purchase_qty,
                        "override_reason": ln.manager_override_reason,
                    }
                    for ln in plan.lines
                ],
                ensure_ascii=False,
            ),
            change_note=payload.change_note,
            created_by_user_id=current_user.id,
            created_at=now,
        )
    )
    session.add(
        ReplenishmentPlanEvent(
            public_id=_gen_id("rpev"),
            plan_id=plan.id,
            version_number=next_ver,
            event_type="SNAPSHOT_REFRESHED" if change_kind == "SNAPSHOT_REFRESH" else "ADJUSTED_VERSION",
            note=payload.change_note,
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    if commit:
        session.commit()
    else:
        session.flush()
    session.expire_all()
    reloaded = _load_plan_full(session, source_namespace=ns, plan_public_id=plan.public_id)
    return _serialize_plan_detail(session, settings=settings, plan=reloaded)


def submit_replenishment_plan(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    plan_id: str,
    payload: SubmitReplenishmentPlanRequest,
) -> ReplenishmentPlanDetailResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    locs_by_id = {
        int(l.id): l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }
    plan = _load_plan_full(session, source_namespace=ns, plan_public_id=plan_id, for_update=True)
    _ensure_plan_scope_permitted(session, plan=plan, scope=scope, locs_by_id=locs_by_id)

    if plan.status != "DRAFT":
        raise ReplenishmentConflictError(
            "Chỉ có thể gửi phê duyệt kế hoạch đang ở trạng thái Bản nháp.",
            error_code="REPLENISHMENT_INVALID_STATUS_TRANSITION",
        )
    if int(plan.actionable_lines_count) <= 0:
        raise ReplenishmentConflictError(
            "Kế hoạch chưa có dòng bổ sung hoặc điều chuyển nào lớn hơn 0 để gửi phê duyệt.",
            error_code="REPLENISHMENT_PLAN_NO_ACTIONABLE_LINES",
        )

    now = _utc_now()
    plan.status = "PENDING_APPROVAL"
    plan.submitted_by_user_id = current_user.id
    plan.submitted_at = now
    plan.updated_at = now
    session.add(
        ReplenishmentPlanEvent(
            public_id=_gen_id("rpev"),
            plan_id=plan.id,
            version_number=int(plan.current_version),
            event_type="SUBMITTED",
            note=payload.note or "Gửi kế hoạch bổ sung hàng chờ phê duyệt",
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    session.commit()
    session.expire_all()
    reloaded = _load_plan_full(session, source_namespace=ns, plan_public_id=plan.public_id)
    return _serialize_plan_detail(session, settings=settings, plan=reloaded)


def _create_drafts_in_tx(
    session: Session,
    *,
    ns: str,
    plan: ReplenishmentPlan,
    scope: UserLocationScope,
    locs_by_id: dict[int, OrgLocation],
    current_user: AuthUserPublic,
    idempotency_key: str,
    note: str | None,
    now: datetime,
) -> None:
    """Atomically create DRAFT PurchaseOrders and DRAFT StockTransfers on the caller's transaction."""
    # Check donor locations permission and live donor sellable stock under FOR UPDATE!
    trf_lines = [
        ln
        for ln in plan.lines
        if ln.eligibility_status != "ABSTAINED_MISSING_INPUTS"
        and (_effective_line_quantities(ln)[0] or 0) > 0
    ]
    buy_lines = [
        ln
        for ln in plan.lines
        if ln.eligibility_status != "ABSTAINED_MISSING_INPUTS"
        and (_effective_line_quantities(ln)[1] or 0) > 0
    ]
    if not trf_lines and not buy_lines:
        raise ReplenishmentConflictError(
            "Kế hoạch không có dòng mua hàng hoặc điều chuyển nào lớn hơn 0 để sinh chứng từ nháp.",
            error_code="REPLENISHMENT_PLAN_NO_ACTIONABLE_LINES",
        )

    # Lock donor balances in deterministic ascending (location_id, product_id) order
    if trf_lines:
        donor_pairs = sorted(
            {(int(ln.donor_location_id), int(ln.product_id)) for ln in trf_lines if ln.donor_location_id}
        )
        for d_lid, _ in donor_pairs:
            dloc = locs_by_id.get(d_lid)
            if dloc is not None and scope.enforced and not scope.has_all_access:
                assert_location_id_permitted(scope, dloc.public_id)

        locked_donor_bals: dict[tuple[int, int], StockBalance] = {}
        for d_lid, pid in donor_pairs:
            bal = session.scalar(
                select(StockBalance)
                .where(
                    StockBalance.source_namespace == ns,
                    StockBalance.location_id == d_lid,
                    StockBalance.product_id == pid,
                )
                .with_for_update()
                .execution_options(populate_existing=True)
            )
            if bal is not None:
                locked_donor_bals[(d_lid, pid)] = bal

        req_by_donor_prod: dict[tuple[int, int], int] = {}
        for ln in trf_lines:
            assert ln.donor_location_id is not None
            eff_trf, _, _, _ = _effective_line_quantities(ln)
            key = (int(ln.donor_location_id), int(ln.product_id))
            req_by_donor_prod[key] = req_by_donor_prod.get(key, 0) + int(eff_trf or 0)

        blocked_lots = lot_stock_map(session, source_namespace=ns, product_ids=[pid for _, pid in req_by_donor_prod])
        for (d_lid, pid), req_q in req_by_donor_prod.items():
            bal = locked_donor_bals.get((d_lid, pid))
            sellable_now = sellable_units(bal, blocked_lots)
            if req_q > sellable_now:
                dloc = locs_by_id.get(d_lid)
                raise ReplenishmentConflictError(
                    f"Tồn khả dụng tại kho xuất '{dloc.location_name if dloc else d_lid}' hiện còn {sellable_now}, không đủ để tạo phiếu chuyển kho nháp ({req_q}).",
                    error_code="INSUFFICIENT_DONOR_STOCK",
                )

        # Group transfer lines by (donor_location_id, destination_location_id)
        trf_groups: dict[tuple[int, int], list[ReplenishmentPlanLine]] = {}
        for ln in trf_lines:
            assert ln.donor_location_id is not None
            trf_groups.setdefault(
                (int(ln.donor_location_id), int(ln.destination_location_id)), []
            ).append(ln)

        for (src_lid, dst_lid), grp_lines in sorted(trf_groups.items()):
            trf_doc = StockTransfer(
                public_id=_gen_id("trf"),
                source_namespace=ns,
                transfer_code=_gen_code("CK", now),
                source_location_id=src_lid,
                destination_location_id=dst_lid,
                status="DRAFT",
                note=(
                    f"Sinh nháp từ kế hoạch bổ sung {plan.plan_code} (v{plan.current_version})"
                    + (f" — {note}" if note else "")
                )[:500],
                created_by_user_id=current_user.id,
                created_at=now,
                updated_at=now,
            )
            session.add(trf_doc)
            session.flush()
            for ln in grp_lines:
                eff_trf, _, _, _ = _effective_line_quantities(ln)
                session.add(
                    StockTransferLine(
                        transfer_id=trf_doc.id,
                        product_id=ln.product_id,
                        requested_qty=int(eff_trf or 0),
                        dispatched_qty=0,
                        received_qty=0,
                        returned_to_source_qty=0,
                        transit_loss_qty=0,
                        line_note=f"Bổ sung theo {plan.plan_code}"[:300],
                    )
                )
                ln.generated_transfer_id = trf_doc.id

    # Group buy lines by (destination_location_id, supplier_id) -> create DRAFT PurchaseOrders!
    if buy_lines:
        po_groups: dict[tuple[int, int], list[ReplenishmentPlanLine]] = {}
        for ln in buy_lines:
            if ln.supplier_id is None:
                raise ReplenishmentConflictError(
                    f"Dòng '{ln.product_name_snapshot}' thiếu nhà cung cấp hợp lệ.",
                    error_code="MISSING_SUPPLIER_TERMS",
                )
            po_groups.setdefault(
                (int(ln.destination_location_id), int(ln.supplier_id)), []
            ).append(ln)

        order_dt = vietnam_date(now)
        for (dst_lid, sup_id), grp_lines in sorted(po_groups.items()):
            sup = session.get(Supplier, sup_id)
            if sup is None or sup.status != "ACTIVE":
                raise ReplenishmentConflictError(
                    "Nhà cung cấp trên kế hoạch đã ngừng hoạt động; vui lòng cập nhật kế hoạch.",
                    error_code="SUPPLIER_INACTIVE",
                )
            max_lead = int(sup.default_lead_time_days)
            tot_po_amt = Decimal("0.00")
            prepared_po_lines: list[tuple[ReplenishmentPlanLine, SupplierProductTerm, int, int, Decimal, Decimal, Decimal]] = []

            for ln in grp_lines:
                _, eff_buy_p, _, _ = _effective_line_quantities(ln)
                qty_p = int(eff_buy_p or 0)
                term = (
                    session.get(SupplierProductTerm, ln.supplier_term_id)
                    if ln.supplier_term_id is not None
                    else None
                )
                if term is None or not term.is_active:
                    raise ReplenishmentConflictError(
                        f"Điều khoản cung ứng của '{ln.product_name_snapshot}' không còn hiệu lực.",
                        error_code="MISSING_SUPPLIER_TERMS",
                    )
                conv = int(term.unit_conversion_factor)
                qty_b = qty_p * conv
                price_p = Decimal(term.contract_unit_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                cost_b = (price_p / Decimal(conv)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
                line_amt = (price_p * Decimal(qty_p)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                tot_po_amt += line_amt
                max_lead = max(max_lead, int(term.lead_time_days))
                prepared_po_lines.append((ln, term, qty_p, qty_b, price_p, cost_b, line_amt))

            po_doc = PurchaseOrder(
                public_id=_gen_id("po"),
                source_namespace=ns,
                po_code=_gen_code("DMH", now),
                supplier_id=sup.id,
                destination_location_id=dst_lid,
                status="DRAFT",
                order_date=order_dt,
                expected_delivery_date=order_dt + timedelta(days=max_lead),
                currency="VND",
                over_receipt_policy="STRICT_NO_OVER_RECEIPT",
                payment_settlement_status="UNTRACKED_NO_AP_SCOPE",
                payment_terms_days_snapshot=int(sup.payment_terms_days),
                total_ordered_amount=tot_po_amt,
                total_received_actual_amount=Decimal("0.00"),
                note=(
                    f"Sinh đơn mua nháp từ kế hoạch bổ sung {plan.plan_code} (v{plan.current_version})"
                    + (f" — {note}" if note else "")
                ),
                created_by_user_id=current_user.id,
                created_at=now,
                updated_at=now,
            )
            session.add(po_doc)
            session.flush()

            for ln, term, qty_p, qty_b, price_p, cost_b, line_amt in prepared_po_lines:
                session.add(
                    PurchaseOrderLine(
                        purchase_order_id=po_doc.id,
                        product_id=ln.product_id,
                        supplier_term_id=term.id,
                        purchase_unit=term.purchase_unit,
                        base_stock_unit=term.base_stock_unit,
                        unit_conversion_factor=int(term.unit_conversion_factor),
                        ordered_purchase_qty=qty_p,
                        ordered_base_qty=qty_b,
                        po_unit_price_purchase=price_p,
                        po_unit_cost_base=cost_b,
                        line_ordered_amount=line_amt,
                        lead_time_days_snapshot=int(term.lead_time_days),
                        moq_purchase_units_snapshot=int(term.moq_purchase_units),
                        received_accepted_base_qty=0,
                        damaged_at_receipt_base_qty=0,
                        shortage_at_receipt_base_qty=0,
                        closed_unfulfilled_base_qty=0,
                        remaining_base_qty=qty_b,
                        returned_to_vendor_base_qty=0,
                        line_note=f"Từ kế hoạch {plan.plan_code}"[:300],
                    )
                )
                ln.generated_po_id = po_doc.id

            session.add(
                PurchaseOrderEvent(
                    public_id=_gen_id("poev"),
                    purchase_order_id=po_doc.id,
                    event_type="CREATED_DRAFT",
                    from_status=None,
                    to_status="DRAFT",
                    reference_code=plan.plan_code,
                    note=f"Tạo đơn mua hàng nháp từ kế hoạch bổ sung đã duyệt {plan.plan_code}",
                    actor_user_id=current_user.id,
                    created_at=now,
                )
            )

    plan.execution_status = "DRAFTS_CREATED"
    plan.execution_idempotency_key = idempotency_key
    plan.executed_by_user_id = current_user.id
    plan.executed_at = now
    plan.updated_at = now
    session.add(
        ReplenishmentPlanEvent(
            public_id=_gen_id("rpev"),
            plan_id=plan.id,
            version_number=int(plan.current_version),
            event_type="DRAFTS_GENERATED",
            note=note or "Khởi tạo đơn mua hàng nháp và phiếu chuyển kho nháp từ kế hoạch đã duyệt",
            actor_user_id=current_user.id,
            created_at=now,
        )
    )


def approve_replenishment_plan(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    plan_id: str,
    payload: ApproveReplenishmentPlanRequest,
    commit: bool = True,
) -> tuple[ReplenishmentPlanDetailResponse, bool]:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    locs_by_id = {
        int(l.id): l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }
    plan = _load_plan_full(session, source_namespace=ns, plan_public_id=plan_id, for_update=True)
    _ensure_plan_scope_permitted(session, plan=plan, scope=scope, locs_by_id=locs_by_id)

    if plan.status == "APPROVED":
        if plan.approval_idempotency_key == payload.idempotency_key:
            session.rollback()
            reloaded = _load_plan_full(session, source_namespace=ns, plan_public_id=plan.public_id)
            return _serialize_plan_detail(
                session, settings=settings, plan=reloaded, idempotent_replay=True
            ), True
        raise ReplenishmentConflictError(
            "Kế hoạch bổ sung đã được phê duyệt trước đó.",
            error_code="REPLENISHMENT_ALREADY_APPROVED",
        )

    if plan.status not in ("DRAFT", "PENDING_APPROVAL"):
        raise ReplenishmentConflictError(
            f"Không thể phê duyệt kế hoạch đang ở trạng thái '{plan.status}'.",
            error_code="REPLENISHMENT_INVALID_STATUS_TRANSITION",
        )

    if int(plan.current_version) != int(payload.expected_version):
        raise ReplenishmentConflictError(
            f"Phiên bản kế hoạch đã thay đổi sang v{plan.current_version} (khác v{payload.expected_version}).",
            error_code="REPLENISHMENT_VERSION_CONFLICT",
        )

    if int(plan.actionable_lines_count) <= 0:
        raise ReplenishmentConflictError(
            "Kế hoạch không có dòng bổ sung hoặc điều chuyển nào khả thi để phê duyệt.",
            error_code="REPLENISHMENT_PLAN_NO_ACTIONABLE_LINES",
        )

    # Snapshot staleness check (same governance discipline as DECISION-50!)
    try:
        snap = pin_active_snapshot(settings)
        active_snap_id = snap.manifest.snapshot_id or snap.manifest.gold_run_id
    except Exception:
        active_snap_id = None

    if plan.pinned_snapshot_id and active_snap_id and plan.pinned_snapshot_id != active_snap_id:
        raise ReplenishmentConflictError(
            "Phiên bản dữ liệu phân tích hiện hành đã mới hơn bản chụp gắn trên kế hoạch; vui lòng làm mới dẫn chứng sang phiên bản kế tiếp trước khi duyệt.",
            error_code="REPLENISHMENT_EVIDENCE_STALE",
        )

    now = _utc_now()
    plan.status = "APPROVED"
    plan.approval_idempotency_key = payload.idempotency_key
    plan.decided_by_user_id = current_user.id
    plan.decided_at = now
    plan.decision_reason = payload.decision_reason
    plan.updated_at = now

    if payload.link_decision_proposal and plan.linked_decision_proposal_id is None:
        tloc = locs_by_id.get(int(plan.target_location_id)) if plan.target_location_id else None
        dec_prop = DecisionProposal(
            public_id=_gen_id("dprop"),
            source_namespace=ns,
            proposal_code=_gen_code("DEC", now),
            title=f"Phê duyệt bổ sung hàng: {plan.title}"[:160],
            summary=(
                f"Liên kết từ kế hoạch {plan.plan_code} (v{plan.current_version}): "
                f"điều chuyển {plan.recommended_transfer_base_qty} đơn vị, đặt mua {plan.recommended_buy_base_qty} đơn vị "
                f"{cost_note(f'{_fmt_vnd_int(plan.estimated_total_buy_cost_vnd)} VND')}."
            ),
            proposal_type="STOCK_REPLENISHMENT_ADVISORY",
            status="APPROVED",
            execution_mode="MANUAL_TASK_EXECUTION",
            scope_mode="SCOPED" if tloc is not None else "ALL_LOCATIONS",
            location_public_id=tloc.public_id if tloc else None,
            category=plan.category_filter,
            current_version=1,
            pinned_snapshot_id=plan.pinned_snapshot_id,
            pinned_source_fingerprint=plan.pinned_data_fingerprint,
            proposer_user_id=plan.created_by_user_id,
            decided_by_user_id=current_user.id,
            decided_at=now,
            decision_reason=payload.decision_reason or f"Duyệt cùng kế hoạch {plan.plan_code}",
            approval_idempotency_key=f"rpln:{plan.public_id}"[:96],
            created_at=now,
            updated_at=now,
        )
        session.add(dec_prop)
        session.flush()
        session.add(
            DecisionProposalVersion(
                public_id=_gen_id("dpver"),
                proposal_id=dec_prop.id,
                version_number=1,
                scope_filters_json=DecisionScopeFilters(
                    location_id=tloc.public_id if tloc else None,
                    category=plan.category_filter,
                    external_product_id=None,
                    window_days=int(plan.review_horizon_days),  # type: ignore[arg-type]
                ).model_dump_json(),
                evidence_bundle_json=DecisionEvidenceBundle(
                    snapshot_id=plan.pinned_snapshot_id,
                    source_fingerprint=plan.pinned_data_fingerprint,
                    window_days=int(plan.review_horizon_days),  # type: ignore[arg-type]
                    baseline_revenue_vnd=0,
                    baseline_orders=0,
                    baseline_units=int(
                        plan.recommended_buy_base_qty + plan.recommended_transfer_base_qty
                    ),
                    observed_days=int(plan.review_horizon_days),
                    evidence_notes_vi=[
                        f"Kế hoạch bổ sung {plan.plan_code} đã xác minh vị thế tồn kho, dự báo sản lượng cùng phạm vi và điều khoản cung ứng."
                    ],
                ).model_dump_json(),
                ranking_score_json=DecisionRankingBreakdown(
                    impact_score=78.0,
                    urgency_score=80.0,
                    evidence_completeness_score=95.0,
                    risk_penalty=8.0,
                    priority_score=82.1,
                    priority_tier="P1_CRITICAL",
                    risk_level="MEDIUM",
                    formula_expression_vi="Liên kết từ kế hoạch bổ sung hàng REPLENISH-34",
                    constraints=[],
                    missing_cogs_margin_constraint=False,
                    missing_supply_lead_time_constraint=False,
                ).model_dump_json(),
                action_plan_json=DecisionActionPlan(
                    execution_mode="MANUAL_TASK_EXECUTION",
                    summary_vi=f"Khởi tạo đơn mua hàng nháp và phiếu chuyển kho nháp từ {plan.plan_code}",
                    steps_vi=[
                        "Kiểm tra đơn mua hàng nháp tại màn hình Mua hàng & nhà cung cấp",
                        "Kiểm tra phiếu chuyển kho nháp tại màn hình Sổ kho & điều chuyển",
                    ],
                    capability_ready=True,
                    blocking_reason_vi=None,
                ).model_dump_json(),
                pinned_snapshot_id=plan.pinned_snapshot_id,
                pinned_source_fingerprint=plan.pinned_data_fingerprint,
                change_note=f"Tự động liên kết khi phê duyệt {plan.plan_code}"[:300],
                created_by_user_id=current_user.id,
                created_at=now,
            )
        )
        session.add(
            DecisionAuditEvent(
                public_id=_gen_id("daud"),
                source_namespace=ns,
                proposal_id=dec_prop.id,
                proposal_version_number=1,
                event_type="APPROVED",
                actor_user_id=current_user.id,
                previous_status="PENDING_APPROVAL",
                new_status="APPROVED",
                note=f"Phê duyệt kế hoạch bổ sung hàng {plan.plan_code}",
                created_at=now,
            )
        )
        plan.linked_decision_proposal_id = dec_prop.id

    session.add(
        ReplenishmentPlanEvent(
            public_id=_gen_id("rpev"),
            plan_id=plan.id,
            version_number=int(plan.current_version),
            event_type="APPROVED",
            note=payload.decision_reason or "Phê duyệt kế hoạch bổ sung và phân bổ hàng",
            actor_user_id=current_user.id,
            created_at=now,
        )
    )

    if payload.create_drafts_immediately:
        _create_drafts_in_tx(
            session,
            ns=ns,
            plan=plan,
            scope=scope,
            locs_by_id=locs_by_id,
            current_user=current_user,
            idempotency_key=f"exec:{payload.idempotency_key}"[:64],
            note=payload.decision_reason,
            now=now,
        )
    session.flush()
    issue_for_plan(session, ns=ns, actor=current_user, plan=plan)

    if commit:
        session.commit()
        notify_messaging_subscribers()
    else:
        session.flush()
    session.expire_all()
    reloaded = _load_plan_full(session, source_namespace=ns, plan_public_id=plan.public_id)
    return _serialize_plan_detail(session, settings=settings, plan=reloaded), False


def reject_replenishment_plan(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    plan_id: str,
    payload: RejectReplenishmentPlanRequest,
) -> ReplenishmentPlanDetailResponse:
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    locs_by_id = {
        int(l.id): l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }
    plan = _load_plan_full(session, source_namespace=ns, plan_public_id=plan_id, for_update=True)
    _ensure_plan_scope_permitted(session, plan=plan, scope=scope, locs_by_id=locs_by_id)

    if plan.status not in ("DRAFT", "PENDING_APPROVAL"):
        raise ReplenishmentConflictError(
            "Chỉ có thể từ chối kế hoạch đang ở trạng thái Bản nháp hoặc Chờ phê duyệt.",
            error_code="REPLENISHMENT_INVALID_STATUS_TRANSITION",
        )
    if payload.expected_version is not None and int(plan.current_version) != int(payload.expected_version):
        raise ReplenishmentConflictError(
            "Phiên bản kế hoạch đã thay đổi; vui lòng tải lại.",
            error_code="REPLENISHMENT_VERSION_CONFLICT",
        )

    now = _utc_now()
    plan.status = "REJECTED"
    plan.decided_by_user_id = current_user.id
    plan.decided_at = now
    plan.decision_reason = payload.decision_reason
    plan.updated_at = now
    session.add(
        ReplenishmentPlanEvent(
            public_id=_gen_id("rpev"),
            plan_id=plan.id,
            version_number=int(plan.current_version),
            event_type="REJECTED",
            note=payload.decision_reason,
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    session.commit()
    session.expire_all()
    reloaded = _load_plan_full(session, source_namespace=ns, plan_public_id=plan.public_id)
    return _serialize_plan_detail(session, settings=settings, plan=reloaded)


def create_replenishment_drafts(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    plan_id: str,
    payload: CreateReplenishmentDraftsRequest,
) -> tuple[ReplenishmentPlanDetailResponse, bool]:
    """Idempotently generate DRAFT PurchaseOrders and DRAFT StockTransfers from an APPROVED plan."""
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    locs_by_id = {
        int(l.id): l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }
    plan = _load_plan_full(session, source_namespace=ns, plan_public_id=plan_id, for_update=True)
    _ensure_plan_scope_permitted(session, plan=plan, scope=scope, locs_by_id=locs_by_id)

    if plan.status != "APPROVED":
        raise ReplenishmentConflictError(
            "Kế hoạch bắt buộc được quản lý phê duyệt trước khi khởi tạo đơn mua hàng và phiếu chuyển kho nháp.",
            error_code="REPLENISHMENT_NOT_APPROVED",
        )

    if plan.execution_status == "DRAFTS_CREATED":
        if plan.execution_idempotency_key == payload.idempotency_key:
            session.rollback()
            reloaded = _load_plan_full(session, source_namespace=ns, plan_public_id=plan.public_id)
            return _serialize_plan_detail(
                session, settings=settings, plan=reloaded, idempotent_replay=True
            ), True
        raise ReplenishmentConflictError(
            "Chứng từ mua hàng / chuyển kho nháp của kế hoạch này đã được khởi tạo trước đó; không tạo lặp lần hai.",
            error_code="REPLENISHMENT_DRAFTS_ALREADY_CREATED",
        )

    now = _utc_now()
    _create_drafts_in_tx(
        session,
        ns=ns,
        plan=plan,
        scope=scope,
        locs_by_id=locs_by_id,
        current_user=current_user,
        idempotency_key=payload.idempotency_key,
        note=payload.note,
        now=now,
    )
    session.commit()
    session.expire_all()
    reloaded = _load_plan_full(session, source_namespace=ns, plan_public_id=plan.public_id)
    return _serialize_plan_detail(session, settings=settings, plan=reloaded), False


def evaluate_replenishment_outcome(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    plan_id: str,
    payload: EvaluateReplenishmentOutcomeRequest,
) -> ReplenishmentPlanDetailResponse:
    """Compute observational before-after outcome & PO/Transfer receipt adherence for an APPROVED plan."""
    ns = resolve_sales_source_profile(settings, None).source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    locs_by_id = {
        int(l.id): l
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }
    plan = _load_plan_full(session, source_namespace=ns, plan_public_id=plan_id, for_update=True)
    _ensure_plan_scope_permitted(session, plan=plan, scope=scope, locs_by_id=locs_by_id)

    if plan.status != "APPROVED":
        raise ReplenishmentConflictError(
            "Chỉ đánh giá kết quả thực thi cho kế hoạch đã được phê duyệt.",
            error_code="REPLENISHMENT_NOT_APPROVED",
        )

    planned_trf = 0
    received_trf = 0
    planned_buy = 0
    received_buy = 0
    dest_prod_pairs: set[tuple[int, int]] = set()
    sku_ext_ids: set[str] = set()

    po_ids = sorted({int(ln.generated_po_id) for ln in plan.lines if ln.generated_po_id is not None})
    po_recv_by_pair: dict[tuple[int, int], int] = {}
    if po_ids:
        for po_id_v, pid_v, recv_q in session.execute(
            select(
                PurchaseOrderLine.purchase_order_id,
                PurchaseOrderLine.product_id,
                PurchaseOrderLine.received_accepted_base_qty,
            ).where(PurchaseOrderLine.purchase_order_id.in_(po_ids))
        ).all():
            po_recv_by_pair[(int(po_id_v), int(pid_v))] = int(recv_q or 0)

    trf_ids = sorted(
        {int(ln.generated_transfer_id) for ln in plan.lines if ln.generated_transfer_id is not None}
    )
    trf_recv_by_pair: dict[tuple[int, int], int] = {}
    if trf_ids:
        for tid_v, pid_v, recv_q in session.execute(
            select(
                StockTransferLine.transfer_id,
                StockTransferLine.product_id,
                StockTransferLine.received_qty,
            ).where(StockTransferLine.transfer_id.in_(trf_ids))
        ).all():
            trf_recv_by_pair[(int(tid_v), int(pid_v))] = int(recv_q or 0)

    for ln in plan.lines:
        eff_trf, _, eff_buy_b, _ = _effective_line_quantities(ln)
        if eff_trf is None:
            continue
        if eff_trf > 0 or (eff_buy_b or 0) > 0:
            dest_prod_pairs.add((int(ln.destination_location_id), int(ln.product_id)))
            sku_ext_ids.add(ln.external_product_id_snapshot)
        planned_trf += eff_trf
        planned_buy += int(eff_buy_b or 0)
        if ln.generated_transfer_id is not None:
            received_trf += min(
                eff_trf,
                trf_recv_by_pair.get((int(ln.generated_transfer_id), int(ln.product_id)), 0),
            )
        if ln.generated_po_id is not None:
            received_buy += min(
                int(eff_buy_b or 0),
                po_recv_by_pair.get((int(ln.generated_po_id), int(ln.product_id)), 0),
            )

    tot_planned = planned_trf + planned_buy
    tot_received = received_trf + received_buy
    adherence_pct = (
        round(min(100.0, (tot_received / tot_planned) * 100.0), 2) if tot_planned > 0 else 0.0
    )

    stockout_pairs = 0
    blocked_lots = lot_stock_map(session, source_namespace=ns)
    for lid, pid in dest_prod_pairs:
        bal = session.scalar(
            select(StockBalance).where(
                StockBalance.source_namespace == ns,
                StockBalance.location_id == lid,
                StockBalance.product_id == pid,
            )
        )
        if sellable_units(bal, blocked_lots) <= 0:
            stockout_pairs += 1

    anchor_dt = (plan.decided_at or plan.created_at).date()
    w_days = int(payload.window_days)
    base_end = anchor_dt
    base_start = base_end - timedelta(days=w_days - 1)
    out_start = base_end + timedelta(days=1)
    out_end = out_start + timedelta(days=w_days - 1)

    units_before = 0
    units_after = 0
    obs_days_after = 0
    eval_snap_id: str | None = None
    outcome_channels: list[str] = []
    if plan.scope_mode == "LOCATION" and dest_prod_pairs:
        dest_lids = sorted({lid for lid, _ in dest_prod_pairs})
        outcome_channels = sorted(
            {
                m.legacy_channel
                for m in session.scalars(
                    select(OrgChannelLocationMapping).where(
                        OrgChannelLocationMapping.source_namespace == ns,
                        OrgChannelLocationMapping.mapping_status == "VERIFIED",
                        OrgChannelLocationMapping.location_id.in_(dest_lids),
                    )
                ).all()
            }
        )
    try:
        snap = pin_active_snapshot(settings)
        eval_snap_id = snap.manifest.snapshot_id or snap.manifest.gold_run_id
        if snap.silver_valid_parquet and snap.silver_valid_parquet.is_file() and sku_ext_ids:
            con = duckdb.connect(":memory:")
            try:
                placeholders = ", ".join(["?"] * len(sku_ext_ids))
                sku_list = sorted(sku_ext_ids)
                chan_clause = ""
                chan_args: list[Any] = []
                if outcome_channels:
                    c_ph = ", ".join(["?"] * len(outcome_channels))
                    chan_clause = f" AND TRIM(CAST(channel AS VARCHAR)) IN ({c_ph})"
                    chan_args = list(outcome_channels)
                b_row = con.execute(
                    f"""
                    SELECT COALESCE(SUM(quantity), 0)
                    FROM read_parquet(?)
                    WHERE TRIM(CAST(product_id AS VARCHAR)) IN ({placeholders}){chan_clause}
                      AND CAST(order_date AS DATE) BETWEEN ? AND ?
                    """,
                    [str(snap.silver_valid_parquet), *sku_list, *chan_args, base_start, base_end],
                ).fetchone()
                units_before = int(b_row[0] or 0) if b_row else 0

                a_row = con.execute(
                    f"""
                    SELECT COALESCE(SUM(quantity), 0), COUNT(DISTINCT CAST(order_date AS DATE))
                    FROM read_parquet(?)
                    WHERE TRIM(CAST(product_id AS VARCHAR)) IN ({placeholders}){chan_clause}
                      AND CAST(order_date AS DATE) BETWEEN ? AND ?
                    """,
                    [str(snap.silver_valid_parquet), *sku_list, *chan_args, out_start, out_end],
                ).fetchone()
                if a_row:
                    units_after = int(a_row[0] or 0)
                    obs_days_after = int(a_row[1] or 0)
            finally:
                con.close()
    except Exception:
        pass

    eval_status = (
        "OBSERVATIONAL_READY"
        if obs_days_after >= w_days
        else ("PARTIAL_WINDOW_OBSERVED" if obs_days_after > 0 else "AWAITING_OUTCOME_WINDOW")
    )
    now = _utc_now()
    summary = ReplenishmentOutcomeSummary(
        window_days=payload.window_days,
        baseline_start_date=base_start,
        baseline_end_date=base_end,
        outcome_start_date=out_start,
        outcome_end_date=out_end,
        planned_buy_base_qty=planned_buy,
        received_buy_base_qty=received_buy,
        planned_transfer_base_qty=planned_trf,
        received_transfer_base_qty=received_trf,
        execution_adherence_pct=adherence_pct,
        stockout_pairs_current=stockout_pairs,
        units_sold_before=units_before,
        units_sold_after=units_after,
        observed_days_after=obs_days_after,
        evaluation_status=eval_status,  # type: ignore[arg-type]
        evaluated_snapshot_id=eval_snap_id,
        disclosure_vi=OUTCOME_DISCLOSURE_VI,
        feedback_summary=payload.feedback_summary,
        evaluated_at=now,
    )

    plan.outcome_evaluated_snapshot_id = eval_snap_id
    plan.outcome_summary_json = summary.model_dump_json()
    plan.updated_at = now

    # Sync observational outcome onto linked DecisionProposal if present
    if plan.linked_decision_proposal_id is not None:
        exec_st = (
            "EXECUTED_AS_PLANNED"
            if adherence_pct >= 95.0
            else ("PARTIALLY_EXECUTED" if adherence_pct > 0.0 else "NOT_STARTED")
        )
        verdict = (
            "PENDING_OBSERVATION"
            if eval_status == "AWAITING_OUTCOME_WINDOW"
            else ("POSITIVE_OBSERVED" if stockout_pairs == 0 and adherence_pct >= 50.0 else "NEUTRAL_OR_MIXED")
        )
        m_before_json = DecisionWindowMetrics(
            start_date=base_start,
            end_date=base_end,
            expected_days=w_days,
            observed_days=w_days,
            revenue_vnd=0,
            orders_count=0,
            units_sold=units_before,
            aov_vnd=None,
        ).model_dump_json()
        m_after_json = DecisionWindowMetrics(
            start_date=out_start,
            end_date=out_end,
            expected_days=w_days,
            observed_days=obs_days_after,
            revenue_vnd=0,
            orders_count=0,
            units_sold=units_after,
            aov_vnd=None,
        ).model_dump_json()
        u_delta = units_after - units_before
        u_delta_pct = (
            round((u_delta / units_before) * 100.0, 2) if units_before > 0 else None
        )
        d_sum_json = DecisionOutcomeDeltaSummary(
            revenue_delta_vnd=0,
            revenue_delta_pct=None,
            orders_delta=0,
            orders_delta_pct=None,
            units_delta=u_delta,
            units_delta_pct=u_delta_pct,
            aov_delta_vnd=None,
            scenario_expected_delta_pct=None,
            target_revenue_vnd=None,
            comparison_note_vi=(
                f"Đã nhận {tot_received}/{tot_planned} đơn vị ({adherence_pct}% kế hoạch {plan.plan_code}); "
                f"hiện có {stockout_pairs} cặp mặt hàng–địa điểm cạn tồn khả dụng."
            ),
        ).model_dump_json()
        conf_items = [
            DecisionConfounderItem(
                code="NO_SALES_CONTROL_GROUP",
                label_vi="Chưa có nhóm đối chứng bán hàng",
                source="AUTO_DETECTED",
                detail_vi="Đánh giá trước–sau mang tính quan sát, không tách biệt mùa vụ hay khuyến mãi đồng thời.",
            ).model_dump(mode="json")
        ]
        if obs_days_after < w_days:
            conf_items.append(
                DecisionConfounderItem(
                    code="INCOMPLETE_OBSERVED_DAYS",
                    label_vi="Chưa trọn cửa sổ ngày quan sát sau duyệt",
                    source="AUTO_DETECTED",
                    detail_vi=f"Mới ghi nhận {obs_days_after}/{w_days} ngày giao dịch sau mốc phê duyệt.",
                ).model_dump(mode="json")
            )
        conf_json_str = json.dumps(conf_items, ensure_ascii=False)

        existing_out = session.scalar(
            select(DecisionOutcomeEvaluation).where(
                DecisionOutcomeEvaluation.proposal_id == plan.linked_decision_proposal_id
            )
        )
        if existing_out is None:
            session.add(
                DecisionOutcomeEvaluation(
                    public_id=_gen_id("dout"),
                    source_namespace=ns,
                    proposal_id=plan.linked_decision_proposal_id,
                    proposal_version_number=1,
                    execution_status=exec_st,
                    adherence_pct=Decimal(str(adherence_pct)),
                    window_days=w_days,
                    baseline_start_date=base_start,
                    baseline_end_date=base_end,
                    outcome_start_date=out_start,
                    outcome_end_date=out_end,
                    evaluation_status=eval_status,
                    evaluated_snapshot_id=eval_snap_id,
                    metrics_before_json=m_before_json,
                    metrics_after_json=m_after_json,
                    delta_summary_json=d_sum_json,
                    attribution_type="OBSERVATIONAL_BEFORE_AFTER_ONLY",
                    causal_design_status="DEFERRED_TO_CAUSAL_64",
                    confounders_json=conf_json_str,
                    outcome_verdict=verdict,
                    feedback_summary=payload.feedback_summary,
                    evaluated_by_user_id=current_user.id,
                    evaluated_at=now,
                    updated_at=now,
                )
            )
        else:
            existing_out.execution_status = exec_st
            existing_out.adherence_pct = Decimal(str(adherence_pct))
            existing_out.window_days = w_days
            existing_out.baseline_start_date = base_start
            existing_out.baseline_end_date = base_end
            existing_out.outcome_start_date = out_start
            existing_out.outcome_end_date = out_end
            existing_out.evaluation_status = eval_status
            existing_out.evaluated_snapshot_id = eval_snap_id
            existing_out.metrics_before_json = m_before_json
            existing_out.metrics_after_json = m_after_json
            existing_out.delta_summary_json = d_sum_json
            existing_out.confounders_json = conf_json_str
            existing_out.outcome_verdict = verdict
            existing_out.feedback_summary = payload.feedback_summary
            existing_out.evaluated_by_user_id = current_user.id
            existing_out.evaluated_at = now
            existing_out.updated_at = now

    session.add(
        ReplenishmentPlanEvent(
            public_id=_gen_id("rpev"),
            plan_id=plan.id,
            version_number=int(plan.current_version),
            event_type="OUTCOME_RECORDED",
            note=payload.feedback_summary or f"Cập nhật đối chiếu thực nhận ({adherence_pct}%) và quan sát trước–sau",
            actor_user_id=current_user.id,
            created_at=now,
        )
    )
    session.commit()
    session.expire_all()
    reloaded = _load_plan_full(session, source_namespace=ns, plan_public_id=plan.public_id)
    return _serialize_plan_detail(session, settings=settings, plan=reloaded)
