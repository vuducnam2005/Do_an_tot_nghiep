"use client";

import { Button } from "@/components/ui/button";
import { formatNumberVi } from "@/lib/formatters/retail";

/** "Trang 2/14" with previous and next. Draws nothing when everything fits on one page. */
export function Pager({
  page,
  pages,
  onPage,
}: {
  page: number;
  pages: number;
  onPage: (next: number) => void;
}) {
  if (pages <= 1) return null;
  return (
    <div className="flex items-center justify-between gap-2 border-t border-border px-1 py-3 text-sm text-text-secondary md:px-3">
      <span className="tabular-nums">
        Trang {formatNumberVi(page)}/{formatNumberVi(pages)}
      </span>
      <div className="flex gap-2">
        <Button size="sm" variant="outline" disabled={page <= 1} onClick={() => onPage(page - 1)}>
          Trước
        </Button>
        <Button
          size="sm"
          variant="outline"
          disabled={page >= pages}
          onClick={() => onPage(page + 1)}
        >
          Sau
        </Button>
      </div>
    </div>
  );
}
