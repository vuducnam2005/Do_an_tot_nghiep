import { Suspense } from "react";
import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { LoginView } from "@/components/auth/login-view";
import { sanitizeInternalRedirect } from "@/lib/auth/redirect";
import { getServerAuthState } from "@/lib/auth/server";

export const metadata: Metadata = {
  title: "Đăng nhập",
  description:
    "Cổng truy cập hệ thống Bán Lẻ Thông Minh — phân tích dữ liệu và hỗ trợ quyết định kinh doanh bán lẻ.",
};

interface LoginPageProps {
  searchParams: Promise<{ next?: string | string[] }>;
}

async function LoginGate({ searchParams }: LoginPageProps) {
  const [resolvedParams, auth] = await Promise.all([
    searchParams,
    getServerAuthState(),
  ]);

  const rawNext = Array.isArray(resolvedParams.next)
    ? resolvedParams.next[0]
    : resolvedParams.next;
  const safeNext = sanitizeInternalRedirect(rawNext);

  if (auth.status === "authenticated") {
    redirect(auth.user.must_change_password ? "/change-password" : safeNext);
  }

  return (
    <LoginView
      nextPath={safeNext}
      initialServiceUnavailable={
        auth.status === "unavailable" ? auth.message : null
      }
    />
  );
}

export default function LoginPage({ searchParams }: LoginPageProps) {
  return (
    <Suspense fallback={<LoginView />}>
      <LoginGate searchParams={searchParams} />
    </Suspense>
  );
}
