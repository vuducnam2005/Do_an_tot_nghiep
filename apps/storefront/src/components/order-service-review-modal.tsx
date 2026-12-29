"use client";

import { useEffect, useState } from "react";
import { CheckCircle2, Loader2, MessageSquareHeart, Sparkles, Star, X } from "lucide-react";
import { formatDateTimeVi, sfFetch } from "@/lib/api";

export interface OrderServiceReviewData {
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
  updated_at: string;
}

interface ReviewOrderItem {
  order_item_id: number;
  product_name: string;
  quantity: number;
  variant_name?: string | null;
}

const SENTIMENT_VI: Record<number, string> = {
  1: "Rất chưa hài lòng",
  2: "Chưa hài lòng",
  3: "Bình thường",
  4: "Hài lòng",
  5: "Tuyệt vời",
};

const QUICK_TAGS = [
  "Đóng gói cẩn thận, sạch sẽ",
  "Giao hàng nhanh đúng hẹn",
  "Hàng tươi mới đúng mô tả",
  "Nhân viên giao nhiệt tình",
  "Giá hợp lý, nhiều ưu đãi",
] as const;

function StarPickerRow({
  label,
  value,
  onChange,
  testIdPrefix,
}: {
  label: string;
  value: number;
  onChange: (next: number) => void;
  testIdPrefix: string;
}) {
  return (
    <div className="flex flex-wrap items-center justify-between gap-1.5 rounded-xl border border-[#E7F1EB] bg-[#F9FCFA] px-3 py-2.5 sm:gap-2 sm:px-3.5">
      <span className="text-xs font-bold text-[#0E2419]">{label}</span>
      <div className="flex w-full items-center justify-between gap-2 sm:w-auto sm:justify-end">
        <div className="flex items-center gap-1" role="radiogroup" aria-label={label}>
          {[1, 2, 3, 4, 5].map((star) => {
            const active = star <= value;
            return (
              <button
                key={star}
                type="button"
                role="radio"
                aria-checked={star === value}
                aria-label={`${label}: ${star} sao`}
                data-testid={`${testIdPrefix}-star-${star}`}
                onClick={() => onChange(star)}
                className="cursor-pointer rounded-md p-1 transition-transform hover:scale-110 active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] sm:p-0.5"
              >
                <Star
                  className={`h-6 w-6 transition-colors ${
                    active ? "fill-amber-400 text-amber-400" : "fill-transparent text-[#CBD5E1]"
                  }`}
                />
              </button>
            );
          })}
        </div>
        <span className="min-w-[84px] text-right text-xs font-semibold text-[#15803D] sm:min-w-[92px]">
          {SENTIMENT_VI[value] ?? ""}
        </span>
      </div>
    </div>
  );
}

