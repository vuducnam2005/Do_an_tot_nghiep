import type {
  AuditEventDomain,
  AuditOutcome,
  AuditSeverity,
  AccessReviewStatus,
  AccessReviewType,
  BackupBundleScope,
  BackupManifestStatus,
  ThreatControlStatus,
} from "@/types/audit";

export type AuditWorkspaceTab = "events" | "privacy_reviews" | "backups" | "threats";

export const AUDIT_DOMAIN_OPTIONS: readonly {
  value: AuditEventDomain | "";
  label: string;
}[] = [
  { value: "", label: "Tất cả phân hệ" },
  { value: "AUTH", label: "Đăng nhập & Phiên" },
  { value: "ACCESS_CONTROL", label: "Phân quyền & Rà soát" },
  { value: "APPROVAL", label: "Phê duyệt quyết định" },
  { value: "DATA_PRIVACY", label: "Quyền riêng tư & Xuất dữ liệu" },
  { value: "BACKUP_RECOVERY", label: "Sao lưu & Khôi phục" },
  { value: "OPERATIONS", label: "Vận hành kinh doanh" },
  { value: "DATA_PIPELINE", label: "Xử lý dữ liệu" },
  { value: "AI_GOVERNANCE", label: "Quản trị trợ lý" },
] as const;

export function getAuditDomainLabelVi(domain: AuditEventDomain | string): string {
  const matched = AUDIT_DOMAIN_OPTIONS.find((item) => item.value === domain);
  return matched ? matched.label : "Hệ thống";
}

const AUDIT_ACTION_LABELS_VI: Readonly<Record<string, string>> = {
  LOGIN_SUCCEEDED: "Đăng nhập thành công",
  LOGIN_FAILED: "Đăng nhập thất bại",
  LOGIN_RATE_LIMITED: "Tạm chặn đăng nhập quá giới hạn",
  LOGOUT: "Đăng xuất phiên",
  PASSWORD_CHANGED: "Đổi mật khẩu",
  PASSWORD_RECOVERY_REQUESTED: "Yêu cầu khôi phục mật khẩu",
  PASSWORD_RECOVERY_COMPLETED: "Đặt lại mật khẩu thành công",
  RECOVERY_HANDOFF_ISSUED: "Cấp mã khôi phục một lần",
  MFA_ENROLLED: "Kích hoạt xác thực hai bước",
  MFA_VERIFIED: "Xác thực hai bước thành công",
  MFA_DISABLED: "Tắt xác thực hai bước",
  SSO_LINKED: "Liên kết tài khoản đăng nhập ngoài",
  SSO_UNLINKED: "Gỡ liên kết đăng nhập ngoài",
  OIDC_PROVIDER_UPDATED: "Cập nhật nhà cung cấp đăng nhập ngoài",
  ABAC_POLICY_CREATED: "Tạo quy tắc kiểm soát truy cập",
  ABAC_POLICY_UPDATED: "Cập nhật quy tắc kiểm soát truy cập",
  SECURITY_POLICY_UPDATED: "Cập nhật chính sách bảo mật tổ chức",
  REGISTRATION_SUBMITTED: "Gửi đơn đăng ký tài khoản",
  REGISTRATION_DECIDED: "Xét duyệt đơn đăng ký tài khoản",
  SESSION_REVOKED: "Thu hồi phiên đăng nhập",
  SESSIONS_REVOKED_ALL: "Thu hồi toàn bộ phiên đăng nhập",
  USER_CREATED: "Tạo tài khoản thành viên",
  USER_UPDATED: "Cập nhật tài khoản thành viên",
  ACCESS_REQUEST_CREATED: "Gửi yêu cầu cấp quyền",
  ACCESS_REQUEST_DECIDED: "Xét duyệt yêu cầu cấp quyền",
  ACCESS_REQUEST_REVOKED: "Thu hồi quyền đã cấp",
  ACCESS_REVIEW_CREATED: "Quét rà soát quyền định kỳ",
  ACCESS_REVIEW_DECIDED: "Chốt kết quả rà soát quyền",
  PRIVACY_POLICY_UPDATED: "Cập nhật chính sách riêng tư & lưu giữ",
  AUDIT_CHAIN_VERIFIED: "Kiểm tra chuỗi toàn vẹn nhật ký",
  AUDIT_EXPORTED: "Xuất tệp nhật ký kiểm toán",
  BACKUP_CREATED: "Khởi tạo gói sao lưu đồng bộ",
  BACKUP_RESTORE_VERIFIED: "Kiểm thử khôi phục cô lập",
  THREAT_REVIEW_VERIFIED: "Xác nhận kiểm soát rủi ro",
  DECISION_REVIEWED: "Phê duyệt quyết định vận hành",
  SALES_IMPORT_STAGED: "Kiểm tra tệp bán hàng tải lên",
  SALES_IMPORT_COMMITTED: "Xác nhận nhập dữ liệu bán hàng",
  GOLD_SNAPSHOT_PUBLISHED: "Xuất bản phiên chụp phân tích",
  AI_POLICY_UPDATED: "Cập nhật cấu hình vận hành trợ lý",
};

