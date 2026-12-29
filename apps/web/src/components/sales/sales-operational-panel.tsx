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
  Minus,
  Package,
  Plus,
  Printer,
  RefreshCw,
  RotateCcw,
  Search,
  ShoppingCart,
  Trash2,
} from "lucide-react";
import { FigureCard } from "@/components/shared/figure-card";
import { formatPackContent, getPhotoStatusNote } from "@/components/products/product-helpers";
import { cn, createClientActionKey } from "@/lib/utils";
import {
  formatDecimalVnd,
  getManualPaymentMethodLabel,
  getNextPollDelayMs,
  getOperationalPublishStatusMeta,
  getOperationalSaleStatusMeta,
  getPriceSourceLabel,
  getSaleCollectionMeta,
  getCustomerNameProblem,
  getSaleDateProblem,
  getSaleDateState,
  getTypedCustomerName,
  isOperationalSalePublishTerminal,
  readCustomerNameProblem,
  readSaleDateProblem,
  type SaleDateProblem,
} from "@/components/sales/sales-helpers";
import { CustomerNameField } from "@/components/sales/customer-name-field";
import { SaleDateNotice } from "@/components/sales/sale-date-notice";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiClientError,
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
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import type {
  CustomerMode,
  DiscountType,
  ManualPaymentMethod,
  ManualPaymentStatus,
  OperationalCatalogProductOption,
  OperationalSaleLineInputPayload,
  OperationalSaleOrderDetail,
  OperationalSaleOrderListResponse,
  OperationalSaleOrderPayloadBase,
  OperationalSaleQuoteResponse,
  OperationalSalesWorkspaceResponse,
  OperationalVariantOption,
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
  canBackdate: boolean;
  refreshNonce: number;
  openComposerNonce?: number;
  presetStatusFilter?: string;
  onClearPresetStatusFilter?: () => void;
  editingDraft: OperationalSaleOrderDetail | null;
  initialCampaignCode?: string;
  initialLocationId?: string;
  onClearEditingDraft: () => void;
  onSelectSale: (saleId: string) => void;
  onOpenReceipt: (saleId: string) => void;
  onOrderCommittedOrChanged: (detail: OperationalSaleOrderDetail) => void;
  onOrderPublished: (detail: OperationalSaleOrderDetail) => void;
}

function normalizeSearchVi(input: string): string {
  return input
    .toLowerCase()
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/\s+/g, " ")
    .trim();
}

/** Price of one pack at a branch, as the server resolved it. Null means the pack has no price yet. */
function packPriceAt(
  product: OperationalCatalogProductOption,
  variant: OperationalVariantOption | null,
  locationId: string,
): string | null {
  return variant
    ? (variant.price_by_location?.[locationId] ?? variant.selling_price)
    : (product.price_by_location?.[locationId] ?? product.base_selling_price);
}

function makeLine(productId: string, variantId: string): DraftLineState {
  return {
    key: createClientActionKey("line"),
    productId,
    variantId,
    quantitySold: 1,
    unitPriceOverride: "",
    lineDiscountType: "NONE",
    lineDiscountValue: "0",
    note: "",
  };
}

