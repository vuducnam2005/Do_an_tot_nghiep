"use client";

import { useEffect, useRef, type CSSProperties } from "react";
import { BackdropFirework } from "./backdrop-firework";

// Fixed positions so the server and the browser render the same markup.
const MOTES = Array.from({ length: 14 }, (_, i) => ({
  left: `${(i * 37 + 5) % 97}%`,
  top: `${(i * 53 + 11) % 94}%`,
  size: 6 + (i % 4) * 4,
  duration: `${17 + (i % 5) * 3}s`,
  delay: `${-i * 2.3}s`,
}));

type SceneStyle = CSSProperties & Record<`--${string}`, string>;

/** Golden clouds, the near ones larger and quicker. The first two are the ones phones show. */
const CLOUDS: SceneStyle[] = [
  { "--w": "clamp(190px, 24vw, 380px)", "--t": "118s", "--wait": "-34s", top: "24%" },
  { "--w": "clamp(130px, 15vw, 230px)", "--t": "172s", "--wait": "-121s", top: "43%" },
  { "--w": "clamp(150px, 18vw, 290px)", "--t": "146s", "--wait": "-97s", top: "60%" },
];

/** Swallows bring the spring: they cross in small groups, then leave the sky empty for a while. */
const SWALLOWS: SceneStyle[] = [
  { "--w": "74px", "--wait": "-3s", "--rise": "-9vh", top: "38%" },
  { "--w": "50px", "--wait": "-1.9s", "--rise": "-12vh", top: "33%" },
  { "--w": "58px", "--wait": "-19s", "--rise": "7vh", top: "26%" },
];

/** The painted Tet landscape in front of the page's base colour. The hills themselves are part of the base. */
function TetScene() {
  return (
    <>
      <span className="tet-scene-sun" />
      {CLOUDS.map((style, i) => (
        <span key={i} style={style} className={`tet-scene-cloud ${i >= 2 ? "hidden md:block" : ""}`} />
      ))}
      {SWALLOWS.map((style, i) => (
        <span key={i} style={style} className="tet-scene-swallow">
          <span />
        </span>
      ))}
      <span className="tet-scene-branch tet-scene-branch-dao" />
      <span className="tet-scene-branch tet-scene-branch-mai" />
    </>
  );
}

/**
 * What lies behind every page: a painted Tet landscape with drifting clouds, swallows, swaying blossom
 * branches, gold dust and now and then a firework. The large still parts are painted once as a single layer; whatever moves uses
 * transform and opacity only.
 */
export function AmbientPageBackdrop() {
  const rootRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const syncPause = () => {
      rootRef.current?.classList.toggle("sf-ambient-paused", document.visibilityState !== "visible");
    };
    syncPause();
    document.addEventListener("visibilitychange", syncPause);
    return () => document.removeEventListener("visibilitychange", syncPause);
  }, []);

  return (
    <div
      ref={rootRef}
      aria-hidden="true"
      data-testid="sf-ambient-backdrop"
      className="sf-ambient tet-scene pointer-events-none fixed inset-0 z-0 overflow-hidden"
    >
      <TetScene />
      <BackdropFirework />
      {MOTES.map((mote, i) => (
        <span
          key={i}
          className={`sf-ambient-mote ${i >= 8 ? "hidden md:block" : ""}`}
          style={
            {
              left: mote.left,
              top: mote.top,
              width: mote.size,
              height: mote.size,
              animationDuration: mote.duration,
              animationDelay: mote.delay,
            } as CSSProperties
          }
        />
      ))}
    </div>
  );
}
