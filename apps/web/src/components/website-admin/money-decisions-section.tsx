"use client";

import { useEffect, useId, useRef, useState } from "react";
import { Scale } from "lucide-react";
import { adminFetch } from "./api";
import { formatDateTimeVi, formatVnd } from "./labels";
import { DECISION_BUTTON, describeDecision, describeMoneyGap, type MoneyDecision, type MoneyDecisionRow } from "./money-helpers";

interface Props {
  rows: MoneyDecisionRow[];
  canRefund: boolean;
  onDone: (message: string) => Promise<void>;
  onRefund: (row: MoneyDecisionRow) => void;
}

const BUTTON =
  "min-h-9 rounded-lg px-3 py-1.5 text-xs font-medium focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] disabled:opacity-50";
const STYLE: Record<MoneyDecision, string> = {
  CONFIRM_ORDER: "bg-[#15803D] text-white hover:bg-[#0B5329]",
  WAIT_FOR_REST: "border border-[#CBD5E1] bg-white text-[#0E2419] hover:bg-[#F1F5F9]",
  CANCEL_ORDER: "border border-red-200 bg-white text-red-700 hover:bg-red-50",
};

export function MoneyDecisionsSection({ rows, canRefund, onDone, onRefund }: Props) {
  const [target, setTarget] = useState<{ row: MoneyDecisionRow; decision: MoneyDecision } | null>(null);
  return (
    <section
      id="tien-can-quyet-dinh"
      aria-labelledby="tien-can-quyet-dinh-title"
      data-testid="money-decisions"
      className="scroll-mt-24 rounded-2xl border border-[#E3EDE7] bg-white p-5"
    >
      <h2 id="tien-can-quyet-dinh-title" className="flex items-center gap-2 text-base font-semibold">
        <Scale className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
        Tiền cần quyết định ({rows.length})
      </h2>
      <p className="mt-1 text-xs text-[#475569]">Đơn khách chuyển thiếu, chuyển thừa hoặc chuyển muộn. Mỗi đơn ở đây cần một quyết định của cửa hàng.</p>
      {rows.length === 0 ? (
        <p className="mt-3 text-sm text-[#475569]">Không có đơn nào lệch tiền.</p>
      ) : (
        <ul className="mt-3 space-y-3">
          {rows.map((row) => (
            <li key={row.order_id} data-testid={`money-${row.order_code}`} className="space-y-3 rounded-xl border border-[#E3EDE7] p-4 text-xs">
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <p className="text-sm font-semibold text-[#0E2419]">{row.order_code}</p>
                <p className="text-[#475569]">
                  {row.location_name} · {row.lifecycle_label_vi}
                </p>
              </div>
              <dl className="grid grid-cols-3 gap-2 tabular-nums">
                <Amount label="Cần thu" value={row.total_payable_vnd} />
                <Amount label="Đã nhận" value={row.paid_amount_vnd} />
                <Amount label="Đã hoàn" value={row.refunded_amount_vnd} />
              </dl>
              <p className="text-sm font-medium text-[#92400E]">{describeMoneyGap(row)}</p>
              {row.hold_until || row.customer_reported_at ? (
                <p className="text-[#475569]">
                  {row.hold_until ? `Giữ hàng đến ${formatDateTimeVi(row.hold_until)}.` : ""}
                  {row.customer_reported_at ? ` Khách báo đã chuyển thêm lúc ${formatDateTimeVi(row.customer_reported_at)}, cần kiểm tra sao kê.` : ""}
                </p>
              ) : null}
              {row.decisions.length > 0 || row.refund_due_vnd > 0 ? (
                <div className="flex flex-wrap items-center gap-2">
                  {row.decisions.map((decision) => (
                    <button key={decision} type="button" onClick={() => setTarget({ row, decision })} className={`${BUTTON} ${STYLE[decision]}`}>
                      {DECISION_BUTTON[decision]}
                    </button>
                  ))}
                  {row.refund_due_vnd > 0 ? (
                    canRefund ? (
                      <button type="button" onClick={() => onRefund(row)} className={`${BUTTON} bg-[#0E2419] text-white hover:bg-[#1F3D2D]`}>
                        Hoàn {formatVnd(row.refund_due_vnd)}
                      </button>
                    ) : (
                      <span className="text-[#475569]">Chờ người có quyền duyệt hoàn tiền.</span>
                    )
                  ) : null}
                </div>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {target ? <DecisionDialog {...target} onClose={() => setTarget(null)} onDone={onDone} /> : null}
    </section>
  );
}

function Amount({ label, value }: { label: string; value: number }) {
  return (
    <div className="rounded-lg bg-[#F7FAF8] px-2.5 py-2">
      <dt className="text-[11px] text-[#475569]">{label}</dt>
      <dd className="font-semibold text-[#0E2419]">{formatVnd(value)}</dd>
    </div>
  );
}

function DecisionDialog({
  row,
  decision,
  onClose,
  onDone,
}: {
  row: MoneyDecisionRow;
  decision: MoneyDecision;
  onClose: () => void;
  onDone: Props["onDone"];
}) {
  const id = useId();
  const dialog = useRef<HTMLDialogElement>(null);
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);

  useEffect(() => {
    const element = dialog.current;
    element?.showModal();
    return () => element?.close();
  }, []);

  async function send() {
    setBusy(true);
    setProblem(null);
    try {
      const res = await adminFetch<{ summary_vi: string }>(
        `/api/v1/commerce/admin/orders/${encodeURIComponent(row.order_id)}/money-decision`,
        { method: "POST", body: JSON.stringify({ action: decision, note_vi: note.trim() }) },
      );
      onClose();
      await onDone(`Đơn ${row.order_code}: ${res.summary_vi}`);
    } catch (e) {
      setProblem(e instanceof Error ? e.message : "Không thể ghi nhận quyết định. Vui lòng thử lại.");
      setBusy(false);
    }
  }

  return (
    <dialog
      ref={dialog}
      aria-labelledby={`${id}-title`}
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) onClose();
      }}
      className="m-auto w-[min(28rem,calc(100vw-2rem))] rounded-2xl bg-white p-6 shadow-xl backdrop:bg-black/40"
    >
      <h3 id={`${id}-title`} className="text-base font-semibold text-[#0E2419]">
        {DECISION_BUTTON[decision]}: {row.order_code}
      </h3>
      <p className="mt-2 text-sm text-[#334155]">{describeDecision(row, decision)}</p>
      <label htmlFor={`${id}-note`} className="mt-4 block text-xs font-medium text-[#0E2419]">
        Lý do
      </label>
      <input
        id={`${id}-note`}
        value={note}
        maxLength={255}
        onChange={(e) => setNote(e.target.value)}
        placeholder="Ví dụ: đã gọi xác nhận với khách"
        className="mt-1 w-full rounded-lg border border-[#CBD5E1] px-3 py-2 text-sm"
      />
      {problem ? (
        <p role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
          {problem}
        </p>
      ) : null}
      <div className="mt-5 flex justify-end gap-2">
        <button type="button" disabled={busy} onClick={onClose} className="rounded-lg border border-[#CBD5E1] px-4 py-2 text-sm font-medium disabled:opacity-50">
          Đóng
        </button>
        <button
          type="button"
          disabled={busy || note.trim().length < 4}
          onClick={() => void send()}
          className={`rounded-lg px-4 py-2 text-sm font-medium text-white disabled:opacity-50 ${decision === "CANCEL_ORDER" ? "bg-red-700 hover:bg-red-800" : "bg-[#15803D] hover:bg-[#0B5329]"}`}
        >
          {busy ? "Đang ghi nhận…" : DECISION_BUTTON[decision]}
        </button>
      </div>
    </dialog>
  );
}
