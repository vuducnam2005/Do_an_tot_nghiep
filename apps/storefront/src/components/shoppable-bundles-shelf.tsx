"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Check,
  CheckCheck,
  Loader2,
  Minus,
  Package,
  Plus,
  ShoppingBasket,
  Sparkles,
  Zap,
} from "lucide-react";
import {
  formatVnd,
  sfFetch,
  storefrontMediaUrl,
  type PublicBundlesResponse,
  type PublicShoppableBundle,
} from "@/lib/api";
import { buildCheckoutUrlWithItems } from "@/lib/checkout-selection";
import { computeGuestItemId, snapshotFromProductCard } from "@/lib/guest-cart";
import { AnimatedVndCounter } from "./animated-vnd-counter";
import { useCartMotion } from "./cart-motion-provider";
import { useCelebration } from "./celebration-fireworks-provider";
import { RevealGrid } from "./reveal-grid";
import { useStorefront } from "./storefront-provider";

const HOT_MEAL_BUNDLE_CODES = new Set([
  "LAU_THAI_GIA_DINH",
  "BUA_MI_Y_CHUAN_VI",
  "MAM_COM_GIA_DINH_VIET",
  "GOC_PHA_CA_PHE_TRA",
  "BAN_TRA_CHIEU_THU_GIAN",
  "BUA_SANG_NHANH_GON",
]);

/**
 * Harmonized 60-30-10 Editorial Ivory, Botanical Mint & Champagne Gold headers.
 * Keeps `.product-media-stage` crisp pure `#FFFFFF` across light & dark modes.
 */
const TONE_HEADER: Record<
  PublicShoppableBundle["accent_tone"],
  {
    topBar: string;
    surface: string;
    orb: string;
    badge: string;
    title: string;
    subtitle: string;
    steamColor: string;
    border: string;
  }
> = {
  emerald: {
    topBar: "bg-gradient-to-r from-[#15803D] via-[#10B981] to-[#F5C451]",
    surface:
      "bg-gradient-to-br from-[#F3FAF5] via-[#ECF8F0] to-[#FAFDF9] dark:from-[#12261C] dark:via-[#152B20] dark:to-[#112018]",
    orb: "bg-[#6EE7B7]/35 dark:bg-[#10B981]/18",
    badge:
      "border-[#B7E4C7] bg-white/95 text-[#0B5329] dark:border-[#34D399]/40 dark:bg-[#173324] dark:text-[#A7F3D0]",
    title: "text-[#0E2419] dark:text-[#ECFDF5]",
    subtitle: "text-[#4D6357] dark:text-[#A3C2B0]",
    steamColor: "#15803D",
    border: "hover:border-[#86EFAC] dark:hover:border-[#34D399]/60",
  },
  amber: {
    topBar: "bg-gradient-to-r from-[#C88A1E] via-[#F5C451] to-[#10B981]",
    surface:
      "bg-gradient-to-br from-[#FCF9F2] via-[#FAF3E1] to-[#FFFDF8] dark:from-[#211A0E] dark:via-[#1E180F] dark:to-[#161B15]",
    orb: "bg-[#F5C451]/35 dark:bg-[#D97706]/18",
    badge:
      "border-[#EED7A1] bg-white/95 text-[#92580A] dark:border-[#F59E0B]/40 dark:bg-[#2C210E] dark:text-[#FDE68A]",
    title: "text-[#1A261E] dark:text-[#FEF3C7]",
    subtitle: "text-[#5C533D] dark:text-[#DFCFA8]",
    steamColor: "#C88A1E",
    border: "hover:border-[#E5C170] dark:hover:border-[#F59E0B]/60",
  },
  teal: {
    topBar: "bg-gradient-to-r from-[#0F766E] via-[#14B8A6] to-[#F5C451]",
    surface:
      "bg-gradient-to-br from-[#F2FAF8] via-[#EBF6F4] to-[#F9FCFA] dark:from-[#102422] dark:via-[#132926] dark:to-[#111E1A]",
    orb: "bg-[#5EEAD4]/32 dark:bg-[#14B8A6]/16",
    badge:
      "border-[#A7DFD7] bg-white/95 text-[#0F5E57] dark:border-[#2DD4BF]/40 dark:bg-[#13312E] dark:text-[#99F6E4]",
    title: "text-[#0E2419] dark:text-[#ECFDF5]",
    subtitle: "text-[#476460] dark:text-[#9FC7C1]",
    steamColor: "#0F766E",
    border: "hover:border-[#5EEAD4] dark:hover:border-[#2DD4BF]/60",
  },
  rose: {
    topBar: "bg-gradient-to-r from-[#B45309] via-[#F5C451] to-[#15803D]",
    surface:
      "bg-gradient-to-br from-[#FDF8EF] via-[#FBF1DF] to-[#FFFDF9] dark:from-[#23190E] dark:via-[#1F170F] dark:to-[#151B15]",
    orb: "bg-[#FDE68A]/45 dark:bg-[#F59E0B]/16",
    badge:
      "border-[#EED299] bg-white/95 text-[#9A4E0B] dark:border-[#F59E0B]/45 dark:bg-[#2F200D] dark:text-[#FDE68A]",
    title: "text-[#1A261E] dark:text-[#FEF3C7]",
    subtitle: "text-[#5D503C] dark:text-[#E2CFA6]",
    steamColor: "#C88A1E",
    border: "hover:border-[#E5C170] dark:hover:border-[#FBBF24]/60",
  },
};

