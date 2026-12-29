export type ReturnItemCondition = "RESTOCKABLE" | "DAMAGED";

/** Phiếu trả của đơn online có thể chỉ hoàn tiền, khách không gửi lại hàng. */
export type RecordedReturnCondition = ReturnItemCondition | "NOT_RETURNED";

export type ReturnReasonCategory =
  | "DEFECTIVE_PRODUCT"
  | "WRONG_ITEM"
  | "CUSTOMER_CHANGED_MIND"
  | "PACKAGING_DAMAGE"
  | "EXPIRY_ISSUE"
  | "OTHER";

export type CustomerRefundMethod =
  | "CASH_MANUAL"
  | "BANK_TRANSFER_MANUAL"
  | "CARD_POS_MANUAL"
  | "EWALLET_MANUAL"
  | "STORE_CREDIT_MANUAL"
  | "NONE_UNPAID_ORDER";

export type CustomerRefundStatus =
  | "PENDING_MANUAL"
  | "REFUNDED_MANUAL"
  | "NO_REFUND_UNPAID_ORDER";

export type RecordedRefundMethod = CustomerRefundMethod | "ONLINE_ORDER_REFUND";
export type RecordedRefundStatus = CustomerRefundStatus | "FOLLOW_ONLINE_ORDER";

export type OriginalCostBasisStatus =
  | "VERIFIED_WEIGHTED_AVG"
  | "PARTIAL_OPENING_UNVERIFIED"
  | "UNVERIFIED_OPENING_ONLY";

export type ProfitabilityCostCoverageStatus =
  | "FULL_VERIFIED"
  | "PARTIAL_VERIFIED"
  | "NO_VERIFIED_COST"
  | "NO_SALES_ACTIVITY";

export interface ReturnableSaleLineItem {
  sale_line_id: string;
  line_number: number;
  product_id: string;
  external_product_id_snapshot: string;
  product_name_snapshot: string;
  category_name_snapshot: string;
  selling_unit_snapshot: string;
  base_stock_unit_snapshot: string;
  unit_conversion_factor_snapshot: number;
  unit_price_snapshot: string;
  quantity_sold: number;
  issued_base_qty: number;
  already_returned_qty_sold: number;
  remaining_returnable_qty_sold: number;
  line_net_revenue_amount: string;
  line_tax_amount: string;
  line_grand_total_amount: string;
  already_reversed_net_revenue_amount: string;
  already_reversed_tax_amount: string;
  remaining_refundable_line_amount: string;
  cost_basis_status_at_issue: OriginalCostBasisStatus;
  verified_unit_cost_base_at_issue: string | null;
  verified_cogs_amount_at_issue: string | null;
}

export interface ReturnableSaleOrderItem {
  sale_id: string;
  sale_code: string;
  sale_date: string;
  location_id: string;
  location_code: string;
  location_name: string;
  customer_display_label: string;
  currency: string;
  payment_method: string;
  payment_status: "UNPAID_MANUAL" | "PAID_MANUAL";
  net_revenue_amount: string;
  tax_amount: string;
  grand_total_amount: string;
  already_refunded_amount: string;
  remaining_order_refundable_amount: string;
  /** What the customer still owes on this sale. */
  outstanding_amount: string;
  returns_count: number;
  has_remaining_returnable_qty: boolean;
  lines: ReturnableSaleLineItem[];
}

export interface ReturnableSalesListResponse {
  items: ReturnableSaleOrderItem[];
  total: number;
}

export interface CustomerReturnLineInputPayload {
  sale_line_id: string;
  item_condition: ReturnItemCondition;
  return_quantity_sold: number;
  line_note?: string | null;
}

export interface CustomerReturnQuoteRequestPayload {
  sale_id: string;
  return_date?: string | null;
  refund_method?: CustomerRefundMethod | null;
  refund_status?: CustomerRefundStatus | null;
  refund_amount?: string | null;
  lines: CustomerReturnLineInputPayload[];
}

export interface CreateCustomerReturnRequestPayload
  extends CustomerReturnQuoteRequestPayload {
  return_reason_category: ReturnReasonCategory;
  return_reason: string;
  manual_refund_ref?: string | null;
  note?: string | null;
  idempotency_key?: string | null;
}

