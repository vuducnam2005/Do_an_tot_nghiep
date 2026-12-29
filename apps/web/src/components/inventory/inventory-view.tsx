"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { MoreHorizontal, RefreshCw } from "lucide-react";
import { formatStockoutRateVi } from "@/components/inventory/inventory-helpers";
import { StockBalancesList } from "@/components/inventory/stock-balances-list";
import { StockMovementsList } from "@/components/inventory/stock-movements-list";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { FilterBar } from "@/components/ui/filter-bar";
import { KpiTile } from "@/components/ui/kpi-tile";
import { PageTabs } from "@/components/ui/page-tabs";
import { Pager } from "@/components/ui/pager";
import { HelpPopover, Popover } from "@/components/ui/popover";
import { FILTER_CONTROL } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";

const InventoryBalanceDrawer = dynamic(
  () =>
    import("@/components/inventory/inventory-balance-drawer").then(
      (m) => m.InventoryBalanceDrawer,
    ),
  { ssr: false },
);
const InventoryStocktakesDocsTab = dynamic(
  () =>
    import("@/components/inventory/inventory-stocktakes-docs-tab").then(
      (m) => m.InventoryStocktakesDocsTab,
    ),
  { loading: () => <Skeleton className="h-72 rounded-xl" /> },
);
const InventoryTransfersTab = dynamic(
  () =>
    import("@/components/inventory/inventory-transfers-tab").then(
      (m) => m.InventoryTransfersTab,
    ),
  { loading: () => <Skeleton className="h-72 rounded-xl" /> },
);
const InventoryLotsTab = dynamic(
  () =>
    import("@/components/inventory/inventory-lots-tab").then(
      (m) => m.InventoryLotsTab,
    ),
  { loading: () => <Skeleton className="h-72 rounded-xl" /> },
);
import {
  downloadInventoryXlsx,
  fetchCutoverStatus,
  fetchStockAdjustmentDocs,
  fetchStockBalances,
  fetchStockMovements,
  fetchStockReconciliation,
  fetchStocktakes,
  fetchStockTransfers,
  fetchStockWorkspace,
} from "@/lib/api/client";
import { recallAnswer, rememberAnswer } from "@/lib/api/runtime-cache";
import { formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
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

type InventoryTabKey = "balances" | "movements" | "transfers" | "operations" | "lots";

function parseTabParam(raw: string | null): InventoryTabKey {
  if (
    raw === "balances" ||
    raw === "movements" ||
    raw === "transfers" ||
    raw === "operations" ||
    raw === "lots"
  ) {
    return raw;
  }
  if (raw === "stocktakes") {
    return "operations";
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

const MENU_ITEM =
  "flex w-full cursor-pointer rounded-lg px-2.5 py-2 text-left text-sm text-on-surface hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-default disabled:opacity-50";

const MOVEMENT_TYPES: readonly { value: StockLedgerMovementType; label: string }[] = [
  { value: "SALE_ISSUE", label: "Bán hàng" },
  { value: "PURCHASE_RECEIPT", label: "Nhập mua" },
  { value: "TRANSFER_OUT", label: "Xuất chuyển kho" },
  { value: "TRANSFER_IN", label: "Nhận chuyển kho" },
  { value: "TRANSFER_RETURN_IN", label: "Hoàn về kho xuất" },
  { value: "CUSTOMER_RETURN_RESTOCK", label: "Khách trả, bán lại được" },
  { value: "CUSTOMER_RETURN_DAMAGED_IN", label: "Khách trả, hàng hỏng" },
  { value: "CUSTOMER_RETURN_DAMAGE_WRITEOFF", label: "Hủy hàng khách trả" },
  { value: "VENDOR_RETURN_OUT", label: "Trả nhà cung cấp" },
  { value: "STOCKTAKE_GAIN", label: "Kiểm kê thừa" },
  { value: "STOCKTAKE_LOSS", label: "Kiểm kê thiếu" },
  { value: "DAMAGE_LOSS", label: "Hủy hàng hỏng" },
  { value: "DISCREPANCY_IN", label: "Bù chênh lệch tăng" },
  { value: "DISCREPANCY_OUT", label: "Bù chênh lệch giảm" },
  { value: "REVERSAL_IN", label: "Đảo phiếu, tăng" },
  { value: "REVERSAL_OUT", label: "Đảo phiếu, giảm" },
  { value: "OPENING_CUTOVER", label: "Mở sổ đầu kỳ" },
];

interface InventoryViewProps {
  canAdjust: boolean;
  isSystemScope: boolean;
  canViewCost?: boolean;
}

export function InventoryView({
  canAdjust,
  isSystemScope,
  canViewCost = false,
}: InventoryViewProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();

  const [activeTab, setActiveTab] = useState<InventoryTabKey>(() =>
    parseTabParam(searchParams.get("tab")),
  );
  const initialQ = searchParams.get("q")?.trim() ?? "";
  const initialProductId = searchParams.get("product_id")?.trim() ?? "";
  const initialLocId = searchParams.get("location_id")?.trim() ?? "";

  const [searchText, setSearchText] = useState(initialQ || initialProductId);
  const [debouncedSearchText, setDebouncedSearchText] = useState(
    initialQ || initialProductId,
  );
  const [selectedLocationId, setSelectedLocationId] = useState<string>(initialLocId);
  const [selectedCategory, setSelectedCategory] = useState<string>(
    () => searchParams.get("category")?.trim() ?? "",
  );
  const [stockLevel, setStockLevel] = useState<LedgerStockLevelFilter>(() =>
    parseStockLevelParam(searchParams.get("stock_level")),
  );
  const [balancePage, setBalancePage] = useState(1);
  const [exportingXlsx, setExportingXlsx] = useState(false);

  const [mvLocationId, setMvLocationId] = useState(initialLocId);
  const [mvProductCode, setMvProductCode] = useState(initialProductId || initialQ);
  const [debouncedMvProductCode, setDebouncedMvProductCode] = useState(
    initialProductId || initialQ,
  );
  const [mvType, setMvType] = useState<StockLedgerMovementType | "">("");
  const [mvPage, setMvPage] = useState(1);

  useEffect(() => {
    const t = window.setTimeout(() => {
      setDebouncedSearchText(searchText.trim());
    }, 180);
    return () => window.clearTimeout(t);
  }, [searchText]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      setDebouncedMvProductCode(mvProductCode.trim());
    }, 180);
    return () => window.clearTimeout(t);
  }, [mvProductCode]);

  const [loadedBalancesKey, setLoadedBalancesKey] = useState<string | null>(null);
  const [loadedMovementsKey, setLoadedMovementsKey] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  // Opened again, the page starts from its last figures while the new ones load
  const [workspace, setWorkspace] = useState(() => recallAnswer<StockWorkspaceResponse>("inventory-workspace"));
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

  const abortRef = useRef<AbortController | null>(null);
  const balancesAbortRef = useRef<AbortController | null>(null);
  const movementsAbortRef = useRef<AbortController | null>(null);
  const workspaceLoadedRef = useRef(false);
  const transfersLoadedRef = useRef(false);
  const operationsLoadedRef = useRef(false);
  const [refreshTick, setRefreshTick] = useState(0);

  const loadWorkspaceAndOps = useCallback(async () => {
    transfersLoadedRef.current = false;
    operationsLoadedRef.current = false;
    setRefreshTick((v) => v + 1);
  }, []);

  useRealtimeDomains(
    [
      "inventory",
      "products_pricing",
      "sales",
      "commerce_orders",
      "purchasing_finance",
      "org_ops",
    ],
    () => {
      void loadWorkspaceAndOps();
    },
    { debounceMs: 300 },
  );

  // Workspace summary + tab-specific operational payloads (lazy-loaded by activeTab instead of firing all 8 endpoints on every filter change)
  useEffect(() => {
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    const needWorkspace = !workspaceLoadedRef.current || refreshTick > 0;
    const needTransfers =
      activeTab === "transfers" && (!transfersLoadedRef.current || refreshTick > 0);
    const needOperations =
      activeTab === "operations" && (!operationsLoadedRef.current || refreshTick > 0);

    if (!needWorkspace && !needTransfers && !needOperations) {
      return () => controller.abort();
    }

    let cancelled = false;
    void (async () => {
      try {
        const tasks: Promise<void>[] = [];
        if (needWorkspace) {
          tasks.push(
            fetchStockWorkspace(controller.signal).then((wsRes) => {
              if (!cancelled && !controller.signal.aborted) {
                workspaceLoadedRef.current = true;
                rememberAnswer("inventory-workspace", wsRes);
                setWorkspace(wsRes);
              }
            }),
          );
        }
        if (needTransfers) {
          tasks.push(
            fetchStockTransfers(controller.signal).then((trfRes) => {
              if (!cancelled && !controller.signal.aborted) {
                transfersLoadedRef.current = true;
                setTransfers(trfRes.items);
              }
            }),
          );
        }
        if (needOperations) {
          tasks.push(
            Promise.all([
              fetchStocktakes(controller.signal),
              fetchStockAdjustmentDocs(undefined, controller.signal),
              fetchCutoverStatus(controller.signal),
              fetchStockReconciliation(controller.signal),
            ]).then(([stkRes, docRes, cutRes, recRes]) => {
              if (!cancelled && !controller.signal.aborted) {
                operationsLoadedRef.current = true;
                setStocktakes(stkRes.items);
                setDocuments(docRes.items);
                setCutoverData(cutRes);
                setReconcileData(recRes);
              }
            }),
          );
        }
        await Promise.all(tasks);
      } catch (error) {
        if (
          cancelled ||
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
      }
    })();

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [activeTab, refreshTick]);

  const balancesQueryKey = `${debouncedSearchText}|${selectedLocationId}|${selectedCategory}|${stockLevel}|${balancePage}|${refreshTick}`;
  const lastBalances =
    loadedBalancesKey === balancesQueryKey
      ? null
      : recallAnswer<StockBalancesListResponse>(`inventory-balances|${balancesQueryKey}`);
  const balances = lastBalances ?? balancesData;
  const movementsQueryKey = `${mvLocationId}|${debouncedMvProductCode}|${mvType}|${mvPage}|${refreshTick}`;
  const loading =
    activeTab === "movements"
      ? loadedMovementsKey !== movementsQueryKey
      : activeTab === "balances"
        ? loadedBalancesKey !== balancesQueryKey && lastBalances === null
        : workspace === null;

  // Dedicated Balances query (also provides selector items for transfers/operations tabs when needed)
  useEffect(() => {
    if (activeTab === "movements" && balancesData !== null && refreshTick === 0) {
      return;
    }
    balancesAbortRef.current?.abort();
    const controller = new AbortController();
    balancesAbortRef.current = controller;
    const targetKey = balancesQueryKey;
    fetchStockBalances(
      {
        q: debouncedSearchText || undefined,
        locationId: selectedLocationId || undefined,
        category: selectedCategory || undefined,
        stockLevel,
        page: balancePage,
        pageSize: 20,
      },
      controller.signal,
    )
      .then((balRes) => {
        if (!controller.signal.aborted) {
          rememberAnswer(`inventory-balances|${targetKey}`, balRes);
          setBalancesData(balRes);
          setErrorMsg("");
        }
      })
      .catch((error) => {
        if (
          controller.signal.aborted ||
          (error instanceof DOMException && error.name === "AbortError")
        ) {
          return;
        }
        setErrorMsg(
          formatUserFacingError(error, "Không thể tải tồn kho theo địa điểm lúc này."),
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadedBalancesKey(targetKey);
        }
      });

    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, balancesQueryKey]);

  // Dedicated Ledger Movements query (only runs when viewing the movements tab)
  useEffect(() => {
    if (activeTab !== "movements") {
      return;
    }
    movementsAbortRef.current?.abort();
    const controller = new AbortController();
    movementsAbortRef.current = controller;
    const targetKey = movementsQueryKey;
    fetchStockMovements(
      {
        locationId: mvLocationId || undefined,
        productId: debouncedMvProductCode || undefined,
        movementType: mvType,
        page: mvPage,
        pageSize: 25,
      },
      controller.signal,
    )
      .then((mvRes) => {
        if (!controller.signal.aborted) {
          setMovementsData(mvRes);
          setErrorMsg("");
        }
      })
      .catch((error) => {
        if (
          controller.signal.aborted ||
          (error instanceof DOMException && error.name === "AbortError")
        ) {
          return;
        }
        setErrorMsg(
          formatUserFacingError(error, "Không thể tải sổ cái nhập xuất lúc này."),
        );
      })
      .finally(() => {
        if (!controller.signal.aborted) {
          setLoadedMovementsKey(targetKey);
        }
      });

    return () => controller.abort();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeTab, movementsQueryKey]);

  const handleTabChange = (nextTab: InventoryTabKey) => {
    setActiveTab(nextTab);
    const params = new URLSearchParams(searchParams.toString());
    params.set("tab", nextTab);
    router.replace(`${pathname}?${params.toString()}`, { scroll: false });
  };

  const locations = workspace?.locations ?? [];
  const list = activeTab === "balances" ? balances : activeTab === "movements" ? movementsData : null;
  const show = (value: number | undefined) => (value === undefined ? "—" : formatNumberVi(value));
  const transferCount = transfers.length || (workspace?.active_transfers_count ?? 0);
  const focusLevel = (level: LedgerStockLevelFilter) => {
    handleTabChange("balances");
    setStockLevel((current) => (current === level ? "ALL" : level));
    setBalancePage(1);
  };

  const exportXlsx = async () => {
    if (exportingXlsx) return;
    setExportingXlsx(true);
    setErrorMsg("");
    try {
      const { blob, filename } = await downloadInventoryXlsx({
        q: debouncedSearchText || undefined,
        locationId: selectedLocationId || undefined,
        category: selectedCategory || undefined,
        stockLevel,
      });
      const url = window.URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = url;
      anchor.download = filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.URL.revokeObjectURL(url);
    } catch (error) {
      setErrorMsg(formatUserFacingError(error, "Không thể xuất tệp Excel tồn kho lúc này."));
    } finally {
      setExportingXlsx(false);
    }
  };

  const search = (value: string, onValue: (next: string) => void, testId: string) => (
    <input
      type="search"
      value={value}
      onChange={(event) => onValue(event.target.value)}
      placeholder="Tìm tên hoặc mã sản phẩm"
      aria-label="Tìm sản phẩm"
      data-testid={testId}
      className={cn(FILTER_CONTROL, "w-full placeholder:text-text-muted")}
    />
  );
  const locationSelect = (
    value: string,
    onValue: (next: string) => void,
    stacked: boolean,
    testId?: string,
  ) => (
    <select
      value={value}
      onChange={(event) => onValue(event.target.value)}
      aria-label="Chi nhánh"
      data-testid={testId}
      className={cn(FILTER_CONTROL, stacked ? "w-full" : "min-w-0 flex-1")}
    >
      <option value="">Tất cả chi nhánh</option>
      {locations.map((item) => (
        <option key={item.location_id} value={item.location_id}>
          {item.location_name}
        </option>
      ))}
    </select>
  );

  return (
    <div className="min-w-0 space-y-4" data-testid="inventory-workspace-root">
      <PageTabs
        label="Sổ kho"
        tabs={[
          { id: "balances", label: "Tồn kho", testId: "inv-tab-balances" },
          { id: "movements", label: "Lịch sử nhập xuất", testId: "inv-tab-movements" },
          {
            id: "transfers",
            label: `Chuyển kho${transferCount ? ` (${formatNumberVi(transferCount)})` : ""}`,
            testId: "inv-tab-transfers",
          },
          { id: "operations", label: "Kiểm kê", testId: "inv-tab-operations" },
          { id: "lots", label: "Lô & hạn dùng", testId: "inv-tab-lots" },
        ]}
        active={activeTab}
        onSelect={handleTabChange}
      >
        {workspace && !workspace.ledger_active ? (
          <Badge variant="warning" className="whitespace-nowrap">
            Chưa mở sổ kho
          </Badge>
        ) : null}
        <Button
          variant="ghost"
          size="icon"
          aria-label="Tải lại"
          data-testid="inventory-refresh-btn"
          disabled={loading}
          onClick={() => void loadWorkspaceAndOps()}
        >
          <RefreshCw
            className={cn("h-4 w-4", loading && "motion-safe:animate-spin")}
            aria-hidden="true"
          />
        </Button>
        <Popover
          label="Thao tác khác"
          trigger={<MoreHorizontal className="h-4 w-4" aria-hidden="true" />}
          triggerClassName="h-9 w-9 text-on-surface hover:bg-surface-subtle"
          panelClassName="w-56 p-1.5"
        >
          {(close) => (
            <>
              <button
                type="button"
                data-testid="inventory-export-xlsx-btn"
                disabled={exportingXlsx}
                onClick={() => {
                  close();
                  void exportXlsx();
                }}
                className={MENU_ITEM}
              >
                Xuất Excel tồn kho
              </button>
              <Link
                href="/purchasing"
                prefetch={false}
                data-testid="inventory-to-purchasing-link"
                className={MENU_ITEM}
              >
                Mua hàng
              </Link>
              <Link href="/products" prefetch={false} className={MENU_ITEM}>
                Danh mục sản phẩm
              </Link>
            </>
          )}
        </Popover>
      </PageTabs>

      {activeTab === "balances" || activeTab === "movements" ? (
        <section
          aria-label="Tổng quan tồn kho"
          className="grid grid-cols-2 gap-3 lg:grid-cols-4"
        >
          <KpiTile
            tone="primary"
            testId="inv-kpi-sellable"
            label="Bán được ngay"
            value={show(workspace?.total_sellable_units)}
            help={
              workspace ? (
                <HelpPopover label="Cách tính hàng bán được" align="start">
                  <p>Tại chỗ: {formatNumberVi(workspace.total_on_hand_units)}</p>
                  <p>Đã giữ cho khách: {formatNumberVi(workspace.total_reserved_units)}</p>
                  <p>Cách ly: {formatNumberVi(workspace.total_quarantined_units ?? 0)}</p>
                  <p>Hết hạn: {formatNumberVi(workspace.total_expired_units ?? 0)}</p>
                  <p>Tính cả hàng đang chuyển: {formatNumberVi(workspace.total_owned_units)}</p>
                </HelpPopover>
              ) : null
            }
          />
          <KpiTile
            tone="danger"
            testId="inv-kpi-stockout"
            label="Hết hàng"
            value={show(workspace?.out_of_stock_pairs_count)}
            chip={
              workspace?.out_of_stock_pairs_count
                ? formatStockoutRateVi(workspace.stockout_rate_pct)
                : null
            }
            active={activeTab === "balances" && stockLevel === "OUT_OF_STOCK"}
            onClick={() => focusLevel("OUT_OF_STOCK")}
          />
          <KpiTile
            tone="warning"
            label="Sắp hết"
            value={show(workspace?.low_stock_pairs_count)}
            active={activeTab === "balances" && stockLevel === "LOW_STOCK"}
            onClick={() => focusLevel("LOW_STOCK")}
          />
          <KpiTile
            tone="teal"
            testId="inv-kpi-in-transit"
            label="Đang chuyển"
            value={show(workspace?.total_inbound_in_transit_units)}
            chip={
              workspace?.active_transfers_count
                ? `${formatNumberVi(workspace.active_transfers_count)} phiếu`
                : null
            }
            onClick={() => handleTabChange("transfers")}
          />
        </section>
      ) : null}

      {activeTab === "balances" ? (
        <FilterBar
          testId="inv-filters"
          lead={search(
            searchText,
            (next) => {
              setSearchText(next);
              setBalancePage(1);
            },
            "inv-balance-search",
          )}
          main={(stacked) => (
            <>
              {locationSelect(
                selectedLocationId,
                (next) => {
                  setSelectedLocationId(next);
                  setBalancePage(1);
                },
                stacked,
                "inv-balance-location-filter",
              )}
              <select
                value={stockLevel}
                onChange={(event) => {
                  setStockLevel(event.target.value as LedgerStockLevelFilter);
                  setBalancePage(1);
                }}
                aria-label="Mức tồn"
                data-testid="inv-balance-level-filter"
                className={cn(FILTER_CONTROL, stacked ? "w-full" : "min-w-0 flex-1")}
              >
                <option value="ALL">Mọi mức tồn</option>
                <option value="IN_STOCK">Còn hàng</option>
                <option value="LOW_STOCK">Sắp hết</option>
                <option value="OUT_OF_STOCK">Hết hàng</option>
                <option value="IN_TRANSIT">Đang chuyển</option>
              </select>
            </>
          )}
          chips={
            selectedCategory
              ? [
                  {
                    key: "category",
                    label: selectedCategory,
                    onClear: () => {
                      setSelectedCategory("");
                      setBalancePage(1);
                    },
                  },
                ]
              : []
          }
          activeCount={Number(Boolean(selectedLocationId)) + Number(stockLevel !== "ALL")}
        />
      ) : activeTab === "movements" ? (
        <FilterBar
          testId="inv-movement-filters"
          lead={search(
            mvProductCode,
            (next) => {
              setMvProductCode(next);
              setMvPage(1);
            },
            "inv-movement-search",
          )}
          main={(stacked) => (
            <>
              {locationSelect(
                mvLocationId,
                (next) => {
                  setMvLocationId(next);
                  setMvPage(1);
                },
                stacked,
              )}
              <select
                value={mvType}
                onChange={(event) => {
                  setMvType(event.target.value as StockLedgerMovementType | "");
                  setMvPage(1);
                }}
                aria-label="Loại nhập xuất"
                className={cn(FILTER_CONTROL, stacked ? "w-full" : "min-w-0 flex-1")}
              >
                <option value="">Mọi loại nhập xuất</option>
                {MOVEMENT_TYPES.map((item) => (
                  <option key={item.value} value={item.value}>
                    {item.label}
                  </option>
                ))}
              </select>
            </>
          )}
          activeCount={Number(Boolean(mvLocationId)) + Number(Boolean(mvType))}
        />
      ) : null}

      {errorMsg ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-danger-border bg-danger-bg px-4 py-3 text-sm text-danger-text"
        >
          {errorMsg}
          <Button variant="outline" size="sm" onClick={() => void loadWorkspaceAndOps()}>
            Thử lại
          </Button>
        </div>
      ) : activeTab === "transfers" ? (
        <InventoryTransfersTab
          canAdjust={canAdjust}
          isSystemScope={isSystemScope}
          locations={locations}
          balances={balancesData?.items ?? []}
          transfers={transfers}
          focusTransferId={searchParams.get("transfer") ?? undefined}
          draft={(() => {
            const fromDecision = searchParams.get("fromDecision") === "1";
            const isNew = searchParams.get("new") === "1";
            const prefillProduct =
              searchParams.get("productId")?.trim() || initialProductId;
            if (!fromDecision && !isNew && !prefillProduct) return undefined;
            const parseNum = (key: string): number | null => {
              const raw = searchParams.get(key);
              if (raw === null || raw.trim() === "") return null;
              const n = Number(raw);
              return Number.isFinite(n) ? n : null;
            };
            const qtyRaw = parseNum("qty");
            return {
              fromDecision,
              sourceId: searchParams.get("sourceId")?.trim() ?? "",
              destinationId:
                searchParams.get("destinationId")?.trim() ||
                searchParams.get("to")?.trim() ||
                "",
              productId: prefillProduct,
              qty: qtyRaw !== null && qtyRaw > 0 ? Math.trunc(qtyRaw) : null,
              centralQty: parseNum("centralQty"),
              branchQty: parseNum("branchQty"),
              dailyRate: parseNum("dailyRate"),
            };
          })()}
          onRefreshAll={loadWorkspaceAndOps}
        />
      ) : activeTab === "lots" ? (
        <InventoryLotsTab
          canAdjust={canAdjust}
          canViewCost={canViewCost}
          locations={locations}
          balances={balancesData?.items ?? []}
          initialLocationId={selectedLocationId}
          initialQuery={initialProductId || initialQ}
          onRefreshAll={loadWorkspaceAndOps}
        />
      ) : activeTab === "operations" ? (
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
      ) : !list ? (
        <div className="space-y-3" aria-label="Đang tải dữ liệu sổ kho">
          <Skeleton className="h-14 w-full rounded-xl" />
          <Skeleton className="h-14 w-full rounded-xl" />
          <Skeleton className="h-14 w-full rounded-xl" />
        </div>
      ) : (
        <section
          aria-label={activeTab === "balances" ? "Tồn kho theo chi nhánh" : "Lịch sử nhập xuất"}
          className="rounded-xl border border-border bg-surface px-4 py-1 md:px-2"
        >
          {list.items.length === 0 ? (
            <p className="py-10 text-center text-sm text-text-secondary">
              Không có dòng nào phù hợp.
            </p>
          ) : activeTab === "balances" && balances ? (
            <StockBalancesList
              rows={balances.items}
              onOpen={(row) =>
                setDrawerTarget({
                  locationId: row.location_id,
                  productId: row.external_product_id,
                })
              }
            />
          ) : movementsData ? (
            <StockMovementsList items={movementsData.items} />
          ) : null}
          <Pager
            page={list.page}
            pages={list.total_pages}
            onPage={activeTab === "balances" ? setBalancePage : setMvPage}
          />
        </section>
      )}

      <InventoryBalanceDrawer
        locationId={drawerTarget?.locationId ?? null}
        productId={drawerTarget?.productId ?? null}
        canViewCost={canViewCost}
        onClose={() => setDrawerTarget(null)}
      />
    </div>
  );
}
