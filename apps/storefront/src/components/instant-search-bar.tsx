"use client";

import { memo, useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Search, X, Loader2, AlertCircle, Package, ArrowRight, RotateCcw } from "lucide-react";
import {
  buildCategoryUrl,
  formatVnd,
  sfFetch,
  storefrontMediaUrl,
  type CategorySummary,
  type SearchSuggestResponse,
  type SearchSuggestionItem,
} from "@/lib/api";
import { formatPackSpecDisplay } from "@/lib/pack-spec";
import { useStorefront } from "./storefront-provider";

const SUGGEST_CACHE_TTL_MS = 30_000;
const SUGGEST_CACHE_MAX_ENTRIES = 80;
const suggestClientCache = new Map<
  string,
  { expiresAt: number; suggestions: SearchSuggestionItem[]; matchedCategories: CategorySummary[] }
>();

export function invalidateInstantSearchCache(): void {
  suggestClientCache.clear();
}

function readSuggestCache(key: string) {
  const hit = suggestClientCache.get(key);
  if (!hit) return null;
  if (Date.now() > hit.expiresAt) {
    suggestClientCache.delete(key);
    return null;
  }
  suggestClientCache.delete(key);
  suggestClientCache.set(key, hit);
  return hit;
}

function writeSuggestCache(
  key: string,
  suggestions: SearchSuggestionItem[],
  matchedCategories: CategorySummary[],
) {
  suggestClientCache.delete(key);
  suggestClientCache.set(key, {
    expiresAt: Date.now() + SUGGEST_CACHE_TTL_MS,
    suggestions,
    matchedCategories,
  });
  while (suggestClientCache.size > SUGGEST_CACHE_MAX_ENTRIES) {
    const oldestKey = suggestClientCache.keys().next().value;
    if (oldestKey === undefined) break;
    suggestClientCache.delete(oldestKey);
  }
}

