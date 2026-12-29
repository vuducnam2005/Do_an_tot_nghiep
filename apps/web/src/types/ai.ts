import type { DataMode } from "@/types/dashboard";
import type { MetricCompareMode, MetricGrain } from "@/types/metrics";
import type { ReportType } from "@/types/reports";

export type AssistantOriginSurface =
  | "assistant"
  | "dashboard"
  | "analytics"
  | "reports"
  | "forecasting"
  | "quality";

export type AssistantToolId =
  | "query_semantic_metrics"
  | "query_deep_analytics_breakdown"
  | "preview_business_report"
  | "query_scoped_forecast"
  | "query_data_quality_and_source_trust"
  | "search_governed_knowledge_docs"
  | "query_forecast_and_anomaly_monitoring"
  | "query_customer_segments_overview"
  | "query_marketing_campaigns_overview"
  | "query_product_recommendations_overview"
  | "query_causal_impact_overview"
  | "query_open_decisions"
  | "query_profitability_overview"
  | "analyze_business_health";

export type AssistantToolCallStatus =
  | "SUCCEEDED"
  | "EMPTY_DATA"
  | "ACCESS_DENIED"
  | "BUDGET_EXCEEDED"
  | "TOOL_NOT_ALLOWLISTED"
  | "VALIDATION_FAILED"
  | "SOURCE_MISMATCH"
  | "UNAVAILABLE";

export type AssistantTurnOutcomeStatus =
  | "USER_INPUT"
  | "ANSWERED"
  | "ABSTAINED";

export type AssistantVerificationStatus =
  | "NOT_APPLICABLE"
  | "VERIFIED_GROUNDED"
  | "PARTIAL_UNVERIFIED"
  | "NUMERIC_MISMATCH_BLOCKED"
  | "ABSTAINED_INSUFFICIENT_EVIDENCE";

export type AssistantChartType = "line" | "bar";
export type AssistantChartUnit = "VND" | "ORDERS" | "UNITS" | "PERCENT";

export interface AssistantScopeState {
  start_date?: string | null;
  end_date?: string | null;
  category?: string | null;
  product_id?: string | null;
  channel?: string | null;
  location_id?: string | null;
  grain?: MetricGrain;
  compare_mode?: MetricCompareMode;
  report_type?: ReportType | null;
  forecast_horizon?: 7 | 14 | 30;
}

export interface AssistantCitationItem {
  cite_id: string;
  fact_id: string;
  source_tool: AssistantToolId;
  source_tool_label_vi: string;
  label_vi: string;
  formatted_value: string;
  raw_value: number | null;
  unit: string;
  currency: string | null;
  period_label: string | null;
  scope_label_vi: string;
  snapshot_id: string | null;
  deep_link_href: string;
}

export interface AssistantToolCallAudit {
  call_index: number;
  tool_id: string;
  tool_label_vi: string;
  status: AssistantToolCallStatus;
  arguments_summary_vi: string;
  snapshot_id: string | null;
  facts_emitted_count: number;
  note_vi: string | null;
}

export interface AssistantNumericClaimCheck {
  raw_token: string;
  parsed_value: number;
  detected_kind: "currency" | "percent" | "count";
  matched: boolean;
  matched_cite_id: string | null;
  matched_label_vi: string | null;
}

export interface AssistantNumericVerificationReport {
  verifier_version: string;
  provider_text_length_valid: boolean;
  checked_claims_count: number;
  matched_claims_count: number;
  unmatched_claims: string[];
  claims_detail: AssistantNumericClaimCheck[];
  abstain_code: string | null;
  summary_vi: string;
}

export interface AssistantChartPoint {
  label: string;
  primary_value: number;
  comparison_value: number | null;
  lower_bound: number | null;
  upper_bound: number | null;
}

export interface AssistantChartDraft {
  chart_type: AssistantChartType;
  title_vi: string;
  subtitle_vi: string;
  primary_series_label_vi: string;
  comparison_series_label_vi: string | null;
  unit: AssistantChartUnit;
  currency: string | null;
  snapshot_id: string | null;
  deep_link_href: string;
  points: AssistantChartPoint[];
}

export interface AssistantReportDraftColumn {
  key: string;
  label_vi: string;
  align: "left" | "right";
}

export interface AssistantReportDraft {
  report_type: ReportType;
  title_vi: string;
  subtitle_vi: string;
  applied_filters_summary_vi: string;
  snapshot_label: string;
  snapshot_id: string | null;
  total_rows: number;
  columns: AssistantReportDraftColumn[];
  preview_rows: Record<string, string | number | null>[];
  supported_formats: ("xlsx" | "csv" | "pdf")[];
  can_save_template: boolean;
  suggested_template_name: string;
  template_payload: Record<string, unknown>;
  deep_link_href: string;
}

