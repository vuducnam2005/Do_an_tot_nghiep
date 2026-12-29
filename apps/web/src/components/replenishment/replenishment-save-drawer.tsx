"use client";

import { useState } from "react";
import { Button } from "@/components/ui/button";
import { FILTER_CONTROL } from "@/components/ui/segmented";
import { SideDrawer } from "@/components/ui/side-drawer";
import { formatNumberVi } from "@/lib/formatters/retail";

/** Name the plan, then keep it as a draft or send it for approval. */
export function ReplenishmentSaveDrawer({
  open,
  lineCount,
  busy,
  error,
  onClose,
  onSave,
}: {
  open: boolean;
  lineCount: number;
  busy: boolean;
  error: string | null;
  onClose: () => void;
  onSave: (input: { title: string; notes: string; submit: boolean }) => void;
}) {
  const [title, setTitle] = useState("");
  const [notes, setNotes] = useState("");
  const save = (submit: boolean) => onSave({ title, notes, submit });
  return (
    <SideDrawer
      open={open}
      title="Lưu kế hoạch"
      subtitle={`${formatNumberVi(lineCount)} mặt hàng cần bù`}
      onClose={onClose}
      footer={
        <div className="flex w-full gap-2">
          <Button
            variant="outline"
            className="h-11 flex-1"
            data-testid="rep-save-draft-plan-btn"
            disabled={busy}
            onClick={() => save(false)}
          >
            Lưu nháp
          </Button>
          <Button
            className="h-11 flex-1"
            data-testid="rep-save-and-submit-plan-btn"
            disabled={busy}
            onClick={() => save(true)}
          >
            {busy ? "Đang lưu…" : "Gửi duyệt"}
          </Button>
        </div>
      }
    >
      <div className="space-y-4">
        <label className="block space-y-1 text-sm font-medium text-on-surface">
          Tên kế hoạch
          <input
            type="text"
            data-testid="rep-new-plan-title-input"
            value={title}
            maxLength={150}
            onChange={(event) => setTitle(event.target.value)}
            placeholder="Để trống sẽ tự đặt tên"
            className={`${FILTER_CONTROL} w-full placeholder:text-text-muted`}
          />
        </label>
        <label className="block space-y-1 text-sm font-medium text-on-surface">
          Ghi chú
          <textarea
            value={notes}
            rows={3}
            maxLength={1000}
            onChange={(event) => setNotes(event.target.value)}
            className="w-full rounded-lg border border-border-strong bg-surface px-3 py-2 text-sm font-normal text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          />
        </label>
        <p className="text-xs text-text-secondary">
          Chưa có phiếu mua hay phiếu chuyển nào được tạo cho tới khi kế hoạch được duyệt.
        </p>
        {error ? (
          <p role="alert" className="text-sm text-danger-text">
            {error}
          </p>
        ) : null}
      </div>
    </SideDrawer>
  );
}
