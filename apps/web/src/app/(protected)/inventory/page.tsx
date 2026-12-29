import { Suspense } from "react";
import type { Metadata } from "next";
import { InventoryView } from "@/components/inventory/inventory-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Sổ kho, kiểm kê và điều chuyển",
};

function InventoryFallback() {
  return (
    <div className="space-y-4" aria-label="Đang tải sổ kho và điều chuyển">
      <Skeleton className="h-12 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
      </div>
      <Skeleton className="h-96 w-full rounded-xl" />
    </div>
  );
}

async function InventoryContent() {
  const auth = await getServerAuthState();
  const canAdjust =
    auth.status === "authenticated"
      ? auth.user.permissions.includes("inventory:adjust")
      : false;
  const isSystemScope =
    auth.status === "authenticated"
      ? auth.user.location_access_mode !== "SCOPED"
      : false;
  const canViewCost =
    auth.status === "authenticated"
      ? auth.user.is_admin || auth.user.permissions.includes("finance:view_cost")
      : false;

  return (
    <InventoryView
      canAdjust={canAdjust}
      isSystemScope={isSystemScope}
      canViewCost={canViewCost}
    />
  );
}

export default function InventoryPage() {
  return (
    <Suspense fallback={<InventoryFallback />}>
      <InventoryContent />
    </Suspense>
  );
}
