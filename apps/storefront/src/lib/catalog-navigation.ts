export const DEFAULT_CATALOG_BATCH_SIZE = 48;
export const CATALOG_LOAD_MORE_STEP = 24;
export const ALLOWED_CATALOG_BATCH_SIZES = [24, 48, 72] as const;

export function safeReturnPath(raw: string | null | undefined, fallback = "/"): string {
  if (
    !raw ||
    !raw.startsWith("/") ||
    raw.startsWith("//") ||
    raw.includes("://") ||
    raw.includes("\\") ||
    /[\x00-\x1f\x7f]/.test(raw)
  ) {
    return fallback;
  }
  return raw;
}

export function buildBuyNowCheckoutUrl(opts: {
  sku: string;
  qty?: number;
  locationId?: string | null;
  variantId?: string | null;
}): string {
  const safeQty = Math.max(1, Math.floor(Number(opts.qty) || 1));
  const qs = new URLSearchParams({
    mode: "buy_now",
    sku: opts.sku,
    qty: String(safeQty),
  });
  if (opts.variantId) qs.set("variant_id", opts.variantId);
  if (opts.locationId) qs.set("location_id", opts.locationId);
  return `/checkout?${qs.toString()}`;
}

export function clampCatalogBatchSize(raw: string | number | null | undefined): number {
  const num = typeof raw === "number" ? raw : Number(raw);
  if (
    Number.isFinite(num) &&
    (ALLOWED_CATALOG_BATCH_SIZES as readonly number[]).includes(num)
  ) {
    return num;
  }
  return DEFAULT_CATALOG_BATCH_SIZE;
}

export function mergeUniqueByKey<T>(
  existing: readonly T[],
  incoming: readonly T[],
  getKey: (item: T) => string,
): T[] {
  const seen = new Set<string>();
  const merged: T[] = [];
  for (const item of existing) {
    const key = getKey(item);
    if (!seen.has(key)) {
      seen.add(key);
      merged.push(item);
    }
  }
  for (const item of incoming) {
    const key = getKey(item);
    if (!seen.has(key)) {
      seen.add(key);
      merged.push(item);
    }
  }
  return merged;
}
