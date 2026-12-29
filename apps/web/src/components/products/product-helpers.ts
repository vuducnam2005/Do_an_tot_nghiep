import type {
  MarginBand,
  PhotoStatus,
  PriceListScopeType,
  ProductRowAction,
  ProductStatus,
  EndPriceListItemResponse,
  PriceListItemEntry,
} from "@/types/products";

const vndFormatter = new Intl.NumberFormat("vi-VN", {
  maximumFractionDigits: 2,
});

const pctFormatter = new Intl.NumberFormat("vi-VN", {
  minimumFractionDigits: 1,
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

export function getPhotoStatusNote(status: PhotoStatus | undefined): string | null {
  if (status === "WRONG_PACK") {
    return "Chưa có ảnh đúng quy cách";
  }
  return status === "MISSING" ? "Chưa có ảnh" : null;
}

/** "1 thùng = 24 chai", or null when the pack is a single base unit. */
export function formatPackContent(
  packUnit: string | null | undefined,
  factor: string | number | null | undefined,
  baseUnit: string | null | undefined,
): string | null {
  const count = Number(factor ?? 1);
  if (!Number.isFinite(count) || count <= 1) {
    return null;
  }
  return `1 ${(packUnit?.trim() || "quy cách").toLowerCase()} = ${vndFormatter.format(count)} ${(baseUnit?.trim() || "đơn vị gốc").toLowerCase()}`;
}

/** Field-level messages for a pack: whole base units only, and a unit that is not the base unit. */
export function getPackConfigErrors(input: {
  packUnit: string;
  baseUnit: string;
  factor: string;
}): { packUnit?: string; factor?: string } {
  const raw = input.factor.trim() || "1";
  if (!/^\d+$/.test(raw) || Number(raw) < 1 || Number(raw) > 1_000_000) {
    return { factor: "Nhập số nguyên từ 1 trở lên, vì tồn kho tính theo từng đơn vị gốc." };
  }
  const normalize = (value: string) => value.trim().replace(/\s+/g, " ").toLowerCase();
  const packUnit = normalize(input.packUnit);
  if (Number(raw) > 1 && packUnit === normalize(input.baseUnit)) {
    return {
      packUnit: packUnit
        ? `Một ${packUnit} không thể bằng ${raw} ${packUnit}. Hãy đổi đơn vị hoặc để số lượng quy đổi là 1.`
        : "Nhập đơn vị của quy cách này, ví dụ lốc hoặc thùng.",
    };
  }
  return {};
}

export function formatSignedVndVi(
  amount: string | number | null | undefined,
  fallback = "—",
): string {
  if (amount === null || amount === undefined) {
    return fallback;
  }
  const raw = typeof amount === "number" ? amount : Number(amount.trim());
  if (!Number.isFinite(raw)) {
    return fallback;
  }
  if (raw > 0) {
    return `+${vndFormatter.format(raw)} ₫`;
  }
  if (raw < 0) {
    return `−${vndFormatter.format(Math.abs(raw))} ₫`;
  }
  return "0 ₫";
}

export function formatMarginPctVi(
  pct: number | null | undefined,
  fallback = "—",
): string {
  if (pct === null || pct === undefined || !Number.isFinite(pct)) {
    return fallback;
  }
  const sign = pct < 0 ? "−" : "";
  return `${sign}${pctFormatter.format(Math.abs(pct))}%`;
}

export function getMarginBandMeta(band: MarginBand | null | undefined): {
  label: string;
  shortLabel: string;
  variant: "danger" | "warning" | "teal" | "success" | "neutral";
} {
  switch (band) {
    case "LOSS":
      return { label: "Bán dưới giá gốc", shortLabel: "Bán lỗ", variant: "danger" };
    case "LOW_MARGIN":
      return { label: "Biên mỏng (< 15%)", shortLabel: "Biên mỏng", variant: "warning" };
    case "HEALTHY_MARGIN":
      return { label: "Biên ổn định (15%–30%)", shortLabel: "Ổn định", variant: "teal" };
    case "HIGH_MARGIN":
      return { label: "Biên lãi cao (≥ 30%)", shortLabel: "Lãi cao", variant: "success" };
    default:
      return { label: "Chưa đủ giá gốc", shortLabel: "Thiếu giá gốc", variant: "neutral" };
  }
}

export interface LiveProductMarginPreview {
  isComplete: boolean;
  isLoss: boolean;
  unitProfit: number | null;
  grossMarginPct: number | null;
  markupPct: number | null;
  marginBand: MarginBand;
}

function roundHalfAwayFromZero2(numerator: number, denominator: number): number {
  const raw = (Math.abs(numerator) * 10000) / denominator;
  const rounded = Math.round(raw) / 100;
  return numerator < 0 ? -rounded : rounded;
}

export function computeLiveProductMarginPreview(
  sellingPriceRaw: string,
  costPriceRaw: string,
): LiveProductMarginPreview {
  const sellTrim = sellingPriceRaw.trim();
  const costTrim = costPriceRaw.trim();
  const validPattern = /^\d+(\.\d{1,2})?$/;
  if (!sellTrim || !costTrim || !validPattern.test(sellTrim) || !validPattern.test(costTrim)) {
    return {
      isComplete: false,
      isLoss: false,
      unitProfit: null,
      grossMarginPct: null,
      markupPct: null,
      marginBand: "MISSING_COST",
    };
  }
  const sellNum = Number(sellTrim);
  const costNum = Number(costTrim);
  if (!Number.isFinite(sellNum) || !Number.isFinite(costNum)) {
    return {
      isComplete: false,
      isLoss: false,
      unitProfit: null,
      grossMarginPct: null,
      markupPct: null,
      marginBand: "MISSING_COST",
    };
  }

  const sellCents = Math.round(sellNum * 100);
  const costCents = Math.round(costNum * 100);
  const profitCents = sellCents - costCents;
  const unitProfit = profitCents / 100;
  const grossMarginPct =
    sellCents > 0 ? roundHalfAwayFromZero2(profitCents, sellCents) : null;
  const markupPct =
    costCents > 0 ? roundHalfAwayFromZero2(profitCents, costCents) : null;

  let marginBand: MarginBand;
  if (profitCents < 0) {
    marginBand = "LOSS";
  } else if (grossMarginPct === null || grossMarginPct < 15) {
    marginBand = "LOW_MARGIN";
  } else if (grossMarginPct < 30) {
    marginBand = "HEALTHY_MARGIN";
  } else {
    marginBand = "HIGH_MARGIN";
  }

  return {
    isComplete: true,
    isLoss: profitCents < 0,
    unitProfit,
    grossMarginPct,
    markupPct,
    marginBand,
  };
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
    if (extId && !EXTERNAL_ID_PATTERN.test(extId)) {
      return "Mã tham chiếu chỉ dùng chữ không dấu, số và các ký tự -, _, ., : (tối đa 128 ký tự).";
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
    if (!/^\d+$/.test(convRaw)) {
      return "Hệ số quy đổi đơn vị phải là số nguyên.";
    }
    const convNum = Number(convRaw);
    if (convNum <= 0 || convNum > 1_000_000) {
      return "Hệ số quy đổi đơn vị phải lớn hơn 0.";
    }
  }

  return null;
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

export type PricePeriodState = "past" | "current" | "upcoming";

type PricePeriod = Pick<PriceListItemEntry, "effective_from" | "effective_to">;

/** ISO days compare as text. */
export function getPricePeriodState(period: PricePeriod, today: string): PricePeriodState {
  if (period.effective_to && period.effective_to < today) return "past";
  return period.effective_from > today ? "upcoming" : "current";
}

export function shiftIsoDay(day: string, days: number): string {
  const moved = new Date(`${day}T00:00:00Z`);
  moved.setUTCDate(moved.getUTCDate() + days);
  return moved.toISOString().slice(0, 10);
}

/** The day proposed for a change: tomorrow, or the start of a price that has not begun, never after its last day. */
export function getDefaultPriceChangeDay(period: PricePeriod, today: string): string {
  if (period.effective_from > today) return period.effective_from;
  const tomorrow = shiftIsoDay(today, 1);
  return period.effective_to && period.effective_to < tomorrow ? period.effective_to : tomorrow;
}

/** Why this change cannot be sent, or null. The server checks again on its own clock. */
export function getPriceChangeProblem(input: {
  period: PricePeriod;
  today: string;
  from: string;
  reason: string;
  /** Only for a new price. */
  price?: string;
  to?: string;
}): { field: "price" | "from" | "to" | "reason"; message: string } | null {
  const { period, today, from, reason, price, to } = input;
  if (price !== undefined && !/^\d+$/.test(price.trim())) {
    return { field: "price", message: "Vui lòng nhập giá mới là số nguyên không âm." };
  }
  if (!from || from < today) {
    return { field: "from", message: "Chọn ngày từ hôm nay trở đi; giá của các ngày đã qua được giữ nguyên." };
  }
  if (period.effective_to && from > period.effective_to) {
    return { field: "from", message: "Ngày này sau ngày cuối của mức giá. Hãy chọn ngày sớm hơn." };
  }
  if (to && to < from) {
    return { field: "to", message: "Ngày kết thúc phải từ ngày bắt đầu trở đi." };
  }
  return reason.trim().length < 2 ? { field: "reason", message: "Vui lòng nhập lý do (ít nhất 2 ký tự)." } : null;
}

export function getNextPriceSourceLabel(source: EndPriceListItemResponse["next_price_source"]): string {
  switch (source) {
    case "LOCATION_PRICE_LIST":
      return "bảng giá cửa hàng";
    case "CHANNEL_PRICE_LIST":
      return "bảng giá kênh";
    case "GLOBAL_PRICE_LIST":
      return "bảng giá toàn hệ thống";
    case "VARIANT_BASE":
      return "giá của quy cách";
    case "PRODUCT_BASE":
      return "giá niêm yết";
    case "UNSET":
      return "chưa có giá";
  }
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
