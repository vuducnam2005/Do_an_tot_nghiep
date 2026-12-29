export type MarginBand =
  | "LOSS"
  | "LOW_MARGIN"
  | "HEALTHY_MARGIN"
  | "HIGH_MARGIN"
  | "MISSING_COST";

export type MarginBandFilter = "ALL" | MarginBand;
export type CostVisibility = "VISIBLE" | "RESTRICTED";

export type ProductStatus = "ACTIVE" | "INACTIVE";
export type StockLevelFilter =
  | "ALL"
  | "IN_STOCK"
  | "LOW_STOCK"
  | "OUT_OF_STOCK"
  /** Empty or down to the minimum at a store in view. */
  | "NEEDS_STOCK"
  | "HIGH_STOCK";
export type PublishedOnlineFilter = "ALL" | "PUBLISHED" | "UNPUBLISHED";
export type IncompleteProductFilter =
  | "ALL"
  | "ANY"
  | "missing_image"
  | "missing_cost"
  | "missing_price"
  | "missing_spec";
export type ProductSortOption =
  | "code_asc"
  | "code_desc"
  | "name_asc"
  | "name_desc"
  | "updated_at_desc"
  | "selling_price_desc"
  | "stock_asc"
  | "stock_desc"
  | "margin_desc"
  | "margin_asc"
  | "unit_profit_desc"
  | "period_profit_desc";

export type AdjustmentType =
  | "INITIAL_IMPORT"
  | "RESTOCK"
  | "CORRECTION"
  | "DAMAGE_LOSS"
  | "STOCKTAKE"
  | "IMPORT_SYNC"
  | "SNAPSHOT_IMPORT";

export type ProductImportStatus =
  | "PREVIEW_VALID"
  | "PREVIEW_INVALID"
  | "COMMITTED"
  | "FAILED_COMMIT";

export type ProductRowAction = "NEW" | "REPAIR_UPDATE" | "DUPLICATE_SKIP" | "CONFLICT";

export type AttentionReason =
  | "OUT_OF_STOCK"
  | "LOW_STOCK"
  | "MISSING_SELLING_PRICE"
  | "MISSING_COST_PRICE"
  | "SELLING_BELOW_COST"
  | "LOW_MARGIN_ALERT";

/** WRONG_PACK: the only photo on file shows a smaller pack, so it is not displayed. */
export type PhotoStatus = "OK" | "MISSING" | "WRONG_PACK";

/** Units one store can sell now. */
export interface ProductStoreStock {
  location_id: string;
  location_name: string;
  /** "PX" for Cơ sở Phố Xốm. */
  short_name: string;
  units: number;
  is_short: boolean;
}

export interface ProductStoreOption {
  location_id: string;
  location_code: string;
  location_name: string;
  /** Over every product on sale. */
  units: number;
  short_count: number;
}

export interface ProductSummaryItem {
  /** Every store this account may see. */
  store_stock: ProductStoreStock[];
  central_stock_units: number | null;
  central_stock_name: string | null;
  product_id: string;
  product_code?: string;
  external_product_id: string;
  product_name: string;
  brand_name?: string | null;
  barcode?: string | null;
  pack_spec?: string | null;
  primary_image_url?: string | null;
  primary_thumbnail_url?: string | null;
  photo_status?: PhotoStatus;
  primary_image_alt?: string | null;
  /** Price a new sale of one base unit pays today (price lists included). */
  current_price: string | null;
  category: string;
  parent_category?: string | null;
  category_path?: string | null;
  unit?: string | null;
  purchase_unit?: string | null;
  unit_conversion_factor?: string;
  selling_price: string | null;
  cost_price: string | null;
  unit_profit?: string | null;
  gross_margin_pct?: number | null;
  markup_pct?: number | null;
  margin_band?: MarginBand | null;
  period_units_sold?: number;
  period_revenue?: string | null;
  period_cogs?: string | null;
  period_gross_profit?: string | null;
  verified_ledger_wac?: string | null;
  cost_visibility?: CostVisibility;
  currency: string;
  reorder_point: number | null;
  expiry_required?: boolean;
  status: ProductStatus;
  on_hand_quantity: number;
  available_quantity?: number | null;
  reserved_quantity?: number;
  non_sellable_quantity?: number;
  is_published_online?: boolean;
  missing_fields?: string[];
  last_adjusted_at: string | null;
  needs_attention: boolean;
  attention_reasons: AttentionReason[];
  variants_count?: number;
  source_namespace: string;
  created_at: string;
  updated_at: string;
}

export interface ProductCatalogSummaryMetrics {
  store_sellable_units: number;
  central_sellable_units: number | null;
  short_at_stores_count: number;
  total_products: number;
  active_count: number;
  inactive_count: number;
  out_of_stock_count: number;
  low_stock_count: number;
  missing_price_count: number;
  missing_cost_count: number;
  attention_count: number;
  published_online_count?: number;
  incomplete_info_count?: number;
  total_on_hand_units: number;
  total_sellable_units?: number;
  total_reserved_units?: number;
  total_non_sellable_units?: number;
  stock_source_mode?: "STOCK_LEDGER" | "LEGACY_SNAPSHOT";
  total_inventory_retail_value?: string | null;
  total_inventory_cost_value?: string | null;
  potential_inventory_gross_profit?: string | null;
  products_with_full_pricing_count?: number;
  average_gross_margin_pct?: number | null;
  loss_making_products_count?: number;
  low_margin_products_count?: number;
  healthy_margin_products_count?: number;
  high_margin_products_count?: number;
  cost_visibility?: CostVisibility;
}

