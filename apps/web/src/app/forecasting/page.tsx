import { Suspense } from "react";
import type { Metadata } from "next";
import { ForecastingView } from "@/components/forecasting/forecasting-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Dự báo",
  description:
    "Dự báo doanh thu, sản lượng bán và số đơn hàng theo kỳ hạn 7, 14 hoặc 30 ngày cho toàn hệ thống, danh mục, mặt hàng và chi nhánh.",
};

export default async function ForecastingPage() {
  const auth = await getServerAuthState();
  const permissions =
    auth.status === "authenticated" ? auth.user.permissions : [];

  return (
    <Suspense
      fallback={
        <div className="space-y-4" aria-label="Đang chuẩn bị không gian dự báo">
          <Skeleton className="h-12 w-full rounded-xl" />
          <Skeleton className="h-16 w-full rounded-xl" />
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Skeleton className="h-28 rounded-xl" />
            <Skeleton className="h-28 rounded-xl" />
            <Skeleton className="h-28 rounded-xl" />
            <Skeleton className="h-28 rounded-xl" />
          </div>
          <Skeleton className="h-80 w-full rounded-xl" />
        </div>
      }
    >
      <ForecastingView
        canManageForecastJobs={permissions.includes("jobs:manage")}
        canManageForecastRegistry={permissions.includes("forecasting:manage")}
        canViewOrg={permissions.includes("org:view")}
      />
    </Suspense>
  );
}
