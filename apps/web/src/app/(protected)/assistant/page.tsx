import type { Metadata } from "next";
import { Suspense } from "react";
import { AssistantView } from "@/components/assistant/assistant-view";
import { EmptyNote } from "@/components/shared/load-state";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Trợ lý AI",
};

async function AssistantContent() {
  const auth = await getServerAuthState();
  const user = auth.status === "authenticated" ? auth.user : null;
  const can = (permission: string) => user?.permissions.includes(permission) ?? false;
  if (!user || !can("assistant:use")) {
    return (
      <EmptyNote title="Tài khoản này chưa được dùng Trợ lý AI">
        Quản trị viên có thể mở quyền này trong Tài khoản & Phân quyền.
      </EmptyNote>
    );
  }
  const stores = user.assigned_locations ?? [];
  return (
    <AssistantView
      access={{
        displayName: user.display_name,
        storeName:
          user.location_access_mode === "SCOPED" && stores.length === 1
            ? stores[0]!.location_name
            : null,
        canSeeDecisions: can("decisions:view") && can("inventory:view"),
        canSeeProfit: can("finance:view_cost"),
        canSeeForecast: can("forecasting:view"),
      }}
    />
  );
}

export default function AssistantPage() {
  return (
    <Suspense
      fallback={
        <div aria-busy="true" aria-label="Đang mở Trợ lý AI">
          <Skeleton className="h-[calc(100dvh-6rem)] rounded-xl" />
        </div>
      }
    >
      <AssistantContent />
    </Suspense>
  );
}
