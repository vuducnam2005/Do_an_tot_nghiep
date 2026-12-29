"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Banknote,
  ChevronLeft,
  ChevronRight,
  Clock,
  Eye,
  FileClock,
  Filter,
  PackageSearch,
  RefreshCw,
  RotateCcw,
  Search,
  ShoppingBag,
  X,
} from "lucide-react";
import { DataStatusBar } from "@/components/shared/data-status-bar";
import {
  formatDecimalVnd,
  getOperationalPublishStatusMeta,
  getOrderOriginMeta,
  getSalesChannelLabel,
  getUnifiedOrderStatusMeta,
  getUnifiedPaymentStatusMeta,
  getUnifiedStockIssueMeta,
} from "@/components/sales/sales-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchSalesOrders,
  type SalesOrdersFilters,
} from "@/lib/api/client";
import { formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { cn } from "@/lib/utils";
import type {
  OperationalPublishStatus,
  SalesOrderListResponse,
  SalesOrderOriginFilter,
  SalesOrderSortOption,
} from "@/types/sales";

interface SalesOrdersPanelProps {
  refreshNonce: number;
  onSelectOrder: (orderId: string) => void;
  onOpenOperationalSale?: (saleId: string) => void;
  onJumpToOperationalStatus?: (statusFilter: string) => void;
}

const DEFAULT_PAGE_SIZE = 15;

function parseOriginParam(raw: string | null): SalesOrderOriginFilter {
  if (
    raw === "OPERATIONAL_POS" ||
    raw === "ONLINE_STOREFRONT" ||
    raw === "HISTORICAL_IMPORT"
  ) {
    return raw;
  }
  return "ALL";
}

function parseSortParam(raw: string | null): SalesOrderSortOption {
  if (
    raw === "order_date_asc" ||
    raw === "total_revenue_desc" ||
    raw === "total_revenue_asc" ||
    raw === "created_at_desc"
  ) {
    return raw;
  }
  return "order_date_desc";
}

export function SalesOrdersPanel({
  refreshNonce,
  onSelectOrder,
  onOpenOperationalSale,
  onJumpToOperationalStatus,
}: SalesOrdersPanelProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const searchKey = searchParams.toString();

  const initialSp = new URLSearchParams(searchKey);
  const initQ = (initialSp.get("q") ?? "").trim();
  const rawFrom = (initialSp.get("date_from") ?? "").trim();
  const rawTo = (initialSp.get("date_to") ?? "").trim();
  const initFrom = /^\d{4}-\d{2}-\d{2}$/.test(rawFrom) ? rawFrom : "";
  const initTo = /^\d{4}-\d{2}-\d{2}$/.test(rawTo) ? rawTo : "";
  const initChannel = (initialSp.get("channel") ?? "").trim();
  const initCategory = (initialSp.get("category") ?? "").trim();
  const initLocationId = (initialSp.get("location_id") ?? "").trim();
  const initOrigin = parseOriginParam(initialSp.get("origin"));
  const initSort = parseSortParam(initialSp.get("sort"));
  const initPage = Math.max(1, Number(initialSp.get("page") ?? "1") || 1);

  const [draftQ, setDraftQ] = useState(initQ);
  const [draftDateFrom, setDraftDateFrom] = useState(initFrom);
  const [draftDateTo, setDraftDateTo] = useState(initTo);
  const [draftChannel, setDraftChannel] = useState(initChannel);
  const [draftLocationId, setDraftLocationId] = useState(initLocationId);
  const [draftOrigin, setDraftOrigin] = useState<SalesOrderOriginFilter>(initOrigin);
  const [draftSort, setDraftSort] = useState<SalesOrderSortOption>(initSort);
  const [filterWarning, setFilterWarning] = useState("");
  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(
    Boolean(initQ || initFrom || initTo || initChannel || initLocationId || initOrigin !== "ALL"),
  );
  const lastSearchKeyRef = useRef(searchKey);

  const [appliedFilters, setAppliedFilters] = useState<SalesOrdersFilters>({
    q: initQ || undefined,
    dateFrom: initFrom || undefined,
    dateTo: initTo || undefined,
    channel: initChannel || undefined,
    category: initCategory || undefined,
    locationId: initLocationId || undefined,
    origin: initOrigin !== "ALL" ? initOrigin : undefined,
    page: initPage,
    pageSize: DEFAULT_PAGE_SIZE,
    sort: initSort,
  });

  const pushFiltersToUrl = useCallback(
    (next: SalesOrdersFilters) => {
      const sp = new URLSearchParams(searchParams.toString());
      sp.set("tab", "orders");
      const setOrDelete = (k: string, v?: string | number) => {
        if (v !== undefined && String(v).trim() !== "") {
          sp.set(k, String(v).trim());
        } else {
          sp.delete(k);
        }
      };
      setOrDelete("q", next.q);
      setOrDelete("date_from", next.dateFrom);
      setOrDelete("date_to", next.dateTo);
      setOrDelete("channel", next.channel);
      setOrDelete("category", next.category);
      setOrDelete("location_id", next.locationId);
      setOrDelete("origin", next.origin && next.origin !== "ALL" ? next.origin : undefined);
      setOrDelete("sort", next.sort && next.sort !== "order_date_desc" ? next.sort : undefined);
      setOrDelete("page", next.page && next.page > 1 ? next.page : undefined);
      const nextQs = sp.toString();
      lastSearchKeyRef.current = nextQs;
      router.replace(nextQs ? `${pathname}?${nextQs}` : pathname, { scroll: false });
    },
    [pathname, router, searchParams],
  );

  useEffect(() => {
    if (lastSearchKeyRef.current === searchKey) {
      return;
    }
    lastSearchKeyRef.current = searchKey;
    const sp = new URLSearchParams(searchKey);
    const nextQ = (sp.get("q") ?? "").trim();
    const rf = (sp.get("date_from") ?? "").trim();
    const rt = (sp.get("date_to") ?? "").trim();
    const nextFrom = /^\d{4}-\d{2}-\d{2}$/.test(rf) ? rf : "";
    const nextTo = /^\d{4}-\d{2}-\d{2}$/.test(rt) ? rt : "";
    const nextChan = (sp.get("channel") ?? "").trim();
    const nextLoc = (sp.get("location_id") ?? "").trim();
    const nextOrigin = parseOriginParam(sp.get("origin"));
    const nextSort = parseSortParam(sp.get("sort"));
    const nextPage = Math.max(1, Number(sp.get("page") ?? "1") || 1);

    const timer = window.setTimeout(() => {
      setDraftQ(nextQ);
      setDraftDateFrom(nextFrom);
      setDraftDateTo(nextTo);
      setDraftChannel(nextChan);
      setDraftLocationId(nextLoc);
      setDraftOrigin(nextOrigin);
      setDraftSort(nextSort);
      setAppliedFilters({
        q: nextQ || undefined,
        dateFrom: nextFrom || undefined,
        dateTo: nextTo || undefined,
        channel: nextChan || undefined,
        category: (sp.get("category") ?? "").trim() || undefined,
        locationId: nextLoc || undefined,
        origin: nextOrigin !== "ALL" ? nextOrigin : undefined,
        page: nextPage,
        pageSize: DEFAULT_PAGE_SIZE,
        sort: nextSort,
      });
    }, 0);
    return () => window.clearTimeout(timer);
  }, [searchKey]);

  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [data, setData] = useState<SalesOrderListResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState("");

  const loadOrders = useCallback(
    async (
      filters: SalesOrdersFilters,
      signal?: AbortSignal,
      options?: { silent?: boolean },
    ) => {
      const silent = Boolean(options?.silent);
      if (!silent) {
        setStatus("loading");
        setErrorMsg("");
      }
      try {
        const res = await fetchSalesOrders(filters, signal);
        setData(res);
        setStatus("success");
        setErrorMsg("");
      } catch (error) {
        if (silent || (error instanceof DOMException && error.name === "AbortError")) {
          return;
        }
        setErrorMsg(
          formatUserFacingError(
            error,
            "Không thể tải danh sách đơn hàng. Vui lòng thử lại.",
          ),
        );
        setStatus("error");
      }
    },
    [],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadOrders(appliedFilters, controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [appliedFilters, refreshNonce, loadOrders]);

  useRealtimeDomains(
    ["sales", "commerce_orders", "purchasing_finance", "org_ops"],
    () => {
      void loadOrders(appliedFilters, undefined, { silent: true });
    },
    { debounceMs: 300 },
  );

  const commitFilters = useCallback(
    (next: SalesOrdersFilters) => {
      setAppliedFilters(next);
      pushFiltersToUrl(next);
    },
    [pushFiltersToUrl],
  );

  const handleApplyFilters = (event: React.FormEvent) => {
    event.preventDefault();
    if (draftDateFrom && draftDateTo && draftDateFrom > draftDateTo) {
      setFilterWarning("Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.");
      return;
    }
    setFilterWarning("");
    commitFilters({
      q: draftQ.trim() || undefined,
      dateFrom: draftDateFrom || undefined,
      dateTo: draftDateTo || undefined,
      channel: draftChannel || undefined,
      category: appliedFilters.category,
      locationId: draftLocationId || undefined,
      origin: draftOrigin !== "ALL" ? draftOrigin : undefined,
      sort: draftSort,
      page: 1,
      pageSize: DEFAULT_PAGE_SIZE,
    });
  };

  const handleResetFilters = () => {
    setDraftQ("");
    setDraftDateFrom("");
    setDraftDateTo("");
    setDraftChannel("");
    setDraftLocationId("");
    setDraftOrigin("ALL");
    setDraftSort("order_date_desc");
    setFilterWarning("");
    commitFilters({
      page: 1,
      pageSize: DEFAULT_PAGE_SIZE,
      sort: "order_date_desc",
    });
  };

  const handlePageChange = (nextPage: number) => {
    commitFilters({
      ...appliedFilters,
      page: nextPage,
    });
  };

  const availableLocations = data?.available_locations ?? [];
  const summary = data?.summary;
  const draftPendingCount = data?.pending_draft_orders_count ?? 0;
  const unpublishedCount = data?.unpublished_orders_count ?? 0;

  const activeFilterChips: Array<{ key: string; label: string; onRemove: () => void }> = [];
  if (appliedFilters.q) {
    activeFilterChips.push({
      key: "q",
      label: `Từ khóa: "${appliedFilters.q}"`,
      onRemove: () => {
        setDraftQ("");
        commitFilters({ ...appliedFilters, q: undefined, page: 1 });
      },
    });
  }
  if (appliedFilters.origin && appliedFilters.origin !== "ALL") {
    activeFilterChips.push({
      key: "origin",
      label: `Nguồn: ${getOrderOriginMeta(appliedFilters.origin).label}`,
      onRemove: () => {
        setDraftOrigin("ALL");
        commitFilters({ ...appliedFilters, origin: undefined, page: 1 });
      },
    });
  }
  if (appliedFilters.locationId) {
    const locName =
      availableLocations.find((l) => l.location_id === appliedFilters.locationId)
        ?.location_name ?? appliedFilters.locationId;
    activeFilterChips.push({
      key: "location",
      label: `Chi nhánh: ${locName}`,
      onRemove: () => {
        setDraftLocationId("");
        commitFilters({ ...appliedFilters, locationId: undefined, page: 1 });
      },
    });
  }
  if (appliedFilters.channel) {
    activeFilterChips.push({
      key: "channel",
      label: `Kênh: ${getSalesChannelLabel(appliedFilters.channel)}`,
      onRemove: () => {
        setDraftChannel("");
        commitFilters({ ...appliedFilters, channel: undefined, page: 1 });
      },
    });
  }
  if (appliedFilters.category) {
    activeFilterChips.push({
      key: "category",
      label: `Nhóm hàng: ${appliedFilters.category}`,
      onRemove: () => commitFilters({ ...appliedFilters, category: undefined, page: 1 }),
    });
  }
  if (appliedFilters.dateFrom || appliedFilters.dateTo) {
    activeFilterChips.push({
      key: "date",
      label: `Ngày: ${appliedFilters.dateFrom ? formatDateVi(appliedFilters.dateFrom) : "..."} – ${appliedFilters.dateTo ? formatDateVi(appliedFilters.dateTo) : "..."}`,
      onRemove: () => {
        setDraftDateFrom("");
        setDraftDateTo("");
        commitFilters({
          ...appliedFilters,
          dateFrom: undefined,
          dateTo: undefined,
          page: 1,
        });
      },
    });
  }

  const hasActiveFilters = activeFilterChips.length > 0;
  const scopeDateNote =
    appliedFilters.dateFrom || appliedFilters.dateTo
      ? "Theo khoảng ngày đang lọc"
      : "Toàn phạm vi quyền xem";

  return (
    <div className="space-y-4">
      <DataStatusBar />

      {/* 4 Focused Work KPI Cards */}
      <section
        aria-label="Chỉ số tổng quan đơn hàng"
        className="grid grid-cols-2 gap-2.5 sm:gap-3 xl:grid-cols-4"
      >
        <button
          type="button"
          onClick={() => {
            if (appliedFilters.origin) {
              setDraftOrigin("ALL");
              commitFilters({ ...appliedFilters, origin: undefined, page: 1 });
            }
          }}
          className={cn(
            "group flex flex-col justify-between rounded-xl border bg-surface p-3.5 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:p-4",
            !appliedFilters.origin
              ? "border-primary/40 ring-1 ring-primary/15"
              : "border-border hover:border-border-strong",
          )}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-text-secondary">
              Số đơn trong phạm vi
            </span>
            <ShoppingBag className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
          </div>
          <p className="mt-2 text-xl font-bold tracking-tight text-on-surface tabular-nums sm:text-2xl">
            {summary ? formatNumberVi(summary.total_orders) : "—"}
          </p>
          <p className="mt-1 text-[11px] text-text-muted tabular-nums">
            {summary
              ? `${formatNumberVi(summary.total_quantity)} sản phẩm đã bán · ${scopeDateNote}`
              : "Đếm theo từng mã đơn hàng"}
          </p>
        </button>

        <div className="col-span-2 flex flex-col justify-between rounded-xl border border-navy-800/15 bg-navy-900 p-3.5 text-white sm:col-span-1 sm:p-4">
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-on-navy-muted">
              Doanh thu ghi nhận
            </span>
            <Banknote className="h-4 w-4 shrink-0 text-sky-300" aria-hidden="true" />
          </div>
          <p className="mt-2 text-xl font-bold tracking-tight tabular-nums sm:text-2xl">
            {summary
              ? formatDecimalVnd(summary.total_revenue, summary.currency)
              : "—"}
          </p>
          <p className="mt-1 text-[11px] text-on-navy-muted">
            Tổng giá trị các đơn đã xác nhận / lịch sử khớp bộ lọc
          </p>
        </div>

        <button
          type="button"
          onClick={() => onJumpToOperationalStatus?.("DRAFT")}
          className={cn(
            "flex flex-col justify-between rounded-xl border bg-surface p-3.5 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:p-4",
            draftPendingCount > 0
              ? "border-warning-border hover:bg-warning-bg/30"
              : "border-border hover:border-border-strong",
          )}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-text-secondary">
              Đơn nháp chờ xử lý
            </span>
            <FileClock
              className={cn(
                "h-4 w-4 shrink-0",
                draftPendingCount > 0 ? "text-warning-text" : "text-text-muted",
              )}
              aria-hidden="true"
            />
          </div>
          <p className="mt-2 text-xl font-bold tracking-tight text-on-surface tabular-nums sm:text-2xl">
            {summary ? formatNumberVi(draftPendingCount) : "—"}
          </p>
          <p className="mt-1 text-[11px] text-text-muted">
            {draftPendingCount > 0
              ? "Chưa trừ tồn kho · Bấm để mở và chốt đơn"
              : "Không có đơn nháp tồn đọng tại quầy"}
          </p>
        </button>

        <button
          type="button"
          onClick={() => onJumpToOperationalStatus?.("CONFIRMED")}
          className={cn(
            "flex flex-col justify-between rounded-xl border bg-surface p-3.5 text-left transition-all focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:p-4",
            unpublishedCount > 0
              ? "border-primary/40 hover:bg-primary-soft/30"
              : "border-border hover:border-border-strong",
          )}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="text-xs font-medium text-text-secondary">
              Chờ cập nhật phân tích
            </span>
            <Clock
              className={cn(
                "h-4 w-4 shrink-0",
                unpublishedCount > 0 ? "text-primary" : "text-secondary",
              )}
              aria-hidden="true"
            />
          </div>
          <p className="mt-2 text-xl font-bold tracking-tight text-on-surface tabular-nums sm:text-2xl">
            {summary ? formatNumberVi(unpublishedCount) : "—"}
          </p>
          <p className="mt-1 text-[11px] text-text-muted">
            {unpublishedCount > 0
              ? "Đã lưu đơn & xuất kho · Đang chờ đồng bộ báo cáo"
              : "Mọi đơn đã xác nhận đều đã vào báo cáo"}
          </p>
        </button>
      </section>

      {/* Main Orders Card */}
      <Card>
        <CardHeader className="space-y-3 pb-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Sổ đơn hàng bán lẻ</CardTitle>
              <p className="mt-0.5 text-xs text-text-secondary">
                Phân biệt rõ nguồn đơn (quầy, cửa hàng trực tuyến, tệp lịch sử) và tách riêng trạng thái đơn, thu tiền, xuất kho.
              </p>
            </div>
            {data ? (
              <Badge variant="neutral" className="tabular-nums whitespace-nowrap">
                Khớp {formatNumberVi(data.total)} đơn
              </Badge>
            ) : null}
          </div>

          <div className="flex items-center justify-between gap-2 md:hidden">
            <button
              type="button"
              aria-expanded={mobileFiltersOpen}
              onClick={() => setMobileFiltersOpen((v) => !v)}
              className="inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-3 text-xs font-semibold text-on-surface"
            >
              <Filter className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span>
                {mobileFiltersOpen ? "Thu gọn bộ lọc" : "Bộ lọc tìm kiếm"}
                {activeFilterChips.length > 0 ? ` (${activeFilterChips.length})` : ""}
              </span>
            </button>
            {hasActiveFilters ? (
              <button
                type="button"
                onClick={handleResetFilters}
                className="text-xs font-semibold text-primary hover:underline"
              >
                Xóa lọc
              </button>
            ) : null}
          </div>

          <form
            onSubmit={handleApplyFilters}
            className={cn(
              "space-y-3 rounded-xl border border-border bg-neutral/70 p-3.5",
              mobileFiltersOpen ? "block" : "hidden md:block",
            )}
          >
            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
              <div className="min-w-0 sm:col-span-2 lg:col-span-2">
                <label
                  htmlFor="sales-orders-search"
                  className="mb-1 block truncate text-xs font-medium text-text-secondary"
                >
                  Tìm mã đơn / mã SP / tên sản phẩm
                </label>
                <div className="relative">
                  <Search
                    className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-text-muted"
                    aria-hidden="true"
                  />
                  <input
                    id="sales-orders-search"
                    type="search"
                    value={draftQ}
                    onChange={(e) => setDraftQ(e.target.value)}
                    placeholder="VD: HDB-..., SP0001, sữa tươi..."
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface pr-3 pl-9 text-xs text-on-surface placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>
              </div>

              <div className="min-w-0">
                <label
                  htmlFor="sales-orders-origin"
                  className="mb-1 block truncate text-xs font-medium text-text-secondary"
                >
                  Nguồn đơn
                </label>
                <select
                  id="sales-orders-origin"
                  value={draftOrigin}
                  onChange={(e) =>
                    setDraftOrigin(e.target.value as SalesOrderOriginFilter)
                  }
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  data-testid="sales-orders-origin-filter"
                >
                  <option value="ALL">Tất cả nguồn</option>
                  <option value="OPERATIONAL_POS">Bán tại quầy</option>
                  <option value="ONLINE_STOREFRONT">Cửa hàng trực tuyến</option>
                  <option value="HISTORICAL_IMPORT">Tệp dữ liệu lịch sử</option>
                </select>
              </div>

              {availableLocations.length > 0 ? (
                <div className="min-w-0">
                  <label
                    htmlFor="sales-orders-location"
                    className="mb-1 block truncate text-xs font-medium text-text-secondary"
                  >
                    Chi nhánh
                  </label>
                  <select
                    id="sales-orders-location"
                    value={draftLocationId}
                    onChange={(e) => setDraftLocationId(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    data-testid="sales-orders-location-filter"
                  >
                    <option value="">Tất cả chi nhánh</option>
                    {availableLocations.map((loc) => (
                      <option key={loc.location_id} value={loc.location_id}>
                        {loc.location_name}
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <div className="min-w-0">
                  <label
                    htmlFor="sales-orders-channel"
                    className="mb-1 block truncate text-xs font-medium text-text-secondary"
                  >
                    Kênh bán
                  </label>
                  <select
                    id="sales-orders-channel"
                    value={draftChannel}
                    onChange={(e) => setDraftChannel(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="">Tất cả kênh bán</option>
                    {(data?.available_channels ?? []).map((ch) => (
                      <option key={ch} value={ch}>
                        {getSalesChannelLabel(ch)}
                      </option>
                    ))}
                  </select>
                </div>
              )}

              <div className="min-w-0">
                <label
                  htmlFor="sales-orders-date-from"
                  className="mb-1 block truncate text-xs font-medium text-text-secondary"
                >
                  Từ ngày
                </label>
                <input
                  id="sales-orders-date-from"
                  type="date"
                  value={draftDateFrom}
                  onChange={(e) => setDraftDateFrom(e.target.value)}
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>

              <div className="min-w-0">
                <label
                  htmlFor="sales-orders-date-to"
                  className="mb-1 block truncate text-xs font-medium text-text-secondary"
                >
                  Đến ngày
                </label>
                <input
                  id="sales-orders-date-to"
                  type="date"
                  value={draftDateTo}
                  onChange={(e) => setDraftDateTo(e.target.value)}
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>

              <div className="min-w-0">
                <label
                  htmlFor="sales-orders-sort"
                  className="mb-1 block truncate text-xs font-medium text-text-secondary"
                >
                  Sắp xếp
                </label>
                <select
                  id="sales-orders-sort"
                  value={draftSort}
                  onChange={(e) =>
                    setDraftSort(e.target.value as SalesOrderSortOption)
                  }
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <option value="order_date_desc">Ngày mới nhất</option>
                  <option value="order_date_asc">Ngày cũ nhất</option>
                  <option value="total_revenue_desc">Giá trị cao nhất</option>
                  <option value="total_revenue_asc">Giá trị thấp nhất</option>
                  <option value="created_at_desc">Lưu gần nhất</option>
                </select>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
              {filterWarning ? (
                <p role="alert" className="text-xs font-medium text-danger-text">
                  {filterWarning}
                </p>
              ) : availableLocations.length > 0 && (data?.available_channels ?? []).length > 0 ? (
                <div className="flex flex-wrap items-center gap-2 text-xs">
                  <label
                    htmlFor="sales-orders-channel-inline"
                    className="text-text-secondary"
                  >
                    Kênh bán:
                  </label>
                  <select
                    id="sales-orders-channel-inline"
                    value={draftChannel}
                    onChange={(e) => setDraftChannel(e.target.value)}
                    className="h-8 rounded-lg border border-border bg-surface px-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="">Tất cả kênh</option>
                    {(data?.available_channels ?? []).map((ch) => (
                      <option key={ch} value={ch}>
                        {getSalesChannelLabel(ch)}
                      </option>
                    ))}
                  </select>
                </div>
              ) : (
                <span className="text-xs text-text-muted">
                  Mỗi dòng đại diện cho 1 đơn hàng đầy đủ; bấm Chi tiết để xem từng mặt hàng.
                </span>
              )}

              <div className="flex items-center gap-2">
                {hasActiveFilters ? (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={handleResetFilters}
                  >
                    <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Xóa lọc</span>
                  </Button>
                ) : null}
                <Button type="submit" variant="primary" size="sm">
                  <Filter className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Áp dụng</span>
                </Button>
              </div>
            </div>

            {activeFilterChips.length > 0 ? (
              <div className="flex flex-wrap items-center gap-1.5 border-t border-border/70 pt-2.5">
                <span className="text-[11px] font-medium text-text-muted">
                  Đang lọc:
                </span>
                {activeFilterChips.map((chip) => (
                  <button
                    key={chip.key}
                    type="button"
                    onClick={chip.onRemove}
                    className="inline-flex items-center gap-1 rounded-full border border-primary/30 bg-primary-soft px-2.5 py-0.5 text-[11px] font-medium text-primary transition-colors hover:bg-primary/15"
                  >
                    <span>{chip.label}</span>
                    <X className="h-3 w-3" aria-hidden="true" />
                  </button>
                ))}
              </div>
            ) : null}
          </form>
        </CardHeader>

        <CardContent>
          {status === "loading" ? (
            <div className="space-y-3" aria-label="Đang tải danh sách đơn hàng">
              <Skeleton className="h-12 w-full rounded-lg" />
              <Skeleton className="h-12 w-full rounded-lg" />
              <Skeleton className="h-12 w-full rounded-lg" />
            </div>
          ) : status === "error" ? (
            <div
              role="alert"
              className="flex flex-col gap-3 rounded-xl border border-danger-border bg-danger-bg p-4 text-sm text-danger-text sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                <div>
                  <p className="font-semibold">Không thể tải danh sách đơn hàng</p>
                  <p className="mt-0.5 text-xs">{errorMsg}</p>
                </div>
              </div>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void loadOrders(appliedFilters)}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          ) : data && data.items.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-neutral px-6 py-12 text-center">
              <PackageSearch
                className="h-10 w-10 text-text-muted"
                strokeWidth={1.5}
                aria-hidden="true"
              />
              <h3 className="mt-3 text-sm font-semibold text-on-surface">
                {hasActiveFilters
                  ? "Không tìm thấy đơn hàng khớp bộ lọc"
                  : "Chưa có đơn hàng nào trong phạm vi"}
              </h3>
              <p className="mt-1 max-w-md text-xs text-text-secondary">
                {hasActiveFilters
                  ? "Thử điều chỉnh từ khóa tìm kiếm, nguồn đơn, chi nhánh hoặc khoảng ngày."
                  : "Bạn có thể tạo đơn bán mới tại quầy hoặc nhập tệp dữ liệu bán hàng lịch sử."}
              </p>
              {hasActiveFilters ? (
                <div className="mt-4">
                  <Button variant="outline" size="sm" onClick={handleResetFilters}>
                    Xóa toàn bộ bộ lọc
                  </Button>
                </div>
              ) : null}
            </div>
          ) : data ? (
            <div className="space-y-4">
              {/* Desktop / Tablet Table */}
              <div className="hidden overflow-x-auto rounded-xl border border-border lg:block">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="bg-neutral font-semibold text-text-secondary">
                    <tr className="border-b border-border">
                      <th scope="col" className="py-3 px-4">
                        Mã đơn &amp; Nguồn
                      </th>
                      <th scope="col" className="py-3 px-3">
                        Ngày bán
                      </th>
                      <th scope="col" className="py-3 px-3">
                        Chi nhánh / Kênh
                      </th>
                      <th scope="col" className="py-3 px-3">
                        Khách hàng
                      </th>
                      <th scope="col" className="py-3 px-3 text-right">
                        Mặt hàng / SL
                      </th>
                      <th scope="col" className="py-3 px-3 text-right">
                        Tổng tiền
                      </th>
                      <th scope="col" className="py-3 px-3">
                        Trạng thái
                      </th>
                      <th scope="col" className="py-3 px-4 text-right">
                        Thao tác
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-surface">
                    {data.items.map((order) => {
                      const originMeta = getOrderOriginMeta(order.order_origin);
                      const orderStatusMeta = getUnifiedOrderStatusMeta(
                        order.order_status,
                      );
                      const payStatusMeta = getUnifiedPaymentStatusMeta(
                        order.payment_status,
                      );
                      const stockMeta = getUnifiedStockIssueMeta(
                        order.stock_issue_status,
                      );
                      const pubMeta = order.publish_status
                        ? getOperationalPublishStatusMeta(
                            order.publish_status as OperationalPublishStatus,
                          )
                        : null;

                      return (
                        <tr
                          key={order.order_id}
                          className="transition-colors hover:bg-neutral/70"
                        >
                          <td className="py-3 px-4">
                            <p className="font-mono font-semibold text-on-surface">
                              {order.external_order_id}
                            </p>
                            <div className="mt-1">
                              <Badge
                                variant={originMeta.variant}
                                className="whitespace-nowrap"
                              >
                                {originMeta.label}
                              </Badge>
                            </div>
                          </td>
                          <td className="py-3 px-3 text-text-secondary tabular-nums whitespace-nowrap">
                            {formatDateVi(order.order_date)}
                          </td>
                          <td className="py-3 px-3">
                            <p className="font-medium text-on-surface">
                              {order.location_name || getSalesChannelLabel(order.channel)}
                            </p>
                            {order.location_name ? (
                              <p className="text-[11px] text-text-muted">
                                Kênh: {getSalesChannelLabel(order.channel)}
                              </p>
                            ) : null}
                          </td>
                          <td className="py-3 px-3 text-text-secondary">
                            {order.customer_name || (
                              <span className="text-text-muted">
                                {order.order_origin === "HISTORICAL_IMPORT"
                                  ? "Không lưu trong tệp"
                                  : "Khách lẻ"}
                              </span>
                            )}
                          </td>
                          <td className="py-3 px-3 text-right tabular-nums whitespace-nowrap">
                            <p className="font-medium text-on-surface">
                              {formatNumberVi(order.item_count)} mặt hàng
                            </p>
                            <p className="text-[11px] text-text-muted">
                              {formatNumberVi(order.total_quantity)} đơn vị
                            </p>
                          </td>
                          <td className="py-3 px-3 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                            {formatDecimalVnd(order.total_revenue, order.currency)}
                          </td>
                          <td className="py-3 px-3">
                            {order.order_origin === "HISTORICAL_IMPORT" ? (
                              <Badge variant="neutral" className="whitespace-nowrap">
                                Đã ghi nhận lịch sử
                              </Badge>
                            ) : (
                              <div className="flex flex-wrap gap-1">
                                {orderStatusMeta ? (
                                  <Badge
                                    variant={orderStatusMeta.variant}
                                    className="whitespace-nowrap"
                                  >
                                    {orderStatusMeta.label}
                                  </Badge>
                                ) : null}
                                {payStatusMeta ? (
                                  <Badge
                                    variant={payStatusMeta.variant}
                                    className="whitespace-nowrap"
                                  >
                                    {payStatusMeta.label}
                                  </Badge>
                                ) : null}
                                {stockMeta ? (
                                  <Badge
                                    variant={stockMeta.variant}
                                    className="whitespace-nowrap"
                                  >
                                    {stockMeta.label}
                                  </Badge>
                                ) : null}
                                {pubMeta && order.publish_status !== "PUBLISHED" ? (
                                  <Badge
                                    variant={pubMeta.variant}
                                    className="whitespace-nowrap"
                                  >
                                    {pubMeta.label}
                                  </Badge>
                                ) : null}
                              </div>
                            )}
                          </td>
                          <td className="py-3 px-4 text-right">
                            <div className="inline-flex items-center gap-1.5">
                              {order.operational_sale_id && onOpenOperationalSale ? (
                                <Button
                                  variant="ghost"
                                  size="sm"
                                  onClick={() =>
                                    onOpenOperationalSale(order.operational_sale_id!)
                                  }
                                >
                                  <span>Phiếu xuất</span>
                                </Button>
                              ) : null}
                              <Button
                                variant="outline"
                                size="sm"
                                onClick={() => onSelectOrder(order.order_id)}
                              >
                                <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>Chi tiết</span>
                              </Button>
                            </div>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Mobile / Tablet Card List */}
              <div className="space-y-3 lg:hidden">
                {data.items.map((order) => {
                  const originMeta = getOrderOriginMeta(order.order_origin);
                  const orderStatusMeta = getUnifiedOrderStatusMeta(order.order_status);
                  const payStatusMeta = getUnifiedPaymentStatusMeta(order.payment_status);

                  return (
                    <div
                      key={order.order_id}
                      className="rounded-xl border border-border bg-surface p-3.5 text-xs"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="break-all font-mono text-[13.5px] font-bold text-on-surface">
                            {order.external_order_id}
                          </p>
                          <p className="mt-0.5 text-text-secondary tabular-nums">
                            {formatDateVi(order.order_date)} ·{" "}
                            {order.location_name || getSalesChannelLabel(order.channel)}
                          </p>
                        </div>
                        <Badge variant={originMeta.variant} className="shrink-0">
                          {originMeta.label}
                        </Badge>
                      </div>

                      <div className="mt-2 flex flex-wrap gap-1.5">
                        {order.customer_name ? (
                          <Badge variant="neutral">{order.customer_name}</Badge>
                        ) : null}
                        {orderStatusMeta ? (
                          <Badge variant={orderStatusMeta.variant}>
                            {orderStatusMeta.label}
                          </Badge>
                        ) : null}
                        {payStatusMeta ? (
                          <Badge variant={payStatusMeta.variant}>
                            {payStatusMeta.label}
                          </Badge>
                        ) : null}
                      </div>

                      <div className="mt-3 flex items-center justify-between gap-2 border-t border-border pt-2.5">
                        <div>
                          <p className="text-[11px] text-text-muted tabular-nums">
                            {formatNumberVi(order.item_count)} mặt hàng ·{" "}
                            {formatNumberVi(order.total_quantity)} đơn vị
                          </p>
                          <p className="text-sm font-bold text-on-surface tabular-nums">
                            {formatDecimalVnd(order.total_revenue, order.currency)}
                          </p>
                        </div>
                        <div className="flex items-center gap-1.5">
                          {order.operational_sale_id && onOpenOperationalSale ? (
                            <Button
                              variant="ghost"
                              size="sm"
                              onClick={() =>
                                onOpenOperationalSale(order.operational_sale_id!)
                              }
                            >
                              Phiếu xuất
                            </Button>
                          ) : null}
                          <Button
                            variant="outline"
                            size="sm"
                            onClick={() => onSelectOrder(order.order_id)}
                          >
                            <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Chi tiết</span>
                          </Button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Pagination */}
              {data.total_pages > 1 ? (
                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-3 text-xs text-text-secondary">
                  <span className="tabular-nums">
                    Trang {data.page} / {data.total_pages} · Tổng{" "}
                    {formatNumberVi(data.total)} đơn hàng
                  </span>
                  <div className="flex items-center gap-2">
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={data.page <= 1}
                      onClick={() => handlePageChange(data.page - 1)}
                    >
                      <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                      <span>Trước</span>
                    </Button>
                    <Button
                      variant="outline"
                      size="sm"
                      disabled={data.page >= data.total_pages}
                      onClick={() => handlePageChange(data.page + 1)}
                    >
                      <span>Sau</span>
                      <ChevronRight className="h-4 w-4" aria-hidden="true" />
                    </Button>
                  </div>
                </div>
              ) : null}
            </div>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
