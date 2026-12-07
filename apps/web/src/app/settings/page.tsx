import { Suspense } from "react";
import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { SettingsView } from "@/components/settings/settings-view";
import { Skeleton } from "@/components/ui/skeleton";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Cài đặt",
};

function SettingsFallback() {
  return (
    <div className="space-y-6" aria-label="Đang tải trang cài đặt">
      <Skeleton className="h-11 w-80 rounded-xl" />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-12">
        <Skeleton className="h-56 rounded-xl lg:col-span-5" />
        <Skeleton className="h-72 rounded-xl lg:col-span-7" />
      </div>
    </div>
  );
}

async function SettingsContent() {
  const auth = await getServerAuthState();
  if (auth.status !== "authenticated") {
    redirect("/login");
  }
  return <SettingsView user={auth.user} />;
}

export default function SettingsPage() {
  return (
    <Suspense fallback={<SettingsFallback />}>
      <SettingsContent />
    </Suspense>
  );
}
