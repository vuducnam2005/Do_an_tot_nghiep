"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { openWorkThread } from "@/lib/api/messaging-client";
import { formatUserFacingError } from "@/lib/plain-language";

/** Opens the conversation that belongs to one closing or one request. */
export function useWorkThread(kind: "DAILY_CLOSING" | "BRANCH_REQUEST") {
  const router = useRouter();
  const [opening, setOpening] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const open = async (id: string, title: string) => {
    setOpening(id);
    setProblem(null);
    try {
      const conversation = await openWorkThread({ work_entity_type: kind, work_entity_id: id, title });
      router.push(`/messages?conversation=${encodeURIComponent(conversation.conversation_id)}`);
    } catch (reason) {
      setProblem(formatUserFacingError(reason, "Chưa mở được cuộc trò chuyện. Vui lòng thử lại."));
    } finally {
      setOpening(null);
    }
  };
  return { open, opening, problem };
}
