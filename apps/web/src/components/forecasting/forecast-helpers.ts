import type {
  DqErrorStratumSummary,
  DqSensitivityScenarioItem,
  DriftSeverityLevel,
  ForecastMonitoringResponse,
  ForecastTargetMetric,
  HistoricalForecastIssueBatchItem,
  MlSuiteRunItem,
  MonitoringHealthStatus,
  PromotionDecisionStatus,
  RunApprovalStatus,
  RunLifecycleStatus,
  RunTriggerType,
  SlotComparisonDetail,
  SourceAlignmentStatus,
} from "@/types/forecasting";

const METHOD_LABELS_VI: Readonly<Record<string, string>> = {
  naive: "Giữ mức ngày gần nhất",
  seasonal_naive: "Lặp theo cùng thứ tuần trước",
  moving_average: "Trung bình trượt 7 ngày",
  croston_sba: "Nhịp cầu ngắt quãng hiệu chỉnh độ chệch",
  ridge: "Hồi quy tuyến tính có điều chuẩn",
  hist_gradient_boosting: "Cây tăng cường độ dốc theo bước dự báo",
};

export function mapForecastMethodLabelVi(
  modelType: string | null | undefined,
): string {
  if (!modelType) {
    return "Chưa xác định";
  }
  return METHOD_LABELS_VI[modelType] ?? "Phương pháp dự báo";
}

export function formatForecastValueVi(
  value: number | null | undefined,
  targetMetric: ForecastTargetMetric,
  currency = "VND",
): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "—";
  }
  const rounded = Math.round(value);
  if (targetMetric === "quantity") {
    return `${rounded.toLocaleString("vi-VN")} đơn vị`;
  }
  if (targetMetric === "order_count") {
    return `${rounded.toLocaleString("vi-VN")} đơn hàng`;
  }
  if (currency.toUpperCase() === "VND") {
    return `${rounded.toLocaleString("vi-VN")} ₫`;
  }
  return `${rounded.toLocaleString("vi-VN")} ${currency.toUpperCase()}`;
}

export function formatForecastAxisTickVi(
  value: number,
  targetMetric: ForecastTargetMetric,
  currency = "VND",
): string {
  const rounded = Math.round(value);
  if (targetMetric === "quantity" || targetMetric === "order_count") {
    return rounded.toLocaleString("vi-VN");
  }
  if (currency.toUpperCase() !== "VND") {
    return rounded.toLocaleString("vi-VN");
  }
  const abs = Math.abs(rounded);
  if (abs >= 1_000_000_000) {
    return `${(rounded / 1_000_000_000).toLocaleString("vi-VN", {
      maximumFractionDigits: 1,
    })} tỷ`;
  }
  if (abs >= 1_000_000) {
    return `${(rounded / 1_000_000).toLocaleString("vi-VN", {
      maximumFractionDigits: 1,
    })} tr`;
  }
  if (abs >= 1_000) {
    return `${(rounded / 1_000).toLocaleString("vi-VN", {
      maximumFractionDigits: 0,
    })} N`;
  }
  return rounded.toLocaleString("vi-VN");
}

export function formatWapePercent(wape: number | null | undefined): string {
  if (wape === null || wape === undefined || Number.isNaN(wape)) {
    return "Không xác định";
  }
  return `${(wape * 100).toFixed(1).replace(".", ",")}%`;
}

export function formatCoveragePercent(ratio: number | null | undefined): string {
  if (ratio === null || ratio === undefined || Number.isNaN(ratio)) {
    return "Không xác định";
  }
  return `${(ratio * 100).toFixed(1).replace(".", ",")}%`;
}

export function formatForecastLimitation(limitation: string): string {
  if (/rolling-origin|target|embargo/i.test(limitation)) {
    return "Các giai đoạn kiểm tra gần nhau và còn ngắn, nên sai số và khoảng dự kiến có thể thay đổi khi có thêm dữ liệu.";
  }
  if (/giả lập|dữ liệu mẫu|benchmark|demo|synthetic|mock/i.test(limitation)) {
    return "Kết quả dự báo trên tập dữ liệu huấn luyện hiện có cần được đối chiếu thêm với dữ liệu vận hành thực tế trước khi quyết định tồn kho.";
  }
  return limitation;
}

export function mapValidationBadgeDisplayVi(
  status: "VALIDATED" | "NOT_VALIDATED" | null | undefined,
): {
  label: string;
  variant: "success" | "warning";
} {
  if (status === "VALIDATED") {
    return { label: "Đã kiểm định", variant: "success" };
  }
  return { label: "Chưa đủ lịch sử kiểm định", variant: "warning" };
}

