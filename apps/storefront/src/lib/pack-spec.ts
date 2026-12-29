/**
 * Normalize Vietnamese retail pack specifications, volume/weight labels,
 * and sellable price units so shoppers clearly distinguish single items
 * from sets, packs (lốc), combos, and cartons (thùng).
 */

export interface PackSpecDisplay {
  /** Concise pill label on image/card, e.g. "Chiếc 750ml", "Bộ 4 chiếc · 750ml", "Lốc 6 chai 500ml" */
  badgeLabel: string;
  /** Sellable unit right after price, e.g. "chiếc", "bộ 4 chiếc", "combo 10 chiếc", "lốc 6 chai" */
  priceUnitLabel: string;
  /** Extracted volume or weight, e.g. "750ml", "500ml", "1.5L", "5kg" */
  measureLabel: string | null;
  /** Extracted pack quantity (1 for single item, >1 for multi-pack/set/combo/carton) */
  quantityPerPackage: number;
  /** Whether this SKU represents a multi-unit pack/set/combo/case */
  isMultiPack: boolean;
}

const VOLUME_RE = /(\d+(?:[.,]\d+)?)\s*(ml|lít|lit|l)(?![\p{L}\p{N}])/iu;
const WEIGHT_RE = /(\d+(?:[.,]\d+)?)\s*(kg|g|gr|gram)(?![\p{L}\p{N}])/iu;
const MULTIPACK_SPEC_RE =
  /(combo|lốc|bộ|thùng|nửa thùng|gói|vỉ|hộp)\s+(\d+)\s*(chai|lon|hộp|gói|túi|chiếc|bình|ly|tô|hũ|lọ|tuýp|vỉ|cuộn|thanh|bao|bộ|lốc|thùng|miếng|viên|cây|đôi|cuốn|ram|bánh|can|bịch|sản phẩm)/i;
const SHORT_PACK_RE = /\b(combo|lốc|bộ|thùng|nửa thùng|vỉ)\s+(\d+)\b/i;

function normalizeMeasure(rawVal: string, rawUnit: string): string {
  const num = rawVal.replace(",", ".");
  const u = rawUnit.toLowerCase();
  if (u === "l" || u === "lit" || u === "lít") return `${num}L`;
  if (u === "ml") return `${num}ml`;
  if (u === "kg") return `${num}kg`;
  return `${num}g`;
}

function extractMeasure(text: string): string | null {
  const vm = VOLUME_RE.exec(text);
  if (vm) return normalizeMeasure(vm[1], vm[2]);
  const wm = WEIGHT_RE.exec(text);
  if (wm) return normalizeMeasure(wm[1], wm[2]);
  return null;
}

function cleanSpacing(value: string): string {
  return value.replace(/\s+/g, " ").trim();
}

export interface SoldPackDisplay {
  display: PackSpecDisplay;
  /** Value of the "Quy cách" row: the pack being bought, never the spec of the single unit. */
  packSpec: string | null;
  /** Value of the "Phân loại" row; empty when the pack name already says it. */
  variantName: string | null;
}

/** Describe the pack a line is really sold in: the chosen lốc / thùng, or the product itself. */
export function describeSoldPack(input: {
  productName: string;
  packSpec?: string | null;
  unit?: string | null;
  variantName?: string | null;
}): SoldPackDisplay {
  const chosen = input.variantName?.trim() || null;
  if (!chosen) {
    return {
      display: formatPackSpecDisplay(input),
      packSpec: input.packSpec ?? null,
      variantName: null,
    };
  }
  const display = formatPackSpecDisplay({ productName: "", packSpec: chosen, unit: input.unit });
  return display.isMultiPack
    ? { display, packSpec: display.badgeLabel, variantName: null }
    : { display, packSpec: input.packSpec ?? null, variantName: chosen };
}

