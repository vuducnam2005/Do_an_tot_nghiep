import type { Metadata } from "next";
import { Suspense } from "react";
import { Lock } from "lucide-react";
import { BusinessAdvisorWorkspace } from "@/components/advisor/business-advisor-workspace";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Cố vấn kinh doanh",
};

function AdvisorPageFallback() {
  return (
    <div
      className="space-y-4"
      aria-label="Đang tải không gian Cố vấn kinh doanh"
    >
      <Skeleton className="h-36 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
      </div>
      <Skeleton className="h-72 w-full rounded-xl" />
    </div>
  );
}

async function AdvisorContent() {
  const auth = await getServerAuthState();
  const permissions =
    auth.status === "authenticated" ? auth.user.permissions : [];
  const canViewAnalytics = permissions.includes("analytics:view");

  if (!canViewAnalytics) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center px-6 py-12 text-center">
          <Lock
            className="h-10 w-10 text-text-muted"
            strokeWidth={1.5}
            aria-hidden="true"
          />
          <h2 className="mt-3 text-base font-semibold text-on-surface">
            Không có quyền truy cập Cố vấn kinh doanh
          </h2>
          <p className="mt-1 max-w-md text-sm text-text-secondary">
            Tài khoản hiện tại chưa được cấp quyền xem phân tích kinh doanh.
          </p>
        </CardContent>
      </Card>
    );
  }

  const userScopeKey =
    auth.status === "authenticated"
      ? `${auth.user.id}:${auth.user.role}:${auth.user.location_access_mode}`
      : "anon";

  return (
    <BusinessAdvisorWorkspace
      userScopeKey={userScopeKey}
      canViewCost={permissions.includes("finance:view_cost")}
      canAdjustInventory={permissions.includes("inventory:adjust")}
      canViewInventory={permissions.includes("inventory:view")}
      canUseAi={permissions.includes("assistant:use")}
    />
  );
}

export default function AdvisorPage() {
  return (
    <Suspense fallback={<AdvisorPageFallback />}>
      <AdvisorContent />
    </Suspense>
  );
}
