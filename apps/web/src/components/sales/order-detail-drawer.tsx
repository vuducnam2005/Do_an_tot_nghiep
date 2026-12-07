"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Calendar,
  Package,
  RefreshCw,
  Store,
  X,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  formatDecimalVnd,
  getOrderOriginMeta,
} from "@/components/sales/sales-helpers";
import { fetchSalesOrderDetail } from "@/lib/api/client";
import {
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { SalesOrderDetailResponse } from "@/types/sales";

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
          "Không thể tải dữ liệu. Vui lòng thử lại.",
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

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end"
      role="dialog"
      aria-modal="true"
      aria-labelledby="order-detail-title"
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
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="rounded-xl border border-border bg-neutral p-3.5 text-xs">
                  <div className="flex items-center gap-1.5 text-text-muted">
                    <Calendar className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    <span>Ngày giao dịch</span>
                  </div>
                  <p className="mt-1 text-sm font-semibold text-on-surface tabular-nums">
                    {formatDateVi(detail.order_date)}
                  </p>
                </div>
                <div className="rounded-xl border border-border bg-neutral p-3.5 text-xs">
                  <div className="flex items-center gap-1.5 text-text-muted">
                    <Store className="h-3.5 w-3.5 text-secondary" aria-hidden="true" />
                    <span>Kênh bán</span>
                  </div>
                  <p className="mt-1 text-sm font-semibold text-on-surface">
                    {detail.channel}
                  </p>
                </div>
                <div className="rounded-xl border border-navy-800 bg-navy-900 p-3.5 text-xs text-white">
                  <span className="text-on-navy-muted">Tổng giá trị đơn</span>
                  <p className="mt-1 text-lg font-bold tabular-nums">
                    {formatDecimalVnd(detail.total_revenue, detail.currency)}
                  </p>
                </div>
                <div className="rounded-xl border border-border bg-neutral p-3.5 text-xs">
                  <div className="flex items-center gap-1.5 text-text-muted">
                    <Package className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                    <span>Quy mô dòng sản phẩm</span>
                  </div>
                  <p className="mt-1 text-sm font-semibold text-on-surface tabular-nums">
                    {formatNumberVi(detail.item_count)} mặt hàng ·{" "}
                    {formatNumberVi(detail.total_quantity)} đơn vị
                  </p>
                </div>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-surface px-4 py-3 text-xs text-text-secondary">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant={getOrderOriginMeta(detail.order_origin).variant}>
                    {getOrderOriginMeta(detail.order_origin).label}
                  </Badge>
                  <span className="tabular-nums">
                    Lưu lúc: {formatDateTimeVi(detail.created_at)}
                  </span>
                </div>
                {detail.operational_sale_id && onOpenOperationalSale ? (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    onClick={() => onOpenOperationalSale(detail.operational_sale_id!)}
                  >
                    <span>Mở chứng từ xuất kho &amp; hóa đơn</span>
                  </Button>
                ) : null}
              </div>

              <div className="space-y-2.5">
                <div className="flex items-center justify-between">
                  <h3 className="text-sm font-semibold text-on-surface">
                    Danh sách sản phẩm trong đơn ({detail.items.length})
                  </h3>
                  <Badge variant="neutral">{detail.currency}</Badge>
                </div>

                <div className="overflow-x-auto rounded-xl border border-border">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead className="bg-neutral font-semibold text-text-secondary">
                      <tr className="border-b border-border">
                        <th scope="col" className="py-2.5 px-3">
                          Sản phẩm
                        </th>
                        <th scope="col" className="py-2.5 px-3">
                          Danh mục
                        </th>
                        <th scope="col" className="py-2.5 px-3 text-right">
                          Số lượng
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
                            <p className="font-medium text-on-surface">
                              {item.product_name}
                            </p>
                            <p className="font-mono text-[11px] text-text-muted">
                              Mã sản phẩm: {item.product_id}
                            </p>
                          </td>
                          <td className="py-2.5 px-3 text-text-secondary">
                            {item.category}
                          </td>
                          <td className="py-2.5 px-3 text-right font-medium text-on-surface tabular-nums">
                            {formatNumberVi(item.quantity)}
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