function foldViClient(value: string): string {
  return value
    .replace(/đ/g, "d")
    .replace(/Đ/g, "D")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

function renderHighlightedName(text: string, rawQuery: string) {
  const qFold = foldViClient(rawQuery.trim());
  if (!qFold) return text;
  const textFold = foldViClient(text);
  const idx = textFold.indexOf(qFold);
  if (idx < 0 || textFold.length !== text.length) return text;
  return (
    <>
      {text.slice(0, idx)}
      <mark className="rounded bg-[#DCFCE7] px-0.5 font-semibold text-[#0B5329]">
        {text.slice(idx, idx + qFold.length)}
      </mark>
      {text.slice(idx + qFold.length)}
    </>
  );
}

type NavItem =
  | { type: "product"; item: SearchSuggestionItem }
  | { type: "category"; item: CategorySummary }
  | { type: "all" };

function buildNavItems(
  suggestions: SearchSuggestionItem[],
  matchedCats: CategorySummary[],
  trimmed: string,
): NavItem[] {
  const list: NavItem[] = [];
  for (const s of suggestions) list.push({ type: "product", item: s });
  for (const c of matchedCats) list.push({ type: "category", item: c });
  if (trimmed.length > 0) list.push({ type: "all" });
  return list;
}

export const InstantSearchBar = memo(function InstantSearchBar({
  placeholder = "Tìm gạo thơm, sữa tươi, đồ dùng…",
  className = "",
  initialQuery = "",
  autoFocus = false,
  onNavigate,
}: {
  placeholder?: string;
  className?: string;
  initialQuery?: string;
  autoFocus?: boolean;
  onNavigate?: () => void;
}) {
  const router = useRouter();
  const { selectedLocationId } = useStorefront();
  const inputId = useId();
  const listboxId = useId();

  const [query, setQuery] = useState(initialQuery);
  const [open, setOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [suggestions, setSuggestions] = useState<SearchSuggestionItem[]>([]);
  const [matchedCats, setMatchedCats] = useState<CategorySummary[]>([]);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [retryTick, setRetryTick] = useState(0);

  const containerRef = useRef<HTMLDivElement | null>(null);
  const inputRef = useRef<HTMLInputElement | null>(null);
  const abortRef = useRef<AbortController | null>(null);
  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  const seqRef = useRef(0);
  const activeIndexRef = useRef(-1);
  const suggestionsRef = useRef<SearchSuggestionItem[]>([]);
  const matchedCatsRef = useRef<CategorySummary[]>([]);
  const queryRef = useRef(initialQuery);
  const openRef = useRef(false);

  const trimmed = query.trim();

  const navItems = useMemo(
    () => buildNavItems(suggestions, matchedCats, trimmed),
    [suggestions, matchedCats, trimmed],
  );

  const setActive = useCallback((next: number) => {
    activeIndexRef.current = next;
    setActiveIndex(next);
  }, []);

  const cancelPendingSuggest = useCallback(() => {
    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }
    seqRef.current += 1;
  }, []);

  const closeDropdown = useCallback(() => {
    openRef.current = false;
    activeIndexRef.current = -1;
    setOpen(false);
    setActiveIndex(-1);
  }, []);

  useEffect(() => {
    function handleOutside(e: MouseEvent) {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        closeDropdown();
      }
    }
    document.addEventListener("mousedown", handleOutside);
    return () => document.removeEventListener("mousedown", handleOutside);
  }, [closeDropdown]);

  useEffect(() => {
    if (trimmed.length < 1) {
      cancelPendingSuggest();
      return;
    }

    const normKey = `${selectedLocationId || "__all__"}::${foldViClient(trimmed).replace(/\s+/g, " ").trim()}`;
    if (retryTick === 0) {
      const cached = readSuggestCache(normKey);
      if (cached) {
        cancelPendingSuggest();
        suggestionsRef.current = cached.suggestions;
        matchedCatsRef.current = cached.matchedCategories;
        setSuggestions(cached.suggestions);
        setMatchedCats(cached.matchedCategories);
        setError(null);
        setLoading(false);
        setActive(-1);
        return;
      }
    }

    const currentSeq = ++seqRef.current;
    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }
    if (abortRef.current) {
      abortRef.current.abort();
      abortRef.current = null;
    }

    const debounceMs = trimmed.length === 1 ? 180 : 150;
    const timer = setTimeout(() => {
      timerRef.current = null;
      const controller = new AbortController();
      abortRef.current = controller;
      setLoading(true);
      setError(null);

      const params = new URLSearchParams({ q: trimmed, limit: "8" });
      if (selectedLocationId) params.set("location_id", selectedLocationId);

      sfFetch<SearchSuggestResponse>(`catalog/suggest?${params.toString()}`, {
        signal: controller.signal,
      })
        .then((res) => {
          if (seqRef.current !== currentSeq || controller.signal.aborted) return;
          const nextSuggestions = res.suggestions ?? [];
          const nextCats = res.matched_categories ?? [];
          writeSuggestCache(normKey, nextSuggestions, nextCats);
          suggestionsRef.current = nextSuggestions;
          matchedCatsRef.current = nextCats;
          setSuggestions(nextSuggestions);
          setMatchedCats(nextCats);
          setActive(-1);
        })
        .catch((err) => {
          if (controller.signal.aborted || seqRef.current !== currentSeq) return;
          suggestionsRef.current = [];
          matchedCatsRef.current = [];
          setSuggestions([]);
          setMatchedCats([]);
          setError(
            err instanceof Error ? err.message : "Không thể tải gợi ý tìm kiếm. Vui lòng thử lại.",
          );
        })
        .finally(() => {
          if (seqRef.current === currentSeq && !controller.signal.aborted) {
            setLoading(false);
          }
        });
    }, debounceMs);
    timerRef.current = timer;

    return () => {
      clearTimeout(timer);
      if (timerRef.current === timer) {
        timerRef.current = null;
      }
    };
  }, [trimmed, selectedLocationId, retryTick, setActive, cancelPendingSuggest]);

  useEffect(() => {
    return () => {
      cancelPendingSuggest();
    };
  }, [cancelPendingSuggest]);

  const goFullSearch = useCallback(
    (term: string) => {
      const qVal = term.trim();
      cancelPendingSuggest();
      setLoading(false);
      closeDropdown();
      onNavigate?.();
      if (qVal) {
        router.push(`/products?q=${encodeURIComponent(qVal)}`);
      } else {
        router.push("/products");
      }
    },
    [cancelPendingSuggest, closeDropdown, onNavigate, router],
  );

  const handleKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Escape") {
      e.preventDefault();
      closeDropdown();
      return;
    }
    if (e.key === "ArrowDown") {
      const qTrim = queryRef.current.trim();
      if (!openRef.current && qTrim.length > 0) {
        openRef.current = true;
        setOpen(true);
      }
      const items = buildNavItems(suggestionsRef.current, matchedCatsRef.current, qTrim);
      if (items.length === 0) return;
      e.preventDefault();
      const next = (activeIndexRef.current + 1) % items.length;
      setActive(next);
      return;
    }
    if (e.key === "ArrowUp") {
      const qTrim = queryRef.current.trim();
      const items = buildNavItems(suggestionsRef.current, matchedCatsRef.current, qTrim);
      if (items.length === 0) return;
      e.preventDefault();
      const next = activeIndexRef.current <= 0 ? items.length - 1 : activeIndexRef.current - 1;
      setActive(next);
      return;
    }
    if (e.key === "Enter") {
      e.preventDefault();
      e.stopPropagation();
      const rawQuery = queryRef.current;
      const qTrim = rawQuery.trim();
      const items = buildNavItems(suggestionsRef.current, matchedCatsRef.current, qTrim);
      const idx = activeIndexRef.current;
      if (openRef.current && idx >= 0 && idx < items.length) {
        const picked = items[idx];
        closeDropdown();
        onNavigate?.();
        if (picked.type === "product") {
          router.push(`/products/${encodeURIComponent(picked.item.slug)}`);
        } else if (picked.type === "category") {
          router.push(buildCategoryUrl(picked.item.name));
        } else {
          goFullSearch(qTrim);
        }
        return;
      }
      goFullSearch(rawQuery);
    }
  };

  const activeOptionId = activeIndex >= 0 ? `${listboxId}-opt-${activeIndex}` : undefined;
  const showPanel = open && trimmed.length > 0;

  return (
    <div ref={containerRef} className={`relative w-full ${className}`}>
      <form
        role="search"
        onSubmit={(e) => {
          e.preventDefault();
        }}
        className="relative flex w-full items-center"
      >
        <label htmlFor={inputId} className="sr-only">
          Tìm kiếm sản phẩm
        </label>
        <Search
          className="pointer-events-none absolute left-4 h-4 w-4 text-[#5D7367]"
          aria-hidden="true"
        />
        <input
          ref={inputRef}
          id={inputId}
          type="text"
          autoFocus={autoFocus}
          autoComplete="off"
          enterKeyHint="search"
          role="combobox"
          aria-autocomplete="list"
          aria-expanded={showPanel}
          aria-controls={listboxId}
          aria-activedescendant={showPanel ? activeOptionId : undefined}
          value={query}
          onFocus={() => {
            if (queryRef.current.trim().length > 0) {
              openRef.current = true;
              setOpen(true);
            }
          }}
          onChange={(e) => {
            const val = e.target.value;
            queryRef.current = val;
            setQuery(val);
            if (!val.trim()) {
              cancelPendingSuggest();
              suggestionsRef.current = [];
              matchedCatsRef.current = [];
              setSuggestions([]);
              setMatchedCats([]);
              setLoading(false);
              setError(null);
              setActive(-1);
            } else if (!openRef.current) {
              openRef.current = true;
              setOpen(true);
            }
          }}
          onKeyDown={handleKeyDown}
          placeholder={placeholder}
          className={`h-10 w-full rounded-full border border-[#CFE3D6] bg-[#F7FAF8] pl-9 text-base text-[#0E2419] placeholder:text-[13px] placeholder:text-[#5D7367] transition focus:border-[#15803D] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#15803D]/15 sm:pl-10 sm:text-sm sm:placeholder:text-sm md:h-11 ${
            query.length > 0 ? "pr-24 sm:pr-28" : "pr-16 sm:pr-20"
          }`}
        />
        <div className="absolute right-1.5 flex items-center gap-1">
          {loading ? (
            <Loader2 className="mr-0.5 h-3.5 w-3.5 animate-spin text-[#15803D]" aria-hidden="true" />
          ) : null}
          {query.length > 0 ? (
            <button
              type="button"
              aria-label="Xóa từ khóa tìm kiếm"
              onClick={() => {
                cancelPendingSuggest();
                queryRef.current = "";
                suggestionsRef.current = [];
                matchedCatsRef.current = [];
                setQuery("");
                setSuggestions([]);
                setMatchedCats([]);
                setLoading(false);
                setError(null);
                setActive(-1);
                inputRef.current?.focus();
              }}
              className="flex h-7 w-7 items-center justify-center rounded-full text-[#5D7367] hover:bg-[#E3EDE7] hover:text-[#0E2419]"
            >
              <X className="h-3.5 w-3.5" aria-hidden="true" />
            </button>
          ) : null}
          <button
            type="button"
            aria-label="Tìm kiếm"
            onClick={() => goFullSearch(queryRef.current)}
            className="flex h-7 items-center justify-center rounded-full bg-[#15803D] px-3 text-xs font-semibold text-white transition hover:bg-[#126B32] sm:px-3.5 md:h-8"
          >
            Tìm
          </button>
        </div>
      </form>

      {showPanel ? (
        <div
          id={listboxId}
          role="listbox"
          aria-label="Gợi ý sản phẩm"
          className="absolute left-0 right-0 top-[calc(100%+8px)] z-50 max-h-[75vh] overflow-y-auto rounded-2xl border border-[#E3EDE7] bg-white shadow-[0_14px_34px_rgba(11,83,41,0.12)]"
        >
          <div className="sr-only" aria-live="polite">
            {loading
              ? "Đang tìm kiếm sản phẩm"
              : error
                ? error
                : suggestions.length === 0
                  ? "Không tìm thấy sản phẩm phù hợp"
                  : `Tìm thấy ${suggestions.length} gợi ý sản phẩm`}
          </div>

          {loading && suggestions.length === 0 && matchedCats.length === 0 ? (
            <div className="flex items-center gap-2.5 px-4 py-5 text-sm text-[#3E5649]">
              <Loader2 className="h-4 w-4 animate-spin text-[#15803D]" aria-hidden="true" />
              Đang tìm kiếm “{trimmed}”…
            </div>
          ) : error ? (
            <div className="flex items-center justify-between gap-3 px-4 py-4 text-sm text-[#B91C1C]">
              <span className="flex items-center gap-2">
                <AlertCircle className="h-4 w-4 shrink-0" aria-hidden="true" />
                {error}
              </span>
              <button
                type="button"
                onClick={() => setRetryTick((t) => t + 1)}
                className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-[#FCA5A5] bg-[#FEF2F2] px-2.5 py-1 text-xs font-medium text-[#B91C1C] hover:bg-red-100"
              >
                <RotateCcw className="h-3 w-3" aria-hidden="true" />
                Thử lại
              </button>
            </div>
          ) : suggestions.length === 0 && matchedCats.length === 0 ? (
            <div className="px-4 py-6 text-center">
              <Package className="mx-auto h-6 w-6 text-[#8BA396]" aria-hidden="true" />
              <p className="mt-2 text-sm font-medium text-[#0E2419]">
                Không tìm thấy sản phẩm phù hợp với “{trimmed}”
              </p>
              <p className="mt-1 text-xs text-[#5D7367]">
                Thử nhập từ khóa ngắn hơn, không dấu (ví dụ: gao, sua, nuoc mam) hoặc mã sản phẩm.
              </p>
            </div>
          ) : (
            <div className={`py-1.5 transition-opacity ${loading ? "opacity-80" : "opacity-100"}`}>
              {suggestions.length > 0 ? (
                <div>
                  <p className="px-4 pb-1.5 pt-2 text-[11px] font-semibold uppercase tracking-wide text-[#5D7367]">
                    Sản phẩm gợi ý
                  </p>
                  {suggestions.map((item, idx) => {
                    const img = storefrontMediaUrl(item.thumbnail_url);
                    const isActive = activeIndex === idx;
                    const packDisplay = formatPackSpecDisplay({
                      productName: item.product_name,
                      packSpec: item.pack_spec,
                      unit: item.unit,
                    });
                    const priceUnitLabel =
                      (item.price_is_from ? item.price_unit_label?.toLowerCase() : null) || packDisplay.priceUnitLabel;
                    const hasPromo =
                      typeof item.promo_discount_pct === "number" &&
                      item.promo_discount_pct > 0 &&
                      typeof item.original_price_vnd === "number" &&
                      item.original_price_vnd > item.selling_price_vnd;
                    return (
                      <Link
                        key={item.product_id}
                        id={`${listboxId}-opt-${idx}`}
                        role="option"
                        aria-selected={isActive}
                        prefetch={false}
                        href={`/products/${encodeURIComponent(item.slug)}`}
                        onClick={() => {
                          cancelPendingSuggest();
                          closeDropdown();
                          onNavigate?.();
                        }}
                        onMouseEnter={() => setActive(idx)}
                        className={`flex items-center gap-3 px-4 py-2 transition ${
                          isActive ? "bg-[#E9F7EE]" : "hover:bg-[#F7FAF8]"
                        }`}
                      >
                        <div className="product-media-stage flex h-11 w-11 shrink-0 items-center justify-center overflow-hidden rounded-xl border border-[#E3EDE7] bg-white p-0.5">
                          {img ? (
                            <img
                              src={img}
                              alt={item.product_name}
                              width={40}
                              height={40}
                              loading="lazy"
                              decoding="async"
                              className="h-full w-full object-contain"
                            />
                          ) : (
                            <Package className="h-4 w-4 text-[#C7DDD0]" aria-hidden="true" />
                          )}
                        </div>
                        <div className="min-w-0 flex-1">
                          <p className="line-clamp-2 text-sm font-medium leading-snug text-[#0E2419]">
                            {renderHighlightedName(item.product_name, trimmed)}
                          </p>
                          <p className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-[#5D7367]">
                            <span
                              className={`inline-flex items-center rounded px-1.5 py-0.5 text-[10.5px] font-semibold ${
                                packDisplay.isMultiPack
                                  ? "bg-[#E9F7EE] text-[#0B5329]"
                                  : "bg-[#F3F7F5] text-[#3E5649]"
                              }`}
                            >
                              {packDisplay.badgeLabel || item.category || "Sản phẩm"}
                            </span>
                            {hasPromo ? (
                              <span className="inline-flex items-center rounded bg-[#DC2626] px-1.5 py-0.5 text-[10px] font-bold text-white tabular-nums">
                                -{item.promo_discount_pct}%
                              </span>
                            ) : null}
                            {item.in_stock ? (
                              <span className="inline-flex items-center rounded-full bg-[#DCFCE7] px-1.5 py-0.5 text-[10px] font-semibold text-[#15803D]">
                                Sẵn hàng
                              </span>
                            ) : item.allow_preorder ? (
                              <span className="inline-flex items-center rounded-full bg-[#FFFBEB] px-1.5 py-0.5 text-[10px] font-medium text-[#B45309]">
                                Đặt trước
                              </span>
                            ) : (
                              <span className="inline-flex items-center rounded-full bg-[#F1F6F3] px-1.5 py-0.5 text-[10px] font-medium text-[#5D7367]">
                                Kiểm tra tồn
                              </span>
                            )}
                          </p>
                        </div>
                        <div className="shrink-0 text-right">
                          <span
                            className={`block text-sm font-bold tabular-nums ${
                              hasPromo ? "text-[#DC2626]" : "text-[#15803D]"
                            }`}
                          >
                            {item.price_is_from ? <span className="text-[11px] font-medium text-[#5D7367]">Từ </span> : null}
                            {formatVnd(item.selling_price_vnd)}
                          </span>
                          {hasPromo && item.original_price_vnd ? (
                            <span className="block text-[10.5px] text-[#8BA396] line-through tabular-nums">
                              {formatVnd(item.original_price_vnd)}
                            </span>
                          ) : null}
                          {priceUnitLabel ? (
                            <span className="block text-[10.5px] text-[#5D7367]">/ {priceUnitLabel}</span>
                          ) : null}
                        </div>
                      </Link>
                    );
                  })}
                </div>
              ) : null}

              {matchedCats.length > 0 ? (
                <div className="mt-1 border-t border-[#EDF4EF] px-4 py-2.5">
                  <p className="mb-1.5 text-[11px] font-semibold uppercase tracking-wide text-[#5D7367]">
                    Danh mục liên quan
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {matchedCats.map((cat, cIdx) => {
                      const optIdx = suggestions.length + cIdx;
                      const isActive = activeIndex === optIdx;
                      return (
                        <Link
                          key={cat.name}
                          id={`${listboxId}-opt-${optIdx}`}
                          role="option"
                          aria-selected={isActive}
                          prefetch={false}
                          href={buildCategoryUrl(cat.name)}
                          onClick={() => {
                            cancelPendingSuggest();
                            closeDropdown();
                            onNavigate?.();
                          }}
                          className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-xs font-medium transition ${
                            isActive
                              ? "border-[#15803D] bg-[#E9F7EE] text-[#0E6B38]"
                              : "border-[#E3EDE7] bg-[#F7FAF8] text-[#2E4638] hover:border-[#B7E4C7] hover:text-[#15803D]"
                          }`}
                        >
                          {cat.name}
                          <span className="text-[#5D7367]">({cat.count})</span>
                        </Link>
                      );
                    })}
                  </div>
                </div>
              ) : null}

              <div className="border-t border-[#E3EDE7] p-1.5">
                <button
                  id={`${listboxId}-opt-${suggestions.length + matchedCats.length}`}
                  role="option"
                  aria-selected={activeIndex === suggestions.length + matchedCats.length}
                  type="button"
                  onClick={() => goFullSearch(trimmed)}
                  className={`flex w-full items-center justify-between rounded-xl px-3 py-2 text-xs font-semibold transition ${
                    activeIndex === suggestions.length + matchedCats.length
                      ? "bg-[#E9F7EE] text-[#15803D]"
                      : "text-[#15803D] hover:bg-[#E9F7EE]"
                  }`}
                >
                  <span>Xem tất cả kết quả cho “{trimmed}”</span>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>
          )}
        </div>
      ) : null}
    </div>
  );
});
