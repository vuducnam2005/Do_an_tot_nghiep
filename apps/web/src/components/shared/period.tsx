"use client";

import {
  DASHBOARD_PERIOD_PRESETS,
  PERIOD_LABELS,
  describePeriod,
  periodQuery,
  readPeriod,
  type PeriodChoice,
  type PeriodPreset,
} from "@/components/shared/period-helpers";
import { FILTER_CONTROL, Segmented } from "@/components/ui/segmented";
import { cn } from "@/lib/utils";
import type { DayRange } from "@/types/profit";

export {
  DASHBOARD_PERIOD_PRESETS,
  describePeriod,
  periodQuery,
  readPeriod,
  type PeriodChoice,
  type PeriodPreset,
};

const USUAL: readonly PeriodPreset[] = DASHBOARD_PERIOD_PRESETS;

export function PeriodPicker({
  choice,
  range,
  presets = USUAL,
  defaultPreset = "30",
  onChange,
}: {
  choice: PeriodChoice;
  /** Days with recorded sales: nothing outside them can be chosen. */
  range: DayRange | null;
  presets?: readonly PeriodPreset[];
  /** Preset represented by a clean URL without `?period=...`. */
  defaultPreset?: PeriodPreset;
  onChange: (changes: Record<"period" | "from" | "to", string | null>) => void;
}) {
  return (
    <div className="flex flex-wrap items-center gap-2">
      <Segmented
        label="Kỳ xem"
        options={presets.map((value) => {
          const isTodayOption = value === "today";
          const isActiveToday = isTodayOption && choice.preset === "today";
          return {
            value,
            ariaLabel: PERIOD_LABELS[value],
            testId: `period-${value}`,
            label: isTodayOption ? (
              <span className="inline-flex items-center gap-1.5">
                {isActiveToday ? (
                  <span
                    aria-hidden="true"
                    className="relative inline-flex h-2 w-2 shrink-0 items-center justify-center"
                  >
                    <span className="rda-live-dot-halo absolute inset-0 rounded-full bg-emerald-500" />
                    <span className="relative h-2 w-2 rounded-full bg-emerald-500" />
                  </span>
                ) : null}
                <span>{PERIOD_LABELS[value]}</span>
              </span>
            ) : (
              PERIOD_LABELS[value]
            ),
          };
        })}
        value={choice.preset}
        onChange={(preset) =>
          onChange({
            period: preset === defaultPreset ? null : preset,
            from: preset === "custom" ? (choice.from ?? range?.start_date ?? null) : null,
            to: preset === "custom" ? (choice.to ?? range?.end_date ?? null) : null,
          })
        }
      />
      {choice.preset === "custom" ? (
        <div className="flex items-center gap-1.5">
          <input
            type="date"
            aria-label="Từ ngày"
            className={cn(FILTER_CONTROL, "w-36 px-2 tabular-nums")}
            value={choice.from ?? ""}
            min={range?.start_date}
            max={choice.to ?? range?.end_date}
            onChange={(event) =>
              onChange({ period: "custom", from: event.target.value || null, to: choice.to })
            }
          />
          <span className="text-text-muted">–</span>
          <input
            type="date"
            aria-label="Đến ngày"
            className={cn(FILTER_CONTROL, "w-36 px-2 tabular-nums")}
            value={choice.to ?? ""}
            min={choice.from ?? range?.start_date}
            max={range?.end_date}
            onChange={(event) =>
              onChange({ period: "custom", from: choice.from, to: event.target.value || null })
            }
          />
        </div>
      ) : null}
    </div>
  );
}
