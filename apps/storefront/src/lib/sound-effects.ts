/**
 * Storefront interaction sounds, synthesised with the Web Audio API (no audio files).
 *
 * Every voice is a sine or triangle wave, runs through one shared low-pass filter and opens and
 * closes on exponential ramps, so there is no harsh top end and no click at either end.
 */
import { prefersReducedMotion } from "./glow-sprites";
import { panForX } from "./tet-3d-math";

const MUTE_KEY = "sf_sound_muted";
const LOWPASS_HZ = 2600;
const SILENCE = 0.0001;
const IDLE_SUSPEND_MS = 4000;
/**
 * Creating the first AudioContext can block the page while Windows opens the sound card. When
 * `warmSoundEngine` had no chance to do it earlier, waiting this long lets the tap paint its first
 * frames, photo included. It stays a plain timer started in the handler, because Safari still
 * treats a short one as part of the gesture.
 */
const FIRST_OPEN_DELAY_MS = 110;
const SERVICE_WAKE_DELAY_MS = 1200;
const WARM_UP_DELAY_MS = 700;

// C5 D5 E5 G5 A5 C6: each combo item lands one step higher.
const PENTATONIC_HZ = [523.25, 587.33, 659.25, 783.99, 880, 1046.5] as const;

interface AudioEngine {
  ctx: AudioContext;
  input: AudioNode;
}

interface Voice {
  type: "sine" | "triangle";
  hz: number;
  /** Glides to this pitch over `glideSec`. */
  glideToHz?: number;
  glideSec?: number;
  atSec?: number;
  attackSec?: number;
  /** When the voice has faded out, measured from its own start. */
  endSec: number;
  peak: number;
}

let engine: AudioEngine | null = null;
let idleTimer: number | null = null;
/** Clock time until which the last sound still rings. */
let awakeUntil = 0;
const muteListeners = new Set<() => void>();
// Mirrors localStorage so the button still works when storage is blocked.
let mutedMemory: boolean | null = null;

export function isSoundMuted(): boolean {
  if (typeof window === "undefined") return false;
  if (mutedMemory === null) {
    try {
      mutedMemory = window.localStorage.getItem(MUTE_KEY) === "true";
    } catch {
      mutedMemory = false;
    }
  }
  return mutedMemory;
}

export function setSoundMuted(muted: boolean) {
  mutedMemory = muted;
  try {
    window.localStorage.setItem(MUTE_KEY, String(muted));
  } catch {
    // Storage can be blocked; the choice then lasts until the page is reloaded.
  }
  if (muted && engine?.ctx.state === "running") void engine.ctx.suspend().catch(() => {});
  muteListeners.forEach((notify) => notify());
}

export function subscribeSoundMuted(notify: () => void): () => void {
  muteListeners.add(notify);
  return () => {
    muteListeners.delete(notify);
  };
}

/** Nothing plays on in a hidden tab, and the sound card can sleep there. */
function silenceHiddenTab() {
  if (document.visibilityState !== "visible" && engine?.ctx.state === "running") {
    void engine.ctx.suspend().catch(() => {});
  }
}

function wakeEngine(ringMs = 0): AudioEngine | null {
  if (typeof window === "undefined" || typeof window.AudioContext !== "function") return null;
  if (isSoundMuted() || prefersReducedMotion() || document.visibilityState !== "visible") return null;
  // Browsers refuse audio before the first gesture; asking anyway only logs a warning.
  if (navigator.userActivation && !navigator.userActivation.hasBeenActive) return null;

  if (!engine) {
    try {
      const ctx = new AudioContext({ latencyHint: "interactive" });
      const lowpass = ctx.createBiquadFilter();
      lowpass.type = "lowpass";
      lowpass.frequency.value = LOWPASS_HZ;
      lowpass.Q.value = 0.5;
      lowpass.connect(ctx.destination);
      engine = { ctx, input: lowpass };
      document.addEventListener("visibilitychange", silenceHiddenTab);
    } catch {
      return null;
    }
  }
  const { ctx } = engine;
  if (ctx.state !== "running") void ctx.resume().catch(() => {});

  // Let the audio hardware sleep again once the last sound has faded.
  awakeUntil = Math.max(awakeUntil, performance.now() + ringMs + IDLE_SUSPEND_MS);
  if (idleTimer !== null) window.clearTimeout(idleTimer);
  idleTimer = window.setTimeout(() => {
    idleTimer = null;
    if (ctx.state === "running") void ctx.suspend().catch(() => {});
  }, awakeUntil - performance.now());

  return engine;
}

