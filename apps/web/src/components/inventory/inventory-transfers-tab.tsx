"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowRight,
  Check,
  CheckCircle2,
  Loader2,
  Minus,
  PackageCheck,
  Plus,
  Send,
  Trash2,
  Truck,
  XCircle,
} from "lucide-react";
import {
  getDiscrepancyResolutionLabel,
  getTransferStatusMeta,
} from "@/components/inventory/inventory-helpers";
import { InventoryTransferDispatchPanel } from "@/components/inventory/inventory-transfer-dispatch-panel";
import { LotName } from "@/components/inventory/lot-parts";
import {
  InventoryProductCombobox,
  type InventoryProductOption,
} from "@/components/inventory/inventory-product-combobox";
import { Badge } from "@/components/ui/badge";
import { Pager } from "@/components/ui/pager";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  cancelStockTransfer,
  createStockTransfer,
  fetchStockBalanceDetail,
  fetchStockTransfer,
  quickExecuteStockTransfer,
  receiveStockTransfer,
} from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn, createClientActionKey } from "@/lib/utils";
import type {
  LotLabel,
  QuickTransferMode,
  StockBalanceRow,
  StockLocationOption,
  StockTransferItem,
  StockTransferLineItem,
  TransferDiscrepancyResolution,
  TransferReceiptLineInput,
} from "@/types/inventory";

export interface TransferPrefillDraft {
  fromDecision?: boolean;
  sourceId?: string;
  destinationId?: string;
  productId?: string;
  qty?: number | null;
  centralQty?: number | null;
  branchQty?: number | null;
  dailyRate?: number | null;
}

interface DraftTransferLine {
  key: string;
  productId: string;
  quantity: string;
}

interface LivePairStock {
  sourceSellable: number | null;
  destSellable: number | null;
  unit: string;
  productName: string;
  productCode: string | null;
}

interface InventoryTransfersTabProps {
  canAdjust: boolean;
  isSystemScope?: boolean;
  locations: StockLocationOption[];
  balances: StockBalanceRow[];
  transfers: StockTransferItem[];
  /** Phiếu được mở từ một liên kết khác, đưa lên đầu tầm nhìn. */
  focusTransferId?: string;
  /** Opens the form filled in, for a link from /decisions or a product. */
  draft?: TransferPrefillDraft;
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
  /** Lots on the way, plus goods without a lot. Asked one by one only when there are several. */
  parts: ReceiveDraftPart[];
}

interface ReceiveDraftPart {
  lot: LotLabel | null;
  remaining: number;
  received_qty: string;
  discrepancy_qty: string;
}

function partsOnTheWay(line: StockTransferLineItem): ReceiveDraftPart[] {
  const sources: { lot: LotLabel | null; remaining: number }[] = [
    ...(line.lots ?? []).map((lot) => ({ lot, remaining: lot.remaining_in_transit_qty })),
    { lot: null, remaining: line.unlotted_in_transit_qty ?? 0 },
  ];
  return sources
    .filter((source) => source.remaining > 0)
    .map((source) => ({
      ...source,
      received_qty: String(source.remaining),
      discrepancy_qty: "0",
    }));
}

const sumOf = (parts: ReceiveDraftPart[], field: "received_qty" | "discrepancy_qty") =>
  String(parts.reduce((sum, part) => sum + Number(part[field] || "0"), 0));

const PAGE_SIZE = 10;

