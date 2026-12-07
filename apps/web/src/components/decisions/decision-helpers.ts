import type { DataMode } from "@/types/dashboard";
import type {
  AlertFilter,
  ForecastContextSummary,
  InventorySummary,
  OverviewStatus,
  ProductAlertSeverity,
  ProductAlertType,
  RuleEvaluationItem,
  RuleStatus,
  WindowDays,
} from "@/types/recommendations";
import type {
  DecisionConfounderCode,
  DecisionEvaluationStatus,
  DecisionExecutionMode,
  DecisionExecutionStatus,
  DecisionOutcomeVerdict,
  DecisionPriorityTier,
  DecisionProposalStatus,
  DecisionProposalType,
  DecisionRiskLevel,
} from "@/types/decisions-governance";

export interface RuleStatusMeta {
  label: string;
  badgeVariant: "warning" | "success" | "neutral";
}

export interface OverviewStatusMeta {
  label: string;
  description: string;
  badgeVariant: "warning" | "success" | "neutral";
}

export interface DecisionErrorState {
  title: string;
  message: string;
  isRetryable: boolean;
}

export interface ProductAlertBadgeMeta {
  label: string;
  variant: "danger" | "warning" | "neutral" | "success" | "teal";
}

export const ALERT_FILTER_OPTIONS: readonly {
  value: AlertFilter;
  label: string;
}[] = [
  { value: "ALL", label: "Tất cả sản phẩm" },
  { value: "ATTENTION", label: "Cần xem xét ngay" },
  { value: "OUT_OF_STOCK", label: "Đã hết hàng" },
  { value: "LOW_STOCK", label: "Tồn kho thấp" },
  { value: "MISSING_DATA", label: "Thiếu dữ liệu đối chiếu" },
  { value: "HIGH_STOCK", label: "Tồn kho cao" },
] as const;

export const DECISION_AI_SUGGESTED_QUESTIONS: readonly string[] = [
  "Tóm tắt các mặt hàng đang bán tốt nhưng tồn kho thấp cần ưu tiên xem xét.",
  "Những mặt hàng nào đã hết hàng nhưng vẫn có sức mua trong kỳ?",
  "Đánh giá chung giữa tốc độ bán gần đây, tồn kho hiện tại và các giới hạn dữ liệu.",
] as const;

export function formatRulePercent(
  value: number | null | undefined,
  options: { signed?: boolean } = {},
): string {
  if (value === null || value === undefined || Number.isNaN(value)) {
    return "Chưa đủ căn cứ";
  }
  const normalized =
    Object.is(value, -0) || Math.abs(value) < 0.005 ? 0 : value;
  const prefix = options.signed && normalized > 0 ? "+" : "";
  return `${prefix}${normalized.toFixed(2).replace(".", ",")}%`;
}

export function formatDaysOfCover(
  days: number | null | undefined,
  unitsSoldInWindow: number,
): string {
  if (unitsSoldInWindow <= 0) {
    return "Chưa phát sinh bán";
  }
  if (days === null || days === undefined || Number.isNaN(days)) {
    return "Chưa đủ dữ liệu";
  }
  return `${days.toFixed(1).replace(".", ",")} ngày`;
}

export function formatAverageDailyUnits(value: number): string {
  return `${value.toFixed(2).replace(".", ",")} / ngày`;
}

export function getRuleStatusMeta(status: RuleStatus): RuleStatusMeta {
  switch (status) {
    case "TRIGGERED":
      return {
        label: "Cần xem xét",
        badgeVariant: "warning",
      };
    case "NOT_TRIGGERED":
      return {
        label: "Chưa kích hoạt",
        badgeVariant: "success",
      };
    case "INSUFFICIENT_DATA":
      return {
        label: "Chưa đủ dữ liệu",
        badgeVariant: "neutral",
      };
    case "NOT_APPLICABLE":
      return {
        label: "Không áp dụng",
        badgeVariant: "neutral",
      };
  }
}

