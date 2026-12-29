from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, ROUND_HALF_UP
import json
import secrets
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.core.business_time import vietnam_date
from app.core.config import Settings
from app.core.errors import (
    AlertValidationError,
    DecisionActionCapabilityNotReadyError,
    DecisionConflictError,
    DecisionProposalAccessDeniedError,
    DecisionProposalNotFoundError,
    DecisionStaleEvidenceError,
    DecisionValidationError,
    DecisionVersionConflictError,
    LocationAccessDeniedError,
)
from app.db.session import session_scope
from app.modules.alerts.models import AlertOperationalTask
from app.modules.alerts.schemas import CreateOperationalTaskRequest
from app.modules.alerts.service import create_operational_task
from app.modules.analytics.models import BusinessTarget
from app.modules.analytics.repository import resolve_analytics_repository
from app.modules.metrics.service import _resolve_source
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.messaging.directive_sources import issue_for_proposal
from app.modules.messaging.realtime import notify_messaging_subscribers
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import (
    OrgBusinessCalendarDay,
    OrgLocation,
    UserLocationMembership,
)
from app.modules.products.profitability import hide_cost
from app.modules.recommendations.decision_schemas import (
    ApproveDecisionProposalRequest,
    AssignDecisionProposalRequest,
    CreateDecisionProposalRequest,
    CreateProposalVersionRequest,
    DecisionActionPlan,
    DecisionAssigneeOption,
    DecisionAuditEventItem,
    DecisionConfounderCode,
    DecisionConfounderItem,
    DecisionEvaluationStatus,
    DecisionEvidenceBundle,
    DecisionExecutionMode,
    DecisionOutcomeDeltaSummary,
    DecisionOutcomeEvaluationItem,
    DecisionOutcomeVerdict,
    DecisionOverviewSummaryResponse,
    DecisionPriorityTier,
    DecisionProposalDetailResponse,
    DecisionProposalStatus,
    DecisionProposalSummaryItem,
    DecisionProposalType,
    DecisionProposalVersionItem,
    DecisionRankingBreakdown,
    DecisionRiskLevel,
    DecisionScenarioOption,
    DecisionScopeFilters,
    DecisionTargetOption,
    DecisionWindowMetrics,
    DecisionWorkspaceResponse,
    EvaluateProposalOutcomeRequest,
    ExecuteProposalActionRequest,
    RejectDecisionProposalRequest,
    SubmitDecisionProposalRequest,
    UNSUPPORTED_EXECUTION_PROPOSAL_TYPES,
)
from app.modules.recommendations.models import (
    DecisionAuditEvent,
    DecisionOutcomeEvaluation,
    DecisionProposal,
    DecisionProposalVersion,
)
from app.modules.recommendations.repository import load_inventory_decision_context
from app.modules.recommendations.service import build_recommendations_overview
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.scenarios.engine import load_scenario_baseline_context
from app.modules.scenarios.models import WhatIfScenario, WhatIfScenarioVersion
from app.modules.scenarios.schemas import ScenarioComputationResult, ScenarioScopeFilters

Q2 = Decimal("0.01")

# A decision this urgent reaches the store marked "Khẩn cấp"
URGENT_HINT = 80.0
ACKNOWLEDGE_VS_APPROVAL_NOTE_VI = (
    "Đánh dấu 'Đã xem' trên cảnh báo chỉ là ghi nhận rà soát nội bộ, KHÔNG tự động tạo hoặc phê duyệt đề xuất quyết định. "
    "Đề xuất chỉ có hiệu lực sau khi người có thẩm quyền phê duyệt chính thức với phiên chụp dữ liệu còn hiệu lực."
)

CAUSAL_DISCLOSURE_VI = (
    "Số liệu này chỉ so sánh kết quả thực tế trước và sau thời điểm áp dụng trên hai khoảng ngày tách biệt, "
    "không có nhóm đối chứng độc lập nên chưa đủ căn cứ khẳng định hành động là nguyên nhân trực tiếp gây ra tăng giảm."
)

CONFOUNDER_LABELS_VI: dict[DecisionConfounderCode, str] = {
    "CALENDAR_HOLIDAY_OR_CLOSED_DAY": "Có ngày nghỉ lễ / đóng cửa / nửa ngày theo lịch vận hành",
    "INCOMPLETE_OBSERVED_DAYS": "Thiếu ngày ghi nhận giao dịch trong cửa sổ theo dõi",
    "NO_SALES_CONTROL_GROUP": "Không có nhóm chi nhánh / khách hàng đối chứng tách biệt",
    "EXTERNAL_PROMOTION_OVERLAP": "Trùng thời điểm khuyến mãi hoặc giảm giá bên ngoài",
    "SEASONALITY_SHIFT": "Biến động mùa vụ tự nhiên theo tuần hoặc dịp mua sắm",
    "COMPETITOR_OR_PRICING_CHANGE": "Biến động giá bán thị trường hoặc đối thủ cạnh tranh",
    "SUPPLY_DISRUPTION": "Gián đoạn nguồn hàng hoặc biến động tồn kho nhà cung cấp",
    "DATA_SYNC_DELAY": "Độ trễ đồng bộ hoặc cập nhật dữ liệu bán hàng",
    "STORE_EVENT": "Sự kiện nội bộ cửa hàng (sửa chữa, trưng bày, nhân sự)",
}


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _gen_proposal_code() -> str:
    today_str = _utc_now().strftime("%Y%m%d")
    suffix = secrets.token_hex(2).upper()
    return f"DEC-{today_str}-{suffix}"


def _require_db(settings: Settings) -> None:
    if not settings.database_url.strip():
        raise DecisionValidationError("Cơ sở dữ liệu vận hành chưa được cấu hình cho quy trình phê duyệt.")


def _clamp_decimal(val: Decimal, low: Decimal, high: Decimal) -> Decimal:
    return max(low, min(high, val))


def _resolve_execution_mode(proposal_type: DecisionProposalType) -> DecisionExecutionMode:
    if proposal_type in UNSUPPORTED_EXECUTION_PROPOSAL_TYPES:
        return "DRAFT_ONLY_UNSUPPORTED_DOMAIN"
    return "MANUAL_TASK_EXECUTION"


def _ensure_proposal_scope_accessible(row: DecisionProposal, scope: UserLocationScope) -> None:
    if not scope.enforced or scope.has_all_access:
        return
    if row.scope_mode == "ALL_LOCATIONS" or row.location_public_id is None:
        raise DecisionProposalAccessDeniedError(
            "Tài khoản giới hạn theo chi nhánh không thể truy cập đề xuất cấp toàn hệ thống."
        )
    if row.location_public_id not in scope.allowed_location_public_ids:
        raise DecisionProposalAccessDeniedError(
            "Bạn không có quyền truy cập đề xuất của chi nhánh khác."
        )


def _load_users_map(session: Session, user_ids: set[int]) -> dict[int, AuthUser]:
    clean_ids = {int(uid) for uid in user_ids if uid is not None}
    if not clean_ids:
        return {}
    rows = session.scalars(select(AuthUser).where(AuthUser.id.in_(clean_ids))).all()
    return {int(r.id): r for r in rows}


def _load_locations_map(session: Session, source_namespace: str) -> dict[str, OrgLocation]:
    rows = session.scalars(
        select(OrgLocation).where(OrgLocation.source_namespace == source_namespace)
    ).all()
    return {r.public_id: r for r in rows}


def _validate_proposal_assignee(
    session: Session,
    *,
    assignee_user_id: int | None,
    location_row: OrgLocation | None,
) -> AuthUser | None:
    if assignee_user_id is None:
        return None
    assignee = session.scalar(
        select(AuthUser).where(AuthUser.id == assignee_user_id, AuthUser.is_active.is_(True))
    )
    if assignee is None:
        raise DecisionValidationError(
            "Không tìm thấy thành viên được phân công hoặc tài khoản đã ngưng hoạt động."
        )
    if assignee.role == "viewer":
        raise DecisionValidationError(
            "Tài khoản chỉ xem báo cáo không thể nhận phân công thực thi quyết định."
        )
    if location_row is not None and not assignee.is_admin and assignee.location_access_mode == "SCOPED":
        has_mem = session.scalar(
            select(UserLocationMembership.id).where(
                UserLocationMembership.user_id == assignee.id,
                UserLocationMembership.location_id == location_row.id,
                UserLocationMembership.is_active.is_(True),
            )
        )
        if has_mem is None:
            raise DecisionProposalAccessDeniedError(
                "Thành viên được phân công không thuộc phạm vi chi nhánh của đề xuất này."
            )
    return assignee


