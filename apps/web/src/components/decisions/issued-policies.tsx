"use client";

import Link from "next/link";
import {
  CATEGORY_LOOK,
  describeReceipts,
  describeValidity,
  directiveTone,
} from "@/components/messaging/policies/directive-look";
import { EmptyNote, LoadError } from "@/components/shared/load-state";
import { Badge } from "@/components/ui/badge";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchDirectives } from "@/lib/api/directive-client";
import { formatDateTimeVi } from "@/lib/formatters/retail";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { useRequest } from "@/lib/use-request";
import { cn } from "@/lib/utils";

/** Policies already sent to the stores, newest first, with who has confirmed them. */
export function IssuedPolicies({ locationId }: { locationId: string | null }) {
  const { data, error, reload } = useRequest(
    `issued|${locationId ?? ""}`,
    (signal) => fetchDirectives({ show: "ALL", locationId, pageSize: 30 }, signal),
    "Chưa tải được lịch sử chính sách. Vui lòng thử lại.",
    "issued-policies",
  );
  useRealtimeDomains(
    ["messages_directives", "decisions_alerts"],
    () => reload({ silent: true }),
    { debounceMs: 300 },
  );
  if (error && !data) return <LoadError message={error} onRetry={reload} />;
  if (!data) return <Skeleton className="h-72 w-full rounded-xl" />;
  if (data.items.length === 0) {
    return (
      <EmptyNote title="Chưa có chính sách nào được ban hành">
        Khi một quyết định được áp dụng, chính sách gửi cho cơ sở sẽ hiện ở đây.
      </EmptyNote>
    );
  }
  return (
    <ul className="grid gap-3 lg:grid-cols-2" data-testid="issued-policies">
      {data.items.map((item) => (
        <li
          key={item.directive_id}
          className={cn(
            `tone-${directiveTone(item)}`,
            "relative min-w-0 rounded-xl border border-l-4 border-border border-l-[var(--tone)] bg-surface p-4 transition-colors hover:bg-surface-subtle",
          )}
        >
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
            <span className="font-semibold text-[var(--tone-text)]">
              {CATEGORY_LOOK[item.category].label}
            </span>
            <Badge variant={item.phase === "ACTIVE" ? "success" : "neutral"}>
              {item.phase === "ACTIVE"
                ? "Đang áp dụng"
                : item.phase === "UPCOMING"
                  ? "Sắp áp dụng"
                  : "Đã kết thúc"}
            </Badge>
          </div>
          <Link
            href={`/messages?tab=policies&directive=${encodeURIComponent(item.directive_id)}`}
            className="mt-1.5 block text-sm leading-5 font-semibold text-on-surface after:absolute after:inset-0 after:rounded-xl focus-visible:outline-none focus-visible:after:ring-2 focus-visible:after:ring-primary"
          >
            {item.title}
          </Link>
          {item.key_metric ? (
            <p className="mt-0.5 text-sm font-medium text-on-surface tabular-nums">
              {item.key_metric}
            </p>
          ) : null}
          <p className="mt-1.5 text-xs text-text-secondary tabular-nums">
            {formatDateTimeVi(item.issued_at)} · {item.issued_by_name} · {describeValidity(item)}
          </p>
          <p className="mt-0.5 text-xs text-text-secondary">{describeReceipts(item)}</p>
        </li>
      ))}
    </ul>
  );
}
