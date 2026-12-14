import type { AlertSeverity, MobilePlatform, UserRole } from "../api/types";

export const ROLE_LABELS_VI: Record<UserRole, string> = {
  admin: "Quản trị hệ thống",
  branch_manager: "Quản lý chi nhánh",
  branch_staff: "Nhân viên chi nhánh",
  manager: "Quản lý vận hành chuỗi",
  analyst: "Chuyên viên phân tích",
  viewer: "Người xem báo cáo",
};

export const SEVERITY_LABELS_VI: Record<AlertSeverity, string> = {
  CRITICAL: "Khẩn cấp",
  WARNING: "Cần chú ý",
  INFO: "Thông tin",
};

export const ALERT_LIFECYCLE_LABELS_VI: Record<string, string> = {
  OPEN: "Mới phát sinh",
  ACKNOWLEDGED: "Đã tiếp nhận",
  RESOLVED: "Đã xử lý xong",
};

export const DECISION_STATUS_LABELS_VI: Record<string, string> = {
  DRAFT: "Bản nháp",
  PENDING_APPROVAL: "Chờ phê duyệt",
  APPROVED: "Đã phê duyệt",
  REJECTED: "Đã từ chối",
  EXECUTED: "Đã triển khai",
  EXPIRED: "Hết hiệu lực",
};

export const PLATFORM_LABELS_VI: Record<MobilePlatform, string> = {
  IOS: "Thiết bị iOS",
  ANDROID: "Thiết bị Android",
  EXPO_WEB_PREVIEW: "Trình xem thử di động",
};

export const PUSH_DELIVERY_LABELS_VI: Record<string, string> = {
  BLOCKED_PROVIDER_UNCONFIGURED: "Chặn an toàn · Chưa cấu hình cổng thông báo đẩy",
  BLOCKED_PERMISSION_DENIED: "Chặn an toàn · Thiết bị chưa cấp quyền thông báo",
  BLOCKED_DEVICE_REVOKED: "Chặn an toàn · Thiết bị đã bị thu hồi",
  BLOCKED_NO_ACTIVE_SUBSCRIPTION: "Chặn an toàn · Chưa đăng ký nhận thông báo",
  SENT_LIVE: "Đã gửi thông báo đẩy",
};

export function getRoleLabelVi(role: UserRole): string {
  return ROLE_LABELS_VI[role] ?? "Thành viên";
}

export function getDecisionStatusLabelVi(status: string): string {
  return DECISION_STATUS_LABELS_VI[status] ?? "Đang theo dõi";
}

export function sanitizeMobileErrorMessage(err: unknown, fallback: string): string {
  if (err instanceof Error && err.message.trim()) {
    const raw = err.message.trim();
    if (/Bearer\s+[A-Za-z0-9._-]+/i.test(raw) || /postgres/i.test(raw)) {
      return fallback;
    }
    return raw;
  }
  return fallback;
}
