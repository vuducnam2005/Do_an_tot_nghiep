export const RECENTLY_VIEWED_STORAGE_KEY = "sf.recently_viewed.v1";
const RECENTLY_VIEWED_EVENT = "sf:recently-viewed-updated";
const MAX_RECENTLY_VIEWED = 12;

export function readRecentlyViewedSkus(): string[] {
  if (typeof window === "undefined") return [];
  try {
    const raw = window.localStorage.getItem(RECENTLY_VIEWED_STORAGE_KEY);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return Array.from(
      new Set(
        parsed
          .filter((x): x is string => typeof x === "string" && x.trim().length > 0 && x.length <= 128)
          .map((x) => x.trim()),
      ),
    ).slice(0, MAX_RECENTLY_VIEWED);
  } catch {
    return [];
  }
}

export function recordRecentlyViewedSku(sku: string): string[] {
  const clean = sku.trim();
  if (!clean || typeof window === "undefined") return [];
  const prev = readRecentlyViewedSkus();
  const next = [clean, ...prev.filter((s) => s !== clean)].slice(0, MAX_RECENTLY_VIEWED);
  try {
    window.localStorage.setItem(RECENTLY_VIEWED_STORAGE_KEY, JSON.stringify(next));
    window.dispatchEvent(new CustomEvent(RECENTLY_VIEWED_EVENT));
  } catch {
    // Ignore storage quota/privacy restrictions
  }
  return next;
}

export function subscribeRecentlyViewed(onChange: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  const onStorage = (ev: StorageEvent) => {
    if (ev.key === RECENTLY_VIEWED_STORAGE_KEY) onChange();
  };
  const onCustom = () => onChange();
  window.addEventListener("storage", onStorage);
  window.addEventListener(RECENTLY_VIEWED_EVENT, onCustom);
  return () => {
    window.removeEventListener("storage", onStorage);
    window.removeEventListener(RECENTLY_VIEWED_EVENT, onCustom);
  };
}
