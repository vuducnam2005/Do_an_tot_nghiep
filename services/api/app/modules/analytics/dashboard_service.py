from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import secrets
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    DashboardAccessDeniedError,
    DashboardLayoutConflictError,
    DashboardLayoutNotFoundError,
    DashboardSnapshotNotFoundError,
    InvalidDashboardConfigError,
    LocationAccessDeniedError,
)
from app.ml.repository import ForecastRepository
from app.ml.scoped import ScopedForecastRepository
from app.modules.analytics.dashboard_schemas import (
    CreateDashboardLayoutRequest,
    CreateDashboardSnapshotRequest,
    DashboardLayoutItem,
    DashboardLayoutVersionItem,
    DashboardPreferencePublic,
    DashboardPresetCode,
    DashboardRolePresetItem,
    DashboardSavedFilterState,
    DashboardShareMode,
    DashboardShareRecipientOption,
    DashboardSnapshotDetailResponse,
    DashboardSnapshotSummaryItem,
    DashboardWidgetCatalogItem,
    DashboardWidgetId,
    DashboardWidgetPlacement,
    DashboardWidgetSize,
    DashboardWorkspaceResponse,
    UpdateDashboardLayoutRequest,
    UpdateDashboardPreferenceRequest,
    UpdateDashboardSnapshotAclRequest,
    VALID_DASHBOARD_PRESET_CODES,
    VALID_DASHBOARD_WIDGET_IDS,
    WIDGET_SIZE_COL_SPANS,
)
from app.modules.analytics.deep_service import (
    list_business_targets,
    query_deep_analytics,
)
from app.modules.analytics.models import (
    DashboardLayout,
    DashboardLayoutVersion,
    DashboardSnapshot,
    UserDashboardPreference,
)
from app.modules.analytics.repository import resolve_analytics_repository
from app.modules.anomalies.service import build_dashboard_anomaly_snapshot_summary
from app.modules.auth.models import AuthUser
from app.modules.auth.schemas import AuthUserPublic, UserRole, VALID_USER_ROLES
from app.modules.jobs.service import list_jobs_overview
from app.modules.metrics.registry import METRIC_REGISTRY_VERSION
from app.modules.metrics.schemas import MetricQueryFilters, MetricQueryRequest
from app.modules.metrics.service import execute_metric_query
from app.modules.organization.access import (
    UserLocationScope,
    resolve_sales_channels_for_scope,
    resolve_user_location_scope,
    resolve_user_location_scope_from_session,
)
from app.modules.organization.models import OrgLocation
from app.modules.organization.service import compute_branch_performance
from app.modules.quality.service import get_quality_overview
from app.modules.sales.profiles import resolve_sales_source_profile


@dataclass(frozen=True)
class _WidgetDefinition:
    widget_id: DashboardWidgetId
    title: str
    description: str
    category_label: str
    default_size: DashboardWidgetSize
    allowed_sizes: tuple[DashboardWidgetSize, ...]
    required_all_permissions: tuple[str, ...]
    required_any_permissions: tuple[str, ...] = ()
    requires_all_locations_scope: bool = False


_WIDGET_REGISTRY: tuple[_WidgetDefinition, ...] = (
    _WidgetDefinition(
        widget_id="kpi_summary_strip",
        title="Dải chỉ số kinh doanh chính",
        description="Tổng doanh thu chủ đạo, số đơn hàng duy nhất, sản lượng bán, giá trị đơn bình quân, biến động kỳ và sai số dự báo.",
        category_label="Chỉ số & Xu hướng",
        default_size="full",
        allowed_sizes=("full",),
        required_all_permissions=("analytics:view",),
    ),
    _WidgetDefinition(
        widget_id="revenue_trend_chart",
        title="Biểu đồ xu hướng đa lớp",
        description="Chuỗi thực tế theo ngày/tuần/tháng/năm kèm đường đối chiếu kỳ trước và lớp dự báo 7/14/30 ngày theo phạm vi.",
        category_label="Chỉ số & Xu hướng",
        default_size="wide",
        allowed_sizes=("wide", "half", "full"),
        required_all_permissions=("analytics:view",),
    ),
    _WidgetDefinition(
        widget_id="top_products_table",
        title="Sản phẩm bán chạy",
        description="Xếp hạng 5 mặt hàng đóng góp doanh thu cao nhất kèm liên kết mở danh mục, phân tích sâu và báo cáo.",
        category_label="Chỉ số & Xu hướng",
        default_size="narrow",
        allowed_sizes=("narrow", "half", "full"),
        required_all_permissions=("analytics:view",),
    ),
    _WidgetDefinition(
        widget_id="branch_performance",
        title="Hiệu suất theo chi nhánh",
        description="Đối chiếu doanh thu các chi nhánh đã ánh xạ và phần kênh chưa định danh cửa hàng khớp 100% tổng kỳ.",
        category_label="Phân tích & Mục tiêu",
        default_size="full",
        allowed_sizes=("full", "half"),
        required_all_permissions=("analytics:view", "org:view"),
    ),
    _WidgetDefinition(
        widget_id="target_progress",
        title="Tiến độ mục tiêu doanh thu",
        description="Đối chiếu thực hiện so với chỉ tiêu kỳ và tiến độ thời gian đã trôi qua.",
        category_label="Phân tích & Mục tiêu",
        default_size="half",
        allowed_sizes=("half", "full"),
        required_all_permissions=("analytics:view",),
    ),
    _WidgetDefinition(
        widget_id="variance_drivers",
        title="Giải thích chênh lệch & Cấu trúc Pareto",
        description="Cầu nối kế toán số học theo sản lượng, đơn giá bán, mặt hàng mới/ngừng phát sinh và tỷ trọng nhóm chủ lực.",
        category_label="Phân tích & Mục tiêu",
        default_size="half",
        allowed_sizes=("half", "full"),
        required_all_permissions=("analytics:view",),
    ),
    _WidgetDefinition(
        widget_id="category_breakdown",
        title="Phân bổ theo danh mục",
        description="Tỷ trọng doanh thu tương tác theo nhóm ngành hàng trên cùng phạm vi lọc.",
        category_label="Phân tích & Mục tiêu",
        default_size="narrow",
        allowed_sizes=("narrow", "half", "full"),
        required_all_permissions=("analytics:view",),
    ),
    _WidgetDefinition(
        widget_id="priority_recommendations",
        title="Việc cần ưu tiên",
        description="Tổng hợp cảnh báo quy tắc vận hành và tồn kho 7 ngày gần nhất có căn cứ số liệu.",
        category_label="Vận hành & Tin cậy",
        default_size="wide",
        allowed_sizes=("wide", "half", "full"),
        required_all_permissions=("decisions:view",),
    ),
    _WidgetDefinition(
        widget_id="anomaly_summary",
        title="Bất thường & sự kiện nổi bật",
        description="Tăng/giảm đột biến đã qua cổng chất lượng dữ liệu và lịch nghỉ, kèm mức ảnh hưởng ước tính và gợi ý kiểm tra vận hành.",
        category_label="Vận hành & Tin cậy",
        default_size="half",
        allowed_sizes=("third", "half", "full"),
        required_all_permissions=("anomalies:view",),
    ),
    _WidgetDefinition(
        widget_id="forecast_summary",
        title="Dự báo ngắn và trung hạn",
        description="Tổng doanh thu dự kiến 7, 14 hoặc 30 ngày tiếp theo theo phạm vi chọn kèm khoảng tham khảo khi đạt chuẩn.",
        category_label="Vận hành & Tin cậy",
        default_size="third",
        allowed_sizes=("third", "half", "full"),
        required_all_permissions=("forecasting:view",),
    ),
    _WidgetDefinition(
        widget_id="data_quality_summary",
        title="Chất lượng dữ liệu",
        description="Điểm 4 tiêu chí kiểm định trên cùng phiên chụp, trạng thái hợp đồng dữ liệu và độ mới.",
        category_label="Vận hành & Tin cậy",
        default_size="third",
        allowed_sizes=("third", "half", "full"),
        required_all_permissions=("data_quality:view",),
    ),
    _WidgetDefinition(
        widget_id="source_sync_status",
        title="Trạng thái kết nối & lịch nền",
        description="Theo dõi nguồn kết nối, chu kỳ đồng bộ thực tế, hàng đợi nền và kiểm định xuất bản.",
        category_label="Vận hành & Tin cậy",
        default_size="third",
        allowed_sizes=("third", "half", "full"),
        required_all_permissions=(),
        required_any_permissions=("sources:view", "jobs:view"),
    ),
    _WidgetDefinition(
        widget_id="inventory_operations",
        title="Sổ kho, tồn thấp & hàng chuyển kho",
        description="Theo dõi tồn khả dụng theo đơn vị, hàng đang chuyển giữa các kho, sản phẩm dưới ngưỡng và phiếu kiểm kê.",
        category_label="Vận hành & Tin cậy",
        default_size="full",
        allowed_sizes=("half", "wide", "full"),
        required_all_permissions=("inventory:view",),
    ),
    _WidgetDefinition(
        widget_id="customer_analytics",
        title="Khách hàng, mua lặp lại & độ phủ định danh",
        description="Đối chiếu tỷ trọng đơn khách lẻ không định danh với đơn có mã khách hàng, tỷ lệ quay lại và các nhóm sức mua.",
        category_label="Phân tích & Mục tiêu",
        default_size="full",
        allowed_sizes=("half", "wide", "full"),
        required_all_permissions=("customers:view",),
    ),
    _WidgetDefinition(
        widget_id="marketing_campaigns",
        title="Chiến dịch khuyến mãi & mã ưu đãi",
        description="Theo dõi chiến dịch đang chạy, tỷ lệ đơn áp dụng mã ưu đãi, chiết khấu đã cấp và đóng góp biên lợi nhuận gộp.",
        category_label="Phân tích & Mục tiêu",
        default_size="full",
        allowed_sizes=("half", "wide", "full"),
        required_all_permissions=("marketing:view",),
    ),
    _WidgetDefinition(
        widget_id="product_recommendations",
        title="Gợi ý mua kèm & sản phẩm bổ trợ",
        description="Theo dõi cặp mặt hàng thường mua cùng nhau, gợi ý nâng cấp cùng danh mục và kết quả kiểm định tách mốc thời gian (chưa mua/bán tự động).",
        category_label="AI & Hỗ trợ quyết định",
        default_size="full",
        allowed_sizes=("half", "wide", "full"),
        required_all_permissions=("recommender:view",),
    ),
    _WidgetDefinition(
        widget_id="assistant_workspace",
        title="Trợ lý phân tích & dẫn chứng",
        description="Đặt câu hỏi trực tiếp từ bộ lọc tổng quan đang chọn kèm dẫn chứng chỉ số, phiên chụp và lịch sử hội thoại cá nhân.",
        category_label="AI & Hỗ trợ quyết định",
        default_size="full",
        allowed_sizes=("half", "full"),
        required_all_permissions=("assistant:use",),
    ),
)

