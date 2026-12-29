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
      return { label: "Đang chờ đủ kỳ theo dõi", variant: "neutral" };
    case "PARTIAL_WINDOW_OBSERVED":
      return { label: "Theo dõi một phần kỳ", variant: "warning" };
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

// =============================================================================
// Redesigned Executive Decision Workspace Helpers
// =============================================================================

export function formatTaskStatusVi(status: string | null | undefined): string {
  switch (status) {
    case "OPEN":
      return "Chờ triển khai";
    case "IN_PROGRESS":
      return "Đang thực hiện";
    case "RESOLVED":
      return "Đã hoàn tất";
    case "CANCELLED":
      return "Đã hủy";
    default:
      return "Chưa tạo việc";
  }
}

export function sanitizeDecisionTextVi(raw: string | null | undefined): string {
  if (!raw) {
    return "";
  }
  return raw
    .replace(/\(OBSERVATIONAL_BEFORE_AFTER_ONLY\)/gi, "(chỉ so sánh số liệu trước–sau)")
    .replace(/\(thiết kế kiểm định nhân quả nằm ở chặng[^)]*\)/gi, "")
    .replace(/thiết kế thí nghiệm tách nhóm đối chứng thực hiện ở CAUSAL-64\.?/gi, "chưa có nhóm đối chứng riêng nên chỉ dùng để tham khảo.")
    .replace(/\bCAUSAL-64\b/gi, "đánh giá đối chứng")
    .replace(/\bPENDING_APPROVAL\b/g, "Chờ phê duyệt")
    .replace(/\bAPPROVED\b/g, "Đã phê duyệt")
    .replace(/\bREJECTED\b/g, "Từ chối")
    .replace(/\bDRAFT\b/g, "Bản nháp")
    .replace(/\bPARTIAL_WINDOW_OBSERVED\b/g, "đối chiếu một phần khoảng thời gian")
    .replace(/\bOBSERVATIONAL_READY\b/g, "đủ số liệu trước–sau")
    .replace(/\bAWAITING_OUTCOME_WINDOW\b/g, "đang chờ đủ dữ liệu sau thực hiện")
    .replace(/\bINSUFFICIENT_EVIDENCE\b/g, "chưa đủ dữ liệu đối chiếu")
    .replace(/\bdecision-rank-v\d+(?:\.\d+)?\b/gi, "quy tắc ưu tiên nội bộ")
    .replace(/Chụp dữ liệu:\s*snap_[a-zA-Z0-9_-]+/g, "Đã chốt số liệu tại thời điểm lập")
    .replace(/\bsnap_[a-zA-Z0-9_-]+\b/g, "phiên số liệu hiện hành")
    .replace(/Cửa sổ so sánh/g, "Khoảng thời gian")
    .replace(/cửa sổ so sánh/gi, "khoảng thời gian")
    .replace(/Cửa sổ căn cứ/g, "Thời gian dùng để đánh giá")
    .replace(/cửa sổ căn cứ/gi, "thời gian dùng để đánh giá")
    .replace(/Cửa sổ theo dõi/g, "Khoảng thời gian theo dõi")
    .replace(/cửa sổ theo dõi/gi, "khoảng thời gian theo dõi")
    .replace(/Cửa sổ nền/g, "Kỳ nền đánh giá")
    .replace(/cửa sổ nền/gi, "kỳ nền đánh giá")
    .replace(/Cửa sổ (\d+ ngày)/g, "Khoảng $1")
    .replace(/cửa sổ (\d+ ngày)/gi, "khoảng $1")
    .replace(/\s{2,}/g, " ")
    .trim();
}
