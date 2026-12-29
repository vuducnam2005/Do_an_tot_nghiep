import type { MouseEvent } from "react";
import { burstBlossoms } from "./blossom-bursts";
import { prefersReducedMotion } from "./glow-sprites";

const RIPPLE_PX = 168;
const TAP_PETALS = 6;

function centreOf(element: HTMLElement) {
  const box = element.getBoundingClientRect();
  return { x: box.left + box.width / 2, y: box.top + box.height / 2 };
}

/** A gold wave opens at (x, y) in the viewport and six blossoms fly out of it. */
function bloom(host: HTMLElement | null, x: number, y: number) {
  const origin = host?.getBoundingClientRect();
  const wave = document.createElement("span");
  wave.setAttribute("aria-hidden", "true");
  wave.className = host ? "sf-tap-ripple" : "sf-tap-ripple sf-tap-ripple-free";
  wave.style.left = `${x - (origin?.left ?? 0) - RIPPLE_PX / 2}px`;
  wave.style.top = `${y - (origin?.top ?? 0) - RIPPLE_PX / 2}px`;
  wave.style.width = wave.style.height = `${RIPPLE_PX}px`;
  (host ?? document.body).append(wave);
  wave.animate(
    [
      { transform: "scale(0.08)", opacity: 0.95 },
      { transform: "scale(1)", opacity: 0 },
    ],
    { duration: 620, easing: "cubic-bezier(0.22, 1, 0.36, 1)" },
  ).onfinish = () => wave.remove();
  burstBlossoms({ x, y, count: TAP_PETALS, style: "open" });
}

/**
 * Light wave from the tapped point. Inside a card it is drawn on the card rather than the button,
 * because the add button is swapped for the quantity stepper as soon as the item is in the cart.
 * Pass `null` when there is no card to hold it.
 */
export function emitTapRipple(card: HTMLElement | null, event: MouseEvent<HTMLElement>) {
  if (prefersReducedMotion()) return;
  // Keyboard clicks report no pointer position; start from the middle of the button.
  const fromPointer = event.clientX > 0 || event.clientY > 0;
  const { x, y } = fromPointer ? { x: event.clientX, y: event.clientY } : centreOf(event.currentTarget);
  bloom(card, x, y);
}

/** The same wave for code that only knows which button was used. */
export function emitTapRippleFrom(button: HTMLElement | null | undefined) {
  if (!button || prefersReducedMotion()) return;
  const { x, y } = centreOf(button);
  bloom(null, x, y);
}
