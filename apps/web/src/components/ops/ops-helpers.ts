import type {
  DependencyProbeStatus,
  OpsDeployEventType,
  OpsDeployStatus,
  OpsEnvName,
  OpsReadinessStatus,
  OpsVerificationKind,
  OpsVerificationStatus,
} from "@/types/ops";

export type OpsUiBadgeVariant =
  | "default"
  | "teal"
  | "success"
  | "warning"
  | "danger"
  | "neutral";

export function getReadinessMetaVi(status: OpsReadinessStatus): {
  label: string;
  variant: OpsUiBadgeVariant;
} {
  switch (status) {
    case "READY":
      return { label: "Sẵn sàng phục vụ", variant: "success" };
    case "DEGRADED":
      return { label: "Hoạt động suy giảm", variant: "warning" };
    case "NOT_READY":
      return { label: "Chưa sẵn sàng", variant: "danger" };
  }
}

export function getProbeStatusMetaVi(status: DependencyProbeStatus): {
  label: string;
  variant: OpsUiBadgeVariant;
} {
  switch (status) {
    case "HEALTHY":
      return { label: "Ổn định", variant: "success" };
    case "DEGRADED":
      return { label: "Cần chú ý", variant: "warning" };
    case "UNHEALTHY":
      return { label: "Mất kết nối", variant: "danger" };
    case "NOT_CONFIGURED":
      return { label: "Chưa cấu hình", variant: "neutral" };
  }
}

export function getRouteGroupLabelVi(group: string): string {
  switch (group) {
    case "ANALYTICS":
      return "Phân tích & Báo cáo";
    case "AUTH":
      return "Đăng nhập & Bảo mật";
    case "SALES":
      return "Bán hàng, Kho & Tài chính";
    case "AI":
      return "Trợ lý & Tri thức";
    case "SYSTEM":
      return "Vận hành & Tác vụ nền";
    default:
      return "Nghiệp vụ vận hành";
  }
}

export function getVerificationKindLabelVi(kind: OpsVerificationKind | string): string {
  switch (kind) {
    case "SECURITY_SCAN":
      return "Quét an toàn & thư viện";
    case "LOAD_BASELINE":
      return "Đo độ trễ & tải cơ sở";
    case "RELEASE_REPRO":
      return "Đóng gói & tái lập phát hành";
    case "CI_LOCAL_GATE":
      return "Kiểm thử tích hợp toàn kho";
    case "COMPAT_CHECK":
      return "Kiểm định hợp đồng tương thích";
    default:
      return kind;
  }
}

export function getVerificationStatusMetaVi(status: OpsVerificationStatus): {
  label: string;
  variant: OpsUiBadgeVariant;
} {
  switch (status) {
    case "PASSED":
      return { label: "Đạt chuẩn", variant: "success" };
    case "PARTIAL":
      return { label: "Đạt một phần", variant: "warning" };
    case "FAILED":
      return { label: "Không đạt", variant: "danger" };
  }
}

export function getDeployEnvLabelVi(envName: OpsEnvName): string {
  switch (envName) {
    case "development":
      return "Phát triển cục bộ";
    case "staging":
      return "Thử nghiệm tách biệt";
    case "local_release":
      return "Bản đóng gói phát hành";
  }
}

export function getDeployEventLabelVi(evType: OpsDeployEventType | string): string {
  switch (evType) {
    case "RELEASE_PACKAGED":
      return "Đóng gói phát hành";
    case "STAGING_PREFLIGHT":
      return "Kiểm tra tiền phát hành";
    case "READINESS_VERIFIED":
      return "Xác minh sẵn sàng";
    case "DEPLOY_STARTED":
      return "Bắt đầu cập nhật";
    case "DEPLOY_SUCCEEDED":
      return "Cập nhật thành công";
    case "DEPLOY_FAILED":
      return "Cập nhật thất bại";
    case "ROLLBACK_EXECUTED":
      return "Hoàn nguyên phiên bản";
    default:
      return evType;
  }
}

export function getDeployStatusMetaVi(status: OpsDeployStatus | string): {
  label: string;
  variant: OpsUiBadgeVariant;
} {
  switch (status) {
    case "VERIFIED":
      return { label: "Đã xác minh", variant: "success" };
    case "RECORDED":
      return { label: "Đã ghi nhận", variant: "default" };
    case "ROLLED_BACK":
      return { label: "Đã hoàn nguyên", variant: "warning" };
    case "FAILED":
      return { label: "Thất bại", variant: "danger" };
    default:
      return { label: status, variant: "neutral" };
  }
}

export function formatDurationCompactVi(seconds: number): string {
  if (!Number.isFinite(seconds) || seconds < 0) {
    return "0 giây";
  }
  const s = Math.floor(seconds);
  if (s < 60) {
    return `${s} giây`;
  }
  const mins = Math.floor(s / 60);
  if (mins < 60) {
    return `${mins} phút ${s % 60} giây`;
  }
  const hrs = Math.floor(mins / 60);
  return `${hrs} giờ ${mins % 60} phút`;
}