function playVoice({ ctx, input }: AudioEngine, voice: Voice) {
  const start = ctx.currentTime + (voice.atSec ?? 0);
  const end = start + voice.endSec;
  const osc = ctx.createOscillator();
  osc.type = voice.type;
  osc.frequency.setValueAtTime(voice.hz, start);
  if (voice.glideToHz) {
    osc.frequency.exponentialRampToValueAtTime(voice.glideToHz, start + (voice.glideSec ?? voice.endSec));
  }
  const envelope = ctx.createGain();
  envelope.gain.setValueAtTime(SILENCE, start);
  envelope.gain.exponentialRampToValueAtTime(voice.peak, start + (voice.attackSec ?? 0.008));
  envelope.gain.exponentialRampToValueAtTime(SILENCE, end);
  osc.connect(envelope).connect(input);
  osc.start(start);
  osc.stop(end + 0.02);
}

/** Sine body plus a quiet triangle on the same pitch: a warm, wooden bell. */
function playBell(target: AudioEngine, hz: number, atSec: number, endSec: number, peak: number) {
  playVoice(target, { type: "sine", hz, atSec, endSec, peak });
  playVoice(target, { type: "triangle", hz, atSec, endSec: endSec * 0.6, peak: peak * 0.22 });
}

/** Soft air: band-passed noise that sweeps between two pitches. */
function playBreath(
  { ctx, input }: AudioEngine,
  atSec: number,
  lengthSec: number,
  fromHz: number,
  toHz: number,
  peak: number,
  /** Share of the length at which it is loudest. */
  peakAt = 0.35,
) {
  const start = ctx.currentTime + atSec;
  const buffer = ctx.createBuffer(1, Math.ceil(ctx.sampleRate * lengthSec), ctx.sampleRate);
  const samples = buffer.getChannelData(0);
  for (let i = 0; i < samples.length; i++) samples[i] = Math.random() * 2 - 1;
  const source = ctx.createBufferSource();
  source.buffer = buffer;
  const band = ctx.createBiquadFilter();
  band.type = "bandpass";
  band.Q.value = 1.1;
  band.frequency.setValueAtTime(fromHz, start);
  band.frequency.exponentialRampToValueAtTime(toHz, start + lengthSec);
  const envelope = ctx.createGain();
  envelope.gain.setValueAtTime(SILENCE, start);
  envelope.gain.exponentialRampToValueAtTime(peak, start + lengthSec * peakAt);
  envelope.gain.exponentialRampToValueAtTime(SILENCE, start + lengthSec);
  source.connect(band).connect(envelope).connect(input);
  source.start(start);
}

/** The same engine heard from one side: -0.85 is the left ear, 0.85 the right one. */
function panned(target: AudioEngine, panX: number): AudioEngine {
  if (panX === 0 || typeof target.ctx.createStereoPanner !== "function") return target;
  const panner = target.ctx.createStereoPanner();
  panner.pan.value = Math.max(-0.85, Math.min(0.85, panX));
  panner.connect(target.input);
  return { ctx: target.ctx, input: panner };
}

/** Where a sound belongs when something happens at `x` on the screen. */
export function panAtX(x: number): number {
  return typeof window === "undefined" ? 0 : panForX(x, window.innerWidth);
}

function canOpenEngine(): boolean {
  if (typeof window === "undefined") return false;
  return !isSoundMuted() && !prefersReducedMotion() && document.visibilityState === "visible";
}

/**
 * Runs `play` at once when audio is open, otherwise right after the tap has been painted.
 * `ringMs` is how far ahead the sounds are scheduled, so the engine is not put to sleep under them.
 */
function withEngine(play: (target: AudioEngine) => void, ringMs = 0) {
  if (!canOpenEngine()) return;
  const start = () => {
    const target = wakeEngine(ringMs);
    if (target) play(target);
  };
  if (engine) start();
  else window.setTimeout(start, FIRST_OPEN_DELAY_MS);
}