export function getProductAlertBadgeMeta(
  severity: ProductAlertSeverity,
  alertType: ProductAlertType,
): ProductAlertBadgeMeta {
  if (alertType === "OUT_OF_STOCK_WITH_DEMAND" || alertType === "HIGH_DEMAND_LOW_STOCK") {
    return {
      label:
        alertType === "OUT_OF_STOCK_WITH_DEMAND"
          ? "Hết hàng có sức mua"
          : "Bán tốt, tồn thấp",
      variant: "danger",
    };
  }
  if (alertType === "OUT_OF_STOCK" || alertType === "BELOW_REORDER_POINT") {
    return {
      label: alertType === "OUT_OF_STOCK" ? "Hết tồn kho" : "Dưới ngưỡng tối thiểu",
      variant: "warning",
    };
  }
  if (alertType === "MISSING_PRODUCT_DATA" || severity === "INSUFFICIENT_DATA") {
    return {
      label: "Thiếu dữ liệu",
      variant: "neutral",
    };
  }
  if (alertType === "SLOW_MOVING_HIGH_STOCK") {
    return {
      label: "Tồn kho cao",
      variant: "teal",
    };
  }
  return {
    label: "Ổn định",
    variant: "success",
  };
}

export function getInventoryStatusBanner(
  inventory: InventorySummary,
): {
  title: string;
  message: string;
  tone: "warning" | "neutral";
} | null {
  switch (inventory.status) {
    case "NO_PRODUCTS":
      return {
        title: "Chưa có danh mục sản phẩm",
        message:
          "Vui lòng nhập danh mục sản phẩm và số lượng tồn kho trước để đối chiếu cảnh báo nhập hàng.",
        tone: "neutral",
      };
    case "NO_INVENTORY_SNAPSHOT":
      return {
        title: "Chưa có số liệu kiểm kê tồn kho",
        message:
          "Đã có danh mục sản phẩm nhưng chưa có dữ liệu tồn kho thực tế. Hệ thống không tự suy tồn kho từ doanh thu bán hàng.",
        tone: "warning",
      };
    case "SOURCE_MISMATCH":
      return {
        title: "Nguồn sản phẩm và bán hàng chưa đồng bộ",
        message:
          inventory.provenance_message ||
          "Nguồn danh mục sản phẩm và nguồn bán hàng hiện chưa khớp nhau nên hệ thống tạm ẩn đối chiếu tồn kho.",
        tone: "warning",
      };
    case "UNAVAILABLE":
      return {
        title: "Chưa kết nối được dữ liệu tồn kho",
        message:
          inventory.provenance_message ||
          "Hiện chưa thể đọc số liệu tồn kho. Vui lòng thử lại sau.",
        tone: "neutral",
      };
    case "READY":
      return null;
  }
}

export function getForecastSummaryStatusMeta(forecast: ForecastContextSummary): {
  label: string;
  badgeVariant: "success" | "warning" | "neutral";
} {
  switch (forecast.status) {
    case "READY":
      return { label: "Đã đồng bộ dữ liệu", badgeVariant: "success" };
    case "SOURCE_MISMATCH":
      return { label: "Cần cập nhật lại dự báo", badgeVariant: "warning" };
    case "NOT_TRAINED":
      return { label: "Chưa có dự báo", badgeVariant: "neutral" };
    case "UNAVAILABLE":
      return { label: "Chưa sẵn sàng", badgeVariant: "neutral" };
  }
}

