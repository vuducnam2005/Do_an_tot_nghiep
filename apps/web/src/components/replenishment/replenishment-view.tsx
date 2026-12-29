"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { MoreHorizontal, RefreshCw } from "lucide-react";
import {
  buildReplenishmentUrl,
  classifyReplenishmentError,
  makeReplenishmentIdempotencyKey,
  mapServiceLevelShortVi,
  parseNonNegativeIntInput,
  parseReplenishmentTab,
  type ReplenishmentTabId,
} from "@/components/replenishment/replenishment-helpers";
import { ReplenishmentLines } from "@/components/replenishment/replenishment-lines";
import { ReplenishmentPlanDrawer } from "@/components/replenishment/replenishment-plan-drawer";
import { ReplenishmentPlansList } from "@/components/replenishment/replenishment-plans-list";
import { ReplenishmentSaveDrawer } from "@/components/replenishment/replenishment-save-drawer";
import {
  DEFAULT_FILTERS,
  ReplenishmentToolbar,
  type ReplenishmentFilters,
} from "@/components/replenishment/replenishment-toolbar";
import { Button } from "@/components/ui/button";
import { KpiTile } from "@/components/ui/kpi-tile";
import { PageTabs } from "@/components/ui/page-tabs";
import { Popover } from "@/components/ui/popover";
import { Skeleton } from "@/components/ui/skeleton";
import {
  createReplenishmentPlan,
  fetchReplenishmentPlanDetail,
  fetchReplenishmentPlans,
  fetchReplenishmentWorkspace,
  previewReplenishmentEvaluation,
} from "@/lib/api/client";
import { formatCompactVnd, formatNumberVi } from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { cn } from "@/lib/utils";
import type {
  ReplenishmentComputationResult,
  ReplenishmentPlanDetailResponse,
  ReplenishmentPlansListResponse,
  ReplenishmentWorkspaceResponse,
} from "@/types/replenishment";

