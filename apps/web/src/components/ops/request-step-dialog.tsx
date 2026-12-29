"use client";

import { useId, useState } from "react";
import { Loader2 } from "lucide-react";
import { STEP_LABEL, type RequestStep } from "@/components/ops/request-card";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { FormError, FormField, INPUT, TEXTAREA } from "@/components/ui/form-field";
import { decideBranchRequest } from "@/lib/api/client";
import { updateBranchRequestExecution } from "@/lib/api/messaging-client";
import { formatUserFacingError } from "@/lib/plain-language";
import type { BranchOperationalRequestItem } from "@/types/branch-ops";

const DONE: Readonly<Record<RequestStep, string>> = {
  APPROVED: "Đã duyệt đề xuất.",
  REJECTED: "Đã từ chối đề xuất.",
  IN_PROGRESS: "Đã ghi nhận đang thực hiện.",
  COMPLETED: "Đã ghi nhận làm xong.",
  VERIFIED_OUTCOME: "Đã xác nhận kết quả.",
};

/** One step on one request, with the note that goes with it. */
export function RequestStepDialog({
  item,
  step,
  onClose,
  onDone,
}: {
  item: BranchOperationalRequestItem;
  step: RequestStep;
  onClose: () => void;
  onDone: (message: string) => void;
}) {
  const id = useId();
  const [note, setNote] = useState("");
  const [paper, setPaper] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const mustExplain = step === "REJECTED";
  const ready = !mustExplain || note.trim().length >= 3;

  const save = async () => {
    if (!ready || busy) return;
    setBusy(true);
    setError(null);
    try {
      if (step === "APPROVED" || step === "REJECTED") {
        await decideBranchRequest(item.request_id, { decision: step, decision_note: note.trim() || null });
      } else {
        await updateBranchRequestExecution(item.request_id, {
          execution_status: step,
          execution_note: note.trim() || null,
          execution_doc_ref: paper.trim() || null,
        });
      }
      onDone(DONE[step]);
    } catch (failure) {
      setError(formatUserFacingError(failure, "Chưa ghi được. Vui lòng thử lại."));
      setBusy(false);
    }
  };

  return (
    <Dialog
      title={STEP_LABEL[step]}
      subtitle={`${item.title} · ${item.location_name}`}
      onClose={onClose}
      testId="request-step-dialog"
      footer={
        <div className="flex justify-end gap-2">
          <Button variant="outline" className="h-10" onClick={onClose}>
            Hủy
          </Button>
          <Button className="h-10" disabled={!ready || busy} onClick={() => void save()} data-testid="request-step-save">
            {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" /> : null}
            {STEP_LABEL[step]}
          </Button>
        </div>
      }
    >
      <div className="space-y-4">
        {step === "APPROVED" ? (
          <p className="text-sm text-on-surface">
            {item.request_type === "LOCAL_PRICE_CHANGE"
              ? "Giá mới áp dụng riêng tại cơ sở này từ ngày đã chọn. Giá chung của chuỗi giữ nguyên."
              : "Cơ sở sẽ được phép làm. Tồn kho chỉ đổi khi có phiếu nhập hoặc phiếu chuyển thật."}
          </p>
        ) : null}
        <FormField
          label={mustExplain ? "Lý do từ chối" : "Ghi chú (nếu có)"}
          htmlFor={`${id}-note`}
          help={mustExplain ? "Từ 3 ký tự. Cơ sở sẽ đọc được." : undefined}
        >
          <textarea
            id={`${id}-note`}
            className={TEXTAREA}
            maxLength={500}
            value={note}
            onChange={(event) => setNote(event.target.value)}
            data-testid="request-step-note"
          />
        </FormField>
        {step === "COMPLETED" ? (
          <FormField label="Số phiếu nhập hoặc phiếu chuyển (nếu có)" htmlFor={`${id}-paper`}>
            <input
              id={`${id}-paper`}
              className={INPUT}
              maxLength={64}
              value={paper}
              onChange={(event) => setPaper(event.target.value)}
            />
          </FormField>
        ) : null}
        <FormError>{error}</FormError>
      </div>
    </Dialog>
  );
}
