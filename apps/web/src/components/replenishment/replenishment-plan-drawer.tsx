"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ClipboardCheck,
  FilePlus2,
  History,
  RefreshCw,
  Send,
  ShoppingCart,
  SlidersHorizontal,
  Warehouse,
  X,
  XCircle,
} from "lucide-react";
import {
  classifyReplenishmentError,
  formatSuggestedQuantityVi,
  getBlockingReasonLabelVi,
  getDraftDocStatusMeta,
  getEligibilityMeta,
  getExecutionStatusMeta,
  getPlanEventLabelVi,
  getPlanStatusMeta,
  getPriorityMeta,
  getRiskFlagLabelVi,
  getRiskLevelMeta,
  getVersionChangeLabelVi,
  makeReplenishmentIdempotencyKey,
  mapScopeModeLabelVi,
  mapServiceLevelShortVi,
  parseNonNegativeIntInput,
} from "@/components/replenishment/replenishment-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  adjustReplenishmentPlan,
  approveReplenishmentPlan,
  createReplenishmentDrafts,
  evaluateReplenishmentOutcome,
  rejectReplenishmentPlan,
  submitReplenishmentPlan,
} from "@/lib/api/client";
import {
  formatCostVnd,
  formatCurrency,
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { sanitizeBusinessNote } from "@/lib/plain-language";
import type {
  ReplenishmentEvaluatedLine,
  ReplenishmentHorizonDays,
  ReplenishmentLineAdjustmentInput,
  ReplenishmentPlanDetailResponse,
} from "@/types/replenishment";

export interface ReplenishmentPlanDrawerProps {
  open: boolean;
  loading: boolean;
  errorMessage: string;
  plan: ReplenishmentPlanDetailResponse | null;
  canPropose: boolean;
  canApproveAndDraft: boolean;
  onClose: () => void;
  onPlanUpdated: (updated: ReplenishmentPlanDetailResponse) => void;
  onRetryLoad: () => void;
}

interface LineEditDraft {
  transferQty: string;
  buyPurchaseQty: string;
  reason: string;
}

export function ReplenishmentPlanDrawer({
  open,
  loading,
  errorMessage,
  plan,
  canPropose,
  canApproveAndDraft,
  onClose,
  onPlanUpdated,
  onRetryLoad,
}: ReplenishmentPlanDrawerProps) {
  const onCloseRef = useRef(onClose);
  useEffect(() => {
    onCloseRef.current = onClose;
  }, [onClose]);

  const [editingLineId, setEditingLineId] = useState<string | null>(null);
  const [lineDraft, setLineDraft] = useState<LineEditDraft>({
    transferQty: "",
    buyPurchaseQty: "",
    reason: "",
  });
  const [budgetEditInput, setBudgetEditInput] = useState<string>("");
  const [changeNote, setChangeNote] = useState<string>("");
  const [decisionReason, setDecisionReason] = useState<string>("");
  const [outcomeWindow, setOutcomeWindow] =
    useState<ReplenishmentHorizonDays>(7);
  const [outcomeFeedback, setOutcomeFeedback] = useState<string>("");
  const [busyAction, setBusyAction] = useState<string | null>(null);
  const [actionBanner, setActionBanner] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);

  const prevPlanVerKey = plan ? `${plan.plan_id}:${plan.current_version}` : "";
  const [syncedKey, setSyncedKey] = useState<string>("");
  const [showAllLines, setShowAllLines] = useState(false);
  const orderLines = (plan?.lines ?? []).filter(
    (ln) =>
      ln.eligibility_status !== "ABSTAINED_MISSING_INPUTS" &&
      ln.eligibility_status !== "SUFFICIENT_INVENTORY_POSITION",
  );
  const shownLines =
    showAllLines || orderLines.length === 0 ? (plan?.lines ?? []) : orderLines;
  if (prevPlanVerKey && prevPlanVerKey !== syncedKey && plan) {
    setSyncedKey(prevPlanVerKey);
    setBudgetEditInput(plan.budget_cap_vnd ?? "");
    setEditingLineId(null);
    setActionBanner(null);
  }

  useEffect(() => {
    if (!open) {
      return;
    }
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onCloseRef.current();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open]);

  if (!open) {
    return null;
  }

  const isEditable =
    Boolean(plan) &&
    canPropose &&
    (plan?.status === "DRAFT" || plan?.status === "PENDING_APPROVAL");

  const startEditLine = (ln: ReplenishmentEvaluatedLine) => {
    if (!ln.line_id || ln.eligibility_status === "ABSTAINED_MISSING_INPUTS") {
      return;
    }
    setEditingLineId(ln.line_id);
    setLineDraft({
      transferQty: String(ln.effective_transfer_base_qty ?? 0),
      buyPurchaseQty: String(ln.effective_buy_purchase_qty ?? 0),
      reason: ln.manager_override_reason ?? "",
    });
    setActionBanner(null);
  };

  const handleSaveLineAdjustment = async (ln: ReplenishmentEvaluatedLine) => {
    if (!plan || !ln.line_id) return;
    const parsedTrf = parseNonNegativeIntInput(lineDraft.transferQty);
    if (!parsedTrf.ok) {
      setActionBanner({
        kind: "error",
        text: parsedTrf.errorVi ?? "Số lượng điều chuyển không hợp lệ.",
      });
      return;
    }
    const parsedBuy = parseNonNegativeIntInput(lineDraft.buyPurchaseQty);
    if (!parsedBuy.ok) {
      setActionBanner({
        kind: "error",
        text: parsedBuy.errorVi ?? "Số lượng đặt mua không hợp lệ.",
      });
      return;
    }
    const trimmedReason = lineDraft.reason.trim();
    if (trimmedReason.length < 3) {
      setActionBanner({
        kind: "error",
        text: "Vui lòng nhập lý do điều chỉnh tối thiểu 3 ký tự.",
      });
      return;
    }

    const adjItem: ReplenishmentLineAdjustmentInput = {
      line_id: ln.line_id,
      manager_transfer_base_qty: parsedTrf.value ?? 0,
      manager_buy_purchase_qty: parsedBuy.value ?? 0,
      override_reason: trimmedReason,
    };

    setBusyAction("adjust-line");
    setActionBanner(null);
    try {
      const updated = await adjustReplenishmentPlan(plan.plan_id, {
        expected_version: plan.current_version,
        change_note:
          changeNote.trim() ||
          `Điều chỉnh dòng ${ln.product_name}: ${trimmedReason}`,
        adjustments: [adjItem],
      });
      onPlanUpdated(updated);
      setEditingLineId(null);
      setChangeNote("");
      setActionBanner({
        kind: "success",
        text: `Đã lưu bản chụp bất biến v${updated.current_version}.`,
      });
    } catch (err) {
      setActionBanner({
        kind: "error",
        text: classifyReplenishmentError(err),
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleUpdateBudgetOrRefresh = async (refreshSnapshot: boolean) => {
    if (!plan) return;
    let nextBudget: number | null = null;
    let clearBudget = false;
    if (!refreshSnapshot) {
      const parsedB = parseNonNegativeIntInput(budgetEditInput);
      if (!parsedB.ok) {
        setActionBanner({
          kind: "error",
          text: parsedB.errorVi ?? "Trần ngân sách phải là số nguyên đồng (VND).",
        });
        return;
      }
      nextBudget = parsedB.value;
      clearBudget = parsedB.value === null;
    }

    setBusyAction(refreshSnapshot ? "refresh-snap" : "update-budget");
    setActionBanner(null);
    try {
      const updated = await adjustReplenishmentPlan(plan.plan_id, {
        expected_version: plan.current_version,
        budget_cap_vnd: refreshSnapshot ? undefined : nextBudget,
        clear_budget_cap: refreshSnapshot ? false : clearBudget,
        refresh_from_active_snapshot: refreshSnapshot,
        change_note:
          changeNote.trim() ||
          (refreshSnapshot
            ? "Làm mới dẫn chứng theo phiên bản dữ liệu hiện hành"
            : clearBudget
              ? "Gỡ trần ngân sách trên kế hoạch bổ sung"
              : `Cập nhật trần ngân sách ${formatNumberVi(nextBudget ?? 0)} VND`),
        adjustments: [],
      });
      onPlanUpdated(updated);
      setChangeNote("");
      setActionBanner({
        kind: "success",
        text: refreshSnapshot
          ? `Đã làm mới dẫn chứng sang phiên bản v${updated.current_version}.`
          : `Đã cập nhật ngân sách sang phiên bản v${updated.current_version}.`,
      });
    } catch (err) {
      setActionBanner({
        kind: "error",
        text: classifyReplenishmentError(err),
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleSubmitForApproval = async () => {
    if (!plan) return;
    setBusyAction("submit");
    setActionBanner(null);
    try {
      const updated = await submitReplenishmentPlan(
        plan.plan_id,
        decisionReason.trim() || "Trình quản lý rà soát và phê duyệt bổ sung hàng",
      );
      onPlanUpdated(updated);
      setActionBanner({
        kind: "success",
        text: "Đã chuyển kế hoạch sang trạng thái chờ quản lý phê duyệt.",
      });
    } catch (err) {
      setActionBanner({
        kind: "error",
        text: classifyReplenishmentError(err),
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleApprove = async (createDraftsNow: boolean) => {
    if (!plan) return;
    setBusyAction(createDraftsNow ? "approve-and-draft" : "approve");
    setActionBanner(null);
    try {
      const updated = await approveReplenishmentPlan(plan.plan_id, {
        expected_version: plan.current_version,
        idempotency_key: makeReplenishmentIdempotencyKey("rpln-appr"),
        decision_reason:
          decisionReason.trim() ||
          "Đồng ý phương án bổ sung và phân bổ hàng đã rà soát",
        link_decision_proposal: true,
        create_drafts_immediately: createDraftsNow,
      });
      onPlanUpdated(updated);
      setActionBanner({
        kind: "success",
        text: createDraftsNow
          ? "Đã phê duyệt kế hoạch và khởi tạo đơn mua hàng / phiếu chuyển kho nháp."
          : "Đã phê duyệt kế hoạch bổ sung hàng và ghi nhận liên kết quyết định.",
      });
    } catch (err) {
      setActionBanner({
        kind: "error",
        text: classifyReplenishmentError(err),
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleReject = async () => {
    if (!plan) return;
    const reason = decisionReason.trim();
    if (reason.length < 5) {
      setActionBanner({
        kind: "error",
        text: "Vui lòng nhập lý do từ chối tối thiểu 5 ký tự.",
      });
      return;
    }
    setBusyAction("reject");
    setActionBanner(null);
    try {
      const updated = await rejectReplenishmentPlan(plan.plan_id, {
        expected_version: plan.current_version,
        decision_reason: reason,
      });
      onPlanUpdated(updated);
      setActionBanner({
        kind: "success",
        text: "Đã từ chối kế hoạch bổ sung hàng.",
      });
    } catch (err) {
      setActionBanner({
        kind: "error",
        text: classifyReplenishmentError(err),
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleCreateDrafts = async () => {
    if (!plan) return;
    setBusyAction("create-drafts");
    setActionBanner(null);
    try {
      const updated = await createReplenishmentDrafts(plan.plan_id, {
        idempotency_key: makeReplenishmentIdempotencyKey("rpln-exec"),
        note:
          decisionReason.trim() ||
          "Khởi tạo chứng từ mua hàng và chuyển kho nháp từ kế hoạch đã duyệt",
      });
      onPlanUpdated(updated);
      setActionBanner({
        kind: "success",
        text: "Đã sinh đơn mua hàng nháp và phiếu chuyển kho nháp (không tự động đặt hàng).",
      });
    } catch (err) {
      setActionBanner({
        kind: "error",
        text: classifyReplenishmentError(err),
      });
    } finally {
      setBusyAction(null);
    }
  };

  const handleEvaluateOutcome = async () => {
    if (!plan) return;
    setBusyAction("evaluate-outcome");
    setActionBanner(null);
    try {
      const updated = await evaluateReplenishmentOutcome(plan.plan_id, {
        window_days: outcomeWindow,
        feedback_summary: outcomeFeedback.trim() || null,
      });
      onPlanUpdated(updated);
      setActionBanner({
        kind: "success",
        text: "Đã cập nhật tỷ lệ thực nhận và kết quả quan sát trước–sau.",
      });
    } catch (err) {
      setActionBanner({
        kind: "error",
        text: classifyReplenishmentError(err),
      });
    } finally {
      setBusyAction(null);
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex justify-end bg-navy-900/50 backdrop-blur-[1px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="replenishment-plan-drawer-title"
      data-testid="replenishment-plan-drawer"
    >
      <div className="@container flex h-full w-full max-w-4xl min-w-0 flex-col overflow-hidden border-l border-border bg-surface shadow-2xl">
        {/* Header */}
        <div className="flex items-start justify-between gap-3 border-b border-border bg-surface-subtle/60 px-5 py-4">
          <div className="min-w-0 flex-1 space-y-1">
            {plan ? (
              <>
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono text-xs font-semibold text-primary">
                    {plan.plan_code}
                  </span>
                  <Badge
                    variant={getPlanStatusMeta(plan.status).variant}
                    className="whitespace-nowrap"
                  >
                    {getPlanStatusMeta(plan.status).label}
                  </Badge>
                  <Badge
                    variant={getExecutionStatusMeta(plan.execution_status).variant}
                    className="whitespace-nowrap"
                  >
                    {getExecutionStatusMeta(plan.execution_status).label}
                  </Badge>
                  <Badge variant="neutral" className="whitespace-nowrap">
                    Phiên bản v{plan.current_version}
                  </Badge>
                  {plan.is_snapshot_stale ? (
                    <Badge variant="warning" className="whitespace-nowrap">
                      Cần làm mới dữ liệu
                    </Badge>
                  ) : null}
                </div>
                <h2
                  id="replenishment-plan-drawer-title"
                  className="text-base font-semibold text-on-surface"
                >
                  {plan.title}
                </h2>
                <p className="text-xs text-text-secondary">
                  {mapScopeModeLabelVi(plan.scope_mode)}
                  {plan.target_location_name ? ` · ${plan.target_location_name}` : ""}{" "}
                  · Kỳ rà soát {plan.review_horizon_days} ngày ·{" "}
                  {mapServiceLevelShortVi(plan.target_service_level)} · Người lập:{" "}
                  <strong className="text-on-surface">
                    {plan.created_by_display_name}
                  </strong>
                </p>
              </>
            ) : (
              <h2
                id="replenishment-plan-drawer-title"
                className="text-base font-semibold text-on-surface"
              >
                Chi tiết kế hoạch bổ sung hàng
              </h2>
            )}
          </div>

          <Button
            type="button"
            variant="ghost"
            size="sm"
            className="shrink-0"
            data-testid="close-replenishment-drawer-btn"
            onClick={onClose}
            aria-label="Đóng ngăn chi tiết kế hoạch"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>

        {/* Body */}
        <div className="flex-1 space-y-5 overflow-y-auto p-5">
          {loading ? (
            <div className="space-y-4" aria-label="Đang tải chi tiết kế hoạch">
              <Skeleton className="h-24 w-full rounded-xl" />
              <Skeleton className="h-48 w-full rounded-xl" />
              <Skeleton className="h-48 w-full rounded-xl" />
            </div>
          ) : errorMessage ? (
            <div
              role="alert"
              className="rounded-xl border border-danger-border bg-danger-bg/60 p-4 text-xs text-danger-text"
            >
              <p className="font-medium">{errorMessage}</p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="mt-2.5"
                onClick={onRetryLoad}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          ) : plan ? (
            <>
              {actionBanner ? (
                <div
                  role={actionBanner.kind === "error" ? "alert" : "status"}
                  data-testid="replenishment-drawer-banner"
                  className={
                    actionBanner.kind === "error"
                      ? "rounded-xl border border-danger-border bg-danger-bg px-4 py-3 text-xs font-medium text-danger-text"
                      : "rounded-xl border border-success-border bg-success-bg px-4 py-3 text-xs font-medium text-success-text"
                  }
                >
                  {actionBanner.text}
                </div>
              ) : null}

              {plan.is_snapshot_stale &&
              (plan.status === "DRAFT" || plan.status === "PENDING_APPROVAL") ? (
                <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-warning-border bg-warning-bg/70 px-4 py-3 text-xs text-warning-text">
                  <div className="flex items-start gap-2">
                    <AlertTriangle
                      className="mt-0.5 h-4 w-4 shrink-0"
                      aria-hidden="true"
                    />
                    <span>
                      Dữ liệu bán hàng vừa có phiên chụp mới hơn bản gắn trên kế
                      hoạch ({plan.pinned_snapshot_id ?? "hiện tại"}). Vui lòng làm
                      mới dẫn chứng sang phiên bản kế tiếp trước khi phê duyệt.
                    </span>
                  </div>
                  {canPropose ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      data-testid="replenishment-refresh-snapshot-btn"
                      disabled={busyAction !== null}
                      onClick={() => void handleUpdateBudgetOrRefresh(true)}
                    >
                      <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Làm mới dẫn chứng</span>
                    </Button>
                  ) : null}
                </div>
              ) : null}

              {/* Summary Strip */}
              <div className="grid grid-cols-2 gap-3 @xl:grid-cols-4">
                <Card>
                  <CardContent className="p-3.5">
                    <p className="text-xs text-text-secondary">
                      Cần bù / Thiếu thông tin
                    </p>
                    <p className="mt-1 text-lg font-bold text-on-surface tabular-nums">
                      {formatNumberVi(plan.actionable_lines_count)} /{" "}
                      <span className="text-text-muted">
                        {formatNumberVi(plan.abstained_lines_count)}
                      </span>
                    </p>
                  </CardContent>
                </Card>
                <Card>
                  <CardContent className="p-3.5">
                    <p className="text-xs text-text-secondary">
                      Điều chuyển
                    </p>
                    <p className="mt-1 text-lg font-bold text-primary tabular-nums">
                      {formatNumberVi(plan.recommended_transfer_base_qty)} đơn vị
                    </p>
                  </CardContent>
                </Card>
                <Card>
                  <CardContent className="p-3.5">
                    <p className="text-xs text-text-secondary">
                      Đặt mua
                    </p>
                    <p className="mt-1 text-lg font-bold text-on-surface tabular-nums">
                      {formatNumberVi(plan.recommended_buy_base_qty)} đơn vị
                    </p>
                  </CardContent>
                </Card>
                <Card>
                  <CardContent className="p-3.5">
                    <p className="text-xs text-text-secondary">
                      Tiền mua dự kiến
                    </p>
                    <p className="mt-1 text-base font-bold text-on-surface tabular-nums whitespace-nowrap">
                      {formatCostVnd(plan.estimated_total_buy_cost_vnd)}
                    </p>
                    {plan.budget_cap_vnd ? (
                      <p className="mt-0.5 text-[11px] text-text-muted tabular-nums whitespace-nowrap">
                        Tối đa {formatCurrency(Number(plan.budget_cap_vnd), "VND")}
                      </p>
                    ) : null}
                  </CardContent>
                </Card>
              </div>

              {/* Budget adjustment & Approval Action Panel */}
              <Card>
                <CardContent className="space-y-3.5 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-xs font-semibold text-on-surface">
                      Duyệt kế hoạch
                    </p>
                    {plan.linked_decision_proposal_id ? (
                      <Link
                        href={`/decisions?tab=proposals&proposal_id=${encodeURIComponent(plan.linked_decision_proposal_id)}`}
                        data-testid="replenishment-linked-decision-link"
                        className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline"
                      >
                        <span>Xem hồ sơ đề xuất</span>
                        <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </Link>
                    ) : null}
                  </div>

                  {isEditable ? (
                    <div className="grid grid-cols-1 gap-3 border-t border-border pt-3 @md:grid-cols-3">
                      <div>
                        <label
                          htmlFor="drawer-budget-cap"
                          className="mb-1 block text-xs font-medium text-text-secondary"
                        >
                          Tiền mua tối đa (đồng)
                        </label>
                        <input
                          id="drawer-budget-cap"
                          type="text"
                          inputMode="numeric"
                          value={budgetEditInput}
                          onChange={(e) => setBudgetEditInput(e.target.value)}
                          placeholder="Không giới hạn"
                          className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        />
                      </div>
                      <div className="@md:col-span-2">
                        <label
                          htmlFor="drawer-change-note"
                          className="mb-1 block text-xs font-medium text-text-secondary"
                        >
                          Lý do điều chỉnh
                        </label>
                        <div className="flex flex-wrap gap-2">
                          <input
                            id="drawer-change-note"
                            type="text"
                            value={changeNote}
                            onChange={(e) => setChangeNote(e.target.value)}
                            placeholder="Không bắt buộc"
                            className="h-9 min-w-[200px] flex-1 rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          />
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            disabled={busyAction !== null}
                            onClick={() => void handleUpdateBudgetOrRefresh(false)}
                          >
                            <SlidersHorizontal
                              className="h-3.5 w-3.5"
                              aria-hidden="true"
                            />
                            <span>Lưu mức tối đa</span>
                          </Button>
                        </div>
                      </div>
                    </div>
                  ) : null}

                  {(plan.status === "DRAFT" ||
                    plan.status === "PENDING_APPROVAL" ||
                    (plan.status === "APPROVED" &&
                      plan.execution_status === "NOT_EXECUTED")) &&
                  (canPropose || canApproveAndDraft) ? (
                    <div className="space-y-2.5 border-t border-border pt-3">
                      <label
                        htmlFor="drawer-decision-reason"
                        className="block text-xs font-medium text-text-secondary"
                      >
                        Ý kiến
                      </label>
                      <input
                        id="drawer-decision-reason"
                        data-testid="replenishment-decision-reason-input"
                        type="text"
                        value={decisionReason}
                        onChange={(e) => setDecisionReason(e.target.value)}
                        placeholder="Bắt buộc khi từ chối"
                        className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />

                      <div className="flex flex-wrap items-center gap-2">
                        {plan.status === "DRAFT" && canPropose ? (
                          <Button
                            type="button"
                            size="sm"
                            variant="outline"
                            data-testid="replenishment-submit-btn"
                            disabled={
                              busyAction !== null || plan.actionable_lines_count === 0
                            }
                            onClick={() => void handleSubmitForApproval()}
                          >
                            <Send className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Gửi duyệt</span>
                          </Button>
                        ) : null}

                        {(plan.status === "DRAFT" ||
                          plan.status === "PENDING_APPROVAL") &&
                        canApproveAndDraft ? (
                          <>
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              data-testid="replenishment-approve-btn"
                              disabled={
                                busyAction !== null ||
                                plan.actionable_lines_count === 0
                              }
                              onClick={() => void handleApprove(false)}
                            >
                              <ClipboardCheck
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                              <span>Chỉ duyệt</span>
                            </Button>

                            <Button
                              type="button"
                              size="sm"
                              variant="primary"
                              data-testid="replenishment-approve-and-draft-btn"
                              disabled={
                                busyAction !== null ||
                                plan.actionable_lines_count === 0
                              }
                              onClick={() => void handleApprove(true)}
                            >
                              <FilePlus2
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                              <span>Duyệt &amp; Tạo phiếu nháp</span>
                            </Button>

                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              data-testid="replenishment-reject-btn"
                              disabled={busyAction !== null}
                              onClick={() => void handleReject()}
                            >
                              <XCircle
                                className="h-3.5 w-3.5 text-danger-text"
                                aria-hidden="true"
                              />
                              <span>Từ chối</span>
                            </Button>
                          </>
                        ) : null}

                        {plan.status === "APPROVED" &&
                        plan.execution_status === "NOT_EXECUTED" &&
                        canApproveAndDraft ? (
                          <Button
                            type="button"
                            size="sm"
                            variant="primary"
                            data-testid="replenishment-create-drafts-btn"
                            disabled={busyAction !== null}
                            onClick={() => void handleCreateDrafts()}
                          >
                            <FilePlus2
                              className="h-3.5 w-3.5"
                              aria-hidden="true"
                            />
                            <span>
                              Sinh đơn mua nháp &amp; phiếu chuyển kho nháp
                            </span>
                          </Button>
                        ) : null}
                      </div>
                    </div>
                  ) : null}
                </CardContent>
              </Card>

              {/* Generated Draft Documents Section */}
              {plan.generated_po_drafts.length > 0 ||
              plan.generated_transfer_drafts.length > 0 ? (
                <Card data-testid="replenishment-generated-drafts-card">
                  <CardContent className="space-y-3 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-xs font-semibold text-on-surface">
                        Chứng từ nháp đã khởi tạo từ kế hoạch (chờ bộ phận mua hàng / kho xử lý tiếp)
                      </p>
                      <Badge variant="teal">Chống tạo trùng đã khóa</Badge>
                    </div>

                    <div className="grid grid-cols-1 gap-3 @md:grid-cols-2">
                      {plan.generated_po_drafts.map((po) => {
                        const poMeta = getDraftDocStatusMeta(po.status);
                        return (
                          <Link
                            key={po.purchase_order_id}
                            href={`/purchasing?tab=orders&po_id=${encodeURIComponent(po.purchase_order_id)}`}
                            data-testid={`generated-po-link-${po.po_code}`}
                            className="block rounded-xl border border-border bg-neutral/60 p-3 text-xs transition-colors hover:bg-neutral"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="inline-flex items-center gap-1.5 font-semibold text-primary">
                                <ShoppingCart
                                  className="h-3.5 w-3.5"
                                  aria-hidden="true"
                                />
                                <span>{po.po_code}</span>
                              </span>
                              <Badge variant={poMeta.variant}>{poMeta.label}</Badge>
                            </div>
                            <p className="mt-1 text-on-surface">
                              {po.supplier_name} → {po.destination_location_name}
                            </p>
                            <p className="mt-0.5 text-text-secondary tabular-nums">
                              {formatNumberVi(po.total_ordered_base_qty)} đơn vị ·{" "}
                              {formatCostVnd(po.total_ordered_amount_vnd)}
                            </p>
                          </Link>
                        );
                      })}

                      {plan.generated_transfer_drafts.map((trf) => {
                        const trfMeta = getDraftDocStatusMeta(trf.status);
                        return (
                          <Link
                            key={trf.transfer_id}
                            href={`/inventory?tab=transfers`}
                            data-testid={`generated-transfer-link-${trf.transfer_code}`}
                            className="block rounded-xl border border-border bg-neutral/60 p-3 text-xs transition-colors hover:bg-neutral"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="inline-flex items-center gap-1.5 font-semibold text-primary">
                                <Warehouse
                                  className="h-3.5 w-3.5"
                                  aria-hidden="true"
                                />
                                <span>{trf.transfer_code}</span>
                              </span>
                              <Badge variant={trfMeta.variant}>{trfMeta.label}</Badge>
                            </div>
                            <p className="mt-1 text-on-surface">
                              {trf.source_location_name} →{" "}
                              {trf.destination_location_name}
                            </p>
                            <p className="mt-0.5 text-text-secondary tabular-nums">
                              Yêu cầu chuyển:{" "}
                              {formatNumberVi(trf.total_requested_qty)} đơn vị
                            </p>
                          </Link>
                        );
                      })}
                    </div>
                  </CardContent>
                </Card>
              ) : null}

              {/* Plan Lines Table & Inline Adjustment */}
              <Card>
                <CardContent className="space-y-3 p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-semibold text-on-surface">
                      Mặt hàng{" "}
                      <span className="font-normal text-text-secondary">
                        {formatNumberVi(shownLines.length)}
                      </span>
                    </p>
                    {plan.lines.length > orderLines.length && orderLines.length > 0 ? (
                      <button
                        type="button"
                        onClick={() => setShowAllLines((current) => !current)}
                        className="cursor-pointer rounded text-xs font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        {showAllLines ? "Chỉ xem dòng cần bù" : "Xem cả dòng không đặt"}
                      </button>
                    ) : null}
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[780px] border-collapse text-left text-xs">
                      <thead>
                        <tr className="border-b border-border text-[11px] font-semibold text-text-secondary">
                          <th className="py-2 pr-3">Mặt hàng &amp; Điểm nhận</th>
                          <th className="px-2 py-2 text-right">Vị thế tồn</th>
                          <th className="px-2 py-2 text-right">Mục tiêu</th>
                          <th className="px-2 py-2 text-right">Điều chuyển</th>
                          <th className="px-2 py-2 text-right">Đặt mua</th>
                          <th className="px-2 py-2 text-right">Ước tính mua</th>
                          <th className="pl-2 py-2">Trạng thái &amp; Điều chỉnh</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {shownLines.map((ln) => {
                          const isAbstain =
                            ln.eligibility_status === "ABSTAINED_MISSING_INPUTS";
                          const eligMeta = getEligibilityMeta(
                            ln.eligibility_status,
                          );
                          const prioMeta = getPriorityMeta(ln.priority_tier);
                          const riskMeta = getRiskLevelMeta(ln.risk_level);
                          const isRowEditing =
                            Boolean(ln.line_id) && editingLineId === ln.line_id;

                          return (
                            <tr
                              key={
                                ln.line_id ??
                                `${ln.destination_location_id}-${ln.external_product_id}`
                              }
                              className="align-top"
                            >
                              <td className="py-3 pr-3">
                                <p className="font-semibold text-on-surface">
                                  {ln.product_name}
                                </p>
                                <p className="text-[11px] text-text-secondary">
                                  {ln.destination_location_name} · {ln.category}
                                </p>
                                {ln.blocking_reasons.length > 0 ? (
                                  <div className="mt-1 flex flex-wrap gap-1">
                                    {ln.blocking_reasons.map((br) => (
                                      <Badge key={br} variant="neutral">
                                        {getBlockingReasonLabelVi(br)}
                                      </Badge>
                                    ))}
                                  </div>
                                ) : null}
                                <details className="mt-1 text-[11px] text-text-secondary">
                                  <summary className="w-fit cursor-pointer rounded font-medium text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
                                    Xem căn cứ
                                  </summary>
                                  <p className="mt-1 leading-relaxed">
                                    {sanitizeBusinessNote(ln.explanation_vi)}
                                  </p>
                                  <p className="mt-1">
                                    {[
                                      `${prioMeta.label} (${ln.priority_score.toFixed(0)} điểm)`,
                                      riskMeta.label,
                                      ...ln.risk_flags.map(getRiskFlagLabelVi),
                                    ].join(" · ")}
                                  </p>
                                </details>
                              </td>

                              <td className="px-2 py-3 text-right tabular-nums">
                                <span className="font-semibold text-on-surface">
                                  {formatNumberVi(ln.inventory_position_qty)}{" "}
                                  {ln.base_unit}
                                </span>
                                <p className="text-[11px] text-text-muted">
                                  Quầy {ln.sellable_qty} · Chuyển{" "}
                                  {ln.inbound_in_transit_qty} · Chờ đơn{" "}
                                  {ln.confirmed_open_po_inbound_qty}
                                </p>
                              </td>

                              <td className="px-2 py-3 text-right tabular-nums">
                                {ln.target_stock_level_units !== null ? (
                                  <>
                                    <span className="font-semibold text-on-surface">
                                      {formatNumberVi(
                                        ln.target_stock_level_units,
                                      )}{" "}
                                      {ln.base_unit}
                                    </span>
                                    <p className="text-[11px] text-text-muted">
                                      An toàn:{" "}
                                      {formatNumberVi(
                                        ln.effective_safety_stock_units ?? 0,
                                      )}
                                    </p>
                                  </>
                                ) : (
                                  <span className="text-text-muted">
                                    Chưa đủ thông tin
                                  </span>
                                )}
                              </td>

                              <td className="px-2 py-3 text-right tabular-nums">
                                <span className="font-semibold text-primary">
                                  {formatSuggestedQuantityVi(
                                    ln.effective_transfer_base_qty,
                                    ln.base_unit,
                                    isAbstain,
                                  )}
                                </span>
                                {ln.donor_location_name ? (
                                  <p className="text-[11px] text-text-muted">
                                    Từ {ln.donor_location_name} (dư{" "}
                                    {ln.donor_surplus_available_qty ?? 0})
                                  </p>
                                ) : null}
                              </td>

                              <td className="px-2 py-3 text-right tabular-nums">
                                {isAbstain ? (
                                  <span className="text-text-muted">
                                    Chưa đủ thông tin
                                  </span>
                                ) : (
                                  <>
                                    <span className="font-semibold text-on-surface">
                                      {formatNumberVi(
                                        ln.effective_buy_purchase_qty ?? 0,
                                      )}{" "}
                                      {ln.purchase_unit || ln.base_unit}
                                    </span>
                                    <p className="text-[11px] text-text-muted">
                                      ={" "}
                                      {formatNumberVi(
                                        ln.effective_buy_base_qty ?? 0,
                                      )}{" "}
                                      {ln.base_unit}
                                      {ln.moq_purchase_units
                                        ? ` · Tối thiểu ${ln.moq_purchase_units}, bội số ${ln.order_multiple_purchase_units ?? 1}`
                                        : ""}
                                    </p>
                                  </>
                                )}
                              </td>

                              <td className="px-2 py-3 text-right tabular-nums whitespace-nowrap">
                                {isAbstain || ln.effective_buy_cost_vnd === null ? (
                                  <span className="text-text-muted">—</span>
                                ) : (
                                  <span className="font-semibold text-on-surface">
                                    {formatCurrency(
                                      Number(ln.effective_buy_cost_vnd),
                                      "VND",
                                    )}
                                  </span>
                                )}
                              </td>

                              <td className="py-3 pl-2">
                                <div className="flex flex-wrap items-center gap-1">
                                  <Badge
                                    variant={eligMeta.variant}
                                    className="whitespace-nowrap"
                                  >
                                    {eligMeta.label}
                                  </Badge>
                                </div>

                                {ln.manager_override_reason ? (
                                  <p className="mt-1 text-[11px] font-medium text-primary">
                                    Đã điều chỉnh: {ln.manager_override_reason}
                                  </p>
                                ) : null}

                                {isEditable && !isAbstain && !isRowEditing ? (
                                  <Button
                                    type="button"
                                    size="sm"
                                    variant="outline"
                                    className="mt-2"
                                    data-testid={`edit-plan-line-${ln.external_product_id}`}
                                    onClick={() => startEditLine(ln)}
                                  >
                                    <span>Điều chỉnh số lượng</span>
                                  </Button>
                                ) : null}

                                {isRowEditing ? (
                                  <div className="mt-2 space-y-2 rounded-lg border border-primary/40 bg-primary-soft/20 p-2.5">
                                    <div className="grid grid-cols-2 gap-2">
                                      <div>
                                        <label className="block text-[10px] font-medium text-text-secondary">
                                          Chuyển kho ({ln.base_unit})
                                        </label>
                                        <input
                                          type="text"
                                          inputMode="numeric"
                                          data-testid={`input-trf-${ln.external_product_id}`}
                                          value={lineDraft.transferQty}
                                          onChange={(e) =>
                                            setLineDraft((prev) => ({
                                              ...prev,
                                              transferQty: e.target.value,
                                            }))
                                          }
                                          className="mt-0.5 h-8 w-full rounded border border-border-strong bg-surface px-2 text-xs tabular-nums"
                                        />
                                      </div>
                                      <div>
                                        <label className="block text-[10px] font-medium text-text-secondary">
                                          Đặt mua ({ln.purchase_unit || ln.base_unit})
                                        </label>
                                        <input
                                          type="text"
                                          inputMode="numeric"
                                          data-testid={`input-buy-${ln.external_product_id}`}
                                          value={lineDraft.buyPurchaseQty}
                                          onChange={(e) =>
                                            setLineDraft((prev) => ({
                                              ...prev,
                                              buyPurchaseQty: e.target.value,
                                            }))
                                          }
                                          className="mt-0.5 h-8 w-full rounded border border-border-strong bg-surface px-2 text-xs tabular-nums"
                                        />
                                      </div>
                                    </div>
                                    <input
                                      type="text"
                                      data-testid={`input-reason-${ln.external_product_id}`}
                                      value={lineDraft.reason}
                                      onChange={(e) =>
                                        setLineDraft((prev) => ({
                                          ...prev,
                                          reason: e.target.value,
                                        }))
                                      }
                                      placeholder="Lý do điều chỉnh dòng này..."
                                      className="h-8 w-full rounded border border-border-strong bg-surface px-2 text-xs"
                                    />
                                    <div className="flex items-center gap-1.5">
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="primary"
                                        data-testid={`save-line-adj-${ln.external_product_id}`}
                                        disabled={busyAction !== null}
                                        onClick={() =>
                                          void handleSaveLineAdjustment(ln)
                                        }
                                      >
                                        <span>Lưu v{plan.current_version + 1}</span>
                                      </Button>
                                      <Button
                                        type="button"
                                        size="sm"
                                        variant="ghost"
                                        onClick={() => setEditingLineId(null)}
                                      >
                                        <span>Hủy</span>
                                      </Button>
                                    </div>
                                  </div>
                                ) : null}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </CardContent>
              </Card>

              <details className="rounded-xl border border-border bg-surface text-sm">
                <summary className="cursor-pointer rounded-xl px-4 py-3 font-semibold text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
                  Căn cứ &amp; công thức
                </summary>
                <div className="space-y-2 border-t border-border px-4 py-3 text-text-secondary">
                  <p>{sanitizeBusinessNote(plan.assumptions.inventory_position_formula_vi)}</p>
                  <p>{sanitizeBusinessNote(plan.assumptions.target_stock_formula_vi)}</p>
                  <p>{sanitizeBusinessNote(plan.assumptions.rounding_and_budget_formula_vi)}</p>
                </div>
              </details>

              {/* Observational Outcome Evaluation Section */}
              {plan.status === "APPROVED" ? (
                <Card data-testid="replenishment-outcome-card">
                  <CardContent className="space-y-3 p-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="text-xs font-semibold text-on-surface">
                        Kết quả sau khi duyệt
                      </p>
                      <Badge variant="neutral">Quan sát trước–sau</Badge>
                    </div>

                    {plan.outcome ? (
                      <div className="space-y-2 rounded-xl border border-border bg-neutral/60 p-3.5 text-xs">
                        <div className="grid grid-cols-1 gap-2 @sm:grid-cols-3 tabular-nums">
                          <div>
                            <span className="text-text-secondary">
                              Tỷ lệ thực nhận nhập kho:
                            </span>{" "}
                            <strong className="text-on-surface">
                              {plan.outcome.execution_adherence_pct.toFixed(1)}%
                            </strong>{" "}
                            (mua {plan.outcome.received_buy_base_qty}/
                            {plan.outcome.planned_buy_base_qty}, chuyển{" "}
                            {plan.outcome.received_transfer_base_qty}/
                            {plan.outcome.planned_transfer_base_qty})
                          </div>
                          <div>
                            <span className="text-text-secondary">
                              Sản lượng bán trước / sau:
                            </span>{" "}
                            <strong className="text-on-surface">
                              {formatNumberVi(plan.outcome.units_sold_before)} /{" "}
                              {formatNumberVi(plan.outcome.units_sold_after)}
                            </strong>{" "}
                            ({plan.outcome.observed_days_after}/
                            {plan.outcome.window_days} ngày sau duyệt)
                          </div>
                          <div>
                            <span className="text-text-secondary">
                              Điểm – mặt hàng cạn tồn hiện tại:
                            </span>{" "}
                            <strong className="text-on-surface">
                              {formatNumberVi(plan.outcome.stockout_pairs_current)}
                            </strong>
                          </div>
                        </div>
                        <p className="text-[11px] text-text-secondary">
                          Kỳ nền:{" "}
                          {formatDateVi(plan.outcome.baseline_start_date)} –{" "}
                          {formatDateVi(plan.outcome.baseline_end_date)} · Kỳ sau
                          duyệt: {formatDateVi(plan.outcome.outcome_start_date)} –{" "}
                          {formatDateVi(plan.outcome.outcome_end_date)}
                        </p>
                        <p className="text-[11px] text-text-muted">
                          {sanitizeBusinessNote(plan.outcome.disclosure_vi)}
                        </p>
                      </div>
                    ) : (
                      <p className="text-xs text-text-secondary">
                        Chưa ghi nhận bản đối chiếu kết quả thực nhận cho kế hoạch này.
                      </p>
                    )}

                    {canPropose ? (
                      <div className="flex flex-wrap items-end gap-2 border-t border-border pt-3">
                        <div>
                          <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                            Cửa sổ đối chiếu
                          </label>
                          <select
                            value={outcomeWindow}
                            onChange={(e) =>
                              setOutcomeWindow(
                                Number(e.target.value) as ReplenishmentHorizonDays,
                              )
                            }
                            className="h-8 rounded-lg border border-border-strong bg-surface px-2.5 text-xs"
                          >
                            <option value={7}>7 ngày</option>
                            <option value={14}>14 ngày</option>
                            <option value={30}>30 ngày</option>
                          </select>
                        </div>
                        <div className="min-w-[200px] flex-1">
                          <label className="mb-1 block text-[11px] font-medium text-text-secondary">
                            Nhận xét thực thi
                          </label>
                          <input
                            type="text"
                            data-testid="replenishment-outcome-feedback-input"
                            value={outcomeFeedback}
                            onChange={(e) => setOutcomeFeedback(e.target.value)}
                            placeholder="Ghi nhận tình trạng giao hàng của nhà cung cấp và điều chuyển..."
                            className="h-8 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs"
                          />
                        </div>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          data-testid="replenishment-evaluate-outcome-btn"
                          disabled={busyAction !== null}
                          onClick={() => void handleEvaluateOutcome()}
                        >
                          <CheckCircle2
                            className="h-3.5 w-3.5"
                            aria-hidden="true"
                          />
                          <span>Cập nhật đối chiếu thực nhận</span>
                        </Button>
                      </div>
                    ) : null}
                  </CardContent>
                </Card>
              ) : null}

              {/* Version & Audit History */}
              <div className="grid grid-cols-1 gap-4 @lg:grid-cols-2">
                <Card>
                  <CardContent className="space-y-2 p-4">
                    <p className="inline-flex items-center gap-1.5 text-xs font-semibold text-on-surface">
                      <History className="h-3.5 w-3.5 text-primary" />
                      <span>Lịch sử phiên bản ({plan.versions.length})</span>
                    </p>
                    <div className="space-y-2 text-xs">
                      {plan.versions.map((ver) => (
                        <div
                          key={ver.version_id}
                          className="rounded-lg border border-border bg-neutral/50 p-2.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-on-surface">
                              v{ver.version_number} ·{" "}
                              {getVersionChangeLabelVi(ver.change_kind)}
                            </span>
                            <span className="text-[11px] text-text-muted tabular-nums">
                              {formatDateTimeVi(ver.created_at)}
                            </span>
                          </div>
                          {ver.change_note ? (
                            <p className="mt-0.5 text-text-secondary">
                              {ver.change_note}
                            </p>
                          ) : null}
                        </div>
                      ))}
                    </div>
                  </CardContent>
                </Card>

                <Card>
                  <CardContent className="space-y-2 p-4">
                    <p className="text-xs font-semibold text-on-surface">
                      Nhật ký kiểm toán kế hoạch ({plan.events.length})
                    </p>
                    <div className="space-y-2 text-xs">
                      {plan.events.map((ev) => (
                        <div
                          key={ev.event_id}
                          className="rounded-lg border border-border bg-neutral/50 p-2.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-on-surface">
                              {getPlanEventLabelVi(ev.event_type)} (v
                              {ev.version_number})
                            </span>
                            <span className="text-[11px] text-text-muted tabular-nums">
                              {formatDateTimeVi(ev.created_at)}
                            </span>
                          </div>
                          <p className="mt-0.5 text-[11px] text-text-secondary">
                            Thực hiện bởi {ev.actor_display_name}
                            {ev.note ? ` — ${ev.note}` : ""}
                          </p>
                        </div>
                      ))}
                    </div>
                  </CardContent>
                </Card>
              </div>
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}
