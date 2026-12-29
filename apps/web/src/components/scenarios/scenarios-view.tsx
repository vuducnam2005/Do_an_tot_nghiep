"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useSyncExternalStore,
} from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  Bookmark,
  CheckCircle2,
  ChevronDown,
  GitCompareArrows,
  History,
  Info,
  Layers,
  Lock,
  Pin,
  PinOff,
  Play,
  RefreshCw,
  RotateCcw,
  Save,
  Share2,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Line,
  LineChart,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  buildDashboardWithScenarioHref,
  computeEffectiveVolumePreview,
  DEFAULT_SCENARIO_ASSUMPTIONS,
  formatScenarioSnapshotBadgeVi,
  formatScenarioSnapshotOptionVi,
  formatSignedPercentVi,
  getAssumptionNatureLabel,
  getShareModeLabelVi,
  parseScenarioInitialContextFromSearchParams,
  type ScenarioWorkspaceTab,
} from "@/components/scenarios/scenario-helpers";
import { getSalesChannelLabel } from "@/components/sales/sales-helpers";
import { SimulationOptimizationPanels } from "@/components/scenarios/simulation-optimization-panels";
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
  compareWhatIfScenarios,
  createWhatIfScenario,
  deleteWhatIfScenario,
  explainWhatIfScenario,
  fetchScenariosWorkspace,
  fetchWhatIfScenarioDetail,
  previewWhatIfScenario,
  shareWhatIfScenario,
  updateOverviewScenarioSelection,
  updateWhatIfScenario,
} from "@/lib/api/client";
import {
  formatCompactVnd,
  formatCurrency,
  formatDateTimeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { cn } from "@/lib/utils";
import type { UserRole } from "@/types/auth";
import type {
  ScenarioAssumptionsInput,
  ScenarioBaselineSummary,
  ScenarioComparisonResponse,
  ScenarioComputationResult,
  ScenarioDetailResponse,
  ScenarioExplainResponse,
  ScenarioScopeFilters,
  ScenarioShareMode,
  ScenarioSummaryItem,
  ScenarioWorkspaceResponse,
} from "@/types/scenarios";

function emptySubscribe(): () => void {
  return () => {};
}

export interface ScenariosViewProps {
  canView: boolean;
  canSimulate: boolean;
  canShare: boolean;
  canPropose?: boolean;
  canUseAi: boolean;
  canViewCost: boolean;
}

const SHARE_ROLE_LABELS: Record<UserRole, string> = {
  admin: "Quản trị hệ thống",
  branch_manager: "Quản lý chi nhánh",
  branch_staff: "Nhân viên chi nhánh",
  manager: "Quản lý vận hành chuỗi",
  analyst: "Chuyên viên phân tích",
  viewer: "Người xem báo cáo",
};

function getSensitivityCellTone(deltaPct: number | null): string {
  if (deltaPct === null) return "bg-surface-subtle text-text-muted";
  if (deltaPct >= 15) return "bg-success-bg text-success-text font-semibold";
  if (deltaPct > 0) return "bg-secondary-soft/70 text-secondary font-medium";
  if (deltaPct === 0) return "bg-neutral text-text-secondary";
  if (deltaPct > -15) return "bg-warning-bg text-warning-text font-medium";
  return "bg-danger-bg text-danger-text font-semibold";
}

export function ScenariosView({
  canView,
  canSimulate,
  canShare,
  canPropose = false,
  canUseAi,
  canViewCost,
}: ScenariosViewProps) {
  const searchParams = useSearchParams();
  const initialCtx = useMemo(
    () => parseScenarioInitialContextFromSearchParams(searchParams),
    [searchParams],
  );
  const hasHydrated = useSyncExternalStore(
    emptySubscribe,
    () => true,
    () => false,
  );

  const [activeTab, setActiveTab] = useState<ScenarioWorkspaceTab>(
    initialCtx.tab,
  );
  const [workspace, setWorkspace] = useState<ScenarioWorkspaceResponse | null>(
    null,
  );
  const [wsLoading, setWsLoading] = useState(true);
  const [wsError, setWsError] = useState("");

  // Builder state
  const [filters, setFilters] = useState<ScenarioScopeFilters>(
    initialCtx.filters,
  );
  const [assumptions, setAssumptions] = useState<ScenarioAssumptionsInput>(
    DEFAULT_SCENARIO_ASSUMPTIONS,
  );
  const [showCaseBounds, setShowCaseBounds] = useState(false);
  const [sensitivityAxis, setSensitivityAxis] = useState<"price" | "volume">(
    "price",
  );

  const [previewLoading, setPreviewLoading] = useState(false);
  const [previewError, setPreviewError] = useState("");
  const [previewData, setPreviewData] = useState<{
    baseline: ScenarioBaselineSummary;
    computation: ScenarioComputationResult;
    scopeSummaryVi: string;
    pinnedSnapshotId: string | null;
    isSnapshotStale?: boolean;
    snapshotNoticeVi?: string | null;
  } | null>(null);

  // Active saved scenario editing state
  const [loadedScenario, setLoadedScenario] =
    useState<ScenarioDetailResponse | null>(null);
  const [saveName, setSaveName] = useState("");
  const [saveDescription, setSaveDescription] = useState("");
  const [changeNote, setChangeNote] = useState("");
  const [pinOnSave, setPinOnSave] = useState(false);
  const [rebindSnapshot, setRebindSnapshot] = useState(false);
  const [saveBusy, setSaveBusy] = useState(false);
  const [actionMessage, setActionMessage] = useState("");
  const [actionError, setActionError] = useState("");

  // AI Explanation state (strictly on-demand when clicked)
  const [explainQuestion, setExplainQuestion] = useState("");
  const [explainBusy, setExplainBusy] = useState(false);
  const [explainResult, setExplainResult] =
    useState<ScenarioExplainResponse | null>(null);
  const [explainError, setExplainError] = useState("");

  // Saved / Share modal state
  const [savedSearch, setSavedSearch] = useState("");
  const [shareTarget, setShareTarget] = useState<ScenarioSummaryItem | null>(
    null,
  );
  const [shareMode, setShareMode] = useState<ScenarioShareMode>("PRIVATE");
  const [shareRoles, setShareRoles] = useState<UserRole[]>([]);
  const [shareUserIds, setShareUserIds] = useState<number[]>([]);
  const [shareBusy, setShareBusy] = useState(false);

  // Compare state
  const [compareIds, setCompareIds] = useState<string[]>([]);
  const [compareBusy, setCompareBusy] = useState(false);
  const [compareError, setCompareError] = useState("");
  const [compareData, setCompareData] =
    useState<ScenarioComparisonResponse | null>(null);

  const previewSeqRef = useRef(0);
  const previewAbortRef = useRef<AbortController | null>(null);
  const initializedRef = useRef(false);

  const runPreview = useCallback(
    async (
      nextFilters: ScenarioScopeFilters,
      nextAssumptions: ScenarioAssumptionsInput,
      options?: { silent?: boolean },
    ) => {
      if (!canSimulate) return;
      previewAbortRef.current?.abort();
      const ctrl = new AbortController();
      previewAbortRef.current = ctrl;
      const seq = previewSeqRef.current + 1;
      previewSeqRef.current = seq;

      if (!options?.silent) {
        setPreviewLoading(true);
        setPreviewError("");
      }
      try {
        const res = await previewWhatIfScenario(
          {
            scenario_type: "PRICE_VOLUME_REVENUE",
            filters: nextFilters,
            assumptions: nextAssumptions,
          },
          ctrl.signal,
        );
        if (seq !== previewSeqRef.current) return;
        setPreviewData({
          baseline: res.baseline,
          computation: res.computation,
          scopeSummaryVi: res.scope_summary_vi,
          pinnedSnapshotId: res.pinned_snapshot_id,
        });
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") return;
        if (seq !== previewSeqRef.current) return;
        setPreviewError(
          formatUserFacingError(
            err,
            "Không thể chạy mô phỏng trên phạm vi và tham số này.",
          ),
        );
      } finally {
        if (seq === previewSeqRef.current) {
          setPreviewLoading(false);
        }
      }
    },
    [canSimulate],
  );

  const loadScenarioIntoBuilder = useCallback(
    async (scenarioId: string) => {
      setPreviewLoading(true);
      setPreviewError("");
      setActionError("");
      try {
        const detail = await fetchWhatIfScenarioDetail(scenarioId);
        setLoadedScenario(detail);
        setFilters(detail.active_version.filters);
        setAssumptions(detail.active_version.assumptions);
        setSaveName(detail.scenario.scenario_name);
        setSaveDescription(detail.scenario.description ?? "");
        setRebindSnapshot(false);
        setExplainResult(
          detail.active_version.ai_explanation
            ? {
                scenario_id: detail.scenario.scenario_id,
                persisted_to_version: true,
                explanation: detail.active_version.ai_explanation,
                disclaimer_vi:
                  "Nội dung diễn giải được lưu kèm phiên bản này và chỉ mang tính tham khảo trên giả định đã chọn.",
              }
            : null,
        );
        setExplainError("");
        setPreviewData({
          baseline: detail.active_version.baseline,
          computation: detail.active_version.computation,
          scopeSummaryVi: detail.scenario.scope_summary_vi,
          pinnedSnapshotId: detail.active_version.pinned_snapshot_id,
          isSnapshotStale: detail.scenario.is_snapshot_stale,
          snapshotNoticeVi: detail.snapshot_notice_vi,
        });
      } catch (err) {
        setPreviewError(
          formatUserFacingError(err, "Không thể mở phương án mô phỏng đã lưu."),
        );
      } finally {
        setPreviewLoading(false);
      }
    },
    [],
  );

  const reloadWorkspace = useCallback(
    async (options?: { silent?: boolean }) => {
      if (!options?.silent) {
        setWsLoading(true);
        setWsError("");
      }
      try {
        const ws = await fetchScenariosWorkspace();
        setWorkspace(ws);
        return ws;
      } catch (err) {
        if (!options?.silent) {
          setWsError(
            formatUserFacingError(
              err,
              "Không thể tải không gian mô phỏng phương án.",
            ),
          );
        }
        return null;
      } finally {
        if (!options?.silent) {
          setWsLoading(false);
        }
      }
    },
    [],
  );

  useEffect(() => {
    if (!canView || initializedRef.current) return;
    initializedRef.current = true;
    void (async () => {
      const ws = await reloadWorkspace();
      if (!ws) return;
      if (initialCtx.scenarioId) {
        await loadScenarioIntoBuilder(initialCtx.scenarioId);
      } else if (ws.can_simulate) {
        await runPreview(initialCtx.filters, DEFAULT_SCENARIO_ASSUMPTIONS);
      } else if (ws.scenarios.length > 0) {
        await loadScenarioIntoBuilder(ws.scenarios[0].scenario_id);
      }
    })();
    return () => {
      previewAbortRef.current?.abort();
    };
  }, [
    canView,
    initialCtx.filters,
    initialCtx.scenarioId,
    loadScenarioIntoBuilder,
    reloadWorkspace,
    runPreview,
  ]);

  const effectiveCanSimulate = workspace?.can_simulate ?? canSimulate;
  const effectiveCanShare = workspace?.can_share ?? canShare;
  const effectiveCanUseAi = workspace?.can_use_ai_explain ?? canUseAi;
  const effectiveVolumePreview = computeEffectiveVolumePreview(assumptions);

  useRealtimeDomains(
    [
      "sales",
      "inventory",
      "products_pricing",
      "purchasing_finance",
      "decisions_alerts",
    ],
    useCallback(() => {
      if (!canView || saveBusy || shareBusy || compareBusy) return;
      void reloadWorkspace({ silent: true });
      if (!loadedScenario && effectiveCanSimulate && !explainBusy) {
        void runPreview(filters, assumptions, { silent: true });
      }
    }, [
      assumptions,
      canView,
      compareBusy,
      effectiveCanSimulate,
      explainBusy,
      filters,
      loadedScenario,
      reloadWorkspace,
      runPreview,
      saveBusy,
      shareBusy,
    ]),
  );

  const handleAssumptionUpdate = (patch: Partial<ScenarioAssumptionsInput>) => {
    setAssumptions((prev) => ({ ...prev, ...patch }));
  };

  const handleFilterUpdate = (patch: Partial<ScenarioScopeFilters>) => {
    const next = { ...filters, ...patch };
    setFilters(next);
    if (effectiveCanSimulate) {
      void runPreview(next, assumptions);
    }
  };

  const handleResetBuilder = () => {
    setLoadedScenario(null);
    setSaveName("");
    setSaveDescription("");
    setChangeNote("");
    setRebindSnapshot(false);
    setExplainResult(null);
    setExplainError("");
    setActionMessage("");
    setActionError("");
    const emptyFilters: ScenarioScopeFilters = { pinned_snapshot_id: null };
    setFilters(emptyFilters);
    setAssumptions(DEFAULT_SCENARIO_ASSUMPTIONS);
    if (effectiveCanSimulate) {
      void runPreview(emptyFilters, DEFAULT_SCENARIO_ASSUMPTIONS);
    }
  };

  const handleSaveNew = async () => {
    if (!saveName.trim() || saveName.trim().length < 2) {
      setActionError("Vui lòng nhập tên phương án dài ít nhất 2 ký tự.");
      return;
    }
    setSaveBusy(true);
    setActionError("");
    setActionMessage("");
    try {
      const created = await createWhatIfScenario({
        scenario_name: saveName.trim(),
        description: saveDescription.trim() || null,
        scenario_type: "PRICE_VOLUME_REVENUE",
        filters,
        assumptions,
        origin_surface: initialCtx.originSurface,
        origin_context_label: initialCtx.originContextLabel,
        pin_to_overview: pinOnSave,
        change_note: changeNote.trim() || null,
      });
      setLoadedScenario(created);
      setChangeNote("");
      setPreviewData({
        baseline: created.active_version.baseline,
        computation: created.active_version.computation,
        scopeSummaryVi: created.scenario.scope_summary_vi,
        pinnedSnapshotId: created.active_version.pinned_snapshot_id,
        isSnapshotStale: created.scenario.is_snapshot_stale,
        snapshotNoticeVi: created.snapshot_notice_vi,
      });
      setActionMessage(
        `Đã lưu phương án "${created.scenario.scenario_name}" (v${created.scenario.current_version}).`,
      );
      await reloadWorkspace();
    } catch (err) {
      setActionError(
        formatUserFacingError(err, "Không thể lưu phương án mô phỏng."),
      );
    } finally {
      setSaveBusy(false);
    }
  };

  const handleSaveNewVersion = async () => {
    if (!loadedScenario) return;
    setSaveBusy(true);
    setActionError("");
    setActionMessage("");
    try {
      const updated = await updateWhatIfScenario(
        loadedScenario.scenario.scenario_id,
        {
          scenario_name: saveName.trim() || null,
          description: saveDescription.trim() || null,
          filters,
          assumptions,
          rebind_to_active_snapshot: rebindSnapshot,
          change_note: changeNote.trim() || null,
        },
      );
      setLoadedScenario(updated);
      setChangeNote("");
      setRebindSnapshot(false);
      setPreviewData({
        baseline: updated.active_version.baseline,
        computation: updated.active_version.computation,
        scopeSummaryVi: updated.scenario.scope_summary_vi,
        pinnedSnapshotId: updated.active_version.pinned_snapshot_id,
        isSnapshotStale: updated.scenario.is_snapshot_stale,
        snapshotNoticeVi: updated.snapshot_notice_vi,
      });
      setActionMessage(
        `Đã cập nhật phương án "${updated.scenario.scenario_name}" lên phiên bản v${updated.scenario.current_version}.`,
      );
      await reloadWorkspace();
    } catch (err) {
      setActionError(
        formatUserFacingError(err, "Không thể lưu phiên bản mới của phương án."),
      );
    } finally {
      setSaveBusy(false);
    }
  };

  const handlePinOverview = async (scenarioId: string | null) => {
    setActionError("");
    setActionMessage("");
    try {
      const sel = await updateOverviewScenarioSelection(scenarioId);
      setActionMessage(
        sel.selected_scenario
          ? `Đã ghim phương án "${sel.selected_scenario.scenario_name}" lên màn hình Tổng quan.`
          : "Đã bỏ ghim phương án khỏi màn hình Tổng quan.",
      );
      await reloadWorkspace();
      if (
        loadedScenario &&
        loadedScenario.scenario.scenario_id === scenarioId
      ) {
        await loadScenarioIntoBuilder(scenarioId);
      }
    } catch (err) {
      setActionError(
        formatUserFacingError(
          err,
          "Không thể cập nhật phương án ghim lên Tổng quan.",
        ),
      );
    }
  };

  const handleDeleteScenario = async (scen: ScenarioSummaryItem) => {
    setActionError("");
    setActionMessage("");
    try {
      await deleteWhatIfScenario(scen.scenario_id);
      if (loadedScenario?.scenario.scenario_id === scen.scenario_id) {
        setLoadedScenario(null);
      }
      setCompareIds((prev) => prev.filter((id) => id !== scen.scenario_id));
      setActionMessage(`Đã xóa phương án "${scen.scenario_name}".`);
      await reloadWorkspace();
    } catch (err) {
      setActionError(
        formatUserFacingError(err, "Không thể xóa phương án đã lưu."),
      );
    }
  };

  const openShareModal = (scen: ScenarioSummaryItem) => {
    setShareTarget(scen);
    setShareMode(scen.share_mode);
    setShareRoles(scen.shared_roles);
    setShareUserIds(scen.shared_user_ids);
  };

  const handleSaveShare = async () => {
    if (!shareTarget) return;
    setShareBusy(true);
    setActionError("");
    try {
      await shareWhatIfScenario(shareTarget.scenario_id, {
        share_mode: shareMode,
        shared_roles: shareMode === "ROLES" ? shareRoles : [],
        shared_user_ids: shareMode === "USERS" ? shareUserIds : [],
      });
      setActionMessage(
        `Đã cập nhật quyền chia sẻ cho "${shareTarget.scenario_name}".`,
      );
      setShareTarget(null);
      await reloadWorkspace();
      if (
        loadedScenario?.scenario.scenario_id === shareTarget.scenario_id
      ) {
        await loadScenarioIntoBuilder(shareTarget.scenario_id);
      }
    } catch (err) {
      setActionError(
        formatUserFacingError(err, "Không thể cập nhật chia sẻ phương án."),
      );
    } finally {
      setShareBusy(false);
    }
  };

  const handleRunCompare = async () => {
    if (compareIds.length < 2) {
      setCompareError("Chọn ít nhất 2 phương án đã lưu để đối chiếu.");
      return;
    }
    setCompareBusy(true);
    setCompareError("");
    try {
      const res = await compareWhatIfScenarios(compareIds);
      setCompareData(res);
    } catch (err) {
      setCompareError(
        formatUserFacingError(err, "Không thể đối chiếu các phương án đã chọn."),
      );
    } finally {
      setCompareBusy(false);
    }
  };

  const handleRunAiExplain = async () => {
    setExplainBusy(true);
    setExplainError("");
    try {
      const res = await explainWhatIfScenario({
        scenario_id: loadedScenario?.scenario.scenario_id ?? null,
        scenario_type: "PRICE_VOLUME_REVENUE",
        filters,
        assumptions,
        focus_question: explainQuestion.trim() || null,
      });
      setExplainResult(res);
    } catch (err) {
      setExplainError(
        formatUserFacingError(
          err,
          "Chưa thể tạo phần giải thích AI cho phương án lúc này.",
        ),
      );
    } finally {
      setExplainBusy(false);
    }
  };

  const caseChartData = useMemo(() => {
    if (!previewData) return [];
    const c = previewData.computation;
    return [
      {
        label: "Kỳ nền",
        revenue: previewData.baseline.baseline_revenue_vnd,
        color: "#526177",
      },
      {
        label: "Thận trọng",
        revenue: c.worst_case.projected_revenue_vnd,
        color: "#D97706",
      },
      {
        label: "Cơ sở",
        revenue: c.base_case.projected_revenue_vnd,
        color: "#2457D6",
      },
      {
        label: "Thuận lợi",
        revenue: c.best_case.projected_revenue_vnd,
        color: "#0F766E",
      },
    ];
  }, [previewData]);

  const sensitivityChartData = useMemo(() => {
    if (!previewData) return [];
    const series =
      sensitivityAxis === "price"
        ? previewData.computation.price_sensitivity_series
        : previewData.computation.volume_sensitivity_series;
    return series.map((pt) => ({
      label: formatSignedPercentVi(pt.change_pct, 0),
      projectedRevenue: pt.projected_revenue_vnd,
      deltaVnd: pt.revenue_delta_vnd,
    }));
  }, [previewData, sensitivityAxis]);

  const matrixLookup = useMemo(() => {
    const map = new Map<string, { rev: number; pct: number | null }>();
    for (const cell of previewData?.computation.sensitivity_matrix ?? []) {
      map.set(`${cell.price_change_pct}|${cell.volume_change_pct}`, {
        rev: cell.projected_revenue_vnd,
        pct: cell.revenue_delta_pct,
      });
    }
    return map;
  }, [previewData]);

  const matrixPrices = [-20, -10, 0, 10, 20];
  const matrixVolumes = [-20, -10, 0, 10, 20];

  const filteredSavedScenarios = useMemo(() => {
    const q = savedSearch.trim().toLowerCase();
    return (workspace?.scenarios ?? []).filter((item) => {
      if (!q) return true;
      return (
        item.scenario_name.toLowerCase().includes(q) ||
        item.scope_summary_vi.toLowerCase().includes(q)
      );
    });
  }, [workspace?.scenarios, savedSearch]);

  if (!canView) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center py-12 text-center">
          <Lock className="h-8 w-8 text-text-muted" aria-hidden="true" />
          <p className="mt-3 text-base font-semibold text-on-surface">
            Bạn chưa được cấp quyền xem màn hình Mô phỏng phương án
          </p>
        </CardContent>
      </Card>
    );
  }

  const currency = previewData?.baseline.currency ?? "VND";
  const isReadOnlyLocked = !effectiveCanSimulate;

  return (
    <div className="min-w-0 space-y-5" data-testid="scenarios-workspace">
      {/* Unified Single-Row Tab Bar + Snapshot Status + Reset Action */}
      <Card className="min-w-0 overflow-hidden">
        <CardContent className="space-y-2.5 p-3.5 sm:p-4">
          <div className="flex flex-wrap items-center justify-between gap-2.5">
            <div
              role="tablist"
              aria-label="Phân mục mô phỏng phương án"
              className="flex min-w-0 max-w-full items-center gap-1 overflow-x-auto"
            >
              {(
                [
                  {
                    key: "builder",
                    label: "Thiết lập & Độ nhạy",
                    icon: SlidersHorizontal,
                  },
                  {
                    key: "monte_carlo",
                    label: "Mô phỏng rủi ro",
                    icon: ShieldCheck,
                  },
                  {
                    key: "optimization",
                    label: "Tối ưu ngân sách & tồn kho",
                    icon: Layers,
                  },
                  {
                    key: "risk_compare",
                    label: "Đối chiếu rủi ro",
                    icon: BarChart3,
                  },
                  {
                    key: "saved",
                    label: `Phương án đã lưu (${workspace?.scenarios.length ?? 0})`,
                    icon: Bookmark,
                  },
                  {
                    key: "compare",
                    label: "So sánh phương án",
                    icon: GitCompareArrows,
                  },
                ] as const
              ).map((tab) => {
                const Icon = tab.icon;
                const active = activeTab === tab.key;
                return (
                  <button
                    key={tab.key}
                    type="button"
                    role="tab"
                    aria-selected={active}
                    data-testid={`scenarios-tab-${tab.key}`}
                    onClick={() => setActiveTab(tab.key)}
                    className={cn(
                      "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      active
                        ? "bg-primary text-on-primary shadow-xs"
                        : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                    )}
                  >
                    <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span>{tab.label}</span>
                  </button>
                );
              })}
            </div>

            <div className="flex shrink-0 flex-wrap items-center gap-2">
              {workspace?.filter_options.active_snapshot_id ? (
                <Badge
                  variant="neutral"
                  title={`Mã kỹ thuật: ${workspace.filter_options.active_snapshot_id}`}
                  className="whitespace-nowrap"
                >
                  {formatScenarioSnapshotBadgeVi(
                    workspace.filter_options.active_snapshot_id,
                    {
                      activeSnapshotId:
                        workspace.filter_options.active_snapshot_id,
                      availableSnapshots:
                        workspace.filter_options.available_snapshots,
                    },
                  )}
                </Badge>
              ) : null}
              <Button
                type="button"
                variant="outline"
                size="sm"
                className="shrink-0 whitespace-nowrap"
                onClick={handleResetBuilder}
                data-testid="scenarios-reset-btn"
              >
                <RotateCcw className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>Tạo phương án mới</span>
              </Button>
            </div>
          </div>

          {initialCtx.originSurface ? (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-primary/25 bg-primary-soft/35 px-3 py-1.5 text-xs text-on-surface">
              <span>
                Đang thử phương án từ ngữ cảnh:{" "}
                <strong>
                  {initialCtx.originContextLabel || initialCtx.originSurface}
                </strong>
              </span>
              <Link
                href={
                  initialCtx.originSurface === "decisions"
                    ? "/decisions"
                    : "/dashboard"
                }
                className="font-semibold text-primary hover:underline"
              >
                Quay lại màn hình trước
              </Link>
            </div>
          ) : null}
        </CardContent>
      </Card>

      {/* Feedback banners */}
      {wsError ? (
        <div
          role="alert"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-danger-border bg-danger-bg px-4 py-3 text-xs text-danger-text"
        >
          <span>{wsError}</span>
          <Button
            type="button"
            size="sm"
            variant="outline"
            onClick={() => void reloadWorkspace()}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Thử lại</span>
          </Button>
        </div>
      ) : null}

      {actionMessage ? (
        <div
          role="status"
          className="flex items-center gap-2 rounded-xl border border-success-border bg-success-bg px-4 py-2.5 text-xs font-medium text-success-text"
        >
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{actionMessage}</span>
        </div>
      ) : null}

      {actionError ? (
        <div
          role="alert"
          className="flex items-center gap-2 rounded-xl border border-danger-border bg-danger-bg px-4 py-2.5 text-xs font-medium text-danger-text"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{actionError}</span>
        </div>
      ) : null}

      {activeTab === "monte_carlo" ||
      activeTab === "optimization" ||
      activeTab === "risk_compare" ? (
        <SimulationOptimizationPanels
          activeTab={activeTab}
          onSwitchTab={setActiveTab}
          initialStudyId={initialCtx.studyId}
          initialFilters={filters}
          filterOptions={workspace?.filter_options ?? null}
          canSimulate={effectiveCanSimulate}
          canShare={effectiveCanShare}
          canPropose={canPropose}
          canUseAi={effectiveCanUseAi}
          canViewCost={canViewCost}
        />
      ) : null}

      {/* TAB 1: BUILDER & SENSITIVITY */}
      {activeTab === "builder" ? (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 items-start">
          {/* Left column: Scope Filters + Assumption Controls */}
          <div className="space-y-5 lg:col-span-5">
            {loadedScenario ? (
              <Card className="border-primary/35 bg-primary-soft/20">
                <CardContent className="space-y-2 p-4 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-on-surface">
                      Đang xem: {loadedScenario.scenario.scenario_name} (v
                      {loadedScenario.scenario.current_version})
                    </span>
                    <Badge variant="default">
                      {getShareModeLabelVi(loadedScenario.scenario.share_mode)}
                    </Badge>
                  </div>
                  <p className="text-text-secondary">
                    Chủ sở hữu:{" "}
                    <strong>
                      {loadedScenario.scenario.owner_username ?? "Hệ thống"}
                    </strong>{" "}
                    · Nền đối chiếu:{" "}
                    <span
                      title={
                        loadedScenario.scenario.pinned_snapshot_id ?? undefined
                      }
                      className="font-medium text-on-surface"
                    >
                      {formatScenarioSnapshotBadgeVi(
                        loadedScenario.scenario.pinned_snapshot_id,
                        {
                          activeSnapshotId:
                            workspace?.filter_options.active_snapshot_id,
                          availableSnapshots:
                            workspace?.filter_options.available_snapshots,
                        },
                      )}
                    </span>
                  </p>
                  {loadedScenario.snapshot_notice_vi ? (
                    <div className="flex items-start gap-1.5 rounded-lg border border-warning-border bg-warning-bg px-2.5 py-2 text-warning-text">
                      <AlertTriangle
                        className="mt-0.5 h-3.5 w-3.5 shrink-0"
                        aria-hidden="true"
                      />
                      <span>{loadedScenario.snapshot_notice_vi}</span>
                    </div>
                  ) : null}
                </CardContent>
              </Card>
            ) : null}

            {/* Filters */}
            <Card>
              <CardHeader className="pb-3">
                <CardTitle className="text-base">
                  Phạm vi dữ liệu kỳ nền
                </CardTitle>
                <CardDescription>
                  Chọn khoảng thời gian, chi nhánh, danh mục hoặc sản phẩm cần
                  mô phỏng theo đúng quyền truy cập của bạn.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="scen-start-date"
                      className="mb-1 block font-medium text-text-secondary"
                    >
                      Từ ngày
                    </label>
                    <input
                      id="scen-start-date"
                      type="date"
                      disabled={isReadOnlyLocked}
                      value={filters.start_date ?? ""}
                      onChange={(e) =>
                        handleFilterUpdate({
                          start_date: e.target.value || null,
                        })
                      }
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="scen-end-date"
                      className="mb-1 block font-medium text-text-secondary"
                    >
                      Đến ngày
                    </label>
                    <input
                      id="scen-end-date"
                      type="date"
                      disabled={isReadOnlyLocked}
                      value={filters.end_date ?? ""}
                      onChange={(e) =>
                        handleFilterUpdate({
                          end_date: e.target.value || null,
                        })
                      }
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="scen-location"
                      className="mb-1 block font-medium text-text-secondary"
                    >
                      Chi nhánh / Cửa hàng
                    </label>
                    <select
                      id="scen-location"
                      disabled={isReadOnlyLocked}
                      value={filters.location_id ?? ""}
                      onChange={(e) =>
                        handleFilterUpdate({
                          location_id: e.target.value || null,
                        })
                      }
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                    >
                      <option value="">Toàn phạm vi được cấp quyền</option>
                      {(workspace?.filter_options.locations ?? []).map((loc) => (
                        <option key={loc.location_id} value={loc.location_id}>
                          {loc.location_name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label
                      htmlFor="scen-category"
                      className="mb-1 block font-medium text-text-secondary"
                    >
                      Danh mục hàng
                    </label>
                    <select
                      id="scen-category"
                      disabled={isReadOnlyLocked}
                      value={filters.category ?? ""}
                      onChange={(e) =>
                        handleFilterUpdate({
                          category: e.target.value || null,
                        })
                      }
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                    >
                      <option value="">Tất cả danh mục</option>
                      {(workspace?.filter_options.categories ?? []).map(
                        (cat) => (
                          <option key={cat} value={cat}>
                            {cat}
                          </option>
                        ),
                      )}
                    </select>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <label
                      htmlFor="scen-product"
                      className="mb-1 block font-medium text-text-secondary"
                    >
                      Mặt hàng cụ thể
                    </label>
                    <select
                      id="scen-product"
                      disabled={isReadOnlyLocked}
                      value={filters.product_id ?? ""}
                      onChange={(e) =>
                        handleFilterUpdate({
                          product_id: e.target.value || null,
                        })
                      }
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                    >
                      <option value="">Toàn bộ sản phẩm</option>
                      {(workspace?.filter_options.products ?? []).map((p) => (
                        <option key={p.product_id} value={p.product_id}>
                          {p.product_name}
                        </option>
                      ))}
                    </select>
                  </div>

                  <div>
                    <label
                      htmlFor="scen-channel"
                      className="mb-1 block font-medium text-text-secondary"
                    >
                      Kênh bán hàng
                    </label>
                    <select
                      id="scen-channel"
                      disabled={isReadOnlyLocked}
                      value={filters.channel ?? ""}
                      onChange={(e) =>
                        handleFilterUpdate({ channel: e.target.value || null })
                      }
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                    >
                      <option value="">Tất cả kênh được phép</option>
                      {(workspace?.filter_options.channels ?? []).map((ch) => (
                        <option key={ch} value={ch}>
                          {getSalesChannelLabel(ch)}
                        </option>
                      ))}
                    </select>
                  </div>
                </div>

                {(workspace?.filter_options.available_snapshots.length ?? 0) >
                0 ? (
                  <div>
                    <label
                      htmlFor="scen-snapshot"
                      className="mb-1 block font-medium text-text-secondary"
                    >
                      Phiên chụp dữ liệu nền (tái lập kết quả cũ)
                    </label>
                    <select
                      id="scen-snapshot"
                      disabled={isReadOnlyLocked}
                      value={filters.pinned_snapshot_id ?? ""}
                      onChange={(e) =>
                        handleFilterUpdate({
                          pinned_snapshot_id: e.target.value || null,
                        })
                      }
                      className="h-9 w-full rounded-lg border border-border bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                    >
                      <option value="">Phiên dữ liệu hiện hành</option>
                      {(workspace?.filter_options.available_snapshots ?? []).map(
                        (sn, idx) => (
                          <option key={sn.snapshot_id} value={sn.snapshot_id}>
                            {formatScenarioSnapshotOptionVi(sn, idx)}
                          </option>
                        ),
                      )}
                    </select>
                  </div>
                ) : null}
              </CardContent>
            </Card>

            {/* Assumption sliders */}
            <Card>
              <CardHeader className="pb-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="text-base">
                    Tham số giả định giá & sản lượng
                  </CardTitle>
                  <Badge variant="warning">Giả định thử nghiệm</Badge>
                </div>
                <CardDescription>
                  Tham số do bạn đặt để thử phương án — không phải hệ số co giãn
                  học tự động từ dữ liệu lịch sử.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4 text-xs">
                {/* Mode selector */}
                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                  <button
                    type="button"
                    disabled={isReadOnlyLocked}
                    onClick={() =>
                      handleAssumptionUpdate({
                        volume_mode: "INDEPENDENT_ASSUMPTION",
                      })
                    }
                    data-testid="scenario-mode-independent"
                    className={cn(
                      "cursor-pointer rounded-lg border px-3 py-2 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60",
                      assumptions.volume_mode === "INDEPENDENT_ASSUMPTION"
                        ? "border-primary bg-primary-soft/45 font-semibold text-primary"
                        : "border-border bg-surface text-text-secondary hover:bg-surface-subtle",
                    )}
                  >
                    Đơn giá & Sản lượng độc lập
                  </button>
                  <button
                    type="button"
                    disabled={isReadOnlyLocked}
                    onClick={() =>
                      handleAssumptionUpdate({
                        volume_mode: "USER_DECLARED_RATIO",
                      })
                    }
                    data-testid="scenario-mode-ratio"
                    className={cn(
                      "cursor-pointer rounded-lg border px-3 py-2 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60",
                      assumptions.volume_mode === "USER_DECLARED_RATIO"
                        ? "border-primary bg-primary-soft/45 font-semibold text-primary"
                        : "border-border bg-surface text-text-secondary hover:bg-surface-subtle",
                    )}
                  >
                    Tỷ số giả định tự khai báo
                  </button>
                </div>

                {/* Price slider + input */}
                <div className="space-y-1.5 rounded-xl border border-border bg-neutral/60 p-3">
                  <div className="flex items-center justify-between gap-2">
                    <label
                      htmlFor="scen-price-input"
                      className="font-semibold text-on-surface"
                    >
                      Thay đổi đơn giá bình quân (%)
                    </label>
                    <input
                      id="scen-price-input"
                      data-testid="scen-price-input"
                      type="number"
                      step="0.5"
                      min={-50}
                      max={100}
                      disabled={isReadOnlyLocked}
                      value={Number(assumptions.price_change_pct)}
                      onChange={(e) =>
                        handleAssumptionUpdate({
                          price_change_pct: Number(e.target.value || 0),
                        })
                      }
                      className="h-8 w-24 rounded-md border border-border bg-surface px-2 text-right font-semibold tabular-nums text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                    />
                  </div>
                  <input
                    aria-label="Thanh trượt thay đổi đơn giá phần trăm"
                    type="range"
                    min={-50}
                    max={100}
                    step={0.5}
                    disabled={isReadOnlyLocked}
                    value={Number(assumptions.price_change_pct)}
                    onChange={(e) =>
                      handleAssumptionUpdate({
                        price_change_pct: Number(e.target.value),
                      })
                    }
                    className="w-full accent-primary"
                  />
                  <div className="flex justify-between text-[11px] text-text-muted tabular-nums">
                    <span>-50%</span>
                    <span>0%</span>
                    <span>+100%</span>
                  </div>
                </div>

                {assumptions.volume_mode === "INDEPENDENT_ASSUMPTION" ? (
                  <div className="space-y-1.5 rounded-xl border border-border bg-neutral/60 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <label
                        htmlFor="scen-volume-input"
                        className="font-semibold text-on-surface"
                      >
                        Thay đổi sản lượng bán (%)
                      </label>
                      <input
                        id="scen-volume-input"
                        data-testid="scen-volume-input"
                        type="number"
                        step="0.5"
                        min={-80}
                        max={200}
                        disabled={isReadOnlyLocked}
                        value={Number(assumptions.volume_change_pct)}
                        onChange={(e) =>
                          handleAssumptionUpdate({
                            volume_change_pct: Number(e.target.value || 0),
                          })
                        }
                        className="h-8 w-24 rounded-md border border-border bg-surface px-2 text-right font-semibold tabular-nums text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                      />
                    </div>
                    <input
                      aria-label="Thanh trượt thay đổi sản lượng phần trăm"
                      type="range"
                      min={-80}
                      max={200}
                      step={0.5}
                      disabled={isReadOnlyLocked}
                      value={Number(assumptions.volume_change_pct)}
                      onChange={(e) =>
                        handleAssumptionUpdate({
                          volume_change_pct: Number(e.target.value),
                        })
                      }
                      className="w-full accent-secondary"
                    />
                    <div className="flex justify-between text-[11px] text-text-muted tabular-nums">
                      <span>-80%</span>
                      <span>0%</span>
                      <span>+200%</span>
                    </div>
                  </div>
                ) : (
                  <div className="space-y-3 rounded-xl border border-border bg-neutral/60 p-3">
                    <div className="flex items-center justify-between gap-2">
                      <label
                        htmlFor="scen-ratio-input"
                        className="font-semibold text-on-surface"
                      >
                        Tỷ số đổi sản lượng theo 1% giá (-5 đến 0)
                      </label>
                      <input
                        id="scen-ratio-input"
                        type="number"
                        step="0.1"
                        min={-5}
                        max={0}
                        disabled={isReadOnlyLocked}
                        value={Number(
                          assumptions.declared_price_to_volume_ratio,
                        )}
                        onChange={(e) =>
                          handleAssumptionUpdate({
                            declared_price_to_volume_ratio: Number(
                              e.target.value || 0,
                            ),
                          })
                        }
                        className="h-8 w-24 rounded-md border border-border bg-surface px-2 text-right font-semibold tabular-nums text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                      />
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <label
                        htmlFor="scen-exo-input"
                        className="font-semibold text-on-surface"
                      >
                        Dịch chuyển sản lượng bổ sung (%)
                      </label>
                      <input
                        id="scen-exo-input"
                        type="number"
                        step="0.5"
                        min={-50}
                        max={100}
                        disabled={isReadOnlyLocked}
                        value={Number(assumptions.exogenous_volume_shift_pct)}
                        onChange={(e) =>
                          handleAssumptionUpdate({
                            exogenous_volume_shift_pct: Number(
                              e.target.value || 0,
                            ),
                          })
                        }
                        className="h-8 w-24 rounded-md border border-border bg-surface px-2 text-right font-semibold tabular-nums text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
                      />
                    </div>
                    <p className="text-[11px] text-primary tabular-nums">
                      Sản lượng quy đổi áp dụng:{" "}
                      <strong>
                        {formatSignedPercentVi(effectiveVolumePreview)}
                      </strong>
                    </p>
                  </div>
                )}

                {/* Collapsible Best / Worst bounds */}
                <div>
                  <button
                    type="button"
                    onClick={() => setShowCaseBounds((v) => !v)}
                    className="cursor-pointer font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                  >
                    {showCaseBounds
                      ? "Ẩn biên phương án thuận lợi / thận trọng"
                      : "Chỉnh biên phương án thuận lợi / thận trọng"}
                  </button>

                  {showCaseBounds ? (
                    <div className="mt-2.5 grid grid-cols-1 gap-2.5 rounded-xl border border-border bg-neutral/50 p-3 sm:grid-cols-2">
                      <div>
                        <label
                          htmlFor="scen-opt-vol"
                          className="mb-1 block text-[11px] text-text-secondary"
                        >
                          Thuận lợi: +Sản lượng (%)
                        </label>
                        <input
                          id="scen-opt-vol"
                          type="number"
                          min={0}
                          max={100}
                          step={1}
                          disabled={isReadOnlyLocked}
                          value={Number(
                            assumptions.optimistic_volume_upside_pct,
                          )}
                          onChange={(e) =>
                            handleAssumptionUpdate({
                              optimistic_volume_upside_pct: Number(
                                e.target.value || 0,
                              ),
                            })
                          }
                          className="h-8 w-full rounded-md border border-border bg-surface px-2 text-right tabular-nums"
                        />
                      </div>
                      <div>
                        <label
                          htmlFor="scen-pes-vol"
                          className="mb-1 block text-[11px] text-text-secondary"
                        >
                          Thận trọng: -Sản lượng (%)
                        </label>
                        <input
                          id="scen-pes-vol"
                          type="number"
                          min={0}
                          max={80}
                          step={1}
                          disabled={isReadOnlyLocked}
                          value={Number(
                            assumptions.pessimistic_volume_downside_pct,
                          )}
                          onChange={(e) =>
                            handleAssumptionUpdate({
                              pessimistic_volume_downside_pct: Number(
                                e.target.value || 0,
                              ),
                            })
                          }
                          className="h-8 w-full rounded-md border border-border bg-surface px-2 text-right tabular-nums"
                        />
                      </div>
                    </div>
                  ) : null}
                </div>

                {effectiveCanSimulate ? (
                  <Button
                    type="button"
                    className="w-full"
                    disabled={previewLoading}
                    onClick={() => void runPreview(filters, assumptions)}
                    data-testid="scenarios-run-preview-btn"
                  >
                    <Play className="h-4 w-4" aria-hidden="true" />
                    <span>
                      {previewLoading
                        ? "Đang tính mô phỏng..."
                        : "Chạy mô phỏng"}
                    </span>
                  </Button>
                ) : (
                  <div className="flex items-start gap-2 rounded-lg border border-border bg-neutral px-3 py-2 text-xs text-text-secondary">
                    <Lock
                      className="mt-0.5 h-3.5 w-3.5 shrink-0"
                      aria-hidden="true"
                    />
                    <span>
                      Tài khoản hiện ở chế độ chỉ xem; bạn vẫn có thể mở và xem
                      các phương án được chia sẻ trong phân mục tiếp theo.
                    </span>
                  </div>
                )}
              </CardContent>
            </Card>

            {/* Save / Version Box */}
            {effectiveCanSimulate ? (
              <Card>
                <CardHeader className="pb-3">
                  <CardTitle className="text-base">
                    Lưu phương án & Ghim Tổng quan
                  </CardTitle>
                  <CardDescription>
                    Khi lưu, hệ thống đóng băng kỳ nền và phiên chụp dữ liệu hiện
                    tại để đảm bảo kết quả đối chiếu ổn định.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3 text-xs">
                  <div>
                    <label
                      htmlFor="scen-save-name"
                      className="mb-1 block font-medium text-text-secondary"
                    >
                      Tên phương án
                    </label>
                    <input
                      id="scen-save-name"
                      data-testid="scen-save-name"
                      type="text"
                      maxLength={160}
                      placeholder="Ví dụ: Tăng giá 10% nhóm Đồ uống quý IV"
                      value={saveName}
                      onChange={(e) => setSaveName(e.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="scen-save-desc"
                      className="mb-1 block font-medium text-text-secondary"
                    >
                      Ghi chú mục tiêu (tùy chọn)
                    </label>
                    <input
                      id="scen-save-desc"
                      type="text"
                      maxLength={300}
                      placeholder="Lý do điều chỉnh hoặc giả định chính..."
                      value={saveDescription}
                      onChange={(e) => setSaveDescription(e.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>

                  {!loadedScenario ? (
                    <label className="flex items-center gap-2 text-xs text-on-surface">
                      <input
                        type="checkbox"
                        checked={pinOnSave}
                        onChange={(e) => setPinOnSave(e.target.checked)}
                        data-testid="scen-pin-on-save"
                        className="h-4 w-4 rounded border-border accent-primary"
                      />
                      <span>Ghim ngay phương án này lên màn hình Tổng quan</span>
                    </label>
                  ) : (
                    <div className="space-y-2 rounded-lg border border-border bg-neutral/70 p-2.5">
                      <input
                        type="text"
                        maxLength={300}
                        placeholder="Ghi chú thay đổi phiên bản mới..."
                        value={changeNote}
                        onChange={(e) => setChangeNote(e.target.value)}
                        className="h-8 w-full rounded border border-border bg-surface px-2.5 text-xs"
                      />
                      {loadedScenario.scenario.is_snapshot_stale ? (
                        <label className="flex items-center gap-2 text-[11px] text-warning-text">
                          <input
                            type="checkbox"
                            checked={rebindSnapshot}
                            onChange={(e) =>
                              setRebindSnapshot(e.target.checked)
                            }
                            className="h-4 w-4 rounded border-border accent-primary"
                          />
                          <span>
                            Đồng bộ sang phiên chụp dữ liệu mới nhất khi lưu phiên
                            bản mới
                          </span>
                        </label>
                      ) : null}
                    </div>
                  )}

                  <div className="flex flex-wrap gap-2">
                    {loadedScenario?.scenario.can_edit ? (
                      <>
                        <Button
                          type="button"
                          size="sm"
                          disabled={saveBusy}
                          onClick={() => void handleSaveNewVersion()}
                          data-testid="scen-save-version-btn"
                        >
                          <Save className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>
                            Lưu thành v
                            {loadedScenario.scenario.current_version + 1}
                          </span>
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={saveBusy}
                          onClick={() => void handleSaveNew()}
                          data-testid="scen-save-new-copy-btn"
                        >
                          <span>Lưu bản mới riêng</span>
                        </Button>
                      </>
                    ) : (
                      <Button
                        type="button"
                        size="sm"
                        className="w-full"
                        disabled={saveBusy}
                        onClick={() => void handleSaveNew()}
                        data-testid="scen-save-new-btn"
                      >
                        <Save className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>
                          {saveBusy ? "Đang lưu..." : "Lưu phương án mô phỏng"}
                        </span>
                      </Button>
                    )}
                  </div>
                </CardContent>
              </Card>
            ) : null}
          </div>

          {/* Right column: Simulation Results, Charts, Sensitivity, AI Explain */}
          <div className="space-y-5 lg:col-span-7">
            {(wsLoading && !workspace) || (previewLoading && !previewData) ? (
              <div className="space-y-4">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Skeleton className="h-28 rounded-xl" />
                  <Skeleton className="h-28 rounded-xl" />
                </div>
                <Skeleton className="h-72 rounded-xl" />
                <Skeleton className="h-72 rounded-xl" />
              </div>
            ) : previewError ? (
              <Card className="border-danger-border bg-danger-bg/40">
                <CardContent className="flex flex-wrap items-center justify-between gap-3 py-6 text-xs text-danger-text">
                  <div className="flex items-start gap-2">
                    <AlertTriangle
                      className="mt-0.5 h-4 w-4 shrink-0"
                      aria-hidden="true"
                    />
                    <span>{previewError}</span>
                  </div>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => void runPreview(filters, assumptions)}
                  >
                    Thử lại
                  </Button>
                </CardContent>
              </Card>
            ) : !previewData ? (
              <Card>
                <CardContent className="flex flex-col items-center justify-center py-14 text-center">
                  <SlidersHorizontal
                    className="h-8 w-8 text-text-muted"
                    aria-hidden="true"
                  />
                  <p className="mt-2 text-sm font-semibold text-on-surface">
                    Chưa có kết quả mô phỏng đang mở
                  </p>
                  <p className="mt-1 text-xs text-text-secondary">
                    Chọn một phương án đã lưu hoặc điều chỉnh tham số rồi nhấn
                    Chạy mô phỏng.
                  </p>
                </CardContent>
              </Card>
            ) : (
              <>
                {previewData.baseline.unmapped_location_warning ? (
                  <div className="flex items-start gap-2 rounded-xl border border-warning-border bg-warning-bg px-4 py-2.5 text-xs text-warning-text">
                    <AlertTriangle
                      className="mt-0.5 h-4 w-4 shrink-0"
                      aria-hidden="true"
                    />
                    <span>
                      Chi nhánh đang lọc chưa có kênh bán hàng ánh xạ xác nhận,
                      nên kỳ nền ghi nhận 0 giao dịch trong phạm vi này.
                    </span>
                  </div>
                ) : null}

                {previewData.baseline.zero_baseline ? (
                  <div className="flex items-start gap-2 rounded-xl border border-warning-border bg-warning-bg px-4 py-2.5 text-xs text-warning-text">
                    <Info
                      className="mt-0.5 h-4 w-4 shrink-0"
                      aria-hidden="true"
                    />
                    <span>
                      Phạm vi lọc hiện có doanh thu hoặc sản lượng kỳ nền bằng 0.
                      Kết quả giả định được giữ ở 0 để đảm bảo an toàn tính toán.
                    </span>
                  </div>
                ) : null}

                {/* Passive inventory note when single product selected */}
                {previewData.baseline.passive_inventory_product_id ? (
                  <Card className="border-border bg-neutral/60">
                    <CardContent className="flex flex-wrap items-center justify-between gap-2 p-3.5 text-xs">
                      <div>
                        <span className="font-semibold text-on-surface">
                          Tồn kho tham khảo (
                          {previewData.baseline.passive_inventory_product_name}):
                        </span>{" "}
                        <strong className="text-primary tabular-nums">
                          {previewData.baseline
                            .passive_inventory_on_hand_units !== null
                            ? `${formatNumberVi(previewData.baseline.passive_inventory_on_hand_units)} sản phẩm`
                            : "Chưa có số dư tại phạm vi này"}
                        </strong>
                      </div>
                      <span className="text-[11px] text-text-secondary">
                        {previewData.baseline.passive_inventory_note_vi}
                      </span>
                    </CardContent>
                  </Card>
                ) : null}

                {/* Top KPI comparison cards */}
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <Card className="bg-navy-900 text-on-navy">
                    <CardContent className="p-4">
                      <p className="text-xs text-on-navy-muted">
                        Doanh thu phương án cơ sở (giả định)
                      </p>
                      <p
                        className="mt-1.5 text-2xl font-bold tabular-nums"
                        data-testid="scenario-base-projected-revenue"
                      >
                        {formatCurrency(
                          previewData.computation.base_case
                            .projected_revenue_vnd,
                          currency,
                        )}
                      </p>
                      <p className="mt-1 text-xs text-on-navy-muted tabular-nums">
                        Kỳ nền:{" "}
                        {formatCurrency(
                          previewData.baseline.baseline_revenue_vnd,
                          currency,
                        )}{" "}
                        · Chênh lệch:{" "}
                        {previewData.computation.base_case.revenue_delta_vnd >=
                        0
                          ? "+"
                          : "-"}
                        {formatCurrency(
                          Math.abs(
                            previewData.computation.base_case.revenue_delta_vnd,
                          ),
                          currency,
                        )}{" "}
                        (
                        {formatSignedPercentVi(
                          previewData.computation.base_case.revenue_delta_pct,
                        )}
                        )
                      </p>
                    </CardContent>
                  </Card>

                  <Card>
                    <CardContent className="space-y-1.5 p-4 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-medium text-text-secondary">
                          Đóng góp Giá – Sản lượng (khớp từng đồng)
                        </span>
                        <Badge variant="neutral">Cơ sở</Badge>
                      </div>
                      <div className="flex justify-between tabular-nums">
                        <span className="text-text-secondary">
                          Hiệu ứng đơn giá thuần:
                        </span>
                        <strong className="text-on-surface">
                          {previewData.computation.base_case
                            .pure_price_effect_vnd >= 0
                            ? "+"
                            : "-"}
                          {formatCurrency(
                            Math.abs(
                              previewData.computation.base_case
                                .pure_price_effect_vnd,
                            ),
                            currency,
                          )}
                        </strong>
                      </div>
                      <div className="flex justify-between tabular-nums">
                        <span className="text-text-secondary">
                          Hiệu ứng sản lượng thuần:
                        </span>
                        <strong className="text-on-surface">
                          {previewData.computation.base_case
                            .pure_volume_effect_vnd >= 0
                            ? "+"
                            : "-"}
                          {formatCurrency(
                            Math.abs(
                              previewData.computation.base_case
                                .pure_volume_effect_vnd,
                            ),
                            currency,
                          )}
                        </strong>
                      </div>
                      <div className="flex justify-between tabular-nums">
                        <span className="text-text-secondary">
                          Hiệu ứng tương tác & làm tròn:
                        </span>
                        <strong className="text-on-surface">
                          {previewData.computation.base_case
                            .interaction_and_rounding_effect_vnd >= 0
                            ? "+"
                            : "-"}
                          {formatCurrency(
                            Math.abs(
                              previewData.computation.base_case
                                .interaction_and_rounding_effect_vnd,
                            ),
                            currency,
                          )}
                        </strong>
                      </div>
                      <p className="border-t border-border pt-1.5 text-[11px] text-text-muted tabular-nums">
                        Sản lượng ước tính:{" "}
                        {formatNumberVi(
                          previewData.computation.base_case.projected_units,
                        )}{" "}
                        · Số đơn ước tính:{" "}
                        {formatNumberVi(
                          previewData.computation.base_case.projected_orders,
                        )}
                      </p>
                    </CardContent>
                  </Card>
                </div>

                {/* Break-even summary bar */}
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-surface px-3.5 py-2.5 text-xs">
                  <span className="font-medium text-on-surface tabular-nums">
                    Hòa vốn doanh thu gộp:{" "}
                    <strong>{previewData.computation.break_even_note_vi}</strong>
                  </span>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge variant="default">
                      {getAssumptionNatureLabel(
                        previewData.computation.assumption_nature,
                      )}
                    </Badge>
                    {previewData.pinnedSnapshotId ? (
                      <Badge
                        variant="neutral"
                        title={`Mã kỹ thuật: ${previewData.pinnedSnapshotId}`}
                      >
                        {formatScenarioSnapshotBadgeVi(
                          previewData.pinnedSnapshotId,
                          {
                            activeSnapshotId:
                              workspace?.filter_options.active_snapshot_id,
                            availableSnapshots:
                              workspace?.filter_options.available_snapshots,
                          },
                        )}
                      </Badge>
                    ) : null}
                  </div>
                </div>

                {/* Chart 1: Best / Base / Worst + Chart 2: 1D Sensitivity */}
                <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
                  <Card className="min-w-0">
                    <CardHeader className="pb-2">
                      <CardTitle className="flex items-center gap-2 text-sm">
                        <BarChart3
                          className="h-4 w-4 text-primary"
                          aria-hidden="true"
                        />
                        <span>So sánh Thận trọng / Cơ sở / Thuận lợi</span>
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="min-w-0">
                      <div className="h-[230px] w-full min-w-0">
                        {hasHydrated ? (
                          <ResponsiveContainer width="100%" height={230}>
                            <BarChart
                              data={caseChartData}
                              margin={{ top: 8, right: 8, left: 0, bottom: 4 }}
                            >
                              <CartesianGrid
                                strokeDasharray="3 3"
                                stroke="#DCE5EF"
                              />
                              <XAxis
                                dataKey="label"
                                tick={{ fontSize: 11, fill: "#43556B" }}
                              />
                              <YAxis
                                tickFormatter={(v) => formatCompactVnd(Number(v))}
                                tick={{ fontSize: 11, fill: "#43556B" }}
                                width={66}
                              />
                              <Tooltip
                                formatter={(value) => [
                                  formatCurrency(Number(value), currency),
                                  "Doanh thu",
                                ]}
                              />
                              <Bar dataKey="revenue" radius={[6, 6, 0, 0]}>
                                {caseChartData.map((entry) => (
                                  <Cell
                                    key={entry.label}
                                    fill={entry.color}
                                  />
                                ))}
                              </Bar>
                            </BarChart>
                          </ResponsiveContainer>
                        ) : (
                          <Skeleton className="h-full w-full rounded-lg" />
                        )}
                      </div>
                    </CardContent>
                  </Card>

                  <Card className="min-w-0">
                    <CardHeader className="flex flex-row items-center justify-between gap-2 pb-2">
                      <CardTitle className="text-sm">
                        Độ nhạy doanh thu
                      </CardTitle>
                      <div className="flex rounded-lg border border-border p-0.5 text-[11px]">
                        <button
                          type="button"
                          onClick={() => setSensitivityAxis("price")}
                          className={cn(
                            "cursor-pointer rounded-md px-2 py-1 font-medium",
                            sensitivityAxis === "price"
                              ? "bg-primary text-on-primary"
                              : "text-text-secondary hover:text-on-surface",
                          )}
                        >
                          Theo giá
                        </button>
                        <button
                          type="button"
                          onClick={() => setSensitivityAxis("volume")}
                          className={cn(
                            "cursor-pointer rounded-md px-2 py-1 font-medium",
                            sensitivityAxis === "volume"
                              ? "bg-secondary text-on-secondary"
                              : "text-text-secondary hover:text-on-surface",
                          )}
                        >
                          Theo sản lượng
                        </button>
                      </div>
                    </CardHeader>
                    <CardContent className="min-w-0">
                      <div className="h-[230px] w-full min-w-0">
                        {hasHydrated ? (
                          <ResponsiveContainer width="100%" height={230}>
                            <LineChart
                              data={sensitivityChartData}
                              margin={{ top: 8, right: 8, left: 0, bottom: 4 }}
                            >
                              <CartesianGrid
                                strokeDasharray="3 3"
                                stroke="#DCE5EF"
                              />
                              <XAxis
                                dataKey="label"
                                tick={{ fontSize: 11, fill: "#43556B" }}
                              />
                              <YAxis
                                tickFormatter={(v) => formatCompactVnd(Number(v))}
                                tick={{ fontSize: 11, fill: "#43556B" }}
                                width={66}
                              />
                              <Tooltip
                                formatter={(value) => [
                                  formatCurrency(Number(value), currency),
                                  "Doanh thu giả định",
                                ]}
                              />
                              <ReferenceLine
                                y={previewData.baseline.baseline_revenue_vnd}
                                stroke="#526177"
                                strokeDasharray="4 4"
                              />
                              <Line
                                type="monotone"
                                dataKey="projectedRevenue"
                                stroke={
                                  sensitivityAxis === "price"
                                    ? "#2457D6"
                                    : "#0F766E"
                                }
                                strokeWidth={2.2}
                                dot={{ r: 3 }}
                                isAnimationActive={false}
                              />
                            </LineChart>
                          </ResponsiveContainer>
                        ) : (
                          <Skeleton className="h-full w-full rounded-lg" />
                        )}
                      </div>
                    </CardContent>
                  </Card>
                </div>

                {/* 5x5 Sensitivity Matrix */}
                <Card>
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm">
                      Bảng độ nhạy kết hợp Đơn giá × Sản lượng
                    </CardTitle>
                    <CardDescription className="text-xs">
                      Mức biến động doanh thu (%) tương ứng ở từng cặp giả định
                      giá (hàng) và sản lượng (cột).
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="overflow-x-auto rounded-lg border border-border">
                      <table className="w-full border-collapse text-center text-xs tabular-nums">
                        <thead className="bg-surface-subtle text-text-secondary">
                          <tr>
                            <th scope="col" className="border-b border-border px-2 py-2 text-left">
                              Giá \ SL
                            </th>
                            {matrixVolumes.map((gv) => (
                              <th
                                key={gv}
                                scope="col"
                                className="border-b border-border px-2 py-2 whitespace-nowrap"
                              >
                                {formatSignedPercentVi(gv, 0)}
                              </th>
                            ))}
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border">
                          {matrixPrices.map((gp) => (
                            <tr key={gp}>
                              <th
                                scope="row"
                                className="bg-neutral px-2 py-2 text-left font-semibold text-on-surface whitespace-nowrap"
                              >
                                Giá {formatSignedPercentVi(gp, 0)}
                              </th>
                              {matrixVolumes.map((gv) => {
                                const cell = matrixLookup.get(`${gp}|${gv}`);
                                return (
                                  <td
                                    key={gv}
                                    className={cn(
                                      "px-2 py-2 whitespace-nowrap",
                                      getSensitivityCellTone(cell?.pct ?? null),
                                    )}
                                    title={
                                      cell
                                        ? formatCurrency(cell.rev, currency)
                                        : undefined
                                    }
                                  >
                                    {formatSignedPercentVi(cell?.pct, 1)}
                                  </td>
                                );
                              })}
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </CardContent>
                </Card>

                {/* Collapsible Model Details & Capability Boundaries */}
                <details
                  data-testid="scenarios-model-details"
                  className="group rounded-xl border border-border bg-surface text-xs text-text-secondary"
                >
                  <summary className="flex cursor-pointer list-none items-center justify-between gap-2 px-4 py-3 font-semibold text-on-surface select-none hover:bg-surface-subtle/60">
                    <span className="inline-flex items-center gap-2">
                      <Info
                        className="h-4 w-4 shrink-0 text-primary"
                        aria-hidden="true"
                      />
                      <span>Chi tiết mô hình tính toán &amp; phạm vi giả định</span>
                    </span>
                    <ChevronDown
                      className="h-4 w-4 shrink-0 text-text-muted transition-transform duration-150 group-open:rotate-180"
                      aria-hidden="true"
                    />
                  </summary>
                  <div className="space-y-3 border-t border-border p-4">
                    <p className="leading-relaxed">
                      {previewData.computation.assumption_disclosure_vi}
                    </p>
                    {(workspace?.capabilities.length ?? 0) > 0 ? (
                      <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
                        {(workspace?.capabilities ?? []).map((cap) => {
                          const isEnabled = cap.status === "ENABLED";
                          return (
                            <div
                              key={cap.scenario_type}
                              data-testid={`scenario-capability-${cap.scenario_type}`}
                              className="rounded-lg border border-border bg-neutral/60 p-3"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-1.5">
                                <span className="font-semibold text-on-surface">
                                  {cap.title_vi}
                                </span>
                                <Badge variant={isEnabled ? "success" : "neutral"}>
                                  {isEnabled ? "Đang mở" : "Tách phân hệ riêng"}
                                </Badge>
                              </div>
                              <p className="mt-1 text-[11px] leading-relaxed text-text-muted">
                                {cap.description_vi}
                              </p>
                            </div>
                          );
                        })}
                      </div>
                    ) : null}
                  </div>
                </details>

                {/* On-demand Grounded AI Explanation */}
                <Card data-testid="scenario-ai-explain-card">
                  <CardHeader className="pb-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <CardTitle className="flex items-center gap-2 text-sm">
                        <Sparkles
                          className="h-4 w-4 text-primary"
                          aria-hidden="true"
                        />
                        <span>Giải thích giả định bằng AI</span>
                      </CardTitle>
                      <Badge variant="neutral">Chỉ chạy khi bạn nhấn nút</Badge>
                    </div>
                    <CardDescription className="text-xs">
                      Diễn giải tiếng Việt có kiểm chứng đối chiếu trực tiếp với
                      số liệu vừa tính toán.
                    </CardDescription>
                  </CardHeader>
                  <CardContent className="space-y-3 text-xs">
                    {effectiveCanUseAi ? (
                      <div className="flex flex-col gap-2 sm:flex-row">
                        <input
                          type="text"
                          maxLength={240}
                          aria-label="Câu hỏi tập trung cho phần giải thích giả định"
                          placeholder="Ví dụ: Đánh giá rủi ro nếu sản lượng giảm thêm 10%?"
                          value={explainQuestion}
                          onChange={(e) => setExplainQuestion(e.target.value)}
                          className="h-9 flex-1 rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        />
                        <Button
                          type="button"
                          size="sm"
                          disabled={explainBusy}
                          onClick={() => void handleRunAiExplain()}
                          data-testid="scenarios-ai-explain-btn"
                        >
                          <Sparkles
                            className="h-3.5 w-3.5"
                            aria-hidden="true"
                          />
                          <span>
                            {explainBusy
                              ? "Đang phân tích..."
                              : "Giải thích giả định bằng AI"}
                          </span>
                        </Button>
                      </div>
                    ) : (
                      <p className="text-text-secondary">
                        Tài khoản của bạn chưa có quyền sử dụng trợ lý AI cho
                        phân tích giả định.
                      </p>
                    )}

                    {explainError ? (
                      <div
                        role="alert"
                        className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-danger-text"
                      >
                        {explainError}
                      </div>
                    ) : null}

                    {explainResult ? (
                      <div
                        data-testid="scenarios-ai-explain-result"
                        className="space-y-2 rounded-xl border border-border bg-neutral/60 p-3.5"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <Badge
                            variant={
                              explainResult.explanation.verification_status ===
                              "VERIFIED_GROUNDED"
                                ? "success"
                                : explainResult.explanation
                                      .verification_status ===
                                    "NUMERIC_MISMATCH_BLOCKED"
                                  ? "danger"
                                  : "warning"
                            }
                          >
                            {explainResult.explanation.verification_status ===
                            "VERIFIED_GROUNDED"
                              ? "Đã đối chiếu số liệu"
                              : explainResult.explanation
                                    .verification_status ===
                                  "NUMERIC_MISMATCH_BLOCKED"
                                ? "Đã chặn con số lệch nguồn"
                                : "Nhận định tham khảo"}
                          </Badge>
                          <span className="text-[11px] text-text-muted tabular-nums">
                            {formatDateTimeVi(
                              explainResult.explanation.generated_at,
                            )}
                          </span>
                        </div>
                        <p className="whitespace-pre-line leading-relaxed text-on-surface">
                          {explainResult.explanation.answer_text}
                        </p>
                        <p className="text-[11px] text-text-secondary">
                          {explainResult.explanation.verification_summary_vi} ·{" "}
                          {explainResult.disclaimer_vi}
                        </p>
                      </div>
                    ) : null}
                  </CardContent>
                </Card>

                {/* Immutable version history if a saved scenario is loaded */}
                {loadedScenario && loadedScenario.versions.length > 0 ? (
                  <Card>
                    <CardHeader className="pb-2">
                      <CardTitle className="flex items-center gap-2 text-sm">
                        <History
                          className="h-4 w-4 text-primary"
                          aria-hidden="true"
                        />
                        <span>Lịch sử phiên bản đã lưu</span>
                      </CardTitle>
                    </CardHeader>
                    <CardContent className="space-y-2 text-xs">
                      {loadedScenario.versions.map((ver) => (
                        <div
                          key={ver.version_id}
                          className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-neutral/50 px-3 py-2"
                        >
                          <div>
                            <span className="font-semibold text-on-surface">
                              Phiên bản v{ver.version_number}
                            </span>
                            {ver.change_note ? ` · ${ver.change_note}` : ""}
                            <p className="text-[11px] text-text-muted">
                              {formatDateTimeVi(ver.created_at)} · Do{" "}
                              {ver.created_by_username ?? "Hệ thống"} ·{" "}
                              <span title={ver.pinned_snapshot_id ?? undefined}>
                                {formatScenarioSnapshotBadgeVi(
                                  ver.pinned_snapshot_id,
                                  {
                                    activeSnapshotId:
                                      workspace?.filter_options
                                        .active_snapshot_id,
                                    availableSnapshots:
                                      workspace?.filter_options
                                        .available_snapshots,
                                  },
                                )}
                              </span>
                            </p>
                          </div>
                          <span className="font-semibold text-primary tabular-nums">
                            {formatCurrency(
                              ver.computation.base_case.projected_revenue_vnd,
                              currency,
                            )}
                          </span>
                        </div>
                      ))}
                    </CardContent>
                  </Card>
                ) : null}
              </>
            )}
          </div>
        </div>
      ) : null}

      {/* TAB 2: SAVED SCENARIOS & SHARING */}
      {activeTab === "saved" ? (
        <div className="space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <input
              type="search"
              aria-label="Tìm kiếm phương án đã lưu"
              placeholder="Tìm theo tên hoặc phạm vi..."
              value={savedSearch}
              onChange={(e) => setSavedSearch(e.target.value)}
              className="h-9 w-full max-w-sm rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            />
            {effectiveCanSimulate ? (
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => {
                  handleResetBuilder();
                  setActiveTab("builder");
                }}
              >
                Tạo phương án mới
              </Button>
            ) : null}
          </div>

          {filteredSavedScenarios.length === 0 ? (
            <Card>
              <CardContent className="flex flex-col items-center justify-center py-12 text-center">
                <Bookmark
                  className="h-8 w-8 text-text-muted"
                  aria-hidden="true"
                />
                <p className="mt-2 text-sm font-semibold text-on-surface">
                  Chưa có phương án nào được lưu hoặc chia sẻ tới bạn
                </p>
              </CardContent>
            </Card>
          ) : (
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              {filteredSavedScenarios.map((scen) => (
                <Card
                  key={scen.scenario_id}
                  data-testid={`saved-scenario-card-${scen.scenario_id}`}
                >
                  <CardHeader className="pb-2">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <CardTitle className="text-base">
                          {scen.scenario_name}
                        </CardTitle>
                        <CardDescription className="mt-0.5 text-xs">
                          {scen.scope_summary_vi}
                        </CardDescription>
                      </div>
                      <div className="flex flex-wrap gap-1.5">
                        <Badge variant="default">
                          v{scen.current_version}
                        </Badge>
                        {scen.is_pinned_to_overview ? (
                          <Badge variant="success">Đang ghim Tổng quan</Badge>
                        ) : null}
                        {scen.is_snapshot_stale ? (
                          <Badge variant="warning">Phiên chụp cũ</Badge>
                        ) : null}
                      </div>
                    </div>
                  </CardHeader>

                  <CardContent className="space-y-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-neutral/60 px-3 py-2 tabular-nums">
                      <span>
                        Đơn giá:{" "}
                        <strong>
                          {formatSignedPercentVi(scen.price_change_pct)}
                        </strong>{" "}
                        · SL:{" "}
                        <strong>
                          {formatSignedPercentVi(
                            scen.effective_volume_change_pct,
                          )}
                        </strong>
                      </span>
                      <span className="font-bold text-primary">
                        {formatCurrency(scen.base_projected_revenue_vnd, "VND")}{" "}
                        ({formatSignedPercentVi(scen.base_revenue_delta_pct)})
                      </span>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-text-muted">
                      <span>
                        Chủ sở hữu: {scen.owner_username ?? "Hệ thống"} ·{" "}
                        {getShareModeLabelVi(scen.share_mode)}
                      </span>
                      <span className="tabular-nums">
                        Cập nhật: {formatDateTimeVi(scen.updated_at)}
                      </span>
                    </div>

                    <div className="flex flex-wrap gap-2 pt-1">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        data-testid={`open-scenario-${scen.scenario_id}`}
                        onClick={() => {
                          setActiveTab("builder");
                          void loadScenarioIntoBuilder(scen.scenario_id);
                        }}
                      >
                        Mở xem / sửa
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        data-testid={`pin-scenario-${scen.scenario_id}`}
                        onClick={() =>
                          void handlePinOverview(
                            scen.is_pinned_to_overview
                              ? null
                              : scen.scenario_id,
                          )
                        }
                      >
                        {scen.is_pinned_to_overview ? (
                          <>
                            <PinOff
                              className="h-3.5 w-3.5"
                              aria-hidden="true"
                            />
                            <span>Bỏ ghim</span>
                          </>
                        ) : (
                          <>
                            <Pin className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Ghim Tổng quan</span>
                          </>
                        )}
                      </Button>

                      <Link
                        href={buildDashboardWithScenarioHref(scen.scenario_id)}
                        className="inline-flex items-center gap-1 rounded-lg border border-border px-2.5 py-1.5 font-medium text-primary hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <span>Xem trên Tổng quan</span>
                        <ArrowRight className="h-3 w-3" aria-hidden="true" />
                      </Link>

                      {scen.can_share && effectiveCanShare ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          data-testid={`share-scenario-${scen.scenario_id}`}
                          onClick={() => openShareModal(scen)}
                        >
                          <Share2 className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Chia sẻ</span>
                        </Button>
                      ) : null}

                      {scen.can_edit ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          className="text-danger-text hover:bg-danger-bg"
                          data-testid={`delete-scenario-${scen.scenario_id}`}
                          onClick={() => void handleDeleteScenario(scen)}
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Xóa</span>
                        </Button>
                      ) : null}
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>
      ) : null}

      {/* TAB 3: COMPARE SCENARIOS */}
      {activeTab === "compare" ? (
        <div className="space-y-4">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="text-base">
                Chọn 2 đến 4 phương án để đối chiếu
              </CardTitle>
              <CardDescription>
                So sánh doanh thu cơ sở, khoảng thuận lợi/thận trọng và mức rủi
                ro giữa các giả định được phép truy cập.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {(workspace?.scenarios.length ?? 0) < 2 ? (
                <p className="text-text-secondary">
                  Cần tối thiểu 2 phương án đã lưu để thực hiện đối chiếu.
                </p>
              ) : (
                <>
                  <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
                    {(workspace?.scenarios ?? []).map((scen) => {
                      const checked = compareIds.includes(scen.scenario_id);
                      return (
                        <label
                          key={scen.scenario_id}
                          className={cn(
                            "flex cursor-pointer items-center gap-2.5 rounded-lg border p-2.5",
                            checked
                              ? "border-primary bg-primary-soft/35"
                              : "border-border bg-surface",
                          )}
                        >
                          <input
                            type="checkbox"
                            checked={checked}
                            data-testid={`compare-check-${scen.scenario_id}`}
                            onChange={(e) => {
                              if (e.target.checked) {
                                setCompareIds((prev) =>
                                  prev.length >= 4
                                    ? prev
                                    : [...prev, scen.scenario_id],
                                );
                              } else {
                                setCompareIds((prev) =>
                                  prev.filter((id) => id !== scen.scenario_id),
                                );
                              }
                            }}
                            className="h-4 w-4 rounded border-border accent-primary"
                          />
                          <div className="min-w-0">
                            <p className="truncate font-semibold text-on-surface">
                              {scen.scenario_name} (v{scen.current_version})
                            </p>
                            <p className="text-[11px] text-text-secondary tabular-nums">
                              {formatCurrency(
                                scen.base_projected_revenue_vnd,
                                "VND",
                              )}
                            </p>
                          </div>
                        </label>
                      );
                    })}
                  </div>

                  <Button
                    type="button"
                    size="sm"
                    disabled={compareBusy || compareIds.length < 2}
                    onClick={() => void handleRunCompare()}
                    data-testid="scenarios-run-compare-btn"
                  >
                    <GitCompareArrows
                      className="h-3.5 w-3.5"
                      aria-hidden="true"
                    />
                    <span>
                      {compareBusy
                        ? "Đang đối chiếu..."
                        : `Đối chiếu (${compareIds.length}/4)`}
                    </span>
                  </Button>
                </>
              )}

              {compareError ? (
                <div
                  role="alert"
                  className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-danger-text"
                >
                  {compareError}
                </div>
              ) : null}
            </CardContent>
          </Card>

          {compareData ? (
            <Card data-testid="scenarios-compare-results">
              <CardHeader className="pb-2">
                <CardTitle className="text-base">
                  Bảng đối chiếu phương án
                </CardTitle>
                <div className="space-y-1 text-xs text-text-secondary">
                  {compareData.comparison_notes_vi.map((note) => (
                    <p key={note}>{note}</p>
                  ))}
                </div>
              </CardHeader>
              <CardContent>
                <div className="overflow-x-auto rounded-lg border border-border">
                  <table className="w-full border-collapse text-left text-xs tabular-nums">
                    <thead className="bg-surface-subtle text-text-secondary">
                      <tr>
                        <th scope="col" className="border-b border-border px-3 py-2.5">
                          Phương án
                        </th>
                        <th scope="col" className="border-b border-border px-3 py-2.5">
                          Giá / số lượng giả định
                        </th>
                        <th scope="col" className="border-b border-border px-3 py-2.5 text-right">
                          Kỳ nền
                        </th>
                        <th scope="col" className="border-b border-border px-3 py-2.5 text-right">
                          Cơ sở
                        </th>
                        <th scope="col" className="border-b border-border px-3 py-2.5 text-right">
                          Thuận lợi
                        </th>
                        <th scope="col" className="border-b border-border px-3 py-2.5 text-right">
                          Thận trọng
                        </th>
                        <th scope="col" className="border-b border-border px-3 py-2.5 text-right">
                          Hòa vốn SL
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border bg-surface">
                      {compareData.items.map((item) => {
                        const isBest =
                          item.scenario.scenario_id ===
                          compareData.highest_base_revenue_scenario_id;
                        const isLowRisk =
                          item.scenario.scenario_id ===
                          compareData.lowest_downside_risk_scenario_id;
                        return (
                          <tr key={item.scenario.scenario_id}>
                            <td className="px-3 py-2.5 font-semibold text-on-surface">
                              <div>{item.scenario.scenario_name}</div>
                              <div className="mt-1 flex flex-wrap gap-1">
                                {isBest ? (
                                  <Badge variant="success">
                                    Doanh thu cơ sở cao nhất
                                  </Badge>
                                ) : null}
                                {isLowRisk ? (
                                  <Badge variant="default">
                                    Đáy thận trọng tốt nhất
                                  </Badge>
                                ) : null}
                              </div>
                            </td>
                            <td className="px-3 py-2.5 whitespace-nowrap">
                              {formatSignedPercentVi(
                                Number(item.assumptions.price_change_pct),
                              )}{" "}
                              /{" "}
                              {formatSignedPercentVi(
                                item.computation.effective_volume_change_pct,
                              )}
                            </td>
                            <td className="px-3 py-2.5 text-right whitespace-nowrap">
                              {formatCurrency(
                                item.baseline.baseline_revenue_vnd,
                                "VND",
                              )}
                            </td>
                            <td className="px-3 py-2.5 text-right font-semibold text-primary whitespace-nowrap">
                              {formatCurrency(
                                item.computation.base_case
                                  .projected_revenue_vnd,
                                "VND",
                              )}
                            </td>
                            <td className="px-3 py-2.5 text-right text-success-text whitespace-nowrap">
                              {formatCurrency(
                                item.computation.best_case
                                  .projected_revenue_vnd,
                                "VND",
                              )}
                            </td>
                            <td className="px-3 py-2.5 text-right text-warning-text whitespace-nowrap">
                              {formatCurrency(
                                item.computation.worst_case
                                  .projected_revenue_vnd,
                                "VND",
                              )}
                            </td>
                            <td className="px-3 py-2.5 text-right whitespace-nowrap">
                              {formatSignedPercentVi(
                                item.computation.break_even_volume_change_pct,
                              )}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          ) : null}
        </div>
      ) : null}

      {/* Share ACL Modal */}
      {shareTarget ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-labelledby="share-scenario-dialog-title"
          className="fixed inset-0 z-50 flex items-center justify-center bg-navy-900/50 p-4"
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              setShareTarget(null);
            }
          }}
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) {
              setShareTarget(null);
            }
          }}
        >
          <Card className="w-full max-w-md shadow-xl">
            <CardHeader>
              <CardTitle id="share-scenario-dialog-title" className="text-base">
                Chia sẻ phương án: {shareTarget.scenario_name}
              </CardTitle>
              <CardDescription className="text-xs">
                Người nhận vẫn được kiểm tra đồng thời phạm vi chi nhánh trước
                khi xem số liệu.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              <div className="space-y-2">
                {(["PRIVATE", "ROLES", "USERS"] as const).map((m) => (
                  <label
                    key={m}
                    className="flex cursor-pointer items-center gap-2 rounded-lg border border-border p-2.5"
                  >
                    <input
                      type="radio"
                      name="shareMode"
                      checked={shareMode === m}
                      onChange={() => setShareMode(m)}
                      className="accent-primary"
                    />
                    <span className="font-medium text-on-surface">
                      {getShareModeLabelVi(m)}
                    </span>
                  </label>
                ))}
              </div>

              {shareMode === "ROLES" ? (
                <div className="space-y-1.5 rounded-lg border border-border bg-neutral/60 p-3">
                  {(["manager", "analyst", "viewer"] as const).map((role) => (
                    <label
                      key={role}
                      className="flex cursor-pointer items-center gap-2"
                    >
                      <input
                        type="checkbox"
                        checked={shareRoles.includes(role)}
                        data-testid={`share-role-${role}`}
                        onChange={(e) => {
                          if (e.target.checked) {
                            setShareRoles((prev) => [...prev, role]);
                          } else {
                            setShareRoles((prev) =>
                              prev.filter((r) => r !== role),
                            );
                          }
                        }}
                        className="accent-primary"
                      />
                      <span>{SHARE_ROLE_LABELS[role]}</span>
                    </label>
                  ))}
                </div>
              ) : null}

              {shareMode === "USERS" ? (
                <div className="max-h-40 space-y-1.5 overflow-y-auto rounded-lg border border-border bg-neutral/60 p-3">
                  {(workspace?.share_recipients ?? []).map((u) => (
                    <label
                      key={u.user_id}
                      className="flex cursor-pointer items-center gap-2"
                    >
                      <input
                        type="checkbox"
                        checked={shareUserIds.includes(u.user_id)}
                        onChange={(e) => {
                          if (e.target.checked) {
                            setShareUserIds((prev) => [...prev, u.user_id]);
                          } else {
                            setShareUserIds((prev) =>
                              prev.filter((id) => id !== u.user_id),
                            );
                          }
                        }}
                        className="accent-primary"
                      />
                      <span>
                        {u.display_name} ({SHARE_ROLE_LABELS[u.role]})
                      </span>
                    </label>
                  ))}
                </div>
              ) : null}

              <div className="flex justify-end gap-2 pt-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => setShareTarget(null)}
                >
                  Hủy
                </Button>
                <Button
                  type="button"
                  size="sm"
                  disabled={shareBusy}
                  onClick={() => void handleSaveShare()}
                  data-testid="share-scenario-save-btn"
                >
                  {shareBusy ? "Đang lưu..." : "Lưu phân quyền"}
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
