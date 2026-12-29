export type ActionTopic = "DECISION" | "STOCK" | "PRICE" | "MONEY" | "ACCOUNT";

/** One thing somebody did that changed how the chain runs. */
export interface KeyAction {
  event_id: string;
  topic: ActionTopic;
  summary_vi: string;
  actor_name: string;
  location_name: string | null;
  succeeded: boolean;
  created_at: string;
}

export interface OpsKeyData {
  window_days: number;
  directives: {
    issued_count: number;
    active_count: number;
    receipts_expected: number;
    receipts_confirmed: number;
    waiting_stores: string[];
  };
  assistant: {
    is_ready: boolean;
    question_count: number;
    answered_count: number;
    checked_count: number;
    average_seconds: number | null;
  };
  recent_actions: KeyAction[];
  checked_at: string;
}
