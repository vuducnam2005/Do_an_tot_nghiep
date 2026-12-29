"use client";

import { memo, useCallback, useEffect, useRef, useState, type CSSProperties } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Heart, Loader2, Minus, Package, Plus, ShoppingCart, Star, Zap } from "lucide-react";
import { formatVnd, photoPlaceholderLabel, storefrontMediaUrl, type ProductCardItem } from "@/lib/api";
import { buildBuyNowCheckoutUrl } from "@/lib/catalog-navigation";
import { snapshotFromProductCard } from "@/lib/guest-cart";
import { formatPackSpecDisplay } from "@/lib/pack-spec";
import { playWishlistSound } from "@/lib/sound-effects";
import { emitTapRipple } from "@/lib/tap-ripple";
import { tetStampFor } from "@/lib/tet-products";
import { computeUnitPriceDisplay } from "@/lib/unit-price";
import { BackInStockButton } from "./back-in-stock-button";
import { useCartMotion } from "./cart-motion-provider";
import { useStorefront } from "./storefront-provider";

function PhotoPlaceholder({ label }: { label: string }) {
  return (
    <span className="flex flex-col items-center justify-center gap-1 px-1 text-center text-[#5D7367]">
      <Package className="h-8 w-8 text-[#C7DDD0]" aria-hidden="true" />
      <span className="text-[10.5px] font-medium leading-tight">{label}</span>
    </span>
  );
}

const HEART_BURST_RAYS = [
  { tx: 0, ty: -22, rot: -15, color: "#E11D48", star: true },
  { tx: 16, ty: -16, rot: 35, color: "#F5D076", star: false },
  { tx: 22, ty: 0, rot: 70, color: "#FB7185", star: true },
  { tx: 16, ty: 16, rot: 110, color: "#34D399", star: false },
  { tx: 0, ty: 22, rot: 145, color: "#FDE68A", star: true },
  { tx: -16, ty: 16, rot: -115, color: "#E11D48", star: false },
  { tx: -22, ty: 0, rot: -75, color: "#F5D076", star: true },
  { tx: -16, ty: -16, rot: -35, color: "#FB7185", star: false },
] as const;

function WishlistCrystalBurst({ tick }: { tick: number }) {
  if (tick <= 0) return null;
  return (
    <span
      key={tick}
      aria-hidden="true"
      className="pointer-events-none absolute inset-0 z-30 flex items-center justify-center overflow-visible"
    >
      {HEART_BURST_RAYS.map((ray, idx) => {
        const style = {
          "--tx": `${ray.tx}px`,
          "--ty": `${ray.ty}px`,
          "--rot": `${ray.rot}deg`,
        } as CSSProperties;
        return ray.star ? (
          <svg
            key={idx}
            viewBox="0 0 12 12"
            fill={ray.color}
            style={style}
            className="sf-sparkle-particle absolute h-2.5 w-2.5"
          >
            <path d="M6 0L7.4 4.6L12 6L7.4 7.4L6 12L4.6 7.4L0 6L4.6 4.6L6 0Z" />
          </svg>
        ) : (
          <span
            key={idx}
            style={{ ...style, backgroundColor: ray.color }}
            className="sf-sparkle-particle absolute h-1.5 w-1.5 rounded-full"
          />
        );
      })}
    </span>
  );
}

const MAX_TILT_DEG = 3.5;

