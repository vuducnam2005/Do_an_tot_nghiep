"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Bot,
  SlidersHorizontal,
  Sparkles,
  Square,
} from "lucide-react";
import type { PolicyConfirmOverrides } from "@/components/decisions/policy-confirm-dialog";
import {
  buildQuickReceiptPrefillHref,
  buildTransferPrefillHref,
  formatQuantity,
} from "@/components/decisions/policy-helpers";
import { Button } from "@/components/ui/button";
import { streamPolicyAiAdvice } from "@/lib/api/policy-client";
import {
  formatCompactVnd,
  formatCurrencyVnd,
  formatPercentVi,
} from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { PolicyCard, PolicyHorizon } from "@/types/policy-board";

interface PolicyWhatIfAndAiProps {
  card: PolicyCard;
  horizonDays: PolicyHorizon;
  canSubmit: boolean;
  onApplySimulation: (overrides: PolicyConfirmOverrides) => void;
  onCloseDrawer: () => void;
}

function renderFormattedLines(text: string) {
  return text.split(/\n+/).map((paragraph, idx) => {
    const parts = paragraph.split(/(\*\*[^*]+\*\*)/g);
    return (
      <p key={idx} className="text-xs leading-5 text-on-surface">
        {parts.map((part, pIdx) =>
          part.startsWith("**") && part.endsWith("**") ? (
            <strong key={pIdx} className="font-semibold text-on-surface">
              {part.slice(2, -2)}
            </strong>
          ) : (
            <span key={pIdx}>{part}</span>
          ),
        )}
      </p>
    );
  });
}

