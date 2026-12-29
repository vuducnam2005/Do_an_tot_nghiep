"use client";

import { useEffect, useState, type CSSProperties } from "react";

interface RaySpec {
  id: number;
  tx: number;
  ty: number;
  rot: number;
  size: number;
  color: string;
  shape: "star" | "diamond" | "dot";
}

const SPARKLE_RAYS: readonly RaySpec[] = Array.from({ length: 14 }, (_, idx) => {
  const angle = (idx / 14) * Math.PI * 2 - Math.PI / 2;
  const dist = idx % 2 === 0 ? 34 : 24;
  const colors = ["#FDE68A", "#F59E0B", "#34D399", "#10B981", "#FEF08A", "#FFFFFF"];
  const shapes: readonly RaySpec["shape"][] = ["star", "diamond", "dot"];
  return {
    id: idx,
    tx: Math.round(Math.cos(angle) * dist),
    ty: Math.round(Math.sin(angle) * dist),
    rot: (idx % 2 === 0 ? 1 : -1) * (90 + (idx % 3) * 35),
    size: idx % 2 === 0 ? 9 : 6,
    color: colors[idx % colors.length],
    shape: shapes[idx % shapes.length],
  };
});

/**
 * 14-ray champagne-gold & emerald celebration burst anchored to a claim button or unlocked badge.
 * Runs GPU transform/opacity for 580ms and unmounts automatically.
 */
export function SparkleBurst({
  triggerKey,
  className = "",
}: {
  triggerKey: number;
  className?: string;
}) {
  const [activeKey, setActiveKey] = useState(0);

  useEffect(() => {
    if (triggerKey <= 0) return;
    if (
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches
    ) {
      return;
    }
    const rafId = window.requestAnimationFrame(() => setActiveKey(triggerKey));
    const timer = window.setTimeout(() => {
      setActiveKey((cur) => (cur === triggerKey ? 0 : cur));
    }, 640);
    return () => {
      window.cancelAnimationFrame(rafId);
      window.clearTimeout(timer);
    };
  }, [triggerKey]);

  if (activeKey === 0) return null;

  return (
    <span
      key={activeKey}
      aria-hidden="true"
      data-testid="sf-sparkle-burst"
      className={`pointer-events-none absolute left-1/2 top-1/2 z-30 h-0 w-0 ${className}`}
    >
      {SPARKLE_RAYS.map((ray) => {
        const style = {
          "--tx": `${ray.tx}px`,
          "--ty": `${ray.ty}px`,
          "--rot": `${ray.rot}deg`,
          marginLeft: `${-ray.size / 2}px`,
          marginTop: `${-ray.size / 2}px`,
          width: `${ray.size}px`,
          height: `${ray.size}px`,
        } as CSSProperties;

        if (ray.shape === "star") {
          return (
            <svg
              key={ray.id}
              viewBox="0 0 16 16"
              fill={ray.color}
              style={style}
              className="sf-sparkle-particle absolute left-0 top-0 drop-shadow-[0_0_4px_rgba(253,230,138,0.8)]"
            >
              <path d="M8 0L9.8 6.2L16 8L9.8 9.8L8 16L6.2 9.8L0 8L6.2 6.2L8 0Z" />
            </svg>
          );
        }

        if (ray.shape === "diamond") {
          return (
            <span
              key={ray.id}
              style={{
                ...style,
                backgroundColor: ray.color,
                boxShadow: `0 0 6px ${ray.color}`,
              }}
              className="sf-sparkle-particle absolute left-0 top-0 rotate-45 rounded-[1px]"
            />
          );
        }

        return (
          <span
            key={ray.id}
            style={{
              ...style,
              backgroundColor: ray.color,
              boxShadow: `0 0 5px ${ray.color}`,
            }}
            className="sf-sparkle-particle absolute left-0 top-0 rounded-full"
          />
        );
      })}
    </span>
  );
}
