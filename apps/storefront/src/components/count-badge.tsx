"use client";

export interface CountBadgeProps {
  count: number | null | undefined;
  /** Vietnamese descriptor for screen readers and tooltip, e.g. "tin nhắn hỗ trợ chưa đọc". */
  label: string;
  size?: "xs" | "sm";
  pulse?: boolean;
  decorative?: boolean;
  testId?: string;
  className?: string;
}

export function formatBadgeCount(count: number | null | undefined): string | null {
  if (count === null || count === undefined || !Number.isFinite(count) || count <= 0) {
    return null;
  }
  const safe = Math.floor(count);
  return safe > 99 ? "99+" : String(safe);
}

export function CountBadge({
  count,
  label,
  size = "sm",
  pulse = false,
  decorative = false,
  testId,
  className = "",
}: CountBadgeProps) {
  const formatted = formatBadgeCount(count);
  if (!formatted) {
    return null;
  }
  const exact = Math.floor(Number(count));
  const fullText = `${exact.toLocaleString("vi-VN")} ${label}`;
  const sizeClass =
    size === "xs"
      ? "min-w-[16px] h-4 px-1 text-[10px] leading-none"
      : "min-w-[18px] h-[18px] px-1.5 text-[10px] leading-none";

  return (
    <span
      data-testid={testId}
      data-full-count={String(exact)}
      title={fullText}
      aria-label={decorative ? undefined : fullText}
      aria-hidden={decorative ? true : undefined}
      className={`inline-flex shrink-0 items-center justify-center rounded-full bg-[var(--badge-count-bg)] font-bold text-[var(--badge-count-text)] tabular-nums select-none ${sizeClass} ${
        pulse ? "sf-badge-pulse" : ""
      } ${className}`}
    >
      {formatted}
    </span>
  );
}
