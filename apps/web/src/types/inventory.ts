export type StockCutoverStatus = "STAGED" | "APPLIED" | "CANCELLED";
export type StockCutoverReconcileStatus = "RECONCILED_OK" | "MISMATCH_BLOCKED";
export type StockCutoverMappingStatus =
  | "VERIFIED_LOCATION"
  | "UNMAPPED_TO_UNKNOWN"
  | "RESIDUAL_TO_UNKNOWN";

export type StockLedgerMovementType =
  | "OPENING_CUTOVER"
  | "STOCKTAKE_GAIN"
  | "STOCKTAKE_LOSS"
  | "TRANSFER_OUT"
  | "TRANSFER_IN"
  | "TRANSFER_RETURN_IN"
  | "DAMAGE_LOSS"
  | "DISCREPANCY_IN"
  | "DISCREPANCY_OUT"
  | "REVERSAL_IN"
  | "REVERSAL_OUT"
  | "LEGACY_ADJUSTMENT"
  | "SNAPSHOT_RECONCILE"
  | "PURCHASE_RECEIPT"
  | "VENDOR_RETURN_OUT"
  | "SALE_ISSUE"
  | "CUSTOMER_RETURN_RESTOCK"
  | "CUSTOMER_RETURN_DAMAGED_IN"
  | "CUSTOMER_RETURN_DAMAGE_WRITEOFF"
  | "COST_DECLARATION";

export type CostCoverageStatus =
  | "FULL_VERIFIED"
  | "PARTIAL_OPENING_UNVERIFIED"
  | "UNVERIFIED_OPENING_ONLY"
  | "ZERO_ON_HAND";

export type StocktakeStatus = "DRAFT" | "POSTED" | "CANCELLED";
export type StockTransferStatus =
  | "DRAFT"
  | "IN_TRANSIT"
  | "PARTIALLY_RECEIVED"
  | "RECEIVED"
  | "CANCELLED";
export type TransferDiscrepancyResolution =
  | "WRITE_OFF_TRANSIT_LOSS"
  | "RETURN_TO_SOURCE";
export type StockAdjustmentDocType =
  | "DAMAGE_WRITE_OFF"
  | "DISCREPANCY_ADJUSTMENT"
  | "TRANSIT_DISCREPANCY_WRITE_OFF"
  | "REVERSAL";
export type StockAdjustmentDocStatus = "POSTED" | "REVERSED";
export type LedgerStockLevelFilter =
  | "ALL"
  | "IN_STOCK"
  | "LOW_STOCK"
  | "OUT_OF_STOCK"
  | "IN_TRANSIT";
export type BalanceStockStatus =
  | "OUT_OF_STOCK"
  | "LOW_STOCK"
  | "IN_STOCK"
  | "THRESHOLD_NOT_SET";

export interface StockLocationOption {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
  is_system_unknown: boolean;
}

export interface StockCutoverLineItem {
  location_id: string;
  location_name: string;
  product_id: string;
  external_product_id: string;
  product_name: string;
  raw_snapshot_location: string;
  mapping_status: StockCutoverMappingStatus;
  snapshot_date: string | null;
  opening_quantity: number;
  reorder_level: number | null;
  unit_cost: string | null;
  reference_catalog_cost: string | null;
}

export interface StockCutoverRunSummary {
  cutover_id: string;
  cutover_code: string;
  status: StockCutoverStatus;
  reconcile_status: StockCutoverReconcileStatus;
  snapshot_date: string | null;
  locations_count: number;
  products_count: number;
  total_snapshot_qty: number;
  total_inventory_item_qty: number;
  unmapped_locations_count: number;
  unknown_bucket_qty: number;
  historical_sales_deducted: boolean;
  opening_cost_status: "UNVERIFIED_OPENING_COST";
  notes: string | null;
  staged_at: string;
  applied_at: string | null;
}

export interface CutoverResponse {
  cutover: StockCutoverRunSummary | null;
  idempotent_replay: boolean;
  lines_preview: StockCutoverLineItem[];
  issues: string[];
}

