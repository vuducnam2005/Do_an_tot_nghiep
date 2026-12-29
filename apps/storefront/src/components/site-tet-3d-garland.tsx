"use client";

import { useEffect, useRef, type CSSProperties } from "react";
import { burstBlossoms } from "@/lib/blossom-bursts";
import { panAtX, playSpringLanternWindChime } from "@/lib/sound-effects";
import { useReducedMotion } from "./use-reduced-motion";

/** The lanterns tuck away once the page has moved this far, so they never hang over the shelves. */
/** Over the home banner the lanterns may stay a little; over the ribbon strip they leave with it. */
const TUCK_AFTER_PX = 90;
const TUCK_WITH_STRIP_PX = 8;
const TOUCH_COOLDOWN_MS = 800;
const RIBS = [0, 1, 2, 3, 4, 5];
const PETALS = [0, 72, 144, 216, 288];

const SIDES = [
  { side: "left", word: "Phúc", flower: "dao" },
  { side: "right", word: "Lộc", flower: "mai" },
] as const;

const BRANCH_FLOWERS = [
  { x: 30, y: 19, r: 9 },
  { x: 53, y: 12, r: 7 },
  { x: 70, y: 28, r: 10 },
  { x: 93, y: 15, r: 7.5 },
  { x: 104, y: 35, r: 8 },
  { x: 48, y: 36, r: 6.5 },
] as const;

function BlossomBranch({ flower }: { flower: "mai" | "dao" }) {
  const petal = flower === "mai" ? "#FACC15" : "#FB7185";
  const light = flower === "mai" ? "#FEF3A0" : "#FFE4E6";
  const heart = flower === "mai" ? "#C2410C" : "#BE123C";
  return (
    <svg viewBox="0 0 124 54" fill="none" className="tet-garland-branch" aria-hidden="true">
      <path d="M-4 4C22 8 44 20 70 22c20 2 34 10 50 9" stroke="#6B3410" strokeWidth="3.4" strokeLinecap="round" />
      <path d="M34 13c6 10 9 18 18 25M72 22c8-4 14-7 23-9" stroke="#7C4418" strokeWidth="2" strokeLinecap="round" />
      <path d="M14 8c4-5 8-6 11-6M84 25c5 4 7 8 7 13" stroke="#4D9A3A" strokeWidth="2.2" strokeLinecap="round" />
      {BRANCH_FLOWERS.map(({ x, y, r }) => (
        <g key={x} transform={`translate(${x} ${y})`}>
          {PETALS.map((deg) => (
            <g key={deg} transform={`rotate(${deg})`}>
              <ellipse cy={-r * 0.62} rx={r * 0.5} ry={r * 0.6} fill={petal} />
              <ellipse cx={-r * 0.12} cy={-r * 0.8} rx={r * 0.22} ry={r * 0.3} fill={light} opacity="0.85" />
            </g>
          ))}
          <circle r={r * 0.24} fill={heart} />
          <circle r={r * 0.11} fill="#FFFBEB" />
        </g>
      ))}
    </svg>
  );
}

function SilkLantern({ side, word, flower }: (typeof SIDES)[number]) {
  const swingRef = useRef<HTMLDivElement | null>(null);
  const bodyRef = useRef<HTMLSpanElement | null>(null);
  const touchedAtRef = useRef(-Infinity);
  const reducedMotion = useReducedMotion();

  /** One flick: the lantern swings out like a spring, sheds five blossoms and chimes on its side. */
  const flick = () => {
    const now = performance.now();
    const swing = swingRef.current;
    const body = bodyRef.current?.getBoundingClientRect();
    if (reducedMotion || !swing || !body || now - touchedAtRef.current < TOUCH_COOLDOWN_MS) return;
    touchedAtRef.current = now;
    const away = side === "left" ? -1 : 1;
    const lean = [0, 17, -12, 8.5, -5.5, 3, -1.4, 0];
    swing.animate(
      lean.map((deg, i) => ({
        transform: `rotateZ(${deg * away}deg) rotateY(${deg * -2.4 * away}deg)`,
        easing: i < lean.length - 1 ? "cubic-bezier(0.37, 0, 0.63, 1)" : undefined,
      })),
      { duration: 2600 },
    );
    const x = body.left + body.width / 2;
    burstBlossoms({ x, y: body.top + body.height * 0.8, count: 5, style: "shed", flower });
    playSpringLanternWindChime(panAtX(x));
  };

  return (
    <div className="tet-lantern-sway">
      <div ref={swingRef} className="tet-lantern-swing">
        <span className="tet-lantern-cord" />
        <span className="tet-lantern-cap" />
        <span
          ref={bodyRef}
          data-testid={`sf-tet-lantern-${side}`}
          className="tet-lantern-body"
          onPointerEnter={flick}
          onPointerDown={flick}
        >
          <span className="tet-lantern-glow" />
          <span className="tet-lantern-ribs">
            {RIBS.map((i) => (
              <span key={i} style={{ "--rib": i } as CSSProperties} />
            ))}
          </span>
          <span className="tet-lantern-word">{word}</span>
        </span>
        <span className="tet-lantern-cap" />
        <span className="tet-lantern-tassel">
          <i />
          <i />
          <i />
        </span>
      </div>
    </div>
  );
}

/**
 * A peach branch with the "Phúc" lantern on the left and an apricot branch with "Lộc" on the right,
 * hanging from the header. `roomy` pages have a banner under the corners; the others get a smaller
 * pair that stays inside the ribbon strip. Pages without the strip have text right there, so they
 * only get lanterns on screens with empty margins. Only the lantern bodies take the pointer.
 */
export function SiteTet3DGarland({ roomy, hangsOverStrip }: { roomy: boolean; hangsOverStrip: boolean }) {
  const rootRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const root = rootRef.current;
    if (!root) return;
    const mark = (name: "tucked" | "resting", value: boolean) => {
      if (root.dataset[name] !== String(value)) root.dataset[name] = String(value);
    };
    const sync = () => {
      const limit = roomy && window.innerWidth >= 768 ? TUCK_AFTER_PX : TUCK_WITH_STRIP_PX;
      mark("tucked", window.scrollY > limit);
      mark("resting", document.visibilityState !== "visible");
    };
    sync();
    window.addEventListener("scroll", sync, { passive: true });
    document.addEventListener("visibilitychange", sync);
    return () => {
      window.removeEventListener("scroll", sync);
      document.removeEventListener("visibilitychange", sync);
    };
  }, [roomy]);

  return (
    <div
      ref={rootRef}
      aria-hidden="true"
      data-testid="sf-tet-garland"
      // Drops into view once the page runs, so shoppers in another mode never see it flash by.
      data-tucked="true"
      data-size={roomy ? "large" : "small"}
      className={`tet-garland ${hangsOverStrip ? "" : "tet-garland-margins-only"}`}
    >
      {SIDES.map((item) => (
        <div key={item.side} className={`tet-garland-corner tet-garland-${item.side}`}>
          <BlossomBranch flower={item.flower} />
          <SilkLantern {...item} />
        </div>
      ))}
    </div>
  );
}