/** Pillar 4: Zero-latency inline What-if slider + word-by-word streaming grounded AI advisor. */
export function PolicyWhatIfAndAi({
  card,
  horizonDays,
  canSubmit,
  onApplySimulation,
  onCloseDrawer,
}: PolicyWhatIfAndAiProps) {
  const plan = card.fulfillment_plan ?? null;
  const isRestock = card.kind === "RESTOCK" || card.lane === "RESTOCK" || card.lane === "TRANSFER";
  const isClearance = card.kind === "CLEAR_STOCK";
  const isPrice = card.kind === "REVIEW_PRICE";

  const unitCost = plan?.unit_cost_vnd ?? card.unit_cost_vnd ?? null;
  const listPrice = card.list_price_vnd ?? card.average_price_vnd ?? null;
  const dailyRate = card.daily_units && card.daily_units > 0 ? card.daily_units : 1;

  // Restock What-If state
  const defaultQty = Math.max(
    1,
    (plan?.transfer_qty ?? 0) + (plan?.buy_qty ?? 0) ||
      plan?.required_units ||
      Math.max(10, Math.ceil(dailyRate * horizonDays)),
  );
  const maxRestockQty = Math.max(defaultQty * 2, Math.ceil(dailyRate * 60), 50);
  const [simQty, setSimQty] = useState(defaultQty);

  // Clearance What-If state
  const [simDiscount, setSimDiscount] = useState(card.suggested_discount_pct ?? 15);

  // Price What-If state
  const baseSuggestedPrice = card.suggested_price_vnd ?? listPrice ?? 10_000;
  const minSimPrice = Math.max(
    500,
    Math.floor(((unitCost ?? Math.round(baseSuggestedPrice * 0.7)) * 0.9) / 500) * 500,
  );
  const maxSimPrice = Math.max(
    minSimPrice + 5_000,
    Math.ceil((Math.max(baseSuggestedPrice, listPrice ?? baseSuggestedPrice) * 1.35) / 500) * 500,
  );
  const [simPrice, setSimPrice] = useState(baseSuggestedPrice);

  // Streaming AI Advisor state
  const [aiStatus, setAiStatus] = useState("");
  const [aiText, setAiText] = useState("");
  const [aiStreaming, setAiStreaming] = useState(false);
  const [aiMode, setAiMode] = useState<string | null>(null);
  const [aiError, setAiError] = useState("");
  const streamCtrlRef = useRef<AbortController | null>(null);

  useEffect(() => () => streamCtrlRef.current?.abort(), []);

  // Zero-latency Restock What-if math
  const restockSim = useMemo(() => {
    const centralAvail = plan?.central_available_before ?? card.central_units ?? 0;
    const peerAvail = plan?.peer_surplus_before ?? 0;
    const zeroCostPool = centralAvail + peerAvail;
    const zeroCostUsed = Math.min(simQty, zeroCostPool);
    const buyOutside = Math.max(0, simQty - zeroCostUsed);
    const cashNeeded = unitCost !== null ? buyOutside * unitCost : null;
    const newStock = card.sellable_units + simQty;
    const newCoverDays = Math.round((newStock / dailyRate) * 10) / 10;
    const grossProfit =
      unitCost !== null && listPrice !== null
        ? Math.round((listPrice - unitCost) * simQty)
        : null;
    const overstockRisk = newCoverDays > 45;
    const transferHref = buildTransferPrefillHref(card, {
      overrideQty: Math.max(1, zeroCostUsed),
    });
    const buyHref = buildQuickReceiptPrefillHref(card, {
      overrideQty: Math.max(1, buyOutside > 0 ? buyOutside : simQty),
    });
    return {
      zeroCostUsed,
      buyOutside,
      cashNeeded,
      newStock,
      newCoverDays,
      grossProfit,
      overstockRisk,
      transferHref,
      buyHref,
    };
  }, [card, dailyRate, listPrice, plan, simQty, unitCost]);

  // Zero-latency Clearance / Price What-if math
  const priceClearanceSim = useMemo(() => {
    const targetPrice = isClearance
      ? listPrice !== null
        ? Math.round((listPrice * (100 - simDiscount)) / 100)
        : 0
      : simPrice;
    const unitProfit = unitCost !== null ? targetPrice - unitCost : null;
    const marginPct =
      unitCost !== null && targetPrice > 0 ? ((targetPrice - unitCost) / targetPrice) * 100 : null;
    const qtyPool = isClearance
      ? Math.max(1, card.near_expiry_units || card.excess_units || card.sellable_units)
      : Math.max(1, Math.round(dailyRate * 30));
    const totalRecoverable = targetPrice * qtyPool;
    const breakEvenUnits =
      unitCost !== null && targetPrice > 0
        ? Math.ceil((unitCost * qtyPool) / targetPrice)
        : null;
    return { targetPrice, unitProfit, marginPct, qtyPool, totalRecoverable, breakEvenUnits };
  }, [card, dailyRate, isClearance, listPrice, simDiscount, simPrice, unitCost]);

  const startAiStream = async () => {
    streamCtrlRef.current?.abort();
    const ctrl = new AbortController();
    streamCtrlRef.current = ctrl;
    setAiStreaming(true);
    setAiError("");
    setAiText("");
    setAiMode(null);
    setAiStatus("Đang kết nối Cố vấn AI…");

    try {
      await streamPolicyAiAdvice(
        {
          kind: card.kind,
          product_id: card.product_id,
          location_id: card.location_id,
          horizon_days: horizonDays,
          what_if_qty: isRestock ? simQty : null,
          what_if_discount_pct: isClearance ? simDiscount : null,
          what_if_price_vnd: isPrice ? simPrice : null,
        },
        {
          onStatus: (msg) => setAiStatus(msg),
          onDelta: (chunk) => {
            setAiStatus("");
            setAiText((prev) => prev + chunk);
          },
          onDone: (meta) => {
            if (meta.text) setAiText(meta.text);
            setAiMode(meta.mode);
            setAiStatus("");
            setAiStreaming(false);
          },
          onError: (msg) => {
            setAiError(msg);
            setAiStatus("");
            setAiStreaming(false);
          },
        },
        ctrl.signal,
      );
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setAiStreaming(false);
        return;
      }
      setAiError("Không kết nối được luồng phân tích AI. Vui lòng thử lại.");
      setAiStreaming(false);
    }
  };

  const stopAiStream = () => {
    streamCtrlRef.current?.abort();
    setAiStreaming(false);
    setAiStatus("");
  };

  return (
    <div className="space-y-4">
      {/* 1. Inline What-If Simulator */}
      <section
        aria-label="Mô phỏng What-if thời gian thực"
        data-testid="policy-what-if-simulator"
        className="space-y-3 rounded-xl border border-primary/25 bg-blue-50/35 p-3.5"
      >
        <div className="flex items-center justify-between gap-2">
          <h3 className="flex items-center gap-1.5 text-sm font-bold text-on-surface">
            <SlidersHorizontal className="h-4 w-4 text-primary" aria-hidden="true" />
            Mô phỏng What-if tức thì
          </h3>
          <span className="rounded-full bg-surface px-2 py-0.5 text-[11px] font-semibold text-primary">
            0 độ trễ
          </span>
        </div>

        {isRestock ? (
          <>
            <div>
              <div className="flex items-center justify-between text-xs">
                <label htmlFor="what-if-qty-slider" className="font-medium text-text-secondary">
                  Số lượng bổ sung về {card.location_name}
                </label>
                <strong className="text-sm font-bold text-primary tabular-nums">
                  {formatQuantity(simQty, card.unit)}
                </strong>
              </div>
              <input
                id="what-if-qty-slider"
                data-testid="what-if-qty-slider"
                type="range"
                min={0}
                max={maxRestockQty}
                step={1}
                value={simQty}
                onChange={(e) => setSimQty(Number(e.target.value))}
                className="mt-2 w-full accent-[var(--color-primary)]"
              />
              <div className="flex justify-between text-[10px] text-text-secondary tabular-nums">
                <span>0</span>
                <span>Đề xuất: {formatQuantity(defaultQty)}</span>
                <span>{formatQuantity(maxRestockQty)}</span>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="rounded-lg border border-border bg-surface p-2.5">
                <span className="text-text-secondary">Đủ bán mới</span>
                <strong
                  className={cn(
                    "mt-0.5 block text-sm font-bold tabular-nums",
                    restockSim.overstockRisk ? "text-amber-700" : "text-on-surface",
                  )}
                >
                  {formatQuantity(restockSim.newCoverDays)} ngày
                </strong>
                <span className="text-[11px] text-text-secondary tabular-nums">
                  Tồn lên {formatQuantity(restockSim.newStock, card.unit)}
                </span>
              </div>
              <div className="rounded-lg border border-border bg-surface p-2.5">
                <span className="text-text-secondary">Tiền mặt cần chi</span>
                <strong
                  data-testid="what-if-cash-out"
                  className={cn(
                    "mt-0.5 block text-sm font-bold tabular-nums",
                    restockSim.buyOutside === 0 ? "text-primary" : "text-amber-800",
                  )}
                >
                  {restockSim.buyOutside === 0
                    ? "0 ₫ (Điều chuyển nội bộ)"
                    : restockSim.cashNeeded !== null
                      ? `−${formatCurrencyVnd(restockSim.cashNeeded)}`
                      : `Mua ${formatQuantity(restockSim.buyOutside)}`}
                </strong>
                <span className="text-[11px] text-text-secondary tabular-nums">
                  Nội bộ: {formatQuantity(restockSim.zeroCostUsed)} · Mua ngoài:{" "}
                  {formatQuantity(restockSim.buyOutside)}
                </span>
              </div>
              {restockSim.grossProfit !== null ? (
                <div className="col-span-2 flex items-center justify-between rounded-lg border border-emerald-200 bg-emerald-50/70 px-3 py-2">
                  <span className="font-medium text-emerald-800">Lãi gộp dự kiến thu về</span>
                  <strong className="text-sm font-bold text-emerald-900 tabular-nums">
                    +{formatCurrencyVnd(restockSim.grossProfit)}
                  </strong>
                </div>
              ) : null}
            </div>

            {restockSim.overstockRisk ? (
              <p className="flex items-center gap-1.5 rounded-lg border border-amber-300 bg-amber-50 px-2.5 py-1.5 text-xs font-medium text-amber-900">
                <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                Cảnh báo: tồn kho sau bổ sung vượt 45 ngày bán, có thể gây đọng vốn.
              </p>
            ) : null}

            {simQty > 0 ? (
              <div className="flex flex-wrap gap-2">
                {restockSim.zeroCostUsed > 0 ? (
                  <Link
                    href={restockSim.transferHref}
                    onClick={onCloseDrawer}
                    data-testid="what-if-apply-transfer"
                    className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-primary px-3 text-xs font-semibold text-white hover:bg-primary-hover"
                  >
                    Áp dụng Điều chuyển ({formatQuantity(restockSim.zeroCostUsed)} · 0 ₫)
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                ) : null}
                {restockSim.buyOutside > 0 || restockSim.zeroCostUsed === 0 ? (
                  <Link
                    href={restockSim.buyHref}
                    onClick={onCloseDrawer}
                    data-testid="what-if-apply-buy"
                    className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-amber-400 bg-amber-50 px-3 text-xs font-semibold text-amber-900 hover:bg-amber-600 hover:text-white"
                  >
                    Áp dụng Nhập hàng ({formatQuantity(restockSim.buyOutside > 0 ? restockSim.buyOutside : simQty)})
                    <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                ) : null}
              </div>
            ) : null}
          </>
        ) : (isClearance || isPrice) ? (
          <>
            {isClearance ? (
              <div>
                <div className="flex items-center justify-between text-xs">
                  <label htmlFor="what-if-discount-slider" className="font-medium text-text-secondary">
                    Mức ưu đãi xả tồn (%)
                  </label>
                  <strong className="text-sm font-bold text-amber-800 tabular-nums">
                    −{simDiscount}%
                  </strong>
                </div>
                <input
                  id="what-if-discount-slider"
                  data-testid="what-if-discount-slider"
                  type="range"
                  min={5}
                  max={70}
                  step={5}
                  value={simDiscount}
                  onChange={(e) => setSimDiscount(Number(e.target.value))}
                  className="mt-2 w-full accent-[var(--color-primary)]"
                />
              </div>
            ) : (
              <div>
                <div className="flex items-center justify-between text-xs">
                  <label htmlFor="what-if-price-slider" className="font-medium text-text-secondary">
                    Giá bán mới mô phỏng
                  </label>
                  <strong className="text-sm font-bold text-violet-800 tabular-nums">
                    {formatCurrencyVnd(simPrice)}
                  </strong>
                </div>
                <input
                  id="what-if-price-slider"
                  data-testid="what-if-price-slider"
                  type="range"
                  min={minSimPrice}
                  max={maxSimPrice}
                  step={500}
                  value={simPrice}
                  onChange={(e) => setSimPrice(Number(e.target.value))}
                  className="mt-2 w-full accent-[var(--color-primary)]"
                />
              </div>
            )}

            <div className="grid grid-cols-2 gap-2 text-xs">
              <div className="rounded-lg border border-border bg-surface p-2.5">
                <span className="text-text-secondary">Giá bán thực tế</span>
                <strong className="mt-0.5 block text-sm font-bold text-on-surface tabular-nums">
                  {formatCurrencyVnd(priceClearanceSim.targetPrice)}
                </strong>
              </div>
              <div className="rounded-lg border border-border bg-surface p-2.5">
                <span className="text-text-secondary">Lãi / Lỗ mỗi {card.unit}</span>
                <strong
                  className={cn(
                    "mt-0.5 block text-sm font-bold tabular-nums",
                    priceClearanceSim.unitProfit !== null && priceClearanceSim.unitProfit < 0
                      ? "text-danger-text"
                      : "text-emerald-700",
                  )}
                >
                  {priceClearanceSim.unitProfit !== null
                    ? `${priceClearanceSim.unitProfit >= 0 ? "+" : "−"}${formatCurrencyVnd(Math.abs(priceClearanceSim.unitProfit))} (${formatPercentVi(priceClearanceSim.marginPct ?? 0)})`
                    : "Ẩn giá vốn"}
                </strong>
              </div>
              <div className="rounded-lg border border-border bg-surface p-2.5">
                <span className="text-text-secondary">Sản lượng hòa vốn</span>
                <strong className="mt-0.5 block text-sm font-bold text-on-surface tabular-nums">
                  {priceClearanceSim.breakEvenUnits !== null
                    ? formatQuantity(priceClearanceSim.breakEvenUnits, card.unit)
                    : "—"}
                </strong>
              </div>
              <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-2.5">
                <span className="text-emerald-800">Tiền thu hồi dự kiến</span>
                <strong className="mt-0.5 block text-sm font-bold text-emerald-900 tabular-nums">
                  {formatCompactVnd(priceClearanceSim.totalRecoverable)}
                </strong>
              </div>
            </div>

            {canSubmit ? (
              <Button
                size="sm"
                data-testid="what-if-apply-policy"
                onClick={() =>
                  onApplySimulation(
                    isClearance ? { discountPct: simDiscount } : { newPriceVnd: simPrice },
                  )
                }
              >
                Áp dụng con số vừa mô phỏng
                <ArrowRight className="h-3.5 w-3.5" />
              </Button>
            ) : null}
          </>
        ) : (
          <p className="text-xs text-text-secondary">
            Ngưỡng tồn tối thiểu mới gợi ý:{" "}
            <strong className="text-on-surface">
              {formatQuantity(
                card.actions.find((a) => a.action === "RAISE_MIN_STOCK")?.base_qty ??
                  card.minimum_stock_units,
                card.unit,
              )}
            </strong>{" "}
            để bảo vệ doanh thu mùa cao điểm.
          </p>
        )}
      </section>

      {/* 2. Streaming AI Decision Advisor */}
      <section
        aria-label="Cố vấn AI phân tích nhanh quyết định"
        data-testid="policy-ai-advisor-panel"
        className="space-y-3 rounded-xl border border-indigo-200 bg-gradient-to-br from-indigo-50/60 via-surface to-violet-50/40 p-3.5"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="flex items-center gap-1.5 text-sm font-bold text-on-surface">
            <Bot className="h-4 w-4 text-indigo-600" aria-hidden="true" />
            Cố vấn AI phân tích nhanh quyết định này
          </h3>
          {aiStreaming ? (
            <Button size="sm" variant="outline" onClick={stopAiStream}>
              <Square className="h-3 w-3" aria-hidden="true" />
              Dừng
            </Button>
          ) : (
            <Button
              size="sm"
              data-testid="policy-ai-advise-btn"
              className="bg-indigo-600 text-white hover:bg-indigo-700"
              onClick={() => void startAiStream()}
            >
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              {aiText ? "Phân tích lại" : "Nhờ AI phân tích sâu"}
            </Button>
          )}
        </div>

        {!aiText && !aiStreaming && !aiError ? (
          <p className="text-xs leading-5 text-text-secondary">
            Bấm <strong>Nhờ AI phân tích sâu</strong> để đối chiếu trực tiếp tồn kho tại cơ sở, Kho tổng, các cơ sở dư thừa, lô hạn dùng và kịch bản What-if bạn vừa kéo.
          </p>
        ) : null}

        {aiStatus ? (
          <p className="text-xs font-medium text-indigo-700 motion-safe:animate-pulse">
            {aiStatus}
          </p>
        ) : null}

        {aiText ? (
          <div
            data-testid="policy-ai-stream-output"
            className="space-y-2 rounded-lg border border-indigo-100 bg-surface p-3"
          >
            {renderFormattedLines(aiText)}
            {aiStreaming ? (
              <span
                aria-hidden="true"
                className="inline-block h-3.5 w-1.5 bg-indigo-600 motion-safe:animate-pulse"
              />
            ) : null}
            {!aiStreaming && aiMode ? (
              <p className="border-t border-border pt-2 text-[11px] text-text-secondary">
                {aiMode === "LLM_STREAM"
                  ? "Phân tích tham khảo từ Cố vấn AI trên số liệu thực tế hiện hành."
                  : "Tóm tắt định lượng tự động từ dữ liệu tồn kho & sức bán hiện hành."}
              </p>
            ) : null}
          </div>
        ) : null}

        {aiError ? (
          <p role="alert" className="text-xs font-medium text-danger-text">
            {aiError}
          </p>
        ) : null}
      </section>
    </div>
  );
}
