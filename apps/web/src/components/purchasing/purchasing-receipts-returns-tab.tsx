"use client";

import { History, RotateCcw, Truck } from "lucide-react";
import {
  getCostSnapshotEventLabelVi,
  getPaymentSettlementLabelVi,
} from "@/components/purchasing/purchasing-helpers";
import { Badge } from "@/components/ui/badge";
import {
  formatCostVnd,
  formatCurrency,
  formatDateTimeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import type {
  GoodsReceiptItem,
  PurchaseCostSnapshotItem,
  VendorReturnItem,
} from "@/types/purchasing";

interface PurchasingReceiptsReturnsTabProps {
  mode: "receipts" | "costs";
  receipts: GoodsReceiptItem[];
  vendorReturns: VendorReturnItem[];
  costSnapshots: PurchaseCostSnapshotItem[];
  onOpenOrder: (poId: string) => void;
}

export function PurchasingReceiptsReturnsTab({
  mode,
  receipts,
  vendorReturns,
  costSnapshots,
  onOpenOrder,
}: PurchasingReceiptsReturnsTabProps) {
  if (mode === "costs") {
    if (costSnapshots.length === 0) {
      return (
        <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border px-6 py-12 text-center">
          <History className="h-9 w-9 text-text-muted" aria-hidden="true" />
          <p className="mt-3 text-sm font-semibold text-on-surface">
            Chưa có bản ghi giá nhập kho xác thực
          </p>
          <p className="mt-1 text-xs text-text-secondary">
            Giá vốn nhập kho chỉ được ghi nhận khi có phiếu nhận hàng thực tế
            từ nhà cung cấp, tách biệt hoàn toàn với giá danh mục sản phẩm.
          </p>
        </div>
      );
    }

    return (
      <div className="space-y-3" data-testid="purchasing-cost-snapshots-list">
        <div className="hidden overflow-x-auto md:block">
          <table className="min-w-full divide-y divide-border text-left text-sm">
            <thead className="bg-surface-subtle text-xs font-semibold text-text-secondary">
              <tr>
                <th className="px-3 py-3">Chứng từ</th>
                <th className="px-3 py-3">Địa điểm &amp; mặt hàng</th>
                <th className="px-3 py-3 text-right">Biến động SL</th>
                <th className="px-3 py-3 text-right">Đơn giá lô</th>
                <th className="px-3 py-3 text-right">Giá bình quân sau phát sinh</th>
                <th className="px-3 py-3">Thời điểm</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {costSnapshots.map((snap) => {
                const evMeta = getCostSnapshotEventLabelVi(snap.event_type);
                return (
                  <tr
                    key={snap.snapshot_id}
                    onClick={() => onOpenOrder(snap.purchase_order_id)}
                    className="cursor-pointer transition-colors hover:bg-neutral/70"
                  >
                    <td className="px-3 py-3">
                      <div className="flex flex-wrap items-center gap-1.5">
                        <span className="font-mono font-semibold text-primary">
                          {snap.source_doc_code}
                        </span>
                        <Badge variant={evMeta.variant}>{evMeta.label}</Badge>
                      </div>
                      <p className="text-xs text-text-muted">
                        Đơn mua {snap.po_code} · {snap.supplier_name}
                      </p>
                    </td>
                    <td className="px-3 py-3">
                      <p className="font-medium text-on-surface">
                        {snap.product_name} ({snap.product_code || snap.external_product_id})
                      </p>
                      <p className="text-xs text-text-muted">
                        {snap.location_name}
                      </p>
                    </td>
                    <td className="px-3 py-3 text-right font-mono font-semibold tabular-nums">
                      {snap.quantity_delta_base >= 0 ? "+" : ""}
                      {formatNumberVi(snap.quantity_delta_base)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono tabular-nums whitespace-nowrap">
                      {formatCostVnd(snap.unit_cost_base)}
                    </td>
                    <td className="px-3 py-3 text-right font-mono font-semibold text-on-surface tabular-nums whitespace-nowrap">
                      {snap.weighted_avg_verified_cost_after
                        ? formatCurrency(
                            Number(snap.weighted_avg_verified_cost_after),
                            "VND",
                          )
                        : snap.unit_cost_base === null
                          ? "—"
                          : "Đã xuất hết lô có giá"}
                    </td>
                    <td className="px-3 py-3 text-xs text-text-muted tabular-nums">
                      {formatDateTimeVi(snap.occurred_at)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>

        <div className="space-y-2.5 md:hidden">
          {costSnapshots.map((snap) => {
            const evMeta = getCostSnapshotEventLabelVi(snap.event_type);
            return (
              <button
                key={snap.snapshot_id}
                type="button"
                onClick={() => onOpenOrder(snap.purchase_order_id)}
                className="w-full rounded-xl border border-border bg-surface p-3.5 text-left"
              >
                <div className="flex items-start justify-between gap-2">
                  <span className="font-mono text-xs font-semibold text-primary">
                    {snap.source_doc_code} · {snap.po_code}
                  </span>
                  <Badge variant={evMeta.variant}>{evMeta.label}</Badge>
                </div>
                <p className="mt-1 font-medium text-on-surface">
                  {snap.product_name} ({snap.product_code || snap.external_product_id})
                </p>
                <p className="text-xs text-text-muted">
                  {snap.location_name} · Đơn giá{" "}
                  {formatCostVnd(snap.unit_cost_base)}
                </p>
              </button>
            );
          })}
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <section aria-label="Danh sách phiếu nhận hàng">
        <div className="mb-2 flex items-center gap-2">
          <Truck className="h-4 w-4 text-primary" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-on-surface">
            Phiếu nhận hàng đã ghi sổ ({formatNumberVi(receipts.length)})
          </h2>
        </div>

        {receipts.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border p-8 text-center text-xs text-text-muted">
            Chưa có phiếu nhận hàng nào được ghi sổ. Mở một đơn mua đã duyệt để
            lập phiếu nhận hàng thực tế.
          </div>
        ) : (
          <div className="space-y-2.5" data-testid="purchasing-receipts-list">
            {receipts.map((rec) => (
              <div
                key={rec.receipt_id}
                className="rounded-xl border border-border bg-surface p-4 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => onOpenOrder(rec.purchase_order_id)}
                      className="font-mono font-semibold text-primary hover:underline"
                    >
                      {rec.receipt_code} · {rec.po_code}
                    </button>
                    <Badge variant="success">
                      +{formatNumberVi(rec.total_accepted_base_qty)} nhập kho
                    </Badge>
                    {rec.total_damaged_base_qty > 0 ? (
                      <Badge variant="warning">
                        Hư hỏng: {formatNumberVi(rec.total_damaged_base_qty)}
                      </Badge>
                    ) : null}
                    {rec.total_shortage_base_qty > 0 ? (
                      <Badge variant="warning">
                        Thiếu giao: {formatNumberVi(rec.total_shortage_base_qty)}
                      </Badge>
                    ) : null}
                    <Badge variant="neutral">
                      {getPaymentSettlementLabelVi(
                        rec.payment_settlement_status,
                      )}
                    </Badge>
                  </div>
                  <span className="font-mono text-sm font-bold text-on-surface tabular-nums whitespace-nowrap">
                    {formatCostVnd(rec.total_actual_cost_amount)}
                  </span>
                </div>
                <p className="mt-1.5 text-text-secondary">
                  {rec.supplier_name} → {rec.destination_location_name} · Người
                  nhận: {rec.received_by_display_name} ·{" "}
                  {formatDateTimeVi(rec.received_at)}
                </p>
              </div>
            ))}
          </div>
        )}
      </section>

      <section aria-label="Danh sách phiếu xuất trả nhà cung cấp">
        <div className="mb-2 flex items-center gap-2">
          <RotateCcw className="h-4 w-4 text-warning-text" aria-hidden="true" />
          <h2 className="text-sm font-semibold text-on-surface">
            Phiếu xuất trả nhà cung cấp ({formatNumberVi(vendorReturns.length)})
          </h2>
        </div>

        {vendorReturns.length === 0 ? (
          <div className="rounded-xl border border-dashed border-border p-8 text-center text-xs text-text-muted">
            Chưa có chứng từ xuất trả hàng lại nhà cung cấp.
          </div>
        ) : (
          <div className="space-y-2.5" data-testid="purchasing-returns-list">
            {vendorReturns.map((ret) => (
              <div
                key={ret.return_id}
                className="rounded-xl border border-border bg-surface p-4 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      onClick={() => onOpenOrder(ret.purchase_order_id)}
                      className="font-mono font-semibold text-primary hover:underline"
                    >
                      {ret.return_code} · từ {ret.receipt_code}
                    </button>
                    <Badge variant="warning">
                      -{formatNumberVi(ret.total_returned_base_qty)} xuất trả
                    </Badge>
                    <Badge variant="neutral">
                      {getPaymentSettlementLabelVi(
                        ret.payment_settlement_status,
                      )}
                    </Badge>
                  </div>
                  <span className="font-mono font-semibold text-on-surface tabular-nums">
                    Nhà cung cấp hoàn:{" "}
                    {formatCostVnd(ret.total_reversed_cost_amount)}
                  </span>
                </div>
                {ret.total_reversed_cost_amount !== null ? (
                  <p className="mt-1.5 text-text-secondary tabular-nums">
                    {ret.total_inventory_value_amount === null
                      ? "Chưa ghi nhận giá trị hàng rời kho"
                      : `Giá trị hàng rời kho: ${formatCostVnd(ret.total_inventory_value_amount)} · Chênh lệch giá: ${formatCostVnd(ret.total_cost_difference_amount)}`}
                  </p>
                ) : null}
                <p className="mt-1.5 text-text-secondary">
                  {ret.supplier_name} · {ret.location_name} · Lý do: {ret.reason}
                </p>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
