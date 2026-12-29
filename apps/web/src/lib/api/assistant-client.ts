import {
  API_BASE_URL,
  ApiClientError,
  handleCentralizedAuthRedirect,
  requestJson,
} from "@/lib/api/client";
import { toQuery } from "@/lib/api/query";
import { createEventReader } from "@/lib/event-stream";
import type {
  AssistantConversationDetailResponse,
  AssistantConversationListResponse,
  AssistantMessageItem,
} from "@/types/ai";

const BASE = "/api/v1/ai/conversations";
const NOT_ANSWERED = "Trợ lý chưa trả lời được. Vui lòng thử lại.";
const NO_CONNECTION = "Mất kết nối. Vui lòng kiểm tra mạng rồi thử lại.";
const CUT_SHORT = "Câu trả lời bị ngắt giữa chừng. Vui lòng thử lại.";

export function fetchConversationHistory(
  limit: number,
  signal?: AbortSignal,
): Promise<AssistantConversationListResponse> {
  return requestJson<AssistantConversationListResponse>(`${BASE}${toQuery({ limit })}`, {
    signal,
    bypassCache: true,
  });
}

export function fetchConversation(
  conversationId: string,
  signal?: AbortSignal,
): Promise<AssistantConversationDetailResponse> {
  return requestJson<AssistantConversationDetailResponse>(
    `${BASE}/${encodeURIComponent(conversationId)}`,
    { signal, bypassCache: true },
  );
}

/** Browsers describe a lost connection in English. Not marked as a network error: that would hide this message. */
function connectionLost(message: string): ApiClientError {
  return new ApiClientError({
    message,
    status: null,
    errorCode: "CONNECTION_LOST",
    isNetworkError: false,
  });
}

async function send(path: string, init: RequestInit): Promise<Response> {
  try {
    return await fetch(`${API_BASE_URL}${BASE}/${path}`, {
      ...init,
      credentials: "same-origin",
      cache: "no-store",
    });
  } catch (reason) {
    if (init.signal?.aborted) throw reason;
    throw connectionLost(NO_CONNECTION);
  }
}

async function refusal(response: Response): Promise<ApiClientError> {
  const body = (await response.json().catch(() => null)) as {
    error_code?: string;
    message?: string;
  } | null;
  const errorCode = body?.error_code ?? "HTTP_ERROR";
  handleCentralizedAuthRedirect(response.status, errorCode);
  return new ApiClientError({
    message: body?.message ?? NOT_ANSWERED,
    status: response.status,
    errorCode,
    isNetworkError: false,
  });
}

export async function deleteConversation(conversationId: string): Promise<void> {
  const response = await send(encodeURIComponent(conversationId), { method: "DELETE" });
  if (!response.ok) throw await refusal(response);
}

export interface AnswerHandlers {
  onStage: (stage: "analyzing" | "writing", conversationId: string) => void;
  onText: (text: string) => void;
  onDone: (message: AssistantMessageItem, followUps: string[]) => void;
}

/** Sends a question and hands on the answer as it is written. A null conversation starts a new one. */
export async function streamAnswer(
  conversationId: string | null,
  question: string,
  handlers: AnswerHandlers,
  signal: AbortSignal,
): Promise<void> {
  const response = await send(`${conversationId ?? "new"}/messages/stream`, {
    method: "POST",
    headers: { Accept: "text/event-stream", "Content-Type": "application/json" },
    body: JSON.stringify({ question }),
    signal,
  });
  if (!response.ok || !response.body) throw await refusal(response);

  let finished = false;
  let failure: ApiClientError | null = null;
  const push = createEventReader(({ name, data }) => {
    if (name === "status") {
      const status = data as { stage: "analyzing" | "writing"; conversation_id: string };
      handlers.onStage(status.stage, status.conversation_id);
    } else if (name === "delta") {
      handlers.onText((data as { text: string }).text);
    } else if (name === "done") {
      const done = data as { message: AssistantMessageItem; follow_up_suggestions: string[] };
      finished = true;
      handlers.onDone(done.message, done.follow_up_suggestions);
    } else if (name === "error") {
      const error = data as { error_code: string; message: string };
      failure = new ApiClientError({
        message: error.message,
        status: null,
        errorCode: error.error_code,
        isNetworkError: false,
      });
    }
  });

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  for (;;) {
    const { done, value } = await reader.read().catch((reason: unknown) => {
      throw signal.aborted ? reason : connectionLost(CUT_SHORT);
    });
    if (done) break;
    push(decoder.decode(value, { stream: true }));
  }
  if (failure) throw failure;
  if (!finished) throw connectionLost(CUT_SHORT);
}
