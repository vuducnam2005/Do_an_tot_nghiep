"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { ArrowRight, Trash2 } from "lucide-react";
import { formatVnd, sfFetch, storefrontMediaUrl } from "@/lib/api";
import { useStorefront } from "@/components/storefront-provider";

interface CartLine {
  item_id: number;
  product_sku: string;
  slug: string;
  product_name: string;
  variant_id: string | null;
  variant_name: string | null;
  quantity: number;
  unit_price_vnd: number;
  line_subtotal_vnd: number;
  image_url: string | null;
}

interface CartView {
  items: CartLine[];
  subtotal_vnd: number;
  total_items_count: number;
}

export default function CartPage() {
  const { customer, authReady, refreshAuthAndCart } = useStorefront();
  const [cart, setCart] = useState<CartView | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!authReady) return;
    if (!customer) return;
    let active = true;
    sfFetch<CartView>("cart")
      .then((res) => {
        if (active) setCart(res);
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : "Không thể tải giỏ hàng.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [customer, authReady]);

  async function updateQty(line: CartLine, qty: number) {
    if (qty < 1) return;
    try {
      const updated = await sfFetch<CartView>("cart/items", {
        method: "PUT",
        body: JSON.stringify({ product_sku: line.product_sku, variant_id: line.variant_id, quantity: qty }),
      });
      setCart(updated);
      await refreshAuthAndCart();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể cập nhật số lượng.");
    }
  }

  async function removeItem(itemId: number) {
    try {
      const updated = await sfFetch<CartView>(`cart/items/${itemId}`, { method: "DELETE" });
      setCart(updated);
      await refreshAuthAndCart();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể xóa sản phẩm.");
    }
  }

  if (!authReady) {
    return <div className="py-12 text-center text-sm text-[#57534E]">Đang tải…</div>;
  }

  if (!customer) {
    return (
      <div className="mx-auto max-w-md rounded-2xl border border-[#E7E5E4] bg-white p-8 text-center">
        <p className="text-sm text-[#57534E]">Vui lòng đăng nhập để xem và lưu giỏ hàng của bạn.</p>
        <Link href="/login?next=/cart" className="mt-4 inline-flex rounded-xl bg-[#0F766E] px-5 py-2 text-sm font-medium text-white">
          Đăng nhập
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">Giỏ hàng của bạn</h1>
      {error ? <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div> : null}

      {loading ? (
        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-12 text-center text-sm text-[#57534E]">Đang tải giỏ hàng…</div>
      ) : !cart || cart.items.length === 0 ? (
        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-12 text-center">
          <p className="text-sm text-[#57534E]">Giỏ hàng hiện đang trống.</p>
          <Link href="/products" className="mt-4 inline-flex rounded-xl bg-[#0F766E] px-5 py-2 text-sm font-medium text-white">
            Tiếp tục mua sắm
          </Link>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-3">
          <div className="space-y-3 lg:col-span-2">
            {cart.items.map((line) => {
              const imgUrl = storefrontMediaUrl(line.image_url);
              return (
                <div key={line.item_id} className="flex items-center gap-4 rounded-2xl border border-[#E7E5E4] bg-white p-4">
                  <div className="h-20 w-20 shrink-0 overflow-hidden rounded-xl bg-[#F5F5F4]">
                    {imgUrl ? <img src={imgUrl} alt={line.product_name} className="h-full w-full object-cover" /> : null}
                  </div>
                  <div className="min-w-0 flex-1">
                    <Link href={`/products/${encodeURIComponent(line.slug)}`} className="font-semibold hover:text-[#0F766E]">
                      {line.product_name}
                    </Link>
                    <p className="text-xs text-[#78716C]">{line.variant_name ?? line.product_sku} · {formatVnd(line.unit_price_vnd)}</p>
                    <div className="mt-2 flex items-center gap-2">
                      <input
                        type="number"
                        min={1}
                        max={200}
                        value={line.quantity}
                        onChange={(e) => void updateQty(line, Number(e.target.value) || 1)}
                        className="w-16 rounded-lg border border-[#D6D3D1] px-2 py-1 text-center text-xs tabular-nums"
                      />
                      <button
                        type="button"
                        aria-label="Xóa sản phẩm"
                        onClick={() => void removeItem(line.item_id)}
                        className="rounded-lg p-1.5 text-stone-500 hover:bg-red-50 hover:text-red-700"
                      >
                        <Trash2 className="h-4 w-4" />
                      </button>
                    </div>
                  </div>
                  <p className="text-sm font-semibold tabular-nums text-[#1C1917]">{formatVnd(line.line_subtotal_vnd)}</p>
                </div>
              );
            })}
          </div>

          <aside className="h-fit rounded-2xl border border-[#E7E5E4] bg-white p-5">
            <h2 className="text-base font-semibold">Tóm tắt tạm tính</h2>
            <dl className="mt-4 space-y-2 text-sm">
              <div className="flex justify-between">
                <dt className="text-[#57534E]">Số lượng mặt hàng</dt>
                <dd className="tabular-nums font-medium">{cart.total_items_count}</dd>
              </div>
              <div className="flex justify-between border-t border-[#E7E5E4] pt-2 text-base font-semibold">
                <dt>Tạm tính hàng hóa</dt>
                <dd className="tabular-nums text-[#0F766E]">{formatVnd(cart.subtotal_vnd)}</dd>
              </div>
            </dl>
            <p className="mt-2 text-xs text-[#78716C]">
              Phí giao hàng, mã ưu đãi và thuế sẽ được máy chủ tính chính xác ở bước đặt hàng.
            </p>
            <Link
              href="/checkout"
              className="mt-4 inline-flex w-full items-center justify-center gap-2 rounded-xl bg-[#0F766E] py-2.5 text-sm font-medium text-white hover:bg-[#115E59]"
            >
              Tiến hành đặt hàng
              <ArrowRight className="h-4 w-4" />
            </Link>
          </aside>
        </div>
      )}
    </div>
  );
}
