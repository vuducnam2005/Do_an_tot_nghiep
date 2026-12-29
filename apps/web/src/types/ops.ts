export interface StockCheckExample {
  code: string;
  name: string;
  location: string | null;
  expected: number;
  actual: number;
  problem_vi: string;
}

export interface StockCheckResult {
  key: string;
  title_vi: string;
  issue_count: number;
  examples: StockCheckExample[];
}

export interface StockReconciliationResponse {
  checked_at: string | null;
  issue_count: number;
  checks: StockCheckResult[];
  is_running: boolean;
  last_run_failed: boolean;
  is_overdue: boolean;
  can_run: boolean;
}

