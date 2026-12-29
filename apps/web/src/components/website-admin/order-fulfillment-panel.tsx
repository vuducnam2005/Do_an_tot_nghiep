"use client";

import { useId, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CalendarClock,
  Check,
  CheckCircle2,
  ChevronDown,
  KeyRound,
  Package,
  PackageCheck,
  Truck,
} from "lucide-react";
import { getTransferStatusMeta } from "@/components/inventory/inventory-helpers";
import { formatNumberVi } from "@/lib/formatters/retail";
import { cn } from "@/lib/utils";
import {
  describeNextStep,
  describeOfferDecision,
  describeOrderSteps,
  isPaidForDelivery,
  isScheduledMode,
  toVietnamInput,
  vietnamInputToIso,
  type OrderAction,
  type OrderForStaff,
  type OrderSupply,
  type StepTone,
} from "./fulfillment-helpers";
import { formatDateTimeVi } from "./labels";

const FOCUS = "focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#15803D] focus-visible:ring-offset-1";
const BUTTON = `inline-flex min-h-[36px] items-center justify-center gap-1.5 rounded-lg px-3 py-1.5 font-semibold disabled:cursor-not-allowed disabled:opacity-45 ${FOCUS}`;
const PRIMARY = `${BUTTON} bg-[#15803D] text-white hover:bg-[#0B5329]`;
const PLAIN = `${BUTTON} border border-[#CBD5E1] bg-white text-[#0E2419] hover:bg-[#F1F5F9]`;
const FIELD = `mt-1 min-h-[40px] w-full rounded-lg border border-[#CBD5E1] bg-white px-2.5 py-1.5 text-base sm:text-xs text-[#0E2419] ${FOCUS}`;

const STEP_TONE: Record<StepTone, string> = {
  done: "border-[#B7E4C7] bg-[#E9F7EE] text-[#0B5329]",
  active: "border-blue-200 bg-blue-50 text-blue-900",
  waiting: "border-[#E3EDE7] bg-[#F7FAF8] text-[#475569]",
  warning: "border-amber-200 bg-amber-50 text-amber-900",
};

const TRANSFER_TONE: Record<string, string> = {
  neutral: "bg-[#F1F5F9] text-[#334155]",
  warning: "bg-amber-50 text-amber-900",
  default: "bg-blue-50 text-blue-900",
  success: "bg-[#E9F7EE] text-[#0B5329]",
  danger: "bg-rose-50 text-rose-800",
};

interface Props {
  order: OrderForStaff & { order_id: string; available_actions: OrderAction[] };
  /** Chi tiết đơn đang tải, hoặc một thao tác đang gửi đi. */
  loadingDetail: boolean;
  busy: boolean;
  onAction: (action: OrderAction, extra?: Record<string, unknown>) => Promise<boolean>;
  onVerifyPickup: (code: string) => Promise<boolean>;
}

