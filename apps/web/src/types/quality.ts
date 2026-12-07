import type { RejectedRecord } from "@/types/dashboard";

export type ProfileDatasetId =
  | "silver_valid_sales"
  | "daily_revenue"
  | "product_performance"
  | "category_performance"
  | "sales_summary";

export type ProfileDatasetFilterKey = "D0" | "D1" | "D2" | "D3" | "D4";

export type FreshnessSlaStatus =
  | "WITHIN_SLA"
  | "WARNING"
  | "BREACHED"
  | "NO_SNAPSHOT";

export type ContractComplianceStatus =
  | "COMPLIANT"
  | "DRIFT_DETECTED"
  | "THRESHOLD_BREACHED"
  | "NOT_MATERIALIZED";

export type ContractRecordStatus =
  | "ACTIVE"
  | "PROPOSED"
  | "SUPERSEDED"
  | "REJECTED";

export type SuggestionSourceType =
  | "DETERMINISTIC_DIAGNOSTIC"
  | "AI_GROUNDED_DRAFT";

export type SuggestionStatus = "DRAFT" | "APPROVED" | "DISMISSED";

export type ImpactReadinessStatus =
  | "READY"
  | "DEGRADED_FRESHNESS"
  | "STALE_SNAPSHOT"
  | "BLOCKED_GATE_OR_CONTRACT";

export interface QualityDimensionScore {
  dimension_id:
    | "validity"
    | "completeness"
    | "uniqueness"
    | "contract_compliance";
  display_name: string;
  weight: number;
  numerator: number;
  denominator: number;
  score_pct: number | null;
  formula_label: string;
  scope_note: string;
}

export interface QualityScoreSummary {
  status: "COMPUTED" | "INSUFFICIENT_DATA";
  overall_score_pct: number | null;
  formula_text: string;
  denominator_scope:
    | "MATCHED_ACTIVE_SNAPSHOT_BATCH"
    | "ACTIVE_GOLD_PARQUET_ONLY"
    | "LATEST_UNPUBLISHED_BATCH"
    | "NO_DATA";
  evaluated_snapshot_id: string | null;
  evaluated_snapshot_version: number | null;
  evaluated_batch_id: string | null;
  evaluated_silver_run_id: string | null;
  dimensions: QualityDimensionScore[];
}

export interface HaltedBatchAlert {
  batch_id: string;
  silver_run_id: string;
  checked_at: string;
  input_row_count: number;
  valid_row_count: number;
  rejected_row_count: number;
  rejection_rate_pct: number;
  failure_reason: string;
  active_gold_preserved: boolean;
}

export interface FreshnessMonitorSummary {
  policy_id: string;
  source_namespace: string;
  freshness_warn_hours: number;
  freshness_critical_hours: number;
  notes: string | null;
  evaluated_at: string;
  snapshot_published_at: string | null;
  snapshot_age_hours: number | null;
  quality_checked_at: string | null;
  latest_business_date: string | null;
  last_source_sync_at: string | null;
  sync_schedule_interval_minutes: number | null;
  sla_status: FreshnessSlaStatus;
  sla_explanation: string;
}

export interface UpdateFreshnessPolicyPayload {
  freshness_warn_hours: number;
  freshness_critical_hours: number;
  notes?: string | null;
}

export interface DistributionBucketItem {
  label: string;
  count: number;
  share_pct: number;
}

export interface ColumnProfileItem {
  column_name: string;
  display_name: string;
  friendly_type: string;
  is_numeric: boolean;
  required_by_contract: boolean;
  total_rows: number;
  non_null_count: number;
  null_count: number;
  null_rate_pct: number;
  distinct_count: number;
  duplicate_count: number;
  duplicate_rate_pct: number;
  min_display: string | null;
  max_display: string | null;
  median_display: string | null;
  p95_display: string | null;
  outlier_count: number;
  outliers_preserved: boolean;
  buckets: DistributionBucketItem[];
}

