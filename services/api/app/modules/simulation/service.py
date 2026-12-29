"""Transactional orchestration service for Monte Carlo studies, Cost-Aware MILP optimizations,
Risk-Adjusted Comparisons, Grounded AI Explanations, and DecisionProposal Handoff (SIMULATION-66).
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
import inspect
import json
import secrets
import time
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.ai.conversational_schemas import (
    AssistantCitationItem,
    AssistantTurnTelemetrySummary,
)
from app.ai.llmops_service import (
    check_quota_and_budget_in_tx,
    ensure_default_prompts_and_governance_in_tx,
    record_request_trace_in_tx,
)
from app.ai.providers.base import AiProvider
from app.ai.providers.gemini import ProviderUsageTelemetry
from app.ai.rate_limiter import LocalAiRateLimiter
from app.ai.verifier import (
    EvidenceLedger,
    extract_structured_llm_payload,
    sanitize_assistant_prose,
    verify_grounded_assistant_output,
)
from app.core.config import Settings
from app.core.errors import (
    AiGenerationDisabledError,
    AiProviderError,
    AiProviderNotConfiguredError,
    AiQuotaExceededError,
    AiSdkMissingError,
    AppServiceError,
    DatabaseUnavailableError,
    LocationAccessDeniedError,
    RolePermissionDeniedError,
    SimulationAccessDeniedError,
    SimulationConflictError,
    SimulationNotFoundError,
    SimulationValidationError,
)
from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, UserRole
from app.modules.experiments.models import CausalExperiment
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation, UserLocationMembership
from app.modules.products.models import Product
from app.modules.products.profitability import cost_note, hide_cost, user_can_view_cost
from app.modules.recommendations.decision_schemas import (
    DecisionActionPlan,
    DecisionEvidenceBundle,
    DecisionRankingBreakdown,
    DecisionScopeFilters,
)
from app.modules.recommendations.decision_service import compute_decision_ranking
from app.modules.recommendations.models import (
    DecisionAuditEvent,
    DecisionOutcomeEvaluation,
    DecisionProposal,
    DecisionProposalVersion,
)
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.scenarios.engine import format_scope_summary_vi
from app.modules.scenarios.models import WhatIfScenario
from app.modules.scenarios.schemas import (
    ScenarioAiExplanationPayload,
    ScenarioScopeFilters,
    ScenarioShareRecipientOption,
    ShareScenarioRequest,
)
from app.modules.simulation.models import (
    SimulationAllocationLine,
    SimulationAuditEvent,
    SimulationComparisonSet,
    SimulationStudy,
    SimulationStudyVersion,
)
from app.modules.simulation.schemas import (
    ClosedLoopLinkageSummary,
    ConstraintVerificationReport,
    CreateSimulationStudyRequest,
    ExplainSimulationRequest,
    HistogramBinItem,
    MonteCarloAssumptionsInput,
    MonteCarloPreviewRequest,
    MonteCarloPreviewResponse,
    OptimizationAllocationLineItem,
    OptimizationAssumptionsInput,
    OptimizationPreviewRequest,
    OptimizationPreviewResponse,
    PolicyBenchmarkItem,
    ProposeSimulationDecisionRequest,
    ProposeSimulationDecisionResponse,
    RISK_AVERSION_LAMBDAS,
    SeparatedActualBaseline,
    SimulatedRiskSummary,
    SimulationAuditEventItem,
    SimulationComparisonRequest,
    SimulationComparisonResponse,
    SimulationComparisonRowItem,
    SimulationExplainResponse,
    SimulationOverviewSummaryResponse,
    SimulationStudyDetailResponse,
    SimulationStudySummaryItem,
    SimulationStudyVersionDetail,
    SimulationWorkspaceResponse,
    TornadoSensitivityItem,
    UpdateSimulationStudyRequest,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _gen_study_code(kind: str, now: datetime) -> str:
    prefix = "MC" if kind == "MONTE_CARLO_SCENARIO" else "OPT"
    return f"{prefix}-{now.strftime('%Y%m%d')}-{secrets.token_hex(2).upper()}"


def _gen_proposal_code(now: datetime) -> str:
    return f"DEC-{now.strftime('%Y%m%d')}-{secrets.token_hex(2).upper()}"


COST_PROVENANCE_LABELS_VI: dict[str, str] = {
    "NOT_REQUIRED_REVENUE_ONLY": "Chỉ xét doanh thu (không dùng giá vốn)",
    "VERIFIED_SYSTEM_COST": "Giá vốn xác thực từ sổ nhập / mua hàng",
    "MIXED_DECLARED_ASSUMPTION": "Kết hợp giá vốn xác thực và giả định khai báo",
    "USER_DECLARED_ASSUMPTION": "Giả định giá vốn do người dùng tự khai báo",
    "MISSING_UNVERIFIED_COST": "Chưa có giá vốn xác thực",
}


def _resolve_active_gold_snapshot_id(settings: Settings, source_namespace: str) -> str | None:
    del source_namespace
    try:
        from app.data_pipeline.config import PipelinePaths
        from app.data_pipeline.gold_manifest import load_active_gold_snapshot

        paths = PipelinePaths.from_settings(settings)
        resolved = load_active_gold_snapshot(paths, verify_checksums=False)
        if resolved.manifest.snapshot_id:
            return str(resolved.manifest.snapshot_id)
    except Exception:
        return None
    return None


def _emit_central_audit_safe_in_tx(
    session: Session,
    *,
    source_namespace: str,
    event_action: str,
    current_user: AuthUserPublic,
    target_type: str,
    target_id: str | None,
    summary_vi: str,
    details: dict[str, Any] | None = None,
    event_domain: str = "OPERATIONS",
) -> None:
    """Append simulation governance events to AUDIT-67 central hash-chained audit when table exists."""
    from app.modules.audit.writer import record_central_audit_event_safe

    record_central_audit_event_safe(
        session,
        source_namespace=source_namespace,
        event_domain=event_domain,
        event_action=event_action,
        severity="INFO",
        actor_user_id=current_user.id,
        actor_username=current_user.username,
        actor_role=current_user.role,
        target_type=target_type,
        target_id=target_id,
        outcome="SUCCEEDED",
        summary_vi=summary_vi,
        details=details or {},
    )


def _require_db(settings: Settings) -> None:
    if not settings.database_url:
        raise DatabaseUnavailableError(
            "Chưa cấu hình cơ sở dữ liệu vận hành để lưu hồ sơ mô phỏng và tối ưu."
        )


def _ensure_provider_ready(provider: AiProvider) -> None:
    st = provider.get_status()
    if not st.sdk_installed:
        raise AiSdkMissingError(st.message)
    if not st.configured or not st.model_configured:
        raise AiProviderNotConfiguredError(st.message)
    if not st.generation_enabled:
        raise AiGenerationDisabledError(st.message)


def _load_json_list_str(raw: str) -> list[str]:
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [str(x) for x in parsed if isinstance(x, str)]
    except ValueError:
        pass
    return []


def _load_json_list_int(raw: str) -> list[int]:
    try:
        parsed = json.loads(raw)
        if isinstance(parsed, list):
            return [int(x) for x in parsed if isinstance(x, int) and not isinstance(x, bool)]
    except ValueError:
        pass
    return []


# Every outcome of these objectives is revenue minus cost, so the whole plan needs the cost permission.
_COST_BASED_OBJECTIVES = frozenset({"GROSS_PROFIT_VND", "NET_CASH_BENEFIT_VND"})


def _objective_permitted(objective_metric: str, current_user: AuthUserPublic) -> bool:
    return objective_metric not in _COST_BASED_OBJECTIVES or user_can_view_cost(current_user)


def _study_visible_by_acl(row: SimulationStudy, current_user: AuthUserPublic) -> bool:
    return _study_shared_with(row, current_user) and _objective_permitted(
        row.objective_metric, current_user
    )


def _study_shared_with(row: SimulationStudy, current_user: AuthUserPublic) -> bool:
    if row.status != "ACTIVE":
        return False
    if row.owner_user_id == current_user.id:
        return True
    if row.share_mode == "ROLES":
        return current_user.role in _load_json_list_str(row.shared_roles_json)
    if row.share_mode == "USERS":
        return current_user.id in _load_json_list_int(row.shared_user_ids_json)
    return False


def _ensure_study_scope_accessible(row: SimulationStudy, scope: UserLocationScope) -> None:
    if scope.enforced and not scope.has_all_access:
        if row.scope_mode == "ALL_LOCATIONS" or not row.location_public_id:
            raise LocationAccessDeniedError(
                "Phương án mô phỏng toàn hệ thống nằm ngoài phạm vi chi nhánh được cấp quyền."
            )
        assert_location_id_permitted(scope, row.location_public_id)


def _user_can_view_study(
    row: SimulationStudy,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
) -> bool:
    return _study_visible_by_acl(row, current_user) and _study_in_scope(row, scope)


def _study_in_scope(row: SimulationStudy, scope: UserLocationScope) -> bool:
    try:
        _ensure_study_scope_accessible(row, scope)
    except LocationAccessDeniedError:
        return False
    return True


def _load_location_names(session: Session, source_namespace: str) -> dict[str, str]:
    rows = session.execute(
        select(OrgLocation.public_id, OrgLocation.location_name).where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.is_system_unknown.is_(False),
        )
    ).all()
    return {str(pid): str(name) for pid, name in rows}


def _load_usernames_map(session: Session, user_ids: set[int]) -> dict[int, str]:
    clean = {int(u) for u in user_ids if u is not None}
    if not clean:
        return {}
    rows = session.execute(
        select(AuthUser.id, AuthUser.username).where(AuthUser.id.in_(list(clean)))
    ).all()
    return {int(uid): str(uname) for uid, uname in rows}


def _build_closed_loop_summary(
    session: Session,
    row: SimulationStudy,
) -> ClosedLoopLinkageSummary:
    tab_slug = "monte_carlo" if row.study_kind == "MONTE_CARLO_SCENARIO" else "optimization"
    study_href = f"/scenarios?tab={tab_slug}&study_id={row.public_id}"
    prop_pub: str | None = None
    prop_code: str | None = None
    prop_status: str | None = None
    prop_href: str | None = None
    out_verdict: str | None = None
    out_href: str | None = None
    causal_pub: str | None = None
    causal_href: str | None = None

    if row.linked_decision_proposal_id is not None:
        p_row = session.scalar(
            select(DecisionProposal)
            .options(joinedload(DecisionProposal.outcome_evaluation))
            .where(DecisionProposal.id == row.linked_decision_proposal_id)
        )
        if p_row is not None:
            prop_pub = p_row.public_id
            prop_code = p_row.proposal_code
            prop_status = p_row.status
            prop_href = f"/decisions?tab=proposals&proposal_id={p_row.public_id}"
            out_href = f"/decisions?tab=outcomes&proposal_id={p_row.public_id}"
            if p_row.outcome_evaluation is not None:
                out_verdict = p_row.outcome_evaluation.outcome_verdict

    if row.linked_causal_experiment_id is not None:
        e_row = session.scalar(
            select(CausalExperiment).where(CausalExperiment.id == row.linked_causal_experiment_id)
        )
        if e_row is not None:
            causal_pub = e_row.public_id
            causal_href = f"/experiments?experiment_id={e_row.public_id}"

    return ClosedLoopLinkageSummary(
        overview_href="/dashboard",
        scenario_study_href=study_href,
        linked_proposal_id=prop_pub,
        linked_proposal_code=prop_code,
        linked_proposal_status=prop_status,
        linked_proposal_href=prop_href,
        linked_outcome_verdict=out_verdict,
        linked_outcome_href=out_href,
        linked_causal_experiment_id=causal_pub,
        linked_causal_href=causal_href,
    )


def _serialize_study_summary(
    session: Session,
    row: SimulationStudy,
    latest_ver: SimulationStudyVersion,
    *,
    current_user: AuthUserPublic,
    owner_username: str | None,
    loc_names: dict[str, str],
    active_snapshot_id: str | None,
) -> SimulationStudySummaryItem:
    filters = ScenarioScopeFilters.model_validate_json(latest_ver.scope_filters_json)
    actual_b = SeparatedActualBaseline.model_validate_json(latest_ver.baseline_actuals_json)
    sim_r = SimulatedRiskSummary.model_validate_json(latest_ver.simulated_summary_json)

    is_owner = row.owner_user_id == current_user.id
    can_sim = "scenarios:simulate" in current_user.permissions
    can_shr = "scenarios:share" in current_user.permissions

    roles_raw = _load_json_list_str(row.shared_roles_json)
    valid_roles: list[UserRole] = [
        r for r in roles_raw if r in ("admin", "manager", "analyst", "viewer")
    ]  # type: ignore[misc]
    shared_uids = _load_json_list_int(row.shared_user_ids_json)

    is_stale = bool(
        active_snapshot_id
        and row.pinned_snapshot_id
        and active_snapshot_id != row.pinned_snapshot_id
    )
    scope_summary = format_scope_summary_vi(
        filters=filters,
        location_name_map=loc_names,
        period_start=actual_b.period_start,
        period_end=actual_b.period_end,
    )
    closed_loop = _build_closed_loop_summary(session, row)

    return SimulationStudySummaryItem(
        study_id=row.public_id,
        study_code=row.study_code,
        title=row.title,
        description=row.description,
        study_kind=row.study_kind,  # type: ignore[arg-type]
        objective_metric=row.objective_metric,  # type: ignore[arg-type]
        objective_label_vi=sim_r.objective_label_vi,
        unit_code=sim_r.unit_code,
        feasibility_status=row.feasibility_status,  # type: ignore[arg-type]
        cost_provenance_status=row.cost_provenance_status,  # type: ignore[arg-type]
        owner_user_id=int(row.owner_user_id),
        owner_username=owner_username,
        is_owner=is_owner,
        can_edit=(is_owner and can_sim),
        can_share=(is_owner and can_shr),
        share_mode=row.share_mode,  # type: ignore[arg-type]
        shared_roles=valid_roles,
        shared_user_ids=shared_uids,
        scope_mode=row.scope_mode,  # type: ignore[arg-type]
        location_id=row.location_public_id,
        scope_summary_vi=scope_summary,
        pinned_snapshot_id=row.pinned_snapshot_id,
        is_snapshot_stale=is_stale,
        is_pinned_to_overview=bool(row.is_pinned_to_overview),
        current_version=int(row.current_version),
        random_seed=int(row.random_seed),
        num_trials=int(row.num_trials),
        actual_reference_value=(
            float(actual_b.actual_revenue_vnd)
            if row.study_kind == "STOCK_BUDGET_OPTIMIZATION"
            else float(sim_r.reference_actual_horizon_value)
        ),
        expected_outcome_value=float(latest_ver.expected_outcome_value),
        p05_var95_value=float(latest_ver.p05_var95_value),
        p95_best_value=float(latest_ver.p95_best_value),
        cvar95_value=float(latest_ver.cvar95_value),
        downside_prob_pct=float(latest_ver.downside_prob_pct),
        risk_adjusted_score_balanced=float(latest_ver.risk_adjusted_score_balanced),
        budget_cap_vnd=int(latest_ver.budget_cap_vnd) if latest_ver.budget_cap_vnd is not None else None,
        allocated_budget_vnd=int(latest_ver.allocated_budget_vnd),
        closed_loop=closed_loop,
        auto_execution_enabled=False,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _serialize_version_detail(
    session: Session,
    study: SimulationStudy,
    ver: SimulationStudyVersion,
    *,
    creator_username: str | None,
    loc_id_to_pub_name: dict[int, tuple[str, str]],
) -> SimulationStudyVersionDetail:
    filters = ScenarioScopeFilters.model_validate_json(ver.scope_filters_json)
    mc_assump: MonteCarloAssumptionsInput | None = None
    opt_assump: OptimizationAssumptionsInput | None = None
    if study.study_kind == "MONTE_CARLO_SCENARIO":
        mc_assump = MonteCarloAssumptionsInput.model_validate_json(ver.assumptions_json)
    else:
        opt_assump = OptimizationAssumptionsInput.model_validate_json(ver.assumptions_json)

    actual_b = SeparatedActualBaseline.model_validate_json(ver.baseline_actuals_json)
    sim_r = SimulatedRiskSummary.model_validate_json(ver.simulated_summary_json)
    ht_raw = json.loads(ver.histogram_and_tornado_json)
    hist = [HistogramBinItem.model_validate(b) for b in ht_raw.get("histogram_bins", [])]
    torn = [TornadoSensitivityItem.model_validate(t) for t in ht_raw.get("tornado_sensitivity", [])]
    c_ver = ConstraintVerificationReport.model_validate_json(ver.constraint_verification_json)
    bms = [PolicyBenchmarkItem.model_validate(b) for b in json.loads(ver.policy_benchmarks_json)]

    ai_exp: ScenarioAiExplanationPayload | None = None
    if ver.ai_explanation_json:
        try:
            ai_exp = ScenarioAiExplanationPayload.model_validate_json(ver.ai_explanation_json)
        except Exception:
            ai_exp = None

    db_lines = list(
        session.scalars(
            select(SimulationAllocationLine)
            .where(SimulationAllocationLine.version_id == ver.id)
            .order_by(SimulationAllocationLine.line_order.asc())
        ).all()
    )
    alloc_items: list[OptimizationAllocationLineItem] = []
    for ln in db_lines:
        l_pub, l_name = loc_id_to_pub_name.get(
            int(ln.destination_location_id), ("unknown", "Chi nhánh")
        )
        alloc_items.append(
            OptimizationAllocationLineItem(
                line_order=int(ln.line_order),
                location_id=l_pub,
                location_name=l_name,
                external_product_id=ln.external_product_id_snapshot,
                product_name=ln.product_name_snapshot,
                category=ln.category_snapshot,
                base_unit=ln.base_unit_snapshot,
                eligibility_status=ln.eligibility_status,  # type: ignore[arg-type]
                cost_provenance=ln.cost_provenance,  # type: ignore[arg-type]
                lead_time_provenance=ln.lead_time_provenance,  # type: ignore[arg-type]
                inventory_position_qty=int(ln.inventory_position_qty),
                expected_demand_units=float(ln.expected_demand_units),
                lead_time_days=ln.lead_time_days,
                unit_selling_price_vnd=int(ln.unit_selling_price_vnd),
                unit_cost_base_vnd=(
                    int(Decimal(str(ln.unit_cost_base_vnd)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
                    if ln.unit_cost_base_vnd is not None
                    else None
                ),
                moq_base_units=ln.moq_base_units,
                order_multiple_base_units=ln.order_multiple_base_units,
                recommended_transfer_qty=int(ln.recommended_transfer_qty),
                recommended_buy_base_qty=int(ln.recommended_buy_base_qty),
                recommended_promo_budget_vnd=int(ln.recommended_promo_budget_vnd),
                allocated_spend_vnd=int(ln.allocated_spend_vnd),
                expected_net_benefit_vnd=int(ln.expected_net_benefit_vnd),
                simulated_fill_rate_pct=float(ln.simulated_fill_rate_pct),
                simulated_stockout_prob_pct=float(ln.simulated_stockout_prob_pct),
                simple_policy_buy_base_qty=int(ln.simple_policy_buy_base_qty),
                simple_policy_net_benefit_vnd=int(ln.simple_policy_net_benefit_vnd),
                blocking_or_note_vi=ln.blocking_or_note_vi,
            )
        )

    return SimulationStudyVersionDetail(
        version_id=ver.public_id,
        version_number=int(ver.version_number),
        pinned_snapshot_id=ver.pinned_snapshot_id,
        random_seed=int(ver.random_seed),
        num_trials=int(ver.num_trials),
        filters=filters,
        monte_carlo_assumptions=mc_assump,
        optimization_assumptions=opt_assump,
        actual_baseline=actual_b,
        simulated_risk=sim_r,
        histogram_bins=hist,
        tornado_sensitivity=torn,
        constraint_verification=c_ver,
        policy_benchmarks=bms,
        allocation_lines=alloc_items,
        ai_explanation=ai_exp,
        change_note=ver.change_note,
        created_by_username=creator_username,
        created_at=ver.created_at,
    )


def _persist_allocation_lines_in_tx(
    session: Session,
    *,
    source_namespace: str,
    version_id: int,
    lines: list[OptimizationAllocationLineItem],
) -> None:
    if not lines:
        return
    loc_rows = session.scalars(
        select(OrgLocation).where(OrgLocation.source_namespace == source_namespace)
    ).all()
    loc_by_pub = {str(r.public_id): int(r.id) for r in loc_rows}
    prod_rows = session.scalars(
        select(Product).where(Product.source_namespace == source_namespace)
    ).all()
    prod_by_ext = {str(p.external_product_id): int(p.id) for p in prod_rows}

    for ln in lines:
        lid = loc_by_pub.get(ln.location_id)
        pid = prod_by_ext.get(ln.external_product_id)
        if lid is None or pid is None:
            continue
        session.add(
            SimulationAllocationLine(
                public_id=_gen_id("saln"),
                version_id=version_id,
                line_order=ln.line_order,
                destination_location_id=lid,
                product_id=pid,
                external_product_id_snapshot=ln.external_product_id,
                product_name_snapshot=ln.product_name,
                category_snapshot=ln.category,
                base_unit_snapshot=ln.base_unit,
                eligibility_status=ln.eligibility_status,
                cost_provenance=ln.cost_provenance,
                lead_time_provenance=ln.lead_time_provenance,
                inventory_position_qty=ln.inventory_position_qty,
                expected_demand_units=Decimal(str(ln.expected_demand_units)),
                lead_time_days=ln.lead_time_days,
                unit_selling_price_vnd=Decimal(ln.unit_selling_price_vnd),
                unit_cost_base_vnd=(
                    Decimal(ln.unit_cost_base_vnd)
                    if ln.unit_cost_base_vnd is not None
                    else None
                ),
                moq_base_units=ln.moq_base_units,
                order_multiple_base_units=ln.order_multiple_base_units,
                recommended_transfer_qty=ln.recommended_transfer_qty,
                recommended_buy_base_qty=ln.recommended_buy_base_qty,
                recommended_promo_budget_vnd=Decimal(ln.recommended_promo_budget_vnd),
                allocated_spend_vnd=Decimal(ln.allocated_spend_vnd),
                expected_net_benefit_vnd=Decimal(ln.expected_net_benefit_vnd),
                simulated_fill_rate_pct=Decimal(str(ln.simulated_fill_rate_pct)),
                simulated_stockout_prob_pct=Decimal(str(ln.simulated_stockout_prob_pct)),
                simple_policy_buy_base_qty=ln.simple_policy_buy_base_qty,
                simple_policy_net_benefit_vnd=Decimal(ln.simple_policy_net_benefit_vnd),
                blocking_or_note_vi=ln.blocking_or_note_vi,
            )
        )


def preview_monte_carlo(
    settings: Settings,
    current_user: AuthUserPublic,
    payload: MonteCarloPreviewRequest,
) -> MonteCarloPreviewResponse:
    from app.modules.simulation.engine import run_monte_carlo_simulation

    if settings.database_url:
        with session_scope(settings) as session:
            return run_monte_carlo_simulation(
                settings,
                session=session,
                current_user=current_user,
                filters=payload.filters,
                assumptions=payload.assumptions,
            )
    return run_monte_carlo_simulation(
        settings,
        session=None,
        current_user=current_user,
        filters=payload.filters,
        assumptions=payload.assumptions,
    )


def preview_optimization(
    settings: Settings,
    current_user: AuthUserPublic,
    payload: OptimizationPreviewRequest,
) -> OptimizationPreviewResponse:
    from app.modules.simulation.engine import run_stock_budget_optimization

    if settings.database_url:
        with session_scope(settings) as session:
            return run_stock_budget_optimization(
                settings,
                session=session,
                current_user=current_user,
                filters=payload.filters,
                assumptions=payload.assumptions,
            )
    return run_stock_budget_optimization(
        settings,
        session=None,
        current_user=current_user,
        filters=payload.filters,
        assumptions=payload.assumptions,
    )


def get_simulation_workspace(
    settings: Settings,
    current_user: AuthUserPublic,
    *,
    location_id: str | None = None,
    category: str | None = None,
    product_id: str | None = None,
) -> SimulationWorkspaceResponse:
    from app.modules.simulation.engine import collect_candidate_readiness_options

    can_sim = "scenarios:simulate" in current_user.permissions
    can_shr = "scenarios:share" in current_user.permissions
    can_prop = "decisions:propose" in current_user.permissions
    can_ai = "assistant:use" in current_user.permissions
    scope_filters = ScenarioScopeFilters(
        location_id=location_id,
        category=category,
        product_id=product_id,
    )

    if not settings.database_url:
        ctx, _, readiness = collect_candidate_readiness_options(
            settings,
            session=None,
            current_user=current_user,
            filters=scope_filters,
        )
        return hide_cost(
            current_user,
            SimulationWorkspaceResponse(
                can_simulate=can_sim,
                can_share=can_shr,
                can_propose_decision=can_prop,
                can_use_ai_explain=can_ai,
                active_snapshot_id=ctx.active_snapshot_id,
                candidates_readiness=readiness,
                causal_experiment_options=[],
                share_recipients=[],
                studies=[],
                saved_comparisons=[],
            ),
        )

    with session_scope(settings) as session:
        ctx, _, readiness = collect_candidate_readiness_options(
            settings,
            session=session,
            current_user=current_user,
            filters=scope_filters,
        )
        ns = ctx.source_namespace
        loc_names = _load_location_names(session, ns)

        all_studies = list(
            session.scalars(
                select(SimulationStudy)
                .where(
                    SimulationStudy.source_namespace == ns,
                    SimulationStudy.status == "ACTIVE",
                )
                .order_by(SimulationStudy.updated_at.desc(), SimulationStudy.id.desc())
            ).all()
        )
        shared = [
            r
            for r in all_studies
            if _study_shared_with(r, current_user) and _study_in_scope(r, ctx.scope)
        ]
        visible = [r for r in shared if _objective_permitted(r.objective_metric, current_user)]

        latest_ver_by_id: dict[int, SimulationStudyVersion] = {}
        if visible:
            sids = [int(r.id) for r in visible]
            vers = session.scalars(
                select(SimulationStudyVersion)
                .where(SimulationStudyVersion.study_id.in_(sids))
                .order_by(
                    SimulationStudyVersion.study_id.asc(),
                    SimulationStudyVersion.version_number.desc(),
                )
            ).all()
            for v in vers:
                latest_ver_by_id.setdefault(int(v.study_id), v)

        uname_map = _load_usernames_map(session, {int(r.owner_user_id) for r in visible})
        study_items: list[SimulationStudySummaryItem] = []
        for row in visible:
            lv = latest_ver_by_id.get(int(row.id))
            if lv is None:
                continue
            study_items.append(
                _serialize_study_summary(
                    session,
                    row,
                    lv,
                    current_user=current_user,
                    owner_username=uname_map.get(int(row.owner_user_id)),
                    loc_names=loc_names,
                    active_snapshot_id=ctx.active_snapshot_id,
                )
            )

        causal_opts: list[dict[str, str]] = []
        exp_rows = session.scalars(
            select(CausalExperiment)
            .where(CausalExperiment.source_namespace == ns)
            .order_by(CausalExperiment.updated_at.desc())
            .limit(20)
        ).all()
        for e in exp_rows:
            if ctx.scope.enforced and not ctx.scope.has_all_access:
                if not e.location_public_id or e.location_public_id not in ctx.scope.allowed_location_public_ids:
                    continue
            causal_opts.append(
                {
                    "experiment_id": str(e.public_id),
                    "label_vi": f"{e.experiment_code} — {e.title}",
                }
            )

        recipients: list[ScenarioShareRecipientOption] = []
        if can_shr:
            for u in session.scalars(
                select(AuthUser)
                .where(AuthUser.is_active.is_(True), AuthUser.id != current_user.id)
                .order_by(AuthUser.display_name.asc())
            ).all():
                recipients.append(
                    ScenarioShareRecipientOption(
                        user_id=int(u.id),
                        username=u.username,
                        display_name=u.display_name,
                        role=u.role,  # type: ignore[arg-type]
                    )
                )

        comp_rows = session.scalars(
            select(SimulationComparisonSet)
            .where(
                SimulationComparisonSet.source_namespace == ns,
                SimulationComparisonSet.owner_user_id == current_user.id,
            )
            .order_by(SimulationComparisonSet.created_at.desc())
            .limit(10)
        ).all()
        saved_comps: list[SimulationComparisonResponse] = []
        for cr in comp_rows:
            try:
                comp_obj = SimulationComparisonResponse.model_validate_json(
                    cr.comparison_payload_json
                )
                if not all(
                    _objective_permitted(item.study.objective_metric, current_user)
                    for item in comp_obj.items
                ):
                    continue
                ai_c = (
                    ScenarioAiExplanationPayload.model_validate_json(cr.ai_explanation_json)
                    if cr.ai_explanation_json
                    else None
                )
                saved_comps.append(
                    comp_obj.model_copy(
                        update={
                            "comparison_id": cr.public_id,
                            "ai_explanation": ai_c,
                            "created_at": cr.created_at,
                        }
                    )
                )
            except Exception:
                continue

        return hide_cost(
            current_user,
            SimulationWorkspaceResponse(
                can_simulate=can_sim,
                can_share=can_shr,
                can_propose_decision=can_prop,
                can_use_ai_explain=can_ai,
                active_snapshot_id=ctx.active_snapshot_id,
                candidates_readiness=readiness,
                causal_experiment_options=causal_opts,
                share_recipients=recipients,
                studies=study_items,
                saved_comparisons=saved_comps,
                cost_restricted_studies_count=len(shared) - len(visible),
            ),
        )


def get_simulation_overview_summary(
    settings: Settings,
    current_user: AuthUserPublic,
    *,
    location_id: str | None = None,
) -> SimulationOverviewSummaryResponse:
    """0-LLM-call summary for Dashboard Overview with strict Actual vs Simulated separation."""
    default_loop = ClosedLoopLinkageSummary(
        overview_href="/dashboard",
        scenario_study_href="/scenarios?tab=monte_carlo",
    )
    banner_vi = (
        "Số liệu Thực tế kỳ nền và Kết quả Mô phỏng giả định luôn được hiển thị ở hai cột riêng biệt; "
        "mọi phương án tối ưu chỉ chuyển thành Đề xuất chờ duyệt, không tự động đặt hàng hay ghi đè số thực tế."
    )
    if not settings.database_url:
        return SimulationOverviewSummaryResponse(
            has_active_study=False,
            actual_vs_simulated_banner_vi=banner_vi,
            closed_loop=default_loop,
        )

    profile = resolve_sales_source_profile(settings, None)
    ns = profile.source_namespace
    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=ns,
        )
        if location_id and scope.enforced and not scope.has_all_access:
            assert_location_id_permitted(scope, location_id)

        loc_names = _load_location_names(session, ns)
        all_rows = list(
            session.scalars(
                select(SimulationStudy)
                .where(
                    SimulationStudy.source_namespace == ns,
                    SimulationStudy.status == "ACTIVE",
                )
                .order_by(
                    SimulationStudy.is_pinned_to_overview.desc(),
                    SimulationStudy.updated_at.desc(),
                    SimulationStudy.id.desc(),
                )
            ).all()
        )
        visible = [
            r
            for r in all_rows
            if _user_can_view_study(r, current_user, scope)
            and (not location_id or r.location_public_id == location_id)
        ]
        if not visible:
            return SimulationOverviewSummaryResponse(
                has_active_study=False,
                actual_vs_simulated_banner_vi=banner_vi,
                closed_loop=default_loop,
            )

        featured_row = visible[0]
        lv = session.scalar(
            select(SimulationStudyVersion)
            .where(SimulationStudyVersion.study_id == featured_row.id)
            .order_by(SimulationStudyVersion.version_number.desc())
        )
        if lv is None:
            return SimulationOverviewSummaryResponse(
                has_active_study=False,
                actual_vs_simulated_banner_vi=banner_vi,
                closed_loop=default_loop,
            )

        uname_map = _load_usernames_map(session, {int(featured_row.owner_user_id)})
        active_snap_id = _resolve_active_gold_snapshot_id(settings, ns)
        featured_summary = _serialize_study_summary(
            session,
            featured_row,
            lv,
            current_user=current_user,
            owner_username=uname_map.get(int(featured_row.owner_user_id)),
            loc_names=loc_names,
            active_snapshot_id=active_snap_id,
        )

        feasible_opt_cnt = sum(
            1
            for r in visible
            if r.study_kind == "STOCK_BUDGET_OPTIMIZATION" and r.feasibility_status == "FEASIBLE"
        )
        prop_ids = [int(r.linked_decision_proposal_id) for r in visible if r.linked_decision_proposal_id is not None]
        eval_cnt = 0
        if prop_ids:
            eval_cnt = int(
                session.scalar(
                    select(func.count(DecisionOutcomeEvaluation.id)).where(
                        DecisionOutcomeEvaluation.proposal_id.in_(prop_ids)
                    )
                )
                or 0
            )

        return SimulationOverviewSummaryResponse(
            has_active_study=True,
            total_studies_count=len(visible),
            feasible_optimizations_count=feasible_opt_cnt,
            linked_proposals_count=len(prop_ids),
            evaluated_outcomes_count=eval_cnt,
            featured_study=featured_summary,
            actual_vs_simulated_banner_vi=banner_vi,
            closed_loop=featured_summary.closed_loop,
        )


def create_simulation_study(
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateSimulationStudyRequest,
) -> SimulationStudyDetailResponse:
    from app.modules.simulation.engine import (
        run_monte_carlo_simulation,
        run_stock_budget_optimization,
    )

    _require_db(settings)
    now = _utc_now()

    with session_scope(settings) as session:
        if payload.study_kind == "MONTE_CARLO_SCENARIO":
            assert payload.monte_carlo_assumptions is not None
            mc_res = run_monte_carlo_simulation(
                settings,
                session=session,
                current_user=current_user,
                filters=payload.filters,
                assumptions=payload.monte_carlo_assumptions,
            )
            ns = resolve_sales_source_profile(settings, None).source_namespace
            pinned_snap = mc_res.pinned_snapshot_id
            pinned_gold = mc_res.pinned_gold_run_id
            pinned_fp = mc_res.pinned_source_fingerprint
            data_cls = mc_res.data_classification
            eff_filters = mc_res.filters
            obj_metric = mc_res.simulated_risk.objective_metric
            seed = mc_res.assumptions.random_seed
            trials = mc_res.assumptions.num_trials
            feas = mc_res.constraint_verification.feasibility_status
            cost_prov = mc_res.simulated_risk.cost_provenance_status
            assump_json = mc_res.assumptions.model_dump_json()
            actual_json = mc_res.actual_baseline.model_dump_json()
            sim_json = mc_res.simulated_risk.model_dump_json()
            ht_json = json.dumps(
                {
                    "histogram_bins": [b.model_dump(mode="json") for b in mc_res.histogram_bins],
                    "tornado_sensitivity": [t.model_dump(mode="json") for t in mc_res.tornado_sensitivity],
                },
                ensure_ascii=False,
            )
            c_json = mc_res.constraint_verification.model_dump_json()
            bm_json = "[]"
            alloc_lines: list[OptimizationAllocationLineItem] = []
            b_cap: Decimal | None = None
            b_alloc = Decimal(mc_res.constraint_verification.allocated_budget_vnd)
            sim_r = mc_res.simulated_risk
            causal_exp_pub = mc_res.assumptions.linked_causal_experiment_id
        else:
            assert payload.optimization_assumptions is not None
            opt_res = run_stock_budget_optimization(
                settings,
                session=session,
                current_user=current_user,
                filters=payload.filters,
                assumptions=payload.optimization_assumptions,
            )
            ns = resolve_sales_source_profile(settings, None).source_namespace
            pinned_snap = opt_res.pinned_snapshot_id
            pinned_gold = opt_res.pinned_gold_run_id
            pinned_fp = opt_res.pinned_source_fingerprint
            data_cls = opt_res.data_classification
            eff_filters = opt_res.filters
            obj_metric = opt_res.simulated_risk.objective_metric
            seed = opt_res.assumptions.random_seed
            trials = opt_res.assumptions.num_trials
            feas = opt_res.constraint_verification.feasibility_status
            cost_prov = opt_res.simulated_risk.cost_provenance_status
            assump_json = opt_res.assumptions.model_dump_json()
            actual_json = opt_res.actual_baseline.model_dump_json()
            sim_json = opt_res.simulated_risk.model_dump_json()
            ht_json = json.dumps(
                {
                    "histogram_bins": [b.model_dump(mode="json") for b in opt_res.histogram_bins],
                    "tornado_sensitivity": [t.model_dump(mode="json") for t in opt_res.tornado_sensitivity],
                },
                ensure_ascii=False,
            )
            c_json = opt_res.constraint_verification.model_dump_json()
            bm_json = json.dumps(
                [b.model_dump(mode="json") for b in opt_res.policy_benchmarks],
                ensure_ascii=False,
            )
            alloc_lines = opt_res.allocation_lines
            b_cap = opt_res.assumptions.budget_cap_vnd
            b_alloc = Decimal(opt_res.constraint_verification.allocated_budget_vnd)
            sim_r = opt_res.simulated_risk
            causal_exp_pub = None

        linked_scen_db_id: int | None = None
        if payload.linked_scenario_id:
            s_row = session.scalar(
                select(WhatIfScenario.id).where(
                    WhatIfScenario.source_namespace == ns,
                    WhatIfScenario.public_id == payload.linked_scenario_id,
                )
            )
            if s_row is not None:
                linked_scen_db_id = int(s_row)

        linked_exp_db_id: int | None = None
        if causal_exp_pub:
            e_row = session.scalar(
                select(CausalExperiment.id).where(
                    CausalExperiment.source_namespace == ns,
                    CausalExperiment.public_id == causal_exp_pub,
                )
            )
            if e_row is not None:
                linked_exp_db_id = int(e_row)

        if payload.pin_to_overview:
            for prev_pin in session.scalars(
                select(SimulationStudy).where(
                    SimulationStudy.source_namespace == ns,
                    SimulationStudy.owner_user_id == current_user.id,
                    SimulationStudy.is_pinned_to_overview.is_(True),
                )
            ).all():
                prev_pin.is_pinned_to_overview = False

        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=ns,
        )
        scope_mode = (
            "SCOPED"
            if (eff_filters.location_id or (scope.enforced and not scope.has_all_access))
            else "ALL_LOCATIONS"
        )
        loc_pub_id = eff_filters.location_id
        if not loc_pub_id and scope.enforced and not scope.has_all_access and len(scope.allowed_location_public_ids) == 1:
            loc_pub_id = next(iter(scope.allowed_location_public_ids))

        study = SimulationStudy(
            public_id=_gen_id("sstd"),
            source_namespace=ns,
            study_code=_gen_study_code(payload.study_kind, now),
            owner_user_id=current_user.id,
            title=payload.title,
            description=payload.description,
            study_kind=payload.study_kind,
            objective_metric=obj_metric,
            status="ACTIVE",
            share_mode="PRIVATE",
            shared_roles_json="[]",
            shared_user_ids_json="[]",
            scope_mode=scope_mode,
            location_public_id=loc_pub_id,
            category=eff_filters.category,
            external_product_id=eff_filters.product_id,
            pinned_snapshot_id=pinned_snap,
            pinned_gold_run_id=pinned_gold,
            pinned_source_fingerprint=pinned_fp,
            data_classification=data_cls,
            random_seed=seed,
            num_trials=trials,
            feasibility_status=feas,
            cost_provenance_status=cost_prov,
            execution_mode="PROPOSAL_ONLY_NO_AUTO_EXECUTION",
            auto_execution_enabled=False,
            is_pinned_to_overview=bool(payload.pin_to_overview),
            current_version=1,
            linked_scenario_id=linked_scen_db_id,
            linked_causal_experiment_id=linked_exp_db_id,
            created_at=now,
            updated_at=now,
        )
        session.add(study)
        session.flush()

        ver = SimulationStudyVersion(
            public_id=_gen_id("sstv"),
            study_id=int(study.id),
            version_number=1,
            pinned_snapshot_id=pinned_snap,
            random_seed=seed,
            num_trials=trials,
            scope_filters_json=eff_filters.model_dump_json(),
            assumptions_json=assump_json,
            baseline_actuals_json=actual_json,
            simulated_summary_json=sim_json,
            histogram_and_tornado_json=ht_json,
            constraint_verification_json=c_json,
            policy_benchmarks_json=bm_json,
            ai_explanation_json=None,
            expected_outcome_value=Decimal(str(sim_r.mean_value)),
            p05_var95_value=Decimal(str(sim_r.p05_var95_value)),
            p50_median_value=Decimal(str(sim_r.p50_median_value)),
            p95_best_value=Decimal(str(sim_r.p95_best_value)),
            cvar95_value=Decimal(str(sim_r.cvar95_expected_shortfall_value)),
            downside_prob_pct=Decimal(str(sim_r.downside_prob_vs_reference_pct)),
            risk_adjusted_score_balanced=Decimal(str(sim_r.risk_adjusted_balanced)),
            budget_cap_vnd=b_cap,
            allocated_budget_vnd=b_alloc,
            change_note=payload.change_note or "Khởi tạo phương án mô phỏng / tối ưu",
            created_by_user_id=current_user.id,
            created_at=now,
        )
        session.add(ver)
        session.flush()

        _persist_allocation_lines_in_tx(
            session,
            source_namespace=ns,
            version_id=int(ver.id),
            lines=alloc_lines,
        )

        session.add(
            SimulationAuditEvent(
                public_id=_gen_id("sevt"),
                source_namespace=ns,
                study_id=int(study.id),
                version_number=1,
                event_type="STUDY_CREATED",
                actor_user_id=current_user.id,
                note_vi=payload.change_note or "Lưu phương án phiên bản v1",
                metadata_json=json.dumps(
                    {"study_kind": payload.study_kind, "feasibility_status": feas},
                    ensure_ascii=False,
                ),
                created_at=now,
            )
        )
        _emit_central_audit_safe_in_tx(
            session,
            source_namespace=ns,
            event_action="SIMULATION_STUDY_CREATED",
            current_user=current_user,
            target_type="simulation_study",
            target_id=study.public_id,
            summary_vi=f"Lưu phương án {study.study_code} ({payload.study_kind}) v1.",
            details={
                "study_code": study.study_code,
                "study_kind": payload.study_kind,
                "feasibility_status": feas,
                "random_seed": seed,
            },
        )
        study_pub = study.public_id
        session.commit()

    return get_simulation_study_detail(settings, current_user, study_pub)


def get_simulation_study_detail(
    settings: Settings,
    current_user: AuthUserPublic,
    study_id: str,
) -> SimulationStudyDetailResponse:
    _require_db(settings)
    ns = resolve_sales_source_profile(settings, None).source_namespace

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=ns,
        )
        row = session.scalar(
            select(SimulationStudy).where(
                SimulationStudy.source_namespace == ns,
                SimulationStudy.public_id == study_id,
                SimulationStudy.status == "ACTIVE",
            )
        )
        if row is None:
            raise SimulationNotFoundError()
        if not _study_visible_by_acl(row, current_user):
            raise SimulationAccessDeniedError()
        _ensure_study_scope_accessible(row, scope)

        versions = list(
            session.scalars(
                select(SimulationStudyVersion)
                .where(SimulationStudyVersion.study_id == row.id)
                .order_by(SimulationStudyVersion.version_number.desc())
            ).all()
        )
        if not versions:
            raise SimulationNotFoundError()

        events = list(
            session.scalars(
                select(SimulationAuditEvent)
                .where(SimulationAuditEvent.study_id == row.id)
                .order_by(SimulationAuditEvent.id.desc())
                .limit(30)
            ).all()
        )

        uids = {int(row.owner_user_id)}
        for v in versions:
            if v.created_by_user_id is not None:
                uids.add(int(v.created_by_user_id))
        for ev in events:
            if ev.actor_user_id is not None:
                uids.add(int(ev.actor_user_id))
        uname_map = _load_usernames_map(session, uids)
        loc_names = _load_location_names(session, ns)
        loc_id_map = {
            int(l.id): (str(l.public_id), str(l.location_name))
            for l in session.scalars(
                select(OrgLocation).where(OrgLocation.source_namespace == ns)
            ).all()
        }

        active_snap_id = _resolve_active_gold_snapshot_id(settings, ns)
        summary = _serialize_study_summary(
            session,
            row,
            versions[0],
            current_user=current_user,
            owner_username=uname_map.get(int(row.owner_user_id)),
            loc_names=loc_names,
            active_snapshot_id=active_snap_id,
        )
        ver_details = [
            _serialize_version_detail(
                session,
                row,
                v,
                creator_username=uname_map.get(int(v.created_by_user_id))
                if v.created_by_user_id is not None
                else None,
                loc_id_to_pub_name=loc_id_map,
            )
            for v in versions
        ]
        # An earlier version may have measured profit even when the current one measures revenue.
        ver_details = [
            v for v in ver_details if _objective_permitted(v.simulated_risk.objective_metric, current_user)
        ]
        ev_items = [
            SimulationAuditEventItem(
                event_id=ev.public_id,
                version_number=int(ev.version_number),
                event_type=ev.event_type,
                actor_username=uname_map.get(int(ev.actor_user_id))
                if ev.actor_user_id is not None
                else None,
                note_vi=ev.note_vi,
                created_at=ev.created_at,
            )
            for ev in events
        ]

        return hide_cost(
            current_user,
            SimulationStudyDetailResponse(
                study=summary,
                active_version=ver_details[0],
                versions=ver_details,
                audit_events=ev_items,
                auto_execution_enabled=False,
                operational_write_executed=False,
            ),
        )


def update_simulation_study(
    settings: Settings,
    current_user: AuthUserPublic,
    study_id: str,
    payload: UpdateSimulationStudyRequest,
) -> SimulationStudyDetailResponse:
    from app.modules.simulation.engine import (
        run_monte_carlo_simulation,
        run_stock_budget_optimization,
    )

    _require_db(settings)
    ns = resolve_sales_source_profile(settings, None).source_namespace
    now = _utc_now()

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=ns,
        )
        row = session.scalar(
            select(SimulationStudy)
            .where(
                SimulationStudy.source_namespace == ns,
                SimulationStudy.public_id == study_id,
                SimulationStudy.status == "ACTIVE",
            )
            .with_for_update()
        )
        if row is None:
            raise SimulationNotFoundError()
        if row.owner_user_id != current_user.id:
            raise SimulationAccessDeniedError(
                "Chỉ người tạo phương án mới có quyền lưu phiên bản mới."
            )
        _ensure_study_scope_accessible(row, scope)

        prev_ver = session.scalar(
            select(SimulationStudyVersion)
            .where(SimulationStudyVersion.study_id == row.id)
            .order_by(SimulationStudyVersion.version_number.desc())
        )
        if prev_ver is None:
            raise SimulationNotFoundError()

        base_filters = (
            payload.filters
            if payload.filters is not None
            else ScenarioScopeFilters.model_validate_json(prev_ver.scope_filters_json)
        )
        if payload.rebind_to_active_snapshot:
            base_filters = base_filters.model_copy(update={"pinned_snapshot_id": None})
        elif base_filters.pinned_snapshot_id is None and row.pinned_snapshot_id:
            base_filters = base_filters.model_copy(update={"pinned_snapshot_id": row.pinned_snapshot_id})

        recompute_needed = (
            payload.filters is not None
            or payload.monte_carlo_assumptions is not None
            or payload.optimization_assumptions is not None
            or payload.rebind_to_active_snapshot
        )

        if payload.title is not None:
            row.title = payload.title
        if payload.description is not None:
            row.description = payload.description
        if payload.pin_to_overview is not None:
            if payload.pin_to_overview:
                for p in session.scalars(
                    select(SimulationStudy).where(
                        SimulationStudy.source_namespace == ns,
                        SimulationStudy.owner_user_id == current_user.id,
                        SimulationStudy.is_pinned_to_overview.is_(True),
                        SimulationStudy.id != row.id,
                    )
                ).all():
                    p.is_pinned_to_overview = False
            row.is_pinned_to_overview = bool(payload.pin_to_overview)

        if recompute_needed:
            next_vnum = int(row.current_version) + 1
            if row.study_kind == "MONTE_CARLO_SCENARIO":
                mc_in = (
                    payload.monte_carlo_assumptions
                    if payload.monte_carlo_assumptions is not None
                    else MonteCarloAssumptionsInput.model_validate_json(prev_ver.assumptions_json)
                )
                mc_res = run_monte_carlo_simulation(
                    settings,
                    session=session,
                    current_user=current_user,
                    filters=base_filters,
                    assumptions=mc_in,
                )
                row.pinned_snapshot_id = mc_res.pinned_snapshot_id
                row.pinned_gold_run_id = mc_res.pinned_gold_run_id
                row.pinned_source_fingerprint = mc_res.pinned_source_fingerprint
                row.objective_metric = mc_res.simulated_risk.objective_metric
                row.random_seed = mc_res.assumptions.random_seed
                row.num_trials = mc_res.assumptions.num_trials
                row.feasibility_status = mc_res.constraint_verification.feasibility_status
                row.cost_provenance_status = mc_res.simulated_risk.cost_provenance_status
                row.current_version = next_vnum
                sim_r = mc_res.simulated_risk

                new_ver = SimulationStudyVersion(
                    public_id=_gen_id("sstv"),
                    study_id=int(row.id),
                    version_number=next_vnum,
                    pinned_snapshot_id=mc_res.pinned_snapshot_id,
                    random_seed=mc_res.assumptions.random_seed,
                    num_trials=mc_res.assumptions.num_trials,
                    scope_filters_json=mc_res.filters.model_dump_json(),
                    assumptions_json=mc_res.assumptions.model_dump_json(),
                    baseline_actuals_json=mc_res.actual_baseline.model_dump_json(),
                    simulated_summary_json=sim_r.model_dump_json(),
                    histogram_and_tornado_json=json.dumps(
                        {
                            "histogram_bins": [b.model_dump(mode="json") for b in mc_res.histogram_bins],
                            "tornado_sensitivity": [
                                t.model_dump(mode="json") for t in mc_res.tornado_sensitivity
                            ],
                        },
                        ensure_ascii=False,
                    ),
                    constraint_verification_json=mc_res.constraint_verification.model_dump_json(),
                    policy_benchmarks_json="[]",
                    ai_explanation_json=None,
                    expected_outcome_value=Decimal(str(sim_r.mean_value)),
                    p05_var95_value=Decimal(str(sim_r.p05_var95_value)),
                    p50_median_value=Decimal(str(sim_r.p50_median_value)),
                    p95_best_value=Decimal(str(sim_r.p95_best_value)),
                    cvar95_value=Decimal(str(sim_r.cvar95_expected_shortfall_value)),
                    downside_prob_pct=Decimal(str(sim_r.downside_prob_vs_reference_pct)),
                    risk_adjusted_score_balanced=Decimal(str(sim_r.risk_adjusted_balanced)),
                    budget_cap_vnd=None,
                    allocated_budget_vnd=Decimal(mc_res.constraint_verification.allocated_budget_vnd),
                    change_note=payload.change_note or f"Cập nhật lên phiên bản v{next_vnum}",
                    created_by_user_id=current_user.id,
                    created_at=now,
                )
                session.add(new_ver)
                session.flush()
            else:
                opt_in = (
                    payload.optimization_assumptions
                    if payload.optimization_assumptions is not None
                    else OptimizationAssumptionsInput.model_validate_json(prev_ver.assumptions_json)
                )
                opt_res = run_stock_budget_optimization(
                    settings,
                    session=session,
                    current_user=current_user,
                    filters=base_filters,
                    assumptions=opt_in,
                )
                row.pinned_snapshot_id = opt_res.pinned_snapshot_id
                row.pinned_gold_run_id = opt_res.pinned_gold_run_id
                row.pinned_source_fingerprint = opt_res.pinned_source_fingerprint
                row.objective_metric = opt_res.simulated_risk.objective_metric
                row.random_seed = opt_res.assumptions.random_seed
                row.num_trials = opt_res.assumptions.num_trials
                row.feasibility_status = opt_res.constraint_verification.feasibility_status
                row.cost_provenance_status = opt_res.simulated_risk.cost_provenance_status
                row.current_version = next_vnum
                sim_r = opt_res.simulated_risk

                new_ver = SimulationStudyVersion(
                    public_id=_gen_id("sstv"),
                    study_id=int(row.id),
                    version_number=next_vnum,
                    pinned_snapshot_id=opt_res.pinned_snapshot_id,
                    random_seed=opt_res.assumptions.random_seed,
                    num_trials=opt_res.assumptions.num_trials,
                    scope_filters_json=opt_res.filters.model_dump_json(),
                    assumptions_json=opt_res.assumptions.model_dump_json(),
                    baseline_actuals_json=opt_res.actual_baseline.model_dump_json(),
                    simulated_summary_json=sim_r.model_dump_json(),
                    histogram_and_tornado_json=json.dumps(
                        {
                            "histogram_bins": [b.model_dump(mode="json") for b in opt_res.histogram_bins],
                            "tornado_sensitivity": [
                                t.model_dump(mode="json") for t in opt_res.tornado_sensitivity
                            ],
                        },
                        ensure_ascii=False,
                    ),
                    constraint_verification_json=opt_res.constraint_verification.model_dump_json(),
                    policy_benchmarks_json=json.dumps(
                        [b.model_dump(mode="json") for b in opt_res.policy_benchmarks],
                        ensure_ascii=False,
                    ),
                    ai_explanation_json=None,
                    expected_outcome_value=Decimal(str(sim_r.mean_value)),
                    p05_var95_value=Decimal(str(sim_r.p05_var95_value)),
                    p50_median_value=Decimal(str(sim_r.p50_median_value)),
                    p95_best_value=Decimal(str(sim_r.p95_best_value)),
                    cvar95_value=Decimal(str(sim_r.cvar95_expected_shortfall_value)),
                    downside_prob_pct=Decimal(str(sim_r.downside_prob_vs_reference_pct)),
                    risk_adjusted_score_balanced=Decimal(str(sim_r.risk_adjusted_balanced)),
                    budget_cap_vnd=opt_res.assumptions.budget_cap_vnd,
                    allocated_budget_vnd=Decimal(opt_res.constraint_verification.allocated_budget_vnd),
                    change_note=payload.change_note or f"Cập nhật lên phiên bản v{next_vnum}",
                    created_by_user_id=current_user.id,
                    created_at=now,
                )
                session.add(new_ver)
                session.flush()
                _persist_allocation_lines_in_tx(
                    session,
                    source_namespace=ns,
                    version_id=int(new_ver.id),
                    lines=opt_res.allocation_lines,
                )

            session.add(
                SimulationAuditEvent(
                    public_id=_gen_id("sevt"),
                    source_namespace=ns,
                    study_id=int(row.id),
                    version_number=next_vnum,
                    event_type="VERSION_ADDED",
                    actor_user_id=current_user.id,
                    note_vi=payload.change_note or f"Tạo phiên bản bất biến v{next_vnum}",
                    metadata_json="{}",
                    created_at=now,
                )
            )
            _emit_central_audit_safe_in_tx(
                session,
                source_namespace=ns,
                event_action="SIMULATION_STUDY_VERSION_ADDED",
                current_user=current_user,
                target_type="simulation_study",
                target_id=row.public_id,
                summary_vi=f"Cập nhật phương án {row.study_code} lên phiên bản v{next_vnum}.",
                details={"study_code": row.study_code, "version_number": next_vnum},
            )

        row.updated_at = now
        session.commit()

    return get_simulation_study_detail(settings, current_user, study_id)


def archive_simulation_study(
    settings: Settings,
    current_user: AuthUserPublic,
    study_id: str,
) -> None:
    _require_db(settings)
    ns = resolve_sales_source_profile(settings, None).source_namespace

    with session_scope(settings) as session:
        row = session.scalar(
            select(SimulationStudy)
            .where(
                SimulationStudy.source_namespace == ns,
                SimulationStudy.public_id == study_id,
                SimulationStudy.status == "ACTIVE",
            )
            .with_for_update()
        )
        if row is None:
            raise SimulationNotFoundError()
        if row.owner_user_id != current_user.id:
            raise SimulationAccessDeniedError("Chỉ người tạo mới có quyền lưu trữ phương án này.")
        row.status = "ARCHIVED"
        row.is_pinned_to_overview = False
        now_arch = _utc_now()
        row.updated_at = now_arch
        session.add(
            SimulationAuditEvent(
                public_id=_gen_id("sevt"),
                source_namespace=ns,
                study_id=int(row.id),
                version_number=int(row.current_version),
                event_type="STUDY_ARCHIVED",
                actor_user_id=current_user.id,
                note_vi="Lưu trữ (xóa mềm) phương án khỏi danh sách đang hoạt động.",
                metadata_json="{}",
                created_at=now_arch,
            )
        )
        _emit_central_audit_safe_in_tx(
            session,
            source_namespace=ns,
            event_action="SIMULATION_STUDY_ARCHIVED",
            current_user=current_user,
            target_type="simulation_study",
            target_id=row.public_id,
            summary_vi=f"Lưu trữ phương án {row.study_code}.",
            details={"study_code": row.study_code},
        )
        session.commit()


def share_simulation_study(
    settings: Settings,
    current_user: AuthUserPublic,
    study_id: str,
    payload: ShareScenarioRequest,
) -> SimulationStudySummaryItem:
    _require_db(settings)
    ns = resolve_sales_source_profile(settings, None).source_namespace
    now = _utc_now()

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=ns,
        )
        row = session.scalar(
            select(SimulationStudy)
            .where(
                SimulationStudy.source_namespace == ns,
                SimulationStudy.public_id == study_id,
                SimulationStudy.status == "ACTIVE",
            )
            .with_for_update()
        )
        if row is None:
            raise SimulationNotFoundError()
        if row.owner_user_id != current_user.id:
            raise SimulationAccessDeniedError("Chỉ người tạo mới được thay đổi quyền chia sẻ.")
        _ensure_study_scope_accessible(row, scope)

        row.share_mode = payload.share_mode
        row.shared_roles_json = json.dumps(
            sorted(set(payload.shared_roles)) if payload.share_mode == "ROLES" else []
        )
        row.shared_user_ids_json = json.dumps(
            sorted(set(payload.shared_user_ids)) if payload.share_mode == "USERS" else []
        )
        row.updated_at = now

        lv = session.scalar(
            select(SimulationStudyVersion)
            .where(SimulationStudyVersion.study_id == row.id)
            .order_by(SimulationStudyVersion.version_number.desc())
        )
        assert lv is not None
        session.add(
            SimulationAuditEvent(
                public_id=_gen_id("sevt"),
                source_namespace=ns,
                study_id=int(row.id),
                version_number=int(row.current_version),
                event_type="SHARE_UPDATED",
                actor_user_id=current_user.id,
                note_vi=f"Cập nhật chia sẻ sang {payload.share_mode}",
                metadata_json="{}",
                created_at=now,
            )
        )
        loc_names = _load_location_names(session, ns)
        uname_map = _load_usernames_map(session, {int(row.owner_user_id)})
        active_snap_id = _resolve_active_gold_snapshot_id(settings, ns)
        out = _serialize_study_summary(
            session,
            row,
            lv,
            current_user=current_user,
            owner_username=uname_map.get(int(row.owner_user_id)),
            loc_names=loc_names,
            active_snapshot_id=active_snap_id,
        )
        _emit_central_audit_safe_in_tx(
            session,
            source_namespace=ns,
            event_action="SIMULATION_STUDY_SHARED",
            current_user=current_user,
            target_type="simulation_study",
            target_id=row.public_id,
            summary_vi=f"Cập nhật chia sẻ phương án {row.study_code} sang chế độ {payload.share_mode}.",
            details={"study_code": row.study_code, "share_mode": payload.share_mode},
        )
        session.commit()
        return out


def compare_simulation_studies(
    settings: Settings,
    current_user: AuthUserPublic,
    payload: SimulationComparisonRequest,
) -> SimulationComparisonResponse:
    _require_db(settings)
    ns = resolve_sales_source_profile(settings, None).source_namespace
    lam = float(RISK_AVERSION_LAMBDAS[payload.risk_aversion_profile])
    now = _utc_now()

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=ns,
        )
        loc_names = _load_location_names(session, ns)
        active_snap_id = _resolve_active_gold_snapshot_id(settings, ns)

        loaded: list[tuple[SimulationStudy, SimulationStudyVersion, SimulationStudySummaryItem]] = []
        for sid in payload.study_ids:
            row = session.scalar(
                select(SimulationStudy).where(
                    SimulationStudy.source_namespace == ns,
                    SimulationStudy.public_id == sid,
                    SimulationStudy.status == "ACTIVE",
                )
            )
            if row is None:
                raise SimulationNotFoundError(f"Không tìm thấy phương án {sid}.")
            if not _study_visible_by_acl(row, current_user):
                raise SimulationAccessDeniedError()
            _ensure_study_scope_accessible(row, scope)
            lv = session.scalar(
                select(SimulationStudyVersion)
                .where(SimulationStudyVersion.study_id == row.id)
                .order_by(SimulationStudyVersion.version_number.desc())
            )
            if lv is None:
                raise SimulationNotFoundError()
            uname_map = _load_usernames_map(session, {int(row.owner_user_id)})
            summ = _serialize_study_summary(
                session,
                row,
                lv,
                current_user=current_user,
                owner_username=uname_map.get(int(row.owner_user_id)),
                loc_names=loc_names,
                active_snapshot_id=active_snap_id,
            )
            loaded.append((row, lv, summ))

        snaps = {s.pinned_snapshot_id for _, _, s in loaded}
        scopes = {(s.scope_mode, s.location_id, s.scope_summary_vi) for _, _, s in loaded}
        metrics = {s.objective_metric for _, _, s in loaded}
        has_decl_cost = any(
            s.cost_provenance_status in ("USER_DECLARED_ASSUMPTION", "MIXED_DECLARED_ASSUMPTION")
            for _, _, s in loaded
        )

        warnings_vi: list[str] = []
        if len(snaps) > 1:
            warnings_vi.append(
                "Các phương án đang chốt trên các phiên chụp dữ liệu khác nhau; nên đồng bộ cùng phiên chụp trước khi ra quyết định cuối."
            )
        if len(scopes) > 1:
            warnings_vi.append(
                "Các phương án đang áp dụng trên phạm vi chi nhánh, ngành hàng hoặc kỳ nền khác nhau."
            )
        if len(metrics) > 1:
            warnings_vi.append(
                "Các phương án có chỉ tiêu mục tiêu khác nhau; khuyến nghị xếp hạng chỉ so sánh trực tiếp giữa các phương án khả thi cùng đơn vị."
            )
        if has_decl_cost:
            warnings_vi.append(
                "Có ít nhất một phương án sử dụng giá vốn hoặc thời gian giao hàng do người dùng tự khai báo giả định."
            )

        scored: list[tuple[float, SimulationStudySummaryItem]] = []
        for _, _, summ in loaded:
            mean_v = summ.expected_outcome_value
            cvar_v = summ.cvar95_value
            util = mean_v - lam * max(0.0, mean_v - cvar_v)
            scored.append((round(util, 2), summ))

        # Feasible items rank ahead of infeasible ones
        scored.sort(
            key=lambda pair: (
                1 if pair[1].feasibility_status == "FEASIBLE" else 0,
                pair[0],
                -pair[1].downside_prob_pct,
            ),
            reverse=True,
        )

        rec_id: str | None = None
        if scored and scored[0][1].feasibility_status == "FEASIBLE" and not (len(metrics) > 1):
            rec_id = scored[0][1].study_id

        row_items: list[SimulationComparisonRowItem] = []
        for idx_r, (u_val, summ) in enumerate(scored, start=1):
            is_rec = rec_id == summ.study_id
            if summ.feasibility_status != "FEASIBLE":
                rat = "Không khuyến nghị do tập khả thi rỗng hoặc thiếu dữ liệu đầu vào xác thực."
            elif is_rec:
                rat = (
                    f"Đạt điểm hữu ích điều chỉnh rủi ro cao nhất ({u_val:,.0f}) theo khẩu vị λ = {lam:.2f} "
                    f"(trung bình nhóm xấu nhất: {summ.cvar95_value:,.0f}, rủi ro hụt nền: {summ.downside_prob_pct:.1f}%)."
                ).replace(",", ".")
            else:
                rat = (
                    f"Điểm điều chỉnh rủi ro đạt {u_val:,.0f} (kỳ vọng {summ.expected_outcome_value:,.0f}, trung bình nhóm xấu nhất: {summ.cvar95_value:,.0f})."
                ).replace(",", ".")
            row_items.append(
                SimulationComparisonRowItem(
                    study=summ,
                    risk_adjusted_utility=u_val,
                    rank_order=idx_r,
                    is_recommended=is_rec,
                    rationale_vi=rat,
                )
            )

        if rec_id is not None:
            winner = next(it.study for it in row_items if it.is_recommended)
            rec_summary = (
                f"Theo khẩu vị rủi ro đã chọn (λ = {lam:.2f}), phương án '{winner.title}' ({winner.study_code}) "
                "được khuyến nghị xem xét lập đề xuất phê duyệt nhờ cân bằng tốt nhất giữa giá trị kỳ vọng và mức bảo vệ trước các trường hợp xấu nhất."
            )
        elif len(metrics) > 1:
            rec_summary = (
                "Bảng đối chiếu chứa các chỉ tiêu mục tiêu khác đơn vị nên hệ thống giữ trung lập, không ép chọn một phương án duy nhất."
            )
        else:
            rec_summary = (
                "Chưa có phương án khả thi đạt đầy đủ điều kiện ràng buộc trong nhóm đang đối chiếu."
            )

        title_str = payload.comparison_title or "Đối chiếu phương án điều chỉnh rủi ro"
        resp = SimulationComparisonResponse(
            comparison_id=None,
            title=title_str,
            risk_aversion_profile=payload.risk_aversion_profile,
            risk_aversion_lambda=lam,
            recommended_study_id=rec_id,
            recommended_summary_vi=rec_summary,
            cross_snapshot_warning=(len(snaps) > 1),
            cross_scope_warning=(len(scopes) > 1),
            cross_metric_warning=(len(metrics) > 1),
            unverified_cost_override_warning=has_decl_cost,
            warnings_vi=warnings_vi,
            items=row_items,
            ai_explanation=None,
            created_at=now if payload.save_comparison else None,
        )

        if payload.save_comparison:
            comp_row = SimulationComparisonSet(
                public_id=_gen_id("scmp"),
                source_namespace=ns,
                owner_user_id=current_user.id,
                title=title_str,
                risk_aversion_profile=payload.risk_aversion_profile,
                risk_aversion_lambda=Decimal(str(lam)),
                compared_study_ids_json=json.dumps(payload.study_ids),
                recommended_study_public_id=rec_id,
                comparison_payload_json=resp.model_dump_json(),
                ai_explanation_json=None,
                created_at=now,
                updated_at=now,
            )
            session.add(comp_row)
            session.flush()
            resp = resp.model_copy(update={"comparison_id": comp_row.public_id, "created_at": now})
            comp_row.comparison_payload_json = resp.model_dump_json()
            _emit_central_audit_safe_in_tx(
                session,
                source_namespace=ns,
                event_action="SIMULATION_COMPARISON_SAVED",
                current_user=current_user,
                target_type="simulation_comparison",
                target_id=comp_row.public_id,
                summary_vi=f"Lưu bảng đối chiếu điều chỉnh rủi ro '{title_str}' ({len(payload.study_ids)} phương án).",
                details={
                    "comparison_id": comp_row.public_id,
                    "risk_aversion_profile": payload.risk_aversion_profile,
                    "study_count": len(payload.study_ids),
                },
            )
            session.commit()

        return resp


def propose_decision_from_simulation(
    settings: Settings,
    current_user: AuthUserPublic,
    study_id: str,
    payload: ProposeSimulationDecisionRequest,
) -> ProposeSimulationDecisionResponse:
    """Create a governed DecisionProposal (DECISION-50) from a feasible simulation/optimization study without auto-execution."""
    _require_db(settings)
    ns = resolve_sales_source_profile(settings, None).source_namespace
    now = _utc_now()

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=ns,
        )
        study = session.scalar(
            select(SimulationStudy)
            .where(
                SimulationStudy.source_namespace == ns,
                SimulationStudy.public_id == study_id,
                SimulationStudy.status == "ACTIVE",
            )
            .with_for_update()
        )
        if study is None:
            raise SimulationNotFoundError()
        if not _study_visible_by_acl(study, current_user):
            raise SimulationAccessDeniedError()
        _ensure_study_scope_accessible(study, scope)

        if study.feasibility_status != "FEASIBLE":
            raise SimulationConflictError(
                "Không thể chuyển phương án có tập khả thi rỗng hoặc thiếu dữ liệu đầu vào xác thực thành đề xuất phê duyệt.",
                error_code="SIMULATION_INFEASIBLE_CANNOT_PROPOSE",
            )

        active_snap_id = _resolve_active_gold_snapshot_id(settings, ns)
        if (
            study.pinned_snapshot_id is not None
            and active_snap_id is not None
            and study.pinned_snapshot_id != active_snap_id
        ):
            raise SimulationConflictError(
                f"Phiên chụp dữ liệu ghim của phương án ({study.pinned_snapshot_id}) đã cũ so với phiên đang xuất bản ({active_snap_id}); vui lòng chạy lại mô phỏng trên dữ liệu mới nhất trước khi đề xuất phê duyệt.",
                error_code="SIMULATION_SNAPSHOT_STALE",
            )

        # Idempotent replay if already linked or same idempotency_key
        if study.linked_decision_proposal_id is not None:
            existing_prop = session.scalar(
                select(DecisionProposal).where(
                    DecisionProposal.id == study.linked_decision_proposal_id
                )
            )
            if existing_prop is not None and existing_prop.status not in ("REJECTED", "CANCELLED"):
                if (
                    payload.idempotency_key is None
                    or study.proposal_idempotency_key == payload.idempotency_key
                ):
                    return ProposeSimulationDecisionResponse(
                        study_id=study.public_id,
                        proposal_id=existing_prop.public_id,
                        proposal_code=existing_prop.proposal_code,
                        proposal_status=existing_prop.status,
                        proposal_href=f"/decisions?tab=proposals&proposal_id={existing_prop.public_id}",
                        outcome_href=f"/decisions?tab=outcomes&proposal_id={existing_prop.public_id}",
                        idempotent_replay=True,
                        auto_execution_enabled=False,
                        operational_write_executed=False,
                        message_vi=f"Phương án đã được liên kết sẵn với đề xuất {existing_prop.proposal_code} (không tạo trùng).",
                    )
                raise SimulationConflictError(
                    f"Phương án này đang liên kết với đề xuất {existing_prop.proposal_code} ({existing_prop.status}).",
                    error_code="SIMULATION_PROPOSAL_ALREADY_LINKED",
                )

        lv = session.scalar(
            select(SimulationStudyVersion)
            .where(SimulationStudyVersion.study_id == study.id)
            .order_by(SimulationStudyVersion.version_number.desc())
        )
        if lv is None:
            raise SimulationNotFoundError()

        actual_b = SeparatedActualBaseline.model_validate_json(lv.baseline_actuals_json)
        sim_r = SimulatedRiskSummary.model_validate_json(lv.simulated_summary_json)

        # Validate optional assignee against role & location scope
        if payload.assignee_user_id is not None:
            assignee = session.scalar(
                select(AuthUser).where(
                    AuthUser.id == payload.assignee_user_id,
                    AuthUser.is_active.is_(True),
                )
            )
            if assignee is None or assignee.role == "viewer":
                raise SimulationValidationError(
                    "Người nhận phân công không hợp lệ hoặc chỉ có quyền xem báo cáo."
                )
            if study.location_public_id and not assignee.is_admin and assignee.location_access_mode == "SCOPED":
                loc_r = session.scalar(
                    select(OrgLocation).where(
                        OrgLocation.source_namespace == ns,
                        OrgLocation.public_id == study.location_public_id,
                    )
                )
                if loc_r is not None:
                    has_m = session.scalar(
                        select(UserLocationMembership.id).where(
                            UserLocationMembership.user_id == assignee.id,
                            UserLocationMembership.location_id == loc_r.id,
                            UserLocationMembership.is_active.is_(True),
                        )
                    )
                    if has_m is None:
                        raise SimulationAccessDeniedError(
                            "Thành viên được giao không thuộc phạm vi chi nhánh của phương án."
                        )

        prop_type = (
            "ASSORTMENT_FOCUS"
            if study.study_kind == "STOCK_BUDGET_OPTIMIZATION"
            else "PRICE_ADJUSTMENT"
        )
        win_days = 14 if sim_r.horizon_days == 14 else (30 if sim_r.horizon_days == 30 else 7)
        d_scope = DecisionScopeFilters(
            location_id=study.location_public_id,
            category=study.category,
            external_product_id=study.external_product_id,
            window_days=win_days,  # type: ignore[arg-type]
        )

        # Everyone with decisions:view reads this text, and approval copies it into tasks.
        mean_text, p05_text, cvar_text = (
            f"{value:,.0f}".replace(",", ".")
            for value in (
                sim_r.mean_value,
                sim_r.p05_var95_value,
                sim_r.cvar95_expected_shortfall_value,
            )
        )
        outcome_text = f"kỳ vọng {mean_text}, mức thận trọng {p05_text}, trung bình nhóm xấu nhất {cvar_text}"
        short_outcome_text = f"kỳ vọng {mean_text}, trung bình nhóm xấu nhất {cvar_text}"
        if sim_r.objective_metric in _COST_BASED_OBJECTIVES:
            outcome_text = cost_note(outcome_text)
            short_outcome_text = cost_note(short_outcome_text)
        notes_vi = [
            f"Nguồn phương án: {study.study_code} (v{lv.version_number}, hạt giống #{lv.random_seed}, {lv.num_trials} kịch bản).",
            f"Thực tế kỳ nền tách riêng: {actual_b.actual_revenue_vnd:,} ₫ ({actual_b.actual_units:,} sản phẩm).".replace(
                ",", "."
            ),
            f"Mô phỏng {sim_r.objective_label_vi}: {outcome_text}.",
            f"Nguồn gốc giá vốn: {COST_PROVENANCE_LABELS_VI.get(study.cost_provenance_status, study.cost_provenance_status)}; không tự thực thi đơn hàng hay sổ kho.",
        ]
        evidence = DecisionEvidenceBundle(
            snapshot_id=study.pinned_snapshot_id,
            source_fingerprint=study.pinned_source_fingerprint,
            window_days=win_days,  # type: ignore[arg-type]
            baseline_revenue_vnd=max(0, int(actual_b.actual_revenue_vnd)),
            baseline_orders=max(0, int(actual_b.actual_orders)),
            baseline_units=max(0, int(actual_b.actual_units)),
            observed_days=max(0, int(actual_b.observed_days)),
            evidence_notes_vi=notes_vi,
        )
        ranking: DecisionRankingBreakdown = compute_decision_ranking(
            proposal_type=prop_type,  # type: ignore[arg-type]
            window_days=win_days,
            observed_days=max(1, int(actual_b.observed_days)),
            baseline_revenue_vnd=max(0, int(actual_b.actual_revenue_vnd)),
            due_date=payload.due_date,
            has_scenario=True,
            snapshot_present=bool(study.pinned_snapshot_id),
        )

        if study.study_kind == "STOCK_BUDGET_OPTIMIZATION":
            budget_text = f"ngân sách {int(lv.allocated_budget_vnd):,} ₫".replace(",", ".")
            action_sum = (
                f"Trình duyệt kế hoạch phân bổ hàng từ phương án tối ưu {study.study_code} {cost_note(budget_text)}."
            )
            steps = [
                f"Đối chiếu bảng phân bổ chi tiết của phương án {study.study_code} (v{lv.version_number}) với tồn thực tế tại kho.",
                "Phê duyệt đề xuất trên màn hình Hỗ trợ quyết định trước khi lập chứng từ nháp tại phân hệ Bổ sung hàng / Mua hàng.",
                "Sau chu kỳ thực hiện, ghi nhận đối chiếu kết quả thực tế tại tab Kết quả sau thực thi.",
            ]
        else:
            action_sum = f"Trình duyệt phương án điều chỉnh rủi ro {study.study_code}: {short_outcome_text}."
            steps = [
                f"Rà soát các giả định phân phối xác suất và tương quan của phương án {study.study_code}.",
                "Phê duyệt đề xuất để giao tác vụ triển khai có kiểm soát cho chi nhánh/ngành hàng mục tiêu.",
                "Đo lường kết quả thực tế tách biệt hoàn toàn với con số mô phỏng ban đầu.",
            ]

        action_plan = DecisionActionPlan(
            execution_mode="MANUAL_TASK_EXECUTION",
            summary_vi=action_sum,
            steps_vi=steps,
            capability_ready=True,
            blocking_reason_vi=None,
        )

        init_status = "PENDING_APPROVAL" if payload.submit_immediately else "DRAFT"
        prop_title = payload.proposal_title or f"Đề xuất từ {study.study_code}: {study.title}"[:160]
        prop = DecisionProposal(
            public_id=_gen_id("dprop"),
            source_namespace=ns,
            proposal_code=_gen_proposal_code(now),
            title=prop_title,
            summary=action_sum,
            proposal_type=prop_type,
            status=init_status,
            execution_mode="MANUAL_TASK_EXECUTION",
            scope_mode=study.scope_mode,
            location_public_id=study.location_public_id,
            category=study.category,
            external_product_id=study.external_product_id,
            linked_scenario_id=study.linked_scenario_id,
            current_version=1,
            pinned_snapshot_id=study.pinned_snapshot_id,
            pinned_source_fingerprint=study.pinned_source_fingerprint,
            proposer_user_id=current_user.id,
            assignee_user_id=payload.assignee_user_id,
            due_date=payload.due_date,
            created_at=now,
            updated_at=now,
        )
        session.add(prop)
        session.flush()

        p_ver = DecisionProposalVersion(
            public_id=_gen_id("dpver"),
            proposal_id=int(prop.id),
            version_number=1,
            scope_filters_json=d_scope.model_dump_json(),
            evidence_bundle_json=evidence.model_dump_json(),
            ranking_score_json=ranking.model_dump_json(),
            action_plan_json=action_plan.model_dump_json(),
            pinned_snapshot_id=study.pinned_snapshot_id,
            pinned_source_fingerprint=study.pinned_source_fingerprint,
            change_note=f"Khởi tạo từ phương án {study.study_code} (v{lv.version_number})",
            created_by_user_id=current_user.id,
            created_at=now,
        )
        session.add(p_ver)
        session.add(
            DecisionAuditEvent(
                public_id=_gen_id("daud"),
                source_namespace=ns,
                proposal_id=int(prop.id),
                proposal_version_number=1,
                event_type="PROPOSAL_CREATED_FROM_SIMULATION",
                actor_user_id=current_user.id,
                idempotency_key=payload.idempotency_key,
                previous_status=None,
                new_status=init_status,
                note=f"Chuyển giao từ phương án {study.study_code} (không tự thực thi).",
                metadata_json=json.dumps(
                    {"simulation_study_id": study.public_id, "study_code": study.study_code},
                    ensure_ascii=False,
                ),
                created_at=now,
            )
        )

        study.linked_decision_proposal_id = int(prop.id)
        if payload.idempotency_key:
            study.proposal_idempotency_key = payload.idempotency_key
        study.updated_at = now
        session.add(
            SimulationAuditEvent(
                public_id=_gen_id("sevt"),
                source_namespace=ns,
                study_id=int(study.id),
                version_number=int(study.current_version),
                event_type="DECISION_PROPOSAL_LINKED",
                actor_user_id=current_user.id,
                note_vi=f"Đã tạo đề xuất phê duyệt {prop.proposal_code} ({init_status}).",
                metadata_json=json.dumps({"proposal_id": prop.public_id}, ensure_ascii=False),
                created_at=now,
            )
        )

        _emit_central_audit_safe_in_tx(
            session,
            source_namespace=ns,
            event_domain="APPROVAL",
            event_action="SIMULATION_PROPOSAL_HANDOFF",
            current_user=current_user,
            target_type="simulation_study",
            target_id=study.public_id,
            summary_vi=f"Chuyển phương án {study.study_code} thành đề xuất phê duyệt {prop.proposal_code} (không tự thực thi).",
            details={
                "study_code": study.study_code,
                "proposal_id": prop.public_id,
                "proposal_code": prop.proposal_code,
                "proposal_status": init_status,
            },
        )
        p_pub = prop.public_id
        p_code = prop.proposal_code
        session.commit()

    return ProposeSimulationDecisionResponse(
        study_id=study_id,
        proposal_id=p_pub,
        proposal_code=p_code,
        proposal_status=init_status,
        proposal_href=f"/decisions?tab=proposals&proposal_id={p_pub}",
        outcome_href=f"/decisions?tab=outcomes&proposal_id={p_pub}",
        idempotent_replay=False,
        auto_execution_enabled=False,
        operational_write_executed=False,
        message_vi=(
            f"Đã tạo đề xuất quyết định {p_code} ({'Chờ phê duyệt' if init_status == 'PENDING_APPROVAL' else 'Bản nháp'}). "
            "Hệ thống không tự động đặt hàng hay thay đổi tồn kho."
        ),
    )


def explain_simulation_grounded(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    provider: AiProvider,
    rate_limiter: LocalAiRateLimiter,
    payload: ExplainSimulationRequest,
) -> SimulationExplainResponse:
    """Generate numerically verified Gemini explanation over EvidenceLedger facts ([C1..Cn])."""
    if "assistant:use" not in current_user.permissions:
        raise RolePermissionDeniedError("assistant:use")

    _require_db(settings)
    ns = resolve_sales_source_profile(settings, None).source_namespace
    ledger = EvidenceLedger()
    # Allow standard quantile / confidence-level labels (P5, P15, P50, P85, P95, VaR 95%, CVaR 95%)
    ledger.structural_numbers.update({5.0, 10.0, 15.0, 25.0, 50.0, 75.0, 85.0, 90.0, 95.0})
    pinned_snap: str | None = None
    target_ver_db_id: int | None = None
    target_comp_db_id: int | None = None
    can_persist = False
    context_title = ""

    def _fmt_v(v: float | int, unit_c: str = "VND") -> str:
        if unit_c == "PCT":
            return f"{float(v):.2f}%".replace(".", ",")
        return f"{int(round(float(v))):,} VND".replace(",", ".")

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=ns,
        )
        if payload.study_id:
            row = session.scalar(
                select(SimulationStudy).where(
                    SimulationStudy.source_namespace == ns,
                    SimulationStudy.public_id == payload.study_id,
                    SimulationStudy.status == "ACTIVE",
                )
            )
            if row is None:
                raise SimulationNotFoundError()
            if not _study_visible_by_acl(row, current_user):
                raise SimulationAccessDeniedError()
            _ensure_study_scope_accessible(row, scope)
            lv = session.scalar(
                select(SimulationStudyVersion)
                .where(SimulationStudyVersion.study_id == row.id)
                .order_by(SimulationStudyVersion.version_number.desc())
            )
            if lv is None:
                raise SimulationNotFoundError()

            actual_b = SeparatedActualBaseline.model_validate_json(lv.baseline_actuals_json)
            sim_r = SimulatedRiskSummary.model_validate_json(lv.simulated_summary_json)
            c_rep = ConstraintVerificationReport.model_validate_json(lv.constraint_verification_json)
            bms = [PolicyBenchmarkItem.model_validate(b) for b in json.loads(lv.policy_benchmarks_json)]

            pinned_snap = row.pinned_snapshot_id
            context_title = f"{row.study_code} — {row.title}"
            target_ver_db_id = int(lv.id)
            can_persist = (row.owner_user_id == current_user.id) and (
                "scenarios:simulate" in current_user.permissions
            )

            u_code = sim_r.unit_code
            facts_list: list[tuple[str, float | int, str, str, str]] = [
                ("Doanh thu thực tế kỳ nền", actual_b.actual_revenue_vnd, "VND", "currency", _fmt_v(actual_b.actual_revenue_vnd, "VND")),
                ("Sản lượng thực tế kỳ nền", actual_b.actual_units, "sản phẩm", "count", f"{actual_b.actual_units:,}".replace(",", ".")),
                ("Số kịch bản lấy mẫu", sim_r.num_trials, "kịch bản", "count", f"{sim_r.num_trials:,}".replace(",", ".")),
                ("Giá trị kỳ vọng mô phỏng", round(sim_r.mean_value), u_code, "currency" if u_code == "VND" else "percent", _fmt_v(sim_r.mean_value, u_code)),
                ("Mức thận trọng", round(sim_r.p05_var95_value), u_code, "currency" if u_code == "VND" else "percent", _fmt_v(sim_r.p05_var95_value, u_code)),
                ("Mức giữa", round(sim_r.p50_median_value), u_code, "currency" if u_code == "VND" else "percent", _fmt_v(sim_r.p50_median_value, u_code)),
                ("Mức thuận lợi", round(sim_r.p95_best_value), u_code, "currency" if u_code == "VND" else "percent", _fmt_v(sim_r.p95_best_value, u_code)),
                ("Trung bình nhóm xấu nhất", round(sim_r.cvar95_expected_shortfall_value), u_code, "currency" if u_code == "VND" else "percent", _fmt_v(sim_r.cvar95_expected_shortfall_value, u_code)),
                ("Tỷ lệ kịch bản thấp hơn mức tham chiếu", sim_r.downside_prob_vs_reference_pct, "%", "percent", f"{sim_r.downside_prob_vs_reference_pct:.2f}%"),
                ("Ngân sách phân bổ", c_rep.allocated_budget_vnd, "VND", "currency", _fmt_v(c_rep.allocated_budget_vnd, "VND")),
            ]
            if c_rep.budget_cap_vnd is not None:
                facts_list.append(
                    ("Trần ngân sách cho phép", c_rep.budget_cap_vnd, "VND", "currency", _fmt_v(c_rep.budget_cap_vnd, "VND"))
                )
            if c_rep.achieved_expected_fill_rate_pct is not None:
                facts_list.append(
                    ("Tỷ lệ đáp ứng kỳ vọng đạt được", c_rep.achieved_expected_fill_rate_pct, "%", "percent", f"{c_rep.achieved_expected_fill_rate_pct:.2f}%")
                )
            if c_rep.allocated_total_units > 0:
                facts_list.append(
                    ("Tổng số lượng phân bổ (mua và điều chuyển)", c_rep.allocated_total_units, "đơn vị", "count", f"{c_rep.allocated_total_units:,}".replace(",", "."))
                )
            ledger.structural_numbers.update(
                {float(sim_r.random_seed), float(sim_r.horizon_days)}
            )
            for idx_b, bm in enumerate(bms, start=1):
                facts_list.append(
                    (f"Lợi ích ròng kỳ vọng — {bm.policy_label_vi}", bm.expected_net_benefit_vnd, "VND", "currency", _fmt_v(bm.expected_net_benefit_vnd, "VND"))
                )
                facts_list.append(
                    (f"Tỷ lệ đáp ứng — {bm.policy_label_vi}", bm.expected_fill_rate_pct, "%", "percent", f"{bm.expected_fill_rate_pct:.2f}%")
                )
                _ = idx_b

            deep_href = (
                f"/scenarios?tab={'monte_carlo' if row.study_kind == 'MONTE_CARLO_SCENARIO' else 'optimization'}&study_id={row.public_id}"
            )
            for idx_f, (lbl, val, unit_s, kind_s, fmt_s) in enumerate(facts_list, start=1):
                cite_id = f"C{idx_f}"
                fact_id = f"sim66_fact_{idx_f}"
                ledger.add_fact(
                    fact_id=fact_id,
                    cite=AssistantCitationItem(
                        cite_id=cite_id,
                        fact_id=fact_id,
                        source_tool="query_semantic_metrics",
                        source_tool_label_vi="Hồ sơ mô phỏng & tối ưu có kiểm chứng",
                        label_vi=lbl,
                        formatted_value=fmt_s,
                        raw_value=val,
                        unit=unit_s,
                        currency="VND" if kind_s == "currency" else None,
                        period_label=None,
                        scope_label_vi=context_title,
                        snapshot_id=pinned_snap,
                        deep_link_href=deep_href,
                    ),
                    value=val,
                    kind=kind_s,  # type: ignore[arg-type]
                )
        else:
            comp_row = session.scalar(
                select(SimulationComparisonSet).where(
                    SimulationComparisonSet.source_namespace == ns,
                    SimulationComparisonSet.public_id == payload.comparison_id,
                    SimulationComparisonSet.owner_user_id == current_user.id,
                )
            )
            if comp_row is None:
                raise SimulationNotFoundError("Không tìm thấy bảng đối chiếu phương án.")
            comp_data = SimulationComparisonResponse.model_validate_json(
                comp_row.comparison_payload_json
            )
            context_title = comp_data.title
            target_comp_db_id = int(comp_row.id)
            can_persist = True
            c_idx = 1
            ledger.add_fact(
                fact_id=f"sim66_comp_{c_idx}",
                cite=AssistantCitationItem(
                    cite_id=f"C{c_idx}",
                    fact_id=f"sim66_comp_{c_idx}",
                    source_tool="query_semantic_metrics",
                    source_tool_label_vi="Bảng đối chiếu điều chỉnh rủi ro",
                    label_vi="Hệ số khẩu vị rủi ro λ",
                    formatted_value=f"{comp_data.risk_aversion_lambda:.2f}",
                    raw_value=comp_data.risk_aversion_lambda,
                    unit="hệ số",
                    currency=None,
                    period_label=None,
                    scope_label_vi=context_title,
                    snapshot_id=None,
                    deep_link_href="/scenarios?tab=risk_compare",
                ),
                value=comp_data.risk_aversion_lambda,
                kind="count",
            )
            for item in comp_data.items:
                u_c = item.study.unit_code
                k_item = "currency" if u_c == "VND" else "percent"
                c_idx += 1
                ledger.add_fact(
                    fact_id=f"sim66_comp_{c_idx}",
                    cite=AssistantCitationItem(
                        cite_id=f"C{c_idx}",
                        fact_id=f"sim66_comp_{c_idx}",
                        source_tool="query_semantic_metrics",
                        source_tool_label_vi="Bảng đối chiếu điều chỉnh rủi ro",
                        label_vi=f"Điểm điều chỉnh rủi ro — {item.study.title}",
                        formatted_value=_fmt_v(item.risk_adjusted_utility, u_c),
                        raw_value=round(item.risk_adjusted_utility),
                        unit=u_c,
                        currency="VND" if k_item == "currency" else None,
                        period_label=None,
                        scope_label_vi=context_title,
                        snapshot_id=item.study.pinned_snapshot_id,
                        deep_link_href="/scenarios?tab=risk_compare",
                    ),
                    value=round(item.risk_adjusted_utility),
                    kind=k_item,  # type: ignore[arg-type]
                )
                c_idx += 1
                ledger.add_fact(
                    fact_id=f"sim66_comp_{c_idx}",
                    cite=AssistantCitationItem(
                        cite_id=f"C{c_idx}",
                        fact_id=f"sim66_comp_{c_idx}",
                        source_tool="query_semantic_metrics",
                        source_tool_label_vi="Bảng đối chiếu điều chỉnh rủi ro",
                        label_vi=f"CVaR 95% — {item.study.title}",
                        formatted_value=_fmt_v(item.study.cvar95_value, u_c),
                        raw_value=round(item.study.cvar95_value),
                        unit=u_c,
                        currency="VND" if k_item == "currency" else None,
                        period_label=None,
                        scope_label_vi=context_title,
                        snapshot_id=item.study.pinned_snapshot_id,
                        deep_link_href="/scenarios?tab=risk_compare",
                    ),
                    value=round(item.study.cvar95_value),
                    kind=k_item,  # type: ignore[arg-type]
                )

    _ensure_provider_ready(provider)

    with session_scope(settings) as session:
        _, gov_pol = ensure_default_prompts_and_governance_in_tx(
            session,
            source_namespace=ns,
            provider=provider,
            actor_user_id=current_user.id,
        )
        allowed_q, q_reason = check_quota_and_budget_in_tx(
            session,
            source_namespace=ns,
            owner_user_id=current_user.id,
            policy=gov_pol,
            now=_utc_now(),
        )
        if not allowed_q:
            session.commit()
            raise AiQuotaExceededError(q_reason)
        session.commit()

    system_prompt = (
        "Bạn là chuyên gia phân tích rủi ro và tối ưu nguồn lực bán lẻ. "
        "Trả lời hoàn toàn bằng tiếng Việt tự nhiên, rõ ràng, không dùng thuật ngữ lập trình. "
        "BẮT BUỘC mọi con số xuất hiện trong câu trả lời PHẢI khớp nguyên vẹn danh sách facts bên dưới (kèm trích dẫn [C1]..[Cn]); "
        "không tự tính thêm con số mới, không đánh số thứ tự 1., 2., 3. ở đầu dòng (chỉ dùng gạch đầu dòng '-'), "
        "tách biệt rõ số thực tế kỳ nền với số mô phỏng giả định và nêu rõ phương án không tự động thực thi."
    )
    facts_payload = {
        "context_title": context_title,
        "facts": [
            {"cite_id": c.cite_id, "label": c.label_vi, "value": c.formatted_value}
            for c in ledger.citations
        ],
        "focus_question": payload.focus_question
        or "Phân tích ý nghĩa nhóm kết quả xấu nhất, hiệu quả so với chính sách cơ sở và lưu ý trước khi trình duyệt.",
    }
    user_prompt = (
        "Dựa duy nhất trên FACTS JSON sau để giải thích ngắn gọn:\n"
        f"{json.dumps(facts_payload, ensure_ascii=False)}\n"
        "Trình bày 3 gạch đầu dòng '-': Kỳ vọng và biên độ rủi ro đuôi; Đối chiếu ràng buộc và chính sách cơ sở; Khuyến nghị trình duyệt không tự thực thi."
    )

    t0 = time.perf_counter()
    telemetry_obs = ProviderUsageTelemetry(usage_status="UNKNOWN")
    try:
        with rate_limiter.acquire():
            sig = inspect.signature(provider.generate_insight)
            if "max_output_tokens" in sig.parameters:
                raw_out = provider.generate_insight(  # type: ignore[call-arg]
                    system_prompt,
                    user_prompt,
                    max_output_tokens=900,
                )
            else:
                raw_out = provider.generate_insight(system_prompt, user_prompt)
            if hasattr(provider, "get_last_usage_telemetry"):
                obs = provider.get_last_usage_telemetry()
                if isinstance(obs, ProviderUsageTelemetry):
                    telemetry_obs = obs
    except AppServiceError:
        raise
    except Exception as exc:
        raise AiProviderError() from exc

    parsed = extract_structured_llm_payload(raw_out)
    candidate_text = str(parsed.get("answer_text") or "").strip() or raw_out
    final_text, ver_status, num_report, final_citations = verify_grounded_assistant_output(
        raw_answer_text=candidate_text,
        ledger=ledger,
        cited_ids_from_model=None,
        question=payload.focus_question or "Giải thích phương án điều chỉnh rủi ro",
    )
    final_text = sanitize_assistant_prose(final_text)
    latency_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))

    with session_scope(settings) as session:
        p_map, _ = ensure_default_prompts_and_governance_in_tx(
            session,
            source_namespace=ns,
            provider=provider,
            actor_user_id=current_user.id,
        )
        _, telemetry_summary = record_request_trace_in_tx(
            session,
            source_namespace=ns,
            owner_user_id=current_user.id,
            surface="INSIGHT_SUMMARY",
            prompt_version=p_map["INSIGHT_SUMMARY"],
            provider_name=provider.provider_name,
            model_name=provider.model_name,
            snapshot_id=pinned_snap,
            raw_question=f"SIMULATION_EXPLAIN:{payload.study_id or payload.comparison_id}",
            outcome_status=(
                "ABSTAINED" if ver_status == "NUMERIC_MISMATCH_BLOCKED" else "ANSWERED"
            ),
            verification_status=ver_status,
            cache_hit=False,
            provider_called=True,
            latency_ms=latency_ms,
            tool_calls_count=0,
            citations_count=len(final_citations),
            telemetry=telemetry_obs,
        )
        session.commit()

    explanation = ScenarioAiExplanationPayload(
        answer_text=final_text,
        verification_status=ver_status,
        verification_summary_vi=num_report.summary_vi,
        numeric_report=num_report,
        citations=final_citations,
        telemetry=telemetry_summary,
        provider_name=provider.provider_name,
        model_name=provider.model_name,
        generated_at=_utc_now(),
    )

    persisted = False
    if can_persist:
        with session_scope(settings) as session:
            if target_ver_db_id is not None:
                vrow = session.scalar(
                    select(SimulationStudyVersion).where(
                        SimulationStudyVersion.id == target_ver_db_id
                    )
                )
                if vrow is not None:
                    vrow.ai_explanation_json = explanation.model_dump_json()
                    persisted = True
            elif target_comp_db_id is not None:
                crow = session.scalar(
                    select(SimulationComparisonSet).where(
                        SimulationComparisonSet.id == target_comp_db_id
                    )
                )
                if crow is not None:
                    crow.ai_explanation_json = explanation.model_dump_json()
                    persisted = True
            session.commit()

    return SimulationExplainResponse(
        study_id=payload.study_id,
        comparison_id=payload.comparison_id,
        persisted=persisted,
        explanation=explanation,
        disclaimer_vi=(
            "Diễn giải AI được đối chiếu từng con số với hồ sơ mô phỏng/tối ưu; kết quả chỉ mang tính tham khảo cho quy trình trình duyệt, không cam kết lợi nhuận thực tế."
        ),
    )
