"use client";

import { useState, type ReactNode } from "react";
import Link from "next/link";
import { ChevronDown, ChevronRight, ClipboardList, Package } from "lucide-react";
import { formatVnd, photoPlaceholderLabel, storefrontMediaUrl, type PhotoStatus } from "@/lib/api";
import { describeSoldPack } from "@/lib/pack-spec";
import { buildProductSpecRows } from "@/lib/product-specs";

export interface OrderProductLineCardProps {
  productName: string;
  sku: string;
  productCode?: string | null;
  slug?: string | null;
  imageUrl?: string | null;
  photoStatus?: PhotoStatus;
  category?: string | null;
  brandName?: string | null;
  packSpec?: string | null;
  variantName?: string | null;
  unitLabel?: string | null;
  specifications?: Record<string, string> | null;
  quantity: number;
  /** Server wording for what is bought, e.g. "2 thùng 24 chai". */
  quantityLabel?: string | null;
  /** The same amount in single units, e.g. "48 chai". */
  baseQuantityLabel?: string | null;
  priceMissing?: boolean;
  unitPriceVnd?: number | null;
  originalUnitPriceVnd?: number | null;
  promoDiscountPct?: number | null;
  lineTotalVnd: number;
  originalLineTotalVnd?: number | null;
  tone?: "default" | "warning" | "danger";
  selected?: boolean;
  showQuantityOverlay?: boolean;
  leadingSlot?: ReactNode;
  badgeSlot?: ReactNode;
  footerSlot?: ReactNode;
  testId?: string;
}

