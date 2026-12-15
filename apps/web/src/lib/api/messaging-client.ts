import { ApiClientError, AUTH_REDIRECT_EVENT } from "@/lib/api/client";
import type {
  BranchManagerWorkspaceResponse,
  BranchOperationalRequestItem,
  UpdateBranchRequestExecutionPayload,
} from "@/types/branch-ops";
import type {
  AttachmentItem,
  BusinessCardType,
  ConversationListResponse,
  ConversationMediaResponse,
  ConversationSummaryItem,
  CreateWorkFromMessagePayload,
  CreateWorkFromMessageResponse,
  DirectoryListResponse,
  MessageItem,
  MessageListResponse,
  MessagingAiAssistResponse,
  MessagingAiMode,
  MessagingPolicyResponse,
  WorkEntityType,
} from "@/types/messaging";

async function msgFetch<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("Accept", "application/json");
  if (init?.body && typeof init.body === "string" && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const res = await fetch(path, {
    ...init,
    headers,
    cache: "no-store",
    credentials: "same-origin",
  });

  if (res.status === 401 && typeof window !== "undefined") {
    window.dispatchEvent(
      new CustomEvent(AUTH_REDIRECT_EVENT, { detail: { target: "/login" } }),
    );
  }

  let data: unknown = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }

  if (!res.ok) {
    const rec =
      data && typeof data === "object"
        ? (data as { error_code?: string; message?: string; details?: unknown })
        : {};
    throw new ApiClientError({
      message: rec.message || "Không thể xử lý yêu cầu trao đổi nội bộ.",
      status: res.status,
      errorCode: rec.error_code || "REQUEST_FAILED",
      isNetworkError: false,
      details: Array.isArray(rec.details) ? (rec.details as string[]) : null,
    });
  }

  return data as T;
}

// ---------------------------------------------------------------------------
// Store Manager Workspace & Execution Separation
// ---------------------------------------------------------------------------

export function fetchBranchManagerWorkspace(
  locationId?: string | null,
  signal?: AbortSignal,
): Promise<BranchManagerWorkspaceResponse> {
  const qs = locationId ? `?location_id=${encodeURIComponent(locationId)}` : "";
  return msgFetch<BranchManagerWorkspaceResponse>(
    `/api/v1/branch-ops/manager-workspace${qs}`,
    { method: "GET", signal },
  );
}