/** Phần xử lý của một đơn. Đặt key theo mã đơn để ô nhập không mang sang đơn khác. */
export function OrderFulfillmentPanel({ order, loadingDetail, busy, onAction, onVerifyPickup }: Props) {
  const can = (action: OrderAction) => order.available_actions.includes(action);
  const scheduled = isScheduledMode(order.fulfillment_mode);
  const isPaidDelivery = order.fulfillment_mode === "DELIVERY" && isPaidForDelivery(order);
  const hasPlainAction = (
    [
      ...(!isPaidDelivery ? (["START_PREPARING", "PACK_READY_TO_SHIP", "MARK_DELIVERED", "MARK_DELIVERY_FAILED"] as const) : []),
      "MARK_READY_FOR_PICKUP",
      "RECHECK_HOLD",
      "CANCEL_UNPAID",
    ] as const
  ).some(can);

  return (
    <section aria-label="Xử lý đơn" className="space-y-3 border-t border-[#E3EDE7] pt-3 text-xs">
      <ol className="grid grid-cols-3 gap-2" data-testid="order-steps">
        {describeOrderSteps(order).map((step) => (
          <li key={step.label} className={cn("rounded-lg border px-2.5 py-2", STEP_TONE[step.tone])}>
            <p className="text-[11px] opacity-80">{step.label}</p>
            <p className="font-semibold">{step.value}</p>
          </li>
        ))}
      </ol>

      <p className="flex items-start gap-2 rounded-lg bg-[#F7FAF8] px-3 py-2 text-[#334155]" data-testid="order-next-step">
        <ArrowRight className="mt-0.5 h-3.5 w-3.5 shrink-0 text-[#15803D]" aria-hidden="true" />
        {describeNextStep(order, order.available_actions)}
      </p>

      {isPaidDelivery ? (
        <DeliveryThreeStepMatrix order={order} busy={busy} can={can} onAction={onAction} />
      ) : null}

      {order.supply?.schedule_overdue ? (
        <p role="status" className="flex items-start gap-2 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-amber-900">
          <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
          Đã quá ngày hẹn mà hàng chưa sẵn sàng. Hãy báo ngày nhận mới cho khách.
        </p>
      ) : null}

      {scheduled ? (
        <ScheduleBlock order={order} canPropose={can("PROPOSE_SCHEDULE")} busy={busy} onAction={onAction} />
      ) : null}

      {scheduled ? (
        order.supply ? (
          <SupplyBlock
            key={order.supply.sources.map((s) => s.location_id).join()}
            supply={order.supply}
            canSend={can("INITIATE_TRANSFER")}
            busy={busy}
            onAction={onAction}
          />
        ) : loadingDetail ? (
          <div className="h-28 animate-pulse rounded-xl bg-[#F1F5F9]" aria-label="Đang tải tình hình hàng của đơn" />
        ) : null
      ) : null}

      {can("VERIFY_PICKUP") ? <PickupCodeBlock busy={busy} onVerifyPickup={onVerifyPickup} /> : null}
      {!isPaidDelivery && can("HAND_TO_CARRIER") ? <CarrierBlock busy={busy} onAction={onAction} /> : null}

      {hasPlainAction ? (
        <div className="flex flex-wrap gap-2">
          {!isPaidDelivery && can("START_PREPARING") ? (
            <button type="button" disabled={busy} onClick={() => void onAction("START_PREPARING")} className={PLAIN}>
              Bắt đầu chuẩn bị
            </button>
          ) : null}
          {can("MARK_READY_FOR_PICKUP") ? (
            <button type="button" disabled={busy} onClick={() => void onAction("MARK_READY_FOR_PICKUP")} className={PRIMARY}>
              {order.fulfillment_status === "PICKUP_OVERDUE" ? "Gia hạn chờ khách đến nhận" : "Sẵn sàng nhận tại quầy"}
            </button>
          ) : null}
          {!isPaidDelivery && can("PACK_READY_TO_SHIP") ? (
            <button type="button" disabled={busy} onClick={() => void onAction("PACK_READY_TO_SHIP")} className={PRIMARY}>
              Đã đóng gói, chờ vận chuyển
            </button>
          ) : null}
          {!isPaidDelivery && can("MARK_DELIVERED") ? (
            <button type="button" disabled={busy} onClick={() => void onAction("MARK_DELIVERED")} className={PRIMARY}>
              Đã giao thành công
            </button>
          ) : null}
          {!isPaidDelivery && can("MARK_DELIVERY_FAILED") ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => void onAction("MARK_DELIVERY_FAILED")}
              className={`${BUTTON} border border-amber-300 bg-amber-50 text-amber-900 hover:bg-amber-100`}
            >
              Giao thất bại (chờ kiểm hàng)
            </button>
          ) : null}
          {can("RECHECK_HOLD") ? (
            <button type="button" disabled={busy} onClick={() => void onAction("RECHECK_HOLD")} className={PLAIN}>
              Kiểm tra lại hàng đang giữ
            </button>
          ) : null}
          {can("CANCEL_UNPAID") ? (
            <button
              type="button"
              disabled={busy}
              onClick={() => void onAction("CANCEL_UNPAID")}
              className={`${BUTTON} border border-red-200 bg-red-50 text-red-700 hover:bg-red-100`}
            >
              Hủy đơn chưa thanh toán
            </button>
          ) : null}
        </div>
      ) : null}

      {can("REQUEST_CANCEL") ? <CancelBlock busy={busy} onAction={onAction} /> : null}
    </section>
  );
}

