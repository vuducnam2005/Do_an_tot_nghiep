import type {
  AssistantCitationItem,
  AssistantVerificationStatus,
} from "@/types/ai";
import type {
  DashboardBranchOptionItem,
  DataMode,
  DateRange,
} from "@/types/dashboard";

export type HealthGrade = "EXCELLENT" | "GOOD" | "WATCH" | "CRITICAL";
export type HealthDataAvailability = "FULL" | "PARTIAL" | "LIMITED";
export type HealthPillarKey =
  | "revenue_growth"
  | "profitability_margin"
  | "inventory_supply"
  | "portfolio_balance"
  | "operational_stability"
  | "data_and_forecast";
export type HealthScopeMode = "ALL_BRANCHES" | "SINGLE_BRANCH";
export type HealthCostVisibility = "VISIBLE" | "RESTRICTED";
export type HealthWindowDays = 7 | 30 | 90;

export interface HealthSubMetricItem {
  key: string;
  label_vi: string;
  formatted_value: string;
  raw_value: number | null;
  unit: string;
  benchmark_vi: string;
  score: number | null;
  weight_pct: number;
  available: boolean;
}

export interface HealthPillarScore {
  pillar_key: HealthPillarKey;
  label_vi: string;
  weight_pct: number;
  score: number;
  status: HealthGrade;
  status_label_vi: string;
  summary_vi: string;
  metrics: HealthSubMetricItem[];
  formula_note_vi: string;
  data_availability: HealthDataAvailability;
}

export interface HealthRedFlagItem {
  flag_id: string;
  severity: "HIGH" | "MEDIUM";
  pillar_key: HealthPillarKey;
  title_vi: string;
  evidence_vi: string;
  action_label_vi: string;
  action_href: string;
}

export interface HealthStrengthItem {
  pillar_key: HealthPillarKey;
  title_vi: string;
  evidence_vi: string;
}

export interface BranchHealthScorecardItem {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
  overall_score: number;
  health_grade: HealthGrade;
  health_grade_label_vi: string;
  revenue: number;
  gross_margin_pct: number | null;
  pillar_scores: Record<HealthPillarKey, number>;
  weakest_pillar_key: HealthPillarKey;
  weakest_pillar_label_vi: string;
  weakest_pillar_score: number;
  red_flags_count: number;
}

export interface HealthHistoryPoint {
  as_of_date: string;
  overall_score: number;
  health_grade: HealthGrade;
  red_flags_count: number;
}

export interface BusinessHealthOverviewResponse {
  formula_version: string;
  source_namespace: string;
  data_classification: DataMode;
  scope_mode: HealthScopeMode;
  location_access_mode: "ALL_LOCATIONS" | "SCOPED";
  selected_location_id: string | null;
  selected_location_name: string | null;
  scope_label_vi: string;
  window_days: HealthWindowDays;
  effective_period: DateRange | null;
  as_of_date: string;
  cost_visibility: HealthCostVisibility;
  overall_score: number;
  health_grade: HealthGrade;
  health_grade_label_vi: string;
  summary_vi: string;
  pillars: HealthPillarScore[];
  red_flags: HealthRedFlagItem[];
  strengths: HealthStrengthItem[];
  branch_scorecard: BranchHealthScorecardItem[];
  available_branches: DashboardBranchOptionItem[];
  history: HealthHistoryPoint[];
  snapshot_id: string;
  computed_at: string;
}

export interface BusinessHealthAiDiagnosisRequest {
  window_days: HealthWindowDays;
  start_date?: string | null;
  end_date?: string | null;
  location_id?: string | null;
  focus_question?: string | null;
}

export interface BusinessHealthAiDiagnosisResponse {
  status: "OK" | "NO_DATA" | "ABSTAINED" | "PROVIDER_UNAVAILABLE";
  analysis_surface: "BUSINESS_HEALTH_AI";
  scope_label_vi: string;
  overall_score: number;
  health_grade: HealthGrade;
  health_grade_label_vi: string;
  executive_diagnosis_vi: string;
  root_causes: string[];
  branch_comparison_notes: string[];
  action_plan_7d: string[];
  action_plan_30d: string[];
  verification_status: AssistantVerificationStatus;
  verification_summary_vi: string;
  citations: AssistantCitationItem[];
  disclaimer: string;
  snapshot_id: string;
  cached: boolean;
  generated_at: string;
}
