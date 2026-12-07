"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter, useSearchParams } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  Bell,
  Bot,
  Boxes,
  CalendarRange,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  ClipboardCheck,
  FilePlus2,
  Info,
  Lightbulb,
  PackageX,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  ShieldAlert,
  SlidersHorizontal,
  TrendingUp,
} from "lucide-react";
import {
  ALERT_FILTER_OPTIONS,
  buildDecisionUrl,
  classifyDecisionGovernanceError,
  classifyRecommendationsError,
  DECISION_AI_SUGGESTED_QUESTIONS,
  type DecisionTabId,
  formatAverageDailyUnits,
  formatDaysOfCover,
  formatRulePercent,
  getDecisionClassificationBadge,
  getForecastSummaryStatusMeta,
  getInventoryStatusBanner,
  getOverviewStatusMeta,
  getProductAlertBadgeMeta,
  getReasonCodeLabel,
  getRuleStatusMeta,
  parseDecisionTabParam,
} from "@/components/decisions/decision-helpers";
import { AlertsView } from "@/components/alerts/alerts-view";
import { AnomaliesView } from "@/components/anomalies/anomalies-view";
import { DecisionOutcomesTab } from "@/components/decisions/decision-outcomes-tab";
import { DecisionProposalsTab } from "@/components/decisions/decision-proposals-tab";
import { buildScenariosHref } from "@/components/scenarios/scenario-helpers";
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
  fetchDecisionProposalDetail,
  fetchDecisionsWorkspace,
  fetchRecommendationsOverview,
  postAiInsight,
  postDecisionAlertReview,
} from "@/lib/api/client";
import type {
  CreateDecisionProposalPayload,
  DecisionProposalDetailResponse,
  DecisionWorkspaceResponse,
} from "@/types/decisions-governance";
import {
  formatCurrency,
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import {
  formatUserFacingError,
  sanitizeBusinessNote,
} from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { AiInsightResponse } from "@/types/ai";
import type {
  AlertFilter,
  ForecastContextSummary,
  PeriodSummary,
  ProductDecisionAlertItem,
  RecommendationsOverviewResponse,
  RuleEvaluationItem,
  RuleEvidence,
  WindowDays,
} from "@/types/recommendations";

const WINDOW_OPTIONS: readonly WindowDays[] = [7, 14, 30];

interface DecisionsViewProps {
  currentUserId?: number | null;
  canAcknowledge: boolean;
  canProposeDecisions?: boolean;
  canApproveDecisions?: boolean;
  canManageAlerts?: boolean;
  canViewAlerts?: boolean;
  canCreateTasks?: boolean;
  canManageAlertRules?: boolean;
  canViewAnomalies?: boolean;
  canSubmitAnomalyFeedback?: boolean;
  canManageAnomalies?: boolean;
  canViewOrg?: boolean;
  isScopedUser?: boolean;
  canUseAi: boolean;
  canViewScenarios?: boolean;
}

interface ActiveFilterValues {
  windowDays: WindowDays;
  asOfDate: string;
  category: string;
  q: string;
  alertFilter: AlertFilter;
}

const DEFAULT_FILTERS: ActiveFilterValues = {
  windowDays: 7,
  asOfDate: "",
  category: "",
  q: "",
  alertFilter: "ALL",
};

function isCompleteIsoDate(value: string): boolean {
  return /^\d{4}-\d{2}-\d{2}$/.test(value);
}

function SummaryKpiCard({
  label,
  value,
  hint,
  icon,
  tone = "neutral",
}: {
  label: string;
  value: string;
  hint: string;
  icon: React.ReactNode;
  tone?: "neutral" | "warning" | "danger" | "teal";
}) {
  const toneClass =
    tone === "danger"
      ? "border-danger-border bg-danger-bg/40"
      : tone === "warning"
        ? "border-warning-border bg-warning-bg/40"
        : tone === "teal"
          ? "border-[#99F6E4] bg-secondary-soft/40"
          : "border-border bg-surface";

  return (
    <Card className={toneClass}>
      <CardContent className="p-3.5 sm:p-4">
        <div className="flex items-start justify-between gap-2">
          <div className="min-w-0">
            <p className="text-xs font-medium text-text-secondary">{label}</p>
            <p className="mt-1 text-xl font-bold whitespace-nowrap text-on-surface tabular-nums xl:text-2xl">
              {value}
            </p>
            <p className="mt-1 text-xs text-text-muted">{hint}</p>
          </div>
          <div className="shrink-0 rounded-lg border border-border bg-surface p-2 text-text-secondary">
            {icon}
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function ForecastOverviewCard({
  forecast,
}: {
  forecast: ForecastContextSummary;
}) {
  const meta = getForecastSummaryStatusMeta(forecast);
  const rangeText =
    forecast.forecast_start_date && forecast.forecast_end_date
      ? `${formatDateVi(forecast.forecast_start_date)} – ${formatDateVi(forecast.forecast_end_date)}`
      : null;

  return (
    <Card data-testid="forecast-context-card">
      <CardHeader className="pb-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <TrendingUp className="h-4 w-4 text-primary" aria-hidden="true" />
            <CardTitle className="text-base">Dự báo tổng doanh thu</CardTitle>
          </div>
          <Badge variant={meta.badgeVariant}>{meta.label}</Badge>
        </div>
        <CardDescription>
          Số liệu tham khảo tách biệt với tồn kho hiện tại và chỉ hiển thị khi khớp nguồn dữ liệu bán hàng.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-2.5 text-sm">
        {forecast.status === "READY" &&
        forecast.total_forecast_revenue !== null &&
        forecast.currency ? (
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
            <div className="rounded-lg border border-border bg-neutral px-3 py-2.5">
              <p className="text-xs text-text-secondary">Khoảng thời gian dự báo</p>
              <p className="mt-1 text-sm font-semibold text-on-surface tabular-nums">
                {forecast.forecast_horizon ?? 7} ngày ({rangeText})
              </p>
            </div>
            <div className="rounded-lg border border-border bg-neutral px-3 py-2.5">
              <p className="text-xs text-text-secondary">Tổng doanh thu dự kiến</p>
              <p className="mt-1 text-sm font-semibold text-on-surface tabular-nums">
                {formatCurrency(forecast.total_forecast_revenue, forecast.currency)}
              </p>
            </div>
            <div className="rounded-lg border border-border bg-neutral px-3 py-2.5">
              <p className="text-xs text-text-secondary">Mốc dữ liệu chốt</p>
              <p className="mt-1 text-sm font-semibold text-on-surface tabular-nums">
                {forecast.cutoff_date
                  ? formatDateVi(forecast.cutoff_date)
                  : "Theo kỳ mới nhất"}
              </p>
            </div>
          </div>
        ) : (
          <div className="rounded-lg border border-border bg-neutral px-3.5 py-2.5 text-xs leading-relaxed text-text-secondary">
            {sanitizeBusinessNote(forecast.message)}
          </div>
        )}
      </CardContent>
    </Card>
  );
}

function PeriodSummaryCard({
  heading,
  subtitle,
  period,
  currency,
  isPrimary,
}: {
  heading: string;
  subtitle: string;
  period: PeriodSummary;
  currency: string;
  isPrimary: boolean;
}) {
  const rangeText =
    period.start_date && period.end_date
      ? `${formatDateVi(period.start_date)} – ${formatDateVi(period.end_date)}`
      : "Chưa có khoảng ngày";

  return (
    <Card
      className={cn(
        isPrimary && "border-[#C7D7FE] ring-1 ring-primary/10",
      )}
    >
      <CardHeader className="pb-2">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <CardTitle>{heading}</CardTitle>
            <CardDescription>{subtitle}</CardDescription>
          </div>
          <Badge variant={isPrimary ? "default" : "neutral"}>
            <CalendarRange className="h-3.5 w-3.5" aria-hidden="true" />
            <span className="tabular-nums">{rangeText}</span>
          </Badge>
        </div>
      </CardHeader>
      <CardContent className="space-y-3">
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-lg border border-border bg-neutral px-3 py-2.5">
            <p className="text-xs text-text-secondary">Doanh thu</p>
            <p className="mt-1 text-base font-semibold text-on-surface tabular-nums">
              {formatCurrency(period.total_revenue, currency)}
            </p>
          </div>
          <div className="rounded-lg border border-border bg-neutral px-3 py-2.5">
            <p className="text-xs text-text-secondary">Đơn hàng</p>
            <p className="mt-1 text-base font-semibold text-on-surface tabular-nums">
              {formatNumberVi(period.total_orders)}
            </p>
          </div>
          <div className="rounded-lg border border-border bg-neutral px-3 py-2.5">
            <p className="text-xs text-text-secondary">Số lượng đã bán</p>
            <p className="mt-1 text-base font-semibold text-on-surface tabular-nums">
              {formatNumberVi(period.total_units_sold)}
            </p>
          </div>
          <div className="rounded-lg border border-border bg-neutral px-3 py-2.5">
            <p className="text-xs text-text-secondary">Ngày có giao dịch</p>
            <p className="mt-1 text-base font-semibold text-on-surface tabular-nums">
              {period.observed_days}/{period.expected_days} ngày
            </p>
          </div>
        </div>
      </CardContent>
    </Card>
  );
}

function RuleEvidenceBlock({ evidence }: { evidence: RuleEvidence }) {
  if (evidence.evidence_type === "REVENUE_COMPARISON") {
    return (
      <div className="grid grid-cols-1 gap-2.5 rounded-lg border border-border bg-neutral p-3 text-xs sm:grid-cols-3">
        <div>
          <span className="text-text-secondary">Doanh thu kỳ hiện tại</span>
          <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
            {formatCurrency(evidence.current_revenue, evidence.currency)}
          </p>
        </div>
        <div>
          <span className="text-text-secondary">Doanh thu kỳ liền trước</span>
          <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
            {formatCurrency(evidence.previous_revenue, evidence.currency)}
          </p>
        </div>
        <div>
          <span className="text-text-secondary">Chênh lệch tuyệt đối</span>
          <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
            {evidence.absolute_change > 0 ? "+" : ""}
            {formatCurrency(evidence.absolute_change, evidence.currency)} (
            {formatRulePercent(evidence.change_percent, { signed: true })})
          </p>
        </div>
      </div>
    );
  }

  const entityLabel =
    evidence.evidence_type === "PRODUCT_CONCENTRATION"
      ? "Sản phẩm dẫn đầu"
      : "Danh mục dẫn đầu";

  return (
    <div className="grid grid-cols-1 gap-2.5 rounded-lg border border-border bg-neutral p-3 text-xs sm:grid-cols-3">
      <div>
        <span className="text-text-secondary">{entityLabel}</span>
        <p className="mt-0.5 font-semibold text-on-surface">
          {evidence.entity_name}
          {evidence.entity_id ? ` (${evidence.entity_id})` : ""}
        </p>
      </div>
      <div>
        <span className="text-text-secondary">Doanh thu đóng góp</span>
        <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
          {formatCurrency(evidence.entity_revenue, evidence.currency)} /{" "}
          {formatCurrency(evidence.total_revenue, evidence.currency)}
        </p>
      </div>
      <div>
        <span className="text-text-secondary">Tỷ trọng &amp; sản lượng</span>
        <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
          {formatRulePercent(evidence.share_percent)} ·{" "}
          {formatNumberVi(evidence.entity_units_sold)} sản phẩm
        </p>
      </div>
    </div>
  );
}

function RuleCard({
  rule,
  highlightTriggered,
  canProposeDecisions = false,
  onCreateProposal,
}: {
  rule: RuleEvaluationItem;
  highlightTriggered: boolean;
  canProposeDecisions?: boolean;
  onCreateProposal?: (rule: RuleEvaluationItem) => void;
}) {
  const statusMeta = getRuleStatusMeta(rule.status);
  const reasonLabel = getReasonCodeLabel(rule.reason_code);
  const signedMetric = rule.rule_id === "R1";

  return (
    <Card
      data-testid={`rule-card-${rule.rule_id}`}
      className={cn(
        highlightTriggered &&
          rule.status === "TRIGGERED" &&
          "border-warning-border bg-warning-bg/40",
      )}
    >
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={statusMeta.badgeVariant}>{statusMeta.label}</Badge>
              <span className="text-xs text-text-muted">
                Ngưỡng {rule.threshold_label}
              </span>
            </div>
            <CardTitle className="text-base">{rule.title}</CardTitle>
          </div>
          <div className="text-right">
            <span className="text-xs text-text-muted">Mức ghi nhận</span>
            <p className="text-base font-semibold text-on-surface tabular-nums">
              {formatRulePercent(rule.observed_value, { signed: signedMetric })}
            </p>
          </div>
        </div>
      </CardHeader>

      <CardContent className="space-y-3">
        <p className="text-sm leading-relaxed text-text-secondary">
          {sanitizeBusinessNote(rule.summary)}
        </p>

        {reasonLabel ? (
          <p className="flex items-center gap-1.5 text-xs text-text-secondary">
            <Info className="h-3.5 w-3.5 shrink-0 text-text-muted" aria-hidden="true" />
            <span>Căn cứ: {reasonLabel}</span>
          </p>
        ) : null}

        {rule.evidence ? <RuleEvidenceBlock evidence={rule.evidence} /> : null}

        {rule.suggested_actions.length > 0 ? (
          <div className="rounded-lg border border-warning-border bg-surface p-3">
            <h3 className="text-xs font-semibold uppercase tracking-wide text-warning-text">
              Gợi ý kiểm tra tiếp theo
            </h3>
            <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs leading-relaxed text-text-secondary">
              {rule.suggested_actions.map((action) => (
                <li key={action}>{sanitizeBusinessNote(action)}</li>
              ))}
            </ul>
          </div>
        ) : null}

        {rule.limitations.length > 0 ? (
          <div className="border-t border-border pt-2.5">
            <p className="text-xs font-medium text-text-secondary">Giới hạn thông tin:</p>
            <ul className="mt-1 list-disc space-y-0.5 pl-4 text-xs text-text-muted">
              {rule.limitations.map((item) => (
                <li key={item}>{sanitizeBusinessNote(item)}</li>
              ))}
            </ul>
          </div>
        ) : null}

        {canProposeDecisions && onCreateProposal ? (
          <div className="flex justify-end border-t border-border pt-2.5">
            <Button
              type="button"
              size="sm"
              variant="outline"
              data-testid={`rule-propose-btn-${rule.rule_id}`}
              onClick={() => onCreateProposal(rule)}
            >
              <FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Lập đề xuất duyệt</span>
            </Button>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}

function ProductAlertDetailsPanel({
  item,
  canAcknowledge,
  onOpenReview,
}: {
  item: ProductDecisionAlertItem;
  canAcknowledge: boolean;
  onOpenReview: (item: ProductDecisionAlertItem) => void;
}) {
  return (
    <div className="space-y-2.5 rounded-lg border border-border bg-neutral p-3 text-xs">
      <p className="leading-relaxed text-on-surface">
        <span className="font-semibold">Căn cứ số liệu: </span>
        {sanitizeBusinessNote(item.summary)}
      </p>
      <div className="flex flex-wrap gap-x-4 gap-y-1 text-text-secondary tabular-nums">
        <span>
          Doanh thu kỳ: <strong className="text-on-surface">{formatCurrency(item.revenue_in_window, item.currency)}</strong>
        </span>
        <span>
          Ngày ghi nhận bán: <strong className="text-on-surface">{item.observed_days}/{item.expected_days} ngày</strong>
        </span>
        {item.threshold_gap !== null && item.threshold_gap > 0 ? (
          <span>
            Chênh lệch dưới ngưỡng tối thiểu:{" "}
            <strong className="text-danger-text">{formatNumberVi(item.threshold_gap)}</strong>
          </span>
        ) : null}
        <span>
          Đề xuất số lượng nhập:{" "}
          <strong className="text-on-surface">{item.suggested_order_note}</strong>
        </span>
      </div>
      {item.limitations.length > 0 ? (
        <div>
          <p className="font-medium text-text-secondary">Giới hạn của cảnh báo này:</p>
          <ul className="mt-1 list-disc space-y-0.5 pl-4 text-text-muted">
            {item.limitations.map((lim) => (
              <li key={lim}>{sanitizeBusinessNote(lim)}</li>
            ))}
          </ul>
        </div>
      ) : null}
      {item.review ? (
        <div className="rounded-md border border-success-border bg-success-bg/60 px-2.5 py-2 text-success-text">
          <p className="font-medium">
            Đã xem bởi {item.review.reviewed_by_display_name} lúc{" "}
            {formatDateTimeVi(item.review.reviewed_at)}
          </p>
          {item.review.note ? (
            <p className="mt-0.5">Ghi chú nội bộ: {item.review.note}</p>
          ) : null}
        </div>
      ) : null}
      {canAcknowledge ? (
        <div className="pt-1">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={() => onOpenReview(item)}
          >
            {item.review ? "Cập nhật ghi chú đã xem" : "Đánh dấu đã xem"}
          </Button>
        </div>
      ) : null}
    </div>
  );
}

export function DecisionsView({
  currentUserId = null,
  canAcknowledge,
  canProposeDecisions = false,
  canApproveDecisions = false,
  canManageAlerts = false,
  canViewAlerts = false,
  canCreateTasks = false,
  canManageAlertRules = false,
  canViewAnomalies = false,
  canSubmitAnomalyFeedback = false,
  canManageAnomalies = false,
  canViewOrg = false,
  isScopedUser = false,
  canUseAi,
  canViewScenarios = false,
}: DecisionsViewProps) {
  const router = useRouter();
  const pathname = usePathname();
  const searchParams = useSearchParams();
  const requestedTab: DecisionTabId = parseDecisionTabParam(
    searchParams.get("tab"),
  );
  const activeTab: DecisionTabId =
    requestedTab === "anomalies" && !canViewAnomalies
      ? "alerts"
      : requestedTab === "inbox" && !canViewAlerts
        ? "alerts"
        : requestedTab;
  const urlProposalId = searchParams.get("proposal_id")?.trim() || null;

  const [selectedProposalId, setSelectedProposalId] = useState<string | null>(
    urlProposalId,
  );
  const [workspace, setWorkspace] = useState<DecisionWorkspaceResponse | null>(
    null,
  );
  const [workspaceStatus, setWorkspaceStatus] = useState<
    "loading" | "ready" | "error"
  >("loading");
  const [workspaceError, setWorkspaceError] = useState("");
  const [proposalDetail, setProposalDetail] =
    useState<DecisionProposalDetailResponse | null>(null);
  const [proposalDetailLoading, setProposalDetailLoading] = useState(false);
  const [proposalDetailError, setProposalDetailError] = useState("");
  const [prefillProposal, setPrefillProposal] =
    useState<CreateDecisionProposalPayload | null>(null);

  const [filters, setFilters] = useState<ActiveFilterValues>(DEFAULT_FILTERS);
  const [searchDraft, setSearchDraft] = useState("");
  const [data, setData] = useState<RecommendationsOverviewResponse | null>(null);
  const [loadStatus, setLoadStatus] = useState<"loading" | "success" | "error">(
    "loading",
  );
  const [errorState, setErrorState] = useState<ReturnType<
    typeof classifyRecommendationsError
  > | null>(null);

  const [expandedKeys, setExpandedKeys] = useState<Record<string, boolean>>({});
  const [showAllProducts, setShowAllProducts] = useState(false);

  const [reviewTarget, setReviewTarget] = useState<ProductDecisionAlertItem | null>(
    null,
  );
  const [reviewNote, setReviewNote] = useState("");
  const [reviewSubmitting, setReviewSubmitting] = useState(false);
  const [reviewError, setReviewError] = useState("");
  const [reviewFeedback, setReviewFeedback] = useState("");

  const [aiQuestion, setAiQuestion] = useState("");
  const [aiLoading, setAiLoading] = useState(false);
  const [aiResult, setAiResult] = useState<AiInsightResponse | null>(null);
  const [aiError, setAiError] = useState("");

  const abortControllerRef = useRef<AbortController | null>(null);
  const requestSeqRef = useRef(0);
  const aiAbortRef = useRef<AbortController | null>(null);
  const wsAbortRef = useRef<AbortController | null>(null);
  const detailAbortRef = useRef<AbortController | null>(null);

  const updateUrlState = useCallback(
    (nextTab: DecisionTabId, nextProposalId: string | null) => {
      const targetUrl = buildDecisionUrl({
        tab: nextTab,
        proposalId:
          nextTab === "proposals" || nextTab === "outcomes"
            ? nextProposalId
            : null,
      });
      router.replace(targetUrl, { scroll: false });
    },
    [router],
  );

  const loadWorkspace = useCallback(async () => {
    wsAbortRef.current?.abort();
    const controller = new AbortController();
    wsAbortRef.current = controller;
    setWorkspaceError("");
    try {
      const ws = await fetchDecisionsWorkspace(controller.signal);
      if (controller.signal.aborted) {
        return;
      }
      setWorkspace(ws);
      setWorkspaceStatus("ready");
      setSelectedProposalId((prev) => {
        if (prev && ws.proposals.some((p) => p.proposal_id === prev)) {
          return prev;
        }
        return ws.proposals[0]?.proposal_id ?? null;
      });
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setWorkspaceError(classifyDecisionGovernanceError(error));
      setWorkspaceStatus("error");
    }
  }, []);

  const loadProposalDetailAsync = useCallback(async (proposalId: string | null) => {
    detailAbortRef.current?.abort();
    if (!proposalId) {
      setProposalDetail(null);
      setProposalDetailError("");
      setProposalDetailLoading(false);
      return;
    }
    const controller = new AbortController();
    detailAbortRef.current = controller;
    setProposalDetailLoading(true);
    setProposalDetailError("");
    try {
      const detailRes = await fetchDecisionProposalDetail(
        proposalId,
        controller.signal,
      );
      if (controller.signal.aborted) {
        return;
      }
      setProposalDetail(detailRes);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setProposalDetail(null);
      setProposalDetailError(classifyDecisionGovernanceError(error));
    } finally {
      if (!controller.signal.aborted) {
        setProposalDetailLoading(false);
      }
    }
  }, []);

  const effectiveSelectedProposalId = urlProposalId ?? selectedProposalId;

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadWorkspace();
    }, 0);
    return () => {
      window.clearTimeout(timer);
      wsAbortRef.current?.abort();
      detailAbortRef.current?.abort();
    };
  }, [loadWorkspace]);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadProposalDetailAsync(effectiveSelectedProposalId);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      detailAbortRef.current?.abort();
    };
  }, [effectiveSelectedProposalId, loadProposalDetailAsync]);

  const handleTabChange = (nextTab: DecisionTabId) => {
    if (nextTab === "outcomes" && workspace) {
      const firstApproved = workspace.proposals.find((p) => p.status === "APPROVED");
      const currentIsApproved = workspace.proposals.some(
        (p) =>
          p.proposal_id === effectiveSelectedProposalId && p.status === "APPROVED",
      );
      const nextPid = currentIsApproved
        ? effectiveSelectedProposalId
        : (firstApproved?.proposal_id ?? effectiveSelectedProposalId);
      if (nextPid !== effectiveSelectedProposalId) {
        setProposalDetail(null);
        setProposalDetailError("");
        setProposalDetailLoading(Boolean(nextPid));
      }
      setSelectedProposalId(nextPid);
      updateUrlState(nextTab, nextPid);
      return;
    }
    updateUrlState(nextTab, effectiveSelectedProposalId);
  };

  const handleSelectProposal = (proposalId: string | null) => {
    if (proposalId !== effectiveSelectedProposalId) {
      setProposalDetail(null);
      setProposalDetailError("");
      setProposalDetailLoading(Boolean(proposalId));
    }
    setSelectedProposalId(proposalId);
    updateUrlState(activeTab === "alerts" ? "proposals" : activeTab, proposalId);
  };

  const handleProposeFromProduct = (item: ProductDecisionAlertItem) => {
    const pType =
      item.alert_type === "MISSING_PRODUCT_DATA"
        ? "DATA_HYGIENE_ACTION"
        : item.alert_type === "SLOW_MOVING_HIGH_STOCK"
          ? "ASSORTMENT_FOCUS"
          : "STOCK_REPLENISHMENT_ADVISORY";
    setPrefillProposal({
      title: `Xử lý cảnh báo ${item.product_name}`,
      summary: item.summary,
      proposal_type: pType,
      scope_filters: {
        location_id: null,
        category: item.category || null,
        external_product_id: item.product_id,
        window_days: filters.windowDays,
      },
      source_alert_target_key: item.target_key,
      action_summary_vi:
        pType === "STOCK_REPLENISHMENT_ADVISORY"
          ? `Rà soát tồn kho mặt hàng ${item.product_name} và bổ sung tham số nhà cung cấp.`
          : `Kiểm tra phương án bán hàng cho mặt hàng ${item.product_name}.`,
      action_steps_vi: [
        `Đối chiếu số lượng bán (${item.units_sold_in_window}) và tồn thực tế`,
        "Xác nhận người phụ trách thực hiện theo phạm vi chi nhánh",
      ],
      submit_immediately: true,
    });
    updateUrlState("proposals", selectedProposalId);
  };

  const handleProposeFromRule = (rule: RuleEvaluationItem) => {
    const pType =
      rule.rule_id === "R1" ? "TARGET_PACING_RECOVERY" : "ASSORTMENT_FOCUS";
    setPrefillProposal({
      title: `Đề xuất theo tiêu chí: ${rule.title}`,
      summary: rule.summary,
      proposal_type: pType,
      scope_filters: {
        location_id: null,
        category: filters.category || null,
        external_product_id: null,
        window_days: filters.windowDays,
      },
      source_alert_target_key: null,
      action_summary_vi:
        rule.suggested_actions[0] ??
        `Triển khai hành động rà soát theo tiêu chí ${rule.title}.`,
      action_steps_vi: rule.suggested_actions.slice(0, 4),
      submit_immediately: true,
    });
    updateUrlState("proposals", selectedProposalId);
  };

  const loadRecommendations = useCallback(async (target: ActiveFilterValues) => {
    abortControllerRef.current?.abort();
    const controller = new AbortController();
    abortControllerRef.current = controller;
    const seq = requestSeqRef.current + 1;
    requestSeqRef.current = seq;

    setLoadStatus("loading");
    setErrorState(null);

    try {
      const response = await fetchRecommendationsOverview(
        {
          windowDays: target.windowDays,
          asOfDate: isCompleteIsoDate(target.asOfDate)
            ? target.asOfDate
            : undefined,
          category: target.category || undefined,
          q: target.q || undefined,
          alertFilter: target.alertFilter,
        },
        controller.signal,
      );
      if (seq !== requestSeqRef.current) {
        return;
      }
      setData(response);
      setLoadStatus("success");
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      if (seq !== requestSeqRef.current) {
        return;
      }
      setErrorState(classifyRecommendationsError(error));
      setLoadStatus("error");
    }
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      void loadRecommendations(DEFAULT_FILTERS);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      abortControllerRef.current?.abort();
      aiAbortRef.current?.abort();
    };
  }, [loadRecommendations]);

  useEffect(() => {
    const trimmed = searchDraft.trim();
    if (trimmed === filters.q) {
      return;
    }
    const timer = window.setTimeout(() => {
      const next = { ...filters, q: trimmed };
      setFilters(next);
      setShowAllProducts(false);
      void loadRecommendations(next);
    }, 280);
    return () => window.clearTimeout(timer);
  }, [searchDraft, filters, loadRecommendations]);

  const handleWindowChange = (windowDays: WindowDays) => {
    const next = { ...filters, windowDays };
    setFilters(next);
    void loadRecommendations(next);
  };

  const handleAsOfDateChange = (rawDate: string) => {
    const next = { ...filters, asOfDate: rawDate };
    setFilters(next);
    if (rawDate === "" || isCompleteIsoDate(rawDate)) {
      void loadRecommendations(next);
    }
  };

  const handleCategoryChange = (category: string) => {
    const next = { ...filters, category };
    setFilters(next);
    setShowAllProducts(false);
    void loadRecommendations(next);
  };

  const handleAlertFilterChange = (alertFilter: AlertFilter) => {
    const next = { ...filters, alertFilter };
    setFilters(next);
    setShowAllProducts(false);
    void loadRecommendations(next);
  };

  const handleResetFilters = () => {
    setSearchDraft("");
    setFilters(DEFAULT_FILTERS);
    setShowAllProducts(false);
    void loadRecommendations(DEFAULT_FILTERS);
  };

  const toggleExpanded = (targetKey: string) => {
    setExpandedKeys((prev) => ({ ...prev, [targetKey]: !prev[targetKey] }));
  };

  const openReviewModal = (item: ProductDecisionAlertItem) => {
    setReviewTarget(item);
    setReviewNote(item.review?.note ?? "");
    setReviewError("");
  };

  const submitReviewAcknowledgement = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!reviewTarget || reviewSubmitting) {
      return;
    }
    setReviewSubmitting(true);
    setReviewError("");
    try {
      const saved = await postDecisionAlertReview({
        target_key: reviewTarget.target_key,
        external_product_id: reviewTarget.product_id,
        alert_type: reviewTarget.alert_type,
        window_days: filters.windowDays,
        as_of_date:
          data?.applied_filters.as_of_date ??
          (isCompleteIsoDate(filters.asOfDate) ? filters.asOfDate : null),
        note: reviewNote.trim() || null,
      });
      setData((prev) => {
        if (!prev) return prev;
        return {
          ...prev,
          product_alerts: prev.product_alerts.map((row) =>
            row.target_key === saved.target_key ? { ...row, review: saved } : row,
          ),
        };
      });
      setReviewFeedback(
        `Đã lưu trạng thái đã xem cho ${reviewTarget.product_name}.`,
      );
      setReviewTarget(null);
      setReviewNote("");
    } catch (error) {
      setReviewError(
        formatUserFacingError(
          error,
          "Không thể lưu trạng thái đã xem lúc này. Vui lòng thử lại.",
        ),
      );
    } finally {
      setReviewSubmitting(false);
    }
  };

  const handleAskDecisionAi = async (customQuestion?: string) => {
    const questionText = (customQuestion ?? aiQuestion).trim();
    if (questionText.length < 3 || aiLoading || !data) {
      return;
    }
    if (customQuestion) {
      setAiQuestion(customQuestion);
    }
    aiAbortRef.current?.abort();
    const controller = new AbortController();
    aiAbortRef.current = controller;

    setAiLoading(true);
    setAiError("");
    try {
      const response = await postAiInsight(
        {
          question: questionText,
          start_date: data.current_period.start_date,
          end_date: data.current_period.end_date,
          category: filters.category || null,
          context_scope: "decisions",
          window_days: filters.windowDays,
        },
        controller.signal,
      );
      setAiResult(response);
    } catch (error) {
      if (error instanceof DOMException && error.name === "AbortError") {
        return;
      }
      setAiError(
        formatUserFacingError(
          error,
          "Trợ lý phân tích tạm thời chưa thể giải thích số liệu này. Vui lòng thử lại sau.",
        ),
      );
    } finally {
      setAiLoading(false);
    }
  };

  const classificationBadge = data
    ? getDecisionClassificationBadge(data.data_mode)
    : null;
  const overviewStatusMeta = data
    ? getOverviewStatusMeta(data.status, data.triggered_count)
    : null;
  const inventoryBanner = data
    ? getInventoryStatusBanner(data.inventory_summary)
    : null;

  const visibleProducts = data
    ? showAllProducts
      ? data.product_alerts
      : data.product_alerts.slice(0, 15)
    : [];

  return (
    <div className="space-y-5" data-pathname={pathname}>
      {/* Unified Single-Row Tab Bar + Compact Filter Toolbar */}
      <Card>
        <CardContent className="space-y-3 p-3.5 sm:p-4">
          {/* Row 1: Responsive Tab Bar + Quick Extension Links & Role */}
          <div
            className={cn(
              "flex flex-wrap items-center justify-between gap-2.5",
              activeTab === "alerts" && "border-b border-border pb-3",
            )}
          >
            <nav
              aria-label="Phân mục Hỗ trợ quyết định"
              data-testid="decisions-tabs"
              className="flex flex-wrap items-center gap-1.5"
            >
              <button
                type="button"
                data-testid="decisions-tab-alerts"
                onClick={() => handleTabChange("alerts")}
                className={cn(
                  "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  activeTab === "alerts"
                    ? "bg-primary text-white shadow-xs"
                    : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                )}
              >
                <Lightbulb className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>Cảnh báo &amp; Tồn kho</span>
              </button>
              {canViewAnomalies ? (
                <button
                  type="button"
                  data-testid="decisions-tab-anomalies"
                  onClick={() => handleTabChange("anomalies")}
                  className={cn(
                    "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    activeTab === "anomalies"
                      ? "bg-primary text-white shadow-xs"
                      : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                  )}
                >
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>Biến động bất thường</span>
                </button>
              ) : null}
              {canViewAlerts ? (
                <button
                  type="button"
                  data-testid="decisions-tab-inbox"
                  onClick={() => handleTabChange("inbox")}
                  className={cn(
                    "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                    activeTab === "inbox"
                      ? "bg-primary text-white shadow-xs"
                      : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                  )}
                >
                  <Bell className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                  <span>Hộp thư &amp; Giao việc</span>
                </button>
              ) : null}
              <button
                type="button"
                data-testid="decisions-tab-proposals"
                onClick={() => handleTabChange("proposals")}
                className={cn(
                  "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  activeTab === "proposals"
                    ? "bg-primary text-white shadow-xs"
                    : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                )}
              >
                <ClipboardCheck
                  className="h-3.5 w-3.5 shrink-0"
                  aria-hidden="true"
                />
                <span>Đề xuất &amp; Phê duyệt</span>
                {workspace && workspace.pending_approval_count > 0 ? (
                  <Badge
                    variant={activeTab === "proposals" ? "neutral" : "warning"}
                    className="px-1.5 py-0 text-[10px]"
                  >
                    {workspace.pending_approval_count}
                  </Badge>
                ) : null}
              </button>
              <button
                type="button"
                data-testid="decisions-tab-outcomes"
                onClick={() => handleTabChange("outcomes")}
                className={cn(
                  "inline-flex shrink-0 cursor-pointer items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold whitespace-nowrap transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  activeTab === "outcomes"
                    ? "bg-primary text-white shadow-xs"
                    : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                )}
              >
                <Activity className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>Theo dõi kết quả</span>
                {workspace && workspace.outcomes_recorded_count > 0 ? (
                  <Badge
                    variant={activeTab === "outcomes" ? "neutral" : "teal"}
                    className="px-1.5 py-0 text-[10px]"
                  >
                    {workspace.outcomes_recorded_count}
                  </Badge>
                ) : null}
              </button>
            </nav>

            <div className="flex shrink-0 flex-wrap items-center gap-2">
              {canApproveDecisions ? (
                <Badge variant="success" className="whitespace-nowrap">
                  Có quyền phê duyệt
                </Badge>
              ) : canProposeDecisions ? (
                <Badge variant="teal" className="whitespace-nowrap">
                  Quyền tạo đề xuất
                </Badge>
              ) : (
                <Badge variant="neutral" className="whitespace-nowrap">
                  Chỉ xem báo cáo
                </Badge>
              )}
              <Link
                href="/replenishment"
                data-testid="decisions-open-replenishment-link"
                className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-2.5 text-xs font-semibold whitespace-nowrap text-on-surface transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <Boxes className="h-3.5 w-3.5 text-primary" aria-hidden="true" />
                <span>Đề xuất bổ sung hàng</span>
              </Link>
              {canViewScenarios ? (
                <Link
                  href={buildScenariosHref({
                    from: "decisions",
                    contextLabel: filters.category
                      ? `Từ cảnh báo danh mục ${filters.category}`
                      : "Từ màn hình cảnh báo hỗ trợ quyết định",
                    category: filters.category || undefined,
                    productId: filters.q.trim() || undefined,
                  })}
                  data-testid="decisions-try-scenario-link"
                  className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg border border-primary/35 bg-primary-soft/60 px-2.5 text-xs font-semibold whitespace-nowrap text-primary transition-colors hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                >
                  <SlidersHorizontal className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Thử phương án</span>
                </Link>
              ) : null}
            </div>
          </div>

          {/* Row 2 (Alerts Tab only): Compact 1-Row Filter Bar + Inline Status */}
          {activeTab === "alerts" ? (
            <div className="space-y-2.5">
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 xl:grid-cols-12 xl:items-end">
                <div className="xl:col-span-3">
                  <span className="mb-1 block text-[11px] font-medium text-text-secondary">
                    Cửa sổ so sánh
                  </span>
                  <div
                    className="inline-flex w-full items-center gap-0.5 rounded-lg border border-border bg-neutral p-1"
                    role="group"
                    aria-label="Chọn cửa sổ ngày"
                  >
                    {WINDOW_OPTIONS.map((option) => {
                      const active = filters.windowDays === option;
                      return (
                        <button
                          key={option}
                          type="button"
                          aria-pressed={active}
                          onClick={() => handleWindowChange(option)}
                          className={cn(
                            "flex-1 shrink-0 cursor-pointer rounded-md px-2 py-1 text-center text-xs font-medium whitespace-nowrap transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                            active
                              ? "bg-surface text-primary shadow-xs"
                              : "text-text-secondary hover:text-on-surface",
                          )}
                        >
                          {option} ngày
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="xl:col-span-2">
                  <label
                    htmlFor="decision-as-of-date"
                    className="mb-1 block truncate text-[11px] font-medium text-text-secondary"
                  >
                    Ngày mốc kỳ
                  </label>
                  <input
                    id="decision-as-of-date"
                    type="date"
                    value={filters.asOfDate}
                    onChange={(event) => handleAsOfDateChange(event.target.value)}
                    min={data?.available_date_range?.start_date}
                    max={data?.available_date_range?.end_date}
                    className="h-8.5 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface tabular-nums focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>

                <div className="xl:col-span-2">
                  <label
                    htmlFor="decision-category"
                    className="mb-1 block text-[11px] font-medium text-text-secondary"
                  >
                    Danh mục
                  </label>
                  <select
                    id="decision-category"
                    value={filters.category}
                    onChange={(event) => handleCategoryChange(event.target.value)}
                    className="h-8.5 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <option value="">Tất cả danh mục</option>
                    {(data?.available_categories ?? []).map((cat) => (
                      <option key={cat} value={cat}>
                        {cat}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="xl:col-span-2">
                  <label
                    htmlFor="decision-alert-filter"
                    className="mb-1 block text-[11px] font-medium text-text-secondary"
                  >
                    Nhóm cảnh báo
                  </label>
                  <select
                    id="decision-alert-filter"
                    value={filters.alertFilter}
                    onChange={(event) =>
                      handleAlertFilterChange(event.target.value as AlertFilter)
                    }
                    className="h-8.5 w-full rounded-lg border border-border-strong bg-surface px-2.5 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    {ALERT_FILTER_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>

                <div className="sm:col-span-2 xl:col-span-3">
                  <label
                    htmlFor="decision-product-search"
                    className="mb-1 block text-[11px] font-medium text-text-secondary"
                  >
                    Tìm sản phẩm &amp; thao tác
                  </label>
                  <div className="flex items-center gap-1.5">
                    <div className="relative min-w-0 flex-1">
                      <Search
                        className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-text-muted"
                        aria-hidden="true"
                      />
                      <input
                        id="decision-product-search"
                        type="search"
                        value={searchDraft}
                        onChange={(event) => setSearchDraft(event.target.value)}
                        placeholder="Mã hoặc tên mặt hàng..."
                        maxLength={120}
                        className="h-8.5 w-full rounded-lg border border-border-strong bg-surface pr-2.5 pl-8 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      />
                    </div>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={handleResetFilters}
                      disabled={loadStatus === "loading"}
                      aria-label="Đặt lại bộ lọc"
                      title="Đặt lại bộ lọc"
                      className="h-8.5 shrink-0 px-2.5 whitespace-nowrap"
                    >
                      <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                      <span className="hidden 2xl:inline">Đặt lại</span>
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => void loadRecommendations(filters)}
                      disabled={loadStatus === "loading"}
                      aria-label="Làm mới dữ liệu"
                      title="Làm mới dữ liệu"
                      className="h-8.5 shrink-0 px-2.5 whitespace-nowrap"
                    >
                      <RefreshCw
                        className={cn(
                          "h-3.5 w-3.5",
                          loadStatus === "loading" &&
                            "animate-spin motion-reduce:animate-none",
                        )}
                        aria-hidden="true"
                      />
                      <span className="hidden 2xl:inline">Làm mới</span>
                    </Button>
                  </div>
                </div>
              </div>

              {data ? (
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border/70 pt-2 text-[11px] text-text-muted">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {overviewStatusMeta ? (
                      <Badge variant={overviewStatusMeta.badgeVariant}>
                        {overviewStatusMeta.label}
                      </Badge>
                    ) : null}
                    {classificationBadge ? (
                      <Badge variant={classificationBadge.variant}>
                        {classificationBadge.label}
                      </Badge>
                    ) : null}
                    {data.inventory_summary.snapshot_date ? (
                      <Badge variant="neutral" className="tabular-nums">
                        Chốt tồn kho:{" "}
                        {formatDateVi(data.inventory_summary.snapshot_date)}
                      </Badge>
                    ) : null}
                  </div>
                  <span>
                    Quy trình xử lý:{" "}
                    <strong className="font-medium text-text-secondary">
                      1. Đánh dấu đã xem → 2. Tạo đề xuất → 3. Phê duyệt
                    </strong>
                  </span>
                </div>
              ) : null}
            </div>
          ) : null}
        </CardContent>
      </Card>

      {activeTab === "alerts" ? (
        <div className="space-y-5">

      {reviewFeedback ? (
        <div
          role="status"
          className="flex items-center justify-between gap-3 rounded-xl border border-success-border bg-success-bg px-4 py-3 text-sm text-success-text"
        >
          <span>{reviewFeedback}</span>
          <button
            type="button"
            onClick={() => setReviewFeedback("")}
            className="text-xs font-medium underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            Đóng
          </button>
        </div>
      ) : null}

      {/* Loading State */}
      {loadStatus === "loading" ? (
        <div
          className="space-y-4"
          aria-busy="true"
          aria-label="Đang tải cảnh báo hỗ trợ quyết định"
        >
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Skeleton className="h-28 w-full rounded-xl" />
            <Skeleton className="h-28 w-full rounded-xl" />
            <Skeleton className="h-28 w-full rounded-xl" />
            <Skeleton className="h-28 w-full rounded-xl" />
          </div>
          <Skeleton className="h-64 w-full rounded-xl" />
          <Skeleton className="h-44 w-full rounded-xl" />
        </div>
      ) : null}

      {/* Error State */}
      {loadStatus === "error" && errorState ? (
        <Card className="border-danger-border bg-danger-bg/50" role="alert">
          <CardHeader>
            <div className="flex items-center gap-2 text-danger-text">
              <AlertTriangle className="h-5 w-5 shrink-0" aria-hidden="true" />
              <CardTitle className="text-danger-text">{errorState.title}</CardTitle>
            </div>
            <CardDescription className="text-danger-text">
              {errorState.message}
            </CardDescription>
          </CardHeader>
          {errorState.isRetryable ? (
            <CardContent>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void loadRecommendations(filters)}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </CardContent>
          ) : null}
        </Card>
      ) : null}

      {/* Loaded Content */}
      {loadStatus === "success" && data ? (
        <div className="space-y-6">
          {/* Inventory & Decision KPI Cards */}
          <section aria-label="Tổng quan tồn kho và cảnh báo">
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <SummaryKpiCard
                label="Cần xem xét ngay"
                value={
                  data.inventory_summary.has_snapshot
                    ? formatNumberVi(data.inventory_summary.attention_count)
                    : "Chưa có"
                }
                hint="Sản phẩm hết hàng hoặc dưới ngưỡng tối thiểu"
                icon={<AlertTriangle className="h-4 w-4 text-warning-text" aria-hidden="true" />}
                tone={
                  data.inventory_summary.attention_count > 0 ? "warning" : "neutral"
                }
              />
              <SummaryKpiCard
                label="Đã hết hàng"
                value={
                  data.inventory_summary.has_snapshot
                    ? formatNumberVi(data.inventory_summary.out_of_stock_count)
                    : "Chưa có"
                }
                hint="Mặt hàng đang có tồn kho bằng 0"
                icon={<PackageX className="h-4 w-4 text-danger-text" aria-hidden="true" />}
                tone={
                  data.inventory_summary.out_of_stock_count > 0 ? "danger" : "neutral"
                }
              />
              <SummaryKpiCard
                label="Tổng tồn kho hiện có"
                value={
                  data.inventory_summary.has_snapshot &&
                  data.inventory_summary.total_on_hand_units !== null
                    ? formatNumberVi(data.inventory_summary.total_on_hand_units)
                    : "Chưa có số liệu"
                }
                hint={
                  data.inventory_summary.locations_count > 0
                    ? `Trên ${data.inventory_summary.locations_count} địa điểm kho`
                    : "Theo kỳ kiểm kê gần nhất"
                }
                icon={<Boxes className="h-4 w-4 text-secondary" aria-hidden="true" />}
                tone="teal"
              />
              <SummaryKpiCard
                label="Thiếu thông tin đối chiếu"
                value={formatNumberVi(data.inventory_summary.missing_data_count)}
                hint="Sản phẩm thiếu ngưỡng, danh mục hoặc tồn kho"
                icon={<Info className="h-4 w-4 text-text-secondary" aria-hidden="true" />}
              />
            </div>
          </section>

          {/* Inventory Snapshot / Mismatch Banner */}
          {inventoryBanner ? (
            <Card
              data-testid="inventory-status-banner"
              className={
                inventoryBanner.tone === "warning"
                  ? "border-warning-border bg-warning-bg/50"
                  : "border-border bg-neutral"
              }
            >
              <CardHeader className="pb-2">
                <CardTitle className="text-base">{inventoryBanner.title}</CardTitle>
                <CardDescription className="text-text-secondary">
                  {sanitizeBusinessNote(inventoryBanner.message)}
                </CardDescription>
              </CardHeader>
            </Card>
          ) : null}

          {/* Product Alerts Table & Mobile Cards */}
          <section aria-label="Danh sách sản phẩm cần xem xét" className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-base font-semibold text-on-surface">
                  Sản phẩm cần xem xét &amp; Tồn kho hiện tại ({formatNumberVi(data.product_alerts.length)})
                </h2>
                <p className="text-xs text-text-secondary">
                  Đề xuất mang tính tham khảo; người quản lý kiểm tra căn cứ và xác nhận thủ công.
                </p>
              </div>
            </div>

            {data.product_alerts.length === 0 ? (
              <Card className="border-border bg-neutral">
                <CardContent className="flex items-start gap-3 p-5">
                  <CheckCircle2
                    className="mt-0.5 h-5 w-5 shrink-0 text-success-text"
                    aria-hidden="true"
                  />
                  <div className="space-y-1">
                    <p className="text-sm font-semibold text-on-surface">
                      Không có sản phẩm phù hợp với bộ lọc hiện tại
                    </p>
                    <p className="text-xs text-text-secondary">
                      Bạn có thể đổi nhóm cảnh báo, xóa từ khóa tìm kiếm hoặc đặt lại bộ lọc mặc định.
                    </p>
                  </div>
                </CardContent>
              </Card>
            ) : (
              <>
                {/* Desktop Table */}
                <Card className="hidden overflow-hidden md:block">
                  <div className="overflow-x-auto">
                    <table className="w-full border-collapse text-left text-sm">
                      <thead className="border-b border-border bg-neutral text-xs font-semibold text-text-secondary">
                        <tr>
                          <th className="px-4 py-3">Sản phẩm</th>
                          <th className="px-4 py-3">Cảnh báo</th>
                          <th className="px-4 py-3 text-right">Tồn / Ngưỡng</th>
                          <th className="px-4 py-3 text-right">Bán trong kỳ</th>
                          <th className="px-4 py-3 text-right">Ước đủ bán</th>
                          <th className="px-4 py-3">Đề xuất nhập</th>
                          <th className="px-4 py-3">Trạng thái xem</th>
                          <th className="px-4 py-3 text-right">Chi tiết</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {visibleProducts.map((item) => {
                          const badge = getProductAlertBadgeMeta(
                            item.severity,
                            item.alert_type,
                          );
                          const isExpanded = Boolean(expandedKeys[item.target_key]);
                          return (
                            <ProductTableRowGroup
                              key={item.target_key}
                              item={item}
                              badge={badge}
                              isExpanded={isExpanded}
                              canAcknowledge={canAcknowledge}
                              canProposeDecisions={canProposeDecisions}
                              canViewScenarios={canViewScenarios}
                              onToggleExpand={() => toggleExpanded(item.target_key)}
                              onOpenReview={openReviewModal}
                              onCreateProposal={handleProposeFromProduct}
                            />
                          );
                        })}
                      </tbody>
                    </table>
                  </div>
                </Card>

                {/* Mobile Cards */}
                <div className="space-y-3 md:hidden">
                  {visibleProducts.map((item) => {
                    const badge = getProductAlertBadgeMeta(
                      item.severity,
                      item.alert_type,
                    );
                    const isExpanded = Boolean(expandedKeys[item.target_key]);
                    return (
                      <Card
                        key={item.target_key}
                        data-testid={`product-alert-card-${item.product_id}`}
                      >
                        <CardContent className="space-y-3 p-4">
                          <div className="flex items-start justify-between gap-2">
                            <div className="min-w-0">
                              <p className="font-semibold text-on-surface">
                                {item.product_name}
                              </p>
                              <p className="text-xs text-text-muted">
                                {item.product_id} · {item.category}
                              </p>
                            </div>
                            <Badge variant={badge.variant}>{badge.label}</Badge>
                          </div>

                          <div className="grid grid-cols-2 gap-2 text-xs">
                            <div className="rounded-lg bg-neutral px-2.5 py-2">
                              <span className="text-text-secondary">Tồn / Ngưỡng</span>
                              <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
                                {item.on_hand_quantity !== null
                                  ? formatNumberVi(item.on_hand_quantity)
                                  : "Chưa có"}{" "}
                                /{" "}
                                {item.reorder_point !== null
                                  ? formatNumberVi(item.reorder_point)
                                  : "Chưa đặt"}
                              </p>
                              {(item.in_transit_inbound_quantity ?? 0) > 0 ? (
                                <Badge variant="teal" className="mt-1">
                                  Đang chuyển đến:{" "}
                                  {formatNumberVi(
                                    item.in_transit_inbound_quantity ?? 0,
                                  )}
                                </Badge>
                              ) : null}
                              {(item.pending_po_inbound_quantity ?? 0) > 0 ? (
                                <Badge variant="default" className="mt-1">
                                  Chờ nhập mua:{" "}
                                  {formatNumberVi(
                                    item.pending_po_inbound_quantity ?? 0,
                                  )}
                                </Badge>
                              ) : null}
                            </div>
                            <div className="rounded-lg bg-neutral px-2.5 py-2">
                              <span className="text-text-secondary">Bán kỳ này</span>
                              <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
                                {formatNumberVi(item.units_sold_in_window)} (
                                {formatAverageDailyUnits(item.avg_daily_units_sold)})
                              </p>
                            </div>
                            <div className="rounded-lg bg-neutral px-2.5 py-2">
                              <span className="text-text-secondary">Ước đủ bán</span>
                              <p className="mt-0.5 font-semibold text-on-surface tabular-nums">
                                {formatDaysOfCover(
                                  item.estimated_days_of_cover,
                                  item.units_sold_in_window,
                                )}
                              </p>
                            </div>
                            <div className="rounded-lg bg-neutral px-2.5 py-2">
                              <span className="text-text-secondary">Đề xuất nhập</span>
                              <p className="mt-0.5 font-medium text-text-secondary">
                                {item.suggested_order_note}
                              </p>
                              {item.preferred_supplier_name ? (
                                <p className="mt-1 text-[11px] text-text-muted">
                                  NCC ưu tiên: {item.preferred_supplier_name} ·
                                  Giao {item.preferred_lead_time_days ?? 0} ngày
                                </p>
                              ) : null}
                            </div>
                          </div>

                          <div className="flex flex-wrap items-center justify-between gap-2">
                            {item.review ? (
                              <Badge variant="success">Đã xem</Badge>
                            ) : (
                              <Badge variant="neutral">Chưa xem</Badge>
                            )}
                            <div className="flex flex-wrap items-center gap-2">
                              {canAcknowledge ? (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="outline"
                                  onClick={() => openReviewModal(item)}
                                >
                                  <CheckCircle2
                                    className="h-3.5 w-3.5 text-secondary"
                                    aria-hidden="true"
                                  />
                                  <span>
                                    {item.review ? "Ghi chú đã xem" : "Đánh dấu đã xem"}
                                  </span>
                                </Button>
                              ) : null}
                              {canProposeDecisions ? (
                                <Button
                                  type="button"
                                  size="sm"
                                  variant="primary"
                                  data-testid={`product-mobile-propose-${item.product_id}`}
                                  onClick={() => handleProposeFromProduct(item)}
                                >
                                  <FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />
                                  <span>Tạo đề xuất</span>
                                </Button>
                              ) : null}
                              {canViewScenarios ? (
                                <Link
                                  href={buildScenariosHref({
                                    from: "decisions",
                                    contextLabel: `Cảnh báo sản phẩm: ${item.product_name}`,
                                    category: item.category || undefined,
                                    productId: item.product_id,
                                  })}
                                  data-testid={`product-mobile-try-scenario-${item.product_id}`}
                                  className="inline-flex h-8 items-center rounded-md border border-primary/30 bg-primary-soft/50 px-2.5 text-xs font-medium text-primary hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                                >
                                  Thử phương án
                                </Link>
                              ) : null}
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                aria-expanded={isExpanded}
                                onClick={() => toggleExpanded(item.target_key)}
                              >
                                <span>{isExpanded ? "Ẩn căn cứ" : "Xem căn cứ"}</span>
                                {isExpanded ? (
                                  <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
                                ) : (
                                  <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
                                )}
                              </Button>
                            </div>
                          </div>

                          {isExpanded ? (
                            <ProductAlertDetailsPanel
                              item={item}
                              canAcknowledge={canAcknowledge}
                              onOpenReview={openReviewModal}
                            />
                          ) : null}
                        </CardContent>
                      </Card>
                    );
                  })}
                </div>

                {data.product_alerts.length > 15 ? (
                  <div className="flex justify-center">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      onClick={() => setShowAllProducts((prev) => !prev)}
                    >
                      {showAllProducts
                        ? "Thu gọn danh sách"
                        : `Xem thêm toàn bộ ${formatNumberVi(data.product_alerts.length)} sản phẩm`}
                    </Button>
                  </div>
                ) : null}
              </>
            )}
          </section>

          {/* Forecast Context */}
          <section aria-label="Ngữ cảnh dự báo doanh thu">
            <ForecastOverviewCard forecast={data.forecast_context} />
          </section>

          {/* Period Comparison */}
          <section aria-label="Tổng hợp hai kỳ đối chiếu">
            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <PeriodSummaryCard
                heading="Kỳ hiện tại"
                subtitle={`Cửa sổ ${data.applied_filters.window_days} ngày tính đến ${
                  data.applied_filters.as_of_date
                    ? formatDateVi(data.applied_filters.as_of_date)
                    : "ngày mới nhất"
                }`}
                period={data.current_period}
                currency={data.currency}
                isPrimary
              />
              <PeriodSummaryCard
                heading="Kỳ liền trước"
                subtitle={`Cửa sổ ${data.applied_filters.window_days} ngày ngay trước kỳ hiện tại`}
                period={data.previous_period}
                currency={data.currency}
                isPrimary={false}
              />
            </div>
          </section>

          {/* Empty Period Banner OR Aggregate Criteria */}
          {data.status === "EMPTY" ? (
            <Card className="border-border bg-neutral">
              <CardHeader>
                <CardTitle>Chưa có dữ liệu giao dịch trong phạm vi đã chọn</CardTitle>
                <CardDescription>
                  Kỳ hiện tại không ghi nhận bản ghi bán hàng nào. Bạn có thể chọn
                  ngày mốc khác hoặc đặt lại bộ lọc.
                </CardDescription>
              </CardHeader>
              <CardContent>
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={handleResetFilters}
                >
                  <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Đặt lại bộ lọc mặc định</span>
                </Button>
              </CardContent>
            </Card>
          ) : (
            <section aria-label="Chi tiết các tiêu chí theo dõi" className="space-y-3">
              <h2 className="text-base font-semibold text-on-surface">
                Biến động doanh thu &amp; Mức độ tập trung ({data.rules.length})
              </h2>
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
                {data.rules.map((rule) => (
                  <RuleCard
                    key={rule.rule_id}
                    rule={rule}
                    highlightTriggered={rule.status === "TRIGGERED"}
                    canProposeDecisions={canProposeDecisions}
                    onCreateProposal={handleProposeFromRule}
                  />
                ))}
              </div>
            </section>
          )}

          {/* Optional AI Grounded Explanation Panel (hidden for viewer) */}
          {canUseAi && data.status !== "EMPTY" ? (
            <Card data-testid="decision-ai-panel">
              <CardHeader className="pb-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Bot className="h-4 w-4 text-primary" aria-hidden="true" />
                    <CardTitle className="text-base">
                      Giải thích nhanh từ trợ lý phân tích
                    </CardTitle>
                  </div>
                  <Badge variant="neutral">Chỉ diễn giải số liệu tổng hợp</Badge>
                </div>
                <CardDescription>
                  Trợ lý chỉ tóm tắt dựa trên số liệu doanh thu, tồn kho và dự báo đã tổng hợp trên màn hình, không tự đưa ra quyết định đặt hàng.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="flex flex-wrap gap-2">
                  {DECISION_AI_SUGGESTED_QUESTIONS.map((suggestion) => (
                    <button
                      key={suggestion}
                      type="button"
                      disabled={aiLoading}
                      onClick={() => void handleAskDecisionAi(suggestion)}
                      className="cursor-pointer rounded-full border border-border bg-neutral px-3 py-1.5 text-left text-xs text-text-secondary transition-colors hover:border-primary/40 hover:text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:opacity-60"
                    >
                      {suggestion}
                    </button>
                  ))}
                </div>

                <div className="flex flex-col gap-2 sm:flex-row">
                  <input
                    type="text"
                    value={aiQuestion}
                    onChange={(event) => setAiQuestion(event.target.value)}
                    placeholder="Đặt câu hỏi ngắn về tồn kho và doanh thu trong kỳ..."
                    maxLength={500}
                    aria-label="Câu hỏi gửi trợ lý phân tích"
                    className="h-9 flex-1 rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                  <Button
                    type="button"
                    size="sm"
                    disabled={aiLoading || aiQuestion.trim().length < 3}
                    onClick={() => void handleAskDecisionAi()}
                  >
                    <Send className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>{aiLoading ? "Đang giải thích..." : "Giải thích số liệu"}</span>
                  </Button>
                </div>

                {aiError ? (
                  <div
                    role="alert"
                    className="rounded-lg border border-danger-border bg-danger-bg px-3 py-2 text-xs text-danger-text"
                  >
                    {aiError}
                  </div>
                ) : null}

                {aiResult ? (
                  <div
                    data-testid="decision-ai-answer"
                    className="space-y-2 rounded-lg border border-border bg-neutral p-3.5 text-sm"
                  >
                    <p className="whitespace-pre-line leading-relaxed text-on-surface">
                      {sanitizeBusinessNote(aiResult.answer_text)}
                    </p>
                    <p className="text-xs text-text-muted">
                      Kết quả AI mang tính tham khảo. {sanitizeBusinessNote(aiResult.disclaimer)}
                    </p>
                  </div>
                ) : null}
              </CardContent>
            </Card>
          ) : null}

          {/* Limitations Footer Card */}
          <Card className="bg-neutral">
            <CardContent className="flex items-start gap-2.5 p-4 text-xs leading-relaxed text-text-secondary">
              <ShieldAlert
                className="mt-0.5 h-4 w-4 shrink-0 text-text-muted"
                aria-hidden="true"
              />
              <div className="space-y-1.5">
                <p className="font-semibold text-on-surface">Giới hạn thông tin &amp; Quyền duyệt</p>
                <p>
                  {sanitizeBusinessNote(
                    data.disclaimer ||
                      "Các cảnh báo chỉ dựa trên dữ liệu bán hàng và tồn kho hiện có, luôn cần người quản lý xem xét thủ công.",
                  )}
                </p>
                {data.limitations.length > 0 ? (
                  <ul className="list-disc space-y-0.5 pl-4 text-text-muted">
                    {data.limitations.map((lim) => (
                      <li key={lim}>{sanitizeBusinessNote(lim)}</li>
                    ))}
                  </ul>
                ) : null}
              </div>
            </CardContent>
          </Card>
        </div>
      ) : null}
        </div>
      ) : null}

      {activeTab === "proposals" ? (
        <DecisionProposalsTab
          workspace={workspace}
          workspaceStatus={workspaceStatus}
          workspaceError={workspaceError}
          onRetryWorkspace={() => void loadWorkspace()}
          selectedProposalId={effectiveSelectedProposalId}
          onSelectProposal={handleSelectProposal}
          detail={proposalDetail}
          detailLoading={proposalDetailLoading}
          detailError={proposalDetailError}
          prefillRequest={prefillProposal}
          onClearPrefill={() => setPrefillProposal(null)}
          onProposalMutated={(updatedDetail, nextTab) => {
            setProposalDetail(updatedDetail);
            setSelectedProposalId(updatedDetail.proposal.proposal_id);
            updateUrlState(
              nextTab ?? "proposals",
              updatedDetail.proposal.proposal_id,
            );
          }}
          onRefreshWorkspace={loadWorkspace}
        />
      ) : null}

      {activeTab === "anomalies" && canViewAnomalies ? (
        <AnomaliesView
          embedded
          canViewAnomalies={canViewAnomalies}
          canSubmitFeedback={canSubmitAnomalyFeedback}
          canManageAnomalies={canManageAnomalies}
          isScopedUser={isScopedUser}
        />
      ) : null}

      {activeTab === "inbox" && canViewAlerts ? (
        <AlertsView
          embedded
          currentUserId={currentUserId}
          canViewAlerts={canViewAlerts}
          canTriageAlerts={canManageAlerts}
          canCreateTasks={canCreateTasks}
          canManageRules={canManageAlertRules}
          canViewOrg={canViewOrg}
          isScopedUser={isScopedUser}
        />
      ) : null}

      {activeTab === "outcomes" ? (
        <DecisionOutcomesTab
          workspace={workspace}
          selectedProposalId={effectiveSelectedProposalId}
          onSelectProposal={handleSelectProposal}
          detail={proposalDetail}
          detailLoading={proposalDetailLoading}
          detailError={proposalDetailError}
          onProposalMutated={(updatedDetail) => {
            setProposalDetail(updatedDetail);
            setSelectedProposalId(updatedDetail.proposal.proposal_id);
          }}
          onRefreshWorkspace={loadWorkspace}
          onGoToProposalsTab={() => handleTabChange("proposals")}
        />
      ) : null}

      {/* Manual Internal Review Modal (Manager/Admin Only) */}
      {reviewTarget ? (
        <div
          className="fixed inset-0 z-50 flex items-center justify-center bg-on-surface/40 p-4"
          role="dialog"
          aria-modal="true"
          aria-labelledby="decision-review-modal-title"
          onKeyDown={(e) => {
            if (e.key === "Escape") {
              setReviewTarget(null);
            }
          }}
          onMouseDown={(e) => {
            if (e.target === e.currentTarget) {
              setReviewTarget(null);
            }
          }}
        >
          <Card className="w-full max-w-md shadow-xl">
            <CardHeader>
              <CardTitle id="decision-review-modal-title" className="text-base">
                Đánh dấu đã xem cảnh báo
              </CardTitle>
              <CardDescription>
                {reviewTarget.product_name} ({reviewTarget.product_id}). Ghi chú này chỉ lưu trạng thái rà soát nội bộ, không tự đặt hàng hoặc thay đổi tồn kho.
              </CardDescription>
            </CardHeader>
            <CardContent>
              <form onSubmit={submitReviewAcknowledgement} className="space-y-4">
                <div>
                  <label
                    htmlFor="decision-review-note"
                    className="mb-1.5 block text-xs font-medium text-text-secondary"
                  >
                    Ghi chú rà soát nội bộ (tùy chọn)
                  </label>
                  <textarea
                    id="decision-review-note"
                    rows={3}
                    maxLength={500}
                    value={reviewNote}
                    onChange={(event) => setReviewNote(event.target.value)}
                    placeholder="Ví dụ: Đã kiểm tra kho trung tâm và lên lịch rà soát cuối tuần..."
                    className="w-full rounded-lg border border-border-strong bg-surface p-2.5 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>
                {reviewError ? (
                  <p role="alert" className="text-xs text-danger-text">
                    {reviewError}
                  </p>
                ) : null}
                <div className="flex justify-end gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="sm"
                    disabled={reviewSubmitting}
                    onClick={() => {
                      setReviewTarget(null);
                      setReviewError("");
                    }}
                  >
                    Hủy
                  </Button>
                  <Button type="submit" size="sm" disabled={reviewSubmitting}>
                    {reviewSubmitting ? "Đang lưu..." : "Xác nhận đã xem"}
                  </Button>
                </div>
              </form>
            </CardContent>
          </Card>
        </div>
      ) : null}
    </div>
  );
}

function ProductTableRowGroup({
  item,
  badge,
  isExpanded,
  canAcknowledge,
  canProposeDecisions,
  canViewScenarios,
  onToggleExpand,
  onOpenReview,
  onCreateProposal,
}: {
  item: ProductDecisionAlertItem;
  badge: ReturnType<typeof getProductAlertBadgeMeta>;
  isExpanded: boolean;
  canAcknowledge: boolean;
  canProposeDecisions: boolean;
  canViewScenarios: boolean;
  onToggleExpand: () => void;
  onOpenReview: (item: ProductDecisionAlertItem) => void;
  onCreateProposal: (item: ProductDecisionAlertItem) => void;
}) {
  return (
    <>
      <tr
        data-testid={`product-alert-row-${item.product_id}`}
        className="hover:bg-neutral/60"
      >
        <td className="px-4 py-3 align-top">
          <div className="font-medium text-on-surface">{item.product_name}</div>
          <div className="text-xs text-text-muted">
            {item.product_id} · {item.category}
          </div>
        </td>
        <td className="px-4 py-3 align-top">
          <Badge variant={badge.variant}>{badge.label}</Badge>
        </td>
        <td className="px-4 py-3 text-right align-top tabular-nums">
          <div className="font-semibold text-on-surface">
            {item.on_hand_quantity !== null
              ? `${formatNumberVi(item.on_hand_quantity)}${item.unit ? ` ${item.unit}` : ""}`
              : "Chưa có"}
          </div>
          <div className="text-xs text-text-muted">
            Ngưỡng:{" "}
            {item.reorder_point !== null
              ? formatNumberVi(item.reorder_point)
              : "Chưa đặt"}
          </div>
          {(item.in_transit_inbound_quantity ?? 0) > 0 ? (
            <Badge
              variant="teal"
              className="mt-1"
              data-testid={`decision-in-transit-${item.product_id}`}
            >
              Đang chuyển đến:{" "}
              {formatNumberVi(item.in_transit_inbound_quantity ?? 0)}
            </Badge>
          ) : null}
          {(item.pending_po_inbound_quantity ?? 0) > 0 ? (
            <Badge
              variant="default"
              className="mt-1"
              data-testid={`decision-pending-po-${item.product_id}`}
            >
              Chờ nhập mua:{" "}
              {formatNumberVi(item.pending_po_inbound_quantity ?? 0)}
            </Badge>
          ) : null}
        </td>
        <td className="px-4 py-3 text-right align-top tabular-nums">
          <div className="font-semibold text-on-surface">
            {formatNumberVi(item.units_sold_in_window)}
          </div>
          <div className="text-xs text-text-muted">
            {formatAverageDailyUnits(item.avg_daily_units_sold)}
          </div>
        </td>
        <td className="px-4 py-3 text-right align-top tabular-nums text-on-surface">
          {formatDaysOfCover(
            item.estimated_days_of_cover,
            item.units_sold_in_window,
          )}
        </td>
        <td className="px-4 py-3 align-top text-xs text-text-secondary">
          <p>{item.suggested_order_note}</p>
          {item.preferred_supplier_name ? (
            <p className="mt-1 text-[11px] text-text-muted">
              NCC ưu tiên: {item.preferred_supplier_name}
              {item.preferred_lead_time_days !== null
                ? ` · Giao ${item.preferred_lead_time_days} ngày`
                : ""}
            </p>
          ) : null}
        </td>
        <td className="px-4 py-3 align-top">
          {item.review ? (
            <div className="space-y-0.5">
              <Badge variant="success">Đã xem</Badge>
              <p className="text-xs text-text-muted">
                {item.review.reviewed_by_display_name}
              </p>
            </div>
          ) : (
            <Badge variant="neutral">Chưa xem</Badge>
          )}
        </td>
        <td className="px-4 py-3 text-right align-top">
          <div className="inline-flex flex-wrap items-center justify-end gap-1.5">
            {canAcknowledge ? (
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => onOpenReview(item)}
                className="whitespace-nowrap"
              >
                <CheckCircle2
                  className="h-3.5 w-3.5 text-secondary"
                  aria-hidden="true"
                />
                <span>{item.review ? "Sửa ghi chú" : "Đánh dấu đã xem"}</span>
              </Button>
            ) : null}
            {canProposeDecisions ? (
              <Button
                type="button"
                size="sm"
                variant="primary"
                data-testid={`product-propose-btn-${item.product_id}`}
                onClick={() => onCreateProposal(item)}
                className="whitespace-nowrap"
              >
                <FilePlus2 className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Tạo đề xuất</span>
              </Button>
            ) : null}
            {canViewScenarios ? (
              <Link
                href={buildScenariosHref({
                  from: "decisions",
                  contextLabel: `Cảnh báo sản phẩm: ${item.product_name}`,
                  category: item.category || undefined,
                  productId: item.product_id,
                })}
                data-testid={`product-try-scenario-${item.product_id}`}
                className="inline-flex h-8 items-center rounded-md border border-primary/30 bg-primary-soft/50 px-2.5 text-xs font-medium text-primary hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                Thử phương án
              </Link>
            ) : null}
            <Button
              type="button"
              variant="ghost"
              size="sm"
              aria-expanded={isExpanded}
              onClick={onToggleExpand}
            >
              <span>{isExpanded ? "Ẩn" : "Căn cứ"}</span>
              {isExpanded ? (
                <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
              ) : (
                <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
              )}
            </Button>
          </div>
        </td>
      </tr>
      {isExpanded ? (
        <tr className="bg-neutral/30">
          <td colSpan={8} className="px-4 py-3">
            <ProductAlertDetailsPanel
              item={item}
              canAcknowledge={canAcknowledge}
              onOpenReview={onOpenReview}
            />
          </td>
        </tr>
      ) : null}
    </>
  );
}
