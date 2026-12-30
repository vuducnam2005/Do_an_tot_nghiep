"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import Link from "next/link";
import {
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  Clock,
  Flame,
  Loader2,
  Package,
  Percent,
  RefreshCw,
  Search,
  Sparkles,
  Tag,
  Ticket,
} from "lucide-react";
import {
  formatVnd,
  sfFetch,
  storefrontMediaUrl,
  type ProductCardItem,
  type SaleCatalogResponse,
} from "@/lib/api";
import { RevealGrid, type ShelfMemory } from "@/components/reveal-grid";
import { useStorefront } from "@/components/storefront-provider";
import { ExpiryDealsShelf } from "@/components/expiry-deals-shelf";
import { FlowingSilkRibbonCanvas } from "@/components/flowing-silk-ribbon-canvas";
import { ProductCard } from "@/components/product-card";
import { Breadcrumbs } from "@/components/breadcrumbs";

const SALE_INITIAL_LIMIT = 48;
const SALE_LOAD_MORE_STEP = 24;

function computeRemaining(iso: string) {
  const diff = new Date(iso).getTime() - Date.now();
  if (!Number.isFinite(diff) || diff <= 0) {
    return { expired: true, days: 0, hh: "00", mm: "00", ss: "00" };
  }
  const totalSec = Math.floor(diff / 1000);
  const days = Math.floor(totalSec / 86400);
  const hrs = Math.floor((totalSec % 86400) / 3600);
  const mins = Math.floor((totalSec % 3600) / 60);
  const secs = totalSec % 60;
  return {
    expired: false,
    days,
    hh: String(hrs).padStart(2, "0"),
    mm: String(mins).padStart(2, "0"),
    ss: String(secs).padStart(2, "0"),
  };
}

function CountdownTile({ value, unit }: { value: string; unit: string }) {
  return (
    <div className="flex flex-col items-center">
      <div className="relative flex h-11 min-w-[46px] items-center justify-center overflow-hidden rounded-xl border border-[#F5D076]/35 bg-[#04170F]/80 px-2.5 shadow-[inset_0_1px_0_rgba(254,240,138,0.2),0_8px_18px_-10px_rgba(0,0,0,0.6)]">
        <span
          aria-hidden="true"
          className="pointer-events-none absolute inset-x-0 top-1/2 h-px bg-white/10"
        />
        <span className="relative z-10 font-mono text-[17px] font-extrabold tracking-tight text-[#FEF08A] tabular-nums sm:text-[19px]">
          {value}
        </span>
      </div>
      <span className="mt-1 text-[10px] font-medium tracking-wide text-[#A7D7BE]">{unit}</span>
    </div>
  );
}

function SaleHeroCountdown({ endsAt }: { endsAt: string }) {
  const [rem, setRem] = useState(() => computeRemaining(endsAt));

  useEffect(() => {
    const id = window.setInterval(() => {
      const next = computeRemaining(endsAt);
      setRem(next);
      if (next.expired) window.clearInterval(id);
    }, 1000);
    return () => window.clearInterval(id);
  }, [endsAt]);

  if (rem.expired) {
    return (
      <span className="inline-flex items-center rounded-xl border border-white/18 bg-white/10 px-3 py-1.5 text-xs font-semibold text-white/85">
        Đã kết thúc
      </span>
    );
  }

  return (
    <div
      className="inline-flex items-start gap-1.5 sm:gap-2"
      aria-label="Đếm ngược thời gian kết thúc ưu đãi"
      data-testid="sf-sale-hero-countdown"
    >
      {rem.days > 0 ? (
        <>
          <CountdownTile value={String(rem.days).padStart(2, "0")} unit="Ngày" />
          <span className="mt-2.5 font-mono text-sm font-bold text-[#F5D076]/70" aria-hidden="true">
            :
          </span>
        </>
      ) : null}
      <CountdownTile value={rem.hh} unit="Giờ" />
      <span className="sf-colon-blink mt-2.5 font-mono text-sm font-bold text-[#F5D076]/70" aria-hidden="true">
        :
      </span>
      <CountdownTile value={rem.mm} unit="Phút" />
      <span className="sf-colon-blink mt-2.5 font-mono text-sm font-bold text-[#F5D076]/70" aria-hidden="true">
        :
      </span>
      <CountdownTile value={rem.ss} unit="Giây" />
    </div>
  );
}

const PRICE_RANGES: { label: string; min: number | null; max: number | null }[] = [
  { label: "Mọi mức giá", min: null, max: null },
  { label: "Dưới 50.000 ₫", min: 0, max: 50_000 },
  { label: "50.000 – 150.000 ₫", min: 50_000, max: 150_000 },
  { label: "Trên 150.000 ₫", min: 150_000, max: null },
];

