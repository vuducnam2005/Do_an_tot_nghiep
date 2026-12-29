import type { PublicVoucherItem } from "./api";

export interface LixiEnvelope {
  word: string;
  wish: string;
}

/** The five envelopes, in ring order. */
export const LIXI_ENVELOPES: readonly LixiEnvelope[] = [
  { word: "Phúc", wish: "Phúc đầy nhà, tiếng cười rộn ràng suốt năm Đinh Mùi." },
  { word: "Lộc", wish: "Lộc về theo từng giỏ hàng, đủ đầy từ đầu năm đến cuối năm." },
  { word: "Thọ", wish: "Ông bà mạnh khỏe, sống vui bên con cháu, xuân này nối xuân sau." },
  { word: "An", wish: "Nhà cửa bình an, đi đâu cũng thuận, về đâu cũng ấm." },
  { word: "Khang", wish: "Thân khỏe, tâm vui, việc làm hanh thông cả năm Đinh Mùi." },
];

export const LIXI_STEP_DEG = 360 / LIXI_ENVELOPES.length;

/** Which envelope faces the viewer when the ring has been turned by `ringDeg`. */
export function envelopeAtFront(ringDeg: number): number {
  const count = LIXI_ENVELOPES.length;
  return ((Math.round(-ringDeg / LIXI_STEP_DEG) % count) + count) % count;
}

/** The nearest angle at which an envelope looks straight at the viewer. */
export function settledRingAngle(ringDeg: number): number {
  return Math.round(ringDeg / LIXI_STEP_DEG) * LIXI_STEP_DEG;
}

/** The nearest ring angle that brings `index` to the front, going the short way round. */
export function ringAngleFor(index: number, fromDeg: number): number {
  const target = -index * LIXI_STEP_DEG;
  return target + Math.round((fromDeg - target) / 360) * 360;
}

export function canStillClaim(voucher: PublicVoucherItem, nowMs: number): boolean {
  return (
    voucher.claim_state === "CAN_CLAIM" &&
    !voucher.is_exhausted &&
    !(new Date(voucher.ends_at).getTime() <= nowMs)
  );
}

/**
 * One real voucher the customer has not saved yet. Another one than last time is preferred, so
 * opening a second envelope brings something new while the shop still has more than one.
 */
export function pickLuckyVoucher(
  vouchers: readonly PublicVoucherItem[],
  nowMs: number,
  lastCode: string | null = null,
  random: () => number = Math.random,
): PublicVoucherItem | null {
  const open = vouchers.filter((voucher) => canStillClaim(voucher, nowMs));
  const fresh = open.filter((voucher) => voucher.coupon_code !== lastCode);
  const pool = fresh.length > 0 ? fresh : open;
  return pool[Math.min(pool.length - 1, Math.floor(random() * pool.length))] ?? null;
}

// The stage opens from the header, the home page, the pill rail and the voucher page.
const listeners = new Set<() => void>();
let stageOpen = false;

export function isLixiStageOpen(): boolean {
  return stageOpen;
}

export function setLixiStageOpen(open: boolean): void {
  if (stageOpen === open) return;
  stageOpen = open;
  listeners.forEach((notify) => notify());
}

export function subscribeLixiStage(notify: () => void): () => void {
  listeners.add(notify);
  return () => {
    listeners.delete(notify);
  };
}
