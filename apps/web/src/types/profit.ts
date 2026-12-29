export type ProfitGrain = "day" | "week" | "month";

export interface ProfitFigures {
  revenue: number;
  returned_revenue: number | null;
  net_revenue: number;
  orders_count: number;
  units_sold: number;
  aov: number | null;
  return_rate_pct: number | null;
  /** The four below are empty for an account without cost permission, and when no cost is known. */
  cogs: number | null;
  gross_profit: number | null;
  gross_margin_pct: number | null;
  cost_coverage_pct: number | null;
}

export interface ProfitChange {
  revenue: number;
  net_revenue: number;
  orders_count: number;
  gross_profit: number | null;
  gross_margin_pct: number | null;
  net_revenue_growth_pct: number | null;
  orders_growth_pct: number | null;
  gross_profit_growth_pct: number | null;
  margin_change_points: number | null;
}

export interface ProfitPoint extends ProfitFigures {
  start_date: string;
  end_date: string;
  previous_net_revenue: number | null;
}

export interface IntradayHourPoint extends ProfitFigures {
  hour: number;
  label: string;
  previous_net_revenue: number | null;
}

export interface LatestSalePulse {
  event_id: string;
  event_kind: "SALE" | "RETURN";
  order_code: string;
  amount_delta_vnd: number;
  location_id: string | null;
  location_name: string;
  channel: string;
  channel_label_vi: string;
  occurred_at: string;
  occurred_time_vi: string;
}

export interface ProfitBranch extends ProfitFigures {
  location_id: string | null;
  location_code: string;
  location_name: string;
  revenue_share_pct: number;
  profit_share_pct: number | null;
  previous: ProfitChange | null;
}

export interface ProfitCategory extends ProfitFigures {
  category: string;
  product_count: number;
  revenue_share_pct: number;
  profit_share_pct: number | null;
}

export interface ProfitProduct extends ProfitFigures {
  product_id: string;
  product_public_id: string | null;
  product_code: string | null;
  product_name: string;
  category: string;
  image_url: string | null;
  revenue_share_pct: number;
  growth_pct: number | null;
}

export interface StorePlace {
  location_id: string;
  location_code: string;
  location_name: string;
}

export interface DayRange {
  start_date: string;
  end_date: string;
}

export interface ProfitOverview {
  data_classification: string;
  is_demo: boolean;
  snapshot_id: string | null;
  updated_at: string | null;
  currency: string;
  can_view_cost: boolean;
  can_view_all_stores: boolean;
  selected: StorePlace | null;
  stores: StorePlace[];
  categories_available: string[];
  available_range: DayRange | null;
  period: DayRange | null;
  comparison_period: DayRange | null;
  comparison_is_complete: boolean;
  compare_mode: string;
  grain: ProfitGrain;
  totals: ProfitFigures;
  previous: ProfitChange | null;
  points: ProfitPoint[];
  branches: ProfitBranch[];
  categories: ProfitCategory[];
  product_count: number;
  best_sellers: ProfitProduct[];
  top_profit: ProfitProduct[];
  needs_attention: ProfitProduct[];
  needs_attention_count: number;
  is_live_today?: boolean;
  intraday_hourly_points?: IntradayHourPoint[];
  latest_sale_event?: LatestSalePulse | null;
  live_cursor?: string | null;
}
