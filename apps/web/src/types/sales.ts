import type { DataMode } from "@/types/dashboard";
import type { PhotoStatus } from "@/types/products";

export type SalesImportStatus =
  | "PREVIEW_VALID"
  | "PREVIEW_INVALID"
  | "QUEUED"
  | "COMMITTING"
  | "COMMITTED"
  | "FAILED_COMMIT";

export type SalesPublishStatus =
  | "NOT_STARTED"
  | "PENDING"
  | "PUBLISHING"
  | "PUBLISHED"
  | "FAILED_PUBLISH";

export type SalesJobType = "COMMIT_AND_PUBLISH" | "PUBLISH_ONLY";
export type SalesJobStatus = "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED";
export type SalesJobCheckpoint =
  | "ENQUEUED"
  | "DB_COMMITTED"
  | "SNAPSHOT_EXPORTED"
  | "GOLD_PUBLISHED";

export type SalesOrderAction = "NEW" | "DUPLICATE_SKIP" | "CONFLICT";

export type SalesOrderSortOption =
  | "order_date_desc"
  | "order_date_asc"
  | "total_revenue_desc"
  | "total_revenue_asc"
  | "created_at_desc";

export type SalesFileFormat = "CSV" | "XLSX";
export type SalesFormulaPolicy = "REJECT" | "CACHED_VALUE_ONLY";
export type CanonicalSalesField =
  | "order_id"
  | "order_date"
  | "product_id"
  | "product_name"
  | "category"
  | "quantity"
  | "unit_price"
  | "channel"
  | "branch_code"
  | "currency"
  | "order_status";

export interface SalesImportPreviewRequestPayload {
  filename: string;
  csv_text?: string;
  file_content_base64?: string;
  sheet_name?: string;
  formula_policy?: SalesFormulaPolicy;
  column_mapping?: Record<string, string>;
  mapping_profile_id?: string;
  batch_group_id?: string;
  source_profile?: string;
  source_confirmed?: boolean;
}

export interface SalesImportWarning {
  code: string;
  message: string;
  count: number;
}

export interface SalesPreviewRow {
  row_number: number;
  order_id: string;
  order_date: string;
  product_id: string;
  product_name: string;
  category: string;
  channel: string;
  currency: string;
  quantity: number;
  unit_price: string;
  line_revenue: string;
  order_action: SalesOrderAction;
}

export interface SalesImportErrorItem {
  row_number: number;
  field_name: string | null;
  error_code: string;
  message: string;
  order_id_ref: string | null;
  product_id_ref: string | null;
}

export interface SalesImportErrorListResponse {
  import_id: string;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: SalesImportErrorItem[];
}

export interface SalesImportJobInfo {
  job_id: string;
  job_type: SalesJobType;
  status: SalesJobStatus;
  checkpoint: SalesJobCheckpoint;
  attempt_count: number;
  max_attempts: number;
  step_label: string;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  started_at: string | null;
  db_committed_at: string | null;
  finished_at: string | null;
  updated_at: string;
}

export interface SalesImportBatchSummary {
  import_id: string;
  filename: string;
  source_profile: string;
  source_label: string;
  source_namespace: string;
  data_classification: DataMode;
  provenance_confirmed_by?: string | null;
  currency: string;
  file_format?: SalesFileFormat;
  selected_sheet_name?: string | null;
  formula_policy?: SalesFormulaPolicy;
  mapping_profile_id?: string | null;
  applied_mapping?: Record<string, string>;
  batch_group_id?: string | null;
  file_checksum_sha256: string;
  file_size_bytes: number;
  import_status: SalesImportStatus;
  publish_status: SalesPublishStatus;
  total_rows: number;
  valid_rows: number;
  error_rows: number;
  warning_count: number;
  total_orders_in_file: number;
  new_orders_count: number;
  duplicate_orders_count: number;
  conflict_orders_count: number;
  invalid_orders_count?: number;
  inserted_orders_count: number;
  inserted_items_count: number;
  skipped_duplicate_orders_count: number;
  error_code: string | null;
  error_message: string | null;
  gold_run_id: string | null;
  snapshot_id: string | null;
  snapshot_watermark: number | null;
  created_by_username: string;
  can_commit: boolean;
  can_retry: boolean;
  created_at: string;
  committed_at: string | null;
  published_at: string | null;
}

