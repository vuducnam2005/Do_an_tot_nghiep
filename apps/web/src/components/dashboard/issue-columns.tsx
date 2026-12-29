"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowRight, CheckCircle2, PackagePlus, Truck } from "lucide-react";
import { describeCard } from "@/components/decisions/decision-list";
import { PolicyDialogs, type OpenPolicy } from "@/components/decisions/policy-dialogs";
import {
  buildDecisionsHref,
  buildQuickReceiptPrefillHref,
  buildTransferPrefillHref,
  formatQuantity,
} from "@/components/decisions/policy-helpers";
import { ProductThumb } from "@/components/products/product-thumb";
import type { Tone } from "@/components/shared/figure-card";
import { LoadError } from "@/components/shared/load-state";
import { Skeleton } from "@/components/ui/skeleton";
import type { RequestState } from "@/lib/use-request";
import { cn } from "@/lib/utils";
import type { PolicyBoardResponse, PolicyCard, PolicyGroup, PolicyLane } from "@/types/policy-board";

export type IssueKey = "STOCKOUT" | "CLEAR_STOCK" | "REVIEW_PRICE";

/** Which cards of the decision board belong to each column. */
export const ISSUE_FILTER: Record<IssueKey, { group?: PolicyGroup; lane?: PolicyLane }> = {
  STOCKOUT: { group: "STOCKOUT" },
  CLEAR_STOCK: { lane: "CLEAR_STOCK" },
  REVIEW_PRICE: { lane: "REVIEW_PRICE" },
};

interface Issue {
  key: IssueKey;
  title: string;
  tone: Tone;
  action: string;
  calm: string;
}

const ISSUES: readonly Issue[] = [
  {
    key: "STOCKOUT",
    title: "Nguy cơ đứt hàng bán chạy",
    tone: "red",
    action: "Nhập / Điều chuyển ngay",
    calm: "Hàng bán chạy đang đủ bán.",
  },
  {
    key: "CLEAR_STOCK",
    title: "Tồn đọng vốn & cận hạn",
    tone: "amber",
    action: "Xem phương án xả tồn",
    calm: "Không có hàng tồn đọng cần xử lý.",
  },
  {
    key: "REVIEW_PRICE",
    title: "Biên lãi mỏng & bán lỗ",
    tone: "violet",
    action: "Rà soát giá bán",
    calm: "Chưa có mặt hàng nào bán lỗ.",
  },
];

function IssueItem({
  card,
  issue,
  showStore,
  onOpen,
}: {
  card: PolicyCard;
  issue: Issue;
  showStore: boolean;
  onOpen: () => void;
}) {
  const mode =
    card.fulfillment_plan?.mode ??
    (card.lane === "TRANSFER" && (card.central_units ?? 0) > 0
      ? "TRANSFER_FROM_CENTRAL"
      : "BUY_FROM_SUPPLIER");
  return (
    <li className="flex gap-3 px-4 py-3" data-testid="issue-item">
      <ProductThumb url={card.image_url} alt={card.product_name} />
      <div className="min-w-0 flex-1">
        <p className="line-clamp-2 text-sm leading-5 font-semibold text-on-surface">
          {card.product_name}
        </p>
        {showStore ? <p className="text-xs text-text-secondary">{card.location_name}</p> : null}
        <p className="mt-0.5 text-[13px] font-medium text-[var(--tone-text)] tabular-nums">
          {describeCard(card)}
        </p>
        <div className="mt-2 flex flex-wrap items-center gap-1.5">
          <button
            type="button"
            onClick={onOpen}
            className="inline-flex min-h-9 cursor-pointer items-center gap-1 rounded-md border border-[var(--tone)] px-2.5 text-xs font-semibold text-[var(--tone-text)] transition-colors hover:bg-[var(--tone-soft)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:min-h-8"
          >
            <span>{issue.key === "STOCKOUT" ? "Phương án" : issue.action}</span>
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </button>
          {issue.key === "STOCKOUT" && mode === "TRANSFER_FROM_CENTRAL" ? (
            <Link
              href={buildTransferPrefillHref(card)}
              data-testid="dashboard-issue-quick-transfer"
              className="inline-flex min-h-9 items-center gap-1 rounded-md bg-primary-soft px-2.5 text-xs font-semibold text-primary transition-colors hover:bg-primary hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:min-h-8"
            >
              <Truck className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Điều chuyển ngay</span>
            </Link>
          ) : issue.key === "STOCKOUT" && mode === "HYBRID_TRANSFER_AND_BUY" ? (
            <>
              <Link
                href={buildTransferPrefillHref(card)}
                data-testid="dashboard-issue-quick-transfer"
                className="inline-flex min-h-9 items-center gap-1 rounded-md bg-primary-soft px-2.5 text-xs font-semibold text-primary transition-colors hover:bg-primary hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:min-h-8"
              >
                <Truck className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Điều chuyển</span>
              </Link>
              <Link
                href={buildQuickReceiptPrefillHref(card)}
                data-testid="dashboard-issue-quick-receive"
                className="inline-flex min-h-9 items-center gap-1 rounded-md bg-amber-50 px-2.5 text-xs font-semibold text-amber-800 transition-colors hover:bg-amber-600 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:min-h-8"
              >
                <PackagePlus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Nhập thêm</span>
              </Link>
            </>
          ) : issue.key === "STOCKOUT" ? (
            <Link
              href={buildQuickReceiptPrefillHref(card)}
              data-testid="dashboard-issue-quick-receive"
              className="inline-flex min-h-9 items-center gap-1 rounded-md bg-amber-50 px-2.5 text-xs font-semibold text-amber-800 transition-colors hover:bg-amber-600 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:min-h-8"
            >
              <PackagePlus className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Nhập ngay</span>
            </Link>
          ) : null}
        </div>
      </div>
    </li>
  );
}

