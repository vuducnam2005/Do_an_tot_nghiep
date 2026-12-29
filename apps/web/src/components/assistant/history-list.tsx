"use client";

import { useState } from "react";
import { MessageSquareText, Plus, Trash2, X } from "lucide-react";
import { LoadError } from "@/components/shared/load-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { useModalFocus } from "@/components/ui/use-modal-focus";
import { deleteConversation } from "@/lib/api/assistant-client";
import type { RequestState } from "@/lib/use-request";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type {
  AssistantConversationListResponse,
  AssistantConversationSummaryItem,
} from "@/types/ai";

function describeAge(iso: string): string {
  const day = new Date(iso);
  const today = new Date();
  const midnight = (date: Date) =>
    new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime();
  const days = Math.round((midnight(today) - midnight(day)) / 86_400_000);
  if (days <= 0) return "Hôm nay";
  if (days === 1) return "Hôm qua";
  return days <= 7 ? "7 ngày qua" : "Cũ hơn";
}

function Row({
  item,
  active,
  onOpen,
  onDeleted,
}: {
  item: AssistantConversationSummaryItem;
  active: boolean;
  onOpen: () => void;
  onDeleted: () => void;
}) {
  const [step, setStep] = useState<"idle" | "asking" | "deleting">("idle");
  const [error, setError] = useState<string | null>(null);

  const remove = async () => {
    setStep("deleting");
    setError(null);
    try {
      await deleteConversation(item.conversation_id);
      onDeleted();
    } catch (reason) {
      setError(formatUserFacingError(reason, "Chưa xóa được. Vui lòng thử lại."));
      setStep("asking");
    }
  };

  if (step !== "idle") {
    return (
      <li className="rounded-lg bg-danger-bg px-2.5 py-2 text-sm text-danger-text">
        <p className="truncate font-medium">Xóa “{item.title}”?</p>
        {error ? <p role="alert">{error}</p> : null}
        <div className="mt-1.5 flex gap-2">
          <Button
            size="sm"
            variant="outline"
            autoFocus
            disabled={step === "deleting"}
            data-testid="assistant-delete-confirm"
            onClick={() => void remove()}
          >
            Xóa
          </Button>
          <Button
            size="sm"
            variant="ghost"
            disabled={step === "deleting"}
            onClick={() => setStep("idle")}
          >
            Giữ lại
          </Button>
        </div>
      </li>
    );
  }

  return (
    <li
      className={cn(
        "group relative rounded-lg transition-colors",
        active ? "bg-primary-soft" : "hover:bg-surface-subtle",
      )}
    >
      <button
        type="button"
        aria-current={active || undefined}
        title={item.title}
        data-testid="assistant-history-row"
        onClick={onOpen}
        className={cn(
          "block w-full cursor-pointer truncate rounded-lg px-2.5 py-2.5 text-left group-focus-within:pr-10 group-hover:pr-10 [@media(hover:none)]:pr-10 text-sm focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary",
          active ? "font-semibold text-primary" : "text-on-surface",
        )}
      >
        {item.title}
      </button>
      <button
        type="button"
        aria-label={`Xóa cuộc trò chuyện ${item.title}`}
        title="Xóa"
        data-testid="assistant-history-delete"
        onClick={() => setStep("asking")}
        className="absolute top-1 right-1 inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-md text-text-secondary transition-opacity group-hover:opacity-100 hover:text-danger-text focus-visible:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary [@media(hover:hover)]:opacity-0"
      >
        <Trash2 className="h-4 w-4" aria-hidden="true" />
      </button>
    </li>
  );
}

/** Earlier conversations. A fixed column on a wide screen, a panel that slides in on a small one. */
export function HistoryList({
  history,
  activeId,
  open,
  onClose,
  onNew,
  onOpen,
  onDeleted,
}: {
  history: RequestState<AssistantConversationListResponse>;
  activeId: string | null;
  open: boolean;
  onClose: () => void;
  onNew: () => void;
  onOpen: (conversationId: string) => void;
  onDeleted: (conversationId: string) => void;
}) {
  const panelRef = useModalFocus(open, onClose);
  const items = history.data?.items ?? null;
  const groups: { label: string; items: AssistantConversationSummaryItem[] }[] = [];
  for (const item of items ?? []) {
    const label = describeAge(item.last_message_at);
    const last = groups.at(-1);
    if (last?.label === label) last.items.push(item);
    else groups.push({ label, items: [item] });
  }

  return (
    <>
      <div
        aria-hidden="true"
        onClick={onClose}
        className={cn(
          "absolute inset-0 z-10 bg-navy-900/45 transition-opacity duration-200 lg:hidden",
          open ? "opacity-100" : "pointer-events-none opacity-0",
        )}
      />
      <aside
        ref={panelRef}
        tabIndex={-1}
        aria-label="Lịch sử trò chuyện"
        data-testid="assistant-history"
        className={cn(
          "absolute inset-y-0 left-0 z-20 flex w-[260px] shrink-0 flex-col border-r border-border bg-surface outline-none",
          "duration-200 motion-reduce:transition-none lg:visible lg:static lg:translate-x-0",
          // Shown at once when it opens, so it can take the focus; hidden only after it has slid away
          open
            ? "visible translate-x-0 transition-[translate]"
            : "invisible -translate-x-full transition-[translate,visibility]",
        )}
      >
        <div className="flex items-center gap-2 p-3">
          <Button className="h-10 flex-1" data-testid="assistant-new" onClick={onNew}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Cuộc trò chuyện mới
          </Button>
          <Button
            size="icon"
            variant="ghost"
            className="h-10 w-10 shrink-0 lg:hidden"
            aria-label="Đóng lịch sử"
            onClick={onClose}
          >
            <X className="h-5 w-5" aria-hidden="true" />
          </Button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto px-2 pb-3">
          {history.error ? <LoadError message={history.error} onRetry={history.reload} /> : null}
          {items === null ? (
            history.error ? null : (
              <div className="space-y-2 px-1" aria-busy="true" aria-label="Đang tải lịch sử">
                <Skeleton className="h-9 rounded-lg" />
                <Skeleton className="h-9 rounded-lg" />
                <Skeleton className="h-9 rounded-lg" />
              </div>
            )
          ) : items.length === 0 ? (
            <div className="flex flex-col items-center gap-2 px-3 py-10 text-center text-sm text-text-secondary">
              <MessageSquareText className="h-6 w-6" aria-hidden="true" />
              Các câu đã hỏi sẽ nằm ở đây
            </div>
          ) : (
            groups.map((group) => (
              <section key={group.label} aria-label={group.label}>
                <h2 className="px-2.5 pt-3 pb-1 text-xs font-semibold text-text-secondary">
                  {group.label}
                </h2>
                <ul className="space-y-0.5">
                  {group.items.map((item) => (
                    <Row
                      key={item.conversation_id}
                      item={item}
                      active={item.conversation_id === activeId}
                      onOpen={() => onOpen(item.conversation_id)}
                      onDeleted={() => onDeleted(item.conversation_id)}
                    />
                  ))}
                </ul>
              </section>
            ))
          )}
        </div>
      </aside>
    </>
  );
}