function mergeUniqueSale(existing: ProductCardItem[], incoming: ProductCardItem[]): ProductCardItem[] {
  const seen = new Set(existing.map((it) => it.product_id));
  const merged = [...existing];
  for (const item of incoming) {
    if (!seen.has(item.product_id)) {
      seen.add(item.product_id);
      merged.push(item);
    }
  }
  return merged;
}

export default function SalePage() {
  const { selectedLocationId, locationReady, catalogLiveTick, voucherRefreshTick } = useStorefront();

  const [meta, setMeta] = useState<Omit<SaleCatalogResponse, "items"> | null>(null);
  const [items, setItems] = useState<ProductCardItem[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [nextOffset, setNextOffset] = useState<number | null>(null);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<string | null>(null);
  const [loadingMore, setLoadingMore] = useState(false);
  const [loadMoreError, setLoadMoreError] = useState<string | null>(null);

  const saleAbortRef = useRef<AbortController | null>(null);
  const loadMoreAbortRef = useRef<AbortController | null>(null);
  const loadingMoreRef = useRef(false);
  const seqRef = useRef(0);
  const sentinelRef = useRef<HTMLDivElement | null>(null);
  const resultsAnchorRef = useRef<HTMLDivElement | null>(null);
  /** The grid is taken down while a new list loads, so the page remembers what it last showed. */
  const shelfMemoryRef = useRef<ShelfMemory | null>(null);

  const [qInput, setQInput] = useState("");
  const [q, setQ] = useState("");
  const [category, setCategory] = useState("");
  const [campaignCode, setCampaignCode] = useState("");
  const [minDiscountPct, setMinDiscountPct] = useState<number | null>(null);
  const [priceRangeIdx, setPriceRangeIdx] = useState(0);
  const [inStockOnly, setInStockOnly] = useState(false);
  const [sortBy, setSortBy] = useState<
    "biggest_discount" | "newest" | "price_asc" | "price_desc" | "best_selling"
  >("biggest_discount");

  useEffect(() => {
    const t = window.setTimeout(() => {
      setQ(qInput.trim());
    }, 180);
    return () => window.clearTimeout(t);
  }, [qInput]);

  const buildQuery = useCallback(
    (offset: number, pageSize: number) => {
      const pr = PRICE_RANGES[priceRangeIdx] ?? PRICE_RANGES[0];
      const qs = new URLSearchParams({
        sort_by: sortBy,
        offset: String(offset),
        page_size: String(pageSize),
      });
      if (q) qs.set("q", q);
      if (category) qs.set("category", category);
      if (campaignCode) qs.set("campaign_code", campaignCode);
      if (minDiscountPct) qs.set("min_discount_pct", String(minDiscountPct));
      if (pr.min !== null) qs.set("price_min", String(pr.min));
      if (pr.max !== null) qs.set("price_max", String(pr.max));
      if (inStockOnly) qs.set("in_stock_only", "true");
      if (selectedLocationId) qs.set("location_id", selectedLocationId);
      return qs;
    },
    [q, category, campaignCode, minDiscountPct, priceRangeIdx, inStockOnly, sortBy, selectedLocationId],
  );

  const loadSaleInitial = useCallback(
    async (options?: { silent?: boolean }) => {
      if (!locationReady) return;
      if (saleAbortRef.current) saleAbortRef.current.abort();
      if (loadMoreAbortRef.current) loadMoreAbortRef.current.abort();
      loadingMoreRef.current = false;

      const seq = ++seqRef.current;
      const ctrl = new AbortController();
      saleAbortRef.current = ctrl;

      if (!options?.silent) {
        setStatus("loading");
        setError(null);
      }
      setLoadMoreError(null);
      setLoadingMore(false);

      try {
        const res = await sfFetch<SaleCatalogResponse>(
          `sale?${buildQuery(0, SALE_INITIAL_LIMIT).toString()}`,
          {
            signal: ctrl.signal,
          },
        );
        if (ctrl.signal.aborted || seqRef.current !== seq) return;
        const { items: resItems, ...rest } = res;
        setMeta(rest);
        setItems(resItems);
        const more = typeof res.has_more === "boolean" ? res.has_more : resItems.length < res.total;
        setHasMore(more);
        setNextOffset(more ? (res.next_offset ?? resItems.length) : null);
        setStatus("ready");
      } catch (e) {
        if (ctrl.signal.aborted || seqRef.current !== seq) return;
        if (e instanceof DOMException && e.name === "AbortError") return;
        if (!options?.silent) {
          setError(e instanceof Error ? e.message : "Không thể tải danh sách sản phẩm giảm giá.");
          setStatus("error");
        }
      }
    },
    [locationReady, buildQuery],
  );

  useEffect(() => {
    if (!locationReady || (catalogLiveTick === 0 && voucherRefreshTick === 0)) return;
    const timer = window.setTimeout(() => {
      void loadSaleInitial({ silent: true });
    }, 0);
    return () => window.clearTimeout(timer);
  }, [catalogLiveTick, voucherRefreshTick, locationReady, loadSaleInitial]);

  useEffect(() => {
    if (!locationReady) return;
    const timer = window.setTimeout(() => {
      void loadSaleInitial();
    }, 0);
    return () => {
      window.clearTimeout(timer);
      if (saleAbortRef.current) saleAbortRef.current.abort();
      if (loadMoreAbortRef.current) loadMoreAbortRef.current.abort();
    };
  }, [locationReady, loadSaleInitial]);

  const loadMoreSale = useCallback(async () => {
    if (!locationReady || status !== "ready" || !hasMore || nextOffset === null || loadingMoreRef.current) return;
    const seq = seqRef.current;
    loadingMoreRef.current = true;
    setLoadingMore(true);
    setLoadMoreError(null);

    if (loadMoreAbortRef.current) loadMoreAbortRef.current.abort();
    const ctrl = new AbortController();
    loadMoreAbortRef.current = ctrl;

    try {
      const res = await sfFetch<SaleCatalogResponse>(
        `sale?${buildQuery(nextOffset, SALE_LOAD_MORE_STEP).toString()}`,
        { signal: ctrl.signal },
      );
      if (ctrl.signal.aborted || seqRef.current !== seq) return;
      setItems((prev) => mergeUniqueSale(prev, res.items));
      const advanced = nextOffset + res.items.length;
      const more =
        typeof res.has_more === "boolean"
          ? res.has_more && res.items.length > 0
          : advanced < res.total && res.items.length > 0;
      setHasMore(more);
      setNextOffset(more ? (res.next_offset ?? advanced) : null);
    } catch (e) {
      if (ctrl.signal.aborted || seqRef.current !== seq) return;
      if (e instanceof DOMException && e.name === "AbortError") return;
      setLoadMoreError(e instanceof Error ? e.message : "Không thể tải thêm sản phẩm giảm giá.");
    } finally {
      if (seqRef.current === seq) {
        loadingMoreRef.current = false;
        setLoadingMore(false);
      }
    }
  }, [locationReady, status, hasMore, nextOffset, buildQuery]);

  useEffect(() => {
    const el = sentinelRef.current;
    if (!el || status !== "ready" || !hasMore || loadMoreError) return;
    if (typeof IntersectionObserver === "undefined") return;
    const obs = new IntersectionObserver(
      (entries) => {
        if (entries.some((e) => e.isIntersecting)) void loadMoreSale();
      },
      { rootMargin: "360px 0px" },
    );
    obs.observe(el);
    return () => obs.disconnect();
  }, [status, hasMore, loadMoreError, loadMoreSale]);

  const activeCampObj = meta?.active_campaigns.find((c) => c.campaign_code === campaignCode) ?? null;
  const total = meta?.total ?? 0;
  const remaining = Math.max(0, total - items.length);
  const spotlightCards = (meta?.ending_soon_items?.length ? meta.ending_soon_items : items).slice(0, 3);
  const gridClass =
    "grid grid-cols-2 gap-2.5 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5 2xl:grid-cols-6 sm:gap-3";

  return (
    <div className="space-y-6">
      <Breadcrumbs items={[{ label: "Ưu đãi & khuyến mãi" }]} />

      {/* Flagship Editorial Botanical Emerald & 24K Champagne Gold Hero Banner */}
      <section
        data-testid="sf-sale-hero"
        aria-label="Chương trình khuyến mãi đang áp dụng"
        className="relative overflow-hidden rounded-2xl border border-[#1E5638]/60 bg-[#051F14] p-4 text-white shadow-[0_24px_58px_-18px_rgba(4,28,17,0.62)] sm:rounded-3xl sm:p-7 lg:p-8"
      >
        {/* Sculpted Deep Botanical Emerald Background (zero muddy green-to-red blend) */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-0"
          style={{
            background:
              "radial-gradient(ellipse 85% 90% at 15% 18%, rgba(16, 118, 66, 0.42) 0%, transparent 62%), radial-gradient(ellipse 65% 80% at 88% 76%, rgba(200, 138, 30, 0.22) 0%, transparent 60%), linear-gradient(135deg, #041A10 0%, #09321F 48%, #072618 100%)",
          }}
        />

        {/* Delicate Architectural Grid Hairlines on Right Corner */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-[1] opacity-[0.16]"
          style={{
            backgroundImage:
              "radial-gradient(circle, rgba(245, 208, 118, 0.55) 1px, transparent 1px)",
            backgroundSize: "22px 22px",
            maskImage: "radial-gradient(ellipse 60% 70% at 82% 28%, black 15%, transparent 72%)",
            WebkitMaskImage: "radial-gradient(ellipse 60% 70% at 82% 28%, black 15%, transparent 72%)",
          }}
        />

        {/* Live 60fps Volumetric Gold-Emerald Silk Aurora & Interactive Light Canvas */}
        <FlowingSilkRibbonCanvas
          variant="emerald-dark"
          className="z-[2]"
          testId="sf-sale-silk-canvas"
        />

        {/* Crisp 1px Champagne Rim Highlight */}
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 z-[3] rounded-3xl ring-1 ring-inset ring-[#F5D076]/22"
        />

        <div className="relative z-10 grid items-center gap-4 sm:gap-6 lg:grid-cols-12 lg:gap-8">
          {/* Left Editorial Column */}
          <div className="space-y-3 sm:space-y-4 lg:col-span-7">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-2 rounded-full border border-[#86EFAC]/30 bg-[#0A3520]/80 px-2.5 py-0.5 text-[11px] font-semibold text-[#D1FAE5] sm:px-3 sm:py-1 sm:text-[11.5px]">
                <span className="soft-breathe-dot h-2 w-2 rounded-full bg-[#34D399]" aria-hidden="true" />
                <span>Ưu đãi chính hãng hôm nay</span>
              </span>
              {meta && meta.max_discount_pct > 0 ? (
                <span className="inline-flex items-center gap-1 rounded-full bg-gradient-to-r from-[#FDE68A] via-[#F5D076] to-[#E5B84F] px-2.5 py-0.5 text-[11px] font-extrabold text-[#0B2317] shadow-[0_6px_18px_-6px_rgba(245,208,118,0.65)] tabular-nums sm:px-3 sm:py-1 sm:text-[11.5px]">
                  <Percent className="h-3.5 w-3.5" aria-hidden="true" />
                  <span>Giảm đến {meta.max_discount_pct}%</span>
                </span>
              ) : null}
            </div>

            <div className="space-y-1.5 sm:space-y-2">
              <h1 className="text-xl font-extrabold leading-[1.18] tracking-[-0.02em] text-balance text-white drop-shadow-[0_2px_12px_rgba(0,0,0,0.35)] sm:text-4xl lg:text-[40px]">
                {activeCampObj ? activeCampObj.campaign_name : "Siêu Ưu Đãi Hàng Thiết Yếu Mỗi Ngày"}
              </h1>
              <p className="hidden max-w-xl text-xs leading-relaxed text-[#CDE6D9] sm:block sm:text-sm">
                {activeCampObj?.sale_banner_subtitle ||
                  activeCampObj?.description ||
                  "Giá gốc niêm yết minh bạch, phần trăm giảm và số tiền tiết kiệm được tính trực tiếp từ hệ thống giá dùng chung toàn chuỗi."}
              </p>
            </div>

            {/* Luxury Flip-Style Smoked Glass Countdown */}
            {activeCampObj?.ends_at || meta?.nearest_ends_at ? (
              <div className="flex flex-wrap items-center gap-3 pt-1">
                <div className="flex items-center gap-1.5 text-xs font-semibold text-[#D9EFE3]">
                  <Clock className="h-4 w-4 text-[#F5D076]" aria-hidden="true" />
                  <span>Kết thúc sau</span>
                </div>
                <SaleHeroCountdown endsAt={activeCampObj?.ends_at ?? meta!.nearest_ends_at!} />
              </div>
            ) : status === "loading" ? (
              <div aria-hidden="true" className="h-[66px]" />
            ) : null}
          </div>

          {/* Right Column: Live Curated Product Showcase Deck (Tablet/Desktop) + Metrics Dock */}
          <div className="space-y-3 sm:space-y-3.5 lg:col-span-5">
            {/* 3-Card Elevated Studio Podium of Real Discounted Products (hidden on small phones so real grid shows above the fold) */}
            <div
              data-testid="sf-sale-hero-showcase"
              className="hidden grid-cols-3 gap-2.5 sm:grid sm:gap-3"
            >
              {status === "loading" && spotlightCards.length === 0
                ? [0, 1, 2].map((i) => (
                    <div
                      key={i}
                      className="animate-pulse rounded-2xl border border-white/15 bg-white/8 p-2"
                    >
                      <div className="aspect-square rounded-xl bg-white/10" />
                      <div className="mt-2 h-[35px]" />
                    </div>
                  ))
                : spotlightCards.map((prod, idx) => {
                    const img = storefrontMediaUrl(prod.primary_image_url);
                    const isCenter = idx === 1 && spotlightCards.length === 3;
                    return (
                      <Link
                        key={prod.product_id}
                        href={`/products/${encodeURIComponent(prod.slug)}`}
                        prefetch={false}
                        className={`group flex flex-col overflow-hidden rounded-2xl border p-2 transition-all duration-300 ease-out hover:-translate-y-1.5 hover:border-[#F5D076]/70 hover:bg-white/16 hover:shadow-[0_18px_34px_-12px_rgba(0,0,0,0.55)] ${
                          isCenter
                            ? "border-[#F5D076]/50 bg-white/14 shadow-[0_14px_28px_-12px_rgba(0,0,0,0.5)] sm:-translate-y-1.5"
                            : "border-white/18 bg-white/10"
                        }`}
                      >
                        <div className="product-media-stage relative flex aspect-square items-center justify-center overflow-hidden rounded-xl border border-[#EDF4EF] bg-white p-1.5">
                          {img ? (
                            // eslint-disable-next-line @next/next/no-img-element
                            <img
                              src={img}
                              alt={prod.product_name}
                              width={120}
                              height={120}
                              className="h-full w-full object-contain transition-transform duration-300 group-hover:scale-105"
                            />
                          ) : (
                            <Package className="h-6 w-6 text-[#C7DDD0]" aria-hidden="true" />
                          )}
                          {typeof prod.promo_discount_pct === "number" && prod.promo_discount_pct > 0 ? (
                            <span
                              data-preserve-light="true"
                              className="absolute right-1 top-1 rounded-md bg-gradient-to-r from-[#F59E0B] to-[#D97706] px-1.5 py-0.5 text-[10px] font-black text-white shadow-2xs tabular-nums"
                            >
                              -{prod.promo_discount_pct}%
                            </span>
                          ) : null}
                        </div>
                        <p className="mt-2 line-clamp-1 text-[11px] font-semibold text-white/95 group-hover:text-[#FEF08A]">
                          {prod.product_name}
                        </p>
                        <p className="mt-0.5 text-xs font-extrabold text-[#FEF08A] tabular-nums">
                          {formatVnd(prod.selling_price_vnd)}
                        </p>
                      </Link>
                    );
                  })}
            </div>

            {/* Unified Smoked-Glass Metrics & Voucher Hub Bar */}
            <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-white/16 bg-[#04170F]/65 px-4 py-3">
              <div className="flex items-center gap-5">
                <div>
                  <p className="text-[10.5px] font-medium text-[#A7D7BE]">Sản phẩm đang giảm</p>
                  <p className="text-xl font-black leading-tight text-white tabular-nums">{total}</p>
                </div>
                <span className="h-7 w-px bg-white/14" aria-hidden="true" />
                <div>
                  <p className="text-[10.5px] font-medium text-[#A7D7BE]">Chương trình mở</p>
                  <p className="text-xl font-black leading-tight text-[#FEF08A] tabular-nums">
                    {meta?.active_campaigns.length ?? 0}
                  </p>
                </div>
              </div>

              <Link
                href="/vouchers"
                className="sf-btn-sheen inline-flex min-h-[34px] items-center gap-1.5 rounded-full border border-[#F5D076]/55 bg-[#F5D076]/15 px-3.5 text-xs font-bold text-[#FEF08A] transition hover:bg-[#F5D076]/25 hover:text-white"
              >
                <Ticket className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Kho Voucher</span>
                <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
              </Link>
            </div>
          </div>
        </div>

        {/* Active Campaign Tabs Dock inside Hero */}
        {meta && meta.active_campaigns.length > 0 ? (
          <div className="no-scrollbar relative z-10 mt-3.5 flex items-center gap-2 overflow-x-auto border-t border-white/12 pt-3 sm:mt-6 sm:flex-wrap sm:pt-4">
            <button
              type="button"
              data-preserve-light={campaignCode === "" ? "true" : undefined}
              onClick={() => setCampaignCode("")}
              className={`inline-flex min-h-[36px] shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full px-3.5 text-xs font-bold transition sm:px-4 ${
                campaignCode === ""
                  ? "bg-white text-[#06381E] shadow-[0_6px_18px_-6px_rgba(255,255,255,0.45)]"
                  : "border border-white/18 bg-white/8 text-white/90 hover:bg-white/16"
              }`}
            >
              <Flame
                className={`h-3.5 w-3.5 ${campaignCode === "" ? "text-[#15803D]" : "text-[#F5D076]"}`}
                aria-hidden="true"
              />
              <span>Tất cả ({meta.active_campaigns.length})</span>
            </button>
            {meta.active_campaigns.map((camp) => (
              <button
                key={camp.campaign_id}
                type="button"
                onClick={() => setCampaignCode(camp.campaign_code)}
                className={`inline-flex min-h-[36px] shrink-0 items-center gap-1.5 whitespace-nowrap rounded-full px-3.5 text-xs font-bold transition sm:px-4 ${
                  campaignCode === camp.campaign_code
                    ? "bg-gradient-to-r from-[#FDE68A] to-[#F5D076] text-[#0B2317] shadow-sm"
                    : "border border-white/18 bg-white/8 text-white/90 hover:bg-white/16"
                }`}
              >
                <Tag className="h-3 w-3" aria-hidden="true" />
                <span>{camp.campaign_name}</span>
                <span
                  className={`rounded-full px-1.5 py-0.5 text-[10px] font-extrabold tabular-nums ${
                    campaignCode === camp.campaign_code
                      ? "bg-[#0B2317]/15 text-[#0B2317]"
                      : "bg-[#F5D076]/20 text-[#FEF08A]"
                  }`}
                >
                  {camp.campaign_type === "PERCENT_DISCOUNT" ? `-${camp.discount_value}%` : "Ưu đãi"}
                </span>
              </button>
            ))}
          </div>
        ) : null}
      </section>

      {/* Ending Soon Spotlight */}
      {meta && meta.ending_soon_items.length > 0 && !q && !category && !campaignCode ? (
        <section aria-label="Sản phẩm sắp hết thời gian khuyến mãi" className="space-y-3">
          <div className="flex items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-base font-extrabold text-[#0E2419] dark:text-[#ECFDF5] sm:text-lg">
              <Sparkles className="h-4 w-4 text-[#C88A1E]" aria-hidden="true" />
              Ưu đãi nổi bật &amp; Sắp kết thúc
            </h2>
            <span className="text-xs font-medium text-[#5D7367] dark:text-[#9BB5A6]">
              Áp dụng ngay khi đặt mua hoặc thêm giỏ
            </span>
          </div>
          <RevealGrid className={gridClass}>
            {meta.ending_soon_items.slice(0, 6).map((item) => (
              <ProductCard key={`soon-${item.product_id}`} product={item} />
            ))}
          </RevealGrid>
        </section>
      ) : status === "loading" && !meta && !q && !category && !campaignCode ? (
        <div aria-hidden="true" className="h-[420px] animate-pulse rounded-2xl bg-white/55" />
      ) : null}

      <ExpiryDealsShelf testId="sale-expiry-deals-shelf" limit={12} />

      {/* Filter & Sort Bar */}
      <section
        ref={resultsAnchorRef}
        className="space-y-3 rounded-2xl border border-[#DCECE2] bg-white p-4 shadow-[0_6px_20px_-14px_rgba(14,36,25,0.12)] dark:border-[#243B2E] dark:bg-[#121D17]"
      >
        <div className="flex flex-wrap items-center gap-2.5">
          <div className="relative min-w-[200px] flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#5D7367]" />
            <input
              value={qInput}
              onChange={(e) => setQInput(e.target.value)}
              placeholder="Tìm sản phẩm đang giảm giá (gạo, sữa, mì)…"
              className="h-10 w-full rounded-xl border border-[#C7DDD0] bg-white pl-9 pr-3 text-base placeholder:text-xs focus:border-[#15803D] focus:outline-none sm:text-sm sm:placeholder:text-sm dark:border-[#2C4637] dark:bg-[#16241D]"
            />
          </div>

          <select
            aria-label="Mức giá"
            value={priceRangeIdx}
            onChange={(e) => setPriceRangeIdx(Number(e.target.value))}
            className="h-10 min-w-0 flex-1 rounded-xl border border-[#C7DDD0] bg-white px-3 text-base font-semibold text-[#0E2419] sm:flex-none sm:text-xs dark:border-[#2C4637] dark:bg-[#16241D] dark:text-[#ECFDF5]"
          >
            {PRICE_RANGES.map((pr, idx) => (
              <option key={pr.label} value={idx}>
                {pr.label}
              </option>
            ))}
          </select>

          <select
            aria-label="Sắp xếp sản phẩm giảm giá"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value as typeof sortBy)}
            className="h-10 min-w-0 flex-1 rounded-xl border border-[#C7DDD0] bg-white px-3 text-base font-semibold text-[#0E2419] sm:flex-none sm:text-xs dark:border-[#2C4637] dark:bg-[#16241D] dark:text-[#ECFDF5]"
          >
            <option value="biggest_discount">Giảm nhiều nhất</option>
            <option value="price_asc">Giá thấp nhất</option>
            <option value="price_desc">Giá cao nhất</option>
            <option value="newest">Mới nhất</option>
            <option value="best_selling">Bán chạy nhất</option>
          </select>

          <label className="inline-flex h-10 cursor-pointer items-center gap-2 rounded-xl border border-[#C7DDD0] bg-[#F7FAF8] px-3 text-xs font-semibold text-[#0E2419] dark:border-[#2C4637] dark:bg-[#16241D] dark:text-[#ECFDF5]">
            <input
              type="checkbox"
              checked={inStockOnly}
              onChange={(e) => setInStockOnly(e.target.checked)}
              className="h-4 w-4 accent-[#15803D]"
            />
            Còn hàng ngay
          </label>
        </div>

        {/* Harmonized Champagne & Emerald Discount Tier Chips */}
        <div className="flex flex-wrap items-center gap-2 border-t border-[#EDF4EF] pt-3 dark:border-[#213429]">
          <span className="text-[11px] font-semibold text-[#5D7367] dark:text-[#9BB5A6]">Mức giảm:</span>
          {[null, 10, 12, 15, 20].map((pct) => (
            <button
              key={String(pct)}
              type="button"
              onClick={() => setMinDiscountPct(pct)}
              className={`rounded-full px-3 py-1 text-xs font-bold transition ${
                minDiscountPct === pct
                  ? "bg-[#0F5D32] text-white shadow-xs ring-1 ring-[#F5D076]/50"
                  : "border border-[#EBD8A7] bg-[#FCF9F0] text-[#8E560B] hover:border-[#C88A1E] hover:bg-[#FAF1D6] dark:border-[#8C5B15]/50 dark:bg-[#231B0E] dark:text-[#FDE68A]"
              }`}
            >
              {pct === null ? "Tất cả" : `Từ ${pct}%+`}
            </button>
          ))}
        </div>

        {meta && meta.category_counts.length > 0 ? (
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => setCategory("")}
              className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                category === ""
                  ? "bg-[#15803D] text-white"
                  : "border border-[#D5E8DC] bg-[#F7FAF8] text-[#2E4638] hover:border-[#15803D] dark:border-[#2B4335] dark:bg-[#16241D] dark:text-[#C5DACD]"
              }`}
            >
              Tất cả danh mục
            </button>
            {meta.category_counts.map((c) => (
              <button
                key={c.name}
                type="button"
                onClick={() => setCategory(c.name)}
                className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                  category === c.name
                    ? "bg-[#15803D] text-white"
                    : "border border-[#D5E8DC] bg-white text-[#2E4638] hover:border-[#15803D] dark:border-[#2B4335] dark:bg-[#16241D] dark:text-[#C5DACD]"
                }`}
              >
                {c.name} ({c.count})
              </button>
            ))}
          </div>
        ) : null}
      </section>

      {/* Error State */}
      {status === "error" && error ? (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-red-200 bg-red-50 p-5 text-sm text-red-800">
          <p>{error}</p>
          <button
            type="button"
            onClick={() => void loadSaleInitial()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-white px-3.5 py-2 text-xs font-bold text-red-900 shadow-xs"
          >
            <RefreshCw className="h-3.5 w-3.5" /> Thử lại
          </button>
        </div>
      ) : status === "loading" ? (
        // As long as the first batch, so Back finds the page tall enough to return to its place.
        <div className={gridClass} aria-label="Đang tải sản phẩm giảm giá">
          {Array.from({ length: SALE_INITIAL_LIMIT }).map((_, i) => (
            <div key={i} className="rounded-2xl border border-[#E3EDE7] bg-white p-2.5">
              <div className="aspect-[5/4] animate-pulse rounded-xl bg-[#EEF5F0]" />
              <div className="mt-2.5 h-3.5 w-3/4 animate-pulse rounded bg-[#DCECE2]" />
              <div className="mt-2 h-4 w-1/2 animate-pulse rounded bg-[#DCECE2]" />
              <div className="mt-3 h-9 w-full animate-pulse rounded-xl bg-[#EEF5F0]" />
            </div>
          ))}
        </div>
      ) : items.length === 0 ? (
        <div className="rounded-3xl border border-[#E3EDE7] bg-white px-6 py-14 text-center dark:border-[#243B2E] dark:bg-[#121D17]">
          <Tag className="mx-auto h-10 w-10 text-[#9BB5A6]" aria-hidden="true" />
          <h2 className="mt-3 text-base font-bold text-[#0E2419] dark:text-[#ECFDF5]">
            Hiện chưa có sản phẩm giảm giá phù hợp bộ lọc
          </h2>
          <p className="mx-auto mt-1 max-w-md text-xs text-[#5D7367] dark:text-[#9BB5A6]">
            Hãy thử bỏ bớt bộ lọc hoặc xem toàn bộ danh mục sản phẩm đang mở bán tại các chi nhánh Hà Nội.
          </p>
          <div className="mt-4 flex flex-wrap justify-center gap-2">
            {q || category || campaignCode || minDiscountPct || priceRangeIdx > 0 ? (
              <button
                type="button"
                onClick={() => {
                  setQInput("");
                  setQ("");
                  setCategory("");
                  setCampaignCode("");
                  setMinDiscountPct(null);
                  setPriceRangeIdx(0);
                  setInStockOnly(false);
                }}
                className="rounded-full border border-[#15803D] px-5 py-2 text-xs font-bold text-[#15803D] hover:bg-[#E9F7EE]"
              >
                Xóa bộ lọc
              </button>
            ) : null}
            <Link
              href="/products"
              className="rounded-full bg-[#15803D] px-5 py-2 text-xs font-bold text-white hover:bg-[#126B32]"
            >
              Xem tất cả sản phẩm
            </Link>
          </div>
        </div>
      ) : (
        <>
          <div className="flex items-center justify-between text-xs text-[#475569] dark:text-[#9BB5A6]">
            <span className="tabular-nums">
              Đã hiển thị <strong className="text-[#0E2419] dark:text-[#ECFDF5]">{items.length}/{total}</strong> sản phẩm đang giảm giá
            </span>
          </div>
          <RevealGrid
            revealKey={[
              q,
              category,
              campaignCode,
              String(minDiscountPct ?? ""),
              String(priceRangeIdx),
              inStockOnly ? "1" : "0",
              sortBy,
              selectedLocationId,
            ].join("|")}
            memoryRef={shelfMemoryRef}
            data-testid="sf-sale-results-grid"
            className={gridClass}
          >
            {items.map((item) => (
              <ProductCard key={item.product_id} product={item} />
            ))}
          </RevealGrid>

          {loadingMore ? (
            <div className={`sf-below-list ${gridClass}`} aria-label="Đang tải thêm sản phẩm giảm giá">
              {Array.from({ length: 6 }).map((_, i) => (
                <div key={`smore-${i}`} className="rounded-2xl border border-[#E3EDE7] bg-white p-2.5">
                  <div className="aspect-[5/4] animate-pulse rounded-xl bg-[#EEF5F0]" />
                  <div className="mt-2.5 h-3.5 w-3/4 animate-pulse rounded bg-[#DCECE2]" />
                  <div className="mt-2 h-9 w-full animate-pulse rounded-xl bg-[#EEF5F0]" />
                </div>
              ))}
            </div>
          ) : null}

          {loadMoreError ? (
            <div className="sf-below-list flex flex-wrap items-center justify-between gap-2 rounded-2xl border border-[#FECACA] bg-[#FEF2F2] px-4 py-3 text-xs text-[#B91C1C]">
              <span>{loadMoreError}</span>
              <button
                type="button"
                onClick={() => void loadMoreSale()}
                className="inline-flex h-8 items-center gap-1 rounded-lg border border-[#FCA5A5] bg-white px-3 font-bold text-[#B91C1C]"
              >
                <RefreshCw className="h-3.5 w-3.5" /> Thử lại
              </button>
            </div>
          ) : null}

          <div ref={sentinelRef} className="sf-below-list flex flex-col items-center justify-center gap-2 pt-2">
            {hasMore ? (
              <button
                type="button"
                disabled={loadingMore}
                onClick={() => void loadMoreSale()}
                className="inline-flex min-h-[42px] items-center gap-2 rounded-full border border-[#15803D] bg-white px-6 text-xs font-bold text-[#15803D] transition hover:bg-[#E9F7EE] disabled:opacity-60"
              >
                {loadingMore ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    <span>Đang tải thêm…</span>
                  </>
                ) : (
                  <>
                    <span>Xem thêm sản phẩm giảm giá (còn {remaining})</span>
                    <ChevronDown className="h-4 w-4" aria-hidden="true" />
                  </>
                )}
              </button>
            ) : (
              <p className="inline-flex items-center gap-1.5 rounded-full border border-[#DCECE2] bg-[#F7FAF8] px-4 py-1.5 text-xs font-semibold text-[#3E5649] tabular-nums dark:border-[#243B2E] dark:bg-[#132019] dark:text-[#A7D7BE]">
                <CheckCircle2 className="h-3.5 w-3.5 text-[#15803D] dark:text-[#4ADE80]" aria-hidden="true" />
                Đã hiển thị đầy đủ {items.length}/{total} sản phẩm đang giảm giá
              </p>
            )}
          </div>
        </>
      )}
    </div>
  );
}
