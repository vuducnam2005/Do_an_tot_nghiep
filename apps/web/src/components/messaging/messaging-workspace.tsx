"use client";

import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ClipboardEvent,
  type DragEvent,
  type KeyboardEvent,
} from "react";
import { useSearchParams } from "next/navigation";
import {
  AlertTriangle,
  ArrowDown,
  ArrowLeft,
  Bell,
  BellOff,
  Briefcase,
  Check,
  CheckCheck,
  Copy,
  CornerUpLeft,
  Download,
  Edit3,
  EyeOff,
  FileText,
  Forward,
  Info,
  Loader2,
  Megaphone,
  MessageSquare,
  MessageSquarePlus,
  Paperclip,
  Pin,
  RefreshCw,
  RotateCcw,
  Search,
  Send,
  Smile,
  Trash2,
  Users,
  Wifi,
  WifiOff,
  X,
} from "lucide-react";
import { BusinessCardBubble } from "@/components/messaging/business-card-bubble";
import { MessagingInfoPanel } from "@/components/messaging/messaging-info-panel";
import {
  CreateWorkFromMessageModal,
  ForwardMessageModal,
  ImageLightboxModal,
  NewConversationModal,
  ShareBusinessCardModal,
} from "@/components/messaging/messaging-modals";
import { useMessagingRealtime } from "@/components/messaging/messaging-realtime-provider";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import {
  acknowledgeAnnouncement,
  editChatMessage,
  fetchConversationMessages,
  fetchConversations,
  fetchMessagingDirectory,
  fetchMessagingPolicy,
  hideChatMessageForSelf,
  markConversationDelivered,
  markConversationRead,
  pingTyping,
  recallChatMessage,
  sendChatMessage,
  toggleMessagePin,
  toggleMessageReaction,
  uploadChatAttachment,
} from "@/lib/api/messaging-client";
import { formatUserFacingError } from "@/lib/plain-language";
import { cn } from "@/lib/utils";
import type { AuthUserPublic } from "@/types/auth";
import type {
  AttachmentItem,
  BusinessCardType,
  ConversationSummaryItem,
  DirectoryUserItem,
  MessageItem,
  MessagingPolicyResponse,
} from "@/types/messaging";

const QUICK_REACTIONS = ["👍", "✅", "❤️", "👀", "🙏"] as const;
const QUICK_EMOJIS = [
  "👍",
  "✅",
  "🙏",
  "👏",
  "😊",
  "🔥",
  "⚠️",
  "📦",
  "🧾",
  "💡",
] as const;

interface StagedUploadItem {
  localId: string;
  file: File;
  previewUrl: string | null;
  progress: number;
  status: "UPLOADING" | "READY" | "ERROR";
  attachment: AttachmentItem | null;
  errorMsg?: string;
  abortController?: AbortController;
}

function formatTimeShort(iso: string | null | undefined): string {
  if (!iso) {
    return "";
  }
  const dt = new Date(iso);
  if (Number.isNaN(dt.getTime())) {
    return "";
  }
  return dt.toLocaleTimeString("vi-VN", { hour: "2-digit", minute: "2-digit" });
}

function formatDayDivider(iso: string): string {
  const dt = new Date(iso);
  const now = new Date();
  const sameDay =
    dt.getFullYear() === now.getFullYear() &&
    dt.getMonth() === now.getMonth() &&
    dt.getDate() === now.getDate();
  if (sameDay) {
    return "Hôm nay";
  }
  const yest = new Date(now);
  yest.setDate(now.getDate() - 1);
  if (
    dt.getFullYear() === yest.getFullYear() &&
    dt.getMonth() === yest.getMonth() &&
    dt.getDate() === yest.getDate()
  ) {
    return "Hôm qua";
  }
  return dt.toLocaleDateString("vi-VN", {
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
  });
}

function dayKey(iso: string): string {
  const dt = new Date(iso);
  return `${dt.getFullYear()}-${dt.getMonth()}-${dt.getDate()}`;
}

function formatSize(bytes: number): string {
  if (bytes >= 1024 * 1024) {
    return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
  }
  if (bytes >= 1024) {
    return `${Math.round(bytes / 1024)} KB`;
  }
  return `${bytes} B`;
}

function initialsOf(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) {
    return "NV";
  }
  if (parts.length === 1) {
    return parts[0].slice(0, 2).toUpperCase();
  }
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

function draftKey(userId: number, convId: string): string {
  return `rda.msg.draft.v1.${userId}.${convId}`;
}

function readDraft(userId: number, convId: string): string {
  try {
    return window.sessionStorage.getItem(draftKey(userId, convId)) ?? "";
  } catch {
    return "";
  }
}

function writeDraft(userId: number, convId: string, text: string) {
  try {
    if (!text) {
      window.sessionStorage.removeItem(draftKey(userId, convId));
    } else {
      window.sessionStorage.setItem(draftKey(userId, convId), text);
    }
  } catch {
    // ignore private storage restrictions
  }
}

function makeClientMessageId(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return `cmsg_${crypto.randomUUID().replace(/-/g, "").slice(0, 20)}`;
  }
  return `cmsg_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 10)}`;
}