export interface StockReconcileLocationCheck {
  location_id: string;
  location_name: string;
  ledger_opening_total: number;
  ledger_posted_net_total: number;
  ledger_on_hand_total: number;
  legacy_snapshot_location_total: number | null;
  inbound_in_transit_total: number;
  outbound_in_transit_total: number;
  equation_balanced: boolean;
}

export interface StockReconcileResponse {
  source_namespace: string;
  cutover_status: string;
  equation_all_balanced: boolean;
  in_transit_symmetrical: boolean;
  legacy_inventory_items_match: boolean;
  total_opening_units: number;
  total_posted_net_units: number;
  total_on_hand_units: number;
  total_legacy_items_units: number;
  total_inbound_in_transit_units: number;
  total_outbound_in_transit_units: number;
  total_owned_units: number;
  historical_sales_deducted: boolean;
  opening_cost_status: "UNVERIFIED_OPENING_COST";
  by_location: StockReconcileLocationCheck[];
}

export interface StockBalanceRow {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
  is_system_unknown: boolean;
  product_id: string;
  product_code?: string | null;
  external_product_id: string;
  product_name: string;
  product_status?: "ACTIVE" | "INACTIVE";
  category: string;
  unit: string | null;
  opening_quantity: number;
  posted_movements_net: number;
  on_hand_quantity: number;
  reserved_quantity: number;
  non_sellable_quantity?: number;
  expired_quantity?: number;
  quarantined_quantity?: number;
  unlotted_quantity?: number;
  sellable_quantity: number;
  inbound_in_transit_quantity: number;
  outbound_in_transit_quantity: number;
  pending_po_inbound_quantity?: number;
  owned_quantity_at_location: number;
  reorder_level: number | null;
  stock_status: BalanceStockStatus;
  opening_cost_status: "UNVERIFIED_OPENING_COST";
  verified_costed_quantity?: number;
  latest_verified_unit_cost?: string | null;
  verified_weighted_avg_unit_cost?: string | null;
  cost_coverage_status?: CostCoverageStatus;
  reference_catalog_cost: string | null;
  cutover_snapshot_date: string | null;
  last_movement_at: string | null;
}

export interface StockBalancesListResponse {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: StockBalanceRow[];
}

export interface StockLedgerMovementItem {
  ledger_entry_id: string;
  location_id: string;
  location_name: string;
  product_id: string;
  product_code?: string | null;
  external_product_id: string;
  product_name: string;
  movement_type: StockLedgerMovementType;
  quantity_before: number;
  quantity_delta: number;
  quantity_after: number;
  unit_cost: string | null;
  cost_basis_status:
    | "UNVERIFIED_OPENING_COST"
    | "NOT_APPLICABLE_NO_COST"
    | "VERIFIED_RECEIPT_COST";
  reference_doc_type: string;
  reference_doc_id: string;
  reference_code: string;
  counterparty_location_id: string | null;
  counterparty_location_name: string | null;
  reason: string;
  actor_display_name: string | null;
  occurred_at: string;
}

export interface StockMovementsListResponse {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: StockLedgerMovementItem[];
}

export interface StockSnapshotHistoryEntry {
  snapshot_date: string;
  raw_location: string;
  quantity_on_hand: number;
  reorder_level: number | null;
  import_batch_id: string | null;
  created_at: string;
}

export interface StockBalanceReceiptLinkItem {
  receipt_id: string;
  receipt_code: string;
  transfer_id: string;
  transfer_code: string;
  source_location_name: string;
  received_qty: number;
  discrepancy_qty: number;
  discrepancy_resolution: TransferDiscrepancyResolution | null;
  received_at: string;
}

export interface StockBalancePurchaseReceiptLinkItem {
  receipt_id: string;
  receipt_code: string;
  purchase_order_id: string;
  po_code: string;
  supplier_name: string;
  accepted_base_qty: number;
  damaged_base_qty: number;
  shortage_base_qty: number;
  actual_unit_cost_base: string | null;
  received_at: string;
}

