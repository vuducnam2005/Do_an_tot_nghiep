import type { CartLine, CartView, PhotoStatus, ProductCardItem } from "@/lib/api";

export const GUEST_CART_STORAGE_KEY = "sf.guest_cart.v1";
export const GUEST_SELECTION_KEY = "__guest__";
const MAX_GUEST_CART_LINES = 50;

export interface GuestCartSnapshot {
  product_name: string;
  slug: string;
  selling_price_vnd: number;
  original_price_vnd?: number | null;
  promo_discount_pct?: number | null;
  primary_image_url: string | null;
  photo_status?: PhotoStatus;
  unit: string | null;
  pack_spec?: string | null;
  brand_name?: string | null;
  category?: string | null;
  min_order_qty: number;
  max_order_qty: number;
  qty_step: number;
  variant_name?: string | null;
}

export interface GuestCartItem {
  sku: string;
  variant_id: string | null;
  quantity: number;
  snapshot: GuestCartSnapshot;
}

export function buildGuestLineKey(sku: string, variantId: string | null): string {
  return `${sku.trim()}::${(variantId ?? "").trim() || "BASE"}`;
}

/**
 * Deterministic positive integer ID (>= 100,000,000) for guest cart lines so selection state
 * (`unselectedIds` in `checkout-selection.ts`) works identically for Guest & Logged-in carts.
 */
