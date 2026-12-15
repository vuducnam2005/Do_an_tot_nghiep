"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  BookOpen,
  CalendarRange,
  Camera,
  ChevronDown,
  Clock,
  Compass,
  Download,
  FileSpreadsheet,
  Filter,
  GripVertical,
  Info,
  Layers,
  LayoutGrid,
  RefreshCw,
  RotateCcw,
  Search,
  SlidersHorizontal,
  Sparkles,
  X,
} from "lucide-react";
import {
  areDashboardFiltersEqual,
  computeCalendarMonthRange,
  computePresetDateRange,
  countInclusiveCalendarDays,
  countSecondaryDashboardFilters,
  type DashboardFilterState,
  isDateRangeOutsideAvailableData,
  reconcileProductOnCategoryChange,
  stripRawSnapshotIdsVi,
  validateDashboardDateRange,
} from "@/components/dashboard/dashboard-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { mapSourceLayerLabel } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { BusinessAnalyticsResponse } from "@/types/dashboard";
import type {
  DashboardLayoutItem,
  DashboardWorkspaceResponse,
} from "@/types/dashboard-builder";
import type { MetricCompareMode, MetricGrain } from "@/types/metrics";
import type { OrgLocationItem } from "@/types/organization";
import {
  getFreshnessSlaDisplay,
  type QualityOverviewResponse,
} from "@/types/quality";
import type { TenantContextResponse } from "@/types/tenant";

const COMPARE_LABELS: Record<MetricCompareMode, string> = {
  none: "Không so sánh",
  previous_period: "Kỳ liền trước",
  same_period_last_year: "Cùng kỳ năm trước",
};

const GRAIN_LABELS: Record<MetricGrain, string> = {
  day: "Theo ngày",
  week: "Theo tuần",
  month: "Theo tháng",
  year: "Theo năm",
};

export interface DashboardProductOption {
  id: string;
  label: string;
  category?: string;
}

export interface DashboardToolbarProps {
  canViewAnalytics: boolean;
  canViewOrg: boolean;
  canViewScenarios: boolean;
  canUseAssistant: boolean;
  canViewLakehouse?: boolean;
  canViewDataQuality?: boolean;
  hasAnalyticsData: boolean;
  analytics?: BusinessAnalyticsResponse | null;
  qualityOverview?: QualityOverviewResponse | null;
  tenantCtx?: TenantContextResponse | null;
  lastUiRefreshedAt?: string;
  uiRefreshDurationMs?: number | null;
  forecastReadyLabel?: string | null;
  onOpenTechInfo?: () => void;
  currency: string;
  availableMinDate?: string;
  availableMaxDate?: string;
  availableCategories: readonly string[];
  availableChannels: readonly string[];
  productOptions: ReadonlyArray<DashboardProductOption>;
  orgLocations: readonly OrgLocationItem[];
  appliedFilters: DashboardFilterState;
  draftFilters: DashboardFilterState;
  onDraftChange: (
    updater: (prev: DashboardFilterState) => DashboardFilterState,
  ) => void;
  onApplyForm: (event: React.FormEvent<HTMLFormElement>) => void;
  onCommitFilters: (next: DashboardFilterState) => void;
  onResetFilters: () => void;
  validationWarning: string;
  isRefreshing: boolean;
  onRefreshAll: () => void;
  isExportingXlsx: boolean;
  isExportingCsv: boolean;
  onOpenExecutiveExport: () => void;
  onExportReport: (format: "xlsx" | "csv") => void;
  advisorHref: string;
  reportsHref: string;
  assistantHref: string;
  scenariosHref: string;
  onOpenDefinitions: () => void;
  // Personalization controls (secondary menu)
  workspace: DashboardWorkspaceResponse | null;
  activeLayoutCode: string;
  activeSavedLayout: DashboardLayoutItem | null;
  visibleWidgetCount: number;
  totalWidgetCount: number;
  isDirtyCustomization: boolean;
  inlineCustomize: boolean;
  builderBusy: boolean;
  onSelectLayoutCode: (code: string) => void;
  onToggleInlineCustomize: () => void;
  onOpenBuilder: (tab: "widgets" | "snapshots") => void;
  onResetDefaultDashboard: () => void;
}