export function OrderServiceReviewModal({
  open,
  orderId,
  orderCode,
  items,
  reviewedItemIds,
  pointsEarned,
  onClose,
  onSubmitted,
}: {
  open: boolean;
  orderId: string;
  orderCode: string;
  items: ReviewOrderItem[];
  reviewedItemIds: number[];
  pointsEarned?: number;
  onClose: () => void;
  onSubmitted: (review: OrderServiceReviewData) => void;
}) {
  const [overallRating, setOverallRating] = useState(5);
  const [packagingRating, setPackagingRating] = useState(5);
  const [deliveryRating, setDeliveryRating] = useState(5);
  const [selectedTags, setSelectedTags] = useState<string[]>([
    "Đóng gói cẩn thận, sạch sẽ",
    "Giao hàng nhanh đúng hẹn",
  ]);
  const [commentText, setCommentText] = useState("");
  const [itemRatings, setItemRatings] = useState<Record<number, number>>(() =>
    Object.fromEntries(items.map((it) => [it.order_item_id, 5])),
  );
  const [itemComments, setItemComments] = useState<Record<number, string>>({});
  const [showItemNotes, setShowItemNotes] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!open) return;
    const onKey = (ev: KeyboardEvent) => {
      if (ev.key === "Escape" && !submitting) onClose();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, submitting, onClose]);

  if (!open) return null;

  const unreviewedItems = items.filter((it) => !reviewedItemIds.includes(it.order_item_id));

  function toggleTag(tag: string) {
    setSelectedTags((prev) =>
      prev.includes(tag) ? prev.filter((t) => t !== tag) : [...prev, tag],
    );
  }

  async function handleSubmit() {
    setSubmitting(true);
    setError(null);
    try {
      const payload = {
        overall_service_rating: overallRating,
        packaging_rating: packagingRating,
        delivery_speed_rating: deliveryRating,
        quick_tags: selectedTags,
        comment_text: commentText.trim() || null,
        item_reviews: unreviewedItems.map((it) => ({
          order_item_id: it.order_item_id,
          rating: itemRatings[it.order_item_id] ?? 5,
          comment_text: (itemComments[it.order_item_id] ?? "").trim() || null,
        })),
      };
      const created = await sfFetch<OrderServiceReviewData>(
        `orders/${encodeURIComponent(orderId)}/service-review`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      );
      onSubmitted(created);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Không thể gửi phiếu đánh giá lúc này.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Phiếu nhận xét và đánh giá chất lượng dịch vụ"
      data-testid="service-review-modal"
      className="fixed inset-0 z-50 flex items-end justify-center bg-[#0E2419]/50 p-0 sm:items-center sm:p-5"
    >
      <div className="relative flex max-h-[92dvh] w-full max-w-xl flex-col overflow-hidden rounded-t-3xl border border-[#CFE7D8] bg-white shadow-2xl sm:rounded-3xl">
        {/* Header */}
        <div className="flex shrink-0 items-start justify-between gap-3 border-b border-[#EAF4EE] bg-gradient-to-r from-[#ECFDF5] via-white to-[#E6F7F5] px-4 py-3.5 sm:px-6 sm:py-4">
          <div className="space-y-1">
            <p className="inline-flex items-center gap-1.5 text-[11px] font-bold uppercase tracking-wider text-[#15803D]">
              <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />
              Cảm ơn bạn đã mua sắm · Đơn {orderCode}
            </p>
            <h3 className="text-base font-extrabold text-[#0E2419] sm:text-lg">
              Đánh giá chất lượng dịch vụ &amp; sản phẩm
            </h3>
            {(pointsEarned ?? 0) > 0 ? (
              <p className="text-xs font-semibold text-[#0B5329]">
                Bạn vừa tích thêm +{(pointsEarned ?? 0).toLocaleString("vi-VN")} điểm thưởng hội viên!
              </p>
            ) : null}
          </div>
          <button
            type="button"
            aria-label="Đóng phiếu đánh giá"
            disabled={submitting}
            onClick={onClose}
            className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-[#5D7367] hover:bg-[#EAF4EE] hover:text-[#0E2419]"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="flex-1 space-y-4 overflow-y-auto p-4 sm:space-y-5 sm:p-6">
          {error ? (
            <div role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-2.5 text-xs text-red-800">
              {error}
            </div>
          ) : null}

          {/* 3 Service Star Pickers */}
          <div className="space-y-2.5">
            <StarPickerRow
              label="1. Chất lượng dịch vụ chung"
              value={overallRating}
              onChange={setOverallRating}
              testIdPrefix="review-overall"
            />
            <StarPickerRow
              label="2. Quy cách đóng gói hàng hóa"
              value={packagingRating}
              onChange={setPackagingRating}
              testIdPrefix="review-packaging"
            />
            <StarPickerRow
              label="3. Tốc độ & thái độ giao hàng"
              value={deliveryRating}
              onChange={setDeliveryRating}
              testIdPrefix="review-delivery"
            />
          </div>

          {/* Quick praise tags */}
          <div>
            <p className="mb-2 text-xs font-bold text-[#0E2419]">Chọn nhanh điểm bạn hài lòng</p>
            <div className="flex flex-wrap gap-2">
              {QUICK_TAGS.map((tag) => {
                const picked = selectedTags.includes(tag);
                return (
                  <button
                    key={tag}
                    type="button"
                    aria-pressed={picked}
                    data-testid={`review-tag-${tag}`}
                    onClick={() => toggleTag(tag)}
                    className={`cursor-pointer rounded-full border px-3 py-1.5 text-xs font-semibold transition ${
                      picked
                        ? "border-[#15803D] bg-[#E9F7EE] text-[#0B5329]"
                        : "border-[#DCE8E0] bg-white text-[#3E5649] hover:border-[#15803D]"
                    }`}
                  >
                    {picked ? "✓ " : "+ "}
                    {tag}
                  </button>
                );
              })}
            </div>
          </div>

          {/* Comment textarea */}
          <label className="block text-xs font-bold text-[#0E2419]">
            Nhận xét chi tiết (tùy chọn)
            <textarea
              rows={3}
              maxLength={1200}
              data-testid="review-comment-input"
              value={commentText}
              onChange={(e) => setCommentText(e.target.value)}
              placeholder="Chia sẻ trải nghiệm đóng gói, giao hàng hoặc góp ý để cửa hàng phục vụ bạn tốt hơn…"
              className="mt-1.5 w-full rounded-2xl border border-[#C7DDD0] bg-[#FAFDFB] px-3.5 py-2.5 text-base font-normal text-[#0E2419] placeholder:text-[#7A9084] focus:border-[#15803D] focus:bg-white focus:outline-none sm:text-sm"
            />
          </label>

          {/* Combined per-item ratings */}
          {unreviewedItems.length > 0 ? (
            <div className="space-y-2.5 rounded-2xl border border-[#E3EDE7] bg-[#F7FAF8] p-4">
              <div className="flex items-center justify-between gap-2">
                <p className="text-xs font-bold text-[#0E2419]">
                  Đánh giá nhanh sản phẩm trong đơn ({unreviewedItems.length} món)
                </p>
                <button
                  type="button"
                  onClick={() => setShowItemNotes((v) => !v)}
                  className="text-[11px] font-semibold text-[#15803D] hover:underline"
                >
                  {showItemNotes ? "Ẩn ghi chú từng món" : "Viết nhận xét riêng từng món"}
                </button>
              </div>
              <div className="space-y-2">
                {unreviewedItems.map((it) => {
                  const val = itemRatings[it.order_item_id] ?? 5;
                  return (
                    <div key={it.order_item_id} className="rounded-xl border border-[#E7F1EB] bg-white p-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="text-xs font-semibold text-[#0E2419]">
                          {it.product_name}
                          {it.variant_name ? ` (${it.variant_name})` : ""} × {it.quantity}
                        </span>
                        <div className="flex items-center gap-0.5">
                          {[1, 2, 3, 4, 5].map((s) => (
                            <button
                              key={s}
                              type="button"
                              aria-label={`${it.product_name}: ${s} sao`}
                              onClick={() =>
                                setItemRatings((prev) => ({ ...prev, [it.order_item_id]: s }))
                              }
                              className="cursor-pointer p-0.5"
                            >
                              <Star
                                className={`h-4 w-4 ${
                                  s <= val
                                    ? "fill-amber-400 text-amber-400"
                                    : "fill-transparent text-[#CBD5E1]"
                                }`}
                              />
                            </button>
                          ))}
                        </div>
                      </div>
                      {showItemNotes ? (
                        <input
                          value={itemComments[it.order_item_id] ?? ""}
                          onChange={(e) =>
                            setItemComments((prev) => ({
                              ...prev,
                              [it.order_item_id]: e.target.value,
                            }))
                          }
                          maxLength={500}
                          placeholder="Nhận xét riêng cho sản phẩm này (tùy chọn)…"
                          className="mt-2 w-full rounded-lg border border-[#DCE8E0] px-2.5 py-1.5 text-base focus:border-[#15803D] focus:outline-none sm:text-xs"
                        />
                      ) : null}
                    </div>
                  );
                })}
              </div>
            </div>
          ) : null}

        </div>

        {/* Sticky Submit bar */}
        <div className="flex shrink-0 items-center justify-end gap-2.5 border-t border-[#EAF4EE] bg-white px-4 pb-[calc(0.75rem+env(safe-area-inset-bottom))] pt-3 sm:px-6 sm:py-4">
          <button
            type="button"
            disabled={submitting}
            onClick={onClose}
            className="inline-flex min-h-[42px] cursor-pointer items-center justify-center rounded-full border border-[#C7DDD0] bg-white px-5 text-xs font-semibold text-[#3E5649] hover:bg-[#F4FAF6]"
          >
            Để sau
          </button>
          <button
            type="button"
            data-testid="btn-submit-service-review"
            disabled={submitting}
            onClick={() => void handleSubmit()}
            className="inline-flex min-h-[44px] flex-1 cursor-pointer items-center justify-center gap-2 rounded-full bg-gradient-to-r from-[#15803D] to-[#0F766E] px-6 text-sm font-extrabold text-white shadow-md transition hover:opacity-95 disabled:opacity-55 sm:flex-none"
          >
            {submitting ? (
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
            ) : (
              <CheckCircle2 className="h-4 w-4" aria-hidden="true" />
            )}
            {submitting ? "Đang gửi đánh giá…" : "Gửi đánh giá hoàn tất"}
          </button>
        </div>
      </div>
    </div>
  );
}

function StaticStars({ rating }: { rating: number }) {
  return (
    <span className="inline-flex items-center gap-0.5" aria-label={`${rating} trên 5 sao`}>
      {[1, 2, 3, 4, 5].map((s) => (
        <Star
          key={s}
          className={`h-3.5 w-3.5 ${
            s <= rating ? "fill-amber-400 text-amber-400" : "fill-transparent text-[#CBD5E1]"
          }`}
        />
      ))}
    </span>
  );
}

export function OrderServiceReviewCard({ review }: { review: OrderServiceReviewData }) {
  return (
    <section
      data-testid="submitted-service-review-card"
      className="space-y-3 rounded-2xl border border-[#CFE7D8] bg-white p-5 shadow-2xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-base font-extrabold text-[#0E2419]">
          <MessageSquareHeart className="h-4.5 w-4.5 text-[#15803D]" aria-hidden="true" />
          Đánh giá của bạn cho đơn hàng này
        </h2>
        <span className="text-xs text-[#5D7367] tabular-nums">
          Gửi lúc {formatDateTimeVi(review.created_at)}
        </span>
      </div>

      <div className="grid gap-2 sm:grid-cols-3">
        {[
          ["Dịch vụ chung", review.overall_service_rating],
          ["Đóng gói hàng", review.packaging_rating],
          ["Giao hàng", review.delivery_speed_rating],
        ].map(([label, score]) => (
          <div
            key={String(label)}
            className="flex items-center justify-between rounded-xl border border-[#EAF4EE] bg-[#F7FAF8] px-3 py-2 text-xs"
          >
            <span className="font-medium text-[#3E5649]">{label}</span>
            <StaticStars rating={Number(score)} />
          </div>
        ))}
      </div>

      {review.quick_tags.length > 0 ? (
        <div className="flex flex-wrap gap-1.5">
          {review.quick_tags.map((tag) => (
            <span
              key={tag}
              className="rounded-full border border-[#B7E4C7] bg-[#E9F7EE] px-2.5 py-0.5 text-[11px] font-semibold text-[#0B5329]"
            >
              ✓ {tag}
            </span>
          ))}
        </div>
      ) : null}

      {review.comment_text ? (
        <p className="rounded-xl bg-[#FAFDFB] px-3.5 py-2.5 text-sm text-[#0E2419]">
          {review.comment_text}
        </p>
      ) : null}

      {review.store_reply_text ? (
        <div
          data-testid="service-review-store-reply"
          className="rounded-xl border border-[#B7E4C7] bg-[#ECFDF5] px-4 py-3 text-xs text-[#0B5329]"
        >
          <p className="font-bold">
            Phản hồi cảm ơn từ cửa hàng
            {review.store_replied_at ? ` · ${formatDateTimeVi(review.store_replied_at)}` : ""}
          </p>
          <p className="mt-1 text-sm text-[#0E2419]">{review.store_reply_text}</p>
        </div>
      ) : null}
    </section>
  );
}
