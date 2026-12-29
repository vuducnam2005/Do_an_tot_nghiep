"use client";

import { useCallback, useEffect, useLayoutEffect, useRef, type HTMLAttributes, type Ref } from "react";
import { usePathname } from "next/navigation";
import { buildFlight, flightTempo, launchDrop, launchReach, lineUp, sideOf, TOUCHDOWN } from "@/lib/card-flight";
import { prefersReducedMotion } from "@/lib/glow-sprites";
import { splashRow } from "@/lib/liquid-splash";

/** Longest wait between the first and the last card of a line that takes off together. */
const MAX_SPREAD_MS = 620;
/** A card takes off once this much of it shows: early, so a scroll does not run into empty rows. */
const TAKEOFF_VISIBLE_SHARE = 0.15;
/** On a slow scroll a card that only peeks in takes off after this long anyway. */
const PEEKING_WAIT_MS = 240;
/** Longest a row waits for the row before it to take off, so rows follow each other in one line. */
const MAX_QUEUE_MS = 260;
/** Above this scroll speed the water splash is left out. */
const SPLASH_MAX_SPEED = 1600;
/** The splashes of a row are built this long before its first card touches down. */
const SPLASH_LEAD_MS = 60;
/** Wider cards lean and turn less: the same angle moves their ends much further. */
const FULL_LEAN_CARD_WIDTH = 320;
const LEAN_DEG = 12;
const TURN_DEG = 38;

/** When the last card that took off anywhere on the page has left its place at the edge free. */
let lineFreeAt = 0;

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

interface RevealGridProps extends HTMLAttributes<HTMLDivElement> {
  /** Change this key when filters/tabs/sorts replace the dataset to replay lateral fly-in cleanly. */
  revealKey?: string;
  ref?: Ref<HTMLDivElement>;
}

/** The sticky header covers this much of the top of the screen: a card under it is not in view yet. */
function coveredTop(gridEl: HTMLElement): number {
  if (isInsideScrollPanel(gridEl)) return 0;
  const header = document.querySelector("header");
  return header && window.getComputedStyle(header).position === "sticky" ? header.offsetHeight : 0;
}

/**
 * Grid whose cards fly in from both screen edges in one line, small to full size, every time they are
 * scrolled into view, downwards or upwards (path in `lib/card-flight.ts`). Once a row has taken off,
 * the browser's compositor flies it alone; the script only does work before and after.
 *
 * A card is waiting (hidden, always off screen), flying, or landed. Leaving the screen makes a landed
 * card wait again.
 * - Cards are never hidden in SSR HTML or under `prefers-reduced-motion`.
 * - Uses the Web Animations API with `fill: "backwards"`, so `transform` and `will-change` are gone
 *   once a card has landed (hover lift, fly-to-cart and fixed dialogs inside keep working).
 */
