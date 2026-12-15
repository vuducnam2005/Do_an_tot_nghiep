"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, MapPin, ShieldCheck, Clock, Package } from "lucide-react";
import { formatVnd, sfFetch, storefrontMediaUrl } from "@/lib/api";
import { useStorefront } from "@/components/storefront-provider";

interface ProductCard {
  product_id: string;
  sku: string;
  slug: string;
  product_name: string;
  category: string | null;
  selling_price_vnd: number;
  short_description: string | null;
  primary_image_url: string | null;
  in_stock_any_branch: boolean;
  avg_rating: number | null;
  review_count: number;
}

interface CmsBlock {
  title: string;
  payload: { hero_title?: string; hero_subtitle?: string; cta_label?: string };
}

export default function HomePage() {
  const { stores } = useStorefront();
  const [cms, setCms] = useState<CmsBlock | null>(null);
  const [products, setProducts] = useState<ProductCard[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    void Promise.all([
      sfFetch<CmsBlock | null>("content/homepage").catch(() => null),
      sfFetch<{ items: ProductCard[] }>("catalog?page=1&page_size=8"),
    ])
      .then(([cmsDoc, cat]) => {
        setCms(cmsDoc);
        setProducts(cat.items);
      })
      .catch((e) => setError(e instanceof Error ? e.message : "Không thể tải danh mục sản phẩm."))
      .finally(() => setLoading(false));
  }, []);

  const heroTitle = cms?.payload?.hero_title ?? "Mua sắm thuận tiện, nhận hàng ngay tại cửa hàng gần bạn";
  const heroSubtitle =
    cms?.payload?.hero_subtitle ??
    "Kiểm tra tồn kho theo từng chi nhánh, giữ hàng tức thì khi đặt đơn và thanh toán chuyển khoản ngân hàng qua mã QR rõ ràng, minh bạch.";
  const ctaLabel = cms?.payload?.cta_label ?? "Xem toàn bộ sản phẩm";

  return (
    <div className="space-y-10">
      <section className="overflow-hidden rounded-3xl bg-[#1C1917] px-6 py-12 text-white sm:px-10 sm:py-16">
        <div className="max-w-2xl space-y-4">
          <p className="inline-flex items-center rounded-full bg-white/10 px-3 py-1 text-xs font-medium text-[#99F6E4]">
            Chuỗi cửa hàng bán lẻ thống nhất
          </p>
          <h1 className="text-3xl font-semibold tracking-tight sm:text-4xl">{heroTitle}</h1>
          <p className="text-sm leading-relaxed text-stone-300 sm:text-base">{heroSubtitle}</p>
          <div className="flex flex-wrap gap-3 pt-2">
            <Link
              href="/products"
              className="inline-flex items-center gap-2 rounded-xl bg-[#0F766E] px-5 py-2.5 text-sm font-medium text-white hover:bg-[#115E59]"
            >
              {ctaLabel}
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </Link>
            <Link
              href="/stores"
              className="inline-flex items-center gap-2 rounded-xl border border-white/25 px-5 py-2.5 text-sm font-medium text-white hover:bg-white/10"
            >
              <MapPin className="h-4 w-4" aria-hidden="true" />
              Xem hệ thống chi nhánh
            </Link>
          </div>
        </div>
      </section>

      <section className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
          <ShieldCheck className="h-5 w-5 text-[#0F766E]" aria-hidden="true" />
          <h2 className="mt-3 text-sm font-semibold">Thanh toán trả trước bảo mật</h2>
          <p className="mt-1 text-xs leading-relaxed text-[#57534E]">
            Hiển thị đúng mã QR và nội dung thanh toán theo từng đơn hàng; cửa hàng đối chiếu và xác nhận khoản thu minh bạch trước khi xuất hàng.
          </p>
        </div>
        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
          <Clock className="h-5 w-5 text-[#0F766E]" aria-hidden="true" />
          <h2 className="mt-3 text-sm font-semibold">Giữ hàng theo từng chi nhánh</h2>
          <p className="mt-1 text-xs leading-relaxed text-[#57534E]">
            Kiểm tra tồn khả dụng trước khi đặt, hỗ trợ nhận tại quầy bằng mã một lần hoặc điều chuyển chi nhánh.
          </p>
        </div>
        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
          <Package className="h-5 w-5 text-[#0F766E]" aria-hidden="true" />
          <h2 className="mt-3 text-sm font-semibold">Đổi trả &amp; hỗ trợ minh bạch</h2>
          <p className="mt-1 text-xs leading-relaxed text-[#57534E]">
            Theo dõi rõ trạng thái đơn, thanh toán và giao nhận; gửi yêu cầu hỗ trợ trực tuyến gắn theo từng đơn.
          </p>
        </div>
      </section>

      <section className="space-y-4">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-xl font-semibold tracking-tight">Sản phẩm đang mở bán</h2>
          <Link href="/products" className="text-sm font-medium text-[#0F766E] hover:underline">
            Xem tất cả
          </Link>
        </div>

        {loading ? (
          <div className="rounded-2xl border border-[#E7E5E4] bg-white p-12 text-center text-sm text-[#57534E]">
            Đang tải danh mục sản phẩm…
          </div>
        ) : error ? (
          <div className="rounded-2xl border border-red-200 bg-red-50 p-6 text-sm text-red-800">{error}</div>
        ) : products.length === 0 ? (
          <div className="rounded-2xl border border-[#E7E5E4] bg-white p-12 text-center text-sm text-[#57534E]">
            Hiện chưa có sản phẩm nào được mở bán trực tuyến. Vui lòng quay lại sau hoặc liên hệ cửa hàng.
          </div>
        ) : (
          <div className="grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
            {products.map((p) => {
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
                    <h3 className="mt-1 line-clamp-2 text-sm font-semibold text-[#1C1917] group-hover:text-[#0F766E]">
                      {p.product_name}
                    </h3>
                    <div className="mt-auto flex items-center justify-between pt-3">
                      <span className="text-base font-semibold tabular-nums text-[#0F766E]">
                        {formatVnd(p.selling_price_vnd)}
                      </span>
                      <span className="text-[11px] text-[#57534E]">
                        {p.in_stock_any_branch ? "Sẵn hàng" : "Đặt trước"}
                      </span>
                    </div>
                  </div>
                </Link>
              );
            })}
          </div>
        )}
      </section>

      {stores.length > 0 ? (
        <section className="space-y-4">
          <h2 className="text-xl font-semibold tracking-tight">Chi nhánh phục vụ</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {stores.slice(0, 6).map((s) => (
              <div key={s.location_id} className="rounded-2xl border border-[#E7E5E4] bg-white p-4">
                <p className="font-semibold text-[#1C1917]">{s.location_name}</p>
                <p className="mt-1 text-xs text-[#57534E]">{s.address_line ?? `${s.district_name ?? ""} ${s.city_name ?? ""}`}</p>
                <p className="mt-2 text-xs text-[#78716C]">
                  Giờ mở cửa: {s.open_time_hhmm}–{s.close_time_hhmm} · Chốt đơn: {s.order_cutoff_hhmm}
                </p>
              </div>
            ))}
          </div>
        </section>
      ) : null}
    </div>
  );
}
