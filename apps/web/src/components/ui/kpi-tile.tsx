import Link from "next/link";
import { cn } from "@/lib/utils";

export type KpiTone = "danger" | "warning" | "primary" | "teal" | "success" | "neutral";

const BAR: Record<KpiTone, string> = {
  danger: "bg-[var(--badge-count-bg)]",
  warning: "bg-tertiary",
  primary: "bg-primary",
  teal: "bg-secondary",
  success: "bg-secondary",
  neutral: "bg-border-strong",
};

const CHIP: Record<KpiTone, string> = {
  danger: "bg-danger-bg text-danger-text",
  warning: "bg-warning-bg text-warning-text",
  primary: "bg-primary-soft text-primary",
  teal: "bg-secondary-soft text-secondary",
  success: "bg-success-bg text-success-text",
  neutral: "bg-surface-subtle text-text-secondary",
};

const HIT_AREA =
  "absolute inset-0 rounded-xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary";

/** One number to read at a glance: short label, big figure, at most one short chip. */
export function KpiTile({
  label,
  value,
  chip,
  tone = "neutral",
  chipTone = tone,
  active = false,
  dense = false,
  onClick,
  href,
  help,
  title,
  testId,
}: {
  label: string;
  value: React.ReactNode;
  chip?: string | null;
  tone?: KpiTone;
  chipTone?: KpiTone;
  active?: boolean;
  /** Smaller figure, for strips of five or six tiles. */
  dense?: boolean;
  onClick?: () => void;
  href?: string;
  /** Usually a HelpPopover: the formula and exact figures live there. */
  help?: React.ReactNode;
  title?: string;
  testId?: string;
}) {
  const interactive = Boolean(onClick || href);
  return (
    <div
      data-testid={testId}
      className={cn(
        "relative flex h-full w-full min-w-0 flex-col justify-center rounded-xl border bg-surface py-3 pl-4 pr-2 text-left transition-colors",
        active ? "border-primary ring-1 ring-primary" : "border-border",
        interactive && !active && "hover:border-border-strong",
      )}
    >
      <span
        aria-hidden="true"
        className={cn("absolute inset-y-3 left-0 w-1 rounded-r-full", BAR[tone])}
      />
      {onClick ? (
        <button
          type="button"
          aria-label={label}
          aria-pressed={active}
          onClick={onClick}
          className={cn(HIT_AREA, "cursor-pointer")}
        />
      ) : href ? (
        <Link href={href} prefetch={false} aria-label={label} className={HIT_AREA} />
      ) : null}
      <div className="flex min-h-6 items-center gap-1 text-xs font-medium text-text-secondary">
        <span className="min-w-0">{label}</span>
        {help ? <span className="relative z-10 -my-1">{help}</span> : null}
      </div>
      <div className="pointer-events-none mt-0.5 flex flex-wrap items-baseline gap-x-2 gap-y-1">
        <span
          title={title}
          className={cn(
            "font-bold leading-tight tracking-tight whitespace-nowrap text-on-surface tabular-nums",
            dense ? "text-xl" : "text-2xl",
          )}
        >
          {value}
        </span>
        {chip ? (
          <span
            className={cn(
              "rounded-full px-2 py-0.5 text-[11px] font-semibold whitespace-nowrap",
              CHIP[chipTone],
            )}
          >
            {chip}
          </span>
        ) : null}
      </div>
    </div>
  );
}
