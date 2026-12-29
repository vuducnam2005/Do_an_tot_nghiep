"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import {
  MapPin,
  ShoppingBag,
  Star,
  CheckCircle2,
  Package,
  Minus,
  Plus,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Heart,
  Truck,
  Store,
  AlertCircle,
  PackagePlus,
  Zap,
} from "lucide-react";
import {
  buildCategoryUrl,
  formatDateTimeVi,
  formatVnd,
  photoPlaceholderLabel,
  sfFetch,
  storefrontMediaUrl,
  type ProductDetailItem,
  type ProductRecommendationsResponse,
  type PublicBundlesResponse,
  type PublicShoppableBundle,
} from "@/lib/api";
import { BackInStockButton } from "@/components/back-in-stock-button";
import { useCartMotion } from "@/components/cart-motion-provider";
import { ProductCard } from "@/components/product-card";
import { RecentlyViewedShelf } from "@/components/recently-viewed-shelf";
import { PostAddCrossSellBanner, RecommendationShelf } from "@/components/recommendation-shelf";
import { useStorefront } from "@/components/storefront-provider";
import { useMinuteClock } from "@/components/use-minute-clock";
import { buildCheckoutUrlWithItems } from "@/lib/checkout-selection";
import { snapshotFromProductCard } from "@/lib/guest-cart";
import { describeSoldPack } from "@/lib/pack-spec";
import { computeUnitPriceDisplay } from "@/lib/unit-price";
import { buildProductSpecRows } from "@/lib/product-specs";
import { emitTapRipple } from "@/lib/tap-ripple";
import { estimatePickupReady } from "@/lib/pickup-time";
import { recordRecentlyViewedSku } from "@/lib/recently-viewed";

