"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  FileCheck2,
  PackageCheck,
  RotateCcw,
  Send,
  Truck,
  X,
  XCircle,
} from "lucide-react";
import {
  getPaymentSettlementLabelVi,
  getPoStatusMeta,
  getReceiptLotErrors,
  previewReceiptEffectiveUnitCost,
  type ReceiptLotDraft,
} from "@/components/purchasing/purchasing-helpers";
import { LotName } from "@/components/inventory/lot-parts";
import { ReceiptLotsEditor } from "@/components/purchasing/receipt-lots-editor";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { createClientActionKey } from "@/lib/utils";
import {
  ApiClientError,
  approvePurchaseOrder,
  cancelPurchaseOrder,
  closePurchaseOrderRemaining,
  fetchPurchaseOrderDetail,
  postGoodsReceipt,
  postVendorReturn,
  submitPurchaseOrder,
} from "@/lib/api/client";
import {
  formatCostVnd,
  formatCurrency,
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { DocumentLotItem } from "@/types/inventory";
import type {
  DisbursementPaymentMethod,
  GoodsReceiptLineItem,
  PurchaseOrderItem,
  SettlementMode,
} from "@/types/purchasing";

interface ReceiptLineDraft {
  accepted_base_qty: string;
  damaged_base_qty: string;
  shortage_base_qty: string;
  close_discrepancy_qty: string;
  actual_unit_price_purchase: string;
  landed_extra_cost_amount: string;
  discrepancy_note: string;
  lots: ReceiptLotDraft[];
}

const NO_LOT = "none";

/** Lots of a receipt that still have goods to give back. One of them needs no question; several do. */
function returnChoices(line: GoodsReceiptLineItem): (DocumentLotItem | null)[] {
  const lots = line.lots ?? [];
  const withLot = lots.reduce((sum, lot) => sum + lot.quantity, 0);
  return [
    ...lots.filter((lot) => lot.remaining_quantity > 0),
    ...(lots.length > 0 && line.accepted_base_qty > withLot ? [null] : []),
  ];
}

interface PurchasingOrderDrawerProps {
  poId: string | null;
  canWrite: boolean;
  onClose: () => void;
  onMutated: (messageVi: string, updatedPo?: PurchaseOrderItem) => Promise<void> | void;
}

export function PurchasingOrderDrawer({
  poId,
  canWrite,
  onClose,
  onMutated,
}: PurchasingOrderDrawerProps) {
  const [po, setPo] = useState<PurchaseOrderItem | null>(null);
  const [loading, setLoading] = useState(Boolean(poId));
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [submittingAction, setSubmittingAction] = useState(false);

  const [showReceiptForm, setShowReceiptForm] = useState(false);
  const [supplierDeliveryRef, setSupplierDeliveryRef] = useState("");
  const [receiptNote, setReceiptNote] = useState("");
  const [receiptDrafts, setReceiptDrafts] = useState<Record<string, ReceiptLineDraft>>({});
  const [receiptSettlementMode, setReceiptSettlementMode] = useState<SettlementMode>("PAY_FULL");
  const [receiptPaymentMethod, setReceiptPaymentMethod] =
    useState<DisbursementPaymentMethod>("BANK_TRANSFER");
  const [receiptUpfrontPaid, setReceiptUpfrontPaid] = useState("");
  const [receiptDueDate, setReceiptDueDate] = useState("");

  const [showCloseCancelMode, setShowCloseCancelMode] = useState<
    "close" | "cancel" | null
  >(null);
  const [closeCancelReason, setCloseCancelReason] = useState("");

  const [returnReceiptId, setReturnReceiptId] = useState<string | null>(null);
  const [returnReason, setReturnReason] = useState("");
  const [returnQtyMap, setReturnQtyMap] = useState<Record<string, string>>({});
  // Kept until the server answers, so saving again after a lost reply never books the goods twice.
  const receiptKey = useRef("");
  const returnKey = useRef("");

  function buildReceiptDrafts(detail: PurchaseOrderItem): Record<string, ReceiptLineDraft> {
    const nextDrafts: Record<string, ReceiptLineDraft> = {};
    for (const line of detail.lines) {
      nextDrafts[line.product_id] = {
        accepted_base_qty: String(line.remaining_base_qty),
        damaged_base_qty: "0",
        shortage_base_qty: "0",
        close_discrepancy_qty: "0",
        actual_unit_price_purchase: line.po_unit_price_purchase ?? "",
        landed_extra_cost_amount: "0",
        discrepancy_note: "",
        lots: [],
      };
    }
    return nextDrafts;
  }

  async function loadDetail(targetId: string) {
    setLoading(true);
    setErrorMessage(null);
    setActionError(null);
    try {
      const detail = await fetchPurchaseOrderDetail(targetId);
      setPo(detail);
      setReceiptDrafts(buildReceiptDrafts(detail));
    } catch (err) {
      if (err instanceof ApiClientError) {
        setErrorMessage(formatUserFacingError(err.message));
      } else {
        setErrorMessage("Không thể tải chi tiết đơn mua hàng. Vui lòng thử lại.");
      }
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    if (!poId) {
      return;
    }
    let active = true;
    fetchPurchaseOrderDetail(poId)
      .then((detail) => {
        if (!active) {
          return;
        }
        setPo(detail);
        setReceiptDrafts(buildReceiptDrafts(detail));
        setErrorMessage(null);
        setLoading(false);
      })
      .catch((err) => {
        if (!active) {
          return;
        }
        if (err instanceof ApiClientError) {
          setErrorMessage(formatUserFacingError(err.message));
        } else {
          setErrorMessage(
            "Không thể tải chi tiết đơn mua hàng. Vui lòng thử lại.",
          );
        }
        setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [poId]);

  useEffect(() => {
    if (!poId) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [poId, onClose]);

  const canSubmit = canWrite && po?.status === "DRAFT";
  const canApprove = canWrite && po?.status === "SUBMITTED";
  const canReceive =
    canWrite &&
    (po?.status === "APPROVED" || po?.status === "PARTIALLY_RECEIVED") &&
    (po?.total_remaining_base_units ?? 0) > 0;
  const canCloseRemaining =
    canWrite &&
    (po?.status === "APPROVED" || po?.status === "PARTIALLY_RECEIVED") &&
    (po?.total_remaining_base_units ?? 0) > 0;
  const canCancel =
    canWrite &&
    (po?.status === "DRAFT" ||
      po?.status === "SUBMITTED" ||
      po?.status === "APPROVED") &&
    (po?.receipts.length ?? 0) === 0;

  const receiptCostTotalPreview = useMemo(() => {
    if (!po) {
      return 0;
    }
    return po.lines.reduce((acc, line) => {
      const draft = receiptDrafts[line.product_id];
      if (!draft) {
        return acc;
      }
      const accepted = Number(draft.accepted_base_qty || "0");
      if (accepted <= 0) {
        return acc;
      }
      const prev = previewReceiptEffectiveUnitCost({
        acceptedBaseQty: accepted,
        conversionFactor: line.unit_conversion_factor,
        actualUnitPricePurchase: Number(draft.actual_unit_price_purchase || "0"),
        landedExtraCostAmount: Number(draft.landed_extra_cost_amount || "0"),
      });
      return acc + prev.totalLineCost;
    }, 0);
  }, [po, receiptDrafts]);

  if (!poId) {
    return null;
  }

  async function handleSubmitPo() {
    if (!po) {
      return;
    }
    setSubmittingAction(true);
    setActionError(null);
    try {
      const updated = await submitPurchaseOrder(po.purchase_order_id, {
        idempotency_key: createClientActionKey("po-sub"),
      });
      setPo(updated);
      await onMutated(`Đã gửi duyệt đơn mua ${updated.po_code}.`);
    } catch (err) {
      setActionError(
        err instanceof ApiClientError
          ? formatUserFacingError(err.message)
          : "Không thể gửi duyệt đơn mua hàng.",
      );
    } finally {
      setSubmittingAction(false);
    }
  }

  async function handleApprovePo() {
    if (!po) {
      return;
    }
    setSubmittingAction(true);
    setActionError(null);
    try {
      const updated = await approvePurchaseOrder(po.purchase_order_id, {
        idempotency_key: createClientActionKey("po-app"),
      });
      setPo(updated);
      await onMutated(
        `Đã duyệt đơn mua ${updated.po_code} và ghi nhận hàng chờ nhập mua.`,
      );
    } catch (err) {
      setActionError(
        err instanceof ApiClientError
          ? formatUserFacingError(err.message)
          : "Không thể duyệt đơn mua hàng.",
      );
    } finally {
      setSubmittingAction(false);
    }
  }

  async function handlePostGoodsReceipt(e: React.FormEvent) {
    e.preventDefault();
    if (!po) {
      return;
    }
    const payloadLines = po.lines
      .map((line) => {
        const d = receiptDrafts[line.product_id];
        if (!d) {
          return null;
        }
        const accepted = Math.max(0, Math.trunc(Number(d.accepted_base_qty || "0")));
        const damaged = Math.max(0, Math.trunc(Number(d.damaged_base_qty || "0")));
        const shortage = Math.max(0, Math.trunc(Number(d.shortage_base_qty || "0")));
        const closeDisc = Math.max(
          0,
          Math.trunc(Number(d.close_discrepancy_qty || "0")),
        );
        if (accepted === 0 && damaged === 0 && shortage === 0 && closeDisc === 0) {
          return null;
        }
        return {
          product_id: line.external_product_id,
          accepted_base_qty: accepted,
          damaged_base_qty: damaged,
          shortage_base_qty: shortage,
          close_discrepancy_qty: closeDisc,
          actual_unit_price_purchase: d.actual_unit_price_purchase.trim() || null,
          landed_extra_cost_amount: d.landed_extra_cost_amount.trim() || "0",
          discrepancy_note: d.discrepancy_note.trim() || null,
          lots: d.lots.map((lot) => ({
            lot_code: lot.lot_code.trim(),
            quantity: Number(lot.quantity),
            manufactured_date: lot.manufactured_date || null,
            expiry_date: lot.expiry_date || null,
            expiry_date_type: lot.expiry_date ? lot.expiry_date_type : ("NONE" as const),
          })),
        };
      })
      .filter((item): item is NonNullable<typeof item> => item !== null);

    if (payloadLines.length === 0) {
      setActionError("Vui lòng nhập số lượng thực nhận cho ít nhất một mặt hàng.");
      return;
    }
    const lineWithLotProblem = po.lines.find((line) => {
      const errors = getReceiptLotErrors({
        accepted: Number(receiptDrafts[line.product_id]?.accepted_base_qty || "0"),
        lots: receiptDrafts[line.product_id]?.lots ?? [],
        expiryRequired: Boolean(line.expiry_required),
      });
      return errors.line !== "" || errors.lots.some((lot) => Object.keys(lot).length > 0);
    });
    if (lineWithLotProblem) {
      setActionError(`Vui lòng kiểm tra lô và hạn dùng của ${lineWithLotProblem.product_name}.`);
      return;
    }

    setSubmittingAction(true);
    setActionError(null);
    try {
      const receipt = await postGoodsReceipt(po.purchase_order_id, {
        supplier_delivery_ref: supplierDeliveryRef.trim() || null,
        note: receiptNote.trim() || null,
        idempotency_key: (receiptKey.current ||= createClientActionKey("grn")),
        settlement_mode: po.total_ordered_amount !== null ? receiptSettlementMode : null,
        payment_method: receiptPaymentMethod,
        upfront_paid_vnd:
          receiptSettlementMode === "PAY_PARTIAL" && receiptUpfrontPaid.trim()
            ? receiptUpfrontPaid.trim()
            : null,
        payment_due_date:
          receiptSettlementMode !== "PAY_FULL" && receiptDueDate ? receiptDueDate : null,
        lines: payloadLines,
      });
      receiptKey.current = "";
      await loadDetail(po.purchase_order_id);
      setShowReceiptForm(false);
      await onMutated(
        `Đã ghi sổ phiếu nhận hàng ${receipt.receipt_code} (+${formatNumberVi(receipt.total_accepted_base_qty)} đơn vị vào tồn kho).`,
      );
    } catch (err) {
      setActionError(
        err instanceof ApiClientError
          ? formatUserFacingError(err.message)
          : "Không thể ghi sổ phiếu nhận hàng.",
      );
    } finally {
      setSubmittingAction(false);
    }
  }

  async function handleCloseOrCancelSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!po || !showCloseCancelMode) {
      return;
    }
    const cleanReason = closeCancelReason.trim();
    if (cleanReason.length < 3) {
      setActionError("Vui lòng nhập lý do tối thiểu 3 ký tự.");
      return;
    }
    setSubmittingAction(true);
    setActionError(null);
    try {
      const updated =
        showCloseCancelMode === "close"
          ? await closePurchaseOrderRemaining(po.purchase_order_id, {
              reason: cleanReason,
              idempotency_key: createClientActionKey("po-cls"),
            })
          : await cancelPurchaseOrder(po.purchase_order_id, {
              reason: cleanReason,
              idempotency_key: createClientActionKey("po-can"),
            });
      setPo(updated);
      setShowCloseCancelMode(null);
      setCloseCancelReason("");
      await onMutated(
        showCloseCancelMode === "close"
          ? `Đã đóng phần còn thiếu của đơn mua ${updated.po_code}.`
          : `Đã hủy đơn mua ${updated.po_code}.`,
      );
    } catch (err) {
      setActionError(
        err instanceof ApiClientError
          ? formatUserFacingError(err.message)
          : "Không thể cập nhật trạng thái đơn mua hàng.",
      );
    } finally {
      setSubmittingAction(false);
    }
  }

  async function handlePostVendorReturn(e: React.FormEvent, receiptId: string) {
    e.preventDefault();
    if (!po) {
      return;
    }
    const targetReceipt = po.receipts.find((r) => r.receipt_id === receiptId);
    if (!targetReceipt) {
      return;
    }
    const cleanReason = returnReason.trim();
    if (cleanReason.length < 3) {
      setActionError("Vui lòng nhập lý do xuất trả nhà cung cấp.");
      return;
    }
    const lines = targetReceipt.lines
      .map((line) => {
        const numberAt = (key: string) =>
          Math.max(0, Math.trunc(Number(returnQtyMap[key] || "0")));
        const choices = returnChoices(line);
        const lots = choices
          .map((lot) => ({
            lot_id: lot?.lot_id ?? null,
            quantity: numberAt(`${line.product_id}|${lot?.lot_id ?? NO_LOT}`),
          }))
          .filter((lot) => lot.quantity > 0);
        const qty =
          choices.length > 1
            ? lots.reduce((sum, lot) => sum + lot.quantity, 0)
            : numberAt(line.product_id);
        if (qty <= 0) {
          return null;
        }
        return {
          product_id: line.external_product_id,
          return_base_qty: qty,
          ...(choices.length > 1 ? { lots } : {}),
        };
      })
      .filter((item): item is NonNullable<typeof item> => item !== null);

    if (lines.length === 0) {
      setActionError("Vui lòng nhập số lượng trả cho ít nhất một mặt hàng.");
      return;
    }

    setSubmittingAction(true);
    setActionError(null);
    try {
      const vret = await postVendorReturn(receiptId, {
        reason: cleanReason,
        idempotency_key: (returnKey.current ||= createClientActionKey("vret")),
        lines,
      });
      returnKey.current = "";
      await loadDetail(po.purchase_order_id);
      setReturnReceiptId(null);
      setReturnReason("");
      setReturnQtyMap({});
      await onMutated(
        `Đã ghi sổ phiếu trả nhà cung cấp ${vret.return_code} (-${formatNumberVi(vret.total_returned_base_qty)} đơn vị).`,
      );
    } catch (err) {
      setActionError(
        err instanceof ApiClientError
          ? formatUserFacingError(err.message)
          : "Không thể ghi sổ phiếu trả nhà cung cấp.",
      );
    } finally {
      setSubmittingAction(false);
    }
  }

  const poMeta = po ? getPoStatusMeta(po.status) : null;

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-black/40 backdrop-blur-[1px]"
      onClick={onClose}
      role="dialog"
      aria-modal="true"
      aria-label="Chi tiết đơn mua hàng"
      data-testid="purchasing-order-drawer"
    >
      <div
        className="flex h-full w-full max-w-3xl flex-col bg-surface shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <p className="font-mono text-xs font-semibold text-primary">
                {po ? po.po_code : "Đang tải chứng từ..."}
              </p>
              {poMeta ? <Badge variant={poMeta.variant}>{poMeta.label}</Badge> : null}
              {po?.is_overdue ? (
                <Badge variant="danger">
                  Quá hạn {formatNumberVi(po.days_overdue)} ngày
                </Badge>
              ) : null}
            </div>
            <h2 className="mt-1 truncate text-base font-semibold text-on-surface">
              {po
                ? `${po.supplier_name} · Kho nhận ${po.destination_location_name}`
                : "Chi tiết đơn mua & lịch sử nhận hàng"}
            </h2>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="icon"
            aria-label="Đóng chi tiết đơn mua"
            onClick={onClose}
            data-testid="po-drawer-close-btn"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        <div className="flex-1 space-y-5 overflow-y-auto px-5 py-4">
          {loading && !po ? (
            <div className="space-y-3" aria-label="Đang tải chi tiết đơn mua">
              <div className="h-24 animate-pulse rounded-xl bg-neutral" />
              <div className="h-44 animate-pulse rounded-xl bg-neutral" />
            </div>
          ) : errorMessage ? (
            <div
              role="alert"
              className="rounded-lg border border-danger-border bg-danger-bg/60 p-4 text-sm text-danger-text"
            >
              <p>{errorMessage}</p>
            </div>
          ) : po ? (
            <>
              {actionError ? (
                <div
                  role="alert"
                  className="rounded-lg border border-danger-border bg-danger-bg/60 px-3.5 py-2.5 text-xs font-medium text-danger-text"
                  data-testid="po-drawer-action-error"
                >
                  {actionError}
                </div>
              ) : null}

              {/* Overview Strip */}
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                <div className="rounded-lg border border-border bg-surface-subtle/60 p-3">
                  <p className="text-[11px] text-text-muted">Tổng đặt (cơ sở)</p>
                  <p className="mt-0.5 text-base font-bold text-on-surface tabular-nums">
                    {formatNumberVi(po.total_ordered_base_units)}
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-surface-subtle/60 p-3">
                  <p className="text-[11px] text-text-muted">Đã thực nhận</p>
                  <p className="mt-0.5 text-base font-bold text-secondary tabular-nums">
                    {formatNumberVi(po.total_received_base_units)}
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-surface-subtle/60 p-3">
                  <p className="text-[11px] text-text-muted">Còn chờ nhập</p>
                  <p className="mt-0.5 text-base font-bold text-warning-text tabular-nums">
                    {formatNumberVi(po.total_remaining_base_units)}
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-surface-subtle/60 p-3">
                  <p className="text-[11px] text-text-muted">Giá trị đặt theo hợp đồng</p>
                  <p className="mt-0.5 text-sm font-bold text-on-surface tabular-nums">
                    {formatCostVnd(po.total_ordered_amount)}
                  </p>
                </div>
              </div>

              {/* Settlement Honesty & Boundary Note */}
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-neutral/60 px-3.5 py-2.5 text-xs">
                <div className="flex items-center gap-2 text-text-secondary">
                  <Clock className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>
                    Ngày đặt: <strong>{formatDateVi(po.order_date)}</strong> · Dự
                    kiến giao: <strong>{formatDateVi(po.expected_delivery_date)}</strong>
                  </span>
                </div>
                <Badge variant="neutral">
                  {getPaymentSettlementLabelVi(po.payment_settlement_status)}
                </Badge>
              </div>

              {/* Action Controls */}
              {canWrite ? (
                <div className="flex flex-wrap items-center gap-2 rounded-xl border border-border bg-surface-subtle/70 p-3">
                  {canSubmit ? (
                    <Button
                      type="button"
                      size="sm"
                      disabled={submittingAction}
                      onClick={() => void handleSubmitPo()}
                      data-testid="po-action-submit"
                    >
                      <Send className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Gửi duyệt đơn mua</span>
                    </Button>
                  ) : null}

                  {canApprove ? (
                    <Button
                      type="button"
                      size="sm"
                      disabled={submittingAction}
                      onClick={() => void handleApprovePo()}
                      data-testid="po-action-approve"
                    >
                      <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Duyệt đơn đặt hàng</span>
                    </Button>
                  ) : null}

                  {canReceive ? (
                    <Button
                      type="button"
                      size="sm"
                      variant={showReceiptForm ? "outline" : "primary"}
                      disabled={submittingAction}
                      onClick={() => {
                        setShowReceiptForm((prev) => !prev);
                        setShowCloseCancelMode(null);
                      }}
                      data-testid="po-action-open-receipt"
                    >
                      <PackageCheck className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>
                        {showReceiptForm
                          ? "Ẩn biểu mẫu nhận hàng"
                          : "Ghi sổ nhận hàng thực tế"}
                      </span>
                    </Button>
                  ) : null}

                  {canCloseRemaining ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={submittingAction}
                      onClick={() => {
                        setShowCloseCancelMode((prev) =>
                          prev === "close" ? null : "close",
                        );
                        setShowReceiptForm(false);
                      }}
                      data-testid="po-action-close-remaining"
                    >
                      <ClipboardCheck className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Đóng phần còn thiếu</span>
                    </Button>
                  ) : null}

                  {canCancel ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={submittingAction}
                      onClick={() => {
                        setShowCloseCancelMode((prev) =>
                          prev === "cancel" ? null : "cancel",
                        );
                        setShowReceiptForm(false);
                      }}
                      data-testid="po-action-cancel"
                    >
                      <XCircle className="h-3.5 w-3.5 text-danger-text" aria-hidden="true" />
                      <span>Hủy đơn mua</span>
                    </Button>
                  ) : null}

                  {po.status === "SUBMITTED" ? (
                    <p className="w-full text-[11px] text-text-muted">
                      Lưu ý: Duyệt đơn đặt hàng chỉ cộng vào hàng chờ nhập mua,
                      không cộng tồn kho thực tế cho đến khi ghi sổ phiếu nhận
                      hàng.
                    </p>
                  ) : null}
                </div>
              ) : null}

              {/* Close Remaining / Cancel Form */}
              {showCloseCancelMode ? (
                <form
                  onSubmit={(e) => void handleCloseOrCancelSubmit(e)}
                  className="space-y-3 rounded-xl border border-warning-border bg-warning-bg/30 p-4 text-xs"
                >
                  <p className="font-semibold text-on-surface">
                    {showCloseCancelMode === "close"
                      ? `Đóng phần hàng chưa giao còn lại (${formatNumberVi(po.total_remaining_base_units)} đơn vị) và giữ nguyên lịch sử đã nhận`
                      : `Hủy đơn mua ${po.po_code}`}
                  </p>
                  <input
                    type="text"
                    required
                    value={closeCancelReason}
                    onChange={(e) => setCloseCancelReason(e.target.value)}
                    placeholder="Nhập lý do chi tiết (bắt buộc)..."
                    className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                    data-testid="po-close-cancel-reason"
                  />
                  <div className="flex justify-end gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => setShowCloseCancelMode(null)}
                    >
                      Quay lại
                    </Button>
                    <Button
                      type="submit"
                      size="sm"
                      disabled={submittingAction}
                      data-testid="po-close-cancel-submit"
                    >
                      Xác nhận
                    </Button>
                  </div>
                </form>
              ) : null}

              {/* Goods Receipt Form */}
              {showReceiptForm && canReceive ? (
                <form
                  onSubmit={(e) => void handlePostGoodsReceipt(e)}
                  className="space-y-3 rounded-xl border border-primary/30 bg-primary-soft/20 p-4 text-xs"
                  data-testid="po-receipt-form"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h3 className="text-sm font-semibold text-on-surface">
                      Lập phiếu nhận hàng thực tế vào {po.destination_location_name}
                    </h3>
                    <span className="font-semibold text-primary tabular-nums">
                      Ước tính giá trị lô nhận:{" "}
                      {formatCurrency(receiptCostTotalPreview, "VND")}
                    </span>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <label className="space-y-1">
                      <span className="font-medium text-text-secondary">
                        Số phiếu giao của nhà cung cấp
                      </span>
                      <input
                        type="text"
                        value={supplierDeliveryRef}
                        onChange={(e) => setSupplierDeliveryRef(e.target.value)}
                        placeholder="Ví dụ: GH-NCC-001"
                        className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                        data-testid="grn-delivery-ref"
                      />
                    </label>
                    <label className="space-y-1">
                      <span className="font-medium text-text-secondary">
                        Ghi chú nhận hàng tại kho
                      </span>
                      <input
                        type="text"
                        value={receiptNote}
                        onChange={(e) => setReceiptNote(e.target.value)}
                        placeholder="Kiểm đếm tại cửa kho..."
                        className="w-full rounded-lg border border-border bg-surface px-3 py-2 text-sm text-on-surface"
                        data-testid="grn-note"
                      />
                    </label>
                  </div>

                  <div className="space-y-2.5">
                    {po.lines
                      .filter((l) => l.remaining_base_qty > 0)
                      .map((line) => {
                        const d = receiptDrafts[line.product_id] ?? {
                          accepted_base_qty: "0",
                          damaged_base_qty: "0",
                          shortage_base_qty: "0",
                          close_discrepancy_qty: "0",
                          actual_unit_price_purchase: line.po_unit_price_purchase ?? "",
                          landed_extra_cost_amount: "0",
                          discrepancy_note: "",
                          lots: [],
                        };
                        const eff = previewReceiptEffectiveUnitCost({
                          acceptedBaseQty: Number(d.accepted_base_qty || "0"),
                          conversionFactor: line.unit_conversion_factor,
                          actualUnitPricePurchase: Number(
                            d.actual_unit_price_purchase || "0",
                          ),
                          landedExtraCostAmount: Number(
                            d.landed_extra_cost_amount || "0",
                          ),
                        });
                        return (
                          <div
                            key={line.product_id}
                            className="space-y-2 rounded-lg border border-border bg-surface p-3"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div>
                                <p className="font-semibold text-on-surface">
                                  {line.product_name} ({line.product_code || line.external_product_id})
                                </p>
                                <p className="text-[11px] text-text-muted">
                                  Đã đặt {formatNumberVi(line.ordered_base_qty)} · Đã nhận{" "}
                                  {formatNumberVi(line.received_accepted_base_qty)} · Còn chờ nhận:{" "}
                                  <strong>
                                    {formatNumberVi(line.remaining_base_qty)}{" "}
                                    {line.base_stock_unit}
                                  </strong>{" "}
                                  · Quy đổi: 1 {line.purchase_unit} ={" "}
                                  {formatNumberVi(line.unit_conversion_factor)}{" "}
                                  {line.base_stock_unit}
                                </p>
                              </div>
                              <span className="font-mono text-[11px] font-semibold text-secondary tabular-nums">
                                Giá vốn thực tế:{" "}
                                {formatCurrency(eff.effectiveUnitCost, "VND")}/
                                {line.base_stock_unit}
                              </span>
                            </div>

                            <div className="grid grid-cols-2 gap-2 sm:grid-cols-3">
                              <label className="space-y-0.5">
                                <span className="text-[11px] text-text-muted">
                                  Thực nhận nhập kho ({line.base_stock_unit})
                                </span>
                                <input
                                  type="number"
                                  min={0}
                                  max={line.remaining_base_qty}
                                  value={d.accepted_base_qty}
                                  onChange={(e) =>
                                    setReceiptDrafts((prev) => ({
                                      ...prev,
                                      [line.product_id]: {
                                        ...d,
                                        accepted_base_qty: e.target.value,
                                      },
                                    }))
                                  }
                                  className="w-full rounded border border-border bg-surface px-2.5 py-1.5 text-sm text-on-surface tabular-nums"
                                  data-testid={`grn-accepted-${line.external_product_id}`}
                                />
                              </label>
                              <label className="space-y-0.5">
                                <span className="text-[11px] text-text-muted">
                                  Hư hỏng tại cửa kho
                                </span>
                                <input
                                  type="number"
                                  min={0}
                                  value={d.damaged_base_qty}
                                  onChange={(e) =>
                                    setReceiptDrafts((prev) => ({
                                      ...prev,
                                      [line.product_id]: {
                                        ...d,
                                        damaged_base_qty: e.target.value,
                                      },
                                    }))
                                  }
                                  className="w-full rounded border border-border bg-surface px-2.5 py-1.5 text-sm text-on-surface tabular-nums"
                                />
                              </label>
                              <label className="space-y-0.5">
                                <span className="text-[11px] text-text-muted">
                                  Thiếu khi giao
                                </span>
                                <input
                                  type="number"
                                  min={0}
                                  value={d.shortage_base_qty}
                                  onChange={(e) =>
                                    setReceiptDrafts((prev) => ({
                                      ...prev,
                                      [line.product_id]: {
                                        ...d,
                                        shortage_base_qty: e.target.value,
                                      },
                                    }))
                                  }
                                  className="w-full rounded border border-border bg-surface px-2.5 py-1.5 text-sm text-on-surface tabular-nums"
                                />
                              </label>
                              <label className="space-y-0.5">
                                <span className="text-[11px] text-text-muted">
                                  Đóng chênh lệch không giao bù
                                </span>
                                <input
                                  type="number"
                                  min={0}
                                  value={d.close_discrepancy_qty}
                                  onChange={(e) =>
                                    setReceiptDrafts((prev) => ({
                                      ...prev,
                                      [line.product_id]: {
                                        ...d,
                                        close_discrepancy_qty: e.target.value,
                                      },
                                    }))
                                  }
                                  className="w-full rounded border border-border bg-surface px-2.5 py-1.5 text-sm text-on-surface tabular-nums"
                                />
                              </label>
                              <label className="space-y-0.5">
                                <span className="text-[11px] text-text-muted">
                                  Đơn giá thực tế ({line.purchase_unit})
                                </span>
                                <input
                                  type="number"
                                  min={0}
                                  step="100"
                                  value={d.actual_unit_price_purchase}
                                  onChange={(e) =>
                                    setReceiptDrafts((prev) => ({
                                      ...prev,
                                      [line.product_id]: {
                                        ...d,
                                        actual_unit_price_purchase: e.target.value,
                                      },
                                    }))
                                  }
                                  className="w-full rounded border border-border bg-surface px-2.5 py-1.5 text-sm text-on-surface tabular-nums"
                                  data-testid={`grn-unit-price-${line.external_product_id}`}
                                />
                              </label>
                              <label className="space-y-0.5">
                                <span className="text-[11px] text-text-muted">
                                  Chi phí vận chuyển / bốc xếp (đ)
                                </span>
                                <input
                                  type="number"
                                  min={0}
                                  step="100"
                                  value={d.landed_extra_cost_amount}
                                  onChange={(e) =>
                                    setReceiptDrafts((prev) => ({
                                      ...prev,
                                      [line.product_id]: {
                                        ...d,
                                        landed_extra_cost_amount: e.target.value,
                                      },
                                    }))
                                  }
                                  className="w-full rounded border border-border bg-surface px-2.5 py-1.5 text-sm text-on-surface tabular-nums"
                                  data-testid={`grn-extra-cost-${line.external_product_id}`}
                                />
                              </label>
                            </div>
                            {Number(d.accepted_base_qty) > 0 ? (
                              <>
                                <ReceiptLotsEditor
                                  line={line}
                                  locationId={po.destination_location_id}
                                  accepted={Number(d.accepted_base_qty)}
                                  lots={d.lots}
                                  onChange={(lots) =>
                                    setReceiptDrafts((prev) => ({
                                      ...prev,
                                      [line.product_id]: { ...d, lots },
                                    }))
                                  }
                                />
                                <p className="rounded-md bg-surface-subtle px-2.5 py-1.5 text-[11px] text-text-secondary tabular-nums">
                                  Sau khi ghi sổ: tồn tại {po.destination_location_name} tăng{" "}
                                  <strong>
                                    {formatNumberVi(Number(d.accepted_base_qty))} {line.base_stock_unit}
                                  </strong>
                                  , giá trị kho tăng{" "}
                                  <strong>{formatCurrency(eff.totalLineCost, "VND")}</strong>.
                                </p>
                              </>
                            ) : null}
                          </div>
                        );
                      })}
                  </div>

                  {po.total_ordered_amount !== null ? (
                    <div className="space-y-2 rounded-lg border border-border bg-surface p-3">
                      <p className="text-xs font-semibold text-on-surface">
                        Thanh toán &amp; Trừ tiền dòng tiền cho phiếu nhận này
                      </p>
                      <div className="grid grid-cols-1 gap-2 sm:grid-cols-3">
                        <select
                          aria-label="Chế độ thanh toán phiếu nhận"
                          value={receiptSettlementMode}
                          onChange={(e) =>
                            setReceiptSettlementMode(e.target.value as SettlementMode)
                          }
                          className="h-9 rounded-lg border border-border-strong bg-surface px-2.5 text-xs font-semibold text-on-surface"
                        >
                          <option value="PAY_FULL">Thanh toán đủ ngay (100%)</option>
                          <option value="PAY_PARTIAL">Trả trước một phần</option>
                          <option value="CREDIT_PAY_LATER">Ghi công nợ trả sau</option>
                        </select>
                        {receiptSettlementMode !== "CREDIT_PAY_LATER" ? (
                          <select
                            aria-label="Hình thức chi tiền"
                            value={receiptPaymentMethod}
                            onChange={(e) =>
                              setReceiptPaymentMethod(
                                e.target.value as DisbursementPaymentMethod,
                              )
                            }
                            className="h-9 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                          >
                            <option value="BANK_TRANSFER">Chuyển khoản</option>
                            <option value="CASH">Tiền mặt</option>
                          </select>
                        ) : null}
                        {receiptSettlementMode === "PAY_PARTIAL" ? (
                          <input
                            type="number"
                            min={1}
                            step={1}
                            value={receiptUpfrontPaid}
                            onChange={(e) => setReceiptUpfrontPaid(e.target.value)}
                            placeholder="Số tiền trả trước (VND)"
                            className="h-9 rounded-lg border border-border-strong bg-surface px-2.5 font-mono text-xs text-on-surface tabular-nums"
                          />
                        ) : receiptSettlementMode === "CREDIT_PAY_LATER" ? (
                          <input
                            type="date"
                            value={receiptDueDate}
                            onChange={(e) => setReceiptDueDate(e.target.value)}
                            aria-label="Ngày hẹn trả nợ"
                            className="h-9 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums"
                          />
                        ) : null}
                      </div>
                    </div>
                  ) : null}

                  <div className="flex justify-end gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      onClick={() => setShowReceiptForm(false)}
                    >
                      Đóng
                    </Button>
                    <Button
                      type="submit"
                      size="sm"
                      disabled={submittingAction}
                      data-testid="grn-submit-btn"
                    >
                      <FileCheck2 className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Ghi sổ phiếu nhận hàng</span>
                    </Button>
                  </div>
                </form>
              ) : null}

              {/* PO Lines */}
              <section aria-label="Chi tiết mặt hàng đặt mua">
                <h3 className="text-sm font-semibold text-on-surface">
                  Mặt hàng đặt mua ({po.lines.length})
                </h3>
                <div className="mt-2 space-y-2">
                  {po.lines.map((line) => (
                    <div
                      key={line.product_id}
                      className="rounded-lg border border-border bg-surface p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div>
                          <p className="font-semibold text-on-surface">
                            {line.product_name}
                          </p>
                          <p className="font-mono text-[11px] text-text-muted">
                            {line.product_code || line.external_product_id} · Đặt{" "}
                            {formatNumberVi(line.ordered_purchase_qty)}{" "}
                            {line.purchase_unit} (×
                            {formatNumberVi(line.unit_conversion_factor)} ={" "}
                            {formatNumberVi(line.ordered_base_qty)}{" "}
                            {line.base_stock_unit})
                          </p>
                        </div>
                        <div className="text-right tabular-nums">
                          <p className="font-semibold text-on-surface">
                            {formatCostVnd(line.line_ordered_amount)}
                          </p>
                          <p className="text-[11px] text-text-muted">
                            Đơn giá cơ sở:{" "}
                            {formatCostVnd(line.po_unit_cost_base)}
                          </p>
                        </div>
                      </div>
                      <div className="mt-2 flex flex-wrap gap-3 border-t border-border/60 pt-2 text-[11px] text-text-secondary tabular-nums">
                        <span>
                          Thực nhận:{" "}
                          <strong className="text-secondary">
                            {formatNumberVi(line.received_accepted_base_qty)}
                          </strong>
                        </span>
                        <span>
                          Còn chờ:{" "}
                          <strong className="text-warning-text">
                            {formatNumberVi(line.remaining_base_qty)}
                          </strong>
                        </span>
                        {line.damaged_at_receipt_base_qty > 0 ? (
                          <span>
                            Hư hỏng: {formatNumberVi(line.damaged_at_receipt_base_qty)}
                          </span>
                        ) : null}
                        {line.shortage_at_receipt_base_qty > 0 ? (
                          <span>
                            Thiếu giao: {formatNumberVi(line.shortage_at_receipt_base_qty)}
                          </span>
                        ) : null}
                        {line.returned_to_vendor_base_qty > 0 ? (
                          <span>
                            Đã trả nhà cung cấp: {formatNumberVi(line.returned_to_vendor_base_qty)}
                          </span>
                        ) : null}
                      </div>
                    </div>
                  ))}
                </div>
              </section>

              {/* Posted Receipts + Vendor Return */}
              <section aria-label="Phiếu nhận hàng đã ghi sổ">
                <h3 className="flex items-center gap-1.5 text-sm font-semibold text-on-surface">
                  <Truck className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>Phiếu nhận hàng đã ghi sổ ({po.receipts.length})</span>
                </h3>
                {po.receipts.length === 0 ? (
                  <p className="mt-2 rounded-lg border border-dashed border-border p-3 text-xs text-text-muted">
                    Chưa có phiếu nhận hàng nào cho đơn mua này.
                  </p>
                ) : (
                  <div className="mt-2 space-y-2.5">
                    {po.receipts.map((rec) => {
                      const canReturnAny =
                        canWrite &&
                        rec.lines.some((l) => l.returnable_remaining_base_qty > 0);
                      const isReturningThis = returnReceiptId === rec.receipt_id;
                      return (
                        <div
                          key={rec.receipt_id}
                          className="space-y-2 rounded-lg border border-border bg-surface p-3 text-xs"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <span className="font-mono font-semibold text-on-surface">
                                {rec.receipt_code}
                              </span>
                              <Badge variant="success">
                                +{formatNumberVi(rec.total_accepted_base_qty)} thực nhận
                              </Badge>
                              <Badge variant="neutral">
                                {getPaymentSettlementLabelVi(
                                  rec.payment_settlement_status,
                                )}
                              </Badge>
                            </div>
                            <span className="font-semibold text-on-surface tabular-nums">
                              {formatCostVnd(rec.total_actual_cost_amount)}
                            </span>
                          </div>
                          <p className="text-[11px] text-text-muted">
                            Nhận bởi {rec.received_by_display_name} ·{" "}
                            {formatDateTimeVi(rec.received_at)}
                            {rec.supplier_delivery_ref
                              ? ` · Phiếu giao ${rec.supplier_delivery_ref}`
                              : ""}
                          </p>
                          <div className="space-y-1 border-t border-border/60 pt-2">
                            {rec.lines.map((l) => (
                              <div
                                key={l.product_id}
                                className="flex flex-wrap items-center justify-between gap-2 text-[11px]"
                              >
                                <span className="text-text-secondary">
                                  {l.product_name}: +{formatNumberVi(l.accepted_base_qty)}{" "}
                                  {l.base_stock_unit} (còn trả được{" "}
                                  {formatNumberVi(l.returnable_remaining_base_qty)})
                                </span>
                                <span className="font-mono text-on-surface tabular-nums">
                                  Đơn giá vốn:{" "}
                                  {formatCostVnd(l.actual_unit_cost_base)}
                                </span>
                                {l.lots?.length ? (
                                  <ul className="w-full space-y-1">
                                    {l.lots.map((lot) => (
                                      <li
                                        key={lot.lot_id}
                                        className="flex flex-wrap items-center gap-2 text-text-secondary tabular-nums"
                                      >
                                        <LotName lot={lot} />
                                        <span>Nhập {formatNumberVi(lot.quantity)}</span>
                                      </li>
                                    ))}
                                  </ul>
                                ) : null}
                              </div>
                            ))}
                          </div>
                          {canReturnAny ? (
                            <div className="pt-1">
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                onClick={() => {
                                  setReturnReceiptId(
                                    isReturningThis ? null : rec.receipt_id,
                                  );
                                  setReturnReason("");
                                  setReturnQtyMap({});
                                }}
                                data-testid={`po-open-vret-${rec.receipt_code}`}
                              >
                                <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>
                                  {isReturningThis
                                    ? "Đóng biểu mẫu trả nhà cung cấp"
                                    : "Xuất trả nhà cung cấp"}
                                </span>
                              </Button>
                            </div>
                          ) : null}

                          {isReturningThis ? (
                            <form
                              onSubmit={(e) =>
                                void handlePostVendorReturn(e, rec.receipt_id)
                              }
                              className="space-y-2 rounded-lg border border-warning-border bg-warning-bg/30 p-3"
                            >
                              <p className="font-semibold text-on-surface">
                                Xuất trả hàng theo đơn giá vốn của {rec.receipt_code}
                              </p>
                              <input
                                type="text"
                                required
                                value={returnReason}
                                onChange={(e) => setReturnReason(e.target.value)}
                                placeholder="Lý do xuất trả nhà cung cấp..."
                                className="w-full rounded border border-border bg-surface px-2.5 py-1.5 text-sm text-on-surface"
                                data-testid="vret-reason-input"
                              />
                              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                                {rec.lines
                                  .filter((l) => l.returnable_remaining_base_qty > 0)
                                  .map((l) => returnChoices(l).length > 1 ? (
                                    <fieldset key={l.product_id} className="space-y-1.5 sm:col-span-2">
                                      <legend className="text-[11px] text-text-secondary">
                                        {l.product_name}: chọn lô trả (tối đa{" "}
                                        {formatNumberVi(l.returnable_remaining_base_qty)})
                                      </legend>
                                      {returnChoices(l).map((lot) => {
                                        const key = `${l.product_id}|${lot?.lot_id ?? NO_LOT}`;
                                        return (
                                          <label
                                            key={key}
                                            className="flex flex-wrap items-center justify-between gap-2"
                                          >
                                            <LotName lot={lot} />
                                            <input
                                              type="number"
                                              inputMode="numeric"
                                              min={0}
                                              max={lot?.remaining_quantity ?? l.returnable_remaining_base_qty}
                                              value={returnQtyMap[key] ?? "0"}
                                              onChange={(e) =>
                                                setReturnQtyMap((prev) => ({
                                                  ...prev,
                                                  [key]: e.target.value,
                                                }))
                                              }
                                              aria-label={`Số lượng trả của lô ${lot?.lot_code ?? "chưa rõ"}`}
                                              className="w-24 rounded border border-border bg-surface px-2.5 py-1.5 text-right text-sm text-on-surface tabular-nums"
                                              data-testid={`vret-lot-qty-${lot?.lot_code ?? NO_LOT}`}
                                            />
                                          </label>
                                        );
                                      })}
                                    </fieldset>
                                  ) : (
                                    <label key={l.product_id} className="space-y-0.5">
                                      <span className="text-[11px] text-text-secondary">
                                        {l.product_name} (tối đa{" "}
                                        {formatNumberVi(l.returnable_remaining_base_qty)})
                                      </span>
                                      <input
                                        type="number"
                                        min={0}
                                        max={l.returnable_remaining_base_qty}
                                        value={returnQtyMap[l.product_id] ?? "0"}
                                        onChange={(e) =>
                                          setReturnQtyMap((prev) => ({
                                            ...prev,
                                            [l.product_id]: e.target.value,
                                          }))
                                        }
                                        className="w-full rounded border border-border bg-surface px-2.5 py-1.5 text-sm text-on-surface tabular-nums"
                                        data-testid={`vret-qty-${l.external_product_id}`}
                                      />
                                    </label>
                                  ))}
                              </div>
                              <div className="flex justify-end gap-2">
                                <Button
                                  type="submit"
                                  size="sm"
                                  disabled={submittingAction}
                                  data-testid="vret-submit-btn"
                                >
                                  Ghi sổ phiếu xuất trả
                                </Button>
                              </div>
                            </form>
                          ) : null}
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>

              {/* PO Events */}
              {po.events.length > 0 ? (
                <section aria-label="Lịch sử xử lý chứng từ">
                  <h3 className="flex items-center gap-1.5 text-sm font-semibold text-on-surface">
                    <AlertTriangle className="h-4 w-4 text-text-muted" aria-hidden="true" />
                    <span>Nhật ký chứng từ ({po.events.length})</span>
                  </h3>
                  <div className="mt-2 divide-y divide-border rounded-lg border border-border bg-surface text-xs">
                    {po.events.map((ev) => (
                      <div
                        key={ev.event_id}
                        className="flex flex-wrap items-center justify-between gap-2 px-3 py-2"
                      >
                        <div>
                          <span className="font-medium text-on-surface">
                            {ev.note}
                          </span>
                          <p className="text-[11px] text-text-muted">
                            {ev.actor_display_name}
                            {ev.reference_code ? ` · ${ev.reference_code}` : ""}
                          </p>
                        </div>
                        <span className="text-[11px] text-text-muted tabular-nums">
                          {formatDateTimeVi(ev.created_at)}
                        </span>
                      </div>
                    ))}
                  </div>
                </section>
              ) : null}
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
