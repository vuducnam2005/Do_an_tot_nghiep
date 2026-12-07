import type { Metadata } from "next";
import { AuditSecurityView } from "@/components/audit/audit-security-view";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Nhật ký & Bảo mật",
};

export default async function AuditPage() {
  const auth = await getServerAuthState();
  const permissions =
    auth.status === "authenticated" ? auth.user.permissions : [];

  return (
    <AuditSecurityView
      canViewAudit={permissions.includes("audit:view")}
      canManageAudit={permissions.includes("audit:manage")}
      canManageBackups={permissions.includes("backup:manage")}
    />
  );
}
