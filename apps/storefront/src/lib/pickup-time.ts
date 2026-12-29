/**
 * Pickup readiness estimate for a store, computed from the store configuration published by the Backend
 * (`open_time_hhmm`, `close_time_hhmm`, `order_cutoff_hhmm`, `prep_time_minutes`, `accepting_new_orders`).
 *
 * Rules (Asia/Ho_Chi_Minh, UTC+7, no DST):
 * - Store paused (`accepting_new_orders === false`) -> PAUSED.
 * - Before opening time -> ready at opening + prep time, today.
 * - Between opening and order cut-off, and the preparation can finish before closing time -> now + prep time
 *   (rounded up to the next 5 minutes), today.
 * - Otherwise (after cut-off or preparation cannot finish before closing) -> opening + prep time, tomorrow.
 *
 * The result is an estimate for display only; the Backend remains the source of truth for orders.
 */

export interface PickupScheduleInput {
  open_time_hhmm: string;
  close_time_hhmm: string;
  order_cutoff_hhmm: string;
  prep_time_minutes: number;
  accepting_new_orders?: boolean;
}

export type PickupEstimateKind = "TODAY" | "TOMORROW" | "PAUSED" | "UNKNOWN";

export interface PickupEstimate {
  kind: PickupEstimateKind;
  prepMinutes: number;
  readyHhmm: string | null;
  /** Short label, e.g. "Nhận từ 14:35 hôm nay". */
  label: string;
  /** One-line explanation of how the time was computed. */
  detail: string;
}

const VN_OFFSET_MINUTES = 7 * 60;
const MINUTES_PER_DAY = 24 * 60;

export function parseHhmm(raw: string | null | undefined): number | null {
  const m = /^(\d{1,2}):(\d{2})$/.exec((raw ?? "").trim());
  if (!m) return null;
  const h = Number(m[1]);
  const min = Number(m[2]);
  if (h > 23 || min > 59) return null;
  return h * 60 + min;
}

export function formatHhmm(totalMinutes: number): string {
  const norm = ((Math.round(totalMinutes) % MINUTES_PER_DAY) + MINUTES_PER_DAY) % MINUTES_PER_DAY;
  const h = Math.floor(norm / 60);
  const m = norm % 60;
  return `${String(h).padStart(2, "0")}:${String(m).padStart(2, "0")}`;
}

export function vietnamMinuteOfDay(now: Date): number {
  const utcMinutes = now.getUTCHours() * 60 + now.getUTCMinutes();
  return (utcMinutes + VN_OFFSET_MINUTES) % MINUTES_PER_DAY;
}

function roundUpTo5(minutes: number): number {
  return Math.ceil(minutes / 5) * 5;
}

export function estimatePickupReady(
  store: PickupScheduleInput,
  now: Date,
  prepOverrideMinutes?: number | null,
): PickupEstimate {
  const prep = Math.max(0, Math.round(prepOverrideMinutes ?? store.prep_time_minutes ?? 0));
  if (store.accepting_new_orders === false) {
    return {
      kind: "PAUSED",
      prepMinutes: prep,
      readyHhmm: null,
      label: "Tạm ngưng nhận đơn",
      detail: "Cơ sở đang tạm ngưng nhận đơn trực tuyến.",
    };
  }
  const open = parseHhmm(store.open_time_hhmm);
  const close = parseHhmm(store.close_time_hhmm);
  const cutoff = parseHhmm(store.order_cutoff_hhmm);
  if (open === null || close === null || cutoff === null || close <= open) {
    return {
      kind: "UNKNOWN",
      prepMinutes: prep,
      readyHhmm: null,
      label: `Chuẩn bị khoảng ${prep} phút`,
      detail: "Chưa có đủ giờ mở cửa để tính giờ nhận hàng.",
    };
  }

  const nowMin = vietnamMinuteOfDay(now);
  const openHhmm = formatHhmm(open);
  const cutoffHhmm = formatHhmm(cutoff);

  if (nowMin < open) {
    const ready = open + prep;
    return {
      kind: "TODAY",
      prepMinutes: prep,
      readyHhmm: formatHhmm(ready),
      label: `Nhận từ ${formatHhmm(ready)} hôm nay`,
      detail: `Cửa hàng mở lúc ${openHhmm}, cần ${prep} phút chuẩn bị.`,
    };
  }

  const readyToday = roundUpTo5(nowMin + prep);
  if (nowMin <= cutoff && readyToday <= close) {
    return {
      kind: "TODAY",
      prepMinutes: prep,
      readyHhmm: formatHhmm(readyToday),
      label: `Nhận từ ${formatHhmm(readyToday)} hôm nay`,
      detail: `Đặt ngay bây giờ, cửa hàng cần ${prep} phút chuẩn bị (chốt đơn ${cutoffHhmm}).`,
    };
  }

  const readyTomorrow = open + prep;
  return {
    kind: "TOMORROW",
    prepMinutes: prep,
    readyHhmm: formatHhmm(readyTomorrow),
    label: `Nhận từ ${formatHhmm(readyTomorrow)} ngày mai`,
    detail: `Đã qua giờ chốt đơn ${cutoffHhmm} hôm nay; cửa hàng mở lại lúc ${openHhmm}.`,
  };
}
