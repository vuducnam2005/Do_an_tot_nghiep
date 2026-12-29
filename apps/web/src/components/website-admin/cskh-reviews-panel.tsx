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
import {
  ArrowLeft,
  ArrowRightLeft,
  Camera,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  Loader2,
  Lock,
  Mail,
  MapPin,
  MessageSquare,
  MessageSquareHeart,
  Paperclip,
  Phone,
  PhoneCall,
  Search,
  Send,
  ShoppingBag,
  Sparkles,
  Star,
  Store,
  User,
  X,
} from "lucide-react";
import { useAdminOrdersRealtime } from "@/components/orders/use-admin-orders-realtime";
import { CountBadge } from "@/components/ui/count-badge";
import { useRealtimeDomains } from "@/lib/realtime/system-pulse-client";
import { adminFetch, type AdminOverviewData } from "./api";
import {
  CskhAdminAttachmentGallery,
  CskhAdminLightbox,
  CskhAdminStagedStrip,
  type StaffCskhAttachmentItem,
  type StaffStagedAttachment,
} from "./cskh-admin-lightbox";
import {
  ORDER_STATUS_VI,
  REVIEW_STATUS_VI,
  TICKET_PRIORITY_VI,
  TICKET_STATUS_VI,
  TICKET_TOPIC_VI,
  formatDateTimeVi,
  formatVnd,
  labelOrFallback,
} from "./labels";
import {
  OrderServiceReviewCard,
  type AdminOrderServiceReview,
} from "./order-service-review-card";

type TicketStatus = "OPEN" | "IN_PROGRESS" | "WAITING_CUSTOMER" | "RESOLVED";
type TicketPriority = "NORMAL" | "HIGH" | "URGENT";

interface OrderCardSummary {
  order_id: string;
  order_code: string;
  location_name: string;
  order_status: string;
  payment_status: string;
  fulfillment_status: string;
  total_payable_vnd: number;
}

interface CustomerContactDossier {
  customer_public_id: string;
  full_name: string;
  primary_phone: string | null;
  primary_phone_zalo_digits: string | null;
  phone_source_label_vi: string | null;
  ticket_contact_phone: string | null;
  account_phone: string | null;
  email: string;
  preferred_contact_method: string;
  preferred_contact_label_vi: string;
  default_address_summary: string | null;
  member_since: string;
  total_orders_count: number;
  completed_orders_count: number;
  total_spent_vnd: number;
  recent_orders: OrderCardSummary[];
}

interface TicketSummary {
  conversation_id: string;
  subject: string;
  topic_category: string;
  contact_phone: string | null;
  preferred_contact_method: string;
  has_attachments: boolean;
  ticket_status: TicketStatus;
  priority: TicketPriority;
  location_id: string | null;
  location_name: string | null;
  order_id: string | null;
  order_code: string | null;
  customer_display_name: string | null;
  customer_phone: string | null;
  customer_email: string | null;
  assigned_staff_username: string | null;
  unread_count: number;
  last_message_preview: string | null;
  last_message_at: string;
  created_at: string;
}

interface TicketDetail extends TicketSummary {
  customer_contact: CustomerContactDossier | null;
  messages: {
    message_id: string;
    seq: number;
    sender_type: string;
    sender_display_name: string;
    visibility: "PUBLIC_THREAD" | "STAFF_INTERNAL_NOTE";
    body_text: string;
    order_card: OrderCardSummary | null;
    attachments: {
      attachment_id: string;
      original_filename: string;
      detected_mime: string;
      size_bytes: number;
      has_thumbnail: boolean;
      visibility: string;
    }[];
    created_at: string;
  }[];
}

interface BranchOption {
  location_id: string;
  location_code: string;
  location_name: string;
}

interface ReviewRow {
  review_id: string;
  product_name: string;
  order_code: string;
  rating: number;
  comment_text: string;
  moderation_status: string;
  store_reply_text: string | null;
  created_at: string;
}

interface FunnelData {
  funnel_counts: Record<string, number>;
  orders_by_mode: Record<string, number>;
  completed_orders: number;
  cancel_count: number;
  on_time_rate_pct: number | null;
}

interface ServiceReviewsResponse {
  items: AdminOrderServiceReview[];
  summary: {
    total_count: number;
    replied_count: number;
    avg_overall_rating: number | null;
    avg_packaging_rating: number | null;
    avg_delivery_speed_rating: number | null;
  };
}

const MAX_FILES_PER_MESSAGE = 5;
const MAX_FILE_BYTES = 5 * 1024 * 1024;
const ALLOWED_MIME_TYPES = new Set([
  "image/jpeg",
  "image/png",
  "image/webp",
  "application/pdf",
]);

const TOPIC_BADGE_STYLE: Record<string, string> = {
  ORDER_DELIVERY: "border-emerald-200 bg-emerald-50 text-emerald-800",
  PRODUCT_QUALITY: "border-teal-200 bg-teal-50 text-teal-800",
  RETURN_REFUND: "border-sky-200 bg-sky-50 text-sky-800",
  PAYMENT_VOUCHER: "border-amber-200 bg-amber-50 text-amber-900",
  GENERAL: "border-slate-200 bg-slate-50 text-slate-700",
};

const STATUS_CHIP_STYLE: Record<TicketStatus, string> = {
  OPEN: "border-emerald-200 bg-emerald-50 text-emerald-800",
  IN_PROGRESS: "border-sky-200 bg-sky-50 text-sky-800",
  WAITING_CUSTOMER: "border-amber-200 bg-amber-50 text-amber-900",
  RESOLVED: "border-[#B7E4C7] bg-[#E9F7EE] text-[#0B5329]",
};

const QUICK_REPLY_TEMPLATES: { label: string; text: string }[] = [
  {
    label: "Đã tiếp nhận & đang kiểm tra",
    text: "Cảm ơn anh/chị đã phản hồi cho cửa hàng. Chúng tôi đã tiếp nhận thông tin và đang kiểm tra chi tiết ngay để phản hồi sớm nhất cho anh/chị ạ.",
  },
  {
    label: "Xin phép liên hệ qua SĐT của anh/chị",
    text: "Cửa hàng đã nhận được thông tin hỗ trợ của anh/chị. Nhân viên phụ trách xin phép gọi điện trực tiếp vào số điện thoại anh/chị cung cấp để trao đổi và xử lý nhanh nhất ạ.",
  },
  {
    label: "Hướng dẫn đổi trả nhanh",
    text: "Rất xin lỗi anh/chị về trải nghiệm chưa trọn vẹn. Cửa hàng đã xem ảnh minh chứng và hỗ trợ đổi mới / hoàn trả nhanh cho anh/chị. Anh/chị vui lòng giữ sản phẩm và xác nhận khung giờ thuận tiện để chi nhánh xử lý ngay nhé.",
  },
];

function formatPhonePretty(raw?: string | null): string {
  if (!raw) return "";
  const digits = raw.replace(/\D/g, "");
  if (digits.length === 10) {
    return `${digits.slice(0, 4)} ${digits.slice(4, 7)} ${digits.slice(7)}`;
  }
  return raw;
}

function getInitials(name?: string | null): string {
  if (!name) return "KH";
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (parts.length === 0) return "KH";
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase();
  return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
}

async function copyToClipboard(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // fallback below
  }
  try {
    const area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "true");
    area.style.position = "fixed";
    area.style.left = "-9999px";
    document.body.appendChild(area);
    area.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(area);
    return ok;
  } catch {
    return false;
  }
}