def compute_decision_ranking(
    *,
    proposal_type: DecisionProposalType,
    window_days: int,
    observed_days: int,
    baseline_revenue_vnd: int,
    alert_severity: str | None = None,
    estimated_days_of_cover: float | None = None,
    scenario_delta_pct: float | None = None,
    target_revenue_vnd: int | None = None,
    due_date: date | None = None,
    unmapped_location_warning: bool = False,
    impact_hint: float | None = None,
    urgency_hint: float | None = None,
    has_scenario: bool = False,
    has_target: bool = False,
    has_alert: bool = False,
    snapshot_present: bool = False,
) -> DecisionRankingBreakdown:
    """Deterministic decimal operational priority ranking (decision-rank-v1.0)."""
    # 1. Impact score [0, 100]
    if impact_hint is not None:
        impact = _clamp_decimal(Decimal(str(impact_hint)), Decimal("0"), Decimal("100"))
    else:
        base_imp = Decimal("38")
        if baseline_revenue_vnd > 0:
            base_imp += Decimal("14")
        if scenario_delta_pct is not None:
            delta_abs = min(abs(Decimal(str(scenario_delta_pct))), Decimal("35"))
            base_imp += delta_abs
        if alert_severity == "CRITICAL":
            base_imp += Decimal("28")
        elif alert_severity == "WARNING":
            base_imp += Decimal("16")
        if target_revenue_vnd is not None and target_revenue_vnd > 0 and baseline_revenue_vnd < target_revenue_vnd:
            gap_ratio = min(
                Decimal("20"),
                ((Decimal(target_revenue_vnd - baseline_revenue_vnd) / Decimal(target_revenue_vnd)) * Decimal("40")),
            )
            base_imp += gap_ratio
        impact = _clamp_decimal(base_imp, Decimal("0"), Decimal("100"))

    # 2. Urgency score [0, 100]
    if urgency_hint is not None:
        urgency = _clamp_decimal(Decimal(str(urgency_hint)), Decimal("0"), Decimal("100"))
    else:
        base_urg = Decimal("35")
        if estimated_days_of_cover is not None:
            if estimated_days_of_cover <= 3.0:
                base_urg = Decimal("90")
            elif estimated_days_of_cover <= 7.0:
                base_urg = Decimal("75")
            elif estimated_days_of_cover <= 14.0:
                base_urg = Decimal("55")
        elif alert_severity == "CRITICAL":
            base_urg = Decimal("85")
        elif alert_severity == "WARNING":
            base_urg = Decimal("65")
        if due_date is not None:
            days_left = (due_date - vietnam_date(_utc_now())).days
            if days_left <= 3:
                base_urg += Decimal("15")
            elif days_left <= 7:
                base_urg += Decimal("8")
        urgency = _clamp_decimal(base_urg, Decimal("0"), Decimal("100"))

    # 3. Evidence completeness score [0, 100]
    completeness = Decimal("20")
    if snapshot_present:
        completeness += Decimal("25")
    if observed_days > 0 and window_days > 0:
        cov_ratio = min(Decimal("1"), Decimal(observed_days) / Decimal(window_days))
        completeness += (cov_ratio * Decimal("25"))
    if has_alert or has_scenario or has_target:
        completeness += Decimal("20")
    if (int(has_alert) + int(has_scenario) + int(has_target)) >= 2:
        completeness += Decimal("10")
    completeness = _clamp_decimal(completeness, Decimal("0"), Decimal("100"))

    # 4. Risk penalty [0, 100] reflecting missing parameters & partial evidence
    risk = Decimal("10")
    if proposal_type in UNSUPPORTED_EXECUTION_PROPOSAL_TYPES:
        risk += Decimal("25")
    if observed_days < window_days:
        risk += Decimal("15")
    if baseline_revenue_vnd == 0:
        risk += Decimal("15")
    if unmapped_location_warning:
        risk += Decimal("15")
    if scenario_delta_pct is not None and scenario_delta_pct < 0:
        risk += Decimal("10")
    risk = _clamp_decimal(risk, Decimal("0"), Decimal("100"))

    raw_priority = (
        Decimal("0.45") * impact
        + Decimal("0.35") * urgency
        + Decimal("0.20") * completeness
        - Decimal("0.50") * risk
    )
    priority = _clamp_decimal(raw_priority, Decimal("0"), Decimal("100")).quantize(Q2, rounding=ROUND_HALF_UP)
    impact_q = impact.quantize(Q2, rounding=ROUND_HALF_UP)
    urgency_q = urgency.quantize(Q2, rounding=ROUND_HALF_UP)
    comp_q = completeness.quantize(Q2, rounding=ROUND_HALF_UP)
    risk_q = risk.quantize(Q2, rounding=ROUND_HALF_UP)

    tier: DecisionPriorityTier = (
        "P1_CRITICAL"
        if priority >= Decimal("70")
        else ("P2_HIGH" if priority >= Decimal("45") else "P3_MODERATE")
    )
    risk_level: DecisionRiskLevel = (
        "HIGH" if risk_q >= Decimal("40") else ("MEDIUM" if risk_q >= Decimal("20") else "LOW")
    )

    constraints = [
        "Xếp hạng theo công thức điều hành nội bộ, KHÔNG phải xác suất thành công của quyết định.",
        "Điểm xếp hạng tại bàn quyết định tính trên doanh thu gộp kỳ nền; biên lợi nhuận gộp theo giá vốn xác thực xem tại phân hệ Lợi nhuận & Đối soát.",
        "Đề xuất tại bàn quyết định không tự sinh lệnh mua hàng hay phiếu điều chuyển tự động (thực hiện qua Kế hoạch Bổ sung Tồn kho và Mua hàng).",
    ]
    if observed_days < window_days:
        constraints.append(
            f"Cửa sổ nền chỉ ghi nhận {observed_days}/{window_days} ngày giao dịch."
        )
    if unmapped_location_warning:
        constraints.append("Chi nhánh chưa ánh xạ đầy đủ kênh bán hàng.")

    return DecisionRankingBreakdown(
        impact_score=float(impact_q),
        urgency_score=float(urgency_q),
        evidence_completeness_score=float(comp_q),
        risk_penalty=float(risk_q),
        priority_score=float(priority),
        priority_tier=tier,
        risk_level=risk_level,
        formula_expression_vi=(
            "Điểm ưu tiên = 0,45 × Tác động + 0,35 × Mức gấp + 0,20 × Độ đầy đủ bằng chứng − 0,50 × Hệ số rủi ro thiếu dữ liệu"
        ),
        constraints=constraints,
    )


def _build_evidence_and_rank_for_version(
    settings: Settings,
    *,
    session: Session,
    current_user: AuthUserPublic,
    source_namespace: str,
    proposal_type: DecisionProposalType,
    scope_filters: DecisionScopeFilters,
    source_alert_target_key: str | None,
    linked_scenario_id_pub: str | None,
    linked_target_id_pub: str | None,
    impact_hint: float | None,
    urgency_hint: float | None,
    due_date: date | None,
    action_summary_vi: str,
    action_steps_vi: list[str],
) -> tuple[
    DecisionEvidenceBundle,
    DecisionRankingBreakdown,
    DecisionActionPlan,
    str | None,
    str | None,
    str,
    int | None,
    int | None,
    int | None,
]:
    win_start_date: date | None = None
    win_end_date: date | None = None
    try:
        active_src = _resolve_source(resolve_analytics_repository(settings))
        if active_src.available_date_range is not None:
            win_end_date = active_src.available_date_range.end_date
            win_start_date = win_end_date - timedelta(days=max(1, int(scope_filters.window_days)) - 1)
    except Exception:
        win_start_date = None
        win_end_date = None

    ctx = load_scenario_baseline_context(
        settings,
        session=session,
        current_user=current_user,
        filters=ScenarioScopeFilters(
            start_date=win_start_date,
            end_date=win_end_date,
            category=scope_filters.category,
            product_id=scope_filters.external_product_id,
            location_id=scope_filters.location_id,
        ),
    )

    # Pull optional alert info safely from existing recommendations context
    alert_severity: str | None = None
    alert_type: str | None = None
    on_hand_qty: int | None = ctx.baseline.passive_inventory_on_hand_units
    reorder_pt: int | None = None
    est_days_cover: float | None = None
    notes: list[str] = [
        f"Phạm vi số liệu nền: {ctx.scope_summary_vi}.",
    ]
    if ctx.active_snapshot_id:
        notes.append(f"Chốt theo phiên dữ liệu {ctx.active_snapshot_id}.")

    if source_alert_target_key:
        try:
            repo = resolve_analytics_repository(settings)
            inv_ctx = load_inventory_decision_context(session, source_namespace=source_namespace)
            ov = build_recommendations_overview(
                repo,
                window_days=scope_filters.window_days,
                category=scope_filters.category,
                q=scope_filters.external_product_id,
                inventory_ctx=inv_ctx,
                settings=settings,
            )
            matched_alert = next(
                (a for a in ov.product_alerts if a.target_key == source_alert_target_key),
                None,
            )
            if matched_alert is not None:
                alert_severity = matched_alert.severity
                alert_type = matched_alert.alert_type
                on_hand_qty = matched_alert.on_hand_quantity
                reorder_pt = matched_alert.reorder_point
                est_days_cover = matched_alert.estimated_days_of_cover
                notes.append(
                    f"Liên kết cảnh báo {matched_alert.alert_label} cho {matched_alert.product_name} "
                    f"(bán {matched_alert.units_sold_in_window} sản phẩm trong kỳ)."
                )
        except Exception:
            notes.append(f"Tham chiếu cảnh báo {source_alert_target_key}.")

    scen_db_id: int | None = None
    scen_ver_num: int | None = None
    scen_name: str | None = None
    scen_proj_rev: int | None = None
    scen_delta_pct: float | None = None
    if linked_scenario_id_pub:
        scen_row = session.scalar(
            select(WhatIfScenario).where(
                WhatIfScenario.source_namespace == source_namespace,
                WhatIfScenario.public_id == linked_scenario_id_pub,
                WhatIfScenario.status == "ACTIVE",
            )
        )
        if scen_row is None:
            raise DecisionValidationError("Không tìm thấy phương án mô phỏng được chọn.")
        if ctx.scope.enforced and not ctx.scope.has_all_access:
            if scen_row.scope_mode == "ALL_LOCATIONS" or scen_row.location_id not in ctx.scope.allowed_location_public_ids:
                raise DecisionProposalAccessDeniedError(
                    "Không thể gắn phương án mô phỏng ngoài phạm vi chi nhánh được cấp quyền."
                )
        scen_ver = session.scalar(
            select(WhatIfScenarioVersion)
            .where(WhatIfScenarioVersion.scenario_id == scen_row.id)
            .order_by(WhatIfScenarioVersion.version_number.desc())
        )
        scen_db_id = int(scen_row.id)
        scen_ver_num = int(scen_row.current_version)
        scen_name = scen_row.scenario_name
        if scen_ver is not None:
            comp = ScenarioComputationResult.model_validate_json(scen_ver.computed_results_json)
            scen_proj_rev = comp.base_case.projected_revenue_vnd
            scen_delta_pct = comp.base_case.revenue_delta_pct
            notes.append(
                f"Liên kết phương án mô phỏng '{scen_row.scenario_name}' (v{scen_row.current_version})."
            )

    tgt_db_id: int | None = None
    tgt_title: str | None = None
    tgt_rev: int | None = None
    if linked_target_id_pub:
        tgt_row = session.scalar(
            select(BusinessTarget).where(
                BusinessTarget.source_namespace == source_namespace,
                BusinessTarget.public_id == linked_target_id_pub,
                BusinessTarget.status == "ACTIVE",
            )
        )
        if tgt_row is None:
            raise DecisionValidationError("Không tìm thấy mục tiêu doanh thu được chọn.")
        if ctx.scope.enforced and not ctx.scope.has_all_access:
            if tgt_row.location_id is None or tgt_row.location_id not in ctx.scope.allowed_location_public_ids:
                raise DecisionProposalAccessDeniedError(
                    "Không thể gắn mục tiêu doanh thu ngoài phạm vi chi nhánh được cấp quyền."
                )
        tgt_db_id = int(tgt_row.id)
        tgt_title = tgt_row.title
        tgt_rev = int(tgt_row.target_revenue_vnd)
        notes.append(f"Đối chiếu mục tiêu doanh thu '{tgt_row.title}'.")

    ranking = compute_decision_ranking(
        proposal_type=proposal_type,
        window_days=scope_filters.window_days,
        observed_days=ctx.baseline.observed_days,
        baseline_revenue_vnd=ctx.baseline.baseline_revenue_vnd,
        alert_severity=alert_severity,
        estimated_days_of_cover=est_days_cover,
        scenario_delta_pct=scen_delta_pct,
        target_revenue_vnd=tgt_rev,
        due_date=due_date,
        unmapped_location_warning=ctx.baseline.unmapped_location_warning,
        impact_hint=impact_hint,
        urgency_hint=urgency_hint,
        has_scenario=scen_db_id is not None,
        has_target=tgt_db_id is not None,
        has_alert=bool(source_alert_target_key),
        snapshot_present=bool(ctx.active_snapshot_id),
    )

    evidence = DecisionEvidenceBundle(
        snapshot_id=ctx.active_snapshot_id,
        source_fingerprint=ctx.active_source_fingerprint,
        window_days=scope_filters.window_days,
        baseline_revenue_vnd=ctx.baseline.baseline_revenue_vnd,
        baseline_orders=ctx.baseline.baseline_orders,
        baseline_units=ctx.baseline.baseline_units,
        observed_days=ctx.baseline.observed_days,
        alert_target_key=source_alert_target_key,
        alert_type=alert_type,
        alert_severity=alert_severity,
        on_hand_quantity=on_hand_qty,
        reorder_point=reorder_pt,
        estimated_days_of_cover=est_days_cover,
        linked_scenario_id=linked_scenario_id_pub,
        linked_scenario_name=scen_name,
        linked_scenario_version=scen_ver_num,
        linked_scenario_projected_revenue_vnd=scen_proj_rev,
        linked_scenario_delta_pct=scen_delta_pct,
        linked_target_id=linked_target_id_pub,
        linked_target_title=tgt_title,
        linked_target_revenue_vnd=tgt_rev,
        evidence_notes_vi=notes,
    )

    exec_mode = _resolve_execution_mode(proposal_type)
    cap_ready = exec_mode == "MANUAL_TASK_EXECUTION"
    blocking_reason = (
        None
        if cap_ready
        else (
            "Loại đề xuất tham mưu nhập hàng / chiến dịch tiếp thị không tự động phát lệnh trực tiếp từ Bàn Quyết định; "
            "vui lòng lập phiếu tại phân hệ Bổ sung Tồn kho, Mua hàng hoặc Tiếp thị & Khuyến mãi."
        )
    )
    steps_clean = action_steps_vi or [action_summary_vi]
    action_plan = DecisionActionPlan(
        execution_mode=exec_mode,
        summary_vi=action_summary_vi,
        steps_vi=steps_clean,
        capability_ready=cap_ready,
        blocking_reason_vi=blocking_reason,
    )

    return (
        evidence,
        ranking,
        action_plan,
        ctx.active_snapshot_id,
        ctx.active_source_fingerprint,
        ctx.scope_summary_vi,
        scen_db_id,
        scen_ver_num,
        tgt_db_id,
    )


