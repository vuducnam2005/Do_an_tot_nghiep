"use client";

import Link from "next/link";
import {
  ArrowUpRight,
  Boxes,
  ClipboardCheck,
  FileSpreadsheet,
  FileText,
  Lock,
  Megaphone,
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
  POLICY_DIRECTIVE: { label: "Kế hoạch & Chính sách", icon: Megaphone },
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

/** A product, document or policy inside a message, as this reader is allowed to see it. */
export function BusinessCardBubble({ card }: { card: BusinessCardSummary }) {
  const meta = CARD_TYPE_META[card.card_type] ?? CARD_TYPE_META.PRODUCT;
  const denied = card.access_status === "PERMISSION_DENIED";
  const Icon = denied ? Lock : meta.icon;

  return (
    <div
      data-testid={`business-card-${card.card_type}`}
      className={cn(
        "mt-1 w-72 max-w-full rounded-xl border p-3 text-left",
        denied ? "border-warning-border bg-warning-bg" : "border-border bg-surface",
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="flex min-w-0 items-center gap-1.5 text-xs font-semibold text-primary">
          <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
          <span className="truncate">{meta.label}</span>
        </span>
        {card.status_label_vi ? (
          <Badge variant={badgeVariantForTone(card.status_tone)}>{card.status_label_vi}</Badge>
        ) : null}
      </div>
      <p className="mt-1.5 text-sm leading-5 font-semibold text-on-surface">{card.title}</p>
      {card.location_name || card.subtitle ? (
        <p className="mt-0.5 line-clamp-2 text-xs text-text-secondary">
          {[card.location_name, card.subtitle].filter(Boolean).join(" · ")}
        </p>
      ) : null}
      {card.metrics_preview.length > 0 ? (
        <dl className="mt-2 grid grid-cols-2 gap-2 rounded-lg bg-surface-subtle p-2">
          {card.metrics_preview.map((metric) => (
            <div
              key={metric.label}
              className={card.metrics_preview.length === 1 ? "col-span-2" : "min-w-0"}
            >
              <dt className="truncate text-xs text-text-secondary">{metric.label}</dt>
              <dd className="text-sm font-semibold text-on-surface tabular-nums">{metric.value}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      {card.access_status === "ACCESSIBLE" && card.target_href ? (
        <Link
          href={card.target_href}
          className="mt-2 inline-flex items-center gap-1 rounded text-sm font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
        >
          Mở chi tiết
          <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
        </Link>
      ) : null}
    </div>
  );
}
