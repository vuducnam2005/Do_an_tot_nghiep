import { AlertTriangle, Ban, CalendarClock, HelpCircle } from "lucide-react";
import { getLotExpiryMeta } from "@/components/inventory/inventory-helpers";
import { Badge } from "@/components/ui/badge";
import type { LotLabel } from "@/types/inventory";

/** Lot code and expiry the way the label on the goods shows them. Without a lot, it says so plainly. */
export function LotName({ lot }: { lot: LotLabel | null }) {
  if (!lot) {
    return (
      <span className="inline-flex flex-wrap items-center gap-1.5">
        <span className="font-medium text-on-surface">Chưa rõ lô</span>
        <Badge variant="neutral">
          <HelpCircle className="h-3 w-3" aria-hidden="true" />
          Chưa có hạn dùng
        </Badge>
      </span>
    );
  }
  const meta = getLotExpiryMeta(lot);
  const Icon =
    meta.variant === "danger" ? Ban : meta.variant === "warning" ? AlertTriangle : CalendarClock;
  return (
    <span className="inline-flex flex-wrap items-center gap-1.5">
      <span className="font-mono font-semibold break-words text-on-surface">{lot.lot_code}</span>
      <Badge variant={meta.variant}>
        <Icon className="h-3 w-3" aria-hidden="true" />
        {meta.label}
      </Badge>
    </span>
  );
}
