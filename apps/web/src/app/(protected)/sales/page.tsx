import { Suspense } from "react";
import type { Metadata } from "next";
import { SalesView } from "@/components/sales/sales-view";
import { EmptyNote } from "@/components/shared/load-state";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Đơn bán & Nhập liệu",
};

function SalesFallback() {
  return (
    <div className="space-y-4" aria-label="Đang tải trang đơn bán và nhập liệu">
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
  const permissions = auth.status === "authenticated" ? auth.user.permissions : [];
  if (!permissions.includes("sales:view")) {
    return (
      <EmptyNote title="Bạn chưa có quyền xem đơn bán">
        Liên hệ quản trị viên để được cấp quyền.
      </EmptyNote>
    );
  }
  const canImport = permissions.includes("sales:import");
  // Whoever may load past sales may also date a counter sale in the past; the server checks the same right.
  return <SalesView isAdmin={canImport} canOperate={permissions.includes("sales:operate")} canBackdate={canImport} />;
}

export default function SalesPage() {
  return (
    <Suspense fallback={<SalesFallback />}>
      <SalesContent />
    </Suspense>
  );
}
