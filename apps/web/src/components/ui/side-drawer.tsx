"use client";

import { useId } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { useModalFocus } from "@/components/ui/use-modal-focus";
import { cn } from "@/lib/utils";

/** Right-hand drawer: traps focus, closes on Escape or backdrop, gives focus back when closed. */
export function SideDrawer({
  open,
  title,
  subtitle,
  onClose,
  children,
  footer,
  testId,
  size = "md",
}: {
  open: boolean;
  title: string;
  subtitle?: React.ReactNode;
  onClose: () => void;
  children: React.ReactNode;
  footer?: React.ReactNode;
  testId?: string;
  size?: "md" | "lg";
}) {
  const titleId = useId();
  const panelRef = useModalFocus(open, onClose);

  if (!open || typeof document === "undefined") return null;

  return createPortal(
    <div
      className="fixed inset-0 z-50 flex justify-end bg-navy-900/45"
      onMouseDown={(event) => {
        if (event.target === event.currentTarget) onClose();
      }}
    >
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        data-testid={testId}
        className={cn(
          "flex h-full w-full flex-col bg-surface text-on-surface shadow-2xl outline-none motion-safe:animate-[rda-drawer-in_180ms_cubic-bezier(0.2,0.8,0.2,1)]",
          size === "lg" ? "max-w-3xl" : "max-w-xl",
        )}
      >
        <header className="flex shrink-0 items-start justify-between gap-3 border-b border-border px-4 py-3.5 sm:px-6">
          <div className="min-w-0">
            <h2 id={titleId} className="text-base font-semibold text-on-surface sm:text-lg">
              {title}
            </h2>
            {subtitle ? (
              <div className="mt-0.5 text-xs text-text-secondary">{subtitle}</div>
            ) : null}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng"
            data-testid={testId ? `${testId}-close` : undefined}
            className="inline-flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-lg text-text-secondary transition-colors hover:bg-surface-subtle hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-4 py-4 sm:px-6">{children}</div>
        {footer ? (
          <footer className="shrink-0 border-t border-border bg-surface px-4 py-3 sm:px-6">
            {footer}
          </footer>
        ) : null}
      </div>
    </div>,
    document.body,
  );
}