export function formatPackSpecDisplay(input: {
  productName: string;
  packSpec?: string | null;
  unit?: string | null;
}): PackSpecDisplay {
  const name = cleanSpacing(input.productName || "");
  const rawPack = cleanSpacing(input.packSpec || "");
  const rawUnit = cleanSpacing(input.unit || "");

  const measure = extractMeasure(rawPack) || extractMeasure(name);

  // Detect explicit multi-unit count & pack phrase from packSpec first, then productName
  const matchSpec = MULTIPACK_SPEC_RE.exec(rawPack) || MULTIPACK_SPEC_RE.exec(name);
  const shortMatch = SHORT_PACK_RE.exec(rawPack) || SHORT_PACK_RE.exec(name);

  let qty = 1;
  let packPhrase = "";

  if (matchSpec) {
    qty = Math.max(1, Number.parseInt(matchSpec[2], 10) || 1);
    const kind = matchSpec[1].toLowerCase();
    const innerUnit = matchSpec[3].toLowerCase();
    // Avoid calling "Gói 100 miếng" or "Hộp 180ml" a multi-unit bundle unless kind is a real multi-pack container
    const isContainerMulti = ["combo", "lốc", "bộ", "thùng", "nửa thùng", "vỉ"].includes(kind) || (kind === "gói" && qty >= 2 && qty <= 24);
    if (isContainerMulti && qty > 1) {
      packPhrase = `${kind.charAt(0).toUpperCase()}${kind.slice(1)} ${qty} ${innerUnit}`;
    } else if (rawPack) {
      packPhrase = rawPack;
    }
  } else if (shortMatch) {
    qty = Math.max(1, Number.parseInt(shortMatch[2], 10) || 1);
    const kind = shortMatch[1].toLowerCase();
    packPhrase = `${kind.charAt(0).toUpperCase()}${kind.slice(1)} ${qty}`;
  }

  const unitLower = rawUnit.toLowerCase();
  const isMultiPack =
    qty > 1 ||
    ["combo", "lốc", "bộ", "thùng"].includes(unitLower) ||
    /\b(combo|lốc|bộ|thùng|nửa thùng)\b/i.test(rawPack);

  // Build badgeLabel (must clearly show both pack quantity AND volume/weight when known)
  let badgeLabel = packPhrase || rawPack || (rawUnit ? `${rawUnit.charAt(0).toUpperCase()}${rawUnit.slice(1)}` : "");
  // Clean "500 ml" -> "500ml", "5 kg" -> "5kg", "80 g" -> "80g" without breaking Vietnamese "2 gói"
  badgeLabel = badgeLabel
    .replace(/(\d)\s+ml(?![\p{L}\p{N}])/giu, "$1ml")
    .replace(/(\d)\s+lít(?![\p{L}\p{N}])/giu, "$1L")
    .replace(/(\d)\s+kg(?![\p{L}\p{N}])/giu, "$1kg")
    .replace(/(\d)\s+g(?![\p{L}\p{N}])/giu, "$1g");

  if (measure && badgeLabel && !badgeLabel.toLowerCase().includes(measure.toLowerCase())) {
    badgeLabel = `${badgeLabel} · ${measure}`;
  } else if (!badgeLabel && measure) {
    badgeLabel = measure;
  }

  // Build priceUnitLabel so customers never confuse combo/set/pack price with a single item price
  // e.g. "chiếc", "bộ 4 chiếc", "combo 10 chiếc", "lốc 6 chai", "lốc 8 chai", "thùng 24 lon"
  let priceUnitLabel = rawUnit.toLowerCase();
  if (isMultiPack) {
    if (matchSpec) {
      const kind = matchSpec[1].toLowerCase();
      const innerUnit = matchSpec[3].toLowerCase();
      priceUnitLabel = `${kind} ${matchSpec[2]} ${innerUnit}`;
    } else if (rawPack) {
      // Strip trailing "x 500ml" if verbose, keep concise "lốc 6 chai" / "thùng 24 lon"
      priceUnitLabel = rawPack
        .replace(/\s*[x×]\s*\d+(?:[.,]\d+)?\s*(?:ml|lít|lit|l|kg|g)\b/gi, "")
        .replace(/\s*\([^)]*\)\s*/g, " ")
        .trim()
        .toLowerCase();
    }
  } else if (!priceUnitLabel && rawPack) {
    priceUnitLabel = rawPack.toLowerCase();
  }

  return {
    badgeLabel: badgeLabel || rawUnit || "",
    priceUnitLabel: priceUnitLabel || rawUnit || "",
    measureLabel: measure,
    quantityPerPackage: qty,
    isMultiPack,
  };
}
