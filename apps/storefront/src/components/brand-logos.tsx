"use client";

import { useState } from "react";

interface BrandLogoSpec {
  slug: string;
  label: string;
  accentBg: string;
  accentText: string;
}

const BRAND_LOGO_MAP: Record<string, BrandLogoSpec> = {
  "viet san": { slug: "viet-san", label: "Việt San", accentBg: "#ECFDF3", accentText: "#0B5329" },
  "vinamilk": { slug: "vinamilk", label: "Vinamilk", accentBg: "#EFF6FF", accentText: "#1D4ED8" },
  "locknlock": { slug: "locknlock", label: "LocknLock", accentBg: "#EFF6FF", accentText: "#1E3A8A" },
  "cholimex": { slug: "cholimex", label: "Cholimex", accentBg: "#FEF2F2", accentText: "#B91C1C" },
  "vifon": { slug: "vifon", label: "Vifon", accentBg: "#FEF2F2", accentText: "#B91C1C" },
  "vissan": { slug: "vissan", label: "Vissan", accentBg: "#FEF2F2", accentText: "#991B1B" },
  "acecook": { slug: "acecook", label: "Acecook", accentBg: "#FEF2F2", accentText: "#DC2626" },
  "barona": { slug: "barona", label: "Barona", accentBg: "#FFF7ED", accentText: "#C2410C" },
  "cung dinh": { slug: "cung-dinh", label: "Cung Đình", accentBg: "#FEF2F2", accentText: "#991B1B" },
  "dh foods": { slug: "dh-foods", label: "Dh Foods", accentBg: "#ECFDF3", accentText: "#15803D" },
  "inochi": { slug: "inochi", label: "Inochi", accentBg: "#F0FDF4", accentText: "#166534" },
  "omachi": { slug: "omachi", label: "Omachi", accentBg: "#FEF2F2", accentText: "#B91C1C" },
  "vua gao": { slug: "vua-gao", label: "Vua Gạo", accentBg: "#FEFCE8", accentText: "#854D0E" },
  "lifebuoy": { slug: "lifebuoy", label: "Lifebuoy", accentBg: "#FEF2F2", accentText: "#DC2626" },
  "anchor": { slug: "anchor", label: "Anchor", accentBg: "#EFF6FF", accentText: "#1E40AF" },
  "sunlight": { slug: "sunlight", label: "Sunlight", accentBg: "#FEFCE8", accentText: "#A16207" },
  "cp": { slug: "cp", label: "CP", accentBg: "#FEF2F2", accentText: "#B91C1C" },
  "aquafina": { slug: "aquafina", label: "Aquafina", accentBg: "#EFF6FF", accentText: "#1D4ED8" },
  "vfresh": { slug: "vfresh", label: "Vfresh", accentBg: "#ECFDF3", accentText: "#15803D" },
  "th true milk": { slug: "th-true-milk", label: "TH true MILK", accentBg: "#EFF6FF", accentText: "#1D4ED8" },
  "quaker": { slug: "quaker", label: "Quaker", accentBg: "#EFF6FF", accentText: "#1E3A8A" },
  "loc troi": { slug: "loc-troi", label: "Lộc Trời", accentBg: "#FEFCE8", accentText: "#854D0E" },
  "ha long": { slug: "ha-long", label: "Hạ Long", accentBg: "#EFF6FF", accentText: "#1D4ED8" },
  "thien long": { slug: "thien-long", label: "Thiên Long", accentBg: "#EFF6FF", accentText: "#1D4ED8" },
};

function normalizeBrandKey(name: string): string {
  return name
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/\s+/g, " ")
    .trim();
}

function getInitials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "TH";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0] ?? ""}${parts[1][0] ?? ""}`.toUpperCase();
}

export function getBrandLogoSrc(brandName: string): string | null {
  const key = normalizeBrandKey(brandName);
  const spec = BRAND_LOGO_MAP[key];
  return spec ? `/images/brands/${spec.slug}.webp` : null;
}

export function BrandLogoBadge({ brandName }: { brandName: string }) {
  const key = normalizeBrandKey(brandName);
  const spec = BRAND_LOGO_MAP[key];
  const [imgFailed, setImgFailed] = useState(false);

  if (spec && !imgFailed) {
    return (
      <div
        data-preserve-light="true"
        className="flex h-12 w-full max-w-[136px] items-center justify-center overflow-hidden rounded-xl border border-[#EDF4EF] bg-white px-2.5 py-1.5 transition group-hover:border-[#B7E4C7] dark:border-[#D6E5DC] dark:bg-white"
      >
        <img
          src={`/images/brands/${spec.slug}.webp`}
          alt={`Logo ${brandName}`}
          width={160}
          height={80}
          loading="lazy"
          decoding="async"
          onError={() => setImgFailed(true)}
          className="h-full w-full select-none object-contain"
        />
      </div>
    );
  }

  return (
    <div
      className="flex h-12 w-12 items-center justify-center rounded-xl border border-[#DCECE2] text-sm font-extrabold tracking-tight"
      style={{
        backgroundColor: spec?.accentBg ?? "#E9F7EE",
        color: spec?.accentText ?? "#0B5329",
      }}
      aria-hidden="true"
    >
      {getInitials(brandName)}
    </div>
  );
}
