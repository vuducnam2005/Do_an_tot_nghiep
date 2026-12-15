"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { MapPin, ShoppingBag, Star, CheckCircle2 } from "lucide-react";
import { StorefrontApiError, formatDateTimeVi, formatVnd, sfFetch, storefrontMediaUrl } from "@/lib/api";
import { useStorefront } from "@/components/storefront-provider";

interface ProductDetail {
  product_id: string;
  sku: string;
  slug: string;
  product_name: string;
  category: string | null;
  unit: string | null;
  selling_price_vnd: number;
  short_description: string | null;
  description_text: string | null;
  policy_note: string | null;
  specifications: Record<string, string>;
  media: { media_id: string; url: string; thumbnail_url: string; alt_text: string }[];
  variants: { variant_id: string; variant_name: string; selling_price_vnd: number }[];
  branch_availability: {
    location_id: string;
    location_name: string;
    sellable_quantity: number;
    in_stock: boolean;
    can_transfer_from_other_branch: boolean;
    transfer_source_branch_name: string | null;
    allow_preorder: boolean;
    prep_time_minutes: number;
  }[];
  reviews: {
    review_id: string;
    author_display_name: string;
    rating: number;
    comment_text: string;
    store_reply_text: string | null;
    created_at: string;
  }[];
}

