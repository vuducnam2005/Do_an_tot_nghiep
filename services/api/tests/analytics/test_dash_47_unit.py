from __future__ import annotations

import pytest

from app.core.errors import DashboardAccessDeniedError, InvalidDashboardConfigError
from app.modules.analytics.dashboard_schemas import (
    DashboardSavedFilterState,
    DashboardWidgetPlacement,
)
from app.modules.analytics.dashboard_service import (
    _assert_no_sensitive_keys,
    build_dashboard_cache_key,
    build_permitted_widget_catalog,
    build_role_presets_for_user,
    filter_and_complete_widgets_for_user,
)
from app.modules.auth.schemas import AuthUserPublic, ROLE_PERMISSIONS, UserRole
from app.modules.organization.access import UserLocationScope


def _make_user(user_id: int, username: str, role: UserRole) -> AuthUserPublic:
    return AuthUserPublic(
        id=user_id,
        username=username,
        display_name=username.title(),
        role=role,
        is_admin=(role == "admin"),
        is_active=True,
        location_access_mode="ALL_LOCATIONS",
        must_change_password=False,
        permissions=list(ROLE_PERMISSIONS[role]),
    )


def _all_scope() -> UserLocationScope:
    return UserLocationScope(
        enforced=False,
        has_all_access=True,
        location_access_mode="ALL_LOCATIONS",
        allowed_location_ids=(),
        allowed_location_public_ids=(),
        allowed_location_names=(),
        allowed_inventory_location_names=(),
        allowed_sales_channels=None,
    )


def _scoped(loc_pub_ids: tuple[str, ...]) -> UserLocationScope:
    return UserLocationScope(
        enforced=True,
        has_all_access=False,
        location_access_mode="SCOPED",
        allowed_location_ids=(1,),
        allowed_location_public_ids=loc_pub_ids,
        allowed_location_names=("Chi nhánh Q1",),
        allowed_inventory_location_names=("Chi nhánh Q1",),
        allowed_sales_channels=("CH_Q1",),
    )


def test_widget_catalog_and_role_presets_enforce_role_permissions() -> None:
    admin = _make_user(1, "admin", "admin")
    viewer = _make_user(4, "viewer_u", "viewer")

    admin_cat = build_permitted_widget_catalog(admin, _all_scope())
    viewer_cat = build_permitted_widget_catalog(viewer, _all_scope())

    admin_ids = {w.widget_id for w in admin_cat}
    viewer_ids = {w.widget_id for w in viewer_cat}

    assert len(admin_ids) == 17
    assert "anomaly_summary" in admin_ids
    assert "inventory_operations" in admin_ids
    assert "customer_analytics" in admin_ids
    assert "marketing_campaigns" in admin_ids
    assert "product_recommendations" in admin_ids
    assert "assistant_workspace" in admin_ids
    assert "data_quality_summary" in admin_ids
    assert "source_sync_status" in admin_ids

    assert "assistant_workspace" not in viewer_ids
    assert "customer_analytics" not in viewer_ids
    assert "marketing_campaigns" not in viewer_ids
    assert "product_recommendations" not in viewer_ids
    assert "data_quality_summary" not in viewer_ids
    assert "source_sync_status" not in viewer_ids
    assert "kpi_summary_strip" in viewer_ids
    assert "revenue_trend_chart" in viewer_ids
    assert "top_products_table" in viewer_ids

    viewer_presets = build_role_presets_for_user(viewer, _all_scope())
    assert len(viewer_presets) == 4
    for preset in viewer_presets:
        preset_wids = {w.widget_id for w in preset.widgets}
        assert "data_quality_summary" not in preset_wids
        assert "source_sync_status" not in preset_wids