export interface AssistantMessageItem {
  message_id: string;
  turn_index: number;
  role: "user" | "assistant";
  content_text: string;
  outcome_status: AssistantTurnOutcomeStatus;
  verification_status: AssistantVerificationStatus;
  verification_label_vi: string;
  provider_name: string | null;
  model_name: string | null;
  data_classification: DataMode | null;
  disclaimer_text: string | null;
  scope_snapshot: Required<AssistantScopeState>;
  tool_calls: AssistantToolCallAudit[];
  citations: AssistantCitationItem[];
  document_citations?: AssistantDocumentCitationItem[];
  numeric_verification: AssistantNumericVerificationReport | null;
  chart_draft: AssistantChartDraft | null;
  report_draft: AssistantReportDraft | null;
  follow_up_suggestions: string[];
  feedback?: AiMessageFeedbackItem | null;
  created_at: string;
}

export interface AssistantConversationSummaryItem {
  conversation_id: string;
  title: string;
  origin_surface: AssistantOriginSurface;
  origin_surface_label_vi: string;
  origin_widget_id: string | null;
  scope: Required<AssistantScopeState>;
  scope_summary_text: string;
  pinned_snapshot_id: string | null;
  message_count: number;
  expires_at: string;
  last_message_at: string;
  created_at: string;
}

export interface AssistantRetentionPolicyPublic {
  policy_id: string;
  source_namespace: string;
  retention_days: number;
  max_messages_per_conversation: number;
  auto_purge_expired: boolean;
  can_manage: boolean;
  updated_at: string;
}

export interface AssistantConversationListResponse {
  retention_policy: AssistantRetentionPolicyPublic;
  items: AssistantConversationSummaryItem[];
}

export interface AssistantConversationDetailResponse {
  conversation: AssistantConversationSummaryItem;
  retention_policy: AssistantRetentionPolicyPublic;
  messages: AssistantMessageItem[];
}

export type UsageStatusType = "REPORTED" | "NOT_APPLICABLE" | "UNKNOWN";
export type CostStatusType =
  | "CALCULATED"
  | "ZERO_NO_PROVIDER_CALL"
  | "UNKNOWN_MISSING_USAGE"
  | "UNKNOWN_NO_PRICING_RATE";
export type FeedbackRatingType = "HELPFUL" | "NEEDS_IMPROVEMENT";
export type FeedbackReasonCodeType =
  | "ACCURATE_USEFUL"
  | "NUMBER_CONCERN"
  | "MISSING_CONTEXT"
  | "UNCLEAR_WORDING"
  | "OTHER";
export type FeedbackReviewStatusType = "OPEN" | "ACKNOWLEDGED" | "ACTIONED";
export interface AssistantTurnTelemetrySummary {
  trace_id: string | null;
  prompt_version_label: string;
  cache_hit: boolean;
  latency_ms: number;
  usage_status: UsageStatusType;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  cost_status: CostStatusType;
  cost_usd: number | null;
}

export interface AiMessageFeedbackItem {
  feedback_id: string;
  message_id: string;
  rating: FeedbackRatingType;
  rating_label_vi: string;
  reason_code: FeedbackReasonCodeType;
  reason_label_vi: string;
  scrubbed_note: string;
  review_status: FeedbackReviewStatusType;
  review_status_label_vi: string;
  reviewer_note: string;
  reviewed_at: string | null;
  created_at: string;
  updated_at: string;
}

export type KnowledgeDocType =
  | "METRIC_DICTIONARY"
  | "DATASET_CATALOG"
  | "QUALITY_GOVERNANCE"
  | "REPORT_SOP"
  | "FORECAST_GUIDE"
  | "BRANCH_SOP"
  | "USER_UPLOADED_NOTE";

export type KnowledgeOriginChannel =
  | "SYSTEM_SEEDED"
  | "LIBRARY_UPLOAD"
  | "CHAT_ATTACHMENT";

export type KnowledgeTrustTier =
  | "GOVERNED_SYSTEM_SOURCE"
  | "INTERNAL_OPERATIONAL_DOC"
  | "UNVERIFIED_USER_UPLOAD";

export interface AssistantDocumentCitationItem {
  doc_cite_id: string;
  document_id: string;
  doc_code: string;
  title_vi: string;
  doc_type: KnowledgeDocType;
  doc_type_label_vi: string;
  origin_channel: KnowledgeOriginChannel;
  trust_tier: KnowledgeTrustTier;
  trust_badge_vi: string;
  is_verified_academic_source: boolean;
  version_id: string;
  version_number: number;
  version_label: string;
  chunk_id: string;
  chunk_index: number;
  page_number: number;
  section_code: string;
  heading_vi: string;
  excerpt_text: string;
  relevance_score: number;
  linked_metric_ids: string[];
  linked_route_href: string;
  deep_link_href: string;
  quarantined_injection_warning_vi: string | null;
}

