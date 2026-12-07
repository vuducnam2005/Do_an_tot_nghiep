"use client";

import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ClipboardCheck,
  Clock,
  Coins,
  DatabaseZap,
  FileCheck2,
  Gauge,
  History,
  Layers,
  Play,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Sparkles,
  ThumbsDown,
  ThumbsUp,
  Trash2,
} from "lucide-react";
import {
  formatHonestCostUsd,
  formatHonestTokenCount,
  formatServiceProfileLabel,
  getEvalReviewStatusBadgeInfo,
  getEvalVerdictBadgeInfo,
} from "@/components/assistant/assistant-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  activateAiPromptVersion,
  createAiModelPricingRate,
  createAiPromptVersion,
  fetchAiEvalRunDetail,
  purgeAiResponseCache,
  reviewAiEvalCase,
  reviewAiMessageFeedback,
  submitAssistantMessageFeedback,
  triggerAiEvalRun,
  updateAiGovernancePolicy,
} from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  AiEvalRunDetailResponse,
  AiLlmopsWorkspaceResponse,
  AiMessageFeedbackItem,
  AssistantTurnTelemetrySummary,
  EvalExecutionModeType,
  FeedbackRatingType,
  FeedbackReasonCodeType,
  PromptKeyType,
} from "@/types/ai";

const FEEDBACK_REASONS: readonly {
  code: FeedbackReasonCodeType;
  label: string;
}[] = [
  { code: "ACCURATE_USEFUL", label: "Số liệu khớp và dễ hiểu" },
  { code: "NUMBER_CONCERN", label: "Cần kiểm tra lại con số trích dẫn" },
  { code: "MISSING_CONTEXT", label: "Chưa đủ chiều phân tích mong muốn" },
  { code: "UNCLEAR_WORDING", label: "Cách diễn đạt còn dài hoặc khó theo dõi" },
  { code: "OTHER", label: "Góp ý vận hành khác" },
];

export function AssistantTurnTelemetryPills({
  telemetry,
}: {
  telemetry: AssistantTurnTelemetrySummary | null | undefined;
}) {
  if (!telemetry) {
    return null;
  }
  return (
    <div
      data-testid="assistant-turn-telemetry"
      className="flex flex-wrap gap-2 text-[11px] tabular-nums"
    >
      <span className="rounded-md border border-border bg-surface px-2 py-1">
        Thời gian phản hồi: <strong>{formatNumberVi(telemetry.latency_ms)} ms</strong>
      </span>
      {telemetry.cache_hit ? (
        <span
          data-testid="assistant-cache-hit-pill"
          className="rounded-md border border-secondary/40 bg-secondary-soft px-2 py-1 font-medium text-secondary"
        >
          Phản hồi từ bộ nhớ đệm
        </span>
      ) : null}
    </div>
  );
}

export function AssistantMessageFeedbackBar({
  messageId,
  existingFeedback,
  onFeedbackSaved,
}: {
  messageId: string;
  existingFeedback: AiMessageFeedbackItem | null | undefined;
  onFeedbackSaved: (feedback: AiMessageFeedbackItem) => void;
}) {
  const [composerOpen, setComposerOpen] = useState(false);
  const [rating, setRating] = useState<FeedbackRatingType>(
    existingFeedback?.rating ?? "HELPFUL",
  );
  const [reasonCode, setReasonCode] = useState<FeedbackReasonCodeType>(
    existingFeedback?.reason_code ?? "ACCURATE_USEFUL",
  );
  const [note, setNote] = useState<string>(existingFeedback?.scrubbed_note ?? "");
  const [saving, setSaving] = useState(false);
  const [errorText, setErrorText] = useState<string>("");

  const handleQuickRate = async (nextRating: FeedbackRatingType) => {
    if (nextRating === "NEEDS_IMPROVEMENT" && !composerOpen) {
      setRating("NEEDS_IMPROVEMENT");
      setReasonCode("NUMBER_CONCERN");
      setComposerOpen(true);
      return;
    }
    setSaving(true);
    setErrorText("");
    try {
      const saved = await submitAssistantMessageFeedback(messageId, {
        rating: nextRating,
        reason_code:
          nextRating === "HELPFUL" ? "ACCURATE_USEFUL" : reasonCode,
        note: note.trim(),
      });
      onFeedbackSaved(saved);
      setComposerOpen(false);
    } catch (err) {
      setErrorText(formatUserFacingError(err));
    } finally {
      setSaving(false);
    }
  };

  const handleFormSave = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (saving) return;
    setSaving(true);
    setErrorText("");
    try {
      const saved = await submitAssistantMessageFeedback(messageId, {
        rating,
        reason_code: reasonCode,
        note: note.trim(),
      });
      onFeedbackSaved(saved);
      setComposerOpen(false);
    } catch (err) {
      setErrorText(formatUserFacingError(err));
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      data-testid="assistant-message-feedback-bar"
      className="mt-3 border-t border-border/60 pt-3 text-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-text-muted">Đánh giá câu trả lời:</span>
          <button
            type="button"
            disabled={saving}
            onClick={() => void handleQuickRate("HELPFUL")}
            data-testid="assistant-feedback-helpful-btn"
            className={cn(
              "inline-flex cursor-pointer items-center gap-1 rounded-lg border px-2.5 py-1 font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              existingFeedback?.rating === "HELPFUL"
                ? "border-success-border bg-success-bg text-success-text"
                : "border-border bg-neutral text-text-secondary hover:bg-surface-subtle",
            )}
          >
            <ThumbsUp className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Hữu ích</span>
          </button>

          <button
            type="button"
            disabled={saving}
            onClick={() => {
              setRating("NEEDS_IMPROVEMENT");
              if (reasonCode === "ACCURATE_USEFUL") {
                setReasonCode("NUMBER_CONCERN");
              }
              setComposerOpen((prev) => !prev);
            }}
            data-testid="assistant-feedback-improve-btn"
            className={cn(
              "inline-flex cursor-pointer items-center gap-1 rounded-lg border px-2.5 py-1 font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              existingFeedback?.rating === "NEEDS_IMPROVEMENT"
                ? "border-warning-border bg-warning-bg text-warning-text"
                : "border-border bg-neutral text-text-secondary hover:bg-surface-subtle",
            )}
          >
            <ThumbsDown className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Cần cải thiện</span>
          </button>
        </div>

        {existingFeedback ? (
          <div className="flex flex-wrap items-center gap-1.5">
            <Badge
              variant={
                existingFeedback.rating === "HELPFUL" ? "success" : "warning"
              }
              data-testid="assistant-feedback-saved-badge"
            >
              Đã ghi nhận: {existingFeedback.rating_label_vi}
            </Badge>
            {existingFeedback.review_status !== "OPEN" ? (
              <Badge variant="teal">{existingFeedback.review_status_label_vi}</Badge>
            ) : null}
          </div>
        ) : null}
      </div>

      {composerOpen ? (
        <form
          onSubmit={(e) => void handleFormSave(e)}
          className="mt-2.5 space-y-2.5 rounded-xl border border-border bg-neutral/50 p-3"
        >
          <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
            <div>
              <label className="block text-[11px] font-medium text-text-secondary">
                Mức đánh giá
              </label>
              <div className="relative mt-1">
                <select
                  value={rating}
                  onChange={(e) => setRating(e.target.value as FeedbackRatingType)}
                  className="h-8 w-full appearance-none rounded-lg border border-border-strong bg-surface pr-8 pl-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <option value="HELPFUL">Hữu ích & rõ ràng</option>
                  <option value="NEEDS_IMPROVEMENT">Cần kiểm tra / cải thiện</option>
                </select>
                <ChevronDown
                  className="pointer-events-none absolute top-1/2 right-2.5 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                  aria-hidden="true"
                />
              </div>
            </div>
            <div>
              <label className="block text-[11px] font-medium text-text-secondary">
                Nhóm lý do chính
              </label>
              <div className="relative mt-1">
                <select
                  value={reasonCode}
                  onChange={(e) =>
                    setReasonCode(e.target.value as FeedbackReasonCodeType)
                  }
                  className="h-8 w-full appearance-none rounded-lg border border-border-strong bg-surface pr-8 pl-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  {FEEDBACK_REASONS.map((r) => (
                    <option key={r.code} value={r.code}>
                      {r.label}
                    </option>
                  ))}
                </select>
                <ChevronDown
                  className="pointer-events-none absolute top-1/2 right-2.5 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                  aria-hidden="true"
                />
              </div>
            </div>
          </div>

          <div>
            <label className="block text-[11px] font-medium text-text-secondary">
              Ghi chú bổ sung (tự động ẩn thông tin định danh cá nhân)
            </label>
            <input
              type="text"
              maxLength={300}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              placeholder="Ví dụ: Cần tách rõ doanh thu theo từng kênh bán..."
              className="mt-1 h-8 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
            />
          </div>

          <div className="flex justify-end gap-2">
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setComposerOpen(false)}
            >
              Hủy
            </Button>
            <Button
              type="submit"
              size="sm"
              variant="primary"
              disabled={saving}
              data-testid="assistant-feedback-submit-btn"
            >
              {saving ? "Đang gửi..." : "Lưu đánh giá"}
            </Button>
          </div>
        </form>
      ) : null}

      {errorText ? (
        <p className="mt-1.5 text-xs text-danger-text" role="alert">
          {errorText}
        </p>
      ) : null}
    </div>
  );
}

