import type { DocumentLotItem, InventoryLotExpiryDateType } from "@/types/inventory";

export type SupplierStatus = "ACTIVE" | "INACTIVE";

export type PurchaseOrderStatus =
  | "DRAFT"
  | "SUBMITTED"
  | "APPROVED"
  | "PARTIALLY_RECEIVED"
  | "RECEIVED"
  | "CLOSED"
  | "CANCELLED";

export type PurchaseOrderEventType =
  | "CREATED_DRAFT"
  | "SUBMITTED"
  | "APPROVED"
  | "RECEIPT_POSTED"
  | "VENDOR_RETURN_POSTED"
  | "REMAINING_CLOSED"
  | "CANCELLED";

export type PaymentSettlementStatus =
  | "UNPAID"
  | "PARTIALLY_PAID"
  | "PAID"
  | "UNTRACKED_NO_AP_SCOPE";
export type SettlementMode = "PAY_FULL" | "PAY_PARTIAL" | "CREDIT_PAY_LATER";
export type DisbursementEntryType = "DISBURSEMENT" | "VENDOR_REFUND";
export type DisbursementPaymentMethod = "BANK_TRANSFER" | "CASH";
export type CashflowPeriodPreset = "today" | "7d" | "30d" | "mtd" | "all" | "custom";
export type OverReceiptPolicy = "STRICT_NO_OVER_RECEIPT";
export type CostSnapshotEventType =
  | "RECEIPT_COSTED"
  | "VENDOR_RETURN_COST_REVERSAL";

export interface PurchasingLocationOption {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
}

export interface PurchasingProductOption {
  product_id: string;
  external_product_id: string;
  product_code?: string | null;
  product_name: string;
  category: string;
  base_unit: string;
  default_purchase_unit: string | null;
  default_conversion_factor: number;
  selling_price?: string | null;
  reference_cost_price: string | null;
  preferred_supplier_id?: string | null;
  preferred_supplier_name?: string | null;
  preferred_contract_unit_cost?: string | null;
  expiry_required?: boolean;
  reorder_point: number | null;
}

export interface PurchasingWorkspaceResponse {
  source_namespace: string;
  ledger_active: boolean;
  payment_settlement_status: PaymentSettlementStatus;
  payment_scope_note_vi: string;
  locations: PurchasingLocationOption[];
  products: PurchasingProductOption[];
  active_suppliers_count: number;
  active_terms_count: number;
  draft_or_submitted_pos_count: number;
  approved_or_partial_pos_count: number;
  overdue_pos_count: number;
  pending_po_inbound_units: number;
  total_receipts_count: number;
  total_vendor_returns_count: number;
  replenishment_ready_products_count: number;
  verified_cost_pairs_count: number;
}

export interface CreateSupplierRequest {
  supplier_code: string;
  supplier_name: string;
  contact_name?: string | null;
  phone?: string | null;
  email?: string | null;
  address?: string | null;
  tax_code?: string | null;
  default_lead_time_days?: number;
  payment_terms_days?: number;
  payment_terms_note?: string | null;
  notes?: string | null;
}

export interface SupplierItem {
  supplier_id: string;
  supplier_code: string;
  supplier_name: string;
  contact_name: string | null;
  phone: string | null;
  email: string | null;
  address: string | null;
  tax_code: string | null;
  default_lead_time_days: number;
  payment_terms_days: number;
  payment_terms_note: string | null;
  currency: string;
  status: SupplierStatus;
  notes: string | null;
  active_terms_count: number;
  open_pos_count: number;
  created_at: string;
  updated_at: string;
}

export interface SupplierListResponse {
  items: SupplierItem[];
  total: number;
}

export interface CreateSupplierTermRequest {
  supplier_id: string;
  product_id: string;
  supplier_product_code?: string | null;
  purchase_unit: string;
  base_stock_unit?: string | null;
  unit_conversion_factor: number;
  contract_unit_price: string | number;
  lead_time_days: number;
  moq_purchase_units: number;
  order_multiple_purchase_units: number;
  safety_stock_units?: number | null;
  is_preferred?: boolean;
  is_active?: boolean;
  notes?: string | null;
}

