import type { Metadata } from "next";
import { Suspense } from "react";
import { ForecastView } from "@/components/forecasting/forecast-view";
import { EmptyNote } from "@/components/shared/load-state";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Dự báo nhu cầu",
};

async function ForecastingContent() {
  const auth = await getServerAuthState();
  const user = auth.status === "authenticated" ? auth.user : null;
  const can = (permission: string) => user?.permissions.includes(permission) ?? false;
  if (!can("forecasting:view")) {
    return (
      <EmptyNote title="Bạn chưa có quyền xem dự báo">
        Liên hệ quản trị viên để được cấp quyền.
      </EmptyNote>
    );
  }
  return (
    <ForecastView
      access={{
        isScoped: user?.location_access_mode === "SCOPED",
        canTrain: can("jobs:manage"),
        canManageVersions: can("forecasting:manage"),
        canViewDecisions: can("decisions:view"),
      }}
    />
  );
}

export default function ForecastingPage() {
  return (
    <Suspense
      fallback={
        <div className="space-y-4" aria-busy="true" aria-label="Đang tải dự báo">
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-96 rounded-xl" />
        </div>
      }
    >
      <ForecastingContent />
    </Suspense>
  );
}
