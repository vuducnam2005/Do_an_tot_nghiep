"use client";

import { useState, type FormEvent } from "react";
import {
  Activity,
  BarChart3,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Clock,
  Info,
  ShieldAlert,
} from "lucide-react";
import { OutcomeBeforeAfterChartCard } from "@/components/decisions/decision-charts";
import {
  classifyDecisionGovernanceError,
  DECISION_CONFOUNDER_OPTIONS,
  getEvaluationStatusMeta,
  getExecutionStatusLabel,
  getOutcomeVerdictMeta,
  getProposalTypeLabel,
  sanitizeDecisionTextVi,
} from "@/components/decisions/decision-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { HelpPopover } from "@/components/ui/popover";
import { Skeleton } from "@/components/ui/skeleton";
import { evaluateDecisionProposalOutcome } from "@/lib/api/client";
import {
  formatCurrency,
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { sanitizeBusinessNote } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  DecisionConfounderCode,
  DecisionExecutionStatus,
  DecisionOutcomeVerdict,
  DecisionProposalDetailResponse,
  DecisionWorkspaceResponse,
} from "@/types/decisions-governance";
import type { WindowDays } from "@/types/recommendations";

interface DecisionOutcomesTabProps {
  workspace: DecisionWorkspaceResponse | null;
  selectedProposalId: string | null;
  onSelectProposal: (proposalId: string | null) => void;
  detail: DecisionProposalDetailResponse | null;
  detailLoading: boolean;
  detailError: string;
  onProposalMutated: (detail: DecisionProposalDetailResponse) => void;
  onRefreshWorkspace: () => Promise<void>;
  onGoToProposalsTab: () => void;
}

const EXECUTION_STATUS_OPTIONS: readonly DecisionExecutionStatus[] = [
  "EXECUTED_AS_PLANNED",
  "PARTIALLY_EXECUTED",
  "DEVIATED",
  "NOT_STARTED",
  "CANCELLED",
];

function formatSignedDelta(val: number, suffix = "") {
  if (val > 0) return `+${formatNumberVi(val)}${suffix}`;
  if (val < 0) return `-${formatNumberVi(Math.abs(val))}${suffix}`;
  return `0${suffix}`;
}

