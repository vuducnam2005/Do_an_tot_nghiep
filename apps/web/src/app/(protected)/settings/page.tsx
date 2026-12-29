import { Suspense } from "react";
import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { SettingsView } from "@/components/settings/settings-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Tài khoản & Phân quyền",
};

function SettingsFallback() {
  return (
    <div className="space-y-5" aria-label="Đang tải tài khoản">
      <Skeleton className="h-11 w-full rounded-lg" />
      <Skeleton className="h-10 w-full rounded-lg" />
      <Skeleton className="h-96 w-full rounded-xl" />
    </div>
  );
}

async function SettingsContent() {
  const auth = await getServerAuthState();
  if (auth.status !== "authenticated") redirect("/login");
  return <SettingsView user={auth.user} />;
}

export default function SettingsPage() {
  return (
    <Suspense fallback={<SettingsFallback />}>
      <SettingsContent />
    </Suspense>
  );
}
