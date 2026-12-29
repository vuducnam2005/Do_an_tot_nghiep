"use client";

import Link from "next/link";
import { ArrowUpRight, CheckCircle2, Loader2, MessageSquareText, Target } from "lucide-react";
import {
  CATEGORY_LOOK,
  describeReceipts,
  describeValidity,
  directiveTone,
} from "@/components/messaging/policies/directive-look";
import { Button } from "@/components/ui/button";
import { formatMomentVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import type { Directive } from "@/types/directives";

const NEW_FOR_HOURS = 48;

function Stamp({ tone, children }: { tone: string; children: React.ReactNode }) {
  return (
    <span
      className={cn(
        tone,
        "rounded-full bg-[var(--tone-soft)] px-2.5 py-0.5 text-xs font-bold whitespace-nowrap text-[var(--tone-text)] uppercase",
      )}
    >
      {children}
    </span>
  );
}

/** Who has confirmed, as head office sees it. */
function ReceiptProgress({ item }: { item: Directive }) {
  const done = item.receipts.filter((receipt) => receipt.acknowledged_at !== null).length;
  const complete = done === item.receipts.length;
  return (
    <div className={complete ? "tone-green" : "tone-amber"}>
      {item.receipts.length > 1 ? (
        <div className="mb-1.5 flex h-1.5 gap-0.5" aria-hidden="true">
          {item.receipts.map((receipt, index) => (
            <span
              key={receipt.location_id}
              className={cn(
                "flex-1 rounded-full",
                index < done ? "bg-[var(--chart-profit)]" : "bg-border-strong",
              )}
            />
          ))}
        </div>
      ) : null}
      <p className="text-sm font-medium text-[var(--tone-text)]" data-testid="directive-progress">
        {describeReceipts(item)}
      </p>
    </div>
  );
}

export function DirectiveCard({
  item,
  now,
  busy,
  onConfirm,
  onDiscuss,
  headOffice,
}: {
  item: Directive;
  /** Time of the last load, to tell what is new. */
  now: number;
  busy: "confirm" | "discuss" | null;
  /** Null for accounts that do not confirm. */
  onConfirm: (() => void) | null;
  onDiscuss: (() => void) | null;
  headOffice: boolean;
}) {
  const look = CATEGORY_LOOK[item.category];
  const waiting = item.needs_my_confirmation && onConfirm !== null;
  const own = headOffice ? undefined : item.receipts.find((receipt) => receipt.acknowledged_at);
  const isNew = now - Date.parse(item.issued_at) < NEW_FOR_HOURS * 3_600_000;
  const appliesTo = item.is_chain_wide
    ? headOffice
      ? `Toàn bộ ${item.store_count} cơ sở`
      : "Toàn chuỗi"
    : item.receipts.map((receipt) => receipt.location_name).join(", ");

  return (
    <article
      id={item.directive_id}
      data-testid="directive-card"
      data-waiting={waiting || undefined}
      className={cn(
        `tone-${directiveTone(item)}`,
        "flex min-w-0 flex-col gap-3 rounded-xl border border-l-4 bg-surface p-4 sm:p-5",
        waiting
          ? "border-[var(--tone)] shadow-[0_0_0_3px_var(--tone-soft),0_8px_24px_-12px_var(--tone)]"
          : "border-border",
        "border-l-[var(--tone)]",
      )}
    >
      <div className="flex flex-wrap items-center gap-2">
        {item.priority === "URGENT" ? <Stamp tone="tone-red">Khẩn cấp</Stamp> : null}
        {item.phase === "ENDED" ? (
          <Stamp tone="tone-slate">Đã kết thúc</Stamp>
        ) : item.phase === "UPCOMING" ? (
          <Stamp tone="tone-amber">Sắp áp dụng</Stamp>
        ) : isNew ? (
          <Stamp tone="tone-blue">Chính sách mới</Stamp>
        ) : (
          <Stamp tone="tone-green">Đang áp dụng</Stamp>
        )}
        <span className={cn(`tone-${look.tone}`, "text-xs font-semibold text-[var(--tone-text)]")}>
          {look.label}
        </span>
      </div>

      <div>
        <h3 className="text-base leading-6 font-semibold text-on-surface">{item.title}</h3>
        <p className="mt-1 text-xs leading-5 text-text-secondary tabular-nums">
          {item.issued_by_name} · {formatMomentVi(item.issued_at)} · Áp dụng:{" "}
          <span className="font-semibold text-on-surface">{appliesTo}</span> ·{" "}
          {describeValidity(item)}
        </p>
      </div>

      {item.facts.length > 0 || item.key_metric ? (
        <dl className="grid gap-x-4 gap-y-2.5 rounded-lg border border-[var(--tone)]/35 bg-[var(--tone-soft)] p-3 sm:grid-cols-2">
          {item.key_metric ? (
            <div className="sm:col-span-2">
              <dt className="flex items-center gap-1 text-xs text-text-secondary">
                <Target className="h-3.5 w-3.5" aria-hidden="true" />
                {item.source_type === "MANUAL" ? "Mục tiêu" : "Tổng cộng"}
              </dt>
              <dd className="text-base font-bold text-[var(--tone-text)] tabular-nums">
                {item.key_metric}
              </dd>
            </div>
          ) : null}
          {item.facts.map((fact) => (
            <div
              key={fact.label}
              className={
                fact.value.length > 40 || fact.label.length > 40 ? "sm:col-span-2" : undefined
              }
            >
              <dt className="text-xs text-text-secondary">{fact.label}</dt>
              <dd className="text-sm font-semibold text-on-surface tabular-nums">{fact.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}

      <p className="text-sm leading-6 whitespace-pre-line text-on-surface">{item.body_text}</p>

      {item.documents.length > 0 ? (
        <ul className="flex flex-wrap gap-2">
          {item.documents.map((document) => (
            <li key={document.code}>
              <Link
                href={document.href}
                data-testid="directive-document"
                className="inline-flex min-h-10 flex-wrap items-center gap-x-2 rounded-lg border border-border-strong bg-surface px-3 py-1.5 text-sm font-semibold text-primary hover:border-primary focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                <span className="text-text-secondary tabular-nums">{document.code}</span>
                Mở phiếu thực hiện
                <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </li>
          ))}
        </ul>
      ) : null}

      <div className="mt-auto border-t border-border pt-3">
        {headOffice ? (
          <ReceiptProgress item={item} />
        ) : (
          <div className="flex flex-wrap items-center gap-2">
            {waiting ? (
              <Button disabled={busy !== null} onClick={onConfirm} data-testid="directive-confirm">
                {busy === "confirm" ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
                )}
                Xác nhận đã nhận & Triển khai
              </Button>
            ) : own?.acknowledged_at ? (
              <span
                data-testid="directive-confirmed"
                className="tone-green inline-flex min-h-9 items-center gap-1.5 rounded-lg bg-[var(--tone-soft)] px-3 text-sm font-semibold text-[var(--tone-text)] tabular-nums"
              >
                <CheckCircle2 className="h-4 w-4 shrink-0" aria-hidden="true" />
                Đã xác nhận tiếp nhận lúc {formatMomentVi(own.acknowledged_at)}
              </span>
            ) : null}
            {onDiscuss ? (
              <Button
                variant="outline"
                disabled={busy !== null}
                onClick={onDiscuss}
                data-testid="directive-discuss"
              >
                {busy === "discuss" ? (
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                ) : (
                  <MessageSquareText className="h-4 w-4" aria-hidden="true" />
                )}
                Trao đổi lại với quản trị viên
              </Button>
            ) : null}
          </div>
        )}
      </div>
    </article>
  );
}
