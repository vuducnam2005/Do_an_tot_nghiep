"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type KeyboardEvent as ReactKeyboardEvent,
  type PointerEvent as ReactPointerEvent,
} from "react";
import { createPortal } from "react-dom";
import { ChevronLeft, ChevronRight, Loader2, RefreshCw, X } from "lucide-react";
import {
  StorefrontApiError,
  sfFetch,
  type PublicVoucherClaimResponse,
  type PublicVoucherItem,
  type PublicVoucherWalletResponse,
} from "@/lib/api";
import {
  playLixi3DUnfoldAndCoinSound,
  playTetDanTranhGlissando,
  primeSoundEngine,
} from "@/lib/sound-effects";
import {
  LIXI_ENVELOPES,
  LIXI_STEP_DEG,
  envelopeAtFront,
  pickLuckyVoucher,
  ringAngleFor,
  settledRingAngle,
} from "@/lib/tet-lixi";
import { useCelebration } from "./celebration-fireworks-provider";
import { PENDING_VOUCHER_CLAIM_KEY, useStorefront } from "./storefront-provider";
import { TetLuckyGoat } from "./tet-lucky-goat";
import { useReducedMotion } from "./use-reduced-motion";

const DRAG_DEG_PER_PX = 0.42;
/** A pointer that rested this long before letting go gives the ring no push. */
const HELD_STILL_MS = 90;
/** Movement that turns a press into a drag, so a slightly shaky tap still selects an envelope. */
const DRAG_FROM_PX = 6;
const FRICTION = 0.94;
const SETTLE_BELOW_DEG = 0.6;

/** The opening, in ms from the press: come forward, three soft shakes, flap, card, greeting. */
const OPENING = { shake: 420, flap: 1340, card: 1880, greet: 2450 } as const;

/** From here on the stage hides the page completely (animation lixi-fade, 260 ms). */
const FADE_IN_MS = 320;

type Phase = "choose" | "lift" | "shake" | "flap" | "card" | "greet";
type VoucherLoad = "loading" | "ready" | "error";
type ClaimState = { status: "idle" | "busy" | "saved" } | { status: "failed"; message: string };

const PHASE_ORDER: Phase[] = ["choose", "lift", "shake", "flap", "card", "greet"];

function claimErrorText(error: unknown): string {
  if (!(error instanceof StorefrontApiError)) return "Không thể lưu voucher lúc này. Vui lòng thử lại.";
  if (error.code === "VOUCHER_EXHAUSTED" || error.status === 409) {
    return "Mã này vừa hết lượt phát hành. Mời bạn chọn một phong bao khác.";
  }
  if (error.code === "VOUCHER_EXPIRED" || error.status === 410) {
    return "Voucher này vừa hết hạn. Mời bạn chọn một phong bao khác.";
  }
  return error.message;
}

function Envelope({ word }: { word: string }) {
  return (
    <>
      <span className="lixi-back" />
      <span className="lixi-lining" />
      <span className="lixi-peek">
        <i>Đinh Mùi</i>
        <b>2027</b>
      </span>
      <span className="lixi-body" />
      <span className="lixi-frame">
        <span className="lixi-coin" />
        <span className="lixi-word">{word}</span>
        <span className="lixi-year">Xuân Đinh Mùi</span>
      </span>
      <span className="lixi-holo" />
      <span className="lixi-flap">
        <span className="lixi-flap-front" />
        <span className="lixi-flap-back" />
      </span>
      <span className="lixi-shade" />
    </>
  );
}

