"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Check,
  CheckCircle2,
  Layers,
  Loader2,
  Minus,
  Package,
  Plus,
  ShoppingBag,
  ShoppingCart,
  Sparkles,
  X,
} from "lucide-react";
import {
  formatVnd,
  photoPlaceholderLabel,
  storefrontMediaUrl,
  type CartView,
  type RecommendedProductCardItem,
} from "@/lib/api";
import { buildCheckoutUrlWithItems } from "@/lib/checkout-selection";
import { snapshotFromProductCard } from "@/lib/guest-cart";
import { formatPackSpecDisplay } from "@/lib/pack-spec";
import { useCartMotion } from "./cart-motion-provider";
import { RevealGrid } from "./reveal-grid";
import { useStorefront } from "./storefront-provider";

function RecPhotoPlaceholder({ label }: { label: string }) {
  return (
    <span className="flex flex-col items-center justify-center gap-1 px-1 text-center text-[#5D7367]">
      <Package className="h-7 w-7 text-[#C7DDD0]" aria-hidden="true" />
      <span className="text-[10px] font-medium leading-tight">{label}</span>
    </span>
  );
}

function RecommendedItemCard({
  item,
  showReasonPill,
  onAdded,
}: {
  item: RecommendedProductCardItem;
  showReasonPill: boolean;
  onAdded?: (payload: { sku: string; itemId?: number; cart?: CartView }) => void | Promise<void>;
}) {
  const router = useRouter();
  const { addToCart, setCartItemQuantity, cartQtyBySku, selectedLocationId } = useStorefront();
  const { triggerFlyToCart } = useCartMotion();
  const [busy, setBusy] = useState(false);
  const [qtyDir, setQtyDir] = useState<"up" | "down">("up");
  const mediaRef = useRef<HTMLDivElement | null>(null);

  const imgUrl = storefrontMediaUrl(item.primary_image_url);
  const inCartQty = !item.has_variants ? (cartQtyBySku[item.sku] ?? 0) : 0;
  const minQty = Math.max(1, item.min_order_qty || 1);
  const maxQty = Math.max(minQty, item.max_order_qty || 50);
  const stepQty = Math.max(1, item.qty_step || 1);

  const qtyAtBranch =
    selectedLocationId && typeof item.branch_sellable_qty === "number"
      ? item.branch_sellable_qty
      : item.total_sellable_qty;
  const inStockHere = qtyAtBranch > 0;
  const canPurchase = inStockHere || item.in_stock_any_branch || item.allow_preorder;
  const stockUnit = item.unit?.trim().toLowerCase() ?? "";
  const packDisplay = formatPackSpecDisplay({
    productName: item.product_name,
    packSpec: item.pack_spec,
    unit: item.unit,
  });
  const priceUnitLabel =
    (item.price_is_from ? item.price_unit_label?.toLowerCase() : null) || packDisplay.priceUnitLabel;
  const hasRealPromo =
    typeof item.promo_discount_pct === "number" &&
    item.promo_discount_pct > 0 &&
    typeof item.original_price_vnd === "number" &&
    item.original_price_vnd > item.selling_price_vnd;

  const handleQuickAdd = async (e: React.MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (busy || !canPurchase) return;
    if (item.has_variants) {
      router.push(`/products/${encodeURIComponent(item.slug)}`);
      return;
    }
    const snapshot = snapshotFromProductCard(item);
    const flight = triggerFlyToCart({
      imageUrl: imgUrl,
      sourceElement: mediaRef.current ?? e.currentTarget,
      fallbackText: item.product_name,
      deltaCount: minQty,
    });
    setQtyDir("up");
    setBusy(true);
    const res = await addToCart(item.sku, minQty, null, { snapshot });
    setBusy(false);
    if (!res.ok) {
      flight.releaseEarly();
      return;
    }
    if (onAdded) {
      await onAdded({ sku: item.sku, itemId: res.addedItemId, cart: res.cart });
    }
  };

  const handleStepIncrement = async (e: React.MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (busy || inCartQty + stepQty > maxQty) return;
    const nextQty = Math.min(maxQty, inCartQty + stepQty);
    const snapshot = snapshotFromProductCard(item);
    const flight = triggerFlyToCart({
      imageUrl: imgUrl,
      sourceElement: mediaRef.current ?? e.currentTarget,
      fallbackText: item.product_name,
      deltaCount: nextQty - inCartQty,
    });
    setQtyDir("up");
    setBusy(true);
    const res = await setCartItemQuantity(item.sku, nextQty, null, { snapshot, silentToast: true });
    setBusy(false);
    if (!res.ok) {
      flight.releaseEarly();
      return;
    }
    if (onAdded && res.cart) {
      const matched = res.cart.items.find((l) => l.product_sku === item.sku && l.variant_id === null);
      await onAdded({ sku: item.sku, itemId: matched?.item_id, cart: res.cart });
    }
  };

  const handleStepDecrement = async (e: React.MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (busy) return;
    const nextQty = inCartQty - stepQty;
    const snapshot = snapshotFromProductCard(item);
    setQtyDir("down");
    setBusy(true);
    await setCartItemQuantity(item.sku, nextQty < minQty ? 0 : nextQty, null, {
      snapshot,
      silentToast: true,
    });
    setBusy(false);
  };

  return (
    <article
      data-testid={`rec-card-${item.sku}`}
      data-sku={item.sku}
      className="sf-card-physics group relative flex flex-col rounded-2xl border border-[#E3EDE7] bg-white p-2.5 hover:-translate-y-1 hover:border-[#A7DCBA] hover:shadow-[0_14px_28px_-14px_rgba(11,83,41,0.22)] focus-within:border-[#A7DCBA]"
    >
      {showReasonPill && item.recommendation_reason_vi ? (
        <div
          title={item.recommendation_reason_vi}
          className="mb-2 flex items-center gap-1 rounded-lg border border-[#CBEAD6] bg-[#EDF9F1] px-2 py-1 text-[11px] font-semibold leading-tight text-[#0B5329]"
        >
          <Sparkles className="h-3 w-3 shrink-0 text-[#15803D]" aria-hidden="true" />
          <span className="truncate">{item.recommendation_reason_vi}</span>
        </div>
      ) : null}

      <div ref={mediaRef} className="relative">
        <Link
          href={`/products/${encodeURIComponent(item.slug)}`}
          prefetch={false}
          aria-label={item.product_name}
          className="product-media-stage relative flex aspect-square items-center justify-center overflow-hidden rounded-xl border border-[#EDF4EF] bg-white p-2.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
        >
          {imgUrl ? (
            <img
              src={imgUrl}
              alt={item.product_name}
              width={280}
              height={280}
              loading="lazy"
              decoding="async"
              className="h-full w-full object-contain transition duration-300 group-hover:scale-[1.04]"
            />
          ) : (
            <RecPhotoPlaceholder label={photoPlaceholderLabel(item.photo_status)} />
          )}
        </Link>

        {hasRealPromo ? (
          <span className="pointer-events-none absolute left-1.5 top-1.5 inline-flex items-center rounded-md bg-[#DC2626] px-1.5 py-0.5 text-[10.5px] font-extrabold text-white shadow-xs tabular-nums">
            -{item.promo_discount_pct}%
          </span>
        ) : null}
      </div>

      <div className="flex flex-1 flex-col px-0.5 pb-0.5 pt-2">
        <Link
          href={`/products/${encodeURIComponent(item.slug)}`}
          prefetch={false}
          title={item.product_name}
          className="line-clamp-2 min-h-[2.3rem] text-[13px] font-semibold leading-[1.35] text-[#14261C] transition hover:text-[#15803D] focus-visible:outline-none focus-visible:underline"
        >
          {item.product_name}
        </Link>

        <div className="mt-1.5 flex flex-wrap items-baseline gap-x-1.5 gap-y-0.5">
          {item.price_is_from ? <span className="text-[11px] font-medium text-[#5D7367]">Từ</span> : null}
          <span
            className={`whitespace-nowrap text-[15px] font-extrabold leading-none tracking-tight tabular-nums ${
              hasRealPromo ? "text-[#DC2626]" : "text-[#0E2419]"
            }`}
          >
            {formatVnd(item.selling_price_vnd)}
          </span>
          {hasRealPromo && item.original_price_vnd ? (
            <span className="whitespace-nowrap text-[11px] text-[#8BA396] line-through tabular-nums">
              {formatVnd(item.original_price_vnd)}
            </span>
          ) : null}
          {priceUnitLabel ? (
            <span className="truncate text-[10.5px] font-medium text-[#5D7367]">/ {priceUnitLabel}</span>
          ) : null}
        </div>

        <div className="mt-1 flex min-h-[16px] items-center gap-1 text-[11px] font-medium text-[#15803D]">
          <span
            aria-hidden="true"
            className={`h-1.5 w-1.5 shrink-0 rounded-full ${inStockHere ? "bg-[#22C55E]" : "bg-[#3B82F6]"}`}
          />
          <span className="truncate tabular-nums">
            {inStockHere ? `Còn ${qtyAtBranch} ${stockUnit}`.trim() : "Còn hàng tại cơ sở khác"}
          </span>
        </div>

        <div className="mt-auto pt-2.5">
          {item.has_variants ? (
            <Link
              href={`/products/${encodeURIComponent(item.slug)}`}
              prefetch={false}
              className="inline-flex min-h-[36px] w-full items-center justify-center rounded-xl border border-[#15803D] bg-[#EAF6EE] text-xs font-semibold text-[#0E6B38] transition hover:bg-[#15803D] hover:text-white active:scale-[0.96]"
            >
              Chọn quy cách
            </Link>
          ) : inCartQty >= 1 ? (
            <div
              data-testid={`rec-stepper-${item.sku}`}
              className="inline-flex min-h-[36px] w-full items-center justify-between overflow-hidden rounded-xl border border-[#15803D] bg-[#EAF6EE] text-[#0B5329] transition-all duration-200"
            >
              <button
                type="button"
                disabled={busy}
                aria-label={`Giảm số lượng ${item.product_name}`}
                onClick={handleStepDecrement}
                className="flex h-9 w-9 shrink-0 items-center justify-center rounded-l-xl text-[#0B5329] transition-transform hover:bg-[#DCFCE7] active:scale-[0.96] disabled:opacity-45"
              >
                <Minus className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
              <span className="min-w-[24px] overflow-hidden text-center text-xs font-extrabold tabular-nums text-[#0B5329]">
                <span
                  key={`${item.sku}-${inCartQty}`}
                  className={qtyDir === "up" ? "sf-qty-tick-up" : "sf-qty-tick-down"}
                >
                  {inCartQty}
                </span>
              </span>
              <button
                type="button"
                disabled={busy || inCartQty + stepQty > maxQty}
                aria-label={`Tăng số lượng ${item.product_name}`}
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
          ) : (
            <button
              type="button"
              disabled={busy || !canPurchase}
              data-testid={`rec-quick-add-${item.sku}`}
              onClick={handleQuickAdd}
              className={`inline-flex min-h-[36px] w-full items-center justify-center gap-1.5 rounded-xl border px-2.5 text-xs font-bold transition-all duration-200 active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] disabled:opacity-50 ${
                showReasonPill
                  ? "border-[#15803D] bg-[#EAF6EE] text-[#0E6B38] hover:bg-[#15803D] hover:text-white"
                  : "border-[#C7DDD0] bg-[#F7FAF8] text-[#0E2419] hover:border-[#15803D] hover:bg-[#EAF6EE] hover:text-[#0E6B38]"
              }`}
            >
              {busy ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>{showReasonPill ? "Thêm kèm" : "Thêm vào giỏ"}</span>
            </button>
          )}
        </div>
      </div>
    </article>
  );
}

export function RecommendationShelf({
  mode,
  title,
  subtitle,
  items,
  loading = false,
  actionHref,
  actionLabel,
  testId,
  onItemAdded,
}: {
  mode: "complementary" | "similar" | "cart";
  title: string;
  subtitle?: string;
  items: RecommendedProductCardItem[];
  loading?: boolean;
  actionHref?: string;
  actionLabel?: string;
  testId?: string;
  onItemAdded?: (payload: { sku: string; itemId?: number; cart?: CartView }) => void | Promise<void>;
}) {
  if (!loading && items.length === 0) {
    return null;
  }

  const isComplementary = mode === "complementary" || mode === "cart";

  return (
    <section
      data-testid={testId}
      aria-label={title}
      className={`rounded-2xl border p-4 sm:p-5 ${
        isComplementary
          ? "border-[#C7E7D2] bg-gradient-to-b from-[#F4FBF6] to-white"
          : "border-[#E3EDE7] bg-white"
      }`}
    >
      <div className="flex flex-wrap items-start justify-between gap-2 pb-3.5">
        <div className="space-y-0.5">
          <div className="flex items-center gap-2">
            <span
              className={`inline-flex h-7 w-7 items-center justify-center rounded-lg ${
                isComplementary ? "bg-[#15803D] text-white" : "bg-[#E9F7EE] text-[#15803D]"
              }`}
            >
              {isComplementary ? (
                <Sparkles className="h-4 w-4" aria-hidden="true" />
              ) : (
                <Layers className="h-4 w-4" aria-hidden="true" />
              )}
            </span>
            <h2 className="text-base font-extrabold tracking-tight text-[#0E2419] sm:text-lg">{title}</h2>
          </div>
          {subtitle ? <p className="pl-9 text-xs text-[#4D6357]">{subtitle}</p> : null}
        </div>
        {actionHref && actionLabel ? (
          <Link
            href={actionHref}
            className="text-xs font-bold text-[#15803D] hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
          >
            {actionLabel}
          </Link>
        ) : null}
      </div>

      {loading ? (
        <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4 sm:gap-3">
          {Array.from({ length: 4 }).map((_, i) => (
            <div key={i} className="space-y-2.5 rounded-2xl border border-[#E3EDE7] bg-white p-2.5">
              <div className="h-5 w-4/5 animate-pulse rounded-md bg-[#E9F7EE]" />
              <div className="aspect-square animate-pulse rounded-xl bg-[#EEF5F0]" />
              <div className="h-4 w-full animate-pulse rounded bg-[#E3EDE7]" />
              <div className="h-5 w-1/2 animate-pulse rounded bg-[#DCECE2]" />
              <div className="h-9 w-full animate-pulse rounded-xl bg-[#EEF5F0]" />
            </div>
          ))}
        </div>
      ) : (
        <RevealGrid className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4 sm:gap-3">
          {items.map((item) => (
            <RecommendedItemCard
              key={item.product_id}
              item={item}
              showReasonPill={isComplementary}
              onAdded={onItemAdded}
            />
          ))}
        </RevealGrid>
      )}
    </section>
  );
}

export function PostAddCrossSellBanner({
  anchorProductName,
  mainItemId,
  items,
  selectedLocationId,
  onCompanionAdded,
  onClose,
}: {
  anchorProductName: string;
  mainItemId?: number | null;
  items: RecommendedProductCardItem[];
  selectedLocationId?: string | null;
  onCompanionAdded?: (payload: { sku: string; itemId?: number }) => void;
  onClose: () => void;
}) {
  const router = useRouter();
  const { addToCart, customer } = useStorefront();
  const { triggerFlyToCart } = useCartMotion();
  const [busySku, setBusySku] = useState<string | null>(null);
  const [addedSkus, setAddedSkus] = useState<Record<string, boolean>>({});
  const [addedCompanionIds, setAddedCompanionIds] = useState<number[]>([]);

  const topThree = items.slice(0, 3);
  if (topThree.length === 0) return null;

  const handleAddCompanion = async (
    item: RecommendedProductCardItem,
    triggerEl: HTMLElement | null,
  ) => {
    if (busySku) return;
    if (item.has_variants) {
      router.push(`/products/${encodeURIComponent(item.slug)}`);
      return;
    }
    const minQ = Math.max(1, item.min_order_qty || 1);
    const flight = triggerFlyToCart({
      imageUrl: storefrontMediaUrl(item.primary_image_url),
      sourceElement: triggerEl,
      fallbackText: item.product_name,
      deltaCount: minQ,
    });
    setBusySku(item.sku);
    const res = await addToCart(item.sku, minQ, null, {
      snapshot: snapshotFromProductCard(item),
    });
    setBusySku(null);
    if (!res.ok) {
      flight.releaseEarly();
      return;
    }
    setAddedSkus((prev) => ({ ...prev, [item.sku]: true }));
    if (typeof res.addedItemId === "number") {
      setAddedCompanionIds((prev) =>
        prev.includes(res.addedItemId!) ? prev : [...prev, res.addedItemId!],
      );
    }
    onCompanionAdded?.({ sku: item.sku, itemId: res.addedItemId });
  };

  const bundleIds = [
    ...(typeof mainItemId === "number" && mainItemId > 0 ? [mainItemId] : []),
    ...addedCompanionIds,
  ];
  const checkoutHref = !customer
    ? `/login?next=${encodeURIComponent("/checkout")}`
    : bundleIds.length > 0
      ? buildCheckoutUrlWithItems(bundleIds, selectedLocationId)
      : "/checkout";
  const totalSelectedCount = Math.max(1, bundleIds.length);

  return (
    <div
      data-testid="pdp-post-add-cross-sell"
      className="rounded-2xl border border-[#86EFAC] bg-[#F0FDF4] p-4 shadow-xs"
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex items-start gap-2">
          <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
          <div className="text-xs">
            <p className="font-bold text-[#0B5329]">
              Đã thêm &ldquo;{anchorProductName}&rdquo; vào giỏ hàng
            </p>
            <p className="mt-0.5 text-[#3E5649]">
              Mua kèm để dùng trọn bộ ngay trong đơn này:
            </p>
          </div>
        </div>
        <button
          type="button"
          aria-label="Đóng gợi ý mua kèm"
          onClick={onClose}
          className="rounded-lg p-1 text-[#5D7367] hover:bg-white hover:text-[#0E2419]"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      <div className="mt-3 space-y-2">
        {topThree.map((item) => {
          const thumb = storefrontMediaUrl(item.primary_image_url);
          const isAdded = Boolean(addedSkus[item.sku]);
          const isBusy = busySku === item.sku;
          return (
            <div
              key={item.product_id}
              data-sku={item.sku}
              className="flex items-center gap-2.5 rounded-xl border border-[#D4EEDB] bg-white p-2"
            >
              <Link
                href={`/products/${encodeURIComponent(item.slug)}`}
                prefetch={false}
                className="product-media-stage flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-[#EDF4EF] bg-white p-1"
              >
                {thumb ? (
                  <img
                    src={thumb}
                    alt={item.product_name}
                    width={48}
                    height={48}
                    className="h-full w-full object-contain"
                  />
                ) : (
                  <Package className="h-5 w-5 text-[#C7DDD0]" aria-hidden="true" />
                )}
              </Link>
              <div className="min-w-0 flex-1">
                <Link
                  href={`/products/${encodeURIComponent(item.slug)}`}
                  prefetch={false}
                  className="line-clamp-1 text-xs font-semibold text-[#0E2419] hover:text-[#15803D]"
                >
                  {item.product_name}
                </Link>
                <p className="truncate text-[11px] text-[#15803D]">{item.recommendation_reason_vi}</p>
                <p className="text-xs font-extrabold tabular-nums text-[#0B5329]">
                  {formatVnd(item.selling_price_vnd)}
                </p>
              </div>
              <button
                type="button"
                disabled={isBusy || isAdded}
                onClick={(e) => void handleAddCompanion(item, e.currentTarget)}
                className={`inline-flex h-8 shrink-0 items-center gap-1 rounded-lg px-2.5 text-xs font-bold transition active:scale-[0.96] ${
                  isAdded
                    ? "bg-[#15803D] text-white"
                    : "border border-[#15803D] bg-[#EAF6EE] text-[#0E6B38] hover:bg-[#15803D] hover:text-white"
                }`}
              >
                {isBusy ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                ) : isAdded ? (
                  <Check className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <ShoppingCart className="h-3.5 w-3.5" aria-hidden="true" />
                )}
                <span>{isAdded ? "Đã thêm" : "Thêm"}</span>
              </button>
            </div>
          );
        })}
      </div>

      <div className="mt-3 flex flex-wrap items-center justify-end gap-2">
        <Link
          href="/cart"
          className="inline-flex min-h-[34px] items-center gap-1.5 rounded-full border border-[#15803D] bg-white px-4 text-xs font-bold text-[#15803D] hover:bg-[#E9F7EE]"
        >
          <ShoppingBag className="h-3.5 w-3.5" aria-hidden="true" />
          Xem giỏ hàng
        </Link>
        <Link
          href={checkoutHref}
          data-testid="pdp-post-add-checkout-bundle"
          className="inline-flex min-h-[34px] items-center gap-1.5 rounded-full bg-[#15803D] px-4 text-xs font-bold text-white hover:bg-[#126B32]"
        >
          <ShoppingCart className="h-3.5 w-3.5" aria-hidden="true" />
          {addedCompanionIds.length > 0
            ? `Thanh toán kèm (${totalSelectedCount} món)`
            : "Đi tới thanh toán"}
        </Link>
      </div>
    </div>
  );
}
