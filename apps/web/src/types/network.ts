import type { LocationStatus, LocationType } from "@/types/organization";

export interface NetworkPerson {
  user_id: number;
  username: string;
  display_name: string;
  is_active: boolean;
  is_online: boolean;
  last_seen_at: string | null;
}

export interface NetworkPlace {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: LocationType;
  status: LocationStatus;
  region_name: string | null;
  address: string | null;
  managers: NetworkPerson[];
  staff_count: number;
  stock_units: number;
  stocked_products: number;
  policies_running: number;
  policies_unconfirmed: number;
}

export interface OrgNetwork {
  places: NetworkPlace[];
  store_count: number;
  warehouse_count: number;
  stock_units: number;
  manager_count: number;
  policies_running: number;
  checked_at: string;
}
