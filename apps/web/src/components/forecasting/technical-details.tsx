"use client";

import { Suspense, lazy } from "react";
import { Play } from "lucide-react";
import type { ForecastTarget } from "@/components/forecasting/forecast-look";
import { ModelCheck } from "@/components/forecasting/model-check";
import type { ForecastAccess } from "@/components/forecasting/forecast-view";
import { Button } from "@/components/ui/button";
import { PillTabs } from "@/components/ui/pill-tabs";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchScopedForecastEvaluation } from "@/lib/api/client";
import { useRequest } from "@/lib/use-request";
import type { ScopedForecastResponse } from "@/types/forecasting";

const ResearchPanel = lazy(() =>
  import("@/components/forecasting/forecast-research-panel").then((module) => ({
    default: module.ForecastResearchPanel,
  })),
);
const MonitoringPanel = lazy(() =>
  import("@/components/forecasting/forecast-governance-panels").then((module) => ({
    default: module.ForecastMonitoringPanel,
  })),
);
const RegistryPanel = lazy(() =>
  import("@/components/forecasting/forecast-governance-panels").then((module) => ({
    default: module.ForecastRegistryPanel,
  })),
);
const SchedulesPanel = lazy(() =>
  import("@/components/forecasting/forecast-governance-panels").then((module) => ({
    default: module.ForecastSchedulesPolicyPanel,
  })),
);

type View = "quality" | "research" | "monitoring" | "registry" | "schedules";
const VIEWS: readonly { id: View; label: string; wholeChainOnly?: boolean }[] = [
  { id: "quality", label: "Kiểm định mô hình" },
  { id: "research", label: "So sánh cách tính" },
  { id: "monitoring", label: "Theo dõi sau áp dụng" },
  { id: "registry", label: "Các phiên bản", wholeChainOnly: true },
  { id: "schedules", label: "Lịch chạy & ngưỡng", wholeChainOnly: true },
];

/** How the forecast was built and checked, for whoever wants to look it up. */
export function TechnicalDetails({
  target,
  access,
  forecast,
  loading,
  busy,
  view,
  onView,
  onTrain,
  onVersionChanged,
}: {
  target: ForecastTarget;
  access: ForecastAccess;
  forecast: ScopedForecastResponse | null;
  loading: boolean;
  busy: boolean;
  view: string;
  onView: (view: View) => void;
  onTrain: () => void;
  onVersionChanged: () => void;
}) {
  const views = VIEWS.filter((item) => !access.isScoped || !item.wholeChainOnly);
  const active = views.find((item) => item.id === view)?.id ?? "quality";
  const scope = {
    scopeType: target.scopeType,
    selectedCategory: target.category ?? "",
    selectedProductId: target.productId ?? "",
    selectedLocationId: target.locationId ?? "",
    targetMetric: target.metric,
    horizon: target.horizon,
  };
  const evaluation = useRequest(
    active === "quality" && forecast?.status === "READY" ? JSON.stringify(scope) : null,
    (signal) =>
      fetchScopedForecastEvaluation(
        {
          scopeType: target.scopeType,
          category: target.category ?? undefined,
          productId: target.productId ?? undefined,
          locationId: target.locationId ?? undefined,
          targetMetric: target.metric,
          horizon: target.horizon,
        },
        signal,
      ),
    "Chưa tải được kết quả kiểm định.",
  );
  return (
    <div className="mt-3 space-y-4" data-testid="forecast-technical-panel">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <PillTabs label="Chi tiết kỹ thuật" tabs={views} active={active} onSelect={onView} />
        {access.canTrain ? (
          <Button size="sm" variant="outline" disabled={busy} onClick={onTrain}>
            <Play className="h-3.5 w-3.5" aria-hidden="true" />
            {busy ? "Đang gửi yêu cầu…" : "Cập nhật dự báo"}
          </Button>
        ) : null}
      </div>
      <Suspense fallback={<Skeleton className="h-80 rounded-xl" />}>
        {active === "quality" ? (
          <ModelCheck
            forecast={forecast}
            evaluation={evaluation.data}
            loading={loading || evaluation.loading}
          />
        ) : active === "research" ? (
          <ResearchPanel
            canManageForecastRegistry={access.canManageVersions}
            currency={forecast?.currency ?? "VND"}
            {...scope}
          />
        ) : active === "monitoring" ? (
          <MonitoringPanel currency={forecast?.currency ?? "VND"} {...scope} />
        ) : active === "registry" ? (
          <RegistryPanel
            canManageForecastRegistry={access.canManageVersions}
            canManageForecastJobs={access.canTrain}
            onActivePointerChanged={onVersionChanged}
            {...scope}
          />
        ) : (
          <SchedulesPanel canManageForecastRegistry={access.canManageVersions} />
        )}
      </Suspense>
    </div>
  );
}
