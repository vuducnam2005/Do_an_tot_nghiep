from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
import inspect
import json
import secrets
import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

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
from app.ai.providers.gemini import GeminiProvider, ProviderUsageTelemetry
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
    ScenarioAccessDeniedError,
    ScenarioConflictError,
    ScenarioNotFoundError,
    ScenarioValidationError,
)
from app.db.session import session_scope
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, UserRole
from app.modules.organization.access import (
    UserLocationScope,
    assert_location_id_permitted,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.sales.profiles import resolve_sales_source_profile
from app.modules.scenarios.engine import (
    SCENARIO_CAPABILITIES,
    compute_what_if_scenario,
    ensure_scenario_type_enabled,
    format_scope_summary_vi,
    load_scenario_baseline_context,
    resolve_effective_volume_change_pct,
)
from app.modules.scenarios.models import (
    UserScenarioPreference,
    WhatIfScenario,
    WhatIfScenarioVersion,
)
from app.modules.scenarios.schemas import (
    CompareScenariosRequest,
    CreateScenarioRequest,
    ExplainScenarioRequest,
    ScenarioAiExplanationPayload,
    ScenarioAssumptionsInput,
    ScenarioBaselineSummary,
    ScenarioComparisonItem,
    ScenarioComparisonResponse,
    ScenarioComputationResult,
    ScenarioDetailResponse,
    ScenarioExplainResponse,
    ScenarioOverviewSelectionResponse,
    ScenarioPreviewRequest,
    ScenarioPreviewResponse,
    ScenarioScopeFilters,
    ScenarioShareRecipientOption,
    ScenarioSummaryItem,
    ScenarioVersionItem,
    ScenarioWorkspaceResponse,
    ShareScenarioRequest,
    UpdateOverviewScenarioSelectionRequest,
    UpdateScenarioRequest,
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def _require_db(settings: Settings) -> None:
    if not settings.database_url:
        raise DatabaseUnavailableError(
            "Chưa cấu hình cơ sở dữ liệu vận hành để lưu trữ phương án mô phỏng."
        )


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
            out: list[int] = []
            for x in parsed:
                if isinstance(x, int) and not isinstance(x, bool):
                    out.append(x)
            return out
    except ValueError:
        pass
    return []


def _scenario_visible_by_acl(row: WhatIfScenario, current_user: AuthUserPublic) -> bool:
    if row.status != "ACTIVE":
        return False
    if row.owner_user_id == current_user.id:
        return True
    if row.share_mode == "ROLES":
        return current_user.role in _load_json_list_str(row.shared_roles_json)
    if row.share_mode == "USERS":
        return current_user.id in _load_json_list_int(row.shared_user_ids_json)
    return False


def _ensure_scenario_scope_accessible(
    row: WhatIfScenario,
    scope: UserLocationScope,
) -> None:
    if scope.enforced and not scope.has_all_access:
        if row.scope_mode == "ALL_LOCATIONS" or not row.location_id:
            raise LocationAccessDeniedError(
                "Phương án mô phỏng toàn hệ thống nằm ngoài phạm vi chi nhánh được cấp quyền."
            )
        assert_location_id_permitted(scope, row.location_id)


def _user_can_view_scenario(
    row: WhatIfScenario,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
) -> bool:
    if not _scenario_visible_by_acl(row, current_user):
        return False
    try:
        _ensure_scenario_scope_accessible(row, scope)
    except LocationAccessDeniedError:
        return False
    return True


def _serialize_version_item(
    ver: WhatIfScenarioVersion,
    *,
    creator_username: str | None,
) -> ScenarioVersionItem:
    filters = ScenarioScopeFilters.model_validate_json(ver.filters_json)
    assumptions = ScenarioAssumptionsInput.model_validate_json(ver.parameters_json)
    baseline = ScenarioBaselineSummary.model_validate_json(ver.baseline_metrics_json)
    computation = ScenarioComputationResult.model_validate_json(ver.computed_results_json)
    ai_exp: ScenarioAiExplanationPayload | None = None
    if ver.ai_explanation_json:
        try:
            ai_exp = ScenarioAiExplanationPayload.model_validate_json(ver.ai_explanation_json)
        except Exception:
            ai_exp = None
    return ScenarioVersionItem(
        version_id=ver.public_id,
        version_number=ver.version_number,
        pinned_snapshot_id=ver.pinned_snapshot_id,
        filters=filters,
        assumptions=assumptions,
        baseline=baseline,
        computation=computation,
        ai_explanation=ai_exp,
        change_note=ver.change_note,
        created_by_username=creator_username,
        created_at=ver.created_at,
    )


def _serialize_scenario_summary(
    row: WhatIfScenario,
    latest_ver: WhatIfScenarioVersion,
    *,
    current_user: AuthUserPublic,
    owner_username: str | None,
    location_name_map: dict[str, str],
    active_snapshot_id: str | None,
    pinned_scenario_id: str | None,
) -> ScenarioSummaryItem:
    filters = ScenarioScopeFilters.model_validate_json(latest_ver.filters_json)
    assumptions = ScenarioAssumptionsInput.model_validate_json(latest_ver.parameters_json)
    baseline = ScenarioBaselineSummary.model_validate_json(latest_ver.baseline_metrics_json)
    computation = ScenarioComputationResult.model_validate_json(latest_ver.computed_results_json)

    is_owner = row.owner_user_id == current_user.id
    can_simulate = "scenarios:simulate" in current_user.permissions
    can_share_perm = "scenarios:share" in current_user.permissions

    shared_roles_raw = _load_json_list_str(row.shared_roles_json)
    valid_roles: list[UserRole] = [
        r for r in shared_roles_raw if r in ("admin", "manager", "analyst", "viewer")
    ]  # type: ignore[misc]
    shared_uids = _load_json_list_int(row.shared_user_ids_json)

    is_stale = bool(
        active_snapshot_id
        and row.pinned_snapshot_id
        and active_snapshot_id != row.pinned_snapshot_id
    )
    scope_summary = format_scope_summary_vi(
        filters=filters,
        location_name_map=location_name_map,
        period_start=baseline.period_start,
        period_end=baseline.period_end,
    )

    return ScenarioSummaryItem(
        scenario_id=row.public_id,
        scenario_name=row.scenario_name,
        description=row.description,
        scenario_type=row.scenario_type,  # type: ignore[arg-type]
        status=row.status,  # type: ignore[arg-type]
        owner_user_id=row.owner_user_id,
        owner_username=owner_username,
        is_owner=is_owner,
        can_edit=(is_owner and can_simulate),
        can_share=(is_owner and can_share_perm),
        share_mode=row.share_mode,  # type: ignore[arg-type]
        shared_roles=valid_roles,
        shared_user_ids=shared_uids,
        location_id=row.location_id,
        scope_mode=row.scope_mode,  # type: ignore[arg-type]
        scope_summary_vi=scope_summary,
        pinned_snapshot_id=row.pinned_snapshot_id,
        pinned_gold_run_id=row.pinned_gold_run_id,
        active_snapshot_id=active_snapshot_id,
        is_snapshot_stale=is_stale,
        is_pinned_to_overview=(pinned_scenario_id == row.public_id),
        data_classification=row.data_classification,  # type: ignore[arg-type]
        origin_surface=row.origin_surface,
        origin_context_label=row.origin_context_label,
        current_version=row.current_version,
        base_projected_revenue_vnd=computation.base_case.projected_revenue_vnd,
        base_revenue_delta_vnd=computation.base_case.revenue_delta_vnd,
        base_revenue_delta_pct=computation.base_case.revenue_delta_pct,
        price_change_pct=float(assumptions.price_change_pct),
        effective_volume_change_pct=computation.effective_volume_change_pct,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _load_location_names(session: Session | None, source_namespace: str) -> dict[str, str]:
    if session is None:
        return {}
    rows = session.execute(
        select(OrgLocation.public_id, OrgLocation.location_name).where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.is_system_unknown.is_(False),
        )
    ).all()
    return {str(pid): str(name) for pid, name in rows}


def _load_usernames_map(session: Session, user_ids: set[int]) -> dict[int, str]:
    if not user_ids:
        return {}
    rows = session.execute(
        select(AuthUser.id, AuthUser.username).where(AuthUser.id.in_(list(user_ids)))
    ).all()
    return {int(uid): str(uname) for uid, uname in rows}


def _load_scenario_and_versions_in_tx(
    session: Session,
    *,
    source_namespace: str,
    scenario_id: str,
) -> tuple[WhatIfScenario, list[WhatIfScenarioVersion]]:
    row = session.scalar(
        select(WhatIfScenario).where(
            WhatIfScenario.source_namespace == source_namespace,
            WhatIfScenario.public_id == scenario_id,
            WhatIfScenario.status == "ACTIVE",
        )
    )
    if row is None:
        raise ScenarioNotFoundError()
    versions = list(
        session.scalars(
            select(WhatIfScenarioVersion)
            .where(WhatIfScenarioVersion.scenario_id == row.id)
            .order_by(WhatIfScenarioVersion.version_number.desc())
        ).all()
    )
    if not versions:
        raise ScenarioNotFoundError()
    return row, versions


def preview_what_if_scenario(
    settings: Settings,
    current_user: AuthUserPublic,
    payload: ScenarioPreviewRequest,
) -> ScenarioPreviewResponse:
    ensure_scenario_type_enabled(payload.scenario_type)
    if settings.database_url:
        with session_scope(settings) as session:
            ctx = load_scenario_baseline_context(
                settings,
                session=session,
                current_user=current_user,
                filters=payload.filters,
            )
    else:
        ctx = load_scenario_baseline_context(
            settings,
            session=None,
            current_user=current_user,
            filters=payload.filters,
        )
    comp = compute_what_if_scenario(
        baseline=ctx.baseline,
        assumptions=payload.assumptions,
    )
    return ScenarioPreviewResponse(
        scenario_type=payload.scenario_type,
        pinned_snapshot_id=ctx.pinned_snapshot_id,
        pinned_gold_run_id=ctx.pinned_gold_run_id,
        pinned_source_fingerprint=ctx.pinned_source_fingerprint,
        data_classification=ctx.data_classification,
        scope_summary_vi=ctx.scope_summary_vi,
        filters=ctx.filters,
        assumptions=payload.assumptions,
        baseline=ctx.baseline,
        computation=comp,
        operational_write_executed=False,
        forecast_actual_mutated=False,
    )


def get_scenarios_workspace(
    settings: Settings,
    current_user: AuthUserPublic,
) -> ScenarioWorkspaceResponse:
    can_simulate = "scenarios:simulate" in current_user.permissions
    can_share = "scenarios:share" in current_user.permissions
    can_ai = "assistant:use" in current_user.permissions

    if not settings.database_url:
        ctx = load_scenario_baseline_context(
            settings,
            session=None,
            current_user=current_user,
            filters=ScenarioScopeFilters(),
        )
        return ScenarioWorkspaceResponse(
            can_simulate=can_simulate,
            can_share=can_share,
            can_use_ai_explain=can_ai,
            capabilities=list(SCENARIO_CAPABILITIES),
            filter_options=ctx.filter_options,
            share_recipients=[],
            pinned_scenario_id=None,
            scenarios=[],
        )

    with session_scope(settings) as session:
        ctx = load_scenario_baseline_context(
            settings,
            session=session,
            current_user=current_user,
            filters=ScenarioScopeFilters(),
        )
        ns = ctx.source_namespace
        loc_names = _load_location_names(session, ns)

        pref = session.scalar(
            select(UserScenarioPreference).where(
                UserScenarioPreference.user_id == current_user.id,
                UserScenarioPreference.source_namespace == ns,
            )
        )
        pinned_sid: str | None = None
        if pref is not None and pref.pinned_scenario_id is not None:
            p_row = session.scalar(
                select(WhatIfScenario).where(
                    WhatIfScenario.id == pref.pinned_scenario_id,
                    WhatIfScenario.source_namespace == ns,
                    WhatIfScenario.status == "ACTIVE",
                )
            )
            if p_row is not None and _user_can_view_scenario(p_row, current_user, ctx.scope):
                pinned_sid = p_row.public_id

        all_rows = list(
            session.scalars(
                select(WhatIfScenario)
                .where(
                    WhatIfScenario.source_namespace == ns,
                    WhatIfScenario.status == "ACTIVE",
                )
                .order_by(WhatIfScenario.updated_at.desc(), WhatIfScenario.id.desc())
            ).all()
        )
        visible_rows = [r for r in all_rows if _user_can_view_scenario(r, current_user, ctx.scope)]

        scen_ids = [r.id for r in visible_rows]
        latest_by_scen_id: dict[int, WhatIfScenarioVersion] = {}
        if scen_ids:
            vers = session.scalars(
                select(WhatIfScenarioVersion)
                .where(WhatIfScenarioVersion.scenario_id.in_(scen_ids))
                .order_by(
                    WhatIfScenarioVersion.scenario_id.asc(),
                    WhatIfScenarioVersion.version_number.desc(),
                )
            ).all()
            for v in vers:
                latest_by_scen_id.setdefault(v.scenario_id, v)

        owner_ids = {r.owner_user_id for r in visible_rows}
        uname_map = _load_usernames_map(session, owner_ids)

        items: list[ScenarioSummaryItem] = []
        for row in visible_rows:
            lv = latest_by_scen_id.get(row.id)
            if lv is None:
                continue
            items.append(
                _serialize_scenario_summary(
                    row,
                    lv,
                    current_user=current_user,
                    owner_username=uname_map.get(row.owner_user_id),
                    location_name_map=loc_names,
                    active_snapshot_id=ctx.active_snapshot_id,
                    pinned_scenario_id=pinned_sid,
                )
            )

        recipients: list[ScenarioShareRecipientOption] = []
        if can_share:
            urows = session.scalars(
                select(AuthUser)
                .where(AuthUser.is_active.is_(True), AuthUser.id != current_user.id)
                .order_by(AuthUser.display_name.asc())
            ).all()
            for u in urows:
                recipients.append(
                    ScenarioShareRecipientOption(
                        user_id=u.id,
                        username=u.username,
                        display_name=u.display_name,
                        role=u.role,  # type: ignore[arg-type]
                    )
                )

        return ScenarioWorkspaceResponse(
            can_simulate=can_simulate,
            can_share=can_share,
            can_use_ai_explain=can_ai,
            capabilities=list(SCENARIO_CAPABILITIES),
            filter_options=ctx.filter_options,
            share_recipients=recipients,
            pinned_scenario_id=pinned_sid,
            scenarios=items,
        )


def create_what_if_scenario(
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateScenarioRequest,
) -> ScenarioDetailResponse:
    _require_db(settings)
    ensure_scenario_type_enabled(payload.scenario_type)
    now = _utc_now()

    with session_scope(settings) as session:
        ctx = load_scenario_baseline_context(
            settings,
            session=session,
            current_user=current_user,
            filters=payload.filters,
        )
        comp = compute_what_if_scenario(
            baseline=ctx.baseline,
            assumptions=payload.assumptions,
        )

        dup = session.scalar(
            select(WhatIfScenario).where(
                WhatIfScenario.source_namespace == ctx.source_namespace,
                WhatIfScenario.owner_user_id == current_user.id,
                WhatIfScenario.scenario_name == payload.scenario_name,
                WhatIfScenario.status == "ACTIVE",
            )
        )
        if dup is not None:
            raise ScenarioConflictError(
                f"Bạn đã có phương án tên '{payload.scenario_name}'. Vui lòng đặt tên khác."
            )

        row = WhatIfScenario(
            public_id=_gen_id("scen"),
            source_namespace=ctx.source_namespace,
            owner_user_id=current_user.id,
            scenario_name=payload.scenario_name,
            description=payload.description,
            scenario_type=payload.scenario_type,
            status="ACTIVE",
            share_mode="PRIVATE",
            shared_roles_json="[]",
            shared_user_ids_json="[]",
            location_id=ctx.filters.location_id,
            scope_mode=ctx.scope_mode,
            pinned_snapshot_id=ctx.pinned_snapshot_id,
            pinned_gold_run_id=ctx.pinned_gold_run_id,
            pinned_source_fingerprint=ctx.pinned_source_fingerprint,
            data_classification=ctx.data_classification,
            origin_surface=payload.origin_surface,
            origin_context_label=payload.origin_context_label,
            current_version=1,
            created_at=now,
            updated_at=now,
        )
        session.add(row)
        try:
            session.flush()
        except IntegrityError as exc:
            raise ScenarioConflictError(
                "Tên phương án đã tồn tại trong tài khoản của bạn."
            ) from exc

        ver = WhatIfScenarioVersion(
            public_id=_gen_id("scnv"),
            scenario_id=row.id,
            version_number=1,
            pinned_snapshot_id=ctx.pinned_snapshot_id,
            filters_json=ctx.filters.model_dump_json(),
            parameters_json=payload.assumptions.model_dump_json(),
            baseline_metrics_json=ctx.baseline.model_dump_json(),
            computed_results_json=comp.model_dump_json(),
            ai_explanation_json=None,
            change_note=payload.change_note or "Khởi tạo phương án mô phỏng",
            created_by_user_id=current_user.id,
            created_at=now,
        )
        session.add(ver)

        pinned_sid: str | None = None
        pref = session.scalar(
            select(UserScenarioPreference).where(
                UserScenarioPreference.user_id == current_user.id,
                UserScenarioPreference.source_namespace == ctx.source_namespace,
            )
        )
        if payload.pin_to_overview:
            if pref is None:
                pref = UserScenarioPreference(
                    user_id=current_user.id,
                    source_namespace=ctx.source_namespace,
                    pinned_scenario_id=row.id,
                    updated_at=now,
                )
                session.add(pref)
            else:
                pref.pinned_scenario_id = row.id
                pref.updated_at = now
            pinned_sid = row.public_id
        elif pref is not None and pref.pinned_scenario_id is not None:
            p_old = session.scalar(
                select(WhatIfScenario.public_id).where(
                    WhatIfScenario.id == pref.pinned_scenario_id
                )
            )
            pinned_sid = str(p_old) if p_old else None

        session.commit()

        loc_names = _load_location_names(session, ctx.source_namespace)
        summary = _serialize_scenario_summary(
            row,
            ver,
            current_user=current_user,
            owner_username=current_user.username,
            location_name_map=loc_names,
            active_snapshot_id=ctx.active_snapshot_id,
            pinned_scenario_id=pinned_sid,
        )
        ver_item = _serialize_version_item(ver, creator_username=current_user.username)
        notice = (
            f"Phương án đang gắn cứng với phiên chụp dữ liệu {row.pinned_snapshot_id}; "
            "số liệu lịch sử không tự thay đổi khi xuất bản phiên chụp mới."
            if row.pinned_snapshot_id
            else None
        )
        return ScenarioDetailResponse(
            scenario=summary,
            active_version=ver_item,
            versions=[ver_item],
            snapshot_notice_vi=notice,
        )


def get_what_if_scenario_detail(
    settings: Settings,
    current_user: AuthUserPublic,
    scenario_id: str,
) -> ScenarioDetailResponse:
    _require_db(settings)
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=source_ns,
        )
        row, versions = _load_scenario_and_versions_in_tx(
            session,
            source_namespace=source_ns,
            scenario_id=scenario_id,
        )
        if not _scenario_visible_by_acl(row, current_user):
            raise ScenarioAccessDeniedError()
        _ensure_scenario_scope_accessible(row, scope)

        active_ctx = load_scenario_baseline_context(
            settings,
            session=session,
            current_user=current_user,
            filters=ScenarioScopeFilters(),
        )
        pref = session.scalar(
            select(UserScenarioPreference).where(
                UserScenarioPreference.user_id == current_user.id,
                UserScenarioPreference.source_namespace == source_ns,
            )
        )
        pinned_sid: str | None = None
        if pref is not None and pref.pinned_scenario_id == row.id:
            pinned_sid = row.public_id

        user_ids = {row.owner_user_id}
        for v in versions:
            if v.created_by_user_id is not None:
                user_ids.add(v.created_by_user_id)
        uname_map = _load_usernames_map(session, user_ids)
        loc_names = _load_location_names(session, source_ns)

        latest_ver = versions[0]
        summary = _serialize_scenario_summary(
            row,
            latest_ver,
            current_user=current_user,
            owner_username=uname_map.get(row.owner_user_id),
            location_name_map=loc_names,
            active_snapshot_id=active_ctx.active_snapshot_id,
            pinned_scenario_id=pinned_sid,
        )
        ver_items = [
            _serialize_version_item(
                v,
                creator_username=uname_map.get(v.created_by_user_id)
                if v.created_by_user_id is not None
                else None,
            )
            for v in versions
        ]
        notice = (
            "Dữ liệu hệ thống đã có phiên chụp mới hơn so với thời điểm lưu phương án này; "
            "số liệu đang hiển thị giữ nguyên theo phiên chụp đã chốt để bảo đảm đối chiếu."
            if summary.is_snapshot_stale
            else None
        )
        return ScenarioDetailResponse(
            scenario=summary,
            active_version=ver_items[0],
            versions=ver_items,
            snapshot_notice_vi=notice,
        )


def update_what_if_scenario(
    settings: Settings,
    current_user: AuthUserPublic,
    scenario_id: str,
    payload: UpdateScenarioRequest,
) -> ScenarioDetailResponse:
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
        row, versions = _load_scenario_and_versions_in_tx(
            session,
            source_namespace=source_ns,
            scenario_id=scenario_id,
        )
        if row.owner_user_id != current_user.id:
            raise ScenarioAccessDeniedError(
                "Chỉ người tạo phương án mới có quyền chỉnh sửa hoặc cập nhật phiên bản mới."
            )
        _ensure_scenario_scope_accessible(row, scope)

        latest_ver = versions[0]
        next_filters = (
            payload.filters
            if payload.filters is not None
            else ScenarioScopeFilters.model_validate_json(latest_ver.filters_json)
        )
        next_assumptions = (
            payload.assumptions
            if payload.assumptions is not None
            else ScenarioAssumptionsInput.model_validate_json(latest_ver.parameters_json)
        )

        # Preserve pinned_snapshot_id unless caller explicitly opts to rebind to active snapshot
        if payload.rebind_to_active_snapshot:
            next_filters = next_filters.model_copy(update={"pinned_snapshot_id": None})
        elif next_filters.pinned_snapshot_id is None and row.pinned_snapshot_id is not None:
            next_filters = next_filters.model_copy(
                update={"pinned_snapshot_id": row.pinned_snapshot_id}
            )

        ctx = load_scenario_baseline_context(
            settings,
            session=session,
            current_user=current_user,
            filters=next_filters,
        )
        comp = compute_what_if_scenario(
            baseline=ctx.baseline,
            assumptions=next_assumptions,
        )

        if payload.scenario_name and payload.scenario_name != row.scenario_name:
            conflict = session.scalar(
                select(WhatIfScenario).where(
                    WhatIfScenario.source_namespace == source_ns,
                    WhatIfScenario.owner_user_id == current_user.id,
                    WhatIfScenario.scenario_name == payload.scenario_name,
                    WhatIfScenario.status == "ACTIVE",
                    WhatIfScenario.id != row.id,
                )
            )
            if conflict is not None:
                raise ScenarioConflictError(
                    f"Bạn đã có phương án tên '{payload.scenario_name}'."
                )
            row.scenario_name = payload.scenario_name
        if payload.description is not None:
            row.description = payload.description

        row.location_id = ctx.filters.location_id
        row.scope_mode = ctx.scope_mode
        row.pinned_snapshot_id = ctx.pinned_snapshot_id
        row.pinned_gold_run_id = ctx.pinned_gold_run_id
        row.pinned_source_fingerprint = ctx.pinned_source_fingerprint
        row.data_classification = ctx.data_classification
        row.current_version = latest_ver.version_number + 1
        row.updated_at = now

        new_ver = WhatIfScenarioVersion(
            public_id=_gen_id("scnv"),
            scenario_id=row.id,
            version_number=row.current_version,
            pinned_snapshot_id=ctx.pinned_snapshot_id,
            filters_json=ctx.filters.model_dump_json(),
            parameters_json=next_assumptions.model_dump_json(),
            baseline_metrics_json=ctx.baseline.model_dump_json(),
            computed_results_json=comp.model_dump_json(),
            ai_explanation_json=None,
            change_note=payload.change_note or f"Cập nhật phương án phiên bản v{row.current_version}",
            created_by_user_id=current_user.id,
            created_at=now,
        )
        session.add(new_ver)
        session.commit()

        all_vers = [new_ver, *versions]
        user_ids = {row.owner_user_id} | {
            v.created_by_user_id for v in all_vers if v.created_by_user_id is not None
        }
        uname_map = _load_usernames_map(session, user_ids)
        loc_names = _load_location_names(session, source_ns)
        pref = session.scalar(
            select(UserScenarioPreference).where(
                UserScenarioPreference.user_id == current_user.id,
                UserScenarioPreference.source_namespace == source_ns,
            )
        )
        pinned_sid = (
            row.public_id if (pref is not None and pref.pinned_scenario_id == row.id) else None
        )

        summary = _serialize_scenario_summary(
            row,
            new_ver,
            current_user=current_user,
            owner_username=uname_map.get(row.owner_user_id),
            location_name_map=loc_names,
            active_snapshot_id=ctx.active_snapshot_id,
            pinned_scenario_id=pinned_sid,
        )
        ver_items = [
            _serialize_version_item(
                v,
                creator_username=uname_map.get(v.created_by_user_id)
                if v.created_by_user_id is not None
                else None,
            )
            for v in all_vers
        ]
        notice = (
            "Đã cập nhật trên phiên chụp mới nhất."
            if payload.rebind_to_active_snapshot
            else (
                "Phiên bản mới tiếp tục khóa trên phiên chụp lịch sử đã chọn; bật tùy chọn đồng bộ phiên chụp mới nếu cần."
                if summary.is_snapshot_stale
                else None
            )
        )
        return ScenarioDetailResponse(
            scenario=summary,
            active_version=ver_items[0],
            versions=ver_items,
            snapshot_notice_vi=notice,
        )


def delete_what_if_scenario(
    settings: Settings,
    current_user: AuthUserPublic,
    scenario_id: str,
) -> None:
    _require_db(settings)
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace

    with session_scope(settings) as session:
        row, _ = _load_scenario_and_versions_in_tx(
            session,
            source_namespace=source_ns,
            scenario_id=scenario_id,
        )
        if row.owner_user_id != current_user.id:
            raise ScenarioAccessDeniedError(
                "Chỉ người tạo phương án mới có quyền xóa phương án này."
            )
        row.status = "ARCHIVED"
        row.updated_at = _utc_now()
        prefs = session.scalars(
            select(UserScenarioPreference).where(
                UserScenarioPreference.pinned_scenario_id == row.id
            )
        ).all()
        for pref in prefs:
            pref.pinned_scenario_id = None
            pref.updated_at = _utc_now()
        session.commit()


def share_what_if_scenario(
    settings: Settings,
    current_user: AuthUserPublic,
    scenario_id: str,
    payload: ShareScenarioRequest,
) -> ScenarioSummaryItem:
    _require_db(settings)
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace

    with session_scope(settings) as session:
        row, versions = _load_scenario_and_versions_in_tx(
            session,
            source_namespace=source_ns,
            scenario_id=scenario_id,
        )
        if row.owner_user_id != current_user.id:
            raise ScenarioAccessDeniedError(
                "Chỉ người tạo phương án mới có quyền thay đổi cấu hình chia sẻ."
            )
        if payload.share_mode == "USERS":
            existing_uids = set(
                session.scalars(
                    select(AuthUser.id).where(
                        AuthUser.id.in_(payload.shared_user_ids),
                        AuthUser.is_active.is_(True),
                    )
                ).all()
            )
            missing = [u for u in payload.shared_user_ids if u not in existing_uids]
            if missing:
                raise ScenarioValidationError(
                    "Một hoặc nhiều tài khoản được chọn để chia sẻ không tồn tại hoặc đang bị khóa."
                )

        row.share_mode = payload.share_mode
        row.shared_roles_json = json.dumps(
            sorted(set(payload.shared_roles)), ensure_ascii=False
        )
        row.shared_user_ids_json = json.dumps(
            sorted(set(payload.shared_user_ids)), ensure_ascii=False
        )
        row.updated_at = _utc_now()
        session.commit()

        active_ctx = load_scenario_baseline_context(
            settings,
            session=session,
            current_user=current_user,
            filters=ScenarioScopeFilters(),
        )
        loc_names = _load_location_names(session, source_ns)
        pref = session.scalar(
            select(UserScenarioPreference).where(
                UserScenarioPreference.user_id == current_user.id,
                UserScenarioPreference.source_namespace == source_ns,
            )
        )
        pinned_sid = (
            row.public_id if (pref is not None and pref.pinned_scenario_id == row.id) else None
        )
        return _serialize_scenario_summary(
            row,
            versions[0],
            current_user=current_user,
            owner_username=current_user.username,
            location_name_map=loc_names,
            active_snapshot_id=active_ctx.active_snapshot_id,
            pinned_scenario_id=pinned_sid,
        )


def compare_what_if_scenarios(
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CompareScenariosRequest,
) -> ScenarioComparisonResponse:
    _require_db(settings)
    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=source_ns,
        )
        active_ctx = load_scenario_baseline_context(
            settings,
            session=session,
            current_user=current_user,
            filters=ScenarioScopeFilters(),
        )
        loc_names = _load_location_names(session, source_ns)
        pref = session.scalar(
            select(UserScenarioPreference).where(
                UserScenarioPreference.user_id == current_user.id,
                UserScenarioPreference.source_namespace == source_ns,
            )
        )
        pinned_sid: str | None = None
        if pref is not None and pref.pinned_scenario_id is not None:
            p_pub = session.scalar(
                select(WhatIfScenario.public_id).where(
                    WhatIfScenario.id == pref.pinned_scenario_id,
                    WhatIfScenario.source_namespace == source_ns,
                )
            )
            pinned_sid = str(p_pub) if p_pub else None

        items: list[ScenarioComparisonItem] = []
        owner_ids: set[int] = set()
        loaded_pairs: list[tuple[WhatIfScenario, WhatIfScenarioVersion]] = []
        for sid in payload.scenario_ids:
            row, vers = _load_scenario_and_versions_in_tx(
                session,
                source_namespace=source_ns,
                scenario_id=sid,
            )
            if not _scenario_visible_by_acl(row, current_user):
                raise ScenarioAccessDeniedError()
            _ensure_scenario_scope_accessible(row, scope)
            owner_ids.add(row.owner_user_id)
            loaded_pairs.append((row, vers[0]))

        uname_map = _load_usernames_map(session, owner_ids)
        snap_ids: set[str | None] = set()
        scope_sigs: set[str] = set()
        for row, latest_ver in loaded_pairs:
            filters = ScenarioScopeFilters.model_validate_json(latest_ver.filters_json)
            assumptions = ScenarioAssumptionsInput.model_validate_json(latest_ver.parameters_json)
            baseline = ScenarioBaselineSummary.model_validate_json(
                latest_ver.baseline_metrics_json
            )
            comp = ScenarioComputationResult.model_validate_json(
                latest_ver.computed_results_json
            )
            summary = _serialize_scenario_summary(
                row,
                latest_ver,
                current_user=current_user,
                owner_username=uname_map.get(row.owner_user_id),
                location_name_map=loc_names,
                active_snapshot_id=active_ctx.active_snapshot_id,
                pinned_scenario_id=pinned_sid,
            )
            snap_ids.add(row.pinned_snapshot_id)
            scope_sigs.add(
                f"{filters.start_date}|{filters.end_date}|{filters.category}|{filters.product_id}|{filters.channel}|{filters.location_id}"
            )
            items.append(
                ScenarioComparisonItem(
                    scenario=summary,
                    filters=filters,
                    assumptions=assumptions,
                    baseline=baseline,
                    computation=comp,
                )
            )

        highest_base = max(
            items,
            key=lambda x: x.computation.base_case.projected_revenue_vnd,
        ).scenario.scenario_id
        lowest_risk = max(
            items,
            key=lambda x: x.computation.worst_case.projected_revenue_vnd,
        ).scenario.scenario_id
        cross_snap = len(snap_ids) > 1
        cross_scope = len(scope_sigs) > 1
        notes: list[str] = [
            "Bảng đối chiếu giữ nguyên dữ liệu đã chốt của từng phương án tại thời điểm lưu.",
        ]
        if cross_snap:
            notes.append(
                "Cảnh báo đối chiếu: các phương án được tạo trên nhiều phiên chụp dữ liệu khác nhau."
            )
        if cross_scope:
            notes.append(
                "Lưu ý phạm vi: các phương án đang áp dụng bộ lọc kỳ, danh mục, sản phẩm hoặc chi nhánh khác nhau."
            )
        return ScenarioComparisonResponse(
            items=items,
            highest_base_revenue_scenario_id=highest_base,
            lowest_downside_risk_scenario_id=lowest_risk,
            cross_snapshot_warning=cross_snap,
            cross_scope_warning=cross_scope,
            comparison_notes_vi=notes,
        )


