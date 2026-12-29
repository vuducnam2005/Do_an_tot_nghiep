/**
 * Pure deterministic unit-price calculator for Vietnamese supermarket products.
 *
 * Converts pack_spec / product_name weights, volumes, and multi-pack counts into
 * transparent normalized comparison strings (e.g. `~24.800 ₫ / 100g`, `~3.600 ₫ / quả`).
 * Strictly returns `null` when quantity cannot be parsed with high confidence (never guesses).
 */

export interface UnitPriceInput {
  sellingPriceVnd: number | null | undefined;
  packSpec?: string | null;
  productName?: string | null;
}

export interface UnitPriceResult {
  perUnitVnd: number;
  unitLabel: string;
  labelVi: string;
}

function parseLocalizedNumber(raw: string): number {
  const n = Number(raw.replace(",", "."));
  return Number.isFinite(n) ? n : 0;
}

function roundDisplayVnd(raw: number): number {
  if (!Number.isFinite(raw) || raw <= 0) return 0;
  if (raw >= 1000) return Math.round(raw / 100) * 100;
  if (raw >= 100) return Math.round(raw / 10) * 10;
  return Math.round(raw);
}

function formatCompactVnd(vnd: number): string {
  return `${Math.round(vnd).toLocaleString("vi-VN")} ₫`;
}

// 1. Multi-pack with inner weight/volume:
//    e.g. "Lốc 4 hộp x 180ml", "Lốc 4 hộp (180ml)", "Thùng 24 lon 330ml", "Combo 2 chai 640g", "6 x 330 ml"
const MULTI_MEASURE_RE =
  /(?:lốc|thùng|combo|hộp|gói|túi|set|bộ|vỉ|dây)?\s*(\d{1,3})\s*(?:hộp|lon|chai|gói|túi|tuýp|hũ|ly|bịch|bánh|quả|chiếc|cái|cốc)?\s*(?:x|\*|\(|\/|\s)\s*(\d+(?:[.,]\d+)?)\s*(kg|gam|gr|g|lít|lit|ml|l)(?=$|[\s),;/])/i;

// 2. Single weight/volume:
//    e.g. "640g", "500 ml", "1.8L", "Can 3 lít", "Túi 5kg"
const SINGLE_MEASURE_RE =
  /(?:^|[\s(/])(\d+(?:[.,]\d+)?)\s*(kg|gam|gr|g|lít|lit|ml|l)(?=$|[\s),;/])/i;

// 3. Multi-pack count (>= 2 items):
//    e.g. "Hộp 10 quả", "Lốc 6 lon", "Gói 8 miếng", "Gói 80 tờ", "Hộp 4 chiếc", "Combo 3 tuýp", "Gói 20 viên"
const MULTI_COUNT_RE =
  /(?:hộp|lốc|thùng|gói|túi|vỉ|combo|bộ|set|dây|khay)\s*(\d{1,3})\s*(quả|lon|chai|hộp|gói|tuýp|miếng|tờ|chiếc|viên|bánh|que|cái|cuộn|túi|bịch)(?=$|[\s),;/])/i;

function computeFromMeasure(
  priceVnd: number,
  amount: number,
  rawUnit: string,
): UnitPriceResult | null {
  const u = rawUnit.toLowerCase();
  if (amount <= 0) return null;

  if (u === "g" || u === "gr" || u === "gam" || u === "kg") {
    const grams = u === "kg" ? amount * 1000 : amount;
    // Skip tiny weights (< 20g, e.g. 4.3g lip balm) where /100g is misleading
    if (grams < 20 || grams > 100_000) return null;
    if (grams >= 2000) {
      const perKg = roundDisplayVnd((priceVnd / grams) * 1000);
      if (perKg <= 0) return null;
      return { perUnitVnd: perKg, unitLabel: "kg", labelVi: `~${formatCompactVnd(perKg)} / kg` };
    }
    const per100g = roundDisplayVnd((priceVnd / grams) * 100);
    if (per100g <= 0) return null;
    return { perUnitVnd: per100g, unitLabel: "100g", labelVi: `~${formatCompactVnd(per100g)} / 100g` };
  }

  if (u === "ml" || u === "l" || u === "lit" || u === "lít") {
    const ml = u === "ml" ? amount : amount * 1000;
    if (ml < 20 || ml > 100_000) return null;
    if (ml >= 2000) {
      const perL = roundDisplayVnd((priceVnd / ml) * 1000);
      if (perL <= 0) return null;
      return { perUnitVnd: perL, unitLabel: "lít", labelVi: `~${formatCompactVnd(perL)} / lít` };
    }
    const per100ml = roundDisplayVnd((priceVnd / ml) * 100);
    if (per100ml <= 0) return null;
    return { perUnitVnd: per100ml, unitLabel: "100ml", labelVi: `~${formatCompactVnd(per100ml)} / 100ml` };
  }

  return null;
}

