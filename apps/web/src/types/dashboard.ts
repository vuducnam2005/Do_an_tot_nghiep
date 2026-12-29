export type DataMode =
  | "REAL_DATA"
  | "DEMO_SYNTHETIC_DATA"
  | "EXTERNAL_RESEARCH_DATA";

export interface HealthDependencyCheck {
  component: string;
  label_vi: string;
  status: "HEALTHY" | "DEGRADED" | "UNHEALTHY" | "NOT_CONFIGURED";
  latency_ms?: number | null;
  detail_vi: string;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  service: string;
  version: string;
  environment: string;
  data_mode: DataMode;
  auth_status: "IMPLEMENTED";
  timestamp: string;
  readiness_status?: "READY" | "DEGRADED" | "NOT_READY";
  latency_ms?: number | null;
  checks?: HealthDependencyCheck[];
}

export interface DateRange {
  start_date: string;
  end_date: string;
}

export interface DashboardBranchOptionItem {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
}

export interface ApiErrorPayload {
  error_code?: string;
  message?: string;
  details?: string[] | null;
}
