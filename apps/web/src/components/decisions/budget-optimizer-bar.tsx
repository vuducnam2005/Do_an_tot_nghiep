"use client";

import { useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  ExternalLink,
  PackagePlus,
  Sparkles,
  Truck,
  Wallet,
  Zap,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Dialog } from "@/components/ui/dialog";
import { fetchPurchasingCashflowSummary } from "@/lib/api/client";
import { executePolicyBatch, optimizePolicyBatch } from "@/lib/api/policy-client";
import { formatCompactVnd, formatCurrencyVnd } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  ExecuteBatchItemInput,
  ExecuteBatchResponse,
  OptimizeBatchItem,
  OptimizeBatchResponse,
  PolicyHorizon,
} from "@/types/policy-board";

interface BudgetOptimizerBarProps {
  locationId: string | null;
  horizonDays: PolicyHorizon;
  costVisible: boolean;
  canApprove: boolean;
  onExecuted: () => void;
}

const PRESET_BUDGETS = [
  { label: "10 triệu", value: 10_000_000 },
  { label: "20 triệu", value: 20_000_000 },
  { label: "50 triệu", value: 50_000_000 },
];

const ACTION_BADGE: Record<
  OptimizeBatchItem["action_type"],
  { label: string; tone: string }
> = {
  TRANSFER_CENTRAL: {
    label: "Điều chuyển Kho tổng (0 ₫)",
    tone: "bg-blue-50 text-blue-700 border-blue-200",
  },
  TRANSFER_PEER: {
    label: "Luân chuyển cơ sở dư (0 ₫)",
    tone: "bg-sky-50 text-sky-700 border-sky-200",
  },
  BUY_SUPPLIER: {
    label: "Nhập hàng NCC",
    tone: "bg-amber-50 text-amber-800 border-amber-200",
  },
  REVIEW_PRICE: {
    label: "Sửa giá bán (0 ₫)",
    tone: "bg-violet-50 text-violet-700 border-violet-200",
  },
  CLEAR_STOCK: {
    label: "Xả cận hạn Shop (0 ₫)",
    tone: "bg-orange-50 text-orange-800 border-orange-200",
  },
  RAISE_MIN_STOCK: {
    label: "Nâng định mức (0 ₫)",
    tone: "bg-teal-50 text-teal-700 border-teal-200",
  },
};

interface EditableRow extends OptimizeBatchItem {
  checked: boolean;
  editQty: number;
  editPrice: number | null;
  editDiscount: number | null;
}

