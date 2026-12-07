import type {
  PlanEventType,
  PriorityTierCode,
  ReplenishmentBlockingReason,
  ReplenishmentEligibilityStatus,
  ReplenishmentExecutionStatus,
  ReplenishmentPlanStatus,
  ReplenishmentRiskFlag,
  ReplenishmentScopeMode,
  RiskLevelCode,
  ServiceLevelCode,
  VersionChangeKind,
} from "@/types/replenishment";

const viIntFormatter = new Intl.NumberFormat("vi-VN", {
  maximumFractionDigits: 0,
});

export type ReplenishmentBadgeVariant =
  | "default"
  | "neutral"
  | "success"
  | "warning"
  | "danger"
  | "teal";

export type ReplenishmentTabId = "simulator" | "plans";

export function parseReplenishmentTab(
  raw: string | null | undefined,
): ReplenishmentTabId {
  if (raw === "plans") {
    return "plans";
  }
  return "simulator";
}

export function buildReplenishmentUrl(params: {
  tab?: ReplenishmentTabId;
  planId?: string | null;
  locationId?: string | null;
}): string {
  const sp = new URLSearchParams();
  if (params.tab && params.tab !== "simulator") {
    sp.set("tab", params.tab);
  }
  if (params.planId?.trim()) {
    sp.set("plan_id", params.planId.trim());
  }
  if (params.locationId?.trim()) {
    sp.set("location_id", params.locationId.trim());
  }
  const qs = sp.toString();
  return `/replenishment${qs ? `?${qs}` : ""}`;
}

export function mapScopeModeLabelVi(mode: ReplenishmentScopeMode): string {
  return mode === "CHAIN_SKU"
    ? "Bổ sung cấp chuỗi (về 1 kho đích)"
    : "Theo cửa hàng / kho (ưu tiên chuyển)";
}

export function mapServiceLevelShortVi(code: ServiceLevelCode): string {
  if (code === "SL_80") return "Mức phục vụ 80% — Tiết kiệm vốn";
  if (code === "SL_95") return "Mức phục vụ 95% — Ưu tiên đủ hàng";
  return "Mức phục vụ 90% — Tiêu chuẩn";
}

export function getServiceLevelZHintVi(code: ServiceLevelCode): string {
  if (code === "SL_80") return "z = 0,84";
  if (code === "SL_95") return "z = 1,64";
  return "z = 1,28";
}

export function getPlanStatusMeta(status: ReplenishmentPlanStatus): {
  label: string;
  variant: ReplenishmentBadgeVariant;
} {
  switch (status) {
    case "DRAFT":
      return { label: "Bản nháp", variant: "neutral" };
    case "PENDING_APPROVAL":
      return { label: "Chờ quản lý duyệt", variant: "warning" };
    case "APPROVED":
      return { label: "Đã phê duyệt", variant: "success" };
    case "REJECTED":
      return { label: "Đã từ chối", variant: "danger" };
    case "SUPERSEDED":
      return { label: "Đã thay thế", variant: "neutral" };
    case "CANCELLED":
      return { label: "Đã hủy", variant: "neutral" };
    default:
      return { label: "Đang xử lý", variant: "neutral" };
  }
}

export function getExecutionStatusMeta(execStatus: ReplenishmentExecutionStatus): {
  label: string;
  variant: ReplenishmentBadgeVariant;
} {
  if (execStatus === "DRAFTS_CREATED") {
    return { label: "Đã tạo đơn mua & chuyển kho nháp", variant: "teal" };
  }
  return { label: "Chưa sinh chứng từ nháp", variant: "neutral" };
}

export function getDraftDocStatusMeta(status: string): {
  label: string;
  variant: ReplenishmentBadgeVariant;
} {
  switch (status.trim().toUpperCase()) {
    case "DRAFT":
      return { label: "Bản nháp", variant: "neutral" };
    case "SUBMITTED":
      return { label: "Chờ duyệt", variant: "warning" };
    case "APPROVED":
      return { label: "Đã duyệt", variant: "teal" };
    case "IN_TRANSIT":
      return { label: "Đang vận chuyển", variant: "warning" };
    case "PARTIALLY_RECEIVED":
      return { label: "Nhận một phần", variant: "teal" };
    case "RECEIVED":
      return { label: "Đã nhận đủ", variant: "success" };
    case "CLOSED":
      return { label: "Đã đóng", variant: "neutral" };
    case "CANCELLED":
      return { label: "Đã hủy", variant: "danger" };
    default:
      return { label: "Đang xử lý", variant: "neutral" };
  }
}