export default function ProductDetailPage() {
  const { slug } = useParams<{ slug: string }>();
  const router = useRouter();
  const {
    addToCart,
    cartCount,
    openMiniCart,
    customer,
    selectedLocationId,
    isWishlisted,
    toggleWishlist,
    stores,
    catalogLiveTick,
    reviewsLiveTick,
    voucherRefreshTick,
  } = useStorefront();
  const { triggerFlyToCart } = useCartMotion();
  const now = useMinuteClock();

  function pickupTimingLabel(locationId: string, prepMinutes: number): string {
    const store = stores.find((s) => s.location_id === locationId);
    if (!store || !now) return `chuẩn bị khoảng ${prepMinutes} phút`;
    const est = estimatePickupReady(store, now, prepMinutes);
    if (est.kind === "PAUSED") return "tạm ngưng nhận đơn";
    if (est.kind === "UNKNOWN") return `chuẩn bị khoảng ${prepMinutes} phút`;
    return `${est.label.charAt(0).toLowerCase()}${est.label.slice(1)}`;
  }

  const [data, setData] = useState<ProductDetailItem | null>(null);
  const [recommendations, setRecommendations] = useState<ProductRecommendationsResponse | null>(null);
  const [matchedBundle, setMatchedBundle] = useState<PublicShoppableBundle | null>(null);
  const [loadedRecKey, setLoadedRecKey] = useState<string | null>(null);
  const [showPostAddCrossSell, setShowPostAddCrossSell] = useState(false);
  const [mainCartItemId, setMainCartItemId] = useState<number | null>(null);
  const [addedCompanionIds, setAddedCompanionIds] = useState<number[]>([]);
  const [selectedVariantId, setSelectedVariantId] = useState<string>("");
  const [qty, setQty] = useState(1);
  const [activeImg, setActiveImg] = useState<string | null>(null);
  const [loadedSlug, setLoadedSlug] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [heartBurstTick, setHeartBurstTick] = useState(0);
  const pdpMediaRef = useRef<HTMLDivElement | null>(null);
  const touchStartXRef = useRef<number | null>(null);
  const shownSlugRef = useRef<string | null>(null);

  const loading = Boolean(slug && loadedSlug !== slug);
  const recReqKey = slug ? `${slug}:${selectedLocationId ?? ""}` : "";
  const recLoading = Boolean(recReqKey && loadedRecKey !== recReqKey && recommendations === null);

  useEffect(() => {
    if (!slug) return;
    let active = true;

    // Prices follow the branch being shopped, exactly like the cart and the checkout.
    const branchQuery = selectedLocationId ? `?location_id=${encodeURIComponent(selectedLocationId)}` : "";
    sfFetch<ProductDetailItem>(`catalog/${encodeURIComponent(slug)}${branchQuery}`)
      .then((res) => {
        if (!active) return;
        setError(null);
        setData(res);
        if (shownSlugRef.current === slug) return;
        shownSlugRef.current = slug;
        setNotice(null);
        setShowPostAddCrossSell(false);
        setMainCartItemId(null);
        setAddedCompanionIds([]);
        setSelectedVariantId("");
        setQty(Math.max(1, res.min_order_qty || 1));
        setActiveImg(res.media.length > 0 ? storefrontMediaUrl(res.media[0].url) : null);
        recordRecentlyViewedSku(res.sku);

        if (typeof window !== "undefined") {
          const sessKey =
            sessionStorage.getItem("sf_sess") ??
            (() => {
              const k = `sf_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
              sessionStorage.setItem("sf_sess", k);
              return k;
            })();
          void sfFetch("funnel-events", {
            method: "POST",
            body: JSON.stringify({ event_type: "PRODUCT_VIEW", session_key: sessKey, product_sku: res.sku }),
          }).catch(() => {});
        }
      })
      .catch((e) => {
        if (active && loadedSlug !== slug) {
          setError(e instanceof Error ? e.message : "Không thể tải thông tin sản phẩm.");
        }
      })
      .finally(() => {
        if (active) setLoadedSlug(slug);
      });

    const recParams = new URLSearchParams({ cross_sell_limit: "8", similar_limit: "8" });
    if (selectedLocationId) recParams.set("location_id", selectedLocationId);
    sfFetch<ProductRecommendationsResponse>(
      `recommendations/product/${encodeURIComponent(slug)}?${recParams.toString()}`,
    )
      .then((recRes) => {
        if (active) setRecommendations(recRes);
      })
      .catch(() => {
        if (active) setRecommendations((prev) => prev ?? null);
      })
      .finally(() => {
        if (active) setLoadedRecKey(recReqKey);
      });

    return () => {
      active = false;
    };
  }, [
    slug,
    loadedSlug,
    selectedLocationId,
    recReqKey,
    catalogLiveTick,
    reviewsLiveTick,
    voucherRefreshTick,
  ]);

  const currentSku = data?.sku ?? "";
  useEffect(() => {
    if (!currentSku) return;
    let active = true;
    const ctrl = new AbortController();
    const qs = selectedLocationId ? `?location_id=${encodeURIComponent(selectedLocationId)}` : "";
    sfFetch<PublicBundlesResponse>(`bundles${qs}`, { signal: ctrl.signal })
      .then((res) => {
        if (!active || ctrl.signal.aborted) return;
        const found =
          (res.bundles ?? []).find((b) => b.items.some((it) => it.card.sku === currentSku)) ?? null;
        setMatchedBundle(found);
      })
      .catch(() => {
        if (active && !ctrl.signal.aborted) setMatchedBundle((prev) => prev ?? null);
      });
    return () => {
      active = false;
      ctrl.abort();
    };
  }, [currentSku, selectedLocationId, catalogLiveTick, voucherRefreshTick]);
  const activeMatchedBundle =
    currentSku && matchedBundle?.items.some((it) => it.card.sku === currentSku) ? matchedBundle : null;

  if (loading) {
    return (
      <div className="grid gap-6 rounded-2xl border border-[#E3EDE7] bg-white p-6 lg:grid-cols-2">
        <div className="aspect-square animate-pulse rounded-2xl bg-[#EEF5F0]" />
        <div className="space-y-4">
          <div className="h-4 w-1/3 animate-pulse rounded bg-[#DCECE2]" />
          <div className="h-8 w-3/4 animate-pulse rounded bg-[#DCECE2]" />
          <div className="h-10 w-1/3 animate-pulse rounded bg-[#DCECE2]" />
          <div className="h-12 w-full animate-pulse rounded-xl bg-[#EEF5F0]" />
        </div>
      </div>
    );
  }
  if (error && !data) {
    return (
      <div className="mx-auto max-w-lg rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-8 text-center text-sm text-[#B91C1C]">
        <AlertCircle className="mx-auto h-8 w-8" aria-hidden="true" />
        <p className="mt-2 font-semibold">{error}</p>
        <Link
          href="/products"
          className="mt-4 inline-flex min-h-[40px] items-center rounded-full bg-[#15803D] px-5 text-xs font-bold text-white"
        >
          Quay lại danh sách sản phẩm
        </Link>
      </div>
    );
  }
  if (!data) return null;

  const hasVariants = data.variants.length > 0;
  const activeVariant = data.variants.find((v) => v.variant_id === selectedVariantId) ?? null;
  const {
    selling_price_vnd: displayPrice,
    original_price_vnd: originalPrice = null,
    promo_discount_pct: promoPct = null,
  } = activeVariant ?? data;
  const showFromPrice = !activeVariant && Boolean(data.price_is_from);
  const packFactor = Math.max(1, activeVariant?.unit_conversion_factor ?? 1);
  const sellingUnit = (activeVariant?.selling_unit || data.unit || "").trim().toLowerCase();
  const soldPack = describeSoldPack({
    productName: data.product_name,
    packSpec: data.pack_spec,
    unit: activeVariant?.selling_unit || data.unit,
    variantName: activeVariant?.variant_name,
  });
  const packDisplay = soldPack.display;
  const priceUnit = showFromPrice
    ? data.price_unit_label?.toLowerCase()
    : (packDisplay.isMultiPack && packDisplay.priceUnitLabel) || sellingUnit || packDisplay.priceUnitLabel;
  const hasRealPromo =
    promoPct !== null && promoPct > 0 && originalPrice !== null && displayPrice !== null && originalPrice > displayPrice;
  const pdpUnitPrice = computeUnitPriceDisplay({
    sellingPriceVnd: displayPrice,
    packSpec: activeVariant?.pack_label_vi || soldPack.packSpec,
    productName: activeVariant ? `${data.product_name} ${activeVariant.variant_name}` : data.product_name,
  });
  // A lốc or thùng without its own photo must not be shown with the photo of the single unit.
  const packPhotoMissing =
    activeVariant !== null &&
    packFactor > 1 &&
    !data.media.some((m) => m.variant_id === activeVariant.variant_id);
  const shownImg = packPhotoMissing ? null : activeImg;
  const showGalleryControls = data.media.length > 1 && !packPhotoMissing;
  const wishlisted = isWishlisted(data.sku);
  const minQty = Math.max(1, data.min_order_qty || 1);
  const maxQty = Math.max(minQty, data.max_order_qty || 50);
  const stepQty = Math.max(1, data.qty_step || 1);
  const specRows = buildProductSpecRows({
    productName: data.product_name,
    specifications: data.specifications,
    brandName: data.brand_name,
    packSpec: soldPack.packSpec,
    fallbackPackLabel: packDisplay.badgeLabel,
    unitLabel: activeVariant?.selling_unit || data.unit,
    fallbackUnitLabel: packDisplay.priceUnitLabel,
    category: data.category,
    variantName: soldPack.variantName,
    productCode: activeVariant?.product_code || data.product_code,
    sku: data.sku,
    includeCode: true,
    maxItems: 10,
  });
  const sideSpecRows = specRows.slice(0, 6);
  const extraSpecRows = specRows.slice(6);
  const selectedBranch =
    data.branch_availability.find((b) => b.location_id === selectedLocationId) ??
    data.branch_availability[0] ??
    null;

  const activeMediaIdx = Math.max(
    0,
    data.media.findIndex((m) => storefrontMediaUrl(m.url) === activeImg),
  );
  const goGallery = (delta: number) => {
    if (data.media.length <= 1) return;
    const nextIdx = (activeMediaIdx + delta + data.media.length) % data.media.length;
    const target = data.media[nextIdx];
    if (target) {
      setActiveImg(storefrontMediaUrl(target.url));
      if (target.variant_id) setSelectedVariantId(target.variant_id);
    }
  };

  const recordCompanionItemId = (itemId?: number) => {
    if (typeof itemId === "number" && itemId > 0) {
      setAddedCompanionIds((prev) => (prev.includes(itemId) ? prev : [...prev, itemId]));
    }
  };

  const handleBuyNow = async () => {
    setError(null);
    setNotice(null);
    if (hasVariants && !selectedVariantId) {
      setError("Vui lòng chọn quy cách trước khi đặt mua ngay.");
      return;
    }
    // If shopper already clicked "+ Thêm kèm" on companions during this PDP visit,
    // bundle the main product + all added companions straight into Checkout together!
    if (addedCompanionIds.length > 0) {
      if (!customer) {
        router.push(`/login?next=${encodeURIComponent(`/products/${data.slug}`)}`);
        return;
      }
      setAdding(true);
      const res = await addToCart(data.sku, qty, hasVariants ? selectedVariantId : null);
      setAdding(false);
      if (!res.ok) {
        if (res.message) setError(res.message);
        return;
      }
      const bundleIds = [
        ...(typeof res.addedItemId === "number" ? [res.addedItemId] : []),
        ...(mainCartItemId ? [mainCartItemId] : []),
        ...addedCompanionIds,
      ];
      router.push(buildCheckoutUrlWithItems(bundleIds, selectedLocationId));
      return;
    }
    const qs = new URLSearchParams({
      mode: "buy_now",
      sku: data.sku,
      qty: String(qty),
    });
    if (hasVariants && selectedVariantId) qs.set("variant_id", selectedVariantId);
    if (selectedLocationId) qs.set("location_id", selectedLocationId);
    const target = `/checkout?${qs.toString()}`;
    if (!customer) {
      router.push(`/login?next=${encodeURIComponent(target)}`);
      return;
    }
    router.push(target);
  };

  const handleAdd = async (triggerEl?: HTMLElement | null) => {
    setError(null);
    setNotice(null);
    if (hasVariants && !selectedVariantId) {
      setError("Vui lòng chọn quy cách trước khi thêm vào giỏ hàng.");
      return;
    }
    const baseSnap = snapshotFromProductCard(data, activeVariant?.variant_name ?? null);
    const snapshot = activeVariant
      ? {
          ...baseSnap,
          selling_price_vnd: activeVariant.selling_price_vnd ?? baseSnap.selling_price_vnd,
          original_price_vnd: activeVariant.original_price_vnd ?? null,
          promo_discount_pct: activeVariant.promo_discount_pct ?? null,
          unit: activeVariant.selling_unit ?? baseSnap.unit,
        }
      : baseSnap;

    const flight = triggerFlyToCart({
      imageUrl: shownImg,
      sourceElement: pdpMediaRef.current ?? triggerEl ?? null,
      fallbackText: data.product_name,
      deltaCount: qty,
    });
    setAdding(true);
    const res = await addToCart(data.sku, qty, hasVariants ? selectedVariantId : null, {
      snapshot,
    });
    setAdding(false);
    if (!res.ok) {
      flight.releaseEarly();
      if (res.message) setError(res.message);
      return;
    }
    if (typeof res.addedItemId === "number") setMainCartItemId(res.addedItemId);
    setNotice("Đã thêm sản phẩm vào giỏ hàng.");
    setShowPostAddCrossSell(true);
  };

  return (
    <div className="space-y-6">
      {/* Breadcrumbs */}
      <nav aria-label="Đường dẫn" className="flex flex-wrap items-center gap-1.5 text-xs text-[#5D7367]">
        <Link href="/" className="font-medium hover:text-[#15803D]">
          Trang chủ
        </Link>
        <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
        <Link href="/products" className="font-medium hover:text-[#15803D]">
          Sản phẩm
        </Link>
        {data.category ? (
          <>
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
            <Link href={buildCategoryUrl(data.category)} className="font-medium hover:text-[#15803D]">
              {data.category}
            </Link>
          </>
        ) : null}
        <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
        <span className="truncate font-semibold text-[#0E2419]">{data.product_name}</span>
      </nav>

      {/* Main product card */}
      <div className="grid gap-6 rounded-2xl border border-[#E3EDE7] bg-white p-4 sm:p-7 lg:grid-cols-2 lg:gap-10">
        {/* Gallery with touch swipe */}
        <div className="space-y-3">
          <div
            ref={pdpMediaRef}
            onTouchStart={(e) => {
              touchStartXRef.current = e.touches[0]?.clientX ?? null;
            }}
            onTouchEnd={(e) => {
              if (touchStartXRef.current === null || data.media.length <= 1) return;
              const endX = e.changedTouches[0]?.clientX ?? touchStartXRef.current;
              const diff = endX - touchStartXRef.current;
              touchStartXRef.current = null;
              if (Math.abs(diff) >= 40) goGallery(diff < 0 ? 1 : -1);
            }}
            className="product-media-stage relative flex aspect-square touch-pan-y items-center justify-center overflow-hidden rounded-2xl border border-[#E3EDE7] bg-white p-5 sm:p-6"
          >
            {hasRealPromo ? (
              <span className="absolute left-3 top-3 z-10 inline-flex items-center rounded-full bg-[#DC2626] px-2.5 py-0.5 text-xs font-bold text-white tabular-nums">
                -{promoPct}%
              </span>
            ) : null}
            {shownImg ? (
              <img
                src={shownImg}
                alt={data.product_name}
                width={640}
                height={640}
                className="h-full w-full object-contain"
              />
            ) : (
              <div className="flex flex-col items-center justify-center gap-2 text-[#5D7367]">
                <Package className="h-12 w-12 text-[#8BA396]" aria-hidden="true" />
                <span className="text-xs font-medium">
                  {photoPlaceholderLabel(packPhotoMissing ? "WRONG_PACK" : data.photo_status)}
                </span>
              </div>
            )}
            {showGalleryControls ? (
              <>
                <button
                  type="button"
                  aria-label="Ảnh trước"
                  onClick={() => goGallery(-1)}
                  className="absolute left-2.5 top-1/2 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-full border border-[#DCECE2] bg-white/95 text-[#0E2419] shadow-xs hover:border-[#15803D] hover:text-[#15803D]"
                >
                  <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  aria-label="Ảnh tiếp theo"
                  onClick={() => goGallery(1)}
                  className="absolute right-2.5 top-1/2 flex h-9 w-9 -translate-y-1/2 items-center justify-center rounded-full border border-[#DCECE2] bg-white/95 text-[#0E2419] shadow-xs hover:border-[#15803D] hover:text-[#15803D]"
                >
                  <ChevronRight className="h-4 w-4" aria-hidden="true" />
                </button>
              </>
            ) : null}
          </div>
          {showGalleryControls ? (
            <div className="flex gap-2 overflow-x-auto pb-1">
              {data.media.map((m) => {
                const main = storefrontMediaUrl(m.url);
                const thumb = storefrontMediaUrl(m.thumbnail_url);
                return (
                  <button
                    key={m.media_id}
                    type="button"
                    onClick={() => {
                      setActiveImg(main);
                      if (m.variant_id) setSelectedVariantId(m.variant_id);
                    }}
                    className={`product-media-stage flex h-16 w-16 shrink-0 items-center justify-center overflow-hidden rounded-xl border bg-white p-1 transition ${
                      activeImg === main ? "border-[#15803D] ring-2 ring-[#15803D]/20" : "border-[#E3EDE7] hover:border-[#A7DCBA]"
                    }`}
                  >
                    {thumb ? (
                      <img src={thumb} alt={m.alt_text} className="h-full w-full object-contain" />
                    ) : null}
                  </button>
                );
              })}
            </div>
          ) : null}
        </div>

        {/* Product Info & Buy Box */}
        <div className="flex flex-col space-y-5">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs text-[#5D7367]">
              {data.category ? (
                <Link
                  href={buildCategoryUrl(data.category)}
                  className="rounded-full bg-[#E9F7EE] px-2.5 py-0.5 font-semibold text-[#15803D] hover:bg-[#DCFCE7]"
                >
                  {data.category}
                </Link>
              ) : null}
              <span className="font-mono text-[11px]">Mã: {activeVariant?.product_code || data.product_code || data.sku}</span>
              {hasRealPromo && data.active_promo_label ? (
                <span
                  title={data.active_promo_label}
                  className="max-w-[200px] truncate rounded-full bg-[#FEF2F2] px-2.5 py-0.5 text-[11px] font-semibold text-[#DC2626]"
                >
                  {data.active_promo_label}
                </span>
              ) : null}
            </div>
            <h1 className="mt-2.5 text-2xl font-extrabold leading-tight tracking-tight text-[#0E2419] sm:text-[26px]">
              {data.product_name}
            </h1>
            {packDisplay.badgeLabel ? (
              <div className="mt-2 flex flex-wrap items-center gap-2 text-xs text-[#5D7367]">
                <span
                  className={`inline-flex items-center rounded-md border px-2 py-0.5 text-xs font-semibold ${
                    packDisplay.isMultiPack
                      ? "border-[#86EFAC] bg-[#ECFDF3] text-[#0B5329] dark:border-[#22C55E]/40 dark:bg-[#14532D]/45 dark:text-[#86EFAC]"
                      : "border-[#DCECE2] bg-[#F7FAF8] text-[#1E3A2B] dark:border-[#2A3F33] dark:bg-[#18261E] dark:text-[#D5E6DC]"
                  }`}
                >
                  Quy cách: {packDisplay.badgeLabel}
                </span>
              </div>
            ) : null}
            <div className="mt-4 flex flex-wrap items-baseline gap-2.5" data-testid="pdp-price">
              {showFromPrice ? <span className="text-sm font-semibold text-[#3E5649]">Từ</span> : null}
              <p className={`text-3xl font-extrabold tabular-nums ${hasRealPromo ? "text-[#DC2626]" : "text-[#0B5329]"}`}>
                {displayPrice === null ? "Chưa có giá bán" : formatVnd(displayPrice)}
              </p>
              {hasRealPromo && originalPrice !== null && displayPrice !== null ? (
                <>
                  <span className="text-base text-[#8BA396] line-through tabular-nums">
                    {formatVnd(originalPrice)}
                  </span>
                  <span className="rounded-full bg-[#FEF2F2] px-2.5 py-0.5 text-xs font-extrabold text-[#DC2626] tabular-nums">
                    Giảm {promoPct}% · Tiết kiệm {formatVnd(originalPrice - displayPrice)}
                  </span>
                </>
              ) : null}
              {displayPrice !== null && priceUnit ? (
                <span className="text-sm font-semibold text-[#3E5649]">/ {priceUnit}</span>
              ) : null}
              {pdpUnitPrice ? (
                <span
                  data-testid="pdp-unit-price"
                  className="rounded-full border border-[#DCECE2] bg-[#F4FAF6] px-2.5 py-0.5 text-xs font-semibold text-[#3E5649] tabular-nums"
                >
                  {pdpUnitPrice.labelVi}
                </span>
              ) : null}
            </div>
            {(() => {
              const desc = (data.short_description || "").trim();
              if (!desc) return null;
              const descLower = desc.toLowerCase();
              const isTemplateRepeat =
                descLower.startsWith(data.product_name.toLowerCase()) &&
                (descLower.includes("thương hiệu") || descLower.includes("nhóm "));
              if (isTemplateRepeat) return null;
              return <p className="mt-3 text-sm leading-relaxed text-[#3E5649]">{desc}</p>;
            })()}
          </div>

          {/* Variants selector (mandatory when variants exist) */}
          {hasVariants ? (
            <div className="space-y-2">
              <p className="text-xs font-semibold text-[#0E2419]">
                Chọn quy cách <span className="text-[#B91C1C]">*</span>
              </p>
              <div className="flex flex-wrap gap-2">
                {data.variants.map((v) => {
                  const active = selectedVariantId === v.variant_id;
                  const missingPrice = v.selling_price_vnd === null;
                  return (
                    <button
                      key={v.variant_id}
                      type="button"
                      aria-pressed={active}
                      disabled={missingPrice}
                      onClick={() => {
                        setSelectedVariantId(v.variant_id);
                        setError(null);
                        const matchMedia =
                          data.media.find((m) => m.variant_id === v.variant_id) ??
                          data.media.find((m) => !m.variant_id);
                        setActiveImg(matchMedia ? storefrontMediaUrl(matchMedia.url) : null);
                      }}
                      className={`min-h-[40px] rounded-xl border px-3.5 py-2 text-left text-xs font-semibold transition disabled:cursor-not-allowed disabled:border-[#E3EDE7] disabled:bg-[#F7FAF8] disabled:text-[#5D7367] ${
                        active
                          ? "border-[#15803D] bg-[#E9F7EE] text-[#15803D] ring-1 ring-[#15803D]"
                          : "border-[#C7DDD0] bg-white text-[#3E5649] hover:border-[#15803D]/60"
                      }`}
                    >
                      <span>{v.variant_name}</span>
                      <span className={`ml-1.5 tabular-nums ${v.selling_price_vnd === null ? "font-medium" : "text-[#15803D]"}`}>
                        {v.selling_price_vnd === null ? "Chưa có giá bán" : formatVnd(v.selling_price_vnd)}
                      </span>
                      {!missingPrice && !v.in_stock ? (
                        <span className="ml-1.5 font-medium text-[#B45309]">Tạm hết hàng</span>
                      ) : null}
                    </button>
                  );
                })}
              </div>
            </div>
          ) : null}

          {/* Quantity stepper + Add to Cart + Wishlist */}
          <div className="space-y-2">
            <div className="flex flex-wrap items-center gap-2.5 sm:gap-3">
              <div className="inline-flex h-11 items-center rounded-xl border border-[#C7DDD0] bg-white">
                <button
                  type="button"
                  aria-label="Giảm số lượng"
                  title={qty <= minQty ? `Số lượng tối thiểu là ${minQty}` : "Giảm số lượng"}
                  disabled={qty <= minQty}
                  onClick={() => setQty((prev) => Math.max(minQty, prev - stepQty))}
                  className="flex h-full w-11 items-center justify-center rounded-l-xl text-[#0E2419] hover:bg-[#EFF8F2] disabled:opacity-40"
                >
                  <Minus className="h-4 w-4" aria-hidden="true" />
                </button>
                <input
                  type="number"
                  aria-label="Số lượng"
                  min={minQty}
                  max={maxQty}
                  step={stepQty}
                  value={qty}
                  onChange={(e) => {
                    const raw = Number(e.target.value);
                    if (!Number.isFinite(raw)) return;
                    const clamped = Math.min(maxQty, Math.max(minQty, Math.round(raw)));
                    setQty(clamped);
                  }}
                  className="h-full w-14 border-x border-[#E3EDE7] text-center text-base font-semibold text-[#0E2419] tabular-nums focus:outline-none sm:text-sm"
                />
                <button
                  type="button"
                  aria-label="Tăng số lượng"
                  title={qty + stepQty > maxQty ? `Tối đa ${maxQty} ${sellingUnit || "sản phẩm"} mỗi lần đặt` : "Tăng số lượng"}
                  disabled={qty + stepQty > maxQty}
                  onClick={() => setQty((prev) => Math.min(maxQty, prev + stepQty))}
                  className="flex h-full w-11 items-center justify-center rounded-r-xl text-[#0E2419] hover:bg-[#EFF8F2] disabled:opacity-40"
                >
                  <Plus className="h-4 w-4" aria-hidden="true" />
                </button>
              </div>

              <button
                type="button"
                data-testid="pdp-add-to-cart"
                disabled={adding}
                onClick={(e) => {
                  emitTapRipple(null, e);
                  void handleAdd(e.currentTarget);
                }}
                className="inline-flex min-h-[44px] flex-1 items-center justify-center gap-2 rounded-xl border-2 border-[#15803D] bg-[#EAF6EE] px-4 text-sm font-bold text-[#0E6B38] transition hover:bg-[#15803D] hover:text-white active:scale-[0.96] disabled:opacity-60"
              >
                <ShoppingBag className="h-4 w-4" aria-hidden="true" />
                {adding ? "Đang thêm…" : "Thêm vào giỏ"}
              </button>

              <button
                type="button"
                data-testid="pdp-buy-now"
                disabled={adding}
                onClick={(e) => {
                  emitTapRipple(null, e);
                  void handleBuyNow();
                }}
                className="inline-flex min-h-[44px] flex-1 items-center justify-center gap-2 rounded-xl bg-[#15803D] px-5 text-sm font-extrabold text-white shadow-xs transition hover:bg-[#126B32] active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-1 disabled:opacity-60"
              >
                <Zap className="h-4 w-4" aria-hidden="true" />
                {addedCompanionIds.length > 0
                  ? `Mua ngay + ${addedCompanionIds.length} món kèm`
                  : "Mua ngay"}
              </button>

              <button
                key={`pdp-wl-${heartBurstTick}`}
                type="button"
                aria-label={wishlisted ? "Bỏ khỏi yêu thích" : "Lưu vào yêu thích"}
                aria-pressed={wishlisted}
                onClick={() => {
                  if (!wishlisted) setHeartBurstTick((t) => t + 1);
                  toggleWishlist(data.sku);
                }}
                className={`relative inline-flex min-h-[44px] min-w-[44px] items-center justify-center rounded-xl border px-3 transition-transform active:scale-[0.96] ${
                  wishlisted
                    ? "border-[#FECDD3] bg-[#FFF1F2] text-[#E11D48]"
                    : "border-[#C7DDD0] bg-white text-[#5D7367] hover:border-[#FECDD3] hover:text-[#E11D48]"
                } ${heartBurstTick > 0 && wishlisted ? "sf-heart-burst" : ""}`}
              >
                <Heart
                  className={`h-5 w-5 ${wishlisted ? "fill-[#E11D48]" : ""} ${
                    heartBurstTick > 0 && wishlisted ? "sf-heart-pop" : ""
                  }`}
                  aria-hidden="true"
                />
              </button>
            </div>
            {(minQty > 1 || stepQty > 1 || maxQty < 50) ? (
              <p className="text-[11px] text-[#5D7367]">
                Đặt tối thiểu {minQty}, tối đa {maxQty} {sellingUnit || "sản phẩm"} mỗi lần
                {stepQty > 1 ? ` (bước tăng ${stepQty})` : ""}.
              </p>
            ) : null}
            {((selectedBranch && selectedBranch.sellable_quantity <= 0) || data.total_sellable_qty <= 0) ? (
              <div className="pt-1">
                <BackInStockButton
                  sku={data.sku}
                  productName={data.product_name}
                  locationId={selectedBranch?.location_id ?? selectedLocationId ?? null}
                  variant="full"
                />
              </div>
            ) : null}
          </div>

          {error ? (
            <p className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-3.5 py-2.5 text-xs font-medium text-[#B91C1C]">
              {error}
            </p>
          ) : null}
          {showPostAddCrossSell && recommendations && recommendations.complementary_items.length > 0 ? (
            <PostAddCrossSellBanner
              anchorProductName={data.product_name}
              mainItemId={mainCartItemId}
              selectedLocationId={selectedLocationId}
              items={recommendations.complementary_items}
              onCompanionAdded={({ itemId }) => recordCompanionItemId(itemId)}
              onClose={() => setShowPostAddCrossSell(false)}
            />
          ) : notice ? (
            <div className="flex items-center justify-between gap-2 rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-3.5 py-2.5 text-xs font-medium text-[#15803D]">
              <span className="flex items-center gap-1.5">
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                {notice}
              </span>
              <Link href="/cart" className="font-bold underline">
                Xem giỏ hàng
              </Link>
            </div>
          ) : null}

          {/* Fulfillment summary icons */}
          {selectedBranch ? (
            <div className="flex flex-wrap gap-2 text-xs text-[#3E5649]">
              {selectedBranch.fulfillment_options.includes("PICKUP_IN_STOCK") ||
              selectedBranch.fulfillment_options.includes("TRANSFER_PICKUP") ||
              selectedBranch.fulfillment_options.includes("PREORDER_PICKUP") ? (
                <span className="inline-flex items-center gap-1.5 rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] px-3 py-1.5">
                  <Store className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                  {selectedBranch.fulfillment_options.includes("PICKUP_IN_STOCK")
                    ? `Nhận tại cửa hàng · ${pickupTimingLabel(selectedBranch.location_id, selectedBranch.prep_time_minutes)}`
                    : selectedBranch.fulfillment_options.includes("TRANSFER_PICKUP")
                      ? "Chuyển về cửa hàng bạn chọn · cửa hàng báo ngày nhận"
                      : "Đặt trước · cửa hàng báo ngày nhận"}
                </span>
              ) : null}
              {selectedBranch.fulfillment_options.includes("DELIVERY") ? (
                <span className="inline-flex items-center gap-1.5 rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] px-3 py-1.5">
                  <Truck className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                  Hỗ trợ giao hàng tận nơi
                </span>
              ) : null}
            </div>
          ) : null}

          {/* Dedicated Product Specs Panel right beside the product image gallery */}
          {sideSpecRows.length > 0 ? (
            <div
              data-testid="pdp-specs-box"
              className="rounded-2xl border border-[#DCECE2] bg-[#F4FAF6] p-4"
            >
              <h2 className="flex items-center gap-1.5 border-b border-[#DCECE2] pb-2 text-xs font-extrabold text-[#0B5329]">
                <ClipboardList className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
                Thông số sản phẩm
              </h2>
              <dl className="mt-2.5 grid grid-cols-1 gap-x-5 gap-y-2 sm:grid-cols-2">
                {sideSpecRows.map((row) => (
                  <div
                    key={row.label}
                    className="flex min-w-0 items-baseline justify-between gap-2 text-xs"
                  >
                    <dt className="shrink-0 text-[#5D7367]">{row.label}</dt>
                    <dd
                      title={row.value}
                      className={`min-w-0 truncate text-right font-semibold text-[#0E2419] ${
                        row.mono ? "font-mono text-[11px]" : ""
                      }`}
                    >
                      {row.value}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          ) : null}

          {/* Branch availability */}
          <div className="rounded-2xl border border-[#E3EDE7] bg-[#F7FAF8] p-4">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <h2 className="flex items-center gap-1.5 text-xs font-bold text-[#3E5649]">
                <MapPin className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
                Tồn theo cơ sở
              </h2>
              {selectedBranch?.fulfillment_options.includes("PICKUP_IN_STOCK") ? (
                <span className="text-[11px] font-medium text-[#5D7367]">
                  Nhận quầy: {pickupTimingLabel(selectedBranch.location_id, selectedBranch.prep_time_minutes)}
                </span>
              ) : null}
            </div>
            {data.branch_availability.length === 0 ? (
              <p className="mt-2 text-xs text-[#5D7367]">Chưa có cơ sở niêm yết trực tuyến.</p>
            ) : (
              <ul className="mt-2.5 space-y-1.5 text-xs">
                {data.branch_availability.map((b) => {
                  const packsHere = Math.floor(b.sellable_quantity / packFactor);
                  return (
                  <li
                    key={b.location_id}
                    className={`flex flex-wrap items-center justify-between gap-2 rounded-xl border bg-white px-3 py-2 ${
                      b.location_id === selectedLocationId ? "border-[#15803D]/50" : "border-[#E3EDE7]"
                    }`}
                  >
                    <span className="font-semibold text-[#0E2419]">{b.location_name}</span>
                    <span
                      className={
                        packsHere > 0
                          ? "font-semibold text-[#15803D] tabular-nums"
                          : b.can_transfer_from_other_branch
                            ? "font-medium text-[#1D4ED8]"
                            : b.allow_preorder
                              ? "font-medium text-[#B45309]"
                              : "text-[#5D7367]"
                      }
                    >
                      {!b.is_listed
                        ? "Không bán tại cơ sở"
                        : packsHere > 0
                          ? `Còn ${packsHere} ${sellingUnit}`
                          : b.can_transfer_from_other_branch
                            ? `Tạm hết, còn hàng tại ${b.transfer_source_branch_name ?? "cơ sở khác"}`
                            : b.allow_preorder
                              ? "Nhận đặt trước"
                              : "Tạm hết"}
                    </span>
                  </li>
                  );
                })}
              </ul>
            )}
          </div>
        </div>
      </div>

      {/* Subtle Combo Cross-Link Strip when this product belongs to a live branch combo */}
      {activeMatchedBundle ? (
        <div
          data-testid="pdp-combo-suggestion-strip"
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#B7E4C7] bg-gradient-to-r from-[#F2FAF5] via-[#FAFDF9] to-[#FCF9F2] px-4 py-3 text-xs shadow-2xs dark:border-[#2A4D38] dark:from-[#12261C] dark:via-[#14231B] dark:to-[#1C1A10]"
        >
          <div className="flex min-w-0 items-center gap-2.5">
            <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-[#E9F7EE] text-[#15803D] ring-1 ring-[#B7E4C7] dark:bg-[#173324] dark:text-[#86EFAC]">
              <PackagePlus className="h-4 w-4" aria-hidden="true" />
            </span>
            <p className="text-[#2E4638] dark:text-[#C5DACD]">
              <span className="font-semibold text-[#0B5329] dark:text-[#86EFAC]">
                Gợi ý tiết kiệm thời gian:
              </span>{" "}
              Sản phẩm này nằm trong bộ Combo{" "}
              <strong className="font-extrabold text-[#0E2419] dark:text-[#ECFDF5]">
                {activeMatchedBundle.title}
              </strong>{" "}
              ({activeMatchedBundle.items.length} món · {formatVnd(activeMatchedBundle.total_price_vnd)})
            </p>
          </div>
          <Link
            href={`/combos#${encodeURIComponent(activeMatchedBundle.bundle_code)}`}
            className="inline-flex min-h-[34px] shrink-0 items-center gap-1 whitespace-nowrap rounded-full bg-[#15803D] px-3.5 text-xs font-bold text-white transition hover:bg-[#126B32]"
          >
            <span>Xem &amp; tùy chọn mua theo bộ</span>
            <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      ) : null}

      {/* Description, specs & policy */}
      <section className="grid gap-5 md:grid-cols-2">
        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-5 sm:p-6">
          <h2 className="text-base font-extrabold text-[#0E2419]">Mô tả chi tiết sản phẩm</h2>
          <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-[#3E5649]">
            {data.description_text ?? "Thông tin chi tiết sản phẩm đang được cửa hàng cập nhật."}
          </p>
          {extraSpecRows.length > 0 ? (
            <dl className="mt-4 divide-y divide-[#EEF5F0] rounded-xl border border-[#E3EDE7]">
              {extraSpecRows.map((row) => (
                <div key={row.label} className="grid grid-cols-2 gap-3 px-3.5 py-2 text-xs">
                  <dt className="font-medium text-[#5D7367]">{row.label}</dt>
                  <dd className={`text-right font-semibold text-[#0E2419] ${row.mono ? "font-mono" : ""}`}>
                    {row.value}
                  </dd>
                </div>
              ))}
            </dl>
          ) : null}
        </div>

        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-5 sm:p-6">
          <h2 className="text-base font-extrabold text-[#0E2419]">Chính sách nhận hàng &amp; đổi trả</h2>
          {data.policy_note ? (
            <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-[#3E5649]">{data.policy_note}</p>
          ) : (
            <ul className="mt-2.5 space-y-1.5 text-sm text-[#3E5649]">
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
                <span>Kiểm hàng trực tiếp khi nhận</span>
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
                <span>Đổi trả nếu bao bì rách, lỗi hoặc giao nhầm</span>
              </li>
              <li className="flex items-center gap-2">
                <CheckCircle2 className="h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
                <span>Gửi yêu cầu nhanh trong mục Đơn hàng</span>
              </li>
            </ul>
          )}
        </div>
      </section>

      {/* 1. Complementary / Cross-Sell Recommendations ("Thường mua kèm để dùng trọn bộ") */}
      {addedCompanionIds.length > 0 ? (
        <div
          data-testid="pdp-companion-bundle-bar"
          className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#86EFAC] bg-[#F0FDF4] px-4 py-3 text-xs text-[#0B5329]"
        >
          <span className="flex items-center gap-2 font-semibold">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
            Đã thêm kèm {addedCompanionIds.length} sản phẩm vào giỏ — sẽ được thanh toán gộp khi bạn vào mục thanh toán.
          </span>
          <button
            type="button"
            disabled={adding}
            onClick={() => void handleBuyNow()}
            className="inline-flex min-h-[34px] items-center gap-1.5 rounded-full bg-[#15803D] px-4 text-xs font-bold text-white hover:bg-[#126B32] disabled:opacity-60"
          >
            <Zap className="h-3.5 w-3.5" aria-hidden="true" />
            Thanh toán kèm ngay
          </button>
        </div>
      ) : null}
      <RecommendationShelf
        mode="complementary"
        testId="pdp-complementary-section"
        title="Thường mua kèm để dùng trọn bộ"
        subtitle="Bấm Thêm kèm để tự động chọn sẵn và thanh toán gộp cùng sản phẩm này"
        items={recommendations?.complementary_items ?? []}
        loading={recLoading}
        onItemAdded={({ itemId }) => recordCompanionItemId(itemId)}
      />

      {/* 2. Similar / Substitute Recommendations ("Sản phẩm tương tự để so sánh") */}
      {recommendations && recommendations.similar_items.length > 0 ? (
        <RecommendationShelf
          mode="similar"
          testId="pdp-similar-section"
          title="Sản phẩm tương tự để so sánh"
          subtitle={
            recommendations.anchor_need_group_vi
              ? `Các lựa chọn cùng nhóm ${recommendations.anchor_need_group_vi.toLowerCase()} đang còn hàng`
              : "Các lựa chọn cùng công dụng để bạn dễ so sánh"
          }
          items={recommendations.similar_items}
          loading={recLoading}
          actionHref={data.category ? buildCategoryUrl(data.category) : undefined}
          actionLabel={data.category ? "Xem toàn bộ danh mục" : undefined}
        />
      ) : !recLoading && data.related_products && data.related_products.length > 0 ? (
        <section aria-labelledby="related-heading" className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 id="related-heading" className="text-base font-extrabold tracking-tight text-[#0E2419] sm:text-lg">
              Sản phẩm cùng danh mục
            </h2>
            {data.category ? (
              <Link href={buildCategoryUrl(data.category)} className="text-xs font-bold text-[#15803D] hover:underline">
                Xem thêm
              </Link>
            ) : null}
          </div>
          <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4 sm:gap-3">
            {data.related_products.map((item) => (
              <ProductCard key={item.product_id} product={item} />
            ))}
          </div>
        </section>
      ) : null}

      {/* Reviews */}
      <section className="rounded-2xl border border-[#E3EDE7] bg-white p-5 sm:p-6">
        <h2 className="flex items-center gap-2 text-base font-extrabold text-[#0E2419]">
          <Star className="h-4 w-4 text-[#D97706]" aria-hidden="true" />
          Đánh giá từ khách hàng đã mua ({data.reviews.length})
        </h2>
        {data.reviews.length === 0 ? (
          <p className="mt-3 text-sm text-[#5D7367]">Chưa có đánh giá nào cho sản phẩm này.</p>
        ) : (
          <div className="mt-4 space-y-3">
            {data.reviews.map((r) => (
              <div key={r.review_id} className="rounded-xl border border-[#E3EDE7] p-4 text-sm">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-[#0E2419]">
                    {r.author_display_name} · {r.rating}/5 sao
                  </span>
                  <span className="text-[#5D7367]">{formatDateTimeVi(r.created_at)}</span>
                </div>
                <p className="mt-1.5 text-[#3E5649]">{r.comment_text}</p>
                {r.store_reply_text ? (
                  <p className="mt-2 rounded-lg bg-[#E9F7EE] px-3 py-2 text-xs text-[#15803D]">
                    <strong>Phản hồi từ cửa hàng:</strong> {r.store_reply_text}
                  </p>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Recently Viewed Products */}
      <RecentlyViewedShelf excludeSku={data.sku} />

      {/* Mobile Sticky Bottom Purchase Bar (App-grade 1-thumb conversion) */}
      <div
        data-testid="pdp-mobile-sticky-bar"
        className="fixed inset-x-0 bottom-0 z-30 flex items-center gap-2 border-t border-[#DCECE2] bg-white/98 px-3 pt-2 pb-[calc(0.625rem+env(safe-area-inset-bottom))] shadow-[0_-8px_24px_rgba(14,36,25,0.08)] backdrop-blur-md md:hidden"
      >
        <button
          type="button"
          onClick={openMiniCart}
          aria-label={cartCount > 0 ? `Mở giỏ hàng (${cartCount} sản phẩm)` : "Mở giỏ hàng"}
          className="relative inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border border-[#C7DDD0] bg-[#F7FAF8] text-[#0E2419] active:scale-95"
        >
          <ShoppingBag className="h-5 w-5 text-[#15803D]" aria-hidden="true" />
          {cartCount > 0 ? (
            <span className="absolute -top-1 -right-1 inline-flex min-w-[18px] items-center justify-center rounded-full bg-[#DC2626] px-1 py-0.5 text-[10px] font-extrabold leading-none text-white tabular-nums">
              {cartCount > 99 ? "99+" : cartCount}
            </span>
          ) : null}
        </button>

        <button
          type="button"
          aria-label={wishlisted ? "Bỏ khỏi yêu thích" : "Lưu vào yêu thích"}
          aria-pressed={wishlisted}
          onClick={() => {
            if (!wishlisted) setHeartBurstTick((t) => t + 1);
            toggleWishlist(data.sku);
          }}
          className={`inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-xl border active:scale-95 ${
            wishlisted
              ? "border-[#FECDD3] bg-[#FFF1F2] text-[#E11D48]"
              : "border-[#C7DDD0] bg-white text-[#5D7367]"
          }`}
        >
          <Heart className={`h-5 w-5 ${wishlisted ? "fill-[#E11D48]" : ""}`} aria-hidden="true" />
        </button>

        <button
          type="button"
          disabled={adding}
          onClick={(e) => {
            emitTapRipple(null, e);
            void handleAdd(e.currentTarget);
          }}
          className="inline-flex min-h-[44px] flex-1 items-center justify-center gap-1.5 rounded-xl border-2 border-[#15803D] bg-[#EAF6EE] px-2.5 text-xs font-bold text-[#0E6B38] active:scale-[0.97] disabled:opacity-60"
        >
          <ShoppingBag className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span className="truncate">{adding ? "Đang thêm…" : "Thêm vào giỏ"}</span>
        </button>

        <button
          type="button"
          disabled={adding}
          onClick={(e) => {
            emitTapRipple(null, e);
            void handleBuyNow();
          }}
          className="inline-flex min-h-[44px] flex-1 items-center justify-center gap-1.5 rounded-xl bg-[#15803D] px-3 text-xs font-extrabold text-white shadow-xs active:scale-[0.97] disabled:opacity-60"
        >
          <Zap className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span className="truncate">
            {addedCompanionIds.length > 0 ? `Mua ngay (+${addedCompanionIds.length})` : "Mua ngay"}
          </span>
        </button>
      </div>
    </div>
  );
}
