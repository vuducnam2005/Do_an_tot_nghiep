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
    paid_collected_vnd: number;
    settled_amount_vnd: number;
    pending_fulfillment_liability_vnd: number;
    completed_revenue_vnd: number;
    refunded_total_vnd: number;
    gateway_fees_vnd: number;
    open_exceptions_count: number;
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
