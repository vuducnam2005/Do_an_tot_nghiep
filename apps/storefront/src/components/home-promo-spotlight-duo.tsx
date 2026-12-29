"use client";

import {
  useEffect,
  useLayoutEffect,
  useRef,
  type CSSProperties,
  type MouseEvent,
  type PointerEvent,
  type ReactNode,
} from "react";
import Link from "next/link";
import { ArrowRight, Percent, Plus, ShoppingBasket } from "lucide-react";
import { formatVnd, storefrontMediaUrl, type PublicShoppableBundle, type PublicVoucherItem } from "@/lib/api";
import { prefersReducedMotion } from "@/lib/glow-sprites";
import { isOpenVoucher, usePromoFeed } from "@/lib/promo-feed";
import {
  playComboGatherSound,
  playComboHoverSound,
  playTreasureHoverSound,
  playTreasureOpenSound,
} from "@/lib/sound-effects";
import { useCelebration } from "./celebration-fireworks-provider";
import { RevealGrid } from "./reveal-grid";
import { useStorefront } from "./storefront-provider";

const HOVER_SOUND_GAP_MS = 900;
const PARALLAX_MAX_PX = 8;
const PLATE_COUNT = 3;

const TICKET_TONES = ["gold", "ruby", "pearl"] as const;

/** Star positions, in percent of the card. Kept clear of the headline and the button. */
const VOUCHER_STARS = [
  { x: 56, y: 14, size: 11, delay: 0 },
  { x: 95, y: 18, size: 14, delay: -0.9 },
  { x: 60, y: 88, size: 12, delay: -1.6 },
  { x: 91, y: 82, size: 12, delay: -0.4 },
  { x: 75, y: 8, size: 9, delay: -2.1 },
];
const COMBO_STARS = [
  { x: 57, y: 18, size: 11, delay: -0.5 },
  { x: 95, y: 24, size: 13, delay: -1.3 },
  { x: 60, y: 84, size: 10, delay: 0 },
  { x: 92, y: 74, size: 11, delay: -1.9 },
];
const COINS = [
  { x: 56, y: 74, size: 20, delay: 0 },
  { x: 94, y: 50, size: 24, delay: -1.3 },
  { x: 73, y: 89, size: 18, delay: -2.4 },
  { x: 85, y: 9, size: 16, delay: -3.1 },
];
const EMBERS = [
  { x: 58, size: 6, delay: 0 },
  { x: 66, size: 4, delay: -2.2 },
  { x: 75, size: 6, delay: -4.1 },
  { x: 83, size: 4, delay: -1.1 },
  { x: 90, size: 5, delay: -3.3 },
  { x: 96, size: 4, delay: -5 },
];

function Stars({ spots }: { spots: typeof VOUCHER_STARS }) {
  return spots.map((s) => (
    <span
      key={`${s.x}-${s.y}`}
      className="duo-star"
      style={{ left: `${s.x}%`, top: `${s.y}%`, width: s.size, height: s.size, animationDelay: `${s.delay}s` }}
    />
  ));
}

function minOrderLabel(voucher: PublicVoucherItem): string {
  const min = voucher.min_order_subtotal_vnd;
  return min > 0 ? `Đơn từ ${Math.round(min / 1000).toLocaleString("vi-VN")}K` : "Mọi đơn hàng";
}

/**
 * Shared behaviour of both cards: the scene deals itself out the first time it is seen, rests while
 * it is off screen, floats with damped spring parallax towards the mouse, and answers a press with
 * a burst and its own sound.
 */