export function getOverviewStatusMeta(
  status: OverviewStatus,
  triggeredCount: number,
): OverviewStatusMeta {
  if (status === "EMPTY") {
    return {
      label: "Chưa có dữ liệu",
      description:
        "Không có giao dịch trong kỳ hiện tại theo bộ lọc đang chọn.",
      badgeVariant: "neutral",
    };
  }
  if (status === "PARTIAL") {
    return {
      label: "Đủ dữ liệu một phần",
      description:
        "Một số tiêu chí thiếu số ngày đối chiếu đầy đủ; các tiêu chí đủ căn cứ vẫn được đánh giá độc lập.",
      badgeVariant: "warning",
    };
  }
  if (triggeredCount > 0) {
    return {
      label: "Có dấu hiệu cần xem xét",
      description: `Phát hiện ${triggeredCount} tiêu chí vượt ngưỡng tham khảo trong kỳ đánh giá.`,
      badgeVariant: "warning",
    };
  }
  return {
    label: "Chưa có biến động bất thường",
    description:
      "Các tiêu chí tổng hợp theo kỳ đang nằm trong ngưỡng ổn định theo bộ lọc hiện tại.",
    badgeVariant: "success",
  };
}

const REASON_LABELS: Record<string, string> = {
  CURRENT_PERIOD_EMPTY: "Kỳ hiện tại chưa có giao dịch bán hàng.",
  PREVIOUS_PERIOD_EMPTY: "Kỳ liền trước chưa có giao dịch để đối chiếu.",
  INCOMPLETE_CURRENT_PERIOD: "Kỳ hiện tại chưa đủ số ngày giao dịch theo cửa sổ chọn.",
  INCOMPLETE_PREVIOUS_PERIOD: "Kỳ liền trước chưa đủ số ngày giao dịch theo cửa sổ chọn.",
  ZERO_PREVIOUS_REVENUE: "Doanh thu kỳ liền trước bằng 0 nên không tính tỷ lệ biến động.",
  ZERO_CURRENT_REVENUE: "Doanh thu kỳ hiện tại bằng 0 nên chưa tính tỷ trọng.",
  CATEGORY_FILTER_ACTIVE: "Đang lọc riêng theo một danh mục sản phẩm.",
};

export function getReasonCodeLabel(reasonCode: string | null): string | null {
  if (!reasonCode) {
    return null;
  }
  return REASON_LABELS[reasonCode] ?? "Chưa đáp ứng điều kiện áp dụng tiêu chí.";
}

export function getDecisionClassificationBadge(dataMode: DataMode): {
  label: string;
  variant: "teal" | "success" | "default";
} {
  if (dataMode === "REAL_DATA") {
    return { label: "Nguồn dữ liệu vận hành", variant: "success" };
  }
  if (dataMode === "EXTERNAL_RESEARCH_DATA") {
    return { label: "Nguồn dữ liệu nghiên cứu", variant: "default" };
  }
  return { label: "Nguồn dữ liệu phân tích", variant: "teal" };
}

export function splitRulesByActivation(rules: readonly RuleEvaluationItem[]): {
  triggered: RuleEvaluationItem[];
  remaining: RuleEvaluationItem[];
} {
  const triggered: RuleEvaluationItem[] = [];
  const remaining: RuleEvaluationItem[] = [];
  for (const rule of rules) {
    if (rule.status === "TRIGGERED") {
      triggered.push(rule);
    } else {
      remaining.push(rule);
    }
  }
  return { triggered, remaining };
}

export function normalizeWindowDays(raw: unknown): WindowDays {
  if (raw === 7 || raw === 14 || raw === 30) {
    return raw;
  }
  if (raw === "14") {
    return 14;
  }
  if (raw === "30") {
    return 30;
  }
  return 7;
}

