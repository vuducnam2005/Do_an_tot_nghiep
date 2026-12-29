"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { sfFetch } from "@/lib/api";
import { safeReturnPath } from "@/lib/catalog-navigation";
import { useStorefront } from "@/components/storefront-provider";
import { PasswordInput } from "@/components/password-input";

function RegisterForm() {
  const router = useRouter();
  const params = useSearchParams();
  const nextRaw = params.get("next");
  const safeNextUrl = safeReturnPath(nextRaw, "/account");
  const { refreshAuthAndCart } = useStorefront();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [phone, setPhone] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await sfFetch("auth/register", {
        method: "POST",
        body: JSON.stringify({
          full_name: fullName.trim(),
          email: email.trim().toLowerCase(),
          phone: phone.trim() || null,
          password,
        }),
      });
      await refreshAuthAndCart();
      router.push(safeNextUrl);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đăng ký không thành công.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-md rounded-2xl border border-[#E3EDE7] bg-white p-6 shadow-xs sm:p-8">
      <h1 className="text-xl font-extrabold text-[#0E2419]">Tạo tài khoản mua hàng</h1>
      <p className="mt-1 text-xs text-[#3E5649]">Theo dõi đơn hàng và sổ địa chỉ giao nhanh.</p>
      <form onSubmit={(e) => void submit(e)} className="mt-5 space-y-4">
        <label className="block text-xs font-semibold text-[#0E2419]">
          Họ và tên
          <input
            required
            minLength={2}
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="mt-1 min-h-[44px] w-full rounded-xl border border-[#C7DDD0] px-3 py-2 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
          />
        </label>
        <label className="block text-xs font-semibold text-[#0E2419]">
          Email
          <input
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 min-h-[44px] w-full rounded-xl border border-[#C7DDD0] px-3 py-2 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
          />
        </label>
        <label className="block text-xs font-semibold text-[#0E2419]">
          Số điện thoại (tùy chọn)
          <input
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            className="mt-1 min-h-[44px] w-full rounded-xl border border-[#C7DDD0] px-3 py-2 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
          />
        </label>
        <label className="block text-xs font-semibold text-[#0E2419]">
          Mật khẩu (tối thiểu 8 ký tự)
          <PasswordInput
            required
            minLength={8}
            autoComplete="new-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            toggleTestId="sf-register-password-toggle"
            wrapperClassName="mt-1"
            className="min-h-[44px] w-full rounded-xl border border-[#C7DDD0] px-3 py-2 text-base focus:border-[#15803D] focus:outline-none sm:text-sm"
          />
        </label>
        {error ? <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">{error}</p> : null}
        <button
          type="submit"
          disabled={busy}
          className="min-h-[44px] w-full rounded-full bg-[#15803D] py-2.5 text-sm font-bold text-white hover:bg-[#126B32] disabled:opacity-50"
        >
          {busy ? "Đang tạo tài khoản…" : "Đăng ký"}
        </button>
      </form>
      <p className="mt-4 text-center text-xs text-[#3E5649]">
        Đã có tài khoản?{" "}
        <Link
          href={nextRaw ? `/login?next=${encodeURIComponent(safeNextUrl)}` : "/login"}
          className="font-semibold text-[#15803D] hover:underline"
        >
          Đăng nhập
        </Link>
      </p>
    </div>
  );
}

export default function RegisterPage() {
  return (
    <Suspense fallback={<div className="py-12 text-center text-sm text-[#3E5649]">Đang tải…</div>}>
      <RegisterForm />
    </Suspense>
  );
}
