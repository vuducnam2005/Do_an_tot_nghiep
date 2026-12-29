"use client";

import { useEffect, useRef, useState } from "react";
import { Search, X } from "lucide-react";
import { FILTER_CONTROL } from "@/components/ui/segmented";
import { cn } from "@/lib/utils";

/** Search that waits until typing pauses before asking for new results. */
export function SearchBox({
  value,
  onCommit,
  placeholder,
  testId,
  className,
}: {
  value: string | null;
  onCommit: (next: string | null) => void;
  placeholder: string;
  testId?: string;
  className?: string;
}) {
  const [draft, setDraft] = useState<string | null>(null);
  const timerRef = useRef<number | null>(null);
  const stopTimer = () => {
    if (timerRef.current) window.clearTimeout(timerRef.current);
  };
  useEffect(() => stopTimer, []);

  const commit = (next: string) => {
    setDraft(null);
    onCommit(next.trim() || null);
  };
  const text = draft ?? value ?? "";
  return (
    <div className={cn("relative min-w-0", className)}>
      <Search
        className="pointer-events-none absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-text-secondary"
        aria-hidden="true"
      />
      <input
        type="search"
        data-testid={testId}
        aria-label={placeholder}
        placeholder={placeholder}
        maxLength={100}
        value={text}
        onChange={(event) => {
          const next = event.target.value;
          setDraft(next);
          stopTimer();
          timerRef.current = window.setTimeout(() => commit(next), 350);
        }}
        className={cn(
          FILTER_CONTROL,
          "w-full pr-9 pl-9 placeholder:text-text-secondary [&::-webkit-search-cancel-button]:hidden",
        )}
      />
      {text ? (
        <button
          type="button"
          aria-label="Xóa tìm kiếm"
          onClick={() => {
            stopTimer();
            commit("");
          }}
          className="absolute top-1/2 right-1 inline-flex h-8 w-8 -translate-y-1/2 cursor-pointer items-center justify-center rounded-md text-text-secondary hover:text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      ) : null}
    </div>
  );
}
