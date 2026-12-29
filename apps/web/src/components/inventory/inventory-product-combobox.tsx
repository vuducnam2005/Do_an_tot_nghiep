"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";
import { Check, ChevronDown, Loader2, Search } from "lucide-react";
import { fetchProducts } from "@/lib/api/client";
import { cn } from "@/lib/utils";

export interface InventoryProductOption {
  external_product_id: string;
  product_code?: string | null;
  product_name: string;
}

function normalizeSearchVi(raw: string): string {
  return raw
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .replace(/đ/g, "d")
    .replace(/Đ/g, "d")
    .toLowerCase()
    .trim();
}

interface InventoryProductComboboxProps {
  value: string;
  onChange: (externalProductId: string) => void;
  initialOptions?: readonly InventoryProductOption[];
  testId?: string;
  placeholder?: string;
}

export function InventoryProductCombobox({
  value,
  onChange,
  initialOptions = [],
  testId,
  placeholder = "Tìm tên hoặc mã sản phẩm...",
}: InventoryProductComboboxProps) {
  const listboxId = useId();
  const rootRef = useRef<HTMLDivElement | null>(null);
  const searchInputRef = useRef<HTMLInputElement | null>(null);

  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [remoteOptions, setRemoteOptions] = useState<InventoryProductOption[]>([]);
  const [selectedCache, setSelectedCache] = useState<InventoryProductOption | null>(null);

  const mergedOptions = useMemo(() => {
    const map = new Map<string, InventoryProductOption>();
    for (const opt of remoteOptions) {
      map.set(opt.external_product_id, opt);
    }
    const qNorm = normalizeSearchVi(query);
    for (const opt of initialOptions) {
      if (map.has(opt.external_product_id)) continue;
      const haystack = normalizeSearchVi(
        `${opt.product_name} ${opt.product_code ?? ""} ${opt.external_product_id}`,
      );
      if (!qNorm || haystack.includes(qNorm)) {
        map.set(opt.external_product_id, opt);
      }
    }
    return Array.from(map.values()).slice(0, 30);
  }, [initialOptions, query, remoteOptions]);

  const currentSelected = useMemo(() => {
    if (!value) return null;
    if (selectedCache && selectedCache.external_product_id === value) {
      return selectedCache;
    }
    return (
      mergedOptions.find((o) => o.external_product_id === value) ??
      initialOptions.find((o) => o.external_product_id === value) ?? {
        external_product_id: value,
        product_name: value,
      }
    );
  }, [initialOptions, mergedOptions, selectedCache, value]);

  useEffect(() => {
    if (!open) return;
    const onDocClick = (event: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onDocClick);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const timer = window.setTimeout(async () => {
      setLoading(true);
      try {
        const res = await fetchProducts(
          {
            q: query.trim(),
            status: "ACTIVE",
            page: 1,
            pageSize: 25,
          },
          controller.signal,
        );
        if (!controller.signal.aborted) {
          setRemoteOptions(
            res.items.map((it) => ({
              external_product_id: it.external_product_id,
              product_code: it.product_code,
              product_name: it.product_name,
            })),
          );
        }
      } catch {
        // Keep initial options available if search request fails transiently.
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
        }
      }
    }, 200);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [open, query]);

  return (
    <div ref={rootRef} className="relative mt-1">
      <button
        type="button"
        role="combobox"
        aria-expanded={open}
        aria-controls={listboxId}
        data-testid={testId}
        onClick={() => {
          setOpen((prev) => {
            const next = !prev;
            if (next) {
              window.setTimeout(() => searchInputRef.current?.focus(), 0);
            }
            return next;
          });
        }}
        className="flex min-h-[38px] w-full cursor-pointer items-center justify-between gap-2 rounded-lg border border-border bg-surface px-3 py-1.5 text-left text-sm text-on-surface transition-colors hover:border-border-strong focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
      >
        <span className="min-w-0 truncate">
          {currentSelected
            ? `${currentSelected.product_name} (${currentSelected.product_code || currentSelected.external_product_id})`
            : "Chọn sản phẩm..."}
        </span>
        <ChevronDown
          className={cn(
            "h-4 w-4 shrink-0 text-text-muted transition-transform",
            open ? "rotate-180" : "",
          )}
          aria-hidden="true"
        />
      </button>

      {open ? (
        <div className="absolute left-0 right-0 z-40 mt-1 rounded-xl border border-border-strong bg-surface p-2 shadow-lg">
          <div className="relative">
            <Search
              className="pointer-events-none absolute top-1/2 left-2.5 h-3.5 w-3.5 -translate-y-1/2 text-text-muted"
              aria-hidden="true"
            />
            <input
              ref={searchInputRef}
              type="search"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={placeholder}
              aria-label="Tìm sản phẩm trong danh mục"
              data-testid={testId ? `${testId}-search` : undefined}
              className="h-8 w-full rounded-lg border border-border bg-neutral/60 pr-7 pl-8 text-xs text-on-surface placeholder:text-text-muted focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            />
            {loading ? (
              <Loader2
                className="absolute top-1/2 right-2.5 h-3.5 w-3.5 -translate-y-1/2 animate-spin text-primary"
                aria-hidden="true"
              />
            ) : null}
          </div>

          <ul
            id={listboxId}
            role="listbox"
            className="mt-1.5 max-h-56 divide-y divide-border/50 overflow-y-auto text-xs"
          >
            {mergedOptions.length === 0 ? (
              <li className="px-2.5 py-3 text-center text-text-muted">
                {loading ? "Đang tìm sản phẩm..." : "Không tìm thấy sản phẩm phù hợp."}
              </li>
            ) : (
              mergedOptions.map((opt) => {
                const isSelected = opt.external_product_id === value;
                return (
                  <li key={opt.external_product_id} role="option" aria-selected={isSelected}>
                    <button
                      type="button"
                      onClick={() => {
                        setSelectedCache(opt);
                        onChange(opt.external_product_id);
                        setOpen(false);
                      }}
                      className={cn(
                        "flex w-full cursor-pointer items-center justify-between gap-2 rounded-md px-2.5 py-2 text-left transition-colors hover:bg-neutral",
                        isSelected ? "bg-primary-soft/60 font-semibold text-primary" : "text-on-surface",
                      )}
                    >
                      <span className="min-w-0 truncate">
                        {opt.product_name}{" "}
                        <span className="font-mono text-[11px] font-semibold text-primary">
                          ({opt.product_code || opt.external_product_id})
                        </span>
                      </span>
                      {isSelected ? (
                        <Check className="h-3.5 w-3.5 shrink-0 text-primary" aria-hidden="true" />
                      ) : null}
                    </button>
                  </li>
                );
              })
            )}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
