"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Banknote,
  Building2,
  Check,
  CheckCircle2,
  Clock,
  CreditCard,
  Info,
  Loader2,
  Minus,
  PackagePlus,
  Plus,
  Scale,
  Search,
  Trash2,
  Truck,
  Wallet,
  X,
} from "lucide-react";
import { suggestReasonableSellingPrice } from "@/components/purchasing/purchasing-helpers";
import { Button } from "@/components/ui/button";
import { useDialogA11y } from "@/lib/a11y/use-dialog-a11y";
import {
  ApiClientError,
  createQuickReceipt,
  fetchPurchasingCashflowSummary,
} from "@/lib/api/client";
import {
  formatCurrencyVnd,
  formatNumberVi,
  formatPercentVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn, createClientActionKey } from "@/lib/utils";
import type {
  CashflowPeriodPreset,
  DisbursementPaymentMethod,
  PurchasingCashflowSummaryResponse,
  PurchasingLocationOption,
  PurchasingProductOption,
  QuickReceiptResponse,
  SettlementMode,
  SupplierItem,
} from "@/types/purchasing";

export interface QuickReceiptPrefill {
  fromDecision?: boolean;
  locationId?: string | null;
  productId?: string | null;
  qty?: number | null;
  supplierId?: string | null;
  unitCostVnd?: number | null;
  centralQty?: number | null;
  centralLocationId?: string | null;
  branchQty?: number | null;
  dailyRate?: number | null;
  transferFirstQty?: number | null;
}

interface DraftLine {
  product: PurchasingProductOption;
  quantity: string;
  unitCostVnd: string;
  newSellingPriceVnd: string;
  confirmAboveSelling: boolean;
}

interface QuickReceiptModalProps {
  locations: readonly PurchasingLocationOption[];
  suppliers: readonly SupplierItem[];
  products: readonly PurchasingProductOption[];
  canEditSellingPrice: boolean;
  prefill?: QuickReceiptPrefill | null;
  initialCashflow?: PurchasingCashflowSummaryResponse | null;
  cashflowPeriodPreset?: Exclude<CashflowPeriodPreset, "all">;
  cashflowStartDate?: string;
  cashflowEndDate?: string;
  onClose: () => void;
  onSuccess: (res: QuickReceiptResponse, messageVi: string) => Promise<void> | void;
}

function normalizeSearchText(raw: string): string {
  return raw
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "d")
    .toLowerCase()
    .trim();
}

function resolveDefaultUnitCost(
  product: PurchasingProductOption,
  overrideCostVnd?: number | null,
): string {
  if (overrideCostVnd && Number.isFinite(overrideCostVnd) && overrideCostVnd > 0) {
    return String(Math.round(overrideCostVnd));
  }
  const raw = product.preferred_contract_unit_cost || product.reference_cost_price;
  if (!raw) return "";
  const num = Number(raw);
  if (!Number.isFinite(num) || num <= 0) return "";
  return String(Math.round(num));
}

function findMatchingProduct(
  products: readonly PurchasingProductOption[],
  productId: string | null | undefined,
): PurchasingProductOption | undefined {
  if (!productId) return undefined;
  const target = productId.trim();
  if (!target) return undefined;
  return products.find(
    (p) =>
      p.product_id === target ||
      p.external_product_id === target ||
      (p.product_code && p.product_code.toLowerCase() === target.toLowerCase()),
  );
}

function resolveDefaultSupplierId(
  activeSuppliers: readonly SupplierItem[],
  explicitSupplierId: string | null | undefined,
  product?: PurchasingProductOption,
): string {
  if (
    explicitSupplierId &&
    activeSuppliers.some((s) => s.supplier_id === explicitSupplierId)
  ) {
    return explicitSupplierId;
  }
  if (
    product?.preferred_supplier_id &&
    activeSuppliers.some((s) => s.supplier_id === product.preferred_supplier_id)
  ) {
    return product.preferred_supplier_id;
  }
  return activeSuppliers[0]?.supplier_id ?? "";
}

function formatCoverDays(units: number, dailyRate: number | null | undefined): string | null {
  if (!dailyRate || !Number.isFinite(dailyRate) || dailyRate <= 0) return null;
  const days = units / dailyRate;
  if (days > 180) return "trên 180 ngày";
  return `~${new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 }).format(days)} ngày`;
}