export function getEligibilityMeta(status: ReplenishmentEligibilityStatus): {
  label: string;
  variant: ReplenishmentBadgeVariant;
} {
  switch (status) {
    case "RECOMMENDED_MIXED":
      return { label: "Điều chuyển + Đặt mua", variant: "teal" };
    case "RECOMMENDED_TRANSFER":
      return { label: "Điều chuyển nội bộ", variant: "default" };
    case "RECOMMENDED_BUY":
      return { label: "Đặt mua nhà cung cấp", variant: "warning" };
    case "BUDGET_DEFERRED":
      return { label: "Hoãn theo trần ngân sách", variant: "danger" };
    case "SUFFICIENT_INVENTORY_POSITION":
      return { label: "Đủ vị thế tồn kho", variant: "success" };
    case "ABSTAINED_MISSING_INPUTS":
    default:
      return { label: "Chưa đủ thông tin", variant: "neutral" };
  }
}

export function getBlockingReasonLabelVi(
  reason: ReplenishmentBlockingReason,
): string {
  switch (reason) {
    case "STOCK_LEDGER_NOT_APPLIED":
      return "Chưa áp dụng mở sổ tồn kho đầu kỳ";
    case "PRODUCT_INACTIVE":
      return "Mặt hàng đang ngừng kinh doanh";
    case "UNKNOWN_SYSTEM_LOCATION":
      return "Địa điểm chưa định danh";
    case "MISSING_VERIFIED_LOCATION_MAPPING":
      return "Cửa hàng chưa xác minh ánh xạ kênh bán";
    case "INSUFFICIENT_QUANTITY_FORECAST_HISTORY":
      return "Chưa đủ ngày lịch sử sản lượng bán";
    case "FORECAST_NOT_READY_OR_MISMATCH":
      return "Dự báo sản lượng cấp chuỗi chưa sẵn sàng hoặc lệch phiên bản";
    case "MISSING_SUPPLIER_TERMS":
      return "Chưa khai báo điều khoản nhà cung cấp";
    case "UNEXPLAINED_STORE_CALENDAR_GAPS":
      return "Chuỗi ngày cửa hàng thiếu lịch nghỉ xác nhận";
    default:
      return "Thiếu dữ liệu đầu vào";
  }
}

export function getRiskFlagLabelVi(flag: ReplenishmentRiskFlag): string {
  switch (flag) {
    case "STOCKOUT_IMMINENT":
      return "Nguy cơ cạn quầy ngắn hạn";
    case "INTERMITTENT_OR_SPARSE_DEMAND":
      return "Sức mua ngắt quãng";
    case "HIGH_MOQ_OR_MULTIPLE_ROUNDING_UPLIFT":
      return "Làm tròn lô đặt cao";
    case "CONTRACT_PRICE_ABOVE_VERIFIED_AVG_COST":
      return "Giá hợp đồng cao hơn bình quân tồn";
    case "UNVERIFIED_OPENING_STOCK_COST":
      return "Còn tồn đầu kỳ chưa xác thực giá vốn";
    case "OPEN_OVERDUE_SUPPLIER_PO":
      return "Có đơn mua quá hạn giao";
    case "BUDGET_TRIMMED_OR_DEFERRED":
      return "Đã cắt giảm / hoãn theo ngân sách";
    default:
      return "Cần rà soát vận hành";
  }
}

export function getPriorityMeta(tier: PriorityTierCode): {
  label: string;
  variant: ReplenishmentBadgeVariant;
} {
  if (tier === "P1_CRITICAL") {
    return { label: "Ưu tiên 1", variant: "danger" };
  }
  if (tier === "P2_HIGH") {
    return { label: "Ưu tiên 2", variant: "warning" };
  }
  return { label: "Ưu tiên 3", variant: "neutral" };
}

