"use client";

import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Edit3,
  History,
  Layers,
  Loader2,
  Lock,
  Package,
  Plus,
  RefreshCw,
  ShoppingBag,
  Tag,
  TrendingUp,
  X,
} from "lucide-react";
import {
  formatCatalogActionError,
  formatCatalogPriceVi,
  formatMarginPctVi,
  formatSignedVndVi,
  getAdjustmentTypeLabel,
  getAttentionReasonMeta,
  getMarginBandMeta,
  getPriceAuditFieldLabel,
  getPriceListScopeLabel,
  getProductStatusMeta,
  MANUAL_ADJUSTMENT_OPTIONS,
  validateStockAdjustmentValues,
} from "@/components/products/product-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  createProductVariant,
  fetchEffectivePrice,
  fetchInventoryHistory,
  fetchProductDetail,
  postInventoryAdjustment,
} from "@/lib/api/client";
import { formatDateTimeVi, formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type {
  EffectivePriceResponse,
  InventoryHistoryResponse,
  ManualAdjustmentType,
  ProductDetailResponse,
  ProductSummaryItem,
} from "@/types/products";

interface ProductDetailDrawerProps {
  productId: string | null;
  canWrite: boolean;
  canViewCost?: boolean;
  locationId?: string;
  refreshNonce?: number;
  onClose: () => void;
  onEditRequested: (product: ProductSummaryItem) => void;
  onStockOrStatusUpdated: () => void;
}

export function ProductDetailDrawer({
  productId,
  canWrite,
  canViewCost = true,
  locationId,
  refreshNonce = 0,
  onClose,
  onEditRequested,
  onStockOrStatusUpdated,
}: ProductDetailDrawerProps) {
  const [detail, setDetail] = useState<ProductDetailResponse | null>(null);
  const [history, setHistory] = useState<InventoryHistoryResponse | null>(null);
  const [historyPage, setHistoryPage] = useState(1);
  const [loading, setLoading] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");

  const [adjustmentType, setAdjustmentType] = useState<ManualAdjustmentType>("RESTOCK");
  const [deltaRaw, setDeltaRaw] = useState("");
  const [reason, setReason] = useState("");
  const [adjusting, setAdjusting] = useState(false);
  const [adjustError, setAdjustError] = useState("");
  const [adjustSuccess, setAdjustSuccess] = useState("");

  const [variantFormOpen, setVariantFormOpen] = useState(false);
  const [variantSku, setVariantSku] = useState("");
  const [variantName, setVariantName] = useState("");
  const [variantSellingPrice, setVariantSellingPrice] = useState("");
  const [variantCostPrice, setVariantCostPrice] = useState("");
  const [variantUnit, setVariantUnit] = useState("");
  const [variantSaving, setVariantSaving] = useState(false);
  const [variantError, setVariantError] = useState("");

  const [effDate, setEffDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [effChannel, setEffChannel] = useState("");
  const [effVariantId, setEffVariantId] = useState("");
  const [effResult, setEffResult] = useState<EffectivePriceResponse | null>(null);
  const [effChecking, setEffChecking] = useState(false);
  const [effError, setEffError] = useState("");

  const loadDrawerData = useCallback(
    async (targetId: string, targetHistoryPage: number, signal?: AbortSignal) => {
      setLoading(true);
      setErrorMessage("");
      try {
        const [detailResp, historyResp] = await Promise.all([
          fetchProductDetail(targetId, signal, locationId),
          fetchInventoryHistory(targetId, targetHistoryPage, 10, signal),
        ]);
        if (signal?.aborted) {
          return;
        }
        setDetail(detailResp);
        setHistory(historyResp);
      } catch (error) {
        if (signal?.aborted) {
          return;
        }
        setErrorMessage(
          formatCatalogActionError(error, "Không thể tải thông tin chi tiết sản phẩm."),
        );
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [locationId],
  );

  useEffect(() => {
    if (!productId) {
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadDrawerData(productId, historyPage, controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [productId, historyPage, refreshNonce, loadDrawerData]);

  if (!productId) {
    return null;
  }

  const handleAdjustSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!detail || !canWrite || adjusting) {
      return;
    }

    const validationError = validateStockAdjustmentValues({
      currentStock: detail.product.on_hand_quantity,
      deltaRaw,
      reason,
    });
    if (validationError) {
      setAdjustError(validationError);
      setAdjustSuccess("");
      return;
    }

    setAdjusting(true);
    setAdjustError("");
    setAdjustSuccess("");
    try {
      const idempotencyKey =
        typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
          ? `web_${crypto.randomUUID()}`
          : undefined;
      const result = await postInventoryAdjustment({
        product_id: detail.product.product_id,
        adjustment_type: adjustmentType,
        quantity_delta: Number(deltaRaw.trim()),
        reason: reason.trim(),
        idempotency_key: idempotencyKey,
      });
      setDeltaRaw("");
      setReason("");
      setAdjustSuccess(
        `Đã cập nhật tồn kho thành ${formatNumberVi(result.on_hand_quantity)} đơn vị.`,
      );
      setHistoryPage(1);
      await loadDrawerData(detail.product.product_id, 1);
      onStockOrStatusUpdated();
    } catch (error) {
      setAdjustError(
        formatCatalogActionError(error, "Không thể điều chỉnh tồn kho. Vui lòng thử lại."),
      );
    } finally {
      setAdjusting(false);
    }
  };

  const handleVariantSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (!detail || !canWrite || variantSaving) {
      return;
    }
    const cleanSku = variantSku.trim();
    const cleanName = variantName.trim();
    if (!cleanSku || cleanName.length < 2) {
      setVariantError("Vui lòng nhập mã biến thể và tên biến thể (tối thiểu 2 ký tự).");
      return;
    }
    setVariantSaving(true);
    setVariantError("");
    try {
      await createProductVariant(detail.product.product_id, {
        variant_sku: cleanSku,
        variant_name: cleanName,
        selling_unit: variantUnit.trim() || detail.product.unit || null,
        selling_price: variantSellingPrice.trim() || null,
        cost_price: variantCostPrice.trim() || null,
      });
      setVariantSku("");
      setVariantName("");
      setVariantSellingPrice("");
      setVariantCostPrice("");
      setVariantUnit("");
      setVariantFormOpen(false);
      await loadDrawerData(detail.product.product_id, historyPage);
      onStockOrStatusUpdated();
    } catch (error) {
      setVariantError(
        formatCatalogActionError(error, "Không thể thêm biến thể sản phẩm. Vui lòng thử lại."),
      );
    } finally {
      setVariantSaving(false);
    }
  };

  const handleCheckEffectivePrice = async (event: FormEvent) => {
    event.preventDefault();
    if (!detail || effChecking) {
      return;
    }
    setEffChecking(true);
    setEffError("");
    try {
      const result = await fetchEffectivePrice(detail.product.product_id, {
        effectiveOn: effDate || undefined,
        channel: effChannel.trim() || undefined,
        variantId: effVariantId || undefined,
      });
      setEffResult(result);
    } catch (error) {
      setEffError(formatCatalogActionError(error, "Không thể tra cứu giá hiệu lực."));
      setEffResult(null);
    } finally {
      setEffChecking(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-900/40 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="product-detail-drawer-title"
    >
      <div className="flex h-full w-full max-w-2xl flex-col bg-white shadow-2xl">
        <div className="flex items-start justify-between gap-4 border-b border-[#e2e8f0] px-6 py-4">
          <div className="min-w-0">
            <h2
              id="product-detail-drawer-title"
              className="truncate text-lg font-semibold text-[#0f172a]"
            >
              {detail ? detail.product.product_name : "Chi tiết sản phẩm"}
            </h2>
            <p className="mt-0.5 font-mono text-xs text-[#64748b]">
              {detail ? `Mã sản phẩm: ${detail.product.external_product_id}` : ""}
            </p>
          </div>
          <div className="flex items-center gap-2">
            {detail && canWrite ? (
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => onEditRequested(detail.product)}
              >
                <Edit3 className="mr-1.5 h-3.5 w-3.5" />
                Chỉnh sửa
              </Button>
            ) : null}
            <Button
              type="button"
              size="sm"
              variant="ghost"
              onClick={onClose}
              aria-label="Đóng chi tiết sản phẩm"
            >
              <X className="h-4 w-4" />
            </Button>
          </div>
        </div>

        <div className="flex-1 space-y-6 overflow-y-auto px-6 py-5">
          {loading && !detail ? (
            <div className="space-y-4">
              <Skeleton className="h-28 w-full rounded-xl" />
              <Skeleton className="h-32 w-full rounded-xl" />
              <Skeleton className="h-44 w-full rounded-xl" />
            </div>
          ) : errorMessage ? (
            <div className="rounded-xl border border-[#fecaca] bg-[#fef2f2] p-4 text-sm text-[#b91c1c]">
              <p>{errorMessage}</p>
              <Button
                type="button"
                size="sm"
                variant="outline"
                className="mt-3"
                onClick={() => void loadDrawerData(productId, historyPage)}
              >
                <RefreshCw className="mr-1.5 h-3.5 w-3.5" />
                Thử lại
              </Button>
            </div>
          ) : detail ? (
            <>
              <section className="rounded-xl border border-[#e2e8f0] bg-[#f8fafc] p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant={getProductStatusMeta(detail.product.status).variant}>
                      {getProductStatusMeta(detail.product.status).label}
                    </Badge>
                    <Badge variant="neutral">
                      {detail.product.category_path || detail.product.category}
                    </Badge>
                    {detail.product.attention_reasons.map((item) => {
                      const meta = getAttentionReasonMeta(item);
                      return (
                        <Badge key={item} variant={meta.variant}>
                          {meta.label}
                        </Badge>
                      );
                    })}
                  </div>
                </div>

                <p className="mt-2.5 text-xs text-[#475569]">
                  Đơn vị bán: <span className="font-medium text-[#0f172a]">{detail.product.unit || "Chưa đặt"}</span>
                  {detail.product.purchase_unit ? (
                    <>
                      {" "}· Đơn vị nhập: <span className="font-medium text-[#0f172a]">{detail.product.purchase_unit}</span>{" "}
                      (1 {detail.product.purchase_unit} = {detail.product.unit_conversion_factor ?? "1"}{" "}
                      {detail.product.unit || "đơn vị bán"})
                    </>
                  ) : null}
                </p>

                <div className="mt-4 grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div className="rounded-lg bg-white p-3">
                    <p className="text-xs text-[#64748b]">Tồn kho hiện tại</p>
                    <p className="mt-1 font-mono text-lg font-semibold text-[#0f172a] tabular-nums">
                      {formatNumberVi(detail.product.on_hand_quantity)}
                    </p>
                  </div>
                  <div className="rounded-lg bg-white p-3">
                    <p className="text-xs text-[#64748b]">Giá bán</p>
                    <p className="mt-1 font-mono text-sm font-semibold text-[#0f172a] tabular-nums">
                      {formatCatalogPriceVi(detail.product.selling_price)}
                    </p>
                  </div>
                  {canViewCost && detail.product.cost_visibility !== "RESTRICTED" ? (
                    <div className="rounded-lg bg-white p-3">
                      <p className="text-xs text-[#64748b]">Giá gốc</p>
                      <p className="mt-1 font-mono text-sm font-semibold text-[#334155] tabular-nums">
                        {formatCatalogPriceVi(detail.product.cost_price)}
                      </p>
                    </div>
                  ) : (
                    <div className="rounded-lg bg-white p-3">
                      <p className="text-xs text-[#64748b]">Đã bán trong kỳ</p>
                      <p className="mt-1 font-mono text-sm font-semibold text-[#0f172a] tabular-nums">
                        {formatNumberVi(detail.product.period_units_sold ?? 0)}
                      </p>
                    </div>
                  )}
                  <div className="rounded-lg bg-white p-3">
                    <p className="text-xs text-[#64748b]">Mức cảnh báo tồn</p>
                    <p className="mt-1 font-mono text-sm font-semibold text-[#0f172a] tabular-nums">
                      {detail.product.reorder_point !== null
                        ? formatNumberVi(detail.product.reorder_point)
                        : "Chưa đặt"}
                    </p>
                  </div>
                </div>
              </section>

              {/* Cấu trúc Giá & Biên Lợi Nhuận (V5-P2) */}
              {canViewCost && detail.product.cost_visibility !== "RESTRICTED" ? (
                (() => {
                  const prod = detail.product;
                  const bandMeta = getMarginBandMeta(prod.margin_band);
                  const sellNum = prod.selling_price ? Number(prod.selling_price) : NaN;
                  const costNum = prod.cost_price ? Number(prod.cost_price) : NaN;
                  const profitNum = prod.unit_profit ? Number(prod.unit_profit) : NaN;
                  const hasBoth =
                    Number.isFinite(sellNum) &&
                    Number.isFinite(costNum) &&
                    sellNum > 0;
                  const isLoss = Number.isFinite(profitNum) && profitNum < 0;
                  const profitSharePct =
                    hasBoth && !isLoss
                      ? Math.max(0, Math.min(100, ((sellNum - costNum) / sellNum) * 100))
                      : 0;
                  const costSharePct =
                    hasBoth && !isLoss ? Math.max(0, 100 - profitSharePct) : 100;

                  const catalogCostNum = prod.cost_price ? Number(prod.cost_price) : NaN;
                  const wacNum = prod.verified_ledger_wac
                    ? Number(prod.verified_ledger_wac)
                    : NaN;
                  const hasWacDiff =
                    Number.isFinite(catalogCostNum) &&
                    Number.isFinite(wacNum) &&
                    Math.abs(wacNum - catalogCostNum) >= 1;

                  return (
                    <section
                      data-testid="product-price-structure-card"
                      className="rounded-xl border border-[#e2e8f0] bg-white p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2 text-sm font-semibold text-[#0f172a]">
                          <TrendingUp className="h-4 w-4 text-secondary" aria-hidden="true" />
                          <span>Cấu trúc Giá &amp; Biên Lợi Nhuận</span>
                        </div>
                        <Badge variant={bandMeta.variant}>{bandMeta.label}</Badge>
                      </div>

                      <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                        <div className="rounded-lg border border-border bg-neutral/60 p-2.5">
                          <p className="text-[11px] text-text-muted">Giá gốc</p>
                          <p className="mt-0.5 font-mono text-sm font-semibold text-on-surface tabular-nums">
                            {formatCatalogPriceVi(prod.cost_price)}
                          </p>
                        </div>
                        <div className="rounded-lg border border-border bg-neutral/60 p-2.5">
                          <p className="text-[11px] text-text-muted">Giá bán</p>
                          <p className="mt-0.5 font-mono text-sm font-semibold text-on-surface tabular-nums">
                            {formatCatalogPriceVi(prod.selling_price)}
                          </p>
                        </div>
                        <div className="rounded-lg border border-border bg-neutral/60 p-2.5">
                          <p className="text-[11px] text-text-muted">Lãi gộp / SP</p>
                          <p
                            className={cn(
                              "mt-0.5 font-mono text-sm font-bold tabular-nums",
                              isLoss
                                ? "text-danger-text"
                                : Number.isFinite(profitNum) && profitNum > 0
                                  ? "text-secondary"
                                  : "text-on-surface",
                            )}
                          >
                            {formatSignedVndVi(prod.unit_profit)}
                          </p>
                        </div>
                        <div className="rounded-lg border border-border bg-neutral/60 p-2.5">
                          <p className="text-[11px] text-text-muted">Biên lãi gộp</p>
                          <p
                            className={cn(
                              "mt-0.5 font-mono text-sm font-bold tabular-nums",
                              isLoss
                                ? "text-danger-text"
                                : prod.margin_band === "LOW_MARGIN"
                                  ? "text-warning-text"
                                  : "text-secondary",
                            )}
                          >
                            {formatMarginPctVi(prod.gross_margin_pct)}
                          </p>
                          {prod.markup_pct !== null && prod.markup_pct !== undefined ? (
                            <p className="text-[11px] text-text-muted tabular-nums">
                              Trên giá gốc: {formatMarginPctVi(prod.markup_pct)}
                            </p>
                          ) : null}
                        </div>
                      </div>

                      {hasBoth ? (
                        <div className="mt-3.5 space-y-1.5">
                          {isLoss ? (
                            <div
                              role="img"
                              aria-label={`Giá bán thấp hơn giá gốc ${formatSignedVndVi(prod.unit_profit)}`}
                              className="flex items-center gap-2 rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs font-medium text-danger-text"
                            >
                              <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
                              <span>
                                Giá bán đang thấp hơn giá gốc{" "}
                                <strong className="font-mono">
                                  {formatSignedVndVi(prod.unit_profit)}
                                </strong>{" "}
                                ({formatMarginPctVi(prod.gross_margin_pct)}) trên mỗi sản phẩm.
                              </span>
                            </div>
                          ) : (
                            <>
                              <div
                                role="img"
                                aria-label={`Cơ cấu giá bán gồm ${formatMarginPctVi(costSharePct)} giá gốc và ${formatMarginPctVi(profitSharePct)} lãi gộp`}
                                className="flex h-3 w-full overflow-hidden rounded-full bg-slate-200"
                              >
                                <div
                                  className="h-full bg-slate-400 transition-all"
                                  style={{ width: `${costSharePct.toFixed(1)}%` }}
                                />
                                <div
                                  className="h-full bg-[#0F766E] transition-all"
                                  style={{ width: `${profitSharePct.toFixed(1)}%` }}
                                />
                              </div>
                              <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-text-secondary tabular-nums">
                                <span className="inline-flex items-center gap-1.5">
                                  <span
                                    className="h-2.5 w-2.5 rounded-sm bg-slate-400"
                                    aria-hidden="true"
                                  />
                                  Giá gốc chiếm{" "}
                                  <strong className="text-on-surface">
                                    {formatMarginPctVi(costSharePct)}
                                  </strong>
                                </span>
                                <span className="inline-flex items-center gap-1.5">
                                  <span
                                    className="h-2.5 w-2.5 rounded-sm bg-[#0F766E]"
                                    aria-hidden="true"
                                  />
                                  Lãi gộp chiếm{" "}
                                  <strong className="text-secondary">
                                    {formatMarginPctVi(profitSharePct)}
                                  </strong>
                                </span>
                              </div>
                            </>
                          )}
                        </div>
                      ) : (
                        <p className="mt-3 text-xs text-text-muted">
                          Chưa đủ cả giá gốc và giá bán dương để phân tách thanh tỷ trọng lợi nhuận.
                        </p>
                      )}

                      <div className="mt-3.5 grid grid-cols-1 gap-2.5 border-t border-border pt-3 sm:grid-cols-2">
                        <div className="rounded-lg border border-border bg-neutral/50 px-3 py-2 text-xs">
                          <p className="font-medium text-text-muted">
                            Đối chiếu giá vốn sổ kho xác thực
                          </p>
                          <p className="mt-1 font-mono text-sm font-semibold text-on-surface tabular-nums">
                            {prod.verified_ledger_wac
                              ? formatCatalogPriceVi(prod.verified_ledger_wac)
                              : "Chưa có phiếu nhập mua xác thực"}
                          </p>
                          {hasWacDiff ? (
                            <p className="mt-0.5 text-[11px] text-warning-text tabular-nums">
                              Chênh lệch so với giá gốc danh mục:{" "}
                              {formatSignedVndVi(wacNum - catalogCostNum)}
                            </p>
                          ) : prod.verified_ledger_wac ? (
                            <p className="mt-0.5 text-[11px] text-success-text">
                              Khớp với giá gốc danh mục hiện hành.
                            </p>
                          ) : (
                            <p className="mt-0.5 text-[11px] text-text-muted">
                              Đang dùng giá gốc danh mục để ước tính lợi nhuận gộp.
                            </p>
                          )}
                        </div>

                        <div className="rounded-lg border border-border bg-neutral/50 px-3 py-2 text-xs">
                          <p className="font-medium text-text-muted">
                            Lợi nhuận gộp lũy kế theo đơn bán
                          </p>
                          <p
                            className={cn(
                              "mt-1 font-mono text-sm font-bold tabular-nums",
                              prod.period_gross_profit && Number(prod.period_gross_profit) < 0
                                ? "text-danger-text"
                                : "text-secondary",
                            )}
                          >
                            {prod.period_gross_profit
                              ? formatSignedVndVi(prod.period_gross_profit)
                              : "Chưa có dữ liệu lãi gộp"}
                          </p>
                          <p className="mt-0.5 text-[11px] text-text-secondary tabular-nums">
                            Doanh thu kỳ: {formatCatalogPriceVi(prod.period_revenue ?? "0")} ·{" "}
                            {formatNumberVi(prod.period_units_sold ?? 0)} sản phẩm
                          </p>
                        </div>
                      </div>
                    </section>
                  );
                })()
              ) : (
                <section className="flex items-center gap-2.5 rounded-xl border border-border bg-neutral/60 px-4 py-3 text-xs text-text-secondary">
                  <Lock className="h-4 w-4 shrink-0 text-text-muted" aria-hidden="true" />
                  <span>
                    Giá gốc, giá vốn bình quân sổ kho và biên lợi nhuận gộp được ẩn theo phân quyền tài khoản hiện tại.
                  </span>
                </section>
              )}

              {detail.location_stocks.length > 0 ? (
                <section className="rounded-xl border border-[#e2e8f0] bg-white p-4">
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-semibold text-[#0f172a]">
                      Tồn kho theo từng địa điểm
                    </span>
                    <span className="text-xs text-[#64748b]">
                      {formatNumberVi(detail.location_stocks.length)} điểm lưu trữ
                    </span>
                  </div>
                  <div className="mt-3 space-y-2">
                    {detail.location_stocks.map((loc) => (
                      <div
                        key={loc.location}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#e2e8f0] bg-[#f8fafc] px-3 py-2 text-xs"
                      >
                        <div>
                          <p className="font-medium text-[#0f172a]">{loc.location}</p>
                          <p className="text-[#64748b]">
                            Mốc ngày: {formatDateVi(loc.snapshot_date)}
                          </p>
                        </div>
                        <div className="text-right font-mono">
                          <p className="text-sm font-semibold text-[#0f172a]">
                            {formatNumberVi(loc.quantity_on_hand)}
                            {loc.unit ? ` ${loc.unit}` : ""}
                          </p>
                          {loc.reorder_level !== null ? (
                            <p className="text-[11px] text-[#64748b]">
                              Mức tối thiểu: {formatNumberVi(loc.reorder_level)}
                            </p>
                          ) : null}
                        </div>
                      </div>
                    ))}
                  </div>
                </section>
              ) : null}

              <section className="rounded-xl border border-[#e2e8f0] bg-white p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-sm font-semibold text-[#0f172a]">
                    <Layers className="h-4 w-4 text-[#1e40af]" />
                    <span>Biến thể sản phẩm ({formatNumberVi(detail.variants?.length ?? 0)})</span>
                  </div>
                  {canWrite ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => setVariantFormOpen((prev) => !prev)}
                    >
                      <Plus className="mr-1 h-3.5 w-3.5" />
                      {variantFormOpen ? "Đóng" : "Thêm biến thể"}
                    </Button>
                  ) : null}
                </div>

                {variantFormOpen && canWrite ? (
                  <form onSubmit={handleVariantSubmit} className="mt-3 space-y-2.5 rounded-lg border border-[#e2e8f0] bg-[#f8fafc] p-3">
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <input
                        type="text"
                        value={variantSku}
                        onChange={(e) => setVariantSku(e.target.value)}
                        placeholder="Mã biến thể (VD: SP-01-THUNG)"
                        className="rounded-lg border border-[#e2e8f0] bg-white px-2.5 py-1.5 font-mono text-xs text-[#0f172a]"
                      />
                      <input
                        type="text"
                        value={variantName}
                        onChange={(e) => setVariantName(e.target.value)}
                        placeholder="Tên biến thể (VD: Thùng 24 lon)"
                        className="rounded-lg border border-[#e2e8f0] bg-white px-2.5 py-1.5 text-xs text-[#0f172a]"
                      />
                      <input
                        type="text"
                        value={variantUnit}
                        onChange={(e) => setVariantUnit(e.target.value)}
                        placeholder="Đơn vị bán (VD: thùng)"
                        className="rounded-lg border border-[#e2e8f0] bg-white px-2.5 py-1.5 text-xs text-[#0f172a]"
                      />
                      <input
                        type="text"
                        inputMode="decimal"
                        value={variantSellingPrice}
                        onChange={(e) => setVariantSellingPrice(e.target.value)}
                        placeholder="Giá bán biến thể (VND)"
                        className="rounded-lg border border-[#e2e8f0] bg-white px-2.5 py-1.5 font-mono text-xs text-[#0f172a]"
                      />
                      <input
                        type="text"
                        inputMode="decimal"
                        value={variantCostPrice}
                        onChange={(e) => setVariantCostPrice(e.target.value)}
                        placeholder="Giá vốn biến thể (tuỳ chọn)"
                        className="rounded-lg border border-[#e2e8f0] bg-white px-2.5 py-1.5 font-mono text-xs text-[#0f172a]"
                      />
                    </div>
                    {variantError ? (
                      <p className="text-xs text-[#b91c1c]">{variantError}</p>
                    ) : null}
                    <div className="flex justify-end">
                      <Button type="submit" size="sm" disabled={variantSaving}>
                        {variantSaving ? "Đang lưu..." : "Lưu biến thể"}
                      </Button>
                    </div>
                  </form>
                ) : null}

                {!detail.variants || detail.variants.length === 0 ? (
                  <p className="mt-2.5 text-xs text-[#64748b]">
                    Sản phẩm hiện chưa khai báo biến thể riêng.
                  </p>
                ) : (
                  <div className="mt-3 space-y-2">
                    {detail.variants.map((variant) => (
                      <div
                        key={variant.variant_id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#e2e8f0] bg-[#f8fafc] px-3 py-2 text-xs"
                      >
                        <div>
                          <p className="font-medium text-[#0f172a]">{variant.variant_name}</p>
                          <p className="font-mono text-[11px] text-[#64748b]">
                            Mã biến thể: {variant.variant_sku} · Đơn vị: {variant.selling_unit || "Theo sản phẩm"}
                          </p>
                        </div>
                        <div className="text-right font-mono">
                          <p className="font-semibold text-[#0f172a]">
                            {formatCatalogPriceVi(variant.selling_price)}
                          </p>
                          {canViewCost && detail.product.cost_visibility !== "RESTRICTED" ? (
                            <p className="text-[11px] text-[#64748b]">
                              Giá gốc: {formatCatalogPriceVi(variant.cost_price)}
                            </p>
                          ) : null}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="rounded-xl border border-[#e2e8f0] bg-white p-4">
                <div className="flex items-center gap-2 text-sm font-semibold text-[#0f172a]">
                  <Tag className="h-4 w-4 text-[#0f766e]" />
                  <span>Bảng giá áp dụng và tra cứu giá hiệu lực</span>
                </div>

                {detail.active_price_list_items && detail.active_price_list_items.length > 0 ? (
                  <div className="mt-3 space-y-1.5">
                    {detail.active_price_list_items.map((plItem) => (
                      <div
                        key={plItem.price_item_id}
                        className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-[#e2e8f0] bg-[#f8fafc] px-3 py-2 text-xs"
                      >
                        <div>
                          <p className="font-medium text-[#0f172a]">
                            {plItem.price_list_name} ·{" "}
                            <span className="text-[#475569]">
                              {getPriceListScopeLabel(
                                plItem.scope_type,
                                plItem.channel,
                                plItem.location_name,
                              )}
                            </span>
                          </p>
                          <p className="text-[11px] text-[#64748b]">
                            Hiệu lực: {formatDateVi(plItem.effective_from)}
                            {plItem.effective_to ? ` → ${formatDateVi(plItem.effective_to)}` : " trở đi"}
                            {plItem.variant_sku ? ` · Biến thể: ${plItem.variant_sku}` : ""}
                          </p>
                        </div>
                        <span className="font-mono text-sm font-semibold text-[#0f172a]">
                          {formatCatalogPriceVi(plItem.unit_price)}
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="mt-2 text-xs text-[#64748b]">
                    Chưa có dòng giá riêng theo bảng giá; hệ thống đang dùng giá niêm yết trên danh mục.
                  </p>
                )}

                <form onSubmit={handleCheckEffectivePrice} className="mt-3 grid grid-cols-1 gap-2 rounded-lg border border-[#e2e8f0] bg-[#f8fafc] p-3 sm:grid-cols-4">
                  <input
                    type="date"
                    aria-label="Ngày tra cứu giá hiệu lực"
                    value={effDate}
                    onChange={(e) => setEffDate(e.target.value)}
                    className="rounded-lg border border-[#e2e8f0] bg-white px-2.5 py-1.5 text-xs text-[#0f172a]"
                  />
                  <input
                    type="text"
                    aria-label="Kênh bán hàng tra cứu"
                    value={effChannel}
                    onChange={(e) => setEffChannel(e.target.value)}
                    placeholder="Kênh bán (tuỳ chọn)"
                    className="rounded-lg border border-[#e2e8f0] bg-white px-2.5 py-1.5 text-xs text-[#0f172a]"
                  />
                  <select
                    aria-label="Biến thể tra cứu giá"
                    value={effVariantId}
                    onChange={(e) => setEffVariantId(e.target.value)}
                    className="rounded-lg border border-[#e2e8f0] bg-white px-2.5 py-1.5 text-xs text-[#0f172a]"
                  >
                    <option value="">Sản phẩm gốc</option>
                    {(detail.variants ?? []).map((v) => (
                      <option key={v.variant_id} value={v.variant_id}>
                        {v.variant_sku} · {v.variant_name}
                      </option>
                    ))}
                  </select>
                  <Button type="submit" size="sm" variant="outline" disabled={effChecking}>
                    {effChecking ? "Đang tra..." : "Tra giá hiệu lực"}
                  </Button>
                </form>

                {effError ? (
                  <p className="mt-2 text-xs text-[#b91c1c]">{effError}</p>
                ) : null}
                {effResult ? (
                  <div className="mt-2 rounded-lg border border-[#99f6e4] bg-[#f0fdfa] px-3 py-2 text-xs text-[#115e59]">
                    Giá hiệu lực ngày {formatDateVi(effResult.effective_on)}:{" "}
                    <span className="font-mono font-bold">
                      {formatCatalogPriceVi(effResult.resolved_price)}
                    </span>{" "}
                    {effResult.applied_price_list_name
                      ? `(từ bảng giá "${effResult.applied_price_list_name}")`
                      : "(theo giá cơ sở trên danh mục)"}
                  </div>
                ) : null}
              </section>

              <section className="rounded-xl border border-[#e2e8f0] bg-white p-4">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-sm font-semibold text-[#0f172a]">
                    <History className="h-4 w-4 text-[#0f766e]" />
                    <span>Lịch sử thay đổi giá ({formatNumberVi(detail.price_history?.length ?? 0)})</span>
                  </div>
                  <span className="text-[11px] text-[#64748b]">Đơn hàng đã bán trước đây không bị đổi</span>
                </div>
                {!detail.price_history || detail.price_history.length === 0 ? (
                  <p className="mt-2 text-xs text-[#64748b]">
                    Chưa có lịch sử điều chỉnh giá cho sản phẩm này.
                  </p>
                ) : (
                  <div className="mt-3 space-y-2">
                    {detail.price_history.map((pa) => (
                      <div
                        key={pa.audit_id}
                        className="rounded-lg border border-[#e2e8f0] bg-[#f8fafc] px-3 py-2 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-medium text-[#0f172a]">
                            {getPriceAuditFieldLabel(pa.price_field)}:{" "}
                            <span className="font-mono text-[#64748b]">
                              {formatCatalogPriceVi(pa.old_price)}
                            </span>{" "}
                            →{" "}
                            <span className="font-mono font-semibold text-[#1e40af]">
                              {formatCatalogPriceVi(pa.new_price)}
                            </span>
                          </span>
                          <span className="text-[#64748b]">{formatDateTimeVi(pa.created_at)}</span>
                        </div>
                        <p className="mt-1 text-[#334155]">{pa.reason}</p>
                        <p className="mt-0.5 text-[11px] text-[#64748b]">
                          Người cập nhật: {pa.changed_by_display_name} ({pa.changed_by_username})
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section className="rounded-xl border border-[#e2e8f0] bg-white p-4">
                <div className="flex items-center gap-2 text-sm font-semibold text-[#0f172a]">
                  <ShoppingBag className="h-4 w-4 text-[#1e40af]" />
                  <span>Liên kết đơn hàng đã bán</span>
                </div>
                <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <div>
                    <p className="text-xs text-[#64748b]">Số đơn hàng</p>
                    <p className="mt-0.5 font-mono text-sm font-semibold text-[#0f172a]">
                      {formatNumberVi(detail.sales_link.linked_orders_count)}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-[#64748b]">Số lượng đã bán</p>
                    <p className="mt-0.5 font-mono text-sm font-semibold text-[#0f172a]">
                      {formatNumberVi(detail.sales_link.linked_quantity_sold)}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-[#64748b]">Doanh thu ghi nhận</p>
                    <p className="mt-0.5 font-mono text-sm font-semibold text-[#0f172a]">
                      {formatCatalogPriceVi(detail.sales_link.linked_revenue)}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-[#64748b]">Ngày bán gần nhất</p>
                    <p className="mt-0.5 text-sm font-medium text-[#0f172a]">
                      {detail.sales_link.last_sold_date
                        ? formatDateVi(detail.sales_link.last_sold_date)
                        : "Chưa phát sinh"}
                    </p>
                  </div>
                </div>
                {detail.sales_link.historical_name_mismatch ? (
                  <p className="mt-3 rounded-lg bg-[#fffbeb] px-3 py-2 text-xs text-[#92400e]">
                    Tên sản phẩm trên một số đơn hàng trước đây ({detail.sales_link.historical_names.join(", ")}) khác với tên danh mục hiện tại. Thông tin trên các đơn hàng cũ vẫn được giữ nguyên.
                  </p>
                ) : null}
              </section>

              {canWrite ? (
                <section className="rounded-xl border border-[#e2e8f0] bg-white p-4">
                  <div className="flex items-center gap-2 text-sm font-semibold text-[#0f172a]">
                    <Package className="h-4 w-4 text-[#1e40af]" />
                    <span>Điều chỉnh tồn kho</span>
                  </div>
                  <p className="mt-1 text-xs text-[#64748b]">
                    Nhập số dương (ví dụ +10) để tăng tồn kho hoặc số âm (ví dụ -3) để giảm tồn kho. Mọi thay đổi đều lưu lịch sử.
                  </p>

                  <form onSubmit={handleAdjustSubmit} className="mt-3 space-y-3">
                    <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                      <div>
                        <label
                          htmlFor="adjust-type-select"
                          className="mb-1 block text-xs font-medium text-[#334155]"
                        >
                          Loại điều chỉnh
                        </label>
                        <select
                          id="adjust-type-select"
                          value={adjustmentType}
                          onChange={(event) =>
                            setAdjustmentType(event.target.value as ManualAdjustmentType)
                          }
                          disabled={adjusting}
                          className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 text-sm text-[#0f172a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
                        >
                          {MANUAL_ADJUSTMENT_OPTIONS.map((opt) => (
                            <option key={opt.value} value={opt.value}>
                              {opt.label}
                            </option>
                          ))}
                        </select>
                      </div>
                      <div>
                        <label
                          htmlFor="adjust-quantity-delta"
                          className="mb-1 block text-xs font-medium text-[#334155]"
                        >
                          Số lượng thay đổi *
                        </label>
                        <input
                          id="adjust-quantity-delta"
                          type="text"
                          inputMode="numeric"
                          value={deltaRaw}
                          onChange={(event) => setDeltaRaw(event.target.value)}
                          disabled={adjusting}
                          placeholder="Ví dụ: 15 hoặc -2"
                          className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 font-mono text-sm text-[#0f172a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
                        />
                      </div>
                    </div>

                    <div>
                      <label
                        htmlFor="adjust-reason-input"
                        className="mb-1 block text-xs font-medium text-[#334155]"
                      >
                        Lý do điều chỉnh *
                      </label>
                      <input
                        id="adjust-reason-input"
                        type="text"
                        value={reason}
                        onChange={(event) => setReason(event.target.value)}
                        disabled={adjusting}
                        placeholder="Ví dụ: Nhập bổ sung từ nhà cung cấp sáng 23/11"
                        className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 text-sm text-[#0f172a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
                      />
                    </div>

                    {adjustError ? (
                      <div
                        role="alert"
                        className="flex items-start gap-2 rounded-lg border border-[#fecaca] bg-[#fef2f2] px-3 py-2 text-xs text-[#b91c1c]"
                      >
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        <span>{adjustError}</span>
                      </div>
                    ) : null}

                    {adjustSuccess ? (
                      <div className="flex items-start gap-2 rounded-lg border border-[#bbf7d0] bg-[#f0fdf4] px-3 py-2 text-xs text-[#166534]">
                        <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        <span>{adjustSuccess}</span>
                      </div>
                    ) : null}

                    <div className="flex justify-end">
                      <Button type="submit" size="sm" disabled={adjusting}>
                        {adjusting ? (
                          <>
                            <Loader2 className="mr-1.5 h-3.5 w-3.5 animate-spin" />
                            Đang cập nhật...
                          </>
                        ) : (
                          "Lưu điều chỉnh tồn kho"
                        )}
                      </Button>
                    </div>
                  </form>
                </section>
              ) : null}

              <section className="space-y-3">
                <div className="flex items-center justify-between">
                  <div className="flex items-center gap-2 text-sm font-semibold text-[#0f172a]">
                    <History className="h-4 w-4 text-[#1e40af]" />
                    <span>Lịch sử điều chỉnh tồn kho</span>
                  </div>
                  <span className="text-xs text-[#64748b]">
                    {history ? `${formatNumberVi(history.total)} lần ghi nhận` : ""}
                  </span>
                </div>

                {history && history.items.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-[#cbd5e1] p-4 text-center text-sm text-[#64748b]">
                    Chưa có lịch sử điều chỉnh tồn kho cho sản phẩm này.
                  </div>
                ) : history ? (
                  <>
                    <div className="space-y-2">
                      {history.items.map((item) => (
                        <div
                          key={item.adjustment_id}
                          className="rounded-xl border border-[#e2e8f0] bg-white p-3 text-sm"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-2">
                              <Badge variant="neutral">
                                {getAdjustmentTypeLabel(item.adjustment_type)}
                              </Badge>
                              <span
                                className={cn(
                                  "font-mono text-xs font-semibold",
                                  item.quantity_delta >= 0
                                    ? "text-[#15803d]"
                                    : "text-[#b91c1c]",
                                )}
                              >
                                {item.quantity_delta >= 0
                                  ? `+${formatNumberVi(item.quantity_delta)}`
                                  : formatNumberVi(item.quantity_delta)}
                              </span>
                              <span className="font-mono text-xs text-[#475569]">
                                ({formatNumberVi(item.quantity_before)} →{" "}
                                {formatNumberVi(item.quantity_after)})
                              </span>
                            </div>
                            <span className="text-xs text-[#64748b]">
                              {formatDateTimeVi(item.created_at)}
                            </span>
                          </div>
                          <p className="mt-1.5 text-xs text-[#334155]">{item.reason}</p>
                          <p className="mt-1 text-[11px] text-[#64748b]">
                            Người thực hiện: {item.adjusted_by_display_name} ({item.adjusted_by_username})
                          </p>
                        </div>
                      ))}
                    </div>

                    {history.total_pages > 1 ? (
                      <div className="flex items-center justify-between text-xs text-[#64748b]">
                        <span>
                          Trang {history.page} / {history.total_pages}
                        </span>
                        <div className="flex gap-1.5">
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={history.page <= 1}
                            onClick={() => setHistoryPage((prev) => Math.max(1, prev - 1))}
                          >
                            <ChevronLeft className="h-3.5 w-3.5" />
                          </Button>
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={history.page >= history.total_pages}
                            onClick={() => setHistoryPage((prev) => prev + 1)}
                          >
                            <ChevronRight className="h-3.5 w-3.5" />
                          </Button>
                        </div>
                      </div>
                    ) : null}
                  </>
                ) : null}
              </section>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