function OutcomeEvaluationFormCard({
  detail,
  errorMsg,
  successMsg,
  onSetErrorMsg,
  onSetSuccessMsg,
  onProposalMutated,
  onRefreshWorkspace,
}: {
  detail: DecisionProposalDetailResponse;
  errorMsg: string;
  successMsg: string;
  onSetErrorMsg: (msg: string) => void;
  onSetSuccessMsg: (msg: string) => void;
  onProposalMutated: (detail: DecisionProposalDetailResponse) => void;
  onRefreshWorkspace: () => Promise<void>;
}) {
  const out = detail.outcome;
  const [expanded, setExpanded] = useState(!out);
  const [executionStatus, setExecutionStatus] =
    useState<DecisionExecutionStatus>(
      out?.execution_status ?? "EXECUTED_AS_PLANNED",
    );
  const [adherencePct, setAdherencePct] = useState(
    out ? String(out.adherence_pct) : "90",
  );
  const [windowDays, setWindowDays] = useState<WindowDays>(out?.window_days ?? 7);
  const [useCustomDates, setUseCustomDates] = useState(Boolean(out));
  const [baselineStart, setBaselineStart] = useState(
    out?.metrics_before.start_date ?? "",
  );
  const [baselineEnd, setBaselineEnd] = useState(
    out?.metrics_before.end_date ?? "",
  );
  const [outcomeStart, setOutcomeStart] = useState(
    out?.metrics_after.start_date ?? "",
  );
  const [outcomeEnd, setOutcomeEnd] = useState(
    out?.metrics_after.end_date ?? "",
  );
  const [selectedConfounders, setSelectedConfounders] = useState<
    DecisionConfounderCode[]
  >(
    out
      ? out.confounders
          .filter((c) => c.source === "USER_RECORDED")
          .map((c) => c.code)
      : [],
  );
  const [confounderNotes, setConfounderNotes] = useState("");
  const [verdictOverride, setVerdictOverride] = useState<
    "" | DecisionOutcomeVerdict
  >("");
  const [feedbackSummary, setFeedbackSummary] = useState(
    out?.feedback_summary ?? "",
  );
  const [lessonsLearned, setLessonsLearned] = useState(
    out?.lessons_learned ?? "",
  );
  const [saving, setSaving] = useState(false);

  const toggleConfounder = (code: DecisionConfounderCode) => {
    setSelectedConfounders((prev) =>
      prev.includes(code)
        ? prev.filter((item) => item !== code)
        : [...prev, code],
    );
  };

  const handleEvaluate = async (event: FormEvent) => {
    event.preventDefault();
    if (detail.proposal.status !== "APPROVED" || saving) return;
    setSaving(true);
    onSetErrorMsg("");
    onSetSuccessMsg("");
    try {
      const updated = await evaluateDecisionProposalOutcome(
        detail.proposal.proposal_id,
        {
          execution_status: executionStatus,
          adherence_pct: adherencePct,
          window_days: windowDays,
          baseline_start_date:
            useCustomDates && baselineStart ? baselineStart : null,
          baseline_end_date: useCustomDates && baselineEnd ? baselineEnd : null,
          outcome_start_date:
            useCustomDates && outcomeStart ? outcomeStart : null,
          outcome_end_date: useCustomDates && outcomeEnd ? outcomeEnd : null,
          selected_confounders: selectedConfounders,
          confounder_notes_vi: confounderNotes.trim() || null,
          outcome_verdict: verdictOverride || null,
          feedback_summary: feedbackSummary.trim() || null,
          lessons_learned: lessonsLearned.trim() || null,
        },
      );
      onSetSuccessMsg(
        "Đã cập nhật tình trạng thực hiện và đối chiếu số liệu trước–sau.",
      );
      onProposalMutated(updated);
      await onRefreshWorkspace();
    } catch (error) {
      onSetErrorMsg(classifyDecisionGovernanceError(error));
    } finally {
      setSaving(false);
    }
  };

  return (
    <Card
      data-testid="decision-outcome-form-card"
      data-proposal-id={detail.proposal.proposal_id}
    >
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle className="flex items-center gap-2 text-base">
              <Activity className="h-4 w-4 text-primary" aria-hidden="true" />
              <span>
                {out
                  ? "Cập nhật mức tuân thủ & Ghi nhận kết quả"
                  : "Ghi nhận kết quả sau thực hiện"}
              </span>
            </CardTitle>
            <CardDescription>
              Cập nhật tình trạng triển khai thực tế và yếu tố bên ngoài ảnh hưởng cho{" "}
              {detail.proposal.proposal_code}.
            </CardDescription>
          </div>
          {out ? (
            <Button
              type="button"
              size="sm"
              variant="outline"
              aria-expanded={expanded}
              onClick={() => setExpanded((prev) => !prev)}
            >
              <span>{expanded ? "Thu gọn biểu mẫu" : "Cập nhật đánh giá"}</span>
              {expanded ? (
                <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </Button>
          ) : null}
        </div>
      </CardHeader>

      {expanded ? (
        <CardContent>
          <form onSubmit={handleEvaluate} className="space-y-4">
            {errorMsg ? (
              <div
                role="alert"
                data-testid="outcome-form-error"
                className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs text-danger-text"
              >
                {errorMsg}
              </div>
            ) : null}
            {successMsg ? (
              <div
                role="status"
                data-testid="outcome-form-success"
                className="rounded-lg border border-success-border bg-success-bg px-3 py-2 text-xs text-success-text"
              >
                {successMsg}
              </div>
            ) : null}

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
              <div>
                <label
                  htmlFor="out-exec-status"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Tình trạng thực hiện *
                </label>
                <select
                  id="out-exec-status"
                  value={executionStatus}
                  onChange={(e) =>
                    setExecutionStatus(e.target.value as DecisionExecutionStatus)
                  }
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm"
                >
                  {EXECUTION_STATUS_OPTIONS.map((st) => (
                    <option key={st} value={st}>
                      {getExecutionStatusLabel(st)}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="out-adherence"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Mức độ thực hiện (%) *
                </label>
                <input
                  id="out-adherence"
                  type="number"
                  min={0}
                  max={100}
                  step="0.5"
                  required
                  value={adherencePct}
                  onChange={(e) => setAdherencePct(e.target.value)}
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm tabular-nums"
                />
              </div>

              <div>
                <label
                  htmlFor="out-window"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Khoảng thời gian theo dõi
                </label>
                <select
                  id="out-window"
                  value={windowDays}
                  onChange={(e) =>
                    setWindowDays(Number(e.target.value) as WindowDays)
                  }
                  className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-sm"
                >
                  <option value={7}>7 ngày</option>
                  <option value={14}>14 ngày</option>
                  <option value={30}>30 ngày</option>
                </select>
              </div>
            </div>

            <label className="inline-flex cursor-pointer items-center gap-2 text-xs text-on-surface">
              <input
                type="checkbox"
                checked={useCustomDates}
                onChange={(e) => setUseCustomDates(e.target.checked)}
                className="h-4 w-4 rounded"
              />
              <span>Chọn ngày trước và sau áp dụng cụ thể (hai kỳ không trùng nhau)</span>
            </label>

            {useCustomDates ? (
              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div>
                  <label
                    htmlFor="out-b-start"
                    className="mb-1 block text-xs text-text-secondary"
                  >
                    Đầu kỳ trước
                  </label>
                  <input
                    id="out-b-start"
                    type="date"
                    required={useCustomDates}
                    value={baselineStart}
                    onChange={(e) => setBaselineStart(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs tabular-nums"
                  />
                </div>
                <div>
                  <label
                    htmlFor="out-b-end"
                    className="mb-1 block text-xs text-text-secondary"
                  >
                    Cuối kỳ trước
                  </label>
                  <input
                    id="out-b-end"
                    type="date"
                    required={useCustomDates}
                    value={baselineEnd}
                    onChange={(e) => setBaselineEnd(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs tabular-nums"
                  />
                </div>
                <div>
                  <label
                    htmlFor="out-o-start"
                    className="mb-1 block text-xs text-text-secondary"
                  >
                    Đầu kỳ sau
                  </label>
                  <input
                    id="out-o-start"
                    type="date"
                    required={useCustomDates}
                    value={outcomeStart}
                    onChange={(e) => setOutcomeStart(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs tabular-nums"
                  />
                </div>
                <div>
                  <label
                    htmlFor="out-o-end"
                    className="mb-1 block text-xs text-text-secondary"
                  >
                    Cuối kỳ sau
                  </label>
                  <input
                    id="out-o-end"
                    type="date"
                    required={useCustomDates}
                    value={outcomeEnd}
                    onChange={(e) => setOutcomeEnd(e.target.value)}
                    className="h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs tabular-nums"
                  />
                </div>
              </div>
            ) : null}

            <div className="space-y-2">
              <span className="block text-xs font-medium text-text-secondary">
                Yếu tố bên ngoài ảnh hưởng trong thời gian theo dõi (tùy chọn)
              </span>
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {DECISION_CONFOUNDER_OPTIONS.map((opt) => (
                  <label
                    key={opt.code}
                    className="flex cursor-pointer items-start gap-2 rounded-lg border border-border p-2.5 text-xs text-on-surface hover:bg-neutral/50"
                  >
                    <input
                      type="checkbox"
                      checked={selectedConfounders.includes(opt.code)}
                      onChange={() => toggleConfounder(opt.code)}
                      className="mt-0.5 h-4 w-4 rounded"
                    />
                    <span>{opt.label}</span>
                  </label>
                ))}
              </div>
              <input
                type="text"
                value={confounderNotes}
                onChange={(e) => setConfounderNotes(e.target.value)}
                placeholder="Ghi chú thêm về thời tiết, sự kiện hoặc chương trình bên ngoài..."
                className="h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs"
              />
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="out-feedback"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Nhận xét thực tế tại cửa hàng
                </label>
                <textarea
                  id="out-feedback"
                  rows={2}
                  value={feedbackSummary}
                  onChange={(e) => setFeedbackSummary(e.target.value)}
                  className="w-full rounded-lg border border-border-strong bg-surface px-3 py-2 text-xs"
                />
              </div>
              <div>
                <label
                  htmlFor="out-lessons"
                  className="mb-1 block text-xs font-medium text-text-secondary"
                >
                  Bài học rút ra cho lần sau
                </label>
                <textarea
                  id="out-lessons"
                  rows={2}
                  value={lessonsLearned}
                  onChange={(e) => setLessonsLearned(e.target.value)}
                  className="w-full rounded-lg border border-border-strong bg-surface px-3 py-2 text-xs"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2 text-xs">
                <BarChart3 className="h-4 w-4 text-text-muted" aria-hidden="true" />
                <select
                  aria-label="Kết luận quan sát"
                  value={verdictOverride}
                  onChange={(e) =>
                    setVerdictOverride(
                      e.target.value as "" | DecisionOutcomeVerdict,
                    )
                  }
                  className="h-9 rounded-lg border border-border-strong bg-surface px-2.5 text-xs"
                >
                  <option value="">Tự tổng hợp theo chênh lệch trước–sau</option>
                  <option value="POSITIVE_OBSERVED">Tăng so với kỳ trước</option>
                  <option value="NEUTRAL_OR_MIXED">Biến động trung tính</option>
                  <option value="NEGATIVE_OBSERVED">Giảm so với kỳ trước</option>
                  <option value="INCONCLUSIVE">Chưa kết luận được</option>
                </select>
              </div>

              <Button
                type="submit"
                size="sm"
                data-testid="outcome-evaluate-submit-btn"
                disabled={saving}
              >
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                <span>{saving ? "Đang lưu..." : "Lưu theo dõi kết quả"}</span>
              </Button>
            </div>
          </form>
        </CardContent>
      ) : null}
    </Card>
  );
}

export function DecisionOutcomesTab({
  workspace,
  selectedProposalId,
  onSelectProposal,
  detail,
  detailLoading,
  detailError,
  onProposalMutated,
  onRefreshWorkspace,
  onGoToProposalsTab,
}: DecisionOutcomesTabProps) {
  const [errorMsg, setErrorMsg] = useState("");
  const [successMsg, setSuccessMsg] = useState("");

  const handleSelectOutcomeProposal = (pid: string | null) => {
    if (pid !== selectedProposalId) {
      setErrorMsg("");
      setSuccessMsg("");
    }
    onSelectProposal(pid);
  };

  const approvedProposals = (workspace?.proposals ?? []).filter(
    (item) => item.status === "APPROVED",
  );

  return (
    <div className="space-y-5">
      <div
        data-testid="outcomes-non-causal-banner"
        className="flex items-center gap-1.5 text-xs text-text-secondary"
      >
        <span>So sánh trước và sau quyết định, chỉ để tham khảo.</span>
        <HelpPopover label="Cách so sánh trước và sau" align="start">
          <p>
            Hai khoảng thời gian trước và sau được tách riêng, không chồng lấn. Mùa vụ, ngày lễ hoặc
            thị trường cũng làm số liệu thay đổi, nên không khẳng định quyết định là nguyên nhân duy
            nhất.
          </p>
        </HelpPopover>
      </div>

      {approvedProposals.length === 0 ? (
        <Card className="border-dashed bg-neutral">
          <CardContent className="flex flex-col items-center justify-center py-12 text-center">
            <Clock className="h-8 w-8 text-text-muted" aria-hidden="true" />
            <p className="mt-2 text-sm font-semibold text-on-surface">
              Chưa có quyết định nào đã phê duyệt để theo dõi kết quả
            </p>
            <p className="mt-1 max-w-md text-xs text-text-secondary">
              Sau khi đề xuất được phê duyệt và triển khai, kết quả trước và sau khi thực hiện sẽ hiển thị tại đây.
            </p>
            <Button
              type="button"
              size="sm"
              variant="outline"
              className="mt-4"
              onClick={onGoToProposalsTab}
            >
              Mở mục Đang thực hiện
            </Button>
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-6 lg:grid-cols-12 items-start">
          {/* Approved decisions selector */}
          <div className="space-y-2.5 lg:col-span-4">
            <p className="text-xs font-semibold uppercase tracking-wide text-text-muted">
              Quyết định đã duyệt ({approvedProposals.length})
            </p>
            {approvedProposals.map((item) => {
              const isSelected = selectedProposalId === item.proposal_id;
              const verdictMeta = item.outcome_verdict
                ? getOutcomeVerdictMeta(item.outcome_verdict)
                : null;
              return (
                <button
                  key={item.proposal_id}
                  type="button"
                  data-testid={`outcome-selector-${item.proposal_id}`}
                  onClick={() => handleSelectOutcomeProposal(item.proposal_id)}
                  className={cn(
                    "w-full cursor-pointer rounded-xl border p-3.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    isSelected
                      ? "border-primary bg-primary-soft/45 ring-1 ring-primary/20"
                      : "border-border bg-surface hover:bg-neutral/70",
                  )}
                >
                  <div className="flex items-start justify-between gap-2">
                    <div className="min-w-0">
                      <span className="text-[11px] text-text-muted">
                        {item.proposal_code} ·{" "}
                        {getProposalTypeLabel(item.proposal_type)}
                      </span>
                      <p className="mt-0.5 text-sm font-semibold text-on-surface">
                        {item.title}
                      </p>
                    </div>
                    {verdictMeta ? (
                      <Badge variant={verdictMeta.variant}>{verdictMeta.label}</Badge>
                    ) : (
                      <Badge variant="neutral">Chưa ghi nhận</Badge>
                    )}
                  </div>
                  <p className="mt-1.5 text-xs text-text-secondary">
                    {item.scope_summary_vi}
                  </p>
                  <p className="mt-1 text-[11px] text-text-muted tabular-nums">
                    Duyệt lúc:{" "}
                    {item.decided_at ? formatDateTimeVi(item.decided_at) : "—"}
                  </p>
                </button>
              );
            })}
          </div>

          {/* Outcome Chart + Comparison Table + Form */}
          <div className="space-y-4 lg:col-span-8">
            {detailLoading ? (
              <Skeleton className="h-80 w-full rounded-xl" />
            ) : detailError ? (
              <Card className="border-danger-border bg-danger-bg/50" role="alert">
                <CardContent className="p-4 text-xs text-danger-text">
                  {detailError}
                </CardContent>
              </Card>
            ) : detail && detail.proposal.status !== "APPROVED" ? (
              <Card className="border-border bg-neutral">
                <CardContent className="p-6 text-center text-xs text-text-secondary">
                  Vui lòng chọn một quyết định đã phê duyệt ở danh sách bên trái để xem hoặc ghi nhận kết quả.
                </CardContent>
              </Card>
            ) : detail ? (
              <>
                {detail.outcome ? (
                  <Card
                    data-testid="decision-outcome-result-card"
                    data-proposal-id={detail.proposal.proposal_id}
                  >
                    <CardHeader className="pb-3">
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge
                          variant={
                            getOutcomeVerdictMeta(detail.outcome.outcome_verdict)
                              .variant
                          }
                        >
                          {
                            getOutcomeVerdictMeta(detail.outcome.outcome_verdict)
                              .label
                          }
                        </Badge>
                        <Badge
                          variant={
                            getEvaluationStatusMeta(
                              detail.outcome.evaluation_status,
                            ).variant
                          }
                        >
                          {
                            getEvaluationStatusMeta(
                              detail.outcome.evaluation_status,
                            ).label
                          }
                        </Badge>
                        <Badge variant="neutral">
                          Tuân thủ: {detail.outcome.adherence_pct}% (
                          {getExecutionStatusLabel(detail.outcome.execution_status)})
                        </Badge>
                      </div>
                      <CardTitle className="mt-1.5 text-base">
                        {detail.proposal.title}
                      </CardTitle>
                      <CardDescription>
                        {detail.proposal.scope_summary_vi} · Cập nhật:{" "}
                        {formatDateTimeVi(detail.outcome.evaluated_at)}
                      </CardDescription>
                    </CardHeader>

                    <CardContent className="space-y-4">
                      {/* Visual Before vs After Chart */}
                      <OutcomeBeforeAfterChartCard
                        outcome={detail.outcome}
                        approvedAt={detail.proposal.decided_at}
                      />

                      {/* Clean Comparison Table */}
                      <div className="overflow-x-auto rounded-xl border border-border">
                        <table className="w-full min-w-[480px] border-collapse text-xs">
                          <thead>
                            <tr className="border-b border-border bg-neutral text-left text-text-secondary">
                              <th className="px-3.5 py-2.5 font-semibold">Chỉ số</th>
                              <th className="px-3.5 py-2.5 text-right font-semibold tabular-nums">
                                Kỳ trước ({formatDateVi(detail.outcome.metrics_before.start_date)} –{" "}
                                {formatDateVi(detail.outcome.metrics_before.end_date)})
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold tabular-nums">
                                Kỳ sau ({formatDateVi(detail.outcome.metrics_after.start_date)} –{" "}
                                {formatDateVi(detail.outcome.metrics_after.end_date)})
                              </th>
                              <th className="px-3.5 py-2.5 text-right font-semibold">
                                Chênh lệch
                              </th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border tabular-nums">
                            <tr>
                              <td className="px-3.5 py-2.5 font-medium text-on-surface">
                                Doanh thu
                              </td>
                              <td className="px-3.5 py-2.5 text-right">
                                {formatCurrency(
                                  detail.outcome.metrics_before.revenue_vnd,
                                  "VND",
                                )}
                              </td>
                              <td className="px-3.5 py-2.5 text-right font-semibold text-on-surface">
                                {formatCurrency(
                                  detail.outcome.metrics_after.revenue_vnd,
                                  "VND",
                                )}
                              </td>
                              <td
                                className={cn(
                                  "px-3.5 py-2.5 text-right font-semibold",
                                  detail.outcome.delta_summary.revenue_delta_vnd > 0
                                    ? "text-success-text"
                                    : detail.outcome.delta_summary.revenue_delta_vnd < 0
                                      ? "text-danger-text"
                                      : "text-on-surface",
                                )}
                              >
                                {formatSignedDelta(
                                  detail.outcome.delta_summary.revenue_delta_vnd,
                                  " ₫",
                                )}
                                {detail.outcome.delta_summary.revenue_delta_pct !== null
                                  ? ` (${detail.outcome.delta_summary.revenue_delta_pct >= 0 ? "+" : ""}${detail.outcome.delta_summary.revenue_delta_pct.toFixed(1).replace(".", ",")}%)`
                                  : ""}
                              </td>
                            </tr>
                            <tr>
                              <td className="px-3.5 py-2.5 font-medium text-on-surface">
                                Số đơn hàng
                              </td>
                              <td className="px-3.5 py-2.5 text-right">
                                {formatNumberVi(
                                  detail.outcome.metrics_before.orders_count,
                                )}
                              </td>
                              <td className="px-3.5 py-2.5 text-right font-semibold text-on-surface">
                                {formatNumberVi(
                                  detail.outcome.metrics_after.orders_count,
                                )}
                              </td>
                              <td className="px-3.5 py-2.5 text-right">
                                {formatSignedDelta(
                                  detail.outcome.delta_summary.orders_delta,
                                )}
                              </td>
                            </tr>
                            <tr>
                              <td className="px-3.5 py-2.5 font-medium text-on-surface">
                                Số lượng bán
                              </td>
                              <td className="px-3.5 py-2.5 text-right">
                                {formatNumberVi(
                                  detail.outcome.metrics_before.units_sold,
                                )}
                              </td>
                              <td className="px-3.5 py-2.5 text-right font-semibold text-on-surface">
                                {formatNumberVi(
                                  detail.outcome.metrics_after.units_sold,
                                )}
                              </td>
                              <td className="px-3.5 py-2.5 text-right">
                                {formatSignedDelta(
                                  detail.outcome.delta_summary.units_delta,
                                )}
                              </td>
                            </tr>
                            <tr>
                              <td className="px-3.5 py-2.5 font-medium text-on-surface">
                                Ngày có giao dịch
                              </td>
                              <td className="px-3.5 py-2.5 text-right">
                                {detail.outcome.metrics_before.observed_days}/
                                {detail.outcome.metrics_before.expected_days} ngày
                              </td>
                              <td className="px-3.5 py-2.5 text-right">
                                {detail.outcome.metrics_after.observed_days}/
                                {detail.outcome.metrics_after.expected_days} ngày
                              </td>
                              <td className="px-3.5 py-2.5 text-right">—</td>
                            </tr>
                          </tbody>
                        </table>
                      </div>

                      {/* Real-world feedback & lessons learned */}
                      {(detail.outcome.feedback_summary ||
                        detail.outcome.lessons_learned) ? (
                        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 text-xs">
                          {detail.outcome.feedback_summary ? (
                            <div className="rounded-lg border border-border bg-neutral/60 p-3">
                              <p className="font-semibold text-on-surface">
                                Nhận xét tại cửa hàng
                              </p>
                              <p className="mt-1 text-text-secondary">
                                {detail.outcome.feedback_summary}
                              </p>
                            </div>
                          ) : null}
                          {detail.outcome.lessons_learned ? (
                            <div className="rounded-lg border border-border bg-neutral/60 p-3">
                              <p className="font-semibold text-on-surface">
                                Bài học rút ra
                              </p>
                              <p className="mt-1 text-text-secondary">
                                {detail.outcome.lessons_learned}
                              </p>
                            </div>
                          ) : null}
                        </div>
                      ) : null}

                      {/* Confounders in plain Vietnamese */}
                      <div className="space-y-2">
                        <p className="text-xs font-semibold text-on-surface">
                          Yếu tố bối cảnh cần lưu ý ({detail.outcome.confounders.length})
                        </p>
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 text-xs">
                          {detail.outcome.confounders.map((conf) => (
                            <div
                              key={conf.code}
                              className="rounded-lg border border-border bg-surface p-2.5"
                            >
                              <div className="flex items-center justify-between gap-2">
                                <span className="font-semibold text-on-surface">
                                  {sanitizeDecisionTextVi(conf.label_vi)}
                                </span>
                                <Badge
                                  variant={
                                    conf.source === "AUTO_DETECTED"
                                      ? "warning"
                                      : "teal"
                                  }
                                >
                                  {conf.source === "AUTO_DETECTED"
                                    ? "Hệ thống ghi nhận"
                                    : "Quản lý ghi thêm"}
                                </Badge>
                              </div>
                              <p className="mt-1 text-text-secondary">
                                {sanitizeBusinessNote(
                                  sanitizeDecisionTextVi(conf.detail_vi),
                                )}
                              </p>
                            </div>
                          ))}
                        </div>
                      </div>

                      <div className="flex items-start gap-2 rounded-lg border border-border bg-neutral/70 p-3 text-xs text-text-secondary">
                        <ShieldAlert
                          className="mt-0.5 h-4 w-4 shrink-0 text-text-muted"
                          aria-hidden="true"
                        />
                        <p>
                          {sanitizeDecisionTextVi(
                            sanitizeBusinessNote(
                              detail.outcome.causal_disclosure_vi,
                            ),
                          )}
                        </p>
                      </div>
                    </CardContent>
                  </Card>
                ) : null}

                {workspace?.can_propose ? (
                  <OutcomeEvaluationFormCard
                    key={`${detail.proposal.proposal_id}-${detail.outcome?.outcome_id ?? "new"}-${detail.outcome?.evaluated_at ?? ""}`}
                    detail={detail}
                    errorMsg={errorMsg}
                    successMsg={successMsg}
                    onSetErrorMsg={setErrorMsg}
                    onSetSuccessMsg={setSuccessMsg}
                    onProposalMutated={onProposalMutated}
                    onRefreshWorkspace={onRefreshWorkspace}
                  />
                ) : (
                  <Card className="bg-neutral">
                    <CardContent className="flex items-center gap-2 p-4 text-xs text-text-secondary">
                      <Info className="h-4 w-4 shrink-0" aria-hidden="true" />
                      <span>Tài khoản chỉ xem không thể cập nhật đánh giá thực hiện.</span>
                    </CardContent>
                  </Card>
                )}
              </>
            ) : null}
          </div>
        </div>
      )}
    </div>
  );
}
