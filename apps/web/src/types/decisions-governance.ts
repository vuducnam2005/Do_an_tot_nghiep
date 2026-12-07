import type { WindowDays } from "@/types/recommendations";

export type DecisionProposalType =
  | "PRICE_ADJUSTMENT"
  | "ASSORTMENT_FOCUS"
  | "TARGET_PACING_RECOVERY"
  | "DATA_HYGIENE_ACTION"
  | "STOCK_REPLENISHMENT_ADVISORY"
  | "PROMOTION_CAMPAIGN_ADVISORY";

export type DecisionProposalStatus =
  | "DRAFT"
  | "PENDING_APPROVAL"
  | "APPROVED"
  | "REJECTED"
  | "SUPERSEDED"
  | "CANCELLED";

export type DecisionExecutionMode =
  | "MANUAL_TASK_EXECUTION"
  | "DRAFT_ONLY_UNSUPPORTED_DOMAIN";

export type DecisionPriorityTier =
  | "P1_CRITICAL"
  | "P2_HIGH"
  | "P3_MODERATE";

export type DecisionRiskLevel = "LOW" | "MEDIUM" | "HIGH";

export type DecisionExecutionStatus =
  | "NOT_STARTED"
  | "PARTIALLY_EXECUTED"
  | "EXECUTED_AS_PLANNED"
  | "DEVIATED"
  | "CANCELLED";

export type DecisionEvaluationStatus =
  | "AWAITING_OUTCOME_WINDOW"
  | "PARTIAL_WINDOW_OBSERVED"
  | "OBSERVATIONAL_READY"
  | "INSUFFICIENT_EVIDENCE";

export type DecisionOutcomeVerdict =
  | "POSITIVE_OBSERVED"
  | "NEUTRAL_OR_MIXED"
  | "NEGATIVE_OBSERVED"
  | "PENDING_OBSERVATION"
  | "INCONCLUSIVE";

export type DecisionConfounderCode =
  | "CALENDAR_HOLIDAY_OR_CLOSED_DAY"
  | "INCOMPLETE_OBSERVED_DAYS"
  | "NO_SALES_CONTROL_GROUP"
  | "EXTERNAL_PROMOTION_OVERLAP"
  | "SEASONALITY_SHIFT"
  | "COMPETITOR_OR_PRICING_CHANGE"
  | "SUPPLY_DISRUPTION"
  | "DATA_SYNC_DELAY"
  | "STORE_EVENT";

export interface DecisionScopeFilters {
  location_id?: string | null;
  category?: string | null;
  external_product_id?: string | null;
  window_days: WindowDays;
}

export interface DecisionRankingBreakdown {
  formula_version: "decision-rank-v1.0";
  impact_score: number;
  urgency_score: number;
  evidence_completeness_score: number;
  risk_penalty: number;
  priority_score: number;
  priority_tier: DecisionPriorityTier;
  risk_level: DecisionRiskLevel;
  formula_expression_vi: string;
  is_probability_of_success: false;
  constraints: string[];
  missing_cogs_margin_constraint: boolean;
  missing_supply_lead_time_constraint: boolean;
}

export interface DecisionEvidenceBundle {
  snapshot_id: string | null;
  source_fingerprint: string | null;
  window_days: WindowDays;
  baseline_revenue_vnd: number;
  baseline_orders: number;
  baseline_units: number;
  observed_days: number;
  alert_target_key: string | null;
  alert_type: string | null;
  alert_severity: string | null;
  on_hand_quantity: number | null;
  reorder_point: number | null;
  estimated_days_of_cover: number | null;
  linked_scenario_id: string | null;
  linked_scenario_name: string | null;
  linked_scenario_version: number | null;
  linked_scenario_projected_revenue_vnd: number | null;
  linked_scenario_delta_pct: number | null;
  linked_target_id: string | null;
  linked_target_title: string | null;
  linked_target_revenue_vnd: number | null;
  evidence_notes_vi: string[];
}

export interface DecisionActionPlan {
  execution_mode: DecisionExecutionMode;
  summary_vi: string;
  steps_vi: string[];
  capability_ready: boolean;
  blocking_reason_vi: string | null;
}

