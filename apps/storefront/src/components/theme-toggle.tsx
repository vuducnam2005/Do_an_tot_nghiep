"use client";

import { useEffect, useSyncExternalStore } from "react";
import { Monitor, Moon, Sun } from "lucide-react";

export type ThemePreference = "system" | "light" | "dark";

export const STOREFRONT_THEME_STORAGE_KEY = "sf.theme";

function resolveIsDark(pref: ThemePreference): boolean {
  if (pref === "dark") return true;
  if (pref === "light") return false;
  if (typeof window === "undefined") return false;
  return window.matchMedia("(prefers-color-scheme: dark)").matches;
}

function applyThemeToDocument(pref: ThemePreference): void {
  if (typeof document === "undefined") return;
  const isDark = resolveIsDark(pref);
  const root = document.documentElement;
  root.classList.toggle("dark", isDark);
  root.style.colorScheme = isDark ? "dark" : "light";
  root.dataset.themePref = pref;
}

function readStoredPreference(): ThemePreference {
  if (typeof window === "undefined") return "system";
  try {
    const raw = window.localStorage.getItem(STOREFRONT_THEME_STORAGE_KEY);
    if (raw === "light" || raw === "dark" || raw === "system") return raw;
  } catch {
    // Ignore storage read errors in private contexts
  }
  return "system";
}

function writeStoredPreference(pref: ThemePreference): void {
  try {
    window.localStorage.setItem(STOREFRONT_THEME_STORAGE_KEY, pref);
  } catch {
    // Ignore storage write errors
  }
}

function subscribeTheme(onStoreChange: () => void): () => void {
  if (typeof window === "undefined") return () => {};
  const media = window.matchMedia("(prefers-color-scheme: dark)");
  const onMediaChange = () => {
    if (readStoredPreference() === "system") {
      applyThemeToDocument("system");
    }
    onStoreChange();
  };
  const onStorage = (e: StorageEvent) => {
    if (e.key === STOREFRONT_THEME_STORAGE_KEY) {
      applyThemeToDocument(readStoredPreference());
      onStoreChange();
    }
  };
  const onCustom = () => {
    onStoreChange();
  };
  media.addEventListener("change", onMediaChange);
  window.addEventListener("storage", onStorage);
  window.addEventListener("sf-theme-changed", onCustom);
  return () => {
    media.removeEventListener("change", onMediaChange);
    window.removeEventListener("storage", onStorage);
    window.removeEventListener("sf-theme-changed", onCustom);
  };
}

function getClientSnapshot(): string {
  const pref = readStoredPreference();
  const isDark = resolveIsDark(pref);
  return `${pref}:${isDark ? "1" : "0"}`;
}

function getServerSnapshot(): string {
  return "ssr:0";
}

export function StorefrontThemeToggle({
  variant = "icon",
  className = "",
}: {
  variant?: "icon" | "segmented";
  className?: string;
}) {
  const snap = useSyncExternalStore(subscribeTheme, getClientSnapshot, getServerSnapshot);
  const mounted = !snap.startsWith("ssr:");
  const [rawPref, rawDark] = snap.split(":");
  const pref: ThemePreference =
    rawPref === "light" || rawPref === "dark" || rawPref === "system" ? rawPref : "system";
  const isDark = rawDark === "1";

  useEffect(() => {
    applyThemeToDocument(readStoredPreference());
  }, []);

  const selectPref = (next: ThemePreference) => {
    writeStoredPreference(next);
    applyThemeToDocument(next);
    window.dispatchEvent(new Event("sf-theme-changed"));
  };

  if (variant === "segmented") {
    const options: ReadonlyArray<{ value: ThemePreference; label: string; icon: typeof Sun }> = [
      { value: "light", label: "Sáng", icon: Sun },
      { value: "dark", label: "Tối", icon: Moon },
      { value: "system", label: "Tự động", icon: Monitor },
    ];
    return (
      <div
        role="group"
        aria-label="Chọn giao diện hiển thị"
        className={`grid grid-cols-3 gap-1 rounded-xl border border-[#DCECE2] bg-[#F2F8F4] p-1 dark:border-[#24352C] dark:bg-[#0F1713] ${className}`}
      >
        {options.map((opt) => {
          const Icon = opt.icon;
          const active = mounted && pref === opt.value;
          return (
            <button
              key={opt.value}
              type="button"
              onClick={() => selectPref(opt.value)}
              aria-pressed={active}
              className={`inline-flex min-h-[36px] items-center justify-center gap-1.5 rounded-lg px-2 text-xs font-semibold transition ${
                active
                  ? "bg-[#15803D] text-white shadow-xs dark:bg-[#16A34A]"
                  : "text-[#3E5649] hover:bg-white hover:text-[#0E2419] dark:text-[#BDD0C5] dark:hover:bg-[#192620] dark:hover:text-[#F1F7F4]"
              }`}
            >
              <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
              <span>{opt.label}</span>
            </button>
          );
        })}
      </div>
    );
  }

  const toggleQuick = () => {
    selectPref(isDark ? "light" : "dark");
  };

  return (
    <button
      type="button"
      onClick={toggleQuick}
      data-testid="sf-theme-toggle"
      aria-label={
        mounted
          ? isDark
            ? "Chuyển sang giao diện sáng"
            : "Chuyển sang giao diện tối"
          : "Đổi giao diện sáng tối"
      }
      title={
        mounted
          ? isDark
            ? "Đang dùng giao diện tối — bấm để chuyển sang sáng"
            : "Đang dùng giao diện sáng — bấm để chuyển sang tối"
          : "Đổi giao diện sáng / tối"
      }
      className={`inline-flex h-9 w-9 shrink-0 cursor-pointer items-center justify-center rounded-full border border-[#E3EDE7] bg-white text-[#2E4638] transition hover:border-[#B7E4C7] hover:bg-[#F2F8F4] hover:text-[#15803D] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] dark:border-[#2A3F34] dark:bg-[#16221C] dark:text-[#FCD34D] dark:hover:border-[#3E5F4E] dark:hover:bg-[#1E2E26] ${className}`}
    >
      {mounted && isDark ? (
        <Sun className="h-4 w-4" aria-hidden="true" />
      ) : (
        <Moon className="h-4 w-4" aria-hidden="true" />
      )}
    </button>
  );
}
