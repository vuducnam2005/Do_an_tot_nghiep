import type { Metadata, Viewport } from "next";
import { Be_Vietnam_Pro, Charm, JetBrains_Mono } from "next/font/google";
import type { ReactNode } from "react";
import "./globals.css";
import "./tet-3d.css";
import { StorefrontProvider } from "@/components/storefront-provider";
import { CelebrationFireworksProvider } from "@/components/celebration-fireworks-provider";
import { CartMotionProvider } from "@/components/cart-motion-provider";
import { SiteShell } from "@/components/site-shell";

const beVietnamPro = Be_Vietnam_Pro({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600", "700", "800"],
  variable: "--font-be-vietnam-pro",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin", "vietnamese"],
  weight: ["400", "500", "600"],
  variable: "--font-jetbrains-mono",
  display: "swap",
  preload: false,
});

/** Brush lettering for the Tet greetings, lanterns and lucky envelopes. */
const charm = Charm({
  subsets: ["latin", "vietnamese"],
  weight: "700",
  variable: "--font-charm",
  display: "swap",
  preload: false,
});

export const viewport: Viewport = {
  colorScheme: "light",
  themeColor: "#ffffff",
  width: "device-width",
  initialScale: 1,
};

export const metadata: Metadata = {
  title: "Cửa Hàng Trực Tuyến — Mua sắm dễ dàng, đủ đầy mỗi ngày",
  description:
    "Mua sắm thực phẩm khô, sữa, đồ uống, gia vị và đồ dùng gia đình với giá rõ ràng, tồn khả dụng theo từng chi nhánh và thanh toán minh bạch.",
};

const THEME_INIT_SCRIPT = `(function(){try{var r=document.documentElement;r.classList.remove('dark');r.style.colorScheme='light';r.dataset.themePref='light';}catch(e){}})();`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html
      lang="vi"
      suppressHydrationWarning
      className={`${beVietnamPro.variable} ${jetbrainsMono.variable} ${charm.variable}`}
    >
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
      </head>
      <body className="overflow-x-clip bg-[var(--sf-canvas)] font-sans text-[var(--sf-ink)] antialiased">
        <StorefrontProvider>
          <CelebrationFireworksProvider>
            <CartMotionProvider>
              <SiteShell>{children}</SiteShell>
            </CartMotionProvider>
          </CelebrationFireworksProvider>
        </StorefrontProvider>
      </body>
    </html>
  );
}