export function SalesOperationalPanel({
  canOperate,
  canBackdate,
  refreshNonce,
  openComposerNonce = 0,
  presetStatusFilter = "",
  onClearPresetStatusFilter,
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
  const [filterStatus, setFilterStatus] = useState(presetStatusFilter);
  const [filterLocationId, setFilterLocationId] = useState("");
  const [filterPaymentStatus, setFilterPaymentStatus] = useState("");
  const [filterQ, setFilterQ] = useState("");
  const [filterDateFrom, setFilterDateFrom] = useState("");
  const [filterDateTo, setFilterDateTo] = useState("");
  const [appliedFilters, setAppliedFilters] = useState<OperationalSalesFilters>({
    status: presetStatusFilter || undefined,
    page: 1,
    pageSize: 12,
  });

  // Composer State (open by default for operators unless jumped from a status preset)
  const [composerOpen, setComposerOpen] = useState(
    () => canOperate && !presetStatusFilter,
  );
  const [editingSaleId, setEditingSaleId] = useState<string | null>(null);
  const [locationId, setLocationId] = useState(initialLocationId);
  // Null follows the server's Vietnam day, so a form left open overnight moves on with it.
  const [pickedDate, setPickedDate] = useState<string | null>(null);
  const businessDate = workspace?.business_date ?? "";
  const saleDate = pickedDate ?? businessDate;
  const saleDateState = getSaleDateState(saleDate, businessDate, canBackdate);
  const [backdateReason, setBackdateReason] = useState("");
  const [dateProblem, setDateProblem] = useState<SaleDateProblem | null>(null);
  const [customerMode, setCustomerMode] = useState<CustomerMode>("ANONYMOUS");
  const [externalCustomerRef, setExternalCustomerRef] = useState("");
  const [customerDisplayLabel, setCustomerDisplayLabel] = useState("");
  const [nameProblem, setNameProblem] = useState<string | null>(null);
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

  // Quick product picker search state
  const [productQuery, setProductQuery] = useState("");
  const [pickerFocused, setPickerFocused] = useState(false);
  const [pickerNotice, setPickerNotice] = useState("");

  const [quotedKey, setQuotedKey] = useState("");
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
  const pickerRef = useRef<HTMLDivElement | null>(null);

  const canOverridePrice = workspace?.can_override_price ?? true;

  // Apply preset status filter when jumping from Tab 1 KPI cards
  useEffect(() => {
    if (!presetStatusFilter) {
      return;
    }
    const timer = window.setTimeout(() => {
      setFilterStatus(presetStatusFilter);
      setComposerOpen(false);
      setAppliedFilters({
        status: presetStatusFilter,
        page: 1,
        pageSize: 12,
      });
      onClearPresetStatusFilter?.();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [presetStatusFilter, onClearPresetStatusFilter]);

  // Close picker dropdown when clicking outside
  useEffect(() => {
    const onDocClick = (event: MouseEvent) => {
      if (
        pickerRef.current &&
        event.target instanceof Node &&
        !pickerRef.current.contains(event.target)
      ) {
        setPickerFocused(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    return () => document.removeEventListener("mousedown", onDocClick);
  }, []);

  const loadWorkspace = useCallback(
    async (signal?: AbortSignal, options?: { silent?: boolean }) => {
      const silent = Boolean(options?.silent);
      if (!silent) {
        setWsStatus("loading");
        setWsError("");
      }
      try {
        const res = await fetchOperationalSalesWorkspace(signal);
        setWorkspace(res);
        setWsStatus("success");
        setWsError("");
        setLocationId((prev) => prev || res.stores[0]?.location_id || "");
      } catch (error) {
        if (silent || (error instanceof DOMException && error.name === "AbortError")) {
          return;
        }
        setWsError(
          formatUserFacingError(
            error,
            "Không thể tải danh mục sản phẩm và cửa hàng. Vui lòng thử lại.",
          ),
        );
        setWsStatus("error");
      }
    },
    [],
  );

  const loadList = useCallback(
    async (
      filters: OperationalSalesFilters,
      signal?: AbortSignal,
      options?: { silent?: boolean },
    ) => {
      const silent = Boolean(options?.silent);
      if (!silent) {
        setListStatus("loading");
        setListError("");
      }
      try {
        const res = await fetchOperationalSales(filters, signal);
        setListData(res);
        setListStatus("success");
        setListError("");
      } catch (error) {
        if (silent || (error instanceof DOMException && error.name === "AbortError")) {
          return;
        }
        setListError(
          formatUserFacingError(
            error,
            "Không thể tải danh sách đơn bán tại quầy. Vui lòng thử lại.",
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

  useRealtimeDomains(
    ["sales", "commerce_orders", "inventory", "products_pricing", "purchasing_finance"],
    () => {
      void loadWorkspace(undefined, { silent: true });
      void loadList(appliedFilters, undefined, { silent: true });
    },
    { debounceMs: 300 },
  );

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
      setPickedDate(editingDraft.sale_date);
      setBackdateReason("");
      setDateProblem(null);
      setCustomerMode(editingDraft.customer_mode);
      setExternalCustomerRef(editingDraft.external_customer_ref ?? "");
      setCustomerDisplayLabel(getTypedCustomerName(editingDraft.customer_display_label));
      setNameProblem(null);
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
    const map = new Map<string, OperationalCatalogProductOption>();
    for (const p of workspace?.products ?? []) {
      map.set(p.product_id, p);
    }
    return map;
  }, [workspace]);

  const filteredPickerProducts = useMemo(() => {
    const catalog = workspace?.products ?? [];
    const qNorm = normalizeSearchVi(productQuery);
    const ranked = catalog.filter((p) => {
      if (!qNorm) return true;
      const haystack = normalizeSearchVi(
        `${p.product_code ?? ""} ${p.external_product_id} ${p.product_name} ${p.brand_name ?? ""} ${p.barcode ?? ""} ${p.category_name} ${p.variants.map((v) => `${v.product_code ?? ""} ${v.variant_sku} ${v.variant_name}`).join(" ")}`,
      );
      return haystack.includes(qNorm);
    });
    // Sort in-stock items at the selected branch first
    return ranked
      .slice()
      .sort((a, b) => {
        const stockA = a.sellable_by_location[locationId] ?? 0;
        const stockB = b.sellable_by_location[locationId] ?? 0;
        if ((stockA > 0) !== (stockB > 0)) {
          return stockA > 0 ? -1 : 1;
        }
        return a.product_name.localeCompare(b.product_name, "vi");
      })
      .slice(0, 12);
  }, [workspace, productQuery, locationId]);

  // One row per pack: the base unit first, then every lốc / thùng with its own price.
  const pickerRows = useMemo(
    () =>
      filteredPickerProducts.flatMap((product) =>
        [null, ...product.variants].map((variant) => ({ product, variant })),
      ),
    [filteredPickerProducts],
  );

  const handleQuickAddProduct = (
    prod: OperationalCatalogProductOption,
    variant: OperationalVariantOption | null,
  ) => {
    const variantId = variant?.variant_id ?? "";
    const existing = lines.find((l) => l.productId === prod.product_id);
    if (existing && existing.variantId !== variantId) {
      setPickerNotice(
        `${prod.product_name} đã có trong đơn với quy cách khác. Hãy đổi quy cách ngay trên dòng hàng, hoặc lập thêm một đơn cho quy cách này.`,
      );
      setPickerFocused(false);
      return;
    }
    setPickerNotice("");
    setLines((prev) =>
      existing
        ? prev.map((item) =>
            item.key === existing.key ? { ...item, quantitySold: item.quantitySold + 1 } : item,
          )
        : [...prev, makeLine(prod.product_id, variantId)],
    );
    setProductQuery("");
    setPickerFocused(false);
    createIdemRef.current = null;
  };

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
        unit_price_override:
          canOverridePrice && l.unitPriceOverride.trim()
            ? l.unitPriceOverride.trim()
            : null,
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
    canOverridePrice,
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

  const payloadKey = useMemo(() => JSON.stringify(buildPayload()), [buildPayload]);
  // The cashier may only save the exact order whose total is on screen.
  const quoteIsCurrent = quote !== null && quotedKey === payloadKey;

  const runServerQuote = useCallback(
    async (signal?: AbortSignal) => {
      const payload = buildPayload();
      if (!payload) {
        setQuote(null);
        setQuoteError("");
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
        setQuotedKey(JSON.stringify(payload));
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
    }, 260);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [composerOpen, runServerQuote]);

  const resetComposer = useCallback(() => {
    setEditingSaleId(null);
    setPickedDate(null);
    setBackdateReason("");
    setDateProblem(null);
    setCustomerMode("ANONYMOUS");
    setExternalCustomerRef("");
    setCustomerDisplayLabel("");
    setNameProblem(null);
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
    setLines([]);
    setProductQuery("");
    setQuote(null);
    setQuoteError("");
    createIdemRef.current = null;
    confirmIdemRef.current = null;
  }, []);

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

  const showDateProblem = (problem: SaleDateProblem) => {
    setDateProblem(problem);
    // The reason field may only appear with this update, so focus after it is on screen.
    window.setTimeout(() => {
      document
        .getElementById(problem.field === "reason" ? "op-sale-date-reason" : "op-sale-date")
        ?.focus();
    }, 50);
  };

  const showNameProblem = (message: string) => {
    setNameProblem(message);
    document.getElementById("op-sale-customer-name")?.focus();
  };

  const handleSave = async (mode: "draft" | "confirm_now") => {
    if (!canOperate || submitBusy) {
      return;
    }
    const payload = buildPayload();
    if (!payload) {
      setSubmitFeedback({
        tone: "danger",
        message: "Vui lòng chọn cửa hàng và thêm ít nhất một sản phẩm vào giỏ đơn.",
      });
      return;
    }
    if (!quoteIsCurrent) {
      return;
    }
    const problem =
      mode === "confirm_now" ? getSaleDateProblem(saleDateState, backdateReason) : null;
    if (problem) {
      showDateProblem(problem);
      return;
    }
    setDateProblem(null);
    const missingName =
      mode === "confirm_now" ? getCustomerNameProblem(paymentStatus, customerDisplayLabel) : null;
    if (missingName) {
      showNameProblem(missingName);
      return;
    }
    const checkedPayload = {
      ...payload,
      expected_grand_total_amount: quote.grand_total_amount,
    };
    setSubmitBusy(mode);
    setSubmitFeedback(null);
    let savedDraft: OperationalSaleOrderDetail | null = null;
    try {
      if (editingSaleId) {
        savedDraft = await updateOperationalSaleDraft(editingSaleId, checkedPayload);
      } else {
        if (!createIdemRef.current) {
          createIdemRef.current = createClientActionKey("draft_sale");
        }
        savedDraft = await createOperationalSaleDraft({
          ...checkedPayload,
          idempotency_key: createIdemRef.current,
        });
      }

      if (mode === "confirm_now") {
        // Persist draft ID immediately so if confirm fails (e.g. concurrent stock depletion),
        // the next attempt updates & confirms the SAME draft instead of creating an orphan.
        setEditingSaleId(savedDraft.sale_id);
        createIdemRef.current = null;

        if (!confirmIdemRef.current) {
          confirmIdemRef.current = createClientActionKey("confirm_sale");
        }
        const confirmed = await confirmOperationalSale(savedDraft.sale_id, {
          idempotency_key: confirmIdemRef.current,
          backdate_reason: saleDateState === "allowed" ? backdateReason.trim() : null,
        });
        setSubmitFeedback({
          tone: "success",
          message: `Đã chốt đơn ${confirmed.sale_code}, xuất kho ${formatNumberVi(confirmed.total_items_count)} mặt hàng và xếp hàng cập nhật báo cáo.`,
        });
        resetComposer();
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
            ? `Đã cập nhật đơn nháp ${savedDraft.sale_code} (chưa trừ tồn kho, chưa ghi nhận doanh thu).`
            : `Đã lưu đơn nháp ${savedDraft.sale_code} (chưa trừ tồn kho, chưa ghi nhận doanh thu).`,
        });
        resetComposer();
        onOrderCommittedOrChanged(savedDraft);
        void loadWorkspace();
        void loadList(appliedFilters);
      }
    } catch (error) {
      if (error instanceof ApiClientError && error.errorCode === "PRICE_CHANGED") {
        void loadWorkspace();
        void runServerQuote();
      }
      // Refresh workspace stock if confirm failed so cashier sees latest sellable quantities
      if (savedDraft && mode === "confirm_now") {
        void loadWorkspace();
        void loadList(appliedFilters);
      }
      const refusedDate = readSaleDateProblem(error);
      if (refusedDate) {
        setPickedDate(payload.sale_date);
        showDateProblem(refusedDate);
        return;
      }
      const refusedName = readCustomerNameProblem(error);
      if (refusedName) {
        showNameProblem(refusedName);
        return;
      }
      setSubmitFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể lưu hoặc xác nhận đơn bán. Vui lòng kiểm tra tồn khả dụng, giá và quyền chiết khấu.",
        ),
      });
    } finally {
      setSubmitBusy(null);
    }
  };

  const handleUpdateLine = (index: number, patch: Partial<DraftLineState>) => {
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
      paymentStatus: filterPaymentStatus === "OWED" ? undefined : filterPaymentStatus || undefined,
      owedOnly: filterPaymentStatus === "OWED",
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
      {/* Workspace Summary Strip */}
      {wsStatus === "loading" ? (
        <div
          className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4"
          aria-label="Đang tải tổng hợp bán hàng tại quầy"
        >
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
          <Skeleton className="h-24 rounded-xl" />
        </div>
      ) : wsStatus === "error" ? (
        <div
          role="alert"
          className="flex flex-col gap-3 rounded-xl border border-danger-border bg-danger-bg p-4 text-sm text-danger-text sm:flex-row sm:items-center sm:justify-between"
        >
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">Không thể tải không gian lập đơn bán</p>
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
        <div className="grid min-w-0 grid-cols-1 gap-3 @md:grid-cols-2 @4xl:grid-cols-4">
          <FigureCard
            hero
            label="Doanh thu đơn tại quầy"
            icon={Banknote}
            value={formatDecimalVnd(workspace.confirmed_net_revenue_vnd, workspace.currency)}
            note="Chỉ tính đơn đã xác nhận xuất kho"
          />
          <FigureCard
            tone="amber"
            label="Đơn nháp chờ chốt"
            icon={FilePlus2}
            value={formatNumberVi(workspace.draft_orders_count)}
            note="Chưa trừ tồn kho"
          />
          <FigureCard
            tone="blue"
            label="Đơn đã xác nhận"
            icon={ShoppingCart}
            value={formatNumberVi(workspace.confirmed_orders_count)}
            note="Đã ghi sổ xuất kho"
          />
          <FigureCard
            tone="teal"
            label="Đơn chờ cập nhật báo cáo"
            icon={RefreshCw}
            value={formatNumberVi(workspace.publish_pending_count)}
            note="Đã xuất kho, đang lên báo cáo"
          />
        </div>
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

      {/* 2-Column Responsive POS Composer */}
      {workspace && canOperate ? (
        <Card className="min-w-0 overflow-visible" data-testid="operational-sale-composer">
          <CardHeader className="border-b border-border pb-3.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <CardTitle>
                  {editingSaleId
                    ? "Chỉnh sửa đơn nháp tại quầy"
                    : "Lập đơn bán hàng tại quầy"}
                </CardTitle>
                <p className="mt-0.5 text-xs text-text-secondary">
                  Chọn chi nhánh, tìm nhanh sản phẩm theo tên hoặc mã SP; hệ thống tự tra cứu bảng giá và kiểm tra tồn khả dụng.
                </p>
              </div>
              <div className="flex items-center gap-2">
                {editingSaleId ? (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={resetComposer}
                  >
                    Tạo đơn mới
                  </Button>
                ) : null}
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => setComposerOpen((v) => !v)}
                  data-testid="toggle-operational-sale-composer-btn"
                >
                  {composerOpen ? "Thu gọn" : "Mở biểu mẫu tạo đơn"}
                </Button>
              </div>
            </div>
          </CardHeader>

          {composerOpen ? (
            <CardContent className="pt-4">
              {!workspace.ledger_active || workspace.stores.length === 0 ? (
                <div
                  role="alert"
                  className="rounded-xl border border-warning-border bg-warning-bg p-4 text-xs text-warning-text"
                >
                  Chưa có cửa hàng hoặc sổ kho hoạt động trong phạm vi tài khoản của bạn.
                </div>
              ) : (
                <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
                  {/* LEFT COLUMN: Store, Product Search Picker & Cart */}
                  <div className="min-w-0 space-y-4 lg:col-span-7">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div>
                        <label
                          htmlFor="op-sale-store"
                          className="mb-1 block text-xs font-medium text-text-secondary"
                        >
                          Chi nhánh xuất bán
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
                          Ngày bán
                        </label>
                        <input
                          id="op-sale-date"
                          type="date"
                          value={saleDate}
                          onChange={(e) => {
                            setPickedDate(e.target.value);
                            setDateProblem(null);
                            createIdemRef.current = null;
                          }}
                          aria-invalid={dateProblem?.field === "date"}
                          aria-describedby="op-sale-date-status"
                          className="h-9 w-full scroll-mb-40 rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary aria-invalid:border-danger-text"
                          data-testid="op-sale-date-input"
                        />
                        <div className="mt-1.5">
                          <SaleDateNotice
                            id="op-sale-date"
                            state={saleDateState}
                            saleDate={saleDate}
                            businessDate={businessDate}
                            reason={backdateReason}
                            onReasonChange={(value) => {
                              setBackdateReason(value);
                              setDateProblem(null);
                            }}
                            problem={dateProblem}
                            fixLabel="Đổi về hôm nay"
                            onFix={() => {
                              setPickedDate(null);
                              setDateProblem(null);
                              createIdemRef.current = null;
                            }}
                            disabled={submitBusy !== null}
                          />
                        </div>
                      </div>
                    </div>

                    {/* Smart Product Search & Quick-Add Picker */}
                    <div ref={pickerRef} className="relative">
                      <label
                        htmlFor="op-sale-product-picker"
                        className="mb-1 block text-xs font-semibold text-on-surface"
                      >
                        Tìm và thêm sản phẩm vào đơn
                      </label>
                      <div className="relative">
                        <Search
                          className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-text-muted"
                          aria-hidden="true"
                        />
                        <input
                          id="op-sale-product-picker"
                          type="search"
                          value={productQuery}
                          onFocus={() => setPickerFocused(true)}
                          onChange={(e) => {
                            setProductQuery(e.target.value);
                            setPickerFocused(true);
                          }}
                          placeholder="Nhập tên sản phẩm, mã SP0001 hoặc mã vạch để thêm nhanh..."
                          className="h-10 w-full rounded-xl border border-border-strong bg-surface pr-3 pl-9 text-sm text-on-surface placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          data-testid="op-sale-product-picker"
                        />
                      </div>

                      {pickerFocused ? (
                        <div className="absolute z-30 mt-1.5 max-h-80 w-full overflow-y-auto rounded-xl border border-border-strong bg-surface p-1.5 shadow-xl">
                          {pickerRows.length === 0 ? (
                            <p className="px-3 py-4 text-center text-xs text-text-muted">
                              Không tìm thấy sản phẩm phù hợp với &ldquo;{productQuery}&rdquo;.
                            </p>
                          ) : (
                            <ul className="divide-y divide-border/60">
                              {pickerRows.map(({ product: prod, variant }) => {
                                const factor = variant?.unit_conversion_factor ?? 1;
                                const sellingUnit = variant?.selling_unit || prod.base_unit;
                                const avail = Math.floor(
                                  (prod.sellable_by_location[locationId] ?? 0) / factor,
                                );
                                const price = packPriceAt(prod, variant, locationId);
                                const photo = factor === 1 ? prod.thumbnail_url : null;
                                const photoNote = getPhotoStatusNote(
                                  factor === 1 ? prod.photo_status : "WRONG_PACK",
                                );
                                return (
                                  <li key={`${prod.product_id}:${variant?.variant_id ?? ""}`}>
                                    <button
                                      type="button"
                                      disabled={price === null && !canOverridePrice}
                                      onClick={() => handleQuickAddProduct(prod, variant)}
                                      className="flex w-full items-center justify-between gap-3 rounded-lg px-2.5 py-2 text-left transition-colors hover:bg-primary-soft/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:opacity-60"
                                    >
                                      <div className="flex min-w-0 items-center gap-2.5">
                                        {photo ? (
                                          /* eslint-disable-next-line @next/next/no-img-element */
                                          <img
                                            src={photo}
                                            alt={prod.product_name}
                                            loading="lazy"
                                            className="h-10 w-10 shrink-0 rounded-lg border border-border object-cover bg-neutral"
                                          />
                                        ) : (
                                          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-border bg-neutral text-text-muted">
                                            <Package className="h-4 w-4" aria-hidden="true" />
                                          </div>
                                        )}
                                        <div className="min-w-0">
                                          <p className="truncate text-xs font-semibold text-on-surface">
                                            {prod.product_name}
                                            {variant ? ` – ${variant.variant_name}` : ""}
                                          </p>
                                          <p className="mt-0.5 truncate text-[11px] text-text-muted">
                                            {(variant ?? prod).product_code ? (
                                              <span className="font-mono font-semibold text-primary">
                                                {(variant ?? prod).product_code}
                                              </span>
                                            ) : (
                                              <span className="font-mono">
                                                {prod.external_product_id}
                                              </span>
                                            )}
                                            {" · "}
                                            {variant
                                              ? (formatPackContent(sellingUnit, factor, prod.base_unit) ??
                                                sellingUnit)
                                              : `${prod.base_unit}${prod.pack_spec ? ` (${prod.pack_spec})` : ""}`}
                                          </p>
                                          {photoNote ? (
                                            <p className="mt-0.5 truncate text-[11px] text-warning-text">
                                              {photoNote}
                                            </p>
                                          ) : null}
                                        </div>
                                      </div>

                                      <div className="shrink-0 text-right tabular-nums">
                                        <p
                                          className={cn(
                                            "text-xs font-semibold",
                                            price === null ? "text-danger-text" : "text-on-surface",
                                          )}
                                        >
                                          {price === null
                                            ? "Chưa có giá bán"
                                            : `${formatDecimalVnd(price)}/${sellingUnit.toLowerCase()}`}
                                        </p>
                                        <Badge
                                          variant={avail > 0 ? "success" : "danger"}
                                          className="mt-0.5"
                                        >
                                          {avail > 0
                                            ? `Còn ${formatNumberVi(avail)} ${sellingUnit.toLowerCase()}`
                                            : "Hết hàng"}
                                        </Badge>
                                      </div>
                                    </button>
                                  </li>
                                );
                              })}
                            </ul>
                          )}
                        </div>
                      ) : null}
                      {pickerNotice ? (
                        <p role="alert" className="mt-1.5 text-xs text-warning-text">
                          {pickerNotice}
                        </p>
                      ) : null}
                    </div>

                    {/* Cart Lines */}
                    <div className="space-y-2.5">
                      <div className="flex items-center justify-between">
                        <h4 className="text-xs font-semibold tracking-wide text-text-secondary uppercase">
                          Giỏ hàng ({lines.length} dòng)
                        </h4>
                        {lines.length > 0 ? (
                          <button
                            type="button"
                            onClick={() => setLines([])}
                            className="text-xs font-medium text-danger-text hover:underline"
                          >
                            Xóa toàn bộ giỏ
                          </button>
                        ) : null}
                      </div>

                      {lines.length === 0 ? (
                        <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-neutral/60 px-4 py-8 text-center">
                          <ShoppingCart
                            className="h-8 w-8 text-text-muted"
                            strokeWidth={1.5}
                            aria-hidden="true"
                          />
                          <p className="mt-2 text-xs font-semibold text-on-surface">
                            Giỏ đơn hàng đang trống
                          </p>
                          <p className="mt-0.5 text-[11px] text-text-secondary">
                            Gõ tên sản phẩm hoặc mã SP vào ô tìm kiếm phía trên để thêm nhanh vào đơn.
                          </p>
                        </div>
                      ) : (
                        <div className="space-y-2.5">
                          {lines.map((line, index) => {
                            const prod = productsById.get(line.productId);
                            const sellable = prod?.sellable_by_location[locationId] ?? 0;
                            const variant =
                              prod?.variants.find((v) => v.variant_id === line.variantId) ?? null;
                            const candidate = quote?.lines[index];
                            const quoteLine =
                              candidate?.product_id === line.productId &&
                              (candidate.variant_id ?? "") === line.variantId
                                ? candidate
                                : undefined;
                            const missingPrice =
                              prod !== undefined &&
                              !line.unitPriceOverride.trim() &&
                              packPriceAt(prod, variant, locationId) === null;
                            const photo = variant ? quoteLine?.thumbnail_url : prod?.thumbnail_url;
                            const photoNote = getPhotoStatusNote(
                              variant ? quoteLine?.photo_status : prod?.photo_status,
                            );
                            return (
                              <div
                                key={line.key}
                                className="rounded-xl border border-border bg-neutral/50 p-3.5"
                                data-testid={`op-sale-line-${index}`}
                              >
                                <div className="flex items-start justify-between gap-2.5">
                                  <div className="flex min-w-0 items-start gap-2.5">
                                    {photo ? (
                                      /* eslint-disable-next-line @next/next/no-img-element */
                                      <img
                                        src={photo}
                                        alt={prod?.product_name ?? ""}
                                        loading="lazy"
                                        className="h-11 w-11 shrink-0 rounded-lg border border-border object-cover bg-surface"
                                      />
                                    ) : (
                                      <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-lg border border-border bg-surface text-text-muted">
                                        <Package className="h-5 w-5" aria-hidden="true" />
                                      </div>
                                    )}
                                    <div className="min-w-0">
                                      <p className="text-sm font-semibold text-on-surface">
                                        {prod?.product_name ?? line.productId}
                                      </p>
                                      <p className="mt-0.5 text-[11px] text-text-muted">
                                        {(variant ?? prod)?.product_code ? (
                                          <span className="font-mono font-semibold text-primary">
                                            {(variant ?? prod)?.product_code}
                                          </span>
                                        ) : null}
                                        {(variant ?? prod)?.product_code ? " · " : ""}
                                        <span className="font-mono">
                                          {variant?.variant_sku ?? prod?.external_product_id}
                                        </span>
                                        {!variant && prod?.pack_spec ? ` · ${prod.pack_spec}` : ""}
                                        {" · "}
                                        <span>
                                          Tồn khả dụng:{" "}
                                          <strong className="tabular-nums text-on-surface">
                                            {formatNumberVi(sellable)} {prod?.base_unit ?? ""}
                                          </strong>
                                        </span>
                                      </p>
                                      {photoNote ? (
                                        <p className="mt-0.5 text-[11px] text-warning-text">
                                          {photoNote}
                                        </p>
                                      ) : null}
                                    </div>
                                  </div>

                                  <Button
                                    type="button"
                                    variant="ghost"
                                    size="icon"
                                    aria-label="Xóa dòng hàng"
                                    onClick={() => handleRemoveLine(index)}
                                  >
                                    <Trash2 className="h-4 w-4 text-danger-text" aria-hidden="true" />
                                  </Button>
                                </div>

                                <div className="mt-3 grid grid-cols-1 gap-2.5 sm:grid-cols-12">
                                  <div className="sm:col-span-5">
                                    <label
                                      htmlFor={`op-sale-line-variant-${line.key}`}
                                      className="mb-1 block text-[11px] font-medium text-text-secondary"
                                    >
                                      Quy cách bán
                                    </label>
                                    <select
                                      id={`op-sale-line-variant-${line.key}`}
                                      value={line.variantId}
                                      onChange={(e) =>
                                        handleUpdateLine(index, {
                                          variantId: e.target.value,
                                          // A manual price belongs to the pack it was typed for.
                                          unitPriceOverride: "",
                                        })
                                      }
                                      className={cn(
                                        "h-9 w-full rounded-lg border bg-surface px-2 text-xs text-on-surface",
                                        missingPrice ? "border-danger-border" : "border-border-strong",
                                      )}
                                      data-testid={`op-sale-line-variant-${index}`}
                                    >
                                      {[null, ...(prod?.variants ?? [])].map((v) => {
                                        const price = prod ? packPriceAt(prod, v, locationId) : null;
                                        return (
                                          <option key={v?.variant_id ?? ""} value={v?.variant_id ?? ""}>
                                            {v ? v.variant_name : (prod?.base_unit ?? "Đơn vị gốc")} –{" "}
                                            {price === null ? "chưa có giá bán" : formatDecimalVnd(price)}
                                          </option>
                                        );
                                      })}
                                    </select>
                                    {missingPrice ? (
                                      <p className="mt-1 text-[11px] text-danger-text">
                                        Quy cách này chưa có giá bán.
                                      </p>
                                    ) : variant && variant.unit_conversion_factor > 1 ? (
                                      <p className="mt-1 text-[11px] text-text-secondary">
                                        {formatPackContent(
                                          variant.selling_unit,
                                          variant.unit_conversion_factor,
                                          prod?.base_unit,
                                        )}
                                      </p>
                                    ) : null}
                                  </div>

                                  <div className="sm:col-span-4">
                                    <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                                      Số lượng ({(variant?.selling_unit || prod?.base_unit || "đơn vị").toLowerCase()})
                                    </label>
                                    <div className="flex items-center gap-1">
                                      <Button
                                        type="button"
                                        variant="outline"
                                        size="icon"
                                        className="h-9 w-9 shrink-0"
                                        aria-label="Giảm số lượng"
                                        disabled={line.quantitySold <= 1}
                                        onClick={() =>
                                          handleUpdateLine(index, {
                                            quantitySold: Math.max(1, line.quantitySold - 1),
                                          })
                                        }
                                      >
                                        <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                                      </Button>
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
                                        className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2 text-center text-xs font-semibold text-on-surface tabular-nums"
                                        data-testid={`op-sale-line-qty-${index}`}
                                      />
                                      <Button
                                        type="button"
                                        variant="outline"
                                        size="icon"
                                        className="h-9 w-9 shrink-0"
                                        aria-label="Tăng số lượng"
                                        onClick={() =>
                                          handleUpdateLine(index, {
                                            quantitySold: line.quantitySold + 1,
                                          })
                                        }
                                      >
                                        <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                                      </Button>
                                    </div>
                                  </div>

                                  <div className="sm:col-span-3">
                                    <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                                      {canOverridePrice
                                        ? "Đơn giá sửa (tùy chọn)"
                                        : "Đơn giá bảng giá"}
                                    </label>
                                    <input
                                      type="number"
                                      min={0}
                                      step={500}
                                      disabled={!canOverridePrice}
                                      value={line.unitPriceOverride}
                                      onChange={(e) =>
                                        handleUpdateLine(index, {
                                          unitPriceOverride: e.target.value,
                                        })
                                      }
                                      placeholder={
                                        canOverridePrice
                                          ? "Theo bảng giá"
                                          : "Khóa theo quyền"
                                      }
                                      className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface tabular-nums disabled:cursor-not-allowed disabled:bg-neutral disabled:text-text-muted"
                                      data-testid={`op-sale-line-price-${index}`}
                                    />
                                  </div>
                                </div>

                                {/* Line discount + Live Server Quote Status */}
                                <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-border/70 pt-2.5 text-xs">
                                  <div className="flex flex-wrap items-center gap-1.5">
                                    <span className="text-[11px] text-text-muted">Giảm dòng:</span>
                                    <select
                                      value={line.lineDiscountType}
                                      onChange={(e) => {
                                        const nextType = e.target.value as DiscountType;
                                        handleUpdateLine(index, {
                                          lineDiscountType: nextType,
                                          lineDiscountValue:
                                            nextType === "NONE" ? "0" : line.lineDiscountValue,
                                        });
                                      }}
                                      aria-label="Loại chiết khấu dòng"
                                      className="h-7 rounded-md border border-border bg-surface px-2 text-[11px] text-on-surface"
                                      data-testid={`op-sale-line-disc-type-${index}`}
                                    >
                                      <option value="NONE">Không giảm</option>
                                      <option value="PERCENT">Theo %</option>
                                      <option value="FIXED_AMOUNT">Số tiền (₫)</option>
                                    </select>
                                    {line.lineDiscountType !== "NONE" ? (
                                      <input
                                        type="number"
                                        min={0}
                                        max={
                                          !canOverridePrice &&
                                          line.lineDiscountType === "PERCENT"
                                            ? 10
                                            : undefined
                                        }
                                        step={line.lineDiscountType === "PERCENT" ? 1 : 1000}
                                        value={line.lineDiscountValue}
                                        onChange={(e) =>
                                          handleUpdateLine(index, {
                                            lineDiscountValue: e.target.value,
                                          })
                                        }
                                        className="h-7 w-24 rounded-md border border-border bg-surface px-2 text-[11px] text-on-surface tabular-nums"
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
                                          : `Không đủ hàng (cần ${formatNumberVi(quoteLine.issued_base_qty)}, còn ${formatNumberVi(quoteLine.current_sellable_base_qty ?? 0)} ${quoteLine.base_stock_unit_snapshot})`}
                                      </Badge>
                                      <span className="text-[11px] text-text-secondary">
                                        {getPriceSourceLabel(quoteLine.price_source_snapshot)}:{" "}
                                        <strong>
                                          {formatDecimalVnd(quoteLine.unit_price_snapshot)}/
                                          {quoteLine.selling_unit_snapshot.toLowerCase()}
                                        </strong>
                                      </span>
                                      <span className="font-semibold text-on-surface">
                                        {formatDecimalVnd(quoteLine.line_net_revenue_amount)}
                                      </span>
                                    </div>
                                  ) : null}
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  </div>

                  {/* RIGHT COLUMN: Sticky Checkout, Customer, Manual Payment Honesty & Quote */}
                  <div className="min-w-0 space-y-4 lg:col-span-5">
                    <div className="space-y-3.5 rounded-xl border border-border bg-surface-subtle p-4 lg:sticky lg:top-4">
                      <h4 className="text-xs font-semibold tracking-wide text-text-secondary uppercase">
                        Khách hàng, thanh toán &amp; tổng kết đơn
                      </h4>

                      {!canOverridePrice ? (
                        <div className="flex items-start gap-2 rounded-lg border border-border bg-surface px-3 py-2 text-[11px] text-text-secondary">
                          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                          <span>
                            Tài khoản nhân viên áp dụng đúng bảng giá hiệu lực và tổng chiết khấu (từng dòng cộng toàn đơn) tối đa 10% giá trị hàng. Muốn giảm hơn thì nhờ quản lý lập đơn.
                          </span>
                        </div>
                      ) : null}

                      {/* Customer & Campaign */}
                      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                        <div>
                          <label
                            htmlFor="op-sale-customer-mode"
                            className="mb-1 block text-[11px] font-medium text-text-secondary"
                          >
                            Khách hàng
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
                            className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                            data-testid="op-sale-customer-mode"
                          >
                            <option value="ANONYMOUS">Khách lẻ tại quầy</option>
                            <option value="EXTERNAL_REF">Khách có mã tham chiếu</option>
                          </select>
                        </div>

                        <div>
                          <label
                            htmlFor="op-sale-campaign"
                            className="mb-1 block text-[11px] font-medium text-text-secondary"
                          >
                            Mã ưu đãi (tùy chọn)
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
                            placeholder="VD: UU-DAI-2026"
                            className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                            data-testid="op-sale-campaign-input"
                          />
                        </div>

                        {customerMode === "EXTERNAL_REF" ? (
                          <div>
                            <label
                              htmlFor="op-sale-customer-ref"
                              className="mb-1 block text-[11px] font-medium text-text-secondary"
                            >
                              Mã khách hàng *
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
                              className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                              data-testid="op-sale-customer-ref-input"
                            />
                          </div>
                        ) : null}
                        <CustomerNameField
                          id="op-sale-customer-name"
                          value={customerDisplayLabel}
                          onChange={(value) => {
                            setCustomerDisplayLabel(value);
                            setNameProblem(null);
                            createIdemRef.current = null;
                          }}
                          required={paymentStatus === "UNPAID_MANUAL"}
                          problem={nameProblem}
                        />
                      </div>

                      {/* Order Discount & Tax */}
                      <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                        <div>
                          <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                            Chiết khấu toàn đơn
                          </label>
                          <div className="flex gap-1.5">
                            <select
                              value={orderDiscountType}
                              onChange={(e) => {
                                const next = e.target.value as DiscountType;
                                setOrderDiscountType(next);
                                if (next === "NONE") setOrderDiscountValue("0");
                                createIdemRef.current = null;
                              }}
                              className="h-9 min-w-0 flex-1 rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface"
                              data-testid="op-sale-order-disc-type"
                            >
                              <option value="NONE">Không giảm</option>
                              <option value="PERCENT">Theo %</option>
                              <option value="FIXED_AMOUNT">Số tiền (₫)</option>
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
                                className="h-9 w-20 rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface tabular-nums"
                                data-testid="op-sale-order-disc-val"
                              />
                            ) : null}
                          </div>
                        </div>

                        <div>
                          <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                            Thuế GTGT
                          </label>
                          <div className="flex gap-1.5">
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
                              <option value="TAX_EXEMPT_OR_EXCLUDED">Không tách (0%)</option>
                              <option value="VAT_EXCLUSIVE">Cộng thuế GTGT</option>
                            </select>
                            {taxMode === "VAT_EXCLUSIVE" ? (
                              <select
                                value={taxRatePct}
                                onChange={(e) => {
                                  setTaxRatePct(e.target.value);
                                  createIdemRef.current = null;
                                }}
                                aria-label="Thuế suất GTGT"
                                className="h-9 w-16 shrink-0 rounded-lg border border-border-strong bg-surface px-1.5 text-xs text-on-surface tabular-nums"
                                data-testid="op-sale-tax-rate"
                              >
                                <option value="5">5%</option>
                                <option value="8">8%</option>
                                <option value="10">10%</option>
                              </select>
                            ) : null}
                          </div>
                        </div>
                      </div>

                      {/* Manual Payment Honesty Block */}
                      <div className="space-y-2.5 rounded-lg border border-border bg-surface p-3">
                        <div className="flex items-center justify-between gap-2">
                          <span className="text-[11px] font-semibold text-on-surface">
                            Ghi nhận thanh toán tại quầy
                          </span>
                          <Badge variant="neutral">Ghi nhận thủ công</Badge>
                        </div>

                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                          <select
                            aria-label="Phương thức thanh toán"
                            value={paymentMethod}
                            onChange={(e) => {
                              const next = e.target.value as ManualPaymentMethod;
                              setPaymentMethod(next);
                              if (next !== "CASH_MANUAL") setCashReceivedAmount("");
                              createIdemRef.current = null;
                            }}
                            className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface"
                            data-testid="op-sale-payment-method"
                          >
                            <option value="CASH_MANUAL">Tiền mặt tại quầy</option>
                            <option value="BANK_TRANSFER_MANUAL">
                              Chuyển khoản (ghi nhận thủ công)
                            </option>
                            <option value="CARD_POS_MANUAL">Thẻ quẹt tại quầy</option>
                            <option value="EWALLET_MANUAL">Ví điện tử (thủ công)</option>
                          </select>

                          <select
                            aria-label="Trạng thái thu tiền"
                            value={paymentStatus}
                            onChange={(e) => {
                              setPaymentStatus(e.target.value as ManualPaymentStatus);
                              setNameProblem(null);
                              createIdemRef.current = null;
                            }}
                            className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface"
                            data-testid="op-sale-payment-status"
                          >
                            <option value="PAID_MANUAL">Đã thu tiền (nhân viên ghi nhận)</option>
                            <option value="UNPAID_MANUAL">Chưa thu tiền</option>
                          </select>
                        </div>

                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                          {paymentMethod === "CASH_MANUAL" ? (
                            <input
                              type="number"
                              min={0}
                              step={1000}
                              value={cashReceivedAmount}
                              onChange={(e) => {
                                setCashReceivedAmount(e.target.value);
                                createIdemRef.current = null;
                              }}
                              placeholder="Tiền khách đưa (VND)"
                              className="h-8 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums"
                              data-testid="op-sale-cash-received"
                            />
                          ) : null}
                          <input
                            type="text"
                            maxLength={120}
                            value={manualPaymentRef}
                            onChange={(e) => {
                              setManualPaymentRef(e.target.value);
                              createIdemRef.current = null;
                            }}
                            placeholder="Mã biên lai / tham chiếu (tùy chọn)"
                            className="h-8 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                          />
                        </div>

                        <p className="text-[11px] leading-snug text-text-muted">
                          Lưu ý: chọn &ldquo;Đã thu tiền&rdquo; chỉ là xác nhận thủ công của thu ngân, không phải chứng từ xác thực tự động từ ngân hàng.
                        </p>
                      </div>

                      <input
                        type="text"
                        maxLength={500}
                        value={orderNote}
                        onChange={(e) => {
                          setOrderNote(e.target.value);
                          createIdemRef.current = null;
                        }}
                        placeholder="Ghi chú đơn bán (tùy chọn)..."
                        className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                        data-testid="op-sale-note-input"
                      />

                      {/* Server Quote Breakdown */}
                      <div className="space-y-2 rounded-xl border border-navy-800 bg-navy-900 p-4 text-white">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-medium text-on-navy-muted">
                            Báo giá tính từ hệ thống
                          </span>
                          <button
                            type="button"
                            disabled={quoteBusy || submitBusy !== null || lines.length === 0}
                            onClick={() => void runServerQuote()}
                            className="inline-flex items-center gap-1 text-[11px] text-sky-300 hover:underline disabled:opacity-50"
                          >
                            <Calculator className="h-3 w-3" aria-hidden="true" />
                            <span>{quoteBusy ? "Đang tính..." : "Tính lại"}</span>
                          </button>
                        </div>

                        {quoteError ? (
                          <p
                            className="rounded-lg bg-danger-bg/90 px-2.5 py-2 text-xs text-danger-text"
                            data-testid="op-sale-quote-error"
                          >
                            {quoteError}
                          </p>
                        ) : quote ? (
                          <div className="space-y-1 text-xs tabular-nums" data-testid="op-sale-quote-summary">
                            <div className="flex justify-between text-on-navy-muted">
                              <span>Tiền hàng ({formatNumberVi(quote.total_items_count)} mặt hàng):</span>
                              <span>{formatDecimalVnd(quote.subtotal_amount)}</span>
                            </div>
                            <div className="flex justify-between text-on-navy-muted">
                              <span>Chiết khấu:</span>
                              <span>-{formatDecimalVnd(quote.total_discount_amount)}</span>
                            </div>
                            <div className="flex justify-between text-on-navy-muted">
                              <span>Doanh thu thuần:</span>
                              <span>{formatDecimalVnd(quote.net_revenue_amount)}</span>
                            </div>
                            <div className="flex justify-between text-on-navy-muted">
                              <span>Thuế GTGT:</span>
                              <span>{formatDecimalVnd(quote.tax_amount)}</span>
                            </div>
                            <div className="mt-1.5 flex items-baseline justify-between border-t border-white/15 pt-2">
                              <span className="text-xs font-semibold">Tổng khách thanh toán</span>
                              <span
                                className="text-lg font-bold"
                                data-testid="op-sale-quote-grand"
                              >
                                {formatDecimalVnd(quote.grand_total_amount)}
                              </span>
                            </div>
                            {quote.change_due_amount !== null ? (
                              <div className="flex justify-between text-sky-300">
                                <span>Tiền thừa trả khách:</span>
                                <span className="font-semibold">
                                  {formatDecimalVnd(quote.change_due_amount)}
                                </span>
                              </div>
                            ) : null}
                          </div>
                        ) : (
                          <p className="text-xs text-on-navy-muted">
                            Thêm sản phẩm vào giỏ để hệ thống tính báo giá và kiểm tra tồn kho.
                          </p>
                        )}
                      </div>
                    </div>
                  </div>

                  {/* Always on screen while the form is, whatever its length */}
                  <div
                    className="sticky bottom-0 z-10 -mx-1 flex flex-wrap items-center justify-between gap-x-4 gap-y-2 rounded-t-xl border border-border bg-surface/95 px-3 py-2.5 shadow-lg backdrop-blur lg:col-span-12"
                    data-testid="op-sale-action-bar"
                  >
                    <p className="text-xs text-text-secondary">
                      Tổng thanh toán{" "}
                      <strong className="text-base font-bold text-on-surface tabular-nums">
                        {quoteIsCurrent ? formatDecimalVnd(quote.grand_total_amount) : "—"}
                      </strong>
                    </p>
                    <div className="flex w-full flex-wrap gap-2 *:grow sm:w-auto">
                      <Button
                        type="button"
                        variant="outline"
                        size="md"
                        disabled={submitBusy !== null || !quoteIsCurrent}
                        onClick={() => void handleSave("draft")}
                        data-testid="op-sale-save-draft-btn"
                      >
                        <FilePlus2 className="hidden h-4 w-4 sm:block" aria-hidden="true" />
                        <span>
                          {submitBusy === "draft"
                            ? "Đang lưu..."
                            : editingSaleId
                              ? "Lưu lại nháp"
                              : "Lưu nháp"}
                        </span>
                      </Button>

                      <Button
                        type="button"
                        variant="primary"
                        size="md"
                        disabled={
                          submitBusy !== null || !quoteIsCurrent || !quote.all_stock_sufficient
                        }
                        onClick={() => void handleSave("confirm_now")}
                        data-testid="op-sale-confirm-now-btn"
                      >
                        <CheckCircle2 className="hidden h-4 w-4 sm:block" aria-hidden="true" />
                        <span>
                          {submitBusy === "confirm_now"
                            ? "Đang kiểm tra..."
                            : "Xác nhận & xuất kho"}
                        </span>
                      </Button>
                    </div>
                  </div>
                </div>
              )}
            </CardContent>
          ) : null}
        </Card>
      ) : workspace && !canOperate ? (
        <div className="rounded-xl border border-border bg-neutral px-4 py-3 text-xs text-text-secondary">
          Tài khoản hiện tại chỉ có quyền tra cứu, chưa được cấp quyền lập hoặc chốt đơn bán tại quầy.
        </div>
      ) : null}

      {/* Operational Sales Orders List */}
      <Card className="min-w-0 overflow-hidden">
        <CardHeader className="min-w-0 space-y-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <CardTitle>Đơn bán tại quầy gần đây</CardTitle>
              <p className="mt-0.5 text-xs text-text-secondary">
                Theo dõi đơn nháp chờ chốt, đơn đã xuất kho, trạng thái thu tiền thủ công và đồng bộ báo cáo.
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
            className="grid min-w-0 grid-cols-1 gap-2.5 rounded-xl border border-border bg-neutral/80 p-3.5 @md:grid-cols-2 @4xl:grid-cols-12"
          >
            <div className="min-w-0 @4xl:col-span-3">
              <label className="mb-1 block text-xs font-medium text-text-secondary">
                Tìm số hóa đơn / khách / SP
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
                  placeholder="VD: HDB-..., SP0001..."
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
                aria-label="Lọc trạng thái đơn bán tại quầy"
                className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface"
                data-testid="op-sales-status-filter"
              >
                <option value="">Tất cả trạng thái</option>
                <option value="DRAFT">Đơn nháp</option>
                <option value="CONFIRMED">Đã xác nhận &amp; xuất kho</option>
                <option value="CANCELLED">Đã hủy</option>
              </select>
            </div>

            <div className="min-w-0 @4xl:col-span-2">
              <label className="mb-1 block text-xs font-medium text-text-secondary">
                Thu tiền
              </label>
              <select
                value={filterPaymentStatus}
                onChange={(e) => setFilterPaymentStatus(e.target.value)}
                aria-label="Lọc trạng thái thu tiền"
                className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface"
                data-testid="op-sales-payment-filter"
              >
                <option value="">Tất cả</option>
                <option value="PAID_MANUAL">Đã thu (thủ công)</option>
                <option value="UNPAID_MANUAL">Chưa thu đủ tiền</option>
                <option value="OWED">Khách còn nợ</option>
              </select>
            </div>

            <div className="min-w-0 @4xl:col-span-2">
              <label className="mb-1 block text-xs font-medium text-text-secondary">
                Chi nhánh
              </label>
              <select
                value={filterLocationId}
                onChange={(e) => setFilterLocationId(e.target.value)}
                aria-label="Lọc theo chi nhánh"
                className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface"
                data-testid="op-sales-store-filter"
              >
                <option value="">Tất cả chi nhánh</option>
                {(workspace?.stores ?? []).map((st) => (
                  <option key={st.location_id} value={st.location_id}>
                    {st.location_name}
                  </option>
                ))}
              </select>
            </div>

            <div className="min-w-0 @4xl:col-span-3">
              <label className="mb-1 block text-xs font-medium text-text-secondary">
                Khoảng ngày
              </label>
              <div className="grid grid-cols-2 gap-1.5">
                <input
                  type="date"
                  aria-label="Từ ngày"
                  value={filterDateFrom}
                  onChange={(e) => setFilterDateFrom(e.target.value)}
                  className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-1.5 text-xs text-on-surface tabular-nums"
                />
                <input
                  type="date"
                  aria-label="Đến ngày"
                  value={filterDateTo}
                  onChange={(e) => setFilterDateTo(e.target.value)}
                  className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-1.5 text-xs text-on-surface tabular-nums"
                />
              </div>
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
                <span>Lọc đơn</span>
              </Button>
            </div>
          </form>
        </CardHeader>

        <CardContent className="min-w-0">
          {listStatus === "loading" ? (
            <div className="space-y-3" aria-label="Đang tải đơn bán tại quầy">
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
                  <p className="font-semibold">Không thể tải đơn bán tại quầy</p>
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
            <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-neutral px-6 py-10 text-center">
              <ShoppingCart
                className="h-9 w-9 text-text-muted"
                strokeWidth={1.5}
                aria-hidden="true"
              />
              <h3 className="mt-2.5 text-sm font-semibold text-on-surface">
                Chưa có đơn bán tại quầy khớp bộ lọc
              </h3>
              <p className="mt-1 max-w-md text-xs text-text-secondary">
                {canOperate
                  ? "Sử dụng biểu mẫu phía trên để tạo đơn nháp hoặc chốt đơn xuất kho ngay."
                  : "Khi thu ngân hoặc quản lý tạo đơn bán mới, danh sách chứng từ sẽ hiển thị tại đây."}
              </p>
            </div>
          ) : listData ? (
            <div className="space-y-4">
              {listData.total_outstanding_amount !== "0" ? (
                <p className="text-xs text-text-secondary" data-testid="op-sales-owed-total">
                  Khách còn nợ trong danh sách này:{" "}
                  <strong className="text-sm text-warning-text tabular-nums">
                    {formatDecimalVnd(listData.total_outstanding_amount)}
                  </strong>
                </p>
              ) : null}
              {/* Desktop Table */}
              <div className="hidden overflow-x-auto rounded-xl border border-border @2xl:block">
                <table
                  className="w-full border-collapse text-left text-xs"
                  data-testid="op-sales-table"
                >
                  <thead className="bg-neutral font-semibold text-text-secondary">
                    <tr className="border-b border-border">
                      <th className="px-3.5 py-3">Số chứng từ</th>
                      <th className="px-3 py-3">Chi nhánh &amp; khách</th>
                      <th className="px-3 py-3">Trạng thái</th>
                      <th className="px-3 py-3 text-right">Số mặt hàng</th>
                      <th className="px-3 py-3 text-right">Doanh thu thuần</th>
                      <th className="px-3 py-3 text-right">Tổng đơn</th>
                      <th className="px-3.5 py-3 text-right">Thao tác</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-surface">
                    {listData.items.map((item) => {
                      const stMeta = getOperationalSaleStatusMeta(item.status);
                      const payMeta = getSaleCollectionMeta(item);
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
                            {formatNumberVi(item.total_items_count)} mặt hàng
                          </td>
                          <td className="px-3 py-3 text-right font-medium text-on-surface tabular-nums whitespace-nowrap">
                            {formatDecimalVnd(item.net_revenue_amount, item.currency)}
                          </td>
                          <td className="px-3 py-3 text-right font-bold text-on-surface tabular-nums whitespace-nowrap">
                            {formatDecimalVnd(item.grand_total_amount, item.currency)}
                            {item.outstanding_amount !== "0" ? (
                              <p className="text-[11px] font-medium text-warning-text">
                                Còn nợ {formatDecimalVnd(item.outstanding_amount)}
                              </p>
                            ) : null}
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

              {/* Mobile Cards */}
              <div className="space-y-3 @2xl:hidden">
                {listData.items.map((item) => {
                  const stMeta = getOperationalSaleStatusMeta(item.status);
                  const payMeta = getSaleCollectionMeta(item);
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
                      <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                        <Badge variant={payMeta.variant}>{payMeta.label}</Badge>
                        <span className="text-text-secondary">
                          {item.customer_display_label} ·{" "}
                          {formatNumberVi(item.total_items_count)} mặt hàng
                        </span>
                      </div>
                      <div className="mt-3 flex items-center justify-between gap-2 border-t border-border pt-2.5">
                        <div>
                          <p className="text-[11px] text-text-muted">Tổng thanh toán</p>
                          <p className="text-sm font-bold text-on-surface tabular-nums">
                            {formatDecimalVnd(item.grand_total_amount, item.currency)}
                          </p>
                          {item.outstanding_amount !== "0" ? (
                            <p className="text-[11px] font-medium text-warning-text tabular-nums">
                              Còn nợ {formatDecimalVnd(item.outstanding_amount)}
                            </p>
                          ) : null}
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
                      <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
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
                          page: Math.min(listData.total_pages, (prev.page ?? 1) + 1),
                        }))
                      }
                    >
                      <span>Sau</span>
                      <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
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
