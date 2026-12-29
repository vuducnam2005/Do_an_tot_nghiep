"use client";

import { X } from "lucide-react";
import { PolicyDecisionCard } from "@/components/decisions/policy-card";
import { formatQuantity } from "@/components/decisions/policy-helpers";
import type { PolicyBoardState } from "@/components/decisions/use-policy-board";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import type { PolicyCard } from "@/types/policy-board";

const GRID = "grid gap-4 lg:grid-cols-2";

/** The products that need a decision, most urgent first. */
export function PolicyQueue({
  state,
  chips,
  highlightedProductId,
  canApprove,
  canSubmit,
  onDecide,
  onEvidence,
  onShowMinor,
  onClearFilters,
}: {
  state: PolicyBoardState;
  /** Filters set by a link; each one can be removed on its own. */
  chips: readonly { key: string; label: string; onClear: () => void }[];
  highlightedProductId: string | null;
  canApprove: boolean;
  canSubmit: boolean;
  onDecide: (card: PolicyCard) => void;
  onEvidence: (card: PolicyCard) => void;
  onShowMinor: () => void;
  onClearFilters: (() => void) | null;
}) {
  const { board, status } = state;
  if (status === "error") return <LoadError message={state.error} onRetry={state.reload} />;
  if (!board) {
    return (
      <div className={GRID} aria-label="Đang tải danh sách cần quyết định">
        {[0, 1, 2, 3].map((item) => (
          <Skeleton key={item} className="h-80 w-full rounded-xl" />
        ))}
      </div>
    );
  }

  const remaining = board.total - board.cards.length;
  return (
    <section
      aria-label="Danh sách cần quyết định"
      aria-busy={status === "loading"}
      data-testid="policy-queue"
      className={cn("space-y-4 transition-opacity", status === "loading" && "opacity-60")}
    >
      {chips.length > 0 ? (
        <div className="flex flex-wrap gap-2">
          {chips.map((chip) => (
            <button
              key={chip.key}
              type="button"
              data-testid={`policy-chip-${chip.key}`}
              onClick={chip.onClear}
              className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-primary-soft px-3 py-1.5 text-xs font-medium text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              {chip.label}
              <X className="h-3.5 w-3.5" aria-hidden="true" />
              <span className="sr-only">Bỏ lọc</span>
            </button>
          ))}
        </div>
      ) : null}
      {board.notice_vi ? (
        <p className="rounded-lg border border-warning-border bg-warning-bg px-3 py-2 text-[13px] text-warning-text">
          {board.notice_vi}
        </p>
      ) : null}

      {board.cards.length === 0 ? (
        <EmptyNote
          title={
            onClearFilters
              ? "Không có mặt hàng nào khớp bộ lọc"
              : "Hiện không có mặt hàng nào cần quyết định"
          }
        >
          {onClearFilters ? (
            <Button variant="outline" className="mt-2" onClick={onClearFilters}>
              Xem tất cả
            </Button>
          ) : (
            "Tồn kho và giá bán đang ở mức an toàn."
          )}
        </EmptyNote>
      ) : (
        <div className={GRID}>
          {board.cards.map((card) => (
            <PolicyDecisionCard
              key={card.card_id}
              card={card}
              imminentDays={board.imminent_days}
              canApprove={canApprove}
              canSubmit={canSubmit}
              highlighted={highlightedProductId === card.product_id}
              onDecide={onDecide}
              onEvidence={onEvidence}
            />
          ))}
        </div>
      )}

      {remaining > 0 ? (
        <div className="flex justify-center">
          <Button
            variant="outline"
            data-testid="policy-load-more"
            className="h-10"
            disabled={state.loadingMore}
            onClick={state.loadMore}
          >
            {state.loadingMore ? "Đang tải…" : `Xem thêm ${formatQuantity(remaining)} mặt hàng`}
          </Button>
        </div>
      ) : null}
      {board.hidden_overstock_count > 0 ? (
        <p className="text-center text-[13px] text-text-secondary">
          Còn {formatQuantity(board.hidden_overstock_count)} mặt hàng tồn cao, chưa gấp.{" "}
          <button
            type="button"
            data-testid="policy-show-minor"
            className="cursor-pointer rounded font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            onClick={onShowMinor}
          >
            Xem thêm
          </button>
        </p>
      ) : null}
    </section>
  );
}
