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

export type PaymentSettlementStatus = "UNTRACKED_NO_AP_SCOPE";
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
  product_name: string;
  category: string;
  base_unit: string;
  default_purchase_unit: string | null;
  default_conversion_factor: number;
  reference_cost_price: string | null;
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

export interface UpdateSupplierRequest {
  supplier_name?: string;
  contact_name?: string | null;
  phone?: string | null;
  email?: string | null;
  address?: string | null;
  tax_code?: string | null;
  default_lead_time_days?: number;
  payment_terms_days?: number;
  payment_terms_note?: string | null;
  status?: SupplierStatus;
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

export interface UpdateSupplierTermRequest {
  supplier_product_code?: string | null;
  purchase_unit?: string;
  base_stock_unit?: string;
  unit_conversion_factor?: number;
  contract_unit_price?: string | number;
  lead_time_days?: number;
  moq_purchase_units?: number;
  order_multiple_purchase_units?: number;
  safety_stock_units?: number | null;
  clear_safety_stock?: boolean;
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
  product_name: string;
  category: string;
  supplier_product_code: string | null;
  purchase_unit: string;
  base_stock_unit: string;
  unit_conversion_factor: number;
  contract_unit_price: string;
  contract_base_unit_cost: string;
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
  product_name: string;
  purchase_unit: string;
  base_stock_unit: string;
  unit_conversion_factor: number;
  ordered_purchase_qty: number;
  ordered_base_qty: number;
  po_unit_price_purchase: string;
  po_unit_cost_base: string;
  line_ordered_amount: string;
  lead_time_days_snapshot: number;
  moq_purchase_units_snapshot: number;
  received_accepted_base_qty: number;
  damaged_at_receipt_base_qty: number;
  shortage_at_receipt_base_qty: number;
  closed_unfulfilled_base_qty: number;
  remaining_base_qty: number;
  returned_to_vendor_base_qty: number;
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
}

export interface PostGoodsReceiptRequest {
  supplier_delivery_ref?: string | null;
  note?: string | null;
  idempotency_key?: string | null;
  lines: GoodsReceiptLineInput[];
}

export interface GoodsReceiptLineItem {
  product_id: string;
  external_product_id: string;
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
  po_unit_cost_base_snapshot: string;
  actual_unit_price_purchase: string;
  landed_extra_cost_amount: string;
  actual_unit_cost_base: string;
  actual_line_total_cost: string;
  discrepancy_note: string | null;
  ledger_entry_public_id: string | null;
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
  total_actual_cost_amount: string;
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
}

export interface PostVendorReturnRequest {
  reason: string;
  idempotency_key?: string | null;
  lines: VendorReturnLineInput[];
}

export interface VendorReturnLineItem {
  product_id: string;
  external_product_id: string;
  product_name: string;
  return_base_qty: number;
  unit_cost_base: string;
  reversed_cost_amount: string;
  line_reason: string | null;
  ledger_entry_public_id: string;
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
  total_reversed_cost_amount: string;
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
  total_ordered_amount: string;
  total_received_actual_amount: string;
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
  unit_cost_base: string;
  line_total_cost_delta: string;
  weighted_avg_verified_cost_after: string | null;
  verified_costed_qty_after: number;
  verified_cost_pool_after: string;
  cost_basis_status: "VERIFIED_RECEIPT_COST";
  occurred_at: string;
}

export interface PurchaseCostSnapshotListResponse {
  items: PurchaseCostSnapshotItem[];
  total: number;
}
