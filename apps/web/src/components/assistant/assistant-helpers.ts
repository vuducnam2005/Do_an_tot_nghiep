import type {
  AgentActionStatus,
  AgentRunStatus,
  AiProviderStatus,
  AssistantOriginSurface,
  AssistantScopeState,
  AssistantToolCallStatus,
  AssistantVerificationStatus,
  AssistantWorkspaceTab,
  CostStatusType,
  EvalHumanReviewStatusType,
  EvalHumanVerdictType,
  KnowledgeTrustTier,
  LiveObservationStatusType,
  UsageStatusType,
} from "@/types/ai";
import type { DataMode } from "@/types/dashboard";
import type { MetricCompareMode, MetricGrain } from "@/types/metrics";
import type { ReportType } from "@/types/reports";

export const SUGGESTED_ASSISTANT_QUESTIONS: readonly string[] = [
  "Những sản phẩm nào đóng góp doanh thu nhiều nhất trong kỳ này?",
  "So sánh tổng doanh thu và số đơn hàng với kỳ liền trước?",
  "Cơ cấu doanh thu theo danh mục đang phân bổ như thế nào?",
  "Lập bản nháp báo cáo hiệu quả sản phẩm trong phạm vi đang chọn?",
];

export const ORIGIN_SURFACE_LABELS_VI: Readonly<
  Record<AssistantOriginSurface, string>
> = {
  assistant: "Trợ lý phân tích",
  dashboard: "Tổng quan điều hành",
  analytics: "Phân tích chuyên sâu",
  reports: "Báo cáo kinh doanh",
  forecasting: "Dự báo nhu cầu",
  quality: "Chất lượng dữ liệu",
};

const VALID_ORIGINS: ReadonlySet<string> = new Set([
  "assistant",
  "dashboard",
  "analytics",
  "reports",
  "forecasting",
  "quality",
]);

const VALID_GRAINS: ReadonlySet<string> = new Set([
  "day",
  "week",
  "month",
  "year",
]);

const VALID_COMPARE_MODES: ReadonlySet<string> = new Set([
  "none",
  "previous_period",
  "same_period_last_year",
]);

const VALID_REPORT_TYPES: ReadonlySet<string> = new Set([
  "daily_revenue",
  "period_revenue",
  "product_performance",
  "store_performance",
  "variance_comparison",
  "data_quality_governance",
  "current_inventory",
  "revenue_forecast_7d",
]);

export interface AiStatusPresentation {
  badgeLabel: string;
  badgeVariant: "success" | "warning" | "danger" | "neutral";
  canSubmit: boolean;
  disabledReason: string;
}

export function getAiStatusPresentation(
  status: AiProviderStatus | null,
  hasStatusError: boolean,
): AiStatusPresentation {
  if (hasStatusError) {
    return {
      badgeLabel: "Tạm thời chưa sẵn sàng",
      badgeVariant: "danger",
      canSubmit: false,
      disabledReason:
        "Trợ lý phân tích tạm thời chưa sẵn sàng. Vui lòng thử lại.",
    };
  }

  if (!status) {
    return {
      badgeLabel: "Đang xử lý",
      badgeVariant: "neutral",
      canSubmit: false,
      disabledReason: "Đang kiểm tra trạng thái sẵn sàng của trợ lý...",
    };
  }

  if (status.can_generate && status.status === "READY_WITH_API_KEY") {
    return {
      badgeLabel: "Sẵn sàng",
      badgeVariant: "success",
      canSubmit: true,
      disabledReason: "",
    };
  }

  return {
    badgeLabel: "Tạm thời chưa sẵn sàng",
    badgeVariant: "warning",
    canSubmit: false,
    disabledReason:
      "Trợ lý phân tích tạm thời chưa sẵn sàng. Vui lòng thử lại sau.",
  };
}

export type AiErrorKind =
  | "empty"
  | "validation"
  | "unavailable"
  | "rate_limit"
  | "timeout"
  | "provider_error"
  | "network";

export interface AiErrorPresentation {
  kind: AiErrorKind;
  title: string;
  guidance: string;
}

