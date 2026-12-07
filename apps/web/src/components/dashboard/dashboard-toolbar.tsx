"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  BookOpen,
  CalendarRange,
  Camera,
  ChevronDown,
  Download,
  FileSpreadsheet,
  Filter,
  GripVertical,
  LayoutGrid,
  RefreshCw,
  RotateCcw,
  SlidersHorizontal,
  Sparkles,
  X,
} from "lucide-react";
import {
  computePresetDateRange,
  countSecondaryDashboardFilters,
  type DashboardFilterState,
} from "@/components/dashboard/dashboard-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type {
  DashboardLayoutItem,
  DashboardWorkspaceResponse,
} from "@/types/dashboard-builder";
import type { MetricCompareMode, MetricGrain } from "@/types/metrics";
import type { OrgLocationItem } from "@/types/organization";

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

export interface DashboardToolbarProps {
  canViewAnalytics: boolean;
  canViewOrg: boolean;
  canViewScenarios: boolean;
  canUseAssistant: boolean;
  hasAnalyticsData: boolean;
  currency: string;
  availableMinDate?: string;
  availableMaxDate?: string;
  availableCategories: readonly string[];
  availableChannels: readonly string[];
  productOptions: ReadonlyArray<{ id: string; label: string }>;
  orgLocations: readonly OrgLocationItem[];
  appliedFilters: DashboardFilterState;
  draftFilters: DashboardFilterState;
  onDraftChange: (updater: (prev: DashboardFilterState) => DashboardFilterState) => void;
  onApplyForm: (event: React.FormEvent<HTMLFormElement>) => void;
  onCommitFilters: (next: DashboardFilterState) => void;
  onResetFilters: () => void;
  validationWarning: string;
  isRefreshing: boolean;
  onRefreshAll: () => void;
  isExportingXlsx: boolean;
  isExportingCsv: boolean;
  onExportReport: (format: "xlsx" | "csv") => void;
  reportsHref: string;
  assistantHref: string;
  scenariosHref: string;
  onOpenDefinitions: () => void;
  // D15 personalization controls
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
  hasAnalyticsData,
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
  onExportReport,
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

