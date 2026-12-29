import type { Metadata } from "next";
import { Suspense } from "react";
import AdvisorLoading from "@/app/(protected)/advisor/loading";
import { AdvisorView } from "@/components/advisor/advisor-view";
import { EmptyNote } from "@/components/shared/load-state";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Cố vấn kinh doanh",
};

async function AdvisorContent() {
  const auth = await getServerAuthState();
  const user = auth.status === "authenticated" ? auth.user : null;
  const can = (permission: string) => user?.permissions.includes(permission) ?? false;
  if (!can("analytics:view")) {
    return (
      <EmptyNote title="Bạn chưa có quyền xem Cố vấn kinh doanh">
        Liên hệ quản trị viên để được cấp quyền.
      </EmptyNote>
    );
  }
  return (
    <AdvisorView
      access={{
        isScoped: user?.location_access_mode === "SCOPED",
        canViewCost: can("finance:view_cost"),
        canViewDecisions: can("decisions:view"),
        canProposeDecisions: can("decisions:propose"),
        canViewStock: can("inventory:view"),
        canAdjustStock: can("inventory:adjust"),
      }}
    />
  );
}

export default function AdvisorPage() {
  return (
    <Suspense fallback={<AdvisorLoading />}>
      <AdvisorContent />
    </Suspense>
  );
}
