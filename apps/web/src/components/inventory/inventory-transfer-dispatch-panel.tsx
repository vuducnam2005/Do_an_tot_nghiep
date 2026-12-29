"use client";

import { useEffect, useRef, useState } from "react";
import { AlertTriangle, Send } from "lucide-react";
import { LotName } from "@/components/inventory/lot-parts";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { dispatchStockTransfer, fetchTransferLotOptions } from "@/lib/api/client";
import { formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { createClientActionKey } from "@/lib/utils";
import type {
  LotLabel,
  StockTransferItem,
  TransferLotOptionsLine,
} from "@/types/inventory";

interface InventoryTransferDispatchPanelProps {
  transfer: StockTransferItem;
  onClose: () => void;
  onDispatched: (updated: StockTransferItem) => Promise<void>;
}

interface Choice {
  lot: LotLabel | null;
  available: number;
}

const NO_LOT = "none";

function choicesOf(line: TransferLotOptionsLine): Choice[] {
  return [
    ...line.lots.map((lot) => ({ lot, available: lot.available_qty })),
    ...(line.unlotted_available_qty > 0
      ? [{ lot: null, available: line.unlotted_available_qty }]
      : []),
  ];
}

function suggested(lines: TransferLotOptionsLine[]): Record<string, string> {
  const values: Record<string, string> = {};
  for (const line of lines) {
    for (const lot of line.lots) {
      values[`${line.product_id}|${lot.lot_id}`] = String(lot.suggested_qty);
    }
    values[`${line.product_id}|${NO_LOT}`] = String(line.unlotted_suggested_qty);
  }
  return values;
}

export function InventoryTransferDispatchPanel({
  transfer,
  onClose,
  onDispatched,
}: InventoryTransferDispatchPanelProps) {
  const [lines, setLines] = useState<TransferLotOptionsLine[] | null>(null);
  const [quantities, setQuantities] = useState<Record<string, string>>({});
  const [errorText, setErrorText] = useState("");
  const [busy, setBusy] = useState(false);
  // One key per opened form: pressing twice, or again after a lost reply, never ships the goods twice.
  const actionKey = useRef("");

  useEffect(() => {
    const controller = new AbortController();
    fetchTransferLotOptions(transfer.transfer_id, controller.signal)
      .then((options) => {
        setLines(options.lines);
        setQuantities(suggested(options.lines));
      })
      .catch((error) => {
        if (!controller.signal.aborted) {
          setErrorText(formatUserFacingError(error, "Không thể tải danh sách lô của kho xuất."));
        }
      });
    return () => controller.abort();
  }, [transfer.transfer_id]);

  const quantityOf = (line: TransferLotOptionsLine, choice: Choice) =>
    Number(quantities[`${line.product_id}|${choice.lot?.lot_id ?? NO_LOT}`] || "0");

  const lineError = (line: TransferLotOptionsLine): string => {
    const choices = choicesOf(line);
    if (line.sellable_qty < line.requested_qty) {
      return `Kho xuất chỉ còn ${formatNumberVi(line.sellable_qty)} đơn vị bán được, phiếu cần ${formatNumberVi(line.requested_qty)}.`;
    }
    const values = choices.map((choice) => quantityOf(line, choice));
    if (values.some((value) => !Number.isInteger(value) || value < 0)) {
      return "Số lượng phải là số nguyên không âm.";
    }
    if (choices.some((choice, i) => values[i] > choice.available)) {
      return "Có lô vượt quá số lượng còn lại.";
    }
    const total = values.reduce((sum, value) => sum + value, 0);
    return total === line.requested_qty
      ? ""
      : `Đã chọn ${formatNumberVi(total)}/${formatNumberVi(line.requested_qty)} đơn vị.`;
  };

  const blocked = !lines || lines.some((line) => lineError(line) !== "");

  const handleConfirm = async () => {
    if (!lines || blocked) return;
    setBusy(true);
    setErrorText("");
    actionKey.current ||= createClientActionKey("ui_disp");
    try {
      const updated = await dispatchStockTransfer(transfer.transfer_id, {
        idempotency_key: actionKey.current,
        lot_allocations: lines.flatMap((line) =>
          choicesOf(line)
            .filter((choice) => quantityOf(line, choice) > 0)
            .map((choice) => ({
              product_id: line.product_id,
              lot_id: choice.lot?.lot_id ?? null,
              quantity: quantityOf(line, choice),
            })),
        ),
      });
      await onDispatched(updated);
    } catch (error) {
      setErrorText(formatUserFacingError(error, "Không thể xuất kho phiếu chuyển này."));
      setBusy(false);
    }
  };

  return (
    <Card className="border-primary/40 bg-primary-soft/20" data-testid="dispatch-transfer-card">
      <CardHeader className="pb-3">
        <CardTitle className="flex flex-wrap items-center justify-between gap-2 text-sm">
          <span>
            Chọn lô xuất cho {transfer.transfer_code} ({transfer.source_location_name} →{" "}
            {transfer.destination_location_name})
          </span>
          <Button type="button" size="sm" variant="ghost" onClick={onClose}>
            Đóng
          </Button>
        </CardTitle>
        <p className="text-xs text-text-secondary">
          Lô hết hạn sớm nhất được chọn trước. Lô hết hạn hoặc đang cách ly không được chuyển.
        </p>
      </CardHeader>
      <CardContent className="space-y-3">
        {errorText ? (
          <p
            role="alert"
            className="flex items-start gap-2 rounded-lg border border-danger-border bg-danger-bg/60 px-3 py-2 text-xs text-danger-text"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{errorText}</span>
          </p>
        ) : null}
        {!lines && !errorText ? <Skeleton className="h-28 rounded-lg" /> : null}
        {lines?.map((line) => {
          const problem = lineError(line);
          const choices = choicesOf(line);
          return (
            <fieldset
              key={line.product_id}
              className="space-y-2 rounded-lg border border-border bg-surface p-3"
            >
              <legend className="sr-only">{line.product_name}</legend>
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="text-sm font-semibold text-on-surface">{line.product_name}</p>
                <p className="text-xs text-text-secondary tabular-nums">
                  Cần chuyển {formatNumberVi(line.requested_qty)}
                </p>
              </div>
              {choices.length === 0 ? (
                <p className="text-xs text-text-muted">Kho xuất không còn hàng chuyển được.</p>
              ) : (
                <ul className="divide-y divide-border">
                  {choices.map((choice) => {
                    const key = `${line.product_id}|${choice.lot?.lot_id ?? NO_LOT}`;
                    return (
                      <li
                        key={key}
                        className="flex flex-wrap items-center justify-between gap-2 py-2 text-xs"
                      >
                        <div className="min-w-0 space-y-0.5">
                          <LotName lot={choice.lot} />
                          <p className="text-text-muted tabular-nums">
                            Còn {formatNumberVi(choice.available)}
                          </p>
                        </div>
                        <label className="flex items-center gap-2">
                          <span className="text-text-secondary">Số lượng chuyển</span>
                          <input
                            type="number"
                            inputMode="numeric"
                            min={0}
                            max={choice.available}
                            value={quantities[key] ?? "0"}
                            onChange={(e) =>
                              setQuantities((prev) => ({ ...prev, [key]: e.target.value }))
                            }
                            aria-invalid={problem !== ""}
                            className="w-24 rounded border border-border bg-surface px-2.5 py-1.5 text-right text-sm text-on-surface tabular-nums"
                            data-testid={`dispatch-lot-qty-${choice.lot?.lot_code ?? NO_LOT}`}
                          />
                        </label>
                      </li>
                    );
                  })}
                </ul>
              )}
              {problem ? (
                <p role="status" className="text-xs font-medium text-danger-text">
                  {problem}
                </p>
              ) : null}
            </fieldset>
          );
        })}
        <div className="flex justify-end">
          <Button
            type="button"
            size="sm"
            disabled={busy || blocked}
            onClick={() => void handleConfirm()}
            data-testid="confirm-dispatch-btn"
          >
            <Send className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{busy ? "Đang xuất kho..." : "Xác nhận xuất kho"}</span>
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}
