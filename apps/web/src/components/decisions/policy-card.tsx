"use client";

import Link from "next/link";
import {
  ArrowRightLeft,
  Coins,
  FileText,
  Flame,
  LineChart,
  PackageMinus,
  PackagePlus,
  ShieldCheck,
  Store,
  Tags,
  TrendingUp,
  Truck,
  type LucideIcon,
} from "lucide-react";
import { ProductThumb } from "@/components/products/product-thumb";
import {
  buildQuickReceiptPrefillHref,
  buildTransferPrefillHref,
  coverShare,
  describeWork,
  formatCover,
  formatGrowth,
  formatQuantity,
  getDailyBasisLabel,
  getPrimaryLabel,
  laneTone,
  readStockLevel,
  type LaneTone,
  type StockLevel,
} from "@/components/decisions/policy-helpers";
import { Button } from "@/components/ui/button";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatDateVi,
  formatPercentVi,
} from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { PolicyCard } from "@/types/policy-board";

const TONE_ICON: Record<LaneTone, LucideIcon> = {
  red: PackagePlus,
  orange: PackagePlus,
  blue: Truck,
  amber: PackageMinus,
  violet: ArrowRightLeft,
  teal: ShieldCheck,
};

const LEVEL_TONE: Record<StockLevel, string> = {
  low: "tone-red",
  tight: "tone-amber",
  fine: "tone-green",
  high: "tone-orange",
};

function KeyBox({
  label,
  children,
  className,
}: {
  label: string;
  children: React.ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("min-w-0 rounded-lg border border-border bg-surface px-3 py-2.5", className)}>
      <dt className="text-xs font-medium text-text-secondary">{label}</dt>
      <dd className="mt-0.5">{children}</dd>
    </div>
  );
}

/** Units sold per day over the last days, small enough to sit under the average. */
function SalesBars({ values }: { values: readonly number[] }) {
  const top = Math.max(...values, 1);
  if (values.length < 2 || values.every((value) => value === 0)) return null;
  return (
    <span aria-hidden="true" className="mt-1.5 flex h-5 items-end gap-0.5">
      {values.map((value, index) => (
        <span
          key={index}
          className="min-h-px max-w-2 flex-1 rounded-t-[2px] bg-[var(--chart-revenue)] opacity-70"
          style={{ height: `${Math.round((value / top) * 100)}%` }}
        />
      ))}
    </span>
  );
}

function PriceLine({ card }: { card: PolicyCard }) {
  const price = card.average_price_vnd ?? card.list_price_vnd;
  if (card.lane !== "CLEAR_STOCK" && card.lane !== "REVIEW_PRICE") return null;
  return (
    <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[13px] text-text-secondary tabular-nums">
      {price !== null && card.suggested_price_vnd !== null ? (
        <span>
          Giá bán {formatCurrencyVnd(price)}{" "}
          <strong className="font-semibold text-on-surface">
            → {formatCurrencyVnd(card.suggested_price_vnd)}
          </strong>
        </span>
      ) : null}
      {card.suggested_discount_pct ? <span>Ưu đãi {card.suggested_discount_pct}%</span> : null}
      {card.gross_margin_pct !== null ? (
        <span className={card.gross_margin_pct < 0 ? "font-semibold text-danger-text" : undefined}>
          {card.gross_margin_pct < 0 ? "Đang lỗ" : "Biên lãi"}{" "}
          {formatPercentVi(card.gross_margin_pct)}
        </span>
      ) : null}
    </p>
  );
}

