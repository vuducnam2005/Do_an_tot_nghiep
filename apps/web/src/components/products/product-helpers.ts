import type {
  AdjustmentType,
  AttentionReason,
  InventoryRowAction,
  ManualAdjustmentType,
  PriceAuditField,
  PriceListScopeType,
  ProductRowAction,
  ProductStatus,
} from "@/types/products";

const vndFormatter = new Intl.NumberFormat("vi-VN", {
  maximumFractionDigits: 2,
});

export function formatCatalogPriceVi(amount: string | null | undefined): string {
  if (amount === null || amount === undefined || amount.trim() === "") {
    return "Chưa khai báo";
  }
  const numeric = Number(amount);
  if (!Number.isFinite(numeric)) {
    return "Chưa khai báo";
  }
  return `${vndFormatter.format(numeric)} ₫`;
}

export function getProductStatusMeta(status: ProductStatus): {
  label: string;
  variant: "success" | "neutral";
} {
  if (status === "ACTIVE") {
    return { label: "Đang bán", variant: "success" };
  }
  return { label: "Ngừng bán", variant: "neutral" };
}

export function getAttentionReasonMeta(reason: AttentionReason): {
  label: string;
  variant: "danger" | "warning" | "neutral";
} {
  switch (reason) {
    case "OUT_OF_STOCK":
      return { label: "Hết hàng", variant: "danger" };
    case "LOW_STOCK":
      return { label: "Sắp hết hàng", variant: "warning" };
    case "MISSING_SELLING_PRICE":
      return { label: "Chưa có giá bán", variant: "warning" };
    case "MISSING_COST_PRICE":
      return { label: "Chưa có giá vốn", variant: "neutral" };
  }
}

export function getAdjustmentTypeLabel(type: AdjustmentType): string {
  switch (type) {
    case "INITIAL_IMPORT":
      return "Nhập tồn ban đầu";
    case "RESTOCK":
      return "Nhập thêm hàng";
    case "CORRECTION":
      return "Điều chỉnh số liệu";
    case "DAMAGE_LOSS":
      return "Hao hụt / hỏng";
    case "STOCKTAKE":
      return "Kiểm kê định kỳ";
    case "IMPORT_SYNC":
      return "Đồng bộ từ tệp";
    case "SNAPSHOT_IMPORT":
      return "Cập nhật từ tệp tồn kho";
  }
}

export const MANUAL_ADJUSTMENT_OPTIONS: readonly {
  value: ManualAdjustmentType;
  label: string;
}[] = [
  { value: "RESTOCK", label: "Nhập thêm hàng" },
  { value: "STOCKTAKE", label: "Kiểm kê định kỳ" },
  { value: "DAMAGE_LOSS", label: "Hao hụt / hỏng" },
  { value: "CORRECTION", label: "Điều chỉnh số liệu" },
] as const;

export function getProductRowActionMeta(action: ProductRowAction): {
  label: string;
  variant: "success" | "teal" | "neutral" | "danger";
} {
  switch (action) {
    case "NEW":
      return { label: "Sản phẩm mới", variant: "success" };
    case "REPAIR_UPDATE":
      return { label: "Bổ sung thông tin thiếu", variant: "teal" };
    case "DUPLICATE_SKIP":
      return { label: "Trùng danh mục (bỏ qua)", variant: "neutral" };
    case "CONFLICT":
      return { label: "Xung đột thông tin", variant: "danger" };
  }
}

export function getInventoryRowActionMeta(action: InventoryRowAction): {
  label: string;
  variant: "success" | "teal" | "neutral" | "danger";
} {
  switch (action) {
    case "NEW_SNAPSHOT":
      return { label: "Mốc tồn mới", variant: "success" };
    case "UPDATE_SNAPSHOT":
      return { label: "Cập nhật tồn kho", variant: "teal" };
    case "DUPLICATE_SKIP":
      return { label: "Trùng mốc (bỏ qua)", variant: "neutral" };
    case "CONFLICT":
      return { label: "Xung đột dữ liệu", variant: "danger" };
  }
}

const EXTERNAL_ID_PATTERN = /^[A-Za-z0-9._:-]{1,128}$/;

