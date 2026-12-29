import { cn } from "@/lib/utils";

export type BrandLogoVariant = "light" | "dark" | "mono";
export type BrandLogoSize = "sm" | "md" | "lg" | "xl";

interface BrandLogoProps {
  variant?: BrandLogoVariant;
  size?: BrandLogoSize;
  showWordmark?: boolean;
  showSlogan?: boolean;
  className?: string;
}

const SIZE_DIMENSIONS: Record<BrandLogoSize, { px: number; boxClass: string }> = {
  sm: { px: 24, boxClass: "h-6 w-6" },
  md: { px: 36, boxClass: "h-9 w-9" },
  lg: { px: 44, boxClass: "h-11 w-11" },
  xl: { px: 56, boxClass: "h-14 w-14" },
};

const MARK_PALETTE: Record<
  BrandLogoVariant,
  { spine: string; arch: string; leg: string; beacon: string }
> = {
  light: {
    spine: "#102A43",
    arch: "#2457D6",
    leg: "#0F766E",
    beacon: "#F59E0B",
  },
  dark: {
    spine: "#F8FAFC",
    arch: "#60A5FA",
    leg: "#2DD4BF",
    beacon: "#FBBF24",
  },
  mono: {
    spine: "#102A43",
    arch: "#102A43",
    leg: "#102A43",
    beacon: "#102A43",
  },
};

export function BrandLogo({
  variant = "light",
  size = "md",
  showWordmark = false,
  showSlogan = false,
  className,
}: BrandLogoProps) {
  const palette = MARK_PALETTE[variant];
  const dims = SIZE_DIMENSIONS[size];
  const isDark = variant === "dark";

  return (
    <span className={cn("inline-flex items-center gap-3 min-w-0", className)}>
      <svg
        xmlns="http://www.w3.org/2000/svg"
        viewBox="0 0 48 48"
        width={dims.px}
        height={dims.px}
        fill="none"
        className={cn("shrink-0", dims.boxClass)}
        role={showWordmark ? undefined : "img"}
        aria-label={showWordmark ? undefined : "Bán Lẻ Thông Minh"}
        aria-hidden={showWordmark ? "true" : undefined}
      >
        <rect
          x="6"
          y="8"
          width="8.5"
          height="32"
          rx="2.75"
          fill={palette.spine}
          className={variant === "light" ? "dark:fill-[#F8FAFC]" : undefined}
        />
        <path
          d="M20 8H24C29.1086 8 33.25 12.1414 33.25 17.25C33.25 22.3586 29.1086 26.5 24 26.5H20C18.8954 26.5 18 25.6046 18 24.5V22C18 20.8954 18.8954 20 20 20H24C25.5188 20 26.75 18.7688 26.75 17.25C26.75 15.7312 25.5188 14.5 24 14.5H20C18.8954 14.5 18 13.6046 18 12.5V10C18 8.89543 18.8954 8 20 8Z"
          fill={palette.arch}
        />
        <path
          d="M19.95 31.55Q18.00 29.80 20.62 29.80L27.22 29.80Q27.60 29.80 27.88 30.05L37.05 38.25Q39.00 40.00 36.38 40.00L29.78 40.00Q29.40 40.00 29.12 39.75Z"
          fill={palette.leg}
        />
        <circle cx="39" cy="10" r="3.5" fill={palette.beacon} />
      </svg>

      {showWordmark ? (
        <span className="min-w-0">
          <span
            className={cn(
              "block truncate font-semibold tracking-tight leading-tight",
              size === "xl" || size === "lg" ? "text-lg" : "text-sm",
              isDark ? "text-white" : "text-[#102A43]",
            )}
          >
            Bán Lẻ Thông Minh
          </span>
          {showSlogan ? (
            <span
              className={cn(
                "mt-0.5 block truncate font-medium leading-tight",
                size === "xl" || size === "lg" ? "text-xs" : "text-[11px]",
                isDark ? "text-slate-300" : "text-[#526177]",
              )}
            >
              Hiểu dữ liệu. Vững quyết định.
            </span>
          ) : null}
        </span>
      ) : null}
    </span>
  );
}