export function classifyAiError(
  errorCode: string,
  status: number | null,
): AiErrorPresentation {
  if (errorCode === "BACKEND_UNREACHABLE" || status === null) {
    return {
      kind: "network",
      title: "Không thể kết nối máy chủ",
      guidance:
        "Vui lòng kiểm tra kết nối và bấm Thử lại khi đường truyền ổn định.",
    };
  }
  if (errorCode === "AI_CONTEXT_EMPTY") {
    return {
      kind: "empty",
      title: "Chưa có dữ liệu phù hợp trong kỳ đã chọn",
      guidance:
        "Chưa tìm thấy giao dịch hợp lệ trong khoảng ngày hoặc danh mục đã chọn. Hãy mở rộng khoảng ngày hoặc đặt lại bộ lọc.",
    };
  }
  if (errorCode === "AI_CONVERSATION_CONFLICT" || status === 409) {
    return {
      kind: "validation",
      title: "Cuộc trò chuyện đã đạt giới hạn lượt lưu trữ",
      guidance:
        "Hãy bấm Cuộc trò chuyện mới ở cột bên trái để tiếp tục đặt câu hỏi.",
    };
  }
  if (errorCode === "LOCATION_ACCESS_DENIED" || status === 403) {
    return {
      kind: "validation",
      title: "Ngoài phạm vi đơn vị hoặc quyền truy cập",
      guidance:
        "Tài khoản hiện tại không có quyền tra cứu chi nhánh hoặc nguồn dữ liệu này.",
    };
  }
  if (
    errorCode === "VALIDATION_ERROR" ||
    errorCode === "AI_TOOL_VALIDATION_ERROR" ||
    status === 422
  ) {
    return {
      kind: "validation",
      title: "Câu hỏi hoặc bộ lọc chưa hợp lệ",
      guidance:
        "Kiểm tra lại độ dài câu hỏi (3–500 ký tự), danh mục và khoảng ngày hợp lệ.",
    };
  }
  if (errorCode === "AI_QUOTA_EXCEEDED") {
    return {
      kind: "rate_limit",
      title: "Đã đạt hạn mức tra cứu trong ngày",
      guidance:
        "Tài khoản hoặc đơn vị đã sử dụng hết hạn mức lượt hỏi hoặc ngân sách ngày. Vui lòng thử lại vào ngày mai hoặc liên hệ quản trị viên điều chỉnh hạn mức.",
    };
  }
  if (errorCode === "AI_RATE_LIMITED" || errorCode === "AI_BUSY" || status === 429) {
    return {
      kind: "rate_limit",
      title:
        errorCode === "AI_BUSY"
          ? "Hệ thống đang xử lý một yêu cầu khác"
          : "Hệ thống đang bận",
      guidance: "Vui lòng đợi ít giây rồi bấm Thử lại.",
    };
  }
  if (
    errorCode === "AI_PROVIDER_TIMEOUT" ||
    errorCode === "GATEWAY_TIMEOUT" ||
    status === 504
  ) {
    return {
      kind: "timeout",
      title: "Phản hồi quá thời gian chờ",
      guidance:
        "Hệ thống đang xử lý lâu hơn dự kiến. Vui lòng bấm Thử lại.",
    };
  }
  if (
    errorCode === "AI_NOT_CONFIGURED" ||
    errorCode === "AI_SDK_MISSING" ||
    errorCode === "AI_GENERATION_DISABLED" ||
    errorCode === "LAKEHOUSE_NOT_READY" ||
    errorCode === "DATA_SOURCE_UNAVAILABLE" ||
    errorCode === "AI_CONVERSATION_STORE_NOT_CONFIGURED" ||
    status === 503
  ) {
    return {
      kind: "unavailable",
      title: "Tạm thời chưa sẵn sàng",
      guidance:
        "Trợ lý phân tích tạm thời chưa sẵn sàng. Vui lòng bấm Thử lại sau.",
    };
  }
  return {
    kind: "provider_error",
    title: "Không thể tạo câu trả lời lúc này",
    guidance: "Đã xảy ra gián đoạn khi xử lý câu hỏi. Vui lòng bấm Thử lại.",
  };
}

export function normalizeQuestionDraft(rawQuestion: string): string {
  return rawQuestion
    .replace(/[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]/g, "")
    .replace(/\s+/g, " ")
    .trim();
}

export function validateAssistantForm(
  question: string,
  startDate: string,
  endDate: string,
): string | null {
  if (startDate && endDate && startDate > endDate) {
    return "Ngày bắt đầu không được lớn hơn ngày kết thúc.";
  }
  const normalized = normalizeQuestionDraft(question);
  if (normalized.length < 3 || normalized.length > 500) {
    return "Câu hỏi phân tích phải có độ dài từ 3 đến 500 ký tự.";
  }
  return null;
}

export interface ClassificationBadgeInfo {
  label: string;
  variant: "teal" | "neutral" | "default";
}

