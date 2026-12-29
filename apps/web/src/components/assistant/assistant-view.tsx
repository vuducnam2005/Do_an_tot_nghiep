"use client";

import { useState } from "react";
import { ChatArea } from "@/components/assistant/chat-area";
import { HistoryList } from "@/components/assistant/history-list";
import type { AssistantAccess } from "@/components/assistant/welcome";
import { fetchConversationHistory } from "@/lib/api/assistant-client";
import { useRequest } from "@/lib/use-request";
import { useUrlParams } from "@/lib/use-url-params";

const CONVERSATION_ID = /^aconv_[0-9a-zA-Z]{8,40}$/;
const HISTORY_LENGTH = 50;

/** Questions in plain Vietnamese about the figures this account may see. */
export function AssistantView({ access }: { access: AssistantAccess }) {
  const [params, update] = useUrlParams();
  const raw = params.get("conversation");
  const linked = raw && CONVERSATION_ID.test(raw) ? raw : null;

  // `opened` is what the chat started from; `current` also covers a conversation born in it
  const [chat, setChat] = useState({ key: 0, opened: linked, current: linked });
  const [historyOpen, setHistoryOpen] = useState(false);
  const history = useRequest(
    "assistant-history",
    (signal) => fetchConversationHistory(HISTORY_LENGTH, signal),
    "Chưa tải được lịch sử. Vui lòng thử lại.",
    "assistant-history",
  );

  const show = (conversationId: string | null) => {
    setHistoryOpen(false);
    if (conversationId !== null && conversationId === chat.current) return;
    setChat({ key: chat.key + 1, opened: conversationId, current: conversationId });
    update({ conversation: conversationId });
  };

  // The menu links to this page without a conversation: that means a new one
  const [seen, setSeen] = useState(linked);
  if (seen !== linked) {
    setSeen(linked);
    if (linked === null && chat.current !== null) {
      setChat({ key: chat.key + 1, opened: null, current: null });
    }
  }

  const title =
    history.data?.items.find((item) => item.conversation_id === chat.current)?.title ?? null;

  return (
    <div
      className="relative flex h-[calc(100dvh-5.5rem)] min-h-96 overflow-hidden rounded-xl border border-border bg-surface sm:h-[calc(100dvh-6rem)]"
      data-testid="assistant"
    >
      <HistoryList
        history={history}
        activeId={chat.current}
        open={historyOpen}
        onClose={() => setHistoryOpen(false)}
        onNew={() => show(null)}
        onOpen={show}
        onDeleted={(conversationId) => {
          history.reload();
          if (conversationId === chat.current) show(null);
        }}
      />
      <ChatArea
        key={chat.key}
        conversationId={chat.opened}
        title={title}
        access={access}
        onStarted={(conversationId) => {
          setChat((value) => ({ ...value, current: conversationId }));
          update({ conversation: conversationId });
          history.reload();
        }}
        onChanged={history.reload}
        onNew={() => show(null)}
        onShowHistory={() => setHistoryOpen(true)}
      />
    </div>
  );
}
