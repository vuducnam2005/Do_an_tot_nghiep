"use client";

import { useEffect, useRef } from "react";
import Link from "next/link";
import { ArrowDownLeft, ArrowRight, ArrowUpRight, Equal, Minus, Scale } from "lucide-react";
import { RollingNumber } from "@/components/dashboard/live-figures";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchPurchasingCashflowSummary } from "@/lib/api/client";
import { formatCurrencyVnd } from "@/lib/formatters/retail";
import { useRequest } from "@/lib/use-request";
import { cn } from "@/lib/utils";
import type { CashflowPeriodPreset } from "@/types/purchasing";

interface OperatingCashflowStripProps {
  enabled: boolean;
  /** The page does not know yet whether this row is shown: keeps its place so nothing jumps. */
  waiting?: boolean;
  startDate?: string | null;
  endDate?: string | null;
  preset?: CashflowPeriodPreset;
  locationId?: string | null;
  /** Changes whenever upstream live SSE or manual refresh brings new figures; triggers silent reload without skeleton flash. */
  liveSyncToken?: string | number | null;
  /** Enables smooth rolling numbers & live indicator badge when viewing Today real-time mode. */
  liveMode?: boolean;
  /** Hide the /purchasing action link when already rendered inside /purchasing. */
  hideActionLink?: boolean;
}

