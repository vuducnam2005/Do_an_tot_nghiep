from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.core.errors import (
    InvalidMetricQueryError,
    LocationAccessDeniedError,
    RolePermissionDeniedError,
)
from app.modules.analytics.repository import (
    repository_has_direct_location_ids,
    resolve_analytics_repository,
)
from app.modules.auth.dependencies import require_permission
from app.modules.auth.schemas import AuthUserPublic
from app.modules.metrics.schemas import (
    MetricDefinitionsResponse,
    MetricQueryRequest,
    MetricQueryResponse,
)
from app.modules.metrics.service import (
    execute_metric_query,
    get_metric_definitions_catalog,
)
from app.modules.organization.access import (
    assert_location_id_permitted,
    resolve_sales_channels_for_scope,
    resolve_user_location_scope,
)
from app.modules.sales.profiles import resolve_sales_source_profile

metrics_router = APIRouter(
    prefix="/api/v1/metrics",
    tags=["Semantic Metrics"],
)


_COST_METRIC_IDS: frozenset[str] = frozenset(
    {
        "total_cogs",
        "gross_profit",
        "gross_margin_pct",
        "cost_coverage_pct",
        "cogs_after_returns",
        "gross_profit_after_returns",
    }
)


def _caller_can_view_cost(current_user: AuthUserPublic) -> bool:
    return bool(current_user.is_admin or "finance:view_cost" in current_user.permissions)


@metrics_router.get(
    "/definitions",
    response_model=MetricDefinitionsResponse,
    summary="Danh mục định nghĩa chỉ số kinh doanh chuẩn hóa",
)
def list_metric_definitions_endpoint(
    current_user: Annotated[AuthUserPublic, Depends(require_permission("analytics:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MetricDefinitionsResponse:
    """Return governed metric registry definitions and available dimensions."""
    repository = resolve_analytics_repository(settings)
    catalog = get_metric_definitions_catalog(repository)
    if not _caller_can_view_cost(current_user):
        catalog.definitions = [
            m for m in catalog.definitions if m.metric_id not in _COST_METRIC_IDS
        ]
    profile = resolve_sales_source_profile(settings)
    scope = resolve_user_location_scope(
        settings,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access:
        allowed_chans = set(scope.allowed_sales_channels or ())
        catalog.available_channels = [
            ch for ch in catalog.available_channels if ch in allowed_chans
        ]
    return catalog


@metrics_router.post(
    "/query",
    response_model=MetricQueryResponse,
    summary="Truy vấn chỉ số chuẩn hóa theo kỳ, chiều lọc và so sánh kỳ",
)
def query_metrics_endpoint(
    payload: MetricQueryRequest,
    current_user: Annotated[AuthUserPublic, Depends(require_permission("analytics:view"))],
    settings: Annotated[Settings, Depends(get_settings)],
) -> MetricQueryResponse:
    """Execute governed semantic metric query with optional period comparison."""
    if not _caller_can_view_cost(current_user):
        requested_cost = [m for m in payload.metric_ids if m in _COST_METRIC_IDS]
        if requested_cost:
            raise RolePermissionDeniedError(
                "Tài khoản không có quyền truy cập chỉ số giá vốn hoặc lãi gộp (finance:view_cost)."
            )
    profile = resolve_sales_source_profile(settings)
    scope = resolve_user_location_scope(
        settings,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if payload.filters.location_id:
        assert_location_id_permitted(scope, payload.filters.location_id)
    repository = resolve_analytics_repository(settings)
    has_direct_loc = repository_has_direct_location_ids(repository)
    allowed_location_ids = (
        scope.allowed_location_public_ids
        if (scope.enforced and not scope.has_all_access)
        else None
    )
    if has_direct_loc:
        if scope.enforced and not scope.has_all_access and not scope.allowed_location_ids:
            raise LocationAccessDeniedError()
        allowed_channels = None
    else:
        allowed_channels = resolve_sales_channels_for_scope(
            scope,
            settings=settings,
            source_namespace=profile.source_namespace,
            requested_channel=payload.filters.channel,
            requested_location_id=payload.filters.location_id,
        )
        if (
            payload.filters.location_id
            and allowed_channels is not None
            and len(allowed_channels) == 0
        ):
            raise InvalidMetricQueryError(
                "Đơn vị đã chọn chưa có dữ liệu bán hàng gắn kết để truy vấn chỉ số."
            )
    res = execute_metric_query(
        repository,
        payload,
        allowed_channels=allowed_channels,
        allowed_location_ids=allowed_location_ids,
    )
    if not _caller_can_view_cost(current_user):
        for cm in _COST_METRIC_IDS:
            res.metrics.pop(cm, None)
    return res
