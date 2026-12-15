export class StorefrontApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}

export async function sfFetch<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api/storefront/${path.replace(/^\/+/, "")}`, {
    ...init,
    credentials: "same-origin",
    cache: "no-store",
    headers: {
      Accept: "application/json",
      ...(init?.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}),
      ...(init?.headers ?? {}),
    },
  });
  const body = (await res.json().catch(() => null)) as { message?: string; error_code?: string } | null;
  if (!res.ok) {
    throw new StorefrontApiError(
      res.status,
      body?.error_code ?? "REQUEST_FAILED",
      body?.message ?? "Không thể thực hiện yêu cầu lúc này. Vui lòng thử lại.",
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
  });
}

export function storefrontMediaUrl(backendRelativeUrl: string | null | undefined): string | null {
  if (!backendRelativeUrl) return null;
  const m = backendRelativeUrl.match(/^\/api\/v1\/storefront\/media\/(cmed_[0-9a-f]{16,24})\/(main|thumb)$/);
  if (m) return `/api/storefront/media/${m[1]}/${m[2]}`;
  return null;
}

export const ORDER_STATUS_VI: Record<string, string> = {
  DRAFT_PREORDER: "Đang chờ xác nhận lịch hàng",
  AWAITING_CUSTOMER_ACCEPT: "Chờ bạn xác nhận lịch hẹn",
  AWAITING_PAYMENT: "Chờ thanh toán",
  CONFIRMED: "Đã xác nhận",
  COMPLETED: "Hoàn tất",
  CANCELLED: "Đã hủy",
  EXPIRED: "Hết hạn giữ hàng",
  EXCEPTION_REVIEW: "Đang đối soát xử lý",
};

export const PAYMENT_STATUS_VI: Record<string, string> = {
  NOT_PAYABLE_YET: "Chờ xác nhận lịch hàng",
  UNPAID: "Chưa thanh toán",
  PENDING: "Chờ xác nhận chuyển khoản",
  PAID: "Đã thanh toán",
  FAILED: "Chưa thanh toán thành công",
  EXPIRED: "Đã hết hạn thanh toán",
  OVERPAID_REVIEW: "Đang rà soát khoản thanh toán",
  REFUND_PENDING: "Đang xử lý hoàn tiền",
  PARTIALLY_REFUNDED: "Đã hoàn một phần",
  REFUNDED: "Đã hoàn tiền",
};

export const FULFILLMENT_STATUS_VI: Record<string, string> = {
  PENDING: "Chờ tiếp nhận",
  PREPARING: "Cửa hàng đang chuẩn bị",
  TRANSFER_PENDING: "Đang điều chuyển giữa các chi nhánh",
  READY_FOR_PICKUP: "Sẵn sàng nhận tại quầy",
  PICKUP_OVERDUE: "Quá hạn nhận tại quầy",
  READY_TO_SHIP: "Chờ đơn vị vận chuyển",
  IN_TRANSIT: "Đang giao hàng",
  DELIVERED: "Đã giao hàng",
  PICKED_UP: "Đã nhận tại cửa hàng",
  DELIVERY_FAILED: "Giao chưa thành công",
  CANCELLED: "Đã hủy",
};

export const FULFILLMENT_MODE_VI: Record<string, string> = {
  PICKUP_IN_STOCK: "Nhận tại quầy (có sẵn)",
  TRANSFER_PICKUP: "Điều chuyển từ chi nhánh khác",
  PREORDER_PICKUP: "Đặt trước theo lịch hẹn",
  DELIVERY: "Giao hàng tận nơi",
};
