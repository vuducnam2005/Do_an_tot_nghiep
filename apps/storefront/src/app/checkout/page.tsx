"use client";

import { Suspense, useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertCircle,
  Award,
  CalendarClock,
  CheckCircle2,
  Clock,
  CreditCard,
  Loader2,
  MapPin,
  Package,
  PencilLine,
  Plus,
  QrCode,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Truck,
  X,
  Zap,
} from "lucide-react";
import {
  StorefrontApiError,
  type CartRecommendationsResponse,
  type CustomerLoyaltyAccount,
  type PhotoStatus,
  type PublicDeliveryTimeSlot,
  type PublicStoreTimeSlotsResponse,
  type RecommendedProductCardItem,
  formatDateTimeVi,
  formatVnd,
  sfFetch,
  storefrontMediaUrl,
  type NearestStoreItem,
  type NearestStoresResponse,
  type ShippingQuoteResponse,
} from "@/lib/api";
import { useCelebration } from "@/components/celebration-fireworks-provider";
import { useStorefront } from "@/components/storefront-provider";
import { addressRowToDeliveryLocation } from "@/lib/delivery-location";
import {
  AddressPicker,
  type VerifiedAddressSelection,
} from "@/components/address-picker";
import {
  buildCheckoutPreviewFingerprint,
  buildCheckoutUrlWithItems,
  buildCheckoutUrlWithLocation,
  parseSelectedCartItemIdsParam,
  resolveCheckoutLocationId,
} from "@/lib/checkout-selection";
import { AnimatedVndCounter } from "@/components/animated-vnd-counter";
import { Breadcrumbs } from "@/components/breadcrumbs";
import { OrderProductLineCard } from "@/components/order-product-line-card";
import { VoucherWallet } from "@/components/voucher-wallet";
import { SCHEDULED_PICKUP_COPY, isScheduledPickup, type ScheduledPickupMode } from "@/lib/scheduled-pickup";

interface PaymentMethodOption {
  code: "BANK_TRANSFER_MANUAL" | "VNPAY" | "SEPAY";
  label_vi: string;
  description_vi: string;
  enabled: boolean;
  requires_manual_verification: boolean;
  bank_info: {
    bank_short_name: string;
    bank_name: string;
    account_number: string;
    account_name: string;
  } | null;
}

interface PaymentMethodsResp {
  default_method: "BANK_TRANSFER_MANUAL" | "VNPAY" | "SEPAY" | null;
  methods: PaymentMethodOption[];
}

interface AddressRow {
  address_id: string;
  label: string;
  recipient_name: string;
  recipient_phone: string;
  street_address: string;
  ward_name: string | null;
  district_name: string;
  city_name: string;
  normalized_address?: string | null;
  delivery_note?: string | null;
  latitude?: number | null;
  longitude?: number | null;
  geo_verification_status?: string;
  is_default: boolean;
}

interface PreviewLine {
  product_sku: string;
  product_code?: string | null;
  slug?: string | null;
  product_name: string;
  category?: string | null;
  brand_name?: string | null;
  pack_spec?: string | null;
  variant_id?: string | null;
  variant_name?: string | null;
  unit_label?: string | null;
  image_url?: string | null;
  photo_status?: PhotoStatus;
  specifications?: Record<string, string>;
  quantity: number;
  quantity_label_vi?: string;
  base_quantity_label_vi?: string | null;
  unit_price_vnd?: number;
  original_unit_price_vnd?: number | null;
  promo_discount_pct?: number;
  line_subtotal_vnd: number;
  line_discount_vnd: number;
  line_tax_vnd: number;
  line_net_vnd: number;
  sellable_qty: number;
  status: string;
  note_vi: string;
}

interface PreviewResp {
  can_place_order: boolean;
  requires_payment_now: boolean;
  location_id: string;
  location_name: string;
  fulfillment_mode: string;
  lines: PreviewLine[];
  subtotal_vnd: number;
  discount_vnd: number;
  shipping_fee_vnd: number;
  tax_vnd: number;
  total_payable_vnd: number;
  coupon_applied: string | null;
  coupon_message_vi: string | null;
  shipping_quote_id?: string | null;
  shipping_quote_expires_at?: string | null;
  shipping_policy_version?: number | null;
  shipping_distance_basis?: string | null;
  shipping_distance_m?: number | null;
  shipping_distance_km?: number | null;
  shipping_chargeable_extra_km?: number | null;
  shipping_policy_summary_vi?: string | null;
  delivery_slot_date?: string | null;
  delivery_slot_code?: string | null;
  delivery_slot_label_vi?: string | null;
  loyalty_available_points?: number;
  loyalty_max_redeemable_points?: number;
  loyalty_points_redeemed?: number;
  loyalty_discount_vnd?: number;
  loyalty_estimated_earn_points?: number;
  scheduled_pickup_mode: ScheduledPickupMode | null;
  blocking_reasons_vi: string[];
  alternative_branches: { location_id: string; location_name: string }[];
}

