"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  ChevronDown,
  Clock,
  Database,
  FileCheck2,
  FileText,
  FileWarning,
  Layers,
  Lightbulb,
  Lock,
  Plus,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { KpiCard } from "@/components/dashboard/kpi-card";
import { API_STATUS_REFRESH_EVENT } from "@/components/layout/api-status-badge";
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
  createContractProposal,
  fetchQualityOverview,
  fetchQualityProfiling,
  generateQualitySuggestions,
  reviewContractProposal,
  reviewQualitySuggestion,
  updateFreshnessPolicy,
} from "@/lib/api/client";
import {
  formatDateTimeVi,
  formatDateVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import {
  containsTechnicalTerms,
  formatUserFacingError,
  mapErrorCodeToLabel,
  mapFieldNameToLabel,
  sanitizeBusinessNote,
} from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import {
  type ColumnProfileItem,
  type DatasetProfileResponse,
  getContractComplianceDisplay,
  getContractStatusDisplay,
  getFreshnessSlaDisplay,
  getImpactReadinessVariant,
  getSuggestionStatusDisplay,
  mapFilterKeyToDatasetId,
  PROFILE_DATASET_OPTIONS,
  type ProfileDatasetFilterKey,
  type QualityOverviewResponse,
} from "@/types/quality";

export type QualityTabKey =
  | "overview"
  | "profiling"
  | "contracts"
  | "freshness"
  | "suggestions";

export interface DataQualityViewProps {
  canViewDataQuality?: boolean;
  canManageDataQuality?: boolean;
  canViewLakehouse?: boolean;
}

const TAB_ITEMS: readonly {
  key: QualityTabKey;
  label: string;
  icon: typeof ShieldCheck;
}[] = [
  { key: "overview", label: "Tổng quan điểm", icon: ShieldCheck },
  { key: "profiling", label: "Phân phối & Ngoại lai", icon: BarChart3 },
  { key: "contracts", label: "Hợp đồng cấu trúc", icon: FileText },
  { key: "freshness", label: "Độ mới dữ liệu", icon: Clock },
  { key: "suggestions", label: "Gợi ý kiểm duyệt", icon: Lightbulb },
] as const;

function parseTabParam(raw: string | null): QualityTabKey {
  if (raw === "profiling") return "profiling";
  if (raw === "contracts") return "contracts";
  if (raw === "freshness") return "freshness";
  if (raw === "suggestions") return "suggestions";
  return "overview";
}

function cleanDisplayCopy(text: string): string {
  return containsTechnicalTerms(text) ? sanitizeBusinessNote(text) : text;
}

function formatPctVi(value: number | null | undefined, digits = 2): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "Chưa xác định";
  }
  return `${value.toLocaleString("vi-VN", {
    minimumFractionDigits: digits,
    maximumFractionDigits: digits,
  })}%`;
}

function DataQualitySkeleton() {
  return (
    <div
      className="space-y-6"
      aria-label="Đang tải trung tâm kiểm soát chất lượng dữ liệu"
    >
      <Skeleton className="h-20 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Skeleton className="h-32 rounded-xl" />
        <Skeleton className="h-32 rounded-xl" />
        <Skeleton className="h-32 rounded-xl" />
        <Skeleton className="h-32 rounded-xl" />
      </div>
      <Skeleton className="h-12 w-full rounded-xl" />
      <Skeleton className="h-72 w-full rounded-xl" />
    </div>
  );
}

