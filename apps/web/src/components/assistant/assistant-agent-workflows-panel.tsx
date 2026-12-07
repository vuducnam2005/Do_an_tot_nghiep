"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  Ban,
  BookOpenCheck,
  CheckCircle2,
  ChevronDown,
  ClipboardCheck,
  Clock,
  ExternalLink,
  GitBranch,
  Layers,
  Play,
  RefreshCw,
  ShieldCheck,
  Square,
  XCircle,
} from "lucide-react";
import {
  classifyAiError,
  getAgentActionStatusBadgeInfo,
  getAgentRunStatusBadgeInfo,
  getKnowledgeTrustBadgeInfo,
  getVerificationBadgePresentation,
} from "@/components/assistant/assistant-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiClientError,
  fetchAgentRunDetail,
  fetchAgentWorkspace,
  postApproveAgentAction,
  postCancelAgentRun,
  postCreateAgentRun,
  postRejectAgentAction,
} from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  AgentRunDetailResponse,
  AgentWorkflowPreset,
  AgentWorkspaceResponse,
  AssistantScopeState,
} from "@/types/ai";

export interface AssistantAgentWorkflowsPanelProps {
  scopeState: AssistantScopeState;
  scopeSummaryText: string;
  initialRunId?: string | null;
  onApprovalsChanged?: () => void;
}

const ROLE_LABELS_UI: Readonly<Record<string, string>> = {
  PLANNER_COORDINATOR: "Điều phối lập kế hoạch",
  ANALYTICS_AGENT: "Phân tích bán hàng",
  FORECAST_MONITORING_AGENT: "Dự báo & giám sát",
  DATA_QUALITY_AGENT: "Chất lượng dữ liệu",
  KNOWLEDGE_RAG_AGENT: "Tài liệu quy chuẩn",
  REPORT_ACTION_AGENT: "Đóng gói & đề xuất việc",
};

