"use client";

import { useState } from "react";
import { AlertTriangle, RefreshCw, Search, ShieldCheck } from "lucide-react";
import { PasswordInput } from "@/components/ui/password-input";
import { AdminApiError, adminFetch } from "./api";
import { formatDateTimeVi, formatVnd } from "./labels";
import {
  UNKNOWN_REFUND_TEXT,
  describeRefundStatus,
  getRefundActions,
  isRefundOutcomeUnclear,
  type RefundRow,
  type RefundTone,
} from "./refund-helpers";

const TONES: Record<RefundTone, string> = {
  success: "border-emerald-200 bg-emerald-50 text-emerald-800",
  warning: "border-amber-300 bg-amber-50 text-amber-900",
  danger: "border-red-200 bg-red-50 text-red-700",
  neutral: "border-[#CBD5E1] bg-[#F1F5F9] text-[#334155]",
};

const BUTTON =
  "inline-flex min-h-9 items-center gap-1.5 rounded-lg px-3 py-1.5 font-medium focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[#15803D] disabled:cursor-not-allowed disabled:opacity-50";
const PRIMARY = `${BUTTON} bg-[#15803D] text-white hover:bg-[#0B5329]`;
const SECONDARY = `${BUTTON} border border-[#CBD5E1] bg-white text-[#0E2419] hover:bg-[#F1F5F9]`;
const FIELD = "mt-1 w-full rounded-lg border border-[#CBD5E1] px-3 py-2 text-sm";

type DialogKind = "SEND" | "DROP" | "SETTLE";

const DIALOG_COPY: Record<DialogKind, { title: string; help: string; submit: string }> = {
  SEND: {
    title: "Gửi lệnh hoàn đã lưu",
    help: "Lệnh này đã được duyệt nhưng chưa rời hệ thống. Hệ thống gửi đúng mã yêu cầu đã lưu, không tạo lệnh mới.",
    submit: "Gửi lệnh hoàn",
  },
  DROP: {
    title: "Hủy lệnh hoàn chưa gửi",
    help: "Cổng thanh toán chưa nhận lệnh này. Sau khi hủy, số tiền được trả lại hạn mức hoàn của đơn.",
    submit: "Hủy lệnh hoàn",
  },
  SETTLE: {
    title: "Ghi nhận kết quả đối chiếu",
    help: "Chỉ ghi nhận sau khi đã xem giao dịch hoàn trên trang quản lý của VNPAY. Kết quả được lưu cùng tên người xác nhận.",
    submit: "Lưu kết quả",
  },
};

export function RefundsSection({
  refunds,
  canRefund,
  loading,
  onReload,
  onConfirmPayout,
}: {
  refunds: RefundRow[];
  canRefund: boolean;
  loading: boolean;
  onReload: () => Promise<void>;
  onConfirmPayout: (refund: RefundRow) => void;
}) {
  const [message, setMessage] = useState<{ tone: RefundTone; text: string } | null>(null);
  const [checkingId, setCheckingId] = useState<string | null>(null);
  const [dialog, setDialog] = useState<{ kind: DialogKind; refund: RefundRow } | null>(null);
  const waiting = refunds.filter((r) => r.needs_attention).length;

  async function check(refund: RefundRow) {
    setCheckingId(refund.refund_id);
    setMessage(null);
    try {
      const res = await adminFetch<{ status_note_vi: string | null }>(
        `/api/v1/commerce/admin/refunds/${encodeURIComponent(refund.refund_id)}/check`,
        { method: "POST", body: "{}" },
      );
      setMessage({ tone: "neutral", text: res.status_note_vi ?? "Đã tra cứu VNPAY." });
      await onReload();
    } catch (e) {
      setMessage({ tone: "danger", text: e instanceof Error ? e.message : "Không thể tra cứu VNPAY lúc này." });
    } finally {
      setCheckingId(null);
    }
  }

  return (
    <section className="rounded-2xl border border-[#E3EDE7] bg-white p-5" aria-labelledby="refunds-heading">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="refunds-heading" className="text-base font-semibold">
          Lệnh hoàn tiền
        </h2>
        <button type="button" disabled={loading} onClick={() => void onReload()} className={`${SECONDARY} text-xs`}>
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          Cập nhật trạng thái
        </button>
      </div>
      {waiting > 0 ? (
        <p
          data-testid="refunds-waiting"
          className="mt-3 flex items-start gap-2 rounded-xl border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          {waiting} lệnh hoàn cần người có quyền kiểm tra. Số tiền của các lệnh này vẫn được giữ, không tạo lệnh mới để
          thay thế.
        </p>
      ) : null}
      {message ? (
        <p role="status" className={`mt-3 rounded-xl border px-3 py-2 text-sm ${TONES[message.tone]}`}>
          {message.text}
        </p>
      ) : null}
      {refunds.length === 0 ? (
        <p className="mt-3 text-sm text-[#475569]">Chưa có lệnh hoàn tiền nào.</p>
      ) : (
        <ul className="mt-3 grid gap-3 text-xs xl:grid-cols-2">
          {refunds.map((refund) => (
            <RefundCard
              key={refund.refund_id}
              refund={refund}
              canRefund={canRefund}
              checking={checkingId === refund.refund_id}
              busy={checkingId !== null}
              onCheck={() => void check(refund)}
              onOpen={(kind) => {
                setMessage(null);
                setDialog({ kind, refund });
              }}
              onConfirmPayout={() => onConfirmPayout(refund)}
            />
          ))}
        </ul>
      )}
      {dialog ? (
        <RefundDialog
          kind={dialog.kind}
          refund={dialog.refund}
          onClose={() => setDialog(null)}
          onDone={async (result) => {
            setDialog(null);
            setMessage(result);
            await onReload();
          }}
        />
      ) : null}
    </section>
  );
}

