"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { CalendarClock, Loader2, Package, Plus, ShieldCheck } from "lucide-react";
import {
  formatVnd,
  photoPlaceholderLabel,
  sfFetch,
  storefrontMediaUrl,
  type PublicExpiryDealItem,
  type PublicExpiryDealsResponse,
} from "@/lib/api";
import { snapshotFromProductCard } from "@/lib/guest-cart";
import { useCartMotion } from "./cart-motion-provider";
import { RevealGrid } from "./reveal-grid";
import { useStorefront } from "./storefront-provider";

export function ExpiryDealsShelf({
  limit = 10,
  testId = "expiry-deals-shelf",
}: {
  limit?: number;
  testId?: string;
}) {
  const {
    selectedLocationId,
    selectedStore,
    locationReady,
    addToCart,
    catalogLiveTick,
    voucherRefreshTick,
  } = useStorefront();
  const { triggerFlyToCart } = useCartMotion();
  const [deals, setDeals] = useState<PublicExpiryDealItem[]>([]);
  const [branchLabel, setBranchLabel] = useState<string | null>(null);
  const [addingOfferId, setAddingOfferId] = useState<string | null>(null);

  useEffect(() => {
    if (!locationReady) return;
    let active = true;
    const ctrl = new AbortController();
    const qs = new URLSearchParams({ limit: String(limit) });
    if (selectedLocationId) qs.set("location_id", selectedLocationId);
    sfFetch<PublicExpiryDealsResponse>(`expiry-deals?${qs.toString()}`, { signal: ctrl.signal })
      .then((res) => {
        if (!active) return;
        setDeals(res.items ?? []);
        setBranchLabel(res.location_name ?? selectedStore?.location_name ?? null);
      })
      .catch(() => {
        if (!active) return;
        setDeals((prev) => (prev.length > 0 ? prev : []));
      });
    return () => {
      active = false;
      ctrl.abort();
    };
  }, [
    locationReady,
    selectedLocationId,
    selectedStore?.location_name,
    limit,
    catalogLiveTick,
    voucherRefreshTick,
  ]);

  if (deals.length === 0) return null;

  const handleQuickAdd = async (
    deal: PublicExpiryDealItem,
    btnEl: HTMLButtonElement,
  ) => {
    if (addingOfferId) return;
    const card = deal.card;
    const imgUrl = storefrontMediaUrl(card.primary_image_url);
    const minQty = Math.max(1, card.min_order_qty || 1);
    const flight = triggerFlyToCart({
      imageUrl: imgUrl,
      sourceElement: btnEl.closest("article")?.querySelector("img") ?? btnEl,
      fallbackText: card.product_name,
      deltaCount: minQty,
    });
    setAddingOfferId(deal.offer_id);
    const res = await addToCart(card.sku, minQty, null, {
      snapshot: snapshotFromProductCard(card),
    });
    setAddingOfferId(null);
    if (!res.ok) {
      flight.releaseEarly();
    }
  };

  return (
    <section
      data-testid={testId}
      aria-labelledby="expiry-deals-heading"
      className="relative overflow-hidden rounded-3xl border border-[#EDE0BA] bg-gradient-to-br from-[#FFFDF8] via-[#FCF7E8] to-[#F7FBF7] p-4 shadow-[0_14px_34px_-16px_rgba(14,36,25,0.14)] dark:border-[#92400E]/45 dark:from-[#1A160D] dark:via-[#1F1A0F] dark:to-[#131C16] sm:p-5"
    >
      {/* Subtle Sunlit Radial Dot-Mesh Ornament in Top-Right Corner */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -right-8 -top-8 h-48 w-64 opacity-50 dark:opacity-25"
        style={{
          backgroundImage:
            "radial-gradient(circle, rgba(217,119,6,0.38) 1.2px, transparent 1.2px)",
          backgroundSize: "14px 14px",
          maskImage: "radial-gradient(ellipse at top right, black 25%, transparent 74%)",
          WebkitMaskImage: "radial-gradient(ellipse at top right, black 25%, transparent 74%)",
        }}
      />
      <div
        aria-hidden="true"
        className="pointer-events-none absolute -left-16 -bottom-16 h-44 w-44 rounded-full bg-[#FDE68A]/35 blur-3xl dark:bg-[#F59E0B]/10"
      />

      <div className="relative z-10 space-y-3.5">
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="space-y-1">
            {/* Double-Ring Radar Certification Pill */}
            <div className="inline-flex items-center gap-2 rounded-full border border-[#EBD59E] bg-white/95 px-3 py-1 text-[11px] font-bold text-[#9A5B0C] shadow-2xs dark:border-[#F59E0B]/45 dark:bg-[#291D0B] dark:text-[#FDE68A]">
              <span className="relative flex h-2.5 w-2.5 shrink-0 items-center justify-center" aria-hidden="true">
                <span className="sf-radar-ring-1 absolute inset-0 rounded-full border border-[#C88A1E] dark:border-[#FBBF24]" />
                <span className="sf-radar-ring-2 absolute inset-0 rounded-full border border-[#E5B84F] dark:border-[#FDE68A]" />
                <span className="relative h-2 w-2 rounded-full bg-[#C88A1E] dark:bg-[#FBBF24]" />
              </span>
              <span>Hạn dùng minh bạch · Xuất lô ưu tiên</span>
            </div>
            <h2
              id="expiry-deals-heading"
              className="text-lg font-extrabold tracking-tight text-[#0E2419] dark:text-[#FEF3C7] sm:text-[21px]"
            >
              Giá tốt lô cận hạn{branchLabel ? ` tại ${branchLabel}` : ""}
            </h2>
            <p className="text-xs text-[#5C533D] dark:text-[#E5D3A3]">
              Hàng chuẩn chất lượng, còn nguyên niêm phong và hiển thị rõ ngày hết hạn trên từng sản phẩm.
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-xl border border-[#EBD59E] bg-white/95 px-3 py-1.5 text-[11.5px] font-bold text-[#0B5329] shadow-2xs dark:border-[#D97706]/45 dark:bg-[#241A0B]/90 dark:text-[#FDE68A]">
            <ShieldCheck className="h-4 w-4 text-[#15803D] dark:text-[#FBBF24]" aria-hidden="true" />
            Kiểm định hạn dùng tại chi nhánh
          </span>
        </div>

        <RevealGrid className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
          {deals.map((deal) => {
            const card = deal.card;
            const imgUrl = storefrontMediaUrl(card.primary_image_url);
            const busy = addingOfferId === deal.offer_id;
            return (
              <article
                key={deal.offer_id}
                data-testid="expiry-deal-card"
                className="sf-card-physics group flex flex-col rounded-2xl border border-[#ECE1C4] bg-white p-2.5 hover:-translate-y-1 hover:border-[#C88A1E] hover:shadow-[0_16px_30px_-12px_rgba(14,36,25,0.18)] dark:border-[#B45309]/40 dark:bg-[#141E19] dark:hover:border-[#FBBF24]"
              >
                <Link
                  href={`/products/${encodeURIComponent(card.slug)}`}
                  prefetch={false}
                  className="product-media-stage relative flex aspect-square items-center justify-center overflow-hidden rounded-xl border border-[#FEF3C7] bg-white p-2"
                >
                  {imgUrl ? (
                    <img
                      src={imgUrl}
                      alt={card.product_name}
                      loading="lazy"
                      className="h-full w-full object-contain transition-transform duration-300 group-hover:scale-105"
                    />
                  ) : (
                    <span className="flex flex-col items-center gap-1 text-center text-[#5D7367]">
                      <Package className="h-7 w-7 text-[#D9E5DD]" aria-hidden="true" />
                      <span className="text-[10px]">{photoPlaceholderLabel(card.photo_status)}</span>
                    </span>
                  )}
                  <span
                    data-preserve-light="true"
                    className="sf-badge-sheen pointer-events-none absolute left-1.5 top-1.5 inline-flex items-center gap-1 rounded-md border border-[#F59E0B]/40 bg-gradient-to-r from-[#FFFBEB] via-[#FEF3C7] to-[#FFEDD5] px-2 py-0.5 text-[10.5px] font-extrabold text-[#9A3412] tabular-nums shadow-xs"
                  >
                    Tiết kiệm -{deal.discount_pct}%
                  </span>
                </Link>

                <div className="mt-2 flex flex-1 flex-col">
                  <div className="inline-flex items-center gap-1.5 rounded-lg border border-[#FDE68A] bg-[#FFFBEB] px-2 py-1 text-[10.5px] font-bold text-[#B45309] tabular-nums dark:border-[#B45309]/45 dark:bg-[#291C09] dark:text-[#FCD34D]">
                    <CalendarClock className="h-3 w-3 shrink-0" aria-hidden="true" />
                    <span className="truncate">
                      HSD: {deal.expiry_date_display} · Còn {deal.days_until_expiry} ngày
                    </span>
                  </div>

                  <Link
                    href={`/products/${encodeURIComponent(card.slug)}`}
                    prefetch={false}
                    className="mt-1.5 line-clamp-2 min-h-[2.25rem] text-[12.5px] font-semibold leading-snug text-[#0E2419] hover:text-[#15803D]"
                  >
                    {card.product_name}
                  </Link>

                  <div className="mt-1.5 flex flex-wrap items-baseline gap-1.5">
                    <span className="text-[15px] font-extrabold text-[#B45309] tabular-nums dark:text-[#FBBF24]">
                      {formatVnd(card.selling_price_vnd)}
                    </span>
                    {card.original_price_vnd && card.original_price_vnd > card.selling_price_vnd ? (
                      <span className="text-[11px] text-[#8BA396] line-through tabular-nums">
                        {formatVnd(card.original_price_vnd)}
                      </span>
                    ) : null}
                  </div>

                  <p className="mt-0.5 text-[10.5px] font-medium text-[#5D7367] tabular-nums">
                    Lô {deal.lot_code} · Còn {deal.lot_remaining_qty} {card.unit?.toLowerCase() || "sp"}
                  </p>

                  <button
                    type="button"
                    disabled={busy}
                    data-testid="expiry-deal-add"
                    onClick={(e) => void handleQuickAdd(deal, e.currentTarget)}
                    className="mt-auto inline-flex min-h-[36px] w-full items-center justify-center gap-1 rounded-xl bg-gradient-to-r from-[#15803D] to-[#0F766E] px-2.5 text-xs font-bold text-white shadow-2xs transition hover:brightness-105 active:scale-[0.96] disabled:opacity-60"
                  >
                    {busy ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    ) : (
                      <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                    <span>Thêm vào giỏ</span>
                  </button>
                </div>
              </article>
            );
          })}
        </RevealGrid>
      </div>
    </section>
  );
}