export function RevealGrid({
  children,
  className = "",
  revealKey,
  ref,
  ...rest
}: RevealGridProps) {
  const pathname = usePathname();
  const flyEnabled = pathname === "/";
  const internalRef = useRef<HTMLDivElement | null>(null);
  const seenRef = useRef(new WeakSet<Element>());
  const waitingRef = useRef(new Set<HTMLElement>());
  const flyingRef = useRef(new Map<HTMLElement, Animation>());
  const observerRef = useRef<IntersectionObserver | null>(null);
  const peekingTimerRef = useRef<number | null>(null);
  const prevRevealKeyRef = useRef<string | undefined>(revealKey);

  const setMergedRef = (node: HTMLDivElement | null) => {
    internalRef.current = node;
    if (typeof ref === "function") {
      ref(node);
    } else if (ref && "current" in ref) {
      ref.current = node;
    }
  };

  const show = useCallback((card: HTMLElement) => {
    card.removeAttribute("data-fly-pending");
    waitingRef.current.delete(card);
  }, []);

  // Set before paint for new cards and off screen for landed ones, so hiding is never seen.
  const wait = useCallback((card: HTMLElement) => {
    card.setAttribute("data-fly-pending", "true");
    waitingRef.current.add(card);
  }, []);

  const fly = useCallback(
    (cards: HTMLElement[]) => {
      const container = internalRef.current;
      if (!container || cards.length === 0) return;

      const indexByCard = new Map(Array.from(container.children, (child, i) => [child as HTMLElement, i] as const));
      const batch = cards
        .filter((card) => indexByCard.has(card))
        .sort((a, b) => (indexByCard.get(a) ?? 0) - (indexByCard.get(b) ?? 0));
      if (batch.length === 0) return;

      const layout = detectGridLayout(container);
      const isRail = layout.isHorizontalRail;
      const cols = isRail ? batch.length : layout.cols;
      const inPanel = isInsideScrollPanel(container);
      const viewportWidth = window.innerWidth;
      const isMobileViewport = viewportWidth < 768;
      const speed = getScrollSpeedPxPerSec();
      const rawTempo = flightTempo(speed);
      const duration = isMobileViewport ? Math.min(210, rawTempo.duration) : rawTempo.duration;
      const gap = isMobileViewport ? Math.min(28, rawTempo.gap) : rawTempo.gap;
      const splashes = !isMobileViewport && !inPanel && speed < SPLASH_MAX_SPEED;

      // Every read comes before the first write, so the whole batch costs one layout.
      const slots = batch.map((card, i) => {
        const rect = card.getBoundingClientRect();
        const index = isRail ? i : (indexByCard.get(card) ?? 0);
        return {
          row: Math.floor(index / cols),
          col: index % cols,
          centerX: rect.left + rect.width / 2,
          centerY: rect.top + rect.height / 2,
          width: rect.width,
        };
      });
      const viewTop = coveredTop(container);
      const viewBottom = window.innerHeight;

      const now = performance.now();
      const queue = isMobileViewport || inPanel ? 0 : Math.round(Math.min(MAX_QUEUE_MS, Math.max(0, lineFreeAt - now)));
      const spreadLimit = isMobileViewport ? 110 : MAX_SPREAD_MS;
      const delays = lineUp(slots, cols, gap, scrollDir, spreadLimit).map((delay) => delay + queue);
      if (!inPanel && !isMobileViewport) lineFreeAt = now + Math.max(...delays) + gap;

      // Tiles further along a sideways rail are off screen: swiping to them must be instant.
      if (isRail) for (const card of Array.from(waitingRef.current)) show(card);

      const sides = slots.map((slot) => sideOf(slot.col, slot.row, cols));
      const flights = batch.map((card, i) => {
        const slot = slots[i];
        const narrowness = Math.min(1, FULL_LEAN_CARD_WIDTH / Math.max(1, slot.width));
        const flight = isMobileViewport
          ? [
              { opacity: 0.01, transform: "translate3d(0px, 14px, 0px) scale(0.98)" },
              { opacity: 1, transform: "translate3d(0px, 0px, 0px) scale(1)" },
            ]
          : buildFlight({
              // In a panel always from the left: overflow on that side never becomes scrollable.
              dx: inPanel ? -56 : launchReach(sides[i], slot, viewportWidth),
              // A rail and a panel clip above and below, so their cards only travel sideways.
              dy: isRail || inPanel ? 0 : launchDrop(slot.centerY, scrollDir * 60, viewTop, viewBottom),
              lean: LEAN_DEG * narrowness,
              turn: TURN_DEG * narrowness,
            });

        flyingRef.current.get(card)?.cancel();
        show(card);
        card.setAttribute("data-fly-active", "true");
        const anim = card.animate(flight, { duration, delay: delays[i], fill: "backwards" });
        flyingRef.current.set(card, anim);
        return anim;
      });
      const isFlying = (i: number) => flyingRef.current.get(batch[i]) === flights[i];

      // The row gives its layers back together: card by card, each one would repaint under the others.
      void Promise.allSettled(flights.map((anim) => anim.finished)).then(() => {
        const landed = batch.filter((_, i) => isFlying(i));
        for (const card of landed) {
          flyingRef.current.delete(card);
          card.removeAttribute("data-fly-active");
          // The observer was ignored in flight. Observing afresh reports where the card is now, in
          // case it was scrolled away meanwhile.
          observerRef.current?.unobserve(card);
          observerRef.current?.observe(card);
        }
      });

      if (splashes) {
        const untilSplash = Math.min(...delays) + duration * TOUCHDOWN - SPLASH_LEAD_MS;
        window.setTimeout(() => {
          if (getScrollSpeedPxPerSec() >= SPLASH_MAX_SPEED) return;
          splashRow(
            container,
            batch.flatMap((card, i) =>
              isFlying(i)
                ? [{ card, heading: sides[i] < 0 ? 1 : -1, inMs: delays[i] + duration * TOUCHDOWN - untilSplash }]
                : [],
            ),
          );
        }, untilSplash);
      }
    },
    [show],
  );

  // Safety net after a scroll stops and for cards that only peek in: whatever is on screen takes off.
  const flyWaitingInView = useCallback(() => {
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
    fly(inView);
  }, [fly, show]);

  useLayoutEffect(() => {
    const gridEl = internalRef.current;
    if (!gridEl) return;

    if (
      !flyEnabled ||
      prefersReducedMotion() ||
      typeof IntersectionObserver === "undefined" ||
      typeof Element.prototype.animate !== "function"
    ) {
      observerRef.current?.disconnect();
      observerRef.current = null;
      if (peekingTimerRef.current !== null) {
        window.clearTimeout(peekingTimerRef.current);
        peekingTimerRef.current = null;
      }
      for (const card of Array.from(waitingRef.current)) show(card);
      for (const [card, anim] of Array.from(flyingRef.current.entries())) {
        anim.cancel();
        card.removeAttribute("data-fly-active");
      }
      flyingRef.current.clear();
      for (const child of Array.from(gridEl.children) as HTMLElement[]) {
        child.removeAttribute("data-fly-pending");
        child.removeAttribute("data-fly-active");
      }
      seenRef.current = new WeakSet<Element>();
      return;
    }

    // A new filter, sort or tab replaces the list: every card counts as new again.
    if (prevRevealKeyRef.current !== revealKey) {
      prevRevealKeyRef.current = revealKey;
      observerRef.current?.disconnect();
      observerRef.current = null;
      for (const card of Array.from(waitingRef.current)) show(card);
      seenRef.current = new WeakSet<Element>();
    }

    const fresh = (Array.from(gridEl.children) as HTMLElement[]).filter((card) => !seenRef.current.has(card));
    if (fresh.length === 0) return;

    const top = coveredTop(gridEl);
    const inPanel = isInsideScrollPanel(gridEl);
    observerRef.current ??= new IntersectionObserver(
      (entries) => {
        // Only values the observer brings along: reading the layout here, between the writes, would
        // lay the page out again for every card that leaves.
        const entering: HTMLElement[] = [];
        for (const { target: element, isIntersecting, intersectionRatio, boundingClientRect: rect, rootBounds } of entries) {
          const target = element as HTMLElement;
          if (flyingRef.current.has(target)) continue;
          if (!isIntersecting) {
            // On mobile touch scroll, keep already-revealed cards visible so upward thumb flicks never flash empty gaps.
            if (window.innerWidth < 768) continue;
            // Off to the side of a rail does not count as leaving, and a panel stays calm.
            const isAboveOrBelow =
              rect.bottom <= (rootBounds?.top ?? top) || rect.top >= (rootBounds?.bottom ?? window.innerHeight);
            if (isAboveOrBelow && !inPanel) wait(target);
          } else if (!waitingRef.current.has(target)) {
            continue;
          } else if (intersectionRatio >= TAKEOFF_VISIBLE_SHARE) {
            entering.push(target);
          } else {
            peekingTimerRef.current ??= window.setTimeout(() => {
              peekingTimerRef.current = null;
              flyWaitingInView();
            }, PEEKING_WAIT_MS);
          }
        }
        fly(entering);
      },
      { rootMargin: `-${top}px 0px 0px 0px`, threshold: [0, 0.01, TAKEOFF_VISIBLE_SHARE] },
    );

    const { isHorizontalRail } = detectGridLayout(gridEl);
    const inView: HTMLElement[] = [];
    const offScreen: HTMLElement[] = [];
    for (const card of fresh) {
      seenRef.current.add(card);
      const rect = card.getBoundingClientRect();
      if (rect.top >= window.innerHeight - 12 || rect.bottom <= top) offScreen.push(card);
      // Off to the side of a rail that is already on screen: stays visible, so swiping is instant.
      else if (!isHorizontalRail || (rect.right > 0 && rect.left < window.innerWidth)) inView.push(card);
      observerRef.current.observe(card);
    }
    offScreen.forEach(wait);
    fly(inView);
  });

  useEffect(() => {
    if (!flyEnabled) return;
    const waiting = waitingRef.current;
    const flying = flyingRef.current;
    const unsubscribe = subscribeScrollVelocity(flyWaitingInView);

    return () => {
      unsubscribe();
      if (peekingTimerRef.current !== null) window.clearTimeout(peekingTimerRef.current);
      peekingTimerRef.current = null;
      observerRef.current?.disconnect();
      observerRef.current = null;
      for (const card of Array.from(waiting)) card.removeAttribute("data-fly-pending");
      waiting.clear();
      for (const [card, anim] of Array.from(flying.entries())) {
        anim.cancel();
        card.removeAttribute("data-fly-active");
      }
      flying.clear();
      // React runs effects twice in development: let the second run pick the cards up again.
      seenRef.current = new WeakSet<Element>();
    };
  }, [flyEnabled, flyWaitingInView]);

  return (
    <div
      ref={setMergedRef}
      className={flyEnabled ? `sf-reveal-grid ${className}`.trim() : className}
      {...rest}
    >
      {children}
    </div>
  );
}
