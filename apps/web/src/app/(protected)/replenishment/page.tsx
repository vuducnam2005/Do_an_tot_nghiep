import { Suspense } from "react";
import type { Metadata } from "next";
import { ShieldAlert } from "lucide-react";
import { ReplenishmentView } from "@/components/replenishment/replenishment-view";
import { userHasPermission } from "@/components/settings/user-role-helpers";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Đề xuất bổ sung & phân bổ hàng",
};

function ReplenishmentFallback() {
  return (
    <div
      className="space-y-4"
      aria-label="Đang tải phân hệ đề xuất bổ sung và phân bổ hàng"
    >
      <Skeleton className="h-12 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Skeleton className="h-20 rounded-xl" />
        <Skeleton className="h-20 rounded-xl" />
        <Skeleton className="h-20 rounded-xl" />
        <Skeleton className="h-20 rounded-xl" />
      </div>
      <Skeleton className="h-96 w-full rounded-xl" />
    </div>
  );
}

async function ReplenishmentContent() {
  const auth = await getServerAuthState();

  if (auth.status !== "authenticated") {
    return null;
  }

  const canView =
    userHasPermission(auth.user, "decisions:view") &&
    userHasPermission(auth.user, "inventory:view");

  if (!canView) {
    return (
      <Card>
        <CardContent className="flex items-start gap-3 p-6">
          <ShieldAlert
            className="mt-0.5 h-5 w-5 shrink-0 text-danger-text"
            aria-hidden="true"
          />
          <div>
            <h2 className="text-base font-semibold text-on-surface">
              Chưa có quyền truy cập đề xuất bổ sung hàng
            </h2>
            <p className="mt-1 text-sm text-text-secondary">
              Tài khoản của bạn cần đồng thời quyền xem hỗ trợ quyết định và
              quyền xem sổ kho để truy cập màn hình này.
            </p>
          </div>
        </CardContent>
      </Card>
    );
  }

  const canPropose = userHasPermission(auth.user, "decisions:propose");
  const canApproveAndDraft =
    userHasPermission(auth.user, "decisions:approve") &&
    userHasPermission(auth.user, "inventory:adjust");
  const isBranchScoped = auth.user.location_access_mode === "SCOPED";

  return (
    <ReplenishmentView
      canPropose={canPropose}
      canApproveAndDraft={canApproveAndDraft}
      isBranchScoped={isBranchScoped}
    />
  );
}

export default function ReplenishmentPage() {
  return (
    <Suspense fallback={<ReplenishmentFallback />}>
      <ReplenishmentContent />
    </Suspense>
  );
}
