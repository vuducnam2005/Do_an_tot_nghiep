"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Banknote,
  Calculator,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Eye,
  FilePlus2,
  Filter,
  Info,
  PackageCheck,
  Plus,
  Printer,
  RefreshCw,
  RotateCcw,
  Search,
  ShoppingCart,
  Trash2,
} from "lucide-react";
import { KpiCard } from "@/components/dashboard/kpi-card";
import { createClientActionKey } from "@/lib/utils";
import {
  formatDecimalVnd,
  getManualPaymentMethodLabel,
  getManualPaymentStatusMeta,
  getNextPollDelayMs,
  getOperationalPublishStatusMeta,
  getOperationalSaleStatusMeta,
  getPriceSourceLabel,
  isOperationalSalePublishTerminal,
} from "@/components/sales/sales-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  confirmOperationalSale,
  createOperationalSaleDraft,
  fetchOperationalSaleDetail,
  fetchOperationalSales,
  fetchOperationalSalesWorkspace,
  postOperationalSaleQuote,
  type OperationalSalesFilters,
  updateOperationalSaleDraft,
} from "@/lib/api/client";
import { formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type {
  CustomerMode,
  DiscountType,
  ManualPaymentMethod,
  ManualPaymentStatus,
  OperationalSaleLineInputPayload,
  OperationalSaleOrderDetail,
  OperationalSaleOrderListResponse,
  OperationalSaleOrderPayloadBase,
  OperationalSaleQuoteResponse,
  OperationalSalesWorkspaceResponse,
  TaxMode,
} from "@/types/sales";

interface DraftLineState {
  key: string;
  productId: string;
  variantId: string;
  quantitySold: number;
  unitPriceOverride: string;
  lineDiscountType: DiscountType;
  lineDiscountValue: string;
  note: string;
}

interface SalesOperationalPanelProps {
  canOperate: boolean;
  refreshNonce: number;
  openComposerNonce?: number;
  editingDraft: OperationalSaleOrderDetail | null;
  initialCampaignCode?: string;
  initialLocationId?: string;
  onClearEditingDraft: () => void;
  onSelectSale: (saleId: string) => void;
  onOpenReceipt: (saleId: string) => void;
  onOrderCommittedOrChanged: (detail: OperationalSaleOrderDetail) => void;
  onOrderPublished: (detail: OperationalSaleOrderDetail) => void;
}

function todayIsoLocal(): string {
  const now = new Date();
  const y = now.getFullYear();
  const m = String(now.getMonth() + 1).padStart(2, "0");
  const d = String(now.getDate()).padStart(2, "0");
  return `${y}-${m}-${d}`;
}

function makeEmptyLine(productId = ""): DraftLineState {
  return {
    key: createClientActionKey("line"),
    productId,
    variantId: "",
    quantitySold: 1,
    unitPriceOverride: "",
    lineDiscountType: "NONE",
    lineDiscountValue: "0",
    note: "",
  };
}

export function SalesOperationalPanel({
  canOperate,
  refreshNonce,
  openComposerNonce = 0,
  editingDraft,
  initialCampaignCode = "",
  initialLocationId = "",
  onClearEditingDraft,
  onSelectSale,
  onOpenReceipt,
  onOrderCommittedOrChanged,
  onOrderPublished,
}: SalesOperationalPanelProps) {
  const [wsStatus, setWsStatus] = useState<"loading" | "success" | "error">("loading");
  const [workspace, setWorkspace] =
    useState<OperationalSalesWorkspaceResponse | null>(null);
  const [wsError, setWsError] = useState("");

  const [listStatus, setListStatus] =
    useState<"loading" | "success" | "error">("loading");
  const [listData, setListData] =
    useState<OperationalSaleOrderListResponse | null>(null);
  const [listError, setListError] = useState("");

  // Filters
  const [filterStatus, setFilterStatus] = useState("");
  const [filterLocationId, setFilterLocationId] = useState("");
  const [filterPaymentStatus, setFilterPaymentStatus] = useState("");
  const [filterQ, setFilterQ] = useState("");
  const [filterDateFrom, setFilterDateFrom] = useState("");
  const [filterDateTo, setFilterDateTo] = useState("");
  const [appliedFilters, setAppliedFilters] = useState<OperationalSalesFilters>({
    page: 1,
    pageSize: 12,
  });

  // Composer State
  const [composerOpen, setComposerOpen] = useState(() =>
    Boolean(initialCampaignCode),
  );
  const [editingSaleId, setEditingSaleId] = useState<string | null>(null);
  const [locationId, setLocationId] = useState(initialLocationId);
  const [saleDate, setSaleDate] = useState(todayIsoLocal);
  const [customerMode, setCustomerMode] = useState<CustomerMode>("ANONYMOUS");
  const [externalCustomerRef, setExternalCustomerRef] = useState("");
  const [customerDisplayLabel, setCustomerDisplayLabel] = useState("");
  const [externalCampaignCode, setExternalCampaignCode] = useState(() =>
    initialCampaignCode.trim().toUpperCase(),
  );
  const [orderDiscountType, setOrderDiscountType] = useState<DiscountType>("NONE");
  const [orderDiscountValue, setOrderDiscountValue] = useState("0");
  const [taxMode, setTaxMode] = useState<TaxMode>("TAX_EXEMPT_OR_EXCLUDED");
  const [taxRatePct, setTaxRatePct] = useState("0");
  const [paymentMethod, setPaymentMethod] =
    useState<ManualPaymentMethod>("CASH_MANUAL");
  const [paymentStatus, setPaymentStatus] =
    useState<ManualPaymentStatus>("PAID_MANUAL");
  const [cashReceivedAmount, setCashReceivedAmount] = useState("");
  const [manualPaymentRef, setManualPaymentRef] = useState("");
  const [orderNote, setOrderNote] = useState("");
  const [lines, setLines] = useState<DraftLineState[]>([]);

  const [quote, setQuote] = useState<OperationalSaleQuoteResponse | null>(null);
  const [quoteBusy, setQuoteBusy] = useState(false);
  const [quoteError, setQuoteError] = useState("");
  const [submitBusy, setSubmitBusy] =
    useState<"draft" | "confirm_now" | null>(null);
  const [submitFeedback, setSubmitFeedback] = useState<{
    tone: "success" | "danger";
    message: string;
  } | null>(null);

  const createIdemRef = useRef<string | null>(null);
  const confirmIdemRef = useRef<string | null>(null);
  const pollTimerRef = useRef<number | null>(null);

  const loadWorkspace = useCallback(async (signal?: AbortSignal) => {
    setWsStatus("loading");
    setWsError("");
    try {
      const res = await fetchOperationalSalesWorkspace(signal);
      setWorkspace(res);
      setWsStatus("success");
      setLocationId((prev) => prev || res.stores[0]?.location_id || "");
      setLines((prev) =>
        prev.length > 0
          ? prev
          : res.products[0]
            ? [makeEmptyLine(res.products[0].product_id)]
            : [],
      );
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setWsError(
        formatUserFacingError(
          error,
          "Không thể tải không gian lập đơn bán mới. Vui lòng thử lại.",
        ),
      );
      setWsStatus("error");
    }
  }, []);

  const loadList = useCallback(
    async (filters: OperationalSalesFilters, signal?: AbortSignal) => {
      setListStatus("loading");
      setListError("");
      try {
        const res = await fetchOperationalSales(filters, signal);
        setListData(res);
        setListStatus("success");
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setListError(
          formatUserFacingError(
            error,
            "Không thể tải danh sách đơn bán mới. Vui lòng thử lại.",
          ),
        );
        setListStatus("error");
      }
    },
    [],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadWorkspace(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [refreshNonce, loadWorkspace]);

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadList(appliedFilters, controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [appliedFilters, refreshNonce, loadList]);

  useEffect(() => {
    if (openComposerNonce <= 0 || !canOperate) {
      return;
    }
    const timer = window.setTimeout(() => {
      setComposerOpen(true);
      setSubmitFeedback(null);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [openComposerNonce, canOperate]);

  useEffect(() => {
    return () => {
      if (pollTimerRef.current !== null) {
        window.clearTimeout(pollTimerRef.current);
      }
    };
  }, []);

  // Populate composer when editing an existing DRAFT
  useEffect(() => {
    if (!editingDraft) {
      return;
    }
    const timer = window.setTimeout(() => {
      setComposerOpen(true);
      setEditingSaleId(editingDraft.sale_id);
      setLocationId(editingDraft.location_id);
      setSaleDate(editingDraft.sale_date);
      setCustomerMode(editingDraft.customer_mode);
      setExternalCustomerRef(editingDraft.external_customer_ref ?? "");
      setCustomerDisplayLabel(
        editingDraft.customer_mode === "ANONYMOUS" &&
          editingDraft.customer_display_label === "Khách lẻ tại quầy"
          ? ""
          : editingDraft.customer_display_label,
      );
      setExternalCampaignCode(editingDraft.external_campaign_code ?? "");
      setOrderDiscountType(editingDraft.order_discount_type);
      setOrderDiscountValue(editingDraft.order_discount_value);
      setTaxMode(editingDraft.tax_mode);
      setTaxRatePct(editingDraft.tax_rate_pct);
      setPaymentMethod(editingDraft.payment_method);
      setPaymentStatus(editingDraft.payment_status);
      setCashReceivedAmount(editingDraft.cash_received_amount ?? "");
      setManualPaymentRef(editingDraft.manual_payment_ref ?? "");
      setOrderNote(editingDraft.note ?? "");
      setLines(
        editingDraft.lines.map((l) => ({
          key: l.line_id,
          productId: l.product_id,
          variantId: l.variant_id ?? "",
          quantitySold: l.quantity_sold,
          unitPriceOverride:
            l.price_source_snapshot === "MANUAL_OVERRIDE"
              ? l.unit_price_snapshot
              : "",
          lineDiscountType: l.line_discount_type,
          lineDiscountValue: l.line_discount_value,
          note: l.note ?? "",
        })),
      );
      setSubmitFeedback(null);
      createIdemRef.current = null;
      confirmIdemRef.current = null;
      onClearEditingDraft();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [editingDraft, onClearEditingDraft]);

  const productsById = useMemo(() => {
    const map = new Map<
      string,
      OperationalSalesWorkspaceResponse["products"][number]
    >();
    for (const p of workspace?.products ?? []) {
      map.set(p.product_id, p);
    }
    return map;
  }, [workspace]);

  const buildPayload = useCallback((): OperationalSaleOrderPayloadBase | null => {
    if (!locationId || !saleDate || lines.length === 0) {
      return null;
    }
    const validLines: OperationalSaleLineInputPayload[] = [];
    for (const l of lines) {
      if (!l.productId || !Number.isInteger(l.quantitySold) || l.quantitySold < 1) {
        return null;
      }
      validLines.push({
        product_id: l.productId,
        variant_id: l.variantId.trim() || null,
        quantity_sold: l.quantitySold,
        unit_price_override: l.unitPriceOverride.trim() || null,
        line_discount_type: l.lineDiscountType,
        line_discount_value:
          l.lineDiscountType === "NONE" ? "0" : l.lineDiscountValue.trim() || "0",
        note: l.note.trim() || null,
      });
    }
    return {
      location_id: locationId,
      sale_date: saleDate,
      customer_mode: customerMode,
      external_customer_ref:
        customerMode === "EXTERNAL_REF" ? externalCustomerRef.trim() || null : null,
      customer_display_label: customerDisplayLabel.trim() || null,
      external_campaign_code: externalCampaignCode.trim() || null,
      order_discount_type: orderDiscountType,
      order_discount_value:
        orderDiscountType === "NONE" ? "0" : orderDiscountValue.trim() || "0",
      tax_mode: taxMode,
      tax_rate_pct: taxMode === "VAT_EXCLUSIVE" ? taxRatePct.trim() || "0" : "0",
      payment_method: paymentMethod,
      payment_status: paymentStatus,
      cash_received_amount:
        paymentMethod === "CASH_MANUAL" && cashReceivedAmount.trim()
          ? cashReceivedAmount.trim()
          : null,
      manual_payment_ref: manualPaymentRef.trim() || null,
      note: orderNote.trim() || null,
      lines: validLines,
    };
  }, [
    locationId,
    saleDate,
    lines,
    customerMode,
    externalCustomerRef,
    customerDisplayLabel,
    externalCampaignCode,
    orderDiscountType,
    orderDiscountValue,
    taxMode,
    taxRatePct,
    paymentMethod,
    paymentStatus,
    cashReceivedAmount,
    manualPaymentRef,
    orderNote,
  ]);

  const runServerQuote = useCallback(
    async (signal?: AbortSignal) => {
      const payload = buildPayload();
      if (!payload) {
        setQuote(null);
        return;
      }
      if (
        payload.customer_mode === "EXTERNAL_REF" &&
        !payload.external_customer_ref
      ) {
        setQuote(null);
        setQuoteError("Vui lòng nhập mã tham chiếu khách hàng.");
        return;
      }
      setQuoteBusy(true);
      setQuoteError("");
      try {
        const res = await postOperationalSaleQuote(payload, signal);
        setQuote(res);
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setQuote(null);
        setQuoteError(
          formatUserFacingError(
            error,
            "Chưa thể tính báo giá đơn bán. Vui lòng kiểm tra thông tin dòng hàng.",
          ),
        );
      } finally {
        setQuoteBusy(false);
      }
    },
    [buildPayload],
  );

  useEffect(() => {
    if (!composerOpen) {
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void runServerQuote(controller.signal);
    }, 280);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [composerOpen, runServerQuote]);

  const resetComposer = useCallback(() => {
    setEditingSaleId(null);
    setSaleDate(todayIsoLocal());
    setCustomerMode("ANONYMOUS");
    setExternalCustomerRef("");
    setCustomerDisplayLabel("");
    setExternalCampaignCode("");
    setOrderDiscountType("NONE");
    setOrderDiscountValue("0");
    setTaxMode("TAX_EXEMPT_OR_EXCLUDED");
    setTaxRatePct("0");
    setPaymentMethod("CASH_MANUAL");
    setPaymentStatus("PAID_MANUAL");
    setCashReceivedAmount("");
    setManualPaymentRef("");
    setOrderNote("");
    setLines(
      workspace?.products[0]
        ? [makeEmptyLine(workspace.products[0].product_id)]
        : [],
    );
    setQuote(null);
    setQuoteError("");
    createIdemRef.current = null;
    confirmIdemRef.current = null;
  }, [workspace]);

  const pollPublished = useCallback(
    (saleId: string, initialAttempt = 0) => {
      const scheduleStep = (attempt: number) => {
        if (pollTimerRef.current !== null) {
          window.clearTimeout(pollTimerRef.current);
        }
        if (attempt > 20) {
          return;
        }
        pollTimerRef.current = window.setTimeout(async () => {
          try {
            const d = await fetchOperationalSaleDetail(saleId);
            onOrderCommittedOrChanged(d);
            if (d.publish_status === "PUBLISHED") {
              onOrderPublished(d);
              void loadWorkspace();
              void loadList(appliedFilters);
              return;
            }
            if (!isOperationalSalePublishTerminal(d.publish_status)) {
              scheduleStep(attempt + 1);
            }
          } catch {
            // Safe silent backoff
          }
        }, getNextPollDelayMs(attempt));
      };
      scheduleStep(initialAttempt);
    },
    [appliedFilters, loadList, loadWorkspace, onOrderCommittedOrChanged, onOrderPublished],
  );

  const handleSave = async (mode: "draft" | "confirm_now") => {
    if (!canOperate || submitBusy) {
      return;
    }
    const payload = buildPayload();
    if (!payload) {
      setSubmitFeedback({
        tone: "danger",
        message: "Vui lòng chọn cửa hàng và ít nhất một sản phẩm có số lượng nguyên dương.",
      });
      return;
    }
    setSubmitBusy(mode);
    setSubmitFeedback(null);
    try {
      let saved: OperationalSaleOrderDetail;
      if (editingSaleId) {
        saved = await updateOperationalSaleDraft(editingSaleId, payload);
      } else {
        if (!createIdemRef.current) {
          createIdemRef.current = createClientActionKey("draft_sale");
        }
        saved = await createOperationalSaleDraft({
          ...payload,
          idempotency_key: createIdemRef.current,
        });
      }

      if (mode === "confirm_now") {
        if (!confirmIdemRef.current) {
          confirmIdemRef.current = createClientActionKey("confirm_sale");
        }
        const confirmed = await confirmOperationalSale(saved.sale_id, {
          idempotency_key: confirmIdemRef.current,
        });
        setSubmitFeedback({
          tone: "success",
          message: `Đã chốt đơn ${confirmed.sale_code}, xuất kho ${formatNumberVi(confirmed.total_issued_base_qty)} đơn vị và xếp hàng cập nhật Tổng quan.`,
        });
        resetComposer();
        setComposerOpen(false);
        onOrderCommittedOrChanged(confirmed);
        void loadWorkspace();
        void loadList(appliedFilters);
        if (confirmed.publish_status === "PUBLISHED") {
          onOrderPublished(confirmed);
        } else {
          pollPublished(confirmed.sale_id, 0);
        }
      } else {
        setSubmitFeedback({
          tone: "success",
          message: editingSaleId
            ? `Đã cập nhật đơn nháp ${saved.sale_code} (chưa trừ tồn kho).`
            : `Đã lưu đơn nháp ${saved.sale_code} (chưa trừ tồn kho).`,
        });
        resetComposer();
        setComposerOpen(false);
        onOrderCommittedOrChanged(saved);
        void loadWorkspace();
        void loadList(appliedFilters);
      }
    } catch (error) {
      setSubmitFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể lưu hoặc xác nhận đơn bán mới. Vui lòng kiểm tra tồn kho và thông tin đơn.",
        ),
      });
    } finally {
      setSubmitBusy(null);
    }
  };

  const handleAddLine = () => {
    const usedIds = new Set(lines.map((l) => l.productId));
    const nextProd =
      workspace?.products.find((p) => !usedIds.has(p.product_id))?.product_id ??
      workspace?.products[0]?.product_id ??
      "";
    setLines((prev) => [...prev, makeEmptyLine(nextProd)]);
    createIdemRef.current = null;
  };

  const handleUpdateLine = (
    index: number,
    patch: Partial<DraftLineState>,
  ) => {
    setLines((prev) =>
      prev.map((item, idx) => (idx === index ? { ...item, ...patch } : item)),
    );
    createIdemRef.current = null;
  };

  const handleRemoveLine = (index: number) => {
    setLines((prev) => prev.filter((_, idx) => idx !== index));
    createIdemRef.current = null;
  };

  const handleFilterSubmit = (event: React.FormEvent) => {
    event.preventDefault();
    setAppliedFilters({
      status: filterStatus || undefined,
      locationId: filterLocationId || undefined,
      paymentStatus: filterPaymentStatus || undefined,
      q: filterQ.trim() || undefined,
      dateFrom: filterDateFrom || undefined,
      dateTo: filterDateTo || undefined,
      page: 1,
      pageSize: 12,
    });
  };

  const handleResetFilters = () => {
    setFilterStatus("");
    setFilterLocationId("");
    setFilterPaymentStatus("");
    setFilterQ("");
    setFilterDateFrom("");
    setFilterDateTo("");
    setAppliedFilters({ page: 1, pageSize: 12 });
  };

  return (
    <div className="@container min-w-0 space-y-5" data-testid="sales-operational-panel">
      {/* Workspace Summary Cards */}
      {wsStatus === "loading" ? (
        <div
          className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4"
          aria-label="Đang tải tổng hợp đơn bán mới"
        >
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
          <Skeleton className="h-28 rounded-xl" />
        </div>
      ) : wsStatus === "error" ? (
        <div
          role="alert"
          className="flex flex-col gap-3 rounded-xl border border-danger-border bg-danger-bg p-4 text-sm text-danger-text sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">Không thể tải không gian đơn bán mới</p>
              <p className="text-xs">{wsError}</p>
            </div>
          </div>
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => void loadWorkspace()}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Thử lại</span>
          </Button>
        </div>
      ) : workspace ? (
        <>
          <div className="grid min-w-0 grid-cols-1 gap-4 @md:grid-cols-2 @4xl:grid-cols-4">
            <KpiCard
              title="Doanh thu thuần đơn mới"
              value={formatDecimalVnd(
                workspace.confirmed_net_revenue_vnd,
                workspace.currency,
              )}
              subtitle="Tổng các đơn đã xác nhận xuất kho"
              icon={Banknote}
              emphasis="hero"
              accent="primary"
            />
            <KpiCard
              title="Đơn nháp chờ chốt"
              value={formatNumberVi(workspace.draft_orders_count)}
              subtitle="Chưa trừ tồn kho vật lý"
              icon={FilePlus2}
              accent="secondary"
            />
            <KpiCard
              title="Đơn đã xác nhận"
              value={formatNumberVi(workspace.confirmed_orders_count)}
              subtitle="Đã ghi sổ xuất kho nguyên tử"
              icon={ShoppingCart}
              accent="primary"
            />
            <KpiCard
              title="Sản lượng đã xuất"
              value={formatNumberVi(workspace.total_issued_base_units)}
              subtitle="Tổng đơn vị tồn kho đã xuất bán"
              icon={PackageCheck}
              accent="secondary"
            />
          </div>

          <div className="flex flex-col gap-2 rounded-xl border border-border bg-surface-subtle/80 px-3.5 py-2.5 text-xs text-text-secondary sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-center gap-2">
              <Info className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
              <span>
                Đơn nháp chưa trừ tồn · Xác nhận mới xuất kho nguyên tử &amp; đồng bộ Tổng quan · Thu tiền thủ công theo đồng nguyên (VND).
              </span>
            </div>

            {canOperate ? (
              <Button
                type="button"
                variant="primary"
                size="sm"
                className="shrink-0"
                disabled={!workspace.ledger_active || workspace.stores.length === 0}
                onClick={() => {
                  if (composerOpen && editingSaleId) {
                    resetComposer();
                  } else {
                    setComposerOpen((prev) => !prev);
                  }
                  setSubmitFeedback(null);
                }}
                data-testid="toggle-operational-sale-composer-btn"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                <span>
                  {composerOpen ? "Đóng biểu mẫu lập đơn" : "Tạo đơn bán mới"}
                </span>
              </Button>
            ) : (
              <Badge variant="neutral" className="whitespace-nowrap">
                Chế độ xem — cần quyền vận hành để lập đơn
              </Badge>
            )}
          </div>
        </>
      ) : null}

      {submitFeedback ? (
        <div
          role="alert"
          className={
            submitFeedback.tone === "success"
              ? "rounded-xl border border-success-border bg-success-bg p-3.5 text-xs font-medium text-success-text"
              : "rounded-xl border border-danger-border bg-danger-bg p-3.5 text-xs font-medium text-danger-text"
          }
          data-testid="operational-sale-submit-feedback"
        >
          {submitFeedback.message}
        </div>
      ) : null}

      {/* Draft / Immediate-Confirm Composer */}
      {composerOpen && workspace && canOperate ? (
        <Card className="min-w-0 overflow-hidden" data-testid="operational-sale-composer">
          <CardHeader className="border-b border-border pb-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>
                  {editingSaleId
                    ? "Chỉnh sửa đơn bán nháp"
                    : "Lập đơn bán vận hành mới tại cửa hàng"}
                </CardTitle>
                <p className="mt-1 text-xs text-text-secondary">
                  Hệ thống tự động tra cứu bảng giá hiệu lực, tính chiết khấu dòng/đơn, thuế GTGT và kiểm tra tồn kho khả dụng tại cửa hàng.
                </p>
              </div>
              {editingSaleId ? (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => {
                    resetComposer();
                    setComposerOpen(false);
                  }}
                >
                  Hủy sửa nháp
                </Button>
              ) : null}
            </div>
          </CardHeader>

          <CardContent className="min-w-0 space-y-5 pt-5">
            {/* Store, Date, Customer & Campaign */}
            <div className="grid min-w-0 grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
              <div className="min-w-0">
                <label
                  htmlFor="op-sale-store"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Cửa hàng xuất bán
                </label>
                <select
                  id="op-sale-store"
                  value={locationId}
                  onChange={(e) => {
                    setLocationId(e.target.value);
                    createIdemRef.current = null;
                  }}
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface"
                  data-testid="op-sale-store-select"
                >
                  {workspace.stores.map((st) => (
                    <option key={st.location_id} value={st.location_id}>
                      {st.location_name} ({st.location_code})
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="op-sale-date"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Ngày giao dịch
                </label>
                <input
                  id="op-sale-date"
                  type="date"
                  value={saleDate}
                  onChange={(e) => {
                    setSaleDate(e.target.value);
                    createIdemRef.current = null;
                  }}
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface tabular-nums"
                  data-testid="op-sale-date-input"
                />
              </div>

              <div>
                <label
                  htmlFor="op-sale-customer-mode"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Loại khách hàng
                </label>
                <select
                  id="op-sale-customer-mode"
                  value={customerMode}
                  onChange={(e) => {
                    const nextMode = e.target.value as CustomerMode;
                    setCustomerMode(nextMode);
                    if (nextMode === "ANONYMOUS") {
                      setExternalCustomerRef("");
                    }
                    createIdemRef.current = null;
                  }}
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface"
                  data-testid="op-sale-customer-mode"
                >
                  <option value="ANONYMOUS">Khách lẻ ẩn danh tại quầy</option>
                  <option value="EXTERNAL_REF">Khách có mã tham chiếu</option>
                </select>
              </div>

              <div>
                <label
                  htmlFor="op-sale-campaign"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Mã chương trình ưu đãi (tùy chọn)
                </label>
                <input
                  id="op-sale-campaign"
                  type="text"
                  maxLength={64}
                  value={externalCampaignCode}
                  onChange={(e) => {
                    setExternalCampaignCode(e.target.value);
                    createIdemRef.current = null;
                  }}
                  placeholder="VD: UU-DAI-HE-2026"
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface"
                  data-testid="op-sale-campaign-input"
                />
              </div>

              {customerMode === "EXTERNAL_REF" ? (
                <>
                  <div>
                    <label
                      htmlFor="op-sale-customer-ref"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Mã tham chiếu khách hàng
                    </label>
                    <input
                      id="op-sale-customer-ref"
                      type="text"
                      maxLength={64}
                      value={externalCustomerRef}
                      onChange={(e) => {
                        setExternalCustomerRef(e.target.value);
                        createIdemRef.current = null;
                      }}
                      placeholder="VD: KH-0099"
                      className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface"
                      data-testid="op-sale-customer-ref-input"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="op-sale-customer-label"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Tên hiển thị khách hàng (tùy chọn)
                    </label>
                    <input
                      id="op-sale-customer-label"
                      type="text"
                      maxLength={120}
                      value={customerDisplayLabel}
                      onChange={(e) => {
                        setCustomerDisplayLabel(e.target.value);
                        createIdemRef.current = null;
                      }}
                      placeholder="VD: Chị Lan - Quận 1"
                      className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface"
                    />
                  </div>
                </>
              ) : null}
            </div>

            {/* Line Items */}
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <h4 className="text-sm font-semibold text-on-surface">
                  Danh sách mặt hàng xuất bán ({lines.length})
                </h4>
                <div className="flex flex-wrap items-center gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={handleAddLine}
                    data-testid="op-sale-add-line-btn"
                  >
                    <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Thêm dòng hàng</span>
                  </Button>
                </div>
              </div>

              <div className="space-y-3">
                {lines.map((line, index) => {
                  const prod = productsById.get(line.productId);
                  const sellable = prod?.sellable_by_location[locationId] ?? 0;
                  const quoteLine = quote?.lines[index];
                  return (
                    <div
                      key={line.key}
                      className="rounded-xl border border-border bg-neutral/60 p-3.5"
                      data-testid={`op-sale-line-${index}`}
                    >
                      <div className="grid min-w-0 grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-12">
                        <div className="min-w-0 xl:col-span-4">
                          <label className="mb-1 block text-xs font-medium text-text-secondary">
                            Sản phẩm (Tồn khả dụng: {formatNumberVi(sellable)}{" "}
                            {prod?.base_unit ?? "đơn vị"})
                          </label>
                          <select
                            value={line.productId}
                            onChange={(e) =>
                              handleUpdateLine(index, {
                                productId: e.target.value,
                                variantId: "",
                              })
                            }
                            className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                            data-testid={`op-sale-line-product-${index}`}
                          >
                            {workspace.products.map((p) => (
                              <option key={p.product_id} value={p.product_id}>
                                {p.product_name} ({p.external_product_id}) — Tồn:{" "}
                                {formatNumberVi(p.sellable_by_location[locationId] ?? 0)}
                              </option>
                            ))}
                          </select>
                        </div>

                        <div className="min-w-0 xl:col-span-3">
                          <label className="mb-1 block text-xs font-medium text-text-secondary">
                            Đơn vị / Biến thể bán
                          </label>
                          <select
                            value={line.variantId}
                            onChange={(e) =>
                              handleUpdateLine(index, { variantId: e.target.value })
                            }
                            className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                            data-testid={`op-sale-line-variant-${index}`}
                          >
                            <option value="">
                              Đơn vị gốc ({prod?.base_unit ?? "đơn vị"} × 1)
                            </option>
                            {(prod?.variants ?? []).map((v) => (
                              <option key={v.variant_id} value={v.variant_id}>
                                {v.variant_name} ({v.selling_unit} ={" "}
                                {v.unit_conversion_factor} {prod?.base_unit ?? "đơn vị"})
                              </option>
                            ))}
                          </select>
                        </div>

                        <div className="min-w-0 xl:col-span-2">
                          <label className="mb-1 block text-xs font-medium text-text-secondary">
                            Số lượng bán
                          </label>
                          <input
                            type="number"
                            min={1}
                            max={100000}
                            step={1}
                            value={line.quantitySold}
                            onChange={(e) =>
                              handleUpdateLine(index, {
                                quantitySold: Math.max(
                                  1,
                                  Math.trunc(Number(e.target.value) || 1),
                                ),
                              })
                            }
                            className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums"
                            data-testid={`op-sale-line-qty-${index}`}
                          />
                        </div>

                        <div className="min-w-0 xl:col-span-2">
                          <label className="mb-1 block text-xs font-medium text-text-secondary">
                            Giá điều chỉnh (tùy chọn)
                          </label>
                          <input
                            type="number"
                            min={0}
                            step={500}
                            value={line.unitPriceOverride}
                            onChange={(e) =>
                              handleUpdateLine(index, {
                                unitPriceOverride: e.target.value,
                              })
                            }
                            placeholder="Theo bảng giá"
                            className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums"
                            data-testid={`op-sale-line-price-${index}`}
                          />
                        </div>

                        <div className="flex items-end justify-end xl:col-span-1">
                          {lines.length > 1 ? (
                            <Button
                              type="button"
                              variant="ghost"
                              size="icon"
                              aria-label="Xóa dòng hàng"
                              onClick={() => handleRemoveLine(index)}
                            >
                              <Trash2 className="h-4 w-4 text-danger-text" aria-hidden="true" />
                            </Button>
                          ) : null}
                        </div>
                      </div>

                      {/* Per-line discount & server quote readout */}
                      <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2.5 text-xs">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-text-muted">Chiết khấu dòng:</span>
                          <select
                            value={line.lineDiscountType}
                            onChange={(e) => {
                              const nextType = e.target.value as DiscountType;
                              handleUpdateLine(index, {
                                lineDiscountType: nextType,
                                lineDiscountValue: nextType === "NONE" ? "0" : line.lineDiscountValue,
                              });
                            }}
                            aria-label="Loại chiết khấu dòng"
                            className="h-8 rounded-lg border border-border bg-surface px-2 text-xs text-on-surface"
                            data-testid={`op-sale-line-disc-type-${index}`}
                          >
                            <option value="NONE">Không giảm</option>
                            <option value="PERCENT">Theo %</option>
                            <option value="FIXED_AMOUNT">Số tiền (VND)</option>
                          </select>
                          {line.lineDiscountType !== "NONE" ? (
                            <input
                              type="number"
                              min={0}
                              step={line.lineDiscountType === "PERCENT" ? 1 : 1000}
                              value={line.lineDiscountValue}
                              onChange={(e) =>
                                handleUpdateLine(index, {
                                  lineDiscountValue: e.target.value,
                                })
                              }
                              className="h-8 w-28 rounded-lg border border-border bg-surface px-2 text-xs text-on-surface tabular-nums"
                              data-testid={`op-sale-line-disc-val-${index}`}
                            />
                          ) : null}
                        </div>

                        {quoteLine ? (
                          <div className="flex flex-wrap items-center gap-2 tabular-nums">
                            <Badge
                              variant={quoteLine.stock_sufficient ? "success" : "danger"}
                            >
                              {quoteLine.stock_sufficient
                                ? `Đủ tồn (xuất ${formatNumberVi(quoteLine.issued_base_qty)} ${quoteLine.base_stock_unit_snapshot})`
                                : `Thiếu tồn (cần ${formatNumberVi(quoteLine.issued_base_qty)}, còn ${formatNumberVi(quoteLine.current_sellable_base_qty ?? 0)})`}
                            </Badge>
                            <span className="text-text-secondary">
                              {getPriceSourceLabel(quoteLine.price_source_snapshot)}:{" "}
                              <strong>
                                {formatDecimalVnd(quoteLine.unit_price_snapshot)}
                              </strong>
                            </span>
                            <span className="font-semibold text-on-surface">
                              Thuần: {formatDecimalVnd(quoteLine.line_net_revenue_amount)}
                            </span>
                          </div>
                        ) : null}
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Order Discount, Tax, and Manual Payment */}
            <div className="grid min-w-0 grid-cols-1 gap-3 rounded-xl border border-border bg-surface-subtle p-4 sm:grid-cols-2 xl:grid-cols-4">
              <div className="min-w-0">
                <label className="mb-1 block text-xs font-medium text-text-secondary">
                  Chiết khấu toàn đơn
                </label>
                <div className="flex min-w-0 gap-1.5">
                  <select
                    value={orderDiscountType}
                    onChange={(e) => {
                      const next = e.target.value as DiscountType;
                      setOrderDiscountType(next);
                      if (next === "NONE") {
                        setOrderDiscountValue("0");
                      }
                      createIdemRef.current = null;
                    }}
                    className="h-9 min-w-0 flex-1 rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface"
                    data-testid="op-sale-order-disc-type"
                  >
                    <option value="NONE">Không giảm</option>
                    <option value="PERCENT">Theo %</option>
                    <option value="FIXED_AMOUNT">Số tiền (VND)</option>
                  </select>
                  {orderDiscountType !== "NONE" ? (
                    <input
                      type="number"
                      min={0}
                      value={orderDiscountValue}
                      onChange={(e) => {
                        setOrderDiscountValue(e.target.value);
                        createIdemRef.current = null;
                      }}
                      className="h-9 w-24 min-w-0 rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface tabular-nums"
                      data-testid="op-sale-order-disc-val"
                    />
                  ) : null}
                </div>
              </div>

              <div className="min-w-0">
                <label className="mb-1 block text-xs font-medium text-text-secondary">
                  Chế độ thuế GTGT
                </label>
                <div className="flex min-w-0 gap-1.5">
                  <select
                    value={taxMode}
                    onChange={(e) => {
                      const next = e.target.value as TaxMode;
                      setTaxMode(next);
                      setTaxRatePct(next === "VAT_EXCLUSIVE" ? "8" : "0");
                      createIdemRef.current = null;
                    }}
                    className="h-9 min-w-0 flex-1 rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface"
                    data-testid="op-sale-tax-mode"
                  >
                    <option value="TAX_EXEMPT_OR_EXCLUDED">
                      Không tách thuế GTGT (0%)
                    </option>
                    <option value="VAT_EXCLUSIVE">Cộng thuế GTGT tách riêng</option>
                  </select>
                  {taxMode === "VAT_EXCLUSIVE" ? (
                    <select
                      value={taxRatePct}
                      onChange={(e) => {
                        setTaxRatePct(e.target.value);
                        createIdemRef.current = null;
                      }}
                      aria-label="Thuế suất GTGT"
                      className="h-9 w-20 shrink-0 rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface tabular-nums"
                      data-testid="op-sale-tax-rate"
                    >
                      <option value="5">5%</option>
                      <option value="8">8%</option>
                      <option value="10">10%</option>
                    </select>
                  ) : null}
                </div>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-text-secondary">
                  Phương thức thu tiền (thủ công)
                </label>
                <select
                  value={paymentMethod}
                  onChange={(e) => {
                    const next = e.target.value as ManualPaymentMethod;
                    setPaymentMethod(next);
                    if (next !== "CASH_MANUAL") {
                      setCashReceivedAmount("");
                    }
                    createIdemRef.current = null;
                  }}
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                  data-testid="op-sale-payment-method"
                >
                  <option value="CASH_MANUAL">Tiền mặt tại quầy</option>
                  <option value="BANK_TRANSFER_MANUAL">
                    Chuyển khoản (ghi nhận thủ công)
                  </option>
                  <option value="CARD_POS_MANUAL">Thẻ quẹt tại quầy (thủ công)</option>
                  <option value="EWALLET_MANUAL">Ví điện tử (ghi nhận thủ công)</option>
                </select>
              </div>

              <div>
                <label className="mb-1 block text-xs font-medium text-text-secondary">
                  Trạng thái thu tiền
                </label>
                <select
                  value={paymentStatus}
                  onChange={(e) => {
                    setPaymentStatus(e.target.value as ManualPaymentStatus);
                    createIdemRef.current = null;
                  }}
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                  data-testid="op-sale-payment-status"
                >
                  <option value="PAID_MANUAL">Đã thu tiền (thủ công)</option>
                  <option value="UNPAID_MANUAL">Chưa thu tiền</option>
                </select>
              </div>

              {paymentMethod === "CASH_MANUAL" ? (
                <div>
                  <label className="mb-1 block text-xs font-medium text-text-secondary">
                    Tiền mặt khách đưa (tùy chọn)
                  </label>
                  <input
                    type="number"
                    min={0}
                    step={1000}
                    value={cashReceivedAmount}
                    onChange={(e) => {
                      setCashReceivedAmount(e.target.value);
                      createIdemRef.current = null;
                    }}
                    placeholder="VD: 500000"
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums"
                    data-testid="op-sale-cash-received"
                  />
                </div>
              ) : null}

              <div>
                <label className="mb-1 block text-xs font-medium text-text-secondary">
                  Mã tham chiếu thu tiền (tùy chọn)
                </label>
                <input
                  type="text"
                  maxLength={120}
                  value={manualPaymentRef}
                  onChange={(e) => {
                    setManualPaymentRef(e.target.value);
                    createIdemRef.current = null;
                  }}
                  placeholder="VD: BIEN-LAI-01"
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                />
              </div>

              <div className="sm:col-span-2">
                <label className="mb-1 block text-xs font-medium text-text-secondary">
                  Ghi chú đơn bán (tùy chọn)
                </label>
                <input
                  type="text"
                  maxLength={500}
                  value={orderNote}
                  onChange={(e) => {
                    setOrderNote(e.target.value);
                    createIdemRef.current = null;
                  }}
                  placeholder="Ghi chú giao hàng tại quầy, đóng gói..."
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                  data-testid="op-sale-note-input"
                />
              </div>
            </div>

            {/* Server Quote Summary & Submit Buttons */}
            <div className="flex flex-col gap-4 rounded-xl border border-navy-800 bg-navy-900 p-4 text-white lg:flex-row lg:items-center lg:justify-between">
              <div className="space-y-1 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-semibold text-on-navy-muted">
                    Tạm tính từ hệ thống:
                  </span>
                  {quoteBusy ? (
                    <span className="text-on-navy-muted">Đang tính lại...</span>
                  ) : quoteError ? (
                    <span className="text-warning-border" data-testid="op-sale-quote-error">
                      {quoteError}
                    </span>
                  ) : quote ? (
                    <span className="tabular-nums" data-testid="op-sale-quote-summary">
                      Tiền hàng {formatDecimalVnd(quote.subtotal_amount)} · Giảm{" "}
                      {formatDecimalVnd(quote.total_discount_amount)} · Thuần{" "}
                      <strong>{formatDecimalVnd(quote.net_revenue_amount)}</strong> · Thuế GTGT{" "}
                      {formatDecimalVnd(quote.tax_amount)}
                    </span>
                  ) : null}
                </div>
                {quote ? (
                  <p className="text-base font-bold tabular-nums" data-testid="op-sale-quote-grand">
                    Tổng khách trả: {formatDecimalVnd(quote.grand_total_amount)}
                    {quote.change_due_amount !== null
                      ? ` · Tiền thừa trả khách: ${formatDecimalVnd(quote.change_due_amount)}`
                      : ""}
                  </p>
                ) : null}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={quoteBusy || submitBusy !== null}
                  onClick={() => void runServerQuote()}
                >
                  <Calculator className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Tính lại</span>
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={submitBusy !== null}
                  onClick={() => void handleSave("draft")}
                  data-testid="op-sale-save-draft-btn"
                >
                  <FilePlus2 className="h-4 w-4" aria-hidden="true" />
                  <span>
                    {submitBusy === "draft"
                      ? "Đang lưu nháp..."
                      : editingSaleId
                        ? "Cập nhật đơn nháp"
                        : "Lưu đơn nháp"}
                  </span>
                </Button>
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  disabled={
                    submitBusy !== null ||
                    (quote !== null && !quote.all_stock_sufficient)
                  }
                  onClick={() => void handleSave("confirm_now")}
                  data-testid="op-sale-confirm-now-btn"
                >
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                  <span>
                    {submitBusy === "confirm_now"
                      ? "Đang chốt & xuất kho..."
                      : "Xác nhận & xuất kho ngay"}
                  </span>
                </Button>
              </div>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Operational Sales Orders List */}
      <Card className="min-w-0 overflow-hidden">
        <CardHeader className="min-w-0 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Danh sách đơn bán vận hành mới</CardTitle>
              <p className="mt-1 text-xs text-text-secondary">
                Quản lý đơn nháp chờ chốt, đơn đã xác nhận xuất kho và in hóa đơn bán lẻ (tách biệt với lịch sử nhập tệp CSV / Excel).
              </p>
            </div>
            {listData ? (
              <Badge variant="neutral" className="tabular-nums">
                Tổng: {formatNumberVi(listData.total)} chứng từ
              </Badge>
            ) : null}
          </div>

          <form
            onSubmit={handleFilterSubmit}
            className="grid min-w-0 grid-cols-1 gap-3 rounded-xl border border-border bg-neutral p-3.5 @md:grid-cols-2 @4xl:grid-cols-12"
          >
            <div className="min-w-0 @4xl:col-span-3">
              <label className="mb-1 block text-xs font-medium text-text-secondary">
                Tìm số hóa đơn / khách / sản phẩm
              </label>
              <div className="relative min-w-0">
                <Search
                  className="pointer-events-none absolute top-2.5 left-2.5 h-4 w-4 text-text-muted"
                  aria-hidden="true"
                />
                <input
                  type="search"
                  value={filterQ}
                  onChange={(e) => setFilterQ(e.target.value)}
                  placeholder="VD: HDB-..., Khách lẻ..."
                  className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface pr-2.5 pl-8 text-xs text-on-surface"
                  data-testid="op-sales-search-input"
                />
              </div>
            </div>

            <div className="min-w-0 @4xl:col-span-2">
              <label className="mb-1 block text-xs font-medium text-text-secondary">
                Trạng thái đơn
              </label>
              <select
                value={filterStatus}
                onChange={(e) => setFilterStatus(e.target.value)}
                aria-label="Lọc trạng thái đơn bán mới"
                className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface"
                data-testid="op-sales-status-filter"
              >
                <option value="">Tất cả trạng thái</option>
                <option value="DRAFT">Đơn nháp</option>
                <option value="CONFIRMED">Đã xác nhận &amp; xuất kho</option>
                <option value="CANCELLED">Đã hủy</option>
              </select>
            </div>

            <div className="min-w-0 @4xl:col-span-3">
              <label className="mb-1 block text-xs font-medium text-text-secondary">
                Cửa hàng
              </label>
              <select
                value={filterLocationId}
                onChange={(e) => setFilterLocationId(e.target.value)}
                aria-label="Lọc theo cửa hàng"
                className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface"
                data-testid="op-sales-store-filter"
              >
                <option value="">Tất cả cửa hàng</option>
                {(workspace?.stores ?? []).map((st) => (
                  <option key={st.location_id} value={st.location_id}>
                    {st.location_name}
                  </option>
                ))}
              </select>
            </div>

            <div className="min-w-0 @4xl:col-span-2">
              <label className="mb-1 block text-xs font-medium text-text-secondary">
                Từ ngày
              </label>
              <input
                type="date"
                value={filterDateFrom}
                onChange={(e) => setFilterDateFrom(e.target.value)}
                className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface tabular-nums"
              />
            </div>

            <div className="min-w-0 @4xl:col-span-2">
              <label className="mb-1 block text-xs font-medium text-text-secondary">
                Đến ngày
              </label>
              <input
                type="date"
                value={filterDateTo}
                onChange={(e) => setFilterDateTo(e.target.value)}
                className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface tabular-nums"
              />
            </div>

            <div className="flex flex-wrap items-center justify-end gap-2 @md:col-span-2 @4xl:col-span-12">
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
                <span>Lọc chứng từ</span>
              </Button>
            </div>
          </form>
        </CardHeader>

        <CardContent className="min-w-0">
          {listStatus === "loading" ? (
            <div className="space-y-3" aria-label="Đang tải đơn bán vận hành">
              <Skeleton className="h-12 w-full rounded-lg" />
              <Skeleton className="h-12 w-full rounded-lg" />
              <Skeleton className="h-12 w-full rounded-lg" />
            </div>
          ) : listStatus === "error" ? (
            <div
              role="alert"
              className="flex flex-col gap-3 rounded-xl border border-danger-border bg-danger-bg p-4 text-sm text-danger-text sm:flex-row sm:items-center sm:justify-between"
            >
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                <div>
                  <p className="font-semibold">Không thể tải đơn bán vận hành</p>
                  <p className="text-xs">{listError}</p>
                </div>
              </div>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void loadList(appliedFilters)}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          ) : listData && listData.items.length === 0 ? (
            <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-neutral px-6 py-12 text-center">
              <ShoppingCart
                className="h-10 w-10 text-text-muted"
                strokeWidth={1.5}
                aria-hidden="true"
              />
              <h3 className="mt-3 text-sm font-semibold text-on-surface">
                Chưa có đơn bán vận hành mới nào
              </h3>
              <p className="mt-1 max-w-md text-xs text-text-secondary">
                {canOperate
                  ? "Bấm Tạo đơn bán mới để lưu nháp hoặc xác nhận xuất kho trực tiếp tại cửa hàng."
                  : "Khi thu ngân hoặc quản lý lập đơn bán mới, danh sách chứng từ và hóa đơn sẽ hiển thị tại đây."}
              </p>
            </div>
          ) : listData ? (
            <div className="space-y-4">
              {/* Desktop Table */}
              <div className="hidden overflow-x-auto rounded-xl border border-border @2xl:block">
                <table
                  className="w-full border-collapse text-left text-xs"
                  data-testid="op-sales-table"
                >
                  <thead className="bg-neutral font-semibold text-text-secondary">
                    <tr className="border-b border-border">
                      <th className="px-3.5 py-3">Số chứng từ</th>
                      <th className="px-3 py-3">Cửa hàng &amp; khách</th>
                      <th className="px-3 py-3">Trạng thái</th>
                      <th className="px-3 py-3 text-right">Xuất kho</th>
                      <th className="px-3 py-3 text-right">Doanh thu thuần</th>
                      <th className="px-3 py-3 text-right">Tổng thu</th>
                      <th className="px-3.5 py-3 text-right">Thao tác</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-surface">
                    {listData.items.map((item) => {
                      const stMeta = getOperationalSaleStatusMeta(item.status);
                      const payMeta = getManualPaymentStatusMeta(item.payment_status);
                      const pubMeta = getOperationalPublishStatusMeta(
                        item.publish_status,
                      );
                      return (
                        <tr
                          key={item.sale_id}
                          className="transition-colors hover:bg-neutral/70"
                          data-testid={`op-sale-row-${item.sale_code}`}
                        >
                          <td className="px-3.5 py-3">
                            <p className="font-mono font-semibold text-on-surface">
                              {item.sale_code}
                            </p>
                            <p className="text-[11px] text-text-muted tabular-nums">
                              {formatDateVi(item.sale_date)}
                            </p>
                          </td>
                          <td className="px-3 py-3">
                            <p className="font-medium text-on-surface">
                              {item.location_name}
                            </p>
                            <p className="text-[11px] text-text-secondary">
                              {item.customer_display_label} ·{" "}
                              {getManualPaymentMethodLabel(item.payment_method)}
                            </p>
                          </td>
                          <td className="px-3 py-3">
                            <div className="flex flex-wrap gap-1">
                              <Badge variant={stMeta.variant} className="whitespace-nowrap">
                                {stMeta.label}
                              </Badge>
                              <Badge variant={payMeta.variant} className="whitespace-nowrap">
                                {payMeta.label}
                              </Badge>
                              {item.status === "CONFIRMED" ? (
                                <Badge variant={pubMeta.variant} className="whitespace-nowrap">
                                  {pubMeta.label}
                                </Badge>
                              ) : null}
                            </div>
                          </td>
                          <td className="px-3 py-3 text-right font-mono text-on-surface tabular-nums">
                            {formatNumberVi(item.total_issued_base_qty)} đv
                          </td>
                          <td className="px-3 py-3 text-right font-medium text-on-surface tabular-nums whitespace-nowrap">
                            {formatDecimalVnd(item.net_revenue_amount, item.currency)}
                          </td>
                          <td className="px-3 py-3 text-right font-bold text-on-surface tabular-nums whitespace-nowrap">
                            {formatDecimalVnd(item.grand_total_amount, item.currency)}
                          </td>
                          <td className="px-3.5 py-3 text-right">
                            <div className="inline-flex items-center gap-1.5">
                              <Button
                                type="button"
                                variant="ghost"
                                size="sm"
                                aria-label={`In hóa đơn ${item.sale_code}`}
                                onClick={() => onOpenReceipt(item.sale_id)}
                                data-testid={`op-sale-receipt-btn-${item.sale_code}`}
                              >
                                <Printer className="h-3.5 w-3.5" aria-hidden="true" />
                              </Button>
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                onClick={() => onSelectSale(item.sale_id)}
                                data-testid={`op-sale-detail-btn-${item.sale_code}`}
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

              {/* Mobile Cards (Zero Overflow at 375px & 200% Zoom) */}
              <div className="space-y-3 @2xl:hidden">
                {listData.items.map((item) => {
                  const stMeta = getOperationalSaleStatusMeta(item.status);
                  return (
                    <div
                      key={item.sale_id}
                      className="rounded-xl border border-border bg-surface p-3.5 text-xs"
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div className="min-w-0">
                          <p className="truncate font-mono text-sm font-semibold text-on-surface">
                            {item.sale_code}
                          </p>
                          <p className="text-text-secondary">
                            {formatDateVi(item.sale_date)} · {item.location_name}
                          </p>
                        </div>
                        <Badge variant={stMeta.variant}>{stMeta.label}</Badge>
                      </div>
                      <p className="mt-1.5 text-text-secondary">
                        {item.customer_display_label} · Xuất{" "}
                        {formatNumberVi(item.total_issued_base_qty)} đơn vị
                      </p>
                      <div className="mt-3 flex items-center justify-between gap-2 border-t border-border pt-2.5">
                        <div>
                          <p className="text-[11px] text-text-muted">Tổng thanh toán</p>
                          <p className="text-sm font-bold text-on-surface tabular-nums">
                            {formatDecimalVnd(item.grand_total_amount, item.currency)}
                          </p>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <Button
                            type="button"
                            variant="outline"
                            size="sm"
                            onClick={() => onOpenReceipt(item.sale_id)}
                          >
                            <Printer className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>In</span>
                          </Button>
                          <Button
                            type="button"
                            variant="primary"
                            size="sm"
                            onClick={() => onSelectSale(item.sale_id)}
                          >
                            <span>Chi tiết</span>
                          </Button>
                        </div>
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Pagination */}
              {listData.total_pages > 1 ? (
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3 text-xs text-text-secondary">
                  <span className="tabular-nums">
                    Trang {listData.page} / {listData.total_pages} · Tổng{" "}
                    {formatNumberVi(listData.total)} chứng từ
                  </span>
                  <div className="flex items-center gap-2">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={listData.page <= 1}
                      onClick={() =>
                        setAppliedFilters((prev) => ({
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
                      variant="outline"
                      size="sm"
                      disabled={listData.page >= listData.total_pages}
                      onClick={() =>
                        setAppliedFilters((prev) => ({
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
            </div>
          ) : null}
        </CardContent>
      </Card>
    </div>
  );
}
