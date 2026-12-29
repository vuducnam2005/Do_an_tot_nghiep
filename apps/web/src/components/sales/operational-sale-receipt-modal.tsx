"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Printer,
  RefreshCw,
  Store,
  X,
} from "lucide-react";
import {
  formatDecimalVnd,
  getManualPaymentMethodLabel,
  getSaleCollectionMeta,
  getOperationalSaleStatusMeta,
  getPriceSourceLabel,
} from "@/components/sales/sales-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchOperationalSaleReceipt } from "@/lib/api/client";
import {
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { OperationalSaleReceiptResponse } from "@/types/sales";

interface OperationalSaleReceiptModalProps {
  saleId: string | null;
  onClose: () => void;
}

export function OperationalSaleReceiptModal({
  saleId,
  onClose,
}: OperationalSaleReceiptModalProps) {
  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [receipt, setReceipt] = useState<OperationalSaleReceiptResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const closeBtnRef = useRef<HTMLButtonElement | null>(null);

  const loadReceipt = useCallback(async (targetId: string, signal?: AbortSignal) => {
    setStatus("loading");
    setErrorMsg("");
    try {
      const res = await fetchOperationalSaleReceipt(targetId, signal);
      setReceipt(res);
      setStatus("success");
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setErrorMsg(
        formatUserFacingError(
          error,
          "Không thể tải dữ liệu hóa đơn bán lẻ. Vui lòng thử lại.",
        ),
      );
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    if (!saleId) {
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      closeBtnRef.current?.focus();
      void loadReceipt(saleId, controller.signal);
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
      controller.abort();
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [saleId, loadReceipt, onClose]);

  if (!saleId) {
    return null;
  }

  const handlePrint = () => {
    if (typeof window !== "undefined") {
      window.print();
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-3 sm:p-6 print:static print:block print:p-0"
      role="dialog"
      aria-modal="true"
      aria-labelledby="operational-receipt-title"
      data-testid="operational-receipt-modal"
    >
      <div
        className="fixed inset-0 bg-navy-900/55 backdrop-blur-[1px] print:hidden"
        onClick={onClose}
      />
      <div className="relative z-10 flex max-h-[92vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-2xl print:max-h-none print:max-w-none print:rounded-none print:border-0 print:shadow-none">
        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-neutral px-5 py-3.5 print:hidden">
          <div className="min-w-0">
            <p className="text-xs font-medium text-text-muted">
              Xem trước &amp; in chứng từ bán hàng
            </p>
            <h2
              id="operational-receipt-title"
              className="truncate text-sm font-semibold text-on-surface"
            >
              {receipt ? `${receipt.document_title_vi} · ${receipt.sale_code}` : "Đang tải hóa đơn"}
            </h2>
          </div>
          <div className="flex items-center gap-2">
            {status === "success" && receipt ? (
              <Button
                type="button"
                variant="primary"
                size="sm"
                onClick={handlePrint}
                data-testid="operational-receipt-print-btn"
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
              aria-label="Đóng cửa sổ in hóa đơn"
              onClick={onClose}
              data-testid="operational-receipt-close-btn"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </Button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-5 sm:p-6 print:overflow-visible print:p-2">
          {status === "loading" ? (
            <div className="space-y-3" aria-label="Đang tải hóa đơn bán lẻ">
              <Skeleton className="h-20 w-full rounded-xl" />
              <Skeleton className="h-44 w-full rounded-xl" />
              <Skeleton className="h-28 w-full rounded-xl" />
            </div>
          ) : status === "error" ? (
            <div
              role="alert"
              className="rounded-xl border border-danger-border bg-danger-bg p-4 text-sm text-danger-text"
            >
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                <div className="space-y-2">
                  <p className="font-semibold">Không thể hiển thị hóa đơn</p>
                  <p className="text-xs">{errorMsg}</p>
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => void loadReceipt(saleId)}
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Thử lại</span>
                  </Button>
                </div>
              </div>
            </div>
          ) : receipt ? (
            <div
              className="space-y-5 rounded-xl border border-border bg-white p-5 text-on-surface print:border-0 print:p-0"
              data-testid="operational-receipt-body"
            >
              {/* Store & Receipt Header */}
              <div className="border-b border-dashed border-border-strong pb-4 text-center">
                <p className="text-xs font-semibold tracking-wide text-text-secondary uppercase">
                  {receipt.business_name}
                </p>
                <p className="mt-0.5 inline-flex items-center justify-center gap-1.5 text-sm font-semibold text-on-surface">
                  <Store className="h-4 w-4 text-primary print:hidden" aria-hidden="true" />
                  <span>
                    {receipt.location_name} ({receipt.location_code})
                  </span>
                </p>
                {receipt.location_address ? (
                  <p className="mt-0.5 text-xs text-text-muted">
                    {receipt.location_address}
                  </p>
                ) : null}

                <h3 className="mt-3 text-base font-bold text-on-surface">
                  {receipt.document_title_vi}
                </h3>
                <div className="mt-2 flex flex-wrap items-center justify-center gap-2 print:hidden">
                  <Badge variant={getOperationalSaleStatusMeta(receipt.status).variant}>
                    {getOperationalSaleStatusMeta(receipt.status).label}
                  </Badge>
                  <Badge variant={getSaleCollectionMeta(receipt).variant}>
                    {getSaleCollectionMeta(receipt).label}
                  </Badge>
                </div>
              </div>

              {/* Metadata Grid */}
              <div className="grid grid-cols-1 gap-2 text-xs sm:grid-cols-2">
                <div className="space-y-1">
                  <p>
                    <span className="text-text-muted">Số chứng từ:</span>{" "}
                    <strong className="font-mono text-on-surface">{receipt.sale_code}</strong>
                  </p>
                  <p>
                    <span className="text-text-muted">Ngày bán:</span>{" "}
                    <strong className="tabular-nums">{formatDateVi(receipt.sale_date)}</strong>
                  </p>
                  <p>
                    <span className="text-text-muted">Thu ngân / Người lập:</span>{" "}
                    <strong>{receipt.cashier_display_name}</strong>
                  </p>
                </div>
                <div className="space-y-1 sm:text-right">
                  <p>
                    <span className="text-text-muted">Khách hàng:</span>{" "}
                    <strong>{receipt.customer_display_label}</strong>
                  </p>
                  {receipt.external_campaign_code ? (
                    <p>
                      <span className="text-text-muted">Mã chương trình ưu đãi:</span>{" "}
                      <strong className="font-mono">{receipt.external_campaign_code}</strong>
                    </p>
                  ) : null}
                  <p className="tabular-nums">
                    <span className="text-text-muted">Thời điểm in:</span>{" "}
                    <span>{formatDateTimeVi(receipt.printed_at)}</span>
                  </p>
                </div>
              </div>

              {/* Line Items Table */}
              <div className="overflow-x-auto rounded-lg border border-border">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="bg-neutral font-semibold text-text-secondary">
                    <tr className="border-b border-border">
                      <th scope="col" className="px-3 py-2">
                        Mặt hàng
                      </th>
                      <th scope="col" className="px-2.5 py-2 text-right">
                        Số lượng bán
                      </th>
                      <th scope="col" className="px-2.5 py-2 text-right">
                        Đơn giá
                      </th>
                      <th scope="col" className="px-2.5 py-2 text-right">
                        Giảm giá
                      </th>
                      <th scope="col" className="px-3 py-2 text-right">
                        Thành tiền thuần
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {receipt.lines.map((line) => {
                      const totalLineDisc =
                        BigInt(line.line_discount_amount) +
                        BigInt(line.allocated_order_discount_amount);
                      return (
                        <tr key={line.line_id}>
                          <td className="px-3 py-2">
                            <p className="font-medium text-on-surface">
                              {line.product_name_snapshot}
                            </p>
                            <p className="text-[11px] text-text-muted">
                              {line.product_code ? (
                                <>
                                  <span className="font-mono font-semibold text-on-surface">
                                    {line.product_code}
                                  </span>
                                  {" · "}
                                </>
                              ) : null}
                              {getPriceSourceLabel(line.price_source_snapshot)}
                            </p>
                          </td>
                          <td className="px-2.5 py-2 text-right font-medium tabular-nums whitespace-nowrap">
                            {formatNumberVi(line.quantity_sold)} {line.selling_unit_snapshot}
                            {line.unit_conversion_factor_snapshot > 1 ? (
                              <span className="block text-[11px] font-normal text-text-secondary">
                                = {formatNumberVi(line.issued_base_qty)} {line.base_stock_unit_snapshot}
                              </span>
                            ) : null}
                          </td>
                          <td className="px-2.5 py-2 text-right tabular-nums whitespace-nowrap">
                            {formatDecimalVnd(line.unit_price_snapshot, receipt.currency)}
                          </td>
                          <td className="px-2.5 py-2 text-right text-text-secondary tabular-nums whitespace-nowrap">
                            {totalLineDisc > BigInt(0)
                              ? `-${formatDecimalVnd(totalLineDisc.toString(), receipt.currency)}`
                              : "0 ₫"}
                          </td>
                          <td className="px-3 py-2 text-right font-semibold tabular-nums whitespace-nowrap">
                            {formatDecimalVnd(line.line_net_revenue_amount, receipt.currency)}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {/* Financial Breakdown */}
              <div className="space-y-1.5 rounded-xl border border-border bg-neutral/60 p-4 text-xs">
                <div className="flex items-center justify-between">
                  <span className="text-text-secondary">Tổng tiền hàng (trước giảm):</span>
                  <span className="font-medium tabular-nums">
                    {formatDecimalVnd(receipt.subtotal_amount, receipt.currency)}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-text-secondary">Chiết khấu dòng hàng:</span>
                  <span className="tabular-nums">
                    -{formatDecimalVnd(receipt.line_discount_total_amount, receipt.currency)}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-text-secondary">Chiết khấu toàn đơn:</span>
                  <span className="tabular-nums">
                    -{formatDecimalVnd(receipt.order_discount_amount, receipt.currency)}
                  </span>
                </div>
                <div className="flex items-center justify-between border-t border-border pt-1.5 font-semibold">
                  <span>Doanh thu thuần (trước thuế GTGT):</span>
                  <span className="tabular-nums">
                    {formatDecimalVnd(receipt.net_revenue_amount, receipt.currency)}
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-text-secondary">
                    Thuế GTGT ({receipt.tax_mode === "VAT_EXCLUSIVE" ? `${receipt.tax_rate_pct}%` : "0%"}):
                  </span>
                  <span className="tabular-nums">
                    {formatDecimalVnd(receipt.tax_amount, receipt.currency)}
                  </span>
                </div>
                <div className="flex items-center justify-between border-t border-border-strong pt-2 text-sm font-bold text-on-surface">
                  <span>TỔNG THANH TOÁN:</span>
                  <span className="tabular-nums" data-testid="receipt-grand-total">
                    {formatDecimalVnd(receipt.grand_total_amount, receipt.currency)}
                  </span>
                </div>

                <div className="mt-2 border-t border-dashed border-border pt-2 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-text-secondary">Phương thức thanh toán:</span>
                    <span className="font-medium">
                      {getManualPaymentMethodLabel(receipt.payment_method)} ·{" "}
                      {getSaleCollectionMeta(receipt).label}
                    </span>
                  </div>
                  {receipt.outstanding_amount !== "0" ? (
                    <>
                      <div className="mt-1 flex items-center justify-between">
                        <span className="text-text-secondary">Đã thu:</span>
                        <span className="tabular-nums">{formatDecimalVnd(receipt.collected_amount, receipt.currency)}</span>
                      </div>
                      <div className="mt-1 flex items-center justify-between font-semibold" data-testid="receipt-outstanding">
                        <span>Khách còn nợ:</span>
                        <span className="tabular-nums">{formatDecimalVnd(receipt.outstanding_amount, receipt.currency)}</span>
                      </div>
                    </>
                  ) : null}
                  {receipt.cash_received_amount !== null ? (
                    <div className="mt-1 flex items-center justify-between">
                      <span className="text-text-secondary">Tiền mặt khách đưa:</span>
                      <span className="tabular-nums">
                        {formatDecimalVnd(receipt.cash_received_amount, receipt.currency)}
                      </span>
                    </div>
                  ) : null}
                  {receipt.change_due_amount !== null ? (
                    <div className="mt-1 flex items-center justify-between font-semibold text-secondary">
                      <span>Tiền thừa trả khách:</span>
                      <span className="tabular-nums">
                        {formatDecimalVnd(receipt.change_due_amount, receipt.currency)}
                      </span>
                    </div>
                  ) : null}
                  {receipt.manual_payment_ref ? (
                    <div className="mt-1 flex items-center justify-between">
                      <span className="text-text-secondary">Mã tham chiếu thu tiền:</span>
                      <span className="font-mono">{receipt.manual_payment_ref}</span>
                    </div>
                  ) : null}
                </div>
              </div>

              {/* Stock & Manual Payment Footnotes */}
              <div className="space-y-1.5 border-t border-border pt-3 text-[11px] text-text-secondary">
                <p className="flex items-center gap-1.5 font-medium text-on-surface">
                  <CheckCircle2
                    className="h-3.5 w-3.5 shrink-0 text-secondary print:hidden"
                    aria-hidden="true"
                  />
                  <span>{receipt.stock_issue_summary_vi}</span>
                </p>
                <p className="text-text-muted">{receipt.payment_disclaimer_vi}</p>
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
