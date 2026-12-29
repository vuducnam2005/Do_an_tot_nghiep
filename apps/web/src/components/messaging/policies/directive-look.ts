import type { Tone } from "@/components/shared/figure-card";
import { formatDateVi, formatMomentVi } from "@/lib/formatters/retail";
import type { Directive, DirectiveCategory, DirectivePriority } from "@/types/directives";

export const CATEGORY_LOOK: Record<DirectiveCategory, { label: string; tone: Tone }> = {
  STOCK: { label: "Nhập & Điều chuyển hàng", tone: "blue" },
  PRICE_PROMO: { label: "Giá & Khuyến mãi", tone: "violet" },
  REVENUE_OPS: { label: "Doanh thu & Vận hành", tone: "teal" },
};

export const PRIORITY_LABEL: Record<DirectivePriority, string> = {
  URGENT: "Khẩn cấp",
  IMPORTANT: "Quan trọng",
  ROUTINE: "Định kỳ",
};

/** The colour strip of a policy: urgent beats its subject. */
export function directiveTone(item: Pick<Directive, "priority" | "category">): Tone {
  return item.priority === "URGENT" ? "red" : CATEGORY_LOOK[item.category].tone;
}

export function describeValidity(item: Pick<Directive, "effective_from" | "effective_to">): string {
  const from = formatDateVi(item.effective_from);
  return item.effective_to ? `${from} – ${formatDateVi(item.effective_to)}` : `Từ ${from}`;
}

/** Who has confirmed and who has not, in one sentence. */
export function describeReceipts(item: Pick<Directive, "receipts">): string {
  const { receipts } = item;
  const done = receipts.filter((receipt) => receipt.acknowledged_at !== null);
  const names = (rows: typeof receipts) =>
    rows.map((row) => row.location_name.replace(/^Cơ sở /, "")).join(", ");
  if (receipts.length === 0) return "";
  if (receipts.length === 1) {
    const [only] = receipts;
    return only.acknowledged_at
      ? `Đã xác nhận: ${only.location_name} (${formatMomentVi(only.acknowledged_at)})`
      : `Còn chờ: ${only.location_name}`;
  }
  const head = `${done.length}/${receipts.length} Quản lý cơ sở đã xác nhận`;
  return done.length === receipts.length
    ? head
    : `${head} · Còn chờ: ${names(receipts.filter((receipt) => receipt.acknowledged_at === null))}`;
}
