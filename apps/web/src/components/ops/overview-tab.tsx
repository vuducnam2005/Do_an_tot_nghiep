"use client";

import Link from "next/link";
import { ArrowRight, ClipboardCheck, ListChecks, Megaphone, RefreshCw, Server } from "lucide-react";
import { Panel } from "@/components/charts/chart-parts";
import { ActionList } from "@/components/ops/action-list";
import { CLOSING_STATE } from "@/components/ops/ops-words";
import { StockCheckPanel } from "@/components/ops/stock-check-panel";
import { FigureCard, FigureRow, type Tone } from "@/components/shared/figure-card";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { ToneBadge } from "@/components/shared/tone-badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchBranchClosings, fetchForecastChoices, fetchHealth } from "@/lib/api/client";
import { fetchOpsKeyData, fetchStockCheck } from "@/lib/api/ops-client";
import { fetchPolicyBoard } from "@/lib/api/policy-client";
import { formatDateVi, formatMomentVi, formatNumberVi, shortStoreName } from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { cn } from "@/lib/utils";
import type { HealthDependencyCheck } from "@/types/dashboard";
import type { ScopedForecastChoicesResponse } from "@/types/forecasting";

const PARTS: Readonly<Record<string, string>> = {
  operational_db: "Cơ sở dữ liệu vận hành",
  analytics_store: "Kho dữ liệu phân tích",
  background_workers: "Xử lý nền",
  schema_alignment: "Cấu trúc dữ liệu",
};
const PART_STATE: Readonly<Record<HealthDependencyCheck["status"], { label: string; tone: Tone }>> = {
  HEALTHY: { label: "Hoạt động tốt", tone: "green" },
  DEGRADED: { label: "Chậm hoặc thiếu", tone: "amber" },
  UNHEALTHY: { label: "Đang gián đoạn", tone: "red" },
  NOT_CONFIGURED: { label: "Chưa bật", tone: "slate" },
};
const FORECAST_STATE: Readonly<
  Record<ScopedForecastChoicesResponse["suite_status"], { label: string; tone: Tone }>
> = {
  READY: { label: "Sẵn sàng", tone: "green" },
  NOT_TRAINED: { label: "Chưa học dữ liệu", tone: "amber" },
  SOURCE_MISMATCH: { label: "Cần học lại", tone: "amber" },
  NOT_READY: { label: "Chưa sẵn sàng", tone: "amber" },
};

function More({ href, children }: { href: string; children: React.ReactNode }) {
  return (
    <Link
      href={href}
      prefetch={false}
      className="inline-flex min-h-9 items-center gap-1.5 rounded-md text-sm font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
    >
      {children}
      <ArrowRight className="h-4 w-4" aria-hidden="true" />
    </Link>
  );
}

function Meter({ share, tone, label }: { share: number; tone: Tone; label: string }) {
  return (
    <span
      role="img"
      aria-label={label}
      className={`tone-${tone} block h-2 overflow-hidden rounded-full bg-surface-subtle`}
    >
      <span
        className="block h-full rounded-full bg-[var(--tone)]"
        style={{ width: `${Math.min(100, Math.max(0, share * 100))}%` }}
      />
    </span>
  );
}

function Line({ label, note, children }: { label: string; note?: string; children: React.ReactNode }) {
  return (
    <li className="flex items-center justify-between gap-3 py-2.5">
      <span className="min-w-0">
        <span className="block text-sm text-on-surface">{label}</span>
        {note ? <span className="block text-[13px] text-text-secondary tabular-nums">{note}</span> : null}
      </span>
      {children}
    </li>
  );
}

