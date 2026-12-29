"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Database,
  Download,
  FileSpreadsheet,
  FileWarning,
  Loader2,
  RefreshCw,
  ShieldCheck,
  Upload,
  X,
} from "lucide-react";
import {
  formatDecimalVnd,
  getImportStatusMeta,
  getNextPollDelayMs,
  getOrderActionMeta,
  getPublishStatusMeta,
  isImportBatchTerminal,
  readBrowserFileAsBase64,
  validateSalesFileCandidate,
} from "@/components/sales/sales-helpers";
import { SalesMappingEditor } from "@/components/sales/sales-mapping-editor";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  ApiClientError,
  fetchSalesImportDetail,
  fetchSalesImportErrors,
  fetchSalesMappingProfiles,
  getSalesImportErrorsCsvUrl,
  postSalesBatchCommit,
  postSalesImportCommit,
  postSalesImportInspect,
  postSalesImportPreview,
  postSalesImportRetry,
  postSalesMappingProfile,
  postSalesSuggestMapping,
} from "@/lib/api/client";
import {
  formatDateVi,
  formatFileSizeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import {
  formatUserFacingError,
  mapErrorCodeToLabel,
  mapFieldNameToLabel,
  sanitizeBusinessNote,
} from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  MappingProfileItem,
  SalesFormulaPolicy,
  SalesImportBatchSummary,
  SalesImportDetailResponse,
  SalesImportErrorItem,
  SalesImportErrorListResponse,
  SalesImportInspectResponse,
  SalesImportPreviewResponse,
} from "@/types/sales";

interface SalesImportWizardProps {
  isAdmin: boolean;
  isOpen: boolean;
  onClose: () => void;
  onImportPublished: (batch: SalesImportBatchSummary) => void;
  onHistoryChanged: () => void;
  showCloseButton?: boolean;
}

type WizardStep = "SELECT" | "PREVIEW" | "TRACKING";

const ERROR_PAGE_SIZE = 25;

interface QueuedRawFilePayload {
  file: File;
  isXlsx: boolean;
  csvText?: string;
  base64Content?: string;
}

