"use client";

import { useEffect, useSyncExternalStore } from "react";
import { Moon, Sun } from "lucide-react";
import { Button } from "@/components/ui/button";

/** Light unless the person chose dark on this device. The script in app/layout.tsx reads the same key. */
const STORAGE_KEY = "rda.theme";
const CHANGE_EVENT = "rda-theme-changed";

function readIsDark(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === "dark";
  } catch {
    return false;
  }
}

function applyTheme(isDark: boolean): void {
  const root = document.documentElement;
  root.classList.toggle("dark", isDark);
  root.style.colorScheme = isDark ? "dark" : "light";
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener("storage", onChange);
  window.addEventListener(CHANGE_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(CHANGE_EVENT, onChange);
  };
}

export function ThemeToggle({ className }: { className?: string }) {
  const isDark = useSyncExternalStore(subscribe, readIsDark, () => false);
  useEffect(() => applyTheme(isDark), [isDark]);

  const label = isDark ? "Chuyển sang giao diện sáng" : "Chuyển sang giao diện tối";
  const Icon = isDark ? Sun : Moon;
  return (
    <Button
      variant="outline"
      size="icon"
      className={className}
      data-testid="theme-toggle"
      aria-label={label}
      title={label}
      onClick={() => {
        try {
          window.localStorage.setItem(STORAGE_KEY, isDark ? "light" : "dark");
        } catch {
          // Private window: the choice lasts until the page is closed.
          applyTheme(!isDark);
        }
        window.dispatchEvent(new Event(CHANGE_EVENT));
      }}
    >
      <Icon className="h-4 w-4" aria-hidden="true" />
    </Button>
  );
}
