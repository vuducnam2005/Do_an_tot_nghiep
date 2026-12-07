"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ClipboardList,
  FilePlus2,
  RefreshCw,
  ShieldCheck,
  ShoppingCart,
  SlidersHorizontal,
  Warehouse,
} from "lucide-react";
import {
  buildReplenishmentUrl,
  classifyReplenishmentError,
  formatSuggestedQuantityVi,
  getBlockingReasonLabelVi,
  getEligibilityMeta,
  getExecutionStatusMeta,
  getPlanStatusMeta,
  getPriorityMeta,
  getRiskFlagLabelVi,
  getRiskLevelMeta,
  getServiceLevelZHintVi,
  makeReplenishmentIdempotencyKey,
  mapScopeModeLabelVi,
  mapServiceLevelShortVi,
  parseNonNegativeIntInput,
  parseReplenishmentTab,
  type ReplenishmentTabId,
} from "@/components/replenishment/replenishment-helpers";
import { ReplenishmentPlanDrawer } from "@/components/replenishment/replenishment-plan-drawer";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  createReplenishmentPlan,
  fetchReplenishmentPlanDetail,
  fetchReplenishmentPlans,
  fetchReplenishmentWorkspace,
  previewReplenishmentEvaluation,
} from "@/lib/api/client";
import {
  formatCurrency,
  formatDateTimeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { sanitizeBusinessNote } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  ReplenishmentComputationResult,
  ReplenishmentHorizonDays,
  ReplenishmentPlanDetailResponse,
  ReplenishmentPlansListResponse,
  ReplenishmentScopeMode,
  ReplenishmentWorkspaceResponse,
  ServiceLevelCode,
} from "@/types/replenishment";

export interface ReplenishmentViewProps {
  canPropose: boolean;
  canApproveAndDraft: boolean;
  isBranchScoped: boolean;
}

