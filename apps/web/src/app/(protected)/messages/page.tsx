import { Suspense } from "react";
import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { MessagesView } from "@/components/messaging/messages-view";
import { EmptyNote } from "@/components/shared/load-state";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Trao đổi nội bộ",
};

function MessagesFallback() {
  return (
    <div className="space-y-4" aria-label="Đang mở trao đổi nội bộ">
      <Skeleton className="h-13 w-full rounded-xl" />
      <Skeleton className="h-[70dvh] w-full rounded-xl" />
    </div>
  );
}

async function MessagesContent() {
  const auth = await getServerAuthState();
  if (auth.status !== "authenticated") {
    redirect("/login?next=/messages");
  }
  if (!auth.user.permissions.includes("messages:use")) {
    return (
      <EmptyNote title="Tài khoản chưa được cấp quyền dùng Trao đổi nội bộ">
        <Link href="/dashboard" className="font-semibold text-primary hover:underline">
          Quay về Tổng quan
        </Link>
      </EmptyNote>
    );
  }
  return (
    <MessagesView
      user={auth.user}
      canSeePolicies={auth.user.permissions.includes("decisions:acknowledge")}
    />
  );
}

export default function MessagesPage() {
  return (
    <Suspense fallback={<MessagesFallback />}>
      <MessagesContent />
    </Suspense>
  );
}
