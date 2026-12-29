"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  ExternalLink,
  FileSpreadsheet,
  FolderPlus,
  History,
  ImagePlus,
  Loader2,
  Package,
  Plus,
  Search,
  Star,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import {
  adminFetch,
  type AdminMediaItem,
  type AdminOverviewData,
  type AdminProductRow,
  type AdminProductsResponse,
} from "./api";
import { formatDateTimeVi, formatVnd } from "./labels";
import { resolveSafeStorefrontOrigin } from "./storefront-url";
import { downloadProductsXlsx } from "@/lib/api/client";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";

const PAGE_SIZE = 20;

const MISSING_LABELS: Record<string, string> = {
  price: "Thiếu giá",
  image: "Thiếu ảnh",
  description: "Thiếu mô tả",
  inactive: "Ngừng kinh doanh",
};

const SOURCE_TYPE_LABELS: Record<string, string> = {
  PROJECT_ASSET: "Tài sản dự án",
  MANUFACTURER_OFFICIAL: "Nhà sản xuất",
  LICENSED_STOCK: "Ảnh bản quyền",
  AI_GENERATED_STUDIO: "Ảnh AI",
  UPLOAD_STAFF: "Nhân viên tải lên",
};

const MATCH_LEVEL_LABELS: Record<string, string> = {
  EXACT_BRANDED_SKU: "Khớp đúng thương hiệu",
  GENERIC_UNBRANDED_SKU_EXACT_PACK: "Đúng quy cách đóng gói",
  CATEGORY_ILLUSTRATION: "Minh họa danh mục",
  STAFF_UPLOADED: "Nhân viên xác nhận",
  UNVERIFIED: "Chưa đối chiếu",
};

interface SpecEntry {
  key: string;
  value: string;
}