def _ensure_provider_ready(provider: AiProvider) -> None:
    st = provider.get_status()
    if st.status == "NOT_CONFIGURED":
        raise AiProviderNotConfiguredError()
    if st.status == "SDK_MISSING":
        raise AiSdkMissingError()
    if st.status == "DISABLED" or not st.can_generate:
        raise AiGenerationDisabledError()


def _register_scenario_facts(
    ledger: EvidenceLedger,
    *,
    baseline: ScenarioBaselineSummary,
    computation: ScenarioComputationResult,
    assumptions: ScenarioAssumptionsInput,
    scope_summary_vi: str,
    pinned_snapshot_id: str | None = None,
) -> None:
    def _vnd(val: int) -> str:
        sign = "-" if val < 0 else ""
        return f"{sign}{abs(val):,}".replace(",", ".") + f" {baseline.currency}"

    def _add(
        *,
        idx: int,
        label_vi: str,
        value: float | int | None,
        unit: str,
        kind: str,
        formatted_value: str,
    ) -> None:
        cite_id = f"C{idx}"
        fact_id = f"scen_fact_{idx}"
        cite = AssistantCitationItem(
            cite_id=cite_id,
            fact_id=fact_id,
            source_tool="query_deep_analytics_breakdown",
            source_tool_label_vi="Động cơ mô phỏng giá – sản lượng",
            label_vi=label_vi,
            formatted_value=formatted_value,
            raw_value=float(value) if value is not None else None,
            unit=unit,
            currency=baseline.currency if unit == baseline.currency else None,
            period_label=scope_summary_vi,
            scope_label_vi=scope_summary_vi,
            snapshot_id=pinned_snapshot_id,
            deep_link_href="/scenarios",
        )
        ledger.add_fact(
            fact_id=fact_id,
            cite=cite,
            value=value,
            kind=kind,  # type: ignore[arg-type]
        )
        if value is not None and float(value) < 0:
            # Allow prose referring to magnitude after directional verbs like "giảm 5.000.000 VND"
            ledger.facts.append(
                ledger.facts[-1].__class__(
                    fact_id=f"scen_fact_{idx}_abs",
                    cite_id=cite_id,
                    label_vi=label_vi,
                    value=abs(float(value)),
                    kind=kind,  # type: ignore[arg-type]
                    source_tool="scenario_deterministic_engine",
                )
            )

    base = computation.base_case
    best = computation.best_case
    worst = computation.worst_case
    _add(
        idx=1,
        label_vi="Doanh thu kỳ nền",
        value=baseline.baseline_revenue_vnd,
        unit=baseline.currency,
        kind="currency",
        formatted_value=_vnd(baseline.baseline_revenue_vnd),
    )
    _add(
        idx=2,
        label_vi="Doanh thu giả định cơ sở",
        value=base.projected_revenue_vnd,
        unit=baseline.currency,
        kind="currency",
        formatted_value=_vnd(base.projected_revenue_vnd),
    )
    _add(
        idx=3,
        label_vi="Chênh lệch doanh thu cơ sở",
        value=base.revenue_delta_vnd,
        unit=baseline.currency,
        kind="currency",
        formatted_value=_vnd(base.revenue_delta_vnd),
    )
    _add(
        idx=4,
        label_vi="Tỷ lệ thay đổi doanh thu cơ sở",
        value=base.revenue_delta_pct,
        unit="%",
        kind="percent",
        formatted_value=f"{base.revenue_delta_pct:+.2f}%" if base.revenue_delta_pct is not None else "—",
    )
    _add(
        idx=5,
        label_vi="Hiệu ứng thuần do đổi đơn giá",
        value=base.pure_price_effect_vnd,
        unit=baseline.currency,
        kind="currency",
        formatted_value=_vnd(base.pure_price_effect_vnd),
    )
    _add(
        idx=6,
        label_vi="Hiệu ứng thuần do đổi sản lượng",
        value=base.pure_volume_effect_vnd,
        unit=baseline.currency,
        kind="currency",
        formatted_value=_vnd(base.pure_volume_effect_vnd),
    )
    _add(
        idx=7,
        label_vi="Hiệu ứng tương tác và làm tròn",
        value=base.interaction_and_rounding_effect_vnd,
        unit=baseline.currency,
        kind="currency",
        formatted_value=_vnd(base.interaction_and_rounding_effect_vnd),
    )
    _add(
        idx=8,
        label_vi="Mức điều chỉnh đơn giá giả định",
        value=float(assumptions.price_change_pct),
        unit="%",
        kind="percent",
        formatted_value=f"{float(assumptions.price_change_pct):+.2f}%",
    )
    _add(
        idx=9,
        label_vi="Mức điều chỉnh sản lượng áp dụng",
        value=computation.effective_volume_change_pct,
        unit="%",
        kind="percent",
        formatted_value=f"{computation.effective_volume_change_pct:+.2f}%",
    )
    _add(
        idx=10,
        label_vi="Sản lượng kỳ nền",
        value=baseline.baseline_units,
        unit="sản phẩm",
        kind="count",
        formatted_value=f"{baseline.baseline_units:,}".replace(",", "."),
    )
    _add(
        idx=11,
        label_vi="Sản lượng giả định cơ sở",
        value=base.projected_units,
        unit="sản phẩm",
        kind="count",
        formatted_value=f"{base.projected_units:,}".replace(",", "."),
    )
    _add(
        idx=12,
        label_vi="Số đơn hàng kỳ nền",
        value=baseline.baseline_orders,
        unit="đơn",
        kind="count",
        formatted_value=f"{baseline.baseline_orders:,}".replace(",", "."),
    )
    _add(
        idx=13,
        label_vi="Số đơn hàng giả định cơ sở",
        value=base.projected_orders,
        unit="đơn",
        kind="count",
        formatted_value=f"{base.projected_orders:,}".replace(",", "."),
    )
    if computation.break_even_volume_change_pct is not None:
        _add(
            idx=14,
            label_vi="Ngưỡng đổi sản lượng hòa vốn doanh thu gộp",
            value=computation.break_even_volume_change_pct,
            unit="%",
            kind="percent",
            formatted_value=f"{computation.break_even_volume_change_pct:+.2f}%",
        )
    _add(
        idx=15,
        label_vi="Doanh thu phương án thuận lợi",
        value=best.projected_revenue_vnd,
        unit=baseline.currency,
        kind="currency",
        formatted_value=_vnd(best.projected_revenue_vnd),
    )
    _add(
        idx=16,
        label_vi="Doanh thu phương án thận trọng",
        value=worst.projected_revenue_vnd,
        unit=baseline.currency,
        kind="currency",
        formatted_value=_vnd(worst.projected_revenue_vnd),
    )
    _add(
        idx=17,
        label_vi="Tỷ lệ thay đổi doanh thu thuận lợi",
        value=best.revenue_delta_pct,
        unit="%",
        kind="percent",
        formatted_value=f"{best.revenue_delta_pct:+.2f}%" if best.revenue_delta_pct is not None else "—",
    )
    _add(
        idx=18,
        label_vi="Tỷ lệ thay đổi doanh thu thận trọng",
        value=worst.revenue_delta_pct,
        unit="%",
        kind="percent",
        formatted_value=f"{worst.revenue_delta_pct:+.2f}%" if worst.revenue_delta_pct is not None else "—",
    )
    if baseline.baseline_aov_vnd is not None:
        _add(
            idx=19,
            label_vi="Giá trị trung bình mỗi đơn kỳ nền",
            value=baseline.baseline_aov_vnd,
            unit=baseline.currency,
            kind="currency",
            formatted_value=_vnd(baseline.baseline_aov_vnd),
        )
    if base.projected_aov_vnd is not None:
        _add(
            idx=20,
            label_vi="Giá trị trung bình mỗi đơn giả định",
            value=base.projected_aov_vnd,
            unit=baseline.currency,
            kind="currency",
            formatted_value=_vnd(base.projected_aov_vnd),
        )
    if baseline.passive_inventory_on_hand_units is not None:
        _add(
            idx=21,
            label_vi="Tồn kho hiện có tham khảo",
            value=baseline.passive_inventory_on_hand_units,
            unit="sản phẩm",
            kind="count",
            formatted_value=f"{baseline.passive_inventory_on_hand_units:,}".replace(",", "."),
        )
    _add(
        idx=22,
        label_vi="Chênh lệch sản lượng cơ sở",
        value=base.units_delta,
        unit="sản phẩm",
        kind="count",
        formatted_value=f"{base.units_delta:+,}".replace(",", "."),
    )
    _add(
        idx=23,
        label_vi="Chênh lệch số đơn hàng cơ sở",
        value=base.orders_delta,
        unit="đơn",
        kind="count",
        formatted_value=f"{base.orders_delta:+,}".replace(",", "."),
    )
    _add(
        idx=24,
        label_vi="Chênh lệch doanh thu thuận lợi",
        value=best.revenue_delta_vnd,
        unit=baseline.currency,
        kind="currency",
        formatted_value=_vnd(best.revenue_delta_vnd),
    )
    _add(
        idx=25,
        label_vi="Chênh lệch doanh thu thận trọng",
        value=worst.revenue_delta_vnd,
        unit=baseline.currency,
        kind="currency",
        formatted_value=_vnd(worst.revenue_delta_vnd),
    )
    _add(
        idx=26,
        label_vi="Mức đổi sản lượng phương án thuận lợi",
        value=best.applied_volume_change_pct,
        unit="%",
        kind="percent",
        formatted_value=f"{best.applied_volume_change_pct:+.2f}%",
    )
    _add(
        idx=27,
        label_vi="Mức đổi sản lượng phương án thận trọng",
        value=worst.applied_volume_change_pct,
        unit="%",
        kind="percent",
        formatted_value=f"{worst.applied_volume_change_pct:+.2f}%",
    )
    _add(
        idx=28,
        label_vi="Số ngày quan sát kỳ nền",
        value=baseline.observed_days,
        unit="ngày",
        kind="count",
        formatted_value=str(baseline.observed_days),
    )
    _add(
        idx=29,
        label_vi="Biên độ nới sản lượng thuận lợi",
        value=float(assumptions.optimistic_volume_upside_pct),
        unit="%",
        kind="percent",
        formatted_value=f"+{float(assumptions.optimistic_volume_upside_pct):.2f}%",
    )
    _add(
        idx=30,
        label_vi="Biên độ trừ sản lượng thận trọng",
        value=-abs(float(assumptions.pessimistic_volume_downside_pct)),
        unit="%",
        kind="percent",
        formatted_value=f"{-abs(float(assumptions.pessimistic_volume_downside_pct)):.2f}%",
    )
    if baseline.baseline_avg_unit_price_vnd is not None:
        _add(
            idx=31,
            label_vi="Đơn giá bán bình quân kỳ nền",
            value=baseline.baseline_avg_unit_price_vnd,
            unit=baseline.currency,
            kind="currency",
            formatted_value=_vnd(baseline.baseline_avg_unit_price_vnd),
        )
    if base.projected_avg_unit_price_vnd is not None:
        _add(
            idx=32,
            label_vi="Đơn giá bán bình quân giả định",
            value=base.projected_avg_unit_price_vnd,
            unit=baseline.currency,
            kind="currency",
            formatted_value=_vnd(base.projected_avg_unit_price_vnd),
        )
    _add(
        idx=33,
        label_vi="Sản lượng phương án thuận lợi",
        value=best.projected_units,
        unit="sản phẩm",
        kind="count",
        formatted_value=f"{best.projected_units:,}".replace(",", "."),
    )
    _add(
        idx=34,
        label_vi="Sản lượng phương án thận trọng",
        value=worst.projected_units,
        unit="sản phẩm",
        kind="count",
        formatted_value=f"{worst.projected_units:,}".replace(",", "."),
    )
    if float(assumptions.optimistic_price_delta_pct) != 0.0:
        _add(
            idx=35,
            label_vi="Biên độ nới đơn giá thuận lợi",
            value=float(assumptions.optimistic_price_delta_pct),
            unit="%",
            kind="percent",
            formatted_value=f"{float(assumptions.optimistic_price_delta_pct):+.2f}%",
        )
    if float(assumptions.pessimistic_price_delta_pct) != 0.0:
        _add(
            idx=36,
            label_vi="Biên độ trừ đơn giá thận trọng",
            value=-abs(float(assumptions.pessimistic_price_delta_pct)),
            unit="%",
            kind="percent",
            formatted_value=f"{-abs(float(assumptions.pessimistic_price_delta_pct)):.2f}%",
        )


