import React from "react";
import Svg, { Circle, Path, Rect } from "react-native-svg";
import { COLORS } from "../theme/tokens";

interface SignalRLogoProps {
  size?: number;
  variant?: "light" | "dark";
}

/**
 * Signal R Monogram matching DESIGN.md & BRAND_GUIDELINES.md (48x48 geometric grid).
 */
export function SignalRLogo({ size = 32, variant = "light" }: SignalRLogoProps): React.JSX.Element {
  const stemColor = variant === "dark" ? COLORS.onNavy : COLORS.navy900;
  const arcColor = variant === "dark" ? "#60A5FA" : COLORS.primary;
  const legColor = variant === "dark" ? "#2DD4BF" : COLORS.secondary;
  return (
    <Svg width={size} height={size} viewBox="0 0 48 48" accessibilityLabel="Biểu trưng Retail Decision AI">
      <Rect x="8" y="8" width="9" height="32" rx="4.5" fill={stemColor} />
      <Path
        d="M17 12.5H27.5C33.3 12.5 38 16.9 38 22.3C38 27.7 33.3 32 27.5 32H17"
        stroke={arcColor}
        strokeWidth="6.5"
        strokeLinecap="round"
        fill="none"
      />
      <Path
        d="M24 29L37 40"
        stroke={legColor}
        strokeWidth="6.5"
        strokeLinecap="round"
        fill="none"
      />
      <Circle cx="38" cy="11" r="4" fill={COLORS.tertiary} />
    </Svg>
  );
}
