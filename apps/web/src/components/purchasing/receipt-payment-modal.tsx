"use client";

import { useRef, useState } from "react";
import { Banknote, CreditCard, Loader2, Wallet, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useDialogA11y } from "@/lib/a11y/use-dialog-a11y";
import { ApiClientError, recordReceiptPayment } from "@/lib/api/client";
import { formatCurrencyVnd } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn, createClientActionKey } from "@/lib/utils";
import type {
  DisbursementPaymentMethod,
  GoodsReceiptItem,
  ReceiptPaymentResponse,
} from "@/types/purchasing";

interface ReceiptPaymentModalProps {
  receipt: GoodsReceiptItem;
  onClose: () => void;
  onPaid: (res: ReceiptPaymentResponse, messageVi: string) => Promise<void> | void;
}

export function ReceiptPaymentModal({
  receipt,
  onClose,
  onPaid,
}: ReceiptPaymentModalProps) {
  const dialogRef = useRef<HTMLDivElement | null>(null);
  useDialogA11y(true, onClose, dialogRef);
  const actionKeyRef = useRef<string>(createClientActionKey("spay"));

  const totalCost = Math.round(Number(receipt.total_actual_cost_amount || "0"));
  const alreadyPaid = Math.round(Number(receipt.paid_amount_vnd || "0"));
  const remaining = Math.max(0, Math.round(Number(receipt.remaining_payable_vnd || "0")));

  const [amountVnd, setAmountVnd] = useState(String(remaining));
  const [paymentMethod, setPaymentMethod] = useState<DisbursementPaymentMethod>("BANK_TRANSFER");
  const [referenceNote, setReferenceNote] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (submitting) return;
    const num = Math.round(Number(amountVnd || "0"));
    if (!Number.isFinite(num) || num <= 0) {
      setErrorMessage("Số tiền chi trả phải lớn hơn 0 ₫.");
      return;
    }
    if (num > remaining) {
      setErrorMessage(
        `Số tiền chi (${formatCurrencyVnd(num)}) vượt quá công nợ còn lại (${formatCurrencyVnd(remaining)}).`,
      );
      return;
    }

    setSubmitting(true);
    setErrorMessage(null);
    try {
      const res = await recordReceiptPayment(receipt.receipt_id, {
        amount_vnd: String(num),
        payment_method: paymentMethod,
        reference_note: referenceNote.trim() || null,
        idempotency_key: actionKeyRef.current,
      });
      await onPaid(
        res,
        `Đã lập phiếu chi ${res.disbursement.disbursement_code} (−${formatCurrencyVnd(num)}) thanh toán cho ${receipt.receipt_code}.`,
      );
      onClose();
    } catch (err) {
      actionKeyRef.current = createClientActionKey("spay");
      setErrorMessage(
        err instanceof ApiClientError
          ? formatUserFacingError(err.message)
          : "Không thể lập phiếu chi trả nợ lúc này.",
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-3 backdrop-blur-[2px] sm:p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="receipt-payment-modal-title"
      data-testid="receipt-payment-modal"
      onMouseDown={(e) => {
        if (e.target === e.currentTarget && !submitting) onClose();
      }}
    >
      <div
        ref={dialogRef}
        tabIndex={-1}
        className="w-full max-w-lg overflow-hidden rounded-2xl border border-border bg-surface shadow-2xl focus:outline-none"
      >
        <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div className="flex items-center gap-2.5">
            <span className="flex h-9 w-9 items-center justify-center rounded-lg bg-amber-50 text-amber-700">
              <Wallet className="h-5 w-5" aria-hidden="true" />
            </span>
            <div>
              <h2 id="receipt-payment-modal-title" className="text-base font-bold text-on-surface">
                Chi trả công nợ Nhà cung cấp
              </h2>
              <p className="text-xs text-text-secondary">
                Phiếu <span className="font-mono font-semibold">{receipt.receipt_code}</span> ·{" "}
                {receipt.supplier_name}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            aria-label="Đóng hộp thoại chi trả nợ"
            className="cursor-pointer rounded-lg p-1 text-text-muted hover:bg-neutral hover:text-on-surface"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4 px-5 py-4">
          <div className="grid grid-cols-3 gap-2 rounded-xl border border-border bg-surface-subtle/50 p-3 text-xs tabular-nums">
            <div>
              <span className="block text-text-secondary">Tổng tiền hàng</span>
              <span className="mt-0.5 block font-mono text-sm font-semibold text-on-surface">
                {formatCurrencyVnd(totalCost)}
              </span>
            </div>
            <div>
              <span className="block text-text-secondary">Đã thanh toán</span>
              <span className="mt-0.5 block font-mono text-sm font-semibold text-emerald-700">
                {formatCurrencyVnd(alreadyPaid)}
              </span>
            </div>
            <div className="text-right">
              <span className="block text-text-secondary">Còn nợ NCC</span>
              <span className="mt-0.5 block font-mono text-sm font-bold text-danger-text">
                {formatCurrencyVnd(remaining)}
              </span>
            </div>
          </div>

          <div>
            <div className="mb-1 flex items-center justify-between">
              <label
                htmlFor="rp-amount-input"
                className="text-xs font-semibold text-text-secondary"
              >
                Số tiền chi trả đợt này (VND) *
              </label>
              <div className="flex gap-1.5">
                <button
                  type="button"
                  onClick={() => setAmountVnd(String(remaining))}
                  className="cursor-pointer rounded bg-primary-soft px-2 py-0.5 text-[11px] font-semibold text-primary hover:bg-primary hover:text-white"
                >
                  Trả hết 100%
                </button>
                {remaining >= 2000 ? (
                  <button
                    type="button"
                    onClick={() => setAmountVnd(String(Math.round(remaining / 2)))}
                    className="cursor-pointer rounded border border-border bg-surface px-2 py-0.5 text-[11px] font-medium text-text-secondary hover:bg-neutral"
                  >
                    Trả 50%
                  </button>
                ) : null}
              </div>
            </div>
            <input
              id="rp-amount-input"
              data-testid="rp-amount-input"
              type="number"
              min={1}
              max={remaining}
              step={1}
              value={amountVnd}
              onChange={(e) => {
                setAmountVnd(e.target.value);
                setErrorMessage(null);
              }}
              disabled={submitting}
              className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 font-mono text-base font-bold text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            />
          </div>

          <div>
            <span className="mb-1 block text-xs font-semibold text-text-secondary">
              Hình thức chi tiền
            </span>
            <div className="grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={() => setPaymentMethod("BANK_TRANSFER")}
                className={cn(
                  "inline-flex h-10 cursor-pointer items-center justify-center gap-1.5 rounded-lg border text-xs font-semibold",
                  paymentMethod === "BANK_TRANSFER"
                    ? "border-primary bg-primary text-white"
                    : "border-border-strong bg-surface text-on-surface",
                )}
              >
                <CreditCard className="h-4 w-4" aria-hidden="true" />
                Chuyển khoản
              </button>
              <button
                type="button"
                onClick={() => setPaymentMethod("CASH")}
                className={cn(
                  "inline-flex h-10 cursor-pointer items-center justify-center gap-1.5 rounded-lg border text-xs font-semibold",
                  paymentMethod === "CASH"
                    ? "border-primary bg-primary text-white"
                    : "border-border-strong bg-surface text-on-surface",
                )}
              >
                <Banknote className="h-4 w-4" aria-hidden="true" />
                Tiền mặt
              </button>
            </div>
          </div>

          <div>
            <label
              htmlFor="rp-note-input"
              className="mb-1 block text-xs font-semibold text-text-secondary"
            >
              Ghi chú phiếu chi / Mã giao dịch ngân hàng
            </label>
            <input
              id="rp-note-input"
              type="text"
              value={referenceNote}
              onChange={(e) => setReferenceNote(e.target.value)}
              disabled={submitting}
              placeholder="VD: UNC chuyển khoản tất toán công nợ"
              className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface"
            />
          </div>

          {errorMessage ? (
            <p
              role="alert"
              className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs font-medium text-danger-text"
            >
              {errorMessage}
            </p>
          ) : null}

          <div className="flex justify-end gap-2 border-t border-border pt-3">
            <Button type="button" variant="outline" onClick={onClose} disabled={submitting}>
              Hủy
            </Button>
            <Button type="submit" variant="primary" data-testid="rp-submit-btn" disabled={submitting}>
              {submitting ? (
                <>
                  <Loader2 className="mr-1.5 h-4 w-4 animate-spin" aria-hidden="true" />
                  Đang ghi phiếu chi...
                </>
              ) : (
                "Xác nhận chi tiền"
              )}
            </Button>
          </div>
        </form>
      </div>
    </div>
  );
}