function IssueColumn({
  issue,
  state,
  locationId,
  onOpen,
}: {
  issue: Issue;
  state: RequestState<PolicyBoardResponse>;
  locationId: string | null;
  onOpen: (card: PolicyCard) => void;
}) {
  const { data, error, reload } = state;
  return (
    <section
      data-testid={`issue-${issue.key}`}
      aria-label={issue.title}
      className={cn(
        `tone-${issue.tone}`,
        "flex min-w-0 flex-col overflow-hidden rounded-xl border border-t-4 border-border border-t-[var(--tone)] bg-surface",
      )}
    >
      <header className="flex items-center justify-between gap-2 bg-[var(--tone-soft)] px-4 py-2.5">
        <h3 className="text-sm font-semibold text-[var(--tone-text)]">{issue.title}</h3>
        {data ? (
          <span className="text-lg leading-6 font-bold text-[var(--tone-text)] tabular-nums">
            {formatQuantity(data.total)}
          </span>
        ) : null}
      </header>
      {error && !data ? (
        <LoadError className="m-4" message={error} onRetry={reload} />
      ) : !data ? (
        <div className="space-y-3 p-4">
          <Skeleton className="h-16 rounded-lg" />
          <Skeleton className="h-16 rounded-lg" />
        </div>
      ) : data.cards.length === 0 ? (
        <p className="flex items-center gap-2 px-4 py-6 text-sm text-text-secondary">
          <CheckCircle2 className="h-5 w-5 shrink-0 text-success-text" aria-hidden="true" />
          {issue.calm}
        </p>
      ) : (
        <>
          <ul className="divide-y divide-border">
            {data.cards.map((card) => (
              <IssueItem
                key={card.card_id}
                card={card}
                issue={issue}
                showStore={locationId === null}
                onOpen={() => onOpen(card)}
              />
            ))}
          </ul>
          <div className="mt-auto border-t border-border p-2">
            <Link
              href={buildDecisionsHref({ locationId, ...ISSUE_FILTER[issue.key] })}
              className="flex min-h-9 items-center justify-center gap-1.5 rounded-lg text-sm font-semibold text-primary hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              Xem tất cả
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        </>
      )}
    </section>
  );
}

/** The few problems worth a decision today; each can be settled without leaving the page. */
export function IssueColumns({
  states,
  locationId,
  canPropose,
  onDecided,
}: {
  states: Readonly<Record<IssueKey, RequestState<PolicyBoardResponse>>>;
  locationId: string | null;
  canPropose: boolean;
  onDecided: () => void;
}) {
  const [open, setOpen] = useState<OpenPolicy | null>(null);
  const board = Object.values(states).find((state) => state.data)?.data ?? null;
  const canSubmit = canPropose && (board?.can_submit ?? false);
  return (
    <>
      <div className="grid items-stretch gap-4 lg:grid-cols-3">
        {ISSUES.map((issue) => (
          <IssueColumn
            key={issue.key}
            issue={issue}
            state={states[issue.key]}
            locationId={locationId}
            onOpen={(card) =>
              setOpen({ mode: card.state === "READY" && canSubmit ? "decide" : "evidence", card })
            }
          />
        ))}
      </div>
      <PolicyDialogs
        open={open}
        canApprove={board?.can_approve ?? false}
        canSubmit={canSubmit}
        onChange={setOpen}
        onDone={onDecided}
      />
    </>
  );
}