/** Compact operating cashflow reconciliation strip (Sales Cash In - Purchasing Cash Out = Net Cashflow). */
export function OperatingCashflowStrip({
  enabled,
  waiting = false,
  startDate,
  endDate,
  preset = "30d",
  locationId,
  liveSyncToken = null,
  liveMode = false,
  hideActionLink = false,
}: OperatingCashflowStripProps) {
  const key = enabled
    ? JSON.stringify({ startDate: startDate ?? null, endDate: endDate ?? null, preset, locationId: locationId ?? null })
    : null;

  const { data, error, reload } = useRequest(
    key,
    (signal) =>
      fetchPurchasingCashflowSummary(
        {
          startDate: startDate ?? undefined,
          endDate: endDate ?? undefined,
          preset: startDate || endDate ? "custom" : preset,
          locationId: locationId ?? undefined,
          bypassCache: true,
        },
        signal,
      ),
    "Không tải được đối chiếu dòng tiền.",
    "operating-cashflow-strip",
  );

  // Silent real-time refetch whenever liveSyncToken advances (new sale, online receipt, return, supplier payment, or refresh button).
  const lastSyncRef = useRef<{ key: string | null; token: string | number | null }>({
    key,
    token: liveSyncToken,
  });
  useEffect(() => {
    if (!enabled || key === null) {
      lastSyncRef.current = { key, token: liveSyncToken };
      return;
    }
    const prev = lastSyncRef.current;
    if (prev.key !== key) {
      // Base key already changed so useRequest is already fetching the new period/store.
      lastSyncRef.current = { key, token: liveSyncToken };
      return;
    }
    if (liveSyncToken !== null && liveSyncToken !== prev.token) {
      lastSyncRef.current = { key, token: liveSyncToken };
      reload();
    }
  }, [enabled, key, liveSyncToken, reload]);

  if (error || (!enabled && !waiting)) return null;

  if (!data) {
    return <Skeleton className="h-[398px] w-full rounded-xl md:h-[170px]" />;
  }

  const cashIn = Math.max(0, Math.round(Number(data.sales_cash_in_vnd || "0")));
  const cashOut = Math.max(0, Math.round(Number(data.purchase_cash_out_vnd || "0")));
  const netCash = Math.round(Number(data.net_operating_cashflow_vnd || "0"));
  const payable = Math.round(Number(data.outstanding_payable_vnd || "0"));
  const isPositiveNet = netCash >= 0;
  const scopeKey = `${preset}|${startDate ?? ""}|${endDate ?? ""}|${locationId ?? ""}`;

  return (
    <section
      aria-label="Dòng tiền vận hành thực tế trong kỳ"
      data-testid="operating-cashflow-strip"
      className="rounded-xl border border-border bg-surface p-4 shadow-[0_1px_3px_rgba(16,42,67,0.05)]"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-primary-soft text-primary">
            <Scale className="h-4 w-4" aria-hidden="true" />
          </span>
          <h2 className="text-sm font-semibold text-on-surface">
            Dòng tiền vận hành thực tế trong kỳ
          </h2>
          {liveMode ? (
            <span
              data-testid="cashflow-live-badge"
              className="inline-flex items-center gap-1 rounded-full border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[11px] font-semibold text-emerald-700"
            >
              <span className="h-1.5 w-1.5 rounded-full bg-emerald-500 animate-pulse" aria-hidden="true" />
              Trực tiếp
            </span>
          ) : null}
          {payable > 0 ? (
            <span className="inline-flex items-center rounded-full border border-violet-200 bg-violet-50 px-2.5 py-0.5 text-[11px] font-semibold text-violet-800 tabular-nums">
              Công nợ NCC: {formatCurrencyVnd(payable)}
            </span>
          ) : null}
        </div>
        {hideActionLink ? null : (
          <Link
            href={
              locationId
                ? `/purchasing?locationId=${encodeURIComponent(locationId)}`
                : "/purchasing"
            }
            className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline"
          >
            Nhập hàng &amp; Sổ phiếu chi
            <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        )}
      </div>

      <div className="mt-3 grid grid-cols-1 items-center gap-2.5 md:grid-cols-[1fr_auto_1fr_auto_1fr]">
        {/* Cash In */}
        <div
          data-testid="cashflow-cash-in"
          className="rounded-lg border border-emerald-200/80 bg-emerald-50/60 px-3.5 py-2.5 tabular-nums"
        >
          <div className="flex items-center justify-between text-xs font-medium text-emerald-800">
            <span>Tiền thu bán hàng (+)</span>
            <ArrowDownLeft className="h-3.5 w-3.5" aria-hidden="true" />
          </div>
          <p className="mt-1 text-lg font-bold text-emerald-900 whitespace-nowrap">
            {liveMode ? (
              <RollingNumber
                value={cashIn}
                scopeKey={`${scopeKey}|in`}
                format={(v) => `+${formatCurrencyVnd(Math.max(0, v))}`}
              />
            ) : (
              `+${formatCurrencyVnd(cashIn)}`
            )}
          </p>
        </div>

        <div className="hidden justify-center text-text-muted md:flex" aria-hidden="true">
          <Minus className="h-4 w-4" />
        </div>

        {/* Cash Out */}
        <div
          data-testid="cashflow-cash-out"
          className="rounded-lg border border-amber-200/90 bg-amber-50/70 px-3.5 py-2.5 tabular-nums"
        >
          <div className="flex items-center justify-between text-xs font-medium text-amber-900">
            <span>Tiền chi nhập hàng (−)</span>
            <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
          </div>
          <p className="mt-1 text-lg font-bold text-amber-900 whitespace-nowrap">
            {liveMode ? (
              <RollingNumber
                value={cashOut}
                scopeKey={`${scopeKey}|out`}
                format={(v) => `−${formatCurrencyVnd(Math.max(0, v))}`}
              />
            ) : (
              `−${formatCurrencyVnd(cashOut)}`
            )}
          </p>
        </div>

        <div className="hidden justify-center text-text-muted md:flex" aria-hidden="true">
          <Equal className="h-4 w-4" />
        </div>

        {/* Net Operating Cashflow */}
        <div
          data-testid="cashflow-net"
          className={cn(
            "rounded-lg border px-3.5 py-2.5 tabular-nums",
            isPositiveNet
              ? "border-teal-200 bg-teal-50/70"
              : "border-rose-200 bg-rose-50/70",
          )}
        >
          <div
            className={cn(
              "flex items-center justify-between text-xs font-semibold",
              isPositiveNet ? "text-teal-900" : "text-rose-900",
            )}
          >
            <span>Dòng tiền thuần</span>
            <span>{isPositiveNet ? "Dương" : "Âm (đang nhập vốn hàng)"}</span>
          </div>
          <p
            className={cn(
              "mt-1 text-lg font-bold whitespace-nowrap",
              isPositiveNet ? "text-teal-900" : "text-rose-800",
            )}
          >
            {liveMode ? (
              <RollingNumber
                value={netCash}
                scopeKey={`${scopeKey}|net`}
                format={(v) =>
                  `${v > 0 ? "+" : v < 0 ? "−" : ""}${formatCurrencyVnd(Math.abs(v))}`
                }
              />
            ) : (
              <>
                {netCash > 0 ? "+" : netCash < 0 ? "−" : ""}
                {formatCurrencyVnd(Math.abs(netCash))}
              </>
            )}
          </p>
        </div>
      </div>

      <p className="mt-2.5 text-xs text-text-secondary">
        Tiền chi nhập hàng được trừ vào dòng tiền thực chi; lãi gộp phía trên tính theo giá vốn của lượng hàng thực tế đã bán ra.
      </p>
    </section>
  );
}
