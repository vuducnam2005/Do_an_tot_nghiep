import { ArrowDownRight, ArrowUpRight, Minus } from "lucide-react";
import { formatPercentVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";

/** Up, down or unchanged against the earlier period. Draws nothing when there is nothing to compare with. */
export function ChangeBadge({
  value,
  unit = "percent",
  className,
}: {
  value: number | null | undefined;
  unit?: "percent" | "points";
  className?: string;
}) {
  if (value === null || value === undefined) return null;
  const flat = Math.abs(value) < 0.05;
  const Icon = flat ? Minus : value > 0 ? ArrowUpRight : ArrowDownRight;
  const amount = formatPercentVi(Math.abs(value));
  return (
    <span
      className={cn(
        "inline-flex shrink-0 items-center gap-0.5 rounded-full px-1.5 py-0.5 text-xs font-semibold whitespace-nowrap tabular-nums",
        flat
          ? "bg-surface-subtle text-text-secondary"
          : value > 0
            ? "bg-success-bg text-success-text"
            : "bg-danger-bg text-danger-text",
        className,
      )}
    >
      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
      <span className="sr-only">{flat ? "Không đổi" : value > 0 ? "Tăng" : "Giảm"}</span>
      {flat ? "Không đổi" : unit === "points" ? `${amount.slice(0, -1)} đpt` : amount}
    </span>
  );
}