export function ReplenishmentView({
  canPropose,
  canApproveAndDraft,
  isBranchScoped,
}: ReplenishmentViewProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const activeTab: ReplenishmentTabId = parseReplenishmentTab(
    searchParams.get("tab"),
  );
  const urlPlanId = searchParams.get("plan_id")?.trim() || null;
  const urlLocationId = searchParams.get("location_id")?.trim() || "";

  const [workspace, setWorkspace] =
    useState<ReplenishmentWorkspaceResponse | null>(null);
  const [wsStatus, setWsStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [wsError, setWsError] = useState<string>("");
  const [showRules, setShowRules] = useState<boolean>(false);

  // Policy simulator state
  const [scopeMode, setScopeMode] = useState<ReplenishmentScopeMode>("LOCATION");
  const [targetLocationId, setTargetLocationId] =
    useState<string>(urlLocationId);
  const [categoryFilter, setCategoryFilter] = useState<string>("");
  const [horizonDays, setHorizonDays] = useState<ReplenishmentHorizonDays>(7);
  const [serviceLevel, setServiceLevel] = useState<ServiceLevelCode>("SL_90");
  const [budgetCapInput, setBudgetCapInput] = useState<string>("");
  const [includeOpenDrafts, setIncludeOpenDrafts] = useState<boolean>(true);
  const [allowTransferFirst, setAllowTransferFirst] = useState<boolean>(true);

  const [previewData, setPreviewData] =
    useState<ReplenishmentComputationResult | null>(null);
  const [previewPage, setPreviewPage] = useState<number>(1);
  const [previewStatus, setPreviewStatus] = useState<
    "loading" | "ready" | "error"
  >("loading");
  const [previewError, setPreviewError] = useState<string>("");

  // Save plan form
  const [newPlanTitle, setNewPlanTitle] = useState<string>("");
  const [newPlanNotes, setNewPlanNotes] = useState<string>("");
  const [creatingPlan, setCreatingPlan] = useState<boolean>(false);
  const [createFeedback, setCreateFeedback] = useState<{
    kind: "success" | "error";
    text: string;
  } | null>(null);

  // Plans list & detail drawer state
  const [planStatusFilter, setPlanStatusFilter] = useState<string>("");
  const [plansList, setPlansList] =
    useState<ReplenishmentPlansListResponse | null>(null);
  const [plansLoading, setPlansLoading] = useState<boolean>(true);
  const [plansError, setPlansError] = useState<string>("");

  const [openPlanId, setOpenPlanId] = useState<string | null>(urlPlanId);
  const [planDetail, setPlanDetail] =
    useState<ReplenishmentPlanDetailResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState<boolean>(false);
  const [detailError, setDetailError] = useState<string>("");

  const previewAbortRef = useRef<AbortController | null>(null);
  const detailAbortRef = useRef<AbortController | null>(null);

  const loadWorkspaceAndPlans = useCallback(async () => {
    setWsError("");
    setPlansError("");
    setPlansLoading(true);
    try {
      const [wsRes, plRes] = await Promise.all([
        fetchReplenishmentWorkspace(),
        fetchReplenishmentPlans({
          status: planStatusFilter || undefined,
          locationId: targetLocationId || undefined,
          page: 1,
          pageSize: 30,
        }),
      ]);
      setWorkspace(wsRes);
      setWsStatus("ready");
      setPlansList(plRes);
    } catch (err) {
      const msg = classifyReplenishmentError(
        err,
        "Không thể tải không gian kế hoạch bổ sung hàng lúc này.",
      );
      setWsError(msg);
      setPlansError(msg);
      setWsStatus("error");
    } finally {
      setPlansLoading(false);
    }
  }, [planStatusFilter, targetLocationId]);

  const runPreviewCalculation = useCallback(async () => {
    const parsedBudget = parseNonNegativeIntInput(budgetCapInput);
    if (!parsedBudget.ok) {
      setPreviewError(
        parsedBudget.errorVi ?? "Trần ngân sách phải là số nguyên đồng (VND).",
      );
      setPreviewStatus("error");
      return;
    }

    let effLoc = targetLocationId;
    if (
      scopeMode === "CHAIN_SKU" &&
      !effLoc &&
      workspace &&
      workspace.locations.length > 0
    ) {
      effLoc = workspace.locations[0].location_id;
      setTargetLocationId(effLoc);
    }
    if (scopeMode === "CHAIN_SKU" && !effLoc) {
      setPreviewError(
        "Chế độ bổ sung cấp chuỗi yêu cầu chọn kho hoặc cửa hàng nhận hàng đích.",
      );
      setPreviewStatus("error");
      return;
    }

    previewAbortRef.current?.abort();
    const controller = new AbortController();
    previewAbortRef.current = controller;
    setPreviewStatus("loading");
    setPreviewError("");

    try {
      const res = await previewReplenishmentEvaluation(
        {
          scope_mode: scopeMode,
          target_location_id: effLoc || null,
          category: categoryFilter || null,
          review_horizon_days: horizonDays,
          target_service_level: serviceLevel,
          budget_cap_vnd: parsedBudget.value,
          include_open_drafts_in_position: includeOpenDrafts,
          allow_internal_transfer_before_buy: allowTransferFirst,
        },
        controller.signal,
      );
      if (controller.signal.aborted) return;
      setPreviewData(res);
      setPreviewStatus("ready");
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setPreviewError(
        classifyReplenishmentError(
          err,
          "Không thể tính toán đề xuất bổ sung hàng lúc này.",
        ),
      );
      setPreviewStatus("error");
    }
  }, [
    allowTransferFirst,
    budgetCapInput,
    categoryFilter,
    horizonDays,
    includeOpenDrafts,
    scopeMode,
    serviceLevel,
    targetLocationId,
    workspace,
  ]);

  const loadPlanDetail = useCallback(async (planId: string | null) => {
    detailAbortRef.current?.abort();
    if (!planId) {
      setPlanDetail(null);
      setDetailError("");
      setDetailLoading(false);
      return;
    }
    const controller = new AbortController();
    detailAbortRef.current = controller;
    setDetailLoading(true);
    setDetailError("");
    try {
      const detail = await fetchReplenishmentPlanDetail(
        planId,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      setPlanDetail(detail);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        return;
      }
      setPlanDetail(null);
      setDetailError(
        classifyReplenishmentError(
          err,
          "Không thể tải chi tiết kế hoạch bổ sung hàng.",
        ),
      );
    } finally {
      if (!controller.signal.aborted) {
        setDetailLoading(false);
      }
    }
  }, [setDetailError, setDetailLoading, setPlanDetail]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void loadWorkspaceAndPlans();
    }, 0);
    return () => window.clearTimeout(t);
  }, [loadWorkspaceAndPlans]);

  useEffect(() => {
    const t = window.setTimeout(() => {
      void runPreviewCalculation();
    }, 0);
    return () => {
      window.clearTimeout(t);
      previewAbortRef.current?.abort();
    };
  }, [runPreviewCalculation]);

  const effectiveOpenPlanId = urlPlanId ?? openPlanId;

  useEffect(() => {
    const t = window.setTimeout(() => {
      void loadPlanDetail(effectiveOpenPlanId);
    }, 0);
    return () => {
      window.clearTimeout(t);
      detailAbortRef.current?.abort();
    };
  }, [effectiveOpenPlanId, loadPlanDetail]);

  const switchTab = (nextTab: ReplenishmentTabId) => {
    router.replace(
      buildReplenishmentUrl({
        tab: nextTab,
        planId: effectiveOpenPlanId,
        locationId: targetLocationId || null,
      }),
      { scroll: false },
    );
  };

  const handleOpenPlanDrawer = (planId: string | null) => {
    setOpenPlanId(planId);
    router.replace(
      buildReplenishmentUrl({
        tab: planId ? "plans" : activeTab,
        planId,
        locationId: targetLocationId || null,
      }),
      { scroll: false },
    );
  };

  const handleCreatePlan = async (submitImmediately: boolean) => {
    const titleClean =
      newPlanTitle.trim() ||
      `Kế hoạch bổ sung hàng kỳ ${horizonDays} ngày (${mapServiceLevelShortVi(serviceLevel)})`;
    const parsedBudget = parseNonNegativeIntInput(budgetCapInput);
    if (!parsedBudget.ok) {
      setCreateFeedback({
        kind: "error",
        text:
          parsedBudget.errorVi ??
          "Trần ngân sách phải là số nguyên đồng (VND).",
      });
      return;
    }

    setCreatingPlan(true);
    setCreateFeedback(null);
    try {
      const created = await createReplenishmentPlan({
        title: titleClean,
        notes: newPlanNotes.trim() || null,
        scope_mode: scopeMode,
        target_location_id: targetLocationId || null,
        category: categoryFilter || null,
        review_horizon_days: horizonDays,
        target_service_level: serviceLevel,
        budget_cap_vnd: parsedBudget.value,
        include_open_drafts_in_position: includeOpenDrafts,
        allow_internal_transfer_before_buy: allowTransferFirst,
        submit_immediately: submitImmediately,
        idempotency_key: makeReplenishmentIdempotencyKey("rpln-create"),
      });
      setNewPlanTitle("");
      setNewPlanNotes("");
      setCreateFeedback({
        kind: "success",
        text: `Đã tạo kế hoạch ${created.plan_code} (v${created.current_version}).`,
      });
      await loadWorkspaceAndPlans();
      setPlanDetail(created);
      handleOpenPlanDrawer(created.plan_id);
    } catch (err) {
      setCreateFeedback({
        kind: "error",
        text: classifyReplenishmentError(err),
      });
    } finally {
      setCreatingPlan(false);
    }
  };

  return (
    <div className="@container min-w-0 space-y-4" data-testid="replenishment-page-root">
      {/* Unified Workflow Tab & Primary Action Toolbar */}
      <div className="space-y-2">
        <div className="flex flex-col gap-2.5 rounded-xl border border-border bg-surface px-3 py-2 shadow-xs lg:flex-row lg:items-center lg:justify-between">
          <div
            role="tablist"
            aria-label="Phân hệ lập kế hoạch bổ sung hàng"
            className="-mx-1 flex shrink-0 items-center gap-1.5 overflow-x-auto px-1 pb-0.5 lg:pb-0"
          >
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "simulator"}
              data-testid="replenishment-tab-simulator"
              onClick={() => switchTab("simulator")}
              className={cn(
                "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "simulator"
                  ? "bg-primary text-white shadow-xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Tính toán &amp; Lập kế hoạch</span>
            </button>

            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "plans"}
              data-testid="replenishment-tab-plans"
              onClick={() => switchTab("plans")}
              className={cn(
                "inline-flex h-9 shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                activeTab === "plans"
                  ? "bg-primary text-white shadow-xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <ClipboardList className="h-3.5 w-3.5" aria-hidden="true" />
              <span>
                Danh sách kế hoạch &amp; Phê duyệt
                {plansList ? ` (${formatNumberVi(plansList.total)})` : ""}
              </span>
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Badge variant="teal" className="whitespace-nowrap">
              Không tự động đặt hàng
            </Badge>
            <button
              type="button"
              aria-expanded={showRules}
              aria-controls="replenishment-governance-rules"
              onClick={() => setShowRules((prev) => !prev)}
              className="inline-flex h-8 items-center gap-1 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium whitespace-nowrap text-text-secondary transition-colors hover:bg-neutral hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <ShieldCheck className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span>Quy tắc nghiệp vụ</span>
              <ChevronDown
                className={cn(
                  "h-3.5 w-3.5 transition-transform",
                  showRules ? "rotate-180" : "",
                )}
                aria-hidden="true"
              />
            </button>
            <Link
              href="/purchasing"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium whitespace-nowrap text-on-surface hover:bg-neutral"
            >
              <ShoppingCart className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
              <span>Mua hàng</span>
            </Link>
            <Link
              href="/inventory?tab=transfers"
              className="inline-flex h-8 items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium whitespace-nowrap text-on-surface hover:bg-neutral"
            >
              <Warehouse className="h-3.5 w-3.5 text-secondary" aria-hidden="true" />
              <span>Sổ kho</span>
            </Link>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => {
                void loadWorkspaceAndPlans();
                void runPreviewCalculation();
              }}
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Làm mới</span>
            </Button>
          </div>
        </div>

        {showRules ? (
          <div
            id="replenishment-governance-rules"
            className="space-y-1 rounded-xl border border-border bg-surface-subtle/80 px-3.5 py-2.5 text-xs leading-relaxed text-text-secondary"
          >
            <p>
              <strong className="text-on-surface">Không tự động đặt hàng:</strong>{" "}
              {workspace
                ? sanitizeBusinessNote(workspace.no_auto_order_disclosure_vi)
                : "Hệ thống tổng hợp vị thế tồn kho không tính trùng, phân bổ điều chuyển nội bộ trước khi mua ngoài theo mức tối thiểu và bội số đóng gói, và chỉ sinh đơn mua / phiếu chuyển kho nháp sau khi quản lý phê duyệt."}
            </p>
            <p>
              <strong className="text-on-surface">Phạm vi dự báo &amp; hệ số an toàn:</strong>{" "}
              {workspace
                ? sanitizeBusinessNote(workspace.same_scope_forecast_disclosure_vi)
                : "Chỉ sử dụng dự báo sản lượng cùng phạm vi; tự động từ chối gợi ý số lượng khi thiếu ánh xạ kênh hoặc điều khoản nhà cung cấp."}{" "}
              Mức phục vụ 80% / 90% / 95% tương ứng hệ số đệm an toàn z = 0,84 / 1,28 / 1,64.
            </p>
          </div>
        ) : null}
      </div>

      {wsStatus === "error" && wsError ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-danger-border bg-danger-bg/60 px-3.5 py-2.5 text-xs text-danger-text"
        >
          <span>{wsError}</span>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => void loadWorkspaceAndPlans()}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Thử lại</span>
          </Button>
        </div>
      ) : null}

      {/* Compact 4 KPI Strip */}
      {wsStatus === "loading" ? (
        <div className="grid grid-cols-1 gap-3 @sm:grid-cols-2 @xl:grid-cols-4">
          <Skeleton className="h-20 rounded-xl" />
          <Skeleton className="h-20 rounded-xl" />
          <Skeleton className="h-20 rounded-xl" />
          <Skeleton className="h-20 rounded-xl" />
        </div>
      ) : workspace ? (
        <div className="grid grid-cols-1 gap-3 @sm:grid-cols-2 @xl:grid-cols-4">
          <div className="rounded-xl border border-border bg-surface p-3 shadow-xs">
            <p className="text-xs text-text-secondary">
              Sổ cái tồn &amp; điều khoản cung ứng
            </p>
            <p className="mt-0.5 text-base font-bold text-on-surface tabular-nums whitespace-nowrap">
              {workspace.ledger_active ? "Đã mở sổ" : "Chưa mở sổ"} ·{" "}
              {formatNumberVi(workspace.active_terms_count)} điều khoản
            </p>
            <p className="mt-0.5 text-[11px] text-text-muted tabular-nums">
              {formatNumberVi(workspace.active_suppliers_count)} nhà cung cấp hoạt động
            </p>
          </div>

          <div className="rounded-xl border border-border bg-surface p-3 shadow-xs">
            <p className="text-xs text-text-secondary">
              Kế hoạch nháp / Chờ quản lý duyệt
            </p>
            <p className="mt-0.5 text-base font-bold text-on-surface tabular-nums whitespace-nowrap">
              {formatNumberVi(workspace.draft_plans_count)} nháp ·{" "}
              <span className="text-warning-text">
                {formatNumberVi(workspace.pending_approval_plans_count)} chờ duyệt
              </span>
            </p>
            {workspace.stale_pending_plans_count > 0 ? (
              <p className="mt-0.5 text-[11px] font-medium text-warning-text tabular-nums">
                {formatNumberVi(workspace.stale_pending_plans_count)} kế hoạch cần làm mới
              </p>
            ) : (
              <p className="mt-0.5 text-[11px] text-text-muted">
                Khớp phiên chụp phân tích hiện hành
              </p>
            )}
          </div>

          <div className="rounded-xl border border-border bg-surface p-3 shadow-xs">
            <p className="text-xs text-text-secondary">
              Đã phê duyệt / Sinh chứng từ nháp
            </p>
            <p className="mt-0.5 text-base font-bold text-on-surface tabular-nums whitespace-nowrap">
              {formatNumberVi(workspace.approved_plans_count)} đã duyệt ·{" "}
              <span className="text-primary">
                {formatNumberVi(workspace.drafts_created_plans_count)} sinh nháp
              </span>
            </p>
            <p className="mt-0.5 text-[11px] text-text-muted">
              Chống tạo trùng đơn mua &amp; chuyển kho
            </p>
          </div>

          <div className="rounded-xl border border-border bg-surface p-3 shadow-xs">
            <p className="text-xs text-text-secondary">
              Kết quả mô phỏng hiện hành
            </p>
            <p className="mt-0.5 text-base font-bold text-on-surface tabular-nums whitespace-nowrap">
              {previewData
                ? `${formatNumberVi(previewData.actionable_lines_count)} dòng đề xuất`
                : "Đang tính..."}
            </p>
            <p className="mt-0.5 text-[11px] text-text-muted tabular-nums">
              {previewData
                ? `${formatNumberVi(previewData.abstained_missing_data_lines_count)} dòng thiếu thông tin`
                : "Kiểm tra điều kiện dự báo & cung ứng"}
            </p>
          </div>
        </div>
      ) : null}

      {activeTab === "simulator" ? (
        <div className="space-y-4">
          {/* Compact Policy Controls & Inline Save Bar */}
          <Card>
            <CardContent className="space-y-3 p-3.5">
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 xl:grid-cols-12">
                <div className="min-w-0 xl:col-span-3">
                  <label
                    htmlFor="rep-scope-mode"
                    className="mb-1 block text-xs font-medium text-text-secondary"
                  >
                    Chế độ phạm vi tính toán
                  </label>
                  <select
                    id="rep-scope-mode"
                    data-testid="rep-scope-mode-select"
                    value={scopeMode}
                    onChange={(e) => {
                      const nextMode = e.target.value as ReplenishmentScopeMode;
                      setScopeMode(nextMode);
                      setPreviewPage(1);
                      if (
                        nextMode === "CHAIN_SKU" &&
                        !targetLocationId &&
                        workspace &&
                        workspace.locations.length > 0
                      ) {
                        setTargetLocationId(workspace.locations[0].location_id);
                      } else if (nextMode === "LOCATION") {
                        setTargetLocationId("");
                      }
                    }}
                    className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="LOCATION">
                      {mapScopeModeLabelVi("LOCATION")}
                    </option>
                    {!isBranchScoped ? (
                      <option value="CHAIN_SKU">
                        {mapScopeModeLabelVi("CHAIN_SKU")}
                      </option>
                    ) : null}
                  </select>
                </div>

                <div className="min-w-0 xl:col-span-3">
                  <label
                    htmlFor="rep-location-select"
                    className="mb-1 block text-xs font-medium text-text-secondary"
                  >
                    {scopeMode === "CHAIN_SKU"
                      ? "Kho / cửa hàng nhận đích (*)"
                      : "Đơn vị / cửa hàng lọc"}
                  </label>
                  <select
                    id="rep-location-select"
                    data-testid="rep-location-select"
                    value={targetLocationId}
                    onChange={(e) => setTargetLocationId(e.target.value)}
                    className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    {scopeMode === "LOCATION" ? (
                      <option value="">Tất cả đơn vị được phân quyền</option>
                    ) : null}
                    {(workspace?.locations ?? []).map((loc) => (
                      <option key={loc.location_id} value={loc.location_id}>
                        {loc.location_name} (
                        {loc.location_type === "WAREHOUSE"
                          ? "Kho"
                          : loc.mapping_verified
                            ? "Đã xác minh kênh"
                            : "Chưa ánh xạ kênh"}
                        )
                      </option>
                    ))}
                  </select>
                </div>

                <div className="min-w-0 xl:col-span-3">
                  <label
                    htmlFor="rep-category-select"
                    className="mb-1 block text-xs font-medium text-text-secondary"
                  >
                    Danh mục mặt hàng
                  </label>
                  <select
                    id="rep-category-select"
                    value={categoryFilter}
                    onChange={(e) => setCategoryFilter(e.target.value)}
                    className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="">Tất cả danh mục</option>
                    {(workspace?.categories ?? []).map((cat) => (
                      <option key={cat} value={cat}>
                        {cat}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="min-w-0 xl:col-span-3">
                  <label
                    htmlFor="rep-service-level"
                    className="mb-1 flex items-center justify-between gap-1 text-xs font-medium text-text-secondary"
                  >
                    <span>Mức phục vụ mục tiêu</span>
                    <span className="text-[11px] font-normal text-text-muted tabular-nums">
                      ({getServiceLevelZHintVi(serviceLevel)})
                    </span>
                  </label>
                  <select
                    id="rep-service-level"
                    data-testid="rep-service-level-select"
                    value={serviceLevel}
                    onChange={(e) =>
                      setServiceLevel(e.target.value as ServiceLevelCode)
                    }
                    className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    {(workspace?.service_level_options ?? []).length > 0 ? (
                      workspace?.service_level_options.map((opt) => (
                        <option key={opt.code} value={opt.code}>
                          {mapServiceLevelShortVi(opt.code)}
                        </option>
                      ))
                    ) : (
                      <>
                        <option value="SL_80">
                          {mapServiceLevelShortVi("SL_80")}
                        </option>
                        <option value="SL_90">
                          {mapServiceLevelShortVi("SL_90")}
                        </option>
                        <option value="SL_95">
                          {mapServiceLevelShortVi("SL_95")}
                        </option>
                      </>
                    )}
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-1 items-end gap-2.5 sm:grid-cols-2 xl:grid-cols-12">
                <div className="min-w-0 xl:col-span-2">
                  <label
                    htmlFor="rep-horizon-select"
                    className="mb-1 block text-xs font-medium text-text-secondary"
                  >
                    Kỳ rà soát bổ sung
                  </label>
                  <select
                    id="rep-horizon-select"
                    data-testid="rep-horizon-select"
                    value={horizonDays}
                    onChange={(e) =>
                      setHorizonDays(
                        Number(e.target.value) as ReplenishmentHorizonDays,
                      )
                    }
                    className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value={7}>7 ngày</option>
                    <option value={14}>14 ngày</option>
                    <option value={30}>30 ngày</option>
                  </select>
                </div>

                <div className="min-w-0 xl:col-span-3">
                  <label
                    htmlFor="rep-budget-cap"
                    className="mb-1 block text-xs font-medium text-text-secondary"
                  >
                    Trần ngân sách mua ngoài (VND)
                  </label>
                  <input
                    id="rep-budget-cap"
                    data-testid="rep-budget-cap-input"
                    type="text"
                    inputMode="numeric"
                    value={budgetCapInput}
                    onChange={(e) => setBudgetCapInput(e.target.value)}
                    placeholder="Bỏ trống = không giới hạn (VD: 15000000)"
                    className="h-9 w-full min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>

                <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 py-1.5 text-xs text-on-surface sm:col-span-2 xl:col-span-5">
                  <label className="inline-flex cursor-pointer items-center gap-2">
                    <input
                      type="checkbox"
                      checked={includeOpenDrafts}
                      onChange={(e) => setIncludeOpenDrafts(e.target.checked)}
                      className="h-4 w-4 rounded border-border text-primary"
                    />
                    <span>Cộng đơn nháp đang mở (chống đặt lặp)</span>
                  </label>
                  <label className="inline-flex cursor-pointer items-center gap-2">
                    <input
                      type="checkbox"
                      checked={allowTransferFirst}
                      disabled={scopeMode === "CHAIN_SKU"}
                      onChange={(e) =>
                        setAllowTransferFirst(e.target.checked)
                      }
                      className="h-4 w-4 rounded border-border text-primary"
                    />
                    <span>Ưu tiên chuyển từ kho dư trước khi mua</span>
                  </label>
                </div>

                <div className="flex justify-end sm:col-span-2 xl:col-span-2">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="h-9 w-full whitespace-nowrap xl:w-auto"
                    data-testid="rep-run-preview-btn"
                    onClick={() => void runPreviewCalculation()}
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Tính đề xuất mới</span>
                  </Button>
                </div>
              </div>

              {/* Compact 1-Line Save Plan Bar */}
              {canPropose ? (
                <div className="space-y-2 border-t border-border pt-2.5">
                  <div className="flex flex-col gap-2 lg:flex-row lg:items-center">
                    <span className="shrink-0 text-xs font-semibold text-on-surface">
                      Lưu kế hoạch (v1):
                    </span>
                    <input
                      type="text"
                      data-testid="rep-new-plan-title-input"
                      value={newPlanTitle}
                      onChange={(e) => setNewPlanTitle(e.target.value)}
                      placeholder="Tiêu đề kế hoạch (VD: Bổ sung Quận 1 tuần 4)..."
                      className="h-8 min-w-0 flex-1 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                    />
                    <input
                      type="text"
                      value={newPlanNotes}
                      onChange={(e) => setNewPlanNotes(e.target.value)}
                      placeholder="Ghi chú nội bộ (tùy chọn)..."
                      className="h-8 min-w-0 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface lg:w-52"
                    />
                    <div className="flex shrink-0 flex-wrap items-center gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="h-8 whitespace-nowrap"
                        data-testid="rep-save-draft-plan-btn"
                        disabled={
                          creatingPlan ||
                          previewStatus !== "ready" ||
                          (previewData?.actionable_lines_count ?? 0) === 0
                        }
                        onClick={() => void handleCreatePlan(false)}
                      >
                        <FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Lưu bản nháp</span>
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="primary"
                        className="h-8 whitespace-nowrap"
                        data-testid="rep-save-and-submit-plan-btn"
                        disabled={
                          creatingPlan ||
                          previewStatus !== "ready" ||
                          (previewData?.actionable_lines_count ?? 0) === 0
                        }
                        onClick={() => void handleCreatePlan(true)}
                      >
                        <CheckCircle2
                          className="h-3.5 w-3.5"
                          aria-hidden="true"
                        />
                        <span>Lưu &amp; gửi duyệt</span>
                      </Button>
                    </div>
                  </div>
                  {createFeedback ? (
                    <div
                      role={createFeedback.kind === "error" ? "alert" : "status"}
                      className={
                        createFeedback.kind === "error"
                          ? "rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs font-medium text-danger-text"
                          : "rounded-lg border border-success-border bg-success-bg px-3 py-2 text-xs font-medium text-success-text"
                      }
                    >
                      {createFeedback.text}
                    </div>
                  ) : null}
                </div>
              ) : null}
            </CardContent>
          </Card>

          {/* Preview Results Card */}
          <Card data-testid="rep-preview-results-card">
            <CardHeader className="pb-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="text-base">
                    Bảng phân tích vị thế tồn kho, điều chuyển nội bộ &amp; đặt mua
                  </CardTitle>
                  <CardDescription>
                    Điểm ưu tiên được tính tất định từ mức thiếu hụt, độ khẩn cấp và rủi ro làm tròn (không phải xác suất thành công).
                  </CardDescription>
                </div>
                {previewData ? (
                  <div className="flex flex-wrap items-center gap-2 text-xs tabular-nums">
                    <Badge variant="teal" className="whitespace-nowrap">
                      Điều chuyển:{" "}
                      {formatNumberVi(
                        previewData.total_recommended_transfer_base_qty,
                      )}{" "}
                      đơn vị
                    </Badge>
                    <Badge variant="warning" className="whitespace-nowrap">
                      Đặt mua:{" "}
                      {formatNumberVi(
                        previewData.total_recommended_buy_base_qty,
                      )}{" "}
                      đơn vị
                    </Badge>
                    <Badge variant="default" className="whitespace-nowrap">
                      Ước tính mua:{" "}
                      {formatCurrency(
                        Number(previewData.estimated_total_buy_cost_vnd),
                        "VND",
                      )}
                    </Badge>
                    {previewData.budget_remaining_vnd !== null ? (
                      <Badge variant="neutral" className="whitespace-nowrap">
                        Ngân sách còn:{" "}
                        {formatCurrency(
                          Number(previewData.budget_remaining_vnd),
                          "VND",
                        )}
                      </Badge>
                    ) : null}
                  </div>
                ) : null}
              </div>
            </CardHeader>

            <CardContent className="space-y-4">
              {previewStatus === "loading" ? (
                <div className="space-y-3" aria-label="Đang tính toán đề xuất bổ sung">
                  <Skeleton className="h-16 w-full rounded-xl" />
                  <Skeleton className="h-16 w-full rounded-xl" />
                  <Skeleton className="h-16 w-full rounded-xl" />
                </div>
              ) : previewStatus === "error" ? (
                <div
                  role="alert"
                  className="rounded-xl border border-danger-border bg-danger-bg/60 p-4 text-xs text-danger-text"
                >
                  <p className="font-medium">{previewError}</p>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    className="mt-2.5"
                    onClick={() => void runPreviewCalculation()}
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Thử lại</span>
                  </Button>
                </div>
              ) : !previewData || previewData.lines.length === 0 ? (
                <div className="rounded-xl border border-dashed border-border bg-neutral px-6 py-10 text-center text-xs text-text-secondary">
                  Chưa có cặp mặt hàng – địa điểm nào khớp với bộ lọc hiện tại.
                </div>
              ) : (
                <>
                  {/* Integrity Guards Strip */}
                  <div className="flex flex-wrap items-center gap-x-4 gap-y-1.5 rounded-xl border border-border bg-neutral/60 px-3.5 py-2.5 text-[11px] text-text-secondary">
                    <span className="inline-flex items-center gap-1 font-semibold text-on-surface">
                      <ShieldCheck className="h-3.5 w-3.5 text-secondary" />
                      <span>Kiểm chứng chống tính trùng:</span>
                    </span>
                    <span>
                      Đơn mua đã duyệt đối soát:{" "}
                      <strong>
                        {previewData.double_count_guards.open_po_balance_reconciled
                          ? "Khớp 100%"
                          : "Đã đối chiếu trực tiếp"}
                      </strong>
                    </span>
                    <span>· Hàng đang vận chuyển tách khỏi tồn tại quầy</span>
                    <span>· Tồn dư kho nguồn không cấp trùng giữa các cửa hàng</span>
                  </div>

                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[860px] border-collapse text-left text-xs">
                      <thead>
                        <tr className="border-b border-border text-[11px] font-semibold text-text-secondary">
                          <th className="py-2 pr-3">Mặt hàng &amp; Điểm nhận</th>
                          <th className="px-2 py-2 text-right">
                            Vị thế tồn kho
                          </th>
                          <th className="px-2 py-2 text-right">
                            Dự báo &amp; Mục tiêu
                          </th>
                          <th className="px-2 py-2 text-right">
                            Gợi ý điều chuyển
                          </th>
                          <th className="px-2 py-2 text-right">
                            Gợi ý đặt mua &amp; Làm tròn
                          </th>
                          <th className="px-2 py-2 text-right">
                            Chi phí ước tính
                          </th>
                          <th className="py-2 pl-2">
                            Phân loại &amp; Rủi ro
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {previewData.lines
                          .slice((previewPage - 1) * 25, previewPage * 25)
                          .map((ln) => {
                          const isAbstain =
                            ln.eligibility_status === "ABSTAINED_MISSING_INPUTS";
                          const eligMeta = getEligibilityMeta(
                            ln.eligibility_status,
                          );
                          const prioMeta = getPriorityMeta(ln.priority_tier);
                          const riskMeta = getRiskLevelMeta(ln.risk_level);

                          return (
                            <tr
                              key={`${ln.destination_location_id}-${ln.external_product_id}`}
                              data-testid={`preview-line-${ln.destination_location_code}-${ln.external_product_id}`}
                              className="align-top"
                            >
                              <td className="py-3 pr-3">
                                <p className="font-semibold text-on-surface">
                                  {ln.product_name}{" "}
                                  <span className="font-mono text-[11px] text-text-muted">
                                    ({ln.external_product_id})
                                  </span>
                                </p>
                                <p className="text-[11px] text-text-secondary">
                                  {ln.destination_location_name} · {ln.category}
                                  {ln.supplier_name
                                    ? ` · Nhà cung cấp: ${ln.supplier_name}`
                                    : ""}
                                </p>
                                <p className="mt-1 text-[11px] leading-relaxed text-text-secondary">
                                  {sanitizeBusinessNote(ln.explanation_vi)}
                                </p>
                                {ln.blocking_reasons.length > 0 ? (
                                  <div className="mt-1 flex flex-wrap gap-1">
                                    {ln.blocking_reasons.map((br) => (
                                      <Badge
                                        key={br}
                                        variant="neutral"
                                        className="whitespace-nowrap"
                                      >
                                        {getBlockingReasonLabelVi(br)}
                                      </Badge>
                                    ))}
                                  </div>
                                ) : null}
                              </td>

                              <td className="px-2 py-3 text-right tabular-nums">
                                <p className="font-semibold text-on-surface">
                                  {formatNumberVi(ln.inventory_position_qty)}{" "}
                                  {ln.base_unit}
                                </p>
                                <p className="text-[11px] text-text-muted">
                                  Quầy {ln.sellable_qty} · Chuyển{" "}
                                  {ln.inbound_in_transit_qty} · Chờ đơn{" "}
                                  {ln.confirmed_open_po_inbound_qty}
                                </p>
                                {ln.open_draft_po_inbound_qty +
                                  ln.open_draft_transfer_inbound_qty >
                                0 ? (
                                  <p className="text-[11px] text-primary">
                                    Nháp mở:{" "}
                                    {ln.open_draft_po_inbound_qty +
                                      ln.open_draft_transfer_inbound_qty}
                                  </p>
                                ) : null}
                              </td>

                              <td className="px-2 py-3 text-right tabular-nums">
                                {ln.forecast_window_units !== null ? (
                                  <>
                                    <p className="font-semibold text-on-surface">
                                      Mục tiêu:{" "}
                                      {ln.target_stock_level_units !== null
                                        ? `${formatNumberVi(ln.target_stock_level_units)} ${ln.base_unit}`
                                        : "Chưa đủ thông tin"}
                                    </p>
                                    <p className="text-[11px] text-text-muted">
                                      Dự báo {ln.forecast_horizon_days} ngày:{" "}
                                      {ln.forecast_window_units.toFixed(1)}{" "}
                                      {ln.base_unit}
                                      {ln.protection_window_days
                                        ? ` · Bảo vệ ${ln.protection_window_days} ngày`
                                        : ""}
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
                                    Từ {ln.donor_location_name}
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
                                    <p className="font-semibold text-on-surface">
                                      {formatNumberVi(
                                        ln.effective_buy_purchase_qty ?? 0,
                                      )}{" "}
                                      {ln.purchase_unit || ln.base_unit} (
                                      {formatNumberVi(
                                        ln.effective_buy_base_qty ?? 0,
                                      )}{" "}
                                      {ln.base_unit})
                                    </p>
                                    {ln.rounding_uplift_base_qty !== null &&
                                    ln.rounding_uplift_base_qty > 0 ? (
                                      <p className="text-[11px] text-warning-text">
                                        Làm tròn cộng thêm:{" "}
                                        +{formatNumberVi(
                                          ln.rounding_uplift_base_qty,
                                        )}{" "}
                                        {ln.base_unit}
                                      </p>
                                    ) : null}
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
                                <div className="flex flex-wrap gap-1">
                                  <Badge
                                    variant={eligMeta.variant}
                                    className="whitespace-nowrap"
                                  >
                                    {eligMeta.label}
                                  </Badge>
                                  <Badge
                                    variant={prioMeta.variant}
                                    className="whitespace-nowrap"
                                  >
                                    {prioMeta.label} ({ln.priority_score.toFixed(0)})
                                  </Badge>
                                  <Badge
                                    variant={riskMeta.variant}
                                    className="whitespace-nowrap"
                                  >
                                    {riskMeta.label}
                                  </Badge>
                                </div>
                                {ln.risk_flags.length > 0 ? (
                                  <div className="mt-1 flex flex-wrap gap-1">
                                    {ln.risk_flags.map((rf) => (
                                      <span
                                        key={rf}
                                        className="text-[11px] text-warning-text"
                                      >
                                        • {getRiskFlagLabelVi(rf)}
                                      </span>
                                    ))}
                                  </div>
                                ) : null}
                              </td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                  {previewData.lines.length > 25 ? (
                    <div
                      className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-3 text-xs text-text-secondary"
                      data-testid="rep-preview-pagination"
                    >
                      <span className="tabular-nums">
                        Hiển thị{" "}
                        {formatNumberVi((previewPage - 1) * 25 + 1)}–
                        {formatNumberVi(
                          Math.min(previewPage * 25, previewData.lines.length),
                        )}{" "}
                        trên tổng số {formatNumberVi(previewData.lines.length)} dòng
                      </span>
                      <div className="flex items-center gap-2">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={previewPage <= 1}
                          onClick={() =>
                            setPreviewPage((p) => Math.max(1, p - 1))
                          }
                        >
                          Trang trước
                        </Button>
                        <span className="font-medium text-on-surface tabular-nums">
                          Trang {previewPage} /{" "}
                          {Math.ceil(previewData.lines.length / 25)}
                        </span>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={
                            previewPage >=
                            Math.ceil(previewData.lines.length / 25)
                          }
                          onClick={() =>
                            setPreviewPage((p) =>
                              Math.min(
                                Math.ceil(previewData.lines.length / 25),
                                p + 1,
                              ),
                            )
                          }
                        >
                          Trang sau
                        </Button>
                      </div>
                    </div>
                  ) : null}
                </>
              )}
            </CardContent>
          </Card>
        </div>
      ) : (
        /* Saved Plans & Approval Queue Tab */
        <Card data-testid="replenishment-plans-list-card">
          <CardHeader className="pb-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <CardTitle className="text-base">
                  Danh sách kế hoạch bổ sung &amp; phân bổ hàng đã lưu
                </CardTitle>
                <CardDescription>
                  Nhấn vào một kế hoạch để xem chi tiết từng mặt hàng, điều chỉnh số lượng phiên bản v2+, phê duyệt và sinh chứng từ nháp.
                </CardDescription>
              </div>
              <div className="flex items-center gap-2">
                <select
                  value={planStatusFilter}
                  onChange={(e) => setPlanStatusFilter(e.target.value)}
                  aria-label="Lọc trạng thái kế hoạch"
                  className="h-9 rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface"
                >
                  <option value="">Tất cả trạng thái</option>
                  <option value="DRAFT">Bản nháp</option>
                  <option value="PENDING_APPROVAL">Chờ quản lý duyệt</option>
                  <option value="APPROVED">Đã phê duyệt</option>
                  <option value="REJECTED">Đã từ chối</option>
                </select>
              </div>
            </div>
          </CardHeader>

          <CardContent>
            {plansLoading ? (
              <div className="space-y-2.5" aria-label="Đang tải danh sách kế hoạch">
                <Skeleton className="h-16 w-full rounded-xl" />
                <Skeleton className="h-16 w-full rounded-xl" />
              </div>
            ) : plansError ? (
              <div
                role="alert"
                className="rounded-xl border border-danger-border bg-danger-bg/60 p-4 text-xs text-danger-text"
              >
                <p>{plansError}</p>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  className="mt-2"
                  onClick={() => void loadWorkspaceAndPlans()}
                >
                  <span>Thử lại</span>
                </Button>
              </div>
            ) : !plansList || plansList.items.length === 0 ? (
              <div className="rounded-xl border border-dashed border-border bg-neutral px-6 py-10 text-center text-xs text-text-secondary">
                Chưa có kế hoạch bổ sung hàng nào được lưu trong phạm vi lọc hiện tại.
              </div>
            ) : (
              <div className="space-y-2.5">
                {plansList.items.map((item) => {
                  const stMeta = getPlanStatusMeta(item.status);
                  const exMeta = getExecutionStatusMeta(item.execution_status);
                  return (
                    <div
                      key={item.plan_id}
                      data-testid={`plan-row-${item.plan_code}`}
                      className="flex flex-col justify-between gap-3 rounded-xl border border-border bg-surface p-4 transition-colors hover:bg-neutral/60 @md:flex-row @md:items-center"
                    >
                      <div className="min-w-0 space-y-1">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-mono text-xs font-semibold text-primary">
                            {item.plan_code}
                          </span>
                          <Badge variant={stMeta.variant} className="whitespace-nowrap">
                            {stMeta.label}
                          </Badge>
                          <Badge variant={exMeta.variant} className="whitespace-nowrap">
                            {exMeta.label}
                          </Badge>
                          <Badge variant="neutral" className="whitespace-nowrap">
                            v{item.current_version}
                          </Badge>
                          {item.is_snapshot_stale ? (
                            <Badge variant="warning" className="whitespace-nowrap">
                              <AlertTriangle
                                className="mr-1 h-3 w-3"
                                aria-hidden="true"
                              />
                              Cần làm mới dữ liệu
                            </Badge>
                          ) : null}
                        </div>
                        <p className="text-sm font-semibold text-on-surface">
                          {item.title}
                        </p>
                        <p className="text-xs text-text-secondary">
                          {mapScopeModeLabelVi(item.scope_mode)} ·{" "}
                          {item.target_location_name ?? "Toàn bộ đơn vị"} · Kỳ{" "}
                          {item.review_horizon_days} ngày · Lập lúc{" "}
                          {formatDateTimeVi(item.created_at)}
                        </p>
                      </div>

                      <div className="flex flex-wrap items-center gap-3 tabular-nums">
                        <div className="text-right text-xs">
                          <p className="font-semibold text-on-surface">
                            Chuyển {formatNumberVi(item.recommended_transfer_base_qty)} ·
                            Mua {formatNumberVi(item.recommended_buy_base_qty)} đơn vị
                          </p>
                          <p className="text-[11px] text-text-secondary whitespace-nowrap">
                            Chi phí ước tính:{" "}
                            {formatCurrency(
                              Number(item.estimated_total_buy_cost_vnd),
                              "VND",
                            )}
                          </p>
                        </div>

                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          data-testid={`open-plan-detail-${item.plan_code}`}
                          onClick={() => handleOpenPlanDrawer(item.plan_id)}
                        >
                          <span>Mở chi tiết &amp; Duyệt</span>
                          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                        </Button>
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>
      )}

      <ReplenishmentPlanDrawer
        open={Boolean(effectiveOpenPlanId)}
        loading={detailLoading}
        errorMessage={detailError}
        plan={planDetail}
        canPropose={canPropose}
        canApproveAndDraft={canApproveAndDraft}
        onClose={() => handleOpenPlanDrawer(null)}
        onPlanUpdated={(updated) => {
          setPlanDetail(updated);
          void loadWorkspaceAndPlans();
        }}
        onRetryLoad={() => void loadPlanDetail(effectiveOpenPlanId)}
      />
    </div>
  );
}
