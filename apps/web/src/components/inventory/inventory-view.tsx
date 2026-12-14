"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  Boxes,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  History,
  Info,
  Package,
  RefreshCw,
  Search,
  ShoppingCart,
  Truck,
} from "lucide-react";
import { InventoryBalanceDrawer } from "@/components/inventory/inventory-balance-drawer";
import {
  formatSignedDeltaVi,
  formatStockoutRateVi,
  getBalanceStockStatusMeta,
  getMovementTypeMeta,
} from "@/components/inventory/inventory-helpers";
import { InventoryStocktakesDocsTab } from "@/components/inventory/inventory-stocktakes-docs-tab";
import { InventoryTransfersTab } from "@/components/inventory/inventory-transfers-tab";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchCutoverStatus,
  fetchStockAdjustmentDocs,
  fetchStockBalances,
  fetchStockMovements,
  fetchStockReconciliation,
  fetchStocktakes,
  fetchStockTransfers,
  fetchStockWorkspace,
} from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  CutoverResponse,
  LedgerStockLevelFilter,
  StockAdjustmentDocItem,
  StockBalancesListResponse,
  StockLedgerMovementType,
  StockMovementsListResponse,
  StockReconcileResponse,
  StocktakeSessionItem,
  StockTransferItem,
  StockWorkspaceResponse,
} from "@/types/inventory";

type InventoryTabKey = "balances" | "movements" | "transfers" | "operations";

function parseTabParam(raw: string | null): InventoryTabKey {
  if (
    raw === "balances" ||
    raw === "movements" ||
    raw === "transfers" ||
    raw === "operations"
  ) {
    return raw;
  }
  return "balances";
}

function parseStockLevelParam(raw: string | null): LedgerStockLevelFilter {
  if (
    raw === "IN_STOCK" ||
    raw === "LOW_STOCK" ||
    raw === "OUT_OF_STOCK" ||
    raw === "IN_TRANSIT"
  ) {
    return raw;
  }
  return "ALL";
}

interface InventoryViewProps {
  canAdjust: boolean;
  isSystemScope: boolean;
}