function SpotlightCard({
  href,
  testId,
  tone,
  scenery,
  art,
  title,
  text,
  action,
  onHoverSound,
  onPressSound,
}: {
  href: string;
  testId: string;
  tone: "treasure" | "feast";
  scenery: ReactNode;
  art: ReactNode;
  title: string;
  text: ReactNode;
  action: string;
  onHoverSound: () => void;
  onPressSound: () => void;
}) {
  const { fireConfettiBurst } = useCelebration();
  const cardRef = useRef<HTMLAnchorElement | null>(null);
  const artRef = useRef<HTMLSpanElement | null>(null);
  const lastHoverSoundRef = useRef(0);
  const leanRafRef = useRef<number | null>(null);
  const leanTargetRef = useRef<{ x: number; y: number }>({ x: 0, y: 0 });

  // Written straight to the element: these flags only drive CSS and never need a render.
  useLayoutEffect(() => {
    const card = cardRef.current;
    if (!card || prefersReducedMotion()) return;
    card.dataset.dealt = "false";
    const observer = new IntersectionObserver(
      ([entry]) => {
        card.dataset.resting = String(!entry.isIntersecting);
        if (entry.intersectionRatio >= 0.3) card.dataset.dealt = "true";
      },
      { threshold: [0, 0.3] },
    );
    observer.observe(card);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    return () => {
      if (leanRafRef.current !== null) window.cancelAnimationFrame(leanRafRef.current);
    };
  }, []);

  const handleEnter = (e: PointerEvent<HTMLAnchorElement>) => {
    if (e.pointerType !== "mouse") return;
    const now = performance.now();
    if (now - lastHoverSoundRef.current < HOVER_SOUND_GAP_MS) return;
    lastHoverSoundRef.current = now;
    onHoverSound();
  };

  const handleMove = (e: PointerEvent<HTMLAnchorElement>) => {
    if (e.pointerType !== "mouse" || !artRef.current || prefersReducedMotion()) return;
    const rect = e.currentTarget.getBoundingClientRect();
    if (rect.width <= 0 || rect.height <= 0) return;
    const nx = Math.max(-1, Math.min(1, ((e.clientX - rect.left) / rect.width - 0.5) * 2));
    const ny = Math.max(-1, Math.min(1, ((e.clientY - rect.top) / rect.height - 0.5) * 2));
    leanTargetRef.current = { x: nx * PARALLAX_MAX_PX, y: ny * PARALLAX_MAX_PX };
    if (leanRafRef.current !== null) return;
    leanRafRef.current = window.requestAnimationFrame(() => {
      leanRafRef.current = null;
      const el = artRef.current;
      if (!el) return;
      el.style.setProperty("--lean-x", `${leanTargetRef.current.x.toFixed(1)}px`);
      el.style.setProperty("--lean-y", `${leanTargetRef.current.y.toFixed(1)}px`);
    });
  };

  const handleLeave = () => {
    if (leanRafRef.current !== null) {
      window.cancelAnimationFrame(leanRafRef.current);
      leanRafRef.current = null;
    }
    leanTargetRef.current = { x: 0, y: 0 };
    if (artRef.current) {
      artRef.current.style.setProperty("--lean-x", "0px");
      artRef.current.style.setProperty("--lean-y", "0px");
    }
  };

  const handleClick = (e: MouseEvent<HTMLAnchorElement>) => {
    onPressSound();
    // Keyboard presses carry no position; the burst then starts from the middle of the card.
    const fromPointer = e.clientX > 0 || e.clientY > 0;
    fireConfettiBurst(fromPointer ? { x: e.clientX, y: e.clientY } : e.currentTarget, { silent: true });
  };

  return (
    <Link
      ref={cardRef}
      href={href}
      data-testid={testId}
      className={`group duo-card duo-${tone}`}
      onPointerEnter={handleEnter}
      onPointerMove={handleMove}
      onPointerLeave={handleLeave}
      onClick={handleClick}
    >
      <span className="duo-stage">
        <span aria-hidden="true" className="duo-scenery">
          {scenery}
        </span>
        <span className="duo-copy">
          <span className="duo-title">{title}</span>
          <span className="duo-text">{text}</span>
        </span>
        <span aria-hidden="true" className="duo-art">
          <span ref={artRef} className="duo-art-lean">
            {art}
          </span>
        </span>
        <span className="duo-action sf-btn-sheen">
          {action}
          <ArrowRight
            className="h-3.5 w-3.5 transition-[translate] duration-300 group-hover:translate-x-1"
            aria-hidden="true"
          />
        </span>
      </span>
    </Link>
  );
}

/** Gold tickets carrying the discounts that are open right now. */
function VoucherTickets({ vouchers }: { vouchers: PublicVoucherItem[] }) {
  return TICKET_TONES.map((tone, i) => {
    const voucher = vouchers[i];
    const value = voucher?.discount_badge_vi;
    return (
      <span key={tone} className={`duo-ticket duo-ticket-${i}`} style={{ "--deal": i } as CSSProperties}>
        <span className="duo-ticket-float" style={{ animationDelay: `${i * -1.3}s` }}>
          <span className="duo-ticket-shade" />
          <span className={`duo-ticket-face duo-foil-${tone}`}>
            <span className="duo-ticket-main">
              {value ? (
                <>
                  <span
                    className={
                      value.length > 5
                        ? "text-[12px] sm:text-[14.5px]"
                        : "text-[14.5px] sm:text-[19px]"
                    }
                  >
                    {value}
                  </span>
                  <span className="duo-ticket-note">{minOrderLabel(voucher)}</span>
                </>
              ) : (
                <span className="text-[12.5px] sm:text-[14.5px]">Ưu đãi</span>
              )}
            </span>
            <span className="duo-ticket-stub">
              <Percent className="h-3 w-3 sm:h-4 sm:w-4" strokeWidth={2.6} />
            </span>
            <span className="duo-ticket-glint" style={{ animationDelay: `${i * 0.35}s` }} />
          </span>
        </span>
      </span>
    );
  });
}

