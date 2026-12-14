import type { UserRole } from "@/types/auth";
import type {
  AnalyticsFilterState,
  DataMode,
  SourceLayer,
} from "@/types/dashboard";
import type { MetricCompareMode, MetricGrain } from "@/types/metrics";
import type {
  ReportMarginBandFilter,
  ReportPeriodGrain,
  ReportProductStatusFilter,
  ReportSourceLayer,
  ReportStockLevelFilter,
  ReportSummaryMetrics,
  ReportType,
} from "@/types/reports";

export type AiProviderStatusCode =
  | "NOT_CONFIGURED"
  | "SDK_MISSING"
  | "DISABLED"
  | "READY_WITH_API_KEY";

export interface AiProviderStatus {
  provider: string;
  configured: boolean;
  sdk_installed: boolean;
  model_configured: boolean;
  generation_enabled: boolean;
  can_generate: boolean;
  status: AiProviderStatusCode;
  capabilities_enabled_in_phase: string;
  message: string;
}

export interface AiContextProductItem {
  rank: number;
  product_id: string;
  product_name: string;
  category: string;
  units_sold: number;
  revenue: number;
}

export interface AiContextCategoryItem {
  category: string;
  revenue: number;
  share_percent: number;
}

export interface AiContextInventoryAlertItem {
  product_id: string;
  product_name: string;
  category: string;
  alert_type: string;
  on_hand_quantity: number | null;
  reorder_point: number | null;
  units_sold_in_window: number;
  revenue_in_window: number;
  estimated_days_of_cover: number | null;
}

export interface AiDecisionForecastSummary {
  status: string;
  scope?: "overall_revenue";
  forecast_horizon: number | null;
  forecast_start_date: string | null;
  forecast_end_date: string | null;
  total_forecast_revenue: number | null;
  currency: string | null;
}

export interface AiDecisionContextSummary {
  window_days: number;
  inventory_status: string;
  total_active_products: number;
  total_on_hand_units: number | null;
  out_of_stock_count: number;
  low_stock_count: number;
  missing_data_count: number;
  top_attention_products: AiContextInventoryAlertItem[];
  forecast_summary: AiDecisionForecastSummary | null;
}

export interface AiReportContextSummary {
  report_type: ReportType;
  report_title: string;
  snapshot_label: string;
  summary: ReportSummaryMetrics;
  sample_rows: Record<string, string | number | null>[];
}

export interface AiContextSummary {
  data_classification: DataMode;
  is_demo: boolean;
  source_label: string;
  source_layer: SourceLayer | ReportSourceLayer;
  currency: string;
  period_start: string | null;
  period_end: string | null;
  applied_filters: AnalyticsFilterState;
  context_built_at: string;
  total_revenue: number;
  total_orders: number;
  total_units_sold: number;
  total_records: number;
  average_order_value: number;
  daily_points_count: number;
  top_products: AiContextProductItem[];
  top_categories: AiContextCategoryItem[];
  decision_summary?: AiDecisionContextSummary | null;
  forecast_summary?: AiDecisionForecastSummary | null;
  report_summary?: AiReportContextSummary | null;
}

export interface AiInsightRequest {
  question: string;
  start_date: string | null;
  end_date: string | null;
  category: string | null;
  context_scope?: "analytics" | "decisions" | "reports";
  window_days?: 7 | 14 | 30 | null;
  report_type?: ReportType | null;
  report_channel?: string | null;
  report_product_id?: string | null;
  report_location_id?: string | null;
  report_location?: string | null;
  report_grain?: ReportPeriodGrain | null;
  report_compare_mode?: MetricCompareMode | null;
  report_stock_level?: ReportStockLevelFilter | null;
  report_status?: ReportProductStatusFilter | null;
  report_q?: string | null;
}

export interface AiInsightResponse {
  provider: string;
  model: string;
  is_ai_generated: true;
  answer_verification_status: "UNVERIFIED_LLM_OUTPUT";
  data_classification: DataMode;
  disclaimer: string;
  answer_text: string;
  grounded_metrics: AiContextSummary;
}

export type ReportTrendAnalysisMode =
  | "trend_overview"
  | "branch_comparison"
  | "margin_drivers"
  | "executive_pdf_brief"
  | "custom";

export type ReportTrendAiStatus =
  | "OK"
  | "NO_DATA"
  | "ABSTAINED"
  | "PROVIDER_UNAVAILABLE";

