"use client";

import { useMemo, useRef, useState, type FormEvent } from "react";
import { AlertTriangle, Loader2, TrendingUp, X } from "lucide-react";
import {
  computeLiveProductMarginPreview,
  formatCatalogActionError,
  formatMarginPctVi,
  formatSignedVndVi,
  getMarginBandMeta,
  validateProductFormValues,
} from "@/components/products/product-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useDialogA11y } from "@/lib/a11y/use-dialog-a11y";
import { createProductItem, updateProductItem } from "@/lib/api/client";
import { cn } from "@/lib/utils";
import type { ProductStatus, ProductSummaryItem } from "@/types/products";

export interface ProductPrefillValues {
  externalProductId?: string;
  productName?: string;
  category?: string;
  sellingPrice?: string;
}

interface ProductFormModalProps {
  mode: "create" | "edit";
  product: ProductSummaryItem | null;
  prefill?: ProductPrefillValues | null;
  categories: readonly string[];
  onClose: () => void;
  onSaved: (saved: ProductSummaryItem, message: string) => void;
}

export function ProductFormModal({
  mode,
  product,
  prefill,
  categories,
  onClose,
  onSaved,
}: ProductFormModalProps) {
  const isEdit = mode === "edit" && product !== null;
  const [externalProductId, setExternalProductId] = useState(
    isEdit ? product.external_product_id : (prefill?.externalProductId ?? ""),
  );
  const [productName, setProductName] = useState(
    isEdit ? product.product_name : (prefill?.productName ?? ""),
  );
  const [category, setCategory] = useState(
    isEdit ? product.category : (prefill?.category ?? ""),
  );
  const [unit, setUnit] = useState(isEdit ? (product.unit ?? "") : "");
  const [purchaseUnit, setPurchaseUnit] = useState(isEdit ? (product.purchase_unit ?? "") : "");
  const [unitConversionFactor, setUnitConversionFactor] = useState(
    isEdit ? (product.unit_conversion_factor ?? "1") : "1",
  );
  const [sellingPrice, setSellingPrice] = useState(
    isEdit ? (product.selling_price ?? "") : (prefill?.sellingPrice ?? ""),
  );
  const [costPrice, setCostPrice] = useState(isEdit ? (product.cost_price ?? "") : "");
  const [reorderPoint, setReorderPoint] = useState(
    isEdit && product.reorder_point !== null ? String(product.reorder_point) : "",
  );
  const [initialStock, setInitialStock] = useState(
    isEdit ? String(product.on_hand_quantity) : "0",
  );
  const [initialReason, setInitialReason] = useState("");
  const [priceChangeReason, setPriceChangeReason] = useState("");
  const [status, setStatus] = useState<ProductStatus>(isEdit ? product.status : "ACTIVE");
  const [confirmBelowCost, setConfirmBelowCost] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const dialogRef = useRef<HTMLDivElement | null>(null);
  useDialogA11y(true, onClose, dialogRef);

  const livePreview = useMemo(
    () => computeLiveProductMarginPreview(sellingPrice, costPrice),
    [sellingPrice, costPrice],
  );
  const previewBandMeta = getMarginBandMeta(livePreview.marginBand);
  const requiresLossConfirmation = livePreview.isLoss && !confirmBelowCost;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (submitting) {
      return;
    }

    const validationError = validateProductFormValues({
      mode,
      externalProductId,
      productName,
      category,
      sellingPrice,
      costPrice,
      reorderPoint,
      initialStock,
      unitConversionFactor,
    });
    if (validationError) {
      setErrorMessage(validationError);
      return;
    }
    if (livePreview.isLoss && !confirmBelowCost) {
      setErrorMessage(
        "Vui lòng xác nhận đặt giá bán thấp hơn giá gốc trước khi lưu sản phẩm.",
      );
      return;
    }

    setSubmitting(true);
    setErrorMessage("");
    try {
      const normalizedSelling = sellingPrice.trim() || null;
      const normalizedCost = costPrice.trim() || null;
      const normalizedReorder = reorderPoint.trim() ? Number(reorderPoint.trim()) : null;
      const normalizedUnit = unit.trim() || null;
      const normalizedPurchaseUnit = purchaseUnit.trim() || null;
      const normalizedConv = unitConversionFactor.trim() || "1";

      if (mode === "create") {
        const normalizedStock = initialStock.trim() ? Number(initialStock.trim()) : 0;
        const created = await createProductItem({
          external_product_id: externalProductId.trim(),
          product_name: productName.trim(),
          category: category.trim(),
          unit: normalizedUnit,
          purchase_unit: normalizedPurchaseUnit,
          unit_conversion_factor: normalizedConv,
          selling_price: normalizedSelling,
          cost_price: normalizedCost,
          currency: "VND",
          reorder_point: normalizedReorder,
          status,
          initial_stock: normalizedStock,
          initial_stock_reason: initialReason.trim() || null,
        });
        onSaved(created, `Đã thêm sản phẩm "${created.product_name}".`);
        onClose();
      } else if (product) {
        const updated = await updateProductItem(product.product_id, {
          product_name: productName.trim(),
          category: category.trim(),
          unit: normalizedUnit,
          purchase_unit: normalizedPurchaseUnit,
          unit_conversion_factor: normalizedConv,
          selling_price: normalizedSelling,
          cost_price: normalizedCost,
          reorder_point: normalizedReorder,
          status,
          price_change_reason: priceChangeReason.trim() || null,
        });
        onSaved(updated, `Đã cập nhật sản phẩm "${updated.product_name}".`);
        onClose();
      }
    } catch (error) {
      setErrorMessage(
        formatCatalogActionError(error, "Không thể lưu thông tin sản phẩm. Vui lòng thử lại."),
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="product-form-modal-title"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget && !submitting) {
          onClose();
        }
      }}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        className="max-h-[90vh] w-full max-w-xl overflow-y-auto rounded-2xl border border-[#e2e8f0] bg-white p-6 shadow-xl"
      >
        <div className="flex items-start justify-between gap-4 border-b border-[#e2e8f0] pb-4">
          <div>
            <h2
              id="product-form-modal-title"
              className="text-lg font-semibold text-[#0f172a]"
            >
              {mode === "create" ? "Thêm sản phẩm mới" : "Chỉnh sửa thông tin sản phẩm"}
            </h2>
            <p className="mt-1 text-sm text-[#64748b]">
              {mode === "create"
                ? "Nhập thông tin danh mục, giá và tồn kho ban đầu (nếu có)."
                : "Các thay đổi chỉ áp dụng cho danh mục hiện tại, không làm thay đổi đơn hàng đã bán trước đó."}
            </p>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={onClose}
            aria-label="Đóng hộp thoại sản phẩm"
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        <form onSubmit={handleSubmit} className="mt-5 space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label
                htmlFor="product-external-id"
                className="mb-1.5 block text-xs font-medium text-[#334155]"
              >
                Mã sản phẩm *
              </label>
              <input
                id="product-external-id"
                type="text"
                value={externalProductId}
                onChange={(event) => setExternalProductId(event.target.value)}
                disabled={mode === "edit" || submitting}
                placeholder="Ví dụ: SP-CF-001"
                className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 text-sm text-[#0f172a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af] disabled:bg-[#f8fafc] disabled:text-[#64748b]"
              />
            </div>

            <div>
              <label
                htmlFor="product-category-input"
                className="mb-1.5 block text-xs font-medium text-[#334155]"
              >
                Danh mục *
              </label>
              <input
                id="product-category-input"
                type="text"
                list="product-category-suggestions"
                value={category}
                onChange={(event) => setCategory(event.target.value)}
                disabled={submitting}
                placeholder="Ví dụ: Đồ uống"
                className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 text-sm text-[#0f172a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
              />
              <datalist id="product-category-suggestions">
                {categories.map((cat) => (
                  <option key={cat} value={cat} />
                ))}
              </datalist>
            </div>
          </div>

          <div>
            <label
              htmlFor="product-name-input"
              className="mb-1.5 block text-xs font-medium text-[#334155]"
            >
              Tên sản phẩm *
            </label>
            <input
              id="product-name-input"
              type="text"
              value={productName}
              onChange={(event) => setProductName(event.target.value)}
              disabled={submitting}
              placeholder="Ví dụ: Cà phê rang xay 500g"
              className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 text-sm text-[#0f172a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
            />
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label
                htmlFor="product-selling-unit"
                className="mb-1.5 block text-xs font-medium text-[#334155]"
              >
                Đơn vị bán
              </label>
              <input
                id="product-selling-unit"
                type="text"
                value={unit}
                onChange={(event) => setUnit(event.target.value)}
                disabled={submitting}
                placeholder="Ví dụ: hộp, lon, cái"
                className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 text-sm text-[#0f172a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
              />
            </div>

            <div>
              <label
                htmlFor="product-purchase-unit"
                className="mb-1.5 block text-xs font-medium text-[#334155]"
              >
                Đơn vị nhập
              </label>
              <input
                id="product-purchase-unit"
                type="text"
                value={purchaseUnit}
                onChange={(event) => setPurchaseUnit(event.target.value)}
                disabled={submitting}
                placeholder="Ví dụ: thùng, lốc"
                className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 text-sm text-[#0f172a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
              />
            </div>

            <div>
              <label
                htmlFor="product-unit-conversion"
                className="mb-1.5 block text-xs font-medium text-[#334155]"
              >
                Hệ số quy đổi
              </label>
              <input
                id="product-unit-conversion"
                type="text"
                inputMode="decimal"
                value={unitConversionFactor}
                onChange={(event) => setUnitConversionFactor(event.target.value)}
                disabled={submitting}
                placeholder="Ví dụ: 24"
                className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 font-mono text-sm text-[#0f172a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
              />
            </div>
          </div>

          <div className="space-y-3 rounded-xl border border-border bg-neutral/60 p-3.5">
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-xs font-semibold text-on-surface">
                <TrendingUp className="h-3.5 w-3.5 text-secondary" aria-hidden="true" />
                <span>Cấu trúc Giá gốc · Giá bán · Lợi nhuận</span>
              </div>
              {livePreview.isComplete ? (
                <Badge variant={previewBandMeta.variant} className="whitespace-nowrap">
                  {previewBandMeta.shortLabel}
                </Badge>
              ) : (
                <span className="text-[11px] text-text-muted">
                  Nhập cả 2 mức giá để tính lãi gộp
                </span>
              )}
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="product-cost-price"
                  className="mb-1.5 block text-xs font-medium text-[#334155]"
                >
                  Giá gốc (VND)
                </label>
                <input
                  id="product-cost-price"
                  type="text"
                  inputMode="decimal"
                  value={costPrice}
                  onChange={(event) => {
                    setCostPrice(event.target.value);
                    setConfirmBelowCost(false);
                  }}
                  disabled={submitting}
                  placeholder="Ví dụ: 120000"
                  className="w-full rounded-lg border border-[#cbd5e1] bg-white px-3 py-2 font-mono text-sm text-[#0f172a] placeholder:font-sans focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
                />
              </div>

              <div>
                <label
                  htmlFor="product-selling-price"
                  className="mb-1.5 block text-xs font-medium text-[#334155]"
                >
                  Giá bán (VND)
                </label>
                <input
                  id="product-selling-price"
                  type="text"
                  inputMode="decimal"
                  value={sellingPrice}
                  onChange={(event) => {
                    setSellingPrice(event.target.value);
                    setConfirmBelowCost(false);
                  }}
                  disabled={submitting}
                  placeholder="Ví dụ: 185000"
                  className="w-full rounded-lg border border-[#cbd5e1] bg-white px-3 py-2 font-mono text-sm text-[#0f172a] placeholder:font-sans focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
                />
              </div>
            </div>

            <div
              data-testid="live-margin-preview"
              className={cn(
                "grid grid-cols-1 gap-2 rounded-lg border p-3 sm:grid-cols-3",
                livePreview.isLoss
                  ? "border-danger-border bg-danger-bg/60"
                  : livePreview.isComplete
                    ? "border-[#99F6E4] bg-white"
                    : "border-border bg-white/80",
              )}
            >
              <div>
                <p className="text-[11px] font-medium text-text-muted">Lãi gộp / SP</p>
                <p
                  className={cn(
                    "mt-0.5 font-mono text-sm font-bold tabular-nums",
                    livePreview.isLoss
                      ? "text-danger-text"
                      : livePreview.isComplete && (livePreview.unitProfit ?? 0) > 0
                        ? "text-secondary"
                        : "text-on-surface",
                  )}
                >
                  {livePreview.isComplete
                    ? formatSignedVndVi(livePreview.unitProfit)
                    : "—"}
                </p>
              </div>

              <div>
                <p className="text-[11px] font-medium text-text-muted">Biên lãi gộp</p>
                <p
                  className={cn(
                    "mt-0.5 font-mono text-sm font-bold tabular-nums",
                    livePreview.isLoss
                      ? "text-danger-text"
                      : livePreview.marginBand === "LOW_MARGIN"
                        ? "text-warning-text"
                        : livePreview.isComplete
                          ? "text-secondary"
                          : "text-on-surface",
                  )}
                >
                  {livePreview.isComplete
                    ? formatMarginPctVi(livePreview.grossMarginPct)
                    : "—"}
                </p>
              </div>

              <div>
                <p className="text-[11px] font-medium text-text-muted">Lãi trên giá gốc</p>
                <p className="mt-0.5 font-mono text-sm font-semibold text-on-surface tabular-nums">
                  {livePreview.isComplete
                    ? formatMarginPctVi(livePreview.markupPct)
                    : "—"}
                </p>
              </div>
            </div>

            {livePreview.isLoss ? (
              <div
                role="alert"
                data-testid="below-cost-warning"
                className="rounded-lg border border-danger-border bg-danger-bg p-3 text-xs text-danger-text"
              >
                <div className="flex items-start gap-2">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <div className="space-y-1">
                    <p className="font-semibold">
                      Cảnh báo: Giá bán đang thấp hơn giá gốc
                    </p>
                    <p className="leading-relaxed">
                      Mỗi đơn vị bán ra ước tính lỗ gộp{" "}
                      <span className="font-mono font-semibold">
                        {formatSignedVndVi(livePreview.unitProfit)}
                      </span>{" "}
                      ({formatMarginPctVi(livePreview.grossMarginPct)}). Chỉ lưu khi bạn chủ động xả tồn hoặc chạy khuyến mãi.
                    </p>
                  </div>
                </div>
                <label className="mt-2.5 flex cursor-pointer items-center gap-2 rounded-md border border-danger-border/70 bg-white px-2.5 py-2 font-semibold text-on-surface">
                  <input
                    type="checkbox"
                    data-testid="confirm-below-cost-checkbox"
                    checked={confirmBelowCost}
                    onChange={(event) => {
                      setConfirmBelowCost(event.target.checked);
                      if (event.target.checked) {
                        setErrorMessage("");
                      }
                    }}
                    disabled={submitting}
                    className="h-4 w-4 rounded border-danger-border text-danger-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-danger-text"
                  />
                  <span>Tôi xác nhận đặt giá bán thấp hơn giá gốc</span>
                </label>
              </div>
            ) : null}
          </div>

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
            <div>
              <label
                htmlFor="product-reorder-point"
                className="mb-1.5 block text-xs font-medium text-[#334155]"
              >
                Mức cảnh báo tồn
              </label>
              <input
                id="product-reorder-point"
                type="text"
                inputMode="numeric"
                value={reorderPoint}
                onChange={(event) => setReorderPoint(event.target.value)}
                disabled={submitting}
                placeholder="Tùy chọn"
                className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 font-mono text-sm text-[#0f172a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
              />
            </div>

            <div>
              <label
                htmlFor="product-status-select"
                className="mb-1.5 block text-xs font-medium text-[#334155]"
              >
                Trạng thái kinh doanh
              </label>
              <select
                id="product-status-select"
                value={status}
                onChange={(event) => setStatus(event.target.value as ProductStatus)}
                disabled={submitting}
                className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 text-sm text-[#0f172a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
              >
                <option value="ACTIVE">Đang bán</option>
                <option value="INACTIVE">Ngừng bán</option>
              </select>
            </div>

            {mode === "create" ? (
              <div>
                <label
                  htmlFor="product-initial-stock"
                  className="mb-1.5 block text-xs font-medium text-[#334155]"
                >
                  Tồn kho ban đầu
                </label>
                <input
                  id="product-initial-stock"
                  type="text"
                  inputMode="numeric"
                  value={initialStock}
                  onChange={(event) => setInitialStock(event.target.value)}
                  disabled={submitting}
                  className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 font-mono text-sm text-[#0f172a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
                />
              </div>
            ) : null}
          </div>

          {mode === "create" && Number(initialStock || "0") > 0 ? (
            <div>
              <label
                htmlFor="product-initial-reason"
                className="mb-1.5 block text-xs font-medium text-[#334155]"
              >
                Ghi chú tồn kho ban đầu
              </label>
              <input
                id="product-initial-reason"
                type="text"
                value={initialReason}
                onChange={(event) => setInitialReason(event.target.value)}
                disabled={submitting}
                placeholder="Ví dụ: Kiểm kê khai báo ban đầu"
                className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 text-sm text-[#0f172a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
              />
            </div>
          ) : null}

          {mode === "edit" ? (
            <div>
              <label
                htmlFor="product-price-change-reason"
                className="mb-1.5 block text-xs font-medium text-[#334155]"
              >
                Lý do điều chỉnh giá (nếu có đổi giá)
              </label>
              <input
                id="product-price-change-reason"
                type="text"
                value={priceChangeReason}
                onChange={(event) => setPriceChangeReason(event.target.value)}
                disabled={submitting}
                placeholder="Ví dụ: Cập nhật bảng giá tháng 11"
                className="w-full rounded-lg border border-[#e2e8f0] bg-white px-3 py-2 text-sm text-[#0f172a] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#1e40af]"
              />
            </div>
          ) : null}

          {errorMessage ? (
            <div
              role="alert"
              className="rounded-lg border border-[#fecaca] bg-[#fef2f2] px-3 py-2 text-sm text-[#b91c1c]"
            >
              {errorMessage}
            </div>
          ) : null}

          <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[#e2e8f0] pt-4">
            <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>
              Hủy
            </Button>
            <Button type="submit" disabled={submitting || requiresLossConfirmation}>
              {submitting ? (
                <>
                  <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                  Đang lưu...
                </>
              ) : mode === "create" ? (
                "Thêm sản phẩm"
              ) : (
                "Lưu thay đổi"
              )}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
