"use client";

import type { CSSProperties } from "react";

/**
 * Hand-crafted Vietnamese Lunar New Year (Tet 2027) decorative SVG charms with GPU-only
 * swaying pendulum & jiggle animations (`transform` / `opacity` only, strictly `pointer-events-none`).
 */

export function TetHangingLantern({
  className = "",
  altPhase = false,
  size = "md",
  delaySec = 0,
}: {
  className?: string;
  altPhase?: boolean;
  size?: "sm" | "md" | "lg";
  delaySec?: number;
}) {
  const dims =
    size === "sm"
      ? "h-[62px] w-[34px]"
      : size === "lg"
        ? "h-[104px] w-[54px]"
        : "h-[82px] w-[44px]";
  const swayClass = altPhase ? "sf-lantern-sway-alt" : "sf-lantern-sway";
  const style: CSSProperties | undefined = delaySec ? { animationDelay: `${delaySec}s` } : undefined;

  return (
    <div
      aria-hidden="true"
      style={style}
      className={`pointer-events-none select-none ${swayClass} ${dims} ${className}`}
    >
      <svg viewBox="0 0 64 124" fill="none" className="h-full w-full overflow-visible drop-shadow-[0_6px_14px_rgba(220,38,38,0.45)]">
        <defs>
          <radialGradient id="tetLanternCore" cx="50%" cy="46%" r="54%">
            <stop offset="0%" stopColor="#FEF08A" />
            <stop offset="32%" stopColor="#F97316" />
            <stop offset="72%" stopColor="#DC2626" />
            <stop offset="100%" stopColor="#7F1D1D" />
          </radialGradient>
          <linearGradient id="tetGoldCap" x1="0" y1="0" x2="1" y2="0">
            <stop offset="0%" stopColor="#B45309" />
            <stop offset="48%" stopColor="#FEF08A" />
            <stop offset="100%" stopColor="#B45309" />
          </linearGradient>
        </defs>

        {/* Hanging golden silk cord */}
        <line x1="32" y1="0" x2="32" y2="21" stroke="#FCD34D" strokeWidth="2.2" strokeLinecap="round" />
        <circle cx="32" cy="18" r="2.8" fill="#FEF08A" />

        {/* Upper imperial gold collar */}
        <rect x="20" y="21" width="24" height="6" rx="2.5" fill="url(#tetGoldCap)" />

        {/* Glowing silk lantern body */}
        <ellipse cx="32" cy="49" rx="22" ry="24" fill="url(#tetLanternCore)" stroke="#F59E0B" strokeWidth="1.2" />
        {/* Silk ribs */}
        <ellipse cx="32" cy="49" rx="13.5" ry="23.4" stroke="#FDE68A" strokeOpacity="0.45" strokeWidth="1.1" />
        <ellipse cx="32" cy="49" rx="5.2" ry="23.8" stroke="#FEF08A" strokeOpacity="0.45" strokeWidth="1" />
        {/* Subtle lucky diamond badge */}
        <rect
          x="26"
          y="43"
          width="12"
          height="12"
          rx="1.5"
          transform="rotate(45 32 49)"
          fill="#991B1B"
          stroke="#FDE68A"
          strokeWidth="1.2"
        />
        <circle cx="32" cy="49" r="2.4" fill="#FEF08A" />

        {/* Lower gold collar */}
        <rect x="21" y="71" width="22" height="5.5" rx="2.2" fill="url(#tetGoldCap)" />

        {/* Phase-lagged swaying tassel */}
        <g className="sf-tassel-sway" style={{ transformOrigin: "32px 76px" }}>
          <circle cx="32" cy="80.5" r="3" fill="#FCD34D" />
          <path d="M32 83 L27.5 114" stroke="#EF4444" strokeWidth="2.2" strokeLinecap="round" />
          <path d="M32 83 L30.2 117" stroke="#DC2626" strokeWidth="2.2" strokeLinecap="round" />
          <path d="M32 83 L32 119" stroke="#F59E0B" strokeWidth="2" strokeLinecap="round" />
          <path d="M32 83 L33.8 117" stroke="#DC2626" strokeWidth="2.2" strokeLinecap="round" />
          <path d="M32 83 L36.5 114" stroke="#EF4444" strokeWidth="2.2" strokeLinecap="round" />
        </g>
      </svg>
    </div>
  );
}

