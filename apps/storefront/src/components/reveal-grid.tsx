"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, type HTMLAttributes, type Ref, type RefObject } from "react";
import { buildVelvetRise, SHEEN_AT, SHEEN_MS, velvetShape, velvetTempo, waveStaggerDelays } from "@/lib/card-flight";
import { prefersReducedMotion } from "@/lib/glow-sprites";

/** A card rises once this much of it shows: late enough to be seen rising, early enough to leave no empty rows. */
const RISE_VISIBLE_SHARE = 0.25;
/** On a slow scroll a card that only peeks in rises after this long anyway. */
const PEEKING_WAIT_MS = 400;
/** Cards met this soon after the shelf went up are where the page opened (Back, reload): shown at once. */
const OPENING_MS = 400;
/** Above this scroll speed the light over the cards is left out. */
const SHEEN_MAX_SPEED = 1800;
const SHEEN_KEYFRAMES: Keyframe[] = [
  { transform: "translate3d(-120%, 0, 0)" },
  { transform: "translate3d(120%, 0, 0)" },
];

// Shared lightweight scroll velocity tracker (one passive listener for the entire page)
let velocitySubscriberCount = 0;
let lastScrollY = 0;
let lastScrollTs = 0;
let smoothedSpeedPxPerSec = 0;
let scrollDir: -1 | 1 = 1;
let scrollIdleTimer: number | null = null;
const scrollIdleCallbacks = new Set<() => void>();

function handleSharedScroll() {
  const now = performance.now();
  const y = window.scrollY;
  const dtSec = (now - lastScrollTs) / 1000;
  if (dtSec > 0 && dtSec < 0.5) {
    const instantSpeed = Math.abs(y - lastScrollY) / Math.max(dtSec, 0.008);
    smoothedSpeedPxPerSec = smoothedSpeedPxPerSec * 0.45 + instantSpeed * 0.55;
  } else {
    smoothedSpeedPxPerSec = 0;
  }
  if (y !== lastScrollY) scrollDir = y > lastScrollY ? 1 : -1;
  lastScrollY = y;
  lastScrollTs = now;

  if (scrollIdleTimer !== null) window.clearTimeout(scrollIdleTimer);
  scrollIdleTimer = window.setTimeout(() => {
    scrollIdleTimer = null;
    smoothedSpeedPxPerSec = 0;
    scrollIdleCallbacks.forEach((cb) => cb());
  }, 160);
}

export function subscribeScrollVelocity(onScrollIdle: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  scrollIdleCallbacks.add(onScrollIdle);
  if (velocitySubscriberCount === 0) {
    lastScrollY = window.scrollY;
    lastScrollTs = performance.now();
    smoothedSpeedPxPerSec = 0;
    window.addEventListener("scroll", handleSharedScroll, { passive: true });
  }
  velocitySubscriberCount += 1;

  return () => {
    scrollIdleCallbacks.delete(onScrollIdle);
    velocitySubscriberCount = Math.max(0, velocitySubscriberCount - 1);
    if (velocitySubscriberCount === 0) {
      window.removeEventListener("scroll", handleSharedScroll);
      if (scrollIdleTimer !== null) {
        window.clearTimeout(scrollIdleTimer);
        scrollIdleTimer = null;
      }
    }
  };
}

function getScrollSpeedPxPerSec(): number {
  if (typeof performance === "undefined") return 0;
  if (performance.now() - lastScrollTs > 240) return 0;
  return smoothedSpeedPxPerSec;
}

function detectGridLayout(gridEl: HTMLElement): { cols: number; isHorizontalRail: boolean } {
  const style = window.getComputedStyle(gridEl);
  if (style.display === "grid" || style.display === "inline-grid") {
    const tracks = style.gridTemplateColumns.trim();
    if (tracks && tracks !== "none") {
      const count = tracks.split(/\s+/).filter(Boolean).length;
      if (count >= 1) return { cols: count, isHorizontalRail: false };
    }
  }
  if (
    (style.display === "flex" || style.display === "inline-flex") &&
    style.flexDirection.startsWith("row")
  ) {
    if (style.overflowX === "auto" || style.overflowX === "scroll") {
      return { cols: Math.max(1, gridEl.children.length), isHorizontalRail: true };
    }
    const first = gridEl.children[0] as HTMLElement | undefined;
    if (first && first.offsetWidth > 0 && gridEl.clientWidth > 0) {
      return {
        cols: Math.max(1, Math.floor(gridEl.clientWidth / first.offsetWidth)),
        isHorizontalRail: false,
      };
    }
  }
  return { cols: 1, isHorizontalRail: false };
}

/** Inside a scrolling panel (the mini cart) a wide flight would be cut off and add a sideways scrollbar. */
function isInsideScrollPanel(gridEl: HTMLElement): boolean {
  for (let el = gridEl.parentElement; el && el !== document.body; el = el.parentElement) {
    if (/auto|scroll/.test(window.getComputedStyle(el).overflowY)) return true;
  }
  return false;
}

/** What a page last put on its shelf. `replay` is true once the shopper has changed the list. */
export interface ShelfMemory {
  key: string | undefined;
  replay: boolean;
}