export function ProductsPanel({
  overview,
  initialQuery = "",
  onOverviewRefresh,
}: {
  overview: AdminOverviewData;
  initialQuery?: string;
  onOverviewRefresh?: () => void;
}) {
  const canChain = overview.capabilities.can_manage_chain;
  const storefrontOrigin = resolveSafeStorefrontOrigin(
    overview.storefront_app_origin,
  );

  const [data, setData] = useState<AdminProductsResponse | null>(null);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Filters & search
  const [qInput, setQInput] = useState(initialQuery);
  const [qDebounced, setQDebounced] = useState(initialQuery);
  const [category, setCategory] = useState("");
  const [publishedStatus, setPublishedStatus] = useState<"all" | "published" | "unpublished">("all");
  const [mediaStatus, setMediaStatus] = useState<"all" | "has_media" | "missing_media">("all");
  const [healthIssue, setHealthIssue] = useState<
    "all" | "missing_price" | "missing_image" | "missing_description" | "inactive"
  >("all");
  const [sortBy, setSortBy] = useState<
    "name_asc" | "sku_asc" | "price_asc" | "price_desc" | "published_first" | "updated_desc"
  >("published_first");
  const [page, setPage] = useState(1);

  // Bulk selection
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [bulkBusy, setBulkBusy] = useState(false);

  // Edit Drawer state
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [editingOrigin, setEditingOrigin] = useState<AdminProductRow | null>(null);
  const [formSlug, setFormSlug] = useState("");
  const [formBrand, setFormBrand] = useState("");
  const [formPackSpec, setFormPackSpec] = useState("");
  const [formPublished, setFormPublished] = useState(false);
  const [formFeatured, setFormFeatured] = useState(false);
  const [formPreorder, setFormPreorder] = useState(false);
  const [formDisplayOrder, setFormDisplayOrder] = useState(0);
  const [formKeywords, setFormKeywords] = useState("");
  const [formShortDesc, setFormShortDesc] = useState("");
  const [formDesc, setFormDesc] = useState("");
  const [formPolicy, setFormPolicy] = useState("");
  const [formSpecs, setFormSpecs] = useState<SpecEntry[]>([]);
  const [formMinQty, setFormMinQty] = useState(1);
  const [formMaxQty, setFormMaxQty] = useState(20);
  const [formQtyStep, setFormQtyStep] = useState(1);
  const [formTaxPct, setFormTaxPct] = useState(0);
  const [formWeight, setFormWeight] = useState(0);
  const [formShelfLife, setFormShelfLife] = useState(0);
  const [formMedia, setFormMedia] = useState<AdminMediaItem[]>([]);
  const [fieldErrors, setFieldErrors] = useState<Record<string, string>>({});
  const [saving, setSaving] = useState(false);
  const [uploadProgress, setUploadProgress] = useState<number | null>(null);
  const [altDrafts, setAltDrafts] = useState<Record<string, string>>({});
  const [isDirty, setIsDirty] = useState(false);

  // Core price / status / history inside Edit Drawer (shared Retail <-> Storefront sync)
  const [coreName, setCoreName] = useState("");
  const [coreBarcode, setCoreBarcode] = useState("");
  const [corePrice, setCorePrice] = useState("");
  const [coreCostPrice, setCoreCostPrice] = useState("");
  const [coreStatus, setCoreStatus] = useState<"ACTIVE" | "INACTIVE">("ACTIVE");
  const [coreReason, setCoreReason] = useState("");
  const [coreSaving, setCoreSaving] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [priceHistory, setPriceHistory] = useState<
    { audit_id: string; price_field: string; old_price_vnd: number | null; new_price_vnd: number | null; reason: string; changed_by: string; created_at: string }[]
  >([]);

  // Create Product modal
  const [createOpen, setCreateOpen] = useState(false);
  const [newSku, setNewSku] = useState("");
  const [newName, setNewName] = useState("");
  const [newCat, setNewCat] = useState("");
  const [newUnit, setNewUnit] = useState("hộp");
  const [newBrand, setNewBrand] = useState("");
  const [newPackSpec, setNewPackSpec] = useState("");
  const [newPrice, setNewPrice] = useState("");
  const [createBusy, setCreateBusy] = useState(false);

  // Create Category modal
  const [catOpen, setCatOpen] = useState(false);
  const [exportingXlsx, setExportingXlsx] = useState(false);
  const [newCatName, setNewCatName] = useState("");
  const [newCatDesc, setNewCatDesc] = useState("");
  const [catBusy, setCatBusy] = useState(false);

  const reqSeqRef = useRef(0);
  const reqKey = [page, sortBy, publishedStatus, mediaStatus, healthIssue, qDebounced, category].join("|");
  const loading = loadedKey !== reqKey;

  useEffect(() => {
    const t = setTimeout(() => {
      setQDebounced(qInput.trim());
      setPage(1);
    }, 160);
    return () => clearTimeout(t);
  }, [qInput]);

  const loadProducts = useCallback(
    async (options?: { silent?: boolean }) => {
      const seq = ++reqSeqRef.current;
      if (!options?.silent) {
        setError(null);
      }
      const params = new URLSearchParams({
        page: String(page),
        page_size: String(PAGE_SIZE),
        sort_by: sortBy,
        published_status: publishedStatus,
        media_status: mediaStatus,
        health_issue: healthIssue,
      });
      if (qDebounced) params.set("q", qDebounced);
      if (category) params.set("category", category);

      try {
        const res = await adminFetch<AdminProductsResponse>(
          `/api/v1/commerce/admin/products?${params.toString()}`,
        );
        if (reqSeqRef.current !== seq) return;
        setData(res);
        setSelectedIds((prev) => prev.filter((id) => res.items.some((r) => r.product_id === id)));
        if (editingOrigin) {
          const refreshed = res.items.find((r) => r.product_id === editingOrigin.product_id);
          if (refreshed) {
            setEditingOrigin(refreshed);
            if (!options?.silent || (!isDirty && uploadProgress === null && !saving && !coreSaving)) {
              setFormMedia(refreshed.media);
            }
          }
        }
      } catch (e) {
        if (reqSeqRef.current !== seq) return;
        if (!options?.silent) {
          setError(e instanceof Error ? e.message : "Không thể tải danh sách sản phẩm.");
        }
      } finally {
        if (reqSeqRef.current === seq) setLoadedKey(reqKey);
      }
    },
    [
      page,
      sortBy,
      publishedStatus,
      mediaStatus,
      healthIssue,
      qDebounced,
      category,
      editingOrigin,
      isDirty,
      uploadProgress,
      saving,
      coreSaving,
      reqKey,
    ],
  );

  useRealtimeDomains(
    [
      "products_pricing",
      "inventory",
      "sales",
      "commerce_orders",
      "promotions_vouchers",
      "cms_storefront",
    ],
    useCallback(() => {
      if (bulkBusy || saving || coreSaving || createBusy || catBusy || uploadProgress !== null) {
        return;
      }
      void loadProducts({ silent: true });
    }, [bulkBusy, catBusy, coreSaving, createBusy, loadProducts, saving, uploadProgress]),
  );

  useEffect(() => {
    let active = true;
    const ctrl = new AbortController();
    const seq = ++reqSeqRef.current;
    const params = new URLSearchParams({
      page: String(page),
      page_size: String(PAGE_SIZE),
      sort_by: sortBy,
      published_status: publishedStatus,
      media_status: mediaStatus,
      health_issue: healthIssue,
    });
    if (qDebounced) params.set("q", qDebounced);
    if (category) params.set("category", category);

    adminFetch<AdminProductsResponse>(`/api/v1/commerce/admin/products?${params.toString()}`, {
      signal: ctrl.signal,
    })
      .then((res) => {
        if (!active || ctrl.signal.aborted || reqSeqRef.current !== seq) return;
        setData(res);
        setError(null);
        setSelectedIds((prev) => prev.filter((id) => res.items.some((r) => r.product_id === id)));
      })
      .catch((e) => {
        if (!active || ctrl.signal.aborted || reqSeqRef.current !== seq) return;
        setError(e instanceof Error ? e.message : "Không thể tải danh sách sản phẩm.");
      })
      .finally(() => {
        if (active && !ctrl.signal.aborted && reqSeqRef.current === seq) setLoadedKey(reqKey);
      });

    return () => {
      active = false;
      ctrl.abort();
    };
  }, [page, sortBy, publishedStatus, mediaStatus, healthIssue, qDebounced, category, reqKey]);

  function openEditDrawer(row: AdminProductRow) {
    setEditingOrigin(row);
    setCoreName(row.product_name);
    setCoreBarcode(row.barcode ?? "");
    setCorePrice(String(row.selling_price_vnd ?? 0));
    setCoreCostPrice(row.cost_price_vnd != null ? String(row.cost_price_vnd) : "");
    setCoreStatus(row.status === "INACTIVE" ? "INACTIVE" : "ACTIVE");
    setCoreReason("");
    setPriceHistory([]);
    setHistoryLoading(true);
    adminFetch<{
      price_history: { audit_id: string; price_field: string; old_price_vnd: number | null; new_price_vnd: number | null; reason: string; changed_by: string; created_at: string }[];
    }>(`/api/v1/commerce/admin/products/${encodeURIComponent(row.product_id)}/history`)
      .then((h) => setPriceHistory(h.price_history ?? []))
      .catch(() => setPriceHistory([]))
      .finally(() => setHistoryLoading(false));
    setFormSlug(row.slug);
    setFormBrand(row.brand_name ?? "");
    setFormPackSpec(row.pack_spec ?? "");
    setFormPublished(row.is_published_online);
    setFormFeatured(row.is_featured);
    setFormPreorder(row.allow_preorder);
    setFormDisplayOrder(row.display_order);
    setFormKeywords(row.search_keywords ?? "");
    setFormShortDesc(row.short_description ?? "");
    setFormDesc(row.description_text ?? "");
    setFormPolicy(row.policy_note ?? "");
    setFormSpecs(
      Object.entries(row.specifications ?? {}).map(([key, value]) => ({
        key,
        value: String(value),
      })),
    );
    setFormMinQty(row.min_order_qty || 1);
    setFormMaxQty(row.max_order_qty || 20);
    setFormQtyStep(row.qty_step || 1);
    setFormTaxPct(row.tax_rate_pct || 0);
    setFormWeight(row.weight_grams || 0);
    setFormShelfLife(row.min_shelf_life_days || 0);
    setFormMedia(row.media ?? []);
    setAltDrafts(
      Object.fromEntries((row.media ?? []).map((m) => [m.media_id, m.alt_text ?? ""])),
    );
    setFieldErrors({});
    setIsDirty(false);
    setDrawerOpen(true);
  }

  function closeDrawerSafely() {
    if (isDirty) {
      const ok = window.confirm("Bạn có thay đổi chưa lưu. Bạn chắc chắn muốn đóng mà không lưu?");
      if (!ok) return;
    }
    setDrawerOpen(false);
    setEditingOrigin(null);
    setIsDirty(false);
  }

  async function saveProfile() {
    if (!editingOrigin) return;
    const errs: Record<string, string> = {};
    const slugClean = formSlug.trim().toLowerCase();
    if (!/^[a-z0-9][a-z0-9-]{1,140}$/.test(slugClean)) {
      errs.slug = "Đường dẫn chỉ gồm chữ thường không dấu, số và dấu gạch ngang (2–140 ký tự).";
    }
    if (formMinQty < 1) errs.min_order_qty = "Số lượng tối thiểu phải >= 1.";
    if (formMaxQty < formMinQty) errs.max_order_qty = "Số lượng tối đa phải >= số lượng tối thiểu.";
    if (formQtyStep < 1) errs.qty_step = "Bước tăng phải >= 1.";
    if (formPublished && editingOrigin.status !== "ACTIVE") {
      errs.is_published_online = "Sản phẩm đang ngừng kinh doanh, không thể xuất bản.";
    }
    if (formPublished && editingOrigin.selling_price_vnd <= 0) {
      errs.is_published_online = "Sản phẩm chưa có giá bán hợp lệ, không thể xuất bản.";
    }
    if (Object.keys(errs).length > 0) {
      setFieldErrors(errs);
      return;
    }

    const specsMap: Record<string, string> = {};
    for (const s of formSpecs) {
      const k = s.key.trim();
      const v = s.value.trim();
      if (k && v) specsMap[k] = v;
    }

    setSaving(true);
    setError(null);
    setNotice(null);
    setFieldErrors({});
    try {
      await adminFetch(
        `/api/v1/commerce/admin/products/${encodeURIComponent(editingOrigin.product_id)}/profile`,
        {
          method: "PUT",
          body: JSON.stringify({
            slug: slugClean,
            is_published_online: formPublished,
            is_featured: formFeatured,
            allow_preorder: formPreorder,
            short_description: formShortDesc.trim() || null,
            description_text: formDesc.trim() || null,
            specifications: specsMap,
            policy_note: formPolicy.trim() || null,
            tax_rate_pct: formTaxPct,
            weight_grams: formWeight,
            min_shelf_life_days: formShelfLife,
            min_order_qty: formMinQty,
            max_order_qty: formMaxQty,
            qty_step: formQtyStep,
            display_order: formDisplayOrder,
            search_keywords: formKeywords.trim() || null,
            brand_name: formBrand.trim() || null,
            pack_spec: formPackSpec.trim() || null,
          }),
        },
      );
      setIsDirty(false);
      setNotice(`Đã lưu cập nhật cho "${editingOrigin.product_name}".`);
      setDrawerOpen(false);
      setEditingOrigin(null);
      await loadProducts();
      onOverviewRefresh?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể lưu hồ sơ sản phẩm.");
    } finally {
      setSaving(false);
    }
  }

  async function runBulkAction(action: "PUBLISH" | "UNPUBLISH" | "FEATURE" | "UNFEATURE") {
    if (selectedIds.length === 0) return;
    setBulkBusy(true);
    setError(null);
    setNotice(null);
    try {
      const res = await adminFetch<{
        updated_count: number;
        skipped: { ref: string; reason: string }[];
      }>("/api/v1/commerce/admin/products/bulk-action", {
        method: "POST",
        body: JSON.stringify({ product_refs: selectedIds, action }),
      });
      const skipMsg =
        res.skipped.length > 0
          ? ` (bỏ qua ${res.skipped.length}: ${res.skipped
              .slice(0, 2)
              .map((s) => `${s.ref} - ${s.reason}`)
              .join("; ")})`
          : "";
      setNotice(`Đã cập nhật ${res.updated_count} sản phẩm${skipMsg}.`);
      setSelectedIds([]);
      await loadProducts();
      onOverviewRefresh?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Thao tác hàng loạt thất bại.");
    } finally {
      setBulkBusy(false);
    }
  }

  function uploadMediaWithProgress(productId: string, file: File) {
    setError(null);
    setNotice(null);
    setUploadProgress(0);
    const fd = new FormData();
    fd.append("file", file);
    const qs = new URLSearchParams({
      is_primary: formMedia.length === 0 ? "true" : "false",
      source_type: "UPLOAD_STAFF",
      match_level: "STAFF_UPLOADED",
    });
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `/api/v1/commerce/admin/products/${encodeURIComponent(productId)}/media?${qs.toString()}`);
    xhr.withCredentials = true;
    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable) setUploadProgress(Math.round((ev.loaded / ev.total) * 100));
    };
    xhr.onload = () => {
      setUploadProgress(null);
      if (xhr.status >= 200 && xhr.status < 300) {
        try {
          const created = JSON.parse(xhr.responseText) as AdminMediaItem;
          setFormMedia((prev) => (created.is_primary ? [created, ...prev.map((m) => ({ ...m, is_primary: false }))] : [...prev, created]));
          setAltDrafts((prev) => ({ ...prev, [created.media_id]: created.alt_text ?? "" }));
          setNotice("Đã tải ảnh sản phẩm mới.");
          void loadProducts();
        } catch {
          void loadProducts();
        }
      } else {
        try {
          const errBody = JSON.parse(xhr.responseText) as { message?: string };
          setError(errBody.message ?? "Tải ảnh thất bại.");
        } catch {
          setError("Tải ảnh thất bại.");
        }
      }
    };
    xhr.onerror = () => {
      setUploadProgress(null);
      setError("Lỗi kết nối khi tải ảnh.");
    };
    xhr.send(fd);
  }

  async function setPrimaryImage(mediaId: string) {
    if (!editingOrigin) return;
    setError(null);
    try {
      await adminFetch(
        `/api/v1/commerce/admin/products/${encodeURIComponent(editingOrigin.product_id)}/media/${encodeURIComponent(mediaId)}`,
        { method: "PATCH", body: JSON.stringify({ is_primary: true }) },
      );
      setFormMedia((prev) => prev.map((m) => ({ ...m, is_primary: m.media_id === mediaId })));
      setNotice("Đã đặt ảnh đại diện.");
      await loadProducts();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể cập nhật ảnh đại diện.");
    }
  }

  async function saveAltText(mediaId: string) {
    if (!editingOrigin) return;
    setError(null);
    try {
      const nextAlt = (altDrafts[mediaId] ?? "").trim();
      await adminFetch(
        `/api/v1/commerce/admin/products/${encodeURIComponent(editingOrigin.product_id)}/media/${encodeURIComponent(mediaId)}`,
        { method: "PATCH", body: JSON.stringify({ alt_text: nextAlt }) },
      );
      setFormMedia((prev) =>
        prev.map((m) => (m.media_id === mediaId ? { ...m, alt_text: nextAlt } : m)),
      );
      setNotice("Đã lưu mô tả ảnh.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể lưu mô tả ảnh.");
    }
  }

  async function moveMedia(idx: number, dir: -1 | 1) {
    if (!editingOrigin) return;
    const target = idx + dir;
    if (target < 0 || target >= formMedia.length) return;
    const next = [...formMedia];
    const [moved] = next.splice(idx, 1);
    next.splice(target, 0, moved);
    setFormMedia(next);
    try {
      await adminFetch(
        `/api/v1/commerce/admin/products/${encodeURIComponent(editingOrigin.product_id)}/media/reorder`,
        { method: "PUT", body: JSON.stringify({ media_ids: next.map((m) => m.media_id) }) },
      );
      setNotice("Đã sắp xếp lại thứ tự ảnh.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể đổi thứ tự ảnh.");
    }
  }

  async function deleteImage(mediaId: string) {
    if (!editingOrigin) return;
    setError(null);
    try {
      await adminFetch(
        `/api/v1/commerce/admin/products/${encodeURIComponent(editingOrigin.product_id)}/media/${encodeURIComponent(mediaId)}`,
        { method: "DELETE" },
      );
      setFormMedia((prev) => prev.filter((m) => m.media_id !== mediaId));
      setNotice("Đã xóa ảnh sản phẩm.");
      await loadProducts();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể xóa ảnh.");
    }
  }

  async function handleCreateProduct(e: React.FormEvent) {
    e.preventDefault();
    setCreateBusy(true);
    setError(null);
    setNotice(null);
    try {
      await adminFetch("/api/v1/products", {
        method: "POST",
        body: JSON.stringify({
          external_product_id: newSku.trim(),
          product_name: newName.trim(),
          category: newCat.trim() || "Chưa phân loại",
          unit: newUnit.trim() || null,
          brand_name: newBrand.trim() || null,
          pack_spec: newPackSpec.trim() || null,
          selling_price: newPrice.trim() || null,
          currency: "VND",
          status: "ACTIVE",
        }),
      });
      setCreateOpen(false);
      setNewSku("");
      setNewName("");
      setNewBrand("");
      setNewPackSpec("");
      setNewPrice("");
      setNotice("Đã tạo sản phẩm mới trong danh mục chung. Hãy tải ảnh và xuất bản khi sẵn sàng.");
      await loadProducts();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tạo sản phẩm mới.");
    } finally {
      setCreateBusy(false);
    }
  }

  async function handleCreateCategory(e: React.FormEvent) {
    e.preventDefault();
    setCatBusy(true);
    setError(null);
    setNotice(null);
    try {
      await adminFetch("/api/v1/products/categories", {
        method: "POST",
        body: JSON.stringify({
          name: newCatName.trim(),
          description: newCatDesc.trim() || null,
        }),
      });
      setCatOpen(false);
      setNewCatName("");
      setNewCatDesc("");
      setNotice("Đã thêm danh mục sản phẩm mới.");
      await loadProducts();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tạo danh mục mới.");
    } finally {
      setCatBusy(false);
    }
  }

  const allOnPageSelected = useMemo(() => {
    const items = data?.items ?? [];
    return items.length > 0 && items.every((r) => selectedIds.includes(r.product_id));
  }, [data, selectedIds]);

  const totalPages = Math.max(1, Math.ceil((data?.total ?? 0) / PAGE_SIZE));

  return (
    <div className="space-y-4">
      {/* Header & actions */}
      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E3EDE7] bg-white p-5">
        <div>
          <h2 className="text-base font-bold text-[#0E2419]">Sản phẩm &amp; Danh mục trực tuyến</h2>
          <p className="mt-0.5 text-xs text-[#64748B]">
            Đồng bộ danh mục gốc — chỉ mở bán sản phẩm đủ giá, mô tả và ảnh.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            data-testid="website-admin-export-xlsx-btn"
            disabled={exportingXlsx}
            onClick={async () => {
              if (exportingXlsx) return;
              setExportingXlsx(true);
              setError(null);
              try {
                const { blob, filename } = await downloadProductsXlsx({
                  q: qDebounced || undefined,
                  category: category || undefined,
                  publishedOnly: publishedStatus === "published",
                });
                const url = window.URL.createObjectURL(blob);
                const a = document.createElement("a");
                a.href = url;
                a.download = filename;
                document.body.appendChild(a);
                a.click();
                a.remove();
                window.URL.revokeObjectURL(url);
                setNotice(`Đã xuất tệp Excel "${filename}" với mã chuẩn SP0001… và ảnh sản phẩm.`);
              } catch (err) {
                setError(err instanceof Error ? err.message : "Không thể xuất tệp Excel danh mục.");
              } finally {
                setExportingXlsx(false);
              }
            }}
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs font-semibold text-[#0E2419] hover:bg-[#F1F5F9] disabled:opacity-60"
          >
            <FileSpreadsheet className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
            {exportingXlsx ? "Đang tạo Excel..." : "Xuất Excel (.xlsx)"}
          </button>
          {canChain ? (
            <>
              <button
                type="button"
                onClick={() => setCatOpen(true)}
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[#CBD5E1] bg-white px-3 text-xs font-semibold text-[#0E2419] hover:bg-[#F1F5F9]"
              >
                <FolderPlus className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                Danh mục mới
              </button>
              <button
                type="button"
                onClick={() => setCreateOpen(true)}
                className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-[#15803D] px-3.5 text-xs font-semibold text-white hover:bg-[#126B32]"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                Thêm sản phẩm mới
              </button>
            </>
          ) : null}
        </div>
      </div>

      {/* Summary KPI strip */}
      {data?.summary_counts ? (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
          {[
            { label: "Tổng sản phẩm", value: data.summary_counts.total, tone: "text-[#0E2419]" },
            { label: "Đã xuất bản", value: data.summary_counts.published, tone: "text-[#047857]" },
            { label: "Nổi bật", value: data.summary_counts.featured, tone: "text-[#2457D6]" },
            {
              label: "Đang bán thiếu ảnh",
              value: data.summary_counts.missing_image_published,
              tone: data.summary_counts.missing_image_published > 0 ? "text-[#B91C1C]" : "text-[#047857]",
            },
            { label: "Thiếu giá bán", value: data.summary_counts.missing_price, tone: "text-[#B45309]" },
          ].map((k) => (
            <div key={k.label} className="rounded-xl border border-[#E3EDE7] bg-white px-4 py-3">
              <p className="text-[11px] font-medium text-[#64748B]">{k.label}</p>
              <p className={`mt-0.5 text-xl font-bold tabular-nums ${k.tone}`}>{k.value}</p>
            </div>
          ))}
        </div>
      ) : null}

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

      {/* Search & Filter bar */}
      <div className="grid gap-2.5 rounded-2xl border border-[#E3EDE7] bg-white p-3.5 sm:grid-cols-2 sm:p-4 lg:grid-cols-6">
        <div className="relative sm:col-span-2 lg:col-span-2">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-[#64748B]" aria-hidden="true" />
          <input
            type="search"
            value={qInput}
            onChange={(e) => setQInput(e.target.value)}
            placeholder="Tìm tên hoặc mã sản phẩm…"
            className="h-10 w-full rounded-xl border border-[#CBD5E1] bg-[#F7FAF8] pl-9 pr-3 text-base text-[#0E2419] focus:border-[#15803D] focus:bg-white focus:outline-none sm:h-9 sm:text-xs"
          />
        </div>
        <select
          aria-label="Lọc danh mục"
          value={category}
          onChange={(e) => {
            setCategory(e.target.value);
            setPage(1);
          }}
          className="h-10 rounded-xl border border-[#CBD5E1] bg-white px-3 text-base focus:border-[#15803D] focus:outline-none sm:h-9 sm:text-xs"
        >
          <option value="">Tất cả danh mục</option>
          {(data?.categories ?? []).map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        <select
          aria-label="Lọc xuất bản"
          value={publishedStatus}
          onChange={(e) => {
            setPublishedStatus(e.target.value as "all" | "published" | "unpublished");
            setPage(1);
          }}
          className="h-10 rounded-xl border border-[#CBD5E1] bg-white px-3 text-base focus:border-[#15803D] focus:outline-none sm:h-9 sm:text-xs"
        >
          <option value="all">Mọi trạng thái hiển thị</option>
          <option value="published">Đang mở bán trực tuyến</option>
          <option value="unpublished">Chưa xuất bản</option>
        </select>
        <select
          aria-label="Lọc vấn đề dữ liệu"
          value={healthIssue}
          onChange={(e) => {
            setHealthIssue(e.target.value as typeof healthIssue);
            setMediaStatus("all");
            setPage(1);
          }}
          className="h-10 rounded-xl border border-[#CBD5E1] bg-white px-3 text-base focus:border-[#15803D] focus:outline-none sm:h-9 sm:text-xs"
        >
          <option value="all">Mọi chất lượng</option>
          <option value="missing_image">Thiếu ảnh</option>
          <option value="missing_price">Thiếu giá bán</option>
          <option value="missing_description">Thiếu mô tả</option>
          <option value="inactive">Ngừng kinh doanh</option>
        </select>
        <select
          aria-label="Sắp xếp"
          value={sortBy}
          onChange={(e) => {
            setSortBy(e.target.value as typeof sortBy);
            setPage(1);
          }}
          className="h-10 rounded-xl border border-[#CBD5E1] bg-white px-3 text-base focus:border-[#15803D] focus:outline-none sm:h-9 sm:text-xs"
        >
          <option value="published_first">Ưu tiên đang mở bán</option>
          <option value="sku_asc">Mã sản phẩm tăng dần</option>
          <option value="name_asc">Tên A → Z</option>
          <option value="price_asc">Giá tăng dần</option>
          <option value="price_desc">Giá giảm dần</option>
          <option value="updated_desc">Mới cập nhật</option>
        </select>
      </div>

      {/* Bulk action bar */}
      {canChain && selectedIds.length > 0 ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] px-4 py-2.5 text-xs">
          <span className="font-semibold text-[#15803D]">
            Đã chọn {selectedIds.length} sản phẩm
          </span>
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              disabled={bulkBusy}
              onClick={() => void runBulkAction("PUBLISH")}
              className="rounded-lg bg-[#15803D] px-2.5 py-1.5 font-semibold text-white hover:bg-[#126B32] disabled:opacity-50"
            >
              Xuất bản
            </button>
            <button
              type="button"
              disabled={bulkBusy}
              onClick={() => void runBulkAction("UNPUBLISH")}
              className="rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 font-semibold text-[#334155] hover:bg-[#F1F5F9] disabled:opacity-50"
            >
              Gỡ khỏi trang bán hàng
            </button>
            <button
              type="button"
              disabled={bulkBusy}
              onClick={() => void runBulkAction("FEATURE")}
              className="rounded-lg bg-[#2457D6] px-2.5 py-1.5 font-semibold text-white hover:opacity-90 disabled:opacity-50"
            >
              Đánh dấu nổi bật
            </button>
            <button
              type="button"
              disabled={bulkBusy}
              onClick={() => void runBulkAction("UNFEATURE")}
              className="rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 font-semibold text-[#334155] hover:bg-[#F1F5F9] disabled:opacity-50"
            >
              Bỏ nổi bật
            </button>
            <button
              type="button"
              onClick={() => setSelectedIds([])}
              className="px-2 py-1 font-medium text-[#64748B] hover:underline"
            >
              Bỏ chọn
            </button>
          </div>
        </div>
      ) : null}

      {/* Table (Tablet/Desktop >=768px) + Executive Cards (Mobile <768px) */}
      <div className="overflow-hidden rounded-2xl border border-[#E3EDE7] bg-white">
        <div className="divide-y divide-[#F1F5F9] md:hidden">
          {loading && !data ? (
            <div className="px-4 py-10 text-center text-xs text-[#64748B]">
              <Loader2 className="mx-auto mb-2 h-5 w-5 animate-spin text-[#15803D]" aria-hidden="true" />
              Đang tải danh sách sản phẩm…
            </div>
          ) : (data?.items ?? []).length === 0 ? (
            <div className="px-4 py-10 text-center text-xs text-[#64748B]">
              Không tìm thấy sản phẩm khớp bộ lọc hiện tại.
            </div>
          ) : (
            (data?.items ?? []).map((row) => {
              const thumb = row.media.find((m) => m.is_primary) ?? row.media[0] ?? null;
              const checked = selectedIds.includes(row.product_id);
              const hasPromo =
                row.active_promo_discount_pct &&
                row.effective_sale_price_vnd != null &&
                row.effective_sale_price_vnd < row.selling_price_vnd;
              return (
                <div key={row.product_id} className="space-y-2.5 p-3.5 text-xs">
                  <div className="flex items-start gap-2.5">
                    {canChain ? (
                      <input
                        type="checkbox"
                        aria-label={`Chọn ${row.product_name}`}
                        checked={checked}
                        onChange={(e) => {
                          setSelectedIds((prev) =>
                            e.target.checked
                              ? [...prev, row.product_id]
                              : prev.filter((id) => id !== row.product_id),
                          );
                        }}
                        className="mt-1 h-4.5 w-4.5 shrink-0 accent-[#15803D]"
                      />
                    ) : null}
                    <div className="product-media-stage flex h-12 w-12 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-[#E3EDE7] bg-white p-1">
                      {thumb ? (
                        <img
                          src={thumb.thumbnail_url}
                          alt={thumb.alt_text || row.product_name}
                          loading="lazy"
                          decoding="async"
                          className="h-full w-full object-contain"
                        />
                      ) : (
                        <Package className="h-4 w-4 text-[#CBD5E1]" aria-hidden="true" />
                      )}
                    </div>
                    <div className="min-w-0 flex-1">
                      <p className="line-clamp-2 text-[13px] font-bold leading-snug text-[#0E2419]">
                        {row.product_name}
                      </p>
                      <p className="mt-0.5 text-[11px] text-[#64748B]">
                        <span className="font-mono font-semibold text-[#1E40AF]">
                          {row.product_code || row.sku}
                        </span>
                        {row.category ? ` · ${row.category}` : ""}
                      </p>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#F7FAF8] px-3 py-2">
                    <div className="tabular-nums">
                      {hasPromo ? (
                        <div className="flex flex-wrap items-baseline gap-1.5">
                          <span className="text-sm font-extrabold text-[#DC2626]">
                            {formatVnd(row.effective_sale_price_vnd)}
                          </span>
                          <span className="text-[11px] text-[#64748B] line-through">
                            {formatVnd(row.selling_price_vnd)}
                          </span>
                          <span className="rounded bg-red-50 px-1.5 py-0.5 text-[10px] font-bold text-red-700">
                            -{row.active_promo_discount_pct}%
                          </span>
                        </div>
                      ) : (
                        <span className="text-sm font-bold text-[#0E2419]">
                          {formatVnd(row.selling_price_vnd)}
                        </span>
                      )}
                      <p className="text-[11px] text-[#475569]">
                        Tồn trực tuyến: <strong>{row.total_sellable_qty}</strong> · {row.media.length} ảnh
                      </p>
                    </div>

                    <div className="flex items-center gap-1.5">
                      <span
                        className={`whitespace-nowrap rounded-full px-2 py-0.5 text-[10.5px] font-semibold ${
                          row.is_published_online
                            ? "bg-[#ECFDF5] text-[#047857]"
                            : "bg-[#F1F5F9] text-[#64748B]"
                        }`}
                      >
                        {row.is_published_online ? "Mở bán" : "Đang ẩn"}
                      </span>
                      <button
                        type="button"
                        onClick={() => openEditDrawer(row)}
                        className="inline-flex min-h-[36px] items-center rounded-lg border border-[#CBD5E1] bg-white px-3 text-xs font-semibold text-[#0E2419] hover:border-[#15803D]"
                      >
                        {canChain ? "Chỉnh sửa" : "Xem"}
                      </button>
                    </div>
                  </div>
                </div>
              );
            })
          )}
        </div>

        <div className="hidden overflow-x-auto md:block">
          <table className="w-full min-w-[820px] text-left text-xs">
            <thead className="border-b border-[#E3EDE7] bg-[#F7FAF8] text-[#475569]">
              <tr>
                {canChain ? (
                  <th className="w-10 px-4 py-3">
                    <input
                      type="checkbox"
                      aria-label="Chọn tất cả trên trang"
                      checked={allOnPageSelected}
                      onChange={(e) => {
                        const pageIds = (data?.items ?? []).map((r) => r.product_id);
                        if (e.target.checked) {
                          setSelectedIds((prev) => Array.from(new Set([...prev, ...pageIds])));
                        } else {
                          setSelectedIds((prev) => prev.filter((id) => !pageIds.includes(id)));
                        }
                      }}
                      className="h-4 w-4 accent-[#15803D]"
                    />
                  </th>
                ) : null}
                <th className="px-3 py-3 font-semibold">Sản phẩm</th>
                <th className="px-3 py-3 font-semibold">Danh mục &amp; Quy cách</th>
                <th className="px-3 py-3 text-right font-semibold">Giá bán</th>
                <th className="px-3 py-3 text-right font-semibold">Tồn bán trực tuyến</th>
                <th className="px-3 py-3 font-semibold">Trạng thái</th>
                <th className="px-4 py-3 text-right font-semibold">Thao tác</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#F1F5F9]">
              {loading && !data ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center text-[#64748B]">
                    <Loader2 className="mx-auto mb-2 h-5 w-5 animate-spin text-[#15803D]" aria-hidden="true" />
                    Đang tải danh sách sản phẩm…
                  </td>
                </tr>
              ) : (data?.items ?? []).length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-12 text-center text-[#64748B]">
                    Không tìm thấy sản phẩm khớp bộ lọc hiện tại.
                  </td>
                </tr>
              ) : (
                (data?.items ?? []).map((row) => {
                  const thumb = row.media.find((m) => m.is_primary) ?? row.media[0] ?? null;
                  const checked = selectedIds.includes(row.product_id);
                  return (
                    <tr key={row.product_id} className="hover:bg-[#F7FAF8]/80">
                      {canChain ? (
                        <td className="px-4 py-2.5">
                          <input
                            type="checkbox"
                            aria-label={`Chọn ${row.product_name}`}
                            checked={checked}
                            onChange={(e) => {
                              setSelectedIds((prev) =>
                                e.target.checked
                                  ? [...prev, row.product_id]
                                  : prev.filter((id) => id !== row.product_id),
                              );
                            }}
                            className="h-4 w-4 accent-[#15803D]"
                          />
                        </td>
                      ) : null}
                      <td className="px-3 py-2.5">
                        <div className="flex items-center gap-3">
                          <div className="product-media-stage flex h-11 w-11 shrink-0 items-center justify-center overflow-hidden rounded-lg border border-[#E3EDE7] bg-white p-0.5">
                            {thumb ? (
                              <img
                                src={thumb.thumbnail_url}
                                alt={thumb.alt_text || row.product_name}
                                loading="lazy"
                                decoding="async"
                                className="h-full w-full object-contain"
                              />
                            ) : (
                              <Package className="h-4 w-4 text-[#CBD5E1]" aria-hidden="true" />
                            )}
                          </div>
                          <div className="min-w-0">
                            <p className="truncate font-semibold text-[#0E2419]">{row.product_name}</p>
                            <p className="font-mono text-[10px] text-[#64748B]">
                              <span className="font-semibold text-[#1E40AF]">
                                {row.product_code || row.sku}
                              </span>{" "}
                              · {row.media.length} ảnh
                            </p>
                          </div>
                        </div>
                      </td>
                      <td className="px-3 py-2.5 text-[#475569]">
                        <p>{row.category ?? "—"}</p>
                        <p className="text-[11px] text-[#64748B]">{row.pack_spec || row.unit || "—"}</p>
                      </td>
                      <td className="px-3 py-2.5 text-right font-semibold whitespace-nowrap tabular-nums text-[#0E2419]">
                        {row.active_promo_discount_pct && row.effective_sale_price_vnd != null && row.effective_sale_price_vnd < row.selling_price_vnd ? (
                          <div>
                            <p className="font-extrabold whitespace-nowrap text-[#DC2626]">{formatVnd(row.effective_sale_price_vnd)}</p>
                            <p className="text-[10px] font-normal whitespace-nowrap text-[#64748B] line-through">
                              {formatVnd(row.selling_price_vnd)}
                            </p>
                            <span className="inline-block whitespace-nowrap rounded bg-red-50 px-1.5 py-0.5 text-[10px] font-bold text-red-700">
                              Giảm {row.active_promo_discount_pct}%
                            </span>
                          </div>
                        ) : (
                          formatVnd(row.selling_price_vnd)
                        )}
                      </td>
                      <td className="px-3 py-2.5 text-right font-semibold tabular-nums text-[#0E2419]">
                        {row.total_sellable_qty}
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="flex flex-wrap gap-1">
                          <span
                            className={`whitespace-nowrap rounded-full px-2 py-0.5 text-[10px] font-semibold ${
                              row.is_published_online
                                ? "bg-[#ECFDF5] text-[#047857]"
                                : "bg-[#F1F5F9] text-[#64748B]"
                            }`}
                          >
                            {row.is_published_online ? "Đang mở bán" : "Đang ẩn"}
                          </span>
                          {row.is_featured ? (
                            <span className="rounded-full bg-[#EFF6FF] px-2 py-0.5 text-[10px] font-semibold text-[#2457D6]">
                              Nổi bật
                            </span>
                          ) : null}
                          {row.missing_fields.map((mf) => (
                            <span
                              key={mf}
                              className="inline-flex items-center gap-0.5 rounded-full bg-[#FFFBEB] px-2 py-0.5 text-[10px] font-medium text-[#B45309]"
                            >
                              <AlertTriangle className="h-2.5 w-2.5" aria-hidden="true" />
                              {MISSING_LABELS[mf] ?? mf}
                            </span>
                          ))}
                        </div>
                      </td>
                      <td className="px-4 py-2.5 text-right">
                        <div className="inline-flex items-center gap-1.5">
                          {storefrontOrigin && row.is_published_online ? (
                            <a
                              href={`${storefrontOrigin}/products/${encodeURIComponent(row.slug)}`}
                              target="_blank"
                              rel="noopener noreferrer"
                              title="Xem trên cửa hàng"
                              className="inline-flex h-7 w-7 items-center justify-center rounded-lg border border-[#E3EDE7] text-[#475569] hover:border-[#15803D] hover:text-[#15803D]"
                            >
                              <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                            </a>
                          ) : null}
                          <button
                            type="button"
                            onClick={() => openEditDrawer(row)}
                            className="rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1 text-[11px] font-semibold text-[#0E2419] hover:border-[#15803D] hover:text-[#15803D]"
                          >
                            {canChain ? "Chỉnh sửa" : "Xem"}
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination */}
        <div className="flex items-center justify-between border-t border-[#E3EDE7] bg-[#F7FAF8] px-4 py-3 text-xs text-[#475569]">
          <span className="tabular-nums">
            Tổng <strong>{data?.total ?? 0}</strong> sản phẩm · Trang {page}/{totalPages}
          </span>
          <div className="flex items-center gap-1.5">
            <button
              type="button"
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#CBD5E1] bg-white px-2.5 font-semibold disabled:opacity-45"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              Trước
            </button>
            <button
              type="button"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#CBD5E1] bg-white px-2.5 font-semibold disabled:opacity-45"
            >
              Sau
              <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>

      {/* Slide-over Edit Drawer */}
      {drawerOpen && editingOrigin ? (
        <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label="Chỉnh sửa sản phẩm">
          <div className="fixed inset-0 bg-[#0E2419]/40" onClick={closeDrawerSafely} />
          <div className="relative flex h-full w-full max-w-2xl flex-col bg-white shadow-2xl">
            <div className="flex items-center justify-between border-b border-[#E3EDE7] px-6 py-4">
              <div className="min-w-0">
                <p className="font-mono text-[11px] font-semibold text-[#64748B]">
                  {editingOrigin.product_code || editingOrigin.sku}
                  {editingOrigin.product_code && editingOrigin.product_code !== editingOrigin.sku
                    ? ` (Mã cũ: ${editingOrigin.sku})`
                    : ""}
                </p>
                <h3 className="truncate text-base font-bold text-[#0E2419]">
                  {editingOrigin.product_name}
                </h3>
              </div>
              <button
                type="button"
                aria-label="Đóng"
                onClick={closeDrawerSafely}
                className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#F1F5F9]"
              >
                <X className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>

            <div className="flex-1 space-y-6 overflow-y-auto p-6 text-xs">
              {/* Group 1: Visibility & Basic Info */}
              <section className="space-y-3">
                <h4 className="text-xs font-bold uppercase tracking-wide text-[#15803D]">
                  1. Hiển thị &amp; thông tin cơ bản
                </h4>
                <div className="flex flex-wrap gap-4 rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] p-3">
                  <label className="flex cursor-pointer items-center gap-2 font-semibold text-[#0E2419]">
                    <input
                      type="checkbox"
                      disabled={!canChain}
                      checked={formPublished}
                      onChange={(e) => {
                        setFormPublished(e.target.checked);
                        setIsDirty(true);
                      }}
                      className="h-4 w-4 accent-[#15803D]"
                    />
                    Xuất bản trực tuyến
                  </label>
                  <label className="flex cursor-pointer items-center gap-2 font-semibold text-[#0E2419]">
                    <input
                      type="checkbox"
                      disabled={!canChain}
                      checked={formFeatured}
                      onChange={(e) => {
                        setFormFeatured(e.target.checked);
                        setIsDirty(true);
                      }}
                      className="h-4 w-4 accent-[#2457D6]"
                    />
                    Sản phẩm nổi bật
                  </label>
                  <label className="flex cursor-pointer items-center gap-2 font-semibold text-[#0E2419]">
                    <input
                      type="checkbox"
                      disabled={!canChain}
                      checked={formPreorder}
                      onChange={(e) => {
                        setFormPreorder(e.target.checked);
                        setIsDirty(true);
                      }}
                      className="h-4 w-4 accent-[#B45309]"
                    />
                    Cho phép đặt trước
                  </label>
                </div>
                {fieldErrors.is_published_online ? (
                  <p className="text-[11px] font-medium text-[#B91C1C]">
                    {fieldErrors.is_published_online}
                  </p>
                ) : null}

                <div className="grid gap-3 sm:grid-cols-2">
                  <label className="block font-semibold text-[#334155]">
                    Đường dẫn
                    <input
                      disabled={!canChain}
                      value={formSlug}
                      onChange={(e) => {
                        setFormSlug(e.target.value);
                        setIsDirty(true);
                      }}
                      className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 font-mono text-xs focus:border-[#15803D] focus:outline-none disabled:bg-[#F7FAF8]"
                    />
                    {fieldErrors.slug ? (
                      <span className="mt-0.5 block font-normal text-[#B91C1C]">{fieldErrors.slug}</span>
                    ) : null}
                  </label>
                  <label className="block font-semibold text-[#334155]">
                    Thứ tự ưu tiên
                    <input
                      type="number"
                      min={0}
                      disabled={!canChain}
                      value={formDisplayOrder}
                      onChange={(e) => {
                        setFormDisplayOrder(Number(e.target.value) || 0);
                        setIsDirty(true);
                      }}
                      className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 tabular-nums focus:border-[#15803D] focus:outline-none disabled:bg-[#F7FAF8]"
                    />
                  </label>
                  <label className="block font-semibold text-[#334155]">
                    Nhãn hiệu (nếu có)
                    <input
                      disabled={!canChain}
                      value={formBrand}
                      onChange={(e) => {
                        setFormBrand(e.target.value);
                        setIsDirty(true);
                      }}
                      className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 focus:border-[#15803D] focus:outline-none disabled:bg-[#F7FAF8]"
                    />
                  </label>
                  <label className="block font-semibold text-[#334155]">
                    Quy cách đóng gói
                    <input
                      disabled={!canChain}
                      value={formPackSpec}
                      onChange={(e) => {
                        setFormPackSpec(e.target.value);
                        setIsDirty(true);
                      }}
                      placeholder="Ví dụ: Túi 1 kg"
                      className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 focus:border-[#15803D] focus:outline-none disabled:bg-[#F7FAF8]"
                    />
                  </label>
                </div>

                <label className="block font-semibold text-[#334155]">
                  Từ khóa tìm kiếm bổ sung (cách nhau bằng dấu cách)
                  <input
                    disabled={!canChain}
                    value={formKeywords}
                    onChange={(e) => {
                      setFormKeywords(e.target.value);
                      setIsDirty(true);
                    }}
                    placeholder="Ví dụ: gao tam thom nau com"
                    className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 focus:border-[#15803D] focus:outline-none disabled:bg-[#F7FAF8]"
                  />
                </label>
              </section>

              {/* Group 2: Descriptions & Specs */}
              <section className="space-y-3 border-t border-[#E3EDE7] pt-5">
                <h4 className="text-xs font-bold uppercase tracking-wide text-[#15803D]">
                  2. Nội dung mô tả &amp; thông số
                </h4>
                <label className="block font-semibold text-[#334155]">
                  Mô tả ngắn
                  <input
                    disabled={!canChain}
                    maxLength={320}
                    value={formShortDesc}
                    onChange={(e) => {
                      setFormShortDesc(e.target.value);
                      setIsDirty(true);
                    }}
                    className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 focus:border-[#15803D] focus:outline-none disabled:bg-[#F7FAF8]"
                  />
                </label>
                <label className="block font-semibold text-[#334155]">
                  Mô tả chi tiết
                  <textarea
                    rows={3}
                    disabled={!canChain}
                    value={formDesc}
                    onChange={(e) => {
                      setFormDesc(e.target.value);
                      setIsDirty(true);
                    }}
                    className="mt-1 w-full rounded-xl border border-[#CBD5E1] px-3 py-2 focus:border-[#15803D] focus:outline-none disabled:bg-[#F7FAF8]"
                  />
                </label>
                <label className="block font-semibold text-[#334155]">
                  Ghi chú chính sách nhận/đổi trả
                  <textarea
                    rows={2}
                    disabled={!canChain}
                    value={formPolicy}
                    onChange={(e) => {
                      setFormPolicy(e.target.value);
                      setIsDirty(true);
                    }}
                    className="mt-1 w-full rounded-xl border border-[#CBD5E1] px-3 py-2 focus:border-[#15803D] focus:outline-none disabled:bg-[#F7FAF8]"
                  />
                </label>

                <div className="space-y-2">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-[#334155]">Bảng thông số</span>
                    {canChain ? (
                      <button
                        type="button"
                        onClick={() => {
                          setFormSpecs((prev) => [...prev, { key: "", value: "" }]);
                          setIsDirty(true);
                        }}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#CBD5E1] px-2 py-1 text-[11px] font-semibold text-[#15803D] hover:bg-[#E9F7EE]"
                      >
                        <Plus className="h-3 w-3" aria-hidden="true" />
                        Thêm dòng
                      </button>
                    ) : null}
                  </div>
                  {formSpecs.map((spec, idx) => (
                    <div key={idx} className="flex gap-2">
                      <input
                        disabled={!canChain}
                        placeholder="Tên thông số"
                        value={spec.key}
                        onChange={(e) => {
                          setFormSpecs((prev) =>
                            prev.map((s, i) => (i === idx ? { ...s, key: e.target.value } : s)),
                          );
                          setIsDirty(true);
                        }}
                        className="h-8 w-2/5 rounded-lg border border-[#CBD5E1] px-2.5 text-xs"
                      />
                      <input
                        disabled={!canChain}
                        placeholder="Giá trị"
                        value={spec.value}
                        onChange={(e) => {
                          setFormSpecs((prev) =>
                            prev.map((s, i) => (i === idx ? { ...s, value: e.target.value } : s)),
                          );
                          setIsDirty(true);
                        }}
                        className="h-8 flex-1 rounded-lg border border-[#CBD5E1] px-2.5 text-xs"
                      />
                      {canChain ? (
                        <button
                          type="button"
                          aria-label="Xóa thông số"
                          onClick={() => {
                            setFormSpecs((prev) => prev.filter((_, i) => i !== idx));
                            setIsDirty(true);
                          }}
                          className="rounded-lg p-1.5 text-[#64748B] hover:bg-[#FEF2F2] hover:text-[#B91C1C]"
                        >
                          <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                        </button>
                      ) : null}
                    </div>
                  ))}
                </div>
              </section>

              {/* Group 3: Qty, Tax & Logistics */}
              <section className="space-y-3 border-t border-[#E3EDE7] pt-5">
                <h4 className="text-xs font-bold uppercase tracking-wide text-[#15803D]">
                  3. Giới hạn mua &amp; thuế
                </h4>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
                  <label className="block font-semibold text-[#334155]">
                    Tối thiểu
                    <input
                      type="number"
                      min={1}
                      disabled={!canChain}
                      value={formMinQty}
                      onChange={(e) => {
                        setFormMinQty(Math.max(1, Number(e.target.value) || 1));
                        setIsDirty(true);
                      }}
                      className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 tabular-nums"
                    />
                  </label>
                  <label className="block font-semibold text-[#334155]">
                    Tối đa
                    <input
                      type="number"
                      min={1}
                      disabled={!canChain}
                      value={formMaxQty}
                      onChange={(e) => {
                        setFormMaxQty(Math.max(1, Number(e.target.value) || 1));
                        setIsDirty(true);
                      }}
                      className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 tabular-nums"
                    />
                  </label>
                  <label className="block font-semibold text-[#334155]">
                    Bước tăng
                    <input
                      type="number"
                      min={1}
                      disabled={!canChain}
                      value={formQtyStep}
                      onChange={(e) => {
                        setFormQtyStep(Math.max(1, Number(e.target.value) || 1));
                        setIsDirty(true);
                      }}
                      className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 tabular-nums"
                    />
                  </label>
                  <label className="block font-semibold text-[#334155]">
                    Thuế VAT (%)
                    <input
                      type="number"
                      min={0}
                      max={100}
                      step={0.5}
                      disabled={!canChain}
                      value={formTaxPct}
                      onChange={(e) => {
                        setFormTaxPct(Number(e.target.value) || 0);
                        setIsDirty(true);
                      }}
                      className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 tabular-nums"
                    />
                  </label>
                  <label className="block font-semibold text-[#334155]">
                    Khối lượng (g)
                    <input
                      type="number"
                      min={0}
                      disabled={!canChain}
                      value={formWeight}
                      onChange={(e) => {
                        setFormWeight(Number(e.target.value) || 0);
                        setIsDirty(true);
                      }}
                      className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 tabular-nums"
                    />
                  </label>
                  <label className="block font-semibold text-[#334155]">
                    HSD tối thiểu (ngày)
                    <input
                      type="number"
                      min={0}
                      disabled={!canChain}
                      value={formShelfLife}
                      onChange={(e) => {
                        setFormShelfLife(Number(e.target.value) || 0);
                        setIsDirty(true);
                      }}
                      className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 tabular-nums"
                    />
                  </label>
                </div>
                {fieldErrors.max_order_qty ? (
                  <p className="text-[11px] font-medium text-[#B91C1C]">{fieldErrors.max_order_qty}</p>
                ) : null}
              </section>

              {/* Group 4: Media Gallery */}
              <section className="space-y-3 border-t border-[#E3EDE7] pt-5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h4 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-[#15803D]">
                    <ImagePlus className="h-4 w-4" aria-hidden="true" />
                    4. Thư viện ảnh ({formMedia.length})
                  </h4>
                  {canChain ? (
                    <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-xl bg-[#15803D] px-3 py-1.5 text-xs font-semibold text-white hover:bg-[#126B32]">
                      <Upload className="h-3.5 w-3.5" aria-hidden="true" />
                      Tải ảnh mới
                      <input
                        type="file"
                        accept="image/jpeg,image/png,image/webp"
                        className="hidden"
                        disabled={uploadProgress !== null}
                        onChange={(e) => {
                          const f = e.target.files?.[0];
                          if (f) uploadMediaWithProgress(editingOrigin.product_id, f);
                          e.target.value = "";
                        }}
                      />
                    </label>
                  ) : null}
                </div>

                {uploadProgress !== null ? (
                  <div className="space-y-1">
                    <div className="h-2 w-full overflow-hidden rounded-full bg-[#E3EDE7]">
                      <div
                        className="h-full bg-[#15803D] transition-all"
                        style={{ width: `${uploadProgress}%` }}
                      />
                    </div>
                    <p className="text-[11px] text-[#64748B]">Đang tải lên: {uploadProgress}%</p>
                  </div>
                ) : null}

                {formMedia.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-[#CBD5E1] bg-[#F7FAF8] p-6 text-center text-xs text-[#64748B]">
                    Chưa có ảnh sản phẩm. Hỗ trợ PNG, JPEG, WebP tối đa 8 MB.
                  </div>
                ) : (
                  <div className="grid gap-3 sm:grid-cols-2">
                    {formMedia.map((m, idx) => (
                      <div
                        key={m.media_id}
                        className={`flex flex-col gap-2 rounded-xl border p-3 ${
                          m.is_primary ? "border-[#15803D] bg-[#E9F7EE]/40" : "border-[#E3EDE7] bg-white"
                        }`}
                      >
                        <div className="flex items-start gap-3">
                          <img
                            src={m.thumbnail_url}
                            alt={m.alt_text || editingOrigin.product_name}
                            loading="lazy"
                            decoding="async"
                            className="product-media-stage h-20 w-20 shrink-0 rounded-lg border border-[#E3EDE7] bg-white object-contain p-1"
                          />
                          <div className="min-w-0 flex-1 space-y-1">
                            {m.is_primary ? (
                              <span className="inline-flex items-center gap-1 rounded-full bg-[#15803D] px-2 py-0.5 text-[10px] font-semibold text-white">
                                <Star className="h-2.5 w-2.5" aria-hidden="true" />
                                Ảnh đại diện
                              </span>
                            ) : null}
                            <p className="text-[10px] text-[#64748B]">
                              {m.width && m.height ? `${m.width}×${m.height}px` : "WebP"}
                              {m.sha256_hex ? ` · ${m.sha256_hex.slice(0, 8)}` : ""}
                            </p>
                            {m.source_type ? (
                              <p className="text-[10px] font-medium text-[#334155]">
                                {SOURCE_TYPE_LABELS[m.source_type] ?? m.source_type}
                              </p>
                            ) : null}
                            {m.match_level ? (
                              <p className="text-[10px] text-[#047857]">
                                {MATCH_LEVEL_LABELS[m.match_level] ?? m.match_level}
                              </p>
                            ) : null}
                          </div>
                        </div>

                        {canChain ? (
                          <>
                            <div className="flex gap-1.5">
                              <input
                                value={altDrafts[m.media_id] ?? ""}
                                onChange={(e) =>
                                  setAltDrafts((prev) => ({ ...prev, [m.media_id]: e.target.value }))
                                }
                                placeholder="Mô tả ảnh"
                                className="h-7 flex-1 rounded-lg border border-[#CBD5E1] px-2 text-[11px]"
                              />
                              <button
                                type="button"
                                onClick={() => void saveAltText(m.media_id)}
                                className="rounded-lg border border-[#CBD5E1] px-2 text-[10px] font-semibold text-[#334155] hover:bg-[#F1F5F9]"
                              >
                                Lưu
                              </button>
                            </div>
                            <div className="flex items-center justify-between gap-1 pt-1">
                              <div className="flex items-center gap-1">
                                <button
                                  type="button"
                                  disabled={idx === 0}
                                  onClick={() => void moveMedia(idx, -1)}
                                  className="rounded border border-[#CBD5E1] p-1 text-[#475569] disabled:opacity-40"
                                  title="Chuyển lên trước"
                                >
                                  <ArrowLeft className="h-3 w-3" aria-hidden="true" />
                                </button>
                                <button
                                  type="button"
                                  disabled={idx === formMedia.length - 1}
                                  onClick={() => void moveMedia(idx, 1)}
                                  className="rounded border border-[#CBD5E1] p-1 text-[#475569] disabled:opacity-40"
                                  title="Chuyển ra sau"
                                >
                                  <ArrowRight className="h-3 w-3" aria-hidden="true" />
                                </button>
                                {!m.is_primary ? (
                                  <button
                                    type="button"
                                    onClick={() => void setPrimaryImage(m.media_id)}
                                    className="rounded border border-[#B7E4C7] bg-[#E9F7EE] px-2 py-0.5 text-[10px] font-semibold text-[#15803D]"
                                  >
                                    Đặt chính
                                  </button>
                                ) : null}
                              </div>
                              <button
                                type="button"
                                onClick={() => void deleteImage(m.media_id)}
                                className="rounded p-1 text-[#64748B] hover:bg-[#FEF2F2] hover:text-[#B91C1C]"
                                title="Xóa ảnh"
                              >
                                <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                              </button>
                            </div>
                          </>
                        ) : null}
                      </div>
                    ))}
                  </div>
                )}
              </section>

              {/* Group 5: Shared Retail Core Price, Status & Safe Delete / Archive */}
              {canChain ? (
                <section className="space-y-3 border-t border-[#E3EDE7] pt-5">
                  <h4 className="text-xs font-bold uppercase tracking-wide text-[#15803D]">
                    5. Giá gốc, trạng thái kinh doanh &amp; đồng bộ
                  </h4>
                  <div className="grid gap-3 sm:grid-cols-2">
                    <label className="block font-semibold text-[#334155]">
                      Tên sản phẩm (dùng chung)
                      <input
                        value={coreName}
                        onChange={(e) => setCoreName(e.target.value)}
                        className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3"
                      />
                    </label>
                    <label className="block font-semibold text-[#334155]">
                      Mã vạch
                      <input
                        value={coreBarcode}
                        onChange={(e) => setCoreBarcode(e.target.value)}
                        placeholder="Tùy chọn"
                        className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 font-mono"
                      />
                    </label>
                    <label className="block font-semibold text-[#334155]">
                      Giá bán gốc (VND)
                      <input
                        type="number"
                        min={1}
                        value={corePrice}
                        onChange={(e) => setCorePrice(e.target.value)}
                        className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 tabular-nums"
                      />
                    </label>
                    <label className="block font-semibold text-[#334155]">
                      Giá vốn (VND, theo quyền)
                      <input
                        type="number"
                        min={0}
                        value={coreCostPrice}
                        onChange={(e) => setCoreCostPrice(e.target.value)}
                        placeholder="Không thay đổi"
                        className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 tabular-nums"
                      />
                    </label>
                    <label className="block font-semibold text-[#334155]">
                      Trạng thái kinh doanh
                      <select
                        value={coreStatus}
                        onChange={(e) => setCoreStatus(e.target.value as "ACTIVE" | "INACTIVE")}
                        className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] bg-white px-3"
                      >
                        <option value="ACTIVE">Đang kinh doanh</option>
                        <option value="INACTIVE">Ngừng bán / Lưu trữ</option>
                      </select>
                    </label>
                    <label className="block font-semibold text-[#334155]">
                      Lý do điều chỉnh giá/trạng thái
                      <input
                        value={coreReason}
                        onChange={(e) => setCoreReason(e.target.value)}
                        placeholder="VD: Điều chỉnh giá thị trường tuần mới"
                        className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3"
                      />
                    </label>
                  </div>
                  <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                    <button
                      type="button"
                      disabled={coreSaving}
                      onClick={async () => {
                        setCoreSaving(true);
                        setError(null);
                        setNotice(null);
                        try {
                          await adminFetch(
                            `/api/v1/commerce/admin/products/${encodeURIComponent(editingOrigin.product_id)}/core`,
                            {
                              method: "PATCH",
                              body: JSON.stringify({
                                product_name: coreName.trim() || undefined,
                                barcode: coreBarcode.trim() || null,
                                selling_price_vnd: Number(corePrice) > 0 ? Number(corePrice) : undefined,
                                cost_price_vnd: coreCostPrice.trim() ? Number(coreCostPrice) : undefined,
                                status: coreStatus,
                                reason: coreReason.trim() || "Cập nhật giá & trạng thái từ trang quản trị bán hàng",
                              }),
                            },
                          );
                          setNotice("Đã cập nhật giá gốc/trạng thái và đồng bộ ngay tới trang quản lý và trang bán hàng.");
                          await loadProducts();
                          onOverviewRefresh?.();
                        } catch (e) {
                          setError(e instanceof Error ? e.message : "Không thể cập nhật giá sản phẩm.");
                        } finally {
                          setCoreSaving(false);
                        }
                      }}
                      className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-[#0B5329] px-4 text-xs font-bold text-white hover:bg-[#126B32] disabled:opacity-50"
                    >
                      {coreSaving ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : null}
                      Lưu giá gốc &amp; trạng thái
                    </button>

                    <button
                      type="button"
                      disabled={coreSaving}
                      onClick={async () => {
                        if (
                          !window.confirm(
                            `Xóa hoặc ngừng bán "${editingOrigin.product_name}"?\nSản phẩm đã có đơn hàng hoặc giao dịch kho sẽ tự động chuyển sang Ngừng bán để bảo toàn lịch sử.`,
                          )
                        ) {
                          return;
                        }
                        setCoreSaving(true);
                        setError(null);
                        setNotice(null);
                        try {
                          const res = await adminFetch<{ message_vi: string }>(
                            `/api/v1/commerce/admin/products/${encodeURIComponent(editingOrigin.product_id)}?reason=${encodeURIComponent(coreReason.trim() || "Ngừng bán/xóa từ trang quản trị bán hàng")}`,
                            { method: "DELETE" },
                          );
                          setNotice(res.message_vi);
                          setDrawerOpen(false);
                          setEditingOrigin(null);
                          await loadProducts();
                          onOverviewRefresh?.();
                        } catch (e) {
                          setError(e instanceof Error ? e.message : "Không thể xóa/ngừng bán sản phẩm.");
                        } finally {
                          setCoreSaving(false);
                        }
                      }}
                      className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-red-200 bg-red-50 px-3.5 text-xs font-semibold text-red-700 hover:bg-red-100 disabled:opacity-50"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                      Xóa / Ngừng bán an toàn
                    </button>
                  </div>
                </section>
              ) : null}

              {/* Group 6: Price & Audit History */}
              <section className="space-y-2 border-t border-[#E3EDE7] pt-5">
                <h4 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wide text-[#15803D]">
                  <History className="h-4 w-4" aria-hidden="true" />
                  6. Lịch sử thay đổi giá ({priceHistory.length})
                </h4>
                {historyLoading ? (
                  <p className="text-[11px] text-[#64748B]">Đang tải lịch sử giá…</p>
                ) : priceHistory.length === 0 ? (
                  <p className="text-[11px] text-[#64748B]">Chưa có lịch sử thay đổi giá cho sản phẩm này.</p>
                ) : (
                  <div className="max-h-40 overflow-auto rounded-xl border border-[#E3EDE7]">
                    <table className="w-full text-left text-[11px]">
                      <thead className="bg-[#F7FAF8] text-[#475569]">
                        <tr>
                          <th className="px-3 py-1.5">Thời gian</th>
                          <th className="px-2 py-1.5">Giá cũ → Mới</th>
                          <th className="px-2 py-1.5">Người sửa &amp; Lý do</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-[#F1F5F9]">
                        {priceHistory.slice(0, 12).map((h) => (
                          <tr key={h.audit_id}>
                            <td className="px-3 py-1.5 text-[#64748B]">{formatDateTimeVi(h.created_at)}</td>
                            <td className="px-2 py-1.5 font-semibold tabular-nums">
                              {h.old_price_vnd != null ? formatVnd(h.old_price_vnd) : "—"} →{" "}
                              <span className="text-[#15803D]">
                                {h.new_price_vnd != null ? formatVnd(h.new_price_vnd) : "—"}
                              </span>
                            </td>
                            <td className="px-2 py-1.5 text-[#334155]">
                              <strong>{h.changed_by}</strong>: {h.reason}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </section>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#E3EDE7] bg-[#F7FAF8] px-6 py-3.5">
              <div className="flex items-center gap-2 text-xs">
                {storefrontOrigin && formPublished ? (
                  <a
                    href={`${storefrontOrigin}/products/${encodeURIComponent(formSlug)}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="inline-flex items-center gap-1 font-semibold text-[#15803D] hover:underline"
                  >
                    <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                    Xem trên cửa hàng
                  </a>
                ) : null}
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={closeDrawerSafely}
                  className="h-9 rounded-xl border border-[#CBD5E1] bg-white px-4 text-xs font-semibold text-[#334155]"
                >
                  Đóng
                </button>
                {canChain ? (
                  <button
                    type="button"
                    disabled={saving}
                    onClick={() => void saveProfile()}
                    className="inline-flex h-9 items-center gap-1.5 rounded-xl bg-[#15803D] px-5 text-xs font-semibold text-white hover:bg-[#126B32] disabled:opacity-60"
                  >
                    {saving ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : null}
                    Lưu thay đổi
                  </button>
                ) : null}
              </div>
            </div>
          </div>
        </div>
      ) : null}

      {/* Create Product modal */}
      {createOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#0E2419]/40 p-4" role="dialog" aria-modal="true">
          <form
            onSubmit={(e) => void handleCreateProduct(e)}
            className="w-full max-w-md space-y-3 rounded-2xl bg-white p-6 text-xs shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-[#0E2419]">Thêm sản phẩm mới</h3>
              <button type="button" onClick={() => setCreateOpen(false)} className="rounded p-1 text-[#64748B]">
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <label className="block font-semibold text-[#334155]">
                Mã sản phẩm *
                <input required value={newSku} onChange={(e) => setNewSku(e.target.value)} className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 font-mono" />
              </label>
              <label className="block font-semibold text-[#334155]">
                Giá bán (VND)
                <input type="number" min={0} value={newPrice} onChange={(e) => setNewPrice(e.target.value)} className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3 tabular-nums" />
              </label>
            </div>
            <label className="block font-semibold text-[#334155]">
              Tên sản phẩm *
              <input required value={newName} onChange={(e) => setNewName(e.target.value)} className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3" />
            </label>
            <div className="grid grid-cols-2 gap-2.5">
              <label className="block font-semibold text-[#334155]">
                Danh mục
                <input list="admin-cat-list" value={newCat} onChange={(e) => setNewCat(e.target.value)} placeholder="Chọn hoặc nhập mới" className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3" />
                <datalist id="admin-cat-list">
                  {(data?.categories ?? []).map((c) => (
                    <option key={c} value={c} />
                  ))}
                </datalist>
              </label>
              <label className="block font-semibold text-[#334155]">
                Đơn vị bán
                <input value={newUnit} onChange={(e) => setNewUnit(e.target.value)} className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3" />
              </label>
              <label className="block font-semibold text-[#334155]">
                Nhãn hiệu
                <input value={newBrand} onChange={(e) => setNewBrand(e.target.value)} className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3" />
              </label>
              <label className="block font-semibold text-[#334155]">
                Quy cách
                <input value={newPackSpec} onChange={(e) => setNewPackSpec(e.target.value)} placeholder="Vd: Chai 500 ml" className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3" />
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setCreateOpen(false)} className="h-9 rounded-xl border border-[#CBD5E1] px-4 font-semibold">
                Hủy
              </button>
              <button type="submit" disabled={createBusy} className="h-9 rounded-xl bg-[#15803D] px-5 font-semibold text-white disabled:opacity-60">
                {createBusy ? "Đang tạo…" : "Tạo sản phẩm"}
              </button>
            </div>
          </form>
        </div>
      ) : null}

      {/* Create Category modal */}
      {catOpen ? (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-[#0E2419]/40 p-4" role="dialog" aria-modal="true">
          <form
            onSubmit={(e) => void handleCreateCategory(e)}
            className="w-full max-w-sm space-y-3 rounded-2xl bg-white p-6 text-xs shadow-2xl"
          >
            <div className="flex items-center justify-between">
              <h3 className="text-base font-bold text-[#0E2419]">Thêm danh mục mới</h3>
              <button type="button" onClick={() => setCatOpen(false)} className="rounded p-1 text-[#64748B]">
                <X className="h-4 w-4" aria-hidden="true" />
              </button>
            </div>
            <label className="block font-semibold text-[#334155]">
              Tên danh mục *
              <input required value={newCatName} onChange={(e) => setNewCatName(e.target.value)} className="mt-1 h-9 w-full rounded-xl border border-[#CBD5E1] px-3" />
            </label>
            <label className="block font-semibold text-[#334155]">
              Mô tả ngắn
              <textarea rows={2} value={newCatDesc} onChange={(e) => setNewCatDesc(e.target.value)} className="mt-1 w-full rounded-xl border border-[#CBD5E1] px-3 py-2" />
            </label>
            <div className="flex justify-end gap-2 pt-2">
              <button type="button" onClick={() => setCatOpen(false)} className="h-9 rounded-xl border border-[#CBD5E1] px-4 font-semibold">
                Hủy
              </button>
              <button type="submit" disabled={catBusy} className="h-9 rounded-xl bg-[#15803D] px-5 font-semibold text-white disabled:opacity-60">
                {catBusy ? "Đang lưu…" : "Tạo danh mục"}
              </button>
            </div>
          </form>
        </div>
      ) : null}
    </div>
  );
}
