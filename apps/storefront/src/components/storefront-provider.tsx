"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import {
  StorefrontApiError,
  sfFetch,
  type CartMergeResponse,
  type CartView,
  type CategorySummary,
  type PublicVoucherClaimResponse,
} from "@/lib/api";
import {
  readUnselectedCartItemIds,
  writeUnselectedCartItemIds,
} from "@/lib/checkout-selection";
import {
  clearStoredDeliveryLocation,
  readStoredDeliveryLocation,
  resolveActiveDeliveryAddress,
  writeStoredDeliveryLocation,
  type ActiveScanLocation,
  type CustomerAddressSummary,
  type DeliveryLocationContext,
} from "@/lib/delivery-location";
import {
  GUEST_CART_STORAGE_KEY,
  GUEST_SELECTION_KEY,
  buildGuestLineKey,
  clampGuestQty,
  clearGuestCart,
  computeGuestItemId,
  projectGuestCartToCartView,
  readGuestCart,
  writeGuestCart,
  type GuestCartItem,
  type GuestCartSnapshot,
} from "@/lib/guest-cart";
import { invalidatePromoFeedCache } from "@/lib/promo-feed";
import {
  ALL_STOREFRONT_REALTIME_DOMAINS,
  setStorefrontRealtimeAuthKey,
  subscribeStorefrontRealtimeDomains,
  subscribeStorefrontSessionExpired,
} from "@/lib/storefront-realtime";
import { invalidateInstantSearchCache } from "./instant-search-bar";

export interface StorefrontCustomer {
  customer_id: string;
  email: string;
  full_name: string;
  phone: string | null;
  status: string;
}

export interface StoreItem {
  location_id: string;
  location_code: string;
  location_name: string;
  city_name: string | null;
  district_name: string | null;
  ward_name?: string | null;
  address_line: string | null;
  normalized_address?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  geo_verification_status?: string;
  is_project_configured_proposal?: boolean;
  contact_phone: string | null;
  accepting_new_orders: boolean;
  pickup_enabled: boolean;
  delivery_enabled: boolean;
  open_time_hhmm: string;
  close_time_hhmm: string;
  order_cutoff_hhmm: string;
  prep_time_minutes: number;
  pickup_hold_hours: number;
  base_shipping_fee_vnd: number;
  free_shipping_threshold_vnd: number | null;
  shipping_free_radius_m?: number;
  shipping_fee_per_km_vnd?: number;
  shipping_policy_summary_vi?: string | null;
  service_radius_km?: number | null;
  delivery_districts: string[];
  local_notice_text: string | null;
  is_past_cutoff_today: boolean;
}

const SELECTED_STORE_KEY = "sf.selected_location_id.v1";
const WISHLIST_STORAGE_KEY = "sf.wishlist.v1";
export const PENDING_VOUCHER_CLAIM_KEY = "sf.pending_voucher_claim.v1";
const SF_NOTIF_CHANNEL = "sf.notifications.sync.v1";
const SF_NOTIF_STORAGE_KEY = "sf.notifications.ping.v1";

interface CustomerNotificationSummary {
  customer_id: string;
  cskh_unread_count: number;
  cskh_unread_tickets_count: number;
  orders_awaiting_action_count: number;
  latest_cskh_event_id: number;
  generated_at: string;
}

interface SfCrossTabPing {
  customerId: string;
  senderId: string;
  ts: number;
}