export function OrderProductLineCard({
  productName,
  sku,
  productCode,
  slug,
  imageUrl,
  photoStatus,
  category,
  brandName,
  packSpec,
  variantName,
  unitLabel,
  specifications,
  quantity,
  quantityLabel,
  baseQuantityLabel,
  priceMissing = false,
  unitPriceVnd,
  originalUnitPriceVnd,
  promoDiscountPct,
  lineTotalVnd,
  originalLineTotalVnd,
  tone = "default",
  selected,
  showQuantityOverlay = true,
  leadingSlot,
  badgeSlot,
  footerSlot,
  testId,
}: OrderProductLineCardProps) {
  const [mobileSpecsOpen, setMobileSpecsOpen] = useState(false);
  const resolvedImg = storefrontMediaUrl(imageUrl);
  const productHref = slug ? `/products/${encodeURIComponent(slug)}` : null;
  const soldPack = describeSoldPack({ productName, packSpec, unit: unitLabel, variantName });
  const packDisplay = soldPack.display;
  const quantityText = [
    quantityLabel || [quantity, unitLabel?.toLowerCase()].filter(Boolean).join(" "),
    quantity > 1 && baseQuantityLabel ? `(${baseQuantityLabel})` : "",
  ]
    .filter(Boolean)
    .join(" ");
  const lineTotalText = priceMissing ? "Chưa có giá bán" : formatVnd(lineTotalVnd);
  const specRows = buildProductSpecRows({
    productName,
    specifications,
    brandName,
    packSpec: soldPack.packSpec,
    fallbackPackLabel: packDisplay.badgeLabel,
    unitLabel,
    fallbackUnitLabel: packDisplay.priceUnitLabel,
    category,
    variantName: soldPack.variantName,
    productCode,
    sku,
    includeCode: false,
    maxItems: 6,
  });

  const hasUnitPromo =
    typeof unitPriceVnd === "number" &&
    typeof originalUnitPriceVnd === "number" &&
    originalUnitPriceVnd > unitPriceVnd;
  const computedOriginalLine =
    typeof originalLineTotalVnd === "number" && originalLineTotalVnd > lineTotalVnd
      ? originalLineTotalVnd
      : hasUnitPromo && typeof originalUnitPriceVnd === "number"
        ? originalUnitPriceVnd * quantity
        : null;
  const hasRealPromo = Boolean(computedOriginalLine && computedOriginalLine > lineTotalVnd);
  const roundedPromoPct =
    typeof promoDiscountPct === "number" && promoDiscountPct > 0
      ? Math.round(promoDiscountPct)
      : hasUnitPromo && originalUnitPriceVnd && unitPriceVnd
        ? Math.round(((originalUnitPriceVnd - unitPriceVnd) / originalUnitPriceVnd) * 100)
        : 0;
  const savedAmount = computedOriginalLine ? Math.max(0, computedOriginalLine - lineTotalVnd) : 0;
  const displayCode = (productCode || sku || "").trim();

  const containerToneClass =
    tone === "danger"
      ? "border-[#FECACA] bg-[#FEF2F2]/30"
      : tone === "warning"
        ? "border-[#FDE68A] bg-white"
        : selected === true
          ? "border-[#86EFAC] bg-[#FAFEFB] hover:border-[#15803D]"
          : selected === false
            ? "border-[#E3EDE7] bg-white/80 opacity-85 hover:border-[#C7DDD0]"
            : "border-[#DCECE2] bg-white hover:border-[#B7E4C7]";

  const imageStage = (
    <div className="product-media-stage relative flex h-24 w-24 shrink-0 items-center justify-center overflow-hidden rounded-2xl border border-[#DCECE2] bg-white p-2 sm:h-28 sm:w-28 md:h-[140px] md:w-[140px] md:p-2.5">
      {resolvedImg ? (
        <img
          src={resolvedImg}
          alt={productName}
          width={140}
          height={140}
          loading="lazy"
          decoding="async"
          className="h-full w-full object-contain transition duration-300 group-hover/item:scale-[1.04]"
        />
      ) : (
        <div className="flex flex-col items-center justify-center gap-1 text-center text-[#5D7367]">
          <Package className="h-7 w-7 text-[#C7DDD0]" aria-hidden="true" />
          <span className="text-[10.5px] font-medium leading-tight">{photoPlaceholderLabel(photoStatus)}</span>
        </div>
      )}
      {hasRealPromo && roundedPromoPct > 0 ? (
        <span
          data-preserve-light="true"
          className="pointer-events-none absolute left-1.5 top-1.5 inline-flex items-center rounded-md bg-[#DC2626] px-1.5 py-0.5 text-[10px] font-extrabold text-white shadow-xs tabular-nums"
        >
          -{roundedPromoPct}%
        </span>
      ) : null}
      {showQuantityOverlay ? (
        <span
          data-preserve-light="true"
          className="pointer-events-none absolute bottom-1.5 right-1.5 inline-flex items-center rounded-lg bg-[#0E2419]/90 px-2 py-0.5 text-[11px] font-bold text-white shadow-xs tabular-nums"
        >
          ×{quantity}
        </span>
      ) : null}
    </div>
  );

  return (
    <article
      data-testid={testId}
      className={`group/item rounded-2xl border p-3.5 shadow-[0_1px_3px_rgba(14,36,25,0.04)] transition sm:p-4 ${containerToneClass}`}
    >
      <div className="flex flex-col gap-3.5 sm:flex-row sm:items-start sm:gap-4">
        {/* Left: Optional selection checkbox + Framed product packshot pedestal */}
        <div className="flex items-start gap-2.5 sm:shrink-0 sm:gap-3">
          {leadingSlot ? <div className="shrink-0 pt-1">{leadingSlot}</div> : null}
          {productHref ? (
            <Link
              href={productHref}
              prefetch={false}
              aria-label={`Xem chi tiết ${productName}`}
              className="block rounded-2xl focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
            >
              {imageStage}
            </Link>
          ) : (
            imageStage
          )}

          {/* Mobile-only header beside thumbnail so mobile uses vertical space efficiently */}
          <div className="min-w-0 flex-1 space-y-1 sm:hidden">
            {productHref ? (
              <Link
                href={productHref}
                prefetch={false}
                className="line-clamp-2 text-sm font-bold leading-snug text-[#0E2419] hover:text-[#15803D]"
              >
                {productName}
              </Link>
            ) : (
              <p className="line-clamp-2 text-sm font-bold leading-snug text-[#0E2419]">{productName}</p>
            )}
            <div className="flex flex-wrap items-baseline gap-x-2 gap-y-0.5 pt-0.5">
              <span className="text-base font-extrabold tabular-nums text-[#0B5329]">
                {lineTotalText}
              </span>
              {hasRealPromo && computedOriginalLine ? (
                <span className="text-xs text-[#8BA396] line-through tabular-nums">
                  {formatVnd(computedOriginalLine)}
                </span>
              ) : null}
            </div>
            <p className="flex flex-wrap items-center gap-x-1.5 text-[11.5px] text-[#5D7367] tabular-nums">
              {typeof unitPriceVnd === "number" && !priceMissing ? (
                <span>
                  Đơn giá: <strong className="font-semibold text-[#3E5649]">{formatVnd(unitPriceVnd)}</strong>
                  {packDisplay.priceUnitLabel ? ` / ${packDisplay.priceUnitLabel}` : ""} ·
                </span>
              ) : null}
              <span className="font-semibold text-[#3E5649]">{quantityText}</span>
            </p>
            {badgeSlot ? <div className="pt-0.5">{badgeSlot}</div> : null}
          </div>
        </div>

        {/* Right: Title, Price & Dedicated Product Specs Panel */}
        <div className="min-w-0 flex-1 space-y-3">
          {/* Desktop header row */}
          <div className="hidden items-start justify-between gap-3 sm:flex">
            <div className="min-w-0 flex-1 space-y-1">
              <div className="flex flex-wrap items-center gap-1.5">
                {displayCode ? (
                  <span className="rounded-md border border-[#E3EDE7] bg-[#F4FAF6] px-1.5 py-0.5 font-mono text-[10.5px] font-medium text-[#5D7367]">
                    {displayCode}
                  </span>
                ) : null}
                {packDisplay.badgeLabel ? (
                  <span
                    className={`inline-flex items-center rounded-md border px-1.5 py-0.5 text-[11px] font-semibold ${
                      packDisplay.isMultiPack
                        ? "border-[#B7E4C7] bg-[#E9F7EE] text-[#0B5329]"
                        : "border-[#E3EDE7] bg-[#F4FAF6] text-[#3E5649]"
                    }`}
                  >
                    {packDisplay.badgeLabel}
                  </span>
                ) : null}
                {badgeSlot}
              </div>

              {productHref ? (
                <Link
                  href={productHref}
                  prefetch={false}
                  className="line-clamp-2 text-[15px] font-bold leading-snug text-[#0E2419] transition hover:text-[#15803D]"
                >
                  {productName}
                </Link>
              ) : (
                <p className="line-clamp-2 text-[15px] font-bold leading-snug text-[#0E2419]">
                  {productName}
                </p>
              )}

              <div className="flex flex-wrap items-center gap-1.5 text-xs text-[#5D7367] tabular-nums">
                {typeof unitPriceVnd === "number" && !priceMissing ? (
                  <>
                    <span>Đơn giá:</span>
                    <span className="font-bold text-[#0E2419]">{formatVnd(unitPriceVnd)}</span>
                    {hasUnitPromo && originalUnitPriceVnd ? (
                      <span className="text-[11px] text-[#8BA396] line-through">
                        {formatVnd(originalUnitPriceVnd)}
                      </span>
                    ) : null}
                    {packDisplay.priceUnitLabel ? <span>/ {packDisplay.priceUnitLabel}</span> : null}
                    <span className="text-[#C7DDD0]">•</span>
                  </>
                ) : null}
                <span className="font-semibold text-[#3E5649]">Số lượng: {quantityText}</span>
              </div>
            </div>

            <div className="shrink-0 text-right">
              <p className="text-base font-extrabold tabular-nums text-[#0B5329]">
                {lineTotalText}
              </p>
              {hasRealPromo && computedOriginalLine ? (
                <p className="text-xs text-[#8BA396] line-through tabular-nums">
                  {formatVnd(computedOriginalLine)}
                </p>
              ) : null}
              {savedAmount > 0 ? (
                <p className="mt-0.5 inline-flex items-center rounded-full bg-[#E9F7EE] px-2 py-0.5 text-[10.5px] font-semibold text-[#15803D] tabular-nums">
                  Tiết kiệm {formatVnd(savedAmount)}
                </p>
              ) : null}
            </div>
          </div>

          {/* Dedicated Product Specifications Box (ô thông số sản phẩm bên cạnh ảnh — thu gọn mặc định trên điện thoại <640px) */}
          {specRows.length > 0 ? (
            <div
              data-testid="product-specs-box"
              className="rounded-xl border border-[#DCECE2] bg-[#F4FAF6] px-3 py-2 sm:px-3.5 sm:py-2.5"
            >
              <div className="flex items-center justify-between gap-2 sm:mb-2 sm:border-b sm:border-[#DCECE2] sm:pb-1.5">
                <button
                  type="button"
                  aria-expanded={mobileSpecsOpen}
                  onClick={() => setMobileSpecsOpen((v) => !v)}
                  className="inline-flex min-h-[28px] flex-1 items-center justify-between gap-1.5 text-left text-[11.5px] font-bold text-[#0B5329] sm:hidden"
                >
                  <span className="inline-flex items-center gap-1.5">
                    <ClipboardList className="h-3.5 w-3.5 shrink-0 text-[#15803D]" aria-hidden="true" />
                    Thông số sản phẩm ({specRows.length})
                  </span>
                  <ChevronDown
                    className={`h-3.5 w-3.5 shrink-0 text-[#15803D] transition-transform ${
                      mobileSpecsOpen ? "rotate-180" : ""
                    }`}
                    aria-hidden="true"
                  />
                </button>
                <span className="hidden items-center gap-1.5 text-[11.5px] font-bold text-[#0B5329] sm:inline-flex">
                  <ClipboardList className="h-3.5 w-3.5 shrink-0 text-[#15803D]" aria-hidden="true" />
                  Thông số sản phẩm
                </span>
                {productHref ? (
                  <Link
                    href={productHref}
                    prefetch={false}
                    className="hidden items-center gap-0.5 text-[11px] font-semibold text-[#15803D] hover:underline sm:inline-flex"
                  >
                    Xem chi tiết
                    <ChevronRight className="h-3 w-3" aria-hidden="true" />
                  </Link>
                ) : null}
              </div>
              <dl
                className={`${
                  mobileSpecsOpen ? "mt-2 grid border-t border-[#DCECE2] pt-2" : "hidden"
                } grid-cols-1 gap-x-6 gap-y-1.5 sm:mt-0 sm:grid sm:grid-cols-2 sm:border-t-0 sm:pt-0`}
              >
                {specRows.map((row) => (
                  <div
                    key={row.label}
                    className="flex min-w-0 items-baseline justify-between gap-2 text-xs"
                  >
                    <dt className="shrink-0 text-[#5D7367]">{row.label}</dt>
                    <dd
                      title={row.value}
                      className={`min-w-0 truncate text-right font-semibold text-[#0E2419] ${
                        row.mono ? "font-mono text-[11px]" : ""
                      }`}
                    >
                      {row.value}
                    </dd>
                  </div>
                ))}
              </dl>
            </div>
          ) : null}

          {/* Page-specific Footer Slot (stock status / qty controls / review action) */}
          {footerSlot ? (
            <div className="border-t border-[#EEF5F0] pt-2.5">{footerSlot}</div>
          ) : null}
        </div>
      </div>
    </article>
  );
}
