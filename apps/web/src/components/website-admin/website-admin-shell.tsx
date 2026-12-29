"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowLeft, ExternalLink, Globe, MapPin, ShieldCheck } from "lucide-react";
import type { AuthUserPublic } from "@/types/auth";
import { resolveSafeStorefrontOrigin } from "./storefront-url";

export function WebsiteAdminShell({
  user,
  storefrontUrl,
  children,
}: {
  user: AuthUserPublic;
  storefrontUrl?: string | null;
  children: ReactNode;
}) {
  const isAllLocations =
    user.role === "admin" || user.location_access_mode === "ALL_LOCATIONS";
  const branchLabel = isAllLocations
    ? "Phạm vi: Toàn chuỗi"
    : user.assigned_locations && user.assigned_locations.length > 0
      ? `Phạm vi: ${user.assigned_locations.map((l) => l.location_name).join(", ")}`
      : "Chưa gán chi nhánh";

  const safeExternalOrigin = resolveSafeStorefrontOrigin(storefrontUrl);

  return (
    <div className="min-h-screen bg-[#F7FAF8] text-[#0E2419]">
      <header className="sticky top-0 z-30 border-b border-[#E3EDE7] bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-[1440px] items-center justify-between gap-2 px-3.5 py-2.5 sm:flex-wrap sm:gap-3 sm:px-6 sm:py-3">
          <div className="flex min-w-0 items-center gap-2.5 sm:gap-3">
            <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-xl bg-[#15803D] text-white sm:h-9 sm:w-9">
              <Globe className="h-4 w-4 sm:h-5 sm:w-5" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <h1 className="truncate text-sm font-extrabold tracking-tight text-[#0E2419] sm:text-base">
                Quản trị trang bán hàng
              </h1>
              <div className="flex flex-wrap items-center gap-1.5 text-[11px] text-[#5D7367] sm:gap-2 sm:text-xs">
                <span className="inline-flex max-w-[170px] items-center gap-1 truncate rounded-full bg-[#E9F7EE] px-2 py-0.5 font-semibold text-[#15803D] sm:max-w-none sm:px-2.5">
                  <MapPin className="h-3 w-3 shrink-0" aria-hidden="true" />
                  <span className="truncate">{branchLabel}</span>
                </span>
                <span className="hidden items-center gap-1 sm:inline-flex">
                  <ShieldCheck className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                  {user.display_name}
                </span>
              </div>
            </div>
          </div>

          <div className="flex shrink-0 items-center gap-1.5 sm:gap-2">
            {safeExternalOrigin ? (
              <a
                href={safeExternalOrigin}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[#15803D]/30 bg-[#E9F7EE] px-2.5 text-xs font-semibold text-[#15803D] transition hover:border-[#15803D] hover:bg-[#15803D] hover:text-white sm:px-3"
              >
                <ExternalLink className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                <span className="hidden sm:inline">Mở cửa hàng</span>
                <span className="sm:hidden">Shop</span>
              </a>
            ) : null}
            <Link
              href="/dashboard"
              className="inline-flex h-9 items-center gap-1.5 rounded-xl border border-[#C7DDD0] bg-white px-2.5 text-xs font-semibold text-[#0E2419] transition hover:bg-[#EFF8F2] sm:px-3"
            >
              <ArrowLeft className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span className="hidden sm:inline">Về trang quản lý bán lẻ</span>
              <span className="sm:hidden">Bán lẻ</span>
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1440px] px-3.5 py-4 sm:px-6 sm:py-5">{children}</main>
    </div>
  );
}
