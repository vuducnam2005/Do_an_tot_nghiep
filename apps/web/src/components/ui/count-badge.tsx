"use client";

import { formatUnreadBadgeCount } from "@/components/alerts/alert-helpers";
import type { AlertPulseLevel } from "@/components/alerts/alert-pulse";
import { cn } from "@/lib/utils";

export type CountBadgeTone = "danger" | "critical" | "warning" | "neutral";
export type CountBadgeSize = "xs" | "sm" | "icon";

export interface CountBadgeProps {
  count: number | null | undefined;
  /** Vietnamese descriptor for screen readers and tooltip, e.g. "thông báo chưa đọc". */
  label: string;
  tone?: CountBadgeTone;
  size?: CountBadgeSize;
  /** Soft finite pulse triggered strictly on newly arrived unread/unacknowledged alerts. */
  pulse?: AlertPulseLevel;
  /** Stable signature key so CSS animation only restarts when a genuinely new alert arrives. */
  pulseKey?: string | null;
  /** Set true when an enclosing link/button already announces the count in its aria-label. */
  decorative?: boolean;
  testId?: string;
  className?: string;
}

const TONE_CLASSES: Record<CountBadgeTone, string> = {
  danger: "bg-[var(--badge-count-bg)] text-[var(--badge-count-text)]",
  critical: "bg-[var(--badge-count-bg-critical)] text-[var(--badge-count-text)]",
  warning: "bg-[var(--badge-count-warning-bg)] text-[var(--badge-count-text)]",
  neutral: "bg-surface-subtle text-text-secondary border border-border",
};

const SIZE_CLASSES: Record<CountBadgeSize, string> = {
  xs: "min-w-[16px] h-4 px-1 text-[10px] leading-none",
  sm: "min-w-[18px] h-[18px] px-1.5 text-[10px] leading-none",
  icon: "min-w-[16px] h-4 px-1 text-[9.5px] leading-none ring-2 ring-navy-900",
};

export function CountBadge({
  count,
  label,
  tone = "danger",
  size = "sm",
  pulse = "none",
  pulseKey,
  decorative = false,
  testId,
  className,
}: CountBadgeProps) {
  const formatted = formatUnreadBadgeCount(count);
  if (!formatted) {
    return null;
  }

  const exactCount = Math.floor(Number(count));
  const fullText = `${exactCount.toLocaleString("vi-VN")} ${label}`;
  const pulseClass =
    pulse === "critical"
      ? "rda-alert-pulse-critical"
      : pulse === "warning"
        ? "rda-alert-pulse-warning"
        : "";

  return (
    <span
      key={pulse !== "none" && pulseKey ? `pulse-${pulseKey}` : "static"}
      data-testid={testId}
      data-full-count={String(exactCount)}
      data-pulse-level={pulse}
      title={fullText}
      aria-label={decorative ? undefined : fullText}
      aria-hidden={decorative ? true : undefined}
      className={cn(
        "inline-flex shrink-0 items-center justify-center rounded-full font-bold tabular-nums shadow-2xs select-none",
        TONE_CLASSES[tone],
        SIZE_CLASSES[size],
        pulseClass,
        className,
      )}
    >
      {formatted}
    </span>
  );
}
