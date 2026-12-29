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
  formatCatalogPriceVi,
  getProductRowActionMeta,
  getProductStatusMeta,
} from "@/components/products/product-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import {
  fetchProductImportErrors,
  postProductImportCommit,
  postProductImportPreview,
} from "@/lib/api/client";
import { formatNumberVi } from "@/lib/formatters/retail";
import { mapFieldNameToLabel } from "@/lib/plain-language";
import type {
  ProductImportBatchSummary,
  ProductImportErrorListResponse,
  ProductImportPreviewResponse,
} from "@/types/products";

interface ProductImportWizardProps {
  isOpen: boolean;
  canWrite: boolean;
  onClose: () => void;
  onCommitted: (batch: ProductImportBatchSummary) => void;
}

const MAX_CSV_SIZE_BYTES = 2 * 1024 * 1024;
const ERROR_PAGE_SIZE = 25;

export function ProductImportWizard({
  isOpen,
  canWrite,
  onClose,
  onCommitted,
}: ProductImportWizardProps) {
  const [sourceConfirmed, setSourceConfirmed] = useState(false);
  const [selectedFileName, setSelectedFileName] = useState("");
  const [isPreviewLoading, setIsPreviewLoading] = useState(false);
  const [isCommitLoading, setIsCommitLoading] = useState(false);
  const [isErrorPageLoading, setIsErrorPageLoading] = useState(false);
  const [wizardError, setWizardError] = useState("");
  const [preview, setPreview] = useState<ProductImportPreviewResponse | null>(null);
  const [errorPageData, setErrorPageData] = useState<ProductImportErrorListResponse | null>(null);
  const [committedBatch, setCommittedBatch] = useState<ProductImportBatchSummary | null>(null);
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
      const result = await postProductImportPreview({
        filename: file.name,
        csv_text: csvText,
        source_profile: "standard_retail_vnd",
        source_confirmed: sourceConfirmed,
      });
      setPreview(result);
      if (result.error_rows > 0) {
        const errorsResp = await fetchProductImportErrors(result.import_id, 1, ERROR_PAGE_SIZE);
        setErrorPageData(errorsResp);
      }
    } catch (error) {
      setWizardError(
        formatCatalogActionError(error, "Không thể kiểm tra tệp CSV danh mục sản phẩm."),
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
      const resp = await fetchProductImportErrors(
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
      const resp = await postProductImportCommit(preview.import_id);
      setCommittedBatch(resp.batch);
      onCommitted(resp.batch);
    } catch (error) {
      setWizardError(
        formatCatalogActionError(error, "Không thể xác nhận nhập danh mục sản phẩm."),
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
      aria-labelledby="product-import-wizard-title"
    >
      <div className="max-h-[92vh] w-full max-w-4xl overflow-y-auto rounded-2xl border border-[#e2e8f0] bg-white p-6 shadow-xl">
        <div className="flex items-start justify-between gap-4 border-b border-[#e2e8f0] pb-4">
          <div>
            <h2
              id="product-import-wizard-title"
              className="text-lg font-semibold text-[#0f172a]"
            >
              Nhập danh mục sản phẩm từ tệp CSV
            </h2>
            <p className="mt-1 text-sm text-[#64748b]">
              Kiểm tra định dạng, phát hiện trùng lặp và xem trước từng dòng trước khi lưu vào hệ thống.
            </p>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            onClick={handleClose}
            aria-label="Đóng cửa sổ nhập tệp"
          >
            <X className="h-4 w-4" />
          </Button>
        </div>

        <div className="mt-5 space-y-5">
          {!committedBatch ? (
            <div className="space-y-4 rounded-xl border border-[#e2e8f0] bg-[#f8fafc] p-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="text-sm text-[#334155]">
                  <p className="font-medium text-[#0f172a]">Chuẩn tệp danh mục sản phẩm (VND)</p>
                  <p className="mt-0.5 text-xs text-[#64748b]">
                    Cột bắt buộc: mã sản phẩm, tên sản phẩm. Hỗ trợ giá bán (hoặc giá niêm yết), giá vốn, danh mục, đơn vị, tồn ban đầu, mức tối thiểu và trạng thái.
                  </p>
                </div>
                <a
                  href="/templates/products-import-template.csv"
                  download="mau_danh_muc_san_pham.csv"
                  className="inline-flex items-center rounded-lg border border-[#e2e8f0] bg-white px-3 py-1.5 text-xs font-medium text-[#0f172a] hover:bg-[#f1f5f9]"
                >
                  <Download className="mr-1.5 h-3.5 w-3.5" />
                  Tải tệp mẫu CSV
                </a>
              </div>

              <label className="flex items-start gap-2.5 rounded-lg border border-[#e2e8f0] bg-white p-3 text-sm text-[#0f172a]">
                <input
                  id="product-import-source-confirmed"
                  type="checkbox"
                  checked={sourceConfirmed}
                  onChange={(event) => {
                    setSourceConfirmed(event.target.checked);
                    setWizardError("");
                  }}
                  className="mt-0.5 h-4 w-4 rounded border-[#cbd5e1] text-[#1e40af] focus:ring-[#1e40af]"
                />
                <span>
                  Tôi xác nhận tệp danh mục này thuộc nguồn chuẩn hiện hành (tiền tệ VND) và đồng ý kiểm tra chống trùng trước khi lưu.
                </span>
              </label>

              <div className="flex flex-wrap items-center gap-3">
                <input
                  ref={fileInputRef}
                  id="product-import-file-input"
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
                      Chọn tệp CSV để kiểm tra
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
            <div className="rounded-xl border border-[#bbf7d0] bg-[#f0fdf4] p-5">
              <div className="flex items-start gap-3">
                <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-[#15803d]" />
                <div className="space-y-1.5">
                  <Badge variant="success">Đã lưu</Badge>
                  <p className="text-base font-semibold text-[#14532d]">
                    Đã nhập danh mục sản phẩm thành công
                  </p>
                  <p className="text-sm text-[#166534]">
                    Thêm mới {formatNumberVi(committedBatch.inserted_products_count)} sản phẩm, bổ sung thông tin{" "}
                    {formatNumberVi(committedBatch.repaired_products_count)} sản phẩm, khởi tạo tồn kho cho{" "}
                    {formatNumberVi(committedBatch.stock_initialized_count)} sản phẩm, bỏ qua{" "}
                    {formatNumberVi(committedBatch.skipped_duplicate_products_count)} dòng trùng khớp.
                  </p>
                </div>
              </div>
              <div className="mt-4 flex flex-wrap justify-end gap-2">
                <Button type="button" variant="outline" onClick={resetWizard}>
                  Nhập tệp khác
                </Button>
                <Button type="button" onClick={handleClose}>
                  Xem danh mục sản phẩm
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
                {preview.repaired_products_count > 0 ? (
                  <Badge variant="teal">
                    Bổ sung {formatNumberVi(preview.repaired_products_count)} sản phẩm
                  </Badge>
                ) : null}
              </div>

              <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
                <div className="rounded-xl border border-[#e2e8f0] bg-[#f8fafc] p-3">
                  <p className="text-xs text-[#64748b]">Tổng số dòng</p>
                  <p className="mt-1 font-mono text-lg font-semibold text-[#0f172a]">
                    {formatNumberVi(preview.total_rows)}
                  </p>
                </div>
                <div className="rounded-xl border border-[#e2e8f0] bg-[#f0fdf4] p-3">
                  <p className="text-xs text-[#15803d]">Sản phẩm mới</p>
                  <p className="mt-1 font-mono text-lg font-semibold text-[#14532d]">
                    {formatNumberVi(preview.new_products_count)}
                  </p>
                </div>
                <div className="rounded-xl border border-[#99f6e4] bg-[#f0fdfa] p-3">
                  <p className="text-xs text-[#0f766e]">Bổ sung thiếu</p>
                  <p className="mt-1 font-mono text-lg font-semibold text-[#115e59]">
                    {formatNumberVi(preview.repaired_products_count)}
                  </p>
                </div>
                <div className="rounded-xl border border-[#e2e8f0] bg-[#f8fafc] p-3">
                  <p className="text-xs text-[#64748b]">Trùng bỏ qua</p>
                  <p className="mt-1 font-mono text-lg font-semibold text-[#334155]">
                    {formatNumberVi(preview.duplicate_products_count)}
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
                    Danh sách dòng cần sửa trước khi nhập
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
                          <th className="px-3 py-2 font-medium">Mã sản phẩm</th>
                          <th className="px-3 py-2 font-medium">Tên sản phẩm</th>
                          <th className="px-3 py-2 font-medium">Danh mục</th>
                          <th className="px-3 py-2 font-medium text-right">Giá bán</th>
                          <th className="px-3 py-2 font-medium text-right">Tồn ban đầu</th>
                          <th className="px-3 py-2 font-medium">Trạng thái</th>
                          <th className="px-3 py-2 font-medium">Xử lý</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#e2e8f0] bg-white text-[#0f172a]">
                        {preview.preview_rows.map((row) => {
                          const statusMeta = getProductStatusMeta(row.status);
                          const actionMeta = getProductRowActionMeta(row.row_action);
                          return (
                            <tr key={`${row.row_number}-${row.external_product_id}`}>
                              <td className="px-3 py-2 font-mono">{row.row_number}</td>
                              <td className="px-3 py-2 font-mono">{row.external_product_id}</td>
                              <td className="px-3 py-2 font-medium">{row.product_name}</td>
                              <td className="px-3 py-2">{row.category}</td>
                              <td className="px-3 py-2 text-right font-mono">
                                {formatCatalogPriceVi(row.selling_price)}
                              </td>
                              <td className="px-3 py-2 text-right font-mono">
                                {formatNumberVi(row.initial_stock)}
                              </td>
                              <td className="px-3 py-2">
                                <Badge variant={statusMeta.variant}>{statusMeta.label}</Badge>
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
                      Đang lưu danh mục...
                    </>
                  ) : (
                    "Xác nhận nhập danh mục"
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