export interface DecisionProposalVersionItem {
  version_id: string;
  version_number: number;
  pinned_snapshot_id: string | null;
  pinned_source_fingerprint: string | null;
  scope_filters: DecisionScopeFilters;
  evidence_bundle: DecisionEvidenceBundle;
  ranking_score: DecisionRankingBreakdown;
  action_plan: DecisionActionPlan;
  change_note: string | null;
  created_by_username: string | null;
  created_at: string;
}

export interface DecisionAuditEventItem {
  event_id: string;
  proposal_version_number: number;
  event_type: string;
  actor_username: string | null;
  actor_display_name: string | null;
  previous_status: string | null;
  new_status: string | null;
  note: string | null;
  created_at: string;
}

export interface DecisionConfounderItem {
  code: DecisionConfounderCode;
  label_vi: string;
  source: "AUTO_DETECTED" | "USER_RECORDED";
  detail_vi: string;
}

export interface DecisionWindowMetrics {
  start_date: string;
  end_date: string;
  expected_days: number;
  observed_days: number;
  revenue_vnd: number;
  orders_count: number;
  units_sold: number;
  aov_vnd: number | null;
}

export interface DecisionOutcomeDeltaSummary {
  revenue_delta_vnd: number;
  revenue_delta_pct: number | null;
  orders_delta: number;
  orders_delta_pct: number | null;
  units_delta: number;
  units_delta_pct: number | null;
  aov_delta_vnd: number | null;
  scenario_expected_delta_pct: number | null;
  target_revenue_vnd: number | null;
  comparison_note_vi: string;
}

export interface DecisionOutcomeEvaluationItem {
  outcome_id: string;
  proposal_id: string;
  proposal_version_number: number;
  execution_status: DecisionExecutionStatus;
  adherence_pct: number;
  window_days: WindowDays;
  evaluation_status: DecisionEvaluationStatus;
  evaluated_snapshot_id: string | null;
  metrics_before: DecisionWindowMetrics;
  metrics_after: DecisionWindowMetrics;
  delta_summary: DecisionOutcomeDeltaSummary;
  attribution_type: "OBSERVATIONAL_BEFORE_AFTER_ONLY";
  causal_claim_allowed: false;
  causal_design_status: "DEFERRED_TO_CAUSAL_64";
  causal_disclosure_vi: string;
  confounders: DecisionConfounderItem[];
  outcome_verdict: DecisionOutcomeVerdict;
  feedback_summary: string | null;
  lessons_learned: string | null;
  evaluated_by_username: string | null;
  evaluated_at: string;
}

