"use client";

import {
  formatSignedDeltaVi,
  getMovementTypeMeta,
} from "@/components/inventory/inventory-helpers";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { StockMovementsListResponse } from "@/types/inventory";

/** Everything that went in or out, newest first: what, where, how many, how many are left. */
export function StockMovementsList({
  items,
}: {
  items: StockMovementsListResponse["items"];
}) {
  const delta = (value: number) =>
    cn("font-bold tabular-nums", value < 0 ? "text-danger-text" : "text-success-text");
  return (
    <>
      <div className="hidden overflow-x-auto md:block">
        <table className="min-w-full text-left text-sm" data-testid="inv-movements-table">
          <thead className="border-b border-border text-xs font-semibold text-text-secondary">
            <tr>
              <th className="px-3 py-2.5">Thời điểm</th>
              <th className="px-3 py-2.5">Sản phẩm</th>
              <th className="px-3 py-2.5">Chi nhánh</th>
              <th className="px-3 py-2.5">Việc</th>
              <th className="px-3 py-2.5 text-right whitespace-nowrap">Thay đổi</th>
              <th className="px-3 py-2.5 text-right whitespace-nowrap">Còn lại</th>
              <th className="px-3 py-2.5">Chứng từ</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {items.map((row) => (
              <tr key={row.ledger_entry_id} className="hover:bg-surface-subtle">
                <td className="px-3 py-2.5 whitespace-nowrap text-text-secondary tabular-nums">
                  {formatDateTimeVi(row.occurred_at)}
                </td>
                <td className="px-3 py-2.5 font-medium text-on-surface">{row.product_name}</td>
                <td className="px-3 py-2.5 text-text-secondary">{row.location_name}</td>
                <td className="px-3 py-2.5 text-on-surface">
                  {getMovementTypeMeta(row.movement_type).label}
                </td>
                <td className={cn("px-3 py-2.5 text-right", delta(row.quantity_delta))}>
                  {formatSignedDeltaVi(row.quantity_delta)}
                </td>
                <td className="px-3 py-2.5 text-right text-on-surface tabular-nums">
                  {formatNumberVi(row.quantity_after)}
                </td>
                <td
                  className="max-w-56 truncate px-3 py-2.5 text-text-secondary"
                  title={row.reason ?? undefined}
                >
                  {row.reference_code}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="divide-y divide-border text-sm md:hidden">
        {items.map((row) => (
          <li key={row.ledger_entry_id} className="py-3">
            <div className="flex items-start justify-between gap-2">
              <span className="font-semibold text-on-surface">{row.product_name}</span>
              <span className={delta(row.quantity_delta)}>
                {formatSignedDeltaVi(row.quantity_delta)}
              </span>
            </div>
            <p className="mt-0.5 text-xs text-text-secondary">
              {getMovementTypeMeta(row.movement_type).label} · {row.location_name} ·{" "}
              {formatDateTimeVi(row.occurred_at)}
            </p>
          </li>
        ))}
      </ul>
    </>
  );
}
