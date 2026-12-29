import type { DecisionsLocation } from "@/components/decisions/policy-helpers";

/** "queue" is the first tab; everything else sits under "Đang thực thi & Lịch sử chính sách". */
export type DecisionView =
  | "queue"
  | "running"
  | "issued"
  | "records"
  | "outcomes"
  | "tasks"
  | "inbox";

export const VIEW_TARGET: Record<
  DecisionView,
  Required<Pick<DecisionsLocation, "tab" | "subtab">>
> = {
  queue: { tab: null, subtab: null },
  running: { tab: "proposals", subtab: null },
  issued: { tab: "proposals", subtab: "issued" },
  records: { tab: "proposals", subtab: "records" },
  outcomes: { tab: "outcomes", subtab: null },
  tasks: { tab: "inbox", subtab: "tasks" },
  inbox: { tab: "inbox", subtab: null },
};

/** Reads the address bar once; links saved from older versions still land on the right list. */
export function resolveView(
  params: Pick<URLSearchParams, "get">,
  access: { alerts: boolean; directives: boolean },
): DecisionView {
  const tab = params.get("tab");
  const subtab = params.get("subtab");
  if (tab === "outcomes") return "outcomes";
  if (tab === "inbox") {
    if (!access.alerts) return "queue";
    return subtab === "tasks" ? "tasks" : "inbox";
  }
  if (params.get("proposal_id")) return "records";
  if (tab !== "proposals") return "queue";
  if (subtab === "records") return "records";
  return subtab === "issued" && access.directives ? "issued" : "running";
}