export function classifyRecommendationsError(error: unknown): DecisionErrorState {
  if (
    typeof error === "object" &&
    error !== null &&
    "errorCode" in error &&
    typeof (error as { errorCode: unknown }).errorCode === "string"
  ) {
    const err = error as {
      errorCode: string;
    };

    switch (err.errorCode) {
      case "BACKEND_UNREACHABLE":
        return {
          title: "Không thể kết nối máy chủ",
          message: "Không thể tải dữ liệu. Vui lòng thử lại.",
          isRetryable: true,
        };
      case "DECISION_CONTEXT_INVALID":
        return {
          title: "Dữ liệu kỳ đối chiếu chưa nhất quán",
          message:
            "Không thể đối chiếu số liệu trong khoảng ngày này. Vui lòng thử lại.",
          isRetryable: true,
        };
      case "LAKEHOUSE_NOT_READY":
        return {
          title: "Dữ liệu phân tích chưa sẵn sàng",
          message: "Không thể tải dữ liệu. Vui lòng thử lại.",
          isRetryable: true,
        };
      case "VALIDATION_ERROR":
        return {
          title: "Bộ lọc chưa hợp lệ",
          message:
            "Vui lòng kiểm tra lại khoảng ngày, từ khóa hoặc danh mục đã chọn.",
          isRetryable: true,
        };
      default:
        return {
          title: "Không thể tải cảnh báo hỗ trợ quyết định",
          message: "Không thể tải dữ liệu. Vui lòng thử lại.",
          isRetryable: true,
        };
    }
  }

  return {
    title: "Đã xảy ra lỗi khi tải hỗ trợ quyết định",
    message: "Không thể tải dữ liệu. Vui lòng thử lại.",
    isRetryable: true,
  };
}

export type DecisionTabId =
  | "alerts"
  | "anomalies"
  | "inbox"
  | "proposals"
  | "outcomes";

export interface DecisionBadgeMeta {
  label: string;
  variant: "default" | "teal" | "success" | "warning" | "danger" | "neutral";
}

export const DECISION_PROPOSAL_TYPE_OPTIONS: readonly {
  value: DecisionProposalType;
  label: string;
  supportsTaskExecution: boolean;
}[] = [
  {
    value: "PRICE_ADJUSTMENT",
    label: "Điều chỉnh giá bán",
    supportsTaskExecution: true,
  },
  {
    value: "ASSORTMENT_FOCUS",
    label: "Tập trung danh mục / mặt hàng",
    supportsTaskExecution: true,
  },
  {
    value: "TARGET_PACING_RECOVERY",
    label: "Bù nhịp tiến độ mục tiêu",
    supportsTaskExecution: true,
  },
  {
    value: "DATA_HYGIENE_ACTION",
    label: "Chuẩn hóa dữ liệu bán hàng & kho",
    supportsTaskExecution: true,
  },
  {
    value: "STOCK_REPLENISHMENT_ADVISORY",
    label: "Đề xuất tham khảo bổ sung tồn kho",
    supportsTaskExecution: false,
  },
  {
    value: "PROMOTION_CAMPAIGN_ADVISORY",
    label: "Đề xuất tham khảo chương trình ưu đãi",
    supportsTaskExecution: false,
  },
] as const;

export const DECISION_CONFOUNDER_OPTIONS: readonly {
  code: DecisionConfounderCode;
  label: string;
}[] = [
  {
    code: "EXTERNAL_PROMOTION_OVERLAP",
    label: "Trùng thời điểm ưu đãi hoặc giảm giá bên ngoài",
  },
  {
    code: "SEASONALITY_SHIFT",
    label: "Biến động mùa vụ tự nhiên theo tuần hoặc dịp mua sắm",
  },
  {
    code: "COMPETITOR_OR_PRICING_CHANGE",
    label: "Biến động giá bán thị trường hoặc đối thủ cạnh tranh",
  },
  {
    code: "SUPPLY_DISRUPTION",
    label: "Gián đoạn nguồn hàng hoặc biến động tồn kho nhà cung cấp",
  },
  {
    code: "DATA_SYNC_DELAY",
    label: "Độ trễ đồng bộ hoặc cập nhật số liệu bán hàng",
  },
  {
    code: "STORE_EVENT",
    label: "Sự kiện nội bộ cửa hàng (sửa chữa, trưng bày, nhân sự)",
  },
] as const;