def _record_audit(
    session: Session,
    *,
    source_namespace: str,
    proposal: DecisionProposal,
    event_type: str,
    actor_user_id: int | None,
    previous_status: str | None,
    new_status: str | None,
    note: str | None = None,
    idempotency_key: str | None = None,
    metadata: dict[str, Any] | None = None,
    now: datetime,
) -> None:
    ev = DecisionAuditEvent(
        public_id=_gen_id("daud"),
        source_namespace=source_namespace,
        proposal_id=int(proposal.id),
        proposal_version_number=int(proposal.current_version),
        event_type=event_type,
        actor_user_id=actor_user_id,
        idempotency_key=idempotency_key,
        previous_status=previous_status,
        new_status=new_status,
        note=note,
        metadata_json=json.dumps(metadata or {}, ensure_ascii=False),
        created_at=now,
    )
    session.add(ev)


def _serialize_outcome(
    row: DecisionOutcomeEvaluation,
    *,
    users_map: dict[int, AuthUser],
) -> DecisionOutcomeEvaluationItem:
    metrics_before = DecisionWindowMetrics.model_validate_json(row.metrics_before_json)
    metrics_after = DecisionWindowMetrics.model_validate_json(row.metrics_after_json)
    delta_summary = DecisionOutcomeDeltaSummary.model_validate_json(row.delta_summary_json)
    raw_conf = json.loads(row.confounders_json)
    confounders = [DecisionConfounderItem.model_validate(item) for item in raw_conf]
    ev_user = users_map.get(int(row.evaluated_by_user_id)) if row.evaluated_by_user_id else None
    return DecisionOutcomeEvaluationItem(
        outcome_id=row.public_id,
        proposal_id=row.proposal.public_id,
        proposal_version_number=row.proposal_version_number,
        execution_status=row.execution_status,  # type: ignore[arg-type]
        adherence_pct=float(row.adherence_pct),
        window_days=row.window_days,  # type: ignore[arg-type]
        evaluation_status=row.evaluation_status,  # type: ignore[arg-type]
        evaluated_snapshot_id=row.evaluated_snapshot_id,
        metrics_before=metrics_before,
        metrics_after=metrics_after,
        delta_summary=delta_summary,
        attribution_type="OBSERVATIONAL_BEFORE_AFTER_ONLY",
        causal_claim_allowed=False,
        causal_design_status="DEFERRED_TO_CAUSAL_64",
        causal_disclosure_vi=CAUSAL_DISCLOSURE_VI,
        confounders=confounders,
        outcome_verdict=row.outcome_verdict,  # type: ignore[arg-type]
        feedback_summary=row.feedback_summary,
        lessons_learned=row.lessons_learned,
        evaluated_by_username=ev_user.username if ev_user else None,
        evaluated_at=row.evaluated_at,
    )


