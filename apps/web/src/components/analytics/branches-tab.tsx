"use client";

import { ArrowDown, ArrowUp, ArrowUpDown } from "lucide-react";
import { useState } from "react";
import { BranchComparisonChart } from "@/components/charts/branch-comparison-chart";
import { Panel } from "@/components/charts/chart-parts";
import { ChangeBadge } from "@/components/shared/change-badge";
import { formatCurrencyVnd, formatNumberVi, formatPercentVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { ProfitBranch } from "@/types/profit";

type SortKey =
  "gross_profit" | "net_revenue" | "gross_margin_pct" | "return_rate_pct" | "orders_count";

interface Mark {
  text: string;
  tone: "green" | "red" | "amber";
}

const amount = (branch: ProfitBranch, key: SortKey) => branch[key] ?? Number.NEGATIVE_INFINITY;

/** Says what stands out at each store, but only when the stores really differ. */
export function markBranches(branches: readonly ProfitBranch[]): Map<string, Mark[]> {
  const marks = new Map<string, Mark[]>();
  const add = (branch: ProfitBranch | undefined, mark: Mark) => {
    if (branch) marks.set(branch.location_code, [...(marks.get(branch.location_code) ?? []), mark]);
  };
  const order = (key: SortKey) => {
    const known = branches.filter((branch) => branch[key] !== null);
    const sorted = [...known].sort((a, b) => amount(b, key) - amount(a, key));
    return sorted.length > 1 && amount(sorted[0], key) > amount(sorted[sorted.length - 1], key)
      ? sorted
      : [];
  };
  add(order("gross_profit")[0], { text: "Sinh lời tốt nhất", tone: "green" });
  add(order("gross_margin_pct").at(-1), { text: "Biên lãi thấp nhất", tone: "amber" });
  add(order("return_rate_pct")[0], { text: "Trả hàng nhiều nhất", tone: "red" });
  return marks;
}

/** Which store earns the most, which one gives most of it back. */
export function BranchesTab({
  branches,
  showProfit,
  selectedId,
  onSelect,
}: {
  branches: readonly ProfitBranch[];
  showProfit: boolean;
  selectedId: string | null;
  onSelect: (locationId: string | null) => void;
}) {
  const [sort, setSort] = useState<{ key: SortKey; down: boolean }>({
    key: showProfit ? "gross_profit" : "net_revenue",
    down: true,
  });
  const rows = [...branches].sort(
    (a, b) => (amount(b, sort.key) - amount(a, sort.key)) * (sort.down ? 1 : -1),
  );
  const marks = markBranches(branches);
  const columns: { key: SortKey; label: string }[] = [
    { key: "net_revenue", label: "Doanh thu thuần" },
    ...(showProfit
      ? [
          { key: "gross_profit" as const, label: "Lãi gộp" },
          { key: "gross_margin_pct" as const, label: "Biên lãi" },
        ]
      : []),
    { key: "orders_count", label: "Đơn hàng" },
    { key: "return_rate_pct", label: "Tỷ lệ trả hàng" },
  ];
  const cell = (branch: ProfitBranch, key: SortKey) => {
    if (key === "net_revenue") {
      return (
        <span className="inline-flex flex-wrap items-center justify-end gap-1.5">
          <span className="font-semibold">{formatCurrencyVnd(branch.net_revenue)}</span>
          <ChangeBadge value={branch.previous?.net_revenue_growth_pct} />
        </span>
      );
    }
    if (key === "gross_profit") {
      return branch.gross_profit === null ? (
        "—"
      ) : (
        <span
          className={cn(
            "font-bold",
            branch.gross_profit < 0 ? "text-danger-text" : "text-success-text",
          )}
        >
          {formatCurrencyVnd(branch.gross_profit)}
        </span>
      );
    }
    if (key === "gross_margin_pct") {
      return (
        <span className="inline-flex flex-wrap items-center justify-end gap-1.5">
          {formatPercentVi(branch.gross_margin_pct)}
          <ChangeBadge value={branch.previous?.margin_change_points} unit="points" />
        </span>
      );
    }
    return key === "orders_count"
      ? formatNumberVi(branch.orders_count)
      : formatPercentVi(branch.return_rate_pct);
  };

  return (
    <div className="grid gap-4">
      <Panel
        testId="branch-profit-chart"
        title={showProfit ? "Doanh thu, Lãi gộp & Biên lãi từng cơ sở" : "Doanh thu từng cơ sở"}
        note={
          selectedId ? (
            <button
              type="button"
              onClick={() => onSelect(null)}
              className="cursor-pointer font-semibold text-primary hover:underline"
            >
              Bỏ làm nổi bật
            </button>
          ) : (
            "Bấm vào một cơ sở để làm nổi bật"
          )
        }
      >
        <BranchComparisonChart
          branches={branches}
          showProfit={showProfit}
          showMargin={showProfit}
          selectedId={selectedId}
          onSelect={(id) => onSelect(id === selectedId ? null : id)}
          height={320}
        />
      </Panel>
      <Panel testId="branch-ranking" title="Xếp hạng cơ sở">
        <table className="hidden w-full text-sm md:table">
          <thead className="border-b border-border text-xs text-text-secondary">
            <tr>
              <th className="py-2 pr-3 text-left font-semibold">Cơ sở</th>
              {columns.map((column) => {
                const active = sort.key === column.key;
                const Icon = active ? (sort.down ? ArrowDown : ArrowUp) : ArrowUpDown;
                return (
                  <th
                    key={column.key}
                    aria-sort={active ? (sort.down ? "descending" : "ascending") : "none"}
                    className="py-2 pl-3 text-right font-semibold"
                  >
                    <button
                      type="button"
                      onClick={() => setSort({ key: column.key, down: active ? !sort.down : true })}
                      className="inline-flex cursor-pointer items-center gap-1 rounded hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      {column.label}
                      <Icon className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </th>
                );
              })}
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {rows.map((branch, index) => (
              <tr
                key={branch.location_code}
                className={cn(branch.location_id === selectedId && "bg-primary-soft")}
              >
                <td className="py-3 pr-3">
                  <span className="flex items-center gap-2.5">
                    <span className="w-5 text-center text-xs font-bold text-text-secondary tabular-nums">
                      {index + 1}
                    </span>
                    <span>
                      <span className="block font-semibold text-on-surface">
                        {branch.location_name}
                      </span>
                      <MarkRow marks={marks.get(branch.location_code)} />
                    </span>
                  </span>
                </td>
                {columns.map((column) => (
                  <td
                    key={column.key}
                    className="py-3 pl-3 text-right text-on-surface tabular-nums"
                  >
                    {cell(branch, column.key)}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        <ul className="divide-y divide-border md:hidden">
          {rows.map((branch, index) => (
            <li
              key={branch.location_code}
              className={cn(
                "space-y-2 py-3",
                branch.location_id === selectedId && "bg-primary-soft",
              )}
            >
              <div>
                <p className="font-semibold text-on-surface">
                  {index + 1}. {branch.location_name}
                </p>
                <MarkRow marks={marks.get(branch.location_code)} />
              </div>
              <dl className="grid grid-cols-2 gap-x-4 gap-y-1.5 text-sm">
                {columns.map((column) => (
                  <div key={column.key}>
                    <dt className="text-xs text-text-secondary">{column.label}</dt>
                    <dd className="text-on-surface tabular-nums">{cell(branch, column.key)}</dd>
                  </div>
                ))}
              </dl>
            </li>
          ))}
        </ul>
      </Panel>
    </div>
  );
}

function MarkRow({ marks }: { marks: readonly Mark[] | undefined }) {
  if (!marks) return null;
  return (
    <span className="mt-0.5 flex flex-wrap gap-1">
      {marks.map((mark) => (
        <span
          key={mark.text}
          className={`tone-${mark.tone} rounded-full bg-[var(--tone-soft)] px-2 py-0.5 text-xs font-semibold whitespace-nowrap text-[var(--tone-text)]`}
        >
          {mark.text}
        </span>
      ))}
    </span>
  );
}
