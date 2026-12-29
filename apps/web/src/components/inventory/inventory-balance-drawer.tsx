"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  History,
  RefreshCw,
  Truck,
  X,
} from "lucide-react";
import {
  formatSignedDeltaVi,
  getBalanceStockStatusMeta,
  getCostCoverageMeta,
  getDiscrepancyResolutionLabel,
  getMovementTypeMeta,
} from "@/components/inventory/inventory-helpers";
import { LotName } from "@/components/inventory/lot-parts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useDialogA11y } from "@/lib/a11y/use-dialog-a11y";
import { fetchInventoryLots, fetchStockBalanceDetail } from "@/lib/api/client";
import {
  formatDateTimeVi,
  formatCurrency,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { InventoryLotRecord, StockBalanceDetailResponse } from "@/types/inventory";

interface InventoryBalanceDrawerProps {
  locationId: string | null;
  productId: string | null;
  canViewCost?: boolean;
  onClose: () => void;
}

export function InventoryBalanceDrawer({
  locationId,
  productId,
  canViewCost = false,
  onClose,
}: InventoryBalanceDrawerProps) {
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [detail, setDetail] = useState<StockBalanceDetailResponse | null>(null);
  const [lots, setLots] = useState<InventoryLotRecord[] | null>(null);
  const [lotsError, setLotsError] = useState("");
  const drawerRef = useRef<HTMLDivElement | null>(null);
  const isOpen = Boolean(locationId && productId);
  useDialogA11y(isOpen, onClose, drawerRef);

  const loadDetail = useCallback(
    async (signal?: AbortSignal) => {
      if (!locationId || !productId) {
        return;
      }
      setLoading(true);
      setErrorMsg("");
      setLots(null);
      setLotsError("");
      fetchInventoryLots({ locationId, productId, pageSize: 50 }, signal)
        .then((res) => {
          if (!signal?.aborted) setLots(res.items);
        })
        .catch((error) => {
          if (!signal?.aborted) {
            setLotsError(formatUserFacingError(error, "Không thể tải danh sách lô."));
          }
        });
      try {
        const res = await fetchStockBalanceDetail(locationId, productId, signal);
        if (!signal?.aborted) {
          setDetail(res);
        }
      } catch (error) {
        if (!signal?.aborted) {
          setErrorMsg(
            formatUserFacingError(
              error,
              "Không thể tải chi tiết số dư sổ kho cho mặt hàng này.",
            ),
          );
        }
      } finally {
        if (!signal?.aborted) {
          setLoading(false);
        }
      }
    },
    [locationId, productId],
  );

  useEffect(() => {
    if (!locationId || !productId) {
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadDetail(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [loadDetail, locationId, productId]);

  useEffect(() => {
    if (!locationId || !productId) {
      return;
    }
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [locationId, productId, onClose]);

  if (!locationId || !productId) {
    return null;
  }

  const activeDetail =
    detail &&
    detail.balance.location_id === locationId &&
    detail.balance.external_product_id === productId
      ? detail
      : null;
  const bal = activeDetail?.balance;
  const stockMeta = bal ? getBalanceStockStatusMeta(bal.stock_status) : null;
  const costMeta = bal ? getCostCoverageMeta(bal.cost_coverage_status) : null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-slate-950/45 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-label="Chi tiết sổ kho mặt hàng"
      data-testid="inventory-balance-drawer"
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          onClose();
        }
      }}
    >
      <div
        ref={drawerRef}
        tabIndex={-1}
        className="flex h-full w-full max-w-2xl flex-col bg-surface shadow-xl focus:outline-none"
      >
        <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div className="min-w-0">
            <p className="text-xs font-medium text-text-muted">
              Chi tiết sổ kho theo đơn vị
            </p>
            <h2 className="mt-0.5 truncate text-lg font-bold text-on-surface">
              {bal ? bal.product_name : "Đang tải mặt hàng..."}
            </h2>
            {bal ? (
              <p className="mt-1 text-xs text-text-secondary">
                Mã sản phẩm:{" "}
                <span className="font-mono font-semibold text-primary">
                  {bal.product_code || bal.external_product_id}
                </span>{" "}
                · Đơn vị lưu kho:{" "}
                <span className="font-semibold text-on-surface">
                  {bal.location_name}
                </span>
              </p>
            ) : null}
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={onClose}
            aria-label="Đóng chi tiết số dư"
            data-testid="inventory-drawer-close-btn"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-5">
          {loading ? (
            <div className="space-y-3" aria-label="Đang tải chi tiết sổ kho">
              <Skeleton className="h-24 w-full rounded-xl" />
              <Skeleton className="h-32 w-full rounded-xl" />
              <Skeleton className="h-40 w-full rounded-xl" />
            </div>
          ) : errorMsg ? (
            <div
              role="alert"
              className="rounded-xl border border-danger-border bg-danger-bg/60 p-4 text-sm text-danger-text"
            >
              <p className="font-semibold">{errorMsg}</p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="mt-3"
                onClick={() => void loadDetail()}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          ) : activeDetail && bal ? (
            <>
              <div className="rounded-xl border border-border bg-surface-subtle/70 p-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-on-surface">
                    Cân đối phương trình tồn kho
                  </span>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {stockMeta ? (
                      <Badge variant={stockMeta.variant}>{stockMeta.label}</Badge>
                    ) : null}
                    {canViewCost && costMeta ? (
                      <Badge variant={costMeta.variant}>{costMeta.label}</Badge>
                    ) : null}
                    <Badge
                      variant={
                        activeDetail.equation_verified ? "success" : "danger"
                      }
                    >
                      {activeDetail.equation_verified
                        ? "Khớp phương trình sổ"
                        : "Cần rà soát đối soát"}
                    </Badge>
                  </div>
                </div>

                <div className="mt-3 grid grid-cols-2 gap-2.5 sm:grid-cols-3">
                  <div className="rounded-lg border border-border bg-surface p-2.5">
                    <p className="text-[11px] text-text-muted">Tồn tại chỗ</p>
                    <p className="mt-0.5 text-base font-bold text-on-surface tabular-nums">
                      {formatNumberVi(bal.on_hand_quantity)}
                    </p>
                    <p className="text-[10px] text-text-muted tabular-nums">
                      Mở sổ {formatNumberVi(bal.opening_quantity)} · Phát sinh{" "}
                      {formatSignedDeltaVi(bal.posted_movements_net)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-primary/30 bg-primary-soft/35 p-2.5">
                    <p className="text-[11px] text-primary">
                      Tồn khả dụng để bán
                    </p>
                    <p className="mt-0.5 text-base font-bold text-on-surface tabular-nums">
                      {formatNumberVi(bal.sellable_quantity)}
                    </p>
                    {bal.reserved_quantity > 0 ? (
                      <p className="text-[10px] text-text-secondary tabular-nums">
                        Đặt giữ {formatNumberVi(bal.reserved_quantity)}
                      </p>
                    ) : null}
                  </div>
                  <div className="rounded-lg border border-border bg-surface p-2.5">
                    <p className="text-[11px] text-text-muted">Đang cách ly</p>
                    <p className="mt-0.5 text-sm font-semibold text-on-surface tabular-nums">
                      {formatNumberVi(bal.quarantined_quantity ?? 0)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border bg-surface p-2.5">
                    <p className="text-[11px] text-text-muted">Đã hết hạn</p>
                    <p
                      className={`mt-0.5 text-sm font-semibold tabular-nums ${(bal.expired_quantity ?? 0) > 0 ? "text-danger-text" : "text-on-surface"}`}
                    >
                      {formatNumberVi(bal.expired_quantity ?? 0)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border bg-surface p-2.5">
                    <p className="text-[11px] text-text-muted">Đang chuyển (đến / đi)</p>
                    <p className="mt-0.5 text-sm font-semibold text-on-surface tabular-nums">
                      +{formatNumberVi(bal.inbound_in_transit_quantity)} / -
                      {formatNumberVi(bal.outbound_in_transit_quantity)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border bg-surface p-2.5">
                    <p className="text-[11px] text-text-muted">Chờ nhận đơn mua</p>
                    <p className="mt-0.5 text-sm font-semibold text-primary tabular-nums">
                      {formatNumberVi(bal.pending_po_inbound_quantity ?? 0)}
                    </p>
                  </div>
                  {canViewCost ? (
                    <div className="rounded-lg border border-border bg-surface p-2.5">
                      <p className="text-[11px] text-text-muted">Giá nhập gần nhất</p>
                      <p className="mt-0.5 text-sm font-semibold text-on-surface tabular-nums">
                        {bal.latest_verified_unit_cost !== null &&
                        bal.latest_verified_unit_cost !== undefined
                          ? formatCurrency(Number(bal.latest_verified_unit_cost), "VND")
                          : "Chưa có phiếu nhập"}
                      </p>
                    </div>
                  ) : null}
                  <div className="rounded-lg border border-border bg-surface p-2.5">
                    <p className="text-[11px] text-text-muted">
                      Ngưỡng cảnh báo
                    </p>
                    <p className="mt-0.5 text-sm font-semibold text-on-surface tabular-nums">
                      {bal.reorder_level !== null
                        ? formatNumberVi(bal.reorder_level)
                        : "Chưa đặt"}
                    </p>
                  </div>
                </div>

                {canViewCost &&
                bal.cost_coverage_status !== "FULL_VERIFIED" &&
                bal.cost_coverage_status !== "ZERO_ON_HAND" ? (
                  <div className="mt-3 flex items-start gap-2 rounded-lg border border-warning-border bg-warning-bg/50 px-3 py-2 text-xs text-warning-text">
                    <AlertTriangle
                      className="mt-0.5 h-3.5 w-3.5 shrink-0"
                      aria-hidden="true"
                    />
                    <span>
                      Phần tồn mở sổ đầu kỳ chưa có hóa đơn nhập mua xác thực nên chưa gắn giá vốn thực tế; không tự lấy giá danh mục hiện hành làm giá vốn lịch sử.
                    </span>
                  </div>
                ) : null}
              </div>

              <section aria-label="Lô hàng tại chi nhánh" data-testid="balance-drawer-lots">
                <h3 className="text-sm font-semibold text-on-surface">Lô hàng tại chi nhánh</h3>
                {lotsError ? (
                  <p role="alert" className="mt-2 text-xs text-danger-text">{lotsError}</p>
                ) : !lots ? (
                  <Skeleton className="mt-2 h-14 rounded-lg" />
                ) : (
                  <ul className="mt-2 divide-y divide-border rounded-lg border border-border bg-surface text-xs">
                    {lots.map((lot) => (
                      <li
                        key={lot.public_id}
                        className="flex flex-wrap items-center justify-between gap-2 px-3 py-2"
                      >
                        <LotName lot={{ ...lot, lot_id: lot.public_id }} />
                        <span className="text-text-secondary tabular-nums">
                          Còn {formatNumberVi(lot.remaining_quantity)}
                          {lot.quarantined_quantity > 0
                            ? ` · Cách ly ${formatNumberVi(lot.quarantined_quantity)}`
                            : ""}
                        </span>
                      </li>
                    ))}
                    {(bal.unlotted_quantity ?? 0) > 0 ? (
                      <li className="flex flex-wrap items-center justify-between gap-2 px-3 py-2">
                        <LotName lot={null} />
                        <span className="text-text-secondary tabular-nums">
                          Còn {formatNumberVi(bal.unlotted_quantity ?? 0)}
                        </span>
                      </li>
                    ) : null}
                    {lots.length === 0 && (bal.unlotted_quantity ?? 0) === 0 ? (
                      <li className="px-3 py-2 text-text-muted">Chi nhánh không còn hàng.</li>
                    ) : null}
                  </ul>
                )}
              </section>

              <section aria-label="Nhật ký phát sinh sổ cái">
                <div className="flex items-center justify-between gap-2">
                  <h3 className="flex items-center gap-1.5 text-sm font-semibold text-on-surface">
                    <History className="h-4 w-4 text-primary" aria-hidden="true" />
                    <span>
                      Nhật ký phát sinh gần nhất ({activeDetail.movements.length})
                    </span>
                  </h3>
                </div>
                {activeDetail.movements.length === 0 ? (
                  <p className="mt-2 rounded-lg border border-dashed border-border p-4 text-xs text-text-muted">
                    Chưa có dòng phát sinh nào cho mặt hàng tại địa điểm này.
                  </p>
                ) : (
                  <div className="mt-2 space-y-2">
                    {activeDetail.movements.map((mv) => {
                      const mvMeta = getMovementTypeMeta(mv.movement_type);
                      return (
                        <div
                          key={mv.ledger_entry_id}
                          className="rounded-lg border border-border bg-surface p-3 text-xs"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <Badge variant={mvMeta.variant}>{mvMeta.label}</Badge>
                              <span className="font-mono font-semibold text-on-surface">
                                {mv.reference_code}
                              </span>
                              {mv.reference_doc_type === "OPERATIONAL_SALE" ? (
                                <a
                                  href={`/sales?tab=operational&sale_id=${encodeURIComponent(mv.reference_doc_id)}`}
                                  className="text-[11px] font-semibold text-primary hover:underline"
                                >
                                  Xem hóa đơn
                                </a>
                              ) : mv.reference_doc_type === "CUSTOMER_RETURN" ? (
                                <a
                                  href={`/finance?tab=returns&return_id=${encodeURIComponent(mv.reference_doc_id)}`}
                                  className="text-[11px] font-semibold text-primary hover:underline"
                                >
                                  Xem phiếu trả hàng
                                </a>
                              ) : null}
                            </div>
                            <span className="font-mono font-bold text-on-surface tabular-nums">
                              {formatSignedDeltaVi(mv.quantity_delta)} (tồn sau:{" "}
                              {formatNumberVi(mv.quantity_after)})
                            </span>
                          </div>
                          <p className="mt-1.5 text-text-secondary">{mv.reason}</p>
                          {canViewCost && mv.unit_cost ? (
                            <p className="mt-1 font-mono text-[11px] font-medium text-secondary tabular-nums">
                              Đơn giá vốn: {formatCurrency(Number(mv.unit_cost), "VND")}
                            </p>
                          ) : null}
                          <div className="mt-1 flex flex-wrap items-center justify-between gap-2 text-[11px] text-text-muted">
                            <span>
                              {mv.actor_display_name ?? "Hệ thống"}
                              {mv.counterparty_location_name
                                ? ` · Đối ứng: ${mv.counterparty_location_name}`
                                : ""}
                            </span>
                            <span className="tabular-nums">
                              {formatDateTimeVi(mv.occurred_at)}
                            </span>
                          </div>
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>

              <section aria-label="Phiếu nhập mua nhà cung cấp liên kết">
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-on-surface">
                  <Truck className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>
                    Phiếu nhập mua nhà cung cấp (
                    {(activeDetail.purchase_receipts_linkage ?? []).length})
                  </span>
                </h3>
                {(activeDetail.purchase_receipts_linkage ?? []).length === 0 ? (
                  <p className="mt-2 rounded-lg border border-dashed border-border p-3 text-xs text-text-muted">
                    Chưa có phiếu nhập mua từ nhà cung cấp tại địa điểm này.
                  </p>
                ) : (
                  <div className="mt-2 space-y-2">
                    {(activeDetail.purchase_receipts_linkage ?? []).map((pr) => (
                      <div
                        key={pr.receipt_id}
                        className="rounded-lg border border-border bg-surface p-3 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-on-surface">
                            {pr.receipt_code} · từ {pr.po_code}
                          </span>
                          <Badge variant="success">
                            +{formatNumberVi(pr.accepted_base_qty)} thực nhận
                          </Badge>
                        </div>
                        <p className="mt-1 text-text-secondary">
                          {pr.supplier_name}
                          {canViewCost && pr.actual_unit_cost_base ? (
                            <>
                              {" "}· Đơn giá nhập thực tế:{" "}
                              <strong className="font-mono text-on-surface tabular-nums">
                                {formatCurrency(Number(pr.actual_unit_cost_base), "VND")}
                              </strong>
                            </>
                          ) : null}
                        </p>
                        <p className="mt-1 text-[11px] text-text-muted tabular-nums">
                          {formatDateTimeVi(pr.received_at)}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section aria-label="Phiếu nhận chuyển kho liên kết">
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-on-surface">
                  <Truck className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>
                    Phiếu nhận hàng liên kết ({activeDetail.receipts_linkage.length})
                  </span>
                </h3>
                {activeDetail.receipts_linkage.length === 0 ? (
                  <p className="mt-2 rounded-lg border border-dashed border-border p-3 text-xs text-text-muted">
                    Chưa có phiếu nhận điều chuyển liên kết tại kho này.
                  </p>
                ) : (
                  <div className="mt-2 space-y-2">
                    {activeDetail.receipts_linkage.map((rec) => (
                      <div
                        key={rec.receipt_id}
                        className="rounded-lg border border-border bg-surface p-3 text-xs"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-mono font-semibold text-on-surface">
                            {rec.receipt_code} · từ {rec.transfer_code}
                          </span>
                          <Badge variant="success">
                            +{formatNumberVi(rec.received_qty)} thực nhận
                          </Badge>
                        </div>
                        <p className="mt-1 text-text-secondary">
                          Xuất từ: {rec.source_location_name}
                          {rec.discrepancy_qty > 0
                            ? ` · Chênh lệch ${formatNumberVi(rec.discrepancy_qty)} (${getDiscrepancyResolutionLabel(rec.discrepancy_resolution)})`
                            : ""}
                        </p>
                        <p className="mt-1 text-[11px] text-text-muted tabular-nums">
                          {formatDateTimeVi(rec.received_at)}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </section>

              <section aria-label="Lịch sử bản chụp tồn kho">
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-on-surface">
                  <ClipboardCheck
                    className="h-4 w-4 text-secondary"
                    aria-hidden="true"
                  />
                  <span>
                    Mốc tệp chụp tồn kho ({activeDetail.snapshot_history.length})
                  </span>
                </h3>
                {activeDetail.snapshot_history.length === 0 ? (
                  <p className="mt-2 rounded-lg border border-dashed border-border p-3 text-xs text-text-muted">
                    Chưa ghi nhận mốc chụp tồn kho riêng cho cặp địa điểm này.
                  </p>
                ) : (
                  <div className="mt-2 divide-y divide-border rounded-lg border border-border bg-surface text-xs">
                    {activeDetail.snapshot_history.map((snap, idx) => (
                      <div
                        key={`${snap.snapshot_date}-${snap.raw_location}-${idx}`}
                        className="flex flex-wrap items-center justify-between gap-2 px-3 py-2"
                      >
                        <div className="flex items-center gap-2">
                          <CheckCircle2
                            className="h-3.5 w-3.5 text-secondary"
                            aria-hidden="true"
                          />
                          <span className="font-medium text-on-surface">
                            {formatDateVi(snap.snapshot_date)} · {snap.raw_location}
                          </span>
                        </div>
                        <span className="font-mono font-semibold text-on-surface tabular-nums">
                          Tồn chụp: {formatNumberVi(snap.quantity_on_hand)}
                        </span>
                      </div>
                    ))}
                  </div>
                )}
              </section>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