function tryParseText(priceVnd: number, text: string): UnitPriceResult | null {
  const cleaned = text.trim();
  if (!cleaned) return null;

  // Priority 1: Multi-pack with explicit inner measure (e.g., "Lốc 4 hộp x 180ml" -> 720ml)
  const mm = cleaned.match(MULTI_MEASURE_RE);
  if (mm) {
    const count = parseLocalizedNumber(mm[1]);
    const inner = parseLocalizedNumber(mm[2]);
    const unit = mm[3];
    if (count >= 2 && count <= 200 && inner > 0) {
      const res = computeFromMeasure(priceVnd, count * inner, unit);
      if (res) return res;
    }
  }

  // Priority 2: Single weight/volume measure (e.g., "Chai 640g", "Chai 500ml", "Can 1.8L")
  const sm = cleaned.match(SINGLE_MEASURE_RE);
  if (sm) {
    const amount = parseLocalizedNumber(sm[1]);
    const unit = sm[2];
    const res = computeFromMeasure(priceVnd, amount, unit);
    if (res) return res;
  }

  // Priority 3: Countable multi-pack (>= 2 pieces: "Hộp 10 quả", "Lốc 6 lon", "Gói 80 tờ")
  const mc = cleaned.match(MULTI_COUNT_RE);
  if (mc) {
    const count = parseLocalizedNumber(mc[1]);
    const itemUnit = mc[2].toLowerCase();
    if (count >= 2 && count <= 500) {
      const perItem = roundDisplayVnd(priceVnd / count);
      if (perItem > 0) {
        return {
          perUnitVnd: perItem,
          unitLabel: itemUnit,
          labelVi: `~${formatCompactVnd(perItem)} / ${itemUnit}`,
        };
      }
    }
  }

  return null;
}

export function computeUnitPriceDisplay({
  sellingPriceVnd,
  packSpec,
  productName,
}: UnitPriceInput): UnitPriceResult | null {
  const price = Number(sellingPriceVnd ?? 0);
  if (!Number.isFinite(price) || price <= 0) return null;

  // When both productName and packSpec exist and packSpec is a combo count (e.g. "Combo 3 tuýp")
  // while productName has the inner weight (e.g. "tuýp 100g"), combine them cleanly!
  if (packSpec && productName) {
    const comboOnly = packSpec.match(/^(?:combo|lốc|thùng|hộp|gói|set)\s*(\d{1,3})\s*(?:tuýp|chai|lon|hộp|gói|bánh|hũ)(?=$|[\s),;/])/i);
    const nameMeasure = productName.match(SINGLE_MEASURE_RE);
    if (comboOnly && nameMeasure && !SINGLE_MEASURE_RE.test(packSpec)) {
      const cnt = parseLocalizedNumber(comboOnly[1]);
      const inner = parseLocalizedNumber(nameMeasure[1]);
      if (cnt >= 2 && inner > 0) {
        const combined = computeFromMeasure(price, cnt * inner, nameMeasure[2]);
        if (combined) return combined;
      }
    }
  }

  if (packSpec) {
    const fromSpec = tryParseText(price, packSpec);
    if (fromSpec) return fromSpec;
  }
  if (productName) {
    return tryParseText(price, productName);
  }
  return null;
}