/** Three products of one real combo on gold-rimmed plates. They close ranks when the card is hovered. */
function ComboPlates({ combo }: { combo: PublicShoppableBundle | null }) {
  const photos = (combo?.items ?? [])
    .map((it) => storefrontMediaUrl(it.card.primary_image_url))
    .filter((src) => src !== null)
    .slice(0, PLATE_COUNT);
  return (
    <>
      <span className="duo-ring" />
      <span className="duo-ring duo-ring-late" />
      {Array.from({ length: PLATE_COUNT }, (_, i) => (
        <span key={i} className={`duo-plate duo-plate-${i}`} style={{ "--deal": i } as CSSProperties}>
          <span className="duo-plate-float" style={{ animationDelay: `${i * -1.1}s` }}>
            <span className="duo-plate-rim" />
            <span className="product-media-stage duo-plate-dish">
              {/* The plate stays bare until its product is known. */}
              {photos[i] ? (
                <img src={photos[i]} alt="" className="duo-plate-food h-full w-full object-contain" />
              ) : (
                <ShoppingBasket className="h-full w-full text-[#F3C9B4]" strokeWidth={1.4} />
              )}
            </span>
          </span>
        </span>
      ))}
      <span className="duo-link duo-link-0">
        <Plus className="h-2.5 w-2.5 sm:h-3 sm:w-3" strokeWidth={3.2} />
      </span>
      <span className="duo-link duo-link-1">
        <Plus className="h-2.5 w-2.5 sm:h-3 sm:w-3" strokeWidth={3.2} />
      </span>
      {combo ? (
        <span className="duo-set-name">
          <span className="truncate">{combo.title}</span>
          {combo.savings_vnd > 0 ? (
            <span className="hidden shrink-0 text-[#FDE68A] sm:inline">
              tiết kiệm {formatVnd(combo.savings_vnd)}
            </span>
          ) : null}
        </span>
      ) : null}
    </>
  );
}

/** Two doors in the middle of the home page: the voucher treasury and the combo table. */
export function HomePromoSpotlightDuo() {
  const { selectedLocationId, locationReady, voucherRefreshTick } = useStorefront();
  const feed = usePromoFeed({
    locationId: selectedLocationId,
    ready: locationReady,
    refreshTick: voucherRefreshTick,
    progressive: true,
  });
  const openVouchers = (feed?.vouchers ?? []).filter(isOpenVoucher);
  const comboCount = feed?.bundles.length ?? 0;
  const combo =
    feed?.bundles.find((b) => b.items.filter((it) => storefrontMediaUrl(it.card.primary_image_url)).length >= PLATE_COUNT) ??
    null;

  return (
    <RevealGrid
      role="region"
      aria-label="Ưu đãi nổi bật"
      data-testid="home-promo-spotlight-duo"
      className="grid gap-3.5 lg:grid-cols-2 lg:gap-4"
    >
      <SpotlightCard
        href="/vouchers"
        testId="home-spotlight-vouchers"
        tone="treasure"
        title="Săn mã tại Kho Voucher"
        text={
          openVouchers.length > 0 ? (
            <>
              <strong data-testid="home-spotlight-voucher-count">{openVouchers.length}</strong> mã đang mở, lưu vào ví
              rồi dùng khi thanh toán.
            </>
          ) : (
            "Lưu mã giảm giá vào ví rồi dùng khi thanh toán."
          )
        }
        action="Vào Kho Voucher"
        onHoverSound={playTreasureHoverSound}
        onPressSound={playTreasureOpenSound}
        scenery={
          <>
            <span className="duo-rays" />
            <span className="duo-glow" />
            <Stars spots={VOUCHER_STARS} />
            {COINS.map((c) => (
              <span
                key={c.x}
                className="duo-coin"
                style={{
                  left: `${c.x}%`,
                  top: `${c.y}%`,
                  width: c.size,
                  height: c.size,
                  fontSize: Math.round(c.size * 0.52),
                  animationDelay: `${c.delay}s`,
                }}
              >
                ₫
              </span>
            ))}
          </>
        }
        art={<VoucherTickets vouchers={openVouchers} />}
      />
      <SpotlightCard
        href="/combos"
        testId="home-spotlight-combos"
        tone="feast"
        title="Mua nhanh theo bộ combo"
        text={
          comboCount > 0 ? (
            <>
              <strong data-testid="home-spotlight-combo-count">{comboCount}</strong> bộ sẵn hàng, tự chọn món rồi thêm
              cả bộ vào giỏ.
            </>
          ) : (
            "Tự chọn món trong bộ rồi thêm tất cả vào giỏ chỉ một chạm."
          )
        }
        action="Khám phá Combo"
        onHoverSound={playComboHoverSound}
        onPressSound={playComboGatherSound}
        scenery={
          <>
            <span className="duo-rays" />
            <span className="duo-glow" />
            <Stars spots={COMBO_STARS} />
            {EMBERS.map((m) => (
              <span
                key={m.x}
                className="duo-ember"
                style={{ left: `${m.x}%`, width: m.size, height: m.size, animationDelay: `${m.delay}s` }}
              />
            ))}
          </>
        }
        art={<ComboPlates combo={combo} />}
      />
    </RevealGrid>
  );
}
