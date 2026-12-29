"use client";

import { useId, useState } from "react";
import { Plus, Trash2 } from "lucide-react";
import { getReceiptLotErrors, type ReceiptLotDraft } from "@/components/purchasing/purchasing-helpers";
import { Button } from "@/components/ui/button";
import { fetchInventoryLots } from "@/lib/api/client";
import { formatNumberVi } from "@/lib/formatters/retail";
import type { InventoryLotExpiryDateType, InventoryLotRecord } from "@/types/inventory";
import type { PurchaseOrderLineItem } from "@/types/purchasing";

interface ReceiptLotsEditorProps {
  line: PurchaseOrderLineItem;
  locationId: string;
  accepted: number;
  lots: ReceiptLotDraft[];
  onChange: (lots: ReceiptLotDraft[]) => void;
}

const FIELD =
  "w-full rounded border bg-surface px-2.5 py-1.5 text-sm text-on-surface tabular-nums";

export function ReceiptLotsEditor({
  line,
  locationId,
  accepted,
  lots,
  onChange,
}: ReceiptLotsEditorProps) {
  const listId = useId();
  const [known, setKnown] = useState<InventoryLotRecord[]>([]);
  const errors = getReceiptLotErrors({
    accepted,
    lots,
    expiryRequired: Boolean(line.expiry_required),
  });
  const total = lots.reduce((sum, lot) => sum + (Number(lot.quantity) || 0), 0);

  const addLot = () => {
    if (lots.length === 0) {
      // Suggestions only: without them staff can still type the code printed on the goods.
      fetchInventoryLots({ locationId, productId: line.external_product_id, includeDepleted: true, pageSize: 50 })
        .then((res) => setKnown(res.items))
        .catch(() => setKnown([]));
    }
    onChange([
      ...lots,
      {
        lot_code: "",
        quantity: String(Math.max(0, accepted - total)),
        manufactured_date: "",
        expiry_date: "",
        expiry_date_type: "EXPIRY",
      },
    ]);
  };

  const patch = (index: number, values: Partial<ReceiptLotDraft>) =>
    onChange(lots.map((lot, i) => (i === index ? { ...lot, ...values } : lot)));

  const setCode = (index: number, code: string) => {
    const match = known.find((lot) => lot.lot_code.toLowerCase() === code.trim().toLowerCase());
    patch(index, {
      lot_code: code,
      ...(match
        ? {
            manufactured_date: match.manufactured_date ?? "",
            expiry_date: match.expiry_date ?? "",
            expiry_date_type:
              match.expiry_date_type === "NONE" ? ("EXPIRY" as const) : match.expiry_date_type,
          }
        : {}),
    });
  };

  return (
    <div className="space-y-2 border-t border-border pt-2">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="text-[11px] font-medium text-text-secondary">
          Lô và hạn dùng{line.expiry_required ? " (bắt buộc)" : ""}
          <span className="ml-1 font-normal text-text-muted tabular-nums">
            · đã ghi {formatNumberVi(total)}/{formatNumberVi(accepted)} {line.base_stock_unit}
          </span>
        </p>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={addLot}
          data-testid={`grn-add-lot-${line.external_product_id}`}
        >
          <Plus className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Thêm lô</span>
        </Button>
      </div>

      <datalist id={listId}>
        {known.map((lot) => (
          <option key={lot.public_id} value={lot.lot_code} />
        ))}
      </datalist>

      {lots.map((lot, index) => {
        const error = errors.lots[index];
        return (
          <div
            key={index}
            className="grid grid-cols-2 gap-2 rounded-lg border border-border bg-surface-subtle/50 p-2.5 sm:grid-cols-12"
          >
            <label className="col-span-2 space-y-0.5 sm:col-span-4">
              <span className="text-[11px] text-text-muted">Mã lô trên bao bì</span>
              <input
                type="text"
                list={listId}
                maxLength={64}
                value={lot.lot_code}
                onChange={(e) => setCode(index, e.target.value)}
                aria-invalid={Boolean(error?.lot_code)}
                className={`${FIELD} ${error?.lot_code ? "border-danger-border" : "border-border"}`}
                data-testid={`grn-lot-code-${line.external_product_id}-${index}`}
              />
              {error?.lot_code ? (
                <span className="block text-[11px] text-danger-text">{error.lot_code}</span>
              ) : null}
            </label>
            <label className="space-y-0.5 sm:col-span-2">
              <span className="text-[11px] text-text-muted">Số lượng</span>
              <input
                type="number"
                inputMode="numeric"
                min={1}
                max={accepted}
                value={lot.quantity}
                onChange={(e) => patch(index, { quantity: e.target.value })}
                aria-invalid={Boolean(error?.quantity)}
                className={`${FIELD} ${error?.quantity ? "border-danger-border" : "border-border"}`}
                data-testid={`grn-lot-qty-${line.external_product_id}-${index}`}
              />
              {error?.quantity ? (
                <span className="block text-[11px] text-danger-text">{error.quantity}</span>
              ) : null}
            </label>
            <label className="space-y-0.5 sm:col-span-3">
              <span className="text-[11px] text-text-muted">Ngày sản xuất</span>
              <input
                type="date"
                value={lot.manufactured_date}
                onChange={(e) => patch(index, { manufactured_date: e.target.value })}
                className={`${FIELD} border-border`}
              />
            </label>
            <label className="space-y-0.5 sm:col-span-3">
              <select
                aria-label="Loại hạn dùng"
                value={lot.expiry_date_type}
                onChange={(e) =>
                  patch(index, {
                    expiry_date_type: e.target.value as Exclude<InventoryLotExpiryDateType, "NONE">,
                  })
                }
                className="w-full bg-transparent text-[11px] text-text-muted"
              >
                <option value="EXPIRY">Hạn sử dụng</option>
                <option value="BEST_BEFORE">Dùng tốt nhất trước</option>
              </select>
              <input
                type="date"
                aria-label="Ngày hết hạn"
                value={lot.expiry_date}
                onChange={(e) => patch(index, { expiry_date: e.target.value })}
                aria-invalid={Boolean(error?.expiry_date)}
                className={`${FIELD} ${error?.expiry_date ? "border-danger-border" : "border-border"}`}
                data-testid={`grn-lot-expiry-${line.external_product_id}-${index}`}
              />
              {error?.expiry_date ? (
                <span className="block text-[11px] text-danger-text">{error.expiry_date}</span>
              ) : null}
            </label>
            <div className="col-span-2 flex justify-end sm:col-span-12">
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => onChange(lots.filter((_, i) => i !== index))}
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Bỏ lô này</span>
              </Button>
            </div>
          </div>
        );
      })}

      {errors.line ? (
        <p role="status" className="text-[11px] font-medium text-danger-text">
          {errors.line}
        </p>
      ) : accepted > total ? (
        <p className="text-[11px] text-text-muted">
          {formatNumberVi(accepted - total)} {line.base_stock_unit} sẽ nhập kho ở mục “Chưa rõ lô”.
        </p>
      ) : null}
    </div>
  );
}
