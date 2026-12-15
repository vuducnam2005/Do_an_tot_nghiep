import { Suspense } from "react";
import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { AccountManagementView } from "@/components/account/account-management-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Quản lý tài khoản",
  description: "Cập nhật ảnh đại diện, thông tin cá nhân và mật khẩu tài khoản.",
};

function AccountFallback() {
  return (
    <div
      className="grid grid-cols-1 items-start gap-6 xl:grid-cols-12"
      aria-label="Đang tải trang quản lý tài khoản"
    >
      <Skeleton className="h-[420px] rounded-xl xl:col-span-7" />
      <Skeleton className="h-[360px] rounded-xl xl:col-span-5" />
    </div>
  );
}

async function AccountContent() {
  const auth = await getServerAuthState();
  if (auth.status !== "authenticated") {
    redirect("/login");
  }
  return <AccountManagementView user={auth.user} />;
}

export default function AccountPage() {
  return (
    <Suspense fallback={<AccountFallback />}>
      <AccountContent />
    </Suspense>
  );
}
