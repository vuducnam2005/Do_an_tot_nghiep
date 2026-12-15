"use client";

import { useEffect, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  Download,
  FileSpreadsheet,
  Loader2,
  RefreshCw,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  areDashboardFiltersEqual,
  type DashboardFilterState,
} from "@/components/dashboard/dashboard-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  ApiClientError,
  downloadReportXlsx,
  fetchReportPreview,
} from "@/lib/api/client";
import { formatDateVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { OrgLocationItem } from "@/types/organization";

const COMPARE_LABELS: Record<DashboardFilterState["compareMode"], string> = {
  none: "Không so sánh",
  previous_period: "Kỳ liền trước",
  same_period_last_year: "Cùng kỳ năm trước",
};

const GRAIN_LABELS: Record<DashboardFilterState["grain"], string> = {
  day: "Theo ngày",
  week: "Theo tuần",
  month: "Theo tháng",
  year: "Theo năm",
};

export interface DashboardExportModalProps {
  open: boolean;
  onClose: () => void;
  appliedFilters: DashboardFilterState;
  draftFilters: DashboardFilterState;
  availableMinDate?: string;
  availableMaxDate?: string;
  orgLocations: readonly OrgLocationItem[];
  productOptions: ReadonlyArray<{ id: string; label: string }>;
  canViewCost: boolean;
  canViewOrg: boolean;
  canViewInventory: boolean;
  onExportComplete?: (info: { filename: string; bytes: number }) => void;
}

export function DashboardExportModal({
  open,
  onClose,
  appliedFilters,
  draftFilters,
  availableMinDate,
  availableMaxDate,
  orgLocations,
  productOptions,
  canViewCost,
  canViewOrg,
  canViewInventory,
  onExportComplete,
}: DashboardExportModalProps) {
  const [status, setStatus] = useState<
    "idle" | "generating" | "success" | "snapshot_changed" | "error"
  >("idle");
  const [message, setMessage] = useState("");
  const [downloadedFile, setDownloadedFile] = useState<{
    filename: string;
    bytes: number;
  } | null>(null);

  useEffect(() => {
    if (!open) {
      return;
    }
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape" && status !== "generating") {
        onClose();
      }
    };
    document.addEventListener("keydown", handleKeyDown);
    return () => document.removeEventListener("keydown", handleKeyDown);
  }, [onClose, open, status]);

  if (!open) {
    return null;
  }

  const isDraftDifferent = !areDashboardFiltersEqual(
    draftFilters,
    appliedFilters,
  );
  const effectiveStart = appliedFilters.startDate || availableMinDate || "";
  const effectiveEnd = appliedFilters.endDate || availableMaxDate || "";
  const locationLabel = appliedFilters.locationId
    ? (orgLocations.find((l) => l.location_id === appliedFilters.locationId)
        ?.location_name ?? appliedFilters.locationId)
    : canViewOrg && orgLocations.length > 0
      ? "Tất cả chi nhánh được phép"
      : "Phạm vi hiện hành";
  const productLabel = appliedFilters.productId
    ? (productOptions.find((p) => p.id === appliedFilters.productId)?.label ??
      appliedFilters.productId)
    : "Tất cả sản phẩm";

  const includedSheets: Array<{ name: string; desc: string }> = [
    {
      name: "Tổng quan",
      desc: "KPI chính, biểu đồ xu hướng, biểu đồ cơ cấu, điểm cần chú ý và liên kết nội bộ",
    },
    {
      name: "Xu hướng",
      desc: "Chuỗi doanh thu, đơn hàng, số lượng, giá trị đơn trung bình và đối chiếu kỳ",
    },
    {
      name: "Sản phẩm",
      desc: canViewCost
        ? "Đầy đủ mặt hàng sau lọc kèm tỷ trọng, tăng giảm, giá vốn, lãi gộp và biên lãi"
        : "Đầy đủ mặt hàng sau lọc kèm doanh thu, số lượng, tỷ trọng và tăng giảm",
    },
    {
      name: "Nhóm hàng",
      desc: "Đóng góp từng nhóm hàng đối soát 100% kèm biểu đồ xếp hạng",
    },
  ];
  if (canViewOrg) {
    includedSheets.push({
      name: "Chi nhánh",
      desc: "Hiệu suất theo chi nhánh và phần chưa gán chi nhánh để tổng khớp",
    });
  }
  if (canViewInventory) {
    includedSheets.push({
      name: "Tồn kho & hạn dùng",
      desc: "Tồn hiện tại và trạng thái lô/hạn dùng tại thời điểm đánh giá riêng",
    });
  }
  includedSheets.push(
    {
      name: "Việc ưu tiên",
      desc: "Danh sách đầu việc nên xử lý kèm mức ưu tiên, căn cứ và bước tiếp theo",
    },
    {
      name: "Thông tin báo cáo",
      desc: "Bộ lọc đã áp dụng, định nghĩa chỉ số, quy tắc làm tròn và phiên bản đối chiếu",
    },
  );

  const runExecutiveExport = async () => {
    if (status === "generating") {
      return;
    }
    setStatus("generating");
    setMessage("");
    setDownloadedFile(null);

    const reportGrain =
      appliedFilters.grain === "week" || appliedFilters.grain === "month"
        ? appliedFilters.grain
        : undefined;

    const queryParams = {
      reportType: "executive_overview" as const,
      startDate: appliedFilters.startDate || undefined,
      endDate: appliedFilters.endDate || undefined,
      category: appliedFilters.category || undefined,
      channel: appliedFilters.channel || undefined,
      productId: appliedFilters.productId || undefined,
      locationId: appliedFilters.locationId || undefined,
      grain: reportGrain,
      compareMode: appliedFilters.compareMode,
    };

    try {
      const preview = await fetchReportPreview({
        ...queryParams,
        page: 1,
        pageSize: 10,
      });

      const result = await downloadReportXlsx({
        ...queryParams,
        expectedSnapshotToken: preview.snapshot_token,
        recordHistory: true,
      });

      const blobUrl = URL.createObjectURL(result.blob);
      const anchor = document.createElement("a");
      anchor.href = blobUrl;
      anchor.download = result.filename;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      window.setTimeout(() => URL.revokeObjectURL(blobUrl), 1500);

      const info = { filename: result.filename, bytes: result.blob.size };
      setDownloadedFile(info);
      setStatus("success");
      setMessage(`Đã tạo và tải xuống tệp ${result.filename}.`);
      onExportComplete?.(info);
    } catch (error) {
      if (
        error instanceof ApiClientError &&
        error.errorCode === "REPORT_SNAPSHOT_CHANGED"
      ) {
        setStatus("snapshot_changed");
        setMessage(
          "Dữ liệu hệ thống vừa cập nhật so với thời điểm đối chiếu. Vui lòng xác nhận để tạo lại theo phiên bản mới nhất.",
        );
      } else {
        setStatus("error");
        setMessage(
          formatUserFacingError(
            error,
            "Không thể tạo báo cáo tổng quan Excel lúc này. Vui lòng thử lại.",
          ),
        );
      }
    }
  };

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-navy-900/50 p-4"
      role="presentation"
      onClick={(event) => {
        if (event.target === event.currentTarget && status !== "generating") {
          onClose();
        }
      }}
    >
      <div
        role="dialog"
        aria-modal="true"
        aria-labelledby="executive-export-modal-title"
        data-testid="dashboard-executive-export-modal"
        className="flex max-h-[90vh] w-full max-w-xl flex-col overflow-hidden rounded-2xl border border-border bg-surface shadow-2xl"
      >
        <div className="flex items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div className="flex items-start gap-3">
            <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-primary-soft text-primary">
              <FileSpreadsheet className="h-5 w-5" aria-hidden="true" />
            </div>
            <div>
              <h2
                id="executive-export-modal-title"
                className="text-base font-bold text-navy-900"
              >
                Xuất Báo cáo tổng quan quản trị (.xlsx)
              </h2>
              <p className="mt-0.5 text-xs text-text-secondary">
                Kiểm tra lại phạm vi đang áp dụng và nội dung trang tính trước khi tải xuống.
              </p>
            </div>
          </div>

          <button
            type="button"
            disabled={status === "generating"}
            aria-label="Đóng hộp thoại xuất báo cáo"
            onClick={onClose}
            className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg text-text-secondary hover:bg-neutral disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto px-5 py-4 text-xs">
          {isDraftDifferent ? (
            <div
              role="note"
              className="flex items-start gap-2 rounded-xl border border-warning-border bg-warning-bg/70 px-3.5 py-2.5 text-warning-text"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <span>
                Bạn đang có chỉnh sửa bộ lọc chưa bấm <strong>Áp dụng</strong>.
                Tệp Excel sẽ xuất theo <strong>bộ lọc đã áp dụng</strong> đang hiển thị bên dưới để đảm bảo khớp số liệu trên màn hình.
              </span>
            </div>
          ) : null}

          {/* Scope Summary Grid */}
          <div className="rounded-xl border border-border bg-neutral/60 p-3.5">
            <p className="font-semibold text-navy-900">
              Phạm vi áp dụng trong báo cáo
            </p>
            <dl className="mt-2.5 grid grid-cols-1 gap-x-4 gap-y-2 sm:grid-cols-2">
              <div>
                <dt className="text-[11px] text-text-muted">Kỳ dữ liệu</dt>
                <dd className="font-semibold text-on-surface tabular-nums">
                  {effectiveStart && effectiveEnd
                    ? `${formatDateVi(effectiveStart)} – ${formatDateVi(effectiveEnd)}`
                    : "Toàn bộ kỳ dữ liệu"}
                </dd>
              </div>
              <div>
                <dt className="text-[11px] text-text-muted">Chi nhánh</dt>
                <dd className="font-semibold text-on-surface">{locationLabel}</dd>
              </div>
              <div>
                <dt className="text-[11px] text-text-muted">Đối chiếu &amp; Nhịp</dt>
                <dd className="font-medium text-on-surface">
                  {COMPARE_LABELS[appliedFilters.compareMode]} ·{" "}
                  {GRAIN_LABELS[appliedFilters.grain]}
                </dd>
              </div>
              <div>
                <dt className="text-[11px] text-text-muted">Nhóm hàng / Kênh</dt>
                <dd className="font-medium text-on-surface">
                  {appliedFilters.category || "Tất cả nhóm hàng"}
                  {appliedFilters.channel ? ` · ${appliedFilters.channel}` : ""}
                </dd>
              </div>
              {appliedFilters.productId ? (
                <div className="sm:col-span-2">
                  <dt className="text-[11px] text-text-muted">Sản phẩm</dt>
                  <dd className="font-medium text-on-surface">{productLabel}</dd>
                </div>
              ) : null}
            </dl>
          </div>

          {/* Sheets Preview */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <p className="font-semibold text-navy-900">
                Nội dung tệp Excel ({includedSheets.length} trang tính)
              </p>
              <Badge variant={canViewCost ? "teal" : "neutral"}>
                {canViewCost ? "Bao gồm giá vốn & lãi gộp" : "Ẩn cột giá vốn theo quyền"}
              </Badge>
            </div>
            <ul className="divide-y divide-border rounded-xl border border-border bg-surface">
              {includedSheets.map((sheet, idx) => (
                <li
                  key={sheet.name}
                  className="flex items-start gap-2.5 px-3 py-2"
                >
                  <span className="mt-0.5 inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-md bg-primary-soft text-[11px] font-bold text-primary tabular-nums">
                    {idx + 1}
                  </span>
                  <div className="min-w-0">
                    <p className="font-semibold text-on-surface">{sheet.name}</p>
                    <p className="text-[11px] text-text-secondary">{sheet.desc}</p>
                  </div>
                </li>
              ))}
            </ul>
          </div>

          <div className="flex items-start gap-2 text-[11px] text-text-muted">
            <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-secondary" aria-hidden="true" />
            <span>
              Tệp được đối chiếu phiên bản dữ liệu trước khi tải và lưu vào lịch sử xuất báo cáo.
            </span>
          </div>

          {/* Runtime Status Banners */}
          {status === "success" && downloadedFile ? (
            <div
              role="status"
              data-testid="dashboard-executive-export-success"
              className="flex items-start gap-2 rounded-xl border border-success-border bg-success-bg px-3.5 py-2.5 text-success-text"
            >
              <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
              <div>
                <p className="font-semibold">{message}</p>
                <p className="mt-0.5 text-[11px]">
                  Dung lượng:{" "}
                  {(downloadedFile.bytes / 1024).toLocaleString("vi-VN", {
                    maximumFractionDigits: 1,
                  })}{" "}
                  KB
                </p>
              </div>
            </div>
          ) : null}

          {status === "snapshot_changed" ? (
            <div
              role="alert"
              className="flex flex-col gap-2 rounded-xl border border-warning-border bg-warning-bg px-3.5 py-2.5 text-warning-text"
            >
              <p className="font-medium">{message}</p>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void runExecutiveExport()}
                className="self-start"
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Cập nhật phiên bản mới &amp; xuất lại</span>
              </Button>
            </div>
          ) : null}

          {status === "error" ? (
            <div
              role="alert"
              className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-danger-border bg-danger-bg px-3.5 py-2.5 text-danger-text"
            >
              <span>{message}</span>
              <Button
                type="button"
                variant="outline"
                size="sm"
                onClick={() => void runExecutiveExport()}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          ) : null}
        </div>

        <div className="flex items-center justify-end gap-2 border-t border-border bg-surface px-5 py-3">
          <Button
            type="button"
            variant="outline"
            size="sm"
            onClick={onClose}
            disabled={status === "generating"}
          >
            {status === "success" ? "Đóng" : "Hủy"}
          </Button>
          <Button
            type="button"
            variant="primary"
            size="sm"
            data-testid="dashboard-confirm-executive-export-btn"
            disabled={status === "generating"}
            onClick={() => void runExecutiveExport()}
          >
            {status === "generating" ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                <span>Đang tạo báo cáo...</span>
              </>
            ) : (
              <>
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                <span>
                  {status === "success" ? "Tải lại tệp Excel" : "Tạo và tải Excel (.xlsx)"}
                </span>
              </>
            )}
          </Button>
        </div>
      </div>
    </div>
  );
}