export function MessagingWorkspace({ user }: { user: AuthUserPublic }) {
  const searchParams = useSearchParams();
  const initialConvParam = searchParams.get("conversation");
  const initialTypeParam = searchParams.get("type") || "ALL";
  const initialUnreadParam = searchParams.get("unread") === "1";

  const {
    connectionState,
    browserNotificationsEnabled,
    setBrowserNotificationsEnabled,
    refreshCounts,
    subscribe,
  } = useMessagingRealtime();

  // Directory & policy
  const [policy, setPolicy] = useState<MessagingPolicyResponse | null>(null);
  const [directory, setDirectory] = useState<DirectoryUserItem[]>([]);
  const [canManageGroups, setCanManageGroups] = useState(false);
  const [canBroadcast, setCanBroadcast] = useState(false);

  // Conversations list
  const [convStatus, setConvStatus] = useState<"loading" | "success" | "error">("loading");
  const [conversations, setConversations] = useState<ConversationSummaryItem[]>([]);
  const [convError, setConvError] = useState("");
  const [convSearch, setConvSearch] = useState("");
  const [convTypeFilter, setConvTypeFilter] = useState(initialTypeParam);
  const [unreadOnly, setUnreadOnly] = useState(initialUnreadParam);
  const [activeConvId, setActiveConvId] = useState<string | null>(initialConvParam);

  // Active conversation messages
  const [msgStatus, setMsgStatus] = useState<"idle" | "loading" | "success" | "error">("idle");
  const [activeConvDetail, setActiveConvDetail] = useState<ConversationSummaryItem | null>(null);
  const [messages, setMessages] = useState<MessageItem[]>([]);
  const [pinnedMessages, setPinnedMessages] = useState<MessageItem[]>([]);
  const [hasMoreOlder, setHasMoreOlder] = useState(false);
  const [loadingOlder, setLoadingOlder] = useState(false);
  const [msgError, setMsgError] = useState("");

  // In-conversation search
  const [inConvSearchOpen, setInConvSearchOpen] = useState(false);
  const [inConvSearchText, setInConvSearchText] = useState("");
  const [searchResults, setSearchResults] = useState<MessageItem[] | null>(null);
  const [searchBusy, setSearchBusy] = useState(false);

  // Scroll & new messages indicator
  const messageListRef = useRef<HTMLDivElement | null>(null);
  const [isNearBottom, setIsNearBottom] = useState(true);
  const [newBelowCount, setNewBelowCount] = useState(0);
  const [highlightedMsgId, setHighlightedMsgId] = useState<string | null>(null);

  // Composer state
  const [composerText, setComposerText] = useState("");
  const [replyTarget, setReplyTarget] = useState<MessageItem | null>(null);
  const [editingMsg, setEditingMsg] = useState<MessageItem | null>(null);
  const [pendingCard, setPendingCard] = useState<{
    card_type: BusinessCardType;
    entity_id: string;
    label: string;
  } | null>(null);
  const [stagedUploads, setStagedUploads] = useState<StagedUploadItem[]>([]);
  const [isDragOver, setIsDragOver] = useState(false);
  const [emojiPickerOpen, setEmojiPickerOpen] = useState(false);
  const [mentionQuery, setMentionQuery] = useState<string | null>(null);
  const [selectedMentions, setSelectedMentions] = useState<number[]>([]);
  const [sending, setSending] = useState(false);
  const [composerError, setComposerError] = useState("");
  const [typingUsersByConv, setTypingUsersByConv] = useState<Record<string, string[]>>({});
  const lastTypingSentAtRef = useRef(0);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);

  // Panels & Modals
  const [infoOpen, setInfoOpen] = useState(false);
  const [newModalOpen, setNewModalOpen] = useState(false);
  const [shareCardModalOpen, setShareCardModalOpen] = useState(false);
  const [forwardMsg, setForwardMsg] = useState<MessageItem | null>(null);
  const [createWorkMsg, setCreateWorkMsg] = useState<MessageItem | null>(null);
  const [lightbox, setLightbox] = useState<{
    images: AttachmentItem[];
    index: number;
  } | null>(null);
  const [openMenuMsgId, setOpenMenuMsgId] = useState<string | null>(null);
  const [copiedMsgId, setCopiedMsgId] = useState<string | null>(null);
  const [ackingAnn, setAckingAnn] = useState(false);

  const activeConversation = useMemo(
    () =>
      activeConvDetail && activeConvDetail.conversation_id === activeConvId
        ? activeConvDetail
        : conversations.find((c) => c.conversation_id === activeConvId) ?? null,
    [activeConvDetail, activeConvId, conversations],
  );

  // Initial policy & directory load
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([
      fetchMessagingPolicy(controller.signal).catch(() => null),
      fetchMessagingDirectory(controller.signal).catch(() => null),
    ]).then(([pol, dir]) => {
      if (pol) {
        setPolicy(pol);
      }
      if (dir) {
        setDirectory(dir.items);
        setCanManageGroups(dir.can_manage_groups);
        setCanBroadcast(dir.can_broadcast);
      }
    });
    return () => controller.abort();
  }, []);

  const loadConversations = useCallback(
    async (options?: { silent?: boolean; signal?: AbortSignal }) => {
      if (!options?.silent) {
        setConvStatus("loading");
      }
      setConvError("");
      try {
        const res = await fetchConversations(
          {
            conversationType: convTypeFilter,
            q: convSearch || undefined,
            unreadOnly,
            limit: 60,
          },
          options?.signal,
        );
        setConversations(res.items);
        setConvStatus("success");
        setActiveConvId((prev) => {
          if (prev && res.items.some((c) => c.conversation_id === prev)) {
            return prev;
          }
          if (initialConvParam && res.items.some((c) => c.conversation_id === initialConvParam)) {
            return initialConvParam;
          }
          // Desktop auto-selects first conversation cleanly if none picked
          if (
            !prev &&
            typeof window !== "undefined" &&
            window.innerWidth >= 1024 &&
            res.items[0]
          ) {
            return res.items[0].conversation_id;
          }
          return prev;
        });
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setConvError(
          formatUserFacingError(
            err,
            "Không thể tải danh sách hội thoại. Vui lòng thử lại.",
          ),
        );
        setConvStatus("error");
      }
    },
    [convSearch, convTypeFilter, initialConvParam, unreadOnly],
  );

  useEffect(() => {
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      void loadConversations({ signal: controller.signal });
    }, convSearch ? 220 : 0);
    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [convSearch, loadConversations]);

  const scrollToBottom = useCallback((smooth = false) => {
    const el = messageListRef.current;
    if (!el) {
      return;
    }
    el.scrollTo({
      top: el.scrollHeight,
      behavior: smooth ? "smooth" : "auto",
    });
    setIsNearBottom(true);
    setNewBelowCount(0);
  }, []);

  const markVisibleRead = useCallback(
    async (convId: string, newestSeq: number | null) => {
      if (!newestSeq || newestSeq <= 0) {
        return;
      }
      if (document.visibilityState !== "visible") {
        return;
      }
      try {
        await markConversationRead(convId, newestSeq);
        setConversations((prev) =>
          prev.map((c) =>
            c.conversation_id === convId ? { ...c, unread_count: 0 } : c,
          ),
        );
        void refreshCounts();
      } catch {
        // non-blocking
      }
    },
    [refreshCounts],
  );

  const loadActiveMessages = useCallback(
    async (
      convId: string,
      options?: { silent?: boolean; signal?: AbortSignal; scrollBottom?: boolean },
    ) => {
      if (!options?.silent) {
        setMsgStatus("loading");
        setMsgError("");
      }
      try {
        const res = await fetchConversationMessages(
          convId,
          { limit: 40 },
          options?.signal,
        );
        setActiveConvDetail(res.conversation);
        setMessages((prev) => {
          const failedLocals = prev.filter(
            (m) =>
              m.conversation_id === convId && m.local_status === "FAILED",
          );
          return [...res.items, ...failedLocals];
        });
        setPinnedMessages(res.pinned_messages);
        setHasMoreOlder(res.has_more_older);
        setMsgStatus("success");

        if (res.newest_seq) {
          void markConversationDelivered(convId, res.newest_seq).catch(() => {});
          if (options?.scrollBottom !== false) {
            window.requestAnimationFrame(() => {
              scrollToBottom(false);
              void markVisibleRead(convId, res.newest_seq);
            });
          }
        }
      } catch (err) {
        if (err instanceof DOMException && err.name === "AbortError") {
          return;
        }
        setMsgError(
          formatUserFacingError(
            err,
            "Không thể tải lịch sử tin nhắn của hội thoại này.",
          ),
        );
        setMsgStatus("error");
      }
    },
    [markVisibleRead, scrollToBottom],
  );

  // Switch active conversation: reset transient UI states during render, then fetch messages asynchronously
  const [prevSyncedConvId, setPrevSyncedConvId] = useState<string | null>(null);
  if (activeConvId !== prevSyncedConvId) {
    setPrevSyncedConvId(activeConvId);
    if (!activeConvId) {
      setActiveConvDetail(null);
      setMessages([]);
      setPinnedMessages([]);
      setMsgStatus("idle");
      setMsgError("");
    } else {
      setReplyTarget(null);
      setEditingMsg(null);
      setPendingCard(null);
      setStagedUploads([]);
      setComposerError("");
      setInConvSearchOpen(false);
      setInConvSearchText("");
      setSearchResults(null);
      setNewBelowCount(0);
      setComposerText(readDraft(user.id, activeConvId));
      setMsgStatus("loading");
      setMsgError("");
    }
  }

  useEffect(() => {
    if (!activeConvId) {
      return;
    }
    const controller = new AbortController();

    // Reflect selected conversation in URL cleanly without triggering Next SSR navigation
    try {
      const nextSp = new URLSearchParams(window.location.search);
      nextSp.set("conversation", activeConvId);
      const nextUrl = `${window.location.pathname}?${nextSp.toString()}`;
      if (`${window.location.pathname}${window.location.search}` !== nextUrl) {
        window.history.replaceState(window.history.state, "", nextUrl);
      }
    } catch {
      // ignore
    }

    void Promise.resolve().then(() => {
      if (!controller.signal.aborted) {
        void loadActiveMessages(activeConvId, {
          silent: true,
          signal: controller.signal,
          scrollBottom: true,
        });
      }
    });
    return () => controller.abort();
  }, [activeConvId, loadActiveMessages]);

  // Subscribe to single shared SSE stream
  useEffect(() => {
    return subscribe((ev) => {
      const evConvId =
        typeof ev.payload.conversation_id === "string"
          ? ev.payload.conversation_id
          : null;

      if (ev.eventType === "TYPING" && evConvId) {
        const uid = Number(ev.payload.user_id || 0);
        const dname = String(ev.payload.display_name || "");
        const isT = Boolean(ev.payload.is_typing);
        if (uid && uid !== user.id && dname) {
          setTypingUsersByConv((prev) => {
            const cur = prev[evConvId] ?? [];
            const next = isT
              ? Array.from(new Set([...cur, dname]))
              : cur.filter((x) => x !== dname);
            return { ...prev, [evConvId]: next };
          });
          if (isT) {
            window.setTimeout(() => {
              setTypingUsersByConv((prev) => ({
                ...prev,
                [evConvId]: (prev[evConvId] ?? []).filter((x) => x !== dname),
              }));
            }, 8500);
          }
        }
        return;
      }

      // Refresh inbox order/unread silently
      void loadConversations({ silent: true });

      if (evConvId && evConvId === activeConvId) {
        if (ev.eventType === "MESSAGE_CREATED") {
          const senderId = Number(ev.payload.sender_user_id || 0);
          const shouldStayAtBottom = isNearBottom || senderId === user.id;
          void fetchConversationMessages(evConvId, { limit: 40 })
            .then((res) => {
              setActiveConvDetail(res.conversation);
              setMessages((prev) => {
                // Keep older loaded messages if scrolled up, merge/update newer ones cleanly
                const byId = new Map<string, MessageItem>();
                for (const m of prev) {
                  if (!m.local_status) {
                    byId.set(m.message_id, m);
                  }
                }
                for (const m of res.items) {
                  byId.set(m.message_id, m);
                }
                const merged = Array.from(byId.values()).sort((a, b) => a.seq - b.seq);
                const failedLocals = prev.filter((m) => m.local_status === "FAILED");
                return [...merged, ...failedLocals];
              });
              setPinnedMessages(res.pinned_messages);
              if (res.newest_seq) {
                void markConversationDelivered(evConvId, res.newest_seq).catch(() => {});
              }
              if (shouldStayAtBottom) {
                window.requestAnimationFrame(() => {
                  scrollToBottom(true);
                  void markVisibleRead(evConvId, res.newest_seq);
                });
              } else {
                setNewBelowCount((n) => n + 1);
              }
            })
            .catch(() => {});
        } else if (
          ev.eventType === "MESSAGE_EDITED" ||
          ev.eventType === "MESSAGE_RECALLED" ||
          ev.eventType === "REACTION_UPDATED" ||
          ev.eventType === "READ_UPDATED" ||
          ev.eventType === "DELIVERED_UPDATED" ||
          ev.eventType === "PIN_UPDATED" ||
          ev.eventType === "PARTICIPANT_UPDATED"
        ) {
          void loadActiveMessages(evConvId, {
            silent: true,
            scrollBottom: false,
          });
        }
      }
    });
  }, [
    activeConvId,
    isNearBottom,
    loadActiveMessages,
    loadConversations,
    markVisibleRead,
    scrollToBottom,
    subscribe,
    user.id,
  ]);

  // Preserve scroll position when loading older messages
  const handleLoadOlder = async () => {
    if (!activeConvId || loadingOlder || !hasMoreOlder) {
      return;
    }
    const oldest = messages.find((m) => !m.local_status)?.seq;
    if (!oldest) {
      return;
    }
    const el = messageListRef.current;
    const prevScrollHeight = el?.scrollHeight ?? 0;
    const prevScrollTop = el?.scrollTop ?? 0;
    setLoadingOlder(true);
    try {
      const res = await fetchConversationMessages(activeConvId, {
        beforeSeq: oldest,
        limit: 40,
      });
      setMessages((prev) => {
        const existingIds = new Set(prev.map((m) => m.message_id));
        const olderFresh = res.items.filter((m) => !existingIds.has(m.message_id));
        return [...olderFresh, ...prev];
      });
      setHasMoreOlder(res.has_more_older);
      window.requestAnimationFrame(() => {
        if (el) {
          const delta = el.scrollHeight - prevScrollHeight;
          el.scrollTop = prevScrollTop + delta;
        }
      });
    } catch {
      // ignore transient error
    } finally {
      setLoadingOlder(false);
    }
  };

  const handleMessageScroll = () => {
    const el = messageListRef.current;
    if (!el || !activeConvId) {
      return;
    }
    const distance = el.scrollHeight - el.scrollTop - el.clientHeight;
    const near = distance < 80;
    setIsNearBottom(near);
    if (near) {
      setNewBelowCount(0);
      const newest = [...messages].reverse().find((m) => !m.local_status)?.seq ?? null;
      if (newest && activeConversation && activeConversation.unread_count > 0) {
        void markVisibleRead(activeConvId, newest);
      }
    }
  };

  const jumpToMessage = (messageId: string) => {
    const target = document.getElementById(`msg-row-${messageId}`);
    if (target) {
      target.scrollIntoView({ behavior: "smooth", block: "center" });
      setHighlightedMsgId(messageId);
      window.setTimeout(() => setHighlightedMsgId(null), 2000);
    }
  };

  // File upload helpers (multi-file, drag-drop, clipboard paste)
  const enqueueFiles = useCallback(
    (files: FileList | File[]) => {
      if (!activeConvId || !activeConversation?.can_send) {
        return;
      }
      const list = Array.from(files);
      if (list.length === 0) {
        return;
      }
      const maxFiles = policy?.max_files_per_send ?? 5;
      const maxSingle = policy?.max_file_bytes ?? 10 * 1024 * 1024;
      const maxTotal = policy?.max_total_bytes_per_send ?? 25 * 1024 * 1024;

      if (stagedUploads.length + list.length > maxFiles) {
        setComposerError(`Mỗi lượt gửi chỉ được đính kèm tối đa ${maxFiles} tệp.`);
        return;
      }
      const currentTotal = stagedUploads.reduce((sum, u) => sum + u.file.size, 0);
      const addedTotal = list.reduce((sum, f) => sum + f.size, 0);
      if (currentTotal + addedTotal > maxTotal) {
        setComposerError("Tổng dung lượng tệp trong một lượt gửi không được vượt quá 25 MB.");
        return;
      }
      setComposerError("");

      for (const file of list) {
        const localId = `up_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
        const previewUrl = file.type.startsWith("image/")
          ? URL.createObjectURL(file)
          : null;

        if (file.size > maxSingle) {
          setStagedUploads((prev) => [
            ...prev,
            {
              localId,
              file,
              previewUrl,
              progress: 0,
              status: "ERROR",
              attachment: null,
              errorMsg: "Tệp vượt quá giới hạn 10 MB.",
            },
          ]);
          continue;
        }

        const abortController = new AbortController();
        setStagedUploads((prev) => [
          ...prev,
          {
            localId,
            file,
            previewUrl,
            progress: 5,
            status: "UPLOADING",
            attachment: null,
            abortController,
          },
        ]);

        void uploadChatAttachment(activeConvId, file, {
          signal: abortController.signal,
          onProgress: (pct) => {
            setStagedUploads((prev) =>
              prev.map((u) => (u.localId === localId ? { ...u, progress: pct } : u)),
            );
          },
        })
          .then((att) => {
            setStagedUploads((prev) =>
              prev.map((u) =>
                u.localId === localId
                  ? { ...u, status: "READY", progress: 100, attachment: att }
                  : u,
              ),
            );
          })
          .catch((err) => {
            if (err instanceof DOMException && err.name === "AbortError") {
              setStagedUploads((prev) => prev.filter((u) => u.localId !== localId));
              return;
            }
            setStagedUploads((prev) =>
              prev.map((u) =>
                u.localId === localId
                  ? {
                      ...u,
                      status: "ERROR",
                      errorMsg: formatUserFacingError(
                        err,
                        "Tải tệp thất bại. Kiểm tra định dạng JPG/PNG/WebP/PDF/XLSX/CSV/DOCX.",
                      ),
                    }
                  : u,
              ),
            );
          });
      }
    },
    [activeConvId, activeConversation?.can_send, policy, stagedUploads],
  );

  const retryUploadItem = (item: StagedUploadItem) => {
    if (!activeConvId) {
      return;
    }
    const abortController = new AbortController();
    setStagedUploads((prev) =>
      prev.map((u) =>
        u.localId === item.localId
          ? { ...u, status: "UPLOADING", progress: 5, errorMsg: undefined, abortController }
          : u,
      ),
    );
    void uploadChatAttachment(activeConvId, item.file, {
      signal: abortController.signal,
      onProgress: (pct) => {
        setStagedUploads((prev) =>
          prev.map((u) => (u.localId === item.localId ? { ...u, progress: pct } : u)),
        );
      },
    })
      .then((att) => {
        setStagedUploads((prev) =>
          prev.map((u) =>
            u.localId === item.localId
              ? { ...u, status: "READY", progress: 100, attachment: att }
              : u,
          ),
        );
      })
      .catch((err) => {
        setStagedUploads((prev) =>
          prev.map((u) =>
            u.localId === item.localId
              ? {
                  ...u,
                  status: "ERROR",
                  errorMsg: formatUserFacingError(err, "Tải tệp thất bại."),
                }
              : u,
          ),
        );
      });
  };

  const removeStagedUpload = (item: StagedUploadItem) => {
    item.abortController?.abort();
    if (item.previewUrl) {
      URL.revokeObjectURL(item.previewUrl);
    }
    setStagedUploads((prev) => prev.filter((u) => u.localId !== item.localId));
  };

  const handlePaste = (e: ClipboardEvent<HTMLTextAreaElement>) => {
    const pastedFiles: File[] = [];
    for (const item of Array.from(e.clipboardData.items)) {
      if (item.kind === "file") {
        const f = item.getAsFile();
        if (f) {
          pastedFiles.push(f);
        }
      }
    }
    if (pastedFiles.length > 0) {
      e.preventDefault();
      enqueueFiles(pastedFiles);
    }
  };

  const handleDrop = (e: DragEvent<HTMLDivElement>) => {
    e.preventDefault();
    setIsDragOver(false);
    if (e.dataTransfer.files && e.dataTransfer.files.length > 0) {
      enqueueFiles(e.dataTransfer.files);
    }
  };

  // Composer change with draft persistence, real typing ping & @mention trigger
  const handleComposerChange = (val: string) => {
    setComposerText(val);
    if (activeConvId && !editingMsg) {
      writeDraft(user.id, activeConvId, val);
    }
    // Detect trailing @mention query
    const match = val.match(/(?:^|\s)@([^\s@]{0,24})$/);
    if (match && activeConversation && activeConversation.participants.length > 1) {
      setMentionQuery(match[1].toLowerCase());
    } else {
      setMentionQuery(null);
    }
    // Throttled typing ping (max once per 4s)
    if (activeConvId && val.trim().length > 0 && Date.now() - lastTypingSentAtRef.current > 4000) {
      lastTypingSentAtRef.current = Date.now();
      void pingTyping(activeConvId, true).catch(() => {});
    }
  };

  const insertMention = (displayName: string, userId: number) => {
    const replaced = composerText.replace(
      /(^|\s)@([^\s@]{0,24})$/,
      `$1@${displayName} `,
    );
    setComposerText(replaced);
    if (activeConvId) {
      writeDraft(user.id, activeConvId, replaced);
    }
    setSelectedMentions((prev) => Array.from(new Set([...prev, userId])));
    setMentionQuery(null);
    textareaRef.current?.focus();
  };

  // Send or Edit Message (with optimistic sending + retry via client_message_id)
  const handleSubmitMessage = async (retryFailed?: MessageItem) => {
    if (!activeConvId || !activeConversation?.can_send) {
      return;
    }

    // Edit flow
    if (editingMsg && !retryFailed) {
      const cleaned = composerText.trim();
      if (!cleaned) {
        return;
      }
      setSending(true);
      setComposerError("");
      try {
        const updated = await editChatMessage(editingMsg.message_id, cleaned);
        setMessages((prev) =>
          prev.map((m) => (m.message_id === updated.message_id ? updated : m)),
        );
        setEditingMsg(null);
        setComposerText(readDraft(user.id, activeConvId));
      } catch (err) {
        setComposerError(formatUserFacingError(err, "Không thể chỉnh sửa tin nhắn."));
      } finally {
        setSending(false);
      }
      return;
    }

    if (stagedUploads.some((u) => u.status === "UPLOADING")) {
      setComposerError("Vui lòng chờ tệp đính kèm tải xong trước khi gửi.");
      return;
    }

    const bodyText = retryFailed
      ? retryFailed.body_text
      : composerText.trim() || null;
    const readyAttIds = retryFailed
      ? retryFailed.attachments.map((a) => a.attachment_id)
      : stagedUploads
          .filter((u) => u.status === "READY" && u.attachment)
          .map((u) => u.attachment!.attachment_id);
    const cardInput = retryFailed
      ? null
      : pendingCard
        ? { card_type: pendingCard.card_type, entity_id: pendingCard.entity_id }
        : null;

    if (!bodyText && readyAttIds.length === 0 && !cardInput) {
      return;
    }

    const clientMessageId =
      retryFailed?.client_message_id || makeClientMessageId();
    const replyToId = retryFailed
      ? retryFailed.reply_to?.message_id ?? null
      : replyTarget?.message_id ?? null;

    const optimisticId = retryFailed?.message_id || `local_${clientMessageId}`;
    const optimisticMsg: MessageItem = retryFailed
      ? { ...retryFailed, local_status: "SENDING", local_error: undefined }
      : {
          message_id: optimisticId,
          conversation_id: activeConvId,
          seq: (messages[messages.length - 1]?.seq ?? 0) + 1,
          sender_user_id: user.id,
          sender_username: user.username,
          sender_display_name: user.display_name,
          sender_role: user.role,
          message_type: readyAttIds.length > 0 ? "MEDIA" : "TEXT",
          body_text: bodyText,
          client_message_id: clientMessageId,
          reply_to: replyTarget
            ? {
                message_id: replyTarget.message_id,
                seq: replyTarget.seq,
                sender_display_name: replyTarget.sender_display_name,
                body_excerpt: (replyTarget.body_text || "[Tệp đính kèm]").slice(0, 100),
                is_recalled: replyTarget.is_recalled,
                has_attachments: replyTarget.attachments.length > 0,
              }
            : null,
          forwarded_from_message_id: null,
          mentions: selectedMentions,
          attachments: stagedUploads
            .filter((u) => u.attachment)
            .map((u) => u.attachment!),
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

    setComposerError("");
    if (!retryFailed) {
      setComposerText("");
      writeDraft(user.id, activeConvId, "");
      setReplyTarget(null);
      setPendingCard(null);
      setSelectedMentions([]);
      setStagedUploads([]);
      setEmojiPickerOpen(false);
    }

    setMessages((prev) => {
      const exists = prev.some((m) => m.message_id === optimisticId);
      return exists
        ? prev.map((m) => (m.message_id === optimisticId ? optimisticMsg : m))
        : [...prev, optimisticMsg];
    });
    window.requestAnimationFrame(() => scrollToBottom(true));

    setSending(true);
    try {
      const persisted = await sendChatMessage(activeConvId, {
        body_text: bodyText,
        client_message_id: clientMessageId,
        reply_to_message_id: replyToId,
        attachment_ids: readyAttIds,
        mentions: selectedMentions,
        business_card: cardInput,
      });
      setMessages((prev) => {
        const filtered = prev.filter(
          (m) =>
            m.message_id !== optimisticId && m.message_id !== persisted.message_id,
        );
        return [...filtered, persisted].sort((a, b) => a.seq - b.seq);
      });
      void loadConversations({ silent: true });
    } catch (err) {
      const errTxt = formatUserFacingError(
        err,
        "Gửi tin nhắn thất bại. Bấm Thử lại để gửi tiếp.",
      );
      setMessages((prev) =>
        prev.map((m) =>
          m.message_id === optimisticId
            ? { ...m, local_status: "FAILED", local_error: errTxt }
            : m,
        ),
      );
    } finally {
      setSending(false);
    }
  };

  // Vietnamese IME-safe Enter handling: NEVER sends during IME composition!
  const handleComposerKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.nativeEvent.isComposing || e.keyCode === 229) {
      return;
    }
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void handleSubmitMessage();
    } else if (e.key === "Escape") {
      if (editingMsg) {
        setEditingMsg(null);
        setComposerText(activeConvId ? readDraft(user.id, activeConvId) : "");
      } else if (replyTarget) {
        setReplyTarget(null);
      } else if (emojiPickerOpen) {
        setEmojiPickerOpen(false);
      }
    }
  };

  const handleRunInConvSearch = async () => {
    if (!activeConvId || !inConvSearchText.trim()) {
      setSearchResults(null);
      return;
    }
    setSearchBusy(true);
    try {
      const res = await fetchConversationMessages(activeConvId, {
        q: inConvSearchText.trim(),
        limit: 40,
      });
      setSearchResults(res.items);
    } catch {
      setSearchResults([]);
    } finally {
      setSearchBusy(false);
    }
  };

  const handleAckAnnouncement = async () => {
    if (!activeConvId || ackingAnn) {
      return;
    }
    setAckingAnn(true);
    try {
      const updated = await acknowledgeAnnouncement(activeConvId);
      setActiveConvDetail(updated);
      setConversations((prev) =>
        prev.map((c) => (c.conversation_id === updated.conversation_id ? updated : c)),
      );
      void refreshCounts();
    } finally {
      setAckingAnn(false);
    }
  };

  const handleReaction = async (msg: MessageItem, emoji: string) => {
    try {
      const updated = await toggleMessageReaction(msg.message_id, emoji);
      setMessages((prev) =>
        prev.map((m) => (m.message_id === updated.message_id ? updated : m)),
      );
    } catch {
      // ignore
    }
  };

  const handleRecall = async (msg: MessageItem) => {
    setOpenMenuMsgId(null);
    try {
      const updated = await recallChatMessage(msg.message_id);
      setMessages((prev) =>
        prev.map((m) => (m.message_id === updated.message_id ? updated : m)),
      );
      void loadConversations({ silent: true });
    } catch (err) {
      setComposerError(formatUserFacingError(err, "Không thể thu hồi tin nhắn."));
    }
  };

  const handleHideForSelf = async (msg: MessageItem) => {
    setOpenMenuMsgId(null);
    try {
      await hideChatMessageForSelf(msg.message_id);
      setMessages((prev) => prev.filter((m) => m.message_id !== msg.message_id));
    } catch {
      // ignore
    }
  };

  const handlePinToggle = async (msg: MessageItem) => {
    if (!activeConvId) {
      return;
    }
    setOpenMenuMsgId(null);
    try {
      await toggleMessagePin(activeConvId, msg.message_id);
      await loadActiveMessages(activeConvId, { silent: true, scrollBottom: false });
    } catch {
      // ignore
    }
  };

  const handleCopyText = async (msg: MessageItem) => {
    setOpenMenuMsgId(null);
    if (!msg.body_text) {
      return;
    }
    try {
      await navigator.clipboard.writeText(msg.body_text);
      setCopiedMsgId(msg.message_id);
      window.setTimeout(() => setCopiedMsgId(null), 1500);
    } catch {
      // ignore
    }
  };

  const typingNames = activeConvId
    ? Array.from(
        new Set([
          ...(activeConversation?.typing_display_names ?? []),
          ...(typingUsersByConv[activeConvId] ?? []),
        ]),
      )
    : [];

  const mentionCandidates = useMemo(() => {
    if (mentionQuery === null || !activeConversation) {
      return [];
    }
    return activeConversation.participants.filter(
      (p) =>
        p.user_id !== user.id &&
        (p.display_name.toLowerCase().includes(mentionQuery) ||
          p.username.toLowerCase().includes(mentionQuery)),
    );
  }, [activeConversation, mentionQuery, user.id]);

  const displayedMessages = searchResults ?? messages;

  return (
    <div
      data-testid="messaging-workspace"
      className="flex h-[calc(100vh-5.5rem)] min-h-[540px] w-full overflow-hidden rounded-2xl border border-border bg-surface shadow-xs"
    >
      {/* LEFT PANE: Conversation List (hidden on mobile when a conversation is open) */}
      <section
        aria-label="Danh sách hội thoại"
        className={cn(
          "flex h-full w-full shrink-0 flex-col border-r border-border bg-surface lg:w-[320px] xl:w-[340px]",
          activeConvId ? "hidden lg:flex" : "flex",
        )}
      >
        <div className="space-y-2.5 border-b border-border p-3">
          <div className="flex items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <h2 className="text-sm font-bold text-on-surface">
                Trao đổi nội bộ
              </h2>
              <span
                title={
                  connectionState === "CONNECTED"
                    ? "Đang kết nối cập nhật trực tiếp"
                    : "Đang kết nối lại..."
                }
                className={cn(
                  "inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-semibold",
                  connectionState === "CONNECTED"
                    ? "bg-success-bg text-success-text"
                    : "bg-warning-bg text-warning-text",
                )}
              >
                {connectionState === "CONNECTED" ? (
                  <Wifi className="h-2.5 w-2.5" aria-hidden="true" />
                ) : (
                  <WifiOff className="h-2.5 w-2.5" aria-hidden="true" />
                )}
                <span>
                  {connectionState === "CONNECTED" ? "Trực tuyến" : "Đang nối lại"}
                </span>
              </span>
            </div>
            <div className="flex items-center gap-1">
              <button
                type="button"
                onClick={() =>
                  void setBrowserNotificationsEnabled(!browserNotificationsEnabled)
                }
                title={
                  browserNotificationsEnabled
                    ? "Đang bật thông báo trình duyệt (bấm để tắt)"
                    : "Bật thông báo trình duyệt khi có tin mới"
                }
                aria-label="Bật hoặc tắt thông báo trình duyệt"
                className={cn(
                  "inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg border text-xs transition-colors",
                  browserNotificationsEnabled
                    ? "border-primary/30 bg-primary-soft text-primary"
                    : "border-border text-text-muted hover:bg-neutral",
                )}
              >
                {browserNotificationsEnabled ? (
                  <Bell className="h-3.5 w-3.5" aria-hidden="true" />
                ) : (
                  <BellOff className="h-3.5 w-3.5" aria-hidden="true" />
                )}
              </button>
              <Button
                type="button"
                size="sm"
                variant="primary"
                data-testid="new-conversation-btn"
                onClick={() => setNewModalOpen(true)}
                className="h-8 px-2.5 text-xs"
              >
                <MessageSquarePlus className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Mới</span>
              </Button>
            </div>
          </div>

          <div className="relative">
            <Search
              className="pointer-events-none absolute top-2.5 left-2.5 h-3.5 w-3.5 text-text-muted"
              aria-hidden="true"
            />
            <input
              type="text"
              value={convSearch}
              onChange={(e) => setConvSearch(e.target.value)}
              placeholder="Tìm hội thoại, cửa hàng, nội dung..."
              aria-label="Tìm hội thoại"
              className="h-8 w-full rounded-lg border border-border-strong bg-neutral/40 pr-3 pl-8 text-xs text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
            />
          </div>

          <div className="flex flex-wrap gap-1">
            {(
              [
                { key: "ALL", label: "Tất cả" },
                { key: "DIRECT", label: "Riêng" },
                { key: "STORE_GROUP", label: "Cửa hàng" },
                { key: "WORK_THREAD", label: "Công việc" },
                { key: "ANNOUNCEMENT", label: "Thông báo" },
              ] as const
            ).map((f) => (
              <button
                key={f.key}
                type="button"
                onClick={() => {
                  setConvTypeFilter(f.key);
                  setUnreadOnly(false);
                }}
                className={cn(
                  "cursor-pointer rounded-md px-2 py-1 text-[11px] font-medium transition-colors",
                  convTypeFilter === f.key && !unreadOnly
                    ? "bg-primary text-white"
                    : "bg-neutral text-text-secondary hover:text-on-surface",
                )}
              >
                {f.label}
              </button>
            ))}
            <button
              type="button"
              onClick={() => setUnreadOnly((prev) => !prev)}
              className={cn(
                "cursor-pointer rounded-md px-2 py-1 text-[11px] font-medium transition-colors",
                unreadOnly
                  ? "bg-danger-text text-white"
                  : "bg-neutral text-text-secondary hover:text-on-surface",
              )}
            >
              Chưa đọc
            </button>
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-2">
          {convStatus === "loading" && conversations.length === 0 ? (
            <div className="space-y-2 p-1">
              <Skeleton className="h-16 rounded-xl" />
              <Skeleton className="h-16 rounded-xl" />
              <Skeleton className="h-16 rounded-xl" />
            </div>
          ) : convStatus === "error" && conversations.length === 0 ? (
            <div className="space-y-2 rounded-xl border border-danger-border bg-danger-bg/50 p-4 text-center text-xs text-danger-text">
              <p>{convError}</p>
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => void loadConversations()}
              >
                <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                <span>Thử lại</span>
              </Button>
            </div>
          ) : conversations.length === 0 ? (
            <div className="space-y-3 rounded-xl border border-dashed border-border p-6 text-center text-xs text-text-secondary">
              <MessageSquare className="mx-auto h-7 w-7 text-text-muted" aria-hidden="true" />
              <p>Chưa có hội thoại nào khớp bộ lọc.</p>
              <Button
                type="button"
                size="sm"
                variant="primary"
                onClick={() => setNewModalOpen(true)}
              >
                Bắt đầu trao đổi mới
              </Button>
            </div>
          ) : (
            <div className="space-y-1">
              {conversations.map((c) => {
                const selected = c.conversation_id === activeConvId;
                const needAck = c.requires_announcement_ack && !c.my_announcement_acked;
                return (
                  <button
                    key={c.conversation_id}
                    type="button"
                    data-testid={`conv-item-${c.conversation_id}`}
                    onClick={() => setActiveConvId(c.conversation_id)}
                    className={cn(
                      "flex w-full cursor-pointer items-start gap-2.5 rounded-xl px-2.5 py-2.5 text-left transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary",
                      selected
                        ? "bg-primary-soft/80 ring-1 ring-primary/30"
                        : "hover:bg-neutral/70",
                    )}
                  >
                    <div className="relative shrink-0">
                      <span
                        className={cn(
                          "inline-flex h-10 w-10 items-center justify-center rounded-full text-xs font-bold",
                          c.conversation_type === "ANNOUNCEMENT"
                            ? "bg-warning-bg text-warning-text"
                            : c.conversation_type === "WORK_THREAD"
                              ? "bg-teal-100 text-teal-800"
                              : c.conversation_type === "DIRECT"
                                ? "bg-navy-900 text-white"
                                : "bg-primary-soft text-primary",
                        )}
                      >
                        {c.conversation_type === "ANNOUNCEMENT" ? (
                          <Megaphone className="h-4 w-4" aria-hidden="true" />
                        ) : c.conversation_type === "WORK_THREAD" ? (
                          <Briefcase className="h-4 w-4" aria-hidden="true" />
                        ) : c.conversation_type === "DIRECT" ? (
                          initialsOf(c.title)
                        ) : (
                          <Users className="h-4 w-4" aria-hidden="true" />
                        )}
                      </span>
                      {c.conversation_type === "DIRECT" && c.peer_online ? (
                        <span
                          aria-label="Đang trực tuyến"
                          className="absolute right-0 bottom-0 h-2.5 w-2.5 rounded-full border-2 border-surface bg-[#10B981]"
                        />
                      ) : null}
                    </div>

                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-1.5">
                        <span className="flex min-w-0 items-center gap-1">
                          {c.is_pinned ? (
                            <Pin className="h-3 w-3 shrink-0 text-primary" aria-hidden="true" />
                          ) : null}
                          <span className="truncate text-xs font-semibold text-on-surface">
                            {c.title}
                          </span>
                        </span>
                        <span className="shrink-0 text-[10px] tabular-nums text-text-muted">
                          {formatTimeShort(c.last_message_at)}
                        </span>
                      </div>
                      <div className="mt-0.5 flex items-center justify-between gap-2">
                        <p className="truncate text-[11px] text-text-secondary">
                          {c.last_message_preview || c.subtitle || "Chưa có tin nhắn"}
                        </p>
                        <div className="flex shrink-0 items-center gap-1">
                          {c.is_muted ? (
                            <BellOff className="h-3 w-3 text-text-muted" aria-hidden="true" />
                          ) : null}
                          {needAck ? (
                            <span className="rounded-full bg-warning-bg px-1.5 py-0.5 text-[9.5px] font-bold text-warning-text">
                              Xác nhận
                            </span>
                          ) : null}
                          {c.unread_count > 0 ? (
                            <span className="inline-flex min-w-[18px] items-center justify-center rounded-full bg-[#EF4444] px-1.5 py-0.5 text-[10px] leading-none font-bold tabular-nums text-white">
                              {c.unread_count > 99 ? "99+" : c.unread_count}
                            </span>
                          ) : null}
                        </div>
                      </div>
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </div>
      </section>

      {/* CENTER PANE: Active Conversation */}
      <section
        aria-label="Khung tin nhắn"
        onDragOver={(e) => {
          e.preventDefault();
          if (activeConversation?.can_send) {
            setIsDragOver(true);
          }
        }}
        onDragLeave={() => setIsDragOver(false)}
        onDrop={handleDrop}
        className={cn(
          "relative flex min-w-0 flex-1 flex-col bg-[#F8FAFC]",
          !activeConvId ? "hidden lg:flex" : "flex",
        )}
      >
        {isDragOver ? (
          <div className="pointer-events-none absolute inset-3 z-30 flex items-center justify-center rounded-2xl border-2 border-dashed border-primary bg-primary-soft/85 text-sm font-semibold text-primary">
            Thả ảnh hoặc tệp vào đây để đính kèm (tối đa 5 tệp · 10 MB/tệp)
          </div>
        ) : null}

        {!activeConversation ? (
          <div className="flex flex-1 flex-col items-center justify-center gap-3 p-8 text-center">
            <div className="flex h-14 w-14 items-center justify-center rounded-2xl bg-primary-soft text-primary">
              <MessageSquare className="h-7 w-7" aria-hidden="true" />
            </div>
            <div className="space-y-1">
              <h3 className="text-base font-semibold text-on-surface">
                Kênh trao đổi nội bộ giữa chủ doanh nghiệp &amp; cửa hàng
              </h3>
              <p className="max-w-md text-xs text-text-secondary">
                Chọn một cuộc trò chuyện bên trái hoặc tạo hội thoại mới để nhắn tin, gửi ảnh quầy kệ, chia sẻ phiếu chốt sổ, đề xuất nhập hàng và báo cáo Excel.
              </p>
            </div>
            <Button
              type="button"
              variant="primary"
              size="sm"
              onClick={() => setNewModalOpen(true)}
            >
              <MessageSquarePlus className="h-4 w-4" aria-hidden="true" />
              <span>Bắt đầu trao đổi mới</span>
            </Button>
          </div>
        ) : (
          <>
            {/* Conversation Header */}
            <header className="flex shrink-0 items-center justify-between gap-2 border-b border-border bg-surface px-3.5 py-2.5">
              <div className="flex min-w-0 items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => {
                    setActiveConvId(null);
                    setInfoOpen(false);
                  }}
                  aria-label="Quay lại danh sách hội thoại"
                  className="inline-flex h-8 w-8 shrink-0 cursor-pointer items-center justify-center rounded-lg text-text-secondary hover:bg-neutral lg:hidden"
                >
                  <ArrowLeft className="h-4 w-4" aria-hidden="true" />
                </button>
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <h3 className="truncate text-sm font-bold text-on-surface">
                      {activeConversation.title}
                    </h3>
                    {activeConversation.conversation_type === "ANNOUNCEMENT" ? (
                      <Badge variant="warning">Thông báo</Badge>
                    ) : activeConversation.conversation_type === "WORK_THREAD" ? (
                      <Badge variant="teal">Luồng công việc</Badge>
                    ) : null}
                  </div>
                  <p className="truncate text-[11px] text-text-secondary">
                    {typingNames.length > 0 ? (
                      <span className="font-medium text-primary">
                        {typingNames.join(", ")} đang nhập...
                      </span>
                    ) : activeConversation.conversation_type === "DIRECT" ? (
                      activeConversation.peer_online
                        ? "Đang trực tuyến"
                        : activeConversation.subtitle || "Ngoại tuyến"
                    ) : (
                      activeConversation.subtitle ||
                      `${activeConversation.participant_count} thành viên`
                    )}
                  </p>
                </div>
              </div>

              <div className="flex shrink-0 items-center gap-1">
                <button
                  type="button"
                  onClick={() => {
                    setInConvSearchOpen((v) => !v);
                    if (inConvSearchOpen) {
                      setSearchResults(null);
                      setInConvSearchText("");
                    }
                  }}
                  aria-label="Tìm trong hội thoại"
                  title="Tìm tin nhắn trong hội thoại"
                  className={cn(
                    "inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg border text-xs",
                    inConvSearchOpen
                      ? "border-primary/40 bg-primary-soft text-primary"
                      : "border-border text-text-secondary hover:bg-neutral",
                  )}
                >
                  <Search className="h-3.5 w-3.5" aria-hidden="true" />
                </button>
                <button
                  type="button"
                  data-testid="toggle-info-panel-btn"
                  onClick={() => setInfoOpen((v) => !v)}
                  aria-label="Thông tin hội thoại, ảnh tệp và AI"
                  title="Thông tin nhóm, ảnh/tệp và hỗ trợ AI"
                  className={cn(
                    "inline-flex h-8 items-center gap-1 rounded-lg border px-2.5 text-xs font-semibold",
                    infoOpen
                      ? "border-primary/40 bg-primary-soft text-primary"
                      : "border-border text-text-secondary hover:bg-neutral",
                  )}
                >
                  <Info className="h-3.5 w-3.5" aria-hidden="true" />
                  <span className="hidden sm:inline">Thông tin</span>
                </button>
              </div>
            </header>

            {/* In-conversation Search Bar */}
            {inConvSearchOpen ? (
              <div className="flex items-center gap-2 border-b border-border bg-surface px-3.5 py-2 text-xs">
                <input
                  type="text"
                  value={inConvSearchText}
                  onChange={(e) => setInConvSearchText(e.target.value)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter") {
                      void handleRunInConvSearch();
                    }
                  }}
                  placeholder="Nhập từ khóa cần tìm trong hội thoại..."
                  className="h-8 flex-1 rounded-lg border border-border-strong bg-surface px-3 text-xs text-on-surface"
                />
                <Button
                  type="button"
                  size="sm"
                  variant="primary"
                  disabled={searchBusy}
                  onClick={() => void handleRunInConvSearch()}
                >
                  {searchBusy ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : "Tìm"}
                </Button>
                {searchResults !== null ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setSearchResults(null);
                      setInConvSearchText("");
                    }}
                  >
                    Xóa lọc ({searchResults.length})
                  </Button>
                ) : null}
              </div>
            ) : null}

            {/* Announcement ACK Banner */}
            {activeConversation.requires_announcement_ack ? (
              <div
                className={cn(
                  "flex flex-wrap items-center justify-between gap-2 border-b px-3.5 py-2 text-xs",
                  activeConversation.my_announcement_acked
                    ? "border-success-border bg-success-bg/50 text-success-text"
                    : "border-warning-border bg-warning-bg text-warning-text",
                )}
              >
                <span className="font-medium">
                  {activeConversation.my_announcement_acked
                    ? "Bạn đã xác nhận đọc thông báo mới nhất."
                    : "Vui lòng đọc kỹ thông báo mới nhất từ ban điều hành và bấm xác nhận."}
                </span>
                {!activeConversation.my_announcement_acked ? (
                  <Button
                    type="button"
                    size="sm"
                    variant="primary"
                    data-testid="ack-announcement-btn"
                    disabled={ackingAnn}
                    onClick={() => void handleAckAnnouncement()}
                  >
                    {ackingAnn ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    ) : (
                      <Check className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                    <span>Xác nhận đã đọc</span>
                  </Button>
                ) : null}
              </div>
            ) : null}

            {/* Pinned Message Bar */}
            {pinnedMessages.length > 0 ? (
              <button
                type="button"
                onClick={() => jumpToMessage(pinnedMessages[0].message_id)}
                className="flex w-full cursor-pointer items-center justify-between gap-2 border-b border-border bg-primary-soft/45 px-3.5 py-1.5 text-left text-xs hover:bg-primary-soft/75"
              >
                <span className="flex min-w-0 items-center gap-1.5">
                  <Pin className="h-3 w-3 shrink-0 text-primary" aria-hidden="true" />
                  <span className="font-semibold text-primary">Tin ghim:</span>
                  <span className="truncate text-on-surface">
                    {pinnedMessages[0].sender_display_name}:{" "}
                    {pinnedMessages[0].body_text || "[Đính kèm / Thẻ nghiệp vụ]"}
                  </span>
                </span>
                {pinnedMessages.length > 1 ? (
                  <Badge variant="neutral">+{pinnedMessages.length - 1}</Badge>
                ) : null}
              </button>
            ) : null}

            {/* Message Feed */}
            <div
              ref={messageListRef}
              onScroll={handleMessageScroll}
              className="relative flex-1 overflow-y-auto px-3 py-4 sm:px-5"
            >
              {hasMoreOlder && searchResults === null ? (
                <div className="mb-3 flex justify-center">
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={loadingOlder}
                    onClick={() => void handleLoadOlder()}
                    className="h-7 rounded-full text-[11px]"
                  >
                    {loadingOlder ? (
                      <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
                    ) : null}
                    <span>Tải tin nhắn cũ hơn</span>
                  </Button>
                </div>
              ) : null}

              {msgStatus === "loading" && messages.length === 0 ? (
                <div className="space-y-3">
                  <Skeleton className="h-14 w-2/3 rounded-2xl" />
                  <Skeleton className="ml-auto h-14 w-1/2 rounded-2xl" />
                  <Skeleton className="h-20 w-3/4 rounded-2xl" />
                </div>
              ) : msgStatus === "error" && messages.length === 0 ? (
                <div className="mx-auto max-w-md space-y-2 rounded-xl border border-danger-border bg-danger-bg/60 p-4 text-center text-xs text-danger-text">
                  <p>{msgError}</p>
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() =>
                      activeConvId && void loadActiveMessages(activeConvId)
                    }
                  >
                    <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>Thử lại</span>
                  </Button>
                </div>
              ) : displayedMessages.length === 0 ? (
                <div className="py-10 text-center text-xs text-text-secondary">
                  {searchResults !== null
                    ? "Không tìm thấy tin nhắn nào khớp từ khóa."
                    : "Chưa có tin nhắn trong hội thoại này. Hãy gửi lời chào hoặc đính kèm tài liệu đầu tiên."}
                </div>
              ) : (
                <div className="space-y-1.5">
                  {displayedMessages.map((msg, idx) => {
                    const prev = idx > 0 ? displayedMessages[idx - 1] : null;
                    const showDay = !prev || dayKey(prev.created_at) !== dayKey(msg.created_at);
                    const isMine = msg.sender_user_id === user.id;
                    const groupedWithPrev =
                      !showDay &&
                      prev &&
                      prev.sender_user_id === msg.sender_user_id &&
                      prev.message_type !== "SYSTEM_EVENT" &&
                      msg.message_type !== "SYSTEM_EVENT";

                    const imageAttachments = msg.attachments.filter(
                      (a) => a.file_kind === "IMAGE",
                    );
                    const docAttachments = msg.attachments.filter(
                      (a) => a.file_kind !== "IMAGE",
                    );

                    return (
                      <div key={msg.message_id}>
                        {showDay ? (
                          <div className="my-3 flex items-center justify-center">
                            <span className="rounded-full bg-border/60 px-3 py-0.5 text-[10.5px] font-medium text-text-secondary">
                              {formatDayDivider(msg.created_at)}
                            </span>
                          </div>
                        ) : null}

                        {msg.message_type === "SYSTEM_EVENT" ? (
                          <div
                            id={`msg-row-${msg.message_id}`}
                            className="my-2 flex justify-center"
                          >
                            <div className="max-w-lg rounded-xl border border-border bg-surface px-3.5 py-2 text-center text-[11.5px] text-text-secondary shadow-2xs">
                              <span>{msg.body_text}</span>
                              <span className="ml-2 text-[10px] text-text-muted">
                                {formatTimeShort(msg.created_at)}
                              </span>
                            </div>
                          </div>
                        ) : (
                          <div
                            id={`msg-row-${msg.message_id}`}
                            className={cn(
                              "group flex items-end gap-2 transition-colors",
                              isMine ? "justify-end" : "justify-start",
                              !groupedWithPrev ? "mt-3" : "mt-0.5",
                              highlightedMsgId === msg.message_id
                                ? "rounded-xl bg-primary-soft/60 p-1"
                                : "",
                            )}
                          >
                            {/* Avatar for other participants */}
                            {!isMine ? (
                              <div className="w-7 shrink-0">
                                {!groupedWithPrev ? (
                                  <span className="inline-flex h-7 w-7 items-center justify-center rounded-full bg-navy-900 text-[10px] font-bold text-white">
                                    {initialsOf(msg.sender_display_name)}
                                  </span>
                                ) : null}
                              </div>
                            ) : null}

                            <div
                              className={cn(
                                "flex min-w-0 max-w-[82%] flex-col sm:max-w-[70%]",
                                isMine ? "items-end" : "items-start",
                              )}
                            >
                              {!isMine &&
                              !groupedWithPrev &&
                              activeConversation.conversation_type !== "DIRECT" ? (
                                <span className="mb-0.5 px-1 text-[11px] font-semibold text-text-secondary">
                                  {msg.sender_display_name}
                                </span>
                              ) : null}

                              <div
                                className={cn(
                                  "relative max-w-full overflow-hidden rounded-2xl px-3.5 py-2 text-[13px] leading-relaxed shadow-2xs",
                                  msg.is_recalled
                                    ? "border border-dashed border-border bg-surface text-text-muted italic"
                                    : isMine
                                      ? "bg-primary text-white"
                                      : "border border-border bg-surface text-on-surface",
                                )}
                              >
                                {msg.forwarded_from_message_id && !msg.is_recalled ? (
                                  <p
                                    className={cn(
                                      "mb-1 flex items-center gap-1 text-[10.5px] italic",
                                      isMine ? "text-white/80" : "text-text-muted",
                                    )}
                                  >
                                    <Forward className="h-3 w-3" aria-hidden="true" />
                                    <span>Tin nhắn chuyển tiếp</span>
                                  </p>
                                ) : null}

                                {/* Reply quote */}
                                {msg.reply_to ? (
                                  <button
                                    type="button"
                                    onClick={() => jumpToMessage(msg.reply_to!.message_id)}
                                    className={cn(
                                      "mb-1.5 block w-full min-w-0 cursor-pointer overflow-hidden rounded-lg border-l-2 px-2.5 py-1.5 text-left text-[11px]",
                                      isMine
                                        ? "border-white/70 bg-white/15 text-white/95"
                                        : "border-primary bg-neutral/80 text-text-secondary",
                                    )}
                                  >
                                    <p className="font-semibold">
                                      {msg.reply_to.sender_display_name}
                                    </p>
                                    <p className="truncate">
                                      {msg.reply_to.body_excerpt}
                                    </p>
                                  </button>
                                ) : null}

                                {/* Body Text */}
                                {msg.is_recalled ? (
                                  <span>Tin nhắn đã được thu hồi</span>
                                ) : msg.body_text ? (
                                  <p className="whitespace-pre-wrap break-words">
                                    {msg.body_text}
                                  </p>
                                ) : null}

                                {/* Multi-Image Album */}
                                {!msg.is_recalled && imageAttachments.length > 0 ? (
                                  <div
                                    className={cn(
                                      "mt-2 grid gap-1.5",
                                      imageAttachments.length === 1
                                        ? "grid-cols-1"
                                        : imageAttachments.length === 2
                                          ? "grid-cols-2"
                                          : "grid-cols-2 sm:grid-cols-3",
                                    )}
                                  >
                                    {imageAttachments.map((img, iIdx) => (
                                      <button
                                        key={img.attachment_id}
                                        type="button"
                                        onClick={() =>
                                          setLightbox({
                                            images: imageAttachments,
                                            index: iIdx,
                                          })
                                        }
                                        className="overflow-hidden rounded-xl border border-black/10 bg-black/5 cursor-pointer"
                                      >
                                        {/* eslint-disable-next-line @next/next/no-img-element */}
                                        <img
                                          src={img.thumbnail_url || img.download_url}
                                          alt={img.original_filename}
                                          loading="lazy"
                                          className={cn(
                                            "w-full object-cover",
                                            imageAttachments.length === 1
                                              ? "max-h-64"
                                              : "h-28",
                                          )}
                                        />
                                      </button>
                                    ))}
                                  </div>
                                ) : null}

                                {/* Document Attachments */}
                                {!msg.is_recalled && docAttachments.length > 0 ? (
                                  <div className="mt-2 space-y-1.5">
                                    {docAttachments.map((att) => (
                                      <a
                                        key={att.attachment_id}
                                        href={att.download_url}
                                        download={att.original_filename}
                                        className={cn(
                                          "flex items-center justify-between gap-2.5 rounded-xl border px-3 py-2 text-xs transition-colors",
                                          isMine
                                            ? "border-white/25 bg-white/15 text-white hover:bg-white/25"
                                            : "border-border bg-neutral/60 text-on-surface hover:bg-neutral",
                                        )}
                                      >
                                        <div className="flex min-w-0 items-center gap-2">
                                          <FileText className="h-4 w-4 shrink-0" aria-hidden="true" />
                                          <div className="min-w-0">
                                            <p className="truncate font-semibold">
                                              {att.original_filename}
                                            </p>
                                            <p
                                              className={cn(
                                                "text-[10.5px]",
                                                isMine ? "text-white/80" : "text-text-muted",
                                              )}
                                            >
                                              {formatSize(att.size_bytes)} · {att.file_kind}
                                            </p>
                                          </div>
                                        </div>
                                        <Download className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                                      </a>
                                    ))}
                                  </div>
                                ) : null}

                                {/* Live Permission-Checked Business Card */}
                                {!msg.is_recalled && msg.business_card ? (
                                  <BusinessCardBubble
                                    card={msg.business_card}
                                    isMine={isMine}
                                  />
                                ) : null}

                                {/* Meta Footer: time, edited, delivery/read state */}
                                <div
                                  className={cn(
                                    "mt-1 flex items-center justify-end gap-1.5 text-[10px]",
                                    isMine && !msg.is_recalled
                                      ? "text-white/75"
                                      : "text-text-muted",
                                  )}
                                >
                                  {msg.is_pinned ? (
                                    <Pin className="h-2.5 w-2.5" aria-hidden="true" />
                                  ) : null}
                                  {msg.is_edited ? <span>Đã chỉnh sửa</span> : null}
                                  <span className="tabular-nums">
                                    {formatTimeShort(msg.created_at)}
                                  </span>
                                  {isMine && !msg.is_recalled ? (
                                    msg.local_status === "SENDING" ? (
                                      <span>Đang gửi...</span>
                                    ) : msg.local_status === "FAILED" ? (
                                      <button
                                        type="button"
                                        onClick={() => void handleSubmitMessage(msg)}
                                        className="inline-flex cursor-pointer items-center gap-0.5 rounded bg-red-600 px-1.5 py-0.5 font-semibold text-white"
                                      >
                                        <RotateCcw className="h-2.5 w-2.5" aria-hidden="true" />
                                        Thử lại
                                      </button>
                                    ) : msg.delivery_state === "READ" ? (
                                      <span
                                        title={`Đã đọc bởi ${msg.read_by_count} người`}
                                        className="inline-flex items-center gap-0.5"
                                      >
                                        <CheckCheck className="h-3 w-3" aria-hidden="true" />
                                        Đã xem
                                      </span>
                                    ) : msg.delivery_state === "DELIVERED" ? (
                                      <span className="inline-flex items-center gap-0.5">
                                        <CheckCheck className="h-3 w-3 opacity-70" aria-hidden="true" />
                                        Đã nhận
                                      </span>
                                    ) : (
                                      <span className="inline-flex items-center gap-0.5">
                                        <Check className="h-3 w-3 opacity-75" aria-hidden="true" />
                                        Đã lưu
                                      </span>
                                    )
                                  ) : null}
                                </div>
                              </div>

                              {/* Reactions Row */}
                              {msg.reactions.length > 0 && !msg.is_recalled ? (
                                <div className="mt-1 flex flex-wrap gap-1 px-1">
                                  {msg.reactions.map((rx) => (
                                    <button
                                      key={rx.emoji}
                                      type="button"
                                      title={rx.reactor_names.join(", ")}
                                      onClick={() => void handleReaction(msg, rx.emoji)}
                                      className={cn(
                                        "inline-flex cursor-pointer items-center gap-1 rounded-full border px-1.5 py-0.5 text-[11px]",
                                        rx.reacted_by_me
                                          ? "border-primary bg-primary-soft text-primary font-semibold"
                                          : "border-border bg-surface text-on-surface hover:bg-neutral",
                                      )}
                                    >
                                      <span>{rx.emoji}</span>
                                      <span className="tabular-nums">{rx.count}</span>
                                    </button>
                                  ))}
                                </div>
                              ) : null}

                              {/* Compact Action Bar on hover/focus */}
                              {!msg.local_status && !msg.is_recalled ? (
                                <div className="mt-0.5 flex flex-wrap items-center gap-0.5 opacity-90 sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100">
                                  {QUICK_REACTIONS.map((em, rIdx) => (
                                    <button
                                      key={em}
                                      type="button"
                                      onClick={() => void handleReaction(msg, em)}
                                      aria-label={`Thả biểu cảm ${em}`}
                                      className={cn(
                                        "h-6 w-6 cursor-pointer items-center justify-center rounded-md text-xs hover:bg-surface",
                                        rIdx === 0 ? "inline-flex" : "hidden sm:inline-flex",
                                      )}
                                    >
                                      {em}
                                    </button>
                                  ))}
                                  {activeConversation.can_send ? (
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setReplyTarget(msg);
                                        textareaRef.current?.focus();
                                      }}
                                      title="Trả lời"
                                      aria-label="Trả lời tin nhắn"
                                      className="inline-flex h-6 cursor-pointer items-center gap-0.5 rounded-md px-1.5 text-[11px] text-text-secondary hover:bg-surface hover:text-on-surface"
                                    >
                                      <CornerUpLeft className="h-3 w-3" aria-hidden="true" />
                                    </button>
                                  ) : null}
                                  <button
                                    type="button"
                                    onClick={() => setForwardMsg(msg)}
                                    title="Chuyển tiếp"
                                    aria-label="Chuyển tiếp tin nhắn"
                                    className="inline-flex h-6 cursor-pointer items-center rounded-md px-1.5 text-[11px] text-text-secondary hover:bg-surface hover:text-on-surface"
                                  >
                                    <Forward className="h-3 w-3" aria-hidden="true" />
                                  </button>
                                  {msg.body_text ? (
                                    <button
                                      type="button"
                                      onClick={() => void handleCopyText(msg)}
                                      title="Sao chép"
                                      aria-label="Sao chép nội dung"
                                      className="inline-flex h-6 cursor-pointer items-center rounded-md px-1.5 text-[11px] text-text-secondary hover:bg-surface hover:text-on-surface"
                                    >
                                      {copiedMsgId === msg.message_id ? (
                                        <Check className="h-3 w-3 text-success-text" aria-hidden="true" />
                                      ) : (
                                        <Copy className="h-3 w-3" aria-hidden="true" />
                                      )}
                                    </button>
                                  ) : null}
                                  <button
                                    type="button"
                                    onClick={() =>
                                      setOpenMenuMsgId((prev) =>
                                        prev === msg.message_id ? null : msg.message_id,
                                      )
                                    }
                                    className="inline-flex h-6 cursor-pointer items-center rounded-md px-1.5 text-[11px] font-medium text-text-secondary hover:bg-surface hover:text-on-surface"
                                  >
                                    Thêm
                                  </button>
                                </div>
                              ) : null}

                              {openMenuMsgId === msg.message_id ? (
                                <div className="mt-1 flex flex-wrap gap-1 rounded-xl border border-border bg-surface p-1.5 text-[11px] shadow-md">
                                  {activeConversation.can_send ? (
                                    <button
                                      type="button"
                                      onClick={() => void handlePinToggle(msg)}
                                      className="inline-flex cursor-pointer items-center gap-1 rounded-md px-2 py-1 hover:bg-neutral"
                                    >
                                      <Pin className="h-3 w-3" aria-hidden="true" />
                                      {msg.is_pinned ? "Bỏ ghim" : "Ghim tin"}
                                    </button>
                                  ) : null}
                                  {(user.permissions.includes("alerts:triage") ||
                                    user.permissions.includes("branch_requests:create")) ? (
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setOpenMenuMsgId(null);
                                        setCreateWorkMsg(msg);
                                      }}
                                      className="inline-flex cursor-pointer items-center gap-1 rounded-md px-2 py-1 text-primary hover:bg-primary-soft/50"
                                    >
                                      <Briefcase className="h-3 w-3" aria-hidden="true" />
                                      Tạo việc / Đề xuất
                                    </button>
                                  ) : null}
                                  {msg.can_edit ? (
                                    <button
                                      type="button"
                                      onClick={() => {
                                        setOpenMenuMsgId(null);
                                        setEditingMsg(msg);
                                        setComposerText(msg.body_text || "");
                                        textareaRef.current?.focus();
                                      }}
                                      className="inline-flex cursor-pointer items-center gap-1 rounded-md px-2 py-1 hover:bg-neutral"
                                    >
                                      <Edit3 className="h-3 w-3" aria-hidden="true" />
                                      Sửa tin
                                    </button>
                                  ) : null}
                                  {msg.can_recall ? (
                                    <button
                                      type="button"
                                      onClick={() => void handleRecall(msg)}
                                      className="inline-flex cursor-pointer items-center gap-1 rounded-md px-2 py-1 text-danger-text hover:bg-danger-bg"
                                    >
                                      <Trash2 className="h-3 w-3" aria-hidden="true" />
                                      Thu hồi
                                    </button>
                                  ) : null}
                                  <button
                                    type="button"
                                    onClick={() => void handleHideForSelf(msg)}
                                    className="inline-flex cursor-pointer items-center gap-1 rounded-md px-2 py-1 text-text-secondary hover:bg-neutral"
                                  >
                                    <EyeOff className="h-3 w-3" aria-hidden="true" />
                                    Xóa khỏi phía tôi
                                  </button>
                                </div>
                              ) : null}
                            </div>
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>
              )}

              {/* Floating Scroll-to-latest / Unread-below pill */}
              {!isNearBottom ? (
                <div className="sticky bottom-2 mt-2 flex justify-center">
                  <button
                    type="button"
                    onClick={() => {
                      scrollToBottom(true);
                      const newest =
                        [...messages].reverse().find((m) => !m.local_status)?.seq ??
                        null;
                      if (activeConvId && newest) {
                        void markVisibleRead(activeConvId, newest);
                      }
                    }}
                    className="inline-flex cursor-pointer items-center gap-1.5 rounded-full bg-navy-900 px-3.5 py-1.5 text-xs font-semibold text-white shadow-lg hover:bg-navy-800"
                  >
                    <ArrowDown className="h-3.5 w-3.5" aria-hidden="true" />
                    <span>
                      {newBelowCount > 0
                        ? `${newBelowCount} tin nhắn mới`
                        : "Về tin mới nhất"}
                    </span>
                  </button>
                </div>
              ) : null}
            </div>

            {/* COMPOSER */}
            {activeConversation.can_send ? (
              <footer className="shrink-0 border-t border-border bg-surface p-3">
                {composerError ? (
                  <div className="mb-2 flex items-center justify-between gap-2 rounded-lg border border-danger-border bg-danger-bg px-3 py-1.5 text-xs text-danger-text">
                    <span className="flex items-center gap-1.5">
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      {composerError}
                    </span>
                    <button
                      type="button"
                      onClick={() => setComposerError("")}
                      aria-label="Đóng thông báo lỗi"
                      className="cursor-pointer"
                    >
                      <X className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </div>
                ) : null}

                {/* Reply or Edit Banner */}
                {replyTarget ? (
                  <div className="mb-2 flex items-center justify-between gap-2 rounded-lg border-l-2 border-primary bg-primary-soft/50 px-3 py-1.5 text-xs">
                    <div className="min-w-0">
                      <p className="font-semibold text-primary">
                        Đang trả lời {replyTarget.sender_display_name}
                      </p>
                      <p className="truncate text-[11px] text-text-secondary">
                        {replyTarget.body_text || "[Tệp / Thẻ nghiệp vụ]"}
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setReplyTarget(null)}
                      aria-label="Hủy trả lời"
                      className="cursor-pointer text-text-muted hover:text-on-surface"
                    >
                      <X className="h-4 w-4" aria-hidden="true" />
                    </button>
                  </div>
                ) : null}

                {editingMsg ? (
                  <div className="mb-2 flex items-center justify-between gap-2 rounded-lg border-l-2 border-warning-text bg-warning-bg px-3 py-1.5 text-xs text-warning-text">
                    <span>Đang chỉnh sửa tin nhắn #{editingMsg.seq}</span>
                    <button
                      type="button"
                      onClick={() => {
                        setEditingMsg(null);
                        setComposerText(readDraft(user.id, activeConversation.conversation_id));
                      }}
                      className="cursor-pointer font-semibold hover:underline"
                    >
                      Hủy sửa
                    </button>
                  </div>
                ) : null}

                {/* Pending Business Card Preview */}
                {pendingCard ? (
                  <div className="mb-2 flex items-center justify-between gap-2 rounded-lg border border-teal-600/30 bg-teal-50/70 px-3 py-1.5 text-xs text-teal-900">
                    <span className="truncate font-medium">
                      Đính kèm thẻ nghiệp vụ: <strong>{pendingCard.label}</strong>
                    </span>
                    <button
                      type="button"
                      onClick={() => setPendingCard(null)}
                      aria-label="Gỡ thẻ đính kèm"
                      className="cursor-pointer"
                    >
                      <X className="h-3.5 w-3.5" aria-hidden="true" />
                    </button>
                  </div>
                ) : null}

                {/* Staged File Uploads Strip */}
                {stagedUploads.length > 0 ? (
                  <div className="mb-2 flex flex-wrap gap-2">
                    {stagedUploads.map((item) => (
                      <div
                        key={item.localId}
                        className="relative flex w-44 items-center gap-2 rounded-xl border border-border bg-neutral/60 p-2 text-[11px]"
                      >
                        {item.previewUrl ? (
                          // eslint-disable-next-line @next/next/no-img-element
                          <img
                            src={item.previewUrl}
                            alt={item.file.name}
                            className="h-10 w-10 shrink-0 rounded-lg object-cover"
                          />
                        ) : (
                          <div className="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg bg-primary-soft text-primary">
                            <FileText className="h-5 w-5" aria-hidden="true" />
                          </div>
                        )}
                        <div className="min-w-0 flex-1">
                          <p className="truncate font-semibold text-on-surface">
                            {item.file.name}
                          </p>
                          {item.status === "UPLOADING" ? (
                            <div className="mt-1 h-1.5 w-full overflow-hidden rounded-full bg-border">
                              <div
                                className="h-full bg-primary transition-all"
                                style={{ width: `${item.progress}%` }}
                              />
                            </div>
                          ) : item.status === "ERROR" ? (
                            <div className="mt-0.5 flex items-center gap-1 text-[10px] text-danger-text">
                              <span className="truncate">{item.errorMsg}</span>
                              <button
                                type="button"
                                onClick={() => retryUploadItem(item)}
                                className="shrink-0 cursor-pointer font-semibold underline"
                              >
                                Thử lại
                              </button>
                            </div>
                          ) : (
                            <p className="text-[10px] text-success-text">
                              Sẵn sàng · {formatSize(item.file.size)}
                            </p>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={() => removeStagedUpload(item)}
                          aria-label={`Gỡ tệp ${item.file.name}`}
                          className="absolute -top-1.5 -right-1.5 inline-flex h-5 w-5 cursor-pointer items-center justify-center rounded-full bg-navy-900 text-white"
                        >
                          <X className="h-3 w-3" aria-hidden="true" />
                        </button>
                      </div>
                    ))}
                  </div>
                ) : null}

                {/* @Mention Autocomplete */}
                {mentionCandidates.length > 0 ? (
                  <div className="mb-2 flex flex-wrap gap-1 rounded-xl border border-border bg-surface p-1.5 shadow-sm">
                    {mentionCandidates.slice(0, 6).map((p) => (
                      <button
                        key={p.user_id}
                        type="button"
                        onClick={() => insertMention(p.display_name, p.user_id)}
                        className="cursor-pointer rounded-lg bg-neutral px-2.5 py-1 text-xs font-medium text-on-surface hover:bg-primary-soft hover:text-primary"
                      >
                        @{p.display_name}
                      </button>
                    ))}
                  </div>
                ) : null}

                {/* Quick Emoji Bar */}
                {emojiPickerOpen ? (
                  <div className="mb-2 flex flex-wrap gap-1 rounded-xl border border-border bg-neutral/50 p-1.5">
                    {QUICK_EMOJIS.map((em) => (
                      <button
                        key={em}
                        type="button"
                        onClick={() => handleComposerChange(`${composerText}${em}`)}
                        className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-lg text-base hover:bg-surface"
                      >
                        {em}
                      </button>
                    ))}
                  </div>
                ) : null}

                {/* Action Toolbar + Textarea + Send */}
                <div className="flex items-end gap-2">
                  <div className="flex shrink-0 items-center gap-1">
                    <input
                      ref={fileInputRef}
                      type="file"
                      multiple
                      accept=".jpg,.jpeg,.png,.webp,.pdf,.xlsx,.csv,.docx"
                      className="hidden"
                      onChange={(e) => {
                        if (e.target.files) {
                          enqueueFiles(e.target.files);
                          e.target.value = "";
                        }
                      }}
                    />
                    <button
                      type="button"
                      onClick={() => fileInputRef.current?.click()}
                      title="Đính kèm ảnh hoặc tệp (tối đa 5 tệp, 10 MB/tệp: JPG, PNG, WebP, PDF, XLSX, CSV, DOCX)"
                      aria-label="Đính kèm ảnh hoặc tệp"
                      className="inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-lg border border-border text-text-secondary hover:bg-neutral hover:text-on-surface"
                    >
                      <Paperclip className="h-4 w-4" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      onClick={() => setShareCardModalOpen(true)}
                      title="Chia sẻ thẻ sản phẩm, đề xuất, chốt sổ hoặc báo cáo Excel"
                      aria-label="Chia sẻ thẻ nghiệp vụ hoặc báo cáo"
                      className="inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-lg border border-border text-text-secondary hover:bg-neutral hover:text-primary"
                    >
                      <Briefcase className="h-4 w-4" aria-hidden="true" />
                    </button>
                    <button
                      type="button"
                      onClick={() => setEmojiPickerOpen((v) => !v)}
                      title="Chèn biểu cảm"
                      aria-label="Chèn biểu cảm"
                      className={cn(
                        "inline-flex h-9 w-9 cursor-pointer items-center justify-center rounded-lg border",
                        emojiPickerOpen
                          ? "border-primary/40 bg-primary-soft text-primary"
                          : "border-border text-text-secondary hover:bg-neutral",
                      )}
                    >
                      <Smile className="h-4 w-4" aria-hidden="true" />
                    </button>
                  </div>

                  <textarea
                    ref={textareaRef}
                    rows={1}
                    data-testid="chat-composer-input"
                    value={composerText}
                    onChange={(e) => handleComposerChange(e.target.value)}
                    onKeyDown={handleComposerKeyDown}
                    onPaste={handlePaste}
                    placeholder="Nhập tin nhắn (Enter để gửi, Shift+Enter xuống dòng, dán hoặc kéo ảnh vào)..."
                    className="max-h-32 min-h-[38px] flex-1 resize-none rounded-xl border border-border-strong bg-neutral/30 px-3 py-2 text-xs leading-relaxed text-on-surface focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-primary"
                  />

                  <Button
                    type="button"
                    variant="primary"
                    size="sm"
                    data-testid="chat-send-btn"
                    disabled={
                      sending ||
                      stagedUploads.some((u) => u.status === "UPLOADING") ||
                      (!composerText.trim() &&
                        stagedUploads.filter((u) => u.status === "READY").length === 0 &&
                        !pendingCard)
                    }
                    onClick={() => void handleSubmitMessage()}
                    className="h-9 shrink-0 px-3.5"
                  >
                    {sending ? (
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    ) : (
                      <Send className="h-4 w-4" aria-hidden="true" />
                    )}
                    <span className="hidden sm:inline">
                      {editingMsg ? "Lưu" : "Gửi"}
                    </span>
                  </Button>
                </div>
                <p className="mt-1.5 text-[10.5px] text-text-muted">
                  Tệp hỗ trợ: JPG, PNG, WebP, PDF, XLSX, CSV, DOCX · Tối đa 5 tệp / lượt (10 MB/tệp, tổng 25 MB). Dùng @ để nhắc thành viên.
                </p>
              </footer>
            ) : (
              <div className="shrink-0 border-t border-border bg-neutral/60 px-4 py-3 text-center text-xs text-text-secondary">
                Kênh Thông báo chỉ cho phép ban điều hành đăng tin. Bạn có thể xem và bấm xác nhận đã đọc ở phía trên.
              </div>
            )}
          </>
        )}
      </section>

      {/* RIGHT PANE: Optional Info / Media / On-demand AI Panel */}
      {infoOpen && activeConversation ? (
        <div className="fixed inset-0 z-40 flex justify-end bg-navy-900/40 lg:static lg:z-auto lg:bg-transparent">
          <MessagingInfoPanel
            conversation={activeConversation}
            user={user}
            directory={directory}
            policy={policy}
            onClose={() => setInfoOpen(false)}
            onConversationUpdated={(updated) => {
              setActiveConvDetail(updated);
              setConversations((prev) =>
                prev.map((c) =>
                  c.conversation_id === updated.conversation_id ? updated : c,
                ),
              );
            }}
            onOpenLightbox={(imgs, idx) => setLightbox({ images: imgs, index: idx })}
            onInsertDraft={(draft) => {
              handleComposerChange(draft);
              textareaRef.current?.focus();
            }}
          />
        </div>
      ) : null}

      {/* MODALS */}
      {newModalOpen ? (
        <NewConversationModal
          user={user}
          directory={directory}
          canManageGroups={canManageGroups}
          canBroadcast={canBroadcast}
          onClose={() => setNewModalOpen(false)}
          onCreated={(conv) => {
            setNewModalOpen(false);
            setConversations((prev) => [
              conv,
              ...prev.filter((c) => c.conversation_id !== conv.conversation_id),
            ]);
            setActiveConvId(conv.conversation_id);
          }}
        />
      ) : null}

      {shareCardModalOpen && activeConversation ? (
        <ShareBusinessCardModal
          conversationId={activeConversation.conversation_id}
          user={user}
          onClose={() => setShareCardModalOpen(false)}
          onSelectCard={(ref) => {
            setPendingCard(ref);
            setShareCardModalOpen(false);
            textareaRef.current?.focus();
          }}
          onSharedMessage={(msg) => {
            setShareCardModalOpen(false);
            setMessages((prev) => [...prev, msg]);
            window.requestAnimationFrame(() => scrollToBottom(true));
            void loadConversations({ silent: true });
          }}
        />
      ) : null}

      {forwardMsg ? (
        <ForwardMessageModal
          message={forwardMsg}
          conversations={conversations}
          onClose={() => setForwardMsg(null)}
          onForwarded={() => {
            setForwardMsg(null);
            void loadConversations({ silent: true });
          }}
        />
      ) : null}

      {createWorkMsg && activeConversation ? (
        <CreateWorkFromMessageModal
          message={createWorkMsg}
          conversation={activeConversation}
          user={user}
          onClose={() => setCreateWorkMsg(null)}
          onCreated={(sysMsg) => {
            setCreateWorkMsg(null);
            setMessages((prev) => [...prev, sysMsg]);
            window.requestAnimationFrame(() => scrollToBottom(true));
          }}
        />
      ) : null}

      {lightbox ? (
        <ImageLightboxModal
          images={lightbox.images}
          initialIndex={lightbox.index}
          onClose={() => setLightbox(null)}
        />
      ) : null}
    </div>
  );
}