function WarmCulinarySteam({ color }: { color: string }) {
  return (
    <svg
      viewBox="0 0 46 38"
      fill="none"
      aria-hidden="true"
      className="pointer-events-none absolute right-3 top-2.5 h-9 w-11 opacity-65 dark:opacity-50"
    >
      <path
        d="M11 33 C8 25, 14 19, 11 10"
        stroke={color}
        strokeWidth="1.6"
        strokeLinecap="round"
        className="sf-steam-wisp"
        style={{ animationDelay: "0s" }}
      />
      <path
        d="M23 35 C20 26, 26 18, 23 8"
        stroke={color}
        strokeWidth="1.8"
        strokeLinecap="round"
        className="sf-steam-wisp"
        style={{ animationDelay: "1.1s" }}
      />
      <path
        d="M35 32 C32 24, 38 18, 35 11"
        stroke={color}
        strokeWidth="1.5"
        strokeLinecap="round"
        className="sf-steam-wisp"
        style={{ animationDelay: "2.2s" }}
      />
    </svg>
  );
}

export interface InteractiveComboCardProps {
  bundle: PublicShoppableBundle;
  highlighted?: boolean;
}

export function InteractiveComboCard({ bundle, highlighted = false }: InteractiveComboCardProps) {
  const router = useRouter();
  const {
    selectedLocationId,
    addToCart,
    mergeItemsIntoCart,
    customer,
    guestCartItems,
    setUnselectedCartItemIds,
    showToast,
  } = useStorefront();
  const { triggerCascadeFlyToCart } = useCartMotion();
  const { fireConfettiBurst } = useCelebration();

  const [excludedSkus, setExcludedSkus] = useState<string[]>([]);
  const [qtyBySku, setQtyBySku] = useState<Record<string, number>>({});
  const [checkPopKey, setCheckPopKey] = useState<Record<string, number>>({});
  const [busyAction, setBusyAction] = useState<"add" | "buy_now" | null>(null);
  const thumbRefs = useRef<Record<string, HTMLDivElement | null>>({});

  const excludedSet = new Set(excludedSkus);
  const getItemMaxQty = (it: PublicShoppableBundle["items"][number]) => {
    const stockCap =
      typeof it.card.branch_sellable_qty === "number"
        ? it.card.branch_sellable_qty
        : it.card.total_sellable_qty;
    const hardMax = Math.min(it.card.max_order_qty || 50, stockCap > 0 ? stockCap : 50);
    return Math.max(1, hardMax);
  };
  const getItemQty = (it: PublicShoppableBundle["items"][number]) => {
    const raw = qtyBySku[it.card.sku] ?? Math.max(1, it.default_qty || 1);
    return Math.max(1, Math.min(getItemMaxQty(it), raw));
  };

  const chosenItems = bundle.items.filter((it) => !excludedSet.has(it.card.sku));
  const allSelected = chosenItems.length === bundle.items.length;
  const totalSelectedUnits = chosenItems.reduce((sum, it) => sum + getItemQty(it), 0);

  const selectedTotalVnd = chosenItems.reduce(
    (sum, it) => sum + it.card.selling_price_vnd * getItemQty(it),
    0,
  );
  const selectedOrigVnd = chosenItems.reduce(
    (sum, it) => sum + (it.card.original_price_vnd || it.card.selling_price_vnd) * getItemQty(it),
    0,
  );
  const selectedSavings = Math.max(0, selectedOrigVnd - selectedTotalVnd);

  const tone = TONE_HEADER[bundle.accent_tone] ?? TONE_HEADER.emerald;
  const isHotMeal = HOT_MEAL_BUNDLE_CODES.has(bundle.bundle_code);

  const toggleItem = (sku: string) => {
    setCheckPopKey((prev) => ({ ...prev, [sku]: (prev[sku] ?? 0) + 1 }));
    setExcludedSkus((prev) => (prev.includes(sku) ? prev.filter((s) => s !== sku) : [...prev, sku]));
  };

  const handleSelectAllToggle = () => {
    if (allSelected) {
      setExcludedSkus(bundle.items.map((it) => it.card.sku));
    } else {
      setExcludedSkus([]);
      setCheckPopKey((prev) => {
        const next = { ...prev };
        for (const it of bundle.items) {
          next[it.card.sku] = (next[it.card.sku] ?? 0) + 1;
        }
        return next;
      });
    }
  };

  const adjustItemQty = (it: PublicShoppableBundle["items"][number], delta: number) => {
    const cur = getItemQty(it);
    const maxQ = getItemMaxQty(it);
    const next = Math.max(1, Math.min(maxQ, cur + delta));
    setQtyBySku((prev) => ({ ...prev, [it.card.sku]: next }));
  };

  const handleAddBundle = async (btnEl: HTMLButtonElement) => {
    if (busyAction || chosenItems.length === 0) return;

    const flyItems = chosenItems.map((it) => ({
      imageUrl: storefrontMediaUrl(it.card.primary_image_url),
      sourceElement: thumbRefs.current[it.card.sku] ?? null,
      fallbackText: it.card.product_name,
    }));
    const flight = triggerCascadeFlyToCart(flyItems, totalSelectedUnits);
    setBusyAction("add");

    try {
      let ok = false;
      if (customer) {
        const res = await mergeItemsIntoCart(
          chosenItems.map((it) => ({
            product_sku: it.card.sku,
            variant_id: null,
            quantity: getItemQty(it),
          })),
        );
        ok = res.ok;
      } else {
        for (let idx = 0; idx < chosenItems.length; idx++) {
          const it = chosenItems[idx];
          const r = await addToCart(it.card.sku, getItemQty(it), null, {
            snapshot: snapshotFromProductCard(it.card),
            silentToast: idx < chosenItems.length - 1,
          });
          if (r.ok) ok = true;
        }
      }
      if (!ok) {
        flight.releaseEarly();
      } else {
        fireConfettiBurst(btnEl, { silent: true });
      }
    } finally {
      setBusyAction(null);
    }
  };

  const handleBuyNowBundle = async () => {
    if (busyAction || chosenItems.length === 0) return;
    setBusyAction("buy_now");

    try {
      const chosenSkuSet = new Set(chosenItems.map((it) => it.card.sku));
      if (customer) {
        const res = await mergeItemsIntoCart(
          chosenItems.map((it) => ({
            product_sku: it.card.sku,
            variant_id: null,
            quantity: getItemQty(it),
          })),
        );
        if (!res.ok || !res.data?.cart) {
          showToast(res.message || "Không thể chuẩn bị bộ Combo để thanh toán ngay.", "error");
          return;
        }
        const matchedItemIds = res.data.cart.items
          .filter((line) => chosenSkuSet.has(line.product_sku) && line.variant_id === null)
          .map((line) => line.item_id);
        if (matchedItemIds.length === 0) {
          showToast("Các sản phẩm trong bộ Combo tạm chưa sẵn sàng thanh toán.", "error");
          return;
        }
        router.push(buildCheckoutUrlWithItems(matchedItemIds, selectedLocationId));
        return;
      }

      // Guest flow: add exact chosen items to guest cart, keep only these combo lines checked, then redirect to /login -> /checkout
      const addedGuestIds = new Set<number>();
      let okCount = 0;
      for (let idx = 0; idx < chosenItems.length; idx++) {
        const it = chosenItems[idx];
        const r = await addToCart(it.card.sku, getItemQty(it), null, {
          snapshot: snapshotFromProductCard(it.card),
          mode: "set",
          silentToast: true,
        });
        if (r.ok) {
          okCount += 1;
          addedGuestIds.add(r.addedItemId ?? computeGuestItemId(it.card.sku, null));
        }
      }
      if (okCount === 0) {
        showToast("Không thể thêm bộ Combo để mua ngay lúc này.", "error");
        return;
      }
      const otherGuestIds = guestCartItems
        .map((g) => computeGuestItemId(g.sku, g.variant_id))
        .filter((id) => !addedGuestIds.has(id));
      if (otherGuestIds.length > 0) {
        setUnselectedCartItemIds(otherGuestIds);
      }
      const nextCheckout = selectedLocationId
        ? `/checkout?location_id=${encodeURIComponent(selectedLocationId)}`
        : "/checkout";
      showToast("Đăng nhập để hoàn tất thanh toán bộ Combo bạn vừa chọn.", "success");
      router.push(`/login?next=${encodeURIComponent(nextCheckout)}`);
    } finally {
      setBusyAction(null);
    }
  };

  return (
    <article
      id={bundle.bundle_code}
      data-testid={`bundle-card-${bundle.bundle_code}`}
      className={`sf-card-physics flex flex-col overflow-hidden rounded-2xl border bg-white shadow-[0_10px_28px_-14px_rgba(11,83,41,0.14)] hover:-translate-y-1 hover:shadow-[0_18px_36px_-14px_rgba(11,83,41,0.22)] dark:bg-[#111B16] ${
        highlighted
          ? "border-[#15803D] ring-2 ring-[#15803D]/35 dark:border-[#34D399] dark:ring-[#34D399]/35"
          : `border-[#DCECE2] dark:border-[#24382E] ${tone.border}`
      }`}
    >
      {/* Thin Gilded Botanical Top Hairline Accent */}
      <div className={`h-[3px] w-full ${tone.topBar}`} aria-hidden="true" />

      {/* Editorial Ivory & Botanical Mint Header Band */}
      <div
        className={`relative overflow-hidden border-b border-[#E6EFE9] px-4 py-3.5 dark:border-[#22352B] ${tone.surface}`}
      >
        <span
          aria-hidden="true"
          className={`pointer-events-none absolute -right-8 -top-10 h-28 w-28 rounded-full blur-2xl ${tone.orb}`}
        />
        {isHotMeal ? <WarmCulinarySteam color={tone.steamColor} /> : null}
        <div className="relative z-10 pr-7">
          <div className="flex flex-wrap items-center justify-between gap-1.5">
            <div className="flex flex-wrap items-center gap-1.5">
              <span
                className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[10.5px] font-bold shadow-2xs ${tone.badge}`}
              >
                {bundle.tag_vi}
              </span>
              {bundle.group_label_vi ? (
                <span className="inline-flex items-center rounded-full bg-black/[0.04] px-2 py-0.5 text-[10px] font-semibold text-[#4D6357] dark:bg-white/10 dark:text-[#A7C4B4]">
                  {bundle.group_label_vi}
                </span>
              ) : null}
            </div>
            {selectedSavings > 0 ? (
              <span className="relative sf-badge-sheen inline-flex items-center rounded-full border border-[#F3D892] bg-[#FEF3C7] px-2 py-0.5 text-[10px] font-extrabold text-[#92400E] shadow-2xs tabular-nums dark:border-[#F59E0B]/45 dark:bg-[#451A03]/80 dark:text-[#FDE68A]">
                Tiết kiệm {formatVnd(selectedSavings)}
              </span>
            ) : null}
          </div>
          <h3 className={`mt-2 text-base font-extrabold leading-snug ${tone.title}`}>
            {bundle.title}
          </h3>
          <p className={`mt-0.5 line-clamp-2 text-xs leading-relaxed ${tone.subtitle}`}>
            {bundle.subtitle}
          </p>
        </div>
      </div>

      {/* Quick Selection Control Bar */}
      <div className="flex items-center justify-between gap-2 border-b border-[#EEF5F0] bg-[#FAFDFB] px-4 py-2 text-[11px] dark:border-[#1E3026] dark:bg-[#13201A]">
        <span
          data-testid={`bundle-selected-count-${bundle.bundle_code}`}
          className="font-semibold text-[#3E5649] tabular-nums dark:text-[#A3C2B0]"
        >
          Đã chọn{" "}
          <strong className="font-extrabold text-[#0B5329] dark:text-[#86EFAC]">
            {chosenItems.length}/{bundle.items.length}
          </strong>{" "}
          món
        </span>
        <button
          type="button"
          data-testid={
            allSelected
              ? `bundle-unselect-all-${bundle.bundle_code}`
              : `bundle-select-all-${bundle.bundle_code}`
          }
          onClick={handleSelectAllToggle}
          className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[11px] font-bold transition focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] ${
            allSelected
              ? "text-[#5D7367] hover:bg-[#EDF5F0] hover:text-[#0E2419] dark:text-[#9BB5A6] dark:hover:bg-[#1C3025]"
              : "border border-[#B7E4C7] bg-[#E9F7EE] text-[#0B5329] hover:bg-[#DCFCE7] dark:border-[#34D399]/40 dark:bg-[#163123] dark:text-[#86EFAC]"
          }`}
        >
          {!allSelected ? <CheckCheck className="h-3 w-3" aria-hidden="true" /> : null}
          <span>{allSelected ? "Bỏ chọn tất cả" : "Chọn tất cả"}</span>
        </button>
      </div>

      {/* Checkable Items List with Per-Item Quantity Stepper */}
      <div className="flex flex-1 flex-col p-4 pt-2">
        <ul className="flex-1 divide-y divide-[#EEF5F0] dark:divide-[#203228]">
          {bundle.items.map((it) => {
            const checked = !excludedSet.has(it.card.sku);
            const qty = getItemQty(it);
            const maxQty = getItemMaxQty(it);
            const img = storefrontMediaUrl(it.card.primary_image_url);
            const popTick = checkPopKey[it.card.sku] ?? 0;
            const hasDiscount =
              typeof it.card.original_price_vnd === "number" &&
              it.card.original_price_vnd > it.card.selling_price_vnd;

            return (
              <li
                key={it.card.sku}
                data-testid={`bundle-item-${bundle.bundle_code}-${it.card.sku}`}
                className={`flex items-center gap-2.5 py-2.5 transition-opacity duration-200 ${
                  checked ? "opacity-100" : "opacity-45"
                }`}
              >
                {/* Emerald Rounded Checkbox */}
                <button
                  key={`${it.card.sku}-${popTick}`}
                  type="button"
                  role="checkbox"
                  aria-checked={checked}
                  aria-label={`${checked ? "Bỏ chọn" : "Chọn"} ${it.card.product_name}`}
                  data-testid={`bundle-check-${bundle.bundle_code}-${it.card.sku}`}
                  onClick={() => toggleItem(it.card.sku)}
                  className={`flex h-5 w-5 shrink-0 items-center justify-center rounded-md border transition active:scale-[0.9] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] ${
                    popTick > 0 ? "sf-spring-check" : ""
                  } ${
                    checked
                      ? "border-[#15803D] bg-[#15803D] text-white shadow-2xs"
                      : "border-[#B8CEC0] bg-white text-transparent dark:border-[#395547] dark:bg-[#17241D]"
                  }`}
                >
                  <Check className="h-3.5 w-3.5" strokeWidth={2.6} aria-hidden="true" />
                </button>

                {/* 52x52 Pure Studio White Media Stage */}
                <Link
                  href={`/products/${encodeURIComponent(it.card.slug)}`}
                  prefetch={false}
                  tabIndex={-1}
                  className="shrink-0"
                >
                  <div
                    ref={(el) => {
                      thumbRefs.current[it.card.sku] = el;
                    }}
                    className="product-media-stage flex h-[52px] w-[52px] items-center justify-center overflow-hidden rounded-xl border border-[#EDF4EF] bg-white p-1"
                  >
                    {img ? (
                      <img
                        src={img}
                        alt={it.card.product_name}
                        width={52}
                        height={52}
                        className="h-full w-full object-contain"
                      />
                    ) : (
                      <Package className="h-5 w-5 text-[#C7DDD0]" aria-hidden="true" />
                    )}
                  </div>
                </Link>

                {/* Role + Product Title + Unit Price */}
                <div className="min-w-0 flex-1">
                  <span className="block truncate text-[10px] font-bold uppercase tracking-wide text-[#15803D] dark:text-[#4ADE80]">
                    {it.role_label_vi}
                  </span>
                  <Link
                    href={`/products/${encodeURIComponent(it.card.slug)}`}
                    prefetch={false}
                    className="line-clamp-1 text-xs font-semibold text-[#0E2419] hover:text-[#15803D] dark:text-[#ECFDF5] dark:hover:text-[#4ADE80]"
                    title={it.card.product_name}
                  >
                    {it.card.product_name}
                  </Link>
                  <div className="mt-0.5 flex flex-wrap items-baseline gap-1.5 tabular-nums">
                    <span className="text-xs font-extrabold text-[#0E2419] dark:text-[#ECFDF5]">
                      {formatVnd(it.card.selling_price_vnd)}
                    </span>
                    {hasDiscount ? (
                      <span className="text-[10.5px] text-[#7A8F83] line-through">
                        {formatVnd(it.card.original_price_vnd)}
                      </span>
                    ) : null}
                  </div>
                </div>

                {/* Compact Per-Item Quantity Stepper (- 1 +) */}
                <div
                  className={`inline-flex shrink-0 items-center rounded-lg border border-[#DCECE2] bg-[#F7FAF8] dark:border-[#264033] dark:bg-[#15241C] ${
                    checked ? "" : "pointer-events-none opacity-45"
                  }`}
                >
                  <button
                    type="button"
                    disabled={!checked || qty <= 1}
                    aria-label={`Giảm số lượng ${it.card.product_name}`}
                    data-testid={`bundle-qty-dec-${bundle.bundle_code}-${it.card.sku}`}
                    onClick={() => adjustItemQty(it, -1)}
                    className="flex h-7 w-7 items-center justify-center rounded-l-lg text-[#3E5649] transition hover:bg-[#E9F7EE] hover:text-[#0B5329] disabled:opacity-35 dark:text-[#A3C2B0] dark:hover:bg-[#1E3529]"
                  >
                    <Minus className="h-3 w-3" aria-hidden="true" />
                  </button>
                  <span
                    data-testid={`bundle-qty-val-${bundle.bundle_code}-${it.card.sku}`}
                    className="min-w-[24px] text-center text-xs font-extrabold text-[#0E2419] tabular-nums dark:text-[#ECFDF5]"
                  >
                    {qty}
                  </span>
                  <button
                    type="button"
                    disabled={!checked || qty >= maxQty}
                    aria-label={`Tăng số lượng ${it.card.product_name}`}
                    data-testid={`bundle-qty-inc-${bundle.bundle_code}-${it.card.sku}`}
                    onClick={() => adjustItemQty(it, 1)}
                    className="flex h-7 w-7 items-center justify-center rounded-r-lg text-[#3E5649] transition hover:bg-[#E9F7EE] hover:text-[#0B5329] disabled:opacity-35 dark:text-[#A3C2B0] dark:hover:bg-[#1E3529]"
                  >
                    <Plus className="h-3 w-3" aria-hidden="true" />
                  </button>
                </div>
              </li>
            );
          })}
        </ul>

        {/* Footer: Dynamic Total + 2 Action CTAs (Thêm vào giỏ & Mua ngay) */}
        <div className="mt-3 space-y-3 border-t border-[#E3EDE7] pt-3 dark:border-[#22352B]">
          <div className="flex items-end justify-between gap-2">
            <div>
              <p className="text-[11px] font-medium text-[#5D7367] tabular-nums dark:text-[#9BB5A6]">
                {chosenItems.length === 0
                  ? "Chọn ít nhất 1 món để đặt mua"
                  : `Tạm tính ${chosenItems.length} món (${totalSelectedUnits} sản phẩm)`}
              </p>
              <div className="flex items-baseline gap-1.5">
                <AnimatedVndCounter
                  value={selectedTotalVnd}
                  className="text-lg font-extrabold text-[#0B5329] dark:text-[#86EFAC]"
                />
                {selectedSavings > 0 ? (
                  <span className="rounded-full bg-[#FEF3C7] px-2 py-0.5 text-[10px] font-bold text-[#92400E] tabular-nums dark:bg-[#451A03]/70 dark:text-[#FDE68A]">
                    Tiết kiệm {formatVnd(selectedSavings)}
                  </span>
                ) : null}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-[1fr_auto] gap-2">
            <button
              type="button"
              data-testid={`bundle-add-btn-${bundle.bundle_code}`}
              disabled={chosenItems.length === 0 || Boolean(busyAction)}
              onClick={(e) => void handleAddBundle(e.currentTarget)}
              className="sf-btn-sheen inline-flex min-h-[42px] items-center justify-center gap-1.5 rounded-xl bg-gradient-to-r from-[#15803D] via-[#16A34A] to-[#0F766E] px-3.5 text-xs font-extrabold text-white shadow-[0_8px_18px_-8px_rgba(16,185,129,0.72)] transition hover:brightness-105 active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-45"
            >
              {busyAction === "add" ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <ShoppingBasket className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              )}
              <span className="whitespace-nowrap">
                {busyAction === "add"
                  ? "Đang thêm…"
                  : allSelected
                    ? `Thêm trọn bộ (${totalSelectedUnits})`
                    : `Thêm vào giỏ (${totalSelectedUnits})`}
              </span>
            </button>

            <button
              type="button"
              data-testid={`bundle-buy-now-btn-${bundle.bundle_code}`}
              disabled={chosenItems.length === 0 || Boolean(busyAction)}
              onClick={() => void handleBuyNowBundle()}
              className="inline-flex min-h-[42px] items-center justify-center gap-1 whitespace-nowrap rounded-xl border border-[#15803D] bg-[#F2FAF5] px-3.5 text-xs font-extrabold text-[#0B5329] transition hover:bg-[#15803D] hover:text-white active:scale-[0.97] disabled:cursor-not-allowed disabled:opacity-45 dark:border-[#34D399]/60 dark:bg-[#13291E] dark:text-[#86EFAC] dark:hover:bg-[#15803D] dark:hover:text-white"
            >
              {busyAction === "buy_now" ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <Zap className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              )}
              <span>Mua ngay</span>
            </button>
          </div>
        </div>
      </div>
    </article>
  );
}