export interface SalesImportPreviewResponse extends SalesImportBatchSummary {
  warnings: SalesImportWarning[];
  preview_rows: SalesPreviewRow[];
  errors_preview: SalesImportErrorItem[];
  has_more_errors: boolean;
}

export interface SalesImportDetailResponse {
  batch: SalesImportBatchSummary;
  warnings: SalesImportWarning[];
  preview_rows: SalesPreviewRow[];
  errors_preview: SalesImportErrorItem[];
  has_more_errors: boolean;
  latest_job: SalesImportJobInfo | null;
}

export interface SalesImportListResponse {
  items: SalesImportBatchSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface SalesImportCommitResponse {
  import_id: string;
  job_id: string;
  import_status: SalesImportStatus;
  publish_status: SalesPublishStatus;
  job_status: SalesJobStatus;
  checkpoint: SalesJobCheckpoint;
  step_label: string;
  status_url: string;
  idempotent_replay: boolean;
  message: string;
}

export interface SalesOrderLocationOption {
  location_id: string;
  location_code: string;
  location_name: string;
}

export interface SalesOrderSummaryItem {
  order_id: string;
  external_order_id: string;
  order_origin?: SalesOrderOrigin;
  operational_sale_id?: string | null;
  order_date: string;
  channel: string;
  branch_code?: string | null;
  location_id?: string | null;
  location_name?: string | null;
  customer_name?: string | null;
  order_status?: string | null;
  payment_status?: string | null;
  stock_issue_status?: string | null;
  publish_status?: string | null;
  currency: string;
  item_count: number;
  total_quantity: number;
  total_revenue: string;
  import_id: string;
  created_at: string;
}

export interface SalesOrderListSummary {
  total_orders: number;
  total_quantity: number;
  total_revenue: string;
  currency: string;
}

export interface SalesOrderListResponse {
  items: SalesOrderSummaryItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  summary: SalesOrderListSummary;
  available_channels: string[];
  available_locations?: SalesOrderLocationOption[];
  pending_draft_orders_count?: number;
  unpublished_orders_count?: number;
}

export interface SalesOrderLineItem {
  product_id: string;
  product_code?: string | null;
  product_name: string;
  category: string;
  unit?: string | null;
  thumbnail_url?: string | null;
  quantity: number;
  unit_price: string;
  line_revenue: string;
  source_row_number: number;
}

export interface SalesOrderDetailResponse {
  order_id: string;
  external_order_id: string;
  order_origin?: SalesOrderOrigin;
  operational_sale_id?: string | null;
  source_namespace: string;
  order_date: string;
  channel: string;
  branch_code?: string | null;
  location_id?: string | null;
  location_name?: string | null;
  customer_name?: string | null;
  order_status?: string | null;
  payment_status?: string | null;
  stock_issue_status?: string | null;
  publish_status?: string | null;
  currency: string;
  data_classification: DataMode;
  item_count: number;
  total_quantity: number;
  total_revenue: string;
  import_id: string;
  created_at: string;
  items: SalesOrderLineItem[];
}

export interface SalesCanonicalFieldSpec {
  field_name: CanonicalSalesField;
  label: string;
  required: boolean;
  description: string;
}

export interface SalesImportInspectRequestPayload {
  filename: string;
  csv_text?: string;
  file_content_base64?: string;
  sheet_name?: string;
  formula_policy?: SalesFormulaPolicy;
}

export interface SalesImportInspectResponse {
  filename: string;
  file_format: SalesFileFormat;
  sheet_names: string[];
  selected_sheet_name: string | null;
  headers: string[];
  sample_rows: Record<string, string>[];
  suggested_mapping: Record<string, string>;
  unmapped_required_fields: string[];
  formula_cells_count: number;
  cached_formula_cells_count: number;
  canonical_fields: SalesCanonicalFieldSpec[];
}

export interface MappingProfileItem {
  profile_id: string;
  source_namespace: string;
  source_profile: string;
  profile_name: string;
  file_format: SalesFileFormat;
  sheet_name: string | null;
  formula_policy: SalesFormulaPolicy;
  column_mapping: Record<string, string>;
  created_by_username: string | null;
  created_at: string;
  updated_at: string;
}

export interface MappingProfileListResponse {
  items: MappingProfileItem[];
  total: number;
}

export interface SaveMappingProfileRequestPayload {
  profile_name: string;
  file_format: SalesFileFormat;
  sheet_name?: string | null;
  formula_policy: SalesFormulaPolicy;
  column_mapping: Record<string, string>;
  source_profile?: string;
}

export interface SuggestMappingRequestPayload {
  headers: string[];
  file_format: SalesFileFormat;
  sheet_name?: string | null;
}

export interface SuggestMappingResponse {
  provider_used: string;
  ai_assisted: boolean;
  requires_confirmation: boolean;
  suggested_mapping: Record<string, string>;
  confidence_notes: Record<string, string>;
  missing_required_fields: string[];
  message: string;
}

export interface BatchCommitRequestPayload {
  import_ids: string[];
}

export interface BatchCommitResponse {
  batch_group_id: string;
  queued_count: number;
  items: SalesImportCommitResponse[];
}

export type SalesOrderOrigin =
  | "HISTORICAL_IMPORT"
  | "OPERATIONAL_POS"
  | "ONLINE_STOREFRONT";
export type SalesOrderOriginFilter = "ALL" | SalesOrderOrigin;

export type OperationalSaleStatus = "DRAFT" | "CONFIRMED" | "CANCELLED";
export type CustomerMode = "ANONYMOUS" | "EXTERNAL_REF";
export type DiscountType = "NONE" | "PERCENT" | "FIXED_AMOUNT";
export type TaxMode = "TAX_EXEMPT_OR_EXCLUDED" | "VAT_EXCLUSIVE";
export type ManualPaymentMethod =
  | "CASH_MANUAL"
  | "BANK_TRANSFER_MANUAL"
  | "CARD_POS_MANUAL"
  | "EWALLET_MANUAL";
export type ManualPaymentStatus = "UNPAID_MANUAL" | "PAID_MANUAL";
export type SaleCollectionStatus = "NOTHING_DUE" | "UNPAID" | "PARTIAL" | "PAID";

export interface SaleCollectionView {
  collection_id: string;
  collection_code: string;
  collected_on: string;
  /** Negative when this receipt undoes another one. */
  amount: string;
  payment_method: ManualPaymentMethod;
  payment_ref: string | null;
  note: string | null;
  reverses_code: string | null;
  is_reversed: boolean;
  collected_by_display_name: string;
  created_at: string;
}

export interface CollectSalePaymentPayload {
  amount: string;
  payment_method: ManualPaymentMethod;
  payment_ref?: string | null;
  note?: string | null;
  idempotency_key: string;
}
export type PaymentExecutionMode = "MANUAL_RECORD_ONLY_NO_LIVE_BANK";
export type OperationalPublishStatus =
  | "NOT_APPLICABLE"
  | "PENDING"
  | "PUBLISHING"
  | "PUBLISHED"
  | "FAILED_PUBLISH";
export type PriceSourceSnapshot =
  | "LOCATION_PRICE_LIST"
  | "CHANNEL_PRICE_LIST"
  | "GLOBAL_PRICE_LIST"
  | "VARIANT_BASE"
  | "PRODUCT_BASE"
  | "MANUAL_OVERRIDE";
export type CostBasisStatusAtIssue =
  | "NOT_ISSUED"
  | "VERIFIED_WEIGHTED_AVG"
  | "PARTIAL_OPENING_UNVERIFIED"
  | "UNVERIFIED_OPENING_ONLY";
export type OperationalSaleEventType =
  | "DRAFT_CREATED"
  | "DRAFT_UPDATED"
  | "CONFIRMED_AND_ISSUED"
  | "PUBLISH_REQUESTED"
  | "CANCELLED";

export interface OperationalSaleLineInputPayload {
  product_id: string;
  variant_id?: string | null;
  quantity_sold: number;
  unit_price_override?: string | null;
  line_discount_type?: DiscountType;
  line_discount_value?: string;
  note?: string | null;
}

export interface OperationalSaleOrderPayloadBase {
  location_id: string;
  sale_date: string;
  customer_mode?: CustomerMode;
  external_customer_ref?: string | null;
  customer_display_label?: string | null;
  external_campaign_code?: string | null;
  order_discount_type?: DiscountType;
  order_discount_value?: string;
  tax_mode?: TaxMode;
  tax_rate_pct?: string;
  payment_method?: ManualPaymentMethod;
  payment_status?: ManualPaymentStatus;
  cash_received_amount?: string | null;
  manual_payment_ref?: string | null;
  note?: string | null;
  lines: OperationalSaleLineInputPayload[];
}

export interface UpdateOperationalSaleRequestPayload
  extends OperationalSaleOrderPayloadBase {
  /** Total the cashier saw; the server refuses to save when the live total differs. */
  expected_grand_total_amount?: string | null;
}

export interface CreateOperationalSaleRequestPayload
  extends UpdateOperationalSaleRequestPayload {
  idempotency_key?: string | null;
}

export type QuoteOperationalSaleRequestPayload = OperationalSaleOrderPayloadBase;

export interface ConfirmOperationalSaleRequestPayload {
  idempotency_key?: string | null;
  payment_method?: ManualPaymentMethod | null;
  payment_status?: ManualPaymentStatus | null;
  cash_received_amount?: string | null;
  manual_payment_ref?: string | null;
  note?: string | null;
  /** Needed when the sale is left unpaid and the draft has no customer name yet. */
  customer_display_label?: string | null;
  /** Needed only when the sale date is before the current Vietnam day. */
  backdate_reason?: string | null;
}

export interface CancelOperationalSaleRequestPayload {
  reason: string;
}

export interface OperationalStoreOption {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
  sales_channel: string;
  address: string | null;
}

export interface OperationalVariantOption {
  variant_id: string;
  product_code?: string | null;
  variant_sku: string;
  variant_name: string;
  selling_unit: string;
  unit_conversion_factor: number;
  selling_price: string | null;
  /** Only the branches whose price differs from selling_price. */
  price_by_location?: Record<string, string>;
}

export interface OperationalCatalogProductOption {
  product_id: string;
  product_code?: string | null;
  external_product_id: string;
  product_name: string;
  category_name: string;
  brand_name?: string | null;
  barcode?: string | null;
  pack_spec?: string | null;
  thumbnail_url?: string | null;
  photo_status?: PhotoStatus;
  base_unit: string;
  base_selling_price: string | null;
  /** Only the branches whose price differs from base_selling_price. */
  price_by_location?: Record<string, string>;
  sellable_by_location: Record<string, number>;
  variants: OperationalVariantOption[];
}

export interface OperationalSalesWorkspaceResponse {
  source_namespace: string;
  currency: string;
  ledger_active: boolean;
  can_override_price?: boolean;
  /** Current Vietnam day on the server. */
  business_date: string;
  active_snapshot_id: string | null;
  stores: OperationalStoreOption[];
  products: OperationalCatalogProductOption[];
  draft_orders_count: number;
  confirmed_orders_count: number;
  cancelled_orders_count: number;
  publish_pending_count: number;
  confirmed_net_revenue_vnd: string;
  confirmed_grand_total_vnd: string;
  total_issued_base_units: number;
  rounding_policy: "VND_INTEGER_HALF_UP";
  payment_execution_mode: PaymentExecutionMode;
  historical_import_stock_deduction: false;
  policy_note_vi: string;
}

export interface OperationalSaleLineView {
  line_id: string;
  line_number: number;
  product_id: string;
  product_code?: string | null;
  thumbnail_url?: string | null;
  photo_status?: PhotoStatus;
  external_product_id_snapshot: string;
  product_name_snapshot: string;
  category_name_snapshot: string;
  variant_id: string | null;
  variant_sku_snapshot: string | null;
  selling_unit_snapshot: string;
  base_stock_unit_snapshot: string;
  unit_conversion_factor_snapshot: number;
  price_source_snapshot: PriceSourceSnapshot;
  applied_price_list_name_snapshot: string | null;
  catalog_unit_price_snapshot: string | null;
  unit_price_snapshot: string;
  quantity_sold: number;
  issued_base_qty: number;
  current_sellable_base_qty: number | null;
  stock_sufficient: boolean;
  line_subtotal_amount: string;
  line_discount_type: DiscountType;
  line_discount_value: string;
  line_discount_amount: string;
  allocated_order_discount_amount: string;
  line_net_revenue_amount: string;
  line_tax_amount: string;
  line_grand_total_amount: string;
  cost_basis_status_at_issue: CostBasisStatusAtIssue;
  verified_unit_cost_at_issue: string | null;
  ledger_entry_public_id: string | null;
  note: string | null;
}

export interface OperationalSaleEventView {
  event_id: string;
  event_type: OperationalSaleEventType;
  from_status: OperationalSaleStatus | null;
  to_status: OperationalSaleStatus;
  summary_vi: string;
  actor_display_name: string;
  created_at: string;
}

export interface OperationalSaleQuoteResponse {
  location_id: string;
  location_name: string;
  sales_channel_snapshot: string;
  sale_date: string;
  currency: string;
  rounding_policy: "VND_INTEGER_HALF_UP";
  tax_mode: TaxMode;
  tax_rate_pct: string;
  total_items_count: number;
  total_quantity_sold: number;
  total_issued_base_qty: number;
  subtotal_amount: string;
  line_discount_total_amount: string;
  order_discount_amount: string;
  total_discount_amount: string;
  net_revenue_amount: string;
  tax_amount: string;
  grand_total_amount: string;
  cash_received_amount: string | null;
  change_due_amount: string | null;
  all_stock_sufficient: boolean;
  ledger_active: boolean;
  lines: OperationalSaleLineView[];
}

export interface OperationalSaleOrderSummaryItem {
  sale_id: string;
  sale_code: string;
  status: OperationalSaleStatus;
  location_id: string;
  location_code: string;
  location_name: string;
  sales_channel_snapshot: string;
  sale_date: string;
  currency: string;
  customer_mode: CustomerMode;
  customer_display_label: string;
  external_customer_ref: string | null;
  external_campaign_code: string | null;
  total_items_count: number;
  total_quantity_sold: number;
  total_issued_base_qty: number;
  subtotal_amount: string;
  total_discount_amount: string;
  net_revenue_amount: string;
  tax_mode: TaxMode;
  tax_rate_pct: string;
  tax_amount: string;
  grand_total_amount: string;
  payment_method: ManualPaymentMethod;
  payment_status: ManualPaymentStatus;
  collection_status: SaleCollectionStatus;
  collected_amount: string;
  outstanding_amount: string;
  payment_execution_mode: PaymentExecutionMode;
  publish_status: OperationalPublishStatus;
  published_snapshot_id: string | null;
  linked_sales_order_id: string | null;
  created_by_display_name: string;
  confirmed_by_display_name: string | null;
  created_at: string;
  confirmed_at: string | null;
  stock_issued_at: string | null;
  cancelled_at: string | null;
}

export interface OperationalSaleOrderDetail
  extends OperationalSaleOrderSummaryItem {
  order_discount_type: DiscountType;
  order_discount_value: string;
  line_discount_total_amount: string;
  order_discount_amount: string;
  rounding_policy: "VND_INTEGER_HALF_UP";
  cash_received_amount: string | null;
  change_due_amount: string | null;
  manual_payment_ref: string | null;
  note: string | null;
  cancel_reason: string | null;
  /** Vietnam day on the server when this answer was made. */
  business_date: string;
  is_immutable: boolean;
  idempotent_replay: boolean;
  collections: SaleCollectionView[];
  lines: OperationalSaleLineView[];
  events: OperationalSaleEventView[];
}

export interface OperationalSaleOrderListResponse {
  items: OperationalSaleOrderSummaryItem[];
  /** Money customers still owe over every order of the filter, not only this page. */
  total_outstanding_amount: string;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface OperationalSaleReceiptResponse {
  document_title_vi: string;
  business_name: string;
  sale_id: string;
  sale_code: string;
  status: OperationalSaleStatus;
  is_official_confirmed_receipt: boolean;
  location_code: string;
  location_name: string;
  location_address: string | null;
  sales_channel_snapshot: string;
  sale_date: string;
  printed_at: string;
  confirmed_at: string | null;
  cashier_display_name: string;
  customer_mode: CustomerMode;
  customer_display_label: string;
  external_customer_ref: string | null;
  external_campaign_code: string | null;
  currency: string;
  rounding_policy: "VND_INTEGER_HALF_UP";
  subtotal_amount: string;
  line_discount_total_amount: string;
  order_discount_amount: string;
  total_discount_amount: string;
  net_revenue_amount: string;
  tax_mode: TaxMode;
  tax_rate_pct: string;
  tax_amount: string;
  grand_total_amount: string;
  payment_method: ManualPaymentMethod;
  payment_status: ManualPaymentStatus;
  collection_status: SaleCollectionStatus;
  collected_amount: string;
  outstanding_amount: string;
  payment_execution_mode: PaymentExecutionMode;
  cash_received_amount: string | null;
  change_due_amount: string | null;
  manual_payment_ref: string | null;
  stock_issue_summary_vi: string;
  payment_disclaimer_vi: string;
  lines: OperationalSaleLineView[];
}
