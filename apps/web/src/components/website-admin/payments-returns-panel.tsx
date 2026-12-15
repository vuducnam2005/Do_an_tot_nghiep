"use client";

import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, CheckCircle2, QrCode, RefreshCw, Search, ShieldCheck } from "lucide-react";
import { adminFetch, type AdminOverviewData } from "./api";
import {
  BANK_TRANSFER_STATUS_VI,
  REFUND_STATUS_VI,
  RETURN_STATUS_VI,
  formatDateTimeVi,
  formatVnd,
  labelOrFallback,
} from "./labels";

interface BankTransferRow {
  request_id: string;
  order_id: string;
  order_code: string;
  location_name: string;
  order_status: string;
  payment_status: string;
  bank_short_name: string;
  bank_name: string;
  account_number: string;
  account_name: string;
  expected_amount_vnd: number;
  received_amount_vnd: number | null;
  transfer_reference: string;
  status: string;
  status_label_vi: string;
  bank_transaction_ref: string | null;
  bank_statement_note: string | null;
  customer_reported_at: string | null;
  customer_report_note: string | null;
  verified_at: string | null;
  reservation_expires_at: string | null;
  created_at: string;
}

interface BankTransferListResponse {
  items: BankTransferRow[];
  total: number;
  counts: Record<string, number>;
}

interface PaymentRow {
  attempt_id: string;
  order_id: string;
  order_code: string;
  environment_mode: string;
  vnp_txn_ref: string;
  vnp_transaction_no: string | null;
  amount_vnd: number;
  status: string;
  vnp_response_code: string | null;
  vnp_transaction_status: string | null;
  bank_code: string | null;
  confirmed_at: string | null;
  created_at: string;
}

interface ExceptionRow {
  exception_id: string;
  order_id: string;
  order_code: string;
  exception_type: string;
  amount_vnd: number;
  status: string;
  summary_vi: string;
  resolution_note: string | null;
  created_at: string;
}

interface ReturnRow {
  return_request_id: string;
  order_id: string;
  order_code: string;
  request_type: string;
  status: string;
  reason_vi: string;
  staff_note: string | null;
  lines: {
    return_line_id: number;
    order_item_id: number;
    quantity: number;
    qc_disposition: string;
    line_refund_estimate_vnd: number;
  }[];
  created_at: string;
}

interface RefundRow {
  refund_id: string;
  order_id: string;
  order_code: string;
  refund_type: string;
  refund_channel?: string;
  amount_vnd: number;
  status: string;
  reason_vi: string;
  payout_reference?: string | null;
  completed_at?: string | null;
  created_at: string;
}

type BankFilter =
  | "AWAITING_TRANSFER"
  | "CUSTOMER_REPORTED"
  | "VERIFIED_PAID"
  | "RECONCILIATION_REQUIRED";

const BANK_FILTERS: { key: BankFilter; label: string }[] = [
  { key: "AWAITING_TRANSFER", label: "Đơn chờ chuyển khoản" },
  { key: "CUSTOMER_REPORTED", label: "Khách đã báo chuyển" },
  { key: "VERIFIED_PAID", label: "Đã xác nhận nhận tiền" },
  { key: "RECONCILIATION_REQUIRED", label: "Giao dịch cần đối soát" },
];

