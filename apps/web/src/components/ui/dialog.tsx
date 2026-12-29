"use client";

import { useId } from "react";
import { createPortal } from "react-dom";
import { X } from "lucide-react";
import { useModalFocus } from "@/components/ui/use-modal-focus";
import { cn } from "@/lib/utils";

/** A compact box in the middle of the screen for one decision; it rises from the bottom on a phone. */
export function Dialog({
  title,
  subtitle,
  onClose,
  children,
  footer,
  testId,
  size = "md",
}: {
  title: string;
  subtitle?: React.ReactNode;
  onClose: () => void;
  children: React.ReactNode;
  footer?: React.ReactNode;
  testId?: string;
  size?: "md" | "lg";
}) {
  const titleId = useId();
  const panelRef = useModalFocus(true, onClose);
  if (typeof document === "undefined") return null;
  return createPortal(
    <div
      className="fixed inset-0 z-50 flex items-end justify-center bg-navy-900/45 sm:items-center sm:p-4"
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
          "flex max-h-[92dvh] w-full flex-col rounded-t-2xl bg-surface text-on-surface shadow-2xl outline-none sm:rounded-2xl",
          size === "lg" ? "sm:max-w-2xl" : "sm:max-w-lg",
        )}
      >
        <header className="flex shrink-0 items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div className="min-w-0">
            <h2 id={titleId} className="text-lg font-semibold text-on-surface">
              {title}
            </h2>
            {subtitle ? (
              <div className="mt-0.5 text-sm text-text-secondary">{subtitle}</div>
            ) : null}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Đóng"
            className="-mr-2 inline-flex h-10 w-10 shrink-0 cursor-pointer items-center justify-center rounded-lg text-text-secondary hover:bg-surface-subtle hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>
        {footer ? (
          <footer className="shrink-0 border-t border-border px-5 py-3.5">{footer}</footer>
        ) : null}
      </div>
    </div>,
    document.body,
  );
}
