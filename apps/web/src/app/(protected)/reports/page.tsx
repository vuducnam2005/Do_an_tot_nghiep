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
    <div className="space-y-4" aria-label="Đang tải báo cáo">
      <Skeleton className="h-11 w-full rounded-lg" />
      <Skeleton className="h-10 w-full rounded-lg" />
      <div className="grid grid-cols-2 gap-2.5 sm:gap-3 xl:grid-cols-4">
        {[0, 1, 2, 3].map((item) => (
          <Skeleton key={item} className="h-28 rounded-xl" />
        ))}
      </div>
      <Skeleton className="h-96 w-full rounded-xl" />
    </div>
  );
}

async function ReportsContent() {
  const auth = await getServerAuthState();
  const user = auth.status === "authenticated" ? auth.user : null;
  const can = (permission: string) => user?.permissions.includes(permission) ?? false;
  return (
    <ReportsView
      access={{
        isScoped: user?.location_access_mode === "SCOPED",
        canViewStock: can("products:view") && can("inventory:view"),
        canViewForecast: can("forecasting:view"),
        canViewDecisions: can("decisions:view"),
      }}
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
