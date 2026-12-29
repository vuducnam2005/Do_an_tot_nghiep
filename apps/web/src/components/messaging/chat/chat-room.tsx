"use client";

import { useCallback, useEffect, useState } from "react";
import { MessagesSquare, SquarePen } from "lucide-react";
import { ConversationAvatar } from "@/components/messaging/chat/chat-avatar";
import { formatListTime } from "@/components/messaging/chat/chat-look";
import { ChatThread } from "@/components/messaging/chat/chat-thread";
import { NewChatDialog } from "@/components/messaging/chat/new-chat-dialog";
import { useMessagingRealtime } from "@/components/messaging/messaging-realtime-provider";
import { LoadError } from "@/components/shared/load-state";
import { SearchBox } from "@/components/shared/search-box";
import { Button } from "@/components/ui/button";
import { CountBadge } from "@/components/ui/count-badge";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchConversations } from "@/lib/api/messaging-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";
import { cn } from "@/lib/utils";
import type { AuthUserPublic } from "@/types/auth";
import type { ConversationSummaryItem } from "@/types/messaging";

const CONVERSATION_ID = /^mconv_[0-9a-f]{16,24}$/;

function ConversationRow({
  item,
  active,
  onOpen,
}: {
  item: ConversationSummaryItem;
  active: boolean;
  onOpen: () => void;
}) {
  const unread = item.unread_count > 0;
  const place = item.location_name ?? item.subtitle;
  return (
    <li>
      <button
        type="button"
        aria-current={active || undefined}
        data-testid="conversation-row"
        onClick={onOpen}
        className={cn(
          "flex w-full cursor-pointer items-center gap-3 rounded-xl px-3 py-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-primary",
          active ? "bg-primary-soft" : "hover:bg-surface-subtle",
        )}
      >
        <ConversationAvatar item={item} />
        <span className="min-w-0 flex-1">
          <span className="flex items-baseline justify-between gap-2">
            <span
              className={cn(
                "truncate text-sm text-on-surface",
                unread ? "font-bold" : "font-semibold",
              )}
            >
              {item.title}
            </span>
            <span className="shrink-0 text-xs text-text-secondary tabular-nums">
              {formatListTime(item.last_message_at)}
            </span>
          </span>
          {place ? (
            <span className="block truncate text-xs text-text-secondary">{place}</span>
          ) : null}
          <span className="flex items-center justify-between gap-2">
            <span
              className={cn(
                "truncate text-[13px]",
                unread ? "font-semibold text-on-surface" : "text-text-secondary",
              )}
            >
              {item.last_message_preview ?? "Chưa có tin nhắn"}
            </span>
            <CountBadge count={item.unread_count} label="tin nhắn chưa đọc" />
          </span>
        </span>
      </button>
    </li>
  );
}

