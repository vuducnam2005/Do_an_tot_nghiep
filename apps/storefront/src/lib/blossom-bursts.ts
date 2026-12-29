/** A handful of petals thrown from one point, drawn by the blossom layer while it is running. */
export interface BlossomBurst {
  x: number;
  y: number;
  count: number;
  /** "open" flies outwards from a tap, "shed" drops from a lantern, "swipe" follows the pointer. */
  style: "open" | "shed" | "swipe";
  /** Pointer speed in px per frame, for "swipe". */
  vx?: number;
  vy?: number;
  flower?: "mai" | "dao";
}

type BurstListener = (burst: BlossomBurst) => void;

const listeners = new Set<BurstListener>();

export function burstBlossoms(burst: BlossomBurst): void {
  listeners.forEach((draw) => draw(burst));
}

export function onBlossomBurst(draw: BurstListener): () => void {
  listeners.add(draw);
  return () => {
    listeners.delete(draw);
  };
}
