export interface ResolveCheckoutLocationArgs {
  selectedLocationId: string;
  urlLocationId: string;
  validStoreIds: readonly string[];
}

const CART_UNSELECTED_KEY_PREFIX = "sf.cart_unselected_ids.v1:";

/**
 * Resolve active checkout branch without letting an initial URL `?location_id=`
 * parameter lock out subsequent user selections in Checkout or SiteShell Header.
 *
 * Initial `?location_id=` is synced once into StorefrontProvider on mount; after
 * that, `selectedLocationId` is always authoritative.
 */
export function resolveCheckoutLocationId({
  selectedLocationId,
  urlLocationId,
  validStoreIds,
}: ResolveCheckoutLocationArgs): string {
  const validSet = new Set(validStoreIds);
  if (selectedLocationId && validSet.has(selectedLocationId)) {
    return selectedLocationId;
  }
  if (urlLocationId && validSet.has(urlLocationId)) {
    return urlLocationId;
  }
  return validStoreIds[0] ?? "";
}

/**
 * Update `?location_id=` inside `/checkout` query string while preserving
 * `mode`, `sku`, `product_id`, `variant_id`, `qty`, `items`, and any other params.
 */
export function buildCheckoutUrlWithLocation(
  currentQuery: string,
  nextLocationId: string,
): string {
  const params = new URLSearchParams(currentQuery);
  const cleaned = nextLocationId.trim();
  if (cleaned) {
    params.set("location_id", cleaned);
  } else {
    params.delete("location_id");
  }
  const qs = params.toString();
  return qs ? `/checkout?${qs}` : "/checkout";
}

/**
 * Build `/checkout` URL carrying explicitly selected cart item IDs (sorted & deduplicated).
 */
export function buildCheckoutUrlWithItems(
  itemIds: readonly number[],
  locationId?: string | null,
  couponCode?: string | null,
): string {
  const unique = Array.from(
    new Set(itemIds.filter((n) => Number.isInteger(n) && n > 0)),
  ).sort((a, b) => a - b);
  const params = new URLSearchParams();
  if (unique.length > 0) {
    params.set("items", unique.join(","));
  }
  const loc = (locationId ?? "").trim();
  if (loc) {
    params.set("location_id", loc);
  }
  const cpn = (couponCode ?? "").trim().toUpperCase();
  if (cpn) {
    params.set("coupon", cpn);
  }
  const qs = params.toString();
  return qs ? `/checkout?${qs}` : "/checkout";
}

/**
 * Parse `?items=12,15,18` into a deduplicated sorted list of positive integers,
 * or `null` when omitted (meaning all cart items).
 */
export function parseSelectedCartItemIdsParam(raw: string | null): number[] | null {
  if (!raw || !raw.trim()) return null;
  const parsed = Array.from(
    new Set(
      raw
        .split(",")
        .map((part) => Number(part.trim()))
        .filter((n) => Number.isInteger(n) && n > 0),
    ),
  ).sort((a, b) => a - b);
  return parsed.length > 0 ? parsed : null;
}

export function readUnselectedCartItemIds(customerId: string): number[] {
  if (typeof window === "undefined" || !customerId) return [];
  try {
    const raw = window.sessionStorage.getItem(`${CART_UNSELECTED_KEY_PREFIX}${customerId}`);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return Array.from(
      new Set(
        parsed
          .map((v) => Number(v))
          .filter((n) => Number.isInteger(n) && n > 0),
      ),
    );
  } catch {
    return [];
  }
}

export function writeUnselectedCartItemIds(customerId: string, ids: readonly number[]): void {
  if (typeof window === "undefined" || !customerId) return;
  try {
    const unique = Array.from(new Set(ids.filter((n) => Number.isInteger(n) && n > 0)));
    const key = `${CART_UNSELECTED_KEY_PREFIX}${customerId}`;
    if (unique.length === 0) {
      window.sessionStorage.removeItem(key);
    } else {
      window.sessionStorage.setItem(key, JSON.stringify(unique));
    }
  } catch {
    // Ignore private storage restrictions
  }
}

/**
 * Ensure an item (e.g. newly added via "+ Thêm kèm") is ALWAYS checked for checkout in Cart.
 */
export function markCartItemSelected(customerId: string, itemId: number): void {
  if (!customerId || !Number.isInteger(itemId) || itemId <= 0) return;
  const cur = readUnselectedCartItemIds(customerId);
  if (!cur.includes(itemId)) return;
  writeUnselectedCartItemIds(
    customerId,
    cur.filter((id) => id !== itemId),
  );
}

export interface CheckoutPreviewFingerprintArgs {
  locationId: string;
  mode: string;
  addressId: string;
  couponCode: string;
  buyNowKey: string;
  selectedItemsKey?: string;
  deliverySlotKey?: string;
  redeemPoints?: number;
}

/**
 * Fingerprint tying a server-computed checkout preview strictly to the exact
 * branch, fulfillment mode, delivery address, coupon, time slot, loyalty redemption,
 * selected cart items, and buy-now item.
 */
export function buildCheckoutPreviewFingerprint({
  locationId,
  mode,
  addressId,
  couponCode,
  buyNowKey,
  selectedItemsKey = "",
  deliverySlotKey = "",
  redeemPoints = 0,
}: CheckoutPreviewFingerprintArgs): string {
  return [
    locationId.trim(),
    mode.trim(),
    mode === "DELIVERY" ? addressId.trim() : "",
    couponCode.trim().toUpperCase(),
    buyNowKey,
    selectedItemsKey,
    deliverySlotKey,
    String(Math.max(0, Math.round(redeemPoints || 0))),
  ].join("|");
}
