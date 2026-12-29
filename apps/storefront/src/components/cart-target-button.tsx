"use client";

import { useLayoutEffect, useRef, useState, type RefObject } from "react";
import { ShoppingCart } from "lucide-react";
import { useCartImpact, type CartImpact } from "./cart-motion-provider";
import { useStorefront } from "./storefront-provider";

const CATCH_MS = 760;

// The first keyframe is left out on purpose: each catch starts from wherever the previous one is,
// so quick repeated adds blend together instead of snapping back to rest.
const CATCH_KEYFRAMES: Keyframe[] = [
  { offset: 0.24, transform: "scale(1.55) rotate(-7deg)", easing: "cubic-bezier(0.45, 0, 0.55, 1)" },
  { offset: 0.48, transform: "scale(0.88) rotate(5deg)", easing: "cubic-bezier(0.45, 0, 0.55, 1)" },
  { offset: 0.68, transform: "scale(1.14) rotate(-3deg)", easing: "ease-in-out" },
  { offset: 0.85, transform: "scale(0.98) rotate(1deg)", easing: "ease-out" },
  { offset: 1, transform: "scale(1) rotate(0deg)" },
];

const NUDGE_KEYFRAMES: Keyframe[] = [
  { offset: 0.45, transform: "scale(1.26) rotate(-4deg)" },
  { offset: 1, transform: "scale(1) rotate(0deg)" },
];

const BADGE_KEYFRAMES: Keyframe[] = [
  { offset: 0.3, transform: "scale(1.55)", easing: "ease-in-out" },
  { offset: 0.6, transform: "scale(0.88)", easing: "ease-in-out" },
  { offset: 1, transform: "scale(1)" },
];

function useCartCatch(
  impact: CartImpact | null,
  bodyRef: RefObject<HTMLElement | null>,
  badgeRef: RefObject<HTMLElement | null>,
) {
  useLayoutEffect(() => {
    if (!impact) return;
    if (impact.kind === "step") {
      bodyRef.current?.animate(NUDGE_KEYFRAMES, { duration: 190, easing: "ease-out" });
      return;
    }
    bodyRef.current?.animate(CATCH_KEYFRAMES, { duration: CATCH_MS });
    badgeRef.current?.animate(BADGE_KEYFRAMES, { duration: CATCH_MS, easing: "ease-out" });
  }, [impact, bodyRef, badgeRef]);
}

/** Slot-machine counter: the old number rolls out over the top while the new one rolls in. */
function RollingCount({ value }: { value: number }) {
  const [roll, setRoll] = useState<{ from: number | null; to: number }>({ from: null, to: value });
  if (roll.to !== value) setRoll({ from: roll.to, to: value });
  return (
    <span className="cart-count-window">
      {roll.from !== null ? (
        <span key={`out-${roll.from}-${roll.to}`} aria-hidden="true" className="cart-count-out">
          {roll.from}
        </span>
      ) : null}
      <span key={`in-${roll.to}`} className={roll.from !== null ? "cart-count-in" : undefined}>
        {roll.to}
      </span>
    </span>
  );
}

function CartShockwaves({ impact }: { impact: CartImpact | null }) {
  if (!impact) return null;
  const soft = impact.kind === "step";
  return (
    <span key={impact.tick} aria-hidden="true" className="contents">
      <span className={`cart-shockwave ${soft ? "cart-shockwave-soft" : ""}`} />
      {!soft ? (
        <>
          <span className="cart-shockwave cart-shockwave-emerald" />
          <span className="cart-catch-tint" />
        </>
      ) : null}
    </span>
  );
}

function useDisplayedCart() {
  const { cartCount, openMiniCart } = useStorefront();
  const { heldBadgeDelta, impact, cartReducedFlashTick } = useCartImpact();
  // The badge waits for the item to land before it counts it.
  const count = Math.max(0, cartCount - heldBadgeDelta);
  return { count, impact, cartReducedFlashTick, openMiniCart, label: `Mở giỏ hàng (${count} sản phẩm)` };
}

/** Header cart: the landing point of every item that flies in. */
export function HeaderCartButton() {
  const { count, impact, cartReducedFlashTick, openMiniCart, label } = useDisplayedCart();
  const bodyRef = useRef<HTMLButtonElement | null>(null);
  const badgeRef = useRef<HTMLSpanElement | null>(null);
  useCartCatch(impact, bodyRef, badgeRef);

  return (
    <span className="relative z-20 inline-flex">
      <button
        ref={bodyRef}
        type="button"
        onClick={openMiniCart}
        data-cart-target="true"
        data-testid="sf-header-cart-button"
        aria-label={label}
        className={`relative z-10 inline-flex h-9 items-center rounded-full border border-[#E3EDE7] bg-white px-3 text-xs font-semibold text-[#0E2419] transition hover:border-[#B7E4C7] hover:bg-[#E9F7EE] active:scale-[0.96] ${
          cartReducedFlashTick > 0 ? "sf-cart-reduced-flash" : ""
        }`}
      >
        <CartShockwaves impact={impact} />
        <span className="relative inline-flex items-center gap-1.5">
          <ShoppingCart className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
          <span className="hidden lg:inline">Giỏ hàng</span>
          {count > 0 ? (
            <span
              ref={badgeRef}
              data-testid="sf-header-cart-count"
              className="inline-flex min-w-[19px] items-center justify-center rounded-full bg-[#15803D] px-1.5 py-0.5 text-[10px] font-bold leading-none text-white tabular-nums"
            >
              <RollingCount value={count} />
            </span>
          ) : null}
        </span>
      </button>
      {impact && impact.delta > 0 ? (
        <span
          key={impact.tick}
          aria-hidden="true"
          data-testid="sf-cart-gain-pill"
          className="cart-gain-pill right-full top-4 mr-1 md:-top-1 md:right-1 md:mr-0"
        >
          +{impact.delta}
        </span>
      ) : null}
    </span>
  );
}

/** Bottom-bar cart on phones. It reacts together with the header cart the item lands in. */
export function BottomNavCartButton() {
  const { count, impact, openMiniCart, label } = useDisplayedCart();
  const bodyRef = useRef<HTMLSpanElement | null>(null);
  const badgeRef = useRef<HTMLSpanElement | null>(null);
  useCartCatch(impact, bodyRef, badgeRef);

  return (
    <button
      type="button"
      onClick={openMiniCart}
      data-cart-target="true"
      data-testid="sf-bottom-nav-cart-button"
      aria-label={label}
      className="relative flex min-h-[54px] flex-col items-center justify-center gap-0.5 text-[11px] font-medium text-[#4D6357]"
    >
      <span ref={bodyRef} className="relative inline-flex">
        {impact ? (
          <span key={impact.tick} aria-hidden="true" className="cart-shockwave cart-shockwave-soft" />
        ) : null}
        <ShoppingCart className="relative h-5 w-5" aria-hidden="true" />
        {count > 0 ? (
          <span
            ref={badgeRef}
            className="absolute -right-2 -top-1 inline-flex min-w-[16px] items-center justify-center rounded-full bg-[#15803D] px-1 text-[9px] font-bold leading-4 text-white tabular-nums"
          >
            <RollingCount value={count} />
          </span>
        ) : null}
      </span>
      <span>Giỏ hàng</span>
    </button>
  );
}
