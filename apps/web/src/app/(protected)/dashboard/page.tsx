import { Suspense } from "react";
import type { Metadata } from "next";
import { DashboardView } from "@/components/dashboard/dashboard-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Tổng quan",
};

function DashboardFallback() {
  return (
    <div className="space-y-4" aria-label="Đang tải số liệu tổng quan">
      <Skeleton className="h-10 w-full max-w-3xl rounded-lg" />
      <div className="grid grid-cols-2 gap-2.5 sm:gap-3 xl:grid-cols-4">
        {[0, 1, 2, 3].map((item) => (
          <Skeleton key={item} className="h-28 rounded-xl" />
        ))}
      </div>
      <div className="grid gap-4 xl:grid-cols-2">
        <Skeleton className="h-96 rounded-xl" />
        <Skeleton className="h-96 rounded-xl" />
      </div>
    </div>
  );
}

async function DashboardContent() {
  const auth = await getServerAuthState();
  const user = auth.status === "authenticated" ? auth.user : null;
  const can = (permission: string) => user?.permissions.includes(permission) ?? false;
  return (
    <DashboardView
      isScoped={user?.location_access_mode === "SCOPED"}
      canViewDecisions={can("decisions:view")}
      canPropose={can("decisions:propose")}
      canViewForecast={can("forecasting:view")}
      canViewCost={user?.is_admin === true || can("finance:view_cost")}
    />
  );
}

export default function DashboardPage() {
  return (
    <Suspense fallback={<DashboardFallback />}>
      <DashboardContent />
    </Suspense>
  );
}
