"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  Banknote,
  Boxes,
  Calculator,
  CheckCircle2,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Eye,
  Info,
  Plus,
  RefreshCw,
  RotateCcw,
  Search,
  ShieldCheck,
  ShoppingCart,
  Trash2,
  TrendingUp,
  FileSpreadsheet,
} from "lucide-react";
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { CostDeclarationDrawer } from "@/components/finance/cost-declaration-drawer";
import { CostDeclarationFileDrawer } from "@/components/finance/cost-declaration-file-drawer";
import { CostHiddenNotice } from "@/components/finance/cost-hidden-notice";
import { CustomerReturnDrawer } from "@/components/finance/customer-return-drawer";
import {
  FINANCE_TABS,
  formatCoveragePctVi,
  formatMarginPctVi,
  formatNullableVndOrUnknown,
  formatSignedVndString,
  getCustomerRefundMethodLabel,
  getCustomerRefundStatusMeta,
  getProfitabilityCoverageMeta,
  getReturnReasonCategoryLabel,
  hasNothingToRefund,
  normalizeFinanceTab,
  type FinanceTab,
} from "@/components/finance/finance-helpers";
import { getCostCoverageMeta } from "@/components/inventory/inventory-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  createCustomerReturn,
  fetchCustomerReturns,
  fetchInventoryCostCoverage,
  fetchOrgLocations,
  fetchProfitabilityReport,
  fetchReturnableSales,
  postCustomerReturnQuote,
  type CustomerReturnsQueryFilters,
  type ProfitabilityQueryFilters,
} from "@/lib/api/client";
import { recallAnswer, rememberAnswer } from "@/lib/api/runtime-cache";
import { formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { cn, createClientActionKey } from "@/lib/utils";
import type {
  CustomerRefundMethod,
  CustomerRefundStatus,
  CustomerReturnLineInputPayload,
  CustomerReturnQuoteResponse,
  CustomerReturnsListResponse,
  InventoryValuationCoverageResponse,
  ProfitabilityReportResponse,
  ReturnableSaleOrderItem,
  ReturnItemCondition,
  ReturnReasonCategory,
} from "@/types/finance";
import type { OrgLocationItem } from "@/types/organization";

interface FinanceViewProps {
  canViewSales: boolean;
  canOperateSales: boolean;
  canViewCost: boolean;
  canDeclareCost: boolean;
}

interface DraftReturnLine {
  key: string;
  saleLineId: string;
  itemCondition: ReturnItemCondition;
  returnQtySold: number;
  lineNote: string;
}

function todayIsoLocal(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function CostButton({ needsCost, name, onClick }: { needsCost: boolean; name: string; onClick: () => void }) {
  const label = needsCost ? "Khai giá" : "Xem phiếu";
  return (
    <Button type="button" variant="outline" size="sm" onClick={onClick} aria-label={`${label}: ${name}`}>
      {label}
    </Button>
  );
}

export function FinanceView({
  canViewSales,
  canOperateSales,
  canViewCost,
  canDeclareCost,
}: FinanceViewProps) {
  const unknownCost = canViewCost ? "Chưa đủ dữ liệu giá vốn" : "Không có quyền xem";
  const searchParams = useSearchParams();
  const urlTab = searchParams.get("tab");
  const urlSaleId = searchParams.get("sale_id") ?? "";
  const urlReturnId = searchParams.get("return_id") ?? "";
  const urlLocId = searchParams.get("location_id") ?? "";
  const urlCategory = searchParams.get("category") ?? "";
  const urlStartDate = searchParams.get("start_date") ?? "";
  const urlEndDate = searchParams.get("end_date") ?? "";

  const [activeTab, setActiveTab] = useState<FinanceTab>(() =>
    normalizeFinanceTab(urlTab, canViewSales),
  );
  const [showRules, setShowRules] = useState(false);
  const returnComposerRef = useRef<HTMLDivElement | null>(null);
  const [orgLocations, setOrgLocations] = useState<OrgLocationItem[]>([]);

  // Profitability state
  const [profStartDate, setProfStartDate] = useState(urlStartDate);
  const [profEndDate, setProfEndDate] = useState(urlEndDate);
  const [profLocId, setProfLocId] = useState(urlLocId);
  const [profCategory, setProfCategory] = useState(urlCategory);
  const [appliedProfFilters, setAppliedProfFilters] =
    useState<ProfitabilityQueryFilters>({
      startDate: urlStartDate || undefined,
      endDate: urlEndDate || undefined,
      locationId: urlLocId || undefined,
      category: urlCategory || undefined,
    });
  const [profStatus, setProfStatus] =
    useState<"loading" | "success" | "error">("loading");
  const [profData, setProfData] =
    useState<ProfitabilityReportResponse | null>(null);
  const [profError, setProfError] = useState("");

  // Valuation coverage state
  const [valLocId, setValLocId] = useState(urlLocId);
  const [valCategory, setValCategory] = useState("");
  const [valQ, setValQ] = useState("");
  const [valStatus, setValStatus] =
    useState<"loading" | "success" | "error">("loading");
  const [valData, setValData] =
    useState<InventoryValuationCoverageResponse | null>(null);
  const [valError, setValError] = useState("");
  const [costTarget, setCostTarget] = useState<{ productId: string; locationId: string } | null>(null);
  const [costFileOpen, setCostFileOpen] = useState(false);

  // Customer returns list & returnable sales state
  const [retLocId, setRetLocId] = useState(urlLocId);
  const [retRefundStatus, setRetRefundStatus] = useState("");
  const [retCondition, setRetCondition] = useState("");
  const [retQ, setRetQ] = useState("");
  const [appliedRetFilters, setAppliedRetFilters] =
    useState<CustomerReturnsQueryFilters>({
      locationId: urlLocId || undefined,
      page: 1,
      pageSize: 12,
    });
  const [returnsStatus, setReturnsStatus] = useState<
    "loading" | "success" | "error"
  >(canViewSales ? "loading" : "success");
  const [returnsData, setReturnsData] =
    useState<CustomerReturnsListResponse | null>(null);
  const [returnsError, setReturnsError] = useState("");

  const [returnableSales, setReturnableSales] = useState<
    ReturnableSaleOrderItem[]
  >([]);
  const [returnableLoading, setReturnableLoading] = useState(false);

  // Composer state
  const [selectedSaleId, setSelectedSaleId] = useState(urlSaleId);
  const [returnDate, setReturnDate] = useState(() => todayIsoLocal());
  const [reasonCategory, setReasonCategory] =
    useState<ReturnReasonCategory>("DEFECTIVE_PRODUCT");
  const [reasonText, setReasonText] = useState("");
  const [refundMethod, setRefundMethod] =
    useState<CustomerRefundMethod>("CASH_MANUAL");
  const [refundStatus, setRefundStatus] =
    useState<CustomerRefundStatus>("REFUNDED_MANUAL");
  const [refundAmountOverride, setRefundAmountOverride] = useState("");
  const [manualRefundRef, setManualRefundRef] = useState("");
  const [returnNote, setReturnNote] = useState("");
  const [draftLines, setDraftLines] = useState<DraftReturnLine[]>([]);

  const [quoteData, setQuoteData] =
    useState<CustomerReturnQuoteResponse | null>(null);
  const [quoteLoading, setQuoteLoading] = useState(false);
  const [quoteError, setQuoteError] = useState("");

  const [submitBusy, setSubmitBusy] = useState(false);
  const [composerFeedback, setComposerFeedback] = useState<{
    tone: "success" | "danger";
    message: string;
  } | null>(null);
  const submitIdemRef = useRef<string | null>(null);

  const [drawerReturnId, setDrawerReturnId] = useState<string | null>(() =>
    /^cret_[0-9a-f]{16,24}$/.test(urlReturnId.trim())
      ? urlReturnId.trim()
      : null,
  );

  const applySaleDefaults = useCallback(
    (sale: ReturnableSaleOrderItem | null) => {
      submitIdemRef.current = null;
      if (!sale) {
        setSelectedSaleId("");
        setDraftLines([]);
        setQuoteData(null);
        return;
      }
      setSelectedSaleId(sale.sale_id);
      if (hasNothingToRefund(sale)) {
        setRefundMethod("NONE_UNPAID_ORDER");
        setRefundStatus("NO_REFUND_UNPAID_ORDER");
        setRefundAmountOverride("0");
      } else {
        const defMethod =
          sale.payment_method === "BANK_TRANSFER_MANUAL" ||
          sale.payment_method === "CARD_POS_MANUAL" ||
          sale.payment_method === "EWALLET_MANUAL"
            ? sale.payment_method
            : "CASH_MANUAL";
        setRefundMethod(defMethod);
        setRefundStatus("REFUNDED_MANUAL");
        setRefundAmountOverride("");
      }
      const firstLine =
        sale.lines.find((l) => l.remaining_returnable_qty_sold > 0) ??
        sale.lines[0];
      if (firstLine) {
        setDraftLines([
          {
            key: createClientActionKey("rline"),
            saleLineId: firstLine.sale_line_id,
            itemCondition: "RESTOCKABLE",
            returnQtySold: Math.max(
              1,
              Math.min(1, firstLine.remaining_returnable_qty_sold || 1),
            ),
            lineNote: "",
          },
        ]);
        setReturnDate((prevDate) =>
          sale.sale_date > prevDate ? sale.sale_date : prevDate,
        );
      } else {
        setDraftLines([]);
      }
    },
    [],
  );

  // Sync URL deep-link params
  useEffect(() => {
    const timer = window.setTimeout(() => {
      const nextTab = normalizeFinanceTab(urlTab, canViewSales);
      setActiveTab(nextTab);
      if (urlSaleId && canViewSales) {
        setSelectedSaleId(urlSaleId.trim());
      }
      if (/^cret_[0-9a-f]{16,24}$/.test(urlReturnId.trim()) && canViewSales) {
        setDrawerReturnId(urlReturnId.trim());
      }
    }, 0);
    return () => window.clearTimeout(timer);
  }, [urlTab, urlSaleId, urlReturnId, canViewSales]);

  // Load Org Locations once
  useEffect(() => {
    const controller = new AbortController();
    fetchOrgLocations(false, controller.signal)
      .then((res) => {
        if (!controller.signal.aborted) {
          setOrgLocations(
            res.items.filter(
              (item) => !item.is_system_unknown && item.status === "ACTIVE",
            ),
          );
        }
      })
      .catch(() => undefined);
    return () => controller.abort();
  }, []);

  const loadProfitability = useCallback(
    async (
      filters: ProfitabilityQueryFilters,
      signal?: AbortSignal,
      options?: { silent?: boolean },
    ) => {
      const silent = Boolean(options?.silent);
      const memory = `finance-profit|${JSON.stringify(filters)}`;
      if (!silent) {
        const last = recallAnswer<ProfitabilityReportResponse>(memory);
        if (last) setProfData(last);
        setProfStatus(last ? "success" : "loading");
        setProfError("");
      }
      try {
        const res = await fetchProfitabilityReport(filters, signal);
        if (!signal?.aborted) {
          rememberAnswer(memory, res);
          setProfData(res);
          setProfStatus("success");
          setProfError("");
        }
      } catch (err) {
        if (silent || (err instanceof DOMException && err.name === "AbortError")) {
          return;
        }
        if (!signal?.aborted) {
          setProfError(
            formatUserFacingError(
              err,
              "Không thể tải báo cáo lợi nhuận gộp và độ phủ giá vốn.",
            ),
          );
          setProfStatus("error");
        }
      }
    },
    [],
  );

  const loadValuation = useCallback(
    async (
      params: { locationId?: string; category?: string; q?: string },
      signal?: AbortSignal,
      options?: { silent?: boolean },
    ) => {
      const silent = Boolean(options?.silent);
      const memory = `finance-stock-value|${JSON.stringify(params)}`;
      if (!silent) {
        const last = recallAnswer<InventoryValuationCoverageResponse>(memory);
        if (last) setValData(last);
        setValStatus(last ? "success" : "loading");
        setValError("");
      }
      try {
        const res = await fetchInventoryCostCoverage(params, signal);
        if (!signal?.aborted) {
          rememberAnswer(memory, res);
          setValData(res);
          setValStatus("success");
          setValError("");
        }
      } catch (err) {
        if (silent || (err instanceof DOMException && err.name === "AbortError")) {
          return;
        }
        if (!signal?.aborted) {
          setValError(
            formatUserFacingError(
              err,
              "Không thể tải đối soát định giá tồn kho bình quân.",
            ),
          );
          setValStatus("error");
        }
      }
    },
    [],
  );

  const loadReturnsAndSales = useCallback(
    async (
      filters: CustomerReturnsQueryFilters,
      preferredSaleId?: string,
      signal?: AbortSignal,
      options?: { silent?: boolean },
    ) => {
      if (!canViewSales) {
        return;
      }
      const silent = Boolean(options?.silent);
      if (!silent) {
        setReturnsStatus("loading");
        setReturnsError("");
        setReturnableLoading(true);
      }
      try {
        const [retRes, salesRes] = await Promise.all([
          fetchCustomerReturns(filters, signal),
          fetchReturnableSales(
            { locationId: filters.locationId },
            signal,
          ),
        ]);
        if (!signal?.aborted) {
          setReturnsData(retRes);
          setReturnableSales(salesRes.items);
          setReturnsStatus("success");
          setReturnsError("");
          if (!silent && canOperateSales && salesRes.items.length > 0) {
            const target =
              (preferredSaleId
                ? salesRes.items.find((s) => s.sale_id === preferredSaleId)
                : null) ??
              salesRes.items.find((s) => s.has_remaining_returnable_qty) ??
              salesRes.items[0] ??
              null;
            applySaleDefaults(target);
          }
        }
      } catch (err) {
        if (silent || (err instanceof DOMException && err.name === "AbortError")) {
          return;
        }
        if (!signal?.aborted) {
          setReturnsError(
            formatUserFacingError(
              err,
              "Không thể tải danh sách phiếu khách trả hàng lúc này.",
            ),
          );
          setReturnsStatus("error");
        }
      } finally {
        if (!silent && !signal?.aborted) {
          setReturnableLoading(false);
        }
      }
    },
    [applySaleDefaults, canOperateSales, canViewSales],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadProfitability(appliedProfFilters, controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [appliedProfFilters, loadProfitability]);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadValuation(
        {
          locationId: valLocId || undefined,
          category: valCategory || undefined,
          q: valQ || undefined,
        },
        controller.signal,
      );
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [valLocId, valCategory, valQ, loadValuation]);

  useEffect(() => {
    if (!canViewSales) {
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadReturnsAndSales(
        appliedRetFilters,
        urlSaleId.trim() || selectedSaleId,
        controller.signal,
      );
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [appliedRetFilters, canViewSales, loadReturnsAndSales, urlSaleId]);

  useRealtimeDomains(
    ["purchasing_finance", "sales", "commerce_orders", "inventory", "products_pricing"],
    () => {
      void loadProfitability(appliedProfFilters, undefined, { silent: true });
      void loadValuation(
        {
          locationId: valLocId || undefined,
          category: valCategory || undefined,
          q: valQ || undefined,
        },
        undefined,
        { silent: true },
      );
      if (canViewSales) {
        void loadReturnsAndSales(appliedRetFilters, undefined, undefined, { silent: true });
      }
    },
    { debounceMs: 350 },
  );

  // Selected sale in composer
  const selectedSale = useMemo(
    () =>
      returnableSales.find((item) => item.sale_id === selectedSaleId) ?? null,
    [returnableSales, selectedSaleId],
  );

  const selectedSaleUnpaid = selectedSale !== null && hasNothingToRefund(selectedSale);

  // Live quote effect whenever composer inputs change
  useEffect(() => {
    const validLines: CustomerReturnLineInputPayload[] = draftLines
      .filter((l) => l.saleLineId && l.returnQtySold >= 1)
      .map((l) => ({
        sale_line_id: l.saleLineId,
        item_condition: l.itemCondition,
        return_quantity_sold: Math.trunc(l.returnQtySold),
        line_note: l.lineNote.trim() || null,
      }));
    if (!canViewSales || !selectedSale || validLines.length === 0) {
      return;
    }

    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setQuoteLoading(true);
      setQuoteError("");
      try {
        const res = await postCustomerReturnQuote(
          {
            sale_id: selectedSale.sale_id,
            return_date: returnDate || null,
            refund_method: refundMethod,
            refund_status: refundStatus,
            refund_amount: refundAmountOverride.trim() || null,
            lines: validLines,
          },
          controller.signal,
        );
        if (!controller.signal.aborted) {
          setQuoteData(res);
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        if (!controller.signal.aborted) {
          setQuoteData(null);
          setQuoteError(
            formatUserFacingError(
              err,
              "Không thể tạm tính phiếu trả hàng với thông số hiện tại.",
            ),
          );
        }
      } finally {
        if (!controller.signal.aborted) {
          setQuoteLoading(false);
        }
      }
    }, 180);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [
    canViewSales,
    selectedSale,
    returnDate,
    refundMethod,
    refundStatus,
    refundAmountOverride,
    draftLines,
  ]);

  const refreshAllData = useCallback(() => {
    void loadProfitability(appliedProfFilters);
    void loadValuation({
      locationId: valLocId || undefined,
      category: valCategory || undefined,
      q: valQ || undefined,
    });
    if (canViewSales) {
      void loadReturnsAndSales(appliedRetFilters, selectedSaleId);
    }
  }, [
    appliedProfFilters,
    appliedRetFilters,
    canViewSales,
    loadProfitability,
    loadReturnsAndSales,
    loadValuation,
    selectedSaleId,
    valCategory,
    valLocId,
    valQ,
  ]);

  const handleAddReturnLine = () => {
    if (!selectedSale) {
      return;
    }
    const candidate =
      selectedSale.lines.find(
        (l) =>
          !draftLines.some(
            (d) =>
              d.saleLineId === l.sale_line_id &&
              d.itemCondition === "RESTOCKABLE",
          ),
      ) ?? selectedSale.lines[0];
    if (!candidate) {
      return;
    }
    const usedRestock = draftLines.some(
      (d) =>
        d.saleLineId === candidate.sale_line_id &&
        d.itemCondition === "RESTOCKABLE",
    );
    submitIdemRef.current = null;
    setDraftLines((prev) => [
      ...prev,
      {
        key: createClientActionKey("rline"),
        saleLineId: candidate.sale_line_id,
        itemCondition: usedRestock ? "DAMAGED" : "RESTOCKABLE",
        returnQtySold: 1,
        lineNote: "",
      },
    ]);
  };

  const handleCreateReturn = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!canOperateSales || !selectedSale || submitBusy) {
      return;
    }
    if (reasonText.trim().length < 3) {
      setComposerFeedback({
        tone: "danger",
        message: "Vui lòng nhập lý do khách trả hàng cụ thể (tối thiểu 3 ký tự).",
      });
      return;
    }
    if (draftLines.length === 0) {
      setComposerFeedback({
        tone: "danger",
        message: "Vui lòng chọn ít nhất 1 dòng mặt hàng cần trả.",
      });
      return;
    }
    if (!submitIdemRef.current) {
      submitIdemRef.current = createClientActionKey("post_cret");
    }
    setSubmitBusy(true);
    setComposerFeedback(null);
    try {
      const created = await createCustomerReturn({
        sale_id: selectedSale.sale_id,
        return_date: returnDate || null,
        return_reason_category: reasonCategory,
        return_reason: reasonText.trim(),
        refund_method: refundMethod,
        refund_status: refundStatus,
        refund_amount: refundAmountOverride.trim() || null,
        manual_refund_ref: manualRefundRef.trim() || null,
        note: returnNote.trim() || null,
        idempotency_key: submitIdemRef.current,
        lines: draftLines.map((l) => ({
          sale_line_id: l.saleLineId,
          item_condition: l.itemCondition,
          return_quantity_sold: Math.trunc(l.returnQtySold),
          line_note: l.lineNote.trim() || null,
        })),
      });
      submitIdemRef.current = null;
      setReasonText("");
      setManualRefundRef("");
      setReturnNote("");
      setComposerFeedback({
        tone: "success",
        message: `Đã ghi sổ phiếu trả hàng ${created.return_code} (nhập lại ${formatNumberVi(created.total_restocked_base_qty)}, hủy hỏng ${formatNumberVi(created.total_damaged_base_qty)} đơn vị; hoàn thủ công ${formatSignedVndString(created.refund_amount)}).`,
      });
      setDrawerReturnId(created.return_id);
      refreshAllData();
    } catch (err) {
      setComposerFeedback({
        tone: "danger",
        message: formatUserFacingError(
          err,
          "Không thể ghi sổ phiếu trả hàng. Vui lòng kiểm tra số lượng và trần hoàn tiền.",
        ),
      });
    } finally {
      setSubmitBusy(false);
    }
  };

  const handleReturnUpdatedFromDrawer = useCallback(() => {
    refreshAllData();
  }, [refreshAllData]);

  const availableCategories = useMemo(() => {
    const set = new Set<string>();
    for (const row of profData?.by_category ?? []) {
      if (row.category) {
        set.add(row.category);
      }
    }
    for (const row of valData?.items ?? []) {
      if (row.category) {
        set.add(row.category);
      }
    }
    return Array.from(set).sort((a, b) => a.localeCompare(b, "vi"));
  }, [profData?.by_category, valData?.items]);

  const chartSeries = useMemo(() => {
    return (profData?.daily_series ?? []).slice(-30).map((pt) => ({
      dateLabel: formatDateVi(pt.date),
      netRevenue: Number(pt.net_revenue_after_returns_vnd || "0"),
      verifiedGrossProfit:
        pt.verified_gross_profit_vnd !== null
          ? Number(pt.verified_gross_profit_vnd)
          : null,
    }));
  }, [profData?.daily_series]);

  const visibleTabs = useMemo(
    () => FINANCE_TABS.filter((t) => !t.requiresSalesView || canViewSales),
    [canViewSales],
  );

  const profCovMeta = profData
    ? getProfitabilityCoverageMeta(profData.cost_coverage_status)
    : null;

  return (
    <div className="@container min-w-0 space-y-4" data-testid="finance-workspace">
      {/* Unified Workflow Tab & Primary Action Toolbar */}
      <div className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-xl border border-border bg-surface px-3 py-2 shadow-xs">
          <div
            role="tablist"
            aria-label="Các phân vùng trả hàng, giá vốn và lợi nhuận gộp"
            className="-mx-1 flex min-w-0 max-w-full items-center gap-1.5 overflow-x-auto px-1"
          >
            {visibleTabs.map((tab) => {
              const selected = activeTab === tab.id;
              return (
                <button
                  key={tab.id}
                  type="button"
                  role="tab"
                  aria-selected={selected}
                  data-testid={`finance-tab-${tab.id}`}
                  onClick={() => setActiveTab(tab.id)}
                  className={cn(
                    "h-9 shrink-0 rounded-lg px-3.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    selected
                      ? "bg-navy-900 text-white shadow-xs"
                      : "text-text-secondary hover:bg-neutral hover:text-on-surface",
                  )}
                >
                  {tab.label}
                </button>
              );
            })}
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="teal" className="whitespace-nowrap">
              Giá vốn bình quân gia quyền
            </Badge>
            <button
              type="button"
              aria-expanded={showRules}
              aria-controls="finance-accounting-rules"
              onClick={() => setShowRules((prev) => !prev)}
              className="inline-flex h-8 items-center gap-1 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium whitespace-nowrap text-text-secondary transition-colors hover:bg-neutral hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <ShieldCheck className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span>Quy tắc nghiệp vụ</span>
              <ChevronDown
                className={cn(
                  "h-3.5 w-3.5 transition-transform",
                  showRules ? "rotate-180" : "",
                )}
                aria-hidden="true"
              />
            </button>
            {canViewSales ? (
              <Link
                href="/sales?tab=operational"
                className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium whitespace-nowrap text-on-surface hover:bg-neutral"
              >
                <ShoppingCart className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                <span>Đơn bán vận hành</span>
              </Link>
            ) : null}
            <Link
              href="/inventory"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium whitespace-nowrap text-on-surface hover:bg-neutral"
            >
              <Boxes className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span>Sổ kho</span>
            </Link>
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={refreshAllData}
              data-testid="finance-refresh-btn"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Làm mới</span>
            </Button>
            {canViewSales && canOperateSales ? (
              <Button
                type="button"
                size="sm"
                variant="primary"
                data-testid="finance-open-return-cta"
                onClick={() => {
                  setActiveTab("returns");
                  window.setTimeout(() => {
                    returnComposerRef.current?.scrollIntoView({
                      behavior: "smooth",
                      block: "nearest",
                    });
                  }, 50);
                }}
              >
                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Ghi nhận khách trả</span>
              </Button>
            ) : null}
          </div>
        </div>

        {showRules ? (
          <div
            id="finance-accounting-rules"
            className="rounded-xl border border-border bg-surface-subtle/80 px-3.5 py-2.5 text-xs leading-relaxed text-text-secondary"
          >
            <p>
              <strong className="text-on-surface">
                Quy chuẩn hạch toán lợi nhuận gộp vận hành:
              </strong>{" "}
              Giá vốn được khóa theo bình quân gia quyền xác thực ngay tại thời điểm
              xuất bán (phiếu nhập mua mới không sửa ngược lợi nhuận quá khứ). Hàng
              khách trả nguyên vẹn nhập lại tồn khả dụng và đảo đúng giá vốn gốc lúc
              xuất; các giao dịch thiếu giá vốn nhập giữ nguyên{" "}
              <strong className="text-on-surface">Chưa đủ dữ liệu giá vốn</strong> (tuyệt
              đối không gán bằng 0 ₫), và chỉ số hiển thị là{" "}
              <strong className="text-on-surface">lợi nhuận gộp</strong> trước chi phí
              quản lý, bán hàng (không phải lợi nhuận ròng).
            </p>
          </div>
        ) : null}
      </div>

      {canViewCost ? null : <CostHiddenNotice hidden="giá vốn, lợi nhuận và giá trị tồn" />}

      {/* TAB 1: PROFITABILITY & COST COVERAGE */}
      {activeTab === "profitability" ? (
        <div className="min-w-0 space-y-4" data-testid="finance-profitability-panel">
          <Card className="min-w-0">
            <CardContent className="p-3">
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  setAppliedProfFilters({
                    startDate: profStartDate || undefined,
                    endDate: profEndDate || undefined,
                    locationId: profLocId || undefined,
                    category: profCategory || undefined,
                  });
                }}
                className="grid min-w-0 grid-cols-1 items-end gap-2.5 sm:grid-cols-2 lg:grid-cols-12"
              >
                <div className="min-w-0 lg:col-span-2">
                  <label
                    htmlFor="prof-start-date"
                    className="mb-1 block text-[11px] font-medium text-text-secondary"
                  >
                    Từ ngày
                  </label>
                  <input
                    id="prof-start-date"
                    type="date"
                    value={profStartDate}
                    onChange={(e) => setProfStartDate(e.target.value)}
                    className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                  />
                </div>
                <div className="min-w-0 lg:col-span-2">
                  <label
                    htmlFor="prof-end-date"
                    className="mb-1 block text-[11px] font-medium text-text-secondary"
                  >
                    Đến ngày
                  </label>
                  <input
                    id="prof-end-date"
                    type="date"
                    value={profEndDate}
                    onChange={(e) => setProfEndDate(e.target.value)}
                    className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                  />
                </div>
                <div className="min-w-0 lg:col-span-3">
                  <label
                    htmlFor="prof-loc-filter"
                    className="mb-1 block text-[11px] font-medium text-text-secondary"
                  >
                    Cửa hàng / đơn vị
                  </label>
                  <select
                    id="prof-loc-filter"
                    value={profLocId}
                    onChange={(e) => setProfLocId(e.target.value)}
                    className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                    data-testid="prof-location-select"
                  >
                    <option value="">Tất cả đơn vị được cấp</option>
                    {orgLocations.map((loc) => (
                      <option key={loc.location_id} value={loc.location_id}>
                        {loc.location_name} ({loc.location_code})
                      </option>
                    ))}
                  </select>
                </div>
                <div className="min-w-0 lg:col-span-2">
                  <label
                    htmlFor="prof-cat-filter"
                    className="mb-1 block text-[11px] font-medium text-text-secondary"
                  >
                    Danh mục mặt hàng
                  </label>
                  <select
                    id="prof-cat-filter"
                    value={profCategory}
                    onChange={(e) => setProfCategory(e.target.value)}
                    className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                    data-testid="prof-category-select"
                  >
                    <option value="">Tất cả danh mục</option>
                    {availableCategories.map((cat) => (
                      <option key={cat} value={cat}>
                        {cat}
                      </option>
                    ))}
                  </select>
                </div>
                <div className="flex items-center gap-2 sm:col-span-2 lg:col-span-3">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-9 whitespace-nowrap border-emerald-200 bg-emerald-50/70 text-emerald-800 hover:bg-emerald-100"
                    data-testid="prof-today-btn"
                    onClick={() => {
                      const today = todayIsoLocal();
                      setProfStartDate(today);
                      setProfEndDate(today);
                      setAppliedProfFilters({
                        startDate: today,
                        endDate: today,
                        locationId: profLocId || undefined,
                        category: profCategory || undefined,
                      });
                    }}
                  >
                    Hôm nay
                  </Button>
                  <Button
                    type="submit"
                    size="sm"
                    className="h-9 flex-1 whitespace-nowrap"
                    data-testid="prof-apply-btn"
                  >
                    Lọc báo cáo
                  </Button>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-9 whitespace-nowrap"
                    onClick={() => {
                      setProfStartDate("");
                      setProfEndDate("");
                      setProfLocId("");
                      setProfCategory("");
                      setAppliedProfFilters({});
                    }}
                  >
                    Đặt lại
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>

          {profStatus === "loading" && !profData ? (
            <div className="space-y-4" aria-label="Đang tải báo cáo lợi nhuận gộp">
              <div className="grid grid-cols-1 gap-4 @md:grid-cols-2 @4xl:grid-cols-4">
                <Skeleton className="h-28 rounded-xl" />
                <Skeleton className="h-28 rounded-xl" />
                <Skeleton className="h-28 rounded-xl" />
                <Skeleton className="h-28 rounded-xl" />
              </div>
              <Skeleton className="h-72 rounded-xl" />
            </div>
          ) : profStatus === "error" ? (
            <Card>
              <CardContent className="p-6">
                <div
                  role="alert"
                  className="rounded-xl border border-danger-border bg-danger-bg/60 p-4 text-sm text-danger-text"
                >
                  <p className="font-semibold">{profError}</p>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="mt-3"
                    onClick={() => void loadProfitability(appliedProfFilters)}
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Thử lại</span>
                  </Button>
                </div>
              </CardContent>
            </Card>
          ) : profData && profCovMeta ? (
            <>
              {/* 4 Primary Profitability & Coverage Cards */}
              <div className="grid min-w-0 grid-cols-1 gap-3 @md:grid-cols-2 @4xl:grid-cols-4">
                <Card className="bg-navy-900 text-white">
                  <CardContent className="p-3.5">
                    <p className="text-xs text-on-navy-muted">
                      Doanh thu thuần sau trả hàng
                    </p>
                    <p
                      className="mt-1 text-xl font-bold tabular-nums whitespace-nowrap"
                      data-testid="prof-card-net-revenue"
                    >
                      {formatSignedVndString(profData.net_revenue_after_returns_vnd)}
                    </p>
                    <p className="mt-1 text-[11px] text-on-navy-muted tabular-nums">
                      Bán gộp{" "}
                      <span className="whitespace-nowrap">
                        {formatSignedVndString(profData.gross_sales_revenue_vnd)}
                      </span>{" "}
                      · Trả hàng{" "}
                      <span className="whitespace-nowrap">
                        -{formatSignedVndString(profData.customer_returns_revenue_vnd)}
                      </span>
                    </p>
                  </CardContent>
                </Card>

                <Card>
                  <CardContent className="p-3.5">
                    <p className="text-xs text-text-muted">
                      {profData.cost_coverage_status === "FULL_VERIFIED"
                        ? "Tổng giá vốn xuất bán ròng"
                        : "Giá vốn ròng (phạm vi đủ giá vốn)"}
                    </p>
                    <p
                      className="mt-1 text-xl font-bold text-on-surface tabular-nums whitespace-nowrap"
                      data-testid="prof-card-net-cogs"
                    >
                      {profData.cost_coverage_status === "FULL_VERIFIED"
                        ? formatNullableVndOrUnknown(
                            profData.total_net_cogs_vnd,
                            unknownCost,
                          )
                        : formatNullableVndOrUnknown(
                            profData.verified_net_cogs_vnd,
                            unknownCost,
                          )}
                    </p>
                    <p className="mt-1 text-[11px] text-text-secondary tabular-nums">
                      Đảo nhập lại:{" "}
                      <span className="whitespace-nowrap">
                        {formatNullableVndOrUnknown(
                          profData.verified_restock_cogs_reversed_vnd,
                          "—",
                        )}
                      </span>{" "}
                      · Hủy hỏng:{" "}
                      <span className="whitespace-nowrap">
                        {formatNullableVndOrUnknown(
                          profData.verified_damaged_return_cost_vnd,
                          "—",
                        )}
                      </span>
                    </p>
                  </CardContent>
                </Card>

                <Card>
                  <CardContent className="p-3.5">
                    <p className="text-xs text-text-muted">
                      {profData.cost_coverage_status === "FULL_VERIFIED"
                        ? "Lợi nhuận gộp vận hành"
                        : "Lợi nhuận gộp (phạm vi đủ giá vốn)"}
                    </p>
                    <p
                      className="mt-1 text-xl font-bold text-on-surface tabular-nums whitespace-nowrap"
                      data-testid="prof-card-gross-profit"
                    >
                      {profData.cost_coverage_status === "FULL_VERIFIED"
                        ? formatNullableVndOrUnknown(
                            profData.total_gross_profit_vnd,
                            unknownCost,
                          )
                        : formatNullableVndOrUnknown(
                            profData.verified_gross_profit_vnd,
                            unknownCost,
                          )}
                    </p>
                    <p className="mt-1 text-[11px] text-text-secondary tabular-nums">
                      Tỷ suất gộp:{" "}
                      <span className="whitespace-nowrap">
                        {profData.cost_coverage_status === "FULL_VERIFIED"
                          ? formatMarginPctVi(profData.total_gross_margin_pct, "—")
                          : formatMarginPctVi(profData.verified_gross_margin_pct, "—")}
                      </span>{" "}
                      (trước chi phí vận hành)
                    </p>
                  </CardContent>
                </Card>

                <Card>
                  <CardContent className="p-3.5">
                    <div className="flex flex-wrap items-center justify-between gap-1.5">
                      <p className="text-xs text-text-muted">Độ phủ giá vốn xác thực</p>
                      <Badge variant={profCovMeta.variant} className="whitespace-nowrap">
                        {profCovMeta.shortLabel}
                      </Badge>
                    </div>
                    <p
                      className="mt-1 text-xl font-bold text-on-surface tabular-nums whitespace-nowrap"
                      data-testid="prof-card-coverage-pct"
                    >
                      {formatCoveragePctVi(
                        profData.cost_coverage_revenue_pct,
                        profData.cost_coverage_status,
                      )}
                    </p>
                    <p className="mt-1 text-[11px] text-text-secondary tabular-nums">
                      {formatNumberVi(profData.verified_lines_count)} dòng đủ giá vốn ·{" "}
                      {formatNumberVi(profData.unverified_lines_count)} dòng chưa rõ giá
                    </p>
                  </CardContent>
                </Card>
              </div>

              {/* Partial / Missing Cost Explicit Separation Banner */}
              {profData.cost_coverage_status === "PARTIAL_VERIFIED" ||
              profData.cost_coverage_status === "NO_VERIFIED_COST" ? (
                <div
                  className="rounded-xl border border-warning-border bg-warning-bg/55 px-3.5 py-2.5 text-xs text-warning-text"
                  data-testid="prof-partial-coverage-banner"
                >
                  <div className="flex items-start gap-2.5">
                    <AlertTriangle
                      className="mt-0.5 h-4 w-4 shrink-0"
                      aria-hidden="true"
                    />
                    <div className="space-y-0.5">
                      <p className="font-semibold">
                        Phân tách minh bạch phần đủ giá vốn và phần chưa rõ giá vốn
                      </p>
                      <p>
                        Trong phạm vi đang xem có{" "}
                        <strong className="tabular-nums whitespace-nowrap">
                          {formatSignedVndString(
                            profData.unverified_scope_net_revenue_vnd,
                          )}
                        </strong>{" "}
                        doanh thu phát sinh từ hàng tồn mở sổ đầu kỳ hoặc lịch sử tệp
                        chưa có phiếu nhập mua xác thực. Vì vậy{" "}
                        <strong>
                          tổng lợi nhuận gộp toàn phạm vi được giữ trạng thái &ldquo;Chưa
                          đủ 100% giá vốn&rdquo;
                        </strong>{" "}
                        (không tự ý coi giá vốn bằng 0 làm phồng lợi nhuận). Riêng phần
                        đủ giá vốn (
                        <strong className="tabular-nums whitespace-nowrap">
                          {formatSignedVndString(
                            profData.verified_scope_net_revenue_vnd,
                          )}
                        </strong>
                        ){" "}
                        {canViewCost ? (
                          <>
                            ghi nhận lợi nhuận gộp{" "}
                            <strong className="tabular-nums whitespace-nowrap">
                              {formatNullableVndOrUnknown(
                                profData.verified_gross_profit_vnd,
                                "Chưa xác định",
                              )}
                            </strong>
                            .
                          </>
                        ) : (
                          "đã có lợi nhuận gộp nhưng tài khoản này không có quyền xem."
                        )}
                      </p>
                    </div>
                  </div>
                </div>
              ) : null}

              {/* Daily Chart */}
              {chartSeries.length > 0 ? (
                <Card className="min-w-0">
                  <CardHeader className="pb-2">
                    <CardTitle className="flex items-center gap-2 text-base">
                      <TrendingUp className="h-4 w-4 text-primary" aria-hidden="true" />
                      <span>
                        Diễn biến doanh thu thuần sau trả và lợi nhuận gộp theo ngày
                      </span>
                    </CardTitle>
                    <CardDescription>
                      Cột biểu diễn doanh thu sau trả hàng; đường biểu diễn lợi nhuận gộp
                      của các giao dịch đã có giá vốn xác thực (tối đa 30 ngày gần nhất).
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="h-[260px] w-full min-w-0">
                      <ResponsiveContainer width="100%" height="100%">
                        <ComposedChart data={chartSeries}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                          <XAxis
                            dataKey="dateLabel"
                            tick={{ fontSize: 11, fill: "#475569" }}
                          />
                          <YAxis
                            tick={{ fontSize: 11, fill: "#475569" }}
                            tickFormatter={(v: number) =>
                              Math.abs(v) >= 1_000_000
                                ? `${(v / 1_000_000).toFixed(1)}tr`
                                : `${Math.round(v / 1_000)}k`
                            }
                          />
                          <Tooltip
                            formatter={(val: unknown, name: unknown) => [
                              typeof val === "number"
                                ? formatSignedVndString(String(Math.round(val)))
                                : "Chưa rõ giá vốn",
                              name === "netRevenue"
                                ? "Doanh thu sau trả"
                                : "Lợi nhuận gộp (đủ giá vốn)",
                            ]}
                          />
                          <Bar
                            dataKey="netRevenue"
                            name="netRevenue"
                            fill="#0f766e"
                            radius={[4, 4, 0, 0]}
                            maxBarSize={36}
                            isAnimationActive={false}
                          />
                          <Line
                            type="monotone"
                            dataKey="verifiedGrossProfit"
                            name="verifiedGrossProfit"
                            stroke="#1e293b"
                            strokeWidth={2}
                            dot={{ r: 3 }}
                            connectNulls
                            isAnimationActive={false}
                          />
                        </ComposedChart>
                      </ResponsiveContainer>
                    </div>
                  </CardContent>
                </Card>
              ) : null}

              {/* Product Profitability Breakdown */}
              <Card className="min-w-0">
                <CardHeader className="pb-3">
                  <CardTitle className="text-base">
                    Lợi nhuận gộp vận hành, hoàn trả và độ phủ giá vốn theo mặt hàng (
                    {formatNumberVi(profData.by_product.length)})
                  </CardTitle>
                  <CardDescription>
                    Các mặt hàng thiếu giá vốn nhập giữ nguyên nhãn &ldquo;Chưa xác định
                    giá vốn&rdquo;, tuyệt đối không hiển thị giá vốn bằng 0 ₫.
                  </CardDescription>
                </CardHeader>
                <CardContent>
                  {profData.by_product.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-border p-8 text-center text-xs text-text-muted">
                      Chưa phát sinh giao dịch bán hoặc trả hàng trong phạm vi lọc hiện tại.
                    </div>
                  ) : (
                    <>
                      <div className="hidden overflow-x-auto @2xl:block">
                        <table
                          className="min-w-full divide-y divide-border text-left text-xs"
                          data-testid="prof-products-table"
                        >
                          <thead className="bg-surface-subtle font-semibold text-text-secondary">
                            <tr>
                              <th className="px-3 py-2.5">Mặt hàng</th>
                              <th className="px-2.5 py-2.5 text-right">Đã bán / Trả</th>
                              <th className="px-2.5 py-2.5 text-right">Doanh thu sau trả</th>
                              <th className="px-2.5 py-2.5">Độ phủ giá vốn</th>
                              <th className="px-2.5 py-2.5 text-right">Giá vốn ròng</th>
                              <th className="px-2.5 py-2.5 text-right">Lợi nhuận gộp</th>
                              <th className="px-3 py-2.5 text-right">Tỷ suất gộp</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border">
                            {profData.by_product.map((row) => {
                              const rowCov = getProfitabilityCoverageMeta(
                                row.cost_coverage_status,
                              );
                              return (
                                <tr key={row.product_code || row.external_product_id} className="hover:bg-neutral/50">
                                  <td className="px-3 py-2.5">
                                    <p className="font-medium text-on-surface">
                                      {row.product_name}
                                    </p>
                                    <p className="text-[11px] text-text-muted">
                                      <span className="font-mono">
                                        {row.product_code || row.external_product_id}
                                      </span>{" "}
                                      · {row.category}
                                    </p>
                                  </td>
                                  <td className="px-2.5 py-2.5 text-right tabular-nums">
                                    <p className="font-medium text-on-surface">
                                      {formatNumberVi(row.sold_base_units)}
                                    </p>
                                    <p className="text-[11px] text-text-muted">
                                      Trả: {formatNumberVi(row.returned_base_units)} (hỏng{" "}
                                      {formatNumberVi(row.damaged_base_units)})
                                    </p>
                                  </td>
                                  <td className="px-2.5 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                                    {formatSignedVndString(row.net_revenue_after_returns_vnd)}
                                  </td>
                                  <td className="px-2.5 py-2.5">
                                    <Badge variant={rowCov.variant} className="whitespace-nowrap">
                                      {rowCov.shortLabel}
                                    </Badge>
                                  </td>
                                  <td className="px-2.5 py-2.5 text-right tabular-nums whitespace-nowrap">
                                    {row.cost_coverage_status === "FULL_VERIFIED"
                                      ? formatNullableVndOrUnknown(
                                          row.total_net_cogs_vnd,
                                          unknownCost,
                                        )
                                      : formatNullableVndOrUnknown(
                                          row.verified_net_cogs_vnd,
                                          unknownCost,
                                        )}
                                  </td>
                                  <td className="px-2.5 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                                    {row.cost_coverage_status === "FULL_VERIFIED"
                                      ? formatNullableVndOrUnknown(
                                          row.total_gross_profit_vnd,
                                          unknownCost,
                                        )
                                      : formatNullableVndOrUnknown(
                                          row.verified_gross_profit_vnd,
                                          unknownCost,
                                        )}
                                  </td>
                                  <td className="px-3 py-2.5 text-right tabular-nums whitespace-nowrap">
                                    {row.cost_coverage_status === "FULL_VERIFIED"
                                      ? formatMarginPctVi(row.total_gross_margin_pct)
                                      : formatMarginPctVi(row.verified_gross_margin_pct)}
                                  </td>
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>

                      <div className="space-y-2.5 @2xl:hidden">
                        {profData.by_product.map((row) => {
                          const rowCov = getProfitabilityCoverageMeta(
                            row.cost_coverage_status,
                          );
                          return (
                            <div
                              key={row.product_code || row.external_product_id}
                              className="rounded-xl border border-border bg-surface p-3 text-xs"
                            >
                              <div className="flex flex-wrap items-start justify-between gap-2">
                                <div className="min-w-0">
                                  <p className="font-semibold text-on-surface">
                                    {row.product_name}
                                  </p>
                                  <p className="font-mono text-[11px] text-text-muted">
                                    {row.product_code || row.external_product_id} · {row.category}
                                  </p>
                                </div>
                                <Badge variant={rowCov.variant} className="whitespace-nowrap">
                                  {rowCov.shortLabel}
                                </Badge>
                              </div>
                              <div className="mt-2 grid grid-cols-2 gap-2 tabular-nums">
                                <div>
                                  <span className="text-text-muted">Doanh thu sau trả:</span>
                                  <p className="font-semibold text-on-surface whitespace-nowrap">
                                    {formatSignedVndString(row.net_revenue_after_returns_vnd)}
                                  </p>
                                </div>
                                <div>
                                  <span className="text-text-muted">Lợi nhuận gộp:</span>
                                  <p className="font-semibold text-on-surface whitespace-nowrap">
                                    {formatNullableVndOrUnknown(
                                      row.cost_coverage_status === "FULL_VERIFIED"
                                        ? row.total_gross_profit_vnd
                                        : row.verified_gross_profit_vnd,
                                      unknownCost,
                                    )}
                                  </p>
                                </div>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </>
                  )}
                </CardContent>
              </Card>

              {/* Store & Category Breakdown Grid */}
              <div className="grid min-w-0 grid-cols-1 gap-4 @3xl:grid-cols-2">
                <Card className="min-w-0">
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm">
                      Theo cửa hàng / chi nhánh ({formatNumberVi(profData.by_location.length)})
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2">
                    {profData.by_location.length === 0 ? (
                      <p className="text-xs text-text-muted">Chưa có dữ liệu chi nhánh.</p>
                    ) : (
                      profData.by_location.map((loc) => {
                        const cMeta = getProfitabilityCoverageMeta(
                          loc.cost_coverage_status,
                        );
                        return (
                          <div
                            key={loc.location_id}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-subtle/50 p-3 text-xs"
                          >
                            <div className="min-w-0">
                              <p className="font-semibold text-on-surface">
                                {loc.location_name}{" "}
                                <span className="font-mono font-normal text-text-muted">
                                  ({loc.location_code})
                                </span>
                              </p>
                              <div className="mt-1 flex flex-wrap items-center gap-1.5">
                                <Badge variant={cMeta.variant} className="whitespace-nowrap">
                                  {cMeta.shortLabel}
                                </Badge>
                                <span className="text-[11px] text-text-secondary tabular-nums">
                                  Đã trả: {formatNumberVi(loc.returned_base_units)} đơn vị
                                </span>
                              </div>
                            </div>
                            <div className="text-right tabular-nums">
                              <p className="font-semibold text-on-surface whitespace-nowrap">
                                {formatSignedVndString(loc.net_revenue_after_returns_vnd)}
                              </p>
                              <p className="text-[11px] text-text-secondary whitespace-nowrap">
                                Lợi nhuận gộp:{" "}
                                {formatNullableVndOrUnknown(
                                  loc.cost_coverage_status === "FULL_VERIFIED"
                                    ? loc.total_gross_profit_vnd
                                    : loc.verified_gross_profit_vnd,
                                  unknownCost,
                                )}
                              </p>
                            </div>
                          </div>
                        );
                      })
                    )}
                  </CardContent>
                </Card>

                <Card className="min-w-0">
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm">
                      Theo danh mục hàng hóa ({formatNumberVi(profData.by_category.length)})
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2">
                    {profData.by_category.length === 0 ? (
                      <p className="text-xs text-text-muted">Chưa có dữ liệu danh mục.</p>
                    ) : (
                      profData.by_category.map((cat) => {
                        const cMeta = getProfitabilityCoverageMeta(
                          cat.cost_coverage_status,
                        );
                        return (
                          <div
                            key={cat.category}
                            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-subtle/50 p-3 text-xs"
                          >
                            <div className="min-w-0">
                              <p className="font-semibold text-on-surface">
                                {cat.category}
                              </p>
                              <div className="mt-1 flex flex-wrap items-center gap-1.5">
                                <Badge variant={cMeta.variant} className="whitespace-nowrap">
                                  {cMeta.shortLabel}
                                </Badge>
                                <span className="text-[11px] text-text-secondary tabular-nums">
                                  Bán {formatNumberVi(cat.sold_base_units)} · Trả{" "}
                                  {formatNumberVi(cat.returned_base_units)}
                                </span>
                              </div>
                            </div>
                            <div className="text-right tabular-nums">
                              <p className="font-semibold text-on-surface whitespace-nowrap">
                                {formatSignedVndString(cat.net_revenue_after_returns_vnd)}
                              </p>
                              <p className="text-[11px] text-text-secondary whitespace-nowrap">
                                Lợi nhuận gộp:{" "}
                                {formatNullableVndOrUnknown(
                                  cat.cost_coverage_status === "FULL_VERIFIED"
                                    ? cat.total_gross_profit_vnd
                                    : cat.verified_gross_profit_vnd,
                                  unknownCost,
                                )}
                              </p>
                            </div>
                          </div>
                        );
                      })
                    )}
                  </CardContent>
                </Card>
              </div>
            </>
          ) : null}
        </div>
      ) : null}

      {/* TAB 2: CUSTOMER RETURNS & MANUAL REFUNDS */}
      {activeTab === "returns" && canViewSales ? (
        <div className="min-w-0 space-y-4" data-testid="finance-returns-panel">
          {canOperateSales ? (
            <div ref={returnComposerRef} className="min-w-0">
            <Card className="min-w-0" data-testid="customer-return-composer">
              <CardHeader className="pb-3">
                <CardTitle className="flex items-center gap-2 text-base">
                  <RotateCcw className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>
                    Lập phiếu khách trả hàng gắn hóa đơn bán vận hành gốc
                  </span>
                </CardTitle>
                <CardDescription>
                  Hàng nguyên vẹn được nhập lại tồn khả dụng và đảo đúng giá vốn lịch sử
                  lúc xuất bán; hàng hư hỏng được xuất hủy ngay không cộng lại tồn khả dụng
                  và giữ chi phí trong giá vốn. Hoàn tiền chỉ ghi nhận thủ công tại quầy,
                  không gọi giao dịch ngân hàng trực tuyến.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {composerFeedback ? (
                  <div
                    role="alert"
                    className={cn(
                      "mb-4 rounded-xl border p-3.5 text-xs",
                      composerFeedback.tone === "success"
                        ? "border-success-border bg-success-bg text-success-text"
                        : "border-danger-border bg-danger-bg text-danger-text",
                    )}
                    data-testid="return-composer-feedback"
                  >
                    {composerFeedback.message}
                  </div>
                ) : null}

                {returnableLoading && returnableSales.length === 0 ? (
                  <Skeleton className="h-48 w-full rounded-xl" />
                ) : returnableSales.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-border bg-neutral p-6 text-center text-xs text-text-secondary">
                    Hiện chưa có hóa đơn bán vận hành nào ở trạng thái đã chốt xuất kho để
                    lập phiếu trả hàng.{" "}
                    <Link
                      href="/sales?tab=operational"
                      className="font-semibold text-primary hover:underline"
                    >
                      Mở phân hệ đơn bán vận hành →
                    </Link>
                  </div>
                ) : (
                  <form
                    onSubmit={(e) => void handleCreateReturn(e)}
                    className="space-y-4"
                  >
                    <div className="grid min-w-0 grid-cols-1 gap-3 @md:grid-cols-2 @3xl:grid-cols-4">
                      <div className="min-w-0 @md:col-span-2">
                        <label
                          htmlFor="ret-sale-select"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Hóa đơn bán vận hành gốc (đã chốt xuất kho)
                        </label>
                        <select
                          id="ret-sale-select"
                          value={selectedSaleId}
                          onChange={(e) => {
                            const found =
                              returnableSales.find(
                                (item) => item.sale_id === e.target.value,
                              ) ?? null;
                            applySaleDefaults(found);
                          }}
                          className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                          data-testid="ret-sale-select"
                        >
                          {returnableSales.map((s) => (
                            <option key={s.sale_id} value={s.sale_id}>
                              {s.sale_code} · {s.location_name} · Ngày{" "}
                              {formatDateVi(s.sale_date)} · Trần còn hoàn{" "}
                              {formatSignedVndString(
                                s.remaining_order_refundable_amount,
                              )}
                              {!s.has_remaining_returnable_qty ? " (Đã trả hết)" : ""}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div className="min-w-0">
                        <label
                          htmlFor="ret-date-input"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Ngày nhận trả hàng
                        </label>
                        <input
                          id="ret-date-input"
                          type="date"
                          value={returnDate}
                          onChange={(e) => {
                            submitIdemRef.current = null;
                            setReturnDate(e.target.value);
                          }}
                          className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                          data-testid="ret-date-input"
                        />
                      </div>

                      <div className="min-w-0">
                        <label
                          htmlFor="ret-reason-cat"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Nhóm lý do trả hàng
                        </label>
                        <select
                          id="ret-reason-cat"
                          value={reasonCategory}
                          onChange={(e) => {
                            submitIdemRef.current = null;
                            setReasonCategory(
                              e.target.value as ReturnReasonCategory,
                            );
                          }}
                          className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                          data-testid="ret-reason-category"
                        >
                          <option value="DEFECTIVE_PRODUCT">
                            Lỗi chất lượng sản phẩm
                          </option>
                          <option value="PACKAGING_DAMAGE">
                            Bao bì móp rách khi mở hộp
                          </option>
                          <option value="CUSTOMER_CHANGED_MIND">
                            Khách đổi ý trả hàng nguyên vẹn
                          </option>
                          <option value="WRONG_ITEM">
                            Giao nhầm mặt hàng / quy cách
                          </option>
                          <option value="EXPIRY_ISSUE">
                            Cận hạn / quá hạn sử dụng
                          </option>
                          <option value="OTHER">Lý do vận hành khác</option>
                        </select>
                      </div>
                    </div>

                    {selectedSale ? (
                      <div className="space-y-3 rounded-xl border border-border bg-neutral/60 p-3.5 text-xs">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-on-surface">
                            Dòng mặt hàng trả lại từ hóa đơn {selectedSale.sale_code}
                          </span>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={handleAddReturnLine}
                            data-testid="ret-add-line-btn"
                          >
                            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Thêm dòng / tình trạng</span>
                          </Button>
                        </div>

                        <div className="space-y-2.5">
                          {draftLines.map((dline, idx) => {
                            const sLine = selectedSale.lines.find(
                              (l) => l.sale_line_id === dline.saleLineId,
                            );
                            return (
                              <div
                                key={dline.key}
                                className="grid min-w-0 grid-cols-1 gap-2.5 rounded-lg border border-border bg-surface p-3 @xl:grid-cols-12"
                                data-testid={`ret-draft-line-${idx}`}
                              >
                                <div className="min-w-0 @xl:col-span-5">
                                  <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                                    Dòng mặt hàng trên hóa đơn gốc
                                  </label>
                                  <select
                                    value={dline.saleLineId}
                                    onChange={(e) => {
                                      submitIdemRef.current = null;
                                      const nextId = e.target.value;
                                      setDraftLines((prev) =>
                                        prev.map((item) =>
                                          item.key === dline.key
                                            ? { ...item, saleLineId: nextId }
                                            : item,
                                        ),
                                      );
                                    }}
                                    className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                                    data-testid={`ret-line-select-${idx}`}
                                  >
                                    {selectedSale.lines.map((ln) => (
                                      <option
                                        key={ln.sale_line_id}
                                        value={ln.sale_line_id}
                                      >
                                        #{ln.line_number} {ln.product_name_snapshot} (đã
                                        bán {ln.quantity_sold} {ln.selling_unit_snapshot},
                                        còn trả được {ln.remaining_returnable_qty_sold})
                                      </option>
                                    ))}
                                  </select>
                                </div>

                                <div className="min-w-0 @xl:col-span-4">
                                  <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                                    Tình trạng hàng khách trả
                                  </label>
                                  <select
                                    value={dline.itemCondition}
                                    onChange={(e) => {
                                      submitIdemRef.current = null;
                                      const cond =
                                        e.target.value as ReturnItemCondition;
                                      setDraftLines((prev) =>
                                        prev.map((item) =>
                                          item.key === dline.key
                                            ? { ...item, itemCondition: cond }
                                            : item,
                                        ),
                                      );
                                    }}
                                    className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                                    data-testid={`ret-line-condition-${idx}`}
                                  >
                                    <option value="RESTOCKABLE">
                                      Nguyên vẹn — nhập lại tồn khả dụng
                                    </option>
                                    <option value="DAMAGED">
                                      Hư hỏng — xuất hủy không bán lại
                                    </option>
                                  </select>
                                </div>

                                <div className="min-w-0 @xl:col-span-2">
                                  <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                                    Số lượng trả ({sLine?.selling_unit_snapshot ?? "ĐV"})
                                  </label>
                                  <input
                                    type="number"
                                    min={1}
                                    step={1}
                                    value={dline.returnQtySold}
                                    onChange={(e) => {
                                      submitIdemRef.current = null;
                                      const v = Math.max(
                                        1,
                                        Number.parseInt(e.target.value || "1", 10) ||
                                          1,
                                      );
                                      setDraftLines((prev) =>
                                        prev.map((item) =>
                                          item.key === dline.key
                                            ? { ...item, returnQtySold: v }
                                            : item,
                                        ),
                                      );
                                    }}
                                    className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums"
                                    data-testid={`ret-line-qty-${idx}`}
                                  />
                                </div>

                                <div className="flex items-end justify-end @xl:col-span-1">
                                  {draftLines.length > 1 ? (
                                    <Button
                                      type="button"
                                      variant="ghost"
                                      size="icon"
                                      aria-label="Xóa dòng trả hàng"
                                      onClick={() => {
                                        submitIdemRef.current = null;
                                        setDraftLines((prev) =>
                                          prev.filter(
                                            (item) => item.key !== dline.key,
                                          ),
                                        );
                                      }}
                                    >
                                      <Trash2
                                        className="h-4 w-4 text-danger-text"
                                        aria-hidden="true"
                                      />
                                    </Button>
                                  ) : null}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    ) : null}

                    {/* Reason & Manual Refund Controls */}
                    <div className="grid min-w-0 grid-cols-1 gap-3 @md:grid-cols-2 @3xl:grid-cols-4">
                      <div className="min-w-0 @md:col-span-2">
                        <label
                          htmlFor="ret-reason-input"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Diễn giải lý do trả hàng cụ thể
                        </label>
                        <input
                          id="ret-reason-input"
                          type="text"
                          required
                          minLength={3}
                          maxLength={500}
                          value={reasonText}
                          onChange={(e) => {
                            submitIdemRef.current = null;
                            setReasonText(e.target.value);
                          }}
                          placeholder="VD: Khách trả 1 lốc nguyên niêm phong đổi ý, 1 lốc móp hộp khi kiểm hàng..."
                          className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface"
                          data-testid="ret-reason-input"
                        />
                      </div>

                      <div className="min-w-0">
                        <label
                          htmlFor="ret-refund-status"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Trạng thái hoàn tiền thủ công
                        </label>
                        <select
                          id="ret-refund-status"
                          value={refundStatus}
                          disabled={
                            selectedSaleUnpaid
                          }
                          onChange={(e) => {
                            submitIdemRef.current = null;
                            setRefundStatus(
                              e.target.value as CustomerRefundStatus,
                            );
                          }}
                          className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface disabled:opacity-60"
                          data-testid="ret-refund-status"
                        >
                          {selectedSaleUnpaid ? (
                            <option value="NO_REFUND_UNPAID_ORDER">
                              Không hoàn tiền (đơn gốc chưa thu)
                            </option>
                          ) : (
                            <>
                              <option value="REFUNDED_MANUAL">
                                Đã chi hoàn ngay tại quầy
                              </option>
                              <option value="PENDING_MANUAL">
                                Chờ chi hoàn thủ công sau
                              </option>
                            </>
                          )}
                        </select>
                      </div>

                      <div className="min-w-0">
                        <label
                          htmlFor="ret-refund-method"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Phương thức hoàn (thủ công)
                        </label>
                        <select
                          id="ret-refund-method"
                          value={refundMethod}
                          disabled={
                            selectedSaleUnpaid
                          }
                          onChange={(e) => {
                            submitIdemRef.current = null;
                            setRefundMethod(
                              e.target.value as CustomerRefundMethod,
                            );
                          }}
                          className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface disabled:opacity-60"
                          data-testid="ret-refund-method"
                        >
                          {selectedSaleUnpaid ? (
                            <option value="NONE_UNPAID_ORDER">
                              Không phát sinh hoàn tiền
                            </option>
                          ) : (
                            <>
                              <option value="CASH_MANUAL">Tiền mặt tại quầy</option>
                              <option value="BANK_TRANSFER_MANUAL">
                                Chuyển khoản thủ công
                              </option>
                              <option value="CARD_POS_MANUAL">
                                Máy quẹt thẻ thủ công
                              </option>
                              <option value="EWALLET_MANUAL">
                                Ví điện tử thủ công
                              </option>
                              <option value="STORE_CREDIT_MANUAL">
                                Phiếu mua hàng cấn trừ
                              </option>
                            </>
                          )}
                        </select>
                      </div>

                      <div className="min-w-0">
                        <label
                          htmlFor="ret-refund-amount"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Số tiền hoàn thủ công (để trống = tối đa hợp lệ)
                        </label>
                        <input
                          id="ret-refund-amount"
                          type="number"
                          min={0}
                          step={1000}
                          disabled={
                            selectedSaleUnpaid
                          }
                          value={refundAmountOverride}
                          onChange={(e) => {
                            submitIdemRef.current = null;
                            setRefundAmountOverride(e.target.value);
                          }}
                          placeholder={quoteData?.max_refundable_amount ?? "Tự động theo trần"}
                          className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums disabled:opacity-60"
                          data-testid="ret-refund-amount"
                        />
                      </div>

                      <div className="min-w-0">
                        <label
                          htmlFor="ret-refund-ref"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Mã chứng từ chi hoàn (tùy chọn)
                        </label>
                        <input
                          id="ret-refund-ref"
                          type="text"
                          maxLength={120}
                          value={manualRefundRef}
                          onChange={(e) => {
                            submitIdemRef.current = null;
                            setManualRefundRef(e.target.value);
                          }}
                          placeholder="VD: CHI-HOAN-001"
                          className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                        />
                      </div>

                      <div className="min-w-0 @md:col-span-2">
                        <label
                          htmlFor="ret-note-input"
                          className="mb-1 block text-xs font-medium text-on-surface"
                        >
                          Ghi chú bổ sung (tùy chọn)
                        </label>
                        <input
                          id="ret-note-input"
                          type="text"
                          maxLength={500}
                          value={returnNote}
                          onChange={(e) => {
                            submitIdemRef.current = null;
                            setReturnNote(e.target.value);
                          }}
                          placeholder="Ghi chú kiểm tra hàng tại quầy..."
                          className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                        />
                      </div>
                    </div>

                    {/* Live Server Quote Summary */}
                    {quoteError ? (
                      <div
                        role="alert"
                        className="rounded-xl border border-danger-border bg-danger-bg/70 p-3 text-xs text-danger-text"
                        data-testid="ret-quote-error"
                      >
                        {quoteError}
                      </div>
                    ) : quoteData ? (
                      <div
                        className="grid min-w-0 grid-cols-1 gap-3 rounded-xl border border-primary/30 bg-primary-soft/20 p-3.5 text-xs @md:grid-cols-2 @3xl:grid-cols-4"
                        data-testid="ret-quote-preview"
                      >
                        <div>
                          <span className="text-text-secondary">
                            Đảo giảm doanh thu thuần:
                          </span>
                          <p
                            className="mt-0.5 text-sm font-bold text-on-surface tabular-nums"
                            data-testid="ret-quote-net-rev"
                          >
                            -{formatSignedVndString(quoteData.reversed_net_revenue_amount)}
                          </p>
                          <p className="text-[11px] text-text-muted tabular-nums">
                            Thuế đảo giảm: -
                            {formatSignedVndString(quoteData.reversed_tax_amount)}
                          </p>
                        </div>
                        <div>
                          <span className="text-text-secondary">
                            Hoàn tiền thủ công / Trần tối đa:
                          </span>
                          <p
                            className="mt-0.5 text-sm font-bold text-primary tabular-nums"
                            data-testid="ret-quote-refund"
                          >
                            {formatSignedVndString(quoteData.effective_refund_amount)} /{" "}
                            {formatSignedVndString(quoteData.max_refundable_amount)}
                          </p>
                          <p className="text-[11px] text-text-muted">
                            Không tự gọi ngân hàng trực tuyến
                          </p>
                        </div>
                        <div>
                          <span className="text-text-secondary">
                            Nhập lại kho / Xuất hủy hỏng:
                          </span>
                          <p className="mt-0.5 text-sm font-bold text-on-surface tabular-nums">
                            +{formatNumberVi(quoteData.total_restocked_base_qty)} / hủy{" "}
                            {formatNumberVi(quoteData.total_damaged_base_qty)} đơn vị
                          </p>
                        </div>
                        <div>
                          <span className="text-text-secondary">
                            Đảo giá vốn gốc lúc xuất:
                          </span>
                          <p
                            className="mt-0.5 text-sm font-bold text-on-surface tabular-nums"
                            data-testid="ret-quote-cogs-reversed"
                          >
                            {formatNullableVndOrUnknown(
                              quoteData.verified_restocked_cogs_reversed_amount,
                              "Chưa rõ giá vốn",
                            )}
                          </p>
                          <p className="text-[11px] text-text-muted tabular-nums">
                            Hàng hỏng giữ giá vốn:{" "}
                            {formatNullableVndOrUnknown(
                              quoteData.verified_damaged_cost_amount,
                              "—",
                            )}
                          </p>
                        </div>
                      </div>
                    ) : null}

                    {quoteData && !quoteError && quoteData.debt_reduction_amount !== "0" ? (
                      <p className="text-xs text-text-secondary tabular-nums" data-testid="ret-quote-debt">
                        Trừ {formatSignedVndString(quoteData.debt_reduction_amount)} vào khoản khách còn nợ. Sau khi trả hàng, khách
                        còn nợ {formatSignedVndString(quoteData.outstanding_after_amount)}.
                      </p>
                    ) : null}

                    <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                      <span className="flex items-center gap-1.5 text-[11px] text-text-muted">
                        <Calculator className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>
                          {quoteLoading
                            ? "Đang tạm tính trần hoàn tiền và giá vốn gốc..."
                            : "Hệ thống khóa dòng đơn bán gốc chống trả vượt và hoàn vượt đồng thời."}
                        </span>
                      </span>
                      <Button
                        type="submit"
                        disabled={submitBusy || !selectedSale}
                        data-testid="ret-submit-btn"
                      >
                        <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                        <span>
                          {submitBusy
                            ? "Đang ghi sổ trả hàng..."
                            : "Ghi sổ phiếu khách trả hàng"}
                        </span>
                      </Button>
                    </div>
                  </form>
                )}
              </CardContent>
            </Card>
            </div>
          ) : null}

          {/* Posted Customer Returns List */}
          <Card className="min-w-0">
            <CardHeader className="pb-3">
              <CardTitle className="text-base">
                Danh sách phiếu khách trả hàng đã ghi sổ (
                {formatNumberVi(returnsData?.total ?? 0)})
              </CardTitle>
            </CardHeader>
            <CardContent className="space-y-4">
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  setAppliedRetFilters({
                    locationId: retLocId || undefined,
                    refundStatus: retRefundStatus || undefined,
                    itemCondition: retCondition || undefined,
                    q: retQ || undefined,
                    page: 1,
                    pageSize: 12,
                  });
                }}
                className="grid min-w-0 grid-cols-1 gap-2.5 @md:grid-cols-2 @3xl:grid-cols-5"
              >
                <select
                  value={retLocId}
                  onChange={(e) => setRetLocId(e.target.value)}
                  aria-label="Lọc phiếu trả theo cửa hàng"
                  className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                >
                  <option value="">Tất cả cửa hàng</option>
                  {orgLocations.map((loc) => (
                    <option key={loc.location_id} value={loc.location_id}>
                      {loc.location_name}
                    </option>
                  ))}
                </select>
                <select
                  value={retRefundStatus}
                  onChange={(e) => setRetRefundStatus(e.target.value)}
                  aria-label="Lọc theo trạng thái hoàn tiền"
                  className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                >
                  <option value="">Tất cả trạng thái hoàn tiền</option>
                  <option value="REFUNDED_MANUAL">Đã chi hoàn (thủ công)</option>
                  <option value="PENDING_MANUAL">Chờ chi hoàn (thủ công)</option>
                  <option value="NO_REFUND_UNPAID_ORDER">
                    Không phát sinh hoàn tiền
                  </option>
                </select>
                <select
                  value={retCondition}
                  onChange={(e) => setRetCondition(e.target.value)}
                  aria-label="Lọc theo tình trạng hàng trả"
                  className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                >
                  <option value="">Tất cả tình trạng hàng</option>
                  <option value="RESTOCKABLE">Có hàng nguyên vẹn nhập kho</option>
                  <option value="DAMAGED">Có hàng hỏng xuất hủy</option>
                </select>
                <div className="relative min-w-0">
                  <Search
                    className="pointer-events-none absolute top-2.5 left-2.5 h-4 w-4 text-text-muted"
                    aria-hidden="true"
                  />
                  <input
                    type="search"
                    value={retQ}
                    onChange={(e) => setRetQ(e.target.value)}
                    placeholder="Mã phiếu THB, hóa đơn, sản phẩm..."
                    className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface pr-3 pl-8 text-xs text-on-surface"
                  />
                </div>
                <Button type="submit" variant="outline" size="sm" className="h-9">
                  Tìm kiếm
                </Button>
              </form>

              {returnsStatus === "loading" && !returnsData ? (
                <Skeleton className="h-48 w-full rounded-xl" />
              ) : returnsStatus === "error" ? (
                <div
                  role="alert"
                  className="rounded-xl border border-danger-border bg-danger-bg/60 p-4 text-xs text-danger-text"
                >
                  <p className="font-semibold">{returnsError}</p>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    className="mt-2.5"
                    onClick={() => void loadReturnsAndSales(appliedRetFilters)}
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Thử lại</span>
                  </Button>
                </div>
              ) : !returnsData || returnsData.items.length === 0 ? (
                <p className="rounded-xl border border-dashed border-border p-8 text-center text-xs text-text-muted">
                  Chưa có phiếu khách trả hàng nào phù hợp điều kiện lọc.
                </p>
              ) : (
                <>
                  <div className="hidden overflow-x-auto @2xl:block">
                    <table
                      className="min-w-full divide-y divide-border text-left text-xs"
                      data-testid="returns-list-table"
                    >
                      <thead className="bg-surface-subtle font-semibold text-text-secondary">
                        <tr>
                          <th className="px-3 py-2.5">Mã phiếu trả</th>
                          <th className="px-2.5 py-2.5">Hóa đơn gốc &amp; cửa hàng</th>
                          <th className="px-2.5 py-2.5 text-right">Nhập kho / Hủy</th>
                          <th className="px-2.5 py-2.5 text-right">Doanh thu đảo</th>
                          <th className="px-2.5 py-2.5 text-right">Hoàn tiền</th>
                          <th className="px-2.5 py-2.5">Trạng thái hoàn</th>
                          <th className="px-3 py-2.5 text-right">Thao tác</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {returnsData.items.map((ret) => {
                          const refMeta = getCustomerRefundStatusMeta(
                            ret.refund_status,
                          );
                          return (
                            <tr key={ret.return_id} className="hover:bg-neutral/50">
                              <td className="px-3 py-2.5">
                                <p className="font-mono font-semibold text-on-surface">
                                  {ret.return_code}
                                </p>
                                <p className="text-[11px] text-text-muted tabular-nums">
                                  {formatDateVi(ret.return_date)} ·{" "}
                                  {getReturnReasonCategoryLabel(
                                    ret.return_reason_category,
                                  )}
                                </p>
                              </td>
                              <td className="px-2.5 py-2.5">
                                <p className="font-mono font-medium text-primary">
                                  {ret.sale_code}
                                </p>
                                <p className="text-[11px] text-text-secondary">
                                  {ret.sale_origin === "ONLINE" ? "Đơn trực tuyến · " : ""}
                                  {ret.location_name}
                                </p>
                              </td>
                              <td className="px-2.5 py-2.5 text-right tabular-nums">
                                +{formatNumberVi(ret.total_restocked_base_qty)} / hủy{" "}
                                {formatNumberVi(ret.total_damaged_base_qty)}
                              </td>
                              <td className="px-2.5 py-2.5 text-right font-medium text-on-surface tabular-nums whitespace-nowrap">
                                -{formatSignedVndString(ret.reversed_net_revenue_amount)}
                              </td>
                              <td className="px-2.5 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                                {formatSignedVndString(ret.refund_amount)}
                                <p className="text-[11px] font-normal text-text-muted">
                                  {getCustomerRefundMethodLabel(ret.refund_method)}
                                </p>
                              </td>
                              <td className="px-2.5 py-2.5">
                                <Badge variant={refMeta.variant} className="whitespace-nowrap">
                                  {refMeta.label}
                                </Badge>
                              </td>
                              <td className="px-3 py-2.5 text-right">
                                <Button
                                  type="button"
                                  variant="outline"
                                  size="sm"
                                  onClick={() => setDrawerReturnId(ret.return_id)}
                                  data-testid={`open-return-${ret.return_id}`}
                                >
                                  <Eye className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>Chi tiết</span>
                                </Button>
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>

                  <div className="space-y-2.5 @2xl:hidden">
                    {returnsData.items.map((ret) => {
                      const refMeta = getCustomerRefundStatusMeta(
                        ret.refund_status,
                      );
                      return (
                        <div
                          key={ret.return_id}
                          className="rounded-xl border border-border bg-surface p-3 text-xs"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-mono font-semibold text-on-surface">
                              {ret.return_code}
                            </span>
                            <Badge variant={refMeta.variant} className="whitespace-nowrap">
                              {refMeta.label}
                            </Badge>
                          </div>
                          <p className="mt-1 text-text-secondary">
                            Từ đơn <span className="font-mono">{ret.sale_code}</span> ·{" "}
                            {ret.location_name}
                          </p>
                          <div className="mt-2 flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-on-surface tabular-nums whitespace-nowrap">
                              Hoàn: {formatSignedVndString(ret.refund_amount)}
                            </span>
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              onClick={() => setDrawerReturnId(ret.return_id)}
                            >
                              Chi tiết
                            </Button>
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  {returnsData.total_pages > 1 ? (
                    <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3 text-xs text-text-secondary">
                      <span className="tabular-nums">
                        Trang {formatNumberVi(returnsData.page)} /{" "}
                        {formatNumberVi(returnsData.total_pages)}
                      </span>
                      <div className="flex items-center gap-2">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={returnsData.page <= 1}
                          onClick={() =>
                            setAppliedRetFilters((prev) => ({
                              ...prev,
                              page: Math.max(1, (prev.page ?? 1) - 1),
                            }))
                          }
                        >
                          <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                          <span>Trước</span>
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={returnsData.page >= returnsData.total_pages}
                          onClick={() =>
                            setAppliedRetFilters((prev) => ({
                              ...prev,
                              page: (prev.page ?? 1) + 1,
                            }))
                          }
                        >
                          <span>Sau</span>
                          <ChevronRight className="h-4 w-4" aria-hidden="true" />
                        </Button>
                      </div>
                    </div>
                  ) : null}
                </>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* TAB 3: INVENTORY VALUATION & OPENING COST COVERAGE */}
      {activeTab === "valuation" ? (
        <div className="min-w-0 space-y-4" data-testid="finance-valuation-panel">
          <Card className="min-w-0">
            <CardContent className="space-y-2.5 p-3">
              <div className="grid min-w-0 grid-cols-1 gap-2.5 @md:grid-cols-3">
                <select
                  value={valLocId}
                  onChange={(e) => setValLocId(e.target.value)}
                  aria-label="Lọc định giá theo địa điểm"
                  className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                  data-testid="val-location-select"
                >
                  <option value="">Tất cả kho / cửa hàng</option>
                  {orgLocations.map((loc) => (
                    <option key={loc.location_id} value={loc.location_id}>
                      {loc.location_name}
                    </option>
                  ))}
                </select>
                <select
                  value={valCategory}
                  onChange={(e) => setValCategory(e.target.value)}
                  aria-label="Lọc định giá theo danh mục"
                  className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                >
                  <option value="">Tất cả danh mục</option>
                  {availableCategories.map((cat) => (
                    <option key={cat} value={cat}>
                      {cat}
                    </option>
                  ))}
                </select>
                <input
                  type="search"
                  value={valQ}
                  onChange={(e) => setValQ(e.target.value)}
                  placeholder="Tìm theo mã hoặc tên mặt hàng..."
                  className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface"
                />
              </div>

              <div className="flex items-start gap-2 rounded-lg border border-warning-border bg-warning-bg/50 px-3 py-2 text-[11px] text-warning-text">
                <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <p>
                  {valData?.opening_valuation_note_vi ??
                    "Hàng có từ trước khi mở sổ chưa có chứng từ giá vốn nên giá trị được ghi là chưa xác định. Hệ thống không tự lấy giá danh mục làm giá vốn."}
                </p>
              </div>
            </CardContent>
          </Card>

          {valStatus === "loading" && !valData ? (
            <Skeleton className="h-64 w-full rounded-xl" />
          ) : valStatus === "error" ? (
            <div
              role="alert"
              className="rounded-xl border border-danger-border bg-danger-bg/60 p-4 text-xs text-danger-text"
            >
              <p className="font-semibold">{valError}</p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="mt-2.5"
                onClick={() =>
                  void loadValuation({
                    locationId: valLocId || undefined,
                    category: valCategory || undefined,
                    q: valQ || undefined,
                  })
                }
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          ) : valData ? (
            <>
              <div className="grid min-w-0 grid-cols-1 gap-3 @md:grid-cols-2 @4xl:grid-cols-4">
                <Card className="bg-navy-900 text-white">
                  <CardContent className="p-3.5">
                    <p className="text-xs text-on-navy-muted">
                      Quỹ hàng đủ giá vốn xác thực
                    </p>
                    <p
                      className="mt-1 text-xl font-bold tabular-nums whitespace-nowrap"
                      data-testid="val-verified-pool"
                    >
                      {formatNullableVndOrUnknown(valData.verified_inventory_value_vnd, unknownCost)}
                    </p>
                    <p className="mt-1 text-[11px] text-on-navy-muted tabular-nums">
                      {formatNumberVi(valData.verified_costed_units)} /{" "}
                      {formatNumberVi(valData.total_on_hand_units)} đơn vị tồn
                    </p>
                  </CardContent>
                </Card>

                <Card>
                  <CardContent className="p-3.5">
                    <p className="text-xs text-text-muted">Tổng giá trị toàn bộ tồn kho</p>
                    <p
                      className="mt-1 text-lg font-bold text-on-surface tabular-nums whitespace-nowrap"
                      data-testid="val-total-inventory-value"
                    >
                      {formatNullableVndOrUnknown(
                        valData.total_inventory_value_vnd,
                        canViewCost ? "Chưa xác định (còn tồn mở sổ)" : unknownCost,
                      )}
                    </p>
                    <p className="mt-1 text-[11px] text-text-secondary tabular-nums">
                      Tồn mở sổ chưa giá:{" "}
                      {formatNumberVi(valData.unverified_opening_units)} đơn vị
                    </p>
                  </CardContent>
                </Card>

                <Card>
                  <CardContent className="p-3.5">
                    <p className="text-xs text-text-muted">Tỷ lệ đơn vị có giá vốn</p>
                    <p className="mt-1 text-xl font-bold text-on-surface tabular-nums whitespace-nowrap">
                      {valData.unit_cost_coverage_pct !== null
                        ? formatMarginPctVi(valData.unit_cost_coverage_pct)
                        : "Chưa có tồn"}
                    </p>
                    <p className="mt-1 text-[11px] text-text-secondary">
                      Phương pháp bình quân gia quyền
                    </p>
                  </CardContent>
                </Card>

                <Card>
                  <CardContent className="p-3.5">
                    <p className="text-xs text-text-muted">Cặp kho - mặt hàng đủ giá</p>
                    <p className="mt-1 text-xl font-bold text-on-surface tabular-nums whitespace-nowrap">
                      {formatNumberVi(valData.full_verified_pairs_count)} /{" "}
                      {formatNumberVi(valData.total_pairs_count)}
                    </p>
                    <p className="mt-1 text-[11px] text-text-secondary tabular-nums">
                      Lẫn mở sổ: {formatNumberVi(valData.partial_unverified_pairs_count)} ·
                      Chỉ mở sổ: {formatNumberVi(valData.opening_only_unverified_pairs_count)}
                    </p>
                  </CardContent>
                </Card>
              </div>

              <Card className="min-w-0">
                <CardHeader className="pb-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle className="text-base">
                      Bảng đối soát giá vốn tồn kho theo địa điểm và mặt hàng (
                      {formatNumberVi(valData.items.length)})
                    </CardTitle>
                    <div className="flex flex-wrap items-center gap-3">
                      <Link
                        href="/purchasing"
                        className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline"
                      >
                        <Banknote className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Nhập mua hàng để bổ sung giá vốn xác thực</span>
                        <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </Link>
                      {canDeclareCost && valData.unverified_opening_units > 0 ? (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          onClick={() => setCostFileOpen(true)}
                          data-testid="cost-file-open"
                        >
                          <FileSpreadsheet className="h-4 w-4" aria-hidden="true" />
                          <span>Khai giá bằng tệp</span>
                        </Button>
                      ) : null}
                    </div>
                  </div>
                </CardHeader>
                <CardContent>
                  {valData.items.length === 0 ? (
                    <p className="rounded-xl border border-dashed border-border p-8 text-center text-xs text-text-muted">
                      Chưa có số dư tồn kho phù hợp bộ lọc.
                    </p>
                  ) : (
                    <>
                      <div className="hidden overflow-x-auto @2xl:block">
                        <table
                          className="min-w-full divide-y divide-border text-left text-xs"
                          data-testid="val-coverage-table"
                        >
                          <thead className="bg-surface-subtle font-semibold text-text-secondary">
                            <tr>
                              <th className="px-3 py-2.5">Địa điểm &amp; mặt hàng</th>
                              <th className="px-2.5 py-2.5 text-right">Tồn hiện tại</th>
                              <th className="px-2.5 py-2.5 text-right">Đủ giá / Chưa giá</th>
                              <th className="px-2.5 py-2.5">Trạng thái định giá</th>
                              <th className="px-2.5 py-2.5 text-right">Bình quân xác thực</th>
                              <th className="px-2.5 py-2.5 text-right">Quỹ giá vốn xác thực</th>
                              <th className="px-3 py-2.5 text-right">Tổng giá trị tồn</th>
                              {canViewCost ? <th className="px-3 py-2.5 text-right">Giá vốn</th> : null}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border">
                            {valData.items.map((row) => {
                              const stMeta = getCostCoverageMeta(
                                row.cost_coverage_status,
                              );
                              return (
                                <tr
                                  key={`${row.location_id}-${row.product_id}`}
                                  className="hover:bg-neutral/50"
                                >
                                  <td className="px-3 py-2.5">
                                    <p className="font-medium text-on-surface">
                                      {row.product_name}
                                    </p>
                                    <p className="text-[11px] text-text-muted">
                                      <span className="font-mono">
                                        {row.product_code || row.external_product_id}
                                      </span>{" "}
                                      · {row.location_name}
                                    </p>
                                  </td>
                                  <td className="px-2.5 py-2.5 text-right font-semibold text-on-surface tabular-nums">
                                    {formatNumberVi(row.on_hand_quantity)}{" "}
                                    {row.base_unit ?? ""}
                                  </td>
                                  <td className="px-2.5 py-2.5 text-right tabular-nums">
                                    {formatNumberVi(row.verified_costed_quantity)} /{" "}
                                    {formatNumberVi(row.unverified_quantity)}
                                  </td>
                                  <td className="px-2.5 py-2.5">
                                    <Badge variant={stMeta.variant} className="whitespace-nowrap">
                                      {stMeta.label}
                                    </Badge>
                                  </td>
                                  <td
                                    className={cn(
                                      "px-2.5 py-2.5 text-right tabular-nums whitespace-nowrap",
                                      row.weighted_avg_verified_unit_cost
                                        ? "font-mono text-on-surface"
                                        : "text-text-muted",
                                    )}
                                  >
                                    {formatNullableVndOrUnknown(
                                      row.weighted_avg_verified_unit_cost,
                                      "Chưa có phiếu nhập",
                                    )}
                                  </td>
                                  <td className="px-2.5 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                                    {formatNullableVndOrUnknown(row.verified_pool_value_vnd, "—")}
                                  </td>
                                  <td className="px-3 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                                    {formatNullableVndOrUnknown(
                                      row.total_inventory_value_vnd,
                                      "Chưa xác định",
                                    )}
                                  </td>
                                  {canViewCost ? (
                                    <td className="px-3 py-2.5 text-right">
                                      <CostButton
                                        needsCost={canDeclareCost && row.unverified_quantity > 0}
                                        name={`${row.product_name}, ${row.location_name}`}
                                        onClick={() => setCostTarget({ productId: row.product_id, locationId: row.location_id })}
                                      />
                                    </td>
                                  ) : null}
                                </tr>
                              );
                            })}
                          </tbody>
                        </table>
                      </div>

                      <div className="space-y-2.5 @2xl:hidden">
                        {valData.items.map((row) => {
                          const stMeta = getCostCoverageMeta(
                            row.cost_coverage_status,
                          );
                          return (
                            <div
                              key={`${row.location_id}-${row.product_id}`}
                              className="rounded-xl border border-border bg-surface p-3 text-xs"
                            >
                              <div className="flex flex-wrap items-start justify-between gap-2">
                                <div className="min-w-0">
                                  <p className="font-semibold text-on-surface">
                                    {row.product_name}
                                  </p>
                                  <p className="text-[11px] text-text-muted">
                                    {row.location_name} · Tồn{" "}
                                    {formatNumberVi(row.on_hand_quantity)}
                                  </p>
                                </div>
                                <Badge variant={stMeta.variant} className="whitespace-nowrap">
                                  {stMeta.label}
                                </Badge>
                              </div>
                              <div className="mt-2 flex flex-wrap items-center justify-between gap-2 tabular-nums">
                                <span className="whitespace-nowrap">
                                  Quỹ xác thực:{" "}
                                  <strong>
                                    {formatNullableVndOrUnknown(row.verified_pool_value_vnd, "—")}
                                  </strong>
                                </span>
                                <span className="whitespace-nowrap">
                                  Tổng tồn:{" "}
                                  <strong>
                                    {formatNullableVndOrUnknown(
                                      row.total_inventory_value_vnd,
                                      "Chưa xác định",
                                    )}
                                  </strong>
                                </span>
                                {canViewCost ? (
                                  <CostButton
                                    needsCost={canDeclareCost && row.unverified_quantity > 0}
                                    name={`${row.product_name}, ${row.location_name}`}
                                    onClick={() => setCostTarget({ productId: row.product_id, locationId: row.location_id })}
                                  />
                                ) : null}
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </>
                  )}
                </CardContent>
              </Card>
            </>
          ) : null}
        </div>
      ) : null}

      {costTarget ? (
        <CostDeclarationDrawer
          key={`${costTarget.productId}-${costTarget.locationId}`}
          productId={costTarget.productId}
          locationId={costTarget.locationId}
          canDeclare={canDeclareCost}
          onClose={() => setCostTarget(null)}
          onChanged={() =>
            void loadValuation({
              locationId: valLocId || undefined,
              category: valCategory || undefined,
              q: valQ || undefined,
            })
          }
        />
      ) : null}

      {costFileOpen ? (
        <CostDeclarationFileDrawer
          locations={orgLocations}
          onClose={() => setCostFileOpen(false)}
          onChanged={() =>
            void loadValuation({
              locationId: valLocId || undefined,
              category: valCategory || undefined,
              q: valQ || undefined,
            })
          }
        />
      ) : null}

      <CustomerReturnDrawer
        returnId={drawerReturnId}
        canOperateSales={canOperateSales}
        onClose={() => setDrawerReturnId(null)}
        onReturnUpdated={handleReturnUpdatedFromDrawer}
      />
    </div>
  );
}
