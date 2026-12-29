"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { AlertCircle, ChevronRight, Heart, RefreshCw, ShoppingBag, Trash2 } from "lucide-react";
import { sfFetch, type ProductCardItem } from "@/lib/api";
import { ProductCard } from "@/components/product-card";
import { RevealGrid } from "@/components/reveal-grid";
import { useStorefront } from "@/components/storefront-provider";

interface CatalogResponse {
  items: ProductCardItem[];
  total: number;
}

export default function WishlistPage() {
  const {
    wishlistSkus,
    selectedLocationId,
    clearWishlist,
    catalogLiveTick,
    voucherRefreshTick,
  } = useStorefront();
  const [items, setItems] = useState<ProductCardItem[]>([]);
  const [loadedKey, setLoadedKey] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [retryTick, setRetryTick] = useState(0);

  const skusKey = wishlistSkus.join(",");
  const reqKey = `${skusKey}:${selectedLocationId || "__default__"}:${retryTick}`;
  const loading = wishlistSkus.length > 0 && loadedKey !== reqKey;

  useEffect(() => {
    if (wishlistSkus.length === 0) {
      return;
    }
    let active = true;
    const params = new URLSearchParams();
    params.set("skus", wishlistSkus.slice(0, 40).join(","));
    params.set("page_size", "40");
    if (selectedLocationId) params.set("location_id", selectedLocationId);

    sfFetch<CatalogResponse>(`catalog?${params.toString()}`)
      .then((res) => {
        if (!active) return;
        const bySku = new Map(res.items.map((it) => [it.sku, it]));
        const ordered = wishlistSkus.map((sku) => bySku.get(sku)).filter((v): v is ProductCardItem => Boolean(v));
        setError(null);
        setItems(ordered);
      })
      .catch((e) => {
        if (!active) return;
        if (loadedKey !== reqKey) {
          setError(e instanceof Error ? e.message : "Không thể tải danh sách sản phẩm yêu thích.");
        }
      })
      .finally(() => {
        if (active) setLoadedKey(reqKey);
      });

    return () => {
      active = false;
    };
  }, [wishlistSkus, selectedLocationId, reqKey, loadedKey, catalogLiveTick, voucherRefreshTick]);

  const visibleItems = wishlistSkus.length === 0 ? [] : items;

  return (
    <div className="space-y-5">
      <nav aria-label="Đường dẫn" className="flex items-center gap-1.5 text-xs text-[#5D7367]">
        <Link href="/" className="font-medium hover:text-[#15803D]">
          Trang chủ
        </Link>
        <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
        <span className="font-semibold text-[#0E2419]">Sản phẩm yêu thích</span>
      </nav>

      <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#E3EDE7] bg-white p-4 sm:p-5">
        <div className="flex items-center gap-3">
          <span className="flex h-11 w-11 items-center justify-center rounded-2xl bg-[#FFF1F2] text-[#E11D48]">
            <Heart className="h-5 w-5 fill-[#E11D48]" aria-hidden="true" />
          </span>
          <div>
            <h1 className="text-xl font-extrabold tracking-tight text-[#0E2419]">
              Sản phẩm yêu thích
            </h1>
            <p className="text-xs text-[#5D7367] tabular-nums">
              {wishlistSkus.length > 0
                ? `${wishlistSkus.length} sản phẩm đã lưu trên trình duyệt này`
                : "Lưu lại các sản phẩm thường mua để xem nhanh bất cứ lúc nào"}
            </p>
          </div>
        </div>

        {wishlistSkus.length > 0 ? (
          <button
            type="button"
            onClick={clearWishlist}
            className="inline-flex min-h-[40px] items-center gap-1.5 rounded-xl border border-[#DCECE2] bg-white px-3.5 text-xs font-semibold text-[#5D7367] transition hover:border-[#FECACA] hover:bg-[#FEF2F2] hover:text-[#DC2626]"
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
            Xóa tất cả
          </button>
        ) : null}
      </div>

      {error ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] p-5 text-sm text-[#B91C1C]">
          <div className="flex items-start gap-2.5">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
            <div>
              <p className="font-semibold">Không thể tải sản phẩm đã lưu</p>
              <p className="mt-0.5 text-xs">{error}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => setRetryTick((t) => t + 1)}
            className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[#FCA5A5] bg-white px-3 text-xs font-semibold text-[#B91C1C] hover:bg-red-50"
          >
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Thử lại
          </button>
        </div>
      ) : loading ? (
        <div className="grid grid-cols-2 gap-3 md:grid-cols-4 xl:grid-cols-5 lg:gap-4">
          {wishlistSkus.slice(0, 10).map((sku) => (
            <div key={sku} className="rounded-2xl border border-[#E3EDE7] bg-white p-3">
              <div className="aspect-square animate-pulse rounded-xl bg-[#EEF5F0]" />
              <div className="mt-3 h-3 w-1/2 animate-pulse rounded bg-[#DCECE2]" />
              <div className="mt-2 h-4 w-4/5 animate-pulse rounded bg-[#DCECE2]" />
              <div className="mt-4 h-9 w-full animate-pulse rounded-xl bg-[#EEF5F0]" />
            </div>
          ))}
        </div>
      ) : visibleItems.length === 0 ? (
        <div className="rounded-3xl border border-[#E3EDE7] bg-white px-6 py-14 text-center">
          <span className="mx-auto flex h-14 w-14 items-center justify-center rounded-full bg-[#E9F7EE] text-[#15803D]">
            <Heart className="h-7 w-7" aria-hidden="true" />
          </span>
          <h2 className="mt-4 text-base font-bold text-[#0E2419]">
            Chưa có sản phẩm yêu thích nào
          </h2>
          <p className="mx-auto mt-1 max-w-md text-xs leading-relaxed text-[#5D7367]">
            Nhấn biểu tượng trái tim trên mỗi thẻ sản phẩm để lưu vào danh sách theo dõi riêng của bạn.
          </p>
          <Link
            href="/products"
            className="mt-5 inline-flex min-h-[44px] items-center gap-2 rounded-full bg-[#15803D] px-6 text-xs font-bold text-white transition hover:bg-[#126B32]"
          >
            <ShoppingBag className="h-4 w-4" aria-hidden="true" />
            Khám phá sản phẩm ngay
          </Link>
        </div>
      ) : (
        <RevealGrid className="grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6 sm:gap-3">
          {visibleItems.map((product) => (
            <ProductCard key={product.product_id} product={product} />
          ))}
        </RevealGrid>
      )}
    </div>
  );
}
