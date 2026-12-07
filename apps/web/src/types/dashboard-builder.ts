import type { UserRole } from "@/types/auth";
import type { DataMode } from "@/types/dashboard";
import type { MetricCompareMode, MetricGrain } from "@/types/metrics";

export type DashboardWidgetId =
  | "kpi_summary_strip"
  | "revenue_trend_chart"
  | "top_products_table"
  | "branch_performance"
  | "target_progress"
  | "variance_drivers"
  | "category_breakdown"
  | "priority_recommendations"
  | "anomaly_summary"
  | "forecast_summary"
  | "data_quality_summary"
  | "source_sync_status"
  | "inventory_operations"
  | "customer_analytics"
  | "marketing_campaigns"
  | "product_recommendations"
  | "assistant_workspace";

export type DashboardWidgetSize =
  | "third"
  | "narrow"
  | "half"
  | "wide"
  | "full";

export type DashboardShareMode = "PRIVATE" | "ROLES" | "USERS";

export type DashboardPresetCode =
  | "preset_executive_default"
  | "preset_store_operations"
  | "preset_analyst_deep"
  | "preset_viewer_compact";

export interface DashboardWidgetCatalogItem {
  widget_id: DashboardWidgetId;
  title: string;
  description: string;
  category_label: string;
  default_size: DashboardWidgetSize;
  allowed_sizes: DashboardWidgetSize[];
  col_span_by_size: Record<DashboardWidgetSize, number>;
}

export interface DashboardWidgetPlacement {
  widget_id: DashboardWidgetId;
  visible: boolean;
  size: DashboardWidgetSize;
}

export interface DashboardSavedFilterState {
  start_date: string | null;
  end_date: string | null;
  category: string | null;
  product_id: string | null;
  channel: string | null;
  location_id: string | null;
  grain: MetricGrain;
  compare_mode: MetricCompareMode;
}

export interface DashboardRolePresetItem {
  preset_code: DashboardPresetCode;
  preset_name: string;
  description: string;
  recommended_roles: UserRole[];
  widgets: DashboardWidgetPlacement[];
  default_filters: DashboardSavedFilterState;
}

export interface DashboardShareRecipientOption {
  user_id: number;
  username: string;
  display_name: string;
  role: UserRole;
}

export interface DashboardLayoutVersionItem {
  version_id: string;
  version_number: number;
  widgets: DashboardWidgetPlacement[];
  filters: DashboardSavedFilterState;
  change_note: string | null;
  created_by_username: string | null;
  created_at: string;
}

export interface DashboardLayoutItem {
  layout_id: string;
  layout_name: string;
  description: string | null;
  owner_user_id: number;
  owner_username: string | null;
  is_owner: boolean;
  can_edit: boolean;
  target_role: UserRole | null;
  location_id: string | null;
  share_mode: DashboardShareMode;
  shared_roles: UserRole[];
  shared_user_ids: number[];
  status: "ACTIVE" | "ARCHIVED";
  current_version: number;
  widgets: DashboardWidgetPlacement[];
  filters: DashboardSavedFilterState;
  versions: DashboardLayoutVersionItem[];
  created_at: string;
  updated_at: string;
}

export interface CreateDashboardLayoutPayload {
  layout_name: string;
  description?: string | null;
  target_role?: UserRole | null;
  widgets: DashboardWidgetPlacement[];
  filters?: Partial<DashboardSavedFilterState>;
  share_mode?: DashboardShareMode;
  shared_roles?: UserRole[];
  shared_user_ids?: number[];
  change_note?: string | null;
  set_active?: boolean;
}

export interface UpdateDashboardLayoutPayload {
  layout_name?: string;
  description?: string | null;
  target_role?: UserRole | null;
  widgets?: DashboardWidgetPlacement[];
  filters?: Partial<DashboardSavedFilterState>;
  share_mode?: DashboardShareMode;
  shared_roles?: UserRole[];
  shared_user_ids?: number[];
  status?: "ACTIVE" | "ARCHIVED";
  change_note?: string | null;
}

export interface UpdateDashboardPreferencePayload {
  active_layout_code: string;
}

export interface DashboardPreferencePublic {
  source_namespace: string;
  active_layout_code: string;
  scope_cache_key: string;
  effective_widgets: DashboardWidgetPlacement[];
  effective_filters: DashboardSavedFilterState;
}

export interface CreateDashboardSnapshotPayload {
  snapshot_title: string;
  note?: string | null;
  widgets: DashboardWidgetPlacement[];
  filters?: Partial<DashboardSavedFilterState>;
  share_mode?: DashboardShareMode;
  shared_roles?: UserRole[];
  shared_user_ids?: number[];
}

export interface UpdateDashboardSnapshotAclPayload {
  note?: string | null;
  share_mode: DashboardShareMode;
  shared_roles?: UserRole[];
  shared_user_ids?: number[];
}

export interface DashboardSnapshotSummaryItem {
  snapshot_id: string;
  snapshot_title: string;
  note: string | null;
  owner_user_id: number;
  owner_username: string | null;
  is_owner: boolean;
  can_manage_acl: boolean;
  location_id: string | null;
  gold_snapshot_id: string | null;
  metric_registry_version: string;
  share_mode: DashboardShareMode;
  shared_roles: UserRole[];
  shared_user_ids: number[];
  widget_count: number;
  widgets: DashboardWidgetPlacement[];
  filters: DashboardSavedFilterState;
  created_at: string;
  updated_at: string;
}

export interface DashboardSnapshotCapturedKpi {
  gross_revenue?: number;
  distinct_orders?: number;
  units_sold?: number;
  average_order_value?: number | null;
  revenue_pct_change?: number | null;
  total_records?: number;
}

export interface DashboardSnapshotDetailResponse
  extends DashboardSnapshotSummaryItem {
  currency: string;
  data_classification: DataMode;
  is_demo: boolean;
  captured_widgets: Record<string, Record<string, unknown>>;
}

export interface DashboardWorkspaceResponse {
  source_namespace: string;
  scope_cache_key: string;
  active_layout_code: string;
  can_share: boolean;
  effective_widgets: DashboardWidgetPlacement[];
  effective_filters: DashboardSavedFilterState;
  widget_catalog: DashboardWidgetCatalogItem[];
  role_presets: DashboardRolePresetItem[];
  saved_layouts: DashboardLayoutItem[];
  snapshots: DashboardSnapshotSummaryItem[];
  shareable_users: DashboardShareRecipientOption[];
}
