"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Package } from "lucide-react";
import {
  FULFILLMENT_STATUS_VI,
  ORDER_STATUS_VI,
  PAYMENT_STATUS_VI,
  formatDateTimeVi,
  formatVnd,
  sfFetch,
} from "@/lib/api";
import { useStorefront } from "@/components/storefront-provider";

interface OrderSummary {
  order_id: string;
  order_code: string;
  location_name: string;
  order_status: string;
  payment_status: string;
  fulfillment_status: string;
  total_payable_vnd: number;
  created_at: string;
}

export default function OrdersPage() {
  const { customer, authReady } = useStorefront();
  const [orders, setOrders] = useState<OrderSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!authReady || !customer) return;
    let active = true;
    sfFetch<OrderSummary[]>("orders")
      .then((rows) => {
        if (active) setOrders(rows);
      })
      .catch((e) => {
        if (active) setError(e instanceof Error ? e.message : "Không thể tải danh sách đơn hàng.");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [customer, authReady]);

  if (!authReady) return <div className="py-12 text-center text-sm text-[#57534E]">Đang tải…</div>;
  if (!customer) {
    return (
      <div className="mx-auto max-w-md rounded-2xl border border-[#E7E5E4] bg-white p-8 text-center">
        <p className="text-sm text-[#57534E]">Vui lòng đăng nhập để theo dõi đơn hàng của bạn.</p>
        <Link href="/login?next=/orders" className="mt-4 inline-flex rounded-xl bg-[#0F766E] px-5 py-2 text-sm font-medium text-white">
          Đăng nhập
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold tracking-tight">Đơn hàng của tôi</h1>
      {error ? <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div> : null}

      {loading ? (
        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-12 text-center text-sm text-[#57534E]">Đang tải đơn hàng…</div>
      ) : orders.length === 0 ? (
        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-12 text-center">
          <Package className="mx-auto h-10 w-10 text-[#A8A29E]" />
          <p className="mt-3 text-sm text-[#57534E]">Bạn chưa có đơn hàng nào.</p>
          <Link href="/products" className="mt-4 inline-flex rounded-xl bg-[#0F766E] px-5 py-2 text-sm font-medium text-white">
            Khám phá sản phẩm
          </Link>
        </div>
      ) : (
        <div className="space-y-3">
          {orders.map((o) => (
            <Link
              key={o.order_id}
              href={`/orders/${encodeURIComponent(o.order_id)}`}
              className="block rounded-2xl border border-[#E7E5E4] bg-white p-5 transition hover:border-[#0F766E]/50"
            >
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <p className="text-base font-semibold">{o.order_code}</p>
                  <p className="text-xs text-[#78716C]">{o.location_name} · {formatDateTimeVi(o.created_at)}</p>
                </div>
                <p className="text-base font-semibold tabular-nums text-[#0F766E]">{formatVnd(o.total_payable_vnd)}</p>
              </div>
              <div className="mt-3 flex flex-wrap gap-2 text-xs">
                <span className="rounded-full bg-stone-100 px-2.5 py-0.5 text-stone-700">{ORDER_STATUS_VI[o.order_status] ?? "Đang xử lý"}</span>
                <span className="rounded-full bg-teal-50 px-2.5 py-0.5 text-teal-800">{PAYMENT_STATUS_VI[o.payment_status] ?? "Đang cập nhật"}</span>
                <span className="rounded-full bg-amber-50 px-2.5 py-0.5 text-amber-800">{FULFILLMENT_STATUS_VI[o.fulfillment_status] ?? "Đang cập nhật"}</span>
              </div>
            </Link>
          ))}
        </div>
      )}
    </div>
  );
}