export interface SupplierProductTermItem {
  term_id: string;
  supplier_id: string;
  supplier_code: string;
  supplier_name: string;
  product_id: string;
  external_product_id: string;
  product_code?: string | null;
  product_name: string;
  category: string;
  supplier_product_code: string | null;
  purchase_unit: string;
  base_stock_unit: string;
  unit_conversion_factor: number;
  contract_unit_price: string | null;
  contract_base_unit_cost: string | null;
  lead_time_days: number;
  moq_purchase_units: number;
  moq_base_units: number;
  order_multiple_purchase_units: number;
  safety_stock_units: number | null;
  is_preferred: boolean;
  is_active: boolean;
  notes: string | null;
  updated_at: string;
}

export interface SupplierTermListResponse {
  items: SupplierProductTermItem[];
  total: number;
}

export interface PurchaseOrderLineInput {
  product_id: string;
  ordered_purchase_qty: number;
  po_unit_price_purchase?: string | number | null;
  line_note?: string | null;
}

export interface CreatePurchaseOrderRequest {
  supplier_id: string;
  destination_location_id: string;
  order_date?: string | null;
  expected_delivery_date?: string | null;
  note?: string | null;
  idempotency_key?: string | null;
  lines: PurchaseOrderLineInput[];
}

export interface PurchaseOrderActionRequest {
  reason?: string | null;
  idempotency_key?: string | null;
}

export interface PurchaseOrderLineItem {
  product_id: string;
  external_product_id: string;
  product_code?: string | null;
  product_name: string;
  purchase_unit: string;
  base_stock_unit: string;
  unit_conversion_factor: number;
  ordered_purchase_qty: number;
  ordered_base_qty: number;
  po_unit_price_purchase: string | null;
  po_unit_cost_base: string | null;
  line_ordered_amount: string | null;
  lead_time_days_snapshot: number;
  moq_purchase_units_snapshot: number;
  received_accepted_base_qty: number;
  damaged_at_receipt_base_qty: number;
  shortage_at_receipt_base_qty: number;
  closed_unfulfilled_base_qty: number;
  remaining_base_qty: number;
  returned_to_vendor_base_qty: number;
  expiry_required?: boolean;
  line_note: string | null;
}

export interface PurchaseOrderEventItem {
  event_id: string;
  event_type: PurchaseOrderEventType;
  from_status: string | null;
  to_status: string;
  reference_code: string | null;
  note: string;
  actor_display_name: string;
  created_at: string;
}

export interface GoodsReceiptLineInput {
  product_id: string;
  accepted_base_qty: number;
  damaged_base_qty?: number;
  shortage_base_qty?: number;
  close_discrepancy_qty?: number;
  actual_unit_price_purchase?: string | number | null;
  landed_extra_cost_amount?: string | number;
  discrepancy_note?: string | null;
  lots?: ReceivedLotLine[];
}

export interface ReceivedLotLine {
  lot_code: string;
  quantity: number;
  manufactured_date: string | null;
  expiry_date: string | null;
  expiry_date_type: InventoryLotExpiryDateType;
}

export interface PostGoodsReceiptRequest {
  supplier_delivery_ref?: string | null;
  note?: string | null;
  idempotency_key?: string | null;
  settlement_mode?: SettlementMode | null;
  payment_method?: DisbursementPaymentMethod;
  upfront_paid_vnd?: string | number | null;
  payment_due_date?: string | null;
  payment_note?: string | null;
  lines: GoodsReceiptLineInput[];
}

export interface GoodsReceiptLineItem {
  product_id: string;
  external_product_id: string;
  product_code?: string | null;
  product_name: string;
  purchase_unit: string;
  base_stock_unit: string;
  unit_conversion_factor: number;
  accepted_base_qty: number;
  damaged_base_qty: number;
  shortage_base_qty: number;
  close_discrepancy_qty: number;
  returned_base_qty: number;
  returnable_remaining_base_qty: number;
  po_unit_cost_base_snapshot: string | null;
  actual_unit_price_purchase: string | null;
  landed_extra_cost_amount: string | null;
  actual_unit_cost_base: string | null;
  actual_line_total_cost: string | null;
  discrepancy_note: string | null;
  ledger_entry_public_id: string | null;
  lots?: DocumentLotItem[];
}