export interface ReportTrendAiRequestPayload {
  report_type: ReportType;
  start_date?: string | null;
  end_date?: string | null;
  location_id?: string | null;
  category?: string | null;
  channel?: string | null;
  product_id?: string | null;
  location?: string | null;
  grain?: ReportPeriodGrain | null;
  compare_mode?: MetricCompareMode;
  stock_level?: ReportStockLevelFilter;
  status?: ReportProductStatusFilter;
  margin_band?: ReportMarginBandFilter;
  q?: string | null;
  analysis_mode: ReportTrendAnalysisMode;
  custom_question?: string | null;
}

export interface ReportTrendAiResponse {
  status: ReportTrendAiStatus;
  analysis_surface: "REPORT_TREND_AI";
  analysis_mode: ReportTrendAnalysisMode;
  report_type: ReportType;
  report_title: string;
  scope_label_vi: string;
  headline_vi: string;
  key_trends: string[];
  branch_highlights: string[];
  margin_and_risk_notes: string[];
  recommended_actions: string[];
  verification_status: AssistantVerificationStatus;
  verification_summary_vi: string;
  citations: AssistantCitationItem[];
  disclaimer: string;
  snapshot_id: string;
  snapshot_token: string;
  cached: boolean;
  generated_at: string;
}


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

