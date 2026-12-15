"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { sfFetch } from "@/lib/api";
import { useStorefront } from "@/components/storefront-provider";

export default function RegisterPage() {
  const router = useRouter();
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
      router.push("/account");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Đăng ký không thành công.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-md rounded-2xl border border-[#E7E5E4] bg-white p-6 shadow-xs sm:p-8">
      <h1 className="text-xl font-semibold">Tạo tài khoản mua hàng</h1>
      <p className="mt-1 text-xs text-[#57534E]">Quản lý đơn hàng, địa chỉ giao nhận và yêu cầu hỗ trợ tập trung.</p>
      <form onSubmit={(e) => void submit(e)} className="mt-5 space-y-4">
        <label className="block text-xs font-medium">
          Họ và tên
          <input
            required
            minLength={2}
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[#D6D3D1] px-3 py-2 text-sm"
          />
        </label>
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
          Số điện thoại (tùy chọn)
          <input
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
            className="mt-1 w-full rounded-xl border border-[#D6D3D1] px-3 py-2 text-sm"
          />
        </label>
        <label className="block text-xs font-medium">
          Mật khẩu (tối thiểu 8 ký tự)
          <input
            type="password"
            required
            minLength={8}
            autoComplete="new-password"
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
          {busy ? "Đang tạo tài khoản…" : "Đăng ký"}
        </button>
      </form>
      <p className="mt-4 text-center text-xs text-[#57534E]">
        Đã có tài khoản?{" "}
        <Link href="/login" className="font-medium text-[#0F766E] hover:underline">
          Đăng nhập
        </Link>
      </p>
    </div>
  );
}
