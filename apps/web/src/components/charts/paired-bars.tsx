import { cn } from "@/lib/utils";

export interface PairedBar {
  id: string;
  label: string;
  first: number;
  second: number | null;
  firstText: string;
  secondText: string | null;
}

/** Two amounts per name on one scale: revenue, and the part of it that stays as profit. */
export function PairedBars({
  bars,
  label,
  firstColor,
  secondColor,
}: {
  bars: readonly PairedBar[];
  label: string;
  firstColor: string;
  secondColor: string;
}) {
  const largest = Math.max(
    1,
    ...bars.map((bar) => Math.max(Math.abs(bar.first), Math.abs(bar.second ?? 0))),
  );
  const width = (value: number) =>
    `${Math.max((Math.abs(value) / largest) * 100, value === 0 ? 0 : 1)}%`;
  return (
    <ul aria-label={label} className="space-y-3">
      {bars.map((bar) => (
        <li key={bar.id}>
          <span className="flex flex-wrap items-baseline justify-between gap-x-3 text-sm">
            <span className="min-w-0 truncate font-medium text-on-surface">{bar.label}</span>
            <span className="ml-auto shrink-0 text-right tabular-nums">
              <span className="font-bold text-on-surface">{bar.firstText}</span>
              {bar.secondText ? (
                <span
                  className={cn(
                    "ml-2 text-xs font-semibold",
                    (bar.second ?? 0) < 0 ? "text-danger-text" : "text-success-text",
                  )}
                >
                  {bar.secondText}
                </span>
              ) : null}
            </span>
          </span>
          <span className="mt-1 block space-y-0.5" aria-hidden="true">
            <span
              className="block h-2 rounded-r-sm"
              style={{ width: width(bar.first), backgroundColor: firstColor }}
            />
            {bar.second === null ? null : (
              <span
                className="block h-2 rounded-r-sm"
                style={{
                  width: width(bar.second),
                  backgroundColor: bar.second < 0 ? "var(--chart-loss)" : secondColor,
                }}
              />
            )}
          </span>
        </li>
      ))}
    </ul>
  );
}
