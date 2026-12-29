"use client";

import { useEffect, useRef, useState } from "react";
import { GOAT_SIZES, createGoatPainter, type GoatPainter, type GoatSize } from "@/lib/goat-painter";
import { goatLandings, goatLeaps, goatPath, goatPose, goatRoutine } from "@/lib/goat-routine";
import { panAtX, playSpringLanternWindChime, primeSoundEngine } from "@/lib/sound-effects";
import { useReducedMotion } from "./use-reduced-motion";

const STILL_SRC = "/images/tet-scene/goat.webp";
const WIDE = "(min-width: 1024px)";
/** How long the gold dust of a landing stays in the air. */
const DUST_SECONDS = 0.6;

function wantsLittleData(): boolean {
  const { connection } = navigator as Navigator & { connection?: { saveData?: boolean } };
  return connection?.saveData === true;
}

/**
 * The goat of the year, bounding all over the lucky envelope stage. Its poses were drawn ahead of time and
 * lie ready on the graphics chip; the browser moves it on the compositor and picks the pose from the same
 * clock. It runs behind the envelopes and the texts. With reduced motion, data saving or without WebGL a
 * still picture stands there instead.
 */
export function TetLuckyGoat() {
  const groundRef = useRef<HTMLDivElement | null>(null);
  const runnerRef = useRef<HTMLDivElement | null>(null);
  const bodyRef = useRef<HTMLDivElement | null>(null);
  const shadowRef = useRef<HTMLSpanElement | null>(null);
  const [cannotRun, setCannotRun] = useState(wantsLittleData);
  const reducedMotion = useReducedMotion();
  const still = reducedMotion || cannotRun;

  useEffect(() => {
    const [ground, runner, body, shadow] = [groundRef, runnerRef, bodyRef, shadowRef].map((ref) => ref.current);
    if (still || !ground || !runner || !body || !shadow) return;

    const wide = window.matchMedia(WIDE);
    const size: GoatSize = wide.matches ? "l" : "s";
    const canvas = document.createElement("canvas");
    Object.assign(canvas, GOAT_SIZES[size]);
    body.append(canvas);

    const abort = new AbortController();
    let painter: GoatPainter | null = null;
    let routine = goatRoutine(wide.matches);
    let moves: Animation[] = [];
    let dust: HTMLElement[] = [];
    let began = 0;
    let request = 0;
    let shown = "";

    const show = () => {
      const now = Number(document.timeline.currentTime ?? 0);
      const { pose, next, mix } = goatPose(routine, (Math.max(0, now - began) / 1000) % routine.seconds);
      const wanted = `${pose} ${next} ${mix.toFixed(2)}`;
      if (wanted !== shown) painter?.show(pose, next, mix);
      shown = wanted;
      request = window.requestAnimationFrame(show);
    };

    const rest = () => {
      moves.forEach((move) => move.cancel());
      dust.forEach((puff) => puff.remove());
    };
    const setOff = () => {
      rest();
      routine = goatRoutine(wide.matches);
      const timing = { duration: routine.seconds * 1000, iterations: Infinity };
      const landings = goatLandings(routine);
      dust = landings.map(() => Object.assign(document.createElement("span"), { className: "lixi-goat-dust" }));
      ground.prepend(...dust);
      moves = [
        runner.animate(goatPath(routine), timing),
        body.animate(goatLeaps(routine, { transform: "translateY(0)" }, { transform: "translateY(-29%)" }), timing),
        shadow.animate(
          goatLeaps(routine, { transform: "scale(1)", opacity: 1 }, { transform: "scale(0.66)", opacity: 0.4 }),
          timing,
        ),
        ...landings.map(({ offset, transform }, i) =>
          dust[i].animate(
            [
              { offset: 0, opacity: 0, transform: `${transform} scale(0.35, 0.3)` },
              { offset, opacity: 0, transform: `${transform} scale(0.35, 0.3)`, easing: "step-start" },
              { offset: offset + 0.00001, opacity: 1, transform: `${transform} scale(0.35, 0.3)`, easing: "cubic-bezier(0.16, 0.8, 0.4, 1)" },
              { offset: Math.min(1, offset + DUST_SECONDS / routine.seconds), opacity: 0, transform: `${transform} scale(1.15, 1)` },
              { offset: 1, opacity: 0, transform: `${transform} scale(1.15, 1)` },
            ],
            timing,
          ),
        ),
      ];
      began = Number(document.timeline.currentTime ?? 0);
      moves.forEach((move) => {
        move.startTime = began;
      });
      runner.style.visibility = "visible";
    };

    createGoatPainter(canvas, size, abort.signal)
      .then((ready) => {
        painter = ready;
        if (abort.signal.aborted) {
          ready.free();
          return;
        }
        setOff();
        show();
        wide.addEventListener("change", setOff);
      })
      .catch(() => {
        if (!abort.signal.aborted) setCannotRun(true);
      });
    const lost = () => setCannotRun(true);
    canvas.addEventListener("webglcontextlost", lost);

    return () => {
      abort.abort();
      window.cancelAnimationFrame(request);
      wide.removeEventListener("change", setOff);
      canvas.removeEventListener("webglcontextlost", lost);
      rest();
      painter?.free();
      canvas.remove();
    };
  }, [still]);

  /** A tap rings the bell on its neck. */
  const ringBell = () => {
    const box = bodyRef.current?.getBoundingClientRect();
    if (!box) return;
    primeSoundEngine();
    playSpringLanternWindChime(panAtX(box.left + box.width / 2));
  };

  return (
    <div ref={groundRef} data-testid="sf-lucky-goat" aria-hidden="true" className="lixi-goat">
      {still ? (
        <img src={STILL_SRC} alt="" width={720} height={720} decoding="async" onClick={ringBell} className="lixi-goat-still" />
      ) : (
        <div ref={runnerRef} className="lixi-goat-runner" onClick={ringBell}>
          <span ref={shadowRef} className="lixi-goat-shadow" />
          <div ref={bodyRef} className="lixi-goat-body" />
        </div>
      )}
    </div>
  );
}
