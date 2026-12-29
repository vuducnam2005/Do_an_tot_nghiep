"use client";

import { Suspense, lazy, useState } from "react";
import { CalendarClock, CalendarDays, ChevronDown, Gauge, Hourglass, Sparkles } from "lucide-react";
import { Panel } from "@/components/charts/chart-parts";
import { DecisionList } from "@/components/decisions/decision-list";
import { BranchForecastChart } from "@/components/forecasting/branch-forecast-chart";
import { ForecastHeroChart } from "@/components/forecasting/forecast-hero-chart";
import {
  METRICS,
  describeDay,
  describeError,
  describeWindow,
  explainMissing,
  readTarget,
  showFigure,
  showShort,
  summarizeDays,
  type ForecastTarget,
} from "@/components/forecasting/forecast-look";
import { ForecastScopeBar } from "@/components/forecasting/forecast-scope-bar";
import { ChangeBadge } from "@/components/shared/change-badge";
import { DataStatusBar } from "@/components/shared/data-status-bar";
import { FigureCard, FigureRow } from "@/components/shared/figure-card";
import { LoadError } from "@/components/shared/load-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchForecastChoices,
  fetchScopedForecastLatest,
  triggerScopedForecastTrain,
} from "@/lib/api/client";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import { cn } from "@/lib/utils";
import type { ScopedForecastResponse } from "@/types/forecasting";

const TechnicalDetails = lazy(() =>
  import("@/components/forecasting/technical-details").then((module) => ({
    default: module.TechnicalDetails,
  })),
);

const LOAD_FAILED = "Chưa tải được dự báo. Vui lòng thử lại.";

export interface ForecastAccess {
  isScoped: boolean;
  canTrain: boolean;
  canManageVersions: boolean;
  canViewDecisions: boolean;
}

function Figures({ forecast }: { forecast: ScopedForecastResponse }) {
  const metric = forecast.target_metric;
  const { peak, low, high } = summarizeDays(forecast);
  const error = describeError(forecast);
  return (
    <FigureRow label="Con số chính của kỳ dự báo">
      <FigureCard
        hero
        testId="forecast-total"
        label={`Tổng dự báo ${forecast.horizon} ngày tới`}
        icon={Sparkles}
        value={showFigure(forecast.total_predicted_value ?? 0, metric)}
        change={<ChangeBadge value={forecast.change_pct} />}
        note={
          forecast.previous_total_value === null
            ? describeWindow(forecast)
            : `${describeWindow(forecast)} · kỳ liền trước ${showShort(forecast.previous_total_value, metric)}`
        }
      />
      <FigureCard
        testId="forecast-average"
        tone="teal"
        label="Trung bình mỗi ngày"
        icon={CalendarDays}
        value={showFigure(forecast.average_daily_predicted ?? 0, metric)}
        note={
          low === null || high === null
            ? "Chưa đủ căn cứ để ước lượng khoảng dao động"
            : `Dao động ${showShort(low, metric)} – ${showShort(high, metric)}`
        }
      />
      <FigureCard
        testId="forecast-peak"
        tone="orange"
        label="Ngày cao điểm"
        icon={CalendarClock}
        value={peak ? describeDay(peak.date) : "Đều các ngày"}
        note={
          peak
            ? `Khoảng ${showFigure(peak.predicted_value, metric)}`
            : "Nhu cầu dự kiến không dồn vào ngày nào"
        }
      />
      <FigureCard
        testId="forecast-error"
        tone="violet"
        label="Độ tin cậy thực nghiệm"
        icon={Gauge}
        value={error ? `Sai số ${error}` : "—"}
        note={
          forecast.interval_status === "CALIBRATED"
            ? "Sai số thử nghiệm · Đã hiệu chỉnh khoảng tin cậy"
            : "Sai số trên những ngày đã biết kết quả"
        }
      />
    </FigureRow>
  );
}