export const ProductCard = memo(function ProductCard({
  product,
  variant = "grid",
  showBuyNow = true,
  className = "",
}: {
  product: ProductCardItem;
  variant?: "grid" | "list";
  showBuyNow?: boolean;
  className?: string;
}) {
  const router = useRouter();
  const {
    addToCart,
    setCartItemQuantity,
    cartQtyBySku,
    customer,
    selectedLocationId,
    isWishlisted,
    toggleWishlist,
  } = useStorefront();
  const { triggerFlyToCart } = useCartMotion();
  const [busy, setBusy] = useState(false);
  const [buyNowBusy, setBuyNowBusy] = useState(false);
  const [qtyDir, setQtyDir] = useState<"up" | "down">("up");
  const [heartBurstTick, setHeartBurstTick] = useState(0);
  const mediaRef = useRef<HTMLDivElement | null>(null);
  const cardRef = useRef<HTMLElement | null>(null);
  const spotRafRef = useRef<number | null>(null);

  useEffect(() => {
    return () => {
      if (spotRafRef.current !== null) window.cancelAnimationFrame(spotRafRef.current);
    };
  }, []);

  // Pointer spotlight and 3D tilt: CSS variables only, no React re-render.
  const handleCardMouseMove = useCallback((e: React.MouseEvent<HTMLElement>) => {
    const el = cardRef.current;
    if (!el) return;
    const cx = e.clientX;
    const cy = e.clientY;
    if (spotRafRef.current !== null) return;
    spotRafRef.current = window.requestAnimationFrame(() => {
      spotRafRef.current = null;
      const rect = el.getBoundingClientRect();
      el.style.setProperty("--spot-x", `${Math.round(cx - rect.left)}px`);
      el.style.setProperty("--spot-y", `${Math.round(cy - rect.top)}px`);
      const across = Math.max(-0.5, Math.min(0.5, (cx - rect.left) / rect.width - 0.5));
      const down = Math.max(-0.5, Math.min(0.5, (cy - rect.top) / rect.height - 0.5));
      el.style.setProperty("--tilt-x", `${(down * -2 * MAX_TILT_DEG).toFixed(2)}deg`);
      el.style.setProperty("--tilt-y", `${(across * 2 * MAX_TILT_DEG).toFixed(2)}deg`);
    });
  }, []);

  const imgUrl = storefrontMediaUrl(product.primary_image_url);
  const wishlisted = isWishlisted(product.sku);
  const inCartQty = !product.has_variants ? (cartQtyBySku[product.sku] ?? 0) : 0;
  const minQty = Math.max(1, product.min_order_qty || 1);
  const maxQty = Math.max(minQty, product.max_order_qty || 50);
  const stepQty = Math.max(1, product.qty_step || 1);

  const qtyAtBranch =
    selectedLocationId && typeof product.branch_sellable_qty === "number"
      ? product.branch_sellable_qty
      : product.total_sellable_qty;
  const inStockHere = qtyAtBranch > 0;
  const packDisplay = formatPackSpecDisplay({
    productName: product.product_name,
    packSpec: product.pack_spec,
    unit: product.unit,
  });
  const specLabel = packDisplay.badgeLabel;
  const priceUnitLabel =
    (product.price_is_from ? product.price_unit_label?.toLowerCase() : null) || packDisplay.priceUnitLabel;
  const unitPriceDisplay = computeUnitPriceDisplay({
    sellingPriceVnd: product.selling_price_vnd,
    packSpec: product.pack_spec,
    productName: product.product_name,
  });
  const stockUnit = product.unit?.trim().toLowerCase() ?? "";
  const titleNorm = product.product_name.toLowerCase().replace(/\s+/g, "");
  const specNorm = specLabel ? specLabel.toLowerCase().replace(/\s+/g, "") : "";
  const showDistinctSpecBadge = Boolean(specLabel && (!specNorm || !titleNorm.includes(specNorm)));
  const hasRealPromo =
    typeof product.promo_discount_pct === "number" &&
    product.promo_discount_pct > 0 &&
    typeof product.original_price_vnd === "number" &&
    product.original_price_vnd > product.selling_price_vnd;
  const tetStamp = tetStampFor(product);
  const hasVerifiedRating = product.review_count > 0 && typeof product.avg_rating === "number";
  const canPurchase = inStockHere || product.in_stock_any_branch || product.allow_preorder;

  const handleBuyNow = (e: React.MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (buyNowBusy || !canPurchase) return;
    emitTapRipple(cardRef.current, e);
    setBuyNowBusy(true);
    window.setTimeout(() => setBuyNowBusy(false), 3000);
    if (product.has_variants) {
      router.push(`/products/${encodeURIComponent(product.slug)}?intent=buy_now`);
      return;
    }
    const target = buildBuyNowCheckoutUrl({
      sku: product.sku,
      qty: minQty,
      locationId: inStockHere ? selectedLocationId : null,
    });
    if (!customer) {
      router.push(`/login?next=${encodeURIComponent(target)}`);
      return;
    }
    router.push(target);
  };

  const handleAdd = async (e: React.MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (busy || !canPurchase) return;
    if (product.has_variants) {
      router.push(`/products/${encodeURIComponent(product.slug)}`);
      return;
    }
    const snapshot = snapshotFromProductCard(product);
    emitTapRipple(cardRef.current, e);
    const flight = triggerFlyToCart({
      imageUrl: imgUrl,
      sourceElement: mediaRef.current ?? e.currentTarget,
      fallbackText: product.product_name,
      deltaCount: minQty,
    });
    setQtyDir("up");
    setBusy(true);
    const res = await addToCart(product.sku, minQty, null, { snapshot });
    setBusy(false);
    if (!res.ok) {
      flight.releaseEarly();
    }
  };

  const handleStepIncrement = async (e: React.MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (busy || inCartQty + stepQty > maxQty) return;
    const nextQty = Math.min(maxQty, inCartQty + stepQty);
    const snapshot = snapshotFromProductCard(product);
    const flight = triggerFlyToCart({
      imageUrl: imgUrl,
      sourceElement: mediaRef.current ?? e.currentTarget,
      fallbackText: product.product_name,
      deltaCount: nextQty - inCartQty,
    });
    setQtyDir("up");
    setBusy(true);
    const res = await setCartItemQuantity(product.sku, nextQty, null, {
      snapshot,
      silentToast: true,
    });
    setBusy(false);
    if (!res.ok) {
      flight.releaseEarly();
    }
  };

  const handleStepDecrement = async (e: React.MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (busy) return;
    const nextQty = inCartQty - stepQty;
    const snapshot = snapshotFromProductCard(product);
    setQtyDir("down");
    setBusy(true);
    await setCartItemQuantity(product.sku, nextQty < minQty ? 0 : nextQty, null, {
      snapshot,
      silentToast: true,
    });
    setBusy(false);
  };

  const handleToggleWishlist = (e: React.MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (!wishlisted) {
      setHeartBurstTick((t) => t + 1);
      playWishlistSound();
    }
    toggleWishlist(product.sku);
  };

  const stockBadge = inStockHere ? (
    <span className="inline-flex shrink-0 items-center rounded-full bg-[#DCFCE7] px-2 py-0.5 text-[11px] font-semibold text-[#15803D] tabular-nums">
      {typeof product.branch_sellable_qty === "number" && product.branch_sellable_qty > 0
        ? `Còn ${product.branch_sellable_qty} ${stockUnit}`
        : `Còn ${qtyAtBranch} ${stockUnit}`}
    </span>
  ) : product.in_stock_any_branch ? (
    <span className="inline-flex shrink-0 items-center rounded-full bg-[#EFF6FF] px-2 py-0.5 text-[11px] font-medium text-[#1D4ED8]">
      Có tại cơ sở khác
    </span>
  ) : product.allow_preorder ? (
    <span className="inline-flex shrink-0 items-center rounded-full bg-[#FFFBEB] px-2 py-0.5 text-[11px] font-medium text-[#B45309]">
      Nhận đặt trước
    </span>
  ) : (
    <span className="inline-flex shrink-0 items-center rounded-full bg-[#F1F6F3] px-2 py-0.5 text-[11px] font-medium text-[#5D7367]">
      Tạm hết hàng
    </span>
  );

  const renderQuickStepper = (compact = false) => (
    <div
      data-testid="card-qty-stepper"
      className={`inline-flex min-h-[36px] w-full items-center justify-between overflow-hidden rounded-xl border border-[#15803D] bg-[#EAF6EE] text-[#0B5329] transition-all duration-200 ${
        compact ? "px-0.5" : ""
      }`}
    >
      <button
        type="button"
        disabled={busy}
        data-testid="card-stepper-dec"
        aria-label={`Giảm số lượng ${product.product_name}`}
        onClick={handleStepDecrement}
        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-l-xl text-[#0B5329] transition-transform hover:bg-[#DCFCE7] active:scale-[0.96] disabled:opacity-45"
      >
        <Minus className="h-3.5 w-3.5" aria-hidden="true" />
      </button>
      <span
        data-testid="card-stepper-qty"
        className="min-w-[24px] overflow-hidden text-center text-xs font-extrabold tabular-nums text-[#0B5329]"
      >
        <span
          key={`${product.sku}-${inCartQty}`}
          className={qtyDir === "up" ? "sf-qty-tick-up" : "sf-qty-tick-down"}
        >
          {inCartQty}
        </span>
      </span>
      <button
        type="button"
        disabled={busy || inCartQty + stepQty > maxQty}
        data-testid="card-stepper-inc"
        aria-label={`Tăng số lượng ${product.product_name}`}
        onClick={handleStepIncrement}
        className="flex h-9 w-9 shrink-0 items-center justify-center rounded-r-xl bg-[#15803D] text-white transition-transform hover:bg-[#126B32] active:scale-[0.96] disabled:opacity-45"
      >
        {busy ? (
          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
        ) : (
          <Plus className="h-3.5 w-3.5" aria-hidden="true" />
        )}
      </button>
    </div>
  );

  if (variant === "list") {
    return (
      <article
        ref={cardRef}
        onMouseMove={handleCardMouseMove}
        data-sku={product.sku}
        className={`sf-card-physics group relative flex gap-3.5 overflow-hidden rounded-2xl border border-[#E3EDE7] bg-white p-3 hover:-translate-y-1 hover:border-[#86EFAC] hover:shadow-[0_22px_38px_-16px_rgba(11,83,41,0.34)] sm:gap-4 sm:p-3.5 ${className}`}
      >
        <span
          aria-hidden="true"
          className="sf-card-spotlight pointer-events-none absolute inset-0 z-0 opacity-0 transition-opacity duration-200 group-hover:opacity-100"
        />
        <div ref={mediaRef} className="relative z-10 shrink-0">
          <Link
            href={`/products/${encodeURIComponent(product.slug)}`}
            prefetch={false}
            className="product-media-stage relative flex h-24 w-24 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-[#EDF4EF] bg-white p-2 sm:h-28 sm:w-28"
          >
            {imgUrl ? (
              <img
                src={imgUrl}
                alt={product.product_name}
                width={112}
                height={112}
                loading="lazy"
                decoding="async"
                className="h-full w-full object-contain transition-[scale] duration-500 ease-[cubic-bezier(0.16,1,0.3,1)] group-hover:scale-105"
              />
            ) : (
              <PhotoPlaceholder label={photoPlaceholderLabel(product.photo_status)} />
            )}
            {tetStamp ? (
              <span className="tet-stamp pointer-events-none absolute bottom-1 left-1">{tetStamp}</span>
            ) : null}
            {hasRealPromo ? (
              <span className="sf-badge-sheen absolute left-1.5 top-1.5 rounded-full bg-[#DC2626] px-1.5 py-0.5 text-[10px] font-bold text-white tabular-nums">
                -{product.promo_discount_pct}%
              </span>
            ) : null}
          </Link>
        </div>

        <div className="relative z-10 flex min-w-0 flex-1 flex-col justify-between gap-2">
          <div>
            <div className="flex items-start justify-between gap-2">
              <div className="flex min-w-0 flex-wrap items-center gap-1.5">
                {product.category ? (
                  <span className="truncate text-[11px] font-medium text-[#5D7367]">{product.category}</span>
                ) : null}
                {stockBadge}
              </div>
              <button
                key={`wl-list-${heartBurstTick}`}
                type="button"
                aria-label={wishlisted ? `Bỏ thích ${product.product_name}` : `Yêu thích ${product.product_name}`}
                aria-pressed={wishlisted}
                onClick={handleToggleWishlist}
                className={`relative flex h-8 w-8 shrink-0 items-center justify-center rounded-full border border-[#E3EDE7] bg-white transition-transform hover:border-[#FECACA] hover:text-[#E11D48] active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] ${
                  wishlisted ? "text-[#E11D48]" : "text-[#5D7367]"
                } ${heartBurstTick > 0 && wishlisted ? "sf-heart-burst" : ""}`}
              >
                <Heart
                  className={`h-4 w-4 ${wishlisted ? "fill-[#E11D48] text-[#E11D48]" : ""} ${
                    heartBurstTick > 0 && wishlisted ? "sf-heart-pop" : ""
                  }`}
                  aria-hidden="true"
                />
                {wishlisted ? <WishlistCrystalBurst tick={heartBurstTick} /> : null}
              </button>
            </div>
            <Link
              href={`/products/${encodeURIComponent(product.slug)}`}
              prefetch={false}
              title={product.product_name}
              className="mt-0.5 line-clamp-2 text-sm font-semibold leading-snug text-[#0E2419] transition group-hover:text-[#15803D] sm:text-[15px]"
            >
              {product.product_name}
            </Link>
            <div className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-[#5D7367]">
              {specLabel ? (
                <span
                  className={`inline-flex items-center rounded-md border px-1.5 py-0.5 text-[11px] font-semibold ${
                    packDisplay.isMultiPack
                      ? "border-[#B7E4C7] bg-[#E9F7EE] text-[#0B5329] dark:border-[#22C55E]/40 dark:bg-[#14532D]/45 dark:text-[#86EFAC]"
                      : "border-[#E2ECE6] bg-[#F7FAF8] text-[#1E3A2B] dark:border-[#2A3F33] dark:bg-[#18261E] dark:text-[#D5E6DC]"
                  }`}
                >
                  {specLabel}
                </span>
              ) : null}
              {product.brand_name ? <span>{product.brand_name}</span> : null}
              {!product.brand_name && !specLabel ? <span>{`Mã: ${product.product_code || product.sku}`}</span> : null}
              {hasVerifiedRating ? (
                <span className="inline-flex items-center gap-0.5 font-semibold text-[#0E2419]">
                  <Star className="h-3.5 w-3.5 fill-[#F59E0B] text-[#F59E0B]" aria-hidden="true" />
                  {product.avg_rating?.toFixed(1)}
                  <span className="font-normal text-[#5D7367]">({product.review_count})</span>
                </span>
              ) : null}
            </div>
            {product.short_description ? (
              <p className="mt-1 hidden line-clamp-2 text-xs leading-relaxed text-[#3E5649] sm:block">
                {product.short_description}
              </p>
            ) : null}
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2.5 pt-1">
            <div className="flex flex-wrap items-baseline gap-1.5">
              {product.price_is_from ? <span className="text-xs font-medium text-[#4D6357]">Từ</span> : null}
              <span className={`text-base font-extrabold tabular-nums sm:text-lg ${hasRealPromo ? "text-[#DC2626]" : "text-[#0E2419]"}`}>
                {formatVnd(product.selling_price_vnd)}
              </span>
              {hasRealPromo && product.original_price_vnd ? (
                <span className="text-xs text-[#8BA396] line-through tabular-nums">
                  {formatVnd(product.original_price_vnd)}
                </span>
              ) : null}
              {priceUnitLabel ? (
                <span className="text-xs font-medium text-[#4D6357]">/ {priceUnitLabel}</span>
              ) : null}
              {unitPriceDisplay ? (
                <span
                  data-testid="card-unit-price"
                  className="rounded-md bg-[#F2F8F4] px-1.5 py-0.5 text-[10.5px] font-semibold text-[#3E5649] tabular-nums"
                >
                  {unitPriceDisplay.labelVi}
                </span>
              ) : null}
            </div>

            {product.has_variants ? (
              <Link
                href={`/products/${encodeURIComponent(product.slug)}`}
                prefetch={false}
                className="inline-flex h-9 items-center justify-center rounded-xl border border-[#15803D] px-3.5 text-xs font-semibold text-[#15803D] transition hover:bg-[#E9F7EE] active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
              >
                Chọn quy cách
              </Link>
            ) : canPurchase ? (
              <div className="flex flex-wrap items-center gap-2">
                {inCartQty >= 1 ? (
                  <div className="w-[120px]">{renderQuickStepper(true)}</div>
                ) : (
                  <button
                    type="button"
                    disabled={busy}
                    data-testid="card-add-to-cart"
                    aria-label={`Thêm ${product.product_name} vào giỏ hàng`}
                    onClick={handleAdd}
                    className="inline-flex h-9 items-center justify-center gap-1.5 whitespace-nowrap rounded-xl border border-[#B7E4C7] bg-[#EAF6EE] px-3 text-xs font-semibold text-[#0E6B38] transition-all duration-200 hover:border-[#15803D] hover:bg-[#DCFCE7] active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] disabled:opacity-60"
                  >
                    {busy ? (
                      <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" aria-hidden="true" />
                    ) : (
                      <ShoppingCart className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    )}
                    <span>Thêm vào giỏ</span>
                  </button>
                )}
                {showBuyNow ? (
                  <button
                    type="button"
                    disabled={buyNowBusy}
                    data-testid="card-buy-now"
                    aria-label={`Mua ngay ${product.product_name}`}
                    onClick={handleBuyNow}
                    className="inline-flex h-9 items-center justify-center gap-1.5 whitespace-nowrap rounded-xl bg-[#15803D] px-3.5 text-xs font-bold text-white shadow-2xs transition hover:bg-[#126B32] active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-1 disabled:opacity-60"
                  >
                    {buyNowBusy ? (
                      <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" aria-hidden="true" />
                    ) : (
                      <Zap className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    )}
                    <span>{buyNowBusy ? "Đang mở…" : "Mua ngay"}</span>
                  </button>
                ) : null}
              </div>
            ) : (
              <div className="min-w-[156px]">
                <BackInStockButton
                  sku={product.sku}
                  productName={product.product_name}
                  locationId={selectedLocationId || null}
                  variant="compact"
                />
              </div>
            )}
          </div>
        </div>
      </article>
    );
  }

  const lowStock = inStockHere && qtyAtBranch <= 5;
  const stockLine = inStockHere ? (
    <span className={`inline-flex items-center gap-1 text-[11px] font-medium ${lowStock ? "text-[#B45309]" : "text-[#15803D]"}`}>
      <span aria-hidden="true" className={`h-1.5 w-1.5 shrink-0 rounded-full ${lowStock ? "bg-[#F59E0B]" : "bg-[#22C55E]"}`} />
      <span className="truncate tabular-nums">{lowStock ? `Sắp hết · còn ${qtyAtBranch} ${stockUnit}` : `Còn ${qtyAtBranch} ${stockUnit}`}</span>
    </span>
  ) : product.in_stock_any_branch ? (
    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#1D4ED8]">
      <span aria-hidden="true" className="h-1.5 w-1.5 shrink-0 rounded-full bg-[#3B82F6]" />
      <span className="truncate">Có tại cơ sở khác</span>
    </span>
  ) : product.allow_preorder ? (
    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#B45309]">
      <span aria-hidden="true" className="h-1.5 w-1.5 shrink-0 rounded-full bg-[#F59E0B]" />
      <span className="truncate">Nhận đặt trước</span>
    </span>
  ) : (
    <span className="inline-flex items-center gap-1 text-[11px] font-medium text-[#6B7F74]">
      <span aria-hidden="true" className="h-1.5 w-1.5 shrink-0 rounded-full bg-[#A3B8AC]" />
      <span className="truncate">Tạm hết hàng</span>
    </span>
  );

  return (
    <article
      ref={cardRef}
      onMouseMove={handleCardMouseMove}
      data-sku={product.sku}
      className={`sf-card-physics tet-tilt @container group relative flex flex-col overflow-hidden rounded-2xl border border-[#E6EEE9] bg-white p-2 hover:-translate-y-1 hover:border-[#86EFAC] hover:shadow-[0_24px_42px_-16px_rgba(11,83,41,0.34)] focus-within:border-[#BFE3CC] ${className}`}
    >
      <span
        aria-hidden="true"
        className="sf-card-spotlight pointer-events-none absolute inset-0 z-0 opacity-0 transition-opacity duration-200 group-hover:opacity-100"
      />
      <div ref={mediaRef} className="relative z-10">
        <Link
          href={`/products/${encodeURIComponent(product.slug)}`}
          prefetch={false}
          aria-label={product.product_name}
          className="product-media-stage relative flex aspect-[5/4] items-center justify-center overflow-hidden rounded-xl border border-[#EDF4EF] bg-white p-2 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
        >
          {imgUrl ? (
            <img
              src={imgUrl}
              alt={product.product_name}
              width={320}
              height={320}
              loading="lazy"
              decoding="async"
              className="h-full w-full object-contain transition-[scale] duration-500 ease-out group-hover:scale-105"
            />
          ) : (
            <PhotoPlaceholder label={photoPlaceholderLabel(product.photo_status)} />
          )}
          {showDistinctSpecBadge ? (
            <span
              data-preserve-light="true"
              className={`absolute bottom-1.5 left-1.5 max-w-[92%] truncate rounded-md border px-1.5 py-0.5 text-[10px] font-semibold shadow-[0_1px_2px_rgba(14,36,25,0.1)] ${
                packDisplay.isMultiPack
                  ? "border-[#86EFAC] bg-[#ECFDF3]/95 text-[#0B5329]"
                  : "border-[#E2ECE6] bg-white/95 text-[#1E3A2B]"
              }`}
            >
              {specLabel}
            </span>
          ) : null}
        </Link>

        <div className="pointer-events-none absolute left-1.5 top-1.5 flex flex-col items-start gap-1">
          {hasRealPromo ? (
            <span className="sf-badge-sheen inline-flex items-center rounded-md bg-gradient-to-r from-[#DC2626] to-[#EA580C] px-1.5 py-0.5 text-[10.5px] font-extrabold text-white shadow-xs tabular-nums">
              -{product.promo_discount_pct}%
            </span>
          ) : null}
          {tetStamp ? (
            <span data-testid="card-tet-stamp" className="tet-stamp">
              {tetStamp}
            </span>
          ) : null}
        </div>

        <button
          key={`wl-grid-${heartBurstTick}`}
          type="button"
          data-preserve-light="true"
          aria-label={wishlisted ? `Bỏ thích ${product.product_name}` : `Yêu thích ${product.product_name}`}
          aria-pressed={wishlisted}
          onClick={handleToggleWishlist}
          className={`absolute right-1.5 top-1.5 flex h-9 w-9 items-center justify-center rounded-full border border-[#E2ECE6] bg-white/95 shadow-[0_1px_4px_rgba(14,36,25,0.1)] transition-transform hover:text-[#E11D48] active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] sm:h-8 sm:w-8 ${
            wishlisted ? "text-[#E11D48]" : "text-[#4D6357]"
          } ${heartBurstTick > 0 && wishlisted ? "sf-heart-burst" : ""}`}
        >
          <Heart
            className={`h-3.5 w-3.5 ${wishlisted ? "fill-[#E11D48] text-[#E11D48]" : ""} ${
              heartBurstTick > 0 && wishlisted ? "sf-heart-pop" : ""
            }`}
            aria-hidden="true"
          />
          {wishlisted ? <WishlistCrystalBurst tick={heartBurstTick} /> : null}
        </button>
      </div>

      <div className="relative z-10 flex flex-1 flex-col px-1 pb-0.5 pt-2">
        <Link
          href={`/products/${encodeURIComponent(product.slug)}`}
          prefetch={false}
          title={product.product_name}
          className="line-clamp-2 min-h-[2.3rem] text-[13px] font-semibold leading-[1.35] text-[#14261C] transition hover:text-[#15803D] focus-visible:outline-none focus-visible:underline"
        >
          {product.product_name}
        </Link>

        <div className="mt-1.5 flex flex-wrap items-baseline gap-x-1.5 gap-y-0.5">
          {product.price_is_from ? <span className="text-[11px] font-medium text-[#5D7367]">Từ</span> : null}
          <span
            className={`whitespace-nowrap text-[15.5px] font-extrabold leading-none tracking-tight tabular-nums ${
              hasRealPromo ? "text-[#DC2626]" : "text-[#0E2419]"
            }`}
          >
            {formatVnd(product.selling_price_vnd)}
          </span>
          {hasRealPromo && product.original_price_vnd ? (
            <span className="whitespace-nowrap text-[11px] text-[#8BA396] line-through tabular-nums">
              {formatVnd(product.original_price_vnd)}
            </span>
          ) : null}
          {priceUnitLabel ? (
            <span className="truncate text-[10.5px] font-medium text-[#5D7367]">/ {priceUnitLabel}</span>
          ) : null}
        </div>
        {unitPriceDisplay ? (
          <p
            data-testid="card-unit-price"
            className="mt-0.5 truncate text-[10.5px] font-medium text-[#5D7367] tabular-nums"
          >
            {unitPriceDisplay.labelVi}
          </p>
        ) : null}

        <div className="mt-1 flex min-h-[16px] items-center gap-1.5">
          {hasVerifiedRating ? (
            <span className="inline-flex shrink-0 items-center gap-0.5 text-[11px] font-semibold text-[#0E2419]">
              <Star className="h-3 w-3 fill-[#F59E0B] text-[#F59E0B]" aria-hidden="true" />
              <span className="tabular-nums">{product.avg_rating?.toFixed(1)}</span>
            </span>
          ) : null}
          {stockLine}
        </div>

        <div className="mt-auto pt-2">
          {product.has_variants ? (
            <Link
              href={`/products/${encodeURIComponent(product.slug)}`}
              prefetch={false}
              className="inline-flex min-h-[36px] w-full items-center justify-center rounded-xl border border-[#15803D] bg-[#EAF6EE] text-[12px] font-semibold text-[#0E6B38] transition hover:bg-[#15803D] hover:text-white active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
            >
              Chọn quy cách
            </Link>
          ) : canPurchase ? (
            <div
              className={
                showBuyNow
                  ? "flex items-center gap-1.5 @[232px]:grid @[232px]:grid-cols-2"
                  : "grid grid-cols-1"
              }
            >
              {showBuyNow ? (
                <button
                  type="button"
                  disabled={buyNowBusy}
                  data-testid="card-buy-now"
                  aria-label={`Mua ngay ${product.product_name}`}
                  onClick={handleBuyNow}
                  className={` min-h-[36px] flex-1 items-center justify-center gap-1 whitespace-nowrap rounded-xl bg-[#15803D] px-2 text-[12px] font-bold text-white shadow-2xs transition hover:bg-[#126B32] active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-1 disabled:opacity-60 @[232px]:order-2 @[232px]:inline-flex @[232px]:w-full ${
                    inCartQty >= 1 ? "hidden" : "inline-flex"
                  }`}
                >
                  {buyNowBusy ? (
                    <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" aria-hidden="true" />
                  ) : (
                    <Zap className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  )}
                  <span>{buyNowBusy ? "Đang mở…" : "Mua ngay"}</span>
                </button>
              ) : null}
              <div
                className={
                  showBuyNow
                    ? inCartQty >= 1
                      ? "w-full @[232px]:order-1"
                      : "shrink-0 @[232px]:order-1 @[232px]:w-full"
                    : "w-full"
                }
              >
                {inCartQty >= 1 ? (
                  renderQuickStepper()
                ) : (
                  <button
                    type="button"
                    disabled={busy}
                    data-testid="card-add-to-cart"
                    title={`Thêm ${product.product_name} vào giỏ hàng`}
                    aria-label={`Thêm ${product.product_name} vào giỏ hàng`}
                    onClick={handleAdd}
                    className={`relative inline-flex min-h-[36px] items-center justify-center gap-1 whitespace-nowrap rounded-xl border border-[#86EFAC] bg-[#EAF6EE] text-[12px] font-semibold text-[#0E6B38] transition-all duration-200 hover:border-[#15803D] hover:bg-[#DCFCE7] active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-1 disabled:opacity-60 ${
                      showBuyNow ? "w-9 px-0 @[232px]:w-full @[232px]:px-2" : "w-full px-2"
                    }`}
                  >
                    {busy ? (
                      <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" aria-hidden="true" />
                    ) : (
                      <span className="relative inline-flex items-center justify-center">
                        <ShoppingCart className="h-4 w-4 shrink-0 @[232px]:h-3.5 @[232px]:w-3.5" aria-hidden="true" />
                        {showBuyNow ? (
                          <Plus
                            className="absolute -right-1.5 -top-1.5 h-2.5 w-2.5 rounded-full bg-[#15803D] p-[1px] text-white @[232px]:hidden"
                            aria-hidden="true"
                          />
                        ) : null}
                      </span>
                    )}
                    <span className={showBuyNow ? "sr-only @[232px]:not-sr-only" : ""}>
                      Thêm vào giỏ
                    </span>
                  </button>
                )}
              </div>
            </div>
          ) : (
            <BackInStockButton
              sku={product.sku}
              productName={product.product_name}
              locationId={selectedLocationId || null}
              variant="compact"
            />
          )}
        </div>
      </div>
    </article>
  );
});
