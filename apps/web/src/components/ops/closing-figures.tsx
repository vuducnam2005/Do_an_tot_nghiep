import { toMoney } from "@/components/ops/ops-words";
import { formatCurrencyVnd, formatNumberVi } from "@/lib/formatters/retail";
import type { BranchDailyClosingPreviewResponse } from "@/types/branch-ops";

type Figures = Pick<
  BranchDailyClosingPreviewResponse,
  | "system_orders_count"
  | "system_net_revenue_vnd"
  | "pos_unpaid_revenue_vnd"
  | "debt_returns_vnd"
  | "debt_collected_cash_vnd"
  | "debt_collected_non_cash_vnd"
  | "expected_receipts_vnd"
>;

/** How the money the store should hold follows from what it sold that day. */
export function ClosingFigures({ figures }: { figures: Figures }) {
  const rows = [
    [`Doanh thu trong ngày (${formatNumberVi(figures.system_orders_count)} đơn)`, figures.system_net_revenue_vnd, ""],
    ["Bán chưa thu tiền", figures.pos_unpaid_revenue_vnd, "−"],
    ["Hàng trả trừ vào nợ", figures.debt_returns_vnd, "+"],
    ["Thu nợ tiền mặt", figures.debt_collected_cash_vnd, "+"],
    ["Thu nợ chuyển khoản", figures.debt_collected_non_cash_vnd, "+"],
  ].filter(([, amount], index) => index === 0 || toMoney(amount) !== 0);
  return (
    <dl className="rounded-lg border border-border px-4 py-2 text-sm">
      {rows.map(([label, amount, sign]) => (
        <div key={label} className="flex items-baseline justify-between gap-4 py-1.5">
          <dt className="text-text-secondary">{label}</dt>
          <dd className="font-medium text-on-surface tabular-nums">
            {sign}
            {formatCurrencyVnd(toMoney(amount))}
          </dd>
        </div>
      ))}
      <div className="mt-1 flex items-baseline justify-between gap-4 border-t border-border py-2">
        <dt className="font-semibold text-on-surface">Tiền phải có</dt>
        <dd className="text-base font-bold text-on-surface tabular-nums">
          {formatCurrencyVnd(toMoney(figures.expected_receipts_vnd))}
        </dd>
      </div>
    </dl>
  );
}

/** The counted money against the money there should be. */
export function Difference({ amount }: { amount: number }) {
  return (
    <p
      data-testid="closing-difference"
      className={`${amount === 0 ? "tone-green" : amount < 0 ? "tone-red" : "tone-amber"} flex items-baseline justify-between gap-4 rounded-lg bg-[var(--tone-soft)] px-4 py-2.5 text-sm font-semibold text-[var(--tone-text)]`}
    >
      <span>{amount === 0 ? "Khớp số" : amount < 0 ? "Thiếu tiền" : "Thừa tiền"}</span>
      <span className="text-base tabular-nums">{formatCurrencyVnd(Math.abs(amount))}</span>
    </p>
  );
}