function MissingForecast({
  forecast,
  canTrain,
  busy,
  onTrain,
  onHorizon,
}: {
  forecast: ScopedForecastResponse;
  canTrain: boolean;
  busy: boolean;
  onTrain: () => void;
  onHorizon: (days: 7 | 14) => void;
}) {
  const { title, text } = explainMissing(forecast);
  const shorter = forecast.status === "INSUFFICIENT_DATA" && forecast.horizon > 7;
  return (
    <section
      data-testid="forecast-missing"
      className="tone-amber flex flex-wrap items-center gap-4 rounded-xl border border-[var(--tone)] bg-[var(--tone-soft)] p-5"
    >
      <Hourglass className="h-7 w-7 shrink-0 text-[var(--tone-text)]" aria-hidden="true" />
      <div className="min-w-0 flex-1 basis-64">
        <h2 className="text-base font-semibold text-on-surface">{title}</h2>
        <p className="mt-0.5 text-sm text-text-secondary">{text}</p>
      </div>
      {shorter ? (
        <Button size="sm" onClick={() => onHorizon(forecast.horizon === 30 ? 14 : 7)}>
          Xem dự báo {forecast.horizon === 30 ? 14 : 7} ngày
        </Button>
      ) : canTrain && forecast.status !== "INSUFFICIENT_DATA" ? (
        <Button size="sm" disabled={busy} onClick={onTrain}>
          {busy ? "Đang gửi yêu cầu…" : "Lập dự báo ngay"}
        </Button>
      ) : null}
    </section>
  );
}

