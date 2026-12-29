"use client";

import { useState } from "react";
import { Bell, BellCheck, Loader2 } from "lucide-react";
import { sfFetch, type BackInStockAlertResponse } from "@/lib/api";
import { useStorefront } from "./storefront-provider";

const REGISTERED_KEY = "sf.bis_registered.v1";
const SESSION_KEY = "sf.bis_session.v1";

function getOrCreateAnonSessionKey(): string {
  if (typeof window === "undefined") return "anon-ssr";
  try {
    const existing = window.localStorage.getItem(SESSION_KEY);
    if (existing && existing.length >= 8) return existing;
    const generated =
      typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
        ? `bis_${crypto.randomUUID().replace(/-/g, "")}`
        : `bis_${Math.random().toString(36).slice(2)}${Date.now().toString(36)}`;
    window.localStorage.setItem(SESSION_KEY, generated);
    return generated;
  } catch {
    return "bis_session_fallback";
  }
}

function readRegisteredSet(): Set<string> {
  if (typeof window === "undefined") return new Set();
  try {
    const raw = window.sessionStorage.getItem(REGISTERED_KEY);
    if (!raw) return new Set();
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return new Set();
    return new Set(parsed.filter((x): x is string => typeof x === "string"));
  } catch {
    return new Set();
  }
}

function persistRegisteredKey(entryKey: string): void {
  if (typeof window === "undefined") return;
  try {
    const cur = readRegisteredSet();
    cur.add(entryKey);
    window.sessionStorage.setItem(REGISTERED_KEY, JSON.stringify(Array.from(cur).slice(-60)));
  } catch {
    // Ignore storage quota errors
  }
}

export function BackInStockButton({
  sku,
  productName,
  locationId,
  variant = "compact",
  className = "",
}: {
  sku: string;
  productName: string;
  locationId?: string | null;
  variant?: "compact" | "full";
  className?: string;
}) {
  const { selectedLocationId, stores, showToast } = useStorefront();
  const effectiveLocationId = locationId || selectedLocationId || stores[0]?.location_id || "";
  const entryKey = `${sku}::${effectiveLocationId}`;

  const [registeredKeys, setRegisteredKeys] = useState<string[]>(() => Array.from(readRegisteredSet()));
  const [busy, setBusy] = useState(false);
  const [ringTick, setRingTick] = useState(0);

  const isRegistered = Boolean(effectiveLocationId) && registeredKeys.includes(entryKey);

  const handleRegister = async (e: React.MouseEvent<HTMLButtonElement>) => {
    e.preventDefault();
    e.stopPropagation();
    if (busy || !effectiveLocationId) return;
    if (isRegistered) {
      setRingTick((t) => t + 1);
      showToast("Bạn đã đăng ký nhận thông báo khi sản phẩm này về hàng.", "success");
      return;
    }
    setBusy(true);
    try {
      const res = await sfFetch<BackInStockAlertResponse>("alerts/back-in-stock", {
        method: "POST",
        body: JSON.stringify({
          product_sku: sku,
          location_id: effectiveLocationId,
          session_key: getOrCreateAnonSessionKey(),
        }),
      });
      persistRegisteredKey(entryKey);
      setRegisteredKeys((prev) => (prev.includes(entryKey) ? prev : [...prev, entryKey]));
      setRingTick((t) => t + 1);
      showToast(res.message_vi, "success");
    } catch (err) {
      showToast(
        err instanceof Error ? err.message : "Chưa thể đăng ký thông báo lúc này. Bạn thử lại nhé.",
        "error",
      );
    } finally {
      setBusy(false);
    }
  };

  if (!effectiveLocationId) return null;

  if (variant === "full") {
    return (
      <button
        type="button"
        disabled={busy}
        data-testid="bis-notify-button"
        aria-label={
          isRegistered
            ? `Đã đăng ký nhận thông báo khi ${productName} có hàng`
            : `Nhận thông báo khi ${productName} có hàng`
        }
        onClick={(e) => void handleRegister(e)}
        className={`inline-flex min-h-[44px] w-full items-center justify-center gap-2 rounded-xl border px-4 py-2.5 text-sm font-bold transition active:scale-[0.97] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] disabled:opacity-60 ${
          isRegistered
            ? "border-[#86EFAC] bg-[#ECFDF5] text-[#15803D]"
            : "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309] hover:border-[#F59E0B] hover:bg-[#FEF3C7]"
        } ${className}`}
      >
        {busy ? (
          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
        ) : isRegistered ? (
          <BellCheck key={`bc-${ringTick}`} className="sf-bell-ring h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
        ) : (
          <Bell key={`b-${ringTick}`} className={`h-4 w-4 shrink-0 ${ringTick > 0 ? "sf-bell-ring" : ""}`} aria-hidden="true" />
        )}
        <span>{isRegistered ? "Đã đăng ký nhận thông báo" : "Báo tôi khi có hàng"}</span>
      </button>
    );
  }

  return (
    <button
      type="button"
      disabled={busy}
      data-testid="card-bis-notify"
      aria-label={
        isRegistered
          ? `Đã đăng ký nhận thông báo cho ${productName}`
          : `Báo tôi khi ${productName} có hàng`
      }
      onClick={(e) => void handleRegister(e)}
      className={`inline-flex min-h-[36px] w-full items-center justify-center gap-1.5 rounded-xl border px-2.5 text-[12px] font-semibold transition active:scale-[0.96] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] disabled:opacity-60 ${
        isRegistered
          ? "border-[#86EFAC] bg-[#ECFDF5] text-[#15803D]"
          : "border-[#FDE68A] bg-[#FFFBEB] text-[#B45309] hover:border-[#F59E0B] hover:bg-[#FEF3C7]"
      } ${className}`}
    >
      {busy ? (
        <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin" aria-hidden="true" />
      ) : isRegistered ? (
        <BellCheck key={`cbc-${ringTick}`} className="sf-bell-ring h-3.5 w-3.5 shrink-0 text-[#15803D]" aria-hidden="true" />
      ) : (
        <Bell key={`cb-${ringTick}`} className={`h-3.5 w-3.5 shrink-0 ${ringTick > 0 ? "sf-bell-ring" : ""}`} aria-hidden="true" />
      )}
      <span className="truncate">{isRegistered ? "Đã đăng ký thông báo" : "Báo khi có hàng"}</span>
    </button>
  );
}
