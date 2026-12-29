"use client";

import {
  Suspense,
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ClipboardEvent,
  type DragEvent,
  type FormEvent,
  type KeyboardEvent,
} from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ArrowLeft,
  Camera,
  Check,
  CheckCircle2,
  Clock,
  CreditCard,
  Headphones,
  ImagePlus,
  Leaf,
  Loader2,
  MessageCircle,
  MessageSquarePlus,
  Package,
  Paperclip,
  Phone,
  Plus,
  RotateCcw,
  Send,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Store,
  UploadCloud,
  X,
  Zap,
} from "lucide-react";
import { Breadcrumbs } from "@/components/breadcrumbs";
import { CountBadge } from "@/components/count-badge";
import {
  CskhAttachmentGallery,
  CskhMediaLightbox,
  CskhStagedAttachmentStrip,
  type CskhAttachmentItem,
  type StagedAttachmentEntry,
} from "@/components/cskh-media-lightbox";
import { useStorefront } from "@/components/storefront-provider";
import {
  ORDER_STATUS_VI,
  formatDateTimeVi,
  formatVnd,
  sfFetch,
} from "@/lib/api";

type TopicCategory =
  | "ORDER_DELIVERY"
  | "PRODUCT_QUALITY"
  | "RETURN_REFUND"
  | "PAYMENT_VOUCHER"
  | "GENERAL";

type PreferredContactMethod = "WEB_AND_PHONE" | "PHONE_CALL" | "ZALO_MESSAGE";

interface PrefillOrder {
  order_id: string;
  order_code: string;
  location_id: string | null;
  location_name: string;
  order_status: string;
  fulfillment_status: string;
  total_payable_vnd: number;
  created_at: string;
}

interface SupportPrefillResponse {
  full_name: string;
  email: string;
  suggested_phone: string | null;
  recent_orders: PrefillOrder[];
}

interface TicketSummary {
  conversation_id: string;
  subject: string;
  topic_category: TopicCategory;
  contact_phone: string | null;
  preferred_contact_method: PreferredContactMethod;
  has_attachments: boolean;
  ticket_status: "OPEN" | "IN_PROGRESS" | "WAITING_CUSTOMER" | "RESOLVED";
  priority: string;
  location_id: string | null;
  location_name: string | null;
  order_id: string | null;
  order_code: string | null;
  unread_count: number;
  last_message_preview: string | null;
  last_message_at: string;
  created_at: string;
}

interface TicketMessage {
  message_id: string;
  seq: number;
  sender_type: string;
  sender_display_name: string;
  body_text: string;
  order_card: {
    order_id: string;
    order_code: string;
    location_name: string;
    order_status: string;
    total_payable_vnd: number;
  } | null;
  attachments: {
    attachment_id: string;
    original_filename: string;
    detected_mime: string;
    size_bytes: number;
    has_thumbnail: boolean;
  }[];
  created_at: string;
}

interface TicketDetail extends TicketSummary {
  messages: TicketMessage[];
}

const MAX_FILES_PER_MESSAGE = 5;
const MAX_FILE_BYTES = 5 * 1024 * 1024;
const ALLOWED_MIME_TYPES = new Set([
  "image/jpeg",
  "image/png",
  "image/webp",
  "application/pdf",
]);

const TOPIC_OPTIONS: {
  key: TopicCategory;
  label: string;
  shortLabel: string;
  placeholder: string;
  icon: typeof Package;
  badgeClass: string;
}[] = [
  {
    key: "ORDER_DELIVERY",
    label: "Đơn hàng & Giao nhận",
    shortLabel: "Đơn hàng",
    placeholder: "Ví dụ: Kiểm tra tiến độ giao đơn hoặc thay đổi giờ nhận hàng",
    icon: Package,
    badgeClass: "border-emerald-200 bg-emerald-50 text-emerald-800",
  },
  {
    key: "PRODUCT_QUALITY",
    label: "Chất lượng & Đổi trả sản phẩm",
    shortLabel: "Chất lượng & Đổi trả",
    placeholder: "Ví dụ: Sản phẩm bị móp vỏ hoặc cần hỗ trợ đổi trả",
    icon: Leaf,
    badgeClass: "border-teal-200 bg-teal-50 text-teal-800",
  },
  {
    key: "PAYMENT_VOUCHER",
    label: "Thanh toán & Mã giảm giá",
    shortLabel: "Thanh toán & Ưu đãi",
    placeholder: "Ví dụ: Xác minh chuyển khoản hoặc áp dụng mã ưu đãi",
    icon: CreditCard,
    badgeClass: "border-amber-200 bg-amber-50 text-amber-900",
  },
  {
    key: "RETURN_REFUND",
    label: "Hoàn tiền & Đối soát",
    shortLabel: "Hoàn tiền",
    placeholder: "Ví dụ: Kiểm tra tiến độ hoàn tiền sau khi hủy hoặc trả hàng",
    icon: RotateCcw,
    badgeClass: "border-sky-200 bg-sky-50 text-sky-800",
  },
  {
    key: "GENERAL",
    label: "Tư vấn & Góp ý chung",
    shortLabel: "Tư vấn chung",
    placeholder: "Ví dụ: Tư vấn chọn sản phẩm hoặc góp ý dịch vụ cửa hàng",
    icon: MessageCircle,
    badgeClass: "border-stone-200 bg-stone-50 text-stone-700",
  },
];

const CONTACT_METHOD_OPTIONS: {
  key: PreferredContactMethod;
  label: string;
  hint: string;
}[] = [
  {
    key: "WEB_AND_PHONE",
    label: "Nhắn tại đây & Gọi điện",
    hint: "Phản hồi ngay trên trang và gọi khi cần xác nhận gấp",
  },
  {
    key: "PHONE_CALL",
    label: "Gọi điện trực tiếp",
    hint: "Ưu tiên nhân viên gọi điện trao đổi nhanh",
  },
  {
    key: "ZALO_MESSAGE",
    label: "Liên hệ Zalo",
    hint: "Ưu tiên nhắn Zalo theo số điện thoại của bạn",
  },
];

const TICKET_STATUS_META: Record<
  TicketSummary["ticket_status"],
  { label: string; dotClass: string; badgeClass: string; stepIndex: number }
> = {
  OPEN: {
    label: "Đã tiếp nhận",
    dotClass: "bg-emerald-500",
    badgeClass: "border-emerald-200 bg-emerald-50 text-emerald-800",
    stepIndex: 0,
  },
  IN_PROGRESS: {
    label: "Đang xử lý",
    dotClass: "bg-sky-500",
    badgeClass: "border-sky-200 bg-sky-50 text-sky-800",
    stepIndex: 1,
  },
  WAITING_CUSTOMER: {
    label: "Chờ bạn phản hồi",
    dotClass: "bg-amber-500",
    badgeClass: "border-amber-200 bg-amber-50 text-amber-900",
    stepIndex: 2,
  },
  RESOLVED: {
    label: "Đã giải quyết",
    dotClass: "bg-[#15803D]",
    badgeClass: "border-[#B7E4C7] bg-[#E9F7EE] text-[#0B5329]",
    stepIndex: 3,
  },
};

const PROGRESS_STEPS = [
  "Đã tiếp nhận",
  "Đang kiểm tra & xử lý",
  "Phản hồi phương án",
  "Đã giải quyết",
];

function getTopicMeta(key?: string) {
  return TOPIC_OPTIONS.find((t) => t.key === key) ?? TOPIC_OPTIONS[4];
}

function getContactMethodLabel(method?: string): string {
  return (
    CONTACT_METHOD_OPTIONS.find((m) => m.key === method)?.label ??
    "Nhắn tại đây & Gọi điện"
  );
}

function formatPhonePretty(raw?: string | null): string {
  if (!raw) return "";
  const digits = raw.replace(/\D/g, "");
  if (digits.length === 10) {
    return `${digits.slice(0, 4)} ${digits.slice(4, 7)} ${digits.slice(7)}`;
  }
  return raw;
}