export function parseDecisionTabParam(raw: string | null | undefined): DecisionTabId {
  if (
    raw === "anomalies" ||
    raw === "inbox" ||
    raw === "proposals" ||
    raw === "outcomes"
  ) {
    return raw;
  }
  return "alerts";
}

export function buildDecisionUrl(params: {
  tab?: DecisionTabId;
  proposalId?: string | null;
}): string {
  const search = new URLSearchParams();
  if (params.tab && params.tab !== "alerts") {
    search.set("tab", params.tab);
  }
  if (params.proposalId && params.proposalId.trim()) {
    search.set("proposal_id", params.proposalId.trim());
  }
  const qs = search.toString();
  return qs ? `/decisions?${qs}` : "/decisions";
}

export function getProposalStatusMeta(status: DecisionProposalStatus): DecisionBadgeMeta {
  switch (status) {
    case "DRAFT":
      return { label: "Nháp", variant: "neutral" };
    case "PENDING_APPROVAL":
      return { label: "Chờ phê duyệt", variant: "warning" };
    case "APPROVED":
      return { label: "Đã phê duyệt", variant: "success" };
    case "REJECTED":
      return { label: "Từ chối", variant: "danger" };
    case "SUPERSEDED":
      return { label: "Đã thay thế", variant: "neutral" };
    case "CANCELLED":
      return { label: "Đã hủy", variant: "neutral" };
  }
}

export function getPriorityTierMeta(tier: DecisionPriorityTier): DecisionBadgeMeta {
  switch (tier) {
    case "P1_CRITICAL":
      return { label: "Ưu tiên 1 · Gấp", variant: "danger" };
    case "P2_HIGH":
      return { label: "Ưu tiên 2 · Cao", variant: "warning" };
    case "P3_MODERATE":
      return { label: "Ưu tiên 3 · Trung bình", variant: "teal" };
  }
}

export function getRiskLevelMeta(risk: DecisionRiskLevel): DecisionBadgeMeta {
  switch (risk) {
    case "HIGH":
      return { label: "Rủi ro cao", variant: "danger" };
    case "MEDIUM":
      return { label: "Rủi ro trung bình", variant: "warning" };
    case "LOW":
      return { label: "Rủi ro thấp", variant: "success" };
  }
}

export function getProposalTypeLabel(proposalType: DecisionProposalType): string {
  const matched = DECISION_PROPOSAL_TYPE_OPTIONS.find((item) => item.value === proposalType);
  return matched ? matched.label : "Đề xuất điều hành";
}

export function getExecutionModeMeta(mode: DecisionExecutionMode): DecisionBadgeMeta {
  if (mode === "MANUAL_TASK_EXECUTION") {
    return { label: "Tạo công việc vận hành", variant: "teal" };
  }
  return { label: "Chỉ lưu tham khảo · Chưa đủ tham số", variant: "neutral" };
}

export function getExecutionStatusLabel(status: DecisionExecutionStatus): string {
  switch (status) {
    case "NOT_STARTED":
      return "Chưa triển khai";
    case "PARTIALLY_EXECUTED":
      return "Thực hiện một phần";
    case "EXECUTED_AS_PLANNED":
      return "Thực hiện đúng kế hoạch";
    case "DEVIATED":
      return "Điều chỉnh khác kế hoạch";
    case "CANCELLED":
      return "Tạm dừng / Hủy triển khai";
  }
}

export function getEvaluationStatusMeta(status: DecisionEvaluationStatus): DecisionBadgeMeta {
  switch (status) {
    case "AWAITING_OUTCOME_WINDOW":
      return { label: "Đang chờ đủ cửa sổ sau", variant: "neutral" };
    case "PARTIAL_WINDOW_OBSERVED":
      return { label: "Quan sát một phần cửa sổ", variant: "warning" };
    case "OBSERVATIONAL_READY":
      return { label: "Đã ghi nhận trước–sau", variant: "teal" };
    case "INSUFFICIENT_EVIDENCE":
      return { label: "Chưa đủ số liệu đối chiếu", variant: "neutral" };
  }
}

