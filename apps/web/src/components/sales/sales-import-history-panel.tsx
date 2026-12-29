"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Clock,
  Download,
  FileSearch,
  History,
  RefreshCw,
  X,
} from "lucide-react";
import {
  getImportStatusMeta,
  getPublishStatusMeta,
} from "@/components/sales/sales-helpers";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import {
  fetchSalesImportDetail,
  fetchSalesImports,
  getSalesImportErrorsCsvUrl,
  postSalesImportRetry,
} from "@/lib/api/client";
import {
  formatDateTimeVi,
  formatFileSizeVi,
  formatNumberVi,
} from "@/lib/formatters/retail";
import {
  formatUserFacingError,
  mapErrorCodeToLabel,
  sanitizeBusinessNote,
} from "@/lib/plain-language";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import type {
  SalesImportDetailResponse,
  SalesImportListResponse,
} from "@/types/sales";

interface SalesImportHistoryPanelProps {
  isAdmin: boolean;
  refreshNonce: number;
  initialInspectImportId?: string | null;
  onClearInitialInspect?: () => void;
  onRetryTriggered: () => void;
}

export function SalesImportHistoryPanel({
  isAdmin,
  refreshNonce,
  initialInspectImportId = null,
  onClearInitialInspect,
  onRetryTriggered,
}: SalesImportHistoryPanelProps) {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState<"loading" | "success" | "error">("loading");
  const [data, setData] = useState<SalesImportListResponse | null>(null);
  const [errorMsg, setErrorMsg] = useState("");
  const [retryingId, setRetryingId] = useState<string | null>(null);
  const [actionMsg, setActionMsg] = useState("");

  const [selectedDetail, setSelectedDetail] =
    useState<SalesImportDetailResponse | null>(null);
  const [isDetailLoading, setIsDetailLoading] = useState(false);

  const loadHistory = useCallback(
    async (targetPage: number, signal?: AbortSignal, options?: { silent?: boolean }) => {
      const silent = Boolean(options?.silent);
      if (!silent) {
        setStatus("loading");
        setErrorMsg("");
      }
      try {
        const response = await fetchSalesImports(targetPage, 10, signal);
        setData(response);
        setStatus("success");
        setErrorMsg("");
      } catch (error) {
        if (silent || (error instanceof DOMException && error.name === "AbortError")) {
          return;
        }
        setErrorMsg(
          formatUserFacingError(
            error,
            "Không thể tải dữ liệu. Vui lòng thử lại.",
          ),
        );
        setStatus("error");
      }
    },
    [],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadHistory(page, controller.signal);
    }, 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [page, refreshNonce, loadHistory]);

  useRealtimeDomains(
    ["sales", "org_ops"],
    () => {
      void loadHistory(page, undefined, { silent: true });
    },
    { debounceMs: 300 },
  );

  const handleInspect = useCallback(async (importId: string) => {
    setIsDetailLoading(true);
    setActionMsg("");
    try {
      const detail = await fetchSalesImportDetail(importId);
      setSelectedDetail(detail);
    } catch (error) {
      setActionMsg(
        formatUserFacingError(
          error,
          "Không thể tải chi tiết lần nhập này. Vui lòng thử lại.",
        ),
      );
    } finally {
      setIsDetailLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!initialInspectImportId) {
      return;
    }
    const timer = window.setTimeout(() => {
      void handleInspect(initialInspectImportId);
      onClearInitialInspect?.();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [initialInspectImportId, handleInspect, onClearInitialInspect]);

  const handleRetry = async (importId: string) => {
    if (!isAdmin || retryingId) {
      return;
    }
    setRetryingId(importId);
    setActionMsg("");
    try {
      const resp = await postSalesImportRetry(importId);
      setActionMsg(resp.message);
      onRetryTriggered();
      await loadHistory(page);
    } catch (error) {
      setActionMsg(
        formatUserFacingError(
          error,
          "Không thể thử cập nhật lại lúc này. Vui lòng thử lại.",
        ),
      );
    } finally {
      setRetryingId(null);
    }
  };

  return (
    <Card>
      <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <CardTitle>Lịch sử nhập tệp giao dịch</CardTitle>
          <p className="mt-1 text-xs text-text-secondary">
            Theo dõi các phiên nhập tệp CSV / Excel lịch sử (tách biệt với đơn bán vận hành mới và không tự động trừ lại tồn kho hiện hành).
          </p>
        </div>
        <Button
          variant="outline"
          size="sm"
          onClick={() => void loadHistory(page)}
          className="self-start sm:self-auto"
        >
          <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Làm mới</span>
        </Button>
      </CardHeader>

      <CardContent className="space-y-4">
        {actionMsg ? (
          <div
            role="status"
            className="rounded-xl border border-border bg-neutral px-4 py-2.5 text-xs text-on-surface"
          >
            {actionMsg}
          </div>
        ) : null}

        {selectedDetail ? (
          <div className="space-y-3 rounded-xl border border-[#C7D7FE] bg-neutral p-4 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <p className="font-semibold text-on-surface">
                  Chi tiết tệp: {selectedDetail.batch.filename}
                </p>
                <p className="mt-0.5 text-text-secondary">
                  Nguồn: {selectedDetail.batch.source_label} · Người nhập:{" "}
                  {selectedDetail.batch.created_by_username}
                </p>
                {selectedDetail.latest_job ? (
                  <p className="mt-0.5 text-text-secondary">
                    Trạng thái xử lý: {sanitizeBusinessNote(selectedDetail.latest_job.step_label)}
                  </p>
                ) : null}
              </div>
              <Button
                variant="ghost"
                size="icon"
                aria-label="Đóng chi tiết phiên nhập"
                onClick={() => setSelectedDetail(null)}
              >
                <X className="h-4 w-4" aria-hidden="true" />
              </Button>
            </div>

            <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
              <div className="rounded-lg border border-border bg-surface px-2.5 py-2 tabular-nums">
                <p className="text-[11px] text-text-muted">
                  {selectedDetail.batch.import_status === "COMMITTED"
                    ? "Đơn đã lưu / Trùng"
                    : "Dự kiến mới / Trùng"}
                </p>
                <p className="mt-0.5 font-semibold text-on-surface">
                  {selectedDetail.batch.import_status === "COMMITTED" ? (
                    <>
                      +{formatNumberVi(selectedDetail.batch.inserted_orders_count)} /{" "}
                      {formatNumberVi(selectedDetail.batch.skipped_duplicate_orders_count)}
                    </>
                  ) : (
                    <>
                      {formatNumberVi(selectedDetail.batch.new_orders_count)} /{" "}
                      {formatNumberVi(selectedDetail.batch.duplicate_orders_count)}
                    </>
                  )}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-surface px-2.5 py-2 tabular-nums">
                <p className="text-[11px] text-text-muted">Tổng đơn / Xung đột</p>
                <p className="mt-0.5 font-semibold text-on-surface">
                  {formatNumberVi(selectedDetail.batch.total_orders_in_file)} đơn
                  {(selectedDetail.batch.conflict_orders_count > 0 ||
                    (selectedDetail.batch.invalid_orders_count ?? 0) > 0) ? (
                    <span className="ml-1 text-danger-text">
                      · {formatNumberVi(
                        selectedDetail.batch.conflict_orders_count +
                          (selectedDetail.batch.invalid_orders_count ?? 0),
                      )}{" "}
                      chặn
                    </span>
                  ) : null}
                </p>
              </div>
              <div className="rounded-lg border border-border bg-surface px-2.5 py-2 tabular-nums">
                <p className="text-[11px] text-text-muted">Dòng hợp lệ / Lỗi</p>
                <p className="mt-0.5 font-semibold text-on-surface">
                  {formatNumberVi(selectedDetail.batch.valid_rows)} /{" "}
                  <span className={selectedDetail.batch.error_rows > 0 ? "text-danger-text" : ""}>
                    {formatNumberVi(selectedDetail.batch.error_rows)}
                  </span>
                </p>
              </div>
              <div className="rounded-lg border border-border bg-surface px-2.5 py-2 tabular-nums">
                <p className="text-[11px] text-text-muted">Dung lượng tệp</p>
                <p className="mt-0.5 font-semibold text-on-surface">
                  {formatFileSizeVi(selectedDetail.batch.file_size_bytes)}
                </p>
              </div>
            </div>

            {selectedDetail.batch.error_rows > 0 ? (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-danger-border/60 bg-danger-bg/60 px-3 py-2 text-xs text-danger-text">
                <span>
                  Lần nhập này có {formatNumberVi(selectedDetail.batch.error_rows)} dòng lỗi — tệp bị chặn lưu để bảo toàn dữ liệu hiện dùng.
                </span>
                <a
                  href={getSalesImportErrorsCsvUrl(selectedDetail.batch.import_id)}
                  download={`import-errors-${selectedDetail.batch.import_id}.csv`}
                  className="inline-flex h-7 items-center gap-1.5 rounded-md border border-danger-border bg-surface px-2.5 text-[11px] font-semibold text-danger-text hover:bg-neutral"
                >
                  <Download className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Tải danh sách lỗi (CSV)</span>
                </a>
              </div>
            ) : null}

            <details className="rounded-lg border border-border bg-surface px-3 py-2 text-[11px] text-text-secondary">
              <summary className="cursor-pointer font-medium text-on-surface">
                Thông tin đối soát kỹ thuật của phiên nhập
              </summary>
              <div className="mt-2 grid grid-cols-1 gap-1 sm:grid-cols-2">
                <p>
                  Mã phiên nhập:{" "}
                  <span className="font-mono text-on-surface">
                    {selectedDetail.batch.import_id}
                  </span>
                </p>
                <p>
                  Mã kiểm tra tệp:{" "}
                  <span className="font-mono text-on-surface">
                    {selectedDetail.batch.file_checksum_sha256.slice(0, 16)}…
                  </span>
                </p>
              </div>
            </details>

            {selectedDetail.batch.error_message ? (
              <div
                role="alert"
                className="rounded-lg border border-danger-border bg-danger-bg p-3 text-danger-text"
              >
                {sanitizeBusinessNote(selectedDetail.batch.error_message)}
              </div>
            ) : null}

            {selectedDetail.errors_preview.length > 0 ? (
              <div className="overflow-x-auto rounded-lg border border-border bg-surface">
                <table className="w-full border-collapse text-left text-xs">
                  <thead className="bg-neutral font-semibold text-text-secondary">
                    <tr className="border-b border-border">
                      <th scope="col" className="py-2 px-3 text-right">
                        Dòng
                      </th>
                      <th scope="col" className="py-2 px-3">
                        Loại lỗi
                      </th>
                      <th scope="col" className="py-2 px-3">
                        Chi tiết
                      </th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {selectedDetail.errors_preview.map((err, idx) => (
                      <tr key={`${err.row_number}-${err.error_code}-${idx}`}>
                        <td className="py-2 px-3 text-right font-mono tabular-nums">
                          {err.row_number}
                        </td>
                        <td className="py-2 px-3">
                          <Badge variant="danger">
                            {mapErrorCodeToLabel(err.error_code)}
                          </Badge>
                        </td>
                        <td className="py-2 px-3 text-on-surface">
                          {sanitizeBusinessNote(err.message)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}
          </div>
        ) : null}

        {status === "loading" ? (
          <div className="space-y-3" aria-label="Đang tải lịch sử nhập dữ liệu">
            <Skeleton className="h-12 w-full rounded-lg" />
            <Skeleton className="h-12 w-full rounded-lg" />
          </div>
        ) : status === "error" ? (
          <div
            role="alert"
            className="flex flex-col gap-3 rounded-xl border border-danger-border bg-danger-bg p-4 text-sm text-danger-text sm:flex-row sm:items-center sm:justify-between"
          >
            <div className="flex items-start gap-2.5">
              <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0" aria-hidden="true" />
              <div>
                <p className="font-semibold">Không thể tải lịch sử nhập dữ liệu</p>
                <p className="mt-0.5 text-xs">{errorMsg}</p>
              </div>
            </div>
            <Button variant="outline" size="sm" onClick={() => void loadHistory(page)}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Thử lại</span>
            </Button>
          </div>
        ) : data && data.items.length === 0 ? (
          <div className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-neutral px-6 py-12 text-center">
            <History
              className="h-10 w-10 text-text-muted"
              strokeWidth={1.5}
              aria-hidden="true"
            />
            <h3 className="mt-3 text-sm font-semibold text-on-surface">
              Chưa có phiên nhập dữ liệu nào
            </h3>
            <p className="mt-1 max-w-md text-xs text-text-secondary">
              Khi bạn kiểm tra hoặc xác nhận tệp CSV, lịch sử từng phiên sẽ được ghi lại tại đây.
            </p>
          </div>
        ) : data ? (
          <div className="space-y-4">
            <div className="hidden overflow-x-auto rounded-xl border border-border md:block">
              <table className="w-full border-collapse text-left text-xs">
                <thead className="bg-neutral font-semibold text-text-secondary">
                  <tr className="border-b border-border">
                    <th scope="col" className="py-3 px-4">
                      Tệp &amp; Thời gian
                    </th>
                    <th scope="col" className="py-3 px-3">
                      Lưu giao dịch
                    </th>
                    <th scope="col" className="py-3 px-3">
                      Cập nhật báo cáo
                    </th>
                    <th scope="col" className="py-3 px-3 text-right">
                      Đơn hàng (Mới / Trùng)
                    </th>
                    <th scope="col" className="py-3 px-3 text-right">
                      Dòng mặt hàng
                    </th>
                    <th scope="col" className="py-3 px-4 text-right">
                      Hành động
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border bg-surface">
                  {data.items.map((item) => {
                    const impMeta = getImportStatusMeta(item.import_status);
                    const pubMeta = getPublishStatusMeta(item.publish_status);
                    return (
                      <tr key={item.import_id} className="hover:bg-neutral/70">
                        <td className="py-3 px-4">
                          <p className="font-semibold text-on-surface">
                            {item.filename}
                          </p>
                          <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-[11px] text-text-muted">
                            <span>{formatFileSizeVi(item.file_size_bytes)}</span>
                            <span aria-hidden="true">·</span>
                            <span className="inline-flex items-center gap-1 tabular-nums">
                              <Clock className="h-3 w-3" aria-hidden="true" />
                              {formatDateTimeVi(item.created_at)}
                            </span>
                            <span aria-hidden="true">·</span>
                            <span>{item.created_by_username}</span>
                          </p>
                        </td>
                        <td className="py-3 px-3">
                          <Badge variant={impMeta.variant} className="whitespace-nowrap">
                            {impMeta.label}
                          </Badge>
                        </td>
                        <td className="py-3 px-3">
                          <Badge variant={pubMeta.variant} className="whitespace-nowrap">
                            {pubMeta.label}
                          </Badge>
                        </td>
                        <td className="py-3 px-3 text-right font-medium tabular-nums whitespace-nowrap">
                          {item.import_status === "COMMITTED" ? (
                            <>
                              <span className="text-secondary">
                                +{formatNumberVi(item.inserted_orders_count)} đơn
                              </span>
                              {" / "}
                              <span className="text-text-secondary">
                                {formatNumberVi(item.skipped_duplicate_orders_count)} trùng
                              </span>
                            </>
                          ) : (
                            <>
                              <span className="text-text-secondary">
                                {formatNumberVi(item.new_orders_count)} mới
                              </span>
                              {" · "}
                              <span className="text-text-muted">chưa lưu</span>
                            </>
                          )}
                        </td>
                        <td className="py-3 px-3 text-right tabular-nums whitespace-nowrap">
                          <span className="font-medium text-on-surface">
                            {formatNumberVi(item.total_rows)} dòng
                          </span>
                          {item.error_rows > 0 ? (
                            <span className="ml-1.5 font-semibold text-danger-text">
                              ({formatNumberVi(item.error_rows)} lỗi)
                            </span>
                          ) : null}
                        </td>
                        <td className="py-3 px-4 text-right">
                          <div className="flex flex-wrap items-center justify-end gap-1.5">
                            <Button
                              variant="outline"
                              size="sm"
                              disabled={isDetailLoading}
                              onClick={() => void handleInspect(item.import_id)}
                            >
                              <FileSearch className="h-3.5 w-3.5" aria-hidden="true" />
                              <span>Chi tiết</span>
                            </Button>
                            {item.can_retry && isAdmin ? (
                              <Button
                                variant="primary"
                                size="sm"
                                disabled={retryingId === item.import_id}
                                onClick={() => void handleRetry(item.import_id)}
                              >
                                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                                <span>Thử lại</span>
                              </Button>
                            ) : null}
                            {item.publish_status === "PUBLISHED" ? (
                              <Link
                                href="/dashboard"
                                className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#C7D7FE] bg-primary-soft px-2.5 text-xs font-medium text-primary hover:bg-primary hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                              >
                                <span>Tổng quan</span>
                                <ArrowRight className="h-3 w-3" aria-hidden="true" />
                              </Link>
                            ) : null}
                          </div>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            {/* Mobile History Cards */}
            <div className="space-y-3 md:hidden">
              {data.items.map((item) => {
                const impMeta = getImportStatusMeta(item.import_status);
                const pubMeta = getPublishStatusMeta(item.publish_status);
                return (
                  <div
                    key={item.import_id}
                    className="space-y-2.5 rounded-xl border border-border bg-surface p-3.5 text-xs"
                  >
                    <div>
                      <p className="font-semibold text-on-surface">{item.filename}</p>
                      <p className="mt-0.5 text-[11px] text-text-muted tabular-nums">
                        {formatFileSizeVi(item.file_size_bytes)} · {formatDateTimeVi(item.created_at)}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-1.5">
                      <Badge variant={impMeta.variant} className="whitespace-nowrap">
                        {impMeta.label}
                      </Badge>
                      <Badge variant={pubMeta.variant} className="whitespace-nowrap">
                        {pubMeta.label}
                      </Badge>
                    </div>
                    <p className="text-text-secondary tabular-nums">
                      {item.import_status === "COMMITTED"
                        ? `Đã lưu: +${formatNumberVi(item.inserted_orders_count)} đơn · Trùng: ${formatNumberVi(item.skipped_duplicate_orders_count)}`
                        : `Chưa lưu · Dự kiến mới: ${formatNumberVi(item.new_orders_count)} đơn`}
                      {" · "}Dòng: {formatNumberVi(item.total_rows)}
                      {item.error_rows > 0 ? ` (${formatNumberVi(item.error_rows)} lỗi)` : ""}
                    </p>
                    <div className="flex flex-wrap items-center gap-2 border-t border-border pt-2.5">
                      <Button
                        variant="outline"
                        size="sm"
                        onClick={() => void handleInspect(item.import_id)}
                      >
                        Chi tiết
                      </Button>
                      {item.can_retry && isAdmin ? (
                        <Button
                          variant="primary"
                          size="sm"
                          disabled={retryingId === item.import_id}
                          onClick={() => void handleRetry(item.import_id)}
                        >
                          Thử lại
                        </Button>
                      ) : null}
                      {item.publish_status === "PUBLISHED" ? (
                        <Link
                          href="/dashboard"
                          className="inline-flex h-8 items-center gap-1 rounded-lg bg-primary px-3 text-xs font-medium text-white"
                        >
                          <span>Tổng quan</span>
                        </Link>
                      ) : null}
                    </div>
                  </div>
                );
              })}
            </div>

            {data.total_pages > 1 ? (
              <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-3 text-xs text-text-secondary">
                <span className="tabular-nums">
                  Trang {data.page} / {data.total_pages} · Tổng{" "}
                  {formatNumberVi(data.total)} phiên nhập
                </span>
                <div className="flex items-center gap-2">
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={data.page <= 1}
                    onClick={() => setPage((p) => Math.max(1, p - 1))}
                  >
                    <ChevronLeft className="h-4 w-4" aria-hidden="true" />
                    <span>Trước</span>
                  </Button>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={data.page >= data.total_pages}
                    onClick={() => setPage((p) => p + 1)}
                  >
                    <span>Sau</span>
                    <ChevronRight className="h-4 w-4" aria-hidden="true" />
                  </Button>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
