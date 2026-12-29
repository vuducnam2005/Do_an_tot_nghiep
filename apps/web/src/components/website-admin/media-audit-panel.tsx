"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Copy,
  FileWarning,
  ImageOff,
  Loader2,
  RefreshCw,
  Search,
  Upload,
} from "lucide-react";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { adminFetch, type AdminOverviewData, type MediaAuditResponse } from "./api";

const DUP_GROUPS_PER_PAGE = 8;
const DUP_ITEMS_PREVIEW_LIMIT = 4;

export function MediaAuditPanel({
  overview,
  onJumpToProduct,
}: {
  overview: AdminOverviewData;
  onJumpToProduct?: (sku: string) => void;
}) {
  const canChain = overview.capabilities.can_manage_chain;
  const [data, setData] = useState<MediaAuditResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [uploadingSku, setUploadingSku] = useState<string | null>(null);
  const [dupSearch, setDupSearch] = useState("");
  const [dupPage, setDupPage] = useState(1);
  const [expandedShas, setExpandedShas] = useState<Record<string, boolean>>({});

  const loadAudit = useCallback(async (options?: { silent?: boolean }) => {
    if (!options?.silent) {
      setLoading(true);
      setError(null);
    }
    try {
      const res = await adminFetch<MediaAuditResponse>("/api/v1/commerce/admin/media-audit");
      setData(res);
    } catch (e) {
      if (!options?.silent) {
        setError(
          e instanceof Error
            ? e.message
            : "Không thể tải báo cáo kiểm tra ảnh & dữ liệu.",
        );
      }
    } finally {
      if (!options?.silent) {
        setLoading(false);
      }
    }
  }, []);

  useRealtimeDomains(
    ["products_pricing", "cms_storefront"],
    useCallback(() => {
      if (uploadingSku) return;
      void loadAudit({ silent: true });
    }, [loadAudit, uploadingSku]),
  );

  useEffect(() => {
    let active = true;
    adminFetch<MediaAuditResponse>("/api/v1/commerce/admin/media-audit")
      .then((res) => {
        if (!active) return;
        setData(res);
        setError(null);
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : "Không thể tải báo cáo kiểm tra ảnh & dữ liệu.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);

  async function quickUpload(productId: string, sku: string, file: File) {
    setUploadingSku(sku);
    setError(null);
    setNotice(null);
    const fd = new FormData();
    fd.append("file", file);
    try {
      await adminFetch(
        `/api/v1/commerce/admin/products/${encodeURIComponent(productId)}/media?is_primary=true`,
        { method: "POST", body: fd },
      );
      setNotice(`Đã tải ảnh đại diện mới cho mã ${sku}.`);
      await loadAudit();
    } catch (e) {
      setError(e instanceof Error ? e.message : `Tải ảnh cho ${sku} thất bại.`);
    } finally {
      setUploadingSku(null);
    }
  }

  const filteredDupGroups = useMemo(() => {
    const groups = data?.duplicate_sha256_groups ?? [];
    const term = dupSearch.trim().toLowerCase();
    if (!term) return groups;
    return groups.filter(
      (grp) =>
        grp.sha256_hex.toLowerCase().includes(term) ||
        grp.items.some(
          (it) =>
            (it.sku ?? "").toLowerCase().includes(term) ||
            (it.product_name ?? "").toLowerCase().includes(term),
        ),
    );
  }, [data?.duplicate_sha256_groups, dupSearch]);

  const dupTotalPages = Math.max(1, Math.ceil(filteredDupGroups.length / DUP_GROUPS_PER_PAGE));
  const safeDupPage = Math.min(dupPage, dupTotalPages);
  const visibleDupGroups = useMemo(() => {
    const start = (safeDupPage - 1) * DUP_GROUPS_PER_PAGE;
    return filteredDupGroups.slice(start, start + DUP_GROUPS_PER_PAGE);
  }, [filteredDupGroups, safeDupPage]);

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E3EDE7] bg-white p-5">
        <div>
          <h2 className="text-base font-bold text-[#0E2419]">Kiểm tra ảnh &amp; dữ liệu sản phẩm</h2>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Quét sản phẩm thiếu ảnh, ảnh trùng lặp, thiếu giá hoặc thiếu mô tả.
          </p>
        </div>
        <button
          type="button"
          onClick={() => void loadAudit()}
          disabled={loading}
          className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs font-semibold text-[#0E2419] hover:bg-[#F1F5F9] disabled:opacity-50"
        >
          <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} aria-hidden="true" />
          Quét lại
        </button>
      </div>

      {error ? (
        <div className="rounded-xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs font-medium text-[#B91C1C]">
          {error}
        </div>
      ) : null}
      {notice ? (
        <div className="flex items-center gap-1.5 rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-4 py-3 text-xs font-medium text-[#15803D]">
          <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
          {notice}
        </div>
      ) : null}

      {loading && !data ? (
        <div className="flex items-center justify-center gap-2 rounded-2xl border border-[#E3EDE7] bg-white p-12 text-sm text-[#64748B]">
          <Loader2 className="h-4 w-4 animate-spin text-[#15803D]" aria-hidden="true" />
          Đang kiểm tra toàn bộ tệp ảnh và hồ sơ sản phẩm…
        </div>
      ) : data ? (
        <>
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
              <p className="text-xs text-[#64748B]">Tổng tệp ảnh đã lưu</p>
              <p className="mt-1 text-2xl font-bold tabular-nums text-[#0E2419]">
                {data.summary.total_media_files}
              </p>
            </div>
            <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
              <p className="text-xs text-[#64748B]">Đang bán nhưng thiếu ảnh</p>
              <p
                className={`mt-1 text-2xl font-bold tabular-nums ${
                  data.summary.missing_image_published_count > 0 ? "text-[#B91C1C]" : "text-[#047857]"
                }`}
              >
                {data.summary.missing_image_published_count}
              </p>
            </div>
            <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
              <p className="text-xs text-[#64748B]">Nhóm ảnh trùng nhau</p>
              <p
                className={`mt-1 text-2xl font-bold tabular-nums ${
                  data.summary.duplicate_sha256_groups_count > 0 ? "text-[#B45309]" : "text-[#047857]"
                }`}
              >
                {data.summary.duplicate_sha256_groups_count}
              </p>
            </div>
            <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
              <p className="text-xs text-[#64748B]">Tệp ảnh thiếu trên đĩa</p>
              <p
                className={`mt-1 text-2xl font-bold tabular-nums ${
                  data.summary.missing_disk_files_count > 0 ? "text-[#B91C1C]" : "text-[#047857]"
                }`}
              >
                {data.summary.missing_disk_files_count}
              </p>
            </div>
          </div>

          {/* Missing images on published SKUs */}
          <section className="rounded-2xl border border-[#E3EDE7] bg-white p-5">
            <h3 className="flex items-center gap-2 text-sm font-bold text-[#0E2419]">
              <ImageOff className="h-4 w-4 text-[#B91C1C]" aria-hidden="true" />
              Sản phẩm đã xuất bản nhưng thiếu ảnh ({data.missing_image_published.length})
            </h3>
            {data.missing_image_published.length === 0 ? (
              <p className="mt-2 flex items-center gap-1.5 text-xs font-medium text-[#047857]">
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                Tất cả sản phẩm đang mở bán đều đã có hình ảnh.
              </p>
            ) : (
              <div className="mt-3 overflow-x-auto">
                <table className="w-full min-w-[540px] text-left text-xs">
                  <thead className="border-b border-[#E3EDE7] text-[#64748B]">
                    <tr>
                      <th className="py-2 pr-3 font-semibold">Mã sản phẩm</th>
                      <th className="py-2 pr-3 font-semibold">Sản phẩm</th>
                      <th className="py-2 pr-3 font-semibold">Danh mục</th>
                      <th className="py-2 text-right font-semibold">Thao tác</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-[#F1F5F9]">
                    {data.missing_image_published.map((item) => (
                      <tr key={item.product_id}>
                        <td className="py-2.5 pr-3 font-mono text-[11px] font-semibold text-[#334155]">
                          {item.sku}
                        </td>
                        <td className="py-2.5 pr-3 font-medium text-[#0E2419]">{item.product_name}</td>
                        <td className="py-2.5 pr-3 text-[#64748B]">{item.category ?? "—"}</td>
                        <td className="py-2.5 text-right">
                          <div className="inline-flex items-center gap-2">
                            {canChain ? (
                              <label className="inline-flex cursor-pointer items-center gap-1 rounded-lg bg-[#15803D] px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-[#126B32]">
                                {uploadingSku === item.sku ? (
                                  <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                                ) : (
                                  <Upload className="h-3 w-3" aria-hidden="true" />
                                )}
                                Tải ảnh
                                <input
                                  type="file"
                                  accept="image/jpeg,image/png,image/webp"
                                  className="hidden"
                                  disabled={uploadingSku === item.sku}
                                  onChange={(e) => {
                                    const f = e.target.files?.[0];
                                    if (f) void quickUpload(item.product_id, item.sku, f);
                                    e.target.value = "";
                                  }}
                                />
                              </label>
                            ) : null}
                            {onJumpToProduct ? (
                              <button
                                type="button"
                                onClick={() => onJumpToProduct(item.sku)}
                                className="rounded-lg border border-[#CBD5E1] px-2.5 py-1 text-[11px] font-semibold text-[#334155] hover:bg-[#F1F5F9]"
                              >
                                Mở sản phẩm
                              </button>
                            ) : null}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          {/* Duplicate SHA-256 groups */}
          <section className="rounded-2xl border border-[#E3EDE7] bg-white p-5">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 className="flex items-center gap-2 text-sm font-bold text-[#0E2419]">
                <Copy className="h-4 w-4 text-[#B45309]" aria-hidden="true" />
                Nhóm ảnh trùng nhau giữa nhiều sản phẩm ({data.duplicate_sha256_groups.length})
              </h3>
              {data.duplicate_sha256_groups.length > 0 ? (
                <div className="relative w-full sm:w-64">
                  <Search
                    className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-[#64748B]"
                    aria-hidden="true"
                  />
                  <input
                    type="text"
                    value={dupSearch}
                    onChange={(e) => {
                      setDupSearch(e.target.value);
                      setDupPage(1);
                    }}
                    placeholder="Lọc theo mã hàng, tên hoặc mã ảnh"
                    className="h-8 w-full rounded-lg border border-[#CBD5E1] bg-white pl-8 pr-2.5 text-xs text-[#0E2419] focus:border-[#15803D] focus:outline-none"
                  />
                </div>
              ) : null}
            </div>
            {data.duplicate_sha256_groups.length === 0 ? (
              <p className="mt-2 flex items-center gap-1.5 text-xs font-medium text-[#047857]">
                <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                Không có ảnh trùng lặp giữa các sản phẩm khác nhau.
              </p>
            ) : filteredDupGroups.length === 0 ? (
              <p className="mt-3 text-xs text-[#64748B]">
                Không có nhóm ảnh trùng nào khớp từ khóa “{dupSearch.trim()}”.
              </p>
            ) : (
              <div className="mt-3 space-y-3">
                {visibleDupGroups.map((grp) => {
                  const isExpanded = Boolean(expandedShas[grp.sha256_hex]);
                  const shownItems = isExpanded
                    ? grp.items
                    : grp.items.slice(0, DUP_ITEMS_PREVIEW_LIMIT);
                  const hiddenCount = Math.max(0, grp.items.length - shownItems.length);
                  return (
                    <div
                      key={grp.sha256_hex}
                      className="rounded-xl border border-[#FDE68A] bg-[#FFFBEB]/50 p-3 text-xs"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <p className="font-mono text-[11px] text-[#92400E]">
                          Mã ảnh {grp.sha256_hex.slice(0, 16)}… · Dùng chung cho {grp.product_count} sản phẩm
                        </p>
                        {grp.items.length > DUP_ITEMS_PREVIEW_LIMIT ? (
                          <button
                            type="button"
                            onClick={() =>
                              setExpandedShas((prev) => ({
                                ...prev,
                                [grp.sha256_hex]: !prev[grp.sha256_hex],
                              }))
                            }
                            className="rounded-md border border-[#FCD34D] bg-white px-2 py-0.5 text-[11px] font-semibold text-[#92400E] hover:bg-[#FEF3C7]"
                          >
                            {isExpanded
                              ? "Thu gọn"
                              : `Xem thêm ${hiddenCount} sản phẩm`}
                          </button>
                        ) : null}
                      </div>
                      <div className="mt-2 flex flex-wrap gap-2">
                        {shownItems.map((it) => (
                          <div
                            key={it.media_id}
                            className="flex items-center gap-2 rounded-lg border border-[#E3EDE7] bg-white p-1.5 pr-3"
                          >
                            <img
                              src={it.thumbnail_url}
                              alt={it.product_name ?? ""}
                              width={36}
                              height={36}
                              loading="lazy"
                              decoding="async"
                              className="product-media-stage h-9 w-9 rounded border border-[#E3EDE7] bg-white object-contain p-0.5"
                            />
                            <div>
                              <p className="font-mono text-[10px] font-semibold text-[#334155]">
                                {it.sku ?? "—"}
                              </p>
                              <p className="max-w-[160px] truncate text-[11px] text-[#0E2419]">
                                {it.product_name ?? "—"}
                              </p>
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>
                  );
                })}

                {dupTotalPages > 1 ? (
                  <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#E3EDE7] pt-3 text-xs text-[#64748B]">
                    <span className="tabular-nums">
                      Trang {safeDupPage} / {dupTotalPages} · {filteredDupGroups.length} nhóm ảnh trùng
                    </span>
                    <div className="flex items-center gap-2">
                      <button
                        type="button"
                        disabled={safeDupPage <= 1}
                        onClick={() => setDupPage((p) => Math.max(1, p - 1))}
                        className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#CBD5E1] bg-white px-2.5 font-semibold text-[#334155] hover:bg-[#F1F5F9] disabled:opacity-50"
                      >
                        <ChevronLeft className="h-3.5 w-3.5" aria-hidden="true" />
                        Trước
                      </button>
                      <button
                        type="button"
                        disabled={safeDupPage >= dupTotalPages}
                        onClick={() => setDupPage((p) => Math.min(dupTotalPages, p + 1))}
                        className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#CBD5E1] bg-white px-2.5 font-semibold text-[#334155] hover:bg-[#F1F5F9] disabled:opacity-50"
                      >
                        Sau
                        <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
                      </button>
                    </div>
                  </div>
                ) : null}
              </div>
            )}
          </section>

          {/* Missing disk files & missing price/description summary */}
          <div className="grid gap-4 lg:grid-cols-2">
            <section className="rounded-2xl border border-[#E3EDE7] bg-white p-5">
              <h3 className="flex items-center gap-2 text-sm font-bold text-[#0E2419]">
                <FileWarning className="h-4 w-4 text-[#B91C1C]" aria-hidden="true" />
                Tệp ảnh thiếu trên ổ đĩa ({data.missing_disk_files.length})
              </h3>
              {data.missing_disk_files.length === 0 ? (
                <p className="mt-2 text-xs text-[#047857]">Toàn bộ tệp ảnh chính và ảnh thu nhỏ đều tồn tại.</p>
              ) : (
                <ul className="mt-2 space-y-1.5 text-xs">
                  {data.missing_disk_files.map((f) => (
                    <li key={f.media_id} className="rounded-lg bg-[#FEF2F2] px-3 py-2 text-[#991B1B]">
                      <strong>{f.sku ?? f.media_id}</strong>: {f.product_name ?? ""} (ảnh chính:{" "}
                      {f.main_exists ? "có" : "thiếu"}, ảnh nhỏ: {f.thumb_exists ? "có" : "thiếu"})
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className="rounded-2xl border border-[#E3EDE7] bg-white p-5">
              <h3 className="flex items-center gap-2 text-sm font-bold text-[#0E2419]">
                <AlertTriangle className="h-4 w-4 text-[#B45309]" aria-hidden="true" />
                Thiếu thông tin bán hàng
              </h3>
              <dl className="mt-3 space-y-2 text-xs text-[#475569]">
                <div className="flex justify-between rounded-lg bg-[#F7FAF8] px-3 py-2">
                  <dt>Sản phẩm đang bán thiếu ảnh</dt>
                  <dd className="font-bold tabular-nums text-[#0E2419]">
                    {data.summary.missing_image_active_count}
                  </dd>
                </div>
                <div className="flex justify-between rounded-lg bg-[#F7FAF8] px-3 py-2">
                  <dt>Sản phẩm đang bán chưa có giá</dt>
                  <dd className="font-bold tabular-nums text-[#0E2419]">
                    {data.summary.missing_price_count}
                  </dd>
                </div>
                <div className="flex justify-between rounded-lg bg-[#F7FAF8] px-3 py-2">
                  <dt>Sản phẩm đã xuất bản thiếu mô tả</dt>
                  <dd className="font-bold tabular-nums text-[#0E2419]">
                    {data.summary.missing_description_count}
                  </dd>
                </div>
              </dl>
            </section>
          </div>
        </>
      ) : null}
    </div>
  );
}