export function SalesImportWizard({
  isAdmin,
  isOpen,
  onClose,
  onImportPublished,
  onHistoryChanged,
  showCloseButton = true,
}: SalesImportWizardProps) {
  const [step, setStep] = useState<WizardStep>("SELECT");
  const [sourceProfile, setSourceProfile] = useState("standard_retail_vnd");
  const [sourceConfirmed, setSourceConfirmed] = useState(false);

  const [queuedFiles, setQueuedFiles] = useState<QueuedRawFilePayload[]>([]);
  const [inspectData, setInspectData] = useState<SalesImportInspectResponse | null>(null);
  const [formulaPolicy, setFormulaPolicy] = useState<SalesFormulaPolicy>("REJECT");
  const [columnMapping, setColumnMapping] = useState<Record<string, string>>({});
  const [mappingProfiles, setMappingProfiles] = useState<MappingProfileItem[]>([]);
  const [selectedProfileId, setSelectedProfileId] = useState("");

  const [isInspectLoading, setIsInspectLoading] = useState(false);
  const [isSuggestLoading, setIsSuggestLoading] = useState(false);
  const [isSavingProfile, setIsSavingProfile] = useState(false);
  const [aiNoteMessage, setAiNoteMessage] = useState("");
  const [aiConfidenceNotes, setAiConfidenceNotes] = useState<Record<string, string>>({});
  const [requiresAiConfirmation, setRequiresAiConfirmation] = useState(false);
  const [aiConfirmed, setAiConfirmed] = useState(false);

  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [isCommitLoading, setIsCommitLoading] = useState(false);
  const [isRetryLoading, setIsRetryLoading] = useState(false);
  const [wizardError, setWizardError] = useState("");

  const [batchPreviews, setBatchPreviews] = useState<SalesImportPreviewResponse[]>([]);
  const [preview, setPreview] = useState<SalesImportPreviewResponse | null>(null);
  const [trackingDetail, setTrackingDetail] =
    useState<SalesImportDetailResponse | null>(null);
  const [trackingBatchMap, setTrackingBatchMap] = useState<
    Record<string, SalesImportDetailResponse>
  >({});

  const [errorPageData, setErrorPageData] =
    useState<SalesImportErrorListResponse | null>(null);
  const [isLoadingErrorPage, setIsLoadingErrorPage] = useState(false);

  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const headingRef = useRef<HTMLDivElement | null>(null);
  const pollTimerRef = useRef<number | null>(null);
  const pollFnRef = useRef<((importIds: string[], attempt?: number) => Promise<void>) | null>(null);
  const activeImportIdsRef = useRef<string[]>([]);
  const announcedPublishedRef = useRef<Set<string>>(new Set());

  const clearPollTimer = useCallback(() => {
    if (pollTimerRef.current !== null) {
      window.clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  const resetToSelect = useCallback(() => {
    clearPollTimer();
    activeImportIdsRef.current = [];
    announcedPublishedRef.current.clear();
    setStep("SELECT");
    setWizardError("");
    setQueuedFiles([]);
    setInspectData(null);
    setFormulaPolicy("REJECT");
    setColumnMapping({});
    setSelectedProfileId("");
    setAiNoteMessage("");
    setAiConfidenceNotes({});
    setRequiresAiConfirmation(false);
    setAiConfirmed(false);
    setBatchPreviews([]);
    setPreview(null);
    setTrackingDetail(null);
    setTrackingBatchMap({});
    setErrorPageData(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  }, [clearPollTimer]);

  useEffect(() => {
    if (isOpen) {
      headingRef.current?.focus();
    } else {
      clearPollTimer();
    }
    return () => {
      clearPollTimer();
    };
  }, [isOpen, clearPollTimer]);

  const pollImportStatuses = useCallback(
    async (importIds: string[], attempt = 0) => {
      if (importIds.length === 0) {
        return;
      }
      clearPollTimer();
      activeImportIdsRef.current = importIds;
      const primaryId = importIds[0];
      try {
        const details = await Promise.all(
          importIds.map((id) => fetchSalesImportDetail(id)),
        );
        if (activeImportIdsRef.current[0] !== primaryId) {
          return;
        }
        const nextMap: Record<string, SalesImportDetailResponse> = {};
        for (const item of details) {
          nextMap[item.batch.import_id] = item;
          if (
            item.batch.publish_status === "PUBLISHED" &&
            !announcedPublishedRef.current.has(item.batch.import_id)
          ) {
            announcedPublishedRef.current.add(item.batch.import_id);
            onImportPublished(item.batch);
          }
        }
        setTrackingBatchMap(nextMap);
        setTrackingDetail(nextMap[primaryId] ?? details[0] ?? null);

        const allTerminal = details.every((item) =>
          isImportBatchTerminal(item.batch),
        );
        if (allTerminal) {
          onHistoryChanged();
          return;
        }

        const delay = getNextPollDelayMs(attempt);
        pollTimerRef.current = window.setTimeout(() => {
          void pollFnRef.current?.(importIds, attempt + 1);
        }, delay);
      } catch (error) {
        if (activeImportIdsRef.current[0] !== primaryId) {
          return;
        }
        if (error instanceof ApiClientError && error.status === 404) {
          setWizardError(
            formatUserFacingError(
              error,
              "Không tìm thấy thông tin tệp đã chọn.",
            ),
          );
          return;
        }
        if (attempt < 15) {
          pollTimerRef.current = window.setTimeout(() => {
            void pollFnRef.current?.(importIds, attempt + 1);
          }, getNextPollDelayMs(attempt + 2));
        } else {
          setWizardError(
            formatUserFacingError(
              error,
              "Không thể theo dõi tiến trình cập nhật. Vui lòng thử lại.",
            ),
          );
        }
      }
    },
    [clearPollTimer, onHistoryChanged, onImportPublished],
  );

  useEffect(() => {
    pollFnRef.current = pollImportStatuses;
  }, [pollImportStatuses]);

  const runInspectForPrimary = useCallback(
    async (
      primary: QueuedRawFilePayload,
      options?: { sheetName?: string; nextPolicy?: SalesFormulaPolicy },
    ) => {
      const chosenPolicy = options?.nextPolicy ?? formulaPolicy;
      setIsInspectLoading(true);
      setWizardError("");
      try {
        const [inspected, profilesResp] = await Promise.all([
          postSalesImportInspect({
            filename: primary.file.name,
            csv_text: primary.isXlsx ? undefined : primary.csvText,
            file_content_base64: primary.isXlsx
              ? primary.base64Content
              : undefined,
            sheet_name: options?.sheetName,
            formula_policy: primary.isXlsx ? chosenPolicy : "REJECT",
          }),
          fetchSalesMappingProfiles(),
        ]);
        setInspectData(inspected);
        setMappingProfiles(profilesResp.items);
        setColumnMapping(inspected.suggested_mapping);
        setAiNoteMessage("");
        setAiConfidenceNotes({});
        setRequiresAiConfirmation(false);
        setAiConfirmed(false);
      } catch (error) {
        setInspectData(null);
        setWizardError(
          formatUserFacingError(
            error,
            "Không thể đọc cấu trúc trang tính hoặc tiêu đề cột của tệp đã chọn.",
          ),
        );
      } finally {
        setIsInspectLoading(false);
      }
    },
    [formulaPolicy],
  );

  const handleFilesSelected = async (
    event: React.ChangeEvent<HTMLInputElement>,
  ) => {
    const fileList = Array.from(event.target.files ?? []);
    if (fileList.length === 0 || isInspectLoading || isPreviewLoading || !isAdmin) {
      return;
    }

    if (!sourceConfirmed) {
      setWizardError(
        "Vui lòng đánh dấu xác nhận nguồn dữ liệu trước khi chọn tệp.",
      );
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      return;
    }

    if (fileList.length > 20) {
      setWizardError("Mỗi đợt chỉ hỗ trợ kiểm tra tối đa 20 tệp cùng lúc.");
      return;
    }

    setWizardError("");
    for (const candidate of fileList) {
      const issue = validateSalesFileCandidate(candidate);
      if (issue) {
        setWizardError(`${candidate.name}: ${issue}`);
        return;
      }
    }

    setIsInspectLoading(true);
    setBatchPreviews([]);
    setPreview(null);
    setErrorPageData(null);
    setSelectedProfileId("");

    try {
      const prepared: QueuedRawFilePayload[] = [];
      for (const f of fileList) {
        const isXlsx = f.name.trim().toLowerCase().endsWith(".xlsx");
        if (isXlsx) {
          const base64Content = await readBrowserFileAsBase64(f);
          prepared.push({ file: f, isXlsx: true, base64Content });
        } else {
          const csvText = await f.text();
          prepared.push({ file: f, isXlsx: false, csvText });
        }
      }
      setQueuedFiles(prepared);
      await runInspectForPrimary(prepared[0], { nextPolicy: "REJECT" });
      setFormulaPolicy("REJECT");
    } catch (error) {
      setWizardError(
        formatUserFacingError(error, "Không thể đọc tệp vừa chọn."),
      );
      setIsInspectLoading(false);
    }
  };

  const handleApplyProfile = (profileId: string) => {
    setSelectedProfileId(profileId);
    if (!profileId) {
      if (inspectData) {
        setColumnMapping(inspectData.suggested_mapping);
      }
      return;
    }
    const found = mappingProfiles.find((item) => item.profile_id === profileId);
    if (!found) {
      return;
    }
    const currentHeaders = new Set(inspectData?.headers ?? []);
    const filtered: Record<string, string> = {};
    for (const [src, dst] of Object.entries(found.column_mapping)) {
      if (currentHeaders.size === 0 || currentHeaders.has(src)) {
        filtered[src] = dst;
      }
    }
    setColumnMapping(filtered);
    setAiNoteMessage(`Đã áp dụng mẫu ghép cột "${found.profile_name}".`);
    setRequiresAiConfirmation(false);
    setAiConfirmed(true);
    if (
      found.file_format === "XLSX" &&
      found.formula_policy !== formulaPolicy
    ) {
      setFormulaPolicy(found.formula_policy);
    }
  };

  const handleSaveProfile = async (profileName: string) => {
    if (!inspectData) {
      return;
    }
    setIsSavingProfile(true);
    setWizardError("");
    try {
      const saved = await postSalesMappingProfile({
        profile_name: profileName,
        file_format: inspectData.file_format,
        sheet_name: inspectData.selected_sheet_name,
        formula_policy: formulaPolicy,
        column_mapping: columnMapping,
        source_profile: sourceProfile,
      });
      setMappingProfiles((prev) => [
        saved,
        ...prev.filter((item) => item.profile_id !== saved.profile_id),
      ]);
      setSelectedProfileId(saved.profile_id);
      setAiNoteMessage(`Đã lưu mẫu ghép cột "${saved.profile_name}".`);
    } catch (error) {
      setWizardError(
        formatUserFacingError(error, "Không thể lưu mẫu ghép cột mới."),
      );
    } finally {
      setIsSavingProfile(false);
    }
  };

  const handleSuggestMapping = async () => {
    if (!inspectData || isSuggestLoading) {
      return;
    }
    setIsSuggestLoading(true);
    setWizardError("");
    try {
      const res = await postSalesSuggestMapping({
        headers: inspectData.headers,
        file_format: inspectData.file_format,
        sheet_name: inspectData.selected_sheet_name,
      });
      setColumnMapping(res.suggested_mapping);
      setAiConfidenceNotes(res.confidence_notes);
      setAiNoteMessage(sanitizeBusinessNote(res.message));
      setRequiresAiConfirmation(res.requires_confirmation);
      setAiConfirmed(false);
    } catch (error) {
      setWizardError(
        formatUserFacingError(error, "Không thể gợi ý ghép cột lúc này."),
      );
    } finally {
      setIsSuggestLoading(false);
    }
  };

  const selectPreviewBatch = async (item: SalesImportPreviewResponse) => {
    setPreview(item);
    setErrorPageData(null);
    if (item.errors_preview.length > 0 || !item.can_commit) {
      try {
        const errResp = await fetchSalesImportErrors(
          item.import_id,
          1,
          ERROR_PAGE_SIZE,
        );
        setErrorPageData(errResp);
      } catch {
        // Fallback to inline errors_preview
      }
    }
  };

  const handleRunPreview = async () => {
    if (queuedFiles.length === 0 || !inspectData || isPreviewLoading || !isAdmin) {
      return;
    }
    if (requiresAiConfirmation && !aiConfirmed) {
      setWizardError(
        "Vui lòng đánh dấu xác nhận đã rà soát bảng ghép cột trước khi kiểm tra dữ liệu.",
      );
      return;
    }

    setIsPreviewLoading(true);
    setWizardError("");
    setBatchPreviews([]);
    setPreview(null);
    setErrorPageData(null);

    try {
      const results: SalesImportPreviewResponse[] = [];
      for (const item of queuedFiles) {
        const resp = await postSalesImportPreview({
          filename: item.file.name,
          csv_text: item.isXlsx ? undefined : item.csvText,
          file_content_base64: item.isXlsx ? item.base64Content : undefined,
          sheet_name: item.isXlsx
            ? inspectData.selected_sheet_name ?? undefined
            : undefined,
          formula_policy: item.isXlsx ? formulaPolicy : "REJECT",
          column_mapping: columnMapping,
          mapping_profile_id: selectedProfileId || undefined,
          source_profile: sourceProfile,
          source_confirmed: sourceConfirmed,
        });
        results.push(resp);
      }
      setBatchPreviews(results);
      if (results.length > 0) {
        await selectPreviewBatch(results[0]);
      }
      setStep("PREVIEW");
      onHistoryChanged();
    } catch (error) {
      setWizardError(
        formatUserFacingError(error, "Không thể kiểm tra dữ liệu tệp đã chọn."),
      );
    } finally {
      setIsPreviewLoading(false);
    }
  };

  const handleErrorPageChange = async (nextPage: number) => {
    if (!preview || isLoadingErrorPage) {
      return;
    }
    setIsLoadingErrorPage(true);
    try {
      const resp = await fetchSalesImportErrors(
        preview.import_id,
        nextPage,
        ERROR_PAGE_SIZE,
      );
      setErrorPageData(resp);
    } catch (error) {
      setWizardError(
        formatUserFacingError(error, "Không thể tải danh sách lỗi tiếp theo."),
      );
    } finally {
      setIsLoadingErrorPage(false);
    }
  };

  const validPreviewBatches = batchPreviews.filter((item) => item.can_commit);

  const handleCommit = async () => {
    if (!preview || isCommitLoading || !isAdmin) {
      return;
    }
    const targetValidIds =
      validPreviewBatches.length > 1
        ? validPreviewBatches.map((b) => b.import_id)
        : preview.can_commit
          ? [preview.import_id]
          : [];
    if (targetValidIds.length === 0) {
      return;
    }

    setIsCommitLoading(true);
    setWizardError("");
    try {
      if (targetValidIds.length > 1) {
        await postSalesBatchCommit({ import_ids: targetValidIds });
      } else {
        await postSalesImportCommit(targetValidIds[0]);
      }
      setStep("TRACKING");
      onHistoryChanged();
      void pollImportStatuses(targetValidIds, 0);
    } catch (error) {
      setWizardError(
        formatUserFacingError(error, "Không thể xác nhận nhập dữ liệu."),
      );
      if (error instanceof ApiClientError && error.status === 409) {
        try {
          const refreshed = await fetchSalesImportDetail(preview.import_id);
          setPreview({
            ...refreshed.batch,
            warnings: refreshed.warnings,
            preview_rows: refreshed.preview_rows,
            errors_preview: refreshed.errors_preview,
            has_more_errors: refreshed.has_more_errors,
          });
          const errResp = await fetchSalesImportErrors(
            preview.import_id,
            1,
            ERROR_PAGE_SIZE,
          );
          setErrorPageData(errResp);
        } catch {
          // Preserve conflict message cleanly
        }
      }
    } finally {
      setIsCommitLoading(false);
    }
  };

  const handleRetryPublish = async () => {
    const targetId = trackingDetail?.batch.import_id;
    if (!targetId || isRetryLoading || !isAdmin) {
      return;
    }
    setIsRetryLoading(true);
    setWizardError("");
    try {
      await postSalesImportRetry(targetId);
      onHistoryChanged();
      void pollImportStatuses([targetId], 0);
    } catch (error) {
      setWizardError(
        formatUserFacingError(error, "Không thể thử lại cập nhật báo cáo."),
      );
    } finally {
      setIsRetryLoading(false);
    }
  };

  if (!isOpen) {
    return null;
  }

  const displayedErrors: SalesImportErrorItem[] =
    errorPageData?.items ?? preview?.errors_preview ?? [];
  const totalErrorsCount =
    errorPageData?.total ?? preview?.errors_preview.length ?? 0;

  const activeBatch = trackingDetail?.batch ?? preview;
  const activeJob = trackingDetail?.latest_job ?? null;
  const importBadge = activeBatch
    ? getImportStatusMeta(activeBatch.import_status)
    : null;
  const publishBadge = activeBatch
    ? getPublishStatusMeta(activeBatch.publish_status)
    : null;

  const missingRequiredCount = inspectData
    ? inspectData.canonical_fields.filter(
        (spec) =>
          spec.required &&
          !Object.values(columnMapping).includes(spec.field_name),
      ).length
    : 0;

  const totalSelectedBytes = queuedFiles.reduce(
    (sum, item) => sum + item.file.size,
    0,
  );
  const trackingEntries = Object.values(trackingBatchMap);
  const anyPublished =
    activeBatch?.publish_status === "PUBLISHED" ||
    trackingEntries.some((entry) => entry.batch.publish_status === "PUBLISHED");

  return (
    <Card className="border-[#C7D7FE] bg-surface shadow-sm">
      <CardHeader className="border-b border-border bg-neutral/70 pb-4">
        <div className="flex items-start justify-between gap-3">
          <div ref={headingRef} tabIndex={-1} className="min-w-0 focus:outline-none">
            <CardTitle>
              Nhập tệp dữ liệu bán hàng lịch sử (CSV / Excel)
            </CardTitle>
            <CardDescription className="mt-1">
              Kiểm tra cột, định dạng ngày/tiền và chống trùng theo mã đơn trước khi lưu. Lưu ý: nhập tệp dữ liệu không phải nhập hàng và không tự động trừ tồn kho hiện tại.
            </CardDescription>
          </div>
          {showCloseButton ? (
            <Button
              variant="ghost"
              size="icon"
              className="shrink-0"
              aria-label="Đóng trình nhập dữ liệu"
              onClick={onClose}
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </Button>
          ) : null}
        </div>

        {/* Step Indicator */}
        <ol
          aria-label="Các bước nhập dữ liệu"
          className="mt-3 grid grid-cols-1 gap-2 sm:grid-cols-3"
        >
          {[
            { key: "SELECT", num: "1", label: "Chọn tệp & Ghép cột" },
            { key: "PREVIEW", num: "2", label: "Xem trước & Kiểm lỗi" },
            { key: "TRACKING", num: "3", label: "Xác nhận nhập" },
          ].map((item) => {
            const isCurrent = step === item.key;
            const isDone =
              (item.key === "SELECT" && step !== "SELECT") ||
              (item.key === "PREVIEW" && step === "TRACKING");
            return (
              <li
                key={item.key}
                className={cn(
                  "flex items-center gap-2.5 rounded-lg border px-3 py-2 text-xs font-medium",
                  isCurrent
                    ? "border-primary bg-primary-soft text-primary"
                    : isDone
                      ? "border-success-border bg-success-bg text-success-text"
                      : "border-border bg-surface text-text-muted",
                )}
              >
                <span
                  className={cn(
                    "inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full text-[11px] font-semibold",
                    isCurrent
                      ? "bg-primary text-white"
                      : isDone
                        ? "bg-secondary text-white"
                        : "bg-surface-subtle text-text-secondary",
                  )}
                >
                  {item.num}
                </span>
                <span>{item.label}</span>
              </li>
            );
          })}
        </ol>
      </CardHeader>

      <CardContent className="space-y-5 pt-5">
        {!isAdmin ? (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-xl border border-warning-border bg-warning-bg p-4 text-xs text-warning-text"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">Tài khoản hiện tại chỉ có quyền tra cứu</p>
              <p className="mt-0.5">
                Thao tác tải lên và xác nhận nhập dữ liệu yêu cầu quyền quản lý hoặc quản trị viên.
              </p>
            </div>
          </div>
        ) : null}

        {wizardError ? (
          <div
            role="alert"
            className="flex items-start gap-2.5 rounded-xl border border-danger-border bg-danger-bg p-4 text-xs text-danger-text"
          >
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div className="space-y-1">
              <p className="font-semibold">Không thể tiếp tục bước hiện tại</p>
              <p>{wizardError}</p>
            </div>
          </div>
        ) : null}

        {/* STEP 1: SELECT FILES & CONFIGURE MAPPING */}
        {step === "SELECT" ? (
          <div className="space-y-5">
            <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
              <div className="space-y-4 lg:col-span-7">
                <div className="space-y-3">
                  <div className="space-y-1.5">
                    <label
                      htmlFor="sales-source-profile"
                      className="block text-xs font-semibold text-on-surface"
                    >
                      1. Chọn nguồn dữ liệu bán hàng
                    </label>
                    <select
                      id="sales-source-profile"
                      value={sourceProfile}
                      disabled={!isAdmin || isInspectLoading || isPreviewLoading}
                      onChange={(e) => {
                        setSourceProfile(e.target.value);
                        setWizardError("");
                      }}
                      className="h-10 w-full rounded-lg border border-border-strong bg-surface px-3 text-sm text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:bg-neutral disabled:opacity-80"
                    >
                      <option value="standard_retail_vnd">
                        Nguồn bán hàng chuẩn (VND)
                      </option>
                    </select>
                    <p className="text-xs text-text-muted">
                      Chuẩn hóa theo đơn vị VND nguyên đồng và quy tắc chống trùng theo từng mã đơn.
                    </p>
                  </div>

                  <label
                    htmlFor="sales-source-confirmed"
                    className="flex cursor-pointer items-start gap-2.5 rounded-xl border border-border bg-neutral px-3.5 py-3 text-xs text-on-surface transition-colors hover:border-border-strong"
                  >
                    <input
                      id="sales-source-confirmed"
                      type="checkbox"
                      checked={sourceConfirmed}
                      disabled={!isAdmin || isInspectLoading || isPreviewLoading}
                      onChange={(e) => {
                        setSourceConfirmed(e.target.checked);
                        setWizardError("");
                      }}
                      className="mt-0.5 h-4 w-4 shrink-0 rounded border-border-strong text-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed"
                    />
                    <span className="leading-relaxed">
                      <strong className="font-semibold">Xác nhận nguồn dữ liệu:</strong>{" "}
                      Tôi xác nhận tệp chuẩn bị tải lên là giao dịch bán hàng hợp lệ của cửa hàng theo đơn vị VND.
                    </span>
                  </label>
                </div>

                <div className="rounded-xl border border-dashed border-border-strong bg-neutral p-5">
                  <label
                    htmlFor="sales-csv-file-input"
                    className="block text-sm font-semibold text-on-surface"
                  >
                    2. Chọn một hoặc nhiều tệp CSV / Excel (.xlsx)
                  </label>
                  <p className="mt-1 text-xs text-text-secondary">
                    {sourceConfirmed
                      ? "Hệ thống đọc tiêu đề cột để bạn kiểm tra ghép cột trước khi phân tích toàn bộ dòng dữ liệu."
                      : "Hãy đánh dấu xác nhận nguồn dữ liệu ở bước trên trước khi chọn tệp."}
                  </p>
                  <div className="mt-4 flex flex-wrap items-center gap-3">
                    <input
                      ref={fileInputRef}
                      id="sales-csv-file-input"
                      type="file"
                      multiple
                      accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
                      disabled={
                        !isAdmin ||
                        !sourceConfirmed ||
                        isInspectLoading ||
                        isPreviewLoading
                      }
                      onChange={(e) => void handleFilesSelected(e)}
                      className="block w-full max-w-sm cursor-pointer text-xs text-text-secondary file:mr-3 file:cursor-pointer file:rounded-lg file:border-0 file:bg-primary file:px-3.5 file:py-2 file:text-xs file:font-semibold file:text-white hover:file:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:cursor-not-allowed disabled:opacity-50"
                    />
                    {isInspectLoading ? (
                      <span className="inline-flex items-center gap-1.5 text-xs font-medium text-primary">
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        <span>Đang đọc cấu trúc tệp...</span>
                      </span>
                    ) : null}
                  </div>
                  {queuedFiles.length > 0 ? (
                    <div className="mt-3 space-y-1 text-xs text-text-secondary tabular-nums">
                      <p>
                        Đã chọn{" "}
                        <strong className="text-on-surface">
                          {queuedFiles.length} tệp
                        </strong>{" "}
                        (tổng {formatFileSizeVi(totalSelectedBytes)}):
                      </p>
                      <ul className="list-disc pl-5 text-[11px]">
                        {queuedFiles.map((item) => (
                          <li key={`${item.file.name}-${item.file.size}`}>
                            <span className="font-medium text-on-surface">
                              {item.file.name}
                            </span>{" "}
                            ({formatFileSizeVi(item.file.size)})
                          </li>
                        ))}
                      </ul>
                    </div>
                  ) : null}
                </div>
              </div>

              <div className="space-y-3 rounded-xl border border-border bg-neutral p-4 text-xs lg:col-span-5">
                <div className="flex items-center gap-2 font-semibold text-on-surface">
                  <FileSpreadsheet className="h-4 w-4 text-primary" aria-hidden="true" />
                  <span>Quy chuẩn tệp CSV &amp; Excel hỗ trợ</span>
                </div>
                <ul className="list-disc space-y-1.5 pl-4 text-text-secondary">
                  <li>
                    Cột bắt buộc: Mã đơn hàng, Ngày bán, Mã sản phẩm, Tên sản phẩm, Số lượng, Đơn giá.
                  </li>
                  <li>
                    Hỗ trợ cột tên tiếng Việt hoặc xuất từ phần mềm bán hàng thông qua màn hình ghép cột.
                  </li>
                  <li>
                    Hỗ trợ <strong className="text-on-surface">.xlsx</strong> (tối đa 1,5 MB) và{" "}
                    <strong className="text-on-surface">.csv</strong> (tối đa 2 MB, 10.000 dòng). Không nhận tệp chứa macro.
                  </li>
                  <li>
                    Ô công thức Excel được chặn mặc định; chỉ đọc kết quả lưu sẵn khi bạn chọn chính sách cho phép.
                  </li>
                </ul>
                <div className="pt-1">
                  <a
                    href="/templates/sales-import-template.csv"
                    download="sales-import-template.csv"
                    className="inline-flex items-center gap-1.5 rounded-lg border border-border-strong bg-surface px-3 py-2 text-xs font-medium text-primary transition-colors hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Tải tệp CSV định dạng chuẩn</span>
                  </a>
                </div>
              </div>
            </div>

            {/* Interactive Sheet & Column Mapping Editor */}
            {inspectData && queuedFiles.length > 0 ? (
              <div className="space-y-4">
                <SalesMappingEditor
                  inspectData={inspectData}
                  columnMapping={columnMapping}
                  onColumnMappingChange={(nextMap) => {
                    setColumnMapping(nextMap);
                    if (requiresAiConfirmation) {
                      setAiConfirmed(true);
                    }
                  }}
                  formulaPolicy={formulaPolicy}
                  onFormulaPolicyChange={(nextPolicy) => {
                    setFormulaPolicy(nextPolicy);
                    if (queuedFiles[0]) {
                      void runInspectForPrimary(queuedFiles[0], {
                        sheetName: inspectData.selected_sheet_name ?? undefined,
                        nextPolicy,
                      });
                    }
                  }}
                  onSheetChange={(nextSheet) => {
                    if (queuedFiles[0]) {
                      void runInspectForPrimary(queuedFiles[0], {
                        sheetName: nextSheet,
                        nextPolicy: formulaPolicy,
                      });
                    }
                  }}
                  mappingProfiles={mappingProfiles}
                  selectedProfileId={selectedProfileId}
                  onApplyProfile={handleApplyProfile}
                  onSaveProfile={handleSaveProfile}
                  onSuggestMapping={handleSuggestMapping}
                  isSuggestLoading={isSuggestLoading}
                  isSavingProfile={isSavingProfile}
                  isSheetReloading={isInspectLoading}
                  aiNoteMessage={aiNoteMessage}
                  aiConfidenceNotes={aiConfidenceNotes}
                  requiresAiConfirmation={requiresAiConfirmation}
                  aiConfirmed={aiConfirmed}
                  onAiConfirmedChange={setAiConfirmed}
                  disabled={!isAdmin || isPreviewLoading}
                />

                <div className="flex flex-wrap items-center justify-end gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    size="md"
                    disabled={isPreviewLoading}
                    onClick={resetToSelect}
                  >
                    Chọn lại tệp
                  </Button>
                  <Button
                    type="button"
                    variant="primary"
                    size="md"
                    disabled={
                      !isAdmin ||
                      isPreviewLoading ||
                      isInspectLoading ||
                      missingRequiredCount > 0 ||
                      (requiresAiConfirmation && !aiConfirmed)
                    }
                    onClick={() => void handleRunPreview()}
                  >
                    {isPreviewLoading ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        <span>Đang kiểm tra dữ liệu...</span>
                      </>
                    ) : (
                      <>
                        <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                        <span>
                          {queuedFiles.length > 1
                            ? `Kiểm tra dữ liệu ${queuedFiles.length} tệp`
                            : "Kiểm tra dữ liệu xem trước"}
                        </span>
                      </>
                    )}
                  </Button>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}

        {/* STEP 2: PREVIEW & VALIDATION */}
        {step === "PREVIEW" && preview ? (
          <div className="space-y-5">
            {/* Multi-file Selector Strip */}
            {batchPreviews.length > 1 ? (
              <div className="space-y-2 rounded-xl border border-border bg-neutral/60 p-3">
                <p className="text-xs font-semibold text-on-surface">
                  Danh sách tệp trong đợt kiểm tra ({batchPreviews.length} tệp ·{" "}
                  {validPreviewBatches.length} tệp hợp lệ)
                </p>
                <div className="flex flex-wrap gap-2">
                  {batchPreviews.map((item) => {
                    const isSelected = item.import_id === preview.import_id;
                    return (
                      <button
                        key={item.import_id}
                        type="button"
                        onClick={() => void selectPreviewBatch(item)}
                        className={cn(
                          "inline-flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                          isSelected
                            ? "border-primary bg-primary-soft text-primary"
                            : "border-border bg-surface text-on-surface hover:bg-neutral",
                        )}
                      >
                        <span>{item.filename}</span>
                        <Badge variant={item.can_commit ? "success" : "danger"}>
                          {item.can_commit ? "Hợp lệ" : `${item.error_rows} lỗi`}
                        </Badge>
                      </button>
                    );
                  })}
                </div>
              </div>
            ) : null}

            <div className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-border bg-neutral px-4 py-3">
              <div className="space-y-0.5 text-xs">
                <p className="font-semibold text-on-surface">
                  {preview.filename}{" "}
                  <span className="font-normal text-text-muted">
                    ({formatFileSizeVi(preview.file_size_bytes)})
                  </span>
                  {preview.selected_sheet_name ? (
                    <span className="ml-2 text-primary">
                      · Trang tính: {preview.selected_sheet_name}
                    </span>
                  ) : null}
                </p>
                <p className="text-[11px] text-text-muted">
                  Nguồn đã xác nhận: <strong className="text-on-surface">{preview.source_label}</strong> · Kết quả kiểm tra dữ liệu trước khi lưu
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                {importBadge ? (
                  <Badge variant={importBadge.variant}>{importBadge.label}</Badge>
                ) : null}
                <Button variant="outline" size="sm" onClick={resetToSelect}>
                  <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Chọn tệp khác để sửa</span>
                </Button>
              </div>
            </div>

            {/* Preview Counts: Clearly Separate Orders vs Line-Item Rows */}
            <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              <div className="rounded-xl border border-border bg-neutral/70 p-3">
                <p className="mb-2 text-xs font-semibold text-on-surface">
                  Theo đơn hàng (gộp theo mã đơn)
                </p>
                <div className="grid grid-cols-2 gap-2.5 sm:grid-cols-5">
                  {[
                    {
                      label: "Tổng đơn trong tệp",
                      value: preview.total_orders_in_file,
                      tone: "text-on-surface",
                    },
                    {
                      label: "Đơn mới sẽ lưu",
                      value: preview.new_orders_count,
                      tone: "text-primary",
                    },
                    {
                      label: "Đơn trùng bỏ qua",
                      value: preview.duplicate_orders_count,
                      tone: "text-text-secondary",
                    },
                    {
                      label: "Đơn xung đột",
                      value: preview.conflict_orders_count,
                      tone:
                        preview.conflict_orders_count > 0
                          ? "text-danger-text"
                          : "text-on-surface",
                    },
                    {
                      label: "Đơn bị lỗi",
                      value: preview.invalid_orders_count ?? 0,
                      tone:
                        (preview.invalid_orders_count ?? 0) > 0
                          ? "text-danger-text"
                          : "text-on-surface",
                    },
                  ].map((stat) => (
                    <div
                      key={stat.label}
                      className="rounded-lg border border-border bg-surface px-2.5 py-2"
                    >
                      <p className="text-[11px] text-text-muted">{stat.label}</p>
                      <p className={cn("mt-0.5 text-base font-bold tabular-nums", stat.tone)}>
                        {formatNumberVi(stat.value)}
                      </p>
                    </div>
                  ))}
                </div>
              </div>

              <div className="rounded-xl border border-border bg-neutral/70 p-3">
                <p className="mb-2 text-xs font-semibold text-on-surface">
                  Theo dòng mặt hàng trong tệp
                </p>
                <div className="grid grid-cols-3 gap-2.5">
                  {[
                    {
                      label: "Tổng dòng mặt hàng",
                      value: preview.total_rows,
                      tone: "text-on-surface",
                    },
                    {
                      label: "Dòng hợp lệ",
                      value: preview.valid_rows,
                      tone: "text-secondary",
                    },
                    {
                      label: "Dòng lỗi",
                      value: preview.error_rows,
                      tone: preview.error_rows > 0 ? "text-danger-text" : "text-on-surface",
                    },
                  ].map((stat) => (
                    <div
                      key={stat.label}
                      className="rounded-lg border border-border bg-surface px-2.5 py-2"
                    >
                      <p className="text-[11px] text-text-muted">{stat.label}</p>
                      <p className={cn("mt-0.5 text-base font-bold tabular-nums", stat.tone)}>
                        {formatNumberVi(stat.value)}
                      </p>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Warnings */}
            {preview.warnings.length > 0 ? (
              <div className="space-y-1.5 rounded-xl border border-warning-border bg-warning-bg p-3.5 text-xs text-warning-text">
                <p className="font-semibold">Lưu ý khi kiểm tra tệp:</p>
                <ul className="list-disc space-y-1 pl-4">
                  {preview.warnings.map((w) => (
                    <li key={w.code}>{sanitizeBusinessNote(w.message)}</li>
                  ))}
                </ul>
              </div>
            ) : null}

            {/* Errors Table + Safe CSV Download */}
            {!preview.can_commit ? (
              <div className="space-y-3">
                <div
                  role="alert"
                  className="flex flex-col gap-3 rounded-xl border border-danger-border bg-danger-bg p-4 text-xs text-danger-text sm:flex-row sm:items-center sm:justify-between"
                >
                  <div className="flex items-start gap-2.5">
                    <FileWarning className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
                    <div>
                      <p className="font-semibold">
                        Không thể xác nhận nhập do tệp có lỗi hoặc xung đột đơn hàng
                      </p>
                      <p className="mt-0.5">
                        Chưa có đơn hàng nào được lưu từ tệp này. Vui lòng tải danh sách lỗi để chỉnh sửa rồi tải lại.
                      </p>
                    </div>
                  </div>
                  <a
                    href={getSalesImportErrorsCsvUrl(preview.import_id)}
                    download={`import-errors-${preview.import_id}.csv`}
                    className="inline-flex h-8 shrink-0 items-center justify-center gap-1.5 rounded-lg border border-danger-border bg-surface px-3 text-xs font-semibold text-danger-text transition-colors hover:bg-neutral focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Tải danh sách lỗi (CSV)</span>
                  </a>
                </div>

                {displayedErrors.length > 0 ? (
                  <div className="space-y-2">
                    <div className="overflow-x-auto rounded-xl border border-border">
                      <table className="w-full border-collapse text-left text-xs">
                        <thead className="bg-neutral font-semibold text-text-secondary">
                          <tr className="border-b border-border">
                            <th scope="col" className="py-2.5 px-3 text-right">
                              Dòng
                            </th>
                            <th scope="col" className="py-2.5 px-3">
                              Loại lỗi / Cột
                            </th>
                            <th scope="col" className="py-2.5 px-3">
                              Mã đơn hàng / Sản phẩm
                            </th>
                            <th scope="col" className="py-2.5 px-3">
                              Chi tiết lỗi
                            </th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border bg-surface">
                          {displayedErrors.map((err, idx) => (
                            <tr key={`${err.row_number}-${err.error_code}-${idx}`}>
                              <td className="py-2.5 px-3 text-right font-mono tabular-nums text-text-secondary">
                                {err.row_number}
                              </td>
                              <td className="py-2.5 px-3">
                                <Badge variant="danger">
                                  {mapErrorCodeToLabel(err.error_code)}
                                </Badge>
                                {err.field_name ? (
                                  <span className="ml-1.5 text-[11px] text-text-muted">
                                    {mapFieldNameToLabel(err.field_name)}
                                  </span>
                                ) : null}
                              </td>
                              <td className="py-2.5 px-3 font-mono text-[11px] text-text-secondary">
                                {err.order_id_ref ?? "—"}
                                {err.product_id_ref ? ` / ${err.product_id_ref}` : ""}
                              </td>
                              <td className="py-2.5 px-3 text-on-surface">
                                {sanitizeBusinessNote(err.message)}
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>

                    {errorPageData && errorPageData.total_pages > 1 ? (
                      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-text-secondary">
                        <span className="tabular-nums">
                          Hiển thị trang {errorPageData.page} / {errorPageData.total_pages} (tổng{" "}
                          {formatNumberVi(totalErrorsCount)} lỗi)
                        </span>
                        <div className="flex items-center gap-2">
                          <Button
                            variant="outline"
                            size="sm"
                            disabled={errorPageData.page <= 1 || isLoadingErrorPage}
                            onClick={() =>
                              void handleErrorPageChange(errorPageData.page - 1)
                            }
                          >
                            Trang trước
                          </Button>
                          <Button
                            variant="outline"
                            size="sm"
                            disabled={
                              errorPageData.page >= errorPageData.total_pages ||
                              isLoadingErrorPage
                            }
                            onClick={() =>
                              void handleErrorPageChange(errorPageData.page + 1)
                            }
                          >
                            Trang sau
                          </Button>
                        </div>
                      </div>
                    ) : null}
                  </div>
                ) : null}
              </div>
            ) : null}

            {/* Preview Sample Table */}
            {preview.preview_rows.length > 0 ? (
              <div className="space-y-2">
                <p className="text-xs font-semibold text-on-surface">
                  Xem trước dòng dữ liệu chuẩn hóa (tối đa 100 dòng đầu)
                </p>
                <div className="max-h-72 overflow-auto rounded-xl border border-border">
                  <table className="w-full border-collapse text-left text-xs">
                    <thead className="sticky top-0 bg-neutral font-semibold text-text-secondary">
                      <tr className="border-b border-border">
                        <th scope="col" className="py-2.5 px-3 text-right">
                          Dòng
                        </th>
                        <th scope="col" className="py-2.5 px-3">
                          Mã đơn hàng
                        </th>
                        <th scope="col" className="py-2.5 px-3">
                          Ngày bán
                        </th>
                        <th scope="col" className="py-2.5 px-3">
                          Sản phẩm
                        </th>
                        <th scope="col" className="py-2.5 px-3 text-right">
                          Số lượng
                        </th>
                        <th scope="col" className="py-2.5 px-3 text-right">
                          Đơn giá
                        </th>
                        <th scope="col" className="py-2.5 px-3 text-right">
                          Thành tiền
                        </th>
                        <th scope="col" className="py-2.5 px-3">
                          Phân loại
                        </th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border bg-surface">
                      {preview.preview_rows.map((row) => {
                        const actionMeta = getOrderActionMeta(row.order_action);
                        return (
                          <tr key={`${row.row_number}-${row.order_id}-${row.product_id}`}>
                            <td className="py-2 px-3 text-right font-mono tabular-nums text-text-muted">
                              {row.row_number}
                            </td>
                            <td className="py-2 px-3 font-mono font-medium text-on-surface">
                              {row.order_id}
                            </td>
                            <td className="py-2 px-3 tabular-nums text-text-secondary whitespace-nowrap">
                              {formatDateVi(row.order_date)}
                            </td>
                            <td className="py-2 px-3">
                              <span className="font-medium text-on-surface">
                                {row.product_name}
                              </span>
                              <span className="ml-1.5 font-mono text-[11px] text-text-muted">
                                {row.product_id}
                              </span>
                            </td>
                            <td className="py-2 px-3 text-right tabular-nums">
                              {formatNumberVi(row.quantity)}
                            </td>
                            <td className="py-2 px-3 text-right tabular-nums whitespace-nowrap">
                              {formatDecimalVnd(row.unit_price, row.currency)}
                            </td>
                            <td className="py-2 px-3 text-right font-semibold tabular-nums whitespace-nowrap">
                              {formatDecimalVnd(row.line_revenue, row.currency)}
                            </td>
                            <td className="py-2 px-3">
                              <Badge variant={actionMeta.variant}>{actionMeta.label}</Badge>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            ) : null}

            {/* Action Footer */}
            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
              <p className="text-xs text-text-secondary">
                {!isAdmin
                  ? "Cần quyền quản lý để xác nhận nhập."
                  : validPreviewBatches.length > 1
                    ? `Sẵn sàng lưu tuần tự ${validPreviewBatches.length} tệp hợp lệ vào hệ thống.`
                    : !preview.can_commit
                      ? "Nút xác nhận đang khóa vì tệp còn lỗi hoặc xung đột đơn hàng."
                      : preview.new_orders_count === 0
                        ? "Tất cả đơn trong tệp đều đã tồn tại trùng khớp và sẽ được bỏ qua an toàn."
                        : `Sẵn sàng lưu ${formatNumberVi(preview.new_orders_count)} đơn mới và cập nhật báo cáo.`}
              </p>

              <div className="flex flex-wrap items-center gap-2">
                <Button variant="outline" size="md" onClick={resetToSelect}>
                  Chọn tệp khác
                </Button>
                <Button
                  variant="primary"
                  size="md"
                  disabled={
                    !isAdmin ||
                    isCommitLoading ||
                    (validPreviewBatches.length <= 1 && !preview.can_commit)
                  }
                  onClick={() => void handleCommit()}
                >
                  {isCommitLoading ? (
                    <>
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      <span>Đang gửi xác nhận...</span>
                    </>
                  ) : (
                    <>
                      <ShieldCheck className="h-4 w-4" aria-hidden="true" />
                      <span>
                        {validPreviewBatches.length > 1
                          ? `Xác nhận nhập ${validPreviewBatches.length} tệp hợp lệ`
                          : "Xác nhận nhập dữ liệu"}
                      </span>
                    </>
                  )}
                </Button>
              </div>
            </div>
          </div>
        ) : null}

        {/* STEP 3: LIVE BACKGROUND WORKER TRACKING */}
        {step === "TRACKING" && activeBatch ? (
          <div className="space-y-5">
            {trackingEntries.length > 1 ? (
              <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                {trackingEntries.map((entry) => {
                  const bMeta = getPublishStatusMeta(entry.batch.publish_status);
                  return (
                    <button
                      key={entry.batch.import_id}
                      type="button"
                      onClick={() => setTrackingDetail(entry)}
                      className={cn(
                        "flex cursor-pointer items-center justify-between gap-2 rounded-lg border px-3 py-2 text-left text-xs transition-colors",
                        entry.batch.import_id === activeBatch.import_id
                          ? "border-primary bg-primary-soft"
                          : "border-border bg-surface hover:bg-neutral",
                      )}
                    >
                      <span className="truncate font-medium text-on-surface">
                        {entry.batch.filename}
                      </span>
                      <Badge variant={bMeta.variant}>{bMeta.label}</Badge>
                    </button>
                  );
                })}
              </div>
            ) : null}

            <div className="rounded-xl border border-border bg-neutral p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="space-y-1">
                  <p className="text-xs text-text-muted">Tệp đang xử lý</p>
                  <p className="text-sm font-semibold text-on-surface">
                    {activeBatch.filename}
                  </p>
                </div>
                {!isImportBatchTerminal(activeBatch) ? (
                  <span className="inline-flex items-center gap-1.5 rounded-full border border-[#C7D7FE] bg-primary-soft px-3 py-1 text-xs font-medium text-primary">
                    <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    <span>
                      {activeJob?.step_label
                        ? sanitizeBusinessNote(activeJob.step_label)
                        : "Đang xử lý..."}
                    </span>
                  </span>
                ) : null}
              </div>

              <div className="mt-4 grid grid-cols-1 gap-3 md:grid-cols-2">
                <div className="rounded-xl border border-border bg-surface p-4">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-on-surface">
                      <Database className="h-4 w-4 text-primary" aria-hidden="true" />
                      <span>1. Lưu đơn hàng</span>
                    </span>
                    {importBadge ? (
                      <Badge variant={importBadge.variant}>{importBadge.label}</Badge>
                    ) : null}
                  </div>
                  <p className="mt-2 text-xs text-text-secondary tabular-nums">
                    Đơn mới đã lưu:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(activeBatch.inserted_orders_count)}
                    </strong>{" "}
                    · Dòng sản phẩm:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(activeBatch.inserted_items_count)}
                    </strong>{" "}
                    · Trùng bỏ qua:{" "}
                    <strong className="text-on-surface">
                      {formatNumberVi(activeBatch.skipped_duplicate_orders_count)}
                    </strong>
                  </p>
                </div>

                <div className="rounded-xl border border-border bg-surface p-4">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-semibold text-on-surface">
                      <CheckCircle2 className="h-4 w-4 text-secondary" aria-hidden="true" />
                      <span>2. Cập nhật báo cáo phân tích</span>
                    </span>
                    {publishBadge ? (
                      <Badge variant={publishBadge.variant}>{publishBadge.label}</Badge>
                    ) : null}
                  </div>
                  <p className="mt-2 text-xs text-text-secondary">
                    {activeBatch.publish_status === "PUBLISHED"
                      ? "Đã hoàn tất cập nhật báo cáo"
                      : activeJob?.step_label
                        ? sanitizeBusinessNote(activeJob.step_label)
                        : "Chờ hoàn tất cập nhật báo cáo"}
                  </p>
                </div>
              </div>

              {activeBatch.import_status === "COMMITTED" &&
              activeBatch.publish_status === "PUBLISHED" ? (
                <div
                  role="status"
                  className="mt-3 flex items-center gap-2 rounded-lg border border-success-border bg-success-bg px-3 py-2 text-xs font-medium text-success-text"
                >
                  <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                  <span>
                    Trạng thái đồng bộ: Đã lưu giao dịch và Đã cập nhật báo cáo. Dữ liệu mới đã sẵn sàng trên Tổng quan, Phân tích kinh doanh và Trợ lý phân tích.
                  </span>
                </div>
              ) : null}

              {activeBatch.error_message ? (
                <div
                  role="alert"
                  className="mt-3 rounded-lg border border-danger-border bg-danger-bg p-3 text-xs text-danger-text"
                >
                  {sanitizeBusinessNote(activeBatch.error_message)}
                </div>
              ) : null}
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2">
                <Button variant="outline" size="md" onClick={resetToSelect}>
                  Nhập tệp mới
                </Button>
                {showCloseButton ? (
                  <Button variant="ghost" size="md" onClick={onClose}>
                    Đóng trình nhập
                  </Button>
                ) : null}
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {activeBatch.can_retry && isAdmin ? (
                  <Button
                    variant="primary"
                    size="md"
                    disabled={isRetryLoading}
                    onClick={() => void handleRetryPublish()}
                  >
                    <RefreshCw className="h-4 w-4" aria-hidden="true" />
                    <span>Thử cập nhật báo cáo lại</span>
                  </Button>
                ) : null}

                {anyPublished ? (
                  <Link
                    href="/dashboard"
                    className="inline-flex h-9 items-center justify-center gap-2 rounded-lg bg-primary px-4 text-sm font-medium text-on-primary shadow-xs transition-colors hover:bg-primary-hover focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary focus-visible:ring-offset-2"
                  >
                    <span>Mở Tổng quan</span>
                    <ArrowRight className="h-4 w-4" aria-hidden="true" />
                  </Link>
                ) : null}
              </div>
            </div>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