interface RevealGridProps extends HTMLAttributes<HTMLDivElement> {
  /** Change this key when filters/tabs/sorts replace the dataset to play the wave again. */
  revealKey?: string;
  /** A ref held by the page, for a grid that is taken down while a new filter loads. */
  memoryRef?: RefObject<ShelfMemory | null>;
  ref?: Ref<HTMLDivElement>;
}

/** Notes the list now on the shelf; true once the shopper has changed it since the page opened. */
function isReplay(memoryRef: RefObject<ShelfMemory | null>, key: string | undefined): boolean {
  const last = memoryRef.current;
  if (!last || last.key !== key) memoryRef.current = { key, replay: last !== null };
  return memoryRef.current?.replay ?? false;
}

/** The sticky header covers this much of the top of the screen: a card under it is not in view yet. */
function coveredTop(gridEl: HTMLElement): number {
  if (isInsideScrollPanel(gridEl)) return 0;
  const header = document.querySelector("header");
  return header && window.getComputedStyle(header).position === "sticky" ? header.offsetHeight : 0;
}

/**
 * Grid whose cards rise into their slots in a soft diagonal wave, once, when they are first scrolled
 * into view (curve in `lib/card-flight.ts`). A card that is up stays up, however often the shopper
 * scrolls past it; only a new `revealKey` plays the wave again. The browser's compositor runs the whole
 * wave alone; the script only does work before and after.
 *
 * - Cards on screen when the page opens are shown at once. Cards are never hidden in SSR HTML or under
 *   `prefers-reduced-motion`.
 * - Uses the Web Animations API with `fill: "backwards"`, so `transform` and `will-change` are gone
 *   once a card is up (hover lift, fly-to-cart and fixed dialogs inside keep working).
 */