  const dateMenuRef = useRef<HTMLDivElement | null>(null);
  const moreFiltersRef = useRef<HTMLDivElement | null>(null);
  const exportMenuRef = useRef<HTMLDivElement | null>(null);
  const customizeMenuRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!dateMenuOpen && !moreFiltersOpen && !exportMenuOpen && !customizeMenuOpen) {
      return;
    }
    const handlePointerDown = (event: MouseEvent) => {
      const target = event.target as Node | null;
      if (dateMenuOpen && dateMenuRef.current && target && !dateMenuRef.current.contains(target)) {
        setDateMenuOpen(false);
      }
      if (moreFiltersOpen && moreFiltersRef.current && target && !moreFiltersRef.current.contains(target)) {
        setMoreFiltersOpen(false);
      }
      if (exportMenuOpen && exportMenuRef.current && target && !exportMenuRef.current.contains(target)) {
        setExportMenuOpen(false);
      }
      if (customizeMenuOpen && customizeMenuRef.current && target && !customizeMenuRef.current.contains(target)) {
        setCustomizeMenuOpen(false);
      }
    };
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setDateMenuOpen(false);
        setMoreFiltersOpen(false);
        setExportMenuOpen(false);
        setCustomizeMenuOpen(false);
      }
    };
    document.addEventListener("mousedown", handlePointerDown);
    document.addEventListener("keydown", handleKeyDown);
    return () => {
      document.removeEventListener("mousedown", handlePointerDown);
      document.removeEventListener("keydown", handleKeyDown);
    };
  }, [customizeMenuOpen, dateMenuOpen, exportMenuOpen, moreFiltersOpen]);

  void currency;

  const secondaryFilterCount = countSecondaryDashboardFilters(appliedFilters);

  const activeFilterCount =
    (appliedFilters.startDate || appliedFilters.endDate ? 1 : 0) +
    (appliedFilters.category ? 1 : 0) +
    (appliedFilters.productId ? 1 : 0) +
    (appliedFilters.channel ? 1 : 0) +
    (appliedFilters.locationId ? 1 : 0) +
    (appliedFilters.grain !== "day" ? 1 : 0) +
    (appliedFilters.compareMode !== "none" ? 1 : 0);

  const hasSecondaryDraftDiff =
    draftFilters.category !== appliedFilters.category ||
    draftFilters.productId !== appliedFilters.productId ||
    draftFilters.channel !== appliedFilters.channel;

  const dateRangeButtonLabel =
    draftFilters.startDate || draftFilters.endDate
      ? `${draftFilters.startDate ? formatDateVi(draftFilters.startDate) : "..."} – ${draftFilters.endDate ? formatDateVi(draftFilters.endDate) : "..."}`
      : availableMinDate && availableMaxDate
        ? `${formatDateVi(availableMinDate)} – ${formatDateVi(availableMaxDate)}`
        : "Toàn bộ kỳ dữ liệu";

  const handleApplyDatePreset = (days: number | "all") => {
    if (days === "all") {
      const next = { ...draftFilters, startDate: "", endDate: "" };
      onDraftChange(() => next);
      onCommitFilters(next);
      setDateMenuOpen(false);
      return;
    }
    const range = computePresetDateRange(availableMaxDate, days, availableMinDate);
    if (!range) {
      return;
    }
    const next = {
      ...draftFilters,
      startDate: range.startDate,
      endDate: range.endDate,
    };
    onDraftChange(() => next);
    onCommitFilters(next);
    setDateMenuOpen(false);
  };

  const selectedLocationName = appliedFilters.locationId
    ? (orgLocations.find((l) => l.location_id === appliedFilters.locationId)
        ?.location_name ?? appliedFilters.locationId)
    : "";

  const selectedProductLabel = appliedFilters.productId
    ? (productOptions.find((p) => p.id === appliedFilters.productId)?.label ??
      appliedFilters.productId)
    : "";

  return (
    <div
      data-testid="dashboard-toolbar-card"
      className="rounded-xl border border-border bg-surface px-3 py-2 shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
    >
      {/* Mobile Compact Header Row (< md) */}
      <div className="flex items-center justify-between gap-2 md:hidden">
        {canViewAnalytics ? (
          <button
            type="button"
            data-testid="dashboard-mobile-filter-toggle"
            aria-expanded={mobileFiltersOpen}
            onClick={() => setMobileFiltersOpen((prev) => !prev)}
            className={cn(
              "inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-lg border px-3 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              mobileFiltersOpen || activeFilterCount > 0
                ? "border-primary/40 bg-primary-soft/60 text-primary"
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
            <ChevronDown
              className={cn(
                "h-3.5 w-3.5 transition-transform duration-150",
                mobileFiltersOpen && "rotate-180",
              )}
              aria-hidden="true"
            />
          </button>
        ) : (
          <span className="text-xs font-medium text-text-secondary">
            Điều khiển tổng quan
          </span>
        )}

        <div className="flex items-center gap-1.5">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onRefreshAll}
            disabled={isRefreshing}
            aria-label="Tải lại dữ liệu tổng quan"
            className="h-9 px-2.5"
          >
            <RefreshCw
              className={cn("h-3.5 w-3.5", isRefreshing && "animate-spin")}
              aria-hidden="true"
            />
          </Button>

          {canViewAnalytics ? (
            <Button
              type="button"
              variant="primary"
              size="sm"
              onClick={() => {
                setCustomizeMenuOpen(false);
                setExportMenuOpen((prev) => !prev);
              }}
              aria-expanded={exportMenuOpen}
              className="h-9 px-2.5"
            >
              <Download className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Xuất</span>
            </Button>
          ) : null}

          <Button
            type="button"
            variant={inlineCustomize ? "primary" : "outline"}
            size="sm"
            onClick={() => {
              setExportMenuOpen(false);
              setCustomizeMenuOpen((prev) => !prev);
            }}
            aria-expanded={customizeMenuOpen}
            aria-label="Tùy chỉnh bố cục và công cụ"
            className="h-9 px-2.5"
          >
            <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
          </Button>
        </div>
      </div>

      {/* Mobile Inline Menus (outside collapsed filter form so always reachable on < md) */}
      {exportMenuOpen ? (
        <div className="mt-2 flex flex-wrap gap-2 border-t border-border pt-2 md:hidden">
          <Button
            type="button"
            variant="primary"
            size="sm"
            onClick={() => {
              setExportMenuOpen(false);
              onExportReport("xlsx");
            }}
            disabled={!hasAnalyticsData || isExportingXlsx || isExportingCsv}
          >
            <FileSpreadsheet className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Xuất Excel</span>
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => {
              setExportMenuOpen(false);
              onExportReport("csv");
            }}
            disabled={!hasAnalyticsData || isExportingXlsx || isExportingCsv}
          >
            <Download className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Xuất CSV</span>
          </Button>
          <Link
            href={reportsHref}
            onClick={() => setExportMenuOpen(false)}
            className="inline-flex h-8 items-center rounded-lg border border-border px-2.5 text-xs font-medium text-primary"
          >
            Mở Báo cáo
          </Link>
        </div>
      ) : null}

      {customizeMenuOpen ? (
        <div className="mt-2 flex flex-wrap gap-2 border-t border-border pt-2 md:hidden">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => {
              onOpenBuilder("widgets");
              setCustomizeMenuOpen(false);
            }}
          >
            <LayoutGrid className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Tùy chỉnh &amp; Mẫu lưu</span>
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => {
              onOpenBuilder("snapshots");
              setCustomizeMenuOpen(false);
            }}
          >
            <Camera className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Bản chụp chia sẻ</span>
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => {
              onToggleInlineCustomize();
              setCustomizeMenuOpen(false);
            }}
          >
            <GripVertical className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{inlineCustomize ? "Đóng sắp xếp" : "Sắp xếp"}</span>
          </Button>
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={builderBusy}
            onClick={() => {
              onResetDefaultDashboard();
              setCustomizeMenuOpen(false);
            }}
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Mặc định</span>
          </Button>
          {canViewAnalytics ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                onOpenDefinitions();
                setCustomizeMenuOpen(false);
              }}
            >
              <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Định nghĩa chỉ số</span>
            </Button>
          ) : null}
          {canViewScenarios ? (
            <Link
              href={scenariosHref}
              onClick={() => setCustomizeMenuOpen(false)}
              className="inline-flex h-8 items-center gap-1 rounded-lg border border-border px-2.5 text-xs font-medium text-on-surface"
            >
              <SlidersHorizontal className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span>Mô phỏng</span>
            </Link>
          ) : null}
          {canUseAssistant ? (
            <Link
              href={assistantHref}
              onClick={() => setCustomizeMenuOpen(false)}
              className="inline-flex h-8 items-center gap-1 rounded-lg border border-primary/35 bg-primary-soft/60 px-2.5 text-xs font-semibold text-primary"
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Hỏi trợ lý</span>
            </Link>
          ) : null}
        </div>
      ) : null}

      {/* Main Executive Filter & Action Bar (1 single row on lg/xl desktop, collapsible on mobile) */}
      <form
        onSubmit={(event) => {
          setDateMenuOpen(false);
          setMoreFiltersOpen(false);
          onApplyForm(event);
        }}
        aria-label="Bộ lọc dữ liệu tổng quan"
        className={cn(
          "flex flex-col gap-2",
          mobileFiltersOpen ? "mt-2.5 border-t border-border pt-2.5 md:mt-0 md:border-t-0 md:pt-0" : "hidden md:flex",
        )}
      >
        <div className="flex flex-wrap items-center justify-between gap-2 lg:flex-nowrap">
          {/* Left: Single-Line Executive Filter Controls */}
          {canViewAnalytics ? (
            <div className="flex min-w-0 flex-1 flex-wrap items-center gap-1.5 lg:flex-nowrap">
              {/* Date Range Popover Button */}
              <div ref={dateMenuRef} className="relative shrink-0">
                <button
                  type="button"
                  data-testid="dashboard-date-range-trigger"
                  aria-expanded={dateMenuOpen}
                  onClick={() => {
                    setMoreFiltersOpen(false);
                    setDateMenuOpen((prev) => !prev);
                  }}
                  className={cn(
                    "inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    draftFilters.startDate || draftFilters.endDate
                      ? "border-primary/45 bg-primary-soft/50 text-primary"
                      : "border-border bg-surface text-on-surface hover:bg-neutral",
                  )}
                >
                  <CalendarRange className="h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                  <span className="tabular-nums whitespace-nowrap">
                    {dateRangeButtonLabel}
                  </span>
                  <ChevronDown className="h-3 w-3 shrink-0 text-text-muted" aria-hidden="true" />
                </button>

                {dateMenuOpen ? (
                  <div
                    role="dialog"
                    aria-label="Chọn khoảng thời gian phân tích"
                    className="absolute left-0 top-full z-40 mt-1.5 w-[290px] max-w-[90vw] rounded-xl border border-border bg-surface p-3 shadow-lg"
                  >
                    <p className="text-xs font-semibold text-on-surface">
                      Khoảng thời gian phân tích
                    </p>
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {(
                        [
                          { label: "Toàn bộ", days: "all" as const },
                          { label: "90 ngày", days: 90 },
                          { label: "30 ngày", days: 30 },
                          { label: "7 ngày", days: 7 },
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
                                  draftFilters.startDate ===
                                    presetRange.startDate &&
                                  draftFilters.endDate === presetRange.endDate,
                              );
                        return (
                          <button
                            key={preset.label}
                            type="button"
                            aria-pressed={isActivePreset}
                            onClick={() => handleApplyDatePreset(preset.days)}
                            className={cn(
                              "cursor-pointer rounded-md border px-2 py-1 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                              isActivePreset
                                ? "border-primary bg-primary-soft text-primary font-semibold"
                                : "border-border bg-neutral text-on-surface hover:border-primary/40 hover:bg-primary-soft/50 hover:text-primary",
                            )}
                          >
                            {preset.label}
                          </button>
                        );
                      })}
                    </div>
                    <div className="mt-3 grid grid-cols-2 gap-2">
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
                          min={availableMinDate}
                          max={availableMaxDate}
                          value={draftFilters.startDate}
                          onChange={(event) =>
                            onDraftChange((prev) => ({
                              ...prev,
                              startDate: event.target.value,
                            }))
                          }
                          className="h-8 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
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
                          min={availableMinDate}
                          max={availableMaxDate}
                          value={draftFilters.endDate}
                          onChange={(event) =>
                            onDraftChange((prev) => ({
                              ...prev,
                              endDate: event.target.value,
                            }))
                          }
                          className="h-8 w-full rounded-lg border border-border bg-surface px-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        />
                      </div>
                    </div>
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
                      >
                        Áp dụng
                      </Button>
                    </div>
                  </div>
                ) : null}
              </div>

              {/* Branch / Org Location (immediate commit on desktop) */}
              {canViewOrg && orgLocations.length > 0 ? (
                <select
                  id="dashboard-location-filter"
                  aria-label="Đơn vị / Chi nhánh"
                  value={draftFilters.locationId}
                  onChange={(event) => {
                    const val = event.target.value;
                    const next = { ...draftFilters, locationId: val };
                    onDraftChange(() => next);
                    onCommitFilters(next);
                  }}
                  className={cn(
                    "h-8 max-w-[152px] rounded-lg border px-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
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
              ) : null}

              {/* Compare Mode (immediate commit on desktop) */}
              <select
                id="dashboard-compare-filter"
                aria-label="Chế độ so sánh kỳ"
                value={draftFilters.compareMode}
                onChange={(event) => {
                  const val = event.target.value as MetricCompareMode;
                  const next = { ...draftFilters, compareMode: val };
                  onDraftChange(() => next);
                  onCommitFilters(next);
                }}
                className={cn(
                  "h-8 max-w-[148px] rounded-lg border px-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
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

              {/* Secondary Filters Popover Button (Desktop md+) */}
              <div ref={moreFiltersRef} className="relative hidden shrink-0 md:block">
                <button
                  type="button"
                  data-testid="dashboard-more-filters-trigger"
                  aria-expanded={moreFiltersOpen}
                  onClick={() => {
                    setDateMenuOpen(false);
                    setMoreFiltersOpen((prev) => !prev);
                  }}
                  className={cn(
                    "inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    moreFiltersOpen || secondaryFilterCount > 0 || hasSecondaryDraftDiff
                      ? "border-primary/45 bg-primary-soft/50 text-primary"
                      : "border-border bg-surface text-on-surface hover:bg-neutral",
                  )}
                >
                  <Filter className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span className="whitespace-nowrap">Bộ lọc thêm</span>
                  {secondaryFilterCount > 0 ? (
                    <span className="inline-flex h-4.5 min-w-4.5 items-center justify-center rounded-full bg-primary px-1 text-[10px] font-bold text-white tabular-nums">
                      {secondaryFilterCount}
                    </span>
                  ) : null}
                  <ChevronDown
                    className={cn(
                      "h-3 w-3 shrink-0 transition-transform duration-150",
                      moreFiltersOpen && "rotate-180",
                    )}
                    aria-hidden="true"
                  />
                </button>

                {moreFiltersOpen ? (
                  <div
                    role="dialog"
                    aria-label="Bộ lọc chi tiết theo danh mục, sản phẩm và kênh bán"
                    className="absolute left-0 top-full z-40 mt-1.5 w-[310px] max-w-[90vw] space-y-3 rounded-xl border border-border bg-surface p-3.5 shadow-lg"
                  >
                    <p className="text-xs font-semibold text-on-surface">
                      Bộ lọc chi tiết
                    </p>

                    <div className="space-y-2.5">
                      <div className="space-y-1">
                        <label
                          htmlFor="dashboard-category-filter"
                          className="block text-[11px] font-medium text-text-secondary"
                        >
                          Danh mục sản phẩm
                        </label>
                        <select
                          id="dashboard-category-filter"
                          aria-label="Danh mục sản phẩm"
                          value={draftFilters.category}
                          onChange={(event) =>
                            onDraftChange((prev) => ({
                              ...prev,
                              category: event.target.value,
                            }))
                          }
                          disabled={!hasAnalyticsData}
                          className="h-8.5 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          <option value="">Tất cả danh mục</option>
                          {availableCategories.map((categoryName) => (
                            <option key={categoryName} value={categoryName}>
                              {categoryName}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div className="space-y-1">
                        <label
                          htmlFor="dashboard-product-filter"
                          className="block text-[11px] font-medium text-text-secondary"
                        >
                          Mặt hàng
                        </label>
                        <select
                          id="dashboard-product-filter"
                          aria-label="Sản phẩm"
                          value={draftFilters.productId}
                          onChange={(event) =>
                            onDraftChange((prev) => ({
                              ...prev,
                              productId: event.target.value,
                            }))
                          }
                          disabled={!hasAnalyticsData}
                          className="h-8.5 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:opacity-60"
                        >
                          <option value="">Tất cả sản phẩm</option>
                          {productOptions.map((opt) => (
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
                            Kênh bán hàng
                          </label>
                          <select
                            id="dashboard-channel-filter"
                            aria-label="Kênh bán hàng"
                            value={draftFilters.channel}
                            onChange={(event) =>
                              onDraftChange((prev) => ({
                                ...prev,
                                channel: event.target.value,
                              }))
                            }
                            disabled={!hasAnalyticsData}
                            className="h-8.5 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:opacity-60"
                          >
                            <option value="">Tất cả kênh</option>
                            {availableChannels.map((chan) => (
                              <option key={chan} value={chan}>
                                {chan}
                              </option>
                            ))}
                          </select>
                        </div>
                      ) : null}
                    </div>

                    <div className="flex items-center justify-between gap-2 border-t border-border pt-2.5">
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        data-testid="dashboard-reset-filters-btn"
                        onClick={() => {
                          setMoreFiltersOpen(false);
                          onResetFilters();
                        }}
                        disabled={isRefreshing}
                        className="h-8 px-2 text-text-secondary hover:text-on-surface"
                      >
                        <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Đặt lại</span>
                      </Button>

                      <div className="flex items-center gap-1.5">
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => setMoreFiltersOpen(false)}
                          className="h-8 px-2.5"
                        >
                          Đóng
                        </Button>
                        <Button
                          type="submit"
                          variant="primary"
                          size="sm"
                          data-testid="dashboard-apply-filters-btn"
                          disabled={isRefreshing}
                          className="h-8 px-3"
                        >
                          <span>Áp dụng</span>
                        </Button>
                      </div>
                    </div>
                  </div>
                ) : null}
              </div>

              {/* Mobile Inline Secondary Filters (< md only) */}
              <div className="grid w-full grid-cols-1 gap-2 sm:grid-cols-2 md:hidden">
                <select
                  aria-label="Danh mục sản phẩm"
                  value={draftFilters.category}
                  onChange={(event) =>
                    onDraftChange((prev) => ({
                      ...prev,
                      category: event.target.value,
                    }))
                  }
                  disabled={!hasAnalyticsData}
                  className="h-8.5 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                >
                  <option value="">Tất cả danh mục</option>
                  {availableCategories.map((categoryName) => (
                    <option key={categoryName} value={categoryName}>
                      {categoryName}
                    </option>
                  ))}
                </select>

                <select
                  aria-label="Sản phẩm"
                  value={draftFilters.productId}
                  onChange={(event) =>
                    onDraftChange((prev) => ({
                      ...prev,
                      productId: event.target.value,
                    }))
                  }
                  disabled={!hasAnalyticsData}
                  className="h-8.5 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                >
                  <option value="">Tất cả sản phẩm</option>
                  {productOptions.map((opt) => (
                    <option key={opt.id} value={opt.id}>
                      {opt.label}
                    </option>
                  ))}
                </select>

                {availableChannels.length > 0 ? (
                  <select
                    aria-label="Kênh bán hàng"
                    value={draftFilters.channel}
                    onChange={(event) =>
                      onDraftChange((prev) => ({
                        ...prev,
                        channel: event.target.value,
                      }))
                    }
                    disabled={!hasAnalyticsData}
                    className="h-8.5 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60 sm:col-span-2"
                  >
                    <option value="">Tất cả kênh</option>
                    {availableChannels.map((chan) => (
                      <option key={chan} value={chan}>
                        {chan}
                      </option>
                    ))}
                  </select>
                ) : null}

                <div className="flex items-center justify-end gap-2 sm:col-span-2">
                  {activeFilterCount > 0 ? (
                    <Button
                      type="button"
                      variant="ghost"
                      size="sm"
                      onClick={() => {
                        setMobileFiltersOpen(false);
                        onResetFilters();
                      }}
                      disabled={isRefreshing}
                    >
                      <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Đặt lại</span>
                    </Button>
                  ) : null}
                  <Button
                    type="submit"
                    variant="primary"
                    size="sm"
                    onClick={() => setMobileFiltersOpen(false)}
                    disabled={isRefreshing}
                  >
                    <span>Áp dụng lọc</span>
                  </Button>
                </div>
              </div>
            </div>
          ) : null}

          {/* Right: Desktop Primary Action Cluster */}
          <div className="hidden shrink-0 items-center gap-1.5 md:flex">
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={onRefreshAll}
              disabled={isRefreshing}
              aria-label="Tải lại dữ liệu tổng quan"
              className="h-8 px-2.5"
            >
              <RefreshCw
                className={cn("h-3.5 w-3.5", isRefreshing && "animate-spin")}
                aria-hidden="true"
              />
              <span className="hidden lg:inline">
                {isRefreshing ? "Đang tải..." : "Làm mới"}
              </span>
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
                  className="h-8"
                >
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>
                    {isExportingXlsx || isExportingCsv
                      ? "Đang xuất..."
                      : "Xuất báo cáo"}
                  </span>
                  <ChevronDown className="h-3.5 w-3.5 opacity-80" aria-hidden="true" />
                </Button>

                {exportMenuOpen ? (
                  <div
                    role="menu"
                    aria-label="Tùy chọn xuất báo cáo"
                    className="absolute right-0 top-full z-40 mt-1.5 w-52 rounded-xl border border-border bg-surface p-1.5 shadow-lg"
                  >
                    <button
                      type="button"
                      role="menuitem"
                      data-testid="dashboard-d14-export-xlsx"
                      onClick={() => {
                        setExportMenuOpen(false);
                        onExportReport("xlsx");
                      }}
                      className="flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-left text-xs font-medium text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <FileSpreadsheet className="h-3.5 w-3.5 text-secondary" aria-hidden="true" />
                      <span>Xuất bảng tính Excel (.xlsx)</span>
                    </button>
                    <button
                      type="button"
                      role="menuitem"
                      data-testid="dashboard-d14-export-csv"
                      onClick={() => {
                        setExportMenuOpen(false);
                        onExportReport("csv");
                      }}
                      className="flex w-full cursor-pointer items-center gap-2 rounded-lg px-2.5 py-2 text-left text-xs font-medium text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <Download className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                      <span>Xuất tệp CSV (.csv)</span>
                    </button>
                    <div className="my-1 border-t border-border" />
                    <Link
                      href={reportsHref}
                      role="menuitem"
                      data-testid="dashboard-d14-open-reports"
                      onClick={() => setExportMenuOpen(false)}
                      className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-xs font-medium text-primary transition-colors hover:bg-primary-soft/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Mở trang Báo cáo chi tiết</span>
                    </Link>
                  </div>
                ) : null}
              </div>
            ) : null}

            {/* Customize & Tools Popover */}
            <div ref={customizeMenuRef} className="relative" data-testid="dashboard-d15-bar">
              <Button
                type="button"
                variant={inlineCustomize || isDirtyCustomization ? "primary" : "outline"}
                size="sm"
                data-testid="dashboard-customize-menu-trigger"
                aria-expanded={customizeMenuOpen}
                aria-haspopup="menu"
                onClick={() => {
                  setExportMenuOpen(false);
                  setCustomizeMenuOpen((prev) => !prev);
                }}
                className="h-8"
              >
                <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Tùy chỉnh</span>
                {isDirtyCustomization ? (
                  <span
                    className="h-1.5 w-1.5 rounded-full bg-tertiary"
                    aria-label="Có thay đổi bố cục chưa lưu"
                  />
                ) : null}
                <ChevronDown className="h-3.5 w-3.5 opacity-75" aria-hidden="true" />
              </Button>

              {customizeMenuOpen ? (
                <div
                  role="dialog"
                  aria-label="Tùy chỉnh bố cục và công cụ phân tích"
                  className="absolute right-0 top-full z-40 mt-1.5 w-72 rounded-xl border border-border bg-surface p-3 shadow-lg"
                >
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <label
                        htmlFor="dashboard-layout-select"
                        className="text-xs font-semibold text-on-surface"
                      >
                        Bố cục đang dùng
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
                      className="h-8 w-full rounded-lg border border-border bg-surface px-2 text-xs font-medium text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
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
                        {inlineCustomize ? "Đóng sắp xếp trên trang" : "Sắp xếp kéo-thả trên trang"}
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
                      Công cụ nhanh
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
                        data-testid="dashboard-ask-assistant-btn"
                        onClick={() => setCustomizeMenuOpen(false)}
                        className="flex w-full items-center gap-2 rounded-lg px-2.5 py-1.5 text-xs font-semibold text-primary transition-colors hover:bg-primary-soft/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Hỏi trợ lý phân tích</span>
                      </Link>
                    ) : null}
                  </div>
                </div>
              ) : null}
            </div>
          </div>
        </div>

        {/* Active Filter Chips Strip (only visible when filters are applied) */}
        {activeFilterCount > 0 ? (
          <div
            data-testid="dashboard-active-filter-chips"
            className="flex flex-wrap items-center gap-1.5 border-t border-border/80 pt-2 text-xs"
          >
            <span className="text-[11px] font-medium text-text-muted">
              Đang lọc:
            </span>
            {appliedFilters.startDate || appliedFilters.endDate ? (
              <button
                type="button"
                onClick={() =>
                  onCommitFilters({ ...appliedFilters, startDate: "", endDate: "" })
                }
                className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-primary-soft px-2.5 py-0.5 text-[11px] font-medium text-primary hover:bg-primary/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <span className="tabular-nums">
                  {appliedFilters.startDate ? formatDateVi(appliedFilters.startDate) : "..."} –{" "}
                  {appliedFilters.endDate ? formatDateVi(appliedFilters.endDate) : "..."}
                </span>
                <X className="h-3 w-3" aria-hidden="true" />
              </button>
            ) : null}
            {appliedFilters.locationId ? (
              <button
                type="button"
                onClick={() =>
                  onCommitFilters({ ...appliedFilters, locationId: "" })
                }
                className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-primary-soft px-2.5 py-0.5 text-[11px] font-medium text-primary hover:bg-primary/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <span>Chi nhánh: {selectedLocationName}</span>
                <X className="h-3 w-3" aria-hidden="true" />
              </button>
            ) : null}
            {appliedFilters.category ? (
              <button
                type="button"
                onClick={() =>
                  onCommitFilters({ ...appliedFilters, category: "" })
                }
                className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-primary-soft px-2.5 py-0.5 text-[11px] font-medium text-primary hover:bg-primary/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <span>Danh mục: {appliedFilters.category}</span>
                <X className="h-3 w-3" aria-hidden="true" />
              </button>
            ) : null}
            {appliedFilters.productId ? (
              <button
                type="button"
                onClick={() =>
                  onCommitFilters({ ...appliedFilters, productId: "" })
                }
                className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-primary-soft px-2.5 py-0.5 text-[11px] font-medium text-primary hover:bg-primary/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <span>Sản phẩm: {selectedProductLabel}</span>
                <X className="h-3 w-3" aria-hidden="true" />
              </button>
            ) : null}
            {appliedFilters.channel ? (
              <button
                type="button"
                onClick={() =>
                  onCommitFilters({ ...appliedFilters, channel: "" })
                }
                className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-primary-soft px-2.5 py-0.5 text-[11px] font-medium text-primary hover:bg-primary/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <span>Kênh: {appliedFilters.channel}</span>
                <X className="h-3 w-3" aria-hidden="true" />
              </button>
            ) : null}
            {appliedFilters.grain !== "day" ? (
              <button
                type="button"
                onClick={() =>
                  onCommitFilters({ ...appliedFilters, grain: "day" })
                }
                className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-secondary-soft px-2.5 py-0.5 text-[11px] font-medium text-secondary hover:bg-secondary/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <span>{GRAIN_LABELS[appliedFilters.grain]}</span>
                <X className="h-3 w-3" aria-hidden="true" />
              </button>
            ) : null}
            {appliedFilters.compareMode !== "none" ? (
              <button
                type="button"
                onClick={() =>
                  onCommitFilters({ ...appliedFilters, compareMode: "none" })
                }
                className="inline-flex cursor-pointer items-center gap-1 rounded-full bg-secondary-soft px-2.5 py-0.5 text-[11px] font-medium text-secondary hover:bg-secondary/15 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <span>So sánh: {COMPARE_LABELS[appliedFilters.compareMode]}</span>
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

        {validationWarning ? (
          <div
            role="alert"
            className="rounded-lg border border-warning-border bg-warning-bg px-3 py-1.5 text-xs font-medium text-warning-text"
          >
            {validationWarning}
          </div>
        ) : null}
      </form>
    </div>
  );
}
