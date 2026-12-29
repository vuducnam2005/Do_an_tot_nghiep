import type { AlertInboxItem, NavigationNotificationSummaryResponse } from "@/types/alerts";

export type BellGroupId = "stockout" | "surge" | "other";

export interface BellGroup {
  id: BellGroupId;
  title: string;
  total: number;
  items: AlertInboxItem[];
  /** Where "see all" goes; null when the group is already complete. */
  allHref: string | null;
}

const MAX_PER_GROUP = 4;

function groupOf(item: Pick<AlertInboxItem, "rule_code">): BellGroupId {
  if (item.rule_code === "STOCKOUT_IMMINENT") return "stockout";
  return item.rule_code === "HIGH_DEMAND_SURGE" ? "surge" : "other";
}

/** "[Sắp hết hàng] Sữa A tại B — Cần …" becomes "Sữa A tại B": the group title already says the rest. */
export function shortHeadline(text: string): string {
  return text
    .replace(/^\[[^\]]*\]\s*/, "")
    .replace(/\s+—\s+Cần điều chỉnh chính sách nhập xuất\.?$/, "")
    .trim();
}

export function getAlertHref(
  item: Pick<AlertInboxItem, "alert_id" | "rule_code" | "source_link_path">,
): string {
  const opensPolicy =
    groupOf(item) !== "other" && item.source_link_path.startsWith("/decisions?");
  return opensPolicy
    ? item.source_link_path
    : `/decisions?tab=inbox&alert_id=${encodeURIComponent(item.alert_id)}`;
}

export function groupBellAlerts(
  items: readonly AlertInboxItem[],
  counts: { stockout?: number; surge?: number; other?: number },
): BellGroup[] {
  const build = (
    id: BellGroupId,
    title: string,
    known: number | undefined,
    href: string,
  ): BellGroup => {
    const own = items.filter((item) => groupOf(item) === id);
    const total = Math.max(known ?? 0, own.length);
    const shown = own.slice(0, MAX_PER_GROUP);
    return { id, title, total, items: shown, allHref: total > shown.length ? href : null };
  };
  return [
    build("stockout", "Khẩn: Sắp hết hàng", counts.stockout, "/decisions?group=STOCKOUT"),
    build("surge", "Sức mua tăng cao", counts.surge, "/decisions?group=SURGE"),
    build("other", "Thông báo khác", counts.other, "/decisions?tab=inbox"),
  ].filter((group) => group.total > 0);
}

/** What the badge beside "Hỗ trợ quyết định" stands for. */
export function countOpenDecisions(
  summary: Pick<NavigationNotificationSummaryResponse, "alerts" | "decisions"> | null | undefined,
): { stockout: number; surge: number; approvals: number; total: number } {
  const alerts = summary?.alerts.can_view ? summary.alerts : null;
  const decisions = summary?.decisions.can_approve ? summary.decisions : null;
  const stockout = alerts?.stockout_open_count ?? 0;
  const surge = alerts?.surge_open_count ?? 0;
  const approvals =
    (decisions?.pending_proposals_count ?? 0) + (decisions?.pending_plans_count ?? 0);
  return { stockout, surge, approvals, total: stockout + surge + approvals };
}
