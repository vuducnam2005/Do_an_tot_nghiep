"use client";

import { useEffect, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { ArrowRight, Bookmark, Sparkles, Ticket } from "lucide-react";
import { formatVnd } from "@/lib/api";
import { FlowingSilkRibbonCanvas } from "./flowing-silk-ribbon-canvas";

/**
 * Luxury Emerald & Champagne Aurora Showcase Stage for Homepage Voucher Wallet.
 * Layers high-res silk backdrop + seamless animated WebP + 60fps FlowingSilkRibbonCanvas.
 */
export function VoucherAuroraStage({
  title,
  openCount,
  savedCount,
  appliedSavingsVnd,
  testId,
  children,
}: {
  title: string;
  openCount: number;
  savedCount: number;
  appliedSavingsVnd?: number;
  testId?: string;
  children: ReactNode;
}) {
  const stageRef = useRef<HTMLElement | null>(null);
  const [paused, setPaused] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined" || !window.matchMedia) return;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const syncRm = () => setReducedMotion(mq.matches);
    syncRm();
    mq.addEventListener("change", syncRm);
    return () => mq.removeEventListener("change", syncRm);
  }, []);

  useEffect(() => {
    const el = stageRef.current;
    if (!el) return;
    let inView = true;
    const sync = () => setPaused(!inView || document.visibilityState !== "visible");
    const io =
      typeof IntersectionObserver !== "undefined"
        ? new IntersectionObserver(
            (entries) => {
              inView = entries.some((entry) => entry.isIntersecting);
              sync();
            },
            { rootMargin: "80px 0px" },
          )
        : null;
    io?.observe(el);
    document.addEventListener("visibilitychange", sync);
    return () => {
      io?.disconnect();
      document.removeEventListener("visibilitychange", sync);
    };
  }, []);

  return (
    <section
      ref={stageRef}
      data-testid={testId}
      aria-label="Kho Voucher Đặc Quyền"
      className={`relative overflow-hidden rounded-3xl border border-[#22643E]/45 bg-[#072115] p-4 shadow-[0_20px_50px_-15px_rgba(8,38,24,0.48)] sm:p-6 ${
        paused ? "sf-stage-paused" : ""
      }`}
    >
      {/* Layer 1A: High-resolution Silk Emerald & Gold Backdrop */}
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img
        src="/images/banners/voucher-aurora-backdrop.webp"
        alt=""
        aria-hidden="true"
        width={1280}
        height={720}
        loading="lazy"
        decoding="async"
        className="pointer-events-none absolute inset-0 z-0 h-full w-full object-cover opacity-90"
      />

      {/* Layer 1B: Seamless 36-frame Animated Aurora Silk Motion Loop (respects reduced motion) */}
      {!reducedMotion ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img
          src="/images/banners/voucher-aurora-motion.webp"
          alt=""
          aria-hidden="true"
          width={1280}
          height={720}
          loading="lazy"
          decoding="async"
          className="pointer-events-none absolute inset-0 z-[1] h-full w-full object-cover opacity-40 mix-blend-screen"
        />
      ) : null}

      {/* Deep velvet vignette so typography and tickets remain luminous & high-contrast */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 z-[1]"
        style={{
          background:
            "linear-gradient(135deg, rgba(6, 26, 17, 0.86) 0%, rgba(10, 42, 26, 0.58) 52%, rgba(7, 29, 19, 0.82) 100%)",
        }}
      />

      {/* Layer 2: 60fps Flowing Gold-Emerald Silk Light Ribbons & Stardust Canvas */}
      <FlowingSilkRibbonCanvas
        variant="emerald-dark"
        paused={paused || reducedMotion}
        className="z-[2]"
        testId="sf-voucher-sparkle-canvas"
      />

      {/* Subtle inner champagne rim glow */}
      <div
        aria-hidden="true"
        className="pointer-events-none absolute inset-0 z-[3] rounded-3xl ring-1 ring-inset ring-[#FDE68A]/20"
      />

      {/* Foreground Content */}
      <div className="relative z-10 space-y-4">
        {/* Flagship Stage Header */}
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex min-w-0 items-center gap-3">
            {/* Glowing 3D Gold Ticket Emblem inside Frosted Glass Ring */}
            <div className="relative flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-white/12 shadow-[0_0_24px_rgba(253,230,138,0.28)] ring-1 ring-[#FDE68A]/45">
              <Ticket className="h-6 w-6 text-[#FDE68A]" aria-hidden="true" />
              <span
                aria-hidden="true"
                className="sf-star-twinkle absolute -right-1 -top-1 text-[#FEF08A]"
              >
                <svg viewBox="0 0 16 16" className="h-3.5 w-3.5 fill-current">
                  <path d="M8 0L9.7 6.3L16 8L9.7 9.7L8 16L6.3 9.7L0 8L6.3 6.3L8 0Z" />
                </svg>
              </span>
            </div>

            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <span className="inline-flex items-center gap-1 text-[11px] font-bold tracking-[0.06em] text-[#FDE68A]">
                  <Sparkles className="h-3 w-3 shrink-0" aria-hidden="true" />
                  ĐẶC QUYỀN ƯU ĐÃI CHI NHÁNH
                </span>
                <span className="inline-flex items-center whitespace-nowrap rounded-full border border-[#86EFAC]/35 bg-[#15803D]/45 px-2.5 py-0.5 text-[11px] font-bold text-[#DCFCE7] tabular-nums">
                  {openCount} mã đang hiển thị
                </span>
              </div>
              <h2 className="mt-0.5 text-lg font-extrabold leading-tight tracking-tight text-white drop-shadow-[0_2px_10px_rgba(0,0,0,0.45)] sm:text-[22px]">
                {title}
              </h2>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {savedCount > 0 ? (
              <span
                data-testid="sf-voucher-stage-saved-pill"
                className="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border border-[#FDE68A]/50 bg-gradient-to-r from-[#0F5132]/85 to-[#15803D]/80 px-3.5 py-1.5 text-xs font-extrabold text-[#FEF9C3] shadow-[0_0_20px_rgba(253,230,138,0.22)] tabular-nums"
              >
                <span className="soft-breathe-dot h-2 w-2 rounded-full bg-[#FDE68A]" aria-hidden="true" />
                <Bookmark className="h-3.5 w-3.5 fill-[#FDE68A] text-[#FDE68A]" aria-hidden="true" />
                Ví của bạn: Đã lưu {savedCount} mã
              </span>
            ) : null}

            {appliedSavingsVnd && appliedSavingsVnd > 0 ? (
              <span
                data-testid="sf-voucher-savings-pill"
                className="sf-btn-sheen sf-voucher-stamp inline-flex items-center gap-1.5 whitespace-nowrap rounded-full border border-[#FDE68A]/60 bg-gradient-to-r from-[#F59E0B] via-[#EAB308] to-[#D97706] px-3.5 py-1.5 text-xs font-black text-[#0A1F14] shadow-md tabular-nums"
              >
                <Sparkles className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                Bạn tiết kiệm thêm {formatVnd(appliedSavingsVnd)}
              </span>
            ) : null}

            {/* Dedicated CTA to full Voucher Hub (/vouchers) */}
            <Link
              href="/vouchers"
              data-testid="sf-voucher-hub-link"
              className="sf-btn-sheen inline-flex min-h-[36px] items-center gap-1.5 whitespace-nowrap rounded-full border border-[#FDE68A]/65 bg-white/14 px-4 py-1.5 text-xs font-extrabold text-[#FEF9C3] shadow-[0_6px_18px_-8px_rgba(253,230,138,0.45)] transition hover:-translate-y-0.5 hover:bg-white/22 hover:text-white focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#FDE68A]"
            >
              <span>Xem chi tiết Kho Voucher</span>
              <ArrowRight className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            </Link>
          </div>
        </div>

        {/* Ticket Grid Slot */}
        {children}
      </div>
    </section>
  );
}
