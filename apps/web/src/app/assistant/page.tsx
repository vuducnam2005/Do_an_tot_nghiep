import { Suspense } from "react";
import type { Metadata } from "next";
import { AssistantView } from "@/components/assistant/assistant-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Trợ lý phân tích",
};

function AssistantPageFallback() {
  return (
    <div className="space-y-4" aria-label="Đang tải không gian trợ lý phân tích">
      <Skeleton className="h-12 w-full rounded-xl" />
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
        <Skeleton className="h-[540px] w-full rounded-2xl lg:col-span-4" />
        <Skeleton className="h-[540px] w-full rounded-2xl lg:col-span-8" />
      </div>
    </div>
  );
}

async function AssistantPageContent() {
  const auth = await getServerAuthState();
  const user = auth.status === "authenticated" ? auth.user : null;
  return <AssistantView user={user} />;
}

export default function AssistantPage() {
  return (
    <Suspense fallback={<AssistantPageFallback />}>
      <AssistantPageContent />
    </Suspense>
  );
}