export function computeGuestItemId(sku: string, variantId: string | null): number {
  const key = buildGuestLineKey(sku, variantId);
  let hash = 2166136261;
  for (let i = 0; i < key.length; i += 1) {
    hash ^= key.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  const positive = (hash >>> 0) % 1_800_000_000;
  return 100_000_000 + positive;
}

export function clampGuestQty(
  rawQty: number,
  snapshot: Pick<GuestCartSnapshot, "min_order_qty" | "max_order_qty" | "qty_step">,
): number {
  const minQ = Math.max(1, Math.round(snapshot.min_order_qty || 1));
  const maxQ = Math.max(minQ, Math.round(snapshot.max_order_qty || 50));
  const stepQ = Math.max(1, Math.round(snapshot.qty_step || 1));
  let clamped = Math.min(maxQ, Math.max(minQ, Math.round(rawQty)));
  if (stepQ > 1) {
    const rem = (clamped - minQ) % stepQ;
    if (rem !== 0) {
      clamped = Math.max(minQ, clamped - rem);
    }
  }
  return clamped;
}

function isValidSnapshot(val: unknown): val is GuestCartSnapshot {
  if (!val || typeof val !== "object") return false;
  const s = val as Record<string, unknown>;
  return (
    typeof s.product_name === "string" &&
    s.product_name.trim().length > 0 &&
    typeof s.slug === "string" &&
    s.slug.trim().length > 0 &&
    typeof s.selling_price_vnd === "number" &&
    Number.isFinite(s.selling_price_vnd) &&
    s.selling_price_vnd >= 0
  );
}

export function readGuestCart(): GuestCartItem[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(GUEST_CART_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    const seen = new Set<string>();
    const out: GuestCartItem[] = [];
    for (const entry of parsed) {
      if (!entry || typeof entry !== "object") continue;
      const obj = entry as Record<string, unknown>;
      const sku = typeof obj.sku === "string" ? obj.sku.trim() : "";
      const variantId = typeof obj.variant_id === "string" && obj.variant_id.trim() ? obj.variant_id.trim() : null;
      const qty = typeof obj.quantity === "number" && Number.isFinite(obj.quantity) ? Math.round(obj.quantity) : 0;
      if (!sku || sku.length > 128 || qty < 1 || !isValidSnapshot(obj.snapshot)) continue;
      const k = buildGuestLineKey(sku, variantId);
      if (seen.has(k)) continue;
      seen.add(k);
      const snap: GuestCartSnapshot = {
        product_name: obj.snapshot.product_name.trim(),
        slug: obj.snapshot.slug.trim(),
        selling_price_vnd: Math.max(0, Math.round(obj.snapshot.selling_price_vnd)),
        original_price_vnd:
          typeof obj.snapshot.original_price_vnd === "number" && Number.isFinite(obj.snapshot.original_price_vnd)
            ? Math.round(obj.snapshot.original_price_vnd)
            : null,
        promo_discount_pct:
          typeof obj.snapshot.promo_discount_pct === "number" && Number.isFinite(obj.snapshot.promo_discount_pct)
            ? Math.round(obj.snapshot.promo_discount_pct)
            : null,
        primary_image_url: typeof obj.snapshot.primary_image_url === "string" ? obj.snapshot.primary_image_url : null,
        photo_status:
          obj.snapshot.photo_status === "OK" || obj.snapshot.photo_status === "WRONG_PACK"
            ? obj.snapshot.photo_status
            : obj.snapshot.primary_image_url
              ? "OK"
              : "MISSING",
        unit: typeof obj.snapshot.unit === "string" ? obj.snapshot.unit : null,
        pack_spec: typeof obj.snapshot.pack_spec === "string" ? obj.snapshot.pack_spec : null,
        brand_name: typeof obj.snapshot.brand_name === "string" ? obj.snapshot.brand_name : null,
        category: typeof obj.snapshot.category === "string" ? obj.snapshot.category : null,
        min_order_qty: Math.max(1, Math.round(Number(obj.snapshot.min_order_qty) || 1)),
        max_order_qty: Math.max(1, Math.round(Number(obj.snapshot.max_order_qty) || 50)),
        qty_step: Math.max(1, Math.round(Number(obj.snapshot.qty_step) || 1)),
        variant_name: typeof obj.snapshot.variant_name === "string" ? obj.snapshot.variant_name : null,
      };
      out.push({
        sku,
        variant_id: variantId,
        quantity: clampGuestQty(qty, snap),
        snapshot: snap,
      });
      if (out.length >= MAX_GUEST_CART_LINES) break;
    }
    return out;
  } catch {
    return [];
  }
}

export function writeGuestCart(items: readonly GuestCartItem[]): void {
  if (typeof window === "undefined") return;
  try {
    const bounded = items.slice(0, MAX_GUEST_CART_LINES);
    if (bounded.length === 0) {
      window.localStorage.removeItem(GUEST_CART_STORAGE_KEY);
    } else {
      window.localStorage.setItem(GUEST_CART_STORAGE_KEY, JSON.stringify(bounded));
    }
  } catch {
    // Ignore private mode / storage quota errors
  }
}

export function clearGuestCart(): void {
  if (typeof window === "undefined") return;
  try {
    window.localStorage.removeItem(GUEST_CART_STORAGE_KEY);
  } catch {
    // Ignore storage errors
  }
}

export function snapshotFromProductCard(
  product: Pick<
    ProductCardItem,
    | "product_name"
    | "slug"
    | "selling_price_vnd"
    | "original_price_vnd"
    | "promo_discount_pct"
    | "primary_image_url"
    | "photo_status"
    | "unit"
    | "pack_spec"
    | "brand_name"
    | "category"
    | "min_order_qty"
    | "max_order_qty"
    | "qty_step"
  >,
  variantName: string | null = null,
): GuestCartSnapshot {
  return {
    product_name: product.product_name,
    slug: product.slug,
    selling_price_vnd: Math.max(0, Math.round(product.selling_price_vnd)),
    original_price_vnd: product.original_price_vnd ?? null,
    promo_discount_pct: product.promo_discount_pct ?? null,
    primary_image_url: product.primary_image_url ?? null,
    photo_status: product.photo_status ?? (product.primary_image_url ? "OK" : "MISSING"),
    unit: product.unit ?? null,
    pack_spec: product.pack_spec ?? null,
    brand_name: product.brand_name ?? null,
    category: product.category ?? null,
    min_order_qty: Math.max(1, product.min_order_qty || 1),
    max_order_qty: Math.max(1, product.max_order_qty || 50),
    qty_step: Math.max(1, product.qty_step || 1),
    variant_name: variantName,
  };
}

export function projectGuestCartToCartView(
  items: readonly GuestCartItem[],
  selectedLocationId: string | null,
  liveBySku?: Readonly<Record<string, ProductCardItem>>,
): CartView {
  let subtotalVnd = 0;
  let totalItemsCount = 0;

  const lines: CartLine[] = items.map((entry) => {
    const live = !entry.variant_id ? liveBySku?.[entry.sku] : undefined;
    const unitPrice = live ? live.selling_price_vnd : entry.snapshot.selling_price_vnd;
    const origPrice = live ? (live.original_price_vnd ?? null) : (entry.snapshot.original_price_vnd ?? null);
    const promoPct = live ? (live.promo_discount_pct ?? null) : (entry.snapshot.promo_discount_pct ?? null);
    const unitLabel = live?.unit ?? entry.snapshot.unit;
    const imgUrl = live?.primary_image_url ?? entry.snapshot.primary_image_url;
    const photoStatus: PhotoStatus = live?.photo_status ?? entry.snapshot.photo_status ?? (imgUrl ? "OK" : "MISSING");
    const lineSub = Math.round(unitPrice * entry.quantity);
    const branchQty =
      live && typeof live.branch_sellable_qty === "number"
        ? live.branch_sellable_qty
        : live
          ? live.total_sellable_qty
          : null;
    const canFulfill = branchQty !== null ? branchQty >= entry.quantity : null;

    subtotalVnd += lineSub;
    totalItemsCount += entry.quantity;

    return {
      item_id: computeGuestItemId(entry.sku, entry.variant_id),
      product_sku: entry.sku,
      slug: live?.slug ?? entry.snapshot.slug,
      product_name: live?.product_name ?? entry.snapshot.product_name,
      category: live?.category ?? entry.snapshot.category ?? null,
      brand_name: live?.brand_name ?? entry.snapshot.brand_name ?? null,
      pack_spec: live?.pack_spec ?? entry.snapshot.pack_spec ?? null,
      variant_id: entry.variant_id,
      variant_name: entry.snapshot.variant_name ?? null,
      unit_label: unitLabel ?? null,
      unit_conversion_factor: 1,
      quantity: entry.quantity,
      base_quantity: entry.quantity,
      quantity_label_vi: unitLabel ? `${entry.quantity} ${unitLabel.toLowerCase()}` : `${entry.quantity} sản phẩm`,
      base_quantity_label_vi: null,
      price_status: "OK",
      photo_status: photoStatus,
      unit_price_vnd: unitPrice,
      original_unit_price_vnd: origPrice,
      promo_discount_pct: promoPct,
      promo_discount_vnd: origPrice && origPrice > unitPrice ? origPrice - unitPrice : 0,
      line_subtotal_vnd: lineSub,
      image_url: imgUrl,
      available_qty_at_selected_store: branchQty,
      can_fulfill_in_stock: canFulfill,
      can_transfer_from_branch: null,
      allow_preorder: Boolean(live?.allow_preorder),
      min_order_qty: live?.min_order_qty ?? entry.snapshot.min_order_qty,
      max_order_qty: live?.max_order_qty ?? entry.snapshot.max_order_qty,
      qty_step: live?.qty_step ?? entry.snapshot.qty_step,
      price_changed: false,
      previous_unit_price_vnd: null,
      is_available: true,
      unavailable_reason_vi: null,
    };
  });

  return {
    selected_location_id: selectedLocationId || null,
    applied_coupon_code: null,
    items: lines,
    subtotal_vnd: subtotalVnd,
    total_items_count: totalItemsCount,
  };
}
