"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { mergeMessages } from "@/components/messaging/chat/chat-look";
import { useMessagingRealtime } from "@/components/messaging/messaging-realtime-provider";
import {
  editChatMessage,
  fetchConversationMessages,
  markConversationDelivered,
  markConversationRead,
  recallChatMessage,
  sendChatMessage,
} from "@/lib/api/messaging-client";
import { formatUserFacingError } from "@/lib/plain-language";
import type { AuthUserPublic } from "@/types/auth";
import type {
  AttachmentItem,
  BusinessCardType,
  ConversationSummaryItem,
  MessageItem,
} from "@/types/messaging";

const PAGE = 40;
const TYPING_SECONDS = 8;

export interface OutgoingMessage {
  text: string;
  attachments: AttachmentItem[];
  replyTo: MessageItem | null;
  card: { card_type: BusinessCardType; entity_id: string } | null;
}

/** One conversation: its messages, live updates, and sending that shows the message at once. */
export function useThread(conversationId: string, user: AuthUserPublic, onActivity: () => void) {
  const { subscribe } = useMessagingRealtime();
  const [conversation, setConversation] = useState<ConversationSummaryItem | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [hasOlder, setHasOlder] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [status, setStatus] = useState<"loading" | "ready" | "error">("loading");
  const [error, setError] = useState<string | null>(null);
  const [typing, setTyping] = useState<string[]>([]);
  const outgoing = useRef(new Map<string, OutgoingMessage>());
  const readSeq = useRef(0);
  const opened = useRef(false);
  const activity = useRef(onActivity);
  useEffect(() => {
    activity.current = onActivity;
  }, [onActivity]);

  const load = useCallback(
    async (signal?: AbortSignal) => {
      try {
        const page = await fetchConversationMessages(conversationId, { limit: PAGE }, signal);
        if (signal?.aborted) return;
        setConversation(page.conversation);
        setMessages((current) => mergeMessages(current, page.items));
        // Later loads bring only the newest page; what lies before the oldest shown is already known
        if (!opened.current) setHasOlder(page.has_more_older);
        opened.current = true;
        setStatus("ready");
        setError(null);
        if (page.newest_seq) {
          void markConversationDelivered(conversationId, page.newest_seq).catch(() => {});
        }
      } catch (reason) {
        if (signal?.aborted) return;
        setError(formatUserFacingError(reason, "Chưa tải được tin nhắn. Vui lòng thử lại."));
        setStatus((current) => (current === "ready" ? current : "error"));
      }
    },
    [conversationId],
  );

  useEffect(() => {
    const controller = new AbortController();
    void Promise.resolve().then(() => load(controller.signal));
    return () => controller.abort();
  }, [load]);

  useEffect(() => {
    const timers = new Map<string, number>();
    const stopTyping = (name: string) =>
      setTyping((current) => current.filter((other) => other !== name));
    const unsubscribe = subscribe((event) => {
      if (event.payload.conversation_id !== conversationId) return;
      if (event.eventType !== "TYPING") {
        void load();
        return;
      }
      const name = String(event.payload.display_name ?? "");
      if (!name || Number(event.payload.user_id) === user.id) return;
      window.clearTimeout(timers.get(name));
      if (!event.payload.is_typing) {
        stopTyping(name);
        return;
      }
      setTyping((current) => (current.includes(name) ? current : [...current, name]));
      timers.set(
        name,
        window.setTimeout(() => stopTyping(name), TYPING_SECONDS * 1000),
      );
    });
    return () => {
      unsubscribe();
      timers.forEach((timer) => window.clearTimeout(timer));
    };
  }, [conversationId, load, subscribe, user.id]);

  const loadOlder = useCallback(async () => {
    const oldest = messages.find((message) => !message.local_status);
    if (!oldest || loadingOlder) return;
    setLoadingOlder(true);
    try {
      const page = await fetchConversationMessages(conversationId, {
        beforeSeq: oldest.seq,
        limit: PAGE,
      });
      setMessages((current) => mergeMessages(current, page.items));
      setHasOlder(page.has_more_older);
    } catch (reason) {
      setError(formatUserFacingError(reason, "Chưa tải được tin nhắn cũ hơn."));
    } finally {
      setLoadingOlder(false);
    }
  }, [conversationId, loadingOlder, messages]);

  const deliver = useCallback(
    async (localId: string) => {
      const draft = outgoing.current.get(localId);
      if (!draft) return;
      try {
        const saved = await sendChatMessage(conversationId, {
          body_text: draft.text || null,
          client_message_id: localId,
          reply_to_message_id: draft.replyTo?.message_id ?? null,
          attachment_ids: draft.attachments.map((file) => file.attachment_id),
          business_card: draft.card,
        });
        outgoing.current.delete(localId);
        setMessages((current) =>
          mergeMessages(
            current.filter((message) => message.message_id !== localId),
            [saved],
          ),
        );
        activity.current();
      } catch (reason) {
        const text = formatUserFacingError(reason, "Chưa gửi được.");
        setMessages((current) =>
          current.map((message) =>
            message.message_id === localId
              ? { ...message, local_status: "FAILED", local_error: text }
              : message,
          ),
        );
      }
    },
    [conversationId],
  );

  const send = useCallback(
    (draft: OutgoingMessage) => {
      const localId = `cmsg_${crypto.randomUUID().replaceAll("-", "").slice(0, 20)}`;
      outgoing.current.set(localId, draft);
      const { replyTo } = draft;
      const pending: MessageItem = {
        message_id: localId,
        conversation_id: conversationId,
        seq: Number.MAX_SAFE_INTEGER,
        sender_user_id: user.id,
        sender_username: user.username,
        sender_display_name: user.display_name,
        sender_role: user.role,
        message_type: draft.card ? "BUSINESS_CARD" : draft.attachments.length ? "MEDIA" : "TEXT",
        body_text: draft.text || null,
        client_message_id: localId,
        reply_to: replyTo && {
          message_id: replyTo.message_id,
          seq: replyTo.seq,
          sender_display_name: replyTo.sender_display_name,
          body_excerpt: (replyTo.body_text ?? "Tệp đính kèm").slice(0, 100),
          is_recalled: replyTo.is_recalled,
          has_attachments: replyTo.attachments.length > 0,
        },
        forwarded_from_message_id: null,
        mentions: [],
        attachments: draft.attachments,
        business_card: null,
        reactions: [],
        is_pinned: false,
        is_edited: false,
        edited_at: null,
        is_recalled: false,
        recalled_at: null,
        can_edit: false,
        can_recall: false,
        delivery_state: "SAVED",
        read_by_count: 0,
        created_at: new Date().toISOString(),
        local_status: "SENDING",
      };
      setMessages((current) => [...current, pending]);
      void deliver(localId);
    },
    [conversationId, deliver, user],
  );

  const retry = useCallback(
    (localId: string) => {
      setMessages((current) =>
        current.map((message) =>
          message.message_id === localId ? { ...message, local_status: "SENDING" } : message,
        ),
      );
      void deliver(localId);
    },
    [deliver],
  );

  const replaceMessage = useCallback((saved: MessageItem) => {
    setMessages((current) => mergeMessages(current, [saved]));
  }, []);

  const markRead = useCallback(() => {
    const newest = messages.findLast((message) => !message.local_status)?.seq ?? 0;
    if (newest <= readSeq.current || document.visibilityState !== "visible") return;
    readSeq.current = newest;
    markConversationRead(conversationId, newest).then(
      () => activity.current(),
      () => {
        readSeq.current = 0;
      },
    );
  }, [conversationId, messages]);

  return {
    conversation,
    setConversation,
    messages,
    hasOlder,
    loadingOlder,
    loadOlder,
    status,
    error,
    reload: load,
    typing,
    send,
    retry,
    markRead,
    edit: async (messageId: string, text: string) =>
      replaceMessage(await editChatMessage(messageId, text)),
    recall: async (messageId: string) => replaceMessage(await recallChatMessage(messageId)),
    addSaved: replaceMessage,
  };
}