def test_filter_widgets_strict_vs_read_stripping_and_validation() -> None:
    viewer = _make_user(4, "viewer_u", "viewer")

    # Strict write by viewer trying to include data_quality_summary -> 403
    with pytest.raises(DashboardAccessDeniedError):
        filter_and_complete_widgets_for_user(
            [
                DashboardWidgetPlacement(
                    widget_id="kpi_summary_strip",
                    visible=True,
                    size="full",
                ),
                DashboardWidgetPlacement(
                    widget_id="data_quality_summary",
                    visible=True,
                    size="third",
                ),
            ],
            current_user=viewer,
            scope=_all_scope(),
            strict_reject_unauthorized=True,
        )

    # Read-time stripping removes unauthorized widgets cleanly without error
    safe_list = filter_and_complete_widgets_for_user(
        [
            DashboardWidgetPlacement(
                widget_id="kpi_summary_strip",
                visible=True,
                size="full",
            ),
            DashboardWidgetPlacement(
                widget_id="data_quality_summary",
                visible=True,
                size="third",
            ),
        ],
        current_user=viewer,
        scope=_all_scope(),
        strict_reject_unauthorized=False,
    )
    assert all(w.widget_id != "data_quality_summary" for w in safe_list)
    assert safe_list[0].widget_id == "kpi_summary_strip"

    # Invalid size on strict write -> 422
    admin = _make_user(1, "admin", "admin")
    with pytest.raises(InvalidDashboardConfigError):
        filter_and_complete_widgets_for_user(
            [
                DashboardWidgetPlacement(
                    widget_id="kpi_summary_strip",
                    visible=True,
                    size="third",
                )
            ],
            current_user=admin,
            scope=_all_scope(),
            strict_reject_unauthorized=True,
        )

    # Duplicate widget on strict write -> 422
    with pytest.raises(InvalidDashboardConfigError):
        filter_and_complete_widgets_for_user(
            [
                DashboardWidgetPlacement(
                    widget_id="kpi_summary_strip",
                    visible=True,
                    size="full",
                ),
                DashboardWidgetPlacement(
                    widget_id="kpi_summary_strip",
                    visible=True,
                    size="full",
                ),
            ],
            current_user=admin,
            scope=_all_scope(),
            strict_reject_unauthorized=True,
        )


def test_dashboard_cache_key_isolates_user_role_scope_namespace_and_filters() -> None:
    mgr = _make_user(2, "mgr", "manager")
    viewer = _make_user(2, "mgr", "viewer")  # same user_id after role downgrade!

    k_mgr_all = build_dashboard_cache_key(
        user=mgr,
        scope=_all_scope(),
        source_namespace="ns_a",
        active_layout_code="preset_executive_default",
    )
    k_viewer_all = build_dashboard_cache_key(
        user=viewer,
        scope=_all_scope(),
        source_namespace="ns_a",
        active_layout_code="preset_executive_default",
    )
    k_mgr_scoped_q1 = build_dashboard_cache_key(
        user=mgr,
        scope=_scoped(("loc_q1",)),
        source_namespace="ns_a",
        active_layout_code="preset_executive_default",
    )
    k_mgr_scoped_q2 = build_dashboard_cache_key(
        user=mgr,
        scope=_scoped(("loc_q2",)),
        source_namespace="ns_a",
        active_layout_code="preset_executive_default",
    )
    k_mgr_ns_b = build_dashboard_cache_key(
        user=mgr,
        scope=_all_scope(),
        source_namespace="ns_b",
        active_layout_code="preset_executive_default",
    )
    k_mgr_filtered = build_dashboard_cache_key(
        user=mgr,
        scope=_all_scope(),
        source_namespace="ns_a",
        active_layout_code="preset_executive_default",
        filters=DashboardSavedFilterState(category="Đồ uống"),
    )

    keys = {
        k_mgr_all,
        k_viewer_all,
        k_mgr_scoped_q1,
        k_mgr_scoped_q2,
        k_mgr_ns_b,
        k_mgr_filtered,
    }
    assert len(keys) == 6


def test_sensitive_key_guard_blocks_secrets_and_sessions() -> None:
    _assert_no_sensitive_keys({"gross_revenue": 1200000, "nested": [{"branch": "Q1"}]})
    for forbidden in ("access_token", "session_id", "cookie_header", "password_hash", "api_key"):
        with pytest.raises(InvalidDashboardConfigError):
            _assert_no_sensitive_keys({"safe": 1, "inner": {forbidden: "x"}})
