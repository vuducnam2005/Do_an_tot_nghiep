"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  FileCheck2,
  GitCompareArrows,
  History,
  Info,
  Layers,
  Pin,
  Play,
  Plus,
  RefreshCw,
  Save,
  Share2,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  DEFAULT_MONTE_CARLO_ASSUMPTIONS,
  DEFAULT_OPTIMIZATION_ASSUMPTIONS,
  formatScenarioSnapshotBadgeVi,
  getCostProvenanceMetaVi,
  getDistributionFamilyLabelVi,
  getFeasibilityMetaVi,
  getRiskAversionLabelVi,
  getShareModeLabelVi,
  getSimulationAuditEventLabelVi,
  getSimulationObjectiveLabelVi,
  getStudyKindLabelVi,
  normalizeObjectiveWeightsPct,
  type ScenarioWorkspaceTab,
} from "@/components/scenarios/scenario-helpers";
import { CostHiddenNotice } from "@/components/finance/cost-hidden-notice";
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
  compareSimulationStudies,
  createSimulationStudy,
  deleteSimulationStudy,
  explainSimulationGrounded,
  fetchSimulationStudyDetail,
  fetchSimulationWorkspace,
  previewMonteCarloSimulation,
  previewStockBudgetOptimization,
  proposeDecisionFromSimulationStudy,
  shareSimulationStudy,
  updateSimulationStudy,
} from "@/lib/api/client";
import {
  formatCompactVnd,
  formatCurrency,
  formatDateTimeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { UserRole } from "@/types/auth";
import type {
  ScenarioFilterOptions,
  ScenarioScopeFilters,
  ScenarioShareMode,
} from "@/types/scenarios";
import type {
  DistributionFamily,
  MonteCarloAssumptionsInput,
  MonteCarloPreviewResponse,
  OptimizationAssumptionsInput,
  OptimizationDeclaredOverrideItem,
  OptimizationPreviewResponse,
  ProposeSimulationDecisionResponse,
  RiskAversionProfile,
  SimulationComparisonResponse,
  SimulationExplainResponse,
  SimulationHorizonDays,
  SimulationObjectiveMetric,
  SimulationStudyDetailResponse,
  SimulationStudySummaryItem,
  SimulationWorkspaceResponse,
} from "@/types/simulation";

export interface SimulationOptimizationPanelsProps {
  activeTab: Extract<
    ScenarioWorkspaceTab,
    "monte_carlo" | "optimization" | "risk_compare"
  >;
  onSwitchTab: (tab: ScenarioWorkspaceTab) => void;
  initialStudyId: string | null;
  initialFilters: ScenarioScopeFilters;
  filterOptions: ScenarioFilterOptions | null;
  canSimulate: boolean;
  canShare: boolean;
  canPropose: boolean;
  canUseAi: boolean;
  canViewCost: boolean;
}

const ROLE_LABELS_VI: Record<UserRole, string> = {
  admin: "Quản trị hệ thống",
  branch_manager: "Quản lý chi nhánh",
  branch_staff: "Nhân viên chi nhánh",
  manager: "Quản lý vận hành chuỗi",
  analyst: "Chuyên viên phân tích",
  viewer: "Người xem báo cáo",
};

function formatOutcomeByUnit(value: number, unitCode: "VND" | "PCT"): string {
  if (unitCode === "PCT") {
    return `${value.toLocaleString("vi-VN", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    })}%`;
  }
  return formatCurrency(Math.round(value), "VND");
}

function formatCompactOutcome(value: number, unitCode: "VND" | "PCT"): string {
  if (unitCode === "PCT") {
    return `${value.toFixed(1)}%`;
  }
  return formatCompactVnd(Math.round(value));
}

export function SimulationOptimizationPanels({
  activeTab,
  onSwitchTab,
  initialStudyId,
  initialFilters,
  filterOptions,
  canSimulate,
  canShare,
  canPropose,
  canUseAi,
  canViewCost,
}: SimulationOptimizationPanelsProps) {
  const [simWs, setSimWs] = useState<SimulationWorkspaceResponse | null>(null);
  const [wsLoading, setWsLoading] = useState(true);
  const [wsError, setWsError] = useState("");

  const [filters, setFilters] = useState<ScenarioScopeFilters>(initialFilters);
  const [mcAssumptions, setMcAssumptions] = useState<MonteCarloAssumptionsInput>(
    DEFAULT_MONTE_CARLO_ASSUMPTIONS,
  );
  const [optAssumptions, setOptAssumptions] =
    useState<OptimizationAssumptionsInput>(DEFAULT_OPTIMIZATION_ASSUMPTIONS);

  const [mcPreview, setMcPreview] = useState<MonteCarloPreviewResponse | null>(
    null,
  );
  const [mcLoading, setMcLoading] = useState(false);
  const [mcError, setMcError] = useState("");

  const [optPreview, setOptPreview] =
    useState<OptimizationPreviewResponse | null>(null);
  const [optLoading, setOptLoading] = useState(false);
  const [optError, setOptError] = useState("");

  const [loadedStudy, setLoadedStudy] =
    useState<SimulationStudyDetailResponse | null>(null);
  const [saveTitle, setSaveTitle] = useState("");
  const [saveDescription, setSaveDescription] = useState("");
  const [changeNote, setChangeNote] = useState("");
  const [pinOnSave, setPinOnSave] = useState(false);
  const [saveBusy, setSaveBusy] = useState(false);
  const [feedbackMsg, setFeedbackMsg] = useState("");
  const [feedbackErr, setFeedbackErr] = useState("");

  // Declared override draft form for Optimization
  const [ovProductId, setOvProductId] = useState("");
  const [ovUnitCost, setOvUnitCost] = useState("");
  const [ovLeadDays, setOvLeadDays] = useState("3");
  const [ovMoq, setOvMoq] = useState("10");
  const [ovMult, setOvMult] = useState("5");
  const ovCostInputRef = useRef<HTMLInputElement | null>(null);

  // Proposal handoff state
  const [proposeBusy, setProposeBusy] = useState(false);
  const [proposalOutcome, setProposalOutcome] =
    useState<ProposeSimulationDecisionResponse | null>(null);

  // Grounded AI Explain state (strictly on-demand)
  const [explainQuestion, setExplainQuestion] = useState("");
  const [explainBusy, setExplainBusy] = useState(false);
  const [explainResult, setExplainResult] =
    useState<SimulationExplainResponse | null>(null);
  const [explainError, setExplainError] = useState("");

  // Risk-Adjusted Comparison state
  const [selectedStudyIds, setSelectedStudyIds] = useState<string[]>([]);
  const [compareProfile, setCompareProfile] =
    useState<RiskAversionProfile>("BALANCED");
  const [compareTitle, setCompareTitle] = useState(
    "Bảng đối chiếu phương án điều chỉnh rủi ro",
  );
  const [compareBusy, setCompareBusy] = useState(false);
  const [compareError, setCompareError] = useState("");
  const [compareResult, setCompareResult] =
    useState<SimulationComparisonResponse | null>(null);

  // Share modal
  const [shareStudyTarget, setShareStudyTarget] =
    useState<SimulationStudySummaryItem | null>(null);
  const [shareMode, setShareMode] = useState<ScenarioShareMode>("PRIVATE");
  const [shareRoles, setShareRoles] = useState<UserRole[]>([]);
  const [shareUsers, setShareUsers] = useState<number[]>([]);
  const [shareBusy, setShareBusy] = useState(false);

  const initRef = useRef(false);

  const reloadSimWorkspace = useCallback(async () => {
    setWsLoading(true);
    setWsError("");
    try {
      const data = await fetchSimulationWorkspace();
      setSimWs(data);
      return data;
    } catch (err) {
      setWsError(
        formatUserFacingError(
          err,
          "Không thể tải không gian mô phỏng rủi ro và tối ưu ngân sách.",
        ),
      );
      return null;
    } finally {
      setWsLoading(false);
    }
  }, []);

  const runMcPreview = useCallback(
    async (
      nextFilters: ScenarioScopeFilters,
      nextAssumptions: MonteCarloAssumptionsInput,
    ) => {
      if (!canSimulate) return;
      setMcLoading(true);
      setMcError("");
      try {
        const res = await previewMonteCarloSimulation({
          filters: nextFilters,
          assumptions: nextAssumptions,
        });
        setMcPreview(res);
      } catch (err) {
        setMcError(
          formatUserFacingError(
            err,
            "Không thể chạy mô phỏng rủi ro với bộ tham số hiện tại.",
          ),
        );
      } finally {
        setMcLoading(false);
      }
    },
    [canSimulate],
  );

  const runOptPreview = useCallback(
    async (
      nextFilters: ScenarioScopeFilters,
      nextAssumptions: OptimizationAssumptionsInput,
    ) => {
      if (!canSimulate) return;
      setOptLoading(true);
      setOptError("");
      try {
        const res = await previewStockBudgetOptimization({
          filters: nextFilters,
          assumptions: nextAssumptions,
        });
        setOptPreview(res);
      } catch (err) {
        setOptError(
          formatUserFacingError(
            err,
            "Không thể giải bài toán tối ưu ngân sách với ràng buộc hiện tại.",
          ),
        );
      } finally {
        setOptLoading(false);
      }
    },
    [canSimulate],
  );

  const loadSavedStudy = useCallback(
    async (
      studyId: string,
      options?: {
        preserveFeedback?: boolean;
        preserveFormInputs?: boolean;
      },
    ) => {
      if (!options?.preserveFeedback) {
        setFeedbackErr("");
        setFeedbackMsg("");
        setProposalOutcome(null);
      }
      try {
        const detail = await fetchSimulationStudyDetail(studyId);
        setLoadedStudy(detail);
        if (options?.preserveFormInputs) {
          return;
        }
        setSaveTitle(detail.study.title);
        setSaveDescription(detail.study.description ?? "");
        setPinOnSave(detail.study.is_pinned_to_overview);
        setFilters(detail.active_version.filters);
        setExplainError("");
        setExplainResult(
          detail.active_version.ai_explanation
            ? {
                study_id: detail.study.study_id,
                comparison_id: null,
                persisted: true,
                explanation: detail.active_version.ai_explanation,
                disclaimer_vi:
                  "Diễn giải đã đối chiếu khớp số liệu hồ sơ và lưu kèm phiên bản hiện hành.",
              }
            : null,
        );
        if (detail.study.study_kind === "MONTE_CARLO_SCENARIO") {
          if (detail.active_version.monte_carlo_assumptions) {
            setMcAssumptions(detail.active_version.monte_carlo_assumptions);
          }
          setMcPreview({
            study_kind: "MONTE_CARLO_SCENARIO",
            pinned_snapshot_id: detail.active_version.pinned_snapshot_id,
            pinned_gold_run_id: null,
            pinned_source_fingerprint: null,
            data_classification: "DEMO_SYNTHETIC_DATA",
            scope_summary_vi: detail.study.scope_summary_vi,
            filters: detail.active_version.filters,
            assumptions:
              detail.active_version.monte_carlo_assumptions ??
              DEFAULT_MONTE_CARLO_ASSUMPTIONS,
            actual_baseline: detail.active_version.actual_baseline,
            simulated_risk: detail.active_version.simulated_risk,
            histogram_bins: detail.active_version.histogram_bins,
            tornado_sensitivity: detail.active_version.tornado_sensitivity,
            constraint_verification:
              detail.active_version.constraint_verification,
            auto_execution_enabled: false,
            operational_write_executed: false,
          });
          onSwitchTab("monte_carlo");
        } else {
          if (detail.active_version.optimization_assumptions) {
            setOptAssumptions(detail.active_version.optimization_assumptions);
          }
          setOptPreview({
            study_kind: "STOCK_BUDGET_OPTIMIZATION",
            pinned_snapshot_id: detail.active_version.pinned_snapshot_id,
            pinned_gold_run_id: null,
            pinned_source_fingerprint: null,
            data_classification: "DEMO_SYNTHETIC_DATA",
            scope_summary_vi: detail.study.scope_summary_vi,
            filters: detail.active_version.filters,
            assumptions:
              detail.active_version.optimization_assumptions ??
              DEFAULT_OPTIMIZATION_ASSUMPTIONS,
            actual_baseline: detail.active_version.actual_baseline,
            simulated_risk: detail.active_version.simulated_risk,
            histogram_bins: detail.active_version.histogram_bins,
            tornado_sensitivity: detail.active_version.tornado_sensitivity,
            constraint_verification:
              detail.active_version.constraint_verification,
            policy_benchmarks: detail.active_version.policy_benchmarks,
            allocation_lines: detail.active_version.allocation_lines,
            recommended_policy_code:
              detail.active_version.policy_benchmarks.find(
                (b) => b.is_recommended,
              )?.policy_code ?? "DO_NOTHING_BASELINE",
            auto_execution_enabled: false,
            operational_write_executed: false,
          });
          onSwitchTab("optimization");
        }
      } catch (err) {
        setFeedbackErr(
          formatUserFacingError(err, "Không thể mở phương án đã lưu."),
        );
      }
    },
    [onSwitchTab],
  );

  useEffect(() => {
    if (initRef.current) return;
    initRef.current = true;
    void (async () => {
      const ws = await reloadSimWorkspace();
      if (!ws) return;
      if (initialStudyId) {
        await loadSavedStudy(initialStudyId);
        return;
      }
      if (ws.can_simulate) {
        await Promise.all([
          runMcPreview(initialFilters, DEFAULT_MONTE_CARLO_ASSUMPTIONS),
          runOptPreview(initialFilters, DEFAULT_OPTIMIZATION_ASSUMPTIONS),
        ]);
      } else if (ws.studies.length > 0) {
        await loadSavedStudy(ws.studies[0].study_id);
      }
      if (ws.studies.length >= 2) {
        setSelectedStudyIds(ws.studies.slice(0, 2).map((s) => s.study_id));
      }
      if (ws.saved_comparisons.length > 0) {
        setCompareResult(ws.saved_comparisons[0]);
      }
    })();
  }, [
    initialFilters,
    initialStudyId,
    loadSavedStudy,
    reloadSimWorkspace,
    runMcPreview,
    runOptPreview,
  ]);

  const effectiveCanSimulate = simWs?.can_simulate ?? canSimulate;
  const effectiveCanShare = simWs?.can_share ?? canShare;
  const effectiveCanPropose = simWs?.can_propose_decision ?? canPropose;
  const effectiveCanUseAi = simWs?.can_use_ai_explain ?? canUseAi;

  const missingCandidates = useMemo(() => {
    const fromPreview = (optPreview?.allocation_lines ?? [])
      .filter((ln) => ln.eligibility_status === "EXCLUDED_MISSING_INPUTS")
      .map((ln) => ({
        external_product_id: ln.external_product_id,
        product_name: ln.product_name,
        location_id: ln.location_id,
        location_name: ln.location_name,
      }));
    if (fromPreview.length > 0) {
      return fromPreview;
    }
    return (simWs?.candidates_readiness ?? [])
      .filter((c) => !c.ready_without_override)
      .filter(
        (c) =>
          (!filters.location_id || c.location_id === filters.location_id) &&
          (!filters.category || c.category === filters.category) &&
          (!filters.product_id || c.external_product_id === filters.product_id),
      )
      .map((c) => ({
        external_product_id: c.external_product_id,
        product_name: c.product_name,
        location_id: c.location_id,
        location_name: c.location_name,
      }));
  }, [
    optPreview?.allocation_lines,
    simWs?.candidates_readiness,
    filters.location_id,
    filters.category,
    filters.product_id,
  ]);

  const normalizedWeights = useMemo(
    () =>
      normalizeObjectiveWeightsPct(
        optAssumptions.weight_expected_profit,
        optAssumptions.weight_service_fill,
        optAssumptions.weight_downside_risk,
      ),
    [
      optAssumptions.weight_expected_profit,
      optAssumptions.weight_service_fill,
      optAssumptions.weight_downside_risk,
    ],
  );

  const handleSaveStudy = async (
    kind: "MONTE_CARLO_SCENARIO" | "STOCK_BUDGET_OPTIMIZATION",
    asNewVersion: boolean,
    rebindToActiveSnapshot = false,
  ) => {
    if (!saveTitle.trim() || saveTitle.trim().length < 2) {
      setFeedbackErr("Vui lòng nhập tên phương án dài ít nhất 2 ký tự.");
      return;
    }
    setSaveBusy(true);
    setFeedbackErr("");
    setFeedbackMsg("");
    setProposalOutcome(null);
    try {
      let saved: SimulationStudyDetailResponse;
      if (asNewVersion && loadedStudy && loadedStudy.study.study_kind === kind) {
        saved = await updateSimulationStudy(loadedStudy.study.study_id, {
          title: saveTitle.trim(),
          description: saveDescription.trim() || null,
          filters,
          monte_carlo_assumptions:
            kind === "MONTE_CARLO_SCENARIO" ? mcAssumptions : null,
          optimization_assumptions:
            kind === "STOCK_BUDGET_OPTIMIZATION" ? optAssumptions : null,
          pin_to_overview: pinOnSave,
          rebind_to_active_snapshot: rebindToActiveSnapshot,
          change_note:
            changeNote.trim() ||
            (rebindToActiveSnapshot
              ? "Đồng bộ lại phương án theo phiên chụp dữ liệu mới nhất"
              : null),
        });
      } else {
        saved = await createSimulationStudy({
          title: saveTitle.trim(),
          description: saveDescription.trim() || null,
          study_kind: kind,
          filters,
          monte_carlo_assumptions:
            kind === "MONTE_CARLO_SCENARIO" ? mcAssumptions : null,
          optimization_assumptions:
            kind === "STOCK_BUDGET_OPTIMIZATION" ? optAssumptions : null,
          pin_to_overview: pinOnSave,
          change_note: changeNote.trim() || null,
        });
      }
      setLoadedStudy(saved);
      setSimWs((prev) =>
        prev
          ? {
              ...prev,
              studies: [
                saved.study,
                ...prev.studies.filter(
                  (s) => s.study_id !== saved.study.study_id,
                ),
              ],
            }
          : prev,
      );
      setChangeNote("");
      setFeedbackMsg(
        `Đã lưu phương án "${saved.study.title}" (${saved.study.study_code}, phiên bản v${saved.study.current_version}).`,
      );
      await reloadSimWorkspace();
    } catch (err) {
      setFeedbackErr(
        formatUserFacingError(err, "Không thể lưu phương án vào hồ sơ."),
      );
    } finally {
      setSaveBusy(false);
    }
  };

  const handleProposeDecision = async (studyId: string) => {
    setProposeBusy(true);
    setFeedbackErr("");
    setFeedbackMsg("");
    try {
      const res = await proposeDecisionFromSimulationStudy(studyId, {
        submit_immediately: true,
        idempotency_key: `ui_prop_${studyId}_v${loadedStudy?.study.current_version ?? 1}`,
      });
      setProposalOutcome(res);
      setFeedbackMsg(res.message_vi);
      await loadSavedStudy(studyId, {
        preserveFeedback: true,
        preserveFormInputs: true,
      });
      await reloadSimWorkspace();
    } catch (err) {
      setFeedbackErr(
        formatUserFacingError(
          err,
          "Không thể chuyển phương án thành đề xuất quyết định.",
        ),
      );
    } finally {
      setProposeBusy(false);
    }
  };

  const handleExplain = async (target: {
    studyId?: string;
    comparisonId?: string;
  }) => {
    setExplainBusy(true);
    setExplainError("");
    try {
      const res = await explainSimulationGrounded({
        study_id: target.studyId ?? null,
        comparison_id: target.comparisonId ?? null,
        focus_question: explainQuestion.trim() || null,
      });
      setExplainResult(res);
    } catch (err) {
      setExplainError(
        formatUserFacingError(
          err,
          "Chưa thể tạo diễn giải có kiểm chứng lúc này.",
        ),
      );
    } finally {
      setExplainBusy(false);
    }
  };

  const handleRunComparison = async (persist: boolean) => {
    if (selectedStudyIds.length < 2 || selectedStudyIds.length > 4) {
      setCompareError("Vui lòng chọn từ 2 đến 4 phương án đã lưu để đối chiếu.");
      return;
    }
    setCompareBusy(true);
    setCompareError("");
    setProposalOutcome(null);
    setExplainError("");
    try {
      const res = await compareSimulationStudies({
        study_ids: selectedStudyIds,
        risk_aversion_profile: compareProfile,
        save_comparison: persist,
        comparison_title: compareTitle.trim() || null,
      });
      setCompareResult(res);
      setExplainResult(
        res.ai_explanation && res.comparison_id
          ? {
              study_id: null,
              comparison_id: res.comparison_id,
              persisted: true,
              explanation: res.ai_explanation,
              disclaimer_vi:
                "Diễn giải đã đối chiếu khớp số liệu bảng so sánh và lưu kèm hồ sơ.",
            }
          : null,
      );
      if (persist) {
        setFeedbackMsg("Đã lưu bảng đối chiếu điều chỉnh rủi ro vào hồ sơ.");
        await reloadSimWorkspace();
      }
    } catch (err) {
      setCompareError(
        formatUserFacingError(
          err,
          "Không thể chạy đối chiếu điều chỉnh rủi ro.",
        ),
      );
    } finally {
      setCompareBusy(false);
    }
  };

  const handleDeleteStudy = async (studyId: string) => {
    setFeedbackErr("");
    setProposalOutcome(null);
    try {
      await deleteSimulationStudy(studyId);
      if (loadedStudy?.study.study_id === studyId) {
        setLoadedStudy(null);
      }
      setSelectedStudyIds((prev) => prev.filter((x) => x !== studyId));
      setFeedbackMsg("Đã lưu trữ phương án khỏi danh sách đang hoạt động.");
      await reloadSimWorkspace();
    } catch (err) {
      setFeedbackErr(
        formatUserFacingError(err, "Không thể lưu trữ phương án này."),
      );
    }
  };

  const handleSaveShare = async () => {
    if (!shareStudyTarget) return;
    setShareBusy(true);
    try {
      await shareSimulationStudy(shareStudyTarget.study_id, {
        share_mode: shareMode,
        shared_roles: shareMode === "ROLES" ? shareRoles : [],
        shared_user_ids: shareMode === "USERS" ? shareUsers : [],
      });
      setShareStudyTarget(null);
      setFeedbackMsg("Đã cập nhật quyền chia sẻ phương án.");
      await reloadSimWorkspace();
    } catch (err) {
      setFeedbackErr(
        formatUserFacingError(err, "Không thể cập nhật quyền chia sẻ."),
      );
    } finally {
      setShareBusy(false);
    }
  };

  const addDeclaredOverride = () => {
    const pid = ovProductId.trim();
    const costNum = Number(ovUnitCost);
    const leadNum = Number(ovLeadDays);
    if (!pid || !Number.isFinite(costNum) || costNum <= 0) {
      setFeedbackErr(
        "Vui lòng chọn mã sản phẩm và nhập đơn giá vốn giả định lớn hơn 0 ₫.",
      );
      return;
    }
    const item: OptimizationDeclaredOverrideItem = {
      location_id: filters.location_id || null,
      external_product_id: pid,
      declared_unit_cost_vnd: Math.round(costNum),
      declared_lead_time_days:
        Number.isFinite(leadNum) && leadNum >= 0 ? Math.round(leadNum) : 3,
      declared_moq_units: Math.max(1, Math.round(Number(ovMoq) || 1)),
      declared_order_multiple_units: Math.max(
        1,
        Math.round(Number(ovMult) || 1),
      ),
    };
    const nextOverrides = [
      ...optAssumptions.declared_overrides.filter(
        (x) =>
          !(
            x.external_product_id === item.external_product_id &&
            (x.location_id || null) === (item.location_id || null)
          ),
      ),
      item,
    ];
    const next = { ...optAssumptions, declared_overrides: nextOverrides };
    setOptAssumptions(next);
    setOvProductId("");
    setOvUnitCost("");
    setFeedbackErr("");
    if (effectiveCanSimulate) {
      void runOptPreview(filters, next);
    }
  };

  if (wsLoading && !simWs) {
    return (
      <div className="space-y-4">
        <Skeleton className="h-28 w-full rounded-2xl" />
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
          <Skeleton className="h-[440px] rounded-2xl lg:col-span-5" />
          <Skeleton className="h-[440px] rounded-2xl lg:col-span-7" />
        </div>
      </div>
    );
  }

  return (
    <div className="min-w-0 space-y-4">
      {/* Slim non-execution & Actual vs Simulated governance strip */}
      <div
        data-testid="sim66-separation-governance-banner"
        className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-primary/25 bg-primary-soft/25 px-3.5 py-2 text-xs text-on-surface"
      >
        <div className="flex items-center gap-2">
          <ShieldCheck
            className="h-4 w-4 shrink-0 text-primary"
            aria-hidden="true"
          />
          <p className="text-text-secondary">
            <strong className="font-semibold text-on-surface">
              Tách biệt Thực tế &amp; Mô phỏng:
            </strong>{" "}
            Số liệu kỳ nền giữ cố định; phương án khả thi chỉ tạo{" "}
            <strong>Đề xuất chờ phê duyệt</strong>, không tự phát sinh đơn mua hay điều chuyển kho.
          </p>
        </div>
        <Link
          href="/decisions?tab=proposals"
          className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-border bg-surface px-2.5 py-1 font-semibold text-primary whitespace-nowrap hover:bg-surface-subtle"
        >
          <span>Hàng đợi phê duyệt</span>
          <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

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
            onClick={() => void reloadSimWorkspace()}
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Thử lại</span>
          </Button>
        </div>
      ) : null}

      {feedbackMsg ? (
        <div
          role="status"
          data-testid="sim66-feedback-success"
          className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-success-border bg-success-bg px-4 py-2.5 text-xs font-medium text-success-text"
        >
          <div className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
            <span>{feedbackMsg}</span>
          </div>
          {proposalOutcome ? (
            <div className="flex flex-wrap items-center gap-2">
              <Link
                href={proposalOutcome.proposal_href}
                data-testid="sim66-opt-linked-proposal-link"
                className="inline-flex items-center gap-1 rounded-lg bg-primary px-3 py-1 text-xs font-semibold text-on-primary hover:bg-primary-hover"
              >
                <span>Mở đề xuất {proposalOutcome.proposal_code}</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
              <Link
                href={proposalOutcome.outcome_href}
                className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface px-2.5 py-1 text-xs font-semibold text-primary hover:bg-surface-subtle"
              >
                <span>Theo dõi kết quả</span>
              </Link>
            </div>
          ) : null}
        </div>
      ) : null}

      {feedbackErr ? (
        <div
          role="alert"
          data-testid="sim66-feedback-error"
          className="flex items-center gap-2 rounded-xl border border-danger-border bg-danger-bg px-4 py-2.5 text-xs font-medium text-danger-text"
        >
          <AlertTriangle className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span>{feedbackErr}</span>
        </div>
      ) : null}

      {/* Shared Scope Filter Strip for Monte Carlo & Optimization */}
      {activeTab !== "risk_compare" ? (
        <Card className="min-w-0 overflow-hidden">
          <CardContent className="grid grid-cols-1 gap-2.5 p-3.5 sm:grid-cols-2 lg:grid-cols-5">
            <label className="space-y-1 text-xs">
              <span className="font-medium text-text-secondary">Chi nhánh</span>
              <select
                value={filters.location_id ?? ""}
                disabled={!effectiveCanSimulate}
                onChange={(e) =>
                  setFilters((prev) => ({
                    ...prev,
                    location_id: e.target.value || null,
                  }))
                }
                data-testid="sim66-scope-location-select"
                className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <option value="">Toàn hệ thống được cấp quyền</option>
                {(filterOptions?.locations ?? []).map((loc) => (
                  <option key={loc.location_id} value={loc.location_id}>
                    {loc.location_name}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-xs">
              <span className="font-medium text-text-secondary">Ngành hàng</span>
              <select
                value={filters.category ?? ""}
                disabled={!effectiveCanSimulate}
                onChange={(e) =>
                  setFilters((prev) => ({
                    ...prev,
                    category: e.target.value || null,
                  }))
                }
                className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <option value="">Tất cả ngành hàng</option>
                {(filterOptions?.categories ?? []).map((cat) => (
                  <option key={cat} value={cat}>
                    {cat}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-xs">
              <span className="font-medium text-text-secondary">
                Mã sản phẩm
              </span>
              <select
                value={filters.product_id ?? ""}
                disabled={!effectiveCanSimulate}
                onChange={(e) =>
                  setFilters((prev) => ({
                    ...prev,
                    product_id: e.target.value || null,
                  }))
                }
                className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <option value="">Tất cả mặt hàng</option>
                {(filterOptions?.products ?? []).slice(0, 80).map((p) => (
                  <option key={p.product_id} value={p.product_id}>
                    {p.product_name}
                  </option>
                ))}
              </select>
            </label>

            <label className="space-y-1 text-xs">
              <span className="font-medium text-text-secondary">Từ ngày</span>
              <input
                type="date"
                value={filters.start_date ?? ""}
                disabled={!effectiveCanSimulate}
                onChange={(e) =>
                  setFilters((prev) => ({
                    ...prev,
                    start_date: e.target.value || null,
                  }))
                }
                className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
            </label>

            <label className="space-y-1 text-xs">
              <span className="font-medium text-text-secondary">Đến ngày</span>
              <input
                type="date"
                value={filters.end_date ?? ""}
                disabled={!effectiveCanSimulate}
                onChange={(e) =>
                  setFilters((prev) => ({
                    ...prev,
                    end_date: e.target.value || null,
                  }))
                }
                className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              />
            </label>
          </CardContent>
        </Card>
      ) : null}

      {canViewCost ? null : (
        <CostHiddenNotice hidden="giá vốn và lợi nhuận" />
      )}
      {(simWs?.cost_restricted_studies_count ?? 0) > 0 ? (
        <p
          role="note"
          data-testid="sim66-cost-restricted-notice"
          className="rounded-xl border border-border bg-surface px-3 py-2.5 text-sm text-text-secondary"
        >
          Có {simWs?.cost_restricted_studies_count} phương án tính theo lợi nhuận
          được chia sẻ nhưng không hiển thị vì cần quyền xem giá vốn.
        </p>
      ) : null}

      {/* ================================================================== */}
      {/* TAB 1: MONTE CARLO SCENARIO RISK SIMULATION                        */}
      {/* ================================================================== */}
      {activeTab === "monte_carlo" ? (
        <div
          className="grid grid-cols-1 gap-6 lg:grid-cols-12"
          data-testid="sim66-monte-carlo-panel"
        >
          {/* Left Configuration Column */}
          <div className="min-w-0 space-y-4 lg:col-span-5">
            <Card className="min-w-0 overflow-hidden">
              <CardHeader className="pb-3">
                <CardTitle className="text-base">
                  Tham số phân phối xác suất &amp; Tương quan
                </CardTitle>
                <CardDescription className="text-xs">
                  Khai báo tường minh phân phối, độ biến động, ma trận tương
                  quan và hạt giống tất định để tái lập chính xác 100% kết quả.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label className="space-y-1">
                    <span className="font-medium text-text-secondary">
                      Chỉ tiêu mục tiêu
                    </span>
                    <select
                      value={mcAssumptions.objective_metric}
                      disabled={!effectiveCanSimulate}
                      data-testid="sim66-mc-objective-select"
                      onChange={(e) =>
                        setMcAssumptions((prev) => ({
                          ...prev,
                          objective_metric:
                            e.target.value as SimulationObjectiveMetric,
                        }))
                      }
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs text-on-surface"
                    >
                      <option value="REVENUE_VND">Doanh thu thuần (₫)</option>
                      <option value="GROSS_PROFIT_VND">
                        Lợi nhuận gộp vận hành (₫)
                      </option>
                      <option value="NET_CASH_BENEFIT_VND">
                        Lợi ích dòng tiền ròng (₫)
                      </option>
                      <option value="FILL_RATE_PCT">
                        Tỷ lệ đáp ứng nhu cầu (%)
                      </option>
                    </select>
                  </label>

                  <label className="space-y-1">
                    <span className="font-medium text-text-secondary">
                      Họ phân phối ngẫu nhiên
                    </span>
                    <select
                      value={mcAssumptions.distribution_family}
                      disabled={!effectiveCanSimulate}
                      data-testid="sim66-mc-distribution-select"
                      onChange={(e) =>
                        setMcAssumptions((prev) => ({
                          ...prev,
                          distribution_family:
                            e.target.value as DistributionFamily,
                        }))
                      }
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs text-on-surface"
                    >
                      <option value="NORMAL_TRUNCATED">
                        {getDistributionFamilyLabelVi("NORMAL_TRUNCATED")}
                      </option>
                      <option value="LOGNORMAL">
                        {getDistributionFamilyLabelVi("LOGNORMAL")}
                      </option>
                      <option value="TRIANGULAR">
                        {getDistributionFamilyLabelVi("TRIANGULAR")}
                      </option>
                      <option value="EMPIRICAL_BOOTSTRAP">
                        {getDistributionFamilyLabelVi("EMPIRICAL_BOOTSTRAP")}
                      </option>
                    </select>
                  </label>
                </div>

                <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <label className="space-y-1">
                    <span className="font-medium text-text-secondary">
                      Chu kỳ (ngày)
                    </span>
                    <select
                      value={mcAssumptions.horizon_days}
                      disabled={!effectiveCanSimulate}
                      onChange={(e) =>
                        setMcAssumptions((prev) => ({
                          ...prev,
                          horizon_days: Number(
                            e.target.value,
                          ) as SimulationHorizonDays,
                        }))
                      }
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs tabular-nums"
                    >
                      <option value={7}>7 ngày</option>
                      <option value={14}>14 ngày</option>
                      <option value={30}>30 ngày</option>
                    </select>
                  </label>

                  <label className="space-y-1">
                    <span className="font-medium text-text-secondary">
                      Số kịch bản (200–10.000)
                    </span>
                    <input
                      type="number"
                      min={200}
                      max={10000}
                      step={100}
                      value={mcAssumptions.num_trials}
                      disabled={!effectiveCanSimulate}
                      data-testid="sim66-mc-trials-input"
                      onChange={(e) =>
                        setMcAssumptions((prev) => ({
                          ...prev,
                          num_trials: Math.max(
                            200,
                            Math.min(10000, Number(e.target.value) || 1000),
                          ),
                        }))
                      }
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs tabular-nums"
                    />
                  </label>

                  <label className="space-y-1">
                    <span className="font-medium text-text-secondary">
                      Hạt giống tất định
                    </span>
                    <input
                      type="number"
                      min={1}
                      max={99999999}
                      value={mcAssumptions.random_seed}
                      disabled={!effectiveCanSimulate}
                      data-testid="sim66-mc-seed-input"
                      onChange={(e) =>
                        setMcAssumptions((prev) => ({
                          ...prev,
                          random_seed: Math.max(
                            1,
                            Number(e.target.value) || 42,
                          ),
                        }))
                      }
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs tabular-nums"
                    />
                  </label>
                </div>

                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                  <label className="space-y-1">
                    <span className="text-text-secondary">
                      Đổi đơn giá cơ sở (%)
                    </span>
                    <input
                      type="number"
                      step={0.5}
                      value={mcAssumptions.base_price_change_pct}
                      disabled={!effectiveCanSimulate}
                      onChange={(e) =>
                        setMcAssumptions((prev) => ({
                          ...prev,
                          base_price_change_pct: Number(e.target.value) || 0,
                        }))
                      }
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs tabular-nums"
                    />
                  </label>

                  <label className="space-y-1">
                    <span className="text-text-secondary">
                      Đổi sản lượng cơ sở (%)
                    </span>
                    <input
                      type="number"
                      step={0.5}
                      value={mcAssumptions.base_volume_change_pct}
                      disabled={!effectiveCanSimulate}
                      onChange={(e) =>
                        setMcAssumptions((prev) => ({
                          ...prev,
                          base_volume_change_pct: Number(e.target.value) || 0,
                        }))
                      }
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs tabular-nums"
                    />
                  </label>

                  <label className="space-y-1">
                    <span className="text-text-secondary">
                      Biến động cầu (%)
                    </span>
                    <input
                      type="number"
                      min={0}
                      max={150}
                      step={1}
                      value={mcAssumptions.demand_volatility_pct}
                      disabled={!effectiveCanSimulate}
                      onChange={(e) =>
                        setMcAssumptions((prev) => ({
                          ...prev,
                          demand_volatility_pct: Math.max(
                            0,
                            Number(e.target.value) || 0,
                          ),
                        }))
                      }
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs tabular-nums"
                    />
                  </label>

                  <label className="space-y-1">
                    <span className="text-text-secondary">
                      Biến động giá bán (%)
                    </span>
                    <input
                      type="number"
                      min={0}
                      max={50}
                      step={0.5}
                      value={mcAssumptions.price_volatility_pct}
                      disabled={!effectiveCanSimulate}
                      onChange={(e) =>
                        setMcAssumptions((prev) => ({
                          ...prev,
                          price_volatility_pct: Math.max(
                            0,
                            Number(e.target.value) || 0,
                          ),
                        }))
                      }
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs tabular-nums"
                    />
                  </label>

                  <label className="space-y-1">
                    <span className="text-text-secondary">
                      Biến động giá vốn (%)
                    </span>
                    <input
                      type="number"
                      min={0}
                      max={80}
                      step={0.5}
                      value={mcAssumptions.cost_volatility_pct}
                      disabled={!effectiveCanSimulate}
                      onChange={(e) =>
                        setMcAssumptions((prev) => ({
                          ...prev,
                          cost_volatility_pct: Math.max(
                            0,
                            Number(e.target.value) || 0,
                          ),
                        }))
                      }
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs tabular-nums"
                    />
                  </label>

                  <label className="space-y-1">
                    <span className="text-text-secondary">
                      Trễ giao tối đa (ngày)
                    </span>
                    <input
                      type="number"
                      min={0}
                      max={30}
                      value={mcAssumptions.lead_time_max_delay_days}
                      disabled={!effectiveCanSimulate}
                      onChange={(e) =>
                        setMcAssumptions((prev) => ({
                          ...prev,
                          lead_time_max_delay_days: Math.max(
                            0,
                            Math.min(30, Number(e.target.value) || 0),
                          ),
                        }))
                      }
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs tabular-nums"
                    />
                  </label>
                </div>

                {/* Explicit Correlation Matrix */}
                <div className="rounded-xl border border-border bg-neutral/60 p-3 space-y-2">
                  <p className="font-semibold text-on-surface">
                    Ma trận tương quan khai báo (-0,95 đến +0,95)
                  </p>
                  <div className="grid grid-cols-1 gap-2.5">
                    <label className="space-y-1">
                      <span className="text-[11px] text-text-secondary">
                        Tương quan giá – cầu
                      </span>
                      <input
                        type="number"
                        step={0.05}
                        min={-0.95}
                        max={0.95}
                        value={mcAssumptions.corr_price_demand}
                        disabled={!effectiveCanSimulate}
                        onChange={(e) =>
                          setMcAssumptions((prev) => ({
                            ...prev,
                            corr_price_demand: Number(e.target.value) || 0,
                          }))
                        }
                        className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                      />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-text-secondary">
                        Giá vốn – giá bán
                      </span>
                      <input
                        type="number"
                        step={0.05}
                        min={-0.95}
                        max={0.95}
                        value={mcAssumptions.corr_cost_price}
                        disabled={!effectiveCanSimulate}
                        onChange={(e) =>
                          setMcAssumptions((prev) => ({
                            ...prev,
                            corr_cost_price: Number(e.target.value) || 0,
                          }))
                        }
                        className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                      />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-text-secondary">
                        Cầu – độ trễ giao
                      </span>
                      <input
                        type="number"
                        step={0.05}
                        min={-0.95}
                        max={0.95}
                        value={mcAssumptions.corr_demand_lead_time}
                        disabled={!effectiveCanSimulate}
                        onChange={(e) =>
                          setMcAssumptions((prev) => ({
                            ...prev,
                            corr_demand_lead_time: Number(e.target.value) || 0,
                          }))
                        }
                        className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                      />
                    </label>
                  </div>
                </div>

                {/* Optional explicit declared cost/lead-time/threshold (never invented silently) */}
                <div className="rounded-xl border border-warning-border/70 bg-warning-bg/25 p-3 space-y-2">
                  <p className="font-semibold text-on-surface">
                    Giả định khai báo bổ sung (chỉ nhập khi phạm vi thiếu giá vốn / thời gian giao)
                  </p>
                  <div className="grid grid-cols-1 gap-2.5">
                    <label className="space-y-1">
                      <span className="text-[11px] text-text-secondary">
                        Đơn giá vốn giả định (₫)
                      </span>
                      <input
                        type="number"
                        min={0}
                        placeholder="Dùng giá vốn xác thực"
                        value={mcAssumptions.declared_unit_cost_vnd ?? ""}
                        disabled={!effectiveCanSimulate}
                        data-testid="sim66-mc-declared-cost-input"
                        onChange={(e) =>
                          setMcAssumptions((prev) => ({
                            ...prev,
                            declared_unit_cost_vnd:
                              e.target.value.trim() === ""
                                ? null
                                : Number(e.target.value),
                          }))
                        }
                        className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                      />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-text-secondary">
                        Thời gian giao giả định (ngày)
                      </span>
                      <input
                        type="number"
                        min={0}
                        max={180}
                        placeholder="Theo nhà cung cấp"
                        value={mcAssumptions.declared_lead_time_days ?? ""}
                        disabled={!effectiveCanSimulate}
                        onChange={(e) =>
                          setMcAssumptions((prev) => ({
                            ...prev,
                            declared_lead_time_days:
                              e.target.value.trim() === ""
                                ? null
                                : Number(e.target.value),
                          }))
                        }
                        className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                      />
                    </label>
                    <label className="space-y-1">
                      <span className="text-[11px] text-text-secondary">
                        Ngưỡng mục tiêu đối chiếu
                      </span>
                      <input
                        type="number"
                        min={0}
                        placeholder="Không đặt ngưỡng"
                        value={mcAssumptions.target_threshold_value ?? ""}
                        disabled={!effectiveCanSimulate}
                        onChange={(e) =>
                          setMcAssumptions((prev) => ({
                            ...prev,
                            target_threshold_value:
                              e.target.value.trim() === ""
                                ? null
                                : Number(e.target.value),
                          }))
                        }
                        className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                      />
                    </label>
                  </div>
                </div>

                {simWs?.causal_experiment_options.length ? (
                  <label className="block space-y-1">
                    <span className="font-medium text-text-secondary">
                      Tham chiếu thực nghiệm nhân quả (tùy chọn)
                    </span>
                    <select
                      value={mcAssumptions.linked_causal_experiment_id ?? ""}
                      disabled={!effectiveCanSimulate}
                      onChange={(e) =>
                        setMcAssumptions((prev) => ({
                          ...prev,
                          linked_causal_experiment_id:
                            e.target.value || null,
                        }))
                      }
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs"
                    >
                      <option value="">Không gắn thực nghiệm</option>
                      {simWs.causal_experiment_options.map((opt) => (
                        <option
                          key={opt.experiment_id}
                          value={opt.experiment_id}
                        >
                          {opt.label_vi}
                        </option>
                      ))}
                    </select>
                  </label>
                ) : null}

                {effectiveCanSimulate ? (
                  <Button
                    type="button"
                    className="h-auto w-full max-w-full whitespace-normal py-2 text-center"
                    disabled={mcLoading}
                    onClick={() => void runMcPreview(filters, mcAssumptions)}
                    data-testid="sim66-mc-run-btn"
                  >
                    <Play className="h-4 w-4 shrink-0" aria-hidden="true" />
                    <span>
                      {mcLoading
                        ? "Đang lấy mẫu kịch bản..."
                        : "Chạy mô phỏng rủi ro ngẫu nhiên"}
                    </span>
                  </Button>
                ) : null}
              </CardContent>
            </Card>

            {/* Save & Governance Card */}
            {effectiveCanSimulate ? (
              <Card className="min-w-0 overflow-hidden">
                <CardHeader className="pb-3">
                  <CardTitle className="text-base">
                    Lưu phiên bản &amp; Trình duyệt quyết định
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3 text-xs">
                  <label className="block space-y-1">
                    <span className="font-medium text-text-secondary">
                      Tên phương án
                    </span>
                    <input
                      type="text"
                      value={saveTitle}
                      placeholder="Ví dụ: Phương án bảo vệ biên lợi nhuận Q1"
                      data-testid="sim66-mc-save-title-input"
                      onChange={(e) => setSaveTitle(e.target.value)}
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs"
                    />
                  </label>
                  <label className="flex cursor-pointer items-center gap-2">
                    <input
                      type="checkbox"
                      checked={pinOnSave}
                      data-testid="sim66-mc-pin-checkbox"
                      onChange={(e) => setPinOnSave(e.target.checked)}
                      className="accent-primary"
                    />
                    <span>Ghim phương án này lên trang Tổng quan</span>
                  </label>
                  <div className="flex flex-wrap gap-2">
                    <Button
                      type="button"
                      size="sm"
                      disabled={saveBusy}
                      onClick={() =>
                        void handleSaveStudy("MONTE_CARLO_SCENARIO", false)
                      }
                      data-testid="sim66-mc-save-btn"
                    >
                      <Save className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Lưu phương án mới</span>
                    </Button>
                    {loadedStudy &&
                    loadedStudy.study.study_kind === "MONTE_CARLO_SCENARIO" &&
                    loadedStudy.study.can_edit ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={saveBusy}
                        onClick={() =>
                          void handleSaveStudy("MONTE_CARLO_SCENARIO", true)
                        }
                      >
                        <span>
                          Lưu bản v{loadedStudy.study.current_version + 1}
                        </span>
                      </Button>
                    ) : null}
                    {loadedStudy &&
                    loadedStudy.study.study_kind === "MONTE_CARLO_SCENARIO" &&
                    effectiveCanPropose ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="h-auto max-w-full whitespace-normal py-1.5 text-center"
                        disabled={proposeBusy}
                        onClick={() =>
                          void handleProposeDecision(
                            loadedStudy.study.study_id,
                          )
                        }
                        data-testid="sim66-mc-propose-btn"
                      >
                        <FileCheck2
                          className="h-3.5 w-3.5 shrink-0"
                          aria-hidden="true"
                        />
                        <span>Chuyển thành Đề xuất chờ duyệt</span>
                      </Button>
                    ) : null}
                  </div>
                </CardContent>
              </Card>
            ) : null}
          </div>

          {/* Right Results Column */}
          <div className="min-w-0 space-y-4 lg:col-span-7">
            {mcError ? (
              <div
                role="alert"
                data-testid="sim66-mc-error-banner"
                className="flex items-start gap-2.5 rounded-xl border border-danger-border bg-danger-bg p-4 text-xs text-danger-text"
              >
                <ShieldAlert
                  className="mt-0.5 h-4 w-4 shrink-0"
                  aria-hidden="true"
                />
                <div className="space-y-1">
                  <p className="font-semibold">
                    Tạm dừng mô phỏng do thiếu dữ liệu đầu vào bắt buộc
                  </p>
                  <p>{mcError}</p>
                </div>
              </div>
            ) : null}

            {mcLoading && !mcPreview ? (
              <div className="space-y-4">
                <Skeleton className="h-36 w-full rounded-2xl" />
                <Skeleton className="h-64 w-full rounded-2xl" />
              </div>
            ) : mcPreview ? (
              <>
                {/* Side-by-side Actual Baseline vs Simulated Risk Summary */}
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <Card
                    data-testid="sim66-mc-actual-card"
                    className="border-border bg-neutral/60"
                  >
                    <CardHeader className="pb-2">
                      <div className="flex items-center justify-between gap-2">
                        <CardTitle className="text-sm">
                          Thực tế kỳ nền (đã ghi nhận)
                        </CardTitle>
                        <Badge variant="neutral">Giữ cố định</Badge>
                      </div>
                      <CardDescription className="text-xs">
                        {mcPreview.scope_summary_vi} (
                        {mcPreview.actual_baseline.observed_days} ngày quan sát)
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-2 text-xs tabular-nums">
                      <div className="flex justify-between">
                        <span className="text-text-secondary">
                          Doanh thu thực tế kỳ nền:
                        </span>
                        <strong className="text-on-surface">
                          {formatCurrency(
                            mcPreview.actual_baseline.actual_revenue_vnd,
                            "VND",
                          )}
                        </strong>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-text-secondary">
                          Bình quân ngày ({mcPreview.simulated_risk.horizon_days}{" "}
                          ngày tham chiếu):
                        </span>
                        <strong className="text-on-surface">
                          {formatOutcomeByUnit(
                            mcPreview.simulated_risk
                              .reference_actual_horizon_value,
                            mcPreview.simulated_risk.unit_code,
                          )}
                        </strong>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-text-secondary">
                          Sản lượng &amp; đơn hàng:
                        </span>
                        <span>
                          {formatNumberVi(
                            mcPreview.actual_baseline.actual_units,
                          )}{" "}
                          sp ·{" "}
                          {formatNumberVi(
                            mcPreview.actual_baseline.actual_orders,
                          )}{" "}
                          đơn
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-text-secondary">
                          Giá vốn hệ thống xác thực:
                        </span>
                        <span>
                          {mcPreview.actual_baseline.verified_unit_cost_vnd !==
                          null
                            ? formatCurrency(
                                mcPreview.actual_baseline
                                  .verified_unit_cost_vnd,
                                "VND",
                              )
                            : canViewCost
                              ? "Chưa có trong phạm vi"
                              : "Không có quyền xem"}
                        </span>
                      </div>
                    </CardContent>
                  </Card>

                  <Card
                    data-testid="sim66-mc-simulated-card"
                    className="border-primary/35 bg-primary-soft/20"
                  >
                    <CardHeader className="pb-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <CardTitle className="text-sm text-primary">
                          Kết quả mô phỏng ({mcPreview.simulated_risk.num_trials}{" "}
                          kịch bản)
                        </CardTitle>
                        <Badge
                          variant={
                            getCostProvenanceMetaVi(
                              mcPreview.simulated_risk.cost_provenance_status,
                            ).variant
                          }
                        >
                          {
                            getCostProvenanceMetaVi(
                              mcPreview.simulated_risk.cost_provenance_status,
                            ).label
                          }
                        </Badge>
                      </div>
                      <CardDescription className="text-xs">
                        {mcPreview.simulated_risk.objective_label_vi} · Chu kỳ{" "}
                        {mcPreview.simulated_risk.horizon_days} ngày
                      </CardDescription>
                    </CardHeader>
                    <CardContent className="space-y-2 text-xs tabular-nums">
                      <div className="flex justify-between">
                        <span className="text-text-secondary">
                          Giá trị kỳ vọng trung bình:
                        </span>
                        <strong className="text-base text-primary">
                          {formatOutcomeByUnit(
                            mcPreview.simulated_risk.mean_value,
                            mcPreview.simulated_risk.unit_code,
                          )}
                        </strong>
                      </div>
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="text-warning-text font-medium">
                          Mức thận trọng (5% thấp nhất):
                        </span>
                        <strong className="shrink-0 whitespace-nowrap text-warning-text">
                          {formatOutcomeByUnit(
                            mcPreview.simulated_risk.p05_var95_value,
                            mcPreview.simulated_risk.unit_code,
                          )}
                        </strong>
                      </div>
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="text-danger-text font-medium">
                          Trung bình nhóm 5% thấp nhất:
                        </span>
                        <strong className="shrink-0 whitespace-nowrap text-danger-text">
                          {formatOutcomeByUnit(
                            mcPreview.simulated_risk
                              .cvar95_expected_shortfall_value,
                            mcPreview.simulated_risk.unit_code,
                          )}
                        </strong>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-text-secondary">
                          Mức giữa / Thuận lợi (5% cao nhất):
                        </span>
                        <span>
                          {formatCompactOutcome(
                            mcPreview.simulated_risk.p50_median_value,
                            mcPreview.simulated_risk.unit_code,
                          )}{" "}
                          /{" "}
                          {formatCompactOutcome(
                            mcPreview.simulated_risk.p95_best_value,
                            mcPreview.simulated_risk.unit_code,
                          )}
                        </span>
                      </div>
                      <div className="flex justify-between">
                        <span className="text-text-secondary">
                          Tần suất thấp hơn mức tham chiếu:
                        </span>
                        <strong>
                          {mcPreview.simulated_risk.downside_prob_vs_reference_pct.toFixed(
                            1,
                          )}
                          %
                        </strong>
                      </div>
                      {mcPreview.simulated_risk.threshold_attainment_prob_pct !==
                      null ? (
                        <div className="flex justify-between">
                          <span className="text-text-secondary">
                            Tần suất đạt ngưỡng mục tiêu:
                          </span>
                          <strong className="text-success-text">
                            {mcPreview.simulated_risk.threshold_attainment_prob_pct.toFixed(
                              1,
                            )}
                            %
                          </strong>
                        </div>
                      ) : null}
                      {mcPreview.simulated_risk.expected_stockout_prob_pct !==
                      null ? (
                        <div className="flex justify-between">
                          <span className="text-text-secondary">
                            Rủi ro thiếu hàng (trễ giao &amp; tồn):
                          </span>
                          <strong className="text-warning-text">
                            {mcPreview.simulated_risk.expected_stockout_prob_pct.toFixed(
                              1,
                            )}
                            %
                            {mcPreview.simulated_risk
                              .expected_unfulfilled_units !== null
                              ? ` (~${mcPreview.simulated_risk.expected_unfulfilled_units.toFixed(1)} sản phẩm)`
                              : ""}
                          </strong>
                        </div>
                      ) : null}
                      {mcPreview.simulated_risk.distribution_family ===
                      "EMPIRICAL_BOOTSTRAP" ? (
                        <div className="pt-1">
                          <Badge
                            variant={
                              mcPreview.simulated_risk.empirical_bootstrap_used
                                ? "teal"
                                : "warning"
                            }
                          >
                            {mcPreview.simulated_risk.empirical_bootstrap_used
                              ? "Đã lấy mẫu thực nghiệm từ chuỗi ngày lịch sử"
                              : "Chuỗi ngày < 14 ngày — tự chuyển phân phối chuẩn cắt ngưỡng"}
                          </Badge>
                        </div>
                      ) : null}
                    </CardContent>
                  </Card>
                </div>

                {/* Distribution Histogram */}
                <Card data-testid="sim66-mc-histogram-chart">
                  <CardHeader className="pb-2">
                    <CardTitle className="flex items-center gap-2 text-sm">
                      <BarChart3
                        className="h-4 w-4 text-primary"
                        aria-hidden="true"
                      />
                      <span>
                        Phân phối tần suất kết quả &amp; vùng đuôi rủi ro 5% thấp nhất
                      </span>
                    </CardTitle>
                    <CardDescription className="text-xs">
                      Cột đỏ biểu thị vùng 5% kịch bản bất lợi nhất cần dự phòng; cột xanh biểu thị vùng kết quả kỳ vọng.
                    </CardDescription>
                  </CardHeader>
                  <CardContent>
                    <div className="h-56 w-full">
                      <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={mcPreview.histogram_bins}>
                          <CartesianGrid
                            strokeDasharray="3 3"
                            vertical={false}
                          />
                          <XAxis
                            dataKey="bin_label_vi"
                            tick={{ fontSize: 11 }}
                          />
                          <YAxis tick={{ fontSize: 11 }} />
                          <Tooltip
                            labelFormatter={(lbl) => {
                              const s = String(lbl ?? "");
                              if (
                                mcPreview.simulated_risk.unit_code === "VND" &&
                                s &&
                                !s.includes("₫")
                              ) {
                                return `${s} ₫`;
                              }
                              return s;
                            }}
                            formatter={(val) => [
                              `${String(val)} kịch bản`,
                              "Số lượt",
                            ]}
                          />
                          <Bar
                            dataKey="trial_count"
                            radius={[4, 4, 0, 0]}
                            isAnimationActive={false}
                          >
                            {mcPreview.histogram_bins.map((b) => (
                              <Cell
                                key={b.bin_index}
                                fill={
                                  b.is_tail_risk_bin ? "#dc2626" : "#2563eb"
                                }
                              />
                            ))}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </CardContent>
                </Card>

                {/* Tornado Sensitivity */}
                <Card data-testid="sim66-mc-tornado-chart">
                  <CardHeader className="pb-2">
                    <CardTitle className="text-sm">
                      Biểu đồ độ nhạy các yếu tố tác động chính (P15 – P85)
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-2.5 text-xs">
                    {mcPreview.tornado_sensitivity.map((item) => (
                      <div
                        key={item.driver_code}
                        className="rounded-xl border border-border bg-neutral/50 p-3"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="font-semibold text-on-surface">
                            {item.driver_label_vi}
                          </span>
                          <Badge variant="default" className="tabular-nums">
                            Đóng góp biến thiên:{" "}
                            {item.variance_share_pct.toFixed(1)}%
                          </Badge>
                        </div>
                        <div className="mt-1.5 grid grid-cols-1 gap-2 sm:grid-cols-3 tabular-nums text-text-secondary">
                          <span>
                            {item.low_input_label_vi}:{" "}
                            <strong className="text-on-surface">
                              {formatCompactOutcome(
                                item.low_case_outcome,
                                mcPreview.simulated_risk.unit_code,
                              )}
                            </strong>
                          </span>
                          <span>
                            Biên độ dao động:{" "}
                            <strong className="text-primary">
                              {formatCompactOutcome(
                                item.swing_abs,
                                mcPreview.simulated_risk.unit_code,
                              )}
                            </strong>
                          </span>
                          <span>
                            {item.high_input_label_vi}:{" "}
                            <strong className="text-on-surface">
                              {formatCompactOutcome(
                                item.high_case_outcome,
                                mcPreview.simulated_risk.unit_code,
                              )}
                            </strong>
                          </span>
                        </div>
                      </div>
                    ))}
                  </CardContent>
                </Card>

                {/* Collapsible Calculation Model Details */}
                <details
                  data-testid="sim66-mc-technical-details"
                  className="rounded-xl border border-border bg-surface px-4 py-3 text-xs"
                >
                  <summary className="cursor-pointer font-semibold text-on-surface select-none">
                    Chi tiết mô hình tính toán
                  </summary>
                  <div className="mt-2.5 space-y-1.5 border-t border-border pt-2.5 text-text-secondary">
                    <p>
                      <strong className="text-on-surface">Nguồn phiên dữ liệu:</strong>{" "}
                      <span
                        title={
                          mcPreview.pinned_snapshot_id
                            ? `Mã phiên: ${mcPreview.pinned_snapshot_id}`
                            : undefined
                        }
                      >
                        {formatScenarioSnapshotBadgeVi(
                          mcPreview.pinned_snapshot_id,
                          {
                            availableSnapshots: filterOptions?.available_snapshots,
                          },
                        )}
                      </span>{" "}
                      · Hạt giống tái lập #{mcPreview.simulated_risk.random_seed} ·{" "}
                      {getDistributionFamilyLabelVi(
                        mcPreview.simulated_risk.distribution_family,
                      )}
                    </p>
                    <p>{mcPreview.simulated_risk.correlation_disclosure_vi}</p>
                    <p>{mcPreview.simulated_risk.probability_disclosure_vi}</p>
                  </div>
                </details>
              </>
            ) : null}

            {/* On-demand Grounded AI Explanation for saved Monte Carlo study */}
            {loadedStudy &&
            loadedStudy.study.study_kind === "MONTE_CARLO_SCENARIO" &&
            effectiveCanUseAi ? (
              <Card>
                <CardHeader className="pb-2">
                  <CardTitle className="flex items-center gap-2 text-sm">
                    <Sparkles
                      className="h-4 w-4 text-primary"
                      aria-hidden="true"
                    />
                    <span>
                      Diễn giải rủi ro có kiểm chứng số học ({loadedStudy.study.study_code})
                    </span>
                  </CardTitle>
                </CardHeader>
                <CardContent className="space-y-3 text-xs">
                  <div className="flex flex-col gap-2 sm:flex-row">
                    <input
                      type="text"
                      value={explainQuestion}
                      onChange={(e) => setExplainQuestion(e.target.value)}
                      placeholder="Câu hỏi trọng tâm (tùy chọn)..."
                      className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-xs"
                    />
                    <Button
                      type="button"
                      size="sm"
                      disabled={explainBusy}
                      onClick={() =>
                        void handleExplain({
                          studyId: loadedStudy.study.study_id,
                        })
                      }
                      data-testid="sim66-mc-explain-btn"
                    >
                      <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>
                        {explainBusy
                          ? "Đang đối chiếu..."
                          : "Giải thích kết quả"}
                      </span>
                    </Button>
                  </div>
                  {explainError ? (
                    <p className="text-danger-text">{explainError}</p>
                  ) : null}
                  {explainResult &&
                  explainResult.study_id === loadedStudy.study.study_id ? (
                    <div
                      data-testid="sim66-ai-explanation-box"
                      className="rounded-xl border border-border bg-neutral/60 p-3 space-y-2"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <Badge
                          variant={
                            explainResult.explanation.verification_status ===
                            "VERIFIED_GROUNDED"
                              ? "success"
                              : "warning"
                          }
                        >
                          {explainResult.explanation.verification_status ===
                          "VERIFIED_GROUNDED"
                            ? "Đã đối chiếu khớp số liệu hồ sơ"
                            : "Đã chặn sai lệch số học"}
                        </Badge>
                        <span className="text-[11px] text-text-muted">
                          {explainResult.explanation.verification_summary_vi}
                        </span>
                      </div>
                      <p className="whitespace-pre-line leading-relaxed text-on-surface">
                        {explainResult.explanation.answer_text}
                      </p>
                      {explainResult.explanation.citations.length > 0 ? (
                        <div className="flex flex-wrap gap-1.5 pt-1">
                          {explainResult.explanation.citations
                            .slice(0, 6)
                            .map((c) => (
                              <span
                                key={c.cite_id}
                                className="rounded-md border border-border bg-surface px-2 py-0.5 text-[11px] text-text-secondary tabular-nums"
                              >
                                <strong>[{c.cite_id}]</strong> {c.label_vi}:{" "}
                                <span className="font-semibold text-on-surface">
                                  {c.formatted_value}
                                </span>
                              </span>
                            ))}
                        </div>
                      ) : null}
                      <p className="text-[11px] text-text-muted">
                        {explainResult.disclaimer_vi}
                      </p>
                    </div>
                  ) : null}
                </CardContent>
              </Card>
            ) : null}

            {/* Study Version History & Audit Trail */}
            {loadedStudy &&
            loadedStudy.study.study_kind === "MONTE_CARLO_SCENARIO" ? (
              <Card data-testid="sim66-study-history-card">
                <CardHeader className="pb-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle className="flex items-center gap-2 text-sm">
                      <History
                        className="h-4 w-4 text-primary"
                        aria-hidden="true"
                      />
                      <span>
                        Lịch sử phiên bản &amp; Nhật ký kiểm toán ({loadedStudy.study.study_code})
                      </span>
                    </CardTitle>
                    {loadedStudy.study.is_snapshot_stale &&
                    loadedStudy.study.can_edit ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={saveBusy}
                        onClick={() =>
                          void handleSaveStudy(
                            "MONTE_CARLO_SCENARIO",
                            true,
                            true,
                          )
                        }
                      >
                        <RefreshCw
                          className="h-3.5 w-3.5"
                          aria-hidden="true"
                        />
                        <span>Đồng bộ phiên chụp mới nhất</span>
                      </Button>
                    ) : null}
                  </div>
                </CardHeader>
                <CardContent className="space-y-3 text-xs">
                  {loadedStudy.study.is_snapshot_stale ? (
                    <div className="rounded-lg border border-warning-border bg-warning-bg px-3 py-2 text-warning-text">
                      Phiên chụp dữ liệu nền đã có bản công bố mới hơn so với lúc lưu phương án này.
                    </div>
                  ) : null}
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <div className="space-y-1.5">
                      <p className="font-semibold text-on-surface">
                        Các phiên bản bất biến ({loadedStudy.versions.length})
                      </p>
                      {loadedStudy.versions.slice(0, 5).map((v) => (
                        <div
                          key={v.version_id}
                          className="rounded-lg border border-border bg-neutral/50 px-2.5 py-1.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-semibold text-on-surface">
                              Phiên bản v{v.version_number} · Hạt giống #{v.random_seed}
                            </span>
                            <span className="text-[11px] text-text-muted tabular-nums">
                              {formatDateTimeVi(v.created_at)}
                            </span>
                          </div>
                          {v.change_note ? (
                            <p className="mt-0.5 text-[11px] text-text-secondary">
                              {v.change_note}
                            </p>
                          ) : null}
                        </div>
                      ))}
                    </div>
                    <div className="space-y-1.5">
                      <p className="font-semibold text-on-surface">
                        Nhật ký thao tác ({loadedStudy.audit_events.length})
                      </p>
                      {loadedStudy.audit_events.slice(0, 5).map((ev) => (
                        <div
                          key={ev.event_id}
                          className="rounded-lg border border-border bg-surface px-2.5 py-1.5"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="font-medium text-on-surface">
                              {getSimulationAuditEventLabelVi(ev.event_type)} (v
                              {ev.version_number})
                            </span>
                            <span className="text-[11px] text-text-muted tabular-nums">
                              {formatDateTimeVi(ev.created_at)}
                            </span>
                          </div>
                          {ev.note_vi ? (
                            <p className="mt-0.5 text-[11px] text-text-secondary">
                              {ev.note_vi}
                            </p>
                          ) : null}
                        </div>
                      ))}
                    </div>
                  </div>
                </CardContent>
              </Card>
            ) : null}
          </div>
        </div>
      ) : null}

      {/* ================================================================== */}
      {/* TAB 2: COST-AWARE MILP STOCK & BUDGET OPTIMIZATION                 */}
      {/* ================================================================== */}
      {activeTab === "optimization" ? (
        <div
          className="min-w-0 space-y-6"
          data-testid="sim66-optimization-panel"
        >
          <div className="grid min-w-0 grid-cols-1 gap-6 lg:grid-cols-12">
            {/* Optimization Controls */}
            <div className="min-w-0 space-y-4 lg:col-span-5">
              <Card className="min-w-0 overflow-hidden">
                <CardHeader className="pb-3">
                  <CardTitle className="text-base">
                    Ràng buộc ngân sách, sức chứa &amp; Đa mục tiêu
                  </CardTitle>
                  <CardDescription className="text-xs">
                    Phân bổ ngân sách nhập hàng tối ưu theo lô đặt tối thiểu, bội
                    số thùng và tồn dư điều chuyển nội bộ; không tự gán giá vốn 0 ₫.
                  </CardDescription>
                </CardHeader>
                <CardContent className="space-y-3 text-xs">
                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <label className="space-y-1">
                      <span className="font-medium text-text-secondary">
                        Trần ngân sách tối đa (₫)
                      </span>
                      <input
                        type="number"
                        min={0}
                        step={500000}
                        value={optAssumptions.budget_cap_vnd}
                        disabled={!effectiveCanSimulate}
                        data-testid="sim66-opt-budget-input"
                        onChange={(e) =>
                          setOptAssumptions((prev) => ({
                            ...prev,
                            budget_cap_vnd: Math.max(
                              0,
                              Number(e.target.value) || 0,
                            ),
                          }))
                        }
                        className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs tabular-nums"
                      />
                    </label>

                    <label className="space-y-1">
                      <span className="font-medium text-text-secondary">
                        Giới hạn sức chứa tổng (đơn vị)
                      </span>
                      <input
                        type="number"
                        min={1}
                        placeholder="Không giới hạn"
                        value={optAssumptions.max_total_units_capacity ?? ""}
                        disabled={!effectiveCanSimulate}
                        data-testid="sim66-opt-capacity-input"
                        onChange={(e) =>
                          setOptAssumptions((prev) => ({
                            ...prev,
                            max_total_units_capacity:
                              e.target.value.trim() === ""
                                ? null
                                : Math.max(1, Number(e.target.value)),
                          }))
                        }
                        className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs tabular-nums"
                      />
                    </label>
                  </div>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                    <label className="space-y-1">
                      <span className="text-text-secondary">Chu kỳ bảo vệ</span>
                      <select
                        value={optAssumptions.horizon_days}
                        disabled={!effectiveCanSimulate}
                        onChange={(e) =>
                          setOptAssumptions((prev) => ({
                            ...prev,
                            horizon_days: Number(
                              e.target.value,
                            ) as SimulationHorizonDays,
                          }))
                        }
                        className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs"
                      >
                        <option value={7}>7 ngày</option>
                        <option value={14}>14 ngày</option>
                        <option value={30}>30 ngày</option>
                      </select>
                    </label>

                    <label className="space-y-1">
                      <span className="text-text-secondary">
                        Tỷ lệ đáp ứng sàn bắt buộc (%)
                      </span>
                      <input
                        type="number"
                        min={1}
                        max={100}
                        step={1}
                        placeholder="Không khóa sàn"
                        value={optAssumptions.mandatory_min_fill_rate_pct ?? ""}
                        disabled={!effectiveCanSimulate}
                        data-testid="sim66-opt-floor-input"
                        onChange={(e) =>
                          setOptAssumptions((prev) => ({
                            ...prev,
                            mandatory_min_fill_rate_pct:
                              e.target.value.trim() === ""
                                ? null
                                : Number(e.target.value),
                          }))
                        }
                        className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs tabular-nums"
                      />
                    </label>

                    <label className="space-y-1">
                      <span className="text-text-secondary">
                        Hạt giống kịch bản
                      </span>
                      <input
                        type="number"
                        min={1}
                        value={optAssumptions.random_seed}
                        disabled={!effectiveCanSimulate}
                        onChange={(e) =>
                          setOptAssumptions((prev) => ({
                            ...prev,
                            random_seed: Math.max(
                              1,
                              Number(e.target.value) || 42,
                            ),
                          }))
                        }
                        className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs tabular-nums"
                      />
                    </label>
                  </div>

                  <label className="space-y-1 block">
                    <span className="font-medium text-text-secondary">
                      Khẩu vị rủi ro đánh giá chính sách
                    </span>
                    <select
                      value={optAssumptions.risk_aversion_profile}
                      disabled={!effectiveCanSimulate}
                      onChange={(e) =>
                        setOptAssumptions((prev) => ({
                          ...prev,
                          risk_aversion_profile:
                            e.target.value as RiskAversionProfile,
                        }))
                      }
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs"
                    >
                      <option value="RISK_NEUTRAL">
                        {getRiskAversionLabelVi("RISK_NEUTRAL")}
                      </option>
                      <option value="BALANCED">
                        {getRiskAversionLabelVi("BALANCED")}
                      </option>
                      <option value="CONSERVATIVE">
                        {getRiskAversionLabelVi("CONSERVATIVE")}
                      </option>
                    </select>
                  </label>

                  <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                    <label className="space-y-1">
                      <span className="text-text-secondary">
                        Sức chứa tối đa / chi nhánh (đơn vị)
                      </span>
                      <input
                        type="number"
                        min={1}
                        placeholder="Không giới hạn từng kho"
                        value={optAssumptions.max_units_per_location ?? ""}
                        disabled={!effectiveCanSimulate}
                        data-testid="sim66-opt-loc-cap-input"
                        onChange={(e) =>
                          setOptAssumptions((prev) => ({
                            ...prev,
                            max_units_per_location:
                              e.target.value.trim() === ""
                                ? null
                                : Math.max(1, Number(e.target.value)),
                          }))
                        }
                        className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs tabular-nums"
                      />
                    </label>
                    <label className="space-y-1">
                      <span className="text-text-secondary">
                        Rủi ro trễ giao hàng tối đa (ngày)
                      </span>
                      <input
                        type="number"
                        min={0}
                        max={30}
                        value={optAssumptions.lead_time_max_delay_days ?? 2}
                        disabled={!effectiveCanSimulate}
                        data-testid="sim66-opt-delay-input"
                        onChange={(e) =>
                          setOptAssumptions((prev) => ({
                            ...prev,
                            lead_time_max_delay_days: Math.max(
                              0,
                              Math.min(30, Number(e.target.value) || 0),
                            ),
                          }))
                        }
                        className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs tabular-nums"
                      />
                    </label>
                  </div>

                  {/* Multi-objective Weights */}
                  <div className="rounded-xl border border-border bg-neutral/60 p-3 space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="font-semibold text-on-surface">
                        Trọng số tối ưu đa mục tiêu
                      </p>
                      <span className="text-[11px] text-text-secondary tabular-nums">
                        Chuẩn hóa: Lợi nhuận {normalizedWeights.profitPct}% · Đáp
                        ứng {normalizedWeights.fillPct}% · Rủi ro{" "}
                        {normalizedWeights.riskPct}%
                      </span>
                    </div>
                    <div className="grid grid-cols-3 gap-2">
                      <label className="space-y-1">
                        <span className="text-[11px] text-text-secondary">
                          Lợi nhuận (0–1)
                        </span>
                        <input
                          type="number"
                          min={0}
                          max={1}
                          step={0.05}
                          value={optAssumptions.weight_expected_profit}
                          disabled={!effectiveCanSimulate}
                          data-testid="sim66-opt-weight-profit-input"
                          onChange={(e) =>
                            setOptAssumptions((prev) => ({
                              ...prev,
                              weight_expected_profit: Math.max(
                                0,
                                Math.min(1, Number(e.target.value) || 0),
                              ),
                            }))
                          }
                          className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                        />
                      </label>
                      <label className="space-y-1">
                        <span className="text-[11px] text-text-secondary">
                          Tỷ lệ đáp ứng (0–1)
                        </span>
                        <input
                          type="number"
                          min={0}
                          max={1}
                          step={0.05}
                          value={optAssumptions.weight_service_fill}
                          disabled={!effectiveCanSimulate}
                          data-testid="sim66-opt-weight-fill-input"
                          onChange={(e) =>
                            setOptAssumptions((prev) => ({
                              ...prev,
                              weight_service_fill: Math.max(
                                0,
                                Math.min(1, Number(e.target.value) || 0),
                              ),
                            }))
                          }
                          className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                        />
                      </label>
                      <label className="space-y-1">
                        <span className="text-[11px] text-text-secondary">
                          Giảm rủi ro đuôi (0–1)
                        </span>
                        <input
                          type="number"
                          min={0}
                          max={1}
                          step={0.05}
                          value={optAssumptions.weight_downside_risk}
                          disabled={!effectiveCanSimulate}
                          data-testid="sim66-opt-weight-risk-input"
                          onChange={(e) =>
                            setOptAssumptions((prev) => ({
                              ...prev,
                              weight_downside_risk: Math.max(
                                0,
                                Math.min(1, Number(e.target.value) || 0),
                              ),
                            }))
                          }
                          className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                        />
                      </label>
                    </div>
                  </div>

                  {/* Advanced Cost & Volatility Parameters */}
                  <details className="rounded-xl border border-border bg-surface p-2.5">
                    <summary className="cursor-pointer font-medium text-text-secondary hover:text-on-surface">
                      Tham số chi phí điều chuyển, lưu kho &amp; biến động cầu
                    </summary>
                    <div className="mt-2.5 grid grid-cols-2 gap-2.5">
                      <label className="space-y-1">
                        <span className="text-[11px] text-text-secondary">
                          Phí điều chuyển (₫/sản phẩm)
                        </span>
                        <input
                          type="number"
                          min={0}
                          step={500}
                          value={optAssumptions.transfer_unit_cost_vnd}
                          disabled={!effectiveCanSimulate}
                          onChange={(e) =>
                            setOptAssumptions((prev) => ({
                              ...prev,
                              transfer_unit_cost_vnd: Math.max(
                                0,
                                Number(e.target.value) || 0,
                              ),
                            }))
                          }
                          className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                        />
                      </label>
                      <label className="space-y-1">
                        <span className="text-[11px] text-text-secondary">
                          Chi phí lưu kho (% giá vốn)
                        </span>
                        <input
                          type="number"
                          min={0}
                          max={50}
                          step={0.5}
                          value={optAssumptions.holding_cost_pct_of_unit_cost}
                          disabled={!effectiveCanSimulate}
                          onChange={(e) =>
                            setOptAssumptions((prev) => ({
                              ...prev,
                              holding_cost_pct_of_unit_cost: Math.max(
                                0,
                                Math.min(50, Number(e.target.value) || 0),
                              ),
                            }))
                          }
                          className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                        />
                      </label>
                      <label className="space-y-1">
                        <span className="text-[11px] text-text-secondary">
                          Phạt thiếu hàng (% biên lãi)
                        </span>
                        <input
                          type="number"
                          min={0}
                          max={200}
                          step={5}
                          value={optAssumptions.stockout_penalty_pct_of_margin}
                          disabled={!effectiveCanSimulate}
                          onChange={(e) =>
                            setOptAssumptions((prev) => ({
                              ...prev,
                              stockout_penalty_pct_of_margin: Math.max(
                                0,
                                Math.min(200, Number(e.target.value) || 0),
                              ),
                            }))
                          }
                          className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                        />
                      </label>
                      <label className="space-y-1">
                        <span className="text-[11px] text-text-secondary">
                          Độ biến động cầu (%)
                        </span>
                        <input
                          type="number"
                          min={0}
                          max={150}
                          step={1}
                          value={optAssumptions.demand_volatility_pct}
                          disabled={!effectiveCanSimulate}
                          onChange={(e) =>
                            setOptAssumptions((prev) => ({
                              ...prev,
                              demand_volatility_pct: Math.max(
                                0,
                                Math.min(150, Number(e.target.value) || 0),
                              ),
                            }))
                          }
                          className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                        />
                      </label>
                    </div>
                  </details>

                  <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-border bg-neutral/50 p-2.5">
                    <input
                      type="checkbox"
                      checked={optAssumptions.allow_internal_transfer}
                      disabled={!effectiveCanSimulate}
                      data-testid="sim66-opt-transfer-checkbox"
                      onChange={(e) =>
                        setOptAssumptions((prev) => ({
                          ...prev,
                          allow_internal_transfer: e.target.checked,
                        }))
                      }
                      className="accent-primary"
                    />
                    <span>
                      Ưu tiên tận dụng điều chuyển tồn dư nội bộ trước khi mua mới
                    </span>
                  </label>

                  {/* Explicit Declared Overrides for Missing Cost/Lead-Time SKUs */}
                  {missingCandidates.length > 0 && effectiveCanSimulate ? (
                    <div
                      data-testid="sim66-declared-override-box"
                      className="rounded-xl border border-warning-border bg-warning-bg/30 p-3 space-y-2.5"
                    >
                      <p className="font-semibold text-on-surface">
                        Khai báo giả định tường minh cho mặt hàng thiếu điều khoản ({missingCandidates.length} dòng thiếu)
                      </p>
                      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                        <label className="space-y-1">
                          <span className="text-[11px] text-text-secondary">
                            Mặt hàng cần khai báo
                          </span>
                          <select
                            value={ovProductId}
                            data-testid="sim66-ov-product-select"
                            onChange={(e) => setOvProductId(e.target.value)}
                            className="w-full min-w-0 rounded-lg border border-border bg-surface px-2 py-1.5 text-xs"
                          >
                            <option value="">Chọn mặt hàng...</option>
                            {Array.from(
                              new Map(
                                missingCandidates.map((m) => [
                                  m.external_product_id,
                                  m,
                                ]),
                              ).values(),
                            ).map((m) => (
                              <option
                                key={m.external_product_id}
                                value={m.external_product_id}
                              >
                                {m.product_name}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label className="space-y-1">
                          <span className="text-[11px] text-text-secondary">
                            Đơn giá vốn giả định (₫)
                          </span>
                          <input
                            ref={ovCostInputRef}
                            type="number"
                            min={1}
                            placeholder="Nhập đơn giá vốn > 0"
                            value={ovUnitCost}
                            data-testid="sim66-ov-cost-input"
                            onChange={(e) => setOvUnitCost(e.target.value)}
                            className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                          />
                        </label>
                        <label className="space-y-1">
                          <span className="text-[11px] text-text-secondary">
                            Thời gian giao (ngày)
                          </span>
                          <input
                            type="number"
                            min={0}
                            max={180}
                            value={ovLeadDays}
                            data-testid="sim66-ov-lead-input"
                            onChange={(e) => setOvLeadDays(e.target.value)}
                            className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                          />
                        </label>
                        <div className="grid grid-cols-2 gap-1.5">
                          <label className="space-y-1">
                            <span className="text-[11px] text-text-secondary">
                              Lô tối thiểu
                            </span>
                            <input
                              type="number"
                              min={1}
                              value={ovMoq}
                              onChange={(e) => setOvMoq(e.target.value)}
                              className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                            />
                          </label>
                          <label className="space-y-1">
                            <span className="text-[11px] text-text-secondary">
                              Bội số đặt
                            </span>
                            <input
                              type="number"
                              min={1}
                              value={ovMult}
                              onChange={(e) => setOvMult(e.target.value)}
                              className="w-full rounded-lg border border-border bg-surface px-2 py-1.5 text-xs tabular-nums"
                            />
                          </label>
                        </div>
                      </div>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        data-testid="sim66-ov-add-btn"
                        className="h-auto max-w-full whitespace-normal py-1.5 text-left"
                        onClick={addDeclaredOverride}
                      >
                        <Plus className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                        <span>Gắn giả định người dùng khai báo</span>
                      </Button>

                      {optAssumptions.declared_overrides.length > 0 ? (
                        <div className="space-y-1 pt-1">
                          {optAssumptions.declared_overrides.map((ov) => (
                            <div
                              key={`${ov.location_id ?? "all"}_${ov.external_product_id}`}
                              className="flex items-center justify-between rounded bg-surface px-2 py-1 text-[11px]"
                            >
                              <span>
                                <strong>
                                  {missingCandidates.find((m) => m.external_product_id === ov.external_product_id)
                                    ?.product_name ?? ov.external_product_id}
                                </strong>: vốn{" "}
                                {formatCurrency(
                                  Number(ov.declared_unit_cost_vnd ?? 0),
                                  "VND",
                                )}{" "}
                                · giao {ov.declared_lead_time_days} ngày
                              </span>
                              <button
                                type="button"
                                onClick={() => {
                                  const next = {
                                    ...optAssumptions,
                                    declared_overrides:
                                      optAssumptions.declared_overrides.filter(
                                        (x) =>
                                          x.external_product_id !==
                                          ov.external_product_id,
                                      ),
                                  };
                                  setOptAssumptions(next);
                                  void runOptPreview(filters, next);
                                }}
                                className="text-danger-text hover:underline"
                              >
                                Gỡ
                              </button>
                            </div>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  ) : null}

                  {effectiveCanSimulate ? (
                    <Button
                      type="button"
                      className="h-auto w-full max-w-full whitespace-normal py-2 text-center"
                      disabled={optLoading}
                      onClick={() => void runOptPreview(filters, optAssumptions)}
                      data-testid="sim66-opt-run-btn"
                    >
                      <Layers className="h-4 w-4 shrink-0" aria-hidden="true" />
                      <span>
                        {optLoading
                          ? "Đang giải bài toán tối ưu..."
                          : "Giải tối ưu ngân sách & đối chứng chính sách"}
                      </span>
                    </Button>
                  ) : null}
                </CardContent>
              </Card>

              {/* Save & Propose Decision Card for Optimization */}
              {effectiveCanSimulate ? (
                <Card className="min-w-0 overflow-hidden">
                  <CardHeader className="pb-3">
                    <CardTitle className="text-base">
                      Lưu phương án tối ưu &amp; Chuyển đề xuất duyệt
                    </CardTitle>
                  </CardHeader>
                  <CardContent className="space-y-3 text-xs">
                    <label className="block space-y-1">
                      <span className="font-medium text-text-secondary">
                        Tên phương án tối ưu
                      </span>
                      <input
                        type="text"
                        value={saveTitle}
                        placeholder="Ví dụ: Phân bổ ngân sách nhập hàng chu kỳ 14 ngày"
                        data-testid="sim66-opt-save-title-input"
                        onChange={(e) => setSaveTitle(e.target.value)}
                        className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs"
                      />
                    </label>
                    <label className="flex cursor-pointer items-center gap-2">
                      <input
                        type="checkbox"
                        checked={pinOnSave}
                        data-testid="sim66-opt-pin-checkbox"
                        onChange={(e) => setPinOnSave(e.target.checked)}
                        className="accent-primary"
                      />
                      <span>Ghim phương án này lên trang Tổng quan</span>
                    </label>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        size="sm"
                        disabled={saveBusy}
                        onClick={() =>
                          void handleSaveStudy(
                            "STOCK_BUDGET_OPTIMIZATION",
                            false,
                          )
                        }
                        data-testid="sim66-opt-save-btn"
                      >
                        <Save className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Lưu phương án mới</span>
                      </Button>
                      {loadedStudy &&
                      loadedStudy.study.study_kind ===
                        "STOCK_BUDGET_OPTIMIZATION" &&
                      loadedStudy.study.can_edit ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={saveBusy}
                          data-testid="sim66-opt-save-version-btn"
                          onClick={() =>
                            void handleSaveStudy(
                              "STOCK_BUDGET_OPTIMIZATION",
                              true,
                            )
                          }
                        >
                          <span>
                            Lưu bản v{loadedStudy.study.current_version + 1}
                          </span>
                        </Button>
                      ) : null}
                      {loadedStudy &&
                      loadedStudy.study.study_kind ===
                        "STOCK_BUDGET_OPTIMIZATION" &&
                      effectiveCanPropose ? (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          className="h-auto max-w-full whitespace-normal py-1.5 text-center"
                          disabled={
                            proposeBusy ||
                            loadedStudy.study.feasibility_status !== "FEASIBLE"
                          }
                          onClick={() =>
                            void handleProposeDecision(
                              loadedStudy.study.study_id,
                            )
                          }
                          data-testid="sim66-opt-propose-btn"
                        >
                          <FileCheck2
                            className="h-3.5 w-3.5 shrink-0"
                            aria-hidden="true"
                          />
                          <span>Chuyển thành Đề xuất chờ duyệt</span>
                        </Button>
                      ) : null}
                    </div>
                  </CardContent>
                </Card>
              ) : null}
            </div>

            {/* Optimization Results & Benchmark */}
            <div className="min-w-0 space-y-4 lg:col-span-7">
              {optError ? (
                <div
                  role="alert"
                  className="rounded-xl border border-danger-border bg-danger-bg p-4 text-xs text-danger-text"
                >
                  {optError}
                </div>
              ) : null}

              {optLoading && !optPreview ? (
                <div className="space-y-4">
                  <Skeleton className="h-32 w-full rounded-2xl" />
                  <Skeleton className="h-64 w-full rounded-2xl" />
                </div>
              ) : optPreview ? (
                <>
                  {/* Constraint Verification & Infeasibility Diagnostic Banner */}
                  <Card
                    data-testid="sim66-opt-constraint-banner"
                    className={cn(
                      "min-w-0 overflow-hidden",
                      optPreview.constraint_verification.feasibility_status ===
                        "FEASIBLE"
                        ? "border-success-border bg-success-bg/25"
                        : "border-warning-border bg-warning-bg/35",
                    )}
                  >
                    <CardHeader className="pb-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <CardTitle className="text-sm">
                          Kiểm định tập khả thi &amp; Ràng buộc toán học
                        </CardTitle>
                        <Badge
                          variant={
                            getFeasibilityMetaVi(
                              optPreview.constraint_verification
                                .feasibility_status,
                            ).variant
                          }
                        >
                          {
                            getFeasibilityMetaVi(
                              optPreview.constraint_verification
                                .feasibility_status,
                            ).label
                          }
                        </Badge>
                      </div>
                    </CardHeader>
                    <CardContent className="space-y-2 text-xs">
                      <div className="grid grid-cols-2 gap-2 sm:grid-cols-4 tabular-nums">
                        <div className="rounded-lg bg-surface p-2.5 border border-border">
                          <p className="text-[11px] text-text-secondary">
                            Ngân sách giải ngân
                          </p>
                          <p className="mt-0.5 font-bold text-on-surface">
                            {formatCurrency(
                              optPreview.constraint_verification
                                .allocated_budget_vnd,
                              "VND",
                            )}
                          </p>
                        </div>
                        <div className="rounded-lg bg-surface p-2.5 border border-border">
                          <p className="text-[11px] text-text-secondary">
                            Ngân sách còn dư
                          </p>
                          <p className="mt-0.5 font-bold text-on-surface">
                            {formatCurrency(
                              optPreview.constraint_verification
                                .remaining_budget_vnd ?? 0,
                              "VND",
                            )}
                          </p>
                        </div>
                        <div className="rounded-lg bg-surface p-2.5 border border-border">
                          <p className="text-[11px] text-text-secondary">
                            Đủ điều kiện / Tạm loại
                          </p>
                          <p className="mt-0.5 font-bold text-on-surface">
                            {
                              optPreview.constraint_verification
                                .eligible_candidates_count
                            }{" "}
                            /{" "}
                            {
                              optPreview.constraint_verification
                                .excluded_missing_inputs_count
                            }{" "}
                            dòng
                          </p>
                        </div>
                        <div className="rounded-lg bg-surface p-2.5 border border-border">
                          <p className="text-[11px] text-text-secondary">
                            Tỷ lệ đáp ứng đạt được
                          </p>
                          <p className="mt-0.5 font-bold text-primary">
                            {optPreview.constraint_verification
                              .achieved_expected_fill_rate_pct !== null
                              ? `${optPreview.constraint_verification.achieved_expected_fill_rate_pct.toFixed(1)}%`
                              : "—"}
                          </p>
                        </div>
                      </div>

                      {optPreview.constraint_verification
                        .infeasibility_reasons_vi.length > 0 ? (
                        <div
                          role="alert"
                          data-testid="sim66-opt-infeasible-reasons"
                          className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-danger-text space-y-1.5"
                        >
                          {optPreview.constraint_verification.infeasibility_reasons_vi.map(
                            (reason, idx) => (
                              <p key={idx}>• {reason}</p>
                            ),
                          )}
                          {optPreview.constraint_verification
                            .feasibility_status ===
                          "EMPTY_ELIGIBLE_CANDIDATES" ? (
                            <div className="pt-1 flex flex-wrap items-center gap-2">
                              <Link
                                href="/purchasing"
                                className="inline-flex items-center gap-1 rounded-md border border-border bg-surface px-2.5 py-1 text-[11px] font-semibold text-primary hover:bg-surface-subtle"
                              >
                                <span>
                                  Cập nhật điều khoản tại Mua hàng &amp; nhà cung cấp
                                </span>
                                <ArrowRight
                                  className="h-3 w-3"
                                  aria-hidden="true"
                                />
                              </Link>
                              <span className="text-[11px] text-on-surface">
                                hoặc khai báo giả định tường minh ở khung màu vàng bên trái.
                              </span>
                            </div>
                          ) : null}
                        </div>
                      ) : null}
                    </CardContent>
                  </Card>

                  {/* 3-Policy Benchmark Table */}
                  {optPreview.policy_benchmarks.length > 0 ? (
                    <Card data-testid="sim66-opt-benchmark-table" className="min-w-0 overflow-hidden">
                      <CardHeader className="pb-2">
                        <CardTitle className="text-sm">
                          Đối chứng bắt buộc với Chính sách cơ sở đơn giản (cùng ma trận nhu cầu)
                        </CardTitle>
                        <CardDescription className="text-xs">
                          Hệ thống chỉ khuyến nghị phương án tối ưu đa mục tiêu
                          khi thực sự vượt chính sách ưu tiên thiếu hụt đơn giản
                          theo điểm điều chỉnh rủi ro.
                        </CardDescription>
                      </CardHeader>
                      <CardContent>
                        <div className="overflow-x-auto">
                          <table className="w-full text-left text-xs tabular-nums">
                            <thead>
                              <tr className="border-b border-border text-text-secondary">
                                <th className="py-2 pr-3">Chính sách đối chứng</th>
                                <th className="px-2 py-2 text-right">
                                  Ngân sách chi
                                </th>
                                <th className="px-2 py-2 text-right">
                                  Lợi ích ròng kỳ vọng
                                </th>
                                <th className="px-2 py-2 text-right">
                                  TB 5% thấp nhất
                                </th>
                                <th className="px-2 py-2 text-right">
                                  Đáp ứng
                                </th>
                                <th className="pl-2 py-2 text-right">
                                  Điểm điều chỉnh rủi ro
                                </th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-border">
                              {optPreview.policy_benchmarks.map((bm) => (
                                <tr
                                  key={bm.policy_code}
                                  className={cn(
                                    bm.is_recommended && "bg-primary-soft/25",
                                  )}
                                >
                                  <td className="py-2.5 pr-3">
                                    <div className="font-semibold text-on-surface">
                                      {bm.policy_label_vi}
                                    </div>
                                    {bm.is_recommended ? (
                                      <Badge
                                        variant="success"
                                        className="mt-1"
                                      >
                                        Khuyến nghị trung thực
                                      </Badge>
                                    ) : null}
                                  </td>
                                  <td className="px-2 py-2.5 text-right whitespace-nowrap">
                                    {formatCurrency(
                                      bm.allocated_budget_vnd,
                                      "VND",
                                    )}
                                  </td>
                                  <td className="px-2 py-2.5 text-right font-medium whitespace-nowrap">
                                    {formatCurrency(
                                      bm.expected_net_benefit_vnd,
                                      "VND",
                                    )}
                                  </td>
                                  <td className="px-2 py-2.5 text-right text-warning-text whitespace-nowrap">
                                    {formatCurrency(
                                      bm.cvar95_net_benefit_vnd,
                                      "VND",
                                    )}
                                  </td>
                                  <td className="px-2 py-2.5 text-right whitespace-nowrap">
                                    {bm.expected_fill_rate_pct.toFixed(1)}%
                                  </td>
                                  <td className="pl-2 py-2.5 text-right font-bold text-primary whitespace-nowrap">
                                    {formatCurrency(
                                      bm.risk_adjusted_utility_vnd,
                                      "VND",
                                    )}
                                  </td>
                                </tr>
                              ))}
                            </tbody>
                          </table>
                        </div>
                      </CardContent>
                    </Card>
                  ) : null}

                  {/* Optimization Risk Distribution Histogram */}
                  {optPreview.histogram_bins.length > 0 ? (
                    <Card
                      data-testid="sim66-opt-histogram-chart"
                      className="min-w-0 overflow-hidden"
                    >
                      <CardHeader className="pb-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <CardTitle className="flex items-center gap-2 text-sm">
                            <BarChart3
                              className="h-4 w-4 text-primary"
                              aria-hidden="true"
                            />
                            <span>
                              Phân phối lợi ích ròng tối ưu &amp; vùng đuôi rủi ro 5% thấp nhất
                            </span>
                          </CardTitle>
                          <div className="flex flex-wrap gap-2 text-[11px] tabular-nums">
                            <span className="text-text-secondary">
                              Kỳ vọng:{" "}
                              <strong className="text-primary">
                                {formatCurrency(
                                  Math.round(optPreview.simulated_risk.mean_value),
                                  "VND",
                                )}
                              </strong>
                            </span>
                            <span className="text-warning-text">
                              Ngưỡng 5% thấp nhất:{" "}
                              <strong>
                                {formatCurrency(
                                  Math.round(
                                    optPreview.simulated_risk.p05_var95_value,
                                  ),
                                  "VND",
                                )}
                              </strong>
                            </span>
                            <span className="text-danger-text">
                              Trung bình 5% thấp nhất:{" "}
                              <strong>
                                {formatCurrency(
                                  Math.round(
                                    optPreview.simulated_risk
                                      .cvar95_expected_shortfall_value,
                                  ),
                                  "VND",
                                )}
                              </strong>
                            </span>
                          </div>
                        </div>
                        <CardDescription className="text-xs">
                          So sánh dải lợi ích ròng kỳ vọng (cột xanh) và vùng 5% kịch bản bất lợi nhất cần dự phòng (cột đỏ).
                        </CardDescription>
                      </CardHeader>
                      <CardContent>
                        <div className="h-48 w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart data={optPreview.histogram_bins}>
                              <CartesianGrid
                                strokeDasharray="3 3"
                                vertical={false}
                              />
                              <XAxis
                                dataKey="bin_label_vi"
                                tick={{ fontSize: 11 }}
                              />
                              <YAxis tick={{ fontSize: 11 }} />
                              <Tooltip
                                labelFormatter={(lbl) => {
                                  const s = String(lbl ?? "");
                                  if (
                                    optPreview.simulated_risk.unit_code === "VND" &&
                                    s &&
                                    !s.includes("₫")
                                  ) {
                                    return `${s} ₫`;
                                  }
                                  return s;
                                }}
                                formatter={(val) => [
                                  `${String(val)} kịch bản`,
                                  "Số lượt",
                                ]}
                              />
                              <Bar
                                dataKey="trial_count"
                                radius={[4, 4, 0, 0]}
                                isAnimationActive={false}
                              >
                                {optPreview.histogram_bins.map((b) => (
                                  <Cell
                                    key={b.bin_index}
                                    fill={
                                      b.is_tail_risk_bin ? "#dc2626" : "#2563eb"
                                    }
                                  />
                                ))}
                              </Bar>
                            </BarChart>
                          </ResponsiveContainer>
                        </div>
                      </CardContent>
                    </Card>
                  ) : null}

                  {/* Optimization Tornado Sensitivity (Demand + Supplier Delay + Top SKUs) */}
                  {optPreview.tornado_sensitivity.length > 0 ? (
                    <Card
                      data-testid="sim66-opt-tornado-chart"
                      className="min-w-0 overflow-hidden"
                    >
                      <CardHeader className="pb-2">
                        <CardTitle className="text-sm">
                          Độ nhạy lợi ích tối ưu (Biến động cầu &amp; Rủi ro trễ giao hàng)
                        </CardTitle>
                      </CardHeader>
                      <CardContent className="space-y-2 text-xs">
                        {optPreview.tornado_sensitivity.map((item) => (
                          <div
                            key={item.driver_code}
                            className="rounded-xl border border-border bg-neutral/50 p-2.5"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <span className="font-semibold text-on-surface">
                                {item.driver_label_vi}
                              </span>
                              <Badge variant="default" className="tabular-nums">
                                Đóng góp biến thiên:{" "}
                                {item.variance_share_pct.toFixed(1)}%
                              </Badge>
                            </div>
                            <div className="mt-1 grid grid-cols-1 gap-1.5 sm:grid-cols-3 tabular-nums text-text-secondary">
                              <span>
                                {item.low_input_label_vi}:{" "}
                                <strong className="text-on-surface">
                                  {formatCompactOutcome(
                                    item.low_case_outcome,
                                    "VND",
                                  )}
                                </strong>
                              </span>
                              <span>
                                Biên độ dao động:{" "}
                                <strong className="text-primary">
                                  {formatCompactOutcome(item.swing_abs, "VND")}
                                </strong>
                              </span>
                              <span>
                                {item.high_input_label_vi}:{" "}
                                <strong className="text-on-surface">
                                  {formatCompactOutcome(
                                    item.high_case_outcome,
                                    "VND",
                                  )}
                                </strong>
                              </span>
                            </div>
                          </div>
                        ))}
                      </CardContent>
                    </Card>
                  ) : null}

                  {/* Collapsible Optimization Calculation Model Details */}
                  <details
                    data-testid="sim66-opt-technical-details"
                    className="rounded-xl border border-border bg-surface px-4 py-3 text-xs"
                  >
                    <summary className="cursor-pointer font-semibold text-on-surface select-none">
                      Chi tiết mô hình tính toán
                    </summary>
                    <div className="mt-2.5 space-y-2 border-t border-border pt-2.5 text-text-secondary">
                      <p>
                        <strong className="text-on-surface">Nguồn phiên dữ liệu:</strong>{" "}
                        <span
                          title={
                            optPreview.pinned_snapshot_id
                              ? `Mã phiên: ${optPreview.pinned_snapshot_id}`
                              : undefined
                          }
                        >
                          {formatScenarioSnapshotBadgeVi(
                            optPreview.pinned_snapshot_id,
                            {
                              availableSnapshots:
                                filterOptions?.available_snapshots,
                            },
                          )}
                        </span>{" "}
                        · Hạt giống tái lập #{optPreview.simulated_risk.random_seed}
                      </p>
                      <div className="flex flex-wrap gap-1.5 text-[11px]">
                        <Badge variant="neutral">
                          Số lượng không âm:{" "}
                          {optPreview.constraint_verification
                            .non_negative_quantities_verified
                            ? "Đạt"
                            : "Không đạt"}
                        </Badge>
                        <Badge variant="neutral">
                          Trần ngân sách:{" "}
                          {optPreview.constraint_verification.budget_cap_verified
                            ? "Đạt"
                            : "Vượt"}
                        </Badge>
                        <Badge variant="neutral">
                          Lô tối thiểu &amp; bội số:{" "}
                          {optPreview.constraint_verification
                            .moq_and_multiples_verified
                            ? "Đạt"
                            : "Không đạt"}
                        </Badge>
                        <Badge variant="neutral">
                          Bảo toàn tồn dư điều chuyển:{" "}
                          {optPreview.constraint_verification
                            .donor_surplus_verified
                            ? "Đạt"
                            : "Không đạt"}
                        </Badge>
                      </div>
                      <p>{optPreview.simulated_risk.correlation_disclosure_vi}</p>
                      <p>{optPreview.simulated_risk.probability_disclosure_vi}</p>
                    </div>
                  </details>

                  {/* On-demand Grounded AI Explanation for saved Optimization study */}
                  {loadedStudy &&
                  loadedStudy.study.study_kind ===
                    "STOCK_BUDGET_OPTIMIZATION" &&
                  effectiveCanUseAi ? (
                    <Card>
                      <CardHeader className="pb-2">
                        <CardTitle className="flex items-center gap-2 text-sm">
                          <Sparkles
                            className="h-4 w-4 text-primary"
                            aria-hidden="true"
                          />
                          <span>
                            Diễn giải phương án tối ưu có kiểm chứng số học (
                            {loadedStudy.study.study_code})
                          </span>
                        </CardTitle>
                      </CardHeader>
                      <CardContent className="space-y-3 text-xs">
                        <div className="flex flex-col gap-2 sm:flex-row">
                          <input
                            type="text"
                            value={explainQuestion}
                            onChange={(e) => setExplainQuestion(e.target.value)}
                            placeholder="Câu hỏi trọng tâm về ngân sách, rủi ro trễ giao hoặc đối chứng chính sách..."
                            className="flex-1 rounded-lg border border-border bg-surface px-3 py-2 text-xs"
                          />
                          <Button
                            type="button"
                            size="sm"
                            disabled={explainBusy}
                            onClick={() =>
                              void handleExplain({
                                studyId: loadedStudy.study.study_id,
                              })
                            }
                            data-testid="sim66-opt-explain-btn"
                          >
                            <Sparkles
                              className="h-3.5 w-3.5"
                              aria-hidden="true"
                            />
                            <span>
                              {explainBusy
                                ? "Đang đối chiếu..."
                                : "Giải thích kết quả"}
                            </span>
                          </Button>
                        </div>
                        {explainError ? (
                          <p
                            role="alert"
                            className="text-danger-text"
                          >
                            {explainError}
                          </p>
                        ) : null}
                        {explainResult &&
                        explainResult.study_id ===
                          loadedStudy.study.study_id ? (
                          <div
                            data-testid="sim66-opt-ai-explanation-box"
                            className="rounded-xl border border-border bg-neutral/60 p-3 space-y-2"
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <Badge
                                variant={
                                  explainResult.explanation
                                    .verification_status === "VERIFIED_GROUNDED"
                                    ? "success"
                                    : "warning"
                                }
                              >
                                {explainResult.explanation
                                  .verification_status === "VERIFIED_GROUNDED"
                                  ? "Đã đối chiếu khớp số liệu hồ sơ"
                                  : "Đã chặn sai lệch số học"}
                              </Badge>
                              <span className="text-[11px] text-text-muted">
                                {
                                  explainResult.explanation
                                    .verification_summary_vi
                                }
                              </span>
                            </div>
                            <p className="whitespace-pre-line leading-relaxed text-on-surface">
                              {explainResult.explanation.answer_text}
                            </p>
                            {explainResult.explanation.citations.length > 0 ? (
                              <div className="flex flex-wrap gap-1.5 pt-1">
                                {explainResult.explanation.citations
                                  .slice(0, 6)
                                  .map((c) => (
                                    <span
                                      key={c.cite_id}
                                      className="rounded-md border border-border bg-surface px-2 py-0.5 text-[11px] text-text-secondary tabular-nums"
                                    >
                                      <strong>[{c.cite_id}]</strong>{" "}
                                      {c.label_vi}:{" "}
                                      <span className="font-semibold text-on-surface">
                                        {c.formatted_value}
                                      </span>
                                    </span>
                                  ))}
                              </div>
                            ) : null}
                            <p className="text-[11px] text-text-muted">
                              {explainResult.disclaimer_vi}
                            </p>
                          </div>
                        ) : null}
                      </CardContent>
                    </Card>
                  ) : null}

                  {/* Saved Optimization Version History & Audit Trail */}
                  {loadedStudy &&
                  loadedStudy.study.study_kind ===
                    "STOCK_BUDGET_OPTIMIZATION" ? (
                    <Card data-testid="sim66-opt-study-history-card">
                      <CardHeader className="pb-2">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <CardTitle className="flex items-center gap-2 text-sm">
                            <History
                              className="h-4 w-4 text-primary"
                              aria-hidden="true"
                            />
                            <span>
                              Lịch sử phiên bản &amp; Nhật ký kiểm toán (
                              {loadedStudy.study.study_code})
                            </span>
                          </CardTitle>
                          {loadedStudy.study.is_snapshot_stale &&
                          loadedStudy.study.can_edit ? (
                            <Button
                              type="button"
                              size="sm"
                              variant="outline"
                              disabled={saveBusy}
                              onClick={() =>
                                void handleSaveStudy(
                                  "STOCK_BUDGET_OPTIMIZATION",
                                  true,
                                  true,
                                )
                              }
                            >
                              <RefreshCw
                                className="h-3.5 w-3.5"
                                aria-hidden="true"
                              />
                              <span>Đồng bộ phiên chụp mới nhất</span>
                            </Button>
                          ) : null}
                        </div>
                      </CardHeader>
                      <CardContent className="grid grid-cols-1 gap-3 sm:grid-cols-2 text-xs">
                        <div className="space-y-1.5">
                          <p className="font-semibold text-on-surface">
                            Các phiên bản bất biến ({loadedStudy.versions.length})
                          </p>
                          {loadedStudy.versions.slice(0, 5).map((v) => (
                            <div
                              key={v.version_id}
                              className="rounded-lg border border-border bg-neutral/50 px-2.5 py-1.5"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-semibold text-on-surface">
                                  Phiên bản v{v.version_number} · Hạt giống #
                                  {v.random_seed}
                                </span>
                                <span className="text-[11px] text-text-muted tabular-nums">
                                  {formatDateTimeVi(v.created_at)}
                                </span>
                              </div>
                              {v.change_note ? (
                                <p className="mt-0.5 text-[11px] text-text-secondary">
                                  {v.change_note}
                                </p>
                              ) : null}
                            </div>
                          ))}
                        </div>
                        <div className="space-y-1.5">
                          <p className="font-semibold text-on-surface">
                            Nhật ký thao tác ({loadedStudy.audit_events.length})
                          </p>
                          {loadedStudy.audit_events.slice(0, 5).map((ev) => (
                            <div
                              key={ev.event_id}
                              className="rounded-lg border border-border bg-surface px-2.5 py-1.5"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-medium text-on-surface">
                                  {getSimulationAuditEventLabelVi(ev.event_type)}{" "}
                                  (v{ev.version_number})
                                </span>
                                <span className="text-[11px] text-text-muted tabular-nums">
                                  {formatDateTimeVi(ev.created_at)}
                                </span>
                              </div>
                              {ev.note_vi ? (
                                <p className="mt-0.5 text-[11px] text-text-secondary">
                                  {ev.note_vi}
                                </p>
                              ) : null}
                            </div>
                          ))}
                        </div>
                      </CardContent>
                    </Card>
                  ) : null}
                </>
              ) : null}
            </div>
          </div>

          {/* Per-Product Allocation Table */}
          {optPreview && optPreview.allocation_lines.length > 0 ? (
            <Card data-testid="sim66-opt-allocation-table" className="min-w-0 overflow-hidden">
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">
                  Bảng phân bổ đề xuất theo chi nhánh &amp; mặt hàng (bao gồm dòng bị loại do thiếu dữ liệu)
                </CardTitle>
              </CardHeader>
              <CardContent>
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs tabular-nums">
                    <thead>
                      <tr className="border-b border-border text-text-secondary">
                        <th className="py-2 pr-3">Chi nhánh / Mặt hàng</th>
                        <th className="px-2 py-2">Nguồn giá vốn</th>
                        <th className="px-2 py-2 text-right">Vị thế tồn</th>
                        <th className="px-2 py-2 text-right">Cầu kỳ vọng</th>
                        <th className="px-2 py-2 text-right">Điều chuyển</th>
                        <th className="px-2 py-2 text-right">Đặt mua mới</th>
                        <th className="px-2 py-2 text-right">Chi phí vốn</th>
                        <th className="pl-2 py-2">Trạng thái &amp; Ghi chú</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {optPreview.allocation_lines.slice(0, 24).map((ln) => (
                        <tr key={`${ln.location_id}_${ln.external_product_id}`}>
                          <td className="py-2.5 pr-3">
                            <p className="font-semibold text-on-surface">
                              {ln.product_name}
                            </p>
                            <p className="text-[11px] text-text-secondary">
                              {ln.location_name} · {ln.category}
                            </p>
                          </td>
                          <td className="px-2 py-2.5">
                            <Badge
                              variant={
                                ln.cost_provenance === "VERIFIED_SYSTEM_COST"
                                  ? "success"
                                  : ln.cost_provenance ===
                                      "USER_DECLARED_ASSUMPTION"
                                    ? "warning"
                                    : "neutral"
                              }
                            >
                              {ln.cost_provenance === "VERIFIED_SYSTEM_COST"
                                ? "Xác thực"
                                : ln.cost_provenance ===
                                    "USER_DECLARED_ASSUMPTION"
                                  ? "Tự khai báo"
                                  : "Thiếu giá vốn"}
                            </Badge>
                          </td>
                          <td className="px-2 py-2.5 text-right">
                            {formatNumberVi(ln.inventory_position_qty)}{" "}
                            {ln.base_unit}
                          </td>
                          <td className="px-2 py-2.5 text-right">
                            {ln.expected_demand_units.toFixed(1)} {ln.base_unit}
                          </td>
                          <td className="px-2 py-2.5 text-right font-medium text-secondary">
                            {formatNumberVi(ln.recommended_transfer_qty)}
                          </td>
                          <td className="px-2 py-2.5 text-right font-bold text-primary">
                            {formatNumberVi(ln.recommended_buy_base_qty)}
                          </td>
                          <td className="px-2 py-2.5 text-right whitespace-nowrap">
                            {formatCurrency(ln.allocated_spend_vnd, "VND")}
                          </td>
                          <td className="pl-2 py-2.5 text-[11px] text-text-secondary">
                            <p>{ln.blocking_or_note_vi}</p>
                            {ln.eligibility_status ===
                              "EXCLUDED_MISSING_INPUTS" &&
                            effectiveCanSimulate ? (
                              <button
                                type="button"
                                onClick={() => {
                                  setOvProductId(ln.external_product_id);
                                  ovCostInputRef.current?.focus();
                                  ovCostInputRef.current?.scrollIntoView({
                                    behavior: "smooth",
                                    block: "center",
                                  });
                                }}
                                className="mt-1 inline-flex items-center gap-1 font-semibold text-primary hover:underline"
                              >
                                <Plus
                                  className="h-3 w-3"
                                  aria-hidden="true"
                                />
                                <span>Chọn để khai báo giả định</span>
                              </button>
                            ) : null}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </CardContent>
            </Card>
          ) : null}
        </div>
      ) : null}

      {/* ================================================================== */}
      {/* TAB 3: SAVED STUDIES & RISK-ADJUSTED COMPARISON                    */}
      {/* ================================================================== */}
      {activeTab === "risk_compare" ? (
        <div
          className="space-y-6"
          data-testid="sim66-risk-compare-panel"
        >
          <Card>
            <CardHeader className="pb-3">
              <CardTitle className="flex items-center gap-2 text-base">
                <GitCompareArrows
                  className="h-4 w-4 text-primary"
                  aria-hidden="true"
                />
                <span>
                  Danh sách phương án mô phỏng &amp; Tối ưu đã lưu ({simWs?.studies.length ?? 0})
                </span>
              </CardTitle>
              <CardDescription className="text-xs">
                Chọn từ 2 đến 4 phương án để đối chiếu điều chỉnh rủi ro theo
                khẩu vị kỳ vọng – trung bình nhóm 5% thấp nhất, hoặc mở lại để trình
                duyệt quyết định.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4 text-xs">
              {(simWs?.studies.length ?? 0) === 0 ? (
                <div className="rounded-xl border border-dashed border-border bg-neutral/60 px-4 py-8 text-center">
                  <p className="font-semibold text-on-surface">
                    Chưa có phương án mô phỏng rủi ro hay tối ưu ngân sách nào được lưu
                  </p>
                  <p className="mt-1 text-text-secondary">
                    Hãy chạy và lưu ít nhất hai phương án ở hai phân mục trên để
                    đối chiếu điều chỉnh rủi ro.
                  </p>
                </div>
              ) : (
                <>
                  <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                    {(simWs?.studies ?? []).map((st) => {
                      const checked = selectedStudyIds.includes(st.study_id);
                      const fMeta = getFeasibilityMetaVi(st.feasibility_status);
                      return (
                        <div
                          key={st.study_id}
                          data-testid={`sim66-saved-study-${st.study_id}`}
                          className={cn(
                            "rounded-xl border p-3.5 transition-colors",
                            checked
                              ? "border-primary bg-primary-soft/20"
                              : "border-border bg-surface",
                          )}
                        >
                          <div className="flex items-start justify-between gap-2">
                            <label className="flex cursor-pointer items-start gap-2">
                              <input
                                type="checkbox"
                                checked={checked}
                                onChange={(e) => {
                                  if (e.target.checked) {
                                    if (selectedStudyIds.length < 4) {
                                      setSelectedStudyIds((prev) => [
                                        ...prev,
                                        st.study_id,
                                      ]);
                                    }
                                  } else {
                                    setSelectedStudyIds((prev) =>
                                      prev.filter((id) => id !== st.study_id),
                                    );
                                  }
                                }}
                                className="mt-0.5 accent-primary"
                              />
                              <div>
                                <p className="font-semibold text-on-surface">
                                  {st.title}
                                </p>
                                <p className="text-[11px] text-text-secondary">
                                  {st.study_code} ·{" "}
                                  {getStudyKindLabelVi(st.study_kind)} · v
                                  {st.current_version}
                                </p>
                              </div>
                            </label>
                            <div className="flex flex-wrap items-center gap-1">
                              {st.is_pinned_to_overview ? (
                                <Badge variant="default">
                                  <Pin
                                    className="mr-1 h-3 w-3"
                                    aria-hidden="true"
                                  />
                                  Đã ghim
                                </Badge>
                              ) : null}
                              <Badge variant={fMeta.variant}>
                                {fMeta.label}
                              </Badge>
                            </div>
                          </div>

                          <div className="mt-2 grid grid-cols-3 gap-2 rounded-lg bg-neutral/60 p-2 tabular-nums">
                            <div>
                              <span className="block text-[10px] text-text-muted">
                                Thực tế tham chiếu
                              </span>
                              <span className="font-semibold">
                                {formatCompactOutcome(
                                  st.actual_reference_value,
                                  st.unit_code,
                                )}
                              </span>
                            </div>
                            <div>
                              <span className="block text-[10px] text-text-muted">
                                Kỳ vọng mô phỏng
                              </span>
                              <span className="font-semibold text-primary">
                                {formatCompactOutcome(
                                  st.expected_outcome_value,
                                  st.unit_code,
                                )}
                              </span>
                            </div>
                            <div>
                              <span className="block text-[10px] text-text-muted">
                                TB 5% thấp nhất
                              </span>
                              <span className="font-semibold text-warning-text">
                                {formatCompactOutcome(
                                  st.cvar95_value,
                                  st.unit_code,
                                )}
                              </span>
                            </div>
                          </div>

                          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
                            <div className="flex flex-wrap items-center gap-2">
                              <Button
                                type="button"
                                size="sm"
                                variant="outline"
                                onClick={() => void loadSavedStudy(st.study_id)}
                              >
                                <span>Mở chi tiết</span>
                              </Button>
                              {st.closed_loop.linked_proposal_href ? (
                                <Link
                                  href={st.closed_loop.linked_proposal_href}
                                  className="inline-flex items-center gap-1 rounded-lg border border-border bg-surface px-2.5 py-1 font-semibold text-primary hover:bg-surface-subtle"
                                >
                                  <span>
                                    Đề xuất {st.closed_loop.linked_proposal_code}
                                  </span>
                                  <ArrowRight
                                    className="h-3 w-3"
                                    aria-hidden="true"
                                  />
                                </Link>
                              ) : effectiveCanPropose &&
                                st.feasibility_status === "FEASIBLE" ? (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  disabled={proposeBusy}
                                  onClick={() =>
                                    void handleProposeDecision(st.study_id)
                                  }
                                >
                                  <span>Trình duyệt</span>
                                </Button>
                              ) : null}
                            </div>

                            <div className="flex items-center gap-1">
                              {st.can_share && effectiveCanShare ? (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="ghost"
                                  onClick={() => {
                                    setShareStudyTarget(st);
                                    setShareMode(st.share_mode);
                                    setShareRoles(st.shared_roles);
                                    setShareUsers(st.shared_user_ids);
                                  }}
                                >
                                  <Share2
                                    className="h-3.5 w-3.5"
                                    aria-hidden="true"
                                  />
                                </Button>
                              ) : null}
                              {st.can_edit ? (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="ghost"
                                  onClick={() =>
                                    void handleDeleteStudy(st.study_id)
                                  }
                                >
                                  <Trash2
                                    className="h-3.5 w-3.5 text-danger-text"
                                    aria-hidden="true"
                                  />
                                </Button>
                              ) : null}
                            </div>
                          </div>
                        </div>
                      );
                    })}
                  </div>

                  {/* Comparison Controls */}
                  <div className="flex flex-wrap items-end gap-3 rounded-xl border border-border bg-neutral/60 p-3.5">
                    <label className="space-y-1">
                      <span className="font-medium text-text-secondary">
                        Khẩu vị rủi ro xếp hạng
                      </span>
                      <select
                        value={compareProfile}
                        data-testid="sim66-compare-profile-select"
                        onChange={(e) =>
                          setCompareProfile(
                            e.target.value as RiskAversionProfile,
                          )
                        }
                        className="block rounded-lg border border-border bg-surface px-2.5 py-2 text-xs"
                      >
                        <option value="RISK_NEUTRAL">
                          {getRiskAversionLabelVi("RISK_NEUTRAL")}
                        </option>
                        <option value="BALANCED">
                          {getRiskAversionLabelVi("BALANCED")}
                        </option>
                        <option value="CONSERVATIVE">
                          {getRiskAversionLabelVi("CONSERVATIVE")}
                        </option>
                      </select>
                    </label>

                    <label className="flex-1 min-w-[200px] space-y-1">
                      <span className="font-medium text-text-secondary">
                        Tiêu đề bảng đối chiếu
                      </span>
                      <input
                        type="text"
                        value={compareTitle}
                        onChange={(e) => setCompareTitle(e.target.value)}
                        className="w-full rounded-lg border border-border bg-surface px-2.5 py-2 text-xs"
                      />
                    </label>

                    <Button
                      type="button"
                      size="sm"
                      disabled={compareBusy || selectedStudyIds.length < 2}
                      onClick={() => void handleRunComparison(false)}
                      data-testid="sim66-compare-run-btn"
                    >
                      <span>So sánh ({selectedStudyIds.length})</span>
                    </Button>
                    {effectiveCanSimulate ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={compareBusy || selectedStudyIds.length < 2}
                        onClick={() => void handleRunComparison(true)}
                        data-testid="sim66-compare-save-btn"
                      >
                        <Save className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Lưu bảng đối chiếu</span>
                      </Button>
                    ) : null}
                  </div>
                </>
              )}

              {compareError ? (
                <p className="text-danger-text">{compareError}</p>
              ) : null}
            </CardContent>
          </Card>

          {compareResult ? (
            <Card data-testid="sim66-compare-table">
              <CardHeader className="pb-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle className="text-base">
                    {compareResult.title}
                  </CardTitle>
                  <Badge variant="default">
                    {getRiskAversionLabelVi(
                      compareResult.risk_aversion_profile,
                    )}
                  </Badge>
                </div>
                <CardDescription className="text-xs">
                  {compareResult.recommended_summary_vi}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                {compareResult.warnings_vi.length > 0 ? (
                  <div className="rounded-lg border border-warning-border bg-warning-bg px-3 py-2 text-warning-text space-y-1">
                    {compareResult.warnings_vi.map((w, idx) => (
                      <p key={idx} className="flex items-start gap-1.5">
                        <Info
                          className="mt-0.5 h-3.5 w-3.5 shrink-0"
                          aria-hidden="true"
                        />
                        <span>{w}</span>
                      </p>
                    ))}
                  </div>
                ) : null}

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs tabular-nums">
                    <thead>
                      <tr className="border-b border-border text-text-secondary">
                        <th className="py-2 pr-3">Hạng &amp; Phương án</th>
                        <th className="px-2 py-2 text-right">
                          Thực tế tham chiếu
                        </th>
                        <th className="px-2 py-2 text-right">Kỳ vọng</th>
                        <th className="px-2 py-2 text-right">Ngưỡng 5% thấp nhất</th>
                        <th className="px-2 py-2 text-right">TB 5% thấp nhất</th>
                        <th className="px-2 py-2 text-right">
                          Điểm điều chỉnh rủi ro
                        </th>
                        <th className="pl-2 py-2">Lý giải xếp hạng</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {compareResult.items.map((row) => (
                        <tr
                          key={row.study.study_id}
                          className={cn(
                            row.is_recommended && "bg-success-bg/30",
                          )}
                        >
                          <td className="py-2.5 pr-3">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <Badge
                                variant={
                                  row.is_recommended ? "success" : "neutral"
                                }
                              >
                                #{row.rank_order}
                              </Badge>
                              <span className="font-semibold text-on-surface">
                                {row.study.title}
                              </span>
                            </div>
                            <p className="mt-0.5 text-[11px] text-text-secondary">
                              {getSimulationObjectiveLabelVi(
                                row.study.objective_metric,
                              )}{" "}
                              · Hạt giống #{row.study.random_seed}
                            </p>
                          </td>
                          <td className="px-2 py-2.5 text-right whitespace-nowrap">
                            {formatOutcomeByUnit(
                              row.study.actual_reference_value,
                              row.study.unit_code,
                            )}
                          </td>
                          <td className="px-2 py-2.5 text-right font-medium whitespace-nowrap">
                            {formatOutcomeByUnit(
                              row.study.expected_outcome_value,
                              row.study.unit_code,
                            )}
                          </td>
                          <td className="px-2 py-2.5 text-right whitespace-nowrap">
                            {formatOutcomeByUnit(
                              row.study.p05_var95_value,
                              row.study.unit_code,
                            )}
                          </td>
                          <td className="px-2 py-2.5 text-right text-warning-text whitespace-nowrap">
                            {formatOutcomeByUnit(
                              row.study.cvar95_value,
                              row.study.unit_code,
                            )}
                          </td>
                          <td className="px-2 py-2.5 text-right font-bold text-primary whitespace-nowrap">
                            {formatOutcomeByUnit(
                              row.risk_adjusted_utility,
                              row.study.unit_code,
                            )}
                          </td>
                          <td className="pl-2 py-2.5 text-[11px] text-text-secondary">
                            {row.rationale_vi}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {compareResult.comparison_id && effectiveCanUseAi ? (
                  <div className="space-y-3 pt-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={explainBusy}
                        onClick={() =>
                          void handleExplain({
                            comparisonId:
                              compareResult.comparison_id ?? undefined,
                          })
                        }
                        data-testid="sim66-compare-explain-btn"
                      >
                        <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>
                          {explainBusy
                            ? "Đang đối chiếu..."
                            : "Giải thích bảng đối chiếu"}
                        </span>
                      </Button>
                    </div>
                    {explainError ? (
                      <p role="alert" className="text-danger-text">
                        {explainError}
                      </p>
                    ) : null}
                    {explainResult &&
                    explainResult.comparison_id ===
                      compareResult.comparison_id ? (
                      <div
                        data-testid="sim66-compare-ai-explanation-box"
                        className="rounded-xl border border-border bg-neutral/60 p-3 space-y-2"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <Badge
                            variant={
                              explainResult.explanation.verification_status ===
                              "VERIFIED_GROUNDED"
                                ? "success"
                                : "warning"
                            }
                          >
                            {explainResult.explanation.verification_status ===
                            "VERIFIED_GROUNDED"
                              ? "Đã đối chiếu khớp số liệu bảng so sánh"
                              : "Đã chặn sai lệch số học"}
                          </Badge>
                          <span className="text-[11px] text-text-muted">
                            {explainResult.explanation.verification_summary_vi}
                          </span>
                        </div>
                        <p className="whitespace-pre-line leading-relaxed text-on-surface">
                          {explainResult.explanation.answer_text}
                        </p>
                        {explainResult.explanation.citations.length > 0 ? (
                          <div className="flex flex-wrap gap-1.5 pt-1">
                            {explainResult.explanation.citations
                              .slice(0, 6)
                              .map((c) => (
                                <span
                                  key={c.cite_id}
                                  className="rounded-md border border-border bg-surface px-2 py-0.5 text-[11px] text-text-secondary tabular-nums"
                                >
                                  <strong>[{c.cite_id}]</strong> {c.label_vi}:{" "}
                                  <span className="font-semibold text-on-surface">
                                    {c.formatted_value}
                                  </span>
                                </span>
                              ))}
                          </div>
                        ) : null}
                        <p className="text-[11px] text-text-muted">
                          {explainResult.disclaimer_vi}
                        </p>
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </CardContent>
            </Card>
          ) : null}

          {(simWs?.saved_comparisons.length ?? 0) > 1 ? (
            <Card>
              <CardHeader className="pb-2">
                <CardTitle className="text-sm">
                  Các bảng đối chiếu đã lưu ({simWs?.saved_comparisons.length})
                </CardTitle>
              </CardHeader>
              <CardContent className="flex flex-wrap gap-2 text-xs">
                {(simWs?.saved_comparisons ?? []).map((sc) => (
                  <Button
                    key={sc.comparison_id ?? sc.title}
                    type="button"
                    size="sm"
                    variant={
                      compareResult?.comparison_id === sc.comparison_id
                        ? "primary"
                        : "outline"
                    }
                    onClick={() => {
                      setCompareResult(sc);
                      setExplainError("");
                      setExplainResult(
                        sc.ai_explanation && sc.comparison_id
                          ? {
                              study_id: null,
                              comparison_id: sc.comparison_id,
                              persisted: true,
                              explanation: sc.ai_explanation,
                              disclaimer_vi:
                                "Diễn giải đã đối chiếu khớp số liệu bảng so sánh và lưu kèm hồ sơ.",
                            }
                          : null,
                      );
                    }}
                  >
                    <span>
                      {sc.title} ({getRiskAversionLabelVi(sc.risk_aversion_profile)})
                    </span>
                  </Button>
                ))}
              </CardContent>
            </Card>
          ) : null}
        </div>
      ) : null}

      {/* Share Modal for SimulationStudy */}
      {shareStudyTarget ? (
        <div
          role="dialog"
          aria-modal="true"
          aria-label="Chia sẻ phương án mô phỏng"
          className="fixed inset-0 z-50 flex items-center justify-center bg-navy-900/50 p-4"
        >
          <Card className="w-full max-w-md shadow-xl">
            <CardHeader>
              <CardTitle className="text-base">
                Chia sẻ: {shareStudyTarget.title}
              </CardTitle>
              <CardDescription className="text-xs">
                Người nhận vẫn được kiểm tra đồng thời phạm vi chi nhánh được
                cấp quyền.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3 text-xs">
              {(["PRIVATE", "ROLES", "USERS"] as const).map((m) => (
                <label
                  key={m}
                  className="flex cursor-pointer items-center gap-2 rounded-lg border border-border p-2.5"
                >
                  <input
                    type="radio"
                    name="simShareMode"
                    checked={shareMode === m}
                    onChange={() => setShareMode(m)}
                    className="accent-primary"
                  />
                  <span className="font-medium">{getShareModeLabelVi(m)}</span>
                </label>
              ))}
              {shareMode === "ROLES" ? (
                <div className="space-y-1.5 rounded-lg border border-border bg-neutral/60 p-3">
                  {(["manager", "analyst", "viewer"] as const).map((r) => (
                    <label
                      key={r}
                      className="flex cursor-pointer items-center gap-2"
                    >
                      <input
                        type="checkbox"
                        checked={shareRoles.includes(r)}
                        onChange={(e) =>
                          setShareRoles((prev) =>
                            e.target.checked
                              ? [...prev, r]
                              : prev.filter((x) => x !== r),
                          )
                        }
                        className="accent-primary"
                      />
                      <span>{ROLE_LABELS_VI[r]}</span>
                    </label>
                  ))}
                </div>
              ) : null}
              {shareMode === "USERS" ? (
                <div
                  data-testid="sim66-share-users-list"
                  className="max-h-44 space-y-1.5 overflow-y-auto rounded-lg border border-border bg-neutral/60 p-3"
                >
                  {(simWs?.share_recipients ?? []).length === 0 ? (
                    <p className="text-text-secondary">
                      Hiện chưa có tài khoản thành viên khác đang hoạt động để chia sẻ trực tiếp.
                    </p>
                  ) : (
                    (simWs?.share_recipients ?? []).map((rec) => (
                      <label
                        key={rec.user_id}
                        className="flex cursor-pointer items-center justify-between gap-2"
                      >
                        <span className="flex items-center gap-2">
                          <input
                            type="checkbox"
                            checked={shareUsers.includes(rec.user_id)}
                            onChange={(e) =>
                              setShareUsers((prev) =>
                                e.target.checked
                                  ? [...prev, rec.user_id]
                                  : prev.filter((x) => x !== rec.user_id),
                              )
                            }
                            className="accent-primary"
                          />
                          <span className="font-medium text-on-surface">
                            {rec.display_name}
                          </span>
                          <span className="text-[11px] text-text-muted">
                            (@{rec.username})
                          </span>
                        </span>
                        <Badge variant="neutral">
                          {ROLE_LABELS_VI[rec.role]}
                        </Badge>
                      </label>
                    ))
                  )}
                </div>
              ) : null}
              <div className="flex justify-end gap-2 pt-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => setShareStudyTarget(null)}
                >
                  Hủy
                </Button>
                <Button
                  type="button"
                  size="sm"
                  disabled={shareBusy}
                  onClick={() => void handleSaveShare()}
                >
                  {shareBusy ? "Đang lưu..." : "Lưu chia sẻ"}
                </Button>
              </div>
            </CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  );
}
