import { Suspense } from "react";
import type { Metadata } from "next";
import { ScenariosView } from "@/components/scenarios/scenarios-view";
import { Skeleton } from "@/components/ui/skeleton";
import { userHasPermission } from "@/components/settings/user-role-helpers";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Mô phỏng phương án",
};

function ScenariosPageFallback() {
  return (
    <div className="space-y-4" aria-label="Đang tải mô phỏng phương án">
      <Skeleton className="h-14 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Skeleton className="h-[440px] w-full rounded-xl lg:col-span-5" />
        <Skeleton className="h-[440px] w-full rounded-xl lg:col-span-7" />
      </div>
    </div>
  );
}

async function ScenariosContent() {
  const auth = await getServerAuthState();
  const perms = auth.status === "authenticated" ? auth.user.permissions : [];

  return (
    <ScenariosView
      canView={perms.includes("scenarios:view")}
      canSimulate={perms.includes("scenarios:simulate")}
      canShare={perms.includes("scenarios:share")}
      canPropose={perms.includes("decisions:propose")}
      canUseAi={perms.includes("assistant:use")}
      canViewCost={auth.status === "authenticated" && userHasPermission(auth.user, "finance:view_cost")}
    />
  );
}

export default function ScenariosPage() {
  return (
    <Suspense fallback={<ScenariosPageFallback />}>
      <ScenariosContent />
    </Suspense>
  );
}
