import type { Metadata } from "next";
import type { ReactNode } from "react";
import "./globals.css";
import { StorefrontProvider } from "@/components/storefront-provider";
import { SiteShell } from "@/components/site-shell";

export const metadata: Metadata = {
  title: "Cửa Hàng Trực Tuyến — Đặt hàng & Nhận nhanh tại chi nhánh",
  description: "Khám phá sản phẩm chính hãng, xem tồn kho thực tế theo chi nhánh và thanh toán trả trước an toàn qua VNPAY.",
};

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="vi">
      <body className="antialiased">
        <StorefrontProvider>
          <SiteShell>{children}</SiteShell>
        </StorefrontProvider>
      </body>
    </html>
  );
}