export function validateProductFormValues(input: {
  mode: "create" | "edit";
  externalProductId: string;
  productName: string;
  category: string;
  sellingPrice: string;
  costPrice: string;
  reorderPoint: string;
  initialStock: string;
  unitConversionFactor?: string;
}): string | null {
  if (input.mode === "create") {
    const extId = input.externalProductId.trim();
    if (!extId) {
      return "Vui lòng nhập mã sản phẩm.";
    }
    if (!EXTERNAL_ID_PATTERN.test(extId)) {
      return "Mã sản phẩm chỉ dùng chữ không dấu, số và các ký tự -, _, ., : (tối đa 128 ký tự).";
    }
  }

  const name = input.productName.trim();
  if (name.length < 2 || name.length > 255) {
    return "Tên sản phẩm cần từ 2 đến 255 ký tự.";
  }

  const category = input.category.trim();
  if (!category || category.length > 120) {
    return "Danh mục cần từ 1 đến 120 ký tự.";
  }

  for (const [label, raw] of [
    ["Giá bán", input.sellingPrice],
    ["Giá vốn", input.costPrice],
  ] as const) {
    const trimmed = raw.trim();
    if (!trimmed) {
      continue;
    }
    if (!/^\d+(\.\d{1,2})?$/.test(trimmed)) {
      return `${label} phải là số không âm và tối đa 2 chữ số thập phân.`;
    }
    const num = Number(trimmed);
    if (!Number.isFinite(num) || num < 0) {
      return `${label} không hợp lệ.`;
    }
  }

  const reorderRaw = input.reorderPoint.trim();
  if (reorderRaw) {
    if (!/^\d+$/.test(reorderRaw) || Number(reorderRaw) > 1_000_000) {
      return "Ngưỡng tồn tối thiểu phải là số nguyên từ 0 đến 1.000.000.";
    }
  }

  if (input.mode === "create") {
    const stockRaw = input.initialStock.trim();
    if (stockRaw && (!/^\d+$/.test(stockRaw) || Number(stockRaw) > 1_000_000)) {
      return "Tồn kho ban đầu phải là số nguyên từ 0 đến 1.000.000.";
    }
  }

  const convRaw = input.unitConversionFactor?.trim() ?? "";
  if (convRaw) {
    if (!/^\d+(\.\d{1,4})?$/.test(convRaw)) {
      return "Hệ số quy đổi đơn vị phải là số dương tối đa 4 chữ số thập phân.";
    }
    const convNum = Number(convRaw);
    if (!Number.isFinite(convNum) || convNum <= 0 || convNum > 1_000_000) {
      return "Hệ số quy đổi đơn vị phải lớn hơn 0.";
    }
  }

  return null;
}

export function getPriceAuditFieldLabel(field: PriceAuditField): string {
  switch (field) {
    case "BASE_SELLING_PRICE":
      return "Giá bán niêm yết";
    case "BASE_COST_PRICE":
      return "Giá vốn danh mục";
    case "VARIANT_SELLING_PRICE":
      return "Giá bán biến thể";
    case "VARIANT_COST_PRICE":
      return "Giá vốn biến thể";
    case "PRICE_LIST_UNIT_PRICE":
      return "Đơn giá bảng giá";
  }
}

export function getPriceListScopeLabel(
  scope: PriceListScopeType,
  channel?: string | null,
  locationName?: string | null,
): string {
  if (scope === "GLOBAL") {
    return "Toàn hệ thống";
  }
  if (scope === "CHANNEL") {
    return channel ? `Kênh: ${channel}` : "Theo kênh bán hàng";
  }
  return locationName ? `Đơn vị: ${locationName}` : "Theo đơn vị";
}

export function validateStockAdjustmentValues(input: {
  currentStock: number;
  deltaRaw: string;
  reason: string;
}): string | null {
  const deltaText = input.deltaRaw.trim();
  if (!/^[+-]?\d+$/.test(deltaText)) {
    return "Số lượng điều chỉnh phải là số nguyên (ví dụ +10 hoặc -2).";
  }
  const delta = Number(deltaText);
  if (!Number.isSafeInteger(delta) || delta === 0) {
    return "Số lượng điều chỉnh phải khác 0.";
  }
  if (Math.abs(delta) > 1_000_000) {
    return "Số lượng điều chỉnh vượt quá giới hạn cho phép.";
  }
  if (input.currentStock + delta < 0) {
    return "Số lượng tồn kho sau điều chỉnh không thể nhỏ hơn 0.";
  }
  const cleanReason = input.reason.trim();
  if (cleanReason.length < 3 || cleanReason.length > 500) {
    return "Vui lòng nhập lý do điều chỉnh từ 3 đến 500 ký tự.";
  }
  return null;
}

export function formatCatalogActionError(error: unknown, fallback: string): string {
  if (error && typeof error === "object" && "errorCode" in error) {
    const code = (error as { errorCode?: unknown }).errorCode;
    if (code === "PRODUCT_NOT_FOUND") {
      return "Không tìm thấy sản phẩm yêu cầu.";
    }
    if (code === "PRODUCT_CONFLICT") {
      return "Dữ liệu trùng hoặc xung đột khoảng hiệu lực với danh mục hiện có.";
    }
    if (code === "LOCATION_ACCESS_DENIED") {
      return "Tài khoản không có quyền thao tác với đơn vị hoặc kênh bán hàng này.";
    }
    if (code === "INSUFFICIENT_STOCK") {
      return "Số lượng tồn kho sau điều chỉnh không thể nhỏ hơn 0.";
    }
    if (code === "PRODUCT_IMPORT_CONFLICT") {
      return "Dữ liệu tải lên đang xung đột với danh mục hiện có.";
    }
    if (code === "ROLE_PERMISSION_DENIED" || code === "ADMIN_REQUIRED") {
      return "Bạn không có quyền thực hiện thao tác chỉnh sửa này.";
    }
  }
  if (
    error instanceof Error &&
    error.message &&
    !/[A-Z0-9_]{6,}|\bHTTP\s*\d{3}\b/i.test(error.message) &&
    !/[A-Z][a-z]+(?:SQL|API|DB)/.test(error.message)
  ) {
    return error.message;
  }
  return fallback;
}