/** Whether the system, the stock figures, the decisions and the assistant all do their job today. */
export function OverviewTab({ canViewClosings }: { canViewClosings: boolean }) {
  const health = useRequest("health", fetchHealth, "Không kết nối được máy chủ ứng dụng.");
  const stock = useRequest("stock", fetchStockCheck, "Chưa tải được kết quả đối soát tồn kho.");
  const key = useRequest("key", fetchOpsKeyData, "Chưa tải được số liệu vận hành.");
  const board = useRequest(
    "board",
    (signal) => fetchPolicyBoard({ page: 1, pageSize: 1 }, signal),
    "Chưa tải được số quyết định đang mở.",
  );
  const forecast = useRequest(
    "forecast",
    (signal) => fetchForecastChoices("revenue", 7, signal),
    "Chưa tải được trạng thái dự báo.",
  );
  const closings = useRequest(
    canViewClosings ? "closings" : null,
    (signal) => fetchBranchClosings({ limit: 1 }, signal),
    "Chưa tải được tình hình chốt sổ hôm nay.",
  );
  const all = [health, stock, key, board, forecast, closings];
  const checking = all.some((item) => item.loading);
  useRealtimeDomains(
    ["org_ops", "sales", "commerce_orders", "inventory", "decisions_alerts", "messages_directives", "purchasing_finance"],
    () => {
      stock.reload({ silent: true });
      key.reload({ silent: true });
      board.reload({ silent: true });
      forecast.reload({ silent: true });
      if (canViewClosings) closings.reload({ silent: true });
    },
    { debounceMs: 350 },
  );

  const parts = (health.data?.checks ?? []).filter(
    (item) => item.component !== "schema_alignment" || item.status !== "HEALTHY",
  );
  const working = health.data?.readiness_status === "READY" && !health.error;
  const stores = (board.data?.locations ?? []).filter((item) => item.is_store);
  const open = board.data?.chain_undecided_count ?? 0;
  const urgent = stores.reduce((sum, item) => sum + item.urgent_count, 0);
  const busiest = Math.max(1, ...stores.map((item) => item.undecided_count));
  const policies = key.data?.directives;
  const confirmedShare =
    policies && policies.receipts_expected > 0 ? policies.receipts_confirmed / policies.receipts_expected : 0;
  const assistant = key.data?.assistant;
  const model = forecast.data ? FORECAST_STATE[forecast.data.suite_status] : null;
  const agrees = stock.data?.checked_at ? stock.data.issue_count === 0 : null;

  return (
    <div className="space-y-4" data-testid="ops-overview">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-sm text-text-secondary tabular-nums">
          {key.data ? `Kiểm tra lúc ${formatMomentVi(key.data.checked_at)}` : "Đang kiểm tra…"}
        </p>
        <Button variant="outline" disabled={checking} onClick={() => all.forEach((item) => item.reload())}>
          <RefreshCw className={cn("h-4 w-4", checking && "animate-spin")} aria-hidden="true" />
          Kiểm tra lại
        </Button>
      </div>

      <FigureRow label="Tình trạng chung">
        <FigureCard
          hero
          icon={Server}
          label="Hệ thống"
          value={health.error ? "Mất kết nối" : working ? "Hoạt động tốt" : "Có trục trặc"}
          note={
            health.data?.latency_ms != null
              ? `Phản hồi ${formatNumberVi(Math.round(health.data.latency_ms))} ms`
              : undefined
          }
          loading={health.loading && !health.data}
          testId="ops-system"
        />
        <FigureCard
          strong
          tone={agrees === null ? "slate" : agrees ? "green" : "red"}
          icon={ClipboardCheck}
          label="Đối soát tồn kho"
          value={agrees === null ? "Chưa có" : `${formatNumberVi(stock.data?.issue_count ?? 0)} chỗ lệch`}
          note={stock.data?.checked_at ? `Lúc ${formatMomentVi(stock.data.checked_at)}` : undefined}
          loading={stock.loading && !stock.data}
          testId="ops-stock"
        />
        <FigureCard
          tone={urgent > 0 ? "orange" : "blue"}
          icon={ListChecks}
          label="Quyết định đang mở"
          value={board.data ? formatNumberVi(open) : "—"}
          note={board.data ? `Trên ${stores.length} cơ sở, ${formatNumberVi(urgent)} việc gấp` : undefined}
          href="/decisions"
          loading={board.loading && !board.data}
          testId="ops-decisions"
        />
        <FigureCard
          tone="violet"
          icon={Megaphone}
          label="Cơ sở đã nhận chính sách"
          value={
            policies
              ? `${formatNumberVi(policies.receipts_confirmed)}/${formatNumberVi(policies.receipts_expected)} lượt`
              : "—"
          }
          note={policies ? `${formatNumberVi(policies.issued_count)} chính sách trong 30 ngày` : undefined}
          href="/messages?tab=policies"
          loading={key.loading && !key.data}
          testId="ops-policies"
        />
      </FigureRow>

      {key.error ? <LoadError message={key.error} onRetry={key.reload} /> : null}

      <div className="grid items-start gap-4 xl:grid-cols-2">
        <Panel title="Hệ thống" note="Các phần phải chạy để ứng dụng làm việc" testId="ops-parts">
          {health.error ? <LoadError message={health.error} onRetry={health.reload} /> : null}
          {health.data ? (
            <ul className="divide-y divide-border">
              <Line label="Máy chủ ứng dụng" note={`${Math.ceil(health.data.latency_ms ?? 0)} ms`}>
                <ToneBadge tone="green">Hoạt động tốt</ToneBadge>
              </Line>
              {parts.map((item) => (
                <Line
                  key={item.component}
                  label={PARTS[item.component] ?? item.label_vi}
                  note={item.latency_ms ? `${Math.ceil(item.latency_ms)} ms` : undefined}
                >
                  <ToneBadge tone={PART_STATE[item.status].tone}>{PART_STATE[item.status].label}</ToneBadge>
                </Line>
              ))}
            </ul>
          ) : health.error ? null : (
            <Skeleton className="h-48 rounded-lg" />
          )}
        </Panel>

        <StockCheckPanel check={stock} />

        <Panel
          title="Hỗ trợ quyết định & Dự báo"
          note="Việc đang chờ quyết định ở từng cơ sở"
          testId="ops-decision-panel"
          actions={<More href="/decisions">Mở trung tâm quyết định</More>}
        >
          {board.error ? <LoadError message={board.error} onRetry={board.reload} /> : null}
          {board.data ? (
            <ul className="space-y-3">
              {stores.map((store) => (
                <li key={store.location_id}>
                  <Link
                    href={`/decisions?location_id=${encodeURIComponent(store.location_id)}`}
                    prefetch={false}
                    className="group block rounded-md focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <span className="mb-1.5 flex items-baseline justify-between gap-3 text-sm">
                      <span className="font-medium text-on-surface group-hover:text-primary">
                        {store.location_name}
                      </span>
                      <span className="text-text-secondary tabular-nums">
                        <strong className="text-on-surface">{formatNumberVi(store.undecided_count)}</strong> việc
                        {store.urgent_count > 0 ? `, ${formatNumberVi(store.urgent_count)} gấp` : ""}
                      </span>
                    </span>
                    <Meter
                      share={store.undecided_count / busiest}
                      tone={store.urgent_count > 0 ? "orange" : "blue"}
                      label={`${store.undecided_count} việc đang chờ`}
                    />
                  </Link>
                </li>
              ))}
            </ul>
          ) : board.error ? null : (
            <Skeleton className="h-48 rounded-lg" />
          )}

          <div className="mt-5 border-t border-border pt-4">
            <div className="mb-1.5 flex items-baseline justify-between gap-3 text-sm">
              <span className="font-medium text-on-surface">Quản lý cơ sở đã xác nhận chính sách</span>
              <strong className="text-on-surface tabular-nums">{Math.round(confirmedShare * 100)}%</strong>
            </div>
            <Meter share={confirmedShare} tone="violet" label={`${Math.round(confirmedShare * 100)}% đã xác nhận`} />
            {policies && policies.waiting_stores.length > 0 ? (
              <p className="mt-2 text-[13px] text-text-secondary">
                Còn chờ: {policies.waiting_stores.map(shortStoreName).join(", ")}.{" "}
                <Link
                  href="/messages?tab=policies&show=UNCONFIRMED"
                  prefetch={false}
                  className="font-semibold text-primary hover:underline"
                >
                  Xem chính sách
                </Link>
              </p>
            ) : null}
          </div>

          <div className="mt-4 flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
            <div className="min-w-0">
              <p className="text-sm font-medium text-on-surface">Mô hình dự báo</p>
              <p className="text-[13px] text-text-secondary tabular-nums">
                {forecast.error ??
                  (forecast.data?.cutoff_date
                    ? `Đã học số bán đến ${formatDateVi(forecast.data.cutoff_date)}${forecast.data.trained_at ? `, cập nhật ${formatMomentVi(forecast.data.trained_at)}` : ""}`
                    : "Đang kiểm tra…")}
              </p>
            </div>
            {model ? <ToneBadge tone={model.tone}>{model.label}</ToneBadge> : null}
          </div>
        </Panel>

        <div className="space-y-4">
          <Panel
            title="Trợ lý AI"
            note="30 ngày gần nhất"
            testId="ops-assistant"
            actions={
              assistant ? (
                <ToneBadge tone={assistant.is_ready ? "green" : "amber"}>
                  {assistant.is_ready ? "Sẵn sàng" : "Chưa kết nối"}
                </ToneBadge>
              ) : null
            }
          >
            {assistant ? (
              <dl className="grid grid-cols-3 gap-3">
                {(
                  [
                    ["Lượt hỏi", formatNumberVi(assistant.question_count)],
                    ["Đã trả lời", formatNumberVi(assistant.answered_count)],
                    [
                      "Thời gian trả lời",
                      assistant.average_seconds === null
                        ? "—"
                        : `${assistant.average_seconds.toLocaleString("vi-VN")} giây`,
                    ],
                  ] as const
                ).map(([label, value]) => (
                  <div key={label} className="flex min-w-0 flex-col-reverse justify-end">
                    <dt className="text-[13px] text-text-secondary">{label}</dt>
                    <dd className="text-lg font-bold text-on-surface tabular-nums sm:text-2xl">{value}</dd>
                  </div>
                ))}
              </dl>
            ) : key.error ? null : (
              <Skeleton className="h-16 rounded-lg" />
            )}
          </Panel>

          {canViewClosings ? (
            <Panel
              title="Chốt sổ hôm nay"
              testId="ops-closing-board"
              actions={<More href="/ops?tab=closings">Mở sổ</More>}
            >
              {closings.error ? <LoadError message={closings.error} onRetry={closings.reload} /> : null}
              {closings.data ? (
                <ul className="divide-y divide-border">
                  {closings.data.today_board.map((store) => (
                    <Line key={store.location_id} label={store.location_name}>
                      <ToneBadge tone={CLOSING_STATE[store.status].tone}>{CLOSING_STATE[store.status].label}</ToneBadge>
                    </Line>
                  ))}
                </ul>
              ) : closings.error ? null : (
                <Skeleton className="h-44 rounded-lg" />
              )}
            </Panel>
          ) : null}
        </div>
      </div>

      <Panel
        title="Quyết định và thao tác gần đây"
        testId="ops-recent"
        actions={<More href="/ops?tab=log">Xem nhật ký</More>}
      >
        {key.data ? (
          key.data.recent_actions.length > 0 ? (
            <ActionList actions={key.data.recent_actions.slice(0, 6)} />
          ) : (
            <EmptyNote title="Chưa có thao tác nào" />
          )
        ) : key.error ? null : (
          <Skeleton className="h-56 rounded-lg" />
        )}
      </Panel>
    </div>
  );
}