const LINKS = [
  { href: "/decisions", label: "Hỗ trợ quyết định" },
  { href: "/purchasing", label: "Mua hàng" },
  { href: "/inventory?tab=transfers", label: "Phiếu điều chuyển" },
] as const;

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
  const [filters, setFilters] = useState<ReplenishmentFilters>({
    ...DEFAULT_FILTERS,
    locationId: urlLocationId,
  });
  const {
    scopeMode,
    locationId: targetLocationId,
    category: categoryFilter,
    horizonDays,
    serviceLevel,
    budgetCap: budgetCapInput,
    includeOpenDrafts,
    transferFirst: allowTransferFirst,
  } = filters;
  const changeFilters = (patch: Partial<ReplenishmentFilters>) =>
    setFilters((current) => ({ ...current, ...patch }));

  const [previewData, setPreviewData] =
    useState<ReplenishmentComputationResult | null>(null);
  const [previewStatus, setPreviewStatus] = useState<
    "loading" | "ready" | "error"
  >("loading");
  const [previewError, setPreviewError] = useState<string>("");

  const [saveOpen, setSaveOpen] = useState<boolean>(false);
  const [creatingPlan, setCreatingPlan] = useState<boolean>(false);
  const [createError, setCreateError] = useState<string | null>(null);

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

  const loadWorkspaceAndPlans = useCallback(
    async (options?: { silent?: boolean }) => {
      const silent = Boolean(options?.silent);
      if (!silent) {
        setWsError("");
        setPlansError("");
        setPlansLoading(true);
      }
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
        if (silent) return;
        const msg = classifyReplenishmentError(
          err,
          "Không thể tải không gian kế hoạch bổ sung hàng lúc này.",
        );
        setWsError(msg);
        setPlansError(msg);
        setWsStatus("error");
      } finally {
        if (!silent) {
          setPlansLoading(false);
        }
      }
    },
    [planStatusFilter, targetLocationId],
  );

  const runPreviewCalculation = useCallback(
    async (options?: { silent?: boolean }) => {
      const silent = Boolean(options?.silent);
      const parsedBudget = parseNonNegativeIntInput(budgetCapInput);
      if (!parsedBudget.ok) {
        if (!silent) {
          setPreviewError(
            parsedBudget.errorVi ?? "Trần ngân sách phải là số nguyên đồng (VND).",
          );
          setPreviewStatus("error");
        }
        return;
      }

      if (scopeMode === "CHAIN_SKU" && !targetLocationId) {
        if (!silent) {
          setPreviewError("Hãy chọn nơi nhận hàng.");
          setPreviewStatus("error");
        }
        return;
      }

      previewAbortRef.current?.abort();
      const controller = new AbortController();
      previewAbortRef.current = controller;
      if (!silent) {
        setPreviewStatus("loading");
        setPreviewError("");
      }

      try {
        const res = await previewReplenishmentEvaluation(
          {
            scope_mode: scopeMode,
            target_location_id: targetLocationId || null,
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
        if (!silent) {
          setPreviewError(
            classifyReplenishmentError(
              err,
              "Không thể tính toán đề xuất bổ sung hàng lúc này.",
            ),
          );
          setPreviewStatus("error");
        }
      }
    },
    [
      allowTransferFirst,
      budgetCapInput,
      categoryFilter,
      horizonDays,
      includeOpenDrafts,
      scopeMode,
      serviceLevel,
      targetLocationId,
    ],
  );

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

  useRealtimeDomains(
    [
      "decisions_alerts",
      "inventory",
      "sales",
      "commerce_orders",
      "purchasing_finance",
      "products_pricing",
    ],
    () => {
      void loadWorkspaceAndPlans({ silent: true });
      void runPreviewCalculation({ silent: true });
      if (openPlanId) {
        void fetchReplenishmentPlanDetail(openPlanId)
          .then((d) => setPlanDetail(d))
          .catch(() => {});
      }
    },
    { debounceMs: 350 },
  );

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

  const handleCreatePlan = async (input: { title: string; notes: string; submit: boolean }) => {
    const parsedBudget = parseNonNegativeIntInput(budgetCapInput);
    if (!parsedBudget.ok) {
      setCreateError(parsedBudget.errorVi ?? "Tiền mua tối đa phải là số nguyên đồng.");
      return;
    }
    setCreatingPlan(true);
    setCreateError(null);
    try {
      const created = await createReplenishmentPlan({
        title:
          input.title.trim() ||
          `Kế hoạch bù hàng ${horizonDays} ngày (${mapServiceLevelShortVi(serviceLevel)})`,
        notes: input.notes.trim() || null,
        scope_mode: scopeMode,
        target_location_id: targetLocationId || null,
        category: categoryFilter || null,
        review_horizon_days: horizonDays,
        target_service_level: serviceLevel,
        budget_cap_vnd: parsedBudget.value,
        include_open_drafts_in_position: includeOpenDrafts,
        allow_internal_transfer_before_buy: allowTransferFirst,
        submit_immediately: input.submit,
        idempotency_key: makeReplenishmentIdempotencyKey("rpln-create"),
      });
      setSaveOpen(false);
      await loadWorkspaceAndPlans();
      setPlanDetail(created);
      handleOpenPlanDrawer(created.plan_id);
    } catch (err) {
      setCreateError(classifyReplenishmentError(err));
    } finally {
      setCreatingPlan(false);
    }
  };

  const reloadAll = () => {
    void loadWorkspaceAndPlans();
    void runPreviewCalculation();
  };
  const ready = previewStatus === "ready" ? previewData : null;
  const show = (value: number | undefined) => (value === undefined ? "—" : formatNumberVi(value));
  const waiting = workspace?.pending_approval_plans_count ?? 0;

  return (
    <div className="min-w-0 space-y-4" data-testid="replenishment-page-root">
      <PageTabs
        label="Nhập và điều chuyển"
        tabs={[
          { id: "simulator", label: "Đề xuất bù hàng", testId: "replenishment-tab-simulator" },
          {
            id: "plans",
            label: `Kế hoạch đã lưu${plansList ? ` (${formatNumberVi(plansList.total)})` : ""}`,
            testId: "replenishment-tab-plans",
          },
        ]}
        active={activeTab}
        onSelect={switchTab}
      >
        <Button
          variant="ghost"
          size="icon"
          aria-label="Tính lại"
          data-testid="rep-run-preview-btn"
          disabled={previewStatus === "loading"}
          onClick={reloadAll}
        >
          <RefreshCw
            className={cn("h-4 w-4", previewStatus === "loading" && "motion-safe:animate-spin")}
            aria-hidden="true"
          />
        </Button>
        <Popover
          label="Mở trang liên quan"
          trigger={<MoreHorizontal className="h-4 w-4" aria-hidden="true" />}
          triggerClassName="h-9 w-9 text-on-surface hover:bg-surface-subtle"
          panelClassName="w-60 p-1.5"
        >
          {LINKS.map((link) => (
            <Link
              key={link.href}
              href={link.href}
              className="flex rounded-lg px-2.5 py-2 text-sm text-on-surface hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              {link.label}
            </Link>
          ))}
        </Popover>
        {canPropose && activeTab === "simulator" ? (
          <Button
            size="sm"
            data-testid="rep-open-save"
            disabled={!ready || ready.actionable_lines_count === 0}
            onClick={() => {
              setCreateError(null);
              setSaveOpen(true);
            }}
          >
            Lưu kế hoạch
          </Button>
        ) : null}
      </PageTabs>

      {wsStatus === "error" && wsError ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-danger-border bg-danger-bg px-4 py-3 text-sm text-danger-text"
        >
          {wsError}
          <Button size="sm" variant="outline" onClick={() => void loadWorkspaceAndPlans()}>
            Thử lại
          </Button>
        </div>
      ) : null}

      {activeTab === "simulator" ? (
        <>
          <section
            aria-label="Tổng quan bù hàng"
            className="grid grid-cols-2 gap-3 lg:grid-cols-4"
          >
            <KpiTile
              tone="danger"
              label="Mặt hàng cần bù"
              value={show(ready?.actionable_lines_count)}
              chip={waiting > 0 ? `${formatNumberVi(waiting)} chờ duyệt` : null}
              chipTone="warning"
            />
            <KpiTile
              tone="teal"
              label="Nên điều chuyển"
              value={show(ready?.total_recommended_transfer_base_qty)}
              chip={ready ? `${formatNumberVi(ready.transfer_recommended_lines_count)} mặt hàng` : null}
            />
            <KpiTile
              tone="primary"
              label="Nên đặt mua"
              value={show(ready?.total_recommended_buy_base_qty)}
              chip={
                ready?.estimated_total_buy_cost_vnd
                  ? formatCompactVnd(Number(ready.estimated_total_buy_cost_vnd))
                  : null
              }
            />
            <KpiTile
              tone="neutral"
              label="Thiếu thông tin"
              value={show(ready?.abstained_missing_data_lines_count)}
            />
          </section>
          <ReplenishmentToolbar
            workspace={workspace}
            isBranchScoped={isBranchScoped}
            value={filters}
            onChange={changeFilters}
          />
          {previewStatus === "loading" ? (
            <div className="space-y-3" aria-label="Đang tính đề xuất bù hàng">
              <Skeleton className="h-16 w-full rounded-xl" />
              <Skeleton className="h-16 w-full rounded-xl" />
              <Skeleton className="h-16 w-full rounded-xl" />
            </div>
          ) : previewStatus === "error" ? (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-danger-border bg-danger-bg px-4 py-3 text-sm text-danger-text"
            >
              {previewError}
              <Button size="sm" variant="outline" onClick={() => void runPreviewCalculation()}>
                Thử lại
              </Button>
            </div>
          ) : ready ? (
            <ReplenishmentLines result={ready} />
          ) : null}
        </>
      ) : (
        <ReplenishmentPlansList
          plans={plansList}
          loading={plansLoading}
          error={plansError}
          status={planStatusFilter}
          onStatus={setPlanStatusFilter}
          onRetry={() => void loadWorkspaceAndPlans()}
          onOpen={handleOpenPlanDrawer}
        />
      )}

      <ReplenishmentSaveDrawer
        open={saveOpen}
        lineCount={ready?.actionable_lines_count ?? 0}
        busy={creatingPlan}
        error={createError}
        onClose={() => setSaveOpen(false)}
        onSave={(input) => void handleCreatePlan(input)}
      />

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
