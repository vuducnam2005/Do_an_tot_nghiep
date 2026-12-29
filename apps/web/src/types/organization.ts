export type LocationType = "STORE" | "WAREHOUSE" | "ONLINE" | "UNKNOWN";
export type LocationStatus = "ACTIVE" | "INACTIVE" | "ARCHIVED";
export type LocationAccessMode = "ALL_LOCATIONS" | "SCOPED";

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