export function Tet3DLixiCarouselModal({ onClose }: { onClose: () => void }) {
  const router = useRouter();
  const pathname = usePathname();
  const { customer, selectedLocationId, bumpVoucherRefresh } = useStorefront();
  const { fireConfettiBurst, fireTetFireworks } = useCelebration();
  const reducedMotion = useReducedMotion();

  const [vouchers, setVouchers] = useState<PublicVoucherItem[]>([]);
  const [load, setLoad] = useState<VoucherLoad>("loading");
  const [loadTick, setLoadTick] = useState(0);
  const [front, setFront] = useState(0);
  const [phase, setPhase] = useState<Phase>("choose");
  const [gift, setGift] = useState<PublicVoucherItem | null>(null);
  const [claim, setClaim] = useState<ClaimState>({ status: "idle" });

  const dialogRef = useRef<HTMLDivElement | null>(null);
  const ringRef = useRef<HTMLDivElement | null>(null);
  const openButtonRef = useRef<HTMLButtonElement | null>(null);
  const claimButtonRef = useRef<HTMLButtonElement | null>(null);
  const cardRef = useRef<HTMLDivElement | null>(null);
  const spinRef = useRef({ angle: 0, speed: 0, target: null as number | null, raf: 0, last: 0 });
  const dragRef = useRef<{ id: number; startX: number; lastX: number; lastAt: number; moved: boolean } | null>(null);
  const lastCodeRef = useRef<string | null>(null);
  const openedRef = useRef(false);
  const timersRef = useRef<number[]>([]);

  const envelope = LIXI_ENVELOPES[front];
  const past = (step: Phase) => PHASE_ORDER.indexOf(phase) >= PHASE_ORDER.indexOf(step);

  useEffect(() => {
    playTetDanTranhGlissando();
  }, []);

  const drawVoucher = useCallback((from: PublicVoucherItem[]) => {
    const picked = pickLuckyVoucher(from, Date.now(), lastCodeRef.current);
    lastCodeRef.current = picked?.coupon_code ?? null;
    setGift(picked);
  }, []);

  useEffect(() => {
    const ctrl = new AbortController();
    const qs = new URLSearchParams({ subtotal_vnd: "0" });
    if (selectedLocationId) qs.set("location_id", selectedLocationId);
    sfFetch<PublicVoucherWalletResponse>(`vouchers?${qs.toString()}`, { signal: ctrl.signal })
      .then((res) => {
        if (ctrl.signal.aborted) return;
        setVouchers(res.vouchers);
        setLoad("ready");
        // On a slow connection the envelope may already be open and waiting for its voucher.
        if (openedRef.current) drawVoucher(res.vouchers);
      })
      .catch(() => {
        if (!ctrl.signal.aborted) setLoad("error");
      });
    return () => ctrl.abort();
  }, [selectedLocationId, loadTick, drawVoucher]);

  // Declared before the dialog manners: the page has to be back before the focus returns to its opener.
  useEffect(() => {
    const root = document.documentElement;
    const timer = window.setTimeout(() => {
      root.dataset.lixiCovers = "";
    }, FADE_IN_MS);
    return () => {
      window.clearTimeout(timer);
      delete root.dataset.lixiCovers;
    };
  }, []);

  // Dialog manners: focus moves in and comes back out, Tab stays inside, the page does not scroll.
  useEffect(() => {
    const opener = document.activeElement;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    openButtonRef.current?.focus({ preventScroll: true });
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        onClose();
        return;
      }
      if (event.key !== "Tab" || !dialogRef.current) return;
      const stops = Array.from(
        dialogRef.current.querySelectorAll<HTMLElement>("a[href], button:not([disabled])"),
      ).filter((el) => el.offsetParent !== null);
      const first = stops[0];
      const last = stops.at(-1);
      if (!first || !last) return;
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    // The phone's back gesture leaves the stage together with the page under it.
    window.addEventListener("popstate", onClose);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("popstate", onClose);
      document.body.style.overflow = previousOverflow;
      if (opener instanceof HTMLElement && opener.isConnected) opener.focus({ preventScroll: true });
    };
  }, [onClose]);

  /** Writes the ring angle to CSS; every envelope is placed and shaded from it. */
  const paintRing = useCallback((angle: number) => {
    const ring = ringRef.current;
    if (!ring) return;
    ring.style.setProperty("--ring-angle", `${angle.toFixed(2)}deg`);
    ring.querySelectorAll<HTMLElement>(".lixi-slot").forEach((slot, i) => {
      const turn = ((i * LIXI_STEP_DEG + angle) * Math.PI) / 180;
      slot.style.setProperty("--face", Math.cos(turn).toFixed(3));
      slot.style.setProperty("--side", Math.sin(turn).toFixed(3));
    });
    setFront(envelopeAtFront(angle));
  }, []);

  const runRing = useCallback(() => {
    const spin = spinRef.current;
    if (spin.raf !== 0) return;
    spin.last = performance.now();
    const step = (now: number) => {
      const dt = Math.min(3, (now - spin.last) / (1000 / 60));
      spin.last = now;
      if (spin.target === null) {
        spin.angle += spin.speed * dt;
        spin.speed *= FRICTION ** dt;
        if (Math.abs(spin.speed) < SETTLE_BELOW_DEG) spin.target = settledRingAngle(spin.angle + spin.speed * 4);
      } else {
        // Critically damped glide into place: no overshoot, no hard stop.
        const gap = spin.target - spin.angle;
        spin.angle += gap * (1 - 0.86 ** dt);
        if (Math.abs(gap) < 0.05) {
          spin.angle = spin.target;
          spin.raf = 0;
          paintRing(spin.angle);
          return;
        }
      }
      paintRing(spin.angle);
      spin.raf = window.requestAnimationFrame(step);
    };
    spin.raf = window.requestAnimationFrame(step);
  }, [paintRing]);

  const turnTo = useCallback(
    (angle: number) => {
      const spin = spinRef.current;
      spin.speed = 0;
      spin.target = angle;
      if (reducedMotion) {
        spin.angle = angle;
        paintRing(angle);
      } else {
        runRing();
      }
    },
    [paintRing, reducedMotion, runRing],
  );

  const turnBy = (steps: number) => {
    const spin = spinRef.current;
    turnTo(settledRingAngle(spin.target ?? spin.angle) - steps * LIXI_STEP_DEG);
  };

  useEffect(() => {
    paintRing(0);
    const spin = spinRef.current;
    const timers = timersRef.current;
    return () => {
      window.cancelAnimationFrame(spin.raf);
      spin.raf = 0;
      timers.forEach((timer) => window.clearTimeout(timer));
      timers.length = 0;
    };
  }, [paintRing]);

  const onPointerDown = (event: ReactPointerEvent<HTMLDivElement>) => {
    if (phase !== "choose" || event.button !== 0) return;
    dragRef.current = { id: event.pointerId, startX: event.clientX, lastX: event.clientX, lastAt: event.timeStamp, moved: false };
  };
  const onPointerMove = (event: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    if (!drag || drag.id !== event.pointerId) return;
    if (!drag.moved) {
      if (Math.abs(event.clientX - drag.startX) < DRAG_FROM_PX) return;
      drag.moved = true;
      event.currentTarget.setPointerCapture(event.pointerId);
      const spin = spinRef.current;
      window.cancelAnimationFrame(spin.raf);
      spin.raf = 0;
      spin.target = null;
    }
    const delta = (event.clientX - drag.lastX) * DRAG_DEG_PER_PX;
    drag.lastX = event.clientX;
    drag.lastAt = event.timeStamp;
    const spin = spinRef.current;
    spin.angle += delta;
    // A running average, so one jerky event at the end does not decide the whole spin.
    spin.speed = Math.max(-16, Math.min(16, spin.speed * 0.6 + delta * 0.4));
    paintRing(spin.angle);
  };
  const onPointerEnd = (event: ReactPointerEvent<HTMLDivElement>) => {
    const drag = dragRef.current;
    dragRef.current = null;
    if (!drag?.moved || drag.id !== event.pointerId) return;
    // Held still before letting go: the ring stays where it was put.
    if (event.timeStamp - drag.lastAt > HELD_STILL_MS) spinRef.current.speed = 0;
    runRing();
    // The click that follows a drag must not open the envelope under the finger.
    const swallow = (click: MouseEvent) => {
      click.stopPropagation();
      click.preventDefault();
    };
    window.addEventListener("click", swallow, { capture: true, once: true });
    window.setTimeout(() => window.removeEventListener("click", swallow, { capture: true }), 60);
  };

  const showGift = useCallback(() => {
    setPhase("greet");
    fireConfettiBurst({ x: window.innerWidth / 2, y: window.innerHeight * 0.42 }, { silent: true, coins: true });
    fireTetFireworks("lucky", { x: window.innerWidth / 2, y: window.innerHeight * 0.62 });
  }, [fireConfettiBurst, fireTetFireworks]);

  const openEnvelope = () => {
    if (phase !== "choose") return;
    primeSoundEngine();
    openedRef.current = true;
    setClaim({ status: "idle" });
    turnTo(settledRingAngle(spinRef.current.target ?? spinRef.current.angle));
    if (load === "ready") drawVoucher(vouchers);
    if (reducedMotion) {
      playLixi3DUnfoldAndCoinSound();
      setPhase("greet");
      return;
    }
    setPhase("lift");
    const at = (ms: number, run: () => void) => timersRef.current.push(window.setTimeout(run, ms));
    at(OPENING.shake, () => setPhase("shake"));
    at(OPENING.flap, () => {
      setPhase("flap");
      playLixi3DUnfoldAndCoinSound();
    });
    at(OPENING.card, () => setPhase("card"));
    at(OPENING.greet, showGift);
  };

  useEffect(() => {
    if (phase === "greet") (claimButtonRef.current ?? cardRef.current)?.focus({ preventScroll: true });
  }, [phase, gift]);

  const chooseAnother = () => {
    openedRef.current = false;
    setGift(null);
    setClaim({ status: "idle" });
    setPhase("choose");
    turnBy(1);
    window.setTimeout(() => openButtonRef.current?.focus({ preventScroll: true }), 0);
  };

  const claimGift = async () => {
    if (!gift || claim.status === "busy") return;
    if (!customer) {
      try {
        window.sessionStorage.setItem(PENDING_VOUCHER_CLAIM_KEY, gift.coupon_code);
      } catch {
        // Storage can be blocked; the customer can still save the voucher after signing in.
      }
      onClose();
      router.push(`/login?next=${encodeURIComponent(pathname || "/")}`);
      return;
    }
    primeSoundEngine();
    setClaim({ status: "busy" });
    try {
      const res = await sfFetch<PublicVoucherClaimResponse>(
        `vouchers/${encodeURIComponent(gift.coupon_code)}/claim`,
        { method: "POST" },
      );
      setVouchers((list) =>
        list.map((v) => (v.coupon_code === gift.coupon_code ? { ...v, claim_state: res.claim_state } : v)),
      );
      setClaim({ status: "saved" });
      fireConfettiBurst(claimButtonRef.current, { coins: true });
      fireTetFireworks("lucky", claimButtonRef.current);
      bumpVoucherRefresh();
    } catch (error) {
      setClaim({ status: "failed", message: claimErrorText(error) });
      if (error instanceof StorefrontApiError && [409, 410].includes(error.status)) {
        setVouchers((list) =>
          list.map((v) => (v.coupon_code === gift.coupon_code ? { ...v, is_exhausted: true } : v)),
        );
      }
    }
  };

  const onStageKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (phase !== "choose" || (event.key !== "ArrowLeft" && event.key !== "ArrowRight")) return;
    event.preventDefault();
    turnBy(event.key === "ArrowRight" ? 1 : -1);
  };

  const savedCount = vouchers.filter((v) => v.claim_state === "SAVED").length;

  return createPortal(
    <div
      ref={dialogRef}
      role="dialog"
      aria-modal="true"
      aria-labelledby="sf-lixi-title"
      data-testid="sf-lixi-modal"
      data-phase={phase}
      className="lixi-stage"
      onKeyDown={onStageKeyDown}
    >
      <button type="button" aria-label="Đóng sân khấu hái lộc" onClick={onClose} className="lixi-close">
        <X className="h-5 w-5" aria-hidden="true" />
      </button>

      <TetLuckyGoat />

      <header className="lixi-heading">
        <h2 id="sf-lixi-title">Hái Lộc Đầu Xuân</h2>
        <p>
          {phase === "choose"
            ? "Xoay vòng, chọn phong bao bạn ưng ý rồi mở lộc."
            : past("greet")
              ? "Lộc xuân đã về tay bạn."
              : "Đang mở phong bao…"}
        </p>
      </header>

      {past("greet") ? (
        <div
          ref={cardRef}
          tabIndex={-1}
          data-testid="sf-lixi-gift"
          className="lixi-gift"
          aria-live="polite"
        >
          <p className="lixi-gift-word">{envelope.word}</p>
          <p className="lixi-gift-wish">{envelope.wish}</p>

          {load === "loading" ? (
            <p className="lixi-gift-status">
              <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
              Đang lấy voucher của cửa hàng…
            </p>
          ) : load === "error" ? (
            <div className="space-y-3 text-center">
              <p className="lixi-gift-status">Chưa tải được voucher. Kiểm tra kết nối rồi thử lại.</p>
              <button
                type="button"
                onClick={() => {
                  setLoad("loading");
                  setLoadTick((tick) => tick + 1);
                }}
                className="tet-gold-button"
              >
                <RefreshCw className="h-4 w-4" aria-hidden="true" />
                Tải lại voucher
              </button>
            </div>
          ) : gift ? (
            <>
              <div className="lixi-ticket" data-testid="sf-lixi-voucher">
                <span className="lixi-ticket-badge">{gift.discount_badge_vi}</span>
                <div className="min-w-0 flex-1 text-left">
                  <p className="lixi-ticket-title">{gift.title}</p>
                  <p className="lixi-ticket-note">{gift.condition_summary_vi}</p>
                  {gift.condition_summary_vi.includes(gift.end_date_display) ? null : (
                    <p className="lixi-ticket-note">Hạn dùng {gift.end_date_display}</p>
                  )}
                  <p className="lixi-ticket-code">{gift.coupon_code}</p>
                </div>
              </div>
              {claim.status === "saved" ? (
                <>
                  <p className="lixi-gift-status font-bold" role="status">
                    Voucher đã nằm trong ví của bạn.
                  </p>
                  <div className="flex flex-wrap justify-center gap-2.5">
                    <Link href="/products" onClick={onClose} className="tet-gold-button">
                      Mua sắm ngay
                    </Link>
                    <button type="button" onClick={chooseAnother} className="tet-ghost-button">
                      Mở phong bao khác
                    </button>
                  </div>
                </>
              ) : (
                <>
                  {claim.status === "failed" ? (
                    <p role="alert" className="lixi-gift-error">
                      {claim.message}
                    </p>
                  ) : null}
                  <button
                    ref={claimButtonRef}
                    type="button"
                    data-testid="sf-lixi-claim"
                    disabled={claim.status === "busy"}
                    onClick={() => void claimGift()}
                    className="tet-gold-button w-full"
                  >
                    {claim.status === "busy" ? (
                      <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                    ) : (
                      <span aria-hidden="true">🧧</span>
                    )}
                    Nhận Lộc &amp; Lưu Vào Ví Voucher
                  </button>
                  {!customer ? (
                    <p className="lixi-gift-hint">Bạn sẽ đăng nhập trước, rồi voucher tự vào ví.</p>
                  ) : null}
                  <button type="button" onClick={chooseAnother} className="tet-ghost-button">
                    Chọn phong bao khác
                  </button>
                </>
              )}
            </>
          ) : (
            <div data-testid="sf-lixi-great-fortune" className="space-y-3 text-center">
              <p className="lixi-gift-fortune">Thiệp Đại Cát</p>
              <p className="lixi-gift-status">
                {savedCount > 0
                  ? "Bạn đã lưu trọn bộ voucher đang mở. Giờ chỉ còn việc dùng lộc thôi!"
                  : "Hiện chưa có voucher mới để lưu. Mời bạn ghé Kho Voucher xem các ưu đãi sắp mở."}
              </p>
              <div className="flex flex-wrap justify-center gap-2.5">
                <Link href="/vouchers" onClick={onClose} className="tet-gold-button">
                  Kho Voucher
                </Link>
                <Link href="/cart" onClick={onClose} className="tet-ghost-button">
                  Giỏ hàng
                </Link>
              </div>
            </div>
          )}
        </div>
      ) : (
        <>
          <div
            className="lixi-scene"
            onPointerDown={onPointerDown}
            onPointerMove={onPointerMove}
            onPointerUp={onPointerEnd}
            onPointerCancel={onPointerEnd}
          >
            <span aria-hidden="true" className="lixi-rays" />
            <div ref={ringRef} className="lixi-ring" data-testid="sf-lixi-ring">
              {LIXI_ENVELOPES.map(({ word }, i) => (
                <div key={word} className="lixi-slot" style={{ "--idx": i } as CSSProperties}>
                  <button
                    type="button"
                    tabIndex={-1}
                    disabled={phase !== "choose"}
                    data-chosen={i === front}
                    aria-label={i === front ? `Mở phong bao chữ ${word}` : `Chọn phong bao chữ ${word}`}
                    onClick={() =>
                      i === front ? openEnvelope() : turnTo(ringAngleFor(i, spinRef.current.angle))
                    }
                    className="lixi-envelope"
                  >
                    <Envelope word={word} />
                  </button>
                </div>
              ))}
            </div>
          </div>

          <div className="lixi-controls">
            <div className="flex items-center gap-4">
              <button
                type="button"
                aria-label="Phong bao trước"
                disabled={phase !== "choose"}
                onClick={() => turnBy(-1)}
                className="lixi-arrow"
              >
                <ChevronLeft className="h-5 w-5" aria-hidden="true" />
              </button>
              <p aria-live="polite" className="lixi-chosen">
                Phong bao chữ <b>{envelope.word}</b>
              </p>
              <button
                type="button"
                aria-label="Phong bao tiếp theo"
                disabled={phase !== "choose"}
                onClick={() => turnBy(1)}
                className="lixi-arrow"
              >
                <ChevronRight className="h-5 w-5" aria-hidden="true" />
              </button>
            </div>
            <button
              ref={openButtonRef}
              type="button"
              data-testid="sf-lixi-open"
              disabled={phase !== "choose"}
              onClick={openEnvelope}
              className="tet-gold-button lixi-open-button"
            >
              Mở Lộc Ngay
            </button>
          </div>
        </>
      )}
    </div>,
    document.body,
  );
}
