export type DirectiveCategory = "STOCK" | "PRICE_PROMO" | "REVENUE_OPS";
export type DirectivePriority = "URGENT" | "IMPORTANT" | "ROUTINE";
export type DirectivePhase = "UPCOMING" | "ACTIVE" | "ENDED";
export type DirectiveFilter = "ALL" | "UNCONFIRMED" | DirectiveCategory;

export interface DirectiveReceipt {
  location_id: string;
  location_name: string;
  acknowledged_at: string | null;
  acknowledged_by_name: string | null;
}

export interface Directive {
  directive_id: string;
  code: string;
  category: DirectiveCategory;
  priority: DirectivePriority;
  title: string;
  body_text: string;
  key_metric: string | null;
  is_chain_wide: boolean;
  phase: DirectivePhase;
  effective_from: string;
  effective_to: string | null;
  facts: { label: string; value: string }[];
  documents: { kind: string; code: string; href: string }[];
  source_type: "MANUAL" | "DECISION" | "REPLENISHMENT_PLAN" | "BRANCH_REQUEST";
  issued_by_user_id: number | null;
  issued_by_name: string;
  issued_at: string;
  /** Head office sees every store; a store sees only its own line. */
  receipts: DirectiveReceipt[];
  store_count: number;
  needs_my_confirmation: boolean;
}

export interface DirectiveStore {
  location_id: string;
  location_name: string;
  manager_name: string | null;
}

export interface DirectiveList {
  items: Directive[];
  total: number;
  page: number;
  page_size: number;
  counts: Record<DirectiveFilter, number>;
  can_issue: boolean;
  can_confirm: boolean;
  stores: DirectiveStore[];
}

export interface IssueDirectivePayload {
  category: DirectiveCategory;
  priority: DirectivePriority;
  title: string;
  body_text: string;
  key_metric: string | null;
  /** Empty means the whole chain. */
  location_ids: string[];
  effective_from: string | null;
  effective_to: string | null;
  idempotency_key: string;
}