export function mapSegmentBiasBadgeDisplayVi(
  status:
    | "BALANCED"
    | "OVERFORECAST_TENDENCY"
    | "UNDERFORECAST_TENDENCY"
    | "NOT_VALIDATED"
    | null
    | undefined,
): {
  label: string;
  variant: "success" | "warning" | "neutral";
} {
  switch (status) {
    case "BALANCED":
      return { label: "Độ lệch cân bằng", variant: "success" };
    case "OVERFORECAST_TENDENCY":
      return { label: "Dự báo cao hơn thực tế", variant: "warning" };
    case "UNDERFORECAST_TENDENCY":
      return { label: "Dự báo thấp hơn thực tế", variant: "warning" };
    default:
      return { label: "Chưa đủ lịch sử kiểm định", variant: "neutral" };
  }
}

export function formatForecastMinusActualBiasPctVi(
  biasPct: number | null | undefined,
): string {
  if (biasPct === null || biasPct === undefined || Number.isNaN(biasPct)) {
    return "Chưa xác định";
  }
  const pct = biasPct * 100;
  const formatted = pct.toFixed(1).replace(".", ",");
  if (pct > 0.04) {
    return `+${formatted}% (cao hơn thực tế)`;
  }
  if (pct < -0.04) {
    return `${formatted}% (thấp hơn thực tế)`;
  }
  return "0,0% (cân bằng)";
}

export function formatShortSuiteCode(
  suiteRunId: string | null | undefined,
): string {
  if (!suiteRunId) {
    return "Chưa có";
  }
  const cleaned = suiteRunId.trim();
  if (cleaned.length <= 14) {
    return cleaned;
  }
  const parts = cleaned.split("_").filter(Boolean);
  const tail = parts[parts.length - 1] ?? cleaned.slice(-6);
  const datePart = parts.find((p) => /^\d{8}$/.test(p));
  if (datePart) {
    return `Phiên ${datePart.slice(6, 8)}/${datePart.slice(4, 6)}-${tail.slice(0, 6)}`;
  }
  return `Phiên ${tail.slice(0, 8)}`;
}

export function formatForecastSnapshotLabelVi(
  snapshotId: string | null | undefined,
): string {
  if (!snapshotId) {
    return "Phiên dữ liệu hiện hành";
  }
  const cleaned = snapshotId.trim();
  const dateMatch = cleaned.match(/(\d{4})(\d{2})(\d{2})/);
  if (dateMatch) {
    return `Phiên chụp ${dateMatch[3]}/${dateMatch[2]}/${dateMatch[1]}`;
  }
  const shortTail = cleaned.replace(/^snap_/i, "").slice(0, 6);
  return shortTail ? `Phiên dữ liệu #${shortTail}` : "Phiên dữ liệu hiện hành";
}

export function cleanAcademicForecastLabelVi(
  label: string | null | undefined,
): string {
  if (!label) {
    return "Phương pháp đối chiếu chuẩn";
  }
  return label
    .replace(/\bMinT\b/gi, "tối thiểu hóa phương sai sai số")
    .replace(/\bCroston[-/\s]*SBA\b/gi, "nhịp cầu ngắt quãng hiệu chỉnh")
    .replace(/\bCroston\b/gi, "nhịp cầu ngắt quãng")
    .replace(/\bTSB\b/g, "xác suất phát sinh cầu")
    .replace(/\bSBA\b/g, "hiệu chỉnh độ chệch")
    .replace(/\bmodel_[a-z0-9_]+\b/gi, "phương pháp dự báo")
    .replace(/\s{2,}/g, " ")
    .trim();
}

export function mapLifecycleStatusDisplayVi(status: RunLifecycleStatus): {
  label: string;
  variant: "success" | "warning" | "danger" | "teal" | "neutral" | "default";
} {
  switch (status) {
    case "ACTIVE_CHAMPION":
      return { label: "Bản chính thức đang chạy", variant: "success" };
    case "CANDIDATE":
      return { label: "Ứng viên chờ xét duyệt", variant: "warning" };
    case "SUPERSEDED":
      return { label: "Phiên lịch sử (đã thay thế)", variant: "neutral" };
    case "ROLLED_BACK":
      return { label: "Đã thu hồi về phiên trước", variant: "default" };
    case "REJECTED":
      return { label: "Đã từ chối xét duyệt", variant: "danger" };
  }
}

export function mapApprovalStatusLabelVi(status: RunApprovalStatus): string {
  switch (status) {
    case "APPROVED":
      return "Đã phê duyệt thủ công";
    case "PENDING_REVIEW":
      return "Đang chờ phê duyệt";
    case "REJECTED":
      return "Đã từ chối";
    case "AUTO_INITIAL":
      return "Khởi tạo chuẩn ban đầu";
  }
}

