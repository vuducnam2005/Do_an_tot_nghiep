"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { CheckCircle2, ExternalLink, RotateCcw, Send, Store, Tag } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import {
  buildDecisionPayload,
  describeBuyProblem,
  describeTransferProblem,
  findAction,
  formatQuantity,
  getPrimaryLabel,
  isStockMovement,
  parseQuantityInput,
  scaleEstimatedCost,
  SERVICE_LEVEL_OPTIONS,
} from "@/components/decisions/policy-helpers";
import { decidePolicy, fetchPolicyBoard, revertPolicyPrice } from "@/lib/api/policy-client";
import { formatCurrency, formatCurrencyVnd, formatPercentVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  PolicyCard,
  PolicyDecisionResponse,
  PolicyHorizon,
  PolicyServiceLevel,
} from "@/types/policy-board";

const FIELD =
  "h-11 w-full rounded-lg border bg-surface px-3 text-base font-semibold text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary";

function QuantityField({
  id,
  label,
  unit,
  value,
  onChange,
  help,
  problem,
}: {
  id: string;
  label: string;
  unit: string;
  value: string;
  onChange: (next: string) => void;
  help: string;
  problem: string | null;
}) {
  return (
    <div>
      <label htmlFor={id} className="text-sm font-medium text-on-surface">
        {label}
      </label>
      <div className="mt-1.5 flex items-center gap-2">
        <input
          id={id}
          data-testid={id}
          inputMode="numeric"
          autoComplete="off"
          value={value}
          aria-invalid={problem !== null}
          aria-describedby={`${id}-help`}
          onChange={(event) => onChange(event.target.value)}
          className={cn(FIELD, problem ? "border-danger-text" : "border-border-strong")}
        />
        <span className="shrink-0 text-sm text-text-secondary">{unit}</span>
      </div>
      <p
        id={`${id}-help`}
        className={cn("mt-1 text-xs", problem ? "text-danger-text" : "text-text-secondary")}
      >
        {problem ?? help}
      </p>
    </div>
  );
}