/** Everyday conversations: the list on the left, the open one on the right; one at a time on a phone. */
export function ChatRoom({ user, compactTop }: { user: AuthUserPublic; compactTop: boolean }) {
  const [params, update] = useUrlParams();
  const { subscribe, refreshCounts } = useMessagingRealtime();
  const [needle, setNeedle] = useState<string | null>(null);
  const [starting, setStarting] = useState(false);
  const { data, error, reload } = useRequest(
    `conversations|${needle ?? ""}`,
    (signal) => fetchConversations({ q: needle ?? undefined, limit: 60 }, signal),
    "Chưa tải được danh sách trò chuyện. Vui lòng thử lại.",
    "conversations",
  );
  // Policies have their own area
  const items = data?.items.filter((item) => item.conversation_type !== "ANNOUNCEMENT");
  const raw = params.get("conversation");
  const requested = raw && CONVERSATION_ID.test(raw) ? raw : null;

  useEffect(
    () =>
      subscribe((event) => {
        if (event.eventType !== "TYPING") reload();
      }),
    [reload, subscribe],
  );

  // A wide screen opens the newest conversation, unless that would clear unread messages unseen
  const newest = items?.[0];
  const [wide, setWide] = useState(false);
  useEffect(() => {
    const query = window.matchMedia("(min-width: 1024px)");
    const apply = () => setWide(query.matches);
    apply();
    query.addEventListener("change", apply);
    return () => query.removeEventListener("change", apply);
  }, []);
  const openId =
    requested ??
    (wide && !needle && newest && newest.unread_count === 0 ? newest.conversation_id : null);

  const onActivity = useCallback(() => {
    reload();
    void refreshCounts();
  }, [refreshCounts, reload]);

  return (
    <div
      className={cn(
        "flex min-h-96 overflow-hidden rounded-xl border border-border bg-surface",
        compactTop ? "h-[calc(100dvh-6.5rem)]" : "h-[calc(100dvh-10.75rem)]",
      )}
      data-testid="chat-room"
    >
      <aside
        aria-label="Danh sách trò chuyện"
        className={cn(
          "w-full shrink-0 flex-col border-border lg:flex lg:w-80 lg:border-r",
          openId ? "hidden" : "flex",
        )}
      >
        <div className="flex items-center gap-2 border-b border-border p-3">
          <SearchBox
            value={needle}
            onCommit={setNeedle}
            placeholder="Tìm trò chuyện"
            className="flex-1"
          />
          <Button
            size="icon"
            className="h-10 w-10 shrink-0"
            aria-label="Cuộc trò chuyện mới"
            title="Cuộc trò chuyện mới"
            data-testid="chat-new"
            onClick={() => setStarting(true)}
          >
            <SquarePen className="h-4 w-4" aria-hidden="true" />
          </Button>
        </div>
        <div className="min-h-0 flex-1 overflow-y-auto p-2">
          {error ? <LoadError message={error} onRetry={reload} /> : null}
          {!items ? (
            error ? null : (
              <div className="space-y-2">
                <Skeleton className="h-16 rounded-xl" />
                <Skeleton className="h-16 rounded-xl" />
                <Skeleton className="h-16 rounded-xl" />
              </div>
            )
          ) : items.length === 0 ? (
            <p className="px-3 py-8 text-center text-sm text-text-secondary">
              {needle ? "Không tìm thấy cuộc trò chuyện" : "Chưa có cuộc trò chuyện nào"}
            </p>
          ) : (
            <ul className="space-y-0.5">
              {items.map((item) => (
                <ConversationRow
                  key={item.conversation_id}
                  item={item}
                  active={item.conversation_id === openId}
                  onOpen={() => update({ conversation: item.conversation_id, about: null })}
                />
              ))}
            </ul>
          )}
        </div>
      </aside>

      {openId ? (
        <ChatThread
          key={openId}
          conversationId={openId}
          user={user}
          summary={items?.find((item) => item.conversation_id === openId) ?? null}
          aboutDirective={params.get("about")}
          onBack={() => update({ conversation: null, about: null })}
          onActivity={onActivity}
          onDirectiveSent={() => update({ about: null })}
        />
      ) : (
        <div className="hidden flex-1 flex-col items-center justify-center gap-3 text-center lg:flex">
          <MessagesSquare className="h-10 w-10 text-text-muted" aria-hidden="true" />
          <p className="text-sm text-text-secondary">
            Chọn một cuộc trò chuyện hoặc bắt đầu cuộc trò chuyện mới.
          </p>
          <Button onClick={() => setStarting(true)}>
            <SquarePen className="h-4 w-4" aria-hidden="true" />
            Cuộc trò chuyện mới
          </Button>
        </div>
      )}

      {starting ? (
        <NewChatDialog
          user={user}
          onClose={() => setStarting(false)}
          onOpened={(conversation) => {
            setStarting(false);
            reload();
            update({ conversation: conversation.conversation_id, about: null });
          }}
        />
      ) : null}
    </div>
  );
}