export default function ProductDetailPage() {
  const { slug } = useParams<{ slug: string }>();
  const router = useRouter();
  const { customer, refreshAuthAndCart } = useStorefront();
  const [data, setData] = useState<ProductDetail | null>(null);
  const [selectedVariantId, setSelectedVariantId] = useState<string>("");
  const [qty, setQty] = useState(1);
  const [activeImg, setActiveImg] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);

  useEffect(() => {
    if (!slug) return;
    let active = true;
    sfFetch<ProductDetail>(`catalog/${encodeURIComponent(slug)}`)
      .then((res) => {
        if (!active) return;
        setData(res);
        setError(null);
        if (res.media.length > 0) setActiveImg(storefrontMediaUrl(res.media[0].url));
        const sessKey =
          typeof window !== "undefined"
            ? (sessionStorage.getItem("sf_sess") ??
              (() => {
                const k = `sf_${Date.now()}_${Math.random().toString(36).slice(2, 10)}`;
                sessionStorage.setItem("sf_sess", k);
                return k;
              })())
            : "";
        if (sessKey) {
          void sfFetch("funnel-events", {
            method: "POST",
            body: JSON.stringify({ event_type: "PRODUCT_VIEW", session_key: sessKey, product_sku: res.sku }),
          }).catch(() => {});
        }
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : "Không thể tải thông tin sản phẩm.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [slug]);

  async function addToCart() {
    if (!data) return;
    if (!customer) {
      router.push(`/login?next=${encodeURIComponent(`/products/${data.slug}`)}`);
      return;
    }
    setAdding(true);
    setError(null);
    setNotice(null);
    try {
      await sfFetch("cart/items", {
        method: "PUT",
        body: JSON.stringify({
          product_sku: data.sku,
          variant_id: selectedVariantId || null,
          quantity: qty,
        }),
      });
      await refreshAuthAndCart();
      setNotice("Đã thêm sản phẩm vào giỏ hàng.");
    } catch (e) {
      if (e instanceof StorefrontApiError && e.status === 401) {
        router.push(`/login?next=${encodeURIComponent(`/products/${data.slug}`)}`);
        return;
      }
      setError(e instanceof Error ? e.message : "Không thể thêm vào giỏ hàng.");
    } finally {
      setAdding(false);
    }
  }

  if (loading) {
    return <div className="rounded-2xl border border-[#E7E5E4] bg-white p-12 text-center text-sm text-[#57534E]">Đang tải chi tiết sản phẩm…</div>;
  }
  if (error && !data) {
    return <div className="rounded-2xl border border-red-200 bg-red-50 p-6 text-sm text-red-800">{error}</div>;
  }
  if (!data) return null;

  const activeVariant = data.variants.find((v) => v.variant_id === selectedVariantId);
  const displayPrice = activeVariant ? activeVariant.selling_price_vnd : data.selling_price_vnd;

  return (
    <div className="space-y-8">
      <div className="grid gap-8 lg:grid-cols-2">
        <div className="space-y-3">
          <div className="aspect-square overflow-hidden rounded-3xl border border-[#E7E5E4] bg-white">
            {activeImg ? (
              <img src={activeImg} alt={data.product_name} className="h-full w-full object-cover" />
            ) : (
              <div className="flex h-full items-center justify-center text-sm text-[#A8A29E]">Chưa có hình ảnh sản phẩm</div>
            )}
          </div>
          {data.media.length > 1 ? (
            <div className="flex gap-2 overflow-x-auto">
              {data.media.map((m) => {
                const main = storefrontMediaUrl(m.url);
                const thumb = storefrontMediaUrl(m.thumbnail_url);
                return (
                  <button
                    key={m.media_id}
                    type="button"
                    onClick={() => setActiveImg(main)}
                    className={`h-16 w-16 shrink-0 overflow-hidden rounded-xl border ${activeImg === main ? "border-[#0F766E]" : "border-[#E7E5E4]"}`}
                  >
                    {thumb ? <img src={thumb} alt={m.alt_text} className="h-full w-full object-cover" /> : null}
                  </button>
                );
              })}
            </div>
          ) : null}
        </div>

        <div className="space-y-5">
          <div>
            <p className="text-xs font-medium text-[#78716C]">{data.category ?? "Sản phẩm"} · Mã {data.sku}</p>
            <h1 className="mt-1 text-2xl font-semibold tracking-tight sm:text-3xl">{data.product_name}</h1>
            <p className="mt-3 text-3xl font-semibold tabular-nums text-[#0F766E]">{formatVnd(displayPrice)}</p>
            {data.short_description ? <p className="mt-3 text-sm text-[#44403C]">{data.short_description}</p> : null}
          </div>

          {data.variants.length > 0 ? (
            <div className="space-y-2">
              <p className="text-xs font-semibold text-[#44403C]">Chọn quy cách</p>
              <div className="flex flex-wrap gap-2">
                <button
                  type="button"
                  onClick={() => setSelectedVariantId("")}
                  className={`rounded-xl border px-3 py-1.5 text-xs font-medium ${!selectedVariantId ? "border-[#0F766E] bg-[#F0FDFA] text-[#115E59]" : "border-[#D6D3D1]"}`}
                >
                  Tiêu chuẩn ({data.unit ?? "đơn vị"})
                </button>
                {data.variants.map((v) => (
                  <button
                    key={v.variant_id}
                    type="button"
                    onClick={() => setSelectedVariantId(v.variant_id)}
                    className={`rounded-xl border px-3 py-1.5 text-xs font-medium ${selectedVariantId === v.variant_id ? "border-[#0F766E] bg-[#F0FDFA] text-[#115E59]" : "border-[#D6D3D1]"}`}
                  >
                    {v.variant_name} — {formatVnd(v.selling_price_vnd)}
                  </button>
                ))}
              </div>
            </div>
          ) : null}

          <div className="flex flex-wrap items-center gap-3">
            <label className="flex items-center gap-2 text-sm">
              Số lượng
              <input
                type="number"
                min={1}
                max={100}
                value={qty}
                onChange={(e) => setQty(Math.max(1, Number(e.target.value) || 1))}
                className="w-20 rounded-xl border border-[#D6D3D1] px-3 py-2 text-center tabular-nums"
              />
            </label>
            <button
              type="button"
              disabled={adding}
              onClick={() => void addToCart()}
              className="inline-flex flex-1 items-center justify-center gap-2 rounded-xl bg-[#0F766E] px-6 py-2.5 text-sm font-medium text-white hover:bg-[#115E59] disabled:opacity-50"
            >
              <ShoppingBag className="h-4 w-4" />
              {adding ? "Đang thêm…" : "Thêm vào giỏ hàng"}
            </button>
          </div>

          {error ? <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">{error}</p> : null}
          {notice ? <p className="flex items-center gap-1.5 rounded-xl border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs text-emerald-800"><CheckCircle2 className="h-4 w-4" />{notice}</p> : null}

          <div className="rounded-2xl border border-[#E7E5E4] bg-white p-4">
            <h2 className="flex items-center gap-1.5 text-sm font-semibold">
              <MapPin className="h-4 w-4 text-[#0F766E]" />
              Khả năng phục vụ theo chi nhánh
            </h2>
            {data.branch_availability.length === 0 ? (
              <p className="mt-2 text-xs text-[#57534E]">Hiện chưa có chi nhánh niêm yết trực tuyến.</p>
            ) : (
              <ul className="mt-3 space-y-2 text-xs">
                {data.branch_availability.map((b) => (
                  <li key={b.location_id} className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-[#FAFAF9] px-3 py-2">
                    <span className="font-medium text-[#1C1917]">{b.location_name}</span>
                    <span className={b.in_stock ? "font-medium text-emerald-700" : "text-[#57534E]"}>
                      {b.in_stock
                        ? `Còn ${b.sellable_quantity} (chuẩn bị ~${b.prep_time_minutes} phút)`
                        : b.can_transfer_from_other_branch
                          ? `Điều chuyển từ ${b.transfer_source_branch_name ?? "chi nhánh khác"}`
                          : b.allow_preorder
                            ? "Có thể đặt trước theo lịch hẹn"
                            : "Tạm hết hàng"}
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      </div>

      {data.description_text || data.policy_note ? (
        <section className="grid gap-6 rounded-2xl border border-[#E7E5E4] bg-white p-6 md:grid-cols-2">
          <div>
            <h2 className="text-base font-semibold">Thông tin chi tiết</h2>
            <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-[#44403C]">
              {data.description_text ?? "Thông tin chi tiết đang được cập nhật."}
            </p>
          </div>
          <div>
            <h2 className="text-base font-semibold">Chính sách đổi trả &amp; nhận hàng</h2>
            <p className="mt-2 whitespace-pre-wrap text-sm leading-relaxed text-[#44403C]">
              {data.policy_note ?? "Hỗ trợ kiểm tra hàng khi nhận tại cửa hàng và gửi yêu cầu đổi trả minh bạch trên mục Đơn của tôi."}
            </p>
          </div>
        </section>
      ) : null}

      <section className="rounded-2xl border border-[#E7E5E4] bg-white p-6">
        <h2 className="flex items-center gap-2 text-base font-semibold">
          <Star className="h-4 w-4 text-amber-500" />
          Đánh giá từ khách hàng đã mua ({data.reviews.length})
        </h2>
        {data.reviews.length === 0 ? (
          <p className="mt-3 text-sm text-[#57534E]">Chưa có đánh giá nào cho sản phẩm này.</p>
        ) : (
          <div className="mt-4 space-y-3">
            {data.reviews.map((r) => (
              <div key={r.review_id} className="rounded-xl border border-[#E7E5E4] p-4 text-sm">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-semibold">{r.author_display_name} · {r.rating}/5 sao</span>
                  <span className="text-[#78716C]">{formatDateTimeVi(r.created_at)}</span>
                </div>
                <p className="mt-1.5 text-[#44403C]">{r.comment_text}</p>
                {r.store_reply_text ? (
                  <p className="mt-2 rounded-lg bg-[#F0FDFA] px-3 py-2 text-xs text-[#115E59]">
                    <strong>Phản hồi từ cửa hàng:</strong> {r.store_reply_text}
                  </p>
                ) : null}
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
