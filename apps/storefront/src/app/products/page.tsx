"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Search } from "lucide-react";
import { formatVnd, sfFetch, storefrontMediaUrl } from "@/lib/api";
import { useStorefront } from "@/components/storefront-provider";

interface CatalogItem {
  product_id: string;
  sku: string;
  slug: string;
  product_name: string;
  category: string | null;
  selling_price_vnd: number;
  primary_image_url: string | null;
  in_stock_any_branch: boolean;
  total_sellable_qty: number;
  avg_rating: number | null;
  review_count: number;
}

export default function ProductsPage() {
  const { selectedLocationId } = useStorefront();
  const [items, setItems] = useState<CatalogItem[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  const [q, setQ] = useState("");
  const [category, setCategory] = useState("");
  const [sortBy, setSortBy] = useState("newest");
  const [inStockOnly, setInStockOnly] = useState(false);
  const [page, setPage] = useState(1);
  const [totalPages, setTotalPages] = useState(1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadCatalog = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const qs = new URLSearchParams({
        page: String(page),
        page_size: "12",
        sort_by: sortBy,
      });
      if (q.trim()) qs.set("q", q.trim());
      if (category) qs.set("category", category);
      if (inStockOnly) qs.set("in_stock_only", "true");
      if (selectedLocationId) qs.set("location_id", selectedLocationId);
      const res = await sfFetch<{
        items: CatalogItem[];
        categories: string[];
        total_pages: number;
      }>(`catalog?${qs.toString()}`);
      setItems(res.items);
      setCategories(res.categories);
      setTotalPages(Math.max(1, res.total_pages));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải danh sách sản phẩm.");
    } finally {
      setLoading(false);
    }
  }, [page, q, category, sortBy, inStockOnly, selectedLocationId]);

  useEffect(() => {
    const t = setTimeout(() => {
      void loadCatalog();
    }, 250);
    return () => clearTimeout(t);
  }, [loadCatalog]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Danh mục sản phẩm</h1>
        <p className="mt-1 text-sm text-[#57534E]">
          Giá và khả năng sẵn hàng cập nhật theo tồn kho có thể bán tại hệ thống cửa hàng.
        </p>
      </div>

      <div className="flex flex-wrap items-center gap-3 rounded-2xl border border-[#E7E5E4] bg-white p-4">
        <div className="relative min-w-[220px] flex-1">
          <Search className="absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-[#A8A29E]" aria-hidden="true" />
          <input
            value={q}
            onChange={(e) => {
              setPage(1);
              setQ(e.target.value);
            }}
            placeholder="Tìm theo tên sản phẩm hoặc mã SKU…"
            className="w-full rounded-xl border border-[#D6D3D1] py-2 pr-3 pl-9 text-sm"
          />
        </div>
        <select
          value={category}
          onChange={(e) => {
            setPage(1);
            setCategory(e.target.value);
          }}
          className="rounded-xl border border-[#D6D3D1] px-3 py-2 text-sm"
        >
          <option value="">Tất cả danh mục</option>
          {categories.map((c) => (
            <option key={c} value={c}>{c}</option>
          ))}
        </select>
        <select
          value={sortBy}
          onChange={(e) => {
            setPage(1);
            setSortBy(e.target.value);
          }}
          className="rounded-xl border border-[#D6D3D1] px-3 py-2 text-sm"
        >
          <option value="newest">Mới nhất</option>
          <option value="price_asc">Giá tăng dần</option>
          <option value="price_desc">Giá giảm dần</option>
          <option value="best_selling">Bán chạy</option>
          <option value="top_rated">Đánh giá cao</option>
        </select>
        <label className="flex items-center gap-2 text-xs font-medium text-[#44403C]">
          <input
            type="checkbox"
            checked={inStockOnly}
            onChange={(e) => {
              setPage(1);
              setInStockOnly(e.target.checked);
            }}
          />
          Chỉ xem sản phẩm sẵn hàng
        </label>
      </div>

      {loading ? (
        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-12 text-center text-sm text-[#57534E]">
          Đang tải sản phẩm…
        </div>
      ) : error ? (
        <div className="rounded-2xl border border-red-200 bg-red-50 p-6 text-sm text-red-800">{error}</div>
      ) : items.length === 0 ? (
        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-12 text-center text-sm text-[#57534E]">
          Không tìm thấy sản phẩm phù hợp với bộ lọc hiện tại.
        </div>
      ) : (
        <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
          {items.map((p) => {
            const imgUrl = storefrontMediaUrl(p.primary_image_url);
            return (
              <Link
                key={p.product_id}
                href={`/products/${encodeURIComponent(p.slug)}`}
                className="group flex flex-col overflow-hidden rounded-2xl border border-[#E7E5E4] bg-white transition hover:border-[#0F766E]/50 hover:shadow-sm"
              >
                <div className="aspect-square bg-[#F5F5F4]">
                  {imgUrl ? (
                    <img src={imgUrl} alt={p.product_name} loading="lazy" className="h-full w-full object-cover" />
                  ) : (
                    <div className="flex h-full items-center justify-center text-xs text-[#A8A29E]">Chưa có ảnh</div>
                  )}
                </div>
                <div className="flex flex-1 flex-col p-4">
                  <p className="text-[11px] font-medium text-[#78716C]">{p.category ?? "Sản phẩm"}</p>
                  <h2 className="mt-1 line-clamp-2 text-sm font-semibold group-hover:text-[#0F766E]">{p.product_name}</h2>
                  <div className="mt-auto flex items-center justify-between pt-3">
                    <span className="text-base font-semibold tabular-nums text-[#0F766E]">{formatVnd(p.selling_price_vnd)}</span>
                    <span className="text-[11px] text-[#57534E]">
                      {p.total_sellable_qty > 0 ? `Còn ${p.total_sellable_qty}` : "Đặt trước"}
                    </span>
                  </div>
                </div>
              </Link>
            );
          })}
        </div>
      )}

      {totalPages > 1 ? (
        <div className="flex items-center justify-center gap-2 pt-2">
          <button
            type="button"
            disabled={page <= 1}
            onClick={() => setPage((p) => Math.max(1, p - 1))}
            className="rounded-lg border border-[#D6D3D1] bg-white px-3 py-1.5 text-sm disabled:opacity-40"
          >
            Trang trước
          </button>
          <span className="px-3 text-sm text-[#57534E]">Trang {page} / {totalPages}</span>
          <button
            type="button"
            disabled={page >= totalPages}
            onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
            className="rounded-lg border border-[#D6D3D1] bg-white px-3 py-1.5 text-sm disabled:opacity-40"
          >
            Trang sau
          </button>
        </div>
      ) : null}
    </div>
  );
}