export interface UnmatchedSalesProductItem {
  external_product_id: string;
  latest_product_name: string;
  latest_category: string;
  latest_unit_price: string;
  linked_orders_count: number;
  linked_quantity_sold: number;
}

export interface ProductListResponse {
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  summary: ProductCatalogSummaryMetrics;
  categories: string[];
  stores: ProductStoreOption[];
  unmatched_sales_count: number;
  unmatched_sales_products: UnmatchedSalesProductItem[];
  items: ProductSummaryItem[];
}

export interface ProductSalesLinkSummary {
  linked_orders_count: number;
  linked_quantity_sold: number;
  linked_revenue: string;
  last_sold_date: string | null;
  historical_names: string[];
  historical_name_mismatch: boolean;
}

export interface InventoryAdjustmentItem {
  adjustment_id: string;
  product_id: string;
  product_code?: string | null;
  external_product_id: string;
  product_name: string;
  adjustment_type: AdjustmentType;
  quantity_delta: number;
  quantity_before: number;
  quantity_after: number;
  reason: string;
  adjusted_by_username: string;
  adjusted_by_display_name: string;
  created_at: string;
}

export interface ProductLocationStockItem {
  location_id?: string | null;
  location_code?: string | null;
  location: string;
  snapshot_date: string;
  quantity_on_hand: number;
  reserved_quantity?: number;
  non_sellable_quantity?: number;
  available_quantity?: number | null;
  in_transit_quantity?: number;
  pending_po_quantity?: number;
  reorder_level: number | null;
  unit: string | null;
  currency: string;
  updated_at: string;
}

export type PriceListScopeType = "GLOBAL" | "CHANNEL" | "LOCATION";
export type PriceAuditField =
  | "BASE_SELLING_PRICE"
  | "BASE_COST_PRICE"
  | "VARIANT_SELLING_PRICE"
  | "VARIANT_COST_PRICE"
  | "PRICE_LIST_UNIT_PRICE";

export interface CategoryTreeItem {
  category_id: string;
  name: string;
  parent_category_id: string | null;
  parent_name: string | null;
  description: string | null;
  sort_order: number;
  is_active: boolean;
  product_count: number;
  depth: number;
  path_label: string;
}

export interface CategoryTreeResponse {
  source_namespace: string;
  items: CategoryTreeItem[];
  total: number;
}

export interface CreateCategoryPayload {
  name: string;
  parent_category_id?: string | null;
  description?: string | null;
  sort_order?: number;
}

export interface UpdateCategoryPayload {
  name?: string;
  parent_category_id?: string | null;
  description?: string | null;
  sort_order?: number;
  is_active?: boolean;
}

export interface ProductVariantItem {
  variant_id: string;
  product_id: string;
  product_code?: string;
  variant_sku: string;
  variant_name: string;
  attributes: Record<string, string>;
  selling_unit: string | null;
  purchase_unit: string | null;
  unit_conversion_factor: string;
  selling_price: string | null;
  cost_price: string | null;
  currency: string;
  status: ProductStatus;
  created_at: string;
  updated_at: string;
}

export interface PriceListItemEntry {
  price_item_id: string;
  price_list_id: string;
  price_list_code: string;
  price_list_name: string;
  scope_type: PriceListScopeType;
  channel: string | null;
  location_id: string | null;
  location_name: string | null;
  product_id: string;
  product_code?: string | null;
  external_product_id: string;
  product_name: string;
  variant_id: string | null;
  variant_product_code?: string | null;
  variant_sku: string | null;
  unit_price: string;
  currency: string;
  effective_from: string;
  effective_to: string | null;
  note: string | null;
  updated_at: string;
}

export interface PriceListSummary {
  price_list_id: string;
  price_list_code: string;
  price_list_name: string;
  scope_type: PriceListScopeType;
  channel: string | null;
  location_id: string | null;
  location_name: string | null;
  currency: string;
  is_active: boolean;
  description: string | null;
  items_count: number;
  items: PriceListItemEntry[];
  updated_at: string;
  /** False when the reader's branch scope only lets them see this list. */
  can_change_prices: boolean;
}

export interface PriceListCollectionResponse {
  source_namespace: string;
  /** Vietnam day on the server: the first day a price may still be changed. */
  business_date: string;
  items: PriceListSummary[];
  total: number;
}

export interface CreatePriceListPayload {
  price_list_code: string;
  price_list_name: string;
  scope_type: PriceListScopeType;
  channel?: string | null;
  location_id?: string | null;
  description?: string | null;
}

export interface UpsertPriceListItemPayload {
  product_id: string;
  variant_id?: string | null;
  unit_price: string;
  effective_from: string;
  effective_to?: string | null;
  note?: string | null;
}

