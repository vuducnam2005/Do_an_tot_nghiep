import type {
  BranchRequestExecutionStatus,
  BranchRequestPriority,
  BranchRequestStatus,
  BranchRequestType,
  TodayClosingBoardStatus,
} from "@/types/branch-ops";

export const CLOSING_STATUS_LABELS: Readonly<Record<TodayClosingBoardStatus, string>> = {
  NOT_SUBMITTED: "Chưa chốt sổ",
  DRAFT: "Bản nháp",
  SUBMITTED: "Chờ đối soát",
  VERIFIED: "Đã đối soát khớp",
  DISCREPANCY_FLAGGED: "Cần giải trình chênh lệch",
};

export function getClosingStatusBadgeVariant(
  status: TodayClosingBoardStatus,
): "success" | "warning" | "danger" | "teal" | "neutral" {
  switch (status) {
    case "VERIFIED":
      return "success";
    case "SUBMITTED":
      return "teal";
    case "DISCREPANCY_FLAGGED":
      return "danger";
    case "DRAFT":
      return "warning";
    default:
      return "neutral";
  }
}

export const BRANCH_REQUEST_TYPE_OPTIONS: readonly {
  value: BranchRequestType;
  label: string;
  hint: string;
}[] = [
  {
    value: "REPLENISHMENT_REQUEST",
    label: "Đề xuất nhập thêm hàng",
    hint: "Xin bổ sung tồn kho cho mặt hàng bán chạy hoặc sắp hết tại chi nhánh.",
  },
  {
    value: "STOCK_TRANSFER_REQUEST",
    label: "Đề xuất điều chuyển kho",
    hint: "Xin điều chuyển hàng hóa giữa kho trung tâm và chi nhánh.",
  },
  {
    value: "LOCAL_PRICE_CHANGE",
    label: "Đề xuất giá bán cục bộ",
    hint: "Đề xuất mức giá bán riêng cho chi nhánh mà không làm thay đổi giá gốc chuẩn.",
  },
  {
    value: "EXPIRY_DAMAGE_HANDLING",
    label: "Xử lý hàng cận hạn / hư hỏng",
    hint: "Đề xuất giảm giá xả nhanh, tách lô cận hạn hoặc hủy hàng hư hỏng có đối soát.",
  },
  {
    value: "STAFF_ACCOUNT_REQUEST",
    label: "Đề xuất nhân sự chi nhánh",
    hint: "Gửi yêu cầu điều phối nhân sự hoặc mở rộng tài khoản vận hành chi nhánh.",
  },
] as const;

export const BRANCH_REQUEST_PRIORITY_LABELS: Readonly<Record<BranchRequestPriority, string>> = {
  LOW: "Thấp",
  MEDIUM: "Trung bình",
  HIGH: "Cao",
  URGENT: "Khẩn cấp",
};

export const BRANCH_REQUEST_EXECUTION_LABELS: Readonly<Record<BranchRequestExecutionStatus, string>> = {
  NOT_APPLICABLE: "Chưa cần thực hiện",
  PENDING_EXECUTION: "Chờ thực hiện",
  IN_PROGRESS: "Đang thực hiện",
  COMPLETED: "Đã hoàn tất",
  VERIFIED_OUTCOME: "Đã đối chiếu kết quả",
};

export function getBranchRequestTypeLabel(type: BranchRequestType): string {
  const found = BRANCH_REQUEST_TYPE_OPTIONS.find((item) => item.value === type);
  return found?.label ?? "Đề xuất vận hành";
}

export const BRANCH_REQUEST_STATUS_LABELS: Readonly<Record<BranchRequestStatus, string>> = {
  PENDING_APPROVAL: "Chờ Tổng công ty duyệt",
  APPROVED: "Đã phê duyệt",
  REJECTED: "Đã từ chối",
  CANCELLED: "Đã hủy",
};

export function getBranchRequestStatusVariant(
  status: BranchRequestStatus,
): "success" | "warning" | "danger" | "neutral" {
  switch (status) {
    case "APPROVED":
      return "success";
    case "PENDING_APPROVAL":
      return "warning";
    case "REJECTED":
      return "danger";
    default:
      return "neutral";
  }
}

export function parseVndAmount(raw: string | number | null | undefined): number | null {
  if (raw === null || raw === undefined) {
    return null;
  }
  if (typeof raw === "number") {
    return Number.isFinite(raw) ? raw : null;
  }
  const cleaned = raw.replace(/[^\d.-]/g, "").trim();
  if (!cleaned) {
    return null;
  }
  const num = Number(cleaned);
  return Number.isFinite(num) ? num : null;
}

export function computeProjectedMargin(
  proposedPrice: number | null,
  costPrice: number | null,
): { unitProfit: number; marginPct: number | null; isLoss: boolean } | null {
  if (proposedPrice === null || costPrice === null || proposedPrice < 0 || costPrice < 0) {
    return null;
  }
  const unitProfit = proposedPrice - costPrice;
  const marginPct =
    proposedPrice > 0
      ? Math.round((unitProfit / proposedPrice) * 10000) / 100
      : null;
  return {
    unitProfit,
    marginPct,
    isLoss: unitProfit < 0,
  };
}
