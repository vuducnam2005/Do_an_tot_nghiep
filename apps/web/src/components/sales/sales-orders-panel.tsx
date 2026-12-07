"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ChevronLeft,
  ChevronRight,
  Eye,
  Filter,
  PackageSearch,
  RefreshCw,
  RotateCcw,
  Search,
} from "lucide-react";
import {
  formatDecimalVnd,
  getOrderOriginMeta,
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
import type {
  SalesOrderListResponse,
  SalesOrderOriginFilter,
  SalesOrderSortOption,
} from "@/types/sales";

interface SalesOrdersPanelProps {
  refreshNonce: number;
  onSelectOrder: (orderId: string) => void;
  onOpenOperationalSale?: (saleId: string) => void;
  onSummaryLoaded?: (data: SalesOrderListResponse) => void;
}

const DEFAULT_PAGE_SIZE = 15;

export function SalesOrdersPanel({
  refreshNonce,
  onSelectOrder,
  onOpenOperationalSale,
  onSummaryLoaded,
}: SalesOrdersPanelProps) {
  const searchParams = useSearchParams();
  const searchKey = searchParams.toString();
  const initialSp = new URLSearchParams(searchKey);
  const initQ = (initialSp.get("q") ?? "").trim();
  const rawFrom = (initialSp.get("date_from") ?? "").trim();
  const rawTo = (initialSp.get("date_to") ?? "").trim();
  const initFrom = /^\d{4}-\d{2}-\d{2}$/.test(rawFrom) ? rawFrom : "";
  const initTo = /^\d{4}-\d{2}-\d{2}$/.test(rawTo) ? rawTo : "";
  const initChannel = (initialSp.get("channel") ?? "").trim();

  const [draftQ, setDraftQ] = useState(initQ);
  const [draftDateFrom, setDraftDateFrom] = useState(initFrom);
  const [draftDateTo, setDraftDateTo] = useState(initTo);
  const [draftChannel, setDraftChannel] = useState(initChannel);
  const [draftOrigin, setDraftOrigin] =
    useState<SalesOrderOriginFilter>("ALL");
  const [draftSort, setDraftSort] =
    useState<SalesOrderSortOption>("order_date_desc");
  const [filterWarning, setFilterWarning] = useState("");
  const lastSearchKeyRef = useRef(searchKey);

  const [appliedFilters, setAppliedFilters] = useState<SalesOrdersFilters>({
    q: initQ || undefined,
    dateFrom: initFrom || undefined,
    dateTo: initTo || undefined,
    channel: initChannel || undefined,
    page: 1,
    pageSize: DEFAULT_PAGE_SIZE,
    sort: "order_date_desc",
  });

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
    const timer = window.setTimeout(() => {
      setDraftQ(nextQ);
      setDraftDateFrom(nextFrom);
      setDraftDateTo(nextTo);
      setDraftChannel(nextChan);
      setAppliedFilters({
        q: nextQ || undefined,
        dateFrom: nextFrom || undefined,
        dateTo: nextTo || undefined,
        channel: nextChan || undefined,
        page: 1,
        pageSize: DEFAULT_PAGE_SIZE,
        sort: "order_date_desc",
      });
    }, 0);
    return () => window.clearTimeout(timer);
  }, [searchKey]);

  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [data, setData] = useState<SalesOrderListResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState("");

  const loadOrders = useCallback(
    async (filters: SalesOrdersFilters, signal?: AbortSignal) => {
      setStatus("loading");
      setErrorMsg("");
      try {
        const res = await fetchSalesOrders(filters, signal);
        setData(res);
        setStatus("success");
        onSummaryLoaded?.(res);
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setErrorMsg(
          formatUserFacingError(
            error,
            "Không thể tải dữ liệu. Vui lòng thử lại.",
          ),
        );
        setStatus("error");
      }
    },
    [onSummaryLoaded],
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

  const handleApplyFilters = (event: React.FormEvent) => {
    event.preventDefault();
    if (draftDateFrom && draftDateTo && draftDateFrom > draftDateTo) {
      setFilterWarning("Ngày bắt đầu phải nhỏ hơn hoặc bằng ngày kết thúc.");
      return;
    }
    setFilterWarning("");
    setAppliedFilters({
      q: draftQ.trim() || undefined,
      dateFrom: draftDateFrom || undefined,
      dateTo: draftDateTo || undefined,
      channel: draftChannel || undefined,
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
    setDraftOrigin("ALL");
    setDraftSort("order_date_desc");
    setFilterWarning("");
    setAppliedFilters({
      page: 1,
      pageSize: DEFAULT_PAGE_SIZE,
      sort: "order_date_desc",
    });
  };

  const handlePageChange = (nextPage: number) => {
    setAppliedFilters((prev) => ({
      ...prev,
      page: nextPage,
    }));
  };

  const hasActiveFilters = Boolean(
    appliedFilters.q ||
      appliedFilters.dateFrom ||
      appliedFilters.dateTo ||
      appliedFilters.channel ||
      appliedFilters.origin,
  );

  return (
    <Card>
      <CardHeader className="space-y-3 pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-baseline gap-2">
            <CardTitle>Sổ đơn hàng bán lẻ</CardTitle>
            <span className="text-xs text-text-secondary">
              Tra cứu theo mã đơn, sản phẩm, nguồn đơn, kênh bán và khoảng ngày.
            </span>
          </div>
          {data ? (
            <Badge variant="neutral" className="tabular-nums whitespace-nowrap">
              Tổng khớp: {formatNumberVi(data.total)} đơn
            </Badge>
          ) : null}
        </div>

        <form
          onSubmit={handleApplyFilters}
          className="space-y-2.5 rounded-xl border border-border bg-neutral/80 p-3"
        >
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
            <div className="min-w-0">
              <label
                htmlFor="sales-orders-search"
                className="mb-1 block truncate text-xs font-medium text-text-secondary"
              >
                Tìm mã đơn / sản phẩm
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
                  placeholder="VD: HDB-..., P001..."
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface pr-3 pl-9 text-sm text-on-surface placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>
            </div>

            <div className="min-w-0">
              <label
                htmlFor="sales-orders-origin"
                className="mb-1 block truncate text-xs font-medium text-text-secondary"
              >
                Nguồn đơn hàng
              </label>
              <select
                id="sales-orders-origin"
                value={draftOrigin}
                onChange={(e) =>
                  setDraftOrigin(e.target.value as SalesOrderOriginFilter)
                }
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                data-testid="sales-orders-origin-filter"
              >
                <option value="ALL">Tất cả nguồn đơn</option>
                <option value="OPERATIONAL_POS">Đơn bán tại quầy</option>
                <option value="HISTORICAL_IMPORT">Tệp nhập lịch sử</option>
              </select>
            </div>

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
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <option value="">Tất cả kênh bán</option>
                {(data?.available_channels ?? []).map((ch) => (
                  <option key={ch} value={ch}>
                    {ch}
                  </option>
                ))}
              </select>
            </div>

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
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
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
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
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
                onChange={(e) => setDraftSort(e.target.value as SalesOrderSortOption)}
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <option value="order_date_desc">Ngày mới nhất</option>
                <option value="order_date_asc">Ngày cũ nhất</option>
                <option value="total_revenue_desc">Giá trị cao nhất</option>
                <option value="total_revenue_asc">Giá trị thấp nhất</option>
                <option value="created_at_desc">Vừa nhập gần nhất</option>
              </select>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 pt-0.5">
            {filterWarning ? (
              <p role="alert" className="text-xs font-medium text-danger-text">
                {filterWarning}
              </p>
            ) : (
              <span className="text-xs text-text-muted">
                Phân biệt rõ số đơn hàng và số mặt hàng / sản lượng trên từng đơn.
              </span>
            )}
            <div className="flex items-center gap-2">
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={handleResetFilters}
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Đặt lại</span>
              </Button>
              <Button type="submit" variant="primary" size="sm">
                <Filter className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Lọc đơn hàng</span>
              </Button>
            </div>
          </div>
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
                : "Chưa có đơn hàng nào được nhập"}
            </h3>
            <p className="mt-1 max-w-md text-xs text-text-secondary">
              {hasActiveFilters
                ? "Thử điều chỉnh từ khóa tìm kiếm, kênh bán hoặc khoảng ngày để xem thêm kết quả."
                : "Hãy bấm Nhập dữ liệu để tải tệp giao dịch bán hàng lên hệ thống."}
            </p>
            {hasActiveFilters ? (
              <div className="mt-4">
                <Button variant="outline" size="sm" onClick={handleResetFilters}>
                  Xóa bộ lọc
                </Button>
              </div>
            ) : null}
          </div>
        ) : data ? (
          <div className="space-y-4">
            {/* Desktop / Tablet Table */}
            <div className="hidden overflow-x-auto rounded-xl border border-border md:block">
              <table className="w-full border-collapse text-left text-sm">
                <thead className="bg-neutral text-xs font-semibold text-text-secondary">
                  <tr className="border-b border-border">
                    <th scope="col" className="py-3 px-4">
                      Mã đơn hàng
                    </th>
                    <th scope="col" className="py-3 px-3">
                      Ngày giao dịch
                    </th>
                    <th scope="col" className="py-3 px-3">
                      Kênh bán
                    </th>
                    <th scope="col" className="py-3 px-3 text-right">
                      Số mặt hàng
                    </th>
                    <th scope="col" className="py-3 px-3 text-right">
                      SL bán
                    </th>
                    <th scope="col" className="py-3 px-3 text-right">
                      Tổng tiền
                    </th>
                    <th scope="col" className="py-3 px-4 text-right">
                      Thao tác
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border bg-surface">
                  {data.items.map((order) => (
                    <tr
                      key={order.order_id}
                      className="transition-colors hover:bg-neutral/70"
                    >
                      <td className="py-3 px-4">
                        <p className="font-mono text-xs font-semibold text-on-surface">
                          {order.external_order_id}
                        </p>
                        <div className="mt-1">
                          <Badge
                            variant={getOrderOriginMeta(order.order_origin).variant}
                            className="whitespace-nowrap"
                          >
                            {getOrderOriginMeta(order.order_origin).label}
                          </Badge>
                        </div>
                      </td>
                      <td className="py-3 px-3 text-xs text-text-secondary tabular-nums whitespace-nowrap">
                        {formatDateVi(order.order_date)}
                      </td>
                      <td className="py-3 px-3 text-xs text-on-surface">
                        {order.channel}
                      </td>
                      <td className="py-3 px-3 text-right text-xs text-text-secondary tabular-nums">
                        {formatNumberVi(order.item_count)}
                      </td>
                      <td className="py-3 px-3 text-right text-xs text-text-secondary tabular-nums">
                        {formatNumberVi(order.total_quantity)}
                      </td>
                      <td className="py-3 px-3 text-right text-xs font-semibold text-on-surface tabular-nums whitespace-nowrap">
                        {formatDecimalVnd(order.total_revenue, order.currency)}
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
                  ))}
                </tbody>
              </table>
            </div>

            {/* Mobile Card List (Zero Horizontal Overflow at 375px) */}
            <div className="space-y-3 md:hidden">
              {data.items.map((order) => (
                <div
                  key={order.order_id}
                  className="rounded-xl border border-border bg-surface p-3.5"
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <p className="truncate font-mono text-sm font-semibold text-on-surface">
                        {order.external_order_id}
                      </p>
                      <p className="mt-0.5 text-xs text-text-secondary tabular-nums">
                        {formatDateVi(order.order_date)} · {order.channel}
                      </p>
                    </div>
                    <Badge variant="neutral" className="tabular-nums">
                      {order.item_count} SP
                    </Badge>
                  </div>
                  <div className="mt-3 flex items-center justify-between gap-2 border-t border-border pt-2.5">
                    <div>
                      <p className="text-[11px] text-text-muted">
                        SL: {formatNumberVi(order.total_quantity)}
                      </p>
                      <p className="text-sm font-bold text-on-surface tabular-nums">
                        {formatDecimalVnd(order.total_revenue, order.currency)}
                      </p>
                    </div>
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
              ))}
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
  );
}