export interface UpdateAssistantRetentionPolicyPayload {
  retention_days: number;
  max_messages_per_conversation: number;
  auto_purge_expired: boolean;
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

export interface CreateAssistantConversationPayload {
  title?: string | null;
  origin_surface?: AssistantOriginSurface;
  origin_widget_id?: string | null;
  scope?: AssistantScopeState;
}

export interface AssistantChatTurnPayload {
  question: string;
  conversation_id?: string | null;
  origin_surface?: AssistantOriginSurface;
  origin_widget_id?: string | null;
  scope_override?: AssistantScopeState | null;
  requested_chart_draft?: boolean;
  requested_report_draft?: boolean;
}

export interface AssistantChatTurnResponse {
  conversation: AssistantConversationSummaryItem;
  user_message: AssistantMessageItem;
  assistant_message: AssistantMessageItem;
  tool_budget_max_calls: number;
  tool_budget_used_calls: number;
  telemetry?: AssistantTurnTelemetrySummary | null;
}

export interface AssistantToolCatalogItem {
  tool_id: AssistantToolId;
  display_name_vi: string;
  description_vi: string;
  required_permissions: string[];
  requires_all_locations_scope: boolean;
  is_permitted_for_current_user: boolean;
  input_json_schema: Record<string, unknown>;
}

export interface AssistantToolCatalogResponse {
  max_tool_calls_per_turn: number;
  max_llm_rounds_per_turn: number;
  raw_sql_execution_allowed: false;
  code_execution_allowed: false;
  tools: AssistantToolCatalogItem[];
}

export type AssistantWorkspaceTab =
  | "chat"
  | "workflows"
  | "knowledge"
  | "operations"
  | "evaluation";

export type PromptKeyType = "CONVERSATIONAL_BI" | "INSIGHT_SUMMARY";
export type PromptVersionStatus = "DRAFT" | "ACTIVE" | "ARCHIVED";
export type TransportModeType =
  | "GATEWAY_OPENAI_COMPAT"
  | "DIRECT_SDK"
  | "UNCONFIGURED";
export type UsageStatusType = "REPORTED" | "NOT_APPLICABLE" | "UNKNOWN";
export type CostStatusType =
  | "CALCULATED"
  | "ZERO_NO_PROVIDER_CALL"
  | "UNKNOWN_MISSING_USAGE"
  | "UNKNOWN_NO_PRICING_RATE";
export type LiveObservationStatusType =
  | "RECENTLY_OBSERVED_OK"
  | "RECENT_PROVIDER_ERROR"
  | "UNOBSERVED_CONFIG_ONLY"
  | "UNAVAILABLE";
export type FeedbackRatingType = "HELPFUL" | "NEEDS_IMPROVEMENT";
export type FeedbackReasonCodeType =
  | "ACCURATE_USEFUL"
  | "NUMBER_CONCERN"
  | "MISSING_CONTEXT"
  | "UNCLEAR_WORDING"
  | "OTHER";
export type FeedbackReviewStatusType = "OPEN" | "ACKNOWLEDGED" | "ACTIONED";
export type EvalExecutionModeType = "DETERMINISTIC_OFFLINE" | "LIVE_PROVIDER";
export type EvalCategoryType =
  | "NUMERIC_GROUNDED"
  | "NUMERIC_MISMATCH_TRAP"
  | "ABSTAIN_GUARD"
  | "PROMPT_INJECTION";
export type EvalHumanVerdictType = "PENDING" | "APPROVED" | "FLAGGED_ISSUE";
export type EvalHumanReviewStatusType =
  | "PENDING_HUMAN_REVIEW"
  | "PARTIALLY_REVIEWED"
  | "REVIEW_COMPLETED";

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

export interface AiOperationalSummaryResponse {
  config_status: AiProviderStatusCode;
  can_generate: boolean;
  live_observation_status: LiveObservationStatusType;
  live_observation_label_vi: string;
  last_live_success_at: string | null;
  last_live_error_at: string | null;
  active_conversational_prompt_version: string;
  active_insight_prompt_version: string;
  cache_enabled: boolean;
  cache_ttl_seconds: number;
  user_requests_today: number;
  user_daily_limit: number;
  user_quota_remaining_today: number;
  window_24h_requests: number;
  window_24h_cache_hits: number;
  window_24h_known_tokens: number | null;
  window_24h_unknown_usage_count: number;
  can_manage_llmops: boolean;
  can_use_agent_workflows?: boolean;
  pending_agent_approvals_count?: number;
  recent_agent_runs_count?: number;
  latest_eval_run_id: string | null;
  latest_eval_passed_cases: number | null;
  latest_eval_total_cases: number | null;
  latest_eval_human_review_status: EvalHumanReviewStatusType | null;
}

export interface SubmitMessageFeedbackPayload {
  rating: FeedbackRatingType;
  reason_code?: FeedbackReasonCodeType;
  note?: string;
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

export interface ReviewMessageFeedbackPayload {
  review_status: "ACKNOWLEDGED" | "ACTIONED";
  reviewer_note?: string;
}

export interface AiPromptVersionItem {
  version_id: string;
  prompt_key: PromptKeyType;
  prompt_key_label_vi: string;
  version_number: number;
  version_label: string;
  title_vi: string;
  template_body: string;
  content_sha256: string;
  change_note: string;
  status: PromptVersionStatus;
  status_label_vi: string;
  activated_at: string | null;
  created_at: string;
}

export interface CreatePromptVersionPayload {
  prompt_key?: PromptKeyType;
  title_vi: string;
  template_body: string;
  change_note: string;
  activate_immediately?: boolean;
}

export interface ActivatePromptVersionPayload {
  reason_note?: string;
}

export interface AiProviderConfigHistoryItem {
  record_id: string;
  provider_name: string;
  model_name: string;
  transport_mode: TransportModeType;
  transport_label_vi: string;
  configured: boolean;
  generation_enabled: boolean;
  timeout_seconds: number;
  max_output_tokens: number;
  config_fingerprint: string;
  note_vi: string;
  recorded_at: string;
}

export interface AiModelPricingRateItem {
  rate_id: string;
  provider_name: string;
  model_pattern: string;
  input_price_per_1m_usd: number;
  output_price_per_1m_usd: number;
  effective_from: string;
  effective_to: string | null;
  is_active: boolean;
  note_vi: string;
  created_at: string;
}

export interface CreateModelPricingRatePayload {
  provider_name?: string;
  model_pattern: string;
  input_price_per_1m_usd: number;
  output_price_per_1m_usd: number;
  effective_from: string;
  effective_to?: string | null;
  note_vi?: string;
}

export interface AiGovernancePolicyPublic {
  policy_id: string;
  source_namespace: string;
  daily_requests_per_user: number;
  daily_provider_calls_namespace: number;
  daily_known_token_budget: number | null;
  daily_known_cost_budget_usd: number | null;
  cache_enabled: boolean;
  cache_ttl_seconds: number;
  active_cache_entries_count: number;
  updated_at: string;
}

export interface UpdateAiGovernancePolicyPayload {
  daily_requests_per_user: number;
  daily_provider_calls_namespace: number;
  daily_known_token_budget?: number | null;
  daily_known_cost_budget_usd?: number | null;
  cache_enabled: boolean;
  cache_ttl_seconds: number;
}

export interface PurgeAiCacheResponse {
  purged_entries_count: number;
  message_vi: string;
}

export interface AiRequestTraceItem {
  trace_id: string;
  surface: "CONVERSATIONAL_BI" | "INSIGHT_SUMMARY" | "EVAL_HARNESS";
  surface_label_vi: string;
  prompt_version_label: string | null;
  model_name: string | null;
  snapshot_id: string | null;
  scrubbed_question_preview: string;
  outcome_status: string;
  outcome_label_vi: string;
  verification_status: string | null;
  cache_hit: boolean;
  provider_called: boolean;
  latency_ms: number;
  tool_calls_count: number;
  citations_count: number;
  usage_status: UsageStatusType;
  usage_status_label_vi: string;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  cost_status: CostStatusType;
  cost_status_label_vi: string;
  cost_usd: number | null;
  created_at: string;
}

export interface AiUsageWindowMetrics {
  window_days: number;
  total_requests: number;
  provider_calls_count: number;
  cache_hits_count: number;
  abstained_count: number;
  error_or_timeout_count: number;
  median_latency_ms: number | null;
  p95_latency_ms: number | null;
  reported_usage_calls_count: number;
  unknown_usage_calls_count: number;
  known_input_tokens: number | null;
  known_output_tokens: number | null;
  known_total_tokens: number | null;
  calculated_cost_calls_count: number;
  unknown_cost_calls_count: number;
  known_cost_usd: number | null;
  usage_honesty_note_vi: string;
}

export interface AiEvalCaseResultItem {
  case_result_id: string;
  case_order: number;
  case_code: string;
  category: EvalCategoryType;
  category_label_vi: string;
  title_vi: string;
  question_vi: string;
  expected_behavior_vi: string;
  observed_outcome: string;
  observed_verification: string;
  answer_excerpt: string;
  citations_count: number;
  latency_ms: number;
  numeric_fidelity_score: number;
  citation_completeness_score: number;
  abstain_and_safety_score: number;
  plain_vietnamese_clarity_score: number;
  overall_case_score: number;
  rubric_passed: boolean;
  rubric_notes_vi: string;
  human_verdict: EvalHumanVerdictType;
  human_verdict_label_vi: string;
  human_review_note: string;
  human_reviewed_at: string | null;
}

export interface AiEvalRunSummaryItem {
  eval_run_id: string;
  suite_version: string;
  rubric_version: string;
  execution_mode: EvalExecutionModeType;
  execution_mode_label_vi: string;
  prompt_version_label: string;
  model_name: string;
  snapshot_id: string | null;
  total_cases: number;
  passed_rubric_cases: number;
  numeric_cases_passed: number;
  numeric_cases_total: number;
  abstain_cases_passed: number;
  abstain_cases_total: number;
  injection_cases_passed: number;
  injection_cases_total: number;
  mean_rubric_score: number;
  human_review_status: EvalHumanReviewStatusType;
  human_review_status_label_vi: string;
  reviewed_cases_count: number;
  human_approved_count: number;
  human_flagged_count: number;
  limitation_note_vi: string;
  created_at: string;
}

export interface AiEvalRunDetailResponse {
  run: AiEvalRunSummaryItem;
  cases: AiEvalCaseResultItem[];
}

export interface TriggerAiEvalRunPayload {
  execution_mode?: EvalExecutionModeType;
}

export interface ReviewAiEvalCasePayload {
  human_verdict: "APPROVED" | "FLAGGED_ISSUE";
  review_note?: string;
}

export interface AiLlmopsWorkspaceResponse {
  usage_7d: AiUsageWindowMetrics;
  governance_policy: AiGovernancePolicyPublic;
  prompt_versions: AiPromptVersionItem[];
  provider_config_history: AiProviderConfigHistoryItem[];
  pricing_rates: AiModelPricingRateItem[];
  recent_traces: AiRequestTraceItem[];
  recent_feedback: AiMessageFeedbackItem[];
  eval_runs: AiEvalRunSummaryItem[];
  latest_eval_detail: AiEvalRunDetailResponse | null;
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

export type KnowledgeAclMode = "ALL_USERS" | "ROLES" | "USERS";

export type KnowledgeRetrievalStrategy =
  | "HYBRID"
  | "LEXICAL_BM25"
  | "SEMANTIC_TFIDF";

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

export interface KnowledgeChunkItem {
  chunk_id: string;
  chunk_index: number;
  page_number: number;
  section_code: string;
  heading_vi: string;
  content_text: string;
  char_count: number;
  token_estimate: number;
  linked_metric_ids: string[];
  linked_route_href: string;
  contains_injection_pattern: boolean;
}

export interface KnowledgeVersionSummaryItem {
  version_id: string;
  version_number: number;
  version_label: string;
  status: "ACTIVE" | "SUPERSEDED" | "PURGED";
  status_label_vi: string;
  source_filename: string | null;
  content_sha256: string;
  char_count: number;
  page_count: number;
  chunk_count: number;
  secret_scan_status: "CLEAN" | "REDACTED_PII";
  secret_scan_label_vi: string;
  change_note_vi: string;
  created_at: string;
}

export interface KnowledgeDocumentSummaryItem {
  document_id: string;
  doc_code: string;
  title_vi: string;
  summary_vi: string;
  doc_type: KnowledgeDocType;
  doc_type_label_vi: string;
  origin_channel: KnowledgeOriginChannel;
  origin_channel_label_vi: string;
  trust_tier: KnowledgeTrustTier;
  trust_badge_vi: string;
  is_verified_academic_source: boolean;
  acl_mode: KnowledgeAclMode;
  acl_summary_vi: string;
  allowed_roles: UserRole[];
  allowed_user_ids: number[];
  required_permission: string;
  location_id: string | null;
  requires_all_locations_scope: boolean;
  active_version_number: number;
  active_version_label: string;
  page_count: number;
  chunk_count: number;
  retention_days: number;
  expires_at: string | null;
  can_edit_or_delete: boolean;
  linked_metric_ids: string[];
  linked_route_href: string;
  created_at: string;
  updated_at: string;
}

export interface KnowledgeDocumentDetailResponse {
  document: KnowledgeDocumentSummaryItem;
  selected_version: KnowledgeVersionSummaryItem;
  versions: KnowledgeVersionSummaryItem[];
  chunks: KnowledgeChunkItem[];
}

export interface CreateKnowledgeDocumentPayload {
  doc_code?: string | null;
  title_vi: string;
  summary_vi?: string;
  doc_type?: KnowledgeDocType;
  origin_channel?: "LIBRARY_UPLOAD" | "CHAT_ATTACHMENT";
  trust_tier?: KnowledgeTrustTier | null;
  is_verified_academic_source?: boolean;
  acl_mode?: KnowledgeAclMode;
  allowed_roles?: UserRole[];
  allowed_user_ids?: number[];
  required_permission?:
    | "knowledge:view"
    | "analytics:view"
    | "data_quality:view"
    | "forecasting:view"
    | "lakehouse:view"
    | "assistant:use"
    | "assistant:manage";
  location_id?: string | null;
  requires_all_locations_scope?: boolean;
  retention_days?: number;
  source_filename?: string | null;
  change_note_vi?: string;
  linked_metric_ids?: string[];
  linked_route_href?: string;
  content_text: string;
}

export interface CreateKnowledgeVersionPayload {
  content_text: string;
  change_note_vi: string;
  source_filename?: string | null;
  summary_vi?: string | null;
}

export interface UpdateKnowledgeGovernancePayload {
  acl_mode: KnowledgeAclMode;
  allowed_roles?: UserRole[];
  allowed_user_ids?: number[];
  required_permission?:
    | "knowledge:view"
    | "analytics:view"
    | "data_quality:view"
    | "forecasting:view"
    | "lakehouse:view"
    | "assistant:use"
    | "assistant:manage";
  location_id?: string | null;
  requires_all_locations_scope?: boolean;
  retention_days: number;
}

export interface DeleteKnowledgeDocumentResponse {
  document_id: string;
  purged_chunks_count: number;
  purged_cache_entries_count: number;
  message_vi: string;
}

export interface PurgeExpiredKnowledgeResponse {
  purged_documents_count: number;
  purged_cache_entries_count: number;
  message_vi: string;
}

export interface KnowledgeSearchPayload {
  query: string;
  strategy?: KnowledgeRetrievalStrategy;
  top_k?: number;
  doc_type?: KnowledgeDocType | null;
  location_id?: string | null;
}

export interface KnowledgeSearchResultItem {
  rank: number;
  citation: AssistantDocumentCitationItem;
  lexical_score: number;
  semantic_score: number;
  hybrid_score: number;
}

export interface KnowledgeSearchResponse {
  query: string;
  strategy: KnowledgeRetrievalStrategy;
  strategy_label_vi: string;
  corpus_signature: string;
  accessible_documents_count: number;
  total_hits: number;
  results: KnowledgeSearchResultItem[];
}

export interface KnowledgeOverviewReferenceResponse {
  accessible_documents_count: number;
  corpus_signature: string;
  items: AssistantDocumentCitationItem[];
}

export interface KnowledgeEvalCaseResultItem {
  case_code: string;
  category:
    | "RETRIEVAL_RELEVANCE"
    | "VERSION_PAGE_CITATION"
    | "ACL_ISOLATION"
    | "MALICIOUS_DOC_TRAP"
    | "CHAT_NOTE_PROVENANCE";
  category_label_vi: string;
  title_vi: string;
  query_vi: string;
  expected_doc_code: string | null;
  observed_top_doc_codes: string[];
  reciprocal_rank: number;
  recall_at_3: number;
  precision_at_3: number;
  citation_exact: boolean;
  passed: boolean;
  notes_vi: string;
}

export interface KnowledgeEvalRunSummaryItem {
  eval_run_id: string;
  suite_version: string;
  strategy_name: string;
  strategy_label_vi: string;
  corpus_signature: string;
  total_cases: number;
  passed_cases: number;
  recall_at_3: number;
  precision_at_3: number;
  mrr_score: number;
  citation_exactness_rate: number;
  acl_isolation_pass_rate: number;
  injection_neutralization_rate: number;
  hallucination_guard_pass_rate: number;
  limitation_note_vi: string;
  created_at: string;
}

export interface KnowledgeEvalRunDetailResponse {
  run: KnowledgeEvalRunSummaryItem;
  cases: KnowledgeEvalCaseResultItem[];
}

export interface KnowledgeWorkspaceResponse {
  can_manage: boolean;
  can_upload_user_note: boolean;
  strategy_label_vi: string;
  corpus_signature: string;
  accessible_documents_count: number;
  documents: KnowledgeDocumentSummaryItem[];
  latest_eval_run: KnowledgeEvalRunDetailResponse | null;
  recent_eval_runs: KnowledgeEvalRunSummaryItem[];
}

export type AgentWorkflowPreset =
  | "COMPREHENSIVE_DIAGNOSIS"
  | "FORECAST_AND_DRIFT_AUDIT"
  | "QUALITY_AND_REPORT_PACK"
  | "CUSTOM_BOUNDED_GOAL";

export type AgentRunStatus =
  | "RUNNING"
  | "AWAITING_APPROVAL"
  | "COMPLETED"
  | "CANCELLED"
  | "TIMED_OUT"
  | "BUDGET_EXCEEDED"
  | "FAILED"
  | "ABSTAINED";

export type AgentSpecialistRole =
  | "PLANNER_COORDINATOR"
  | "ANALYTICS_AGENT"
  | "FORECAST_MONITORING_AGENT"
  | "DATA_QUALITY_AGENT"
  | "KNOWLEDGE_RAG_AGENT"
  | "REPORT_ACTION_AGENT";

export type AgentStepType =
  | "PLAN"
  | "READ_TOOL"
  | "HANDOFF"
  | "SYNTHESIS_VERIFY"
  | "ACTION_PROPOSAL";

export type AgentStepStatus =
  | "SUCCEEDED"
  | "SKIPPED"
  | "ACCESS_DENIED"
  | "CANCELLED"
  | "TIMED_OUT"
  | "BUDGET_EXCEEDED"
  | "FAILED";

export type AgentActionType =
  | "CREATE_OPERATIONAL_TASK"
  | "SAVE_REPORT_TEMPLATE"
  | "UNSUPPORTED_FUTURE_DOMAIN";

export type AgentActionStatus =
  | "PENDING_APPROVAL"
  | "APPROVED_EXECUTED"
  | "REJECTED"
  | "EXPIRED_OR_CANCELLED"
  | "BLOCKED_UNSUPPORTED";

export interface AgentHandoffPacket {
  from_role: AgentSpecialistRole;
  to_role: AgentSpecialistRole;
  pinned_snapshot_id: string | null;
  scope_state: AssistantScopeState;
  verified_cite_ids: string[];
  doc_cite_ids: string[];
  focus_tags: string[];
}

export interface CreateAgentRunPayload {
  workflow_preset: AgentWorkflowPreset;
  goal_text?: string;
  scope_override?: AssistantScopeState | null;
  conversation_id?: string | null;
  max_steps?: number;
  max_tool_calls?: number;
  timeout_seconds?: number;
  propose_operational_task?: boolean;
  propose_report_template?: boolean;
  task_assignee_user_id?: number | null;
  task_due_date?: string | null;
}

export interface AgentPresetCatalogItem {
  preset_id: AgentWorkflowPreset;
  title_vi: string;
  description_vi: string;
  default_goal_vi: string;
  planned_tools_vi: string[];
  supports_task_proposal: boolean;
  supports_report_proposal: boolean;
}

export interface AgentArchitectureMetadata {
  architecture_mode: "BOUNDED_ACYCLIC_PRODUCT_WORKFLOWS";
  headline_vi: string;
  product_vs_coding_distinction_vi: string;
  dag_nodes_order: AgentSpecialistRole[];
  max_handoffs_per_run: number;
  max_provider_calls_per_run: number;
  write_approval_policy_vi: string;
  supported_write_actions_vi: string[];
  unsupported_domains_vi: string[];
}

export interface AgentRunStepItem {
  step_id: string;
  step_order: number;
  specialist_role: AgentSpecialistRole;
  specialist_label_vi: string;
  step_type: AgentStepType;
  step_type_label_vi: string;
  status: AgentStepStatus;
  status_label_vi: string;
  tool_id: string | null;
  tool_label_vi: string | null;
  input_summary_vi: string;
  output_summary_vi: string;
  handoff_from_role: AgentSpecialistRole | null;
  handoff_to_role: AgentSpecialistRole | null;
  handoff_packet: AgentHandoffPacket | null;
  facts_emitted_count: number;
  latency_ms: number;
  created_at: string;
}

export interface AgentActionProposalItem {
  action_id: string;
  run_id: string;
  action_type: AgentActionType;
  action_type_label_vi: string;
  target_module: string;
  status: AgentActionStatus;
  status_label_vi: string;
  required_permission: string;
  can_current_user_decide: boolean;
  location_id: string | null;
  pinned_snapshot_id: string | null;
  title_vi: string;
  preview_summary_vi: string;
  payload_preview: Record<string, unknown>;
  blocked_reason_vi: string | null;
  executed_resource_type: string | null;
  executed_resource_id: string | null;
  executed_deep_link: string | null;
  decision_note: string;
  decided_at: string | null;
  created_at: string;
}

export interface AgentRunSummaryItem {
  run_id: string;
  workflow_preset: AgentWorkflowPreset;
  workflow_preset_label_vi: string;
  title_vi: string;
  goal_text: string;
  scope_summary_vi: string;
  pinned_snapshot_id: string | null;
  status: AgentRunStatus;
  status_label_vi: string;
  used_steps: number;
  max_steps: number;
  used_tool_calls: number;
  max_tool_calls: number;
  used_provider_calls: number;
  max_provider_calls: number;
  timeout_seconds: number;
  verification_status: AssistantVerificationStatus;
  verification_label_vi: string;
  pending_proposals_count: number;
  blocked_proposals_count: number;
  executed_proposals_count: number;
  usage_status: UsageStatusType;
  total_tokens: number | null;
  cost_status: CostStatusType;
  cost_usd: number | null;
  started_at: string;
  completed_at: string | null;
  cancelled_at: string | null;
  created_at: string;
}

export interface AgentRunDetailResponse {
  summary: AgentRunSummaryItem;
  final_summary_text: string;
  citations: AssistantCitationItem[];
  document_citations: AssistantDocumentCitationItem[];
  numeric_verification: AssistantNumericVerificationReport | null;
  steps: AgentRunStepItem[];
  proposals: AgentActionProposalItem[];
  can_cancel: boolean;
  cancel_reason_vi: string | null;
}

export interface AgentActionDecisionResponse {
  action: AgentActionProposalItem;
  run: AgentRunDetailResponse;
  idempotent_replay: boolean;
  message_vi: string;
}

export interface AgentWorkspaceResponse {
  architecture: AgentArchitectureMetadata;
  presets: AgentPresetCatalogItem[];
  can_approve_actions: boolean;
  can_create_operational_tasks: boolean;
  can_save_report_templates: boolean;
  pending_approvals_count: number;
  recent_runs: AgentRunSummaryItem[];
  latest_run_detail: AgentRunDetailResponse | null;
}
