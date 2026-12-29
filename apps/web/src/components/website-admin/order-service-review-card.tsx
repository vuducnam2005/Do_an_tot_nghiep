"use client";

import { useState } from "react";
import { Loader2, MessageSquareHeart, Send, Star } from "lucide-react";
import { adminFetch } from "./api";
import { formatDateTimeVi } from "./labels";

export interface AdminOrderServiceReview {
  review_id: string;
  order_id: string;
  order_code: string;
  location_id?: string | null;
  location_name?: string | null;
  author_display_name: string;
  overall_service_rating: number;
  packaging_rating: number;
  delivery_speed_rating: number;
  quick_tags: string[];
  comment_text: string | null;
  store_reply_text: string | null;
  store_replied_at: string | null;
  created_at: string;
  updated_at?: string;
}

function StarsInline({ rating }: { rating: number }) {
  return (
    <span className="inline-flex items-center gap-0.5" aria-label={`${rating} trên 5 sao`}>
      {[1, 2, 3, 4, 5].map((s) => (
        <Star
          key={s}
          className={`h-3.5 w-3.5 ${
            s <= rating ? "fill-amber-400 text-amber-400" : "fill-transparent text-slate-300"
          }`}
        />
      ))}
    </span>
  );
}

export function OrderServiceReviewCard({
  review,
  canReply = true,
  showOrderMeta = false,
  onReplied,
}: {
  review: AdminOrderServiceReview;
  canReply?: boolean;
  showOrderMeta?: boolean;
  onReplied?: (updatedReply: string, repliedAt: string | null) => void;
}) {
  const [replyOpen, setReplyOpen] = useState(false);
  const [replyDraft, setReplyDraft] = useState(review.store_reply_text ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submitReply() {
    const cleaned = replyDraft.trim();
    if (cleaned.length < 2) {
      setError("Vui lòng nhập nội dung phản hồi tối thiểu 2 ký tự.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const res = await adminFetch<{
        store_reply_text: string;
        store_replied_at: string | null;
      }>(`/api/v1/commerce/admin/service-reviews/${encodeURIComponent(review.review_id)}/reply`, {
        method: "POST",
        body: JSON.stringify({ store_reply_text: cleaned }),
      });
      setReplyOpen(false);
      onReplied?.(res.store_reply_text, res.store_replied_at);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể gửi phản hồi đánh giá lúc này.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div
      data-testid={`admin-service-review-${review.order_code}`}
      className="space-y-2.5 rounded-xl border border-[#B7E4C7] bg-[#F5FBF7] p-3.5 text-xs"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="flex items-center gap-1.5 font-bold text-[#0B5329]">
            <MessageSquareHeart className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
            Phiếu đánh giá chất lượng dịch vụ
            {showOrderMeta ? (
              <span className="font-mono text-[#0E2419]">· {review.order_code}</span>
            ) : null}
          </p>
          <p className="mt-0.5 text-[11px] text-[#475569]">
            {review.author_display_name}
            {showOrderMeta && review.location_name ? ` · ${review.location_name}` : ""}
            {" · "}
            {formatDateTimeVi(review.created_at)}
          </p>
        </div>
        <div className="inline-flex items-center gap-1 rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 font-bold text-amber-900 tabular-nums">
          <Star className="h-3.5 w-3.5 fill-amber-400 text-amber-400" aria-hidden="true" />
          {review.overall_service_rating}/5
        </div>
      </div>

      <div className="grid gap-1.5 sm:grid-cols-3">
        {[
          ["Dịch vụ chung", review.overall_service_rating],
          ["Đóng gói", review.packaging_rating],
          ["Giao hàng", review.delivery_speed_rating],
        ].map(([label, score]) => (
          <div
            key={String(label)}
            className="flex items-center justify-between rounded-lg border border-[#DCEEE3] bg-white px-2.5 py-1.5"
          >
            <span className="text-[#475569]">{label}</span>
            <StarsInline rating={Number(score)} />
          </div>
        ))}
      </div>

      {review.quick_tags.length > 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {review.quick_tags.map((tag) => (
            <span
              key={tag}
              className="rounded-full border border-[#B7E4C7] bg-white px-2.5 py-0.5 text-[11px] font-semibold text-[#0B5329]"
            >
              ✓ {tag}
            </span>
          ))}
        </div>
      ) : null}

      {review.comment_text ? (
        <p className="rounded-lg border border-[#E3EDE7] bg-white px-3 py-2 text-xs text-[#0E2419]">
          {review.comment_text}
        </p>
      ) : null}

      {review.store_reply_text && !replyOpen ? (
        <div className="rounded-lg border border-[#B7E4C7] bg-[#E9F7EE] px-3 py-2 text-[#0B5329]">
          <div className="flex items-center justify-between gap-2">
            <span className="font-bold">
              Phản hồi của cửa hàng
              {review.store_replied_at ? ` · ${formatDateTimeVi(review.store_replied_at)}` : ""}
            </span>
            {canReply ? (
              <button
                type="button"
                onClick={() => {
                  setReplyDraft(review.store_reply_text ?? "");
                  setReplyOpen(true);
                }}
                className="font-semibold text-[#15803D] hover:underline"
              >
                Chỉnh sửa
              </button>
            ) : null}
          </div>
          <p className="mt-1 text-[#0E2419]">{review.store_reply_text}</p>
        </div>
      ) : canReply && !replyOpen ? (
        <button
          type="button"
          data-testid={`btn-reply-service-review-${review.order_code}`}
          onClick={() => {
            setReplyDraft(
              "Cảm ơn quý khách đã tin tưởng mua sắm và đóng góp ý kiến cho cửa hàng!",
            );
            setReplyOpen(true);
          }}
          className="inline-flex min-h-[34px] cursor-pointer items-center gap-1.5 rounded-lg border border-[#B7E4C7] bg-white px-3 py-1 font-semibold text-[#15803D] hover:bg-[#E9F7EE]"
        >
          <Send className="h-3.5 w-3.5" aria-hidden="true" />
          Gửi lời cảm ơn / Phản hồi khách
        </button>
      ) : null}

      {replyOpen ? (
        <div className="space-y-2 rounded-lg border border-[#CBD5E1] bg-white p-3">
          {error ? <p className="font-medium text-red-700">{error}</p> : null}
          <textarea
            rows={2}
            maxLength={800}
            value={replyDraft}
            onChange={(e) => setReplyDraft(e.target.value)}
            placeholder="Nhập lời cảm ơn hoặc phản hồi gửi tới khách hàng…"
            className="w-full rounded-lg border border-[#CBD5E1] px-2.5 py-1.5 text-xs text-[#0E2419] focus:border-[#15803D] focus:outline-none"
          />
          <div className="flex items-center justify-end gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => setReplyOpen(false)}
              className="rounded-lg border border-[#CBD5E1] px-3 py-1 font-semibold text-[#475569] hover:bg-[#F1F5F9]"
            >
              Hủy
            </button>
            <button
              type="button"
              data-testid={`btn-submit-reply-service-review-${review.order_code}`}
              disabled={busy}
              onClick={() => void submitReply()}
              className="inline-flex items-center gap-1.5 rounded-lg bg-[#15803D] px-3.5 py-1 font-semibold text-white hover:bg-[#0B5329] disabled:opacity-50"
            >
              {busy ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Send className="h-3.5 w-3.5" />}
              Gửi phản hồi
            </button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
