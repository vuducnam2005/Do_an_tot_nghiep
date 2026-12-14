import { Suspense } from "react";
import type { Metadata } from "next";
import { ProductsView } from "@/components/products/products-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Sản phẩm và tồn kho",
};

function ProductsFallback() {
  return (
    <div className="space-y-4" aria-label="Đang tải trang sản phẩm và tồn kho">
      <Skeleton className="h-12 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
      </div>
      <Skeleton className="h-80 w-full rounded-xl" />
    </div>
  );
}

async function ProductsContent() {
  const auth = await getServerAuthState();
  const canWrite =
    auth.status === "authenticated"
      ? auth.user.permissions.includes("products:write") &&
        auth.user.permissions.includes("inventory:adjust")
      : false;
  const canViewCost =
    auth.status === "authenticated"
      ? auth.user.is_admin || auth.user.permissions.includes("finance:view_cost")
      : false;
  return <ProductsView canWrite={canWrite} canViewCost={canViewCost} />;
}

export default function ProductsPage() {
  return (
    <Suspense fallback={<ProductsFallback />}>
      <ProductsContent />
    </Suspense>
  );
}
