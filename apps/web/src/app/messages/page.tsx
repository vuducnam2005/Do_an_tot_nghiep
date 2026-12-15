import { Suspense } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { MessagingWorkspace } from "@/components/messaging/messaging-workspace";
import { Card, CardContent } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Trao đổi nội bộ",
};

export default async function MessagesPage() {
  const auth = await getServerAuthState();
  if (auth.status !== "authenticated") {
    redirect("/login?next=/messages");
  }

  if (!auth.user.permissions.includes("messages:use")) {
    return (
      <Card>
        <CardContent className="space-y-3 p-6 text-sm text-text-secondary">
          <p className="font-semibold text-on-surface">
            Tài khoản hiện chưa được cấp quyền sử dụng kênh Trao đổi nội bộ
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
    <Suspense
      fallback={
        <div className="grid h-[75vh] grid-cols-1 gap-3 lg:grid-cols-12">
          <Skeleton className="h-full rounded-2xl lg:col-span-4" />
          <Skeleton className="h-full rounded-2xl lg:col-span-8" />
        </div>
      }
    >
      <MessagingWorkspace user={auth.user} />
    </Suspense>
  );
}