_WIDGET_BY_ID: dict[DashboardWidgetId, _WidgetDefinition] = {
    w.widget_id: w for w in _WIDGET_REGISTRY
}

_PRESET_DEFINITIONS: tuple[
    tuple[
        DashboardPresetCode,
        str,
        str,
        tuple[UserRole, ...],
        tuple[tuple[DashboardWidgetId, DashboardWidgetSize, bool], ...],
    ],
    ...,
] = (
    (
        "preset_executive_default",
        "Bố cục Điều hành chuẩn",
        "Bàn điều hành trung tâm đầy đủ theo thứ tự ưu tiên chỉ số, xu hướng, chi nhánh, mục tiêu và vận hành.",
        ("admin", "manager", "analyst", "viewer"),
        (
            ("kpi_summary_strip", "full", True),
            ("revenue_trend_chart", "wide", True),
            ("top_products_table", "narrow", True),
            ("branch_performance", "full", True),
            ("target_progress", "half", True),
            ("variance_drivers", "half", True),
            ("category_breakdown", "narrow", True),
            ("priority_recommendations", "wide", True),
            ("anomaly_summary", "full", True),
            ("forecast_summary", "third", True),
            ("data_quality_summary", "third", True),
            ("source_sync_status", "third", True),
            ("inventory_operations", "full", True),
            ("customer_analytics", "full", True),
            ("marketing_campaigns", "full", True),
            ("product_recommendations", "full", True),
            ("assistant_workspace", "full", True),
        ),
    ),
    (
        "preset_store_operations",
        "Biến thể Quản lý Chi nhánh & Vận hành",
        "Đưa hiệu suất chi nhánh, việc cần ưu tiên và tiến độ mục tiêu lên đầu màn hình điều hành.",
        ("manager", "admin"),
        (
            ("kpi_summary_strip", "full", True),
            ("branch_performance", "full", True),
            ("priority_recommendations", "wide", True),
            ("anomaly_summary", "half", True),
            ("target_progress", "narrow", False),  # normalized to allowed size below
            ("revenue_trend_chart", "wide", True),
            ("top_products_table", "narrow", True),
            ("variance_drivers", "half", True),
            ("category_breakdown", "half", True),
            ("forecast_summary", "third", True),
            ("data_quality_summary", "third", True),
            ("source_sync_status", "third", True),
            ("inventory_operations", "full", True),
            ("customer_analytics", "full", True),
            ("marketing_campaigns", "full", True),
            ("product_recommendations", "full", True),
            ("assistant_workspace", "full", True),
        ),
    ),
    (
        "preset_analyst_deep",
        "Biến thể Phân tích Chuyên sâu & Chất lượng",
        "Tập trung vào biểu đồ xu hướng, cầu nối biến động kỳ, cơ cấu ngành hàng và chất lượng dữ liệu.",
        ("analyst", "admin"),
        (
            ("kpi_summary_strip", "full", True),
            ("revenue_trend_chart", "wide", True),
            ("top_products_table", "narrow", True),
            ("anomaly_summary", "half", True),
            ("variance_drivers", "half", True),
            ("category_breakdown", "half", True),
            ("data_quality_summary", "third", True),
            ("forecast_summary", "third", True),
            ("source_sync_status", "third", True),
            ("inventory_operations", "full", True),
            ("customer_analytics", "full", True),
            ("marketing_campaigns", "full", True),
            ("product_recommendations", "full", True),
            ("assistant_workspace", "full", True),
            ("branch_performance", "full", True),
            ("target_progress", "half", True),
            ("priority_recommendations", "half", True),
        ),
    ),
    (
        "preset_viewer_compact",
        "Biến thể Theo dõi Tinh gọn",
        "Giao diện gọn nhẹ ưu tiên các chỉ số cốt lõi, xu hướng doanh thu và top mặt hàng chủ lực.",
        ("viewer",),
        (
            ("kpi_summary_strip", "full", True),
            ("revenue_trend_chart", "wide", True),
            ("top_products_table", "narrow", True),
            ("category_breakdown", "narrow", True),
            ("priority_recommendations", "wide", True),
            ("anomaly_summary", "full", True),
            ("branch_performance", "full", False),
            ("target_progress", "half", False),
            ("variance_drivers", "half", False),
            ("forecast_summary", "full", True),
            ("data_quality_summary", "third", False),
            ("source_sync_status", "third", False),
            ("inventory_operations", "full", False),
            ("customer_analytics", "full", False),
            ("marketing_campaigns", "full", False),
            ("product_recommendations", "full", False),
            ("assistant_workspace", "full", False),
        ),
    ),
)

_SENSITIVE_KEY_SUBSTRINGS = (
    "password",
    "secret",
    "token",
    "cookie",
    "session",
    "api_key",
    "authorization",
    "dsn",
)


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _gen_id(prefix: str) -> str:
    return f"{prefix}_{secrets.token_hex(10)}"


def is_widget_permitted_for_user(
    widget_id: DashboardWidgetId,
    current_user: AuthUserPublic,
    scope: UserLocationScope | None = None,
) -> bool:
    defn = _WIDGET_BY_ID.get(widget_id)
    if defn is None:
        return False
    perms = set(current_user.permissions)
    if any(req not in perms for req in defn.required_all_permissions):
        return False
    if defn.required_any_permissions and not any(
        req in perms for req in defn.required_any_permissions
    ):
        return False
    if defn.requires_all_locations_scope and scope is not None:
        if scope.enforced and not scope.has_all_access:
            return False
    return True


def build_permitted_widget_catalog(
    current_user: AuthUserPublic,
    scope: UserLocationScope | None = None,
) -> list[DashboardWidgetCatalogItem]:
    items: list[DashboardWidgetCatalogItem] = []
    for defn in _WIDGET_REGISTRY:
        if not is_widget_permitted_for_user(defn.widget_id, current_user, scope):
            continue
        items.append(
            DashboardWidgetCatalogItem(
                widget_id=defn.widget_id,
                title=defn.title,
                description=defn.description,
                category_label=defn.category_label,
                default_size=defn.default_size,
                allowed_sizes=list(defn.allowed_sizes),
                col_span_by_size={
                    sz: WIDGET_SIZE_COL_SPANS[sz] for sz in defn.allowed_sizes
                },
            )
        )
    return items


def _normalize_size_for_widget(
    widget_id: DashboardWidgetId,
    requested_size: DashboardWidgetSize,
) -> DashboardWidgetSize:
    defn = _WIDGET_BY_ID[widget_id]
    if requested_size in defn.allowed_sizes:
        return requested_size
    return defn.default_size


def filter_and_complete_widgets_for_user(
    raw_widgets: list[DashboardWidgetPlacement],
    *,
    current_user: AuthUserPublic,
    scope: UserLocationScope | None = None,
    strict_reject_unauthorized: bool = False,
) -> list[DashboardWidgetPlacement]:
    """Filter out unauthorized widgets (or reject when strict on write) and append missing permitted widgets."""
    seen: set[DashboardWidgetId] = set()
    result: list[DashboardWidgetPlacement] = []

    for item in raw_widgets:
        if item.widget_id not in VALID_DASHBOARD_WIDGET_IDS:
            if strict_reject_unauthorized:
                raise InvalidDashboardConfigError(
                    f"Thành phần hiển thị '{item.widget_id}' không thuộc danh mục hợp lệ."
                )
            continue
        if not is_widget_permitted_for_user(item.widget_id, current_user, scope):
            if strict_reject_unauthorized:
                raise DashboardAccessDeniedError(
                    f"Tài khoản hiện tại không có quyền cấu hình thành phần '{item.widget_id}'."
                )
            continue
        if item.widget_id in seen:
            if strict_reject_unauthorized:
                raise InvalidDashboardConfigError(
                    f"Thành phần '{item.widget_id}' bị lặp lại trong cùng bố cục."
                )
            continue
        seen.add(item.widget_id)
        if strict_reject_unauthorized:
            defn = _WIDGET_BY_ID[item.widget_id]
            if item.size not in defn.allowed_sizes:
                raise InvalidDashboardConfigError(
                    f"Kích thước '{item.size}' không được hỗ trợ cho thành phần '{defn.title}'."
                )
        norm_size = _normalize_size_for_widget(item.widget_id, item.size)
        result.append(
            DashboardWidgetPlacement(
                widget_id=item.widget_id,
                visible=bool(item.visible),
                size=norm_size,
            )
        )

    # Append any permitted widgets not yet present (default hidden if user saved custom list, else default)
    append_visible = len(result) == 0
    for defn in _WIDGET_REGISTRY:
        if defn.widget_id in seen:
            continue
        if not is_widget_permitted_for_user(defn.widget_id, current_user, scope):
            continue
        seen.add(defn.widget_id)
        result.append(
            DashboardWidgetPlacement(
                widget_id=defn.widget_id,
                visible=append_visible,
                size=defn.default_size,
            )
        )

    if not any(w.visible for w in result) and result:
        if strict_reject_unauthorized:
            raise InvalidDashboardConfigError(
                "Bố cục cần bật hiển thị ít nhất 1 thành phần dữ liệu."
            )
        result[0] = DashboardWidgetPlacement(
            widget_id=result[0].widget_id,
            visible=True,
            size=result[0].size,
        )
    return result