export function PaymentsReturnsPanel({ overview }: { overview: AdminOverviewData }) {
  const canReconcile = overview.capabilities.can_reconcile;
  const canFulfill = overview.capabilities.can_fulfill_orders;
  const canRefund = overview.capabilities.can_approve_refund;

  const [bankFilter, setBankFilter] = useState<BankFilter>("CUSTOMER_REPORTED");
  const [bankTransfers, setBankTransfers] = useState<BankTransferRow[]>([]);
  const [bankCounts, setBankCounts] = useState<Record<string, number>>({});
  const [payments, setPayments] = useState<PaymentRow[]>([]);
  const [exceptions, setExceptions] = useState<ExceptionRow[]>([]);
  const [returns, setReturns] = useState<ReturnRow[]>([]);
  const [refunds, setRefunds] = useState<RefundRow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Verify bank transfer modal
  const [verifyTarget, setVerifyTarget] = useState<BankTransferRow | null>(null);
  const [verifyAction, setVerifyAction] = useState<"CONFIRM_RECEIVED" | "MARK_RECONCILIATION" | "REJECT">(
    "CONFIRM_RECEIVED",
  );
  const [bankTxRef, setBankTxRef] = useState("");
  const [receivedAmt, setReceivedAmt] = useState("");
  const [stmtNote, setStmtNote] = useState("");

  // Step-up refund modal
  const [refundTarget, setRefundTarget] = useState<{
    orderId: string;
    orderCode: string;
    returnRequestId?: string;
    defaultAmount?: number;
    envMode?: string;
  } | null>(null);
  const [rfAmount, setRfAmount] = useState("");
  const [rfReason, setRfReason] = useState("");
  const [rfPassword, setRfPassword] = useState("");
  const [rfMfa, setRfMfa] = useState("");

  // Confirm manual refund payout modal
  const [payoutTarget, setPayoutTarget] = useState<RefundRow | null>(null);
  const [payoutRef, setPayoutRef] = useState("");
  const [payoutNote, setPayoutNote] = useState("");
  const [payoutPassword, setPayoutPassword] = useState("");
  const [payoutMfa, setPayoutMfa] = useState("");

  const [submitting, setSubmitting] = useState(false);

  const loadAll = useCallback(
    async (filterOverride?: BankFilter) => {
      const targetFilter = filterOverride ?? bankFilter;
      setLoading(true);
      setError(null);
      try {
        const [retRows, btrRes, payRows, excRows, rfRows] = await Promise.all([
          adminFetch<ReturnRow[]>("/api/v1/commerce/admin/returns"),
          canReconcile
            ? adminFetch<BankTransferListResponse>(
                `/api/v1/commerce/admin/bank-transfers?filter_group=${encodeURIComponent(targetFilter)}`,
              )
            : Promise.resolve({ items: [], total: 0, counts: {} }),
          canReconcile
            ? adminFetch<PaymentRow[]>("/api/v1/commerce/admin/payments")
            : Promise.resolve([]),
          canReconcile
            ? adminFetch<ExceptionRow[]>("/api/v1/commerce/admin/reconciliation-exceptions")
            : Promise.resolve([]),
          canReconcile
            ? adminFetch<RefundRow[]>("/api/v1/commerce/admin/refunds")
            : Promise.resolve([]),
        ]);
        setReturns(retRows);
        setBankTransfers(btrRes.items);
        setBankCounts(btrRes.counts ?? {});
        setPayments(payRows);
        setExceptions(excRows);
        setRefunds(rfRows);
      } catch (e) {
        setError(e instanceof Error ? e.message : "Không thể tải dữ liệu thanh toán và hoàn trả.");
      } finally {
        setLoading(false);
      }
    },
    [bankFilter, canReconcile],
  );

  useEffect(() => {
    let active = true;
    Promise.all([
      adminFetch<ReturnRow[]>("/api/v1/commerce/admin/returns"),
      canReconcile
        ? adminFetch<BankTransferListResponse>(
            `/api/v1/commerce/admin/bank-transfers?filter_group=${encodeURIComponent(bankFilter)}`,
          )
        : Promise.resolve({ items: [], total: 0, counts: {} }),
      canReconcile
        ? adminFetch<PaymentRow[]>("/api/v1/commerce/admin/payments")
        : Promise.resolve([]),
      canReconcile
        ? adminFetch<ExceptionRow[]>("/api/v1/commerce/admin/reconciliation-exceptions")
        : Promise.resolve([]),
      canReconcile
        ? adminFetch<RefundRow[]>("/api/v1/commerce/admin/refunds")
        : Promise.resolve([]),
    ])
      .then(([retRows, btrRes, payRows, excRows, rfRows]) => {
        if (!active) return;
        setReturns(retRows);
        setBankTransfers(btrRes.items);
        setBankCounts(btrRes.counts ?? {});
        setPayments(payRows);
        setExceptions(excRows);
        setRefunds(rfRows);
        setError(null);
      })
      .catch((e) => {
        if (!active) return;
        setError(e instanceof Error ? e.message : "Không thể tải dữ liệu thanh toán và hoàn trả.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [bankFilter, canReconcile]);

  async function submitBankTransferVerify() {
    if (!verifyTarget) return;
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await adminFetch<{ summary_vi: string }>(
        `/api/v1/commerce/admin/bank-transfers/${encodeURIComponent(verifyTarget.request_id)}/verify`,
        {
          method: "POST",
          body: JSON.stringify({
            action: verifyAction,
            bank_transaction_ref: bankTxRef.trim() || null,
            received_amount_vnd: receivedAmt.trim() ? Math.round(Number(receivedAmt)) : null,
            bank_statement_note: stmtNote.trim() || null,
          }),
        },
      );
      setNotice(res.summary_vi);
      setVerifyTarget(null);
      setBankTxRef("");
      setReceivedAmt("");
      setStmtNote("");
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể xác minh giao dịch chuyển khoản.");
    } finally {
      setSubmitting(false);
    }
  }

  async function runQueryDr(att: PaymentRow) {
    setError(null);
    setNotice(null);
    const mode = att.environment_mode === "LIVE_PRODUCTION" ? "live" : "sandbox";
    try {
      const res = await adminFetch<{
        api_response_code: string;
        transaction_status: string;
        payment_confirmed: boolean;
      }>(`/api/v1/commerce/admin/payments/${encodeURIComponent(att.attempt_id)}/querydr?env_mode=${mode}`, {
        method: "POST",
      });
      setNotice(
        res.payment_confirmed
          ? `Truy vấn giao dịch ${att.vnp_txn_ref}: đã xác nhận thanh toán.`
          : `Truy vấn giao dịch ${att.vnp_txn_ref}: mã phản hồi ${res.api_response_code}, trạng thái ${res.transaction_status}.`,
      );
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể truy vấn VNPAY lúc này.");
    }
  }

  async function resolveException(ex: ExceptionRow) {
    const note = window.prompt("Nhập ghi chú kết quả đối soát:");
    if (!note || note.trim().length < 4) return;
    setError(null);
    try {
      await adminFetch(
        `/api/v1/commerce/admin/reconciliation-exceptions/${encodeURIComponent(ex.exception_id)}/resolve`,
        { method: "POST", body: JSON.stringify({ resolution_note: note.trim() }) },
      );
      setNotice(`Đã đóng ngoại lệ đối soát cho đơn ${ex.order_code}.`);
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể cập nhật ngoại lệ.");
    }
  }

  async function handleReturnQc(
    ret: ReturnRow,
    approve: boolean,
    disposition: "RESTOCK_SELLABLE" | "DAMAGED_QUARANTINE",
  ) {
    setError(null);
    setNotice(null);
    try {
      await adminFetch(`/api/v1/commerce/admin/returns/${encodeURIComponent(ret.return_request_id)}/qc`, {
        method: "POST",
        body: JSON.stringify({
          approve,
          staff_note: approve
            ? "Đã kiểm tra thực tế hàng hoàn trả."
            : "Từ chối yêu cầu hoàn trả sau kiểm tra.",
          line_dispositions: ret.lines.map((l) => ({
            return_line_id: l.return_line_id,
            qc_disposition: approve ? disposition : "REJECTED",
          })),
        }),
      });
      setNotice(`Đã ghi nhận kết quả kiểm hàng cho đơn ${ret.order_code}.`);
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể cập nhật kiểm hàng.");
    }
  }

  async function submitRefund() {
    if (!refundTarget) return;
    const amount = Number(rfAmount);
    if (!Number.isFinite(amount) || amount <= 0 || !rfPassword || rfReason.trim().length < 4) {
      setError("Vui lòng nhập đầy đủ số tiền, lý do hoàn và mật khẩu xác thực lại.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      const idempKey = `rf_${refundTarget.orderId}_${Date.now()}`;
      const res = await adminFetch<{
        refund_id: string;
        refund_channel?: string;
        status: string;
        provider_configured?: boolean;
      }>(`/api/v1/commerce/admin/orders/${encodeURIComponent(refundTarget.orderId)}/refunds`, {
        method: "POST",
        body: JSON.stringify({
          amount_vnd: Math.round(amount),
          reason_vi: rfReason.trim(),
          return_request_id: refundTarget.returnRequestId ?? null,
          idempotency_key: idempKey,
          current_password: rfPassword,
          mfa_code: rfMfa.trim() || null,
          env_mode: refundTarget.envMode === "LIVE_PRODUCTION" ? "live" : "sandbox",
        }),
      });
      setNotice(
        res.refund_channel === "BANK_TRANSFER_MANUAL"
          ? "Đã duyệt hoàn tiền chuyển khoản thủ công — chờ thực hiện chuyển trả và xác nhận chứng từ."
          : res.provider_configured === false
            ? "Đã duyệt hoàn tiền nội bộ và ghi nhận chờ kết nối cổng thanh toán VNPAY."
            : `Đã gửi lệnh hoàn tiền (${labelOrFallback(REFUND_STATUS_VI, res.status)}).`,
      );
      setRefundTarget(null);
      setRfAmount("");
      setRfReason("");
      setRfPassword("");
      setRfMfa("");
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Phê duyệt hoàn tiền thất bại.");
    } finally {
      setSubmitting(false);
    }
  }

  async function submitManualPayout() {
    if (!payoutTarget) return;
    if (payoutRef.trim().length < 4 || !payoutPassword) {
      setError("Vui lòng nhập mã chứng từ chuyển hoàn và mật khẩu xác thực lại.");
      return;
    }
    setSubmitting(true);
    setError(null);
    setNotice(null);
    try {
      await adminFetch(
        `/api/v1/commerce/admin/refunds/${encodeURIComponent(payoutTarget.refund_id)}/confirm-manual-payout`,
        {
          method: "POST",
          body: JSON.stringify({
            payout_reference: payoutRef.trim(),
            note_vi: payoutNote.trim() || null,
            current_password: payoutPassword,
            mfa_code: payoutMfa.trim() || null,
          }),
        },
      );
      setNotice(`Đã xác nhận hoàn chuyển khoản thủ công cho đơn ${payoutTarget.order_code}.`);
      setPayoutTarget(null);
      setPayoutRef("");
      setPayoutNote("");
      setPayoutPassword("");
      setPayoutMfa("");
      await loadAll();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể xác nhận chứng từ hoàn tiền.");
    } finally {
      setSubmitting(false);
    }
  }

  if (loading && bankTransfers.length === 0 && returns.length === 0) {
    return (
      <div className="py-12 text-center text-sm text-[#57534E]">
        Đang tải dữ liệu thanh toán và hoàn trả…
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {error ? (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
          {notice}
        </div>
      ) : null}

      <div className="flex justify-end">
        <button
          type="button"
          onClick={() => void loadAll()}
          className="inline-flex items-center gap-1.5 rounded-lg border border-[#D6D3D1] bg-white px-3 py-1.5 text-xs font-medium hover:bg-[#F5F5F4]"
        >
          <RefreshCw className="h-3.5 w-3.5" />
          Làm mới
        </button>
      </div>

      {canReconcile ? (
        <section className="rounded-2xl border border-[#DCE5EF] bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-base font-semibold text-[#102A43]">
              <QrCode className="h-4 w-4 text-[#0F766E]" />
              Xác nhận chuyển khoản ngân hàng
            </h2>
            <p className="text-xs text-[#57534E]">
              Chỉ xác nhận sau khi đã đối chiếu trực tiếp sao kê ngân hàng.
            </p>
          </div>

          <div className="mt-4 flex flex-wrap gap-2">
            {BANK_FILTERS.map((f) => {
              const active = bankFilter === f.key;
              const cnt = bankCounts[f.key] ?? 0;
              return (
                <button
                  key={f.key}
                  type="button"
                  data-testid={`bank-filter-${f.key}`}
                  onClick={() => setBankFilter(f.key)}
                  className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? "border-[#0F766E] bg-[#0F766E] text-white"
                      : "border-[#D6D3D1] bg-white text-[#44403C] hover:bg-[#F5F5F4]"
                  }`}
                >
                  {f.label}
                  <span
                    className={`rounded-full px-1.5 py-0.5 text-[10px] tabular-nums ${
                      active ? "bg-white/20 text-white" : "bg-[#F1F5F9] text-[#475569]"
                    }`}
                  >
                    {cnt}
                  </span>
                </button>
              );
            })}
          </div>

          {bankTransfers.length === 0 ? (
            <p className="mt-4 rounded-xl bg-[#FAFAF9] p-4 text-sm text-[#57534E]">
              Không có giao dịch nào trong nhóm &ldquo;
              {BANK_FILTERS.find((x) => x.key === bankFilter)?.label}&rdquo;.
            </p>
          ) : (
            <div className="mt-4 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#E7E5E4] text-[#57534E]">
                  <tr>
                    <th className="py-2 pr-3">Đơn hàng / Chi nhánh</th>
                    <th className="py-2 pr-3">Người nhận &amp; Nội dung</th>
                    <th className="py-2 pr-3">Số tiền cần / Thực nhận</th>
                    <th className="py-2 pr-3">Trạng thái</th>
                    <th className="py-2 text-right">Thao tác</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F5F5F4]">
                  {bankTransfers.map((bt) => (
                    <tr key={bt.request_id}>
                      <td className="py-3 pr-3">
                        <p className="font-semibold text-[#102A43]">{bt.order_code}</p>
                        <p className="text-[#57534E]">{bt.location_name}</p>
                        {bt.customer_reported_at ? (
                          <p className="text-[11px] text-amber-700">
                            Báo chuyển: {formatDateTimeVi(bt.customer_reported_at)}
                          </p>
                        ) : null}
                      </td>
                      <td className="py-3 pr-3">
                        <p className="font-medium">
                          {bt.bank_short_name} · {bt.account_number}
                        </p>
                        <p className="font-mono text-[11px] text-[#475569]">{bt.transfer_reference}</p>
                        {bt.bank_transaction_ref ? (
                          <p className="font-mono text-[11px] text-emerald-700">
                            Mã GD: {bt.bank_transaction_ref}
                          </p>
                        ) : null}
                      </td>
                      <td className="py-3 pr-3 tabular-nums">
                        <p className="font-semibold text-[#102A43]">
                          {formatVnd(bt.expected_amount_vnd)}
                        </p>
                        {bt.received_amount_vnd !== null ? (
                          <p className="text-[11px] text-emerald-700">
                            Nhận: {formatVnd(bt.received_amount_vnd)}
                          </p>
                        ) : null}
                      </td>
                      <td className="py-3 pr-3">
                        <span className="rounded-full bg-[#F1F5F9] px-2.5 py-0.5 font-medium text-[#334155]">
                          {labelOrFallback(BANK_TRANSFER_STATUS_VI, bt.status)}
                        </span>
                        {bt.bank_statement_note ? (
                          <p className="mt-1 max-w-[200px] text-[11px] text-[#64748B]">
                            {bt.bank_statement_note}
                          </p>
                        ) : null}
                      </td>
                      <td className="py-3 text-right">
                        {bt.status !== "VERIFIED_PAID" ? (
                          <button
                            type="button"
                            data-testid={`verify-btr-${bt.order_code}`}
                            onClick={() => {
                              setVerifyTarget(bt);
                              setVerifyAction("CONFIRM_RECEIVED");
                              setBankTxRef(bt.bank_transaction_ref ?? "");
                              setReceivedAmt(String(bt.received_amount_vnd ?? bt.expected_amount_vnd));
                              setStmtNote(bt.bank_statement_note ?? "");
                            }}
                            className="rounded-lg bg-[#0F766E] px-3 py-1.5 font-medium text-white hover:bg-[#115E59]"
                          >
                            Xác minh sao kê
                          </button>
                        ) : (
                          <span className="inline-flex items-center gap-1 text-emerald-700">
                            <CheckCircle2 className="h-3.5 w-3.5" />
                            Đã khớp
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      ) : null}

      {canReconcile ? (
        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
          <h2 className="flex items-center gap-2 text-base font-semibold">
            <AlertTriangle className="h-4 w-4 text-amber-600" />
            Ngoại lệ đối soát cần xử lý ({exceptions.filter((e) => e.status === "OPEN").length})
          </h2>
          {exceptions.length === 0 ? (
            <p className="mt-3 text-sm text-[#57534E]">Không có ngoại lệ đối soát nào.</p>
          ) : (
            <div className="mt-3 space-y-2.5">
              {exceptions.map((ex) => (
                <div
                  key={ex.exception_id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[#E7E5E4] p-3 text-xs"
                >
                  <div>
                    <p className="font-semibold text-[#1C1917]">
                      {ex.order_code} · {formatVnd(ex.amount_vnd)}
                    </p>
                    <p className="text-[#57534E]">{ex.summary_vi}</p>
                    {ex.resolution_note ? (
                      <p className="mt-0.5 text-emerald-700">Kết quả: {ex.resolution_note}</p>
                    ) : null}
                  </div>
                  {ex.status === "OPEN" ? (
                    <button
                      type="button"
                      onClick={() => void resolveException(ex)}
                      className="rounded-lg border border-[#D6D3D1] px-3 py-1.5 font-medium hover:bg-[#F5F5F4]"
                    >
                      Đánh dấu đã đối soát
                    </button>
                  ) : (
                    <span className="inline-flex items-center gap-1 rounded-full bg-emerald-50 px-2.5 py-0.5 font-medium text-emerald-700">
                      <CheckCircle2 className="h-3 w-3" />
                      Đã xử lý
                    </span>
                  )}
                </div>
              ))}
            </div>
          )}
        </div>
      ) : null}

      <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
        <h2 className="text-base font-semibold">Yêu cầu hủy &amp; đổi trả chờ kiểm hàng</h2>
        {returns.length === 0 ? (
          <p className="mt-3 text-sm text-[#57534E]">Chưa có yêu cầu hủy hoặc đổi trả nào.</p>
        ) : (
          <div className="mt-3 space-y-3">
            {returns.map((r) => (
              <div key={r.return_request_id} className="rounded-xl border border-[#E7E5E4] p-4 text-xs">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <p className="text-sm font-semibold">
                      {r.order_code} · {labelOrFallback(RETURN_STATUS_VI, r.status)}
                    </p>
                    <p className="mt-0.5 text-[#57534E]">Lý do: {r.reason_vi}</p>
                    <p className="mt-0.5 text-[#78716C]">
                      {r.lines.length} dòng sản phẩm · {formatDateTimeVi(r.created_at)}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    {canFulfill && r.status === "REQUESTED" ? (
                      <>
                        <button
                          type="button"
                          onClick={() => void handleReturnQc(r, true, "RESTOCK_SELLABLE")}
                          className="rounded-lg bg-[#0F766E] px-3 py-1.5 font-medium text-white hover:bg-[#115E59]"
                        >
                          Đạt — nhập kho bán
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleReturnQc(r, true, "DAMAGED_QUARANTINE")}
                          className="rounded-lg border border-amber-300 bg-amber-50 px-3 py-1.5 font-medium text-amber-800"
                        >
                          Đạt — cách ly hàng lỗi
                        </button>
                        <button
                          type="button"
                          onClick={() => void handleReturnQc(r, false, "DAMAGED_QUARANTINE")}
                          className="rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 font-medium text-red-700"
                        >
                          Từ chối
                        </button>
                      </>
                    ) : null}
                    {canRefund && r.status === "APPROVED" ? (
                      <button
                        type="button"
                        onClick={() => {
                          const est = r.lines.reduce((s, l) => s + l.line_refund_estimate_vnd, 0);
                          setRefundTarget({
                            orderId: r.order_id,
                            orderCode: r.order_code,
                            returnRequestId: r.return_request_id,
                            defaultAmount: est,
                          });
                          setRfAmount(String(est));
                          setRfReason(`Hoàn tiền theo yêu cầu đơn ${r.order_code}`);
                        }}
                        className="inline-flex items-center gap-1 rounded-lg bg-[#1C1917] px-3 py-1.5 font-medium text-white"
                      >
                        <ShieldCheck className="h-3.5 w-3.5" />
                        Phê duyệt hoàn tiền
                      </button>
                    ) : null}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {canReconcile ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="overflow-x-auto rounded-2xl border border-[#E7E5E4] bg-white p-5">
            <h2 className="text-base font-semibold">Giao dịch thanh toán VNPAY</h2>
            {payments.length === 0 ? (
              <p className="mt-3 text-sm text-[#57534E]">Chưa phát sinh giao dịch cổng thanh toán nào.</p>
            ) : (
              <table className="mt-3 w-full text-left text-xs">
                <thead className="border-b border-[#E7E5E4] text-[#57534E]">
                  <tr>
                    <th className="py-2 pr-3">Mã đơn / Tham chiếu</th>
                    <th className="py-2 pr-3">Số tiền</th>
                    <th className="py-2 pr-3">Trạng thái</th>
                    <th className="py-2 text-right">Đối soát</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#F5F5F4]">
                  {payments.map((p) => (
                    <tr key={p.attempt_id}>
                      <td className="py-2.5 pr-3">
                        <p className="font-medium">{p.order_code}</p>
                        <p className="font-mono text-[11px] text-[#78716C]">{p.vnp_txn_ref}</p>
                      </td>
                      <td className="py-2.5 pr-3 tabular-nums font-medium">
                        {formatVnd(p.amount_vnd)}
                      </td>
                      <td className="py-2.5 pr-3">
                        <span className="text-[#44403C]">
                          {p.status === "PAID"
                            ? "Đã xác nhận thu"
                            : p.status === "PENDING"
                              ? "Chờ phản hồi"
                              : p.status === "FAILED"
                                ? "Thất bại"
                                : "Ngoại lệ"}
                        </span>
                      </td>
                      <td className="py-2.5 text-right">
                        <button
                          type="button"
                          onClick={() => void runQueryDr(p)}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#D6D3D1] px-2.5 py-1 hover:bg-[#F5F5F4]"
                        >
                          <Search className="h-3 w-3" />
                          Truy vấn
                        </button>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>

          <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
            <h2 className="text-base font-semibold">Lịch sử hoàn tiền</h2>
            {refunds.length === 0 ? (
              <p className="mt-3 text-sm text-[#57534E]">Chưa có giao dịch hoàn tiền nào.</p>
            ) : (
              <div className="mt-3 space-y-2 text-xs">
                {refunds.map((rf) => (
                  <div key={rf.refund_id} className="rounded-xl border border-[#E7E5E4] p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2 font-semibold">
                      <span>
                        {rf.order_code}{" "}
                        <span className="ml-1 rounded-full bg-[#F1F5F9] px-2 py-0.5 text-[10px] font-medium text-[#475569]">
                          {rf.refund_channel === "BANK_TRANSFER_MANUAL"
                            ? "Chuyển khoản thủ công"
                            : "Cổng VNPAY"}
                        </span>
                      </span>
                      <span className="tabular-nums">{formatVnd(rf.amount_vnd)}</span>
                    </div>
                    <p className="mt-0.5 text-[#57534E]">{rf.reason_vi}</p>
                    <p className="mt-0.5 text-[#78716C]">
                      {labelOrFallback(REFUND_STATUS_VI, rf.status)} · {formatDateTimeVi(rf.created_at)}
                    </p>
                    {rf.payout_reference ? (
                      <p className="mt-0.5 font-mono text-[11px] text-emerald-700">
                        Chứng từ chi hoàn: {rf.payout_reference}
                      </p>
                    ) : null}
                    {canRefund && rf.status === "APPROVED_PENDING_MANUAL_PAYOUT" ? (
                      <button
                        type="button"
                        onClick={() => {
                          setPayoutTarget(rf);
                          setPayoutRef("");
                          setPayoutNote("");
                          setPayoutPassword("");
                          setPayoutMfa("");
                        }}
                        className="mt-2 inline-flex items-center gap-1 rounded-lg bg-[#0F766E] px-2.5 py-1 font-medium text-white hover:bg-[#115E59]"
                      >
                        <ShieldCheck className="h-3.5 w-3.5" />
                        Xác nhận đã chuyển hoàn
                      </button>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      ) : null}

      {verifyTarget ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h3 className="flex items-center gap-2 text-base font-semibold text-[#102A43]">
              <QrCode className="h-5 w-5 text-[#0F766E]" />
              Xác minh chuyển khoản đơn {verifyTarget.order_code}
            </h3>
            <div className="mt-3 rounded-xl bg-[#F8FAFC] p-3 text-xs text-[#475569]">
              <p>
                Số tiền cần thu:{" "}
                <strong className="tabular-nums text-[#0F766E]">
                  {formatVnd(verifyTarget.expected_amount_vnd)}
                </strong>
              </p>
              <p>
                Nội dung yêu cầu: <strong className="font-mono">{verifyTarget.transfer_reference}</strong>
              </p>
              {verifyTarget.customer_report_note ? (
                <p>Ghi chú khách: {verifyTarget.customer_report_note}</p>
              ) : null}
            </div>
            <div className="mt-4 space-y-3 text-xs font-medium">
              <label className="block">
                Kết quả đối chiếu sao kê
                <select
                  value={verifyAction}
                  onChange={(e) =>
                    setVerifyAction(
                      e.target.value as "CONFIRM_RECEIVED" | "MARK_RECONCILIATION" | "REJECT",
                    )
                  }
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                >
                  <option value="CONFIRM_RECEIVED">Đã nhận tiền trên sao kê</option>
                  <option value="MARK_RECONCILIATION">Đánh dấu cần đối soát thêm</option>
                  <option value="REJECT">Chưa thấy tiền / Từ chối xác nhận</option>
                </select>
              </label>
              <label className="block">
                Mã giao dịch ngân hàng (từ sao kê)
                <input
                  value={bankTxRef}
                  onChange={(e) => setBankTxRef(e.target.value)}
                  placeholder="Ví dụ: FT261215123456"
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 font-mono text-sm"
                />
              </label>
              <label className="block">
                Số tiền thực nhận (₫)
                <input
                  type="number"
                  value={receivedAmt}
                  onChange={(e) => setReceivedAmt(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm tabular-nums"
                />
              </label>
              <label className="block">
                Ghi chú đối chiếu
                <textarea
                  rows={2}
                  value={stmtNote}
                  onChange={(e) => setStmtNote(e.target.value)}
                  placeholder="Ghi rõ thông tin đối soát sao kê hoặc lý do ngoại lệ"
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                />
              </label>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setVerifyTarget(null)}
                className="rounded-lg border border-[#D6D3D1] px-4 py-2 text-sm font-medium"
              >
                Đóng
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={() => void submitBankTransferVerify()}
                className="rounded-lg bg-[#0F766E] px-4 py-2 text-sm font-medium text-white hover:bg-[#115E59] disabled:opacity-50"
              >
                {submitting ? "Đang lưu…" : "Lưu kết quả xác minh"}
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {refundTarget ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h3 className="flex items-center gap-2 text-base font-semibold">
              <ShieldCheck className="h-5 w-5 text-[#0F766E]" />
              Xác thực lại để hoàn tiền đơn {refundTarget.orderCode}
            </h3>
            <p className="mt-1 text-xs text-[#57534E]">
              Hoàn tiền là thao tác tài chính nhạy cảm, yêu cầu nhập lại mật khẩu (và mã xác thực hai lớp nếu tài khoản đã bật).
            </p>
            <div className="mt-4 space-y-3 text-xs font-medium">
              <label className="block">
                Số tiền hoàn (₫)
                <input
                  type="number"
                  value={rfAmount}
                  onChange={(e) => setRfAmount(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm tabular-nums"
                />
              </label>
              <label className="block">
                Lý do hoàn tiền
                <input
                  value={rfReason}
                  onChange={(e) => setRfReason(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                />
              </label>
              <label className="block">
                Mật khẩu hiện tại của bạn
                <input
                  type="password"
                  value={rfPassword}
                  onChange={(e) => setRfPassword(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                />
              </label>
              <label className="block">
                Mã xác thực 2 lớp (nếu có)
                <input
                  value={rfMfa}
                  onChange={(e) => setRfMfa(e.target.value)}
                  placeholder="6 chữ số"
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                />
              </label>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setRefundTarget(null)}
                className="rounded-lg border border-[#D6D3D1] px-4 py-2 text-sm font-medium"
              >
                Hủy
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={() => void submitRefund()}
                className="rounded-lg bg-[#0F766E] px-4 py-2 text-sm font-medium text-white hover:bg-[#115E59] disabled:opacity-50"
              >
                {submitting ? "Đang xử lý…" : "Xác nhận hoàn tiền"}
              </button>
            </div>
          </div>
        </div>
      ) : null}

      {payoutTarget ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="w-full max-w-md rounded-2xl bg-white p-6 shadow-xl">
            <h3 className="flex items-center gap-2 text-base font-semibold">
              <ShieldCheck className="h-5 w-5 text-[#0F766E]" />
              Xác nhận chứng từ chuyển hoàn đơn {payoutTarget.order_code}
            </h3>
            <p className="mt-1 text-xs text-[#57534E]">
              Số tiền: <strong className="tabular-nums">{formatVnd(payoutTarget.amount_vnd)}</strong>. Chỉ xác nhận sau khi đã chuyển trả thực tế vào tài khoản khách hàng.
            </p>
            <div className="mt-4 space-y-3 text-xs font-medium">
              <label className="block">
                Mã chứng từ / giao dịch ngân hàng chi hoàn
                <input
                  value={payoutRef}
                  onChange={(e) => setPayoutRef(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 font-mono text-sm"
                />
              </label>
              <label className="block">
                Ghi chú (tùy chọn)
                <input
                  value={payoutNote}
                  onChange={(e) => setPayoutNote(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                />
              </label>
              <label className="block">
                Mật khẩu hiện tại của bạn
                <input
                  type="password"
                  value={payoutPassword}
                  onChange={(e) => setPayoutPassword(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                />
              </label>
              <label className="block">
                Mã xác thực 2 lớp (nếu có)
                <input
                  value={payoutMfa}
                  onChange={(e) => setPayoutMfa(e.target.value)}
                  placeholder="6 chữ số"
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                />
              </label>
            </div>
            <div className="mt-5 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setPayoutTarget(null)}
                className="rounded-lg border border-[#D6D3D1] px-4 py-2 text-sm font-medium"
              >
                Đóng
              </button>
              <button
                type="button"
                disabled={submitting}
                onClick={() => void submitManualPayout()}
                className="rounded-lg bg-[#0F766E] px-4 py-2 text-sm font-medium text-white hover:bg-[#115E59] disabled:opacity-50"
              >
                {submitting ? "Đang xử lý…" : "Xác nhận đã chuyển hoàn"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