export function DataQualityView({
  canViewDataQuality = true,
  canManageDataQuality = false,
  canViewLakehouse = false,
}: DataQualityViewProps = {}) {
  const router = useRouter();
  const searchParams = useSearchParams();
  const activeTab = parseTabParam(searchParams.get("tab"));

  const [status, setStatus] = useState<"loading" | "ready" | "error">(
    "loading",
  );
  const [errorMessage, setErrorMessage] = useState<string>("");
  const [isRefreshing, setIsRefreshing] = useState(false);

  const [overview, setOverview] = useState<QualityOverviewResponse | null>(
    null,
  );
  const [profileData, setProfileData] = useState<DatasetProfileResponse | null>(
    null,
  );
  const [selectedProfileKey, setSelectedProfileKey] =
    useState<ProfileDatasetFilterKey>("D1");
  const [isProfilingLoading, setIsProfilingLoading] = useState(false);

  const profileKeyRef = useRef<ProfileDatasetFilterKey>("D1");

  // Feedback banner
  const [feedback, setFeedback] = useState<{
    tone: "success" | "warning" | "danger";
    message: string;
  } | null>(null);

  // Freshness SLA form state
  const [warnHoursInput, setWarnHoursInput] = useState<string>("48");
  const [critHoursInput, setCritHoursInput] = useState<string>("168");
  const [slaNotesInput, setSlaNotesInput] = useState<string>("");
  const [isSavingSla, setIsSavingSla] = useState(false);

  // Contract proposal & review state
  const [proposalDatasetKey, setProposalDatasetKey] =
    useState<ProfileDatasetFilterKey>("D0");
  const [newColNameInput, setNewColNameInput] = useState<string>("");
  const [newColRole, setNewColRole] = useState<"required" | "optional">(
    "optional",
  );
  const [addedRequiredCols, setAddedRequiredCols] = useState<string[]>([]);
  const [addedOptionalCols, setAddedOptionalCols] = useState<string[]>([]);
  const [proposalMaxRejInput, setProposalMaxRejInput] =
    useState<string>("10");
  const [proposalMaxNullInput, setProposalMaxNullInput] =
    useState<string>("5");
  const [proposalSummaryInput, setProposalSummaryInput] = useState<string>("");
  const [isSubmittingProposal, setIsSubmittingProposal] = useState(false);

  const [reviewingContractId, setReviewingContractId] = useState<string>("");
  const [contractReviewNote, setContractReviewNote] = useState<string>("");
  const [isReviewingContract, setIsReviewingContract] = useState(false);

  // Suggestion generation & review state
  const [isGeneratingSuggestions, setIsGeneratingSuggestions] = useState(false);
  const [reviewingSuggestionId, setReviewingSuggestionId] =
    useState<string>("");
  const [suggestionReviewNote, setSuggestionReviewNote] = useState<string>("");
  const [isReviewingSuggestion, setIsReviewingSuggestion] = useState(false);

  const handleTabChange = useCallback(
    (nextTab: QualityTabKey) => {
      const params = new URLSearchParams(searchParams.toString());
      if (nextTab === "overview") {
        params.delete("tab");
      } else {
        params.set("tab", nextTab);
      }
      const qs = params.toString();
      router.replace(`/data-quality${qs ? `?${qs}` : ""}`, { scroll: false });
    },
    [router, searchParams],
  );

  const loadWorkspace = useCallback(
    async (options?: { silent?: boolean; signal?: AbortSignal }) => {
      if (!canViewDataQuality) {
        return;
      }
      if (options?.silent) {
        setIsRefreshing(true);
      } else {
        setStatus("loading");
      }
      setErrorMessage("");

      try {
        const dsId = mapFilterKeyToDatasetId(profileKeyRef.current);
        const [ovRes, profRes] = await Promise.all([
          fetchQualityOverview(options?.signal),
          fetchQualityProfiling(dsId, options?.signal),
        ]);
        setOverview(ovRes);
        setProfileData(profRes);
        setWarnHoursInput(String(ovRes.freshness.freshness_warn_hours));
        setCritHoursInput(String(ovRes.freshness.freshness_critical_hours));
        setSlaNotesInput(ovRes.freshness.notes ?? "");
        setStatus("ready");
      } catch (error) {
        if (error instanceof DOMException && error.name === "AbortError") {
          return;
        }
        setErrorMessage(
          formatUserFacingError(
            error,
            "Không thể tải báo cáo chất lượng và hợp đồng dữ liệu. Vui lòng thử lại.",
          ),
        );
        setStatus("error");
      } finally {
        setIsRefreshing(false);
      }
    },
    [canViewDataQuality],
  );

  useEffect(() => {
    if (!canViewDataQuality) {
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadWorkspace({ signal: controller.signal });
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [canViewDataQuality, loadWorkspace]);

  const handleSelectProfileDataset = async (
    nextKey: ProfileDatasetFilterKey,
  ) => {
    profileKeyRef.current = nextKey;
    setSelectedProfileKey(nextKey);
    setIsProfilingLoading(true);
    try {
      const dsId = mapFilterKeyToDatasetId(nextKey);
      const profRes = await fetchQualityProfiling(dsId);
      setProfileData(profRes);
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể tải phân phối cột của tập dữ liệu đã chọn.",
        ),
      });
    } finally {
      setIsProfilingLoading(false);
    }
  };

  const selectedContractEval = useMemo(() => {
    const targetDs = mapFilterKeyToDatasetId(proposalDatasetKey);
    return (
      overview?.contract_evaluations.find(
        (ev) => ev.dataset_id === targetDs,
      ) ?? null
    );
  }, [overview?.contract_evaluations, proposalDatasetKey]);

  const handleAddCustomColToProposal = () => {
    const raw = newColNameInput.trim().toLowerCase();
    if (!raw || !/^[a-z_][a-z0-9_]{1,60}$/.test(raw)) {
      setFeedback({
        tone: "danger",
        message:
          "Mã trường bổ sung chỉ được gồm chữ cái thường không dấu, chữ số và dấu gạch dưới (ví dụ: ma_chien_dich).",
      });
      return;
    }
    if (newColRole === "required") {
      setAddedRequiredCols((prev) =>
        prev.includes(raw) ? prev : [...prev, raw],
      );
      setAddedOptionalCols((prev) => prev.filter((c) => c !== raw));
    } else {
      setAddedOptionalCols((prev) =>
        prev.includes(raw) ? prev : [...prev, raw],
      );
      setAddedRequiredCols((prev) => prev.filter((c) => c !== raw));
    }
    setNewColNameInput("");
  };

  const handleCreateProposal = async () => {
    if (!selectedContractEval) {
      return;
    }
    const maxRej = Number.parseFloat(proposalMaxRejInput);
    const maxNull = Number.parseFloat(proposalMaxNullInput);
    if (!Number.isFinite(maxRej) || maxRej < 0 || maxRej > 100) {
      setFeedback({
        tone: "danger",
        message: "Ngưỡng tỷ lệ dòng cách ly tối đa phải từ 0% đến 100%.",
      });
      return;
    }
    if (!Number.isFinite(maxNull) || maxNull < 0 || maxNull > 100) {
      setFeedback({
        tone: "danger",
        message: "Ngưỡng tỷ lệ giá trị rỗng tối đa phải từ 0% đến 100%.",
      });
      return;
    }
    const summaryClean = proposalSummaryInput.trim();
    if (summaryClean.length < 4) {
      setFeedback({
        tone: "danger",
        message: "Vui lòng nhập mô tả thay đổi hợp đồng tối thiểu 4 ký tự.",
      });
      return;
    }

    const baseReq = selectedContractEval.active_contract.required_columns;
    const baseOpt = selectedContractEval.active_contract.allowed_extra_columns;
    const mergedReq = Array.from(new Set([...baseReq, ...addedRequiredCols]));
    const mergedOpt = Array.from(
      new Set(
        [...baseOpt, ...addedOptionalCols].filter(
          (c) => !mergedReq.includes(c),
        ),
      ),
    );

    setIsSubmittingProposal(true);
    setFeedback(null);
    try {
      const created = await createContractProposal({
        dataset_id: selectedContractEval.dataset_id,
        required_columns: mergedReq,
        allowed_extra_columns: mergedOpt,
        max_rejection_rate_pct: maxRej,
        max_null_rate_pct: maxNull,
        change_summary: summaryClean,
      });
      setAddedRequiredCols([]);
      setAddedOptionalCols([]);
      setProposalSummaryInput("");
      await loadWorkspace({ silent: true });
      setFeedback({
        tone: "success",
        message: `Đã tạo đề xuất hợp đồng phiên bản v${created.version_number} (${created.dataset_display_name}) ở trạng thái chờ phê duyệt.`,
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể tạo đề xuất hợp đồng cấu trúc lúc này.",
        ),
      });
    } finally {
      setIsSubmittingProposal(false);
    }
  };

  const handleReviewContract = async (
    contractId: string,
    decision: "APPROVE" | "REJECT",
  ) => {
    const noteClean = contractReviewNote.trim();
    if (noteClean.length < 4) {
      setFeedback({
        tone: "danger",
        message: "Vui lòng nhập ghi chú phê duyệt hợp đồng tối thiểu 4 ký tự.",
      });
      return;
    }
    setIsReviewingContract(true);
    setFeedback(null);
    try {
      const res = await reviewContractProposal(contractId, {
        decision,
        review_note: noteClean,
      });
      setReviewingContractId("");
      setContractReviewNote("");
      window.dispatchEvent(new Event(API_STATUS_REFRESH_EVENT));
      await loadWorkspace({ silent: true });
      setFeedback({
        tone: decision === "APPROVE" ? "success" : "warning",
        message:
          decision === "APPROVE"
            ? `Đã phê duyệt và kích hoạt hợp đồng v${res.version_number} cho ${res.dataset_display_name}.`
            : `Đã từ chối đề xuất hợp đồng v${res.version_number}; giữ nguyên phiên bản đang hiệu lực.`,
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể xử lý phê duyệt hợp đồng lúc này.",
        ),
      });
    } finally {
      setIsReviewingContract(false);
    }
  };

  const handleSaveFreshnessSla = async () => {
    const warnH = Number.parseInt(warnHoursInput, 10);
    const critH = Number.parseInt(critHoursInput, 10);
    if (!Number.isFinite(warnH) || warnH < 1 || warnH > 8760) {
      setFeedback({
        tone: "danger",
        message: "Ngưỡng nhắc nhở độ mới phải từ 1 đến 8.760 giờ.",
      });
      return;
    }
    if (!Number.isFinite(critH) || critH < warnH || critH > 17520) {
      setFeedback({
        tone: "danger",
        message:
          "Ngưỡng quá hạn độ mới phải lớn hơn hoặc bằng ngưỡng nhắc nhở.",
      });
      return;
    }
    setIsSavingSla(true);
    setFeedback(null);
    try {
      await updateFreshnessPolicy({
        freshness_warn_hours: warnH,
        freshness_critical_hours: critH,
        notes: slaNotesInput.trim() || null,
      });
      window.dispatchEvent(new Event(API_STATUS_REFRESH_EVENT));
      await loadWorkspace({ silent: true });
      setFeedback({
        tone: "success",
        message: `Đã cập nhật ngưỡng độ mới dữ liệu: nhắc nhở sau ${warnH} giờ, quá hạn sau ${critH} giờ.`,
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể cập nhật ngưỡng độ mới lúc này.",
        ),
      });
    } finally {
      setIsSavingSla(false);
    }
  };

  const handleGenerateSuggestions = async (useAi: boolean) => {
    setIsGeneratingSuggestions(true);
    setFeedback(null);
    try {
      const created = await generateQualitySuggestions({ use_ai: useAi });
      await loadWorkspace({ silent: true });
      setFeedback({
        tone: "success",
        message: `Đã tạo ${created.length} bản nháp gợi ý chất lượng có dẫn chứng số liệu và đang chờ con người xét duyệt.`,
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể sinh bản nháp gợi ý chất lượng lúc này.",
        ),
      });
    } finally {
      setIsGeneratingSuggestions(false);
    }
  };

  const handleReviewSuggestion = async (
    suggestionId: string,
    decision: "APPROVE" | "DISMISS",
  ) => {
    const noteClean = suggestionReviewNote.trim();
    if (noteClean.length < 4) {
      setFeedback({
        tone: "danger",
        message: "Vui lòng nhập ghi chú xét duyệt tối thiểu 4 ký tự.",
      });
      return;
    }
    setIsReviewingSuggestion(true);
    setFeedback(null);
    try {
      await reviewQualitySuggestion(suggestionId, {
        decision,
        review_note: noteClean,
      });
      setReviewingSuggestionId("");
      setSuggestionReviewNote("");
      await loadWorkspace({ silent: true });
      setFeedback({
        tone: "success",
        message:
          decision === "APPROVE"
            ? "Đã phê duyệt ghi nhận bản nháp gợi ý chất lượng (không tự sửa dữ liệu gốc)."
            : "Đã đánh dấu bỏ qua bản nháp gợi ý.",
      });
    } catch (error) {
      setFeedback({
        tone: "danger",
        message: formatUserFacingError(
          error,
          "Không thể lưu kết quả xét duyệt bản nháp lúc này.",
        ),
      });
    } finally {
      setIsReviewingSuggestion(false);
    }
  };

  if (!canViewDataQuality) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center px-6 py-12 text-center">
          <Lock
            className="h-10 w-10 text-text-muted"
            strokeWidth={1.5}
            aria-hidden="true"
          />
          <h2 className="mt-3 text-base font-semibold text-on-surface">
            Không có quyền truy cập chất lượng dữ liệu
          </h2>
          <p className="mt-1 max-w-md text-sm text-text-secondary">
            Tài khoản hiện tại không được cấp quyền xem hồ sơ chất lượng và hợp
            đồng cấu trúc dữ liệu.
          </p>
          <div className="mt-4">
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-white hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <span>Quay lại Tổng quan</span>
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (status === "loading") {
    return <DataQualitySkeleton />;
  }

  if (status === "error" || !overview) {
    return (
      <Card
        className="border-danger-border bg-danger-bg/60"
        role="alert"
        aria-live="assertive"
      >
        <CardContent className="p-6">
          <div className="flex flex-col gap-4 sm:flex-row sm:items-start">
            <div
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-danger-bg text-danger-text ring-1 ring-danger-border"
              aria-hidden="true"
            >
              <AlertTriangle className="h-5 w-5" strokeWidth={1.75} />
            </div>
            <div className="flex-1 space-y-2">
              <h2 className="text-base font-semibold text-danger-text">
                Không thể tải báo cáo chất lượng dữ liệu
              </h2>
              <p className="text-sm leading-relaxed text-danger-text">
                {errorMessage}
              </p>
              <div className="pt-1">
                <Button
                  variant="primary"
                  size="md"
                  onClick={() => {
                    window.dispatchEvent(new Event(API_STATUS_REFRESH_EVENT));
                    void loadWorkspace();
                  }}
                >
                  <RefreshCw className="h-4 w-4" aria-hidden="true" />
                  <span>Thử lại</span>
                </Button>
              </div>
            </div>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (
    overview.score.status === "INSUFFICIENT_DATA" &&
    overview.bronze_batch_count === 0
  ) {
    return (
      <Card>
        <CardContent className="flex flex-col items-center justify-center px-6 py-12 text-center">
          <Database
            className="h-10 w-10 text-text-muted"
            strokeWidth={1.5}
            aria-hidden="true"
          />
          <h2 className="mt-3 text-base font-semibold text-on-surface">
            Chưa có phiên xử lý dữ liệu nào
          </h2>
          <p className="mt-1 max-w-lg text-sm text-text-secondary">
            Chưa có dữ liệu chất lượng được tạo cho phạm vi nguồn hiện tại. Vui
            lòng nhập hoặc đồng bộ dữ liệu bán hàng trước.
          </p>
          <div className="mt-4">
            <Button
              variant="outline"
              size="md"
              onClick={() => void loadWorkspace()}
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              <span>Kiểm tra lại</span>
            </Button>
          </div>
        </CardContent>
      </Card>
    );
  }

  const operationalDbLabel =
    overview.operational_db_status === "READY"
      ? "Đã kết nối"
      : overview.operational_db_status === "SCHEMA_NOT_READY"
        ? "Chưa sẵn sàng dữ liệu"
        : overview.operational_db_status === "UNAVAILABLE"
          ? "Mất kết nối"
          : "Chưa cấu hình";
  const operationalDbBadgeVariant =
    overview.operational_db_status === "READY"
      ? "success"
      : overview.operational_db_status === "UNAVAILABLE"
        ? "danger"
        : overview.operational_db_status === "SCHEMA_NOT_READY"
          ? "warning"
          : "neutral";

  const slaDisplay = getFreshnessSlaDisplay(overview.freshness.sla_status);
  const compliantCount = overview.contract_evaluations.filter(
    (c) => c.compliance_status === "COMPLIANT",
  ).length;
  const materializedContractCount = overview.contract_evaluations.filter(
    (c) => c.compliance_status !== "NOT_MATERIALIZED",
  ).length;

  return (
    <div className="space-y-5">
      {/* Unified 1-Line Tab & Action Bar */}
      <div className="flex flex-col gap-2.5 rounded-xl border border-border bg-surface p-2 xl:flex-row xl:items-center xl:justify-between">
        <div
          role="tablist"
          aria-label="Phân khu quản trị chất lượng và hợp đồng dữ liệu"
          className="flex items-center gap-1 overflow-x-auto"
        >
          {TAB_ITEMS.map((tab) => {
            const Icon = tab.icon;
            const isSelected = activeTab === tab.key;
            return (
              <button
                key={tab.key}
                type="button"
                role="tab"
                aria-selected={isSelected}
                data-testid={`quality-tab-${tab.key}`}
                onClick={() => handleTabChange(tab.key)}
                className={cn(
                  "inline-flex shrink-0 cursor-pointer items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-semibold transition-colors duration-150 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                  isSelected
                    ? "bg-primary text-white shadow-xs"
                    : "text-text-secondary hover:bg-surface-subtle hover:text-on-surface",
                )}
              >
                <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </div>

        <div className="flex flex-wrap items-center gap-2 px-1 xl:shrink-0 xl:px-0">
          {overview.operational_db_status !== "READY" ? (
            <Badge variant={operationalDbBadgeVariant} className="whitespace-nowrap">
              Sổ đơn hàng: {operationalDbLabel}
            </Badge>
          ) : null}
          <Badge
            variant={slaDisplay.variant}
            data-testid="quality-sla-badge"
            className="whitespace-nowrap"
          >
            {slaDisplay.label}
          </Badge>
          <Badge
            variant={
              compliantCount === materializedContractCount
                ? "success"
                : "danger"
            }
            data-testid="quality-contracts-summary-badge"
            className="whitespace-nowrap"
            title={`Hợp đồng cấu trúc: ${compliantCount}/${materializedContractCount} bảng tuân thủ`}
          >
            Hợp đồng {compliantCount}/{materializedContractCount}
          </Badge>
          {canViewLakehouse ? (
            <Link
              href="/ops?section=lakehouse"
              data-testid="quality-open-lakehouse-link"
              className="inline-flex shrink-0 items-center gap-1.5 whitespace-nowrap rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs font-medium text-on-surface hover:bg-surface-subtle focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              <Layers
                className="h-3.5 w-3.5 text-primary"
                aria-hidden="true"
              />
              <span>Kho dữ liệu</span>
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </Link>
          ) : null}
          <Button
            variant="outline"
            size="sm"
            disabled={isRefreshing}
            onClick={() => {
              window.dispatchEvent(new Event(API_STATUS_REFRESH_EVENT));
              void loadWorkspace({ silent: true });
            }}
          >
            <RefreshCw
              className={cn("h-3.5 w-3.5", isRefreshing && "animate-spin")}
              aria-hidden="true"
            />
            <span>Làm mới</span>
          </Button>
        </div>
      </div>

      {/* Halted Batch Alert (Active Snapshot Preserved!) */}
      {overview.halted_batch_alert ? (
        <Card
          role="alert"
          data-testid="halted-batch-preserved-banner"
          className="border-warning-border bg-warning-bg/75"
        >
          <CardContent className="flex flex-col gap-2 p-4 text-xs text-warning-text">
            <div className="flex items-start gap-2.5">
              <ShieldAlert
                className="mt-0.5 h-5 w-5 shrink-0"
                aria-hidden="true"
              />
              <div className="space-y-1">
                <p className="font-semibold">
                  Đợt kiểm định gần nhất bị chặn an toàn — dữ liệu phân tích đang
                  hoạt động được giữ nguyên
                </p>
                <p className="leading-relaxed">
                  {cleanDisplayCopy(overview.halted_batch_alert.failure_reason)}{" "}
                  (Đợt bị chặn có{" "}
                  {formatNumberVi(
                    overview.halted_batch_alert.rejected_row_count,
                  )}
                  /{formatNumberVi(overview.halted_batch_alert.input_row_count)}{" "}
                  dòng lỗi ·{" "}
                  {formatPctVi(overview.halted_batch_alert.rejection_rate_pct)};
                  các chỉ số bên dưới vẫn tính độc lập trên phiên chụp đang hoạt
                  động để không trộn mẫu số).
                </p>
              </div>
            </div>
          </CardContent>
        </Card>
      ) : null}

      {/* Feedback Banner */}
      {feedback ? (
        <Card
          role="status"
          data-testid="quality-action-feedback"
          className={cn(
            feedback.tone === "success" &&
              "border-success-border bg-success-bg/75",
            feedback.tone === "warning" &&
              "border-warning-border bg-warning-bg/75",
            feedback.tone === "danger" &&
              "border-danger-border bg-danger-bg/75",
          )}
        >
          <CardContent className="flex items-start justify-between gap-3 p-4 text-xs">
            <p
              className={cn(
                "font-medium leading-relaxed",
                feedback.tone === "success" && "text-success-text",
                feedback.tone === "warning" && "text-warning-text",
                feedback.tone === "danger" && "text-danger-text",
              )}
            >
              {feedback.message}
            </p>
            <button
              type="button"
              onClick={() => setFeedback(null)}
              className="shrink-0 rounded px-2 py-0.5 font-medium text-text-secondary hover:bg-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            >
              Đóng
            </button>
          </CardContent>
        </Card>
      ) : null}

      {/* 4 Top Quality KPIs */}
      <section aria-label="Tổng hợp chỉ số chất lượng cùng phiên dữ liệu">
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <KpiCard
            title="Điểm chất lượng tổng hợp"
            value={formatPctVi(overview.score.overall_score_pct)}
            subtitle={
              overview.active_snapshot_version
                ? `Tính theo 4 tiêu chí trên Phiên bản #${overview.active_snapshot_version}`
                : "Tính theo công thức 4 tiêu chí cùng đợt xử lý"
            }
            icon={ShieldCheck}
            emphasis="hero"
            accent="primary"
          />
          <KpiCard
            title="Bản ghi hợp lệ (cùng đợt)"
            value={formatNumberVi(overview.same_batch_valid_rows)}
            subtitle={`Trên ${formatNumberVi(overview.same_batch_input_rows)} dòng đầu vào (${formatPctVi(overview.same_batch_pass_rate_pct)})`}
            icon={FileCheck2}
            accent="secondary"
          />
          <KpiCard
            title="Bản ghi lỗi / cách ly"
            value={formatNumberVi(overview.same_batch_rejected_rows)}
            subtitle={`Tỷ lệ loại: ${formatPctVi(overview.same_batch_rejection_rate_pct)} (tách riêng đối soát)`}
            icon={FileWarning}
            accent="amber"
          />
          <KpiCard
            title="Độ trễ phiên chụp hiện hành"
            value={
              overview.freshness.snapshot_age_hours !== null
                ? `${overview.freshness.snapshot_age_hours.toLocaleString("vi-VN", { maximumFractionDigits: 1 })} giờ`
                : "—"
            }
            subtitle={`Ngưỡng nhắc: ${overview.freshness.freshness_warn_hours}h · Quá hạn: ${overview.freshness.freshness_critical_hours}h`}
            icon={Clock}
            accent="primary"
          />
        </div>
      </section>

      {/* TAB 1: OVERVIEW & FORMULA SCORE */}
      {activeTab === "overview" ? (
        <div className="space-y-6">
          <Card data-testid="quality-formula-card">
            <CardHeader className="pb-3">
              <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
                <div>
                  <CardTitle>
                    Bảng giải trình công thức điểm chất lượng đa chiều
                  </CardTitle>
                  <CardDescription>
                    Công thức: {overview.score.formula_text}
                  </CardDescription>
                </div>
                <Badge variant={overview.quality_gate_passed ? "success" : "danger"}>
                  {overview.quality_gate_passed
                    ? "Đạt cổng kiểm định"
                    : "Chưa đạt cổng kiểm định"}
                </Badge>
              </div>
            </CardHeader>

            <CardContent className="space-y-4">
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                {overview.score.dimensions.map((dim) => (
                  <div
                    key={dim.dimension_id}
                    className="rounded-xl border border-border bg-neutral/50 p-4 space-y-2"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-semibold text-on-surface">
                        {dim.display_name}
                      </span>
                      <Badge variant="default">
                        Trọng số {Math.round(dim.weight * 100)}%
                      </Badge>
                    </div>
                    <div className="flex items-baseline justify-between gap-2 tabular-nums">
                      <span className="text-xl font-bold text-on-surface">
                        {formatPctVi(dim.score_pct)}
                      </span>
                      <span className="text-xs text-text-secondary">
                        Tử số {formatNumberVi(dim.numerator)} / Mẫu số{" "}
                        {formatNumberVi(dim.denominator)}
                      </span>
                    </div>
                    <p className="text-xs text-on-surface">
                      {dim.formula_label}
                    </p>
                    <p className="text-[11px] text-text-muted">
                      {dim.scope_note}
                    </p>
                  </div>
                ))}
              </div>

              {Object.keys(overview.error_breakdown).length > 0 ? (
                <div className="rounded-lg border border-warning-border bg-warning-bg p-3.5">
                  <p className="text-xs font-semibold text-warning-text">
                    Thống kê lỗi phát hiện trong cùng đợt:
                  </p>
                  <div className="mt-2 flex flex-wrap gap-2">
                    {Object.entries(overview.error_breakdown).map(
                      ([code, count]) => (
                        <Badge key={code} variant="warning">
                          <span>{mapErrorCodeToLabel(code)}</span>:{" "}
                          <span className="tabular-nums">
                            {formatNumberVi(count)}
                          </span>
                        </Badge>
                      ),
                    )}
                  </div>
                </div>
              ) : null}

              {overview.assumptions_applied.length > 0 ? (
                <div className="rounded-lg border border-border bg-surface p-3.5">
                  <p className="text-xs font-semibold text-on-surface">
                    Quy tắc kiểm tra nghiệp vụ đang áp dụng:
                  </p>
                  <ul className="mt-2 list-disc space-y-1 pl-4 text-xs text-text-secondary">
                    {overview.assumptions_applied.map((item) => (
                      <li key={item}>{sanitizeBusinessNote(item)}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </CardContent>
          </Card>

          {/* Quarantined Rejected Records Preview */}
          <Card>
            <CardHeader>
              <CardTitle>Dòng dữ liệu chưa hợp lệ (vùng cách ly)</CardTitle>
              <CardDescription>
                Các dòng chưa đạt chuẩn được tách riêng kèm nguyên nhân để đối
                soát, không bao giờ xóa âm thầm
              </CardDescription>
            </CardHeader>
            <CardContent>
              {overview.rejected_records_preview.length === 0 ? (
                <div className="flex flex-col items-center justify-center rounded-lg border border-dashed border-border bg-neutral px-4 py-8 text-center">
                  <CheckCircle2
                    className="h-8 w-8 text-secondary"
                    strokeWidth={1.75}
                    aria-hidden="true"
                  />
                  <p className="mt-2 text-sm font-medium text-on-surface">
                    Không có dòng dữ liệu lỗi trong phiên đang hoạt động
                  </p>
                  <p className="mt-1 text-xs text-text-muted">
                    Toàn bộ {formatNumberVi(overview.same_batch_valid_rows)}{" "}
                    dòng giao dịch hợp lệ đã được đưa vào báo cáo.
                  </p>
                </div>
              ) : (
                <div className="overflow-x-auto rounded-lg border border-border">
                  <table className="w-full min-w-[640px] border-collapse text-left text-xs">
                    <thead className="bg-neutral font-semibold text-text-secondary">
                      <tr className="border-b border-border">
                        <th scope="col" className="px-3 py-2.5 text-right">
                          Dòng
                        </th>
                        <th scope="col" className="px-3 py-2.5">
                          Loại lỗi
                        </th>
                        <th scope="col" className="px-3 py-2.5">
                          Chi tiết
                        </th>
                        <th scope="col" className="px-3 py-2.5">
                          Mã đơn hàng
                        </th>
                        <th scope="col" className="px-3 py-2.5">
                          Mã mặt hàng
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border bg-surface">
                      {overview.rejected_records_preview.map((rec) => (
                        <tr key={`${rec.row_number}-${rec.error_code}`}>
                          <td className="px-3 py-2.5 text-right font-mono text-text-secondary tabular-nums">
                            {rec.row_number}
                          </td>
                          <td className="px-3 py-2.5">
                            <Badge variant="danger">
                              {mapErrorCodeToLabel(rec.error_code)}
                            </Badge>
                          </td>
                          <td className="px-3 py-2.5 text-on-surface">
                            {sanitizeBusinessNote(rec.error_reason)}
                          </td>
                          <td className="px-3 py-2.5 font-mono text-text-secondary">
                            {rec.raw_order_id ?? "—"}
                          </td>
                          <td className="px-3 py-2.5 font-mono text-text-secondary">
                            {rec.raw_product_id ?? "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* TAB 2: COLUMN PROFILING & OUTLIER PRESERVATION */}
      {activeTab === "profiling" ? (
        <Card data-testid="quality-profiling-panel">
          <CardHeader className="flex flex-col gap-3 pb-3 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle>Hồ sơ phân phối trường dữ liệu &amp; điểm ngoại lai</CardTitle>
              <CardDescription>
                Đo tỷ lệ rỗng, giá trị riêng biệt, khoảng cực trị, phân vị và
                phân phối tần suất trực tiếp trên phiên chụp hiện hành
              </CardDescription>
            </div>
            <div className="relative w-full sm:w-80">
              <select
                aria-label="Chọn bảng dữ liệu để phân tích phân phối cột"
                value={selectedProfileKey}
                disabled={isProfilingLoading}
                onChange={(ev) => {
                  void handleSelectProfileDataset(
                    ev.target.value as ProfileDatasetFilterKey,
                  );
                }}
                className="h-10 w-full appearance-none rounded-lg border border-border bg-surface pl-3 pr-8 text-xs font-medium text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                {PROFILE_DATASET_OPTIONS.map((opt) => (
                  <option key={opt.key} value={opt.key}>
                    {opt.label}
                  </option>
                ))}
              </select>
              <ChevronDown
                className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                aria-hidden="true"
              />
            </div>
          </CardHeader>

          <CardContent className="space-y-4">
            {profileData ? (
              <>
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-primary-soft/25 p-3 text-xs">
                  <span className="font-medium text-on-surface">
                    {profileData.outliers_preserved_note}
                  </span>
                  <div className="flex flex-wrap items-center gap-2 tabular-nums">
                    <Badge variant="default">
                      Tổng {formatNumberVi(profileData.total_rows)} dòng
                    </Badge>
                    <Badge
                      variant={
                        profileData.business_key_duplicate_rows === 0
                          ? "success"
                          : "danger"
                      }
                    >
                      Trùng khóa chính:{" "}
                      {formatNumberVi(profileData.business_key_duplicate_rows)}
                    </Badge>
                  </div>
                </div>

                {profileData.columns.length === 0 ? (
                  <p className="py-6 text-center text-sm text-text-secondary">
                    Bảng dữ liệu này chưa có dòng nào được xuất bản trong phiên chụp hiện tại.
                  </p>
                ) : (
                  <div className="overflow-x-auto rounded-lg border border-border">
                    <table className="w-full min-w-[820px] border-collapse text-left text-xs">
                      <thead className="bg-neutral text-text-secondary">
                        <tr className="border-b border-border">
                          <th className="px-3 py-2.5 font-semibold">
                            Trường thông tin
                          </th>
                          <th className="px-3 py-2.5 text-right font-semibold">
                            Tỷ lệ rỗng
                          </th>
                          <th className="px-3 py-2.5 text-right font-semibold">
                            Riêng biệt / Trùng
                          </th>
                          <th className="px-3 py-2.5 font-semibold">
                            Khoảng giá trị &amp; phân vị
                          </th>
                          <th className="px-3 py-2.5 font-semibold">
                            Điểm ngoại lai
                          </th>
                          <th className="px-3 py-2.5 font-semibold">
                            Phân phối giá trị
                          </th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border bg-surface">
                        {profileData.columns.map((col: ColumnProfileItem) => (
                          <tr key={col.column_name}>
                            <td className="px-3 py-3 align-top">
                              <p className="font-semibold text-on-surface">
                                {col.display_name}
                              </p>
                              <p className="mt-0.5 text-[11px] text-text-muted">
                                {col.friendly_type}
                                {col.required_by_contract ? " · Bắt buộc" : ""}
                              </p>
                            </td>

                            <td className="px-3 py-3 text-right align-top tabular-nums">
                              <span
                                className={cn(
                                  "font-semibold",
                                  col.null_count > 0
                                    ? "text-warning-text"
                                    : "text-success-text",
                                )}
                              >
                                {formatPctVi(col.null_rate_pct)}
                              </span>
                              <p className="text-[11px] text-text-muted">
                                {formatNumberVi(col.null_count)} rỗng
                              </p>
                            </td>

                            <td className="px-3 py-3 text-right align-top tabular-nums">
                              <p className="font-medium text-on-surface">
                                {formatNumberVi(col.distinct_count)} riêng biệt
                              </p>
                              <p className="text-[11px] text-text-muted">
                                Lặp lại: {formatNumberVi(col.duplicate_count)} (
                                {formatPctVi(col.duplicate_rate_pct, 1)})
                              </p>
                            </td>

                            <td className="px-3 py-3 align-top tabular-nums">
                              {col.min_display && col.max_display ? (
                                <div className="space-y-0.5">
                                  <p className="text-on-surface">
                                    Nhỏ nhất: <strong>{col.min_display}</strong>{" "}
                                    · Lớn nhất:{" "}
                                    <strong>{col.max_display}</strong>
                                  </p>
                                  {col.median_display ? (
                                    <p className="text-[11px] text-text-muted">
                                      Trung vị: {col.median_display} · Mức 95%:{" "}
                                      {col.p95_display ?? "—"}
                                    </p>
                                  ) : null}
                                </div>
                              ) : (
                                <span className="text-text-muted">
                                  Định danh nội bộ
                                </span>
                              )}
                            </td>

                            <td className="px-3 py-3 align-top">
                              {col.outlier_count > 0 ? (
                                <Badge
                                  variant="warning"
                                  data-testid={`outlier-badge-${col.column_name}`}
                                  className="max-w-full whitespace-normal"
                                >
                                  {formatNumberVi(col.outlier_count)} điểm (đã
                                  giữ nguyên)
                                </Badge>
                              ) : (
                                <Badge variant="neutral">0 điểm</Badge>
                              )}
                            </td>

                            <td className="px-3 py-3 align-top">
                              <div className="space-y-1 min-w-[180px]">
                                {col.buckets.slice(0, 3).map((b) => (
                                  <div key={b.label} className="space-y-0.5">
                                    <div className="flex items-center justify-between gap-2 text-[11px]">
                                      <span className="truncate max-w-[130px] text-text-secondary">
                                        {b.label}
                                      </span>
                                      <span className="shrink-0 font-medium text-on-surface tabular-nums">
                                        {formatPctVi(b.share_pct, 1)}
                                      </span>
                                    </div>
                                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-neutral">
                                      <div
                                        className="h-full rounded-full bg-primary"
                                        style={{
                                          width: `${Math.min(100, Math.max(4, b.share_pct))}%`,
                                        }}
                                      />
                                    </div>
                                  </div>
                                ))}
                              </div>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </>
            ) : null}
          </CardContent>
        </Card>
      ) : null}

      {/* TAB 3: DATA CONTRACTS & SCHEMA APPROVAL WORKFLOW */}
      {activeTab === "contracts" ? (
        <div className="space-y-4" data-testid="quality-contracts-panel">
          <Card>
            <CardHeader className="pb-3">
              <CardTitle>Trạng thái tuân thủ hợp đồng dữ liệu hiện hành</CardTitle>
              <CardDescription>
                Khi phát hiện thiếu trường bắt buộc, xuất hiện trường lạ chưa phê
                duyệt hoặc tỷ lệ lỗi vượt ngưỡng hợp đồng, hệ thống chặn ghi đè
                và giữ nguyên phiên chụp đang hoạt động
              </CardDescription>
            </CardHeader>
            <CardContent className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              {overview.contract_evaluations.map((ev) => {
                const compDisp = getContractComplianceDisplay(
                  ev.compliance_status,
                );
                return (
                  <div
                    key={ev.dataset_id}
                    data-testid={`contract-eval-${ev.dataset_id}`}
                    className="rounded-xl border border-border bg-neutral/40 p-4 space-y-2.5"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="text-sm font-semibold text-on-surface">
                          {ev.dataset_display_name}
                        </h3>
                        <p className="text-[11px] text-text-muted tabular-nums">
                          Phiên bản hiệu lực: v
                          {ev.active_contract.version_number} · Tối đa{" "}
                          {formatPctVi(
                            ev.active_contract.max_rejection_rate_pct,
                            1,
                          )}{" "}
                          loại · Tối đa{" "}
                          {formatPctVi(ev.active_contract.max_null_rate_pct, 1)}{" "}
                          rỗng
                        </p>
                      </div>
                      <Badge variant={compDisp.variant}>{compDisp.label}</Badge>
                    </div>

                    <div className="flex flex-wrap gap-1">
                      {ev.active_contract.required_column_labels.map((lbl) => (
                        <Badge
                          key={lbl}
                          variant="default"
                          className="max-w-full whitespace-normal"
                        >
                          {lbl}
                        </Badge>
                      ))}
                      {ev.active_contract.allowed_extra_column_labels.map(
                        (lbl) => (
                          <Badge
                            key={lbl}
                            variant="neutral"
                            className="max-w-full whitespace-normal"
                          >
                            Tùy chọn: {lbl}
                          </Badge>
                        ),
                      )}
                    </div>

                    {ev.missing_required_columns.length > 0 ||
                    ev.unapproved_extra_columns.length > 0 ? (
                      <div className="rounded-lg border border-danger-border bg-danger-bg/70 p-2.5 text-xs text-danger-text space-y-1">
                        {ev.missing_required_columns.length > 0 ? (
                          <p>
                            Thiếu trường bắt buộc:{" "}
                            <strong>
                              {ev.missing_required_columns
                                .map((c) => mapFieldNameToLabel(c))
                                .join(", ")}
                            </strong>
                          </p>
                        ) : null}
                        {ev.unapproved_extra_columns.length > 0 ? (
                          <p>
                            Trường mới chưa phê duyệt:{" "}
                            <strong>
                              {ev.unapproved_extra_columns
                                .map((c) => mapFieldNameToLabel(c))
                                .join(", ")}
                            </strong>
                          </p>
                        ) : null}
                      </div>
                    ) : null}
                  </div>
                );
              })}
            </CardContent>
          </Card>

          {/* Create Contract Proposal Form (Admin / Global Manager) */}
          {canManageDataQuality ? (
            <Card>
              <CardHeader className="pb-3">
                <CardTitle>
                  Đề xuất phiên bản hợp đồng cấu trúc &amp; ngưỡng kiểm định mới
                </CardTitle>
                <CardDescription>
                  Mọi thay đổi cấu trúc trường hoặc ngưỡng chất lượng đều tạo bản
                  đề xuất chờ phê duyệt có lưu vết người đề xuất và người duyệt
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  <div>
                    <label
                      htmlFor="proposal-dataset-select"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Bảng dữ liệu áp dụng
                    </label>
                    <div className="relative">
                      <select
                        id="proposal-dataset-select"
                        value={proposalDatasetKey}
                        onChange={(ev) => {
                          setProposalDatasetKey(
                            ev.target.value as ProfileDatasetFilterKey,
                          );
                          setAddedRequiredCols([]);
                          setAddedOptionalCols([]);
                        }}
                        className="h-9 w-full appearance-none rounded-lg border border-border bg-surface pl-3 pr-8 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        {PROFILE_DATASET_OPTIONS.map((opt) => (
                          <option key={opt.key} value={opt.key}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                      <ChevronDown
                        className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                        aria-hidden="true"
                      />
                    </div>
                  </div>

                  <div>
                    <label
                      htmlFor="proposal-max-rej"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Ngưỡng dòng cách ly tối đa (%)
                    </label>
                    <input
                      id="proposal-max-rej"
                      type="number"
                      min={0}
                      max={100}
                      step="0.5"
                      value={proposalMaxRejInput}
                      onChange={(ev) => setProposalMaxRejInput(ev.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>

                  <div>
                    <label
                      htmlFor="proposal-max-null"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Ngưỡng giá trị rỗng tối đa (%)
                    </label>
                    <input
                      id="proposal-max-null"
                      type="number"
                      min={0}
                      max={100}
                      step="0.5"
                      value={proposalMaxNullInput}
                      onChange={(ev) =>
                        setProposalMaxNullInput(ev.target.value)
                      }
                      className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 md:grid-cols-12">
                  <div className="md:col-span-5">
                    <label
                      htmlFor="proposal-new-col"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Thêm trường mở rộng vào hợp đồng (nếu có)
                    </label>
                    <input
                      id="proposal-new-col"
                      type="text"
                      value={newColNameInput}
                      onChange={(ev) => setNewColNameInput(ev.target.value)}
                      placeholder="Ví dụ: ma_chien_dich"
                      className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>
                  <div className="md:col-span-4">
                    <label
                      htmlFor="proposal-new-col-role"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Loại ràng buộc trường mới
                    </label>
                    <div className="relative">
                      <select
                        id="proposal-new-col-role"
                        value={newColRole}
                        onChange={(ev) =>
                          setNewColRole(
                            ev.target.value as "required" | "optional",
                          )
                        }
                        className="h-9 w-full appearance-none rounded-lg border border-border bg-surface pl-3 pr-8 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                      >
                        <option value="optional">Trường tùy chọn cho phép</option>
                        <option value="required">Trường bắt buộc phải có</option>
                      </select>
                      <ChevronDown
                        className="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-text-muted"
                        aria-hidden="true"
                      />
                    </div>
                  </div>
                  <div className="flex items-end md:col-span-3">
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      className="h-9 w-full"
                      onClick={handleAddCustomColToProposal}
                    >
                      <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                      <span>Đưa vào đề xuất</span>
                    </Button>
                  </div>
                </div>

                {(addedRequiredCols.length > 0 ||
                  addedOptionalCols.length > 0) ? (
                  <div className="flex flex-wrap gap-1.5 text-xs">
                    {addedRequiredCols.map((c) => (
                      <Badge key={c} variant="warning">
                        + Bắt buộc: {c}
                      </Badge>
                    ))}
                    {addedOptionalCols.map((c) => (
                      <Badge key={c} variant="default">
                        + Tùy chọn: {c}
                      </Badge>
                    ))}
                  </div>
                ) : null}

                <div>
                  <label
                    htmlFor="proposal-change-summary"
                    className="mb-1 block text-xs font-medium text-text-secondary"
                  >
                    Lý do &amp; tóm tắt thay đổi hợp đồng (bắt buộc)
                  </label>
                  <input
                    id="proposal-change-summary"
                    type="text"
                    value={proposalSummaryInput}
                    onChange={(ev) => setProposalSummaryInput(ev.target.value)}
                    placeholder="Ví dụ: Siết ngưỡng tỷ lệ lỗi tối đa xuống 10% và cho phép trường mã chiến dịch"
                    className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>

                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  disabled={isSubmittingProposal}
                  data-testid="submit-contract-proposal-btn"
                  onClick={() => void handleCreateProposal()}
                >
                  <span>
                    {isSubmittingProposal
                      ? "Đang gửi đề xuất..."
                      : "Gửi đề xuất phiên bản hợp đồng mới"}
                  </span>
                </Button>
              </CardContent>
            </Card>
          ) : null}

          {/* Contract Version History & Approval Queue */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle>Lịch sử phiên bản &amp; phê duyệt hợp đồng</CardTitle>
            </CardHeader>
            <CardContent className="space-y-3">
              <div className="overflow-x-auto rounded-lg border border-border">
                <table className="w-full min-w-[740px] border-collapse text-left text-xs">
                  <thead className="bg-neutral text-text-secondary">
                    <tr className="border-b border-border">
                      <th className="px-3 py-2.5 font-semibold">Bảng &amp; Phiên bản</th>
                      <th className="px-3 py-2.5 font-semibold">Trạng thái</th>
                      <th className="px-3 py-2.5 font-semibold">Ngưỡng kiểm định</th>
                      <th className="px-3 py-2.5 font-semibold">Nội dung thay đổi</th>
                      <th className="px-3 py-2.5 text-right font-semibold">
                        Xét duyệt
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-surface">
                    {overview.contract_history.map((item) => {
                      const stDisp = getContractStatusDisplay(item.status);
                      return (
                        <tr
                          key={item.contract_id}
                          data-testid={`contract-history-row-${item.contract_id}`}
                        >
                          <td className="px-3 py-2.5 align-top">
                            <p className="font-semibold text-on-surface">
                              {item.dataset_display_name} · v
                              {item.version_number}
                            </p>
                            <p className="text-[11px] text-text-muted tabular-nums">
                              {formatDateTimeVi(item.created_at)}
                            </p>
                          </td>
                          <td className="px-3 py-2.5 align-top">
                            <Badge variant={stDisp.variant}>{stDisp.label}</Badge>
                          </td>
                          <td className="px-3 py-2.5 align-top tabular-nums text-text-secondary">
                            Loại ≤ {formatPctVi(item.max_rejection_rate_pct, 1)}{" "}
                            · Rỗng ≤ {formatPctVi(item.max_null_rate_pct, 1)}
                          </td>
                          <td className="px-3 py-2.5 align-top">
                            <p className="text-on-surface">
                              {cleanDisplayCopy(item.change_summary)}
                            </p>
                            {item.review_note ? (
                              <p className="mt-0.5 text-[11px] text-text-muted">
                                Phản hồi duyệt:{" "}
                                {cleanDisplayCopy(item.review_note)} (
                                {item.reviewed_by_username ?? "Hệ thống"})
                              </p>
                            ) : null}
                          </td>
                          <td className="px-3 py-2.5 text-right align-top">
                            {canManageDataQuality &&
                            item.status === "PROPOSED" ? (
                              <Button
                                type="button"
                                variant="primary"
                                size="sm"
                                data-testid={`open-review-contract-${item.contract_id}`}
                                onClick={() => {
                                  setReviewingContractId(item.contract_id);
                                  setContractReviewNote("");
                                }}
                              >
                                <span>Xét duyệt</span>
                              </Button>
                            ) : (
                              <span className="text-text-muted">—</span>
                            )}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>

              {canManageDataQuality && reviewingContractId ? (
                <div
                  className="rounded-xl border border-primary bg-primary-soft/30 p-4 space-y-3"
                  data-testid="review-contract-dialog"
                >
                  <p
                    className="text-xs font-semibold text-on-surface"
                    title={`Mã đề xuất: ${reviewingContractId}`}
                  >
                    Phê duyệt hoặc từ chối đề xuất hợp đồng đang chọn
                  </p>
                  <input
                    id="contract-review-note-input"
                    type="text"
                    value={contractReviewNote}
                    onChange={(ev) => setContractReviewNote(ev.target.value)}
                    placeholder="Nhập lý do phê duyệt hoặc từ chối (tối thiểu 4 ký tự)..."
                    className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                  <div className="flex flex-wrap gap-2">
                    <Button
                      type="button"
                      variant="primary"
                      size="sm"
                      disabled={isReviewingContract}
                      data-testid="approve-contract-btn"
                      onClick={() =>
                        void handleReviewContract(
                          reviewingContractId,
                          "APPROVE",
                        )
                      }
                    >
                      <span>Phê duyệt áp dụng</span>
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={isReviewingContract}
                      data-testid="reject-contract-btn"
                      onClick={() =>
                        void handleReviewContract(reviewingContractId, "REJECT")
                      }
                    >
                      <span>Từ chối đề xuất</span>
                    </Button>
                    <Button
                      type="button"
                      variant="outline"
                      size="sm"
                      disabled={isReviewingContract}
                      onClick={() => {
                        setReviewingContractId("");
                        setContractReviewNote("");
                      }}
                    >
                      <span>Đóng</span>
                    </Button>
                  </div>
                </div>
              ) : null}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* TAB 4: FRESHNESS SLA & IMPACT DEPENDENCIES */}
      {activeTab === "freshness" ? (
        <div className="space-y-4" data-testid="quality-freshness-panel">
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <Card className="lg:col-span-7">
              <CardHeader className="pb-3">
                <CardTitle>
                  Ý nghĩa rạch ròi từng mốc thời gian dữ liệu
                </CardTitle>
                <CardDescription>
                  Tách biệt rõ ngày giao dịch kinh doanh, thời điểm xuất bản
                  phiên chụp, thời điểm đồng bộ nguồn và thời điểm kiểm tra hiện
                  tại
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3 text-xs">
                <div className="rounded-lg border border-border bg-neutral/50 p-3">
                  <p className="font-semibold text-on-surface">
                    {overview.freshness.sla_explanation}
                  </p>
                </div>

                <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2">
                  <div className="rounded-lg border border-border p-3">
                    <p className="text-text-muted">
                      1. Xuất bản phiên chụp phân tích
                    </p>
                    <p className="mt-1 font-semibold text-on-surface tabular-nums">
                      {overview.freshness.snapshot_published_at
                        ? formatDateTimeVi(
                            overview.freshness.snapshot_published_at,
                          )
                        : "Chưa xuất bản"}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border p-3">
                    <p className="text-text-muted">
                      2. Hoàn tất kiểm định chất lượng
                    </p>
                    <p className="mt-1 font-semibold text-on-surface tabular-nums">
                      {overview.freshness.quality_checked_at
                        ? formatDateTimeVi(overview.freshness.quality_checked_at)
                        : "Theo phiên chụp"}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border p-3">
                    <p className="text-text-muted">
                      3. Ngày hóa đơn mới nhất trong kỳ
                    </p>
                    <p className="mt-1 font-semibold text-on-surface tabular-nums">
                      {overview.freshness.latest_business_date
                        ? formatDateVi(overview.freshness.latest_business_date)
                        : "Chưa xác định"}
                    </p>
                  </div>
                  <div className="rounded-lg border border-border p-3">
                    <p className="text-text-muted">
                      4. Đồng bộ kết nối ngoài &amp; lịch nền
                    </p>
                    <p className="mt-1 font-semibold text-on-surface tabular-nums">
                      {overview.freshness.last_source_sync_at
                        ? formatDateTimeVi(
                            overview.freshness.last_source_sync_at,
                          )
                        : "Chưa có lượt đồng bộ ngoài"}
                    </p>
                    <p className="mt-0.5 text-[11px] text-text-muted">
                      {overview.freshness.sync_schedule_interval_minutes
                        ? `Đang bật lịch mỗi ${overview.freshness.sync_schedule_interval_minutes} phút`
                        : "Chưa đặt lịch định kỳ"}
                    </p>
                  </div>
                </div>
              </CardContent>
            </Card>

            <Card className="lg:col-span-5">
              <CardHeader className="pb-3">
                <CardTitle>Cấu hình ngưỡng độ mới dữ liệu (giờ)</CardTitle>
                <CardDescription>
                  Thiết lập mốc nhắc nhở và mốc quá hạn tính từ thời điểm xuất
                  bản phiên chụp đang hoạt động
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <div className="grid grid-cols-2 gap-3">
                  <div>
                    <label
                      htmlFor="sla-warn-hours"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Ngưỡng nhắc nhở (giờ)
                    </label>
                    <input
                      id="sla-warn-hours"
                      type="number"
                      min={1}
                      max={8760}
                      disabled={!canManageDataQuality || isSavingSla}
                      value={warnHoursInput}
                      onChange={(ev) => setWarnHoursInput(ev.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface disabled:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>
                  <div>
                    <label
                      htmlFor="sla-crit-hours"
                      className="mb-1 block text-xs font-medium text-text-secondary"
                    >
                      Ngưỡng quá hạn (giờ)
                    </label>
                    <input
                      id="sla-crit-hours"
                      type="number"
                      min={1}
                      max={17520}
                      disabled={!canManageDataQuality || isSavingSla}
                      value={critHoursInput}
                      onChange={(ev) => setCritHoursInput(ev.target.value)}
                      className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-sm text-on-surface disabled:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                    />
                  </div>
                </div>

                <div>
                  <label
                    htmlFor="sla-notes-input"
                    className="mb-1 block text-xs font-medium text-text-secondary"
                  >
                    Ghi chú vận hành
                  </label>
                  <input
                    id="sla-notes-input"
                    type="text"
                    disabled={!canManageDataQuality || isSavingSla}
                    value={slaNotesInput}
                    onChange={(ev) => setSlaNotesInput(ev.target.value)}
                    placeholder="Ví dụ: Cập nhật bán hàng mỗi cuối ca tối"
                    className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface disabled:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />
                </div>

                {canManageDataQuality ? (
                  <Button
                    type="button"
                    variant="primary"
                    size="sm"
                    disabled={isSavingSla}
                    data-testid="save-freshness-sla-btn"
                    onClick={() => void handleSaveFreshnessSla()}
                  >
                    <span>
                      {isSavingSla ? "Đang lưu..." : "Lưu ngưỡng độ mới"}
                    </span>
                  </Button>
                ) : null}
              </CardContent>
            </Card>
          </div>

          {/* Downstream Impact Dependencies */}
          <Card>
            <CardHeader className="pb-3">
              <CardTitle>
                Phân tích tác động phụ thuộc tới các phân hệ khai thác
              </CardTitle>
              <CardDescription>
                Đánh giá tức thời phân hệ nào bị ảnh hưởng khi dữ liệu quá hạn
                độ mới, lệch hợp đồng cấu trúc hoặc đổi phiên chụp
              </CardDescription>
            </CardHeader>
            <CardContent className="grid grid-cols-1 gap-3 md:grid-cols-2">
              {overview.impact_dependencies.map((imp) => (
                <div
                  key={imp.consumer_id}
                  data-testid={`impact-card-${imp.consumer_id}`}
                  className="flex flex-col justify-between rounded-xl border border-border bg-neutral/40 p-4 space-y-3"
                >
                  <div className="space-y-1.5">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <h3 className="text-sm font-semibold text-on-surface">
                        {imp.consumer_name}
                      </h3>
                      <Badge
                        variant={getImpactReadinessVariant(
                          imp.readiness_status,
                        )}
                      >
                        {imp.status_label}
                      </Badge>
                    </div>
                    <p className="text-xs leading-relaxed text-text-secondary">
                      {cleanDisplayCopy(imp.impact_explanation)}
                    </p>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2.5 text-xs">
                    <span className="text-text-muted">
                      Phụ thuộc: {imp.depends_on_datasets.join(", ")}
                    </span>
                    <Link
                      href={imp.target_href}
                      className="inline-flex items-center gap-1 font-medium text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary rounded"
                    >
                      <span>Mở phân hệ</span>
                      <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                    </Link>
                  </div>
                </div>
              ))}
            </CardContent>
          </Card>
        </div>
      ) : null}

      {/* TAB 5: GROUNDED QUALITY SUGGESTION DRAFTS */}
      {activeTab === "suggestions" ? (
        <Card data-testid="quality-suggestions-panel">
          <CardHeader className="flex flex-col gap-3 pb-3 sm:flex-row sm:items-start sm:justify-between">
            <div>
              <CardTitle>
                Bản nháp gợi ý cải thiện chất lượng có dẫn chứng &amp; chờ duyệt
              </CardTitle>
              <CardDescription>
                Mọi gợi ý đều trích dẫn số liệu kiểm định thực tế và chỉ mang
                tính bản nháp chờ con người xét duyệt; tuyệt đối không tự động
                chỉnh sửa tệp gốc
              </CardDescription>
            </div>
            {canManageDataQuality ? (
              <div className="flex flex-wrap gap-2">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={isGeneratingSuggestions}
                  data-testid="generate-deterministic-suggestions-btn"
                  onClick={() => void handleGenerateSuggestions(false)}
                >
                  <Activity className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Tạo nháp từ quy tắc số học</span>
                </Button>
                <Button
                  type="button"
                  variant="primary"
                  size="sm"
                  disabled={isGeneratingSuggestions}
                  data-testid="generate-ai-suggestions-btn"
                  onClick={() => void handleGenerateSuggestions(true)}
                >
                  <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Tạo nháp diễn giải tham khảo</span>
                </Button>
              </div>
            ) : null}
          </CardHeader>

          <CardContent className="space-y-3">
            {overview.suggestions.length === 0 ? (
              <div className="rounded-lg border border-dashed border-border bg-neutral px-4 py-8 text-center text-xs text-text-secondary">
                Chưa có bản nháp gợi ý chất lượng nào được lưu. Quản trị viên có
                thể nhấn nút tạo nháp ở góc phải trên để tổng hợp phát hiện từ
                phiên dữ liệu hiện tại.
              </div>
            ) : (
              <div className="space-y-3">
                {overview.suggestions.map((sug) => {
                  const stDisp = getSuggestionStatusDisplay(sug.status);
                  return (
                    <div
                      key={sug.suggestion_id}
                      data-testid={`suggestion-card-${sug.suggestion_id}`}
                      className="rounded-xl border border-border bg-neutral/35 p-4 space-y-2.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-2">
                          <Badge variant={stDisp.variant}>{stDisp.label}</Badge>
                          <Badge variant="default">
                            {sug.source_type === "AI_GROUNDED_DRAFT"
                              ? "Diễn giải tham khảo chờ xác minh"
                              : "Chẩn đoán số học tất định"}
                          </Badge>
                          <span className="text-xs text-text-muted">
                            {sug.target_dataset_name}
                          </span>
                        </div>
                        <span className="text-[11px] text-text-muted tabular-nums">
                          {formatDateTimeVi(sug.created_at)}
                        </span>
                      </div>

                      <h3 className="text-sm font-semibold text-on-surface">
                        {cleanDisplayCopy(sug.title)}
                      </h3>
                      <p className="text-xs text-text-secondary">
                        <strong>Dẫn chứng số liệu:</strong>{" "}
                        {cleanDisplayCopy(sug.evidence_summary)}
                      </p>
                      <p className="text-xs text-on-surface">
                        <strong>Hành động đề xuất:</strong>{" "}
                        {cleanDisplayCopy(sug.proposed_action)}
                      </p>
                      <p className="text-[11px] text-text-muted">
                        {sug.autonomous_execution_note}
                      </p>

                      {sug.review_note ? (
                        <p className="text-xs font-medium text-text-secondary">
                          Ghi chú xét duyệt: {cleanDisplayCopy(sug.review_note)}{" "}
                          ({sug.reviewed_by_username ?? "Quản trị"})
                        </p>
                      ) : null}

                      {canManageDataQuality && sug.status === "DRAFT" ? (
                        reviewingSuggestionId === sug.suggestion_id ? (
                          <div className="rounded-lg border border-primary bg-surface p-3 space-y-2">
                            <input
                              id="suggestion-review-note-input"
                              type="text"
                              value={suggestionReviewNote}
                              onChange={(ev) =>
                                setSuggestionReviewNote(ev.target.value)
                              }
                              placeholder="Nhập ghi chú phê duyệt hoặc lý do bỏ qua (tối thiểu 4 ký tự)..."
                              className="h-9 w-full rounded-lg border border-border bg-surface px-3 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                            />
                            <div className="flex flex-wrap gap-2">
                              <Button
                                type="button"
                                variant="primary"
                                size="sm"
                                disabled={isReviewingSuggestion}
                                data-testid="confirm-approve-suggestion-btn"
                                onClick={() =>
                                  void handleReviewSuggestion(
                                    sug.suggestion_id,
                                    "APPROVE",
                                  )
                                }
                              >
                                <span>Xác nhận phê duyệt</span>
                              </Button>
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                disabled={isReviewingSuggestion}
                                data-testid="confirm-dismiss-suggestion-btn"
                                onClick={() =>
                                  void handleReviewSuggestion(
                                    sug.suggestion_id,
                                    "DISMISS",
                                  )
                                }
                              >
                                <span>Đánh dấu bỏ qua</span>
                              </Button>
                              <Button
                                type="button"
                                variant="outline"
                                size="sm"
                                disabled={isReviewingSuggestion}
                                onClick={() => {
                                  setReviewingSuggestionId("");
                                  setSuggestionReviewNote("");
                                }}
                              >
                                <span>Hủy</span>
                              </Button>
                            </div>
                          </div>
                        ) : (
                          <div>
                            <Button
                              type="button"
                              variant="outline"
                              size="sm"
                              data-testid={`open-review-suggestion-${sug.suggestion_id}`}
                              onClick={() => {
                                setReviewingSuggestionId(sug.suggestion_id);
                                setSuggestionReviewNote("");
                              }}
                            >
                              <span>Xét duyệt bản nháp</span>
                            </Button>
                          </div>
                        )
                      ) : null}
                    </div>
                  );
                })}
              </div>
            )}
          </CardContent>
        </Card>
      ) : null}
    </div>
  );
}