/**
 * Opens audio while the tap is still being handled. Call it first in handlers that wait for the
 * server before they play anything: some browsers only allow audio to start inside the gesture.
 */
export function primeSoundEngine() {
  withEngine(() => {});
}

/**
 * Starts the browser's audio service in the background. Without this the first AudioContext stops
 * the page for 110-240 ms on Windows. Nothing is played or recorded, and no permission is asked for.
 */
function wakeAudioService() {
  if (!canOpenEngine()) return;
  navigator.mediaDevices?.enumerateDevices?.().catch(() => undefined);
}

/**
 * Gets audio ready before the first "add to cart": the service while the page is idle, the engine
 * as soon as a mouse button goes down, or shortly after the first tap on a touch screen (a finger
 * going down may be a scroll, and does not allow audio yet). Returns the cleanup.
 */
export function warmSoundEngine(): () => void {
  const idle = window.setTimeout(wakeAudioService, SERVICE_WAKE_DELAY_MS);
  const onPress = (event: PointerEvent) => {
    if (event.pointerType === "mouse" && !engine && canOpenEngine()) wakeEngine();
  };
  const onFirstClick = () => window.setTimeout(primeSoundEngine, WARM_UP_DELAY_MS);
  document.addEventListener("pointerdown", onPress, { once: true, passive: true });
  document.addEventListener("click", onFirstClick, { once: true, passive: true });
  return () => {
    window.clearTimeout(idle);
    document.removeEventListener("pointerdown", onPress);
    document.removeEventListener("click", onFirstClick);
  };
}

/** The item grows towards the middle of the screen: a warm swell from G4 up to G5. */
export function playCartLiftSound() {
  withEngine((target) => {
    const swell = { hz: 392, glideToHz: 783.99, glideSec: 0.3, attackSec: 0.09 };
    playVoice(target, { ...swell, type: "sine", endSec: 0.42, peak: 0.055 });
    playVoice(target, { ...swell, type: "triangle", endSec: 0.34, peak: 0.014 });
  });
}

/** The item shakes twice: a small wooden rattle on every turn. */
export function playCartShakeSound() {
  withEngine((target) => {
    [698.46, 587.33, 698.46, 587.33].forEach((hz, i) => {
      playVoice(target, {
        type: "triangle",
        hz,
        glideToHz: hz * 0.8,
        atSec: 0.05 + i * 0.125,
        attackSec: 0.004,
        endSec: 0.09,
        peak: 0.04 - i * 0.006,
      });
    });
  });
}

/** The dive: rushing air that swells right up to the moment the item lands. */
export function playCartWhooshSound(lengthSec: number) {
  withEngine((target) => {
    playBreath(target, 0, lengthSec, 380, 2100, 0.085, 0.84);
    playVoice(target, {
      type: "sine",
      hz: 293.66,
      glideToHz: 1046.5,
      attackSec: lengthSec * 0.7,
      endSec: lengthSec,
      peak: 0.02,
    });
  });
}

/** The item drops into the cart: a soft low knock, then a bright "ting" that rings on. */
export function playCartImpactChime(isCombo = false, comboStep = 0) {
  withEngine((target) => {
    playVoice(target, { type: "sine", hz: 190, glideToHz: 95, endSec: 0.055, attackSec: 0.005, peak: 0.08 });
    if (isCombo) {
      const root = PENTATONIC_HZ[Math.min(comboStep, PENTATONIC_HZ.length - 1)];
      playBell(target, root, 0.015, 0.345, 0.085);
      playBell(target, root * 1.5, 0.085, 0.275, 0.04);
      return;
    }
    playBell(target, 659.25, 0.015, 0.345, 0.085);
    playBell(target, 987.77, 0.085, 0.275, 0.085);
    playVoice(target, { type: "sine", hz: 1318.51, atSec: 0.085, attackSec: 0.004, endSec: 0.7, peak: 0.05 });
    playVoice(target, { type: "sine", hz: 1975.53, atSec: 0.09, attackSec: 0.004, endSec: 0.5, peak: 0.018 });
  });
}

