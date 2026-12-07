"use client";

import { useState } from "react";
import Link from "next/link";
import {
  BarChart3,
  BookmarkPlus,
  CheckCircle2,
  ExternalLink,
  FileSpreadsheet,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Line,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { createReportTemplate } from "@/lib/api/client";
import { formatCurrency, formatNumberVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { AssistantChartDraft, AssistantReportDraft } from "@/types/ai";
import type { ReportFilterState } from "@/types/reports";

function formatChartValue(
  val: number,
  unit: AssistantChartDraft["unit"],
  currency: string | null,
): string {
  if (unit === "VND") {
    return formatCurrency(Math.round(val), currency ?? "VND");
  }
  if (unit === "PERCENT") {
    return `${val.toFixed(2).replace(".", ",")}%`;
  }
  return formatNumberVi(Math.round(val));
}

export function AssistantChartDraftCard({
  draft,
}: {
  draft: AssistantChartDraft;
}) {
  if (!draft.points.length) {
    return null;
  }
  const hasComparison = draft.points.some((p) => p.comparison_value !== null);

  return (
    <div
      data-testid="assistant-chart-draft"
      className="mt-4 rounded-xl border border-border bg-neutral/50 p-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="flex items-center gap-2">
            <BarChart3 className="h-4 w-4 text-primary" aria-hidden="true" />
            <h4 className="text-sm font-semibold text-on-surface">
              {draft.title_vi}
            </h4>
            <Badge variant="teal">Bản nháp biểu đồ kiểm soát</Badge>
          </div>
          <p className="mt-0.5 text-xs text-text-secondary tabular-nums">
            {draft.subtitle_vi}
          </p>
        </div>

        <Link
          href={draft.deep_link_href}
          className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs font-medium text-primary hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <span>Mở phân tích chi tiết</span>
          <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
        </Link>
      </div>

      <div className="mt-3 h-56 w-full">
        <ResponsiveContainer width="100%" height="100%">
          {draft.chart_type === "bar" ? (
            <BarChart
              data={draft.points}
              margin={{ top: 8, right: 12, left: 4, bottom: 8 }}
            >
              <CartesianGrid stroke="#DCE5EF" strokeDasharray="3 3" />
              <XAxis
                dataKey="label"
                tick={{ fontSize: 11, fill: "#526177" }}
                interval="preserveStartEnd"
              />
              <YAxis
                width={64}
                tick={{ fontSize: 11, fill: "#526177" }}
                tickFormatter={(v: number) =>
                  draft.unit === "VND"
                    ? `${Math.round(v / 1_000)}k`
                    : formatNumberVi(v)
                }
              />
              <Tooltip
                formatter={(val) => [
                  formatChartValue(
                    Number(val ?? 0),
                    draft.unit,
                    draft.currency,
                  ),
                  draft.primary_series_label_vi,
                ]}
              />
              <Bar
                dataKey="primary_value"
                name={draft.primary_series_label_vi}
                fill="#2457D6"
                radius={[4, 4, 0, 0]}
              />
            </BarChart>
          ) : (
            <ComposedChart
              data={draft.points}
              margin={{ top: 8, right: 12, left: 4, bottom: 8 }}
            >
              <CartesianGrid stroke="#DCE5EF" strokeDasharray="3 3" />
              <XAxis
                dataKey="label"
                tick={{ fontSize: 11, fill: "#526177" }}
                interval="preserveStartEnd"
              />
              <YAxis
                width={64}
                tick={{ fontSize: 11, fill: "#526177" }}
                tickFormatter={(v: number) =>
                  draft.unit === "VND"
                    ? `${Math.round(v / 1_000)}k`
                    : formatNumberVi(v)
                }
              />
              <Tooltip
                formatter={(val, name) => [
                  formatChartValue(
                    Number(val ?? 0),
                    draft.unit,
                    draft.currency,
                  ),
                  String(name ?? draft.primary_series_label_vi),
                ]}
              />
              <Line
                type="monotone"
                dataKey="primary_value"
                name={draft.primary_series_label_vi}
                stroke="#2457D6"
                strokeWidth={2}
                dot={{ r: 2.5 }}
              />
              {hasComparison ? (
                <Line
                  type="monotone"
                  dataKey="comparison_value"
                  name={draft.comparison_series_label_vi ?? "Kỳ đối chiếu"}
                  stroke="#0F766E"
                  strokeWidth={2}
                  strokeDasharray="4 4"
                  dot={false}
                />
              ) : null}
            </ComposedChart>
          )}
        </ResponsiveContainer>
      </div>
    </div>
  );
}

function formatReportCellValue(
  key: string,
  val: string | number | null | undefined,
): string {
  if (val === null || val === undefined || val === "") {
    return "—";
  }
  if (typeof val === "number") {
    if (
      key.includes("revenue") ||
      key.includes("vnd") ||
      key.includes("predicted")
    ) {
      return formatCurrency(Math.round(val), "VND");
    }
    if (key.includes("pct") || key.includes("share")) {
      return `${val.toFixed(2).replace(".", ",")}%`;
    }
    return formatNumberVi(val);
  }
  return String(val);
}

export function AssistantReportDraftCard({
  draft,
}: {
  draft: AssistantReportDraft;
}) {
  const [savingTemplate, setSavingTemplate] = useState(false);
  const [savedNotice, setSavedNotice] = useState<string>("");
  const [saveError, setSaveError] = useState<string>("");

  const handleSaveTemplate = async () => {
    if (savingTemplate || Boolean(savedNotice)) return;
    setSavingTemplate(true);
    setSaveError("");
    try {
      const rawFilters = (draft.template_payload.filters ?? {}) as Partial<ReportFilterState>;
      const created = await createReportTemplate({
        template_name: draft.suggested_template_name,
        description: `Khởi tạo từ không gian Trợ lý phân tích (${draft.applied_filters_summary_vi})`,
        report_type: draft.report_type,
        default_format: "xlsx",
        filters: rawFilters,
        is_shared: false,
        change_note: "Lưu từ bản nháp trợ lý phân tích",
      });
      setSavedNotice(`Đã lưu mẫu "${created.template_name}" (v${created.current_version})`);
    } catch (err) {
      setSaveError(formatUserFacingError(err));
    } finally {
      setSavingTemplate(false);
    }
  };

  return (
    <div
      data-testid="assistant-report-draft"
      className="mt-4 rounded-xl border border-border bg-neutral/50 p-4"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <FileSpreadsheet
              className="h-4 w-4 text-secondary"
              aria-hidden="true"
            />
            <h4 className="text-sm font-semibold text-on-surface">
              {draft.title_vi}
            </h4>
            <Badge variant="default">
              {formatNumberVi(draft.total_rows)} dòng
            </Badge>
          </div>
          <p className="mt-0.5 text-xs text-text-secondary">
            {draft.applied_filters_summary_vi} · {draft.snapshot_label}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {draft.can_save_template ? (
            <Button
              type="button"
              size="sm"
              variant="outline"
              disabled={savingTemplate || Boolean(savedNotice)}
              onClick={() => void handleSaveTemplate()}
              data-testid="assistant-save-report-template-btn"
            >
              {savedNotice ? (
                <CheckCircle2
                  className="h-3.5 w-3.5 text-[#059669]"
                  aria-hidden="true"
                />
              ) : (
                <BookmarkPlus className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              <span>
                {savedNotice
                  ? "Đã lưu mẫu báo cáo"
                  : savingTemplate
                    ? "Đang lưu..."
                    : "Lưu thành mẫu báo cáo"}
              </span>
            </Button>
          ) : null}

          <Link
            href={draft.deep_link_href}
            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-xs font-medium text-primary hover:bg-primary-soft focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Mở tại trang Báo cáo</span>
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      </div>

      {savedNotice ? (
        <p className="mt-2 text-xs font-medium text-success-text" role="status">
          {savedNotice}
        </p>
      ) : null}
      {saveError ? (
        <p className="mt-2 text-xs font-medium text-danger-text" role="alert">
          {saveError}
        </p>
      ) : null}

      {draft.columns.length > 0 && draft.preview_rows.length > 0 ? (
        <div className="mt-3 overflow-x-auto rounded-lg border border-border bg-surface">
          <table className="min-w-full divide-y divide-border text-xs">
            <thead className="bg-surface-subtle">
              <tr>
                {draft.columns.map((col) => (
                  <th
                    key={col.key}
                    scope="col"
                    className={`px-3 py-2 font-semibold text-text-secondary ${
                      col.align === "right" ? "text-right" : "text-left"
                    }`}
                  >
                    {col.label_vi}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {draft.preview_rows.map((row, idx) => (
                <tr key={idx} className="hover:bg-neutral/60">
                  {draft.columns.map((col) => (
                    <td
                      key={col.key}
                      className={`px-3 py-2 text-on-surface ${
                        col.align === "right"
                          ? "text-right tabular-nums"
                          : "text-left"
                      }`}
                    >
                      {formatReportCellValue(col.key, row[col.key])}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}
    </div>
  );
}
