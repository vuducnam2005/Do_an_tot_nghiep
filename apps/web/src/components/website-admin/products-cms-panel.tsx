"use client";

import { useCallback, useEffect, useState } from "react";
import { ImagePlus, Loader2, Trash2, FileText, Upload, RotateCcw, CheckCircle2 } from "lucide-react";
import { adminFetch, type AdminOverviewData } from "./api";
import { CONTENT_TYPE_VI, formatDateTimeVi, formatVnd, labelOrFallback } from "./labels";

interface AdminProductRow {
  product_id: string;
  sku: string;
  product_name: string;
  category: string | null;
  status: string;
  selling_price_vnd: number;
  slug: string;
  is_published_online: boolean;
  is_featured: boolean;
  allow_preorder: boolean;
  short_description: string | null;
  description_text: string | null;
  policy_note: string | null;
  tax_rate_pct: number;
  weight_grams: number;
  min_shelf_life_days: number;
  media: { media_id: string; url: string; thumbnail_url: string; alt_text: string; is_primary: boolean }[];
}

interface CmsVersionRow {
  content_id: string;
  content_key: string;
  content_type: string;
  location_id: string | null;
  version_number: number;
  status: string;
  title: string;
  payload: Record<string, unknown>;
  published_at: string | null;
  created_at: string;
}

