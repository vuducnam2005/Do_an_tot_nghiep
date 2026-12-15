import type { Metadata } from "next";
import { Suspense } from "react";
import { redirect } from "next/navigation";
import {
  buildAdvisorHref,
  parseAdvisorFiltersFromSearchParams,
} from "@/components/advisor/advisor-helpers";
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

type SearchParamsRecord = Record<string, string | string[] | undefined>;

function toUrlSearchParams(raw: SearchParamsRecord): URLSearchParams {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(raw)) {
    if (typeof v === "string") sp.set(k, v);
    else if (Array.isArray(v) && v.length > 0 && typeof v[0] === "string") {
      sp.set(k, v[0]);
    }
  }
  return sp;
}

async function AnalyticsContent({
  searchParamsPromise,
}: {
  searchParamsPromise: Promise<SearchParamsRecord>;
}) {
  const rawSp = await searchParamsPromise;
  const sp = toUrlSearchParams(rawSp);

  // Legacy compatibility: redirect /analytics?tab=advisor&... directly to /advisor
  // preserving advisor_tab and all filters with zero wasted deep-analytics fetch.
  if (sp.get("tab") === "advisor") {
    const parsed = parseAdvisorFiltersFromSearchParams(sp);
    redirect(buildAdvisorHref(parsed));
  }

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

export default function AnalyticsPage({
  searchParams,
}: {
  searchParams: Promise<SearchParamsRecord>;
}) {
  return (
    <Suspense fallback={<AnalyticsPageFallback />}>
      <AnalyticsContent searchParamsPromise={searchParams} />
    </Suspense>
  );
}
