import { Suspense } from "react";
import type { Metadata } from "next";
import { DecisionsView } from "@/components/decisions/decisions-view";
import { EmptyNote } from "@/components/shared/load-state";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Hỗ trợ quyết định",
};

function DecisionsFallback() {
  return (
    <div className="space-y-4" aria-label="Đang tải màn hình hỗ trợ quyết định">
      <Skeleton className="h-28 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
        <Skeleton className="h-24 rounded-xl" />
      </div>
      <Skeleton className="h-80 w-full rounded-xl" />
    </div>
  );
}

async function DecisionsContent() {
  const auth = await getServerAuthState();
  const user = auth.status === "authenticated" ? auth.user : null;
  const can = (permission: string) => user?.permissions.includes(permission) ?? false;
  const isScoped = user?.location_access_mode === "SCOPED";
  if (!can("decisions:view")) {
    return (
      <EmptyNote title="Bạn chưa có quyền xem các quyết định">
        Liên hệ quản trị viên để được cấp quyền.
      </EmptyNote>
    );
  }

  return (
    <DecisionsView
      access={{
        userId: user?.id ?? null,
        isScoped,
        canPropose: can("decisions:propose"),
        canApprove: can("decisions:approve"),
        canViewAlerts: can("alerts:view"),
        canTriageAlerts: can("alerts:triage"),
        canCreateTasks: can("alerts:manage"),
        canManageAlertRules: can("alerts:manage") && !isScoped,
        canViewOrg: can("org:view"),
        canViewDirectives: can("decisions:acknowledge"),
      }}
    />
  );
}

export default function DecisionsPage() {
  return (
    <Suspense fallback={<DecisionsFallback />}>
      <DecisionsContent />
    </Suspense>
  );
}
