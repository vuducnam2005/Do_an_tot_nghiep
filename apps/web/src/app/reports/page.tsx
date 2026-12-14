import { Suspense } from "react";
import type { Metadata } from "next";
import { ReportsView } from "@/components/reports/reports-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Báo cáo kinh doanh",
};

function ReportsFallback() {
  return (
    <div className="space-y-6" aria-label="Đang tải màn hình báo cáo kinh doanh">
      <Skeleton className="h-24 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
      </div>
      <Skeleton className="h-96 w-full rounded-xl" />
    </div>
  );
}

async function ReportsContent() {
  const auth = await getServerAuthState();
  const permissions =
    auth.status === "authenticated" ? auth.user.permissions : [];

  const canViewSalesReports = permissions.includes("analytics:view");
  const canViewOrg = permissions.includes("org:view");
  const canViewCost = permissions.includes("finance:view_cost");
  const canViewDataQuality = permissions.includes("data_quality:view");
  const canViewInventoryReport =
    permissions.includes("products:view") &&
    permissions.includes("inventory:view");
  const canViewForecastReport = permissions.includes("forecasting:view");
  const canManageReports = permissions.includes("reports:manage");
  const canViewJobs = permissions.includes("jobs:view");
  const canManageJobs = permissions.includes("jobs:manage");
  const canUseAi = permissions.includes("assistant:use");
  const isScopedBranch =
    auth.status === "authenticated" &&
    auth.user.location_access_mode === "SCOPED";

  return (
    <ReportsView
      canViewSalesReports={canViewSalesReports}
      canViewOrg={canViewOrg}
      canViewCost={canViewCost}
      canViewDataQuality={canViewDataQuality}
      canViewInventoryReport={canViewInventoryReport}
      canViewForecastReport={canViewForecastReport}
      canManageReports={canManageReports}
      canViewJobs={canViewJobs}
      canManageJobs={canManageJobs}
      canUseAi={canUseAi}
      isScopedBranch={isScopedBranch}
    />
  );
}

export default function ReportsPage() {
  return (
    <Suspense fallback={<ReportsFallback />}>
      <ReportsContent />
    </Suspense>
  );
}
