"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowLeft,
  BarChart3,
  BookOpen,
  BookOpenCheck,
  CheckCircle2,
  ChevronDown,
  ClipboardCheck,
  Clock,
  Eraser,
  ExternalLink,
  FileSpreadsheet,
  Gauge,
  Layers,
  MessageSquarePlus,
  MessageSquareText,
  RefreshCw,
  RotateCcw,
  Send,
  Settings2,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  X,
} from "lucide-react";
import {
  AssistantChartDraftCard,
  AssistantReportDraftCard,
} from "@/components/assistant/assistant-draft-cards";
import {
  buildAssistantDeepLinkHref,
  classifyAiError,
  formatLocationDisplayName,
  formatScopeDisplayText,
  getAiStatusPresentation,
  getAssistantSubmitGuard,
  getKnowledgeTrustBadgeInfo,
  getToolStatusBadgeInfo,
  getVerificationBadgePresentation,
  normalizeQuestionDraft,
  ORIGIN_SURFACE_LABELS_VI,
  parseAssistantSearchParams,
  SUGGESTED_ASSISTANT_QUESTIONS,
  validateAssistantForm,
  type AiErrorPresentation,
} from "@/components/assistant/assistant-helpers";
import {
  AssistantEvaluationPanel,
  AssistantMessageFeedbackBar,
  AssistantOperationsPanel,
  AssistantTurnTelemetryPills,
} from "@/components/assistant/assistant-llmops-panels";
import { KnowledgeWorkspacePanel } from "@/components/knowledge/knowledge-view";
import { AssistantAgentWorkflowsPanel } from "@/components/assistant/assistant-agent-workflows-panel";
import { API_STATUS_REFRESH_EVENT } from "@/components/layout/api-status-badge";
import { userHasPermission } from "@/components/settings/user-role-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  ApiClientError,
  deleteAssistantConversation,
  fetchAiLlmopsWorkspace,
  fetchAiOperationalSummary,
  fetchAiStatus,
  fetchAssistantConversationDetail,
  fetchAssistantConversations,
  fetchAssistantTools,
  fetchBusinessAnalytics,
  fetchOrgLocations,
  postAssistantChatTurn,
  postAssistantConversationMessage,
  updateAssistantRetentionPolicy,
  type BusinessAnalyticsFilters,
} from "@/lib/api/client";
import {
  formatCurrency,
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  AiLlmopsWorkspaceResponse,
  AiMessageFeedbackItem,
  AiOperationalSummaryResponse,
  AiProviderStatus,
  AssistantConversationSummaryItem,
  AssistantMessageItem,
  AssistantOriginSurface,
  AssistantRetentionPolicyPublic,
  AssistantToolCatalogResponse,
  AssistantTurnTelemetrySummary,
  AssistantWorkspaceTab,
} from "@/types/ai";
import type { AuthUserPublic } from "@/types/auth";
import type { BusinessAnalyticsResponse } from "@/types/dashboard";
import type { MetricCompareMode, MetricGrain } from "@/types/metrics";
import type { OrgLocationItem } from "@/types/organization";
import type { ReportType } from "@/types/reports";

interface TurnErrorState {
  presentation: AiErrorPresentation;
}

export interface AssistantViewProps {
  user?: AuthUserPublic | null;
}

const GRAIN_LABELS_VI: Readonly<Record<MetricGrain, string>> = {
  day: "Theo ngày",
  week: "Theo tuần",
  month: "Theo tháng",
  year: "Theo năm",
};

const COMPARE_MODE_LABELS_VI: Readonly<Record<MetricCompareMode, string>> = {
  none: "Không so sánh kỳ",
  previous_period: "So với kỳ liền trước",
  same_period_last_year: "So với cùng kỳ năm trước",
};

export function AssistantView({ user }: AssistantViewProps) {
  if (user !== undefined && !userHasPermission(user, "assistant:use")) {
    return (
      <section
        aria-label="Thông báo quyền sử dụng Trợ lý phân tích"
        data-testid="assistant-permission-denied"
        className="mx-auto my-6 max-w-xl rounded-2xl border border-border bg-surface p-6 text-center shadow-[0_1px_3px_rgba(16,42,67,0.05)] sm:p-8"
      >
        <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-primary-soft text-primary">
          <ShieldCheck className="h-6 w-6" aria-hidden="true" />
        </div>
        <h2 className="mt-4 text-lg font-semibold text-on-surface">
          Tài khoản của bạn chưa được cấp quyền sử dụng Trợ lý phân tích
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-text-secondary">
          Bạn có thể quay về màn hình Tổng quan kinh doanh để theo dõi các chỉ số báo cáo được phân quyền, hoặc gửi yêu cầu cấp quyền trong phần Cài đặt.
        </p>
        <div className="mt-5 flex flex-wrap items-center justify-center gap-3">
          <Link
            href="/dashboard"
            data-testid="assistant-back-dashboard-link"
            className="inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-primary px-4 text-sm font-semibold text-on-primary transition-colors hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            <span>Tổng quan kinh doanh</span>
          </Link>
          <Link
            href="/settings"
            className="inline-flex h-10 items-center justify-center rounded-lg border border-border-strong bg-surface px-4 text-sm font-medium text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Gửi yêu cầu cấp quyền</span>
          </Link>
        </div>
      </section>
    );
  }

  return <AssistantWorkspaceInner user={user} />;
}

