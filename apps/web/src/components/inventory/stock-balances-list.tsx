"use client";

import Link from "next/link";
import { History } from "lucide-react";
import { getBalanceStockStatusMeta } from "@/components/inventory/inventory-helpers";
import { Badge } from "@/components/ui/badge";
import { formatNumberVi } from "@/lib/formatters/retail";
import type { StockBalanceRow } from "@/types/inventory";

/** Only what needs attention: out, running low, expired or set aside. Normal stock shows nothing. */
function StockProblems({ row }: { row: StockBalanceRow }) {
  const meta = getBalanceStockStatusMeta(row.stock_status);
  const expired = row.expired_quantity ?? 0;
  const quarantined = row.quarantined_quantity ?? 0;
  return (
    <>
      {row.stock_status === "OUT_OF_STOCK" || row.stock_status === "LOW_STOCK" ? (
        <Badge variant={meta.variant}>{meta.label}</Badge>
      ) : null}
      {expired > 0 ? <Badge variant="danger">Hết hạn {formatNumberVi(expired)}</Badge> : null}
      {quarantined > 0 ? (
        <Badge variant="warning">Cách ly {formatNumberVi(quarantined)}</Badge>
      ) : null}
    </>
  );
}

/** Stock of every product at every branch the account may see. */
export function StockBalancesList({
  rows,
  onOpen,
}: {
  rows: readonly StockBalanceRow[];
  onOpen: (row: StockBalanceRow) => void;
}) {
  const href = (row: StockBalanceRow) =>
    `/inventory?${new URLSearchParams({
      tab: "movements",
      location_id: row.location_id,
      product_id: row.product_code || row.external_product_id,
    }).toString()}`;
  const inbound = (row: StockBalanceRow) =>
    row.inbound_in_transit_quantity + (row.pending_po_inbound_quantity ?? 0);
  const head = "px-3 py-2.5 text-right whitespace-nowrap";
  return (
    <>
      <div className="hidden overflow-x-auto md:block">
        <table className="min-w-full text-left text-sm" data-testid="inv-balances-table">
          <thead className="border-b border-border text-xs font-semibold text-text-secondary">
            <tr>
              <th className="px-3 py-2.5">Sản phẩm</th>
              <th className="px-3 py-2.5">Chi nhánh</th>
              <th className={head}>Tại chỗ</th>
              <th className={head}>Bán được</th>
              <th className={head}>Đang về</th>
              <th className="px-3 py-2.5">
                <span className="sr-only">Cần chú ý</span>
              </th>
              <th className="px-3 py-2.5">
                <span className="sr-only">Lịch sử kho</span>
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-border">
            {rows.map((row) => (
              <tr
                key={`${row.location_id}-${row.product_id}`}
                data-testid={`balance-row-${row.location_code}-${row.external_product_id}`}
                className="hover:bg-surface-subtle"
              >
                <td className="px-3 py-2.5">
                  <button
                    type="button"
                    onClick={() => onOpen(row)}
                    className="cursor-pointer rounded text-left font-semibold text-on-surface hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    {row.product_name}
                    <span className="block text-xs font-normal text-text-secondary">
                      {row.product_code || row.external_product_id}
                    </span>
                  </button>
                </td>
                <td className="px-3 py-2.5 text-text-secondary">{row.location_name}</td>
                <td className="px-3 py-2.5 text-right text-text-secondary tabular-nums">
                  {formatNumberVi(row.on_hand_quantity)}
                </td>
                <td className="px-3 py-2.5 text-right font-bold whitespace-nowrap text-on-surface tabular-nums">
                  {formatNumberVi(row.sellable_quantity)}
                  {row.unit ? (
                    <span className="ml-1 text-xs font-normal text-text-secondary">{row.unit}</span>
                  ) : null}
                </td>
                <td className="px-3 py-2.5 text-right text-text-secondary tabular-nums">
                  {inbound(row) > 0 ? `+${formatNumberVi(inbound(row))}` : "—"}
                </td>
                <td className="px-3 py-2.5">
                  <div className="flex flex-wrap gap-1">
                    <StockProblems row={row} />
                  </div>
                </td>
                <td className="px-3 py-2.5 text-right">
                  <Link
                    href={href(row)}
                    prefetch={false}
                    title="Lịch sử kho"
                    aria-label={`Lịch sử kho của ${row.product_name} tại ${row.location_name}`}
                    className="inline-flex h-9 w-9 items-center justify-center rounded-lg text-text-secondary hover:bg-surface-subtle hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <History className="h-4 w-4" aria-hidden="true" />
                  </Link>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ul className="divide-y divide-border md:hidden">
        {rows.map((row) => (
          <li key={`${row.location_id}-${row.product_id}`}>
            <button
              type="button"
              onClick={() => onOpen(row)}
              className="w-full cursor-pointer py-3 text-left text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span className="block font-semibold text-on-surface">{row.product_name}</span>
              <span className="mt-0.5 flex items-baseline justify-between gap-2">
                <span className="text-xs text-text-secondary">{row.location_name}</span>
                <strong className="text-on-surface tabular-nums">
                  {formatNumberVi(row.sellable_quantity)} {row.unit ?? ""}
                </strong>
              </span>
              <span className="mt-1 flex flex-wrap gap-1 empty:hidden">
                <StockProblems row={row} />
              </span>
            </button>
          </li>
        ))}
      </ul>
    </>
  );
}