export function BudgetOptimizerBar({
  locationId,
  horizonDays,
  costVisible,
  canApprove,
  onExecuted,
}: BudgetOptimizerBarProps) {
  const [cashflowVnd, setCashflowVnd] = useState<number | null>(null);
  const [budgetText, setBudgetText] = useState("20000000");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [plan, setPlan] = useState<OptimizeBatchResponse | null>(null);
  const [rows, setRows] = useState<EditableRow[]>([]);
  const [paymentMode, setPaymentMode] = useState<"PAY_FULL" | "RECORD_PAYABLE">("PAY_FULL");
  const [publishShop, setPublishShop] = useState(true);
  const [notifyManagers, setNotifyManagers] = useState(true);
  const [executing, setExecuting] = useState(false);
  const [execError, setExecError] = useState("");
  const [execResult, setExecResult] = useState<ExecuteBatchResponse | null>(null);
  const idemRef = useRef<string | null>(null);

  useEffect(() => {
    if (!costVisible) {
      setCashflowVnd(null);
      return;
    }
    let active = true;
    fetchPurchasingCashflowSummary({
      preset: "30d",
      locationId: locationId ?? undefined,
    })
      .then((res) => {
        if (!active) return;
        const net = Math.round(Number(res.net_operating_cashflow_vnd) || 0);
        setCashflowVnd(net);
      })
      .catch(() => {
        // Non-blocking: strip still works with manual budget entry
      });
    return () => {
      active = false;
    };
  }, [costVisible, locationId]);

  const parsedBudget = useMemo(() => {
    const cleaned = budgetText.replace(/[^\d]/g, "");
    const n = Number(cleaned);
    return Number.isFinite(n) && n >= 0 ? Math.trunc(n) : 0;
  }, [budgetText]);

  const runOptimizer = async (overrideBudget?: number) => {
    const targetBudget = overrideBudget !== undefined ? overrideBudget : parsedBudget;
    if (overrideBudget !== undefined) setBudgetText(String(overrideBudget));
    setLoading(true);
    setError("");
    setExecResult(null);
    setExecError("");
    idemRef.current = null;
    try {
      const response = await optimizePolicyBatch({
        budget_vnd: targetBudget,
        location_id: locationId,
        horizon_days: horizonDays,
        include_zero_cost_actions: true,
      });
      setPlan(response);
      if (response.available_cashflow_vnd !== null) {
        setCashflowVnd(response.available_cashflow_vnd);
      }
      const combined: EditableRow[] = [
        ...response.zero_cost_items.map((it) => ({
          ...it,
          checked: true,
          editQty: it.quantity,
          editPrice: it.suggested_price_vnd,
          editDiscount: it.suggested_discount_pct,
        })),
        ...response.selected_buy_items.map((it) => ({
          ...it,
          checked: true,
          editQty: it.quantity,
          editPrice: null,
          editDiscount: null,
        })),
        ...response.deferred_buy_items.map((it) => ({
          ...it,
          checked: false,
          editQty: it.quantity,
          editPrice: null,
          editDiscount: null,
        })),
      ];
      setRows(combined);
    } catch (failure) {
      setError(formatUserFacingError(failure, "Chưa tính được phương án tối ưu. Vui lòng thử lại."));
    } finally {
      setLoading(false);
    }
  };

  const selectedRows = useMemo(() => rows.filter((r) => r.checked), [rows]);
  const liveTotals = useMemo(() => {
    let cashOut = 0;
    let saved = 0;
    let protectedRev = 0;
    for (const r of selectedRows) {
      if (r.action_type === "BUY_SUPPLIER") {
        const unitCost = r.unit_cost_vnd ?? 0;
        cashOut += Math.max(0, r.editQty) * unitCost;
        const unitRev = r.quantity > 0 ? r.protected_revenue_vnd / r.quantity : 0;
        protectedRev += Math.round(Math.max(0, r.editQty) * unitRev);
      } else if (r.action_type === "TRANSFER_CENTRAL" || r.action_type === "TRANSFER_PEER") {
        const unitCost = r.unit_cost_vnd ?? 0;
        saved += Math.max(0, r.editQty) * unitCost;
        const unitRev = r.quantity > 0 ? r.protected_revenue_vnd / r.quantity : 0;
        protectedRev += Math.round(Math.max(0, r.editQty) * unitRev);
      } else {
        protectedRev += r.protected_revenue_vnd;
      }
    }
    return { cashOut, saved, protectedRev };
  }, [selectedRows]);

  const overBudget = plan !== null && liveTotals.cashOut > plan.budget_vnd;
  const zeroCostRows = useMemo(
    () => rows.filter((r) => r.action_type !== "BUY_SUPPLIER"),
    [rows],
  );
  const buyRows = useMemo(
    () => rows.filter((r) => r.action_type === "BUY_SUPPLIER"),
    [rows],
  );

  const toggleRow = (itemKey: string) => {
    setRows((prev) =>
      prev.map((r) => (r.item_key === itemKey ? { ...r, checked: !r.checked } : r)),
    );
  };

  const updateRowQty = (itemKey: string, nextQty: number) => {
    setRows((prev) =>
      prev.map((r) => {
        if (r.item_key !== itemKey) return r;
        const clamped = Math.max(
          0,
          r.max_available_qty !== null ? Math.min(nextQty, r.max_available_qty) : nextQty,
        );
        return { ...r, editQty: clamped };
      }),
    );
  };

  const handleExecuteBatch = async () => {
    if (!canApprove || selectedRows.length === 0 || executing) return;
    setExecuting(true);
    setExecError("");
    if (!idemRef.current) {
      idemRef.current = crypto.randomUUID();
    }
    try {
      const payloadItems: ExecuteBatchItemInput[] = selectedRows.map((r) => ({
        item_key: r.item_key,
        action_type: r.action_type,
        kind: r.kind,
        product_id: r.product_id,
        location_id: r.location_id,
        source_location_id: r.source_location_id,
        supplier_id: r.supplier_id,
        quantity: r.editQty,
        unit_cost_vnd: r.unit_cost_vnd,
        new_selling_price_vnd: r.action_type === "REVIEW_PRICE" ? r.editPrice : null,
        discount_pct: r.action_type === "CLEAR_STOCK" ? r.editDiscount : null,
        new_reorder_level: r.action_type === "RAISE_MIN_STOCK" ? r.editQty : null,
      }));
      const res = await executePolicyBatch({
        items: payloadItems,
        horizon_days: horizonDays,
        service_level: "SL_90",
        payment_mode: paymentMode,
        publish_clearances_to_shop: publishShop,
        notify_branch_managers: notifyManagers,
        note: `Duyệt gộp tối ưu ngân sách ${formatCurrencyVnd(plan?.budget_vnd ?? parsedBudget)}`,
        idempotency_key: idemRef.current,
      });
      setExecResult(res);
      onExecuted();
    } catch (failure) {
      setExecError(
        formatUserFacingError(
          failure,
          "Chưa thực thi gộp được. Bạn có thể bấm thử lại, hệ thống chống tạo trùng phiếu.",
        ),
      );
    } finally {
      setExecuting(false);
    }
  };

  return (
    <>
      <section
        aria-label="Bộ tối ưu giỏ quyết định theo ngân sách"
        data-testid="budget-optimizer-bar"
        className="rounded-xl border border-primary/25 bg-gradient-to-r from-blue-50/70 via-surface to-indigo-50/50 p-3.5 shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
      >
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-primary px-2.5 py-0.5 text-xs font-semibold text-white">
                <Zap className="h-3.5 w-3.5" aria-hidden="true" />
                Lập phương án tối ưu theo ngân sách
              </span>
              {costVisible && cashflowVnd !== null ? (
                <span className="inline-flex items-center gap-1 text-xs font-semibold text-emerald-700 tabular-nums">
                  <Wallet className="h-3.5 w-3.5" aria-hidden="true" />
                  Dòng tiền khả dụng (30 ngày): {formatCurrencyVnd(Math.max(0, cashflowVnd))}
                </span>
              ) : null}
            </div>
            <p className="mt-1 text-xs text-text-secondary">
              Tự động gom 100% lệnh điều chuyển 0 ₫, sửa giá lỗ, xả cận hạn và chọn giỏ nhập hàng lợi nhuận cao nhất trong đúng hạn mức tiền mặt bạn đặt.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {costVisible ? (
              <>
                <div className="flex items-center rounded-lg border border-border-strong bg-surface px-2.5">
                  <label htmlFor="optimizer-budget-input" className="sr-only">
                    Ngân sách chi nhập hàng (VND)
                  </label>
                  <input
                    id="optimizer-budget-input"
                    data-testid="optimizer-budget-input"
                    inputMode="numeric"
                    value={budgetText}
                    onChange={(e) => setBudgetText(e.target.value.replace(/[^\d]/g, ""))}
                    placeholder="20000000"
                    className="h-9 w-28 bg-transparent text-sm font-bold text-on-surface tabular-nums focus:outline-none sm:w-32"
                  />
                  <span className="text-xs font-medium text-text-secondary">₫</span>
                </div>
                <div className="flex flex-wrap items-center gap-1">
                  {PRESET_BUDGETS.map((p) => (
                    <button
                      key={p.value}
                      type="button"
                      onClick={() => setBudgetText(String(p.value))}
                      className={cn(
                        "h-8 cursor-pointer rounded-full border px-2.5 text-xs font-medium transition-colors",
                        parsedBudget === p.value
                          ? "border-primary bg-primary-soft text-primary"
                          : "border-border bg-surface text-text-secondary hover:border-primary hover:text-primary",
                      )}
                    >
                      {p.label}
                    </button>
                  ))}
                  {cashflowVnd !== null && cashflowVnd > 0 ? (
                    <button
                      type="button"
                      onClick={() => setBudgetText(String(cashflowVnd))}
                      className="h-8 cursor-pointer rounded-full border border-emerald-300 bg-emerald-50 px-2.5 text-xs font-semibold text-emerald-800 hover:bg-emerald-100"
                    >
                      Tối đa theo dòng tiền
                    </button>
                  ) : null}
                </div>
              </>
            ) : null}
            <Button
              data-testid="optimizer-run-btn"
              className="h-9 shrink-0 font-semibold"
              disabled={loading}
              onClick={() => void runOptimizer()}
            >
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              {loading ? "Đang tối ưu…" : "Tính phương án tối ưu"}
            </Button>
          </div>
        </div>
        {error ? (
          <p role="alert" className="mt-2 text-xs font-medium text-danger-text">
            {error}
          </p>
        ) : null}
      </section>

      {plan ? (
        <Dialog
          testId="budget-optimizer-modal"
          title={
            execResult
              ? "Kết quả duyệt thực thi gộp"
              : "Phương án tối ưu giỏ quyết định theo ngân sách"
          }
          subtitle={
            execResult
              ? execResult.message_vi
              : `Ngân sách đặt ra: ${formatCurrencyVnd(plan.budget_vnd)} · Ưu tiên tuyệt đối điều chuyển 0 ₫ trước khi mua mới`
          }
          onClose={() => {
            setPlan(null);
            setExecResult(null);
          }}
          footer={
            execResult ? (
              <div className="flex justify-end">
                <Button
                  className="h-10"
                  onClick={() => {
                    setPlan(null);
                    setExecResult(null);
                  }}
                >
                  Đóng &amp; Xem bảng mới
                </Button>
              </div>
            ) : (
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="text-xs text-text-secondary tabular-nums">
                  Đã chọn <strong className="text-on-surface">{selectedRows.length}</strong> mục
                  {costVisible ? (
                    <>
                      {" "}
                      · Dự kiến trừ{" "}
                      <strong
                        className={cn(
                          overBudget ? "text-danger-text" : "text-amber-800",
                        )}
                      >
                        −{formatCurrencyVnd(liveTotals.cashOut)}
                      </strong>
                    </>
                  ) : null}
                </p>
                <div className="flex items-center gap-2">
                  <Button variant="outline" className="h-10" onClick={() => setPlan(null)}>
                    Đóng
                  </Button>
                  {canApprove ? (
                    <Button
                      data-testid="optimizer-execute-batch-btn"
                      className="h-10 font-semibold"
                      disabled={executing || selectedRows.length === 0}
                      onClick={() => void handleExecuteBatch()}
                    >
                      {executing
                        ? "Đang thực thi gộp…"
                        : `Duyệt thực thi gộp (${selectedRows.length} mục${costVisible && liveTotals.cashOut > 0 ? ` · −${formatCompactVnd(liveTotals.cashOut)}` : " · 0 ₫"})`}
                    </Button>
                  ) : null}
                </div>
              </div>
            )
          }
        >
          {execResult ? (
            <div className="space-y-4">
              <div className="flex items-start gap-3 rounded-xl border border-emerald-200 bg-emerald-50 p-3.5">
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-emerald-700" />
                <div className="text-sm">
                  <p className="font-semibold text-emerald-900">{execResult.message_vi}</p>
                  <p className="mt-1 text-xs text-emerald-800 tabular-nums">
                    Tiền đã trừ vào dòng tiền: −{formatCurrencyVnd(execResult.total_cash_deducted_vnd)} ·
                    Vốn tiết kiệm nhờ điều chuyển: +{formatCurrencyVnd(execResult.total_capital_saved_vnd)}
                  </p>
                </div>
              </div>
              <ul className="max-h-72 divide-y divide-border overflow-y-auto rounded-xl border border-border text-sm">
                {execResult.results.map((r) => (
                  <li
                    key={r.item_key}
                    className="flex items-center justify-between gap-3 px-3.5 py-2.5"
                  >
                    <div className="min-w-0">
                      <span
                        className={cn(
                          "mr-2 inline-block rounded px-1.5 py-0.5 text-[11px] font-bold",
                          r.status === "EXECUTED"
                            ? "bg-emerald-100 text-emerald-800"
                            : r.status === "SKIPPED"
                              ? "bg-slate-100 text-slate-700"
                              : "bg-rose-100 text-rose-700",
                        )}
                      >
                        {r.status === "EXECUTED"
                          ? "Hoàn tất"
                          : r.status === "SKIPPED"
                            ? "Bỏ qua"
                            : "Chưa xử lý"}
                      </span>
                      <span className="text-on-surface">{r.message_vi}</span>
                    </div>
                    {r.href ? (
                      <Link
                        href={r.href}
                        onClick={() => setPlan(null)}
                        className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold text-primary hover:underline"
                      >
                        {r.code ?? "Mở phiếu"}
                        <ExternalLink className="h-3 w-3" />
                      </Link>
                    ) : null}
                  </li>
                ))}
              </ul>
            </div>
          ) : (
            <div className="space-y-4">
              {/* Impact Summary Grid */}
              <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-4">
                <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-2.5">
                  <p className="text-[11px] font-medium text-amber-800">Tổng tiền sẽ trừ</p>
                  <p className="mt-0.5 text-base font-bold text-amber-900 tabular-nums">
                    {costVisible ? `−${formatCompactVnd(liveTotals.cashOut)}` : "0 ₫"}
                  </p>
                </div>
                <div className="rounded-lg border border-border bg-surface-subtle p-2.5">
                  <p className="text-[11px] font-medium text-text-secondary">Ngân sách còn lại</p>
                  <p
                    className={cn(
                      "mt-0.5 text-base font-bold tabular-nums",
                      overBudget ? "text-danger-text" : "text-on-surface",
                    )}
                  >
                    {costVisible
                      ? formatCompactVnd(plan.budget_vnd - liveTotals.cashOut)
                      : "—"}
                  </p>
                </div>
                <div className="rounded-lg border border-blue-200 bg-blue-50/70 p-2.5">
                  <p className="text-[11px] font-medium text-blue-800">Tiết kiệm nhờ điều chuyển</p>
                  <p className="mt-0.5 text-base font-bold text-blue-900 tabular-nums">
                    +{formatCompactVnd(liveTotals.saved)}
                  </p>
                </div>
                <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-2.5">
                  <p className="text-[11px] font-medium text-emerald-800">Doanh thu bảo vệ</p>
                  <p className="mt-0.5 text-base font-bold text-emerald-900 tabular-nums">
                    ~{formatCompactVnd(liveTotals.protectedRev)}
                  </p>
                </div>
              </div>

              {overBudget ? (
                <p className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs font-medium text-danger-text">
                  Tổng tiền nhập hàng đang chọn ({formatCurrencyVnd(liveTotals.cashOut)}) vượt ngân sách ({formatCurrencyVnd(plan.budget_vnd)}). Bạn có thể bỏ tích hoặc giảm số lượng bớt.
                </p>
              ) : null}

              {/* Group 1: Zero-cost actions */}
              <div className="space-y-2">
                <h4 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-blue-700">
                  <Truck className="h-3.5 w-3.5" aria-hidden="true" />
                  1. Hành động 0 ₫ tiết kiệm vốn ({zeroCostRows.length} mục)
                </h4>
                {zeroCostRows.length === 0 ? (
                  <p className="rounded-lg border border-border px-3 py-2 text-xs text-text-secondary">
                    Không có hành động 0 ₫ nào đang chờ xử lý.
                  </p>
                ) : (
                  <ul className="max-h-52 divide-y divide-border overflow-y-auto rounded-xl border border-border">
                    {zeroCostRows.map((row) => {
                      const badge = ACTION_BADGE[row.action_type];
                      return (
                        <li
                          key={row.item_key}
                          className="flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs"
                        >
                          <label className="flex min-w-0 flex-1 cursor-pointer items-start gap-2.5">
                            <input
                              type="checkbox"
                              checked={row.checked}
                              onChange={() => toggleRow(row.item_key)}
                              className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--color-primary)]"
                            />
                            <span className="min-w-0">
                              <span className="font-semibold text-on-surface">
                                {row.product_name}
                              </span>{" "}
                              <span className="text-text-secondary">· {row.location_name}</span>
                              <span className="mt-0.5 flex flex-wrap items-center gap-1.5">
                                <span
                                  className={cn(
                                    "rounded border px-1.5 py-0.5 text-[10px] font-semibold",
                                    badge.tone,
                                  )}
                                >
                                  {badge.label}
                                </span>
                                <span className="text-text-secondary">{row.reason_vi}</span>
                              </span>
                            </span>
                          </label>
                          {row.action_type === "TRANSFER_CENTRAL" ||
                          row.action_type === "TRANSFER_PEER" ? (
                            <div className="flex items-center gap-1.5">
                              <input
                                type="number"
                                min={1}
                                max={row.max_available_qty ?? 999999}
                                value={row.editQty}
                                onChange={(e) =>
                                  updateRowQty(row.item_key, Number(e.target.value) || 0)
                                }
                                className="h-8 w-16 rounded border border-border-strong px-2 text-right font-bold tabular-nums"
                              />
                              <span className="text-text-secondary">{row.unit}</span>
                            </div>
                          ) : null}
                        </li>
                      );
                    })}
                  </ul>
                )}
              </div>

              {/* Group 2: Budget-constrained Supplier Purchases */}
              {costVisible ? (
                <div className="space-y-2">
                  <h4 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-amber-800">
                    <PackagePlus className="h-3.5 w-3.5" aria-hidden="true" />
                    2. Nhập hàng tối ưu trong ngân sách ({buyRows.filter((b) => b.checked).length}/
                    {buyRows.length} mục)
                  </h4>
                  {buyRows.length === 0 ? (
                    <p className="rounded-lg border border-border px-3 py-2 text-xs text-text-secondary">
                      Toàn bộ thiếu hụt đã được xử lý bằng điều chuyển 0 ₫ — chưa cần chi tiền nhập mới!
                    </p>
                  ) : (
                    <ul className="max-h-52 divide-y divide-border overflow-y-auto rounded-xl border border-border">
                      {buyRows.map((row) => {
                        const rowCost = Math.max(0, row.editQty) * (row.unit_cost_vnd ?? 0);
                        return (
                          <li
                            key={row.item_key}
                            className={cn(
                              "flex flex-wrap items-center justify-between gap-2 px-3 py-2 text-xs",
                              !row.checked && "bg-surface-subtle/60 opacity-75",
                            )}
                          >
                            <label className="flex min-w-0 flex-1 cursor-pointer items-start gap-2.5">
                              <input
                                type="checkbox"
                                checked={row.checked}
                                onChange={() => toggleRow(row.item_key)}
                                className="mt-0.5 h-4 w-4 shrink-0 accent-[var(--color-primary)]"
                              />
                              <span className="min-w-0">
                                <span className="font-semibold text-on-surface">
                                  {row.product_name}
                                </span>{" "}
                                <span className="text-text-secondary">· {row.location_name}</span>
                                <span className="block text-[11px] text-text-secondary">
                                  {row.supplier_name} · Đơn giá{" "}
                                  {formatCurrencyVnd(row.unit_cost_vnd ?? 0)} · Bảo vệ ~
                                  {formatCompactVnd(row.protected_revenue_vnd)}
                                </span>
                              </span>
                            </label>
                            <div className="flex items-center gap-2">
                              <input
                                type="number"
                                min={1}
                                value={row.editQty}
                                onChange={(e) =>
                                  updateRowQty(row.item_key, Number(e.target.value) || 0)
                                }
                                className="h-8 w-16 rounded border border-border-strong px-2 text-right font-bold tabular-nums"
                              />
                              <span className="w-24 text-right font-bold text-amber-800 tabular-nums">
                                −{formatCompactVnd(rowCost)}
                              </span>
                            </div>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                </div>
              ) : null}

              {/* Execution options */}
              <div className="flex flex-wrap items-center gap-4 rounded-lg bg-surface-subtle px-3 py-2.5 text-xs">
                {costVisible && buyRows.some((r) => r.checked) ? (
                  <label className="inline-flex cursor-pointer items-center gap-1.5 font-medium text-on-surface">
                    <input
                      type="checkbox"
                      checked={paymentMode === "PAY_FULL"}
                      onChange={(e) =>
                        setPaymentMode(e.target.checked ? "PAY_FULL" : "RECORD_PAYABLE")
                      }
                      className="h-4 w-4 accent-[var(--color-primary)]"
                    />
                    Trả đủ 100% &amp; trừ tiền quỹ ngay
                  </label>
                ) : null}
                <label className="inline-flex cursor-pointer items-center gap-1.5 font-medium text-on-surface">
                  <input
                    type="checkbox"
                    checked={publishShop}
                    onChange={(e) => setPublishShop(e.target.checked)}
                    className="h-4 w-4 accent-[var(--color-primary)]"
                  />
                  Mở ưu đãi xả lô trực tiếp trên Shop
                </label>
                <label className="inline-flex cursor-pointer items-center gap-1.5 font-medium text-on-surface">
                  <input
                    type="checkbox"
                    checked={notifyManagers}
                    onChange={(e) => setNotifyManagers(e.target.checked)}
                    className="h-4 w-4 accent-[var(--color-primary)]"
                  />
                  Gửi chỉ đạo tới Quản lý cơ sở
                </label>
              </div>

              {execError ? (
                <p
                  role="alert"
                  className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs font-medium text-danger-text"
                >
                  {execError}
                </p>
              ) : null}
            </div>
          )}
        </Dialog>
      ) : null}
    </>
  );
}
