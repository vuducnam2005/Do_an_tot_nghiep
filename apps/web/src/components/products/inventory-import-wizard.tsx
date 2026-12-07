"use client";

import { useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Download,
  FileSpreadsheet,
  FileWarning,
  Loader2,
  Upload,
  X,
} from "lucide-react";
import {
  formatCatalogActionError,
  getInventoryRowActionMeta,
} from "@/components/products/product-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  fetchInventoryImportErrors,
  postInventoryImportCommit,
  postInventoryImportPreview,
} from "@/lib/api/client";
import { formatDateVi, formatNumberVi } from "@/lib/formatters/retail";
import { mapFieldNameToLabel } from "@/lib/plain-language";
import type {
  InventoryImportBatchSummary,
  InventoryImportErrorListResponse,
  InventoryImportPreviewResponse,
} from "@/types/products";

interface InventoryImportWizardProps {
  isOpen: boolean;
  canWrite: boolean;
  onClose: () => void;
  onCommitted: (batch: InventoryImportBatchSummary) => void;
}

const MAX_CSV_SIZE_BYTES = 2 * 1024 * 1024;
const ERROR_PAGE_SIZE = 25;

export function InventoryImportWizard({
  isOpen,
  canWrite,
  onClose,
  onCommitted,
}: InventoryImportWizardProps) {
  const [sourceConfirmed, setSourceConfirmed] = useState(false);
  const [selectedFileName, setSelectedFileName] = useState("");
  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [isCommitLoading, setIsCommitLoading] = useState(false);
  const [isErrorPageLoading, setIsErrorPageLoading] = useState(false);
  const [wizardError, setWizardError] = useState("");
  const [preview, setPreview] = useState<InventoryImportPreviewResponse | null>(null);
  const [errorPageData, setErrorPageData] = useState<InventoryImportErrorListResponse | null>(null);
  const [committedBatch, setCommittedBatch] = useState<InventoryImportBatchSummary | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  if (!isOpen) {
    return null;
  }

  const resetWizard = () => {
    setSourceConfirmed(false);
    setSelectedFileName("");
    setIsPreviewLoading(false);
    setIsCommitLoading(false);
    setIsErrorPageLoading(false);
    setWizardError("");
    setPreview(null);
    setErrorPageData(null);
    setCommittedBatch(null);
    if (fileInputRef.current) {
      fileInputRef.current.value = "";
    }
  };

  const handleClose = () => {
    resetWizard();
    onClose();
  };

  const handleFileChange = async (file: File | null) => {
    if (!file || !canWrite) {
      return;
    }
    if (!sourceConfirmed) {
      setWizardError("Vui lòng đánh dấu xác nhận nguồn dữ liệu trước khi chọn tệp CSV.");
      return;
    }
    if (!file.name.toLowerCase().endsWith(".csv")) {
      setWizardError("Hệ thống chỉ chấp nhận tệp định dạng CSV (.csv).");
      return;
    }
    if (file.size <= 0 || file.size > MAX_CSV_SIZE_BYTES) {
      setWizardError("Dung lượng tệp CSV phải từ 1 byte đến tối đa 2 MB.");
      return;
    }

    setSelectedFileName(file.name);
    setWizardError("");
    setPreview(null);
    setErrorPageData(null);
    setCommittedBatch(null);
    setIsPreviewLoading(true);

    try {
      const csvText = await file.text();
      const result = await postInventoryImportPreview({
        filename: file.name,
        csv_text: csvText,
        source_profile: "standard_retail_vnd",
        source_confirmed: sourceConfirmed,
      });
      setPreview(result);
      if (result.error_rows > 0) {
        const errorsResp = await fetchInventoryImportErrors(
          result.import_id,
          1,
          ERROR_PAGE_SIZE,
        );
        setErrorPageData(errorsResp);
      }
    } catch (error) {
      setWizardError(
        formatCatalogActionError(error, "Không thể kiểm tra tệp CSV tồn kho."),
      );
    } finally {
      setIsPreviewLoading(false);
    }
  };

  const handleErrorPageChange = async (nextPage: number) => {
    if (!preview || isErrorPageLoading) {
      return;
    }
    setIsErrorPageLoading(true);
    try {
      const resp = await fetchInventoryImportErrors(
        preview.import_id,
        nextPage,
        ERROR_PAGE_SIZE,
      );
      setErrorPageData(resp);
    } catch (error) {
      setWizardError(
        formatCatalogActionError(error, "Không thể tải danh sách lỗi tiếp theo."),
      );
    } finally {
      setIsErrorPageLoading(false);
    }
  };

  const handleCommit = async () => {
    if (!preview || !preview.can_commit || isCommitLoading || !canWrite) {
      return;
    }
    setIsCommitLoading(true);
    setWizardError("");
    try {
      const resp = await postInventoryImportCommit(preview.import_id);
      setCommittedBatch(resp.batch);
      onCommitted(resp.batch);
    } catch (error) {
      setWizardError(
        formatCatalogActionError(error, "Không thể xác nhận cập nhật tồn kho."),
      );
    } finally {
      setIsCommitLoading(false);
    }
  };

  const activeErrorItems = errorPageData?.items ?? preview?.errors_preview ?? [];

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/40 p-4 backdrop-blur-[2px]"
      role="dialog"
      aria-modal="true"
      aria-labelledby="inventory-import-wizard-title"
    >
      <div className="max-h-[92vh] w-full max-w-4xl overflow-y-auto rounded-2xl border border-[#e2e8f0] bg-white p-6 shadow-xl">
        <div className="flex items-start justify-between gap-4 border-b border-[#e2e8f0] pb-4">
          <div>
            <h2
              id="inventory-import-wizard-title"
              className="text-lg font-semibold text-[#0f172a]"
            >
              Nhập tồn kho từ tệp CSV
            </h2>
            <p className="mt-1 text-sm text-[#64748b]">
              Kiểm tra ngày chốt, mã sản phẩm, địa điểm kho và số lượng tồn trước khi lưu lịch sử điều chỉnh.
            </p>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={handleClose}
            aria-label="Đóng cửa sổ nhập tồn kho"
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        <div className="mt-5 space-y-5">
          {!committedBatch ? (
            <div className="space-y-4 rounded-xl border border-[#e2e8f0] bg-[#f8fafc] p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="text-sm text-[#334155]">
                  <p className="font-medium text-[#0f172a]">Chuẩn tệp tồn kho theo ngày &amp; kho (VND)</p>
                  <p className="mt-0.5 text-xs text-[#64748b]">
                    Thông tin cần có: ngày chốt, mã sản phẩm đang có trong danh mục, địa điểm kho, số lượng tồn, ngưỡng tối thiểu, đơn vị và tiền tệ.
                  </p>
                </div>
                <a
                  href="/templates/inventory-snapshot-template.csv"
                  download="mau_ton_kho.csv"
                  className="inline-flex items-center rounded-lg border border-[#e2e8f0] bg-white px-3 py-1.5 text-xs font-medium text-[#0f172a] hover:bg-[#f1f5f9]"
                >
                  <Download className="mr-1.5 h-3.5 w-3.5" />
                  Tải tệp mẫu tồn kho
                </a>
              </div>

              <label className="flex items-start gap-2.5 rounded-lg border border-[#e2e8f0] bg-white p-3 text-sm text-[#0f172a]">
                <input
                  id="inventory-import-source-confirmed"
                  type="checkbox"
                  checked={sourceConfirmed}
                  onChange={(event) => {
                    setSourceConfirmed(event.target.checked);
                    setWizardError("");
                  }}
                  className="mt-0.5 h-4 w-4 rounded border-[#cbd5e1] text-[#1e40af] focus:ring-[#1e40af]"
                />
                <span>
                  Tôi xác nhận tệp tồn kho này dùng đơn vị tiền tệ VND, số lượng không âm và đồng ý kiểm tra đối chiếu mã sản phẩm trước khi cập nhật.
                </span>
              </label>

              <div className="flex flex-wrap items-center gap-3">
                <input
                  ref={fileInputRef}
                  id="inventory-import-file-input"
                  type="file"
                  accept=".csv,text/csv"
                  disabled={!sourceConfirmed || isPreviewLoading}
                  onChange={(event) => {
                    const file = event.target.files?.[0] ?? null;
                    void handleFileChange(file);
                  }}
                  className="hidden"
                />
                <Button
                  type="button"
                  disabled={!sourceConfirmed || isPreviewLoading}
                  onClick={() => fileInputRef.current?.click()}
                >
                  {isPreviewLoading ? (
                    <>
                      <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                      Đang kiểm tra tệp...
                    </>
                  ) : (
                    <>
                      <Upload className="mr-2 h-4 w-4" />
                      Chọn tệp tồn kho để kiểm tra
                    </>
                  )}
                </Button>
                {selectedFileName ? (
                  <span className="inline-flex items-center gap-1.5 text-sm text-[#475569]">
                    <FileSpreadsheet className="h-4 w-4 text-[#1e40af]" />
                    {selectedFileName}
                  </span>
                ) : null}
              </div>
            </div>
          ) : (
            <div className="space-y-4 rounded-xl border border-[#bbf7d0] bg-[#f0fdf4] p-5">
              <div className="flex items-start gap-3">
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-[#15803d]" />
                <div className="space-y-1.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge variant="success">Đã lưu</Badge>
                    <Badge variant="teal">Đã cập nhật tồn kho</Badge>
                  </div>
                  <p className="text-base font-semibold text-[#14532d]">
                    Đã cập nhật tồn kho thành công
                  </p>
                  <p className="text-sm text-[#166534]">
                    Cập nhật {formatNumberVi(committedBatch.updated_products_count)} sản phẩm trên{" "}
                    {formatNumberVi(committedBatch.locations_count)} địa điểm kho, tạo{" "}
                    {formatNumberVi(committedBatch.adjustments_created_count)} lịch sử điều chỉnh và bỏ qua{" "}
                    {formatNumberVi(committedBatch.duplicate_rows_count)} dòng trùng mốc.
                  </p>
                </div>
              </div>
              <div className="flex flex-wrap justify-end gap-2">
                <Button type="button" variant="outline" onClick={resetWizard}>
                  Nhập tệp khác
                </Button>
                <Button type="button" onClick={handleClose}>
                  Xem tồn kho hiện tại
                </Button>
              </div>
            </div>
          )}

          {wizardError ? (
            <div
              role="alert"
              className="flex items-start gap-2 rounded-lg border border-[#fecaca] bg-[#fef2f2] px-3 py-2.5 text-sm text-[#b91c1c]"
            >
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>{wizardError}</span>
            </div>
          ) : null}

          {preview && !committedBatch ? (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center gap-2">
                <Badge variant={preview.can_commit ? "success" : "danger"}>Đã kiểm tra</Badge>
                <span className="text-xs text-[#64748b]">
                  {preview.snapshot_date_max
                    ? `Mốc ngày chốt: ${formatDateVi(preview.snapshot_date_max)}`
                    : ""}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                <div className="rounded-xl border border-[#e2e8f0] bg-[#f8fafc] p-3">
                  <p className="text-xs text-[#64748b]">Tổng số dòng</p>
                  <p className="mt-1 font-mono text-lg font-semibold text-[#0f172a]">
                    {formatNumberVi(preview.total_rows)}
                  </p>
                </div>
                <div className="rounded-xl border border-[#e2e8f0] bg-[#f0fdf4] p-3">
                  <p className="text-xs text-[#15803d]">Dòng cập nhật ({formatNumberVi(preview.locations_count)} kho)</p>
                  <p className="mt-1 font-mono text-lg font-semibold text-[#14532d]">
                    {formatNumberVi(preview.new_snapshots_count)}
                  </p>
                </div>
                <div className="rounded-xl border border-[#e2e8f0] bg-[#f8fafc] p-3">
                  <p className="text-xs text-[#64748b]">Tổng số lượng tệp</p>
                  <p className="mt-1 font-mono text-lg font-semibold text-[#0f172a]">
                    {formatNumberVi(preview.total_quantity_in_file)}
                  </p>
                </div>
                <div className="rounded-xl border border-[#e2e8f0] bg-[#fef2f2] p-3">
                  <p className="text-xs text-[#b91c1c]">Dòng lỗi / xung đột</p>
                  <p className="mt-1 font-mono text-lg font-semibold text-[#991b1b]">
                    {formatNumberVi(preview.error_rows)}
                  </p>
                </div>
              </div>

              {preview.warnings.length > 0 ? (
                <div className="space-y-1.5 rounded-xl border border-[#fde68a] bg-[#fffbeb] p-3 text-sm text-[#92400e]">
                  {preview.warnings.map((warn) => (
                    <p key={warn.code} className="flex items-start gap-2">
                      <FileWarning className="mt-0.5 h-4 w-4 shrink-0" />
                      <span>{warn.message}</span>
                    </p>
                  ))}
                </div>
              ) : null}

              {activeErrorItems.length > 0 ? (
                <div className="space-y-2">
                  <h3 className="text-sm font-semibold text-[#b91c1c]">
                    Danh sách dòng cần sửa trước khi cập nhật
                  </h3>
                  <div className="overflow-x-auto rounded-xl border border-[#fecaca]">
                    <table className="min-w-full divide-y divide-[#fee2e2] text-left text-xs">
                      <thead className="bg-[#fef2f2] text-[#991b1b]">
                        <tr>
                          <th className="px-3 py-2 font-medium">Dòng</th>
                          <th className="px-3 py-2 font-medium">Mã sản phẩm</th>
                          <th className="px-3 py-2 font-medium">Trường dữ liệu</th>
                          <th className="px-3 py-2 font-medium">Chi tiết lỗi</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#fee2e2] bg-white text-[#0f172a]">
                        {activeErrorItems.map((err, idx) => (
                          <tr key={`${err.row_number}-${err.field_name}-${idx}`}>
                            <td className="px-3 py-2 font-mono">{err.row_number}</td>
                            <td className="px-3 py-2 font-mono">
                              {err.product_id_ref || "—"}
                            </td>
                            <td className="px-3 py-2">
                              {err.field_name ? mapFieldNameToLabel(err.field_name) || err.field_name : "—"}
                            </td>
                            <td className="px-3 py-2 text-[#b91c1c]">{err.message}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  {errorPageData && errorPageData.total_pages > 1 ? (
                    <div className="flex items-center justify-between text-xs text-[#64748b]">
                      <span>
                        Trang {errorPageData.page} / {errorPageData.total_pages}
                      </span>
                      <div className="flex gap-1.5">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={errorPageData.page <= 1 || isErrorPageLoading}
                          onClick={() => void handleErrorPageChange(errorPageData.page - 1)}
                        >
                          <ChevronLeft className="h-3.5 w-3.5" />
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          disabled={
                            errorPageData.page >= errorPageData.total_pages ||
                            isErrorPageLoading
                          }
                          onClick={() => void handleErrorPageChange(errorPageData.page + 1)}
                        >
                          <ChevronRight className="h-3.5 w-3.5" />
                        </Button>
                      </div>
                    </div>
                  ) : null}
                </div>
              ) : null}

              {preview.preview_rows.length > 0 ? (
                <div className="space-y-2">
                  <h3 className="text-sm font-semibold text-[#0f172a]">
                    Xem trước dữ liệu hợp lệ ({formatNumberVi(preview.preview_rows.length)} dòng đầu)
                  </h3>
                  <div className="overflow-x-auto rounded-xl border border-[#e2e8f0]">
                    <table className="min-w-full divide-y divide-[#e2e8f0] text-left text-xs">
                      <thead className="bg-[#f8fafc] text-[#475569]">
                        <tr>
                          <th className="px-3 py-2 font-medium">Dòng</th>
                          <th className="px-3 py-2 font-medium">Ngày chốt</th>
                          <th className="px-3 py-2 font-medium">Sản phẩm</th>
                          <th className="px-3 py-2 font-medium">Địa điểm kho</th>
                          <th className="px-3 py-2 font-medium text-right">Tồn kho</th>
                          <th className="px-3 py-2 font-medium text-right">Cảnh báo</th>
                          <th className="px-3 py-2 font-medium">Xử lý</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#e2e8f0] bg-white text-[#0f172a]">
                        {preview.preview_rows.map((row) => {
                          const actionMeta = getInventoryRowActionMeta(row.row_action);
                          return (
                            <tr key={`${row.row_number}-${row.external_product_id}-${row.location}`}>
                              <td className="px-3 py-2 font-mono">{row.row_number}</td>
                              <td className="px-3 py-2 font-mono">{formatDateVi(row.snapshot_date)}</td>
                              <td className="px-3 py-2">
                                <p className="font-medium">{row.product_name}</p>
                                <p className="font-mono text-[11px] text-[#64748b]">
                                  {row.external_product_id}
                                </p>
                              </td>
                              <td className="px-3 py-2">{row.location}</td>
                              <td className="px-3 py-2 text-right font-mono font-semibold">
                                {formatNumberVi(row.quantity_on_hand)}
                              </td>
                              <td className="px-3 py-2 text-right font-mono">
                                {row.reorder_level !== null
                                  ? formatNumberVi(row.reorder_level)
                                  : "—"}
                              </td>
                              <td className="px-3 py-2">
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

              <div className="flex flex-wrap items-center justify-end gap-2 border-t border-[#e2e8f0] pt-4">
                <Button type="button" variant="outline" onClick={resetWizard}>
                  Chọn tệp khác
                </Button>
                <Button
                  type="button"
                  disabled={!preview.can_commit || isCommitLoading || !canWrite}
                  onClick={() => void handleCommit()}
                >
                  {isCommitLoading ? (
                    <>
                      <Loader2 className="mr-2 h-4 w-4 animate-spin" />
                      Đang cập nhật tồn kho...
                    </>
                  ) : (
                    "Xác nhận cập nhật tồn kho"
                  )}
                </Button>
              </div>
            </div>
          ) : null}
        </div>
      </div>
    </div>
  );
}