def _serialize_proposal_summary(
    row: DecisionProposal,
    *,
    active_ver: DecisionProposalVersion,
    active_snapshot_id: str | None,
    users_map: dict[int, AuthUser],
    loc_map: dict[str, OrgLocation],
    scen_pub_map: dict[int, tuple[str, str]],
    tgt_pub_map: dict[int, tuple[str, str]],
    task_map: dict[int, AlertOperationalTask],
) -> DecisionProposalSummaryItem:
    rank = DecisionRankingBreakdown.model_validate_json(active_ver.ranking_score_json)
    proposer = users_map.get(int(row.proposer_user_id))
    assignee = users_map.get(int(row.assignee_user_id)) if row.assignee_user_id else None
    decider = users_map.get(int(row.decided_by_user_id)) if row.decided_by_user_id else None
    loc_row = loc_map.get(row.location_public_id) if row.location_public_id else None
    linked_task = task_map.get(int(row.linked_task_id)) if row.linked_task_id else None
    scen_info = scen_pub_map.get(int(row.linked_scenario_id)) if row.linked_scenario_id else None
    tgt_info = tgt_pub_map.get(int(row.linked_target_id)) if row.linked_target_id else None

    scope_parts: list[str] = []
    scope_parts.append(loc_row.location_name if loc_row else "Toàn hệ thống")
    if row.category:
        scope_parts.append(f"Danh mục: {row.category}")
    if row.external_product_id:
        scope_parts.append(f"Mã SP: {row.external_product_id}")

    is_stale = bool(
        active_snapshot_id
        and row.pinned_snapshot_id
        and row.pinned_snapshot_id != active_snapshot_id
    )
    out_row = row.outcome_evaluation
    return DecisionProposalSummaryItem(
        proposal_id=row.public_id,
        proposal_code=row.proposal_code,
        title=row.title,
        summary=row.summary,
        proposal_type=row.proposal_type,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        execution_mode=row.execution_mode,  # type: ignore[arg-type]
        scope_mode=row.scope_mode,  # type: ignore[arg-type]
        location_id=row.location_public_id,
        location_name=loc_row.location_name if loc_row else None,
        scope_summary_vi=" · ".join(scope_parts),
        current_version=row.current_version,
        pinned_snapshot_id=row.pinned_snapshot_id,
        active_snapshot_id=active_snapshot_id,
        is_evidence_stale=is_stale,
        priority_score=rank.priority_score,
        priority_tier=rank.priority_tier,
        risk_level=rank.risk_level,
        proposer_username=proposer.username if proposer else None,
        proposer_display_name=proposer.display_name if proposer else None,
        assignee_user_id=row.assignee_user_id,
        assignee_username=assignee.username if assignee else None,
        assignee_display_name=assignee.display_name if assignee else None,
        decided_by_display_name=decider.display_name if decider else None,
        decided_at=row.decided_at,
        decision_reason=row.decision_reason,
        due_date=row.due_date,
        source_alert_target_key=row.source_alert_target_key,
        category=row.category,
        external_product_id=row.external_product_id,
        linked_scenario_id=scen_info[0] if scen_info else None,
        linked_scenario_name=scen_info[1] if scen_info else None,
        linked_target_id=tgt_info[0] if tgt_info else None,
        linked_target_title=tgt_info[1] if tgt_info else None,
        linked_task_id=linked_task.public_id if linked_task else None,
        linked_task_title=linked_task.title if linked_task else None,
        linked_task_status=linked_task.status if linked_task else None,
        action_executed_at=row.action_executed_at,
        has_outcome=out_row is not None,
        execution_status=out_row.execution_status if out_row else None,  # type: ignore[arg-type]
        outcome_verdict=out_row.outcome_verdict if out_row else None,  # type: ignore[arg-type]
        outcome_evaluated_at=out_row.evaluated_at if out_row else None,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _serialize_proposal_detail(
    session: Session,
    row: DecisionProposal,
    *,
    active_snapshot_id: str | None,
) -> DecisionProposalDetailResponse:
    versions = sorted(row.versions, key=lambda v: v.version_number, reverse=True)
    audits = sorted(row.audit_events, key=lambda a: a.id, reverse=True)

    user_ids: set[int] = {int(row.proposer_user_id)}
    for uid in (row.assignee_user_id, row.decided_by_user_id, row.action_executed_by_user_id):
        if uid is not None:
            user_ids.add(int(uid))
    for v in versions:
        if v.created_by_user_id is not None:
            user_ids.add(int(v.created_by_user_id))
    for a in audits:
        if a.actor_user_id is not None:
            user_ids.add(int(a.actor_user_id))
    if row.outcome_evaluation and row.outcome_evaluation.evaluated_by_user_id:
        user_ids.add(int(row.outcome_evaluation.evaluated_by_user_id))

    users_map = _load_users_map(session, user_ids)
    loc_map = _load_locations_map(session, row.source_namespace)

    scen_pub_map: dict[int, tuple[str, str]] = {}
    if row.linked_scenario_id is not None:
        srow = session.execute(
            select(WhatIfScenario.public_id, WhatIfScenario.scenario_name).where(
                WhatIfScenario.id == row.linked_scenario_id
            )
        ).one_or_none()
        if srow:
            scen_pub_map[int(row.linked_scenario_id)] = (str(srow[0]), str(srow[1]))

    tgt_pub_map: dict[int, tuple[str, str]] = {}
    if row.linked_target_id is not None:
        trow_info = session.execute(
            select(BusinessTarget.public_id, BusinessTarget.title).where(
                BusinessTarget.id == row.linked_target_id
            )
        ).one_or_none()
        if trow_info:
            tgt_pub_map[int(row.linked_target_id)] = (str(trow_info[0]), str(trow_info[1]))

    task_map: dict[int, AlertOperationalTask] = {}
    if row.linked_task_id is not None:
        trow = session.scalar(
            select(AlertOperationalTask).where(AlertOperationalTask.id == row.linked_task_id)
        )
        if trow is not None:
            task_map[int(row.linked_task_id)] = trow

    summary = _serialize_proposal_summary(
        row,
        active_ver=versions[0],
        active_snapshot_id=active_snapshot_id,
        users_map=users_map,
        loc_map=loc_map,
        scen_pub_map=scen_pub_map,
        tgt_pub_map=tgt_pub_map,
        task_map=task_map,
    )

    ver_items = [
        DecisionProposalVersionItem(
            version_id=v.public_id,
            version_number=v.version_number,
            pinned_snapshot_id=v.pinned_snapshot_id,
            pinned_source_fingerprint=v.pinned_source_fingerprint,
            scope_filters=DecisionScopeFilters.model_validate_json(v.scope_filters_json),
            evidence_bundle=DecisionEvidenceBundle.model_validate_json(v.evidence_bundle_json),
            ranking_score=DecisionRankingBreakdown.model_validate_json(v.ranking_score_json),
            action_plan=DecisionActionPlan.model_validate_json(v.action_plan_json),
            change_note=v.change_note,
            created_by_username=users_map[int(v.created_by_user_id)].username
            if v.created_by_user_id and int(v.created_by_user_id) in users_map
            else None,
            created_at=v.created_at,
        )
        for v in versions
    ]
    audit_items = [
        DecisionAuditEventItem(
            event_id=a.public_id,
            proposal_version_number=a.proposal_version_number,
            event_type=a.event_type,
            actor_username=users_map[int(a.actor_user_id)].username
            if a.actor_user_id and int(a.actor_user_id) in users_map
            else None,
            actor_display_name=users_map[int(a.actor_user_id)].display_name
            if a.actor_user_id and int(a.actor_user_id) in users_map
            else None,
            previous_status=a.previous_status,
            new_status=a.new_status,
            note=a.note,
            created_at=a.created_at,
        )
        for a in audits
    ]

    outcome_item = (
        _serialize_outcome(row.outcome_evaluation, users_map=users_map)
        if row.outcome_evaluation is not None
        else None
    )
    stale_warn = (
        "Dữ liệu căn cứ của đề xuất đang thuộc phiên chụp cũ hơn dữ liệu hiện hành; cần tạo phiên bản mới làm mới căn cứ trước khi phê duyệt."
        if summary.is_evidence_stale
        else None
    )
    return DecisionProposalDetailResponse(
        proposal=summary,
        active_version=ver_items[0],
        versions=ver_items,
        audit_events=audit_items,
        outcome=outcome_item,
        stale_evidence_warning_vi=stale_warn,
        acknowledge_vs_approval_note_vi=ACKNOWLEDGE_VS_APPROVAL_NOTE_VI,
    )


def _load_proposal_by_public_id(
    session: Session,
    *,
    source_namespace: str,
    proposal_id: str,
    for_update: bool = False,
) -> DecisionProposal:
    stmt = (
        select(DecisionProposal)
        .options(
            joinedload(DecisionProposal.versions),
            joinedload(DecisionProposal.audit_events),
            joinedload(DecisionProposal.outcome_evaluation),
        )
        .where(
            DecisionProposal.source_namespace == source_namespace,
            DecisionProposal.public_id == proposal_id,
        )
    )
    stmt = stmt.execution_options(populate_existing=True)
    if for_update:
        stmt = stmt.with_for_update(of=DecisionProposal)
    row = session.execute(stmt).scalars().unique().one_or_none()
    if row is None:
        raise DecisionProposalNotFoundError()
    return row


def _reload_proposal_after_commit(
    session: Session,
    *,
    source_namespace: str,
    proposal_id: str,
) -> DecisionProposal:
    pid = str(proposal_id)
    session.expire_all()
    return _load_proposal_by_public_id(
        session, source_namespace=source_namespace, proposal_id=pid
    )


def get_decision_workspace(
    settings: Settings,
    current_user: AuthUserPublic,
    *,
    location_id: str | None = None,
) -> DecisionWorkspaceResponse:
    _require_db(settings)
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace
    norm_loc = location_id.strip() if location_id and location_id.strip() else None

    with session_scope(settings) as session:
        ctx = load_scenario_baseline_context(
            settings,
            session=session,
            current_user=current_user,
            filters=ScenarioScopeFilters(),
        )
        if norm_loc:
            assert_location_id_permitted(ctx.scope, norm_loc)
        rows = (
            session.execute(
                select(DecisionProposal)
                .options(
                    joinedload(DecisionProposal.versions),
                    joinedload(DecisionProposal.outcome_evaluation),
                )
                .where(DecisionProposal.source_namespace == source_ns)
                .order_by(DecisionProposal.updated_at.desc())
            )
            .scalars()
            .unique()
            .all()
        )
        visible_rows: list[DecisionProposal] = []
        user_ids: set[int] = set()
        scen_ids: set[int] = set()
        tgt_ids: set[int] = set()
        task_ids: set[int] = set()
        for r in rows:
            if ctx.scope.enforced and not ctx.scope.has_all_access:
                if r.scope_mode == "ALL_LOCATIONS" or r.location_public_id not in ctx.scope.allowed_location_public_ids:
                    continue
            if norm_loc and r.location_public_id != norm_loc:
                continue
            visible_rows.append(r)
            user_ids.add(int(r.proposer_user_id))
            if r.assignee_user_id:
                user_ids.add(int(r.assignee_user_id))
            if r.decided_by_user_id:
                user_ids.add(int(r.decided_by_user_id))
            if r.linked_scenario_id:
                scen_ids.add(int(r.linked_scenario_id))
            if r.linked_target_id:
                tgt_ids.add(int(r.linked_target_id))
            if r.linked_task_id:
                task_ids.add(int(r.linked_task_id))

        users_map = _load_users_map(session, user_ids)
        loc_map = _load_locations_map(session, source_ns)

        scen_pub_map: dict[int, tuple[str, str]] = {}
        if scen_ids:
            for sid_pk, spub, sname in session.execute(
                select(
                    WhatIfScenario.id,
                    WhatIfScenario.public_id,
                    WhatIfScenario.scenario_name,
                ).where(WhatIfScenario.id.in_(scen_ids))
            ).all():
                scen_pub_map[int(sid_pk)] = (str(spub), str(sname))

        tgt_pub_map: dict[int, tuple[str, str]] = {}
        if tgt_ids:
            for tid_pk, tpub, ttitle in session.execute(
                select(
                    BusinessTarget.id,
                    BusinessTarget.public_id,
                    BusinessTarget.title,
                ).where(BusinessTarget.id.in_(tgt_ids))
            ).all():
                tgt_pub_map[int(tid_pk)] = (str(tpub), str(ttitle))

        task_map: dict[int, AlertOperationalTask] = {}
        if task_ids:
            for trow in session.scalars(
                select(AlertOperationalTask).where(AlertOperationalTask.id.in_(task_ids))
            ).all():
                task_map[int(trow.id)] = trow

        summaries = [
            _serialize_proposal_summary(
                r,
                active_ver=sorted(r.versions, key=lambda v: v.version_number, reverse=True)[0],
                active_snapshot_id=ctx.active_snapshot_id,
                users_map=users_map,
                loc_map=loc_map,
                scen_pub_map=scen_pub_map,
                tgt_pub_map=tgt_pub_map,
                task_map=task_map,
            )
            for r in visible_rows
            if r.versions
        ]

        # Assignee options (exclude viewer, enforce scope for SCOPED actor)
        candidate_users = session.scalars(
            select(AuthUser)
            .where(AuthUser.is_active.is_(True), AuthUser.role != "viewer")
            .order_by(AuthUser.display_name.asc())
        ).all()
        permitted_user_ids_in_scope: set[int] | None = None
        if ctx.scope.enforced and not ctx.scope.has_all_access:
            mem_rows = session.scalars(
                select(UserLocationMembership.user_id).where(
                    UserLocationMembership.source_namespace == source_ns,
                    UserLocationMembership.location_id.in_(ctx.scope.allowed_location_ids or [-1]),
                    UserLocationMembership.is_active.is_(True),
                )
            ).all()
            permitted_user_ids_in_scope = {int(uid) for uid in mem_rows}

        assignees = [
            DecisionAssigneeOption(
                user_id=int(u.id),
                username=u.username,
                display_name=u.display_name,
                role=u.role,
                location_access_mode=u.location_access_mode,
            )
            for u in candidate_users
            if (
                permitted_user_ids_in_scope is None
                or u.is_admin
                or u.location_access_mode == "ALL_LOCATIONS"
                or int(u.id) in permitted_user_ids_in_scope
            )
        ]

        # Scenario options visible to user
        scen_rows = session.scalars(
            select(WhatIfScenario)
            .where(WhatIfScenario.source_namespace == source_ns, WhatIfScenario.status == "ACTIVE")
            .order_by(WhatIfScenario.updated_at.desc())
        ).all()
        scen_options: list[DecisionScenarioOption] = []
        for s in scen_rows:
            if ctx.scope.enforced and not ctx.scope.has_all_access:
                if s.scope_mode == "ALL_LOCATIONS" or s.location_id not in ctx.scope.allowed_location_public_ids:
                    continue
            if not (
                s.owner_user_id == current_user.id
                or (s.share_mode == "ROLES" and current_user.role in json.loads(s.shared_roles_json))
                or (s.share_mode == "USERS" and current_user.id in json.loads(s.shared_user_ids_json))
            ):
                continue
            s_ver = session.scalar(
                select(WhatIfScenarioVersion)
                .where(WhatIfScenarioVersion.scenario_id == s.id)
                .order_by(WhatIfScenarioVersion.version_number.desc())
            )
            if s_ver is None:
                continue
            comp = ScenarioComputationResult.model_validate_json(s_ver.computed_results_json)
            s_loc = loc_map.get(s.location_id).location_name if s.location_id and s.location_id in loc_map else "Toàn hệ thống"
            scen_options.append(
                DecisionScenarioOption(
                    scenario_id=s.public_id,
                    scenario_name=s.scenario_name,
                    current_version=s.current_version,
                    scope_summary_vi=s_loc,
                    base_projected_revenue_vnd=comp.base_case.projected_revenue_vnd,
                )
            )

        # Target options visible to user
        tgt_rows = session.scalars(
            select(BusinessTarget)
            .where(BusinessTarget.source_namespace == source_ns, BusinessTarget.status == "ACTIVE")
            .order_by(BusinessTarget.period_end.desc())
        ).all()
        tgt_options: list[DecisionTargetOption] = []
        for t in tgt_rows:
            if ctx.scope.enforced and not ctx.scope.has_all_access:
                if t.location_id is None or t.location_id not in ctx.scope.allowed_location_public_ids:
                    continue
            tgt_options.append(
                DecisionTargetOption(
                    target_id=t.public_id,
                    title=t.title,
                    period_start=t.period_start,
                    period_end=t.period_end,
                    target_revenue_vnd=int(t.target_revenue_vnd),
                    location_id=t.location_id,
                )
            )

        pending_cnt = sum(1 for item in summaries if item.status == "PENDING_APPROVAL")
        approved_cnt = sum(1 for item in summaries if item.status == "APPROVED")
        out_cnt = sum(1 for item in summaries if item.has_outcome)

        response = DecisionWorkspaceResponse(
            source_namespace=source_ns,
            active_snapshot_id=ctx.active_snapshot_id,
            can_propose="decisions:propose" in current_user.permissions,
            can_approve="decisions:approve" in current_user.permissions,
            can_manage_tasks="alerts:triage" in current_user.permissions,
            acknowledge_vs_approval_note_vi=ACKNOWLEDGE_VS_APPROVAL_NOTE_VI,
            pending_approval_count=pending_cnt,
            approved_count=approved_cnt,
            outcomes_recorded_count=out_cnt,
            proposals=summaries,
            assignee_options=assignees,
            scenario_options=scen_options[:20],
            target_options=tgt_options[:20],
            location_options=ctx.filter_options.locations,
            category_options=ctx.filter_options.categories,
            product_options=ctx.filter_options.products[:60],
        )
        return hide_cost(current_user, response)


def get_decision_overview_summary(
    settings: Settings,
    current_user: AuthUserPublic,
    *,
    location_id: str | None = None,
) -> DecisionOverviewSummaryResponse:
    if not settings.database_url.strip():
        return DecisionOverviewSummaryResponse(causal_note_vi=CAUSAL_DISCLOSURE_VI)

    ws = get_decision_workspace(settings, current_user)
    filtered = ws.proposals
    if location_id:
        filtered = [p for p in filtered if p.location_id == location_id]

    pending_cnt = sum(1 for p in filtered if p.status == "PENDING_APPROVAL")
    approved_cnt = sum(1 for p in filtered if p.status == "APPROVED")
    stale_cnt = sum(
        1 for p in filtered if p.status in ("DRAFT", "PENDING_APPROVAL") and p.is_evidence_stale
    )
    outcomes = [p for p in filtered if p.has_outcome and p.outcome_evaluated_at is not None]
    outcomes.sort(key=lambda p: p.outcome_evaluated_at or p.updated_at, reverse=True)
    latest_out = outcomes[0] if outcomes else None

    active_candidates = [
        p for p in filtered if p.status in ("PENDING_APPROVAL", "APPROVED", "DRAFT")
    ]
    active_candidates.sort(
        key=lambda p: (
            0 if p.status == "PENDING_APPROVAL" else (1 if p.status == "APPROVED" else 2),
            -p.priority_score,
        )
    )

    return DecisionOverviewSummaryResponse(
        active_snapshot_id=ws.active_snapshot_id,
        pending_approval_count=pending_cnt,
        approved_count=approved_cnt,
        outcomes_recorded_count=len(outcomes),
        stale_pending_count=stale_cnt,
        top_proposals=active_candidates[:4],
        latest_outcome_at=latest_out.outcome_evaluated_at if latest_out else None,
        latest_outcome_verdict=latest_out.outcome_verdict if latest_out else None,
        latest_outcome_proposal_id=latest_out.proposal_id if latest_out else None,
        latest_outcome_proposal_title=latest_out.title if latest_out else None,
        causal_note_vi=CAUSAL_DISCLOSURE_VI,
    )


def create_decision_proposal(
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateDecisionProposalRequest,
) -> DecisionProposalDetailResponse:
    _require_db(settings)
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace
    now = _utc_now()

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=source_ns,
        )
        loc_pub = payload.scope_filters.location_id
        if scope.enforced and not scope.has_all_access:
            if loc_pub is None:
                if len(scope.allowed_location_public_ids) == 1:
                    loc_pub = scope.allowed_location_public_ids[0]
                else:
                    raise DecisionProposalAccessDeniedError(
                        "Tài khoản giới hạn theo chi nhánh cần chọn cụ thể chi nhánh được phân quyền khi lập đề xuất."
                    )
            elif loc_pub not in scope.allowed_location_public_ids:
                raise DecisionProposalAccessDeniedError(
                    "Bạn không có quyền lập đề xuất cho chi nhánh ngoài phạm vi phụ trách."
                )

        normalized_filters = DecisionScopeFilters(
            location_id=loc_pub,
            category=payload.scope_filters.category,
            external_product_id=payload.scope_filters.external_product_id,
            window_days=payload.scope_filters.window_days,
        )

        loc_map = _load_locations_map(session, source_ns)
        loc_row = loc_map.get(loc_pub) if loc_pub else None
        if loc_pub and loc_row is None:
            raise DecisionValidationError("Không tìm thấy chi nhánh được chọn.")

        assignee = _validate_proposal_assignee(
            session,
            assignee_user_id=payload.assignee_user_id,
            location_row=loc_row,
        )

        (
            evidence,
            ranking,
            action_plan,
            pinned_snap,
            pinned_fp,
            _,
            scen_db_id,
            scen_ver_num,
            tgt_db_id,
        ) = _build_evidence_and_rank_for_version(
            settings,
            session=session,
            current_user=current_user,
            source_namespace=source_ns,
            proposal_type=payload.proposal_type,
            scope_filters=normalized_filters,
            source_alert_target_key=payload.source_alert_target_key,
            linked_scenario_id_pub=payload.linked_scenario_id,
            linked_target_id_pub=payload.linked_target_id,
            impact_hint=payload.impact_hint,
            urgency_hint=payload.urgency_hint,
            due_date=payload.due_date,
            action_summary_vi=payload.action_summary_vi,
            action_steps_vi=payload.action_steps_vi,
        )

        if payload.approve_immediately and "decisions:approve" not in current_user.permissions:
            raise DecisionProposalAccessDeniedError(
                "Tài khoản hiện tại không có quyền ban hành và phê duyệt trực tiếp quyết định."
            )

        if payload.approve_immediately:
            init_status: DecisionProposalStatus = "APPROVED"
        elif payload.submit_immediately:
            init_status = "PENDING_APPROVAL"
        else:
            init_status = "DRAFT"
        scope_mode = "SCOPED" if loc_pub is not None else "ALL_LOCATIONS"

        proposal = DecisionProposal(
            public_id=_gen_id("dprop"),
            source_namespace=source_ns,
            proposal_code=_gen_proposal_code(),
            title=payload.title,
            summary=payload.summary,
            proposal_type=payload.proposal_type,
            status=init_status,
            execution_mode=action_plan.execution_mode,
            scope_mode=scope_mode,
            location_public_id=loc_pub,
            category=normalized_filters.category,
            external_product_id=normalized_filters.external_product_id,
            source_alert_target_key=payload.source_alert_target_key,
            linked_scenario_id=scen_db_id,
            linked_scenario_version=scen_ver_num,
            linked_target_id=tgt_db_id,
            current_version=1,
            pinned_snapshot_id=pinned_snap,
            pinned_source_fingerprint=pinned_fp,
            proposer_user_id=current_user.id,
            assignee_user_id=int(assignee.id) if assignee else None,
            due_date=payload.due_date,
            decided_by_user_id=current_user.id if payload.approve_immediately else None,
            decided_at=now if payload.approve_immediately else None,
            decision_reason=(
                "Ban hành và phê duyệt trực tiếp bởi người có thẩm quyền."
                if payload.approve_immediately
                else None
            ),
            created_at=now,
            updated_at=now,
        )
        session.add(proposal)
        session.flush()

        ver = DecisionProposalVersion(
            public_id=_gen_id("dpver"),
            proposal_id=int(proposal.id),
            version_number=1,
            scope_filters_json=normalized_filters.model_dump_json(),
            evidence_bundle_json=evidence.model_dump_json(),
            ranking_score_json=ranking.model_dump_json(),
            action_plan_json=action_plan.model_dump_json(),
            pinned_snapshot_id=pinned_snap,
            pinned_source_fingerprint=pinned_fp,
            change_note="Khởi tạo quyết định phiên bản v1",
            created_by_user_id=current_user.id,
            created_at=now,
        )
        session.add(ver)

        _record_audit(
            session,
            source_namespace=source_ns,
            proposal=proposal,
            event_type="CREATED",
            actor_user_id=current_user.id,
            previous_status=None,
            new_status=init_status,
            note=(
                "Ban hành và phê duyệt trực tiếp quyết định."
                if init_status == "APPROVED"
                else (
                    "Tạo đề xuất và gửi chờ phê duyệt."
                    if init_status == "PENDING_APPROVAL"
                    else "Lưu bản nháp đề xuất ban đầu."
                )
            ),
            now=now,
        )
        if payload.approve_immediately:
            if (
                payload.create_operational_task
                and action_plan.execution_mode == "MANUAL_TASK_EXECUTION"
            ):
                try:
                    created_task = create_operational_task(
                        session,
                        settings=settings,
                        current_user=current_user,
                        payload=CreateOperationalTaskRequest(
                            title=f"Thực thi quyết định: {proposal.title}"[:200],
                            description=proposal.summary or proposal.decision_reason,
                            priority="HIGH",
                            assignee_user_id=proposal.assignee_user_id,
                            due_date=payload.due_date,
                            location_public_id=proposal.location_public_id,
                            source_module="DECISIONS",
                            source_ref_id=proposal.public_id,
                            source_link_path=f"/decisions?tab=proposals&proposal_id={proposal.public_id}",
                            source_link_label_vi="Mở đề xuất quyết định",
                        ),
                        commit=False,
                    )
                except AlertValidationError as exc:
                    raise DecisionValidationError(str(exc.message)) from exc

                task_row = session.scalar(
                    select(AlertOperationalTask).where(
                        AlertOperationalTask.public_id == created_task.task_id
                    )
                )
                if task_row is not None:
                    proposal.linked_task_id = int(task_row.id)
                    proposal.action_executed_at = now
                    proposal.action_executed_by_user_id = current_user.id

            _record_audit(
                session,
                source_namespace=source_ns,
                proposal=proposal,
                event_type="APPROVED",
                actor_user_id=current_user.id,
                previous_status="DRAFT",
                new_status="APPROVED",
                note="Phê duyệt trực tiếp ngay khi ban hành.",
                metadata={
                    "direct_approval": True,
                    "create_operational_task": bool(
                        payload.create_operational_task
                        and action_plan.execution_mode == "MANUAL_TASK_EXECUTION"
                    ),
                    "linked_task_id": proposal.linked_task_id,
                },
                now=now,
            )
            if proposal.linked_task_id is not None:
                _record_audit(
                    session,
                    source_namespace=source_ns,
                    proposal=proposal,
                    event_type="ACTION_EXECUTED",
                    actor_user_id=current_user.id,
                    previous_status="APPROVED",
                    new_status="APPROVED",
                    note="Tạo công việc vận hành đi kèm khi ban hành quyết định.",
                    metadata={"linked_task_id": proposal.linked_task_id},
                    now=now,
                )
            _record_decision_central_audit(
                session,
                source_namespace=source_ns,
                proposal=proposal,
                current_user=current_user,
                event_action="DECISION_PROPOSAL_APPROVED",
                severity="INFO",
                summary_vi=(
                    f"Ban hành và phê duyệt trực tiếp quyết định {proposal.proposal_code} "
                    f"(v{proposal.current_version})."
                ),
            )
            issue_for_proposal(
                session,
                ns=source_ns,
                actor=current_user,
                proposal=proposal,
                steps_vi=action_plan.steps_vi,
                urgent=(payload.urgency_hint or 0) >= URGENT_HINT,
            )
        if assignee is not None:
            _record_audit(
                session,
                source_namespace=source_ns,
                proposal=proposal,
                event_type="ASSIGNED",
                actor_user_id=current_user.id,
                previous_status=init_status,
                new_status=init_status,
                note=f"Phân công phụ trách cho {assignee.display_name}.",
                now=now,
            )

        session.commit()
        notify_messaging_subscribers()
        refreshed = _reload_proposal_after_commit(
            session, source_namespace=source_ns, proposal_id=proposal.public_id
        )
        return _serialize_proposal_detail(
            session, refreshed, active_snapshot_id=pinned_snap
        )


