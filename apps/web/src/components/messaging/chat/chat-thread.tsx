"use client";

import { useEffect, useLayoutEffect, useRef, useState } from "react";
import Link from "next/link";
import { ArrowDown, ArrowLeft, ArrowUpRight, UsersRound } from "lucide-react";
import { ConversationAvatar } from "@/components/messaging/chat/chat-avatar";
import { formatDayLabel, isSameDay } from "@/components/messaging/chat/chat-look";
import { Composer, type AttachedCard } from "@/components/messaging/chat/composer";
import { MembersDrawer } from "@/components/messaging/chat/members-drawer";
import { MessageBubble } from "@/components/messaging/chat/message-bubble";
import { ShareCardDialog } from "@/components/messaging/chat/share-card-dialog";
import { useThread } from "@/components/messaging/chat/use-thread";
import { LoadError } from "@/components/shared/load-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchDirectives } from "@/lib/api/directive-client";
import { formatDateTimeVi } from "@/lib/formatters/retail";
import { formatUserFacingError } from "@/lib/plain-language";
import type { AuthUserPublic } from "@/types/auth";
import type { ConversationSummaryItem, MessageItem } from "@/types/messaging";

const NEAR_BOTTOM_PX = 90;
const GROUP_GAP_MS = 5 * 60_000;

function describePresence(item: ConversationSummaryItem, typing: string[]): string {
  if (typing.length > 0) return `${typing.join(", ")} đang nhập…`;
  if (item.conversation_type !== "DIRECT") {
    return [item.location_name, `${item.participant_count} thành viên`].filter(Boolean).join(" · ");
  }
  const state = item.peer_online
    ? "Đang trực tuyến"
    : item.peer_last_seen_at
      ? `Hoạt động ${formatDateTimeVi(item.peer_last_seen_at)}`
      : null;
  return [item.subtitle, state].filter(Boolean).join(" · ");
}

