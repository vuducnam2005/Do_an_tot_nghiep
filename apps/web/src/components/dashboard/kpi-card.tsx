import Link from "next/link";
import type { LucideIcon } from "lucide-react";
import { ArrowRight } from "lucide-react";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export interface KpiBadgeInfo {
  text: string;
  tone: "positive" | "negative" | "neutral" | "warning";
}

interface KpiCardProps {
  title: string;
  value: string;
  subtitle: string;
  icon: LucideIcon;
  accent?: "primary" | "secondary" | "amber";
  emphasis?: "hero" | "standard";
  compact?: boolean;
  badge?: KpiBadgeInfo | null;
  href?: string;
  drilldownLabel?: string;
  quickActionLabel?: string;
  onQuickAction?: () => void;
  testId?: string;
}

function getKpiBadgeClasses(
  tone: KpiBadgeInfo["tone"],
  isHero: boolean,
): string {
  if (isHero) {
    if (tone === "positive") {
      return "bg-emerald-500/20 text-emerald-200 ring-1 ring-emerald-400/30";
    }
    if (tone === "negative") {
      return "bg-rose-500/20 text-rose-200 ring-1 ring-rose-400/30";
    }
    if (tone === "warning") {
      return "bg-amber-500/20 text-amber-200 ring-1 ring-amber-400/30";
    }
    return "bg-white/10 text-slate-200 ring-1 ring-white/15";
  }
  if (tone === "positive") {
    return "bg-success-bg text-success-text ring-1 ring-success-border/70";
  }
  if (tone === "negative") {
    return "bg-danger-bg text-danger-text ring-1 ring-danger-border/70";
  }
  if (tone === "warning") {
    return "bg-warning-bg text-warning-text ring-1 ring-warning-border/70";
  }
  return "bg-surface-subtle text-text-secondary";
}

