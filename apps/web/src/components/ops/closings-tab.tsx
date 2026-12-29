"use client";

import { useState } from "react";
import { ChevronLeft, ChevronRight, ClipboardPen, Eye } from "lucide-react";
import { Panel } from "@/components/charts/chart-parts";
import { ClosingDialog } from "@/components/ops/closing-dialog";
import { ClosingDrawer } from "@/components/ops/closing-drawer";
import { CLOSING_STATE, toMoney } from "@/components/ops/ops-words";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { ToneBadge } from "@/components/shared/tone-badge";
import { Button } from "@/components/ui/button";
import { FormNotice } from "@/components/ui/form-notice";
import { FILTER_CONTROL } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchBranchClosings } from "@/lib/api/client";
import { formatCurrencyVnd, formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import { cn } from "@/lib/utils";
import type { BranchTodayClosingStatusItem } from "@/types/branch-ops";

function shiftDay(day: string, by: number): string {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + by);
  return date.toISOString().slice(0, 10);
}

function differenceText(raw: string): string {
  const amount = Math.round(toMoney(raw));
  if (amount === 0) return "Khớp số";
  return `${amount < 0 ? "Thiếu" : "Thừa"} ${formatCurrencyVnd(Math.abs(amount))}`;
}

/** Each store closes its day; head office checks the money. */
export function ClosingsTab({
  canSubmit,
  canReview,
  canMessage,
}: {
  canSubmit: boolean;
  canReview: boolean;
  canMessage: boolean;
}) {
  const [params, update] = useUrlParams();
  const [editing, setEditing] = useState<{ location_id: string; location_name: string; day: string } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const history = useRequest(
    "history",
    (signal) => fetchBranchClosings({ limit: 100 }, signal),
    "Chưa tải được các lần chốt sổ.",
  );
  const today = history.data?.today_date ?? null;
  const day = params.get("closing_date") ?? today;
  const chosen = useRequest(
    day && day !== today ? day : null,
    (signal) => fetchBranchClosings({ closingDate: day ?? undefined }, signal),
    "Chưa tải được tình hình chốt sổ của ngày này.",
  );
  useRealtimeDomains(
    ["org_ops", "sales", "commerce_orders", "purchasing_finance"],
    () => {
      history.reload({ silent: true });
      chosen.reload({ silent: true });
    },
    { debounceMs: 300 },
  );
  const onToday = day === today;
  // While another day loads, the board of the day before must not stand under the new date.
  const board = onToday
    ? history.data?.today_board
    : chosen.data?.today_date === day
      ? chosen.data.today_board
      : undefined;
  const closings = [...(history.data?.items ?? []), ...(chosen.data?.items ?? [])];
  const openId = params.get("closing_id");
  const open = closings.find((item) => item.closing_id === openId) ?? null;
  const editingExisting = editing
    ? (closings.find((item) => item.location_id === editing.location_id && item.closing_date === editing.day) ?? null)
    : null;

  const reload = (message: string) => {
    setNotice(message);
    history.reload();
    chosen.reload();
  };
  const show = (id: string | null) => update({ closing_id: id });
  const pick = (next: string) => {
    setNotice(null);
    update({ closing_date: next === today ? null : next, closing_id: null });
  };
  const write = (store: BranchTodayClosingStatusItem) =>
    setEditing({ location_id: store.location_id, location_name: store.location_name, day: store.closing_date });

  const done = board?.filter((item) => item.status === "SUBMITTED" || item.status === "VERIFIED").length ?? 0;
  const problem = history.error ?? chosen.error;
  return (
    <div className="space-y-4" data-testid="ops-closings">
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="outline"
          size="icon"
          className="h-10 w-10"
          aria-label="Ngày trước"
          disabled={!day}
          onClick={() => day && pick(shiftDay(day, -1))}
        >
          <ChevronLeft className="h-4 w-4" aria-hidden="true" />
        </Button>
        <input
          type="date"
          aria-label="Ngày chốt sổ"
          className={cn(FILTER_CONTROL, "w-40 tabular-nums")}
          value={day ?? ""}
          max={today ?? undefined}
          onChange={(event) => event.target.value && pick(event.target.value)}
          data-testid="closing-day"
        />
        <Button
          variant="outline"
          size="icon"
          className="h-10 w-10"
          aria-label="Ngày sau"
          disabled={!day || !today || day >= today}
          onClick={() => day && pick(shiftDay(day, 1))}
        >
          <ChevronRight className="h-4 w-4" aria-hidden="true" />
        </Button>
        {onToday || !today ? null : (
          <Button variant="ghost" className="h-10" onClick={() => pick(today)}>
            Về hôm nay
          </Button>
        )}
        {board && board.length > 1 ? (
          <p className="ml-auto text-sm text-text-secondary tabular-nums">
            {done}/{board.length} cơ sở đã chốt sổ
          </p>
        ) : null}
      </div>

      <FormNotice notice={notice ? { good: true, text: notice } : null} testId="closing-notice" />
      {problem ? (
        <LoadError
          message={problem}
          onRetry={() => {
            history.reload();
            chosen.reload();
          }}
        />
      ) : null}

      <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        {board
          ? board.map((store) => {
              const state = CLOSING_STATE[store.status];
              const mayWrite = canSubmit && store.status !== "VERIFIED" && store.status !== "SUBMITTED";
              return (
                <li
                  key={store.location_id}
                  className={`tone-${state.tone} relative flex min-w-0 flex-col gap-3 overflow-hidden rounded-xl border border-border bg-surface p-4 pl-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)]`}
                  data-testid={`closing-store-${store.location_code}`}
                >
                  <span aria-hidden="true" className="absolute inset-y-0 left-0 w-1 bg-[var(--tone)]" />
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-sm font-semibold text-on-surface">{store.location_name}</h2>
                    <ToneBadge tone={state.tone}>{state.label}</ToneBadge>
                  </div>
                  <div className="flex flex-wrap items-end justify-between gap-x-4 gap-y-2">
                    <div>
                      <p className="text-[13px] text-text-secondary">Doanh thu trong ngày</p>
                      <p className="text-lg font-bold text-on-surface tabular-nums">
                        {formatCurrencyVnd(toMoney(store.system_net_revenue_vnd))}
                      </p>
                    </div>
                    {store.variance_vnd === null ? null : (
                      <p className="text-sm font-medium text-on-surface tabular-nums">
                        {differenceText(store.variance_vnd)}
                      </p>
                    )}
                  </div>
                  {store.closing_id || mayWrite ? (
                    <div className="mt-auto flex flex-wrap gap-2">
                      {mayWrite ? (
                        <Button onClick={() => write(store)} data-testid={`closing-write-${store.location_code}`}>
                          <ClipboardPen className="h-4 w-4" aria-hidden="true" />
                          {store.status === "DISCREPANCY_FLAGGED"
                            ? "Sửa và gửi lại"
                            : store.status === "DRAFT"
                              ? "Viết tiếp"
                              : "Chốt sổ"}
                        </Button>
                      ) : null}
                      {store.closing_id ? (
                        <Button
                          variant={canReview && store.status === "SUBMITTED" ? "primary" : "outline"}
                          onClick={() => show(store.closing_id)}
                          data-testid={`closing-open-${store.location_code}`}
                        >
                          <Eye className="h-4 w-4" aria-hidden="true" />
                          {canReview && store.status === "SUBMITTED" ? "Đối soát" : "Xem phiếu"}
                        </Button>
                      ) : null}
                    </div>
                  ) : null}
                </li>
              );
            })
          : problem
            ? null
            : [0, 1, 2].map((item) => <Skeleton key={item} className="h-36 rounded-xl" />)}
      </ul>

      <Panel title="Các lần chốt sổ gần đây" testId="closing-history">
        {!history.data ? (
          history.error ? null : (
            <Skeleton className="h-40 rounded-lg" />
          )
        ) : history.data.items.length === 0 ? (
          <EmptyNote title="Chưa có lần chốt sổ nào">
            {canSubmit ? "Chọn cơ sở và ngày ở trên để chốt sổ lần đầu." : "Phiếu cơ sở gửi lên sẽ hiện ở đây."}
          </EmptyNote>
        ) : (
          <ul className="divide-y divide-border">
            {history.data.items.map((item) => (
              <li key={item.closing_id}>
                <button
                  type="button"
                  onClick={() => show(item.closing_id)}
                  className="grid w-full cursor-pointer grid-cols-[minmax(0,1fr)_auto] items-center gap-x-4 gap-y-1 rounded-md py-3 text-left hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)_minmax(0,1fr)_8.5rem]"
                >
                  <span className="min-w-0">
                    <span className="block text-sm font-semibold text-on-surface">{item.location_name}</span>
                    <span className="block text-[13px] text-text-secondary tabular-nums">
                      {formatDateVi(item.closing_date)}
                    </span>
                  </span>
                  <span className="text-right text-sm text-on-surface tabular-nums max-lg:order-last max-lg:text-left max-lg:text-[13px]">
                    <span className="text-text-secondary lg:hidden">Kê khai </span>
                    {formatCurrencyVnd(toMoney(item.declared_cash_vnd) + toMoney(item.declared_transfer_vnd))}
                  </span>
                  <span className="text-right text-sm text-on-surface tabular-nums max-lg:order-last max-lg:text-[13px]">
                    {differenceText(item.variance_vnd)}
                  </span>
                  <span className="justify-self-end">
                    <ToneBadge tone={CLOSING_STATE[item.status].tone}>{CLOSING_STATE[item.status].label}</ToneBadge>
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {history.data && history.data.total > history.data.items.length ? (
          <p className="pt-3 text-[13px] text-text-secondary">
            Đang hiện {formatNumberVi(history.data.items.length)} phiếu mới nhất. Chọn ngày ở trên để xem phiếu cũ hơn.
          </p>
        ) : null}
      </Panel>

      {open && !editing ? (
        <ClosingDrawer
          closing={open}
          canReview={canReview}
          canEdit={canSubmit}
          canMessage={canMessage}
          onClose={() => show(null)}
          onEdit={() => {
            setEditing({ location_id: open.location_id, location_name: open.location_name, day: open.closing_date });
            show(null);
          }}
          onReviewed={(message) => {
            show(null);
            reload(message);
          }}
        />
      ) : null}
      {editing ? (
        <ClosingDialog
          store={editing}
          day={editing.day}
          existing={editingExisting}
          onClose={() => setEditing(null)}
          onSaved={(message) => {
            setEditing(null);
            reload(message);
          }}
        />
      ) : null}
    </div>
  );
}
