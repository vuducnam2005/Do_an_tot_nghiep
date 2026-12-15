import { Suspense } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { BranchOpsView } from "@/components/branch-ops/branch-ops-view";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Vận hành chi nhánh",
};

export default async function BranchOpsPage() {
  const auth = await getServerAuthState();
  if (auth.status !== "authenticated") {
    redirect("/login?next=/branch-ops");
  }

  const perms = auth.user.permissions;
  const canAccess =
    perms.includes("branch_closing:submit") ||
    perms.includes("branch_closing:review") ||
    perms.includes("branch_requests:create") ||
    perms.includes("branch_requests:approve") ||
    perms.includes("branch_users:manage_own");

  if (!canAccess) {
    return (
      <Card>
        <CardContent className="space-y-3 p-6 text-sm text-text-secondary">
          <p className="font-semibold text-on-surface">
            Bạn chưa có quyền truy cập phân hệ Vận hành chi nhánh
          </p>
          <p className="text-xs">
            Phân hệ này dành cho Quản lý chi nhánh và Quản trị hệ thống. Vui lòng quay lại Tổng quan.
          </p>
          <Link
            href="/dashboard"
            className="inline-flex text-xs font-semibold text-primary hover:underline"
          >
            Quay về Tổng quan
          </Link>
        </CardContent>
      </Card>
    );
  }

  return (
    <Suspense fallback={<Skeleton className="h-96 w-full rounded-xl" />}>
      <BranchOpsView user={auth.user} />
    </Suspense>
  );
}
