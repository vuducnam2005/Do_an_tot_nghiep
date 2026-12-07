import { Suspense } from "react";
import type { Metadata } from "next";
import { SalesView } from "@/components/sales/sales-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Dữ liệu bán hàng",
};

function SalesFallback() {
  return (
    <div className="space-y-4" aria-label="Đang tải trang dữ liệu bán hàng">
      <Skeleton className="h-12 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-3">
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl" />
        <Skeleton className="h-28 rounded-xl sm:col-span-2 lg:col-span-1" />
      </div>
      <Skeleton className="h-72 w-full rounded-xl" />
    </div>
  );
}

async function SalesContent() {
  const auth = await getServerAuthState();
  const canImport =
    auth.status === "authenticated"
      ? auth.user.permissions.includes("sales:import")
      : false;
  const canOperate =
    auth.status === "authenticated"
      ? auth.user.permissions.includes("sales:operate")
      : false;
  return <SalesView isAdmin={canImport} canOperate={canOperate} />;
}

export default function SalesPage() {
  return (
    <Suspense fallback={<SalesFallback />}>
      <SalesContent />
    </Suspense>
  );
}
