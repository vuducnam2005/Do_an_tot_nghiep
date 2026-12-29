import type { Tone } from "@/components/shared/figure-card";
import type {
  BranchRequestExecutionStatus,
  BranchRequestPriority,
  BranchRequestStatus,
  BranchRequestType,
  TodayClosingBoardStatus,
} from "@/types/branch-ops";
import type { ActionTopic } from "@/types/key-data";

export const CLOSING_STATE: Readonly<Record<TodayClosingBoardStatus, { label: string; tone: Tone }>> = {
  NOT_SUBMITTED: { label: "Chưa chốt sổ", tone: "slate" },
  DRAFT: { label: "Bản nháp", tone: "slate" },
  SUBMITTED: { label: "Chờ đối soát", tone: "blue" },
  VERIFIED: { label: "Đã khớp", tone: "green" },
  DISCREPANCY_FLAGGED: { label: "Cần giải trình", tone: "red" },
};

export const REQUEST_KIND: Readonly<Record<BranchRequestType, { label: string; tone: Tone }>> = {
  REPLENISHMENT_REQUEST: { label: "Nhập thêm hàng", tone: "blue" },
  STOCK_TRANSFER_REQUEST: { label: "Điều chuyển hàng", tone: "teal" },
  LOCAL_PRICE_CHANGE: { label: "Đổi giá bán tại cơ sở", tone: "violet" },
  EXPIRY_DAMAGE_HANDLING: { label: "Xử lý hàng cận hạn, hư hỏng", tone: "amber" },
  STAFF_ACCOUNT_REQUEST: { label: "Nhân sự cơ sở", tone: "slate" },
};

export const REQUEST_STATE: Readonly<Record<BranchRequestStatus, { label: string; tone: Tone }>> = {
  PENDING_APPROVAL: { label: "Chờ duyệt", tone: "amber" },
  APPROVED: { label: "Đã duyệt", tone: "green" },
  REJECTED: { label: "Đã từ chối", tone: "red" },
  CANCELLED: { label: "Đã hủy", tone: "slate" },
};

export const REQUEST_PRIORITY: Readonly<Record<BranchRequestPriority, string>> = {
  LOW: "Thấp",
  MEDIUM: "Bình thường",
  HIGH: "Cao",
  URGENT: "Khẩn cấp",
};

export const REQUEST_PROGRESS: Readonly<Record<BranchRequestExecutionStatus, string>> = {
  NOT_APPLICABLE: "",
  PENDING_EXECUTION: "Chưa thực hiện",
  IN_PROGRESS: "Đang thực hiện",
  COMPLETED: "Đã hoàn tất",
  VERIFIED_OUTCOME: "Đã đối chiếu kết quả",
};

export const TOPIC: Readonly<Record<ActionTopic, { label: string; tone: Tone }>> = {
  DECISION: { label: "Quyết định & chính sách", tone: "blue" },
  STOCK: { label: "Kho hàng", tone: "teal" },
  PRICE: { label: "Giá & bán hàng", tone: "violet" },
  MONEY: { label: "Thu chi & chốt sổ", tone: "amber" },
  ACCOUNT: { label: "Tài khoản", tone: "slate" },
};

/** Money arrives as text ("60000", "60000.00"). */
export function toMoney(raw: string | number | null | undefined): number {
  const value = Number(raw ?? 0);
  return Number.isFinite(value) ? value : 0;
}

/** Digits only, grouped while the person types: "1250000" becomes "1.250.000". */
export function groupDigits(text: string): string {
  return text.replace(/\D/g, "").replace(/^0+(?=\d)/, "").replace(/\B(?=(\d{3})+$)/g, ".");
}

export function fromDigits(text: string): number | null {
  const digits = text.replace(/\D/g, "");
  return digits ? Number(digits) : null;
}
