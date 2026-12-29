"use client";

import { useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { X } from "lucide-react";
import {
  isSoundMuted,
  playSpringLanternWindChime,
  setSoundMuted,
  subscribeSoundMuted,
} from "@/lib/sound-effects";
import { setLixiStageOpen } from "@/lib/tet-lixi";
import { useCelebration } from "./celebration-fireworks-provider";

function useSoundSwitch() {
  const muted = useSyncExternalStore(subscribeSoundMuted, isSoundMuted, () => false);
  return {
    muted,
    label: muted ? "Bật âm thanh cửa hàng" : "Tắt âm thanh cửa hàng",
    toggle: () => {
      setSoundMuted(!muted);
      if (muted) playSpringLanternWindChime(0);
    },
  };
}

/** Desktop: everything in one row of the green strip at the top of the header. */
export function Festive3DControlBar() {
  const { fireTetFireworks } = useCelebration();
  const sound = useSoundSwitch();
  return (
    <div data-testid="sf-festive-control-bar" className="flex items-center gap-1.5">
      <button
        type="button"
        data-testid="sf-open-lixi-header"
        aria-label="Hái lộc đầu xuân"
        title="Hái lộc đầu xuân"
        onClick={() => setLixiStageOpen(true)}
        className="festive-chip festive-chip-red"
      >
        <span aria-hidden="true">🧧</span>
        <span className="hidden lg:inline">Hái Lộc</span>
      </button>
      <button
        type="button"
        data-testid="sf-fire-fireworks"
        aria-label="Bắn pháo hoa mừng xuân"
        title="Bắn pháo hoa mừng xuân"
        onClick={() => fireTetFireworks("salute")}
        className="festive-chip"
      >
        <span aria-hidden="true">🎆</span>
        <span className="hidden lg:inline">Pháo hoa</span>
      </button>
      <button
        type="button"
        data-testid="sf-sound-toggle"
        aria-label={sound.label}
        title={sound.label}
        onClick={sound.toggle}
        className="festive-chip"
      >
        <span aria-hidden="true">{sound.muted ? "🔇" : "🔊"}</span>
        <span className="hidden xl:inline">Âm thanh</span>
      </button>
    </div>
  );
}

/** The same controls with finger-sized targets, for the phone menu and the side drawer. */
export function FestiveControlPanel({ onAction }: { onAction?: () => void }) {
  const { fireTetFireworks } = useCelebration();
  const sound = useSoundSwitch();
  return (
    <div className="grid grid-cols-3 gap-2">
      <button
        type="button"
        onClick={() => {
          onAction?.();
          setLixiStageOpen(true);
        }}
        className="festive-tile festive-tile-red"
      >
        <span aria-hidden="true">🧧</span>
        <span>Hái Lộc</span>
      </button>
      <button
        type="button"
        onClick={() => {
          onAction?.();
          fireTetFireworks("salute");
        }}
        className="festive-tile"
      >
        <span aria-hidden="true">🎆</span>
        <span>Pháo hoa</span>
      </button>
      <button type="button" aria-label={sound.label} onClick={sound.toggle} className="festive-tile">
        <span aria-hidden="true">{sound.muted ? "🔇" : "🔊"}</span>
        <span>{sound.muted ? "Đang tắt" : "Âm thanh"}</span>
      </button>
    </div>
  );
}

/** Phone: one round button in the header that opens the controls right below it. */
export function FestiveMobileMenu() {
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const buttonRef = useRef<HTMLButtonElement | null>(null);
  const panelId = useId();

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: PointerEvent) => {
      if (event.target instanceof Node && !rootRef.current?.contains(event.target)) setOpen(false);
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpen(false);
      buttonRef.current?.focus();
    };
    document.addEventListener("pointerdown", onPointerDown);
    document.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("pointerdown", onPointerDown);
      document.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  return (
    <div ref={rootRef} className="shrink-0">
      <button
        ref={buttonRef}
        type="button"
        data-testid="sf-festive-mobile-button"
        aria-label="Không khí lễ hội và âm thanh"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
        className="inline-flex h-8 w-8 items-center justify-center rounded-full border border-[#F0C9A0] bg-[#FFF7ED] text-[15px] leading-none transition active:scale-95 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#B91C1C]"
      >
        <span aria-hidden="true">🌸</span>
      </button>
      {open ? (
        <div id={panelId} data-testid="sf-festive-mobile-panel" className="festive-sheet">
          <div className="mb-2 flex items-center justify-between">
            <p className="text-xs font-bold text-[#7F1D1D]">Không khí lễ hội</p>
            <button
              type="button"
              aria-label="Đóng bảng không khí lễ hội"
              onClick={() => setOpen(false)}
              className="inline-flex h-8 w-8 items-center justify-center rounded-full text-[#7F1D1D] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#B91C1C]"
            >
              <X className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
          <FestiveControlPanel onAction={() => setOpen(false)} />
        </div>
      ) : null}
    </div>
  );
}
