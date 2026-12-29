"use client";

import dynamic from "next/dynamic";
import { useCallback, useEffect, useSyncExternalStore } from "react";
import { isLixiStageOpen, setLixiStageOpen, subscribeLixiStage } from "@/lib/tet-lixi";
import { useCelebration } from "./celebration-fireworks-provider";
import { Tet3DBlossomStage } from "./tet-3d-blossom-fall";
import { useReducedMotion } from "./use-reduced-motion";

const Tet3DLixiCarouselModal = dynamic(
  () => import("./tet-3d-lixi-modal").then((module) => module.Tet3DLixiCarouselModal),
  { ssr: false },
);

const WELCOME_KEY = "sf.tet_welcome_seen";
const WELCOME_DELAY_MS = 850;

/** Two shells at the flanks, once per visit, on the first look at the home page. */
function useWelcomeFireworks(enabled: boolean) {
  const { fireTetFireworks } = useCelebration();
  useEffect(() => {
    if (!enabled) return;
    const timer = window.setTimeout(() => {
      if (document.visibilityState !== "visible") return;
      try {
        if (window.sessionStorage.getItem(WELCOME_KEY)) return;
        window.sessionStorage.setItem(WELCOME_KEY, "1");
      } catch {
        // Without storage the greeting could repeat on every visit to the home page, so it is skipped.
        return;
      }
      fireTetFireworks("welcome");
    }, WELCOME_DELAY_MS);
    return () => window.clearTimeout(timer);
  }, [enabled, fireTetFireworks]);
}

/** The blossoms that fall over the shop, plus the lucky envelope stage when it is open. */
export function FestiveAtmosphereLayers({ isHome }: { isHome: boolean }) {
  const reducedMotion = useReducedMotion();
  const lixiOpen = useSyncExternalStore(subscribeLixiStage, isLixiStageOpen, () => false);
  const closeLixi = useCallback(() => setLixiStageOpen(false), []);
  useWelcomeFireworks(isHome && !reducedMotion);

  return (
    <>
      {reducedMotion ? null : <Tet3DBlossomStage />}
      {lixiOpen ? <Tet3DLixiCarouselModal onClose={closeLixi} /> : null}
    </>
  );
}
