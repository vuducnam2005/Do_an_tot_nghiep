"use client";

import { useId, useState } from "react";
import { Loader2, MessageCircle, Pencil } from "lucide-react";
import { ClosingFigures, Difference } from "@/components/ops/closing-figures";
import { CLOSING_STATE, toMoney } from "@/components/ops/ops-words";
import { useWorkThread } from "@/components/ops/use-work-thread";
import { ToneBadge } from "@/components/shared/tone-badge";
import { Button } from "@/components/ui/button";
import { FormError, FormField, TEXTAREA } from "@/components/ui/form-field";
import { SideDrawer } from "@/components/ui/side-drawer";
import { reviewBranchClosing } from "@/lib/api/client";
import { formatCurrencyVnd, formatDateVi, formatMomentVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { BranchDailyClosingItem } from "@/types/branch-ops";

const EVENT: Readonly<Record<string, string>> = {
  DRAFT_SAVED: "Lưu nháp",
  SUBMITTED: "Gửi chốt sổ",
  RESUBMITTED_EXPLANATION: "Gửi lại kèm giải trình",
  VERIFIED: "Xác nhận khớp",
  DISCREPANCY_FLAGGED: "Yêu cầu giải trình",
};

/** One closing in full. Head office confirms it here, or sends it back with a reason. */
export function ClosingDrawer({
  closing,
  canReview,
  canEdit,
  canMessage,
  onClose,
  onEdit,
  onReviewed,
}: {
  closing: BranchDailyClosingItem;
  canReview: boolean;
  canEdit: boolean;
  canMessage: boolean;
  onClose: () => void;
  onEdit: () => void;
  onReviewed: (message: string) => void;
}) {
  const id = useId();
  const thread = useWorkThread("DAILY_CLOSING");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState<"VERIFIED" | "DISCREPANCY_FLAGGED" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const state = CLOSING_STATE[closing.status];
  const day = formatDateVi(closing.closing_date);
  const reviewing = canReview && closing.status === "SUBMITTED";

  const review = async (decision: "VERIFIED" | "DISCREPANCY_FLAGGED") => {
    if (busy) return;
    if (decision === "DISCREPANCY_FLAGGED" && note.trim().length < 3) {
      setError("Hãy ghi rõ cơ sở cần giải trình điều gì.");
      return;
    }
    setBusy(decision);
    setError(null);
    try {
      await reviewBranchClosing(closing.closing_id, { decision, review_note: note.trim() || null });
      onReviewed(
        decision === "VERIFIED"
          ? `Đã xác nhận khớp sổ ngày ${day} của ${closing.location_name}.`
          : `Đã yêu cầu ${closing.location_name} giải trình ngày ${day}.`,
      );
    } catch (failure) {
      setError(formatUserFacingError(failure, "Chưa ghi được kết quả đối soát. Vui lòng thử lại."));
      setBusy(null);
    }
  };

  return (
    <SideDrawer
      open
      title={`${closing.location_name}, ngày ${day}`}
      subtitle={
        closing.submitted_at
          ? `${closing.submitted_by_display_name ?? "Cơ sở"} gửi lúc ${formatMomentVi(closing.submitted_at)}`
          : "Chưa gửi"
      }
      onClose={onClose}
      testId="closing-drawer"
      footer={
        <div className="flex flex-wrap justify-end gap-2">
          {canMessage ? (
            <Button
              variant="outline"
              className="mr-auto h-10"
              disabled={thread.opening !== null}
              onClick={() => void thread.open(closing.closing_id, `Chốt sổ ${closing.location_name} (${day})`)}
            >
              <MessageCircle className="h-4 w-4" aria-hidden="true" />
              Trao đổi
            </Button>
          ) : null}
          {canEdit && closing.status !== "VERIFIED" ? (
            <Button variant={reviewing ? "outline" : "primary"} className="h-10" onClick={onEdit}>
              <Pencil className="h-4 w-4" aria-hidden="true" />
              {closing.status === "DISCREPANCY_FLAGGED" ? "Sửa và gửi lại" : "Sửa phiếu"}
            </Button>
          ) : null}
          {reviewing
            ? (["DISCREPANCY_FLAGGED", "VERIFIED"] as const).map((decision) => (
                <Button
                  key={decision}
                  className="h-10"
                  variant={decision === "VERIFIED" ? "primary" : "outline"}
                  disabled={busy !== null}
                  onClick={() => void review(decision)}
                  data-testid={`closing-${decision === "VERIFIED" ? "verify" : "flag"}`}
                >
                  {busy === decision ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
                  {decision === "VERIFIED" ? "Xác nhận khớp" : "Yêu cầu giải trình"}
                </Button>
              ))
            : null}
        </div>
      }
    >
      <div className="space-y-5">
        <ToneBadge tone={state.tone}>{state.label}</ToneBadge>
        <ClosingFigures figures={closing} />
        <div className="space-y-3">
          <h3 className="text-sm font-semibold text-on-surface">Cơ sở kê khai</h3>
          <dl className="grid grid-cols-2 gap-3">
            {(
              [
                ["Tiền mặt", closing.declared_cash_vnd],
                ["Chuyển khoản, thẻ", closing.declared_transfer_vnd],
              ] as const
            ).map(([label, amount]) => (
              <div key={label} className="rounded-lg border border-border px-4 py-2.5">
                <dt className="text-[13px] text-text-secondary">{label}</dt>
                <dd className="text-base font-bold text-on-surface tabular-nums">
                  {formatCurrencyVnd(toMoney(amount))}
                </dd>
              </div>
            ))}
          </dl>
          <Difference amount={Math.round(toMoney(closing.variance_vnd))} />
          {(
            [
              ["Lý do chênh lệch", closing.variance_note],
              ["Ghi chú trong ngày", closing.operational_notes],
              ["Ý kiến đối soát", closing.review_note],
            ] as const
          ).map(([label, text]) =>
            text ? (
              <p key={label} className="text-sm break-words text-on-surface">
                <strong>{label}:</strong> {text}
              </p>
            ) : null,
          )}
        </div>
        {reviewing ? (
          <FormField
            label="Ý kiến đối soát"
            htmlFor={`${id}-note`}
            help="Bắt buộc khi yêu cầu cơ sở giải trình."
          >
            <textarea
              id={`${id}-note`}
              className={TEXTAREA}
              maxLength={500}
              value={note}
              onChange={(event) => {
                setNote(event.target.value);
                setError(null);
              }}
              data-testid="closing-review-note"
            />
          </FormField>
        ) : null}
        <FormError>{error ?? thread.problem}</FormError>
        {closing.events && closing.events.length > 0 ? (
          <div>
            <h3 className="mb-2 text-sm font-semibold text-on-surface">Các lần thay đổi</h3>
            <ol className="divide-y divide-border">
              {closing.events.map((event) => (
                <li key={event.event_id} className="py-2 text-[13px] text-text-secondary">
                  <span className="font-medium text-on-surface">{EVENT[event.event_type] ?? "Cập nhật"}</span>
                  {` · ${event.actor_display_name ?? "Hệ thống"} · ${formatMomentVi(event.created_at)}`}
                </li>
              ))}
            </ol>
          </div>
        ) : null}
      </div>
    </SideDrawer>
  );
}
