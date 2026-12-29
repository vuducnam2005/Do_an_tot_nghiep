"use client";

import { useEffect, useRef, useState } from "react";
import { streamAnswer } from "@/lib/api/assistant-client";
import { formatUserFacingError } from "@/lib/plain-language";
import type { AssistantMessageItem } from "@/types/ai";

/** One question asked while the page is open, with its answer as far as it has come. */
export interface Turn {
  key: string;
  question: string;
  answer: string;
  status: "looking" | "writing" | "done" | "stopped" | "failed";
  error: string | null;
  message: AssistantMessageItem | null;
  followUps: string[];
}

export function useChat({
  conversationId,
  onStarted,
  onChanged,
}: {
  /** Null until the first question has created the conversation. */
  conversationId: string | null;
  onStarted: (conversationId: string) => void;
  /** The list of conversations is out of date. */
  onChanged: () => void;
}) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const target = useRef(conversationId);
  const running = useRef<AbortController | null>(null);

  // Leaving the conversation also stops the answer on the server
  useEffect(() => () => running.current?.abort(), []);

  const patch = (key: string, change: (turn: Turn) => Partial<Turn>) =>
    setTurns((current) =>
      current.map((turn) => (turn.key === key ? { ...turn, ...change(turn) } : turn)),
    );

  const ask = (question: string) => {
    if (running.current) return;
    const key = crypto.randomUUID();
    const controller = new AbortController();
    running.current = controller;
    setTurns((current) => [
      // A failed try is replaced by the new one
      ...current.filter((turn) => turn.status !== "failed" || turn.question !== question),
      {
        key,
        question,
        answer: "",
        status: "looking",
        error: null,
        message: null,
        followUps: [],
      },
    ]);
    streamAnswer(
      target.current,
      question,
      {
        onStage: (_, id) => {
          if (target.current !== null) return;
          target.current = id;
          onStarted(id);
        },
        onText: (text) => patch(key, (turn) => ({ status: "writing", answer: turn.answer + text })),
        onDone: (message, followUps) =>
          patch(key, () => ({ status: "done", answer: message.content_text, message, followUps })),
      },
      controller.signal,
    )
      .catch((reason: unknown) => {
        if (controller.signal.aborted) {
          patch(key, () => ({ status: "stopped" }));
          return;
        }
        patch(key, () => ({
          status: "failed",
          error: formatUserFacingError(reason, "Trợ lý chưa trả lời được. Vui lòng thử lại."),
        }));
      })
      .finally(() => {
        running.current = null;
        onChanged();
      });
  };

  return { turns, ask, stop: () => running.current?.abort() };
}
