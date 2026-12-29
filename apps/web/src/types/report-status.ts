export type ReportDataState = "UP_TO_DATE" | "UPDATING" | "INCOMPLETE" | "FAILED";

export interface ReportDataStatus {
  state: ReportDataState;
  title_vi: string;
  message_vi: string;
  data_updated_at: string | null;
  published_at: string | null;
  latest_data_date: string | null;
  latest_return_date: string | null;
  snapshot_id: string | null;
  data_version: number;
  published_version: number;
  pending_orders_count: number;
  pending_returns_count: number;
  returns_included: boolean;
  can_refresh: boolean;
}

export type OrderReportState =
  | "NOT_COUNTED"
  | "RECORDED"
  | "UPDATING"
  | "UPDATED"
  | "INCOMPLETE"
  | "FAILED";

export interface OrderReportStatus {
  state: OrderReportState;
  state_label_vi: string;
  sale_date: string | null;
  returns: {
    return_id: string;
    return_code: string;
    return_date: string;
    returned_revenue_vnd: number;
    state: OrderReportState;
    state_label_vi: string;
  }[];
}