export function ProductsCmsPanel({
  overview,
  subView,
}: {
  overview: AdminOverviewData;
  subView: "products" | "cms";
}) {
  const canChain = overview.capabilities.can_manage_chain;
  const [products, setProducts] = useState<AdminProductRow[]>([]);
  const [q, setQ] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [editing, setEditing] = useState<AdminProductRow | null>(null);
  const [saving, setSaving] = useState(false);

  // CMS state
  const [cmsRows, setCmsRows] = useState<CmsVersionRow[]>([]);
  const [cmsKey, setCmsKey] = useState("homepage");
  const [cmsType, setCmsType] = useState("HOMEPAGE_BLOCKS");
  const [cmsTitle, setCmsTitle] = useState("Trang chủ chuỗi cửa hàng");
  const [cmsLocationId, setCmsLocationId] = useState("");
  const [cmsJson, setCmsJson] = useState(
    JSON.stringify(
      {
        hero_title: "Thực phẩm và nhu yếu phẩm mỗi ngày",
        hero_subtitle: "Đặt trực tuyến, nhận nhanh tại cửa hàng gần bạn hoặc giao tận nơi.",
        cta_label: "Khám phá sản phẩm",
      },
      null,
      2,
    ),
  );
  const [previewDoc, setPreviewDoc] = useState<Record<string, unknown> | null>(null);

  const loadProducts = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams({ page: "1", page_size: "50" });
      if (q.trim()) qs.set("q", q.trim());
      const res = await adminFetch<{ items: AdminProductRow[] }>(
        `/api/v1/commerce/admin/products?${qs.toString()}`,
      );
      setProducts(res.items);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải danh sách sản phẩm.");
    } finally {
      setLoading(false);
    }
  }, [q]);

  const loadCms = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const rows = await adminFetch<CmsVersionRow[]>("/api/v1/commerce/admin/cms/versions");
      setCmsRows(rows);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải phiên bản nội dung.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    let active = true;
    if (subView === "products") {
      const qs = new URLSearchParams({ page: "1", page_size: "50" });
      adminFetch<{ items: AdminProductRow[] }>(`/api/v1/commerce/admin/products?${qs.toString()}`)
        .then((res) => {
          if (!active) return;
          setProducts(res.items);
          setError(null);
        })
        .catch((e) => {
          if (!active) return;
          setError(e instanceof Error ? e.message : "Không thể tải danh sách sản phẩm.");
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    } else {
      adminFetch<CmsVersionRow[]>("/api/v1/commerce/admin/cms/versions")
        .then((rows) => {
          if (!active) return;
          setCmsRows(rows);
          setError(null);
        })
        .catch((e) => {
          if (!active) return;
          setError(e instanceof Error ? e.message : "Không thể tải phiên bản nội dung.");
        })
        .finally(() => {
          if (active) setLoading(false);
        });
    }
    return () => {
      active = false;
    };
  }, [subView]);

  async function saveProfile() {
    if (!editing) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      await adminFetch(`/api/v1/commerce/admin/products/${encodeURIComponent(editing.product_id)}/profile`, {
        method: "PUT",
        body: JSON.stringify({
          slug: editing.slug.trim().toLowerCase(),
          is_published_online: editing.is_published_online,
          is_featured: editing.is_featured,
          allow_preorder: editing.allow_preorder,
          short_description: editing.short_description || null,
          description_text: editing.description_text || null,
          specifications: {},
          policy_note: editing.policy_note || null,
          tax_rate_pct: editing.tax_rate_pct,
          weight_grams: editing.weight_grams,
          min_shelf_life_days: editing.min_shelf_life_days,
        }),
      });
      setNotice(`Đã lưu cấu hình hiển thị cho "${editing.product_name}".`);
      setEditing(null);
      await loadProducts();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể lưu thông tin sản phẩm.");
    } finally {
      setSaving(false);
    }
  }

  async function handleUploadImage(prod: AdminProductRow, file: File) {
    setError(null);
    setNotice(null);
    const fd = new FormData();
    fd.append("file", file);
    try {
      await adminFetch(
        `/api/v1/commerce/admin/products/${encodeURIComponent(prod.product_id)}/media?is_primary=${prod.media.length === 0 ? "true" : "false"}`,
        { method: "POST", body: fd },
      );
      setNotice(`Đã tải ảnh mới cho "${prod.product_name}".`);
      await loadProducts();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Tải ảnh thất bại.");
    }
  }

  async function handleDeleteImage(prodId: string, mediaId: string) {
    setError(null);
    try {
      await adminFetch(
        `/api/v1/commerce/admin/products/${encodeURIComponent(prodId)}/media/${encodeURIComponent(mediaId)}`,
        { method: "DELETE" },
      );
      setNotice("Đã xóa ảnh sản phẩm.");
      await loadProducts();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể xóa ảnh.");
    }
  }

  async function handleCreateDraft() {
    setError(null);
    setNotice(null);
    let parsed: Record<string, unknown>;
    try {
      parsed = JSON.parse(cmsJson) as Record<string, unknown>;
      if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
        throw new Error("INVALID");
      }
    } catch {
      setError("Nội dung cấu trúc phải là JSON đối tượng hợp lệ.");
      return;
    }
    setSaving(true);
    try {
      await adminFetch("/api/v1/commerce/admin/cms/drafts", {
        method: "POST",
        body: JSON.stringify({
          content_key: cmsKey.trim().toLowerCase(),
          content_type: cmsType,
          location_id: cmsType === "BRANCH_LOCAL_NOTICE" ? cmsLocationId.trim() || null : null,
          title: cmsTitle.trim(),
          payload: parsed,
        }),
      });
      setNotice("Đã tạo bản nháp nội dung mới.");
      await loadCms();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tạo bản nháp.");
    } finally {
      setSaving(false);
    }
  }

  async function handleCmsAction(contentId: string, action: "publish" | "rollback") {
    setError(null);
    setNotice(null);
    try {
      await adminFetch(`/api/v1/commerce/admin/cms/versions/${contentId}/${action}`, { method: "POST" });
      setNotice(action === "publish" ? "Đã xuất bản nội dung lên cửa hàng trực tuyến." : "Đã khôi phục phiên bản nội dung.");
      await loadCms();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Thao tác không thành công.");
    }
  }

  if (subView === "cms") {
    return (
      <div className="space-y-6">
        {error ? <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div> : null}
        {notice ? <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div> : null}

        <div className="grid gap-6 lg:grid-cols-2">
          <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5 shadow-xs">
            <h2 className="flex items-center gap-2 text-base font-semibold">
              <FileText className="h-4 w-4 text-[#0F766E]" aria-hidden="true" />
              Soạn bản nháp nội dung trang
            </h2>
            <p className="mt-1 text-xs text-[#57534E]">
              Nội dung được kiểm tra an toàn, chặn mã script/HTML tùy ý trước khi lưu và xuất bản.
            </p>
            <div className="mt-4 space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <label className="block text-xs font-medium text-[#44403C]">
                  Mã vùng nội dung
                  <input
                    value={cmsKey}
                    onChange={(e) => setCmsKey(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                  />
                </label>
                <label className="block text-xs font-medium text-[#44403C]">
                  Loại nội dung
                  <select
                    value={cmsType}
                    onChange={(e) => setCmsType(e.target.value)}
                    className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                  >
                    {canChain ? (
                      <>
                        <option value="HOMEPAGE_BLOCKS">Khối trang chủ</option>
                        <option value="HERO_BANNERS">Banner nổi bật</option>
                        <option value="POLICY_PAGE">Trang chính sách</option>
                        <option value="NAV_MENU">Thanh điều hướng</option>
                      </>
                    ) : null}
                    <option value="BRANCH_LOCAL_NOTICE">Thông báo chi nhánh</option>
                  </select>
                </label>
              </div>
              {cmsType === "BRANCH_LOCAL_NOTICE" ? (
                <label className="block text-xs font-medium text-[#44403C]">
                  Mã chi nhánh áp dụng
                  <input
                    value={cmsLocationId}
                    onChange={(e) => setCmsLocationId(e.target.value)}
                    placeholder="Ví dụ: loc_..."
                    className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                  />
                </label>
              ) : null}
              <label className="block text-xs font-medium text-[#44403C]">
                Tiêu đề phiên bản
                <input
                  value={cmsTitle}
                  onChange={(e) => setCmsTitle(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                />
              </label>
              <label className="block text-xs font-medium text-[#44403C]">
                Dữ liệu cấu trúc (JSON thuần)
                <textarea
                  rows={8}
                  value={cmsJson}
                  onChange={(e) => setCmsJson(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 font-mono text-xs"
                />
              </label>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  disabled={saving}
                  onClick={() => void handleCreateDraft()}
                  className="inline-flex items-center gap-1.5 rounded-lg bg-[#0F766E] px-4 py-2 text-sm font-medium text-white hover:bg-[#115E59] disabled:opacity-50"
                >
                  {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : <Upload className="h-4 w-4" />}
                  Lưu bản nháp
                </button>
                <button
                  type="button"
                  onClick={() => {
                    try {
                      setPreviewDoc(JSON.parse(cmsJson) as Record<string, unknown>);
                    } catch {
                      setError("JSON xem trước không hợp lệ.");
                    }
                  }}
                  className="rounded-lg border border-[#D6D3D1] bg-white px-4 py-2 text-sm font-medium text-[#1C1917] hover:bg-[#F5F5F4]"
                >
                  Xem trước an toàn
                </button>
              </div>
              {previewDoc ? (
                <div className="rounded-xl border border-[#CCFBF1] bg-[#F0FDFA] p-4 text-sm">
                  <p className="font-semibold text-[#115E59]">Bản xem trước nội dung thuần văn bản</p>
                  <dl className="mt-2 space-y-1 text-xs text-[#134E4A]">
                    {Object.entries(previewDoc).map(([k, v]) => (
                      <div key={k} className="flex gap-2">
                        <dt className="font-semibold">{k}:</dt>
                        <dd className="break-words">{typeof v === "string" ? v : JSON.stringify(v)}</dd>
                      </div>
                    ))}
                  </dl>
                </div>
              ) : null}
            </div>
          </div>

          <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5 shadow-xs">
            <h2 className="text-base font-semibold">Lịch sử phiên bản nội dung</h2>
            {loading ? (
              <div className="py-10 text-center text-sm text-[#57534E]">Đang tải…</div>
            ) : cmsRows.length === 0 ? (
              <div className="py-10 text-center text-sm text-[#57534E]">Chưa có phiên bản nội dung nào.</div>
            ) : (
              <div className="mt-4 space-y-3">
                {cmsRows.map((row) => (
                  <div key={row.content_id} className="rounded-xl border border-[#E7E5E4] p-3.5">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <p className="text-sm font-semibold">{row.title}</p>
                        <p className="text-xs text-[#57534E]">
                          {row.content_key} · v{row.version_number} · {labelOrFallback(CONTENT_TYPE_VI, row.content_type)} · {formatDateTimeVi(row.created_at)}
                        </p>
                      </div>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-medium ${
                          row.status === "PUBLISHED"
                            ? "bg-emerald-50 text-emerald-700"
                            : row.status === "DRAFT"
                              ? "bg-amber-50 text-amber-700"
                              : "bg-stone-100 text-stone-600"
                        }`}
                      >
                        {row.status === "PUBLISHED" ? "Đang hiển thị" : row.status === "DRAFT" ? "Bản nháp" : "Đã lưu trữ"}
                      </span>
                    </div>
                    <div className="mt-3 flex gap-2">
                      {row.status === "DRAFT" ? (
                        <button
                          type="button"
                          onClick={() => void handleCmsAction(row.content_id, "publish")}
                          className="inline-flex items-center gap-1 rounded-lg bg-[#0F766E] px-3 py-1.5 text-xs font-medium text-white hover:bg-[#115E59]"
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Xuất bản
                        </button>
                      ) : row.status === "ARCHIVED" ? (
                        <button
                          type="button"
                          onClick={() => void handleCmsAction(row.content_id, "rollback")}
                          className="inline-flex items-center gap-1 rounded-lg border border-[#D6D3D1] px-3 py-1.5 text-xs font-medium text-[#1C1917] hover:bg-[#F5F5F4]"
                        >
                          <RotateCcw className="h-3.5 w-3.5" />
                          Khôi phục
                        </button>
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      {error ? <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div> : null}
      {notice ? <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div> : null}

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E7E5E4] bg-white p-4">
        <input
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Tìm theo tên hoặc mã SKU…"
          className="w-full max-w-sm rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
        />
        <button
          type="button"
          onClick={() => void loadProducts()}
          className="rounded-lg bg-[#0F766E] px-4 py-2 text-sm font-medium text-white hover:bg-[#115E59]"
        >
          Tìm kiếm
        </button>
      </div>

      {!canChain ? (
        <p className="text-xs text-[#57534E]">
          Tài khoản chi nhánh chỉ xem danh mục sản phẩm chung. Việc xuất bản hoặc đổi mô tả toàn chuỗi thuộc quyền quản trị toàn chuỗi.
        </p>
      ) : null}

      <div className="overflow-x-auto rounded-2xl border border-[#E7E5E4] bg-white shadow-xs">
        {loading ? (
          <div className="py-12 text-center text-sm text-[#57534E]">Đang tải danh sách sản phẩm…</div>
        ) : products.length === 0 ? (
          <div className="py-12 text-center text-sm text-[#57534E]">Không tìm thấy sản phẩm phù hợp.</div>
        ) : (
          <table className="w-full min-w-[780px] text-left text-sm">
            <thead className="border-b border-[#E7E5E4] bg-[#FAFAF9] text-xs font-semibold text-[#57534E]">
              <tr>
                <th className="px-4 py-3">Sản phẩm</th>
                <th className="px-4 py-3">Giá bán</th>
                <th className="px-4 py-3">Trạng thái bán trực tuyến</th>
                <th className="px-4 py-3">Hình ảnh</th>
                <th className="px-4 py-3 text-right">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F5F5F4]">
              {products.map((p) => (
                <tr key={p.product_id}>
                  <td className="px-4 py-3">
                    <p className="font-medium text-[#1C1917]">{p.product_name}</p>
                    <p className="text-xs text-[#78716C]">{p.sku} · {p.category ?? "Chưa phân loại"}</p>
                  </td>
                  <td className="px-4 py-3 tabular-nums font-medium">{formatVnd(p.selling_price_vnd)}</td>
                  <td className="px-4 py-3">
                    <span
                      className={`inline-flex rounded-full px-2.5 py-0.5 text-xs font-medium ${
                        p.is_published_online ? "bg-emerald-50 text-emerald-700" : "bg-stone-100 text-stone-600"
                      }`}
                    >
                      {p.is_published_online ? "Đang mở bán" : "Chưa xuất bản"}
                    </span>
                    {p.allow_preorder ? (
                      <span className="ml-1.5 inline-flex rounded-full bg-teal-50 px-2 py-0.5 text-xs text-teal-700">
                        Cho đặt trước
                      </span>
                    ) : null}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex flex-wrap items-center gap-1.5">
                      {p.media.slice(0, 3).map((m) => (
                        <div key={m.media_id} className="group relative h-10 w-10 overflow-hidden rounded-lg border border-[#E7E5E4]">
                          <img src={m.thumbnail_url} alt={m.alt_text} className="h-full w-full object-cover" />
                          {canChain ? (
                            <button
                              type="button"
                              aria-label="Xóa ảnh"
                              onClick={() => void handleDeleteImage(p.product_id, m.media_id)}
                              className="absolute inset-0 flex items-center justify-center bg-black/50 text-white opacity-0 transition group-hover:opacity-100"
                            >
                              <Trash2 className="h-3.5 w-3.5" />
                            </button>
                          ) : null}
                        </div>
                      ))}
                      {canChain ? (
                        <label className="inline-flex h-10 cursor-pointer items-center gap-1 rounded-lg border border-dashed border-[#A8A29E] px-2 text-xs text-[#57534E] hover:bg-[#F5F5F4]">
                          <ImagePlus className="h-3.5 w-3.5" />
                          <input
                            type="file"
                            accept="image/jpeg,image/png,image/webp"
                            className="hidden"
                            onChange={(e) => {
                              const file = e.target.files?.[0];
                              if (file) void handleUploadImage(p, file);
                              e.target.value = "";
                            }}
                          />
                        </label>
                      ) : null}
                    </div>
                  </td>
                  <td className="px-4 py-3 text-right">
                    {canChain ? (
                      <button
                        type="button"
                        onClick={() => setEditing({ ...p })}
                        className="rounded-lg border border-[#D6D3D1] px-3 py-1.5 text-xs font-medium text-[#1C1917] hover:bg-[#F5F5F4]"
                      >
                        Chỉnh xuất bản
                      </button>
                    ) : (
                      <span className="text-xs text-[#78716C]">Chỉ xem</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {editing ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4">
          <div className="max-h-[90vh] w-full max-w-lg overflow-y-auto rounded-2xl bg-white p-6 shadow-xl">
            <h3 className="text-base font-semibold">Xuất bản sản phẩm: {editing.product_name}</h3>
            <div className="mt-4 space-y-3 text-sm">
              <label className="block text-xs font-medium">
                Đường dẫn hiển thị (slug)
                <input
                  value={editing.slug}
                  onChange={(e) => setEditing({ ...editing, slug: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                />
              </label>
              <div className="flex flex-wrap gap-4 pt-1">
                <label className="flex items-center gap-2 text-xs font-medium">
                  <input
                    type="checkbox"
                    checked={editing.is_published_online}
                    onChange={(e) => setEditing({ ...editing, is_published_online: e.target.checked })}
                  />
                  Mở bán trên website
                </label>
                <label className="flex items-center gap-2 text-xs font-medium">
                  <input
                    type="checkbox"
                    checked={editing.is_featured}
                    onChange={(e) => setEditing({ ...editing, is_featured: e.target.checked })}
                  />
                  Sản phẩm nổi bật
                </label>
                <label className="flex items-center gap-2 text-xs font-medium">
                  <input
                    type="checkbox"
                    checked={editing.allow_preorder}
                    onChange={(e) => setEditing({ ...editing, allow_preorder: e.target.checked })}
                  />
                  Cho phép đặt trước
                </label>
              </div>
              <label className="block text-xs font-medium">
                Mô tả ngắn
                <input
                  value={editing.short_description ?? ""}
                  onChange={(e) => setEditing({ ...editing, short_description: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                />
              </label>
              <label className="block text-xs font-medium">
                Mô tả chi tiết
                <textarea
                  rows={4}
                  value={editing.description_text ?? ""}
                  onChange={(e) => setEditing({ ...editing, description_text: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                />
              </label>
              <div className="grid grid-cols-3 gap-3">
                <label className="block text-xs font-medium">
                  Thuế VAT (%)
                  <input
                    type="number"
                    min={0}
                    max={100}
                    value={editing.tax_rate_pct}
                    onChange={(e) => setEditing({ ...editing, tax_rate_pct: Number(e.target.value) })}
                    className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                  />
                </label>
                <label className="block text-xs font-medium">
                  Khối lượng (g)
                  <input
                    type="number"
                    min={0}
                    value={editing.weight_grams}
                    onChange={(e) => setEditing({ ...editing, weight_grams: Number(e.target.value) })}
                    className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                  />
                </label>
                <label className="block text-xs font-medium">
                  Hạn tối thiểu (ngày)
                  <input
                    type="number"
                    min={0}
                    value={editing.min_shelf_life_days}
                    onChange={(e) => setEditing({ ...editing, min_shelf_life_days: Number(e.target.value) })}
                    className="mt-1 w-full rounded-lg border border-[#D6D3D1] px-3 py-2 text-sm"
                  />
                </label>
              </div>
            </div>
            <div className="mt-6 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setEditing(null)}
                className="rounded-lg border border-[#D6D3D1] px-4 py-2 text-sm font-medium"
              >
                Đóng
              </button>
              <button
                type="button"
                disabled={saving}
                onClick={() => void saveProfile()}
                className="rounded-lg bg-[#0F766E] px-4 py-2 text-sm font-medium text-white hover:bg-[#115E59] disabled:opacity-50"
              >
                {saving ? "Đang lưu…" : "Lưu thay đổi"}
              </button>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
}