/** Ma trận 3 bước đóng gói & giao hàng chuẩn Shopee dành cho đơn DELIVERY đã thanh toán. */
function DeliveryThreeStepMatrix({
  order,
  busy,
  can,
  onAction,
}: {
  order: Props["order"];
  busy: boolean;
  can: (action: OrderAction) => boolean;
  onAction: Props["onAction"];
}) {
  const id = useId();
  const [showCarrierFields, setShowCarrierFields] = useState(false);
  const [carrier, setCarrier] = useState("Giao nhận cửa hàng");
  const [tracking, setTracking] = useState("");
  const [showExceptionActions, setShowExceptionActions] = useState(false);

  const fst = order.fulfillment_status;
  const completed = order.order_status === "COMPLETED" || fst === "DELIVERED";
  const stepIndex =
    completed
      ? 4
      : fst === "HANDED_TO_CARRIER"
        ? 3
        : fst === "PACKED_READY_TO_SHIP" || fst === "DELIVERY_FAILED"
          ? 2
          : fst === "PREPARING"
            ? 1
            : 0;

  const milestones = [
    { idx: 0, num: "1", label: "Xác nhận đóng gói", icon: Package },
    { idx: 1, num: "2", label: "Đã đóng gói hàng", icon: PackageCheck },
    { idx: 2, num: "3", label: "Đang giao hàng", icon: Truck },
  ];

  return (
    <div
      data-testid="delivery-three-step-matrix"
      className="space-y-3 rounded-xl border border-[#B7E4C7] bg-[#F7FCF9] p-3.5"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-bold text-[#0B5329]">Quy trình 3 bước đóng gói &amp; giao hàng</p>
        <span className="text-[11px] font-semibold text-[#15803D]">
          {completed
            ? "Hoàn tất (3/3)"
            : stepIndex >= 3
              ? "Đã xuất giao (3/3)"
              : `Đang ở bước ${stepIndex + 1}/3`}
        </span>
      </div>

      {/* 3-step visual bar (1-col on narrow phones so zero label truncation, 3-col on >=640px) */}
      <ol className="grid grid-cols-1 gap-1.5 sm:grid-cols-3 sm:gap-2">
        {milestones.map((m) => {
          const done = stepIndex > m.idx;
          const active = stepIndex === m.idx;
          const Icon = m.icon;
          return (
            <li
              key={m.num}
              className={cn(
                "flex items-center gap-2 rounded-lg border px-2.5 py-2",
                done
                  ? "border-[#A7F3D0] bg-[#ECFDF5] text-[#065F46]"
                  : active
                    ? "border-[#15803D] bg-white text-[#0E2419] ring-1 ring-[#15803D]/30"
                    : "border-[#E2E8F0] bg-white/70 text-[#64748B]",
              )}
            >
              <span
                className={cn(
                  "flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-[11px] font-bold",
                  done
                    ? "bg-[#15803D] text-white"
                    : active
                      ? "bg-[#E9F7EE] text-[#15803D]"
                      : "bg-slate-100 text-slate-500",
                )}
              >
                {done ? <Check className="h-3.5 w-3.5" aria-hidden="true" /> : <Icon className="h-3.5 w-3.5" aria-hidden="true" />}
              </span>
              <span className="min-w-0 font-semibold sm:truncate">
                {m.num}. {m.label}
              </span>
            </li>
          );
        })}
      </ol>

      {/* Active primary action */}
      {can("START_PREPARING") ? (
        <button
          type="button"
          data-testid="btn-step-1-start-preparing"
          disabled={busy}
          onClick={() => void onAction("START_PREPARING")}
          className={`${PRIMARY} min-h-[42px] w-full text-sm shadow-xs`}
        >
          <Package className="h-4 w-4" aria-hidden="true" />
          1. Xác nhận đóng gói đơn hàng
        </button>
      ) : null}

      {can("PACK_READY_TO_SHIP") ? (
        <button
          type="button"
          data-testid="btn-step-2-pack-ready"
          disabled={busy}
          onClick={() => void onAction("PACK_READY_TO_SHIP")}
          className={`${PRIMARY} min-h-[42px] w-full text-sm shadow-xs`}
        >
          <PackageCheck className="h-4 w-4" aria-hidden="true" />
          2. Đã đóng gói hàng
        </button>
      ) : null}

      {can("HAND_TO_CARRIER") ? (
        <div className="space-y-2.5 rounded-xl border border-[#DCEEE3] bg-white p-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-[#0E2419]">
              Xuất giao bằng: <strong className="text-[#15803D]">{carrier.trim() || "Giao nhận cửa hàng"}</strong>
            </span>
            <button
              type="button"
              onClick={() => setShowCarrierFields((v) => !v)}
              className="inline-flex items-center gap-1 text-[11px] font-semibold text-[#15803D] hover:underline"
            >
              {showCarrierFields ? "Thu gọn" : "Ghi tên người giao / Mã vận đơn"}
              <ChevronDown className={cn("h-3.5 w-3.5 transition-transform", showCarrierFields && "rotate-180")} />
            </button>
          </div>
          {showCarrierFields ? (
            <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
              <label htmlFor={`${id}-carrier`} className="text-[#475569]">
                Người giao / Đơn vị vận chuyển
                <input
                  id={`${id}-carrier`}
                  value={carrier}
                  maxLength={80}
                  placeholder="Giao nhận cửa hàng"
                  onChange={(e) => setCarrier(e.target.value)}
                  className={FIELD}
                />
              </label>
              <label htmlFor={`${id}-tracking`} className="text-[#475569]">
                Mã vận đơn (không bắt buộc)
                <input
                  id={`${id}-tracking`}
                  value={tracking}
                  maxLength={80}
                  placeholder="VD: GHTK123456"
                  onChange={(e) => setTracking(e.target.value)}
                  className={FIELD}
                />
              </label>
            </div>
          ) : null}
          <button
            type="button"
            data-testid="btn-step-3-hand-to-carrier"
            disabled={busy}
            onClick={() =>
              void onAction("HAND_TO_CARRIER", {
                carrier_name: carrier.trim() || "Giao nhận cửa hàng",
                tracking_code: tracking.trim() || undefined,
              })
            }
            className={`${PRIMARY} min-h-[42px] w-full text-sm shadow-xs`}
          >
            <Truck className="h-4 w-4" aria-hidden="true" />
            3. Đang giao hàng
          </button>
        </div>
      ) : null}

      {fst === "HANDED_TO_CARRIER" ? (
        <div className="space-y-2">
          <div
            data-testid="status-waiting-customer-confirm"
            className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-emerald-200 bg-emerald-50 px-3.5 py-2.5 text-emerald-900"
          >
            <span className="inline-flex items-center gap-2 font-bold">
              <span className="h-2.5 w-2.5 rounded-full bg-emerald-600 motion-safe:animate-pulse" aria-hidden="true" />
              Đang giao hàng — Chờ khách xác nhận đã nhận
            </span>
            <button
              type="button"
              onClick={() => setShowExceptionActions((v) => !v)}
              className="text-[11px] font-semibold text-emerald-800 underline underline-offset-2"
            >
              {showExceptionActions ? "Ẩn xử lý ngoại lệ" : "Xử lý ngoại lệ"}
            </button>
          </div>
          {showExceptionActions ? (
            <div className="flex flex-wrap gap-2 pt-0.5">
              {can("MARK_DELIVERED") ? (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onAction("MARK_DELIVERED")}
                  className={PLAIN}
                >
                  Hỗ trợ xác nhận đã giao
                </button>
              ) : null}
              {can("MARK_DELIVERY_FAILED") ? (
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void onAction("MARK_DELIVERY_FAILED")}
                  className={`${BUTTON} border border-amber-300 bg-amber-50 text-amber-900 hover:bg-amber-100`}
                >
                  Báo giao chưa thành công
                </button>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}

      {completed ? (
        <div
          data-testid="status-delivery-completed"
          className="flex items-center gap-2 rounded-xl border border-[#A7F3D0] bg-[#ECFDF5] px-3.5 py-2.5 font-bold text-[#065F46]"
        >
          <CheckCircle2 className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
          Khách đã nhận hàng · Hoàn tất
        </div>
      ) : null}
    </div>
  );
}

/** Đơn đã thu tiền không hủy ngay: lập yêu cầu để kiểm hàng trước, hoàn tiền sau. */
function CancelBlock({ busy, onAction }: { busy: boolean; onAction: Props["onAction"] }) {
  const id = useId();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  if (!open) {
    return (
      <button type="button" onClick={() => setOpen(true)} className={`${BUTTON} border border-red-200 bg-white text-red-700 hover:bg-red-50`}>
        Hủy đơn đã thu tiền…
      </button>
    );
  }
  return (
    <div className="space-y-2 rounded-xl border border-red-200 bg-red-50/40 p-3" data-testid="order-request-cancel">
      <label htmlFor={id} className="block font-medium text-[#0E2419]">
        Lý do hủy
      </label>
      <input
        id={id}
        value={reason}
        maxLength={255}
        onChange={(e) => setReason(e.target.value)}
        className="w-full rounded-lg border border-[#CBD5E1] bg-white px-3 py-2 text-sm"
      />
      <p className="text-[#475569]">Đơn dừng xử lý ngay. Kiểm hàng và hoàn tiền ở trang Thanh toán &amp; Đối soát.</p>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={busy || reason.trim().length < 4}
          onClick={() => void onAction("REQUEST_CANCEL", { note_vi: reason.trim() })}
          className={`${BUTTON} bg-red-700 text-white hover:bg-red-800`}
        >
          Lập yêu cầu hủy
        </button>
        <button type="button" onClick={() => setOpen(false)} className={PLAIN}>
          Giữ đơn
        </button>
      </div>
    </div>
  );
}

function ScheduleBlock({
  order,
  canPropose,
  busy,
  onAction,
}: {
  order: Props["order"];
  canPropose: boolean;
  busy: boolean;
  onAction: Props["onAction"];
}) {
  const id = useId();
  const [readyAt, setReadyAt] = useState("");
  const [reason, setReason] = useState("");
  const [sourceId, setSourceId] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const offers = [...(order.schedule_proposals ?? [])].sort((a, b) => b.version_no - a.version_no);
  const live = offers.find((o) => o.customer_decision === "PENDING");
  // Trước khi khách trả tiền, ngày hẹn gắn với nơi gửi hàng. Chỉ những nơi gửi đủ mới chọn được.
  const sources =
    order.fulfillment_mode === "TRANSFER_PICKUP" && !isPaidForDelivery(order)
      ? (order.supply?.sources ?? []).filter((s) => s.covers_all)
      : [];

  async function send() {
    const iso = vietnamInputToIso(readyAt);
    if (!iso) return setProblem("Vui lòng chọn đủ ngày và giờ khách có thể nhận hàng.");
    if (new Date(iso).getTime() <= Date.now()) return setProblem("Ngày hẹn phải sau thời điểm hiện tại.");
    setProblem(null);
    const sent = await onAction("PROPOSE_SCHEDULE", {
      proposed_ready_at: iso,
      note_vi: reason.trim() || undefined,
      source_location_id: sourceId || undefined,
    });
    if (sent) {
      setReadyAt("");
      setReason("");
    }
  }

  return (
    <div className="space-y-3 rounded-xl border border-[#E3EDE7] p-3" data-testid="order-schedule">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="flex items-center gap-1.5 font-semibold text-[#0E2419]">
          <CalendarClock className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
          Ngày hẹn nhận hàng
        </h4>
        <span className={order.promised_ready_at ? "font-semibold text-[#0B5329]" : "text-[#64748B]"}>
          {order.promised_ready_at ? `Đã chốt: ${formatDateTimeVi(order.promised_ready_at)}` : "Chưa chốt"}
        </span>
      </div>

      {live ? (
        <p className="rounded-lg border border-blue-200 bg-blue-50 px-3 py-2 text-blue-900">
          Đã gửi lần {live.version_no}: <strong>{formatDateTimeVi(live.proposed_ready_at)}</strong>.{" "}
          {live.can_respond && live.respond_by
            ? `Khách trả lời trước ${formatDateTimeVi(live.respond_by)}.`
            : `${describeOfferDecision(live)}.`}
        </p>
      ) : null}

      {canPropose ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void send();
          }}
          className="space-y-2"
        >
          <div className="grid gap-2 sm:grid-cols-2">
            <label htmlFor={`${id}-at`} className="block text-[#475569]">
              {order.promised_ready_at || live ? "Ngày giờ mới" : "Ngày giờ khách nhận được"}
              <input
                id={`${id}-at`}
                type="datetime-local"
                value={readyAt}
                min={toVietnamInput(new Date())}
                onChange={(e) => setReadyAt(e.target.value)}
                aria-describedby={problem ? `${id}-problem` : undefined}
                aria-invalid={problem ? true : undefined}
                className={FIELD}
              />
            </label>
            {sources.length > 0 ? (
              <label htmlFor={`${id}-from`} className="block text-[#475569]">
                Nơi gửi hàng
                <select id={`${id}-from`} value={sourceId} onChange={(e) => setSourceId(e.target.value)} className={FIELD}>
                  <option value="">Hệ thống chọn nơi còn đủ</option>
                  {sources.map((s) => (
                    <option key={s.location_id} value={s.location_id}>
                      {s.location_name} (còn {formatNumberVi(s.available)})
                    </option>
                  ))}
                </select>
              </label>
            ) : null}
          </div>
          <label htmlFor={`${id}-why`} className="block text-[#475569]">
            Lời nhắn cho khách (không bắt buộc)
            <input id={`${id}-why`} value={reason} maxLength={300} onChange={(e) => setReason(e.target.value)} className={FIELD} />
          </label>
          {problem ? (
            <p id={`${id}-problem`} role="alert" className="font-medium text-red-700">
              {problem}
            </p>
          ) : null}
          <button type="submit" disabled={busy} className={order.promised_ready_at ? PLAIN : PRIMARY}>
            {order.promised_ready_at || live ? "Gửi ngày hẹn mới" : "Gửi ngày hẹn cho khách"}
          </button>
        </form>
      ) : null}

      {offers.length > (live ? 1 : 0) ? (
        <ul className="space-y-1 border-t border-[#F1F5F9] pt-2 text-[#475569]">
          {offers
            .filter((o) => o !== live)
            .map((o) => (
              <li key={o.schedule_id} className="flex flex-wrap justify-between gap-x-3">
                <span>
                  Lần {o.version_no} · {formatDateTimeVi(o.proposed_ready_at)}
                </span>
                <span className="font-medium">{describeOfferDecision(o)}</span>
              </li>
            ))}
        </ul>
      ) : null}
    </div>
  );
}

function SupplyBlock({
  supply,
  canSend,
  busy,
  onAction,
}: {
  supply: OrderSupply;
  canSend: boolean;
  busy: boolean;
  onAction: Props["onAction"];
}) {
  const id = useId();
  const usable = supply.sources.filter((s) => s.covers_all);
  const [sourceId, setSourceId] = useState((usable.find((s) => s.is_agreed_source) ?? usable[0])?.location_id ?? "");
  const receipts = [...new Set(supply.lines.flatMap((l) => l.goods_receipts))];

  return (
    <div className="space-y-3 rounded-xl border border-[#E3EDE7] p-3" data-testid="order-supply">
      <h4 className="flex items-center gap-1.5 font-semibold text-[#0E2419]">
        <Truck className="h-4 w-4 text-[#15803D]" aria-hidden="true" />
        Hàng cho đơn này
      </h4>
      <ul className="space-y-2">
        {supply.lines.map((l) => (
          <li key={l.sku} className="rounded-lg bg-[#F7FAF8] px-3 py-2">
            <p className="font-medium text-[#0E2419]">{l.product_name}</p>
            <dl className="mt-1.5 grid grid-cols-4 gap-2 tabular-nums">
              {(
                [
                  ["Cần", l.needed, "text-[#0E2419]"],
                  ["Đang chuyển", l.on_the_way, "text-blue-800"],
                  [l.issued ? "Đã giao khách" : "Giữ tại quầy", l.issued || l.held_here, "text-[#0B5329]"],
                  ["Còn thiếu", l.missing, l.missing ? "text-amber-800" : "text-[#475569]"],
                ] as const
              ).map(([label, value, tone]) => (
                <div key={label}>
                  <dt className="text-[11px] text-[#64748B]">{label}</dt>
                  <dd className={cn("text-sm font-semibold", tone)}>{formatNumberVi(value)}</dd>
                </div>
              ))}
            </dl>
            {l.held_at_source > 0 ? (
              <p className="mt-1 text-[#475569]">
                Đang giữ {formatNumberVi(l.held_at_source)} {l.unit ?? ""} ở nơi gửi, chưa xuất kho.
              </p>
            ) : null}
          </li>
        ))}
      </ul>

      {supply.transfers.map((t) => {
        const meta = getTransferStatusMeta(t.status);
        return (
          <div key={t.transfer_id} className="rounded-lg border border-[#E3EDE7] px-3 py-2">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <Link
                href={`/inventory?tab=transfers&transfer=${encodeURIComponent(t.transfer_id)}`}
                className={`rounded font-mono font-semibold text-[#15803D] underline underline-offset-2 ${FOCUS}`}
              >
                {t.transfer_code}
              </Link>
              <span className={cn("rounded-full px-2 py-0.5 text-[11px] font-semibold", TRANSFER_TONE[meta.variant] ?? TRANSFER_TONE.neutral)}>
                {meta.label}
              </span>
            </div>
            <p className="mt-1 text-[#475569] tabular-nums">
              Từ {t.source_name} · yêu cầu {formatNumberVi(t.requested)} · đã gửi {formatNumberVi(t.dispatched)} · đã nhận{" "}
              {formatNumberVi(t.received)}
              {t.returned ? ` · trả về nơi gửi ${formatNumberVi(t.returned)}` : ""}
              {t.lost ? ` · hao hụt ${formatNumberVi(t.lost)}` : ""}
            </p>
          </div>
        );
      })}

      {receipts.length > 0 ? (
        <p className="text-[#475569]">
          Hàng nhập từ phiếu nhận{" "}
          <Link href="/purchasing?tab=receipts" className={`rounded font-mono font-semibold text-[#15803D] underline underline-offset-2 ${FOCUS}`}>
            {receipts.join(", ")}
          </Link>
        </p>
      ) : null}

      {canSend ? (
        usable.length > 0 ? (
          <div className="flex flex-wrap items-end gap-2">
            <label htmlFor={`${id}-source`} className="min-w-[180px] flex-1 text-[#475569]">
              Chuyển hàng từ
              <select id={`${id}-source`} value={sourceId} onChange={(e) => setSourceId(e.target.value)} className={FIELD}>
                {usable.map((s) => (
                  <option key={s.location_id} value={s.location_id}>
                    {s.location_name}
                    {s.is_agreed_source ? " (đang giữ hàng)" : ` (còn ${formatNumberVi(s.available)})`}
                  </option>
                ))}
              </select>
            </label>
            <button
              type="button"
              disabled={busy || !sourceId}
              onClick={() => void onAction("INITIATE_TRANSFER", { source_location_id: sourceId })}
              className={PRIMARY}
            >
              Lập phiếu chuyển
            </button>
          </div>
        ) : (
          <p className="rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-amber-900">
            {supply.sources.length > 0
              ? `Chưa nơi nào gửi đủ số còn thiếu: ${supply.sources.map((s) => `${s.location_name} còn ${formatNumberVi(s.available)}`).join(", ")}.`
              : "Tài khoản này không được xuất kho ở nơi gửi. Hãy nhờ người phụ trách kho nơi gửi lập phiếu chuyển."}
          </p>
        )
      ) : null}
    </div>
  );
}

function PickupCodeBlock({ busy, onVerifyPickup }: { busy: boolean; onVerifyPickup: Props["onVerifyPickup"] }) {
  const id = useId();
  const [code, setCode] = useState("");
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        if (code.trim()) void onVerifyPickup(code.trim()).then((done) => done && setCode(""));
      }}
      className="rounded-xl border border-[#B7E4C7] bg-[#E9F7EE] p-3"
    >
      <label htmlFor={id} className="flex items-center gap-1.5 font-semibold text-[#0B5329]">
        <KeyRound className="h-3.5 w-3.5" aria-hidden="true" />
        Mã nhận hàng của khách
      </label>
      <div className="mt-2 flex gap-2">
        <input
          id={id}
          value={code}
          autoComplete="off"
          onChange={(e) => setCode(e.target.value.toUpperCase())}
          placeholder="Mã 8 ký tự"
          className={`min-h-[38px] min-w-0 flex-1 rounded-lg border border-[#B7E4C7] bg-white px-3 py-1.5 font-mono ${FOCUS}`}
        />
        <button type="submit" disabled={busy || !code.trim()} className={PRIMARY}>
          Xác nhận bàn giao
        </button>
      </div>
    </form>
  );
}

function CarrierBlock({ busy, onAction }: { busy: boolean; onAction: Props["onAction"] }) {
  const id = useId();
  const [carrier, setCarrier] = useState("");
  const [tracking, setTracking] = useState("");
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        void onAction("HAND_TO_CARRIER", { carrier_name: carrier.trim(), tracking_code: tracking.trim() });
      }}
      className="space-y-2 rounded-xl border border-[#E3EDE7] p-3"
    >
      <p className="font-semibold text-[#0E2419]">Bàn giao đơn vị vận chuyển</p>
      <div className="grid grid-cols-2 gap-2">
        <label htmlFor={`${id}-carrier`} className="text-[#475569]">
          Đơn vị giao vận
          <input id={`${id}-carrier`} value={carrier} maxLength={80} onChange={(e) => setCarrier(e.target.value)} className={FIELD} />
        </label>
        <label htmlFor={`${id}-tracking`} className="text-[#475569]">
          Mã vận đơn
          <input id={`${id}-tracking`} value={tracking} maxLength={80} onChange={(e) => setTracking(e.target.value)} className={FIELD} />
        </label>
      </div>
      <button type="submit" disabled={busy} className={PRIMARY}>
        Cập nhật đang giao
      </button>
    </form>
  );
}