/** One decision: what is short or stuck, at which store, and the capital-optimal way to act on it. */
export function PolicyDecisionCard({
  card,
  imminentDays,
  canApprove,
  canSubmit,
  highlighted = false,
  onDecide,
  onEvidence,
}: {
  card: PolicyCard;
  imminentDays: number;
  canApprove: boolean;
  canSubmit: boolean;
  highlighted?: boolean;
  onDecide: (card: PolicyCard) => void;
  onEvidence: (card: PolicyCard) => void;
}) {
  const tone = laneTone(card);
  const Icon = card.lane === "REVIEW_PRICE" ? Tags : TONE_ICON[tone];
  const level = readStockLevel(card, imminentDays);
  const growth = card.growth_pct ?? card.surge?.growth_pct ?? null;
  const plan = card.fulfillment_plan ?? null;
  const isRestockCard =
    card.kind === "RESTOCK" ||
    card.lane === "RESTOCK" ||
    card.lane === "TRANSFER" ||
    card.groups.includes("STOCKOUT");
  const mode =
    plan?.mode ??
    (card.lane === "TRANSFER" && (card.central_units ?? 0) > 0
      ? "TRANSFER_FROM_CENTRAL"
      : "BUY_FROM_SUPPLIER");

  const transferQty =
    plan?.transfer_qty ??
    card.actions.find((a) => a.action === "TRANSFER")?.base_qty ??
    0;
  const buyQty =
    plan?.buy_qty ??
    card.actions.find((a) => a.action === "BUY" || a.action === "REFERENCE_SHORTFALL")?.base_qty ??
    0;
  const estBuyCost = plan?.estimated_buy_cost_vnd ?? null;
  const estSavings = plan?.estimated_savings_vnd ?? null;

  return (
    <article
      data-testid="policy-card"
      data-lane={card.lane}
      data-fulfillment-mode={plan?.mode ?? ""}
      className={cn(
        `tone-${tone}`,
        "flex min-w-0 flex-col overflow-hidden rounded-xl border border-l-4 border-border border-l-[var(--tone)] bg-surface shadow-[0_1px_3px_rgba(16,42,67,0.06)]",
        highlighted && "ring-2 ring-primary",
      )}
    >
      <header className="flex flex-wrap items-center justify-between gap-2 bg-[var(--tone-soft)] px-4 py-2">
        <span className="inline-flex items-center gap-1.5 text-[13px] font-semibold text-[var(--tone-text)]">
          <Icon className="h-4 w-4" aria-hidden="true" />
          {describeWork(card)} · {card.badge_vi}
        </span>
        <span className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2.5 py-0.5 text-xs font-semibold text-on-surface">
          <Store className="h-3.5 w-3.5 text-text-secondary" aria-hidden="true" />
          {card.location_name}
        </span>
      </header>

      <div className="flex flex-1 flex-col gap-3 p-4">
        <div className="flex min-w-0 items-start gap-3">
          <ProductThumb url={card.image_url} alt={card.product_name} size="lg" />
          <div className="min-w-0 flex-1">
            <h3 className="line-clamp-2 text-[15px] leading-5 font-semibold text-on-surface">
              {card.product_name}
            </h3>
            <p className="mt-0.5 truncate text-xs text-text-secondary">
              {[card.product_code, card.category].filter(Boolean).join(" · ")}
            </p>
            {(card.financial_impact_label_vi || (card.online_waiting_customers ?? 0) > 0) ? (
              <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                {card.financial_impact_label_vi ? (
                  <span
                    data-testid="policy-vnd-impact-badge"
                    className={cn(
                      "inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[11px] font-bold tabular-nums",
                      card.kind === "REVIEW_PRICE"
                        ? "border-rose-200 bg-rose-50 text-rose-700"
                        : card.kind === "CLEAR_STOCK"
                          ? "border-amber-200 bg-amber-50 text-amber-800"
                          : "border-emerald-200 bg-emerald-50 text-emerald-800",
                    )}
                  >
                    <Coins className="h-3 w-3 shrink-0" aria-hidden="true" />
                    {card.financial_impact_label_vi}
                  </span>
                ) : null}
                {(card.online_waiting_customers ?? 0) > 0 ? (
                  <span
                    data-testid="policy-online-waiting-badge"
                    className="inline-flex items-center gap-1 rounded-full border border-orange-300 bg-orange-50 px-2 py-0.5 text-[11px] font-bold text-orange-800 tabular-nums"
                  >
                    <Flame className="h-3 w-3 shrink-0 text-orange-600" aria-hidden="true" />
                    {card.online_waiting_customers} khách đang chờ mua online
                  </span>
                ) : null}
              </div>
            ) : null}
          </div>
        </div>

        <dl className="grid grid-cols-2 gap-2">
          <KeyBox label="Tồn tại cơ sở">
            <span
              className={cn(
                LEVEL_TONE[level],
                "text-lg font-bold tabular-nums",
                level === "low" || level === "high" ? "text-[var(--tone-text)]" : "text-on-surface",
              )}
            >
              {formatQuantity(card.sellable_units)}
            </span>{" "}
            <span className="text-xs text-text-secondary">{card.unit}</span>
            {card.near_expiry_units > 0 ? (
              <span className="block text-xs font-medium text-warning-text">
                {formatQuantity(card.near_expiry_units)} cận hạn
                {card.earliest_expiry_date ? ` · HSD ${formatDateVi(card.earliest_expiry_date)}` : ""}
              </span>
            ) : null}
          </KeyBox>
          <KeyBox
            label={
              plan?.mode === "TRANSFER_FROM_PEER_STORE" && plan.peer_location_name
                ? `Dư tại ${plan.peer_location_name}`
                : "Tồn tại Kho tổng"
            }
          >
            {plan?.mode === "TRANSFER_FROM_PEER_STORE" && (plan.peer_surplus_before ?? 0) > 0 ? (
              <>
                <span className="text-lg font-bold text-primary tabular-nums">
                  {formatQuantity(plan.peer_surplus_before)}
                </span>{" "}
                <span className="text-xs text-text-secondary">{card.unit}</span>
                <span className="block text-[11px] font-medium text-primary">
                  Kho tổng 0 · Luân chuyển 0 ₫
                </span>
              </>
            ) : (
              <>
                <span
                  className={cn(
                    "text-lg font-bold tabular-nums",
                    card.central_units !== null && card.central_units > 0
                      ? "text-primary"
                      : card.central_units === 0 && isRestockCard
                        ? "text-danger-text"
                        : "text-on-surface",
                  )}
                >
                  {formatQuantity(card.central_units)}
                </span>{" "}
                {card.central_units === null ? null : (
                  <span className="text-xs text-text-secondary">{card.unit}</span>
                )}
                {card.central_units !== null && isRestockCard ? (
                  <span className="block text-[11px] font-medium text-text-secondary">
                    {card.central_units > 0
                      ? "Sẵn hàng điều chuyển"
                      : (plan?.peer_surplus_before ?? 0) > 0 && plan?.peer_location_name
                        ? `${plan.peer_location_name} dư ${formatQuantity(plan.peer_surplus_before)}`
                        : "Đã hết — cần nhập mới"}
                  </span>
                ) : null}
              </>
            )}
          </KeyBox>
          <KeyBox label={getDailyBasisLabel(card.daily_basis)}>
            <span className="flex flex-wrap items-baseline gap-x-1.5 gap-y-1">
              <span className="text-lg font-bold text-on-surface tabular-nums">
                {formatQuantity(card.daily_units)}
              </span>
              <span className="text-xs text-text-secondary">{card.unit}/ngày</span>
              {growth !== null && growth >= 10 ? (
                <span className="inline-flex items-center gap-0.5 self-center rounded-full bg-success-bg px-1.5 py-0.5 text-[11px] font-bold text-success-text tabular-nums">
                  <TrendingUp className="h-3 w-3" aria-hidden="true" />
                  {formatGrowth(growth)}
                </span>
              ) : null}
            </span>
            <SalesBars values={card.recent_daily_units} />
          </KeyBox>
          <KeyBox label="Đủ bán trong">
            <span
              className={cn(
                "text-lg font-bold tabular-nums",
                card.days_of_cover === 0 ? "text-danger-text" : "text-on-surface",
              )}
            >
              {card.days_of_cover === 0 ? "0 ngày" : formatCover(card.days_of_cover)}
            </span>
            {card.days_of_cover === 0 ? (
              <span className="ml-1.5 text-[11px] font-semibold text-danger-text">
                (Đã hết hàng)
              </span>
            ) : null}
            <span
              aria-hidden="true"
              className={cn(
                LEVEL_TONE[level],
                "mt-1.5 block h-2 overflow-hidden rounded-full bg-surface-subtle",
              )}
            >
              <span
                className="block h-full rounded-full bg-[var(--tone)]"
                style={{ width: `${coverShare(card.days_of_cover)}%` }}
              />
            </span>
          </KeyBox>
        </dl>

        <div className="space-y-1.5 rounded-lg bg-[var(--tone-soft)] px-3 py-2.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm leading-5 font-bold text-on-surface">
              Đề xuất: {card.proposal_vi}
            </p>
            {plan ? (
              mode === "TRANSFER_FROM_CENTRAL" || mode === "TRANSFER_FROM_PEER_STORE" ? (
                <span
                  data-testid="policy-cash-impact-badge"
                  className="inline-flex items-center rounded-full border border-primary/25 bg-surface px-2.5 py-0.5 text-xs font-bold text-primary tabular-nums whitespace-nowrap"
                >
                  Chi mua mới: 0 ₫
                  {estSavings !== null && estSavings > 0
                    ? ` · Tiết kiệm ${formatCompactVnd(estSavings)}`
                    : ""}
                </span>
              ) : mode === "HYBRID_TRANSFER_AND_BUY" ? (
                <span
                  data-testid="policy-cash-impact-badge"
                  className="inline-flex items-center rounded-full border border-violet-300 bg-surface px-2.5 py-0.5 text-xs font-bold text-violet-700 tabular-nums whitespace-nowrap"
                >
                  Chuyển 0 ₫{estBuyCost !== null ? ` · Nhập −${formatCompactVnd(estBuyCost)}` : ""}
                </span>
              ) : estBuyCost !== null && estBuyCost > 0 ? (
                <span
                  data-testid="policy-cash-impact-badge"
                  className="inline-flex items-center rounded-full border border-amber-300 bg-surface px-2.5 py-0.5 text-xs font-bold text-amber-800 tabular-nums whitespace-nowrap"
                >
                  Dự kiến chi: −{formatCurrencyVnd(estBuyCost)}
                </span>
              ) : null
            ) : null}
          </div>
          {plan?.summary_vi ? (
            <p className="text-xs leading-5 text-text-secondary tabular-nums">
              {plan.summary_vi}
            </p>
          ) : null}
          <PriceLine card={card} />
          {card.conflicts.map((conflict) => (
            <p key={conflict.code} className="text-[13px] font-medium text-danger-text">
              {conflict.message_vi}
            </p>
          ))}
        </div>

        <div className="mt-auto flex flex-wrap items-center gap-2">
          {/* Primary Capital-Optimal Action Buttons */}
          {isRestockCard &&
          (mode === "TRANSFER_FROM_CENTRAL" || mode === "TRANSFER_FROM_PEER_STORE") &&
          transferQty > 0 ? (
            <>
              <Link
                href={buildTransferPrefillHref(card)}
                data-testid="policy-quick-transfer-link"
                className="inline-flex h-10 items-center gap-1.5 rounded-lg bg-primary px-3.5 text-sm font-semibold text-white whitespace-nowrap shadow-xs transition-colors hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <Truck className="h-4 w-4" aria-hidden="true" />
                {mode === "TRANSFER_FROM_PEER_STORE"
                  ? `Luân chuyển từ ${plan?.peer_location_name ?? "cơ sở dư"} (${formatQuantity(transferQty, card.unit)}) →`
                  : `Điều chuyển từ Kho tổng (${formatQuantity(transferQty, card.unit)}) →`}
              </Link>
              <Link
                href={buildQuickReceiptPrefillHref(card, { forceBuyFullShortage: true })}
                data-testid="policy-secondary-buy-link"
                className="inline-flex h-9 items-center px-2 text-xs font-medium text-text-secondary underline-offset-2 hover:text-primary hover:underline"
              >
                Nhập mới từ NCC
              </Link>
            </>
          ) : isRestockCard && mode === "HYBRID_TRANSFER_AND_BUY" ? (
            <>
              {transferQty > 0 ? (
                <Link
                  href={buildTransferPrefillHref(card)}
                  data-testid="policy-quick-transfer-link"
                  className="inline-flex h-10 items-center gap-1.5 rounded-lg bg-primary px-3.5 text-sm font-semibold text-white whitespace-nowrap shadow-xs transition-colors hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <Truck className="h-4 w-4" aria-hidden="true" />
                  Điều chuyển {formatQuantity(transferQty)} từ Kho tổng →
                </Link>
              ) : null}
              {buyQty > 0 ? (
                <Link
                  href={buildQuickReceiptPrefillHref(card)}
                  data-testid="policy-quick-receive-link"
                  className="inline-flex h-10 items-center gap-1.5 rounded-lg border border-violet-300 bg-violet-50 px-3.5 text-sm font-semibold text-violet-800 whitespace-nowrap transition-colors hover:bg-violet-700 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <PackagePlus className="h-4 w-4" aria-hidden="true" />
                  Nhập thêm {formatQuantity(buyQty)}
                  {estBuyCost !== null && estBuyCost > 0
                    ? ` (−${formatCompactVnd(estBuyCost)})`
                    : ""}{" "}
                  →
                </Link>
              ) : null}
            </>
          ) : isRestockCard && card.kind === "RESTOCK" ? (
            <Link
              href={buildQuickReceiptPrefillHref(card)}
              data-testid="policy-quick-receive-link"
              className="inline-flex h-10 items-center gap-1.5 rounded-lg bg-amber-600 px-3.5 text-sm font-semibold text-white whitespace-nowrap shadow-xs transition-colors hover:bg-amber-700 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <PackagePlus className="h-4 w-4" aria-hidden="true" />
              Nhập hàng ngay
              {estBuyCost !== null && estBuyCost > 0
                ? ` (−${formatCompactVnd(estBuyCost)})`
                : ""}{" "}
              →
            </Link>
          ) : null}

          {card.state === "READY" && canSubmit && card.kind !== "RESTOCK" ? (
            <Button
              data-testid="policy-decide"
              className="h-10 flex-1 px-4 font-semibold sm:flex-none"
              onClick={() => onDecide(card)}
            >
              {getPrimaryLabel(canApprove)}
            </Button>
          ) : card.state === "READY" && canSubmit && card.kind === "RESTOCK" ? (
            <Button
              variant="outline"
              data-testid="policy-decide"
              className="h-10 px-3.5 font-semibold"
              onClick={() => onDecide(card)}
            >
              {getPrimaryLabel(canApprove)}
            </Button>
          ) : null}

          {card.state === "NEEDS_SETUP" && card.setup_href ? (
            <Link
              href={card.setup_href}
              className="inline-flex h-10 flex-1 items-center justify-center rounded-lg border border-border-strong px-4 text-sm font-semibold text-on-surface hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:flex-none"
            >
              {card.setup_label_vi ?? "Bổ sung thông tin"}
            </Link>
          ) : null}
          {card.documents.slice(0, 2).map((document) => (
            <Link
              key={document.document_id}
              href={document.href}
              className="inline-flex h-10 items-center gap-1.5 rounded-lg border border-border px-3 text-[13px] font-medium text-primary hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <FileText className="h-4 w-4" aria-hidden="true" />
              {document.code}
            </Link>
          ))}
          <Button
            variant="ghost"
            data-testid="policy-evidence"
            className="h-10"
            onClick={() => onEvidence(card)}
          >
            <LineChart className="h-4 w-4" aria-hidden="true" />
            Xem căn cứ
          </Button>
        </div>
        {card.state_note_vi && card.state !== "READY" ? (
          <p className="text-xs text-text-secondary">{card.state_note_vi}</p>
        ) : null}
      </div>
    </article>
  );
}
