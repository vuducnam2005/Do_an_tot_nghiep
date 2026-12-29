"use client";

import { useId } from "react";

export type AiConciergeAvatarSize = "nav" | "xs" | "sm" | "md" | "lg" | "hero";
export type AiConciergeAvatarState = "idle" | "hover" | "thinking" | "streaming";

export type AiLuminaOrbSize = AiConciergeAvatarSize;
export type AiLuminaOrbState = AiConciergeAvatarState;

const SIZE_PX: Record<AiConciergeAvatarSize, number> = {
  nav: 20,
  xs: 30,
  sm: 38,
  md: 44,
  lg: 64,
  hero: 88,
};

/**
 * 100% Vector 3D Pearl-Glass Smart Chat Concierge Avatar for Retail Decision AI Web Admin.
 * Executive Navy-Sapphire vessel (#102A43 -> #1D4ED8) with warm amber AI starlight,
 * sculpted pearl-white speech bubble, and 4 living conversational states.
 */
export function AiConciergeAvatar({
  size = "md",
  state = "idle",
  className = "",
  testId,
}: {
  size?: AiConciergeAvatarSize;
  state?: AiConciergeAvatarState;
  className?: string;
  testId?: string;
}) {
  const uid = useId().replace(/:/g, "");
  const px = SIZE_PX[size];
  const isHover = state === "hover";
  const isThinking = state === "thinking";
  const isStreaming = state === "streaming";
  const isNav = size === "nav";

  return (
    <span
      data-testid={testId ?? "rda-ai-lumina-orb"}
      data-orb-state={state}
      data-orb-size={size}
      aria-hidden="true"
      style={{ width: px, height: px }}
      className={`relative inline-flex shrink-0 select-none items-center justify-center rounded-full shadow-[0_6px_16px_-4px_rgba(16,42,67,0.45)] ring-1 ring-[#FDE68A]/45 transition-transform duration-250 ease-out ${
        isHover ? "scale-[1.06]" : ""
      } ${className}`}
    >
      <svg
        viewBox="0 0 64 64"
        width={px}
        height={px}
        fill="none"
        className="h-full w-full overflow-visible"
      >
        <defs>
          <linearGradient id={`rda-ai-bg-${uid}`} x1="10%" y1="6%" x2="90%" y2="94%">
            <stop offset="0%" stopColor="#2457D6" />
            <stop offset="56%" stopColor="#1B3A5C" />
            <stop offset="100%" stopColor="#102A43" />
          </linearGradient>
          <radialGradient id={`rda-ai-shine-${uid}`} cx="30%" cy="18%" r="55%">
            <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.28" />
            <stop offset="65%" stopColor="#93C5FD" stopOpacity="0.06" />
            <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
          </radialGradient>
          <linearGradient id={`rda-ai-pearl-${uid}`} x1="20%" y1="8%" x2="82%" y2="96%">
            <stop offset="0%" stopColor="#FFFFFF" />
            <stop offset="72%" stopColor="#F4F8FF" />
            <stop offset="100%" stopColor="#DBEAFE" />
          </linearGradient>
          <linearGradient id={`rda-ai-amber-${uid}`} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#FFFBEB" />
            <stop offset="48%" stopColor="#FDE68A" />
            <stop offset="100%" stopColor="#F59E0B" />
          </linearGradient>
          <filter id={`rda-ai-shadow-${uid}`} x="-16%" y="-12%" width="132%" height="136%">
            <feDropShadow dx="0" dy="2" stdDeviation="2" floodColor="#071324" floodOpacity="0.36" />
          </filter>
        </defs>

        <circle cx="32" cy="32" r="31" fill={`url(#rda-ai-bg-${uid})`} />
        <circle cx="32" cy="32" r="30.2" fill={`url(#rda-ai-shine-${uid})`} />
        <circle cx="32" cy="32" r="29.4" stroke="#93C5FD" strokeOpacity="0.32" strokeWidth="1" />

        <g
          className={isNav ? "" : "rda-bubble-float"}
          style={{
            transformOrigin: "32px 34px",
            transform: isHover ? "rotate(-4deg)" : undefined,
            transition: "transform 220ms cubic-bezier(0.22, 1, 0.36, 1)",
          }}
        >
          <path
            d="M15.5 22.5C15.5 17.5 19.7 13.8 25 13.8H39C44.3 13.8 48.5 17.5 48.5 22.5V35.2C48.5 40.2 44.3 43.9 39 43.9H26.4L19.4 49.4C18.3 50.2 16.8 49.4 17 48.1L17.9 43.1C16.4 41.4 15.5 38.6 15.5 35.2V22.5Z"
            fill={`url(#rda-ai-pearl-${uid})`}
            filter={isNav ? undefined : `url(#rda-ai-shadow-${uid})`}
          />
          {!isNav ? (
            <path
              d="M21 17.2H41.5"
              stroke="#FFFFFF"
              strokeWidth="1.9"
              strokeLinecap="round"
              strokeOpacity="0.92"
            />
          ) : null}

          {isThinking ? (
            <g>
              <circle cx="24.5" cy="29" r="2.7" fill="#102A43" className="rda-chat-dot" />
              <circle
                cx="32"
                cy="29"
                r="2.7"
                fill="#2457D6"
                className="rda-chat-dot"
                style={{ animationDelay: "150ms" }}
              />
              <circle
                cx="39.5"
                cy="29"
                r="2.7"
                fill="#0F766E"
                className="rda-chat-dot"
                style={{ animationDelay: "300ms" }}
              />
            </g>
          ) : isStreaming ? (
            <g>
              <rect x="22.5" y="23" width="3.2" height="12" rx="1.6" fill="#102A43" className="rda-eq-bar" />
              <rect
                x="28"
                y="21"
                width="3.2"
                height="16"
                rx="1.6"
                fill="#2457D6"
                className="rda-eq-bar"
                style={{ animationDelay: "140ms" }}
              />
              <rect
                x="33.5"
                y="21"
                width="3.2"
                height="16"
                rx="1.6"
                fill="#0F766E"
                className="rda-eq-bar"
                style={{ animationDelay: "280ms" }}
              />
              <rect
                x="39"
                y="23"
                width="3.2"
                height="12"
                rx="1.6"
                fill="#F59E0B"
                className="rda-eq-bar"
                style={{ animationDelay: "420ms" }}
              />
            </g>
          ) : isHover ? (
            <g>
              <path
                d="M22.2 28.8C23.5 25.8 26.8 25.8 28.1 28.8"
                stroke="#102A43"
                strokeWidth="2.6"
                strokeLinecap="round"
              />
              <path
                d="M35.9 28.8C37.2 25.8 40.5 25.8 41.8 28.8"
                stroke="#102A43"
                strokeWidth="2.6"
                strokeLinecap="round"
              />
              <path
                d="M27.6 33.8C29.4 36.2 34.6 36.2 36.4 33.8"
                stroke="#2457D6"
                strokeWidth="2.2"
                strokeLinecap="round"
              />
            </g>
          ) : (
            <g>
              <g className={isNav ? "" : "rda-eye-blink"}>
                <ellipse cx="25.5" cy="27.8" rx="2.8" ry="3.4" fill="#102A43" />
                <circle cx="24.6" cy="26.5" r="1" fill="#FFFFFF" />
                <ellipse cx="38.5" cy="27.8" rx="2.8" ry="3.4" fill="#102A43" />
                <circle cx="37.6" cy="26.5" r="1" fill="#FFFFFF" />
              </g>
              <path
                d="M28.6 34.2C30.4 35.9 33.6 35.9 35.4 34.2"
                stroke="#2457D6"
                strokeWidth="2.1"
                strokeLinecap="round"
              />
            </g>
          )}
        </g>

        <g className={isThinking ? "rda-star-twinkle" : ""} style={{ transformOrigin: "49px 15px" }}>
          <path
            d="M49 7.5L51.1 12.9L56.5 15L51.1 17.1L49 22.5L46.9 17.1L41.5 15L46.9 12.9L49 7.5Z"
            fill={`url(#rda-ai-amber-${uid})`}
            stroke="#FFFBEB"
            strokeWidth="0.6"
          />
        </g>
      </svg>
    </span>
  );
}

export const AiLuminaOrb = AiConciergeAvatar;
