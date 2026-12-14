export type LocationType = "STORE" | "WAREHOUSE" | "ONLINE" | "UNKNOWN";
export type LocationStatus = "ACTIVE" | "INACTIVE" | "ARCHIVED";
export type ReportingCalendarType = "GREGORIAN" | "RETAIL_7DAY";
export type CalendarDayStatus = "OPEN" | "CLOSED" | "HOLIDAY" | "HALF_DAY";
export type ChannelMappingStatus = "VERIFIED" | "UNMAPPED" | "CONFLICT";
export type LocationAccessMode = "ALL_LOCATIONS" | "SCOPED";

export interface OrganizationProfileItem {
  source_namespace: string;
  business_name: string;
  default_timezone: string;
  default_currency: string;
  reporting_calendar: ReportingCalendarType;
  fiscal_year_start_month: number;
  currency_policy_note: string;
  updated_at: string;
}

export interface UpdateOrganizationProfilePayload {
  business_name?: string;
  default_timezone?: string;
  default_currency?: string;
  reporting_calendar?: ReportingCalendarType;
  fiscal_year_start_month?: number;
}

export interface OrgLocationItem {
  location_id: string;
  source_namespace: string;
  location_code: string;
  location_name: string;
  location_type: LocationType;
  status: LocationStatus;
  region_name: string | null;
  address: string | null;
  timezone: string;
  currency: string;
  is_system_unknown: boolean;
  legacy_inventory_location: string | null;
  updated_at: string;
}

export interface OrgLocationsResponse {
  source_namespace: string;
  location_access_mode: LocationAccessMode;
  items: OrgLocationItem[];
  total: number;
}

export interface CreateOrgLocationPayload {
  location_code: string;
  location_name: string;
  location_type: Exclude<LocationType, "UNKNOWN">;
  region_name?: string | null;
  address?: string | null;
  timezone?: string;
  currency?: string;
}

export interface UpdateOrgLocationPayload {
  location_name?: string;
  location_type?: Exclude<LocationType, "UNKNOWN">;
  status?: LocationStatus;
  region_name?: string | null;
  address?: string | null;
  timezone?: string;
  currency?: string;
}

export interface OrgCalendarDayItem {
  calendar_id: string;
  location_id: string | null;
  location_name: string;
  calendar_date: string;
  day_status: CalendarDayStatus;
  label: string | null;
}

export interface OrgCalendarResponse {
  source_namespace: string;
  items: OrgCalendarDayItem[];
  total: number;
}

export interface UpsertCalendarDayPayload {
  location_id?: string | null;
  calendar_date: string;
  day_status: CalendarDayStatus;
  label?: string | null;
}

export interface OrgChannelMappingItem {
  mapping_id: string;
  legacy_channel: string;
  location_id: string;
  location_code: string;
  location_name: string;
  mapping_status: ChannelMappingStatus;
  confidence_basis: string;
  notes: string | null;
  updated_at: string;
}

export interface OrgChannelMappingsResponse {
  source_namespace: string;
  verified_count: number;
  unmapped_count: number;
  items: OrgChannelMappingItem[];
}

export interface UpdateChannelMappingPayload {
  location_id: string;
  mapping_status: "VERIFIED" | "UNMAPPED";
  notes?: string | null;
}

export interface UserLocationMembershipView {
  user_id: number;
  username: string;
  display_name: string;
  role: string;
  is_active: boolean;
  location_access_mode: LocationAccessMode;
  location_ids: string[];
  location_names: string[];
}

export interface OrgMembershipsResponse {
  source_namespace: string;
  users: UserLocationMembershipView[];
}

export interface UpdateUserMembershipsPayload {
  location_access_mode: LocationAccessMode;
  location_ids: string[];
}

export interface UserOrgPreferenceResponse {
  source_namespace: string;
  location_access_mode: LocationAccessMode;
  selected_location_id: string | null;
  selected_location_name: string | null;
}

export interface UpdateUserOrgPreferencePayload {
  selected_location_id: string | null;
}

export interface BranchPerformanceItem {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: LocationType;
  revenue: number;
  orders_count: number;
  units_sold: number;
  share_pct: number;
  aov?: number;
  cogs?: number | null;
  gross_profit?: number | null;
  gross_margin_pct?: number | null;
  cost_coverage_pct?: number | null;
  profit_share_pct?: number | null;
  growth_pct?: number | null;
}

export interface BranchPerformanceResponse {
  status: "APPLICABLE" | "NOT_APPLICABLE";
  source_namespace: string;
  currency: string;
  coverage_pct: number;
  mapped_revenue: number;
  unmapped_revenue: number;
  total_revenue: number;
  total_cogs?: number | null;
  total_gross_profit?: number | null;
  overall_gross_margin_pct?: number | null;
  overall_cost_coverage_pct?: number | null;
  reconciliation_delta: number;
  reason: string;
  branches: BranchPerformanceItem[];
  unknown_bucket: BranchPerformanceItem | null;
}