export function KpiCard({
  title,
  value,
  subtitle,
  icon: Icon,
  accent = "primary",
  emphasis = "standard",
  compact = false,
  badge = null,
  href,
  drilldownLabel = "Xem chi tiết",
  quickActionLabel,
  onQuickAction,
  testId,
}: KpiCardProps) {
  const isHero = emphasis === "hero";
  const normalizedValue = value.replace(/\s+₫$/, "\u00A0₫");
  const charLen = normalizedValue.length;
  const hasDigits = /\d/.test(normalizedValue);

  const valueSizeClass = !hasDigits
    ? isHero
      ? "text-lg sm:text-xl xl:text-[18px] 2xl:text-[20px]"
      : "text-base sm:text-lg xl:text-[16px] 2xl:text-[18px]"
    : charLen >= 16
      ? isHero
        ? "text-lg sm:text-xl xl:text-[17px] 2xl:text-[21px]"
        : "text-base sm:text-lg xl:text-[15.5px] 2xl:text-[18px]"
      : charLen >= 12
        ? isHero
          ? "text-xl sm:text-2xl xl:text-[19px] 2xl:text-[23px]"
          : "text-lg sm:text-xl xl:text-[17px] 2xl:text-[20px]"
        : isHero
          ? "text-xl sm:text-2xl xl:text-[21px] 2xl:text-[25px]"
          : "text-lg sm:text-xl xl:text-[18.5px] 2xl:text-[22px]";

  return (
    <Card
      data-testid={testId}
      className={cn(
        "group relative flex min-w-0 flex-col overflow-hidden transition-[border-color,box-shadow] duration-150",
        isHero
          ? "border-navy-800 bg-gradient-to-br from-navy-900 via-[#133252] to-navy-800 text-white shadow-[0_6px_20px_rgba(16,42,67,0.14)]"
          : "border-border bg-surface hover:border-border-strong hover:shadow-[0_3px_12px_rgba(16,42,67,0.06)]",
      )}
    >
      {!isHero ? (
        <span
          aria-hidden="true"
          className={cn(
            "absolute inset-x-0 top-0 h-[3px]",
            accent === "secondary"
              ? "bg-secondary"
              : accent === "amber"
                ? "bg-chart-accent"
                : "bg-primary",
          )}
        />
      ) : (
        <>
          <span
            aria-hidden="true"
            className="absolute inset-y-0 left-0 w-1 bg-[#60A5FA]"
          />
          <div
            aria-hidden="true"
            className="pointer-events-none absolute right-3 bottom-2.5 flex items-end gap-1 opacity-15"
          >
            <span className="h-2.5 w-1.5 rounded-t-xs bg-[#93C5FD]" />
            <span className="h-4 w-1.5 rounded-t-xs bg-[#93C5FD]" />
            <span className="h-3.5 w-1.5 rounded-t-xs bg-[#93C5FD]" />
            <span className="h-6 w-1.5 rounded-t-xs bg-[#60A5FA]" />
          </div>
        </>
      )}

      <CardContent
        className={cn(
          "relative z-10 flex flex-col justify-between",
          compact ? "p-3.5 sm:p-3.5" : "p-3.5 sm:p-4",
        )}
      >
        <div>
          {/* Row 1: Title + Icon so Row 2 Value gets 100% horizontal card width */}
          <div className="flex items-center justify-between gap-2">
            <p
              className={cn(
                "truncate text-xs font-medium",
                isHero ? "text-on-navy-muted" : "text-text-secondary",
              )}
            >
              {title}
            </p>

            <div
              className={cn(
                "flex h-7 w-7 shrink-0 items-center justify-center rounded-lg",
                isHero
                  ? "bg-white/10 text-[#93C5FD] ring-1 ring-white/15"
                  : accent === "secondary"
                    ? "bg-secondary-soft text-secondary"
                    : accent === "amber"
                      ? "bg-warning-bg text-warning-text"
                      : "bg-primary-soft text-primary",
              )}
              aria-hidden="true"
            >
              <Icon className="h-3.5 w-3.5" strokeWidth={1.9} />
            </div>
          </div>

          {/* Row 2: Full-width crisp KPI Value, never wraps ₫ */}
          <p
            title={normalizedValue}
            className={cn(
              "mt-1 truncate font-bold leading-tight tracking-tight whitespace-nowrap tabular-nums",
              valueSizeClass,
              isHero ? "text-white" : "text-on-surface",
            )}
          >
            {normalizedValue}
          </p>

          {/* Row 3: Badge + crisp non-truncated subtitle */}
          <div className="mt-1.5 flex min-w-0 flex-wrap items-center gap-x-1.5 gap-y-0.5">
            {badge ? (
              <span
                className={cn(
                  "inline-flex shrink-0 items-center rounded-md px-1.5 py-0.5 text-[10.5px] font-semibold whitespace-nowrap tabular-nums",
                  getKpiBadgeClasses(badge.tone, isHero),
                )}
              >
                {badge.text}
              </span>
            ) : null}
            <p
              title={subtitle}
              className={cn(
                "text-[11px] leading-snug",
                isHero ? "text-[#CBD5E1]" : "text-text-muted",
              )}
            >
              {subtitle}
            </p>
          </div>
        </div>

        {href || (quickActionLabel && onQuickAction) ? (
          <div
            className={cn(
              "mt-2 flex items-center justify-between gap-2 border-t pt-1.5",
              isHero ? "border-white/12" : "border-border/75",
            )}
          >
            {quickActionLabel && onQuickAction ? (
              <button
                type="button"
                onClick={onQuickAction}
                className={cn(
                  "inline-flex cursor-pointer items-center gap-1 rounded text-[11px] font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2",
                  isHero
                    ? "text-white hover:text-[#93C5FD] focus-visible:ring-[#60A5FA]"
                    : "text-primary hover:underline focus-visible:ring-primary",
                )}
              >
                <span>{quickActionLabel}</span>
              </button>
            ) : null}
            {href ? (
              <Link
                href={href}
                prefetch={false}
                className={cn(
                  "inline-flex items-center gap-1 rounded text-[11px] font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2",
                  isHero
                    ? "text-[#93C5FD] hover:text-white focus-visible:ring-[#60A5FA]"
                    : "text-text-secondary hover:text-primary focus-visible:ring-primary",
                )}
              >
                <span>{drilldownLabel}</span>
                <ArrowRight className="h-3 w-3 shrink-0" aria-hidden="true" />
              </Link>
            ) : null}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
