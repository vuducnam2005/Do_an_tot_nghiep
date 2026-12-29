import { Suspense } from "react";
import type { Metadata } from "next";
import { OpsCentre } from "@/components/ops/ops-centre";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Vận hành & Đối soát",
};

function OpsFallback() {
  return (
    <div className="space-y-4" aria-label="Đang tải trung tâm vận hành">
      <Skeleton className="h-11 w-full rounded-lg" />
      <div className="grid grid-cols-2 gap-2.5 sm:gap-3 xl:grid-cols-4">
        {[0, 1, 2, 3].map((item) => (
          <Skeleton key={item} className="h-28 rounded-xl" />
        ))}
      </div>
      <Skeleton className="h-80 w-full rounded-xl" />
    </div>
  );
}

async function OpsContent() {
  const auth = await getServerAuthState();
  return auth.status === "authenticated" ? <OpsCentre user={auth.user} /> : null;
}

export default function OpsPage() {
  return (
    <Suspense fallback={<OpsFallback />}>
      <OpsContent />
    </Suspense>
  );
}