export function updateBranchRequestExecution(
  requestId: string,
  payload: UpdateBranchRequestExecutionPayload,
): Promise<BranchOperationalRequestItem> {
  return msgFetch<BranchOperationalRequestItem>(
    `/api/v1/branch-ops/requests/${encodeURIComponent(requestId)}/execution`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

// ---------------------------------------------------------------------------
// Internal Messaging Client
// ---------------------------------------------------------------------------

export function fetchMessagingPolicy(
  signal?: AbortSignal,
): Promise<MessagingPolicyResponse> {
  return msgFetch<MessagingPolicyResponse>("/api/v1/messages/policy", {
    method: "GET",
    signal,
  });
}

export function fetchMessagingDirectory(
  signal?: AbortSignal,
): Promise<DirectoryListResponse> {
  return msgFetch<DirectoryListResponse>("/api/v1/messages/directory", {
    method: "GET",
    signal,
  });
}

export function postPresenceHeartbeat(): Promise<{ ok: boolean; server_time: string }> {
  return msgFetch("/api/v1/messages/presence/heartbeat", {
    method: "POST",
    body: JSON.stringify({}),
  });
}

export function fetchConversations(
  params?: {
    conversationType?: string;
    q?: string;
    unreadOnly?: boolean;
    limit?: number;
  },
  signal?: AbortSignal,
): Promise<ConversationListResponse> {
  const sp = new URLSearchParams();
  if (params?.conversationType && params.conversationType !== "ALL") {
    sp.set("conversation_type", params.conversationType);
  }
  if (params?.q?.trim()) {
    sp.set("q", params.q.trim());
  }
  if (params?.unreadOnly) {
    sp.set("unread_only", "true");
  }
  if (params?.limit) {
    sp.set("limit", String(params.limit));
  }
  const qs = sp.toString();
  return msgFetch<ConversationListResponse>(
    `/api/v1/messages/conversations${qs ? `?${qs}` : ""}`,
    { method: "GET", signal },
  );
}

export function openDirectConversation(
  targetUserId: number,
): Promise<ConversationSummaryItem> {
  return msgFetch<ConversationSummaryItem>("/api/v1/messages/conversations/direct", {
    method: "POST",
    body: JSON.stringify({ target_user_id: targetUserId }),
  });
}

export function createGroupConversation(payload: {
  conversation_type: "STORE_GROUP" | "EXEC_GROUP" | "ANNOUNCEMENT";
  title: string;
  description?: string | null;
  location_id?: string | null;
  member_user_ids: number[];
}): Promise<ConversationSummaryItem> {
  return msgFetch<ConversationSummaryItem>("/api/v1/messages/conversations/group", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function openWorkThread(payload: {
  work_entity_type: WorkEntityType;
  work_entity_id: string;
  title?: string | null;
}): Promise<ConversationSummaryItem> {
  return msgFetch<ConversationSummaryItem>(
    "/api/v1/messages/conversations/work-thread",
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export function fetchConversationMessages(
  conversationId: string,
  params?: {
    beforeSeq?: number;
    afterSeq?: number;
    q?: string;
    limit?: number;
  },
  signal?: AbortSignal,
): Promise<MessageListResponse> {
  const sp = new URLSearchParams();
  if (params?.beforeSeq !== undefined) {
    sp.set("before_seq", String(params.beforeSeq));
  }
  if (params?.afterSeq !== undefined) {
    sp.set("after_seq", String(params.afterSeq));
  }
  if (params?.q?.trim()) {
    sp.set("q", params.q.trim());
  }
  if (params?.limit) {
    sp.set("limit", String(params.limit));
  }
  const qs = sp.toString();
  return msgFetch<MessageListResponse>(
    `/api/v1/messages/conversations/${encodeURIComponent(conversationId)}/messages${qs ? `?${qs}` : ""}`,
    { method: "GET", signal },
  );
}

export function fetchConversationMedia(
  conversationId: string,
  signal?: AbortSignal,
): Promise<ConversationMediaResponse> {
  return msgFetch<ConversationMediaResponse>(
    `/api/v1/messages/conversations/${encodeURIComponent(conversationId)}/media`,
    { method: "GET", signal },
  );
}

export function sendChatMessage(
  conversationId: string,
  payload: {
    body_text?: string | null;
    client_message_id?: string | null;
    reply_to_message_id?: string | null;
    attachment_ids?: string[];
    mentions?: number[];
    business_card?: { card_type: BusinessCardType; entity_id: string } | null;
  },
): Promise<MessageItem> {
  return msgFetch<MessageItem>(
    `/api/v1/messages/conversations/${encodeURIComponent(conversationId)}/messages`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export function markConversationRead(
  conversationId: string,
  lastReadSeq: number,
): Promise<{ last_read_seq: number; changed: boolean }> {
  return msgFetch(
    `/api/v1/messages/conversations/${encodeURIComponent(conversationId)}/read`,
    {
      method: "POST",
      body: JSON.stringify({ last_read_seq: lastReadSeq }),
    },
  );
}

export function markConversationDelivered(
  conversationId: string,
  lastDeliveredSeq: number,
): Promise<{ last_delivered_seq: number; changed: boolean }> {
  return msgFetch(
    `/api/v1/messages/conversations/${encodeURIComponent(conversationId)}/delivered`,
    {
      method: "POST",
      body: JSON.stringify({ last_delivered_seq: lastDeliveredSeq }),
    },
  );
}

export function acknowledgeAnnouncement(
  conversationId: string,
): Promise<ConversationSummaryItem> {
  return msgFetch<ConversationSummaryItem>(
    `/api/v1/messages/conversations/${encodeURIComponent(conversationId)}/ack`,
    { method: "POST", body: JSON.stringify({}) },
  );
}

export function updateConversationPrefs(
  conversationId: string,
  payload: { is_pinned?: boolean; is_muted?: boolean },
): Promise<ConversationSummaryItem> {
  return msgFetch<ConversationSummaryItem>(
    `/api/v1/messages/conversations/${encodeURIComponent(conversationId)}/prefs`,
    {
      method: "PATCH",
      body: JSON.stringify(payload),
    },
  );
}

export function manageConversationMembers(
  conversationId: string,
  payload: { add_user_ids?: number[]; remove_user_id?: number | null },
): Promise<ConversationSummaryItem> {
  return msgFetch<ConversationSummaryItem>(
    `/api/v1/messages/conversations/${encodeURIComponent(conversationId)}/members`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export function pingTyping(
  conversationId: string,
  isTyping: boolean,
): Promise<{ ok: boolean }> {
  return msgFetch(
    `/api/v1/messages/conversations/${encodeURIComponent(conversationId)}/typing`,
    {
      method: "POST",
      body: JSON.stringify({ is_typing: isTyping }),
    },
  );
}

export function toggleMessagePin(
  conversationId: string,
  messageId: string,
): Promise<{ pinned: boolean }> {
  return msgFetch(
    `/api/v1/messages/conversations/${encodeURIComponent(conversationId)}/pins/${encodeURIComponent(messageId)}`,
    { method: "POST", body: JSON.stringify({}) },
  );
}

export function editChatMessage(
  messageId: string,
  bodyText: string,
): Promise<MessageItem> {
  return msgFetch<MessageItem>(
    `/api/v1/messages/items/${encodeURIComponent(messageId)}`,
    {
      method: "PATCH",
      body: JSON.stringify({ body_text: bodyText }),
    },
  );
}

export function recallChatMessage(messageId: string): Promise<MessageItem> {
  return msgFetch<MessageItem>(
    `/api/v1/messages/items/${encodeURIComponent(messageId)}/recall`,
    { method: "POST", body: JSON.stringify({}) },
  );
}

export function hideChatMessageForSelf(
  messageId: string,
): Promise<{ hidden: boolean }> {
  return msgFetch(
    `/api/v1/messages/items/${encodeURIComponent(messageId)}/hide`,
    { method: "POST", body: JSON.stringify({}) },
  );
}

export function toggleMessageReaction(
  messageId: string,
  emoji: string,
): Promise<MessageItem> {
  return msgFetch<MessageItem>(
    `/api/v1/messages/items/${encodeURIComponent(messageId)}/reactions`,
    {
      method: "POST",
      body: JSON.stringify({ emoji }),
    },
  );
}

export function forwardChatMessage(
  messageId: string,
  targetConversationId: string,
  noteText?: string | null,
): Promise<MessageItem> {
  return msgFetch<MessageItem>(
    `/api/v1/messages/items/${encodeURIComponent(messageId)}/forward`,
    {
      method: "POST",
      body: JSON.stringify({
        target_conversation_id: targetConversationId,
        note_text: noteText || null,
      }),
    },
  );
}

export function createWorkFromChatMessage(
  messageId: string,
  payload: CreateWorkFromMessagePayload,
): Promise<CreateWorkFromMessageResponse> {
  return msgFetch<CreateWorkFromMessageResponse>(
    `/api/v1/messages/items/${encodeURIComponent(messageId)}/create-work`,
    {
      method: "POST",
      body: JSON.stringify(payload),
    },
  );
}

export function shareReportToConversation(
  conversationId: string,
  exportId: string,
  noteText?: string | null,
): Promise<MessageItem> {
  return msgFetch<MessageItem>(
    `/api/v1/messages/conversations/${encodeURIComponent(conversationId)}/share-report`,
    {
      method: "POST",
      body: JSON.stringify({
        export_id: exportId,
        note_text: noteText || null,
      }),
    },
  );
}

export function requestMessagingAiAssist(
  conversationId: string,
  payload: {
    mode: MessagingAiMode;
    focus_message_id?: string | null;
    user_instruction?: string | null;
  },
  signal?: AbortSignal,
): Promise<MessagingAiAssistResponse> {
  return msgFetch<MessagingAiAssistResponse>(
    `/api/v1/messages/conversations/${encodeURIComponent(conversationId)}/ai-assist`,
    {
      method: "POST",
      body: JSON.stringify(payload),
      signal,
    },
  );
}

/**
 * Multipart attachment upload with real XHR progress reporting and AbortController cancel support.
 */
export function uploadChatAttachment(
  conversationId: string,
  file: File,
  options?: {
    onProgress?: (pct: number) => void;
    signal?: AbortSignal;
  },
): Promise<AttachmentItem> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/v1/messages/attachments");
    xhr.withCredentials = true;

    const onAbort = () => {
      xhr.abort();
      reject(new DOMException("Upload cancelled", "AbortError"));
    };
    if (options?.signal) {
      if (options.signal.aborted) {
        reject(new DOMException("Upload cancelled", "AbortError"));
        return;
      }
      options.signal.addEventListener("abort", onAbort, { once: true });
    }

    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable && ev.total > 0) {
        options?.onProgress?.(Math.min(100, Math.round((ev.loaded / ev.total) * 100)));
      }
    };

    xhr.onload = () => {
      options?.signal?.removeEventListener("abort", onAbort);
      let parsed: unknown = null;
      try {
        parsed = JSON.parse(xhr.responseText);
      } catch {
        parsed = null;
      }
      if (xhr.status >= 200 && xhr.status < 300 && parsed) {
        resolve(parsed as AttachmentItem);
        return;
      }
      const rec =
        parsed && typeof parsed === "object"
          ? (parsed as { error_code?: string; message?: string; details?: unknown })
          : {};
      reject(
        new ApiClientError({
          message:
            rec.message ||
            "Không thể tải tệp lên. Vui lòng kiểm tra định dạng và dung lượng.",
          status: xhr.status || 500,
          errorCode: rec.error_code || "UPLOAD_FAILED",
          isNetworkError: false,
          details: Array.isArray(rec.details) ? (rec.details as string[]) : null,
        }),
      );
    };

    xhr.onerror = () => {
      options?.signal?.removeEventListener("abort", onAbort);
      reject(
        new ApiClientError({
          message: "Mất kết nối khi tải tệp lên. Vui lòng thử lại.",
          status: null,
          errorCode: "NETWORK_ERROR",
          isNetworkError: true,
        }),
      );
    };

    const form = new FormData();
    form.append("conversation_id", conversationId);
    form.append("file", file);
    xhr.send(form);
  });
}