export function getOutcomeVerdictMeta(verdict: DecisionOutcomeVerdict): DecisionBadgeMeta {
  switch (verdict) {
    case "POSITIVE_OBSERVED":
      return { label: "Tăng so với kỳ trước", variant: "success" };
    case "NEUTRAL_OR_MIXED":
      return { label: "Biến động trung tính", variant: "neutral" };
    case "NEGATIVE_OBSERVED":
      return { label: "Giảm so với kỳ trước", variant: "danger" };
    case "PENDING_OBSERVATION":
      return { label: "Chờ đủ dữ liệu theo dõi", variant: "neutral" };
    case "INCONCLUSIVE":
      return { label: "Chưa kết luận được", variant: "warning" };
  }
}

export function getAuditEventLabel(eventType: string): string {
  switch (eventType) {
    case "CREATED":
      return "Tạo đề xuất";
    case "VERSION_CREATED":
      return "Tạo phiên bản mới";
    case "SUBMITTED":
      return "Gửi chờ phê duyệt";
    case "APPROVED":
      return "Phê duyệt quyết định";
    case "REJECTED":
      return "Từ chối đề xuất";
    case "ASSIGNED":
      return "Cập nhật người phụ trách";
    case "ACTION_EXECUTED":
      return "Tạo công việc vận hành";
    case "OUTCOME_EVALUATED":
      return "Đánh giá kết quả trước–sau";
    default:
      return "Cập nhật nhật ký";
  }
}

export function formatDecisionSnapshotLabelVi(
  snapshotId: string | null | undefined,
): string {
  if (!snapshotId || !snapshotId.trim()) {
    return "Chưa chốt phiên";
  }
  const cleaned = snapshotId.trim();
  const dateMatch = cleaned.match(/(\d{4})(\d{2})(\d{2})/);
  if (dateMatch) {
    return `Phiên chụp ${dateMatch[3]}/${dateMatch[2]}/${dateMatch[1]}`;
  }
  return "Phiên dữ liệu đã chốt";
}

export function classifyDecisionGovernanceError(
  error: unknown,
  fallback = "Thao tác trên đề xuất chưa hoàn tất. Vui lòng thử lại.",
): string {
  if (typeof error === "object" && error !== null && "errorCode" in error) {
    const err = error as { errorCode?: unknown; message?: unknown };
    const code = typeof err.errorCode === "string" ? err.errorCode : "";
    const msg = typeof err.message === "string" ? err.message.trim() : "";

    switch (code) {
      case "DECISION_EVIDENCE_STALE":
        return "Số liệu nền của đề xuất đã cũ hơn dữ liệu mới nhất. Vui lòng bấm đồng bộ phiên bản mới trước khi phê duyệt.";
      case "DECISION_VERSION_CONFLICT":
        return "Đề xuất vừa được cập nhật sang phiên bản mới hơn. Vui lòng tải lại để xem bản mới nhất.";
      case "DECISION_ACTION_CAPABILITY_NOT_READY":
        return "Loại đề xuất này chưa đủ tham số đặt hàng hoặc chiến dịch nên chỉ lưu tham khảo, không thể tạo lệnh thực thi.";
      case "DECISION_PROPOSAL_ACCESS_DENIED":
      case "LOCATION_ACCESS_DENIED":
      case "ROLE_PERMISSION_DENIED":
        return "Bạn không có quyền thực hiện thao tác này hoặc đề xuất thuộc chi nhánh khác.";
      case "DECISION_PROPOSAL_CONFLICT":
        return msg || "Trạng thái hiện tại của đề xuất không cho phép thao tác này.";
      case "VALIDATION_ERROR":
      case "DECISION_VALIDATION_ERROR":
        return msg || "Thông tin nhập chưa hợp lệ. Vui lòng kiểm tra lại các trường bắt buộc.";
      default:
        break;
    }
  }
  return fallback;
}
