import type { Tone } from "@/components/shared/figure-card";
import type { ConversationSummaryItem, MessageItem } from "@/types/messaging";

/** One avatar colour per role, the same in the list, the thread and the member list. */
export function roleTone(role: string | null | undefined): Tone {
  if (role === "admin") return "blue";
  if (role === "manager" || role === "analyst") return "teal";
  if (role === "branch_manager") return "violet";
  return "slate";
}

export function conversationTone(item: ConversationSummaryItem): Tone {
  if (item.conversation_type === "DIRECT") {
    return roleTone(item.participants.find((person) => person.user_id === item.peer_user_id)?.role);
  }
  if (item.conversation_type === "EXEC_GROUP") return "blue";
  return item.conversation_type === "STORE_GROUP" ? "violet" : "amber";
}

const clock = new Intl.DateTimeFormat("vi-VN", { hour: "2-digit", minute: "2-digit" });
const dayFormat = new Intl.DateTimeFormat("vi-VN", {
  weekday: "long",
  day: "2-digit",
  month: "2-digit",
  year: "numeric",
});

export function formatClock(iso: string): string {
  return clock.format(new Date(iso));
}

function daysAgo(iso: string): number {
  const midnight = (date: Date) =>
    new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
  return Math.round((midnight(new Date()) - midnight(new Date(iso))) / 86_400_000);
}

export function formatDayLabel(iso: string): string {
  const age = daysAgo(iso);
  if (age === 0) return "Hôm nay";
  return age === 1 ? "Hôm qua" : dayFormat.format(new Date(iso));
}

/** The clock for today, the date for anything older. */
export function formatListTime(iso: string | null): string {
  if (!iso) return "";
  if (daysAgo(iso) === 0) return formatClock(iso);
  const date = new Date(iso);
  return `${String(date.getDate()).padStart(2, "0")}/${String(date.getMonth() + 1).padStart(2, "0")}`;
}

export function isSameDay(left: string, right: string): boolean {
  return new Date(left).toDateString() === new Date(right).toDateString();
}

/**
 * Adds what the server sent to what is on screen. A message still being sent is replaced by its
 * saved copy as soon as that arrives, so it never shows twice.
 */
export function mergeMessages(
  current: readonly MessageItem[],
  incoming: readonly MessageItem[],
): MessageItem[] {
  const saved = new Map<string, MessageItem>();
  for (const message of current) {
    if (!message.local_status) saved.set(message.message_id, message);
  }
  for (const message of incoming) saved.set(message.message_id, message);
  const delivered = new Set(
    [...saved.values()].map((message) => message.client_message_id).filter(Boolean),
  );
  const pending = current.filter(
    (message) => message.local_status && !delivered.has(message.client_message_id),
  );
  return [...[...saved.values()].sort((a, b) => a.seq - b.seq), ...pending];
}
