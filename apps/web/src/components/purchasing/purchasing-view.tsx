"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ArrowUpRight,
  Banknote,
  Building2,
  ChevronDown,
  Clock,
  CreditCard,
  Loader2,
  PackagePlus,
  Plus,
  ReceiptText,
  RefreshCw,
  Scale,
  Wallet,
  Warehouse,
} from "lucide-react";
import { CostHiddenNotice } from "@/components/finance/cost-hidden-notice";
import { OperatingCashflowStrip } from "@/components/purchasing/operating-cashflow-strip";
import { PurchasingOrderDrawer } from "@/components/purchasing/purchasing-order-drawer";
import { PurchasingOrdersTab } from "@/components/purchasing/purchasing-orders-tab";
import { PurchasingReceiptsReturnsTab } from "@/components/purchasing/purchasing-receipts-returns-tab";
import { PurchasingSuppliersTermsTab } from "@/components/purchasing/purchasing-suppliers-terms-tab";
import {
  QuickReceiptModal,
  type QuickReceiptPrefill,
} from "@/components/purchasing/quick-receipt-modal";
import { ReceiptPaymentModal } from "@/components/purchasing/receipt-payment-modal";
import {
  CASHFLOW_PERIOD_OPTIONS,
  getPaymentMethodLabelVi,
  getPaymentSettlementMeta,
  normalizePurchasingTab,
  PURCHASING_TABS,
  type PurchasingTab,
} from "@/components/purchasing/purchasing-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiClientError,
  fetchGoodsReceipts,
  fetchPurchaseCostSnapshots,
  fetchPurchaseOrders,
  fetchPurchasingCashflowSummary,
  fetchPurchasingWorkspace,
  fetchSupplierDisbursements,
  fetchSuppliers,
  fetchSupplierTerms,
  fetchVendorReturns,
} from "@/lib/api/client";
import { recallAnswer, rememberAnswer } from "@/lib/api/runtime-cache";
import {
  formatCompactVnd,
  formatCostVnd,
  formatCurrencyVnd,
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
  shortStoreName,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { cn } from "@/lib/utils";
import type {
  CashflowPeriodPreset,
  DisbursementPaymentMethod,
  GoodsReceiptItem,
  PurchaseCostSnapshotItem,
  PurchaseOrderItem,
  PurchasingCashflowSummaryResponse,
  PurchasingWorkspaceResponse,
  SupplierDisbursementItem,
  SupplierItem,
  SupplierProductTermItem,
  VendorReturnItem,
} from "@/types/purchasing";

interface PurchasingPayload {
  ws: PurchasingWorkspaceResponse | null;
  supRes: { items: SupplierItem[] };
  termRes: { items: SupplierProductTermItem[] };
  poRes: { items: PurchaseOrderItem[] };
  recRes: { items: GoodsReceiptItem[] };
  retRes: { items: VendorReturnItem[] };
  costRes: { items: PurchaseCostSnapshotItem[] };
  cashflow: PurchasingCashflowSummaryResponse | null;
  disbItems: SupplierDisbursementItem[];
}

const VN_DATE_FMT = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Asia/Ho_Chi_Minh",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

function toVietnamIsoDate(isoTimestamp: string): string {
  const dt = new Date(isoTimestamp);
  if (Number.isNaN(dt.getTime())) return isoTimestamp.slice(0, 10);
  return VN_DATE_FMT.format(dt);
}

function isAbortError(err: unknown): boolean {
  return (
    (err instanceof DOMException && err.name === "AbortError") ||
    (err instanceof Error && err.name === "AbortError")
  );
}

const MEMORY = "purchasing-v2";

interface PurchasingViewProps {
  canWrite: boolean;
  isSystemScope: boolean;
  canViewCost: boolean;
  canEditSellingPrice?: boolean;
}

type ReceiptDebtFilter = "ALL" | "OWED" | "PAID";
type SupplierSubTab = "orders" | "suppliers" | "costs";

export function PurchasingView({
  canWrite,
  isSystemScope,
  canViewCost,
  canEditSellingPrice = false,
}: PurchasingViewProps) {
  const searchParams = useSearchParams();

  const [activeTab, setActiveTab] = useState<PurchasingTab>(() =>
    normalizePurchasingTab(searchParams.get("tab")),
  );
  const [supplierSubTab, setSupplierSubTab] = useState<SupplierSubTab>(() => {
    const raw = (searchParams.get("tab") ?? "").toLowerCase();
    if (raw === "costs") return "costs";
    if (raw === "suppliers") return "suppliers";
    return "orders";
  });
  const [selectedPoId, setSelectedPoId] = useState<string | null>(() =>
    searchParams.get("poId"),
  );
  const [statusFilter, setStatusFilter] = useState<string>(
    () => searchParams.get("status") ?? "ALL",
  );
  const [locationFilter, setLocationFilter] = useState<string>(
    () => searchParams.get("locationId") ?? "",
  );
  const [supplierFilter, setSupplierFilter] = useState<string>(
    () => searchParams.get("supplierId") ?? "",
  );
  const [periodPreset, setPeriodPreset] = useState<Exclude<CashflowPeriodPreset, "all">>("30d");
  const [customStartDate, setCustomStartDate] = useState("");
  const [customEndDate, setCustomEndDate] = useState("");
  const [receiptDebtFilter, setReceiptDebtFilter] = useState<ReceiptDebtFilter>("ALL");
  const [disbMethodFilter, setDisbMethodFilter] = useState<DisbursementPaymentMethod | "">("");

  const [last] = useState(() => recallAnswer<PurchasingPayload>(MEMORY));
  const [workspace, setWorkspace] = useState<PurchasingWorkspaceResponse | null>(last?.ws ?? null);
  const [orders, setOrders] = useState<PurchaseOrderItem[]>(last?.poRes.items ?? []);
  const [suppliers, setSuppliers] = useState<SupplierItem[]>(last?.supRes.items ?? []);
  const [terms, setTerms] = useState<SupplierProductTermItem[]>(last?.termRes.items ?? []);
  const [receipts, setReceipts] = useState<GoodsReceiptItem[]>(last?.recRes.items ?? []);
  const [vendorReturns, setVendorReturns] = useState<VendorReturnItem[]>(last?.retRes.items ?? []);
  const [costSnapshots, setCostSnapshots] = useState<PurchaseCostSnapshotItem[]>(last?.costRes.items ?? []);
  const [cashflow, setCashflow] = useState<PurchasingCashflowSummaryResponse | null>(last?.cashflow ?? null);
  const [disbursements, setDisbursements] = useState<SupplierDisbursementItem[]>(last?.disbItems ?? []);

  const [loading, setLoading] = useState(last === null);
  const [cashflowLoading, setCashflowLoading] = useState(false);
  const [suppliersLoaded, setSuppliersLoaded] = useState(Boolean(last && last.supRes.items.length > 0));
  const [cashflowSyncNonce, setCashflowSyncNonce] = useState(0);
  const [termsLoaded, setTermsLoaded] = useState(Boolean(last && last.termRes.items.length > 0));
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [feedbackBanner, setFeedbackBanner] = useState<string | null>(null);
  const [breakdownOpen, setBreakdownOpen] = useState(false);
  const [openCreatePoNonce, setOpenCreatePoNonce] = useState(0);

  const [quickReceiptOpen, setQuickReceiptOpen] = useState(
    () => canWrite && canViewCost && searchParams.get("quickReceipt") === "1",
  );
  const [quickReceiptPrefill, setQuickReceiptPrefill] = useState<QuickReceiptPrefill | null>(
    () => {
      if (!canWrite || !canViewCost || searchParams.get("quickReceipt") !== "1") {
        return null;
      }
      const parseNum = (key: string): number | null => {
        const raw = searchParams.get(key);
        if (raw === null || raw.trim() === "") return null;
        const n = Number(raw);
        return Number.isFinite(n) ? n : null;
      };
      const qtyRaw = parseNum("qty");
      return {
        fromDecision: searchParams.get("fromDecision") === "1",
        locationId: searchParams.get("locationId") || null,
        productId: searchParams.get("productId") || null,
        qty: qtyRaw !== null && qtyRaw > 0 ? Math.trunc(qtyRaw) : null,
        supplierId: searchParams.get("supplierId") || null,
        unitCostVnd: parseNum("unitCost"),
        centralQty: parseNum("centralQty"),
        centralLocationId: searchParams.get("centralId") || null,
        branchQty: parseNum("branchQty"),
        dailyRate: parseNum("dailyRate"),
        transferFirstQty: parseNum("transferFirstQty"),
      };
    },
  );
  const [payingReceipt, setPayingReceipt] = useState<GoodsReceiptItem | null>(null);

  const buildCashflowParams = useCallback(() => {
    if (periodPreset === "custom" && customStartDate && customEndDate) {
      return {
        startDate: customStartDate,
        endDate: customEndDate,
        preset: "custom" as const,
        locationId: locationFilter || undefined,
      };
    }
    return {
      preset: periodPreset === "custom" ? ("30d" as const) : periodPreset,
      locationId: locationFilter || undefined,
    };
  }, [customEndDate, customStartDate, locationFilter, periodPreset]);

  // 1. Fast Period Cashflow + Disbursements loader (~150ms, decoupled from heavy catalog/terms, cancellable)
  useEffect(() => {
    if (!canViewCost) return;
    if (periodPreset === "custom" && (!customStartDate || !customEndDate)) {
      return;
    }
    const controller = new AbortController();
    let active = true;
    const cfParams = buildCashflowParams();

    fetchPurchasingCashflowSummary(cfParams, controller.signal)
      .then(async (cfRes) => {
        if (!active) return;
        setCashflow(cfRes);
        setCashflowLoading(false);
        setLoading(false);
        setErrorMessage(null);
        const disbRes = await fetchSupplierDisbursements(
          {
            startDate: cfRes.start_date,
            endDate: cfRes.end_date,
            locationId: locationFilter || undefined,
            limit: 150,
          },
          controller.signal,
        );
        if (!active) return;
        setDisbursements(disbRes.items);
      })
      .catch((err) => {
        if (!active || isAbortError(err)) return;
        setCashflowLoading(false);
        setErrorMessage(
          err instanceof ApiClientError
            ? formatUserFacingError(err.message)
            : "Không thể tải tổng hợp dòng tiền nhập hàng lúc này. Vui lòng thử lại.",
        );
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [buildCashflowParams, canViewCost, customEndDate, customStartDate, locationFilter, periodPreset]);

  // 2. Fast Core Operations loader (suppliers, orders, receipts, vendor returns, cost snapshots)
  // Does NOT re-run when changing period preset (Hôm nay / 7 ngày / 30 ngày / Tháng này).
  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    const loc = locationFilter || undefined;

    Promise.all([
      fetchSuppliers(undefined, controller.signal),
      fetchPurchaseOrders({ locationId: loc }, controller.signal),
      fetchGoodsReceipts({ locationId: loc }, controller.signal),
      fetchVendorReturns(undefined, controller.signal),
      fetchPurchaseCostSnapshots({ locationId: loc }, controller.signal),
    ])
      .then(([supRes, poRes, recRes, retRes, costRes]) => {
        if (!active) return;
        setSuppliers(supRes.items);
        setSuppliersLoaded(true);
        setOrders(poRes.items);
        setReceipts(recRes.items);
        setVendorReturns(retRes.items);
        setCostSnapshots(costRes.items);
        setLoading(false);
        setErrorMessage(null);
      })
      .catch((err) => {
        if (!active || isAbortError(err)) return;
        setSuppliersLoaded(true);
        setErrorMessage(
          err instanceof ApiClientError
            ? formatUserFacingError(err.message)
            : "Không thể tải dữ liệu nhập hàng lúc này. Vui lòng thử lại.",
        );
        setLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [locationFilter]);

  // 3. Background Workspace loader (locations + product options for Quick Receipt & PO modals)
  // Runs independently so 4,916 products never block KPI period switching.
  useEffect(() => {
    const controller = new AbortController();
    let active = true;

    fetchPurchasingWorkspace(controller.signal)
      .then((ws) => {
        if (!active) return;
        setWorkspace(ws);
        setLoading(false);
      })
      .catch((err) => {
        if (!active || isAbortError(err)) return;
        setLoading(false);
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, []);

  // 4. Lazy Supplier Terms loader — ONLY fetched when user opens Tab 3 ("Nhà cung cấp & Đơn đặt hàng (PO)")
  // Eliminates ~7s heavy payload contention on initial /purchasing load & period switching.
  useEffect(() => {
    if (activeTab !== "suppliers" || termsLoaded) return;
    const controller = new AbortController();
    let active = true;

    fetchSupplierTerms(undefined, controller.signal)
      .then((termRes) => {
        if (!active) return;
        setTerms(termRes.items);
        setTermsLoaded(true);
      })
      .catch(() => {
        // Non-fatal; Tab 3 handles empty terms gracefully
      });

    return () => {
      active = false;
      controller.abort();
    };
  }, [activeTab, termsLoaded]);

  // Keep short memory snapshot updated for instant route re-entry
  useEffect(() => {
    if (!cashflow && !workspace && receipts.length === 0) return;
    rememberAnswer(MEMORY, {
      ws: workspace,
      supRes: { items: suppliers },
      termRes: { items: terms },
      poRes: { items: orders },
      recRes: { items: receipts },
      retRes: { items: vendorReturns },
      costRes: { items: costSnapshots },
      cashflow,
      disbItems: disbursements,
    });
  }, [cashflow, costSnapshots, disbursements, orders, receipts, suppliers, terms, vendorReturns, workspace]);

  const loadAll = useCallback(
    async (options?: { silent?: boolean }) => {
      const silent = Boolean(options?.silent);
      if (!silent) {
        setLoading(true);
        setCashflowLoading(canViewCost);
        setErrorMessage(null);
      }
      const cfParams = buildCashflowParams();
      const loc = locationFilter || undefined;
      try {
        const [ws, supRes, poRes, recRes, retRes, costRes, cfRes] = await Promise.all([
          fetchPurchasingWorkspace(),
          fetchSuppliers(),
          fetchPurchaseOrders({ locationId: loc }),
          fetchGoodsReceipts({ locationId: loc }),
          fetchVendorReturns(),
          fetchPurchaseCostSnapshots({ locationId: loc }),
          canViewCost ? fetchPurchasingCashflowSummary(cfParams) : Promise.resolve(null),
        ]);
        const disbRes =
          canViewCost && cfRes
            ? await fetchSupplierDisbursements({
                startDate: cfRes.start_date,
                endDate: cfRes.end_date,
                locationId: loc,
                limit: 150,
              })
            : null;
        setWorkspace(ws);
        setSuppliers(supRes.items);
        setSuppliersLoaded(true);
        setOrders(poRes.items);
        setReceipts(recRes.items);
        setVendorReturns(retRes.items);
        setCostSnapshots(costRes.items);
        setCashflow(cfRes);
        setCashflowSyncNonce((n) => n + 1);
        if (disbRes) {
          setDisbursements(disbRes.items);
        }
        if (activeTab === "suppliers") {
          const termRes = await fetchSupplierTerms();
          setTerms(termRes.items);
          setTermsLoaded(true);
        }
        setErrorMessage(null);
      } catch (err) {
        if (silent) return;
        setErrorMessage(
          err instanceof ApiClientError
            ? formatUserFacingError(err.message)
            : "Không thể tải dữ liệu nhập hàng và chi phí lúc này. Vui lòng thử lại.",
        );
      } finally {
        if (!silent) {
          setLoading(false);
          setCashflowLoading(false);
        }
      }
    },
    [activeTab, buildCashflowParams, canViewCost, locationFilter],
  );

  useRealtimeDomains(
    ["purchasing_finance", "inventory", "sales", "commerce_orders", "products_pricing"],
    () => {
      void loadAll({ silent: true });
    },
    { debounceMs: 350 },
  );

  function handleSelectPeriod(next: Exclude<CashflowPeriodPreset, "all">) {
    setPeriodPreset(next);
    if (next !== "custom" || (customStartDate && customEndDate)) {
      setCashflowLoading(true);
    }
  }

  function handleLocationFilterChange(nextLoc: string) {
    setLocationFilter(nextLoc);
    if (canViewCost) {
      setCashflowLoading(true);
    }
  }

  async function handleMutationSuccess(
    messageVi: string,
    openPo?: PurchaseOrderItem,
  ) {
    setFeedbackBanner(messageVi);
    if (openPo) {
      setSelectedPoId(openPo.purchase_order_id);
    }
    await loadAll();
  }

  const filteredReceipts = useMemo(() => {
    return receipts.filter((rec) => {
      if (receiptDebtFilter === "OWED") {
        return (
          rec.payment_settlement_status === "UNPAID" ||
          rec.payment_settlement_status === "PARTIALLY_PAID"
        );
      }
      if (receiptDebtFilter === "PAID" && rec.payment_settlement_status !== "PAID") {
        return false;
      }
      if (cashflow && cashflow.start_date && cashflow.end_date) {
        const recDay = toVietnamIsoDate(rec.received_at);
        if (recDay < cashflow.start_date || recDay > cashflow.end_date) {
          return false;
        }
      }
      return true;
    });
  }, [cashflow, receiptDebtFilter, receipts]);

  const filteredDisbursements = useMemo(() => {
    if (!disbMethodFilter) return disbursements;
    return disbursements.filter((d) => d.payment_method === disbMethodFilter);
  }, [disbMethodFilter, disbursements]);

  const cashOutNum = Math.round(Number(cashflow?.purchase_cash_out_vnd || "0"));
  const cashInNum = Math.round(Number(cashflow?.sales_cash_in_vnd || "0"));
  const netCashNum = Math.round(Number(cashflow?.net_operating_cashflow_vnd || "0"));
  const payableNum = Math.round(Number(cashflow?.outstanding_payable_vnd || "0"));
  const invCapNum = Math.round(Number(cashflow?.inventory_capital_value_vnd || "0"));
  const goodsValNum = Math.round(Number(cashflow?.purchase_goods_value_vnd || "0"));

  const locationOptions = useMemo(() => {
    if (workspace && workspace.locations.length > 0) {
      return workspace.locations.map((l) => ({
        location_id: l.location_id,
        location_code: l.location_code,
        location_name: l.location_name,
      }));
    }
    if (cashflow && cashflow.by_location.length > 0) {
      return cashflow.by_location.map((l) => ({
        location_id: l.location_id,
        location_code: l.location_code,
        location_name: l.location_name,
      }));
    }
    return [];
  }, [cashflow, workspace]);

  const lockedBranch =
    !isSystemScope && locationOptions.length === 1 ? locationOptions[0] : null;

  return (
    <div className="min-w-0 space-y-4" data-testid="purchasing-view">
      {/* Top Filter & Primary Action Bar */}
      <div className="rounded-xl border border-border bg-surface p-3 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
        <div className="flex flex-wrap items-center gap-2">
          {/* Period Presets */}
          {canViewCost ? (
            <div
              className="inline-flex max-w-full min-w-0 items-center gap-1 overflow-x-auto rounded-lg bg-surface-subtle p-1 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden sm:flex-wrap"
              role="group"
              aria-label="Chọn kỳ đối chiếu dòng tiền nhập hàng"
            >
              {CASHFLOW_PERIOD_OPTIONS.map((opt) => (
                <button
                  key={opt.value}
                  type="button"
                  data-testid={`pur-period-${opt.value}`}
                  onClick={() => handleSelectPeriod(opt.value)}
                  className={cn(
                    "h-8 shrink-0 cursor-pointer rounded-md px-2.5 text-xs font-semibold whitespace-nowrap transition-colors",
                    periodPreset === opt.value
                      ? "bg-surface text-primary shadow-xs"
                      : "text-text-secondary hover:text-on-surface",
                  )}
                >
                  {opt.label}
                </button>
              ))}
            </div>
          ) : null}

          {canViewCost && periodPreset === "custom" ? (
            <div className="flex items-center gap-1.5">
              <input
                type="date"
                aria-label="Từ ngày"
                value={customStartDate}
                onChange={(e) => {
                  setCustomStartDate(e.target.value);
                  if (e.target.value && customEndDate) setCashflowLoading(true);
                }}
                className="h-9 rounded-lg border border-border-strong bg-surface px-2 text-xs tabular-nums"
              />
              <span className="text-xs text-text-muted">–</span>
              <input
                type="date"
                aria-label="Đến ngày"
                value={customEndDate}
                onChange={(e) => {
                  setCustomEndDate(e.target.value);
                  if (customStartDate && e.target.value) setCashflowLoading(true);
                }}
                className="h-9 rounded-lg border border-border-strong bg-surface px-2 text-xs tabular-nums"
              />
            </div>
          ) : null}

          {/* Scope / Branch Selector */}
          {lockedBranch ? (
            <span
              data-testid="pur-locked-branch-badge"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-primary/30 bg-primary-soft px-3 text-xs font-semibold text-primary whitespace-nowrap"
            >
              <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
              {lockedBranch.location_name}
            </span>
          ) : locationOptions.length > 1 ? (
            <select
              aria-label="Phạm vi kho hoặc cơ sở"
              data-testid="pur-location-filter"
              value={locationFilter}
              onChange={(e) => handleLocationFilterChange(e.target.value)}
              className="h-10 w-full max-w-full min-w-0 truncate rounded-lg border border-border-strong bg-surface px-3 text-base font-semibold text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:h-9 sm:w-auto sm:text-xs"
            >
              <option value="">Toàn hệ thống ({locationOptions.length} kho &amp; cơ sở)</option>
              {locationOptions.map((loc) => (
                <option key={loc.location_id} value={loc.location_id}>
                  {loc.location_name} ({loc.location_code})
                </option>
              ))}
            </select>
          ) : null}

          <div className="ml-auto flex flex-wrap items-center gap-2">
            <Link
              href="/inventory"
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-3 text-xs font-medium text-on-surface whitespace-nowrap hover:bg-neutral"
            >
              <Warehouse className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Sổ kho</span>
            </Link>

            <Button
              type="button"
              size="sm"
              variant="outline"
              className="h-9"
              onClick={() => void loadAll()}
              disabled={loading || cashflowLoading}
              data-testid="purchasing-refresh-btn"
            >
              <RefreshCw
                className={cn("h-3.5 w-3.5", loading || cashflowLoading ? "animate-spin" : "")}
                aria-hidden="true"
              />
              <span>Làm mới</span>
            </Button>

            {canWrite && canViewCost ? (
              <Button
                type="button"
                size="md"
                variant="primary"
                className="h-9 shadow-xs"
                data-testid="quick-receipt-open-btn"
                disabled={!workspace}
                onClick={() => {
                  setQuickReceiptPrefill({
                    locationId: locationFilter || lockedBranch?.location_id || null,
                  });
                  setQuickReceiptOpen(true);
                }}
              >
                <PackagePlus className="h-4 w-4" aria-hidden="true" />
                <span>+ Nhập hàng &amp; Ghi phiếu chi</span>
              </Button>
            ) : null}
          </div>
        </div>
      </div>

      {feedbackBanner ? (
        <div
          role="status"
          className="flex items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-xs font-medium text-emerald-900"
          data-testid="purchasing-feedback-banner"
        >
          <span>{feedbackBanner}</span>
          <button
            type="button"
            onClick={() => setFeedbackBanner(null)}
            className="cursor-pointer font-semibold text-emerald-700 hover:underline"
          >
            Đóng
          </button>
        </div>
      ) : null}

      {canViewCost ? null : <CostHiddenNotice hidden="giá nhập, dòng tiền chi nhập hàng và công nợ nhà cung cấp" />}

      {/* Executive Key-Data KPI Strip */}
      {loading && !workspace && !cashflow ? (
        <>
          <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 xl:grid-cols-4">
            <Skeleton className="h-28 rounded-xl" />
            <Skeleton className="h-28 rounded-xl" />
            <Skeleton className="h-28 rounded-xl" />
            <Skeleton className="h-28 rounded-xl" />
          </div>
          <Skeleton className="h-96 w-full rounded-xl" />
        </>
      ) : errorMessage && !workspace && !cashflow ? (
        <Card>
          <CardContent className="p-5">
            <div
              role="alert"
              className="rounded-lg border border-danger-border bg-danger-bg/60 p-4 text-sm text-danger-text"
            >
              <p className="font-medium">{errorMessage}</p>
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="mt-3"
                onClick={() => void loadAll()}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          </CardContent>
        </Card>
      ) : (
        <>
          {canViewCost && cashflow ? (
            <>
              <OperatingCashflowStrip
                enabled={canViewCost}
                hideActionLink
                preset={periodPreset === "custom" ? "custom" : periodPreset}
                startDate={periodPreset === "custom" ? customStartDate || undefined : undefined}
                endDate={periodPreset === "custom" ? customEndDate || undefined : undefined}
                locationId={locationFilter || lockedBranch?.location_id || undefined}
                liveMode={periodPreset === "today"}
                liveSyncToken={`${cashflow.purchase_cash_out_vnd}|${cashflow.net_operating_cashflow_vnd}|${cashflowSyncNonce}`}
              />

              <div
                className={cn(
                  "grid grid-cols-1 gap-3.5 transition-opacity duration-150 sm:grid-cols-2 xl:grid-cols-4",
                  cashflowLoading ? "opacity-65" : "opacity-100",
                )}
              >
                {/* KPI 1: Tiền thực chi nhập hàng */}
                <Card
                  className="overflow-hidden border-t-4 border-t-amber-500"
                  data-testid="pur-kpi-cash-out"
                >
                  <CardContent className="p-4">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-semibold text-text-secondary">
                        Tiền thực chi nhập hàng
                      </p>
                      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-amber-50 text-amber-700">
                        <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
                      </span>
                    </div>
                    <p className="mt-1.5 text-2xl font-bold text-amber-800 tabular-nums whitespace-nowrap">
                      {cashOutNum > 0 ? `−${formatCurrencyVnd(cashOutNum)}` : formatCurrencyVnd(0)}
                    </p>
                    <p className="mt-1 text-xs text-text-secondary tabular-nums">
                      {formatNumberVi(cashflow.disbursements_count)} phiếu chi · Hàng nhập:{" "}
                      <strong className="text-on-surface">{formatCompactVnd(goodsValNum)}</strong>
                    </p>
                  </CardContent>
                </Card>

                {/* KPI 2: Dòng tiền thuần (Thu bán - Chi nhập) */}
                <Card
                  className={cn(
                    "overflow-hidden border-t-4",
                    netCashNum >= 0 ? "border-t-emerald-600" : "border-t-rose-600",
                  )}
                  data-testid="pur-kpi-net-cashflow"
                >
                  <CardContent className="p-4">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-semibold text-text-secondary">
                        Dòng tiền thuần (Thu − Chi)
                      </p>
                      <span
                        className={cn(
                          "flex h-8 w-8 items-center justify-center rounded-lg",
                          netCashNum >= 0
                            ? "bg-emerald-50 text-emerald-700"
                            : "bg-rose-50 text-rose-700",
                        )}
                      >
                        <Scale className="h-4 w-4" aria-hidden="true" />
                      </span>
                    </div>
                    <p
                      className={cn(
                        "mt-1.5 text-2xl font-bold tabular-nums whitespace-nowrap",
                        netCashNum >= 0 ? "text-emerald-700" : "text-rose-700",
                      )}
                    >
                      {netCashNum > 0 ? "+" : netCashNum < 0 ? "−" : ""}
                      {formatCurrencyVnd(Math.abs(netCashNum))}
                    </p>
                    <p className="mt-1 text-xs text-text-secondary tabular-nums">
                      Thu bán: <strong className="text-emerald-700">{formatCompactVnd(cashInNum)}</strong>{" "}
                      − Chi nhập: <strong className="text-amber-800">{formatCompactVnd(cashOutNum)}</strong>
                    </p>
                  </CardContent>
                </Card>

                {/* KPI 3: Công nợ còn nợ Nhà cung cấp */}
                <Card
                  className="overflow-hidden border-t-4 border-t-violet-600"
                  data-testid="pur-kpi-payable"
                >
                  <CardContent className="p-4">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-semibold text-text-secondary">
                        Công nợ còn nợ Nhà cung cấp
                      </p>
                      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-violet-50 text-violet-700">
                        <Clock className="h-4 w-4" aria-hidden="true" />
                      </span>
                    </div>
                    <p
                      className={cn(
                        "mt-1.5 text-2xl font-bold tabular-nums whitespace-nowrap",
                        payableNum > 0 ? "text-violet-800" : "text-on-surface",
                      )}
                    >
                      {formatCurrencyVnd(payableNum)}
                    </p>
                    <p className="mt-1 text-xs text-text-secondary tabular-nums">
                      {cashflow.unpaid_receipts_count > 0
                        ? `${formatNumberVi(cashflow.unpaid_receipts_count)} phiếu nhập chờ thanh toán`
                        : "Đã thanh toán đủ mọi phiếu nhập"}
                    </p>
                  </CardContent>
                </Card>

                {/* KPI 4: Tổng vốn nằm trong Tồn kho */}
                <Card
                  className="overflow-hidden border-t-4 border-t-teal-600"
                  data-testid="pur-kpi-inventory-capital"
                >
                  <CardContent className="p-4">
                    <div className="flex items-center justify-between gap-2">
                      <p className="text-xs font-semibold text-text-secondary">
                        Tổng vốn nằm trong Tồn kho
                      </p>
                      <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-teal-50 text-teal-700">
                        <Warehouse className="h-4 w-4" aria-hidden="true" />
                      </span>
                    </div>
                    <p className="mt-1.5 text-2xl font-bold text-teal-800 tabular-nums whitespace-nowrap">
                      {formatCurrencyVnd(invCapNum)}
                    </p>
                    <p className="mt-1 text-xs text-text-secondary tabular-nums">
                      Kỳ {formatDateVi(cashflow.start_date)} – {formatDateVi(cashflow.end_date)} · Giá vốn WAC
                    </p>
                  </CardContent>
                </Card>
              </div>

              {/* Per-Location Cashflow & Capital Reconciliation (Admin multi-location view) */}
              {cashflow.can_view_all_locations && cashflow.by_location.length > 1 ? (
                <div className="rounded-xl border border-border bg-surface shadow-[0_1px_3px_rgba(16,42,67,0.04)]">
                  <button
                    type="button"
                    onClick={() => setBreakdownOpen((prev) => !prev)}
                    aria-expanded={breakdownOpen}
                    className="flex w-full cursor-pointer items-center justify-between gap-2 px-4 py-3 text-left text-xs font-semibold text-on-surface hover:bg-neutral/50"
                  >
                    <span className="flex items-center gap-2">
                      <Building2 className="h-4 w-4 text-primary" aria-hidden="true" />
                      Đối chiếu Thu bán · Chi nhập · Công nợ NCC · Vốn tồn kho theo từng cơ sở ({cashflow.by_location.length})
                    </span>
                    <ChevronDown
                      className={cn(
                        "h-4 w-4 text-text-muted transition-transform",
                        breakdownOpen ? "rotate-180" : "",
                      )}
                      aria-hidden="true"
                    />
                  </button>
                  {breakdownOpen ? (
                    <div className="overflow-x-auto border-t border-border">
                      <table className="min-w-full divide-y divide-border text-left text-xs">
                        <thead className="bg-surface-subtle font-semibold text-text-secondary">
                          <tr>
                            <th className="px-4 py-2.5 whitespace-nowrap">Cơ sở / Kho</th>
                            <th className="px-3 py-2.5 text-right whitespace-nowrap">Thu bán hàng (+)</th>
                            <th className="px-3 py-2.5 text-right whitespace-nowrap">Chi nhập hàng (−)</th>
                            <th className="px-3 py-2.5 text-right whitespace-nowrap">Dòng tiền thuần</th>
                            <th className="px-3 py-2.5 text-right whitespace-nowrap">Công nợ NCC</th>
                            <th className="px-4 py-2.5 text-right whitespace-nowrap">Vốn tồn kho</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border tabular-nums">
                          {cashflow.by_location.map((row) => {
                            const net = Math.round(Number(row.net_operating_cashflow_vnd || "0"));
                            const out = Math.round(Number(row.purchase_cash_out_vnd || "0"));
                            const debt = Math.round(Number(row.outstanding_payable_vnd || "0"));
                            return (
                              <tr key={row.location_id} className="hover:bg-neutral/40">
                                <td className="px-4 py-2.5 font-medium text-on-surface whitespace-nowrap">
                                  {row.location_name}{" "}
                                  <span className="font-mono text-[11px] text-text-muted">
                                    ({row.location_code})
                                  </span>
                                </td>
                                <td className="px-3 py-2.5 text-right font-medium text-emerald-700 whitespace-nowrap">
                                  {formatCurrencyVnd(Math.round(Number(row.sales_cash_in_vnd || "0")))}
                                </td>
                                <td className="px-3 py-2.5 text-right font-medium text-amber-800 whitespace-nowrap">
                                  {out > 0 ? `−${formatCurrencyVnd(out)}` : "0 ₫"}
                                </td>
                                <td
                                  className={cn(
                                    "px-3 py-2.5 text-right font-bold whitespace-nowrap",
                                    net >= 0 ? "text-teal-800" : "text-rose-700",
                                  )}
                                >
                                  {net > 0 ? "+" : net < 0 ? "−" : ""}
                                  {formatCurrencyVnd(Math.abs(net))}
                                </td>
                                <td
                                  className={cn(
                                    "px-3 py-2.5 text-right font-semibold whitespace-nowrap",
                                    debt > 0 ? "text-violet-800" : "text-text-muted",
                                  )}
                                >
                                  {formatCurrencyVnd(debt)}
                                </td>
                                <td className="px-4 py-2.5 text-right font-semibold text-on-surface whitespace-nowrap">
                                  {formatCurrencyVnd(Math.round(Number(row.inventory_capital_value_vnd || "0")))}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>
                  ) : null}
                </div>
              ) : null}
            </>
          ) : workspace ? (
            <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
              <Card className="bg-navy-900 text-on-navy">
                <CardContent className="p-4">
                  <p className="text-xs text-on-navy-muted">Đơn mua đang mở</p>
                  <p className="mt-1 text-2xl font-bold tabular-nums">
                    {formatNumberVi(workspace.approved_or_partial_pos_count)}
                  </p>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <p className="text-xs text-text-muted">Hàng chờ nhập mua</p>
                  <p className="mt-1 text-2xl font-bold text-primary tabular-nums">
                    {formatNumberVi(workspace.pending_po_inbound_units)}
                  </p>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <p className="text-xs text-text-muted">Phiếu nhập đã ghi sổ</p>
                  <p className="mt-1 text-2xl font-bold text-on-surface tabular-nums">
                    {formatNumberVi(workspace.total_receipts_count)}
                  </p>
                </CardContent>
              </Card>
              <Card>
                <CardContent className="p-4">
                  <p className="text-xs text-text-muted">Nhà cung cấp đang hợp tác</p>
                  <p className="mt-1 text-2xl font-bold text-on-surface tabular-nums">
                    {formatNumberVi(workspace.active_suppliers_count)}
                  </p>
                </CardContent>
              </Card>
            </div>
          ) : null}

          {/* 3 Clean Main Workflow Tabs */}
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3 py-3 sm:px-4">
              <div
                className="flex min-w-0 max-w-full items-center gap-1 overflow-x-auto pr-2 [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
                role="tablist"
                aria-label="Phân hệ nhập hàng và chi phí"
              >
                {PURCHASING_TABS.filter((tab) => canViewCost || tab.id !== "disbursements").map((tab) => (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    aria-selected={activeTab === tab.id}
                    onClick={() => setActiveTab(tab.id)}
                    data-testid={`pur-tab-${tab.id}`}
                    className={cn(
                      "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      activeTab === tab.id
                        ? "bg-primary text-white shadow-xs"
                        : "text-text-secondary hover:bg-neutral hover:text-on-surface",
                    )}
                  >
                    <span>{tab.label}</span>
                  </button>
                ))}
              </div>

              {activeTab === "receipts" ? (
                <div className="flex items-center gap-1.5">
                  {(
                    [
                      { id: "ALL", label: "Tất cả" },
                      { id: "OWED", label: "Còn nợ NCC" },
                      { id: "PAID", label: "Đã trả đủ" },
                    ] as const
                  ).map((f) => (
                    <button
                      key={f.id}
                      type="button"
                      onClick={() => setReceiptDebtFilter(f.id)}
                      className={cn(
                        "h-8 cursor-pointer rounded-full border px-3 text-xs font-semibold whitespace-nowrap",
                        receiptDebtFilter === f.id
                          ? "border-primary bg-primary-soft text-primary"
                          : "border-border bg-surface text-text-secondary hover:border-border-strong",
                      )}
                    >
                      {f.label}
                    </button>
                  ))}
                </div>
              ) : activeTab === "disbursements" ? (
                <div className="flex items-center gap-1.5">
                  {(
                    [
                      { id: "", label: "Mọi hình thức" },
                      { id: "BANK_TRANSFER", label: "Chuyển khoản" },
                      { id: "CASH", label: "Tiền mặt" },
                    ] as const
                  ).map((m) => (
                    <button
                      key={m.id || "all"}
                      type="button"
                      onClick={() => setDisbMethodFilter(m.id)}
                      className={cn(
                        "h-8 cursor-pointer rounded-full border px-3 text-xs font-semibold whitespace-nowrap",
                        disbMethodFilter === m.id
                          ? "border-primary bg-primary-soft text-primary"
                          : "border-border bg-surface text-text-secondary hover:border-border-strong",
                      )}
                    >
                      {m.label}
                    </button>
                  ))}
                </div>
              ) : (
                <div className="flex flex-wrap items-center gap-1.5">
                  {(
                    [
                      { id: "orders", label: `Đơn đặt hàng (${orders.length})` },
                      { id: "suppliers", label: `Nhà cung cấp (${suppliers.length})` },
                      { id: "costs", label: "Lịch sử giá nhập (WAC)" },
                    ] as const
                  ).map((st) => (
                    <button
                      key={st.id}
                      type="button"
                      data-testid={`pur-subtab-${st.id}`}
                      onClick={() => setSupplierSubTab(st.id)}
                      className={cn(
                        "h-8 cursor-pointer rounded-full border px-3 text-xs font-semibold whitespace-nowrap",
                        supplierSubTab === st.id
                          ? "border-primary bg-primary-soft text-primary"
                          : "border-border bg-surface text-text-secondary hover:border-border-strong",
                      )}
                    >
                      {st.label}
                    </button>
                  ))}
                  {canWrite && supplierSubTab === "orders" ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      className="h-8"
                      onClick={() => setOpenCreatePoNonce((n) => n + 1)}
                    >
                      <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Tạo PO mới</span>
                    </Button>
                  ) : null}
                </div>
              )}
            </div>

            <CardContent className="p-4 sm:p-5">
              {/* TAB 1: Phiếu nhập kho & Thanh toán */}
              {activeTab === "receipts" ? (
                filteredReceipts.length === 0 ? (
                  <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border px-6 py-12 text-center">
                    <ReceiptText className="h-10 w-10 text-text-muted" aria-hidden="true" />
                    <p className="mt-3 text-sm font-semibold text-on-surface">
                      Chưa có phiếu nhập kho phù hợp
                    </p>
                    <p className="mt-1 max-w-md text-xs text-text-secondary">
                      Bấm nút <strong>+ Nhập hàng &amp; Ghi phiếu chi</strong> để nhập hàng nhanh 1 bước, cập nhật tồn kho và trừ tiền chi vào dòng tiền thực tế.
                    </p>
                    {canWrite && canViewCost ? (
                      <Button
                        type="button"
                        variant="primary"
                        className="mt-4"
                        onClick={() => {
                          setQuickReceiptPrefill({
                            locationId: locationFilter || lockedBranch?.location_id || null,
                          });
                          setQuickReceiptOpen(true);
                        }}
                      >
                        <PackagePlus className="h-4 w-4" aria-hidden="true" />
                        + Nhập hàng &amp; Ghi phiếu chi
                      </Button>
                    ) : null}
                  </div>
                ) : (
                  <div className="space-y-3" data-testid="purchasing-receipts-table">
                    <div className="hidden overflow-x-auto lg:block">
                      <table className="min-w-full divide-y divide-border text-left text-sm">
                        <thead className="bg-surface-subtle text-xs font-semibold text-text-secondary">
                          <tr>
                            <th className="px-3 py-3 whitespace-nowrap">Phiếu nhập &amp; Thời gian</th>
                            <th className="px-3 py-3 whitespace-nowrap">Nhà cung cấp &amp; Cơ sở</th>
                            <th className="px-3 py-3 text-right whitespace-nowrap">SL nhập</th>
                            {canViewCost ? (
                              <>
                                <th className="px-3 py-3 text-right whitespace-nowrap">Tổng tiền hàng</th>
                                <th className="px-3 py-3 text-right whitespace-nowrap">Đã chi trả</th>
                                <th className="px-3 py-3 text-right whitespace-nowrap">Còn nợ</th>
                              </>
                            ) : null}
                            <th className="px-3 py-3 whitespace-nowrap">Thanh toán</th>
                            <th className="px-3 py-3 text-right whitespace-nowrap">Thao tác</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border tabular-nums">
                          {filteredReceipts.map((rec) => {
                            const statusMeta = getPaymentSettlementMeta(rec.payment_settlement_status);
                            const remNum = Math.max(0, Math.round(Number(rec.remaining_payable_vnd || "0")));
                            const paidNum = Math.round(Number(rec.paid_amount_vnd || "0"));
                            const canPayDebt =
                              canWrite &&
                              canViewCost &&
                              remNum > 0 &&
                              (rec.payment_settlement_status === "UNPAID" ||
                                rec.payment_settlement_status === "PARTIALLY_PAID");
                            return (
                              <tr key={rec.receipt_id} className="hover:bg-neutral/40">
                                <td className="px-3 py-3 whitespace-nowrap">
                                  <button
                                    type="button"
                                    onClick={() => setSelectedPoId(rec.purchase_order_id)}
                                    className="cursor-pointer font-mono text-xs font-bold text-primary hover:underline"
                                  >
                                    {rec.receipt_code}
                                  </button>
                                  <p className="text-[11px] text-text-muted">
                                    {formatDateTimeVi(rec.received_at)} · {rec.received_by_display_name}
                                  </p>
                                </td>
                                <td className="px-3 py-3">
                                  <p className="font-medium text-on-surface">{rec.supplier_name}</p>
                                  <p className="text-xs text-text-secondary">
                                    → {shortStoreName(rec.destination_location_name)}
                                    {rec.lines.length > 0 ? (
                                      <> · {rec.lines.length} mặt hàng</>
                                    ) : null}
                                  </p>
                                </td>
                                <td className="px-3 py-3 text-right font-semibold text-emerald-700 whitespace-nowrap">
                                  +{formatNumberVi(rec.total_accepted_base_qty)}
                                </td>
                                {canViewCost ? (
                                  <>
                                    <td className="px-3 py-3 text-right font-mono font-semibold text-on-surface whitespace-nowrap">
                                      {formatCostVnd(rec.total_actual_cost_amount)}
                                    </td>
                                    <td className="px-3 py-3 text-right font-mono font-medium text-emerald-700 whitespace-nowrap">
                                      {formatCurrencyVnd(paidNum)}
                                    </td>
                                    <td
                                      className={cn(
                                        "px-3 py-3 text-right font-mono font-bold whitespace-nowrap",
                                        remNum > 0 ? "text-danger-text" : "text-text-muted",
                                      )}
                                    >
                                      {formatCurrencyVnd(remNum)}
                                    </td>
                                  </>
                                ) : null}
                                <td className="px-3 py-3 whitespace-nowrap">
                                  <Badge variant={statusMeta.variant}>{statusMeta.label}</Badge>
                                  {rec.payment_due_date && remNum > 0 ? (
                                    <p className="mt-0.5 text-[11px] text-text-muted">
                                      Hạn: {formatDateVi(rec.payment_due_date)}
                                    </p>
                                  ) : null}
                                </td>
                                <td className="px-3 py-3 text-right whitespace-nowrap">
                                  <div className="inline-flex items-center justify-end gap-1.5">
                                    {canPayDebt ? (
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="primary"
                                        data-testid="pay-receipt-debt-btn"
                                        onClick={() => setPayingReceipt(rec)}
                                      >
                                        <Wallet className="h-3.5 w-3.5" aria-hidden="true" />
                                        Chi trả nợ
                                      </Button>
                                    ) : null}
                                    <Button
                                      type="button"
                                      size="sm"
                                      variant="outline"
                                      onClick={() => setSelectedPoId(rec.purchase_order_id)}
                                    >
                                      Chi tiết
                                    </Button>
                                  </div>
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </div>

                    {/* Mobile Cards */}
                    <div className="space-y-2.5 lg:hidden">
                      {filteredReceipts.map((rec) => {
                        const statusMeta = getPaymentSettlementMeta(rec.payment_settlement_status);
                        const remNum = Math.max(0, Math.round(Number(rec.remaining_payable_vnd || "0")));
                        const paidNum = Math.round(Number(rec.paid_amount_vnd || "0"));
                        const canPayDebt =
                          canWrite &&
                          canViewCost &&
                          remNum > 0 &&
                          (rec.payment_settlement_status === "UNPAID" ||
                            rec.payment_settlement_status === "PARTIALLY_PAID");
                        return (
                          <div
                            key={rec.receipt_id}
                            className="space-y-2 rounded-xl border border-border bg-surface p-3.5 text-xs"
                          >
                            <div className="flex items-start justify-between gap-2">
                              <div>
                                <button
                                  type="button"
                                  onClick={() => setSelectedPoId(rec.purchase_order_id)}
                                  className="font-mono font-bold text-primary hover:underline"
                                >
                                  {rec.receipt_code}
                                </button>
                                <p className="text-text-secondary">
                                  {rec.supplier_name} → {rec.destination_location_name}
                                </p>
                              </div>
                              <Badge variant={statusMeta.variant}>{statusMeta.label}</Badge>
                            </div>
                            {canViewCost ? (
                              <div className="grid grid-cols-3 gap-2 rounded-lg bg-surface-subtle/60 p-2 tabular-nums">
                                <div>
                                  <span className="block text-[11px] text-text-muted">Tổng hàng</span>
                                  <span className="font-mono font-semibold text-on-surface">
                                    {formatCostVnd(rec.total_actual_cost_amount)}
                                  </span>
                                </div>
                                <div>
                                  <span className="block text-[11px] text-text-muted">Đã chi</span>
                                  <span className="font-mono font-semibold text-emerald-700">
                                    {formatCurrencyVnd(paidNum)}
                                  </span>
                                </div>
                                <div className="text-right">
                                  <span className="block text-[11px] text-text-muted">Còn nợ</span>
                                  <span className="font-mono font-bold text-danger-text">
                                    {formatCurrencyVnd(remNum)}
                                  </span>
                                </div>
                              </div>
                            ) : null}
                            <div className="flex items-center justify-between gap-2 pt-1">
                              <span className="text-[11px] text-text-muted">
                                {formatDateTimeVi(rec.received_at)}
                              </span>
                              <div className="flex gap-1.5">
                                {canPayDebt ? (
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant="primary"
                                    onClick={() => setPayingReceipt(rec)}
                                  >
                                    Chi trả nợ
                                  </Button>
                                ) : null}
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  onClick={() => setSelectedPoId(rec.purchase_order_id)}
                                >
                                  Chi tiết
                                </Button>
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )
              ) : activeTab === "disbursements" ? (
                /* TAB 2: Sổ phiếu chi tiền nhập hàng */
                filteredDisbursements.length === 0 ? (
                  <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border px-6 py-12 text-center">
                    <Wallet className="h-10 w-10 text-text-muted" aria-hidden="true" />
                    <p className="mt-3 text-sm font-semibold text-on-surface">
                      Chưa phát sinh phiếu chi tiền nhập hàng trong kỳ này
                    </p>
                    <p className="mt-1 max-w-md text-xs text-text-secondary">
                      Mỗi khoản thanh toán khi nhập hàng hoặc chi trả nợ nhà cung cấp sẽ xuất hiện minh bạch tại đây với mã chứng từ PC-...
                    </p>
                  </div>
                ) : (
                  <div className="overflow-x-auto" data-testid="purchasing-disbursements-table">
                    <table className="min-w-full divide-y divide-border text-left text-sm">
                      <thead className="bg-surface-subtle text-xs font-semibold text-text-secondary">
                        <tr>
                          <th className="px-3 py-3 whitespace-nowrap">Mã phiếu chi</th>
                          <th className="px-3 py-3 whitespace-nowrap">Thời gian chi</th>
                          <th className="px-3 py-3 whitespace-nowrap">Cơ sở / Kho</th>
                          <th className="px-3 py-3 whitespace-nowrap">Nhà cung cấp &amp; Chứng từ</th>
                          <th className="px-3 py-3 whitespace-nowrap">Hình thức</th>
                          <th className="px-3 py-3 text-right whitespace-nowrap">Số tiền chi</th>
                          <th className="px-3 py-3 whitespace-nowrap">Người chi</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border tabular-nums">
                        {filteredDisbursements.map((d) => {
                          const isRefund = d.entry_type === "VENDOR_REFUND";
                          const amt = Math.round(Number(d.amount_vnd || "0"));
                          return (
                            <tr key={d.disbursement_id} className="hover:bg-neutral/40">
                              <td className="px-3 py-3 font-mono text-xs font-bold text-on-surface whitespace-nowrap">
                                {d.disbursement_code}
                              </td>
                              <td className="px-3 py-3 text-xs text-text-secondary whitespace-nowrap">
                                {formatDateTimeVi(d.paid_at)}
                              </td>
                              <td className="px-3 py-3 text-xs font-medium text-on-surface whitespace-nowrap">
                                {shortStoreName(d.location_name)}
                              </td>
                              <td className="px-3 py-3">
                                <p className="text-xs font-semibold text-on-surface">
                                  {d.supplier_name}
                                </p>
                                <p className="text-[11px] text-text-muted">
                                  {d.receipt_code ? `Phiếu ${d.receipt_code}` : ""}
                                  {d.reference_note ? ` · ${d.reference_note}` : ""}
                                </p>
                              </td>
                              <td className="px-3 py-3 whitespace-nowrap">
                                <span className="inline-flex items-center gap-1 rounded-full border border-border bg-surface-subtle px-2.5 py-0.5 text-[11px] font-semibold text-on-surface">
                                  {d.payment_method === "CASH" ? (
                                    <Banknote className="h-3 w-3 text-emerald-700" aria-hidden="true" />
                                  ) : (
                                    <CreditCard className="h-3 w-3 text-primary" aria-hidden="true" />
                                  )}
                                  {getPaymentMethodLabelVi(d.payment_method)}
                                </span>
                              </td>
                              <td
                                className={cn(
                                  "px-3 py-3 text-right font-mono text-sm font-bold whitespace-nowrap",
                                  isRefund ? "text-emerald-700" : "text-amber-800",
                                )}
                              >
                                {isRefund ? "+" : "−"}
                                {formatCurrencyVnd(amt)}
                              </td>
                              <td className="px-3 py-3 text-xs text-text-secondary whitespace-nowrap">
                                {d.recorded_by_display_name}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                )
              ) : /* TAB 3: Nhà cung cấp & Đơn đặt hàng (PO) */
              !workspace ? (
                <div className="space-y-2 p-2">
                  <Skeleton className="h-12 w-full rounded-lg" />
                  <Skeleton className="h-40 w-full rounded-lg" />
                </div>
              ) : supplierSubTab === "orders" ? (
                <PurchasingOrdersTab
                  orders={orders}
                  suppliers={suppliers}
                  terms={terms}
                  locations={workspace.locations}
                  products={workspace.products}
                  canWrite={canWrite}
                  openCreateNonce={openCreatePoNonce}
                  statusFilter={statusFilter}
                  locationFilter={locationFilter}
                  supplierFilter={supplierFilter}
                  onStatusFilterChange={setStatusFilter}
                  onLocationFilterChange={setLocationFilter}
                  onSupplierFilterChange={setSupplierFilter}
                  onOpenOrder={(poId) => setSelectedPoId(poId)}
                  onCreatedOrder={handleMutationSuccess}
                />
              ) : supplierSubTab === "suppliers" ? (
                <PurchasingSuppliersTermsTab
                  suppliers={suppliers}
                  terms={terms}
                  products={workspace.products}
                  canWrite={canWrite && isSystemScope}
                  onMutated={handleMutationSuccess}
                />
              ) : (
                <PurchasingReceiptsReturnsTab
                  mode="costs"
                  receipts={receipts}
                  vendorReturns={vendorReturns}
                  costSnapshots={costSnapshots}
                  onOpenOrder={(poId) => setSelectedPoId(poId)}
                />
              )}
            </CardContent>
          </Card>
        </>
      )}

      {/* Modals & Drawers */}
      {quickReceiptOpen && (!workspace || !suppliersLoaded) ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4 backdrop-blur-[2px]"
          role="dialog"
          aria-modal="true"
          aria-label="Đang tải biểu mẫu nhập hàng điền sẵn"
          data-testid="quick-receipt-loading-modal"
        >
          <div className="flex w-full max-w-md flex-col items-center gap-3 rounded-2xl border border-border bg-surface p-6 text-center shadow-2xl">
            <Loader2 className="h-8 w-8 animate-spin text-primary" aria-hidden="true" />
            <p className="text-sm font-semibold text-on-surface">
              Đang tải biểu mẫu nhập hàng điền sẵn…
            </p>
            <p className="text-xs text-text-secondary">
              Hệ thống đang đồng bộ danh mục sản phẩm, nhà cung cấp và dòng tiền kỳ hiện tại.
            </p>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => {
                setQuickReceiptOpen(false);
                setQuickReceiptPrefill(null);
              }}
            >
              Đóng
            </Button>
          </div>
        </div>
      ) : null}

      {quickReceiptOpen && workspace && suppliersLoaded ? (
        <QuickReceiptModal
          locations={workspace.locations}
          suppliers={suppliers}
          products={workspace.products}
          canEditSellingPrice={canEditSellingPrice}
          initialCashflow={cashflow}
          cashflowPeriodPreset={periodPreset}
          cashflowStartDate={customStartDate}
          cashflowEndDate={customEndDate}
          prefill={
            quickReceiptPrefill ??
            (locationFilter ? { locationId: locationFilter } : null)
          }
          onClose={() => {
            setQuickReceiptOpen(false);
            setQuickReceiptPrefill(null);
          }}
          onSuccess={async (res, msg) => {
            if (
              locationFilter &&
              res.receipt.destination_location_id !== locationFilter
            ) {
              setLocationFilter(res.receipt.destination_location_id);
              setFeedbackBanner(msg);
              setCashflowSyncNonce((n) => n + 1);
              return;
            }
            await handleMutationSuccess(msg);
          }}
        />
      ) : null}

      {payingReceipt ? (
        <ReceiptPaymentModal
          receipt={payingReceipt}
          onClose={() => setPayingReceipt(null)}
          onPaid={async (_res, msg) => {
            await handleMutationSuccess(msg);
          }}
        />
      ) : null}

      {selectedPoId ? (
        <PurchasingOrderDrawer
          key={selectedPoId}
          poId={selectedPoId}
          canWrite={canWrite}
          onClose={() => setSelectedPoId(null)}
          onMutated={handleMutationSuccess}
        />
      ) : null}
    </div>
  );
}
