import type { Metadata } from "next";
import { Suspense } from "react";
import { AnalyticsView } from "@/components/analytics/analytics-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Phân tích kinh doanh",
};

function AnalyticsPageFallback() {
  return (
    <div
      className="space-y-4"
      aria-label="Đang tải không gian phân tích chuyên sâu"
    >
      <Skeleton className="h-12 w-full rounded-xl" />
      <Skeleton className="h-20 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
      </div>
      <Skeleton className="h-72 w-full rounded-xl" />
    </div>
  );
}

async function AnalyticsContent() {
  const auth = await getServerAuthState();
  const permissions =
    auth.status === "authenticated" ? auth.user.permissions : [];

  return (
    <AnalyticsView
      canViewAnalytics={permissions.includes("analytics:view")}
      canManageTargets={permissions.includes("analytics:manage_targets")}
      canViewOrg={permissions.includes("org:view")}
      canViewSales={permissions.includes("sales:view")}
      canViewProducts={permissions.includes("products:view")}
      canViewCost={permissions.includes("finance:view_cost")}
      canViewInventory={permissions.includes("inventory:view")}
      canAdjustInventory={permissions.includes("inventory:adjust")}
      canUseAi={permissions.includes("assistant:use")}
    />
  );
}

export default function AnalyticsPage() {
  return (
    <Suspense fallback={<AnalyticsPageFallback />}>
      <AnalyticsContent />
    </Suspense>
  );
}