def get_decision_proposal_detail(
    settings: Settings,
    current_user: AuthUserPublic,
    proposal_id: str,
) -> DecisionProposalDetailResponse:
    _require_db(settings)
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session, current_user=current_user, source_namespace=source_ns
        )
        row = _load_proposal_by_public_id(
            session, source_namespace=source_ns, proposal_id=proposal_id
        )
        _ensure_proposal_scope_accessible(row, scope)
        active_ctx = load_scenario_baseline_context(
            settings, session=session, current_user=current_user, filters=ScenarioScopeFilters()
        )
        return hide_cost(
            current_user,
            _serialize_proposal_detail(
                session, row, active_snapshot_id=active_ctx.active_snapshot_id
            ),
        )


def create_proposal_revision(
    settings: Settings,
    current_user: AuthUserPublic,
    proposal_id: str,
    payload: CreateProposalVersionRequest,
) -> DecisionProposalDetailResponse:
    _require_db(settings)
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace
    now = _utc_now()

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session, current_user=current_user, source_namespace=source_ns
        )
        row = _load_proposal_by_public_id(
            session, source_namespace=source_ns, proposal_id=proposal_id, for_update=True
        )
        _ensure_proposal_scope_accessible(row, scope)
        if row.status in ("APPROVED", "CANCELLED", "SUPERSEDED"):
            raise DecisionConflictError(
                "Đề xuất đã phê duyệt hoặc kết thúc không thể sửa bằng phiên bản mới."
            )

        latest_ver = sorted(row.versions, key=lambda v: v.version_number, reverse=True)[0]
        old_filters = DecisionScopeFilters.model_validate_json(latest_ver.scope_filters_json)
        old_action = DecisionActionPlan.model_validate_json(latest_ver.action_plan_json)

        next_filters = payload.scope_filters if payload.scope_filters is not None else old_filters
        if scope.enforced and not scope.has_all_access:
            if next_filters.location_id not in scope.allowed_location_public_ids:
                raise DecisionProposalAccessDeniedError(
                    "Không được chuyển đề xuất sang chi nhánh ngoài phạm vi phụ trách."
                )

        next_scen_pub = payload.linked_scenario_id
        if next_scen_pub is None and row.linked_scenario_id is not None:
            next_scen_pub = session.scalar(
                select(WhatIfScenario.public_id).where(WhatIfScenario.id == row.linked_scenario_id)
            )
        next_tgt_pub = payload.linked_target_id
        if next_tgt_pub is None and row.linked_target_id is not None:
            next_tgt_pub = session.scalar(
                select(BusinessTarget.public_id).where(BusinessTarget.id == row.linked_target_id)
            )

        next_title = payload.title or row.title
        next_summary = payload.summary if payload.summary is not None else row.summary
        next_action_summary = payload.action_summary_vi or old_action.summary_vi
        next_action_steps = payload.action_steps_vi if payload.action_steps_vi is not None else old_action.steps_vi

        (
            evidence,
            ranking,
            action_plan,
            active_snap,
            active_fp,
            _,
            scen_db_id,
            scen_ver_num,
            tgt_db_id,
        ) = _build_evidence_and_rank_for_version(
            settings,
            session=session,
            current_user=current_user,
            source_namespace=source_ns,
            proposal_type=row.proposal_type,  # type: ignore[arg-type]
            scope_filters=next_filters,
            source_alert_target_key=row.source_alert_target_key,
            linked_scenario_id_pub=next_scen_pub,
            linked_target_id_pub=next_tgt_pub,
            impact_hint=payload.impact_hint,
            urgency_hint=payload.urgency_hint,
            due_date=row.due_date,
            action_summary_vi=next_action_summary,
            action_steps_vi=next_action_steps,
        )

        # Keep old snapshot unless explicit rebind_to_active_snapshot or scope changed
        new_snap = active_snap if payload.rebind_to_active_snapshot else row.pinned_snapshot_id
        new_fp = active_fp if payload.rebind_to_active_snapshot else row.pinned_source_fingerprint
        evidence.snapshot_id = new_snap
        evidence.source_fingerprint = new_fp

        new_ver_num = int(row.current_version) + 1
        prev_status = row.status
        next_status = "PENDING_APPROVAL" if row.status == "REJECTED" else row.status

        ver = DecisionProposalVersion(
            public_id=_gen_id("dpver"),
            proposal_id=int(row.id),
            version_number=new_ver_num,
            scope_filters_json=next_filters.model_dump_json(),
            evidence_bundle_json=evidence.model_dump_json(),
            ranking_score_json=ranking.model_dump_json(),
            action_plan_json=action_plan.model_dump_json(),
            pinned_snapshot_id=new_snap,
            pinned_source_fingerprint=new_fp,
            change_note=payload.change_note,
            created_by_user_id=current_user.id,
            created_at=now,
        )
        session.add(ver)

        row.title = next_title
        row.summary = next_summary
        row.location_public_id = next_filters.location_id
        row.scope_mode = "SCOPED" if next_filters.location_id is not None else "ALL_LOCATIONS"
        row.category = next_filters.category
        row.external_product_id = next_filters.external_product_id
        row.linked_scenario_id = scen_db_id
        row.linked_scenario_version = scen_ver_num
        row.linked_target_id = tgt_db_id
        row.current_version = new_ver_num
        row.pinned_snapshot_id = new_snap
        row.pinned_source_fingerprint = new_fp
        row.status = next_status
        row.updated_at = now

        _record_audit(
            session,
            source_namespace=source_ns,
            proposal=row,
            event_type="VERSION_CREATED",
            actor_user_id=current_user.id,
            previous_status=prev_status,
            new_status=next_status,
            note=f"Tạo phiên bản v{new_ver_num}: {payload.change_note}",
            metadata={"rebind_to_active_snapshot": payload.rebind_to_active_snapshot},
            now=now,
        )
        session.commit()
        refreshed = _reload_proposal_after_commit(
            session, source_namespace=source_ns, proposal_id=proposal_id
        )
        return _serialize_proposal_detail(
            session, refreshed, active_snapshot_id=active_snap
        )


