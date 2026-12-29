"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { ArrowRight, Truck, X } from "lucide-react";
import {
  formatVnd,
  sfFetch,
  type PublicVoucherItem,
  type PublicVoucherWalletResponse,
} from "@/lib/api";
import { isOpenVoucher } from "@/lib/promo-feed";
import { isShoppingPath } from "./live-promo-ticker";
import { useStorefront, type StoreItem } from "./storefront-provider";

const SEEN_KEY = "sf_promo_nudge_seen";
const FIRST_LOOK_MS = 4500;
// Long enough for the item to land in the cart before the hint appears.
const AFTER_CART_CHANGE_MS = 1800;
const STAY_MS = 8000;
const LEAVE_MS = 420;
/** "Almost there" means at most this share of the goal is still missing. */
const NEAR_GOAL_SHARE = 0.4;

type Nudge =
  | { key: string; kind: "threshold"; title: string; needed: number; goal: number; iconUrl: string | null }
  | { key: string; kind: "voucher"; voucher: PublicVoucherItem };

function readSeen(): string[] {
  try {
    const raw: unknown = JSON.parse(window.sessionStorage.getItem(SEEN_KEY) ?? "[]");
    return Array.isArray(raw) ? raw.filter((k): k is string => typeof k === "string") : [];
  } catch {
    return [];
  }
}

function rememberSeen(key: string) {
  try {
    window.sessionStorage.setItem(SEEN_KEY, JSON.stringify([...readSeen(), key]));
  } catch {
    // Without storage the hint may return after a reload; it is still shown once per page view.
  }
}

function voucherWorth(v: PublicVoucherItem): number {
  return v.max_discount_amount_vnd ?? v.discount_value;
}

/** The single most useful saving for this cart right now, or nothing. */
function pickNudge(
  wallet: PublicVoucherWalletResponse,
  subtotal: number,
  store: StoreItem | null,
  pathname: string,
): Nudge | null {
  const isNear = (needed: number, goal: number) => needed > 0 && needed <= goal * NEAR_GOAL_SHARE;

  if (subtotal > 0) {
    const goals: Extract<Nudge, { kind: "threshold" }>[] = [];
    const next = wallet.next_threshold_voucher;
    if (next && isNear(next.amount_needed_vnd, next.min_order_subtotal_vnd)) {
      goals.push({
        key: `threshold:${next.coupon_code}`,
        kind: "threshold",
        title: next.title,
        needed: next.amount_needed_vnd,
        goal: next.min_order_subtotal_vnd,
        iconUrl: next.icon_url,
      });
    }
    const freeShip = store?.delivery_enabled ? store.free_shipping_threshold_vnd : null;
    if (freeShip != null && isNear(freeShip - subtotal, freeShip)) {
      goals.push({
        key: "threshold:free-shipping",
        kind: "threshold",
        title: "Miễn phí giao hàng",
        needed: freeShip - subtotal,
        goal: freeShip,
        iconUrl: null,
      });
    }
    goals.sort((a, b) => a.needed - b.needed);
    if (goals[0]) return goals[0];
  }

  const open = wallet.vouchers.filter(isOpenVoucher);
  if (pathname === "/vouchers" || open.some((v) => v.claim_state === "SAVED")) return null;
  const best = [...open].sort((a, b) => voucherWorth(b) - voucherWorth(a))[0];
  return best ? { key: "voucher", kind: "voucher", voucher: best } : null;
}

