import { isLixiStageOpen, subscribeLixiStage } from "@/lib/tet-lixi";

/** False while the tab is in the background or the lucky envelope stage covers the page. */
export function isPageInSight(): boolean {
  return document.visibilityState === "visible" && !isLixiStageOpen();
}

/** Tells whoever draws on the page when to stop and when to go on. Returns how to stop listening. */
export function watchPageInSight(notify: () => void): () => void {
  const stopWatchingStage = subscribeLixiStage(notify);
  document.addEventListener("visibilitychange", notify);
  return () => {
    stopWatchingStage();
    document.removeEventListener("visibilitychange", notify);
  };
}