export interface StockBalanceDetailResponse {
  balance: StockBalanceRow;
  equation_verified: boolean;
  movements: StockLedgerMovementItem[];
  snapshot_history: StockSnapshotHistoryEntry[];
  receipts_linkage: StockBalanceReceiptLinkItem[];
  purchase_receipts_linkage?: StockBalancePurchaseReceiptLinkItem[];
}

export interface StocktakeLineInput {
  product_id: string;
  counted_quantity: number;
  line_note?: string | null;
}

export interface CreateStocktakeRequest {
  location_id: string;
  notes?: string | null;
  lines: StocktakeLineInput[];
}

export type StocktakeConflictResolution = "KEEP_DIFFERENCE" | "KEEP_COUNT";

export interface PostStocktakeRequest {
  conflict_resolution?: StocktakeConflictResolution;
  conflict_token?: string;
  idempotency_key?: string | null;
}

export interface StocktakeLineItem {
  product_id: string;
  product_code?: string | null;
  external_product_id: string;
  product_name: string;
  book_quantity: number;
  counted_quantity: number;
  variance_quantity: number;
  posted_delta: number | null;
  line_note: string | null;
}

export interface StocktakeConflictMovement {
  movement_type: StockLedgerMovementType;
  quantity_delta: number;
  reference_code: string;
  occurred_at: string;
}

export interface StocktakeConflictLine {
  product_id: string;
  product_code?: string | null;
  product_name: string;
  counted_quantity: number;
  book_quantity: number;
  current_quantity: number;
  quantity_if_keep_difference: number;
  quantity_if_keep_count: number;
  movements: StocktakeConflictMovement[];
  movements_total: number;
  unexplained_delta: number;
}

export interface StocktakeConflict {
  token: string;
  can_keep_difference: boolean;
  lines: StocktakeConflictLine[];
}

export interface StocktakeSessionItem {
  stocktake_id: string;
  stocktake_code: string;
  location_id: string;
  location_name: string;
  status: StocktakeStatus;
  notes: string | null;
  created_by_display_name: string;
  posted_by_display_name: string | null;
  freeze_book_at: string;
  posted_at: string | null;
  created_at: string;
  total_counted_units: number;
  total_variance_units: number;
  idempotent_replay: boolean;
  lines: StocktakeLineItem[];
  /** Only on the detail of a draft whose stock moved after the count. */
  conflict?: StocktakeConflict | null;
}

export interface StocktakeListResponse {
  items: StocktakeSessionItem[];
  total: number;
}

export interface TransferLineInput {
  product_id: string;
  requested_qty: number;
  line_note?: string | null;
}

export interface CreateTransferRequest {
  source_location_id: string;
  destination_location_id: string;
  note?: string | null;
  lines: TransferLineInput[];
}

export type QuickTransferMode = "EXECUTE_IMMEDIATELY" | "DISPATCH_IN_TRANSIT";

export interface QuickExecuteTransferLineInput {
  product_id: string;
  quantity: number;
  line_note?: string | null;
}

export interface QuickExecuteTransferRequest {
  source_location_id: string;
  destination_location_id: string;
  mode: QuickTransferMode;
  note?: string | null;
  idempotency_key?: string | null;
  lines: QuickExecuteTransferLineInput[];
}

export interface QuickExecuteTransferResponse {
  transfer: StockTransferItem;
  mode: QuickTransferMode;
  cash_outflow_vnd: string;
  summary_vi: string;
  idempotent_replay: boolean;
}

export interface TransferReceiptLineInput {
  product_id: string;
  received_qty: number;
  discrepancy_qty?: number;
  discrepancy_resolution?: TransferDiscrepancyResolution | null;
  discrepancy_reason?: string | null;
  lots?: { lot_id: string | null; received_qty: number; discrepancy_qty: number }[];
}