def build_role_presets_for_user(
    current_user: AuthUserPublic,
    scope: UserLocationScope | None = None,
) -> list[DashboardRolePresetItem]:
    default_loc = (
        sorted(scope.allowed_location_public_ids)[0]
        if scope is not None
        and scope.enforced
        and not scope.has_all_access
        and len(scope.allowed_location_public_ids) == 1
        else None
    )
    presets: list[DashboardRolePresetItem] = []
    for code, name, desc, roles, spec in _PRESET_DEFINITIONS:
        raw_placements: list[DashboardWidgetPlacement] = []
        for wid, sz, vis in spec:
            if code == "preset_store_operations" and wid == "target_progress":
                raw_placements.append(
                    DashboardWidgetPlacement(widget_id=wid, size="half", visible=True)
                )
            elif code == "preset_store_operations" and wid == "priority_recommendations":
                raw_placements.append(
                    DashboardWidgetPlacement(widget_id=wid, size="half", visible=True)
                )
            else:
                raw_placements.append(
                    DashboardWidgetPlacement(
                        widget_id=wid,
                        size=_normalize_size_for_widget(wid, sz),
                        visible=vis,
                    )
                )
        filtered = filter_and_complete_widgets_for_user(
            raw_placements,
            current_user=current_user,
            scope=scope,
            strict_reject_unauthorized=False,
        )
        default_compare = (
            "previous_period"
            if code in ("preset_store_operations", "preset_analyst_deep")
            else "none"
        )
        presets.append(
            DashboardRolePresetItem(
                preset_code=code,
                preset_name=name,
                description=desc,
                recommended_roles=list(roles),
                widgets=filtered,
                default_filters=DashboardSavedFilterState(
                    location_id=default_loc,
                    compare_mode=default_compare,
                ),
            )
        )
    return presets


