"""Versioned REST API endpoints for grounded inventory-aware decision support."""

from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BeforeValidator
from sqlalchemy import select

from app.core.config import Settings, get_settings
from app.core.errors import (
    AuthenticationRequiredError,
    ErrorResponse,
    LocationAccessDeniedError,
)
from app.db.session import session_scope
from app.modules.analytics.repository import (
    repository_has_direct_location_ids,
    resolve_analytics_repository,
)
from app.modules.auth.dependencies import require_permission
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_sales_channels_for_scope,
    resolve_user_location_scope,
)
from app.modules.organization.models import OrgLocation
from app.modules.recommendations.repository import (
    InventoryDecisionContext,
    load_inventory_decision_context,
    upsert_decision_alert_review,
)
from app.modules.recommendations.schemas import (
    AlertFilter,
    DecisionReviewRequest,
    DecisionReviewSummary,
    RecommendationsOverviewResponse,
    WindowDays,
)
from app.modules.recommendations.service import (
    build_recommendations_overview,
    ensure_valid_window_bounds,
    normalize_category_filter,
    normalize_search_query,
)
from app.modules.sales.profiles import resolve_sales_source_profile


def _coerce_window_days(value: object) -> WindowDays:
    if isinstance(value, bool):
        raise ValueError("Giá trị window_days phải là 7, 14 hoặc 30.")
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped.isdigit():
            raise ValueError("Giá trị window_days phải là 7, 14 hoặc 30.")
        value = int(stripped)
    if not isinstance(value, int) or value not in (7, 14, 30):
        raise ValueError("Giá trị window_days phải là 7, 14 hoặc 30.")
    return value  # type: ignore[return-value]


_require_decisions_view = require_permission("decisions:view")
_require_decisions_acknowledge = require_permission("decisions:acknowledge")

recommendations_router = APIRouter(
    prefix="/api/v1/recommendations",
    tags=["Recommendations"],
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        503: {"model": ErrorResponse},
    },
)


@recommendations_router.get(
    "/overview",
    response_model=RecommendationsOverviewResponse,
    summary="Tổng quan cảnh báo hỗ trợ quyết định dựa trên doanh thu, tồn kho và dự báo",
)
def get_recommendations_overview(
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_view)],
    window_days: Annotated[
        WindowDays,
        BeforeValidator(_coerce_window_days),
        Query(description="Độ dài mỗi kỳ so sánh tính theo ngày (7, 14 hoặc 30)."),
    ] = 7,
    as_of_date: Annotated[
        date | None,
        Query(description="Ngày kết thúc kỳ hiện tại (YYYY-MM-DD). Mặc định dùng ngày mới nhất."),
    ] = None,
    category: Annotated[
        str | None,
        Query(description="Lọc tùy chọn theo một danh mục sản phẩm."),
    ] = None,
    q: Annotated[
        str | None,
        Query(description="Tìm kiếm tùy chọn theo mã sản phẩm, tên sản phẩm hoặc danh mục."),
    ] = None,
    alert_filter: Annotated[
        AlertFilter,
        Query(description="Lọc nhóm cảnh báo tồn kho."),
    ] = "ALL",
    location_id: Annotated[
        str | None,
        Query(max_length=36, description="Lọc tùy chọn theo mã chi nhánh (ORG-45)."),
    ] = None,
    limit: Annotated[
        int | None,
        Query(ge=1, le=5000, description="Giới hạn tùy chọn số dòng cảnh báo mặt hàng trả về."),
    ] = None,
    settings: Settings = Depends(get_settings),
) -> RecommendationsOverviewResponse:
    """Return rule-based decision-support findings grounded in Sales, Inventory, and Forecast."""
    normalize_category_filter(category)
    normalize_search_query(q)
    if as_of_date is not None:
        ensure_valid_window_bounds(as_of_date, window_days)

    norm_loc = location_id.strip() if location_id and location_id.strip() else None
    repository = resolve_analytics_repository(settings)
    profile = resolve_sales_source_profile(settings)
    scope = resolve_user_location_scope(
        settings,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if norm_loc:
        assert_location_id_permitted(scope, norm_loc)

    is_scoped_restricted = scope.enforced and not scope.has_all_access
    has_direct_loc = repository_has_direct_location_ids(repository)
    allowed_location_ids = (
        scope.allowed_location_public_ids if is_scoped_restricted else None
    )
    if has_direct_loc:
        if is_scoped_restricted and not scope.allowed_location_ids:
            raise LocationAccessDeniedError()
        allowed_channels = None
    else:
        allowed_channels = resolve_sales_channels_for_scope(
            scope,
            settings=settings,
            source_namespace=profile.source_namespace,
            requested_location_id=norm_loc,
        )

    inventory_ctx: InventoryDecisionContext | None = None
    if settings.database_url.strip():
        with session_scope(settings) as session:
            inv_allowed_names: tuple[str, ...] | None = (
                scope.allowed_inventory_location_names
                if is_scoped_restricted
                else None
            )
            if norm_loc:
                loc_obj = session.scalar(
                    select(OrgLocation).where(
                        OrgLocation.source_namespace == profile.source_namespace,
                        OrgLocation.public_id == norm_loc,
                    )
                )
                if loc_obj is not None:
                    inv_allowed_names = (
                        loc_obj.legacy_inventory_location or loc_obj.location_name,
                    )
                else:
                    inv_allowed_names = ()
            period_start_hint: date | None = None
            if as_of_date is not None:
                period_start_hint = as_of_date - timedelta(days=window_days - 1)
            inventory_ctx = load_inventory_decision_context(
                session,
                source_namespace=profile.source_namespace,
                allowed_inventory_location_names=inv_allowed_names,
                location_scope=scope,
                selected_location_id=norm_loc,
                can_view_alerts="alerts:view" in current_user.permissions,
                can_view_anomalies="anomalies:view" in current_user.permissions,
                period_start_date=period_start_hint,
            )

    return build_recommendations_overview(
        repository,
        window_days=window_days,
        as_of_date=as_of_date,
        category=category,
        q=q,
        alert_filter=alert_filter,
        inventory_ctx=inventory_ctx,
        settings=settings,
        location_id=norm_loc if has_direct_loc else None,
        allowed_channels=allowed_channels,
        allowed_location_ids=allowed_location_ids if has_direct_loc else None,
        can_view_cost="finance:view_cost" in current_user.permissions,
        limit=limit,
    )


@recommendations_router.post(
    "/reviews",
    response_model=DecisionReviewSummary,
    summary="Lưu trạng thái đã xem và ghi chú rà soát nội bộ cho cảnh báo",
)
def acknowledge_decision_alert(
    payload: DecisionReviewRequest,
    current_user: Annotated[AuthUserPublic, Depends(_require_decisions_acknowledge)],
    settings: Settings = Depends(get_settings),
) -> DecisionReviewSummary:
    """Persist manual manager/admin acknowledgement without mutating inventory or orders."""
    profile = resolve_sales_source_profile(settings)
    with session_scope(settings) as session:
        actor = session.execute(
            select(AuthUser).where(AuthUser.id == current_user.id)
        ).scalar_one_or_none()
        if actor is None or not actor.is_active:
            raise AuthenticationRequiredError()

        summary = upsert_decision_alert_review(
            session,
            source_namespace=profile.source_namespace,
            target_key=payload.target_key,
            external_product_id=payload.external_product_id,
            alert_type=payload.alert_type,
            window_days=payload.window_days,
            as_of_date=payload.as_of_date,
            note=payload.note,
            actor=actor,
        )
        session.commit()
        return summary