export function getAuditActionLabelVi(action: string): string {
  const normalized = (action ?? "").trim().toUpperCase();
  if (!normalized) {
    return "Ghi nhận sự kiện";
  }
  const exact = AUDIT_ACTION_LABELS_VI[normalized];
  if (exact) {
    return exact;
  }
  if (normalized.includes("LOGIN")) return "Sự kiện đăng nhập";
  if (normalized.includes("LOGOUT")) return "Đăng xuất phiên";
  if (normalized.includes("SESSION")) return "Quản lý phiên đăng nhập";
  if (normalized.includes("PASSWORD") || normalized.includes("RECOVERY")) {
    return "Cập nhật mật khẩu & khôi phục";
  }
  if (normalized.includes("MFA")) return "Xác thực hai bước";
  if (normalized.includes("BACKUP") || normalized.includes("RESTORE")) {
    return "Sao lưu & khôi phục";
  }
  if (normalized.includes("EXPORT")) return "Xuất dữ liệu";
  if (normalized.includes("REVIEW") || normalized.includes("APPROV")) {
    return "Rà soát & phê duyệt";
  }
  if (normalized.includes("POLICY") || normalized.includes("PRIVACY")) {
    return "Cập nhật chính sách";
  }
  if (normalized.includes("CREATE")) return "Tạo mới bản ghi";
  if (normalized.includes("UPDATE")) return "Cập nhật cấu hình";
  if (normalized.includes("DELETE") || normalized.includes("REVOKE")) {
    return "Thu hồi / xóa bản ghi";
  }
  return "Ghi nhận sự kiện kiểm toán";
}

export function getAuditSeverityMetaVi(
  severity: AuditSeverity | "P0" | "P1" | "P2",
): {
  label: string;
  variant: "neutral" | "default" | "warning" | "danger";
} {
  switch (severity) {
    case "CRITICAL":
    case "P0":
      return { label: "Nghiêm trọng", variant: "danger" };
    case "HIGH":
    case "P1":
      return { label: "Cao", variant: "danger" };
    case "WARNING":
    case "P2":
      return { label: "Cảnh báo", variant: "warning" };
    default:
      return { label: "Thông tin", variant: "neutral" };
  }
}

export function getAuditOutcomeMetaVi(outcome: AuditOutcome): {
  label: string;
  variant: "success" | "warning" | "danger";
} {
  switch (outcome) {
    case "DENIED":
      return { label: "Bị từ chối", variant: "warning" };
    case "FAILED":
      return { label: "Thất bại", variant: "danger" };
    default:
      return { label: "Thành công", variant: "success" };
  }
}

export function getAccessReviewTypeLabelVi(reviewType: AccessReviewType | string): string {
  switch (reviewType) {
    case "ROLE_PERMISSION_REVIEW":
      return "Rà soát vai trò & quyền hạn";
    case "LOCATION_SCOPE_AUDIT":
      return "Kiểm tra phạm vi chi nhánh";
    case "PII_ACCESS_AUDIT":
      return "Kiểm tra truy cập thông tin liên hệ";
    case "PRIVILEGE_CHANGE_APPROVAL":
      return "Phê duyệt thay đổi đặc quyền";
    default:
      return "Rà soát định kỳ";
  }
}

export function getAccessReviewStatusMetaVi(status: AccessReviewStatus): {
  label: string;
  variant: "warning" | "success" | "danger" | "neutral";
} {
  switch (status) {
    case "APPROVED":
      return { label: "Đã phê duyệt", variant: "success" };
    case "REJECTED":
      return { label: "Đã từ chối", variant: "danger" };
    case "REVOKED":
      return { label: "Đã thu hồi", variant: "danger" };
    default:
      return { label: "Chờ rà soát", variant: "warning" };
  }
}

export function getBackupScopeLabelVi(scope: BackupBundleScope): string {
  switch (scope) {
    case "ANALYTICAL_GOLD_MODELS":
      return "Kho dữ liệu tổng hợp & Bộ dự báo";
    case "OPERATIONAL_NO_AUTH":
      return "Dữ liệu nghiệp vụ (không kèm xác thực)";
    default:
      return "Toàn hệ thống đồng bộ (kèm phân vùng xác thực mã hóa)";
  }
}

export function getBackupStatusMetaVi(status: BackupManifestStatus): {
  label: string;
  variant: "neutral" | "default" | "success" | "danger";
} {
  switch (status) {
    case "RESTORE_TEST_PASSED":
      return { label: "Khôi phục thử đạt", variant: "success" };
    case "RESTORE_TEST_FAILED":
    case "INVALID_CHECKSUM":
      return { label: "Lỗi kiểm định / khôi phục", variant: "danger" };
    case "VERIFIED":
      return { label: "Đã xác minh toàn vẹn", variant: "default" };
    default:
      return { label: "Đã khởi tạo", variant: "neutral" };
  }
}

export function getThreatControlMetaVi(status: ThreatControlStatus): {
  label: string;
  variant: "success" | "warning" | "danger";
} {
  switch (status) {
    case "MITIGATED":
      return { label: "Đã kiểm soát đầy đủ", variant: "success" };
    case "MITIGATED_WITH_LIMITS":
      return { label: "Đã kiểm soát (có giới hạn ghi chú)", variant: "warning" };
    default:
      return { label: "Khoảng trống cần xử lý", variant: "danger" };
  }
}

export function formatByteSizeVi(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes <= 0) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}