def build_dashboard_cache_key(
    *,
    user: AuthUserPublic,
    scope: UserLocationScope,
    source_namespace: str,
    active_layout_code: str,
    layout_version: int = 1,
    filters: DashboardSavedFilterState | None = None,
) -> str:
    """Compute a deterministic cache key scoped strictly to user, role, permissions, location scope, and layout."""
    canonical = {
        "uid": user.id,
        "role": user.role,
        "perms": sorted(user.permissions),
        "loc_enforced": scope.enforced,
        "loc_all": scope.has_all_access,
        "loc_ids": sorted(scope.allowed_location_public_ids),
        "ns": source_namespace,
        "layout": active_layout_code,
        "ver": layout_version,
        "filters": filters.model_dump(mode="json") if filters else {},
    }
    encoded = json.dumps(canonical, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return f"dck_{hashlib.sha256(encoded).hexdigest()[:24]}"


def _sanitize_filters_for_scope(
    filters: DashboardSavedFilterState,
    *,
    scope: UserLocationScope,
    strict_on_write: bool,
) -> DashboardSavedFilterState:
    if not scope.enforced or scope.has_all_access:
        return filters

    allowed_locs = set(scope.allowed_location_public_ids)
    allowed_chans = set(scope.allowed_sales_channels or ())

    loc_id = filters.location_id
    if loc_id:
        if loc_id not in allowed_locs:
            if strict_on_write:
                raise LocationAccessDeniedError(
                    "Đơn vị lọc đã chọn nằm ngoài phạm vi chi nhánh được phân quyền."
                )
            loc_id = sorted(allowed_locs)[0] if len(allowed_locs) == 1 else None
    elif strict_on_write and len(allowed_locs) == 1:
        loc_id = sorted(allowed_locs)[0]

    chan = filters.channel
    if chan and chan not in allowed_chans:
        if strict_on_write:
            raise LocationAccessDeniedError(
                "Kênh bán hàng đã chọn không thuộc phạm vi chi nhánh được phân quyền."
            )
        chan = None

    return DashboardSavedFilterState(
        start_date=filters.start_date,
        end_date=filters.end_date,
        category=filters.category,
        product_id=filters.product_id,
        channel=chan,
        location_id=loc_id,
        grain=filters.grain,
        compare_mode=filters.compare_mode,
    )


def _parse_widgets_json(raw_json: str) -> list[DashboardWidgetPlacement]:
    try:
        parsed = json.loads(raw_json)
        if not isinstance(parsed, list):
            return []
        out: list[DashboardWidgetPlacement] = []
        for item in parsed:
            if isinstance(item, dict):
                try:
                    out.append(DashboardWidgetPlacement.model_validate(item))
                except Exception:
                    continue
        return out
    except Exception:
        return []


def _parse_filters_json(raw_json: str) -> DashboardSavedFilterState:
    try:
        parsed = json.loads(raw_json)
        if isinstance(parsed, dict):
            return DashboardSavedFilterState.model_validate(parsed)
    except Exception:
        pass
    return DashboardSavedFilterState()


def _parse_roles_json(raw_json: str) -> list[UserRole]:
    try:
        parsed = json.loads(raw_json)
        if isinstance(parsed, list):
            return [r for r in parsed if r in VALID_USER_ROLES]  # type: ignore[misc]
    except Exception:
        pass
    return []


def _parse_uids_json(raw_json: str) -> list[int]:
    try:
        parsed = json.loads(raw_json)
        if isinstance(parsed, list):
            return [int(x) for x in parsed if isinstance(x, int) and x > 0]
    except Exception:
        pass
    return []


def _validate_share_acl_request(
    *,
    current_user: AuthUserPublic,
    share_mode: DashboardShareMode,
    shared_roles: list[UserRole],
    shared_user_ids: list[int],
    session: Session,
) -> tuple[list[UserRole], list[int]]:
    if share_mode == "PRIVATE":
        return [], []
    if "dashboard:share" not in current_user.permissions:
        raise DashboardAccessDeniedError(
            "Chỉ quản trị viên hoặc quản lý mới được chia sẻ bố cục và bản chụp cho thành viên khác."
        )
    if share_mode == "ROLES":
        if not shared_roles:
            raise InvalidDashboardConfigError(
                "Vui lòng chọn ít nhất 1 vai trò khi bật chế độ chia sẻ theo vai trò."
            )
        return shared_roles, []
    if not shared_user_ids:
        raise InvalidDashboardConfigError(
            "Vui lòng chọn ít nhất 1 tài khoản nhận khi bật chế độ chia sẻ theo người dùng."
        )
    active_ids = set(
        session.scalars(
            select(AuthUser.id).where(
                AuthUser.id.in_(shared_user_ids),
                AuthUser.is_active.is_(True),
            )
        ).all()
    )
    valid_ids = [uid for uid in shared_user_ids if uid in active_ids]
    if not valid_ids:
        raise InvalidDashboardConfigError(
            "Không tìm thấy tài khoản nhận hợp lệ đang hoạt động."
        )
    return [], valid_ids


def _can_user_read_acl_object(
    *,
    owner_user_id: int,
    share_mode: str,
    shared_roles: list[UserRole],
    shared_user_ids: list[int],
    object_location_id: str | None,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
    require_explicit_location_for_scoped: bool,
) -> bool:
    is_acl_allowed = False
    if owner_user_id == current_user.id:
        is_acl_allowed = True
    elif share_mode == "ROLES" and current_user.role in shared_roles:
        is_acl_allowed = True
    elif share_mode == "USERS" and current_user.id in shared_user_ids:
        is_acl_allowed = True

    if not is_acl_allowed:
        return False

    if scope.enforced and not scope.has_all_access:
        if not scope.allowed_location_public_ids:
            return False
        if object_location_id:
            if object_location_id not in scope.allowed_location_public_ids:
                return False
        elif require_explicit_location_for_scoped:
            return False
    return True


def _layout_to_item(
    row: DashboardLayout,
    *,
    owner_username: str | None,
    version_rows: list[tuple[DashboardLayoutVersion, str | None]],
    current_user: AuthUserPublic,
    scope: UserLocationScope,
) -> DashboardLayoutItem:
    raw_widgets = _parse_widgets_json(row.widgets_json)
    safe_widgets = filter_and_complete_widgets_for_user(
        raw_widgets,
        current_user=current_user,
        scope=scope,
        strict_reject_unauthorized=False,
    )
    safe_filters = _sanitize_filters_for_scope(
        _parse_filters_json(row.filters_json),
        scope=scope,
        strict_on_write=False,
    )
    is_owner = row.owner_user_id == current_user.id
    can_edit = is_owner or current_user.role == "admin"

    versions: list[DashboardLayoutVersionItem] = []
    for vrow, v_uname in version_rows:
        v_widgets = filter_and_complete_widgets_for_user(
            _parse_widgets_json(vrow.widgets_json),
            current_user=current_user,
            scope=scope,
            strict_reject_unauthorized=False,
        )
        v_filters = _sanitize_filters_for_scope(
            _parse_filters_json(vrow.filters_json),
            scope=scope,
            strict_on_write=False,
        )
        versions.append(
            DashboardLayoutVersionItem(
                version_id=vrow.public_id,
                version_number=vrow.version_number,
                widgets=v_widgets,
                filters=v_filters,
                change_note=vrow.change_note,
                created_by_username=v_uname,
                created_at=vrow.created_at,
            )
        )

    return DashboardLayoutItem(
        layout_id=row.public_id,
        layout_name=row.layout_name,
        description=row.description,
        owner_user_id=row.owner_user_id,
        owner_username=owner_username,
        is_owner=is_owner,
        can_edit=can_edit,
        target_role=row.target_role if row.target_role in VALID_USER_ROLES else None,  # type: ignore[arg-type]
        location_id=row.location_id,
        share_mode=row.share_mode if row.share_mode in ("PRIVATE", "ROLES", "USERS") else "PRIVATE",  # type: ignore[arg-type]
        shared_roles=_parse_roles_json(row.shared_roles_json),
        shared_user_ids=_parse_uids_json(row.shared_user_ids_json),
        status="ARCHIVED" if row.status == "ARCHIVED" else "ACTIVE",
        current_version=row.current_version,
        widgets=safe_widgets,
        filters=safe_filters,
        versions=versions,
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def _assert_no_sensitive_keys(obj: Any) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            kl = str(k).lower()
            if any(bad in kl for bad in _SENSITIVE_KEY_SUBSTRINGS):
                raise InvalidDashboardConfigError(
                    "Phát hiện trường dữ liệu nhạy cảm không được phép lưu trong bản chụp."
                )
            _assert_no_sensitive_keys(v)
    elif isinstance(obj, list):
        for item in obj:
            _assert_no_sensitive_keys(item)


def get_dashboard_workspace(
    session: Session | None,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> DashboardWorkspaceResponse:
    """Return personalized dashboard catalog, role presets, accessible layouts, snapshots, and scoped cache key."""
    profile = resolve_sales_source_profile(settings, None)
    if session is not None:
        scope = resolve_user_location_scope_from_session(
            session,
            current_user=current_user,
            source_namespace=profile.source_namespace,
        )
    else:
        scope = resolve_user_location_scope(
            settings,
            current_user=current_user,
            source_namespace=profile.source_namespace,
        )

    catalog = build_permitted_widget_catalog(current_user, scope)
    presets = build_role_presets_for_user(current_user, scope)
    preset_by_code = {p.preset_code: p for p in presets}
    default_preset = preset_by_code["preset_executive_default"]

    saved_layouts: list[DashboardLayoutItem] = []
    snapshots: list[DashboardSnapshotSummaryItem] = []
    shareable_users: list[DashboardShareRecipientOption] = []
    active_code = "preset_executive_default"
    active_version = 1
    effective_widgets = default_preset.widgets
    effective_filters = default_preset.default_filters

    if session is not None:
        pref = session.scalar(
            select(UserDashboardPreference).where(
                UserDashboardPreference.user_id == current_user.id,
                UserDashboardPreference.source_namespace == profile.source_namespace,
            )
        )
        if pref is not None and pref.active_layout_code:
            active_code = pref.active_layout_code

        layout_rows = session.execute(
            select(DashboardLayout, AuthUser.username)
            .outerjoin(AuthUser, DashboardLayout.owner_user_id == AuthUser.id)
            .where(
                DashboardLayout.source_namespace == profile.source_namespace,
                DashboardLayout.status == "ACTIVE",
            )
            .order_by(DashboardLayout.updated_at.desc(), DashboardLayout.id.desc())
        ).all()

        accessible_layouts: list[tuple[DashboardLayout, str | None]] = []
        for lrow, uname in layout_rows:
            if _can_user_read_acl_object(
                owner_user_id=lrow.owner_user_id,
                share_mode=lrow.share_mode,
                shared_roles=_parse_roles_json(lrow.shared_roles_json),
                shared_user_ids=_parse_uids_json(lrow.shared_user_ids_json),
                object_location_id=lrow.location_id,
                current_user=current_user,
                scope=scope,
                require_explicit_location_for_scoped=False,
            ):
                accessible_layouts.append((lrow, str(uname) if uname else None))

        layout_ids = [r[0].id for r in accessible_layouts]
        versions_by_lid: dict[int, list[tuple[DashboardLayoutVersion, str | None]]] = {}
        if layout_ids:
            vrows = session.execute(
                select(DashboardLayoutVersion, AuthUser.username)
                .outerjoin(AuthUser, DashboardLayoutVersion.created_by_user_id == AuthUser.id)
                .where(DashboardLayoutVersion.layout_id.in_(layout_ids))
                .order_by(DashboardLayoutVersion.version_number.desc())
            ).all()
            for vr, vu in vrows:
                versions_by_lid.setdefault(vr.layout_id, []).append(
                    (vr, str(vu) if vu else None)
                )

        for lrow, uname in accessible_layouts:
            saved_layouts.append(
                _layout_to_item(
                    lrow,
                    owner_username=uname,
                    version_rows=versions_by_lid.get(lrow.id, []),
                    current_user=current_user,
                    scope=scope,
                )
            )

        # Resolve active layout code against presets or accessible saved layouts
        saved_by_id = {item.layout_id: item for item in saved_layouts}
        if active_code in preset_by_code:
            chosen_preset = preset_by_code[active_code]  # type: ignore[index]
            effective_widgets = chosen_preset.widgets
            effective_filters = chosen_preset.default_filters
            active_version = 1
        elif active_code in saved_by_id:
            chosen_saved = saved_by_id[active_code]
            effective_widgets = chosen_saved.widgets
            effective_filters = chosen_saved.filters
            active_version = chosen_saved.current_version
        else:
            active_code = "preset_executive_default"
            effective_widgets = default_preset.widgets
            effective_filters = default_preset.default_filters
            active_version = 1

        snap_rows = session.execute(
            select(DashboardSnapshot, AuthUser.username)
            .outerjoin(AuthUser, DashboardSnapshot.owner_user_id == AuthUser.id)
            .where(DashboardSnapshot.source_namespace == profile.source_namespace)
            .order_by(DashboardSnapshot.created_at.desc(), DashboardSnapshot.id.desc())
            .limit(40)
        ).all()

        for srow, suname in snap_rows:
            s_roles = _parse_roles_json(srow.shared_roles_json)
            s_uids = _parse_uids_json(srow.shared_user_ids_json)
            if not _can_user_read_acl_object(
                owner_user_id=srow.owner_user_id,
                share_mode=srow.share_mode,
                shared_roles=s_roles,
                shared_user_ids=s_uids,
                object_location_id=srow.location_id,
                current_user=current_user,
                scope=scope,
                require_explicit_location_for_scoped=True,
            ):
                continue
            permitted_snap_widgets = [
                DashboardWidgetPlacement(
                    widget_id=w.widget_id,
                    visible=w.visible,
                    size=_normalize_size_for_widget(w.widget_id, w.size),
                )
                for w in _parse_widgets_json(srow.widgets_json)
                if w.visible and is_widget_permitted_for_user(w.widget_id, current_user, scope)
            ]
            if not permitted_snap_widgets:
                continue
            is_snap_owner = srow.owner_user_id == current_user.id
            snapshots.append(
                DashboardSnapshotSummaryItem(
                    snapshot_id=srow.public_id,
                    snapshot_title=srow.snapshot_title,
                    note=srow.note,
                    owner_user_id=srow.owner_user_id,
                    owner_username=str(suname) if suname else None,
                    is_owner=is_snap_owner,
                    can_manage_acl=(is_snap_owner and "dashboard:share" in current_user.permissions)
                    or current_user.role == "admin",
                    location_id=srow.location_id,
                    gold_snapshot_id=srow.gold_snapshot_id,
                    metric_registry_version=srow.metric_registry_version,
                    share_mode=srow.share_mode if srow.share_mode in ("PRIVATE", "ROLES", "USERS") else "PRIVATE",  # type: ignore[arg-type]
                    shared_roles=s_roles,
                    shared_user_ids=s_uids,
                    widget_count=len(permitted_snap_widgets),
                    widgets=permitted_snap_widgets,
                    filters=_sanitize_filters_for_scope(
                        _parse_filters_json(srow.filters_json),
                        scope=scope,
                        strict_on_write=False,
                    ),
                    created_at=srow.created_at,
                    updated_at=srow.updated_at,
                )
            )

        if "dashboard:share" in current_user.permissions:
            from app.modules.tenant.context import (
                DEFAULT_TENANT_CODE,
                resolve_execution_tenant_context,
                tenant_tables_exist,
            )
            from app.modules.tenant.models import TenantMembership

            share_tenant_ctx = resolve_execution_tenant_context(
                session,
                settings=settings,
                current_user=current_user,
            )
            u_stmt = select(AuthUser).where(
                AuthUser.is_active.is_(True),
                AuthUser.id != current_user.id,
            )
            if share_tenant_ctx is not None and tenant_tables_exist(session):
                active_t_uids = set(
                    session.scalars(
                        select(TenantMembership.user_id).where(
                            TenantMembership.tenant_id == share_tenant_ctx.tenant_db_id,
                            TenantMembership.is_active.is_(True),
                        )
                    )
                )
                if share_tenant_ctx.tenant_code != DEFAULT_TENANT_CODE:
                    if active_t_uids:
                        u_stmt = u_stmt.where(AuthUser.id.in_(active_t_uids))
                    else:
                        u_stmt = u_stmt.where(AuthUser.id == -1)
                else:
                    other_t_uids = set(
                        session.scalars(
                            select(TenantMembership.user_id).where(
                                TenantMembership.tenant_id != share_tenant_ctx.tenant_db_id,
                                TenantMembership.is_active.is_(True),
                            )
                        )
                    )
                    excluded_uids = other_t_uids - active_t_uids
                    if excluded_uids:
                        u_stmt = u_stmt.where(~AuthUser.id.in_(excluded_uids))

            urows = session.scalars(
                u_stmt.order_by(AuthUser.username.asc()).limit(100)
            ).all()
            for u in urows:
                if u.role in VALID_USER_ROLES:
                    shareable_users.append(
                        DashboardShareRecipientOption(
                            user_id=int(u.id),
                            username=u.username,
                            display_name=u.display_name,
                            role=u.role,  # type: ignore[arg-type]
                        )
                    )

    cache_key = build_dashboard_cache_key(
        user=current_user,
        scope=scope,
        source_namespace=profile.source_namespace,
        active_layout_code=active_code,
        layout_version=active_version,
        filters=effective_filters,
    )
    return DashboardWorkspaceResponse(
        source_namespace=profile.source_namespace,
        scope_cache_key=cache_key,
        active_layout_code=active_code,
        can_share="dashboard:share" in current_user.permissions,
        effective_widgets=effective_widgets,
        effective_filters=effective_filters,
        widget_catalog=catalog,
        role_presets=presets,
        saved_layouts=saved_layouts,
        snapshots=snapshots,
        shareable_users=shareable_users,
    )


def _upsert_user_preference(
    session: Session,
    *,
    user_id: int,
    source_namespace: str,
    active_layout_code: str,
) -> None:
    row = session.scalar(
        select(UserDashboardPreference)
        .where(
            UserDashboardPreference.user_id == user_id,
            UserDashboardPreference.source_namespace == source_namespace,
        )
        .with_for_update()
    )
    if row is None:
        session.add(
            UserDashboardPreference(
                user_id=user_id,
                source_namespace=source_namespace,
                active_layout_code=active_layout_code,
                updated_at=_utc_now(),
            )
        )
    else:
        row.active_layout_code = active_layout_code
        row.updated_at = _utc_now()


def update_dashboard_preference(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: UpdateDashboardPreferenceRequest,
) -> DashboardPreferencePublic:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    code = payload.active_layout_code

    if code in VALID_DASHBOARD_PRESET_CODES:
        _upsert_user_preference(
            session,
            user_id=current_user.id,
            source_namespace=profile.source_namespace,
            active_layout_code=code,
        )
        session.commit()
        ws = get_dashboard_workspace(session, settings=settings, current_user=current_user)
        return DashboardPreferencePublic(
            source_namespace=ws.source_namespace,
            active_layout_code=ws.active_layout_code,
            scope_cache_key=ws.scope_cache_key,
            effective_widgets=ws.effective_widgets,
            effective_filters=ws.effective_filters,
        )

    lrow = session.scalar(
        select(DashboardLayout).where(
            DashboardLayout.source_namespace == profile.source_namespace,
            DashboardLayout.public_id == code,
            DashboardLayout.status == "ACTIVE",
        )
    )
    if lrow is None:
        raise DashboardLayoutNotFoundError()
    if not _can_user_read_acl_object(
        owner_user_id=lrow.owner_user_id,
        share_mode=lrow.share_mode,
        shared_roles=_parse_roles_json(lrow.shared_roles_json),
        shared_user_ids=_parse_uids_json(lrow.shared_user_ids_json),
        object_location_id=lrow.location_id,
        current_user=current_user,
        scope=scope,
        require_explicit_location_for_scoped=False,
    ):
        raise DashboardAccessDeniedError()

    _upsert_user_preference(
        session,
        user_id=current_user.id,
        source_namespace=profile.source_namespace,
        active_layout_code=code,
    )
    session.commit()
    ws = get_dashboard_workspace(session, settings=settings, current_user=current_user)
    return DashboardPreferencePublic(
        source_namespace=ws.source_namespace,
        active_layout_code=ws.active_layout_code,
        scope_cache_key=ws.scope_cache_key,
        effective_widgets=ws.effective_widgets,
        effective_filters=ws.effective_filters,
    )


def reset_dashboard_preference(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
) -> DashboardWorkspaceResponse:
    profile = resolve_sales_source_profile(settings, None)
    _upsert_user_preference(
        session,
        user_id=current_user.id,
        source_namespace=profile.source_namespace,
        active_layout_code="preset_executive_default",
    )
    session.commit()
    return get_dashboard_workspace(session, settings=settings, current_user=current_user)


def _validate_location_exists_if_set(
    session: Session,
    *,
    source_namespace: str,
    location_id: str | None,
) -> None:
    if not location_id:
        return
    loc = session.scalar(
        select(OrgLocation.id).where(
            OrgLocation.source_namespace == source_namespace,
            OrgLocation.public_id == location_id,
        )
    )
    if loc is None:
        raise InvalidDashboardConfigError(
            "Không tìm thấy đơn vị/chi nhánh đã chọn trong không gian dữ liệu hiện tại."
        )


def create_dashboard_layout(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateDashboardLayoutRequest,
) -> DashboardLayoutItem:
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access and not scope.allowed_location_public_ids:
        raise LocationAccessDeniedError()

    norm_widgets = filter_and_complete_widgets_for_user(
        payload.widgets,
        current_user=current_user,
        scope=scope,
        strict_reject_unauthorized=True,
    )
    norm_filters = _sanitize_filters_for_scope(
        payload.filters,
        scope=scope,
        strict_on_write=True,
    )
    _validate_location_exists_if_set(
        session,
        source_namespace=profile.source_namespace,
        location_id=norm_filters.location_id,
    )
    s_roles, s_uids = _validate_share_acl_request(
        current_user=current_user,
        share_mode=payload.share_mode,
        shared_roles=payload.shared_roles,
        shared_user_ids=payload.shared_user_ids,
        session=session,
    )

    now = _utc_now()
    widgets_serialized = json.dumps(
        [w.model_dump(mode="json") for w in norm_widgets],
        ensure_ascii=False,
    )
    filters_serialized = norm_filters.model_dump_json()

    row = DashboardLayout(
        public_id=_gen_id("dlay"),
        source_namespace=profile.source_namespace,
        owner_user_id=current_user.id,
        layout_name=payload.layout_name,
        description=payload.description,
        target_role=payload.target_role,
        location_id=norm_filters.location_id,
        widgets_json=widgets_serialized,
        filters_json=filters_serialized,
        share_mode=payload.share_mode,
        shared_roles_json=json.dumps(s_roles),
        shared_user_ids_json=json.dumps(s_uids),
        status="ACTIVE",
        current_version=1,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    try:
        session.flush()
    except IntegrityError as exc:
        session.rollback()
        raise DashboardLayoutConflictError(
            f"Bố cục '{payload.layout_name}' đã tồn tại trong tài khoản của bạn."
        ) from exc

    v1 = DashboardLayoutVersion(
        public_id=_gen_id("dlav"),
        layout_id=row.id,
        version_number=1,
        widgets_json=widgets_serialized,
        filters_json=filters_serialized,
        change_note=payload.change_note or "Khởi tạo bố cục tổng quan (phiên bản 1).",
        created_by_user_id=current_user.id,
        created_at=now,
    )
    session.add(v1)

    if payload.set_active:
        _upsert_user_preference(
            session,
            user_id=current_user.id,
            source_namespace=profile.source_namespace,
            active_layout_code=row.public_id,
        )

    session.commit()
    session.refresh(row)
    session.refresh(v1)
    return _layout_to_item(
        row,
        owner_username=current_user.username,
        version_rows=[(v1, current_user.username)],
        current_user=current_user,
        scope=scope,
    )


def update_dashboard_layout(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    layout_public_id: str,
    payload: UpdateDashboardLayoutRequest,
) -> DashboardLayoutItem:
    profile = resolve_sales_source_profile(settings, None)
    row = session.scalar(
        select(DashboardLayout)
        .where(
            DashboardLayout.source_namespace == profile.source_namespace,
            DashboardLayout.public_id == layout_public_id,
        )
        .with_for_update()
    )
    if row is None:
        raise DashboardLayoutNotFoundError()
    if row.owner_user_id != current_user.id and current_user.role != "admin":
        raise DashboardAccessDeniedError(
            "Chỉ chủ sở hữu hoặc quản trị viên mới được chỉnh sửa bố cục này."
        )

    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )

    next_widgets = (
        filter_and_complete_widgets_for_user(
            payload.widgets,
            current_user=current_user,
            scope=scope,
            strict_reject_unauthorized=True,
        )
        if payload.widgets is not None
        else filter_and_complete_widgets_for_user(
            _parse_widgets_json(row.widgets_json),
            current_user=current_user,
            scope=scope,
            strict_reject_unauthorized=False,
        )
    )
    next_filters = (
        _sanitize_filters_for_scope(payload.filters, scope=scope, strict_on_write=True)
        if payload.filters is not None
        else _sanitize_filters_for_scope(
            _parse_filters_json(row.filters_json),
            scope=scope,
            strict_on_write=False,
        )
    )
    _validate_location_exists_if_set(
        session,
        source_namespace=profile.source_namespace,
        location_id=next_filters.location_id,
    )

    next_share_mode: DashboardShareMode = (
        payload.share_mode
        if payload.share_mode is not None
        else (
            row.share_mode  # type: ignore[assignment]
            if row.share_mode in ("PRIVATE", "ROLES", "USERS")
            else "PRIVATE"
        )
    )
    cand_roles = (
        payload.shared_roles
        if payload.shared_roles is not None
        else _parse_roles_json(row.shared_roles_json)
    )
    cand_uids = (
        payload.shared_user_ids
        if payload.shared_user_ids is not None
        else _parse_uids_json(row.shared_user_ids_json)
    )
    s_roles, s_uids = _validate_share_acl_request(
        current_user=current_user,
        share_mode=next_share_mode,
        shared_roles=cand_roles,
        shared_user_ids=cand_uids,
        session=session,
    )

    if payload.layout_name is not None:
        row.layout_name = payload.layout_name
    if payload.description is not None:
        row.description = payload.description or None
    if payload.target_role is not None:
        row.target_role = payload.target_role
    if payload.status is not None:
        row.status = payload.status

    now = _utc_now()
    next_ver_num = int(row.current_version) + 1
    widgets_serialized = json.dumps(
        [w.model_dump(mode="json") for w in next_widgets],
        ensure_ascii=False,
    )
    filters_serialized = next_filters.model_dump_json()

    row.location_id = next_filters.location_id
    row.widgets_json = widgets_serialized
    row.filters_json = filters_serialized
    row.share_mode = next_share_mode
    row.shared_roles_json = json.dumps(s_roles)
    row.shared_user_ids_json = json.dumps(s_uids)
    row.current_version = next_ver_num
    row.updated_at = now

    ver = DashboardLayoutVersion(
        public_id=_gen_id("dlav"),
        layout_id=row.id,
        version_number=next_ver_num,
        widgets_json=widgets_serialized,
        filters_json=filters_serialized,
        change_note=payload.change_note or f"Cập nhật bố cục sang phiên bản {next_ver_num}.",
        created_by_user_id=current_user.id,
        created_at=now,
    )
    session.add(ver)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise DashboardLayoutConflictError() from exc

    owner_uname = session.scalar(
        select(AuthUser.username).where(AuthUser.id == row.owner_user_id)
    )
    ver_rows = session.execute(
        select(DashboardLayoutVersion, AuthUser.username)
        .outerjoin(AuthUser, DashboardLayoutVersion.created_by_user_id == AuthUser.id)
        .where(DashboardLayoutVersion.layout_id == row.id)
        .order_by(DashboardLayoutVersion.version_number.desc())
    ).all()
    return _layout_to_item(
        row,
        owner_username=str(owner_uname) if owner_uname else None,
        version_rows=[(vr, str(vu) if vu else None) for vr, vu in ver_rows],
        current_user=current_user,
        scope=scope,
    )


def delete_dashboard_layout(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    layout_public_id: str,
) -> None:
    profile = resolve_sales_source_profile(settings, None)
    row = session.scalar(
        select(DashboardLayout)
        .where(
            DashboardLayout.source_namespace == profile.source_namespace,
            DashboardLayout.public_id == layout_public_id,
        )
        .with_for_update()
    )
    if row is None:
        raise DashboardLayoutNotFoundError()
    if row.owner_user_id != current_user.id and current_user.role != "admin":
        raise DashboardAccessDeniedError()

    session.execute(
        delete(UserDashboardPreference).where(
            UserDashboardPreference.source_namespace == profile.source_namespace,
            UserDashboardPreference.active_layout_code == row.public_id,
        )
    )
    session.delete(row)
    session.commit()


def _capture_sanitized_widget_data(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    scope: UserLocationScope,
    visible_widgets: list[DashboardWidgetPlacement],
    filters: DashboardSavedFilterState,
) -> tuple[dict[str, dict[str, Any]], str | None, str, str, bool]:
    """Build strictly sanitized, secret-free point-in-time summaries for permitted visible widgets."""
    profile = resolve_sales_source_profile(settings, None)
    visible_ids = {w.widget_id for w in visible_widgets if w.visible}
    captured: dict[str, dict[str, Any]] = {}
    gold_snapshot_id: str | None = None
    currency = "VND"
    data_classification = profile.data_classification
    is_demo = data_classification != "REAL_DATA"

    allowed_channels = resolve_sales_channels_for_scope(
        scope,
        settings=settings,
        source_namespace=profile.source_namespace,
        requested_channel=filters.channel,
        requested_location_id=filters.location_id,
    )

    repository = resolve_analytics_repository(settings)

    if "kpi_summary_strip" in visible_ids or "revenue_trend_chart" in visible_ids:
        mq = execute_metric_query(
            repository,
            MetricQueryRequest(
                metric_ids=[
                    "gross_revenue",
                    "returned_revenue",
                    "net_revenue",
                    "distinct_orders",
                    "units_sold",
                    "average_order_value",
                ],
                grain=filters.grain,
                compare_mode=filters.compare_mode,
                fill_missing_days=(filters.grain == "day"),
                filters=MetricQueryFilters(
                    start_date=filters.start_date,
                    end_date=filters.end_date,
                    category=filters.category,
                    product_id=filters.product_id,
                    channel=filters.channel,
                ),
            ),
            allowed_channels=allowed_channels,
        )
        gold_snapshot_id = mq.snapshot_id
        currency = mq.currency
        data_classification = mq.data_mode
        is_demo = mq.is_demo

        if "kpi_summary_strip" in visible_ids:
            rev_m = mq.metrics.get("gross_revenue")
            returned_m, net_m = mq.metrics.get("returned_revenue"), mq.metrics.get("net_revenue")
            ord_m = mq.metrics.get("distinct_orders")
            uni_m = mq.metrics.get("units_sold")
            aov_m = mq.metrics.get("average_order_value")
            captured["kpi_summary_strip"] = {
                "gross_revenue": rev_m.value if rev_m else 0,
                "returned_revenue": returned_m.value if returned_m else None,
                "net_revenue": net_m.value if net_m else None,
                "distinct_orders": ord_m.value if ord_m else 0,
                "units_sold": uni_m.value if uni_m else 0,
                "average_order_value": aov_m.value if aov_m else None,
                "revenue_pct_change": (
                    rev_m.comparison.pct_change
                    if rev_m and rev_m.comparison
                    else None
                ),
                "total_records": mq.total_records,
            }

        if "revenue_trend_chart" in visible_ids:
            recent_pts = mq.series[-14:]
            captured["revenue_trend_chart"] = {
                "grain": mq.grain,
                "points_count": len(mq.series),
                "recent_points": [
                    {
                        "bucket_label": pt.bucket_start.isoformat(),
                        "gross_revenue": pt.values.get("gross_revenue", 0),
                        "distinct_orders": pt.values.get("distinct_orders", 0),
                    }
                    for pt in recent_pts
                ],
            }

    if "top_products_table" in visible_ids or "category_breakdown" in visible_ids:
        ba = repository.get_business_analytics(
            start_date=filters.start_date,
            end_date=filters.end_date,
            category=filters.category,
            product_id=filters.product_id,
            channel=filters.channel,
            location_id=filters.location_id,
            allowed_channels=allowed_channels,
        )
        currency = ba.currency
        if "top_products_table" in visible_ids:
            captured["top_products_table"] = {
                "items": [
                    {
                        "product_id": p.product_id,
                        "product_name": p.product_name,
                        "category": p.category,
                        "units_sold": p.units_sold,
                        "revenue": p.revenue,
                    }
                    for p in ba.product_breakdown[:5]
                ]
            }
        if "category_breakdown" in visible_ids:
            captured["category_breakdown"] = {
                "total_revenue": ba.total_revenue,
                "items": [
                    {
                        "category": c.category,
                        "revenue": c.revenue,
                        "revenue_share_pct": c.share_percent,
                    }
                    for c in ba.category_breakdown[:8]
                ],
            }

    if "branch_performance" in visible_ids:
        bp = compute_branch_performance(
            session,
            settings=settings,
            current_user=current_user,
            start_date=filters.start_date,
            end_date=filters.end_date,
            location_id=filters.location_id,
        )
        captured["branch_performance"] = {
            "status": bp.status,
            "coverage_pct": bp.coverage_pct,
            "mapped_revenue": bp.mapped_revenue,
            "unmapped_revenue": bp.unmapped_revenue,
            "total_revenue": bp.total_revenue,
            "branches": [
                {
                    "location_name": b.location_name,
                    "location_code": b.location_code,
                    "revenue": b.revenue,
                    "share_pct": b.share_pct,
                }
                for b in bp.branches[:6]
            ],
        }

    if "target_progress" in visible_ids:
        tg = list_business_targets(
            session,
            settings=settings,
            current_user=current_user,
            location_id=filters.location_id,
            category=filters.category,
        )
        causal_snap: dict[str, Any] | None = None
        if "experiments:view" in set(current_user.permissions):
            try:
                from app.modules.experiments.service import get_causal_overview_summary

                c_ov = get_causal_overview_summary(
                    session,
                    settings=settings,
                    current_user=current_user,
                    location_id=filters.location_id,
                )
                causal_snap = {
                    "evaluated_studies_count": c_ov.evaluated_studies_count,
                    "latest_measured_title": c_ov.latest_measured_title,
                    "latest_study_design_label_vi": c_ov.latest_study_design_label_vi,
                    "latest_point_estimate": c_ov.latest_point_estimate,
                    "latest_ci_lower": c_ov.latest_ci_lower,
                    "latest_ci_upper": c_ov.latest_ci_upper,
                    "uses_forecast_band_as_effect_ci": False,
                }
            except Exception:
                causal_snap = None
        captured["target_progress"] = {
            "total_targets": len(tg.items),
            "items": [
                {
                    "title": t.title,
                    "target_revenue_vnd": t.target_revenue_vnd,
                    "actual_revenue_vnd": t.achieved_revenue_vnd,
                    "attainment_pct": t.attainment_pct,
                    "progress_status": t.pacing_status,
                }
                for t in tg.items[:4]
            ],
            "causal_measured_summary": causal_snap,
        }

    if "variance_drivers" in visible_ids:
        eff_cmp = (
            "previous_period" if filters.compare_mode == "none" else filters.compare_mode
        )
        da = query_deep_analytics(
            settings,
            current_user=current_user,
            start_date=filters.start_date,
            end_date=filters.end_date,
            category=filters.category,
            product_id=filters.product_id,
            channel=filters.channel,
            location_id=filters.location_id,
            grain=filters.grain,
            compare_mode=eff_cmp,
        )
        vd = da.variance_decomposition
        captured["variance_drivers"] = {
            "status": vd.status if vd else "NOT_REQUESTED",
            "delta_revenue_vnd": vd.total_delta_vnd if vd else None,
            "volume_effect_vnd": vd.volume_effect_vnd if vd else None,
            "price_effect_vnd": vd.price_effect_vnd if vd else None,
            "new_items_effect_vnd": vd.new_items_effect_vnd if vd else None,
            "dropped_items_effect_vnd": vd.dropped_items_effect_vnd if vd else None,
        }

    if "forecast_summary" in visible_ids:
        active_sub_dims = sum(
            1
            for val in (filters.location_id, filters.product_id, filters.category)
            if val and str(val).strip()
        )
        can_use_date_channel_grain = (
            filters.grain == "day"
            and not filters.start_date
            and not filters.end_date
            and not filters.channel
        )
        loc_clean = (filters.location_id or "").strip()
        prod_clean = (filters.product_id or "").strip()
        cat_clean = (filters.category or "").strip()

        loc_allowed = bool(loc_clean) and (
            not scope.enforced
            or scope.has_all_access
            or loc_clean in scope.allowed_location_public_ids
        )

        resolved_fc_scope: str | None = None
        if can_use_date_channel_grain and active_sub_dims <= 1:
            if loc_clean and loc_allowed:
                resolved_fc_scope = "location"
            elif prod_clean and scope.has_all_access:
                resolved_fc_scope = "product"
            elif cat_clean and scope.has_all_access:
                resolved_fc_scope = "category"
            elif active_sub_dims == 0 and scope.has_all_access:
                resolved_fc_scope = "overall"

        if resolved_fc_scope is not None:
            scoped_repo = ScopedForecastRepository(settings=settings)
            captured_fc = False
            try:
                scoped_fc = scoped_repo.get_scoped_latest(
                    scope_type=resolved_fc_scope,  # type: ignore[arg-type]
                    category=cat_clean or None,
                    product_id=prod_clean or None,
                    location_id=loc_clean or None,
                    target_metric="revenue",
                    horizon=7,
                    session=session,
                )
                if scoped_fc.status == "READY" and scoped_fc.total_predicted_value is not None:
                    captured["forecast_summary"] = {
                        "available": True,
                        "scope_type": scoped_fc.scope_type,
                        "category": scoped_fc.category,
                        "product_id": scoped_fc.product_id,
                        "location_id": scoped_fc.location_id,
                        "horizon_days": scoped_fc.horizon,
                        "total_predicted_revenue": scoped_fc.total_predicted_value,
                        "interval_status": scoped_fc.interval_status,
                    }
                    captured_fc = True
                elif scoped_fc.status == "INSUFFICIENT_DATA":
                    captured["forecast_summary"] = {
                        "available": False,
                        "reason": scoped_fc.readiness_message_vi,
                    }
                    captured_fc = True
            except Exception:
                captured_fc = False

            if not captured_fc and resolved_fc_scope == "overall":
                f_repo = ForecastRepository(settings=settings)
                f_status = f_repo.get_status()
                if (
                    f_status.status != "SOURCE_MISMATCH"
                    and f_status.model_status != "NOT_TRAINED"
                    and f_status.data_readiness == "READY"
                ):
                    try:
                        f_latest = f_repo.get_latest_forecast()
                        total_pred = sum(int(round(p.predicted_revenue)) for p in f_latest.predictions)
                        captured["forecast_summary"] = {
                            "available": True,
                            "scope_type": "overall",
                            "category": None,
                            "horizon_days": f_latest.forecast_horizon,
                            "total_predicted_revenue": total_pred,
                            "interval_status": f_latest.interval_status,
                        }
                        captured_fc = True
                    except Exception:
                        captured_fc = False

            if not captured_fc:
                captured["forecast_summary"] = {
                    "available": False,
                    "reason": "Chưa có bản dự báo tương thích với nguồn và phạm vi hiện hành.",
                }
        else:
            captured["forecast_summary"] = {
                "available": False,
                "reason": (
                    "Dự báo áp dụng theo ngày cho một phạm vi độc lập (toàn hệ thống, một danh mục, một mặt hàng hoặc một chi nhánh được cấp quyền)."
                ),
            }

    if "data_quality_summary" in visible_ids and scope.has_all_access:
        try:
            q_ov = get_quality_overview(session, settings=settings)
            captured["data_quality_summary"] = {
                "overall_score_pct": q_ov.score.overall_score_pct,
                "valid_row_count": q_ov.same_batch_valid_rows,
                "rejected_row_count": q_ov.same_batch_rejected_rows,
                "sla_status": q_ov.freshness.sla_status,
            }
        except Exception:
            captured["data_quality_summary"] = {
                "overall_score_pct": None,
                "sla_status": "UNKNOWN",
            }

    if "source_sync_status" in visible_ids and scope.has_all_access:
        try:
            jobs_ov = list_jobs_overview(session, settings=settings, current_user=current_user)
            captured["source_sync_status"] = {
                "queued_jobs": jobs_ov.freshness.queued_jobs_count,
                "running_jobs": jobs_ov.freshness.running_jobs_count,
                "active_15m_sync": jobs_ov.freshness.active_15m_sync_schedule,
            }
        except Exception:
            captured["source_sync_status"] = {"queued_jobs": 0, "running_jobs": 0}

    if "priority_recommendations" in visible_ids:
        captured["priority_recommendations"] = {
            "note": "Tổng hợp cảnh báo quy tắc vận hành và tồn kho 7 ngày gần nhất.",
        }

    if "anomaly_summary" in visible_ids:
        try:
            loc_clean = (filters.location_id or "").strip() or None
            prod_clean = (filters.product_id or "").strip() or None
            cat_clean = (filters.category or "").strip() or None
            resolved_anom_scope: str | None = None
            if loc_clean or (scope.enforced and not scope.has_all_access):
                resolved_anom_scope = "location"
            elif prod_clean:
                resolved_anom_scope = "product"
            elif cat_clean:
                resolved_anom_scope = "category"
            captured["anomaly_summary"] = build_dashboard_anomaly_snapshot_summary(
                session,
                settings=settings,
                current_user=current_user,
                scope_type=resolved_anom_scope,  # type: ignore[arg-type]
                category=cat_clean,
                product_id=prod_clean,
                location_id=loc_clean,
                start_date=filters.start_date,
                end_date=filters.end_date,
            )
        except Exception:
            captured["anomaly_summary"] = {
                "total_events": 0,
                "high_severity_count": 0,
                "top_events": [],
            }

    if "inventory_operations" in visible_ids:
        from app.modules.inventory.service import get_dashboard_inventory_overview_summary

        try:
            inv_ov = get_dashboard_inventory_overview_summary(
                session,
                settings=settings,
                current_user=current_user,
                location_id=filters.location_id,
                category=filters.category,
                start_date=filters.start_date,
                end_date=filters.end_date,
            )
            prof_ov = inv_ov.profit_overview
            captured["inventory_operations"] = {
                "ledger_active": inv_ov.ledger_active,
                "total_sellable_units": inv_ov.total_sellable_units,
                "total_on_hand_units": inv_ov.total_on_hand_units,
                "total_in_transit_units": inv_ov.total_in_transit_units,
                "total_owned_units": inv_ov.total_owned_units,
                "out_of_stock_count": inv_ov.out_of_stock_count,
                "low_stock_count": inv_ov.low_stock_count,
                "in_transit_transfers_count": inv_ov.in_transit_transfers_count,
                "open_purchase_orders_count": inv_ov.open_purchase_orders_count,
                "pending_po_inbound_units": inv_ov.pending_po_inbound_units,
                "overdue_purchase_orders_count": inv_ov.overdue_purchase_orders_count,
                "cost_coverage_status": prof_ov.cost_coverage_status if prof_ov else "NO_SALES_ACTIVITY",
                "cost_coverage_revenue_pct": prof_ov.cost_coverage_revenue_pct if prof_ov else None,
                "net_revenue_after_returns_vnd": prof_ov.net_revenue_after_returns_vnd if prof_ov else "0",
                "customer_returns_revenue_vnd": prof_ov.customer_returns_revenue_vnd if prof_ov else "0",
                "customer_returns_count": prof_ov.customer_returns_count if prof_ov else 0,
                "verified_net_cogs_vnd": prof_ov.verified_net_cogs_vnd if prof_ov else None,
                "verified_gross_profit_vnd": prof_ov.verified_gross_profit_vnd if prof_ov else None,
                "total_gross_profit_vnd": prof_ov.total_gross_profit_vnd if prof_ov else None,
            }
        except Exception:
            captured["inventory_operations"] = {
                "ledger_active": False,
                "total_on_hand_units": 0,
                "total_in_transit_units": 0,
                "total_owned_units": 0,
                "out_of_stock_count": 0,
                "low_stock_count": 0,
                "open_purchase_orders_count": 0,
                "pending_po_inbound_units": 0,
                "overdue_purchase_orders_count": 0,
            }

    if "customer_analytics" in visible_ids:
        from app.modules.customers.service import get_customer_overview_summary

        try:
            cust_ov = get_customer_overview_summary(
                session,
                settings=settings,
                current_user=current_user,
                as_of_date=filters.end_date,
                location_id=filters.location_id,
            )
            captured["customer_analytics"] = {
                "coverage_status": cust_ov.coverage.coverage_status,
                "total_orders_in_window": cust_ov.coverage.total_orders_in_window,
                "identified_orders_in_window": cust_ov.coverage.identified_orders_in_window,
                "anonymous_orders_in_window": cust_ov.coverage.anonymous_orders_in_window,
                "identified_order_share_pct": cust_ov.coverage.identified_order_share_pct,
                "active_identified_customers_in_window": cust_ov.coverage.active_identified_customers_in_window,
                "returning_customer_rate_pct": cust_ov.coverage.returning_customer_rate_pct,
                "active_repeat_customers_count": cust_ov.active_repeat_customers_count,
                "at_risk_or_hibernating_count": cust_ov.at_risk_or_hibernating_count,
            }
        except Exception:
            captured["customer_analytics"] = {
                "coverage_status": "NO_TRANSACTIONS",
                "total_orders_in_window": 0,
                "identified_orders_in_window": 0,
                "anonymous_orders_in_window": 0,
            }

    if "marketing_campaigns" in visible_ids:
        from app.modules.marketing.service import get_marketing_overview_summary

        try:
            mkt_ov = get_marketing_overview_summary(
                session,
                settings=settings,
                current_user=current_user,
                as_of_date=filters.end_date,
                location_id=filters.location_id,
            )
            captured["marketing_campaigns"] = {
                "total_campaigns_count": mkt_ov.total_campaigns_count,
                "active_campaigns_count": mkt_ov.active_campaigns_count,
                "active_coupons_count": mkt_ov.active_coupons_count,
                "exposed_scope_orders_in_window": mkt_ov.exposed_scope_orders_in_window,
                "attributed_orders_in_window": mkt_ov.attributed_orders_in_window,
                "redemption_rate_pct": mkt_ov.redemption_rate_pct,
                "total_discount_given_vnd": mkt_ov.total_discount_given_vnd,
                "attributed_net_revenue_after_returns_vnd": mkt_ov.attributed_net_revenue_after_returns_vnd,
                "total_campaign_cost_vnd": mkt_ov.total_campaign_cost_vnd,
                "cost_coverage_status": mkt_ov.cost_coverage_status,
                "verified_net_contribution_vnd": mkt_ov.verified_net_contribution_vnd,
                "attribution_mode": mkt_ov.attribution_mode,
                "is_causal_uplift": mkt_ov.is_causal_uplift,
            }
        except Exception:
            captured["marketing_campaigns"] = {
                "total_campaigns_count": 0,
                "active_campaigns_count": 0,
                "attributed_orders_in_window": 0,
                "attribution_mode": "OBSERVATIONAL_BEFORE_DURING_AFTER_ONLY",
                "is_causal_uplift": False,
            }

    if "product_recommendations" in visible_ids:
        from app.modules.product_recommender.service import (
            get_product_recommender_overview_summary,
        )

        try:
            rec_ov = get_product_recommender_overview_summary(
                session,
                settings=settings,
                current_user=current_user,
                location_id=filters.location_id,
                as_of_date=filters.end_date,
            )
            captured["product_recommendations"] = {
                "total_orders_in_window": rec_ov.total_orders_in_window,
                "multi_item_baskets_count": rec_ov.multi_item_baskets_count,
                "multi_item_basket_share_pct": rec_ov.multi_item_basket_share_pct,
                "active_association_rules_count": rec_ov.active_association_rules_count,
                "consenting_customers_count": rec_ov.consenting_customers_count,
                "personalization_readiness_status": rec_ov.personalization_readiness_status,
                "basket_eval_status": rec_ov.basket_eval_status,
                "basket_hit_rate_at_5_pct": rec_ov.basket_hit_rate_at_5_pct,
                "execution_mode": rec_ov.execution_mode,
                "is_causal_lift": rec_ov.is_causal_lift,
            }
        except Exception:
            captured["product_recommendations"] = {
                "total_orders_in_window": 0,
                "multi_item_baskets_count": 0,
                "active_association_rules_count": 0,
                "execution_mode": "SUGGESTION_ONLY_NO_AUTO_TRANSACTION",
                "is_causal_lift": False,
            }

    if "assistant_workspace" in visible_ids:
        from app.ai.providers.gemini import GeminiProvider
        from app.ai.tools import build_tool_catalog_for_user

        ai_st = GeminiProvider.from_settings(settings).get_status()
        tool_cat = build_tool_catalog_for_user(current_user, scope)
        permitted_tools = sum(1 for t in tool_cat.tools if t.is_permitted_for_current_user)
        captured["assistant_workspace"] = {
            "status": ai_st.status,
            "can_generate": ai_st.can_generate,
            "active_snapshot_id": gold_snapshot_id,
            "available_tools_count": permitted_tools,
        }

    _assert_no_sensitive_keys(captured)
    return captured, gold_snapshot_id, currency, data_classification, is_demo


def create_dashboard_snapshot(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    payload: CreateDashboardSnapshotRequest,
) -> DashboardSnapshotDetailResponse:
    """Create an authenticated ACL-scoped point-in-time dashboard snapshot without secrets or public tokens."""
    profile = resolve_sales_source_profile(settings, None)
    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    if scope.enforced and not scope.has_all_access:
        if not scope.allowed_location_public_ids:
            raise LocationAccessDeniedError()
        if not payload.filters.location_id and len(scope.allowed_location_public_ids) > 1:
            raise LocationAccessDeniedError(
                "Tài khoản phân quyền theo chi nhánh cần chọn rõ 1 đơn vị trước khi tạo bản chụp chia sẻ."
            )

    norm_widgets = filter_and_complete_widgets_for_user(
        payload.widgets,
        current_user=current_user,
        scope=scope,
        strict_reject_unauthorized=True,
    )
    visible_widgets = [w for w in norm_widgets if w.visible]
    if not visible_widgets:
        raise InvalidDashboardConfigError(
            "Bản chụp tổng quan cần ít nhất 1 thành phần đang bật hiển thị."
        )

    norm_filters = _sanitize_filters_for_scope(
        payload.filters,
        scope=scope,
        strict_on_write=True,
    )
    _validate_location_exists_if_set(
        session,
        source_namespace=profile.source_namespace,
        location_id=norm_filters.location_id,
    )
    s_roles, s_uids = _validate_share_acl_request(
        current_user=current_user,
        share_mode=payload.share_mode,
        shared_roles=payload.shared_roles,
        shared_user_ids=payload.shared_user_ids,
        session=session,
    )

    captured_widgets, gold_snap_id, currency, data_cls, is_demo = _capture_sanitized_widget_data(
        session,
        settings=settings,
        current_user=current_user,
        scope=scope,
        visible_widgets=visible_widgets,
        filters=norm_filters,
    )

    envelope = {
        "currency": currency,
        "data_classification": data_cls,
        "is_demo": is_demo,
        "captured_widgets": captured_widgets,
    }
    _assert_no_sensitive_keys(envelope)
    payload_serialized = json.dumps(envelope, ensure_ascii=False, sort_keys=True)
    payload_hash = hashlib.sha256(payload_serialized.encode("utf-8")).hexdigest()
    widgets_serialized = json.dumps(
        [w.model_dump(mode="json") for w in visible_widgets],
        ensure_ascii=False,
    )
    filters_serialized = norm_filters.model_dump_json()

    now = _utc_now()
    row = DashboardSnapshot(
        public_id=_gen_id("dsnp"),
        source_namespace=profile.source_namespace,
        owner_user_id=current_user.id,
        snapshot_title=payload.snapshot_title,
        note=payload.note,
        location_id=norm_filters.location_id,
        gold_snapshot_id=gold_snap_id,
        metric_registry_version=METRIC_REGISTRY_VERSION,
        share_mode=payload.share_mode,
        shared_roles_json=json.dumps(s_roles),
        shared_user_ids_json=json.dumps(s_uids),
        widgets_json=widgets_serialized,
        filters_json=filters_serialized,
        payload_json=payload_serialized,
        payload_sha256=payload_hash,
        created_at=now,
        updated_at=now,
    )
    session.add(row)
    session.commit()
    session.refresh(row)

    return DashboardSnapshotDetailResponse(
        snapshot_id=row.public_id,
        snapshot_title=row.snapshot_title,
        note=row.note,
        owner_user_id=row.owner_user_id,
        owner_username=current_user.username,
        is_owner=True,
        can_manage_acl=("dashboard:share" in current_user.permissions)
        or current_user.role == "admin",
        location_id=row.location_id,
        gold_snapshot_id=row.gold_snapshot_id,
        metric_registry_version=row.metric_registry_version,
        share_mode=payload.share_mode,
        shared_roles=s_roles,
        shared_user_ids=s_uids,
        widget_count=len(visible_widgets),
        widgets=visible_widgets,
        filters=norm_filters,
        created_at=row.created_at,
        updated_at=row.updated_at,
        currency=currency,
        data_classification=data_cls,  # type: ignore[arg-type]
        is_demo=is_demo,
        captured_widgets=captured_widgets,
    )


def get_dashboard_snapshot_detail(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    snapshot_public_id: str,
) -> DashboardSnapshotDetailResponse:
    """Read a dashboard snapshot after verifying ACL, live location scope, SHA-256 integrity, and widget permissions."""
    profile = resolve_sales_source_profile(settings, None)
    row = session.scalar(
        select(DashboardSnapshot).where(
            DashboardSnapshot.source_namespace == profile.source_namespace,
            DashboardSnapshot.public_id == snapshot_public_id,
        )
    )
    if row is None:
        raise DashboardSnapshotNotFoundError()

    scope = resolve_user_location_scope_from_session(
        session,
        current_user=current_user,
        source_namespace=profile.source_namespace,
    )
    s_roles = _parse_roles_json(row.shared_roles_json)
    s_uids = _parse_uids_json(row.shared_user_ids_json)

    # First check ACL ownership/role/user grant
    is_acl_allowed = (
        row.owner_user_id == current_user.id
        or (row.share_mode == "ROLES" and current_user.role in s_roles)
        or (row.share_mode == "USERS" and current_user.id in s_uids)
    )
    if not is_acl_allowed:
        raise DashboardAccessDeniedError()

    # Next re-verify live ORG-45 location scope
    if scope.enforced and not scope.has_all_access:
        if not row.location_id or row.location_id not in scope.allowed_location_public_ids:
            raise LocationAccessDeniedError(
                "Bản chụp tổng quan này thuộc phạm vi ngoài chi nhánh được phân quyền hiện tại."
            )

    if hashlib.sha256(row.payload_json.encode("utf-8")).hexdigest() != row.payload_sha256:
        raise InvalidDashboardConfigError("Dữ liệu bản chụp không khớp mã kiểm tra toàn vẹn.")

    envelope = json.loads(row.payload_json)
    raw_captured = envelope.get("captured_widgets", {})

    # Strip any widgets & captured widget payloads that the reader's CURRENT role/permissions cannot view!
    permitted_widgets: list[DashboardWidgetPlacement] = []
    filtered_captured: dict[str, dict[str, Any]] = {}
    for w in _parse_widgets_json(row.widgets_json):
        if not w.visible:
            continue
        if not is_widget_permitted_for_user(w.widget_id, current_user, scope):
            continue
        permitted_widgets.append(
            DashboardWidgetPlacement(
                widget_id=w.widget_id,
                visible=True,
                size=_normalize_size_for_widget(w.widget_id, w.size),
            )
        )
        if isinstance(raw_captured, dict) and w.widget_id in raw_captured:
            filtered_captured[w.widget_id] = raw_captured[w.widget_id]

    if not permitted_widgets:
        raise DashboardAccessDeniedError(
            "Vai trò hiện tại không có quyền xem các thành phần dữ liệu trong bản chụp này."
        )

    owner_uname = session.scalar(
        select(AuthUser.username).where(AuthUser.id == row.owner_user_id)
    )
    is_owner = row.owner_user_id == current_user.id
    return DashboardSnapshotDetailResponse(
        snapshot_id=row.public_id,
        snapshot_title=row.snapshot_title,
        note=row.note,
        owner_user_id=row.owner_user_id,
        owner_username=str(owner_uname) if owner_uname else None,
        is_owner=is_owner,
        can_manage_acl=(is_owner and "dashboard:share" in current_user.permissions)
        or current_user.role == "admin",
        location_id=row.location_id,
        gold_snapshot_id=row.gold_snapshot_id,
        metric_registry_version=row.metric_registry_version,
        share_mode=row.share_mode if row.share_mode in ("PRIVATE", "ROLES", "USERS") else "PRIVATE",  # type: ignore[arg-type]
        shared_roles=s_roles,
        shared_user_ids=s_uids,
        widget_count=len(permitted_widgets),
        widgets=permitted_widgets,
        filters=_sanitize_filters_for_scope(
            _parse_filters_json(row.filters_json),
            scope=scope,
            strict_on_write=False,
        ),
        created_at=row.created_at,
        updated_at=row.updated_at,
        currency=str(envelope.get("currency", "VND")),
        data_classification=envelope.get("data_classification", "DEMO_SYNTHETIC_DATA"),
        is_demo=bool(envelope.get("is_demo", True)),
        captured_widgets=filtered_captured,
    )


def update_dashboard_snapshot_acl(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    snapshot_public_id: str,
    payload: UpdateDashboardSnapshotAclRequest,
) -> DashboardSnapshotDetailResponse:
    profile = resolve_sales_source_profile(settings, None)
    row = session.scalar(
        select(DashboardSnapshot)
        .where(
            DashboardSnapshot.source_namespace == profile.source_namespace,
            DashboardSnapshot.public_id == snapshot_public_id,
        )
        .with_for_update()
    )
    if row is None:
        raise DashboardSnapshotNotFoundError()
    if row.owner_user_id != current_user.id and current_user.role != "admin":
        raise DashboardAccessDeniedError()

    s_roles, s_uids = _validate_share_acl_request(
        current_user=current_user,
        share_mode=payload.share_mode,
        shared_roles=payload.shared_roles,
        shared_user_ids=payload.shared_user_ids,
        session=session,
    )
    if payload.note is not None:
        row.note = payload.note
    row.share_mode = payload.share_mode
    row.shared_roles_json = json.dumps(s_roles)
    row.shared_user_ids_json = json.dumps(s_uids)
    row.updated_at = _utc_now()
    session.commit()
    return get_dashboard_snapshot_detail(
        session,
        settings=settings,
        current_user=current_user,
        snapshot_public_id=snapshot_public_id,
    )


def delete_dashboard_snapshot(
    session: Session,
    *,
    settings: Settings,
    current_user: AuthUserPublic,
    snapshot_public_id: str,
) -> None:
    profile = resolve_sales_source_profile(settings, None)
    row = session.scalar(
        select(DashboardSnapshot)
        .where(
            DashboardSnapshot.source_namespace == profile.source_namespace,
            DashboardSnapshot.public_id == snapshot_public_id,
        )
        .with_for_update()
    )
    if row is None:
        raise DashboardSnapshotNotFoundError()
    if row.owner_user_id != current_user.id and current_user.role != "admin":
        raise DashboardAccessDeniedError()
    session.delete(row)
    session.commit()
