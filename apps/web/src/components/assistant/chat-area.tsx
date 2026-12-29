"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { ArrowDown, PanelLeft, SquarePen } from "lucide-react";
import {
  FollowUps,
  LiveAnswer,
  QuestionBubble,
  SavedAnswer,
} from "@/components/assistant/chat-lines";
import { QuestionBox } from "@/components/assistant/question-box";
import { useChat } from "@/components/assistant/use-chat";
import { Welcome, type AssistantAccess } from "@/components/assistant/welcome";
import { LoadError } from "@/components/shared/load-state";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import { fetchConversation } from "@/lib/api/assistant-client";
import { useRequest } from "@/lib/use-request";

const NEAR_THE_END = 48;

/** Follows the newest words, and lets go as soon as the reader scrolls up. */
function useFollow(enabled: boolean) {
  const boxRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);
  const following = useRef(true);
  const lastTop = useRef(0);
  const [behind, setBehind] = useState(false);

  useEffect(() => {
    const box = boxRef.current;
    const content = contentRef.current;
    if (!enabled || !box || !content) return;
    const observer = new ResizeObserver(() => {
      if (following.current) box.scrollTop = box.scrollHeight;
    });
    observer.observe(content);
    return () => observer.disconnect();
  }, [enabled]);

  const onScroll = () => {
    const box = boxRef.current;
    if (!box) return;
    const left = box.scrollHeight - box.scrollTop - box.clientHeight;
    if (left < NEAR_THE_END) following.current = true;
    else if (box.scrollTop < lastTop.current) following.current = false;
    lastTop.current = box.scrollTop;
    setBehind(!following.current);
  };

  const toEnd = useCallback(() => {
    following.current = true;
    setBehind(false);
    const box = boxRef.current;
    const calm = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    box?.scrollTo({ top: box.scrollHeight, behavior: calm ? "auto" : "smooth" });
  }, []);

  return { boxRef, contentRef, onScroll, toEnd, behind };
}

export function ChatArea({
  conversationId,
  title,
  access,
  onStarted,
  onChanged,
  onNew,
  onShowHistory,
}: {
  /** The conversation to open; null starts a new one. */
  conversationId: string | null;
  title: string | null;
  access: AssistantAccess;
  onStarted: (conversationId: string) => void;
  onChanged: () => void;
  onNew: () => void;
  onShowHistory: () => void;
}) {
  const saved = useRequest(
    conversationId,
    (signal) => fetchConversation(conversationId ?? "", signal),
    "Chưa mở được cuộc trò chuyện này. Vui lòng thử lại.",
  );
  const { turns, ask, stop } = useChat({ conversationId, onStarted, onChanged });

  const messages = saved.data?.messages ?? [];
  const latest = turns.at(-1);
  const answering = latest?.status === "looking" || latest?.status === "writing";
  const savedFollowUps = messages.at(-1)?.follow_up_suggestions ?? [];
  const empty = conversationId === null && turns.length === 0;
  const { boxRef, contentRef, onScroll, toEnd, behind } = useFollow(!empty);

  const send = (question: string) => {
    ask(question);
    requestAnimationFrame(toEnd);
  };

  return (
    <section aria-label="Cuộc trò chuyện" className="relative flex min-w-0 flex-1 flex-col">
      <header className="flex items-center gap-1 border-b border-border px-2 py-1.5 lg:hidden">
        <Button
          size="icon"
          variant="ghost"
          className="h-10 w-10 shrink-0"
          aria-label="Lịch sử trò chuyện"
          data-testid="assistant-show-history"
          onClick={onShowHistory}
        >
          <PanelLeft className="h-5 w-5" aria-hidden="true" />
        </Button>
        <p className="min-w-0 flex-1 truncate text-sm font-semibold text-on-surface">
          {title ?? "Cuộc trò chuyện mới"}
        </p>
        <Button
          size="icon"
          variant="ghost"
          className="h-10 w-10 shrink-0"
          aria-label="Cuộc trò chuyện mới"
          onClick={onNew}
        >
          <SquarePen className="h-5 w-5" aria-hidden="true" />
        </Button>
      </header>

      <div
        ref={boxRef}
        onScroll={onScroll}
        data-testid="assistant-scroll"
        className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-3.5 sm:px-6"
      >
        <div ref={contentRef} className={empty ? "min-h-full pb-4" : undefined}>
          {empty ? (
            <Welcome access={access} onAsk={send} />
          ) : (
            <div role="log" aria-live="polite" className="mx-auto max-w-3xl space-y-6 py-5">
              {saved.error ? <LoadError message={saved.error} onRetry={saved.reload} /> : null}
              {conversationId !== null && !saved.data && !saved.error ? (
                <div className="space-y-5" aria-busy="true" aria-label="Đang mở cuộc trò chuyện">
                  <Skeleton className="ml-auto h-11 w-2/3 rounded-2xl" />
                  <Skeleton className="h-40 rounded-2xl" />
                </div>
              ) : null}
              {messages.map((message) =>
                message.role === "user" ? (
                  <QuestionBubble key={message.message_id} text={message.content_text} />
                ) : (
                  <SavedAnswer key={message.message_id} message={message} />
                ),
              )}
              {turns.map((turn) => (
                <div key={turn.key} className="space-y-6">
                  <QuestionBubble text={turn.question} />
                  <LiveAnswer turn={turn} latest={turn === latest} onAsk={send} />
                </div>
              ))}
              {!latest && savedFollowUps.length > 0 ? (
                <div className="sm:pl-11">
                  <FollowUps questions={savedFollowUps} onAsk={send} />
                </div>
              ) : null}
            </div>
          )}
        </div>
      </div>

      <div className="relative shrink-0 px-3 pt-1 pb-2.5 sm:px-6">
        {behind && !empty ? (
          <Button
            size="icon"
            variant="outline"
            className="absolute -top-11 left-1/2 h-9 w-9 -translate-x-1/2 rounded-full shadow-md"
            aria-label="Xuống tin mới nhất"
            data-testid="assistant-to-end"
            onClick={toEnd}
          >
            <ArrowDown className="h-4 w-4" aria-hidden="true" />
          </Button>
        ) : null}
        <QuestionBox answering={answering} onSend={send} onStop={stop} />
      </div>
    </section>
  );
}