def submit_decision_proposal(
    settings: Settings,
    current_user: AuthUserPublic,
    proposal_id: str,
    payload: SubmitDecisionProposalRequest,
) -> DecisionProposalDetailResponse:
    _require_db(settings)
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace
    now = _utc_now()

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session, current_user=current_user, source_namespace=source_ns
        )
        row = _load_proposal_by_public_id(
            session, source_namespace=source_ns, proposal_id=proposal_id, for_update=True
        )
        _ensure_proposal_scope_accessible(row, scope)
        if row.status == "PENDING_APPROVAL":
            active_ctx = load_scenario_baseline_context(
                settings, session=session, current_user=current_user, filters=ScenarioScopeFilters()
            )
            return _serialize_proposal_detail(
                session, row, active_snapshot_id=active_ctx.active_snapshot_id
            )
        if row.status != "DRAFT":
            raise DecisionConflictError("Chỉ đề xuất ở trạng thái Nháp mới có thể gửi duyệt.")

        row.status = "PENDING_APPROVAL"
        row.updated_at = now
        _record_audit(
            session,
            source_namespace=source_ns,
            proposal=row,
            event_type="SUBMITTED",
            actor_user_id=current_user.id,
            previous_status="DRAFT",
            new_status="PENDING_APPROVAL",
            note=payload.note or "Gửi đề xuất chờ người có thẩm quyền phê duyệt.",
            now=now,
        )
        session.commit()
        refreshed = _reload_proposal_after_commit(
            session, source_namespace=source_ns, proposal_id=proposal_id
        )
        active_ctx = load_scenario_baseline_context(
            settings, session=session, current_user=current_user, filters=ScenarioScopeFilters()
        )
        return _serialize_proposal_detail(
            session, refreshed, active_snapshot_id=active_ctx.active_snapshot_id
        )


def _record_decision_central_audit(
    session: Session,
    *,
    source_namespace: str,
    proposal: DecisionProposal,
    current_user: AuthUserPublic,
    event_action: str,
    severity: str,
    summary_vi: str,
) -> None:
    """Resolve branch PK from proposal.location_public_id and record central audit event."""
    from app.modules.audit.writer import record_central_audit_event_safe

    loc_pk: int | None = None
    if getattr(proposal, "location_public_id", None):
        loc_pk = session.scalar(
            select(OrgLocation.id).where(
                OrgLocation.public_id == proposal.location_public_id,
                OrgLocation.source_namespace == source_namespace,
            )
        )
    record_central_audit_event_safe(
        session,
        source_namespace=source_namespace,
        event_domain="APPROVAL",
        event_action=event_action,
        severity=severity,
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        location_id=int(loc_pk) if loc_pk is not None else None,
        target_type="DECISION_PROPOSAL",
        target_id=proposal.proposal_code,
        outcome="SUCCEEDED",
        summary_vi=summary_vi,
        details={
            "proposal_id": proposal.public_id,
            "proposal_type": proposal.proposal_type,
            "version": proposal.current_version,
        },
    )


def approve_decision_proposal(
    settings: Settings,
    current_user: AuthUserPublic,
    proposal_id: str,
    payload: ApproveDecisionProposalRequest,
) -> DecisionProposalDetailResponse:
    _require_db(settings)
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace
    now = _utc_now()

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session, current_user=current_user, source_namespace=source_ns
        )
        row = _load_proposal_by_public_id(
            session, source_namespace=source_ns, proposal_id=proposal_id, for_update=True
        )
        _ensure_proposal_scope_accessible(row, scope)

        active_ctx = load_scenario_baseline_context(
            settings, session=session, current_user=current_user, filters=ScenarioScopeFilters()
        )

        # Idempotent replay on identical approval key
        if (
            row.status == "APPROVED"
            and row.approval_idempotency_key is not None
            and row.approval_idempotency_key == payload.idempotency_key
            and row.current_version == payload.expected_version
        ):
            return _serialize_proposal_detail(
                session, row, active_snapshot_id=active_ctx.active_snapshot_id
            )

        if row.current_version != payload.expected_version:
            raise DecisionVersionConflictError()

        if row.status not in ("DRAFT", "PENDING_APPROVAL"):
            raise DecisionConflictError(
                f"Không thể phê duyệt đề xuất ở trạng thái '{row.status}'."
            )

        # Stale-evidence guard: snapshot mismatch blocks approval until proposal version refreshes
        if (
            active_ctx.active_snapshot_id
            and row.pinned_snapshot_id
            and row.pinned_snapshot_id != active_ctx.active_snapshot_id
        ) or (
            active_ctx.active_source_fingerprint
            and row.pinned_source_fingerprint
            and row.pinned_source_fingerprint != active_ctx.active_source_fingerprint
        ):
            raise DecisionStaleEvidenceError()

        if payload.create_operational_task and row.execution_mode == "DRAFT_ONLY_UNSUPPORTED_DOMAIN":
            raise DecisionActionCapabilityNotReadyError()

        loc_map = _load_locations_map(session, source_ns)
        loc_row = loc_map.get(row.location_public_id) if row.location_public_id else None

        next_assignee_id = payload.assignee_user_id if payload.assignee_user_id is not None else row.assignee_user_id
        assignee = _validate_proposal_assignee(
            session, assignee_user_id=next_assignee_id, location_row=loc_row
        )
        next_due = payload.due_date if payload.due_date is not None else row.due_date

        prev_status = row.status
        row.status = "APPROVED"
        row.decided_by_user_id = current_user.id
        row.decided_at = now
        row.decision_reason = payload.decision_reason
        row.approval_idempotency_key = payload.idempotency_key
        row.assignee_user_id = int(assignee.id) if assignee else next_assignee_id
        row.due_date = next_due
        row.updated_at = now

        if payload.create_operational_task and row.linked_task_id is None:
            try:
                created_task = create_operational_task(
                    session,
                    settings=settings,
                    current_user=current_user,
                    payload=CreateOperationalTaskRequest(
                        title=f"Thực thi quyết định: {row.title}"[:200],
                        description=row.summary or payload.decision_reason,
                        priority="HIGH",
                        assignee_user_id=row.assignee_user_id,
                        due_date=next_due,
                        location_public_id=row.location_public_id,
                        source_module="DECISIONS",
                        source_ref_id=row.public_id,
                        source_link_path=f"/decisions?tab=proposals&proposal_id={row.public_id}",
                        source_link_label_vi="Mở đề xuất quyết định",
                    ),
                    commit=False,
                )
            except AlertValidationError as exc:
                raise DecisionValidationError(str(exc.message)) from exc

            task_row = session.scalar(
                select(AlertOperationalTask).where(
                    AlertOperationalTask.public_id == created_task.task_id
                )
            )
            if task_row is not None:
                row.linked_task_id = int(task_row.id)
                row.action_executed_at = now
                row.action_executed_by_user_id = current_user.id

        _record_audit(
            session,
            source_namespace=source_ns,
            proposal=row,
            event_type="APPROVED",
            actor_user_id=current_user.id,
            idempotency_key=payload.idempotency_key,
            previous_status=prev_status,
            new_status="APPROVED",
            note=payload.decision_reason or f"Phê duyệt phiên bản v{row.current_version}.",
            metadata={
                "create_operational_task": payload.create_operational_task,
                "linked_task_id": row.linked_task_id,
            },
            now=now,
        )
        _record_decision_central_audit(
            session,
            source_namespace=source_ns,
            proposal=row,
            current_user=current_user,
            event_action="DECISION_PROPOSAL_APPROVED",
            severity="INFO",
            summary_vi=f"Phê duyệt đề xuất quyết định {row.proposal_code} (v{row.current_version}).",
        )
        latest = max(row.versions, key=lambda v: v.version_number)
        issue_for_proposal(
            session,
            ns=source_ns,
            actor=current_user,
            proposal=row,
            steps_vi=DecisionActionPlan.model_validate_json(latest.action_plan_json).steps_vi,
            urgent=DecisionRankingBreakdown.model_validate_json(latest.ranking_score_json).urgency_score >= URGENT_HINT,
        )
        session.commit()
        notify_messaging_subscribers()
        refreshed = _reload_proposal_after_commit(
            session, source_namespace=source_ns, proposal_id=proposal_id
        )
        return _serialize_proposal_detail(
            session, refreshed, active_snapshot_id=active_ctx.active_snapshot_id
        )


