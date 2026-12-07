import type {
  BillingCycle,
  BillingProviderCode,
  DomainStatus,
  InvoiceFinancialStatus,
  PlanCode,
  SaasPlanPublic,
  SaasUsageLineItem,
  SubscriptionStatus,
  TlsPolicyMode,
} from "@/types/saas";

export function formatVndCurrencyVi(amount: number): string {
  const safe = Number.isFinite(amount) ? Math.round(amount) : 0;
  return `${safe.toLocaleString("vi-VN")} ₫`;
}

export function mapPlanCodeLabel(code: PlanCode): string {
  switch (code) {
    case "STANDARD_LOCAL":
      return "Tiêu chuẩn nội bộ";
    case "FREE":
      return "Cơ bản (0 ₫)";
    case "PRO":
      return "Chuyên nghiệp";
    case "ENTERPRISE":
      return "Doanh nghiệp";
  }
}

export function mapBillingCycleLabel(cycle: BillingCycle): string {
  return cycle === "YEARLY" ? "Theo năm" : "Theo tháng";
}

export function mapSubscriptionStatusBadge(status: SubscriptionStatus): {
  label: string;
  variant: "success" | "warning" | "danger" | "neutral";
} {
  switch (status) {
    case "ACTIVE":
      return { label: "Đang hiệu lực", variant: "success" };
    case "TRIALING":
      return { label: "Đang dùng thử", variant: "neutral" };
    case "PAST_DUE":
    case "GRACE_PERIOD":
      return { label: "Cần gia hạn thanh toán", variant: "warning" };
    case "CANCELED":
      return { label: "Đã hủy gia hạn", variant: "neutral" };
    case "EXPIRED":
      return { label: "Đã hết hạn", variant: "danger" };
  }
}

export function mapInvoiceStatusBadge(status: InvoiceFinancialStatus): {
  label: string;
  variant: "success" | "warning" | "danger" | "neutral";
} {
  switch (status) {
    case "PAID_PROVIDER_VERIFIED":
      return { label: "Đã xác nhận thanh toán", variant: "success" };
    case "PAID_ZERO_TIER":
      return { label: "Gói 0 ₫ (không thu tiền)", variant: "neutral" };
    case "ISSUED_AWAITING_PROVIDER":
      return { label: "Chờ xác nhận thanh toán", variant: "warning" };
    case "PAYMENT_FAILED":
    case "PAST_DUE":
      return { label: "Thanh toán thất bại / quá hạn", variant: "danger" };
    case "VOID":
      return { label: "Đã hủy", variant: "neutral" };
    default:
      return { label: "Bản nháp", variant: "neutral" };
  }
}

export function mapBillingProviderLabel(code: BillingProviderCode): string {
  switch (code) {
    case "UNCONFIGURED":
      return "Chưa kết nối cổng thanh toán trực tuyến";
    case "VNPAY_SIGNED":
      return "Cổng thanh toán VNPay (xác thực chữ ký)";
    case "STRIPE_SIGNED":
      return "Cổng thanh toán Stripe (xác thực chữ ký)";
    case "CUSTOM_HMAC":
      return "Cổng thanh toán doanh nghiệp (xác thực chữ ký riêng)";
  }
}

export function mapDomainStatusBadge(status: DomainStatus): {
  label: string;
  variant: "success" | "warning" | "neutral";
} {
  switch (status) {
    case "NOT_CONFIGURED":
      return { label: "Dùng tên miền mặc định", variant: "neutral" };
    case "PENDING_DNS_TXT":
      return { label: "Chưa xác minh DNS", variant: "warning" };
    case "VERIFIED_DOMAIN_POLICY":
      return { label: "Đã đối chiếu bản ghi tên miền", variant: "success" };
  }
}

export function mapTlsPolicyLabel(mode: TlsPolicyMode): string {
  return mode === "MANAGED_TLS_REQUIRED"
    ? "Yêu cầu chứng chỉ bảo mật được quản lý"
    : "Chế độ kiểm thử nội bộ không cấp chứng chỉ";
}

export function mapSlaStatusBadge(
  status: "MEETS_TARGET" | "BELOW_TARGET" | "INSUFFICIENT_TELEMETRY",
): {
  label: string;
  variant: "success" | "warning" | "neutral";
} {
  switch (status) {
    case "MEETS_TARGET":
      return { label: "Đạt mục tiêu sẵn sàng", variant: "success" };
    case "BELOW_TARGET":
      return { label: "Thấp hơn ngưỡng cam kết", variant: "warning" };
    default:
      return { label: "Chưa đủ số liệu đo thực tế", variant: "neutral" };
  }
}

export function computeUsageEstimateTotalVnd(
  plan: Pick<SaasPlanPublic, "monthly_price_vnd" | "yearly_price_vnd">,
  cycle: BillingCycle,
  usageLines: readonly SaasUsageLineItem[],
): { baseVnd: number; usageVnd: number; totalVnd: number } {
  const baseVnd = cycle === "YEARLY" ? plan.yearly_price_vnd : plan.monthly_price_vnd;
  const usageVnd = usageLines.reduce((acc, item) => acc + Math.max(0, item.amount_vnd), 0);
  return {
    baseVnd,
    usageVnd,
    totalVnd: baseVnd + usageVnd,
  };
}
