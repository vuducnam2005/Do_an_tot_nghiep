"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useMemo } from "react";
import { CalendarClock, Flame, Flower2, PackagePlus, Ticket, Truck, type LucideIcon } from "lucide-react";
import { formatVnd } from "@/lib/api";
import { isOpenVoucher, usePromoFeed, type PromoFeed } from "@/lib/promo-feed";
import { useStorefront, type StoreItem } from "./storefront-provider";

interface TickerEntry {
  id: string;
  /** A greeting has nowhere to go. */
  href?: string;
  icon: LucideIcon;
  badge?: string;
  text: string;
}

const SHOPPING_PATHS = ["/products", "/vouchers", "/combos", "/sale", "/wishlist"];
const SPRING_WISHES = [
  "Chúc Mừng Năm Mới Đinh Mùi 2027",
  "An Khang Thịnh Vượng · Vạn Sự Như Ý",
  "Phúc Lộc đầy nhà, Xuân về sum họp",
  "Tấn Tài Tấn Lộc · Bình An Gõ Cửa",
];
const OFFERS_PER_WISH = 2;
// Half of the track has to outrun the widest screen, or the loop would show a gap.
const MIN_ENTRIES_PER_HALF = 9;

export function isShoppingPath(pathname: string): boolean {
  return pathname === "/" || SHOPPING_PATHS.some((p) => pathname === p || pathname.startsWith(`${p}/`));
}

function shippingEntry(store: StoreItem | null): TickerEntry | null {
  if (!store?.delivery_enabled) return null;
  const base = { id: "shipping", href: "/products", icon: Truck };
  if (store.free_shipping_threshold_vnd != null) {
    return {
      ...base,
      text: `Miễn phí giao hàng cho đơn từ ${formatVnd(store.free_shipping_threshold_vnd)} tại ${store.location_name}`,
    };
  }
  if (!store.shipping_free_radius_m) return null;
  const km = Number((store.shipping_free_radius_m / 1000).toFixed(2)).toLocaleString("vi-VN");
  return { ...base, text: `${store.location_name} giao miễn phí trong bán kính ${km} km` };
}

function buildEntries(feed: PromoFeed | null, store: StoreItem | null): TickerEntry[] {
  const vouchers = (feed?.vouchers ?? []).filter(isOpenVoucher).slice(0, 5);
  const campaigns = (feed?.campaigns ?? []).slice(0, 3);
  const comboCount = feed?.bundles.length ?? 0;
  const shipping = shippingEntry(store);

  return [
    ...vouchers.map((v) => ({
      id: `voucher-${v.coupon_code}`,
      href: "/vouchers",
      icon: Ticket,
      badge: v.discount_badge_vi,
      text: `${v.title} · Hạn dùng ${v.end_date_display}`,
    })),
    ...(shipping ? [shipping] : []),
    ...(feed?.expiryDeals ?? []).slice(0, 3).map((deal) => ({
      id: `expiry-${deal.offer_id}`,
      href: "/#sf-expiry-deals",
      icon: CalendarClock,
      badge: `-${deal.discount_pct}%`,
      text: `${deal.card.product_name} · Hạn dùng ${deal.expiry_date_display}`,
    })),
    {
      id: "combos",
      href: "/combos",
      icon: PackagePlus,
      text:
        comboCount > 0
          ? `${comboCount} combo sẵn hàng, mua trọn bộ chỉ một chạm`
          : "Combo mua theo bộ, thêm cả bộ vào giỏ chỉ một chạm",
    },
    ...(campaigns.length > 0
      ? campaigns.map((c) => ({
          id: `sale-${c.campaign_id}`,
          href: "/sale",
          icon: Flame,
          text: `Đang diễn ra: ${c.campaign_name}`,
        }))
      : [{ id: "sale", href: "/sale", icon: Flame, text: "Xem các chương trình khuyến mãi của cửa hàng" }]),
  ];
}

/** One spring greeting after every couple of offers. */
function withWishes(offers: TickerEntry[]): TickerEntry[] {
  return offers.flatMap((offer, i) => {
    if (i % OFFERS_PER_WISH !== 0) return [offer];
    const turn = i / OFFERS_PER_WISH;
    const text = SPRING_WISHES[turn % SPRING_WISHES.length];
    return [{ id: `wish-${turn}`, icon: Flower2, text }, offer];
  });
}

function TickerHalf({ entries, copy }: { entries: TickerEntry[]; copy: boolean }) {
  return (
    <ul className="flex shrink-0 items-center" aria-hidden={copy || undefined}>
      {entries.map((entry, idx) => {
        const Icon = entry.icon;
        const line = (
          <>
            <Icon className="h-3.5 w-3.5 shrink-0 text-[#F5D076]" aria-hidden="true" />
            {entry.badge ? (
              <span className="rounded-full bg-[#F5D076] px-2 py-0.5 text-[11px] font-extrabold leading-none text-[#7F1D1D] tabular-nums">
                {entry.badge}
              </span>
            ) : null}
            <span>{entry.text}</span>
          </>
        );
        return (
          <li key={`${entry.id}-${idx}`} className="flex shrink-0 items-center">
            {entry.href ? (
              <Link
                href={entry.href}
                prefetch={false}
                tabIndex={copy ? -1 : undefined}
                data-testid={copy ? undefined : `sf-promo-ticker-item-${entry.id}`}
                className="inline-flex h-9 items-center gap-2 whitespace-nowrap px-5 text-[12.5px] font-medium text-[#FFF7ED] transition-colors hover:text-[#FDE68A] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#FDE68A]"
              >
                {line}
              </Link>
            ) : (
              <span className="inline-flex h-9 items-center gap-2 whitespace-nowrap px-5 text-[12.5px] font-bold text-[#FDE68A]">
                {line}
              </span>
            )}
            <span aria-hidden="true" className="h-1 w-1 rounded-full bg-[#F5D076]/60" />
          </li>
        );
      })}
    </ul>
  );
}

/** Running strip under the header on shopping pages. Every line comes from the shop's live data. */
export function LivePromoTicker() {
  const pathname = usePathname();
  const { selectedStore, stores, selectedLocationId, locationReady, voucherRefreshTick } = useStorefront();
  const visible = isShoppingPath(pathname);
  const feed = usePromoFeed({
    locationId: selectedLocationId,
    ready: visible && locationReady,
    refreshTick: voucherRefreshTick,
  });
  const store = selectedStore ?? stores[0] ?? null;

  const half = useMemo(() => {
    const entries = withWishes(buildEntries(feed, store));
    const repeats = Math.ceil(MIN_ENTRIES_PER_HALF / entries.length);
    return Array.from({ length: repeats }, () => entries).flat();
  }, [feed, store]);

  if (!visible) return null;

  return (
    <section
      aria-label="Ưu đãi đang áp dụng"
      data-testid="sf-live-promo-ticker"
      className="sf-marquee tet-ribbon relative h-9 overflow-hidden"
    >
      <span aria-hidden="true" className="tet-ribbon-sheen" />
      {/* A new key fades the finished list in once, instead of shifting text mid-run. */}
      <div key={feed ? "live" : "first"} className="sf-ticker-fade flex w-max">
        <div className="sf-marquee-track flex w-max will-change-transform">
          <TickerHalf entries={half} copy={false} />
          <TickerHalf entries={half} copy />
        </div>
      </div>
    </section>
  );
}
