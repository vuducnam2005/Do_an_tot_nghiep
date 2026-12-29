import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatDateVi,
  formatNumberVi,
  formatPercentVi,
  formatShortDateVi,
} from "@/lib/formatters/retail";
import type {
  ForecastHorizon,
  ForecastScopeType,
  ForecastTargetMetric,
  ScopedForecastPoint,
  ScopedForecastResponse,
} from "@/types/forecasting";

export const METRICS: readonly { value: ForecastTargetMetric; label: string; unit: string }[] = [
  { value: "revenue", label: "Doanh thu", unit: "₫" },
  { value: "quantity", label: "Sản lượng", unit: "sản phẩm" },
  { value: "order_count", label: "Số đơn", unit: "đơn" },
];

export const HORIZONS: readonly { value: ForecastHorizon; label: string }[] = [
  { value: 7, label: "7 ngày tới" },
  { value: 14, label: "14 ngày tới" },
  { value: 30, label: "30 ngày tới" },
];

/** What the forecast on screen is about. */
export interface ForecastTarget {
  scopeType: ForecastScopeType;
  category: string | null;
  productId: string | null;
  locationId: string | null;
  metric: ForecastTargetMetric;
  horizon: ForecastHorizon;
}

export function readTarget(params: URLSearchParams): ForecastTarget {
  const scope = params.get("scope_type");
  const productId = params.get("product_id");
  const category = params.get("category");
  const locationId = params.get("location_id");
  const horizon = Number(params.get("horizon"));
  return {
    scopeType:
      scope === "product" && productId
        ? "product"
        : scope === "category" && category
          ? "category"
          : scope === "location"
            ? "location"
            : "overall",
    category,
    productId,
    locationId,
    metric: METRICS.find((item) => item.value === params.get("target_metric"))?.value ?? "revenue",
    horizon: horizon === 14 || horizon === 30 ? horizon : 7,
  };
}

export function showFigure(value: number, metric: ForecastTargetMetric): string {
  if (metric === "revenue") return formatCurrencyVnd(value);
  return `${formatNumberVi(value)} ${METRICS.find((item) => item.value === metric)?.unit}`;
}

/** For axes and tight labels: 31,3 tr or 1.240. */
export function showShort(value: number, metric: ForecastTargetMetric): string {
  return metric === "revenue" ? formatCompactVnd(value) : formatNumberVi(value);
}

export function describeDay(iso: string): string {
  const name = new Date(`${iso}T00:00:00`).toLocaleDateString("vi-VN", { weekday: "long" });
  return `${name.charAt(0).toUpperCase()}${name.slice(1)}, ${formatShortDateVi(iso)}`;
}

/** The busiest day, when there is one, and the lowest and highest day the forecast allows for. */
export function summarizeDays(forecast: ScopedForecastResponse): {
  peak: ScopedForecastPoint | null;
  low: number | null;
  high: number | null;
} {
  const days = forecast.predictions;
  const calibrated =
    forecast.interval_status === "CALIBRATED" &&
    days.length > 0 &&
    days.every((day) => day.lower_bound !== null && day.upper_bound !== null);
  const top = days.reduce<ScopedForecastPoint | null>(
    (best, day) => (best && best.predicted_value >= day.predicted_value ? best : day),
    null,
  );
  const least = Math.min(...days.map((day) => day.predicted_value));
  return {
    // Days within 2% of each other have no peak worth preparing for
    peak: top && top.predicted_value > least * 1.02 ? top : null,
    low: calibrated ? Math.min(...days.map((day) => day.lower_bound ?? 0)) : null,
    high: calibrated ? Math.max(...days.map((day) => day.upper_bound ?? 0)) : null,
  };
}

/** How far off the forecast was on days it had not seen. The complement is not called an accuracy. */
export function describeError(forecast: ScopedForecastResponse): string | null {
  const ratio = forecast.holdout_wape;
  return ratio === null ? null : formatPercentVi(ratio * 100);
}

/** Why there is no forecast, and when there will be one. */
export function explainMissing(forecast: ScopedForecastResponse): { title: string; text: string } {
  const length = `${forecast.horizon} ngày`;
  if (forecast.status === "INSUFFICIENT_DATA") {
    const missing = forecast.minimum_required_days - forecast.observed_days;
    return {
      title: `Chưa đủ lịch sử bán để dự báo ${length}`,
      text:
        missing > 0
          ? `Cần ít nhất ${formatNumberVi(forecast.minimum_required_days)} ngày bán liên tục, hiện có ${formatNumberVi(forecast.observed_days)} ngày. Còn thiếu ${formatNumberVi(missing)} ngày.`
          : "Mặt hàng này bán quá thưa nên chưa thể dự báo đáng tin.",
    };
  }
  if (forecast.status === "SOURCE_MISMATCH") {
    return {
      title: "Dự báo cần được cập nhật",
      text: "Số bán đã thay đổi nhiều so với lần lập dự báo gần nhất.",
    };
  }
  return {
    title: `Chưa lập dự báo ${length} cho phạm vi này`,
    text: "Dự báo được lập tự động mỗi đêm cho toàn chuỗi, từng cơ sở, nhóm hàng và các mặt hàng bán chạy.",
  };
}

export interface ForecastDay {
  date: string;
  actual: number | null;
  predicted: number | null;
  /** Lowest and highest value the day may take. */
  band: [number, number] | null;
}

function nextDay(iso: string): string {
  const day = new Date(`${iso}T00:00:00Z`);
  day.setUTCDate(day.getUTCDate() + 1);
  return day.toISOString().slice(0, 10);
}

/** One entry per calendar day: a day without a record stays empty instead of becoming a zero. */
export function buildDays(forecast: ScopedForecastResponse): ForecastDay[] {
  const sold = new Map(forecast.historical_context.map((day) => [day.date, day.actual_value]));
  const ahead = new Map(forecast.predictions.map((day) => [day.date, day]));
  const dates = [...sold.keys(), ...ahead.keys()].sort();
  const last = dates.at(-1);
  const calibrated = forecast.interval_status === "CALIBRATED";
  const days: ForecastDay[] = [];
  for (let date = dates[0]; date && last && date <= last; date = nextDay(date)) {
    const day = ahead.get(date);
    const actual = sold.get(date) ?? day?.actual_value ?? null;
    // The forecast line starts at the last real day, so the two lines meet
    const joins = !day && date === forecast.cutoff_date && ahead.size > 0 ? actual : null;
    days.push({
      date,
      actual,
      predicted: day?.predicted_value ?? joins,
      band:
        calibrated && day && day.lower_bound !== null && day.upper_bound !== null
          ? [day.lower_bound, day.upper_bound]
          : joins === null
            ? null
            : [joins, joins],
    });
  }
  return days;
}

export function describeWindow(forecast: ScopedForecastResponse): string | null {
  if (!forecast.forecast_start_date || !forecast.forecast_end_date) return null;
  return `${formatShortDateVi(forecast.forecast_start_date)}–${formatDateVi(forecast.forecast_end_date)}`;
}
