"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Boxes,
  CheckCircle2,
  ExternalLink,
  RefreshCw,
  RotateCcw,
  Store,
  X,
} from "lucide-react";
import {
  formatNullableVndOrUnknown,
  formatSignedVndString,
  getCustomerRefundMethodLabel,
  getCustomerRefundStatusMeta,
  getOriginalCostBasisMeta,
  getReturnConditionMeta,
  getReturnReasonCategoryLabel,
} from "@/components/finance/finance-helpers";
import { createClientActionKey } from "@/lib/utils";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchCustomerReturnDetail,
  updateCustomerReturnRefund,
} from "@/lib/api/client";
import {
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type {
  CustomerReturnDetailResponse,
  UpdateCustomerRefundRequestPayload,
} from "@/types/finance";

/** Hàng không quay lại kho: giá vốn đã xuất vẫn nằm trong giá vốn của đơn. */
function lostCostOf(line: CustomerReturnDetailResponse["lines"][number]): string | null {
  return line.item_condition === "NOT_RETURNED" ? line.original_line_cost_amount : line.damaged_return_cost_amount;
}

interface CustomerReturnDrawerProps {
  returnId: string | null;
  canOperateSales: boolean;
  onClose: () => void;
  onReturnUpdated: (detail: CustomerReturnDetailResponse) => void;
}

export function CustomerReturnDrawer({
  returnId,
  canOperateSales,
  onClose,
  onReturnUpdated,
}: CustomerReturnDrawerProps) {
  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [detail, setDetail] = useState<CustomerReturnDetailResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const [settleBusy, setSettleBusy] = useState(false);
  const [feedback, setFeedback] = useState<{
    tone: "success" | "danger";
    message: string;
  } | null>(null);

  const [settleMethod, setSettleMethod] =
    useState<NonNullable<UpdateCustomerRefundRequestPayload["refund_method"]>>(
      "CASH_MANUAL",
    );
  const [settleAmount, setSettleAmount] = useState("");
  const [settleRef, setSettleRef] = useState("");

  const closeBtnRef = useRef<HTMLButtonElement | null>(null);
  const settleIdemRef = useRef<string | null>(null);
  const onCloseRef = useRef(onClose);

  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  const loadDetail = useCallback(
    async (targetId: string, signal?: AbortSignal) => {
      setStatus("loading");
      setErrorMsg("");
      setFeedback(null);
      settleIdemRef.current = null;
      try {
        const res = await fetchCustomerReturnDetail(targetId, signal);
        setDetail(res);
        if (res.refund_method !== "NONE_UNPAID_ORDER" && res.refund_method !== "ONLINE_ORDER_REFUND") {
          setSettleMethod(res.refund_method);
        }
        setSettleAmount(res.refund_amount);
        setSettleRef(res.manual_refund_ref ?? "");
        setStatus("success");
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setErrorMsg(
          formatUserFacingError(
            error,
            "Không thể tải chi tiết phiếu khách trả hàng. Vui lòng thử lại.",
          ),
        );
        setStatus("error");
      }
    },
    [],
  );

  useEffect(() => {
    if (!returnId) {
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      closeBtnRef.current?.focus();
      void loadDetail(returnId, controller.signal);
    }, 0);

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onCloseRef.current();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [returnId, loadDetail]);

  if (!returnId) {
    return null;
  }

  const handleSettleRefund = async () => {
    if (!detail || !canOperateSales || settleBusy) {
      return;
    }
    if (!settleIdemRef.current) {
      settleIdemRef.current = createClientActionKey("settle_refund");
    }
    setSettleBusy(true);
    setFeedback(null);
    try {
      const updated = await updateCustomerReturnRefund(detail.return_id, {
        refund_status: "REFUNDED_MANUAL",
        refund_method: settleMethod,
        refund_amount: settleAmount.trim() || detail.refund_amount,
        manual_refund_ref: settleRef.trim() || null,
        idempotency_key: settleIdemRef.current,
      });
      setDetail(updated);
      setFeedback({
        tone: "success",
        message: `Đã xác nhận hoàn tiền thủ công ${formatSignedVndString(updated.refund_amount)} cho phiếu ${updated.return_code}.`,
      });
      onReturnUpdated(updated);
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể cập nhật trạng thái hoàn tiền thủ công.",
        ),
      });
    } finally {
      setSettleBusy(false);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-labelledby="customer-return-drawer-title"
      data-testid="customer-return-drawer"
    >
      <div
        className="fixed inset-0 bg-navy-900/50 backdrop-blur-[1px]"
        onClick={onClose}
      />
      <div className="relative z-10 flex h-full w-full max-w-2xl flex-col border-l border-border bg-surface shadow-2xl">
        <div className="flex items-center justify-between gap-3 border-b border-border bg-neutral px-5 py-4">
          <div className="min-w-0">
            <p className="text-xs font-medium text-text-muted">
              Phiếu khách trả hàng &amp; đối soát giá vốn lịch sử
            </p>
            <h2
              id="customer-return-drawer-title"
              className="truncate font-mono text-base font-semibold text-on-surface"
            >
              {detail ? detail.return_code : returnId}
            </h2>
          </div>
          <Button
            ref={closeBtnRef}
            type="button"
            variant="outline"
            size="icon"
            aria-label="Đóng chi tiết phiếu trả hàng"
            onClick={onClose}
            data-testid="customer-return-drawer-close"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {status === "loading" ? (
            <div className="space-y-4" aria-label="Đang tải phiếu trả hàng">
              <Skeleton className="h-24 w-full rounded-xl" />
              <Skeleton className="h-44 w-full rounded-xl" />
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
                  <p className="font-semibold">Không thể tải phiếu trả hàng</p>
                  <p className="text-xs">{errorMsg}</p>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => void loadDetail(returnId)}
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Thử lại</span>
                  </Button>
                </div>
              </div>
            </div>
          ) : detail ? (
            <>
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant="teal" className="whitespace-nowrap">
                  <RotateCcw className="h-3 w-3" aria-hidden="true" />
                  <span>Đã ghi sổ hoàn trả</span>
                </Badge>
                <Badge
                  variant={getCustomerRefundStatusMeta(detail.refund_status).variant}
                  className="whitespace-nowrap"
                >
                  {getCustomerRefundStatusMeta(detail.refund_status).label}
                </Badge>
                {detail.has_unverified_cost_lines ? (
                  <Badge variant="warning" className="whitespace-nowrap">
                    Có dòng chưa rõ giá vốn mở sổ
                  </Badge>
                ) : (
                  <Badge variant="success" className="whitespace-nowrap">
                    Đảo đúng giá vốn xuất bán gốc
                  </Badge>
                )}
              </div>

              {feedback ? (
                <div
                  role="alert"
                  className={
                    feedback.tone === "success"
                      ? "rounded-xl border border-success-border bg-success-bg p-3.5 text-xs text-success-text"
                      : "rounded-xl border border-danger-border bg-danger-bg p-3.5 text-xs text-danger-text"
                  }
                  data-testid="return-drawer-feedback"
                >
                  {feedback.message}
                </div>
              ) : null}

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-border bg-neutral p-3.5 text-xs">
                  <div className="flex items-center gap-1.5 text-text-muted">
                    <Store className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    <span>Cửa hàng &amp; hóa đơn gốc</span>
                  </div>
                  <p className="mt-1 text-sm font-semibold text-on-surface">
                    {detail.location_name} ({detail.location_code})
                  </p>
                  <p className="mt-0.5 text-text-secondary">
                    {detail.sale_origin === "ONLINE" ? "Đơn trực tuyến gốc" : "Hóa đơn gốc"}:{" "}
                    <Link
                      href={
                        detail.sale_origin === "ONLINE"
                          ? `/website-admin?order_id=${encodeURIComponent(detail.online_order_id ?? "")}`
                          : `/sales?tab=operational&sale_id=${encodeURIComponent(detail.sale_id ?? "")}`
                      }
                      className="font-mono font-semibold text-primary hover:underline"
                      data-testid="return-drawer-sale-link"
                    >
                      {detail.sale_code}
                    </Link>{" "}
                    ({formatDateVi(detail.sale_date)})
                  </p>
                  <p className="mt-0.5 text-text-secondary">
                    Ngày trả: {formatDateVi(detail.return_date)} · Khách:{" "}
                    {detail.customer_display_label}
                  </p>
                </div>

                <div className="rounded-xl border border-navy-800 bg-navy-900 p-3.5 text-xs text-white">
                  <span className="text-on-navy-muted">
                    {detail.sale_origin === "ONLINE"
                      ? "Hoàn tiền xử lý trong đơn trực tuyến"
                      : "Hoàn tiền thủ công (không kết nối ngân hàng tự động)"}
                  </span>
                  <p
                    className="mt-1 text-lg font-bold tabular-nums whitespace-nowrap"
                    data-testid="return-drawer-refund-amount"
                  >
                    {formatSignedVndString(detail.refund_amount)}
                  </p>
                  <p className="mt-0.5 text-on-navy-muted tabular-nums">
                    Trần tối đa:{" "}
                    <span className="whitespace-nowrap">
                      {formatSignedVndString(detail.max_refundable_amount)}
                    </span>{" "}
                    · {getCustomerRefundMethodLabel(detail.refund_method)}
                  </p>
                </div>

                <div className="rounded-xl border border-border bg-neutral p-3.5 text-xs">
                  <span className="text-text-muted">Doanh thu &amp; thuế đảo giảm</span>
                  <p className="mt-1 text-sm font-semibold text-on-surface tabular-nums whitespace-nowrap">
                    -{formatSignedVndString(detail.reversed_net_revenue_amount)}
                  </p>
                  <p className="mt-0.5 text-text-secondary tabular-nums whitespace-nowrap">
                    Thuế GTGT đảo giảm: -{formatSignedVndString(detail.reversed_tax_amount)}
                  </p>
                </div>

                <div className="rounded-xl border border-border bg-neutral p-3.5 text-xs">
                  <span className="text-text-muted">Tác động tồn kho &amp; giá vốn gốc</span>
                  <p className="mt-1 text-sm font-semibold text-on-surface tabular-nums">
                    Nhập lại {formatNumberVi(detail.total_restocked_base_qty)} · Hủy hỏng{" "}
                    {formatNumberVi(detail.total_damaged_base_qty)}
                    {detail.total_not_returned_base_qty > 0
                      ? ` · Không nhận lại ${formatNumberVi(detail.total_not_returned_base_qty)}`
                      : ""}{" "}
                    đơn vị
                  </p>
                  <p className="mt-0.5 text-text-secondary tabular-nums">
                    Đảo giá vốn nhập kho:{" "}
                    {formatNullableVndOrUnknown(
                      detail.verified_restocked_cogs_reversed_amount,
                      "Chưa rõ giá vốn",
                    )}
                  </p>
                </div>
              </div>

              <div className="rounded-xl border border-border bg-neutral/60 p-3.5 text-xs">
                <p className="font-semibold text-on-surface">
                  Nhóm lý do: {getReturnReasonCategoryLabel(detail.return_reason_category)}
                </p>
                <p className="mt-1 text-text-secondary">{detail.return_reason}</p>
                {detail.note ? (
                  <p className="mt-1 italic text-text-muted">Ghi chú: {detail.note}</p>
                ) : null}
              </div>

              {detail.refund_status === "PENDING_MANUAL" && canOperateSales ? (
                <div
                  className="space-y-3 rounded-xl border border-primary/35 bg-primary-soft/25 p-4 text-xs"
                  data-testid="return-drawer-settle-box"
                >
                  <div>
                    <p className="font-semibold text-on-surface">
                      Xác nhận chi hoàn tiền thủ công tại quầy
                    </p>
                    <p className="mt-0.5 text-text-secondary">
                      Chỉ ghi nhận bút toán hoàn tiền thủ công trong giới hạn trần hoàn tối đa (
                      {formatSignedVndString(detail.max_refundable_amount)}).
                    </p>
                  </div>
                  <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                        Phương thức hoàn
                      </label>
                      <select
                        value={settleMethod}
                        onChange={(e) =>
                          setSettleMethod(
                            e.target.value as NonNullable<
                              UpdateCustomerRefundRequestPayload["refund_method"]
                            >,
                          )
                        }
                        className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                      >
                        <option value="CASH_MANUAL">Tiền mặt tại quầy</option>
                        <option value="BANK_TRANSFER_MANUAL">Chuyển khoản thủ công</option>
                        <option value="CARD_POS_MANUAL">Máy quẹt thẻ thủ công</option>
                        <option value="EWALLET_MANUAL">Ví điện tử thủ công</option>
                        <option value="STORE_CREDIT_MANUAL">Phiếu mua hàng cấn trừ</option>
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                        Số tiền hoàn (VND)
                      </label>
                      <input
                        type="number"
                        min={0}
                        step={1000}
                        value={settleAmount}
                        onChange={(e) => setSettleAmount(e.target.value)}
                        className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums"
                        data-testid="return-drawer-settle-amount"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                        Mã chứng từ chi (tùy chọn)
                      </label>
                      <input
                        type="text"
                        maxLength={120}
                        value={settleRef}
                        onChange={(e) => setSettleRef(e.target.value)}
                        placeholder="VD: CHI-QUAY-01"
                        className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                        data-testid="return-drawer-settle-ref"
                      />
                    </div>
                  </div>
                  <div className="flex justify-end">
                    <Button
                      type="button"
                      size="sm"
                      disabled={settleBusy}
                      onClick={() => void handleSettleRefund()}
                      data-testid="return-drawer-settle-btn"
                    >
                      <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                      <span>
                        {settleBusy ? "Đang xác nhận..." : "Xác nhận đã chi hoàn"}
                      </span>
                    </Button>
                  </div>
                </div>
              ) : null}

              <div className="space-y-2">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-on-surface">
                    Chi tiết dòng hàng trả lại ({detail.lines.length})
                  </h3>
                  <Link
                    href={`/inventory?tab=movements&location_id=${encodeURIComponent(detail.location_id)}`}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline"
                  >
                    <Boxes className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Mở sổ cái kho</span>
                    <ExternalLink className="h-3 w-3" aria-hidden="true" />
                  </Link>
                </div>
                <div className="space-y-2.5">
                  {detail.lines.map((line) => {
                    const condMeta = getReturnConditionMeta(line.item_condition);
                    const costMeta = getOriginalCostBasisMeta(
                      line.original_cost_basis_status,
                    );
                    return (
                      <div
                        key={line.return_line_id}
                        className="rounded-xl border border-border bg-surface p-3.5 text-xs"
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div className="min-w-0">
                            <p className="font-semibold text-on-surface">
                              {line.product_name_snapshot}
                            </p>
                            <div className="mt-1 flex flex-wrap items-center gap-1.5">
                              <Badge variant={condMeta.variant} className="whitespace-nowrap">
                                {condMeta.shortLabel}
                              </Badge>
                              <Badge variant={costMeta.variant} className="whitespace-nowrap">
                                {costMeta.label}
                              </Badge>
                            </div>
                          </div>
                          <div className="text-right tabular-nums">
                            <p className="font-semibold text-on-surface">
                              Trả {formatNumberVi(line.return_quantity_sold)}{" "}
                              {line.selling_unit_snapshot} ({formatNumberVi(line.return_base_qty)}{" "}
                              {line.base_stock_unit_snapshot})
                            </p>
                            <p className="text-text-secondary">
                              Đảo doanh thu: -
                              {formatSignedVndString(line.reversed_net_revenue_amount)}
                            </p>
                          </div>
                        </div>

                        <div className="mt-2.5 grid grid-cols-1 gap-2 rounded-lg border border-border bg-neutral/60 p-2.5 text-[11px] sm:grid-cols-2">
                          <div>
                            <span className="text-text-muted">Đơn giá vốn gốc lúc xuất:</span>{" "}
                            <strong
                              className={
                                line.original_unit_cost_base
                                  ? "font-mono text-on-surface tabular-nums"
                                  : "text-text-muted"
                              }
                            >
                              {line.original_unit_cost_base
                                ? `${formatSignedVndString(line.original_unit_cost_base)}/${line.base_stock_unit_snapshot}`
                                : "Chưa đủ dữ liệu giá vốn"}
                            </strong>
                          </div>
                          <div>
                            {line.item_condition === "RESTOCKABLE" ? (
                              <>
                                <span className="text-text-muted">
                                  Giá vốn hoàn lại kho:
                                </span>{" "}
                                <strong
                                  className={
                                    line.restocked_cogs_reversed_amount
                                      ? "font-mono text-success-text tabular-nums"
                                      : "text-text-muted"
                                  }
                                >
                                  {formatNullableVndOrUnknown(
                                    line.restocked_cogs_reversed_amount,
                                    "Chưa đủ dữ liệu giá vốn",
                                  )}
                                </strong>
                              </>
                            ) : (
                              <>
                                <span className="text-text-muted">
                                  {line.item_condition === "NOT_RETURNED"
                                    ? "Giá vốn hàng không nhận lại (giữ trong giá vốn):"
                                    : "Giá vốn hàng hỏng (giữ trong giá vốn):"}
                                </span>{" "}
                                <strong
                                  className={
                                    lostCostOf(line)
                                      ? "font-mono text-danger-text tabular-nums"
                                      : "text-text-muted"
                                  }
                                >
                                  {formatNullableVndOrUnknown(
                                    lostCostOf(line),
                                    "Chưa đủ dữ liệu giá vốn",
                                  )}
                                </strong>
                              </>
                            )}
                          </div>
                        </div>
                        {line.line_note ? (
                          <p className="mt-1.5 text-[11px] text-text-muted">
                            Ghi chú dòng: {line.line_note}
                          </p>
                        ) : null}
                      </div>
                    );
                  })}
                </div>
              </div>

              <div className="rounded-xl border border-border bg-neutral/50 p-3 text-[11px] text-text-muted tabular-nums">
                Người lập: <strong className="text-on-surface">{detail.created_by_display_name}</strong>{" "}
                lúc {formatDateTimeVi(detail.created_at)}
                {detail.refunded_at
                  ? ` · Xác nhận hoàn tiền bởi ${detail.refunded_by_display_name ?? "Nhân viên"} lúc ${formatDateTimeVi(detail.refunded_at)}`
                  : ""}
                {detail.manual_refund_ref ? ` · Mã chứng từ: ${detail.manual_refund_ref}` : ""}
              </div>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
