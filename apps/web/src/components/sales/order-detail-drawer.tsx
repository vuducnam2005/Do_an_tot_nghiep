"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowUpRight,
  Calendar,
  Info,
  Package,
  RefreshCw,
  Store,
  User,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  formatDecimalVnd,
  getOperationalPublishStatusMeta,
  getOrderOriginMeta,
  getSalesChannelLabel,
  getUnifiedOrderStatusMeta,
  getUnifiedPaymentStatusMeta,
  getUnifiedStockIssueMeta,
} from "@/components/sales/sales-helpers";
import { fetchSalesOrderDetail } from "@/lib/api/client";
import {
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type {
  OperationalPublishStatus,
  SalesOrderDetailResponse,
} from "@/types/sales";

interface OrderDetailDrawerProps {
  orderId: string | null;
  onClose: () => void;
  onOpenOperationalSale?: (saleId: string) => void;
}

export function OrderDetailDrawer({
  orderId,
  onClose,
  onOpenOperationalSale,
}: OrderDetailDrawerProps) {
  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [detail, setDetail] = useState<SalesOrderDetailResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const closeButtonRef = useRef<HTMLButtonElement | null>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);

  const loadOrder = useCallback(async (id: string, signal?: AbortSignal) => {
    setStatus("loading");
    setErrorMsg("");
    try {
      const response = await fetchSalesOrderDetail(id, signal);
      setDetail(response);
      setStatus("success");
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setErrorMsg(
        formatUserFacingError(
          error,
          "Không thể tải thông tin đơn hàng. Vui lòng thử lại.",
        ),
      );
      setStatus("error");
    }
  }, []);

  useEffect(() => {
    if (!orderId) {
      return;
    }
    previousFocusRef.current =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null;

    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      closeButtonRef.current?.focus();
      void loadOrder(orderId, controller.signal);
    }, 0);

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
      window.removeEventListener("keydown", handleKeyDown);
      previousFocusRef.current?.focus();
    };
  }, [orderId, loadOrder, onClose]);

  if (!orderId) {
    return null;
  }

  const originMeta = detail ? getOrderOriginMeta(detail.order_origin) : null;
  const orderStatusMeta = detail
    ? getUnifiedOrderStatusMeta(detail.order_status)
    : null;
  const payStatusMeta = detail
    ? getUnifiedPaymentStatusMeta(detail.payment_status)
    : null;
  const stockMeta = detail
    ? getUnifiedStockIssueMeta(detail.stock_issue_status)
    : null;
  const pubMeta =
    detail?.publish_status
      ? getOperationalPublishStatusMeta(
          detail.publish_status as OperationalPublishStatus,
        )
      : null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-labelledby="order-detail-title"
      data-testid="order-detail-drawer"
    >
      <div
        className="fixed inset-0 bg-navy-900/50 backdrop-blur-[1px]"
        onClick={onClose}
      />
      <div className="relative z-10 flex h-full w-full max-w-2xl flex-col border-l border-border bg-surface shadow-2xl">
        <div className="flex items-center justify-between gap-3 border-b border-border bg-neutral px-5 py-4">
          <div className="min-w-0">
            <p className="text-xs font-medium text-text-muted">Chi tiết đơn hàng</p>
            <h2
              id="order-detail-title"
              className="truncate font-mono text-base font-semibold text-on-surface"
            >
              {detail ? detail.external_order_id : orderId}
            </h2>
          </div>
          <Button
            ref={closeButtonRef}
            variant="outline"
            size="icon"
            aria-label="Đóng chi tiết đơn hàng"
            onClick={onClose}
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {status === "loading" ? (
            <div className="space-y-4" aria-label="Đang tải chi tiết đơn hàng">
              <div className="grid grid-cols-2 gap-3">
                <Skeleton className="h-20 rounded-xl" />
                <Skeleton className="h-20 rounded-xl" />
              </div>
              <Skeleton className="h-56 w-full rounded-xl" />
            </div>
          ) : status === "error" ? (
            <div
              role="alert"
              className="rounded-xl border border-danger-border bg-danger-bg p-4 text-sm text-danger-text"
            >
              <div className="flex items-start gap-2.5">
                <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
                <div className="space-y-2">
                  <p className="font-semibold">Không thể tải thông tin đơn hàng</p>
                  <p className="text-xs leading-relaxed">{errorMsg}</p>
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => void loadOrder(orderId)}
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Thử lại</span>
                  </Button>
                </div>
              </div>
            </div>
          ) : detail ? (
            <>
              {/* Separated Status Strip (Honest per Origin) */}
              <div className="flex flex-wrap items-center gap-2">
                {originMeta ? (
                  <Badge variant={originMeta.variant}>{originMeta.label}</Badge>
                ) : null}
                {detail.order_origin === "HISTORICAL_IMPORT" ? (
                  <Badge variant="neutral">Dữ liệu lịch sử đã ghi nhận</Badge>
                ) : (
                  <>
                    {orderStatusMeta ? (
                      <Badge variant={orderStatusMeta.variant}>
                        Đơn: {orderStatusMeta.label}
                      </Badge>
                    ) : null}
                    {payStatusMeta ? (
                      <Badge variant={payStatusMeta.variant}>
                        Thu tiền: {payStatusMeta.label}
                      </Badge>
                    ) : null}
                    {stockMeta ? (
                      <Badge variant={stockMeta.variant}>
                        Kho: {stockMeta.label}
                      </Badge>
                    ) : null}
                    {pubMeta ? (
                      <Badge variant={pubMeta.variant}>
                        Báo cáo: {pubMeta.label}
                      </Badge>
                    ) : null}
                  </>
                )}
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-border bg-neutral p-3.5 text-xs">
                  <div className="flex items-center gap-1.5 text-text-muted">
                    <Calendar className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    <span>Ngày giao dịch</span>
                  </div>
                  <p className="mt-1 text-sm font-semibold text-on-surface tabular-nums">
                    {formatDateVi(detail.order_date)}
                  </p>
                  <p className="mt-0.5 text-[11px] text-text-muted tabular-nums">
                    Lưu lúc: {formatDateTimeVi(detail.created_at)}
                  </p>
                </div>

                <div className="rounded-xl border border-border bg-neutral p-3.5 text-xs">
                  <div className="flex items-center gap-1.5 text-text-muted">
                    <Store className="h-3.5 w-3.5 text-secondary" aria-hidden="true" />
                    <span>Chi nhánh &amp; Kênh bán</span>
                  </div>
                  <p className="mt-1 text-sm font-semibold text-on-surface">
                    {detail.location_name || getSalesChannelLabel(detail.channel)}
                  </p>
                  <p className="mt-0.5 text-[11px] text-text-muted">
                    Kênh: {getSalesChannelLabel(detail.channel)}
                    {detail.branch_code ? ` · Mã CN: ${detail.branch_code}` : ""}
                  </p>
                </div>

                <div className="rounded-xl border border-navy-800 bg-navy-900 p-3.5 text-xs text-white">
                  <span className="text-on-navy-muted">Tổng giá trị đơn</span>
                  <p className="mt-1 text-lg font-bold tabular-nums">
                    {formatDecimalVnd(detail.total_revenue, detail.currency)}
                  </p>
                  <p className="mt-0.5 text-[11px] text-on-navy-muted tabular-nums">
                    {formatNumberVi(detail.item_count)} mặt hàng ·{" "}
                    {formatNumberVi(detail.total_quantity)} đơn vị
                  </p>
                </div>

                <div className="rounded-xl border border-border bg-neutral p-3.5 text-xs">
                  <div className="flex items-center gap-1.5 text-text-muted">
                    <User className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    <span>Khách hàng</span>
                  </div>
                  <p className="mt-1 text-sm font-semibold text-on-surface">
                    {detail.customer_name ||
                      (detail.order_origin === "HISTORICAL_IMPORT"
                        ? "Không lưu trong tệp lịch sử"
                        : "Khách lẻ")}
                  </p>
                  <p className="mt-0.5 text-[11px] text-text-muted">
                    Đơn vị tiền tệ: {detail.currency}
                  </p>
                </div>
              </div>

              {/* Action / Provenance Bar */}
              {detail.operational_sale_id && onOpenOperationalSale ? (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-primary/25 bg-primary-soft/30 px-4 py-3 text-xs">
                  <span className="text-on-surface">
                    Đơn phát sinh tại quầy có kèm chứng từ xuất kho và hóa đơn bán lẻ.
                  </span>
                  <Button
                    type="button"
                    variant="primary"
                    size="sm"
                    onClick={() => onOpenOperationalSale(detail.operational_sale_id!)}
                  >
                    <span>Mở chứng từ xuất kho &amp; hóa đơn</span>
                  </Button>
                </div>
              ) : detail.order_origin === "ONLINE_STOREFRONT" ? (
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-neutral px-4 py-3 text-xs">
                  <span className="text-text-secondary">
                    Đơn hàng đồng bộ từ cửa hàng trực tuyến. Quản lý giao vận và xác nhận thanh toán tại quản trị trang bán hàng.
                  </span>
                  <Link
                    href="/website-admin"
                    className="inline-flex h-8 items-center gap-1 rounded-lg border border-border-strong bg-surface px-3 text-xs font-semibold text-primary hover:bg-primary-soft"
                  >
                    <span>Mở quản trị trang bán hàng</span>
                    <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
                  </Link>
                </div>
              ) : (
                <div className="flex items-start gap-2 rounded-xl border border-border bg-neutral/80 px-4 py-3 text-xs text-text-secondary">
                  <Info className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
                  <span>
                    Giao dịch được nhập từ tệp lịch sử để phục vụ phân tích doanh thu — không có chứng từ xuất kho và không tự động trừ tồn kho hiện tại.
                  </span>
                </div>
              )}

              {/* Line Items with Thumbnails and SP Code */}
              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-on-surface">
                    Sản phẩm trong đơn ({detail.items.length})
                  </h3>
                  <span className="inline-flex items-center gap-1 text-xs text-text-muted">
                    <Package className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{formatNumberVi(detail.total_quantity)} đơn vị</span>
                  </span>
                </div>

                <div className="overflow-x-auto rounded-xl border border-border">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead className="bg-neutral font-semibold text-text-secondary">
                      <tr className="border-b border-border">
                        <th scope="col" className="py-2.5 px-3">
                          Sản phẩm
                        </th>
                        <th scope="col" className="py-2.5 px-3">
                          Nhóm hàng
                        </th>
                        <th scope="col" className="py-2.5 px-3 text-right">
                          SL
                        </th>
                        <th scope="col" className="py-2.5 px-3 text-right">
                          Đơn giá
                        </th>
                        <th scope="col" className="py-2.5 px-3 text-right">
                          Thành tiền
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border bg-surface">
                      {detail.items.map((item) => (
                        <tr key={`${item.product_id}-${item.source_row_number}`}>
                          <td className="py-2.5 px-3">
                            <div className="flex items-center gap-2.5">
                              {item.thumbnail_url ? (
                                /* eslint-disable-next-line @next/next/no-img-element */
                                <img
                                  src={item.thumbnail_url}
                                  alt={item.product_name}
                                  loading="lazy"
                                  className="h-9 w-9 shrink-0 rounded-lg border border-border object-cover bg-neutral"
                                />
                              ) : (
                                <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border border-border bg-neutral text-text-muted">
                                  <Package className="h-4 w-4" aria-hidden="true" />
                                </div>
                              )}
                              <div className="min-w-0">
                                <p className="font-medium text-on-surface">
                                  {item.product_name}
                                </p>
                                <p className="font-mono text-[11px] text-text-muted">
                                  {item.product_code ? (
                                    <>
                                      <span className="font-semibold text-primary">
                                        {item.product_code}
                                      </span>
                                      {" · "}
                                      <span>{item.product_id}</span>
                                    </>
                                  ) : (
                                    <>Mã SP: {item.product_id}</>
                                  )}
                                </p>
                              </div>
                            </div>
                          </td>
                          <td className="py-2.5 px-3 text-text-secondary">
                            {item.category}
                          </td>
                          <td className="py-2.5 px-3 text-right font-medium text-on-surface tabular-nums whitespace-nowrap">
                            {formatNumberVi(item.quantity)}
                            {item.unit ? ` ${item.unit}` : ""}
                          </td>
                          <td className="py-2.5 px-3 text-right text-text-secondary tabular-nums whitespace-nowrap">
                            {formatDecimalVnd(item.unit_price, detail.currency)}
                          </td>
                          <td className="py-2.5 px-3 text-right font-semibold text-on-surface tabular-nums whitespace-nowrap">
                            {formatDecimalVnd(item.line_revenue, detail.currency)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
