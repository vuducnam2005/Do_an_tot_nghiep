"use client";

import { useCallback, useEffect, useState } from "react";
import { MessageSquare, Send, Sparkles, Star, Paperclip, ArrowRightLeft } from "lucide-react";
import { adminFetch, type AdminOverviewData } from "./api";
import {
  REVIEW_STATUS_VI,
  TICKET_STATUS_VI,
  formatDateTimeVi,
  formatVnd,
  labelOrFallback,
} from "./labels";

interface TicketSummary {
  conversation_id: string;
  subject: string;
  ticket_status: string;
  location_id: string | null;
  location_name: string | null;
  order_code: string | null;
  customer_display_name: string | null;
  unread_count: number;
  last_message_preview: string | null;
  last_message_at: string;
}

interface TicketDetail extends TicketSummary {
  messages: {
    message_id: string;
    sender_type: string;
    sender_display_name: string;
    visibility: "PUBLIC_THREAD" | "STAFF_INTERNAL_NOTE";
    body_text: string;
    order_card: { order_code: string; location_name: string; order_status: string; total_payable_vnd: number } | null;
    attachments: { attachment_id: string; original_filename: string; has_thumbnail: boolean; visibility: string }[];
    created_at: string;
  }[];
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

export function CskhReviewsPanel({
  overview,
  subView,
}: {
  overview: AdminOverviewData;
  subView: "cskh" | "reviews";
}) {
  const canChain = overview.capabilities.can_manage_chain;
  const canAllCskh = overview.capabilities.can_cskh_manage_all;

  const [tickets, setTickets] = useState<TicketSummary[]>([]);
  const [selected, setSelected] = useState<TicketDetail | null>(null);
  const [replyText, setReplyText] = useState("");
  const [visibility, setVisibility] = useState<"PUBLIC_THREAD" | "STAFF_INTERNAL_NOTE">("PUBLIC_THREAD");
  const [pendingAttIds, setPendingAttIds] = useState<string[]>([]);
  const [reassignLocId, setReassignLocId] = useState("");
  const [reviews, setReviews] = useState<ReviewRow[]>([]);
  const [funnel, setFunnel] = useState<FunnelData | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const loadTickets = useCallback(async () => {
    try {
      const list = await adminFetch<TicketSummary[]>("/api/v1/cskh/staff/tickets");
      setTickets(list);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải hộp thư CSKH.");
    }
  }, []);

  const openTicket = useCallback(async (convId: string) => {
    setError(null);
    try {
      const detail = await adminFetch<TicketDetail>(`/api/v1/cskh/staff/tickets/${encodeURIComponent(convId)}`);
      setSelected(detail);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể mở hội thoại này.");
    }
  }, []);

  const loadReviews = useCallback(async () => {
    try {
      const [rev, fn] = await Promise.all([
        adminFetch<ReviewRow[]>("/api/v1/commerce/admin/reviews"),
        adminFetch<FunnelData>("/api/v1/commerce/admin/analytics/funnel"),
      ]);
      setReviews(rev);
      setFunnel(fn);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải đánh giá và thống kê phễu.");
    }
  }, []);

  useEffect(() => {
    let active = true;
    if (subView === "cskh") {
      adminFetch<TicketSummary[]>("/api/v1/cskh/staff/tickets")
        .then((list) => {
          if (active) setTickets(list);
        })
        .catch((e) => {
          if (active) setError(e instanceof Error ? e.message : "Không thể tải hộp thư CSKH.");
        });
    } else {
      Promise.all([
        adminFetch<ReviewRow[]>("/api/v1/commerce/admin/reviews"),
        adminFetch<FunnelData>("/api/v1/commerce/admin/analytics/funnel"),
      ])
        .then(([rev, fn]) => {
          if (!active) return;
          setReviews(rev);
          setFunnel(fn);
        })
        .catch((e) => {
          if (active) setError(e instanceof Error ? e.message : "Không thể tải đánh giá và thống kê phễu.");
        });
    }
    return () => {
      active = false;
    };
  }, [subView]);

  async function sendMessage() {
    if (!selected || (!replyText.trim() && pendingAttIds.length === 0)) return;
    setError(null);
    try {
      await adminFetch(`/api/v1/cskh/staff/tickets/${encodeURIComponent(selected.conversation_id)}/messages`, {
        method: "POST",
        body: JSON.stringify({
          body_text: replyText.trim(),
          visibility,
          attachment_ids: pendingAttIds,
        }),
      });
      setReplyText("");
      setPendingAttIds([]);
      await openTicket(selected.conversation_id);
      await loadTickets();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Gửi phản hồi thất bại.");
    }
  }

  async function uploadAttachment(file: File) {
    if (!selected) return;
    const fd = new FormData();
    fd.append("conversation_id", selected.conversation_id);
    fd.append("visibility", visibility);
    fd.append("file", file);
    try {
      const att = await adminFetch<{ attachment_id: string }>("/api/v1/cskh/staff/attachments", {
        method: "POST",
        body: fd,
      });
      setPendingAttIds((prev) => [...prev, att.attachment_id]);
      setNotice("Đã đính kèm tệp, sẵn sàng gửi.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể tải tệp đính kèm.");
    }
  }

  async function requestAiDraft() {
    if (!selected) return;
    try {
      const res = await adminFetch<{ draft_reply_vi: string }>(
        `/api/v1/cskh/staff/tickets/${encodeURIComponent(selected.conversation_id)}/ai-suggest`,
        { method: "POST" },
      );
      setReplyText(res.draft_reply_vi);
      setVisibility("PUBLIC_THREAD");
      setNotice("Đã soạn gợi ý trả lời. Vui lòng kiểm tra trước khi gửi.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Chưa thể tạo gợi ý AI lúc này.");
    }
  }

  async function reassignTicket() {
    if (!selected) return;
    setError(null);
    try {
      await adminFetch(`/api/v1/cskh/staff/tickets/${encodeURIComponent(selected.conversation_id)}/assign`, {
        method: "POST",
        body: JSON.stringify({ location_id: reassignLocId.trim() }),
      });
      setNotice("Đã chuyển chi nhánh phụ trách hội thoại.");
      setReassignLocId("");
      await openTicket(selected.conversation_id);
      await loadTickets();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể chuyển chi nhánh.");
    }
  }

  async function updateReview(reviewId: string, patch: { moderation_status?: string; store_reply_text?: string }) {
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

  if (subView === "reviews") {
    return (
      <div className="space-y-6">
        {error ? <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div> : null}
        {notice ? <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div> : null}

        {funnel ? (
          <div className="grid gap-4 sm:grid-cols-4">
            <div className="rounded-2xl border border-[#E7E5E4] bg-white p-4">
              <p className="text-xs text-[#57534E]">Lượt xem sản phẩm</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">{funnel.funnel_counts.PRODUCT_VIEW ?? 0}</p>
            </div>
            <div className="rounded-2xl border border-[#E7E5E4] bg-white p-4">
              <p className="text-xs text-[#57534E]">Thêm vào giỏ hàng</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">{funnel.funnel_counts.ADD_TO_CART ?? 0}</p>
            </div>
            <div className="rounded-2xl border border-[#E7E5E4] bg-white p-4">
              <p className="text-xs text-[#57534E]">Đơn hoàn tất</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">{funnel.completed_orders}</p>
            </div>
            <div className="rounded-2xl border border-[#E7E5E4] bg-white p-4">
              <p className="text-xs text-[#57534E]">Tỷ lệ đúng hẹn</p>
              <p className="mt-1 text-2xl font-semibold tabular-nums">
                {funnel.on_time_rate_pct !== null ? `${funnel.on_time_rate_pct}%` : "Chưa có dữ liệu"}
              </p>
            </div>
          </div>
        ) : null}

        <div className="rounded-2xl border border-[#E7E5E4] bg-white p-5">
          <h2 className="flex items-center gap-2 text-base font-semibold">
            <Star className="h-4 w-4 text-amber-500" />
            Đánh giá đã xác thực sau mua hàng
          </h2>
          {reviews.length === 0 ? (
            <p className="mt-3 text-sm text-[#57534E]">Chưa có đánh giá nào từ khách hàng.</p>
          ) : (
            <div className="mt-4 space-y-3">
              {reviews.map((r) => (
                <div key={r.review_id} className="rounded-xl border border-[#E7E5E4] p-4 text-sm">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <p className="font-semibold">{r.product_name} · {r.rating}/5 sao</p>
                      <p className="text-xs text-[#78716C]">Đơn {r.order_code} · {labelOrFallback(REVIEW_STATUS_VI, r.moderation_status)} · {formatDateTimeVi(r.created_at)}</p>
                    </div>
                    <div className="flex flex-wrap gap-2 text-xs">
                      <button
                        type="button"
                        onClick={() => {
                          const rep = window.prompt("Nội dung phản hồi khách hàng:", r.store_reply_text ?? "");
                          if (rep !== null && rep.trim()) void updateReview(r.review_id, { store_reply_text: rep.trim() });
                        }}
                        className="rounded-lg border border-[#D6D3D1] px-2.5 py-1 hover:bg-[#F5F5F4]"
                      >
                        Phản hồi
                      </button>
                      {canChain ? (
                        <button
                          type="button"
                          onClick={() =>
                            void updateReview(r.review_id, {
                              moderation_status: r.moderation_status === "PUBLISHED" ? "HIDDEN_SPAM" : "PUBLISHED",
                            })
                          }
                          className="rounded-lg border border-[#D6D3D1] px-2.5 py-1 hover:bg-[#F5F5F4]"
                        >
                          {r.moderation_status === "PUBLISHED" ? "Ẩn vi phạm" : "Hiện lại"}
                        </button>
                      ) : null}
                    </div>
                  </div>
                  <p className="mt-2 text-[#44403C]">{r.comment_text}</p>
                  {r.store_reply_text ? (
                    <p className="mt-2 rounded-lg bg-[#F0FDFA] px-3 py-2 text-xs text-[#115E59]">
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

  return (
    <div className="space-y-4">
      {error ? <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800">{error}</div> : null}
      {notice ? <div className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-800">{notice}</div> : null}

      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-2 rounded-2xl border border-[#E7E5E4] bg-white p-4">
          <h2 className="flex items-center gap-2 px-1 text-sm font-semibold">
            <MessageSquare className="h-4 w-4 text-[#0F766E]" />
            Hộp thư hỗ trợ khách hàng
          </h2>
          <p className="px-1 text-[11px] text-[#78716C]">Tách biệt hoàn toàn với trao đổi nội bộ nhân viên.</p>
          {tickets.length === 0 ? (
            <p className="py-6 text-center text-xs text-[#57534E]">Chưa có yêu cầu hỗ trợ nào trong phạm vi.</p>
          ) : (
            tickets.map((t) => (
              <button
                key={t.conversation_id}
                type="button"
                onClick={() => void openTicket(t.conversation_id)}
                className={`w-full rounded-xl border px-3 py-2.5 text-left text-xs transition ${
                  selected?.conversation_id === t.conversation_id
                    ? "border-[#0F766E] bg-[#F0FDFA]"
                    : "border-[#E7E5E4] hover:bg-[#FAFAF9]"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate font-semibold text-[#1C1917]">{t.subject}</span>
                  {t.unread_count > 0 ? (
                    <span className="rounded-full bg-[#0F766E] px-1.5 py-0.5 text-[10px] font-bold text-white">{t.unread_count}</span>
                  ) : null}
                </div>
                <p className="mt-0.5 text-[#57534E]">{t.customer_display_name ?? "Khách hàng"} · {t.location_name ?? "Chưa gán chi nhánh"}</p>
                <p className="mt-0.5 truncate text-[#78716C]">{labelOrFallback(TICKET_STATUS_VI, t.ticket_status)} · {t.order_code ?? "Chung"}</p>
              </button>
            ))
          )}
        </div>

        <div className="flex flex-col rounded-2xl border border-[#E7E5E4] bg-white p-5 lg:col-span-2">
          {!selected ? (
            <div className="py-16 text-center text-sm text-[#57534E]">
              Chọn một hội thoại CSKH để xem chi tiết và phản hồi khách hàng.
            </div>
          ) : (
            <div className="flex h-full flex-col gap-4">
              <div className="flex flex-wrap items-start justify-between gap-2 border-b border-[#E7E5E4] pb-3">
                <div>
                  <h3 className="text-base font-semibold">{selected.subject}</h3>
                  <p className="text-xs text-[#57534E]">
                    Khách: {selected.customer_display_name} · Chi nhánh: {selected.location_name ?? "Chưa gán"} · {labelOrFallback(TICKET_STATUS_VI, selected.ticket_status)}
                  </p>
                </div>
                {canAllCskh ? (
                  <div className="flex items-center gap-1.5 text-xs">
                    <input
                      value={reassignLocId}
                      onChange={(e) => setReassignLocId(e.target.value)}
                      placeholder="Mã chi nhánh mới"
                      className="w-36 rounded-lg border border-[#D6D3D1] px-2.5 py-1"
                    />
                    <button
                      type="button"
                      onClick={() => void reassignTicket()}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#D6D3D1] px-2.5 py-1 font-medium hover:bg-[#F5F5F4]"
                    >
                      <ArrowRightLeft className="h-3.5 w-3.5" />
                      Chuyển
                    </button>
                  </div>
                ) : null}
              </div>

              <div className="max-h-[420px] flex-1 space-y-3 overflow-y-auto pr-1">
                {selected.messages.map((m) => {
                  const isNote = m.visibility === "STAFF_INTERNAL_NOTE";
                  return (
                    <div
                      key={m.message_id}
                      className={`rounded-xl p-3 text-sm ${
                        isNote
                          ? "border border-amber-200 bg-amber-50 text-amber-950"
                          : m.sender_type === "STAFF"
                            ? "ml-8 bg-[#F0FDFA] text-[#134E4A]"
                            : "mr-8 bg-[#F5F5F4] text-[#1C1917]"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2 text-[11px] font-semibold">
                        <span>
                          {m.sender_display_name}
                          {isNote ? " (Ghi chú nội bộ — khách không thấy)" : ""}
                        </span>
                        <span className="font-normal text-[#78716C]">{formatDateTimeVi(m.created_at)}</span>
                      </div>
                      <p className="mt-1 whitespace-pre-wrap">{m.body_text}</p>
                      {m.order_card ? (
                        <div className="mt-2 rounded-lg border border-[#E7E5E4] bg-white px-3 py-2 text-xs text-[#1C1917]">
                          <strong>Đơn {m.order_card.order_code}</strong> · {m.order_card.location_name} · {formatVnd(m.order_card.total_payable_vnd)}
                        </div>
                      ) : null}
                      {m.attachments.length > 0 ? (
                        <div className="mt-2 flex flex-wrap gap-2 text-xs">
                          {m.attachments.map((att) => (
                            <a
                              key={att.attachment_id}
                              href={`/api/v1/cskh/staff/attachments/${att.attachment_id}/download`}
                              className="rounded-lg border border-[#D6D3D1] bg-white px-2.5 py-1 underline"
                            >
                              {att.original_filename}
                            </a>
                          ))}
                        </div>
                      ) : null}
                    </div>
                  );
                })}
              </div>

              <div className="space-y-2 border-t border-[#E7E5E4] pt-3">
                <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                  <div className="flex items-center gap-3">
                    <label className="flex items-center gap-1.5 font-medium">
                      <input
                        type="radio"
                        checked={visibility === "PUBLIC_THREAD"}
                        onChange={() => setVisibility("PUBLIC_THREAD")}
                      />
                      Phản hồi khách hàng
                    </label>
                    <label className="flex items-center gap-1.5 font-medium text-amber-800">
                      <input
                        type="radio"
                        checked={visibility === "STAFF_INTERNAL_NOTE"}
                        onChange={() => setVisibility("STAFF_INTERNAL_NOTE")}
                      />
                      Ghi chú nội bộ nhân viên
                    </label>
                  </div>
                  <button
                    type="button"
                    onClick={() => void requestAiDraft()}
                    className="inline-flex items-center gap-1 rounded-lg border border-[#CCFBF1] bg-[#F0FDFA] px-2.5 py-1 font-medium text-[#115E59]"
                  >
                    <Sparkles className="h-3.5 w-3.5" />
                    Gợi ý câu trả lời
                  </button>
                </div>
                <textarea
                  rows={3}
                  value={replyText}
                  onChange={(e) => setReplyText(e.target.value)}
                  placeholder={visibility === "STAFF_INTERNAL_NOTE" ? "Ghi chú riêng giữa nhân viên…" : "Nhập phản hồi gửi khách hàng…"}
                  className="w-full rounded-xl border border-[#D6D3D1] px-3 py-2 text-sm"
                />
                <div className="flex items-center justify-between gap-2">
                  <label className="inline-flex cursor-pointer items-center gap-1.5 rounded-lg border border-[#D6D3D1] px-3 py-1.5 text-xs font-medium hover:bg-[#F5F5F4]">
                    <Paperclip className="h-3.5 w-3.5" />
                    Đính kèm ({pendingAttIds.length})
                    <input
                      type="file"
                      accept="image/jpeg,image/png,image/webp,application/pdf"
                      className="hidden"
                      onChange={(e) => {
                        const f = e.target.files?.[0];
                        if (f) void uploadAttachment(f);
                        e.target.value = "";
                      }}
                    />
                  </label>
                  <button
                    type="button"
                    onClick={() => void sendMessage()}
                    className={`inline-flex items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-medium text-white ${
                      visibility === "STAFF_INTERNAL_NOTE" ? "bg-amber-700 hover:bg-amber-800" : "bg-[#0F766E] hover:bg-[#115E59]"
                    }`}
                  >
                    <Send className="h-4 w-4" />
                    {visibility === "STAFF_INTERNAL_NOTE" ? "Lưu ghi chú nội bộ" : "Gửi khách hàng"}
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
