"use client";

import { useMemo, useRef, useState, type FormEvent } from "react";
import { AlertTriangle, Image as ImageIcon, Loader2, TrendingUp, X } from "lucide-react";
import {
  computeLiveProductMarginPreview,
  formatCatalogActionError,
  formatMarginPctVi,
  formatSignedVndVi,
  getMarginBandMeta,
  getPackConfigErrors,
  getPhotoStatusNote,
  validateProductFormValues,
} from "@/components/products/product-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { useDialogA11y } from "@/lib/a11y/use-dialog-a11y";
import { createProductItem, updateProductItem } from "@/lib/api/client";
import { cn } from "@/lib/utils";
import type { ProductStatus, ProductSummaryItem } from "@/types/products";

/** Stable, so it runs when the block appears and not on every keystroke. */
const bringIntoView = (block: HTMLDivElement | null) => block?.scrollIntoView({ block: "center" });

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
  canViewCost?: boolean;
  onClose: () => void;
  onSaved: (saved: ProductSummaryItem, message: string) => void;
}

export function ProductFormModal({
  mode,
  product,
  prefill,
  categories,
  canViewCost = true,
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
  const [brandName, setBrandName] = useState(isEdit ? (product.brand_name ?? "") : "");
  const [barcode, setBarcode] = useState(isEdit ? (product.barcode ?? "") : "");
  const [category, setCategory] = useState(
    isEdit ? product.category : (prefill?.category ?? ""),
  );
  const [packSpec, setPackSpec] = useState(isEdit ? (product.pack_spec ?? "") : "");
  const [unit, setUnit] = useState(isEdit ? (product.unit ?? "") : "");
  // Set when the server says the product already has stock or transactions, so a new unit name must mean the same thing.
  const [askRename, setAskRename] = useState(false);
  const [renameConfirmed, setRenameConfirmed] = useState(false);
  const [renameReason, setRenameReason] = useState("");
  const [purchaseUnit, setPurchaseUnit] = useState(
    isEdit ? (product.purchase_unit ?? "") : "",
  );
  const [unitConversionFactor, setUnitConversionFactor] = useState(
    isEdit ? (product.unit_conversion_factor ?? "1") : "1",
  );
  const [sellingPrice, setSellingPrice] = useState(
    isEdit ? (product.selling_price ?? "") : (prefill?.sellingPrice ?? ""),
  );
  const [costPrice, setCostPrice] = useState(
    isEdit && canViewCost ? (product.cost_price ?? "") : "",
  );
  const [reorderPoint, setReorderPoint] = useState(
    isEdit && product.reorder_point !== null ? String(product.reorder_point) : "",
  );
  const [expiryRequired, setExpiryRequired] = useState(
    isEdit ? Boolean(product.expiry_required) : false,
  );
  const initialStock = isEdit ? String(product.on_hand_quantity) : "0";
  const [priceChangeReason, setPriceChangeReason] = useState("");
  const [status, setStatus] = useState<ProductStatus>(isEdit ? product.status : "ACTIVE");
  const [confirmBelowCost, setConfirmBelowCost] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState("");
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const dialogRef = useRef<HTMLDivElement | null>(null);
  useDialogA11y(true, onClose, dialogRef);

  const livePreview = useMemo(
    () =>
      canViewCost
        ? computeLiveProductMarginPreview(sellingPrice, costPrice)
        : computeLiveProductMarginPreview(sellingPrice, ""),
    [canViewCost, sellingPrice, costPrice],
  );
  const unitLabel = unit.trim().toLowerCase() || "đơn vị bán";
  const purchaseUnitLabel = purchaseUnit.trim().toLowerCase();
  // A pack sold under its own code (for example "Thùng 24 chai") has its own price and stock;
  // its number only describes what is inside and never multiplies the price or the stock.
  const isPackSku = !purchaseUnitLabel && Number(unitConversionFactor.trim() || "1") > 1;
  const previewBandMeta = getMarginBandMeta(livePreview.marginBand);
  const oldUnit = isEdit ? (product.unit ?? "").trim() : "";
  const newUnit = unit.trim();
  const isCostAtOrAboveSelling =
    canViewCost &&
    livePreview.isComplete &&
    (livePreview.isLoss || (livePreview.unitProfit ?? 1) <= 0);
  const suggestedSellingPrice = useMemo(() => {
    const costNum = Number(costPrice.trim());
    if (!Number.isFinite(costNum) || costNum <= 0) return null;
    const raw = costNum / 0.76;
    const step = raw >= 20000 ? 500 : 100;
    const rounded = Math.ceil(raw / step) * step;
    return rounded > costNum ? rounded : costNum + step;
  }, [costPrice]);
  const requiresLossConfirmation = isCostAtOrAboveSelling && !confirmBelowCost;

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (submitting) {
      return;
    }

    const nextFieldErrors: Record<string, string> = {};
    if (productName.trim().length < 2) {
      nextFieldErrors.productName = "Tên sản phẩm cần tối thiểu 2 ký tự.";
    }
    if (!category.trim()) {
      nextFieldErrors.category = "Vui lòng chọn hoặc nhập nhóm hàng.";
    }
    if (barcode.trim() && barcode.trim().length < 4) {
      nextFieldErrors.barcode = "Mã vạch cần tối thiểu 4 ký tự (hoặc để trống).";
    }
    const packErrors = getPackConfigErrors({
      packUnit: purchaseUnit,
      baseUnit: unit,
      factor: unitConversionFactor,
    });
    if (packErrors.factor) {
      nextFieldErrors.unitConversionFactor = packErrors.factor;
    }
    if (packErrors.packUnit && purchaseUnit.trim()) {
      nextFieldErrors.purchaseUnit = packErrors.packUnit;
    }
    for (const [field, value] of [
      ["sellingPrice", sellingPrice],
      ["costPrice", canViewCost ? costPrice : ""],
    ] as const) {
      if (value.trim() && !/^\d+(\.\d{1,2})?$/.test(value.trim())) {
        nextFieldErrors[field] = "Nhập số tiền không âm, ví dụ 35000.";
      }
    }
    if (reorderPoint.trim() && !/^\d+$/.test(reorderPoint.trim())) {
      nextFieldErrors.reorderPoint = "Nhập số nguyên từ 0 trở lên.";
    }

    const validationError = validateProductFormValues({
      mode,
      externalProductId,
      productName,
      category,
      sellingPrice,
      costPrice: canViewCost ? costPrice : "",
      reorderPoint,
      initialStock,
      unitConversionFactor,
    });

    if (Object.keys(nextFieldErrors).length > 0 || validationError) {
      setFieldErrors(nextFieldErrors);
      setErrorMessage(
        Object.keys(nextFieldErrors).length > 0
          ? "Vui lòng kiểm tra các trường thông tin được đánh dấu."
          : (validationError ?? ""),
      );
      return;
    }
    if (isCostAtOrAboveSelling && !confirmBelowCost) {
      setErrorMessage(
        "Giá nhập đang cao hơn hoặc bằng giá bán hiện tại — vui lòng cập nhật giá bán hợp lý hoặc tích xác nhận chủ đích trước khi lưu.",
      );
      return;
    }

    if (askRename && !renameConfirmed) {
      setErrorMessage("");
      setFieldErrors({ unitRename: `Hãy xác nhận 1 ${oldUnit} bằng đúng 1 ${newUnit}, hoặc ghi lại đơn vị cũ.` });
      document.getElementById("product-unit-rename-confirm")?.focus();
      return;
    }
    if (askRename && renameReason.trim().length < 2) {
      setErrorMessage("");
      setFieldErrors({ unitRename: "Vui lòng nhập lý do đổi tên đơn vị (ít nhất 2 ký tự)." });
      document.getElementById("product-unit-rename-reason")?.focus();
      return;
    }

    setFieldErrors({});
    setSubmitting(true);
    setErrorMessage("");
    try {
      const normalizedSelling = sellingPrice.trim() || null;
      const normalizedCost = canViewCost ? costPrice.trim() || null : undefined;
      const normalizedReorder = reorderPoint.trim() ? Number(reorderPoint.trim()) : null;
      const normalizedUnit = unit.trim() || null;
      const normalizedPurchaseUnit = purchaseUnit.trim() || null;
      const normalizedConv = unitConversionFactor.trim() || "1";
      const normalizedBrand = brandName.trim() || null;
      const normalizedBarcode = barcode.trim() || null;
      const normalizedPack = packSpec.trim() || null;

      if (mode === "create") {
        const created = await createProductItem({
          external_product_id: externalProductId.trim() || null,
          product_name: productName.trim(),
          brand_name: normalizedBrand,
          barcode: normalizedBarcode,
          category: category.trim(),
          pack_spec: normalizedPack,
          unit: normalizedUnit,
          purchase_unit: normalizedPurchaseUnit,
          unit_conversion_factor: normalizedConv,
          selling_price: normalizedSelling,
          ...(canViewCost ? { cost_price: normalizedCost } : {}),
          currency: "VND",
          reorder_point: normalizedReorder,
          expiry_required: expiryRequired,
          status,
          initial_stock: 0,
          initial_stock_reason: null,
        });
        onSaved(created, `Đã thêm sản phẩm "${created.product_name}" (${created.product_code || created.external_product_id}).`);
        onClose();
      } else if (product) {
        const updated = await updateProductItem(product.product_id, {
          product_name: productName.trim(),
          brand_name: normalizedBrand,
          barcode: normalizedBarcode,
          category: category.trim(),
          pack_spec: normalizedPack,
          unit: normalizedUnit,
          purchase_unit: normalizedPurchaseUnit,
          unit_conversion_factor: normalizedConv,
          selling_price: normalizedSelling,
          ...(canViewCost ? { cost_price: normalizedCost } : {}),
          reorder_point: normalizedReorder,
          expiry_required: expiryRequired,
          status,
          price_change_reason: priceChangeReason.trim() || null,
          ...(askRename
            ? { confirmed_old_unit: oldUnit, unit_change_reason: renameReason.trim() }
            : {}),
        });
        onSaved(updated, `Đã cập nhật sản phẩm "${updated.product_name}".`);
        onClose();
      }
    } catch (error) {
      if ((error as { errorCode?: unknown } | null)?.errorCode === "UNIT_CHANGE_NEEDS_CONFIRMATION") {
        if (askRename) {
          setErrorMessage("Đơn vị của sản phẩm vừa được người khác đổi. Hãy đóng và mở lại sản phẩm để xem đơn vị mới.");
        } else {
          setAskRename(true);
        }
        return;
      }
      setErrorMessage(
        formatCatalogActionError(error, "Không thể lưu thông tin sản phẩm. Vui lòng thử lại."),
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/45 p-3 sm:p-4 backdrop-blur-[2px]"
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
        className="flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-xl focus:outline-none"
      >
        <div className="flex items-start justify-between gap-4 border-b border-border px-5 py-4">
          <div>
            <h2
              id="product-form-modal-title"
              className="text-lg font-semibold text-on-surface"
            >
              {mode === "create" ? "Thêm sản phẩm mới" : "Chỉnh sửa thông tin sản phẩm"}
            </h2>
            <p className="mt-0.5 text-xs text-text-secondary">
              {mode === "create"
                ? "Hệ thống tự cấp mã SP0001… liên tục. Tồn kho ban đầu mặc định là 0 và cập nhật qua chứng từ kho."
                : "Thay đổi giá hoặc tên chỉ áp dụng từ thời điểm hiện tại, không làm thay đổi lịch sử đơn hàng đã bán."}
            </p>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={onClose}
            aria-label="Đóng hộp thoại sản phẩm"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        <form onSubmit={handleSubmit} className="flex-1 space-y-5 overflow-y-auto px-5 py-4">
          {/* 1. Thông tin cơ bản */}
          <fieldset className="space-y-3 rounded-xl border border-border bg-surface p-3.5">
            <legend className="px-1 text-xs font-semibold text-on-surface">
              1. Thông tin cơ bản
            </legend>

            <div>
              <label
                htmlFor="product-name-input"
                className="mb-1 block text-xs font-medium text-text-secondary"
              >
                Tên sản phẩm *
              </label>
              <input
                id="product-name-input"
                type="text"
                value={productName}
                onChange={(event) => {
                  setProductName(event.target.value);
                  setFieldErrors((prev) => ({ ...prev, productName: "" }));
                }}
                disabled={submitting}
                placeholder="Ví dụ: Sữa tươi tiệt trùng ít đường 1L"
                className={cn(
                  "h-9 w-full rounded-lg border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  fieldErrors.productName ? "border-danger-border" : "border-border-strong",
                )}
              />
              {fieldErrors.productName ? (
                <p className="mt-1 text-xs text-danger-text">{fieldErrors.productName}</p>
              ) : null}
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label
                  htmlFor="product-external-id"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  {mode === "edit" ? "Mã sản phẩm" : "Mã tham chiếu (tùy chọn)"}
                </label>
                <input
                  id="product-external-id"
                  type="text"
                  value={
                    mode === "edit" && product
                      ? (product.product_code || product.external_product_id)
                      : externalProductId
                  }
                  onChange={(event) => setExternalProductId(event.target.value)}
                  disabled={mode === "edit" || submitting}
                  placeholder="Tự cấp SP0001…"
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 font-mono text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:bg-neutral disabled:text-text-muted"
                />
              </div>

              <div>
                <label
                  htmlFor="product-brand-input"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Thương hiệu
                </label>
                <input
                  id="product-brand-input"
                  type="text"
                  value={brandName}
                  onChange={(event) => setBrandName(event.target.value)}
                  disabled={submitting}
                  placeholder="Ví dụ: Vinamilk, TH True"
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>

              <div>
                <label
                  htmlFor="product-barcode-input"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Mã vạch
                </label>
                <input
                  id="product-barcode-input"
                  type="text"
                  value={barcode}
                  onChange={(event) => {
                    setBarcode(event.target.value);
                    setFieldErrors((prev) => ({ ...prev, barcode: "" }));
                  }}
                  disabled={submitting}
                  placeholder="VD: 8934673123456"
                  className={cn(
                    "h-9 w-full rounded-lg border bg-surface px-3 font-mono text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    fieldErrors.barcode ? "border-danger-border" : "border-border-strong",
                  )}
                />
                {fieldErrors.barcode ? (
                  <p className="mt-1 text-xs text-danger-text">{fieldErrors.barcode}</p>
                ) : null}
              </div>
            </div>
          </fieldset>

          {/* 2. Ảnh sản phẩm */}
          <fieldset className="rounded-xl border border-border bg-surface-subtle/60 p-3.5">
            <legend className="px-1 text-xs font-semibold text-on-surface">
              2. Ảnh sản phẩm
            </legend>
            <div className="flex items-center gap-3">
              <div className="flex h-14 w-14 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-border bg-surface p-1">
                {isEdit && product?.primary_thumbnail_url ? (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img
                    src={product.primary_thumbnail_url}
                    alt={product.primary_image_alt || product.product_name}
                    className="h-full w-full object-contain"
                  />
                ) : (
                  <ImageIcon className="h-5 w-5 text-text-muted" aria-hidden="true" />
                )}
              </div>
              <div className="text-xs text-text-secondary">
                {isEdit && product?.primary_thumbnail_url ? (
                  <p className="font-medium text-on-surface">
                    Sản phẩm đã có ảnh đại diện hiển thị trên danh mục, hóa đơn và trang bán hàng.
                  </p>
                ) : (
                  <p className="font-medium text-on-surface">
                    {(isEdit && getPhotoStatusNote(product?.photo_status)) || "Chưa có ảnh"} cho sản phẩm này.
                  </p>
                )}
                <p className="mt-0.5 text-text-muted">
                  Tải lên hoặc thay đổi bộ ảnh sản phẩm tại phân hệ Quản trị cửa hàng trực tuyến để đồng bộ toàn hệ thống.
                </p>
              </div>
            </div>
          </fieldset>

          {/* 3. Phân loại & Quy cách */}
          <fieldset className="space-y-3 rounded-xl border border-border bg-surface p-3.5">
            <legend className="px-1 text-xs font-semibold text-on-surface">
              3. Phân loại &amp; Quy cách đóng gói
            </legend>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="product-category-input"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Nhóm hàng / Danh mục *
                </label>
                <input
                  id="product-category-input"
                  type="text"
                  list="product-category-suggestions"
                  value={category}
                  onChange={(event) => {
                    setCategory(event.target.value);
                    setFieldErrors((prev) => ({ ...prev, category: "" }));
                  }}
                  disabled={submitting}
                  placeholder="Ví dụ: Sữa tươi, Đồ uống"
                  className={cn(
                    "h-9 w-full rounded-lg border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    fieldErrors.category ? "border-danger-border" : "border-border-strong",
                  )}
                />
                <datalist id="product-category-suggestions">
                  {categories.map((cat) => (
                    <option key={cat} value={cat} />
                  ))}
                </datalist>
                {fieldErrors.category ? (
                  <p className="mt-1 text-xs text-danger-text">{fieldErrors.category}</p>
                ) : null}
              </div>

              <div>
                <label
                  htmlFor="product-pack-spec"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Quy cách đóng gói
                </label>
                <input
                  id="product-pack-spec"
                  type="text"
                  value={packSpec}
                  onChange={(event) => setPackSpec(event.target.value)}
                  disabled={submitting}
                  placeholder="Ví dụ: Hộp 1L · Lốc 4 hộp 180ml"
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>
            </div>

            {askRename ? (
              <div
                ref={bringIntoView}
                className="space-y-2 rounded-lg border border-warning-border bg-warning-bg p-3 text-xs text-warning-text"
                data-testid="unit-rename-confirmation"
              >
                <p role="status">
                  <strong>Chưa lưu.</strong> Sản phẩm đã có tồn kho hoặc giao dịch tính theo {oldUnit}. Số tồn và giá không được quy đổi, chỉ đổi
                  tên đơn vị. Nếu 1 {newUnit} gồm nhiều {oldUnit}, hãy giữ đơn vị cũ và thêm quy cách bán hoặc sản phẩm
                  mới.
                </p>
                <label className="flex items-start gap-2 font-medium">
                  <input
                    id="product-unit-rename-confirm"
                    type="checkbox"
                    autoFocus
                    checked={renameConfirmed}
                    onChange={(event) => setRenameConfirmed(event.target.checked)}
                    disabled={submitting}
                    className="mt-0.5 h-4 w-4"
                  />
                  <span>
                    Tôi xác nhận 1 {oldUnit} bằng đúng 1 {newUnit}
                  </span>
                </label>
                <label className="block font-medium">
                  Lý do đổi *
                  <input
                    id="product-unit-rename-reason"
                    type="text"
                    maxLength={200}
                    value={renameReason}
                    onChange={(event) => setRenameReason(event.target.value)}
                    disabled={submitting}
                    placeholder="VD: Gõ sai tên đơn vị lúc tạo"
                    className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </label>
                {fieldErrors.unitRename ? (
                  <p role="alert" className="font-medium text-danger-text">
                    {fieldErrors.unitRename}
                  </p>
                ) : null}
              </div>
            ) : null}
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label
                  htmlFor="product-selling-unit"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Đơn vị bán &amp; tồn kho
                </label>
                <input
                  id="product-selling-unit"
                  type="text"
                  value={unit}
                  onChange={(event) => {
                    setUnit(event.target.value);
                    setAskRename(false);
                    setRenameConfirmed(false);
                    setFieldErrors((prev) => ({ ...prev, unitRename: "" }));
                  }}
                  disabled={submitting}
                  placeholder="hộp, chai, lon, gói"
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>

              <div>
                <label
                  htmlFor="product-purchase-unit"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Đơn vị nhập mua
                </label>
                <input
                  id="product-purchase-unit"
                  type="text"
                  value={purchaseUnit}
                  onChange={(event) => {
                    setPurchaseUnit(event.target.value);
                    setFieldErrors((prev) => ({ ...prev, purchaseUnit: "", unitConversionFactor: "" }));
                  }}
                  disabled={submitting}
                  placeholder="Bỏ trống nếu nhập theo đơn vị bán"
                  aria-invalid={Boolean(fieldErrors.purchaseUnit)}
                  className={cn(
                    "h-9 w-full rounded-lg border bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    fieldErrors.purchaseUnit ? "border-danger-border" : "border-border-strong",
                  )}
                />
                {fieldErrors.purchaseUnit ? (
                  <p className="mt-1 text-xs text-danger-text">{fieldErrors.purchaseUnit}</p>
                ) : null}
              </div>

              <div>
                <label
                  htmlFor="product-unit-conversion"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  {purchaseUnitLabel
                    ? `Số ${unitLabel} trong 1 ${purchaseUnitLabel}`
                    : "Số lượng bên trong quy cách"}
                </label>
                <input
                  id="product-unit-conversion"
                  type="text"
                  inputMode="numeric"
                  value={unitConversionFactor}
                  onChange={(event) => {
                    setUnitConversionFactor(event.target.value);
                    setFieldErrors((prev) => ({ ...prev, purchaseUnit: "", unitConversionFactor: "" }));
                  }}
                  disabled={submitting}
                  placeholder="1"
                  aria-invalid={Boolean(fieldErrors.unitConversionFactor)}
                  className={cn(
                    "h-9 w-full rounded-lg border bg-surface px-3 font-mono text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    fieldErrors.unitConversionFactor ? "border-danger-border" : "border-border-strong",
                  )}
                />
                {fieldErrors.unitConversionFactor ? (
                  <p className="mt-1 text-xs text-danger-text">{fieldErrors.unitConversionFactor}</p>
                ) : null}
              </div>
            </div>

            <p className="text-[11px] text-text-secondary">
              {purchaseUnitLabel ? (
                <>
                  Khi nhập hàng, <strong>1 {purchaseUnitLabel}</strong> cộng{" "}
                  <strong className="text-on-surface">
                    {unitConversionFactor.trim() || "1"} {unitLabel}
                  </strong>{" "}
                  vào tồn kho. Số này không dùng để tính giá bán.
                </>
              ) : isPackSku ? (
                <>
                  Mã này là một quy cách riêng: giá bán và tồn kho đều tính theo 1 {unitLabel}. Số{" "}
                  {unitConversionFactor.trim()} chỉ cho biết bên trong có bao nhiêu sản phẩm lẻ.
                </>
              ) : (
                <>Giá bán và tồn kho tính theo từng {unitLabel}.</>
              )}
            </p>
          </fieldset>

          {/* 4. Giá bán & Biên lãi */}
          <fieldset className="space-y-3 rounded-xl border border-border bg-neutral/50 p-3.5">
            <legend className="px-1 text-xs font-semibold text-on-surface">
              4. Giá bán{canViewCost ? " & Giá vốn tham chiếu" : ""}
            </legend>
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5 text-xs font-medium text-text-secondary">
                <TrendingUp className="h-3.5 w-3.5 text-secondary" aria-hidden="true" />
                <span>Áp dụng cho giao dịch mới tại quầy &amp; cửa hàng trực tuyến theo chính sách giá</span>
              </div>
              {canViewCost && livePreview.isComplete ? (
                <Badge variant={previewBandMeta.variant} className="whitespace-nowrap">
                  {previewBandMeta.shortLabel}
                </Badge>
              ) : null}
            </div>

            <div className={cn("grid grid-cols-1 gap-3", canViewCost ? "sm:grid-cols-2" : "")}>
              <div>
                <label
                  htmlFor="product-selling-price"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Giá bán của 1 {unitLabel} (VND)
                </label>
                <input
                  id="product-selling-price"
                  type="text"
                  inputMode="decimal"
                  value={sellingPrice}
                  onChange={(event) => {
                    setSellingPrice(event.target.value);
                    setConfirmBelowCost(false);
                    setFieldErrors((prev) => ({ ...prev, sellingPrice: "" }));
                  }}
                  disabled={submitting}
                  placeholder="Ví dụ: 35000"
                  aria-invalid={Boolean(fieldErrors.sellingPrice)}
                  className={cn(
                    "h-9 w-full rounded-lg border bg-surface px-3 font-mono text-sm text-on-surface placeholder:font-sans focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    fieldErrors.sellingPrice ? "border-danger-border" : "border-border-strong",
                  )}
                />
                {fieldErrors.sellingPrice ? (
                  <p className="mt-1 text-xs text-danger-text">{fieldErrors.sellingPrice}</p>
                ) : sellingPrice.trim() === "" ? (
                  <p className="mt-1 text-xs text-warning-text">Chưa có giá thì sản phẩm chưa bán được.</p>
                ) : null}
              </div>

              {canViewCost ? (
                <div>
                  <label
                    htmlFor="product-cost-price"
                    className="mb-1 block text-xs font-medium text-text-secondary"
                  >
                    Giá vốn của 1 {unitLabel} (VND)
                  </label>
                  <input
                    id="product-cost-price"
                    type="text"
                    inputMode="decimal"
                    value={costPrice}
                    onChange={(event) => {
                      setCostPrice(event.target.value);
                      setConfirmBelowCost(false);
                      setFieldErrors((prev) => ({ ...prev, costPrice: "" }));
                    }}
                    disabled={submitting}
                    placeholder="Ví dụ: 24000"
                    aria-invalid={Boolean(fieldErrors.costPrice)}
                    className={cn(
                      "h-9 w-full rounded-lg border bg-surface px-3 font-mono text-sm text-on-surface placeholder:font-sans focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      fieldErrors.costPrice ? "border-danger-border" : "border-border-strong",
                    )}
                  />
                  {fieldErrors.costPrice ? (
                    <p className="mt-1 text-xs text-danger-text">{fieldErrors.costPrice}</p>
                  ) : null}
                </div>
              ) : null}
            </div>

            <p className="text-[11px] text-text-secondary">
              {mode === "edit" && (product?.variants_count ?? 0) > 0
                ? `Đây là giá của 1 ${unitLabel}. Giá lốc, thùng khai báo riêng ở mục “Quy cách & biến thể bán” trong chi tiết sản phẩm; hệ thống không tự nhân giá.`
                : "Nếu bán thêm lốc hoặc thùng, hãy khai báo giá riêng cho từng quy cách trong chi tiết sản phẩm; hệ thống không tự nhân giá."}
            </p>

            {canViewCost ? (
              <>
                <div
                  data-testid="live-margin-preview"
                  className={cn(
                    "grid grid-cols-1 gap-2 rounded-lg border p-2.5 sm:grid-cols-3",
                    livePreview.isLoss
                      ? "border-danger-border bg-danger-bg/60"
                      : livePreview.isComplete
                        ? "border-secondary/30 bg-surface"
                        : "border-border bg-surface/80",
                  )}
                >
                  <div>
                    <p className="text-[11px] text-text-muted">Lãi gộp / {unitLabel}</p>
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
                    <p className="text-[11px] text-text-muted">Biên lãi gộp</p>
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
                    <p className="text-[11px] text-text-muted">Lãi trên giá vốn</p>
                    <p className="mt-0.5 font-mono text-sm font-semibold text-on-surface tabular-nums">
                      {livePreview.isComplete
                        ? formatMarginPctVi(livePreview.markupPct)
                        : "—"}
                    </p>
                  </div>
                </div>

                {isCostAtOrAboveSelling ? (
                  <div
                    role="alert"
                    data-testid="below-cost-warning"
                    className="rounded-lg border border-danger-border bg-danger-bg p-3 text-xs text-danger-text"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div className="flex items-start gap-2">
                        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                        <div>
                          <p className="font-semibold">
                            Cảnh báo: Giá nhập đang cao hơn hoặc bằng giá bán hiện tại — sẽ gây lỗ nếu không tăng giá bán!
                          </p>
                          <p className="mt-0.5">
                            Chênh lệch hiện tại:{" "}
                            <strong className="font-mono">
                              {formatSignedVndVi(livePreview.unitProfit)}
                            </strong>{" "}
                            ({formatMarginPctVi(livePreview.grossMarginPct)}) mỗi {unitLabel}.
                          </p>
                        </div>
                      </div>
                      {suggestedSellingPrice ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          className="h-8 border-danger-border bg-surface text-xs font-semibold text-on-surface hover:bg-neutral"
                          onClick={() => {
                            setSellingPrice(String(suggestedSellingPrice));
                            setConfirmBelowCost(false);
                            setErrorMessage("");
                          }}
                        >
                          Áp dụng giá bán gợi ý ({suggestedSellingPrice.toLocaleString("vi-VN")} ₫)
                        </Button>
                      ) : null}
                    </div>
                    <label className="mt-2 flex cursor-pointer items-center gap-2 rounded-md border border-danger-border/70 bg-surface px-2.5 py-1.5 font-semibold text-on-surface">
                      <input
                        type="checkbox"
                        data-testid="confirm-below-cost-checkbox"
                        checked={confirmBelowCost}
                        onChange={(event) => {
                          setConfirmBelowCost(event.target.checked);
                          if (event.target.checked) setErrorMessage("");
                        }}
                        disabled={submitting}
                        className="h-4 w-4 rounded border-danger-border text-danger-text"
                      />
                      <span>Tôi xác nhận chủ đích đặt giá bán bằng hoặc thấp hơn giá nhập</span>
                    </label>
                  </div>
                ) : null}
              </>
            ) : null}

            {mode === "edit" ? (
              <div>
                <label
                  htmlFor="product-price-change-reason"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Lý do điều chỉnh giá (lưu nhật ký giá)
                </label>
                <input
                  id="product-price-change-reason"
                  type="text"
                  value={priceChangeReason}
                  onChange={(event) => setPriceChangeReason(event.target.value)}
                  disabled={submitting}
                  placeholder="Ví dụ: Điều chỉnh bảng giá tháng mới"
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>
            ) : null}
          </fieldset>

          {/* 5. Cấu hình kho & Trạng thái */}
          <fieldset className="space-y-3 rounded-xl border border-border bg-surface p-3.5">
            <legend className="px-1 text-xs font-semibold text-on-surface">
              5. Ngưỡng tồn kho &amp; Trạng thái kinh doanh
            </legend>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="product-reorder-point"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Ngưỡng cảnh báo sắp hết hàng
                </label>
                <input
                  id="product-reorder-point"
                  type="text"
                  inputMode="numeric"
                  value={reorderPoint}
                  onChange={(event) => {
                    setReorderPoint(event.target.value);
                    setFieldErrors((prev) => ({ ...prev, reorderPoint: "" }));
                  }}
                  disabled={submitting}
                  placeholder="Ví dụ: 15"
                  aria-invalid={Boolean(fieldErrors.reorderPoint)}
                  className={cn(
                    "h-9 w-full rounded-lg border bg-surface px-3 font-mono text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    fieldErrors.reorderPoint ? "border-danger-border" : "border-border-strong",
                  )}
                />
                {fieldErrors.reorderPoint ? (
                  <p className="mt-1 text-xs text-danger-text">{fieldErrors.reorderPoint}</p>
                ) : null}
              </div>

              <div>
                <label
                  htmlFor="product-status-select"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Trạng thái kinh doanh
                </label>
                <select
                  id="product-status-select"
                  value={status}
                  onChange={(event) => setStatus(event.target.value as ProductStatus)}
                  disabled={submitting}
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <option value="ACTIVE">Đang kinh doanh</option>
                  <option value="INACTIVE">Ngừng kinh doanh</option>
                </select>
              </div>

              <label className="flex items-start gap-2 text-sm text-on-surface sm:col-span-2">
                <input
                  type="checkbox"
                  checked={expiryRequired}
                  onChange={(event) => setExpiryRequired(event.target.checked)}
                  disabled={submitting}
                  className="mt-0.5 h-4 w-4 rounded border-border-strong text-primary focus-visible:ring-2 focus-visible:ring-primary"
                  data-testid="product-expiry-required"
                />
                <span>
                  Bắt buộc nhập lô và hạn dùng khi nhận hàng
                  <span className="block text-xs text-text-muted">
                    Phiếu nhận thiếu hạn dùng của sản phẩm này sẽ không được ghi sổ.
                  </span>
                </span>
              </label>
            </div>

            {status === "INACTIVE" ? (
              <p className="rounded-lg border border-warning-border bg-warning-bg/50 px-3 py-2 text-xs text-warning-text">
                Khi chuyển sang <strong>Ngừng kinh doanh</strong>, sản phẩm sẽ tự động ẩn khỏi cửa hàng trực tuyến; toàn bộ lịch sử đơn hàng và sổ kho vẫn được bảo toàn.
              </p>
            ) : null}

            <p className="text-[11px] text-text-muted">
              Biến động số lượng tồn kho được ghi nhận tập trung qua Phiếu nhập hàng, Kiểm kê hoặc Điều chuyển tại Sổ kho — không sửa trực tiếp số tổng tồn trên biểu mẫu danh mục.
            </p>
          </fieldset>

          {errorMessage ? (
            <div
              role="alert"
              className="rounded-lg border border-danger-border bg-danger-bg px-3.5 py-2.5 text-xs font-medium text-danger-text"
            >
              {errorMessage}
            </div>
          ) : null}
        </form>

        <div className="flex flex-wrap items-center justify-end gap-2 border-t border-border bg-surface-subtle/50 px-5 py-3.5">
          <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>
            Hủy
          </Button>
          <Button
            type="button"
            variant="primary"
            disabled={submitting || requiresLossConfirmation}
            onClick={(e) => {
              const form = e.currentTarget.closest("[role='dialog']")?.querySelector("form");
              if (form) form.requestSubmit();
            }}
          >
            {submitting ? (
              <>
                <Loader2 className="mr-2 h-4 w-4 animate-spin" aria-hidden="true" />
                Đang lưu...
              </>
            ) : mode === "create" ? (
              "Thêm sản phẩm"
            ) : (
              "Lưu thay đổi"
            )}
          </Button>
        </div>
      </div>
    </div>
  );
}