export function getRiskLevelMeta(level: RiskLevelCode): {
  label: string;
  variant: ReplenishmentBadgeVariant;
} {
  if (level === "HIGH") {
    return { label: "Rủi ro cao", variant: "danger" };
  }
  if (level === "MEDIUM") {
    return { label: "Rủi ro trung bình", variant: "warning" };
  }
  return { label: "Rủi ro thấp", variant: "success" };
}

export function getVersionChangeLabelVi(kind: VersionChangeKind): string {
  if (kind === "MANAGER_ADJUSTMENT") {
    return "Quản lý điều chỉnh số lượng / ngân sách";
  }
  if (kind === "SNAPSHOT_REFRESH") {
    return "Làm mới theo phiên bản dữ liệu hiện hành";
  }
  return "Tính toán khởi tạo ban đầu";
}

export function getPlanEventLabelVi(eventType: PlanEventType): string {
  switch (eventType) {
    case "CREATED_DRAFT":
      return "Tạo bản nháp kế hoạch";
    case "ADJUSTED_VERSION":
      return "Lưu phiên bản điều chỉnh";
    case "SNAPSHOT_REFRESHED":
      return "Làm mới dẫn chứng dữ liệu";
    case "SUBMITTED":
      return "Gửi chờ quản lý phê duyệt";
    case "APPROVED":
      return "Phê duyệt kế hoạch bổ sung";
    case "REJECTED":
      return "Từ chối kế hoạch";
    case "CANCELLED":
      return "Hủy kế hoạch";
    case "DRAFTS_GENERATED":
      return "Sinh đơn mua & phiếu chuyển kho nháp";
    case "OUTCOME_RECORDED":
      return "Đối chiếu thực nhận & quan sát trước–sau";
    default:
      return "Cập nhật kế hoạch";
  }
}

export function formatSuggestedQuantityVi(
  qty: number | null | undefined,
  unit: string | null | undefined,
  isAbstained = false,
): string {
  if (isAbstained || qty === null || qty === undefined) {
    return "Chưa đủ thông tin";
  }
  return `${viIntFormatter.format(qty)} ${unit || "đơn vị"}`;
}

export function parseNonNegativeIntInput(raw: string): {
  ok: boolean;
  value: number | null;
  errorVi?: string;
} {
  const trimmed = raw.trim();
  if (!trimmed) {
    return { ok: true, value: null };
  }
  if (!/^\d+$/.test(trimmed)) {
    return {
      ok: false,
      value: null,
      errorVi: "Vui lòng nhập số nguyên không âm (không nhập số thập phân).",
    };
  }
  const num = Number(trimmed);
  if (!Number.isSafeInteger(num) || num < 0 || num > 999_999_999_999) {
    return {
      ok: false,
      value: null,
      errorVi: "Giá trị vượt ngoài phạm vi cho phép.",
    };
  }
  return { ok: true, value: num };
}

export function makeReplenishmentIdempotencyKey(prefix: string): string {
  const rand = Math.random().toString(36).slice(2, 10);
  return `${prefix}-${Date.now()}-${rand}`;
}

const TECHNICAL_ERROR_RE =
  /FastAPI|Python|SQLAlchemy|Traceback|\bHTTP\s*\d{3}\b|BACKEND_UNREACHABLE|DATABASE_UNAVAILABLE|AUTH_NOT_CONFIGURED/i;

export function classifyReplenishmentError(
  error: unknown,
  fallback = "Không thể xử lý yêu cầu kế hoạch bổ sung hàng lúc này.",
): string {
  if (typeof error === "object" && error !== null) {
    const rec = error as { isNetworkError?: unknown; message?: unknown };
    if (rec.isNetworkError === true) {
      return fallback;
    }
    if (typeof rec.message === "string") {
      const cleaned = rec.message.trim();
      if (cleaned.length > 0 && !TECHNICAL_ERROR_RE.test(cleaned)) {
        return cleaned;
      }
    }
  }
  if (error instanceof Error) {
    const cleaned = error.message.trim();
    if (cleaned.length > 0 && !TECHNICAL_ERROR_RE.test(cleaned)) {
      return cleaned;
    }
  }
  return fallback;
}