function SupportCenterInner() {
  const searchParams = useSearchParams();
  const initialOrderIdParam = searchParams.get("order_id")?.trim() ?? "";

  const { customer, authReady, stores, cskhStreamTick, refreshNotifications, showToast } =
    useStorefront();

  const [tickets, setTickets] = useState<TicketSummary[]>([]);
  const [ticketsLoaded, setTicketsLoaded] = useState(false);
  const [prefill, setPrefill] = useState<SupportPrefillResponse | null>(null);
  const [selected, setSelected] = useState<TicketDetail | null>(null);
  const [mobileThreadOpen, setMobileThreadOpen] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [listFilter, setListFilter] = useState<"ALL" | "ACTIVE" | "RESOLVED">("ALL");

  // Create ticket state
  const [showCreate, setShowCreate] = useState(Boolean(initialOrderIdParam));
  const [newTopic, setNewTopic] = useState<TopicCategory>(
    initialOrderIdParam ? "ORDER_DELIVERY" : "ORDER_DELIVERY",
  );
  const [newSubject, setNewSubject] = useState("");
  const [newBody, setNewBody] = useState("");
  const [newLocId, setNewLocId] = useState("");
  const [newOrderId, setNewOrderId] = useState(initialOrderIdParam);
  const [newPhone, setNewPhone] = useState("");
  const [newContactMethod, setNewContactMethod] =
    useState<PreferredContactMethod>("WEB_AND_PHONE");
  const [createAttachments, setCreateAttachments] = useState<StagedAttachmentEntry[]>([]);
  const [createDragOver, setCreateDragOver] = useState(false);
  const [creating, setCreating] = useState(false);

  // Reply state
  const [replyText, setReplyText] = useState("");
  const [replyAttachments, setReplyAttachments] = useState<StagedAttachmentEntry[]>([]);
  const [replyOrderId, setReplyOrderId] = useState("");
  const [replyDragOver, setReplyDragOver] = useState(false);
  const [sendingReply, setSendingReply] = useState(false);

  // Lightbox state
  const [lightbox, setLightbox] = useState<{
    images: CskhAttachmentItem[];
    index: number;
  } | null>(null);

  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const autoOpenedCreateRef = useRef(false);
  const phonePrefilledRef = useRef(false);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);
  const selectedIdRef = useRef<string | null>(null);

  useEffect(() => {
    selectedIdRef.current = selected?.conversation_id ?? null;
  }, [selected?.conversation_id]);

  const openTicket = useCallback(
    async (id: string, options?: { silent?: boolean }) => {
      if (!options?.silent) {
        setError(null);
        setLoadingDetail(true);
      }
      try {
        const detail = await sfFetch<TicketDetail>(`cskh/tickets/${encodeURIComponent(id)}`);
        setSelected(detail);
        setTickets((prev) =>
          prev.map((row) =>
            row.conversation_id === id
              ? {
                  ...row,
                  unread_count: 0,
                  ticket_status: detail.ticket_status,
                  last_message_at: detail.last_message_at,
                  last_message_preview: detail.last_message_preview,
                  has_attachments: detail.has_attachments,
                }
              : row,
          ),
        );
        void refreshNotifications({ broadcast: true });
      } catch (e) {
        if (!options?.silent) {
          setError(e instanceof Error ? e.message : "Không thể mở hội thoại hỗ trợ.");
        }
      } finally {
        if (!options?.silent) {
          setLoadingDetail(false);
        }
      }
    },
    [refreshNotifications],
  );

  // Load prefill info once logged in
  useEffect(() => {
    if (!customer) return;
    let active = true;
    sfFetch<SupportPrefillResponse>("cskh/prefill")
      .then((data) => {
        if (!active) return;
        setPrefill(data);
        if (!phonePrefilledRef.current && data.suggested_phone) {
          phonePrefilledRef.current = true;
          setNewPhone(data.suggested_phone);
        }
        if (initialOrderIdParam) {
          const matched = data.recent_orders.find((o) => o.order_id === initialOrderIdParam);
          if (matched) {
            setNewOrderId(matched.order_id);
            if (matched.location_id) setNewLocId(matched.location_id);
            setNewTopic("ORDER_DELIVERY");
            setNewSubject((prev) => prev || `Hỗ trợ đơn hàng ${matched.order_code}`);
            setShowCreate(true);
          }
        }
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [customer, initialOrderIdParam]);

  // Load ticket list & keep active conversation updated in real time via SSE stream tick
  useEffect(() => {
    if (!customer) return;
    let active = true;
    sfFetch<TicketSummary[]>("cskh/tickets")
      .then((rows) => {
        if (!active) return;
        setTickets(rows);
        setTicketsLoaded(true);
        if (!autoOpenedCreateRef.current) {
          autoOpenedCreateRef.current = true;
          if (rows.length === 0 || initialOrderIdParam) {
            setShowCreate(true);
          } else if (!selectedIdRef.current && rows[0]) {
            void openTicket(rows[0].conversation_id);
          }
        }
      })
      .catch(() => {
        if (active) setTicketsLoaded(true);
      });

    if (cskhStreamTick > 0 && selectedIdRef.current) {
      void openTicket(selectedIdRef.current, { silent: true });
    }
    return () => {
      active = false;
    };
  }, [customer, cskhStreamTick, initialOrderIdParam, openTicket]);

  // Smooth scroll to latest message whenever thread message count grows
  const selectedMsgCount = selected?.messages.length ?? 0;
  useEffect(() => {
    if (selectedMsgCount > 0) {
      messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [selected?.conversation_id, selectedMsgCount]);

  const uploadFiles = useCallback(
    async (files: FileList | File[], target: "create" | "reply") => {
      const fileArray = Array.from(files);
      if (fileArray.length === 0) return;

      const currentList = target === "create" ? createAttachments : replyAttachments;
      const setList = target === "create" ? setCreateAttachments : setReplyAttachments;
      const remaining = MAX_FILES_PER_MESSAGE - currentList.length;

      if (remaining <= 0) {
        setError(`Mỗi tin nhắn chỉ đính kèm tối đa ${MAX_FILES_PER_MESSAGE} tệp.`);
        return;
      }

      const batch = fileArray.slice(0, remaining);
      if (fileArray.length > remaining) {
        setError(
          `Chỉ tải thêm ${remaining} tệp để không vượt quá giới hạn ${MAX_FILES_PER_MESSAGE} tệp/tin nhắn.`,
        );
      } else {
        setError(null);
      }

      for (const file of batch) {
        const mime = (file.type || "").toLowerCase();
        const extOk = /\.(?:jpe?g|png|webp|pdf)$/i.test(file.name);
        if (mime && !ALLOWED_MIME_TYPES.has(mime) && !extOk) {
          setError(`Tệp "${file.name}" không được hỗ trợ. Vui lòng chọn ảnh JPG, PNG, WebP hoặc PDF.`);
          continue;
        }
        if (file.size > MAX_FILE_BYTES) {
          setError(`Tệp "${file.name}" vượt quá dung lượng tối đa 5 MB.`);
          continue;
        }

        const localKey = `up_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
        setList((prev) => [
          ...prev,
          {
            localKey,
            original_filename: file.name || "anh-dinh-kem.png",
            size_bytes: file.size,
            uploading: true,
          },
        ]);

        const fd = new FormData();
        if (target === "reply" && selectedIdRef.current) {
          fd.append("conversation_id", selectedIdRef.current);
        }
        fd.append("file", file, file.name || "anh-chup-man-hinh.png");

        try {
          const res = await fetch("/api/storefront/cskh/attachments", {
            method: "POST",
            credentials: "same-origin",
            body: fd,
          });
          const data = (await res.json().catch(() => null)) as
            | {
                attachment_id?: string;
                original_filename?: string;
                detected_mime?: string;
                size_bytes?: number;
                has_thumbnail?: boolean;
                message?: string;
              }
            | null;
          if (!res.ok || !data?.attachment_id) {
            throw new Error(data?.message ?? `Không thể tải lên tệp "${file.name}".`);
          }
          setList((prev) =>
            prev.map((entry) =>
              entry.localKey === localKey
                ? {
                    localKey,
                    attachment_id: data.attachment_id,
                    original_filename: data.original_filename ?? file.name,
                    detected_mime: data.detected_mime,
                    size_bytes: data.size_bytes ?? file.size,
                    has_thumbnail: Boolean(data.has_thumbnail),
                    uploading: false,
                  }
                : entry,
            ),
          );
        } catch (err) {
          setList((prev) => prev.filter((entry) => entry.localKey !== localKey));
          setError(err instanceof Error ? err.message : "Tải tệp đính kèm thất bại.");
        }
      }
    },
    [createAttachments, replyAttachments],
  );

  const removeStagedAttachment = useCallback(
    async (entry: StagedAttachmentEntry, target: "create" | "reply") => {
      const setList = target === "create" ? setCreateAttachments : setReplyAttachments;
      setList((prev) => prev.filter((item) => item.localKey !== entry.localKey));
      if (!entry.attachment_id) return;
      try {
        await fetch(
          `/api/storefront/cskh/attachments/${encodeURIComponent(entry.attachment_id)}`,
          {
            method: "DELETE",
            credentials: "same-origin",
          },
        );
      } catch {
        // Ignore network errors while discarding draft file
      }
    },
    [],
  );

  const handlePasteImages = useCallback(
    (e: ClipboardEvent<HTMLTextAreaElement>, target: "create" | "reply") => {
      const items = e.clipboardData?.items;
      if (!items) return;
      const pastedFiles: File[] = [];
      for (const item of Array.from(items)) {
        if (item.kind === "file" && item.type.startsWith("image/")) {
          const f = item.getAsFile();
          if (f) {
            const ext = f.type === "image/png" ? "png" : f.type === "image/webp" ? "webp" : "jpg";
            const named = new File([f], `anh-dan-${Date.now()}.${ext}`, { type: f.type });
            pastedFiles.push(named);
          }
        }
      }
      if (pastedFiles.length > 0) {
        e.preventDefault();
        void uploadFiles(pastedFiles, target);
      }
    },
    [uploadFiles],
  );

  const handleDropFiles = useCallback(
    (e: DragEvent<HTMLElement>, target: "create" | "reply") => {
      e.preventDefault();
      if (target === "create") setCreateDragOver(false);
      else setReplyDragOver(false);
      if (e.dataTransfer?.files && e.dataTransfer.files.length > 0) {
        void uploadFiles(e.dataTransfer.files, target);
      }
    },
    [uploadFiles],
  );

  const handleSelectPrefillOrder = (orderId: string) => {
    setNewOrderId(orderId);
    if (!orderId) return;
    const found = prefill?.recent_orders.find((o) => o.order_id === orderId);
    if (found) {
      if (found.location_id) {
        setNewLocId(found.location_id);
      }
      if (!newSubject.trim()) {
        setNewSubject(`Hỗ trợ đơn hàng ${found.order_code}`);
      }
    }
  };

  async function createTicket(e: FormEvent) {
    e.preventDefault();
    if (creating) return;
    const uploadingAny = createAttachments.some((a) => a.uploading);
    if (uploadingAny) {
      setError("Vui lòng đợi tệp đính kèm tải xong trước khi gửi yêu cầu.");
      return;
    }
    const readyIds = createAttachments
      .map((a) => a.attachment_id)
      .filter((id): id is string => Boolean(id));
    if (!newBody.trim() && readyIds.length === 0) {
      setError("Vui lòng mô tả vấn đề cần hỗ trợ hoặc đính kèm hình ảnh minh chứng.");
      return;
    }

    setCreating(true);
    setError(null);
    setNotice(null);
    try {
      const created = await sfFetch<TicketDetail>("cskh/tickets", {
        method: "POST",
        body: JSON.stringify({
          subject: newSubject.trim(),
          message_text: newBody.trim(),
          topic_category: newTopic,
          contact_phone: newPhone.trim() || null,
          preferred_contact_method: newContactMethod,
          location_id: newLocId || null,
          order_id: newOrderId || null,
          attachment_ids: readyIds,
        }),
      });
      setTickets((prev) => [created, ...prev]);
      setSelected(created);
      setMobileThreadOpen(true);
      setNewSubject("");
      setNewBody("");
      setNewOrderId("");
      setCreateAttachments([]);
      setShowCreate(false);
      setNotice("Đã gửi yêu cầu hỗ trợ thành công. Đội ngũ cửa hàng đã nhận được thông báo ngay lập tức.");
      showToast("Đã gửi yêu cầu hỗ trợ thành công!", "success");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể tạo yêu cầu hỗ trợ.");
    } finally {
      setCreating(false);
    }
  }

  async function sendReply() {
    if (!selected || sendingReply) return;
    if (replyAttachments.some((a) => a.uploading)) {
      setError("Vui lòng đợi tệp đính kèm tải lên hoàn tất.");
      return;
    }
    const readyIds = replyAttachments
      .map((a) => a.attachment_id)
      .filter((id): id is string => Boolean(id));
    if (!replyText.trim() && readyIds.length === 0) return;

    setSendingReply(true);
    setError(null);
    try {
      await sfFetch(`cskh/tickets/${encodeURIComponent(selected.conversation_id)}/messages`, {
        method: "POST",
        body: JSON.stringify({
          body_text: replyText.trim(),
          attachment_ids: readyIds,
          attach_order_id: replyOrderId || null,
        }),
      });
      setReplyText("");
      setReplyAttachments([]);
      setReplyOrderId("");
      await openTicket(selected.conversation_id, { silent: true });
    } catch (err) {
      setError(err instanceof Error ? err.message : "Không thể gửi tin nhắn.");
    } finally {
      setSendingReply(false);
    }
  }

  const handleReplyKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void sendReply();
    }
  };

  const filteredTickets = useMemo(() => {
    if (listFilter === "ACTIVE") return tickets.filter((t) => t.ticket_status !== "RESOLVED");
    if (listFilter === "RESOLVED") return tickets.filter((t) => t.ticket_status === "RESOLVED");
    return tickets;
  }, [tickets, listFilter]);

  const activeCount = useMemo(
    () => tickets.filter((t) => t.ticket_status !== "RESOLVED").length,
    [tickets],
  );
  const resolvedCount = tickets.length - activeCount;

  const selectedTopicMeta = getTopicMeta(newTopic);

  if (!authReady) {
    return (
      <div className="space-y-4 py-8">
        <div className="h-40 animate-pulse rounded-3xl bg-[#E9F7EE]" />
        <div className="grid gap-5 lg:grid-cols-12">
          <div className="h-80 animate-pulse rounded-2xl border border-[#E3EDE7] bg-white lg:col-span-4" />
          <div className="h-80 animate-pulse rounded-2xl border border-[#E3EDE7] bg-white lg:col-span-8" />
        </div>
      </div>
    );
  }

  if (!customer) {
    return (
      <div className="space-y-5">
        <Breadcrumbs items={[{ label: "Hỗ trợ khách hàng" }]} />
        <div className="mx-auto max-w-xl overflow-hidden rounded-3xl border border-[#DCECE2] bg-white shadow-sm">
          <div className="bg-gradient-to-br from-[#0B5329] via-[#116937] to-[#15803D] px-7 py-8 text-center text-white">
            <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-white/15 ring-1 ring-white/25">
              <Headphones className="h-7 w-7 text-white" aria-hidden="true" />
            </div>
            <h1 className="mt-4 text-2xl font-extrabold tracking-tight">
              Trung tâm Hỗ trợ &amp; Chăm sóc khách hàng
            </h1>
            <p className="mt-2 text-sm text-emerald-50/90">
              Đăng nhập tài khoản mua hàng để gửi yêu cầu kèm hình ảnh, theo dõi xử lý đơn hàng và trao đổi trực tiếp theo thời gian thực.
            </p>
          </div>
          <div className="p-7 text-center">
            <div className="flex flex-wrap items-center justify-center gap-2 text-xs text-[#3E5649]">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[#DCECE2] bg-[#F7FAF8] px-3 py-1.5 font-medium">
                <Clock className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                Trực hỗ trợ 07:30 – 21:30
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-[#DCECE2] bg-[#F7FAF8] px-3 py-1.5 font-medium">
                <Camera className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                Gửi ảnh &amp; chứng từ đổi trả
              </span>
            </div>
            <Link
              href={`/login?next=${encodeURIComponent(
                initialOrderIdParam
                  ? `/support?order_id=${initialOrderIdParam}`
                  : "/support",
              )}`}
              className="mt-6 inline-flex min-h-[44px] items-center justify-center rounded-full bg-[#15803D] px-8 py-2.5 text-sm font-bold text-white shadow-sm transition hover:bg-[#126B32]"
            >
              Đăng nhập để nhận hỗ trợ
            </Link>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6 pb-8">
      <Breadcrumbs items={[{ label: "Hỗ trợ khách hàng" }]} />

      {/* Luxury Emerald Storefront Support Hero */}
      <section
        className={`relative overflow-hidden rounded-3xl bg-gradient-to-br from-[#0B5329] via-[#106635] to-[#15803D] p-4 text-white shadow-sm sm:p-8 ${
          mobileThreadOpen && !showCreate ? "hidden lg:block" : ""
        }`}
        data-testid="sf-support-hero"
      >
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -top-24 -right-24 h-72 w-72 rounded-full bg-white/10 blur-3xl"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute -bottom-24 left-1/3 h-56 w-56 rounded-full bg-emerald-300/15 blur-3xl"
        />
        <div className="relative flex flex-col gap-4 sm:gap-5 lg:flex-row lg:items-center lg:justify-between">
          <div className="min-w-0 max-w-2xl space-y-2 sm:space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-white/20 bg-white/10 px-3 py-1 text-xs font-semibold text-emerald-50">
              <Headphones className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Chăm sóc khách hàng chính thức</span>
            </div>
            <h1 className="text-xl font-extrabold tracking-tight text-white sm:text-3xl">
              Trung tâm Hỗ trợ &amp; Chăm sóc khách hàng
            </h1>
            <p className="text-xs leading-relaxed text-emerald-50/90 sm:text-sm">
              Xin chào <strong className="font-semibold text-white">{customer.full_name}</strong> — gửi yêu cầu hỗ trợ kèm hình ảnh sản phẩm, hóa đơn hoặc mã đơn hàng để đội ngũ cửa hàng phản hồi trực tiếp nhanh nhất.
            </p>
            <div className="flex flex-wrap gap-1.5 pt-1 text-[11px] sm:gap-2 sm:text-xs">
              <span className="inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-white/12 px-2.5 py-1 font-medium text-white sm:px-3 sm:py-1.5">
                <Clock className="h-3.5 w-3.5 shrink-0 text-emerald-200" aria-hidden="true" />
                Trực hỗ trợ 07:30 – 21:30
              </span>
              <span className="inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-white/12 px-2.5 py-1 font-medium text-white sm:px-3 sm:py-1.5">
                <Zap className="h-3.5 w-3.5 shrink-0 text-amber-200" aria-hidden="true" />
                <span className="sm:hidden">Phản hồi trực tiếp</span>
                <span className="hidden sm:inline">Phản hồi trực tiếp theo thời gian thực</span>
              </span>
              <span className="hidden items-center gap-1.5 rounded-full border border-white/20 bg-white/12 px-3 py-1.5 font-medium text-white sm:inline-flex">
                <Camera className="h-3.5 w-3.5 shrink-0 text-emerald-200" aria-hidden="true" />
                Hỗ trợ đính kèm ảnh &amp; chứng từ đổi trả
              </span>
            </div>
          </div>

          <div className="flex shrink-0 flex-wrap items-center gap-2.5">
            <button
              type="button"
              data-testid="sf-support-new-ticket-btn"
              onClick={() => setShowCreate((v) => !v)}
              className="inline-flex min-h-[46px] cursor-pointer items-center gap-2 rounded-full bg-white px-6 py-2.5 text-sm font-extrabold text-[#0B5329] shadow-md transition hover:bg-[#EFF8F2] active:scale-[0.98]"
            >
              {showCreate ? (
                <>
                  <X className="h-4 w-4" aria-hidden="true" />
                  Đóng biểu mẫu
                </>
              ) : (
                <>
                  <Plus className="h-4 w-4" aria-hidden="true" />
                  Tạo yêu cầu hỗ trợ mới
                </>
              )}
            </button>
          </div>
        </div>
      </section>

      {error ? (
        <div
          role="alert"
          className="flex items-start justify-between gap-3 rounded-2xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={() => setError(null)}
            aria-label="Đóng thông báo lỗi"
            className="shrink-0 cursor-pointer rounded-lg p-1 text-red-700 hover:bg-red-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ) : null}

      {notice ? (
        <div
          role="status"
          className="flex items-start justify-between gap-3 rounded-2xl border border-[#B7E4C7] bg-[#E9F7EE] px-4 py-3 text-sm font-medium text-[#0B5329]"
        >
          <span className="flex items-center gap-2">
            <CheckCircle2 className="h-4 w-4 shrink-0 text-[#15803D]" aria-hidden="true" />
            {notice}
          </span>
          <button
            type="button"
            onClick={() => setNotice(null)}
            aria-label="Đóng thông báo"
            className="shrink-0 cursor-pointer rounded-lg p-1 text-[#0B5329] hover:bg-emerald-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ) : null}

      {/* Multimedia Create Ticket Form */}
      {showCreate ? (
        <form
          onSubmit={(e) => void createTicket(e)}
          data-testid="sf-support-create-form"
          className="overflow-hidden rounded-3xl border border-[#D4E6DB] bg-white shadow-sm"
        >
          <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#E3EDE7] bg-[#F7FAF8] px-6 py-4">
            <div className="flex items-center gap-2.5">
              <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-[#E9F7EE] text-[#15803D]">
                <MessageSquarePlus className="h-4 w-4" aria-hidden="true" />
              </span>
              <div>
                <h2 className="text-base font-extrabold text-[#0E2419]">
                  Gửi yêu cầu hỗ trợ mới
                </h2>
                <p className="text-xs text-[#5D7367]">
                  Đính kèm ngay ảnh chụp sản phẩm, hóa đơn hoặc đơn hàng để được xử lý nhanh hơn.
                </p>
              </div>
            </div>
            <button
              type="button"
              onClick={() => setShowCreate(false)}
              className="inline-flex h-8 w-8 cursor-pointer items-center justify-center rounded-full text-[#5D7367] hover:bg-[#E3EDE7] hover:text-[#0E2419]"
              aria-label="Thu gọn biểu mẫu"
            >
              <X className="h-4 w-4" />
            </button>
          </div>

          <div className="space-y-6 p-6">
            {/* Step 1: Topic Chips */}
            <div className="space-y-2.5">
              <p className="text-xs font-bold tracking-wide text-[#0E2419] uppercase">
                1. Chọn chủ đề cần hỗ trợ
              </p>
              <div className="flex flex-wrap gap-2">
                {TOPIC_OPTIONS.map((topic) => {
                  const Icon = topic.icon;
                  const active = newTopic === topic.key;
                  return (
                    <button
                      key={topic.key}
                      type="button"
                      data-testid={`sf-topic-${topic.key}`}
                      onClick={() => setNewTopic(topic.key)}
                      className={`inline-flex min-h-[40px] cursor-pointer items-center gap-2 rounded-2xl border px-3.5 py-2 text-xs font-semibold transition ${
                        active
                          ? "border-[#15803D] bg-[#15803D] text-white shadow-xs"
                          : "border-[#DCECE2] bg-[#FBFDFC] text-[#284235] hover:border-[#15803D]/50 hover:bg-[#EFF8F2]"
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span>{topic.label}</span>
                    </button>
                  );
                })}
              </div>
            </div>

            {/* Step 2: Order & Receiving Branch */}
            <div className="grid gap-4 lg:grid-cols-2">
              <div className="space-y-2">
                <label
                  htmlFor="sf-support-order"
                  className="block text-xs font-bold tracking-wide text-[#0E2419] uppercase"
                >
                  2. Đơn hàng liên quan (nếu có)
                </label>
                <select
                  id="sf-support-order"
                  value={newOrderId}
                  onChange={(e) => handleSelectPrefillOrder(e.target.value)}
                  className="h-11 w-full rounded-xl border border-[#C7DDD0] bg-white px-3.5 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none focus:ring-2 focus:ring-[#15803D]/15 sm:text-sm"
                >
                  <option value="">Không gắn đơn hàng cụ thể</option>
                  {(prefill?.recent_orders ?? []).map((ord) => (
                    <option key={ord.order_id} value={ord.order_id}>
                      Đơn #{ord.order_code} · {ord.location_name} · {formatVnd(ord.total_payable_vnd)}
                    </option>
                  ))}
                </select>
                {prefill && prefill.recent_orders.length > 0 ? (
                  <div className="flex flex-wrap gap-1.5 pt-0.5">
                    {prefill.recent_orders.slice(0, 3).map((ord) => {
                      const picked = newOrderId === ord.order_id;
                      return (
                        <button
                          key={ord.order_id}
                          type="button"
                          onClick={() => handleSelectPrefillOrder(picked ? "" : ord.order_id)}
                          className={`inline-flex cursor-pointer items-center gap-1.5 rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                            picked
                              ? "border-[#15803D] bg-[#E9F7EE] font-semibold text-[#0B5329]"
                              : "border-[#DCECE2] bg-[#F7FAF8] text-[#3E5649] hover:border-[#15803D]/50"
                          }`}
                        >
                          <ShoppingBag className="h-3 w-3 text-[#15803D]" aria-hidden="true" />
                          <span>#{ord.order_code}</span>
                          <span className="tabular-nums text-[#5D7367]">
                            {formatVnd(ord.total_payable_vnd)}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                ) : null}
              </div>

              <div className="space-y-2">
                <label
                  htmlFor="sf-support-branch"
                  className="block text-xs font-bold tracking-wide text-[#0E2419] uppercase"
                >
                  Cơ sở tiếp nhận hỗ trợ
                </label>
                <select
                  id="sf-support-branch"
                  value={newLocId}
                  onChange={(e) => setNewLocId(e.target.value)}
                  className="h-11 w-full rounded-xl border border-[#C7DDD0] bg-white px-3.5 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none focus:ring-2 focus:ring-[#15803D]/15 sm:text-sm"
                >
                  <option value="">Bộ phận Chăm sóc khách hàng toàn hệ thống</option>
                  {stores.map((s) => (
                    <option key={s.location_id} value={s.location_id}>
                      {s.location_name}
                    </option>
                  ))}
                </select>
                <p className="text-[11px] text-[#5D7367]">
                  Khi bạn chọn đơn hàng, hệ thống tự động định tuyến về đúng cơ sở đang xử lý đơn.
                </p>
              </div>
            </div>

            {/* Step 3: Contact Info */}
            <div className="rounded-2xl border border-[#DCECE2] bg-[#F7FAF8] p-4">
              <p className="flex items-center gap-1.5 text-xs font-bold tracking-wide text-[#0E2419] uppercase">
                <Phone className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                3. Thông tin liên hệ của bạn
              </p>
              <p className="mt-0.5 text-xs text-[#5D7367]">
                Giúp nhân viên cửa hàng chủ động gọi điện hoặc nhắn Zalo hỗ trợ kịp thời khi cần xác minh nhanh.
              </p>
              <div className="mt-3 grid gap-4 lg:grid-cols-12">
                <div className="lg:col-span-5">
                  <label
                    htmlFor="sf-support-phone"
                    className="mb-1 block text-xs font-semibold text-[#284235]"
                  >
                    Số điện thoại nhận hỗ trợ
                  </label>
                  <div className="relative">
                    <Phone
                      className="pointer-events-none absolute top-1/2 left-3.5 h-4 w-4 -translate-y-1/2 text-[#15803D]"
                      aria-hidden="true"
                    />
                    <input
                      id="sf-support-phone"
                      data-testid="sf-support-phone-input"
                      type="tel"
                      value={newPhone}
                      onChange={(e) => setNewPhone(e.target.value)}
                      placeholder="Ví dụ: 0912 345 678"
                      className="h-11 w-full rounded-xl border border-[#C7DDD0] bg-white pr-3.5 pl-10 text-base font-medium tabular-nums text-[#0E2419] focus:border-[#15803D] focus:outline-none focus:ring-2 focus:ring-[#15803D]/15 sm:text-sm"
                    />
                  </div>
                </div>
                <div className="lg:col-span-7">
                  <span className="mb-1 block text-xs font-semibold text-[#284235]">
                    Hình thức mong muốn cửa hàng liên hệ lại
                  </span>
                  <div className="grid gap-2 sm:grid-cols-3">
                    {CONTACT_METHOD_OPTIONS.map((opt) => {
                      const active = newContactMethod === opt.key;
                      return (
                        <button
                          key={opt.key}
                          type="button"
                          onClick={() => setNewContactMethod(opt.key)}
                          title={opt.hint}
                          className={`min-h-[44px] cursor-pointer rounded-xl border px-3 py-2 text-left text-xs font-semibold transition ${
                            active
                              ? "border-[#15803D] bg-[#E9F7EE] text-[#0B5329] ring-1 ring-[#15803D]/30"
                              : "border-[#DCECE2] bg-white text-[#3E5649] hover:border-[#15803D]/40"
                          }`}
                        >
                          <span className="flex items-center justify-between gap-1">
                            <span>{opt.label}</span>
                            {active ? (
                              <Check className="h-3.5 w-3.5 shrink-0 text-[#15803D]" aria-hidden="true" />
                            ) : null}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              </div>
            </div>

            {/* Step 4: Subject, Description & Dropzone */}
            <div className="space-y-4">
              <div>
                <label
                  htmlFor="sf-support-subject"
                  className="mb-1.5 block text-xs font-bold tracking-wide text-[#0E2419] uppercase"
                >
                  4. Tiêu đề &amp; nội dung chi tiết
                </label>
                <input
                  id="sf-support-subject"
                  data-testid="sf-support-subject-input"
                  required
                  minLength={3}
                  maxLength={180}
                  value={newSubject}
                  onChange={(e) => setNewSubject(e.target.value)}
                  placeholder={selectedTopicMeta.placeholder}
                  className="h-11 w-full rounded-xl border border-[#C7DDD0] bg-white px-4 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none focus:ring-2 focus:ring-[#15803D]/15 sm:text-sm"
                />
              </div>

              <div>
                <textarea
                  data-testid="sf-support-body-input"
                  rows={4}
                  maxLength={3000}
                  value={newBody}
                  onChange={(e) => setNewBody(e.target.value)}
                  onPaste={(e) => handlePasteImages(e, "create")}
                  placeholder="Mô tả rõ tình trạng sản phẩm, yêu cầu đổi trả hoặc câu hỏi của bạn… (Mẹo: bạn có thể nhấn Ctrl+V để dán trực tiếp ảnh chụp màn hình vào đây)"
                  className="w-full rounded-2xl border border-[#C7DDD0] bg-white px-4 py-3 text-base leading-relaxed text-[#0E2419] focus:border-[#15803D] focus:outline-none focus:ring-2 focus:ring-[#15803D]/15 sm:text-sm"
                />
              </div>

              {/* Luxury Multimedia Dropzone */}
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setCreateDragOver(true);
                }}
                onDragLeave={() => setCreateDragOver(false)}
                onDrop={(e) => handleDropFiles(e, "create")}
                className={`rounded-2xl border-2 border-dashed p-4 transition ${
                  createDragOver
                    ? "border-[#15803D] bg-[#E9F7EE]"
                    : "border-[#C7DDD0] bg-[#FAFDFB] hover:border-[#15803D]/60"
                }`}
              >
                <div className="flex flex-col items-start justify-between gap-3 sm:flex-row sm:items-center">
                  <div className="flex items-center gap-3">
                    <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-[#E9F7EE] text-[#15803D]">
                      <UploadCloud className="h-5 w-5" aria-hidden="true" />
                    </span>
                    <div>
                      <p className="text-sm font-bold text-[#0E2419]">
                        Đính kèm hình ảnh sản phẩm, hóa đơn hoặc chứng từ
                      </p>
                      <p className="text-xs text-[#5D7367]">
                        Kéo thả tệp vào khung, dán ảnh bằng <kbd className="rounded border border-[#C7DDD0] bg-white px-1.5 py-0.5 text-[10px] font-semibold">Ctrl+V</kbd> hoặc chọn tối đa {MAX_FILES_PER_MESSAGE} tệp (JPG, PNG, WebP, PDF · ≤ 5 MB/tệp).
                      </p>
                    </div>
                  </div>
                  <label className="inline-flex min-h-[40px] shrink-0 cursor-pointer items-center gap-2 rounded-full border border-[#15803D] bg-white px-4 py-2 text-xs font-bold text-[#0B5329] transition hover:bg-[#15803D] hover:text-white">
                    <ImagePlus className="h-4 w-4" aria-hidden="true" />
                    <span>Chọn ảnh / tệp ({createAttachments.length}/{MAX_FILES_PER_MESSAGE})</span>
                    <input
                      type="file"
                      multiple
                      accept="image/jpeg,image/png,image/webp,application/pdf"
                      className="hidden"
                      data-testid="sf-create-file-input"
                      onChange={(e) => {
                        if (e.target.files) void uploadFiles(e.target.files, "create");
                        e.target.value = "";
                      }}
                    />
                  </label>
                </div>

                <CskhStagedAttachmentStrip
                  items={createAttachments}
                  onRemove={(entry) => void removeStagedAttachment(entry, "create")}
                  onPreviewImage={(imgs, idx) => setLightbox({ images: imgs, index: idx })}
                />
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-3 border-t border-[#E3EDE7] pt-4">
              <p className="flex items-center gap-1.5 text-xs text-[#5D7367]">
                <ShieldCheck className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
                Thông tin và hình ảnh của bạn được bảo mật, chỉ nhân viên phụ trách mới có quyền xem.
              </p>
              <div className="flex items-center gap-2.5">
                <button
                  type="button"
                  onClick={() => setShowCreate(false)}
                  className="min-h-[44px] cursor-pointer rounded-full border border-[#C7DDD0] bg-white px-5 py-2 text-sm font-semibold text-[#3E5649] hover:bg-[#F7FAF8]"
                >
                  Hủy
                </button>
                <button
                  type="submit"
                  disabled={creating || createAttachments.some((a) => a.uploading)}
                  data-testid="sf-create-submit-btn"
                  className="inline-flex min-h-[44px] cursor-pointer items-center gap-2 rounded-full bg-[#15803D] px-7 py-2.5 text-sm font-bold text-white shadow-sm transition hover:bg-[#126B32] disabled:cursor-not-allowed disabled:opacity-60"
                >
                  {creating ? (
                    <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  ) : (
                    <Send className="h-4 w-4" aria-hidden="true" />
                  )}
                  <span>{creating ? "Đang gửi yêu cầu…" : "Gửi yêu cầu hỗ trợ"}</span>
                </button>
              </div>
            </div>
          </div>
        </form>
      ) : null}

      {/* Main Split Workspace: Inbox List + Real-time Multimedia Conversation (2-step Master->Detail on <1024px) */}
      <div className="grid gap-6 lg:grid-cols-12 lg:items-start">
        {/* Left Column: Ticket Inbox */}
        <aside
          className={`overflow-hidden rounded-3xl border border-[#DCECE2] bg-white shadow-xs lg:col-span-4 ${
            mobileThreadOpen ? "hidden lg:block" : "block"
          }`}
        >
          <div className="border-b border-[#E3EDE7] bg-[#F7FAF8] p-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-extrabold text-[#0E2419]">
                Yêu cầu hỗ trợ của bạn
              </h2>
              <span className="rounded-full bg-[#E9F7EE] px-2.5 py-0.5 text-xs font-bold tabular-nums text-[#0B5329]">
                {tickets.length}
              </span>
            </div>
            <div className="mt-3 grid grid-cols-3 gap-1 rounded-xl border border-[#DCECE2] bg-white p-1 text-xs font-semibold">
              {(
                [
                  ["ALL", `Tất cả (${tickets.length})`],
                  ["ACTIVE", `Đang hỗ trợ (${activeCount})`],
                  ["RESOLVED", `Hoàn tất (${resolvedCount})`],
                ] as const
              ).map(([key, label]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setListFilter(key)}
                  className={`cursor-pointer truncate rounded-lg px-2 py-1.5 transition ${
                    listFilter === key
                      ? "bg-[#15803D] text-white"
                      : "text-[#3E5649] hover:bg-[#EFF8F2]"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className="max-h-[620px] space-y-2.5 overflow-y-auto p-3.5">
            {!ticketsLoaded ? (
              <div className="space-y-2.5 py-2">
                <div className="h-24 animate-pulse rounded-2xl bg-[#F3F8F5]" />
                <div className="h-24 animate-pulse rounded-2xl bg-[#F3F8F5]" />
              </div>
            ) : filteredTickets.length === 0 ? (
              <div className="rounded-2xl border border-dashed border-[#C7DDD0] bg-[#FAFDFB] px-5 py-8 text-center">
                <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-2xl bg-[#E9F7EE] text-[#15803D]">
                  <Sparkles className="h-6 w-6" aria-hidden="true" />
                </div>
                <p className="mt-3 text-sm font-bold text-[#0E2419]">
                  {tickets.length === 0
                    ? "Bạn chưa có yêu cầu hỗ trợ nào"
                    : "Không có yêu cầu nào trong mục lọc này"}
                </p>
                <p className="mt-1 text-xs leading-relaxed text-[#5D7367]">
                  Cần kiểm tra đơn hàng, đổi trả sản phẩm hoặc tư vấn ưu đãi? Chọn nhanh một chủ đề để bắt đầu ngay.
                </p>
                <div className="mt-4 flex flex-wrap justify-center gap-1.5">
                  {TOPIC_OPTIONS.slice(0, 3).map((topic) => (
                    <button
                      key={topic.key}
                      type="button"
                      onClick={() => {
                        setNewTopic(topic.key);
                        setShowCreate(true);
                      }}
                      className="cursor-pointer rounded-full border border-[#B7E4C7] bg-white px-3 py-1.5 text-[11px] font-semibold text-[#0B5329] transition hover:bg-[#E9F7EE]"
                    >
                      + {topic.shortLabel}
                    </button>
                  ))}
                </div>
              </div>
            ) : (
              filteredTickets.map((t) => {
                const active = selected?.conversation_id === t.conversation_id;
                const topicMeta = getTopicMeta(t.topic_category);
                const statusMeta =
                  TICKET_STATUS_META[t.ticket_status] ?? TICKET_STATUS_META.OPEN;
                return (
                  <button
                    key={t.conversation_id}
                    type="button"
                    data-testid={`sf-ticket-card-${t.conversation_id}`}
                    onClick={() => {
                      setMobileThreadOpen(true);
                      void openTicket(t.conversation_id);
                    }}
                    className={`w-full cursor-pointer rounded-2xl border p-3.5 text-left transition ${
                      active
                        ? "border-[#15803D] bg-[#EFF8F2] shadow-xs ring-1 ring-[#15803D]/25"
                        : "border-[#E3EDE7] bg-white hover:border-[#B7E4C7] hover:bg-[#FAFDFB]"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span
                        className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-bold ${topicMeta.badgeClass}`}
                      >
                        {topicMeta.shortLabel}
                      </span>
                      <div className="flex shrink-0 items-center gap-1.5">
                        {t.has_attachments ? (
                          <span
                            title="Có ảnh hoặc tệp đính kèm"
                            className="inline-flex items-center gap-0.5 rounded-full bg-[#F1F6F3] px-1.5 py-0.5 text-[10px] font-medium text-[#3E5649]"
                          >
                            <Camera className="h-3 w-3 text-[#15803D]" aria-hidden="true" />
                          </span>
                        ) : null}
                        {t.unread_count > 0 ? (
                          <CountBadge
                            count={t.unread_count}
                            label="tin nhắn hỗ trợ chưa đọc"
                            size="sm"
                            testId={`sf-ticket-unread-${t.conversation_id}`}
                          />
                        ) : null}
                      </div>
                    </div>

                    <p className="mt-2 line-clamp-2 text-sm font-bold text-[#0E2419]">
                      {t.subject}
                    </p>

                    {t.last_message_preview ? (
                      <p className="mt-1 line-clamp-1 text-xs text-[#5D7367]">
                        {t.last_message_preview}
                      </p>
                    ) : null}

                    <div className="mt-2.5 flex flex-wrap items-center justify-between gap-1.5 text-[11px]">
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 font-semibold ${statusMeta.badgeClass}`}
                      >
                        <span
                          className={`h-1.5 w-1.5 rounded-full ${statusMeta.dotClass}`}
                          aria-hidden="true"
                        />
                        {statusMeta.label}
                      </span>
                      <span className="tabular-nums text-[#5D7367]">
                        {formatDateTimeVi(t.last_message_at)}
                      </span>
                    </div>

                    <div className="mt-2 flex flex-wrap items-center gap-x-2 gap-y-1 border-t border-[#E3EDE7]/70 pt-2 text-[11px] text-[#3E5649]">
                      <span className="truncate">
                        {t.location_name ?? "Bộ phận Chăm sóc khách hàng"}
                      </span>
                      {t.order_code ? (
                        <span className="rounded bg-[#E9F7EE] px-1.5 py-0.5 font-mono text-[10px] font-semibold text-[#0B5329]">
                          #{t.order_code}
                        </span>
                      ) : null}
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </aside>

        {/* Right Column: Active Conversation Thread */}
        <section
          className={`${
            mobileThreadOpen ? "flex" : "hidden lg:flex"
          } min-h-[520px] flex-col overflow-hidden rounded-3xl border border-[#DCECE2] bg-white shadow-xs sm:min-h-[580px] lg:col-span-8`}
        >
          {loadingDetail ? (
            <div className="flex flex-1 flex-col items-center justify-center gap-3 p-12 text-sm text-[#5D7367]">
              <Loader2 className="h-6 w-6 animate-spin text-[#15803D]" aria-hidden="true" />
              <span>Đang tải nội dung trao đổi…</span>
            </div>
          ) : !selected ? (
            <div className="flex flex-1 flex-col items-center justify-center px-6 py-16 text-center">
              <div className="flex h-16 w-16 items-center justify-center rounded-3xl bg-[#EFF8F2] text-[#15803D] ring-1 ring-[#D4E6DB]">
                <Headphones className="h-8 w-8" aria-hidden="true" />
              </div>
              <h3 className="mt-4 text-lg font-extrabold text-[#0E2419]">
                Chọn một cuộc trao đổi hoặc gửi yêu cầu mới
              </h3>
              <p className="mt-1.5 max-w-md text-sm leading-relaxed text-[#5D7367]">
                Mọi phản hồi từ cửa hàng và hình ảnh xác minh đều được cập nhật tự động ngay tại đây mà không cần tải lại trang.
              </p>
              <button
                type="button"
                onClick={() => setShowCreate(true)}
                className="mt-5 inline-flex min-h-[42px] cursor-pointer items-center gap-2 rounded-full bg-[#15803D] px-6 py-2 text-sm font-bold text-white transition hover:bg-[#126B32]"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                Gửi yêu cầu hỗ trợ ngay
              </button>
            </div>
          ) : (
            (() => {
              const topicMeta = getTopicMeta(selected.topic_category);
              const statusMeta =
                TICKET_STATUS_META[selected.ticket_status] ?? TICKET_STATUS_META.OPEN;
              return (
                <>
                  {/* Conversation Header + 4-step Progress Stepper */}
                  <div className="border-b border-[#E3EDE7] bg-[#FAFDFB] p-4 sm:p-5">
                    <div className="mb-3 flex items-center justify-between gap-2 lg:hidden">
                      <button
                        type="button"
                        data-testid="sf-support-mobile-back-btn"
                        onClick={() => setMobileThreadOpen(false)}
                        className="inline-flex min-h-[38px] cursor-pointer items-center gap-1.5 rounded-full border border-[#C7DDD0] bg-white px-3.5 py-1.5 text-xs font-bold text-[#0B5329] shadow-2xs active:scale-95"
                      >
                        <ArrowLeft className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                        <span>Danh sách yêu cầu ({tickets.length})</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => {
                          setMobileThreadOpen(false);
                          setShowCreate(true);
                        }}
                        className="inline-flex min-h-[38px] cursor-pointer items-center gap-1 rounded-full bg-[#E9F7EE] px-3 py-1.5 text-xs font-bold text-[#15803D]"
                      >
                        <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Tạo mới</span>
                      </button>
                    </div>
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div className="min-w-0 space-y-1.5">
                        <div className="flex flex-wrap items-center gap-2">
                          <span
                            className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-bold ${topicMeta.badgeClass}`}
                          >
                            {topicMeta.label}
                          </span>
                          <span
                            className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${statusMeta.badgeClass}`}
                          >
                            <span
                              className={`h-1.5 w-1.5 rounded-full ${statusMeta.dotClass}`}
                              aria-hidden="true"
                            />
                            {statusMeta.label}
                          </span>
                        </div>
                        <h2 className="text-lg font-extrabold text-[#0E2419]">
                          {selected.subject}
                        </h2>
                        <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[#3E5649]">
                          <span className="inline-flex items-center gap-1.5">
                            <Store className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                            {selected.location_name ?? "Bộ phận Chăm sóc khách hàng toàn hệ thống"}
                          </span>
                          {selected.contact_phone ? (
                            <span className="inline-flex items-center gap-1.5 font-medium tabular-nums">
                              <Phone className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                              SĐT liên hệ: <strong>{formatPhonePretty(selected.contact_phone)}</strong>
                              <span className="text-[#5D7367]">
                                ({getContactMethodLabel(selected.preferred_contact_method)})
                              </span>
                            </span>
                          ) : null}
                        </div>
                      </div>
                      {selected.order_id && selected.order_code ? (
                        <Link
                          href={`/orders/${encodeURIComponent(selected.order_id)}`}
                          className="inline-flex shrink-0 items-center gap-1.5 rounded-xl border border-[#C7DDD0] bg-white px-3 py-2 text-xs font-bold text-[#0B5329] transition hover:border-[#15803D] hover:bg-[#E9F7EE]"
                        >
                          <ShoppingBag className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                          <span>Đơn #{selected.order_code} →</span>
                        </Link>
                      ) : null}
                    </div>

                    {/* 4-Step Visual Progress Stepper */}
                    <div
                      className="mt-4 grid grid-cols-2 gap-2 rounded-2xl border border-[#E3EDE7] bg-white p-3 sm:grid-cols-4"
                      aria-label="Tiến trình xử lý yêu cầu"
                    >
                      {PROGRESS_STEPS.map((label, idx) => {
                        const completed = idx < statusMeta.stepIndex;
                        const current = idx === statusMeta.stepIndex;
                        return (
                          <div key={label} className="flex items-center gap-2">
                            <span
                              className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold ${
                                completed || (current && selected.ticket_status === "RESOLVED")
                                  ? "bg-[#15803D] text-white"
                                  : current
                                    ? "border-2 border-[#15803D] bg-[#E9F7EE] text-[#0B5329]"
                                    : "border border-[#D4E6DB] bg-[#F7FAF8] text-[#7D9488]"
                              }`}
                            >
                              {completed || (current && selected.ticket_status === "RESOLVED") ? (
                                <Check className="h-3.5 w-3.5" aria-hidden="true" />
                              ) : (
                                idx + 1
                              )}
                            </span>
                            <span
                              className={`text-[11px] leading-tight ${
                                current || completed
                                  ? "font-bold text-[#0E2419]"
                                  : "font-medium text-[#7D9488]"
                              }`}
                            >
                              {label}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  </div>

                  {/* Multimedia Message Stream */}
                  <div className="max-h-[460px] flex-1 space-y-4 overflow-y-auto bg-[#FBFDFC] p-5">
                    {selected.messages.map((m) => {
                      const isCustomer = m.sender_type === "CUSTOMER";
                      return (
                        <div
                          key={m.message_id}
                          className={`flex items-end gap-2.5 ${
                            isCustomer ? "justify-end" : "justify-start"
                          }`}
                        >
                          {!isCustomer ? (
                            <span
                              aria-hidden="true"
                              className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-[#15803D] text-white shadow-xs"
                            >
                              <Store className="h-4 w-4" />
                            </span>
                          ) : null}

                          <div
                            className={`max-w-[85%] rounded-2xl px-4 py-3 text-sm shadow-2xs sm:max-w-[78%] ${
                              isCustomer
                                ? "rounded-br-md border border-[#B7E4C7] bg-[#E9F7EE] text-[#0B3B20]"
                                : "rounded-bl-md border border-[#E3EDE7] bg-white text-[#0E2419]"
                            }`}
                          >
                            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                              <span
                                className={`font-bold ${
                                  isCustomer ? "text-[#0B5329]" : "text-[#15803D]"
                                }`}
                              >
                                {isCustomer ? "Bạn" : `${m.sender_display_name} · Cửa hàng`}
                              </span>
                              <span className="tabular-nums text-[#5D7367]">
                                {formatDateTimeVi(m.created_at)}
                              </span>
                            </div>

                            {m.body_text ? (
                              <p className="mt-1.5 whitespace-pre-wrap leading-relaxed">
                                {m.body_text}
                              </p>
                            ) : null}

                            {m.order_card ? (
                              <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#DCECE2] bg-white p-3 text-xs text-[#0E2419]">
                                <div className="min-w-0">
                                  <p className="flex items-center gap-1.5 font-bold text-[#0E2419]">
                                    <ShoppingBag
                                      className="h-3.5 w-3.5 text-[#15803D]"
                                      aria-hidden="true"
                                    />
                                    <span>Đơn #{m.order_card.order_code}</span>
                                  </p>
                                  <p className="mt-0.5 text-[11px] text-[#5D7367]">
                                    {m.order_card.location_name} ·{" "}
                                    {ORDER_STATUS_VI[m.order_card.order_status] ??
                                      m.order_card.order_status}
                                  </p>
                                </div>
                                <div className="flex items-center gap-3">
                                  <span className="font-extrabold tabular-nums text-[#15803D]">
                                    {formatVnd(m.order_card.total_payable_vnd)}
                                  </span>
                                  <Link
                                    href={`/orders/${encodeURIComponent(m.order_card.order_id)}`}
                                    className="rounded-lg border border-[#C7DDD0] bg-[#F7FAF8] px-2.5 py-1 font-semibold text-[#0B5329] transition hover:bg-[#E9F7EE]"
                                  >
                                    Xem đơn hàng →
                                  </Link>
                                </div>
                              </div>
                            ) : null}

                            <CskhAttachmentGallery
                              attachments={m.attachments}
                              bubbleTone={isCustomer ? "emerald" : "light"}
                              onOpenLightbox={(imgs, idx) =>
                                setLightbox({ images: imgs, index: idx })
                              }
                            />
                          </div>
                        </div>
                      );
                    })}
                    <div ref={messagesEndRef} />
                  </div>

                  {/* Multimedia Reply Composer */}
                  <div
                    onDragOver={(e) => {
                      e.preventDefault();
                      setReplyDragOver(true);
                    }}
                    onDragLeave={() => setReplyDragOver(false)}
                    onDrop={(e) => handleDropFiles(e, "reply")}
                    className={`border-t border-[#E3EDE7] p-4 transition ${
                      replyDragOver ? "bg-[#E9F7EE]" : "bg-white"
                    }`}
                  >
                    {replyDragOver ? (
                      <div className="mb-2 rounded-xl border border-dashed border-[#15803D] bg-white/80 px-3 py-2 text-center text-xs font-semibold text-[#0B5329]">
                        Thả ảnh hoặc tệp PDF vào đây để đính kèm vào phản hồi
                      </div>
                    ) : null}

                    <CskhStagedAttachmentStrip
                      items={replyAttachments}
                      onRemove={(entry) => void removeStagedAttachment(entry, "reply")}
                      onPreviewImage={(imgs, idx) => setLightbox({ images: imgs, index: idx })}
                    />

                    <textarea
                      data-testid="sf-reply-textarea"
                      rows={2}
                      maxLength={3000}
                      value={replyText}
                      onChange={(e) => setReplyText(e.target.value)}
                      onKeyDown={handleReplyKeyDown}
                      onPaste={(e) => handlePasteImages(e, "reply")}
                      placeholder="Nhập nội dung phản hồi… (Nhấn Enter để gửi nhanh, Shift+Enter xuống dòng, Ctrl+V dán ảnh)"
                      className="mt-2 w-full rounded-2xl border border-[#C7DDD0] bg-[#FAFDFB] px-3.5 py-2.5 text-base text-[#0E2419] focus:border-[#15803D] focus:bg-white focus:outline-none focus:ring-2 focus:ring-[#15803D]/15 sm:text-sm"
                    />

                    <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <label className="inline-flex min-h-[38px] cursor-pointer items-center gap-1.5 rounded-xl border border-[#C7DDD0] bg-white px-3 py-1.5 text-xs font-semibold text-[#0E2419] transition hover:border-[#15803D] hover:bg-[#EFF8F2]">
                          <Paperclip className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                          <span>
                            Đính kèm ảnh/PDF ({replyAttachments.length}/{MAX_FILES_PER_MESSAGE})
                          </span>
                          <input
                            type="file"
                            multiple
                            accept="image/jpeg,image/png,image/webp,application/pdf"
                            className="hidden"
                            data-testid="sf-reply-file-input"
                            onChange={(e) => {
                              if (e.target.files) void uploadFiles(e.target.files, "reply");
                              e.target.value = "";
                            }}
                          />
                        </label>

                        {prefill && prefill.recent_orders.length > 0 ? (
                          <select
                            aria-label="Đính kèm thẻ đơn hàng"
                            value={replyOrderId}
                            onChange={(e) => setReplyOrderId(e.target.value)}
                            className="h-[38px] max-w-[210px] rounded-xl border border-[#C7DDD0] bg-white px-2.5 text-base font-medium text-[#3E5649] focus:border-[#15803D] focus:outline-none sm:text-xs"
                          >
                            <option value="">+ Gắn thẻ đơn hàng</option>
                            {prefill.recent_orders.map((ord) => (
                              <option key={ord.order_id} value={ord.order_id}>
                                #{ord.order_code} · {formatVnd(ord.total_payable_vnd)}
                              </option>
                            ))}
                          </select>
                        ) : null}
                      </div>

                      <button
                        type="button"
                        disabled={
                          sendingReply ||
                          replyAttachments.some((a) => a.uploading) ||
                          (!replyText.trim() &&
                            replyAttachments.every((a) => !a.attachment_id))
                        }
                        onClick={() => void sendReply()}
                        data-testid="sf-reply-send-btn"
                        className="inline-flex min-h-[40px] cursor-pointer items-center gap-1.5 rounded-full bg-[#15803D] px-6 py-2 text-sm font-bold text-white shadow-xs transition hover:bg-[#126B32] disabled:cursor-not-allowed disabled:opacity-55"
                      >
                        {sendingReply ? (
                          <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                        ) : (
                          <Send className="h-4 w-4" aria-hidden="true" />
                        )}
                        <span>{sendingReply ? "Đang gửi…" : "Gửi phản hồi"}</span>
                      </button>
                    </div>
                  </div>
                </>
              );
            })()
          )}
        </section>
      </div>

      {lightbox ? (
        <CskhMediaLightbox
          images={lightbox.images}
          activeIndex={lightbox.index}
          onClose={() => setLightbox(null)}
          onChangeIndex={(nextIdx) =>
            setLightbox((prev) => (prev ? { ...prev, index: nextIdx } : null))
          }
        />
      ) : null}
    </div>
  );
}

export default function SupportPage() {
  return (
    <Suspense
      fallback={
        <div className="space-y-4 py-8">
          <div className="h-40 animate-pulse rounded-3xl bg-[#E9F7EE]" />
          <div className="h-72 animate-pulse rounded-2xl border border-[#E3EDE7] bg-white" />
        </div>
      }
    >
      <SupportCenterInner />
    </Suspense>
  );
}
