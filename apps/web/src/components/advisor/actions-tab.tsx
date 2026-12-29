"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, CircleCheck } from "lucide-react";
import { LOAD_FAILED, type AdvisorScope } from "@/components/advisor/advisor-scope";
import type { AdvisorAccess } from "@/components/advisor/advisor-view";
import { Panel } from "@/components/charts/chart-parts";
import { LevelColumns } from "@/components/charts/level-columns";
import { describeCard } from "@/components/decisions/decision-list";
import {
  buildDecisionsHref,
  describeWork,
  formatCover,
  laneTone,
} from "@/components/decisions/policy-helpers";
import { ProductThumb } from "@/components/products/product-thumb";
import type { Tone } from "@/components/shared/figure-card";
import { LoadError } from "@/components/shared/load-state";
import { Button } from "@/components/ui/button";
import { Pager } from "@/components/ui/pager";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchAdvisorActions, postAdvisorActionHandoff } from "@/lib/api/advisor-client";
import { fetchPolicyBoard } from "@/lib/api/policy-client";
import { formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { cn } from "@/lib/utils";
import type { AdvisorActionItem } from "@/types/advisor";
import type { PolicyCard, PolicyLane } from "@/types/policy-board";

type Group = PolicyLane | "PAUSE";
const PAGE_SIZE = 8;

const GROUPS: readonly { id: Group; label: string; title: string; tone: Tone }[] = [
  { id: "RESTOCK", label: "Bổ sung hàng", title: "Bổ sung hàng", tone: "red" },
  { id: "TRANSFER", label: "Điều chuyển", title: "Điều chuyển từ Kho tổng", tone: "blue" },
  { id: "REVIEW_PRICE", label: "Kiểm tra giá", title: "Kiểm tra giá bán", tone: "violet" },
  { id: "PAUSE", label: "Tạm dừng nhập", title: "Tạm dừng nhập", tone: "slate" },
  {
    id: "CLEAR_STOCK",
    label: "Xử lý lô cận hạn",
    title: "Xả tồn và xử lý lô cận hạn",
    tone: "amber",
  },
];

function Shell({
  tone,
  tag,
  name,
  reason,
  image,
  children,
}: {
  tone: Tone;
  tag: string;
  name: string;
  reason: string;
  image?: string | null;
  children: React.ReactNode;
}) {
  return (
    <li
      className={`tone-${tone} relative flex min-w-0 flex-col gap-3 overflow-hidden rounded-xl border border-border bg-surface p-4 pl-5`}
    >
      <span aria-hidden="true" className="absolute inset-y-0 left-0 w-1 bg-[var(--tone)]" />
      <span className="flex items-start gap-3">
        {image === undefined ? null : <ProductThumb url={image} alt="" />}
        <span className="min-w-0 flex-1">
          <span className="text-xs font-semibold text-[var(--tone-text)]">{tag}</span>
          <span className="line-clamp-2 text-sm leading-5 font-semibold text-on-surface">
            {name}
          </span>
          <span className="mt-1 block text-sm text-text-secondary tabular-nums">{reason}</span>
        </span>
      </span>
      <span className="mt-auto flex justify-end">{children}</span>
    </li>
  );
}

const GO =
  "inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-3.5 text-sm font-semibold text-on-primary hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2";

function DecisionCard({ card, showPlace }: { card: PolicyCard; showPlace: boolean }) {
  return (
    <Shell
      tone={laneTone(card)}
      tag={[describeWork(card), showPlace ? card.location_name : null].filter(Boolean).join(" · ")}
      name={card.product_name}
      reason={describeCard(card)}
      image={card.image_url}
    >
      <Link
        href={buildDecisionsHref({ locationId: card.location_id, productId: card.product_id })}
        className={GO}
      >
        Mở để quyết định
        <ArrowRight className="h-4 w-4" aria-hidden="true" />
      </Link>
    </Shell>
  );
}

/** Two figures that explain a pause: how much is left, and how long that lasts. */
function describePause(item: AdvisorActionItem): string {
  const find = (label: string) =>
    item.evidence_metrics.find((chip) => chip.label_vi === label)?.value_vi;
  const stock = find("Tồn khả dụng");
  const days = Number.parseFloat(
    (find("Ước lượng đủ bán") ?? "").replaceAll(".", "").replace(",", "."),
  );
  return [
    stock ? `Còn ${stock}` : null,
    Number.isFinite(days) ? `đủ bán ${formatCover(Math.round(days)).toLowerCase()}` : null,
  ]
    .filter(Boolean)
    .join(" · ");
}

function PauseCard({
  item,
  scope,
  canPropose,
}: {
  item: AdvisorActionItem;
  scope: AdvisorScope;
  canPropose: boolean;
}) {
  const [href, setHref] = useState(item.existing_proposal?.decisions_href ?? null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function propose() {
    setBusy(true);
    setError(null);
    try {
      const made = await postAdvisorActionHandoff({
        product_id: item.product_id,
        action_code: item.action_code,
        location_id: item.location_id,
        start_date: scope.startDate ?? null,
        end_date: scope.endDate ?? null,
        period_days: scope.periodDays,
        idempotency_key: `${item.action_key}:${item.as_of_sales_end ?? ""}`.slice(0, 78),
      });
      setHref(made.decisions_href);
    } catch (caught) {
      setError(formatUserFacingError(caught));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Shell
      tone="slate"
      tag="Tạm dừng nhập"
      name={item.product_name}
      reason={describePause(item) || item.summary_reason_vi}
    >
      {error ? <span className="mr-auto text-sm text-danger-text">{error}</span> : null}
      {href ? (
        <Link href={href} className={GO}>
          Mở đề xuất
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </Link>
      ) : canPropose && item.can_handoff_proposal ? (
        <Button size="sm" variant="outline" disabled={busy} onClick={() => void propose()}>
          {busy ? "Đang lập…" : "Lập đề xuất dừng nhập"}
        </Button>
      ) : null}
    </Shell>
  );
}

/** What to do next, sorted into five kinds of work, each card one step from where it is approved. */
export function ActionsTab({ scope, access }: { scope: AdvisorScope; access: AdvisorAccess }) {
  const locationId = scope.locationId ?? null;
  const [picked, setPicked] = useState<Group | null>(null);
  const place = JSON.stringify(scope);
  const counts = useRequest(
    access.canViewDecisions ? (locationId ?? "") : null,
    (signal) => fetchPolicyBoard({ locationId, pageSize: 1 }, signal),
    LOAD_FAILED,
    "advisor-action-counts",
  );
  const pauses = useRequest(
    place,
    (signal) => fetchAdvisorActions({ ...scope, actionCode: "PAUSE_RESTOCK", pageSize: 1 }, signal),
    LOAD_FAILED,
    "advisor-pauses",
  );
  const amount = (group: Group): number =>
    group === "PAUSE"
      ? (pauses.data?.counts_by_code.PAUSE_RESTOCK ?? 0)
      : (counts.data?.lane_counts[group] ?? 0);
  const groups = GROUPS.filter(
    (group) =>
      group.id === "PAUSE" ||
      (access.canViewDecisions && (group.id !== "REVIEW_PRICE" || access.canViewCost)),
  );
  const ready = Boolean(pauses.data) && (!access.canViewDecisions || Boolean(counts.data));
  const chosen = picked ?? groups.find((group) => amount(group.id) > 0)?.id ?? groups[0].id;
  const [paging, setPaging] = useState({ key: "", page: 1 });
  const listKey = `${place}|${chosen}`;
  const page = paging.key === listKey ? paging.page : 1;

  const cards = useRequest(
    ready && chosen !== "PAUSE" ? `${locationId ?? ""}|${chosen}|${page}` : null,
    (signal) =>
      fetchPolicyBoard(
        { locationId, lane: chosen as PolicyLane, page, pageSize: PAGE_SIZE },
        signal,
      ),
    LOAD_FAILED,
    "advisor-action-cards",
  );
  const items = useRequest(
    ready && chosen === "PAUSE" ? `${place}|${page}` : null,
    (signal) =>
      fetchAdvisorActions(
        { ...scope, actionCode: "PAUSE_RESTOCK", page, pageSize: PAGE_SIZE },
        signal,
      ),
    LOAD_FAILED,
    "advisor-action-items",
  );
  const list = chosen === "PAUSE" ? items : cards;
  useRealtimeDomains(
    ["decisions_alerts", "inventory", "sales", "commerce_orders", "purchasing_finance", "products_pricing"],
    () => {
      counts.reload({ silent: true });
      pauses.reload({ silent: true });
      cards.reload({ silent: true });
      items.reload({ silent: true });
    },
    { debounceMs: 300 },
  );
  const error = counts.error ?? pauses.error ?? list.error;
  const total = chosen === "PAUSE" ? items.data?.total_actions : cards.data?.total;
  const group = groups.find((item) => item.id === chosen) ?? groups[0];

  return (
    <div className="space-y-4">
      {error ? (
        <LoadError
          message={error}
          onRetry={() => {
            counts.reload();
            pauses.reload();
            list.reload();
          }}
        />
      ) : null}
      <Panel
        testId="advisor-action-groups"
        title="Việc nên làm theo nhóm"
        note="Bấm một cột để xem việc của nhóm đó"
      >
        {ready ? (
          <LevelColumns
            label="Số việc nên làm theo nhóm"
            height={170}
            selectedId={chosen}
            onSelect={(id) => setPicked(id as Group)}
            columns={groups.map((item) => ({
              id: item.id,
              label: item.label,
              value: amount(item.id),
              tone: item.tone,
            }))}
          />
        ) : error ? null : (
          <Skeleton className="h-52 rounded-lg" />
        )}
      </Panel>
      {ready ? (
        <section aria-label={group.title} data-testid="advisor-action-list">
          <h2 className="mb-3 text-base font-semibold text-on-surface">
            {group.title}
            <span className="ml-2 text-sm font-medium text-text-secondary tabular-nums">
              {formatNumberVi(amount(chosen))} việc
            </span>
          </h2>
          {total === 0 ? (
            <p className="flex items-center gap-2 text-sm text-text-secondary">
              <CircleCheck className="h-5 w-5 text-success-text" aria-hidden="true" />
              Không có việc nào trong nhóm này.
            </p>
          ) : !list.data ? (
            list.error ? null : (
              <Skeleton className="h-72 rounded-xl" />
            )
          ) : (
            <div className={cn("transition-opacity", list.loading && "opacity-60")}>
              <ul className="grid gap-3 lg:grid-cols-2">
                {chosen === "PAUSE"
                  ? items.data?.items.map((item) => (
                      <PauseCard
                        key={item.action_key}
                        item={item}
                        scope={scope}
                        canPropose={access.canProposeDecisions}
                      />
                    ))
                  : cards.data?.cards.map((card) => (
                      <DecisionCard
                        key={card.card_id}
                        card={card}
                        showPlace={locationId === null}
                      />
                    ))}
              </ul>
              <Pager
                page={page}
                pages={Math.ceil((total ?? 0) / PAGE_SIZE)}
                onPage={(next) => setPaging({ key: listKey, page: next })}
              />
            </div>
          )}
        </section>
      ) : null}
    </div>
  );
}