export function InventoryView({ canAdjust, isSystemScope }: InventoryViewProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const [activeTab, setActiveTab] = useState<InventoryTabKey>(() =>
    parseTabParam(searchParams.get("tab")),
  );
  const [searchText, setSearchText] = useState("");
  const [selectedLocationId, setSelectedLocationId] = useState<string>(
    () => searchParams.get("location_id")?.trim() ?? "",
  );
  const [selectedCategory, setSelectedCategory] = useState<string>(
    () => searchParams.get("category")?.trim() ?? "",
  );
  const [stockLevel, setStockLevel] = useState<LedgerStockLevelFilter>(() =>
    parseStockLevelParam(searchParams.get("stock_level")),
  );
  const [balancePage, setBalancePage] = useState(1);

  const [mvLocationId, setMvLocationId] = useState("");
  const [mvProductCode, setMvProductCode] = useState("");
  const [mvType, setMvType] = useState<StockLedgerMovementType | "">("");
  const [mvPage, setMvPage] = useState(1);

  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState("");
  const [workspace, setWorkspace] = useState<StockWorkspaceResponse | null>(
    null,
  );
  const [balancesData, setBalancesData] =
    useState<StockBalancesListResponse | null>(null);
  const [movementsData, setMovementsData] =
    useState<StockMovementsListResponse | null>(null);
  const [transfers, setTransfers] = useState<StockTransferItem[]>([]);
  const [stocktakes, setStocktakes] = useState<StocktakeSessionItem[]>([]);
  const [documents, setDocuments] = useState<StockAdjustmentDocItem[]>([]);
  const [cutoverData, setCutoverData] = useState<CutoverResponse | null>(null);
  const [reconcileData, setReconcileData] =
    useState<StockReconcileResponse | null>(null);

  const [drawerTarget, setDrawerTarget] = useState<{
    locationId: string;
    productId: string;
  } | null>(null);
  const [rulesOpen, setRulesOpen] = useState(false);

  const abortRef = useRef<AbortController | null>(null);

  const loadWorkspaceAndOps = useCallback(async () => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setLoading(true);
    setErrorMsg("");

    try {
      const [
        wsRes,
        balRes,
        mvRes,
        trfRes,
        stkRes,
        docRes,
        cutRes,
        recRes,
      ] = await Promise.all([
        fetchStockWorkspace(controller.signal),
        fetchStockBalances(
          {
            q: searchText || undefined,
            locationId: selectedLocationId || undefined,
            category: selectedCategory || undefined,
            stockLevel,
            page: balancePage,
            pageSize: 20,
          },
          controller.signal,
        ),
        fetchStockMovements(
          {
            locationId: mvLocationId || undefined,
            productId: mvProductCode || undefined,
            movementType: mvType,
            page: mvPage,
            pageSize: 25,
          },
          controller.signal,
        ),
        fetchStockTransfers(controller.signal),
        fetchStocktakes(controller.signal),
        fetchStockAdjustmentDocs(undefined, controller.signal),
        fetchCutoverStatus(controller.signal),
        fetchStockReconciliation(controller.signal),
      ]);

      if (controller.signal.aborted) {
        return;
      }

      setWorkspace(wsRes);
      setBalancesData(balRes);
      setMovementsData(mvRes);
      setTransfers(trfRes.items);
      setStocktakes(stkRes.items);
      setDocuments(docRes.items);
      setCutoverData(cutRes);
      setReconcileData(recRes);
    } catch (error) {
      if (
        controller.signal.aborted ||
        (error instanceof DOMException && error.name === "AbortError")
      ) {
        return;
      }
      setErrorMsg(
        formatUserFacingError(
          error,
          "Không thể tải dữ liệu sổ kho và điều chuyển lúc này.",
        ),
      );
    } finally {
      if (!controller.signal.aborted) {
        setLoading(false);
      }
    }
  }, [
    balancePage,
    mvLocationId,
    mvPage,
    mvProductCode,
    mvType,
    searchText,
    selectedCategory,
    selectedLocationId,
    stockLevel,
  ]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadWorkspaceAndOps();
    }, 0);
    return () => {
      window.clearTimeout(timer);
      abortRef.current?.abort();
    };
  }, [loadWorkspaceAndOps]);

  const handleTabChange = (nextTab: InventoryTabKey) => {
    setActiveTab(nextTab);
    const params = new URLSearchParams(searchParams.toString());
    params.set("tab", nextTab);
    router.replace(`${pathname}?${params.toString()}`, { scroll: false });
  };

  const locations = workspace?.locations ?? [];

  return (
    <div className="min-w-0 space-y-4" data-testid="inventory-workspace-root">
      {/* Unified 1-line Workflow Tab & Action Toolbar */}
      <div className="rounded-xl border border-border bg-surface p-2 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
        <div className="flex flex-col gap-2.5 xl:flex-row xl:items-center xl:justify-between">
          <div
            className="flex min-w-0 items-center gap-1 overflow-x-auto pb-0.5 xl:pb-0"
            role="tablist"
            aria-label="Phân hệ nghiệp vụ sổ kho"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "balances"}
              onClick={() => handleTabChange("balances")}
              data-testid="inv-tab-balances"
              className={cn(
                "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "balances"
                  ? "bg-primary text-white shadow-xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <Boxes className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Tồn theo địa điểm</span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "movements"}
              onClick={() => handleTabChange("movements")}
              data-testid="inv-tab-movements"
              className={cn(
                "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "movements"
                  ? "bg-primary text-white shadow-xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <History className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Sổ cái nhập xuất</span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "transfers"}
              onClick={() => handleTabChange("transfers")}
              data-testid="inv-tab-transfers"
              className={cn(
                "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "transfers"
                  ? "bg-primary text-white shadow-xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <Truck className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                Chuyển kho &amp; nhận hàng ({formatNumberVi(transfers.length)})
              </span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "operations"}
              onClick={() => handleTabChange("operations")}
              data-testid="inv-tab-operations"
              className={cn(
                "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "operations"
                  ? "bg-primary text-white shadow-xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <ClipboardList className="h-4 w-4 shrink-0" aria-hidden="true" />
              <span>Kiểm kê, hủy hỏng &amp; mở sổ</span>
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {workspace ? (
              <Badge
                variant={workspace.ledger_active ? "success" : "warning"}
                className="whitespace-nowrap"
              >
                {workspace.ledger_active
                  ? "Đã khóa mở sổ kỳ đầu"
                  : "Chờ hoàn tất mở sổ"}
              </Badge>
            ) : null}
            {!isSystemScope ? (
              <Badge variant="neutral" className="whitespace-nowrap">
                Phạm vi chi nhánh được cấp
              </Badge>
            ) : null}

            <Button
              type="button"
              variant="ghost"
              size="sm"
              aria-expanded={rulesOpen}
              aria-controls="inventory-business-rules-panel"
              onClick={() => setRulesOpen((prev) => !prev)}
            >
              <Info className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span>Quy tắc nghiệp vụ</span>
              <ChevronDown
                className={cn(
                  "h-3.5 w-3.5 transition-transform duration-150",
                  rulesOpen ? "rotate-180" : "rotate-0",
                )}
                aria-hidden="true"
              />
            </Button>

            <Link
              href="/analytics?tab=advisor&advisor_tab=inventory"
              data-testid="inventory-to-advisor-lots-link"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-primary/30 bg-primary/5 px-2.5 text-xs font-semibold whitespace-nowrap text-primary hover:bg-primary/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <Boxes className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Lô &amp; hạn dùng</span>
            </Link>

            <Link
              href="/purchasing"
              data-testid="inventory-to-purchasing-link"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-2.5 text-xs font-medium whitespace-nowrap text-on-surface hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <ShoppingCart className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Đơn mua &amp; nhận hàng</span>
            </Link>

            <Link
              href="/products?tab=inventory"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-2.5 text-xs font-medium whitespace-nowrap text-on-surface hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <Package className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Danh mục sản phẩm</span>
            </Link>

            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => void loadWorkspaceAndOps()}
              disabled={loading}
              data-testid="inventory-refresh-btn"
            >
              <RefreshCw
                className={cn("h-3.5 w-3.5", loading ? "animate-spin" : "")}
                aria-hidden="true"
              />
              <span>Làm mới</span>
            </Button>
          </div>
        </div>

        {rulesOpen && workspace ? (
          <div
            id="inventory-business-rules-panel"
            className="mt-2.5 space-y-1.5 border-t border-border pt-2.5 text-xs text-text-secondary"
          >
            <p className="font-medium text-on-surface">
              {workspace.opening_cost_note_vi}
            </p>
            <p className="text-text-muted">
              {workspace.inventory_turnover_note_vi}{" "}
              {workspace.supplier_receipt_note_vi}
            </p>
          </div>
        ) : null}
      </div>

      {/* Compact 4 KPI Strip */}
      {loading && !workspace ? (
        <div
          className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4"
          aria-label="Đang tải tổng quan tồn kho"
        >
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
        </div>
      ) : workspace ? (
        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
          <Card className="bg-navy-900 text-on-navy" data-testid="inv-kpi-sellable">
            <CardContent className="p-4">
              <p className="text-xs text-on-navy-muted">Tồn khả dụng tại quầy</p>
              <p className="mt-1 text-2xl font-bold tabular-nums whitespace-nowrap">
                {formatNumberVi(workspace.total_sellable_units)}
              </p>
              <p className="mt-1 text-xs text-on-navy-muted tabular-nums">
                Tồn tại chỗ: {formatNumberVi(workspace.total_on_hand_units)} ·{" "}
                {formatNumberVi(workspace.distinct_products_count)} mặt hàng
              </p>
            </CardContent>
          </Card>

          <Card data-testid="inv-kpi-in-transit">
            <CardContent className="p-4">
              <p className="text-xs text-text-muted">Đang chuyển nội bộ</p>
              <p className="mt-1 text-2xl font-bold text-warning-text tabular-nums whitespace-nowrap">
                {formatNumberVi(workspace.total_inbound_in_transit_units)}
              </p>
              <p className="mt-1 text-xs text-text-secondary tabular-nums">
                {formatNumberVi(workspace.active_transfers_count)} phiếu đi đường (tách khỏi khả dụng)
              </p>
            </CardContent>
          </Card>

          <Card data-testid="inv-kpi-owned">
            <CardContent className="p-4">
              <p className="text-xs text-text-muted">Tổng hàng thuộc sở hữu</p>
              <p className="mt-1 text-2xl font-bold text-on-surface tabular-nums whitespace-nowrap">
                {formatNumberVi(workspace.total_owned_units)}
              </p>
              <p className="mt-1 text-xs text-text-secondary">
                Tồn khả dụng cộng hàng đang chuyển trong phạm vi
              </p>
            </CardContent>
          </Card>

          <Card data-testid="inv-kpi-stockout">
            <CardContent className="p-4">
              <p className="text-xs text-text-muted">
                Tỷ lệ hết hàng tại điểm bán
              </p>
              <p className="mt-1 text-2xl font-bold text-on-surface tabular-nums whitespace-nowrap">
                {formatStockoutRateVi(workspace.stockout_rate_pct)}
              </p>
              <p className="mt-1 text-xs text-text-secondary tabular-nums">
                Hết hàng: {formatNumberVi(workspace.out_of_stock_pairs_count)} ·
                Sắp hết: {formatNumberVi(workspace.low_stock_pairs_count)}
              </p>
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* Main Workspace Content Card */}
      <Card>
        <CardContent className="p-4 sm:p-5">
          {errorMsg ? (
            <div
              role="alert"
              className="flex flex-col items-center justify-center rounded-xl border border-danger-border bg-danger-bg/60 px-6 py-10 text-center text-danger-text"
            >
              <AlertTriangle className="h-8 w-8" aria-hidden="true" />
              <p className="mt-2 text-sm font-semibold">{errorMsg}</p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="mt-3"
                onClick={() => void loadWorkspaceAndOps()}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          ) : loading && !balancesData ? (
            <div className="space-y-3" aria-label="Đang tải dữ liệu sổ kho">
              <Skeleton className="h-12 w-full rounded-lg" />
              <Skeleton className="h-12 w-full rounded-lg" />
              <Skeleton className="h-12 w-full rounded-lg" />
            </div>
          ) : activeTab === "balances" && balancesData ? (
            <div className="space-y-4">
              <div className="grid grid-cols-1 items-center gap-2.5 md:grid-cols-12">
                <div className="relative md:col-span-6">
                  <Search
                    className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-text-muted"
                    aria-hidden="true"
                  />
                  <input
                    type="search"
                    value={searchText}
                    onChange={(e) => {
                      setSearchText(e.target.value);
                      setBalancePage(1);
                    }}
                    placeholder="Tìm tên sản phẩm, mã hàng hoặc tên kho..."
                    aria-label="Tìm kiếm số dư tồn kho"
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface pr-3 pl-9 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    data-testid="inv-balance-search"
                  />
                </div>

                <select
                  value={selectedLocationId}
                  onChange={(e) => {
                    setSelectedLocationId(e.target.value);
                    setBalancePage(1);
                  }}
                  aria-label="Lọc theo địa điểm"
                  className="h-9 rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary md:col-span-3"
                  data-testid="inv-balance-location-filter"
                >
                  <option value="">Tất cả địa điểm</option>
                  {locations.map((loc) => (
                    <option key={loc.location_id} value={loc.location_id}>
                      {loc.location_name}
                    </option>
                  ))}
                </select>

                <select
                  value={stockLevel}
                  onChange={(e) => {
                    setStockLevel(e.target.value as LedgerStockLevelFilter);
                    setBalancePage(1);
                  }}
                  aria-label="Lọc theo mức tồn"
                  className="h-9 rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary md:col-span-3"
                  data-testid="inv-balance-level-filter"
                >
                  <option value="ALL">Tất cả trạng thái tồn</option>
                  <option value="IN_STOCK">Còn hàng (&gt; 0)</option>
                  <option value="LOW_STOCK">Sắp hết hàng</option>
                  <option value="OUT_OF_STOCK">Hết hàng (= 0)</option>
                  <option value="IN_TRANSIT">Có hàng đang chuyển</option>
                </select>
              </div>

              {selectedCategory ? (
                <div className="flex items-center justify-between gap-2 rounded-lg border border-border bg-surface-subtle px-3 py-2 text-xs">
                  <span>
                    Đang lọc theo danh mục:{" "}
                    <strong className="text-on-surface">{selectedCategory}</strong>
                  </span>
                  <button
                    type="button"
                    onClick={() => setSelectedCategory("")}
                    className="font-medium text-primary hover:underline"
                  >
                    Bỏ lọc danh mục
                  </button>
                </div>
              ) : null}

              {balancesData.items.length === 0 ? (
                <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border px-6 py-12 text-center">
                  <Boxes className="h-9 w-9 text-text-muted" aria-hidden="true" />
                  <p className="mt-3 text-sm font-semibold text-on-surface">
                    Không có dòng số dư nào phù hợp với bộ lọc
                  </p>
                  <p className="mt-1 text-xs text-text-secondary">
                    Thử bỏ bộ lọc địa điểm hoặc từ khóa tìm kiếm để xem toàn bộ
                    sổ kho.
                  </p>
                </div>
              ) : (
                <>
                  <div className="hidden overflow-x-auto md:block">
                    <table
                      className="min-w-full divide-y divide-border text-left text-sm"
                      data-testid="inv-balances-table"
                    >
                      <thead className="bg-surface-subtle text-xs font-semibold text-text-secondary">
                        <tr>
                          <th className="px-3 py-3 whitespace-nowrap">Địa điểm</th>
                          <th className="px-3 py-3">Sản phẩm</th>
                          <th className="px-3 py-3 text-right whitespace-nowrap">Mở sổ</th>
                          <th className="px-3 py-3 text-right whitespace-nowrap">Phát sinh ròng</th>
                          <th className="px-3 py-3 text-right whitespace-nowrap">Tồn khả dụng</th>
                          <th className="px-3 py-3 text-right whitespace-nowrap">Đang chuyển (đến / đi)</th>
                          <th className="px-3 py-3 text-right whitespace-nowrap">Ngưỡng</th>
                          <th className="px-3 py-3 whitespace-nowrap">Trạng thái</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {balancesData.items.map((row) => {
                          const stMeta = getBalanceStockStatusMeta(
                            row.stock_status,
                          );
                          return (
                            <tr
                              key={`${row.location_id}-${row.product_id}`}
                              tabIndex={0}
                              onClick={() =>
                                setDrawerTarget({
                                  locationId: row.location_id,
                                  productId: row.external_product_id,
                                })
                              }
                              onKeyDown={(e) => {
                                if (e.key === "Enter" || e.key === " ") {
                                  e.preventDefault();
                                  setDrawerTarget({
                                    locationId: row.location_id,
                                    productId: row.external_product_id,
                                  });
                                }
                              }}
                              className="cursor-pointer transition-colors hover:bg-neutral/70 focus-visible:bg-neutral/70 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary"
                              data-testid={`balance-row-${row.location_code}-${row.external_product_id}`}
                            >
                              <td className="px-3 py-3">
                                <p className="font-medium text-on-surface">
                                  {row.location_name}
                                </p>
                                {row.location_code &&
                                row.location_code.replace(/_/g, " ").toLowerCase() !==
                                  row.location_name.trim().toLowerCase() ? (
                                  <p className="font-mono text-xs text-text-muted">
                                    {row.location_code}
                                  </p>
                                ) : null}
                              </td>
                              <td className="px-3 py-3">
                                <p className="font-medium text-on-surface">
                                  {row.product_name}
                                </p>
                                <p className="font-mono text-xs text-text-muted">
                                  {row.external_product_id} · {row.category}
                                </p>
                              </td>
                              <td className="px-3 py-3 text-right font-mono text-text-secondary tabular-nums">
                                {formatNumberVi(row.opening_quantity)}
                              </td>
                              <td className="px-3 py-3 text-right font-mono text-text-secondary tabular-nums">
                                {formatSignedDeltaVi(row.posted_movements_net)}
                              </td>
                              <td className="px-3 py-3 text-right font-mono text-base font-bold text-on-surface tabular-nums">
                                {formatNumberVi(row.sellable_quantity)}
                              </td>
                              <td className="px-3 py-3 text-right font-mono text-xs tabular-nums">
                                <span className="text-secondary">
                                  +{formatNumberVi(row.inbound_in_transit_quantity)}
                                </span>{" "}
                                /{" "}
                                <span className="text-warning-text">
                                  -{formatNumberVi(row.outbound_in_transit_quantity)}
                                </span>
                                {(row.pending_po_inbound_quantity ?? 0) > 0 ? (
                                  <p
                                    className="mt-0.5 text-[11px] font-medium text-primary"
                                    data-testid={`balance-pending-po-${row.location_code}-${row.external_product_id}`}
                                  >
                                    Chờ mua: +{formatNumberVi(row.pending_po_inbound_quantity ?? 0)}
                                  </p>
                                ) : null}
                              </td>
                              <td className="px-3 py-3 text-right font-mono text-text-muted tabular-nums">
                                {row.reorder_level !== null
                                  ? formatNumberVi(row.reorder_level)
                                  : "—"}
                              </td>
                              <td className="px-3 py-3 whitespace-nowrap">
                                <Badge variant={stMeta.variant} className="whitespace-nowrap">
                                  {stMeta.label}
                                </Badge>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>

                  {/* Mobile cards */}
                  <div className="space-y-2.5 md:hidden">
                    {balancesData.items.map((row) => {
                      const stMeta = getBalanceStockStatusMeta(row.stock_status);
                      return (
                        <button
                          key={`${row.location_id}-${row.product_id}`}
                          type="button"
                          onClick={() =>
                            setDrawerTarget({
                              locationId: row.location_id,
                              productId: row.external_product_id,
                            })
                          }
                          className="w-full rounded-xl border border-border bg-surface p-3.5 text-left transition-colors hover:bg-neutral"
                        >
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <p className="truncate font-semibold text-on-surface">
                                {row.product_name}
                              </p>
                              <p className="text-xs text-text-muted">
                                {row.location_name} · {row.external_product_id}
                              </p>
                            </div>
                            <Badge variant={stMeta.variant} className="shrink-0 whitespace-nowrap">
                              {stMeta.label}
                            </Badge>
                          </div>
                          <div className="mt-2.5 grid grid-cols-3 gap-2 text-xs tabular-nums">
                            <div>
                              <p className="text-text-muted">Khả dụng</p>
                              <p className="font-mono font-bold text-on-surface">
                                {formatNumberVi(row.sellable_quantity)}
                              </p>
                            </div>
                            <div>
                              <p className="text-text-muted">Đang đến / Chờ mua</p>
                              <p className="font-mono font-semibold text-secondary">
                                +{formatNumberVi(row.inbound_in_transit_quantity)}
                                {(row.pending_po_inbound_quantity ?? 0) > 0
                                  ? ` · Mua +${formatNumberVi(row.pending_po_inbound_quantity ?? 0)}`
                                  : ""}
                              </p>
                            </div>
                            <div>
                              <p className="text-text-muted">Mở / Phát sinh</p>
                              <p className="font-mono text-text-secondary">
                                {formatNumberVi(row.opening_quantity)} (
                                {formatSignedDeltaVi(row.posted_movements_net)})
                              </p>
                            </div>
                          </div>
                        </button>
                      );
                    })}
                  </div>

                  {/* Pagination */}
                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3 text-xs text-text-secondary">
                    <span className="tabular-nums">
                      Hiển thị trang {formatNumberVi(balancesData.page)} /{" "}
                      {formatNumberVi(Math.max(1, balancesData.total_pages))} · Tổng{" "}
                      {formatNumberVi(balancesData.total)} dòng số dư
                    </span>
                    <div className="flex items-center gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={balancePage <= 1}
                        onClick={() => setBalancePage((p) => Math.max(1, p - 1))}
                      >
                        <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                        <span>Trước</span>
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={balancePage >= balancesData.total_pages}
                        onClick={() => setBalancePage((p) => p + 1)}
                      >
                        <span>Sau</span>
                        <ChevronRight className="h-4 w-4" aria-hidden="true" />
                      </Button>
                    </div>
                  </div>
                </>
              )}
            </div>
          ) : activeTab === "movements" && movementsData ? (
            <div className="space-y-4">
              <div className="grid grid-cols-1 items-center gap-2.5 md:grid-cols-3">
                <select
                  value={mvLocationId}
                  onChange={(e) => {
                    setMvLocationId(e.target.value);
                    setMvPage(1);
                  }}
                  aria-label="Lọc sổ cái theo địa điểm"
                  className="h-9 rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface"
                >
                  <option value="">Tất cả địa điểm</option>
                  {locations.map((loc) => (
                    <option key={loc.location_id} value={loc.location_id}>
                      {loc.location_name}
                    </option>
                  ))}
                </select>

                <select
                  value={mvType}
                  onChange={(e) => {
                    setMvType(e.target.value as StockLedgerMovementType | "");
                    setMvPage(1);
                  }}
                  aria-label="Lọc theo loại nghiệp vụ"
                  className="h-9 rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface"
                >
                  <option value="">Tất cả loại phát sinh</option>
                  <option value="OPENING_CUTOVER">Mở sổ đầu kỳ</option>
                  <option value="SALE_ISSUE">Xuất bán hàng (đơn bán mới)</option>
                  <option value="CUSTOMER_RETURN_RESTOCK">Nhập lại hàng khách trả</option>
                  <option value="CUSTOMER_RETURN_DAMAGED_IN">Nhận hàng khách trả hỏng</option>
                  <option value="CUSTOMER_RETURN_DAMAGE_WRITEOFF">Xuất hủy hàng khách trả lỗi</option>
                  <option value="PURCHASE_RECEIPT">Nhập mua nhà cung cấp</option>
                  <option value="VENDOR_RETURN_OUT">Xuất trả nhà cung cấp</option>
                  <option value="TRANSFER_OUT">Xuất chuyển kho</option>
                  <option value="TRANSFER_IN">Nhận chuyển kho</option>
                  <option value="TRANSFER_RETURN_IN">Hoàn trả kho xuất</option>
                  <option value="STOCKTAKE_GAIN">Kiểm kê thừa</option>
                  <option value="STOCKTAKE_LOSS">Kiểm kê thiếu</option>
                  <option value="DAMAGE_LOSS">Xuất hủy hư hỏng</option>
                  <option value="DISCREPANCY_IN">Bù chênh lệch tăng</option>
                  <option value="DISCREPANCY_OUT">Xuất chênh lệch giảm</option>
                  <option value="REVERSAL_IN">Đảo bút toán (tăng)</option>
                  <option value="REVERSAL_OUT">Đảo bút toán (giảm)</option>
                </select>

                <input
                  type="search"
                  value={mvProductCode}
                  onChange={(e) => {
                    setMvProductCode(e.target.value);
                    setMvPage(1);
                  }}
                  placeholder="Lọc theo mã sản phẩm (ví dụ SP-001)..."
                  aria-label="Lọc sổ cái theo mã sản phẩm"
                  className="h-9 rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface"
                />
              </div>

              {movementsData.items.length === 0 ? (
                <p className="rounded-xl border border-dashed border-border p-8 text-center text-xs text-text-muted">
                  Chưa có dòng phát sinh sổ cái phù hợp điều kiện lọc.
                </p>
              ) : (
                <>
                  <div className="hidden overflow-x-auto md:block">
                    <table
                      className="min-w-full divide-y divide-border text-left text-xs"
                      data-testid="inv-movements-table"
                    >
                      <thead className="bg-surface-subtle font-semibold text-text-secondary">
                        <tr>
                          <th className="px-3 py-2.5">Thời điểm</th>
                          <th className="px-3 py-2.5">Địa điểm</th>
                          <th className="px-3 py-2.5">Sản phẩm</th>
                          <th className="px-3 py-2.5">Nghiệp vụ</th>
                          <th className="px-3 py-2.5">Chứng từ</th>
                          <th className="px-3 py-2.5 text-right">Trước</th>
                          <th className="px-3 py-2.5 text-right">Biến động</th>
                          <th className="px-3 py-2.5 text-right">Sau</th>
                          <th className="px-3 py-2.5">Diễn giải</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {movementsData.items.map((mv) => {
                          const mvMeta = getMovementTypeMeta(mv.movement_type);
                          return (
                            <tr
                              key={mv.ledger_entry_id}
                              className="hover:bg-neutral/50"
                            >
                              <td className="px-3 py-2.5 text-text-muted tabular-nums">
                                {formatDateTimeVi(mv.occurred_at)}
                              </td>
                              <td className="px-3 py-2.5 font-medium text-on-surface">
                                {mv.location_name}
                              </td>
                              <td className="px-3 py-2.5">
                                <p className="font-medium text-on-surface">
                                  {mv.product_name}
                                </p>
                                <p className="font-mono text-[11px] text-text-muted">
                                  {mv.external_product_id}
                                </p>
                              </td>
                              <td className="px-3 py-2.5 whitespace-nowrap">
                                <Badge variant={mvMeta.variant} className="whitespace-nowrap">
                                  {mvMeta.label}
                                </Badge>
                              </td>
                              <td className="px-3 py-2.5 font-mono font-semibold text-on-surface">
                                {mv.reference_code}
                              </td>
                              <td className="px-3 py-2.5 text-right font-mono tabular-nums">
                                {formatNumberVi(mv.quantity_before)}
                              </td>
                              <td className="px-3 py-2.5 text-right font-mono font-bold tabular-nums">
                                {formatSignedDeltaVi(mv.quantity_delta)}
                              </td>
                              <td className="px-3 py-2.5 text-right font-mono font-semibold tabular-nums">
                                {formatNumberVi(mv.quantity_after)}
                              </td>
                              <td className="max-w-xs truncate px-3 py-2.5 text-text-secondary">
                                {mv.reason}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>

                  <div className="space-y-2 md:hidden">
                    {movementsData.items.map((mv) => {
                      const mvMeta = getMovementTypeMeta(mv.movement_type);
                      return (
                        <div
                          key={mv.ledger_entry_id}
                          className="rounded-xl border border-border bg-surface p-3 text-xs"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-1.5">
                            <Badge variant={mvMeta.variant}>{mvMeta.label}</Badge>
                            <span className="font-mono font-bold text-on-surface tabular-nums">
                              {formatSignedDeltaVi(mv.quantity_delta)} (còn{" "}
                              {formatNumberVi(mv.quantity_after)})
                            </span>
                          </div>
                          <p className="mt-1.5 font-medium text-on-surface">
                            {mv.product_name} · {mv.location_name}
                          </p>
                          <p className="mt-0.5 text-text-secondary">{mv.reason}</p>
                          <p className="mt-1 text-[11px] text-text-muted tabular-nums">
                            {mv.reference_code} ·{" "}
                            {formatDateTimeVi(mv.occurred_at)}
                          </p>
                        </div>
                      );
                    })}
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3 text-xs text-text-secondary">
                    <span className="tabular-nums">
                      Trang {formatNumberVi(movementsData.page)} /{" "}
                      {formatNumberVi(Math.max(1, movementsData.total_pages))} · Tổng{" "}
                      {formatNumberVi(movementsData.total)} bút toán
                    </span>
                    <div className="flex items-center gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={mvPage <= 1}
                        onClick={() => setMvPage((p) => Math.max(1, p - 1))}
                      >
                        <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                        <span>Trước</span>
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={mvPage >= movementsData.total_pages}
                        onClick={() => setMvPage((p) => p + 1)}
                      >
                        <span>Sau</span>
                        <ChevronRight className="h-4 w-4" aria-hidden="true" />
                      </Button>
                    </div>
                  </div>
                </>
              )}
            </div>
          ) : activeTab === "transfers" ? (
            <InventoryTransfersTab
              canAdjust={canAdjust}
              locations={locations}
              balances={balancesData?.items ?? []}
              transfers={transfers}
              onRefreshAll={loadWorkspaceAndOps}
            />
          ) : (
            <InventoryStocktakesDocsTab
              canAdjust={canAdjust}
              isSystemScope={isSystemScope}
              locations={locations}
              balances={balancesData?.items ?? []}
              stocktakes={stocktakes}
              documents={documents}
              cutoverData={cutoverData}
              reconcileData={reconcileData}
              onRefreshAll={loadWorkspaceAndOps}
            />
          )}
        </CardContent>
      </Card>

      <InventoryBalanceDrawer
        locationId={drawerTarget?.locationId ?? null}
        productId={drawerTarget?.productId ?? null}
        onClose={() => setDrawerTarget(null)}
      />
    </div>
  );
}
