"use client";

import { useCallback, useEffect, useState } from "react";
import { ArrowLeft, Plus } from "lucide-react";
import { useNotificationCenter } from "@/components/layout/notification-center-provider";
import { useMessagingRealtime } from "@/components/messaging/messaging-realtime-provider";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { DirectiveCard } from "@/components/messaging/policies/directive-card";
import { CATEGORY_LOOK } from "@/components/messaging/policies/directive-look";
import { IssueDirectiveDialog } from "@/components/messaging/policies/issue-directive-dialog";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { Button } from "@/components/ui/button";
import { CountBadge } from "@/components/ui/count-badge";
import { Pager } from "@/components/ui/pager";
import { FILTER_CONTROL } from "@/components/ui/segmented";
import { Skeleton } from "@/components/ui/skeleton";
import { confirmDirective, fetchDirectives } from "@/lib/api/directive-client";
import { fetchMessagingDirectory, openDirectConversation } from "@/lib/api/messaging-client";
import { formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import { cn } from "@/lib/utils";
import type { Directive, DirectiveFilter } from "@/types/directives";

const PAGE_SIZE = 12;

const FILTERS: readonly { value: DirectiveFilter; label: string }[] = [
  { value: "ALL", label: "Tất cả" },
  { value: "UNCONFIRMED", label: "Chưa xác nhận" },
  { value: "STOCK", label: `Chính sách ${CATEGORY_LOOK.STOCK.label}` },
  { value: "PRICE_PROMO", label: `Chính sách ${CATEGORY_LOOK.PRICE_PROMO.label}` },
  { value: "REVENUE_OPS", label: `Kế hoạch ${CATEGORY_LOOK.REVENUE_OPS.label}` },
];

function readFilter(raw: string | null): DirectiveFilter {
  return FILTERS.some((option) => option.value === raw) ? (raw as DirectiveFilter) : "ALL";
}

/** What head office decided for the stores, and what a store still has to confirm. */
export function PolicyFeed() {
  const [params, update] = useUrlParams();
  const { subscribe } = useMessagingRealtime();
  const { refreshSummary } = useNotificationCenter();
  const show = readFilter(params.get("show"));
  const locationId = params.get("location_id");
  const directiveId = params.get("directive");
  const page = Math.max(1, Number(params.get("page")) || 1);

  const { data, error, reload } = useRequest(
    `${show}|${locationId ?? ""}|${directiveId ?? ""}|${page}`,
    async (signal) => ({
      ...(await fetchDirectives(
        { show, locationId, directiveId, page, pageSize: PAGE_SIZE },
        signal,
      )),
      loadedAt: Date.now(),
    }),
    "Chưa tải được kế hoạch và chính sách. Vui lòng thử lại.",
    "policies",
  );
  const [issuing, setIssuing] = useState(false);
  const [busy, setBusy] = useState<{ id: string; kind: "confirm" | "discuss" } | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  useEffect(
    () =>
      subscribe((event) => {
        if (event.eventType === "POLICY_ISSUED" || event.eventType === "POLICY_CONFIRMED") {
          reload({ silent: true });
        }
      }),
    [reload, subscribe],
  );

  useRealtimeDomains(
    ["messages_directives", "decisions_alerts", "org_ops"],
    useCallback(() => {
      reload({ silent: true });
    }, [reload]),
  );

  const run = async (item: Directive, kind: "confirm" | "discuss", action: () => Promise<void>) => {
    setBusy({ id: item.directive_id, kind });
    setFailure(null);
    try {
      await action();
    } catch (reason) {
      setFailure(formatUserFacingError(reason, "Thao tác chưa thực hiện được. Vui lòng thử lại."));
    } finally {
      setBusy(null);
    }
  };

  const confirm = (item: Directive) =>
    run(item, "confirm", async () => {
      await confirmDirective(item.directive_id);
      reload();
      void refreshSummary();
    });

  /** Opens the chat with whoever issued it, with the policy attached and ready to send. */
  const discuss = (item: Directive) =>
    run(item, "discuss", async () => {
      const issuer =
        item.issued_by_user_id ??
        (await fetchMessagingDirectory()).items.find((person) => person.role === "admin")?.user_id;
      if (!issuer) throw new Error("Chưa tìm thấy tài khoản Quản trị để trao đổi.");
      const conversation = await openDirectConversation(issuer);
      update({
        tab: "chat",
        conversation: conversation.conversation_id,
        about: item.directive_id,
        directive: null,
        show: null,
        location_id: null,
        page: null,
      });
    });

  const headOffice = data !== null && data.stores.length > 1;
  const counts = data?.counts;

  return (
    <div className="space-y-4">
      {directiveId ? (
        <Button variant="outline" onClick={() => update({ directive: null })}>
          <ArrowLeft className="h-4 w-4" aria-hidden="true" />
          Xem tất cả chính sách
        </Button>
      ) : (
        <div className="flex flex-wrap items-center gap-2">
          <div
            role="group"
            aria-label="Lọc chính sách"
            className="flex min-w-0 gap-1.5 overflow-x-auto p-0.5 [scrollbar-width:none]"
          >
            {FILTERS.map((option) => {
              const count = counts?.[option.value] ?? 0;
              return (
                <button
                  key={option.value}
                  type="button"
                  aria-pressed={show === option.value}
                  data-testid={`policy-filter-${option.value}`}
                  onClick={() =>
                    update({ show: option.value === "ALL" ? null : option.value, page: null })
                  }
                  className={cn(
                    "inline-flex h-10 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg border px-3 text-sm font-medium whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    show === option.value
                      ? "border-primary bg-primary-soft font-semibold text-primary"
                      : "border-border-strong bg-surface text-on-surface hover:border-primary",
                  )}
                >
                  {option.label}
                  {option.value === "UNCONFIRMED" ? (
                    <CountBadge
                      count={count}
                      label="chính sách chưa xác nhận"
                      tone={headOffice ? "warning" : "danger"}
                    />
                  ) : counts ? (
                    <span className="text-xs text-text-secondary tabular-nums">
                      {formatNumberVi(count)}
                    </span>
                  ) : null}
                </button>
              );
            })}
          </div>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {headOffice ? (
              <select
                aria-label="Cơ sở nhận chính sách"
                className={cn(FILTER_CONTROL, "max-w-52")}
                value={locationId ?? ""}
                onChange={(event) =>
                  update({ location_id: event.target.value || null, page: null })
                }
              >
                <option value="">Tất cả cơ sở</option>
                {data.stores.map((store) => (
                  <option key={store.location_id} value={store.location_id}>
                    {store.location_name}
                  </option>
                ))}
              </select>
            ) : null}
            {data?.can_issue ? (
              <Button
                className="h-10"
                onClick={() => setIssuing(true)}
                data-testid="open-issue-directive"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                Ban hành Kế hoạch / Chính sách
              </Button>
            ) : null}
          </div>
        </div>
      )}

      {failure ? <LoadError message={failure} /> : null}
      {error ? <LoadError message={error} onRetry={reload} /> : null}

      {!data ? (
        error ? null : (
          <div className="grid gap-4 lg:grid-cols-2">
            <Skeleton className="h-64 rounded-xl" />
            <Skeleton className="h-64 rounded-xl" />
          </div>
        )
      ) : data.items.length === 0 ? (
        <EmptyNote
          title={
            directiveId
              ? "Không tìm thấy chính sách này trong phạm vi của bạn"
              : show === "UNCONFIRMED"
                ? "Mọi chính sách đều đã được xác nhận"
                : "Chưa có chính sách nào"
          }
        >
          {data.can_issue && !directiveId && show !== "UNCONFIRMED"
            ? "Chính sách tự gửi tới cơ sở khi bạn áp dụng một quyết định, hoặc khi bạn ban hành trực tiếp tại đây."
            : null}
        </EmptyNote>
      ) : (
        <div className="grid items-stretch gap-4 lg:grid-cols-2" data-testid="policy-feed">
          {data.items.map((item) => (
            <DirectiveCard
              key={item.directive_id}
              item={item}
              now={data.loadedAt}
              headOffice={headOffice}
              busy={busy?.id === item.directive_id ? busy.kind : null}
              onConfirm={data.can_confirm ? () => void confirm(item) : null}
              onDiscuss={data.can_confirm ? () => void discuss(item) : null}
            />
          ))}
        </div>
      )}
      {data && !directiveId ? (
        <Pager
          page={data.page}
          pages={Math.ceil(data.total / data.page_size)}
          onPage={(next) => update({ page: String(next) })}
        />
      ) : null}

      {issuing && data ? (
        <IssueDirectiveDialog
          stores={data.stores}
          initialStoreId={locationId}
          onClose={() => setIssuing(false)}
          onIssued={(item) => {
            setIssuing(false);
            update({ show: null, page: null });
            if (locationId && !item.receipts.some((row) => row.location_id === locationId)) {
              update({ location_id: null });
            }
            reload();
          }}
        />
      ) : null}
    </div>
  );
}