/** The coming days for the chain or one store: how much, which day peaks, which store needs goods first. */
export function ForecastView({ access }: { access: ForecastAccess }) {
  const [params, update] = useUrlParams();
  const asked = readTarget(params);
  const [notice, setNotice] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const choices = useRequest(
    `${asked.metric}|${asked.horizon}`,
    (signal) => fetchForecastChoices(asked.metric, asked.horizon, signal),
    LOAD_FAILED,
    "forecast-choices",
  );
  const branches = choices.data?.branches ?? [];
  const isBranch = access.isScoped || asked.scopeType === "location";
  const target: ForecastTarget = {
    ...asked,
    scopeType: isBranch ? "location" : asked.scopeType,
    locationId: isBranch
      ? (branches.find((item) => item.location_id === asked.locationId)?.location_id ??
        branches[0]?.location_id ??
        null)
      : null,
  };
  const { data, error, loading, reload } = useRequest(
    isBranch && !target.locationId
      ? null
      : JSON.stringify([
          target.scopeType,
          target.category,
          target.productId,
          target.locationId,
          target.metric,
          target.horizon,
        ]),
    (signal) =>
      fetchScopedForecastLatest(
        {
          scopeType: target.scopeType,
          category: target.category ?? undefined,
          productId: target.productId ?? undefined,
          locationId: target.locationId ?? undefined,
          targetMetric: target.metric,
          horizon: target.horizon,
        },
        signal,
      ),
    LOAD_FAILED,
    "forecast",
  );

  function choose(changes: Partial<ForecastTarget>) {
    const next = { ...target, ...changes };
    update({
      scope_type: next.scopeType === "overall" ? null : next.scopeType,
      category: next.scopeType === "category" ? next.category : null,
      product_id: next.scopeType === "product" ? next.productId : null,
      location_id: next.scopeType === "location" ? next.locationId : null,
      target_metric: next.metric === "revenue" ? null : next.metric,
      horizon: next.horizon === 7 ? null : String(next.horizon),
    });
  }

  async function train() {
    setBusy(true);
    setNotice(null);
    try {
      const sent = await triggerScopedForecastTrain(
        access.isScoped
          ? { scopes: ["location"], location_ids: target.locationId ? [target.locationId] : [] }
          : target.scopeType === "product" && target.productId
            ? { scopes: ["product"], product_ids: [target.productId] }
            : { scopes: ["overall", "category", "product", "location"], products_limit: 100 },
      );
      setNotice({ ok: true, text: sent.message_vi });
    } catch (caught) {
      setNotice({ ok: false, text: formatUserFacingError(caught) });
    } finally {
      setBusy(false);
    }
  }

  const technical = params.get("view");
  const reloadAll = () => {
    choices.reload();
    reload();
  };
  useRealtimeDomains(
    ["sales", "decisions_alerts", "org_ops", "inventory"],
    () => {
      choices.reload({ silent: true });
      reload({ silent: true });
    },
    { debounceMs: 350 },
  );
  const metric = METRICS.find((item) => item.value === target.metric) ?? METRICS[0];
  const subject =
    target.scopeType === "overall"
      ? "Toàn hệ thống"
      : (data?.location_name ?? data?.product_name ?? data?.category ?? "");
  const hasForecast = Boolean(data && data.predictions.length > 0);
  const failed = error ?? (isBranch && !target.locationId ? choices.error : null);

  return (
    <div className="space-y-4" data-testid="forecast-view">
      <DataStatusBar quiet onNewFigures={reloadAll} />
      <ForecastScopeBar
        target={target}
        choices={choices.data}
        isScoped={access.isScoped}
        productName={data?.product_name ?? null}
        onChange={choose}
      />
      {failed ? <LoadError message={failed} onRetry={reloadAll} /> : null}
      {notice ? (
        <p
          role={notice.ok ? "status" : "alert"}
          className={cn(
            "rounded-lg px-3 py-2 text-sm",
            notice.ok ? "bg-success-bg text-success-text" : "bg-danger-bg text-danger-text",
          )}
        >
          {notice.text}
        </p>
      ) : null}

      {!data ? (
        failed ? null : (
          <div className="space-y-4" aria-busy="true" aria-label="Đang tải dự báo">
            <Skeleton className="h-28 rounded-xl" />
            <Skeleton className="h-96 rounded-xl" />
          </div>
        )
      ) : (
        <div className={cn("space-y-4 transition-opacity", loading && "opacity-60")}>
          {hasForecast ? (
            <>
              <Figures forecast={data} />
              {data.status === "SOURCE_MISMATCH" ||
              data.forecast_window_status === "HISTORICAL_PAST" ? (
                <p className="tone-amber rounded-lg bg-[var(--tone-soft)] px-3 py-2 text-sm text-[var(--tone-text)]">
                  {data.forecast_window_status === "HISTORICAL_PAST"
                    ? data.forecast_window_note_vi
                    : data.readiness_message_vi}
                </p>
              ) : null}
            </>
          ) : (
            <MissingForecast
              forecast={data}
              canTrain={access.canTrain}
              busy={busy}
              onTrain={() => void train()}
              onHorizon={(horizon) => choose({ horizon })}
            />
          )}
          {data.historical_context.length > 0 || hasForecast ? (
            <Panel
              testId="forecast-hero"
              title={`${metric.label} · ${subject}`}
              note={
                hasForecast
                  ? "Bên trái là số đã bán, bên phải là dự báo"
                  : "Số đã bán trong những ngày gần nhất"
              }
            >
              <ForecastHeroChart forecast={data} />
            </Panel>
          ) : null}
        </div>
      )}

      <div
        className={cn(
          "grid gap-4",
          target.scopeType === "overall" &&
            access.canViewDecisions &&
            "xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]",
        )}
      >
        {target.scopeType === "overall" &&
        branches.some((item) => item.total_predicted_value !== null) ? (
          <Panel
            testId="forecast-branches-chart"
            title={`Dự báo giữa ${branches.length} cơ sở`}
            note="Mỗi cơ sở được dự báo riêng nên cộng lại có thể lệch đôi chút so với tổng"
          >
            <BranchForecastChart
              branches={branches}
              metric={target.metric}
              horizon={target.horizon}
              canDecide={access.canViewDecisions}
            />
          </Panel>
        ) : null}
        {access.canViewDecisions && (target.scopeType === "overall" || target.locationId) ? (
          <Panel testId="forecast-decisions" title="Chuẩn bị cho kỳ tới">
            <DecisionList
              locationId={target.locationId}
              size={4}
              calm="Không có việc nào cần quyết định lúc này."
            />
          </Panel>
        ) : null}
      </div>

      <div className="border-t border-border pt-3">
        <button
          type="button"
          aria-expanded={technical !== null}
          data-testid="forecast-technical"
          onClick={() => update({ view: technical === null ? "quality" : null })}
          className="inline-flex h-9 cursor-pointer items-center gap-1.5 rounded-lg px-2 text-sm font-medium text-text-secondary hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          Chi tiết kỹ thuật mô hình
          <ChevronDown
            className={cn("h-4 w-4 transition-transform", technical !== null && "rotate-180")}
            aria-hidden="true"
          />
        </button>
        {technical !== null ? (
          <Suspense fallback={<Skeleton className="mt-3 h-80 rounded-xl" />}>
            <TechnicalDetails
              target={target}
              access={access}
              forecast={data}
              loading={loading}
              busy={busy}
              view={technical}
              onView={(view) => update({ view })}
              onTrain={() => void train()}
              onVersionChanged={reloadAll}
            />
          </Suspense>
        ) : null}
      </div>
    </div>
  );
}
