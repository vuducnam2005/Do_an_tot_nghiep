export interface ProductSpecRow {
  label: string;
  value: string;
  mono?: boolean;
}

export interface BuildProductSpecsInput {
  productName?: string;
  specifications?: Record<string, string> | null;
  brandName?: string | null;
  packSpec?: string | null;
  fallbackPackLabel?: string | null;
  unitLabel?: string | null;
  fallbackUnitLabel?: string | null;
  category?: string | null;
  variantName?: string | null;
  productCode?: string | null;
  sku?: string | null;
  includeCode?: boolean;
  maxItems?: number;
}

const CANONICAL_KEY_ALIASES: Record<string, string> = {
  "thương hiệu": "brand",
  "hãng": "brand",
  "nhãn hiệu": "brand",
  "quy cách": "pack",
  "quy cách đóng gói": "pack",
  "đóng gói": "pack",
  "đơn vị": "unit",
  "đơn vị bán": "unit",
  "đơn vị tính": "unit",
  "nhóm hàng": "category",
  "danh mục": "category",
  "phân loại": "variant",
  "mã sản phẩm": "code",
  "mã sp": "code",
  "sku": "code",
};

function normKey(raw: string): string {
  const cleaned = raw.trim().toLowerCase().replace(/\s+/g, " ");
  return CANONICAL_KEY_ALIASES[cleaned] ?? cleaned;
}

/**
 * Assemble a clean, deduplicated, ordered list of public product specifications
 * for cart, checkout, order detail, and product detail views.
 * Never fabricates missing fields; uses only real product metadata.
 */
export function buildProductSpecRows(input: BuildProductSpecsInput): ProductSpecRow[] {
  const rows: ProductSpecRow[] = [];
  const seen = new Set<string>();

  const pushRow = (label: string, rawVal: string | null | undefined, mono = false) => {
    const cleanLabel = label.trim();
    const cleanVal = (rawVal ?? "").trim();
    if (!cleanLabel || !cleanVal) return;
    const key = normKey(cleanLabel);
    if (seen.has(key)) return;
    seen.add(key);
    rows.push({ label: cleanLabel, value: cleanVal, mono });
  };

  // 1. Variant first if selected so customers immediately verify exact chosen option
  pushRow("Phân loại", input.variantName);

  // 2. Core structured specs in consistent scannable order
  const rawSpecs = input.specifications ?? {};
  const specEntries = Object.entries(rawSpecs)
    .map(([k, v]) => [k.trim(), String(v ?? "").trim()] as const)
    .filter(([k, v]) => k.length > 0 && v.length > 0);

  const findRaw = (canonical: string): string | null => {
    const found = specEntries.find(([k]) => normKey(k) === canonical);
    return found ? found[1] : null;
  };

  pushRow("Thương hiệu", input.brandName || findRaw("brand"));
  pushRow("Quy cách", input.packSpec || findRaw("pack") || input.fallbackPackLabel);
  pushRow("Đơn vị bán", input.unitLabel || findRaw("unit") || input.fallbackUnitLabel);
  pushRow("Nhóm hàng", input.category || findRaw("category"));

  // 3. Additional custom specs from backend specifications_json (e.g., Xuất xứ, Bảo quản, Hạn sử dụng...)
  for (const [label, val] of specEntries) {
    pushRow(label, val);
  }

  // 4. Optional product code / SKU (included when requested or when fewer than 3 specs exist)
  const displayCode = (input.productCode || input.sku || "").trim();
  if (displayCode && (input.includeCode || rows.length < 3)) {
    pushRow("Mã sản phẩm", displayCode, true);
  }

  const limit = typeof input.maxItems === "number" && input.maxItems > 0 ? input.maxItems : 8;
  return rows.slice(0, limit);
}