export interface DatasetProfileResponse {
  source_namespace: string;
  dataset_id: ProfileDatasetId;
  dataset_display_name: string;
  snapshot_id: string | null;
  snapshot_version: number | null;
  batch_id: string | null;
  total_rows: number;
  business_key_duplicate_rows: number;
  outliers_preserved_note: string;
  columns: ColumnProfileItem[];
}

export interface DataContractVersionItem {
  contract_id: string;
  source_namespace: string;
  dataset_id: ProfileDatasetId;
  dataset_display_name: string;
  version_number: number;
  status: ContractRecordStatus;
  required_columns: string[];
  required_column_labels: string[];
  allowed_extra_columns: string[];
  allowed_extra_column_labels: string[];
  business_rules: string[];
  max_rejection_rate_pct: number;
  max_null_rate_pct: number;
  change_summary: string;
  proposed_by_username: string | null;
  reviewed_by_username: string | null;
  review_note: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface DatasetContractEvaluationItem {
  dataset_id: ProfileDatasetId;
  dataset_display_name: string;
  active_contract: DataContractVersionItem;
  compliance_status: ContractComplianceStatus;
  actual_row_count: number | null;
  missing_required_columns: string[];
  unapproved_extra_columns: string[];
  observed_rejection_rate_pct: number | null;
  observed_max_null_rate_pct: number | null;
  pending_proposals_count: number;
}

export interface CreateContractProposalPayload {
  dataset_id: ProfileDatasetId;
  required_columns: string[];
  allowed_extra_columns: string[];
  max_rejection_rate_pct: number;
  max_null_rate_pct: number;
  change_summary: string;
}

export interface ReviewContractProposalPayload {
  decision: "APPROVE" | "REJECT";
  review_note: string;
}

export interface ImpactDependencyItem {
  consumer_id: string;
  consumer_name: string;
  target_href: string;
  depends_on_datasets: string[];
  linked_dashboard_blocks: string[];
  readiness_status: ImpactReadinessStatus;
  status_label: string;
  impact_explanation: string;
}

export interface QualitySuggestionItem {
  suggestion_id: string;
  source_namespace: string;
  snapshot_id: string | null;
  target_dataset_id: string;
  target_dataset_name: string;
  finding_code: string;
  source_type: SuggestionSourceType;
  verification_status: "DETERMINISTIC_RULE" | "UNVERIFIED_LLM_OUTPUT";
  status: SuggestionStatus;
  title: string;
  evidence_summary: string;
  proposed_action: string;
  requires_human_approval: boolean;
  autonomous_execution_note: string;
  created_by_username: string | null;
  reviewed_by_username: string | null;
  review_note: string | null;
  created_at: string;
  reviewed_at: string | null;
}

export interface GenerateQualitySuggestionsPayload {
  use_ai: boolean;
}

export interface ReviewQualitySuggestionPayload {
  decision: "APPROVE" | "DISMISS";
  review_note: string;
}

export interface QualityOverviewResponse {
  source_namespace: string;
  data_classification: string;
  operational_db_status: string;
  bronze_batch_count: number;
  active_snapshot_id: string | null;
  active_snapshot_version: number | null;
  active_period_start: string | null;
  active_period_end: string | null;
  same_batch_input_rows: number;
  same_batch_valid_rows: number;
  same_batch_rejected_rows: number;
  same_batch_excluded_cancelled_rows: number;
  same_batch_pass_rate_pct: number | null;
  same_batch_rejection_rate_pct: number | null;
  quality_gate_passed: boolean;
  currencies_detected: string[];
  error_breakdown: Record<string, number>;
  assumptions_applied: string[];
  rejected_records_preview: RejectedRecord[];
  halted_batch_alert: HaltedBatchAlert | null;
  score: QualityScoreSummary;
  freshness: FreshnessMonitorSummary;
  contract_evaluations: DatasetContractEvaluationItem[];
  contract_history: DataContractVersionItem[];
  impact_dependencies: ImpactDependencyItem[];
  suggestions: QualitySuggestionItem[];
}

export const PROFILE_DATASET_OPTIONS: readonly {
  key: ProfileDatasetFilterKey;
  datasetId: ProfileDatasetId;
  label: string;
}[] = [
  {
    key: "D1",
    datasetId: "daily_revenue",
    label: "Tổng hợp doanh thu và sản lượng theo ngày",
  },
  {
    key: "D0",
    datasetId: "silver_valid_sales",
    label: "Giao dịch bán hàng hợp lệ đã chuẩn hóa",
  },
  {
    key: "D2",
    datasetId: "product_performance",
    label: "Hiệu suất kinh doanh theo mặt hàng",
  },
  {
    key: "D3",
    datasetId: "category_performance",
    label: "Cơ cấu doanh thu theo nhóm ngành hàng",
  },
  {
    key: "D4",
    datasetId: "sales_summary",
    label: "Tổng hợp chỉ số toàn kỳ kinh doanh",
  },
] as const;

export function mapFilterKeyToDatasetId(
  key: ProfileDatasetFilterKey,
): ProfileDatasetId {
  const found = PROFILE_DATASET_OPTIONS.find((opt) => opt.key === key);
  return found ? found.datasetId : "daily_revenue";
}

export function mapDatasetIdToFilterKey(
  datasetId: ProfileDatasetId,
): ProfileDatasetFilterKey {
  const found = PROFILE_DATASET_OPTIONS.find(
    (opt) => opt.datasetId === datasetId,
  );
  return found ? found.key : "D1";
}

export function getFreshnessSlaDisplay(status: FreshnessSlaStatus): {
  label: string;
  shortLabel: string;
  variant: "success" | "warning" | "danger" | "neutral";
} {
  switch (status) {
    case "WITHIN_SLA":
      return {
        label: "Đạt ngưỡng độ mới",
        shortLabel: "Đạt ngưỡng",
        variant: "success",
      };
    case "WARNING":
      return {
        label: "Sắp trễ hạn cập nhật",
        shortLabel: "Sắp trễ hạn",
        variant: "warning",
      };
    case "BREACHED":
      return {
        label: "Quá ngưỡng độ mới",
        shortLabel: "Quá hạn cập nhật",
        variant: "danger",
      };
    default:
      return {
        label: "Chưa có phiên chụp",
        shortLabel: "Chưa xuất bản",
        variant: "neutral",
      };
  }
}

export function getContractComplianceDisplay(
  status: ContractComplianceStatus,
): {
  label: string;
  variant: "success" | "danger" | "warning" | "neutral";
} {
  switch (status) {
    case "COMPLIANT":
      return { label: "Tuân thủ hợp đồng", variant: "success" };
    case "DRIFT_DETECTED":
      return { label: "Phát hiện lệch trường", variant: "danger" };
    case "THRESHOLD_BREACHED":
      return { label: "Vượt ngưỡng cho phép", variant: "warning" };
    default:
      return { label: "Chưa xuất bản tệp", variant: "neutral" };
  }
}

export function getContractStatusDisplay(status: ContractRecordStatus): {
  label: string;
  variant: "success" | "warning" | "neutral" | "danger";
} {
  switch (status) {
    case "ACTIVE":
      return { label: "Đang hiệu lực", variant: "success" };
    case "PROPOSED":
      return { label: "Chờ phê duyệt", variant: "warning" };
    case "SUPERSEDED":
      return { label: "Đã thay thế", variant: "neutral" };
    default:
      return { label: "Đã từ chối", variant: "danger" };
  }
}

export function getSuggestionStatusDisplay(status: SuggestionStatus): {
  label: string;
  variant: "warning" | "success" | "neutral";
} {
  switch (status) {
    case "APPROVED":
      return { label: "Đã phê duyệt", variant: "success" };
    case "DISMISSED":
      return { label: "Đã bỏ qua", variant: "neutral" };
    default:
      return { label: "Bản nháp chờ duyệt", variant: "warning" };
  }
}

export function getImpactReadinessVariant(
  status: ImpactReadinessStatus,
): "success" | "warning" | "danger" {
  switch (status) {
    case "READY":
      return "success";
    case "BLOCKED_GATE_OR_CONTRACT":
      return "danger";
    default:
      return "warning";
  }
}