export interface UpdateCustomerRefundRequestPayload {
  refund_status: "PENDING_MANUAL" | "REFUNDED_MANUAL";
  refund_method?:
    | "CASH_MANUAL"
    | "BANK_TRANSFER_MANUAL"
    | "CARD_POS_MANUAL"
    | "EWALLET_MANUAL"
    | "STORE_CREDIT_MANUAL"
    | null;
  refund_amount?: string | null;
  manual_refund_ref?: string | null;
  idempotency_key?: string | null;
}

export interface CustomerReturnQuoteLineItem {
  sale_line_id: string;
  external_product_id_snapshot: string;
  product_name_snapshot: string;
  selling_unit_snapshot: string;
  base_stock_unit_snapshot: string;
  item_condition: ReturnItemCondition;
  return_quantity_sold: number;
  return_base_qty: number;
  remaining_qty_sold_after: number;
  reversed_net_revenue_amount: string;
  reversed_tax_amount: string;
  max_refundable_line_amount: string;
  original_cost_basis_status: OriginalCostBasisStatus;
  original_unit_cost_base: string | null;
  original_line_cost_amount: string | null;
  restocked_cogs_reversed_amount: string | null;
  damaged_return_cost_amount: string | null;
}

export interface CustomerReturnQuoteResponse {
  sale_id: string;
  sale_code: string;
  location_id: string;
  location_name: string;
  return_date: string;
  currency: string;
  total_returned_items_count: number;
  total_returned_qty_sold: number;
  total_returned_base_qty: number;
  total_restocked_base_qty: number;
  total_damaged_base_qty: number;
  reversed_net_revenue_amount: string;
  reversed_tax_amount: string;
  max_refundable_amount: string;
  effective_refund_amount: string;
  effective_refund_method: CustomerRefundMethod;
  effective_refund_status: CustomerRefundStatus;
  debt_reduction_amount: string;
  outstanding_after_amount: string;
  refund_execution_mode: "MANUAL_RECORD_ONLY_NO_LIVE_BANK";
  has_unverified_cost_lines: boolean;
  verified_restocked_cogs_reversed_amount: string | null;
  verified_damaged_cost_amount: string | null;
  lines: CustomerReturnQuoteLineItem[];
}

export interface CustomerReturnLineView {
  return_line_id: string;
  sale_line_id: string | null;
  product_id: string;
  external_product_id_snapshot: string;
  product_name_snapshot: string;
  category_name_snapshot: string;
  selling_unit_snapshot: string;
  base_stock_unit_snapshot: string;
  unit_conversion_factor_snapshot: number;
  item_condition: RecordedReturnCondition;
  return_quantity_sold: number;
  return_base_qty: number;
  reversed_net_revenue_amount: string;
  reversed_tax_amount: string;
  max_refundable_line_amount: string;
  original_cost_basis_status: OriginalCostBasisStatus;
  original_unit_cost_base: string | null;
  original_line_cost_amount: string | null;
  restocked_cogs_reversed_amount: string | null;
  damaged_return_cost_amount: string | null;
  restock_ledger_entry_public_id: string | null;
  damage_writeoff_ledger_entry_public_id: string | null;
  line_note: string | null;
}

export interface CustomerReturnSummaryItem {
  return_id: string;
  return_code: string;
  status: "POSTED";
  sale_origin: "COUNTER" | "ONLINE";
  sale_id: string | null;
  online_order_id: string | null;
  sale_code: string;
  sale_date: string;
  return_date: string;
  location_id: string;
  location_code: string;
  location_name: string;
  customer_display_label: string;
  currency: string;
  return_reason_category: ReturnReasonCategory;
  return_reason: string;
  total_returned_items_count: number;
  total_returned_qty_sold: number;
  total_returned_base_qty: number;
  total_restocked_base_qty: number;
  total_damaged_base_qty: number;
  total_not_returned_base_qty: number;
  reversed_net_revenue_amount: string;
  reversed_tax_amount: string;
  max_refundable_amount: string;
  refund_amount: string;
  refund_method: RecordedRefundMethod;
  refund_status: RecordedRefundStatus;
  refund_execution_mode: "MANUAL_RECORD_ONLY_NO_LIVE_BANK";
  manual_refund_ref: string | null;
  has_unverified_cost_lines: boolean;
  verified_restocked_cogs_reversed_amount: string | null;
  verified_damaged_cost_amount: string | null;
  created_by_display_name: string;
  refunded_by_display_name: string | null;
  refunded_at: string | null;
  created_at: string;
}

