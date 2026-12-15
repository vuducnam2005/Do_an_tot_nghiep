"use client";

import Link from "next/link";
import { useState, type ReactNode } from "react";
import { ShoppingBag, MapPin, User, Menu, X, Store, Headphones } from "lucide-react";
import { useStorefront } from "./storefront-provider";

export function SiteShell({ children }: { children: ReactNode }) {
  const { customer, cartCount, stores, selectedLocationId, setSelectedLocationId } = useStorefront();
  const [menuOpen, setMenuOpen] = useState(false);

  return (
    <div className="flex min-h-screen flex-col bg-[#F9F8F6] text-[#1C1917]">
      <header className="sticky top-0 z-30 border-b border-[#E7E5E4] bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-6">
            <Link href="/" className="flex items-center gap-2 font-semibold tracking-tight text-[#1C1917]">
              <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#0F766E] text-white">
                <Store className="h-5 w-5" aria-hidden="true" />
              </span>
              <span className="text-base sm:text-lg">Cửa Hàng Trực Tuyến</span>
            </Link>
            <nav aria-label="Điều hướng chính" className="hidden items-center gap-5 text-sm font-medium text-[#44403C] md:flex">
              <Link href="/products" className="hover:text-[#0F766E]">Sản phẩm</Link>
              <Link href="/stores" className="hover:text-[#0F766E]">Chi nhánh</Link>
              <Link href="/orders" className="hover:text-[#0F766E]">Đơn của tôi</Link>
              <Link href="/support" className="inline-flex items-center gap-1 hover:text-[#0F766E]">
                <Headphones className="h-4 w-4" aria-hidden="true" />
                Hỗ trợ
              </Link>
            </nav>
          </div>

          <div className="flex items-center gap-2.5">
            {stores.length > 0 ? (
              <div className="hidden items-center gap-1.5 rounded-lg border border-[#E7E5E4] bg-[#FAFAF9] px-2.5 py-1.5 text-xs lg:flex">
                <MapPin className="h-3.5 w-3.5 text-[#0F766E]" aria-hidden="true" />
                <select
                  aria-label="Chọn chi nhánh nhận hàng"
                  value={selectedLocationId}
                  onChange={(e) => setSelectedLocationId(e.target.value)}
                  className="max-w-[180px] bg-transparent font-medium text-[#1C1917] focus:outline-none"
                >
                  {stores.map((s) => (
                    <option key={s.location_id} value={s.location_id}>{s.location_name}</option>
                  ))}
                </select>
              </div>
            ) : null}

            <Link
              href="/cart"
              aria-label={`Giỏ hàng (${cartCount} sản phẩm)`}
              className="relative inline-flex items-center gap-1.5 rounded-lg border border-[#E7E5E4] bg-white px-3 py-1.5 text-sm font-medium hover:bg-[#F5F5F4]"
            >
              <ShoppingBag className="h-4 w-4 text-[#0F766E]" aria-hidden="true" />
              <span className="hidden sm:inline">Giỏ hàng</span>
              {cartCount > 0 ? (
                <span className="inline-flex min-w-[20px] items-center justify-center rounded-full bg-[#0F766E] px-1.5 py-0.5 text-[11px] font-bold leading-none text-white">
                  {cartCount}
                </span>
              ) : null}
            </Link>

            <Link
              href={customer ? "/account" : "/login"}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#1C1917] px-3 py-1.5 text-sm font-medium text-white hover:bg-[#292524]"
            >
              <User className="h-4 w-4" aria-hidden="true" />
              <span className="hidden max-w-[120px] truncate sm:inline">
                {customer ? customer.full_name : "Đăng nhập"}
              </span>
            </Link>

            <button
              type="button"
              aria-label="Mở menu"
              onClick={() => setMenuOpen((v) => !v)}
              className="rounded-lg border border-[#E7E5E4] p-2 md:hidden"
            >
              {menuOpen ? <X className="h-4 w-4" /> : <Menu className="h-4 w-4" />}
            </button>
          </div>
        </div>

        {menuOpen ? (
          <nav className="border-t border-[#E7E5E4] bg-white px-4 py-3 text-sm font-medium md:hidden">
            <div className="flex flex-col gap-2.5">
              <Link href="/products" onClick={() => setMenuOpen(false)}>Sản phẩm</Link>
              <Link href="/stores" onClick={() => setMenuOpen(false)}>Chi nhánh</Link>
              <Link href="/orders" onClick={() => setMenuOpen(false)}>Đơn của tôi</Link>
              <Link href="/support" onClick={() => setMenuOpen(false)}>Hỗ trợ khách hàng</Link>
            </div>
          </nav>
        ) : null}
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-8 sm:px-6">{children}</main>

      <footer className="border-t border-[#E7E5E4] bg-white">
        <div className="mx-auto grid max-w-7xl gap-6 px-4 py-8 text-sm text-[#57534E] sm:grid-cols-3 sm:px-6">
          <div>
            <p className="font-semibold text-[#1C1917]">Cửa Hàng Trực Tuyến</p>
            <p className="mt-1.5 text-xs leading-relaxed">
              Đặt trước nhanh chóng, thanh toán chuyển khoản ngân hàng minh bạch và nhận hàng thuận tiện tại hệ thống cửa hàng.
            </p>
          </div>
          <div>
            <p className="font-semibold text-[#1C1917]">Hỗ trợ mua sắm</p>
            <ul className="mt-1.5 space-y-1 text-xs">
              <li><Link href="/stores" className="hover:text-[#0F766E]">Giờ mở cửa &amp; địa chỉ chi nhánh</Link></li>
              <li><Link href="/orders" className="hover:text-[#0F766E]">Theo dõi trạng thái đơn hàng</Link></li>
              <li><Link href="/support" className="hover:text-[#0F766E]">Gửi yêu cầu hỗ trợ</Link></li>
            </ul>
          </div>
          <div>
            <p className="font-semibold text-[#1C1917]">Chính sách thanh toán</p>
            <p className="mt-1.5 text-xs leading-relaxed">
              Hỗ trợ thanh toán trả trước qua chuyển khoản ngân hàng bằng mã QR theo phương thức cửa hàng đang áp dụng.
            </p>
          </div>
        </div>
      </footer>
    </div>
  );
}
