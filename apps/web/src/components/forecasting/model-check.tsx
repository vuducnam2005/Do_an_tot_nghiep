"use client";

import { Crosshair, Gauge, Scale, Target } from "lucide-react";
import { Panel } from "@/components/charts/chart-parts";
import { LevelColumns } from "@/components/charts/level-columns";
import { RankedBars } from "@/components/charts/ranked-bars";
import {
  formatForecastLimitation,
  mapForecastMethodLabelVi,
} from "@/components/forecasting/forecast-helpers";
import { describeDay, showFigure } from "@/components/forecasting/forecast-look";
import { FigureCard, FigureRow } from "@/components/shared/figure-card";
import { EmptyNote } from "@/components/shared/load-state";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDateVi, formatPercentVi } from "@/lib/formatters/retail";
import type { ScopedEvaluationResponse, ScopedForecastResponse } from "@/types/forecasting";

const percent = (ratio: number | null) => (ratio === null ? "—" : formatPercentVi(ratio * 100));

function DayTable({ forecast }: { forecast: ScopedForecastResponse }) {
  const metric = forecast.target_metric;
  const head = "px-3 py-2 text-right font-semibold whitespace-nowrap";
  return (
    <div className="max-h-96 overflow-auto">
      <table className="w-full text-sm tabular-nums" data-testid="forecast-days">
        <thead className="sticky top-0 bg-surface text-xs text-text-secondary">
          <tr className="border-b border-border">
            <th className="py-2 pr-3 text-left font-semibold">Ngày</th>
            <th className={head}>Dự báo</th>
            <th className={head}>Thấp nhất</th>
            <th className={head}>Cao nhất</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border">
          {forecast.predictions.map((day) => (
            <tr key={day.date}>
              <td className="py-2 pr-3 whitespace-nowrap text-on-surface">
                {describeDay(day.date)}
              </td>
              <td className="px-3 py-2 text-right font-semibold whitespace-nowrap text-on-surface">
                {showFigure(day.predicted_value, metric)}
              </td>
              <td className="px-3 py-2 text-right whitespace-nowrap text-text-secondary">
                {day.lower_bound === null ? "—" : showFigure(day.lower_bound, metric)}
              </td>
              <td className="px-3 py-2 text-right whitespace-nowrap text-text-secondary">
                {day.upper_bound === null ? "—" : showFigure(day.upper_bound, metric)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** How the forecast did on days it had not seen, beside the simple ways of guessing. */
export function ModelCheck({
  forecast,
  evaluation,
  loading,
}: {
  forecast: ScopedForecastResponse | null;
  evaluation: ScopedEvaluationResponse | null;
  loading: boolean;
}) {
  if (loading) return <Skeleton className="h-80 rounded-xl" />;
  if (!forecast || !evaluation) {
    return <EmptyNote title="Phạm vi này chưa có kết quả kiểm định" />;
  }
  const metric = forecast.target_metric;
  const methods = [...evaluation.holdout_candidates]
    .filter((item) => item.wape !== null)
    .sort((a, b) => (a.wape ?? 0) - (b.wape ?? 0));
  const used = methods.find((item) => item.is_champion);
  const window = evaluation.holdout_window;
  return (
    <div className="space-y-4" data-testid="model-check">
      <FigureRow label="Kết quả kiểm định">
        <FigureCard
          tone="violet"
          label="Sai số trung bình"
          icon={Gauge}
          value={percent(forecast.holdout_wape)}
          note={`So với tổng bán thật ${formatDateVi(window.test_target_start)}–${formatDateVi(window.test_target_end)}`}
        />
        <FigureCard
          tone="blue"
          label="Lệch trung bình mỗi ngày"
          icon={Crosshair}
          value={
            forecast.holdout_mae === null
              ? "—"
              : showFigure(Math.round(forecast.holdout_mae), metric)
          }
          note={
            forecast.holdout_rmse === null
              ? undefined
              : `Tính nặng ngày lệch lớn: ${showFigure(Math.round(forecast.holdout_rmse), metric)}`
          }
        />
        <FigureCard
          tone="teal"
          label="Khoảng tin cậy trúng thực tế"
          icon={Target}
          value={
            forecast.interval_status === "CALIBRATED"
              ? percent(forecast.empirical_coverage)
              : "Chưa hiệu chỉnh"
          }
          note={
            forecast.interval_status === "CALIBRATED"
              ? `Mục tiêu đặt ra ${percent(forecast.nominal_coverage)}`
              : "Chưa đủ ngày để tính khoảng tin cậy"
          }
        />
        <FigureCard
          tone={evaluation.ml_beats_best_baseline_holdout ? "green" : "amber"}
          label="So với cách tính đơn giản"
          icon={Scale}
          value={evaluation.ml_beats_best_baseline_holdout ? "Tốt hơn" : "Chưa tốt hơn"}
          note={`Đang dùng: ${mapForecastMethodLabelVi(evaluation.champion_model_type)}`}
        />
      </FigureRow>
      <div className="grid gap-4 xl:grid-cols-2">
        <Panel
          title="Sai số của từng cách tính"
          note="Thanh càng ngắn càng sát thực tế, cách đang dùng được tô đậm"
        >
          <RankedBars
            label="Sai số của từng cách tính"
            color="var(--chart-margin)"
            selectedId={used?.model_type}
            bars={methods.map((item) => ({
              id: item.model_type,
              label: mapForecastMethodLabelVi(item.model_type),
              value: (item.wape ?? 0) * 100,
              valueText: percent(item.wape),
              note: item.is_champion ? "Đang dùng" : undefined,
            }))}
          />
        </Panel>
        <Panel title="Sai số theo từng ngày dự báo" note="Ngày càng xa càng khó đoán">
          <div className="overflow-x-auto">
            <div style={{ minWidth: evaluation.holdout_step_metrics.length * 46 }}>
              <LevelColumns
                label="Sai số theo từng ngày dự báo"
                columns={evaluation.holdout_step_metrics.map((step) => ({
                  id: String(step.step),
                  label: `Ngày ${step.step}`,
                  value: Math.round((step.wape ?? 0) * 100),
                  tone: "violet",
                }))}
              />
            </div>
          </div>
          <p className="mt-2 text-xs text-text-secondary">Đơn vị: %</p>
        </Panel>
      </div>
      <Panel title="Số dự báo từng ngày">
        <DayTable forecast={forecast} />
      </Panel>
      {evaluation.limitations.length > 0 ? (
        <Panel title="Giới hạn cần biết">
          <ul className="list-disc space-y-1 pl-5 text-sm text-text-secondary">
            {evaluation.limitations.map((item) => (
              <li key={item}>{formatForecastLimitation(item)}</li>
            ))}
          </ul>
        </Panel>
      ) : null}
    </div>
  );
}
