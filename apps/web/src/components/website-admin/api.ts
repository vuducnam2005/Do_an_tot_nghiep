export class AdminApiError extends Error {
  status: number;
  code: string;

  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function adminFetch<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const res = await fetch(path, {
    ...init,
    credentials: "same-origin",
    cache: "no-store",
    headers: {
      Accept: "application/json",
      ...(init?.body && !(init.body instanceof FormData)
        ? { "Content-Type": "application/json" }
        : {}),
      ...(init?.headers ?? {}),
    },
  });
  const body = (await res.json().catch(() => null)) as
    | { message?: string; error_code?: string }
    | null;
  if (!res.ok) {
    throw new AdminApiError(
      res.status,
      body?.error_code ?? "REQUEST_FAILED",
      body?.message ?? "Không thể thực hiện thao tác. Vui lòng thử lại.",
    );
  }
  return body as T;
}

export interface AdminOverviewData {
  kpis: {
    orders_placed_count: number;
    orders_paid_count?: number;
    orders_unpaid_pending_count?: number;
    orders_cancelled_count?: number;
    orders_refunded_count?: number;
    paid_collected_vnd: number;
    net_collected_vnd?: number;
    settled_amount_vnd: number;
    pending_fulfillment_liability_vnd: number;
    completed_revenue_vnd: number;
    refunded_total_vnd: number;
    gateway_fees_vnd: number;
    open_exceptions_count: number;
    unclear_refunds_count: number;
    sandbox_orders_count: number;
    live_orders_count: number;
  };
  vnpay: {
    active_env?: string;
    sandbox_configured: boolean;
    live_enabled: boolean;
    live_configured: boolean;
    missing_fields?: string[];
  };
  payment_methods?: {
    default_method: "BANK_TRANSFER_MANUAL" | "VNPAY" | "SEPAY" | null;
    methods: {
      code: "BANK_TRANSFER_MANUAL" | "VNPAY" | "SEPAY";
      label_vi: string;
      description_vi: string;
      enabled: boolean;
      requires_manual_verification: boolean;
      bank_info: {
        bank_short_name: string;
        bank_name: string;
        account_number: string;
        account_name: string;
      } | null;
    }[];
  };
  outbox: { pending_count: number; dead_letter_count: number };
  published_products_count: number;
  catalog_health?: {
    total_active_products: number;
    published_products_count: number;
    missing_image_published_count: number;
    categories_count: number;
    pending_bank_transfers_count: number;
    pending_bank_transfer_reviews_count?: number;
    pending_orders_count?: number;
    cskh_unread_messages_count?: number;
    cskh_unread_tickets_count?: number;
    latest_cskh_event_id?: number;
  };
  storefront_app_origin: string | null;
  scope: { has_all_access: boolean; allowed_location_ids: string[] };
  capabilities: {
    can_manage_chain: boolean;
    can_manage_branch: boolean;
    can_fulfill_orders: boolean;
    can_reconcile: boolean;
    can_approve_refund: boolean;
    can_cskh_manage_all: boolean;
  };
}

export interface AdminMediaItem {
  media_id: string;
  variant_id?: string | null;
  url: string;
  thumbnail_url: string;
  alt_text: string;
  is_primary: boolean;
  sort_order: number;
  mime_type?: string;
  size_bytes?: number;
  width?: number;
  height?: number;
  sha256_hex?: string;
  source_type?: string;
  source_ref?: string | null;
  license_note?: string | null;
  match_level?: string;
  verified_at?: string | null;
}

export interface AdminProductRow {
  product_id: string;
  product_code?: string;
  sku: string;
  product_name: string;
  category: string | null;
  brand_name: string | null;
  barcode: string | null;
  pack_spec: string | null;
  unit: string | null;
  status: string;
  selling_price_vnd: number;
  cost_price_vnd?: number | null;
  effective_sale_price_vnd?: number;
  active_promo_discount_pct?: number | null;
  active_promo_code?: string | null;
  total_sellable_qty: number;
  slug: string;
  is_published_online: boolean;
  is_featured: boolean;
  allow_preorder: boolean;
  short_description: string | null;
  description_text: string | null;
  specifications: Record<string, string>;
  policy_note: string | null;
  tax_rate_pct: number;
  weight_grams: number;
  min_shelf_life_days: number;
  min_order_qty: number;
  max_order_qty: number;
  qty_step: number;
  display_order: number;
  search_keywords: string | null;
  missing_fields: string[];
  updated_at: string;
  media: AdminMediaItem[];
}

export interface AdminProductsResponse {
  items: AdminProductRow[];
  total: number;
  page: number;
  page_size: number;
  categories: string[];
  summary_counts: {
    total: number;
    published: number;
    featured: number;
    missing_image_published: number;
    missing_price: number;
    inactive: number;
  };
}

export interface MediaAuditItem {
  product_id: string;
  product_code?: string;
  sku: string;
  product_name: string;
  category: string | null;
  is_published_online: boolean;
  status: string;
}

export interface MediaAuditResponse {
  summary: {
    total_media_files: number;
    missing_image_published_count: number;
    missing_image_active_count: number;
    missing_disk_files_count: number;
    duplicate_sha256_groups_count: number;
    missing_price_count: number;
    missing_description_count: number;
  };
  missing_image_published: MediaAuditItem[];
  missing_image_active: MediaAuditItem[];
  missing_disk_files: {
    media_id: string;
    product_id: string | null;
    sku: string | null;
    product_name: string | null;
    main_exists: boolean;
    thumb_exists: boolean;
  }[];
  duplicate_sha256_groups: {
    sha256_hex: string;
    product_count: number;
    items: {
      media_id: string;
      product_id: string | null;
      sku: string | null;
      product_name: string | null;
      thumbnail_url: string;
    }[];
  }[];
  missing_price: MediaAuditItem[];
  missing_description: MediaAuditItem[];
}