function DecisionResult({
  result,
  onClose,
  onReverted,
}: {
  result: PolicyDecisionResponse;
  onClose: () => void;
  onReverted: () => void;
}) {
  const [reverting, setReverting] = useState(false);
  const [revertedMsg, setRevertedMsg] = useState("");
  const [revertErr, setRevertErr] = useState("");

  const handleRevertPrice = async () => {
    if (!result.price_audit_id || reverting) return;
    setReverting(true);
    setRevertErr("");
    try {
      const res = await revertPolicyPrice({ price_audit_id: result.price_audit_id });
      setRevertedMsg(res.message_vi);
      onReverted();
    } catch (failure) {
      setRevertErr(formatUserFacingError(failure, "Chưa thể hoàn tác giá bán. Vui lòng thử lại."));
    } finally {
      setReverting(false);
    }
  };

  return (
    <div data-testid="policy-result" className="space-y-4">
      <div className="flex gap-3" role="status">
        <CheckCircle2 className="h-6 w-6 shrink-0 text-success-text" aria-hidden="true" />
        <div className="min-w-0">
          <p className="text-base font-semibold text-on-surface">
            {result.outcome === "APPROVED" ? "Đã áp dụng thực thi thành công" : "Đã gửi duyệt"}
          </p>
          <p className="mt-0.5 text-sm text-text-secondary">
            {result.execution_summary_vi ?? result.message_vi}
          </p>
          <div className="mt-2 flex flex-wrap gap-1.5 text-xs">
            {result.campaign_code ? (
              <span className="rounded-full border border-emerald-200 bg-emerald-50 px-2.5 py-0.5 font-semibold text-emerald-800">
                Ưu đãi Shop: {result.campaign_code}
              </span>
            ) : null}
            {result.applied_reorder_level ? (
              <span className="rounded-full border border-teal-200 bg-teal-50 px-2.5 py-0.5 font-semibold text-teal-800">
                Định mức mới: {formatQuantity(result.applied_reorder_level)}
              </span>
            ) : null}
            {result.directive_code ? (
              <span className="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-0.5 font-semibold text-blue-800">
                Chỉ đạo /messages: {result.directive_code}
              </span>
            ) : null}
          </div>
        </div>
      </div>

      {result.price_audit_id && result.previous_selling_price_vnd && !revertedMsg ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface-subtle px-3.5 py-2.5 text-xs">
          <span className="text-text-secondary">
            Cần quay lại giá cũ ({formatCurrencyVnd(result.previous_selling_price_vnd)})?
          </span>
          <Button
            variant="outline"
            size="sm"
            data-testid="policy-revert-price-btn"
            disabled={reverting}
            onClick={() => void handleRevertPrice()}
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            {reverting ? "Đang hoàn tác…" : "Hoàn tác giá cũ"}
          </Button>
        </div>
      ) : null}
      {revertedMsg ? (
        <p className="rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-semibold text-emerald-800">
          {revertedMsg}
        </p>
      ) : null}
      {revertErr ? (
        <p role="alert" className="text-xs font-medium text-danger-text">
          {revertErr}
        </p>
      ) : null}

      <ul className="divide-y divide-border rounded-xl border border-border">
        {result.documents.map((document) => (
          <li key={document.document_id}>
            <Link
              href={document.href}
              onClick={onClose}
              data-testid="policy-result-document"
              className="flex min-h-12 items-center justify-between gap-3 px-4 py-2.5 text-sm hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span className="min-w-0">
                <strong className="font-semibold text-on-surface">{document.code}</strong>
                <span className="ml-2 text-xs text-text-secondary">{document.status_label_vi}</span>
              </span>
              <span className="inline-flex shrink-0 items-center gap-1 text-xs font-medium text-primary">
                Mở phiếu
                <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}

export interface PolicyConfirmOverrides {
  newPriceVnd?: number;
  discountPct?: number;
  newReorderLevel?: number;
}

/** Confirms one policy with true closed-loop execution inputs for price, clearance, and min-stock. */
export function PolicyConfirmDialog({
  card: initialCard,
  horizonDays,
  canApprove,
  overrides,
  onClose,
  onDone,
}: {
  card: PolicyCard;
  horizonDays: PolicyHorizon;
  canApprove: boolean;
  overrides?: PolicyConfirmOverrides;
  onClose: () => void;
  onDone: () => void;
}) {
  const [card, setCard] = useState(initialCard);
  const [level, setLevel] = useState<PolicyServiceLevel>("SL_90");
  const [transferText, setTransferText] = useState(() =>
    String(findAction(initialCard, "TRANSFER")?.base_qty ?? 0),
  );
  const [buyText, setBuyText] = useState(() =>
    String(findAction(initialCard, "BUY")?.purchase_qty ?? 0),
  );
  // Pillar 2 real execution states
  const [newPriceText, setNewPriceText] = useState(() =>
    String(
      overrides?.newPriceVnd ??
        initialCard.suggested_price_vnd ??
        initialCard.list_price_vnd ??
        "",
    ),
  );
  const [discountText, setDiscountText] = useState(() =>
    String(overrides?.discountPct ?? initialCard.suggested_discount_pct ?? 15),
  );
  const [publishToShop, setPublishToShop] = useState(true);
  const [notifyManagers, setNotifyManagers] = useState(true);
  const [reorderText, setReorderText] = useState(() =>
    String(
      overrides?.newReorderLevel ??
        findAction(initialCard, "RAISE_MIN_STOCK")?.base_qty ??
        Math.max(initialCard.minimum_stock_units + 5, 10),
    ),
  );
  const [note, setNote] = useState("");
  const [acknowledged, setAcknowledged] = useState(false);
  const [recalculating, setRecalculating] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<PolicyDecisionResponse | null>(null);
  // One key per set of answers: a retry after a lost connection cannot create a second document.
  const keyRef = useRef<{ signature: string; key: string } | null>(null);
  const recalcRef = useRef<AbortController | null>(null);

  useEffect(() => () => recalcRef.current?.abort(), []);

  const transfer = findAction(card, "TRANSFER");
  const buy = findAction(card, "BUY");
  const movement = isStockMovement(card.kind);
  const transferQty = transfer ? parseQuantityInput(transferText) : 0;
  const buyQty = buy ? parseQuantityInput(buyText) : 0;
  const transferProblem = transfer
    ? describeTransferProblem(transfer, transferQty, card.unit)
    : null;
  const buyProblem = buy ? describeBuyProblem(buy, buyQty) : null;
  const nothingToDo = movement && (transferQty ?? 0) + (buyQty ?? 0) === 0;

  const parsedNewPrice = Number(newPriceText.replace(/[^\d]/g, "")) || 0;
  const parsedDiscount = Number(discountText.replace(/[^\d]/g, "")) || 0;
  const parsedReorder = Number(reorderText.replace(/[^\d]/g, "")) || 0;

  const priceProblem =
    card.kind === "REVIEW_PRICE" && parsedNewPrice < 500
      ? "Giá bán mới phải từ 500 ₫ trở lên."
      : null;
  const discountProblem =
    card.kind === "CLEAR_STOCK" && (parsedDiscount < 5 || parsedDiscount > 70)
      ? "Mức ưu đãi xả tồn nằm trong khoảng 5% đến 70%."
      : null;
  const reorderProblem =
    card.kind === "RAISE_MIN_STOCK" && parsedReorder < 1
      ? "Định mức tồn tối thiểu mới phải lớn hơn 0."
      : null;

  const needsAck = card.conflicts.length > 0;
  const blocked =
    sending ||
    recalculating ||
    transferProblem !== null ||
    buyProblem !== null ||
    priceProblem !== null ||
    discountProblem !== null ||
    reorderProblem !== null ||
    nothingToDo ||
    (needsAck && !acknowledged);

  const cost = buy && buyQty ? scaleEstimatedCost(buy, buyQty) : null;
  const unitCost = card.unit_cost_vnd ?? null;
  const listPrice = card.list_price_vnd ?? card.average_price_vnd ?? null;
  const newPriceMarginPct =
    card.kind === "REVIEW_PRICE" && unitCost !== null && parsedNewPrice > 0
      ? ((parsedNewPrice - unitCost) / parsedNewPrice) * 100
      : null;
  const clearanceFinalPrice =
    card.kind === "CLEAR_STOCK" && listPrice !== null && parsedDiscount >= 5
      ? Math.round((listPrice * (100 - parsedDiscount)) / 100)
      : null;

  const changeLevel = async (next: PolicyServiceLevel) => {
    if (next === level) return;
    recalcRef.current?.abort();
    const controller = new AbortController();
    recalcRef.current = controller;
    setLevel(next);
    setRecalculating(true);
    setError("");
    try {
      const board = await fetchPolicyBoard(
        {
          locationId: card.location_id,
          productId: card.product_id,
          horizonDays,
          serviceLevel: next,
          pageSize: 10,
        },
        controller.signal,
      );
      const fresh = board.cards.find((item) => item.card_id === card.card_id);
      if (!fresh) {
        setError("Ở mức đệm này mặt hàng không còn thiếu. Chọn mức cao hơn hoặc đóng lại.");
      } else {
        setCard(fresh);
        setTransferText(String(findAction(fresh, "TRANSFER")?.base_qty ?? 0));
        setBuyText(String(findAction(fresh, "BUY")?.purchase_qty ?? 0));
      }
    } catch (failure) {
      if (failure instanceof DOMException && failure.name === "AbortError") return;
      setError(formatUserFacingError(failure, "Chưa tính lại được số lượng. Vui lòng thử lại."));
    } finally {
      if (recalcRef.current === controller) setRecalculating(false);
    }
  };

  const send = async () => {
    if (blocked) return;
    const signature = JSON.stringify([
      card.card_id,
      level,
      transferQty,
      buyQty,
      parsedNewPrice,
      parsedDiscount,
      publishToShop,
      notifyManagers,
      parsedReorder,
      note.trim(),
    ]);
    if (keyRef.current?.signature !== signature) {
      keyRef.current = { signature, key: crypto.randomUUID() };
    }
    setSending(true);
    setError("");
    try {
      const response = await decidePolicy(
        canApprove ? "approve" : "submit",
        buildDecisionPayload({
          card,
          horizonDays,
          serviceLevel: level,
          transferQty,
          buyQty,
          newSellingPriceVnd: card.kind === "REVIEW_PRICE" ? parsedNewPrice : null,
          discountPct: card.kind === "CLEAR_STOCK" ? parsedDiscount : null,
          publishToShop,
          notifyBranchManagers: notifyManagers,
          newReorderLevel: card.kind === "RAISE_MIN_STOCK" ? parsedReorder : null,
          acknowledged,
          note,
          idempotencyKey: keyRef.current.key,
        }),
      );
      setResult(response);
      onDone();
    } catch (failure) {
      setError(
        formatUserFacingError(
          failure,
          "Chưa gửi được quyết định. Bấm lại để thử, hệ thống không tạo phiếu trùng.",
        ),
      );
    } finally {
      setSending(false);
    }
  };

  return (
    <Dialog
      testId="policy-confirm-dialog"
      title={result ? "Kết quả" : getPrimaryLabel(canApprove)}
      subtitle={`${card.product_name} · ${card.location_name}`}
      onClose={onClose}
      footer={
        <div className="flex justify-end gap-2">
          <Button variant="outline" className="h-10" onClick={onClose}>
            {result ? "Đóng" : "Để sau"}
          </Button>
          {result ? null : (
            <Button
              data-testid="policy-confirm"
              className="h-10 min-w-44 font-semibold"
              disabled={blocked}
              onClick={() => void send()}
            >
              {sending
                ? "Đang áp dụng…"
                : !canApprove
                  ? "Gửi đề xuất"
                  : card.kind === "REVIEW_PRICE"
                    ? "Duyệt & Cập nhật giá bán mới"
                    : card.kind === "CLEAR_STOCK"
                      ? "Duyệt & Mở ưu đãi xả tồn"
                      : card.kind === "RAISE_MIN_STOCK"
                        ? "Duyệt & Áp dụng định mức mới"
                        : "Xác nhận áp dụng"}
            </Button>
          )}
        </div>
      }
    >
      {result ? (
        <DecisionResult result={result} onClose={onClose} onReverted={onDone} />
      ) : (
        <div className="space-y-5" aria-busy={recalculating}>
          <p className="rounded-lg bg-surface-subtle px-3 py-2.5 text-sm leading-5 font-bold text-on-surface">
            {card.proposal_vi}
          </p>

          {/* Real Execution Form: REVIEW_PRICE */}
          {card.kind === "REVIEW_PRICE" ? (
            <div className="space-y-3 rounded-xl border border-violet-200 bg-violet-50/40 p-3.5">
              <div className="grid grid-cols-2 gap-2 text-xs">
                <div className="rounded-lg border border-border bg-surface px-3 py-2">
                  <span className="text-text-secondary">Giá vốn tham chiếu</span>
                  <strong className="mt-0.5 block text-sm text-on-surface tabular-nums">
                    {unitCost !== null ? formatCurrencyVnd(unitCost) : "—"}
                  </strong>
                </div>
                <div className="rounded-lg border border-border bg-surface px-3 py-2">
                  <span className="text-text-secondary">Giá bán hiện tại</span>
                  <strong className="mt-0.5 block text-sm text-on-surface tabular-nums">
                    {listPrice !== null ? formatCurrencyVnd(listPrice) : "—"}
                  </strong>
                </div>
              </div>
              <div>
                <label htmlFor="policy-new-price" className="text-sm font-medium text-on-surface">
                  Giá bán mới sẽ áp dụng (POS &amp; Shop)
                </label>
                <div className="mt-1.5 flex items-center gap-2">
                  <input
                    id="policy-new-price"
                    data-testid="policy-new-price"
                    inputMode="numeric"
                    value={newPriceText}
                    onChange={(e) => setNewPriceText(e.target.value.replace(/[^\d]/g, ""))}
                    className={cn(FIELD, priceProblem ? "border-danger-text" : "border-border-strong")}
                  />
                  <span className="shrink-0 text-sm font-medium text-text-secondary">₫</span>
                </div>
                {priceProblem ? (
                  <p className="mt-1 text-xs text-danger-text">{priceProblem}</p>
                ) : unitCost !== null && parsedNewPrice > 0 ? (
                  <p
                    className={cn(
                      "mt-1.5 text-xs font-semibold tabular-nums",
                      parsedNewPrice <= unitCost ? "text-danger-text" : "text-emerald-700",
                    )}
                  >
                    Biên lãi gộp mới:{" "}
                    {newPriceMarginPct !== null ? formatPercentVi(newPriceMarginPct) : "—"} ·{" "}
                    {parsedNewPrice >= unitCost ? "+" : "−"}
                    {formatCurrencyVnd(Math.abs(parsedNewPrice - unitCost))}/{card.unit}
                  </p>
                ) : null}
              </div>
            </div>
          ) : null}

          {/* Real Execution Form: CLEAR_STOCK */}
          {card.kind === "CLEAR_STOCK" ? (
            <div className="space-y-3 rounded-xl border border-amber-200 bg-amber-50/40 p-3.5">
              <div>
                <label htmlFor="policy-discount-pct" className="text-sm font-medium text-on-surface">
                  Mức ưu đãi xả tồn đề xuất (%)
                </label>
                <div className="mt-1.5 flex items-center gap-2">
                  <input
                    id="policy-discount-pct"
                    data-testid="policy-discount-pct"
                    inputMode="numeric"
                    value={discountText}
                    onChange={(e) => setDiscountText(e.target.value.replace(/[^\d]/g, ""))}
                    className={cn(FIELD, discountProblem ? "border-danger-text" : "border-border-strong")}
                  />
                  <span className="shrink-0 text-sm font-medium text-text-secondary">%</span>
                </div>
                {discountProblem ? (
                  <p className="mt-1 text-xs text-danger-text">{discountProblem}</p>
                ) : clearanceFinalPrice !== null ? (
                  <p
                    className={cn(
                      "mt-1.5 text-xs font-semibold tabular-nums",
                      unitCost !== null && clearanceFinalPrice < unitCost
                        ? "text-amber-800"
                        : "text-emerald-700",
                    )}
                  >
                    Giá sau giảm: {formatCurrencyVnd(clearanceFinalPrice)}
                    {unitCost !== null
                      ? clearanceFinalPrice >= unitCost
                        ? ` (Còn lãi +${formatCurrencyVnd(clearanceFinalPrice - unitCost)}/${card.unit})`
                        : ` (Thấp hơn giá vốn ${formatCurrencyVnd(unitCost - clearanceFinalPrice)}/${card.unit} — xả thu hồi vốn)`
                      : ""}
                  </p>
                ) : null}
              </div>
              <div className="space-y-2 border-t border-amber-200/70 pt-2.5 text-xs">
                <label className="flex cursor-pointer items-start gap-2.5 font-medium text-on-surface">
                  <input
                    type="checkbox"
                    data-testid="policy-publish-shop"
                    checked={publishToShop}
                    onChange={(e) => setPublishToShop(e.target.checked)}
                    className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--color-primary)]"
                  />
                  <span className="flex items-center gap-1.5">
                    <Tag className="h-3.5 w-3.5 shrink-0 text-amber-700" aria-hidden="true" />
                    Mở ưu đãi Xả cận hạn / Khuyến mãi trực tiếp trên trang bán hàng (shop.ducnamdev.site)
                  </span>
                </label>
                <label className="flex cursor-pointer items-start gap-2.5 font-medium text-on-surface">
                  <input
                    type="checkbox"
                    data-testid="policy-notify-branch"
                    checked={notifyManagers}
                    onChange={(e) => setNotifyManagers(e.target.checked)}
                    className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--color-primary)]"
                  />
                  <span className="flex items-center gap-1.5">
                    <Store className="h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                    Ban hành chỉ đạo xả tồn xuống Quản lý {card.location_name} qua Trao đổi nội bộ
                  </span>
                </label>
              </div>
            </div>
          ) : null}

          {/* Real Execution Form: RAISE_MIN_STOCK */}
          {card.kind === "RAISE_MIN_STOCK" ? (
            <div className="space-y-2 rounded-xl border border-teal-200 bg-teal-50/40 p-3.5">
              <QuantityField
                id="policy-new-reorder"
                label={`Định mức tồn tối thiểu mới tại ${card.location_name}`}
                unit={card.unit}
                value={reorderText}
                onChange={setReorderText}
                problem={reorderProblem}
                help={`Định mức hiện tại: ${formatQuantity(card.minimum_stock_units, card.unit)} · Hệ thống sẽ cập nhật trực tiếp sổ tồn cơ sở.`}
              />
            </div>
          ) : null}
          {movement ? (
            <>
              <fieldset>
                <legend className="text-sm font-medium text-on-surface">Mức an toàn</legend>
                <div className="mt-1.5 grid grid-cols-3 gap-2">
                  {SERVICE_LEVEL_OPTIONS.map((option) => (
                    <button
                      key={option.value}
                      type="button"
                      aria-pressed={level === option.value}
                      disabled={sending}
                      title={option.hint}
                      onClick={() => void changeLevel(option.value)}
                      className={cn(
                        "min-h-11 cursor-pointer rounded-lg border px-2 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:text-sm",
                        level === option.value
                          ? "border-primary bg-primary-soft text-primary"
                          : "border-border-strong text-text-secondary hover:bg-surface-subtle",
                      )}
                    >
                      {option.label}
                    </button>
                  ))}
                </div>
              </fieldset>
              {transfer ? (
                <QuantityField
                  id="policy-transfer-qty"
                  label={`Chuyển từ ${transfer.source_location_name ?? "nơi còn dư"}`}
                  unit={card.unit}
                  value={transferText}
                  onChange={setTransferText}
                  problem={transferProblem}
                  help={`Đang dư ${formatQuantity(transfer.source_surplus_units, card.unit)}, đến ${card.location_name}`}
                />
              ) : null}
              {buy ? (
                <QuantityField
                  id="policy-buy-qty"
                  label={`Đặt mua từ ${buy.supplier_name ?? "nhà cung cấp"}`}
                  unit={buy.purchase_unit ?? card.unit}
                  value={buyText}
                  onChange={setBuyText}
                  problem={buyProblem}
                  help={[
                    `= ${formatQuantity((buyQty ?? 0) * (buy.unit_conversion_factor ?? 1), card.unit)}`,
                    buy.lead_time_days !== null ? `giao sau ~${buy.lead_time_days} ngày` : null,
                    cost !== null ? `vốn dự kiến ${formatCurrency(cost)}` : null,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                />
              ) : null}
              {nothingToDo && !transferProblem && !buyProblem ? (
                <p className="text-xs text-danger-text">Nhập ít nhất một số lượng lớn hơn 0.</p>
              ) : null}
            </>
          ) : null}

          {needsAck ? (
            <label className="flex cursor-pointer gap-3 rounded-lg border border-warning-border bg-warning-bg p-3 text-sm text-warning-text">
              <input
                type="checkbox"
                data-testid="policy-ack"
                checked={acknowledged}
                onChange={(event) => setAcknowledged(event.target.checked)}
                className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--color-primary)]"
              />
              <span>
                {card.conflicts.map((conflict) => conflict.message_vi).join(" ")}{" "}
                <strong className="font-semibold">Tôi đã xem và vẫn quyết định.</strong>
              </span>
            </label>
          ) : null}

          <div>
            <label htmlFor="policy-note" className="text-sm font-medium text-on-surface">
              {canApprove ? "Ghi chú chỉ đạo" : "Lý do đề xuất"}{" "}
              <span className="font-normal text-text-secondary">(không bắt buộc)</span>
            </label>
            <textarea
              id="policy-note"
              rows={2}
              maxLength={400}
              value={note}
              onChange={(event) => setNote(event.target.value)}
              className="mt-1.5 w-full rounded-lg border border-border-strong bg-surface px-3 py-2 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            />
          </div>

          <p className="flex gap-2 text-xs leading-5 text-text-secondary">
            <Send className="mt-0.5 h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
            {canApprove
              ? `Hệ thống tạo ${movement ? "phiếu nháp" : "việc cần làm"} và gửi chính sách này cho Quản lý ${card.location_name}.`
              : "Quản trị viên nhận được đề xuất này và quyết định. Chưa có phiếu nào được tạo."}
          </p>
          {error ? (
            <p
              role="alert"
              data-testid="policy-error"
              className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-sm text-danger-text"
            >
              {error}
            </p>
          ) : null}
        </div>
      )}
    </Dialog>
  );
}
