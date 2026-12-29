"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Award, User } from "lucide-react";
import { sfFetch } from "@/lib/api";
import { useOrderRealtime } from "@/lib/use-order-realtime";
import { useStorefront } from "@/components/storefront-provider";
import { Breadcrumbs } from "@/components/breadcrumbs";
import {
  AccountOrdersSection,
  type AccountOrderSummary,
} from "@/components/account-orders-section";

export default function OrdersPage() {
  const { customer, authReady } = useStorefront();
  const [orders, setOrders] = useState<AccountOrderSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadOrders = useCallback(async () => {
    if (!customer) return;
    try {
      const rows = await sfFetch<AccountOrderSummary[]>("orders");
      setOrders(rows);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải danh sách đơn hàng.");
    } finally {
      setLoading(false);
    }
  }, [customer]);

  useEffect(() => {
    if (!authReady || !customer) return;
    const timer = window.setTimeout(() => {
      void loadOrders();
    }, 0);
    return () => window.clearTimeout(timer);
  }, [customer, authReady, loadOrders]);

  useOrderRealtime({
    enabled: Boolean(authReady && customer),
    onOrderListChanged: () => {
      void loadOrders();
    },
    onFallbackPoll: () => {
      void loadOrders();
    },
  });

  if (!authReady) return <div className="py-12 text-center text-sm text-[#5D7367]">Đang tải…</div>;
  if (!customer) {
    return (
      <div className="mx-auto max-w-md rounded-2xl border border-[#E3EDE7] bg-white p-8 text-center">
        <p className="text-sm text-[#3E5649]">Vui lòng đăng nhập để theo dõi đơn hàng của bạn.</p>
        <Link
          href="/login?next=/orders"
          className="mt-4 inline-flex min-h-[40px] items-center rounded-full bg-[#15803D] px-6 text-sm font-bold text-white hover:bg-[#126B32]"
        >
          Đăng nhập
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <Breadcrumbs items={[{ label: "Đơn hàng của tôi" }]} />
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-xl font-extrabold tracking-tight text-[#0E2419] sm:text-2xl">
            Đơn hàng của tôi
          </h1>
          <p className="mt-0.5 text-xs text-[#5D7367]">
            Theo dõi trạng thái chuẩn bị, thanh toán, chi tiết giảm giá và điểm thưởng tích được trên từng đơn.
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Link
            href="/account?tab=loyalty"
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-full border border-[#B7E4C7] bg-[#ECFDF5] px-4 text-xs font-bold text-[#0B5329] transition hover:bg-[#DCFCE7]"
          >
            <Award className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
            Điểm thưởng của tôi
          </Link>
          <Link
            href="/account"
            className="inline-flex min-h-[38px] items-center gap-1.5 rounded-full border border-[#DCECE2] bg-white px-4 text-xs font-semibold text-[#0E2419] transition hover:border-[#15803D] hover:text-[#15803D]"
          >
            <User className="h-3.5 w-3.5" aria-hidden="true" />
            Trang cá nhân
          </Link>
        </div>
      </div>

      <AccountOrdersSection orders={orders} loading={loading} error={error} />
    </div>
  );
}