def reject_decision_proposal(
    settings: Settings,
    current_user: AuthUserPublic,
    proposal_id: str,
    payload: RejectDecisionProposalRequest,
) -> DecisionProposalDetailResponse:
    _require_db(settings)
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace
    now = _utc_now()

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session, current_user=current_user, source_namespace=source_ns
        )
        row = _load_proposal_by_public_id(
            session, source_namespace=source_ns, proposal_id=proposal_id, for_update=True
        )
        _ensure_proposal_scope_accessible(row, scope)

        if payload.expected_version is not None and payload.expected_version != row.current_version:
            raise DecisionVersionConflictError()
        if row.status not in ("DRAFT", "PENDING_APPROVAL"):
            raise DecisionConflictError("Chỉ đề xuất đang chờ hoặc nháp mới có thể từ chối.")

        prev_status = row.status
        row.status = "REJECTED"
        row.decided_by_user_id = current_user.id
        row.decided_at = now
        row.decision_reason = payload.decision_reason
        row.updated_at = now

        _record_audit(
            session,
            source_namespace=source_ns,
            proposal=row,
            event_type="REJECTED",
            actor_user_id=current_user.id,
            previous_status=prev_status,
            new_status="REJECTED",
            note=payload.decision_reason,
            now=now,
        )
        _record_decision_central_audit(
            session,
            source_namespace=source_ns,
            proposal=row,
            current_user=current_user,
            event_action="DECISION_PROPOSAL_REJECTED",
            severity="WARNING",
            summary_vi=f"Từ chối đề xuất quyết định {row.proposal_code} (v{row.current_version}).",
        )
        session.commit()
        refreshed = _reload_proposal_after_commit(
            session, source_namespace=source_ns, proposal_id=proposal_id
        )
        active_ctx = load_scenario_baseline_context(
            settings, session=session, current_user=current_user, filters=ScenarioScopeFilters()
        )
        return _serialize_proposal_detail(
            session, refreshed, active_snapshot_id=active_ctx.active_snapshot_id
        )


def assign_decision_proposal(
    settings: Settings,
    current_user: AuthUserPublic,
    proposal_id: str,
    payload: AssignDecisionProposalRequest,
) -> DecisionProposalDetailResponse:
    _require_db(settings)
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace
    now = _utc_now()

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session, current_user=current_user, source_namespace=source_ns
        )
        row = _load_proposal_by_public_id(
            session, source_namespace=source_ns, proposal_id=proposal_id, for_update=True
        )
        _ensure_proposal_scope_accessible(row, scope)

        loc_map = _load_locations_map(session, source_ns)
        loc_row = loc_map.get(row.location_public_id) if row.location_public_id else None
        assignee = _validate_proposal_assignee(
            session, assignee_user_id=payload.assignee_user_id, location_row=loc_row
        )
        row.assignee_user_id = int(assignee.id) if assignee else None
        if payload.due_date is not None:
            row.due_date = payload.due_date
        row.updated_at = now

        _record_audit(
            session,
            source_namespace=source_ns,
            proposal=row,
            event_type="ASSIGNED",
            actor_user_id=current_user.id,
            previous_status=row.status,
            new_status=row.status,
            note=payload.note
            or (
                f"Giao phụ trách cho {assignee.display_name}."
                if assignee
                else "Gỡ phân công người phụ trách."
            ),
            now=now,
        )
        session.commit()
        refreshed = _reload_proposal_after_commit(
            session, source_namespace=source_ns, proposal_id=proposal_id
        )
        active_ctx = load_scenario_baseline_context(
            settings, session=session, current_user=current_user, filters=ScenarioScopeFilters()
        )
        return _serialize_proposal_detail(
            session, refreshed, active_snapshot_id=active_ctx.active_snapshot_id
        )


def execute_decision_proposal_action(
    settings: Settings,
    current_user: AuthUserPublic,
    proposal_id: str,
    payload: ExecuteProposalActionRequest,
) -> DecisionProposalDetailResponse:
    _require_db(settings)
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace
    now = _utc_now()

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session, current_user=current_user, source_namespace=source_ns
        )
        row = _load_proposal_by_public_id(
            session, source_namespace=source_ns, proposal_id=proposal_id, for_update=True
        )
        _ensure_proposal_scope_accessible(row, scope)

        if row.execution_mode == "DRAFT_ONLY_UNSUPPORTED_DOMAIN":
            raise DecisionActionCapabilityNotReadyError()

        if row.status != "APPROVED":
            raise DecisionConflictError(
                "Chỉ có thể tạo việc thực thi cho đề xuất đã được phê duyệt."
            )

        active_ctx = load_scenario_baseline_context(
            settings, session=session, current_user=current_user, filters=ScenarioScopeFilters()
        )
        if row.linked_task_id is not None:
            return _serialize_proposal_detail(
                session, row, active_snapshot_id=active_ctx.active_snapshot_id
            )

        loc_map = _load_locations_map(session, source_ns)
        loc_row = loc_map.get(row.location_public_id) if row.location_public_id else None
        target_assignee = (
            payload.assignee_user_id
            if payload.assignee_user_id is not None
            else row.assignee_user_id
        )
        _validate_proposal_assignee(session, assignee_user_id=target_assignee, location_row=loc_row)

        try:
            created_task = create_operational_task(
                session,
                settings=settings,
                current_user=current_user,
                payload=CreateOperationalTaskRequest(
                    title=(payload.title or f"Thực thi quyết định: {row.title}")[:200],
                    description=payload.description or row.summary,
                    priority=payload.priority,
                    assignee_user_id=target_assignee,
                    due_date=payload.due_date or row.due_date,
                    location_public_id=row.location_public_id,
                    source_module="DECISIONS",
                    source_ref_id=row.public_id,
                    source_link_path=f"/decisions?tab=proposals&proposal_id={row.public_id}",
                    source_link_label_vi="Mở đề xuất quyết định",
                ),
                commit=False,
            )
        except AlertValidationError as exc:
            raise DecisionValidationError(str(exc.message)) from exc

        task_row = session.scalar(
            select(AlertOperationalTask).where(
                AlertOperationalTask.public_id == created_task.task_id
            )
        )
        if task_row is not None:
            row.linked_task_id = int(task_row.id)
        row.action_executed_at = now
        row.action_executed_by_user_id = current_user.id
        row.updated_at = now

        _record_audit(
            session,
            source_namespace=source_ns,
            proposal=row,
            event_type="ACTION_EXECUTED",
            actor_user_id=current_user.id,
            previous_status="APPROVED",
            new_status="APPROVED",
            note=f"Tạo công việc vận hành {created_task.task_id} theo đề xuất đã duyệt.",
            metadata={"linked_task_id": created_task.task_id},
            now=now,
        )
        session.commit()
        refreshed = _reload_proposal_after_commit(
            session, source_namespace=source_ns, proposal_id=proposal_id
        )
        return _serialize_proposal_detail(
            session, refreshed, active_snapshot_id=active_ctx.active_snapshot_id
        )


