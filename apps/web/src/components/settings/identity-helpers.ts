import type {
  AbacActionScope,
  AbacDomain,
  AbacEffect,
  AccessRequestStatus,
  AccessRequestType,
  RecoveryMode,
  SelfRegistrationMode,
} from "@/types/identity";

export function getSelfRegModeLabelVi(mode: SelfRegistrationMode | string): string {
  return mode === "APPROVAL_REQUIRED"
    ? "Cho phép gửi đơn chờ duyệt"
    : "Chỉ quản trị viên tạo tài khoản";
}

export function getRecoveryModeLabelVi(mode: RecoveryMode | string): string {
  return mode === "SMTP_EMAIL_AND_ADMIN"
    ? "Qua hộp thư cấu hình & quản trị viên"
    : "Quản trị viên cấp mã một lần";
}

export function getAccessRequestTypeLabelVi(type: AccessRequestType | string): string {
  switch (type) {
    case "ROLE_ELEVATION":
      return "Nâng cấp vai trò";
    case "LOCATION_SCOPE":
      return "Mở rộng phạm vi đơn vị";
    case "ABAC_EXCEPTION":
      return "Ngoại lệ quy tắc bảo mật";
    default:
      return "Yêu cầu quyền";
  }
}

export function getAccessStatusMetaVi(status: AccessRequestStatus | string): {
  label: string;
  variant: "warning" | "success" | "danger" | "neutral";
} {
  switch (status) {
    case "APPROVED":
      return { label: "Đã phê duyệt", variant: "success" };
    case "REJECTED":
      return { label: "Từ chối", variant: "danger" };
    case "REVOKED":
      return { label: "Đã thu hồi", variant: "neutral" };
    default:
      return { label: "Chờ phê duyệt", variant: "warning" };
  }
}

export function getAbacEffectMetaVi(effect: AbacEffect | string): {
  label: string;
  variant: "success" | "danger";
} {
  return effect === "ALLOW"
    ? { label: "Cho phép", variant: "success" }
    : { label: "Chặn", variant: "danger" };
}

export function getAbacDomainLabelVi(domain: AbacDomain | string): string {
  switch (domain) {
    case "REPORTS_EXPORT":
      return "Xuất báo cáo & nhật ký";
    case "SENSITIVE_PII":
      return "Thông tin liên hệ khách hàng";
    case "ANALYTICS":
      return "Phân tích & tổng hợp";
    case "FINANCE":
      return "Trả hàng, giá vốn & lợi nhuận";
    case "OPS":
      return "Giám sát vận hành";
    case "ALL":
      return "Toàn bộ phân hệ";
    default:
      return "Phân hệ nghiệp vụ";
  }
}

export function getAbacActionLabelVi(action: AbacActionScope | string): string {
  switch (action) {
    case "READ":
      return "Xem dữ liệu";
    case "WRITE":
      return "Ghi / sửa";
    case "EXPORT":
      return "Xuất tệp";
    case "ALL":
      return "Mọi thao tác";
    default:
      return "Thao tác";
  }
}

export function getAuthMethodLabelVi(method: string): string {
  const upper = method.toUpperCase();
  if (upper.includes("OIDC_GOOGLE") && upper.includes("MFA")) {
    return "Google + Xác thực hai bước";
  }
  if (upper.includes("OIDC_MICROSOFT") && upper.includes("MFA")) {
    return "Microsoft + Xác thực hai bước";
  }
  if (upper.includes("OIDC_GOOGLE")) {
    return "Đăng nhập Google";
  }
  if (upper.includes("OIDC_MICROSOFT")) {
    return "Đăng nhập Microsoft";
  }
  if (upper.includes("MFA")) {
    return "Mật khẩu + Xác thực hai bước";
  }
  return "Mật khẩu nội bộ";
}

export function validateEmailInputVi(raw: string): string | null {
  const cleaned = raw.trim().toLowerCase();
  if (!cleaned) {
    return null;
  }
  if (!/^[a-z0-9._%+-]{1,64}@[a-z0-9.-]{1,120}\.[a-z]{2,24}$/.test(cleaned)) {
    return "Địa chỉ thư điện tử không đúng định dạng.";
  }
  return null;
}
