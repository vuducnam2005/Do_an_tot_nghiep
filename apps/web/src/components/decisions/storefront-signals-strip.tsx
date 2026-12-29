"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  AlertCircle,
  ArrowRight,
  Bell,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  Loader2,
  SearchX,
} from "lucide-react";
import { adminFetch } from "@/components/website-admin/api";
import type {
  DemandSignalsResponse,
  ExpiryMarkdownListResponse,
  ExpiryMarkdownOfferItem,
} from "@/components/website-admin/closed-loop-panel";
import { formatVnd } from "@/components/website-admin/labels";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { cn } from "@/lib/utils";

export function StorefrontSignalsStrip({
  locationId,
  canApprove,
  canPropose,
}: {
  locationId: string | null;
  canApprove: boolean;
  canPropose: boolean;
}) {
  const [signals, setSignals] = useState<DemandSignalsResponse | null>(null);
  const [expiry, setExpiry] = useState<ExpiryMarkdownListResponse | null>(null);
  const [open, setOpen] = useState(false);
  const [refreshTick, setRefreshTick] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const triggerReload = useCallback(() => {
    setError(null);
    setRefreshTick((t) => t + 1);
  }, []);

  useRealtimeDomains(
    [
      "customers_reviews",
      "inventory",
      "promotions_vouchers",
      "decisions_alerts",
      "products_pricing",
    ],
    triggerReload,
    { debounceMs: 350 },
  );

  useEffect(() => {
    let active = true;
    const qs = new URLSearchParams({ days: "30" });
    const expQs = new URLSearchParams();
    if (locationId) {
      qs.set("location_id", locationId);
      expQs.set("location_id", locationId);
    }
    Promise.all([
      adminFetch<DemandSignalsResponse>(`/api/v1/commerce/admin/demand-signals?${qs.toString()}`),
      adminFetch<ExpiryMarkdownListResponse>(
        `/api/v1/commerce/admin/expiry-markdowns${expQs.toString() ? `?${expQs.toString()}` : ""}`,
      ),
    ])
      .then(([sigRes, expRes]) => {
        if (!active) return;
        setSignals(sigRes);
        setExpiry(expRes);
        setError(null);
      })
      .catch((err) => {
        if (!active) return;
        setError(
          err instanceof Error ? err.message : "Không thể tải tín hiệu từ cửa hàng trực tuyến.",
        );
      });
    return () => {
      active = false;
    };
  }, [locationId, refreshTick]);

  const handleApprove = async (offer: ExpiryMarkdownOfferItem) => {
    setBusyId(offer.offer_id);
    setNotice(null);
    try {
      await adminFetch(
        `/api/v1/commerce/admin/expiry-markdowns/${encodeURIComponent(offer.offer_id)}/approve`,
        {
          method: "POST",
          body: JSON.stringify({ discount_pct: offer.discount_pct }),
        },
      );
      setNotice(`Đã duyệt xuất bản xả lô ${offer.lot_code} (-${Math.round(offer.discount_pct)}%) lên cửa hàng trực tuyến.`);
      triggerReload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể duyệt đề xuất xả lô.");
    } finally {
      setBusyId(null);
    }
  };

  const handleQuickPropose = async () => {
    setBusyId("propose");
    setNotice(null);
    try {
      const res = await adminFetch<{ created_count: number }>(
        "/api/v1/commerce/admin/expiry-markdowns/propose",
        {
          method: "POST",
          body: JSON.stringify({ location_id: locationId, max_days_to_expiry: 30 }),
        },
      );
      setNotice(`Đã tạo ${res.created_count} đề xuất xả lô cận hạn mới.`);
      triggerReload();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể quét lô cận hạn.");
    } finally {
      setBusyId(null);
    }
  };

  // An extra source of ideas: it takes room above the decisions only when it has something to say
  if (!error && !signals && !expiry) return null;

  if (error) {
    return (
      <div className="tone-red flex items-center justify-between gap-2 rounded-2xl border border-[var(--tone)] bg-[var(--tone-soft)] px-4 py-2.5 text-xs text-[var(--tone-text)]">
        <span className="flex items-center gap-1.5">
          <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          {error}
        </span>
        <button type="button" onClick={triggerReload} className="font-bold underline">
          Thử lại
        </button>
      </div>
    );
  }

  const pendingExpiry = (expiry?.items ?? []).filter((it) => it.status === "PROPOSED");
  const eligibleLots = expiry?.summary.eligible_unproposed_lots ?? 0;
  const bisList = signals?.back_in_stock_signals ?? [];
  const missList = signals?.search_miss_signals ?? [];

  const facts = [
    pendingExpiry.length ? `${pendingExpiry.length} lô cận hạn chờ duyệt` : null,
    eligibleLots ? `${eligibleLots} lô cận hạn chưa có đề xuất` : null,
    bisList.length ? `${bisList.length} mặt hàng có khách chờ` : null,
    missList.length ? `${missList.length} từ khóa khách tìm chưa có` : null,
  ].filter((fact) => fact !== null);
  const nothing = !pendingExpiry.length && !bisList.length && !missList.length;
  if (nothing && !notice && !(canPropose && eligibleLots > 0)) return null;

  return (
    <section
      data-testid="decisions-storefront-signals"
      aria-label="Tín hiệu nhu cầu và xả lô từ kênh trực tuyến"
      className="space-y-3 rounded-2xl border border-border bg-surface p-4"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-bold text-on-surface">
            Tín hiệu từ cửa hàng trực tuyến và lô cận hạn
          </h2>
          <p className="text-xs text-text-secondary">{facts.join(" · ")}</p>
        </div>
        <div className="flex items-center gap-2">
          {canPropose && eligibleLots > 0 ? (
            <button
              type="button"
              disabled={busyId === "propose"}
              onClick={() => void handleQuickPropose()}
              className="tone-amber inline-flex h-8 cursor-pointer items-center gap-1.5 rounded-lg border border-[var(--tone)] bg-[var(--tone-soft)] px-2.5 text-xs font-bold text-[var(--tone-text)] disabled:opacity-60"
            >
              {busyId === "propose" ? (
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              ) : (
                <CalendarClock className="h-3.5 w-3.5" aria-hidden="true" />
              )}
              Quét {eligibleLots} lô cận hạn
            </button>
          ) : null}
          {nothing ? null : (
            <button
              type="button"
              aria-expanded={open}
              onClick={() => setOpen((was) => !was)}
              className="inline-flex h-8 cursor-pointer items-center gap-1 rounded-lg border border-border-strong px-2.5 text-xs font-semibold text-on-surface hover:bg-neutral"
            >
              {open ? "Thu gọn" : "Xem và duyệt"}
              <ChevronDown
                className={cn("h-3.5 w-3.5 transition-transform", open && "rotate-180")}
                aria-hidden="true"
              />
            </button>
          )}
        </div>
      </div>

      {notice ? (
        <p className="tone-green flex items-center gap-1.5 rounded-xl border border-[var(--tone)] bg-[var(--tone-soft)] px-3 py-2 text-xs font-semibold text-[var(--tone-text)]">
          <CheckCircle2 className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          {notice}
        </p>
      ) : null}

      {nothing || !open ? null : (
        <div className="space-y-2.5">
          <div className="grid grid-cols-1 gap-2.5 lg:auto-cols-fr lg:grid-flow-col lg:grid-cols-none">
            {/* Lots near their date, waiting for approval */}
            {pendingExpiry.length > 0 ? (
              <div className="tone-amber min-w-0 space-y-2 rounded-xl border border-border bg-[var(--tone-soft)] p-3">
                <p className="flex items-center gap-1.5 text-xs font-bold text-[var(--tone-text)]">
                  <CalendarClock className="h-3.5 w-3.5 text-warning" aria-hidden="true" />
                  Xả lô cận hạn chờ duyệt ({pendingExpiry.length})
                </p>
                <div className="space-y-2">
                  {pendingExpiry.slice(0, 5).map((offer) => (
                    <div
                      key={offer.offer_id}
                      className="flex items-center justify-between gap-2 rounded-lg border border-border bg-surface px-2.5 py-2 text-xs"
                    >
                      <div className="min-w-0">
                        <p className="truncate font-semibold text-on-surface">{offer.product_name}</p>
                        <p className="text-[11px] text-text-secondary tabular-nums">
                          {offer.location_name} · HSD {offer.expiry_date_display} · {formatVnd(offer.markdown_price_vnd)} (-{Math.round(offer.discount_pct)}%)
                        </p>
                      </div>
                      {canApprove ? (
                        <button
                          type="button"
                          disabled={busyId === offer.offer_id}
                          onClick={() => void handleApprove(offer)}
                          className="inline-flex h-7 shrink-0 items-center gap-1 cursor-pointer rounded-md bg-primary px-2 text-[11px] font-bold text-on-primary hover:bg-primary-hover disabled:opacity-60"
                        >
                          {busyId === offer.offer_id ? (
                            <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                          ) : (
                            "Duyệt"
                          )}
                        </button>
                      ) : null}
                    </div>
                  ))}
                </div>
              </div>
            ) : null}

            {/* Back-in-Stock missed demand */}
            {bisList.length > 0 ? (
              <div className="min-w-0 space-y-2 rounded-xl border border-border bg-surface-subtle p-3">
                <p className="flex items-center gap-1.5 text-xs font-bold text-on-surface">
                  <Bell className="h-3.5 w-3.5 text-warning" aria-hidden="true" />
                  Khách chờ hàng về ({bisList.length})
                </p>
                <div className="space-y-2">
                  {bisList.slice(0, 3).map((sig) => (
                    <div
                      key={`${sig.location_id}-${sig.product_id}`}
                      className="rounded-lg border border-border bg-surface px-2.5 py-2 text-xs"
                    >
                      <p className="font-semibold text-on-surface">{sig.action_summary_vi}</p>
                      <Link
                        href={sig.action_href}
                        className="mt-1 inline-flex items-center gap-1 text-[11px] font-bold text-primary hover:underline"
                      >
                        {sig.recommended_action === "TRANSFER" ? "Mở điều chuyển" : "Mở nhập hàng"}
                        <ArrowRight className="h-3 w-3" aria-hidden="true" />
                      </Link>
                    </div>
                  ))}
                </div>
              </div>
            ) : null}

            {/* Top zero-result searches */}
            {missList.length > 0 ? (
              <div className="min-w-0 space-y-2 rounded-xl border border-border bg-surface-subtle p-3">
                <p className="flex items-center gap-1.5 text-xs font-bold text-on-surface">
                  <SearchX className="h-3.5 w-3.5 text-warning" aria-hidden="true" />
                  Từ khóa khách tìm chưa có ({missList.length})
                </p>
                <div className="flex flex-wrap gap-1.5">
                  {missList.slice(0, 6).map((m) => (
                    <span
                      key={m.query_normalized}
                      className="inline-flex items-center gap-1 rounded-full border border-border bg-surface px-2.5 py-1 text-[11px] font-medium text-on-surface"
                    >
                      <span>{m.query_display}</span>
                      <span className="font-bold text-on-surface tabular-nums">({m.miss_count})</span>
                    </span>
                  ))}
                </div>
              </div>
            ) : null}
          </div>
          <Link
            href="/website-admin?section=closed_loop"
            className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline"
          >
            Xem tất cả ở Quản lý trang bán hàng
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      )}
    </section>
  );
}