export function getClassificationBadgeInfo(
  classification: DataMode,
): ClassificationBadgeInfo {
  if (classification === "REAL_DATA") {
    return {
      label: "Nguồn dữ liệu vận hành",
      variant: "default",
    };
  }
  if (classification === "EXTERNAL_RESEARCH_DATA") {
    return {
      label: "Nguồn dữ liệu nghiên cứu",
      variant: "neutral",
    };
  }
  return {
    label: "Nguồn dữ liệu phân tích",
    variant: "teal",
  };
}

export interface AssistantSubmitGuardInput {
  statusPresentation: AiStatusPresentation;
  analyticsLoading: boolean;
  analyticsError: string;
  analyticsTotalRecords: number | null;
}

export interface AssistantSubmitGuard {
  canSubmit: boolean;
  reason: string;
}

export function getAssistantSubmitGuard({
  statusPresentation,
  analyticsLoading,
  analyticsError,
  analyticsTotalRecords,
}: AssistantSubmitGuardInput): AssistantSubmitGuard {
  if (!statusPresentation.canSubmit) {
    return {
      canSubmit: false,
      reason: statusPresentation.disabledReason,
    };
  }
  if (analyticsError) {
    return {
      canSubmit: false,
      reason:
        "Chưa tải được dữ liệu phạm vi phân tích. Vui lòng bấm Thử lại.",
    };
  }
  if (analyticsLoading && analyticsTotalRecords === null) {
    return {
      canSubmit: false,
      reason: "Đang tải phạm vi phân tích...",
    };
  }
  if (analyticsTotalRecords !== null && analyticsTotalRecords <= 0) {
    return {
      canSubmit: false,
      reason:
        "Phạm vi bộ lọc hiện tại chưa có giao dịch hợp lệ. Hãy đổi khoảng ngày hoặc đặt lại.",
    };
  }
  return {
    canSubmit: true,
    reason: "",
  };
}

export interface VerificationBadgePresentation {
  label: string;
  variant: "success" | "teal" | "warning" | "danger" | "neutral";
}

export function getVerificationBadgePresentation(
  status: AssistantVerificationStatus,
): VerificationBadgePresentation {
  switch (status) {
    case "VERIFIED_GROUNDED":
      return {
        label: "Số liệu khớp nguồn đối chiếu",
        variant: "success",
      };
    case "PARTIAL_UNVERIFIED":
      return {
        label: "Nhận định tham khảo · Có dẫn nguồn",
        variant: "teal",
      };
    case "NUMERIC_MISMATCH_BLOCKED":
      return {
        label: "Đã chặn con số lệch nguồn",
        variant: "danger",
      };
    case "ABSTAINED_INSUFFICIENT_EVIDENCE":
      return {
        label: "Từ chối kết luận · Thiếu dữ liệu hoặc ngoài quyền",
        variant: "warning",
      };
    default:
      return {
        label: "Câu hỏi người dùng",
        variant: "neutral",
      };
  }
}

export function getToolStatusBadgeInfo(status: AssistantToolCallStatus): {
  label: string;
  variant: "success" | "warning" | "danger" | "neutral";
} {
  switch (status) {
    case "SUCCEEDED":
      return { label: "Đã tra cứu", variant: "success" };
    case "EMPTY_DATA":
      return { label: "Không có dữ liệu", variant: "neutral" };
    case "ACCESS_DENIED":
      return { label: "Ngoài phạm vi quyền", variant: "warning" };
    case "BUDGET_EXCEEDED":
      return { label: "Đạt trần lượt tra cứu", variant: "warning" };
    case "TOOL_NOT_ALLOWLISTED":
    case "VALIDATION_FAILED":
      return { label: "Đã chặn yêu cầu không hợp lệ", variant: "danger" };
    case "SOURCE_MISMATCH":
      return { label: "Nguồn dữ liệu vừa đổi", variant: "warning" };
    default:
      return { label: "Chưa sẵn sàng", variant: "neutral" };
  }
}

export interface ParsedAssistantUrlContext {
  view: AssistantWorkspaceTab;
  conversationId: string;
  runId: string;
  originSurface: AssistantOriginSurface;
  originWidgetId: string | null;
  scope: Required<AssistantScopeState>;
  prefillPrompt: string;
  requestedChartDraft: boolean;
  requestedReportDraft: boolean;
}