export function DashboardToolbar({
  canViewAnalytics,
  canViewOrg,
  canViewScenarios,
  canUseAssistant,
  canViewLakehouse = false,
  canViewDataQuality = false,
  hasAnalyticsData,
  analytics = null,
  qualityOverview = null,
  tenantCtx = null,
  lastUiRefreshedAt = "",
  uiRefreshDurationMs = null,
  forecastReadyLabel = null,
  onOpenTechInfo,
  currency,
  availableMinDate,
  availableMaxDate,
  availableCategories,
  availableChannels,
  productOptions,
  orgLocations,
  appliedFilters,
  draftFilters,
  onDraftChange,
  onApplyForm,
  onCommitFilters,
  onResetFilters,
  validationWarning,
  isRefreshing,
  onRefreshAll,
  isExportingXlsx,
  isExportingCsv,
  onOpenExecutiveExport,
  onExportReport,
  advisorHref,
  reportsHref,
  assistantHref,
  scenariosHref,
  onOpenDefinitions,
  workspace,
  activeLayoutCode,
  activeSavedLayout,
  visibleWidgetCount,
  totalWidgetCount,
  isDirtyCustomization,
  inlineCustomize,
  builderBusy,
  onSelectLayoutCode,
  onToggleInlineCustomize,
  onOpenBuilder,
  onResetDefaultDashboard,
}: DashboardToolbarProps) {
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);
  const [dateMenuOpen, setDateMenuOpen] = useState(false);
  const [moreFiltersOpen, setMoreFiltersOpen] = useState(false);
  const [exportMenuOpen, setExportMenuOpen] = useState(false);
  const [customizeMenuOpen, setCustomizeMenuOpen] = useState(false);
  const [sourceInfoOpen, setSourceInfoOpen] = useState(false);

  const [productSearchRaw, setProductSearchRaw] = useState("");
  const [productSearchDebounced, setProductSearchDebounced] = useState("");

  const dateMenuRef = useRef<HTMLDivElement | null>(null);
  const moreFiltersRef = useRef<HTMLDivElement | null>(null);
  const exportMenuRef = useRef<HTMLDivElement | null>(null);
  const customizeMenuRef = useRef<HTMLDivElement | null>(null);
  const sourceInfoRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setProductSearchDebounced(productSearchRaw.trim().toLowerCase());
    }, 200);
    return () => window.clearTimeout(timer);
  }, [productSearchRaw]);

  useEffect(() => {
    if (
      !dateMenuOpen &&
      !moreFiltersOpen &&
      !exportMenuOpen &&
      !customizeMenuOpen &&
      !sourceInfoOpen &&
      !mobileFiltersOpen
    ) {
      return;
    }
    const handlePointerDown = (event: MouseEvent) => {
      const target = event.target as Node | null;
      if (
        dateMenuOpen &&
        dateMenuRef.current &&
        target &&
        !dateMenuRef.current.contains(target)
      ) {
        setDateMenuOpen(false);
      }
      if (
        moreFiltersOpen &&
        moreFiltersRef.current &&
        target &&
        !moreFiltersRef.current.contains(target)
      ) {
        setMoreFiltersOpen(false);
      }
      if (
        exportMenuOpen &&
        exportMenuRef.current &&
        target &&
        !exportMenuRef.current.contains(target)
      ) {
        setExportMenuOpen(false);
      }
      if (
        customizeMenuOpen &&
        customizeMenuRef.current &&
        target &&
        !customizeMenuRef.current.contains(target)
      ) {
        setCustomizeMenuOpen(false);
      }
      if (
        sourceInfoOpen &&
        sourceInfoRef.current &&
        target &&
        !sourceInfoRef.current.contains(target)
      ) {
        setSourceInfoOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setDateMenuOpen(false);
        setMoreFiltersOpen(false);
        setExportMenuOpen(false);
        setCustomizeMenuOpen(false);
        setSourceInfoOpen(false);
        setMobileFiltersOpen(false);
      }
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [
    customizeMenuOpen,
    dateMenuOpen,
    exportMenuOpen,
    mobileFiltersOpen,
    moreFiltersOpen,
    sourceInfoOpen,
  ]);

  void currency;

  const isDraftDirty = !areDashboardFiltersEqual(draftFilters, appliedFilters);
  const draftDateValidationError = validateDashboardDateRange(
    draftFilters.startDate,
    draftFilters.endDate,
  );
  const draftOutsideAvailable = isDateRangeOutsideAvailableData(
    draftFilters.startDate,
    draftFilters.endDate,
    availableMinDate,
    availableMaxDate,
  );
  const effectiveValidationError = validationWarning || draftDateValidationError;

  const secondaryFilterCount = countSecondaryDashboardFilters(appliedFilters);
  const draftSecondaryCount = countSecondaryDashboardFilters(draftFilters);

  const activeFilterCount =
    (appliedFilters.startDate || appliedFilters.endDate ? 1 : 0) +
    (appliedFilters.category ? 1 : 0) +
    (appliedFilters.productId ? 1 : 0) +
    (appliedFilters.channel ? 1 : 0) +
    (appliedFilters.locationId ? 1 : 0) +
    (appliedFilters.grain !== "day" ? 1 : 0) +
    (appliedFilters.compareMode !== "none" ? 1 : 0);

  const thisMonthRange = useMemo(
    () => computeCalendarMonthRange("this_month"),
    [],
  );
  const lastMonthRange = useMemo(
    () => computeCalendarMonthRange("last_month"),
    [],
  );

  const filteredProductOptions = useMemo(() => {
    const cleanCat = draftFilters.category.trim();
    return productOptions.filter((opt) => {
      if (cleanCat && opt.category && opt.category !== cleanCat) {
        return false;
      }
      if (!productSearchDebounced) {
        return true;
      }
      return (
        opt.label.toLowerCase().includes(productSearchDebounced) ||
        opt.id.toLowerCase().includes(productSearchDebounced)
      );
    });
  }, [draftFilters.category, productOptions, productSearchDebounced]);

  const appliedEffectiveStart =
    appliedFilters.startDate || availableMinDate || "";
  const appliedEffectiveEnd = appliedFilters.endDate || availableMaxDate || "";
  const appliedDayCount = countInclusiveCalendarDays(
    appliedEffectiveStart,
    appliedEffectiveEnd,
  );

  const appliedLocationName = appliedFilters.locationId
    ? (orgLocations.find((l) => l.location_id === appliedFilters.locationId)
        ?.location_name ?? appliedFilters.locationId)
    : canViewOrg && orgLocations.length > 0
      ? "Toàn chuỗi chi nhánh"
      : "Phạm vi được phân quyền";

  const selectedProductLabel = appliedFilters.productId
    ? (productOptions.find((p) => p.id === appliedFilters.productId)?.label ??
      appliedFilters.productId)
    : "";

  const draftDateLabel =
    draftFilters.startDate || draftFilters.endDate
      ? `${draftFilters.startDate ? formatDateVi(draftFilters.startDate) : "..."} – ${draftFilters.endDate ? formatDateVi(draftFilters.endDate) : "..."}`
      : availableMinDate && availableMaxDate
        ? `Toàn bộ (${formatDateVi(availableMinDate)} – ${formatDateVi(availableMaxDate)})`
        : "Toàn bộ kỳ dữ liệu";

  const slaDisplay = qualityOverview
    ? getFreshnessSlaDisplay(qualityOverview.freshness.sla_status)
    : null;
  const safeForecastLabel = stripRawSnapshotIdsVi(forecastReadyLabel);

  const handleSelectDraftPresetDays = (days: number | "all") => {
    if (days === "all") {
      onDraftChange((prev) => ({ ...prev, startDate: "", endDate: "" }));
      return;
    }
    const range = computePresetDateRange(availableMaxDate, days, availableMinDate);
    if (!range) {
      return;
    }
    onDraftChange((prev) => ({
      ...prev,
      startDate: range.startDate,
      endDate: range.endDate,
    }));
  };

  const handleSelectCalendarPreset = (kind: "this_month" | "last_month") => {
    const range = kind === "this_month" ? thisMonthRange : lastMonthRange;
    if (!range) {
      return;
    }
    onDraftChange((prev) => ({
      ...prev,
      startDate: range.startDate,
      endDate: range.endDate,
    }));
  };

  const handleCategoryDraftChange = (nextCategory: string) => {
    onDraftChange((prev) =>
      reconcileProductOnCategoryChange(prev, nextCategory, productOptions),
    );
  };

  const handleRemoveAppliedChip = (
    patch: Partial<DashboardFilterState>,
  ) => {
    const nextApplied = { ...appliedFilters, ...patch };
    onCommitFilters(nextApplied);
  };

  const handleUndoDraft = () => {
    onDraftChange(() => ({ ...appliedFilters }));
  };

  const renderDatePresetButtons = () => (
    <div className="space-y-2.5">
      <div>
        <p className="text-[11px] font-medium text-text-secondary">
          Theo mốc dữ liệu mới nhất
          {availableMaxDate ? ` (${formatDateVi(availableMaxDate)})` : ""}
        </p>
        <div className="mt-1.5 flex flex-wrap gap-1.5">
          {(
            [
              { label: "7 ngày", days: 7 as const },
              { label: "30 ngày", days: 30 as const },
              { label: "90 ngày", days: 90 as const },
              { label: "Toàn bộ", days: "all" as const },
            ] as const
          ).map((preset) => {
            const presetRange =
              preset.days === "all"
                ? null
                : computePresetDateRange(
                    availableMaxDate,
                    preset.days,
                    availableMinDate,
                  );
            const isActivePreset =
              preset.days === "all"
                ? !draftFilters.startDate && !draftFilters.endDate
                : Boolean(
                    presetRange &&
                      draftFilters.startDate === presetRange.startDate &&
                      draftFilters.endDate === presetRange.endDate,
                  );
            return (
              <button
                key={preset.label}
                type="button"
                aria-pressed={isActivePreset}
                data-testid={`dashboard-preset-${preset.days}`}
                onClick={() => handleSelectDraftPresetDays(preset.days)}
                className={cn(
                  "cursor-pointer rounded-md border px-2.5 py-1 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  isActivePreset
                    ? "border-primary bg-primary-soft font-semibold text-primary"
                    : "border-border bg-neutral text-on-surface hover:border-primary/40 hover:bg-primary-soft/50 hover:text-primary",
                )}
              >
                {preset.label}
              </button>
            );
          })}
        </div>
      </div>

      <div className="border-t border-border/70 pt-2">
        <p className="text-[11px] font-medium text-text-secondary">
          Theo ngày lịch hiện tại
        </p>
        <div className="mt-1.5 grid grid-cols-2 gap-1.5">
          {(
            [
              {
                key: "this_month" as const,
                label: "Tháng này",
                range: thisMonthRange,
              },
              {
                key: "last_month" as const,
                label: "Tháng trước",
                range: lastMonthRange,
              },
            ] as const
          ).map((item) => {
            const isActive = Boolean(
              item.range &&
                draftFilters.startDate === item.range.startDate &&
                draftFilters.endDate === item.range.endDate,
            );
            const outside = item.range
              ? isDateRangeOutsideAvailableData(
                  item.range.startDate,
                  item.range.endDate,
                  availableMinDate,
                  availableMaxDate,
                )
              : false;
            return (
              <button
                key={item.key}
                type="button"
                aria-pressed={isActive}
                data-testid={`dashboard-preset-${item.key}`}
                onClick={() => handleSelectCalendarPreset(item.key)}
                className={cn(
                  "flex cursor-pointer flex-col items-start rounded-md border px-2 py-1.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  isActive
                    ? "border-primary bg-primary-soft text-primary"
                    : "border-border bg-neutral text-on-surface hover:border-primary/40 hover:bg-primary-soft/40",
                )}
              >
                <span className="text-[11px] font-semibold">{item.label}</span>
                {item.range ? (
                  <span className="text-[10px] text-text-muted tabular-nums">
                    {formatDateVi(item.range.startDate)} –{" "}
                    {formatDateVi(item.range.endDate)}
                  </span>
                ) : null}
                {outside ? (
                  <span className="mt-0.5 text-[10px] font-medium text-warning-text">
                    Ngoài vùng dữ liệu có sẵn
                  </span>
                ) : null}
              </button>
            );
          })}
        </div>
      </div>

      <div className="border-t border-border/70 pt-2">
        <p className="text-[11px] font-medium text-text-secondary">
          Tùy chọn khoảng ngày
        </p>
        <div className="mt-1.5 grid grid-cols-2 gap-2">
          <div className="space-y-1">
            <label
              htmlFor="dashboard-start-date"
              className="block text-[11px] font-medium text-text-secondary"
            >
              Từ ngày
            </label>
            <input
              id="dashboard-start-date"
              type="date"
              value={draftFilters.startDate}
              onChange={(event) =>
                onDraftChange((prev) => ({
                  ...prev,
                  startDate: event.target.value,
                }))
              }
              className="h-8.5 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            />
          </div>
          <div className="space-y-1">
            <label
              htmlFor="dashboard-end-date"
              className="block text-[11px] font-medium text-text-secondary"
            >
              Đến ngày
            </label>
            <input
              id="dashboard-end-date"
              type="date"
              value={draftFilters.endDate}
              onChange={(event) =>
                onDraftChange((prev) => ({
                  ...prev,
                  endDate: event.target.value,
                }))
              }
              className="h-8.5 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            />
          </div>
        </div>
        {draftDateValidationError ? (
          <p className="mt-1.5 text-[11px] font-medium text-danger-text">
            {draftDateValidationError}
          </p>
        ) : draftOutsideAvailable && availableMaxDate ? (
          <p className="mt-1.5 text-[11px] text-warning-text">
            Lưu ý: dữ liệu hiện có đến ngày {formatDateVi(availableMaxDate)}.
            Khoảng ngày đang chọn nằm ngoài phạm vi này.
          </p>
        ) : null}
      </div>
    </div>
  );

  return (
    <div
      data-testid="dashboard-toolbar-card"
      className="rounded-xl border border-border bg-surface shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
    >
      {/* ZONE A: Executive Header */}
      <div className="flex flex-col gap-3 border-b border-border/80 px-4 py-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="min-w-0 space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-lg font-bold tracking-tight text-navy-900 sm:text-xl">
              Tổng quan kinh doanh
            </h1>
            {isRefreshing ? (
              <Badge variant="neutral" className="text-[11px]">
                Đang cập nhật...
              </Badge>
            ) : null}
          </div>

          <div
            data-testid="dashboard-context-strip"
            className="flex flex-wrap items-center gap-x-2.5 gap-y-1 text-xs text-text-secondary"
          >
            <span className="font-medium text-on-surface">
              {appliedLocationName}
            </span>
            <span className="text-border-strong" aria-hidden="true">
              ·
            </span>
            <span className="inline-flex items-center gap-1 tabular-nums">
              <CalendarRange
                className="h-3.5 w-3.5 shrink-0 text-primary"
                aria-hidden="true"
              />
              <strong className="font-semibold text-on-surface">
                {appliedEffectiveStart && appliedEffectiveEnd
                  ? `${formatDateVi(appliedEffectiveStart)} – ${formatDateVi(appliedEffectiveEnd)}`
                  : "Toàn bộ kỳ dữ liệu"}
              </strong>
              {appliedDayCount !== null ? (
                <span className="text-text-muted">
                  ({formatNumberVi(appliedDayCount)} ngày)
                </span>
              ) : null}
            </span>
            {analytics?.updated_at ? (
              <>
                <span className="hidden text-border-strong sm:inline" aria-hidden="true">
                  ·
                </span>
                <span className="inline-flex items-center gap-1 text-text-muted tabular-nums">
                  <Clock className="h-3 w-3 shrink-0" aria-hidden="true" />
                  <span>Cập nhật: {formatDateTimeVi(analytics.updated_at)}</span>
                </span>
              </>
            ) : null}

            {/* Subtle Source Details Popover */}
            {analytics ? (
              <div ref={sourceInfoRef} className="relative inline-flex">
                <button
                  type="button"
                  data-testid="dashboard-tech-context-btn"
                  aria-expanded={sourceInfoOpen}
                  onClick={() => {
                    const nextOpen = !sourceInfoOpen;
                    setSourceInfoOpen(nextOpen);
                    if (nextOpen && onOpenTechInfo) {
                      onOpenTechInfo();
                    }
                  }}
                  className="inline-flex cursor-pointer items-center gap-1 rounded px-1.5 py-0.5 text-[11px] font-medium text-text-muted transition-colors hover:bg-neutral hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <Info className="h-3 w-3" aria-hidden="true" />
                  <span>Nguồn dữ liệu</span>
                </button>
                {sourceInfoOpen ? (
                  <div
                    role="dialog"
                    aria-label="Chi tiết nguồn và thời điểm cập nhật"
                    className="absolute left-0 top-full z-40 mt-1.5 w-72 max-w-[85vw] space-y-1.5 rounded-xl border border-border bg-surface p-3 text-xs shadow-lg"
                  >
                    <p className="font-semibold text-on-surface">
                      Thông tin cập nhật số liệu
                    </p>
                    <div className="space-y-1 text-text-secondary">
                      <p className="flex items-center justify-between gap-2">
                        <span className="inline-flex items-center gap-1">
                          <Layers className="h-3 w-3 text-secondary" aria-hidden="true" />
                          <span>Nguồn tổng hợp:</span>
                        </span>
                        <strong className="text-on-surface">
                          {canViewLakehouse ? (
                            <Link
                              href="/ops?section=lakehouse&tab=flow"
                              prefetch={false}
                              data-testid="dashboard-source-lineage-link"
                              onClick={() => setSourceInfoOpen(false)}
                              className="text-primary hover:underline"
                            >
                              {mapSourceLayerLabel(analytics.source_layer)}
                            </Link>
                          ) : (
                            mapSourceLayerLabel(analytics.source_layer)
                          )}
                        </strong>
                      </p>
                      <p className="flex items-center justify-between gap-2 tabular-nums">
                        <span>Số dòng hợp lệ:</span>
                        <strong className="text-on-surface">
                          {formatNumberVi(analytics.total_records)}
                        </strong>
                      </p>
                      {canViewDataQuality && slaDisplay ? (
                        <p className="flex items-center justify-between gap-2">
                          <span>Độ mới dữ liệu:</span>
                          <Link
                            href="/data-quality?tab=freshness"
                            prefetch={false}
                            data-testid="dashboard-d03-freshness-badge"
                            onClick={() => setSourceInfoOpen(false)}
                            className="font-semibold text-primary hover:underline"
                          >
                            {slaDisplay.shortLabel}
                          </Link>
                        </p>
                      ) : null}
                      {safeForecastLabel ? (
                        <p className="flex items-center justify-between gap-2">
                          <span>Dự báo:</span>
                          <strong className="text-on-surface">{safeForecastLabel}</strong>
                        </p>
                      ) : null}
                      {tenantCtx ? (
                        <p
                          data-testid="dashboard-tenant-scope-banner"
                          className="border-t border-border/70 pt-1"
                        >
                          Đơn vị:{" "}
                          <strong className="text-on-surface">
                            {tenantCtx.active_tenant.tenant_name}
                          </strong>
                        </p>
                      ) : null}
                      {lastUiRefreshedAt ? (
                        <p className="border-t border-border/70 pt-1 text-[11px] text-text-muted tabular-nums">
                          Mở lúc {formatDateTimeVi(lastUiRefreshedAt)}
                          {typeof uiRefreshDurationMs === "number"
                            ? ` (${formatNumberVi(uiRefreshDurationMs)} ms)`
                            : ""}
                        </p>
                      ) : null}
                    </div>
                  </div>
                ) : null}
              </div>
            ) : null}
          </div>
        </div>

        {/* Right: Restrained Primary Actions */}
        <div className="flex flex-wrap items-center gap-1.5 lg:shrink-0 lg:flex-nowrap">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onRefreshAll}
            disabled={isRefreshing}
            aria-label="Làm mới số liệu tổng quan"
            className="h-9 px-3"
          >
            <RefreshCw
              className={cn("h-3.5 w-3.5", isRefreshing && "animate-spin")}
              aria-hidden="true"
            />
            <span>{isRefreshing ? "Đang tải..." : "Làm mới"}</span>
          </Button>

          {canViewAnalytics ? (
            <div ref={exportMenuRef} className="relative">
              <Button
                type="button"
                variant="primary"
                size="sm"
                data-testid="dashboard-export-menu-trigger"
                aria-expanded={exportMenuOpen}
                aria-haspopup="menu"
                onClick={() => {
                  setCustomizeMenuOpen(false);
                  setExportMenuOpen((prev) => !prev);
                }}
                disabled={!hasAnalyticsData || isExportingXlsx || isExportingCsv}
                className="h-9 px-3"
              >
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {isExportingXlsx || isExportingCsv
                    ? "Đang tạo tệp..."
                    : "Xuất báo cáo"}
                </span>
                <ChevronDown className="h-3.5 w-3.5 opacity-80" aria-hidden="true" />
              </Button>

              {exportMenuOpen ? (
                <div
                  role="menu"
                  aria-label="Chọn loại báo cáo để xuất"
                  className="absolute right-0 top-full z-40 mt-1.5 w-72 max-w-[90vw] rounded-xl border border-border bg-surface p-1.5 shadow-lg"
                >
                  <button
                    type="button"
                    role="menuitem"
                    data-testid="dashboard-export-executive-xlsx"
                    onClick={() => {
                      setExportMenuOpen(false);
                      onOpenExecutiveExport();
                    }}
                    className="flex w-full cursor-pointer items-start gap-2.5 rounded-lg bg-primary-soft/50 px-2.5 py-2 text-left transition-colors hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <FileSpreadsheet
                      className="mt-0.5 h-4 w-4 shrink-0 text-primary"
                      aria-hidden="true"
                    />
                    <span className="min-w-0">
                      <span className="block text-xs font-semibold text-navy-900">
                        Báo cáo tổng quan Excel (.xlsx)
                      </span>
                      <span className="mt-0.5 block text-[11px] leading-snug text-text-secondary">
                        Sổ tính quản trị nhiều trang kèm biểu đồ, KPI, sản phẩm, nhóm hàng và tồn kho.
                      </span>
                    </span>
                  </button>

                  <div className="my-1.5 border-t border-border/80" />
                  <p className="px-2.5 pb-1 text-[10px] font-semibold uppercase tracking-wider text-text-muted">
                    Dữ liệu chi tiết để lọc tiếp
                  </p>

                  <button
                    type="button"
                    role="menuitem"
                    data-testid="dashboard-d14-export-xlsx"
                    onClick={() => {
                      setExportMenuOpen(false);
                      onExportReport("xlsx");
                    }}
                    className="flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <FileSpreadsheet
                      className="h-3.5 w-3.5 text-secondary"
                      aria-hidden="true"
                    />
                    <span>Bảng doanh thu chi tiết (.xlsx)</span>
                  </button>

                  <button
                    type="button"
                    role="menuitem"
                    data-testid="dashboard-d14-export-csv"
                    onClick={() => {
                      setExportMenuOpen(false);
                      onExportReport("csv");
                    }}
                    className="flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <Download className="h-3.5 w-3.5 text-text-secondary" aria-hidden="true" />
                    <span>Dữ liệu chi tiết dạng CSV (.csv)</span>
                  </button>

                  <div className="my-1 border-t border-border/80" />
                  <Link
                    href={reportsHref}
                    prefetch={false}
                    role="menuitem"
                    data-testid="dashboard-d14-open-reports"
                    onClick={() => setExportMenuOpen(false)}
                    className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-medium text-primary transition-colors hover:bg-primary-soft/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Mở trung tâm Báo cáo</span>
                  </Link>
                </div>
              ) : null}
            </div>
          ) : null}

          {canViewAnalytics ? (
            <Link
              href={advisorHref}
              prefetch={false}
              data-testid="dashboard-open-advisor-link"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-secondary/35 bg-secondary-soft/45 px-3 text-xs font-semibold text-secondary transition-colors hover:bg-secondary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <Compass className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>Cố vấn kinh doanh</span>
            </Link>
          ) : null}

          {/* Secondary Tools / Customize Menu */}
          <div ref={customizeMenuRef} className="relative" data-testid="dashboard-d15-bar">
            <Button
              type="button"
              variant={inlineCustomize || isDirtyCustomization ? "primary" : "ghost"}
              size="sm"
              data-testid="dashboard-customize-menu-trigger"
              aria-expanded={customizeMenuOpen}
              aria-haspopup="menu"
              aria-label="Tùy chỉnh bố cục và công cụ bổ sung"
              onClick={() => {
                setExportMenuOpen(false);
                setCustomizeMenuOpen((prev) => !prev);
              }}
              className="h-9 border border-border/80 px-2.5 text-text-secondary hover:text-on-surface"
            >
              <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="hidden sm:inline">Tùy chỉnh</span>
              {isDirtyCustomization ? (
                <span
                  className="h-1.5 w-1.5 rounded-full bg-tertiary"
                  aria-label="Có thay đổi bố cục chưa lưu"
                />
              ) : null}
              <ChevronDown className="h-3 w-3 opacity-75" aria-hidden="true" />
            </Button>

            {customizeMenuOpen ? (
              <div
                role="dialog"
                aria-label="Tùy chỉnh bố cục và công cụ phân tích"
                className="absolute right-0 top-full z-40 mt-1.5 w-72 max-w-[90vw] rounded-xl border border-border bg-surface p-3 shadow-lg"
              >
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <label
                      htmlFor="dashboard-layout-select"
                      className="text-xs font-semibold text-on-surface"
                    >
                      Bố cục hiển thị
                    </label>
                    <div className="flex items-center gap-1">
                      <Badge variant="neutral">
                        {formatNumberVi(visibleWidgetCount)}/
                        {formatNumberVi(totalWidgetCount)} khối
                      </Badge>
                      {activeSavedLayout ? (
                        <Badge variant="teal">
                          v{activeSavedLayout.current_version}
                        </Badge>
                      ) : null}
                    </div>
                  </div>

                  <select
                    id="dashboard-layout-select"
                    data-testid="dashboard-layout-selector"
                    value={activeLayoutCode}
                    disabled={builderBusy}
                    onChange={(event) => {
                      onSelectLayoutCode(event.target.value);
                      setCustomizeMenuOpen(false);
                    }}
                    className="h-8.5 w-full rounded-lg border border-border bg-surface px-2 text-xs font-medium text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <optgroup label="Mẫu chuẩn theo vai trò">
                      {(workspace?.role_presets && workspace.role_presets.length > 0
                        ? workspace.role_presets
                        : [
                            {
                              preset_code: "preset_executive_default",
                              preset_name: "Bố cục Điều hành chuẩn",
                            },
                          ]
                      ).map((preset) => (
                        <option key={preset.preset_code} value={preset.preset_code}>
                          {preset.preset_name}
                        </option>
                      ))}
                    </optgroup>
                    {workspace && workspace.saved_layouts.length > 0 ? (
                      <optgroup label="Bố cục đã lưu & Chia sẻ">
                        {workspace.saved_layouts.map((saved) => (
                          <option key={saved.layout_id} value={saved.layout_id}>
                            {saved.layout_name} (v{saved.current_version})
                          </option>
                        ))}
                      </optgroup>
                    ) : null}
                  </select>
                </div>

                <div className="mt-2.5 space-y-1 border-t border-border pt-2">
                  <button
                    type="button"
                    data-testid="dashboard-inline-customize-btn"
                    onClick={() => {
                      onToggleInlineCustomize();
                      setCustomizeMenuOpen(false);
                    }}
                    className={cn(
                      "flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      inlineCustomize
                        ? "bg-primary-soft text-primary"
                        : "text-on-surface hover:bg-neutral",
                    )}
                  >
                    <GripVertical className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    <span>
                      {inlineCustomize
                        ? "Đóng sắp xếp trên trang"
                        : "Sắp xếp kéo-thả trên trang"}
                    </span>
                  </button>

                  <button
                    type="button"
                    data-testid="dashboard-open-builder-btn"
                    onClick={() => {
                      onOpenBuilder("widgets");
                      setCustomizeMenuOpen(false);
                    }}
                    className="flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <LayoutGrid className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    <span>Tùy chỉnh khối &amp; Mẫu lưu</span>
                  </button>

                  <button
                    type="button"
                    data-testid="dashboard-open-snapshots-btn"
                    onClick={() => {
                      onOpenBuilder("snapshots");
                      setCustomizeMenuOpen(false);
                    }}
                    className="flex w-full cursor-pointer items-center justify-between gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <span className="inline-flex items-center gap-2">
                      <Camera className="h-3.5 w-3.5 text-secondary" aria-hidden="true" />
                      <span>Bản chụp chia sẻ</span>
                    </span>
                    {workspace && workspace.snapshots.length > 0 ? (
                      <Badge variant="neutral">
                        {formatNumberVi(workspace.snapshots.length)}
                      </Badge>
                    ) : null}
                  </button>

                  <button
                    type="button"
                    data-testid="dashboard-reset-default-btn"
                    disabled={builderBusy}
                    onClick={() => {
                      onResetDefaultDashboard();
                      setCustomizeMenuOpen(false);
                    }}
                    className="flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-text-secondary transition-colors hover:bg-neutral hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-50"
                  >
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Khôi phục bố cục mặc định</span>
                  </button>
                </div>

                <div className="mt-2 space-y-1 border-t border-border pt-2">
                  <p className="px-2.5 text-[10px] font-semibold uppercase tracking-wider text-text-muted">
                    Công cụ bổ sung
                  </p>
                  {canViewAnalytics ? (
                    <button
                      type="button"
                      onClick={() => {
                        onOpenDefinitions();
                        setCustomizeMenuOpen(false);
                      }}
                      className="flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-xs font-medium text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <BookOpen className="h-3.5 w-3.5 text-text-secondary" aria-hidden="true" />
                      <span>Định nghĩa chỉ số</span>
                    </button>
                  ) : null}
                  {canViewScenarios ? (
                    <Link
                      href={scenariosHref}
                      prefetch={false}
                      data-testid="dashboard-open-scenarios-btn"
                      onClick={() => setCustomizeMenuOpen(false)}
                      className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-medium text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <SlidersHorizontal className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                      <span>Mô phỏng phương án</span>
                    </Link>
                  ) : null}
                  {canUseAssistant ? (
                    <Link
                      href={assistantHref}
                      prefetch={false}
                      data-testid="dashboard-ask-assistant-btn"
                      onClick={() => setCustomizeMenuOpen(false)}
                      className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-semibold text-primary transition-colors hover:bg-primary-soft/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Mở trang Trợ lý phân tích</span>
                    </Link>
                  ) : null}
                </div>
              </div>
            ) : null}
          </div>
        </div>
      </div>

      {/* ZONE B: Disciplined Filter Bar (Draft separated from Applied) */}
      {canViewAnalytics ? (
        <div className="px-4 py-2.5">
          {/* Mobile (< md) Filter Drawer Trigger Row */}
          <div className="flex items-center justify-between gap-2 md:hidden">
            <button
              type="button"
              data-testid="dashboard-mobile-filter-toggle"
              aria-expanded={mobileFiltersOpen}
              onClick={() => setMobileFiltersOpen(true)}
              className={cn(
                "inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-lg border px-3 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeFilterCount > 0 || isDraftDirty
                  ? "border-primary/45 bg-primary-soft/60 text-primary"
                  : "border-border bg-neutral/70 text-on-surface hover:bg-surface-subtle",
              )}
            >
              <Filter className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Bộ lọc</span>
              {activeFilterCount > 0 ? (
                <span className="inline-flex h-4.5 min-w-4.5 items-center justify-center rounded-full bg-primary px-1 text-[10px] font-bold text-white tabular-nums">
                  {activeFilterCount}
                </span>
              ) : null}
            </button>
            <span className="truncate text-[11px] text-text-secondary tabular-nums">
              {draftDateLabel}
            </span>
          </div>

          {/* Desktop (md+) Primary Filter Form */}
          <form
            onSubmit={(event) => {
              setDateMenuOpen(false);
              setMoreFiltersOpen(false);
              onApplyForm(event);
            }}
            aria-label="Bộ lọc dữ liệu tổng quan"
            className="hidden space-y-2.5 md:block"
          >
            <div className="flex flex-wrap items-end gap-2.5">
              {/* 1. Kỳ dữ liệu */}
              <div ref={dateMenuRef} className="relative flex flex-col gap-1">
                <span className="text-[11px] font-medium text-text-secondary">
                  Kỳ dữ liệu
                </span>
                <button
                  type="button"
                  data-testid="dashboard-date-range-trigger"
                  aria-expanded={dateMenuOpen}
                  onClick={() => {
                    setMoreFiltersOpen(false);
                    setDateMenuOpen((prev) => !prev);
                  }}
                  className={cn(
                    "inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-lg border px-3 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    draftFilters.startDate || draftFilters.endDate
                      ? "border-primary/45 bg-primary-soft/45 text-primary"
                      : "border-border bg-surface text-on-surface hover:bg-neutral",
                  )}
                >
                  <CalendarRange
                    className="h-3.5 w-3.5 shrink-0 text-primary"
                    aria-hidden="true"
                  />
                  <span className="max-w-[210px] truncate tabular-nums">
                    {draftDateLabel}
                  </span>
                  <ChevronDown
                    className="h-3.5 w-3.5 shrink-0 text-text-muted"
                    aria-hidden="true"
                  />
                </button>

                {dateMenuOpen ? (
                  <div
                    role="dialog"
                    aria-label="Chọn kỳ dữ liệu tổng quan"
                    className="absolute left-0 top-full z-40 mt-1.5 w-[340px] max-w-[92vw] rounded-xl border border-border bg-surface p-3.5 shadow-lg"
                  >
                    {renderDatePresetButtons()}
                    <div className="mt-3 flex items-center justify-end gap-2 border-t border-border pt-2.5">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => setDateMenuOpen(false)}
                      >
                        Đóng
                      </Button>
                      <Button
                        type="submit"
                        variant="primary"
                        size="sm"
                        disabled={Boolean(draftDateValidationError) || isRefreshing}
                      >
                        Áp dụng
                      </Button>
                    </div>
                  </div>
                ) : null}
              </div>

              {/* 2. Chi nhánh (Draft only — commits on Apply) */}
              {canViewOrg && orgLocations.length > 0 ? (
                <div className="flex flex-col gap-1">
                  <label
                    htmlFor="dashboard-location-filter"
                    className="text-[11px] font-medium text-text-secondary"
                  >
                    Chi nhánh
                  </label>
                  <select
                    id="dashboard-location-filter"
                    aria-label="Chi nhánh"
                    value={draftFilters.locationId}
                    onChange={(event) => {
                      const val = event.target.value;
                      onDraftChange((prev) => ({ ...prev, locationId: val }));
                    }}
                    className={cn(
                      "h-9 min-w-[160px] max-w-[200px] rounded-lg border px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      draftFilters.locationId
                        ? "border-primary/45 bg-primary-soft/40 font-medium text-primary"
                        : "border-border bg-surface",
                    )}
                  >
                    <option value="">Tất cả chi nhánh</option>
                    {orgLocations.map((loc) => (
                      <option key={loc.location_id} value={loc.location_id}>
                        {loc.location_name}
                      </option>
                    ))}
                  </select>
                </div>
              ) : null}

              {/* 3. Đối chiếu (Draft only — commits on Apply) */}
              <div className="flex flex-col gap-1">
                <label
                  htmlFor="dashboard-compare-filter"
                  className="text-[11px] font-medium text-text-secondary"
                >
                  Đối chiếu
                </label>
                <select
                  id="dashboard-compare-filter"
                  aria-label="Đối chiếu kỳ"
                  value={draftFilters.compareMode}
                  onChange={(event) => {
                    const val = event.target.value as MetricCompareMode;
                    onDraftChange((prev) => ({ ...prev, compareMode: val }));
                  }}
                  className={cn(
                    "h-9 min-w-[155px] rounded-lg border px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    draftFilters.compareMode !== "none"
                      ? "border-primary/45 bg-primary-soft/40 font-medium text-primary"
                      : "border-border bg-surface",
                  )}
                >
                  <option value="none">{COMPARE_LABELS.none}</option>
                  <option value="previous_period">
                    {COMPARE_LABELS.previous_period}
                  </option>
                  <option value="same_period_last_year">
                    {COMPARE_LABELS.same_period_last_year}
                  </option>
                </select>
              </div>

              {/* 4. Bộ lọc khác Popover (Category, Product w/ debounced search, Channel, Grain) */}
              <div ref={moreFiltersRef} className="relative flex flex-col gap-1">
                <span className="text-[11px] font-medium text-text-secondary">
                  Mở rộng
                </span>
                <button
                  type="button"
                  data-testid="dashboard-more-filters-trigger"
                  aria-expanded={moreFiltersOpen}
                  onClick={() => {
                    setDateMenuOpen(false);
                    setMoreFiltersOpen((prev) => !prev);
                  }}
                  className={cn(
                    "inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-lg border px-3 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    moreFiltersOpen ||
                      secondaryFilterCount > 0 ||
                      draftSecondaryCount > 0
                      ? "border-primary/45 bg-primary-soft/45 text-primary"
                      : "border-border bg-surface text-on-surface hover:bg-neutral",
                  )}
                >
                  <Filter className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span className="whitespace-nowrap">Bộ lọc khác</span>
                  {draftSecondaryCount > 0 ? (
                    <span className="inline-flex h-4.5 min-w-4.5 items-center justify-center rounded-full bg-primary px-1 text-[10px] font-bold text-white tabular-nums">
                      {draftSecondaryCount}
                    </span>
                  ) : null}
                  <ChevronDown
                    className={cn(
                      "h-3.5 w-3.5 shrink-0 transition-transform duration-150",
                      moreFiltersOpen && "rotate-180",
                    )}
                    aria-hidden="true"
                  />
                </button>

                {moreFiltersOpen ? (
                  <div
                    role="dialog"
                    aria-label="Bộ lọc khác theo nhóm hàng, sản phẩm, kênh bán và độ chi tiết"
                    className="absolute left-0 top-full z-40 mt-1.5 w-[330px] max-w-[92vw] space-y-3 rounded-xl border border-border bg-surface p-3.5 shadow-lg"
                  >
                    <p className="text-xs font-semibold text-on-surface">
                      Bộ lọc nâng cao
                    </p>

                    <div className="space-y-2.5">
                      <div className="space-y-1">
                        <label
                          htmlFor="dashboard-category-filter"
                          className="block text-[11px] font-medium text-text-secondary"
                        >
                          Nhóm hàng
                        </label>
                        <select
                          id="dashboard-category-filter"
                          aria-label="Nhóm hàng"
                          value={draftFilters.category}
                          onChange={(event) =>
                            handleCategoryDraftChange(event.target.value)
                          }
                          disabled={!hasAnalyticsData}
                          className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                        >
                          <option value="">Tất cả nhóm hàng</option>
                          {availableCategories.map((categoryName) => (
                            <option key={categoryName} value={categoryName}>
                              {categoryName}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div className="space-y-1">
                        <label
                          htmlFor="dashboard-product-search"
                          className="block text-[11px] font-medium text-text-secondary"
                        >
                          Sản phẩm
                        </label>
                        <div className="relative">
                          <Search
                            className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-text-muted"
                            aria-hidden="true"
                          />
                          <input
                            id="dashboard-product-search"
                            type="search"
                            value={productSearchRaw}
                            onChange={(event) =>
                              setProductSearchRaw(event.target.value)
                            }
                            placeholder="Tìm nhanh theo mã hoặc tên sản phẩm..."
                            className="h-8.5 w-full rounded-lg border border-border bg-neutral/60 pl-8 pr-2.5 text-xs text-on-surface placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          />
                        </div>
                        <select
                          id="dashboard-product-filter"
                          aria-label="Chọn sản phẩm"
                          value={draftFilters.productId}
                          onChange={(event) =>
                            onDraftChange((prev) => ({
                              ...prev,
                              productId: event.target.value,
                            }))
                          }
                          disabled={!hasAnalyticsData}
                          className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                        >
                          <option value="">
                            Tất cả sản phẩm ({filteredProductOptions.length})
                          </option>
                          {filteredProductOptions.map((opt) => (
                            <option key={opt.id} value={opt.id}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </div>

                      {availableChannels.length > 0 ? (
                        <div className="space-y-1">
                          <label
                            htmlFor="dashboard-channel-filter"
                            className="block text-[11px] font-medium text-text-secondary"
                          >
                            Kênh bán
                          </label>
                          <select
                            id="dashboard-channel-filter"
                            aria-label="Kênh bán"
                            value={draftFilters.channel}
                            onChange={(event) =>
                              onDraftChange((prev) => ({
                                ...prev,
                                channel: event.target.value,
                              }))
                            }
                            disabled={!hasAnalyticsData}
                            className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                          >
                            <option value="">Tất cả kênh bán</option>
                            {availableChannels.map((chan) => (
                              <option key={chan} value={chan}>
                                {chan}
                              </option>
                            ))}
                          </select>
                        </div>
                      ) : null}

                      <div className="space-y-1">
                        <label
                          htmlFor="dashboard-grain-filter"
                          className="block text-[11px] font-medium text-text-secondary"
                        >
                          Độ chi tiết thời gian
                        </label>
                        <select
                          id="dashboard-grain-filter"
                          aria-label="Độ chi tiết thời gian"
                          value={draftFilters.grain}
                          onChange={(event) =>
                            onDraftChange((prev) => ({
                              ...prev,
                              grain: event.target.value as MetricGrain,
                            }))
                          }
                          className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          <option value="day">{GRAIN_LABELS.day}</option>
                          <option value="week">{GRAIN_LABELS.week}</option>
                          <option value="month">{GRAIN_LABELS.month}</option>
                        </select>
                      </div>
                    </div>

                    <div className="flex items-center justify-end gap-2 border-t border-border pt-2.5">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        onClick={() => setMoreFiltersOpen(false)}
                      >
                        Đóng
                      </Button>
                      <Button
                        type="submit"
                        variant="primary"
                        size="sm"
                        disabled={Boolean(draftDateValidationError) || isRefreshing}
                      >
                        Áp dụng
                      </Button>
                    </div>
                  </div>
                ) : null}
              </div>

              {/* 5. Consistent Apply & Reset on Primary Bar */}
              <div className="ml-auto flex items-center gap-2 pt-4">
                <Button
                  type="submit"
                  variant={isDraftDirty ? "primary" : "outline"}
                  size="sm"
                  data-testid="dashboard-apply-filters-btn"
                  disabled={Boolean(draftDateValidationError) || isRefreshing}
                  className="h-9 px-3.5"
                >
                  <span>Áp dụng</span>
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  data-testid="dashboard-reset-filters-btn"
                  onClick={() => {
                    setDateMenuOpen(false);
                    setMoreFiltersOpen(false);
                    setProductSearchRaw("");
                    onResetFilters();
                  }}
                  disabled={isRefreshing}
                  className="h-9 px-2.5 text-text-secondary hover:text-on-surface"
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Đặt lại</span>
                </Button>
              </div>
            </div>
          </form>

          {/* Draft != Applied Notice Banner */}
          {isDraftDirty ? (
            <div
              role="status"
              data-testid="dashboard-filter-dirty-notice"
              className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warning-border bg-warning-bg/70 px-3 py-1.5 text-xs text-warning-text"
            >
              <span className="inline-flex items-center gap-1.5 font-medium">
                <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>
                  Bộ lọc đang chỉnh khác với số liệu đang hiển thị — bấm{" "}
                  <strong>Áp dụng</strong> để cập nhật kết quả.
                </span>
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={handleUndoDraft}
                  className="cursor-pointer rounded px-2 py-0.5 text-[11px] font-semibold underline hover:no-underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  Hoàn tác nháp
                </button>
                <button
                  type="button"
                  disabled={Boolean(draftDateValidationError) || isRefreshing}
                  onClick={() => onCommitFilters(draftFilters)}
                  className="cursor-pointer rounded-md bg-navy-900 px-2.5 py-0.5 text-[11px] font-semibold text-white hover:bg-navy-800 disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  Áp dụng ngay
                </button>
              </div>
            </div>
          ) : null}

          {/* Applied Filter Chips Strip */}
          {activeFilterCount > 0 ? (
            <div
              data-testid="dashboard-active-filter-chips"
              className="mt-2.5 flex flex-wrap items-center gap-1.5 border-t border-border/75 pt-2 text-xs"
            >
              <span className="text-[11px] font-medium text-text-muted">
                Đang áp dụng:
              </span>
              {appliedFilters.startDate || appliedFilters.endDate ? (
                <button
                  type="button"
                  data-testid="dashboard-chip-date"
                  onClick={() =>
                    handleRemoveAppliedChip({ startDate: "", endDate: "" })
                  }
                  className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-primary-soft px-2.5 py-0.5 text-[11px] font-medium text-primary hover:bg-primary/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <span className="tabular-nums">
                    Kỳ:{" "}
                    {appliedFilters.startDate
                      ? formatDateVi(appliedFilters.startDate)
                      : "..."}{" "}
                    –{" "}
                    {appliedFilters.endDate
                      ? formatDateVi(appliedFilters.endDate)
                      : "..."}
                  </span>
                  <X className="h-3 w-3" aria-hidden="true" />
                </button>
              ) : null}
              {appliedFilters.locationId ? (
                <button
                  type="button"
                  data-testid="dashboard-chip-location"
                  onClick={() => handleRemoveAppliedChip({ locationId: "" })}
                  className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-primary-soft px-2.5 py-0.5 text-[11px] font-medium text-primary hover:bg-primary/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <span>Chi nhánh: {appliedLocationName}</span>
                  <X className="h-3 w-3" aria-hidden="true" />
                </button>
              ) : null}
              {appliedFilters.compareMode !== "none" ? (
                <button
                  type="button"
                  data-testid="dashboard-chip-compare"
                  onClick={() =>
                    handleRemoveAppliedChip({ compareMode: "none" })
                  }
                  className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-secondary-soft px-2.5 py-0.5 text-[11px] font-medium text-secondary hover:bg-secondary/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <span>
                    Đối chiếu: {COMPARE_LABELS[appliedFilters.compareMode]}
                  </span>
                  <X className="h-3 w-3" aria-hidden="true" />
                </button>
              ) : null}
              {appliedFilters.category ? (
                <button
                  type="button"
                  data-testid="dashboard-chip-category"
                  onClick={() => handleRemoveAppliedChip({ category: "" })}
                  className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-primary-soft px-2.5 py-0.5 text-[11px] font-medium text-primary hover:bg-primary/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <span>Nhóm hàng: {appliedFilters.category}</span>
                  <X className="h-3 w-3" aria-hidden="true" />
                </button>
              ) : null}
              {appliedFilters.productId ? (
                <button
                  type="button"
                  data-testid="dashboard-chip-product"
                  onClick={() => handleRemoveAppliedChip({ productId: "" })}
                  className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-primary-soft px-2.5 py-0.5 text-[11px] font-medium text-primary hover:bg-primary/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <span>Sản phẩm: {selectedProductLabel}</span>
                  <X className="h-3 w-3" aria-hidden="true" />
                </button>
              ) : null}
              {appliedFilters.channel ? (
                <button
                  type="button"
                  data-testid="dashboard-chip-channel"
                  onClick={() => handleRemoveAppliedChip({ channel: "" })}
                  className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-primary-soft px-2.5 py-0.5 text-[11px] font-medium text-primary hover:bg-primary/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <span>Kênh: {appliedFilters.channel}</span>
                  <X className="h-3 w-3" aria-hidden="true" />
                </button>
              ) : null}
              {appliedFilters.grain !== "day" ? (
                <button
                  type="button"
                  data-testid="dashboard-chip-grain"
                  onClick={() => handleRemoveAppliedChip({ grain: "day" })}
                  className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-secondary-soft px-2.5 py-0.5 text-[11px] font-medium text-secondary hover:bg-secondary/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <span>{GRAIN_LABELS[appliedFilters.grain]}</span>
                  <X className="h-3 w-3" aria-hidden="true" />
                </button>
              ) : null}

              <button
                type="button"
                onClick={onResetFilters}
                className="ml-auto inline-flex cursor-pointer items-center gap-1 rounded-md px-2 py-0.5 text-[11px] font-semibold text-text-secondary hover:bg-neutral hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <RotateCcw className="h-3 w-3" aria-hidden="true" />
                <span>Xóa tất cả lọc</span>
              </button>
            </div>
          ) : null}

          {effectiveValidationError ? (
            <div
              role="alert"
              className="mt-2 rounded-lg border border-warning-border bg-warning-bg px-3 py-1.5 text-xs font-medium text-warning-text"
            >
              {effectiveValidationError}
            </div>
          ) : null}
        </div>
      ) : null}

      {/* Mobile Filter Slide-Over Panel (< md) */}
      {mobileFiltersOpen && canViewAnalytics ? (
        <div
          className="fixed inset-0 z-50 flex justify-end bg-navy-900/45 md:hidden"
          role="presentation"
          onClick={(event) => {
            if (event.target === event.currentTarget) {
              setMobileFiltersOpen(false);
            }
          }}
        >
          <div
            role="dialog"
            aria-modal="true"
            aria-label="Bộ lọc dữ liệu tổng quan"
            data-testid="dashboard-mobile-filter-drawer"
            className="flex h-full w-full max-w-sm flex-col bg-surface shadow-2xl"
          >
            <div className="flex items-center justify-between border-b border-border px-4 py-3">
              <h2 className="text-sm font-semibold text-navy-900">
                Bộ lọc tổng quan
              </h2>
              <button
                type="button"
                aria-label="Đóng bộ lọc"
                onClick={() => setMobileFiltersOpen(false)}
                className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg text-text-secondary hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>

            <form
              onSubmit={(event) => {
                setMobileFiltersOpen(false);
                onApplyForm(event);
              }}
              className="flex min-h-0 flex-1 flex-col"
            >
              <div className="flex-1 space-y-4 overflow-y-auto px-4 py-3.5">
                {renderDatePresetButtons()}

                {canViewOrg && orgLocations.length > 0 ? (
                  <div className="space-y-1 border-t border-border pt-3">
                    <label
                      htmlFor="mobile-dashboard-location"
                      className="block text-[11px] font-medium text-text-secondary"
                    >
                      Chi nhánh
                    </label>
                    <select
                      id="mobile-dashboard-location"
                      value={draftFilters.locationId}
                      onChange={(event) =>
                        onDraftChange((prev) => ({
                          ...prev,
                          locationId: event.target.value,
                        }))
                      }
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                    >
                      <option value="">Tất cả chi nhánh</option>
                      {orgLocations.map((loc) => (
                        <option key={loc.location_id} value={loc.location_id}>
                          {loc.location_name}
                        </option>
                      ))}
                    </select>
                  </div>
                ) : null}

                <div className="space-y-1">
                  <label
                    htmlFor="mobile-dashboard-compare"
                    className="block text-[11px] font-medium text-text-secondary"
                  >
                    Đối chiếu kỳ
                  </label>
                  <select
                    id="mobile-dashboard-compare"
                    value={draftFilters.compareMode}
                    onChange={(event) =>
                      onDraftChange((prev) => ({
                        ...prev,
                        compareMode: event.target.value as MetricCompareMode,
                      }))
                    }
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                  >
                    <option value="none">{COMPARE_LABELS.none}</option>
                    <option value="previous_period">
                      {COMPARE_LABELS.previous_period}
                    </option>
                    <option value="same_period_last_year">
                      {COMPARE_LABELS.same_period_last_year}
                    </option>
                  </select>
                </div>

                <div className="space-y-1">
                  <label
                    htmlFor="mobile-dashboard-category"
                    className="block text-[11px] font-medium text-text-secondary"
                  >
                    Nhóm hàng
                  </label>
                  <select
                    id="mobile-dashboard-category"
                    value={draftFilters.category}
                    onChange={(event) =>
                      handleCategoryDraftChange(event.target.value)
                    }
                    disabled={!hasAnalyticsData}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface disabled:opacity-60"
                  >
                    <option value="">Tất cả nhóm hàng</option>
                    {availableCategories.map((cat) => (
                      <option key={cat} value={cat}>
                        {cat}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="space-y-1">
                  <label
                    htmlFor="mobile-dashboard-product"
                    className="block text-[11px] font-medium text-text-secondary"
                  >
                    Sản phẩm
                  </label>
                  <input
                    type="search"
                    value={productSearchRaw}
                    onChange={(event) => setProductSearchRaw(event.target.value)}
                    placeholder="Tìm theo mã hoặc tên..."
                    className="h-8.5 w-full rounded-lg border border-border bg-neutral/60 px-2.5 text-xs text-on-surface"
                  />
                  <select
                    id="mobile-dashboard-product"
                    value={draftFilters.productId}
                    onChange={(event) =>
                      onDraftChange((prev) => ({
                        ...prev,
                        productId: event.target.value,
                      }))
                    }
                    disabled={!hasAnalyticsData}
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface disabled:opacity-60"
                  >
                    <option value="">
                      Tất cả sản phẩm ({filteredProductOptions.length})
                    </option>
                    {filteredProductOptions.map((opt) => (
                      <option key={opt.id} value={opt.id}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>

                {availableChannels.length > 0 ? (
                  <div className="space-y-1">
                    <label
                      htmlFor="mobile-dashboard-channel"
                      className="block text-[11px] font-medium text-text-secondary"
                    >
                      Kênh bán
                    </label>
                    <select
                      id="mobile-dashboard-channel"
                      value={draftFilters.channel}
                      onChange={(event) =>
                        onDraftChange((prev) => ({
                          ...prev,
                          channel: event.target.value,
                        }))
                      }
                      disabled={!hasAnalyticsData}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface disabled:opacity-60"
                    >
                      <option value="">Tất cả kênh bán</option>
                      {availableChannels.map((ch) => (
                        <option key={ch} value={ch}>
                          {ch}
                        </option>
                      ))}
                    </select>
                  </div>
                ) : null}

                <div className="space-y-1">
                  <label
                    htmlFor="mobile-dashboard-grain"
                    className="block text-[11px] font-medium text-text-secondary"
                  >
                    Độ chi tiết thời gian
                  </label>
                  <select
                    id="mobile-dashboard-grain"
                    value={draftFilters.grain}
                    onChange={(event) =>
                      onDraftChange((prev) => ({
                        ...prev,
                        grain: event.target.value as MetricGrain,
                      }))
                    }
                    className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface"
                  >
                    <option value="day">{GRAIN_LABELS.day}</option>
                    <option value="week">{GRAIN_LABELS.week}</option>
                    <option value="month">{GRAIN_LABELS.month}</option>
                  </select>
                </div>
              </div>

              <div className="flex items-center justify-between gap-2 border-t border-border bg-surface px-4 py-3">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    setMobileFiltersOpen(false);
                    setProductSearchRaw("");
                    onResetFilters();
                  }}
                  className="h-9"
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Đặt lại</span>
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  disabled={Boolean(draftDateValidationError) || isRefreshing}
                  className="h-9 flex-1"
                >
                  <span>Áp dụng bộ lọc</span>
                </Button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  );
}
