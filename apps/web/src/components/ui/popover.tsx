"use client";

import { useEffect, useId, useRef, useState } from "react";
import { CircleHelp } from "lucide-react";
import { cn } from "@/lib/utils";

/** Small panel anchored to a button. Closes on Escape, outside click, or when `close` is called. */
export function Popover({
  label,
  trigger,
  children,
  align = "end",
  triggerClassName,
  panelClassName,
  testId,
}: {
  label: string;
  trigger: React.ReactNode;
  children: React.ReactNode | ((close: () => void) => React.ReactNode);
  align?: "start" | "end";
  triggerClassName?: string;
  panelClassName?: string;
  testId?: string;
}) {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const buttonRef = useRef<HTMLButtonElement>(null);
  const panelRef = useRef<HTMLDivElement>(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return;
    const onPointer = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        setOpen(false);
        buttonRef.current?.focus();
      }
    };
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey, true);
    // Keep the panel inside the window on narrow screens.
    const panel = panelRef.current;
    if (panel) {
      panel.style.translate = "";
      const box = panel.getBoundingClientRect();
      const room = document.documentElement.clientWidth - 12;
      if (box.left < 12) panel.style.translate = `${12 - box.left}px 0`;
      else if (box.right > room) panel.style.translate = `${room - box.right}px 0`;
    }
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey, true);
    };
  }, [open]);

  const close = () => setOpen(false);

  return (
    <div ref={rootRef} className="relative inline-flex">
      <button
        ref={buttonRef}
        type="button"
        aria-label={label}
        aria-expanded={open}
        aria-controls={open ? panelId : undefined}
        data-testid={testId}
        onClick={() => setOpen((value) => !value)}
        className={cn(
          "inline-flex cursor-pointer items-center justify-center gap-1.5 rounded-lg focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
          triggerClassName,
        )}
      >
        {trigger}
      </button>
      {open ? (
        <div
          ref={panelRef}
          id={panelId}
          role="group"
          aria-label={label}
          className={cn(
            "absolute top-full z-40 mt-1.5 w-max max-w-[min(20rem,calc(100vw-1.5rem))] rounded-xl border border-border bg-surface p-3 text-left text-xs leading-relaxed text-text-secondary shadow-lg",
            align === "end" ? "right-0" : "left-0",
            panelClassName,
          )}
        >
          {typeof children === "function" ? children(close) : children}
        </div>
      ) : null}
    </div>
  );
}

/** The `?` next to a number: the formula and its source live here, not on the page. */
export function HelpPopover({
  label,
  children,
  align,
}: {
  label: string;
  children: React.ReactNode;
  align?: "start" | "end";
}) {
  return (
    <Popover
      label={label}
      align={align}
      trigger={<CircleHelp className="h-4 w-4" aria-hidden="true" />}
      triggerClassName="h-6 w-6 rounded-full text-text-muted hover:bg-surface-subtle hover:text-on-surface"
      panelClassName="space-y-1.5 font-normal"
    >
      {children}
    </Popover>
  );
}
