import type { Metadata } from "next";
import { Suspense } from "react";
import { redirect } from "next/navigation";
import { AnalyticsView } from "@/components/analytics/analytics-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Phân tích kinh doanh",
};

function AnalyticsPageFallback() {
  return (
    <div className="space-y-4" aria-label="Đang tải số liệu phân tích">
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

  // Older links opened the advisor as a tab of this page
  if (sp.get("tab") === "advisor") {
    sp.delete("tab");
    redirect(`/advisor?${sp}`);
  }

  const auth = await getServerAuthState();
  const user = auth.status === "authenticated" ? auth.user : null;
  const can = (permission: string) => user?.permissions.includes(permission) ?? false;
  return (
    <AnalyticsView
      isScoped={user?.location_access_mode === "SCOPED"}
      canViewCost={can("finance:view_cost")}
      canViewDecisions={can("decisions:view")}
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