export function parseAssistantSearchParams(
  getParam: (key: string) => string | null,
): ParsedAssistantUrlContext {
  const rawView = (getParam("view") ?? "").trim();
  const view: AssistantWorkspaceTab =
    rawView === "workflows" ||
    rawView === "knowledge" ||
    rawView === "operations" ||
    rawView === "evaluation"
      ? rawView
      : "chat";
  const rawFrom = (getParam("from") ?? "").trim();
  const originSurface: AssistantOriginSurface = VALID_ORIGINS.has(rawFrom)
    ? (rawFrom as AssistantOriginSurface)
    : "assistant";
  const rawWidget = (getParam("widget") ?? "").trim();
  const originWidgetId = rawWidget ? rawWidget.slice(0, 48) : null;
  const conversationId = (getParam("conversation_id") ?? "").trim();
  const runId = (getParam("run_id") ?? "").trim();

  const rawGrain = (getParam("grain") ?? "day").trim();
  const grain: MetricGrain = VALID_GRAINS.has(rawGrain)
    ? (rawGrain as MetricGrain)
    : "day";

  const rawCompare = (getParam("compare_mode") ?? "none").trim();
  const compareMode: MetricCompareMode = VALID_COMPARE_MODES.has(rawCompare)
    ? (rawCompare as MetricCompareMode)
    : "none";

  const rawReport = (getParam("report_type") ?? "").trim();
  const reportType: ReportType | null = VALID_REPORT_TYPES.has(rawReport)
    ? (rawReport as ReportType)
    : null;

  const rawHorizon = Number(getParam("horizon") ?? "7");
  const forecastHorizon: 7 | 14 | 30 =
    rawHorizon === 14 || rawHorizon === 30 ? rawHorizon : 7;

  const startDate = (getParam("start_date") ?? "").trim() || null;
  const endDate = (getParam("end_date") ?? "").trim() || null;
  const category = (getParam("category") ?? "").trim() || null;
  const productId = (getParam("product_id") ?? "").trim() || null;
  const channel = (getParam("channel") ?? "").trim() || null;
  const locationId = (getParam("location_id") ?? "").trim() || null;
  const prefillPrompt = normalizeQuestionDraft(getParam("prompt") ?? "").slice(
    0,
    500,
  );

  return {
    view,
    conversationId,
    runId,
    originSurface,
    originWidgetId,
    scope: {
      start_date: startDate,
      end_date: endDate,
      category,
      product_id: productId,
      channel,
      location_id: locationId,
      grain,
      compare_mode: compareMode,
      report_type: reportType,
      forecast_horizon: forecastHorizon,
    },
    prefillPrompt,
    requestedChartDraft: getParam("chart") === "1",
    requestedReportDraft: getParam("report") === "1",
  };
}

export function buildAssistantDeepLinkHref(options: {
  view?: AssistantWorkspaceTab;
  from?: AssistantOriginSurface;
  widget?: string | null;
  conversationId?: string | null;
  runId?: string | null;
  startDate?: string | null;
  endDate?: string | null;
  category?: string | null;
  productId?: string | null;
  channel?: string | null;
  locationId?: string | null;
  grain?: MetricGrain;
  compareMode?: MetricCompareMode;
  reportType?: ReportType | null;
  horizon?: 7 | 14 | 30;
  prompt?: string | null;
  chart?: boolean;
  report?: boolean;
}): string {
  const params = new URLSearchParams();
  if (options.view && options.view !== "chat") {
    params.set("view", options.view);
  }
  if (options.conversationId?.trim()) {
    params.set("conversation_id", options.conversationId.trim());
  }
  if (options.runId?.trim()) {
    params.set("run_id", options.runId.trim());
  }
  if (options.from && options.from !== "assistant") {
    params.set("from", options.from);
  }
  if (options.widget?.trim()) {
    params.set("widget", options.widget.trim());
  }
  if (options.startDate?.trim()) {
    params.set("start_date", options.startDate.trim());
  }
  if (options.endDate?.trim()) {
    params.set("end_date", options.endDate.trim());
  }
  if (options.category?.trim()) {
    params.set("category", options.category.trim());
  }
  if (options.productId?.trim()) {
    params.set("product_id", options.productId.trim());
  }
  if (options.channel?.trim()) {
    params.set("channel", options.channel.trim());
  }
  if (options.locationId?.trim()) {
    params.set("location_id", options.locationId.trim());
  }
  if (options.grain && options.grain !== "day") {
    params.set("grain", options.grain);
  }
  if (options.compareMode && options.compareMode !== "none") {
    params.set("compare_mode", options.compareMode);
  }
  if (options.reportType) {
    params.set("report_type", options.reportType);
  }
  if (options.horizon && options.horizon !== 7) {
    params.set("horizon", String(options.horizon));
  }
  if (options.prompt?.trim()) {
    params.set("prompt", options.prompt.trim().slice(0, 500));
  }
  if (options.chart) {
    params.set("chart", "1");
  }
  if (options.report) {
    params.set("report", "1");
  }
  const qs = params.toString();
  return qs ? `/assistant?${qs}` : "/assistant";
}