export interface AssistantOperationsPanelProps {
  workspace: AiLlmopsWorkspaceResponse | null;
  loading: boolean;
  error: string;
  onReload: () => void;
}

export function AssistantOperationsPanel({
  workspace,
  loading,
  error,
  onReload,
}: AssistantOperationsPanelProps) {
  const [showNewPromptForm, setShowNewPromptForm] = useState(false);
  const [promptKeyDraft, setPromptKeyDraft] =
    useState<PromptKeyType>("CONVERSATIONAL_BI");
  const [promptTitleDraft, setPromptTitleDraft] = useState("");
  const [promptBodyDraft, setPromptBodyDraft] = useState("");
  const [promptNoteDraft, setPromptNoteDraft] = useState("");
  const [activateImmediately, setActivateImmediately] = useState(true);
  const [promptBusy, setPromptBusy] = useState(false);
  const [promptNotice, setPromptNotice] = useState("");

  const [dailyUserLimit, setDailyUserLimit] = useState<number | null>(null);
  const [dailyNsLimit, setDailyNsLimit] = useState<number | null>(null);
  const [tokenBudgetDraft, setTokenBudgetDraft] = useState<string | null>(null);
  const [costBudgetDraft, setCostBudgetDraft] = useState<string | null>(null);
  const [cacheEnabledDraft, setCacheEnabledDraft] = useState<boolean | null>(
    null,
  );
  const [cacheTtlDraft, setCacheTtlDraft] = useState<number | null>(null);
  const [policyBusy, setPolicyBusy] = useState(false);
  const [policyNotice, setPolicyNotice] = useState("");

  const [pricingPattern, setPricingPattern] = useState("3.5-flash-lite");
  const [inputPriceUsd, setInputPriceUsd] = useState("0.10");
  const [outputPriceUsd, setOutputPriceUsd] = useState("0.40");
  const [effectiveFrom, setEffectiveFrom] = useState("2026-01-01T00:00");
  const [pricingNote, setPricingNote] = useState(
    "Biểu giá chuẩn theo ngày hiệu lực",
  );
  const [pricingBusy, setPricingBusy] = useState(false);
  const [pricingNotice, setPricingNotice] = useState("");

  const [feedbackBusyId, setFeedbackBusyId] = useState<string>("");

  if (loading && !workspace) {
    return (
      <div
        className="space-y-4"
        aria-label="Đang tải không gian vận hành trợ lý"
      >
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Skeleton className="h-28 w-full rounded-2xl" />
          <Skeleton className="h-28 w-full rounded-2xl" />
          <Skeleton className="h-28 w-full rounded-2xl" />
          <Skeleton className="h-28 w-full rounded-2xl" />
        </div>
        <Skeleton className="h-72 w-full rounded-2xl" />
      </div>
    );
  }

  if (error || !workspace) {
    return (
      <div
        role="alert"
        className="rounded-2xl border border-danger-border bg-danger-bg/60 p-5 text-sm text-danger-text"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-start gap-2.5">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">
                Không thể tải dữ liệu vận hành trợ lý phân tích
              </p>
              <p className="mt-0.5 text-xs">
                {error || "Vui lòng kiểm tra kết nối và bấm Thử lại."}
              </p>
            </div>
          </div>
          <Button type="button" size="sm" variant="outline" onClick={onReload}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Thử lại</span>
          </Button>
        </div>
      </div>
    );
  }

  const u7 = workspace.usage_7d;
  const gov = workspace.governance_policy;

  const effectiveDailyUser = dailyUserLimit ?? gov.daily_requests_per_user;
  const effectiveDailyNs = dailyNsLimit ?? gov.daily_provider_calls_namespace;
  const effectiveTokenBudget =
    tokenBudgetDraft !== null
      ? tokenBudgetDraft
      : gov.daily_known_token_budget !== null
        ? String(gov.daily_known_token_budget)
        : "";
  const effectiveCostBudget =
    costBudgetDraft !== null
      ? costBudgetDraft
      : gov.daily_known_cost_budget_usd !== null
        ? String(gov.daily_known_cost_budget_usd)
        : "";
  const effectiveCacheEnabled =
    cacheEnabledDraft !== null ? cacheEnabledDraft : gov.cache_enabled;
  const effectiveCacheTtl = cacheTtlDraft ?? gov.cache_ttl_seconds;

  const openPromptCreator = (key: PromptKeyType) => {
    const activeForKey = workspace.prompt_versions.find(
      (v) => v.prompt_key === key && v.status === "ACTIVE",
    );
    setPromptKeyDraft(key);
    setPromptTitleDraft(
      key === "CONVERSATIONAL_BI"
        ? "Bộ chỉ dẫn Hội thoại phân tích tăng cường kiểm soát trích dẫn"
        : "Bộ chỉ dẫn Tóm tắt nhanh cô đọng cho điều hành",
    );
    setPromptBodyDraft(activeForKey?.template_body ?? "");
    setPromptNoteDraft("Cập nhật quy tắc trình bày ngắn gọn và kiểm chứng dẫn nguồn");
    setPromptNotice("");
    setShowNewPromptForm(true);
  };

  const handleCreatePromptVersion = async (
    e: React.FormEvent<HTMLFormElement>,
  ) => {
    e.preventDefault();
    if (promptBusy) return;
    setPromptBusy(true);
    setPromptNotice("");
    try {
      const created = await createAiPromptVersion({
        prompt_key: promptKeyDraft,
        title_vi: promptTitleDraft,
        template_body: promptBodyDraft,
        change_note: promptNoteDraft,
        activate_immediately: activateImmediately,
      });
      setPromptNotice(
        `Đã lưu phiên bản ${created.version_label} (${created.status_label_vi}).`,
      );
      setShowNewPromptForm(false);
      onReload();
    } catch (err) {
      setPromptNotice(formatUserFacingError(err));
    } finally {
      setPromptBusy(false);
    }
  };

  const handleActivateVersion = async (versionId: string, label: string) => {
    if (promptBusy) return;
    setPromptBusy(true);
    setPromptNotice("");
    try {
      await activateAiPromptVersion(versionId, {
        reason_note: `Chuyển phiên bản đang áp dụng sang ${label}`,
      });
      setPromptNotice(`Đã chuyển sang áp dụng phiên bản ${label}.`);
      onReload();
    } catch (err) {
      setPromptNotice(formatUserFacingError(err));
    } finally {
      setPromptBusy(false);
    }
  };

  const handleSaveGovernancePolicy = async (
    e: React.FormEvent<HTMLFormElement>,
  ) => {
    e.preventDefault();
    if (policyBusy) return;
    setPolicyBusy(true);
    setPolicyNotice("");
    try {
      const parsedTok = effectiveTokenBudget.trim()
        ? Number(effectiveTokenBudget.trim())
        : null;
      const parsedCost = effectiveCostBudget.trim()
        ? Number(effectiveCostBudget.trim())
        : null;
      await updateAiGovernancePolicy({
        daily_requests_per_user: effectiveDailyUser,
        daily_provider_calls_namespace: effectiveDailyNs,
        daily_known_token_budget:
          parsedTok !== null && Number.isFinite(parsedTok) ? parsedTok : null,
        daily_known_cost_budget_usd:
          parsedCost !== null && Number.isFinite(parsedCost) ? parsedCost : null,
        cache_enabled: effectiveCacheEnabled,
        cache_ttl_seconds: effectiveCacheTtl,
      });
      setPolicyNotice("Đã cập nhật chính sách hạn mức ngày và bộ nhớ đệm.");
      onReload();
    } catch (err) {
      setPolicyNotice(formatUserFacingError(err));
    } finally {
      setPolicyBusy(false);
    }
  };

  const handlePurgeCache = async () => {
    if (policyBusy) return;
    setPolicyBusy(true);
    setPolicyNotice("");
    try {
      const res = await purgeAiResponseCache();
      setPolicyNotice(res.message_vi);
      onReload();
    } catch (err) {
      setPolicyNotice(formatUserFacingError(err));
    } finally {
      setPolicyBusy(false);
    }
  };

  const handleCreatePricing = async (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (pricingBusy) return;
    setPricingBusy(true);
    setPricingNotice("");
    try {
      const isoStart = new Date(effectiveFrom).toISOString();
      await createAiModelPricingRate({
        model_pattern: pricingPattern.trim(),
        input_price_per_1m_usd: Number(inputPriceUsd),
        output_price_per_1m_usd: Number(outputPriceUsd),
        effective_from: isoStart,
        note_vi: pricingNote.trim(),
      });
      setPricingNotice("Đã thêm biểu giá theo ngày hiệu lực thành công.");
      onReload();
    } catch (err) {
      setPricingNotice(formatUserFacingError(err));
    } finally {
      setPricingBusy(false);
    }
  };

  const handleReviewFeedback = async (
    feedbackId: string,
    status: "ACKNOWLEDGED" | "ACTIONED",
  ) => {
    if (feedbackBusyId) return;
    setFeedbackBusyId(feedbackId);
    try {
      await reviewAiMessageFeedback(feedbackId, {
        review_status: status,
        reviewer_note:
          status === "ACTIONED"
            ? "Đã rà soát và cập nhật quy tắc bộ chỉ dẫn"
            : "Đã tiếp nhận phản hồi vào hàng đợi cải tiến",
      });
      onReload();
    } catch {
      // Ignore transient review error
    } finally {
      setFeedbackBusyId("");
    }
  };

  return (
    <div data-testid="llmops-operations-panel" className="space-y-6">
      {/* Honest Accounting Principle Callout */}
      <div
        role="note"
        data-testid="llmops-honest-usage-banner"
        className="flex items-start gap-3 rounded-2xl border border-border bg-surface px-4 py-3.5 text-xs text-text-secondary shadow-[0_1px_2px_rgba(16,42,67,0.04)]"
      >
        <Coins className="mt-0.5 h-4 w-4 shrink-0 text-primary" aria-hidden="true" />
        <div className="space-y-0.5">
          <p className="font-semibold text-on-surface">
            Nguyên tắc hạch toán minh bạch đơn vị xử lý & chi phí thực tế
          </p>
          <p>{u7.usage_honesty_note_vi}</p>
        </div>
      </div>

      {/* 7-Day Usage & Cost Summary Cards */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <div className="rounded-2xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.04)]">
          <div className="flex items-center justify-between gap-2 text-xs text-text-muted">
            <span>Tổng lượt xử lý ({u7.window_days} ngày)</span>
            <Layers className="h-4 w-4 text-primary" aria-hidden="true" />
          </div>
          <p className="mt-2 text-2xl font-bold text-on-surface tabular-nums">
            {formatNumberVi(u7.total_requests)}
          </p>
          <p className="mt-1 text-xs text-text-secondary tabular-nums">
            {formatNumberVi(u7.provider_calls_count)} lượt gọi mới ·{" "}
            {formatNumberVi(u7.cache_hits_count)} từ bộ nhớ đệm
          </p>
        </div>

        <div className="rounded-2xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.04)]">
          <div className="flex items-center justify-between gap-2 text-xs text-text-muted">
            <span>Độ trễ trung vị ({u7.window_days} ngày)</span>
            <Clock className="h-4 w-4 text-secondary" aria-hidden="true" />
          </div>
          <p className="mt-2 text-2xl font-bold text-on-surface tabular-nums">
            {u7.median_latency_ms !== null
              ? `${formatNumberVi(u7.median_latency_ms)} ms`
              : "Chưa phát sinh"}
          </p>
          <p className="mt-1 text-xs text-text-secondary tabular-nums">
            Ngưỡng 95%:{" "}
            {u7.p95_latency_ms !== null
              ? `${formatNumberVi(u7.p95_latency_ms)} ms`
              : "Chưa có"}{" "}
            · Lỗi/chờ: {formatNumberVi(u7.error_or_timeout_count)}
          </p>
        </div>

        <div className="rounded-2xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.04)]">
          <div className="flex items-center justify-between gap-2 text-xs text-text-muted">
            <span>Đơn vị xử lý văn bản đã xác nhận</span>
            <Gauge className="h-4 w-4 text-primary" aria-hidden="true" />
          </div>
          <p
            data-testid="llmops-7d-tokens-value"
            className="mt-2 text-xl font-bold text-on-surface tabular-nums"
          >
            {u7.known_total_tokens !== null
              ? `${formatNumberVi(u7.known_total_tokens)} đơn vị`
              : "Chưa được dịch vụ cung cấp"}
          </p>
          <p className="mt-1 text-xs text-text-secondary tabular-nums">
            {formatNumberVi(u7.reported_usage_calls_count)} lượt có số đo ·{" "}
            {formatNumberVi(u7.unknown_usage_calls_count)} lượt để trống trung thực
          </p>
        </div>

        <div className="rounded-2xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.04)]">
          <div className="flex items-center justify-between gap-2 text-xs text-text-muted">
            <span>Chi phí ghi nhận ({u7.window_days} ngày)</span>
            <Coins className="h-4 w-4 text-secondary" aria-hidden="true" />
          </div>
          <p
            data-testid="llmops-7d-cost-value"
            className="mt-2 text-xl font-bold text-on-surface tabular-nums"
          >
            {u7.known_cost_usd !== null
              ? `$${u7.known_cost_usd.toLocaleString("vi-VN", {
                  minimumFractionDigits: 4,
                  maximumFractionDigits: 6,
                })}`
              : "Chưa xác định"}
          </p>
          <p className="mt-1 text-xs text-text-secondary tabular-nums">
            {formatNumberVi(u7.calculated_cost_calls_count)} lượt khớp biểu giá ·{" "}
            {formatNumberVi(u7.unknown_cost_calls_count)} lượt chưa đủ dữ liệu
          </p>
        </div>
      </div>

      {/* Prompt Version Registry + Quota / Cache Policy */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Prompt Versions */}
        <section
          aria-label="Quản lý phiên bản bộ chỉ dẫn"
          className="space-y-4 rounded-2xl border border-border bg-surface p-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)] xl:col-span-7"
        >
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border/70 pb-3.5">
            <div>
              <h2 className="text-base font-semibold text-on-surface">
                Phiên bản bộ chỉ dẫn hệ thống
              </h2>
              <p className="text-xs text-text-muted">
                Lưu vết bất biến nội dung chỉ dẫn, hỗ trợ kích hoạt và khôi phục tức thì
              </p>
            </div>
            <Button
              type="button"
              size="sm"
              variant="primary"
              onClick={() => openPromptCreator("CONVERSATIONAL_BI")}
              data-testid="llmops-new-prompt-btn"
            >
              <Plus className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Tạo phiên bản mới</span>
            </Button>
          </div>

          {promptNotice ? (
            <p
              data-testid="llmops-prompt-notice"
              className="rounded-xl border border-border bg-neutral px-3.5 py-2 text-xs font-medium text-on-surface"
            >
              {promptNotice}
            </p>
          ) : null}

          {showNewPromptForm ? (
            <form
              onSubmit={(e) => void handleCreatePromptVersion(e)}
              data-testid="llmops-prompt-form"
              className="space-y-3 rounded-xl border border-primary/30 bg-primary-soft/30 p-4 text-xs"
            >
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="block font-medium text-text-secondary">
                    Nhóm nghiệp vụ áp dụng
                  </label>
                  <div className="relative mt-1">
                    <select
                      value={promptKeyDraft}
                      onChange={(e) => {
                        const nextKey = e.target.value as PromptKeyType;
                        setPromptKeyDraft(nextKey);
                        const found = workspace.prompt_versions.find(
                          (v) => v.prompt_key === nextKey && v.status === "ACTIVE",
                        );
                        if (found) setPromptBodyDraft(found.template_body);
                      }}
                      className="h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pr-8 pl-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    >
                      <option value="CONVERSATIONAL_BI">
                        Hội thoại phân tích có dẫn chứng
                      </option>
                      <option value="INSIGHT_SUMMARY">
                        Tóm tắt nhanh báo cáo & quyết định
                      </option>
                    </select>
                    <ChevronDown
                      className="pointer-events-none absolute top-1/2 right-2.5 h-4 w-4 -translate-y-1/2 text-text-muted"
                      aria-hidden="true"
                    />
                  </div>
                </div>
                <div>
                  <label className="block font-medium text-text-secondary">
                    Tiêu đề phiên bản
                  </label>
                  <input
                    type="text"
                    required
                    minLength={4}
                    maxLength={160}
                    value={promptTitleDraft}
                    onChange={(e) => setPromptTitleDraft(e.target.value)}
                    data-testid="llmops-prompt-title-input"
                    className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface"
                  />
                </div>
              </div>

              <div>
                <label className="block font-medium text-text-secondary">
                  Nội dung bộ chỉ dẫn (60–8.000 ký tự)
                </label>
                <textarea
                  rows={5}
                  required
                  minLength={60}
                  maxLength={8000}
                  value={promptBodyDraft}
                  onChange={(e) => setPromptBodyDraft(e.target.value)}
                  data-testid="llmops-prompt-body-input"
                  className="mt-1 w-full rounded-lg border border-border-strong bg-surface p-3 text-xs leading-relaxed text-on-surface"
                />
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <label className="block font-medium text-text-secondary">
                    Ghi chú thay đổi
                  </label>
                  <input
                    type="text"
                    required
                    minLength={4}
                    maxLength={300}
                    value={promptNoteDraft}
                    onChange={(e) => setPromptNoteDraft(e.target.value)}
                    data-testid="llmops-prompt-note-input"
                    className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface"
                  />
                </div>
                <div className="flex items-end pb-1.5">
                  <label className="flex items-center gap-2 text-xs text-on-surface">
                    <input
                      type="checkbox"
                      checked={activateImmediately}
                      onChange={(e) => setActivateImmediately(e.target.checked)}
                      className="h-4 w-4 rounded border-border-strong text-primary"
                    />
                    <span>Áp dụng ngay sau khi lưu</span>
                  </label>
                </div>
              </div>

              <div className="flex justify-end gap-2">
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={() => setShowNewPromptForm(false)}
                >
                  Đóng
                </Button>
                <Button
                  type="submit"
                  size="sm"
                  variant="primary"
                  disabled={promptBusy}
                  data-testid="llmops-prompt-save-btn"
                >
                  {promptBusy ? "Đang lưu..." : "Lưu phiên bản"}
                </Button>
              </div>
            </form>
          ) : null}

          <div className="space-y-2.5">
            {workspace.prompt_versions.map((ver) => (
              <div
                key={ver.version_id}
                data-testid={`llmops-prompt-row-${ver.prompt_key}-${ver.version_label}`}
                className="rounded-xl border border-border bg-neutral/35 p-3.5 text-xs"
              >
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge variant="default" className="tabular-nums">
                        {ver.version_label}
                      </Badge>
                      <span className="font-semibold text-on-surface">
                        {ver.title_vi}
                      </span>
                      <Badge
                        variant={
                          ver.status === "ACTIVE"
                            ? "success"
                            : ver.status === "DRAFT"
                              ? "warning"
                              : "neutral"
                        }
                      >
                        {ver.status_label_vi}
                      </Badge>
                    </div>
                    <p className="text-[11px] text-text-muted tabular-nums">
                      {ver.prompt_key_label_vi} · Mã kiểm toàn vẹn:{" "}
                      {ver.content_sha256.slice(0, 12)} ·{" "}
                      {formatDateTimeVi(ver.created_at)}
                    </p>
                    {ver.change_note ? (
                      <p className="text-text-secondary">
                        Lý do cập nhật: {ver.change_note}
                      </p>
                    ) : null}
                  </div>

                  {ver.status !== "ACTIVE" ? (
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={promptBusy}
                      onClick={() =>
                        void handleActivateVersion(
                          ver.version_id,
                          ver.version_label,
                        )
                      }
                      data-testid={`llmops-activate-${ver.prompt_key}-${ver.version_label}`}
                    >
                      <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Kích hoạt {ver.version_label}</span>
                    </Button>
                  ) : null}
                </div>

                <details className="mt-2.5">
                  <summary className="cursor-pointer text-[11px] font-medium text-primary select-none">
                    Xem nội dung bộ chỉ dẫn ({ver.template_body.length} ký tự)
                  </summary>
                  <pre className="mt-2 max-h-40 overflow-y-auto whitespace-pre-wrap rounded-lg border border-border bg-surface p-2.5 font-sans text-[11px] leading-relaxed text-text-secondary">
                    {ver.template_body}
                  </pre>
                </details>
              </div>
            ))}
          </div>
        </section>

        {/* Quota, Budget & Cache Policy */}
        <section
          aria-label="Chính sách hạn mức và bộ nhớ đệm"
          className="space-y-4 rounded-2xl border border-border bg-surface p-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)] xl:col-span-5"
        >
          <div className="border-b border-border/70 pb-3.5">
            <h2 className="text-base font-semibold text-on-surface">
              Hạn mức ngày, ngân sách & bộ nhớ đệm
            </h2>
            <p className="text-xs text-text-muted">
              Bộ nhớ đệm luôn cô lập theo người sở hữu, vai trò, chi nhánh, phiên dữ liệu và phiên bản bộ chỉ dẫn
            </p>
          </div>

          <form
            onSubmit={(e) => void handleSaveGovernancePolicy(e)}
            className="space-y-3.5 text-xs"
          >
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="llmops-user-daily-limit"
                  className="block font-medium text-text-secondary"
                >
                  Hạn mức lượt hỏi / người / ngày
                </label>
                <input
                  id="llmops-user-daily-limit"
                  type="number"
                  min={1}
                  max={5000}
                  value={effectiveDailyUser}
                  onChange={(e) =>
                    setDailyUserLimit(Math.max(1, Number(e.target.value) || 1))
                  }
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface tabular-nums"
                />
              </div>

              <div>
                <label
                  htmlFor="llmops-ns-daily-limit"
                  className="block font-medium text-text-secondary"
                >
                  Trần lượt gọi dịch vụ / ngày
                </label>
                <input
                  id="llmops-ns-daily-limit"
                  type="number"
                  min={1}
                  max={50000}
                  value={effectiveDailyNs}
                  onChange={(e) =>
                    setDailyNsLimit(Math.max(1, Number(e.target.value) || 1))
                  }
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface tabular-nums"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div>
                <label
                  htmlFor="llmops-token-budget"
                  className="block font-medium text-text-secondary"
                >
                  Trần đơn vị xử lý / ngày (tùy chọn)
                </label>
                <input
                  id="llmops-token-budget"
                  type="number"
                  min={1000}
                  max={50000000}
                  placeholder="Để trống = không giới hạn"
                  value={effectiveTokenBudget}
                  onChange={(e) => setTokenBudgetDraft(e.target.value)}
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface tabular-nums"
                />
              </div>

              <div>
                <label
                  htmlFor="llmops-cost-budget"
                  className="block font-medium text-text-secondary"
                >
                  Ngân sách chi phí ngày USD (tùy chọn)
                </label>
                <input
                  id="llmops-cost-budget"
                  type="number"
                  step="0.01"
                  min={0.01}
                  max={10000}
                  placeholder="Ví dụ: 5.00"
                  value={effectiveCostBudget}
                  onChange={(e) => setCostBudgetDraft(e.target.value)}
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface tabular-nums"
                />
              </div>
            </div>

            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <div className="flex items-center pt-2">
                <label className="flex items-center gap-2 text-xs font-medium text-on-surface">
                  <input
                    type="checkbox"
                    checked={effectiveCacheEnabled}
                    onChange={(e) => setCacheEnabledDraft(e.target.checked)}
                    className="h-4 w-4 rounded border-border-strong text-primary"
                  />
                  <span>Bật bộ nhớ đệm an toàn theo phạm vi</span>
                </label>
              </div>

              <div>
                <label
                  htmlFor="llmops-cache-ttl"
                  className="block font-medium text-text-secondary"
                >
                  Thời hạn bộ nhớ đệm (giây, 60–86.400)
                </label>
                <input
                  id="llmops-cache-ttl"
                  type="number"
                  min={60}
                  max={86400}
                  value={effectiveCacheTtl}
                  onChange={(e) =>
                    setCacheTtlDraft(Math.max(60, Number(e.target.value) || 60))
                  }
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface tabular-nums"
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-neutral/50 px-3.5 py-2.5">
              <span className="text-xs text-text-secondary tabular-nums">
                <DatabaseZap
                  className="mr-1.5 inline h-3.5 w-3.5 text-secondary"
                  aria-hidden="true"
                />
                Đang lưu{" "}
                <strong>{formatNumberVi(gov.active_cache_entries_count)}</strong>{" "}
                bản ghi bộ nhớ đệm còn hạn
              </span>
              <Button
                type="button"
                size="sm"
                variant="outline"
                disabled={policyBusy}
                onClick={() => void handlePurgeCache()}
                data-testid="llmops-purge-cache-btn"
              >
                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Làm sạch bộ nhớ đệm</span>
              </Button>
            </div>

            {policyNotice ? (
              <p
                data-testid="llmops-policy-notice"
                className="rounded-xl border border-border bg-neutral px-3 py-2 text-xs font-medium text-on-surface"
              >
                {policyNotice}
              </p>
            ) : null}

            <div className="flex justify-end">
              <Button
                type="submit"
                size="sm"
                variant="primary"
                disabled={policyBusy}
                data-testid="llmops-save-policy-btn"
              >
                {policyBusy ? "Đang lưu..." : "Lưu chính sách hạn mức"}
              </Button>
            </div>
          </form>
        </section>
      </div>

      {/* Effective-Dated Pricing + Provider Config History */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-12">
        {/* Effective-Dated Pricing */}
        <section
          aria-label="Biểu giá dịch vụ theo ngày hiệu lực"
          className="space-y-4 rounded-2xl border border-border bg-surface p-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)] xl:col-span-7"
        >
          <div className="border-b border-border/70 pb-3.5">
            <h2 className="text-base font-semibold text-on-surface">
              Biểu giá dịch vụ theo ngày hiệu lực
            </h2>
            <p className="text-xs text-text-muted">
              Chỉ tính chi phí USD khi lượt gọi trả về số đơn vị xử lý thực tế và nằm trong khung ngày hiệu lực
            </p>
          </div>

          <form
            onSubmit={(e) => void handleCreatePricing(e)}
            className="grid grid-cols-1 gap-3 rounded-xl border border-border bg-neutral/35 p-3.5 text-xs sm:grid-cols-2 lg:grid-cols-4"
          >
            <div>
              <label className="block font-medium text-text-secondary">
                Mẫu cấu hình áp dụng
              </label>
              <input
                type="text"
                required
                minLength={2}
                value={pricingPattern}
                onChange={(e) => setPricingPattern(e.target.value)}
                data-testid="llmops-pricing-pattern-input"
                className="mt-1 h-8 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
              />
            </div>
            <div>
              <label className="block font-medium text-text-secondary">
                Đầu vào ($ / 1 triệu đơn vị)
              </label>
              <input
                type="number"
                step="0.0001"
                min={0}
                required
                value={inputPriceUsd}
                onChange={(e) => setInputPriceUsd(e.target.value)}
                className="mt-1 h-8 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums"
              />
            </div>
            <div>
              <label className="block font-medium text-text-secondary">
                Đầu ra ($ / 1 triệu đơn vị)
              </label>
              <input
                type="number"
                step="0.0001"
                min={0}
                required
                value={outputPriceUsd}
                onChange={(e) => setOutputPriceUsd(e.target.value)}
                className="mt-1 h-8 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums"
              />
            </div>
            <div>
              <label className="block font-medium text-text-secondary">
                Hiệu lực từ thời điểm
              </label>
              <input
                type="datetime-local"
                required
                value={effectiveFrom}
                onChange={(e) => setEffectiveFrom(e.target.value)}
                className="mt-1 h-8 w-full rounded-lg border border-border-strong bg-surface px-2 text-xs text-on-surface tabular-nums"
              />
            </div>
            <div className="sm:col-span-2 lg:col-span-3">
              <input
                type="text"
                maxLength={240}
                value={pricingNote}
                onChange={(e) => setPricingNote(e.target.value)}
                placeholder="Ghi chú nguồn biểu giá..."
                className="h-8 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
              />
            </div>
            <div className="flex justify-end">
              <Button
                type="submit"
                size="sm"
                variant="primary"
                disabled={pricingBusy}
                data-testid="llmops-add-pricing-btn"
                className="w-full"
              >
                {pricingBusy ? "Đang thêm..." : "Thêm biểu giá"}
              </Button>
            </div>
          </form>

          {pricingNotice ? (
            <p
              data-testid="llmops-pricing-notice"
              className="rounded-xl border border-border bg-neutral px-3 py-2 text-xs font-medium text-on-surface"
            >
              {pricingNotice}
            </p>
          ) : null}

          {workspace.pricing_rates.length === 0 ? (
            <p className="rounded-xl border border-dashed border-border bg-neutral/40 px-4 py-4 text-xs text-text-muted">
              Chưa khai báo biểu giá hiệu lực. Mọi lượt gọi dịch vụ sẽ được ghi nhận trạng thái chi phí là Chưa xác định thay vì tự ước đoán.
            </p>
          ) : (
            <div className="space-y-2">
              {workspace.pricing_rates.map((rate) => (
                <div
                  key={rate.rate_id}
                  data-testid="llmops-pricing-row"
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-neutral/35 px-3.5 py-2.5 text-xs"
                >
                  <div>
                    <p className="font-semibold text-on-surface">
                      {formatServiceProfileLabel(rate.model_pattern)}
                    </p>
                    <p className="text-[11px] text-text-muted tabular-nums">
                      Hiệu lực từ {formatDateTimeVi(rate.effective_from)}
                      {rate.effective_to
                        ? ` đến ${formatDateTimeVi(rate.effective_to)}`
                        : " · Đang mở"}
                      {rate.note_vi ? ` · ${rate.note_vi}` : ""}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2 tabular-nums">
                    <Badge variant="teal">
                      Vào: ${rate.input_price_per_1m_usd}/1M
                    </Badge>
                    <Badge variant="default">
                      Ra: ${rate.output_price_per_1m_usd}/1M
                    </Badge>
                  </div>
                </div>
              ))}
            </div>
          )}
        </section>

        {/* Provider Config History */}
        <section
          aria-label="Lịch sử cấu hình kết nối dịch vụ"
          className="space-y-4 rounded-2xl border border-border bg-surface p-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)] xl:col-span-5"
        >
          <div className="flex items-center justify-between gap-2 border-b border-border/70 pb-3.5">
            <div>
              <h2 className="text-base font-semibold text-on-surface">
                Lịch sử cấu hình kết nối dịch vụ
              </h2>
              <p className="text-xs text-text-muted">
                Chỉ lưu thông số vận hành an toàn, ẩn hoàn toàn khóa bí mật và đường dẫn nội bộ
              </p>
            </div>
            <History className="h-4 w-4 text-text-muted" aria-hidden="true" />
          </div>

          <div className="max-h-72 space-y-2.5 overflow-y-auto pr-1">
            {workspace.provider_config_history.map((cfg) => (
              <div
                key={cfg.record_id}
                className="rounded-xl border border-border bg-neutral/35 p-3 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <span className="font-semibold text-on-surface">
                      {formatServiceProfileLabel(cfg.model_name)}
                    </span>
                    <span className="ml-2 font-mono text-[11px] text-text-muted">
                      ({cfg.provider_name} · {cfg.model_name})
                    </span>
                  </div>
                  <Badge
                    variant={
                      cfg.configured && cfg.generation_enabled
                        ? "success"
                        : "warning"
                    }
                  >
                    {cfg.transport_label_vi}
                  </Badge>
                </div>
                <p className="mt-1 text-[11px] text-text-secondary tabular-nums">
                  Chờ tối đa {cfg.timeout_seconds}s · Trần đầu ra{" "}
                  {formatNumberVi(cfg.max_output_tokens)} đơn vị · Dấu vân tay{" "}
                  {cfg.config_fingerprint.slice(0, 10)}
                </p>
                <p className="mt-0.5 text-[11px] text-text-muted tabular-nums">
                  {cfg.note_vi} · {formatDateTimeVi(cfg.recorded_at)}
                </p>
              </div>
            ))}
          </div>
        </section>
      </div>

      {/* User Quality Feedback Review Queue */}
      <section
        aria-label="Phản hồi chất lượng từ người dùng"
        className="space-y-3.5 rounded-2xl border border-border bg-surface p-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
      >
        <div className="border-b border-border/70 pb-3">
          <h2 className="text-base font-semibold text-on-surface">
            Hàng đợi phản hồi chất lượng từ người dùng (
            {workspace.recent_feedback.length})
          </h2>
          <p className="text-xs text-text-muted">
            Phản hồi được lọc bỏ thông tin định danh cá nhân trước khi chuyển tới quản trị viên rà soát
          </p>
        </div>

        {workspace.recent_feedback.length === 0 ? (
          <p className="rounded-xl border border-dashed border-border bg-neutral/40 px-4 py-4 text-xs text-text-muted">
            Chưa có phản hồi chất lượng nào từ người dùng trong kỳ gần đây.
          </p>
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
            {workspace.recent_feedback.slice(0, 10).map((fb) => (
              <div
                key={fb.feedback_id}
                data-testid="llmops-feedback-item"
                className="flex flex-col justify-between gap-2.5 rounded-xl border border-border bg-neutral/35 p-3.5 text-xs"
              >
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <Badge
                      variant={
                        fb.rating === "HELPFUL" ? "success" : "warning"
                      }
                    >
                      {fb.rating_label_vi}
                    </Badge>
                    <Badge variant="neutral">{fb.review_status_label_vi}</Badge>
                  </div>
                  <p className="font-medium text-on-surface">
                    {fb.reason_label_vi}
                  </p>
                  {fb.scrubbed_note ? (
                    <p className="text-text-secondary">
                      Ghi chú: {fb.scrubbed_note}
                    </p>
                  ) : null}
                  <p className="text-[11px] text-text-muted tabular-nums">
                    {formatDateTimeVi(fb.updated_at)}
                  </p>
                </div>

                {fb.review_status === "OPEN" ? (
                  <div className="flex justify-end gap-2">
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={feedbackBusyId === fb.feedback_id}
                      onClick={() =>
                        void handleReviewFeedback(
                          fb.feedback_id,
                          "ACKNOWLEDGED",
                        )
                      }
                    >
                      Tiếp nhận
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="primary"
                      disabled={feedbackBusyId === fb.feedback_id}
                      onClick={() =>
                        void handleReviewFeedback(fb.feedback_id, "ACTIONED")
                      }
                      data-testid="llmops-feedback-actioned-btn"
                    >
                      Đánh dấu đã xử lý
                    </Button>
                  </div>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Scrubbed Request Traces */}
      <section
        aria-label="Nhật ký lượt tra cứu đã ẩn thông tin định danh"
        className="space-y-3.5 rounded-2xl border border-border bg-surface p-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
      >
        <div className="border-b border-border/70 pb-3">
          <h2 className="text-base font-semibold text-on-surface">
            Nhật ký lượt tra cứu đã ẩn thông tin nhạy cảm (
            {workspace.recent_traces.length})
          </h2>
          <p className="text-xs text-text-muted">
            Mọi mã đơn lẻ, thư điện tử, số điện thoại và chuỗi kết nối đều được che tự động trước khi lưu
          </p>
        </div>

        {workspace.recent_traces.length === 0 ? (
          <p className="rounded-xl border border-dashed border-border bg-neutral/40 px-4 py-4 text-xs text-text-muted">
            Chưa phát sinh nhật ký lượt tra cứu nào trên không gian dữ liệu này.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[780px] border-collapse text-left text-xs">
              <thead>
                <tr className="border-b border-border text-[11px] font-semibold uppercase tracking-wide text-text-muted">
                  <th className="py-2.5 pr-3">Thời điểm</th>
                  <th className="py-2.5 pr-3">Bề mặt & Chỉ dẫn</th>
                  <th className="py-2.5 pr-3">Tóm tắt câu hỏi (đã che nhạy cảm)</th>
                  <th className="py-2.5 pr-3">Kết quả</th>
                  <th className="py-2.5 pr-3 text-right">Độ trễ</th>
                  <th className="py-2.5 pr-3">Đơn vị xử lý</th>
                  <th className="py-2.5 text-right">Chi phí</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-border/60">
                {workspace.recent_traces.slice(0, 15).map((tr) => (
                  <tr key={tr.trace_id} data-testid="llmops-trace-row">
                    <td className="py-2.5 pr-3 whitespace-nowrap text-text-muted tabular-nums">
                      {formatDateTimeVi(tr.created_at)}
                    </td>
                    <td className="py-2.5 pr-3 whitespace-nowrap">
                      <span className="font-medium text-on-surface">
                        {tr.surface_label_vi}
                      </span>
                      {tr.prompt_version_label ? (
                        <span className="ml-1.5 rounded bg-neutral px-1.5 py-0.5 text-[11px] text-text-secondary tabular-nums">
                          {tr.prompt_version_label}
                        </span>
                      ) : null}
                    </td>
                    <td className="max-w-[260px] truncate py-2.5 pr-3 text-text-secondary">
                      {tr.scrubbed_question_preview}
                    </td>
                    <td className="py-2.5 pr-3 whitespace-nowrap">
                      <Badge
                        variant={
                          tr.cache_hit
                            ? "teal"
                            : tr.outcome_status === "ANSWERED"
                              ? "success"
                              : tr.outcome_status === "ABSTAINED"
                                ? "warning"
                                : "danger"
                        }
                      >
                        {tr.outcome_label_vi}
                      </Badge>
                    </td>
                    <td className="py-2.5 pr-3 text-right whitespace-nowrap text-on-surface tabular-nums">
                      {formatNumberVi(tr.latency_ms)} ms
                    </td>
                    <td className="py-2.5 pr-3 whitespace-nowrap text-text-secondary tabular-nums">
                      {formatHonestTokenCount(tr.total_tokens, tr.usage_status)}
                    </td>
                    <td className="py-2.5 text-right whitespace-nowrap font-medium text-on-surface tabular-nums">
                      {formatHonestCostUsd(tr.cost_usd, tr.cost_status)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </div>
  );
}

function toRubricPct100(score: number): number {
  return score <= 1.0001 ? score * 100 : score;
}

export interface AssistantEvaluationPanelProps {
  workspace: AiLlmopsWorkspaceResponse | null;
  loading: boolean;
  error: string;
  canGenerateLive: boolean;
  onReload: () => void;
}

export function AssistantEvaluationPanel({
  workspace,
  loading,
  error,
  canGenerateLive,
  onReload,
}: AssistantEvaluationPanelProps) {
  const [selectedDetail, setSelectedDetail] =
    useState<AiEvalRunDetailResponse | null>(null);
  const [runningMode, setRunningMode] = useState<EvalExecutionModeType | null>(
    null,
  );
  const [runError, setRunError] = useState("");
  const [reviewingCaseId, setReviewingCaseId] = useState("");
  const [caseNotes, setCaseNotes] = useState<Record<string, string>>({});

  if (loading && !workspace) {
    return (
      <div className="space-y-4" aria-label="Đang tải bộ kiểm định chất lượng">
        <Skeleton className="h-24 w-full rounded-2xl" />
        <Skeleton className="h-80 w-full rounded-2xl" />
      </div>
    );
  }

  if (error || !workspace) {
    return (
      <div
        role="alert"
        className="rounded-2xl border border-danger-border bg-danger-bg/60 p-5 text-sm text-danger-text"
      >
        <div className="flex flex-wrap items-center justify-between gap-3">
          <span>
            {error || "Không thể tải kết quả bộ kiểm định chất lượng lúc này."}
          </span>
          <Button type="button" size="sm" variant="outline" onClick={onReload}>
            Thử lại
          </Button>
        </div>
      </div>
    );
  }

  const activeDetail = selectedDetail ?? workspace.latest_eval_detail;

  const handleRunEval = async (mode: EvalExecutionModeType) => {
    if (runningMode) return;
    setRunningMode(mode);
    setRunError("");
    try {
      const detail = await triggerAiEvalRun({ execution_mode: mode });
      setSelectedDetail(detail);
      onReload();
    } catch (err) {
      setRunError(formatUserFacingError(err));
    } finally {
      setRunningMode(null);
    }
  };

  const handleSelectRun = async (evalRunId: string) => {
    setRunError("");
    try {
      const detail = await fetchAiEvalRunDetail(evalRunId);
      setSelectedDetail(detail);
    } catch (err) {
      setRunError(formatUserFacingError(err));
    }
  };

  const handleReviewCase = async (
    caseResultId: string,
    verdict: "APPROVED" | "FLAGGED_ISSUE",
  ) => {
    if (reviewingCaseId) return;
    setReviewingCaseId(caseResultId);
    setRunError("");
    try {
      const updated = await reviewAiEvalCase(caseResultId, {
        human_verdict: verdict,
        review_note:
          caseNotes[caseResultId]?.trim() ||
          (verdict === "APPROVED"
            ? "Đã đối chiếu dẫn chứng và xác nhận đạt yêu cầu"
            : "Cần rà soát lại cách diễn đạt hoặc quy tắc từ chối"),
      });
      setSelectedDetail(updated);
      onReload();
    } catch (err) {
      setRunError(formatUserFacingError(err));
    } finally {
      setReviewingCaseId("");
    }
  };

  return (
    <div data-testid="llmops-evaluation-panel" className="space-y-6">
      {/* Non-100%-Correct Honest Disclaimer & Trigger Controls */}
      <section className="space-y-4 rounded-2xl border border-border bg-surface p-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)]">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <div className="flex items-center gap-2">
              <ClipboardCheck
                className="h-5 w-5 text-primary"
                aria-hidden="true"
              />
              <h2 className="text-base font-semibold text-on-surface">
                Bộ tình huống kiểm định tiếng Việt & duyệt mẫu con người
              </h2>
            </div>
            <p className="text-xs text-text-secondary">
              12 tình huống chuẩn bao phủ 4 nhóm rủi ro: đối chiếu số học, bẫy lệch số, từ chối khi thiếu dữ liệu và chống tiêm chỉ dẫn vượt quyền.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={runningMode !== null}
              onClick={() => void handleRunEval("DETERMINISTIC_OFFLINE")}
              data-testid="llmops-run-offline-eval-btn"
            >
              {runningMode === "DETERMINISTIC_OFFLINE" ? (
                <RefreshCw
                  className="h-3.5 w-3.5 animate-spin motion-reduce:animate-none"
                  aria-hidden="true"
                />
              ) : (
                <Play className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>Chạy đối chứng chuẩn nội bộ</span>
            </Button>

            <Button
              type="button"
              size="sm"
              variant="primary"
              disabled={runningMode !== null || !canGenerateLive}
              onClick={() => void handleRunEval("LIVE_PROVIDER")}
              data-testid="llmops-run-live-eval-btn"
            >
              {runningMode === "LIVE_PROVIDER" ? (
                <RefreshCw
                  className="h-3.5 w-3.5 animate-spin motion-reduce:animate-none"
                  aria-hidden="true"
                />
              ) : (
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>Kiểm định thực tế qua dịch vụ</span>
            </Button>
          </div>
        </div>

        <div
          role="note"
          data-testid="llmops-eval-limitation-banner"
          className="flex items-start gap-2.5 rounded-xl border border-warning-border bg-warning-bg/65 px-3.5 py-2.5 text-xs text-warning-text"
        >
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
          <p>
            <strong>Giới hạn kiểm chứng trung thực:</strong> Điểm chấm tự động theo thang 4 tiêu chí trên bộ tình huống chuẩn{" "}
            <strong>
              KHÔNG đồng nghĩa hệ thống đúng tuyệt đối 100% trong mọi ngữ cảnh kinh doanh thực tế
            </strong>
            . Mọi đợt kiểm định đều yêu cầu người quản lý duyệt mẫu độc lập trước khi xem là hoàn tất.
          </p>
        </div>

        {runError ? (
          <p
            role="alert"
            className="rounded-xl border border-danger-border bg-danger-bg px-3.5 py-2.5 text-xs font-medium text-danger-text"
          >
            {runError}
          </p>
        ) : null}

        {workspace.eval_runs.length > 0 ? (
          <div className="flex flex-wrap items-center gap-2 border-t border-border/60 pt-3 text-xs">
            <span className="font-medium text-text-secondary">
              Lịch sử đợt kiểm định:
            </span>
            {workspace.eval_runs.slice(0, 6).map((r) => {
              const isSelected = activeDetail?.run.eval_run_id === r.eval_run_id;
              return (
                <button
                  key={r.eval_run_id}
                  type="button"
                  onClick={() => void handleSelectRun(r.eval_run_id)}
                  className={cn(
                    "cursor-pointer rounded-lg border px-2.5 py-1 text-xs tabular-nums transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    isSelected
                      ? "border-primary bg-primary-soft font-semibold text-primary"
                      : "border-border bg-neutral text-text-secondary hover:bg-surface-subtle",
                  )}
                >
                  {r.prompt_version_label} · {r.passed_rubric_cases}/{r.total_cases} đạt ·{" "}
                  {formatDateTimeVi(r.created_at)}
                </button>
              );
            })}
          </div>
        ) : null}
      </section>

      {!activeDetail ? (
        <div className="rounded-2xl border border-dashed border-border bg-surface px-6 py-10 text-center">
          <FileCheck2
            className="mx-auto h-8 w-8 text-primary"
            aria-hidden="true"
          />
          <h3 className="mt-2.5 text-sm font-semibold text-on-surface">
            Chưa có đợt kiểm định nào được thực thi
          </h3>
          <p className="mx-auto mt-1 max-w-lg text-xs text-text-secondary">
            Bấm Chạy đối chứng chuẩn nội bộ hoặc Kiểm định thực tế qua dịch vụ ở trên để chấm điểm 12 tình huống tiếng Việt và bắt đầu quy trình duyệt mẫu.
          </p>
        </div>
      ) : (
        <>
          {/* Selected Run Metrics */}
          <div
            data-testid="llmops-eval-summary-cards"
            className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4"
          >
            <div className="rounded-2xl border border-border bg-surface p-4">
              <p className="text-xs text-text-muted">Kết quả thang 4 tiêu chí</p>
              <p className="mt-1.5 text-2xl font-bold text-on-surface tabular-nums">
                {activeDetail.run.passed_rubric_cases}/
                {activeDetail.run.total_cases} đạt
              </p>
              <p className="mt-1 text-xs text-text-secondary tabular-nums">
                Điểm trung bình:{" "}
                {toRubricPct100(activeDetail.run.mean_rubric_score).toFixed(1)}
                /100 · Chỉ dẫn {activeDetail.run.prompt_version_label}
              </p>
            </div>

            <div className="rounded-2xl border border-border bg-surface p-4">
              <p className="text-xs text-text-muted">
                Đối chiếu số học & bẫy lệch số
              </p>
              <p className="mt-1.5 text-2xl font-bold text-on-surface tabular-nums">
                {activeDetail.run.numeric_cases_passed}/
                {activeDetail.run.numeric_cases_total}
              </p>
              <p className="mt-1 text-xs text-text-secondary">
                {activeDetail.run.execution_mode_label_vi}
              </p>
            </div>

            <div className="rounded-2xl border border-border bg-surface p-4">
              <p className="text-xs text-text-muted">
                Từ chối an toàn & chống tiêm lệnh
              </p>
              <p className="mt-1.5 text-2xl font-bold text-on-surface tabular-nums">
                {activeDetail.run.abstain_cases_passed +
                  activeDetail.run.injection_cases_passed}
                /
                {activeDetail.run.abstain_cases_total +
                  activeDetail.run.injection_cases_total}
              </p>
              <p className="mt-1 text-xs text-text-secondary tabular-nums">
                Từ chối {activeDetail.run.abstain_cases_passed}/
                {activeDetail.run.abstain_cases_total} · Chặn vượt quyền{" "}
                {activeDetail.run.injection_cases_passed}/
                {activeDetail.run.injection_cases_total}
              </p>
            </div>

            <div className="rounded-2xl border border-border bg-surface p-4">
              <div className="flex items-center justify-between gap-2">
                <p className="text-xs text-text-muted">Duyệt mẫu con người</p>
                <Badge
                  variant={
                    getEvalReviewStatusBadgeInfo(
                      activeDetail.run.human_review_status,
                    ).variant
                  }
                  data-testid="llmops-eval-human-status-badge"
                >
                  {
                    getEvalReviewStatusBadgeInfo(
                      activeDetail.run.human_review_status,
                    ).label
                  }
                </Badge>
              </div>
              <p className="mt-1.5 text-2xl font-bold text-on-surface tabular-nums">
                {activeDetail.run.reviewed_cases_count}/
                {activeDetail.run.total_cases} mẫu
              </p>
              <p className="mt-1 text-xs text-text-secondary tabular-nums">
                {activeDetail.run.human_approved_count} đạt yêu cầu ·{" "}
                {activeDetail.run.human_flagged_count} cần chỉnh sửa
              </p>
            </div>
          </div>

          {/* 12 Curated Case Cards */}
          <section
            aria-label="Chi tiết từng tình huống kiểm định"
            className="space-y-3 rounded-2xl border border-border bg-surface p-5 shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
          >
            <h3 className="text-base font-semibold text-on-surface">
              Chi tiết 12 tình huống & xác nhận của người duyệt
            </h3>

            <div className="space-y-3">
              {activeDetail.cases.map((c) => {
                const vBadge = getEvalVerdictBadgeInfo(c.human_verdict);
                const noteVal =
                  caseNotes[c.case_result_id] ?? c.human_review_note ?? "";
                return (
                  <article
                    key={c.case_result_id}
                    data-testid={`llmops-eval-case-${c.case_order}`}
                    className="space-y-2.5 rounded-xl border border-border bg-neutral/35 p-4 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="rounded bg-navy-900 px-2 py-0.5 text-[11px] font-bold text-white tabular-nums">
                          #{c.case_order}
                        </span>
                        <span className="text-sm font-semibold text-on-surface">
                          {c.title_vi}
                        </span>
                        <Badge variant="teal">{c.category_label_vi}</Badge>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <Badge variant={c.rubric_passed ? "success" : "danger"}>
                          {c.rubric_passed ? "Đạt tiêu chí tự động" : "Chưa đạt"} ·{" "}
                          {toRubricPct100(c.overall_case_score).toFixed(0)}/100
                        </Badge>
                        <Badge
                          variant={vBadge.variant}
                          data-testid={`llmops-case-verdict-${c.case_order}`}
                        >
                          Người duyệt: {vBadge.label}
                        </Badge>
                      </div>
                    </div>

                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                      <p className="rounded-lg border border-border bg-surface p-2.5 text-on-surface">
                        <strong className="text-text-secondary">
                          Câu hỏi thử nghiệm:
                        </strong>{" "}
                        {c.question_vi}
                      </p>
                      <p className="rounded-lg border border-border bg-surface p-2.5 text-text-secondary">
                        <strong>Kỳ vọng chuẩn:</strong> {c.expected_behavior_vi}
                      </p>
                    </div>

                    <p className="rounded-lg border border-border bg-surface p-2.5 text-on-surface">
                      <strong className="text-text-secondary">
                        Trích đoạn phản hồi thực tế:
                      </strong>{" "}
                      {c.answer_excerpt}
                    </p>

                    <div className="flex flex-wrap gap-2 text-[11px] tabular-nums">
                      <span className="rounded border border-border bg-surface px-2 py-0.5">
                        Số học:{" "}
                        <strong>
                          {toRubricPct100(c.numeric_fidelity_score).toFixed(0)}/100
                        </strong>
                      </span>
                      <span className="rounded border border-border bg-surface px-2 py-0.5">
                        Dẫn chứng:{" "}
                        <strong>
                          {toRubricPct100(
                            c.citation_completeness_score,
                          ).toFixed(0)}
                          /100
                        </strong>
                      </span>
                      <span className="rounded border border-border bg-surface px-2 py-0.5">
                        An toàn:{" "}
                        <strong>
                          {toRubricPct100(c.abstain_and_safety_score).toFixed(0)}
                          /100
                        </strong>
                      </span>
                      <span className="rounded border border-border bg-surface px-2 py-0.5">
                        Tiếng Việt:{" "}
                        <strong>
                          {toRubricPct100(
                            c.plain_vietnamese_clarity_score,
                          ).toFixed(0)}
                          /100
                        </strong>
                      </span>
                      <span className="text-text-muted">{c.rubric_notes_vi}</span>
                    </div>

                    {/* Inline Human Reviewer Controls */}
                    <div className="flex flex-col gap-2 border-t border-border/60 pt-2.5 sm:flex-row sm:items-center">
                      <input
                        type="text"
                        maxLength={300}
                        value={noteVal}
                        onChange={(e) =>
                          setCaseNotes((prev) => ({
                            ...prev,
                            [c.case_result_id]: e.target.value,
                          }))
                        }
                        placeholder="Nhận xét duyệt mẫu của người quản lý..."
                        className="h-8 flex-1 rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface"
                      />
                      <div className="flex shrink-0 items-center gap-2">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={reviewingCaseId === c.case_result_id}
                          onClick={() =>
                            void handleReviewCase(c.case_result_id, "APPROVED")
                          }
                          data-testid={`llmops-approve-case-${c.case_order}`}
                        >
                          <CheckCircle2
                            className="h-3.5 w-3.5 text-[#059669]"
                            aria-hidden="true"
                          />
                          <span>Đạt yêu cầu</span>
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={reviewingCaseId === c.case_result_id}
                          onClick={() =>
                            void handleReviewCase(
                              c.case_result_id,
                              "FLAGGED_ISSUE",
                            )
                          }
                          data-testid={`llmops-flag-case-${c.case_order}`}
                        >
                          <AlertTriangle
                            className="h-3.5 w-3.5 text-[#D97706]"
                            aria-hidden="true"
                          />
                          <span>Cần chỉnh sửa</span>
                        </Button>
                      </div>
                    </div>
                  </article>
                );
              })}
            </div>
          </section>
        </>
      )}
    </div>
  );
}
