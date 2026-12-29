"use client";

import { useEffect, useRef, useState, type AnimationEvent } from "react";
import { isPageInSight, watchPageInSight } from "@/lib/page-in-sight";
import { countdownToNewYear, twoDigits, type NewYearCountdown } from "@/lib/tet-lunar-new-year";
import { setLixiStageOpen } from "@/lib/tet-lixi";
import { useCelebration } from "./celebration-fireworks-provider";
import { useReducedMotion } from "./use-reduced-motion";

const UNITS = [
  { key: "days", label: "Ngày" },
  { key: "hours", label: "Giờ" },
  { key: "minutes", label: "Phút" },
  { key: "seconds", label: "Giây" },
] as const;

/** `null` until the page runs in the browser, so server and client render the same first frame. */
function useNewYearCountdown(): NewYearCountdown | null {
  const [left, setLeft] = useState<NewYearCountdown | null>(null);

  useEffect(() => {
    let timer = 0;
    // Each tick is aimed at the next full second, so the flaps never drift or skip.
    const tick = () => {
      const now = Date.now();
      setLeft(countdownToNewYear(now));
      timer = window.setTimeout(tick, 1000 - (now % 1000) + 8);
    };
    const syncRunning = () => {
      window.clearTimeout(timer);
      if (isPageInSight()) timer = window.setTimeout(tick, 0);
    };
    syncRunning();
    const stopWatching = watchPageInSight(syncRunning);
    return () => {
      window.clearTimeout(timer);
      stopWatching();
    };
  }, []);

  return left;
}

/**
 * One split-flap box. The top leaf folds down with the old digits, then the bottom leaf opens. Both
 * leaves are taken away once they lie flat, so a box at rest costs nothing to draw.
 */
function FlipBox({ value, label, still }: { value: string; label: string; still: boolean }) {
  const [shown, setShown] = useState({ now: value, before: value });
  if (shown.now !== value) setShown({ now: value, before: shown.now });
  const turned = !still && shown.now !== shown.before;
  const settle = (event: AnimationEvent) => {
    if (event.animationName === "tet-flip-open") setShown(({ now }) => ({ now, before: now }));
  };

  return (
    <div className="tet-flip-unit">
      <div className="tet-flip-box">
        <span className="tet-flip-half tet-flip-top">
          <b>{shown.now}</b>
        </span>
        <span className="tet-flip-half tet-flip-bottom">
          <b>{turned ? shown.before : shown.now}</b>
        </span>
        {turned ? (
          <span key={shown.now} className="contents" onAnimationEnd={settle}>
            <span className="tet-flip-half tet-flip-top tet-flip-fold">
              <b>{shown.before}</b>
            </span>
            <span className="tet-flip-half tet-flip-bottom tet-flip-open">
              <b>{shown.now}</b>
            </span>
          </span>
        ) : null}
        <span className="tet-flip-hinge" />
      </div>
      <span className="tet-flip-label">{label}</span>
    </div>
  );
}

/** Lacquer split-flap clock counting down to the first minute of the Dinh Mui year. */
export function Tet3DFlipCountdown() {
  const left = useNewYearCountdown();
  const { fireGrandFireworks, fireTetFireworks } = useCelebration();
  const reducedMotion = useReducedMotion();
  const wasWaitingRef = useRef(false);
  const arrived = left?.arrived ?? false;

  // Only for customers who are watching when the clock reaches zero.
  useEffect(() => {
    if (left && !left.arrived) wasWaitingRef.current = true;
    if (arrived && wasWaitingRef.current) {
      wasWaitingRef.current = false;
      fireGrandFireworks();
    }
  }, [left, arrived, fireGrandFireworks]);

  return (
    <section
      aria-labelledby="sf-tet-countdown-title"
      data-testid="sf-tet-countdown"
      className="tet-countdown"
    >
      <div className="tet-countdown-text">
        <p className="tet-countdown-kicker">{arrived ? "Mùng 1 Tết Đinh Mùi đã về" : "Đếm ngược Giao thừa"}</p>
        <h2 id="sf-tet-countdown-title" className="tet-countdown-title">
          {arrived ? "Chúc Mừng Năm Mới Đinh Mùi 2027" : "Chờ đón Xuân Đinh Mùi 2027"}
        </h2>
        <p className="tet-countdown-note">
          {arrived
            ? "Chúc cả nhà năm mới an khang, buôn may bán đắt, lộc về đầy cửa."
            : "Mùng 1 Tết là thứ Bảy, 06/02/2027. Sắm Tết sớm để kịp mâm cỗ tất niên."}
        </p>
      </div>

      {arrived ? (
        <div className="flex flex-wrap items-center justify-center gap-2.5">
          <button type="button" onClick={() => setLixiStageOpen(true)} className="tet-gold-button">
            🧧 Hái Lộc 3D
          </button>
          <button type="button" onClick={() => fireTetFireworks("salute")} className="tet-ghost-button">
            🎆 Bắn pháo hoa
          </button>
        </div>
      ) : (
        <div
          role="timer"
          aria-label={
            left
              ? `Còn ${left.days} ngày ${left.hours} giờ ${left.minutes} phút đến Giao thừa Đinh Mùi 2027`
              : "Đang tính thời gian đến Giao thừa Đinh Mùi 2027"
          }
          className="tet-flip-row"
        >
          <div aria-hidden="true" className="contents">
            {UNITS.map(({ key, label }) => (
              <FlipBox
                key={key}
                label={label}
                value={left ? twoDigits(left[key]) : "--"}
                still={reducedMotion || !left}
              />
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