function readStoredWishlist(): string[] {
  try {
    const raw = window.localStorage.getItem(WISHLIST_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return Array.from(
      new Set(
        parsed
          .filter((x): x is string => typeof x === "string" && x.trim().length > 0 && x.length <= 64)
          .map((x) => x.trim()),
      ),
    ).slice(0, 40);
  } catch {
    return [];
  }
}

export interface AddToCartOptions {
  snapshot?: GuestCartSnapshot;
  mode?: "increment" | "set";
  silentToast?: boolean;
}

export interface MergeCartInputItem {
  product_sku: string;
  variant_id?: string | null;
  quantity: number;
}

interface StorefrontCtx {
  customer: StorefrontCustomer | null;
  authReady: boolean;
  stores: StoreItem[];
  storesLoading: boolean;
  storesError: string | null;
  locationReady: boolean;
  refreshStores: (options?: { silent?: boolean }) => Promise<void>;
  categories: CategorySummary[];
  ingestCategories: (cats: CategorySummary[]) => void;
  selectedLocationId: string;
  selectedStore: StoreItem | null;
  setSelectedLocationId: (id: string) => void;
  savedAddresses: CustomerAddressSummary[];
  savedAddressesLoaded: boolean;
  refreshSavedAddresses: () => Promise<CustomerAddressSummary[]>;
  deliveryAddress: DeliveryLocationContext | null;
  setManualDeliveryAddress: (
    addr: DeliveryLocationContext | null,
    options?: { keepScan?: boolean },
  ) => void;
  clearDeliveryAddress: () => void;
  scanLocation: ActiveScanLocation | null;
  distanceKmByStoreId: Readonly<Record<string, number>>;
  setScanResult: (
    scan: ActiveScanLocation | null,
    distances: Record<string, number>,
  ) => void;
  cartCount: number;
  cartView: CartView;
  guestCartItems: GuestCartItem[];
  cartQtyBySku: Readonly<Record<string, number>>;
  unselectedCartItemIds: number[];
  setUnselectedCartItemIds: (next: number[]) => void;
  toggleCartItemSelection: (itemId: number) => void;
  selectAllCartItems: (selectAll: boolean) => void;
  miniCartOpen: boolean;
  openMiniCart: () => void;
  closeMiniCart: () => void;
  cskhUnreadCount: number;
  cskhUnreadTicketsCount: number;
  ordersAwaitingActionCount: number;
  cskhStreamTick: number;
  voucherRefreshTick: number;
  catalogLiveTick: number;
  cmsLiveTick: number;
  reviewsLiveTick: number;
  cartLiveTick: number;
  ordersLiveTick: number;
  loyaltyLiveTick: number;
  bumpVoucherRefresh: () => void;
  wishlistSkus: string[];
  isWishlisted: (sku: string) => boolean;
  toggleWishlist: (sku: string) => void;
  clearWishlist: () => void;
  toast: { id: number; tone: "success" | "error"; text: string } | null;
  showToast: (text: string, tone?: "success" | "error") => void;
  clearToast: () => void;
  addToCart: (
    sku: string,
    quantity?: number,
    variantId?: string | null,
    options?: AddToCartOptions,
  ) => Promise<{ ok: boolean; needsAuth?: boolean; message?: string; cart?: CartView; addedItemId?: number }>;
  setCartItemQuantity: (
    sku: string,
    nextQty: number,
    variantId?: string | null,
    options?: { snapshot?: GuestCartSnapshot; silentToast?: boolean },
  ) => Promise<{ ok: boolean; message?: string; cart?: CartView }>;
  removeCartLine: (
    itemId: number,
    fallback?: { sku?: string; variantId?: string | null },
  ) => Promise<{ ok: boolean; message?: string; cart?: CartView }>;
  mergeItemsIntoCart: (
    items: readonly MergeCartInputItem[],
  ) => Promise<{ ok: boolean; data?: CartMergeResponse; message?: string }>;
  syncServerCart: (cart: CartView) => void;
  refreshAuthAndCart: () => Promise<void>;
  refreshNotifications: (options?: { broadcast?: boolean }) => Promise<void>;
  refreshCategories: () => Promise<void>;
  logout: () => Promise<void>;
}

const EMPTY_CART_VIEW: CartView = {
  selected_location_id: null,
  applied_coupon_code: null,
  items: [],
  subtotal_vnd: 0,
  total_items_count: 0,
};

const Ctx = createContext<StorefrontCtx | null>(null);

export function StorefrontProvider({ children }: { children: ReactNode }) {
  const [customer, setCustomer] = useState<StorefrontCustomer | null>(null);
  const [authReady, setAuthReady] = useState(false);
  const [stores, setStores] = useState<StoreItem[]>([]);
  const [storesLoading, setStoresLoading] = useState(true);
  const [storesError, setStoresError] = useState<string | null>(null);
  const [categories, setCategories] = useState<CategorySummary[]>([]);
  const [selectedLocationId, setSelectedLocationIdState] = useState("");
  const [savedAddresses, setSavedAddresses] = useState<CustomerAddressSummary[]>([]);
  const [savedAddressesLoaded, setSavedAddressesLoaded] = useState(false);
  const [manualDeliveryAddress, setManualDeliveryAddressState] =
    useState<DeliveryLocationContext | null>(null);
  const [scanLocation, setScanLocation] = useState<ActiveScanLocation | null>(null);
  const [distanceKmByStoreId, setDistanceKmByStoreId] = useState<Record<string, number>>({});
  const [serverCart, setServerCart] = useState<CartView | null>(null);
  const [guestCartItems, setGuestCartItems] = useState<GuestCartItem[]>([]);
  const [unselectedCartItemIds, setUnselectedCartItemIdsState] = useState<number[]>([]);
  const [miniCartOpen, setMiniCartOpen] = useState(false);
  const [cskhUnreadCount, setCskhUnreadCount] = useState(0);
  const [cskhUnreadTicketsCount, setCskhUnreadTicketsCount] = useState(0);
  const [ordersAwaitingActionCount, setOrdersAwaitingActionCount] = useState(0);
  const [cskhStreamTick, setCskhStreamTick] = useState(0);
  const [voucherRefreshTick, setVoucherRefreshTick] = useState(0);
  const [catalogLiveTick, setCatalogLiveTick] = useState(0);
  const [cmsLiveTick, setCmsLiveTick] = useState(0);
  const [reviewsLiveTick, setReviewsLiveTick] = useState(0);
  const [cartLiveTick, setCartLiveTick] = useState(0);
  const [ordersLiveTick, setOrdersLiveTick] = useState(0);
  const [loyaltyLiveTick, setLoyaltyLiveTick] = useState(0);
  const [wishlistSkus, setWishlistSkus] = useState<string[]>([]);
  const storesLoadedOnceRef = useRef(false);
  const bumpVoucherRefresh = useCallback(() => {
    setVoucherRefreshTick((t) => t + 1);
  }, []);
  const [toast, setToast] = useState<{ id: number; tone: "success" | "error"; text: string } | null>(null);

  const toastTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const customerRef = useRef<StorefrontCustomer | null>(null);
  const serverCartRef = useRef<CartView | null>(null);
  const guestCartRef = useRef<GuestCartItem[]>([]);
  const unselectedRef = useRef<number[]>([]);
  const mergingGuestRef = useRef(false);
  const cskhCursorRef = useRef(0);
  const seenCskhIdsRef = useRef<Set<number>>(new Set());
  const tabSenderIdRef = useRef("");
  const notifChannelRef = useRef<BroadcastChannel | null>(null);

  useEffect(() => {
    customerRef.current = customer;
  }, [customer]);

  useEffect(() => {
    serverCartRef.current = serverCart;
  }, [serverCart]);

  useEffect(() => {
    guestCartRef.current = guestCartItems;
  }, [guestCartItems]);

  useEffect(() => {
    unselectedRef.current = unselectedCartItemIds;
  }, [unselectedCartItemIds]);

  const showToast = useCallback((text: string, tone: "success" | "error" = "success") => {
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    setToast({ id: Date.now(), tone, text });
    toastTimerRef.current = setTimeout(() => setToast(null), 3200);
  }, []);

  const clearToast = useCallback(() => {
    if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    setToast(null);
  }, []);

  const openMiniCart = useCallback(() => setMiniCartOpen(true), []);
  const closeMiniCart = useCallback(() => setMiniCartOpen(false), []);

  const getSelectionScopeKey = useCallback(
    () => customerRef.current?.customer_id || GUEST_SELECTION_KEY,
    [],
  );

  const setUnselectedCartItemIds = useCallback(
    (next: number[]) => {
      const clean = Array.from(new Set(next.filter((id) => Number.isInteger(id) && id > 0)));
      unselectedRef.current = clean;
      setUnselectedCartItemIdsState(clean);
      writeUnselectedCartItemIds(getSelectionScopeKey(), clean);
    },
    [getSelectionScopeKey],
  );

  const markItemSelectedInState = useCallback(
    (itemId: number) => {
      if (!Number.isInteger(itemId) || itemId <= 0) return;
      if (!unselectedRef.current.includes(itemId)) return;
      setUnselectedCartItemIds(unselectedRef.current.filter((id) => id !== itemId));
    },
    [setUnselectedCartItemIds],
  );

  const broadcastCustomerSync = useCallback((customerId: string) => {
    if (typeof window === "undefined" || !customerId) return;
    if (!tabSenderIdRef.current) {
      tabSenderIdRef.current = `sftab_${Math.random().toString(36).slice(2, 10)}`;
    }
    const ping: SfCrossTabPing = {
      customerId,
      senderId: tabSenderIdRef.current,
      ts: Date.now(),
    };
    try {
      notifChannelRef.current?.postMessage(ping);
    } catch {
      // ignore closed BroadcastChannel
    }
    try {
      window.localStorage.setItem(SF_NOTIF_STORAGE_KEY, JSON.stringify(ping));
    } catch {
      // ignore private storage
    }
  }, []);

  const refreshNotifications = useCallback(
    async (options?: { broadcast?: boolean }) => {
      const activeCustomer = customerRef.current;
      if (!activeCustomer) {
        setCskhUnreadCount(0);
        setCskhUnreadTicketsCount(0);
        setOrdersAwaitingActionCount(0);
        return;
      }
      try {
        const res = await sfFetch<CustomerNotificationSummary>("notifications/summary");
        if (customerRef.current?.customer_id !== activeCustomer.customer_id) {
          return;
        }
        if (res.customer_id && res.customer_id !== activeCustomer.customer_id) {
          return;
        }
        setCskhUnreadCount(res.cskh_unread_count);
        setCskhUnreadTicketsCount(res.cskh_unread_tickets_count);
        setOrdersAwaitingActionCount(res.orders_awaiting_action_count);
        if (res.latest_cskh_event_id > cskhCursorRef.current) {
          cskhCursorRef.current = res.latest_cskh_event_id;
        }
        if (options?.broadcast) {
          broadcastCustomerSync(activeCustomer.customer_id);
        }
      } catch (e) {
        if (e instanceof StorefrontApiError && e.status === 401) {
          setCskhUnreadCount(0);
          setCskhUnreadTicketsCount(0);
          setOrdersAwaitingActionCount(0);
          setCustomer(null);
          setServerCart(null);
        }
      }
    },
    [broadcastCustomerSync],
  );

  const setSelectedLocationId = useCallback((id: string) => {
    setSelectedLocationIdState(id);
    try {
      if (id) window.localStorage.setItem(SELECTED_STORE_KEY, id);
    } catch {
      // Ignore storage quota/privacy mode errors
    }
    if (customerRef.current && id) {
      void sfFetch<CartView>("cart/meta", {
        method: "PATCH",
        body: JSON.stringify({ selected_location_id: id }),
      })
        .then((updated) => {
          serverCartRef.current = updated;
          setServerCart(updated);
        })
        .catch(() => {});
    }
  }, []);

  const categoriesLoadedRef = useRef(false);

  const ingestCategories = useCallback((cats: CategorySummary[]) => {
    if (!Array.isArray(cats) || cats.length === 0) return;
    categoriesLoadedRef.current = true;
    setCategories((prev) => {
      if (
        prev.length === cats.length &&
        prev.every((p, idx) => p.name === cats[idx]?.name && p.count === cats[idx]?.count)
      ) {
        return prev;
      }
      return cats;
    });
  }, []);

  const selectedLocationIdRef = useRef("");
  useEffect(() => {
    selectedLocationIdRef.current = selectedLocationId;
  }, [selectedLocationId]);

  const manualDeliveryAddressRef = useRef<DeliveryLocationContext | null>(null);
  useEffect(() => {
    manualDeliveryAddressRef.current = manualDeliveryAddress;
  }, [manualDeliveryAddress]);

  const scanLocationRef = useRef<ActiveScanLocation | null>(null);
  useEffect(() => {
    scanLocationRef.current = scanLocation;
  }, [scanLocation]);

  const refreshSavedAddresses = useCallback(async (): Promise<CustomerAddressSummary[]> => {
    const activeCustomer = customerRef.current;
    if (!activeCustomer) {
      setSavedAddresses([]);
      setSavedAddressesLoaded(true);
      return [];
    }
    try {
      const rows = await sfFetch<CustomerAddressSummary[]>("addresses");
      if (customerRef.current?.customer_id !== activeCustomer.customer_id) {
        return [];
      }
      const cleanRows = Array.isArray(rows) ? rows : [];
      setSavedAddresses(cleanRows);
      setSavedAddressesLoaded(true);
      return cleanRows;
    } catch {
      if (customerRef.current?.customer_id === activeCustomer.customer_id) {
        setSavedAddressesLoaded(true);
      }
      return [];
    }
  }, []);

  const setManualDeliveryAddress = useCallback(
    (addr: DeliveryLocationContext | null, options?: { keepScan?: boolean }) => {
      const ownerScope = customerRef.current?.customer_id ?? "guest";
      const prev = manualDeliveryAddressRef.current;
      const coordsChanged =
        prev?.latitude !== addr?.latitude || prev?.longitude !== addr?.longitude;
      manualDeliveryAddressRef.current = addr;
      setManualDeliveryAddressState(addr);
      if (!options?.keepScan && coordsChanged) {
        scanLocationRef.current = null;
        setScanLocation(null);
        setDistanceKmByStoreId({});
      }
      writeStoredDeliveryLocation(ownerScope, addr);
    },
    [],
  );

  const clearDeliveryAddress = useCallback(() => {
    manualDeliveryAddressRef.current = null;
    setManualDeliveryAddressState(null);
    clearStoredDeliveryLocation(false);
    if (scanLocationRef.current?.kind === "DELIVERY_ADDRESS") {
      scanLocationRef.current = null;
      setScanLocation(null);
      setDistanceKmByStoreId({});
    }
  }, []);

  const setScanResult = useCallback(
    (scan: ActiveScanLocation | null, distances: Record<string, number>) => {
      scanLocationRef.current = scan;
      setScanLocation(scan);
      setDistanceKmByStoreId(distances);
    },
    [],
  );

  const refreshCategories = useCallback(async () => {
    try {
      const loc = selectedLocationIdRef.current;
      const qs = new URLSearchParams({ page: "1", page_size: "1" });
      if (loc) qs.set("location_id", loc);
      const cat = await sfFetch<{ category_counts?: CategorySummary[]; categories?: string[] }>(
        `catalog?${qs.toString()}`,
      );
      if (Array.isArray(cat.category_counts) && cat.category_counts.length > 0) {
        ingestCategories(cat.category_counts);
      } else if (Array.isArray(cat.categories) && cat.categories.length > 0) {
        ingestCategories(cat.categories.map((name) => ({ name, count: 0 })));
      }
    } catch {
      // Keep previous categories silently on transient network error
    }
  }, [ingestCategories]);

  const syncServerCart = useCallback((cart: CartView) => {
    serverCartRef.current = cart;
    setServerCart(cart);
    const custId = customerRef.current?.customer_id;
    if (custId) {
      const validIds = new Set(cart.items.map((it) => it.item_id));
      const cleanUnselected = readUnselectedCartItemIds(custId).filter((id) => validIds.has(id));
      unselectedRef.current = cleanUnselected;
      setUnselectedCartItemIdsState(cleanUnselected);
      writeUnselectedCartItemIds(custId, cleanUnselected);
    }
  }, []);

  const refreshAuthAndCart = useCallback(async () => {
    try {
      const sessRes = await fetch("/api/storefront/session", {
        method: "GET",
        credentials: "same-origin",
        cache: "no-store",
        headers: { Accept: "application/json" },
      });
      if (!sessRes.ok) {
        customerRef.current = null;
        setCustomer(null);
        setServerCart(null);
        setSavedAddresses([]);
        setSavedAddressesLoaded(true);
        setManualDeliveryAddressState(readStoredDeliveryLocation("guest"));
        setCskhUnreadCount(0);
        setCskhUnreadTicketsCount(0);
        setOrdersAwaitingActionCount(0);
        const storedGuest = readGuestCart();
        guestCartRef.current = storedGuest;
        setGuestCartItems(storedGuest);
        const guestValidIds = new Set(storedGuest.map((it) => computeGuestItemId(it.sku, it.variant_id)));
        const guestUnsel = readUnselectedCartItemIds(GUEST_SELECTION_KEY).filter((id) => guestValidIds.has(id));
        unselectedRef.current = guestUnsel;
        setUnselectedCartItemIdsState(guestUnsel);
        return;
      }
      const sess = (await sessRes.json().catch(() => null)) as {
        authenticated?: boolean;
        customer?: StorefrontCustomer | null;
      } | null;
      if (!sess?.authenticated || !sess.customer) {
        customerRef.current = null;
        setCustomer(null);
        setServerCart(null);
        setSavedAddresses([]);
        setSavedAddressesLoaded(true);
        setManualDeliveryAddressState(readStoredDeliveryLocation("guest"));
        setCskhUnreadCount(0);
        setCskhUnreadTicketsCount(0);
        setOrdersAwaitingActionCount(0);
        const storedGuest = readGuestCart();
        guestCartRef.current = storedGuest;
        setGuestCartItems(storedGuest);
        const guestValidIds = new Set(storedGuest.map((it) => computeGuestItemId(it.sku, it.variant_id)));
        const guestUnsel = readUnselectedCartItemIds(GUEST_SELECTION_KEY).filter((id) => guestValidIds.has(id));
        unselectedRef.current = guestUnsel;
        setUnselectedCartItemIdsState(guestUnsel);
        return;
      }

      const activeCust = sess.customer;
      customerRef.current = activeCust;
      setCustomer(activeCust);
      const restoredLoc = readStoredDeliveryLocation(activeCust.customer_id, {
        allowGuestFallback: true,
      });
      setManualDeliveryAddressState(restoredLoc);
      if (restoredLoc) {
        writeStoredDeliveryLocation(activeCust.customer_id, restoredLoc);
      }
      void refreshSavedAddresses();

      // Auto-claim any voucher the shopper clicked 'Lưu' on before being redirected to /login
      try {
        const pendingVoucher = window.sessionStorage.getItem(PENDING_VOUCHER_CLAIM_KEY)?.trim().toUpperCase();
        if (pendingVoucher) {
          window.sessionStorage.removeItem(PENDING_VOUCHER_CLAIM_KEY);
          void sfFetch<PublicVoucherClaimResponse>(`vouchers/${encodeURIComponent(pendingVoucher)}/claim`, {
            method: "POST",
          })
            .then((claimed) => {
              showToast(claimed.message_vi || `Đã lưu voucher ${pendingVoucher} vào ví ưu đãi của bạn.`, "success");
              setVoucherRefreshTick((t) => t + 1);
            })
            .catch((err) => {
              const msg = err instanceof Error ? err.message : "Không thể lưu voucher sau khi đăng nhập.";
              showToast(msg, "error");
              setVoucherRefreshTick((t) => t + 1);
            });
        }
      } catch {
        // Ignore sessionStorage unavailability
      }

      // Auto-merge pending guest cart items seamlessly on login/register while preserving checked state
      const pendingGuest = readGuestCart();
      if (pendingGuest.length > 0 && !mergingGuestRef.current) {
        mergingGuestRef.current = true;
        try {
          const guestUnselSet = new Set(readUnselectedCartItemIds(GUEST_SELECTION_KEY));
          const guestSelectedKeys = new Set<string>();
          const guestUnselectedKeys = new Set<string>();
          for (const g of pendingGuest) {
            const k = buildGuestLineKey(g.sku, g.variant_id);
            const gid = computeGuestItemId(g.sku, g.variant_id);
            if (guestUnselSet.has(gid)) {
              guestUnselectedKeys.add(k);
            } else {
              guestSelectedKeys.add(k);
            }
          }

          const merged = await sfFetch<CartMergeResponse>("cart/merge", {
            method: "POST",
            body: JSON.stringify({
              items: pendingGuest.map((g) => ({
                product_sku: g.sku,
                variant_id: g.variant_id ?? null,
                quantity: g.quantity,
              })),
            }),
          });

          clearGuestCart();
          guestCartRef.current = [];
          setGuestCartItems([]);
          writeUnselectedCartItemIds(GUEST_SELECTION_KEY, []);

          // Preserve checked/unchecked selection across guest -> account transition
          const validIds = new Set(merged.cart.items.map((it) => it.item_id));
          const nextUnselected = new Set(
            readUnselectedCartItemIds(activeCust.customer_id).filter((id) => validIds.has(id)),
          );
          for (const line of merged.cart.items) {
            const lk = buildGuestLineKey(line.product_sku, line.variant_id);
            if (guestSelectedKeys.has(lk)) {
              nextUnselected.delete(line.item_id);
            } else if (guestUnselectedKeys.has(lk)) {
              nextUnselected.add(line.item_id);
            }
          }
          const finalUnsel = Array.from(nextUnselected);
          unselectedRef.current = finalUnsel;
          setUnselectedCartItemIdsState(finalUnsel);
          writeUnselectedCartItemIds(activeCust.customer_id, finalUnsel);

          serverCartRef.current = merged.cart;
          setServerCart(merged.cart);
          if (merged.cart.selected_location_id && !merged.cart.selected_location_inactive) {
            setSelectedLocationIdState((prev) => prev || merged.cart.selected_location_id || "");
          } else if (selectedLocationIdRef.current) {
            void sfFetch<CartView>("cart/meta", {
              method: "PATCH",
              body: JSON.stringify({ selected_location_id: selectedLocationIdRef.current }),
            })
              .then((c) => {
                serverCartRef.current = c;
                setServerCart(c);
              })
              .catch(() => {});
          }

          if (merged.skipped_reasons_vi.length > 0) {
            showToast(
              merged.merged_count > 0
                ? `Đã gộp ${merged.merged_count} sản phẩm vào giỏ. ${merged.skipped_reasons_vi[0]}`
                : merged.skipped_reasons_vi[0],
              merged.merged_count > 0 ? "success" : "error",
            );
          } else if (merged.merged_count > 0) {
            showToast(`Đã đồng bộ ${merged.merged_count} sản phẩm từ giỏ tạm vào tài khoản.`, "success");
          }
          return;
        } catch {
          // Keep guest cart untouched if merge failed transiently so user never loses items
        } finally {
          mergingGuestRef.current = false;
        }
      }

      try {
        const cart = await sfFetch<CartView>("cart");
        serverCartRef.current = cart;
        setServerCart(cart);
        const validIds = new Set(cart.items.map((it) => it.item_id));
        const storedUnsel = readUnselectedCartItemIds(activeCust.customer_id).filter((id) => validIds.has(id));
        unselectedRef.current = storedUnsel;
        setUnselectedCartItemIdsState(storedUnsel);
        if (cart.selected_location_id && !cart.selected_location_inactive) {
          setSelectedLocationIdState((prev) => prev || cart.selected_location_id || "");
        }
      } catch {
        setServerCart(null);
      }
    } catch {
      customerRef.current = null;
      setCustomer(null);
      setServerCart(null);
    } finally {
      setAuthReady(true);
    }
  }, [refreshSavedAddresses, showToast]);

  const addToCart = useCallback(
    async (
      sku: string,
      quantity = 1,
      variantId: string | null = null,
      options?: AddToCartOptions,
    ): Promise<{ ok: boolean; needsAuth?: boolean; message?: string; cart?: CartView; addedItemId?: number }> => {
      const cleanSku = sku.trim();
      const normVariant = variantId?.trim() || null;
      const mode = options?.mode ?? "increment";

      // Guest Cart flow: instant localStorage persistence, zero auth barrier!
      if (!customerRef.current) {
        const current = guestCartRef.current;
        const idx = current.findIndex(
          (it) => it.sku === cleanSku && (it.variant_id ?? null) === normVariant,
        );
        const existing = idx >= 0 ? current[idx] : null;
        const snap: GuestCartSnapshot = options?.snapshot ??
          existing?.snapshot ?? {
            product_name: "Sản phẩm đã chọn",
            slug: cleanSku.toLowerCase(),
            selling_price_vnd: 0,
            primary_image_url: null,
            unit: null,
            min_order_qty: 1,
            max_order_qty: 50,
            qty_step: 1,
          };
        const rawNext = mode === "set" ? quantity : (existing?.quantity ?? 0) + quantity;
        const nextQty = clampGuestQty(rawNext, snap);
        const nextList =
          idx >= 0
            ? current.map((it, i) => (i === idx ? { ...it, quantity: nextQty, snapshot: snap } : it))
            : [...current, { sku: cleanSku, variant_id: normVariant, quantity: nextQty, snapshot: snap }];

        guestCartRef.current = nextList;
        setGuestCartItems(nextList);
        writeGuestCart(nextList);

        const guestItemId = computeGuestItemId(cleanSku, normVariant);
        markItemSelectedInState(guestItemId);
        const projected = projectGuestCartToCartView(nextList, selectedLocationIdRef.current || null);
        if (!options?.silentToast) {
          showToast("Đã thêm sản phẩm vào giỏ hàng.", "success");
        }
        return { ok: true, cart: projected, addedItemId: guestItemId };
      }

      // Authenticated customer flow
      try {
        const existingLine = serverCartRef.current?.items.find(
          (line) => line.product_sku === cleanSku && (line.variant_id ?? null) === normVariant,
        );
        const minQ = Math.max(1, existingLine?.min_order_qty ?? options?.snapshot?.min_order_qty ?? 1);
        const maxQ = Math.max(minQ, existingLine?.max_order_qty ?? options?.snapshot?.max_order_qty ?? 50);
        const stepQ = Math.max(1, existingLine?.qty_step ?? options?.snapshot?.qty_step ?? 1);
        const rawTarget =
          mode === "set" ? quantity : (existingLine?.quantity ?? 0) + quantity;
        let targetQty = Math.min(maxQ, Math.max(minQ, Math.round(rawTarget)));
        if (stepQ > 1) {
          const rem = (targetQty - minQ) % stepQ;
          if (rem !== 0) targetQty = Math.max(minQ, targetQty - rem);
        }

        const cart = await sfFetch<CartView>("cart/items", {
          method: "PUT",
          body: JSON.stringify({
            product_sku: cleanSku,
            variant_id: normVariant,
            quantity: targetQty,
          }),
        });
        serverCartRef.current = cart;
        setServerCart(cart);
        const matchedLine = cart.items.find(
          (line) => line.product_sku === cleanSku && (line.variant_id ?? null) === normVariant,
        );
        const addedItemId = matchedLine?.item_id;
        if (addedItemId) {
          markItemSelectedInState(addedItemId);
        }
        if (selectedLocationIdRef.current && cart.selected_location_id !== selectedLocationIdRef.current) {
          void sfFetch<CartView>("cart/meta", {
            method: "PATCH",
            body: JSON.stringify({ selected_location_id: selectedLocationIdRef.current }),
          })
            .then((c) => {
              serverCartRef.current = c;
              setServerCart(c);
            })
            .catch(() => {});
        }
        if (!options?.silentToast) {
          showToast("Đã thêm sản phẩm vào giỏ hàng.", "success");
        }
        return { ok: true, cart, addedItemId };
      } catch (e) {
        if (e instanceof StorefrontApiError && e.status === 401) {
          customerRef.current = null;
          setCustomer(null);
          setServerCart(null);
          showToast("Phiên đăng nhập đã hết hạn. Vui lòng thử lại.", "error");
          return { ok: false, needsAuth: true, message: e.message };
        }
        const msg = e instanceof Error ? e.message : "Chưa thể thêm sản phẩm vào giỏ hàng.";
        showToast(msg, "error");
        return { ok: false, message: msg };
      }
    },
    [markItemSelectedInState, showToast],
  );

  const removeCartLine = useCallback(
    async (
      itemId: number,
      fallback?: { sku?: string; variantId?: string | null },
    ): Promise<{ ok: boolean; message?: string; cart?: CartView }> => {
      if (!customerRef.current) {
        const cleanSku = fallback?.sku?.trim();
        const normVar = fallback?.variantId?.trim() || null;
        const nextList = guestCartRef.current.filter((it) => {
          const gid = computeGuestItemId(it.sku, it.variant_id);
          if (gid === itemId) return false;
          if (cleanSku && it.sku === cleanSku && (it.variant_id ?? null) === normVar) return false;
          return true;
        });
        guestCartRef.current = nextList;
        setGuestCartItems(nextList);
        writeGuestCart(nextList);
        setUnselectedCartItemIds(unselectedRef.current.filter((id) => id !== itemId));
        return {
          ok: true,
          cart: projectGuestCartToCartView(nextList, selectedLocationIdRef.current || null),
        };
      }

      try {
        const updated = await sfFetch<CartView>(`cart/items/${itemId}`, { method: "DELETE" });
        serverCartRef.current = updated;
        setServerCart(updated);
        setUnselectedCartItemIds(unselectedRef.current.filter((id) => id !== itemId));
        return { ok: true, cart: updated };
      } catch (e) {
        const msg = e instanceof Error ? e.message : "Không thể xóa sản phẩm khỏi giỏ hàng.";
        showToast(msg, "error");
        return { ok: false, message: msg };
      }
    },
    [setUnselectedCartItemIds, showToast],
  );

  const setCartItemQuantity = useCallback(
    async (
      sku: string,
      nextQty: number,
      variantId: string | null = null,
      options?: { snapshot?: GuestCartSnapshot; silentToast?: boolean },
    ): Promise<{ ok: boolean; message?: string; cart?: CartView }> => {
      const cleanSku = sku.trim();
      const normVariant = variantId?.trim() || null;

      if (nextQty <= 0) {
        if (!customerRef.current) {
          return removeCartLine(computeGuestItemId(cleanSku, normVariant), {
            sku: cleanSku,
            variantId: normVariant,
          });
        }
        const match = serverCartRef.current?.items.find(
          (line) => line.product_sku === cleanSku && (line.variant_id ?? null) === normVariant,
        );
        if (!match) return { ok: true, cart: serverCartRef.current ?? EMPTY_CART_VIEW };
        return removeCartLine(match.item_id, { sku: cleanSku, variantId: normVariant });
      }

      const res = await addToCart(cleanSku, nextQty, normVariant, {
        snapshot: options?.snapshot,
        mode: "set",
        silentToast: options?.silentToast ?? true,
      });
      return { ok: res.ok, message: res.message, cart: res.cart };
    },
    [addToCart, removeCartLine],
  );

  const mergeItemsIntoCart = useCallback(
    async (
      items: readonly MergeCartInputItem[],
    ): Promise<{ ok: boolean; data?: CartMergeResponse; message?: string }> => {
      if (!customerRef.current) {
        return { ok: false, message: "Vui lòng đăng nhập để đặt lại đơn hàng." };
      }
      if (items.length === 0) {
        return { ok: false, message: "Đơn hàng không có sản phẩm hợp lệ để đặt lại." };
      }
      try {
        const res = await sfFetch<CartMergeResponse>("cart/merge", {
          method: "POST",
          body: JSON.stringify({
            items: items.slice(0, 50).map((it) => ({
              product_sku: it.product_sku,
              variant_id: it.variant_id ?? null,
              quantity: Math.max(1, Math.round(it.quantity)),
            })),
          }),
        });
        serverCartRef.current = res.cart;
        setServerCart(res.cart);

        const mergedKeys = new Set(
          items.map((it) => buildGuestLineKey(it.product_sku, it.variant_id ?? null)),
        );
        const validIds = new Set(res.cart.items.map((it) => it.item_id));
        const nextUnselected = unselectedRef.current.filter((id) => {
          if (!validIds.has(id)) return false;
          const line = res.cart.items.find((l) => l.item_id === id);
          if (line && mergedKeys.has(buildGuestLineKey(line.product_sku, line.variant_id))) {
            return false;
          }
          return true;
        });
        setUnselectedCartItemIds(nextUnselected);

        if (res.skipped_reasons_vi.length > 0) {
          showToast(
            res.merged_count > 0
              ? `Đã đưa ${res.merged_count} sản phẩm vào giỏ. ${res.skipped_reasons_vi[0]}`
              : res.skipped_reasons_vi[0],
            res.merged_count > 0 ? "success" : "error",
          );
        } else {
          showToast(`Đã đưa ${res.merged_count} sản phẩm vào giỏ hàng.`, "success");
        }
        return { ok: true, data: res };
      } catch (e) {
        const msg = e instanceof Error ? e.message : "Chưa thể đưa sản phẩm từ đơn cũ vào giỏ.";
        showToast(msg, "error");
        return { ok: false, message: msg };
      }
    },
    [setUnselectedCartItemIds, showToast],
  );

  const refreshStores = useCallback(async (options?: { silent?: boolean }) => {
    let savedLoc = "";
    try {
      savedLoc = window.localStorage.getItem(SELECTED_STORE_KEY) ?? "";
    } catch {
      savedLoc = "";
    }
    const showLoading = !options?.silent && !storesLoadedOnceRef.current;
    if (showLoading) {
      setStoresLoading(true);
    }
    if (!options?.silent) {
      setStoresError(null);
    }
    try {
      const rows = await sfFetch<StoreItem[]>("stores");
      storesLoadedOnceRef.current = true;
      setStores(rows);
      setStoresError(null);
      if (rows.length > 0) {
        const validSaved = savedLoc && rows.some((r) => r.location_id === savedLoc) ? savedLoc : "";
        setSelectedLocationIdState((prev) => {
          if (prev && rows.some((r) => r.location_id === prev)) return prev;
          return validSaved || rows[0].location_id;
        });
      }
    } catch (e) {
      if (savedLoc) {
        setSelectedLocationIdState((prev) => prev || savedLoc);
      }
      if (!options?.silent) {
        setStoresError(e instanceof Error ? e.message : "Không thể tải danh sách cơ sở lúc này.");
      }
    } finally {
      setStoresLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;

    const bootGuestTimer = window.setTimeout(() => {
      if (!active) return;
      const storedGuest = readGuestCart();
      guestCartRef.current = storedGuest;
      setGuestCartItems(storedGuest);
      if (!customerRef.current) {
        const validIds = new Set(storedGuest.map((it) => computeGuestItemId(it.sku, it.variant_id)));
        const guestUnsel = readUnselectedCartItemIds(GUEST_SELECTION_KEY).filter((id) => validIds.has(id));
        unselectedRef.current = guestUnsel;
        setUnselectedCartItemIdsState(guestUnsel);
        const storedGuestLoc = readStoredDeliveryLocation("guest");
        if (storedGuestLoc) {
          setManualDeliveryAddressState((prev) => prev ?? storedGuestLoc);
        }
      }
    }, 0);

    const bootStoresTimer = window.setTimeout(() => {
      if (active) void refreshStores();
    }, 0);

    const pathNow = typeof window !== "undefined" ? window.location.pathname : "";
    const pageLoadsFullCategories = pathNow === "/" || pathNow === "/products";
    const bootCatsTimer = window.setTimeout(
      () => {
        if (!active || categoriesLoadedRef.current) return;
        void refreshCategories();
      },
      pageLoadsFullCategories ? 2600 : 0,
    );

    const authTimer = window.setTimeout(() => {
      if (active) void refreshAuthAndCart();
    }, 0);

    const onGuestStorage = (ev: StorageEvent) => {
      if (ev.key === GUEST_CART_STORAGE_KEY && !customerRef.current) {
        const next = readGuestCart();
        guestCartRef.current = next;
        setGuestCartItems(next);
      }
    };
    window.addEventListener("storage", onGuestStorage);

    return () => {
      active = false;
      window.clearTimeout(bootGuestTimer);
      window.clearTimeout(bootStoresTimer);
      window.clearTimeout(bootCatsTimer);
      window.clearTimeout(authTimer);
      window.removeEventListener("storage", onGuestStorage);
      if (toastTimerRef.current) clearTimeout(toastTimerRef.current);
    };
  }, [refreshAuthAndCart, refreshCategories, refreshStores]);

  useEffect(() => {
    const initTimer = window.setTimeout(() => {
      setWishlistSkus(readStoredWishlist());
    }, 0);
    const onStorage = (e: StorageEvent) => {
      if (e.key === WISHLIST_STORAGE_KEY) {
        setWishlistSkus(readStoredWishlist());
      }
    };
    window.addEventListener("storage", onStorage);
    return () => {
      window.clearTimeout(initTimer);
      window.removeEventListener("storage", onStorage);
    };
  }, []);

  const isWishlisted = useCallback((sku: string) => wishlistSkus.includes(sku), [wishlistSkus]);

  const toggleWishlist = useCallback(
    (sku: string) => {
      const clean = sku.trim();
      if (!clean) return;
      let added = false;
      setWishlistSkus((prev) => {
        const exists = prev.includes(clean);
        const next = exists ? prev.filter((x) => x !== clean) : [clean, ...prev].slice(0, 40);
        added = !exists;
        try {
          window.localStorage.setItem(WISHLIST_STORAGE_KEY, JSON.stringify(next));
        } catch {
          // Ignore storage error
        }
        return next;
      });
      showToast(
        added ? "Đã lưu sản phẩm vào danh sách yêu thích." : "Đã bỏ khỏi danh sách yêu thích.",
        "success",
      );
    },
    [showToast],
  );

  const clearWishlist = useCallback(() => {
    setWishlistSkus([]);
    try {
      window.localStorage.removeItem(WISHLIST_STORAGE_KEY);
    } catch {
      // Ignore storage error
    }
    showToast("Đã xóa toàn bộ danh sách yêu thích.", "success");
  }, [showToast]);

  const selectedStore = useMemo(
    () => stores.find((s) => s.location_id === selectedLocationId) ?? stores[0] ?? null,
    [stores, selectedLocationId],
  );

  const deliveryAddress = useMemo(
    () =>
      resolveActiveDeliveryAddress({
        manualDeliveryAddress,
        savedAddresses,
      }),
    [manualDeliveryAddress, savedAddresses],
  );

  const cartView = useMemo<CartView>(() => {
    if (customer) {
      return serverCart ?? EMPTY_CART_VIEW;
    }
    return projectGuestCartToCartView(guestCartItems, selectedLocationId || null);
  }, [customer, serverCart, guestCartItems, selectedLocationId]);

  const cartCount = cartView.total_items_count;

  const cartQtyBySku = useMemo<Readonly<Record<string, number>>>(() => {
    const map: Record<string, number> = {};
    for (const line of cartView.items) {
      if (line.variant_id === null) {
        map[line.product_sku] = (map[line.product_sku] ?? 0) + line.quantity;
      }
    }
    return map;
  }, [cartView.items]);

  const toggleCartItemSelection = useCallback(
    (itemId: number) => {
      const cur = unselectedRef.current;
      if (cur.includes(itemId)) {
        setUnselectedCartItemIds(cur.filter((id) => id !== itemId));
      } else {
        setUnselectedCartItemIds([...cur, itemId]);
      }
    },
    [setUnselectedCartItemIds],
  );

  const selectAllCartItems = useCallback(
    (selectAll: boolean) => {
      if (selectAll) {
        setUnselectedCartItemIds([]);
      } else {
        setUnselectedCartItemIds(cartView.items.map((it) => it.item_id));
      }
    },
    [cartView.items, setUnselectedCartItemIds],
  );

  // Unified single-EventSource Storefront realtime hub (public + customer domains + cross-tab sync)
  const customerId = customer?.customer_id ?? null;

  useEffect(() => {
    if (!authReady) return;
    setStorefrontRealtimeAuthKey(customerId ?? "__guest__");
  }, [authReady, customerId]);

  useEffect(() => {
    if (!tabSenderIdRef.current) {
      tabSenderIdRef.current = `sftab_${Math.random().toString(36).slice(2, 10)}`;
    }
    cskhCursorRef.current = 0;
    seenCskhIdsRef.current.clear();

    let disposed = false;
    let cartSyncTimer: number | null = null;
    let notifSyncTimer: number | null = null;

    const scheduleSilentServerCartSync = () => {
      if (!customerRef.current) return;
      if (cartSyncTimer !== null) window.clearTimeout(cartSyncTimer);
      cartSyncTimer = window.setTimeout(() => {
        cartSyncTimer = null;
        const activeCust = customerRef.current;
        if (disposed || !activeCust) return;
        void sfFetch<CartView>("cart")
          .then((cart) => {
            if (!disposed && customerRef.current?.customer_id === activeCust.customer_id) {
              syncServerCart(cart);
            }
          })
          .catch(() => {});
      }, 220);
    };

    const scheduleNotificationRefresh = (bumpCskh: boolean) => {
      if (notifSyncTimer !== null) window.clearTimeout(notifSyncTimer);
      notifSyncTimer = window.setTimeout(() => {
        notifSyncTimer = null;
        if (disposed) return;
        if (customerRef.current) {
          void refreshNotifications();
        }
        if (bumpCskh) {
          setCskhStreamTick((v) => v + 1);
        }
      }, 200);
    };

    const unsubRealtime = subscribeStorefrontRealtimeDomains(
      ALL_STOREFRONT_REALTIME_DOMAINS,
      (changed) => {
        if (disposed) return;
        const set = new Set(changed);

        if (set.has("catalog_stock")) {
          invalidateInstantSearchCache();
          invalidatePromoFeedCache();
          setCatalogLiveTick((v) => v + 1);
          setVoucherRefreshTick((v) => v + 1);
          scheduleSilentServerCartSync();
        }

        if (set.has("vouchers_promos") || set.has("customer_vouchers_loyalty")) {
          invalidatePromoFeedCache();
          setVoucherRefreshTick((v) => v + 1);
          if (set.has("customer_vouchers_loyalty")) {
            setLoyaltyLiveTick((v) => v + 1);
          }
          scheduleSilentServerCartSync();
        }

        if (set.has("stores_cms")) {
          invalidatePromoFeedCache();
          void refreshStores({ silent: true });
          void refreshCategories();
          setCmsLiveTick((v) => v + 1);
        }

        if (set.has("reviews_public")) {
          setReviewsLiveTick((v) => v + 1);
        }

        if (set.has("customer_cart")) {
          setCartLiveTick((v) => v + 1);
          scheduleSilentServerCartSync();
        }

        if (set.has("customer_orders")) {
          setOrdersLiveTick((v) => v + 1);
          setLoyaltyLiveTick((v) => v + 1);
          scheduleNotificationRefresh(false);
        }

        if (set.has("customer_cskh")) {
          scheduleNotificationRefresh(true);
        }
      },
    );

    const unsubExpired = subscribeStorefrontSessionExpired(() => {
      if (disposed) return;
      setCskhUnreadCount(0);
      setCskhUnreadTicketsCount(0);
      setOrdersAwaitingActionCount(0);
      customerRef.current = null;
      setCustomer(null);
      serverCartRef.current = null;
      setServerCart(null);
      const storedGuest = readGuestCart();
      guestCartRef.current = storedGuest;
      setGuestCartItems(storedGuest);
    });

    const bootTimer = window.setTimeout(() => {
      if (!disposed && customerId) {
        void refreshNotifications();
      }
    }, 0);

    const handlePing = (ping: SfCrossTabPing | null) => {
      if (
        !disposed &&
        ping &&
        ping.senderId !== tabSenderIdRef.current &&
        customerRef.current?.customer_id === ping.customerId
      ) {
        void refreshNotifications();
        setCskhStreamTick((v) => v + 1);
      }
    };

    let bc: BroadcastChannel | null = null;
    if (typeof BroadcastChannel !== "undefined") {
      try {
        bc = new BroadcastChannel(SF_NOTIF_CHANNEL);
        notifChannelRef.current = bc;
        bc.onmessage = (ev: MessageEvent) => handlePing((ev.data ?? null) as SfCrossTabPing | null);
      } catch {
        bc = null;
        notifChannelRef.current = null;
      }
    }

    const onStorage = (ev: StorageEvent) => {
      if (ev.key !== SF_NOTIF_STORAGE_KEY || !ev.newValue) return;
      try {
        handlePing(JSON.parse(ev.newValue) as SfCrossTabPing);
      } catch {
        // ignore
      }
    };

    window.addEventListener("storage", onStorage);

    return () => {
      disposed = true;
      window.clearTimeout(bootTimer);
      if (cartSyncTimer !== null) window.clearTimeout(cartSyncTimer);
      if (notifSyncTimer !== null) window.clearTimeout(notifSyncTimer);
      unsubRealtime();
      unsubExpired();
      if (bc) {
        bc.close();
        if (notifChannelRef.current === bc) notifChannelRef.current = null;
      }
      window.removeEventListener("storage", onStorage);
    };
  }, [customerId, refreshCategories, refreshNotifications, refreshStores, syncServerCart]);

  const logout = useCallback(async () => {
    try {
      await sfFetch("auth/logout", { method: "POST" });
    } finally {
      customerRef.current = null;
      setCustomer(null);
      serverCartRef.current = null;
      setServerCart(null);
      setSavedAddresses([]);
      setSavedAddressesLoaded(true);
      setManualDeliveryAddressState(null);
      clearStoredDeliveryLocation(true);
      setScanLocation(null);
      setDistanceKmByStoreId({});
      setCskhUnreadCount(0);
      setCskhUnreadTicketsCount(0);
      setOrdersAwaitingActionCount(0);
      cskhCursorRef.current = 0;
      seenCskhIdsRef.current.clear();
      const storedGuest = readGuestCart();
      guestCartRef.current = storedGuest;
      setGuestCartItems(storedGuest);
      const guestUnsel = readUnselectedCartItemIds(GUEST_SELECTION_KEY);
      unselectedRef.current = guestUnsel;
      setUnselectedCartItemIdsState(guestUnsel);
    }
  }, []);

  const locationReady = !storesLoading;

  const ctxValue = useMemo<StorefrontCtx>(
    () => ({
      customer,
      authReady,
      stores,
      storesLoading,
      storesError,
      locationReady,
      refreshStores,
      categories,
      ingestCategories,
      selectedLocationId,
      selectedStore,
      setSelectedLocationId,
      savedAddresses,
      savedAddressesLoaded,
      refreshSavedAddresses,
      deliveryAddress,
      setManualDeliveryAddress,
      clearDeliveryAddress,
      scanLocation,
      distanceKmByStoreId,
      setScanResult,
      cartCount,
      cartView,
      guestCartItems,
      cartQtyBySku,
      unselectedCartItemIds,
      setUnselectedCartItemIds,
      toggleCartItemSelection,
      selectAllCartItems,
      miniCartOpen,
      openMiniCart,
      closeMiniCart,
      cskhUnreadCount: customer ? cskhUnreadCount : 0,
      cskhUnreadTicketsCount: customer ? cskhUnreadTicketsCount : 0,
      ordersAwaitingActionCount: customer ? ordersAwaitingActionCount : 0,
      cskhStreamTick,
      voucherRefreshTick,
      catalogLiveTick,
      cmsLiveTick,
      reviewsLiveTick,
      cartLiveTick,
      ordersLiveTick,
      loyaltyLiveTick,
      bumpVoucherRefresh,
      wishlistSkus,
      isWishlisted,
      toggleWishlist,
      clearWishlist,
      toast,
      showToast,
      clearToast,
      addToCart,
      setCartItemQuantity,
      removeCartLine,
      mergeItemsIntoCart,
      syncServerCart,
      refreshAuthAndCart,
      refreshNotifications,
      refreshCategories,
      logout,
    }),
    [
      customer,
      authReady,
      stores,
      storesLoading,
      storesError,
      locationReady,
      refreshStores,
      categories,
      ingestCategories,
      selectedLocationId,
      selectedStore,
      setSelectedLocationId,
      savedAddresses,
      savedAddressesLoaded,
      refreshSavedAddresses,
      deliveryAddress,
      setManualDeliveryAddress,
      clearDeliveryAddress,
      scanLocation,
      distanceKmByStoreId,
      setScanResult,
      cartCount,
      cartView,
      guestCartItems,
      cartQtyBySku,
      unselectedCartItemIds,
      setUnselectedCartItemIds,
      toggleCartItemSelection,
      selectAllCartItems,
      miniCartOpen,
      openMiniCart,
      closeMiniCart,
      cskhUnreadCount,
      cskhUnreadTicketsCount,
      ordersAwaitingActionCount,
      cskhStreamTick,
      voucherRefreshTick,
      catalogLiveTick,
      cmsLiveTick,
      reviewsLiveTick,
      cartLiveTick,
      ordersLiveTick,
      loyaltyLiveTick,
      bumpVoucherRefresh,
      wishlistSkus,
      isWishlisted,
      toggleWishlist,
      clearWishlist,
      toast,
      showToast,
      clearToast,
      addToCart,
      setCartItemQuantity,
      removeCartLine,
      mergeItemsIntoCart,
      syncServerCart,
      refreshAuthAndCart,
      refreshNotifications,
      refreshCategories,
      logout,
    ],
  );

  return <Ctx.Provider value={ctxValue}>{children}</Ctx.Provider>;
}

export function useStorefront(): StorefrontCtx {
  const ctx = useContext(Ctx);
  if (!ctx) {
    throw new Error("useStorefront must be used inside StorefrontProvider");
  }
  return ctx;
}
