"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Ban,
  Boxes,
  CheckCircle2,
  Clock,
  Edit3,
  Lock,
  Printer,
  RefreshCw,
  RotateCcw,
  Store,
  X,
} from "lucide-react";
import { createClientActionKey } from "@/lib/utils";
import {
  formatDecimalVnd,
  getCostBasisAtIssueLabel,
  getCustomerNameProblem,
  getManualPaymentMethodLabel,
  getNextPollDelayMs,
  getOperationalPublishStatusMeta,
  getOperationalSaleStatusMeta,
  getPriceSourceLabel,
  getSaleCollectionMeta,
  getSaleDateProblem,
  getSaleDateState,
  getTypedCustomerName,
  isOperationalSalePublishTerminal,
  readCustomerNameProblem,
  readSaleDateProblem,
  type SaleDateProblem,
} from "@/components/sales/sales-helpers";
import { CustomerNameField } from "@/components/sales/customer-name-field";
import { SaleCollectionsSection } from "@/components/sales/sale-collections-section";
import { SaleDateNotice } from "@/components/sales/sale-date-notice";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  cancelOperationalSale,
  confirmOperationalSale,
  fetchOperationalSaleDetail,
  publishOperationalSale,
} from "@/lib/api/client";
import {
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type {
  ManualPaymentMethod,
  ManualPaymentStatus,
  OperationalSaleOrderDetail,
} from "@/types/sales";

interface OperationalSaleDrawerProps {
  saleId: string | null;
  canOperate: boolean;
  canBackdate: boolean;
  onClose: () => void;
  onEditDraft: (detail: OperationalSaleOrderDetail) => void;
  onOpenReceipt: (saleId: string) => void;
  onOrderChanged: (detail: OperationalSaleOrderDetail) => void;
  onOrderPublished: (detail: OperationalSaleOrderDetail) => void;
}

export function OperationalSaleDrawer({
  saleId,
  canOperate,
  canBackdate,
  onClose,
  onEditDraft,
  onOpenReceipt,
  onOrderChanged,
  onOrderPublished,
}: OperationalSaleDrawerProps) {
  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [detail, setDetail] = useState<OperationalSaleOrderDetail | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const [actionBusy, setActionBusy] = useState<"confirm" | "cancel" | "publish" | null>(null);
  const [actionFeedback, setActionFeedback] = useState<{
    tone: "success" | "danger";
    message: string;
  } | null>(null);

  const [checkoutMethod, setCheckoutMethod] =
    useState<ManualPaymentMethod>("CASH_MANUAL");
  const [checkoutPayStatus, setCheckoutPayStatus] =
    useState<ManualPaymentStatus>("PAID_MANUAL");
  const [checkoutCashReceived, setCheckoutCashReceived] = useState("");
  const [checkoutPayRef, setCheckoutPayRef] = useState("");
  const [customerName, setCustomerName] = useState("");
  const [nameProblem, setNameProblem] = useState<string | null>(null);

  const [backdateReason, setBackdateReason] = useState("");
  const [dateProblem, setDateProblem] = useState<SaleDateProblem | null>(null);

  const [showCancelBox, setShowCancelBox] = useState(false);
  const [cancelReason, setCancelReason] = useState("");

  const closeBtnRef = useRef<HTMLButtonElement | null>(null);
  const confirmIdemRef = useRef<string | null>(null);
  const pollTimerRef = useRef<number | null>(null);

  const clearPollTimer = useCallback(() => {
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const syncCheckoutFields = useCallback((d: OperationalSaleOrderDetail) => {
    setCheckoutMethod(d.payment_method);
    setCheckoutPayStatus(d.payment_status);
    setCheckoutCashReceived(d.cash_received_amount ?? "");
    setCheckoutPayRef(d.manual_payment_ref ?? "");
    setCustomerName(getTypedCustomerName(d.customer_display_label));
    setNameProblem(null);
  }, []);

  const pollUntilPublished = useCallback(
    (targetId: string, initialAttempt = 0) => {
      const scheduleStep = (attempt: number) => {
        clearPollTimer();
        if (attempt > 20) {
          return;
        }
        pollTimerRef.current = window.setTimeout(async () => {
          try {
            const next = await fetchOperationalSaleDetail(targetId);
            setDetail(next);
            onOrderChanged(next);
            if (next.publish_status === "PUBLISHED") {
              onOrderPublished(next);
              return;
            }
            if (!isOperationalSalePublishTerminal(next.publish_status)) {
              scheduleStep(attempt + 1);
            }
          } catch {
            // Keep current state; user can manually refresh
          }
        }, getNextPollDelayMs(attempt));
      };
      scheduleStep(initialAttempt);
    },
    [clearPollTimer, onOrderChanged, onOrderPublished],
  );

  const loadDetail = useCallback(
    async (targetId: string, signal?: AbortSignal) => {
      setStatus("loading");
      setErrorMsg("");
      setActionFeedback(null);
      setShowCancelBox(false);
      setCancelReason("");
      setBackdateReason("");
      setDateProblem(null);
      confirmIdemRef.current = null;
      try {
        const res = await fetchOperationalSaleDetail(targetId, signal);
        setDetail(res);
        syncCheckoutFields(res);
        setStatus("success");
        if (
          res.status === "CONFIRMED" &&
          !isOperationalSalePublishTerminal(res.publish_status)
        ) {
          pollUntilPublished(targetId, 0);
        }
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setErrorMsg(
          formatUserFacingError(
            error,
            "Không thể tải chi tiết đơn bán vận hành. Vui lòng thử lại.",
          ),
        );
        setStatus("error");
      }
    },
    [pollUntilPublished, syncCheckoutFields],
  );

  useEffect(() => {
    if (!saleId) {
      clearPollTimer();
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      closeBtnRef.current?.focus();
      void loadDetail(saleId, controller.signal);
    }, 0);

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.clearTimeout(timer);
      clearPollTimer();
      controller.abort();
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [saleId, loadDetail, onClose, clearPollTimer]);

  if (!saleId) {
    return null;
  }

  const saleDateState = detail
    ? getSaleDateState(detail.sale_date, detail.business_date, canBackdate)
    : "today";

  const showDateProblem = (problem: SaleDateProblem) => {
    setDateProblem(problem);
    window.setTimeout(() => {
      document
        .getElementById(
          problem.field === "reason" ? "drawer-sale-date-reason" : "drawer-sale-date-status",
        )
        ?.focus();
    }, 50);
  };

  const showNameProblem = (message: string) => {
    setNameProblem(message);
    document.getElementById("drawer-customer-name")?.focus();
  };

  const handleConfirm = async () => {
    if (!detail || !canOperate || actionBusy) {
      return;
    }
    const problem = getSaleDateProblem(saleDateState, backdateReason);
    if (problem) {
      showDateProblem(problem);
      return;
    }
    setDateProblem(null);
    const missingName = getCustomerNameProblem(checkoutPayStatus, customerName);
    if (missingName) {
      showNameProblem(missingName);
      return;
    }
    if (!confirmIdemRef.current) {
      confirmIdemRef.current = createClientActionKey("confirm_sale");
    }
    setActionBusy("confirm");
    setActionFeedback(null);
    try {
      const updated = await confirmOperationalSale(detail.sale_id, {
        idempotency_key: confirmIdemRef.current,
        payment_method: checkoutMethod,
        payment_status: checkoutPayStatus,
        cash_received_amount:
          checkoutMethod === "CASH_MANUAL" && checkoutCashReceived.trim()
            ? checkoutCashReceived.trim()
            : null,
        manual_payment_ref: checkoutPayRef.trim() || null,
        customer_display_label:
          checkoutPayStatus === "UNPAID_MANUAL" ? customerName.trim() : null,
        backdate_reason: saleDateState === "allowed" ? backdateReason.trim() : null,
      });
      setDetail(updated);
      syncCheckoutFields(updated);
      setActionFeedback({
        tone: "success",
        message: `Đã chốt đơn ${updated.sale_code} và xuất kho ${formatNumberVi(updated.total_items_count)} mặt hàng thành công.`,
      });
      onOrderChanged(updated);
      if (updated.publish_status === "PUBLISHED") {
        onOrderPublished(updated);
      } else {
        pollUntilPublished(updated.sale_id, 0);
      }
    } catch (error) {
      const refusedDate = readSaleDateProblem(error);
      if (refusedDate) {
        // The day may have changed while this draft was open; ask again which day it is.
        await fetchOperationalSaleDetail(detail.sale_id).then(setDetail, () => undefined);
        showDateProblem(refusedDate);
        return;
      }
      const refusedName = readCustomerNameProblem(error);
      if (refusedName) {
        showNameProblem(refusedName);
        return;
      }
      setActionFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể xác nhận xuất kho cho đơn bán này.",
        ),
      });
    } finally {
      setActionBusy(null);
    }
  };

  const handleCancelDraft = async () => {
    if (!detail || !canOperate || actionBusy) {
      return;
    }
    if (cancelReason.trim().length < 2) {
      setActionFeedback({
        tone: "danger",
        message: "Vui lòng nhập lý do hủy đơn nháp (tối thiểu 2 ký tự).",
      });
      return;
    }
    setActionBusy("cancel");
    setActionFeedback(null);
    try {
      const updated = await cancelOperationalSale(detail.sale_id, {
        reason: cancelReason.trim(),
      });
      setDetail(updated);
      setShowCancelBox(false);
      setActionFeedback({
        tone: "success",
        message: `Đã hủy đơn nháp ${updated.sale_code}; tồn kho không thay đổi.`,
      });
      onOrderChanged(updated);
    } catch (error) {
      setActionFeedback({
        tone: "danger",
        message: formatUserFacingError(error, "Không thể hủy đơn bán nháp lúc này."),
      });
    } finally {
      setActionBusy(null);
    }
  };

  const handlePublishRetry = async () => {
    if (!detail || !canOperate || actionBusy) {
      return;
    }
    setActionBusy("publish");
    setActionFeedback(null);
    try {
      const updated = await publishOperationalSale(detail.sale_id);
      setDetail(updated);
      onOrderChanged(updated);
      setActionFeedback({
        tone: "success",
        message: "Đã gửi yêu cầu đồng bộ số liệu lên Tổng quan.",
      });
      if (updated.publish_status === "PUBLISHED") {
        onOrderPublished(updated);
      } else {
        pollUntilPublished(updated.sale_id, 0);
      }
    } catch (error) {
      setActionFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể kích hoạt đồng bộ báo cáo lúc này.",
        ),
      });
    } finally {
      setActionBusy(null);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-labelledby="operational-sale-drawer-title"
      data-testid="operational-sale-drawer"
    >
      <div
        className="fixed inset-0 bg-navy-900/50 backdrop-blur-[1px]"
        onClick={onClose}
      />
      <div className="relative z-10 flex h-full w-full max-w-2xl flex-col border-l border-border bg-surface shadow-2xl">
        <div className="flex items-center justify-between gap-3 border-b border-border bg-neutral px-5 py-4">
          <div className="min-w-0">
            <p className="text-xs font-medium text-text-muted">
              Đơn bán vận hành &amp; phiếu xuất kho
            </p>
            <h2
              id="operational-sale-drawer-title"
              className="truncate font-mono text-base font-semibold text-on-surface"
            >
              {detail ? detail.sale_code : saleId}
            </h2>
          </div>
          <div className="flex items-center gap-2">
            {detail ? (
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => onOpenReceipt(detail.sale_id)}
                data-testid="drawer-open-receipt-btn"
              >
                <Printer className="h-4 w-4" aria-hidden="true" />
                <span>In hóa đơn</span>
              </Button>
            ) : null}
            <Button
              ref={closeBtnRef}
              type="button"
              variant="outline"
              size="icon"
              aria-label="Đóng chi tiết đơn bán"
              onClick={onClose}
              data-testid="operational-sale-drawer-close"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {status === "loading" ? (
            <div className="space-y-4" aria-label="Đang tải chi tiết đơn bán">
              <Skeleton className="h-24 w-full rounded-xl" />
              <Skeleton className="h-48 w-full rounded-xl" />
              <Skeleton className="h-32 w-full rounded-xl" />
            </div>
          ) : status === "error" ? (
            <div
              role="alert"
              className="rounded-xl border border-danger-border bg-danger-bg p-4 text-sm text-danger-text"
            >
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                <div className="space-y-2">
                  <p className="font-semibold">Không thể tải đơn bán vận hành</p>
                  <p className="text-xs">{errorMsg}</p>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => void loadDetail(saleId)}
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Thử lại</span>
                  </Button>
                </div>
              </div>
            </div>
          ) : detail ? (
            <>
              {/* Status & Immutability Badges */}
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={getOperationalSaleStatusMeta(detail.status).variant}>
                  {getOperationalSaleStatusMeta(detail.status).label}
                </Badge>
                <Badge variant={getSaleCollectionMeta(detail).variant}>
                  {getSaleCollectionMeta(detail).label}
                </Badge>
                {detail.status === "CONFIRMED" ? (
                  <>
                    <Badge
                      variant={getOperationalPublishStatusMeta(detail.publish_status).variant}
                    >
                      {getOperationalPublishStatusMeta(detail.publish_status).label}
                    </Badge>
                    <Badge variant="neutral">
                      <Lock className="h-3 w-3" aria-hidden="true" />
                      <span>Đã chốt — điều chỉnh qua phiếu trả hàng</span>
                    </Badge>
                  </>
                ) : null}
              </div>

              {actionFeedback ? (
                <div
                  role="alert"
                  className={
                    actionFeedback.tone === "success"
                      ? "rounded-xl border border-success-border bg-success-bg p-3.5 text-xs text-success-text"
                      : "rounded-xl border border-danger-border bg-danger-bg p-3.5 text-xs text-danger-text"
                  }
                  data-testid="drawer-action-feedback"
                >
                  {actionFeedback.message}
                </div>
              ) : null}

              {/* Summary Cards */}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-border bg-neutral p-3.5 text-xs">
                  <div className="flex items-center gap-1.5 text-text-muted">
                    <Store className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    <span>Cửa hàng &amp; ngày bán</span>
                  </div>
                  <p className="mt-1 text-sm font-semibold text-on-surface">
                    {detail.location_name} ({detail.location_code})
                  </p>
                  <p className="mt-0.5 text-text-secondary tabular-nums">
                    Ngày bán: {formatDateVi(detail.sale_date)} · Kênh: {detail.sales_channel_snapshot}
                  </p>
                </div>

                <div className="rounded-xl border border-navy-800 bg-navy-900 p-3.5 text-xs text-white">
                  <span className="text-on-navy-muted">Tổng khách thanh toán</span>
                  <p className="mt-1 text-lg font-bold tabular-nums">
                    {formatDecimalVnd(detail.grand_total_amount, detail.currency)}
                  </p>
                  <p className="mt-0.5 text-on-navy-muted tabular-nums">
                    Doanh thu thuần: {formatDecimalVnd(detail.net_revenue_amount, detail.currency)}
                  </p>
                </div>

                <div className="rounded-xl border border-border bg-neutral p-3.5 text-xs">
                  <span className="text-text-muted">Khách hàng &amp; ưu đãi</span>
                  <p className="mt-1 text-sm font-semibold text-on-surface">
                    {detail.customer_display_label}
                  </p>
                  <p className="mt-0.5 text-text-secondary">
                    {detail.external_campaign_code
                      ? `Mã ưu đãi: ${detail.external_campaign_code}`
                      : "Không gắn mã chương trình ưu đãi"}
                  </p>
                </div>

                <div className="rounded-xl border border-border bg-neutral p-3.5 text-xs">
                  <span className="text-text-muted">Thu tiền thủ công tại quầy</span>
                  <p className="mt-1 text-sm font-semibold text-on-surface">
                    {getManualPaymentMethodLabel(detail.payment_method)}
                  </p>
                  <p className="mt-0.5 text-text-secondary tabular-nums">
                    {detail.cash_received_amount
                      ? `Khách đưa ${formatDecimalVnd(detail.cash_received_amount)} · Trả lại ${formatDecimalVnd(detail.change_due_amount ?? "0")}`
                      : detail.manual_payment_ref
                        ? `Mã tham chiếu: ${detail.manual_payment_ref}`
                        : "Không gọi giao dịch ngân hàng trực tuyến"}
                  </p>
                </div>
              </div>

              {/* Action Panel for DRAFT */}
              {detail.status === "DRAFT" && canOperate ? (
                <div className="space-y-3 rounded-xl border border-primary/30 bg-primary-soft/25 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div>
                      <p className="text-xs font-semibold text-on-surface">
                        Xác nhận đơn &amp; xuất kho ngay
                      </p>
                      <p className="text-[11px] text-text-secondary">
                        Đơn nháp chưa trừ tồn kho và chưa tính doanh thu. Khi xác nhận, hệ thống kiểm tra lại tồn khả dụng tại chi nhánh, trừ kho và xếp hàng cập nhật báo cáo.
                      </p>
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={actionBusy !== null}
                      onClick={() => onEditDraft(detail)}
                      data-testid="drawer-edit-draft-btn"
                    >
                      <Edit3 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Sửa đơn nháp</span>
                    </Button>
                  </div>

                  <SaleDateNotice
                    id="drawer-sale-date"
                    state={saleDateState}
                    saleDate={detail.sale_date}
                    businessDate={detail.business_date}
                    reason={backdateReason}
                    onReasonChange={(value) => {
                      setBackdateReason(value);
                      setDateProblem(null);
                    }}
                    problem={dateProblem}
                    fixLabel="Sửa ngày bán"
                    onFix={() => onEditDraft(detail)}
                    disabled={actionBusy !== null}
                  />

                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                        Phương thức thu tiền (thủ công)
                      </label>
                      <select
                        value={checkoutMethod}
                        onChange={(e) =>
                          setCheckoutMethod(e.target.value as ManualPaymentMethod)
                        }
                        className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                        data-testid="drawer-checkout-method"
                      >
                        <option value="CASH_MANUAL">Tiền mặt tại quầy</option>
                        <option value="BANK_TRANSFER_MANUAL">
                          Chuyển khoản (ghi nhận thủ công)
                        </option>
                        <option value="CARD_POS_MANUAL">
                          Thẻ quẹt tại quầy (thủ công)
                        </option>
                        <option value="EWALLET_MANUAL">
                          Ví điện tử (ghi nhận thủ công)
                        </option>
                      </select>
                    </div>

                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                        Trạng thái thanh toán
                      </label>
                      <select
                        value={checkoutPayStatus}
                        onChange={(e) => {
                          setCheckoutPayStatus(e.target.value as ManualPaymentStatus);
                          setNameProblem(null);
                        }}
                        className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                        data-testid="drawer-checkout-status"
                      >
                        <option value="PAID_MANUAL">Đã thu tiền (thủ công)</option>
                        <option value="UNPAID_MANUAL">Chưa thu tiền</option>
                      </select>
                    </div>

                    {checkoutPayStatus === "UNPAID_MANUAL" ? (
                      <CustomerNameField
                        id="drawer-customer-name"
                        value={customerName}
                        onChange={(value) => {
                          setCustomerName(value);
                          setNameProblem(null);
                        }}
                        required
                        problem={nameProblem}
                      />
                    ) : null}

                    {checkoutMethod === "CASH_MANUAL" ? (
                      <div>
                        <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                          Tiền mặt khách đưa (VND)
                        </label>
                        <input
                          type="number"
                          min={0}
                          step={1000}
                          value={checkoutCashReceived}
                          onChange={(e) => setCheckoutCashReceived(e.target.value)}
                          placeholder={detail.grand_total_amount}
                          className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums"
                          data-testid="drawer-checkout-cash"
                        />
                      </div>
                    ) : null}

                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                        Mã tham chiếu thu tiền (tùy chọn)
                      </label>
                      <input
                        type="text"
                        maxLength={120}
                        value={checkoutPayRef}
                        onChange={(e) => setCheckoutPayRef(e.target.value)}
                        placeholder="VD: THU-QUAY-01"
                        className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                        data-testid="drawer-checkout-ref"
                      />
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={actionBusy !== null}
                      onClick={() => setShowCancelBox((v) => !v)}
                      data-testid="drawer-toggle-cancel-btn"
                    >
                      <Ban className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Hủy đơn nháp</span>
                    </Button>

                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      disabled={actionBusy !== null}
                      onClick={() => void handleConfirm()}
                      data-testid="drawer-confirm-sale-btn"
                    >
                      <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                      <span>
                        {actionBusy === "confirm"
                          ? "Đang kiểm tra & chốt đơn..."
                          : "Xác nhận & xuất kho"}
                      </span>
                    </Button>
                  </div>

                  {showCancelBox ? (
                    <div className="space-y-2 rounded-lg border border-border bg-surface p-3">
                      <label className="block text-xs font-medium text-on-surface">
                        Lý do hủy đơn nháp
                      </label>
                      <input
                        type="text"
                        value={cancelReason}
                        onChange={(e) => setCancelReason(e.target.value)}
                        placeholder="VD: Khách đổi ý chưa mua..."
                        className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface"
                        data-testid="drawer-cancel-reason-input"
                      />
                      <div className="flex justify-end gap-2">
                        <Button
                          type="button"
                          variant="ghost"
                          size="sm"
                          onClick={() => setShowCancelBox(false)}
                        >
                          Đóng
                        </Button>
                        <Button
                          type="button"
                          variant="primary"
                          size="sm"
                          disabled={actionBusy !== null}
                          onClick={() => void handleCancelDraft()}
                          data-testid="drawer-confirm-cancel-btn"
                        >
                          Xác nhận hủy nháp
                        </Button>
                      </div>
                    </div>
                  ) : null}
                </div>
              ) : null}

              <SaleCollectionsSection
                key={`${detail.sale_id}:${detail.outstanding_amount}:${detail.collections.length}`}
                sale={detail}
                canCollect={canOperate}
                canReverse={canBackdate}
                onChanged={(next, message) => {
                  setDetail(next);
                  setActionFeedback({ tone: "success", message });
                  onOrderChanged(next);
                }}
              />

              {/* Cross-Module Links for CONFIRMED */}
              {detail.status === "CONFIRMED" ? (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-neutral p-3.5 text-xs">
                  <div className="space-y-0.5">
                    <p className="font-semibold text-on-surface">
                      Liên kết sổ kho &amp; báo cáo Tổng quan
                    </p>
                    <p className="text-text-secondary">
                      Đã xuất {formatNumberVi(detail.total_items_count)} mặt hàng tại{" "}
                      {detail.location_name}.
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <Link
                      href={`/finance?tab=returns&sale_id=${encodeURIComponent(detail.sale_id)}`}
                      data-testid="drawer-open-return-link"
                      className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-primary/40 bg-primary-soft/50 px-3 text-xs font-semibold text-primary hover:bg-primary-soft"
                    >
                      <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Lập phiếu trả hàng</span>
                    </Link>
                    <Link
                      href={`/inventory?tab=movements&location_id=${encodeURIComponent(detail.location_id)}`}
                      className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-3 text-xs font-semibold text-on-surface hover:bg-neutral"
                    >
                      <Boxes className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                      <span>Xem sổ kho</span>
                    </Link>
                    {detail.publish_status === "PUBLISHED" ? (
                      <Link
                        href="/dashboard"
                        className="inline-flex h-8 items-center gap-1.5 rounded-lg bg-primary px-3 text-xs font-semibold text-white hover:bg-primary-hover"
                      >
                        <span>Mở Tổng quan</span>
                        <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </Link>
                    ) : canOperate ? (
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={actionBusy !== null}
                        onClick={() => void handlePublishRetry()}
                      >
                        <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Đồng bộ Tổng quan</span>
                      </Button>
                    ) : null}
                  </div>
                </div>
              ) : null}

              {/* Lines Table */}
              <div className="space-y-2">
                <h3 className="text-sm font-semibold text-on-surface">
                  Chi tiết dòng hàng ({detail.lines.length})
                </h3>
                <div className="overflow-x-auto rounded-xl border border-border">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead className="bg-neutral font-semibold text-text-secondary">
                      <tr className="border-b border-border">
                        <th className="px-3 py-2.5">Mặt hàng &amp; nguồn giá</th>
                        <th className="px-2.5 py-2.5 text-right">Số lượng bán / xuất</th>
                        <th className="px-2.5 py-2.5 text-right">Đơn giá</th>
                        <th className="px-2.5 py-2.5 text-right">Giảm giá</th>
                        <th className="px-3 py-2.5 text-right">Doanh thu thuần</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border bg-surface">
                      {detail.lines.map((line) => {
                        const discSum =
                          BigInt(line.line_discount_amount) +
                          BigInt(line.allocated_order_discount_amount);
                        return (
                          <tr key={line.line_id}>
                            <td className="px-3 py-2.5">
                              <div className="flex items-start gap-2.5">
                                {line.thumbnail_url ? (
                                  /* eslint-disable-next-line @next/next/no-img-element */
                                  <img
                                    src={line.thumbnail_url}
                                    alt={line.product_name_snapshot}
                                    loading="lazy"
                                    className="h-8 w-8 shrink-0 rounded-md border border-border object-cover bg-neutral"
                                  />
                                ) : null}
                                <div className="min-w-0">
                                  <p className="font-medium text-on-surface">
                                    {line.product_name_snapshot}
                                  </p>
                                  <p className="text-[11px] text-text-muted">
                                    {line.product_code ? (
                                      <>
                                        <span className="font-mono font-semibold text-primary">
                                          {line.product_code}
                                        </span>
                                        {" · "}
                                      </>
                                    ) : null}
                                    {getPriceSourceLabel(line.price_source_snapshot)}
                                    {line.applied_price_list_name_snapshot
                                      ? ` (${line.applied_price_list_name_snapshot})`
                                      : ""}
                                  </p>
                                  <p className="mt-0.5 text-[11px] text-text-secondary">
                                    {detail.status === "CONFIRMED"
                                      ? `${getCostBasisAtIssueLabel(line.cost_basis_status_at_issue)}${
                                          line.verified_unit_cost_at_issue
                                            ? ` (${formatDecimalVnd(Math.round(Number(line.verified_unit_cost_at_issue)).toString())}/${line.base_stock_unit_snapshot})`
                                            : ""
                                        }`
                                      : `Tồn khả dụng hiện tại: ${formatNumberVi(line.current_sellable_base_qty ?? 0)} ${line.base_stock_unit_snapshot}`}
                                  </p>
                                </div>
                              </div>
                            </td>
                            <td className="px-2.5 py-2.5 text-right tabular-nums whitespace-nowrap">
                              <p className="font-medium text-on-surface">
                                {formatNumberVi(line.quantity_sold)} {line.selling_unit_snapshot}
                              </p>
                              <p className="text-[11px] text-text-muted">
                                Xuất: {formatNumberVi(line.issued_base_qty)} {line.base_stock_unit_snapshot}
                              </p>
                            </td>
                            <td className="px-2.5 py-2.5 text-right tabular-nums whitespace-nowrap">
                              {formatDecimalVnd(line.unit_price_snapshot, detail.currency)}
                            </td>
                            <td className="px-2.5 py-2.5 text-right text-text-secondary tabular-nums whitespace-nowrap">
                              {discSum > BigInt(0)
                                ? `-${formatDecimalVnd(discSum.toString(), detail.currency)}`
                                : "0 ₫"}
                            </td>
                            <td className="px-3 py-2.5 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                              {formatDecimalVnd(line.line_net_revenue_amount, detail.currency)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>

              {/* Totals Summary */}
              <div className="space-y-1.5 rounded-xl border border-border bg-neutral/70 p-4 text-xs">
                <div className="flex justify-between">
                  <span className="text-text-secondary">Tạm tính tiền hàng:</span>
                  <span className="tabular-nums">
                    {formatDecimalVnd(detail.subtotal_amount, detail.currency)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-text-secondary">Tổng chiết khấu (dòng + đơn):</span>
                  <span className="tabular-nums">
                    -{formatDecimalVnd(detail.total_discount_amount, detail.currency)}
                  </span>
                </div>
                <div className="flex justify-between font-semibold">
                  <span>Doanh thu thuần (ghi nhận báo cáo):</span>
                  <span className="tabular-nums">
                    {formatDecimalVnd(detail.net_revenue_amount, detail.currency)}
                  </span>
                </div>
                <div className="flex justify-between">
                  <span className="text-text-secondary">
                    Thuế GTGT ({detail.tax_mode === "VAT_EXCLUSIVE" ? `${detail.tax_rate_pct}%` : "0%"}):
                  </span>
                  <span className="tabular-nums">
                    {formatDecimalVnd(detail.tax_amount, detail.currency)}
                  </span>
                </div>
                <div className="flex justify-between border-t border-border pt-2 text-sm font-bold text-on-surface">
                  <span>Tổng thanh toán:</span>
                  <span className="tabular-nums">
                    {formatDecimalVnd(detail.grand_total_amount, detail.currency)}
                  </span>
                </div>
              </div>

              {detail.cancel_reason ? (
                <div className="rounded-xl border border-border bg-neutral p-3 text-xs text-text-secondary">
                  <span className="font-semibold text-on-surface">Lý do hủy đơn nháp:</span>{" "}
                  {detail.cancel_reason}
                </div>
              ) : null}

              {/* Event Timeline */}
              <div className="space-y-2">
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-on-surface">
                  <Clock className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>Nhật ký chứng từ ({detail.events.length})</span>
                </h3>
                <div className="space-y-2">
                  {detail.events.map((ev) => (
                    <div
                      key={ev.event_id}
                      className="rounded-lg border border-border bg-surface p-3 text-xs"
                    >
                      <p className="font-medium text-on-surface">{ev.summary_vi}</p>
                      <p className="mt-1 text-[11px] text-text-muted tabular-nums">
                        {ev.actor_display_name} · {formatDateTimeVi(ev.created_at)}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