function createOrderIdempotencyKey(): string {
  return `ord_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
}

function redirectToPaymentUrl(url: string): void {
  window.location.assign(url);
}

function CheckoutPageInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const {
    customer,
    authReady,
    stores,
    selectedStore,
    selectedLocationId,
    setSelectedLocationId,
    savedAddresses,
    savedAddressesLoaded,
    deliveryAddress,
    setManualDeliveryAddress,
    refreshSavedAddresses,
    cartView,
    addToCart,
    refreshAuthAndCart,
    catalogLiveTick,
    voucherRefreshTick,
    cartLiveTick,
    loyaltyLiveTick,
    cmsLiveTick,
  } = useStorefront();
  const { fireGrandFireworks } = useCelebration();
  const customerId = customer?.customer_id ?? null;

  const buyNowModeParam = searchParams.get("mode");
  const buyNowSkuParam = (searchParams.get("sku") ?? "").trim();
  const buyNowPidParam = (searchParams.get("product_id") ?? "").trim();
  const buyNowQtyRawParam = searchParams.get("qty") ?? "1";
  const buyNowVariantIdParam = (searchParams.get("variant_id") ?? "").trim() || null;

  const buyNowItem = useMemo(() => {
    if (buyNowModeParam !== "buy_now") return null;
    if (!buyNowSkuParam && !buyNowPidParam) return null;
    const rawQty = Number(buyNowQtyRawParam);
    const qty = Number.isFinite(rawQty) && rawQty >= 1 ? Math.min(500, Math.round(rawQty)) : 1;
    return {
      product_sku: buyNowSkuParam || null,
      product_id: buyNowPidParam || null,
      variant_id: buyNowVariantIdParam,
      quantity: qty,
    };
  }, [buyNowModeParam, buyNowSkuParam, buyNowPidParam, buyNowQtyRawParam, buyNowVariantIdParam]);

  const itemsParamRaw = buyNowItem ? null : searchParams.get("items");
  const selectedCartItemIds = useMemo(
    () => parseSelectedCartItemIdsParam(itemsParamRaw),
    [itemsParamRaw],
  );
  const selectedItemsKey = useMemo(
    () => (selectedCartItemIds ? selectedCartItemIds.join(",") : "ALL"),
    [selectedCartItemIds],
  );
  const [checkoutRecs, setCheckoutRecs] = useState<RecommendedProductCardItem[]>([]);
  const [addingRecSku, setAddingRecSku] = useState<string | null>(null);

  const [mode, setMode] = useState<"PICKUP_IN_STOCK" | "DELIVERY" | ScheduledPickupMode>("PICKUP_IN_STOCK");
  const [fetchedAddresses, setAddresses] = useState<AddressRow[]>([]);
  const [addressesFetchedForCustomerId, setAddressesFetchedForCustomerId] = useState<string | null>(null);
  const [selectedAddressId, setAddressId] = useState("");
  const [showNewAddrForm, setShowNewAddrForm] = useState(false);
  const [newRecipientName, setNewRecipientName] = useState("");
  const [newRecipientPhone, setNewRecipientPhone] = useState("");
  const [newVerifiedPlace, setNewVerifiedPlace] = useState<VerifiedAddressSelection | null>(null);
  const [savingAddr, setSavingAddr] = useState(false);

  const [nearestRank, setNearestRank] = useState<NearestStoresResponse | null>(null);
  const [rankingBusy, setRankingBusy] = useState(false);
  const [quote, setQuote] = useState<ShippingQuoteResponse | null>(null);
  const [quoteError, setQuoteError] = useState<string | null>(null);

  const initialCouponParam = (searchParams.get("coupon") ?? "").trim().toUpperCase();
  const [couponCode, setCouponCode] = useState(initialCouponParam);
  const [appliedCoupon, setAppliedCoupon] = useState(initialCouponParam);
  const [timeSlotsResp, setTimeSlotsResp] = useState<PublicStoreTimeSlotsResponse | null>(null);
  const [selectedSlot, setSelectedSlot] = useState<{ date: string; code: string; label: string } | null>(null);
  const [loyaltyAcct, setLoyaltyAcct] = useState<CustomerLoyaltyAccount | null>(null);
  const [redeemPoints, setRedeemPoints] = useState(0);
  const [customerNote, setCustomerNote] = useState("");
  const [invoiceRequested, setInvoiceRequested] = useState(false);
  const [invoiceCompany, setInvoiceCompany] = useState("");
  const [invoiceTaxCode, setInvoiceTaxCode] = useState("");
  const [invoiceEmail, setInvoiceEmail] = useState("");
  const [invoiceAddress, setInvoiceAddress] = useState("");
  const [preview, setPreview] = useState<PreviewResp | null>(null);
  const [previewFp, setPreviewFp] = useState("");
  const [cachedLines, setCachedLines] = useState<PreviewLine[]>([]);
  const [previewingRaw, setPreviewing] = useState(false);
  const [placing, setPlacing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [errorDetails, setErrorDetails] = useState<string[] | null>(null);
  const [paymentMethods, setPaymentMethods] = useState<PaymentMethodOption[]>([]);
  const [methodsLoading, setMethodsLoading] = useState(true);
  const [methodsError, setMethodsError] = useState<string | null>(null);
  const [selectedPaymentMethod, setSelectedPaymentMethod] = useState<string>("");

  const previewSeqRef = useRef(0);
  const previewAbortRef = useRef<AbortController | null>(null);
  const orderIdempRef = useRef<{ fingerprint: string; key: string } | null>(null);
  const didApplyParamLocRef = useRef(false);

  const paramLoc = (searchParams.get("location_id") ?? "").trim();
  const validStoreIds = useMemo(() => stores.map((s) => s.location_id), [stores]);
  const validParamLoc = paramLoc && validStoreIds.includes(paramLoc) ? paramLoc : "";
  const effectiveLoc = resolveCheckoutLocationId({
    selectedLocationId,
    urlLocationId: validParamLoc,
    validStoreIds,
  });
  const addresses: AddressRow[] = useMemo(
    () =>
      fetchedAddresses.length > 0 || addressesFetchedForCustomerId === customerId
        ? fetchedAddresses
        : savedAddresses,
    [fetchedAddresses, addressesFetchedForCustomerId, customerId, savedAddresses],
  );
  const addressesLoading = Boolean(
    customerId && !savedAddressesLoaded && addressesFetchedForCustomerId !== customerId,
  );
  const deliveryAddrIdPref = deliveryAddress?.address_id ?? null;
  const defaultAddressId = useMemo(() => {
    if (addresses.length === 0) return "";
    const matchedDelivery = deliveryAddrIdPref
      ? addresses.find((r) => r.address_id === deliveryAddrIdPref)
      : undefined;
    const def =
      matchedDelivery ??
      addresses.find(
        (r) =>
          r.is_default &&
          r.latitude != null &&
          r.longitude != null &&
          r.geo_verification_status !== "UNVERIFIED",
      ) ??
      addresses.find(
        (r) =>
          r.latitude != null &&
          r.longitude != null &&
          r.geo_verification_status !== "UNVERIFIED",
      ) ??
      addresses.find((r) => r.is_default) ??
      addresses[0];
    return def ? def.address_id : "";
  }, [addresses, deliveryAddrIdPref]);
  const addressId =
    selectedAddressId && addresses.some((r) => r.address_id === selectedAddressId)
      ? selectedAddressId
      : defaultAddressId;
  const previewing =
    previewingRaw &&
    Boolean(authReady && customerId && effectiveLoc && !(mode === "DELIVERY" && !addressId));
  const chosenAddress = addresses.find((a) => a.address_id === addressId) ?? null;

  const buyNowKey = buyNowItem
    ? `${buyNowItem.product_sku ?? buyNowItem.product_id}:${buyNowItem.variant_id ?? ""}:${buyNowItem.quantity}`
    : "CART";
  const deliverySlotKey = selectedSlot ? `${selectedSlot.date}:${selectedSlot.code}` : "";
  const currentPreviewFp = buildCheckoutPreviewFingerprint({
    locationId: effectiveLoc,
    mode,
    addressId,
    couponCode: appliedCoupon,
    buyNowKey,
    selectedItemsKey,
    deliverySlotKey,
    redeemPoints,
  });
  const isPreviewFresh = Boolean(preview && previewFp === currentPreviewFp);

  // Sync initial URL `?location_id=` ONCE on mount so user switches on Checkout or Header are NEVER reverted!
  useEffect(() => {
    if (didApplyParamLocRef.current || stores.length === 0) return;
    didApplyParamLocRef.current = true;
    if (validParamLoc && validParamLoc !== selectedLocationId) {
      setSelectedLocationId(validParamLoc);
    }
  }, [stores.length, validParamLoc, selectedLocationId, setSelectedLocationId]);

  // Keep `?location_id=` URL parameter aligned whenever user switches branch (e.g. from SiteShell Header)
  useEffect(() => {
    if (!didApplyParamLocRef.current || !selectedLocationId || !paramLoc) return;
    if (paramLoc !== selectedLocationId && validStoreIds.includes(selectedLocationId)) {
      router.replace(buildCheckoutUrlWithLocation(searchParams.toString(), selectedLocationId), {
        scroll: false,
      });
    }
  }, [selectedLocationId, paramLoc, validStoreIds, router, searchParams]);

  const handleSelectBranch = useCallback(
    (nextLocId: string) => {
      const trimmed = nextLocId.trim();
      if (!trimmed) return;
      didApplyParamLocRef.current = true;
      setSelectedLocationId(trimmed);
      // Cửa hàng khác có thể còn sẵn hàng, nên bắt đầu lại từ nhận ngay tại quầy.
      setMode((current) => (isScheduledPickup(current) ? "PICKUP_IN_STOCK" : current));
      setQuote(null);
      setQuoteError(null);
      setError(null);
      setErrorDetails(null);
      if (paramLoc || searchParams.has("location_id")) {
        router.replace(buildCheckoutUrlWithLocation(searchParams.toString(), trimmed), {
          scroll: false,
        });
      }
    },
    [paramLoc, router, searchParams, setSelectedLocationId],
  );
  const enabledPaymentMethods = paymentMethods.filter((m) => m.enabled);
  const chosenPaymentMethod =
    enabledPaymentMethods.find((m) => m.code === selectedPaymentMethod) ??
    enabledPaymentMethods[0] ??
    null;

  useEffect(() => {
    let active = true;
    sfFetch<PaymentMethodsResp>("payment-methods")
      .then((res) => {
        if (!active) return;
        setPaymentMethods(res.methods);
        const firstEnabled = res.default_method ?? res.methods.find((m) => m.enabled)?.code ?? "";
        setSelectedPaymentMethod((prev) =>
          res.methods.some((m) => m.enabled && m.code === prev) ? prev : firstEnabled,
        );
      })
      .catch((e) => {
        if (!active) return;
        setMethodsError(
          e instanceof Error ? e.message : "Không thể tải danh sách phương thức thanh toán.",
        );
      })
      .finally(() => {
        if (active) setMethodsLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    if (!customer) return;
    let active = true;
    sfFetch<AddressRow[]>("addresses")
      .then((rows) => {
        if (!active) return;
        setNewRecipientName((prev) => prev || customer.full_name);
        setNewRecipientPhone((prev) => prev || customer.phone || "");
        setAddresses(rows);
        if (rows.length === 0) setShowNewAddrForm(true);
      })
      .catch(() => {
        if (active) {
          setNewRecipientName((prev) => prev || customer.full_name);
          setNewRecipientPhone((prev) => prev || customer.phone || "");
        }
      })
      .finally(() => {
        if (active) setAddressesFetchedForCustomerId(customer.customer_id);
      });
    return () => {
      active = false;
    };
  }, [customer]);

  // Rank stores when DELIVERY address has verified coords (use StorefrontProvider cartView directly, zero extra GET /cart)
  const chosenAddrLat = chosenAddress?.latitude ?? null;
  const chosenAddrLng = chosenAddress?.longitude ?? null;
  const chosenGeoOk = Boolean(
    customerId &&
      mode === "DELIVERY" &&
      chosenAddrLat !== null &&
      chosenAddrLng !== null,
  );
  const rankCartItemsPayload = useMemo(() => {
    if (buyNowItem && buyNowItem.product_sku) {
      return [
        {
          sku: buyNowItem.product_sku,
          variant_id: buyNowItem.variant_id,
          quantity: buyNowItem.quantity,
        },
      ];
    }
    const selSet = selectedCartItemIds ? new Set(selectedCartItemIds) : null;
    const filtered = selSet
      ? cartView.items.filter((it) => selSet.has(it.item_id))
      : cartView.items;
    return filtered.map((it) => ({
      sku: it.product_sku,
      variant_id: it.variant_id,
      quantity: it.quantity,
    }));
  }, [buyNowItem, cartView.items, selectedCartItemIds]);
  const rankCartItemsKey = useMemo(
    () =>
      rankCartItemsPayload
        .map((it) => `${it.sku}:${it.variant_id ?? ""}:${it.quantity}`)
        .join("|"),
    [rankCartItemsPayload],
  );

  useEffect(() => {
    if (!chosenGeoOk || chosenAddrLat === null || chosenAddrLng === null) {
      return;
    }
    let active = true;
    const ctrl = new AbortController();
    const t = window.setTimeout(() => {
      if (!active) return;
      setRankingBusy(true);
      sfFetch<NearestStoresResponse>("stores/nearest", {
        method: "POST",
        signal: ctrl.signal,
        body: JSON.stringify({
          latitude: chosenAddrLat,
          longitude: chosenAddrLng,
          cart_items: rankCartItemsPayload,
        }),
      })
        .then((res) => {
          if (active && !ctrl.signal.aborted) setNearestRank(res);
        })
        .catch(() => {
          if (active && !ctrl.signal.aborted) setNearestRank(null);
        })
        .finally(() => {
          if (active && !ctrl.signal.aborted) setRankingBusy(false);
        });
    }, 40);
    return () => {
      active = false;
      window.clearTimeout(t);
      ctrl.abort();
    };
  }, [chosenGeoOk, chosenAddrLat, chosenAddrLng, rankCartItemsKey, rankCartItemsPayload]);

  useEffect(() => {
    if (!customer) return;
    let active = true;
    sfFetch<CustomerLoyaltyAccount>("account/loyalty")
      .then((res) => {
        if (active) setLoyaltyAcct(res);
      })
      .catch(() => {
        if (active) setLoyaltyAcct(null);
      });
    return () => {
      active = false;
    };
  }, [customer, loyaltyLiveTick]);

  useEffect(() => {
    if (!effectiveLoc) return;
    let active = true;
    sfFetch<PublicStoreTimeSlotsResponse>(`stores/${encodeURIComponent(effectiveLoc)}/time-slots`)
      .then((res) => {
        if (!active) return;
        setTimeSlotsResp(res);
        setSelectedSlot((prev) => {
          if (
            prev &&
            res.slots.some((s) => s.available && s.slot_date === prev.date && s.slot_code === prev.code)
          ) {
            return prev;
          }
          const firstAvail = res.slots.find((s) => s.available);
          return firstAvail
            ? { date: firstAvail.slot_date, code: firstAvail.slot_code, label: firstAvail.label_vi }
            : null;
        });
      })
      .catch(() => {
        if (active) setTimeSlotsResp(null);
      });
    return () => {
      active = false;
    };
  }, [effectiveLoc, cmsLiveTick]);

  const selectedSlotDate = selectedSlot?.date ?? null;
  const selectedSlotCode = selectedSlot?.code ?? null;

  const runPreview = useCallback(
    async (
      couponOverride?: string,
      preserveError = false,
      redeemOverride?: number,
      options?: { silent?: boolean },
    ) => {
      if (!effectiveLoc || !customerId) return;
      if (mode === "DELIVERY" && !addressId) {
        setPreviewing(false);
        return;
      }
      const couponToUse = (couponOverride ?? appliedCoupon).trim();
      const redeemToUse = Math.max(0, Math.round(redeemOverride ?? redeemPoints));
      const activeSelectedIds = selectedItemsKey === "ALL" ? null : parseSelectedCartItemIdsParam(selectedItemsKey);
      const activeSlotKey = selectedSlotDate && selectedSlotCode ? `${selectedSlotDate}:${selectedSlotCode}` : "";
      const targetFp = buildCheckoutPreviewFingerprint({
        locationId: effectiveLoc,
        mode,
        addressId,
        couponCode: couponToUse,
        buyNowKey,
        selectedItemsKey,
        deliverySlotKey: activeSlotKey,
        redeemPoints: redeemToUse,
      });
      const seq = ++previewSeqRef.current;
      if (previewAbortRef.current) previewAbortRef.current.abort();
      const ctrl = new AbortController();
      previewAbortRef.current = ctrl;
      if (!options?.silent) {
        setPreviewing(true);
      }
      if (!preserveError) {
        setError(null);
        setErrorDetails(null);
      }
      setQuoteError(null);
      try {
        // Single atomic round-trip: POST /checkout/preview computes shipping distance/fee AND issues shipping_quote_id.
        const res = await sfFetch<PreviewResp>("checkout/preview", {
          method: "POST",
          signal: ctrl.signal,
          body: JSON.stringify({
            location_id: effectiveLoc,
            fulfillment_mode: mode,
            address_id: mode === "DELIVERY" ? addressId || null : null,
            coupon_code: couponToUse || null,
            shipping_quote_id: null,
            delivery_slot_date: selectedSlotDate,
            delivery_slot_code: selectedSlotCode,
            redeem_points: redeemToUse,
            ...(buyNowItem ? { buy_now_item: buyNowItem } : {}),
            ...(!buyNowItem && activeSelectedIds ? { selected_cart_item_ids: activeSelectedIds } : {}),
          }),
        });
        if (previewSeqRef.current !== seq || ctrl.signal.aborted) return;
        if (mode === "DELIVERY" && res.shipping_quote_id) {
          setQuote({
            quote_id: res.shipping_quote_id,
            location_id: res.location_id,
            location_name: res.location_name,
            fulfillment_mode: res.fulfillment_mode,
            policy_version: res.shipping_policy_version ?? 1,
            distance_basis: res.shipping_distance_basis ?? "HAVERSINE_GEODESIC",
            distance_m: res.shipping_distance_m ?? 0,
            distance_km: res.shipping_distance_km ?? 0,
            chargeable_extra_km: res.shipping_chargeable_extra_km ?? 0,
            shipping_fee_vnd: res.shipping_fee_vnd,
            expires_at: res.shipping_quote_expires_at ?? "",
            policy_summary_vi: res.shipping_policy_summary_vi ?? "",
          });
          setQuoteError(null);
        } else {
          setQuote(null);
          if (mode === "DELIVERY" && !res.shipping_quote_id) {
            const deliveryBlock = res.blocking_reasons_vi.find((r) =>
              /địa chỉ|tọa độ|bán kính|giao hàng|tính phí/i.test(r),
            );
            setQuoteError(deliveryBlock ?? null);
          }
        }
        setPreview(res);
        setPreviewFp(targetFp);
        setCachedLines(res.lines);
      } catch (e) {
        if (ctrl.signal.aborted || previewSeqRef.current !== seq) return;
        setPreview(null);
        setPreviewFp("");
        const msg = e instanceof Error ? e.message : "Không thể kiểm tra điều kiện đặt hàng.";
        if (mode === "DELIVERY") {
          setQuote(null);
          setQuoteError(msg);
        }
        setError(msg);
      } finally {
        if (previewSeqRef.current === seq) {
          setPreviewing(false);
        }
      }
    },
    [effectiveLoc, customerId, mode, addressId, appliedCoupon, redeemPoints, selectedSlotDate, selectedSlotCode, buyNowItem, buyNowKey, selectedItemsKey],
  );

  useEffect(() => {
    if (!authReady || !customerId || !effectiveLoc || (mode === "DELIVERY" && !addressId)) {
      if (previewAbortRef.current) {
        previewAbortRef.current.abort();
        previewAbortRef.current = null;
      }
      previewSeqRef.current += 1;
      return;
    }
    const t = window.setTimeout(() => {
      void runPreview();
    }, 40);
    return () => {
      window.clearTimeout(t);
      if (previewAbortRef.current) {
        previewAbortRef.current.abort();
        previewAbortRef.current = null;
      }
    };
  }, [authReady, customerId, effectiveLoc, mode, addressId, appliedCoupon, redeemPoints, deliverySlotKey, runPreview]);

  useEffect(() => {
    if (
      !authReady ||
      !customerId ||
      !effectiveLoc ||
      placing ||
      savingAddr ||
      (mode === "DELIVERY" && !addressId)
    ) {
      return;
    }
    if (
      catalogLiveTick === 0 &&
      voucherRefreshTick === 0 &&
      cartLiveTick === 0 &&
      loyaltyLiveTick === 0 &&
      cmsLiveTick === 0
    ) {
      return;
    }
    const timer = window.setTimeout(() => {
      void runPreview(undefined, true, undefined, { silent: true });
    }, 120);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [catalogLiveTick, voucherRefreshTick, cartLiveTick, loyaltyLiveTick, cmsLiveTick]);

  const checkoutSkuSig = useMemo(() => {
    const lines = preview?.lines ?? cachedLines;
    return lines.map((l) => l.product_sku).sort().join(",");
  }, [preview, cachedLines]);

  useEffect(() => {
    if (!customerId || !checkoutSkuSig) return;
    let active = true;
    sfFetch<CartRecommendationsResponse>("recommendations/cart", {
      method: "POST",
      body: JSON.stringify({
        product_skus: checkoutSkuSig.split(",").filter(Boolean),
        location_id: effectiveLoc || null,
        limit: 4,
      }),
    })
      .then((res) => {
        if (active) setCheckoutRecs(res.items);
      })
      .catch(() => {
        if (active) setCheckoutRecs([]);
      });
    return () => {
      active = false;
    };
  }, [customerId, checkoutSkuSig, effectiveLoc]);

  async function saveNewDeliveryAddress(e: React.FormEvent) {
    e.preventDefault();
    if (!newVerifiedPlace) {
      setError("Vui lòng chọn địa chỉ từ gợi ý, chạm chọn trên bản đồ hoặc dùng vị trí hiện tại trước khi lưu.");
      return;
    }
    setSavingAddr(true);
    setError(null);
    try {
      const created = await sfFetch<AddressRow>("addresses", {
        method: "POST",
        body: JSON.stringify({
          label: "Giao hàng",
          recipient_name: newRecipientName.trim() || customer?.full_name || "Khách hàng",
          recipient_phone: newRecipientPhone.trim() || customer?.phone || "0900000000",
          city_name: newVerifiedPlace.city_name || "Thành phố Hà Nội",
          district_name: newVerifiedPlace.district_name || "Hà Nội",
          ward_name: newVerifiedPlace.ward_name || null,
          street_address: newVerifiedPlace.street_address,
          normalized_address: newVerifiedPlace.display,
          delivery_note: newVerifiedPlace.delivery_note || null,
          latitude: newVerifiedPlace.latitude,
          longitude: newVerifiedPlace.longitude,
          vietmap_ref_id: newVerifiedPlace.ref_id,
          geo_verification_status: newVerifiedPlace.geo_verification_status,
          is_default: addresses.length === 0,
        }),
      });
      setAddresses((prev) => [created, ...prev]);
      setAddressId(created.address_id);
      const deliveryLoc = addressRowToDeliveryLocation(created);
      if (deliveryLoc) {
        setManualDeliveryAddress(deliveryLoc);
      }
      void refreshSavedAddresses();
      setQuote(null);
      setQuoteError(null);
      setNewVerifiedPlace(null);
      setShowNewAddrForm(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể lưu địa chỉ giao hàng.");
    } finally {
      setSavingAddr(false);
    }
  }

  async function placeOrder() {
    if (!effectiveLoc) return;
    if (mode === "DELIVERY" && !preview?.shipping_quote_id && !quote?.quote_id) {
      setError("Báo giá phí giao hàng chưa sẵn sàng. Vui lòng tính lại phí giao trước khi đặt.");
      return;
    }
    setPlacing(true);
    setError(null);
    setErrorDetails(null);
    try {
      const methodToUse = chosenPaymentMethod?.code ?? null;
      const activeQuoteForOrder = mode === "DELIVERY" ? (preview?.shipping_quote_id ?? quote?.quote_id ?? null) : null;
      const checkoutFp = [
        effectiveLoc,
        mode,
        mode === "DELIVERY" ? addressId : "",
        activeQuoteForOrder ?? "",
        appliedCoupon.trim().toUpperCase(),
        deliverySlotKey,
        String(redeemPoints),
        methodToUse ?? "",
        String(preview?.total_payable_vnd ?? 0),
        buyNowItem ? `${buyNowItem.product_sku ?? buyNowItem.product_id}:${buyNowItem.variant_id ?? ""}:${buyNowItem.quantity}` : `CART:${selectedItemsKey}`,
      ].join("|");
      if (!orderIdempRef.current || orderIdempRef.current.fingerprint !== checkoutFp) {
        orderIdempRef.current = { fingerprint: checkoutFp, key: createOrderIdempotencyKey() };
      }
      const idempKey = orderIdempRef.current.key;
      const order = await sfFetch<{ order_id: string; order_status: string; selected_payment_method?: string }>(
        "checkout/orders",
        {
          method: "POST",
          body: JSON.stringify({
            location_id: effectiveLoc,
            fulfillment_mode: mode,
            address_id: mode === "DELIVERY" ? addressId || null : null,
            shipping_quote_id: activeQuoteForOrder,
            coupon_code: appliedCoupon.trim() || null,
            delivery_slot_date: selectedSlot?.date ?? null,
            delivery_slot_code: selectedSlot?.code ?? null,
            redeem_points: redeemPoints,
            customer_note: customerNote.trim() || null,
            idempotency_key: idempKey,
            expected_total_vnd: preview?.total_payable_vnd ?? null,
            payment_method: methodToUse,
            invoice_requested: invoiceRequested,
            invoice_company_name: invoiceRequested ? invoiceCompany.trim() || null : null,
            invoice_tax_code: invoiceRequested ? invoiceTaxCode.trim() || null : null,
            invoice_email: invoiceRequested ? invoiceEmail.trim() || null : null,
            invoice_address: invoiceRequested ? invoiceAddress.trim() || null : null,
            ...(buyNowItem ? { buy_now_item: buyNowItem } : {}),
            ...(!buyNowItem && selectedCartItemIds ? { selected_cart_item_ids: selectedCartItemIds } : {}),
          }),
        },
      );
      await refreshAuthAndCart();
      if (order.order_status === "AWAITING_PAYMENT") {
        const orderMethod = order.selected_payment_method ?? methodToUse;
        if (orderMethod === "BANK_TRANSFER_MANUAL") {
          try {
            await sfFetch(`orders/${encodeURIComponent(order.order_id)}/bank-transfer`, {
              method: "POST",
            });
          } catch {
            // Order detail view will offer explicit retry if instruction call fails.
          }
          fireGrandFireworks();
          router.push(`/orders/${encodeURIComponent(order.order_id)}`);
          return;
        }
        if (orderMethod === "VNPAY") {
          try {
            const att = await sfFetch<{ payment_url: string }>(
              `orders/${encodeURIComponent(order.order_id)}/payment-attempts`,
              {
                method: "POST",
                body: JSON.stringify({
                  env_mode: "sandbox",
                  idempotency_key: `vnp_init_${order.order_id}`.slice(0, 64),
                }),
              },
            );
            const parsedPay = new URL(att.payment_url);
            if (parsedPay.protocol !== "https:") {
              throw new Error("Đường dẫn cổng thanh toán không an toàn.");
            }
            redirectToPaymentUrl(parsedPay.toString());
            return;
          } catch (payErr) {
            fireGrandFireworks();
            if (payErr instanceof StorefrontApiError && payErr.status === 503) {
              router.push(`/orders/${encodeURIComponent(order.order_id)}?payment=pending_config`);
              return;
            }
            router.push(`/orders/${encodeURIComponent(order.order_id)}`);
            return;
          }
        }
      }
      fireGrandFireworks();
      router.push(`/orders/${encodeURIComponent(order.order_id)}`);
    } catch (e) {
      orderIdempRef.current = null;
      setError(e instanceof Error ? e.message : "Đặt hàng không thành công.");
      setErrorDetails(e instanceof StorefrontApiError ? e.details : null);
      if (e instanceof StorefrontApiError && e.status === 409) {
        // Immediately re-evaluate live stock & disable stale payment CTA when stock ran out!
        await Promise.all([runPreview(undefined, true), refreshAuthAndCart()]);
      }
    } finally {
      setPlacing(false);
    }
  }

  // All three states keep the footer below the fold, so it does not jump as they replace each other.
  if (!authReady) {
    return (
      <div key="loading" className="min-h-screen py-12 text-center text-sm text-[#5D7367]">
        Đang tải…
      </div>
    );
  }
  if (!customer) {
    const curQs = searchParams.toString();
    const returnTo = curQs ? `/checkout?${curQs}` : "/checkout";
    return (
      <div key="guest" className="min-h-screen">
        <div className="mx-auto max-w-md rounded-2xl border border-[#E3EDE7] bg-white p-8 text-center">
          <p className="text-sm font-medium text-[#0E2419]">Vui lòng đăng nhập để đặt hàng và thanh toán trực tuyến.</p>
          <Link href={`/login?next=${encodeURIComponent(returnTo)}`} className="mt-4 inline-flex min-h-[40px] items-center rounded-full bg-[#15803D] px-6 text-sm font-bold text-white hover:bg-[#126B32]">
            Đăng nhập
          </Link>
        </div>
      </div>
    );
  }

  const activeNearestRank = mode === "DELIVERY" && chosenGeoOk ? nearestRank : null;
  const selectedRankEntry: NearestStoreItem | null =
    activeNearestRank?.stores.find((r) => r.location_id === effectiveLoc) ?? null;
  const recommendedFulfillableEntry: NearestStoreItem | null =
    activeNearestRank?.nearest_fulfillable_store_id
      ? (activeNearestRank.stores.find((r) => r.location_id === activeNearestRank.nearest_fulfillable_store_id) ?? null)
      : null;

  const displayedDistanceKm = preview?.shipping_distance_km ?? quote?.distance_km ?? selectedRankEntry?.distance_km ?? null;
  const shippingPolicyNoteVi =
    preview?.shipping_policy_summary_vi ||
    activeNearestRank?.policy?.summary_vi ||
    selectedStore?.shipping_policy_summary_vi ||
    stores[0]?.shipping_policy_summary_vi ||
    "Miễn phí giao ≤ 3 km; phần vượt tính 5.000 ₫/km, làm tròn lên.";
  const visibleLines = preview?.lines ?? cachedLines;

  async function addCompanionIntoCheckout(item: RecommendedProductCardItem) {
    if (addingRecSku) return;
    if (item.has_variants) {
      router.push(`/products/${encodeURIComponent(item.slug)}`);
      return;
    }
    setAddingRecSku(item.sku);
    setError(null);
    try {
      // If currently in single-item Buy Now mode, move main product + companion together into selected-items checkout
      if (buyNowItem) {
        const mainSku = visibleLines[0]?.product_sku || buyNowItem.product_sku;
        if (!mainSku) return;
        const mainRes = await addToCart(mainSku, buyNowItem.quantity, buyNowItem.variant_id);
        const compRes = await addToCart(item.sku, Math.max(1, item.min_order_qty || 1));
        if (mainRes.ok && compRes.ok) {
          const ids = [
            ...(typeof mainRes.addedItemId === "number" ? [mainRes.addedItemId] : []),
            ...(typeof compRes.addedItemId === "number" ? [compRes.addedItemId] : []),
          ];
          router.replace(buildCheckoutUrlWithItems(ids, effectiveLoc), { scroll: false });
        }
        return;
      }

      const compRes = await addToCart(item.sku, Math.max(1, item.min_order_qty || 1));
      if (!compRes.ok) return;
      if (selectedCartItemIds && typeof compRes.addedItemId === "number") {
        const nextIds = Array.from(new Set([...selectedCartItemIds, compRes.addedItemId]));
        router.replace(buildCheckoutUrlWithItems(nextIds, effectiveLoc), { scroll: false });
      } else {
        await runPreview();
      }
    } finally {
      setAddingRecSku(null);
    }
  }
  // Máy chủ quyết định đơn này có hẹn ngày được không và theo hình thức nào.
  const scheduledChoice = preview?.scheduled_pickup_mode ?? (isScheduledPickup(mode) ? mode : null);
  const payLater = Boolean(preview && !preview.requires_payment_now);

  function chooseMode(next: typeof mode) {
    setMode(next);
    setQuote(null);
    setQuoteError(null);
    setError(null);
    setErrorDetails(null);
  }
  const buyNowProductLabel = visibleLines[0]?.product_name || buyNowItem?.product_sku || buyNowItem?.product_id || "";

  return (
    <div className="space-y-6">
      <Breadcrumbs items={[{ label: "Giỏ hàng", href: "/cart" }, { label: "Thanh toán" }]} />
      <div>
        <h1 className="text-xl font-extrabold tracking-tight text-[#0E2419] sm:text-2xl">
          {buyNowItem ? "Đặt mua ngay & Thanh toán" : "Xác nhận đặt hàng & Thanh toán"}
        </h1>
        <p className="mt-1 text-sm text-[#3E5649]" data-testid="checkout-policy-subtitle">
          {shippingPolicyNoteVi}
        </p>
      </div>

      {buyNowItem ? (
        <div
          data-testid="checkout-buy-now-banner"
          className="flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#FED7AA] bg-[#FFF7ED] px-4 py-3 text-xs font-medium text-[#9A3412] dark:border-[#F59E0B]/40 dark:bg-[#F59E0B]/15 dark:text-[#FCD34D]"
        >
          <span className="inline-flex items-center gap-2 font-bold">
            <Zap className="h-4 w-4 shrink-0 text-[#EA580C] dark:text-[#FBBF24]" aria-hidden="true" />
            Chế độ Mua ngay trực tiếp ({buyNowProductLabel} × {buyNowItem.quantity}) — Giỏ hàng hiện tại của bạn vẫn được giữ nguyên.
          </span>
          <Link href="/cart" className="font-bold underline hover:text-[#7C2D12] dark:hover:text-[#FEF08A]">
            Chuyển sang thanh toán giỏ hàng
          </Link>
        </div>
      ) : null}

      {previewing ? (
        <div
          data-testid="checkout-stock-validating"
          className="inline-flex items-center gap-2 rounded-full border border-[#B7E4C7] bg-[#E9F7EE] px-3.5 py-1.5 text-xs font-semibold text-[#15803D]"
        >
          <RefreshCw className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          Đang kiểm tra tồn
        </div>
      ) : null}

      {error ? (
        <div
          role="alert"
          data-testid="checkout-error-alert"
          className="space-y-2.5 rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-sm text-[#B91C1C]"
        >
          <p className="font-bold">{error}</p>
          {errorDetails && errorDetails.length > 0 ? (
            <ul className="list-disc space-y-0.5 pl-5 text-xs text-[#991B1B]">
              {errorDetails.map((d, idx) => (
                <li key={idx}>{d.replace(/^(?:body|query|path)(?:\.\w+)*:\s*/, "")}</li>
              ))}
            </ul>
          ) : null}
          <div className="flex flex-wrap items-center gap-2 pt-1 text-xs">
            <button
              type="button"
              disabled={previewing}
              onClick={() => void runPreview()}
              className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border border-[#FCA5A5] bg-white px-3 py-1 font-semibold text-[#B91C1C] hover:bg-[#FEE2E2]"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${previewing ? "animate-spin" : ""}`} aria-hidden="true" />
              Làm mới tồn kho
            </button>
            <Link
              href="/cart"
              className="inline-flex min-h-[34px] items-center rounded-lg border border-[#C7DDD0] bg-white px-3 py-1 font-semibold text-[#0E2419] hover:bg-[#EFF8F2]"
            >
              Quay về giỏ hàng điều chỉnh
            </Link>
            {preview?.alternative_branches.map((ab) => (
              <button
                key={ab.location_id}
                type="button"
                onClick={() => handleSelectBranch(ab.location_id)}
                className="inline-flex min-h-[34px] items-center rounded-lg border border-[#B7E4C7] bg-[#E9F7EE] px-3 py-1 font-semibold text-[#15803D] hover:bg-[#DCFCE7]"
              >
                Đổi sang {ab.location_name}
              </button>
            ))}
          </div>
        </div>
      ) : null}

      <div className="grid items-start gap-6 lg:grid-cols-3">
        <div className="space-y-5 lg:col-span-2">
          {/* Section 1: Sản phẩm đặt mua (Ảnh sản phẩm + ô thông số sản phẩm bên cạnh) */}
          <section
            data-testid="checkout-products-section"
            className="space-y-4 rounded-2xl border border-[#E3EDE7] bg-white p-5"
          >
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-base font-extrabold text-[#0E2419]">1. Sản phẩm đặt mua</h2>
                {visibleLines.length > 0 ? (
                  <span className="inline-flex items-center rounded-full bg-[#E9F7EE] px-2.5 py-0.5 text-xs font-bold text-[#15803D] tabular-nums">
                    {visibleLines.length} mặt hàng
                  </span>
                ) : null}
              </div>
              {!buyNowItem ? (
                <Link
                  href="/cart"
                  className="inline-flex items-center gap-1 rounded-lg border border-[#DCECE2] bg-[#F4FAF6] px-2.5 py-1 text-xs font-semibold text-[#15803D] transition hover:border-[#15803D] hover:bg-[#E9F7EE]"
                >
                  <PencilLine className="h-3.5 w-3.5" aria-hidden="true" />
                  Chỉnh sửa giỏ hàng
                </Link>
              ) : visibleLines[0]?.slug ? (
                <Link
                  href={`/products/${encodeURIComponent(visibleLines[0].slug)}`}
                  className="inline-flex items-center gap-1 rounded-lg border border-[#DCECE2] bg-[#F4FAF6] px-2.5 py-1 text-xs font-semibold text-[#15803D] transition hover:border-[#15803D] hover:bg-[#E9F7EE]"
                >
                  <PencilLine className="h-3.5 w-3.5" aria-hidden="true" />
                  Đổi số lượng sản phẩm
                </Link>
              ) : null}
            </div>

            {preview ? (
              preview.blocking_reasons_vi.length > 0 ? (
                <div className="space-y-1.5 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] p-3 text-xs text-[#92400E]">
                  {preview.blocking_reasons_vi.map((r, i) => (
                    <p key={i} className="flex items-start gap-1.5">
                      <AlertCircle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      {r}
                    </p>
                  ))}
                  {preview.alternative_branches.length > 0 || (scheduledChoice && scheduledChoice !== mode) ? (
                    <div className="mt-2 flex flex-wrap gap-2">
                      {scheduledChoice && scheduledChoice !== mode ? (
                        <button
                          type="button"
                          data-testid="btn-choose-scheduled-pickup"
                          onClick={() => chooseMode(scheduledChoice)}
                          className="min-h-[36px] rounded-lg bg-[#15803D] px-3 py-1 font-semibold text-white hover:bg-[#126B32] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-2"
                        >
                          {SCHEDULED_PICKUP_COPY[scheduledChoice].title}
                        </button>
                      ) : null}
                      {preview.alternative_branches.map((ab) => (
                        <button
                          key={ab.location_id}
                          type="button"
                          onClick={() => handleSelectBranch(ab.location_id)}
                          className="rounded-lg border border-[#B7E4C7] bg-white px-2.5 py-1 font-semibold text-[#15803D] hover:bg-[#E9F7EE]"
                        >
                          Đổi sang {ab.location_name}
                        </button>
                      ))}
                    </div>
                  ) : null}
                </div>
              ) : (
                <p className="flex items-center gap-1.5 rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-3.5 py-2 text-xs font-semibold text-[#15803D]">
                  <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                  {isScheduledPickup(mode)
                    ? `Có thể gửi yêu cầu nhận tại ${preview.location_name}.`
                    : `Đơn hàng đủ điều kiện đặt tại ${preview.location_name}.`}
                </p>
              )
            ) : null}

            {previewing && visibleLines.length === 0 ? (
              <div className="space-y-3" aria-label="Đang tải danh sách sản phẩm đặt mua">
                <div className="flex gap-4 rounded-2xl border border-[#E3EDE7] p-4">
                  <div className="h-28 w-28 shrink-0 animate-pulse rounded-2xl bg-[#EEF5F0]" />
                  <div className="flex-1 space-y-2.5">
                    <div className="h-4 w-2/3 animate-pulse rounded bg-[#DCECE2]" />
                    <div className="h-20 w-full animate-pulse rounded-xl bg-[#EEF5F0]" />
                  </div>
                </div>
              </div>
            ) : visibleLines.length === 0 ? (
              <div className="rounded-xl border border-dashed border-[#C7DDD0] bg-[#F7FAF8] p-6 text-center text-xs text-[#5D7367]">
                <Package className="mx-auto h-7 w-7 text-[#8BA396]" aria-hidden="true" />
                <p className="mt-2 font-semibold text-[#0E2419]">
                  {mode === "DELIVERY" && !addressId
                    ? "Chọn hoặc thêm địa chỉ giao hàng bên dưới để kiểm tra sản phẩm và phí vận chuyển."
                    : "Chưa có sản phẩm nào trong đơn đặt hàng."}
                </p>
              </div>
            ) : (
              <div className="space-y-3">
                {visibleLines.map((l) => {
                  const lineTone =
                    l.status === "UNAVAILABLE"
                      ? "danger"
                      : l.status === "TRANSFER_AVAILABLE" || l.status === "PREORDER_ELIGIBLE"
                        ? "warning"
                        : "default";
                  const statusToneClass =
                    l.status === "OK_IN_STOCK"
                      ? "bg-[#E9F7EE] text-[#15803D]"
                      : l.status === "UNAVAILABLE"
                        ? "bg-[#FEF2F2] text-[#B91C1C]"
                        : "bg-[#FFFBEB] text-[#B45309]";
                  return (
                    <OrderProductLineCard
                      key={`${l.product_sku}:${l.variant_id ?? "base"}`}
                      testId={`checkout-line-${l.product_sku}`}
                      productName={l.product_name}
                      sku={l.product_sku}
                      productCode={l.product_code}
                      slug={l.slug}
                      imageUrl={l.image_url}
                      photoStatus={l.photo_status}
                      category={l.category}
                      brandName={l.brand_name}
                      packSpec={l.pack_spec}
                      variantName={l.variant_name}
                      unitLabel={l.unit_label}
                      specifications={l.specifications}
                      quantity={l.quantity}
                      quantityLabel={l.quantity_label_vi}
                      baseQuantityLabel={l.base_quantity_label_vi}
                      unitPriceVnd={l.unit_price_vnd}
                      originalUnitPriceVnd={l.original_unit_price_vnd}
                      promoDiscountPct={l.promo_discount_pct}
                      lineTotalVnd={l.line_net_vnd}
                      tone={lineTone}
                      footerSlot={
                        <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                          <span
                            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 font-semibold ${statusToneClass}`}
                          >
                            {l.status === "OK_IN_STOCK" ? (
                              <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                            ) : (
                              <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                            )}
                            {l.note_vi}
                          </span>
                          {l.line_discount_vnd > 0 ? (
                            <span className="font-semibold text-[#15803D] tabular-nums">
                              Giảm mã ưu đãi: -{formatVnd(l.line_discount_vnd)}
                            </span>
                          ) : null}
                        </div>
                      }
                    />
                  );
                })}
              </div>
            )}
          </section>

          {checkoutSkuSig && checkoutRecs.length > 0 ? (
            <section
              data-testid="checkout-cross-sell-strip"
              className="rounded-2xl border border-[#C7E7D2] bg-gradient-to-b from-[#F4FBF6] to-white p-4 sm:p-5"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-2">
                  <span className="inline-flex h-7 w-7 items-center justify-center rounded-lg bg-[#15803D] text-white">
                    <Sparkles className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <div>
                    <h2 className="text-sm font-extrabold text-[#0E2419]">
                      Mua kèm nhanh — thanh toán gộp vào đơn này
                    </h2>
                    <p className="text-[11.5px] text-[#4D6357]">
                      Bấm Thêm kèm để tự động cộng gộp vào đơn hàng và tổng tiền ngay lập tức
                    </p>
                  </div>
                </div>
              </div>
              <div className="mt-3 grid gap-2.5 sm:grid-cols-2">
                {checkoutRecs.map((item) => {
                  const thumb = storefrontMediaUrl(item.primary_image_url);
                  const isAdding = addingRecSku === item.sku;
                  return (
                    <div
                      key={item.product_id}
                      className="flex items-center gap-2.5 rounded-xl border border-[#DCECE2] bg-white p-2.5"
                    >
                      <div className="flex h-14 w-14 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-[#EDF4EF] bg-white p-1">
                        {thumb ? (
                          <img
                            src={thumb}
                            alt={item.product_name}
                            width={56}
                            height={56}
                            className="h-full w-full object-contain"
                          />
                        ) : (
                          <Package className="h-5 w-5 text-[#C7DDD0]" aria-hidden="true" />
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <p className="line-clamp-1 text-xs font-bold text-[#0E2419]">{item.product_name}</p>
                        <p className="truncate text-[11px] font-medium text-[#15803D]">
                          {item.recommendation_reason_vi}
                        </p>
                        <p className="mt-0.5 text-xs font-extrabold tabular-nums text-[#0B5329]">
                          {formatVnd(item.selling_price_vnd)}
                        </p>
                      </div>
                      <button
                        type="button"
                        disabled={Boolean(addingRecSku)}
                        data-testid={`checkout-quick-add-${item.sku}`}
                        onClick={() => void addCompanionIntoCheckout(item)}
                        className="inline-flex h-8 shrink-0 items-center gap-1 rounded-lg border border-[#15803D] bg-[#EAF6EE] px-2.5 text-xs font-bold text-[#0E6B38] transition hover:bg-[#15803D] hover:text-white disabled:opacity-50"
                      >
                        {isAdding ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                        ) : (
                          <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                        )}
                        <span>{isAdding ? "Đang thêm…" : "Thêm kèm"}</span>
                      </button>
                    </div>
                  );
                })}
              </div>
            </section>
          ) : null}

          <section className="space-y-4 rounded-2xl border border-[#E3EDE7] bg-white p-5">
            <h2 className="text-base font-extrabold text-[#0E2419]">2. Chọn cơ sở &amp; hình thức nhận hàng</h2>
            <label className="block text-xs font-semibold text-[#3E5649]">
              Cơ sở xử lý đơn
              <select
                data-testid="checkout-branch-select"
                value={effectiveLoc}
                onChange={(e) => handleSelectBranch(e.target.value)}
                className="mt-1.5 min-h-[44px] w-full rounded-xl border border-[#C7DDD0] bg-white px-3 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:text-sm"
              >
                {stores.map((s) => {
                  const r = activeNearestRank?.stores.find((x) => x.location_id === s.location_id);
                  const distTxt = r?.distance_km != null ? ` · cách ${r.distance_km.toFixed(1)} km` : "";
                  return (
                    <option key={s.location_id} value={s.location_id}>
                      {s.location_name}{distTxt} ({s.accepting_new_orders ? "Đang nhận đơn" : "Tạm ngưng đơn mới"})
                    </option>
                  );
                })}
              </select>
            </label>

            <div className="grid gap-2.5 text-xs sm:grid-cols-2" role="radiogroup" aria-label="Hình thức nhận hàng">
              {(
                [
                  ["PICKUP_IN_STOCK", "Nhận tại quầy (0 ₫ phí giao)", null],
                  ["DELIVERY", "Giao hàng tận nơi", null],
                  ...(scheduledChoice
                    ? [[scheduledChoice, SCHEDULED_PICKUP_COPY[scheduledChoice].title, SCHEDULED_PICKUP_COPY[scheduledChoice].description] as const]
                    : []),
                ] as const
              ).map(([val, label, description]) => (
                <label
                  key={val}
                  className={`flex min-h-[44px] cursor-pointer items-center gap-2 rounded-xl border p-3 font-medium transition ${
                    mode === val
                      ? "border-[#15803D] bg-[#E9F7EE] text-[#15803D]"
                      : "border-[#E3EDE7] text-[#3E5649] hover:border-[#A7DCBA]"
                  } ${description ? "sm:col-span-2" : ""}`}
                >
                  <input
                    type="radio"
                    name="fulfillment_mode"
                    checked={mode === val}
                    onChange={() => chooseMode(val)}
                    className="shrink-0 accent-[#15803D]"
                  />
                  <span>
                    {label}
                    {description ? <span className="mt-0.5 block font-normal text-[#3E5649]">{description}</span> : null}
                  </span>
                </label>
              ))}
            </div>

            {/* Sliding Time-Slot Selector (Vietnam UTC+7) */}
            {timeSlotsResp && timeSlotsResp.slots.length > 0 && !isScheduledPickup(mode) ? (
              <div
                data-testid="checkout-time-slots"
                className="space-y-2.5 rounded-xl border border-[#DCECE2] bg-[#F7FAF8] p-3.5"
              >
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <span className="flex items-center gap-1.5 font-bold text-[#0E2419]">
                    <Clock className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
                    Chọn khung giờ {mode === "DELIVERY" ? "giao hàng" : "nhận tại quầy"}
                  </span>
                  <span className="text-[11px] text-[#5D7367] tabular-nums">
                    Nhận đơn hôm nay trước {timeSlotsResp.order_cutoff_hhmm}
                  </span>
                </div>
                <div
                  role="radiogroup"
                  aria-label="Khung giờ giao hoặc nhận hàng"
                  className="grid grid-cols-2 gap-2 lg:grid-cols-3"
                >
                  {timeSlotsResp.slots.map((sl: PublicDeliveryTimeSlot) => {
                    const active =
                      selectedSlot?.date === sl.slot_date && selectedSlot?.code === sl.slot_code;
                    return (
                      <button
                        key={`${sl.slot_date}:${sl.slot_code}`}
                        type="button"
                        role="radio"
                        aria-checked={active}
                        data-testid={`time-slot-${sl.slot_date}-${sl.slot_code}`}
                        disabled={!sl.available}
                        onClick={() =>
                          setSelectedSlot({
                            date: sl.slot_date,
                            code: sl.slot_code,
                            label: sl.label_vi,
                          })
                        }
                        className={`flex flex-col items-start rounded-xl border px-3 py-2.5 text-left transition-all duration-200 active:scale-[0.98] disabled:cursor-not-allowed disabled:opacity-55 ${
                          active
                            ? "border-[#15803D] bg-[#ECFDF5] ring-2 ring-[#15803D] text-[#0B5329]"
                            : sl.available
                              ? "border-[#DCECE2] bg-white text-[#0E2419] hover:border-[#86EFAC] hover:bg-[#F4FBF6]"
                              : "border-[#E6EEE9] bg-[#F1F5F3] text-[#6B7F74]"
                        }`}
                      >
                        <div className="flex w-full items-center justify-between gap-1.5">
                          <span className="text-xs font-bold leading-snug">{sl.label_vi}</span>
                          {sl.is_express && sl.available ? (
                            <span className="rounded-full bg-[#15803D] px-1.5 py-0.5 text-[9.5px] font-bold text-white">
                              Nhanh
                            </span>
                          ) : null}
                        </div>
                        <span className="mt-0.5 text-[11px] text-[#5D7367]">
                          {sl.available ? sl.window_text : (sl.disabled_reason_vi ?? "Đã qua khung giờ")}
                        </span>
                      </button>
                    );
                  })}
                </div>
              </div>
            ) : null}

            {mode === "DELIVERY" ? (
              <div className="space-y-3 rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] p-4 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <p className="flex items-center gap-1.5 font-bold text-[#0E2419]">
                    <MapPin className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
                    Địa chỉ giao hàng tại Hà Nội
                  </p>
                  <button
                    type="button"
                    aria-expanded={showNewAddrForm}
                    aria-controls="checkout-new-address-form"
                    onClick={() => setShowNewAddrForm((v) => !v)}
                    className="inline-flex min-h-[36px] items-center gap-1 rounded-lg border border-[#C7DDD0] bg-white px-3 py-1 text-[11px] font-semibold text-[#15803D] hover:bg-[#E9F7EE] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
                  >
                    {showNewAddrForm ? (
                      <X className="h-3.5 w-3.5" aria-hidden="true" />
                    ) : (
                      <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                    {showNewAddrForm ? "Đóng biểu mẫu địa chỉ" : "Thêm địa chỉ mới"}
                  </button>
                </div>

                {addresses.length > 0 ? (
                  <select
                    aria-label="Chọn địa chỉ đã lưu"
                    data-testid="checkout-address-select"
                    value={addressId}
                    onChange={(e) => {
                      const nextId = e.target.value;
                      setAddressId(nextId);
                      const picked = addresses.find((a) => a.address_id === nextId);
                      const deliveryLoc = addressRowToDeliveryLocation(picked);
                      if (deliveryLoc) {
                        setManualDeliveryAddress(deliveryLoc);
                      }
                      setQuote(null);
                      setQuoteError(null);
                      setError(null);
                      setErrorDetails(null);
                    }}
                    className="min-h-[44px] w-full rounded-xl border border-[#C7DDD0] bg-white px-3 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:text-sm"
                  >
                    {addresses.map((a) => {
                      const geoOk = a.latitude != null && a.longitude != null && a.geo_verification_status !== "UNVERIFIED";
                      return (
                        <option key={a.address_id} value={a.address_id}>
                          {a.label}: {a.recipient_name} — {a.normalized_address || `${a.street_address}, ${a.district_name}`}{geoOk ? " ✓" : " (Chưa định vị)"}
                        </option>
                      );
                    })}
                  </select>
                ) : null}

                {chosenAddress && (chosenAddress.latitude == null || chosenAddress.geo_verification_status === "UNVERIFIED") ? (
                  <p className="flex items-start gap-1.5 rounded-xl border border-[#FDE68A] bg-[#FFFBEB] px-3 py-2 text-[#92400E]">
                    <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                    Địa chỉ này chưa có vị trí đã xác minh nên chưa tính được phí giao. Hãy thêm địa chỉ mới và chọn một gợi ý, hoặc chọn nhận tại cửa hàng.
                  </p>
                ) : null}

                {showNewAddrForm ? (
                  <form
                    id="checkout-new-address-form"
                    onSubmit={(e) => void saveNewDeliveryAddress(e)}
                    className="space-y-2.5 rounded-xl border border-[#C7DDD0] bg-white p-3.5"
                  >
                    <AddressPicker
                      allowInlineMapPin
                      initialText={addresses.length === 0 && deliveryAddress ? deliveryAddress.display : ""}
                      label="Nhập địa chỉ, dùng vị trí hiện tại hoặc chọn trên bản đồ"
                      onSelectVerified={(sel) => setNewVerifiedPlace(sel)}
                      onClearVerified={() => setNewVerifiedPlace(null)}
                      onSwitchToPickup={() => {
                        setMode("PICKUP_IN_STOCK");
                        setShowNewAddrForm(false);
                      }}
                    />
                    <div className="grid gap-2 sm:grid-cols-2">
                      <input
                        value={newRecipientName}
                        onChange={(e) => setNewRecipientName(e.target.value)}
                        placeholder="Tên người nhận"
                        required
                        className="min-h-[42px] rounded-xl border border-[#C7DDD0] px-3 text-base focus:border-[#15803D] focus:outline-none sm:text-xs"
                      />
                      <input
                        value={newRecipientPhone}
                        onChange={(e) => setNewRecipientPhone(e.target.value)}
                        placeholder="Số điện thoại"
                        required
                        className="min-h-[42px] rounded-xl border border-[#C7DDD0] px-3 text-base focus:border-[#15803D] focus:outline-none sm:text-xs"
                      />
                    </div>
                    <button
                      type="submit"
                      disabled={savingAddr || !newVerifiedPlace}
                      className="inline-flex min-h-[40px] items-center rounded-full bg-[#15803D] px-5 text-xs font-bold text-white hover:bg-[#126B32] disabled:opacity-45"
                    >
                      {savingAddr ? "Đang lưu địa chỉ…" : "Lưu & dùng địa chỉ này"}
                    </button>
                  </form>
                ) : null}

                {rankingBusy ? (
                  <p className="text-[11px] font-medium text-[#15803D]">Đang kiểm tra cơ sở gần nhất có đủ hàng…</p>
                ) : activeNearestRank && selectedRankEntry ? (
                  <div className="space-y-2 rounded-xl border border-[#D4E6DB] bg-white p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold text-[#0E2419]">
                        <Truck className="mr-1 inline h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                        Cơ sở đang chọn: {selectedRankEntry.location_name}
                        {selectedRankEntry.distance_km != null ? ` (cách bạn khoảng ${selectedRankEntry.distance_km.toFixed(1)} km)` : ""}
                      </span>
                      {selectedRankEntry.is_nearest_verified_store ? (
                        <span className="rounded-full bg-[#E9F7EE] px-2 py-0.5 text-[10px] font-bold text-[#15803D]">Gần bạn nhất</span>
                      ) : null}
                    </div>
                    {recommendedFulfillableEntry && recommendedFulfillableEntry.location_id !== selectedRankEntry.location_id ? (
                      <div className="rounded-lg border border-[#FDE68A] bg-[#FFFBEB] p-2.5 text-[11px] text-[#92400E]">
                        <p className="font-semibold">
                          Đề xuất tối ưu: {recommendedFulfillableEntry.location_name}
                          {recommendedFulfillableEntry.distance_km != null ? ` (${recommendedFulfillableEntry.distance_km.toFixed(1)} km)` : ""} có đủ hàng cho toàn bộ giỏ hàng
                          {recommendedFulfillableEntry.estimated_shipping_fee_vnd != null ? ` · Phí dự kiến ${formatVnd(recommendedFulfillableEntry.estimated_shipping_fee_vnd)}` : ""}.
                        </p>
                        {!selectedRankEntry.cart_fulfillable && selectedRankEntry.missing_items.length > 0 ? (
                          <p className="mt-0.5">
                            Cơ sở hiện tại thiếu: {selectedRankEntry.missing_items.map((m) => `${m.product_name} (cần ${m.required_qty}, còn ${m.sellable_qty})`).join(", ")}.
                          </p>
                        ) : null}
                        <button
                          type="button"
                          data-testid="checkout-switch-recommended-branch"
                          onClick={() => handleSelectBranch(recommendedFulfillableEntry.location_id)}
                          className="mt-1.5 rounded-lg border border-[#15803D] bg-white px-2.5 py-1 text-[11px] font-bold text-[#15803D] hover:bg-[#E9F7EE]"
                        >
                          Đổi sang {recommendedFulfillableEntry.location_name}
                        </button>
                      </div>
                    ) : null}
                    <p className="text-[11px] text-[#5D7367]">
                      {shippingPolicyNoteVi}
                    </p>
                  </div>
                ) : null}

                {quoteError ? (
                  <div className="space-y-2 rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3 text-xs text-[#B91C1C]">
                    <p>{quoteError}</p>
                    <div className="flex flex-wrap gap-2">
                      <button
                        type="button"
                        onClick={() => void runPreview()}
                        className="rounded-lg bg-white px-3 py-1.5 font-semibold text-[#B91C1C]"
                      >
                        Thử tính phí lại
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setMode("PICKUP_IN_STOCK");
                          setError(null);
                          setQuoteError(null);
                        }}
                        className="rounded-lg border border-[#B7E4C7] bg-white px-3 py-1.5 font-semibold text-[#15803D]"
                      >
                        Nhận tại cửa hàng (0 ₫)
                      </button>
                    </div>
                  </div>
                ) : null}
              </div>
            ) : null}
          </section>

          <section className="space-y-4 rounded-2xl border border-[#E3EDE7] bg-white p-5 text-xs">
            <h2 className="text-base font-extrabold text-[#0E2419]">3. Mã giảm giá, điểm hội viên &amp; ghi chú</h2>

            <VoucherWallet
              testId="checkout-voucher-wallet"
              layout="compact"
              subtotalVnd={preview?.subtotal_vnd ?? 0}
              locationId={effectiveLoc || null}
              appliedCode={appliedCoupon}
              onApplyCode={(code) => {
                const cleaned = code.trim().toUpperCase();
                setCouponCode(cleaned);
                if (cleaned !== appliedCoupon) {
                  setAppliedCoupon(cleaned);
                } else {
                  void runPreview(cleaned);
                }
              }}
              onRemoveCode={() => {
                setCouponCode("");
                if (appliedCoupon !== "") {
                  setAppliedCoupon("");
                } else {
                  void runPreview("");
                }
              }}
            />

            <div className="flex flex-col gap-2 sm:flex-row">
              <input
                value={couponCode}
                onChange={(e) => setCouponCode(e.target.value.toUpperCase())}
                onKeyDown={(e) => {
                  if (e.key === "Enter") {
                    e.preventDefault();
                    const cleaned = couponCode.trim().toUpperCase();
                    if (cleaned !== appliedCoupon) {
                      setAppliedCoupon(cleaned);
                    } else {
                      void runPreview(cleaned);
                    }
                  }
                }}
                placeholder="Nhập mã ưu đãi (nếu có)"
                className="min-h-[42px] w-full min-w-0 flex-1 rounded-xl border border-[#C7DDD0] bg-white px-3 py-2 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:text-sm"
              />
              <button
                type="button"
                disabled={previewing || !effectiveLoc}
                onClick={() => {
                  const cleaned = couponCode.trim().toUpperCase();
                  if (cleaned !== appliedCoupon) {
                    setAppliedCoupon(cleaned);
                  } else {
                    void runPreview(cleaned);
                  }
                }}
                className="inline-flex min-h-[40px] shrink-0 items-center justify-center gap-1.5 whitespace-nowrap rounded-xl bg-[#15803D] px-4 text-xs font-bold text-white hover:bg-[#126B32] disabled:opacity-50"
              >
                <RefreshCw className={`h-3.5 w-3.5 ${previewing ? "animate-spin" : ""}`} aria-hidden="true" />
                {previewing ? "Đang tính…" : "Áp dụng mã"}
              </button>
            </div>

            {preview?.coupon_message_vi ? (
              <p
                className={`text-xs font-semibold ${
                  preview.coupon_applied ? "text-[#15803D]" : "text-[#B45309]"
                }`}
              >
                {preview.coupon_message_vi}
              </p>
            ) : null}

            {/* Member Loyalty Redemption Box */}
            {loyaltyAcct ? (
              <div
                data-testid="checkout-loyalty-box"
                className="space-y-3 rounded-xl border border-[#CBEAD6] bg-[#F4FBF6] p-4"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Award className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
                    <span className="font-bold text-[#0E2419]">
                      Điểm thưởng hạng {loyaltyAcct.tier_label_vi}
                    </span>
                    <span className="rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#0B5329] tabular-nums">
                      {loyaltyAcct.points_balance.toLocaleString("vi-VN")} điểm (= {formatVnd(loyaltyAcct.points_balance_vnd)})
                    </span>
                  </div>
                  {(preview?.loyalty_max_redeemable_points ?? 0) > 0 ? (
                    <button
                      type="button"
                      data-testid="checkout-loyalty-toggle"
                      onClick={() => {
                        const maxPts = preview?.loyalty_max_redeemable_points ?? 0;
                        const nextPts = redeemPoints > 0 ? 0 : maxPts;
                        setRedeemPoints(nextPts);
                      }}
                      className={`inline-flex min-h-[32px] items-center rounded-full px-3.5 text-[11px] font-bold transition active:scale-[0.96] ${
                        redeemPoints > 0
                          ? "border border-[#15803D] bg-white text-[#0B5329]"
                          : "bg-[#15803D] text-white hover:bg-[#126B32]"
                      }`}
                    >
                      {redeemPoints > 0
                        ? `Đang dùng ${redeemPoints.toLocaleString("vi-VN")} điểm · Bỏ dùng`
                        : `Dùng tối đa ${(preview?.loyalty_max_redeemable_points ?? 0).toLocaleString("vi-VN")} điểm (-${formatVnd((preview?.loyalty_max_redeemable_points ?? 0) * loyaltyAcct.point_value_vnd)})`}
                    </button>
                  ) : (
                    <span className="text-[11px] text-[#5D7367] tabular-nums">
                      {loyaltyAcct.points_balance === 0
                        ? `Tích 1 điểm / ${formatVnd(loyaltyAcct.earn_step_vnd)} · 1 điểm = ${formatVnd(loyaltyAcct.point_value_vnd)}`
                        : "Đơn chưa đủ mức tối thiểu để đổi điểm"}
                    </span>
                  )}
                </div>

                <p className="text-[11px] text-[#4D6357] tabular-nums">
                  Quy đổi: <strong>1 điểm = {formatVnd(loyaltyAcct.point_value_vnd)}</strong> (1.000 điểm = {formatVnd(1000 * loyaltyAcct.point_value_vnd)}) · Áp tối đa {loyaltyAcct.max_redeem_pct}% giá trị hàng hóa.
                </p>

                {(preview?.loyalty_max_redeemable_points ?? 0) > 0 ? (
                  <div className="space-y-2.5 border-t border-[#DCECE2] pt-2.5">
                    <div className="flex flex-wrap items-center gap-2">
                      {(() => {
                        const maxPts = preview?.loyalty_max_redeemable_points ?? 0;
                        const halfPts = Math.floor(maxPts / 2);
                        return (
                          <>
                            <button
                              type="button"
                              onClick={() => setRedeemPoints(0)}
                              className={`rounded-full px-2.5 py-1 text-[11px] font-semibold transition ${
                                redeemPoints === 0
                                  ? "bg-[#15803D] text-white"
                                  : "border border-[#C7DDD0] bg-white text-[#3E5649] hover:border-[#15803D]"
                              }`}
                            >
                              Không dùng
                            </button>
                            {halfPts >= 1 && halfPts < maxPts ? (
                              <button
                                type="button"
                                onClick={() => setRedeemPoints(halfPts)}
                                className={`rounded-full px-2.5 py-1 text-[11px] font-semibold tabular-nums transition ${
                                  redeemPoints === halfPts
                                    ? "bg-[#15803D] text-white"
                                    : "border border-[#C7DDD0] bg-white text-[#3E5649] hover:border-[#15803D]"
                                }`}
                              >
                                Dùng 50% ({halfPts.toLocaleString("vi-VN")} đ)
                              </button>
                            ) : null}
                            <button
                              type="button"
                              onClick={() => setRedeemPoints(maxPts)}
                              className={`rounded-full px-2.5 py-1 text-[11px] font-semibold tabular-nums transition ${
                                redeemPoints === maxPts
                                  ? "bg-[#15803D] text-white"
                                  : "border border-[#C7DDD0] bg-white text-[#3E5649] hover:border-[#15803D]"
                              }`}
                            >
                              Dùng tối đa ({maxPts.toLocaleString("vi-VN")} đ)
                            </button>
                          </>
                        );
                      })()}

                      <div className="ml-auto flex items-center gap-1.5">
                        <label htmlFor="checkout-redeem-input" className="text-[11px] font-semibold text-[#3E5649]">
                          Nhập điểm:
                        </label>
                        <input
                          id="checkout-redeem-input"
                          type="number"
                          min={0}
                          max={preview?.loyalty_max_redeemable_points ?? 0}
                          step={1}
                          value={redeemPoints}
                          onChange={(e) => {
                            const maxPts = preview?.loyalty_max_redeemable_points ?? 0;
                            const raw = Math.floor(Number(e.target.value) || 0);
                            setRedeemPoints(Math.max(0, Math.min(maxPts, raw)));
                          }}
                          className="h-9 w-24 rounded-lg border border-[#C7DDD0] bg-white px-2 text-right text-base font-bold tabular-nums text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:h-8 sm:text-xs"
                        />
                      </div>
                    </div>

                    {(preview?.loyalty_max_redeemable_points ?? 0) > 1 ? (
                      <div className="flex items-center gap-3">
                        <input
                          type="range"
                          aria-label="Chọn số điểm thưởng muốn đổi"
                          min={0}
                          max={preview?.loyalty_max_redeemable_points ?? 0}
                          step={1}
                          value={redeemPoints}
                          onChange={(e) => setRedeemPoints(Number(e.target.value))}
                          className="h-2 flex-1 cursor-pointer accent-[#15803D]"
                        />
                        <span className="shrink-0 text-xs font-extrabold text-[#15803D] tabular-nums">
                          -{formatVnd(redeemPoints * loyaltyAcct.point_value_vnd)}
                        </span>
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </div>
            ) : null}

            <textarea
              rows={2}
              value={customerNote}
              onChange={(e) => setCustomerNote(e.target.value)}
              placeholder="Ghi chú cho cửa hàng (tùy chọn)"
              className="w-full rounded-xl border border-[#C7DDD0] bg-white px-3 py-2 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:text-sm"
            />

            <label className="flex items-center gap-2 font-medium text-[#3E5649]">
              <input
                type="checkbox"
                checked={invoiceRequested}
                onChange={(e) => setInvoiceRequested(e.target.checked)}
                className="h-4 w-4 accent-[#15803D]"
              />
              Gửi yêu cầu thông tin hóa đơn (biên nhận đặt hàng chờ đối soát xuất hóa đơn)
            </label>
            {invoiceRequested ? (
              <div className="grid gap-2 sm:grid-cols-2">
                <input value={invoiceCompany} onChange={(e) => setInvoiceCompany(e.target.value)} placeholder="Tên đơn vị/công ty" className="h-10 rounded-xl border border-[#C7DDD0] px-3 text-base focus:border-[#15803D] focus:outline-none sm:text-sm" />
                <input value={invoiceTaxCode} onChange={(e) => setInvoiceTaxCode(e.target.value)} placeholder="Mã số thuế" className="h-10 rounded-xl border border-[#C7DDD0] px-3 text-base focus:border-[#15803D] focus:outline-none sm:text-sm" />
                <input value={invoiceEmail} onChange={(e) => setInvoiceEmail(e.target.value)} placeholder="Email nhận thông tin" className="h-10 rounded-xl border border-[#C7DDD0] px-3 text-base focus:border-[#15803D] focus:outline-none sm:text-sm" />
                <input value={invoiceAddress} onChange={(e) => setInvoiceAddress(e.target.value)} placeholder="Địa chỉ xuất hóa đơn" className="h-10 rounded-xl border border-[#C7DDD0] px-3 text-base focus:border-[#15803D] focus:outline-none sm:text-sm" />
              </div>
            ) : null}
          </section>
        </div>

        <aside className="h-fit space-y-4 rounded-2xl border border-[#E3EDE7] bg-white p-5 lg:sticky lg:top-24">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-extrabold text-[#0E2419]">Chi phí đơn hàng</h2>
            {visibleLines.length > 0 ? (
              <span className="rounded-full bg-[#F4FAF6] px-2.5 py-0.5 text-xs font-semibold text-[#3E5649] tabular-nums">
                {visibleLines.length} mặt hàng
              </span>
            ) : null}
          </div>
          {!preview ? (
            <div className="space-y-2 text-xs text-[#5D7367]">
              <p className="flex items-center gap-1.5">
                {previewing ? (
                  <RefreshCw className="h-3.5 w-3.5 shrink-0 animate-spin text-[#15803D]" aria-hidden="true" />
                ) : null}
                <span>
                  {previewing
                    ? "Đang tự động kiểm tra tồn kho và tính phí vận chuyển…"
                    : mode === "DELIVERY" && !addressId
                      ? "Chọn hoặc thêm địa chỉ giao hàng đã xác minh để tự động tính phí vận chuyển."
                      : "Chưa tính được chi phí đơn hàng cho lựa chọn hiện tại."}
                </span>
              </p>
              {!previewing && !(mode === "DELIVERY" && !addressId) && effectiveLoc ? (
                <button
                  type="button"
                  onClick={() => void runPreview()}
                  className="inline-flex min-h-[34px] items-center gap-1.5 rounded-lg border border-[#C7DDD0] bg-white px-3 py-1 font-semibold text-[#15803D] hover:bg-[#E9F7EE]"
                >
                  <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                  Thử tính lại chi phí
                </button>
              ) : null}
            </div>
          ) : (
            <div className="space-y-2.5">
              {mode === "DELIVERY" && !addressId ? (
                addressesLoading ? (
                  <p
                    data-testid="checkout-repricing-indicator"
                    className="flex items-center gap-1.5 rounded-lg bg-[#E9F7EE] px-2.5 py-1.5 text-[11px] font-semibold text-[#15803D]"
                  >
                    <RefreshCw className="h-3 w-3 shrink-0 animate-spin" aria-hidden="true" />
                    Đang tải địa chỉ giao hàng đã lưu…
                  </p>
                ) : (
                  <p
                    data-testid="checkout-address-needed-indicator"
                    className="flex items-center gap-1.5 rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-2.5 py-1.5 text-[11px] font-semibold text-[#92400E]"
                  >
                    <MapPin className="h-3.5 w-3.5 shrink-0 text-[#B45309]" aria-hidden="true" />
                    Chọn hoặc thêm địa chỉ giao hàng ở mục 2 để tính phí vận chuyển.
                  </p>
                )
              ) : previewing || !isPreviewFresh ? (
                <p
                  data-testid="checkout-repricing-indicator"
                  className="flex items-center gap-1.5 rounded-lg bg-[#E9F7EE] px-2.5 py-1.5 text-[11px] font-semibold text-[#15803D]"
                >
                  <RefreshCw className="h-3 w-3 shrink-0 animate-spin" aria-hidden="true" />
                  Đang tự động cập nhật giá &amp; phí giao hàng…
                </p>
              ) : null}
              <dl className={`space-y-2 text-sm transition-opacity ${previewing || (!isPreviewFresh && !(mode === "DELIVERY" && !addressId)) ? "opacity-60" : ""}`}>
                <div className="flex justify-between"><dt className="text-[#3E5649]">Tiền hàng</dt><dd className="text-[#0E2419]"><AnimatedVndCounter value={preview.subtotal_vnd} /></dd></div>
                <div className="flex justify-between"><dt className="text-[#3E5649]">Giảm giá mã ưu đãi</dt><dd className="tabular-nums text-[#15803D]">-{formatVnd(preview.discount_vnd)}</dd></div>
                {(preview.loyalty_discount_vnd ?? 0) > 0 ? (
                  <div className="flex justify-between">
                    <dt className="text-[#3E5649]">Đổi {preview.loyalty_points_redeemed ?? 0} điểm hội viên</dt>
                    <dd className="tabular-nums font-semibold text-[#15803D]" data-testid="checkout-loyalty-discount">
                      -{formatVnd(preview.loyalty_discount_vnd)}
                    </dd>
                  </div>
                ) : null}
                <div className="flex justify-between">
                  <dt className="text-[#3E5649]">
                    Phí giao hàng
                    {mode === "DELIVERY" &&
                    addressId &&
                    preview.fulfillment_mode === "DELIVERY" &&
                    displayedDistanceKm != null
                      ? ` (${displayedDistanceKm.toFixed(1)} km)`
                      : ""}
                  </dt>
                  <dd className="tabular-nums text-[#0E2419]" data-testid="checkout-shipping-fee">
                    {mode === "DELIVERY" && (!addressId || preview.fulfillment_mode !== "DELIVERY")
                      ? previewing
                        ? "Đang tính…"
                        : "Chưa có địa chỉ"
                      : formatVnd(preview.shipping_fee_vnd)}
                  </dd>
                </div>
                <div className="flex justify-between"><dt className="text-[#3E5649]">Thuế VAT</dt><dd className="tabular-nums text-[#0E2419]">{formatVnd(preview.tax_vnd)}</dd></div>
                <div className="flex justify-between border-t border-[#E3EDE7] pt-2 text-base font-extrabold">
                  <dt className="text-[#0E2419]">Tổng thanh toán</dt>
                  <dd className="text-[#0B5329]">
                    <AnimatedVndCounter value={preview.total_payable_vnd} testId="checkout-total-payable" />
                  </dd>
                </div>
                {(preview.discount_vnd + (preview.loyalty_discount_vnd ?? 0)) > 0 ? (
                  <div className="flex justify-end">
                    <span className="sf-voucher-stamp inline-flex items-center gap-1 rounded-full bg-[#DCFCE7] px-2.5 py-0.5 text-[11px] font-bold text-[#0B5329] tabular-nums">
                      Bạn tiết kiệm thêm {formatVnd(preview.discount_vnd + (preview.loyalty_discount_vnd ?? 0))}
                    </span>
                  </div>
                ) : null}
                {(preview.loyalty_estimated_earn_points ?? 0) > 0 ? (
                  <p className="text-right text-[11px] font-medium text-[#15803D] tabular-nums">
                    Dự kiến tích +{(preview.loyalty_estimated_earn_points ?? 0).toLocaleString("vi-VN")} điểm (= {formatVnd((preview.loyalty_estimated_earn_points ?? 0) * (loyaltyAcct?.point_value_vnd ?? 1))}) sau khi thanh toán
                  </p>
                ) : null}
              </dl>

            {mode === "DELIVERY" ? (
                <div className="rounded-xl bg-[#F7FAF8] p-2.5 text-[11px] text-[#3E5649]">
                  <p>{shippingPolicyNoteVi}</p>
                  {preview.shipping_quote_expires_at ? (
                    <p className="mt-0.5 text-[#5D7367]">
                      Báo giá v{preview.shipping_policy_version ?? 1} hiệu lực đến{" "}
                      {formatDateTimeVi(preview.shipping_quote_expires_at)}.
                    </p>
                  ) : null}
                </div>
              ) : null}
            </div>
          )}
          {payLater ? (
            <div data-testid="checkout-pay-later" className="rounded-xl bg-[#E9F7EE] p-3 text-xs text-[#0B5329]">
              <p className="flex items-center gap-1.5 font-semibold text-[#15803D]">
                <CalendarClock className="h-4 w-4 shrink-0" aria-hidden="true" />
                Chưa cần thanh toán lúc này
              </p>
              <ol className="mt-1.5 list-decimal space-y-0.5 pl-4">
                <li>Cửa hàng kiểm tra hàng và báo ngày nhận.</li>
                <li>Bạn đồng ý ngày nhận rồi thanh toán.</li>
                <li>Hàng sẵn sàng, bạn đến {preview?.location_name} nhận bằng mã nhận hàng.</li>
              </ol>
            </div>
          ) : (
          <>
          <div className="space-y-2.5">
            <h3 className="text-xs font-bold uppercase tracking-wide text-[#3E5649]">
              Phương thức thanh toán
            </h3>
            {methodsLoading ? (
              <p className="rounded-xl bg-[#F7FAF8] p-3 text-xs text-[#5D7367]">
                Đang tải phương thức thanh toán…
              </p>
            ) : methodsError ? (
              <p className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] p-3 text-xs text-[#B91C1C]">
                {methodsError}
              </p>
            ) : enabledPaymentMethods.length === 0 ? (
              <p className="rounded-xl border border-[#FDE68A] bg-[#FFFBEB] p-3 text-xs text-[#92400E]">
                Hiện chưa có phương thức thanh toán sẵn sàng. Vui lòng thử lại sau.
              </p>
            ) : (
              <div className="space-y-2">
                {enabledPaymentMethods.map((m) => {
                  const active = chosenPaymentMethod?.code === m.code;
                  return (
                    <label
                      key={m.code}
                      className={`flex cursor-pointer items-start gap-2.5 rounded-xl border p-3 text-xs transition ${
                        active
                          ? "border-[#15803D] bg-[#E9F7EE] text-[#15803D]"
                          : "border-[#E3EDE7] bg-white text-[#3E5649]"
                      }`}
                    >
                      <input
                        type="radio"
                        name="payment_method"
                        className="mt-0.5 accent-[#15803D]"
                        checked={active}
                        onChange={() => setSelectedPaymentMethod(m.code)}
                      />
                      <span className="min-w-0 flex-1 space-y-0.5">
                        <span className="flex items-center gap-1.5 font-semibold">
                          {m.code === "BANK_TRANSFER_MANUAL" ? (
                            <QrCode className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          ) : (
                            <CreditCard className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                          )}
                          {m.label_vi}
                        </span>
                        <span className="block text-[11px] leading-relaxed text-[#3E5649]">
                          {m.description_vi}
                        </span>
                        {m.bank_info ? (
                          <span className="block pt-0.5 text-[11px] font-semibold text-[#15803D]">
                            {m.bank_info.bank_short_name} · {m.bank_info.account_number} · {m.bank_info.account_name}
                          </span>
                        ) : null}
                      </span>
                    </label>
                  );
                })}
              </div>
            )}
          </div>
          <div className="rounded-xl bg-[#E9F7EE] p-3 text-xs text-[#15803D]">
            <p className="flex items-center gap-1.5 font-semibold">
              <ShieldCheck className="h-4 w-4 shrink-0" aria-hidden="true" />
              Xác nhận thanh toán minh bạch
            </p>
            <p className="mt-1 text-[#0B5329]">
              {chosenPaymentMethod?.code === "BANK_TRANSFER_MANUAL"
                ? "Đơn hàng chỉ chuyển sang đã thanh toán sau khi cửa hàng đối chiếu và xác nhận đã nhận tiền."
                : "Đơn hàng chỉ xác nhận thanh toán khi hệ thống ghi nhận kết quả hợp lệ."}
            </p>
          </div>
          </>
          )}
          <button
            type="button"
            data-testid="btn-place-order"
            disabled={
              !preview ||
              !isPreviewFresh ||
              !preview.can_place_order ||
              previewing ||
              placing ||
              (preview.requires_payment_now && !chosenPaymentMethod) ||
              (mode === "DELIVERY" && !preview.shipping_quote_id && !quote?.quote_id)
            }
            onClick={() => void placeOrder()}
            className="min-h-[44px] w-full rounded-full bg-[#15803D] text-sm font-bold text-white transition hover:bg-[#126B32] disabled:opacity-45"
          >
            {placing
              ? "Đang tạo đơn hàng…"
              : mode === "DELIVERY" && !addressId
                ? "Chọn địa chỉ giao hàng để tiếp tục"
                : previewing || (preview && !isPreviewFresh)
                  ? "Đang cập nhật chi phí…"
                  : !preview?.requires_payment_now
                  ? mode === "TRANSFER_PICKUP" ? "Gửi yêu cầu chuyển hàng" : "Gửi yêu cầu đặt trước"
                  : chosenPaymentMethod?.code === "BANK_TRANSFER_MANUAL"
                    ? "Đặt hàng & Xem mã QR chuyển khoản"
                    : "Đặt hàng & Thanh toán VNPAY"}
          </button>
        </aside>
      </div>

      {/* Mobile Sticky Place Order Bar */}
      {visibleLines.length > 0 ? (
        <div
          data-testid="checkout-mobile-sticky-bar"
          className="fixed inset-x-0 bottom-0 z-30 flex items-center justify-between gap-2.5 border-t border-[#DCECE2] bg-white/98 px-3.5 pt-2 pb-[calc(0.625rem+env(safe-area-inset-bottom))] shadow-[0_-10px_28px_rgba(14,36,25,0.09)] backdrop-blur-md md:hidden"
        >
          <div className="min-w-0 flex-1">
            <p className="truncate text-[11px] font-medium text-[#5D7367]">
              Tổng thanh toán
              {chosenPaymentMethod
                ? ` · ${chosenPaymentMethod.code === "BANK_TRANSFER_MANUAL" ? "VietQR" : chosenPaymentMethod.label_vi}`
                : ""}
            </p>
            <p className="truncate text-base font-extrabold tabular-nums text-[#0B5329]">
              {preview ? formatVnd(preview.total_payable_vnd) : previewing ? "Đang tính…" : "—"}
            </p>
          </div>
          <button
            type="button"
            disabled={
              !preview ||
              !isPreviewFresh ||
              !preview.can_place_order ||
              previewing ||
              placing ||
              (preview.requires_payment_now && !chosenPaymentMethod) ||
              (mode === "DELIVERY" && !preview.shipping_quote_id && !quote?.quote_id)
            }
            onClick={() => void placeOrder()}
            className="inline-flex min-h-[44px] shrink-0 items-center justify-center rounded-full bg-[#15803D] px-5 text-xs font-extrabold text-white shadow-xs transition hover:bg-[#126B32] active:scale-[0.97] disabled:opacity-45"
          >
            {placing
              ? "Đang tạo đơn…"
              : mode === "DELIVERY" && !addressId
                ? "Chọn địa chỉ giao"
                : previewing || (preview && !isPreviewFresh)
                  ? "Đang tính phí…"
                  : !preview?.requires_payment_now
                    ? "Gửi yêu cầu"
                    : "Đặt hàng ngay"}
          </button>
        </div>
      ) : null}
    </div>
  );
}

export default function CheckoutPage() {
  return (
    <Suspense fallback={<div className="min-h-screen py-12 text-center text-sm text-[#5D7367]">Đang tải trang thanh toán…</div>}>
      <CheckoutPageInner />
    </Suspense>
  );
}
