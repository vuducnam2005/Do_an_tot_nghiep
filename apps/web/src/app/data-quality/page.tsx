import { Suspense } from "react";
import type { Metadata } from "next";
import { DataQualityView } from "@/components/quality/data-quality-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Chất lượng dữ liệu",
};

function DataQualityPageFallback() {
  return (
    <div className="space-y-6" aria-label="Đang tải trang chất lượng dữ liệu">
      <Skeleton className="h-20 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Skeleton className="h-32 rounded-xl" />
        <Skeleton className="h-32 rounded-xl" />
        <Skeleton className="h-32 rounded-xl" />
        <Skeleton className="h-32 rounded-xl" />
      </div>
      <Skeleton className="h-64 w-full rounded-xl" />
    </div>
  );
}

async function DataQualityContent() {
  const auth = await getServerAuthState();
  const permissions =
    auth.status === "authenticated" ? auth.user.permissions : [];

  return (
    <DataQualityView
      canViewDataQuality={permissions.includes("data_quality:view")}
      canManageDataQuality={permissions.includes("data_quality:manage")}
      canViewLakehouse={permissions.includes("lakehouse:view")}
    />
  );
}

export default function DataQualityPage() {
  return (
    <Suspense fallback={<DataQualityPageFallback />}>
      <DataQualityContent />
    </Suspense>
  );
}
