import { Suspense } from "react";
import type { Metadata } from "next";
import { OpsHubView } from "@/components/ops/ops-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Hệ thống & Dữ liệu nền",
};

function OpsFallback() {
  return (
    <div
      className="space-y-4"
      aria-label="Đang tải không gian hệ thống và dữ liệu nền"
    >
      <Skeleton className="h-12 w-full rounded-xl" />
      <Skeleton className="h-72 w-full rounded-2xl" />
    </div>
  );
}

async function OpsContent() {
  const auth = await getServerAuthState();
  const permissions =
    auth.status === "authenticated" ? auth.user.permissions : [];

  return (
    <OpsHubView
      canViewOps={permissions.includes("ops:view")}
      canManageOps={permissions.includes("ops:manage")}
      canViewJobs={permissions.includes("jobs:view")}
      canManageJobs={permissions.includes("jobs:manage")}
      canViewSources={permissions.includes("sources:view")}
      canManageSources={permissions.includes("sources:manage")}
      canViewLakehouse={permissions.includes("lakehouse:view")}
      canManageLakehouse={permissions.includes("lakehouse:manage")}
      canViewOrg={permissions.includes("org:view")}
      canViewAnalytics={permissions.includes("analytics:view")}
    />
  );
}

export default function OpsPage() {
  return (
    <Suspense fallback={<OpsFallback />}>
      <OpsContent />
    </Suspense>
  );
}