export function InventoryTransfersTab({
  canAdjust,
  isSystemScope = false,
  locations,
  balances,
  transfers,
  focusTransferId,
  draft,
  onRefreshAll,
}: InventoryTransfersTabProps) {
  const scrolledTo = useRef<string | null>(null);
  const quickExecKeyRef = useRef<string>(createClientActionKey("qtrf"));
  const [pickedPage, setPickedPage] = useState<number | null>(null);
  const pages = Math.max(1, Math.ceil(transfers.length / PAGE_SIZE));
  // A link to one transfer opens the page that transfer is on
  const focusIndex = transfers.findIndex((item) => item.transfer_id === focusTransferId);
  const page = Math.min(pages, pickedPage ?? Math.floor(Math.max(0, focusIndex) / PAGE_SIZE) + 1);
  const activeNonUnknownLocations = useMemo(
    () => locations.filter((l) => !l.is_system_unknown),
    [locations],
  );
  const [liveStockByProduct, setLiveStockByProduct] = useState<Record<string, LivePairStock>>({});

  const distinctProducts = useMemo<InventoryProductOption[]>(() => {
    const map = new Map<string, InventoryProductOption>();
    for (const b of balances) {
      map.set(b.external_product_id, {
        external_product_id: b.external_product_id,
        product_code: b.product_code,
        product_name: b.product_name,
      });
    }
    for (const [extId, info] of Object.entries(liveStockByProduct)) {
      if (!map.has(extId) && info.productName) {
        map.set(extId, {
          external_product_id: extId,
          product_code: info.productCode,
          product_name: info.productName,
        });
      }
    }
    return Array.from(map.values()).sort((a, b) =>
      a.product_name.localeCompare(b.product_name, "vi"),
    );
  }, [balances, liveStockByProduct]);

  const [showCreateForm, setShowCreateForm] = useState(draft !== undefined && canAdjust);
  const warehouse = activeNonUnknownLocations.find((place) => place.location_type === "WAREHOUSE");
  const [srcLocId, setSrcLocId] = useState(draft?.sourceId ?? "");
  const [dstLocId, setDstLocId] = useState(draft?.destinationId ?? "");
  const [transferLines, setTransferLines] = useState<DraftTransferLine[]>(() => [
    {
      key: "line-0",
      productId: draft?.productId ?? "",
      quantity: String(draft?.qty && draft.qty > 0 ? Math.trunc(draft.qty) : 1),
    },
  ]);
  const [transferNote, setTransferNote] = useState(() =>
    draft?.fromDecision ? "Điều chuyển bổ sung hàng từ Kho tổng theo Hỗ trợ quyết định" : "",
  );
  const [busyActionId, setBusyActionId] = useState<string | null>(null);
  const [expandedTransfers, setExpandedTransfers] = useState<Record<string, boolean>>({});
  const [details, setDetails] = useState<Record<string, StockTransferItem>>({});
  const [feedback, setFeedback] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);

  const [receivingTransfer, setReceivingTransfer] =
    useState<StockTransferItem | null>(null);
  const [receiveLines, setReceiveLines] = useState<ReceiveDraftLine[]>([]);
  const [receiveNote, setReceiveNote] = useState("");
  // Kept until the server answers, so pressing again after a lost reply never receives the goods twice.
  const receiveKey = useRef("");
  const [dispatchingTransfer, setDispatchingTransfer] = useState<StockTransferItem | null>(null);
  const [cancellingId, setCancellingId] = useState<string | null>(null);
  const [cancelReason, setCancelReason] = useState("");
  const ownLocationIds = useMemo(
    () => new Set(locations.map((l) => l.location_id)),
    [locations],
  );

  // Sync draft prefill cleanly whenever draft URL params change
  const draftSignature = draft
    ? `${draft.fromDecision ? "1" : "0"}|${draft.sourceId ?? ""}|${draft.destinationId ?? ""}|${draft.productId ?? ""}|${draft.qty ?? ""}`
    : "";
  const lastDraftSigRef = useRef(draftSignature);
  useEffect(() => {
    if (!draft || draftSignature === lastDraftSigRef.current) return;
    lastDraftSigRef.current = draftSignature;
    if (canAdjust) setShowCreateForm(true);
    if (draft.sourceId) setSrcLocId(draft.sourceId);
    if (draft.destinationId) setDstLocId(draft.destinationId);
    if (draft.productId || draft.qty) {
      setTransferLines([
        {
          key: `line-${Date.now()}`,
          productId: draft.productId ?? "",
          quantity: String(draft.qty && draft.qty > 0 ? Math.trunc(draft.qty) : 1),
        },
      ]);
    }
    if (draft.fromDecision) {
      setTransferNote("Điều chuyển bổ sung hàng từ Kho tổng theo Hỗ trợ quyết định");
    }
  }, [canAdjust, draft, draftSignature]);

  const effectiveSrcLoc =
    (srcLocId && activeNonUnknownLocations.some((l) => l.location_id === srcLocId) ? srcLocId : "") ||
    (warehouse ?? activeNonUnknownLocations[0])?.location_id ||
    "";
  const effectiveDstLoc =
    (dstLocId &&
    dstLocId !== effectiveSrcLoc &&
    activeNonUnknownLocations.some((l) => l.location_id === dstLocId)
      ? dstLocId
      : "") ||
    activeNonUnknownLocations.find((l) => l.location_id !== effectiveSrcLoc)
      ?.location_id ||
    "";

  const srcLocationObj = activeNonUnknownLocations.find((l) => l.location_id === effectiveSrcLoc);
  const dstLocationObj = activeNonUnknownLocations.find((l) => l.location_id === effectiveDstLoc);
  const canSendFromSource = canAdjust && (isSystemScope || ownLocationIds.has(effectiveSrcLoc));
  const canExecuteImmediate =
    canSendFromSource && (isSystemScope || ownLocationIds.has(effectiveDstLoc));

  // Fetch live sellable stock for every product in transferLines at source & destination
  const activeLineProductIdsKey = transferLines
    .map((l) => l.productId.trim() || distinctProducts[0]?.external_product_id || "")
    .filter(Boolean)
    .join("|");

  useEffect(() => {
    if (!showCreateForm || !effectiveSrcLoc || !effectiveDstLoc || !activeLineProductIdsKey) {
      return;
    }
    const productIds = Array.from(new Set(activeLineProductIdsKey.split("|").filter(Boolean)));
    const controller = new AbortController();
    let cancelled = false;

    void Promise.all(
      productIds.map(async (pid) => {
        const [srcRes, dstRes] = await Promise.allSettled([
          fetchStockBalanceDetail(effectiveSrcLoc, pid, controller.signal),
          fetchStockBalanceDetail(effectiveDstLoc, pid, controller.signal),
        ]);
        const srcBal = srcRes.status === "fulfilled" ? srcRes.value.balance : null;
        const dstBal = dstRes.status === "fulfilled" ? dstRes.value.balance : null;
        const fallbackBal = balances.find((b) => b.external_product_id === pid) ?? null;
        const info: LivePairStock = {
          sourceSellable:
            srcBal?.sellable_quantity ??
            balances.find(
              (b) => b.location_id === effectiveSrcLoc && b.external_product_id === pid,
            )?.sellable_quantity ??
            (draft?.productId === pid && draft.centralQty !== null && draft.centralQty !== undefined
              ? draft.centralQty
              : null),
          destSellable:
            dstBal?.sellable_quantity ??
            balances.find(
              (b) => b.location_id === effectiveDstLoc && b.external_product_id === pid,
            )?.sellable_quantity ??
            (draft?.productId === pid && draft.branchQty !== null && draft.branchQty !== undefined
              ? draft.branchQty
              : null),
          unit: srcBal?.unit || dstBal?.unit || fallbackBal?.unit || "đơn vị",
          productName:
            srcBal?.product_name || dstBal?.product_name || fallbackBal?.product_name || pid,
          productCode:
            srcBal?.product_code ?? dstBal?.product_code ?? fallbackBal?.product_code ?? null,
        };
        return [pid, info] as const;
      }),
    ).then((entries) => {
      if (cancelled || controller.signal.aborted) return;
      setLiveStockByProduct((prev) => {
        const next = { ...prev };
        for (const [pid, info] of entries) {
          next[pid] = info;
        }
        return next;
      });
    });

    return () => {
      cancelled = true;
      controller.abort();
    };
  }, [
    activeLineProductIdsKey,
    balances,
    draft?.branchQty,
    draft?.centralQty,
    draft?.productId,
    effectiveDstLoc,
    effectiveSrcLoc,
    showCreateForm,
  ]);

  const resolvedTransferLines = useMemo(() => {
    return transferLines.map((line) => {
      const pid = line.productId.trim() || distinctProducts[0]?.external_product_id || "";
      const qty = Math.max(0, Math.trunc(Number(line.quantity || "0")));
      const live = liveStockByProduct[pid];
      const srcFallback =
        balances.find((b) => b.location_id === effectiveSrcLoc && b.external_product_id === pid)
          ?.sellable_quantity ??
        (draft?.productId === pid ? draft.centralQty ?? null : null);
      const dstFallback =
        balances.find((b) => b.location_id === effectiveDstLoc && b.external_product_id === pid)
          ?.sellable_quantity ??
        (draft?.productId === pid ? draft.branchQty ?? null : null);
      const sourceSellable = live?.sourceSellable ?? srcFallback;
      const destSellable = live?.destSellable ?? dstFallback;
      const unit = live?.unit || "đơn vị";
      const productName =
        live?.productName ||
        distinctProducts.find((p) => p.external_product_id === pid)?.product_name ||
        pid;
      return {
        ...line,
        effectiveProductId: pid,
        qty,
        sourceSellable,
        destSellable,
        unit,
        productName,
        exceedsSource: sourceSellable !== null && qty > sourceSellable,
      };
    });
  }, [
    balances,
    distinctProducts,
    draft?.branchQty,
    draft?.centralQty,
    draft?.productId,
    effectiveDstLoc,
    effectiveSrcLoc,
    liveStockByProduct,
    transferLines,
  ]);

  const totalTransferUnits = resolvedTransferLines.reduce((sum, l) => sum + l.qty, 0);
  const hasAnyLineProblem = resolvedTransferLines.some(
    (l) => !l.effectiveProductId || l.qty <= 0 || l.exceedsSource,
  );
  const primaryTransferLine = resolvedTransferLines[0] ?? null;

  function updateTransferLine(idx: number, patch: Partial<DraftTransferLine>) {
    setTransferLines((prev) =>
      prev.map((item, i) => (i === idx ? { ...item, ...patch } : item)),
    );
    setFeedback(null);
  }

  function stepTransferLineQty(idx: number, delta: number, maxAvail: number | null) {
    setTransferLines((prev) =>
      prev.map((item, i) => {
        if (i !== idx) return item;
        const cur = Math.max(0, Math.trunc(Number(item.quantity || "0")));
        let next = Math.max(1, cur + delta);
        if (maxAvail !== null && maxAvail > 0) {
          next = Math.min(maxAvail, next);
        }
        return { ...item, quantity: String(next) };
      }),
    );
    setFeedback(null);
  }

  function addTransferLine() {
    const used = new Set(resolvedTransferLines.map((l) => l.effectiveProductId));
    const nextProd = distinctProducts.find((p) => !used.has(p.external_product_id));
    setTransferLines((prev) => [
      ...prev,
      {
        key: `line-${Date.now()}-${prev.length}`,
        productId: nextProd?.external_product_id ?? "",
        quantity: "10",
      },
    ]);
  }

  function removeTransferLine(idx: number) {
    setTransferLines((prev) => (prev.length > 1 ? prev.filter((_, i) => i !== idx) : prev));
  }

  function validateTransferLines(): { product_id: string; quantity: number }[] | null {
    if (!effectiveSrcLoc || !effectiveDstLoc || effectiveSrcLoc === effectiveDstLoc) {
      setFeedback({
        kind: "error",
        text: "Kho xuất và cơ sở nhận phải là hai đơn vị hợp lệ và khác nhau.",
      });
      return null;
    }
    const seen = new Set<string>();
    const out: { product_id: string; quantity: number }[] = [];
    for (const line of resolvedTransferLines) {
      if (!line.effectiveProductId) {
        setFeedback({ kind: "error", text: "Vui lòng chọn sản phẩm cần điều chuyển." });
        return null;
      }
      if (seen.has(line.effectiveProductId)) {
        setFeedback({
          kind: "error",
          text: `Sản phẩm '${line.productName}' bị trùng lặp trong cùng chuyến điều chuyển.`,
        });
        return null;
      }
      seen.add(line.effectiveProductId);
      if (!Number.isInteger(line.qty) || line.qty <= 0) {
        setFeedback({
          kind: "error",
          text: "Số lượng điều chuyển phải là số nguyên lớn hơn 0.",
        });
        return null;
      }
      if (line.exceedsSource && line.sourceSellable !== null) {
        setFeedback({
          kind: "error",
          text: `Kho xuất chỉ còn bán được ${formatNumberVi(line.sourceSellable)} ${line.unit} cho '${line.productName}'.`,
        });
        return null;
      }
      out.push({ product_id: line.effectiveProductId, quantity: line.qty });
    }
    return out;
  }

  const handleQuickExecute = async (mode: QuickTransferMode) => {
    if (!canAdjust) return;
    const validLines = validateTransferLines();
    if (!validLines) return;
    setBusyActionId(mode === "EXECUTE_IMMEDIATELY" ? "quick-execute" : "quick-dispatch");
    setFeedback(null);
    try {
      const res = await quickExecuteStockTransfer({
        source_location_id: effectiveSrcLoc,
        destination_location_id: effectiveDstLoc,
        mode,
        note: transferNote.trim() || null,
        idempotency_key: quickExecKeyRef.current,
        lines: validLines,
      });
      quickExecKeyRef.current = createClientActionKey("qtrf");
      setShowCreateForm(false);
      setTransferNote("");
      setTransferLines([{ key: "line-reset", productId: "", quantity: "1" }]);
      await onRefreshAll();
      setFeedback({
        kind: "success",
        text: res.summary_vi,
      });
    } catch (error) {
      quickExecKeyRef.current = createClientActionKey("qtrf");
      setFeedback({
        kind: "error",
        text: formatUserFacingError(
          error,
          "Không thể thực hiện điều chuyển kho lúc này. Vui lòng thử lại.",
        ),
      });
    } finally {
      setBusyActionId(null);
    }
  };

  const handleCreateTransfer = async (
    event: React.FormEvent<HTMLFormElement>,
  ) => {
    event.preventDefault();
    if (!canAdjust) return;
    const validLines = validateTransferLines();
    if (!validLines) return;
    setBusyActionId("create-transfer");
    setFeedback(null);
    try {
      const created = await createStockTransfer({
        source_location_id: effectiveSrcLoc,
        destination_location_id: effectiveDstLoc,
        note: transferNote.trim() || null,
        lines: validLines.map((l) => ({
          product_id: l.product_id,
          requested_qty: l.quantity,
        })),
      });
      setShowCreateForm(false);
      setTransferNote("");
      setTransferLines([{ key: "line-reset", productId: "", quantity: "1" }]);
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

  const handleCancel = async (event: React.FormEvent<HTMLFormElement>, trf: StockTransferItem) => {
    event.preventDefault();
    const reason = cancelReason.trim();
    if (!canAdjust || reason.length < 3) return;
    setBusyActionId(`cancel-${trf.transfer_id}`);
    setFeedback(null);
    try {
      const updated = await cancelStockTransfer(trf.transfer_id, reason);
      setCancellingId(null);
      setCancelReason("");
      await onRefreshAll();
      setFeedback({
        kind: "success",
        text:
          trf.total_in_transit_units > 0
            ? `Đã trả ${formatNumberVi(trf.total_in_transit_units)} đơn vị của phiếu ${updated.transfer_code} về ${updated.source_location_name}, đúng lô đã xuất.`
            : `Đã hủy phiếu ${updated.transfer_code}.`,
      });
    } catch (error) {
      setFeedback({
        kind: "error",
        text: formatUserFacingError(error, "Không thể hủy phiếu chuyển này."),
      });
    } finally {
      setBusyActionId(null);
    }
  };

  const receiptsOf = (trf: StockTransferItem) => details[trf.transfer_id]?.receipts ?? trf.receipts;

  const toggleLines = async (trf: StockTransferItem, isExpanded: boolean) => {
    if (!isExpanded && trf.lines.length < trf.line_count && !details[trf.transfer_id]) {
      setBusyActionId(`lines_${trf.transfer_id}`);
      try {
        const detail = await fetchStockTransfer(trf.transfer_id);
        setDetails((prev) => ({ ...prev, [trf.transfer_id]: detail }));
      } catch (error) {
        setFeedback({
          kind: "error",
          text: formatUserFacingError(error, "Chưa tải được mặt hàng của phiếu này. Vui lòng thử lại."),
        });
        return;
      } finally {
        setBusyActionId(null);
      }
    }
    setExpandedTransfers((prev) => ({ ...prev, [trf.transfer_id]: !isExpanded }));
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
        parts: partsOnTheWay(l),
      }));
    receiveKey.current = "";
    setDispatchingTransfer(null);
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
        ...(line.parts.length > 1
          ? {
              lots: line.parts
                .map((part) => ({
                  lot_id: part.lot?.lot_id ?? null,
                  received_qty: Number(part.received_qty || "0"),
                  discrepancy_qty: Number(part.discrepancy_qty || "0"),
                }))
                .filter((part) => part.received_qty + part.discrepancy_qty > 0),
            }
          : {}),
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
        idempotency_key: (receiveKey.current ||= createClientActionKey("ui_rcv")),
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
            Phiếu chuyển kho
          </h2>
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
        <Card
          data-testid="create-transfer-form-card"
          className="overflow-hidden border-2 border-primary/35 shadow-sm"
        >
          <CardHeader className="border-b border-primary/15 bg-primary-soft/45 pb-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-primary text-white">
                  <Truck className="h-4 w-4" aria-hidden="true" />
                </span>
                <div>
                  <CardTitle className="text-sm font-bold text-on-surface">
                    {draft?.fromDecision
                      ? "Phiếu Điều Chuyển Từ Kho Tổng Điền Sẵn (Cho Phép Tự Chỉnh Sửa)"
                      : "Lập & Duyệt Phiếu Điều Chuyển Kho Nội Bộ"}
                  </CardTitle>
                  <p className="text-xs text-text-secondary">
                    Luân chuyển hàng sẵn có trong hệ thống — chi phí mua mới{" "}
                    <strong className="text-primary">0 ₫</strong>, tự chọn lô FEFO và cập nhật tồn 2 kho nguyên tử.
                  </p>
                </div>
              </div>
              <span className="inline-flex items-center rounded-full border border-primary/30 bg-surface px-3 py-1 text-xs font-bold text-primary tabular-nums">
                Tiền mặt phải chi thêm: 0 ₫
              </span>
            </div>
          </CardHeader>
          <CardContent className="space-y-4 pt-4">
            <form
              onSubmit={(e) => void handleCreateTransfer(e)}
              className="space-y-4"
            >
              {/* Source & Destination Locations */}
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                <label className="block text-xs">
                  <span className="font-semibold text-text-secondary">
                    Kho xuất hàng (mặc định Kho tổng)
                  </span>
                  <select
                    value={effectiveSrcLoc}
                    onChange={(e) => setSrcLocId(e.target.value)}
                    disabled={busyActionId !== null}
                    className="mt-1 h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm font-medium text-on-surface"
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
                  <span className="font-semibold text-text-secondary">Cơ sở / Kho nhận hàng</span>
                  <select
                    value={effectiveDstLoc}
                    onChange={(e) => setDstLocId(e.target.value)}
                    disabled={busyActionId !== null}
                    className="mt-1 h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm font-medium text-on-surface"
                    data-testid="transfer-dst-select"
                  >
                    {activeNonUnknownLocations.map((loc) => (
                      <option key={loc.location_id} value={loc.location_id}>
                        {loc.location_name} ({loc.location_code})
                      </option>
                    ))}
                  </select>
                </label>
              </div>

              {/* Editable Product Lines */}
              <div className="space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-xs font-semibold text-on-surface">
                    Mặt hàng điều chuyển ({formatNumberVi(resolvedTransferLines.length)} mặt hàng · Tổng{" "}
                    <strong className="tabular-nums">{formatNumberVi(totalTransferUnits)}</strong> đơn vị)
                  </span>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={addTransferLine}
                    disabled={busyActionId !== null}
                    data-testid="transfer-add-line-btn"
                  >
                    <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                    Thêm mặt hàng cùng chuyến xe
                  </Button>
                </div>

                <div className="space-y-2">
                  {resolvedTransferLines.map((line, idx) => (
                    <div
                      key={line.key}
                      className={cn(
                        "grid grid-cols-1 items-end gap-3 rounded-xl border p-3 md:grid-cols-[minmax(0,1.6fr)_168px_minmax(0,1.2fr)_36px]",
                        line.exceedsSource
                          ? "border-danger-border bg-danger-bg/30"
                          : "border-border bg-surface-subtle/40",
                      )}
                    >
                      <div className="block text-xs">
                        <span className="font-medium text-text-secondary">Sản phẩm</span>
                        <InventoryProductCombobox
                          value={line.effectiveProductId}
                          onChange={(nextPid) => updateTransferLine(idx, { productId: nextPid })}
                          initialOptions={distinctProducts}
                          testId={idx === 0 ? "transfer-product-select" : `transfer-product-select-${idx}`}
                        />
                      </div>

                      <div className="block text-xs">
                        <span className="font-medium text-text-secondary">
                          Số lượng chuyển ({line.unit})
                        </span>
                        <div className="mt-1 flex items-center gap-1">
                          <button
                            type="button"
                            aria-label="Giảm số lượng chuyển"
                            data-testid={idx === 0 ? "transfer-qty-dec" : `transfer-qty-dec-${idx}`}
                            disabled={busyActionId !== null || line.qty <= 1}
                            onClick={() => stepTransferLineQty(idx, -1, line.sourceSellable)}
                            className="flex h-9 w-8 shrink-0 cursor-pointer items-center justify-center rounded-lg border border-border-strong bg-surface text-on-surface hover:bg-neutral disabled:opacity-40"
                          >
                            <Minus className="h-3.5 w-3.5" aria-hidden="true" />
                          </button>
                          <input
                            type="number"
                            min={1}
                            max={line.sourceSellable !== null && line.sourceSellable > 0 ? line.sourceSellable : 1000000}
                            value={line.quantity}
                            onChange={(e) => updateTransferLine(idx, { quantity: e.target.value })}
                            disabled={busyActionId !== null}
                            className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2 text-center font-mono text-sm font-bold text-on-surface tabular-nums"
                            data-testid={idx === 0 ? "transfer-qty-input" : `transfer-qty-input-${idx}`}
                          />
                          <button
                            type="button"
                            aria-label="Tăng số lượng chuyển"
                            data-testid={idx === 0 ? "transfer-qty-inc" : `transfer-qty-inc-${idx}`}
                            disabled={
                              busyActionId !== null ||
                              (line.sourceSellable !== null && line.qty >= line.sourceSellable)
                            }
                            onClick={() => stepTransferLineQty(idx, 1, line.sourceSellable)}
                            className="flex h-9 w-8 shrink-0 cursor-pointer items-center justify-center rounded-lg border border-border-strong bg-surface text-on-surface hover:bg-neutral disabled:opacity-40"
                          >
                            <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                          </button>
                        </div>
                      </div>

                      <div className="text-xs tabular-nums">
                        <p className="text-text-secondary">
                          Khả dụng tại kho xuất:{" "}
                          <strong
                            className={cn(
                              "font-bold",
                              line.exceedsSource ? "text-danger-text" : "text-primary",
                            )}
                          >
                            {line.sourceSellable !== null
                              ? `${formatNumberVi(line.sourceSellable)} ${line.unit}`
                              : "—"}
                          </strong>
                        </p>
                        {line.exceedsSource ? (
                          <p className="mt-0.5 font-semibold text-danger-text">
                            Vượt quá tồn khả dụng kho xuất!
                          </p>
                        ) : line.sourceSellable !== null && line.destSellable !== null ? (
                          <p className="mt-0.5 text-text-secondary">
                            Cơ sở nhận:{" "}
                            <strong>{formatNumberVi(line.destSellable)}</strong> →{" "}
                            <strong className="text-emerald-700">
                              {formatNumberVi(line.destSellable + line.qty)} {line.unit}
                            </strong>
                          </p>
                        ) : null}
                      </div>

                      <div className="flex justify-end">
                        {resolvedTransferLines.length > 1 ? (
                          <button
                            type="button"
                            onClick={() => removeTransferLine(idx)}
                            disabled={busyActionId !== null}
                            aria-label="Xóa dòng điều chuyển"
                            className="cursor-pointer rounded-lg p-2 text-text-muted hover:bg-danger-bg hover:text-danger-text"
                          >
                            <Trash2 className="h-4 w-4" aria-hidden="true" />
                          </button>
                        ) : null}
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Before -> After Stock & 0 VND Financial Impact Box */}
              {primaryTransferLine ? (
                <div
                  data-testid="transfer-impact-box"
                  className="grid grid-cols-1 gap-2.5 rounded-xl border border-primary/25 bg-surface-subtle/60 p-3.5 text-xs tabular-nums md:grid-cols-3"
                >
                  <div className="rounded-lg border border-border bg-surface p-3">
                    <span className="font-medium text-text-secondary">
                      Tồn {srcLocationObj?.location_name ?? "Kho tổng"} (Xuất)
                    </span>
                    <p
                      data-testid="transfer-impact-source"
                      className="mt-1 flex flex-wrap items-center gap-1.5 text-sm font-bold text-on-surface"
                    >
                      {primaryTransferLine.sourceSellable !== null ? (
                        <>
                          <span>
                            {formatNumberVi(primaryTransferLine.sourceSellable)} {primaryTransferLine.unit}
                          </span>
                          <ArrowRight className="h-3.5 w-3.5 text-text-muted" aria-hidden="true" />
                          <span
                            className={
                              primaryTransferLine.exceedsSource ? "text-danger-text" : "text-primary"
                            }
                          >
                            {formatNumberVi(
                              Math.max(0, primaryTransferLine.sourceSellable - primaryTransferLine.qty),
                            )}{" "}
                            {primaryTransferLine.unit}
                          </span>
                          <span className="text-xs font-semibold text-amber-800">
                            (−{formatNumberVi(primaryTransferLine.qty)})
                          </span>
                        </>
                      ) : (
                        <span>−{formatNumberVi(primaryTransferLine.qty)} {primaryTransferLine.unit}</span>
                      )}
                    </p>
                  </div>

                  <div className="rounded-lg border border-border bg-surface p-3">
                    <span className="font-medium text-text-secondary">
                      Tồn {dstLocationObj?.location_name ?? "Cơ sở nhận"} (Nhận)
                    </span>
                    <p
                      data-testid="transfer-impact-dest"
                      className="mt-1 flex flex-wrap items-center gap-1.5 text-sm font-bold text-on-surface"
                    >
                      {primaryTransferLine.destSellable !== null ? (
                        <>
                          <span>
                            {formatNumberVi(primaryTransferLine.destSellable)} {primaryTransferLine.unit}
                          </span>
                          <ArrowRight className="h-3.5 w-3.5 text-text-muted" aria-hidden="true" />
                          <span className="text-emerald-700">
                            {formatNumberVi(primaryTransferLine.destSellable + primaryTransferLine.qty)}{" "}
                            {primaryTransferLine.unit}
                          </span>
                          <span className="text-xs font-semibold text-emerald-700">
                            (+{formatNumberVi(primaryTransferLine.qty)})
                          </span>
                        </>
                      ) : (
                        <span className="text-emerald-700">
                          +{formatNumberVi(primaryTransferLine.qty)} {primaryTransferLine.unit}
                        </span>
                      )}
                    </p>
                    {draft?.dailyRate &&
                    draft.dailyRate > 0 &&
                    primaryTransferLine.destSellable !== null ? (
                      <p className="mt-0.5 text-[11px] text-emerald-800">
                        Đủ bán khoảng{" "}
                        <strong>
                          ~{new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 }).format(
                            (primaryTransferLine.destSellable + primaryTransferLine.qty) /
                              draft.dailyRate,
                          )}{" "}
                          ngày
                        </strong>
                      </p>
                    ) : null}
                  </div>

                  <div className="rounded-lg border border-primary/25 bg-primary-soft/45 p-3">
                    <span className="font-semibold text-primary">Tiền mặt phải chi thêm</span>
                    <p
                      data-testid="transfer-impact-cash"
                      className="mt-1 font-mono text-base font-bold text-primary"
                    >
                      0 ₫
                    </p>
                    <p className="mt-0.5 text-[11px] text-text-secondary">
                      Hàng sẵn trong Kho tổng — không trừ quỹ mua hàng
                    </p>
                  </div>
                </div>
              ) : null}

              <label className="block text-xs">
                <span className="font-medium text-text-secondary">Ghi chú điều chuyển</span>
                <input
                  type="text"
                  maxLength={500}
                  placeholder="Ví dụ: Bổ sung hàng cuối tuần từ Kho tổng cho cơ sở"
                  value={transferNote}
                  onChange={(e) => setTransferNote(e.target.value)}
                  disabled={busyActionId !== null}
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface"
                  data-testid="transfer-note-input"
                />
              </label>

              {!canSendFromSource ? (
                <p className="rounded-lg border border-warning-border bg-warning-bg/60 px-3 py-2 text-xs text-warning-text">
                  Tài khoản chi nhánh hiện không có quyền xuất hàng trực tiếp từ{" "}
                  <strong>{srcLocationObj?.location_name ?? "Kho tổng"}</strong>. Vui lòng chọn kho bạn được phân quyền hoặc gửi đề xuất điều chuyển trên trang Hỗ trợ quyết định.
                </p>
              ) : null}

              <div className="flex flex-wrap items-center gap-2 border-t border-border pt-3">
                {canExecuteImmediate ? (
                  <Button
                    type="button"
                    size="md"
                    variant="primary"
                    disabled={busyActionId !== null || hasAnyLineProblem}
                    onClick={() => void handleQuickExecute("EXECUTE_IMMEDIATELY")}
                    data-testid="transfer-quick-execute-btn"
                    className="font-bold shadow-xs"
                  >
                    {busyActionId === "quick-execute" ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        <span>Đang điều chuyển ngay…</span>
                      </>
                    ) : (
                      <>
                        <Check className="h-4 w-4" aria-hidden="true" />
                        <span>
                          Duyệt &amp; Điều Chuyển Ngay ({formatNumberVi(totalTransferUnits)}{" "}
                          {resolvedTransferLines.length === 1 ? primaryTransferLine?.unit : "đơn vị"} · 0 ₫)
                        </span>
                      </>
                    )}
                  </Button>
                ) : null}

                {canSendFromSource ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={busyActionId !== null || hasAnyLineProblem}
                    onClick={() => void handleQuickExecute("DISPATCH_IN_TRANSIT")}
                    data-testid="transfer-dispatch-transit-btn"
                  >
                    {busyActionId === "quick-dispatch" ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    ) : (
                      <Send className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                    <span>Xuất kho đang vận chuyển — chờ cơ sở ký nhận</span>
                  </Button>
                ) : null}

                {canSendFromSource ? (
                  <Button
                    type="submit"
                    size="sm"
                    variant="ghost"
                    disabled={busyActionId !== null || hasAnyLineProblem}
                    data-testid="transfer-submit-btn"
                  >
                    Lưu phiếu nháp
                  </Button>
                ) : null}

                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => setShowCreateForm(false)}
                  disabled={busyActionId !== null}
                  className="ml-auto"
                >
                  Đóng
                </Button>
              </div>
            </form>
          </CardContent>
        </Card>
      ) : null}

      {dispatchingTransfer && canAdjust ? (
        <InventoryTransferDispatchPanel
          key={dispatchingTransfer.transfer_id}
          transfer={dispatchingTransfer}
          onClose={() => setDispatchingTransfer(null)}
          onDispatched={async (updated) => {
            setDispatchingTransfer(null);
            await onRefreshAll();
            setFeedback({
              kind: "success",
              text: `Đã xuất kho phiếu ${updated.transfer_code}: ${formatNumberVi(updated.total_in_transit_units)} đơn vị đang vận chuyển.`,
            });
          }}
        />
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
                    {line.parts.length === 1 ? (
                      <p className="mt-1 text-xs">
                        <LotName lot={line.parts[0].lot} />
                      </p>
                    ) : null}
                  </div>
                  <label className="text-xs md:col-span-2">
                    <span className="text-text-secondary">Thực nhận</span>
                    <input
                      type="number"
                      min={0}
                      max={line.remaining_in_transit_qty}
                      value={line.received_qty}
                      readOnly={line.parts.length > 1}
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
                      readOnly={line.parts.length > 1}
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
                  {line.parts.length > 1 ? (
                    <ul className="space-y-2 border-t border-border pt-2 md:col-span-12">
                      {line.parts.map((part, partIdx) => (
                        <li
                          key={part.lot?.lot_id ?? "none"}
                          className="flex flex-wrap items-end justify-between gap-2 text-xs"
                        >
                          <div className="space-y-0.5">
                            <LotName lot={part.lot} />
                            <p className="text-text-muted tabular-nums">
                              Còn đi đường {formatNumberVi(part.remaining)}
                            </p>
                          </div>
                          <div className="flex gap-2">
                            {(["received_qty", "discrepancy_qty"] as const).map((field) => (
                              <label key={field} className="w-24">
                                <span className="text-text-secondary">
                                  {field === "received_qty" ? "Thực nhận" : "Chênh lệch"}
                                </span>
                                <input
                                  type="number"
                                  inputMode="numeric"
                                  min={0}
                                  max={part.remaining}
                                  value={part[field]}
                                  onChange={(e) =>
                                    setReceiveLines((prev) =>
                                      prev.map((row, i) => {
                                        if (i !== idx) return row;
                                        const parts = row.parts.map((p, j) =>
                                          j === partIdx ? { ...p, [field]: e.target.value } : p,
                                        );
                                        return {
                                          ...row,
                                          parts,
                                          received_qty: sumOf(parts, "received_qty"),
                                          discrepancy_qty: sumOf(parts, "discrepancy_qty"),
                                        };
                                      }),
                                    )
                                  }
                                  className="mt-1 w-full rounded border border-border px-2.5 py-1.5 text-right text-sm tabular-nums"
                                  data-testid={`receive-lot-${field}-${part.lot?.lot_code ?? "none"}`}
                                />
                              </label>
                            ))}
                          </div>
                        </li>
                      ))}
                    </ul>
                  ) : null}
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
        </div>
      ) : (
        <div className="space-y-3" data-testid="transfers-list">
          {transfers.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map((trf) => {
            const stMeta = getTransferStatusMeta(trf.status);
            return (
              <Card
                key={trf.transfer_id}
                data-testid={`transfer-card-${trf.transfer_code}`}
                ref={
                  trf.transfer_id === focusTransferId
                    ? (card: HTMLDivElement | null) => {
                        if (!card || scrolledTo.current === trf.transfer_id) return;
                        scrolledTo.current = trf.transfer_id;
                        card.scrollIntoView({ block: "center" });
                      }
                    : undefined
                }
                className={trf.transfer_id === focusTransferId ? "ring-2 ring-primary" : undefined}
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
                        <span className="text-text-muted">{trf.created_by_display_name}</span>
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
                            onClick={() => {
                              setReceivingTransfer(null);
                              setFeedback(null);
                              setDispatchingTransfer(trf);
                            }}
                            data-testid={`dispatch-transfer-${trf.transfer_code}`}
                          >
                            <Send className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Chọn lô và xuất kho</span>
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
                        {ownLocationIds.has(trf.source_location_id) &&
                        (trf.status === "DRAFT" || trf.total_in_transit_units > 0) ? (
                          <Button
                            type="button"
                            size="sm"
                            variant="ghost"
                            aria-expanded={cancellingId === trf.transfer_id}
                            onClick={() => {
                              setCancelReason("");
                              setCancellingId((prev) =>
                                prev === trf.transfer_id ? null : trf.transfer_id,
                              );
                            }}
                            data-testid={`cancel-transfer-${trf.transfer_code}`}
                          >
                            <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>
                              {trf.total_in_transit_units > 0 ? "Trả hàng về kho xuất" : "Hủy phiếu"}
                            </span>
                          </Button>
                        ) : null}
                      </div>
                    ) : null}
                  </div>

                  {cancellingId === trf.transfer_id ? (
                    <form
                      onSubmit={(e) => void handleCancel(e, trf)}
                      className="flex flex-wrap items-end gap-2 rounded-lg border border-warning-border bg-warning-bg/30 p-3"
                    >
                      <label className="min-w-0 flex-1 basis-56 text-xs">
                        <span className="text-text-secondary">
                          {trf.total_in_transit_units > 0
                            ? `Lý do trả ${formatNumberVi(trf.total_in_transit_units)} đơn vị đang chuyển về ${trf.source_location_name}`
                            : "Lý do hủy phiếu"}
                        </span>
                        <input
                          type="text"
                          required
                          minLength={3}
                          maxLength={200}
                          value={cancelReason}
                          onChange={(e) => setCancelReason(e.target.value)}
                          className="mt-1 w-full rounded border border-border bg-surface px-2.5 py-1.5 text-sm text-on-surface"
                          data-testid="cancel-transfer-reason"
                        />
                      </label>
                      <Button
                        type="submit"
                        size="sm"
                        disabled={busyActionId === `cancel-${trf.transfer_id}`}
                        data-testid="confirm-cancel-transfer-btn"
                      >
                        Xác nhận
                      </Button>
                    </form>
                  ) : null}

                  {(() => {
                    const isExpanded = Boolean(expandedTransfers[trf.transfer_id]);
                    // Nothing left to do on a finished transfer, so its lines wait behind a click
                    const finished = trf.status === "RECEIVED" || trf.status === "CANCELLED";
                    const preview = finished ? 0 : 3;
                    const lines = details[trf.transfer_id]?.lines ?? trf.lines;
                    const visibleLines = isExpanded ? lines : lines.slice(0, preview);
                    return (
                      <>
                        <div className="divide-y divide-border rounded-lg border border-border bg-surface-subtle/50 text-xs empty:hidden">
                          {visibleLines.map((line) => (
                            <div
                              key={line.product_id}
                              className="flex flex-wrap items-center justify-between gap-2 px-3 py-2"
                            >
                              <div>
                                <span className="font-medium text-on-surface">
                                  {line.product_name}
                                </span>{" "}
                                <span className="font-mono text-[11px] font-semibold text-primary">
                                  ({line.product_code || line.external_product_id})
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
                              {line.dispatched_qty > 0 ? (
                                <ul className="w-full space-y-1.5 border-t border-border pt-2">
                                  {(line.lots ?? []).map((lot) => (
                                    <li
                                      key={lot.lot_id}
                                      className="flex flex-wrap items-center justify-between gap-2"
                                    >
                                      <LotName lot={lot} />
                                      <span className="text-text-secondary tabular-nums">
                                        Xuất {formatNumberVi(lot.dispatched_qty)} · Nhận{" "}
                                        {formatNumberVi(lot.received_qty)} · Còn đi đường{" "}
                                        {formatNumberVi(lot.remaining_in_transit_qty)}
                                      </span>
                                    </li>
                                  ))}
                                  {(line.unlotted_dispatched_qty ?? 0) > 0 ? (
                                    <li className="flex flex-wrap items-center justify-between gap-2">
                                      <LotName lot={null} />
                                      <span className="text-text-secondary tabular-nums">
                                        Xuất {formatNumberVi(line.unlotted_dispatched_qty ?? 0)} · Còn đi đường{" "}
                                        {formatNumberVi(line.unlotted_in_transit_qty ?? 0)}
                                      </span>
                                    </li>
                                  ) : null}
                                </ul>
                              ) : null}
                            </div>
                          ))}
                        </div>
                        {trf.line_count > preview ? (
                          <button
                            type="button"
                            disabled={busyActionId === `lines_${trf.transfer_id}`}
                            onClick={() => void toggleLines(trf, isExpanded)}
                            className="cursor-pointer text-xs font-semibold text-primary hover:underline disabled:cursor-wait disabled:text-text-muted"
                          >
                            {busyActionId === `lines_${trf.transfer_id}`
                              ? "Đang tải mặt hàng…"
                              : isExpanded
                                ? "Thu gọn"
                                : `Xem ${formatNumberVi(trf.line_count)} mặt hàng`}
                          </button>
                        ) : null}
                      </>
                    );
                  })()}

                  {receiptsOf(trf).length > 0 && expandedTransfers[trf.transfer_id] ? (
                    <div className="space-y-1.5 text-xs">
                      <p className="font-semibold text-text-secondary">
                        Phiếu nhận hàng ({receiptsOf(trf).length})
                      </p>
                      {receiptsOf(trf).map((rec) => (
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
          <Pager page={page} pages={pages} onPage={setPickedPage} />
        </div>
      )}
    </div>
  );
}
