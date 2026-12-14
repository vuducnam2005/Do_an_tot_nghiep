import type {
  HealthDataAvailability,
  HealthGrade,
  HealthPillarKey,
  HealthWindowDays,
} from "@/types/health";

export interface HealthGradeMeta {
  labelVi: string;
  badgeVariant: "success" | "default" | "warning" | "danger";
  barClass: string;
  ringClass: string;
  scoreTextClass: string;
}

export const HEALTH_WINDOW_OPTIONS: readonly {
  value: HealthWindowDays;
  labelVi: string;
}[] = [
  { value: 7, labelVi: "7 ngày" },
  { value: 30, labelVi: "30 ngày" },
  { value: 90, labelVi: "90 ngày" },
] as const;

export const PILLAR_SHORT_LABELS_VI: Readonly<Record<HealthPillarKey, string>> = {
  revenue_growth: "Doanh thu",
  profitability_margin: "Lợi nhuận",
  inventory_supply: "Tồn kho",
  portfolio_balance: "Cơ cấu",
  operational_stability: "Vận hành",
  data_and_forecast: "Dữ liệu & Dự báo",
};

export const PILLAR_ORDER: readonly HealthPillarKey[] = [
  "revenue_growth",
  "profitability_margin",
  "inventory_supply",
  "portfolio_balance",
  "operational_stability",
  "data_and_forecast",
] as const;

export function getHealthGradeMeta(grade: HealthGrade): HealthGradeMeta {
  switch (grade) {
    case "EXCELLENT":
      return {
        labelVi: "Rất khỏe",
        badgeVariant: "success",
        barClass: "bg-secondary",
        ringClass: "border-success-border bg-success-bg/70",
        scoreTextClass: "text-success-text",
      };
    case "GOOD":
      return {
        labelVi: "Ổn định",
        badgeVariant: "default",
        barClass: "bg-primary",
        ringClass: "border-primary/25 bg-primary-soft/60",
        scoreTextClass: "text-primary",
      };
    case "WATCH":
      return {
        labelVi: "Cần chú ý",
        badgeVariant: "warning",
        barClass: "bg-tertiary",
        ringClass: "border-warning-border bg-warning-bg/75",
        scoreTextClass: "text-warning-text",
      };
    case "CRITICAL":
    default:
      return {
        labelVi: "Cảnh báo rủi ro",
        badgeVariant: "danger",
        barClass: "bg-danger-text",
        ringClass: "border-danger-border bg-danger-bg/75",
        scoreTextClass: "text-danger-text",
      };
  }
}

export function getHealthDataAvailabilityLabel(
  availability: HealthDataAvailability,
): string {
  switch (availability) {
    case "FULL":
      return "Đủ dữ liệu";
    case "PARTIAL":
      return "Tái chuẩn hóa một phần";
    case "LIMITED":
    default:
      return "Dữ liệu hạn chế";
  }
}

export function formatHealthScore(score: number): string {
  return Number.isFinite(score) ? score.toFixed(1) : "0.0";
}

export function clampScoreWidthPct(score: number): number {
  if (!Number.isFinite(score)) return 0;
  return Math.max(4, Math.min(100, Math.round(score)));
}

export function parseHealthWindowParam(raw: string | null): HealthWindowDays {
  if (raw === "7") return 7;
  if (raw === "90") return 90;
  return 30;
}