export function AssistantAgentWorkflowsPanel({
  scopeState,
  scopeSummaryText,
  initialRunId,
  onApprovalsChanged,
}: AssistantAgentWorkflowsPanelProps) {
  const [workspace, setWorkspace] = useState<AgentWorkspaceResponse | null>(null);
  const [activeRun, setActiveRun] = useState<AgentRunDetailResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string>("");

  const [selectedPreset, setSelectedPreset] = useState<AgentWorkflowPreset>(
    "COMPREHENSIVE_DIAGNOSIS",
  );
  const [goalText, setGoalText] = useState<string>("");
  const [proposeTask, setProposeTask] = useState<boolean>(true);
  const [proposeTemplate, setProposeTemplate] = useState<boolean>(false);
  const [maxSteps, setMaxSteps] = useState<number>(6);
  const [maxToolCalls, setMaxToolCalls] = useState<number>(4);
  const [timeoutSeconds, setTimeoutSeconds] = useState<number>(25);

  const [isRunning, setIsRunning] = useState(false);
  const [runError, setRunError] = useState<string>("");
  const [decisionBusyId, setDecisionBusyId] = useState<string | null>(null);
  const [decisionFeedback, setDecisionFeedback] = useState<string>("");
  const [decisionError, setDecisionError] = useState<string>("");
  const [cancelBusy, setCancelBusy] = useState(false);

  const abortRef = useRef<AbortController | null>(null);

  const loadWorkspace = useCallback(
    async (signal?: AbortSignal, targetRunId?: string | null) => {
      setLoading(true);
      setErrorMsg("");
      let aborted = false;
      try {
        const ws = await fetchAgentWorkspace(signal);
        setWorkspace(ws);
        if (targetRunId?.trim()) {
          const runDetail = await fetchAgentRunDetail(targetRunId.trim(), signal).catch(
            () => ws.latest_run_detail,
          );
          setActiveRun(runDetail);
        } else {
          setActiveRun(ws.latest_run_detail);
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          aborted = true;
          return;
        }
        setErrorMsg(
          formatUserFacingError(err, "Không thể tải không gian quy trình tự động."),
        );
      } finally {
        if (!aborted) {
          setLoading(false);
        }
      }
    },
    [],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadWorkspace(controller.signal, initialRunId);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
      abortRef.current?.abort();
    };
  }, [initialRunId, loadWorkspace]);

  const activePresetMeta = useMemo(() => {
    if (!workspace) return null;
    return (
      workspace.presets.find((p) => p.preset_id === selectedPreset) ??
      workspace.presets[0] ??
      null
    );
  }, [selectedPreset, workspace]);

  const handleSelectRun = async (runId: string) => {
    setRunError("");
    setDecisionFeedback("");
    setDecisionError("");
    try {
      const detail = await fetchAgentRunDetail(runId);
      setActiveRun(detail);
    } catch (err) {
      setRunError(formatUserFacingError(err, "Không thể tải chi tiết lượt chạy."));
    }
  };

  const handleStartWorkflow = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (isRunning) return;

    const cleanGoal = goalText.trim();
    if (selectedPreset === "CUSTOM_BOUNDED_GOAL" && cleanGoal.length < 5) {
      setRunError("Vui lòng nhập mục tiêu tùy chỉnh tối thiểu 5 ký tự.");
      return;
    }

    setRunError("");
    setDecisionFeedback("");
    setDecisionError("");
    setIsRunning(true);
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;

    try {
      const result = await postCreateAgentRun(
        {
          workflow_preset: selectedPreset,
          goal_text: cleanGoal,
          scope_override: scopeState,
          max_steps: maxSteps,
          max_tool_calls: maxToolCalls,
          timeout_seconds: timeoutSeconds,
          propose_operational_task: proposeTask,
          propose_report_template: proposeTemplate,
        },
        controller.signal,
      );
      setActiveRun(result);
      const ws = await fetchAgentWorkspace().catch(() => null);
      if (ws) setWorkspace(ws);
      onApprovalsChanged?.();
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") {
        setRunError("Đã dừng chờ phản hồi từ trình duyệt.");
        return;
      }
      if (err instanceof ApiClientError) {
        const p = classifyAiError(err.errorCode, err.status);
        setRunError(`${p.title}: ${p.guidance}`);
      } else {
        setRunError("Không thể hoàn tất quy trình lúc này. Vui lòng thử lại.");
      }
    } finally {
      setIsRunning(false);
      abortRef.current = null;
    }
  };

  const handleAbortInFlight = () => {
    abortRef.current?.abort();
  };

  const handleCancelActiveRun = async () => {
    if (!activeRun || !activeRun.can_cancel || cancelBusy) return;
    setCancelBusy(true);
    setRunError("");
    setDecisionError("");
    try {
      const cancelled = await postCancelAgentRun(
        activeRun.summary.run_id,
        "Người dùng dừng quy trình từ màn hình điều khiển.",
      );
      setActiveRun(cancelled);
      setDecisionFeedback(
        "Đã hủy lượt chạy và chuyển toàn bộ đề xuất chưa duyệt sang trạng thái hết hiệu lực.",
      );
      const ws = await fetchAgentWorkspace().catch(() => null);
      if (ws) setWorkspace(ws);
      onApprovalsChanged?.();
    } catch (err) {
      setDecisionError(
        formatUserFacingError(err, "Không thể hủy lượt chạy lúc này."),
      );
    } finally {
      setCancelBusy(false);
    }
  };

  const handleApproveAction = async (actionId: string) => {
    if (decisionBusyId) return;
    setDecisionBusyId(actionId);
    setDecisionFeedback("");
    setDecisionError("");
    try {
      const res = await postApproveAgentAction(
        actionId,
        "Phê duyệt trực tiếp từ màn hình quy trình tự động.",
      );
      setActiveRun(res.run);
      setDecisionFeedback(res.message_vi);
      const ws = await fetchAgentWorkspace().catch(() => null);
      if (ws) setWorkspace(ws);
      onApprovalsChanged?.();
    } catch (err) {
      setDecisionError(
        formatUserFacingError(err, "Không thể phê duyệt đề xuất lúc này."),
      );
    } finally {
      setDecisionBusyId(null);
    }
  };

  const handleRejectAction = async (actionId: string) => {
    if (decisionBusyId) return;
    setDecisionBusyId(actionId);
    setDecisionFeedback("");
    setDecisionError("");
    try {
      const res = await postRejectAgentAction(
        actionId,
        "Từ chối từ màn hình quy trình tự động.",
      );
      setActiveRun(res.run);
      setDecisionFeedback(res.message_vi);
      const ws = await fetchAgentWorkspace().catch(() => null);
      if (ws) setWorkspace(ws);
      onApprovalsChanged?.();
    } catch (err) {
      setDecisionError(
        formatUserFacingError(err, "Không thể từ chối đề xuất lúc này."),
      );
    } finally {
      setDecisionBusyId(null);
    }
  };

  if (loading && !workspace) {
    return (
      <div
        data-testid="agent-workflows-loading"
        className="space-y-4 rounded-2xl border border-border bg-surface p-5"
      >
        <Skeleton className="h-20 w-full rounded-xl" />
        <Skeleton className="h-56 w-full rounded-xl" />
      </div>
    );
  }

  if (errorMsg && !workspace) {
    return (
      <div
        role="alert"
        data-testid="agent-workflows-error"
        className="rounded-2xl border border-danger-border bg-danger-bg p-5 text-sm text-danger-text"
      >
        <p className="font-semibold">Không thể tải không gian quy trình tự động</p>
        <p className="mt-1 text-xs">{errorMsg}</p>
        <Button
          type="button"
          variant="outline"
          size="sm"
          className="mt-3"
          onClick={() => void loadWorkspace()}
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Thử lại</span>
        </Button>
      </div>
    );
  }

  if (!workspace) return null;

  return (
    <div data-testid="agent-workflows-panel" className="space-y-5">
      {/* Architecture Boundary Card */}
      <section
        aria-label="Ranh giới an toàn quy trình tự động trong sản phẩm"
        data-testid="agent-architecture-banner"
        className="rounded-2xl border border-secondary/35 bg-surface p-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
      >
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <ShieldCheck className="h-4 w-4 text-secondary" aria-hidden="true" />
              <h2 className="text-sm font-semibold text-on-surface">
                {workspace.architecture.headline_vi}
              </h2>
              <Badge variant="teal">Tách riêng với công cụ lập trình</Badge>
            </div>
            <p className="text-xs leading-relaxed text-text-secondary">
              {workspace.architecture.product_vs_coding_distinction_vi}
            </p>
            <p className="text-xs font-medium text-on-surface">
              {workspace.architecture.write_approval_policy_vi}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-xs tabular-nums">
            <Badge variant="neutral">
              Tối đa {workspace.architecture.max_handoffs_per_run} bàn giao có cấu trúc
            </Badge>
            <Badge variant="neutral">
              Tối đa {workspace.architecture.max_provider_calls_per_run} lượt tổng hợp
            </Badge>
          </div>
        </div>

        {/* Fixed DAG Pipeline Chips */}
        <div className="mt-3 flex flex-wrap items-center gap-1.5 rounded-xl border border-border bg-neutral/50 px-3 py-2 text-[11px]">
          <span className="font-semibold text-text-secondary">Chuỗi nút cố định:</span>
          {workspace.architecture.dag_nodes_order.map((node, idx) => (
            <span key={node} className="inline-flex items-center gap-1.5">
              <span className="rounded-md border border-border bg-surface px-2 py-0.5 font-medium text-on-surface">
                {ROLE_LABELS_UI[node] ?? node}
              </span>
              {idx < workspace.architecture.dag_nodes_order.length - 1 ? (
                <ArrowRight className="h-3 w-3 text-text-muted" aria-hidden="true" />
              ) : null}
            </span>
          ))}
        </div>
      </section>

      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-12">
        {/* Left Column: Launch Form + History */}
        <div className="space-y-5 lg:col-span-5">
          <section
            aria-label="Cấu hình khởi chạy quy trình"
            className="rounded-2xl border border-border bg-surface p-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
          >
            <h3 className="text-sm font-semibold text-on-surface">
              Khởi chạy quy trình chẩn đoán & đề xuất
            </h3>
            <p className="mt-1 text-xs text-text-muted">
              Áp dụng phạm vi đang lọc: <strong className="text-text-secondary">{scopeSummaryText}</strong>
            </p>

            <form
              noValidate
              onSubmit={(e) => void handleStartWorkflow(e)}
              className="mt-4 space-y-4"
            >
              <div>
                <label
                  htmlFor="workflow-preset-select"
                  className="block text-xs font-medium text-text-secondary"
                >
                  Mẫu quy trình
                </label>
                <div className="relative mt-1">
                  <select
                    id="workflow-preset-select"
                    value={selectedPreset}
                    onChange={(e) => {
                      setSelectedPreset(e.target.value as AgentWorkflowPreset);
                      setRunError("");
                    }}
                    data-testid="agent-preset-select"
                    className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pr-8 pl-3 text-xs font-medium text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    {workspace.presets.map((p) => (
                      <option key={p.preset_id} value={p.preset_id}>
                        {p.title_vi}
                      </option>
                    ))}
                  </select>
                  <ChevronDown
                    className="pointer-events-none absolute top-1/2 right-2.5 h-4 w-4 -translate-y-1/2 text-text-muted"
                    aria-hidden="true"
                  />
                </div>
                {activePresetMeta ? (
                  <p className="mt-1.5 text-[11px] leading-relaxed text-text-muted">
                    {activePresetMeta.description_vi}
                  </p>
                ) : null}
              </div>

              <div>
                <label
                  htmlFor="workflow-goal-input"
                  className="block text-xs font-medium text-text-secondary"
                >
                  {selectedPreset === "CUSTOM_BOUNDED_GOAL"
                    ? "Mục tiêu rà soát cụ thể (bắt buộc)"
                    : "Ghi chú trọng tâm bổ sung (không bắt buộc)"}
                </label>
                <textarea
                  id="workflow-goal-input"
                  rows={3}
                  maxLength={600}
                  value={goalText}
                  onChange={(e) => {
                    setGoalText(e.target.value);
                    if (runError) setRunError("");
                  }}
                  placeholder={
                    selectedPreset === "CUSTOM_BOUNDED_GOAL"
                      ? "Ví dụ: Rà soát doanh thu, kết quả dự báo ngắn hạn cùng các cảnh báo đang mở..."
                      : activePresetMeta?.default_goal_vi || ""
                  }
                  data-testid="agent-goal-input"
                  className="mt-1 w-full rounded-xl border border-border-strong bg-surface px-3 py-2 text-xs text-on-surface placeholder:text-text-muted/75 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                />
              </div>

              {/* Guardrail Budgets */}
              <div className="grid grid-cols-3 gap-2">
                <div>
                  <label
                    htmlFor="workflow-max-steps"
                    className="block text-[11px] font-medium text-text-secondary"
                  >
                    Số bước tối đa
                  </label>
                  <div className="relative mt-1">
                    <select
                      id="workflow-max-steps"
                      value={maxSteps}
                      onChange={(e) => setMaxSteps(Number(e.target.value))}
                      className="h-8 w-full appearance-none rounded-lg border border-border bg-surface pr-6 pl-2 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      {[2, 3, 4, 5, 6].map((n) => (
                        <option key={n} value={n}>
                          {n} bước
                        </option>
                      ))}
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute top-1/2 right-1.5 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                </div>
                <div>
                  <label
                    htmlFor="workflow-max-tools"
                    className="block text-[11px] font-medium text-text-secondary"
                  >
                    Lượt đọc tối đa
                  </label>
                  <div className="relative mt-1">
                    <select
                      id="workflow-max-tools"
                      value={maxToolCalls}
                      onChange={(e) => setMaxToolCalls(Number(e.target.value))}
                      className="h-8 w-full appearance-none rounded-lg border border-border bg-surface pr-6 pl-2 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      {[1, 2, 3, 4, 5, 6].map((n) => (
                        <option key={n} value={n}>
                          {n} lượt
                        </option>
                      ))}
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute top-1/2 right-1.5 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                </div>
                <div>
                  <label
                    htmlFor="workflow-timeout"
                    className="block text-[11px] font-medium text-text-secondary"
                  >
                    Thời hạn
                  </label>
                  <div className="relative mt-1">
                    <select
                      id="workflow-timeout"
                      value={timeoutSeconds}
                      onChange={(e) => setTimeoutSeconds(Number(e.target.value))}
                      className="h-8 w-full appearance-none rounded-lg border border-border bg-surface pr-6 pl-2 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      {[10, 15, 25, 40, 60].map((s) => (
                        <option key={s} value={s}>
                          {s} giây
                        </option>
                      ))}
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute top-1/2 right-1.5 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                </div>
              </div>

              {/* Controlled Action Preview Toggles */}
              <div className="space-y-2 rounded-xl border border-border bg-neutral/40 p-3 text-xs">
                <p className="font-semibold text-on-surface">
                  Đề xuất bản xem trước chờ bạn phê duyệt
                </p>
                <label className="flex items-start gap-2 text-on-surface">
                  <input
                    type="checkbox"
                    checked={proposeTask}
                    disabled={!workspace.can_create_operational_tasks}
                    onChange={(e) => setProposeTask(e.target.checked)}
                    data-testid="agent-propose-task-checkbox"
                    className="mt-0.5 h-4 w-4 rounded border-border-strong text-primary"
                  />
                  <span>
                    Lập đề xuất tạo công việc vận hành mới (chỉ ghi sau khi bạn bấm Phê duyệt)
                  </span>
                </label>
                <label className="flex items-start gap-2 text-on-surface">
                  <input
                    type="checkbox"
                    checked={proposeTemplate}
                    disabled={!workspace.can_save_report_templates}
                    onChange={(e) => setProposeTemplate(e.target.checked)}
                    data-testid="agent-propose-template-checkbox"
                    className="mt-0.5 h-4 w-4 rounded border-border-strong text-primary"
                  />
                  <span>
                    Lập đề xuất lưu mẫu báo cáo theo bộ lọc (chỉ lưu khi được phép & phê duyệt)
                  </span>
                </label>
              </div>

              {runError ? (
                <p
                  role="alert"
                  className="rounded-xl border border-danger-border bg-danger-bg px-3 py-2 text-xs text-danger-text"
                >
                  {runError}
                </p>
              ) : null}

              <div className="flex flex-wrap items-center gap-2">
                <Button
                  type="submit"
                  variant="primary"
                  size="md"
                  disabled={isRunning}
                  data-testid="agent-run-submit-btn"
                  className="flex-1 font-semibold"
                >
                  {isRunning ? (
                    <RefreshCw
                      className="h-4 w-4 animate-spin motion-reduce:animate-none"
                      aria-hidden="true"
                    />
                  ) : (
                    <Play className="h-4 w-4" aria-hidden="true" />
                  )}
                  <span>{isRunning ? "Đang thực thi..." : "Chạy quy trình"}</span>
                </Button>

                {isRunning ? (
                  <Button
                    type="button"
                    variant="outline"
                    size="md"
                    onClick={handleAbortInFlight}
                    data-testid="agent-abort-inflight-btn"
                  >
                    <Square className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Dừng chờ</span>
                  </Button>
                ) : null}
              </div>
            </form>
          </section>

          {/* Recent Runs History */}
          <section
            aria-label="Lịch sử các lượt chạy quy trình gần đây"
            className="rounded-2xl border border-border bg-surface p-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
          >
            <div className="flex items-center justify-between gap-2">
              <h3 className="text-sm font-semibold text-on-surface">
                Lượt chạy gần đây ({formatNumberVi(workspace.recent_runs.length)})
              </h3>
              {workspace.pending_approvals_count > 0 ? (
                <Badge variant="warning" data-testid="agent-pending-count-badge">
                  {formatNumberVi(workspace.pending_approvals_count)} chờ duyệt
                </Badge>
              ) : null}
            </div>

            <div className="mt-3 max-h-72 space-y-2 overflow-y-auto pr-1">
              {workspace.recent_runs.length === 0 ? (
                <p
                  data-testid="agent-runs-empty"
                  className="rounded-xl border border-dashed border-border bg-neutral/40 px-3 py-4 text-xs text-text-muted"
                >
                  Chưa có lượt chạy nào. Chọn mẫu quy trình phía trên và nhấn “Chạy quy trình” để rà soát dữ liệu kèm đề xuất có kiểm soát.
                </p>
              ) : (
                workspace.recent_runs.map((item) => {
                  const st = getAgentRunStatusBadgeInfo(item.status);
                  const isSel = activeRun?.summary.run_id === item.run_id;
                  return (
                    <button
                      key={item.run_id}
                      type="button"
                      onClick={() => void handleSelectRun(item.run_id)}
                      className={cn(
                        "w-full cursor-pointer rounded-xl border px-3 py-2.5 text-left text-xs transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                        isSel
                          ? "border-primary/50 bg-primary-soft/55"
                          : "border-border bg-surface hover:bg-neutral",
                      )}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span className="line-clamp-1 font-semibold text-on-surface">
                          {item.title_vi}
                        </span>
                        <Badge variant={st.variant}>{st.label}</Badge>
                      </div>
                      <p className="mt-1 text-[11px] text-text-muted tabular-nums">
                        {item.used_steps}/{item.max_steps} bước · {item.used_tool_calls}/
                        {item.max_tool_calls} tra cứu · {formatDateTimeVi(item.created_at)}
                      </p>
                    </button>
                  );
                })
              )}
            </div>
          </section>
        </div>

        {/* Right Column: Run Detail, Steps & DAG Handoffs, Approvals & Citations */}
        <div className="space-y-5 lg:col-span-7">
          {!activeRun ? (
            <div className="rounded-2xl border border-dashed border-border bg-surface p-8 text-center">
              <GitBranch
                className="mx-auto h-8 w-8 text-primary/70"
                aria-hidden="true"
              />
              <p className="mt-2 text-sm font-semibold text-on-surface">
                Chưa chọn lượt chạy quy trình nào
              </p>
              <p className="mt-1 text-xs text-text-muted">
                Nhấn “Chạy quy trình” bên trái để chạy chuỗi kiểm tra theo từng chuyên trách, theo dõi gói bàn giao ngữ cảnh và phê duyệt các đề xuất phát sinh.
              </p>
            </div>
          ) : (
            <section
              data-testid="agent-run-detail-card"
              className="space-y-5 rounded-2xl border border-border bg-surface p-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
            >
              {/* Run Header */}
              <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border pb-4">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-semibold text-on-surface">
                      {activeRun.summary.title_vi}
                    </h3>
                    <Badge
                      variant={
                        getAgentRunStatusBadgeInfo(activeRun.summary.status).variant
                      }
                      data-testid="agent-active-run-status"
                    >
                      {activeRun.summary.status_label_vi}
                    </Badge>
                    <Badge
                      variant={
                        getVerificationBadgePresentation(
                          activeRun.summary.verification_status,
                        ).variant
                      }
                    >
                      {activeRun.summary.verification_label_vi}
                    </Badge>
                  </div>
                  <p className="text-xs text-text-muted tabular-nums">
                    {activeRun.summary.scope_summary_vi}
                    {activeRun.summary.pinned_snapshot_id
                      ? ` · Phiên chụp ${activeRun.summary.pinned_snapshot_id}`
                      : ""}{" "}
                    · {activeRun.summary.used_steps}/{activeRun.summary.max_steps} bước ·{" "}
                    {activeRun.summary.used_tool_calls}/{activeRun.summary.max_tool_calls} lượt đọc ·{" "}
                    <Clock className="inline h-3 w-3" aria-hidden="true" />{" "}
                    {formatNumberVi(activeRun.summary.timeout_seconds)} giây
                  </p>
                </div>

                {activeRun.can_cancel ? (
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={cancelBusy}
                    onClick={() => void handleCancelActiveRun()}
                    data-testid="agent-cancel-run-btn"
                    className="border-danger-border text-danger-text hover:bg-danger-bg"
                  >
                    <XCircle className="h-4 w-4" aria-hidden="true" />
                    <span>
                      {cancelBusy ? "Đang hủy..." : "Dừng quy trình"}
                    </span>
                  </Button>
                ) : null}
              </div>

              {/* Action Previews & Human-in-the-loop Gate */}
              {activeRun.proposals.length > 0 ? (
                <div className="space-y-3" data-testid="agent-proposals-list">
                  <h4 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-text-secondary">
                    <ClipboardCheck className="h-4 w-4 text-primary" aria-hidden="true" />
                    <span>Bản xem trước tác vụ & cổng phê duyệt</span>
                  </h4>

                  {decisionFeedback ? (
                    <p
                      role="status"
                      data-testid="agent-decision-feedback"
                      className="rounded-xl border border-secondary/35 bg-secondary-soft/45 px-3 py-2 text-xs font-medium text-on-surface"
                    >
                      {decisionFeedback}
                    </p>
                  ) : null}

                  {decisionError ? (
                    <p
                      role="alert"
                      className="rounded-xl border border-danger-border bg-danger-bg px-3 py-2 text-xs text-danger-text"
                    >
                      {decisionError}
                    </p>
                  ) : null}

                  {activeRun.proposals.map((prop) => {
                    const pBadge = getAgentActionStatusBadgeInfo(prop.status);
                    const isBusy = decisionBusyId === prop.action_id;
                    return (
                      <div
                        key={prop.action_id}
                        data-testid={`agent-proposal-card-${prop.action_id}`}
                        className={cn(
                          "space-y-2.5 rounded-xl border p-4 text-xs",
                          prop.status === "PENDING_APPROVAL"
                            ? "border-warning-border bg-warning-bg"
                            : prop.status === "BLOCKED_UNSUPPORTED"
                              ? "border-danger-border bg-danger-bg"
                              : "border-border bg-neutral/35",
                        )}
                      >
                        <div className="flex flex-wrap items-start justify-between gap-2">
                          <div>
                            <p className="text-sm font-semibold text-on-surface">
                              {prop.title_vi}
                            </p>
                            <p className="mt-0.5 text-text-secondary">
                              {prop.preview_summary_vi}
                            </p>
                          </div>
                          <Badge variant={pBadge.variant}>{pBadge.label}</Badge>
                        </div>

                        {prop.blocked_reason_vi ? (
                          <div className="flex items-start gap-2 rounded-lg border border-danger/25 bg-surface px-3 py-2 text-danger-text">
                            <Ban className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                            <span>{prop.blocked_reason_vi}</span>
                          </div>
                        ) : null}

                        {prop.status === "PENDING_APPROVAL" &&
                        prop.can_current_user_decide ? (
                          <div className="flex flex-wrap items-center gap-2 pt-1">
                            <Button
                              type="button"
                              variant="primary"
                              size="sm"
                              disabled={isBusy}
                              onClick={() => void handleApproveAction(prop.action_id)}
                              data-testid="agent-approve-action-btn"
                            >
                              <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>
                                {isBusy ? "Đang thực thi..." : "Phê duyệt & Thực thi"}
                              </span>
                            </Button>
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              disabled={isBusy}
                              onClick={() => void handleRejectAction(prop.action_id)}
                              data-testid="agent-reject-action-btn"
                            >
                              <XCircle className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Từ chối</span>
                            </Button>
                          </div>
                        ) : null}

                        {prop.status === "APPROVED_EXECUTED" &&
                        prop.executed_deep_link ? (
                          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-secondary/30 bg-surface px-3 py-2">
                            <span className="font-medium text-on-surface tabular-nums">
                              Đã thực thi ({prop.executed_resource_id})
                            </span>
                            <Link
                              href={prop.executed_deep_link}
                              data-testid="agent-executed-resource-link"
                              className="inline-flex items-center gap-1 font-semibold text-primary hover:underline"
                            >
                              <span>Mở kết quả đã tạo</span>
                              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                            </Link>
                          </div>
                        ) : null}
                      </div>
                    );
                  })}
                </div>
              ) : null}

              {/* Final Grounded Synthesis */}
              <div className="space-y-3 rounded-xl border border-border bg-neutral/30 p-4">
                <h4 className="text-xs font-semibold uppercase tracking-wide text-text-secondary">
                  Báo cáo tổng hợp có đối chiếu
                </h4>
                <p
                  data-testid="agent-run-summary-text"
                  className="whitespace-pre-line text-sm leading-relaxed text-on-surface"
                >
                  {activeRun.final_summary_text}
                </p>

                {activeRun.citations.length > 0 ? (
                  <div className="flex flex-wrap gap-2 pt-1">
                    {activeRun.citations.slice(0, 8).map((c) => (
                      <Link
                        key={c.cite_id}
                        href={c.deep_link_href}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1 text-xs text-on-surface hover:border-primary/50"
                      >
                        <span className="font-bold text-primary tabular-nums">
                          [{c.cite_id}]
                        </span>
                        <span className="font-medium">{c.label_vi}:</span>
                        <span className="font-semibold tabular-nums">
                          {c.formatted_value}
                        </span>
                      </Link>
                    ))}
                  </div>
                ) : null}

                {activeRun.document_citations.length > 0 ? (
                  <div className="flex flex-wrap gap-2 pt-1">
                    {activeRun.document_citations.map((dc) => {
                      const trust = getKnowledgeTrustBadgeInfo(dc.trust_tier);
                      return (
                        <Link
                          key={`${dc.doc_cite_id}-${dc.chunk_id}`}
                          href={dc.deep_link_href}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-secondary/35 bg-surface px-2.5 py-1 text-xs text-on-surface hover:border-secondary"
                        >
                          <BookOpenCheck
                            className="h-3.5 w-3.5 text-secondary"
                            aria-hidden="true"
                          />
                          <span className="font-bold text-secondary tabular-nums">
                            [{dc.doc_cite_id}]
                          </span>
                          <span className="truncate font-medium">{dc.title_vi}</span>
                          <span className="text-[11px] text-text-muted tabular-nums">
                            ({dc.version_label} · Tr.{dc.page_number})
                          </span>
                          <Badge variant={trust.variant}>{trust.label}</Badge>
                        </Link>
                      );
                    })}
                  </div>
                ) : null}
              </div>

              {/* Execution Steps & Typed DAG Handoffs */}
              <div className="space-y-2.5">
                <h4 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-text-secondary">
                  <Layers className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>Nhật ký từng bước & gói bàn giao có cấu trúc</span>
                </h4>

                <div className="space-y-2" data-testid="agent-steps-timeline">
                  {activeRun.steps.map((step) => (
                    <div
                      key={step.step_id}
                      className="rounded-xl border border-border bg-surface p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-bold text-primary tabular-nums">
                            #{step.step_order}
                          </span>
                          <span className="font-semibold text-on-surface">
                            {step.specialist_label_vi}
                          </span>
                          <Badge variant="neutral">{step.step_type_label_vi}</Badge>
                        </div>
                        <div className="flex items-center gap-2">
                          {step.latency_ms > 0 ? (
                            <span className="text-[11px] text-text-muted tabular-nums">
                              {formatNumberVi(step.latency_ms)} ms
                            </span>
                          ) : null}
                          <Badge
                            variant={
                              step.status === "SUCCEEDED"
                                ? "success"
                                : step.status === "ACCESS_DENIED" || step.status === "FAILED"
                                  ? "danger"
                                  : "warning"
                            }
                          >
                            {step.status_label_vi}
                          </Badge>
                        </div>
                      </div>

                      <p className="mt-1 text-text-secondary">{step.input_summary_vi}</p>
                      <p className="mt-0.5 font-medium text-on-surface">
                        {step.output_summary_vi}
                      </p>

                      {step.handoff_packet ? (
                        <div className="mt-2 flex flex-wrap items-center gap-1.5 rounded-lg border border-border bg-neutral/50 px-2.5 py-1.5 text-[11px] text-text-secondary tabular-nums">
                          <span>
                            Chuyển tiếp: {ROLE_LABELS_UI[step.handoff_packet.from_role] ?? step.handoff_packet.from_role} →{" "}
                            {ROLE_LABELS_UI[step.handoff_packet.to_role] ?? step.handoff_packet.to_role}
                          </span>
                          <span>·</span>
                          <span>
                            {step.handoff_packet.verified_cite_ids.length} mã số liệu
                          </span>
                          <span>·</span>
                          <span>
                            {step.handoff_packet.doc_cite_ids.length} mã tài liệu
                          </span>
                        </div>
                      ) : null}
                    </div>
                  ))}
                </div>
              </div>

              {activeRun.summary.status === "ABSTAINED" ? (
                <div className="flex items-start gap-2 rounded-xl border border-warning-border bg-warning-bg p-3 text-xs text-warning-text">
                  <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>
                    Quy trình đã tự động từ chối hoặc thu hẹp phạm vi thực thi để bảo vệ phân quyền và tính xác thực của số liệu.
                  </span>
                </div>
              ) : null}
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