/** A voucher is saved or a spending threshold unlocks: a short harp roll. */
export function playVoucherClaimSound() {
  withEngine((target) => {
    [659.25, 830.61, 987.77, 1318.51].forEach((hz, i) => {
      playBell(target, hz, i * 0.045, 0.32, i === 3 ? 0.04 : 0.055);
    });
  });
}

/** Dan tranh roll over the Vietnamese pentatonic C D F G A C: the lucky envelope stage opens. */
export function playTetDanTranhGlissando() {
  withEngine((target) => {
    [523.25, 587.33, 698.46, 783.99, 880, 1046.5].forEach((hz, i) => {
      const string = panned(target, -0.4 + i * 0.16);
      const atSec = i * 0.075;
      // A plucked string starts a hair sharp and settles, then a quiet octave rings above it.
      playVoice(string, {
        type: "triangle",
        hz: hz * 1.014,
        glideToHz: hz,
        glideSec: 0.05,
        atSec,
        attackSec: 0.004,
        endSec: 0.75,
        peak: 0.055,
      });
      playVoice(string, { type: "sine", hz: hz * 2, atSec, attackSec: 0.004, endSec: 0.32, peak: 0.014 });
    });
  });
}

/** One firework: the whistle of the climb, a deep round boom, then a crackle that scatters. */
export function playTet3DFireworkSound(
  panX: number,
  intensity = 1,
  { atSec = 0, flightSec = 0.42, crackle = true }: { atSec?: number; flightSec?: number; crackle?: boolean } = {},
) {
  withEngine(
    (target) => {
      const side = panned(target, panX);
      const boom = atSec + flightSec;
      playVoice(side, {
        type: "sine",
        hz: 330,
        glideToHz: 1080,
        atSec,
        attackSec: flightSec * 0.6,
        endSec: flightSec,
        peak: 0.013 * intensity,
      });
      playBreath(side, atSec, flightSec, 480, 1800, 0.026 * intensity);
      playVoice(side, { type: "sine", hz: 118, glideToHz: 44, atSec: boom, attackSec: 0.006, endSec: 0.42, peak: 0.13 * intensity });
      playVoice(side, { type: "sine", hz: 62, glideToHz: 36, atSec: boom, attackSec: 0.01, endSec: 0.7, peak: 0.07 * intensity });
      playBreath(side, boom, 0.6, 1500, 260, 0.055 * intensity, 0.06);
      if (!crackle) return;
      for (let i = 0; i < 12; i++) {
        const spread = panned(target, panX + (Math.random() - 0.5) * 0.7);
        playBreath(spread, boom + 0.42 + i * 0.055 + Math.random() * 0.05, 0.035, 2300, 1500, 0.03 * intensity * (1 - i / 16), 0.12);
      }
    },
    (atSec + flightSec) * 1000,
  );
}

/** The envelope flap opens: silk paper, a gold chime chord, then a few coins. */
export function playLixi3DUnfoldAndCoinSound() {
  withEngine((target) => {
    playBreath(target, 0, 0.16, 900, 2300, 0.05, 0.3);
    playBreath(target, 0.13, 0.22, 700, 2100, 0.045, 0.4);
    [523.25, 783.99, 1046.5].forEach((hz, i) => playBell(target, hz, 0.3 + i * 0.03, 1.1, 0.05));
    [1567.98, 1975.53, 1760, 2093, 1567.98, 2349.32].forEach((hz, i) => {
      const coin = panned(target, i % 2 === 0 ? -0.35 : 0.35);
      playVoice(coin, { type: "sine", hz, atSec: 0.42 + i * 0.075, attackSec: 0.003, endSec: 0.26, peak: 0.026 });
      playVoice(coin, { type: "triangle", hz: hz * 0.75, atSec: 0.42 + i * 0.075, attackSec: 0.003, endSec: 0.1, peak: 0.008 });
    });
  }, 900);
}