def explain_what_if_scenario(
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    provider: AiProvider,
    rate_limiter: LocalAiRateLimiter,
    payload: ExplainScenarioRequest,
) -> ScenarioExplainResponse:
    if "assistant:use" not in current_user.permissions:
        raise RolePermissionDeniedError("assistant:use")

    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace
    pinned_snapshot_id: str | None = None
    persisted_version_id: int | None = None
    can_persist = False

    if payload.scenario_id:
        _require_db(settings)
        with session_scope(settings) as session:
            scope = resolve_user_location_scope_from_session(
                session,
                current_user=current_user,
                source_namespace=source_ns,
            )
            row, vers = _load_scenario_and_versions_in_tx(
                session,
                source_namespace=source_ns,
                scenario_id=payload.scenario_id,
            )
            if not _scenario_visible_by_acl(row, current_user):
                raise ScenarioAccessDeniedError()
            _ensure_scenario_scope_accessible(row, scope)
            ver = vers[0]
            filters = ScenarioScopeFilters.model_validate_json(ver.filters_json)
            assumptions = ScenarioAssumptionsInput.model_validate_json(ver.parameters_json)
            baseline = ScenarioBaselineSummary.model_validate_json(ver.baseline_metrics_json)
            computation = ScenarioComputationResult.model_validate_json(
                ver.computed_results_json
            )
            pinned_snapshot_id = row.pinned_snapshot_id
            loc_names = _load_location_names(session, source_ns)
            scope_summary_vi = format_scope_summary_vi(
                filters=filters,
                location_name_map=loc_names,
                period_start=baseline.period_start,
                period_end=baseline.period_end,
            )
            persisted_version_id = ver.id
            can_persist = (row.owner_user_id == current_user.id) and (
                "scenarios:simulate" in current_user.permissions
            )
    else:
        if "scenarios:simulate" not in current_user.permissions:
            raise RolePermissionDeniedError("scenarios:simulate")
        ensure_scenario_type_enabled(payload.scenario_type)
        prev = preview_what_if_scenario(
            settings,
            current_user,
            ScenarioPreviewRequest(
                scenario_type=payload.scenario_type,
                filters=payload.filters or ScenarioScopeFilters(),
                assumptions=payload.assumptions or ScenarioAssumptionsInput(),
            ),
        )
        filters = prev.filters
        assumptions = prev.assumptions
        baseline = prev.baseline
        computation = prev.computation
        pinned_snapshot_id = prev.pinned_snapshot_id
        scope_summary_vi = prev.scope_summary_vi

    ledger = EvidenceLedger()
    _register_scenario_facts(
        ledger,
        baseline=baseline,
        computation=computation,
        assumptions=assumptions,
        scope_summary_vi=scope_summary_vi,
        pinned_snapshot_id=pinned_snapshot_id,
    )

    _ensure_provider_ready(provider)

    if settings.database_url:
        with session_scope(settings) as session:
            _, gov_pol = ensure_default_prompts_and_governance_in_tx(
                session,
                source_namespace=source_ns,
                provider=provider,
                actor_user_id=current_user.id,
            )
            allowed_q, q_reason = check_quota_and_budget_in_tx(
                session,
                source_namespace=source_ns,
                owner_user_id=current_user.id,
                policy=gov_pol,
                now=_utc_now(),
            )
            if not allowed_q:
                session.commit()
                raise AiQuotaExceededError(q_reason)
            session.commit()

    system_prompt = (
        "Bạn là chuyên viên phân tích tài chính – bán lẻ hỗ trợ đọc kết quả mô phỏng giả định. "
        "Trả lời hoàn toàn bằng tiếng Việt tự nhiên, rõ ràng, không dùng thuật ngữ lập trình, tiếng Anh kỹ thuật hay tên kho lưu trữ. "
        "BẮT BUỘC mọi con số xuất hiện trong câu trả lời PHẢI có mặt nguyên vẹn trong danh sách facts bên dưới (kèm mã [C1]..[Cn] nếu trích dẫn); "
        "tuyệt đối không tự tính thêm con số mới, không đánh số đầu dòng dạng 1., 2., 3. (hãy dùng gạch đầu dòng '-' và tiêu đề chữ). "
        "Tuyệt đối không tự bịa số liệu giá vốn hàng bán, biên lợi nhuận, thời gian giao hàng nhà cung cấp hay tự khẳng định tham số giá/lượng là độ co giãn cầu học từ dữ liệu."
    )
    facts_payload = {
        "scope_summary_vi": scope_summary_vi,
        "assumption_nature": computation.assumption_nature,
        "is_learned_elasticity": False,
        "assumptions": {
            "price_change_pct": float(assumptions.price_change_pct),
            "effective_volume_change_pct": computation.effective_volume_change_pct,
            "volume_mode": assumptions.volume_mode,
        },
        "break_even_note_vi": computation.break_even_note_vi,
        "facts": [
            {
                "cite_id": c.cite_id,
                "label": c.label_vi,
                "value": c.formatted_value,
            }
            for c in ledger.citations
        ],
        "focus_question": payload.focus_question or "Giải thích ý nghĩa, đóng góp giá/sản lượng và giới hạn của các giả định này.",
    }
    user_prompt = (
        "Hãy phân tích ngắn gọn phương án mô phỏng dựa duy nhất vào FACTS JSON sau:\n"
        f"{json.dumps(facts_payload, ensure_ascii=False)}\n"
        "Trình bày 3 mục dùng gạch đầu dòng '-' với tiêu đề chữ: Tác động doanh thu và sản lượng cơ sở; Đóng góp hiệu ứng đơn giá với sản lượng và khoảng thuận lợi hay thận trọng; Giới hạn giả định cần lưu ý."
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
    except AppServiceError as exc:
        if settings.database_url:
            with session_scope(settings) as session:
                p_map, _ = ensure_default_prompts_and_governance_in_tx(
                    session,
                    source_namespace=source_ns,
                    actor_user_id=current_user.id,
                )
                record_request_trace_in_tx(
                    session,
                    source_namespace=source_ns,
                    owner_user_id=current_user.id,
                    surface="INSIGHT_SUMMARY",
                    prompt_version=p_map["INSIGHT_SUMMARY"],
                    provider_name=provider.provider_name,
                    model_name=provider.model_name,
                    snapshot_id=pinned_snapshot_id,
                    raw_question=f"SCENARIO_EXPLAIN:{payload.scenario_id or 'preview'}",
                    outcome_status="PROVIDER_ERROR",
                    provider_called=True,
                    latency_ms=max(1, int(round((time.perf_counter() - t0) * 1000))),
                    telemetry=ProviderUsageTelemetry(usage_status="UNKNOWN"),
                )
                session.commit()
        raise exc
    except Exception as exc:
        raise AiProviderError() from exc

    parsed = extract_structured_llm_payload(raw_out)
    candidate_text = str(parsed.get("answer_text") or "").strip() or raw_out
    final_text, ver_status, num_report, final_citations = verify_grounded_assistant_output(
        raw_answer_text=candidate_text,
        ledger=ledger,
        cited_ids_from_model=None,
        question=payload.focus_question or "Giải thích phương án mô phỏng",
    )
    final_text = sanitize_assistant_prose(final_text)
    latency_ms = max(1, int(round((time.perf_counter() - t0) * 1000)))

    telemetry_summary = AssistantTurnTelemetrySummary(
        usage_status=telemetry_obs.usage_status,
        cost_status="UNKNOWN_MISSING_USAGE",
        latency_ms=latency_ms,
        cache_hit=False,
        provider_called=True,
        prompt_version_label="v1",
        model_name=provider.model_name,
    )

    if settings.database_url:
        with session_scope(settings) as session:
            p_map, _ = ensure_default_prompts_and_governance_in_tx(
                session,
                source_namespace=source_ns,
                provider=provider,
                actor_user_id=current_user.id,
            )
            _, telemetry_summary = record_request_trace_in_tx(
                session,
                source_namespace=source_ns,
                owner_user_id=current_user.id,
                surface="INSIGHT_SUMMARY",
                prompt_version=p_map["INSIGHT_SUMMARY"],
                provider_name=provider.provider_name,
                model_name=provider.model_name,
                snapshot_id=pinned_snapshot_id,
                raw_question=f"SCENARIO_EXPLAIN:{payload.scenario_id or 'preview'}",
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

    now = _utc_now()
    explanation = ScenarioAiExplanationPayload(
        answer_text=final_text,
        verification_status=ver_status,
        verification_summary_vi=num_report.summary_vi,
        numeric_report=num_report,
        citations=final_citations,
        telemetry=telemetry_summary,
        provider_name=provider.provider_name,
        model_name=provider.model_name,
        generated_at=now,
    )

    persisted = False
    if persisted_version_id is not None and can_persist and settings.database_url:
        with session_scope(settings) as session:
            vrow = session.scalar(
                select(WhatIfScenarioVersion).where(
                    WhatIfScenarioVersion.id == persisted_version_id
                )
            )
            if vrow is not None:
                vrow.ai_explanation_json = explanation.model_dump_json()
                session.commit()
                persisted = True

    return ScenarioExplainResponse(
        scenario_id=payload.scenario_id,
        persisted_to_version=persisted,
        explanation=explanation,
        disclaimer_vi=(
            "Nội dung diễn giải được đối chiếu số liệu từ phương án mô phỏng; đây chỉ là góc nhìn tham khảo trên giả định người dùng nhập, chưa phản ánh giá vốn hay cam kết doanh thu."
        ),
    )


def get_overview_scenario_selection(
    settings: Settings,
    current_user: AuthUserPublic,
    *,
    requested_scenario_id: str | None = None,
) -> ScenarioOverviewSelectionResponse:
    if not settings.database_url:
        return ScenarioOverviewSelectionResponse()

    profile = resolve_sales_source_profile(settings, None)
    source_ns = profile.source_namespace

    with session_scope(settings) as session:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=source_ns,
        )
        active_ctx = load_scenario_baseline_context(
            settings,
            session=session,
            current_user=current_user,
            filters=ScenarioScopeFilters(),
        )
        pref = session.scalar(
            select(UserScenarioPreference).where(
                UserScenarioPreference.user_id == current_user.id,
                UserScenarioPreference.source_namespace == source_ns,
            )
        )
        pinned_id_str: str | None = None
        if pref is not None and pref.pinned_scenario_id is not None:
            p_pub = session.scalar(
                select(WhatIfScenario.public_id).where(
                    WhatIfScenario.id == pref.pinned_scenario_id,
                    WhatIfScenario.source_namespace == source_ns,
                    WhatIfScenario.status == "ACTIVE",
                )
            )
            if p_pub:
                pinned_id_str = str(p_pub)

        target_row: WhatIfScenario | None = None
        if requested_scenario_id:
            target_row = session.scalar(
                select(WhatIfScenario).where(
                    WhatIfScenario.source_namespace == source_ns,
                    WhatIfScenario.public_id == requested_scenario_id,
                    WhatIfScenario.status == "ACTIVE",
                )
            )
            if target_row is None or not _user_can_view_scenario(
                target_row, current_user, scope
            ):
                target_row = None
        elif pref is not None and pref.pinned_scenario_id is not None:
            cand = session.scalar(
                select(WhatIfScenario).where(
                    WhatIfScenario.id == pref.pinned_scenario_id,
                    WhatIfScenario.source_namespace == source_ns,
                    WhatIfScenario.status == "ACTIVE",
                )
            )
            if cand is not None and _user_can_view_scenario(cand, current_user, scope):
                target_row = cand

        if target_row is None:
            return ScenarioOverviewSelectionResponse(
                pinned_scenario_id=None,
                selected_scenario=None,
                selected_version=None,
                stale_snapshot_warning_vi=None,
            )

        ver = session.scalar(
            select(WhatIfScenarioVersion)
            .where(WhatIfScenarioVersion.scenario_id == target_row.id)
            .order_by(WhatIfScenarioVersion.version_number.desc())
        )
        if ver is None:
            return ScenarioOverviewSelectionResponse()

        user_ids = {target_row.owner_user_id}
        if ver.created_by_user_id is not None:
            user_ids.add(ver.created_by_user_id)
        uname_map = _load_usernames_map(session, user_ids)
        loc_names = _load_location_names(session, source_ns)
        summary = _serialize_scenario_summary(
            target_row,
            ver,
            current_user=current_user,
            owner_username=uname_map.get(target_row.owner_user_id),
            location_name_map=loc_names,
            active_snapshot_id=active_ctx.active_snapshot_id,
            pinned_scenario_id=pinned_id_str,
        )
        ver_item = _serialize_version_item(
            ver,
            creator_username=uname_map.get(ver.created_by_user_id)
            if ver.created_by_user_id is not None
            else None,
        )
        stale_warn = (
            "Số liệu phương án đang giữ theo phiên chụp cũ; cập nhật phiên bản mới trong màn hình Mô phỏng nếu cần đồng bộ dữ liệu mới nhất."
            if summary.is_snapshot_stale
            else None
        )
        return ScenarioOverviewSelectionResponse(
            pinned_scenario_id=pinned_id_str,
            selected_scenario=summary,
            selected_version=ver_item,
            stale_snapshot_warning_vi=stale_warn,
        )


def update_overview_scenario_selection(
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateOverviewScenarioSelectionRequest,
) -> ScenarioOverviewSelectionResponse:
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
        target_db_id: int | None = None
        if payload.scenario_id is not None:
            row, _ = _load_scenario_and_versions_in_tx(
                session,
                source_namespace=source_ns,
                scenario_id=payload.scenario_id,
            )
            if not _scenario_visible_by_acl(row, current_user):
                raise ScenarioAccessDeniedError()
            _ensure_scenario_scope_accessible(row, scope)
            target_db_id = row.id

        pref = session.scalar(
            select(UserScenarioPreference).where(
                UserScenarioPreference.user_id == current_user.id,
                UserScenarioPreference.source_namespace == source_ns,
            )
        )
        if pref is None:
            pref = UserScenarioPreference(
                user_id=current_user.id,
                source_namespace=source_ns,
                pinned_scenario_id=target_db_id,
                updated_at=now,
            )
            session.add(pref)
        else:
            pref.pinned_scenario_id = target_db_id
            pref.updated_at = now
        session.commit()

    return get_overview_scenario_selection(settings, current_user)
