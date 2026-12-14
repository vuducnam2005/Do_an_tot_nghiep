"use client";

import { useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Bot,
  Building2,
  CheckCircle2,
  FileText,
  Loader2,
  Send,
  ShieldAlert,
  Sparkles,
  TrendingUp,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { postAiReportTrendAnalysis } from "@/lib/api/client";
import { formatDateTimeVi, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  ReportTrendAiRequestPayload,
  ReportTrendAiResponse,
  ReportTrendAnalysisMode,
} from "@/types/ai";
import type { ReportPreviewResponse } from "@/types/reports";

export interface EmbeddedReportAiPanelProps {
  report: ReportPreviewResponse;
  filterSummaryText: string;
  scopeLabelVi: string;
  filterFingerprint: string;
  hasPendingFilterChanges: boolean;
  canViewCost: boolean;
  isScopedBranch: boolean;
  assistantHref: string;
  buildRequestPayload: (
    mode: ReportTrendAnalysisMode,
    customQuestion?: string,
  ) => ReportTrendAiRequestPayload;
  result: ReportTrendAiResponse | null;
  lastAnalyzedFingerprint: string;
  onResultChange: (
    next: ReportTrendAiResponse | null,
    analyzedFingerprint: string,
  ) => void;
  includeInPrint: boolean;
  onIncludeInPrintChange: (checked: boolean) => void;
}

function getVerificationBadgeMeta(
  result: ReportTrendAiResponse,
): {
  label: string;
  variant: "success" | "warning" | "danger" | "neutral";
} {
  if (result.verification_status === "VERIFIED_GROUNDED") {
    return { label: "Số liệu khớp nguồn đối chiếu", variant: "success" };
  }
  if (result.verification_status === "NUMERIC_MISMATCH_BLOCKED") {
    return { label: "Đã chặn số liệu chưa khớp", variant: "danger" };
  }
  if (result.verification_status === "PARTIAL_UNVERIFIED") {
    return { label: "Nhận định định tính tham khảo", variant: "warning" };
  }
  return { label: "Chưa đủ dữ liệu kết luận", variant: "neutral" };
}

export function EmbeddedReportAiPanel({
  report,
  filterSummaryText,
  scopeLabelVi,
  filterFingerprint,
  hasPendingFilterChanges,
  canViewCost,
  isScopedBranch,
  assistantHref,
  buildRequestPayload,
  result,
  lastAnalyzedFingerprint,
  onResultChange,
  includeInPrint,
  onIncludeInPrintChange,
}: EmbeddedReportAiPanelProps) {
  const [loadingMode, setLoadingMode] =
    useState<ReportTrendAnalysisMode | null>(null);
  const [errorMessage, setErrorMessage] = useState("");
  const [customQuestion, setCustomQuestion] = useState("");

  const isEmptyReport = report.summary.total_rows === 0;
  const isBusy = loadingMode !== null;
  const disabledCommon = isBusy || isEmptyReport || hasPendingFilterChanges;

  const isStaleResult =
    result !== null &&
    lastAnalyzedFingerprint !== "" &&
    lastAnalyzedFingerprint !== filterFingerprint;

  const handleRunAnalysis = async (
    mode: ReportTrendAnalysisMode,
    customQ?: string,
  ) => {
    if (disabledCommon) {
      return;
    }
    const cleanQ = customQ?.trim();
    if (mode === "custom" && (!cleanQ || cleanQ.length < 3)) {
      setErrorMessage(
        "Vui lòng nhập câu hỏi tối thiểu 3 ký tự về xu hướng báo cáo hiện tại.",
      );
      return;
    }

    setLoadingMode(mode);
    setErrorMessage("");
    try {
      const payload = buildRequestPayload(mode, cleanQ);
      const response = await postAiReportTrendAnalysis(payload);
      onResultChange(response, filterFingerprint);
      if (
        mode === "executive_pdf_brief" &&
        response.status === "OK" &&
        response.verification_status === "VERIFIED_GROUNDED"
      ) {
        onIncludeInPrintChange(true);
      }
    } catch (error) {
      setErrorMessage(
        formatUserFacingError(
          error,
          "Chưa thể phân tích xu hướng báo cáo lúc này. Vui lòng thử lại sau.",
        ),
      );
    } finally {
      setLoadingMode(null);
    }
  };

  const handleSubmitCustom = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    void handleRunAnalysis("custom", customQuestion);
  };

  const verificationBadge = result ? getVerificationBadgeMeta(result) : null;
  const canAttachToPrint =
    result !== null &&
    result.status === "OK" &&
    result.verification_status === "VERIFIED_GROUNDED" &&
    !isStaleResult;

  return (
    <Card
      data-testid="embedded-report-ai-panel"
      className="border-primary/25 bg-surface shadow-xs"
    >
      <CardHeader className="space-y-3 border-b border-border/70 pb-3.5">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex items-start gap-2.5">
            <div className="rounded-lg bg-primary-soft p-2 text-primary">
              <Bot className="h-4 w-4" aria-hidden="true" />
            </div>
            <div>
              <CardTitle className="text-sm font-semibold text-on-surface">
                Trợ lý AI Phân Tích Xu Hướng Báo Cáo
              </CardTitle>
              <CardDescription className="mt-0.5 text-xs">
                Chỉ phân tích khi bạn nhấn chọn; mọi số liệu được đối chiếu trực
                tiếp từ bảng báo cáo hiện tại kèm trích dẫn nguồn.
              </CardDescription>
            </div>
          </div>

          <Link
            href={assistantHref}
            data-testid="report-open-assistant-link"
            className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 text-xs font-medium whitespace-nowrap text-primary transition-colors hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Mở không gian hỏi đáp sâu</span>
          </Link>
        </div>

        {/* Grounded Context Bar */}
        <div
          data-testid="report-ai-context-bar"
          className="flex flex-wrap items-center gap-x-3 gap-y-1.5 rounded-lg border border-border/70 bg-surface-subtle/60 px-3 py-2 text-xs text-text-secondary"
        >
          <span className="font-semibold text-on-surface">
            {report.report_title}
          </span>
          <span aria-hidden="true" className="text-border-strong">
            •
          </span>
          <span>{scopeLabelVi}</span>
          <span aria-hidden="true" className="text-border-strong">
            •
          </span>
          <span>{filterSummaryText}</span>
          <span aria-hidden="true" className="text-border-strong">
            •
          </span>
          <span className="tabular-nums font-medium text-on-surface">
            {formatNumberVi(report.summary.total_rows)} dòng dữ liệu
          </span>
        </div>

        {/* 4 One-Click Trend Analysis Modes */}
        <div
          className="flex flex-wrap items-center gap-2"
          role="group"
          aria-label="Các chế độ phân tích xu hướng AI"
        >
          <Button
            type="button"
            size="sm"
            variant={
              result?.analysis_mode === "trend_overview" && !isStaleResult
                ? "primary"
                : "outline"
            }
            data-testid="report-ai-btn-trend"
            disabled={disabledCommon}
            onClick={() => void handleRunAnalysis("trend_overview")}
            className="whitespace-nowrap"
          >
            {loadingMode === "trend_overview" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <TrendingUp className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>Phân tích xu hướng tăng/giảm</span>
          </Button>

          <Button
            type="button"
            size="sm"
            variant={
              result?.analysis_mode === "branch_comparison" && !isStaleResult
                ? "primary"
                : "outline"
            }
            data-testid="report-ai-btn-branch"
            disabled={disabledCommon}
            onClick={() => void handleRunAnalysis("branch_comparison")}
            className="whitespace-nowrap"
          >
            {loadingMode === "branch_comparison" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>
              {isScopedBranch
                ? "Điểm mạnh & điểm yếu chi nhánh"
                : "So sánh hiệu suất chi nhánh"}
            </span>
          </Button>

          {canViewCost ? (
            <Button
              type="button"
              size="sm"
              variant={
                result?.analysis_mode === "margin_drivers" && !isStaleResult
                  ? "primary"
                  : "outline"
              }
              data-testid="report-ai-btn-margin"
              disabled={disabledCommon}
              onClick={() => void handleRunAnalysis("margin_drivers")}
              className="whitespace-nowrap"
            >
              {loadingMode === "margin_drivers" ? (
                <Loader2
                  className="h-3.5 w-3.5 animate-spin"
                  aria-hidden="true"
                />
              ) : (
                <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>Động lực biên lợi nhuận & rủi ro</span>
            </Button>
          ) : null}

          <Button
            type="button"
            size="sm"
            variant={
              result?.analysis_mode === "executive_pdf_brief" && !isStaleResult
                ? "primary"
                : "outline"
            }
            data-testid="report-ai-btn-pdf-brief"
            disabled={disabledCommon}
            onClick={() => void handleRunAnalysis("executive_pdf_brief")}
            className="whitespace-nowrap"
          >
            {loadingMode === "executive_pdf_brief" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <FileText className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>Tạo tóm tắt điều hành cho bản in PDF</span>
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-3.5 pt-3.5">
        {/* Custom Follow-Up Question Form */}
        <form
          onSubmit={handleSubmitCustom}
          className="flex flex-col gap-2 sm:flex-row sm:items-center"
        >
          <label htmlFor="report-ai-custom-question" className="sr-only">
            Đặt câu hỏi tùy chỉnh về xu hướng báo cáo hiện tại
          </label>
          <input
            id="report-ai-custom-question"
            data-testid="report-ai-custom-input"
            type="text"
            value={customQuestion}
            maxLength={400}
            disabled={disabledCommon}
            onChange={(e) => setCustomQuestion(e.target.value)}
            placeholder="Đặt câu hỏi cụ thể về báo cáo này (ví dụ: Chi nhánh nào tăng trưởng doanh thu tốt nhất và biên lợi nhuận ra sao?)..."
            className="h-9 flex-1 rounded-lg border border-border bg-surface px-3 text-sm text-on-surface placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary disabled:opacity-60"
          />
          <Button
            type="submit"
            size="sm"
            variant="primary"
            data-testid="report-ai-custom-submit"
            disabled={disabledCommon || customQuestion.trim().length < 3}
            className="whitespace-nowrap"
          >
            {loadingMode === "custom" ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
            ) : (
              <Send className="h-3.5 w-3.5" aria-hidden="true" />
            )}
            <span>Phân tích câu hỏi</span>
          </Button>
        </form>

        {/* Empty / Pending / Stale Warnings */}
        {isEmptyReport ? (
          <p className="text-xs text-text-muted">
            Báo cáo hiện tại chưa có dòng dữ liệu nào để chạy phân tích AI.
          </p>
        ) : hasPendingFilterChanges ? (
          <p className="text-xs font-medium text-amber-700">
            Vui lòng nhấn Áp dụng bộ lọc trước khi yêu cầu AI phân tích xu hướng.
          </p>
        ) : null}

        {isStaleResult ? (
          <div
            data-testid="report-ai-stale-banner"
            role="status"
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-300 bg-amber-50 px-3 py-2 text-xs text-amber-900"
          >
            <div className="flex items-center gap-2">
              <AlertTriangle
                className="h-4 w-4 shrink-0 text-amber-700"
                aria-hidden="true"
              />
              <span>
                Bộ lọc báo cáo đã thay đổi kể từ lần phân tích gần nhất. Hãy
                nhấn chọn một chế độ phía trên để cập nhật nhận định theo số
                liệu mới.
              </span>
            </div>
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={disabledCommon}
              onClick={() =>
                void handleRunAnalysis(
                  result.analysis_mode,
                  result.analysis_mode === "custom" ? customQuestion : undefined,
                )
              }
            >
              Phân tích lại
            </Button>
          </div>
        ) : null}

        {errorMessage ? (
          <div
            role="alert"
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-700"
          >
            <span>{errorMessage}</span>
          </div>
        ) : null}

        {isBusy ? (
          <div
            data-testid="report-ai-loading"
            className="flex items-center gap-2.5 rounded-xl border border-primary/20 bg-primary-soft/30 px-4 py-3 text-xs font-medium text-primary"
          >
            <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            <span>
              Đang tổng hợp số liệu đối chiếu và phân tích xu hướng báo cáo...
            </span>
          </div>
        ) : null}

        {/* Structured AI Trend Result */}
        {result && !isBusy ? (
          <div
            data-testid="report-ai-result"
            className={cn(
              "space-y-3.5 rounded-xl border p-4",
              result.verification_status === "VERIFIED_GROUNDED"
                ? "border-teal-200/90 bg-teal-50/25"
                : result.verification_status === "NUMERIC_MISMATCH_BLOCKED"
                  ? "border-red-200 bg-red-50/40"
                  : "border-border bg-surface-subtle/40",
            )}
          >
            {/* Status & Metadata Bar */}
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex flex-wrap items-center gap-2">
                {verificationBadge ? (
                  <Badge
                    variant={verificationBadge.variant}
                    data-testid="report-ai-verification-badge"
                  >
                    {result.verification_status === "VERIFIED_GROUNDED" ? (
                      <CheckCircle2
                        className="mr-1 inline h-3 w-3"
                        aria-hidden="true"
                      />
                    ) : (
                      <ShieldAlert
                        className="mr-1 inline h-3 w-3"
                        aria-hidden="true"
                      />
                    )}
                    {verificationBadge.label}
                  </Badge>
                ) : null}
                {result.cached ? (
                  <Badge variant="neutral">Từ bộ nhớ đệm</Badge>
                ) : null}
                <span className="text-xs text-text-muted">
                  Tạo lúc {formatDateTimeVi(result.generated_at)}
                </span>
              </div>

              {canAttachToPrint ? (
                <label className="inline-flex cursor-pointer items-center gap-2 text-xs font-medium text-on-surface select-none">
                  <input
                    type="checkbox"
                    data-testid="report-ai-attach-pdf-checkbox"
                    checked={includeInPrint}
                    onChange={(e) => onIncludeInPrintChange(e.target.checked)}
                    className="h-4 w-4 rounded border-border text-primary focus:ring-primary"
                  />
                  <span>Đính kèm nhận định xu hướng AI vào bản in / lưu PDF</span>
                </label>
              ) : null}
            </div>

            {/* Executive Headline */}
            <div className="rounded-lg border border-border/70 bg-surface p-3.5">
              <p className="text-xs font-semibold uppercase tracking-wide text-primary">
                Kết luận nổi bật
              </p>
              <p className="mt-1 text-sm font-medium leading-relaxed text-on-surface">
                {result.headline_vi}
              </p>
            </div>

            {/* Structured Insight Sections */}
            <div className="grid grid-cols-1 gap-3 lg:grid-cols-2">
              {result.key_trends.length > 0 ? (
                <div className="rounded-lg border border-border/70 bg-surface p-3">
                  <p className="text-xs font-semibold text-on-surface">
                    Xu hướng chính trong kỳ
                  </p>
                  <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs leading-relaxed text-text-secondary">
                    {result.key_trends.map((item, idx) => (
                      <li key={`kt-${idx}`}>{item}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {result.branch_highlights.length > 0 ? (
                <div className="rounded-lg border border-border/70 bg-surface p-3">
                  <p className="text-xs font-semibold text-on-surface">
                    Điểm sáng & cảnh báo chi nhánh
                  </p>
                  <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs leading-relaxed text-text-secondary">
                    {result.branch_highlights.map((item, idx) => (
                      <li key={`bh-${idx}`}>{item}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {result.margin_and_risk_notes.length > 0 ? (
                <div className="rounded-lg border border-border/70 bg-surface p-3">
                  <p className="text-xs font-semibold text-on-surface">
                    Biên lợi nhuận & lưu ý rủi ro
                  </p>
                  <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs leading-relaxed text-text-secondary">
                    {result.margin_and_risk_notes.map((item, idx) => (
                      <li key={`mr-${idx}`}>{item}</li>
                    ))}
                  </ul>
                </div>
              ) : null}

              {result.recommended_actions.length > 0 ? (
                <div className="rounded-lg border border-border/70 bg-surface p-3">
                  <p className="text-xs font-semibold text-on-surface">
                    Hành động điều hành đề xuất
                  </p>
                  <ul className="mt-1.5 list-disc space-y-1 pl-4 text-xs leading-relaxed text-text-secondary">
                    {result.recommended_actions.map((item, idx) => (
                      <li key={`ra-${idx}`}>{item}</li>
                    ))}
                  </ul>
                </div>
              ) : null}
            </div>

            {/* Verified Citations Strip */}
            {result.citations.length > 0 ? (
              <div className="space-y-1.5">
                <p className="text-[11px] font-semibold uppercase tracking-wide text-text-muted">
                  Nguồn số liệu đối chiếu ({formatNumberVi(result.citations.length)})
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {result.citations.slice(0, 8).map((c) => (
                    <span
                      key={c.cite_id}
                      title={`${c.label_vi}: ${c.formatted_value} (${c.scope_label_vi})`}
                      className="inline-flex items-center gap-1 rounded-md border border-border bg-surface px-2 py-1 text-[11px] text-text-secondary"
                    >
                      <strong className="font-mono text-primary">
                        [{c.cite_id}]
                      </strong>
                      <span className="max-w-[200px] truncate">{c.label_vi}:</span>
                      <span className="font-medium text-on-surface tabular-nums">
                        {c.formatted_value}
                      </span>
                    </span>
                  ))}
                </div>
              </div>
            ) : null}

            <p className="text-[11px] text-text-muted">
              {result.verification_summary_vi} {result.disclaimer}
            </p>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
