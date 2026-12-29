"use client";

import Link from "next/link";
import { ArrowRight, CheckCircle2 } from "lucide-react";
import {
  buildDecisionsHref,
  describeWork,
  formatCover,
  formatQuantity,
  laneTone,
} from "@/components/decisions/policy-helpers";
import { ProductThumb } from "@/components/products/product-thumb";
import { LoadError } from "@/components/shared/load-state";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchPolicyBoard } from "@/lib/api/policy-client";
import {
  formatCurrencyVnd,
  formatDateVi,
  formatNumberVi,
  formatPercentVi,
} from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import type { PolicyCard } from "@/types/policy-board";

/** What the figures say about one product at one store, in a few words. */
export function describeCard(card: PolicyCard): string {
  if (card.lane === "REVIEW_PRICE") {
    const margin = card.gross_margin_pct;
    return [
      margin === null
        ? null
        : margin < 0
          ? `Đang lỗ ${formatPercentVi(Math.abs(margin))}`
          : `Biên lãi ${formatPercentVi(margin)}`,
      card.suggested_price_vnd === null
        ? null
        : `giá nên là ${formatCurrencyVnd(card.suggested_price_vnd)}`,
    ]
      .filter(Boolean)
      .join(" · ");
  }
  if (card.lane === "CLEAR_STOCK") {
    return card.near_expiry_units > 0 && card.earliest_expiry_date
      ? `${formatQuantity(card.near_expiry_units, card.unit)} cận hạn · HSD ${formatDateVi(card.earliest_expiry_date)}`
      : `Tồn ${formatQuantity(card.sellable_units, card.unit)} · đủ bán ${formatCover(card.days_of_cover)}`;
  }
  return `Còn ${formatQuantity(card.sellable_units, card.unit)} · đủ bán ${formatCover(card.days_of_cover)}`;
}

/** The most pressing decisions, each a link to where it is made. */
export function DecisionList({
  locationId,
  size = 5,
  calm = "Không có việc nào cần quyết định.",
}: {
  locationId: string | null;
  size?: number;
  calm?: string;
}) {
  const { data, error, reload } = useRequest(
    `${locationId ?? ""}|${size}`,
    (signal) => fetchPolicyBoard({ locationId, pageSize: size }, signal),
    "Chưa tải được việc cần quyết định. Vui lòng thử lại.",
    "decisions",
  );
  useRealtimeDomains(
    ["decisions_alerts", "inventory", "sales", "commerce_orders", "purchasing_finance"],
    () => reload({ silent: true }),
    { debounceMs: 300 },
  );
  if (error && !data) return <LoadError message={error} onRetry={reload} />;
  if (!data) return <Skeleton className="h-64 rounded-lg" />;
  if (data.cards.length === 0) {
    return (
      <p className="flex items-center gap-2 text-sm text-text-secondary">
        <CheckCircle2 className="h-5 w-5 text-success-text" aria-hidden="true" />
        {calm}
      </p>
    );
  }
  return (
    <div data-testid="decision-list">
      <ul className="divide-y divide-border">
        {data.cards.map((card) => (
          <li key={card.card_id}>
            <Link
              href={buildDecisionsHref({
                locationId: card.location_id,
                productId: card.product_id,
              })}
              className={`tone-${laneTone(card)} group flex items-center gap-3 rounded-lg py-2.5 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary`}
            >
              <ProductThumb url={card.image_url} alt="" />
              <span className="min-w-0 flex-1">
                <span className="line-clamp-2 text-sm leading-5 font-medium text-on-surface group-hover:text-primary">
                  {card.product_name}
                </span>
                <span className="block text-xs text-text-secondary tabular-nums">
                  {locationId ? null : `${card.location_name} · `}
                  {describeCard(card)}
                </span>
              </span>
              <span className="shrink-0 rounded-full bg-[var(--tone-soft)] px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap text-[var(--tone-text)]">
                {describeWork(card)}
              </span>
            </Link>
          </li>
        ))}
      </ul>
      {data.total > data.cards.length ? (
        <Link
          href={buildDecisionsHref({ locationId })}
          className="mt-2 inline-flex items-center gap-1.5 rounded text-sm font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          Xem cả {formatNumberVi(data.total)} việc
          <ArrowRight className="h-4 w-4" aria-hidden="true" />
        </Link>
      ) : null}
    </div>
  );
}