export function mapTriggerTypeLabelVi(trigger: RunTriggerType): string {
  switch (trigger) {
    case "SCHEDULED":
      return "Lịch tự động nền";
    case "MANUAL":
      return "Khởi chạy chủ động";
    case "DISK_SYNC":
      return "Đồng bộ kho lưu trữ";
  }
}

export function mapSourceAlignmentDisplayVi(status: SourceAlignmentStatus): {
  label: string;
  variant: "success" | "warning" | "neutral";
} {
  if (status === "ALIGNED") {
    return { label: "Khớp nguồn hiện hành", variant: "success" };
  }
  if (status === "SOURCE_MISMATCH") {
    return { label: "Thuộc phiên dữ liệu cũ", variant: "warning" };
  }
  return { label: "Chưa xác định nguồn", variant: "neutral" };
}

export function mapPromotionDecisionDisplayVi(
  decision: PromotionDecisionStatus,
): {
  label: string;
  variant: "success" | "warning" | "danger" | "teal" | "neutral";
  canPromoteCleanly: boolean;
  requiresOverrideAck: boolean;
} {
  switch (decision) {
    case "ELIGIBLE_FOR_HUMAN_PROMOTION":
      return {
        label: "Đủ điều kiện phê duyệt kích hoạt",
        variant: "success",
        canPromoteCleanly: true,
        requiresOverrideAck: false,
      };
    case "NOT_RECOMMENDED_CV_REGRESSION":
      return {
        label: "Không khuyến nghị: sai số kiểm chứng lùi cao hơn",
        variant: "warning",
        canPromoteCleanly: false,
        requiresOverrideAck: true,
      };
    case "BLOCKED_SOURCE_MISMATCH":
      return {
        label: "Chặn kích hoạt: lệch phiên dữ liệu nguồn",
        variant: "danger",
        canPromoteCleanly: false,
        requiresOverrideAck: false,
      };
    case "BLOCKED_CHECKSUM_INVALID":
      return {
        label: "Chặn kích hoạt: mã kiểm tra toàn vẹn không khớp",
        variant: "danger",
        canPromoteCleanly: false,
        requiresOverrideAck: false,
      };
    case "BLOCKED_INCOMPATIBLE_PROTOCOL":
      return {
        label: "Chặn kích hoạt: khác tiêu chuẩn giao thức",
        variant: "danger",
        canPromoteCleanly: false,
        requiresOverrideAck: false,
      };
    case "ALREADY_ACTIVE":
      return {
        label: "Đang là bản chính thức",
        variant: "teal",
        canPromoteCleanly: false,
        requiresOverrideAck: false,
      };
  }
}

export function mapMonitoringHealthDisplayVi(status: MonitoringHealthStatus): {
  shortLabel: string;
  badgeVariant: "success" | "warning" | "danger" | "teal" | "neutral";
} {
  switch (status) {
    case "HEALTHY":
      return { shortLabel: "Ổn định", badgeVariant: "success" };
    case "AWAITING_ACTUALS":
      return { shortLabel: "Chờ thực tế sau ngày chốt", badgeVariant: "teal" };
    case "SOURCE_CHANGED":
      return { shortLabel: "Nguồn mới cần cập nhật", badgeVariant: "warning" };
    case "DATA_FRESHNESS_STALE":
      return { shortLabel: "Dữ liệu nguồn trễ hạn", badgeVariant: "warning" };
    case "MODEL_DEGRADATION":
      return { shortLabel: "Cần rà soát sai số", badgeVariant: "danger" };
    case "BIAS_DRIFT":
      return { shortLabel: "Lệch hệ thống một chiều", badgeVariant: "warning" };
    case "NOT_READY":
      return { shortLabel: "Chưa sẵn sàng", badgeVariant: "neutral" };
  }
}

export function mapDriftLevelDisplayVi(level: DriftSeverityLevel): {
  label: string;
  variant: "success" | "warning" | "danger";
} {
  switch (level) {
    case "LOW":
      return { label: "Phân phối ổn định", variant: "success" };
    case "MODERATE":
      return { label: "Biến động nhẹ", variant: "warning" };
    case "HIGH":
      return { label: "Dịch chuyển nhu cầu lớn", variant: "danger" };
  }
}

export function mapGovernanceEventTypeVi(eventType: string): string {
  switch (eventType) {
    case "CANDIDATE_STAGED":
      return "Tạo phiên ứng viên chờ xét duyệt";
    case "RUN_APPROVED_PROMOTED":
      return "Phê duyệt & kích hoạt bản chính thức";
    case "RUN_REJECTED":
      return "Từ chối phiên ứng viên";
    case "SUITE_ROLLED_BACK":
      return "Khôi phục nguyên tử về phiên trước";
    case "POLICY_UPDATED":
      return "Cập nhật ngưỡng cảnh báo giám sát";
    case "RETRAIN_SCHEDULE_CREATED":
      return "Thiết lập lịch huấn luyện lại có duyệt";
    case "RUN_REGISTERED":
      return "Đăng ký phiên dự báo chính thức";
    case "DISK_RUN_SYNCED":
    case "RUN_SYNCED_FROM_DISK":
      return "Đồng bộ phiên dự báo từ kho lưu trữ";
    default:
      return "Sự kiện quản trị dự báo";
  }
}

