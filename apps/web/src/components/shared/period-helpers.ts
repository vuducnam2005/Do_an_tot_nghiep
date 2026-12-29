import type { ProfitQuery } from "@/lib/api/profit-client";
import { formatForecastDateRangeVi } from "@/lib/formatters/retail";
import type { DayRange } from "@/types/profit";

export type PeriodPreset = "today" | "7" | "30" | "90" | "month" | "custom";

export interface PeriodChoice {
  preset: PeriodPreset;
  from: string | null;
  to: string | null;
}

export const PERIOD_LABELS: Record<PeriodPreset, string> = {
  today: "Hôm nay",
  "7": "7 ngày",
  "30": "30 ngày",
  "90": "90 ngày",
  month: "Tháng này",
  custom: "Tùy chọn",
};

export const DASHBOARD_PERIOD_PRESETS: readonly PeriodPreset[] = [
  "today",
  "7",
  "30",
  "month",
  "custom",
];

const ISO_DAY = /^\d{4}-\d{2}-\d{2}$/;

export function readPeriod(
  params: { get: (name: string) => string | null },
  options?: { defaultPreset?: PeriodPreset },
): PeriodChoice {
  const defaultPreset = options?.defaultPreset ?? "30";
  const day = (name: string) => {
    const raw = params.get(name);
    return raw && ISO_DAY.test(raw) ? raw : null;
  };
  const from = day("from");
  const to = day("to");
  const raw = params.get("period");
  if (raw === "custom" || (raw === null && from && to)) return { preset: "custom", from, to };
  if (raw === "today" || raw === "7" || raw === "30" || raw === "90" || raw === "month") {
    return { preset: raw, from: null, to: null };
  }
  return {
    preset: defaultPreset,
    from: null,
    to: null,
  };
}

/** The dates to ask for; a half-finished custom range keeps the last 30 days. */
export function periodQuery(
  choice: PeriodChoice,
): Pick<ProfitQuery, "startDate" | "endDate" | "lastDays" | "monthToDate" | "today"> {
  if (choice.preset === "today") return { today: true };
  if (choice.preset === "month") return { monthToDate: true };
  if (choice.preset === "custom" && choice.from && choice.to && choice.from <= choice.to) {
    return { startDate: choice.from, endDate: choice.to };
  }
  return { lastDays: choice.preset === "7" ? 7 : choice.preset === "90" ? 90 : 30 };
}

export function describePeriod(period: DayRange | null): string {
  return period ? formatForecastDateRangeVi(period.start_date, period.end_date) : "";
}
