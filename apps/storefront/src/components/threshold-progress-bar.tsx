"use client";

import { useEffect, useRef, useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Loader2,
  Package,
  Plus,
  Sparkles,
} from "lucide-react";
import {
  formatVnd,
  sfFetch,
  storefrontMediaUrl,
  type CartRecommendationsResponse,
  type PublicVoucherWalletResponse,
  type RecommendedProductCardItem,
} from "@/lib/api";
import { snapshotFromProductCard } from "@/lib/guest-cart";
import { useCartMotion } from "./cart-motion-provider";
import { useCelebration } from "./celebration-fireworks-provider";
import { SparkleBurst } from "./sparkle-burst";
import { useStorefront } from "./storefront-provider";

interface ThresholdProgressBarProps {
  subtotalVnd: number;
  cartSkus: string[];
  locationId?: string | null;
  compact?: boolean;
  onApplyVoucherCode?: (code: string) => void;
  onTopUpItemAdded?: () => void;
  testId?: string;
}

export function ThresholdProgressBar({
  subtotalVnd,
  cartSkus,
  locationId = null,
  compact = false,
  onApplyVoucherCode,
  onTopUpItemAdded,
  testId = "sf-threshold-progress",
}: ThresholdProgressBarProps) {
  const { addToCart, selectedStore, voucherRefreshTick } = useStorefront();
  const { triggerFlyToCart } = useCartMotion();
  const { fireConfettiBurst } = useCelebration();
  const [wallet, setWallet] = useState<PublicVoucherWalletResponse | null>(null);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [topUpItems, setTopUpItems] = useState<RecommendedProductCardItem[]>([]);
  const [topUpLoading, setTopUpLoading] = useState(false);
  const [addingSku, setAddingSku] = useState<string | null>(null);
  const [unlockBurstTick, setUnlockBurstTick] = useState(0);
  const prevUnlockedRef = useRef<boolean | null>(null);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const thumbRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const skusKey = cartSkus.slice(0, 20).sort().join(",");

  useEffect(() => {
    let active = true;
    const ctrl = new AbortController();
    const qs = new URLSearchParams({ subtotal_vnd: String(Math.max(0, Math.round(subtotalVnd))) });
    if (locationId) qs.set("location_id", locationId);

    sfFetch<PublicVoucherWalletResponse>(`vouchers?${qs.toString()}`, { signal: ctrl.signal })
      .then((res) => {
        if (active && !ctrl.signal.aborted) setWallet(res);
      })
      .catch(() => {
        if (active && !ctrl.signal.aborted) setWallet(null);
      });

    return () => {
      active = false;
      ctrl.abort();
    };
  }, [subtotalVnd, locationId, voucherRefreshTick]);

  // Determine the active goal:
  // 1) Nearest unlockable voucher (`next_threshold_voucher`)
  // 2) Or highest unlocked eligible voucher (celebration state 100%)
  // 3) Fallback: store's real configured `free_shipping_threshold_vnd` (never hardcoded!)
  const nextVoucher = wallet?.next_threshold_voucher ?? null;
  const bestUnlocked =
    wallet?.vouchers.find((v) => v.is_eligible && v.estimated_discount_vnd > 0) ?? null;
  const freeShipGoal =
    !nextVoucher && !bestUnlocked && selectedStore?.free_shipping_threshold_vnd
      ? selectedStore.free_shipping_threshold_vnd
      : null;

  let goalAmount = 0;
  let amountNeeded = 0;
  let unlocked = false;
  let labelReached = "";
  let labelMissing = "";
  let unlockedCode: string | null = null;

  if (nextVoucher) {
    goalAmount = Math.max(1, nextVoucher.min_order_subtotal_vnd);
    amountNeeded = Math.max(0, nextVoucher.amount_needed_vnd);
    unlocked = amountNeeded <= 0;
    labelMissing = `Thêm ${formatVnd(amountNeeded)} nữa để nhận ưu đãi ${nextVoucher.title}`;
    labelReached = `Tuyệt vời! Đơn của bạn đã đủ điều kiện dùng ${nextVoucher.title}`;
  } else if (bestUnlocked) {
    goalAmount = Math.max(1, bestUnlocked.min_order_subtotal_vnd || subtotalVnd || 1);
    amountNeeded = 0;
    unlocked = true;
    unlockedCode = bestUnlocked.coupon_code;
    labelReached = `Tuyệt vời! Đơn của bạn đã đủ điều kiện giảm ${formatVnd(bestUnlocked.estimated_discount_vnd)}`;
  } else if (freeShipGoal && freeShipGoal > 0) {
    goalAmount = freeShipGoal;
    amountNeeded = Math.max(0, freeShipGoal - subtotalVnd);
    unlocked = amountNeeded <= 0;
    labelMissing = `Thêm ${formatVnd(amountNeeded)} nữa để đạt mốc miễn phí giao hàng`;
    labelReached = "Tuyệt vời! Đơn của bạn đã đạt mốc ưu đãi miễn phí giao hàng";
  }

  // Trigger celebratory SparkleBurst + 3D Foil Confetti the exact moment subtotal crosses from locked -> unlocked!
  useEffect(() => {
    if (goalAmount <= 0 || subtotalVnd <= 0) return;
    if (prevUnlockedRef.current === false && unlocked) {
      fireConfettiBurst(containerRef.current);
      const rafId = window.requestAnimationFrame(() => {
        setUnlockBurstTick((t) => t + 1);
      });
      prevUnlockedRef.current = unlocked;
      return () => window.cancelAnimationFrame(rafId);
    }
    prevUnlockedRef.current = unlocked;
  }, [unlocked, goalAmount, subtotalVnd, fireConfettiBurst]);

  useEffect(() => {
    if (!drawerOpen || unlocked || amountNeeded <= 0 || !skusKey) return;
    let active = true;
    const ctrl = new AbortController();
    const t = window.setTimeout(() => {
      setTopUpLoading(true);
      sfFetch<CartRecommendationsResponse>("recommendations/cart", {
        method: "POST",
        signal: ctrl.signal,
        body: JSON.stringify({
          product_skus: skusKey.split(",").filter(Boolean),
          location_id: locationId || null,
          limit: 4,
          max_price_vnd: Math.max(10000, amountNeeded),
        }),
      })
        .then((res) => {
          if (active && !ctrl.signal.aborted) setTopUpItems(res.items.slice(0, 4));
        })
        .catch(() => {
          if (active && !ctrl.signal.aborted) setTopUpItems([]);
        })
        .finally(() => {
          if (active && !ctrl.signal.aborted) setTopUpLoading(false);
        });
    }, 0);

    return () => {
      active = false;
      window.clearTimeout(t);
      ctrl.abort();
    };
  }, [drawerOpen, unlocked, amountNeeded, skusKey, locationId]);

  if (goalAmount <= 0 || subtotalVnd <= 0) return null;

  const ratio = unlocked ? 1 : Math.min(1, Math.max(0.06, subtotalVnd / goalAmount));

  const handleAddTopUp = async (item: RecommendedProductCardItem, btnEl: HTMLButtonElement) => {
    if (addingSku) return;
    const imgUrl = storefrontMediaUrl(item.primary_image_url);
    const snap = snapshotFromProductCard(item);
    const qty = Math.max(1, item.min_order_qty || 1);
    const flight = triggerFlyToCart({
      imageUrl: imgUrl,
      sourceElement: thumbRefs.current[item.sku] ?? btnEl,
      fallbackText: item.product_name,
      deltaCount: qty,
    });
    setAddingSku(item.sku);
    const res = await addToCart(item.sku, qty, null, { snapshot: snap });
    setAddingSku(null);
    if (!res.ok) {
      flight.releaseEarly();
      return;
    }
    onTopUpItemAdded?.();
  };

  return (
    <div
      ref={containerRef}
      data-testid={testId}
      data-threshold-unlocked={unlocked ? "true" : "false"}
      className={`relative rounded-2xl border transition-all duration-300 ${
        unlocked
          ? "border-[#86EFAC] bg-gradient-to-r from-[#ECFDF5] via-[#F0FDF4] to-[#FFFBEB]/85 shadow-[0_8px_22px_-12px_rgba(16,185,129,0.45)] ring-1 ring-[#FDE68A]/70 dark:border-[#34D399]/50 dark:from-[#0F271B] dark:via-[#122D20] dark:to-[#241D0C] dark:ring-[#F59E0B]/30"
          : "border-[#CBEAD6] bg-[#F5FBF7] dark:border-[#243B2E] dark:bg-[#121F18]"
      } ${compact ? "p-3" : "p-3.5"}`}
    >
      <div className="flex items-start justify-between gap-2 text-xs">
        <div className="flex min-w-0 items-start gap-2">
          <span className="relative mt-0.5 shrink-0">
            <SparkleBurst triggerKey={unlockBurstTick} />
            {unlocked ? (
              <CheckCircle2
                className="sf-voucher-stamp h-4 w-4 text-[#15803D] dark:text-[#4ADE80]"
                aria-hidden="true"
              />
            ) : (
              <Sparkles className="h-4 w-4 text-[#15803D] dark:text-[#4ADE80]" aria-hidden="true" />
            )}
          </span>
          <p className="font-semibold leading-snug text-[#0B5329] dark:text-[#ECFDF5]">
            {unlocked ? labelReached : labelMissing}
          </p>
        </div>

        {!unlocked && cartSkus.length > 0 ? (
          <button
            type="button"
            data-testid="sf-threshold-topup-toggle"
            onClick={() => setDrawerOpen((v) => !v)}
            className="inline-flex shrink-0 items-center gap-1 rounded-full border border-[#15803D] bg-white px-2.5 py-1 text-[11px] font-bold text-[#15803D] transition hover:bg-[#15803D] hover:text-white active:scale-[0.96]"
          >
            <span>+ Chọn món bù đơn</span>
            {drawerOpen ? (
              <ChevronUp className="h-3 w-3" aria-hidden="true" />
            ) : (
              <ChevronDown className="h-3 w-3" aria-hidden="true" />
            )}
          </button>
        ) : unlocked && unlockedCode && onApplyVoucherCode ? (
          <button
            type="button"
            onClick={() => onApplyVoucherCode(unlockedCode)}
            className="sf-btn-sheen inline-flex shrink-0 items-center rounded-full bg-gradient-to-r from-[#15803D] via-[#16A34A] to-[#D97706] px-3 py-1 text-[11px] font-extrabold text-white shadow-xs transition hover:brightness-105 active:scale-[0.96]"
          >
            Dùng {unlockedCode}
          </button>
        ) : null}
      </div>

      {/* Liquid Gold-Emerald Threshold Stream — GPU transform: scaleX(ratio) only */}
      <div
        role="progressbar"
        aria-valuenow={Math.round(ratio * 100)}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-label="Tiến độ đạt mốc ưu đãi"
        className="relative mt-2.5 h-2.5 w-full overflow-hidden rounded-full bg-[#E1F3E8] shadow-inner dark:bg-[#1B2F24]"
      >
        <div
          style={{
            transform: `scaleX(${ratio.toFixed(4)})`,
            transformOrigin: "left center",
            transition: "transform 450ms cubic-bezier(0.22, 1, 0.36, 1)",
          }}
          className={`relative h-full w-full overflow-hidden rounded-full ${
            unlocked
              ? "bg-gradient-to-r from-[#0F766E] via-[#16A34A] to-[#F59E0B] shadow-[0_0_12px_rgba(245,158,11,0.45)]"
              : "bg-gradient-to-r from-[#0F766E] via-[#16A34A] to-[#EAB308]"
          }`}
        >
          {/* Flowing liquid gold-emerald wave sheen */}
          <span
            aria-hidden="true"
            className="sf-liquid-stream pointer-events-none absolute inset-y-0 left-0 w-[200%]"
          />
          {/* Soft micro-bubble highlights inside the liquid stream */}
          <span
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 opacity-55"
            style={{
              backgroundImage:
                "radial-gradient(circle at 18% 50%, rgba(255,255,255,0.8) 1px, transparent 1.5px), radial-gradient(circle at 52% 45%, rgba(254,240,138,0.9) 1.2px, transparent 1.8px), radial-gradient(circle at 84% 55%, rgba(255,255,255,0.85) 1px, transparent 1.6px)",
              backgroundSize: "56px 100%",
            }}
          />
        </div>
      </div>

      {/* Expandable 4-item Smart Top-Up Recommender Shelf */}
      {drawerOpen && !unlocked ? (
        <div
          data-testid="sf-threshold-topup-rail"
          className="mt-3 border-t border-[#D6EAD9] pt-2.5"
        >
          {topUpLoading ? (
            <div className="flex items-center gap-2 py-2 text-xs text-[#3E5649]">
              <Loader2 className="h-3.5 w-3.5 animate-spin text-[#15803D]" aria-hidden="true" />
              Đang chọn món bổ trợ vừa tầm {formatVnd(amountNeeded)}…
            </div>
          ) : topUpItems.length === 0 ? (
            <p className="py-1 text-[11px] text-[#5D7367]">
              Chưa có gợi ý bù đơn phù hợp lúc này.
            </p>
          ) : (
            <div className="no-scrollbar flex gap-2 overflow-x-auto pb-1">
              {topUpItems.map((it) => {
                const img = storefrontMediaUrl(it.primary_image_url);
                const busy = addingSku === it.sku;
                return (
                  <div
                    key={it.product_id}
                    data-testid={`topup-item-${it.sku}`}
                    className="flex w-[168px] shrink-0 flex-col justify-between rounded-xl border border-[#DCECE2] bg-white p-2"
                  >
                    <div className="flex items-center gap-2">
                      <div
                        ref={(el) => {
                          thumbRefs.current[it.sku] = el;
                        }}
                        className="product-media-stage flex h-11 w-11 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-[#EDF4EF] bg-white p-1"
                      >
                        {img ? (
                          <img
                            src={img}
                            alt={it.product_name}
                            width={44}
                            height={44}
                            className="h-full w-full object-contain"
                          />
                        ) : (
                          <Package className="h-4 w-4 text-[#C7DDD0]" aria-hidden="true" />
                        )}
                      </div>
                      <div className="min-w-0 flex-1">
                        <p className="line-clamp-2 text-[11px] font-bold leading-tight text-[#0E2419]">
                          {it.product_name}
                        </p>
                        <p className="mt-0.5 text-[11px] font-extrabold text-[#15803D] tabular-nums">
                          {formatVnd(it.selling_price_vnd)}
                        </p>
                      </div>
                    </div>
                    <button
                      type="button"
                      disabled={Boolean(addingSku) || it.has_variants}
                      onClick={(e) => void handleAddTopUp(it, e.currentTarget)}
                      className="mt-2 inline-flex h-7 w-full items-center justify-center gap-1 rounded-lg bg-[#EAF6EE] text-[11px] font-bold text-[#0B5329] transition hover:bg-[#15803D] hover:text-white active:scale-[0.96] disabled:opacity-50"
                    >
                      {busy ? (
                        <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                      ) : (
                        <Plus className="h-3 w-3" aria-hidden="true" />
                      )}
                      <span>+ Thêm</span>
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
}
