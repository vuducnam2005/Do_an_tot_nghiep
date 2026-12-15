"use client";

import type { ReactNode } from "react";
import Link from "next/link";
import { ArrowLeft, Globe, MapPin, ShieldCheck } from "lucide-react";
import type { AuthUserPublic } from "@/types/auth";

export function WebsiteAdminShell({
  user,
  children,
}: {
  user: AuthUserPublic;
  children: ReactNode;
}) {
  const isAllLocations =
    user.role === "admin" || user.location_access_mode === "ALL_LOCATIONS";
  const branchLabel = isAllLocations
    ? "Phạm vi: Toàn chuỗi"
    : user.assigned_locations && user.assigned_locations.length > 0
      ? `Phạm vi: ${user.assigned_locations.map((l) => l.location_name).join(", ")}`
      : "Chưa gán chi nhánh";

  return (
    <div className="min-h-screen bg-[#F9F8F6] text-[#1C1917]">
      <header className="sticky top-0 z-30 border-b border-[#E7E5E4] bg-white/95 backdrop-blur">
        <div className="mx-auto flex max-w-[1440px] flex-wrap items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-[#0F766E] text-white">
              <Globe className="h-5 w-5" aria-hidden="true" />
            </div>
            <div className="min-w-0">
              <h1 className="truncate text-base font-semibold tracking-tight text-[#1C1917]">
                Quản lý website bán hàng
              </h1>
              <div className="flex flex-wrap items-center gap-2 text-xs text-[#57534E]">
                <span className="inline-flex items-center gap-1">
                  <MapPin className="h-3.5 w-3.5 text-[#0F766E]" aria-hidden="true" />
                  {branchLabel}
                </span>
                <span aria-hidden="true">·</span>
                <span className="inline-flex items-center gap-1">
                  <ShieldCheck className="h-3.5 w-3.5 text-[#0F766E]" aria-hidden="true" />
                  {user.display_name}
                </span>
              </div>
            </div>
          </div>

          <div className="flex items-center gap-2">
            <Link
              href="/dashboard"
              className="inline-flex items-center gap-1.5 rounded-lg border border-[#D6D3D1] bg-white px-3 py-1.5 text-xs font-medium text-[#1C1917] transition-colors hover:bg-[#F5F5F4] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#0F766E]"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              Về bảng điều khiển Retail
            </Link>
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-[1440px] px-4 py-6 sm:px-6">{children}</main>
    </div>
  );
}