export function formatSignedPointsDeltaVi(
  deltaRatio: number | null | undefined,
): string {
  if (
    deltaRatio === null ||
    deltaRatio === undefined ||
    Number.isNaN(deltaRatio)
  ) {
    return "Không xác định";
  }
  const pts = deltaRatio * 100;
  const formatted = pts.toFixed(1).replace(".", ",");
  if (pts > 0.04) {
    return `+${formatted} điểm %`;
  }
  return `${formatted} điểm %`;
}

export function formatSignedBiasPctVi(
  biasPct: number | null | undefined,
): string {
  if (biasPct === null || biasPct === undefined || Number.isNaN(biasPct)) {
    return "Không xác định";
  }
  const pct = biasPct * 100;
  const formatted = pct.toFixed(1).replace(".", ",");
  if (pct > 0.04) {
    return `+${formatted}% (thấp hơn thực tế)`;
  }
  if (pct < -0.04) {
    return `${formatted}% (cao hơn thực tế)`;
  }
  return "0,0% (cân bằng)";
}

export function extractRunSummaryErrorRatios(run: MlSuiteRunItem) {
  return {
    overall7dBacktestError: run.summary_metrics.overall_revenue_h7_cv_wape,
    overall7dFinalTestError:
      run.summary_metrics.overall_revenue_h7_holdout_wape,
    overall30dBacktestError: run.summary_metrics.overall_revenue_h30_cv_wape,
    medianBacktestError: run.summary_metrics.median_slot_cv_wape,
    medianFinalTestError: run.summary_metrics.median_slot_holdout_wape,
    mlSlots: run.summary_metrics.ml_champion_slots,
    baselineSlots: run.summary_metrics.baseline_champion_slots,
  };
}

export function extractSlotComparisonMetrics(slot: SlotComparisonDetail) {
  return {
    baseBacktestError: slot.base_cv_mean_wape,
    candidateBacktestError: slot.candidate_cv_mean_wape,
    backtestDelta: slot.cv_wape_delta,
    backtestImprovedOrEqual: slot.cv_improved_or_equal,
    baseFinalTestError: slot.base_holdout_wape,
    candidateFinalTestError: slot.candidate_holdout_wape,
    finalTestDelta: slot.holdout_wape_delta,
    baseCoverage: slot.base_empirical_coverage,
    candidateCoverage: slot.candidate_empirical_coverage,
  };
}

export function extractMonitoringErrorMetrics(
  monitoring: ForecastMonitoringResponse | null,
) {
  return {
    refBacktestError: monitoring?.reference_cv_wape ?? null,
    refFinalTestError: monitoring?.reference_holdout_wape ?? null,
    refAbsError: monitoring?.reference_holdout_mae ?? null,
    refCoverage: monitoring?.reference_coverage ?? null,
    liveErrorRatio: monitoring?.live_wape ?? null,
    liveAbsError: monitoring?.live_mae ?? null,
    liveRootSqError: monitoring?.live_rmse ?? null,
    liveSignedBias: monitoring?.live_signed_bias ?? null,
    liveBiasPct: monitoring?.live_bias_pct ?? null,
    liveCoverage: monitoring?.live_empirical_coverage ?? null,
    degradationRatio: monitoring?.wape_degradation_ratio ?? null,
  };
}

export function extractDqStratumMetrics(stratum: DqErrorStratumSummary) {
  return {
    medianBacktestError: stratum.median_cv_wape,
    medianFinalTestError: stratum.median_holdout_wape,
    medianCoverage: stratum.median_empirical_coverage,
  };
}

export function extractDqScenarioMetrics(scenario: DqSensitivityScenarioItem) {
  return {
    absError: scenario.mae,
    errorRatio: scenario.wape,
    signedBiasPct: scenario.signed_bias_pct,
    errorDeltaVsClean: scenario.wape_delta_vs_clean,
  };
}

export function extractHistoricalBatchMetrics(
  batch: HistoricalForecastIssueBatchItem,
) {
  return {
    realizedErrorRatio: batch.realized_wape,
    realizedAbsError: batch.realized_mae,
    realizedSignedBias: batch.realized_signed_bias,
    realizedCoverage: batch.realized_coverage,
  };
}
