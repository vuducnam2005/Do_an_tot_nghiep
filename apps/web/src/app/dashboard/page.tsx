import { Suspense } from "react";
import type { Metadata } from "next";
import { DashboardView } from "@/components/dashboard/dashboard-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Tổng quan",
};

function DashboardPageFallback() {
  return (
    <div className="space-y-3.5" aria-label="Đang tải dữ liệu tổng quan">
      <Skeleton className="h-12 w-full rounded-xl" />
      <Skeleton className="h-9 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-[minmax(198px,1.36fr)_repeat(5,minmax(0,1fr))] 2xl:gap-3.5">
        <Skeleton className="h-[118px] rounded-xl" />
        <Skeleton className="h-[118px] rounded-xl" />
        <Skeleton className="h-[118px] rounded-xl" />
        <Skeleton className="h-[118px] rounded-xl" />
        <Skeleton className="h-[118px] rounded-xl" />
        <Skeleton className="h-[118px] rounded-xl" />
      </div>
      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <Skeleton className="h-[440px] rounded-xl xl:col-span-8" />
        <Skeleton className="h-[440px] rounded-xl xl:col-span-4" />
      </div>
    </div>
  );
}

async function DashboardContent() {
  const auth = await getServerAuthState();
  const permissions =
    auth.status === "authenticated" ? auth.user.permissions : [];
  const locationAccessMode =
    auth.status === "authenticated"
      ? (auth.user.location_access_mode ?? "ALL_LOCATIONS")
      : "ALL_LOCATIONS";

  const userScopeKey =
    auth.status === "authenticated"
      ? `${auth.user.id}:${auth.user.role}:${locationAccessMode}:${permissions.includes("finance:view_cost") ? "cost" : "nocost"}`
      : "anon";

  return (
    <DashboardView
      currentUser={auth.status === "authenticated" ? auth.user : undefined}
      userScopeKey={userScopeKey}
      locationAccessMode={locationAccessMode}
      canViewAnalytics={permissions.includes("analytics:view")}
      canViewCost={permissions.includes("finance:view_cost")}
      canShareDashboard={permissions.includes("dashboard:share")}
      canManageTargets={permissions.includes("analytics:manage_targets")}
      canViewSales={permissions.includes("sales:view")}
      canViewAnomalies={permissions.includes("anomalies:view")}
      canViewAlerts={permissions.includes("alerts:view")}
      canManageAlerts={permissions.includes("alerts:manage")}
      canViewForecast={permissions.includes("forecasting:view")}
      canViewDecisions={permissions.includes("decisions:view")}
      canViewDataQuality={permissions.includes("data_quality:view")}
      canViewLakehouse={permissions.includes("lakehouse:view")}
      canViewOrg={permissions.includes("org:view")}
      canViewInventory={permissions.includes("inventory:view")}
      canUseAssistant={permissions.includes("assistant:use")}
      canViewScenarios={permissions.includes("scenarios:view")}
    />
  );
}

export default function DashboardPage() {
  return (
    <Suspense fallback={<DashboardPageFallback />}>
      <DashboardContent />
    </Suspense>
  );
}