export interface CustomerReturnDetailResponse extends CustomerReturnSummaryItem {
  note: string | null;
  idempotent_replay: boolean;
  lines: CustomerReturnLineView[];
}

export interface CustomerReturnsListResponse {
  items: CustomerReturnSummaryItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface ProductProfitabilityRow {
  product_id: string;
  external_product_id: string;
  product_code?: string | null;
  product_name: string;
  category: string;
  sold_base_units: number;
  operational_sold_base_units: number;
  returned_base_units: number;
  restocked_base_units: number;
  damaged_base_units: number;
  return_rate_units_pct: number | null;
  gross_sales_revenue_vnd: string;
  customer_returns_revenue_vnd: string;
  net_revenue_after_returns_vnd: string;
  cost_coverage_status: ProfitabilityCostCoverageStatus;
  cost_coverage_revenue_pct: number | null;
  verified_scope_net_revenue_vnd: string;
  unverified_scope_net_revenue_vnd: string;
  verified_net_cogs_vnd: string | null;
  verified_damaged_return_cost_vnd: string | null;
  verified_gross_profit_vnd: string | null;
  verified_gross_margin_pct: number | null;
  total_net_cogs_vnd: string | null;
  total_gross_profit_vnd: string | null;
  total_gross_margin_pct: number | null;
}

export interface CategoryProfitabilityRow {
  category: string;
  sold_base_units: number;
  returned_base_units: number;
  net_revenue_after_returns_vnd: string;
  cost_coverage_status: ProfitabilityCostCoverageStatus;
  cost_coverage_revenue_pct: number | null;
  verified_scope_net_revenue_vnd: string;
  unverified_scope_net_revenue_vnd: string;
  verified_net_cogs_vnd: string | null;
  verified_gross_profit_vnd: string | null;
  verified_gross_margin_pct: number | null;
  total_gross_profit_vnd: string | null;
}

export interface LocationProfitabilityRow {
  location_id: string;
  location_code: string;
  location_name: string;
  sold_base_units: number;
  returned_base_units: number;
  return_rate_units_pct: number | null;
  gross_sales_revenue_vnd: string;
  customer_returns_revenue_vnd: string;
  net_revenue_after_returns_vnd: string;
  cost_coverage_status: ProfitabilityCostCoverageStatus;
  cost_coverage_revenue_pct: number | null;
  verified_scope_net_revenue_vnd: string;
  unverified_scope_net_revenue_vnd: string;
  verified_net_cogs_vnd: string | null;
  verified_gross_profit_vnd: string | null;
  verified_gross_margin_pct: number | null;
  total_gross_profit_vnd: string | null;
}

export interface DailyProfitabilityPoint {
  date: string;
  gross_sales_revenue_vnd: string;
  customer_returns_revenue_vnd: string;
  net_revenue_after_returns_vnd: string;
  cost_coverage_status: ProfitabilityCostCoverageStatus;
  verified_scope_net_revenue_vnd: string;
  verified_net_cogs_vnd: string | null;
  verified_gross_profit_vnd: string | null;
  total_gross_profit_vnd: string | null;
}

export interface ProfitabilityReportResponse {
  source_namespace: string;
  currency: string;
  data_classification: string;
  is_demo: boolean;
  start_date: string | null;
  end_date: string | null;
  applied_location_id: string | null;
  applied_category: string | null;
  applied_product_id: string | null;
  profit_metric_basis: "GROSS_PROFIT_PRE_OPERATING_EXPENSE_UNAPPROVED";
  is_net_profit: boolean;
  is_enterprise_approved_accounting_standard: boolean;
  valuation_method: "WEIGHTED_AVERAGE_AT_ISSUE";
  opening_valuation_status: "UNVERIFIED_OPENING_COST_UNKNOWN";
  accounting_scope_note_vi: string;
  total_orders_count: number;
  confirmed_operational_orders_count: number;
  customer_returns_count: number;
  sold_base_units: number;
  operational_sold_base_units: number;
  returned_base_units: number;
  restocked_return_base_units: number;
  damaged_return_base_units: number;
  return_rate_units_pct: number | null;
  overall_return_rate_revenue_pct: number | null;
  gross_sales_revenue_vnd: string;
  operational_gross_sales_revenue_vnd: string;
  online_gross_sales_revenue_vnd: string;
  historical_import_revenue_vnd: string;
  customer_returns_revenue_vnd: string;
  net_revenue_after_returns_vnd: string;
  cost_coverage_status: ProfitabilityCostCoverageStatus;
  cost_coverage_revenue_pct: number | null;
  verified_lines_count: number;
  unverified_lines_count: number;
  total_net_cogs_vnd: string | null;
  total_gross_profit_vnd: string | null;
  total_gross_margin_pct: number | null;
  verified_scope_gross_revenue_vnd: string;
  verified_scope_returns_revenue_vnd: string;
  verified_scope_net_revenue_vnd: string;
  verified_gross_cogs_issued_vnd: string | null;
  verified_restock_cogs_reversed_vnd: string | null;
  verified_damaged_return_cost_vnd: string | null;
  verified_net_cogs_vnd: string | null;
  verified_gross_profit_vnd: string | null;
  verified_gross_margin_pct: number | null;
  unverified_scope_net_revenue_vnd: string;
  unverified_operational_opening_revenue_vnd: string;
  by_product: ProductProfitabilityRow[];
  by_category: CategoryProfitabilityRow[];
  by_location: LocationProfitabilityRow[];
  daily_series: DailyProfitabilityPoint[];
}

export interface StockValuationCoverageRow {
  location_id: string;
  location_code: string;
  location_name: string;
  product_id: string;
  external_product_id: string;
  product_code?: string | null;
  product_name: string;
  category: string;
  base_unit: string | null;
  on_hand_quantity: number;
  opening_quantity: number;
  verified_costed_quantity: number;
  unverified_quantity: number;
  cost_coverage_status:
    | "FULL_VERIFIED"
    | "PARTIAL_OPENING_UNVERIFIED"
    | "UNVERIFIED_OPENING_ONLY"
    | "ZERO_ON_HAND";
  weighted_avg_verified_unit_cost: string | null;
  verified_pool_value_vnd: string | null;
  total_inventory_value_vnd: string | null;
  reference_catalog_cost: string | null;
}

export interface InventoryValuationCoverageResponse {
  source_namespace: string;
  currency: string;
  valuation_method: "WEIGHTED_AVERAGE_AT_ISSUE";
  opening_valuation_status: "UNVERIFIED_OPENING_COST_UNKNOWN";
  opening_valuation_note_vi: string;
  total_pairs_count: number;
  full_verified_pairs_count: number;
  partial_unverified_pairs_count: number;
  opening_only_unverified_pairs_count: number;
  total_on_hand_units: number;
  verified_costed_units: number;
  unverified_opening_units: number;
  unit_cost_coverage_pct: number | null;
  verified_inventory_value_vnd: string | null;
  total_inventory_value_vnd: string | null;
  items: StockValuationCoverageRow[];
}

export interface UncostedStockLocation {
  location_id: string;
  location_name: string;
  on_hand_quantity: number;
  uncosted_quantity: number;
}

export interface CostDeclarationItem {
  declaration_id: string;
  declaration_code: string;
  status: "POSTED" | "VOIDED";
  unit_cost: string;
  evidence_reference: string;
  evidence_date: string;
  reason: string;
  created_by: string | null;
  created_at: string;
  voided_by: string | null;
  voided_at: string | null;
  void_reason: string | null;
  lines: { location_name: string; quantity: number }[];
  covers_other_locations: boolean;
  idempotent_replay: boolean;
}

export interface ProductCostDeclarationsResponse {
  product_id: string;
  product_name: string;
  base_unit: string;
  locations: UncostedStockLocation[];
  declarations: CostDeclarationItem[];
}

export interface CreateCostDeclarationPayload {
  product_id: string;
  unit_cost: string;
  evidence_reference: string;
  evidence_date: string;
  reason: string;
  lines: { location_id: string; quantity: number }[];
  idempotency_key: string;
}

export interface CostDeclarationFileRow {
  row_number: number;
  product_code: string;
  product_name: string;
  units: number | null;
  unit_cost: string | null;
  message: string;
}

export interface CostDeclarationFilePreview {
  total_rows: number;
  unpriced_rows: number;
  already_costed_rows: number;
  error_rows: number;
  above_selling_price_rows: number;
  products_count: number;
  total_units: number;
  total_value: string;
  errors: CostDeclarationFileRow[];
  above_selling_price: CostDeclarationFileRow[];
  sample: CostDeclarationFileRow[];
  entries: CreateCostDeclarationPayload[];
}

export interface CostDeclarationBatchResult {
  idempotency_key: string;
  declaration_code: string | null;
  message: string;
}
