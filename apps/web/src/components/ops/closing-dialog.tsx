"use client";

import { useId, useState } from "react";
import { Loader2 } from "lucide-react";
import { ClosingFigures, Difference } from "@/components/ops/closing-figures";
import { fromDigits, groupDigits, toMoney } from "@/components/ops/ops-words";
import { LoadError } from "@/components/shared/load-state";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { FormError, FormField, INPUT, TEXTAREA } from "@/components/ui/form-field";
import { Skeleton } from "@/components/ui/skeleton";
import { previewBranchClosing, upsertBranchClosing } from "@/lib/api/client";
import { formatDateVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRequest } from "@/lib/use-request";
import type { BranchDailyClosingItem } from "@/types/branch-ops";

/** The store counts its money for one day and sends it to head office. */
export function ClosingDialog({
  store,
  day,
  existing,
  onClose,
  onSaved,
}: {
  store: { location_id: string; location_name: string };
  day: string;
  /** A draft, or a closing that head office sent back. */
  existing: BranchDailyClosingItem | null;
  onClose: () => void;
  onSaved: (message: string) => void;
}) {
  const id = useId();
  const system = useRequest(
    `${store.location_id}|${day}`,
    (signal) => previewBranchClosing({ location_id: store.location_id, closing_date: day }, signal),
    "Chưa tính được số bán của ngày này.",
  );
  const [cash, setCash] = useState(existing ? groupDigits(String(Math.round(toMoney(existing.declared_cash_vnd)))) : "");
  const [transfer, setTransfer] = useState(
    existing ? groupDigits(String(Math.round(toMoney(existing.declared_transfer_vnd)))) : "",
  );
  const [reason, setReason] = useState(existing?.variance_note ?? "");
  const [notes, setNotes] = useState(existing?.operational_notes ?? "");
  const [busy, setBusy] = useState<"draft" | "send" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const cashValue = fromDigits(cash);
  const transferValue = fromDigits(transfer);
  const counted = cashValue !== null && transferValue !== null;
  const difference =
    system.data && counted
      ? cashValue + transferValue - Math.round(toMoney(system.data.expected_receipts_vnd))
      : null;
  const needsReason = difference !== null && difference !== 0;

  const save = async (send: boolean) => {
    if (!counted || busy) return;
    if (send && needsReason && reason.trim().length < 3) {
      setError("Hãy ghi lý do chênh lệch trước khi gửi.");
      return;
    }
    setBusy(send ? "send" : "draft");
    setError(null);
    try {
      await upsertBranchClosing({
        location_id: store.location_id,
        closing_date: day,
        declared_cash_vnd: cashValue,
        declared_transfer_vnd: transferValue,
        variance_note: reason.trim() || null,
        operational_notes: notes.trim() || null,
        submit_now: send,
      });
      onSaved(
        send
          ? `Đã gửi chốt sổ ngày ${formatDateVi(day)} của ${store.location_name}.`
          : `Đã lưu nháp chốt sổ ngày ${formatDateVi(day)}.`,
      );
    } catch (failure) {
      setError(formatUserFacingError(failure, "Chưa lưu được chốt sổ. Vui lòng thử lại."));
      setBusy(null);
    }
  };

  const spinner = <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />;
  return (
    <Dialog
      title={`Chốt sổ ngày ${formatDateVi(day)}`}
      subtitle={store.location_name}
      onClose={onClose}
      testId="closing-dialog"
      footer={
        <div className="flex justify-end gap-2">
          <Button
            variant="outline"
            className="h-10"
            disabled={!counted || busy !== null}
            onClick={() => void save(false)}
            data-testid="closing-draft"
          >
            {busy === "draft" ? spinner : null}
            Lưu nháp
          </Button>
          <Button
            className="h-10"
            disabled={!counted || !system.data || busy !== null}
            onClick={() => void save(true)}
            data-testid="closing-send"
          >
            {busy === "send" ? spinner : null}
            Gửi chốt sổ
          </Button>
        </div>
      }
    >
      <div className="space-y-4">
        {existing?.status === "DISCREPANCY_FLAGGED" && existing.review_note ? (
          <p className="tone-red rounded-lg bg-[var(--tone-soft)] px-3 py-2.5 text-sm text-[var(--tone-text)]">
            <strong>Tổng công ty yêu cầu giải trình:</strong> {existing.review_note}
          </p>
        ) : null}
        {system.data ? (
          <ClosingFigures figures={system.data} />
        ) : system.error ? (
          <LoadError message={system.error} onRetry={system.reload} />
        ) : (
          <Skeleton className="h-40 rounded-lg" />
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <FormField label="Tiền mặt đếm được (₫)" htmlFor={`${id}-cash`}>
            <input
              id={`${id}-cash`}
              inputMode="numeric"
              autoComplete="off"
              className={`${INPUT} text-right text-base font-semibold tabular-nums`}
              value={cash}
              onChange={(event) => setCash(groupDigits(event.target.value).slice(0, 19))}
              data-testid="closing-cash"
            />
          </FormField>
          <FormField label="Chuyển khoản, thẻ (₫)" htmlFor={`${id}-transfer`}>
            <input
              id={`${id}-transfer`}
              inputMode="numeric"
              autoComplete="off"
              className={`${INPUT} text-right text-base font-semibold tabular-nums`}
              value={transfer}
              onChange={(event) => setTransfer(groupDigits(event.target.value).slice(0, 19))}
              data-testid="closing-transfer"
            />
          </FormField>
        </div>
        {difference === null ? (
          <p className="text-[13px] text-text-secondary">
            Nhập cả hai số, kể cả khi bằng 0. Không tính tiền đầu ca, thu chi lẻ và tiền đã nộp quỹ.
          </p>
        ) : (
          <Difference amount={difference} />
        )}
        {needsReason || reason ? (
          <FormField label="Lý do chênh lệch" htmlFor={`${id}-reason`}>
            <textarea
              id={`${id}-reason`}
              className={TEXTAREA}
              maxLength={500}
              value={reason}
              onChange={(event) => {
                setReason(event.target.value);
                setError(null);
              }}
              data-testid="closing-reason"
            />
          </FormField>
        ) : null}
        <FormField label="Ghi chú trong ngày (nếu có)" htmlFor={`${id}-notes`}>
          <textarea
            id={`${id}-notes`}
            className={TEXTAREA}
            maxLength={2000}
            value={notes}
            onChange={(event) => setNotes(event.target.value)}
          />
        </FormField>
        <FormError>{error}</FormError>
      </div>
    </Dialog>
  );
}
