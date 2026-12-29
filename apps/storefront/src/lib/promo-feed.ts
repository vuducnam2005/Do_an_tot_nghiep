import { useEffect, useState } from "react";
import {
  sfFetch,
  type ActivePromotionItem,
  type PublicBundlesResponse,
  type PublicExpiryDealItem,
  type PublicExpiryDealsResponse,
  type PublicShoppableBundle,
  type PublicVoucherItem,
  type PublicVoucherWalletResponse,
  type SaleCatalogResponse,
} from "@/lib/api";

/** Everything the shop is really running right now. A source that fails is simply left out. */
export interface PromoFeed {
  vouchers: PublicVoucherItem[];
  bundles: PublicShoppableBundle[];
  expiryDeals: PublicExpiryDealItem[];
  campaigns: ActivePromotionItem[];
  maxDiscountPct: number;
}

const FRESH_MS = 60_000;
const START_DELAY_MS = 900;
const EMPTY_FEED: PromoFeed = { vouchers: [], bundles: [], expiryDeals: [], campaigns: [], maxDiscountPct: 0 };

type FeedListener = (feed: PromoFeed) => void;

interface SharedFeed {
  key: string;
  loadedAt: number;
  feed: PromoFeed;
  pending: number;
  listeners: Set<FeedListener>;
}

// The ticker and the home spotlight ask for the same data; they share one set of requests.
let shared: SharedFeed | null = null;

export function invalidatePromoFeedCache(): void {
  shared = null;
}

function startFeed(key: string, locationId: string): SharedFeed {
  const at = locationId ? `location_id=${encodeURIComponent(locationId)}` : "";
  const entry: SharedFeed = { key, loadedAt: Date.now(), feed: EMPTY_FEED, pending: 4, listeners: new Set() };

  const add = <T>(request: Promise<T>, pick: (value: T) => Partial<PromoFeed>) => {
    void request
      .then((value) => {
        entry.feed = { ...entry.feed, ...pick(value) };
      })
      // A source that fails is left out; the others still show.
      .catch(() => {})
      .finally(() => {
        entry.pending -= 1;
        entry.listeners.forEach((notify) => notify(entry.feed));
      });
  };
  add(sfFetch<PublicVoucherWalletResponse>(`vouchers?subtotal_vnd=0&${at}`), (r) => ({ vouchers: r.vouchers }));
  add(sfFetch<PublicBundlesResponse>(`bundles?${at}`), (r) => ({ bundles: r.bundles }));
  add(sfFetch<PublicExpiryDealsResponse>(`expiry-deals?limit=6&${at}`), (r) => ({ expiryDeals: r.items }));
  add(sfFetch<SaleCatalogResponse>(`sale?page=1&page_size=1&${at}`), (r) => ({
    campaigns: r.active_campaigns,
    maxDiscountPct: r.max_discount_pct,
  }));
  return entry;
}

/**
 * `null` until data arrives. By default the feed is handed over once, complete. With `progressive`
 * every source shows as soon as it answers, for places with a fixed layout that need not wait.
 */
export function usePromoFeed({
  locationId,
  ready,
  refreshTick,
  progressive = false,
}: {
  locationId: string;
  ready: boolean;
  refreshTick: number;
  progressive?: boolean;
}): PromoFeed | null {
  const [feed, setFeed] = useState<PromoFeed | null>(null);

  useEffect(() => {
    if (!ready) return;
    let stop: (() => void) | null = null;
    // Initial mount yields slightly to primary product shelves; live refresh ticks execute swiftly.
    const delay = refreshTick > 0 ? 60 : START_DELAY_MS;
    const timer = window.setTimeout(() => {
      const key = `${locationId}:${refreshTick}`;
      if (!shared || shared.key !== key || Date.now() - shared.loadedAt > FRESH_MS) {
        shared = startFeed(key, locationId);
      }
      const source = shared;
      const publish: FeedListener = (next) => {
        if (progressive || source.pending === 0) setFeed(next);
      };
      source.listeners.add(publish);
      stop = () => source.listeners.delete(publish);
      if (source.pending < 4) publish(source.feed);
    }, delay);
    return () => {
      window.clearTimeout(timer);
      stop?.();
    };
  }, [ready, locationId, refreshTick, progressive]);

  return feed;
}

export function isOpenVoucher(voucher: PublicVoucherItem): boolean {
  return !voucher.is_exhausted && (voucher.claim_state === "CAN_CLAIM" || voucher.claim_state === "SAVED");
}