export interface ReplacePriceListItemPayload {
  unit_price: string;
  effective_from: string;
  effective_to: string | null;
  reason: string;
}

export interface EndPriceListItemPayload {
  /** First day the price no longer applies. */
  end_from: string;
  reason: string;
}

export interface EndPriceListItemResponse {
  end_from: string;
  /** Null when the price had not applied on any earlier day and was taken out of the list. */
  last_day: string | null;
  /** Null when nothing else prices this pack, so it cannot be sold from that day. */
  next_price: string | null;
  next_price_source: EffectivePriceResponse["price_source"];
}

export interface ProductPriceAuditItem {
  audit_id: string;
  product_id: string;
  variant_id: string | null;
  price_list_id: string | null;
  price_field: PriceAuditField;
  old_price: string | null;
  new_price: string | null;
  currency: string;
  effective_from: string | null;
  effective_to: string | null;
  reason: string;
  changed_by_username: string;
  changed_by_display_name: string;
  created_at: string;
}

export interface EffectivePriceResponse {
  product_id: string;
  product_code?: string | null;
  external_product_id: string;
  variant_id: string | null;
  effective_on: string;
  channel: string | null;
  location_id: string | null;
  resolved_price: string | null;
  currency: string;
  price_source:
    | "LOCATION_PRICE_LIST"
    | "CHANNEL_PRICE_LIST"
    | "GLOBAL_PRICE_LIST"
    | "VARIANT_BASE"
    | "PRODUCT_BASE"
    | "UNSET";
  applied_price_list_name: string | null;
  effective_from: string | null;
  effective_to: string | null;
  historical_sales_preserved: boolean;
}

export interface ProductDetailResponse {
  product: ProductSummaryItem;
  sales_link: ProductSalesLinkSummary;
  location_stocks: ProductLocationStockItem[];
  recent_adjustments: InventoryAdjustmentItem[];
  variants?: ProductVariantItem[];
  price_history?: ProductPriceAuditItem[];
  active_price_list_items?: PriceListItemEntry[];
}

export interface CreateProductRequestPayload {
  external_product_id?: string | null;
  product_name: string;
  category: string;
  brand_name?: string | null;
  barcode?: string | null;
  pack_spec?: string | null;
  unit?: string | null;
  purchase_unit?: string | null;
  unit_conversion_factor?: string;
  selling_price?: string | null;
  cost_price?: string | null;
  currency?: "VND";
  reorder_point?: number | null;
  expiry_required?: boolean;
  status?: ProductStatus;
  initial_stock?: number;
  initial_stock_reason?: string | null;
}

export interface UpdateProductRequestPayload {
  product_name?: string;
  category?: string;
  brand_name?: string | null;
  barcode?: string | null;
  pack_spec?: string | null;
  unit?: string | null;
  purchase_unit?: string | null;
  unit_conversion_factor?: string;
  selling_price?: string | null;
  cost_price?: string | null;
  reorder_point?: number | null;
  expiry_required?: boolean;
  status?: ProductStatus;
  price_change_reason?: string | null;
  /** The unit being renamed: confirms that one of it is exactly one of the new unit. */
  confirmed_old_unit?: string;
  unit_change_reason?: string;
}

export interface ProductImportPreviewRequestPayload {
  filename: string;
  csv_text: string;
  source_profile: string;
  source_confirmed: boolean;
}

export interface ProductImportWarning {
  code: string;
  message: string;
  count: number;
}

export interface ProductPreviewRow {
  row_number: number;
  external_product_id: string;
  product_name: string;
  category: string;
  parent_category?: string | null;
  unit?: string | null;
  purchase_unit?: string | null;
  unit_conversion_factor?: string;
  selling_price: string | null;
  cost_price: string | null;
  currency: string;
  initial_stock: number;
  reorder_point: number | null;
  status: ProductStatus;
  row_action: ProductRowAction;
}

export interface ProductImportErrorItem {
  row_number: number;
  field_name: string | null;
  error_code: string;
  message: string;
  product_id_ref: string | null;
}

export interface ProductImportBatchSummary {
  import_id: string;
  original_filename: string;
  source_profile: string;
  source_namespace: string;
  currency: string;
  import_status: ProductImportStatus;
  total_rows: number;
  valid_rows: number;
  error_rows: number;
  warning_count: number;
  new_products_count: number;
  repaired_products_count: number;
  duplicate_products_count: number;
  conflict_products_count: number;
  inserted_products_count: number;
  skipped_duplicate_products_count: number;
  stock_initialized_count: number;
  can_commit: boolean;
  created_at: string;
  committed_at: string | null;
}

export interface ProductImportPreviewResponse extends ProductImportBatchSummary {
  warnings: ProductImportWarning[];
  preview_rows: ProductPreviewRow[];
  errors_preview: ProductImportErrorItem[];
  has_more_errors: boolean;
}

export interface ProductImportCommitResponse {
  idempotent_replay: boolean;
  batch: ProductImportBatchSummary;
}

export interface ProductImportErrorListResponse {
  import_id: string;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  items: ProductImportErrorItem[];
}
