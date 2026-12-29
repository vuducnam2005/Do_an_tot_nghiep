import { Suspense } from "react";
import type { Metadata } from "next";
import { BranchOrdersWorkspace } from "@/components/orders/branch-orders-workspace";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Quản lý đơn hàng trực tuyến",
};

function OrdersFallback() {
  return (
    <div className="space-y-4" aria-label="Đang tải quản lý đơn hàng trực tuyến">
      <div className="grid grid-cols-2 gap-3 xl:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-24 rounded-xl" />
        ))}
      </div>
      <Skeleton className="h-12 w-full rounded-xl" />
      <div className="grid gap-4 lg:grid-cols-12">
        <Skeleton className="h-96 rounded-xl lg:col-span-5" />
        <Skeleton className="h-96 rounded-xl lg:col-span-7" />
      </div>
    </div>
  );
}

async function OrdersContent() {
  const auth = await getServerAuthState();
  return auth.status === "authenticated" ? <BranchOrdersWorkspace user={auth.user} /> : null;
}

export default function OnlineOrdersPage() {
  return (
    <Suspense fallback={<OrdersFallback />}>
      <OrdersContent />
    </Suspense>
  );
}