/** One quiet savings hint in the bottom-left corner, shown at most once per reason and session. */
export function SmartPromoNudge() {
  const pathname = usePathname();
  const {
    cartView,
    selectedStore,
    selectedLocationId,
    locationReady,
    voucherRefreshTick,
    miniCartOpen,
    openMiniCart,
    toast,
  } = useStorefront();
  const [nudge, setNudge] = useState<Nudge | null>(null);
  const [open, setOpen] = useState(false);
  const [held, setHeld] = useState(false);

  const subtotal = Math.max(0, Math.round(cartView.subtotal_vnd));
  const allowed = isShoppingPath(pathname) && locationReady;

  useEffect(() => {
    if (!allowed) return;
    const ctrl = new AbortController();
    const timer = window.setTimeout(
      () => {
        const qs = new URLSearchParams({ subtotal_vnd: String(subtotal) });
        if (selectedLocationId) qs.set("location_id", selectedLocationId);
        sfFetch<PublicVoucherWalletResponse>(`vouchers?${qs.toString()}`, { signal: ctrl.signal })
          .then((wallet) => {
            if (ctrl.signal.aborted) return;
            const next = pickNudge(wallet, subtotal, selectedStore, pathname);
            if (!next || readSeen().includes(next.key)) return;
            rememberSeen(next.key);
            setNudge(next);
            setOpen(true);
          })
          .catch(() => {
            // A hint is optional: with no data there is nothing honest to say.
          });
      },
      subtotal > 0 ? AFTER_CART_CHANGE_MS : FIRST_LOOK_MS,
    );
    return () => {
      ctrl.abort();
      window.clearTimeout(timer);
    };
  }, [allowed, subtotal, selectedLocationId, selectedStore, voucherRefreshTick, pathname]);

  // The countdown waits while the shopper is reading (pointer or focus on the card).
  useEffect(() => {
    if (!open || held) return;
    const timer = window.setTimeout(() => setOpen(false), STAY_MS);
    return () => window.clearTimeout(timer);
  }, [open, held, nudge]);

  useEffect(() => {
    if (open || !nudge) return;
    const timer = window.setTimeout(() => setNudge(null), LEAVE_MS);
    return () => window.clearTimeout(timer);
  }, [open, nudge]);

  if (!nudge) return null;

  const shown = open && allowed && !miniCartOpen && !toast;
  const icon = nudge.kind === "voucher" ? nudge.voucher.icon_url : nudge.iconUrl;
  const actionClass =
    "sf-btn-sheen mt-2 inline-flex min-h-[34px] items-center gap-1 rounded-full bg-gradient-to-r from-[#0E6B38] to-[#15803D] px-3.5 text-[12px] font-bold text-white transition active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-2";

  return (
    <aside
      aria-label="Gợi ý ưu đãi"
      data-testid="sf-smart-promo-nudge"
      data-open={shown ? "true" : "false"}
      inert={!shown}
      onPointerEnter={() => setHeld(true)}
      onPointerLeave={() => setHeld(false)}
      onFocus={() => setHeld(true)}
      onBlur={() => setHeld(false)}
      className="sf-promo-nudge fixed bottom-[70px] left-3 z-30 w-[min(300px,calc(100vw-76px))] rounded-2xl border border-[#F5D076]/70 bg-white/97 p-3 shadow-[0_18px_40px_-14px_rgba(11,59,34,0.42)] ring-1 ring-[#34D399]/30 md:bottom-5 md:left-4 md:w-[min(320px,calc(100vw-32px))] dark:bg-[#13221B]/97"
    >
      <button
        type="button"
        aria-label="Đóng gợi ý ưu đãi"
        data-testid="sf-smart-promo-nudge-close"
        onClick={() => setOpen(false)}
        className="absolute right-1 top-1 inline-flex h-8 w-8 items-center justify-center rounded-full text-[#5D7367] transition hover:bg-[#EEF5F0] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
      >
        <X className="h-3.5 w-3.5" aria-hidden="true" />
      </button>

      <div className="flex gap-3">
        <span className="product-media-stage flex h-12 w-12 shrink-0 items-center justify-center rounded-xl border border-[#E3EDE7] p-1">
          {icon ? (
            <img src={icon} alt="" width={40} height={40} className="h-full w-full object-contain" />
          ) : (
            <Truck className="h-6 w-6 text-[#15803D]" aria-hidden="true" />
          )}
        </span>
        <div className="min-w-0 flex-1 pr-5 text-[12.5px] leading-snug text-[#2E4638]">
          {nudge.kind === "threshold" ? (
            <>
              <p>
                Chỉ thêm <strong className="text-[#B45309] tabular-nums">{formatVnd(nudge.needed)}</strong> để mở
                khóa ngay ưu đãi <strong className="text-[#0B5329]">{nudge.title}</strong>!
              </p>
              <span className="mt-2 block h-1.5 overflow-hidden rounded-full bg-[#E3EDE7]" aria-hidden="true">
                <span
                  className="block h-full origin-left rounded-full bg-gradient-to-r from-[#10B981] to-[#F5C451] transition-transform duration-700"
                  style={{ transform: `scaleX(${(1 - nudge.needed / nudge.goal).toFixed(3)})` }}
                />
              </span>
              <button
                type="button"
                data-testid="sf-smart-promo-nudge-action"
                onClick={() => {
                  setOpen(false);
                  openMiniCart();
                }}
                className={actionClass}
              >
                Xem gợi ý
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </button>
            </>
          ) : (
            <>
              <p>
                Kho ưu đãi đang mở mã <strong className="text-[#0B5329]">{nudge.voucher.title}</strong> — Lưu sẵn
                vào ví trước khi hết lượt!
              </p>
              <Link
                href="/vouchers"
                data-testid="sf-smart-promo-nudge-action"
                onClick={() => setOpen(false)}
                className={actionClass}
              >
                Lưu / Xem ngay
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </>
          )}
        </div>
      </div>
    </aside>
  );
}