/** One open conversation. Mounted anew for each conversation, so nothing carries over. */
export function ChatThread({
  conversationId,
  user,
  summary,
  aboutDirective,
  onBack,
  onActivity,
  onDirectiveSent,
}: {
  conversationId: string;
  user: AuthUserPublic;
  /** From the list, so the header is right before the messages arrive. */
  summary: ConversationSummaryItem | null;
  /** The policy a store manager wants to talk over. */
  aboutDirective: string | null;
  onBack: () => void;
  onActivity: () => void;
  onDirectiveSent: () => void;
}) {
  const thread = useThread(conversationId, user, onActivity);
  const { messages, markRead } = thread;
  const conversation = thread.conversation ?? summary;
  const [replyTo, setReplyTo] = useState<MessageItem | null>(null);
  const [editing, setEditing] = useState<MessageItem | null>(null);
  const [card, setCard] = useState<AttachedCard | null>(
    aboutDirective
      ? { card_type: "POLICY_DIRECTIVE", entity_id: aboutDirective, label: "Chính sách cần trao đổi" }
      : null,
  );
  const [picking, setPicking] = useState(false);
  const [showMembers, setShowMembers] = useState(false);
  const [away, setAway] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const listRef = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true);
  const heightBefore = useRef<number | null>(null);

  useEffect(() => {
    if (!aboutDirective) return;
    const controller = new AbortController();
    fetchDirectives({ directiveId: aboutDirective }, controller.signal).then(
      ({ items }) => {
        const title = items[0]?.title;
        if (title) {
          setCard((current) =>
            current?.entity_id === aboutDirective ? { ...current, label: title } : current,
          );
        }
      },
      () => {},
    );
    return () => controller.abort();
  }, [aboutDirective]);

  // New messages keep the reader at the bottom; older ones keep the reader where they were
  useLayoutEffect(() => {
    const list = listRef.current;
    if (!list) return;
    if (heightBefore.current !== null) {
      list.scrollTop += list.scrollHeight - heightBefore.current;
      heightBefore.current = null;
    } else if (atBottom.current) {
      list.scrollTop = list.scrollHeight;
    }
  }, [messages]);
  useEffect(() => {
    if (atBottom.current) markRead();
  }, [markRead]);
  useEffect(() => {
    const onVisible = () => {
      if (atBottom.current) markRead();
    };
    document.addEventListener("visibilitychange", onVisible);
    return () => document.removeEventListener("visibilitychange", onVisible);
  }, [markRead]);

  const onScroll = () => {
    const list = listRef.current;
    if (!list) return;
    const near = list.scrollHeight - list.scrollTop - list.clientHeight < NEAR_BOTTOM_PX;
    atBottom.current = near;
    setAway(!near);
    if (near) markRead();
  };
  const toBottom = () => {
    atBottom.current = true;
    listRef.current?.scrollTo({ top: listRef.current.scrollHeight, behavior: "smooth" });
  };

  const isGroup = conversation !== null && conversation.conversation_type !== "DIRECT";
  const canSend = conversation?.can_send ?? false;

  return (
    <section className="flex min-w-0 flex-1 flex-col" aria-label="Cuộc trò chuyện">
      <header className="flex min-h-16 items-center gap-3 border-b border-border px-3 py-2 sm:px-4">
        <Button
          variant="ghost"
          size="icon"
          className="-ml-1 shrink-0 lg:hidden"
          aria-label="Về danh sách trò chuyện"
          onClick={onBack}
        >
          <ArrowLeft className="h-5 w-5" aria-hidden="true" />
        </Button>
        {conversation ? (
          <>
            <ConversationAvatar item={conversation} />
            <div className="min-w-0 flex-1">
              <h2 className="truncate text-base leading-6 font-semibold text-on-surface">
                {conversation.title}
              </h2>
              <p className="truncate text-xs text-text-secondary" aria-live="polite">
                {describePresence(conversation, thread.typing)}
              </p>
            </div>
            {conversation.work_entity_href ? (
              <Link
                href={conversation.work_entity_href}
                className="inline-flex shrink-0 items-center gap-1 rounded text-sm font-semibold text-primary hover:underline focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
              >
                Mở chứng từ
                <ArrowUpRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            ) : null}
            {isGroup ? (
              <Button
                variant="ghost"
                size="icon"
                className="shrink-0"
                aria-label="Thành viên nhóm"
                title="Thành viên nhóm"
                onClick={() => setShowMembers(true)}
              >
                <UsersRound className="h-5 w-5" aria-hidden="true" />
              </Button>
            ) : null}
          </>
        ) : (
          <Skeleton className="h-10 w-56 rounded-lg" />
        )}
      </header>

      <div className="relative min-h-0 flex-1">
        <div
          ref={listRef}
          onScroll={onScroll}
          className="absolute inset-0 overflow-y-auto px-3 py-3 sm:px-5"
          data-testid="chat-scroll"
        >
          {thread.error ? (
            <LoadError
              message={thread.error}
              onRetry={() => void thread.reload()}
              className="mb-3"
            />
          ) : null}
          {failure ? <LoadError message={failure} className="mb-3" /> : null}
          {thread.status === "loading" ? (
            <div className="space-y-3">
              <Skeleton className="h-12 w-3/5 rounded-2xl" />
              <Skeleton className="ml-auto h-12 w-1/2 rounded-2xl" />
              <Skeleton className="h-16 w-2/3 rounded-2xl" />
            </div>
          ) : null}
          {thread.hasOlder ? (
            <div className="text-center">
              <Button
                variant="outline"
                size="sm"
                disabled={thread.loadingOlder}
                onClick={() => {
                  heightBefore.current = listRef.current?.scrollHeight ?? null;
                  void thread.loadOlder();
                }}
              >
                {thread.loadingOlder ? "Đang tải…" : "Xem tin cũ hơn"}
              </Button>
            </div>
          ) : null}
          {thread.status === "ready" && messages.length === 0 ? (
            <p className="flex h-full items-center justify-center text-sm text-text-secondary">
              Chưa có tin nhắn. Hãy gửi lời chào đầu tiên.
            </p>
          ) : null}
          <ol>
            {messages.map((message, index) => {
              const previous = messages[index - 1];
              const newDay = !previous || !isSameDay(previous.created_at, message.created_at);
              const startsGroup =
                newDay ||
                previous.sender_user_id !== message.sender_user_id ||
                previous.message_type === "SYSTEM_EVENT" ||
                Date.parse(message.created_at) - Date.parse(previous.created_at) > GROUP_GAP_MS;
              return (
                <li key={message.client_message_id ?? message.message_id}>
                  {newDay ? (
                    <p className="my-3 text-center text-xs font-medium text-text-secondary first-letter:uppercase">
                      {formatDayLabel(message.created_at)}
                    </p>
                  ) : null}
                  <MessageBubble
                    message={message}
                    mine={message.sender_user_id === user.id}
                    startsGroup={startsGroup}
                    inGroupChat={isGroup}
                    canReply={canSend}
                    onReply={() => {
                      setEditing(null);
                      setReplyTo(message);
                    }}
                    onEdit={() => {
                      setReplyTo(null);
                      setEditing(message);
                    }}
                    onRecall={() => {
                      setFailure(null);
                      thread.recall(message.message_id).catch((reason: unknown) => {
                        setFailure(formatUserFacingError(reason, "Chưa thu hồi được tin nhắn."));
                      });
                    }}
                    onRetry={() => thread.retry(message.message_id)}
                  />
                </li>
              );
            })}
          </ol>
        </div>
        {away ? (
          <Button
            size="icon"
            variant="outline"
            className="absolute right-4 bottom-3 rounded-full shadow-lg"
            aria-label="Về tin nhắn mới nhất"
            onClick={toBottom}
          >
            <ArrowDown className="h-4 w-4" aria-hidden="true" />
          </Button>
        ) : null}
      </div>

      {canSend ? (
        <Composer
          key={editing?.message_id ?? "new"}
          conversationId={conversationId}
          replyTo={replyTo}
          editing={editing}
          card={card}
          onClearReply={() => setReplyTo(null)}
          onClearCard={() => setCard(null)}
          onPickCard={() => setPicking(true)}
          onStopEditing={() => setEditing(null)}
          onSaveEdit={async (text) => {
            if (!editing) return;
            await thread.edit(editing.message_id, text);
            setEditing(null);
          }}
          onSend={(message) => {
            atBottom.current = true;
            thread.send(message);
            if (message.card?.card_type === "POLICY_DIRECTIVE") onDirectiveSent();
            setReplyTo(null);
            setCard(null);
          }}
        />
      ) : conversation ? (
        <p className="border-t border-border px-4 py-3 text-center text-sm text-text-secondary">
          Bạn chỉ có quyền xem cuộc trò chuyện này.
        </p>
      ) : null}

      {picking ? (
        <ShareCardDialog
          conversationId={conversationId}
          user={user}
          onClose={() => setPicking(false)}
          onPick={(next) => {
            setCard(next);
            setPicking(false);
          }}
          onShared={(message) => {
            atBottom.current = true;
            thread.addSaved(message);
            setPicking(false);
          }}
        />
      ) : null}
      {showMembers && conversation ? (
        <MembersDrawer
          conversation={conversation}
          onClose={() => setShowMembers(false)}
          onChanged={thread.setConversation}
        />
      ) : null}
    </section>
  );
}
