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
    <div className="space-y-4" aria-label="Đang tải sản phẩm và tồn kho">
      <div className="grid grid-cols-2 gap-2.5 sm:gap-3 xl:grid-cols-4">
        {[0, 1, 2, 3].map((item) => (
          <Skeleton key={item} className="h-28 rounded-xl" />
        ))}
      </div>
      <Skeleton className="h-10 w-full rounded-lg" />
      <Skeleton className="h-[32rem] w-full rounded-xl" />
    </div>
  );
}

async function ProductsContent() {
  const auth = await getServerAuthState();
  const user = auth.status === "authenticated" ? auth.user : null;
  const can = (permission: string) => user?.permissions.includes(permission) ?? false;
  const wholeChain = user !== null && (user.is_admin || user.location_access_mode !== "SCOPED");
  return (
    <ProductsView
      access={{
        canWrite: wholeChain && can("products:write"),
        canViewCost: can("finance:view_cost"),
        canTransfer: wholeChain && can("inventory:adjust"),
        canPurchase: can("inventory:adjust") && can("finance:view_cost"),
        canViewDecisions: can("decisions:view"),
      }}
    />
  );
}

export default function ProductsPage() {
  return (
    <Suspense fallback={<ProductsFallback />}>
      <ProductsContent />
    </Suspense>
  );
}