export interface LotLabel {
  lot_id: string;
  lot_code: string;
  manufactured_date: string | null;
  expiry_date: string | null;
  expiry_date_type: InventoryLotExpiryDateType;
  expiry_bucket: InventoryLotExpiryBucket;
  days_until_expiry: number | null;
}

/** Units of a lot on a document line, and how many of that lot are left in the branch today. */
export interface DocumentLotItem extends LotLabel {
  quantity: number;
  remaining_quantity: number;
}

export interface DispatchTransferRequest {
  idempotency_key?: string | null;
  lot_allocations?: { product_id: string; lot_id: string | null; quantity: number }[];
}

export interface TransferLotOptionsLine {
  product_id: string;
  product_code?: string | null;
  product_name: string;
  requested_qty: number;
  sellable_qty: number;
  lots: (LotLabel & { available_qty: number; suggested_qty: number })[];
  unlotted_available_qty: number;
  unlotted_suggested_qty: number;
}

export interface TransferLotOptionsResponse {
  transfer_id: string;
  lines: TransferLotOptionsLine[];
}

export interface StockTransferLotItem extends LotLabel {
  dispatched_qty: number;
  received_qty: number;
  returned_to_source_qty: number;
  transit_loss_qty: number;
  remaining_in_transit_qty: number;
}

export interface ReceiveTransferRequest {
  note?: string | null;
  idempotency_key?: string | null;
  lines: TransferReceiptLineInput[];
}

export interface StockTransferLineItem {
  product_id: string;
  product_code?: string | null;
  external_product_id: string;
  product_name: string;
  requested_qty: number;
  dispatched_qty: number;
  received_qty: number;
  returned_to_source_qty: number;
  transit_loss_qty: number;
  remaining_in_transit_qty: number;
  lots?: StockTransferLotItem[];
  unlotted_dispatched_qty?: number;
  unlotted_in_transit_qty?: number;
  line_note: string | null;
}

export interface StockTransferReceiptLineItem {
  product_id: string;
  product_code?: string | null;
  external_product_id: string;
  product_name: string;
  received_qty: number;
  discrepancy_qty: number;
  discrepancy_resolution: TransferDiscrepancyResolution | null;
  discrepancy_reason: string | null;
  linked_adjustment_doc_id: string | null;
}

export interface StockTransferReceiptItem {
  receipt_id: string;
  receipt_code: string;
  received_by_display_name: string;
  note: string | null;
  received_at: string;
  lines: StockTransferReceiptLineItem[];
}

export interface StockTransferItem {
  transfer_id: string;
  transfer_code: string;
  source_location_id: string;
  source_location_name: string;
  destination_location_id: string;
  destination_location_name: string;
  status: StockTransferStatus;
  note: string | null;
  created_by_display_name: string;
  dispatched_by_display_name: string | null;
  dispatched_at: string | null;
  completed_at: string | null;
  created_at: string;
  total_requested_units: number;
  total_dispatched_units: number;
  total_received_units: number;
  total_in_transit_units: number;
  idempotent_replay: boolean;
  /** Finished transfers come in the list without their lines and receipts; this says how many there are. */
  line_count: number;
  lines: StockTransferLineItem[];
  receipts: StockTransferReceiptItem[];
}

export interface StockTransferListResponse {
  items: StockTransferItem[];
  total: number;
}

export interface AdjustmentDocLineInput {
  product_id: string;
  quantity_delta: number;
  line_reason?: string | null;
}

export interface CreateAdjustmentDocRequest {
  location_id: string;
  doc_type: "DAMAGE_WRITE_OFF" | "DISCREPANCY_ADJUSTMENT";
  reason: string;
  idempotency_key?: string | null;
  lines: AdjustmentDocLineInput[];
}

export interface ReverseAdjustmentDocRequest {
  reason: string;
  idempotency_key?: string | null;
}

export interface StockAdjustmentDocLineItem {
  product_id: string;
  product_code?: string | null;
  external_product_id: string;
  product_name: string;
  quantity_before: number;
  quantity_delta: number;
  quantity_after: number;
  line_reason: string | null;
}

