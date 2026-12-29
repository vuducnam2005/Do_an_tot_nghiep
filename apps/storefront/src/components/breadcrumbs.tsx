import Link from "next/link";
import { ChevronRight, Home } from "lucide-react";

export interface BreadcrumbItem {
  label: string;
  href?: string;
}

/**
 * Breadcrumb trail that always starts from "Trang chủ" (route "/").
 * The last item represents the current page and is not a link.
 */
export function Breadcrumbs({ items, className = "" }: { items: BreadcrumbItem[]; className?: string }) {
  return (
    <nav aria-label="Đường dẫn trang" className={`text-xs text-[#5D7367] ${className}`}>
      <ol className="flex flex-wrap items-center gap-1">
        <li>
          <Link
            href="/"
            className="inline-flex items-center gap-1 rounded-md px-1 py-0.5 font-medium text-[#3E5649] transition hover:text-[#15803D] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
          >
            <Home className="h-3.5 w-3.5" aria-hidden="true" />
            Trang chủ
          </Link>
        </li>
        {items.map((item, idx) => {
          const isLast = idx === items.length - 1;
          return (
            <li key={`${item.label}-${idx}`} className="inline-flex items-center gap-1">
              <ChevronRight className="h-3.5 w-3.5 text-[#A3B8AC]" aria-hidden="true" />
              {item.href && !isLast ? (
                <Link
                  href={item.href}
                  className="rounded-md px-1 py-0.5 font-medium text-[#3E5649] transition hover:text-[#15803D] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D]"
                >
                  {item.label}
                </Link>
              ) : (
                <span aria-current={isLast ? "page" : undefined} className="px-1 py-0.5 font-semibold text-[#0E2419]">
                  {item.label}
                </span>
              )}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}