export function QuickReceiptModal({
  locations,
  suppliers,
  products,
  canEditSellingPrice,
  prefill,
  initialCashflow = null,
  cashflowPeriodPreset = "30d",
  cashflowStartDate = "",
  cashflowEndDate = "",
  onClose,
  onSuccess,
}: QuickReceiptModalProps) {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  useDialogA11y(true, onClose, dialogRef);
  const actionKeyRef = useRef<string>(createClientActionKey("qgrn"));

  const activeSuppliers = useMemo(
    () => suppliers.filter((s) => s.status === "ACTIVE"),
    [suppliers],
  );

  const initialLocId = useMemo(() => {
    if (prefill?.locationId && locations.some((l) => l.location_id === prefill.locationId)) {
      return prefill.locationId;
    }
    return locations[0]?.location_id ?? "";
  }, [locations, prefill?.locationId]);

  const initialProduct = useMemo(
    () => findMatchingProduct(products, prefill?.productId),
    [prefill?.productId, products],
  );

  const [locationId, setLocationId] = useState(initialLocId);

  const [lines, setLines] = useState<DraftLine[]>(() => {
    if (!initialProduct) return [];
    const qty = prefill?.qty && prefill.qty > 0 ? Math.trunc(prefill.qty) : 10;
    return [
      {
        product: initialProduct,
        quantity: String(qty),
        unitCostVnd: resolveDefaultUnitCost(initialProduct, prefill?.unitCostVnd),
        newSellingPriceVnd: "",
        confirmAboveSelling: false,
      },
    ];
  });

  const [supplierId, setSupplierId] = useState<string>(() =>
    resolveDefaultSupplierId(activeSuppliers, prefill?.supplierId, initialProduct),
  );
  const [productQuery, setProductQuery] = useState("");
  const [showDropdown, setShowDropdown] = useState(false);

  const [settlementMode, setSettlementMode] = useState<SettlementMode>("PAY_FULL");
  const [paymentMethod, setPaymentMethod] = useState<DisbursementPaymentMethod>("BANK_TRANSFER");
  const [upfrontPaidVnd, setUpfrontPaidVnd] = useState("");
  const [paymentDueDate, setPaymentDueDate] = useState("");
  const [deliveryRef, setDeliveryRef] = useState("");
  const [note, setNote] = useState(() => {
    if (!prefill?.fromDecision) return "";
    const locName = locations.find((l) => l.location_id === initialLocId)?.location_name;
    return locName
      ? `Nhập bổ sung hàng theo Hỗ trợ quyết định cho ${locName}`
      : "Nhập bổ sung hàng theo Hỗ trợ quyết định";
  });

  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  // Live cashflow snapshot for Before -> After comparison (falls back to initialCashflow, refreshes if missing)
  const [liveCashflow, setLiveCashflow] = useState<PurchasingCashflowSummaryResponse | null>(
    initialCashflow,
  );
  const [cashflowFetching, setCashflowFetching] = useState(!initialCashflow);

  useEffect(() => {
    if (initialCashflow) {
      setLiveCashflow(initialCashflow);
      setCashflowFetching(false);
    }
  }, [initialCashflow]);

  useEffect(() => {
    if (initialCashflow) return;
    const controller = new AbortController();
    let active = true;
    setCashflowFetching(true);
    fetchPurchasingCashflowSummary(
      cashflowPeriodPreset === "custom" && cashflowStartDate && cashflowEndDate
        ? {
            preset: "custom",
            startDate: cashflowStartDate,
            endDate: cashflowEndDate,
            bypassCache: true,
          }
        : {
            preset: cashflowPeriodPreset === "custom" ? "30d" : cashflowPeriodPreset,
            bypassCache: true,
          },
      controller.signal,
    )
      .then((res) => {
        if (active) {
          setLiveCashflow(res);
          setCashflowFetching(false);
        }
      })
      .catch(() => {
        if (active) setCashflowFetching(false);
      });
    return () => {
      active = false;
      controller.abort();
    };
  }, [cashflowEndDate, cashflowPeriodPreset, cashflowStartDate, initialCashflow]);

  // Synchronize prefill cleanly if products/suppliers/prefill arrive or change after mount (zero empty-modal race condition!)
  const prefillSignature = prefill
    ? `${prefill.productId ?? ""}|${prefill.locationId ?? ""}|${prefill.qty ?? ""}|${prefill.supplierId ?? ""}|${prefill.unitCostVnd ?? ""}|${prefill.fromDecision ? "1" : "0"}`
    : "";
  const appliedPrefillRef = useRef<string>(
    initialProduct ? prefillSignature : "",
  );

  useEffect(() => {
    if (!prefill) return;
    if (prefill.locationId && locations.some((l) => l.location_id === prefill.locationId) && !locationId) {
      setLocationId(prefill.locationId);
    }
    const matched = findMatchingProduct(products, prefill.productId);
    if (matched && appliedPrefillRef.current !== prefillSignature) {
      appliedPrefillRef.current = prefillSignature;
      const qty = prefill.qty && prefill.qty > 0 ? Math.trunc(prefill.qty) : 10;
      setLines([
        {
          product: matched,
          quantity: String(qty),
          unitCostVnd: resolveDefaultUnitCost(matched, prefill.unitCostVnd),
          newSellingPriceVnd: "",
          confirmAboveSelling: false,
        },
      ]);
      const nextSup = resolveDefaultSupplierId(activeSuppliers, prefill.supplierId, matched);
      if (nextSup) setSupplierId(nextSup);
      if (prefill.locationId && locations.some((l) => l.location_id === prefill.locationId)) {
        setLocationId(prefill.locationId);
        if (prefill.fromDecision && !note.trim()) {
          const locName = locations.find((l) => l.location_id === prefill.locationId)?.location_name;
          setNote(
            locName
              ? `Nhập bổ sung hàng theo Hỗ trợ quyết định cho ${locName}`
              : "Nhập bổ sung hàng theo Hỗ trợ quyết định",
          );
        }
      }
    } else if (!supplierId && activeSuppliers.length > 0) {
      setSupplierId(resolveDefaultSupplierId(activeSuppliers, prefill.supplierId, matched));
    }
  }, [activeSuppliers, locationId, locations, note, prefill, prefillSignature, products, supplierId]);

  const addedIds = useMemo(
    () => new Set(lines.map((l) => l.product.product_id)),
    [lines],
  );

  const matchedProducts = useMemo(() => {
    const q = normalizeSearchText(productQuery);
    const pool = products.filter((p) => !addedIds.has(p.product_id));
    if (!q) return pool.slice(0, 10);
    const tokens = q.split(/\s+/).filter(Boolean);
    const out: PurchasingProductOption[] = [];
    for (const p of pool) {
      const hay = normalizeSearchText(
        `${p.product_code ?? ""} ${p.external_product_id} ${p.product_name} ${p.category}`,
      );
      if (tokens.every((t) => hay.includes(t))) {
        out.push(p);
        if (out.length >= 12) break;
      }
    }
    return out;
  }, [addedIds, productQuery, products]);

  const totals = useMemo(() => {
    let totalUnits = 0;
    let totalAmount = 0;
    let hasInvalidCost = false;
    let hasUnconfirmedAboveSell = false;
    for (const line of lines) {
      const qty = Math.max(0, Math.trunc(Number(line.quantity || "0")));
      const cost = Number(line.unitCostVnd || "0");
      const sell = Number(
        line.newSellingPriceVnd.trim() || line.product.selling_price || "0",
      );
      totalUnits += qty;
      if (Number.isFinite(cost) && cost > 0 && qty > 0) {
        totalAmount += Math.round(cost * qty);
      } else {
        hasInvalidCost = true;
      }
      if (sell > 0 && cost >= sell && !line.confirmAboveSelling) {
        hasUnconfirmedAboveSell = true;
      }
    }
    const upfrontNum =
      settlementMode === "PAY_FULL"
        ? totalAmount
        : settlementMode === "PAY_PARTIAL"
          ? Math.max(0, Math.round(Number(upfrontPaidVnd || "0")))
          : 0;
    const remainingDebt = Math.max(0, totalAmount - upfrontNum);
    return {
      totalUnits,
      totalAmount,
      upfrontNum,
      remainingDebt,
      hasInvalidCost,
      hasUnconfirmedAboveSell,
    };
  }, [lines, settlementMode, upfrontPaidVnd]);

  const selectedLocation = useMemo(
    () => locations.find((l) => l.location_id === locationId) ?? null,
    [locationId, locations],
  );

  // Live financial & stock before -> after projection
  const impact = useMemo(() => {
    const salesInBefore = Math.round(Number(liveCashflow?.sales_cash_in_vnd || "0"));
    const cashOutBefore = Math.round(Number(liveCashflow?.purchase_cash_out_vnd || "0"));
    const netBefore = Math.round(Number(liveCashflow?.net_operating_cashflow_vnd || "0"));
    const deductNow = totals.upfrontNum;
    const cashOutAfter = cashOutBefore + deductNow;
    const netAfter = netBefore - deductNow;

    const primaryLine = lines[0] ?? null;
    const primaryQty = primaryLine ? Math.max(0, Math.trunc(Number(primaryLine.quantity || "0"))) : 0;
    const branchBefore =
      prefill?.branchQty !== null && prefill?.branchQty !== undefined ? prefill.branchQty : null;
    const branchAfter = branchBefore !== null ? branchBefore + primaryQty : null;
    const coverAfter =
      branchAfter !== null ? formatCoverDays(branchAfter, prefill?.dailyRate) : null;

    return {
      salesInBefore,
      cashOutBefore,
      netBefore,
      deductNow,
      cashOutAfter,
      netAfter,
      primaryLine,
      primaryQty,
      branchBefore,
      branchAfter,
      coverAfter,
    };
  }, [lines, liveCashflow, prefill?.branchQty, prefill?.dailyRate, totals.upfrontNum]);

  // 1-tap quick quantity chips when arriving from /decisions
  const quickQtyChips = useMemo(() => {
    if (!prefill?.fromDecision || lines.length === 0) return [];
    const baseBranch = Math.max(0, prefill.branchQty ?? 0);
    const rate = prefill.dailyRate && prefill.dailyRate > 0 ? prefill.dailyRate : null;
    const recommended = Math.max(1, Math.trunc(prefill.qty ?? 10));
    const chips: { label: string; qty: number }[] = [
      { label: `Theo đề xuất (${formatNumberVi(recommended)})`, qty: recommended },
    ];
    if (rate) {
      for (const days of [7, 14, 30]) {
        const target = Math.max(1, Math.ceil(rate * days) - baseBranch);
        chips.push({ label: `Đủ bán ${days} ngày (${formatNumberVi(target)})`, qty: target });
      }
    }
    return chips;
  }, [lines.length, prefill]);

  const transferAlternativeHref = useMemo(() => {
    if (!prefill?.fromDecision || !prefill.centralQty || prefill.centralQty <= 0 || !lines[0]) {
      return null;
    }
    const qty = Math.max(
      1,
      Math.min(
        prefill.centralQty,
        prefill.transferFirstQty || prefill.qty || Number(lines[0].quantity) || 10,
      ),
    );
    const sp = new URLSearchParams({
      tab: "transfers",
      fromDecision: "1",
      productId: lines[0].product.external_product_id,
      qty: String(qty),
      centralQty: String(prefill.centralQty),
    });
    if (prefill.centralLocationId) sp.set("sourceId", prefill.centralLocationId);
    if (locationId) sp.set("destinationId", locationId);
    if (prefill.branchQty !== null && prefill.branchQty !== undefined) {
      sp.set("branchQty", String(prefill.branchQty));
    }
    if (prefill.dailyRate) sp.set("dailyRate", String(prefill.dailyRate));
    return `/inventory?${sp.toString()}`;
  }, [lines, locationId, prefill]);

  function handleAddProduct(product: PurchasingProductOption) {
    setLines((prev) => [
      ...prev,
      {
        product,
        quantity: "10",
        unitCostVnd: resolveDefaultUnitCost(product),
        newSellingPriceVnd: "",
        confirmAboveSelling: false,
      },
    ]);
    if (!supplierId) {
      setSupplierId(resolveDefaultSupplierId(activeSuppliers, null, product));
    }
    setProductQuery("");
    setShowDropdown(false);
    setErrorMessage(null);
  }

  function updateLine(index: number, patch: Partial<DraftLine>) {
    setLines((prev) =>
      prev.map((item, i) => (i === index ? { ...item, ...patch } : item)),
    );
    setErrorMessage(null);
  }

  function stepLineQty(index: number, delta: number) {
    setLines((prev) =>
      prev.map((item, i) => {
        if (i !== index) return item;
        const current = Math.max(0, Math.trunc(Number(item.quantity || "0")));
        return { ...item, quantity: String(Math.max(1, current + delta)) };
      }),
    );
    setErrorMessage(null);
  }

  function removeLine(index: number) {
    setLines((prev) => prev.filter((_, i) => i !== index));
    setErrorMessage(null);
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (submitting) return;
    if (!locationId) {
      setErrorMessage("Vui lòng chọn kho hoặc cơ sở nhận hàng.");
      return;
    }
    if (lines.length === 0) {
      setErrorMessage("Vui lòng chọn ít nhất 1 sản phẩm cần nhập hàng.");
      return;
    }
    if (totals.hasInvalidCost) {
      setErrorMessage("Số lượng phải từ 1 trở lên và đơn giá nhập phải lớn hơn 0 ₫.");
      return;
    }
    if (totals.hasUnconfirmedAboveSell) {
      setErrorMessage(
        "Có mặt hàng đang có giá nhập cao hơn hoặc bằng giá bán hiện tại. Vui lòng tăng giá bán mới hoặc tích xác nhận chủ đích.",
      );
      return;
    }
    if (settlementMode === "PAY_PARTIAL") {
      const paid = Math.round(Number(upfrontPaidVnd || "0"));
      if (!Number.isFinite(paid) || paid <= 0) {
        setErrorMessage("Vui lòng nhập số tiền trả trước lớn hơn 0 ₫.");
        return;
      }
      if (paid >= totals.totalAmount) {
        setErrorMessage(
          "Số tiền trả trước phải nhỏ hơn tổng tiền hàng. Hãy chọn 'Trả đủ ngay' nếu thanh toán 100%.",
        );
        return;
      }
    }

    setSubmitting(true);
    setErrorMessage(null);
    try {
      const res = await createQuickReceipt({
        destination_location_id: locationId,
        supplier_id: supplierId || null,
        settlement_mode: settlementMode,
        payment_method: paymentMethod,
        upfront_paid_vnd:
          settlementMode === "PAY_PARTIAL" ? upfrontPaidVnd.trim() : null,
        payment_due_date:
          settlementMode !== "PAY_FULL" && paymentDueDate ? paymentDueDate : null,
        supplier_delivery_ref: deliveryRef.trim() || null,
        note: note.trim() || null,
        idempotency_key: actionKeyRef.current,
        lines: lines.map((l) => ({
          product_id: l.product.product_id,
          quantity: Math.trunc(Number(l.quantity)),
          unit_cost_vnd: l.unitCostVnd.trim(),
          new_selling_price_vnd:
            canEditSellingPrice && l.newSellingPriceVnd.trim()
              ? l.newSellingPriceVnd.trim()
              : null,
          confirm_cost_above_selling_price: l.confirmAboveSelling,
        })),
      });

      const unitLabel =
        lines.length === 1 ? lines[0].product.base_unit : "đơn vị";
      const locLabel = selectedLocation?.location_name || res.receipt.destination_location_name;
      const netAfterStr = liveCashflow
        ? ` (Dòng tiền ròng mới: ${impact.netAfter > 0 ? "+" : impact.netAfter < 0 ? "−" : ""}${formatCurrencyVnd(Math.abs(impact.netAfter))})`
        : "";
      const paidMsg =
        settlementMode === "PAY_FULL"
          ? `Đã trừ ${formatCurrencyVnd(totals.totalAmount)} chi nhập hàng${res.disbursement ? ` (${res.disbursement.disbursement_code})` : ""}${netAfterStr}.`
          : settlementMode === "PAY_PARTIAL"
            ? `Đã trừ trước ${formatCurrencyVnd(totals.upfrontNum)}${res.disbursement ? ` (${res.disbursement.disbursement_code})` : ""}, ghi công nợ NCC ${formatCurrencyVnd(totals.remainingDebt)}${netAfterStr}.`
            : `Đã ghi công nợ phải trả NCC ${formatCurrencyVnd(totals.totalAmount)} (chi ngay 0 ₫).`;

      await onSuccess(
        res,
        `Đã duyệt phiếu nhập ${res.receipt.receipt_code}: +${formatNumberVi(res.receipt.total_accepted_base_qty)} ${unitLabel} vào ${locLabel} · ${paidMsg}`,
      );
      onClose();
    } catch (err) {
      actionKeyRef.current = createClientActionKey("qgrn");
      setErrorMessage(
        err instanceof ApiClientError
          ? formatUserFacingError(err.message)
          : "Không thể lưu phiếu nhập hàng lúc này. Vui lòng thử lại.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-3 backdrop-blur-[2px] sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="quick-receipt-modal-title"
      data-testid="quick-receipt-modal"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget && !submitting) onClose();
      }}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        className="flex max-h-[94vh] w-full max-w-5xl flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-2xl focus:outline-none"
      >
        {/* Header */}
        <div className="flex items-start justify-between gap-4 border-b border-border bg-navy-900 px-5 py-4 text-on-navy">
          <div className="flex items-center gap-3">
            <span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-white/10">
              <PackagePlus className="h-5 w-5 text-white" aria-hidden="true" />
            </span>
            <div>
              <h2 id="quick-receipt-modal-title" className="text-base font-bold text-white sm:text-lg">
                {prefill?.fromDecision
                  ? "Phiếu nhập hàng điền sẵn từ Hỗ trợ quyết định"
                  : "Nhập hàng & Ghi phiếu chi nhanh 1 bước"}
              </h2>
              <p className="mt-0.5 text-xs text-on-navy-muted">
                Tự do chỉnh sửa mọi thông số trước khi duyệt — ấn Duyệt sẽ cộng tồn kho, cập nhật giá vốn bình quân và trừ tiền chi ngay lập tức.
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            aria-label="Đóng hộp thoại nhập hàng nhanh"
            className="cursor-pointer rounded-lg p-1.5 text-on-navy-muted hover:bg-white/10 hover:text-white"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        {/* Body */}
        <form id="quick-receipt-form" onSubmit={handleSubmit} className="flex-1 space-y-5 overflow-y-auto px-5 py-4">
          {/* A. Decision Context Box & Quick Qty Chips */}
          {prefill?.fromDecision ? (
            <div
              data-testid="qr-decision-context-box"
              className="space-y-3 rounded-xl border border-primary/25 bg-primary-soft/45 p-3.5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2 text-xs font-bold text-primary">
                  <Info className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>Căn cứ đề xuất từ Hỗ trợ quyết định</span>
                </div>
                {lines[0] ? (
                  <span className="rounded-full bg-surface px-2.5 py-0.5 text-[11px] font-semibold text-on-surface border border-border">
                    {lines[0].product.product_name}
                  </span>
                ) : null}
              </div>

              <div className="grid grid-cols-1 gap-2 sm:grid-cols-3 text-xs tabular-nums">
                <div className="rounded-lg border border-border bg-surface px-3 py-2">
                  <span className="text-text-secondary">Tồn hiện tại ở cơ sở</span>
                  <p className="mt-0.5 text-sm font-bold text-on-surface">
                    {prefill.branchQty !== null && prefill.branchQty !== undefined
                      ? `${formatNumberVi(prefill.branchQty)} ${lines[0]?.product.base_unit ?? "đơn vị"}`
                      : "—"}
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-surface px-3 py-2">
                  <span className="text-text-secondary">Tồn tại Kho tổng</span>
                  <p
                    className={cn(
                      "mt-0.5 text-sm font-bold",
                      prefill.centralQty && prefill.centralQty > 0
                        ? "text-primary"
                        : "text-danger-text",
                    )}
                  >
                    {prefill.centralQty !== null && prefill.centralQty !== undefined
                      ? prefill.centralQty > 0
                        ? `${formatNumberVi(prefill.centralQty)} ${lines[0]?.product.base_unit ?? "đơn vị"} (Còn hàng)`
                        : `0 ${lines[0]?.product.base_unit ?? "đơn vị"} (Đã hết — cần nhập mới)`
                      : "—"}
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-surface px-3 py-2">
                  <span className="text-text-secondary">Sức bán ước tính</span>
                  <p className="mt-0.5 text-sm font-bold text-on-surface">
                    {prefill.dailyRate
                      ? `${new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 }).format(prefill.dailyRate)} ${lines[0]?.product.base_unit ?? "đơn vị"}/ngày`
                      : "—"}
                  </p>
                </div>
              </div>

              {transferAlternativeHref && prefill.centralQty && prefill.centralQty > 0 ? (
                <div
                  data-testid="qr-central-available-callout"
                  className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-primary/35 bg-surface px-3 py-2.5 text-xs"
                >
                  <p className="font-medium text-on-surface">
                    Kho tổng đang còn sẵn{" "}
                    <strong className="font-bold text-primary tabular-nums">
                      {formatNumberVi(prefill.centralQty)} {lines[0]?.product.base_unit ?? "đơn vị"}
                    </strong>
                    ! Bạn có thể điều chuyển nội bộ (<strong className="text-primary">0 ₫</strong>) để tiết kiệm tiền mặt.
                  </p>
                  <Link
                    href={transferAlternativeHref}
                    className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-primary px-3 text-xs font-semibold text-white whitespace-nowrap hover:bg-primary-hover"
                  >
                    <Truck className="h-3.5 w-3.5" aria-hidden="true" />
                    Chuyển sang Điều chuyển từ Kho tổng (0 ₫)
                  </Link>
                </div>
              ) : null}

              {quickQtyChips.length > 0 ? (
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] font-semibold text-text-secondary">
                    Chỉnh nhanh số lượng:
                  </span>
                  {quickQtyChips.map((chip) => {
                    const activeChip = Number(lines[0]?.quantity || "0") === chip.qty;
                    return (
                      <button
                        key={chip.label}
                        type="button"
                        data-testid={`qr-chip-${chip.qty}`}
                        onClick={() => updateLine(0, { quantity: String(chip.qty) })}
                        className={cn(
                          "cursor-pointer rounded-full border px-2.5 py-1 text-[11px] font-semibold tabular-nums transition-colors",
                          activeChip
                            ? "border-primary bg-primary text-white"
                            : "border-border-strong bg-surface text-on-surface hover:border-primary hover:text-primary",
                        )}
                      >
                        {chip.label}
                      </button>
                    );
                  })}
                </div>
              ) : null}
            </div>
          ) : null}

          {/* 1. Location & Supplier */}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <div>
              <label
                htmlFor="qr-location-select"
                className="mb-1 block text-xs font-semibold text-text-secondary"
              >
                Kho / Cơ sở nhận hàng *
              </label>
              {locations.length === 1 ? (
                <div
                  data-testid="qr-locked-location"
                  className="flex h-10 items-center gap-2 rounded-lg border border-primary/30 bg-primary-soft px-3 text-sm font-semibold text-primary"
                >
                  <Building2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span className="truncate">{locations[0].location_name}</span>
                </div>
              ) : (
                <select
                  id="qr-location-select"
                  data-testid="qr-location-select"
                  value={locationId}
                  onChange={(e) => setLocationId(e.target.value)}
                  disabled={submitting}
                  className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm font-medium text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  {locations.map((loc) => (
                    <option key={loc.location_id} value={loc.location_id}>
                      {loc.location_name} ({loc.location_code})
                    </option>
                  ))}
                </select>
              )}
            </div>

            <div>
              <label
                htmlFor="qr-supplier-select"
                className="mb-1 block text-xs font-semibold text-text-secondary"
              >
                Nhà cung cấp *
              </label>
              <select
                id="qr-supplier-select"
                data-testid="qr-supplier-select"
                value={supplierId}
                onChange={(e) => setSupplierId(e.target.value)}
                disabled={submitting}
                className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm font-medium text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                {activeSuppliers.length === 0 ? (
                  <option value="">Tự động chọn theo nhà cung cấp chính của mặt hàng</option>
                ) : null}
                {activeSuppliers.map((sup) => (
                  <option key={sup.supplier_id} value={sup.supplier_id}>
                    {sup.supplier_name} ({sup.supplier_code})
                  </option>
                ))}
              </select>
            </div>
          </div>

          {/* 2. Product Quick Search & Editable Lines */}
          <div className="space-y-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label
                htmlFor="qr-product-search"
                className="text-xs font-semibold text-on-surface"
              >
                Danh sách hàng hóa nhập kho ({formatNumberVi(lines.length)} mặt hàng)
              </label>
              <span className="text-xs text-text-secondary">
                Có thể chỉnh Số lượng, Đơn giá nhập, Giá bán mới hoặc thêm mặt hàng khác cùng phiếu
              </span>
            </div>

            <div className="relative">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-text-muted"
                aria-hidden="true"
              />
              <input
                id="qr-product-search"
                data-testid="qr-product-search"
                type="text"
                value={productQuery}
                onFocus={() => setShowDropdown(true)}
                onBlur={() => window.setTimeout(() => setShowDropdown(false), 150)}
                onChange={(e) => {
                  setProductQuery(e.target.value);
                  setShowDropdown(true);
                }}
                placeholder="+ Thêm mặt hàng khác: gõ tên hoặc mã SP0001…"
                className="h-10 w-full rounded-lg border border-border-strong bg-surface pr-3 pl-9 text-sm text-on-surface placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
              {showDropdown && matchedProducts.length > 0 ? (
                <div
                  data-testid="qr-product-suggestions"
                  className="absolute right-0 left-0 z-20 mt-1 max-h-64 overflow-y-auto rounded-xl border border-border-strong bg-surface p-1 shadow-xl"
                >
                  {matchedProducts.map((p) => {
                    const defCost = resolveDefaultUnitCost(p);
                    const sellNum = p.selling_price ? Number(p.selling_price) : null;
                    return (
                      <button
                        key={p.product_id}
                        type="button"
                        onMouseDown={(e) => {
                          e.preventDefault();
                          handleAddProduct(p);
                        }}
                        className="flex w-full cursor-pointer items-center justify-between gap-3 rounded-lg px-3 py-2 text-left text-sm hover:bg-primary-soft/60"
                      >
                        <div className="min-w-0">
                          <p className="truncate font-semibold text-on-surface">
                            {p.product_name}
                          </p>
                          <p className="truncate text-xs text-text-secondary">
                            <span className="font-mono">{p.product_code || p.external_product_id}</span>{" "}
                            · {p.category} · ĐVT: {p.base_unit}
                          </p>
                        </div>
                        <div className="shrink-0 text-right text-xs tabular-nums">
                          {defCost ? (
                            <span className="block font-semibold text-slate-600">
                              Nhập: {formatCurrencyVnd(Number(defCost))}
                            </span>
                          ) : null}
                          {sellNum ? (
                            <span className="block font-bold text-on-surface">
                              Bán: {formatCurrencyVnd(sellNum)}
                            </span>
                          ) : null}
                        </div>
                        <Plus className="h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
                      </button>
                    );
                  })}
                </div>
              ) : null}
            </div>

            {lines.length === 0 ? (
              <div className="rounded-xl border border-dashed border-border-strong bg-neutral/40 px-4 py-8 text-center text-sm text-text-secondary">
                Gõ tên hoặc mã sản phẩm ở ô phía trên để thêm mặt hàng cần nhập kho.
              </div>
            ) : (
              <div className="space-y-2.5" data-testid="qr-lines-list">
                {lines.map((line, idx) => {
                  const qty = Math.max(0, Math.trunc(Number(line.quantity || "0")));
                  const cost = Number(line.unitCostVnd || "0");
                  const currentSell = Number(line.product.selling_price || "0");
                  const effectiveSell = line.newSellingPriceVnd.trim()
                    ? Number(line.newSellingPriceVnd)
                    : currentSell;
                  const unitProfit =
                    effectiveSell > 0 && cost > 0 ? effectiveSell - cost : null;
                  const marginPct =
                    effectiveSell > 0 && unitProfit !== null
                      ? (unitProfit / effectiveSell) * 100
                      : null;
                  const isCostTooHigh = effectiveSell > 0 && cost >= effectiveSell;
                  const isThin =
                    !isCostTooHigh && marginPct !== null && marginPct < 15;
                  const lineTotal =
                    qty > 0 && cost > 0 ? Math.round(qty * cost) : 0;
                  const suggestedSell = isCostTooHigh
                    ? suggestReasonableSellingPrice(cost)
                    : null;

                  return (
                    <div
                      key={line.product.product_id}
                      data-testid={`qr-line-${idx}`}
                      className={cn(
                        "rounded-xl border p-3 transition-colors",
                        isCostTooHigh
                          ? "border-danger-border bg-danger-bg/35"
                          : "border-border bg-surface-subtle/35",
                      )}
                    >
                      <div
                        className={cn(
                          "grid grid-cols-1 items-center gap-3",
                          canEditSellingPrice
                            ? "lg:grid-cols-[minmax(0,1.4fr)_128px_132px_132px_124px_124px_36px]"
                            : "md:grid-cols-[minmax(0,1.5fr)_128px_140px_130px_130px_36px]",
                        )}
                      >
                        <div className="min-w-0">
                          <p className="truncate text-sm font-semibold text-on-surface">
                            {line.product.product_name}
                          </p>
                          <p className="text-xs text-text-secondary">
                            <span className="font-mono">
                              {line.product.product_code || line.product.external_product_id}
                            </span>{" "}
                            · ĐVT: {line.product.base_unit}
                            {currentSell > 0 ? (
                              <>
                                {" "}
                                · Giá bán:{" "}
                                <strong className="font-semibold text-on-surface tabular-nums">
                                  {formatCurrencyVnd(effectiveSell)}
                                </strong>
                              </>
                            ) : null}
                          </p>
                        </div>

                        <div>
                          <label className="mb-0.5 block text-[11px] font-medium text-text-secondary">
                            Số lượng ({line.product.base_unit})
                          </label>
                          <div className="flex items-center gap-1">
                            <button
                              type="button"
                              aria-label="Giảm số lượng"
                              data-testid={`qr-line-qty-dec-${idx}`}
                              disabled={submitting || qty <= 1}
                              onClick={() => stepLineQty(idx, -1)}
                              className="flex h-9 w-8 shrink-0 cursor-pointer items-center justify-center rounded-lg border border-border-strong bg-surface text-on-surface hover:bg-neutral disabled:opacity-40"
                            >
                              <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                            </button>
                            <input
                              type="number"
                              min={1}
                              step={1}
                              data-testid={`qr-line-qty-${idx}`}
                              value={line.quantity}
                              onChange={(e) =>
                                updateLine(idx, { quantity: e.target.value })
                              }
                              disabled={submitting}
                              className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-1.5 text-center font-mono text-sm font-bold text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            />
                            <button
                              type="button"
                              aria-label="Tăng số lượng"
                              data-testid={`qr-line-qty-inc-${idx}`}
                              disabled={submitting}
                              onClick={() => stepLineQty(idx, 1)}
                              className="flex h-9 w-8 shrink-0 cursor-pointer items-center justify-center rounded-lg border border-border-strong bg-surface text-on-surface hover:bg-neutral disabled:opacity-40"
                            >
                              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                            </button>
                          </div>
                        </div>

                        <div>
                          <label className="mb-0.5 block text-[11px] font-medium text-text-secondary">
                            Đơn giá nhập (₫)
                          </label>
                          <input
                            type="number"
                            min={1}
                            step={1}
                            data-testid={`qr-line-cost-${idx}`}
                            value={line.unitCostVnd}
                            onChange={(e) =>
                              updateLine(idx, {
                                unitCostVnd: e.target.value,
                                confirmAboveSelling: false,
                              })
                            }
                            disabled={submitting}
                            className={cn(
                              "h-9 w-full rounded-lg border bg-surface px-2.5 text-right font-mono text-sm font-semibold text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                              isCostTooHigh
                                ? "border-danger-border"
                                : "border-border-strong",
                            )}
                          />
                        </div>

                        {canEditSellingPrice ? (
                          <div>
                            <label className="mb-0.5 block text-[11px] font-medium text-text-secondary">
                              Giá bán mới (tùy chọn)
                            </label>
                            <input
                              type="number"
                              min={1}
                              step={100}
                              data-testid={`qr-line-sell-${idx}`}
                              value={line.newSellingPriceVnd}
                              placeholder={currentSell > 0 ? String(Math.round(currentSell)) : "Giữ nguyên"}
                              onChange={(e) =>
                                updateLine(idx, {
                                  newSellingPriceVnd: e.target.value,
                                  confirmAboveSelling: false,
                                })
                              }
                              disabled={submitting}
                              className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-right font-mono text-sm text-on-surface tabular-nums placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            />
                          </div>
                        ) : null}

                        <div className="text-right tabular-nums">
                          <p className="text-[11px] font-medium text-text-secondary">
                            Lãi dự kiến / ĐV
                          </p>
                          {unitProfit !== null && marginPct !== null ? (
                            <p
                              className={cn(
                                "mt-1 text-xs font-bold whitespace-nowrap",
                                isCostTooHigh
                                  ? "text-danger-text"
                                  : isThin
                                    ? "text-warning-text"
                                    : "text-emerald-700",
                              )}
                            >
                              {unitProfit >= 0 ? "+" : "−"}
                              {formatCurrencyVnd(Math.abs(unitProfit))}{" "}
                              <span>({formatPercentVi(marginPct)})</span>
                            </p>
                          ) : (
                            <p className="mt-1 text-xs text-text-muted">—</p>
                          )}
                        </div>

                        <div className="text-right tabular-nums">
                          <p className="text-[11px] font-medium text-text-secondary">
                            Thành tiền nhập
                          </p>
                          <p className="mt-1 font-mono text-sm font-bold text-on-surface whitespace-nowrap">
                            {formatCurrencyVnd(lineTotal)}
                          </p>
                        </div>

                        <div className="flex justify-end">
                          <button
                            type="button"
                            onClick={() => removeLine(idx)}
                            disabled={submitting}
                            aria-label={`Xóa ${line.product.product_name}`}
                            className="cursor-pointer rounded-lg p-2 text-text-muted hover:bg-danger-bg hover:text-danger-text"
                          >
                            <Trash2 className="h-4 w-4" aria-hidden="true" />
                          </button>
                        </div>
                      </div>

                      {isCostTooHigh ? (
                        <div
                          role="alert"
                          data-testid={`qr-line-warning-${idx}`}
                          className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs text-danger-text"
                        >
                          <div className="flex items-start gap-2">
                            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                            <span>
                              <strong>
                                Giá nhập đang cao hơn hoặc bằng giá bán hiện tại ({formatCurrencyVnd(effectiveSell)})
                              </strong>{" "}
                              — sẽ gây lỗ nếu không tăng giá bán!
                            </span>
                          </div>
                          <div className="flex flex-wrap items-center gap-2">
                            {canEditSellingPrice && suggestedSell ? (
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                className="h-7 border-danger-border bg-surface text-xs font-semibold text-on-surface"
                                onClick={() =>
                                  updateLine(idx, {
                                    newSellingPriceVnd: String(suggestedSell),
                                    confirmAboveSelling: false,
                                  })
                                }
                              >
                                Cập nhật giá bán {formatCurrencyVnd(suggestedSell)}
                              </Button>
                            ) : null}
                            <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-md border border-danger-border/60 bg-surface px-2 py-1 font-semibold text-on-surface">
                              <input
                                type="checkbox"
                                checked={line.confirmAboveSelling}
                                onChange={(e) =>
                                  updateLine(idx, {
                                    confirmAboveSelling: e.target.checked,
                                  })
                                }
                                className="h-3.5 w-3.5"
                              />
                              <span>Xác nhận chủ đích</span>
                            </label>
                          </div>
                        </div>
                      ) : null}
                    </div>
                  );
                })}
              </div>
            )}
          </div>

          {/* 3. Settlement Mode */}
          <div className="space-y-3 rounded-xl border border-border bg-neutral/40 p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="text-xs font-bold text-on-surface">
                Hình thức thanh toán &amp; Trừ tiền dòng tiền thực chi
              </h3>
              <span className="text-sm font-bold text-on-surface tabular-nums">
                Tổng tiền hàng: {formatCurrencyVnd(totals.totalAmount)}
              </span>
            </div>

            <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3" role="radiogroup" aria-label="Chế độ thanh toán nhập hàng">
              <button
                type="button"
                role="radio"
                aria-checked={settlementMode === "PAY_FULL"}
                data-testid="qr-mode-pay-full"
                onClick={() => setSettlementMode("PAY_FULL")}
                className={cn(
                  "flex cursor-pointer flex-col items-start rounded-xl border-2 p-3 text-left transition-all",
                  settlementMode === "PAY_FULL"
                    ? "border-amber-500 bg-amber-50/80 shadow-xs"
                    : "border-border bg-surface hover:border-border-strong",
                )}
              >
                <span className="flex items-center gap-1.5 text-xs font-bold text-on-surface">
                  <CheckCircle2
                    className={cn(
                      "h-4 w-4",
                      settlementMode === "PAY_FULL" ? "text-amber-600" : "text-text-muted",
                    )}
                    aria-hidden="true"
                  />
                  Chi trả đủ ngay (100%)
                </span>
                <span className="mt-1 font-mono text-sm font-bold text-amber-800 tabular-nums">
                  −{formatCurrencyVnd(totals.totalAmount)}
                </span>
                <span className="mt-0.5 text-[11px] text-text-secondary">
                  Lập phiếu chi &amp; trừ dòng tiền ngay, không treo nợ
                </span>
              </button>

              <button
                type="button"
                role="radio"
                aria-checked={settlementMode === "PAY_PARTIAL"}
                data-testid="qr-mode-pay-partial"
                onClick={() => setSettlementMode("PAY_PARTIAL")}
                className={cn(
                  "flex cursor-pointer flex-col items-start rounded-xl border-2 p-3 text-left transition-all",
                  settlementMode === "PAY_PARTIAL"
                    ? "border-primary bg-primary-soft/60 shadow-xs"
                    : "border-border bg-surface hover:border-border-strong",
                )}
              >
                <span className="flex items-center gap-1.5 text-xs font-bold text-on-surface">
                  <Wallet
                    className={cn(
                      "h-4 w-4",
                      settlementMode === "PAY_PARTIAL" ? "text-primary" : "text-text-muted",
                    )}
                    aria-hidden="true"
                  />
                  Trả trước một phần
                </span>
                <span className="mt-1 font-mono text-sm font-bold text-primary tabular-nums">
                  Chi trước &amp; treo công nợ
                </span>
                <span className="mt-0.5 text-[11px] text-text-secondary">
                  Trừ phần trả trước, phần còn lại ghi nợ NCC
                </span>
              </button>

              <button
                type="button"
                role="radio"
                aria-checked={settlementMode === "CREDIT_PAY_LATER"}
                data-testid="qr-mode-credit"
                onClick={() => setSettlementMode("CREDIT_PAY_LATER")}
                className={cn(
                  "flex cursor-pointer flex-col items-start rounded-xl border-2 p-3 text-left transition-all",
                  settlementMode === "CREDIT_PAY_LATER"
                    ? "border-violet-600 bg-violet-50/70 shadow-xs"
                    : "border-border bg-surface hover:border-border-strong",
                )}
              >
                <span className="flex items-center gap-1.5 text-xs font-bold text-on-surface">
                  <Clock
                    className={cn(
                      "h-4 w-4",
                      settlementMode === "CREDIT_PAY_LATER"
                        ? "text-violet-700"
                        : "text-text-muted",
                    )}
                    aria-hidden="true"
                  />
                  Ghi nhận công nợ
                </span>
                <span className="mt-1 font-mono text-sm font-bold text-violet-800 tabular-nums">
                  Chi ngay 0 ₫ · Nợ {formatCurrencyVnd(totals.totalAmount)}
                </span>
                <span className="mt-0.5 text-[11px] text-text-secondary">
                  Tồn kho tăng ngay, thanh toán sau ở Sổ công nợ
                </span>
              </button>
            </div>

            {settlementMode === "PAY_PARTIAL" ? (
              <div className="grid grid-cols-1 gap-3 rounded-lg border border-primary/25 bg-surface p-3 sm:grid-cols-2">
                <div>
                  <label
                    htmlFor="qr-upfront-paid"
                    className="mb-1 block text-xs font-semibold text-text-secondary"
                  >
                    Số tiền trả trước ngay (VND) *
                  </label>
                  <input
                    id="qr-upfront-paid"
                    data-testid="qr-upfront-paid"
                    type="number"
                    min={1}
                    max={Math.max(1, totals.totalAmount - 1)}
                    step={1}
                    value={upfrontPaidVnd}
                    onChange={(e) => setUpfrontPaidVnd(e.target.value)}
                    placeholder="Ví dụ: 4000000"
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 font-mono text-sm font-semibold text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>
                <div className="flex flex-col justify-center rounded-lg bg-violet-50/70 px-3 py-2 text-xs">
                  <span className="text-text-secondary">Còn ghi công nợ phải trả NCC:</span>
                  <span className="mt-0.5 font-mono text-base font-bold text-violet-800 tabular-nums">
                    {formatCurrencyVnd(totals.remainingDebt)}
                  </span>
                </div>
              </div>
            ) : null}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              {settlementMode !== "CREDIT_PAY_LATER" ? (
                <div>
                  <span className="mb-1 block text-xs font-semibold text-text-secondary">
                    Phương thức chi tiền
                  </span>
                  <div className="grid grid-cols-2 gap-1.5">
                    <button
                      type="button"
                      data-testid="qr-method-bank"
                      onClick={() => setPaymentMethod("BANK_TRANSFER")}
                      className={cn(
                        "inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-lg border text-xs font-semibold",
                        paymentMethod === "BANK_TRANSFER"
                          ? "border-primary bg-primary text-white"
                          : "border-border-strong bg-surface text-on-surface",
                      )}
                    >
                      <CreditCard className="h-3.5 w-3.5" aria-hidden="true" />
                      Chuyển khoản
                    </button>
                    <button
                      type="button"
                      data-testid="qr-method-cash"
                      onClick={() => setPaymentMethod("CASH")}
                      className={cn(
                        "inline-flex h-9 cursor-pointer items-center justify-center gap-1.5 rounded-lg border text-xs font-semibold",
                        paymentMethod === "CASH"
                          ? "border-primary bg-primary text-white"
                          : "border-border-strong bg-surface text-on-surface",
                      )}
                    >
                      <Banknote className="h-3.5 w-3.5" aria-hidden="true" />
                      Tiền mặt
                    </button>
                  </div>
                </div>
              ) : null}

              {settlementMode !== "PAY_FULL" ? (
                <div>
                  <label
                    htmlFor="qr-due-date"
                    className="mb-1 block text-xs font-semibold text-text-secondary"
                  >
                    Ngày hẹn thanh toán (tùy chọn)
                  </label>
                  <input
                    id="qr-due-date"
                    type="date"
                    value={paymentDueDate}
                    onChange={(e) => setPaymentDueDate(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm text-on-surface tabular-nums"
                  />
                </div>
              ) : null}

              <div>
                <label
                  htmlFor="qr-delivery-ref"
                  className="mb-1 block text-xs font-semibold text-text-secondary"
                >
                  Số hóa đơn / Phiếu giao NCC
                </label>
                <input
                  id="qr-delivery-ref"
                  type="text"
                  value={deliveryRef}
                  onChange={(e) => setDeliveryRef(e.target.value)}
                  placeholder="VD: HD-2026-089"
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface"
                />
              </div>

              <div>
                <label
                  htmlFor="qr-note"
                  className="mb-1 block text-xs font-semibold text-text-secondary"
                >
                  Ghi chú chứng từ
                </label>
                <input
                  id="qr-note"
                  data-testid="qr-note-input"
                  type="text"
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="VD: Nhập bổ sung đợt cuối tuần"
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface"
                />
              </div>
            </div>
          </div>

          {/* 4. Live Financial & Stock Impact Box (Before -> After Approval) */}
          <div
            data-testid="qr-live-impact-box"
            className="space-y-3 rounded-xl border-2 border-navy-900/15 bg-surface-subtle/50 p-4"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h3 className="flex items-center gap-2 text-xs font-bold text-on-surface">
                <Scale className="h-4 w-4 text-primary" aria-hidden="true" />
                Đối chiếu Dòng tiền &amp; Tồn kho Trước → Sau khi ấn Duyệt
              </h3>
              {liveCashflow ? (
                <span className="text-[11px] font-medium text-text-secondary tabular-nums">
                  Phạm vi: {liveCashflow.location_name} ({liveCashflow.start_date} → {liveCashflow.end_date})
                </span>
              ) : null}
            </div>

            {cashflowFetching && !liveCashflow ? (
              <div className="flex items-center gap-2 text-xs text-text-secondary">
                <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" aria-hidden="true" />
                Đang tải số dư dòng tiền thực tế trong kỳ…
              </div>
            ) : (
              <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
                {/* Cashflow Before -> After */}
                <dl className="space-y-1.5 rounded-lg border border-border bg-surface p-3 text-xs tabular-nums">
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-text-secondary">Tiền thu bán hàng hiện có (trong kỳ)</dt>
                    <dd className="font-semibold text-emerald-700">
                      +{formatCurrencyVnd(impact.salesInBefore)}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2">
                    <dt className="text-text-secondary">Đã chi nhập hàng trước phiếu này</dt>
                    <dd className="font-semibold text-amber-800">
                      {impact.cashOutBefore > 0
                        ? `−${formatCurrencyVnd(impact.cashOutBefore)}`
                        : formatCurrencyVnd(0)}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2 border-t border-border pt-1.5">
                    <dt className="font-semibold text-on-surface">
                      Dòng tiền vận hành ròng hiện tại (Trước duyệt)
                    </dt>
                    <dd
                      data-testid="qr-impact-net-before"
                      className={cn(
                        "font-bold",
                        impact.netBefore >= 0 ? "text-teal-800" : "text-rose-700",
                      )}
                    >
                      {impact.netBefore > 0 ? "+" : impact.netBefore < 0 ? "−" : ""}
                      {formatCurrencyVnd(Math.abs(impact.netBefore))}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2 rounded-md bg-amber-50/80 px-2 py-1.5">
                    <dt className="font-bold text-amber-900">
                      Số tiền sẽ trừ hệ thống khi duyệt phiếu này
                    </dt>
                    <dd
                      data-testid="qr-impact-deduct-now"
                      className="font-mono text-sm font-bold text-amber-900"
                    >
                      {impact.deductNow > 0
                        ? `−${formatCurrencyVnd(impact.deductNow)}`
                        : "0 ₫ (Ghi nợ NCC)"}
                    </dd>
                  </div>
                  <div className="flex items-center justify-between gap-2 border-t border-border pt-1.5">
                    <dt className="font-bold text-on-surface">
                      Dòng tiền vận hành ròng ngay sau khi duyệt
                    </dt>
                    <dd
                      data-testid="qr-impact-net-after"
                      className={cn(
                        "font-mono text-sm font-bold",
                        impact.netAfter >= 0 ? "text-emerald-700" : "text-rose-700",
                      )}
                    >
                      {impact.netAfter > 0 ? "+" : impact.netAfter < 0 ? "−" : ""}
                      {formatCurrencyVnd(Math.abs(impact.netAfter))}
                    </dd>
                  </div>
                </dl>

                {/* Stock Before -> After */}
                <div className="flex flex-col justify-between gap-2 rounded-lg border border-border bg-surface p-3 text-xs tabular-nums">
                  <div className="space-y-1.5">
                    <p className="font-semibold text-on-surface">
                      Tồn kho tại nơi nhận ({selectedLocation?.location_name ?? "Chưa chọn"}) sau khi duyệt
                    </p>
                    {impact.primaryLine ? (
                      <div className="rounded-lg bg-emerald-50/70 px-3 py-2 text-emerald-900">
                        <p className="truncate font-semibold">{impact.primaryLine.product.product_name}</p>
                        <p
                          data-testid="qr-impact-stock-after"
                          className="mt-1 flex flex-wrap items-center gap-1.5 text-sm font-bold"
                        >
                          {impact.branchBefore !== null && impact.branchAfter !== null ? (
                            <>
                              <span>
                                {formatNumberVi(impact.branchBefore)} {impact.primaryLine.product.base_unit}
                              </span>
                              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                              <span className="text-emerald-700">
                                {formatNumberVi(impact.branchAfter)} {impact.primaryLine.product.base_unit}
                              </span>
                              <span className="text-xs font-semibold text-emerald-800">
                                (+{formatNumberVi(impact.primaryQty)})
                              </span>
                            </>
                          ) : (
                            <span className="text-emerald-700">
                              +{formatNumberVi(impact.primaryQty)} {impact.primaryLine.product.base_unit} nhập kho ngay
                            </span>
                          )}
                        </p>
                        {impact.coverAfter ? (
                          <p className="mt-0.5 text-[11px] font-medium text-emerald-800">
                            Đủ bán khoảng <strong>{impact.coverAfter}</strong>
                          </p>
                        ) : null}
                      </div>
                    ) : (
                      <p className="text-text-muted">Thêm ít nhất 1 mặt hàng để xem tồn kho sau khi duyệt.</p>
                    )}
                    {lines.length > 1 ? (
                      <p className="text-[11px] text-text-secondary">
                        Tổng cả phiếu cộng thêm{" "}
                        <strong className="text-on-surface">
                          +{formatNumberVi(totals.totalUnits)}
                        </strong>{" "}
                        đơn vị ({lines.length} mặt hàng).
                      </p>
                    ) : null}
                  </div>
                  <p className="text-[11px] text-text-secondary">
                    Hệ thống ghi sổ nguyên tử phiếu nhập kho, cập nhật giá vốn bình quân (WAC), phát xung đồng bộ toàn hệ thống và cập nhật ngay thẻ Hỗ trợ quyết định.
                  </p>
                </div>
              </div>
            )}
          </div>

          {errorMessage ? (
            <div
              role="alert"
              data-testid="qr-error-banner"
              className="rounded-xl border border-danger-border bg-danger-bg px-4 py-3 text-xs font-medium text-danger-text"
            >
              {errorMessage}
            </div>
          ) : null}
        </form>

        {/* Footer */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border bg-surface-subtle/60 px-5 py-3.5">
          <div className="text-xs text-text-secondary tabular-nums">
            Nhập <strong className="text-on-surface">{formatNumberVi(totals.totalUnits)}</strong> đơn vị ·{" "}
            {settlementMode === "CREDIT_PAY_LATER" ? (
              <span>
                Ghi công nợ NCC{" "}
                <strong className="text-violet-800">{formatCurrencyVnd(totals.totalAmount)}</strong>
              </span>
            ) : (
              <span>
                Trừ dòng tiền ngay{" "}
                <strong className="text-amber-800">−{formatCurrencyVnd(totals.upfrontNum)}</strong>
                {totals.remainingDebt > 0 ? (
                  <> · Còn nợ {formatCurrencyVnd(totals.remainingDebt)}</>
                ) : null}
              </span>
            )}
          </div>
          <div className="flex items-center gap-2">
            <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>
              Hủy
            </Button>
            <Button
              type="submit"
              form="quick-receipt-form"
              variant="primary"
              data-testid="qr-submit-btn"
              disabled={submitting || lines.length === 0}
              className="min-w-56 font-bold"
            >
              {submitting ? (
                <>
                  <Loader2 className="mr-1.5 h-4 w-4 animate-spin" aria-hidden="true" />
                  Đang duyệt &amp; trừ tiền…
                </>
              ) : settlementMode === "CREDIT_PAY_LATER" ? (
                <>
                  <Check className="mr-1.5 h-4 w-4" aria-hidden="true" />
                  Duyệt Nhập Hàng &amp; Ghi Công Nợ ({formatCurrencyVnd(totals.totalAmount)})
                </>
              ) : (
                <>
                  <Check className="mr-1.5 h-4 w-4" aria-hidden="true" />
                  Duyệt Nhập Hàng &amp; Trừ Tiền Ngay (−{formatCurrencyVnd(totals.upfrontNum)})
                </>
              )}
            </Button>
          </div>
        </div>
      </div>
    </div>
  );
}
