import { Suspense } from "react";
import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { AuthServiceUnavailable } from "@/components/auth/auth-service-unavailable";
import { ChangePasswordView } from "@/components/auth/change-password-view";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Đổi mật khẩu",
  description: "Thiết lập mật khẩu mới cho tài khoản Bán Lẻ Thông Minh.",
};

function ChangePasswordFallback() {
  return (
    <div
      className="flex min-h-screen items-center justify-center bg-neutral px-4"
      aria-label="Đang tải trang đổi mật khẩu"
    >
      <div className="w-full max-w-sm rounded-xl border border-border bg-surface p-6 text-center shadow-xs">
        <p className="text-sm font-medium text-on-surface">
          Đang kiểm tra tài khoản...
        </p>
      </div>
    </div>
  );
}

async function ChangePasswordGate() {
  const auth = await getServerAuthState();

  if (auth.status === "unauthenticated") {
    redirect("/login");
  }

  if (auth.status === "unavailable") {
    return (
      <AuthServiceUnavailable
        errorCode={auth.errorCode}
        message={auth.message}
      />
    );
  }

  return <ChangePasswordView user={auth.user} />;
}

export default function ChangePasswordPage() {
  return (
    <Suspense fallback={<ChangePasswordFallback />}>
      <ChangePasswordGate />
    </Suspense>
  );
}
