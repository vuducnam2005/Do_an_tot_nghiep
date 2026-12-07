"use client";

import { useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  PackageCheck,
  Plus,
  Send,
  Truck,
} from "lucide-react";
import {
  getDiscrepancyResolutionLabel,
  getTransferStatusMeta,
} from "@/components/inventory/inventory-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  createStockTransfer,
  dispatchStockTransfer,
  receiveStockTransfer,
} from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { createClientActionKey } from "@/lib/utils";
import type {
  StockBalanceRow,
  StockLocationOption,
  StockTransferItem,
  TransferDiscrepancyResolution,
  TransferReceiptLineInput,
} from "@/types/inventory";

interface InventoryTransfersTabProps {
  canAdjust: boolean;
  locations: StockLocationOption[];
  balances: StockBalanceRow[];
  transfers: StockTransferItem[];
  onRefreshAll: () => Promise<void>;
}

interface ReceiveDraftLine {
  product_id: string;
  external_product_id: string;
  product_name: string;
  remaining_in_transit_qty: number;
  received_qty: string;
  discrepancy_qty: string;
  discrepancy_resolution: TransferDiscrepancyResolution;
  discrepancy_reason: string;
}

export function InventoryTransfersTab({
  canAdjust,
  locations,
  balances,
  transfers,
  onRefreshAll,
}: InventoryTransfersTabProps) {
  const activeNonUnknownLocations = locations.filter((l) => !l.is_system_unknown);
  const distinctProducts = Array.from(
    new Map(
      balances.map((b) => [
        b.external_product_id,
        {
          external_product_id: b.external_product_id,
          product_name: b.product_name,
        },
      ]),
    ).values(),
  ).sort((a, b) => a.product_name.localeCompare(b.product_name, "vi"));

  const [showCreateForm, setShowCreateForm] = useState(false);
  const [srcLocId, setSrcLocId] = useState(
    activeNonUnknownLocations[0]?.location_id ?? "",
  );
  const [dstLocId, setDstLocId] = useState(
    activeNonUnknownLocations[1]?.location_id ?? "",
  );
  const [productRef, setProductRef] = useState(
    distinctProducts[0]?.external_product_id ?? "",
  );
  const [requestedQty, setRequestedQty] = useState("1");
  const [transferNote, setTransferNote] = useState("");
  const [busyActionId, setBusyActionId] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);

  const [receivingTransfer, setReceivingTransfer] =
    useState<StockTransferItem | null>(null);
  const [receiveLines, setReceiveLines] = useState<ReceiveDraftLine[]>([]);
  const [receiveNote, setReceiveNote] = useState("");

  const effectiveSrcLoc =
    srcLocId || activeNonUnknownLocations[0]?.location_id || "";
  const effectiveDstLoc =
    dstLocId ||
    activeNonUnknownLocations.find((l) => l.location_id !== effectiveSrcLoc)
      ?.location_id ||
    "";
  const effectiveProdRef =
    productRef || distinctProducts[0]?.external_product_id || "";

  const handleCreateTransfer = async (
    event: React.FormEvent<HTMLFormElement>,
  ) => {
    event.preventDefault();
    if (!canAdjust) return;
    const qtyNum = Number(requestedQty);
    if (!Number.isInteger(qtyNum) || qtyNum <= 0) {
      setFeedback({
        kind: "error",
        text: "Số lượng điều chuyển phải là số nguyên lớn hơn 0.",
      });
      return;
    }
    if (!effectiveSrcLoc || !effectiveDstLoc || effectiveSrcLoc === effectiveDstLoc) {
      setFeedback({
        kind: "error",
        text: "Kho xuất và kho nhận phải là hai đơn vị hợp lệ và khác nhau.",
      });
      return;
    }
    setBusyActionId("create-transfer");
    setFeedback(null);
    try {
      const created = await createStockTransfer({
        source_location_id: effectiveSrcLoc,
        destination_location_id: effectiveDstLoc,
        note: transferNote.trim() || null,
        lines: [{ product_id: effectiveProdRef, requested_qty: qtyNum }],
      });
      setShowCreateForm(false);
      setTransferNote("");
      setRequestedQty("1");
      await onRefreshAll();
      setFeedback({
        kind: "success",
        text: `Đã lập phiếu chuyển kho nháp ${created.transfer_code}.`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể tạo phiếu chuyển kho lúc này.",
        ),
      });
    } finally {
      setBusyActionId(null);
    }
  };

  const handleDispatch = async (trf: StockTransferItem) => {
    if (!canAdjust) return;
    setBusyActionId(`dispatch-${trf.transfer_id}`);
    setFeedback(null);
    try {
      const idempKey = createClientActionKey("ui_disp");
      const updated = await dispatchStockTransfer(trf.transfer_id, idempKey);
      await onRefreshAll();
      setFeedback({
        kind: "success",
        text: `Đã xuất kho phiếu ${updated.transfer_code}: ${formatNumberVi(updated.total_in_transit_units)} đơn vị đang vận chuyển.`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể xuất kho phiếu chuyển này.",
        ),
      });
    } finally {
      setBusyActionId(null);
    }
  };

  const openReceiveModal = (trf: StockTransferItem) => {
    const remaining = trf.lines
      .filter((l) => l.remaining_in_transit_qty > 0)
      .map((l) => ({
        product_id: l.product_id,
        external_product_id: l.external_product_id,
        product_name: l.product_name,
        remaining_in_transit_qty: l.remaining_in_transit_qty,
        received_qty: String(l.remaining_in_transit_qty),
        discrepancy_qty: "0",
        discrepancy_resolution:
          "WRITE_OFF_TRANSIT_LOSS" as TransferDiscrepancyResolution,
        discrepancy_reason: "",
      }));
    setReceivingTransfer(trf);
    setReceiveLines(remaining);
    setReceiveNote("");
    setFeedback(null);
  };

  const handleSubmitReceive = async (
    event: React.FormEvent<HTMLFormElement>,
  ) => {
    event.preventDefault();
    if (!receivingTransfer || !canAdjust) return;
    const payloadLines: TransferReceiptLineInput[] = [];
    for (const line of receiveLines) {
      const recQty = Number(line.received_qty || "0");
      const discQty = Number(line.discrepancy_qty || "0");
      if (!Number.isInteger(recQty) || recQty < 0 || !Number.isInteger(discQty) || discQty < 0) {
        setFeedback({
          kind: "error",
          text: "Số lượng thực nhận và chênh lệch phải là số nguyên không âm.",
        });
        return;
      }
      if (recQty + discQty === 0) {
        continue;
      }
      if (discQty > 0 && line.discrepancy_reason.trim().length < 2) {
        setFeedback({
          kind: "error",
          text: `Vui lòng nhập lý do chênh lệch cho mặt hàng ${line.product_name}.`,
        });
        return;
      }
      payloadLines.push({
        product_id: line.external_product_id,
        received_qty: recQty,
        discrepancy_qty: discQty,
        discrepancy_resolution:
          discQty > 0 ? line.discrepancy_resolution : null,
        discrepancy_reason:
          discQty > 0 ? line.discrepancy_reason.trim() : null,
      });
    }
    if (payloadLines.length === 0) {
      setFeedback({
        kind: "error",
        text: "Cần nhập ít nhất một dòng có số lượng thực nhận hoặc chênh lệch lớn hơn 0.",
      });
      return;
    }

    setBusyActionId(`receive-${receivingTransfer.transfer_id}`);
    setFeedback(null);
    try {
      const updated = await receiveStockTransfer(receivingTransfer.transfer_id, {
        note: receiveNote.trim() || null,
        idempotency_key: createClientActionKey("ui_rcv"),
        lines: payloadLines,
      });
      setReceivingTransfer(null);
      await onRefreshAll();
      const latestReceipt = updated.receipts[0];
      setFeedback({
        kind: "success",
        text: `Đã ghi nhận phiếu nhận ${latestReceipt?.receipt_code ?? updated.transfer_code}.`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể xác nhận nhận hàng chuyển kho.",
        ),
      });
    } finally {
      setBusyActionId(null);
    }
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-base font-semibold text-on-surface">
            Phiếu chuyển kho &amp; nhận hàng giữa các đơn vị
          </h2>
          <p className="text-xs text-text-secondary">
            Hàng đang vận chuyển được hạch toán riêng, chỉ tăng tồn khả dụng tại
            kho nhận sau khi lập phiếu nhận hàng.
          </p>
        </div>
        {canAdjust ? (
          <Button
            type="button"
            size="sm"
            onClick={() => setShowCreateForm((prev) => !prev)}
            data-testid="toggle-create-transfer-btn"
          >
            <Plus className="h-4 w-4" aria-hidden="true" />
            <span>Tạo phiếu chuyển kho</span>
          </Button>
        ) : null}
      </div>

      {feedback ? (
        <div
          role={feedback.kind === "error" ? "alert" : "status"}
          className={
            feedback.kind === "error"
              ? "flex items-start gap-2 rounded-lg border border-danger-border bg-danger-bg/60 px-3.5 py-2.5 text-xs text-danger-text"
              : "flex items-start gap-2 rounded-lg border border-success-border bg-success-bg/70 px-3.5 py-2.5 text-xs text-success-text"
          }
        >
          {feedback.kind === "error" ? (
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          ) : (
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          )}
          <span>{feedback.text}</span>
        </div>
      ) : null}

      {showCreateForm && canAdjust ? (
        <Card data-testid="create-transfer-form-card">
          <CardHeader className="pb-3">
            <CardTitle className="text-sm">Lập phiếu chuyển kho nội bộ (nháp)</CardTitle>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(e) => void handleCreateTransfer(e)}
              className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-4"
            >
              <label className="block text-xs">
                <span className="font-medium text-text-secondary">Kho xuất hàng</span>
                <select
                  value={effectiveSrcLoc}
                  onChange={(e) => setSrcLocId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                  data-testid="transfer-src-select"
                >
                  {activeNonUnknownLocations.map((loc) => (
                    <option key={loc.location_id} value={loc.location_id}>
                      {loc.location_name} ({loc.location_code})
                    </option>
                  ))}
                </select>
              </label>

              <label className="block text-xs">
                <span className="font-medium text-text-secondary">Kho nhận hàng</span>
                <select
                  value={effectiveDstLoc}
                  onChange={(e) => setDstLocId(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                  data-testid="transfer-dst-select"
                >
                  {activeNonUnknownLocations.map((loc) => (
                    <option key={loc.location_id} value={loc.location_id}>
                      {loc.location_name} ({loc.location_code})
                    </option>
                  ))}
                </select>
              </label>

              <label className="block text-xs">
                <span className="font-medium text-text-secondary">Sản phẩm</span>
                <select
                  value={effectiveProdRef}
                  onChange={(e) => setProductRef(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                  data-testid="transfer-product-select"
                >
                  {distinctProducts.map((p) => (
                    <option
                      key={p.external_product_id}
                      value={p.external_product_id}
                    >
                      {p.product_name} ({p.external_product_id})
                    </option>
                  ))}
                </select>
              </label>

              <label className="block text-xs">
                <span className="font-medium text-text-secondary">
                  Số lượng yêu cầu chuyển
                </span>
                <input
                  type="number"
                  min={1}
                  max={1000000}
                  value={requestedQty}
                  onChange={(e) => setRequestedQty(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface tabular-nums"
                  data-testid="transfer-qty-input"
                />
              </label>

              <label className="block text-xs md:col-span-2 lg:col-span-3">
                <span className="font-medium text-text-secondary">
                  Ghi chú điều chuyển
                </span>
                <input
                  type="text"
                  maxLength={500}
                  placeholder="Ví dụ: Bổ sung hàng cuối tuần cho cửa hàng"
                  value={transferNote}
                  onChange={(e) => setTransferNote(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                  data-testid="transfer-note-input"
                />
              </label>

              <div className="flex items-end gap-2">
                <Button
                  type="submit"
                  size="sm"
                  disabled={busyActionId === "create-transfer"}
                  data-testid="transfer-submit-btn"
                >
                  Lưu phiếu nháp
                </Button>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => setShowCreateForm(false)}
                >
                  Hủy
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      {receivingTransfer && canAdjust ? (
        <Card
          className="border-primary/40 bg-primary-soft/20"
          data-testid="receive-transfer-card"
        >
          <CardHeader className="pb-3">
            <CardTitle className="flex flex-wrap items-center justify-between gap-2 text-sm">
              <span>
                Lập phiếu nhận hàng cho {receivingTransfer.transfer_code} (
                {receivingTransfer.source_location_name} →{" "}
                {receivingTransfer.destination_location_name})
              </span>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => setReceivingTransfer(null)}
              >
                Đóng
              </Button>
            </CardTitle>
          </CardHeader>
          <CardContent>
            <form
              onSubmit={(e) => void handleSubmitReceive(e)}
              className="space-y-3"
            >
              {receiveLines.map((line, idx) => (
                <div
                  key={line.product_id}
                  className="grid grid-cols-1 gap-3 rounded-lg border border-border bg-surface p-3 md:grid-cols-12"
                >
                  <div className="md:col-span-3">
                    <p className="text-xs font-semibold text-on-surface">
                      {line.product_name}
                    </p>
                    <p className="text-[11px] text-text-muted tabular-nums">
                      Còn đang đi đường:{" "}
                      {formatNumberVi(line.remaining_in_transit_qty)}
                    </p>
                  </div>
                  <label className="text-xs md:col-span-2">
                    <span className="text-text-secondary">Thực nhận</span>
                    <input
                      type="number"
                      min={0}
                      max={line.remaining_in_transit_qty}
                      value={line.received_qty}
                      onChange={(e) =>
                        setReceiveLines((prev) =>
                          prev.map((row, i) =>
                            i === idx
                              ? { ...row, received_qty: e.target.value }
                              : row,
                          ),
                        )
                      }
                      className="mt-1 w-full rounded border border-border px-2.5 py-1.5 text-sm tabular-nums"
                      data-testid={`receive-qty-${line.external_product_id}`}
                    />
                  </label>
                  <label className="text-xs md:col-span-2">
                    <span className="text-text-secondary">Chênh lệch</span>
                    <input
                      type="number"
                      min={0}
                      max={line.remaining_in_transit_qty}
                      value={line.discrepancy_qty}
                      onChange={(e) =>
                        setReceiveLines((prev) =>
                          prev.map((row, i) =>
                            i === idx
                              ? { ...row, discrepancy_qty: e.target.value }
                              : row,
                          ),
                        )
                      }
                      className="mt-1 w-full rounded border border-border px-2.5 py-1.5 text-sm tabular-nums"
                      data-testid={`receive-disc-${line.external_product_id}`}
                    />
                  </label>
                  <label className="text-xs md:col-span-2">
                    <span className="text-text-secondary">Cách xử lý</span>
                    <select
                      value={line.discrepancy_resolution}
                      onChange={(e) =>
                        setReceiveLines((prev) =>
                          prev.map((row, i) =>
                            i === idx
                              ? {
                                  ...row,
                                  discrepancy_resolution: e.target
                                    .value as TransferDiscrepancyResolution,
                                }
                              : row,
                          ),
                        )
                      }
                      className="mt-1 w-full rounded border border-border px-2 py-1.5 text-xs"
                    >
                      <option value="WRITE_OFF_TRANSIT_LOSS">
                        Hủy hao hụt đường đi
                      </option>
                      <option value="RETURN_TO_SOURCE">
                        Hoàn trả kho xuất
                      </option>
                    </select>
                  </label>
                  <label className="text-xs md:col-span-3">
                    <span className="text-text-secondary">Lý do chênh lệch</span>
                    <input
                      type="text"
                      placeholder="Bắt buộc nếu có chênh lệch"
                      value={line.discrepancy_reason}
                      onChange={(e) =>
                        setReceiveLines((prev) =>
                          prev.map((row, i) =>
                            i === idx
                              ? { ...row, discrepancy_reason: e.target.value }
                              : row,
                          ),
                        )
                      }
                      className="mt-1 w-full rounded border border-border px-2.5 py-1.5 text-xs"
                      data-testid={`receive-reason-${line.external_product_id}`}
                    />
                  </label>
                </div>
              ))}

              <div className="flex flex-wrap items-center gap-3">
                <input
                  type="text"
                  placeholder="Ghi chú phiếu nhận kho (tùy chọn)"
                  value={receiveNote}
                  onChange={(e) => setReceiveNote(e.target.value)}
                  className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                />
                <Button
                  type="submit"
                  size="sm"
                  disabled={
                    busyActionId === `receive-${receivingTransfer.transfer_id}`
                  }
                  data-testid="confirm-receive-transfer-btn"
                >
                  <PackageCheck className="h-4 w-4" aria-hidden="true" />
                  <span>Xác nhận nhập kho nhận</span>
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      {transfers.length === 0 ? (
        <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-surface px-6 py-12 text-center">
          <Truck className="h-9 w-9 text-text-muted" aria-hidden="true" />
          <p className="mt-3 text-sm font-semibold text-on-surface">
            Chưa có phiếu chuyển kho nào
          </p>
          <p className="mt-1 text-xs text-text-secondary">
            Tạo phiếu điều chuyển để luân chuyển hàng giữa kho trung tâm và các
            chi nhánh có đối soát nhận hàng.
          </p>
        </div>
      ) : (
        <div className="space-y-3" data-testid="transfers-list">
          {transfers.map((trf) => {
            const stMeta = getTransferStatusMeta(trf.status);
            return (
              <Card
                key={trf.transfer_id}
                data-testid={`transfer-card-${trf.transfer_code}`}
              >
                <CardContent className="space-y-3 p-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-mono text-sm font-bold text-on-surface">
                          {trf.transfer_code}
                        </span>
                        <Badge variant={stMeta.variant}>{stMeta.label}</Badge>
                        {trf.total_in_transit_units > 0 ? (
                          <Badge variant="warning">
                            Đang chuyển: {formatNumberVi(trf.total_in_transit_units)}
                          </Badge>
                        ) : null}
                      </div>
                      <p className="mt-1 flex flex-wrap items-center gap-1.5 text-xs text-text-secondary">
                        <strong className="text-on-surface">
                          {trf.source_location_name}
                        </strong>
                        <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                        <strong className="text-on-surface">
                          {trf.destination_location_name}
                        </strong>
                        <span>· Lập bởi {trf.created_by_display_name}</span>
                      </p>
                      {trf.note ? (
                        <p className="mt-1 text-xs text-text-muted">{trf.note}</p>
                      ) : null}
                    </div>

                    {canAdjust ? (
                      <div className="flex flex-wrap items-center gap-2">
                        {trf.status === "DRAFT" ? (
                          <Button
                            type="button"
                            size="sm"
                            disabled={
                              busyActionId === `dispatch-${trf.transfer_id}`
                            }
                            onClick={() => void handleDispatch(trf)}
                            data-testid={`dispatch-transfer-${trf.transfer_code}`}
                          >
                            <Send className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Xuất kho vận chuyển</span>
                          </Button>
                        ) : null}
                        {trf.status === "IN_TRANSIT" ||
                        trf.status === "PARTIALLY_RECEIVED" ? (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            onClick={() => openReceiveModal(trf)}
                            data-testid={`receive-transfer-${trf.transfer_code}`}
                          >
                            <PackageCheck
                              className="h-3.5 w-3.5"
                              aria-hidden="true"
                            />
                            <span>Nhận hàng</span>
                          </Button>
                        ) : null}
                      </div>
                    ) : null}
                  </div>

                  <div className="divide-y divide-border rounded-lg border border-border bg-surface-subtle/50 text-xs">
                    {trf.lines.map((line) => (
                      <div
                        key={line.product_id}
                        className="flex flex-wrap items-center justify-between gap-2 px-3 py-2"
                      >
                        <div>
                          <span className="font-medium text-on-surface">
                            {line.product_name}
                          </span>{" "}
                          <span className="font-mono text-[11px] text-text-muted">
                            ({line.external_product_id})
                          </span>
                        </div>
                        <div className="flex flex-wrap items-center gap-3 text-text-secondary tabular-nums">
                          <span>Yêu cầu: {formatNumberVi(line.requested_qty)}</span>
                          <span>Xuất: {formatNumberVi(line.dispatched_qty)}</span>
                          <span>Nhận: {formatNumberVi(line.received_qty)}</span>
                          {line.returned_to_source_qty > 0 ? (
                            <span className="text-secondary">
                              Hoàn kho xuất:{" "}
                              {formatNumberVi(line.returned_to_source_qty)}
                            </span>
                          ) : null}
                          {line.transit_loss_qty > 0 ? (
                            <span className="text-danger-text">
                              Hao hụt: {formatNumberVi(line.transit_loss_qty)}
                            </span>
                          ) : null}
                          <span className="font-semibold text-on-surface">
                            Còn đi đường:{" "}
                            {formatNumberVi(line.remaining_in_transit_qty)}
                          </span>
                        </div>
                      </div>
                    ))}
                  </div>

                  {trf.receipts.length > 0 ? (
                    <div className="space-y-1.5 text-xs">
                      <p className="font-semibold text-text-secondary">
                        Phiếu nhận hàng đã ghi nhận ({trf.receipts.length}):
                      </p>
                      {trf.receipts.map((rec) => (
                        <div
                          key={rec.receipt_id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-surface px-3 py-1.5"
                        >
                          <span className="font-mono font-semibold text-on-surface">
                            {rec.receipt_code} · {rec.received_by_display_name}
                          </span>
                          <span className="text-text-muted tabular-nums">
                            {formatDateTimeVi(rec.received_at)}
                            {rec.lines.some((rl) => rl.discrepancy_qty > 0)
                              ? ` · ${rec.lines
                                  .filter((rl) => rl.discrepancy_qty > 0)
                                  .map(
                                    (rl) =>
                                      `${getDiscrepancyResolutionLabel(rl.discrepancy_resolution)}: ${formatNumberVi(rl.discrepancy_qty)}`,
                                  )
                                  .join(", ")}`
                              : ""}
                          </span>
                        </div>
                      ))}
                    </div>
                  ) : null}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
