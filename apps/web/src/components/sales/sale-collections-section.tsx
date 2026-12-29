"use client";

import { useRef, useState } from "react";
import { HandCoins, Undo2 } from "lucide-react";
import {
  formatDecimalVnd,
  getManualPaymentMethodLabel,
  getReceiptAmountProblem,
} from "@/components/sales/sales-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { collectSalePayment, reverseSaleCollection } from "@/lib/api/client";
import { formatDateTimeVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { createClientActionKey } from "@/lib/utils";
import type { ManualPaymentMethod, OperationalSaleOrderDetail, SaleCollectionView } from "@/types/sales";

const FIELD =
  "h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary";
const METHODS: ManualPaymentMethod[] = [
  "CASH_MANUAL",
  "BANK_TRANSFER_MANUAL",
  "CARD_POS_MANUAL",
  "EWALLET_MANUAL",
];

interface SaleCollectionsSectionProps {
  sale: OperationalSaleOrderDetail;
  canCollect: boolean;
  canReverse: boolean;
  onChanged: (sale: OperationalSaleOrderDetail, message: string) => void;
}

/** Money still owed on a confirmed sale and the receipts recorded for it. Remount (key) when the balance changes. */
export function SaleCollectionsSection({ sale, canCollect, canReverse, onChanged }: SaleCollectionsSectionProps) {
  const owes = sale.outstanding_amount !== "0";
  const [amount, setAmount] = useState(sale.outstanding_amount);
  const [method, setMethod] = useState<ManualPaymentMethod>("CASH_MANUAL");
  const [reference, setReference] = useState("");
  const [undoing, setUndoing] = useState<SaleCollectionView | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const keyRef = useRef<string | null>(null);

  if (sale.status !== "CONFIRMED" || (!owes && sale.collections.length === 0)) {
    return null;
  }

  const run = async (action: () => Promise<OperationalSaleOrderDetail>, message: (next: OperationalSaleOrderDetail) => string) => {
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const next = await action();
      onChanged(next, message(next));
    } catch (err) {
      setError(formatUserFacingError(err, "Chưa ghi được. Vui lòng thử lại."));
      setBusy(false);
    }
  };

  const collect = () => {
    const problem = getReceiptAmountProblem(amount, sale.outstanding_amount);
    if (problem) {
      setError(problem);
      return;
    }
    // One key per typed receipt: pressing again after a lost connection does not take the money twice.
    keyRef.current ??= createClientActionKey("collect");
    const key = keyRef.current;
    void run(
      () =>
        collectSalePayment(sale.sale_id, {
          amount: amount.trim(),
          payment_method: method,
          payment_ref: reference.trim() || null,
          idempotency_key: key,
        }),
      (next) =>
        next.outstanding_amount === "0"
          ? `Đã thu đủ tiền cho đơn ${next.sale_code}.`
          : `Đã ghi phiếu thu. Khách còn nợ ${formatDecimalVnd(next.outstanding_amount)}.`,
    );
  };

  const undo = (receipt: SaleCollectionView) => {
    if (reason.trim().length < 3) {
      setError("Vui lòng nhập lý do đảo phiếu thu (tối thiểu 3 ký tự).");
      return;
    }
    void run(
      () => reverseSaleCollection(sale.sale_id, receipt.collection_id, reason.trim()),
      (next) => `Đã đảo phiếu thu ${receipt.collection_code}. Khách còn nợ ${formatDecimalVnd(next.outstanding_amount)}.`,
    );
  };

  return (
    <section
      aria-labelledby="sale-collections-title"
      className="space-y-3 rounded-xl border border-border bg-surface p-4 text-xs"
      data-testid="sale-collections"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 id="sale-collections-title" className="flex items-center gap-1.5 text-sm font-semibold text-on-surface">
          <HandCoins className="h-4 w-4 text-primary" aria-hidden="true" />
          <span>{owes ? "Khách còn nợ" : "Phiếu thu"}</span>
        </h3>
        {owes ? (
          <strong className="text-base text-warning-text tabular-nums" data-testid="sale-outstanding">
            {formatDecimalVnd(sale.outstanding_amount)}
          </strong>
        ) : null}
      </div>
      <p className="text-text-secondary tabular-nums">
        Đã thu {formatDecimalVnd(sale.collected_amount)} trên đơn {formatDecimalVnd(sale.grand_total_amount)}. Giá trị hàng khách
        trả lại được trừ vào khoản nợ trước.
      </p>

      {owes && canCollect ? (
        <form
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            collect();
          }}
          className="grid grid-cols-1 items-end gap-2.5 sm:grid-cols-2"
        >
          <label className="block space-y-1 font-medium text-text-secondary">
            <span>Số tiền khách trả (₫)</span>
            <input
              type="number"
              inputMode="numeric"
              min={1}
              step={1000}
              value={amount}
              disabled={busy}
              onChange={(e) => {
                keyRef.current = null;
                setAmount(e.target.value);
                setError("");
              }}
              className={`${FIELD} tabular-nums`}
              data-testid="collect-amount"
            />
          </label>
          <label className="block space-y-1 font-medium text-text-secondary">
            <span>Cách trả</span>
            <select
              value={method}
              disabled={busy}
              onChange={(e) => {
                keyRef.current = null;
                setMethod(e.target.value as ManualPaymentMethod);
              }}
              className={FIELD}
              data-testid="collect-method"
            >
              {METHODS.map((m) => (
                <option key={m} value={m}>
                  {getManualPaymentMethodLabel(m)}
                </option>
              ))}
            </select>
          </label>
          <label className="block space-y-1 font-medium text-text-secondary">
            <span>Mã tham chiếu (tùy chọn)</span>
            <input
              type="text"
              maxLength={120}
              value={reference}
              disabled={busy}
              onChange={(e) => {
                keyRef.current = null;
                setReference(e.target.value);
              }}
              className={FIELD}
              data-testid="collect-ref"
            />
          </label>
          <Button type="submit" variant="primary" size="sm" className="h-9" disabled={busy} data-testid="collect-submit">
            <HandCoins className="h-4 w-4" aria-hidden="true" />
            <span>{busy ? "Đang ghi..." : "Ghi phiếu thu"}</span>
          </Button>
        </form>
      ) : null}

      {error ? (
        <p role="alert" className="rounded-lg border border-danger-border bg-danger-bg p-2.5 text-danger-text">
          {error}
        </p>
      ) : null}

      {sale.collections.length > 0 ? (
        <ul className="divide-y divide-border rounded-lg border border-border" data-testid="collection-list">
          {sale.collections.map((receipt) => (
            <li key={receipt.collection_id} className="space-y-2 p-3">
              <div className="flex flex-wrap items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="flex flex-wrap items-center gap-1.5">
                    <span className="font-mono font-semibold text-on-surface">{receipt.collection_code}</span>
                    {receipt.reverses_code ? <Badge variant="neutral">Đảo phiếu {receipt.reverses_code}</Badge> : null}
                    {receipt.is_reversed ? <Badge variant="neutral">Đã đảo</Badge> : null}
                  </p>
                  <p className="mt-0.5 text-text-secondary">
                    {getManualPaymentMethodLabel(receipt.payment_method)}
                    {receipt.payment_ref ? ` · ${receipt.payment_ref}` : ""}
                  </p>
                  <p className="text-text-muted tabular-nums">
                    {receipt.collected_by_display_name} · {formatDateTimeVi(receipt.created_at)}
                  </p>
                  {receipt.note ? <p className="mt-0.5 text-text-secondary">Lý do: {receipt.note}</p> : null}
                </div>
                <div className="flex items-center gap-2">
                  <strong
                    className={
                      receipt.is_reversed ? "text-text-muted line-through tabular-nums" : "text-on-surface tabular-nums"
                    }
                  >
                    {formatDecimalVnd(receipt.amount)}
                  </strong>
                  {canReverse && !receipt.reverses_code && !receipt.is_reversed ? (
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={busy}
                      aria-expanded={undoing?.collection_id === receipt.collection_id}
                      onClick={() => {
                        setUndoing((now) => (now?.collection_id === receipt.collection_id ? null : receipt));
                        setReason("");
                        setError("");
                      }}
                      data-testid="collection-undo"
                    >
                      <Undo2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Đảo phiếu</span>
                    </Button>
                  ) : null}
                </div>
              </div>
              {undoing?.collection_id === receipt.collection_id ? (
                <form
                  onSubmit={(event) => {
                    event.preventDefault();
                    undo(receipt);
                  }}
                  className="flex flex-wrap items-end gap-2"
                >
                  <label className="block min-w-0 flex-1 basis-48 space-y-1 font-medium text-text-secondary">
                    <span>Lý do đảo phiếu thu</span>
                    <input
                      type="text"
                      autoFocus
                      maxLength={200}
                      value={reason}
                      disabled={busy}
                      onChange={(e) => setReason(e.target.value)}
                      placeholder="VD: Ghi nhầm đơn của khách khác"
                      className={FIELD}
                      data-testid="collection-undo-reason"
                    />
                  </label>
                  <Button type="submit" variant="primary" size="sm" className="h-9" disabled={busy} data-testid="collection-undo-confirm">
                    <span>{busy ? "Đang ghi..." : "Xác nhận đảo"}</span>
                  </Button>
                </form>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