export function getLiveObservationBadgeInfo(
  status: LiveObservationStatusType,
): {
  label: string;
  variant: "success" | "teal" | "warning" | "neutral";
} {
  switch (status) {
    case "RECENTLY_OBSERVED_OK":
      return {
        label: "Đã xác thực phản hồi thực tế 24h",
        variant: "success",
      };
    case "RECENT_PROVIDER_ERROR":
      return {
        label: "Ghi nhận gián đoạn phản hồi 24h",
        variant: "warning",
      };
    case "UNOBSERVED_CONFIG_ONLY":
      return {
        label: "Đã bật cấu hình · Chưa phát sinh lượt gọi 24h",
        variant: "teal",
      };
    default:
      return {
        label: "Tạm thời chưa sẵn sàng",
        variant: "neutral",
      };
  }
}

export function formatHonestTokenCount(
  tokens: number | null | undefined,
  usageStatus: UsageStatusType,
): string {
  if (usageStatus === "NOT_APPLICABLE") {
    return "0 (từ bộ nhớ đệm / nội bộ)";
  }
  if (usageStatus !== "REPORTED" || tokens === null || tokens === undefined) {
    return "Chưa được dịch vụ cung cấp";
  }
  return `${tokens.toLocaleString("vi-VN")} đơn vị`;
}

export function formatHonestCostUsd(
  costUsd: number | null | undefined,
  costStatus: CostStatusType,
): string {
  if (costStatus === "ZERO_NO_PROVIDER_CALL") {
    return "$0,0000";
  }
  if (costStatus !== "CALCULATED" || costUsd === null || costUsd === undefined) {
    return "Chưa xác định";
  }
  return `$${costUsd.toLocaleString("vi-VN", {
    minimumFractionDigits: 4,
    maximumFractionDigits: 6,
  })}`;
}

export function formatServiceProfileLabel(
  raw: string | null | undefined,
): string {
  const cleaned = (raw ?? "").trim();
  if (!cleaned) {
    return "Cấu hình mặc định";
  }
  if (cleaned === "*") {
    return "Mọi cấu hình dịch vụ (*)";
  }
  if (cleaned.startsWith("offline-")) {
    return "Bộ đối chứng chuẩn nội bộ";
  }
  if (cleaned.startsWith("google_")) {
    return "Nhà cung cấp dịch vụ ngôn ngữ";
  }
  if (cleaned.includes("3.5-flash-lite")) {
    return "Cấu hình tốc độ cao 3.5";
  }
  if (cleaned.includes("2.5-flash")) {
    return "Cấu hình tiêu chuẩn 2.5";
  }
  const tail = cleaned.includes("/") ? cleaned.split("/").pop() ?? cleaned : cleaned;
  return tail.replace(/gem[a-z0-9_-]*/gi, "cấu hình ngôn ngữ").trim() || "Cấu hình chuẩn";
}

export function getEvalReviewStatusBadgeInfo(
  status: EvalHumanReviewStatusType,
): {
  label: string;
  variant: "success" | "warning" | "teal";
} {
  switch (status) {
    case "REVIEW_COMPLETED":
      return { label: "Đã hoàn tất duyệt mẫu", variant: "success" };
    case "PARTIALLY_REVIEWED":
      return { label: "Đang duyệt mẫu từng phần", variant: "teal" };
    default:
      return { label: "Chờ người quản lý duyệt mẫu", variant: "warning" };
  }
}

export function getEvalVerdictBadgeInfo(verdict: EvalHumanVerdictType): {
  label: string;
  variant: "success" | "danger" | "neutral";
} {
  switch (verdict) {
    case "APPROVED":
      return { label: "Đạt yêu cầu", variant: "success" };
    case "FLAGGED_ISSUE":
      return { label: "Cần chỉnh sửa", variant: "danger" };
    default:
      return { label: "Chờ duyệt", variant: "neutral" };
  }
}

