import type { ReactNode } from "react";

/** A whole page with one message: not found, or could not open. */
export function PlainPage({ title, children }: { title: string; children: ReactNode }) {
  return (
    <main className="flex min-h-dvh items-center justify-center bg-neutral px-6 py-12">
      <div className="max-w-md rounded-xl border border-border bg-surface p-8 text-sm text-text-secondary">
        <h1 className="mb-2 text-lg font-semibold text-on-surface">{title}</h1>
        {children}
      </div>
    </main>
  );
}