function RefundCard({
  refund,
  canRefund,
  checking,
  busy,
  onCheck,
  onOpen,
  onConfirmPayout,
}: {
  refund: RefundRow;
  canRefund: boolean;
  checking: boolean;
  busy: boolean;
  onCheck: () => void;
  onOpen: (kind: DialogKind) => void;
  onConfirmPayout: () => void;
}) {
  const status = describeRefundStatus(refund);
  const actions = getRefundActions(refund).filter((a) => a === "CHECK" || canRefund);
  const isVnpay = refund.refund_channel === "VNPAY";
  const facts: [string, string][] = [
    ["Mã yêu cầu hoàn", refund.request_code],
    ["Kênh hoàn", isVnpay ? "Cổng VNPAY" : "Chuyển khoản thủ công"],
    ...(refund.payment_reference
      ? [
          [
            "Giao dịch gốc",
            refund.payment_transaction_no
              ? `${refund.payment_reference} (VNPAY ${refund.payment_transaction_no})`
              : refund.payment_reference,
          ] as [string, string],
        ]
      : []),
    ...(refund.approved_return_vnd !== null
      ? [["Được duyệt hoàn", formatVnd(refund.approved_return_vnd)] as [string, string]]
      : []),
    ["Đơn đã hoàn", formatVnd(refund.order_refunded_vnd)],
    ["Đang xử lý", formatVnd(refund.order_pending_vnd)],
    ["Còn có thể hoàn", formatVnd(refund.order_remaining_vnd)],
    ...(refund.approved_by ? [["Người duyệt", refund.approved_by] as [string, string]] : []),
    ["Cập nhật lúc", formatDateTimeVi(refund.updated_at)],
    ...(refund.payout_reference ? [["Chứng từ đối chiếu", refund.payout_reference] as [string, string]] : []),
  ];
  return (
    <li data-testid={`refund-${refund.refund_id}`} className="min-w-0 rounded-xl border border-[#E3EDE7] p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <p className="text-sm font-semibold text-[#0E2419]">{refund.order_code}</p>
          <p className="mt-0.5 text-[#475569]">{refund.reason_vi}</p>
        </div>
        <p className="text-sm font-semibold tabular-nums text-[#0E2419]">{formatVnd(refund.amount_vnd)}</p>
      </div>
      <p className={`mt-2 inline-block rounded-lg border px-2 py-1 font-medium ${TONES[status.tone]}`}>
        {status.label}
      </p>
      {refund.status_note_vi ? <p className="mt-1.5 text-[#475569]">{refund.status_note_vi}</p> : null}
      <dl className="mt-3 grid grid-cols-1 gap-x-4 gap-y-1.5 sm:grid-cols-2">
        {facts.map(([label, value]) => (
          <div key={label} className="flex min-w-0 flex-wrap justify-between gap-x-2 sm:block">
            <dt className="text-[#64748B]">{label}</dt>
            <dd className="min-w-0 break-words font-medium tabular-nums text-[#0E2419]">{value}</dd>
          </div>
        ))}
      </dl>
      {refund.history.length > 0 ? (
        <details className="mt-3">
          <summary className="cursor-pointer font-medium text-[#15803D] focus-visible:outline-2 focus-visible:outline-[#15803D]">
            Lịch sử xử lý
          </summary>
          <ol className="mt-1.5 space-y-1 border-l-2 border-[#E3EDE7] pl-3 text-[#475569]">
            {refund.history.map((h, i) => (
              <li key={i}>
                {h.summary_vi} <span className="text-[#64748B]">· {formatDateTimeVi(h.created_at)}</span>
              </li>
            ))}
          </ol>
        </details>
      ) : null}
      {canRefund && refund.is_sending ? (
        <p className="mt-3 text-[#475569]">Có thể ghi nhận kết quả đối chiếu sau khi gửi lệnh khoảng một phút.</p>
      ) : null}
      {actions.length > 0 || refund.return_request_id ? (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {actions.includes("SEND") ? (
            <button type="button" onClick={() => onOpen("SEND")} className={PRIMARY}>
              Gửi lệnh đã lưu
            </button>
          ) : null}
          {actions.includes("DROP") ? (
            <button type="button" onClick={() => onOpen("DROP")} className={SECONDARY}>
              Hủy lệnh chưa gửi
            </button>
          ) : null}
          {actions.includes("CHECK") ? (
            <button type="button" disabled={busy} onClick={onCheck} className={SECONDARY}>
              <Search className="h-3.5 w-3.5" aria-hidden="true" />
              {checking ? "Đang tra cứu…" : "Tra cứu giao dịch gốc"}
            </button>
          ) : null}
          {actions.includes("SETTLE") ? (
            <button type="button" onClick={() => onOpen("SETTLE")} className={PRIMARY}>
              Ghi nhận kết quả đối chiếu
            </button>
          ) : null}
          {actions.includes("CONFIRM_PAYOUT") ? (
            <button type="button" onClick={onConfirmPayout} className={PRIMARY}>
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
              Xác nhận đã chuyển hoàn
            </button>
          ) : null}
          {refund.return_request_id ? (
            <a href={`#return-${refund.return_request_id}`} className="font-medium text-[#15803D] hover:underline">
              Xem yêu cầu trả hàng
            </a>
          ) : null}
        </div>
      ) : null}
    </li>
  );
}

function RefundDialog({
  kind,
  refund,
  onClose,
  onDone,
}: {
  kind: DialogKind;
  refund: RefundRow;
  onClose: () => void;
  onDone: (result: { tone: RefundTone; text: string }) => Promise<void>;
}) {
  const copy = DIALOG_COPY[kind];
  const [outcome, setOutcome] = useState<"" | "REFUNDED" | "NOT_REFUNDED">("");
  const [evidence, setEvidence] = useState("");
  const [note, setNote] = useState("");
  const [password, setPassword] = useState("");
  const [mfa, setMfa] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  async function submit() {
    if (kind === "SETTLE" && (!outcome || evidence.trim().length < 4)) {
      setError("Vui lòng chọn kết quả và nhập mã giao dịch hoặc chứng từ đối chiếu.");
      return;
    }
    if (kind !== "SEND" && note.trim().length < 4) {
      setError("Vui lòng nhập ghi chú, ít nhất 4 ký tự.");
      return;
    }
    if (!password) {
      setError("Vui lòng nhập mật khẩu hiện tại của bạn.");
      return;
    }
    setSubmitting(true);
    setError(null);
    const auth = { current_password: password, mfa_code: mfa.trim() || null };
    try {
      const res = await adminFetch<Pick<RefundRow, "status" | "sent_at">>(
        `/api/v1/commerce/admin/refunds/${encodeURIComponent(refund.refund_id)}/${kind === "SEND" ? "send" : "reconcile"}`,
        {
          method: "POST",
          body: JSON.stringify(
            kind === "SEND"
              ? auth
              : {
                  outcome: kind === "DROP" ? "NOT_REFUNDED" : outcome,
                  evidence_reference: evidence.trim() || null,
                  note_vi: note.trim(),
                  ...auth,
                },
          ),
        },
      );
      const status = describeRefundStatus({
        status: res.status,
        is_sending: false,
        status_note_vi: null,
        sent_at: kind === "DROP" ? null : (refund.sent_at ?? "sent"),
      });
      await onDone({ tone: status.tone, text: `Đơn ${refund.order_code}: ${status.label}.` });
    } catch (e) {
      const httpStatus = e instanceof AdminApiError ? e.status : null;
      if (kind === "SEND" && isRefundOutcomeUnclear(httpStatus)) {
        await onDone({ tone: "warning", text: `Đơn ${refund.order_code}: ${UNKNOWN_REFUND_TEXT}.` });
        return;
      }
      setError(e instanceof Error ? e.message : "Không thể thực hiện thao tác. Vui lòng thử lại.");
      setSubmitting(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="refund-dialog-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4"
      onKeyDown={(e) => {
        if (e.key === "Escape" && !submitting) onClose();
      }}
    >
      <form
        className="max-h-full w-full max-w-md overflow-y-auto rounded-2xl bg-white p-6 shadow-xl"
        onSubmit={(e) => {
          e.preventDefault();
          if (!submitting) void submit();
        }}
      >
        <h3 id="refund-dialog-title" className="flex items-center gap-2 text-base font-semibold">
          <ShieldCheck className="h-5 w-5 shrink-0 text-[#15803D]" aria-hidden="true" />
          {copy.title}
        </h3>
        <p className="mt-1 text-sm text-[#0E2419]">
          Đơn {refund.order_code} · <strong className="tabular-nums">{formatVnd(refund.amount_vnd)}</strong>
        </p>
        <p className="mt-1 text-xs text-[#475569]">{copy.help}</p>
        <div className="mt-4 space-y-3 text-xs font-medium">
          {kind === "SETTLE" ? (
            <>
              <fieldset className="space-y-2">
                <legend>Kết quả trên trang quản lý VNPAY</legend>
                {(
                  [
                    ["REFUNDED", "Đã hoàn tiền cho khách"],
                    ["NOT_REFUNDED", "Chưa hoàn, VNPAY không thực hiện lệnh này"],
                  ] as const
                ).map(([value, label], i) => (
                  <label key={value} className="flex items-center gap-2 rounded-lg border border-[#CBD5E1] px-3 py-2 text-sm font-normal">
                    <input
                      type="radio"
                      name="refund-outcome"
                      autoFocus={i === 0}
                      checked={outcome === value}
                      onChange={() => setOutcome(value)}
                    />
                    {label}
                  </label>
                ))}
              </fieldset>
              <label className="block">
                Mã giao dịch hoặc chứng từ đối chiếu
                <input value={evidence} maxLength={120} onChange={(e) => setEvidence(e.target.value)} className={`${FIELD} font-mono`} />
              </label>
            </>
          ) : null}
          {kind !== "SEND" ? (
            <label className="block">
              Ghi chú
              <textarea rows={2} value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} className={FIELD} />
            </label>
          ) : null}
          <label className="block">
            Mật khẩu hiện tại của bạn
            <PasswordInput
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              wrapperClassName="mt-1"
              className="w-full rounded-lg border border-[#CBD5E1] px-3 py-2 text-sm"
            />
          </label>
          <label className="block">
            Mã xác thực 2 lớp (nếu có)
            <input
              value={mfa}
              inputMode="numeric"
              autoComplete="one-time-code"
              onChange={(e) => setMfa(e.target.value)}
              placeholder="6 chữ số"
              className={FIELD}
            />
          </label>
        </div>
        {error ? (
          <p role="alert" className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-700">
            {error}
          </p>
        ) : null}
        <div className="mt-5 flex flex-wrap justify-end gap-2 text-sm">
          <button type="button" disabled={submitting} onClick={onClose} className={SECONDARY}>
            Đóng
          </button>
          <button type="submit" disabled={submitting} className={PRIMARY}>
            {submitting ? "Đang xử lý…" : copy.submit}
          </button>
        </div>
      </form>
    </div>
  );
}
