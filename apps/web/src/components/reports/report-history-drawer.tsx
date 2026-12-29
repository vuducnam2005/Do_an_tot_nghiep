"use client";

import { useCallback, useState } from "react";
import { Download, FileSpreadsheet, Loader2 } from "lucide-react";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { saveFile } from "@/components/shared/save-file";
import { Button } from "@/components/ui/button";
import { Pager } from "@/components/ui/pager";
import { SideDrawer } from "@/components/ui/side-drawer";
import { Skeleton } from "@/components/ui/skeleton";
import { downloadReportExportArtifact, fetchReportsWorkspace } from "@/lib/api/client";
import {
  formatDateTimeVi,
  formatFileSizeVi,
  formatForecastDateRangeVi,
} from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import type { ReportExportRunItem } from "@/types/reports";

const PAGE_SIZE = 12;

const UNFINISHED: Partial<Record<ReportExportRunItem["status"], string>> = {
  QUEUED: "Đang chờ tạo",
  RUNNING: "Đang tạo",
  FAILED: "Không tạo được",
};

function describeRun(run: ReportExportRunItem): string {
  const { start_date: from, end_date: to } = run.filters;
  return [
    from && to ? `Kỳ ${formatForecastDateRangeVi(from, to)}` : null,
    run.file_size_bytes ? formatFileSizeVi(run.file_size_bytes) : null,
  ]
    .filter(Boolean)
    .join(" · ");
}

/** Files made earlier, ready to download again. */
export function ReportHistoryDrawer({ onClose }: { onClose: () => void }) {
  const [page, setPage] = useState(1);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [failure, setFailure] = useState<string | null>(null);
  const { data, error, reload } = useRequest(
    "history",
    (signal) => fetchReportsWorkspace(signal),
    "Chưa tải được danh sách tệp đã xuất. Vui lòng thử lại.",
  );
  useRealtimeDomains(
    ["org_ops", "sales"],
    useCallback(() => {
      reload({ silent: true });
    }, [reload]),
  );
  const runs = data?.export_runs ?? [];
  const pages = Math.max(1, Math.ceil(runs.length / PAGE_SIZE));

  const download = async (run: ReportExportRunItem) => {
    setBusyId(run.export_id);
    setFailure(null);
    try {
      const file = await downloadReportExportArtifact(run.export_id);
      saveFile({ blob: file.blob, filename: run.artifact_filename ?? file.filename });
    } catch (reason) {
      setFailure(formatUserFacingError(reason, "Chưa tải được tệp này. Vui lòng thử lại."));
    } finally {
      setBusyId(null);
    }
  };

  return (
    <SideDrawer open title="Tệp đã xuất" onClose={onClose} testId="report-history">
      <div className="space-y-3">
        {failure ? <LoadError message={failure} /> : null}
        {error && !data ? (
          <LoadError message={error} onRetry={reload} />
        ) : !data ? (
          <Skeleton className="h-64 rounded-xl" />
        ) : runs.length === 0 ? (
          <EmptyNote title="Chưa có tệp nào">Tệp báo cáo bạn xuất sẽ được lưu tại đây.</EmptyNote>
        ) : (
          <>
            <ul className="divide-y divide-border">
              {runs.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE).map((run) => (
                <li key={run.export_id} className="flex items-center gap-3 py-3">
                  <span className="tone-green flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[var(--tone-soft)] text-[var(--tone-text)]">
                    <FileSpreadsheet className="h-4 w-4" aria-hidden="true" />
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="line-clamp-2 text-sm font-semibold text-on-surface">
                      {run.report_title}
                    </p>
                    <p className="text-xs text-text-secondary tabular-nums">
                      {formatDateTimeVi(run.created_at)}
                    </p>
                    <p className="text-xs text-text-secondary tabular-nums">{describeRun(run)}</p>
                  </div>
                  {run.has_download ? (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busyId !== null}
                      onClick={() => void download(run)}
                    >
                      {busyId === run.export_id ? (
                        <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                      ) : (
                        <Download className="h-4 w-4" aria-hidden="true" />
                      )}
                      Tải lại
                    </Button>
                  ) : (
                    <span className="text-xs text-text-secondary">
                      {UNFINISHED[run.status] ?? "Tệp đã hết hạn lưu"}
                    </span>
                  )}
                </li>
              ))}
            </ul>
            <Pager page={page} pages={pages} onPage={setPage} />
          </>
        )}
      </div>
    </SideDrawer>
  );
}