function AssistantWorkspaceInner({ user }: AssistantViewProps) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const urlContext = useMemo(
    () => parseAssistantSearchParams((k) => searchParams.get(k)),
    [searchParams],
  );

  const [activeTab, setActiveTab] = useState<AssistantWorkspaceTab>(
    urlContext.view,
  );
  const [operationalSummary, setOperationalSummary] =
    useState<AiOperationalSummaryResponse | null>(null);
  const [llmopsWorkspace, setLlmopsWorkspace] =
    useState<AiLlmopsWorkspaceResponse | null>(null);
  const [llmopsLoading, setLlmopsLoading] = useState(false);
  const [llmopsError, setLlmopsError] = useState<string>("");
  const [turnTelemetryByMsgId, setTurnTelemetryByMsgId] = useState<
    Record<string, AssistantTurnTelemetrySummary>
  >({});

  const [aiStatus, setAiStatus] = useState<AiProviderStatus | null>(null);
  const [statusLoading, setStatusLoading] = useState(true);
  const [statusError, setStatusError] = useState(false);

  const [toolCatalog, setToolCatalog] =
    useState<AssistantToolCatalogResponse | null>(null);
  const [toolsModalOpen, setToolsModalOpen] = useState(false);

  const [conversations, setConversations] = useState<
    AssistantConversationSummaryItem[]
  >([]);
  const [conversationsLoading, setConversationsLoading] = useState(true);
  const [activeConversationId, setActiveConversationId] = useState<string>("");
  const [activeConversation, setActiveConversation] =
    useState<AssistantConversationSummaryItem | null>(null);
  const [messages, setMessages] = useState<AssistantMessageItem[]>([]);
  const [messagesLoading, setMessagesLoading] = useState(false);

  const [retentionPolicy, setRetentionPolicy] =
    useState<AssistantRetentionPolicyPublic | null>(null);
  const [retentionModalOpen, setRetentionModalOpen] = useState(false);
  const [retentionDaysDraft, setRetentionDaysDraft] = useState<number>(90);
  const [maxMsgsDraft, setMaxMsgsDraft] = useState<number>(60);
  const [autoPurgeDraft, setAutoPurgeDraft] = useState<boolean>(true);
  const [retentionSaving, setRetentionSaving] = useState(false);
  const [retentionNotice, setRetentionNotice] = useState<string>("");

  const [orgLocations, setOrgLocations] = useState<OrgLocationItem[]>([]);

  const [analyticsData, setAnalyticsData] =
    useState<BusinessAnalyticsResponse | null>(null);
  const [analyticsLoading, setAnalyticsLoading] = useState(true);
  const [analyticsRefreshing, setAnalyticsRefreshing] = useState(false);
  const [analyticsError, setAnalyticsError] = useState<string>("");

  const [originSurface, setOriginSurface] =
    useState<AssistantOriginSurface>("assistant");
  const [originWidgetId, setOriginWidgetId] = useState<string | null>(null);
  const [startDate, setStartDate] = useState<string>("");
  const [endDate, setEndDate] = useState<string>("");
  const [category, setCategory] = useState<string>("");
  const [locationId, setLocationId] = useState<string>("");
  const [channel, setChannel] = useState<string>("");
  const [productId, setProductId] = useState<string>("");
  const [grain, setGrain] = useState<MetricGrain>("day");
  const [compareMode, setCompareMode] = useState<MetricCompareMode>("none");
  const [reportType, setReportType] = useState<ReportType | null>(null);
  const [forecastHorizon, setForecastHorizon] = useState<7 | 14 | 30>(7);

  const [mobileFiltersOpen, setMobileFiltersOpen] = useState(false);
  const [question, setQuestion] = useState<string>("");
  const [wantChartDraft, setWantChartDraft] = useState(false);
  const [wantReportDraft, setWantReportDraft] = useState(false);
  const [formWarning, setFormWarning] = useState<string>("");

  const [isGenerating, setIsGenerating] = useState(false);
  const [turnError, setTurnError] = useState<TurnErrorState | null>(null);

  const inFlightSubmitRef = useRef(false);
  const turnAbortRef = useRef<AbortController | null>(null);
  const analyticsAbortRef = useRef<AbortController | null>(null);
  const scopeSeqRef = useRef(0);
  const questionInputRef = useRef<HTMLTextAreaElement | null>(null);
  const threadScrollRef = useRef<HTMLDivElement | null>(null);
  const toolsTriggerRef = useRef<HTMLButtonElement | null>(null);
  const retentionTriggerRef = useRef<HTMLButtonElement | null>(null);
  const initialUrlContextRef = useRef(urlContext);

  const loadStatusAndTools = useCallback(async (signal?: AbortSignal) => {
    setStatusLoading(true);
    setStatusError(false);
    let aborted = false;
    try {
      const statusRes = await fetchAiStatus(signal);
      setAiStatus(statusRes);
      setStatusLoading(false);
      const [toolsRes, opRes] = await Promise.all([
        fetchAssistantTools(signal).catch(() => null),
        fetchAiOperationalSummary(signal).catch(() => null),
      ]);
      if (toolsRes) {
        setToolCatalog(toolsRes);
      }
      if (opRes) {
        setOperationalSummary(opRes);
      }
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        aborted = true;
        return;
      }
      setAiStatus(null);
      setStatusError(true);
    } finally {
      if (!aborted) {
        setStatusLoading(false);
      }
    }
  }, []);

  const loadLlmopsWorkspaceData = useCallback(async (signal?: AbortSignal) => {
    setLlmopsLoading(true);
    setLlmopsError("");
    try {
      const [ws, opRes] = await Promise.all([
        fetchAiLlmopsWorkspace(signal),
        fetchAiOperationalSummary(signal).catch(() => null),
      ]);
      setLlmopsWorkspace(ws);
      if (opRes) {
        setOperationalSummary(opRes);
      }
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setLlmopsError(formatUserFacingError(error));
    } finally {
      setLlmopsLoading(false);
    }
  }, []);

  const loadConversationsList = useCallback(async (signal?: AbortSignal) => {
    setConversationsLoading(true);
    try {
      const res = await fetchAssistantConversations(30, signal);
      setConversations(res.items);
      setRetentionPolicy(res.retention_policy);
      setRetentionDaysDraft(res.retention_policy.retention_days);
      setMaxMsgsDraft(res.retention_policy.max_messages_per_conversation);
      setAutoPurgeDraft(res.retention_policy.auto_purge_expired);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
    } finally {
      setConversationsLoading(false);
    }
  }, []);

  const loadConversationDetail = useCallback(
    async (convId: string, signal?: AbortSignal) => {
      setMessagesLoading(true);
      setTurnError(null);
      try {
        const detail = await fetchAssistantConversationDetail(convId, signal);
        setActiveConversationId(detail.conversation.conversation_id);
        setActiveConversation(detail.conversation);
        setMessages(detail.messages);
        setRetentionPolicy(detail.retention_policy);

        const s = detail.conversation.scope;
        setOriginSurface(detail.conversation.origin_surface);
        setOriginWidgetId(detail.conversation.origin_widget_id);
        setStartDate(s.start_date ?? "");
        setEndDate(s.end_date ?? "");
        setCategory(s.category ?? "");
        setLocationId(s.location_id ?? "");
        setChannel(s.channel ?? "");
        setProductId(s.product_id ?? "");
        setGrain(s.grain ?? "day");
        setCompareMode(s.compare_mode ?? "none");
        setReportType(s.report_type ?? null);
        setForecastHorizon(s.forecast_horizon ?? 7);
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setActiveConversationId("");
        setActiveConversation(null);
        setMessages([]);
      } finally {
        setMessagesLoading(false);
      }
    },
    [],
  );

  const loadAnalyticsPreview = useCallback(
    async (
      filters: BusinessAnalyticsFilters,
      options?: { silent?: boolean; signal?: AbortSignal },
    ) => {
      if (!options?.silent) {
        setAnalyticsLoading(true);
      } else {
        setAnalyticsRefreshing(true);
      }
      setAnalyticsError("");

      let aborted = false;
      try {
        const result = await fetchBusinessAnalytics(filters, options?.signal);
        setAnalyticsData(result);
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
          aborted = true;
          return;
        }
        setAnalyticsData(null);
        setAnalyticsError("Không thể tải dữ liệu phạm vi phân tích.");
      } finally {
        if (!aborted) {
          setAnalyticsLoading(false);
          setAnalyticsRefreshing(false);
        }
      }
    },
    [],
  );

  useEffect(() => {
    const controller = new AbortController();
    const initCtx = initialUrlContextRef.current;
    const timer = window.setTimeout(() => {
      void loadStatusAndTools(controller.signal);
      void loadConversationsList(controller.signal);
      if (!user || userHasPermission(user, "org:view")) {
        void fetchOrgLocations(false, controller.signal)
          .then((res) =>
            setOrgLocations(
              res.items.filter((loc) => loc.status === "ACTIVE" && !loc.is_system_unknown),
            ),
          )
          .catch(() => setOrgLocations([]));
      }

      setOriginSurface(initCtx.originSurface);
      setOriginWidgetId(initCtx.originWidgetId);
      setStartDate(initCtx.scope.start_date ?? "");
      setEndDate(initCtx.scope.end_date ?? "");
      setCategory(initCtx.scope.category ?? "");
      setLocationId(initCtx.scope.location_id ?? "");
      setChannel(initCtx.scope.channel ?? "");
      setProductId(initCtx.scope.product_id ?? "");
      setGrain(initCtx.scope.grain);
      setCompareMode(initCtx.scope.compare_mode);
      setReportType(initCtx.scope.report_type);
      setForecastHorizon(initCtx.scope.forecast_horizon);
      setWantChartDraft(initCtx.requestedChartDraft);
      setWantReportDraft(initCtx.requestedReportDraft);
      if (initCtx.prefillPrompt) {
        setQuestion(initCtx.prefillPrompt);
      }
      if (initCtx.conversationId) {
        void loadConversationDetail(initCtx.conversationId, controller.signal);
      }
      void loadAnalyticsPreview(
        {
          startDate: initCtx.scope.start_date ?? undefined,
          endDate: initCtx.scope.end_date ?? undefined,
          category: initCtx.scope.category ?? undefined,
          channel: initCtx.scope.channel ?? undefined,
          productId: initCtx.scope.product_id ?? undefined,
        },
        { signal: controller.signal },
      );
    }, 0);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
      turnAbortRef.current?.abort();
      analyticsAbortRef.current?.abort();
    };
  }, [
    loadAnalyticsPreview,
    loadConversationDetail,
    loadConversationsList,
    loadStatusAndTools,
    user,
  ]);

  useEffect(() => {
    const el = threadScrollRef.current;
    if (!el) return;
    if (messages.length > 0 || isGenerating) {
      el.scrollTo({ top: el.scrollHeight, behavior: "smooth" });
    }
  }, [messages.length, isGenerating]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setActiveTab(urlContext.view);
    }, 0);
    return () => window.clearTimeout(timer);
  }, [urlContext.view]);

  useEffect(() => {
    if (
      !operationalSummary?.can_manage_llmops ||
      (activeTab !== "operations" && activeTab !== "evaluation")
    ) {
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadLlmopsWorkspaceData(controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [
    activeTab,
    loadLlmopsWorkspaceData,
    operationalSummary?.can_manage_llmops,
  ]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        if (toolsModalOpen) {
          setToolsModalOpen(false);
          toolsTriggerRef.current?.focus();
        } else if (retentionModalOpen) {
          setRetentionModalOpen(false);
          retentionTriggerRef.current?.focus();
        }
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [toolsModalOpen, retentionModalOpen]);

  const abortPendingTurn = useCallback(() => {
    scopeSeqRef.current += 1;
    if (turnAbortRef.current) {
      turnAbortRef.current.abort();
      turnAbortRef.current = null;
    }
    inFlightSubmitRef.current = false;
    setIsGenerating(false);
    setTurnError(null);
  }, []);

  const refreshAnalyticsForScope = useCallback(
    (nextStart: string, nextEnd: string, nextCat: string, nextChan: string, nextPid: string) => {
      if (nextStart && nextEnd && nextStart > nextEnd) {
        setFormWarning("Ngày bắt đầu không được lớn hơn ngày kết thúc.");
        return;
      }
      setFormWarning("");
      analyticsAbortRef.current?.abort();
      const controller = new AbortController();
      analyticsAbortRef.current = controller;
      void loadAnalyticsPreview(
        {
          startDate: nextStart || undefined,
          endDate: nextEnd || undefined,
          category: nextCat || undefined,
          channel: nextChan || undefined,
          productId: nextPid || undefined,
        },
        { silent: analyticsData !== null, signal: controller.signal },
      );
    },
    [analyticsData, loadAnalyticsPreview],
  );

  const handleStartNewConversation = () => {
    abortPendingTurn();
    setActiveConversationId("");
    setActiveConversation(null);
    setMessages([]);
    setQuestion("");
    setFormWarning("");
    questionInputRef.current?.focus();
  };

  const handleDeleteConversation = async (convId: string) => {
    try {
      await deleteAssistantConversation(convId);
      setConversations((prev) =>
        prev.filter((item) => item.conversation_id !== convId),
      );
      if (activeConversationId === convId) {
        handleStartNewConversation();
      }
    } catch {
      // Ignore transient delete errors
    }
  };

  const handleResetFilters = () => {
    abortPendingTurn();
    setStartDate("");
    setEndDate("");
    setCategory("");
    setLocationId("");
    setChannel("");
    setProductId("");
    setGrain("day");
    setCompareMode("none");
    setReportType(null);
    setFormWarning("");
    refreshAnalyticsForScope("", "", "", "", "");
  };

  const handleRefreshAll = () => {
    window.dispatchEvent(new Event(API_STATUS_REFRESH_EVENT));
    void loadStatusAndTools();
    void loadConversationsList();
    refreshAnalyticsForScope(startDate, endDate, category, channel, productId);
  };

  const handleSaveRetentionPolicy = async (
    e: React.FormEvent<HTMLFormElement>,
  ) => {
    e.preventDefault();
    if (retentionSaving) return;
    setRetentionSaving(true);
    setRetentionNotice("");
    try {
      const updated = await updateAssistantRetentionPolicy({
        retention_days: retentionDaysDraft,
        max_messages_per_conversation: maxMsgsDraft,
        auto_purge_expired: autoPurgeDraft,
      });
      setRetentionPolicy(updated);
      setRetentionNotice("Đã lưu chính sách thời hạn lưu trữ hội thoại.");
      void loadConversationsList();
    } catch (err) {
      setRetentionNotice(formatUserFacingError(err));
    } finally {
      setRetentionSaving(false);
    }
  };

  const statusPresentation = getAiStatusPresentation(aiStatus, statusError);
  const submitGuard = getAssistantSubmitGuard({
    statusPresentation,
    analyticsLoading,
    analyticsError,
    analyticsTotalRecords: analyticsData ? analyticsData.total_records : null,
  });

  const submitTurn = async () => {
    if (inFlightSubmitRef.current || !submitGuard.canSubmit) {
      return;
    }

    const validationError = validateAssistantForm(question, startDate, endDate);
    if (validationError) {
      setFormWarning(validationError);
      return;
    }

    setFormWarning("");
    setTurnError(null);

    const requestSeq = scopeSeqRef.current;
    turnAbortRef.current?.abort();
    const controller = new AbortController();
    turnAbortRef.current = controller;

    inFlightSubmitRef.current = true;
    setIsGenerating(true);

    const normalizedQ = normalizeQuestionDraft(question);
    const scopeOverride = {
      start_date: startDate || null,
      end_date: endDate || null,
      category: category || null,
      product_id: productId || null,
      channel: channel || null,
      location_id: locationId || null,
      grain,
      compare_mode: compareMode,
      report_type: reportType,
      forecast_horizon: forecastHorizon,
    };

    try {
      const response = activeConversationId
        ? await postAssistantConversationMessage(
            activeConversationId,
            {
              question: normalizedQ,
              origin_surface: originSurface,
              origin_widget_id: originWidgetId,
              scope_override: scopeOverride,
              requested_chart_draft: wantChartDraft,
              requested_report_draft: wantReportDraft,
            },
            controller.signal,
          )
        : await postAssistantChatTurn(
            {
              question: normalizedQ,
              origin_surface: originSurface,
              origin_widget_id: originWidgetId,
              scope_override: scopeOverride,
              requested_chart_draft: wantChartDraft,
              requested_report_draft: wantReportDraft,
            },
            controller.signal,
          );

      if (scopeSeqRef.current !== requestSeq) {
        return;
      }

      setActiveConversationId(response.conversation.conversation_id);
      setActiveConversation(response.conversation);
      if (response.telemetry) {
        const tel = response.telemetry;
        setTurnTelemetryByMsgId((prev) => ({
          ...prev,
          [response.assistant_message.message_id]: tel,
        }));
      }
      setMessages((prev) => [
        ...prev,
        response.user_message,
        response.assistant_message,
      ]);
      setConversations((prev) => {
        const rest = prev.filter(
          (c) => c.conversation_id !== response.conversation.conversation_id,
        );
        return [response.conversation, ...rest];
      });
      setQuestion("");
      void fetchAiOperationalSummary()
        .then((op) => setOperationalSummary(op))
        .catch(() => null);
      window.dispatchEvent(new Event(API_STATUS_REFRESH_EVENT));
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      if (scopeSeqRef.current !== requestSeq) {
        return;
      }
      if (error instanceof ApiClientError) {
        setTurnError({
          presentation: classifyAiError(error.errorCode, error.status),
        });
      } else {
        setTurnError({
          presentation: classifyAiError("UNKNOWN_ERROR", 502),
        });
      }
    } finally {
      if (scopeSeqRef.current === requestSeq) {
        inFlightSubmitRef.current = false;
        setIsGenerating(false);
        turnAbortRef.current = null;
      }
    }
  };

  const handleFormSubmit = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    void submitTurn();
  };

  const normalizedLen = normalizeQuestionDraft(question).length;
  const hasFilter = Boolean(
    startDate ||
      endDate ||
      category ||
      locationId ||
      channel ||
      productId ||
      grain !== "day" ||
      compareMode !== "none" ||
      reportType,
  );

  const availableRangeLabel = analyticsData?.available_date_range
    ? `${formatDateVi(analyticsData.available_date_range.start_date)} – ${formatDateVi(
        analyticsData.available_date_range.end_date,
      )}`
    : "Chưa có dữ liệu";

  const selectedLocationName = useMemo(() => {
    if (!locationId) return "";
    const found = orgLocations.find((l) => l.location_id === locationId);
    return found
      ? formatLocationDisplayName(found.location_name, found.location_code)
      : formatLocationDisplayName(locationId);
  }, [locationId, orgLocations]);

  const activeScopeSummary = (() => {
    const parts: string[] = [];
    if (startDate || endDate) {
      const fromText = startDate ? formatDateVi(startDate) : "...";
      const toText = endDate ? formatDateVi(endDate) : "...";
      parts.push(`${fromText} – ${toText}`);
    } else if (analyticsData?.available_date_range) {
      parts.push(availableRangeLabel);
    } else {
      parts.push("Toàn kỳ");
    }
    if (selectedLocationName) {
      parts.push(selectedLocationName);
    }
    if (category) {
      parts.push(category);
    } else {
      parts.push("Tất cả danh mục");
    }
    if (grain !== "day") {
      parts.push(GRAIN_LABELS_VI[grain]);
    }
    if (compareMode !== "none") {
      parts.push(COMPARE_MODE_LABELS_VI[compareMode]);
    }
    return parts.join(" · ");
  })();

  const permittedToolsCount = toolCatalog
    ? toolCatalog.tools.filter((t) => t.is_permitted_for_current_user).length
    : 0;

  const canManageLlmops = Boolean(operationalSummary?.can_manage_llmops);
  const canUseWorkflows = Boolean(operationalSummary?.can_use_agent_workflows);
  const effectiveTab: AssistantWorkspaceTab =
    activeTab === "operations" || activeTab === "evaluation"
      ? canManageLlmops
        ? activeTab
        : "chat"
      : activeTab === "workflows" && !canUseWorkflows
        ? "chat"
        : activeTab;

  const handleSelectTab = (nextTab: AssistantWorkspaceTab) => {
    setActiveTab(nextTab);
    const nextHref = buildAssistantDeepLinkHref({
      view: nextTab,
      conversationId: activeConversationId || null,
      from: originSurface,
      widget: originWidgetId,
      startDate: startDate || null,
      endDate: endDate || null,
      category: category || null,
      productId: productId || null,
      channel: channel || null,
      locationId: locationId || null,
      grain,
      compareMode,
      reportType,
      horizon: forecastHorizon,
    });
    router.replace(nextHref, { scroll: false });
  };

  const handleMessageFeedbackSaved = (feedback: AiMessageFeedbackItem) => {
    setMessages((prev) =>
      prev.map((m) =>
        m.message_id === feedback.message_id ? { ...m, feedback } : m,
      ),
    );
    if (canManageLlmops && llmopsWorkspace) {
      void loadLlmopsWorkspaceData();
    }
  };

  return (
    <div className="space-y-4">
      {/* Single Slim Navigation & Readiness Bar */}
      <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-border bg-surface px-3 py-2 shadow-[0_1px_2px_rgba(16,42,67,0.04)]">
        <div
          role="tablist"
          aria-label="Chế độ không gian trợ lý phân tích"
          data-testid="assistant-workspace-tabs"
          className="flex flex-wrap items-center gap-1"
        >
          <button
            type="button"
            role="tab"
            aria-selected={effectiveTab === "chat"}
            onClick={() => handleSelectTab("chat")}
            data-testid="assistant-tab-chat"
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              effectiveTab === "chat"
                ? "bg-navy-900 text-white shadow-xs"
                : "text-text-secondary hover:bg-neutral hover:text-on-surface",
            )}
          >
            <MessageSquareText className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Hội thoại phân tích</span>
          </button>

          <button
            type="button"
            role="tab"
            aria-selected={effectiveTab === "knowledge"}
            onClick={() => handleSelectTab("knowledge")}
            data-testid="assistant-tab-knowledge"
            className={cn(
              "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
              effectiveTab === "knowledge"
                ? "bg-navy-900 text-white shadow-xs"
                : "text-text-secondary hover:bg-neutral hover:text-on-surface",
            )}
          >
            <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Tài liệu quy chuẩn</span>
          </button>

          {canUseWorkflows ? (
            <button
              type="button"
              role="tab"
              aria-selected={effectiveTab === "workflows"}
              onClick={() => handleSelectTab("workflows")}
              data-testid="assistant-tab-workflows"
              className={cn(
                "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                effectiveTab === "workflows"
                  ? "bg-navy-900 text-white shadow-xs"
                  : "text-text-secondary hover:bg-neutral hover:text-on-surface",
              )}
            >
              <Layers className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Quy trình tự động</span>
              {(operationalSummary?.pending_agent_approvals_count ?? 0) > 0 ? (
                <Badge variant="warning">
                  {formatNumberVi(operationalSummary?.pending_agent_approvals_count ?? 0)}
                </Badge>
              ) : null}
            </button>
          ) : null}

          {canManageLlmops ? (
            <>
              <span
                aria-hidden="true"
                className="mx-1 hidden h-4 w-px shrink-0 bg-border sm:inline-block"
              />
              <button
                type="button"
                role="tab"
                aria-selected={effectiveTab === "operations"}
                onClick={() => handleSelectTab("operations")}
                data-testid="assistant-tab-operations"
                className={cn(
                  "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  effectiveTab === "operations"
                    ? "bg-navy-900 text-white shadow-xs"
                    : "text-text-secondary hover:bg-neutral hover:text-on-surface",
                )}
              >
                <Gauge className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Vận hành & Hạn mức</span>
              </button>

              <button
                type="button"
                role="tab"
                aria-selected={effectiveTab === "evaluation"}
                onClick={() => handleSelectTab("evaluation")}
                data-testid="assistant-tab-evaluation"
                className={cn(
                  "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  effectiveTab === "evaluation"
                    ? "bg-navy-900 text-white shadow-xs"
                    : "text-text-secondary hover:bg-neutral hover:text-on-surface",
                )}
              >
                <ClipboardCheck className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Kiểm định chất lượng</span>
              </button>
            </>
          ) : null}
        </div>

        <div className="flex shrink-0 flex-wrap items-center gap-1.5 whitespace-nowrap">
          {operationalSummary ? (
            <span
              data-testid="assistant-quota-remaining"
              className="hidden rounded-lg bg-neutral px-2.5 py-1 text-[11px] font-medium text-text-secondary tabular-nums xl:inline-flex"
            >
              Còn{" "}
              <strong className="mx-1 text-on-surface">
                {formatNumberVi(operationalSummary.user_quota_remaining_today)}/
                {formatNumberVi(operationalSummary.user_daily_limit)}
              </strong>{" "}
              lượt hôm nay
            </span>
          ) : null}

          {toolCatalog ? (
            <Button
              ref={toolsTriggerRef}
              type="button"
              variant="outline"
              size="sm"
              onClick={() => setToolsModalOpen(true)}
              data-testid="assistant-open-tools-btn"
              className="h-8 px-2.5 text-xs"
            >
              <ShieldCheck className="h-3.5 w-3.5 text-secondary" aria-hidden="true" />
              <span>Công cụ ({permittedToolsCount})</span>
            </Button>
          ) : null}

          {retentionPolicy?.can_manage ? (
            <Button
              ref={retentionTriggerRef}
              type="button"
              variant="outline"
              size="sm"
              onClick={() => {
                setRetentionNotice("");
                setRetentionModalOpen(true);
              }}
              data-testid="assistant-open-retention-btn"
              className="h-8 px-2.5 text-xs"
            >
              <Settings2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Lưu trữ ({retentionPolicy.retention_days} ngày)</span>
            </Button>
          ) : null}

          {statusLoading && !aiStatus ? (
            <Badge variant="neutral" aria-live="polite">
              <RefreshCw
                className="h-3 w-3 animate-spin motion-reduce:animate-none"
                aria-hidden="true"
              />
              <span>Đang xử lý</span>
            </Badge>
          ) : (
            <Badge
              variant={statusPresentation.badgeVariant}
              aria-live="polite"
              data-testid="assistant-status-chip"
            >
              <span
                className={cn(
                  "h-2 w-2 rounded-full",
                  statusPresentation.canSubmit
                    ? "bg-[#059669]"
                    : statusPresentation.badgeVariant === "danger"
                      ? "bg-[#DC2626]"
                      : "bg-[#D97706]",
                )}
                aria-hidden="true"
              />
              <span>{statusPresentation.badgeLabel}</span>
            </Badge>
          )}

          {(!statusPresentation.canSubmit && !statusLoading) || analyticsError ? (
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={handleRefreshAll}
              className="h-8 px-2.5 text-xs"
            >
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Thử lại</span>
            </Button>
          ) : null}
        </div>
      </div>

      {effectiveTab === "workflows" ? (
        <AssistantAgentWorkflowsPanel
          scopeState={{
            start_date: startDate || null,
            end_date: endDate || null,
            category: category || null,
            product_id: productId || null,
            channel: channel || null,
            location_id: locationId || null,
            grain,
            compare_mode: compareMode,
            report_type: reportType,
            forecast_horizon: forecastHorizon,
          }}
          scopeSummaryText={activeScopeSummary}
          initialRunId={urlContext.runId || null}
          onApprovalsChanged={() => {
            void fetchAiOperationalSummary()
              .then((op) => setOperationalSummary(op))
              .catch(() => null);
          }}
        />
      ) : effectiveTab === "knowledge" ? (
        <KnowledgeWorkspacePanel embedded />
      ) : effectiveTab === "operations" ? (
        <AssistantOperationsPanel
          workspace={llmopsWorkspace}
          loading={llmopsLoading}
          error={llmopsError}
          onReload={() => void loadLlmopsWorkspaceData()}
        />
      ) : effectiveTab === "evaluation" ? (
        <AssistantEvaluationPanel
          workspace={llmopsWorkspace}
          loading={llmopsLoading}
          error={llmopsError}
          canGenerateLive={Boolean(aiStatus?.can_generate)}
          onReload={() => void loadLlmopsWorkspaceData()}
        />
      ) : (
        /* Main 2-Column Workspace */
        <div className="grid grid-cols-1 items-start gap-5 lg:grid-cols-12">
          {/* Left Column: Owned Conversations + Scope Filters */}
          <div className="space-y-4 lg:col-span-4">
            {/* Owner-Isolated Conversations Panel */}
            <section
              aria-label="Lịch sử hội thoại cá nhân"
              className="rounded-2xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
            >
              <div className="flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-semibold text-on-surface">
                    Hội thoại của tôi
                  </h2>
                  <p className="text-[11px] text-text-muted">
                    Chỉ mình bạn xem được · Lưu tối đa{" "}
                    {retentionPolicy?.retention_days ?? 90} ngày
                  </p>
                </div>
                <Button
                  type="button"
                  size="sm"
                  variant="outline"
                  onClick={handleStartNewConversation}
                  data-testid="assistant-new-conversation-btn"
                  className="h-8 px-2.5 text-xs"
                >
                  <MessageSquarePlus className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Mới</span>
                </Button>
              </div>

              <div className="mt-2.5 max-h-36 space-y-1.5 overflow-y-auto pr-1">
                {conversationsLoading ? (
                  <div className="space-y-2">
                    <Skeleton className="h-10 w-full rounded-xl" />
                    <Skeleton className="h-10 w-full rounded-xl" />
                  </div>
                ) : conversations.length === 0 ? (
                  <p className="rounded-xl border border-dashed border-border bg-neutral/50 px-3 py-2.5 text-xs text-text-muted">
                    Chưa có cuộc trò chuyện nào được lưu. Đặt câu hỏi bên phải để bắt đầu.
                  </p>
                ) : (
                  conversations.map((conv) => {
                    const isActive =
                      conv.conversation_id === activeConversationId;
                    return (
                      <div
                        key={conv.conversation_id}
                        className={cn(
                          "flex items-center justify-between gap-2 rounded-xl border px-3 py-2 text-xs transition-colors",
                          isActive
                            ? "border-primary/50 bg-primary-soft/60 text-on-surface"
                            : "border-border bg-surface hover:bg-neutral",
                        )}
                      >
                        <button
                          type="button"
                          onClick={() =>
                            void loadConversationDetail(conv.conversation_id)
                          }
                          className="min-w-0 flex-1 cursor-pointer text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          <p className="truncate font-semibold text-on-surface">
                            {conv.title}
                          </p>
                          <p className="mt-0.5 truncate text-[11px] text-text-muted tabular-nums">
                            {conv.origin_surface_label_vi} ·{" "}
                            {Math.floor(conv.message_count / 2)} lượt ·{" "}
                            {formatDateTimeVi(conv.last_message_at)}
                          </p>
                        </button>
                        <button
                          type="button"
                          onClick={() =>
                            void handleDeleteConversation(conv.conversation_id)
                          }
                          aria-label={`Xóa cuộc trò chuyện ${conv.title}`}
                          className="shrink-0 cursor-pointer rounded-md p-1.5 text-text-muted hover:bg-danger-bg hover:text-danger-text focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      </div>
                    );
                  })
                )}
              </div>
            </section>

            {/* Scope & Time Filter Panel */}
            <section
              aria-label="Phạm vi phân tích"
              className="rounded-2xl border border-border bg-surface shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
            >
              {/* Mobile collapsible toggle */}
              <div className="flex items-center justify-between gap-3 px-4 py-3.5 lg:hidden">
                <button
                  type="button"
                  aria-expanded={mobileFiltersOpen}
                  aria-controls="assistant-scope-panel"
                  onClick={() => setMobileFiltersOpen((prev) => !prev)}
                  className="flex min-w-0 flex-1 cursor-pointer items-center justify-between gap-2 rounded-lg text-left focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <span className="min-w-0">
                    <span className="flex items-center gap-2 text-sm font-semibold text-on-surface">
                      <SlidersHorizontal
                        className="h-4 w-4 shrink-0 text-primary"
                        aria-hidden="true"
                      />
                      <span>Phạm vi phân tích</span>
                    </span>
                    <span className="mt-0.5 block truncate text-xs text-text-muted tabular-nums">
                      {activeScopeSummary}
                    </span>
                  </span>
                  <ChevronDown
                    className={cn(
                      "h-4 w-4 shrink-0 text-text-muted transition-transform duration-150 motion-reduce:transition-none",
                      mobileFiltersOpen && "rotate-180",
                    )}
                    aria-hidden="true"
                  />
                </button>
              </div>

              {/* Desktop header */}
              <div className="hidden items-center justify-between gap-2 border-b border-border/70 px-4 py-3 lg:flex">
                <div className="flex items-center gap-2">
                  <SlidersHorizontal
                    className="h-4 w-4 text-primary"
                    aria-hidden="true"
                  />
                  <h2 className="text-sm font-semibold tracking-tight text-on-surface">
                    Phạm vi phân tích
                  </h2>
                </div>
                {analyticsData ? (
                  <Badge variant="neutral" className="tabular-nums">
                    {analyticsData.currency}
                  </Badge>
                ) : null}
              </div>

              <div
                id="assistant-scope-panel"
                className={cn(
                  "space-y-3 border-t border-border/70 px-4 py-3.5 lg:block lg:border-t-0",
                  mobileFiltersOpen ? "block" : "hidden",
                )}
              >
                {analyticsLoading && !analyticsData ? (
                  <div className="space-y-2.5" aria-label="Đang tải phạm vi phân tích">
                    <Skeleton className="h-9 w-full rounded-lg" />
                    <Skeleton className="h-9 w-full rounded-lg" />
                    <Skeleton className="h-9 w-full rounded-lg" />
                  </div>
                ) : analyticsError ? (
                  <div
                    className="rounded-xl border border-danger-border bg-danger-bg/60 p-3.5 text-xs text-danger-text"
                    role="alert"
                  >
                    <div className="flex items-start gap-2.5">
                      <AlertTriangle
                        className="mt-0.5 h-4 w-4 shrink-0"
                        aria-hidden="true"
                      />
                      <div className="space-y-2">
                        <p className="font-semibold">
                          Không thể tải dữ liệu. Vui lòng thử lại.
                        </p>
                        <Button
                          type="button"
                          variant="primary"
                          size="sm"
                          onClick={handleRefreshAll}
                        >
                          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Thử lại</span>
                        </Button>
                      </div>
                    </div>
                  </div>
                ) : analyticsData ? (
                  <>
                    <div className="grid grid-cols-2 gap-2.5">
                      <div>
                        <label
                          htmlFor="assistant-start-date"
                          className="block text-xs font-medium text-text-secondary"
                        >
                          Từ ngày
                        </label>
                        <input
                          id="assistant-start-date"
                          type="date"
                          value={startDate}
                          onChange={(e) => {
                            setStartDate(e.target.value);
                            refreshAnalyticsForScope(
                              e.target.value,
                              endDate,
                              category,
                              channel,
                              productId,
                            );
                          }}
                          className="mt-1 block h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        />
                      </div>

                      <div>
                        <label
                          htmlFor="assistant-end-date"
                          className="block text-xs font-medium text-text-secondary"
                        >
                          Đến ngày
                        </label>
                        <input
                          id="assistant-end-date"
                          type="date"
                          value={endDate}
                          onChange={(e) => {
                            setEndDate(e.target.value);
                            refreshAnalyticsForScope(
                              startDate,
                              e.target.value,
                              category,
                              channel,
                              productId,
                            );
                          }}
                          className="mt-1 block h-9 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                        />
                      </div>
                    </div>

                    {orgLocations.length > 0 ? (
                      <div>
                        <label
                          htmlFor="assistant-location"
                          className="block text-xs font-medium text-text-secondary"
                        >
                          Đơn vị / Chi nhánh
                        </label>
                        <div className="relative mt-1">
                          <select
                            id="assistant-location"
                            value={locationId}
                            onChange={(e) => setLocationId(e.target.value)}
                            className="block h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pr-8 pl-3 text-xs font-medium text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:text-sm"
                          >
                            <option value="">Toàn bộ đơn vị được phân quyền</option>
                            {orgLocations.map((loc) => (
                              <option key={loc.location_id} value={loc.location_id}>
                                {formatLocationDisplayName(
                                  loc.location_name,
                                  loc.location_code,
                                )}
                              </option>
                            ))}
                          </select>
                          <ChevronDown
                            className="pointer-events-none absolute top-1/2 right-2.5 h-4 w-4 -translate-y-1/2 text-text-muted"
                            aria-hidden="true"
                          />
                        </div>
                      </div>
                    ) : null}

                    <div>
                      <label
                        htmlFor="assistant-category"
                        className="block text-xs font-medium text-text-secondary"
                      >
                        Danh mục
                      </label>
                      <div className="relative mt-1">
                        <select
                          id="assistant-category"
                          value={category}
                          onChange={(e) => {
                            setCategory(e.target.value);
                            refreshAnalyticsForScope(
                              startDate,
                              endDate,
                              e.target.value,
                              channel,
                              productId,
                            );
                          }}
                          className="block h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pr-8 pl-3 text-xs font-medium text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary sm:text-sm"
                        >
                          <option value="">Tất cả danh mục</option>
                          {analyticsData.available_categories.map((cat) => (
                            <option key={cat} value={cat}>
                              {cat}
                            </option>
                          ))}
                        </select>
                        <ChevronDown
                          className="pointer-events-none absolute top-1/2 right-2.5 h-4 w-4 -translate-y-1/2 text-text-muted"
                          aria-hidden="true"
                        />
                      </div>
                    </div>

                    <div className="grid grid-cols-2 gap-2.5">
                      <div>
                        <label
                          htmlFor="assistant-grain"
                          className="block text-xs font-medium text-text-secondary"
                        >
                          Mức gộp
                        </label>
                        <div className="relative mt-1">
                          <select
                            id="assistant-grain"
                            value={grain}
                            onChange={(e) =>
                              setGrain(e.target.value as MetricGrain)
                            }
                            className="block h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pr-7 pl-2.5 text-xs font-medium text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          >
                            <option value="day">Theo ngày</option>
                            <option value="week">Theo tuần</option>
                            <option value="month">Theo tháng</option>
                            <option value="year">Theo năm</option>
                          </select>
                          <ChevronDown
                            className="pointer-events-none absolute top-1/2 right-2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                            aria-hidden="true"
                          />
                        </div>
                      </div>

                      <div>
                        <label
                          htmlFor="assistant-compare-mode"
                          className="block text-xs font-medium text-text-secondary"
                        >
                          So sánh kỳ
                        </label>
                        <div className="relative mt-1">
                          <select
                            id="assistant-compare-mode"
                            value={compareMode}
                            onChange={(e) =>
                              setCompareMode(e.target.value as MetricCompareMode)
                            }
                            className="block h-9 w-full appearance-none rounded-lg border border-border-strong bg-surface pr-7 pl-2.5 text-xs font-medium text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          >
                            <option value="none">Không so sánh</option>
                            <option value="previous_period">
                              Kỳ liền trước
                            </option>
                            <option value="same_period_last_year">
                              Cùng kỳ năm trước
                            </option>
                          </select>
                          <ChevronDown
                            className="pointer-events-none absolute top-1/2 right-2 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
                            aria-hidden="true"
                          />
                        </div>
                      </div>
                    </div>

                    {/* Scope quick numbers (no truncation on full VND currency) */}
                    <div
                      className={cn(
                        "space-y-1.5 rounded-xl border border-border bg-neutral/70 px-3 py-2.5",
                        analyticsRefreshing && "opacity-70 transition-opacity",
                      )}
                    >
                      <div className="flex items-baseline justify-between gap-2">
                        <span className="text-xs text-text-muted">Doanh thu kỳ</span>
                        <span className="text-sm font-bold whitespace-nowrap text-on-surface tabular-nums">
                          {formatCurrency(
                            analyticsData.total_revenue,
                            analyticsData.currency,
                          )}
                        </span>
                      </div>
                      <div className="flex items-baseline justify-between gap-2 border-t border-border/60 pt-1.5">
                        <span className="text-xs text-text-muted">Số đơn hàng</span>
                        <span className="text-xs font-semibold whitespace-nowrap text-on-surface tabular-nums">
                          {formatNumberVi(analyticsData.total_orders)} đơn
                        </span>
                      </div>
                    </div>

                    <div className="flex items-center justify-between gap-2 pt-0.5">
                      <span className="text-[11px] whitespace-nowrap text-text-muted tabular-nums">
                        {availableRangeLabel}
                      </span>
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        disabled={!hasFilter || analyticsRefreshing}
                        onClick={handleResetFilters}
                        className="h-7 px-2.5 text-xs"
                      >
                        <RotateCcw className="h-3 w-3" aria-hidden="true" />
                        <span>Đặt lại</span>
                      </Button>
                    </div>
                  </>
                ) : null}
              </div>
            </section>
          </div>

          {/* Right Column: Unified Conversation Frame (Scrollable Thread + Fixed Bottom Composer) */}
          <div className="lg:col-span-8">
            <section
              aria-label="Nội dung hội thoại và đặt câu hỏi phân tích"
              className="flex flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-[0_1px_3px_rgba(16,42,67,0.05)] lg:h-[calc(100vh-165px)] lg:min-h-[540px]"
            >
              {/* Compact Conversation Header */}
              <div className="flex shrink-0 flex-wrap items-center justify-between gap-2 border-b border-border/70 px-4 py-3 sm:px-5">
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="truncate text-sm font-semibold text-on-surface sm:text-base">
                      {activeConversation
                        ? activeConversation.title
                        : "Hội thoại phân tích có dẫn chứng"}
                    </h2>
                    {originSurface !== "assistant" || originWidgetId ? (
                      <Badge variant="teal">
                        Từ {ORIGIN_SURFACE_LABELS_VI[originSurface]}
                      </Badge>
                    ) : null}
                  </div>
                  <p className="mt-0.5 truncate text-xs text-text-muted tabular-nums">
                    {activeConversation
                      ? formatScopeDisplayText(
                          activeConversation.scope_summary_text,
                        )
                      : `Phạm vi: ${activeScopeSummary}`}
                  </p>
                </div>
                {activeConversation ? (
                  <Badge variant="neutral" className="shrink-0 tabular-nums">
                    {Math.floor(activeConversation.message_count / 2)} lượt hỏi–đáp
                  </Badge>
                ) : null}
              </div>

              {/* Scrollable Messages Area */}
              <div
                ref={threadScrollRef}
                className="flex-1 space-y-4 overflow-y-auto px-4 py-4 sm:px-5"
              >
                {messagesLoading ? (
                  <div className="space-y-3">
                    <Skeleton className="h-16 w-4/5 rounded-2xl" />
                    <Skeleton className="h-28 w-full rounded-2xl" />
                  </div>
                ) : messages.length === 0 && !isGenerating ? (
                  <div className="flex h-full flex-col justify-center rounded-xl border border-dashed border-border bg-neutral/35 px-4 py-6 text-center sm:px-6">
                    <Sparkles
                      className="mx-auto h-6 w-6 text-primary"
                      aria-hidden="true"
                    />
                    <h3 className="mt-2 text-sm font-semibold text-on-surface">
                      Đặt câu hỏi về doanh thu, so sánh kỳ, sản phẩm, chi nhánh hoặc dự báo
                    </h3>
                    <p className="mx-auto mt-1 max-w-xl text-xs leading-relaxed text-text-secondary">
                      Mọi con số đều được tra cứu từ nguồn phân tích được cấp quyền và đối chiếu tự động kèm dẫn chứng chi tiết.
                    </p>

                    <div className="mx-auto mt-4 max-w-2xl">
                      <p className="mb-2 text-[11px] font-medium text-text-muted">
                        Chọn nhanh câu hỏi gợi ý:
                      </p>
                      <div
                        className="flex flex-wrap justify-center gap-2"
                        role="group"
                        aria-label="Gợi ý câu hỏi"
                      >
                        {SUGGESTED_ASSISTANT_QUESTIONS.map((suggestion) => (
                          <button
                            key={suggestion}
                            type="button"
                            onClick={() => {
                              setQuestion(suggestion);
                              setFormWarning("");
                              questionInputRef.current?.focus();
                            }}
                            className="cursor-pointer rounded-full border border-border bg-surface px-3 py-1.5 text-left text-xs font-medium leading-snug text-text-secondary transition-colors duration-150 hover:border-primary/40 hover:bg-primary-soft hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                          >
                            {suggestion}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>
                ) : (
                  messages.map((msg) => {
                    if (msg.role === "user") {
                      return (
                        <div
                          key={msg.message_id}
                          data-testid="assistant-user-message"
                          className="ml-auto max-w-[92%] rounded-2xl bg-navy-900 px-4 py-3 text-sm text-on-navy sm:max-w-[82%]"
                        >
                          <p className="whitespace-pre-line leading-relaxed">
                            {msg.content_text}
                          </p>
                          <p className="mt-1.5 text-[11px] text-on-navy-muted tabular-nums">
                            Lượt {(msg.turn_index + 1) / 2} ·{" "}
                            {formatDateTimeVi(msg.created_at)}
                          </p>
                        </div>
                      );
                    }

                    const verBadge = getVerificationBadgePresentation(
                      msg.verification_status,
                    );

                    return (
                      <article
                        key={msg.message_id}
                        data-testid="assistant-grounded-message"
                        className="rounded-2xl border border-border bg-surface p-4 shadow-[0_1px_2px_rgba(16,42,67,0.04)] sm:p-5"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex flex-wrap items-center gap-2">
                            <Badge
                              variant={verBadge.variant}
                              data-testid="assistant-verification-badge"
                            >
                              {msg.verification_status === "VERIFIED_GROUNDED" ? (
                                <CheckCircle2
                                  className="h-3.5 w-3.5"
                                  aria-hidden="true"
                                />
                              ) : (
                                <BookOpenCheck
                                  className="h-3.5 w-3.5"
                                  aria-hidden="true"
                                />
                              )}
                              <span>{verBadge.label}</span>
                            </Badge>
                            {turnTelemetryByMsgId[msg.message_id]?.cache_hit ? (
                              <Badge
                                variant="teal"
                                data-testid="assistant-message-cache-badge"
                              >
                                Phản hồi từ bộ nhớ đệm
                              </Badge>
                            ) : null}
                            <span className="text-xs text-text-muted tabular-nums">
                              <Clock
                                className="mr-1 inline h-3 w-3"
                                aria-hidden="true"
                              />
                              {formatDateTimeVi(msg.created_at)}
                            </span>
                          </div>
                        </div>

                        <div
                          data-testid="assistant-answer-text"
                          className="mt-3 whitespace-pre-line text-[14.5px] leading-7 text-on-surface"
                        >
                          {msg.content_text}
                        </div>

                        {/* Grounded Citations (full readable dates & formatted scope without clipping) */}
                        {msg.citations.length > 0 ? (
                          <div
                            data-testid="assistant-citations-list"
                            className="mt-4 space-y-2 border-t border-border/70 pt-3.5"
                          >
                            <p className="text-xs font-semibold text-text-secondary">
                              Dẫn chứng số liệu từ nguồn hệ thống ({msg.citations.length})
                            </p>
                            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                              {msg.citations.map((cite) => (
                                <Link
                                  key={`${msg.message_id}-${cite.cite_id}`}
                                  href={cite.deep_link_href}
                                  className="group flex items-start justify-between gap-2 rounded-xl border border-border bg-neutral/60 px-3 py-2.5 text-xs transition-colors hover:border-primary/40 hover:bg-primary-soft/50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                                >
                                  <div className="min-w-0 flex-1 space-y-0.5">
                                    <div className="flex items-start gap-1.5">
                                      <span className="shrink-0 rounded bg-primary-soft px-1.5 py-0.5 text-[11px] font-bold text-primary tabular-nums">
                                        [{cite.cite_id}]
                                      </span>
                                      <span className="font-medium leading-snug break-words text-text-secondary">
                                        {cite.label_vi}
                                      </span>
                                    </div>
                                    <p className="pt-0.5 text-sm font-bold text-on-surface tabular-nums">
                                      {cite.formatted_value}
                                    </p>
                                    {cite.period_label ? (
                                      <p className="text-[11px] font-medium text-text-secondary tabular-nums">
                                        {cite.period_label}
                                      </p>
                                    ) : null}
                                    {cite.scope_label_vi ? (
                                      <p className="text-[11px] leading-snug break-words text-text-muted">
                                        {formatScopeDisplayText(cite.scope_label_vi)}
                                      </p>
                                    ) : null}
                                  </div>
                                  <ExternalLink
                                    className="mt-0.5 h-3.5 w-3.5 shrink-0 text-text-muted group-hover:text-primary"
                                    aria-hidden="true"
                                  />
                                </Link>
                              ))}
                            </div>
                          </div>
                        ) : null}

                        {/* Grounded Knowledge Document Citations [T1], [T2] */}
                        {msg.document_citations &&
                        msg.document_citations.length > 0 ? (
                          <div
                            data-testid="assistant-doc-citations-list"
                            className="mt-3.5 space-y-2 border-t border-border/70 pt-3.5"
                          >
                            <p className="text-xs font-semibold text-text-secondary">
                              Trích dẫn tài liệu & quy chuẩn (
                              {msg.document_citations.length})
                            </p>
                            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                              {msg.document_citations.map((dc) => {
                                const trust = getKnowledgeTrustBadgeInfo(
                                  dc.trust_tier,
                                );
                                return (
                                  <Link
                                    key={`${msg.message_id}-${dc.doc_cite_id}-${dc.chunk_id}`}
                                    href={dc.deep_link_href}
                                    className="group flex items-start justify-between gap-2 rounded-xl border border-border bg-neutral/45 px-3 py-2.5 text-xs transition-colors hover:border-secondary/50 hover:bg-secondary-soft/35 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                                  >
                                    <div className="min-w-0 flex-1 space-y-1">
                                      <div className="flex flex-wrap items-center gap-1.5">
                                        <span className="rounded bg-secondary-soft px-1.5 py-0.5 text-[11px] font-bold text-secondary tabular-nums">
                                          [{dc.doc_cite_id}]
                                        </span>
                                        <Badge variant={trust.variant}>
                                          {trust.label}
                                        </Badge>
                                      </div>
                                      <p className="font-semibold leading-snug break-words text-on-surface">
                                        {dc.title_vi}
                                      </p>
                                      <p className="text-[11px] text-text-muted tabular-nums">
                                        Phiên bản {dc.version_label} · Trang{" "}
                                        {dc.page_number} · {dc.section_code}
                                      </p>
                                      <p className="line-clamp-2 text-[11px] text-text-secondary">
                                        {dc.excerpt_text}
                                      </p>
                                    </div>
                                    <ExternalLink
                                      className="mt-0.5 h-3.5 w-3.5 shrink-0 text-text-muted group-hover:text-secondary"
                                      aria-hidden="true"
                                    />
                                  </Link>
                                );
                              })}
                            </div>
                          </div>
                        ) : null}

                        {/* Controlled Chart & Report Drafts */}
                        {msg.chart_draft ? (
                          <AssistantChartDraftCard draft={msg.chart_draft} />
                        ) : null}
                        {msg.report_draft ? (
                          <AssistantReportDraftCard draft={msg.report_draft} />
                        ) : null}

                        {/* Sources / Filters / Time / Verification Inspector */}
                        <details
                          data-testid="assistant-sources-inspector"
                          className="mt-4 rounded-xl border border-border bg-neutral/40 px-3.5 py-2.5 text-xs"
                        >
                          <summary className="cursor-pointer font-medium text-text-secondary select-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary">
                            Xem nguồn tra cứu, bộ lọc thời gian & kết quả hậu kiểm số học (
                            {msg.tool_calls.length} bước)
                          </summary>
                          <div className="mt-3 space-y-2.5 border-t border-border/70 pt-2.5 text-text-secondary">
                            {msg.numeric_verification ? (
                              <p className="rounded-lg bg-surface px-3 py-2 text-xs">
                                <strong>Đối chiếu số học:</strong>{" "}
                                {msg.numeric_verification.summary_vi}
                              </p>
                            ) : null}

                            <div className="flex flex-wrap gap-2 text-[11px] tabular-nums">
                              <span className="rounded-md border border-border bg-surface px-2 py-1">
                                Kỳ:{" "}
                                {msg.scope_snapshot.start_date
                                  ? formatDateVi(msg.scope_snapshot.start_date)
                                  : "Đầu kỳ"}{" "}
                                –{" "}
                                {msg.scope_snapshot.end_date
                                  ? formatDateVi(msg.scope_snapshot.end_date)
                                  : "Cuối kỳ"}
                              </span>
                              <span className="rounded-md border border-border bg-surface px-2 py-1">
                                Danh mục:{" "}
                                {msg.scope_snapshot.category ?? "Tất cả"}
                              </span>
                              <span className="rounded-md border border-border bg-surface px-2 py-1">
                                Mức gộp:{" "}
                                {GRAIN_LABELS_VI[msg.scope_snapshot.grain ?? "day"]}
                              </span>
                              <span className="rounded-md border border-border bg-surface px-2 py-1">
                                So sánh:{" "}
                                {
                                  COMPARE_MODE_LABELS_VI[
                                    msg.scope_snapshot.compare_mode ?? "none"
                                  ]
                                }
                              </span>
                            </div>

                            {msg.tool_calls.length > 0 ? (
                              <div className="space-y-1.5">
                                {msg.tool_calls.map((tc) => {
                                  const tb = getToolStatusBadgeInfo(tc.status);
                                  return (
                                    <div
                                      key={`${msg.message_id}-tc-${tc.call_index}`}
                                      className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-surface px-3 py-2"
                                    >
                                      <div className="min-w-0">
                                        <p className="font-medium text-on-surface">
                                          Bước {tc.call_index}: {tc.tool_label_vi}
                                        </p>
                                        <p className="text-[11px] text-text-muted">
                                          {formatScopeDisplayText(
                                            tc.arguments_summary_vi,
                                          )}
                                          {tc.snapshot_id
                                            ? ` · Phiên ${tc.snapshot_id}`
                                            : ""}
                                          {tc.note_vi ? ` · ${tc.note_vi}` : ""}
                                        </p>
                                      </div>
                                      <Badge variant={tb.variant}>
                                        {tb.label}
                                      </Badge>
                                    </div>
                                  );
                                })}
                              </div>
                            ) : null}

                            <AssistantTurnTelemetryPills
                              telemetry={turnTelemetryByMsgId[msg.message_id]}
                            />

                            {msg.disclaimer_text ? (
                              <p className="text-[11px] text-text-muted">
                                {msg.disclaimer_text}
                              </p>
                            ) : null}
                          </div>
                        </details>

                        <AssistantMessageFeedbackBar
                          messageId={msg.message_id}
                          existingFeedback={msg.feedback}
                          onFeedbackSaved={handleMessageFeedbackSaved}
                        />

                        {/* Follow-up Suggestions */}
                        {msg.follow_up_suggestions.length > 0 ? (
                          <div className="mt-3.5 flex flex-wrap gap-2">
                            {msg.follow_up_suggestions.map((sug) => (
                              <button
                                key={`${msg.message_id}-${sug}`}
                                type="button"
                                onClick={() => {
                                  setQuestion(sug);
                                  setFormWarning("");
                                  questionInputRef.current?.focus();
                                }}
                                className="cursor-pointer rounded-full border border-border bg-neutral px-3 py-1 text-left text-xs font-medium text-text-secondary transition-colors hover:border-primary/40 hover:bg-primary-soft hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                              >
                                {sug}
                              </button>
                            ))}
                          </div>
                        ) : null}
                      </article>
                    );
                  })
                )}

                {isGenerating ? (
                  <div
                    role="status"
                    aria-live="polite"
                    className="rounded-2xl border border-border bg-neutral/50 p-4"
                  >
                    <div className="flex items-center gap-2.5 text-sm font-medium text-primary">
                      <RefreshCw
                        className="h-4 w-4 animate-spin motion-reduce:animate-none"
                        aria-hidden="true"
                      />
                      <span>
                        Đang tra cứu dữ liệu trong phạm vi quyền và đối chiếu số học...
                      </span>
                    </div>
                    <div className="mt-3 space-y-2">
                      <Skeleton className="h-4 w-full rounded" />
                      <Skeleton className="h-4 w-4/5 rounded" />
                    </div>
                  </div>
                ) : null}

                {!isGenerating && turnError ? (
                  turnError.presentation.kind === "empty" ? (
                    <div
                      role="status"
                      className="flex flex-col items-center justify-center rounded-2xl border border-border bg-neutral/40 px-6 py-8 text-center"
                    >
                      <Layers
                        className="h-8 w-8 text-text-muted"
                        aria-hidden="true"
                      />
                      <p className="mt-2 text-sm font-semibold text-on-surface">
                        {turnError.presentation.title}
                      </p>
                      <p className="mt-1 text-xs text-text-secondary">
                        {turnError.presentation.guidance}
                      </p>
                    </div>
                  ) : (
                    <div
                      role="alert"
                      className="rounded-2xl border border-danger-border bg-danger-bg/60 p-4 text-sm text-danger-text"
                    >
                      <div className="flex flex-wrap items-start justify-between gap-3">
                        <div className="space-y-1">
                          <p className="font-semibold">
                            {turnError.presentation.title}
                          </p>
                          <p className="text-xs">
                            {turnError.presentation.guidance}
                          </p>
                        </div>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() => void submitTurn()}
                        >
                          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Thử lại</span>
                        </Button>
                      </div>
                    </div>
                  )
                ) : null}
              </div>

              {/* Pinned Question Composer at Bottom of Unified Frame */}
              <div className="shrink-0 border-t border-border bg-neutral/35 px-4 py-3 sm:px-5">
                <form noValidate onSubmit={handleFormSubmit} className="space-y-2.5">
                  {formWarning ? (
                    <p
                      className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs font-medium text-danger-text"
                      role="alert"
                    >
                      {formWarning}
                    </p>
                  ) : null}

                  {!submitGuard.canSubmit ? (
                    <p
                      className="rounded-lg border border-warning-border bg-warning-bg px-3 py-2 text-xs text-warning-text"
                      role="status"
                    >
                      {submitGuard.reason}
                    </p>
                  ) : null}

                  <div>
                    <label htmlFor="assistant-question" className="sr-only">
                      Câu hỏi phân tích
                    </label>
                    <textarea
                      ref={questionInputRef}
                      id="assistant-question"
                      rows={2}
                      value={question}
                      onChange={(e) => {
                        setQuestion(e.target.value);
                        if (formWarning) {
                          setFormWarning("");
                        }
                      }}
                      onKeyDown={(e) => {
                        if (e.key === "Enter" && !e.shiftKey) {
                          e.preventDefault();
                          void submitTurn();
                        }
                      }}
                      placeholder="Nhập câu hỏi về doanh thu, chi nhánh, sản phẩm hoặc dự báo... (Nhấn Enter để gửi)"
                      className="block min-h-[60px] max-h-28 w-full resize-y rounded-xl border border-border-strong bg-surface px-3.5 py-2.5 text-sm leading-relaxed text-on-surface placeholder:text-text-muted/75 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2">
                    {/* Controlled Draft Toggles + Length Counter */}
                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        aria-pressed={wantChartDraft}
                        onClick={() => setWantChartDraft((prev) => !prev)}
                        data-testid="assistant-toggle-chart-draft"
                        className={cn(
                          "inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                          wantChartDraft
                            ? "border-primary bg-primary-soft text-primary"
                            : "border-border bg-surface text-text-secondary hover:bg-surface-subtle",
                        )}
                      >
                        <BarChart3 className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Kèm bản nháp biểu đồ</span>
                      </button>

                      <button
                        type="button"
                        aria-pressed={wantReportDraft}
                        onClick={() => setWantReportDraft((prev) => !prev)}
                        data-testid="assistant-toggle-report-draft"
                        className={cn(
                          "inline-flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                          wantReportDraft
                            ? "border-secondary bg-secondary-soft text-secondary"
                            : "border-border bg-surface text-text-secondary hover:bg-surface-subtle",
                        )}
                      >
                        <FileSpreadsheet className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Kèm bản nháp báo cáo</span>
                      </button>

                      <span
                        className={cn(
                          "ml-1 text-xs tabular-nums",
                          normalizedLen > 500
                            ? "font-medium text-danger-text"
                            : "text-text-muted",
                        )}
                        aria-label={`Độ dài câu hỏi ${normalizedLen} trên 500 ký tự`}
                      >
                        {normalizedLen}/500
                      </span>
                    </div>

                    <div className="flex w-full items-center justify-end gap-2 sm:w-auto">
                      {question.length > 0 ? (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={isGenerating}
                          onClick={() => {
                            setQuestion("");
                            setFormWarning("");
                            questionInputRef.current?.focus();
                          }}
                          className="h-9 px-3 text-xs"
                        >
                          <Eraser className="h-3.5 w-3.5" aria-hidden="true" />
                          <span>Xoá</span>
                        </Button>
                      ) : null}

                      <Button
                        type="submit"
                        variant="primary"
                        size="md"
                        disabled={!submitGuard.canSubmit || isGenerating}
                        data-testid="assistant-submit-btn"
                        className="h-9 flex-1 px-4 text-xs font-semibold sm:flex-none sm:text-sm"
                      >
                        {isGenerating ? (
                          <RefreshCw
                            className="h-4 w-4 animate-spin motion-reduce:animate-none"
                            aria-hidden="true"
                          />
                        ) : (
                          <Send className="h-4 w-4" aria-hidden="true" />
                        )}
                        <span>
                          {isGenerating ? "Đang xử lý..." : "Gửi câu hỏi"}
                        </span>
                      </Button>
                    </div>
                  </div>
                </form>
              </div>
            </section>
          </div>
        </div>
      )}

      {/* Allowlisted Read Tools Modal */}
      {toolsModalOpen && toolCatalog ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-navy-900/50 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="assistant-tools-modal-title"
          data-testid="assistant-tools-modal"
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              setToolsModalOpen(false);
              toolsTriggerRef.current?.focus();
            }
          }}
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) {
              setToolsModalOpen(false);
              toolsTriggerRef.current?.focus();
            }
          }}
        >
          <div className="flex max-h-[85vh] w-full max-w-2xl flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-2xl">
            <div className="flex items-center justify-between gap-3 border-b border-border px-5 py-4">
              <div className="flex items-center gap-2">
                <ShieldCheck
                  className="h-4 w-4 text-secondary"
                  aria-hidden="true"
                />
                <h2
                  id="assistant-tools-modal-title"
                  className="text-base font-semibold text-on-surface"
                >
                  Danh mục công cụ đọc được cấp quyền
                </h2>
              </div>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => {
                  setToolsModalOpen(false);
                  toolsTriggerRef.current?.focus();
                }}
                aria-label="Đóng danh mục công cụ"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>
            <div className="space-y-3 overflow-y-auto p-5 text-xs">
              <p className="rounded-xl border border-border bg-neutral px-3.5 py-2.5 text-text-secondary">
                Trợ lý chỉ được đọc số liệu tổng hợp qua tối đa{" "}
                <strong>{toolCatalog.max_tool_calls_per_turn} công cụ mỗi lượt</strong>, kiểm tra quyền vai trò và chi nhánh ở từng bước, hoàn toàn không thực thi truy vấn tự do hay đọc thông tin cá nhân.
              </p>
              {toolCatalog.tools.map((tool) => (
                <div
                  key={tool.tool_id}
                  className="rounded-xl border border-border p-3.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-sm font-semibold text-on-surface">
                      {tool.display_name_vi}
                    </p>
                    <Badge
                      variant={
                        tool.is_permitted_for_current_user
                          ? "success"
                          : "neutral"
                      }
                    >
                      {tool.is_permitted_for_current_user
                        ? "Được phép sử dụng"
                        : "Ngoài phạm vi quyền hiện tại"}
                    </Badge>
                  </div>
                  <p className="mt-1 text-text-secondary">
                    {tool.description_vi}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </div>
      ) : null}

      {/* Retention Policy Modal (Admin/Manager ALL_LOCATIONS) */}
      {retentionModalOpen && retentionPolicy?.can_manage ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-navy-900/50 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="assistant-retention-modal-title"
          data-testid="assistant-retention-modal"
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              setRetentionModalOpen(false);
              retentionTriggerRef.current?.focus();
            }
          }}
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) {
              setRetentionModalOpen(false);
              retentionTriggerRef.current?.focus();
            }
          }}
        >
          <div className="w-full max-w-md rounded-2xl border border-border bg-surface p-5 shadow-2xl">
            <div className="flex items-center justify-between gap-2 border-b border-border pb-3">
              <h2
                id="assistant-retention-modal-title"
                className="text-base font-semibold text-on-surface"
              >
                Chính sách thời hạn lưu trữ hội thoại
              </h2>
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => {
                  setRetentionModalOpen(false);
                  retentionTriggerRef.current?.focus();
                }}
                aria-label="Đóng cài đặt lưu trữ"
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>

            <form
              onSubmit={(e) => void handleSaveRetentionPolicy(e)}
              className="mt-4 space-y-4 text-xs"
            >
              <div>
                <label
                  htmlFor="retention-days-input"
                  className="block font-medium text-text-secondary"
                >
                  Số ngày lưu trữ hội thoại (1–365 ngày)
                </label>
                <input
                  id="retention-days-input"
                  type="number"
                  min={1}
                  max={365}
                  value={retentionDaysDraft}
                  onChange={(e) =>
                    setRetentionDaysDraft(
                      Math.max(1, Math.min(365, Number(e.target.value) || 1)),
                    )
                  }
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface tabular-nums"
                />
              </div>

              <div>
                <label
                  htmlFor="max-msgs-input"
                  className="block font-medium text-text-secondary"
                >
                  Giới hạn số tin nhắn mỗi cuộc trò chuyện (10–200)
                </label>
                <input
                  id="max-msgs-input"
                  type="number"
                  min={10}
                  max={200}
                  value={maxMsgsDraft}
                  onChange={(e) =>
                    setMaxMsgsDraft(
                      Math.max(10, Math.min(200, Number(e.target.value) || 10)),
                    )
                  }
                  className="mt-1 h-9 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface tabular-nums"
                />
              </div>

              <label className="flex items-center gap-2 text-xs text-on-surface">
                <input
                  type="checkbox"
                  checked={autoPurgeDraft}
                  onChange={(e) => setAutoPurgeDraft(e.target.checked)}
                  className="h-4 w-4 rounded border-border-strong text-primary"
                />
                <span>Tự động xóa cuộc trò chuyện đã quá hạn lưu trữ</span>
              </label>

              {retentionNotice ? (
                <p className="rounded-lg border border-border bg-neutral px-3 py-2 font-medium text-on-surface">
                  {retentionNotice}
                </p>
              ) : null}

              <div className="flex justify-end gap-2 pt-1">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setRetentionModalOpen(false)}
                >
                  Đóng
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  size="sm"
                  disabled={retentionSaving}
                >
                  {retentionSaving ? "Đang lưu..." : "Lưu chính sách"}
                </Button>
              </div>
            </form>
          </div>
        </div>
      ) : null}
    </div>
  );
}
