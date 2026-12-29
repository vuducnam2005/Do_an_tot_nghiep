"use client";

import { CalendarClock, Check } from "lucide-react";
import { formatDateTimeVi } from "@/lib/api";
import {
  describeOfferDecision,
  isWaitingForSchedule,
  scheduledPickupSteps,
  type ScheduledOrder,
  type ScheduleOffer,
} from "@/lib/scheduled-pickup";

export type ScheduleAnswer = "ACCEPTED" | "DECLINED" | "CANCEL_REQUESTED";

const FOCUS = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-2";

/** Ngày hẹn nhận hàng, câu trả lời của khách và các bước còn lại của đơn. */
export function ScheduledPickupCard({
  order,
  busy,
  onAnswer,
}: {
  order: ScheduledOrder & {
    location_name: string;
    promised_ready_at: string | null;
    schedule_proposals: ScheduleOffer[];
  };
  busy: boolean;
  onAnswer: (offer: ScheduleOffer, answer: ScheduleAnswer) => void;
}) {
  const steps = scheduledPickupSteps(order);
  const live = order.schedule_proposals.find((s) => s.customer_decision === "PENDING" && s.can_respond);
  const past = order.schedule_proposals
    .filter((s) => s !== live && s.customer_decision !== "ACCEPTED" && s.customer_decision !== "PENDING")
    .sort((a, b) => b.version_no - a.version_no);
  const open = steps.length > 0;
  if (!open && past.length === 0) return null;
  const agreed = Boolean(order.promised_ready_at);

  return (
    <section
      aria-label="Ngày hẹn nhận hàng"
      data-testid="scheduled-pickup-card"
      className="space-y-4 rounded-2xl border border-[#E3EDE7] bg-white p-5"
    >
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="flex items-center gap-2 text-base font-extrabold text-[#0E2419]">
            <CalendarClock className="h-5 w-5 text-[#15803D]" aria-hidden="true" />
            Ngày hẹn nhận hàng
          </h2>
          <p className="mt-1 text-xs text-[#3E5649]">Nhận tại {order.location_name}</p>
        </div>
        {agreed && order.order_status !== "COMPLETED" && open ? (
          <p className="rounded-xl bg-[#E9F7EE] px-3 py-1.5 text-sm font-bold tabular-nums text-[#0B5329]">
            Dự kiến {formatDateTimeVi(order.promised_ready_at)}
          </p>
        ) : null}
      </div>

      {live ? (
        <div className="rounded-xl border border-[#FDE68A] bg-[#FFFBEB] p-4">
          <p className="text-xs font-semibold text-[#92400E]">
            {agreed ? "Cửa hàng đề nghị đổi ngày nhận sang" : "Cửa hàng có thể giao hàng cho bạn từ"}
          </p>
          <p className="mt-0.5 text-lg font-extrabold tabular-nums text-[#0E2419]">{formatDateTimeVi(live.proposed_ready_at)}</p>
          {live.reason_vi ? <p className="mt-1 text-xs text-[#92400E]">{live.reason_vi}</p> : null}
          {live.respond_by ? (
            <p className="mt-1 text-xs text-[#92400E]">Vui lòng trả lời trước {formatDateTimeVi(live.respond_by)}.</p>
          ) : null}
          <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:flex-wrap">
            <button
              type="button"
              disabled={busy}
              onClick={() => onAnswer(live, "ACCEPTED")}
              className={`min-h-[44px] rounded-full bg-[#15803D] px-5 text-sm font-bold text-white hover:bg-[#126B32] disabled:opacity-50 ${FOCUS}`}
            >
              {agreed ? "Đồng ý ngày mới" : "Đồng ý và thanh toán"}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={() => onAnswer(live, "DECLINED")}
              className={`min-h-[44px] rounded-full border border-[#C7DDD0] bg-white px-5 text-sm font-bold text-[#0E2419] hover:border-[#15803D] hover:bg-[#EFF8F2] disabled:opacity-50 ${FOCUS}`}
            >
              {agreed ? "Giữ ngày đã hẹn" : "Chờ ngày khác"}
            </button>
            {agreed ? null : (
              <button
                type="button"
                disabled={busy}
                onClick={() => onAnswer(live, "CANCEL_REQUESTED")}
                className={`min-h-[44px] rounded-full px-4 text-sm font-semibold text-[#B91C1C] underline-offset-2 hover:underline disabled:opacity-50 ${FOCUS}`}
              >
                Hủy đơn
              </button>
            )}
          </div>
        </div>
      ) : open && isWaitingForSchedule(order) ? (
        <p className="rounded-xl bg-[#F4FAF6] px-4 py-3 text-sm text-[#3E5649]">
          Cửa hàng đang kiểm tra nguồn hàng và sẽ báo ngày nhận tại đây. Bạn chưa cần thanh toán.
        </p>
      ) : null}

      {open ? (
        <ol className="grid gap-x-4 gap-y-2 text-xs sm:grid-cols-2 lg:grid-cols-3" data-testid="scheduled-pickup-steps">
          {steps.map((step, i) => (
            <li
              key={step.label}
              aria-current={step.state === "current" ? "step" : undefined}
              className={`flex items-center gap-2 ${
                step.state === "todo" ? "text-[#5D7367]" : step.state === "current" ? "font-bold text-[#0E2419]" : "text-[#0B5329]"
              }`}
            >
              <span
                className={`flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold tabular-nums ${
                  step.state === "done"
                    ? "bg-[#E9F7EE] text-[#15803D]"
                    : step.state === "current"
                      ? "bg-[#15803D] text-white"
                      : "border border-[#C7DDD0] text-[#5D7367]"
                }`}
              >
                {step.state === "done" ? <Check className="h-3.5 w-3.5" aria-label="Đã xong" /> : i + 1}
              </span>
              {step.label}
            </li>
          ))}
        </ol>
      ) : null}

      {past.length > 0 ? (
        <ul className="space-y-1 border-t border-[#EEF5F0] pt-3 text-xs text-[#5D7367]" aria-label="Các ngày đã đề nghị">
          {past.map((s) => (
            <li key={s.schedule_id} className="flex flex-wrap justify-between gap-x-4">
              <span className="tabular-nums">{formatDateTimeVi(s.proposed_ready_at)}</span>
              <span>{describeOfferDecision(s.customer_decision)}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}
