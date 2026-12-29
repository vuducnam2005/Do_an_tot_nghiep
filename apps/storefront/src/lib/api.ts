export class StorefrontApiError extends Error {
  status: number;
  code: string;
  details: string[] | null;
  constructor(status: number, code: string, message: string, details: string[] | null = null) {
    super(message);
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

export interface CategorySummary {
  name: string;
  count: number;
}

/** WRONG_PACK: the only photo on file shows a smaller pack, so the shop does not display it. */
export type PhotoStatus = "OK" | "MISSING" | "WRONG_PACK";

export function photoPlaceholderLabel(status: PhotoStatus | undefined): string {
  return status === "WRONG_PACK" ? "Chưa có ảnh đúng quy cách" : "Chưa có ảnh";
}

export interface ProductCardItem {
  product_id: string;
  product_code?: string;
  sku: string;
  slug: string;
  product_name: string;
  category: string | null;
  brand_name?: string | null;
  pack_spec?: string | null;
  unit?: string | null;
  selling_price_vnd: number;
  price_is_from?: boolean;
  price_unit_label?: string | null;
  photo_status?: PhotoStatus;
  short_description: string | null;
  is_featured: boolean;
  allow_preorder: boolean;
  min_order_qty: number;
  max_order_qty: number;
  qty_step: number;
  has_variants: boolean;
  primary_image_url: string | null;
  avg_rating: number | null;
  review_count: number;
  sold_count: number;
  in_stock_any_branch: boolean;
  total_sellable_qty: number;
  branch_sellable_qty?: number | null;
  branch_is_listed?: boolean;
  original_price_vnd?: number | null;
  promo_discount_pct?: number | null;
  promo_discount_vnd?: number | null;
  active_promo_label?: string | null;
  promo_ends_at?: string | null;
}

export interface HeroSlideItem {
  id: string;
  eyebrow?: string;
  title: string;
  subtitle: string;
  cta_label: string;
  cta_href: string;
  secondary_cta_label?: string;
  secondary_cta_href?: string;
  desktop_image_url: string;
  mobile_image_url: string;
}

export interface PromoBannerItem {
  id: string;
  title: string;
  subtitle: string;
  cta_label: string;
  cta_href: string;
  tone: "mint" | "amber" | "sage";
  image_url: string;
}

export interface HomepageCmsPayload {
  hero_title?: string;
  hero_subtitle?: string;
  cta_label?: string;
  hero_image_url?: string;
  slides?: HeroSlideItem[];
  promo_banners?: PromoBannerItem[];
  section_order?: string[];
  hidden_sections?: string[];
  shelf_categories?: string[];
}

export interface BrandSummary {
  name: string;
  count: number;
}

export interface ActivePromotionItem {
  campaign_id: string;
  campaign_code: string;
  campaign_name: string;
  description: string | null;
  campaign_type: string;
  discount_value: number;
  start_date: string;
  end_date: string;
  ends_at: string;
  banner_badge_text?: string | null;
  sale_banner_subtitle?: string | null;
  is_featured_sale?: boolean;
  affected_count?: number;
  is_ending_soon?: boolean;
  items: ProductCardItem[];
}

export interface SaleCatalogResponse {
  active_campaigns: ActivePromotionItem[];
  ending_soon_items: ProductCardItem[];
  items: ProductCardItem[];
  categories: string[];
  category_counts: CategorySummary[];
  max_discount_pct: number;
  nearest_ends_at: string | null;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  offset?: number;
  has_more?: boolean;
  next_offset?: number | null;
}

export interface HomepageShelfItem {
  category: string;
  total_count: number;
  items: ProductCardItem[];
}

export interface HomepageFeedResponse {
  cms: {
    content_key: string;
    content_type: string;
    version_number: number;
    title: string;
    payload: HomepageCmsPayload;
    published_at: string | null;
  } | null;
  categories: CategorySummary[];
  brands: BrandSummary[];
  active_promotions: ActivePromotionItem[];
  highlight_mode: "best_selling" | "featured";
  highlight_title: string;
  highlight_items: ProductCardItem[];
  category_shelves: HomepageShelfItem[];
  has_real_sales_data: boolean;
  has_real_reviews_data: boolean;
}

export interface MediaItem {
  media_id: string;
  variant_id?: string | null;
  url: string;
  thumbnail_url: string;
  alt_text: string;
  is_primary: boolean;
  sort_order: number;
}

export interface VariantItem {
  variant_id: string;
  product_code?: string;
  variant_sku: string;
  variant_name: string;
  selling_unit: string | null;
  unit_conversion_factor: number;
  pack_label_vi: string;
  selling_price_vnd: number | null;
  original_price_vnd: number | null;
  promo_discount_pct: number | null;
  price_status: "OK" | "MISSING";
  in_stock: boolean;
}

export interface BranchAvailabilityItem {
  location_id: string;
  location_name: string;
  accepting_new_orders: boolean;
  is_listed: boolean;
  sellable_quantity: number;
  in_stock: boolean;
  can_transfer_from_other_branch: boolean;
  transfer_source_branch_name: string | null;
  allow_preorder: boolean;
  prep_time_minutes: number;
  max_qty_per_order: number;
  fulfillment_options: string[];
}

export interface ReviewItem {
  review_id: string;
  author_display_name: string;
  rating: number;
  comment_text: string;
  store_reply_text: string | null;
  store_replied_at: string | null;
  verified_purchase: boolean;
  created_at: string;
}

export interface ProductDetailItem extends ProductCardItem {
  description_text: string | null;
  specifications: Record<string, string>;
  policy_note: string | null;
  tax_rate_pct: number;
  media: MediaItem[];
  variants: VariantItem[];
  branch_availability: BranchAvailabilityItem[];
  reviews: ReviewItem[];
  related_products: ProductCardItem[];
}

export type RecommendationSourceCode =
  | "MERCHANDISING_PIN"
  | "HYBRID_CO_PURCHASE"
  | "NEED_STATE_COMPLEMENT"
  | "SIMILAR_SUBTYPE"
  | "POPULAR_FALLBACK";

export interface RecommendedProductCardItem extends ProductCardItem {
  recommendation_reason_vi: string;
  recommendation_source: RecommendationSourceCode;
  sub_type_label_vi?: string | null;
}

export interface ProductRecommendationsResponse {
  anchor_sku: string;
  anchor_slug: string;
  anchor_product_name: string;
  anchor_sub_type: string;
  anchor_need_group_vi: string;
  location_id: string | null;
  complementary_items: RecommendedProductCardItem[];
  similar_items: RecommendedProductCardItem[];
  engine_version: string;
}

export interface CartRecommendationsResponse {
  anchor_skus: string[];
  location_id: string | null;
  items: RecommendedProductCardItem[];
  engine_version: string;
}

export interface CatalogListResponse {
  items: ProductCardItem[];
  categories: string[];
  category_counts: CategorySummary[];
  chain_category_counts?: CategorySummary[];
  scope_location_id?: string | null;
  has_real_sales_data: boolean;
  has_real_reviews_data: boolean;
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
  offset?: number;
  has_more?: boolean;
  next_offset?: number | null;
}

export interface SearchSuggestionItem {
  product_id: string;
  product_code?: string;
  sku: string;
  slug: string;
  product_name: string;
  category: string | null;
  brand_name: string | null;
  pack_spec: string | null;
  unit: string | null;
  selling_price_vnd: number;
  price_is_from?: boolean;
  price_unit_label?: string | null;
  photo_status?: PhotoStatus;
  original_price_vnd?: number | null;
  promo_discount_pct?: number | null;
  active_promo_label?: string | null;
  thumbnail_url: string | null;
  in_stock: boolean;
  sellable_qty: number;
  has_variants: boolean;
  allow_preorder: boolean;
}

export interface SearchSuggestResponse {
  query: string;
  normalized_query: string;
  location_id: string | null;
  suggestions: SearchSuggestionItem[];
  matched_categories: CategorySummary[];
}

export interface CartLine {
  item_id: number;
  product_sku: string;
  product_code?: string | null;
  slug: string;
  product_name: string;
  category?: string | null;
  brand_name?: string | null;
  pack_spec?: string | null;
  variant_id: string | null;
  variant_name: string | null;
  unit_label: string | null;
  unit_conversion_factor: number;
  quantity: number;
  base_quantity: number;
  quantity_label_vi: string;
  base_quantity_label_vi: string | null;
  price_status: "OK" | "MISSING";
  photo_status: PhotoStatus;
  unit_price_vnd: number;
  original_unit_price_vnd?: number | null;
  promo_discount_pct?: number | null;
  promo_discount_vnd?: number;
  line_subtotal_vnd: number;
  image_url: string | null;
  specifications?: Record<string, string>;
  available_qty_at_selected_store: number | null;
  can_fulfill_in_stock: boolean | null;
  can_transfer_from_branch: string | null;
  allow_preorder: boolean;
  min_order_qty: number;
  max_order_qty: number;
  qty_step: number;
  price_changed: boolean;
  previous_unit_price_vnd: number | null;
  is_available: boolean;
  unavailable_reason_vi: string | null;
}

export interface CartView {
  selected_location_id: string | null;
  selected_location_inactive?: boolean;
  selected_location_name?: string | null;
  applied_coupon_code: string | null;
  items: CartLine[];
  subtotal_vnd: number;
  total_items_count: number;
}

export interface CartMergeResponse {
  cart: CartView;
  merged_count: number;
  skipped_reasons_vi: string[];
}

export type VoucherClaimState = "CAN_CLAIM" | "SAVED" | "USED" | "EXHAUSTED";

export interface PublicVoucherItem {
  coupon_code: string;
  campaign_id: string;
  campaign_code: string;
  title: string;
  description: string | null;
  campaign_type: string;
  discount_value: number;
  discount_badge_vi: string;
  min_order_subtotal_vnd: number;
  max_discount_amount_vnd: number | null;
  starts_at: string;
  ends_at: string;
  end_date_display: string;
  icon_key: string;
  icon_url: string;
  is_flash: boolean;
  is_stackable: boolean;
  claim_state: VoucherClaimState;
  is_exhausted: boolean;
  claimed_at: string | null;
  redeemed_at: string | null;
  is_eligible: boolean;
  amount_needed_vnd: number;
  estimated_discount_vnd: number;
  is_best_choice: boolean;
  condition_summary_vi: string;
  target_scope_mode?: "ALL_CATALOG" | "CATEGORY" | "PRODUCT";
  target_categories?: string[];
  target_product_names?: string[];
  target_scope_summary_vi?: string;
}

export interface PublicVoucherWalletResponse {
  subtotal_vnd: number;
  location_id: string | null;
  server_now: string;
  vouchers: PublicVoucherItem[];
  best_voucher_code: string | null;
  next_threshold_voucher: PublicVoucherItem | null;
}

export interface PublicVoucherClaimResponse {
  coupon_code: string;
  claim_state: "SAVED" | "USED";
  claimed_at: string;
  voucher: PublicVoucherItem;
  message_vi: string;
}

export interface CustomerVoucherWalletResponse {
  server_now: string;
  saved: PublicVoucherItem[];
  used: PublicVoucherItem[];
  expired: PublicVoucherItem[];
  saved_count: number;
}

export type BundleGroupCode =
  | "MEAL_COOKING"
  | "BREAKFAST_DRINK"
  | "PERSONAL_CARE"
  | "HOME_CARE"
  | "FAMILY_BABY_PET";

export interface PublicBundleItem {
  card: ProductCardItem;
  default_qty: number;
  role_label_vi: string;
}

export interface PublicShoppableBundle {
  bundle_code: string;
  title: string;
  subtitle: string;
  tag_vi: string;
  group_code?: BundleGroupCode;
  group_label_vi?: string;
  accent_tone: "emerald" | "amber" | "teal" | "rose";
  items: PublicBundleItem[];
  total_price_vnd: number;
  original_total_vnd: number;
  savings_vnd: number;
}

export interface PublicBundlesResponse {
  location_id: string | null;
  bundles: PublicShoppableBundle[];
}

export interface PublicDeliveryTimeSlot {
  slot_date: string;
  day_label_vi: string;
  slot_code: string;
  label_vi: string;
  window_text: string;
  is_express: boolean;
  available: boolean;
  disabled_reason_vi: string | null;
}

export interface PublicStoreTimeSlotsResponse {
  location_id: string;
  location_name: string;
  timezone: string;
  open_time_hhmm: string;
  close_time_hhmm: string;
  order_cutoff_hhmm: string;
  prep_time_minutes: number;
  slots: PublicDeliveryTimeSlot[];
}

export type LoyaltyTierCode = "MEMBER" | "SILVER" | "GOLD" | "DIAMOND";

export interface LoyaltyLedgerEntry {
  entry_id: string;
  entry_type: string;
  entry_label_vi: string;
  points_delta: number;
  balance_after: number;
  vnd_value: number;
  order_code: string | null;
  summary_vi: string;
  created_at: string;
}

export interface CustomerLoyaltyAccount {
  account_id: string;
  points_balance: number;
  points_balance_vnd: number;
  point_value_vnd: number;
  earn_step_vnd: number;
  max_redeem_pct: number;
  lifetime_earned_points: number;
  lifetime_redeemed_points: number;
  tier_code: LoyaltyTierCode;
  tier_label_vi: string;
  next_tier_code: LoyaltyTierCode | null;
  next_tier_label_vi: string | null;
  points_to_next_tier: number;
  tier_progress_pct: number;
  recent_ledger: LoyaltyLedgerEntry[];
}

export interface MapsConfigResponse {
  map_enabled: boolean;
  autocomplete_enabled: boolean;
  provider: string;
  style_url: string | null;
  default_center_lng_lat: [number, number];
  default_zoom: number;
  attribution_vi?: string | null;
  unavailable_reason_vi: string | null;
}

export interface MapSuggestion {
  ref_id: string;
  name: string;
  address: string;
  display: string;
  lat?: number;
  lng?: number;
}

export interface MapPlaceDetail {
  ref_id: string | null;
  display: string;
  name: string | null;
  hs_num: string | null;
  street: string | null;
  street_address?: string | null;
  ward: string | null;
  district: string | null;
  city: string | null;
  lat: number;
  lng: number;
}

export interface MapRouteResponse {
  store_id: string;
  store_name: string;
  basis: string;
  vehicle: string;
  road_distance_m: number;
  road_distance_km: number;
  duration_seconds: number;
  geometry_type: string;
  coordinates_lng_lat: [number, number][];
}

export interface NearestStoreItem {
  location_id: string;
  location_code: string;
  location_name: string;
  address_line: string | null;
  latitude: number | null;
  longitude: number | null;
  geo_verification_status: string;
  distance_m: number | null;
  distance_km: number | null;
  distance_basis: string;
  within_service_radius: boolean;
  service_radius_km: number | null;
  pickup_enabled: boolean;
  delivery_enabled: boolean;
  can_deliver: boolean;
  estimated_shipping_fee_vnd: number | null;
  chargeable_extra_km: number | null;
  cart_fulfillable: boolean;
  missing_items: { sku: string; product_name: string; required_qty: number; sellable_qty: number }[];
  is_nearest_verified_store: boolean;
  is_nearest_fulfillable_store: boolean;
  unavailable_reason_vi: string | null;
}

export interface NearestStoresResponse {
  policy: {
    policy_version: number;
    free_radius_m: number;
    step_distance_m: number;
    fee_per_step_vnd: number;
    max_delivery_distance_m: number;
    distance_basis: string;
    summary_vi: string;
  };
  destination: {
    latitude: number;
    longitude: number;
  };
  nearest_store_id: string | null;
  nearest_deliverable_store_id: string | null;
  nearest_fulfillable_store_id: string | null;
  stores: NearestStoreItem[];
}

export interface ShippingQuoteResponse {
  quote_id: string;
  location_id: string;
  location_name: string;
  fulfillment_mode: string;
  policy_version: number;
  distance_basis: string;
  distance_m: number;
  distance_km: number;
  chargeable_extra_km: number;
  shipping_fee_vnd: number;
  expires_at: string;
  policy_summary_vi: string;
}

export function normalizeBankNameVi(rawName?: string | null, bankBin?: string | null): string {
  const cleaned = (rawName ?? "").trim();
  if (!cleaned) {
    return (bankBin ?? "").trim() === "970422" ? "Ngân hàng TMCP Quân Đội (MB)" : "";
  }
  if (cleaned.includes("Ă") || cleaned.includes("á»") || cleaned.includes("Ä")) {
    if ((bankBin ?? "").trim() === "970422" || cleaned.includes("(MB)")) {
      return "Ngân hàng TMCP Quân Đội (MB)";
    }
  }
  return cleaned;
}

export async function sfFetch<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api/storefront/${path.replace(/^\/+/, "")}`, {
      ...init,
      credentials: "same-origin",
      cache: "no-store",
      headers: {
        Accept: "application/json",
        ...(init?.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
        ...(init?.headers ?? {}),
      },
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;
    }
    throw new StorefrontApiError(
      0,
      "NETWORK_ERROR",
      "Không thể kết nối máy chủ. Vui lòng kiểm tra mạng và thử lại.",
    );
  }
  const body = (await res.json().catch(() => null)) as {
    message?: string;
    error_code?: string;
    details?: string[] | null;
  } | null;
  if (!res.ok) {
    throw new StorefrontApiError(
      res.status,
      body?.error_code ?? "REQUEST_FAILED",
      body?.message ?? "Không thể thực hiện yêu cầu lúc này. Vui lòng thử lại.",
      Array.isArray(body?.details) ? body.details : null,
    );
  }
  return body as T;
}

export function formatVnd(amount: number | null | undefined): string {
  const n = Number(amount ?? 0);
  if (!Number.isFinite(n)) return "0 ₫";
  return `${Math.round(n).toLocaleString("vi-VN")} ₫`;
}

export function formatDateTimeVi(raw: string | null | undefined): string {
  if (!raw) return "—";
  const d = new Date(raw);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    timeZone: "Asia/Ho_Chi_Minh",
  });
}

export function storefrontMediaUrl(backendRelativeUrl: string | null | undefined): string | null {
  if (!backendRelativeUrl) return null;
  const m = backendRelativeUrl.match(/^\/api\/v1\/storefront\/media\/(cmed_[0-9a-f]{16,24})\/(main|thumb)$/);
  if (m) return `/api/storefront/media/${m[1]}/${m[2]}`;
  return null;
}

export function storefrontCmsMediaUrl(rawUrl: string | null | undefined, fallback: string): string {
  if (!rawUrl || typeof rawUrl !== "string") return fallback;
  const trimmed = rawUrl.trim();
  if (!trimmed || trimmed.includes("..") || trimmed.includes("//") || trimmed.includes("\\")) {
    return fallback;
  }
  const uploaded = trimmed.match(/^\/api\/(?:v1\/)?storefront\/cms-media\/([0-9a-f]{24}\.webp)$/);
  if (uploaded) return `/api/storefront/cms-media/${uploaded[1]}`;
  if (trimmed.startsWith("/images/")) return trimmed;
  return fallback;
}

export function buildCategoryUrl(category: string): string {
  return `/products?category=${encodeURIComponent(category)}`;
}

// Hàng đã rời cửa hàng: không còn hủy đơn được, chỉ xử lý theo luồng trả hàng.
export const DISPATCHED_FULFILLMENT_STATUSES = ["HANDED_TO_CARRIER", "DELIVERY_FAILED", "DELIVERED", "PICKED_UP"];

export const ORDER_STATUS_VI: Record<string, string> = {
  DRAFT_PREORDER: "Chờ cửa hàng báo ngày nhận",
  AWAITING_CUSTOMER_ACCEPT: "Chờ bạn xác nhận ngày nhận",
  AWAITING_PAYMENT: "Đang giữ hàng · Chờ thanh toán",
  PAYMENT_PENDING: "Chờ xác minh chuyển khoản",
  PAID: "Đã thanh toán",
  CONFIRMED: "Đã xác nhận",
  COMPLETED: "Hoàn tất",
  CANCELLED: "Đã hủy",
  EXPIRED: "Hết hạn giữ hàng",
  OUT_OF_STOCK: "Đã hết hàng",
  EXCEPTION_REVIEW: "Cần đối soát",
};

export const PAYMENT_STATUS_VI: Record<string, string> = {
  NOT_PAYABLE_YET: "Chưa cần thanh toán",
  UNPAID: "Chờ thanh toán",
  PENDING: "Chờ xác minh chuyển khoản",
  PAID: "Đã thanh toán",
  FAILED: "Chưa thanh toán thành công",
  EXPIRED: "Hết hạn giữ hàng",
  RECONCILIATION_REQUIRED: "Cần đối soát",
  OVERPAID_REVIEW: "Cần đối soát khoản chuyển thừa",
  LATE_PAYMENT_EXCEPTION: "Đơn bị ảnh hưởng do thanh toán đến muộn",
  REFUND_PENDING: "Đang xử lý hoàn tiền",
  PARTIALLY_REFUNDED: "Đã hoàn một phần",
  REFUNDED: "Đã hoàn tiền",
};

export const FULFILLMENT_STATUS_VI: Record<string, string> = {
  AWAITING_CONFIRMATION: "Đang chờ đóng gói",
  WAITING_STOCK_TRANSFER: "Đang chuyển hàng về cửa hàng",
  WAITING_PREORDER_SUPPLY: "Đang chờ hàng về cửa hàng",
  PENDING: "Đang chờ đóng gói",
  PREPARING: "Đang đóng gói hàng",
  TRANSFER_PENDING: "Đang điều chuyển giữa các chi nhánh",
  READY_FOR_PICKUP: "Sẵn sàng nhận tại quầy",
  PICKUP_OVERDUE: "Quá hạn nhận tại quầy",
  PACKED_READY_TO_SHIP: "Đã đóng gói",
  READY_TO_SHIP: "Đã đóng gói",
  HANDED_TO_CARRIER: "Đang giao hàng",
  IN_TRANSIT: "Đang giao hàng",
  DELIVERED: "Đã nhận hàng",
  PICKED_UP: "Đã nhận tại cửa hàng",
  DELIVERY_FAILED: "Giao chưa thành công",
  RETURN_REQUESTED: "Đang xử lý đổi/trả",
  RETURNED: "Đã hoàn trả hàng",
  CANCELLED: "Đã hủy",
};

export const FULFILLMENT_MODE_VI: Record<string, string> = {
  PICKUP_IN_STOCK: "Nhận tại quầy (có sẵn)",
  TRANSFER_PICKUP: "Chuyển về cửa hàng bạn chọn",
  PREORDER_PICKUP: "Đặt trước",
  DELIVERY: "Giao hàng tận nơi",
};

export interface BackInStockAlertResponse {
  alert_id: string;
  status: "WAITING" | "NOTIFIED" | "CANCELLED";
  already_registered: boolean;
  product_name: string;
  location_name: string;
  message_vi: string;
}

export interface PublicExpiryDealItem {
  offer_id: string;
  lot_code: string;
  expiry_date: string;
  expiry_date_display: string;
  days_until_expiry: number;
  lot_remaining_qty: number;
  discount_pct: number;
  location_id: string;
  location_name: string;
  card: ProductCardItem;
}

export interface PublicExpiryDealsResponse {
  location_id: string | null;
  location_name: string | null;
  items: PublicExpiryDealItem[];
}

export interface ConciergeHistoryTurn {
  role: "user" | "assistant";
  content: string;
}