def evaluate_decision_proposal_outcome(
    settings: Settings,
    current_user: AuthUserPublic,
    proposal_id: str,
    payload: EvaluateProposalOutcomeRequest,
) -> DecisionProposalDetailResponse:
    _require_db(settings)
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace
    now = _utc_now()

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session, current_user=current_user, source_namespace=source_ns
        )
        row = _load_proposal_by_public_id(
            session, source_namespace=source_ns, proposal_id=proposal_id, for_update=True
        )
        _ensure_proposal_scope_accessible(row, scope)
        if row.status != "APPROVED":
            raise DecisionConflictError(
                "Chỉ đề xuất đã phê duyệt mới đủ điều kiện mở cửa sổ đánh giá kết quả sau thực hiện."
            )

        decided_day = (row.decided_at or now).date()
        if payload.baseline_start_date is not None:
            b_start = payload.baseline_start_date
            b_end = payload.baseline_end_date  # type: ignore[assignment]
            o_start = payload.outcome_start_date  # type: ignore[assignment]
            o_end = payload.outcome_end_date  # type: ignore[assignment]
        else:
            b_end = decided_day
            b_start = decided_day - timedelta(days=payload.window_days - 1)
            o_start = decided_day + timedelta(days=1)
            o_end = o_start + timedelta(days=payload.window_days - 1)

        before_ctx = load_scenario_baseline_context(
            settings,
            session=session,
            current_user=current_user,
            filters=ScenarioScopeFilters(
                start_date=b_start,
                end_date=b_end,
                category=row.category,
                product_id=row.external_product_id,
                location_id=row.location_public_id,
            ),
        )
        after_ctx = load_scenario_baseline_context(
            settings,
            session=session,
            current_user=current_user,
            filters=ScenarioScopeFilters(
                start_date=o_start,
                end_date=o_end,
                category=row.category,
                product_id=row.external_product_id,
                location_id=row.location_public_id,
            ),
        )

        b_expected = (b_end - b_start).days + 1
        a_expected = (o_end - o_start).days + 1
        metrics_before = DecisionWindowMetrics(
            start_date=b_start,
            end_date=b_end,
            expected_days=b_expected,
            observed_days=before_ctx.baseline.observed_days,
            revenue_vnd=before_ctx.baseline.baseline_revenue_vnd,
            orders_count=before_ctx.baseline.baseline_orders,
            units_sold=before_ctx.baseline.baseline_units,
            aov_vnd=before_ctx.baseline.baseline_aov_vnd,
        )
        metrics_after = DecisionWindowMetrics(
            start_date=o_start,
            end_date=o_end,
            expected_days=a_expected,
            observed_days=after_ctx.baseline.observed_days,
            revenue_vnd=after_ctx.baseline.baseline_revenue_vnd,
            orders_count=after_ctx.baseline.baseline_orders,
            units_sold=after_ctx.baseline.baseline_units,
            aov_vnd=after_ctx.baseline.baseline_aov_vnd,
        )

        max_avail = (
            after_ctx.filter_options.available_date_range[1]
            if after_ctx.filter_options.available_date_range is not None
            else None
        )
        if metrics_after.observed_days == 0 and (max_avail is None or o_start > max_avail):
            eval_status: DecisionEvaluationStatus = "AWAITING_OUTCOME_WINDOW"
        elif metrics_after.observed_days == 0 or metrics_before.observed_days == 0:
            eval_status = "INSUFFICIENT_EVIDENCE"
        elif metrics_after.observed_days < a_expected or metrics_before.observed_days < b_expected:
            eval_status = "PARTIAL_WINDOW_OBSERVED"
        else:
            eval_status = "OBSERVATIONAL_READY"

        rev_delta = metrics_after.revenue_vnd - metrics_before.revenue_vnd
        rev_delta_pct = (
            float(
                ((Decimal(rev_delta) / Decimal(metrics_before.revenue_vnd)) * Decimal("100")).quantize(
                    Q2, rounding=ROUND_HALF_UP
                )
            )
            if metrics_before.revenue_vnd > 0
            else None
        )
        ord_delta = metrics_after.orders_count - metrics_before.orders_count
        ord_delta_pct = (
            float(
                ((Decimal(ord_delta) / Decimal(metrics_before.orders_count)) * Decimal("100")).quantize(
                    Q2, rounding=ROUND_HALF_UP
                )
            )
            if metrics_before.orders_count > 0
            else None
        )
        unit_delta = metrics_after.units_sold - metrics_before.units_sold
        unit_delta_pct = (
            float(
                ((Decimal(unit_delta) / Decimal(metrics_before.units_sold)) * Decimal("100")).quantize(
                    Q2, rounding=ROUND_HALF_UP
                )
            )
            if metrics_before.units_sold > 0
            else None
        )
        aov_delta = (
            (metrics_after.aov_vnd - metrics_before.aov_vnd)
            if metrics_after.aov_vnd is not None and metrics_before.aov_vnd is not None
            else None
        )

        # Scenario & Target comparison (descriptive only)
        scen_exp_pct: float | None = None
        if row.linked_scenario_id is not None:
            s_ver = session.scalar(
                select(WhatIfScenarioVersion)
                .where(WhatIfScenarioVersion.scenario_id == row.linked_scenario_id)
                .order_by(WhatIfScenarioVersion.version_number.desc())
            )
            if s_ver is not None:
                scen_exp_pct = ScenarioComputationResult.model_validate_json(
                    s_ver.computed_results_json
                ).base_case.revenue_delta_pct
        tgt_rev_vnd: int | None = None
        if row.linked_target_id is not None:
            tgt_row = session.scalar(
                select(BusinessTarget).where(BusinessTarget.id == row.linked_target_id)
            )
            if tgt_row is not None:
                tgt_rev_vnd = int(tgt_row.target_revenue_vnd)

        comp_notes: list[str] = []
        if eval_status == "AWAITING_OUTCOME_WINDOW":
            comp_notes.append(
                f"Cửa sổ sau thực hiện ({o_start.isoformat()} – {o_end.isoformat()}) chưa có dữ liệu bán hàng chốt tới ngày hiện tại."
            )
        elif rev_delta_pct is not None:
            comp_notes.append(
                f"Quan sát doanh thu sau so với trước thay đổi {rev_delta_pct:+.2f}% (chỉ mô tả số liệu quan sát được)."
            )
        else:
            comp_notes.append("Kỳ trước bằng 0 nên chưa tính tỷ lệ thay đổi doanh thu tương đối.")
        if scen_exp_pct is not None and rev_delta_pct is not None:
            comp_notes.append(
                f"Mức biến động giả định của phương án mô phỏng gắn kèm là {scen_exp_pct:+.2f}%."
            )

        delta_summary = DecisionOutcomeDeltaSummary(
            revenue_delta_vnd=rev_delta,
            revenue_delta_pct=rev_delta_pct,
            orders_delta=ord_delta,
            orders_delta_pct=ord_delta_pct,
            units_delta=unit_delta,
            units_delta_pct=unit_delta_pct,
            aov_delta_vnd=aov_delta,
            scenario_expected_delta_pct=scen_exp_pct,
            target_revenue_vnd=tgt_rev_vnd,
            comparison_note_vi=" ".join(comp_notes),
        )

        # Detect external confounders automatically + merge user selections
        confounders_map: dict[DecisionConfounderCode, DecisionConfounderItem] = {}
        confounders_map["NO_SALES_CONTROL_GROUP"] = DecisionConfounderItem(
            code="NO_SALES_CONTROL_GROUP",
            label_vi=CONFOUNDER_LABELS_VI["NO_SALES_CONTROL_GROUP"],
            source="AUTO_DETECTED",
            detail_vi="Số liệu được so sánh theo chuỗi thời gian trên cùng phạm vi, chưa có chi nhánh đối chứng riêng nên chỉ dùng để tham khảo.",
        )
        if metrics_before.observed_days < b_expected or metrics_after.observed_days < a_expected:
            confounders_map["INCOMPLETE_OBSERVED_DAYS"] = DecisionConfounderItem(
                code="INCOMPLETE_OBSERVED_DAYS",
                label_vi=CONFOUNDER_LABELS_VI["INCOMPLETE_OBSERVED_DAYS"],
                source="AUTO_DETECTED",
                detail_vi=(
                    f"Kỳ trước {metrics_before.observed_days}/{b_expected} ngày, "
                    f"kỳ sau {metrics_after.observed_days}/{a_expected} ngày."
                ),
            )

        cal_rows = session.scalars(
            select(OrgBusinessCalendarDay).where(
                OrgBusinessCalendarDay.source_namespace == source_ns,
                OrgBusinessCalendarDay.calendar_date >= min(b_start, o_start),
                OrgBusinessCalendarDay.calendar_date <= max(b_end, o_end),
                OrgBusinessCalendarDay.day_status.in_(["CLOSED", "HOLIDAY", "HALF_DAY"]),
            )
        ).all()
        if cal_rows:
            sample_days = ", ".join(sorted({d.calendar_date.isoformat() for d in cal_rows})[:4])
            confounders_map["CALENDAR_HOLIDAY_OR_CLOSED_DAY"] = DecisionConfounderItem(
                code="CALENDAR_HOLIDAY_OR_CLOSED_DAY",
                label_vi=CONFOUNDER_LABELS_VI["CALENDAR_HOLIDAY_OR_CLOSED_DAY"],
                source="AUTO_DETECTED",
                detail_vi=f"Lịch vận hành ghi nhận {len(cal_rows)} ngày đặc biệt ({sample_days}).",
            )

        for code in payload.selected_confounders:
            if code not in confounders_map:
                confounders_map[code] = DecisionConfounderItem(
                    code=code,
                    label_vi=CONFOUNDER_LABELS_VI[code],
                    source="USER_RECORDED",
                    detail_vi=payload.confounder_notes_vi or "Người đánh giá ghi nhận yếu tố nhiễu bên ngoài.",
                )

        if payload.outcome_verdict is not None:
            verdict = payload.outcome_verdict
        elif eval_status in ("AWAITING_OUTCOME_WINDOW", "INSUFFICIENT_EVIDENCE"):
            verdict = "PENDING_OBSERVATION" if eval_status == "AWAITING_OUTCOME_WINDOW" else "INCONCLUSIVE"
        elif rev_delta_pct is not None and rev_delta_pct >= 2.0:
            verdict = "POSITIVE_OBSERVED"
        elif rev_delta_pct is not None and rev_delta_pct <= -2.0:
            verdict = "NEGATIVE_OBSERVED"
        else:
            verdict = "NEUTRAL_OR_MIXED"

        adherence_q = payload.adherence_pct.quantize(Q2, rounding=ROUND_HALF_UP)
        conf_json = json.dumps([c.model_dump() for c in confounders_map.values()], ensure_ascii=False)

        existing = row.outcome_evaluation
        if existing is None:
            existing = DecisionOutcomeEvaluation(
                public_id=_gen_id("dout"),
                source_namespace=source_ns,
                proposal_id=int(row.id),
                proposal_version_number=row.current_version,
                execution_status=payload.execution_status,
                adherence_pct=adherence_q,
                window_days=payload.window_days,
                baseline_start_date=b_start,
                baseline_end_date=b_end,
                outcome_start_date=o_start,
                outcome_end_date=o_end,
                evaluation_status=eval_status,
                evaluated_snapshot_id=after_ctx.active_snapshot_id,
                metrics_before_json=metrics_before.model_dump_json(),
                metrics_after_json=metrics_after.model_dump_json(),
                delta_summary_json=delta_summary.model_dump_json(),
                attribution_type="OBSERVATIONAL_BEFORE_AFTER_ONLY",
                causal_design_status="DEFERRED_TO_CAUSAL_64",
                confounders_json=conf_json,
                outcome_verdict=verdict,
                feedback_summary=payload.feedback_summary,
                lessons_learned=payload.lessons_learned,
                evaluated_by_user_id=current_user.id,
                evaluated_at=now,
                updated_at=now,
            )
            session.add(existing)
        else:
            existing.proposal_version_number = row.current_version
            existing.execution_status = payload.execution_status
            existing.adherence_pct = adherence_q
            existing.window_days = payload.window_days
            existing.baseline_start_date = b_start
            existing.baseline_end_date = b_end
            existing.outcome_start_date = o_start
            existing.outcome_end_date = o_end
            existing.evaluation_status = eval_status
            existing.evaluated_snapshot_id = after_ctx.active_snapshot_id
            existing.metrics_before_json = metrics_before.model_dump_json()
            existing.metrics_after_json = metrics_after.model_dump_json()
            existing.delta_summary_json = delta_summary.model_dump_json()
            existing.confounders_json = conf_json
            existing.outcome_verdict = verdict
            existing.feedback_summary = payload.feedback_summary
            existing.lessons_learned = payload.lessons_learned
            existing.evaluated_by_user_id = current_user.id
            existing.evaluated_at = now
            existing.updated_at = now

        row.updated_at = now
        _record_audit(
            session,
            source_namespace=source_ns,
            proposal=row,
            event_type="OUTCOME_EVALUATED",
            actor_user_id=current_user.id,
            previous_status=row.status,
            new_status=row.status,
            note=f"Ghi nhận đối chiếu kết quả trước–sau (mức tuân thủ {adherence_q}%).",
            metadata={"evaluation_status": eval_status, "verdict": verdict},
            now=now,
        )
        session.commit()
        refreshed = _reload_proposal_after_commit(
            session, source_namespace=source_ns, proposal_id=proposal_id
        )
        return _serialize_proposal_detail(
            session, refreshed, active_snapshot_id=after_ctx.active_snapshot_id
        )