export interface StockAdjustmentDocItem {
  doc_id: string;
  doc_code: string;
  doc_type: StockAdjustmentDocType;
  status: StockAdjustmentDocStatus;
  location_id: string;
  location_name: string;
  reverses_doc_id: string | null;
  reversed_by_doc_id: string | null;
  reason: string;
  created_by_display_name: string;
  created_at: string;
  reversed_at: string | null;
  idempotent_replay: boolean;
  lines: StockAdjustmentDocLineItem[];
}

export interface StockAdjustmentDocsListResponse {
  items: StockAdjustmentDocItem[];
  total: number;
}

export interface StockWorkspaceResponse {
  source_namespace: string;
  ledger_active: boolean;
  cutover: StockCutoverRunSummary | null;
  locations: StockLocationOption[];
  total_on_hand_units: number;
  total_reserved_units: number;
  total_non_sellable_units?: number;
  total_expired_units?: number;
  total_quarantined_units?: number;
  total_sellable_units: number;
  total_inbound_in_transit_units: number;
  total_outbound_in_transit_units: number;
  total_owned_units: number;
  distinct_products_count: number;
  out_of_stock_pairs_count: number;
  low_stock_pairs_count: number;
  stockout_rate_pct: number | null;
  inventory_turnover_status: "AWAITING_VERIFIED_COST_AND_SALES_LEDGER";
  inventory_turnover_note_vi: string;
  active_transfers_count: number;
  draft_stocktakes_count: number;
  pending_po_inbound_units?: number;
  open_purchase_orders_count?: number;
  supplier_receipt_capability_status:
    | "DEFERRED_TO_PURCHASE_29"
    | "AVAILABLE_PURCHASE_29";
  supplier_receipt_note_vi: string;
  opening_cost_note_vi: string;
}

export type InventoryLotExpiryBucket =
  | "EXPIRED"
  | "EXPIRING_TODAY"
  | "EXPIRING_7D"
  | "EXPIRING_30D"
  | "HEALTHY"
  | "NO_EXPIRY";

export type InventoryLotExpiryDateType = "EXPIRY" | "BEST_BEFORE" | "NONE";
export type InventoryLotStatusCode =
  | "ACTIVE"
  | "QUARANTINED"
  | "DEPLETED"
  | "EXPIRED_BLOCKED";

export interface InventoryLotBucketSummary {
  bucket: InventoryLotExpiryBucket;
  label_vi: string;
  lots_count: number;
  distinct_products_count: number;
  units_quantity: number;
  estimated_value_vnd: number | null;
}

export interface InventoryLotRecord {
  public_id: string;
  location_id: string;
  location_name: string;
  product_id: string;
  product_code?: string | null;
  product_name: string;
  category: string;
  unit: string | null;
  lot_code: string;
  manufactured_date: string | null;
  expiry_date: string | null;
  expiry_date_type: InventoryLotExpiryDateType;
  received_date: string;
  initial_quantity: number;
  remaining_quantity: number;
  quarantined_quantity: number;
  sellable_lot_quantity: number;
  status: InventoryLotStatusCode;
  expiry_bucket: InventoryLotExpiryBucket;
  expiry_bucket_label_vi: string;
  days_until_expiry: number | null;
  estimated_stock_value_vnd: number | null;
  cost_basis_label_vi: string | null;
  source_type: string;
  note: string | null;
  last_inspected_at: string | null;
  updated_at: string;
}

export interface InventoryLotsListResponse {
  expiry_evaluation_date: string;
  timezone_name: string;
  warning_days_short: number;
  warning_days_medium: number;
  cost_visibility: "VISIBLE" | "RESTRICTED";
  total_on_hand_units: number;
  total_tracked_lot_units: number;
  untracked_stock_units: number;
  untracked_products_count: number;
  lot_coverage_pct: number | null;
  has_any_lot_data: boolean;
  bucket_summary: InventoryLotBucketSummary[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: InventoryLotRecord[];
}
