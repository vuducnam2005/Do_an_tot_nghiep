import type {
  TenantIsolationMode,
  TenantRole,
  TenantStatus,
  TenantTier,
  WorkspaceType,
} from "@/types/tenant";

export const TENANT_TIER_LABELS: Record<TenantTier, string> = {
  STANDARD_LOCAL: "Tiêu chuẩn nội bộ",
  FREE: "Khởi đầu giới hạn",
  PRO: "Mở rộng nhiều đơn vị",
  ENTERPRISE: "Doanh nghiệp chuyên biệt",
};

export const TENANT_STATUS_LABELS: Record<TenantStatus, string> = {
  ACTIVE: "Đang hoạt động",
  ONBOARDING: "Đang khởi tạo",
  SUSPENDED: "Đang tạm khóa",
  ARCHIVED: "Đã lưu trữ",
};

export const TENANT_ROLE_LABELS: Record<TenantRole, string> = {
  TENANT_OWNER: "Chủ sở hữu tổ chức",
  TENANT_ADMIN: "Quản trị viên tổ chức",
  MEMBER: "Thành viên vận hành",
  CROSS_ORG_AUDITOR: "Kiểm soát liên tổ chức",
};

export const WORKSPACE_TYPE_LABELS: Record<WorkspaceType, string> = {
  PRODUCTION: "Vận hành chính thức",
  SANDBOX: "Thử nghiệm tách biệt",
  REGIONAL_UNIT: "Đơn vị theo vùng",
};

export const ISOLATION_MODE_LABELS: Record<TenantIsolationMode, string> = {
  SHARED_SCHEMA_TENANT_SCOPED: "Tách phạm vi theo mã tổ chức trên cùng máy chủ",
  DEDICATED_NAMESPACE_BOUND: "Tách vùng lưu trữ nguồn riêng theo tổ chức",
};

export function mapTenantTierLabel(tier: TenantTier | string): string {
  return TENANT_TIER_LABELS[tier as TenantTier] ?? "Tiêu chuẩn";
}

export function mapTenantStatusLabel(status: TenantStatus | string): string {
  return TENANT_STATUS_LABELS[status as TenantStatus] ?? "Đang hoạt động";
}

export function mapTenantRoleLabel(role: TenantRole | string): string {
  return TENANT_ROLE_LABELS[role as TenantRole] ?? "Thành viên";
}

export function mapWorkspaceTypeLabel(workspaceType: WorkspaceType | string): string {
  return (
    WORKSPACE_TYPE_LABELS[workspaceType as WorkspaceType] ?? "Vận hành chính thức"
  );
}

export function mapIsolationModeLabel(mode: TenantIsolationMode | string): string {
  return (
    ISOLATION_MODE_LABELS[mode as TenantIsolationMode] ??
    "Tách phạm vi theo mã tổ chức"
  );
}

export function computeQuotaUtilizationPercent(used: number, max: number): number {
  if (!Number.isFinite(used) || !Number.isFinite(max) || max <= 0) {
    return 0;
  }
  return Math.max(0, Math.min(100, Math.round((used / max) * 100)));
}

export function getQuotaBarSeverity(
  used: number,
  max: number,
): "normal" | "warning" | "critical" {
  const pct = computeQuotaUtilizationPercent(used, max);
  if (pct >= 100) {
    return "critical";
  }
  if (pct >= 80) {
    return "warning";
  }
  return "normal";
}