export interface DecisionProposalSummaryItem {
  proposal_id: string;
  proposal_code: string;
  title: string;
  summary: string | null;
  proposal_type: DecisionProposalType;
  status: DecisionProposalStatus;
  execution_mode: DecisionExecutionMode;
  scope_mode: "ALL_LOCATIONS" | "SCOPED";
  location_id: string | null;
  location_name: string | null;
  scope_summary_vi: string;
  current_version: number;
  pinned_snapshot_id: string | null;
  active_snapshot_id: string | null;
  is_evidence_stale: boolean;
  priority_score: number;
  priority_tier: DecisionPriorityTier;
  risk_level: DecisionRiskLevel;
  proposer_username: string | null;
  proposer_display_name: string | null;
  assignee_user_id: number | null;
  assignee_username: string | null;
  assignee_display_name: string | null;
  decided_by_display_name: string | null;
  decided_at: string | null;
  decision_reason: string | null;
  due_date: string | null;
  linked_scenario_id: string | null;
  linked_target_id: string | null;
  linked_task_id: string | null;
  linked_task_status: string | null;
  action_executed_at: string | null;
  has_outcome: boolean;
  outcome_verdict: DecisionOutcomeVerdict | null;
  outcome_evaluated_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface DecisionProposalDetailResponse {
  proposal: DecisionProposalSummaryItem;
  active_version: DecisionProposalVersionItem;
  versions: DecisionProposalVersionItem[];
  audit_events: DecisionAuditEventItem[];
  outcome: DecisionOutcomeEvaluationItem | null;
  stale_evidence_warning_vi: string | null;
  acknowledge_vs_approval_note_vi: string;
}

export interface DecisionAssigneeOption {
  user_id: number;
  username: string;
  display_name: string;
  role: string;
  location_access_mode: string;
}

export interface DecisionScenarioOption {
  scenario_id: string;
  scenario_name: string;
  current_version: number;
  scope_summary_vi: string;
  base_projected_revenue_vnd: number;
}

export interface DecisionTargetOption {
  target_id: string;
  title: string;
  period_start: string;
  period_end: string;
  target_revenue_vnd: number;
  location_id: string | null;
}

export interface DecisionWorkspaceResponse {
  source_namespace: string;
  active_snapshot_id: string | null;
  can_propose: boolean;
  can_approve: boolean;
  can_manage_tasks: boolean;
  acknowledge_vs_approval_note_vi: string;
  pending_approval_count: number;
  approved_count: number;
  outcomes_recorded_count: number;
  proposals: DecisionProposalSummaryItem[];
  assignee_options: DecisionAssigneeOption[];
  scenario_options: DecisionScenarioOption[];
  target_options: DecisionTargetOption[];
  location_options: Array<{ location_id: string; location_name: string }>;
  category_options: string[];
  product_options: Array<{ product_id: string; product_name: string; category?: string }>;
}

export interface DecisionOverviewSummaryResponse {
  active_snapshot_id: string | null;
  pending_approval_count: number;
  approved_count: number;
  outcomes_recorded_count: number;
  stale_pending_count: number;
  top_proposals: DecisionProposalSummaryItem[];
  latest_outcome_at: string | null;
  latest_outcome_verdict: DecisionOutcomeVerdict | null;
  latest_outcome_proposal_id: string | null;
  latest_outcome_proposal_title: string | null;
  causal_note_vi: string;
}

export interface CreateDecisionProposalPayload {
  title: string;
  summary?: string | null;
  proposal_type: DecisionProposalType;
  scope_filters?: DecisionScopeFilters;
  source_alert_target_key?: string | null;
  linked_scenario_id?: string | null;
  linked_target_id?: string | null;
  impact_hint?: number | null;
  urgency_hint?: number | null;
  action_summary_vi: string;
  action_steps_vi?: string[];
  assignee_user_id?: number | null;
  due_date?: string | null;
  submit_immediately?: boolean;
}

export interface CreateProposalVersionPayload {
  title?: string | null;
  summary?: string | null;
  scope_filters?: DecisionScopeFilters | null;
  linked_scenario_id?: string | null;
  linked_target_id?: string | null;
  impact_hint?: number | null;
  urgency_hint?: number | null;
  action_summary_vi?: string | null;
  action_steps_vi?: string[] | null;
  rebind_to_active_snapshot?: boolean;
  change_note: string;
}

export interface SubmitDecisionProposalPayload {
  note?: string | null;
}

export interface ApproveDecisionProposalPayload {
  expected_version: number;
  idempotency_key: string;
  decision_reason?: string | null;
  assignee_user_id?: number | null;
  due_date?: string | null;
  create_operational_task?: boolean;
}

export interface RejectDecisionProposalPayload {
  expected_version?: number | null;
  decision_reason: string;
}

export interface AssignDecisionProposalPayload {
  assignee_user_id?: number | null;
  due_date?: string | null;
  note?: string | null;
}

export interface ExecuteProposalActionPayload {
  title?: string | null;
  description?: string | null;
  priority?: "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
  assignee_user_id?: number | null;
  due_date?: string | null;
}

export interface EvaluateProposalOutcomePayload {
  execution_status: DecisionExecutionStatus;
  adherence_pct: number | string;
  window_days: WindowDays;
  baseline_start_date?: string | null;
  baseline_end_date?: string | null;
  outcome_start_date?: string | null;
  outcome_end_date?: string | null;
  selected_confounders?: DecisionConfounderCode[];
  confounder_notes_vi?: string | null;
  outcome_verdict?: DecisionOutcomeVerdict | null;
  feedback_summary?: string | null;
  lessons_learned?: string | null;
}
