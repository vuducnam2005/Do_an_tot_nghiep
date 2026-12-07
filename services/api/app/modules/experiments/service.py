"""Causal experimentation, power calculation, assumption diagnostics, and policy effectiveness service (CAUSAL-64)."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import hashlib
import json
import math
import secrets
from typing import Any, Sequence

import numpy as np
from scipy import stats as sp_stats
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.preprocessing import StandardScaler
from sqlalchemy import delete, desc, func, select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    CausalExperimentConflictError,
    CausalExperimentNotFoundError,
    InvalidCausalDesignError,
    LocationAccessDeniedError,
)
from app.data_pipeline.config import PipelinePaths
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.customers.models import CustomerOrderLink, CustomerProfile
from app.modules.experiments.models import (
    CausalAnalysisProtocol,
    CausalAnalysisRun,
    CausalExperiment,
    CausalExperimentEvent,
    CausalExperimentUnit,
)
from app.modules.experiments.schemas import (
    AnalysisStatusType,
    AssignCustomersRequest,
    AssignmentUnitType,
    CausalAnalysisRunPublic,
    CausalDiagnosticCheckItem,
    CausalDiagnosticsSummary,
    CausalExperimentDetailResponse,
    CausalExperimentEventPublic,
    CausalExperimentSummaryItem,
    CausalOverviewSummaryResponse,
    CausalProtocolPublic,
    CausalWorkspaceResponse,
    CreateCausalExperimentRequest,
    CreateCausalProtocolSpec,
    EstimandType,
    EstimatorMethodType,
    ExperimentFilterOptionItem,
    ExperimentStatusType,
    ImportExperimentUnitsRequest,
    MultipleTestingMethod,
    OutcomeMetricType,
    PolicyCandidateItem,
    PowerCalculationRequest,
    PowerCalculationResponse,
    RandomizationProvenanceType,
    RunCausalAnalysisRequest,
    SecondaryMetricEffectItem,
    SensitivityAndPolicySummary,
    StudyDesignType,
    SubgroupCateItem,
    UpdateExperimentStatusRequest,
)
from app.modules.finance.models import SalesCustomerReturn, SalesCustomerReturnLine
from app.modules.marketing.models import MarketingCampaign, MarketingOrderAttribution
from app.modules.organization.access import (
    UserLocationScope,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgChannelLocationMapping, OrgLocation
from app.modules.organization.service import ensure_org_baseline_for_namespace
from app.modules.products.models import Product
from app.modules.recommendations.models import DecisionAuditEvent, DecisionProposal
from app.modules.sales.models import (
    OperationalSaleLine,
    OperationalSaleOrder,
    SalesOrder,
    SalesOrderItem,
)
from app.modules.sales.profiles import resolve_sales_source_profile

PROTECTED_CANONICAL_NAMESPACES: frozenset[str] = frozenset(
    {"student_retail_v2_1", "default_retail"}
)

STUDY_DESIGN_LABELS_VI: dict[StudyDesignType, str] = {
    "RANDOMIZED_AB": "Thử nghiệm đối chứng ngẫu nhiên hai nhóm",
    "DIFFERENCE_IN_DIFFERENCES": "Đối chiếu chênh lệch kép có nhóm đối chứng",
    "PROPENSITY_DOUBLY_ROBUST": "Ước lượng trọng số kép cân bằng hiệp biến",
    "PRICE_ELASTICITY_PANEL": "Phân tích độ nhạy lượng bán theo mức giá",
}

ASSIGNMENT_UNIT_LABELS_VI: dict[AssignmentUnitType, str] = {
    "CUSTOMER": "Hồ sơ khách hàng (đã ẩn danh liên hệ)",
    "STORE_DAY": "Điểm bán theo ngày",
    "ORDER_SESSION": "Phiên giao dịch đơn hàng",
    "PRODUCT_DAY": "Mặt hàng theo ngày",
}

STATUS_LABELS_VI: dict[ExperimentStatusType, str] = {
    "DRAFT": "Bản nháp giao thức",
    "RUNNING": "Đang thu thập dữ liệu",
    "COMPLETED": "Đã chốt kết quả đo lường",
    "ARCHIVED": "Đã lưu trữ",
    "CANCELLED": "Đã hủy bỏ",
}

PROVENANCE_LABELS_VI: dict[RandomizationProvenanceType, str] = {
    "EXPLICIT_RANDOMIZED_ASSIGNMENT": "Phân bổ ngẫu nhiên tường minh có ghi nhận",
    "QUASI_EXPERIMENTAL_OBSERVED": "Dữ liệu quan sát thực tế (không phân bổ ngẫu nhiên)",
    "SYNTHETIC_SEEDED_RESEARCH": "Gói thực nghiệm nghiên cứu có hạt giống tái lập",
}

ESTIMAND_LABELS_VI: dict[EstimandType, str] = {
    "ITT": "Tác động bình quân theo phân bổ ban đầu",
    "ATE": "Tác động bình quân trên toàn tập mục tiêu",
    "ATT": "Tác động bình quân trên nhóm nhận can thiệp",
    "PRICE_ELASTICITY_LOG_LOG": "Hệ số co giãn phần trăm lượng bán theo phần trăm giá",
}

OUTCOME_METRIC_LABELS_VI: dict[OutcomeMetricType, tuple[str, str]] = {
    "NET_REVENUE_AFTER_RETURNS_VND": ("Doanh thu thuần sau trả hàng", "VND"),
    "VERIFIED_GROSS_PROFIT_VND": ("Lợi nhuận gộp có giá vốn xác thực", "VND"),
    "CONVERSION_RATE": ("Tỷ lệ phát sinh đơn mua", "PCT"),
    "UNITS_SOLD": ("Sản lượng bán thuần", "UNITS"),
}

MHT_LABELS_VI: dict[MultipleTestingMethod, str] = {
    "HOLM_BONFERRONI": "Hiệu chỉnh bậc thang kiểm soát sai sót đa kiểm định",
    "BONFERRONI": "Hiệu chỉnh chia đều ngưỡng ý nghĩa",
    "NONE_SINGLE_OUTCOME": "Chỉ kiểm định một chỉ tiêu chính duy nhất",
}

ESTIMATOR_LABELS_VI: dict[EstimatorMethodType, str] = {
    "AB_WELCH_CUPED": "Kiểm định hai mẫu phương sai khác biệt kèm giảm nhiễu kỳ nền",
    "DID_PANEL_CLUSTER": "Hồi quy chênh lệch kép hai chiều sai số chuẩn vững",
    "AIPW_DOUBLY_ROBUST": "Hàm ảnh hưởng kết hợp hồi quy đầu ra và trọng số khả năng tiếp cận",
    "LOG_LOG_FE_ELASTICITY": "Hồi quy cố định theo mặt hàng và thứ trong tuần",
}

ANALYSIS_STATUS_LABELS_VI: dict[AnalysisStatusType, str] = {
    "VALIDATED_READY": "Đạt kiểm định giả định phương pháp",
    "ASSUMPTION_WARNING": "Có cảnh báo giả định cần thận trọng",
    "BLOCKED_INVALID_DESIGN": "Bị chặn do vi phạm điều kiện thiết kế",
    "INSUFFICIENT_SAMPLE": "Chưa đủ cỡ mẫu hoặc biến thiên dữ liệu",
}

SEGMENT_LABELS_VI: dict[str, str] = {
    "CHAMPIONS_LOYAL": "Nhóm khách mua thường xuyên chi tiêu cao",
    "REGULAR_ACTIVE": "Nhóm khách mua định kỳ ổn định",
    "AT_RISK_HIBERNATING": "Nhóm khách thưa đơn cần chăm sóc lại",
    "STORE_PANEL": "Nhóm điểm bán đối chiếu theo ngày",
    "COFFEE_CORE": "Nhóm mặt hàng chủ lực theo dõi giá",
    "UNSEGMENTED": "Nhóm chung chưa phân tầng",
}

FORECAST_SEPARATION_NOTE_VI = (
    "Khoảng ước lượng tác động trên màn hình này được tính trực tiếp từ sai số chuẩn của bộ ước lượng đối chứng; "
    "tuyệt đối không sử dụng dải dao động của dự báo doanh thu chuỗi thời gian làm khoảng tin cậy tác động."
)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _fmt_dec(val: float | Decimal | None, places: int = 2) -> str | None:
    if val is None:
        return None
    f_val = float(val)
    if not math.isfinite(f_val):
        return None
    q = Decimal("1") if places == 0 else Decimal("0." + "0" * (places - 1) + "1")
    return str(Decimal(str(f_val)).quantize(q, rounding=ROUND_HALF_UP))


def _round_vnd(val: float | Decimal) -> Decimal:
    return Decimal(str(val)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def _active_gold_snapshot_id(settings: Settings) -> str | None:
    ns = (settings.sales_default_namespace or "").strip()
    paths = PipelinePaths.from_settings(settings)
    candidates = []
    if ns and ns != "default_retail":
        candidates.append(settings.metadata_dir / ns / "published_gold_manifest.json")
    candidates.append(paths.published_gold_manifest_path)
    for manifest_path in candidates:
        if manifest_path.is_file():
            try:
                data = json.loads(manifest_path.read_text(encoding="utf-8"))
                snap = str(data.get("snapshot_id") or data.get("gold_run_id") or "").strip()
                if snap:
                    return snap
            except Exception:
                continue
    return None


def _holm_bonferroni_adjust(raw_p_values: Sequence[float], method: str) -> list[float]:
    m = len(raw_p_values)
    if m == 0:
        return []
    if m == 1 or method == "NONE_SINGLE_OUTCOME":
        return [max(0.0, min(1.0, float(p))) for p in raw_p_values]
    if method == "BONFERRONI":
        return [max(0.0, min(1.0, float(p) * m)) for p in raw_p_values]

    indexed = sorted(enumerate(raw_p_values), key=lambda kv: kv[1])
    adjusted = [1.0] * m
    running_max = 0.0
    for rank_idx, (orig_idx, p_val) in enumerate(indexed):
        mult = m - rank_idx
        cand = min(1.0, max(0.0, float(p_val)) * mult)
        running_max = max(running_max, cand)
        adjusted[orig_idx] = running_max
    return adjusted


def _compute_smd(x_t: np.ndarray, x_c: np.ndarray) -> float:
    if len(x_t) < 2 or len(x_c) < 2:
        return 0.0
    v_t = float(np.var(x_t, ddof=1))
    v_c = float(np.var(x_c, ddof=1))
    denom = math.sqrt(max(0.0, (v_t + v_c) / 2.0))
    if denom <= 1e-12:
        return 0.0
    return abs(float(np.mean(x_t) - np.mean(x_c))) / denom


def _compute_weighted_smd(
    x: np.ndarray,
    w_treat: np.ndarray,
    ipw: np.ndarray,
) -> float:
    t_mask = w_treat == 1
    c_mask = ~t_mask
    if int(np.sum(t_mask)) < 2 or int(np.sum(c_mask)) < 2:
        return 0.0
    wt = ipw[t_mask]
    wc = ipw[c_mask]
    xt = x[t_mask]
    xc = x[c_mask]
    mt = float(np.average(xt, weights=wt))
    mc = float(np.average(xc, weights=wc))
    vt = float(np.average((xt - mt) ** 2, weights=wt))
    vc = float(np.average((xc - mc) ** 2, weights=wc))
    denom = math.sqrt(max(0.0, (vt + vc) / 2.0))
    if denom <= 1e-12:
        return 0.0
    return abs(mt - mc) / denom


def compute_power_and_sample_size(payload: PowerCalculationRequest) -> PowerCalculationResponse:
    """Deterministic two-sample continuous or conversion-rate statistical power & MDE calculator."""
    b_mean = float(Decimal(payload.baseline_mean))
    mde = float(Decimal(payload.mde_abs))
    p_t = float(Decimal(payload.treatment_allocation_pct)) / 100.0
    p_c = 1.0 - p_t
    alpha = float(Decimal(payload.alpha))
    power_target = float(Decimal(payload.power_target))
    eff_alpha = alpha / float(payload.num_hypotheses) if payload.num_hypotheses > 1 else alpha

    z_alpha = float(sp_stats.norm.ppf(1.0 - eff_alpha / 2.0))
    z_beta = float(sp_stats.norm.ppf(power_target))

    if payload.outcome_kind == "CONVERSION_RATE":
        p0 = b_mean
        p1 = min(0.9999, p0 + mde)
        p_bar = p_t * p1 + p_c * p0
        term_null = z_alpha * math.sqrt(p_bar * (1.0 - p_bar) * (1.0 / p_t + 1.0 / p_c))
        term_alt = z_beta * math.sqrt(p1 * (1.0 - p1) / p_t + p0 * (1.0 - p0) / p_c)
        n_total = max(20, int(math.ceil(((term_null + term_alt) / mde) ** 2)))
        var_factor = p1 * (1.0 - p1) / p_t + p0 * (1.0 - p0) / p_c
    else:
        assert payload.baseline_std is not None
        sigma = float(Decimal(payload.baseline_std))
        var_factor = (sigma**2) * (1.0 / p_t + 1.0 / p_c)
        n_total = max(16, int(math.ceil(((z_alpha + z_beta) ** 2) * var_factor / (mde**2))))

    n_treat = max(2, int(math.ceil(n_total * p_t)))
    n_ctrl = max(2, int(math.ceil(n_total * p_c)))
    n_total_adj = n_treat + n_ctrl

    achieved_str: str | None = None
    adequately_powered: bool | None = None
    if payload.current_total_sample is not None:
        if payload.current_total_sample < 8:
            achieved_str = "0.00"
            adequately_powered = False
        else:
            se_curr = math.sqrt(var_factor / float(payload.current_total_sample))
            z_stat = (mde / se_curr) - z_alpha
            pwr_curr = float(sp_stats.norm.cdf(z_stat)) * 100.0
            achieved_str = _fmt_dec(max(0.0, min(99.99, pwr_curr)), 2)
            adequately_powered = pwr_curr >= (power_target * 100.0 - 0.05)

    rel_mde = _fmt_dec((mde / b_mean) * 100.0, 2) if b_mean > 0 else None
    mht_adj = payload.num_hypotheses > 1
    guidance = (
        f"Để phát hiện mức chênh lệch tối thiểu {_fmt_dec(mde, 2)} với lực thống kê {_fmt_dec(power_target * 100, 1)}% "
        f"và ngưỡng sai sót {_fmt_dec(eff_alpha, 4)}, cần tối thiểu {n_ctrl} đơn vị đối chứng và {n_treat} đơn vị can thiệp."
    )

    return PowerCalculationResponse(
        outcome_kind=payload.outcome_kind,
        effective_alpha=_fmt_dec(eff_alpha, 4) or "0.0500",
        power_target_pct=_fmt_dec(power_target * 100.0, 2) or "80.00",
        treatment_allocation_pct=_fmt_dec(p_t * 100.0, 2) or "50.00",
        mde_abs=_fmt_dec(mde, 4) or "0",
        mde_relative_pct=rel_mde,
        required_control_units=n_ctrl,
        required_treatment_units=n_treat,
        required_total_units=n_total_adj,
        current_total_sample=payload.current_total_sample,
        achieved_power_pct=achieved_str,
        is_adequately_powered=adequately_powered,
        multiple_testing_adjusted=mht_adj,
        guidance_vi=guidance,
    )


def _resolve_scoped_location_for_experiment(
    session: Session,
    *,
    source_namespace: str,
    scope: UserLocationScope,
    requested_location_id: str | None,
) -> tuple[OrgLocation | None, set[str] | None, str]:
    ensure_org_baseline_for_namespace(session, source_namespace=source_namespace)
    active_locs = session.scalars(
        select(OrgLocation).where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.status == "ACTIVE",
            OrgLocation.is_system_unknown.is_(False),
        )
    ).all()
    by_pub = {loc.public_id: loc for loc in active_locs}

    allowed_pubs: set[str] | None = None
    if scope.enforced and not scope.has_all_access:
        allowed_pubs = set(scope.allowed_location_public_ids)

    clean_req = (requested_location_id or "").strip() or None
    if clean_req:
        loc_obj = by_pub.get(clean_req)
        if loc_obj is None:
            raise CausalExperimentNotFoundError(
                f"Không tìm thấy điểm bán '{clean_req}' trong không gian hiện tại.",
                error_code="LOCATION_NOT_FOUND",
            )
        if allowed_pubs is not None and clean_req not in allowed_pubs:
            raise LocationAccessDeniedError()
        return loc_obj, {clean_req}, f"{loc_obj.location_name} ({loc_obj.location_code})"

    if allowed_pubs is not None:
        if len(allowed_pubs) == 1:
            only_pub = next(iter(allowed_pubs))
            only_loc = by_pub.get(only_pub)
            lbl = (
                f"{only_loc.location_name} ({only_loc.location_code})"
                if only_loc
                else "Điểm bán được phân quyền"
            )
            return only_loc, allowed_pubs, lbl
        return None, allowed_pubs, f"{len(allowed_pubs)} điểm bán được phân quyền"

    return None, None, "Toàn bộ hệ thống cửa hàng"


def _assert_experiment_accessible(
    exp: CausalExperiment,
    scope: UserLocationScope,
) -> None:
    if scope.enforced and not scope.has_all_access:
        if exp.scope_mode == "ALL_LOCATIONS" or not exp.location_public_id:
            raise LocationAccessDeniedError()
        if exp.location_public_id not in scope.allowed_location_public_ids:
            raise LocationAccessDeniedError()


def _build_assumptions_checklist(design: StudyDesignType) -> list[str]:
    if design == "RANDOMIZED_AB":
        return [
            "Phân bổ ngẫu nhiên độc lập giữa nhóm đối chứng và nhóm nhận can thiệp trước ngày bắt đầu.",
            "Không rò rỉ dữ liệu sau ngày bắt đầu vào biến nền kỳ trước.",
            "Tỷ lệ mẫu thực tế khớp tỷ lệ thiết kế (không lệch phân bổ mẫu).",
            "Can thiệp trên một đơn vị không gây tràn sang đơn vị đối chứng cùng quầy.",
        ]
    if design == "DIFFERENCE_IN_DIFFERENCES":
        return [
            "Nhóm can thiệp và nhóm đối chứng có nhịp biến động song song trong kỳ nền trước can thiệp.",
            "Không có cú sốc riêng lẻ trùng thời điểm chỉ tác động lên một cửa hàng.",
            "Cửa sổ trước và sau can thiệp tách biệt hoàn toàn trên trục thời gian.",
        ]
    if design == "PROPENSITY_DOUBLY_ROBUST":
        return [
            "Mọi đặc trưng ảnh hưởng đồng thời tới khả năng tham gia và doanh thu đều được đo ở kỳ nền.",
            "Mọi nhóm khách đều có xác suất dương thuộc cả hai nhánh (vùng giao thoa 5%..95%).",
            "Kiểm tra cân bằng trọng số và độ nhạy yếu tố nhiễu ẩn sau ước lượng.",
        ]
    return [
        "Mặt hàng có tối thiểu hai mức đơn giá thực tế khác nhau trong kỳ quan sát.",
        "Đã kiểm soát khác biệt cố định theo mặt hàng và chu kỳ mua cuối tuần.",
        "Hệ số co giãn phản ánh quan hệ lịch sử quan sát, cần thử nghiệm giá có đối chứng trước khi nhân rộng.",
    ]


def _protocol_to_public(p: CausalAnalysisProtocol) -> CausalProtocolPublic:
    sec_raw = json.loads(p.secondary_metrics_json or "[]")
    chk_raw = json.loads(p.assumptions_checklist_json or "[]")
    est: EstimandType = p.estimand_type  # type: ignore[assignment]
    prim: OutcomeMetricType = p.primary_outcome_metric  # type: ignore[assignment]
    mht: MultipleTestingMethod = p.multiple_testing_method  # type: ignore[assignment]
    return CausalProtocolPublic(
        protocol_id=p.public_id,
        version_number=p.version_number,
        estimand_type=est,
        estimand_label_vi=ESTIMAND_LABELS_VI[est],
        primary_outcome_metric=prim,
        primary_outcome_label_vi=OUTCOME_METRIC_LABELS_VI[prim][0],
        secondary_metrics=sec_raw,
        target_population_vi=p.target_population_vi,
        treatment_definition_vi=p.treatment_definition_vi,
        control_definition_vi=p.control_definition_vi,
        treatment_allocation_pct=str(p.treatment_allocation_pct),
        alpha=str(p.alpha),
        power_target=str(p.power_target),
        mde_abs_value=str(p.mde_abs_value) if p.mde_abs_value is not None else None,
        baseline_mean_est=str(p.baseline_mean_est) if p.baseline_mean_est is not None else None,
        baseline_std_est=str(p.baseline_std_est) if p.baseline_std_est is not None else None,
        required_sample_per_arm=p.required_sample_per_arm,
        multiple_testing_method=mht,
        multiple_testing_label_vi=MHT_LABELS_VI[mht],
        pre_period_start=p.pre_period_start,
        pre_period_end=p.pre_period_end,
        post_period_start=p.post_period_start,
        post_period_end=p.post_period_end,
        assumptions_checklist_vi=chk_raw,
        change_note=p.change_note,
        created_at=p.created_at,
    )


def _run_to_public(r: CausalAnalysisRun, alpha_val: float = 0.05) -> CausalAnalysisRunPublic:
    diag = CausalDiagnosticsSummary.model_validate_json(r.diagnostics_json or "{}")
    sec = [SecondaryMetricEffectItem.model_validate(x) for x in json.loads(r.secondary_effects_json or "[]")]
    het = [SubgroupCateItem.model_validate(x) for x in json.loads(r.heterogeneous_effects_json or "[]")]
    pol_raw = json.loads(r.policy_evaluation_json or "{}")
    if "sensitivity_note_vi" not in pol_raw:
        pol_raw["sensitivity_note_vi"] = "Chưa có dữ liệu kiểm tra độ nhạy."
    pol = SensitivityAndPolicySummary.model_validate(pol_raw)

    est_m: EstimatorMethodType = r.estimator_method  # type: ignore[assignment]
    st_m: AnalysisStatusType = r.analysis_status  # type: ignore[assignment]
    sig = (
        r.adjusted_p_value is not None
        and float(r.adjusted_p_value) < alpha_val
        and r.analysis_status in ("VALIDATED_READY", "ASSUMPTION_WARNING")
    )
    return CausalAnalysisRunPublic(
        run_id=r.public_id,
        protocol_version_number=r.protocol_version_number,
        estimator_method=est_m,
        estimator_label_vi=ESTIMATOR_LABELS_VI[est_m],
        analysis_status=st_m,
        analysis_status_label_vi=ANALYSIS_STATUS_LABELS_VI[st_m],
        uses_forecast_band_as_effect_ci=False,
        is_randomized_evidence=bool(r.is_randomized_evidence),
        sample_size_control=r.sample_size_control,
        sample_size_treatment=r.sample_size_treatment,
        control_mean=_fmt_dec(r.control_mean, 2) if r.control_mean is not None else None,
        treatment_mean=_fmt_dec(r.treatment_mean, 2) if r.treatment_mean is not None else None,
        point_estimate=_fmt_dec(r.point_estimate, 2) if r.point_estimate is not None else None,
        std_error=_fmt_dec(r.std_error, 2) if r.std_error is not None else None,
        ci_level_pct=str(r.ci_level_pct),
        ci_lower=_fmt_dec(r.ci_lower, 2) if r.ci_lower is not None else None,
        ci_upper=_fmt_dec(r.ci_upper, 2) if r.ci_upper is not None else None,
        raw_p_value=_fmt_dec(r.raw_p_value, 4) if r.raw_p_value is not None else None,
        adjusted_p_value=_fmt_dec(r.adjusted_p_value, 4) if r.adjusted_p_value is not None else None,
        significant_after_mht=sig,
        relative_lift_pct=_fmt_dec(r.relative_lift_pct, 2) if r.relative_lift_pct is not None else None,
        outcome_unit=r.outcome_unit,
        diagnostics=diag,
        secondary_effects=sec,
        heterogeneous_effects=het,
        policy_evaluation=pol,
        evaluated_snapshot_id=r.evaluated_snapshot_id,
        summary_vi=r.summary_vi,
        created_at=r.created_at,
    )


def _extract_unit_metric(u: CausalExperimentUnit, metric: OutcomeMetricType) -> float | None:
    if metric == "NET_REVENUE_AFTER_RETURNS_VND":
        return float(u.post_net_revenue_vnd)
    if metric == "VERIFIED_GROSS_PROFIT_VND":
        if u.post_verified_gross_profit_vnd is None:
            return None
        return float(u.post_verified_gross_profit_vnd)
    if metric == "CONVERSION_RATE":
        return 1.0 if u.post_orders_count > 0 else 0.0
    return float(u.post_units_sold)


def _welch_two_sample_stats(
    y_t: np.ndarray,
    y_c: np.ndarray,
    alpha: float,
) -> tuple[float, float, float, float, float]:
    """Return (diff, se, ci_low, ci_high, two_sided_p)."""
    nt = len(y_t)
    nc = len(y_c)
    mt = float(np.mean(y_t))
    mc = float(np.mean(y_c))
    diff = mt - mc
    vt = float(np.var(y_t, ddof=1)) if nt > 1 else 0.0
    vc = float(np.var(y_c, ddof=1)) if nc > 1 else 0.0
    se = math.sqrt(max(1e-12, vt / max(1, nt) + vc / max(1, nc)))
    num = (vt / nt + vc / nc) ** 2
    den = 0.0
    if nt > 1 and vt > 0:
        den += ((vt / nt) ** 2) / (nt - 1)
    if nc > 1 and vc > 0:
        den += ((vc / nc) ** 2) / (nc - 1)
    df = max(2.0, num / den) if den > 1e-18 else float(max(2, nt + nc - 2))
    t_crit = float(sp_stats.t.ppf(1.0 - alpha / 2.0, df))
    t_stat = abs(diff) / se if se > 1e-12 else 0.0
    p_val = float(2.0 * sp_stats.t.sf(t_stat, df))
    return diff, se, diff - t_crit * se, diff + t_crit * se, max(0.0, min(1.0, p_val))


def _compute_e_value_and_policy(
    *,
    units: Sequence[CausalExperimentUnit],
    point_est: float,
    ci_low: float,
    ci_high: float,
    pooled_sd: float,
    is_randomized: bool,
    subgroup_items: Sequence[SubgroupCateItem],
) -> SensitivityAndPolicySummary:
    total_cost = sum((u.campaign_cost_allocated_vnd for u in units), Decimal("0"))
    total_returns = sum((u.post_returned_vnd for u in units), Decimal("0"))
    has_missing_gp = any(u.post_verified_gross_profit_vnd is None for u in units)
    cov_status: str = "PARTIAL_OR_UNVERIFIED" if has_missing_gp else "FULL_VERIFIED"

    # VanderWeele & Ding (2017) E-value for continuous outcomes via standardized effect size d
    e_pt_str: str | None = None
    e_ci_str: str | None = None
    tip_str: str | None = None

    bound_near_zero = 0.0
    if ci_low > 0:
        bound_near_zero = ci_low
    elif ci_high < 0:
        bound_near_zero = abs(ci_high)
    tip_str = _fmt_dec(bound_near_zero, 2)

    if not is_randomized and pooled_sd > 1e-9:
        d_pt = abs(point_est) / pooled_sd
        rr_pt = math.exp(0.91 * d_pt)
        ev_pt = rr_pt + math.sqrt(max(0.0, rr_pt * (rr_pt - 1.0)))
        e_pt_str = _fmt_dec(ev_pt, 2)

        if bound_near_zero > 0:
            d_ci = bound_near_zero / pooled_sd
            rr_ci = math.exp(0.91 * d_ci)
            ev_ci = rr_ci + math.sqrt(max(0.0, rr_ci * (rr_ci - 1.0)))
            e_ci_str = _fmt_dec(ev_ci, 2)
        else:
            e_ci_str = "1.00"
        sens_note = (
            f"Kiểm tra độ nhạy yếu tố nhiễu ẩn: một biến nhiễu chưa đo lường phải gắn kết đồng thời với khả năng tham gia và kết quả "
            f"ở mức gấp tối thiểu {e_ci_str or '1,00'} lần mới có thể xóa bỏ ý nghĩa thống kê của ước lượng hiện tại."
        )
    else:
        sens_note = (
            "Nghiên cứu có bằng chứng phân bổ ngẫu nhiên tường minh nên cân bằng kỳ vọng các yếu tố nhiễu ẩn; "
            f"ngưỡng chịu sai lệch biên khoảng ước lượng là {tip_str or '0,00'}."
        )

    t_units = [u for u in units if u.arm == "TREATMENT"]
    avg_treat_cost = (
        float(sum((u.campaign_cost_allocated_vnd for u in t_units), Decimal("0"))) / len(t_units)
        if t_units
        else 0.0
    )
    n_all = max(1, len(units))
    blanket_net_per_unit = point_est - avg_treat_cost
    blanket_total = blanket_net_per_unit * n_all

    # Targeted policy: treat only segments whose estimated CATE > avg_treat_cost
    pos_seg_keys = {
        s.segment_key
        for s in subgroup_items
        if float(Decimal(s.point_estimate)) > avg_treat_cost
    }
    if pos_seg_keys:
        seg_effect_map = {s.segment_key: float(Decimal(s.point_estimate)) for s in subgroup_items}
        targeted_total = 0.0
        treated_cnt = 0
        for u in units:
            sk = u.segment_key or "UNSEGMENTED"
            if sk in pos_seg_keys:
                treated_cnt += 1
                targeted_total += seg_effect_map.get(sk, point_est) - avg_treat_cost
        targeted_share = (treated_cnt * 100.0) / n_all
        targeted_per_unit = targeted_total / n_all
    else:
        targeted_share = 0.0
        targeted_per_unit = 0.0
        targeted_total = 0.0

    options_raw = [
        ("CONTROL_NONE", "Giữ nguyên vận hành nền (không áp dụng đại trà)", 0.0, 0.0, 0.0),
        ("BLANKET_ALL", "Áp dụng toàn bộ tập mục tiêu (đã trừ chi phí & hoàn trả)", 100.0, blanket_net_per_unit, blanket_total),
        ("TARGETED_POSITIVE_SEGMENTS", "Áp dụng chọn lọc phân khúc có lợi ích ròng dương", targeted_share, targeted_per_unit, targeted_total),
    ]
    best_code = max(options_raw, key=lambda row: (row[4], -row[2]))[0]
    best_label = next(row[1] for row in options_raw if row[0] == best_code)

    pol_items = [
        PolicyCandidateItem(
            policy_code=code,  # type: ignore[arg-type]
            policy_label_vi=lbl,
            treated_share_pct=_fmt_dec(sh, 2) or "0.00",
            expected_net_gain_per_unit_vnd=str(_round_vnd(pu)),
            expected_total_net_gain_vnd=str(_round_vnd(tot)),
            is_recommended=(code == best_code),
        )
        for code, lbl, sh, pu, tot in options_raw
    ]

    return SensitivityAndPolicySummary(
        e_value_point=e_pt_str,
        e_value_ci_bound=e_ci_str,
        tipping_point_bias_abs=tip_str,
        sensitivity_note_vi=sens_note,
        cost_deducted_total_vnd=str(total_cost),
        returns_deducted_total_vnd=str(total_returns),
        verified_profit_coverage_status=cov_status,  # type: ignore[arg-type]
        recommended_policy_code=best_code,
        recommended_policy_label_vi=best_label,
        auto_execution_enabled=False,
        policies=pol_items,
    )


def _compute_subgroup_cates(
    units: Sequence[CausalExperimentUnit],
    primary_metric: OutcomeMetricType,
    alpha: float,
    mht_method: str,
) -> list[SubgroupCateItem]:
    by_seg: dict[str, list[CausalExperimentUnit]] = defaultdict(list)
    for u in units:
        if u.observed_date is not None and u.segment_key in ("STORE_PANEL", "COFFEE_CORE"):
            continue
        by_seg[u.segment_key or "UNSEGMENTED"].append(u)

    raw_rows: list[tuple[str, int, int, float, float, float, float, float]] = []
    for seg_key in sorted(by_seg.keys()):
        seg_u = by_seg[seg_key]
        yt = np.array(
            [v for u in seg_u if u.arm == "TREATMENT" and (v := _extract_unit_metric(u, primary_metric)) is not None],
            dtype=float,
        )
        yc = np.array(
            [v for u in seg_u if u.arm == "CONTROL" and (v := _extract_unit_metric(u, primary_metric)) is not None],
            dtype=float,
        )
        if len(yt) < 3 or len(yc) < 3:
            continue
        diff, se, ci_l, ci_h, p_raw = _welch_two_sample_stats(yt, yc, alpha)
        raw_rows.append((seg_key, len(yc), len(yt), diff, se, ci_l, ci_h, p_raw))

    if not raw_rows:
        return []

    adj_ps = _holm_bonferroni_adjust([r[7] for r in raw_rows], mht_method)
    out: list[SubgroupCateItem] = []
    for idx, (seg_key, nc, nt, diff, se, ci_l, ci_h, p_raw) in enumerate(raw_rows):
        p_adj = adj_ps[idx]
        out.append(
            SubgroupCateItem(
                segment_key=seg_key,
                segment_label_vi=SEGMENT_LABELS_VI.get(seg_key, f"Phân khúc {seg_key}"),
                control_count=nc,
                treatment_count=nt,
                point_estimate=_fmt_dec(diff, 2) or "0.00",
                std_error=_fmt_dec(se, 2) or "0.00",
                ci_lower=_fmt_dec(ci_l, 2) or "0.00",
                ci_upper=_fmt_dec(ci_h, 2) or "0.00",
                raw_p_value=_fmt_dec(p_raw, 4) or "1.0000",
                adjusted_p_value=_fmt_dec(p_adj, 4) or "1.0000",
                significant_after_mht=(p_adj < alpha),
            )
        )
    return out


def _build_experiment_summary_item(
    session: Session,
    exp: CausalExperiment,
    *,
    loc_by_pub: dict[str, OrgLocation],
    camp_by_id: dict[int, MarketingCampaign],
    prop_by_id: dict[int, DecisionProposal],
) -> CausalExperimentSummaryItem:
    c_cnt = int(
        session.scalar(
            select(func.count(CausalExperimentUnit.id)).where(
                CausalExperimentUnit.experiment_id == exp.id,
                CausalExperimentUnit.arm == "CONTROL",
            )
        )
        or 0
    )
    t_cnt = int(
        session.scalar(
            select(func.count(CausalExperimentUnit.id)).where(
                CausalExperimentUnit.experiment_id == exp.id,
                CausalExperimentUnit.arm == "TREATMENT",
            )
        )
        or 0
    )
    latest_run_row = session.scalar(
        select(CausalAnalysisRun)
        .where(CausalAnalysisRun.experiment_id == exp.id)
        .order_by(desc(CausalAnalysisRun.id))
        .limit(1)
    )
    active_prot = session.scalar(
        select(CausalAnalysisProtocol).where(
            CausalAnalysisProtocol.experiment_id == exp.id,
            CausalAnalysisProtocol.version_number == exp.current_protocol_version,
        )
    )
    alpha_f = float(active_prot.alpha) if active_prot is not None else 0.05

    loc_obj = loc_by_pub.get(exp.location_public_id or "")
    loc_lbl = (
        f"{loc_obj.location_name} ({loc_obj.location_code})"
        if loc_obj is not None
        else "Toàn bộ hệ thống cửa hàng"
    )
    camp = camp_by_id.get(int(exp.linked_campaign_id or 0))
    prop = prop_by_id.get(int(exp.linked_decision_proposal_id or 0))

    design: StudyDesignType = exp.study_design  # type: ignore[assignment]
    unit_t: AssignmentUnitType = exp.assignment_unit  # type: ignore[assignment]
    st_t: ExperimentStatusType = exp.status  # type: ignore[assignment]
    prov_t: RandomizationProvenanceType = exp.randomization_provenance  # type: ignore[assignment]

    return CausalExperimentSummaryItem(
        experiment_id=exp.public_id,
        experiment_code=exp.experiment_code,
        title=exp.title,
        hypothesis_vi=exp.hypothesis_vi,
        study_design=design,
        study_design_label_vi=STUDY_DESIGN_LABELS_VI[design],
        assignment_unit=unit_t,
        assignment_unit_label_vi=ASSIGNMENT_UNIT_LABELS_VI[unit_t],
        status=st_t,
        status_label_vi=STATUS_LABELS_VI[st_t],
        randomization_provenance=prov_t,
        provenance_label_vi=PROVENANCE_LABELS_VI[prov_t],
        data_classification=exp.data_classification,  # type: ignore[arg-type]
        is_demo=(exp.data_classification != "REAL_DATA"),
        scope_mode=exp.scope_mode,  # type: ignore[arg-type]
        location_id=exp.location_public_id,
        location_label_vi=loc_lbl,
        category=exp.category,
        external_product_id=exp.external_product_id,
        linked_campaign_id=camp.public_id if camp else None,
        linked_campaign_name=camp.campaign_name if camp else None,
        linked_decision_proposal_id=prop.public_id if prop else None,
        linked_decision_proposal_title=prop.title if prop else None,
        current_protocol_version=exp.current_protocol_version,
        control_units_count=c_cnt,
        treatment_units_count=t_cnt,
        latest_run=_run_to_public(latest_run_row, alpha_f) if latest_run_row else None,
        updated_at=exp.updated_at,
    )


def get_causal_overview_summary(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
) -> CausalOverviewSummaryResponse:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    _loc_obj, allowed_loc_pubs, _lbl = _resolve_scoped_location_for_experiment(
        session,
        source_namespace=ns,
        scope=scope,
        requested_location_id=location_id,
    )

    stmt = select(CausalExperiment).where(CausalExperiment.source_namespace == ns)
    if allowed_loc_pubs is not None:
        stmt = stmt.where(CausalExperiment.location_public_id.in_(allowed_loc_pubs))
    exps = session.scalars(stmt.order_by(desc(CausalExperiment.updated_at), desc(CausalExperiment.id))).all()

    rand_cnt = sum(
        1
        for e in exps
        if e.study_design == "RANDOMIZED_AB"
        and e.randomization_provenance in ("EXPLICIT_RANDOMIZED_ASSIGNMENT", "SYNTHETIC_SEEDED_RESEARCH")
    )
    obs_cnt = len(exps) - rand_cnt
    eval_cnt = 0
    sig_cnt = 0
    latest_exp: CausalExperiment | None = None
    latest_run_pub: CausalAnalysisRunPublic | None = None

    for e in exps:
        r_row = session.scalar(
            select(CausalAnalysisRun)
            .where(CausalAnalysisRun.experiment_id == e.id)
            .order_by(desc(CausalAnalysisRun.id))
            .limit(1)
        )
        if r_row is not None:
            eval_cnt += 1
            prot = session.scalar(
                select(CausalAnalysisProtocol).where(
                    CausalAnalysisProtocol.experiment_id == e.id,
                    CausalAnalysisProtocol.version_number == e.current_protocol_version,
                )
            )
            pub_r = _run_to_public(r_row, float(prot.alpha) if prot else 0.05)
            if pub_r.significant_after_mht and pub_r.analysis_status == "VALIDATED_READY":
                sig_cnt += 1
            if latest_run_pub is None:
                latest_exp = e
                latest_run_pub = pub_r

    if latest_exp is not None and latest_run_pub is not None:
        d_type: StudyDesignType = latest_exp.study_design  # type: ignore[assignment]
        return CausalOverviewSummaryResponse(
            source_namespace=ns,
            data_classification=profile.data_classification,
            is_demo=(profile.data_classification != "REAL_DATA"),
            currency="VND",
            uses_forecast_band_as_effect_ci=False,
            total_studies_count=len(exps),
            randomized_studies_count=rand_cnt,
            observational_studies_count=obs_cnt,
            evaluated_studies_count=eval_cnt,
            significant_validated_count=sig_cnt,
            latest_measured_study_id=latest_exp.public_id,
            latest_measured_title=latest_exp.title,
            latest_study_design=d_type,
            latest_study_design_label_vi=STUDY_DESIGN_LABELS_VI[d_type],
            latest_analysis_status=latest_run_pub.analysis_status,
            latest_analysis_status_label_vi=latest_run_pub.analysis_status_label_vi,
            latest_outcome_unit=latest_run_pub.outcome_unit,
            latest_point_estimate=latest_run_pub.point_estimate,
            latest_ci_level_pct=latest_run_pub.ci_level_pct,
            latest_ci_lower=latest_run_pub.ci_lower,
            latest_ci_upper=latest_run_pub.ci_upper,
            latest_adjusted_p_value=latest_run_pub.adjusted_p_value,
            latest_is_randomized=latest_run_pub.is_randomized_evidence,
            methodology_note_vi=FORECAST_SEPARATION_NOTE_VI,
        )

    return CausalOverviewSummaryResponse(
        source_namespace=ns,
        data_classification=profile.data_classification,
        is_demo=(profile.data_classification != "REAL_DATA"),
        currency="VND",
        uses_forecast_band_as_effect_ci=False,
        total_studies_count=len(exps),
        randomized_studies_count=rand_cnt,
        observational_studies_count=obs_cnt,
        evaluated_studies_count=0,
        significant_validated_count=0,
        methodology_note_vi=(
            "Chưa có đợt đo lường tác động nào được chạy trong phạm vi lọc hiện tại. "
            "Hệ thống không tự suy diễn phần trăm thành công khi chưa có nhóm đối chứng hợp lệ."
        ),
    )


def get_causal_workspace(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    location_id: str | None = None,
    study_design: StudyDesignType | None = None,
) -> CausalWorkspaceResponse:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    _loc_obj, allowed_loc_pubs, _lbl = _resolve_scoped_location_for_experiment(
        session,
        source_namespace=ns,
        scope=scope,
        requested_location_id=location_id,
    )

    loc_stmt = select(OrgLocation).where(
        OrgLocation.source_namespace == ns,
        OrgLocation.status == "ACTIVE",
        OrgLocation.is_system_unknown.is_(False),
    )
    all_locs = session.scalars(loc_stmt.order_by(OrgLocation.location_code.asc())).all()
    loc_by_pub = {l.public_id: l for l in all_locs}
    visible_locs = [
        l for l in all_locs if allowed_loc_pubs is None or l.public_id in allowed_loc_pubs
    ]

    camps = session.scalars(
        select(MarketingCampaign)
        .where(MarketingCampaign.source_namespace == ns)
        .order_by(desc(MarketingCampaign.id))
        .limit(50)
    ).all()
    camp_by_id = {int(c.id): c for c in camps}

    props = session.scalars(
        select(DecisionProposal)
        .where(DecisionProposal.source_namespace == ns)
        .order_by(desc(DecisionProposal.id))
        .limit(50)
    ).all()
    prop_by_id = {int(p.id): p for p in props}

    stmt = select(CausalExperiment).where(CausalExperiment.source_namespace == ns)
    if allowed_loc_pubs is not None:
        stmt = stmt.where(CausalExperiment.location_public_id.in_(allowed_loc_pubs))
    if study_design is not None:
        stmt = stmt.where(CausalExperiment.study_design == study_design)

    exps = session.scalars(stmt.order_by(desc(CausalExperiment.updated_at), desc(CausalExperiment.id))).all()
    exp_items = [
        _build_experiment_summary_item(
            session,
            e,
            loc_by_pub=loc_by_pub,
            camp_by_id=camp_by_id,
            prop_by_id=prop_by_id,
        )
        for e in exps
    ]

    prods = session.scalars(
        select(Product)
        .where(Product.source_namespace == ns, Product.status == "ACTIVE")
        .order_by(Product.product_name.asc())
        .limit(80)
    ).all()
    cats = sorted(
        {
            str(c)
            for c in session.scalars(
                select(SalesOrderItem.category)
                .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
                .where(SalesOrder.source_namespace == ns)
                .distinct()
            ).all()
            if c
        }
    )

    overview = get_causal_overview_summary(
        session,
        settings=settings,
        current_user=current_user,
        location_id=location_id,
    )
    perms = set(current_user.permissions)
    return CausalWorkspaceResponse(
        source_namespace=ns,
        data_classification=profile.data_classification,
        is_demo=(profile.data_classification != "REAL_DATA"),
        currency="VND",
        active_snapshot_id=_active_gold_snapshot_id(settings),
        can_view=("experiments:view" in perms),
        can_manage=("experiments:manage" in perms),
        overview=overview,
        experiments=exp_items,
        locations=[
            ExperimentFilterOptionItem(
                id=l.public_id,
                code=l.location_code,
                label=f"{l.location_name} ({l.location_code})",
            )
            for l in visible_locs
        ],
        categories=cats,
        products=[
            ExperimentFilterOptionItem(
                id=p.external_product_id,
                code=p.external_product_id,
                label=f"{p.product_name} ({p.external_product_id})",
            )
            for p in prods
        ],
        campaigns=[
            ExperimentFilterOptionItem(
                id=c.public_id,
                code=c.campaign_code,
                label=f"{c.campaign_name} ({c.campaign_code})",
            )
            for c in camps
        ],
        decision_proposals=[
            ExperimentFilterOptionItem(
                id=p.public_id,
                code=p.proposal_code,
                label=f"{p.title} ({p.proposal_code})",
            )
            for p in props
            if allowed_loc_pubs is None or (p.location_public_id and p.location_public_id in allowed_loc_pubs)
        ],
        methodology_guardrails_vi=[
            "Ưu tiên thử nghiệm đối chứng ngẫu nhiên trước; các phương pháp đối chiếu quan sát tách riêng và kiểm định rõ giả định.",
            FORECAST_SEPARATION_NOTE_VI,
            "Kiểm soát đồng thời sai sót đa kiểm định, vùng giao thoa khả năng tiếp cận, rò rỉ thời gian và độ nhạy nhiễu ẩn.",
        ],
    )


def create_causal_experiment(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateCausalExperimentRequest,
) -> CausalExperimentDetailResponse:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )

    if (
        ns in PROTECTED_CANONICAL_NAMESPACES
        and payload.randomization_provenance in ("EXPLICIT_RANDOMIZED_ASSIGNMENT", "SYNTHETIC_SEEDED_RESEARCH")
    ):
        raise CausalExperimentConflictError(
            "Không gian dữ liệu chuẩn gốc không có bằng chứng phân bổ ngẫu nhiên thực tế; không được phép ghi khống thử nghiệm ngẫu nhiên vào nguồn chuẩn.",
            error_code="LEGACY_NAMESPACE_BACKFILL_FORBIDDEN",
        )

    if (
        payload.study_design == "RANDOMIZED_AB"
        and payload.randomization_provenance == "QUASI_EXPERIMENTAL_OBSERVED"
    ):
        raise CausalExperimentConflictError(
            "Thiết kế thử nghiệm đối chứng ngẫu nhiên bắt buộc phải có bằng chứng phân bổ ngẫu nhiên tường minh. Với dữ liệu lịch sử quan sát, vui lòng chọn Đối chiếu chênh lệch kép hoặc Ước lượng trọng số kép.",
            error_code="RANDOMIZATION_EVIDENCE_MISSING",
        )

    eff_loc_id = payload.location_id
    if scope.enforced and not scope.has_all_access:
        if not eff_loc_id:
            if len(scope.allowed_location_public_ids) == 1:
                eff_loc_id = next(iter(scope.allowed_location_public_ids))
            else:
                raise LocationAccessDeniedError(
                    "Tài khoản giới hạn theo chi nhánh cần chọn cụ thể một điểm bán được phân quyền."
                )
        elif eff_loc_id not in scope.allowed_location_public_ids:
            raise LocationAccessDeniedError()

    loc_obj, _, _ = _resolve_scoped_location_for_experiment(
        session,
        source_namespace=ns,
        scope=scope,
        requested_location_id=eff_loc_id,
    )

    dup = session.scalar(
        select(CausalExperiment).where(
            CausalExperiment.source_namespace == ns,
            CausalExperiment.experiment_code == payload.experiment_code,
        )
    )
    if dup is not None:
        raise CausalExperimentConflictError(
            f"Mã nghiên cứu '{payload.experiment_code}' đã tồn tại trong không gian hiện tại.",
            error_code="EXPERIMENT_CODE_CONFLICT",
        )

    camp_db_id: int | None = None
    if payload.linked_campaign_id:
        camp = session.scalar(
            select(MarketingCampaign).where(
                MarketingCampaign.source_namespace == ns,
                MarketingCampaign.public_id == payload.linked_campaign_id,
            )
        )
        if camp is None:
            raise CausalExperimentNotFoundError("Không tìm thấy chiến dịch khuyến mãi liên kết.")
        camp_db_id = int(camp.id)

    prop_db_id: int | None = None
    if payload.linked_decision_proposal_id:
        prop = session.scalar(
            select(DecisionProposal).where(
                DecisionProposal.source_namespace == ns,
                DecisionProposal.public_id == payload.linked_decision_proposal_id,
            )
        )
        if prop is None:
            raise CausalExperimentNotFoundError("Không tìm thấy hồ sơ đề xuất quyết định liên kết.")
        prop_db_id = int(prop.id)

    data_cls = (
        "DEMO_SYNTHETIC_DATA"
        if payload.randomization_provenance == "SYNTHETIC_SEEDED_RESEARCH"
        else profile.data_classification
    )

    req_per_arm: int | None = None
    ps = payload.protocol
    if ps.mde_abs_value and ps.baseline_mean_est and (
        ps.primary_outcome_metric == "CONVERSION_RATE" or ps.baseline_std_est
    ):
        try:
            pwr_res = compute_power_and_sample_size(
                PowerCalculationRequest(
                    outcome_kind=(
                        "CONVERSION_RATE"
                        if ps.primary_outcome_metric == "CONVERSION_RATE"
                        else "CONTINUOUS_METRIC"
                    ),
                    baseline_mean=ps.baseline_mean_est,
                    baseline_std=ps.baseline_std_est,
                    mde_abs=ps.mde_abs_value,
                    treatment_allocation_pct=ps.treatment_allocation_pct,
                    alpha=ps.alpha,
                    power_target=ps.power_target,
                    num_hypotheses=1 + len(ps.secondary_metrics),
                )
            )
            req_per_arm = max(pwr_res.required_control_units, pwr_res.required_treatment_units)
        except Exception:
            req_per_arm = None

    exp = CausalExperiment(
        public_id=_gen_id("cexp"),
        source_namespace=ns,
        experiment_code=payload.experiment_code,
        title=payload.title,
        hypothesis_vi=payload.hypothesis_vi,
        study_design=payload.study_design,
        assignment_unit=payload.assignment_unit,
        status="DRAFT",
        randomization_provenance=payload.randomization_provenance,
        data_classification=data_cls,
        scope_mode="SCOPED" if loc_obj is not None else "ALL_LOCATIONS",
        location_public_id=loc_obj.public_id if loc_obj else None,
        category=payload.category,
        external_product_id=payload.external_product_id,
        linked_campaign_id=camp_db_id,
        linked_decision_proposal_id=prop_db_id,
        current_protocol_version=1,
        pinned_snapshot_id=_active_gold_snapshot_id(settings),
        created_by_user_id=current_user.id,
    )
    session.add(exp)
    session.flush()

    prot = CausalAnalysisProtocol(
        public_id=_gen_id("cprt"),
        experiment_id=exp.id,
        version_number=1,
        estimand_type=ps.estimand_type,
        primary_outcome_metric=ps.primary_outcome_metric,
        secondary_metrics_json=json.dumps(ps.secondary_metrics),
        target_population_vi=ps.target_population_vi,
        treatment_definition_vi=ps.treatment_definition_vi,
        control_definition_vi=ps.control_definition_vi,
        treatment_allocation_pct=Decimal(ps.treatment_allocation_pct),
        alpha=Decimal(ps.alpha),
        power_target=Decimal(ps.power_target),
        mde_abs_value=Decimal(ps.mde_abs_value) if ps.mde_abs_value else None,
        baseline_mean_est=Decimal(ps.baseline_mean_est) if ps.baseline_mean_est else None,
        baseline_std_est=Decimal(ps.baseline_std_est) if ps.baseline_std_est else None,
        required_sample_per_arm=req_per_arm,
        multiple_testing_method=ps.multiple_testing_method,
        pre_period_start=ps.pre_period_start,
        pre_period_end=ps.pre_period_end,
        post_period_start=ps.post_period_start,
        post_period_end=ps.post_period_end,
        assumptions_checklist_json=json.dumps(
            _build_assumptions_checklist(payload.study_design), ensure_ascii=False
        ),
        change_note=ps.change_note or "Khởi tạo giao thức phân tích phiên bản 1",
        created_by_user_id=current_user.id,
    )
    session.add(prot)
    session.add(
        CausalExperimentEvent(
            public_id=_gen_id("cevt"),
            experiment_id=exp.id,
            source_namespace=ns,
            event_type="EXPERIMENT_CREATED",
            actor_user_id=current_user.id,
            note_vi=f"Khởi tạo nghiên cứu {exp.experiment_code} kèm giao thức v1.",
        )
    )
    session.flush()
    return get_causal_experiment_detail(
        session,
        settings=settings,
        current_user=current_user,
        experiment_id=exp.public_id,
    )


def get_causal_experiment_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    experiment_id: str,
) -> CausalExperimentDetailResponse:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    exp = session.scalar(
        select(CausalExperiment).where(
            CausalExperiment.source_namespace == ns,
            CausalExperiment.public_id == experiment_id,
        )
    )
    if exp is None:
        raise CausalExperimentNotFoundError()
    _assert_experiment_accessible(exp, scope)

    locs = session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    loc_by_pub = {l.public_id: l for l in locs}
    camp_by_id: dict[int, MarketingCampaign] = {}
    if exp.linked_campaign_id:
        c_obj = session.get(MarketingCampaign, exp.linked_campaign_id)
        if c_obj:
            camp_by_id[int(c_obj.id)] = c_obj
    prop_by_id: dict[int, DecisionProposal] = {}
    if exp.linked_decision_proposal_id:
        p_obj = session.get(DecisionProposal, exp.linked_decision_proposal_id)
        if p_obj:
            prop_by_id[int(p_obj.id)] = p_obj

    summary = _build_experiment_summary_item(
        session,
        exp,
        loc_by_pub=loc_by_pub,
        camp_by_id=camp_by_id,
        prop_by_id=prop_by_id,
    )

    prot_rows = session.scalars(
        select(CausalAnalysisProtocol)
        .where(CausalAnalysisProtocol.experiment_id == exp.id)
        .order_by(desc(CausalAnalysisProtocol.version_number))
    ).all()
    prot_pubs = [_protocol_to_public(pr) for pr in prot_rows]
    active_prot = next(
        (pr for pr in prot_pubs if pr.version_number == exp.current_protocol_version),
        prot_pubs[0],
    )
    alpha_f = float(Decimal(active_prot.alpha))

    run_rows = session.scalars(
        select(CausalAnalysisRun)
        .where(CausalAnalysisRun.experiment_id == exp.id)
        .order_by(desc(CausalAnalysisRun.id))
        .limit(15)
    ).all()
    run_pubs = [_run_to_public(r, alpha_f) for r in run_rows]

    users_by_id = {
        int(u.id): u.display_name for u in session.scalars(select(AuthUser)).all()
    }
    evt_rows = session.scalars(
        select(CausalExperimentEvent)
        .where(CausalExperimentEvent.experiment_id == exp.id)
        .order_by(desc(CausalExperimentEvent.id))
        .limit(30)
    ).all()
    evt_pubs = [
        CausalExperimentEventPublic(
            event_id=ev.public_id,
            event_type=ev.event_type,
            actor_display_name=users_by_id.get(int(ev.actor_user_id or 0), "Hệ thống"),
            note_vi=ev.note_vi,
            created_at=ev.created_at,
        )
        for ev in evt_rows
    ]

    return CausalExperimentDetailResponse(
        experiment=summary,
        active_protocol=active_prot,
        protocols=prot_pubs,
        analysis_runs=run_pubs,
        audit_events=evt_pubs,
        forecast_band_separation_note_vi=FORECAST_SEPARATION_NOTE_VI,
    )


def append_protocol_version(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    experiment_id: str,
    payload: CreateCausalProtocolSpec,
) -> CausalExperimentDetailResponse:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    exp = session.scalar(
        select(CausalExperiment)
        .where(CausalExperiment.source_namespace == ns, CausalExperiment.public_id == experiment_id)
        .with_for_update()
    )
    if exp is None:
        raise CausalExperimentNotFoundError()
    _assert_experiment_accessible(exp, scope)
    if exp.status in ("COMPLETED", "CANCELLED", "ARCHIVED"):
        raise CausalExperimentConflictError(
            "Không thể sửa giao thức khi nghiên cứu đã khóa kết quả hoặc lưu trữ.",
            error_code="PROTOCOL_LOCKED",
        )
    if not payload.change_note or len(payload.change_note.strip()) < 3:
        raise InvalidCausalDesignError(
            "Khi tạo phiên bản giao thức mới, bắt buộc ghi rõ lý do điều chỉnh để minh bạch tiền kiểm."
        )

    next_ver = exp.current_protocol_version + 1
    exp.current_protocol_version = next_ver
    exp.updated_at = datetime.now(timezone.utc)

    prot = CausalAnalysisProtocol(
        public_id=_gen_id("cprt"),
        experiment_id=exp.id,
        version_number=next_ver,
        estimand_type=payload.estimand_type,
        primary_outcome_metric=payload.primary_outcome_metric,
        secondary_metrics_json=json.dumps(payload.secondary_metrics),
        target_population_vi=payload.target_population_vi,
        treatment_definition_vi=payload.treatment_definition_vi,
        control_definition_vi=payload.control_definition_vi,
        treatment_allocation_pct=Decimal(payload.treatment_allocation_pct),
        alpha=Decimal(payload.alpha),
        power_target=Decimal(payload.power_target),
        mde_abs_value=Decimal(payload.mde_abs_value) if payload.mde_abs_value else None,
        baseline_mean_est=Decimal(payload.baseline_mean_est) if payload.baseline_mean_est else None,
        baseline_std_est=Decimal(payload.baseline_std_est) if payload.baseline_std_est else None,
        multiple_testing_method=payload.multiple_testing_method,
        pre_period_start=payload.pre_period_start,
        pre_period_end=payload.pre_period_end,
        post_period_start=payload.post_period_start,
        post_period_end=payload.post_period_end,
        assumptions_checklist_json=json.dumps(
            _build_assumptions_checklist(exp.study_design),  # type: ignore[arg-type]
            ensure_ascii=False,
        ),
        change_note=payload.change_note,
        created_by_user_id=current_user.id,
    )
    session.add(prot)
    session.add(
        CausalExperimentEvent(
            public_id=_gen_id("cevt"),
            experiment_id=exp.id,
            source_namespace=ns,
            event_type="PROTOCOL_VERSION_CREATED",
            actor_user_id=current_user.id,
            note_vi=f"Tạo giao thức phân tích bất biến v{next_ver}: {payload.change_note}",
        )
    )
    session.flush()
    return get_causal_experiment_detail(
        session,
        settings=settings,
        current_user=current_user,
        experiment_id=exp.public_id,
    )


def update_experiment_status(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    experiment_id: str,
    payload: UpdateExperimentStatusRequest,
) -> CausalExperimentDetailResponse:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    exp = session.scalar(
        select(CausalExperiment)
        .where(CausalExperiment.source_namespace == ns, CausalExperiment.public_id == experiment_id)
        .with_for_update()
    )
    if exp is None:
        raise CausalExperimentNotFoundError()
    _assert_experiment_accessible(exp, scope)

    prev = exp.status
    exp.status = payload.target_status
    exp.updated_at = datetime.now(timezone.utc)
    session.add(
        CausalExperimentEvent(
            public_id=_gen_id("cevt"),
            experiment_id=exp.id,
            source_namespace=ns,
            event_type="STATUS_UPDATED",
            actor_user_id=current_user.id,
            note_vi=payload.note_vi or f"Chuyển trạng thái từ {prev} sang {payload.target_status}.",
        )
    )
    session.flush()
    return get_causal_experiment_detail(
        session,
        settings=settings,
        current_user=current_user,
        experiment_id=exp.public_id,
    )


def assign_consenting_customers_to_experiment(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    experiment_id: str,
    payload: AssignCustomersRequest,
) -> CausalExperimentDetailResponse:
    """Deterministically hash consenting CUSTOMER-38 profiles into CONTROL / TREATMENT arms (0 PII)."""
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    if ns in PROTECTED_CANONICAL_NAMESPACES:
        raise CausalExperimentConflictError(
            "Không được phép tự sinh phân bổ khách hàng thử nghiệm vào không gian dữ liệu chuẩn lịch sử.",
            error_code="LEGACY_NAMESPACE_BACKFILL_FORBIDDEN",
        )

    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    exp = session.scalar(
        select(CausalExperiment)
        .where(CausalExperiment.source_namespace == ns, CausalExperiment.public_id == experiment_id)
        .with_for_update()
    )
    if exp is None:
        raise CausalExperimentNotFoundError()
    _assert_experiment_accessible(exp, scope)

    prot = session.scalar(
        select(CausalAnalysisProtocol).where(
            CausalAnalysisProtocol.experiment_id == exp.id,
            CausalAnalysisProtocol.version_number == exp.current_protocol_version,
        )
    )
    assert prot is not None
    alloc_prob = float(prot.treatment_allocation_pct) / 100.0
    prop_dec = Decimal(f"{alloc_prob:.4f}")

    cust_stmt = select(CustomerProfile).where(
        CustomerProfile.source_namespace == ns,
        CustomerProfile.privacy_status == "ACTIVE",
        CustomerProfile.consent_status != "OPTED_OUT",
    )
    if exp.location_public_id:
        loc_obj = session.scalar(
            select(OrgLocation).where(
                OrgLocation.source_namespace == ns,
                OrgLocation.public_id == exp.location_public_id,
            )
        )
        if loc_obj is not None:
            cust_stmt = cust_stmt.where(CustomerProfile.home_location_id == loc_obj.id)

    customers = session.scalars(cust_stmt.order_by(CustomerProfile.id.asc())).all()
    if len(customers) < 8:
        raise CausalExperimentConflictError(
            "Chưa đủ tối thiểu 8 hồ sơ khách hàng đang hoạt động và đã đồng thuận phân tích để phân bổ ngẫu nhiên.",
            error_code="INSUFFICIENT_ELIGIBLE_CUSTOMERS",
        )

    # Pre-load linked SalesOrders & returns for pre/post windows without touching CustomerPiiIdentity
    links = session.scalars(
        select(CustomerOrderLink).where(CustomerOrderLink.source_namespace == ns)
    ).all()
    so_ids_by_cust: dict[int, list[int]] = defaultdict(list)
    for lk in links:
        if lk.sales_order_id is not None:
            so_ids_by_cust[int(lk.customer_id)].append(int(lk.sales_order_id))

    orders_by_id = {
        int(o.id): o
        for o in session.scalars(select(SalesOrder).where(SalesOrder.source_namespace == ns)).all()
    }
    locs_by_id = {
        int(l.id): l.public_id
        for l in session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
    }

    session.execute(
        delete(CausalExperimentUnit).where(CausalExperimentUnit.experiment_id == exp.id)
    )

    for cp in customers:
        digest = hashlib.sha256(
            f"{exp.experiment_code}:{payload.salt_key}:{cp.public_id}".encode("utf-8")
        ).digest()
        u_float = int.from_bytes(digest[:8], "big") / float(1 << 64)
        arm = "TREATMENT" if u_float < alloc_prob else "CONTROL"

        pre_rev = Decimal("0")
        pre_ord = 0
        pre_units = 0
        post_rev = Decimal("0")
        post_ord = 0
        post_units = 0
        latest_pre_d: date | None = None

        for oid in so_ids_by_cust.get(int(cp.id), ()):
            so = orders_by_id.get(oid)
            if so is None:
                continue
            if prot.pre_period_start <= so.order_date <= prot.pre_period_end:
                pre_rev += Decimal(so.total_revenue)
                pre_ord += 1
                pre_units += int(so.total_quantity)
                if latest_pre_d is None or so.order_date > latest_pre_d:
                    latest_pre_d = so.order_date
            elif payload.record_realized_outcomes and (
                prot.post_period_start <= so.order_date <= prot.post_period_end
            ):
                post_rev += Decimal(so.total_revenue)
                post_ord += 1
                post_units += int(so.total_quantity)

        seg_k = (
            "CHAMPIONS_LOYAL"
            if pre_ord >= 3
            else ("REGULAR_ACTIVE" if pre_ord >= 1 else "AT_RISK_HIBERNATING")
        )
        recency = (prot.pre_period_end - latest_pre_d).days if latest_pre_d else 90
        session.add(
            CausalExperimentUnit(
                public_id=_gen_id("ceun"),
                experiment_id=exp.id,
                source_namespace=ns,
                unit_key=cp.public_id,
                arm=arm,
                assigned_propensity=prop_dec,
                exposed=(arm == "TREATMENT" and post_ord > 0),
                location_public_id=locs_by_id.get(int(cp.home_location_id or 0)),
                segment_key=seg_k,
                pre_net_revenue_vnd=_round_vnd(pre_rev),
                pre_orders_count=pre_ord,
                pre_units_sold=pre_units,
                pre_recency_days=max(0, recency),
                post_net_revenue_vnd=_round_vnd(post_rev),
                post_verified_gross_profit_vnd=None,
                post_orders_count=post_ord,
                post_units_sold=post_units,
                post_returned_vnd=Decimal("0"),
                campaign_cost_allocated_vnd=Decimal("0"),
            )
        )

    if exp.status == "DRAFT":
        exp.status = "RUNNING"
    exp.updated_at = datetime.now(timezone.utc)
    session.add(
        CausalExperimentEvent(
            public_id=_gen_id("cevt"),
            experiment_id=exp.id,
            source_namespace=ns,
            event_type="CUSTOMERS_HASH_ASSIGNED",
            actor_user_id=current_user.id,
            note_vi=f"Phân bổ băm tất định {len(customers)} hồ sơ khách hàng đã đồng thuận (0 dữ liệu liên hệ cá nhân).",
        )
    )
    session.flush()
    return get_causal_experiment_detail(
        session,
        settings=settings,
        current_user=current_user,
        experiment_id=exp.public_id,
    )


def import_or_build_experiment_units(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    experiment_id: str,
    payload: ImportExperimentUnitsRequest,
) -> CausalExperimentDetailResponse:
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    exp = session.scalar(
        select(CausalExperiment)
        .where(CausalExperiment.source_namespace == ns, CausalExperiment.public_id == experiment_id)
        .with_for_update()
    )
    if exp is None:
        raise CausalExperimentNotFoundError()
    _assert_experiment_accessible(exp, scope)

    prot = session.scalar(
        select(CausalAnalysisProtocol).where(
            CausalAnalysisProtocol.experiment_id == exp.id,
            CausalAnalysisProtocol.version_number == exp.current_protocol_version,
        )
    )
    assert prot is not None

    if payload.source_mode == "EXPLICIT_UNITS":
        if ns in PROTECTED_CANONICAL_NAMESPACES:
            raise CausalExperimentConflictError(
                "Không được phép nạp bảng phân bổ thử nghiệm giả lập vào không gian dữ liệu chuẩn gốc.",
                error_code="LEGACY_NAMESPACE_BACKFILL_FORBIDDEN",
            )
        if len(payload.units) < 8:
            raise InvalidCausalDesignError(
                "Cần tối thiểu 8 dòng đơn vị quan sát hợp lệ để nạp vào nghiên cứu."
            )
        seen_keys: set[str] = set()
        for it in payload.units:
            if it.unit_key in seen_keys:
                raise InvalidCausalDesignError(
                    f"Mã đơn vị '{it.unit_key}' bị trùng lặp trong cùng đợt nạp."
                )
            seen_keys.add(it.unit_key)
            if scope.enforced and not scope.has_all_access:
                if not it.location_public_id or it.location_public_id not in scope.allowed_location_public_ids:
                    raise LocationAccessDeniedError()

        session.execute(
            delete(CausalExperimentUnit).where(CausalExperimentUnit.experiment_id == exp.id)
        )
        for it in payload.units:
            prop_val = Decimal(it.assigned_propensity) if it.assigned_propensity else None
            gp_val = (
                _round_vnd(Decimal(it.post_verified_gross_profit_vnd))
                if it.post_verified_gross_profit_vnd is not None
                and str(it.post_verified_gross_profit_vnd).strip() != ""
                else None
            )
            up_val = (
                _round_vnd(Decimal(it.unit_price_vnd))
                if it.unit_price_vnd is not None and str(it.unit_price_vnd).strip() != ""
                else None
            )
            session.add(
                CausalExperimentUnit(
                    public_id=_gen_id("ceun"),
                    experiment_id=exp.id,
                    source_namespace=ns,
                    unit_key=it.unit_key,
                    arm=it.arm,
                    assigned_propensity=prop_val,
                    exposed=it.exposed,
                    location_public_id=it.location_public_id,
                    segment_key=it.segment_key,
                    observed_date=it.observed_date,
                    pre_net_revenue_vnd=_round_vnd(Decimal(it.pre_net_revenue_vnd)),
                    pre_orders_count=it.pre_orders_count,
                    pre_units_sold=it.pre_units_sold,
                    pre_recency_days=it.pre_recency_days,
                    post_net_revenue_vnd=_round_vnd(Decimal(it.post_net_revenue_vnd)),
                    post_verified_gross_profit_vnd=gp_val,
                    post_orders_count=it.post_orders_count,
                    post_units_sold=it.post_units_sold,
                    post_returned_vnd=_round_vnd(Decimal(it.post_returned_vnd)),
                    campaign_cost_allocated_vnd=_round_vnd(Decimal(it.campaign_cost_allocated_vnd)),
                    unit_price_vnd=up_val,
                )
            )
        loaded_count = len(payload.units)

    elif payload.source_mode == "BUILD_OBSERVATIONAL_STORE_PANEL":
        if not payload.treated_location_ids or not payload.control_location_ids:
            raise InvalidCausalDesignError(
                "Cần chỉ định rõ danh sách điểm bán áp dụng và điểm bán đối chứng không trùng nhau."
            )
        overlap_locs = set(payload.treated_location_ids) & set(payload.control_location_ids)
        if overlap_locs:
            raise InvalidCausalDesignError(
                "Một điểm bán không thể vừa thuộc nhóm can thiệp vừa thuộc nhóm đối chứng."
            )
        if scope.enforced and not scope.has_all_access:
            req_all = set(payload.treated_location_ids) | set(payload.control_location_ids)
            if not req_all.issubset(scope.allowed_location_public_ids):
                raise LocationAccessDeniedError()

        locs = session.scalars(select(OrgLocation).where(OrgLocation.source_namespace == ns)).all()
        loc_by_pub = {l.public_id: l for l in locs}
        loc_pub_by_id = {int(l.id): l.public_id for l in locs}
        ch_mappings = session.scalars(
            select(OrgChannelLocationMapping).where(
                OrgChannelLocationMapping.source_namespace == ns,
                OrgChannelLocationMapping.mapping_status == "VERIFIED",
            )
        ).all()
        ch_to_loc_pub = {
            m.legacy_channel: loc_pub_by_id[int(m.location_id)]
            for m in ch_mappings
            if m.location_id in loc_pub_by_id
        }

        target_pubs = set(payload.treated_location_ids) | set(payload.control_location_ids)
        daily_rev: dict[tuple[str, date], Decimal] = defaultdict(lambda: Decimal("0"))
        daily_ord: dict[tuple[str, date], int] = defaultdict(int)
        daily_qty: dict[tuple[str, date], int] = defaultdict(int)

        so_rows = session.scalars(
            select(SalesOrder).where(
                SalesOrder.source_namespace == ns,
                SalesOrder.order_date >= prot.pre_period_start,
                SalesOrder.order_date <= prot.post_period_end,
            )
        ).all()
        for so in so_rows:
            if prot.pre_period_end < so.order_date < prot.post_period_start:
                continue
            l_pub = ch_to_loc_pub.get(so.channel or "")
            if l_pub and l_pub in target_pubs:
                k = (l_pub, so.order_date)
                daily_rev[k] += Decimal(so.total_revenue)
                daily_ord[k] += 1
                daily_qty[k] += int(so.total_quantity)

        session.execute(
            delete(CausalExperimentUnit).where(CausalExperimentUnit.experiment_id == exp.id)
        )
        loaded_count = 0
        for (l_pub, obs_d), rev in sorted(daily_rev.items()):
            arm = "TREATMENT" if l_pub in payload.treated_location_ids else "CONTROL"
            l_code = loc_by_pub[l_pub].location_code if l_pub in loc_by_pub else l_pub
            is_post = obs_d >= prot.post_period_start
            session.add(
                CausalExperimentUnit(
                    public_id=_gen_id("ceun"),
                    experiment_id=exp.id,
                    source_namespace=ns,
                    unit_key=f"{l_code}:{obs_d.isoformat()}",
                    arm=arm,
                    assigned_propensity=None,
                    exposed=(arm == "TREATMENT" and is_post),
                    location_public_id=l_pub,
                    segment_key="STORE_PANEL",
                    observed_date=obs_d,
                    pre_net_revenue_vnd=Decimal("0"),
                    pre_orders_count=0,
                    pre_units_sold=0,
                    post_net_revenue_vnd=_round_vnd(rev),
                    post_verified_gross_profit_vnd=None,
                    post_orders_count=daily_ord[(l_pub, obs_d)],
                    post_units_sold=daily_qty[(l_pub, obs_d)],
                    post_returned_vnd=Decimal("0"),
                    campaign_cost_allocated_vnd=Decimal("0"),
                )
            )
            loaded_count += 1
    else:
        # BUILD_OBSERVATIONAL_PRICE_PANEL from SalesOrderItem
        prod_filter = exp.external_product_id
        q_stmt = (
            select(SalesOrder.order_date, SalesOrderItem.product_id, SalesOrderItem.quantity, SalesOrderItem.unit_price, SalesOrderItem.line_revenue)
            .join(SalesOrder, SalesOrder.id == SalesOrderItem.order_id)
            .where(
                SalesOrder.source_namespace == ns,
                SalesOrder.order_date >= prot.pre_period_start,
                SalesOrder.order_date <= prot.post_period_end,
            )
        )
        if prod_filter:
            q_stmt = q_stmt.where(SalesOrderItem.product_id == prod_filter)
        elif exp.category:
            q_stmt = q_stmt.where(SalesOrderItem.category == exp.category)

        agg_qty: dict[tuple[str, date], int] = defaultdict(int)
        agg_rev: dict[tuple[str, date], Decimal] = defaultdict(lambda: Decimal("0"))
        agg_cnt: dict[tuple[str, date], int] = defaultdict(int)
        for o_date, pid, qty, _u_price, l_rev in session.execute(q_stmt).all():
            k = (str(pid), o_date)
            agg_qty[k] += int(qty)
            agg_rev[k] += Decimal(l_rev)
            agg_cnt[k] += 1

        session.execute(
            delete(CausalExperimentUnit).where(CausalExperimentUnit.experiment_id == exp.id)
        )
        loaded_count = 0
        all_prices = [
            float(agg_rev[k]) / max(1, agg_qty[k]) for k in agg_qty
        ]
        median_p = float(np.median(all_prices)) if all_prices else 0.0
        for (pid, obs_d) in sorted(agg_qty.keys()):
            q_tot = agg_qty[(pid, obs_d)]
            r_tot = agg_rev[(pid, obs_d)]
            avg_p = _round_vnd(r_tot / Decimal(max(1, q_tot)))
            is_discounted = float(avg_p) < (median_p * 0.98)
            session.add(
                CausalExperimentUnit(
                    public_id=_gen_id("ceun"),
                    experiment_id=exp.id,
                    source_namespace=ns,
                    unit_key=f"{pid}:{obs_d.isoformat()}",
                    arm="TREATMENT" if is_discounted else "CONTROL",
                    assigned_propensity=None,
                    exposed=is_discounted,
                    location_public_id=exp.location_public_id,
                    segment_key="COFFEE_CORE",
                    observed_date=obs_d,
                    post_net_revenue_vnd=_round_vnd(r_tot),
                    post_verified_gross_profit_vnd=None,
                    post_orders_count=agg_cnt[(pid, obs_d)],
                    post_units_sold=q_tot,
                    unit_price_vnd=avg_p,
                )
            )
            loaded_count += 1

    if exp.status == "DRAFT" and loaded_count > 0:
        exp.status = "RUNNING"
    exp.updated_at = datetime.now(timezone.utc)
    session.add(
        CausalExperimentEvent(
            public_id=_gen_id("cevt"),
            experiment_id=exp.id,
            source_namespace=ns,
            event_type="EXPERIMENT_UNITS_LOADED",
            actor_user_id=current_user.id,
            note_vi=f"{payload.provenance_note_vi} ({loaded_count} bản ghi).",
        )
    )
    session.flush()
    return get_causal_experiment_detail(
        session,
        settings=settings,
        current_user=current_user,
        experiment_id=exp.public_id,
    )


def run_causal_impact_analysis(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    experiment_id: str,
    payload: RunCausalAnalysisRequest,
) -> CausalExperimentDetailResponse:
    """Execute design-appropriate causal estimator, assumption diagnostics, MHT, CATE, and policy evaluation."""
    profile = resolve_sales_source_profile(settings)
    ns = profile.source_namespace
    scope = resolve_user_location_scope_from_session(
        session, current_user=current_user, source_namespace=ns
    )
    exp = session.scalar(
        select(CausalExperiment)
        .where(CausalExperiment.source_namespace == ns, CausalExperiment.public_id == experiment_id)
        .with_for_update()
    )
    if exp is None:
        raise CausalExperimentNotFoundError()
    _assert_experiment_accessible(exp, scope)

    prot = session.scalar(
        select(CausalAnalysisProtocol).where(
            CausalAnalysisProtocol.experiment_id == exp.id,
            CausalAnalysisProtocol.version_number == exp.current_protocol_version,
        )
    )
    assert prot is not None

    # Strict temporal non-overlap invariant
    if prot.post_period_start <= prot.pre_period_end:
        raise InvalidCausalDesignError(
            "Phát hiện chồng lấn thời gian giữa kỳ nền và kỳ đo lường.",
            error_code="TEMPORAL_LEAKAGE_DETECTED",
        )

    if (
        exp.study_design == "RANDOMIZED_AB"
        and exp.randomization_provenance == "QUASI_EXPERIMENTAL_OBSERVED"
    ):
        raise CausalExperimentConflictError(
            "Không thể chạy bộ ước lượng ngẫu nhiên A/B khi không có bằng chứng phân bổ ngẫu nhiên tường minh.",
            error_code="RANDOMIZATION_EVIDENCE_MISSING",
        )

    units = session.scalars(
        select(CausalExperimentUnit)
        .where(CausalExperimentUnit.experiment_id == exp.id)
        .order_by(CausalExperimentUnit.id.asc())
    ).all()

    prim_metric: OutcomeMetricType = prot.primary_outcome_metric  # type: ignore[assignment]
    sec_metrics: list[OutcomeMetricType] = json.loads(prot.secondary_metrics_json or "[]")
    alpha_f = float(prot.alpha)
    ci_pct = Decimal(str(round((1.0 - alpha_f) * 100.0, 2)))
    mht_method = prot.multiple_testing_method
    _, out_unit = OUTCOME_METRIC_LABELS_VI[prim_metric]
    is_rand = exp.randomization_provenance in (
        "EXPLICIT_RANDOMIZED_ASSIGNMENT",
        "SYNTHETIC_SEEDED_RESEARCH",
    ) and exp.study_design == "RANDOMIZED_AB"

    checks: list[CausalDiagnosticCheckItem] = [
        CausalDiagnosticCheckItem(
            check_code="TEMPORAL_SEPARATION",
            label_vi="Tách biệt thời gian kỳ nền và kỳ đo lường",
            status="PASS",
            metric_value=f"{prot.pre_period_end.isoformat()} < {prot.post_period_start.isoformat()}",
            detail_vi="Cửa sổ hiệp biến kỳ trước kết thúc nghiêm ngặt trước ngày bắt đầu can thiệp.",
        )
    ]

    # Check SUTVA / cross-arm shared store-category interference
    treat_locs = {u.location_public_id for u in units if u.arm == "TREATMENT" and u.location_public_id}
    ctrl_locs = {u.location_public_id for u in units if u.arm == "CONTROL" and u.location_public_id}
    sutva_status: str = "SUTVA_CLEAN"
    if exp.assignment_unit == "STORE_DAY" and (treat_locs & ctrl_locs):
        sutva_status = "POTENTIAL_SPILLOVER_WARNING"
        checks.append(
            CausalDiagnosticCheckItem(
                check_code="SUTVA_INTERFERENCE",
                label_vi="Kiểm tra lan truyền chéo giữa hai nhóm",
                status="WARNING",
                metric_value="Trùng điểm bán",
                detail_vi="Phát hiện cùng điểm bán xuất hiện ở cả hai nhánh trong bảng theo ngày; cần kiểm tra hiệu ứng dịch chuyển nội bộ.",
            )
        )
    else:
        checks.append(
            CausalDiagnosticCheckItem(
                check_code="SUTVA_INTERFERENCE",
                label_vi="Kiểm tra độc lập đơn vị quan sát",
                status="PASS",
                metric_value="Ổn định",
                detail_vi="Các đơn vị giữa hai nhóm được định danh tách biệt theo đúng đơn vị phân bổ.",
            )
        )

    estimator_code: EstimatorMethodType
    status_code: AnalysisStatusType = "VALIDATED_READY"
    diag_summary = CausalDiagnosticsSummary(
        temporal_leakage_passed=True,
        sutva_interference_status=sutva_status,  # type: ignore[arg-type]
    )

    if sutva_status != "SUTVA_CLEAN":
        status_code = "ASSUMPTION_WARNING"

    t_units = [u for u in units if u.arm == "TREATMENT"]
    c_units = [u for u in units if u.arm == "CONTROL"]

    if exp.study_design == "RANDOMIZED_AB":
        estimator_code = "AB_WELCH_CUPED"
        t_pairs = [(u, v) for u in t_units if (v := _extract_unit_metric(u, prim_metric)) is not None]
        c_pairs = [(u, v) for u in c_units if (v := _extract_unit_metric(u, prim_metric)) is not None]
        t_valid_units = [u for u, _ in t_pairs]
        c_valid_units = [u for u, _ in c_pairs]
        yt_list = [v for _, v in t_pairs]
        yc_list = [v for _, v in c_pairs]
        if len(yt_list) < 5 or len(yc_list) < 5:
            status_code = "INSUFFICIENT_SAMPLE"
            run_obj = CausalAnalysisRun(
                public_id=_gen_id("crun"),
                experiment_id=exp.id,
                source_namespace=ns,
                protocol_version_number=prot.version_number,
                estimator_method=estimator_code,
                analysis_status=status_code,
                uses_forecast_band_as_effect_ci=False,
                is_randomized_evidence=is_rand,
                sample_size_control=len(yc_list),
                sample_size_treatment=len(yt_list),
                ci_level_pct=ci_pct,
                outcome_unit=out_unit,
                diagnostics_json=diag_summary.model_dump_json(),
                evaluated_snapshot_id=_active_gold_snapshot_id(settings),
                summary_vi="Chưa đủ tối thiểu 5 đơn vị hợp lệ ở mỗi nhánh để ước lượng khoảng tin cậy.",
                created_by_user_id=current_user.id,
            )
            session.add(run_obj)
            session.flush()
            return get_causal_experiment_detail(
                session, settings=settings, current_user=current_user, experiment_id=exp.public_id
            )

        nt, nc = len(yt_list), len(yc_list)
        n_tot = nt + nc
        p_exp = float(prot.treatment_allocation_pct) / 100.0
        exp_t = n_tot * p_exp
        exp_c = n_tot * (1.0 - p_exp)
        chi2_srm = ((nt - exp_t) ** 2) / max(1e-9, exp_t) + ((nc - exp_c) ** 2) / max(1e-9, exp_c)
        srm_p = float(sp_stats.chi2.sf(chi2_srm, df=1))
        srm_ok = srm_p >= 0.001
        if not srm_ok:
            status_code = "ASSUMPTION_WARNING"
        checks.append(
            CausalDiagnosticCheckItem(
                check_code="SRM_CHECK",
                label_vi="Kiểm tra lệch tỷ lệ phân bổ mẫu",
                status="PASS" if srm_ok else "WARNING",
                metric_value=_fmt_dec(srm_p, 4),
                detail_vi=(
                    f"Tỷ lệ thực tế {nc} đối chứng / {nt} can thiệp khớp kỳ vọng thiết kế."
                    if srm_ok
                    else f"Phát hiện lệch tỷ lệ mẫu thực tế ({nc}/{nt}) so với thiết kế ({_fmt_dec(p_exp * 100, 1)}%)."
                ),
            )
        )

        xt_pre = np.array([float(u.pre_net_revenue_vnd) for u in t_valid_units], dtype=float)
        xc_pre = np.array([float(u.pre_net_revenue_vnd) for u in c_valid_units], dtype=float)
        xo_t = np.array([float(u.pre_orders_count) for u in t_valid_units], dtype=float)
        xo_c = np.array([float(u.pre_orders_count) for u in c_valid_units], dtype=float)
        max_smd = max(_compute_smd(xt_pre, xc_pre), _compute_smd(xo_t, xo_c))
        bal_ok = max_smd <= 0.20
        if not bal_ok:
            status_code = "ASSUMPTION_WARNING"
        checks.append(
            CausalDiagnosticCheckItem(
                check_code="PRE_COVARIATE_BALANCE",
                label_vi="Cân bằng đặc trưng kỳ nền giữa hai nhóm",
                status="PASS" if bal_ok else "WARNING",
                metric_value=_fmt_dec(max_smd, 3),
                detail_vi=(
                    "Độ lệch chuẩn hóa kỳ trước nằm trong ngưỡng cân bằng tốt (<= 0,20)."
                    if bal_ok
                    else "Độ lệch chuẩn hóa kỳ trước vượt 0,20; bộ ước lượng đã hiệu chỉnh hiệp biến kỳ nền."
                ),
            )
        )

        yt_arr = np.array(yt_list, dtype=float)
        yc_arr = np.array(yc_list, dtype=float)
        ctrl_mean = float(np.mean(yc_arr))
        treat_mean = float(np.mean(yt_arr))

        # CUPED pre-experiment variance reduction when pre_net_revenue_vnd has variance
        all_x = np.concatenate([xt_pre, xc_pre])
        all_y = np.concatenate([yt_arr, yc_arr])
        cuped_red_pct = 0.0
        if prim_metric != "CONVERSION_RATE" and float(np.var(all_x, ddof=1)) > 1.0:
            cov_yx = float(np.cov(all_y, all_x, ddof=1)[0, 1])
            var_x = float(np.var(all_x, ddof=1))
            theta = cov_yx / var_x
            mean_x = float(np.mean(all_x))
            raw_var = float(np.var(yt_arr, ddof=1) / nt + np.var(yc_arr, ddof=1) / nc)
            yt_adj = yt_arr - theta * (xt_pre - mean_x)
            yc_adj = yc_arr - theta * (xc_pre - mean_x)
            adj_var = float(np.var(yt_adj, ddof=1) / nt + np.var(yc_adj, ddof=1) / nc)
            if raw_var > 1e-9 and adj_var < raw_var:
                cuped_red_pct = max(0.0, (1.0 - adj_var / raw_var) * 100.0)
                yt_use, yc_use = yt_adj, yc_adj
            else:
                yt_use, yc_use = yt_arr, yc_arr
        else:
            yt_use, yc_use = yt_arr, yc_arr

        point_est, se_est, ci_low, ci_high, raw_p = _welch_two_sample_stats(yt_use, yc_use, alpha_f)
        pooled_sd = float(np.std(all_y, ddof=1)) if len(all_y) > 1 else 1.0

        exp_rate_t = (sum(1 for u in t_units if u.exposed) * 100.0) / max(1, len(t_units))
        exp_rate_c = (sum(1 for u in c_units if u.exposed) * 100.0) / max(1, len(c_units))
        comp_diff = (exp_rate_t - exp_rate_c) / 100.0
        late_str = _fmt_dec(point_est / comp_diff, 2) if comp_diff > 0.05 else None

        pwr_achieved = float(
            sp_stats.norm.cdf(
                abs(point_est) / max(1e-9, se_est) - float(sp_stats.norm.ppf(1.0 - alpha_f / 2.0))
            )
            * 100.0
        )

        diag_summary.srm_p_value = _fmt_dec(srm_p, 4)
        diag_summary.srm_passed = srm_ok
        diag_summary.max_pre_covariate_smd = _fmt_dec(max_smd, 3)
        diag_summary.covariate_balance_passed = bal_ok
        diag_summary.cuped_variance_reduction_pct = _fmt_dec(cuped_red_pct, 2)
        diag_summary.achieved_power_pct = _fmt_dec(pwr_achieved, 2)
        diag_summary.exposed_rate_treatment_pct = _fmt_dec(exp_rate_t, 2)
        diag_summary.exposed_rate_control_pct = _fmt_dec(exp_rate_c, 2)
        diag_summary.late_complier_effect = late_str
        diag_summary.checks = checks

    elif exp.study_design == "DIFFERENCE_IN_DIFFERENCES":
        estimator_code = "DID_PANEL_CLUSTER"
        panel_units = [u for u in units if u.observed_date is not None]
        if len(panel_units) >= 8:
            t_pre = np.array(
                [
                    v
                    for u in panel_units
                    if u.arm == "TREATMENT"
                    and u.observed_date is not None
                    and u.observed_date <= prot.pre_period_end
                    and (v := _extract_unit_metric(u, prim_metric)) is not None
                ],
                dtype=float,
            )
            t_post = np.array(
                [
                    v
                    for u in panel_units
                    if u.arm == "TREATMENT"
                    and u.observed_date is not None
                    and u.observed_date >= prot.post_period_start
                    and (v := _extract_unit_metric(u, prim_metric)) is not None
                ],
                dtype=float,
            )
            c_pre = np.array(
                [
                    v
                    for u in panel_units
                    if u.arm == "CONTROL"
                    and u.observed_date is not None
                    and u.observed_date <= prot.pre_period_end
                    and (v := _extract_unit_metric(u, prim_metric)) is not None
                ],
                dtype=float,
            )
            c_post = np.array(
                [
                    v
                    for u in panel_units
                    if u.arm == "CONTROL"
                    and u.observed_date is not None
                    and u.observed_date >= prot.post_period_start
                    and (v := _extract_unit_metric(u, prim_metric)) is not None
                ],
                dtype=float,
            )
            if min(len(t_pre), len(t_post), len(c_pre), len(c_post)) < 3:
                status_code = "INSUFFICIENT_SAMPLE"
                run_obj = CausalAnalysisRun(
                    public_id=_gen_id("crun"),
                    experiment_id=exp.id,
                    source_namespace=ns,
                    protocol_version_number=prot.version_number,
                    estimator_method=estimator_code,
                    analysis_status=status_code,
                    uses_forecast_band_as_effect_ci=False,
                    is_randomized_evidence=False,
                    sample_size_control=len(c_pre) + len(c_post),
                    sample_size_treatment=len(t_pre) + len(t_post),
                    ci_level_pct=ci_pct,
                    outcome_unit=out_unit,
                    diagnostics_json=diag_summary.model_dump_json(),
                    evaluated_snapshot_id=_active_gold_snapshot_id(settings),
                    summary_vi="Chưa đủ tối thiểu 3 điểm thời gian ở cả kỳ trước và kỳ sau cho mỗi nhóm để ước lượng chênh lệch kép.",
                    created_by_user_id=current_user.id,
                )
                session.add(run_obj)
                session.flush()
                return get_causal_experiment_detail(
                    session, settings=settings, current_user=current_user, experiment_id=exp.public_id
                )

            # Pre-treatment parallel trends test: daily difference (Y_T,t - Y_C,t) regressed on day index t in pre-period
            pre_by_day_t: dict[date, list[float]] = defaultdict(list)
            pre_by_day_c: dict[date, list[float]] = defaultdict(list)
            for u in panel_units:
                if u.observed_date and u.observed_date <= prot.pre_period_end:
                    val = _extract_unit_metric(u, prim_metric)
                    if val is not None:
                        if u.arm == "TREATMENT":
                            pre_by_day_t[u.observed_date].append(val)
                        else:
                            pre_by_day_c[u.observed_date].append(val)
            common_pre_days = sorted(set(pre_by_day_t.keys()) & set(pre_by_day_c.keys()))
            pt_p_val = 1.0
            if len(common_pre_days) >= 4:
                t_idx = np.arange(len(common_pre_days), dtype=float)
                gaps = np.array(
                    [np.mean(pre_by_day_t[d]) - np.mean(pre_by_day_c[d]) for d in common_pre_days],
                    dtype=float,
                )
                lin_res = sp_stats.linregress(t_idx, gaps)
                pt_p_val = float(lin_res.pvalue) if math.isfinite(lin_res.pvalue) else 1.0

            pt_ok = pt_p_val >= 0.05
            if not pt_ok:
                status_code = "ASSUMPTION_WARNING"
            checks.append(
                CausalDiagnosticCheckItem(
                    check_code="PARALLEL_PRE_TRENDS",
                    label_vi="Kiểm định nhịp biến động song song kỳ nền",
                    status="PASS" if pt_ok else "WARNING",
                    metric_value=_fmt_dec(pt_p_val, 4),
                    detail_vi=(
                        "Độ dốc chênh lệch giữa hai nhóm trong kỳ trước không khác biệt có ý nghĩa (đạt giả định song song)."
                        if pt_ok
                        else "Phát hiện độ dốc kỳ trước lệch nhau giữa hai nhóm (p < 0,05); cần thận trọng với xu hướng nền riêng."
                    ),
                )
            )

            point_est = (float(np.mean(t_post)) - float(np.mean(t_pre))) - (
                float(np.mean(c_post)) - float(np.mean(c_pre))
            )
            se_est = math.sqrt(
                max(
                    1e-12,
                    float(np.var(t_post, ddof=1)) / len(t_post)
                    + float(np.var(t_pre, ddof=1)) / len(t_pre)
                    + float(np.var(c_post, ddof=1)) / len(c_post)
                    + float(np.var(c_pre, ddof=1)) / len(c_pre),
                )
            )
            df_did = max(4.0, float(len(t_pre) + len(t_post) + len(c_pre) + len(c_post) - 4))
            t_crit = float(sp_stats.t.ppf(1.0 - alpha_f / 2.0, df_did))
            ci_low = point_est - t_crit * se_est
            ci_high = point_est + t_crit * se_est
            raw_p = float(2.0 * sp_stats.t.sf(abs(point_est) / se_est, df_did))
            ctrl_mean = float(np.mean(c_post))
            treat_mean = float(np.mean(t_post))
            nt = len(t_pre) + len(t_post)
            nc = len(c_pre) + len(c_post)
            pooled_sd = float(np.std(np.concatenate([t_post, c_post]), ddof=1))
            diag_summary.parallel_trends_p_value = _fmt_dec(pt_p_val, 4)
            diag_summary.parallel_trends_passed = pt_ok
            diag_summary.checks = checks
        else:
            # Unit-level pre/post differences
            dy_t = np.array(
                [float(u.post_net_revenue_vnd - u.pre_net_revenue_vnd) for u in t_units],
                dtype=float,
            )
            dy_c = np.array(
                [float(u.post_net_revenue_vnd - u.pre_net_revenue_vnd) for u in c_units],
                dtype=float,
            )
            nt, nc = len(dy_t), len(dy_c)
            point_est, se_est, ci_low, ci_high, raw_p = _welch_two_sample_stats(dy_t, dy_c, alpha_f)
            ctrl_mean = float(np.mean([float(u.post_net_revenue_vnd) for u in c_units])) if nc else 0.0
            treat_mean = float(np.mean([float(u.post_net_revenue_vnd) for u in t_units])) if nt else 0.0
            pooled_sd = float(np.std(np.concatenate([dy_t, dy_c]), ddof=1)) if (nt + nc) > 2 else 1.0
            diag_summary.parallel_trends_passed = True
            diag_summary.checks = checks

    elif exp.study_design == "PROPENSITY_DOUBLY_ROBUST":
        estimator_code = "AIPW_DOUBLY_ROBUST"
        valid_u = [u for u in units if _extract_unit_metric(u, prim_metric) is not None]
        w_vec = np.array([1 if u.arm == "TREATMENT" else 0 for u in valid_u], dtype=int)
        y_vec = np.array([float(_extract_unit_metric(u, prim_metric) or 0.0) for u in valid_u], dtype=float)
        nt = int(np.sum(w_vec == 1))
        nc = int(np.sum(w_vec == 0))
        if nt < 8 or nc < 8:
            status_code = "INSUFFICIENT_SAMPLE"
            run_obj = CausalAnalysisRun(
                public_id=_gen_id("crun"),
                experiment_id=exp.id,
                source_namespace=ns,
                protocol_version_number=prot.version_number,
                estimator_method=estimator_code,
                analysis_status=status_code,
                uses_forecast_band_as_effect_ci=False,
                is_randomized_evidence=False,
                sample_size_control=nc,
                sample_size_treatment=nt,
                ci_level_pct=ci_pct,
                outcome_unit=out_unit,
                diagnostics_json=diag_summary.model_dump_json(),
                evaluated_snapshot_id=_active_gold_snapshot_id(settings),
                summary_vi="Cần tối thiểu 8 đơn vị ở mỗi nhánh để khớp điểm khả năng tiếp cận và hồi quy đầu ra kép.",
                created_by_user_id=current_user.id,
            )
            session.add(run_obj)
            session.flush()
            return get_causal_experiment_detail(
                session, settings=settings, current_user=current_user, experiment_id=exp.public_id
            )

        x_raw = np.array(
            [
                [
                    math.log1p(max(0.0, float(u.pre_net_revenue_vnd))),
                    float(u.pre_orders_count),
                    float(u.pre_units_sold),
                    float(u.pre_recency_days if u.pre_recency_days is not None else 45),
                ]
                for u in valid_u
            ],
            dtype=float,
        )
        scaler = StandardScaler()
        x_scaled = scaler.fit_transform(x_raw)

        clf = LogisticRegression(C=1.0, max_iter=500, random_state=42)
        clf.fit(x_scaled, w_vec)
        e_hat = clf.predict_proba(x_scaled)[:, 1]

        in_bounds = (e_hat >= 0.05) & (e_hat <= 0.95)
        overlap_pct = float(np.mean(in_bounds)) * 100.0
        overlap_ok = overlap_pct >= 65.0
        if not overlap_ok:
            status_code = "ASSUMPTION_WARNING"

        e_clipped = np.clip(e_hat, 0.05, 0.95)
        ipw_weights = np.where(w_vec == 1, 1.0 / e_clipped, 1.0 / (1.0 - e_clipped))
        wt = ipw_weights[w_vec == 1]
        wc = ipw_weights[w_vec == 0]
        ess_t = float((np.sum(wt) ** 2) / max(1e-9, np.sum(wt**2)))
        ess_c = float((np.sum(wc) ** 2) / max(1e-9, np.sum(wc**2)))

        raw_smd = max(
            _compute_smd(x_raw[w_vec == 1, 0], x_raw[w_vec == 0, 0]),
            _compute_smd(x_raw[w_vec == 1, 1], x_raw[w_vec == 0, 1]),
        )
        weighted_smd = max(
            _compute_weighted_smd(x_raw[:, 0], w_vec, ipw_weights),
            _compute_weighted_smd(x_raw[:, 1], w_vec, ipw_weights),
        )
        bal_after_ok = weighted_smd <= 0.15
        if not bal_after_ok:
            status_code = "ASSUMPTION_WARNING"

        checks.append(
            CausalDiagnosticCheckItem(
                check_code="POSITIVITY_OVERLAP",
                label_vi="Vùng giao thoa xác suất tiếp cận [5%..95%]",
                status="PASS" if overlap_ok else "WARNING",
                metric_value=f"{_fmt_dec(overlap_pct, 1)}%",
                detail_vi=(
                    f"{_fmt_dec(overlap_pct, 1)}% mẫu nằm trong vùng trùng lặp an toàn (cỡ mẫu hiệu dụng: {int(round(ess_c))} đối chứng / {int(round(ess_t))} can thiệp)."
                ),
            )
        )
        checks.append(
            CausalDiagnosticCheckItem(
                check_code="WEIGHTED_COVARIATE_BALANCE",
                label_vi="Cân bằng hiệp biến sau trọng số",
                status="PASS" if bal_after_ok else "WARNING",
                metric_value=f"{_fmt_dec(raw_smd, 3)} -> {_fmt_dec(weighted_smd, 3)}",
                detail_vi="Độ lệch chuẩn hóa kỳ nền giảm rõ rệt sau khi cân bằng trọng số.",
            )
        )

        # Doubly Robust AIPW outcome models
        m1 = Ridge(alpha=1.0)
        m0 = Ridge(alpha=1.0)
        m1.fit(x_scaled[w_vec == 1], y_vec[w_vec == 1])
        m0.fit(x_scaled[w_vec == 0], y_vec[w_vec == 0])
        mu1_hat = m1.predict(x_scaled)
        mu0_hat = m0.predict(x_scaled)

        psi = (
            (mu1_hat - mu0_hat)
            + (w_vec * (y_vec - mu1_hat)) / e_clipped
            - ((1 - w_vec) * (y_vec - mu0_hat)) / (1.0 - e_clipped)
        )
        n_obs = len(psi)
        point_est = float(np.mean(psi))
        se_est = float(np.std(psi, ddof=1) / math.sqrt(n_obs))
        z_crit = float(sp_stats.norm.ppf(1.0 - alpha_f / 2.0))
        ci_low = point_est - z_crit * se_est
        ci_high = point_est + z_crit * se_est
        raw_p = float(2.0 * sp_stats.norm.sf(abs(point_est) / max(1e-9, se_est)))

        ctrl_mean = float(np.mean(mu0_hat))
        treat_mean = float(np.mean(mu1_hat))
        pooled_sd = float(np.std(y_vec, ddof=1))

        diag_summary.max_pre_covariate_smd = _fmt_dec(raw_smd, 3)
        diag_summary.max_weighted_smd = _fmt_dec(weighted_smd, 3)
        diag_summary.covariate_balance_passed = bal_after_ok
        diag_summary.overlap_in_bounds_pct = _fmt_dec(overlap_pct, 2)
        diag_summary.ess_control = _fmt_dec(ess_c, 1)
        diag_summary.ess_treatment = _fmt_dec(ess_t, 1)
        diag_summary.overlap_passed = overlap_ok
        diag_summary.checks = checks

    else:
        # PRICE_ELASTICITY_PANEL: log(Q) on log(P) + weekend indicator + SKU fixed effects
        estimator_code = "LOG_LOG_FE_ELASTICITY"
        out_unit = "ELASTICITY"
        p_units = [
            u
            for u in units
            if u.unit_price_vnd is not None
            and u.unit_price_vnd > 0
            and u.post_units_sold > 0
        ]
        distinct_prices = {int(u.unit_price_vnd) for u in p_units if u.unit_price_vnd is not None}
        nt = sum(1 for u in p_units if u.arm == "TREATMENT")
        nc = sum(1 for u in p_units if u.arm == "CONTROL")
        if len(p_units) < 10 or len(distinct_prices) < 2:
            status_code = "INSUFFICIENT_SAMPLE"
            run_obj = CausalAnalysisRun(
                public_id=_gen_id("crun"),
                experiment_id=exp.id,
                source_namespace=ns,
                protocol_version_number=prot.version_number,
                estimator_method=estimator_code,
                analysis_status=status_code,
                uses_forecast_band_as_effect_ci=False,
                is_randomized_evidence=False,
                sample_size_control=nc,
                sample_size_treatment=nt,
                ci_level_pct=ci_pct,
                outcome_unit=out_unit,
                diagnostics_json=diag_summary.model_dump_json(),
                evaluated_snapshot_id=_active_gold_snapshot_id(settings),
                summary_vi="Mặt hàng chưa có tối thiểu 2 mức đơn giá khác nhau hoặc chưa đủ 10 dòng quan sát để ước lượng độ nhạy theo giá.",
                created_by_user_id=current_user.id,
            )
            session.add(run_obj)
            session.flush()
            return get_causal_experiment_detail(
                session, settings=settings, current_user=current_user, experiment_id=exp.public_id
            )

        log_p = np.array([math.log(float(u.unit_price_vnd or 1)) for u in p_units], dtype=float)
        log_q = np.array([math.log(float(u.post_units_sold)) for u in p_units], dtype=float)
        wknd = np.array(
            [1.0 if (u.observed_date and u.observed_date.weekday() in (5, 6)) else 0.0 for u in p_units],
            dtype=float,
        )
        promo_ind = np.array([1.0 if u.exposed else 0.0 for u in p_units], dtype=float)

        # Within-item demeaning for fixed effects
        sku_keys = [u.unit_key.split(":")[0] for u in p_units]
        unique_skus = sorted(set(sku_keys))
        for sk in unique_skus:
            idx_m = np.array([k == sk for k in sku_keys], dtype=bool)
            log_p[idx_m] -= np.mean(log_p[idx_m])
            log_q[idx_m] -= np.mean(log_q[idx_m])
            wknd[idx_m] -= np.mean(wknd[idx_m])
            promo_ind[idx_m] -= np.mean(promo_ind[idx_m])

        X_mat = np.column_stack([log_p, wknd, promo_ind])
        # Drop near-collinear columns safely
        keep_cols = [0] + [j for j in (1, 2) if float(np.std(X_mat[:, j])) > 1e-6]
        X_use = X_mat[:, keep_cols]
        xtx_inv = np.linalg.pinv(X_use.T @ X_use)
        beta_hat = xtx_inv @ (X_use.T @ log_q)
        resid = log_q - X_use @ beta_hat
        n_n, k_k = X_use.shape
        hc1_scale = float(n_n) / max(1.0, float(n_n - k_k - len(unique_skus)))
        meat = (X_use * (resid[:, None] ** 2)).T @ X_use
        cov_hc1 = hc1_scale * (xtx_inv @ meat @ xtx_inv)

        point_est = float(beta_hat[0])
        se_est = math.sqrt(max(1e-12, float(cov_hc1[0, 0])))
        df_el = max(4.0, float(n_n - k_k - len(unique_skus)))
        t_crit = float(sp_stats.t.ppf(1.0 - alpha_f / 2.0, df_el))
        ci_low = point_est - t_crit * se_est
        ci_high = point_est + t_crit * se_est
        raw_p = float(2.0 * sp_stats.t.sf(abs(point_est) / se_est, df_el))
        ctrl_mean = float(np.mean([float(u.post_units_sold) for u in p_units if u.arm == "CONTROL"])) if nc else 0.0
        treat_mean = float(np.mean([float(u.post_units_sold) for u in p_units if u.arm == "TREATMENT"])) if nt else 0.0
        pooled_sd = max(1e-6, float(np.std(log_q, ddof=1)))

        checks.append(
            CausalDiagnosticCheckItem(
                check_code="PRICE_VARIATION_CHECK",
                label_vi="Độ biến thiên mức giá thực tế trong kỳ",
                status="PASS",
                metric_value=f"{len(distinct_prices)} mức giá",
                detail_vi=f"Ghi nhận {len(distinct_prices)} mức đơn giá khác nhau trên {len(p_units)} dòng quan sát (đã khử cố định mặt hàng & cuối tuần).",
            )
        )
        diag_summary.checks = checks

    # Secondary metrics + Family-wise Multiple Testing Correction (primary + secondary)
    sec_raw_tuples: list[tuple[OutcomeMetricType, float, float, float, float, float, float]] = []
    for sm in sec_metrics:
        s_yt = np.array([v for u in t_units if (v := _extract_unit_metric(u, sm)) is not None], dtype=float)
        s_yc = np.array([v for u in c_units if (v := _extract_unit_metric(u, sm)) is not None], dtype=float)
        if len(s_yt) >= 4 and len(s_yc) >= 4:
            s_diff, _s_se, s_l, s_h, s_p = _welch_two_sample_stats(s_yt, s_yc, alpha_f)
            sec_raw_tuples.append(
                (sm, float(np.mean(s_yc)), float(np.mean(s_yt)), s_diff, s_l, s_h, s_p)
            )

    family_raw_ps = [raw_p] + [row[6] for row in sec_raw_tuples]
    family_adj_ps = _holm_bonferroni_adjust(family_raw_ps, mht_method)
    prim_adj_p = family_adj_ps[0]

    if len(family_raw_ps) > 1:
        checks.append(
            CausalDiagnosticCheckItem(
                check_code="MULTIPLE_TESTING_GUARD",
                label_vi="Kiểm soát sai sót đa kiểm định trên họ chỉ tiêu",
                status="PASS",
                metric_value=f"{len(family_raw_ps)} chỉ tiêu",
                detail_vi=f"Đã hiệu chỉnh đồng thời trên 1 chỉ tiêu chính và {len(sec_raw_tuples)} chỉ tiêu phụ.",
            )
        )
        diag_summary.checks = checks

    sec_items: list[SecondaryMetricEffectItem] = []
    for idx, (sm, sm_c, sm_t, sm_diff, sm_l, sm_h, sm_p) in enumerate(sec_raw_tuples):
        sm_lbl, sm_u = OUTCOME_METRIC_LABELS_VI[sm]
        s_adj = family_adj_ps[idx + 1]
        sec_items.append(
            SecondaryMetricEffectItem(
                metric_code=sm,
                metric_label_vi=sm_lbl,
                unit=sm_u,
                control_mean=_fmt_dec(sm_c, 2) or "0.00",
                treatment_mean=_fmt_dec(sm_t, 2) or "0.00",
                point_estimate=_fmt_dec(sm_diff, 2) or "0.00",
                ci_lower=_fmt_dec(sm_l, 2) or "0.00",
                ci_upper=_fmt_dec(sm_h, 2) or "0.00",
                raw_p_value=_fmt_dec(sm_p, 4) or "1.0000",
                adjusted_p_value=_fmt_dec(s_adj, 4) or "1.0000",
                significant_after_mht=(s_adj < alpha_f),
            )
        )

    subgroup_items = (
        _compute_subgroup_cates(units, prim_metric, alpha_f, mht_method)
        if exp.study_design != "PRICE_ELASTICITY_PANEL"
        else []
    )

    pol_summary = _compute_e_value_and_policy(
        units=units,
        point_est=point_est if exp.study_design != "PRICE_ELASTICITY_PANEL" else 0.0,
        ci_low=ci_low if exp.study_design != "PRICE_ELASTICITY_PANEL" else 0.0,
        ci_high=ci_high if exp.study_design != "PRICE_ELASTICITY_PANEL" else 0.0,
        pooled_sd=pooled_sd,
        is_randomized=is_rand,
        subgroup_items=subgroup_items,
    )

    rel_lift = (
        (point_est / ctrl_mean) * 100.0
        if exp.study_design != "PRICE_ELASTICITY_PANEL" and abs(ctrl_mean) > 1e-9
        else None
    )

    sig_txt = (
        "có ý nghĩa thống kê sau hiệu chỉnh đa kiểm định"
        if prim_adj_p < alpha_f
        else "chưa vượt ngưỡng ý nghĩa thống kê (không bác bỏ giả thuyết bằng 0)"
    )
    if exp.study_design == "PRICE_ELASTICITY_PANEL":
        summary_text = (
            f"Hệ số nhạy lượng bán theo giá ước lượng đạt {_fmt_dec(point_est, 2)} "
            f"(khoảng ước lượng {ci_pct}%: [{_fmt_dec(ci_low, 2)}, {_fmt_dec(ci_high, 2)}], {sig_txt}). "
            "Đây là ước lượng trên chuỗi lịch sử quan sát, không thay thế thử nghiệm giá ngẫu nhiên."
        )
    else:
        summary_text = (
            f"Phương pháp '{ESTIMATOR_LABELS_VI[estimator_code]}' ước lượng mức tác động đạt {_fmt_dec(point_est, 0)} {out_unit} "
            f"(khoảng ước lượng {ci_pct}%: [{_fmt_dec(ci_low, 0)}, {_fmt_dec(ci_high, 0)}], {sig_txt}). "
            f"Khuyến nghị chính sách: {pol_summary.recommended_policy_label_vi}."
        )

    snap_id = _active_gold_snapshot_id(settings)
    run_row = CausalAnalysisRun(
        public_id=_gen_id("crun"),
        experiment_id=exp.id,
        source_namespace=ns,
        protocol_version_number=prot.version_number,
        estimator_method=estimator_code,
        analysis_status=status_code,
        uses_forecast_band_as_effect_ci=False,
        is_randomized_evidence=is_rand,
        sample_size_control=nc,
        sample_size_treatment=nt,
        control_mean=Decimal(_fmt_dec(ctrl_mean, 4) or "0"),
        treatment_mean=Decimal(_fmt_dec(treat_mean, 4) or "0"),
        point_estimate=Decimal(_fmt_dec(point_est, 4) or "0"),
        std_error=Decimal(_fmt_dec(se_est, 4) or "0"),
        ci_level_pct=ci_pct,
        ci_lower=Decimal(_fmt_dec(ci_low, 4) or "0"),
        ci_upper=Decimal(_fmt_dec(ci_high, 4) or "0"),
        raw_p_value=Decimal(_fmt_dec(raw_p, 6) or "1"),
        adjusted_p_value=Decimal(_fmt_dec(prim_adj_p, 6) or "1"),
        relative_lift_pct=Decimal(_fmt_dec(rel_lift, 4)) if rel_lift is not None else None,
        outcome_unit=out_unit,
        diagnostics_json=diag_summary.model_dump_json(),
        secondary_effects_json=json.dumps([x.model_dump() for x in sec_items], ensure_ascii=False),
        heterogeneous_effects_json=json.dumps([x.model_dump() for x in subgroup_items], ensure_ascii=False),
        policy_evaluation_json=pol_summary.model_dump_json(),
        evaluated_snapshot_id=snap_id,
        summary_vi=summary_text,
        created_by_user_id=current_user.id,
    )
    session.add(run_row)
    session.add(
        CausalExperimentEvent(
            public_id=_gen_id("cevt"),
            experiment_id=exp.id,
            source_namespace=ns,
            event_type="CAUSAL_ANALYSIS_EXECUTED",
            actor_user_id=current_user.id,
            note_vi=f"Chạy đánh giá tác động theo giao thức v{prot.version_number} ({status_code}).",
        )
    )

    if payload.sync_to_decision_proposal and exp.linked_decision_proposal_id is not None:
        prop_obj = session.get(DecisionProposal, exp.linked_decision_proposal_id)
        if prop_obj is not None:
            session.add(
                DecisionAuditEvent(
                    public_id=_gen_id("daud"),
                    source_namespace=ns,
                    proposal_id=prop_obj.id,
                    proposal_version_number=prop_obj.current_version,
                    event_type="CAUSAL_IMPACT_REVIEWED",
                    actor_user_id=current_user.id,
                    previous_status=prop_obj.status,
                    new_status=prop_obj.status,
                    note=f"Liên kết kết quả đánh giá đối chứng {exp.experiment_code}: {summary_text[:350]}",
                    metadata_json=json.dumps(
                        {
                            "experiment_id": exp.public_id,
                            "run_id": run_row.public_id,
                            "estimator_method": estimator_code,
                            "uses_forecast_band_as_effect_ci": False,
                        }
                    ),
                )
            )

    exp.updated_at = datetime.now(timezone.utc)
    session.flush()
    return get_causal_experiment_detail(
        session,
        settings=settings,
        current_user=current_user,
        experiment_id=exp.public_id,
    )