export function getKnowledgeTrustBadgeInfo(tier: KnowledgeTrustTier): {
  label: string;
  variant: "success" | "teal" | "warning";
} {
  switch (tier) {
    case "GOVERNED_SYSTEM_SOURCE":
      return {
        label: "Quy chuẩn hệ thống đã kiểm duyệt",
        variant: "success",
      };
    case "INTERNAL_OPERATIONAL_DOC":
      return {
        label: "Tài liệu vận hành nội bộ",
        variant: "teal",
      };
    default:
      return {
        label: "Ghi chú người dùng · Chưa kiểm chứng học thuật",
        variant: "warning",
      };
  }
}

export function getAgentRunStatusBadgeInfo(status: AgentRunStatus): {
  label: string;
  variant: "success" | "teal" | "warning" | "danger" | "neutral";
} {
  switch (status) {
    case "COMPLETED":
      return { label: "Đã hoàn tất", variant: "success" };
    case "AWAITING_APPROVAL":
      return { label: "Chờ phê duyệt tác vụ", variant: "warning" };
    case "RUNNING":
      return { label: "Đang thực thi", variant: "teal" };
    case "CANCELLED":
      return { label: "Đã hủy", variant: "neutral" };
    case "TIMED_OUT":
    case "BUDGET_EXCEEDED":
      return { label: "Dừng do chạm giới hạn", variant: "warning" };
    case "ABSTAINED":
    case "FAILED":
      return { label: "Đã chặn / không hoàn tất", variant: "danger" };
  }
}

export function getAgentActionStatusBadgeInfo(status: AgentActionStatus): {
  label: string;
  variant: "success" | "warning" | "danger" | "neutral";
} {
  switch (status) {
    case "APPROVED_EXECUTED":
      return { label: "Đã duyệt & thực thi", variant: "success" };
    case "PENDING_APPROVAL":
      return { label: "Chờ phê duyệt", variant: "warning" };
    case "BLOCKED_UNSUPPORTED":
      return { label: "Ngoài phạm vi tự động hóa", variant: "danger" };
    case "REJECTED":
    case "EXPIRED_OR_CANCELLED":
      return { label: "Đã hủy / từ chối", variant: "neutral" };
  }
}

function capitalizeViWord(word: string): string {
  if (!word) return "";
  return word.charAt(0).toLocaleUpperCase("vi-VN") + word.slice(1);
}

function humanizeSnakeTokenVi(token: string): string {
  const words = token
    .toLocaleLowerCase("vi-VN")
    .split(/_+/)
    .filter(Boolean);
  if (words.length === 0) {
    return token;
  }
  if (words[0] === "cửa" && words[1] === "hàng" && words.length > 2) {
    return `Cửa hàng ${words.slice(2).map(capitalizeViWord).join(" ")}`;
  }
  if (words[0] === "chi" && words[1] === "nhánh" && words.length > 2) {
    return `Chi nhánh ${words.slice(2).map(capitalizeViWord).join(" ")}`;
  }
  if (words[0] === "kho" && words[1] === "trung" && words[2] === "tâm") {
    const rest = words.slice(3).map(capitalizeViWord).join(" ");
    return rest ? `Kho trung tâm ${rest}` : "Kho trung tâm";
  }
  if (words[0] === "kho" && words.length > 1) {
    return `Kho ${words.slice(1).map(capitalizeViWord).join(" ")}`;
  }
  return [capitalizeViWord(words[0]), ...words.slice(1)].join(" ");
}

export function formatLocationDisplayName(
  locationName: string | null | undefined,
  locationCode?: string | null,
): string {
  const rawName = (locationName ?? "").trim();
  const rawCode = (locationCode ?? "").trim();
  const source = rawName || rawCode;
  if (!source) {
    return "Toàn bộ đơn vị";
  }
  if (!source.includes("_")) {
    return source;
  }
  return humanizeSnakeTokenVi(source);
}

export function formatScopeDisplayText(raw: string | null | undefined): string {
  const text = (raw ?? "").trim();
  if (!text) {
    return "";
  }
  const withoutParenCode = text.replace(
    /\s*\([\p{Lu}\p{N}]+(?:_[\p{Lu}\p{N}]+)+\)/gu,
    "",
  );
  return withoutParenCode.replace(
    /(?<![\p{L}\p{N}_])([\p{Lu}\p{N}]+(?:_[\p{Lu}\p{N}]+)+)(?![\p{L}\p{N}_])/gu,
    (token) => humanizeSnakeTokenVi(token),
  );
}
