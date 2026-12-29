import { Suspense } from "react";
import type { Metadata } from "next";
import { ShieldAlert } from "lucide-react";
import { FinanceView } from "@/components/finance/finance-view";
import { userHasPermission } from "@/components/settings/user-role-helpers";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Trả hàng, giá vốn & lợi nhuận gộp",
};

function FinanceFallback() {
  return (
    <div
      className="space-y-4"
      aria-label="Đang tải phân hệ trả hàng, giá vốn và lợi nhuận gộp"
    >
      <Skeleton className="h-12 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
      </div>
      <Skeleton className="h-96 w-full rounded-xl" />
    </div>
  );
}

async function FinanceContent() {
  const auth = await getServerAuthState();

  if (auth.status !== "authenticated") {
    return null;
  }

  const canViewFinance =
    userHasPermission(auth.user, "analytics:view") &&
    userHasPermission(auth.user, "inventory:view");

  if (!canViewFinance) {
    return (
      <Card>
        <CardContent className="flex items-start gap-3 p-6">
          <ShieldAlert
            className="mt-0.5 h-5 w-5 shrink-0 text-danger-text"
            aria-hidden="true"
          />
          <div>
            <h2 className="text-base font-semibold text-on-surface">
              Chưa có quyền truy cập phân hệ trả hàng và lợi nhuận gộp
            </h2>
            <p className="mt-1 text-sm text-text-secondary">
              Tài khoản của bạn hiện chưa được cấp quyền xem phân tích lợi nhuận
              và đối soát tồn kho. Vui lòng liên hệ quản trị viên khi cần bổ sung.
            </p>
          </div>
        </CardContent>
      </Card>
    );
  }

  return (
    <FinanceView
      canViewSales={userHasPermission(auth.user, "sales:view")}
      canOperateSales={userHasPermission(auth.user, "sales:operate")}
      canViewCost={userHasPermission(auth.user, "finance:view_cost")}
      canDeclareCost={userHasPermission(auth.user, "inventory:adjust")}
    />
  );
}

export default function FinancePage() {
  return (
    <Suspense fallback={<FinanceFallback />}>
      <FinanceContent />
    </Suspense>
  );
}