export interface GoodsReceiptItem {
  receipt_id: string;
  receipt_code: string;
  purchase_order_id: string;
  po_code: string;
  supplier_id: string;
  supplier_name: string;
  destination_location_id: string;
  destination_location_name: string;
  status: "POSTED";
  supplier_delivery_ref: string | null;
  total_accepted_base_qty: number;
  total_damaged_base_qty: number;
  total_shortage_base_qty: number;
  total_actual_cost_amount: string | null;
  paid_amount_vnd?: string | null;
  returned_credit_amount_vnd?: string | null;
  remaining_payable_vnd?: string | null;
  payment_due_date?: string | null;
  payment_settlement_status: PaymentSettlementStatus;
  note: string | null;
  received_by_display_name: string;
  received_at: string;
  idempotent_replay: boolean;
  lines: GoodsReceiptLineItem[];
}

export interface GoodsReceiptListResponse {
  items: GoodsReceiptItem[];
  total: number;
}

export interface VendorReturnLineInput {
  product_id: string;
  return_base_qty: number;
  line_reason?: string | null;
  lots?: { lot_id: string | null; quantity: number }[];
}

export interface PostVendorReturnRequest {
  reason: string;
  idempotency_key?: string | null;
  lines: VendorReturnLineInput[];
}

export interface VendorReturnLineItem {
  product_id: string;
  external_product_id: string;
  product_code?: string | null;
  product_name: string;
  return_base_qty: number;
  unit_cost_base: string | null;
  reversed_cost_amount: string | null;
  inventory_value_amount: string | null;
  cost_difference_amount: string | null;
  line_reason: string | null;
  ledger_entry_public_id: string;
  lots?: DocumentLotItem[];
}

export interface VendorReturnItem {
  return_id: string;
  return_code: string;
  goods_receipt_id: string;
  receipt_code: string;
  purchase_order_id: string;
  po_code: string;
  supplier_id: string;
  supplier_name: string;
  location_id: string;
  location_name: string;
  status: "POSTED";
  reason: string;
  total_returned_base_qty: number;
  total_reversed_cost_amount: string | null;
  total_inventory_value_amount: string | null;
  total_cost_difference_amount: string | null;
  payment_settlement_status: PaymentSettlementStatus;
  created_by_display_name: string;
  returned_at: string;
  idempotent_replay: boolean;
  lines: VendorReturnLineItem[];
}

export interface VendorReturnListResponse {
  items: VendorReturnItem[];
  total: number;
}

export interface PurchaseOrderItem {
  purchase_order_id: string;
  po_code: string;
  supplier_id: string;
  supplier_code: string;
  supplier_name: string;
  destination_location_id: string;
  destination_location_code: string;
  destination_location_name: string;
  status: PurchaseOrderStatus;
  order_date: string;
  expected_delivery_date: string;
  is_overdue: boolean;
  days_overdue: number;
  currency: string;
  over_receipt_policy: OverReceiptPolicy;
  payment_settlement_status: PaymentSettlementStatus;
  payment_terms_days_snapshot: number;
  total_ordered_amount: string | null;
  total_received_actual_amount: string | null;
  total_ordered_base_units: number;
  total_received_base_units: number;
  total_remaining_base_units: number;
  note: string | null;
  cancel_or_close_reason: string | null;
  created_by_display_name: string;
  submitted_by_display_name: string | null;
  approved_by_display_name: string | null;
  closed_by_display_name: string | null;
  cancelled_by_display_name: string | null;
  submitted_at: string | null;
  approved_at: string | null;
  completed_at: string | null;
  closed_at: string | null;
  cancelled_at: string | null;
  created_at: string;
  idempotent_replay: boolean;
  lines: PurchaseOrderLineItem[];
  receipts: GoodsReceiptItem[];
  vendor_returns: VendorReturnItem[];
  events: PurchaseOrderEventItem[];
}

export interface PurchaseOrderListResponse {
  items: PurchaseOrderItem[];
  total: number;
}