export function RevealGrid({
  children,
  className = "",
  revealKey,
  memoryRef,
  ref,
  ...rest
}: RevealGridProps) {
  const internalRef = useRef<HTMLDivElement | null>(null);
  const ownMemoryRef = useRef<ShelfMemory | null>(null);
  const shownKeyRef = useRef<string | undefined>(undefined);
  const openedAtRef = useRef<number | null>(null);
  const seenRef = useRef(new WeakSet<Element>());
  const waitingRef = useRef(new Set<HTMLElement>());
  const risingRef = useRef(new Map<HTMLElement, Animation[]>());
  const observerRef = useRef<IntersectionObserver | null>(null);
  const peekingTimerRef = useRef<number | null>(null);

  const setMergedRef = (node: HTMLDivElement | null) => {
    internalRef.current = node;
    if (typeof ref === "function") {
      ref(node);
    } else if (ref && "current" in ref) {
      ref.current = node;
    }
  };

  /** From here on the card is up for good: nothing watches it any more. */
  const show = useCallback((card: HTMLElement) => {
    card.removeAttribute("data-fly-pending");
    waitingRef.current.delete(card);
    observerRef.current?.unobserve(card);
  }, []);

  /** Back to its plain state, whatever it was doing. */
  const stop = useCallback((card: HTMLElement) => {
    risingRef.current.get(card)?.forEach((animation) => animation.cancel());
    risingRef.current.delete(card);
    card.removeAttribute("data-fly-active");
    card.removeAttribute("data-velvet-sheen");
  }, []);

  const rise = useCallback(
    (cards: HTMLElement[], dir: -1 | 1) => {
      const container = internalRef.current;
      if (!container || cards.length === 0) return;

      const indexByCard = new Map(Array.from(container.children, (child, i) => [child as HTMLElement, i] as const));
      const batch = cards
        .filter((card) => indexByCard.has(card))
        .sort((a, b) => (indexByCard.get(a) ?? 0) - (indexByCard.get(b) ?? 0));
      if (batch.length === 0) return;

      // Every read comes before the first write, so the whole wave costs one layout.
      const { cols, isHorizontalRail } = detectGridLayout(container);
      const isMobile = window.innerWidth < 768;
      const speed = getScrollSpeedPxPerSec();
      const { duration, colGap, rowGap, maxSpread } = velvetTempo(speed, isMobile);
      const keyframes = buildVelvetRise(velvetShape(isMobile, isInsideScrollPanel(container), dir));
      const slots = batch.map((card, i) => (isHorizontalRail ? i : (indexByCard.get(card) ?? 0)));
      const delays = waveStaggerDelays(slots, cols, colGap, rowGap, maxSpread);

      // Tiles further along a sideways rail are off screen: swiping to them must be instant.
      if (isHorizontalRail) for (const card of Array.from(waitingRef.current)) show(card);

      const rising = risingRef.current;
      batch.forEach((card, i) => {
        stop(card);
        show(card);
        card.setAttribute("data-fly-active", "true");
        const lift = card.animate(keyframes, { duration, delay: delays[i], fill: "backwards" });
        const running = [lift];
        if (speed < SHEEN_MAX_SPEED) {
          // Set up together with the rise, so nothing is built in the middle of it.
          card.setAttribute("data-velvet-sheen", "true");
          running.push(
            card.animate(SHEEN_KEYFRAMES, {
              pseudoElement: "::after",
              duration: SHEEN_MS,
              delay: delays[i] + duration * SHEEN_AT,
              easing: "cubic-bezier(0.4, 0, 0.3, 1)",
              fill: "both",
            }),
          );
        }
        rising.set(card, running);

        lift.onfinish = () => card.removeAttribute("data-fly-active");
        void Promise.allSettled(running.map((animation) => animation.finished)).then(() => {
          if (rising.get(card) !== running) return;
          rising.delete(card);
          card.removeAttribute("data-velvet-sheen");
        });
      });
    },
    [show, stop],
  );

  /** Everything up and still, as in the HTML from the server. */
  const settleAll = useCallback(() => {
    observerRef.current?.disconnect();
    observerRef.current = null;
    if (peekingTimerRef.current !== null) window.clearTimeout(peekingTimerRef.current);
    peekingTimerRef.current = null;
    for (const card of Array.from(waitingRef.current)) show(card);
    Array.from(risingRef.current.keys()).forEach(stop);
    seenRef.current = new WeakSet<Element>();
  }, [show, stop]);

  // Safety net after a scroll stops and for cards that only peek in: whatever is on screen rises.
  const riseWaitingInView = useCallback(() => {
    const container = internalRef.current;
    if (!container || waitingRef.current.size === 0) return;
    const top = coveredTop(container);
    const inView: HTMLElement[] = [];
    const besideRail: HTMLElement[] = [];
    for (const card of Array.from(waitingRef.current)) {
      if (!card.isConnected) {
        waitingRef.current.delete(card);
        continue;
      }
      const rect = card.getBoundingClientRect();
      if (rect.top >= window.innerHeight || rect.bottom <= top) continue;
      if (rect.right > 0 && rect.left < window.innerWidth) inView.push(card);
      else besideRail.push(card);
    }
    besideRail.forEach(show);
    rise(inView, scrollDir);
  }, [rise, show]);

  useLayoutEffect(() => {
    const gridEl = internalRef.current;
    if (!gridEl) return;

    if (
      prefersReducedMotion() ||
      typeof IntersectionObserver === "undefined" ||
      typeof Element.prototype.animate !== "function"
    ) {
      settleAll();
      return;
    }

    const replay = isReplay(memoryRef ?? ownMemoryRef, revealKey);
    // A new filter, sort or tab replaces the list: every card counts as new again.
    if (shownKeyRef.current !== revealKey) {
      shownKeyRef.current = revealKey;
      settleAll();
    }

    const fresh = (Array.from(gridEl.children) as HTMLElement[]).filter((card) => !seenRef.current.has(card));
    if (fresh.length === 0) return;

    const isOpening = openedAtRef.current === null && !replay;
    openedAtRef.current ??= isOpening ? performance.now() : -Infinity;

    const top = coveredTop(gridEl);
    observerRef.current ??= new IntersectionObserver(
      (entries) => {
        const opening = performance.now() - (openedAtRef.current ?? 0) < OPENING_MS;
        const entering: HTMLElement[] = [];
        for (const { target, isIntersecting, intersectionRatio } of entries) {
          const card = target as HTMLElement;
          if (!isIntersecting || !waitingRef.current.has(card)) continue;
          if (opening) {
            show(card);
          } else if (intersectionRatio >= RISE_VISIBLE_SHARE) {
            entering.push(card);
          } else {
            peekingTimerRef.current ??= window.setTimeout(() => {
              peekingTimerRef.current = null;
              riseWaitingInView();
            }, PEEKING_WAIT_MS);
          }
        }
        rise(entering, scrollDir);
      },
      { rootMargin: `-${top}px 0px 0px 0px`, threshold: [0, RISE_VISIBLE_SHARE] },
    );

    const { isHorizontalRail } = detectGridLayout(gridEl);
    const inView: HTMLElement[] = [];
    const offScreen: HTMLElement[] = [];
    for (const card of fresh) {
      seenRef.current.add(card);
      const rect = card.getBoundingClientRect();
      if (rect.top >= window.innerHeight - 16 || rect.bottom <= top) offScreen.push(card);
      // Off to the side of a rail that is already on screen: stays visible, so swiping is instant.
      else if (!isHorizontalRail || (rect.right > 0 && rect.left < window.innerWidth)) inView.push(card);
    }
    // Before paint and off screen, so the hiding is never seen.
    for (const card of offScreen) {
      card.setAttribute("data-fly-pending", "true");
      waitingRef.current.add(card);
      observerRef.current.observe(card);
    }
    // A new list did not come in with the scroll, so it always rises from below.
    if (!isOpening) rise(inView, 1);
  });

  useEffect(() => {
    const unsubscribe = subscribeScrollVelocity(riseWaitingInView);
    return () => {
      unsubscribe();
      // React runs effects twice in development: the second run picks the cards up again.
      settleAll();
      openedAtRef.current = null;
    };
  }, [riseWaitingInView, settleAll]);

  return (
    <div ref={setMergedRef} className={`sf-reveal-grid ${className}`.trim()} {...rest}>
      {children}
    </div>
  );
}
