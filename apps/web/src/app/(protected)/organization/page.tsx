import type { Metadata } from "next";
import { Suspense } from "react";
import { redirect } from "next/navigation";
import { NetworkView } from "@/components/organization/network-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Chi nhánh & Cửa hàng",
};

function OrganizationFallback() {
  return (
    <div className="space-y-4" aria-label="Đang tải danh sách cơ sở">
      <Skeleton className="h-10 w-72 rounded-lg" />
      <div className="grid grid-cols-2 gap-2.5 sm:gap-3 xl:grid-cols-4">
        {[0, 1, 2, 3].map((item) => (
          <Skeleton key={item} className="h-28 rounded-xl" />
        ))}
      </div>
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {[0, 1, 2, 3, 4, 5].map((item) => (
          <Skeleton key={item} className="h-96 rounded-xl" />
        ))}
      </div>
    </div>
  );
}

async function OrganizationContent() {
  const auth = await getServerAuthState();
  const permissions = auth.status === "authenticated" ? auth.user.permissions : [];
  if (!permissions.includes("org:manage")) redirect("/dashboard");
  return (
    <NetworkView
      canManagePeople={permissions.includes("users:manage")}
      canViewDecisions={permissions.includes("decisions:view")}
    />
  );
}

export default function OrganizationPage() {
  return (
    <Suspense fallback={<OrganizationFallback />}>
      <OrganizationContent />
    </Suspense>
  );
}
