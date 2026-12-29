import { Suspense } from "react";
import type { Metadata } from "next";
import { ShieldAlert } from "lucide-react";
import { PurchasingView } from "@/components/purchasing/purchasing-view";
import { userHasPermission } from "@/components/settings/user-role-helpers";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Nhập hàng & Chi phí",
};

function PurchasingFallback() {
  return (
    <div
      className="space-y-4"
      aria-label="Đang tải phân hệ mua hàng và nhà cung cấp"
    >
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

async function PurchasingContent() {
  const auth = await getServerAuthState();

  if (auth.status !== "authenticated") {
    return null;
  }

  if (!userHasPermission(auth.user, "inventory:view")) {
    return (
      <Card>
        <CardContent className="flex items-start gap-3 p-6">
          <ShieldAlert
            className="mt-0.5 h-5 w-5 shrink-0 text-danger-text"
            aria-hidden="true"
          />
          <div>
            <h2 className="text-base font-semibold text-on-surface">
              Chưa có quyền truy cập phân hệ mua hàng
            </h2>
            <p className="mt-1 text-sm text-text-secondary">
              Tài khoản của bạn hiện chưa được cấp quyền xem sổ kho và chứng từ
              mua hàng. Vui lòng liên hệ quản trị viên khi cần bổ sung.
            </p>
          </div>
        </CardContent>
      </Card>
    );
  }

  const canWrite = userHasPermission(auth.user, "inventory:adjust");
  const canEditSellingPrice =
    (auth.user.is_admin || auth.user.location_access_mode === "ALL_LOCATIONS") &&
    userHasPermission(auth.user, "products:write");

  return (
    <PurchasingView
      canWrite={canWrite}
      isSystemScope={auth.user.location_access_mode === "ALL_LOCATIONS"}
      canViewCost={userHasPermission(auth.user, "finance:view_cost")}
      canEditSellingPrice={canEditSellingPrice}
    />
  );
}

export default function PurchasingPage() {
  return (
    <Suspense fallback={<PurchasingFallback />}>
      <PurchasingContent />
    </Suspense>
  );
}