export function ShoppableBundlesShelf() {
  const { selectedLocationId, locationReady } = useStorefront();
  const [bundles, setBundles] = useState<PublicShoppableBundle[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!locationReady) return;
    let active = true;
    const ctrl = new AbortController();
    const qs = selectedLocationId ? `?location_id=${encodeURIComponent(selectedLocationId)}` : "";

    sfFetch<PublicBundlesResponse>(`bundles${qs}`, { signal: ctrl.signal })
      .then((res) => {
        if (active && !ctrl.signal.aborted) setBundles(res.bundles ?? []);
      })
      .catch(() => {
        if (active && !ctrl.signal.aborted) setBundles([]);
      })
      .finally(() => {
        if (active && !ctrl.signal.aborted) setLoading(false);
      });

    return () => {
      active = false;
      ctrl.abort();
    };
  }, [locationReady, selectedLocationId]);

  if (!loading && bundles.length === 0) return null;

  return (
    <section
      data-testid="sf-shoppable-bundles-shelf"
      aria-label="Combo sản phẩm liên quan"
      className="space-y-4"
    >
      <div className="flex flex-wrap items-end justify-between gap-2">
        <div>
          <span className="inline-flex items-center gap-1 rounded-full border border-[#CBEAD6] bg-[#EEF8F1] px-2.5 py-0.5 text-[11px] font-bold text-[#15803D] dark:border-[#244A34] dark:bg-[#13291D] dark:text-[#86EFAC]">
            <Sparkles className="h-3 w-3 text-[#C88A1E]" aria-hidden="true" />
            Tùy chọn linh hoạt · Mua trọn bộ 1 chạm
          </span>
          <h2 className="mt-1.5 text-lg font-extrabold tracking-tight text-[#0E2419] dark:text-[#ECFDF5] sm:text-xl">
            Combo sản phẩm liên quan
          </h2>
        </div>
      </div>

      {loading ? (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {[0, 1, 2].map((i) => (
            <div key={i} className="h-[420px] animate-pulse rounded-2xl border border-[#E3EDE7] bg-white p-4" />
          ))}
        </div>
      ) : (
        <RevealGrid className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {bundles.map((bundle) => (
            <InteractiveComboCard key={bundle.bundle_code} bundle={bundle} />
          ))}
        </RevealGrid>
      )}
    </section>
  );
}