/** The order is placed: festival drums "Tùng! Tùng - Tùng!" and one gong. */
export function playTetDrumAndGongFinale() {
  withEngine((target) => {
    const drum = (atSec: number, peak: number, side: number) => {
      const skin = panned(target, side);
      playVoice(skin, { type: "sine", hz: 168, glideToHz: 74, glideSec: 0.16, atSec, attackSec: 0.004, endSec: 0.46, peak });
      playVoice(skin, { type: "triangle", hz: 96, glideToHz: 58, atSec, attackSec: 0.004, endSec: 0.3, peak: peak * 0.4 });
      playBreath(skin, atSec, 0.07, 900, 300, peak * 0.4, 0.08);
    };
    drum(0, 0.17, -0.25);
    drum(0.46, 0.13, 0.25);
    drum(0.7, 0.18, 0);
    // A gong is a handful of tones that do not quite agree; the slow beating between them is its shimmer.
    [
      [196, 0.075],
      [198.6, 0.05],
      [293.4, 0.035],
      [412.8, 0.022],
      [587.9, 0.014],
    ].forEach(([hz, peak]) => {
      playVoice(target, { type: "sine", hz, glideToHz: hz * 0.992, atSec: 0.98, attackSec: 0.03, endSec: 2.6, peak });
    });
  }, 1800);
}

const WIND_CHIME_COOLDOWN_MS = 800;
let lastChimeAt = -Infinity;

/** A lantern is touched: clear glass chimes on the side where it hangs. */
export function playSpringLanternWindChime(panX: number) {
  const now = performance.now();
  if (now - lastChimeAt < WIND_CHIME_COOLDOWN_MS) return;
  lastChimeAt = now;
  withEngine((target) => {
    const side = panned(target, panX);
    [1174.66, 1567.98, 1396.91, 1760, 2093].forEach((hz, i) => {
      const atSec = i * 0.07 + Math.random() * 0.03;
      playVoice(side, { type: "sine", hz, atSec, attackSec: 0.004, endSec: 0.9 - i * 0.08, peak: 0.032 - i * 0.003 });
      playVoice(side, { type: "sine", hz: hz * 1.5, atSec, attackSec: 0.003, endSec: 0.24, peak: 0.007 });
    });
  });
}

/** Pointer over the voucher treasury: a few coins shifting. */
export function playTreasureHoverSound() {
  withEngine((target) => {
    [1318.51, 1567.98, 1174.66, 1760].forEach((hz, i) => {
      playVoice(target, { type: "sine", hz, atSec: i * 0.055, attackSec: 0.004, endSec: 0.16, peak: 0.02 });
      playVoice(target, { type: "triangle", hz: hz * 1.5, atSec: i * 0.055, attackSec: 0.004, endSec: 0.07, peak: 0.006 });
    });
  });
}

/** The treasury opens: a rising harp roll that ends in a spill of coins. */
export function playTreasureOpenSound() {
  withEngine((target) => {
    [523.25, 659.25, 783.99, 1046.5, 1318.51].forEach((hz, i) => {
      playBell(target, hz, i * 0.05, 0.5, 0.05);
    });
    [1567.98, 1975.53, 1760, 2093, 1567.98].forEach((hz, i) => {
      playVoice(target, { type: "sine", hz, atSec: 0.3 + i * 0.065, attackSec: 0.004, endSec: 0.2, peak: 0.024 });
    });
    playBreath(target, 0, 0.4, 700, 2200, 0.02);
  });
}

/** Pointer over the combo card: three soft plucks, one per product. */
export function playComboHoverSound() {
  withEngine((target) => {
    [523.25, 659.25, 783.99].forEach((hz, i) => {
      playVoice(target, { type: "triangle", hz, atSec: i * 0.075, attackSec: 0.005, endSec: 0.2, peak: 0.03 });
    });
  });
}

/** Three products become one set: three knocks closing into a full chord. */
export function playComboGatherSound() {
  withEngine((target) => {
    [523.25, 659.25, 783.99].forEach((hz, i) => {
      const atSec = i * 0.08;
      playVoice(target, { type: "sine", hz: 200 + i * 20, glideToHz: 110, atSec, attackSec: 0.005, endSec: 0.06, peak: 0.06 });
      playBell(target, hz, atSec + 0.01, 0.3, 0.05);
    });
    [523.25, 659.25, 783.99, 1046.5].forEach((hz) => playBell(target, hz, 0.28, 0.75, 0.04));
  });
}

/** A product is saved to the wishlist: a small two-note heart beat. */
export function playWishlistSound() {
  withEngine((target) => {
    playBell(target, 783.99, 0, 0.2, 0.045);
    playBell(target, 1174.66, 0.09, 0.32, 0.05);
  });
}
