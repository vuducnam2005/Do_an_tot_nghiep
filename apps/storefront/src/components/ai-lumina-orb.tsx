"use client";

import { useId } from "react";

export type AiConciergeAvatarSize = "xs" | "sm" | "md" | "lg" | "hero";
export type AiConciergeAvatarState = "idle" | "hover" | "thinking" | "streaming";

export type AiLuminaOrbSize = AiConciergeAvatarSize;
export type AiLuminaOrbState = AiConciergeAvatarState;

const SIZE_PX: Record<AiConciergeAvatarSize, number> = {
  xs: 28,
  sm: 38,
  md: 44,
  lg: 64,
  hero: 88,
};

/**
 * 100% Vector 3D Pearl-Glass Smart Chat Concierge Avatar.
 * Instantly recognizable at every size (28px -> 88px): deep botanical emerald vessel,
 * hairline 24K champagne rim, sculpted pearl-white 3D speech bubble with expressive
 * blinking/smiling eyes, thinking dots, voice equalizer bars, and a 4-point AI star badge.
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

  return (
    <span
      data-testid={testId ?? "sf-ai-concierge-avatar"}
      data-orb-state={state}
      data-orb-size={size}
      aria-hidden="true"
      style={{ width: px, height: px }}
      className={`relative inline-flex shrink-0 select-none items-center justify-center rounded-full shadow-[0_6px_18px_-4px_rgba(7,42,24,0.45)] ring-1 ring-[#F5D076]/55 transition-transform duration-250 ease-out ${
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
          {/* Deep Botanical Emerald Glass Vessel */}
          <linearGradient id={`sf-ai-bg-${uid}`} x1="10%" y1="6%" x2="90%" y2="94%">
            <stop offset="0%" stopColor="#168347" />
            <stop offset="52%" stopColor="#0D4F2C" />
            <stop offset="100%" stopColor="#062817" />
          </linearGradient>
          <radialGradient id={`sf-ai-topshine-${uid}`} cx="32%" cy="18%" r="55%">
            <stop offset="0%" stopColor="#FFFFFF" stopOpacity="0.28" />
            <stop offset="60%" stopColor="#86EFAC" stopOpacity="0.06" />
            <stop offset="100%" stopColor="#FFFFFF" stopOpacity="0" />
          </radialGradient>
          {/* 3D Sculpted Pearl-White Speech Bubble */}
          <linearGradient id={`sf-ai-pearl-${uid}`} x1="20%" y1="8%" x2="82%" y2="96%">
            <stop offset="0%" stopColor="#FFFFFF" />
            <stop offset="72%" stopColor="#F4FBF6" />
            <stop offset="100%" stopColor="#D7F2E2" />
          </linearGradient>
          {/* 24K Champagne Gold AI Star */}
          <linearGradient id={`sf-ai-gold-${uid}`} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="#FFFBEB" />
            <stop offset="45%" stopColor="#FDE68A" />
            <stop offset="100%" stopColor="#D97706" />
          </linearGradient>
          <filter id={`sf-ai-shadow-${uid}`} x="-16%" y="-12%" width="132%" height="136%">
            <feDropShadow dx="0" dy="2.2" stdDeviation="2.1" floodColor="#041A0E" floodOpacity="0.36" />
          </filter>
        </defs>

        {/* Vessel Background */}
        <circle cx="32" cy="32" r="31" fill={`url(#sf-ai-bg-${uid})`} />
        <circle cx="32" cy="32" r="30.2" fill={`url(#sf-ai-topshine-${uid})`} />
        {/* Delicate inner champagne highlight rim */}
        <circle
          cx="32"
          cy="32"
          r="29.4"
          stroke="#F5D076"
          strokeOpacity="0.34"
          strokeWidth="1"
        />
      </svg>

      {/* 3D Pearl Speech Bubble + Living Face. Its own HTML layers: moving a part inside an SVG lays the
          whole page out again on every frame. */}
      <span
        className="sf-bubble-float absolute inset-0"
        style={{
          transformOrigin: "50% 53%",
          transform: isHover ? "rotate(-4deg)" : undefined,
          transition: "transform 220ms cubic-bezier(0.22, 1, 0.36, 1)",
        }}
      >
        <svg viewBox="0 0 64 64" fill="none" className="absolute inset-0 h-full w-full overflow-visible">
          {/* Speech Bubble Body with Soft Bottom-Left Tail */}
          <path
            d="M15.5 22.5C15.5 17.5 19.7 13.8 25 13.8H39C44.3 13.8 48.5 17.5 48.5 22.5V35.2C48.5 40.2 44.3 43.9 39 43.9H26.4L19.4 49.4C18.3 50.2 16.8 49.4 17 48.1L17.9 43.1C16.4 41.4 15.5 38.6 15.5 35.2V22.5Z"
            fill={`url(#sf-ai-pearl-${uid})`}
            filter={`url(#sf-ai-shadow-${uid})`}
          />
          {/* Top glossy bevel highlight on pearl dome */}
          <path
            d="M21 17.2H41.5"
            stroke="#FFFFFF"
            strokeWidth="1.9"
            strokeLinecap="round"
            strokeOpacity="0.92"
          />

          {/* Living Face / Activity Indicator inside the Pearl Bubble */}
          {isThinking ? (
            <g>
              <circle cx="24.5" cy="29" r="2.7" fill="#0D5C32" className="sf-chat-dot" />
              <circle
                cx="32"
                cy="29"
                r="2.7"
                fill="#15803D"
                className="sf-chat-dot"
                style={{ animationDelay: "150ms" }}
              />
              <circle
                cx="39.5"
                cy="29"
                r="2.7"
                fill="#D97706"
                className="sf-chat-dot"
                style={{ animationDelay: "300ms" }}
              />
            </g>
          ) : isStreaming ? (
            <g>
              <rect x="22.5" y="23" width="3.2" height="12" rx="1.6" fill="#0D5C32" className="sf-eq-bar" />
              <rect
                x="28"
                y="21"
                width="3.2"
                height="16"
                rx="1.6"
                fill="#15803D"
                className="sf-eq-bar"
                style={{ animationDelay: "140ms" }}
              />
              <rect
                x="33.5"
                y="21"
                width="3.2"
                height="16"
                rx="1.6"
                fill="#0F766E"
                className="sf-eq-bar"
                style={{ animationDelay: "280ms" }}
              />
              <rect
                x="39"
                y="23"
                width="3.2"
                height="12"
                rx="1.6"
                fill="#D97706"
                className="sf-eq-bar"
                style={{ animationDelay: "420ms" }}
              />
            </g>
          ) : isHover ? (
            <g>
              {/* Happy ^ ^ curved smiling eyes */}
              <path
                d="M22.2 28.8C23.5 25.8 26.8 25.8 28.1 28.8"
                stroke="#0B3B22"
                strokeWidth="2.5"
                strokeLinecap="round"
              />
              <path
                d="M35.9 28.8C37.2 25.8 40.5 25.8 41.8 28.8"
                stroke="#0B3B22"
                strokeWidth="2.5"
                strokeLinecap="round"
              />
              {/* Warm welcoming smile */}
              <path
                d="M27.6 33.8C29.4 36.2 34.6 36.2 36.4 33.8"
                stroke="#15803D"
                strokeWidth="2.1"
                strokeLinecap="round"
              />
            </g>
          ) : (
            <g>
              {/* Gentle friendly smile */}
              <path
                d="M28.6 34.2C30.4 35.9 33.6 35.9 35.4 34.2"
                stroke="#15803D"
                strokeWidth="2"
                strokeLinecap="round"
              />
            </g>
          )}
        </svg>
        {/* Expressive glossy emerald eyes with periodic natural blink + white catchlight */}
        {!isThinking && !isStreaming && !isHover && (
          <svg viewBox="0 0 64 64" fill="none" className="sf-eye-blink absolute inset-0 h-full w-full overflow-visible">
            <ellipse cx="25.5" cy="27.8" rx="2.6" ry="3.3" fill="#0B3B22" />
            <circle cx="24.7" cy="26.5" r="0.95" fill="#FFFFFF" />
            <ellipse cx="38.5" cy="27.8" rx="2.6" ry="3.3" fill="#0B3B22" />
            <circle cx="37.7" cy="26.5" r="0.95" fill="#FFFFFF" />
          </svg>
        )}
      </span>

      <svg viewBox="0 0 64 64" fill="none" className="absolute inset-0 h-full w-full overflow-visible">
        {/* 24K Champagne-Gold 4-Point AI Star Emblem pinned cleanly at top-right */}
        <g
          className={isThinking ? "sf-star-twinkle" : ""}
          style={{ transformOrigin: "49px 15px" }}
        >
          <path
            d="M49 7.5L51.1 12.9L56.5 15L51.1 17.1L49 22.5L46.9 17.1L41.5 15L46.9 12.9L49 7.5Z"
            fill={`url(#sf-ai-gold-${uid})`}
            stroke="#FFFBEB"
            strokeWidth="0.6"
          />
        </g>
      </svg>
    </span>
  );
}

export const AiLuminaOrb = AiConciergeAvatar;
