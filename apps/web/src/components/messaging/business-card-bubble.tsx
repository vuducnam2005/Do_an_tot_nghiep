"use client";

import Link from "next/link";
import {
  ArrowUpRight,
  Boxes,
  ClipboardCheck,
  FileSpreadsheet,
  FileText,
  Lock,
  Package,
  ShieldAlert,
} from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { BusinessCardSummary, BusinessCardType } from "@/types/messaging";

const CARD_TYPE_META: Record<
  BusinessCardType,
  { label: string; icon: typeof Package }
> = {
  PRODUCT: { label: "Sản phẩm", icon: Package },
  INVENTORY_LOT: { label: "Lô hàng & Hạn dùng", icon: Boxes },
  BRANCH_REQUEST: { label: "Đề xuất vận hành", icon: FileText },
  DAILY_CLOSING: { label: "Phiếu chốt sổ", icon: ClipboardCheck },
  REPORT_EXPORT: { label: "Báo cáo phân tích", icon: FileSpreadsheet },
  ALERT_TASK: { label: "Công việc / Cảnh báo", icon: ShieldAlert },
};

function badgeVariantForTone(
  tone: BusinessCardSummary["status_tone"],
): "success" | "warning" | "danger" | "teal" | "neutral" {
  switch (tone) {
    case "success":
      return "success";
    case "warning":
      return "warning";
    case "danger":
      return "danger";
    case "info":
      return "teal";
    default:
      return "neutral";
  }
}

export function BusinessCardBubble({
  card,
  isMine,
}: {
  card: BusinessCardSummary;
  isMine: boolean;
}) {
  const meta = CARD_TYPE_META[card.card_type] ?? CARD_TYPE_META.PRODUCT;
  const Icon = card.access_status === "PERMISSION_DENIED" ? Lock : meta.icon;

  return (
    <div
      data-testid={`business-card-${card.card_type}`}
      className={cn(
        "mt-1.5 w-full max-w-[340px] rounded-xl border p-3 text-left text-xs shadow-2xs",
        card.access_status === "PERMISSION_DENIED"
          ? "border-warning-border bg-warning-bg/60 text-on-surface"
          : isMine
            ? "border-white/25 bg-white text-on-surface"
            : "border-border bg-surface text-on-surface",
      )}
    >
      <div className="flex items-start justify-between gap-2">
        <div className="flex min-w-0 items-center gap-1.5 text-[11px] font-semibold text-primary">
          <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          <span className="truncate">{meta.label}</span>
        </div>
        {card.status_label_vi ? (
          <Badge variant={badgeVariantForTone(card.status_tone)}>
            {card.status_label_vi}
          </Badge>
        ) : null}
      </div>

      <p className="mt-1.5 text-[13px] font-semibold leading-snug text-on-surface">
        {card.title}
      </p>
      {card.location_name ? (
        <p className="mt-0.5 text-[11px] text-text-muted">{card.location_name}</p>
      ) : null}
      {card.subtitle ? (
        <p className="mt-1 line-clamp-2 text-[11px] text-text-secondary">
          {card.subtitle}
        </p>
      ) : null}

      {card.metrics_preview.length > 0 ? (
        <div className="mt-2 grid grid-cols-2 gap-1.5 rounded-lg bg-neutral/70 p-2">
          {card.metrics_preview.map((m) => (
            <div key={m.label} className="min-w-0">
              <p className="truncate text-[10px] text-text-muted">{m.label}</p>
              <p className="truncate text-[11.5px] font-semibold tabular-nums text-on-surface">
                {m.value}
              </p>
            </div>
          ))}
        </div>
      ) : null}

      {card.access_status === "ACCESSIBLE" && card.target_href ? (
        <div className="mt-2.5 flex items-center justify-between border-t border-border/70 pt-2">
          <span className="font-mono text-[10px] text-text-muted">
            {card.entity_id}
          </span>
          <Link
            href={card.target_href}
            className="inline-flex items-center gap-1 text-[11.5px] font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
          >
            <span>Mở chi tiết</span>
            <ArrowUpRight className="h-3.5 w-3.5" aria-hidden="true" />
          </Link>
        </div>
      ) : null}
    </div>
  );
}
