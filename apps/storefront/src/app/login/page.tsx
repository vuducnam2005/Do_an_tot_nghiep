"use client";

import { Suspense, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { sfFetch } from "@/lib/api";
import { useStorefront } from "@/components/storefront-provider";

function safeNext(raw: string | null): string {
  if (
    !raw ||
    !raw.startsWith("/") ||
    raw.startsWith("//") ||
    raw.includes("://") ||
    raw.includes("\\") ||
    /[\x00-\x1f\x7f]/.test(raw)
  ) {
    return "/";
  }
  return raw;
}

function LoginForm() {
  const router = useRouter();
  const params = useSearchParams();
  const { refreshAuthAndCart } = useStorefront();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await sfFetch("auth/login", {
        method: "POST",
        body: JSON.stringify({ email: email.trim().toLowerCase(), password }),
      });
      await refreshAuthAndCart();
      router.push(safeNext(params.get("next")));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đăng nhập không thành công.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-md rounded-2xl border border-[#E7E5E4] bg-white p-6 shadow-xs sm:p-8">
      <h1 className="text-xl font-semibold">Đăng nhập khách hàng</h1>
      <p className="mt-1 text-xs text-[#57534E]">
        Tài khoản khách hàng tách biệt hoàn toàn với tài khoản vận hành nội bộ.
      </p>
      <form onSubmit={(e) => void submit(e)} className="mt-5 space-y-4">
        <label className="block text-xs font-medium">
          Email
          <input
            type="email"
            required
            autoComplete="email"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[#D6D3D1] px-3 py-2 text-sm"
          />
        </label>
        <label className="block text-xs font-medium">
          Mật khẩu
          <input
            type="password"
            required
            autoComplete="current-password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[#D6D3D1] px-3 py-2 text-sm"
          />
        </label>
        {error ? <p className="rounded-xl border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800">{error}</p> : null}
        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-xl bg-[#0F766E] py-2.5 text-sm font-medium text-white hover:bg-[#115E59] disabled:opacity-50"
        >
          {busy ? "Đang đăng nhập…" : "Đăng nhập"}
        </button>
      </form>
      <p className="mt-4 text-center text-xs text-[#57534E]">
        Chưa có tài khoản?{" "}
        <Link href="/register" className="font-medium text-[#0F766E] hover:underline">
          Đăng ký ngay
        </Link>
      </p>
    </div>
  );
}

export default function LoginPage() {
  return (
    <Suspense fallback={<div className="py-12 text-center text-sm text-[#57534E]">Đang tải…</div>}>
      <LoginForm />
    </Suspense>
  );
}