export function CskhReviewsPanel({
  overview,
  subView,
  streamTick = 0,
  initialTicketId,
  onUnreadChanged,
  onJumpToOrder,
}: {
  overview: AdminOverviewData;
  subView: "cskh" | "reviews";
  streamTick?: number;
  initialTicketId?: string;
  onUnreadChanged?: () => void;
  onJumpToOrder?: (orderId: string) => void;
}) {
  const canChain = overview.capabilities.can_manage_chain;
  const canAllCskh = overview.capabilities.can_cskh_manage_all;
  const canReplyServiceReview =
    overview.capabilities.can_manage_branch || overview.capabilities.can_fulfill_orders;

  const [tickets, setTickets] = useState<TicketSummary[]>([]);
  const [selected, setSelected] = useState<TicketDetail | null>(null);
  const [mobileThreadOpen, setMobileThreadOpen] = useState<boolean>(Boolean(initialTicketId));
  const [loadingTickets, setLoadingTickets] = useState(false);
  const [loadingDetail, setLoadingDetail] = useState(false);

  // Filters & search
  const [searchQuery, setSearchQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState<
    "ALL" | "UNREAD" | "OPEN" | "IN_PROGRESS" | "RESOLVED"
  >("ALL");

  // Branch options for real dropdown reassignment
  const [branches, setBranches] = useState<BranchOption[]>([]);
  const [reassignLocId, setReassignLocId] = useState("");
  const [assignBusy, setAssignBusy] = useState(false);
  const [statusBusy, setStatusBusy] = useState(false);

  // Reply composer state
  const [replyText, setReplyText] = useState("");
  const [visibility, setVisibility] = useState<"PUBLIC_THREAD" | "STAFF_INTERNAL_NOTE">(
    "PUBLIC_THREAD",
  );
  const [stagedAttachments, setStagedAttachments] = useState<StaffStagedAttachment[]>([]);
  const [composerDragOver, setComposerDragOver] = useState(false);
  const [sendingMsg, setSendingMsg] = useState(false);
  const [aiSuggestBusy, setAiSuggestBusy] = useState(false);

  // Lightbox & Clipboard feedback
  const [lightbox, setLightbox] = useState<{
    images: StaffCskhAttachmentItem[];
    index: number;
  } | null>(null);
  const [copiedField, setCopiedField] = useState<string | null>(null);

  // Reviews subview state
  const [reviews, setReviews] = useState<ReviewRow[]>([]);
  const [serviceReviews, setServiceReviews] = useState<AdminOrderServiceReview[]>([]);
  const [serviceSummary, setServiceSummary] = useState<ServiceReviewsResponse["summary"] | null>(
    null,
  );
  const [funnel, setFunnel] = useState<FunnelData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const selectedIdRef = useRef<string | null>(null);
  const messagesEndRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    selectedIdRef.current = selected?.conversation_id ?? null;
  }, [selected?.conversation_id]);

  const loadTickets = useCallback(async (silent = false) => {
    if (!silent) setLoadingTickets(true);
    try {
      const list = await adminFetch<TicketSummary[]>("/api/v1/cskh/staff/tickets");
      setTickets(list);
    } catch (e) {
      if (!silent) {
        setError(e instanceof Error ? e.message : "Không thể tải hộp thư CSKH.");
      }
    } finally {
      if (!silent) setLoadingTickets(false);
    }
  }, []);

  const openTicket = useCallback(
    async (convId: string, options?: { silent?: boolean }) => {
      if (!options?.silent) {
        setError(null);
        setLoadingDetail(true);
      }
      try {
        const detail = await adminFetch<TicketDetail>(
          `/api/v1/cskh/staff/tickets/${encodeURIComponent(convId)}`,
        );
        setSelected(detail);
        setReassignLocId(detail.location_id ?? "");
        setTickets((prev) =>
          prev.map((row) =>
            row.conversation_id === convId
              ? {
                  ...row,
                  unread_count: 0,
                  ticket_status: detail.ticket_status,
                  priority: detail.priority,
                  location_id: detail.location_id,
                  location_name: detail.location_name,
                  last_message_at: detail.last_message_at,
                  last_message_preview: detail.last_message_preview,
                  has_attachments: detail.has_attachments,
                }
              : row,
          ),
        );
        onUnreadChanged?.();
      } catch (e) {
        if (!options?.silent) {
          setError(e instanceof Error ? e.message : "Không thể mở hội thoại này.");
        }
      } finally {
        if (!options?.silent) setLoadingDetail(false);
      }
    },
    [onUnreadChanged],
  );

  const loadReviews = useCallback(async () => {
    try {
      const [rev, srv, fn] = await Promise.all([
        adminFetch<ReviewRow[]>("/api/v1/commerce/admin/reviews"),
        adminFetch<ServiceReviewsResponse>("/api/v1/commerce/admin/service-reviews"),
        adminFetch<FunnelData>("/api/v1/commerce/admin/analytics/funnel"),
      ]);
      setReviews(rev);
      setServiceReviews(srv.items);
      setServiceSummary(srv.summary);
      setFunnel(fn);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải đánh giá và thống kê phễu.");
    }
  }, []);

  useAdminOrdersRealtime({
    enabled: subView === "reviews",
    onOrderUpdate: useCallback(() => {
      void loadReviews();
    }, [loadReviews]),
  });

  useRealtimeDomains(
    ["customers_reviews", "commerce_orders", "cms_storefront", "cskh"],
    useCallback(() => {
      if (subView === "reviews") {
        void loadReviews();
        return;
      }
      if (sendingMsg || assignBusy || statusBusy) return;
      void loadTickets(true);
      if (selectedIdRef.current) {
        void openTicket(selectedIdRef.current, { silent: true });
      }
    }, [assignBusy, loadReviews, loadTickets, openTicket, sendingMsg, statusBusy, subView]),
  );

  // Load real stores for branch dropdown
  useEffect(() => {
    if (subView !== "cskh" || !canAllCskh) return;
    let active = true;
    adminFetch<BranchOption[]>("/api/v1/commerce/admin/stores")
      .then((rows) => {
        if (active && Array.isArray(rows)) setBranches(rows);
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [subView, canAllCskh]);

  // Open specific ticket when navigated from toast / query param
  useEffect(() => {
    if (subView !== "cskh" || !initialTicketId) return;
    let active = true;
    const timer = window.setTimeout(() => {
      if (active) {
        setMobileThreadOpen(true);
        void openTicket(initialTicketId);
      }
    }, 0);
    return () => {
      active = false;
      window.clearTimeout(timer);
    };
  }, [subView, initialTicketId, openTicket]);

  // Main data sync + live SSE refresh
  useEffect(() => {
    let active = true;
    if (subView === "cskh") {
      adminFetch<TicketSummary[]>("/api/v1/cskh/staff/tickets")
        .then((list) => {
          if (!active) return;
          setTickets(list);
          if (!selectedIdRef.current && !initialTicketId && list.length > 0) {
            void openTicket(list[0].conversation_id, { silent: false });
          }
        })
        .catch((e) => {
          if (active) setError(e instanceof Error ? e.message : "Không thể tải hộp thư CSKH.");
        });
      if (streamTick > 0 && selectedIdRef.current) {
        void openTicket(selectedIdRef.current, { silent: true });
      }
    } else {
      Promise.all([
        adminFetch<ReviewRow[]>("/api/v1/commerce/admin/reviews"),
        adminFetch<ServiceReviewsResponse>("/api/v1/commerce/admin/service-reviews"),
        adminFetch<FunnelData>("/api/v1/commerce/admin/analytics/funnel"),
      ])
        .then(([rev, srv, fn]) => {
          if (!active) return;
          setReviews(rev);
          setServiceReviews(srv.items);
          setServiceSummary(srv.summary);
          setFunnel(fn);
        })
        .catch((e) => {
          if (active) {
            setError(e instanceof Error ? e.message : "Không thể tải đánh giá và thống kê phễu.");
          }
        });
    }
    return () => {
      active = false;
    };
  }, [subView, streamTick, initialTicketId, openTicket]);

  // Smooth scroll when new messages arrive in open thread
  const selectedMsgCount = selected?.messages.length ?? 0;
  useEffect(() => {
    if (selectedMsgCount > 0) {
      messagesEndRef.current?.scrollIntoView({ behavior: "smooth", block: "end" });
    }
  }, [selected?.conversation_id, selectedMsgCount]);

  const handleCopy = async (fieldKey: string, value: string) => {
    const ok = await copyToClipboard(value);
    if (ok) {
      setCopiedField(fieldKey);
      window.setTimeout(() => {
        setCopiedField((cur) => (cur === fieldKey ? null : cur));
      }, 2000);
    } else {
      setError("Trình duyệt không cho phép sao chép tự động. Vui lòng chọn thủ công.");
    }
  };

  const uploadFiles = useCallback(
    async (files: FileList | File[]) => {
      if (!selected) return;
      const arr = Array.from(files);
      if (arr.length === 0) return;

      const remaining = MAX_FILES_PER_MESSAGE - stagedAttachments.length;
      if (remaining <= 0) {
        setError(`Mỗi tin nhắn chỉ đính kèm tối đa ${MAX_FILES_PER_MESSAGE} tệp.`);
        return;
      }

      const batch = arr.slice(0, remaining);
      setError(null);
      for (const file of batch) {
        const mime = (file.type || "").toLowerCase();
        const extOk = /\.(?:jpe?g|png|webp|pdf)$/i.test(file.name);
        if (mime && !ALLOWED_MIME_TYPES.has(mime) && !extOk) {
          setError(`Tệp "${file.name}" không hợp lệ. Chỉ chấp nhận JPG, PNG, WebP hoặc PDF.`);
          continue;
        }
        if (file.size > MAX_FILE_BYTES) {
          setError(`Tệp "${file.name}" vượt quá giới hạn 5 MB.`);
          continue;
        }

        const localKey = `staff_att_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;
        setStagedAttachments((prev) => [
          ...prev,
          {
            localKey,
            original_filename: file.name || "anh-dinh-kem.png",
            size_bytes: file.size,
            uploading: true,
          },
        ]);

        const fd = new FormData();
        fd.append("conversation_id", selected.conversation_id);
        fd.append("visibility", visibility);
        fd.append("file", file, file.name || "anh-phan-hoi.png");

        try {
          const att = await adminFetch<{
            attachment_id: string;
            original_filename: string;
            detected_mime: string;
            size_bytes: number;
            has_thumbnail: boolean;
          }>("/api/v1/cskh/staff/attachments", {
            method: "POST",
            body: fd,
          });
          setStagedAttachments((prev) =>
            prev.map((item) =>
              item.localKey === localKey
                ? {
                    localKey,
                    attachment_id: att.attachment_id,
                    original_filename: att.original_filename,
                    detected_mime: att.detected_mime,
                    size_bytes: att.size_bytes,
                    has_thumbnail: att.has_thumbnail,
                    uploading: false,
                  }
                : item,
            ),
          );
        } catch (e) {
          setStagedAttachments((prev) => prev.filter((item) => item.localKey !== localKey));
          setError(e instanceof Error ? e.message : "Không thể tải tệp đính kèm.");
        }
      }
    },
    [selected, stagedAttachments.length, visibility],
  );

  const removeStagedAttachment = useCallback(async (entry: StaffStagedAttachment) => {
    setStagedAttachments((prev) => prev.filter((item) => item.localKey !== entry.localKey));
    if (!entry.attachment_id) return;
    try {
      await adminFetch(
        `/api/v1/cskh/staff/attachments/${encodeURIComponent(entry.attachment_id)}`,
        { method: "DELETE" },
      );
    } catch {
      // Ignore cleanup error
    }
  }, []);

  const handlePasteImages = useCallback(
    (e: ClipboardEvent<HTMLTextAreaElement>) => {
      const items = e.clipboardData?.items;
      if (!items) return;
      const pasted: File[] = [];
      for (const item of Array.from(items)) {
        if (item.kind === "file" && item.type.startsWith("image/")) {
          const f = item.getAsFile();
          if (f) {
            const ext = f.type === "image/png" ? "png" : f.type === "image/webp" ? "webp" : "jpg";
            pasted.push(new File([f], `anh-staff-${Date.now()}.${ext}`, { type: f.type }));
          }
        }
      }
      if (pasted.length > 0) {
        e.preventDefault();
        void uploadFiles(pasted);
      }
    },
    [uploadFiles],
  );

  const handleDropFiles = useCallback(
    (e: DragEvent<HTMLDivElement>) => {
      e.preventDefault();
      setComposerDragOver(false);
      if (e.dataTransfer?.files && e.dataTransfer.files.length > 0) {
        void uploadFiles(e.dataTransfer.files);
      }
    },
    [uploadFiles],
  );

  async function sendMessage() {
    if (!selected || sendingMsg) return;
    if (stagedAttachments.some((a) => a.uploading)) {
      setError("Vui lòng đợi tệp đính kèm tải lên hoàn tất.");
      return;
    }
    const readyIds = stagedAttachments
      .map((a) => a.attachment_id)
      .filter((id): id is string => Boolean(id));
    if (!replyText.trim() && readyIds.length === 0) return;

    setSendingMsg(true);
    setError(null);
    setNotice(null);
    try {
      await adminFetch(
        `/api/v1/cskh/staff/tickets/${encodeURIComponent(selected.conversation_id)}/messages`,
        {
          method: "POST",
          body: JSON.stringify({
            body_text: replyText.trim(),
            visibility,
            attachment_ids: readyIds,
          }),
        },
      );
      setReplyText("");
      setStagedAttachments([]);
      await Promise.all([
        openTicket(selected.conversation_id, { silent: true }),
        loadTickets(true),
      ]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Gửi phản hồi thất bại.");
    } finally {
      setSendingMsg(false);
    }
  }

  const handleReplyKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void sendMessage();
    }
  };

  async function requestAiDraft() {
    if (!selected || aiSuggestBusy) return;
    setAiSuggestBusy(true);
    setError(null);
    try {
      const res = await adminFetch<{ draft_reply_vi: string }>(
        `/api/v1/cskh/staff/tickets/${encodeURIComponent(selected.conversation_id)}/ai-suggest`,
        { method: "POST" },
      );
      setReplyText(res.draft_reply_vi);
      if (stagedAttachments.length === 0) {
        setVisibility("PUBLIC_THREAD");
      }
      setNotice("Đã soạn gợi ý trả lời AI. Vui lòng kiểm tra trước khi gửi cho khách hàng.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Chưa thể tạo gợi ý AI lúc này.");
    } finally {
      setAiSuggestBusy(false);
    }
  }

  async function updateTicketStatusOrPriority(patch: {
    ticket_status: TicketStatus;
    priority?: TicketPriority;
  }) {
    if (!selected || statusBusy) return;
    setStatusBusy(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await adminFetch<TicketSummary>(
        `/api/v1/cskh/staff/tickets/${encodeURIComponent(selected.conversation_id)}/status`,
        {
          method: "PATCH",
          body: JSON.stringify(patch),
        },
      );
      setSelected((prev) =>
        prev
          ? {
              ...prev,
              ticket_status: updated.ticket_status,
              priority: updated.priority,
            }
          : prev,
      );
      setTickets((prev) =>
        prev.map((row) =>
          row.conversation_id === updated.conversation_id
            ? { ...row, ticket_status: updated.ticket_status, priority: updated.priority }
            : row,
        ),
      );
      setNotice(
        `Đã cập nhật trạng thái thành "${labelOrFallback(TICKET_STATUS_VI, updated.ticket_status)}".`,
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể cập nhật trạng thái phiếu hỗ trợ.");
    } finally {
      setStatusBusy(false);
    }
  }

  async function reassignTicket() {
    if (!selected || assignBusy) return;
    setAssignBusy(true);
    setError(null);
    setNotice(null);
    try {
      await adminFetch(
        `/api/v1/cskh/staff/tickets/${encodeURIComponent(selected.conversation_id)}/assign`,
        {
          method: "POST",
          body: JSON.stringify({ location_id: reassignLocId }),
        },
      );
      setNotice("Đã cập nhật chi nhánh phụ trách hội thoại.");
      await Promise.all([
        openTicket(selected.conversation_id, { silent: true }),
        loadTickets(true),
      ]);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể chuyển chi nhánh phụ trách.");
    } finally {
      setAssignBusy(false);
    }
  }

  async function updateReview(
    reviewId: string,
    patch: { moderation_status?: string; store_reply_text?: string },
  ) {
    setError(null);
    try {
      await adminFetch(`/api/v1/commerce/admin/reviews/${encodeURIComponent(reviewId)}`, {
        method: "PATCH",
        body: JSON.stringify(patch),
      });
      setNotice("Đã cập nhật đánh giá.");
      await loadReviews();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể cập nhật đánh giá.");
    }
  }

  const filterCounts = useMemo(() => {
    let unread = 0;
    let open = 0;
    let inProgress = 0;
    let resolved = 0;
    for (const t of tickets) {
      if (t.unread_count > 0) unread += 1;
      if (t.ticket_status === "OPEN") open += 1;
      else if (t.ticket_status === "IN_PROGRESS" || t.ticket_status === "WAITING_CUSTOMER") {
        inProgress += 1;
      } else if (t.ticket_status === "RESOLVED") resolved += 1;
    }
    return { all: tickets.length, unread, open, inProgress, resolved };
  }, [tickets]);

  const filteredTickets = useMemo(() => {
    const q = searchQuery.trim().toLowerCase();
    const qDigits = q.replace(/\D/g, "");
    return tickets.filter((t) => {
      if (statusFilter === "UNREAD" && t.unread_count <= 0) return false;
      if (statusFilter === "OPEN" && t.ticket_status !== "OPEN") return false;
      if (
        statusFilter === "IN_PROGRESS" &&
        t.ticket_status !== "IN_PROGRESS" &&
        t.ticket_status !== "WAITING_CUSTOMER"
      ) {
        return false;
      }
      if (statusFilter === "RESOLVED" && t.ticket_status !== "RESOLVED") return false;

      if (!q) return true;
      const haystack = [
        t.subject,
        t.customer_display_name ?? "",
        t.customer_phone ?? "",
        t.contact_phone ?? "",
        t.customer_email ?? "",
        t.order_code ?? "",
        t.location_name ?? "",
      ]
        .join(" ")
        .toLowerCase();
      if (haystack.includes(q)) return true;
      if (qDigits.length >= 3) {
        const phoneDigits = `${t.customer_phone ?? ""}${t.contact_phone ?? ""}`.replace(/\D/g, "");
        if (phoneDigits.includes(qDigits)) return true;
      }
      return false;
    });
  }, [tickets, searchQuery, statusFilter]);

  if (subView === "reviews") {
    return (
      <div className="space-y-6">
        {error ? (
          <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">
            {error}
          </div>
        ) : null}
        {notice ? (
          <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">
            {notice}
          </div>
        ) : null}

        {funnel ? (
          <div className="grid gap-4 sm:grid-cols-4">
            <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
              <p className="text-xs text-[#475569]">Lượt xem sản phẩm</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">
                {funnel.funnel_counts.PRODUCT_VIEW ?? 0}
              </p>
            </div>
            <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
              <p className="text-xs text-[#475569]">Thêm vào giỏ hàng</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">
                {funnel.funnel_counts.ADD_TO_CART ?? 0}
              </p>
            </div>
            <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
              <p className="text-xs text-[#475569]">Đơn hoàn tất</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">
                {funnel.completed_orders}
              </p>
            </div>
            <div className="rounded-2xl border border-[#E3EDE7] bg-white p-4">
              <p className="text-xs text-[#475569]">Tỷ lệ đúng hẹn</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">
                {funnel.on_time_rate_pct !== null ? `${funnel.on_time_rate_pct}%` : "Chưa có dữ liệu"}
              </p>
            </div>
          </div>
        ) : null}

        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <h2 className="flex items-center gap-2 text-base font-semibold text-[#0E2419]">
              <MessageSquareHeart className="h-4 w-4 text-[#15803D]" />
              Phiếu đánh giá chất lượng dịch vụ đơn hàng
            </h2>
            {serviceSummary ? (
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded-full border border-[#E3EDE7] bg-[#F7FAF8] px-2.5 py-1 font-semibold tabular-nums text-[#0E2419]">
                  {serviceSummary.total_count} phiếu ({serviceSummary.replied_count} đã phản hồi)
                </span>
                {serviceSummary.avg_overall_rating !== null ? (
                  <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-1 font-semibold tabular-nums text-amber-900">
                    Dịch vụ: {serviceSummary.avg_overall_rating}/5
                  </span>
                ) : null}
                {serviceSummary.avg_packaging_rating !== null ? (
                  <span className="rounded-full border border-[#B7E4C7] bg-[#E9F7EE] px-2.5 py-1 font-semibold tabular-nums text-[#0B5329]">
                    Đóng gói: {serviceSummary.avg_packaging_rating}/5
                  </span>
                ) : null}
                {serviceSummary.avg_delivery_speed_rating !== null ? (
                  <span className="rounded-full border border-blue-200 bg-blue-50 px-2.5 py-1 font-semibold tabular-nums text-blue-900">
                    Giao hàng: {serviceSummary.avg_delivery_speed_rating}/5
                  </span>
                ) : null}
              </div>
            ) : null}
          </div>
          {serviceReviews.length === 0 ? (
            <p className="mt-3 text-sm text-[#475569]">
              Chưa có phiếu đánh giá dịch vụ sau nhận hàng nào trong phạm vi.
            </p>
          ) : (
            <div className="mt-4 space-y-3" data-testid="admin-service-reviews-list">
              {serviceReviews.map((sr) => (
                <OrderServiceReviewCard
                  key={sr.review_id}
                  review={sr}
                  showOrderMeta
                  canReply={canReplyServiceReview}
                  onReplied={() => {
                    setNotice("Đã gửi phản hồi phiếu đánh giá dịch vụ cho khách hàng.");
                    void loadReviews();
                  }}
                />
              ))}
            </div>
          )}
        </div>

        <div className="rounded-2xl border border-[#E3EDE7] bg-white p-5">
          <h2 className="flex items-center gap-2 text-base font-semibold">
            <Star className="h-4 w-4 text-amber-500" />
            Đánh giá sản phẩm đã xác thực sau mua hàng
          </h2>
          {reviews.length === 0 ? (
            <p className="mt-3 text-sm text-[#475569]">Chưa có đánh giá nào từ khách hàng.</p>
          ) : (
            <div className="mt-4 space-y-3">
              {reviews.map((r) => (
                <div key={r.review_id} className="rounded-xl border border-[#E3EDE7] p-4 text-sm">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="font-semibold">
                        {r.product_name} · {r.rating}/5 sao
                      </p>
                      <p className="text-xs text-[#64748B]">
                        Đơn {r.order_code} ·{" "}
                        {labelOrFallback(REVIEW_STATUS_VI, r.moderation_status)} ·{" "}
                        {formatDateTimeVi(r.created_at)}
                      </p>
                    </div>
                    <div className="flex flex-wrap gap-2 text-xs">
                      <button
                        type="button"
                        onClick={() => {
                          const rep = window.prompt(
                            "Nội dung phản hồi khách hàng:",
                            r.store_reply_text ?? "",
                          );
                          if (rep !== null && rep.trim()) {
                            void updateReview(r.review_id, { store_reply_text: rep.trim() });
                          }
                        }}
                        className="rounded-lg border border-[#CBD5E1] px-2.5 py-1 hover:bg-[#F1F5F9]"
                      >
                        Phản hồi
                      </button>
                      {canChain ? (
                        <button
                          type="button"
                          onClick={() =>
                            void updateReview(r.review_id, {
                              moderation_status:
                                r.moderation_status === "PUBLISHED" ? "HIDDEN_SPAM" : "PUBLISHED",
                            })
                          }
                          className="rounded-lg border border-[#CBD5E1] px-2.5 py-1 hover:bg-[#F1F5F9]"
                        >
                          {r.moderation_status === "PUBLISHED" ? "Ẩn vi phạm" : "Hiện lại"}
                        </button>
                      ) : null}
                    </div>
                  </div>
                  <p className="mt-2 text-[#44403C]">{r.comment_text}</p>
                  {r.store_reply_text ? (
                    <p className="mt-2 rounded-lg bg-[#E9F7EE] px-3 py-2 text-xs text-[#0B5329]">
                      <strong>Phản hồi cửa hàng:</strong> {r.store_reply_text}
                    </p>
                  ) : null}
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    );
  }

  const dossier = selected?.customer_contact ?? null;
  const primaryPhone = dossier?.primary_phone ?? selected?.customer_phone ?? selected?.contact_phone ?? null;
  const zaloDigits = dossier?.primary_phone_zalo_digits ?? (primaryPhone ? primaryPhone.replace(/\D/g, "") : null);
  const showAltAccountPhone =
    Boolean(dossier?.ticket_contact_phone) &&
    Boolean(dossier?.account_phone) &&
    dossier?.ticket_contact_phone !== dossier?.account_phone;

  return (
    <div className="space-y-4">
      {error ? (
        <div
          role="alert"
          className="flex items-start justify-between gap-2 rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          <span>{error}</span>
          <button
            type="button"
            onClick={() => setError(null)}
            aria-label="Đóng thông báo lỗi"
            className="shrink-0 cursor-pointer rounded p-0.5 hover:bg-red-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ) : null}

      {notice ? (
        <div
          role="status"
          className="flex items-start justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800"
        >
          <span>{notice}</span>
          <button
            type="button"
            onClick={() => setNotice(null)}
            aria-label="Đóng thông báo"
            className="shrink-0 cursor-pointer rounded p-0.5 hover:bg-emerald-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
      ) : null}

      {/* Enterprise 3-Zone CSKH Helpdesk (2-Step Master -> Detail on Mobile & iPad <1280px) */}
      <div className="grid gap-4 xl:grid-cols-12 xl:items-start">
        {/* ZONE 1: Ticket Inbox & Search/Filters */}
        <section
          className={`overflow-hidden rounded-2xl border border-[#DCECE2] bg-white shadow-2xs xl:col-span-3 ${
            mobileThreadOpen ? "hidden xl:block" : "block"
          }`}
        >
          <div className="border-b border-[#E3EDE7] bg-[#F7FAF8] p-3.5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="flex items-center gap-2 text-sm font-bold text-[#0E2419]">
                <MessageSquare className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
                <span>Hộp thư CSKH</span>
              </h2>
              <span className="rounded-full bg-[#E9F7EE] px-2 py-0.5 text-[11px] font-bold tabular-nums text-[#0B5329]">
                {tickets.length}
              </span>
            </div>
            <p className="mt-0.5 text-[11px] text-[#5D7367]">
              Tách biệt hoàn toàn với trao đổi nội bộ nhân viên.
            </p>

            {/* Instant Search */}
            <div className="relative mt-2.5">
              <Search
                className="pointer-events-none absolute top-1/2 left-3 h-3.5 w-3.5 -translate-y-1/2 text-[#64748B]"
                aria-hidden="true"
              />
              <input
                type="search"
                data-testid="admin-cskh-search-input"
                value={searchQuery}
                onChange={(e) => setSearchQuery(e.target.value)}
                placeholder="Tìm tên khách, SĐT, mã đơn…"
                className="h-10 w-full rounded-xl border border-[#CBD5E1] bg-white pr-3 pl-8 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:h-9 sm:text-xs"
              />
            </div>

            {/* Filter Chips */}
            <div className="mt-2.5 flex flex-wrap gap-1">
              {(
                [
                  ["ALL", "Tất cả", filterCounts.all],
                  ["UNREAD", "Chưa đọc", filterCounts.unread],
                  ["OPEN", "Mới mở", filterCounts.open],
                  ["IN_PROGRESS", "Đang xử lý", filterCounts.inProgress],
                  ["RESOLVED", "Đã xong", filterCounts.resolved],
                ] as const
              ).map(([key, label, count]) => (
                <button
                  key={key}
                  type="button"
                  onClick={() => setStatusFilter(key)}
                  className={`cursor-pointer rounded-full border px-2 py-0.5 text-[11px] font-semibold tabular-nums transition ${
                    statusFilter === key
                      ? "border-[#15803D] bg-[#15803D] text-white"
                      : "border-[#DCECE2] bg-white text-[#475569] hover:border-[#15803D]/50"
                  }`}
                >
                  {label} ({count})
                </button>
              ))}
            </div>
          </div>

          <div className="max-h-[680px] space-y-2 overflow-y-auto p-3">
            {loadingTickets && tickets.length === 0 ? (
              <div className="flex items-center justify-center gap-2 py-10 text-xs text-[#64748B]">
                <Loader2 className="h-4 w-4 animate-spin text-[#15803D]" />
                <span>Đang tải hộp thư…</span>
              </div>
            ) : filteredTickets.length === 0 ? (
              <p className="py-10 text-center text-xs text-[#64748B]">
                {tickets.length === 0
                  ? "Chưa có yêu cầu hỗ trợ nào trong phạm vi."
                  : "Không tìm thấy yêu cầu phù hợp bộ lọc."}
              </p>
            ) : (
              filteredTickets.map((t) => {
                const isSelected = selected?.conversation_id === t.conversation_id;
                const topicStyle =
                  TOPIC_BADGE_STYLE[t.topic_category] ?? TOPIC_BADGE_STYLE.GENERAL;
                const statusStyle =
                  STATUS_CHIP_STYLE[t.ticket_status] ?? STATUS_CHIP_STYLE.OPEN;
                const rowPhone = t.customer_phone || t.contact_phone;

                return (
                  <button
                    key={t.conversation_id}
                    type="button"
                    data-testid={`cskh-ticket-row-${t.conversation_id}`}
                    onClick={() => {
                      setMobileThreadOpen(true);
                      void openTicket(t.conversation_id);
                    }}
                    className={`w-full cursor-pointer rounded-xl border p-3 text-left text-xs transition ${
                      isSelected
                        ? "border-[#15803D] bg-[#EFF8F2] shadow-2xs ring-1 ring-[#15803D]/25"
                        : "border-[#E3EDE7] bg-white hover:border-[#B7E4C7] hover:bg-[#FAFDFB]"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-1.5">
                      <span className="truncate font-bold text-[#0E2419]">
                        {t.customer_display_name ?? "Khách hàng"}
                      </span>
                      {t.unread_count > 0 ? (
                        <CountBadge
                          count={t.unread_count}
                          label="tin nhắn khách hàng chưa đọc"
                          tone="danger"
                          size="sm"
                          testId={`cskh-ticket-unread-${t.conversation_id}`}
                        />
                      ) : null}
                    </div>

                    {/* Customer Phone prominently right on inbox card */}
                    <p className="mt-1 flex items-center gap-1.5 font-semibold tabular-nums text-[#0B5329]">
                      <Phone className="h-3 w-3 shrink-0 text-[#15803D]" aria-hidden="true" />
                      <span>{rowPhone ? formatPhonePretty(rowPhone) : "Chưa có SĐT"}</span>
                    </p>

                    <p className="mt-1.5 line-clamp-1 font-semibold text-[#1E293B]">
                      {t.subject}
                    </p>

                    <div className="mt-2 flex flex-wrap items-center gap-1">
                      <span
                        className={`inline-flex items-center rounded-full border px-1.5 py-0.5 text-[10px] font-semibold ${topicStyle}`}
                      >
                        {labelOrFallback(TICKET_TOPIC_VI, t.topic_category)}
                      </span>
                      <span
                        className={`inline-flex items-center rounded-full border px-1.5 py-0.5 text-[10px] font-semibold ${statusStyle}`}
                      >
                        {labelOrFallback(TICKET_STATUS_VI, t.ticket_status)}
                      </span>
                      {t.has_attachments ? (
                        <span className="inline-flex items-center gap-0.5 rounded-full border border-[#CBD5E1] bg-[#F8FAFC] px-1.5 py-0.5 text-[10px] font-medium text-[#334155]">
                          <Camera className="h-2.5 w-2.5 text-[#15803D]" aria-hidden="true" />
                          Đính kèm
                        </span>
                      ) : null}
                    </div>

                    <div className="mt-1.5 flex items-center justify-between gap-2 text-[10.5px] text-[#64748B]">
                      <span className="truncate">
                        {t.location_name ?? "Chưa gán chi nhánh"}
                        {t.order_code ? ` · #${t.order_code}` : ""}
                      </span>
                      <span className="shrink-0 tabular-nums">
                        {formatDateTimeVi(t.last_message_at)}
                      </span>
                    </div>
                  </button>
                );
              })
            )}
          </div>
        </section>

        {/* ZONE 2: Conversation Thread, Controls & Multimedia Composer */}
        <section
          className={`${
            mobileThreadOpen ? "flex" : "hidden xl:flex"
          } min-h-[560px] flex-col overflow-hidden rounded-2xl border border-[#DCECE2] bg-white shadow-2xs sm:min-h-[640px] xl:col-span-6`}
        >
          {loadingDetail ? (
            <div className="flex flex-1 items-center justify-center gap-2 p-12 text-sm text-[#64748B]">
              <Loader2 className="h-5 w-5 animate-spin text-[#15803D]" />
              <span>Đang tải hội thoại CSKH…</span>
            </div>
          ) : !selected ? (
            <div className="flex flex-1 flex-col items-center justify-center p-12 text-center text-sm text-[#64748B]">
              <MessageSquare className="h-10 w-10 text-[#94A3B8]" aria-hidden="true" />
              <p className="mt-3 font-semibold text-[#0E2419]">
                Chọn một hội thoại CSKH để xem chi tiết
              </p>
              <p className="mt-1 max-w-sm text-xs">
                Số điện thoại, lịch sử đơn hàng và ảnh minh chứng của khách sẽ hiển thị đầy đủ để bạn hỗ trợ 1 chạm.
              </p>
            </div>
          ) : (
            <>
              {/* Compact Pinned Contact Strip for < xl viewports so Phone & Back-to-Inbox are ALWAYS visible without scrolling */}
              <div
                data-testid="admin-cskh-compact-contact-bar"
                className="space-y-2 border-b border-[#B7E4C7] bg-[#E9F7EE] px-3.5 py-2.5 text-xs xl:hidden"
              >
                <div className="flex items-center justify-between gap-2">
                  <button
                    type="button"
                    data-testid="admin-cskh-back-to-inbox"
                    onClick={() => setMobileThreadOpen(false)}
                    className="inline-flex min-h-[36px] cursor-pointer items-center gap-1.5 rounded-full border border-[#15803D]/30 bg-white px-3 py-1 font-bold text-[#0B5329] active:scale-95"
                  >
                    <ArrowLeft className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                    <span>Hộp thư CSKH ({tickets.length})</span>
                  </button>
                  {primaryPhone ? (
                    <div className="flex items-center gap-1.5">
                      <a
                        href={`tel:${primaryPhone.replace(/\s+/g, "")}`}
                        className="inline-flex min-h-[36px] items-center gap-1 rounded-full bg-[#15803D] px-3 py-1 font-bold text-white hover:bg-[#0B5329]"
                      >
                        <PhoneCall className="h-3.5 w-3.5" />
                        <span>Gọi ngay</span>
                      </a>
                      {zaloDigits ? (
                        <a
                          href={`https://zalo.me/${encodeURIComponent(zaloDigits)}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex min-h-[36px] items-center gap-1 rounded-full border border-sky-300 bg-sky-50 px-3 py-1 font-bold text-sky-900 hover:bg-sky-100"
                        >
                          <span>Zalo</span>
                          <ExternalLink className="h-3 w-3" />
                        </a>
                      ) : null}
                    </div>
                  ) : null}
                </div>
                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#C7E7D2] pt-1.5">
                  <p className="min-w-0 truncate font-bold text-[#0B5329]">
                    {dossier?.full_name ?? selected.customer_display_name ?? "Khách hàng"}
                    {" · "}
                    <span className="tabular-nums text-[#0E2419]">
                      {primaryPhone ? formatPhonePretty(primaryPhone) : "Chưa có SĐT"}
                    </span>
                  </p>
                  {primaryPhone ? (
                    <button
                      type="button"
                      onClick={() => void handleCopy("compact_phone", primaryPhone)}
                      className="inline-flex shrink-0 cursor-pointer items-center gap-1 rounded-lg border border-[#15803D]/30 bg-white px-2 py-0.5 text-[11px] font-semibold text-[#0B5329]"
                    >
                      {copiedField === "compact_phone" ? (
                        <Check className="h-3 w-3" />
                      ) : (
                        <Copy className="h-3 w-3" />
                      )}
                      <span>{copiedField === "compact_phone" ? "Đã chép" : "Chép SĐT"}</span>
                    </button>
                  ) : null}
                </div>
              </div>

              {/* Ticket Header + Quick Status & Branch Controls */}
              <div className="space-y-3 border-b border-[#E3EDE7] bg-[#FAFDFB] p-4">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span
                        className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10.5px] font-bold ${
                          TOPIC_BADGE_STYLE[selected.topic_category] ?? TOPIC_BADGE_STYLE.GENERAL
                        }`}
                      >
                        {labelOrFallback(TICKET_TOPIC_VI, selected.topic_category)}
                      </span>
                      <span
                        className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10.5px] font-semibold ${
                          STATUS_CHIP_STYLE[selected.ticket_status] ?? STATUS_CHIP_STYLE.OPEN
                        }`}
                      >
                        {labelOrFallback(TICKET_STATUS_VI, selected.ticket_status)}
                      </span>
                      {selected.priority !== "NORMAL" ? (
                        <span className="inline-flex items-center rounded-full border border-red-200 bg-red-50 px-2 py-0.5 text-[10.5px] font-bold text-red-700">
                          Ưu tiên: {labelOrFallback(TICKET_PRIORITY_VI, selected.priority)}
                        </span>
                      ) : null}
                    </div>
                    <h3 className="mt-1.5 text-base font-bold text-[#0E2419]">
                      {selected.subject}
                    </h3>
                    <p className="mt-0.5 text-xs text-[#475569]">
                      Chi nhánh:{" "}
                      <strong className="text-[#0E2419]">
                        {selected.location_name ?? "Chưa gán chi nhánh"}
                      </strong>
                      {selected.order_code ? ` · Đơn #${selected.order_code}` : ""}
                    </p>
                  </div>

                  {/* Priority Selector */}
                  <div className="flex items-center gap-1.5 text-xs">
                    <label htmlFor="admin-cskh-priority" className="text-[11px] text-[#64748B]">
                      Ưu tiên:
                    </label>
                    <select
                      id="admin-cskh-priority"
                      disabled={statusBusy}
                      value={selected.priority}
                      onChange={(e) =>
                        void updateTicketStatusOrPriority({
                          ticket_status: selected.ticket_status,
                          priority: e.target.value as TicketPriority,
                        })
                      }
                      className="h-8 rounded-lg border border-[#CBD5E1] bg-white px-2 text-xs font-semibold text-[#0E2419] focus:border-[#15803D] focus:outline-none"
                    >
                      <option value="NORMAL">Thường</option>
                      <option value="HIGH">Cao</option>
                      <option value="URGENT">Khẩn</option>
                    </select>
                  </div>
                </div>

                {/* Quick Status Bar + Branch Reassign Dropdown */}
                <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {(
                      [
                        ["OPEN", "Mới tiếp nhận"],
                        ["IN_PROGRESS", "Đang xử lý"],
                        ["WAITING_CUSTOMER", "Chờ khách phản hồi"],
                        ["RESOLVED", "✓ Đã giải quyết"],
                      ] as const
                    ).map(([st, label]) => {
                      const active = selected.ticket_status === st;
                      return (
                        <button
                          key={st}
                          type="button"
                          disabled={statusBusy || active}
                          data-testid={`admin-cskh-status-${st}`}
                          onClick={() => void updateTicketStatusOrPriority({ ticket_status: st })}
                          className={`cursor-pointer rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition disabled:cursor-default ${
                            active
                              ? "border-[#15803D] bg-[#15803D] text-white"
                              : "border-[#CBD5E1] bg-white text-[#334155] hover:border-[#15803D] hover:bg-[#EFF8F2]"
                          }`}
                        >
                          {label}
                        </button>
                      );
                    })}
                  </div>

                  {canAllCskh ? (
                    <div className="flex items-center gap-1.5 text-xs">
                      <select
                        aria-label="Chọn chi nhánh phụ trách"
                        data-testid="admin-cskh-branch-select"
                        value={reassignLocId}
                        onChange={(e) => setReassignLocId(e.target.value)}
                        className="h-8 max-w-[200px] rounded-lg border border-[#CBD5E1] bg-white px-2 text-xs text-[#0E2419] focus:border-[#15803D] focus:outline-none"
                      >
                        <option value="">Hàng chờ CSKH toàn chuỗi</option>
                        {branches.map((b) => (
                          <option key={b.location_id} value={b.location_id}>
                            {b.location_name}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        disabled={assignBusy}
                        onClick={() => void reassignTicket()}
                        className="inline-flex h-8 cursor-pointer items-center gap-1 rounded-lg border border-[#CBD5E1] bg-white px-2.5 text-xs font-semibold text-[#0E2419] transition hover:border-[#15803D] hover:bg-[#EFF8F2] disabled:opacity-50"
                      >
                        <ArrowRightLeft className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                        <span>Chuyển</span>
                      </button>
                    </div>
                  ) : null}
                </div>
              </div>

              {/* Message Thread */}
              <div className="max-h-[440px] flex-1 space-y-3.5 overflow-y-auto bg-[#FBFDFC] p-4">
                {selected.messages.map((m) => {
                  const isNote = m.visibility === "STAFF_INTERNAL_NOTE";
                  const isStaff = m.sender_type === "STAFF";
                  return (
                    <div
                      key={m.message_id}
                      className={`rounded-2xl p-3.5 text-sm shadow-2xs ${
                        isNote
                          ? "border border-amber-300 bg-amber-50 text-amber-950"
                          : isStaff
                            ? "ml-6 border border-[#B7E4C7] bg-[#E9F7EE] text-[#0B3B20]"
                            : "mr-6 border border-[#E2E8F0] bg-white text-[#0E2419]"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] font-semibold">
                        <span className="inline-flex items-center gap-1.5">
                          {isNote ? (
                            <Lock className="h-3.5 w-3.5 text-amber-700" aria-hidden="true" />
                          ) : null}
                          <span>{m.sender_display_name}</span>
                          {isNote ? (
                            <span className="rounded-full bg-amber-200/80 px-2 py-0.5 text-[10px] font-bold text-amber-950">
                              Ghi chú nội bộ — Khách hàng không nhìn thấy
                            </span>
                          ) : null}
                        </span>
                        <span className="font-normal tabular-nums text-[#64748B]">
                          {formatDateTimeVi(m.created_at)}
                        </span>
                      </div>

                      {m.body_text ? (
                        <p className="mt-1.5 whitespace-pre-wrap leading-relaxed">{m.body_text}</p>
                      ) : null}

                      {m.order_card ? (
                        <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 rounded-xl border border-[#DCECE2] bg-white px-3 py-2 text-xs text-[#0E2419]">
                          <div>
                            <p className="font-bold">
                              Đơn #{m.order_card.order_code} · {m.order_card.location_name}
                            </p>
                            <p className="text-[11px] text-[#64748B]">
                              {labelOrFallback(ORDER_STATUS_VI, m.order_card.order_status)} ·{" "}
                              <strong className="tabular-nums text-[#15803D]">
                                {formatVnd(m.order_card.total_payable_vnd)}
                              </strong>
                            </p>
                          </div>
                          {onJumpToOrder ? (
                            <button
                              type="button"
                              onClick={() => onJumpToOrder(m.order_card!.order_id)}
                              className="cursor-pointer rounded-lg border border-[#C7DDD0] bg-[#F7FAF8] px-2.5 py-1 text-[11px] font-semibold text-[#0B5329] hover:bg-[#E9F7EE]"
                            >
                              Mở đơn hàng →
                            </button>
                          ) : null}
                        </div>
                      ) : null}

                      <CskhAdminAttachmentGallery
                        attachments={m.attachments}
                        onOpenLightbox={(imgs, idx) => setLightbox({ images: imgs, index: idx })}
                      />
                    </div>
                  );
                })}
                <div ref={messagesEndRef} />
              </div>

              {/* Multimedia Reply Composer */}
              <div
                onDragOver={(e) => {
                  e.preventDefault();
                  setComposerDragOver(true);
                }}
                onDragLeave={() => setComposerDragOver(false)}
                onDrop={handleDropFiles}
                className={`space-y-2.5 border-t border-[#E3EDE7] p-4 transition ${
                  composerDragOver
                    ? "bg-[#E9F7EE]"
                    : visibility === "STAFF_INTERNAL_NOTE"
                      ? "bg-amber-50/40"
                      : "bg-white"
                }`}
              >
                {/* Mode Toggle & AI Draft */}
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="inline-flex rounded-xl border border-[#CBD5E1] bg-[#F8FAFC] p-0.5">
                    <button
                      type="button"
                      disabled={stagedAttachments.length > 0 && visibility !== "PUBLIC_THREAD"}
                      onClick={() => setVisibility("PUBLIC_THREAD")}
                      className={`cursor-pointer rounded-lg px-2.5 py-1 font-semibold transition disabled:opacity-50 ${
                        visibility === "PUBLIC_THREAD"
                          ? "bg-[#15803D] text-white"
                          : "text-[#475569] hover:text-[#0E2419]"
                      }`}
                    >
                      Phản hồi gửi khách hàng
                    </button>
                    <button
                      type="button"
                      disabled={stagedAttachments.length > 0 && visibility !== "STAFF_INTERNAL_NOTE"}
                      onClick={() => setVisibility("STAFF_INTERNAL_NOTE")}
                      className={`inline-flex cursor-pointer items-center gap-1 rounded-lg px-2.5 py-1 font-semibold transition disabled:opacity-50 ${
                        visibility === "STAFF_INTERNAL_NOTE"
                          ? "bg-amber-600 text-white"
                          : "text-amber-800 hover:bg-amber-50"
                      }`}
                    >
                      <Lock className="h-3 w-3" aria-hidden="true" />
                      <span>Ghi chú nội bộ</span>
                    </button>
                  </div>

                  <button
                    type="button"
                    disabled={aiSuggestBusy}
                    onClick={() => void requestAiDraft()}
                    className="inline-flex cursor-pointer items-center gap-1 rounded-lg border border-[#B7E4C7] bg-[#E9F7EE] px-2.5 py-1 font-semibold text-[#0B5329] transition hover:bg-[#DCFCE7] disabled:opacity-50"
                  >
                    {aiSuggestBusy ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                    ) : (
                      <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
                    )}
                    <span>Gợi ý câu trả lời AI</span>
                  </button>
                </div>

                {visibility === "STAFF_INTERNAL_NOTE" ? (
                  <p className="flex items-center gap-1.5 rounded-lg border border-amber-200 bg-amber-50 px-2.5 py-1.5 text-[11px] font-semibold text-amber-900">
                    <Lock className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    Chế độ bảo mật: Ghi chú &amp; tệp đính kèm này chỉ nhân viên nội bộ nhìn thấy, khách hàng không bao giờ thấy.
                  </p>
                ) : (
                  <div className="flex flex-wrap gap-1.5">
                    {QUICK_REPLY_TEMPLATES.map((tpl) => (
                      <button
                        key={tpl.label}
                        type="button"
                        onClick={() => setReplyText(tpl.text)}
                        className="cursor-pointer rounded-full border border-[#DCECE2] bg-[#F7FAF8] px-2.5 py-1 text-[11px] font-medium text-[#284235] transition hover:border-[#15803D] hover:bg-[#E9F7EE]"
                      >
                        {tpl.label}
                      </button>
                    ))}
                  </div>
                )}

                <CskhAdminStagedStrip
                  items={stagedAttachments}
                  onRemove={(entry) => void removeStagedAttachment(entry)}
                  onPreviewImage={(imgs, idx) => setLightbox({ images: imgs, index: idx })}
                />

                <textarea
                  rows={3}
                  maxLength={3000}
                  data-testid="admin-cskh-reply-textarea"
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  onKeyDown={handleReplyKeyDown}
                  onPaste={handlePasteImages}
                  placeholder={
                    visibility === "STAFF_INTERNAL_NOTE"
                      ? "Ghi chú riêng giữa nhân viên… (Enter để lưu, Shift+Enter xuống dòng, Ctrl+V dán ảnh)"
                      : "Nhập phản hồi gửi khách hàng… (Enter để gửi, Shift+Enter xuống dòng, Ctrl+V dán ảnh)"
                  }
                  className="w-full rounded-xl border border-[#CBD5E1] bg-white px-3 py-2 text-base text-[#0E2419] focus:border-[#15803D] focus:outline-none sm:text-sm"
                />

                <div className="flex flex-wrap items-center justify-between gap-2">
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#CBD5E1] bg-white px-3 py-1.5 text-xs font-semibold text-[#0E2419] hover:border-[#15803D] hover:bg-[#F7FAF8]">
                    <Paperclip className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                    <span>
                      Đính kèm ảnh/PDF ({stagedAttachments.length}/{MAX_FILES_PER_MESSAGE})
                    </span>
                    <input
                      type="file"
                      multiple
                      accept="image/jpeg,image/png,image/webp,application/pdf"
                      className="hidden"
                      data-testid="admin-cskh-file-input"
                      onChange={(e) => {
                        if (e.target.files) void uploadFiles(e.target.files);
                        e.target.value = "";
                      }}
                    />
                  </label>

                  <button
                    type="button"
                    disabled={
                      sendingMsg ||
                      stagedAttachments.some((a) => a.uploading) ||
                      (!replyText.trim() && stagedAttachments.every((a) => !a.attachment_id))
                    }
                    onClick={() => void sendMessage()}
                    data-testid="admin-cskh-send-btn"
                    className={`inline-flex min-h-[38px] cursor-pointer items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-semibold text-white transition disabled:cursor-not-allowed disabled:opacity-55 ${
                      visibility === "STAFF_INTERNAL_NOTE"
                        ? "bg-amber-700 hover:bg-amber-800"
                        : "bg-[#15803D] hover:bg-[#0B5329]"
                    }`}
                  >
                    {sendingMsg ? (
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    ) : (
                      <Send className="h-4 w-4" aria-hidden="true" />
                    )}
                    <span>
                      {visibility === "STAFF_INTERNAL_NOTE"
                        ? "Lưu ghi chú nội bộ"
                        : "Gửi khách hàng"}
                    </span>
                  </button>
                </div>
              </div>
            </>
          )}
        </section>

        {/* ZONE 3: Customer Contact Dossier & Order History */}
        <aside
          data-testid="admin-cskh-contact-dossier"
          className={`space-y-4 rounded-2xl border border-[#DCECE2] bg-white p-4 shadow-2xs xl:col-span-3 ${
            mobileThreadOpen ? "block" : "hidden xl:block"
          }`}
        >
          <div className="flex items-center gap-2 border-b border-[#E3EDE7] pb-3">
            <User className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
            <h2 className="text-sm font-bold text-[#0E2419]">Hồ sơ liên lạc khách hàng</h2>
          </div>

          {!selected || !dossier ? (
            <div className="py-12 text-center text-xs text-[#64748B]">
              Chọn một yêu cầu hỗ trợ để hiển thị số điện thoại, email, địa chỉ và lịch sử mua hàng của khách.
            </div>
          ) : (
            <div className="space-y-4">
              {/* Customer Identity Header */}
              <div className="flex items-start gap-3">
                <span className="flex h-11 w-11 shrink-0 items-center justify-center rounded-2xl bg-[#15803D] text-sm font-extrabold text-white">
                  {getInitials(dossier.full_name)}
                </span>
                <div className="min-w-0">
                  <p className="truncate text-sm font-bold text-[#0E2419]">
                    {dossier.full_name}
                  </p>
                  <p className="mt-0.5 text-[11px] text-[#64748B]">
                    Thành viên từ {formatDateTimeVi(dossier.member_since).split(" ")[0]}
                  </p>
                  <span className="mt-1.5 inline-flex items-center rounded-full border border-[#B7E4C7] bg-[#E9F7EE] px-2 py-0.5 text-[10.5px] font-semibold text-[#0B5329]">
                    {dossier.preferred_contact_label_vi}
                  </span>
                </div>
              </div>

              {/* Prominent Primary Phone Box */}
              <div
                data-testid="admin-cskh-primary-phone-box"
                className="rounded-2xl border border-[#B7E4C7] bg-[#EFF8F2] p-3.5"
              >
                <p className="text-[11px] font-bold tracking-wide text-[#0B5329] uppercase">
                  Số điện thoại liên hệ
                </p>
                {primaryPhone ? (
                  <>
                    <p
                      data-testid="admin-cskh-primary-phone-value"
                      className="mt-1 text-base font-bold tabular-nums text-[#0E2419]"
                    >
                      {formatPhonePretty(primaryPhone)}
                    </p>
                    {dossier.phone_source_label_vi ? (
                      <p className="mt-0.5 text-[11px] text-[#3E5649]">
                        {dossier.phone_source_label_vi}
                      </p>
                    ) : null}

                    {/* 3 One-Tap Contact Actions */}
                    <div className="mt-3 grid grid-cols-3 gap-1.5 text-[11px] font-semibold">
                      <button
                        type="button"
                        data-testid="admin-cskh-copy-phone-btn"
                        onClick={() => void handleCopy("primary_phone", primaryPhone)}
                        className="inline-flex min-h-[34px] cursor-pointer items-center justify-center gap-1 rounded-xl border border-[#15803D]/30 bg-white px-2 py-1.5 text-[#0B5329] transition hover:bg-[#F7FAF8]"
                      >
                        {copiedField === "primary_phone" ? (
                          <>
                            <Check className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                            <span>Đã chép</span>
                          </>
                        ) : (
                          <>
                            <Copy className="h-3.5 w-3.5" aria-hidden="true" />
                            <span>Sao chép</span>
                          </>
                        )}
                      </button>

                      <a
                        href={`tel:${primaryPhone.replace(/\s+/g, "")}`}
                        data-testid="admin-cskh-call-phone-link"
                        className="inline-flex min-h-[34px] items-center justify-center gap-1 rounded-xl bg-[#15803D] px-2 py-1.5 text-white transition hover:bg-[#0B5329]"
                      >
                        <PhoneCall className="h-3.5 w-3.5" aria-hidden="true" />
                        <span>Gọi điện</span>
                      </a>

                      {zaloDigits ? (
                        <a
                          href={`https://zalo.me/${encodeURIComponent(zaloDigits)}`}
                          target="_blank"
                          rel="noopener noreferrer"
                          data-testid="admin-cskh-zalo-link"
                          className="inline-flex min-h-[34px] items-center justify-center gap-1 rounded-xl border border-sky-300 bg-sky-50 px-2 py-1.5 text-sky-900 transition hover:bg-sky-100"
                        >
                          <span>Nhắn Zalo</span>
                          <ExternalLink className="h-3 w-3" aria-hidden="true" />
                        </a>
                      ) : null}
                    </div>

                    {showAltAccountPhone && dossier.account_phone ? (
                      <div className="mt-2.5 flex items-center justify-between gap-2 border-t border-[#C7DDD0] pt-2 text-[11px] text-[#3E5649]">
                        <span className="tabular-nums">
                          SĐT tài khoản gốc:{" "}
                          <strong className="text-[#0E2419]">
                            {formatPhonePretty(dossier.account_phone)}
                          </strong>
                        </span>
                        <button
                          type="button"
                          onClick={() => void handleCopy("alt_phone", dossier.account_phone!)}
                          className="shrink-0 cursor-pointer font-semibold text-[#15803D] hover:underline"
                        >
                          {copiedField === "alt_phone" ? "Đã chép" : "Chép"}
                        </button>
                      </div>
                    ) : null}
                  </>
                ) : (
                  <p className="mt-1 text-xs leading-relaxed text-[#3E5649]">
                    Khách chưa cập nhật SĐT — liên hệ qua Email hoặc nhắn trực tiếp tại đây.
                  </p>
                )}
              </div>

              {/* Email & Address */}
              <div className="space-y-2.5 rounded-xl border border-[#E3EDE7] bg-[#FAFDFB] p-3 text-xs">
                <div>
                  <p className="flex items-center gap-1.5 text-[11px] font-semibold text-[#5D7367]">
                    <Mail className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                    <span>Email liên hệ</span>
                  </p>
                  <p className="mt-0.5 break-all font-semibold text-[#0E2419]">
                    {dossier.email}
                  </p>
                  <div className="mt-1.5 flex items-center gap-2 text-[11px] font-semibold">
                    <button
                      type="button"
                      onClick={() => void handleCopy("email", dossier.email)}
                      className="cursor-pointer text-[#15803D] hover:underline"
                    >
                      {copiedField === "email" ? "✓ Đã sao chép Email" : "Sao chép Email"}
                    </button>
                    <span className="text-[#CBD5E1]">·</span>
                    <a
                      href={`mailto:${encodeURIComponent(dossier.email)}`}
                      className="text-[#0B5329] hover:underline"
                    >
                      Gửi Email
                    </a>
                  </div>
                </div>

                <div className="border-t border-[#E3EDE7] pt-2.5">
                  <p className="flex items-center gap-1.5 text-[11px] font-semibold text-[#5D7367]">
                    <MapPin className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                    <span>Địa chỉ giao hàng mặc định / gần nhất</span>
                  </p>
                  <p className="mt-0.5 leading-relaxed text-[#0E2419]">
                    {dossier.default_address_summary ?? "Chưa lưu địa chỉ giao hàng."}
                  </p>
                </div>
              </div>

              {/* Order History Summary */}
              <div className="space-y-2.5 border-t border-[#E3EDE7] pt-3">
                <p className="flex items-center gap-1.5 text-xs font-bold text-[#0E2419]">
                  <ShoppingBag className="h-3.5 w-3.5 text-[#15803D]" aria-hidden="true" />
                  <span>Lịch sử mua hàng</span>
                </p>

                <div className="grid grid-cols-2 gap-2">
                  <div className="rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] p-2.5">
                    <p className="text-[10.5px] text-[#5D7367]">Hoàn tất / Tổng đơn</p>
                    <p className="mt-0.5 text-sm font-bold tabular-nums text-[#0E2419]">
                      {dossier.completed_orders_count} / {dossier.total_orders_count}
                    </p>
                  </div>
                  <div className="rounded-xl border border-[#E3EDE7] bg-[#F7FAF8] p-2.5">
                    <p className="text-[10.5px] text-[#5D7367]">Tổng giá trị đã mua</p>
                    <p className="mt-0.5 text-sm font-bold tabular-nums text-[#15803D]">
                      {formatVnd(dossier.total_spent_vnd)}
                    </p>
                  </div>
                </div>

                {dossier.recent_orders.length === 0 ? (
                  <p className="rounded-xl border border-dashed border-[#DCECE2] p-3 text-center text-[11px] text-[#64748B]">
                    Khách chưa phát sinh đơn hàng trực tuyến nào.
                  </p>
                ) : (
                  <div className="space-y-2">
                    <p className="text-[11px] font-semibold text-[#5D7367]">
                      Đơn hàng gần nhất
                    </p>
                    {dossier.recent_orders.map((ord) => (
                      <button
                        key={ord.order_id}
                        type="button"
                        onClick={() => onJumpToOrder?.(ord.order_id)}
                        className="w-full cursor-pointer rounded-xl border border-[#E3EDE7] bg-white p-2.5 text-left text-xs transition hover:border-[#15803D] hover:bg-[#EFF8F2]"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-mono font-bold text-[#0E2419]">
                            #{ord.order_code}
                          </span>
                          <span className="font-bold tabular-nums text-[#15803D]">
                            {formatVnd(ord.total_payable_vnd)}
                          </span>
                        </div>
                        <p className="mt-0.5 flex items-center gap-1 truncate text-[11px] text-[#5D7367]">
                          <Store className="h-3 w-3 shrink-0" aria-hidden="true" />
                          <span className="truncate">{ord.location_name}</span>
                        </p>
                        <p className="mt-1 flex items-center justify-between text-[10.5px]">
                          <span className="inline-flex items-center gap-1 font-medium text-[#0B5329]">
                            <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                            {labelOrFallback(ORDER_STATUS_VI, ord.order_status)}
                          </span>
                          <span className="font-semibold text-[#15803D]">Xem đơn →</span>
                        </p>
                      </button>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </aside>
      </div>

      {lightbox ? (
        <CskhAdminLightbox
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
