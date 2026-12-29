import { Suspense, type ReactNode } from "react";
import { redirect } from "next/navigation";
import { ShieldAlert, ArrowLeft } from "lucide-react";
import Link from "next/link";
import { getServerAuthState } from "@/lib/auth/server";
import { WebsiteAdminShell } from "@/components/website-admin/website-admin-shell";

async function WebsiteAdminAuthGate({ children }: { children: ReactNode }) {
  const auth = await getServerAuthState();

  if (auth.status === "unauthenticated") {
    redirect("/login?next=/website-admin");
  }

  if (auth.status === "unavailable") {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F9F8F6] px-6 py-12 text-[#1C1917]">
        <div className="max-w-md rounded-2xl border border-[#E7E5E4] bg-white p-8 shadow-sm">
          <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-amber-50 text-amber-700">
            <ShieldAlert className="h-5 w-5" aria-hidden="true" />
          </div>
          <h1 className="text-lg font-semibold">Không thể xác thực phiên làm việc</h1>
          <p className="mt-2 text-sm text-[#57534E]">{auth.message}</p>
          <Link
            href="/dashboard"
            className="mt-6 inline-flex items-center gap-2 rounded-lg border border-[#D6D3D1] bg-white px-4 py-2 text-sm font-medium text-[#1C1917] hover:bg-[#F5F5F4]"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Quay về bảng điều khiển
          </Link>
        </div>
      </div>
    );
  }

  const user = auth.user;
  const hasView =
    user.role === "admin" || user.permissions.includes("website_admin:view");

  if (!hasView) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-[#F9F8F6] px-6 py-12 text-[#1C1917]">
        <div className="max-w-md rounded-2xl border border-[#E7E5E4] bg-white p-8 shadow-sm">
          <div className="mb-4 flex h-11 w-11 items-center justify-center rounded-xl bg-red-50 text-red-700">
            <ShieldAlert className="h-5 w-5" aria-hidden="true" />
          </div>
          <h1 className="text-lg font-semibold">Không có quyền truy cập khu quản lý trang bán hàng</h1>
          <p className="mt-2 text-sm text-[#57534E]">
            Tài khoản hiện tại không được phân quyền quản trị hoặc vận hành kênh bán hàng trực tuyến.
          </p>
          <Link
            href="/dashboard"
            className="mt-6 inline-flex items-center gap-2 rounded-lg bg-[#0F766E] px-4 py-2 text-sm font-medium text-white hover:bg-[#115E59]"
          >
            <ArrowLeft className="h-4 w-4" aria-hidden="true" />
            Quay về trang quản lý
          </Link>
        </div>
      </div>
    );
  }

  if (user.must_change_password) {
    redirect("/change-password");
  }

  return <WebsiteAdminShell user={user}>{children}</WebsiteAdminShell>;
}

export default function WebsiteAdminLayout({ children }: { children: ReactNode }) {
  return (
    <Suspense
      fallback={
        <div className="flex min-h-screen items-center justify-center bg-[#F9F8F6] text-sm text-[#57534E]">
          Đang kiểm tra quyền truy cập quản lý trang bán hàng…
        </div>
      }
    >
      <WebsiteAdminAuthGate>{children}</WebsiteAdminAuthGate>
    </Suspense>
  );
}