function BlossomFlower({
  cx,
  cy,
  r = 7,
  petalFill,
  petalStroke,
  centerFill,
}: {
  cx: number;
  cy: number;
  r?: number;
  petalFill: string;
  petalStroke: string;
  centerFill: string;
}) {
  return (
    <g transform={`translate(${cx} ${cy})`}>
      {[0, 72, 144, 216, 288].map((deg) => (
        <ellipse
          key={deg}
          cx="0"
          cy={-r * 0.68}
          rx={r * 0.48}
          ry={r * 0.62}
          transform={`rotate(${deg})`}
          fill={petalFill}
          stroke={petalStroke}
          strokeWidth="0.7"
        />
      ))}
      <circle cx="0" cy="0" r={r * 0.34} fill={centerFill} />
    </g>
  );
}

const BLOSSOM_POSITIONS = [
  { cx: 34, cy: 24, r: 9.5 },
  { cx: 60, cy: 18, r: 7.5 },
  { cx: 82, cy: 36, r: 10.5 },
  { cx: 72, cy: 58, r: 8 },
  { cx: 110, cy: 14, r: 7 },
  { cx: 122, cy: 41, r: 8.5 },
] as const;

export function TetBlossomBranch({
  variant = "mai",
  side = "left",
  className = "",
}: {
  variant?: "mai" | "dao";
  side?: "left" | "right";
  className?: string;
}) {
  const petalFill = variant === "mai" ? "#FACC15" : "#FDA4AF";
  const petalStroke = variant === "mai" ? "#F59E0B" : "#F43F5E";
  const centerFill = variant === "mai" ? "#B45309" : "#FDE047";
  const swayClass = side === "right" ? "sf-blossom-sway-right" : "sf-blossom-sway";

  return (
    <div
      aria-hidden="true"
      className={`pointer-events-none select-none ${swayClass} ${className}`}
    >
      <svg
        viewBox="0 0 140 84"
        fill="none"
        className={`h-full w-full overflow-visible ${side === "right" ? "-scale-x-100" : ""}`}
      >
        <path
          d="M0 16 C 30 22, 62 18, 96 36 C 110 43, 122 46, 134 42"
          stroke="#78350F"
          strokeWidth="3.2"
          strokeLinecap="round"
        />
        <path
          d="M42 22 C 52 38, 62 48, 78 58"
          stroke="#78350F"
          strokeWidth="2.2"
          strokeLinecap="round"
        />
        <path
          d="M78 28 C 88 18, 98 13, 114 12"
          stroke="#78350F"
          strokeWidth="2"
          strokeLinecap="round"
        />
        {/* Fresh spring buds */}
        <ellipse cx="22" cy="14" rx="5" ry="2.4" transform="rotate(-24 22 14)" fill="#4ADE80" />
        <ellipse cx="64" cy="40" rx="4.5" ry="2.2" transform="rotate(28 64 40)" fill="#4ADE80" />
        {BLOSSOM_POSITIONS.map((pos) => (
          <BlossomFlower
            key={`${pos.cx}-${pos.cy}`}
            cx={pos.cx}
            cy={pos.cy}
            r={pos.r}
            petalFill={petalFill}
            petalStroke={petalStroke}
            centerFill={centerFill}
          />
        ))}
      </svg>
    </div>
  );
}

export function TetLixiCharm({
  className = "",
  label = "Lộc",
}: {
  className?: string;
  label?: string;
}) {
  return (
    <span
      aria-hidden="true"
      className={`sf-lixi-wiggle pointer-events-none inline-flex h-10 w-8 shrink-0 flex-col items-center justify-between overflow-hidden rounded-lg border border-[#FDE68A]/80 bg-gradient-to-b from-[#DC2626] via-[#B91C1C] to-[#991B1B] p-1 shadow-[0_6px_14px_rgba(127,29,29,0.45)] ${className}`}
    >
      <span className="h-2.5 w-full rounded-b-full border-b border-[#FDE68A]/75 bg-[#EF4444]/65" />
      <span className="flex h-4 w-4 items-center justify-center rounded-full border border-[#FEF08A] bg-gradient-to-br from-[#FEF08A] to-[#F59E0B] text-[8px] font-black text-[#7F1D1D] shadow-2xs">
        {label.slice(0, 1)}
      </span>
      <span className="h-[2px] w-4 rounded-full bg-[#FDE68A]/65" />
    </span>
  );
}