export interface PurchaseCostSnapshotItem {
  snapshot_id: string;
  location_id: string;
  location_name: string;
  product_id: string;
  external_product_id: string;
  product_code?: string | null;
  product_name: string;
  supplier_id: string;
  supplier_name: string;
  purchase_order_id: string;
  po_code: string;
  goods_receipt_id: string;
  receipt_code: string;
  event_type: CostSnapshotEventType;
  source_doc_code: string;
  quantity_delta_base: number;
  unit_cost_base: string | null;
  line_total_cost_delta: string | null;
  weighted_avg_verified_cost_after: string | null;
  verified_costed_qty_after: number;
  verified_cost_pool_after: string | null;
  cost_basis_status: "VERIFIED_RECEIPT_COST";
  occurred_at: string;
}

export interface PurchaseCostSnapshotListResponse {
  items: PurchaseCostSnapshotItem[];
  total: number;
}

export interface QuickReceiptLineInput {
  product_id: string;
  quantity: number;
  unit_cost_vnd: string | number;
  landed_extra_cost_amount?: string | number;
  new_selling_price_vnd?: string | number | null;
  confirm_cost_above_selling_price?: boolean;
  line_note?: string | null;
  lots?: ReceivedLotLine[];
}

export interface CreateQuickReceiptRequest {
  destination_location_id: string;
  supplier_id?: string | null;
  settlement_mode: SettlementMode;
  payment_method: DisbursementPaymentMethod;
  upfront_paid_vnd?: string | number | null;
  payment_due_date?: string | null;
  supplier_delivery_ref?: string | null;
  note?: string | null;
  idempotency_key?: string | null;
  lines: QuickReceiptLineInput[];
}

export interface SupplierDisbursementItem {
  disbursement_id: string;
  disbursement_code: string;
  supplier_id: string;
  supplier_name: string;
  goods_receipt_id: string | null;
  receipt_code: string | null;
  purchase_order_id: string | null;
  po_code: string | null;
  location_id: string;
  location_code: string;
  location_name: string;
  entry_type: DisbursementEntryType;
  payment_method: DisbursementPaymentMethod;
  amount_vnd: string;
  reference_note: string | null;
  paid_at: string;
  recorded_by_display_name: string;
  created_at: string;
}

export interface SupplierDisbursementListResponse {
  items: SupplierDisbursementItem[];
  total: number;
  total_disbursed_vnd: string;
  total_refunded_vnd: string;
  net_disbursed_vnd: string;
}

export interface QuickReceiptResponse {
  purchase_order_id: string;
  po_code: string;
  receipt: GoodsReceiptItem;
  disbursement: SupplierDisbursementItem | null;
  idempotent_replay: boolean;
}

export interface CreateReceiptPaymentRequest {
  amount_vnd: string | number;
  payment_method: DisbursementPaymentMethod;
  reference_note?: string | null;
  paid_at?: string | null;
  idempotency_key?: string | null;
}

export interface ReceiptPaymentResponse {
  disbursement: SupplierDisbursementItem;
  receipt: GoodsReceiptItem;
  idempotent_replay: boolean;
}

export interface LocationCashflowBreakdown {
  location_id: string;
  location_code: string;
  location_name: string;
  location_type: string;
  sales_cash_in_vnd: string;
  purchase_cash_out_vnd: string;
  net_operating_cashflow_vnd: string;
  purchase_goods_value_vnd: string;
  outstanding_payable_vnd: string;
  inventory_capital_value_vnd: string;
}

export interface PurchasingCashflowSummaryResponse {
  source_namespace: string;
  currency: string;
  start_date: string;
  end_date: string;
  preset: CashflowPeriodPreset;
  location_id: string | null;
  location_name: string;
  can_view_all_locations: boolean;
  sales_cash_in_vnd: string;
  purchase_cash_out_vnd: string;
  net_operating_cashflow_vnd: string;
  purchase_goods_value_vnd: string;
  outstanding_payable_vnd: string;
  unpaid_receipts_count: number;
  disbursements_count: number;
  inventory_capital_value_vnd: string;
  by_location: LocationCashflowBreakdown[];
  recent_disbursements: SupplierDisbursementItem[];
}
