"use client";

import {
  useCallback,
  useEffect,
  useRef,
  useState,
  useSyncExternalStore,
  type CSSProperties,
  type SyntheticEvent,
} from "react";
import { isPageInSight, watchPageInSight } from "@/lib/page-in-sight";

const ASSET_VER = "20261229-optflow";
const TET_VIDEO_SRC = "/videos/tet-2027-dragon-phoenix-loop.mp4?v=20261229-light";
const TET_POSTER_SRC = `/images/banners/tet-2027-hero-poster.webp?v=${ASSET_VER}`;
const STAGE_WIDTH = 1280;
const STAGE_HEIGHT = 720;

interface VideoFrameMetadata {
  presentationTime: number;
  expectedDisplayTime: number;
  width: number;
  height: number;
  mediaTime: number;
  presentedFrames: number;
}

type WebKitVideoElement = HTMLVideoElement & {
  requestVideoFrameCallback?: (cb: (now: number, meta: VideoFrameMetadata) => void) => number;
  cancelVideoFrameCallback?: (handle: number) => void;
  webkitExitFullscreen?: () => void;
};

type WebKitDocument = Document & {
  webkitExitFullscreen?: () => void;
  webkitFullscreenElement?: Element | null;
};

// Layer 1 style: keep the hardware decoder inside the viewport at 2x2px, zIndex -1, opacity 0.001.
// Never use display:none, visibility:hidden, or -9999px (WebKit/Blink suspend HW decoding offscreen),
// while < 32x32px behind the poster/canvas stays invisible to iOS Safari / Cốc Cốc / Zalo / Samsung
// Native Video Assistant hit-testing and never surfaces Low-Power-Mode native Play buttons.
const HIDDEN_VIDEO_DECODER_STYLE: CSSProperties = {
  position: "absolute",
  top: 0,
  left: 0,
  width: "2px",
  height: "2px",
  opacity: 0.001,
  zIndex: -1,
  pointerEvents: "none",
  userSelect: "none",
  WebkitUserSelect: "none",
  WebkitTouchCallout: "none",
};

// Layer 3 style: transparent banner shield preventing mobile image/video callouts while preserving pan-y scroll.
const TOUCH_SHIELD_STYLE: CSSProperties = {
  WebkitTouchCallout: "none",
  WebkitUserSelect: "none",
};

function applyHiddenDecoderAttributes(vid: HTMLVideoElement): void {
  vid.muted = true;
  vid.defaultMuted = true;
  vid.playsInline = true;
  vid.controls = false;
  vid.disablePictureInPicture = true;
  vid.disableRemotePlayback = true;
  vid.setAttribute("muted", "");
  vid.setAttribute("playsinline", "true");
  vid.setAttribute("webkit-playsinline", "true");
  vid.setAttribute("x5-playsinline", "true");
  vid.setAttribute("x5-video-player-type", "h5-page");
  vid.setAttribute("x5-video-player-fullscreen", "false");
  vid.setAttribute("controlslist", "nodownload nofullscreen noremoteplayback noplaybackrate");
  vid.setAttribute("disablepictureinpicture", "true");
  vid.setAttribute("disableremoteplayback", "true");
}

function exitFullscreenImmediately(vid: WebKitVideoElement): void {
  try {
    vid.webkitExitFullscreen?.();
  } catch {
    // Ignore WebKit state errors when fullscreen is not active.
  }
  const doc = document as WebKitDocument;
  if (doc.fullscreenElement === vid || doc.webkitFullscreenElement === vid) {
    try {
      void doc.exitFullscreen?.().catch(() => {});
    } catch {
      // Ignore standard fullscreen exit errors.
    }
    try {
      doc.webkitExitFullscreen?.();
    } catch {
      // Ignore WebKit document fullscreen exit errors.
    }
  }
}

function blockMediaEvent(e: SyntheticEvent): void {
  e.preventDefault();
  e.stopPropagation();
}

// Module-level singleton RAM Blob cache: fetches the zero-B-frame MP4 ONCE into memory so
// native `<video loop>` wraps in <1ms with zero HTTP 206 range seeks and zero dual-decoder stutter.
let cachedBlobUrl: string | null = null;
let pendingBlobPromise: Promise<string> | null = null;

function loadLoopVideoBlobUrl(): Promise<string> {
  if (cachedBlobUrl) return Promise.resolve(cachedBlobUrl);
  if (pendingBlobPromise) return pendingBlobPromise;
  pendingBlobPromise = fetch(TET_VIDEO_SRC, { cache: "force-cache" })
    .then((res) => {
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      return res.blob();
    })
    .then((blob) => {
      const url = URL.createObjectURL(blob);
      cachedBlobUrl = url;
      return url;
    })
    .catch(() => {
      pendingBlobPromise = null;
      return TET_VIDEO_SRC;
    });
  return pendingBlobPromise;
}

function subscribeReducedMotion(cb: () => void) {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return () => {};
  }
  const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
  mq.addEventListener("change", cb);
  return () => mq.removeEventListener("change", cb);
}

function getReducedMotionSnapshot(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return false;
  }
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function getReducedMotionServerSnapshot(): boolean {
  return false;
}

function subscribeMobileViewport(cb: () => void) {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return () => {};
  }
  const mq = window.matchMedia("(max-width: 767px)");
  mq.addEventListener("change", cb);
  return () => mq.removeEventListener("change", cb);
}

function getMobileViewportSnapshot(): boolean {
  if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
    return false;
  }
  return window.matchMedia("(max-width: 767px)").matches;
}

function getMobileViewportServerSnapshot(): boolean {
  return false;
}

function getSaveDataSnapshot(): boolean {
  if (typeof navigator === "undefined") return false;
  const conn = (navigator as Navigator & { connection?: { saveData?: boolean } }).connection;
  return Boolean(conn?.saveData);
}

function getSaveDataServerSnapshot(): boolean {
  return false;
}

function subscribeNoop(): () => void {
  return () => {};
}

/**
 * 3-Layer Mobile-Hardened Looping Stage for the Tet 2027 "Rồng Bay Phượng Múa" Hero:
 *  1. Hidden 2x2px z-[-1] hardware `<video>` decoder fed by a RAM-cached zero-B-frame MP4 blob.
 *  2. Crisp GPU `<canvas role="img">` painter (requestVideoFrameCallback + rAF fallback) that holds
 *     the last frame across loop wraps (zero blink) and exposes zero native video hit-target.
 *  3. Transparent `touch-pan-y` shield (`sf-tet-banner-touch-shield`) absorbing tap/double-tap/long-press
 *     while keeping vertical page scroll native and leaving parent CTA buttons above `z-20` unobstructed.
 */
export function TetDragonPhoenixStage({
  variant,
  alt,
  surfaceClassName,
  mediaClassName = "",
  pausedOverride,
  fetchPriority,
}: {
  variant: "desktop" | "mobile";
  alt: string;
  surfaceClassName?: string;
  /** Rounds the picture itself where it reaches a corner of its frame. */
  mediaClassName?: string;
  pausedOverride?: boolean;
  fetchPriority?: "high" | "low" | "auto";
}) {
  const stageRef = useRef<HTMLDivElement | null>(null);
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);

  const [internalPaused, setInternalPaused] = useState(false);
  const [videoFailed, setVideoFailed] = useState(false);
  const [videoSrc, setVideoSrc] = useState<string | null>(() => cachedBlobUrl);
  const [canvasReady, setCanvasReady] = useState(false);

  const attachVideoRef = useCallback((node: HTMLVideoElement | null) => {
    videoRef.current = node;
    if (node) {
      applyHiddenDecoderAttributes(node);
    }
  }, []);

  const prefersReducedMotion = useSyncExternalStore(
    subscribeReducedMotion,
    getReducedMotionSnapshot,
    getReducedMotionServerSnapshot,
  );
  const isMobileViewport = useSyncExternalStore(
    subscribeMobileViewport,
    getMobileViewportSnapshot,
    getMobileViewportServerSnapshot,
  );
  const saveData = useSyncExternalStore(
    subscribeNoop,
    getSaveDataSnapshot,
    getSaveDataServerSnapshot,
  );

  const isMobile = variant === "mobile";
  const isActiveViewportVariant = isMobile ? isMobileViewport : !isMobileViewport;
  const shouldPlayVideo =
    !prefersReducedMotion && !saveData && !videoFailed && isActiveViewportVariant;

  useEffect(() => {
    if (!shouldPlayVideo || videoSrc) return;
    let alive = true;
    let timer = 0;
    // The poster is the film's first frame, so nothing is missing while the page's own files load first.
    const start = () => {
      timer = window.setTimeout(() => {
        void loadLoopVideoBlobUrl().then((url) => {
          if (alive) setVideoSrc(url);
        });
      }, isMobile ? 850 : 150);
    };
    if (document.readyState === "complete") start();
    else window.addEventListener("load", start, { once: true });
    return () => {
      alive = false;
      window.clearTimeout(timer);
      window.removeEventListener("load", start);
    };
  }, [shouldPlayVideo, videoSrc, isMobile]);

  useEffect(() => {
    if (pausedOverride !== undefined) return;
    const el = stageRef.current;
    if (!el) return;
    let visible = true;
    const sync = () => setInternalPaused(!visible || !isPageInSight());
    const io =
      typeof IntersectionObserver !== "undefined"
        ? new IntersectionObserver((entries) => {
            visible = entries.some((e) => e.isIntersecting);
            sync();
          })
        : null;
    io?.observe(el);
    const stopWatching = watchPageInSight(sync);
    return () => {
      stopWatching();
      io?.disconnect();
    };
  }, [pausedOverride]);

  const paused = pausedOverride ?? internalPaused;

  useEffect(() => {
    if (!shouldPlayVideo || !videoSrc) return;
    const vid = videoRef.current as WebKitVideoElement | null;
    const canvas = canvasRef.current;
    if (!vid || !canvas) return;

    applyHiddenDecoderAttributes(vid);

    const ctx = canvas.getContext("2d", { alpha: false });
    let alive = true;
    let vfcHandle = 0;
    let rafHandle = 0;
    let lastDrawnTime = -1;
    let paintedFrames = 0;
    let prevMediaTime = -1;
    let prevNow = 0;
    let wraps = 0;
    let maxWrapGapMs = 0;

    const cancelLoops = () => {
      if (vfcHandle && typeof vid.cancelVideoFrameCallback === "function") {
        vid.cancelVideoFrameCallback(vfcHandle);
        vfcHandle = 0;
      }
      if (rafHandle) {
        window.cancelAnimationFrame(rafHandle);
        rafHandle = 0;
      }
    };

    const drawCurrentFrame = (force: boolean, markReady: boolean): boolean => {
      if (!alive || !ctx) return false;
      if (vid.readyState < 2 || vid.videoWidth === 0 || vid.videoHeight === 0) return false;
      if (!force && vid.currentTime === lastDrawnTime) return false;
      ctx.drawImage(vid, 0, 0, STAGE_WIDTH, STAGE_HEIGHT);
      lastDrawnTime = vid.currentTime;
      paintedFrames += 1;
      if (markReady && paintedFrames === 1) {
        setCanvasReady(true);
      }
      if (paintedFrames <= 5 || paintedFrames % 30 === 0) {
        stageRef.current?.setAttribute("data-canvas-frames", String(paintedFrames));
      }
      return true;
    };

    const onBeginFullscreen = () => exitFullscreenImmediately(vid);
    const onFullscreenChange = () => exitFullscreenImmediately(vid);
    const onEnterPiP = () => {
      void document.exitPictureInPicture?.().catch(() => {});
    };

    vid.addEventListener("webkitbeginfullscreen", onBeginFullscreen);
    vid.addEventListener("fullscreenchange", onFullscreenChange);
    vid.addEventListener("enterpictureinpicture", onEnterPiP);
    document.addEventListener("fullscreenchange", onFullscreenChange);
    document.addEventListener("webkitfullscreenchange", onFullscreenChange);

    let wakeupAttached = false;
    const removeWakeup = () => {
      if (!wakeupAttached) return;
      wakeupAttached = false;
      document.removeEventListener("pointerdown", onFirstGesture);
      document.removeEventListener("touchstart", onFirstGesture);
    };
    const onFirstGesture = () => {
      removeWakeup();
      if (!alive || paused) return;
      applyHiddenDecoderAttributes(vid);
      void vid.play().catch(() => {});
    };
    const armWakeup = () => {
      if (wakeupAttached || !alive || paused) return;
      wakeupAttached = true;
      document.addEventListener("pointerdown", onFirstGesture, { once: true, passive: true });
      document.addEventListener("touchstart", onFirstGesture, { once: true, passive: true });
    };

    if (paused) {
      cancelLoops();
      vid.pause();
      return () => {
        alive = false;
        removeWakeup();
        vid.removeEventListener("webkitbeginfullscreen", onBeginFullscreen);
        vid.removeEventListener("fullscreenchange", onFullscreenChange);
        vid.removeEventListener("enterpictureinpicture", onEnterPiP);
        document.removeEventListener("fullscreenchange", onFullscreenChange);
        document.removeEventListener("webkitfullscreenchange", onFullscreenChange);
      };
    }

    const startPaintLoop = () => {
      cancelLoops();
      if (!alive || paused) return;

      if (typeof vid.requestVideoFrameCallback === "function") {
        const onVideoFrame = (now: number, meta: VideoFrameMetadata) => {
          if (!alive || paused) return;
          drawCurrentFrame(true, true);
          if (prevMediaTime >= 0 && meta.mediaTime + 1.0 < prevMediaTime) {
            wraps += 1;
            const gap = Math.round(now - prevNow);
            if (gap > maxWrapGapMs) maxWrapGapMs = gap;
            stageRef.current?.setAttribute("data-loop-wraps", String(wraps));
            stageRef.current?.setAttribute("data-max-wrap-gap-ms", String(maxWrapGapMs));
          }
          prevMediaTime = meta.mediaTime;
          prevNow = now;
          if (!vid.paused && !vid.ended) {
            vfcHandle = vid.requestVideoFrameCallback?.(onVideoFrame) ?? 0;
          }
        };
        vfcHandle = vid.requestVideoFrameCallback(onVideoFrame);
      } else {
        const onAnimFrame = (now: number) => {
          if (!alive || paused || vid.paused || vid.ended) {
            rafHandle = 0;
            return;
          }
          const curTime = vid.currentTime;
          if (drawCurrentFrame(false, true)) {
            if (prevMediaTime >= 0 && curTime + 1.0 < prevMediaTime) {
              wraps += 1;
              const gap = Math.round(now - prevNow);
              if (gap > maxWrapGapMs) maxWrapGapMs = gap;
              stageRef.current?.setAttribute("data-loop-wraps", String(wraps));
              stageRef.current?.setAttribute("data-max-wrap-gap-ms", String(maxWrapGapMs));
            }
            prevMediaTime = curTime;
            prevNow = now;
          }
          rafHandle = window.requestAnimationFrame(onAnimFrame);
        };
        rafHandle = window.requestAnimationFrame(onAnimFrame);
      }
    };

    const onPlaying = () => {
      removeWakeup();
      drawCurrentFrame(true, true);
      startPaintLoop();
    };
    const onLoadedData = () => {
      drawCurrentFrame(true, true);
    };

    vid.addEventListener("playing", onPlaying);
    vid.addEventListener("loadeddata", onLoadedData);

    const playPromise = vid.play();
    if (playPromise && typeof playPromise.then === "function") {
      playPromise
        .then(() => {
          if (!alive || paused) return;
          drawCurrentFrame(true, true);
          startPaintLoop();
        })
        .catch(() => {
          // Strict mobile autoplay / Low Power Mode: crisp WebP poster stays visible and
          // decoder wakes silently on the user's first touch/scroll gesture on the page.
          armWakeup();
        });
    } else {
      startPaintLoop();
    }

    return () => {
      alive = false;
      cancelLoops();
      removeWakeup();
      vid.removeEventListener("playing", onPlaying);
      vid.removeEventListener("loadeddata", onLoadedData);
      vid.removeEventListener("webkitbeginfullscreen", onBeginFullscreen);
      vid.removeEventListener("fullscreenchange", onFullscreenChange);
      vid.removeEventListener("enterpictureinpicture", onEnterPiP);
      document.removeEventListener("fullscreenchange", onFullscreenChange);
      document.removeEventListener("webkitfullscreenchange", onFullscreenChange);
    };
  }, [shouldPlayVideo, videoSrc, paused]);

  const mediaPositionClass = isMobile
    ? "h-full w-full object-cover object-[72%_50%]"
    : "h-full w-full object-cover object-center";

  // Layer 1: hidden 2x2px z-[-1] hardware video decoder (zero native video hit-target)
  const hiddenVideoDecoderEl =
    shouldPlayVideo && videoSrc ? (
      <video
        ref={attachVideoRef}
        data-testid={isMobile ? "sf-tet-video-mobile" : "sf-tet-video-desktop"}
        src={videoSrc}
        width={2}
        height={2}
        autoPlay
        loop
        muted
        playsInline
        controls={false}
        controlsList="nodownload nofullscreen noremoteplayback noplaybackrate"
        preload="auto"
        disablePictureInPicture
        disableRemotePlayback
        tabIndex={-1}
        aria-hidden="true"
        style={HIDDEN_VIDEO_DECODER_STYLE}
        onClick={blockMediaEvent}
        onDoubleClick={blockMediaEvent}
        onContextMenu={blockMediaEvent}
        onError={() => setVideoFailed(true)}
      />
    ) : null;

  // Layer 2: crisp GPU <canvas> surface painted from the hidden decoder
  const canvasSurfaceEl = shouldPlayVideo ? (
    <canvas
      ref={canvasRef}
      role="img"
      aria-label={alt}
      data-testid={isMobile ? "sf-tet-canvas-mobile" : "sf-tet-canvas-desktop"}
      width={STAGE_WIDTH}
      height={STAGE_HEIGHT}
      className={`${mediaPositionClass} ${mediaClassName} pointer-events-none absolute inset-0 z-10 select-none transition-opacity duration-300 ease-out ${
        canvasReady ? "opacity-100" : "opacity-0"
      }`}
    />
  ) : null;

  // Layer 3: transparent banner touch shield absorbing tap/double-tap/long-press while keeping pan-y scroll
  const touchShieldEl = (
    <div
      aria-hidden="true"
      data-testid="sf-tet-banner-touch-shield"
      onClick={blockMediaEvent}
      onDoubleClick={blockMediaEvent}
      onContextMenu={blockMediaEvent}
      onDragStart={blockMediaEvent}
      style={TOUCH_SHIELD_STYLE}
      className={`pointer-events-auto absolute inset-0 z-20 touch-pan-y select-none ${mediaClassName}`}
    />
  );

  if (!isMobile) {
    return (
      <div
        ref={stageRef}
        data-testid="sf-tet-dragon-phoenix-desktop"
        data-loop-wraps="0"
        data-max-wrap-gap-ms="0"
        data-canvas-frames="0"
        className={`pointer-events-none isolate relative z-0 h-full w-full overflow-hidden ${surfaceClassName ?? "bg-[#190507]"} ${
          paused ? "sf-seasonal-paused" : ""
        }`}
      >
        {/* Right-anchored 16:9 cinema viewport keeps the full Golden Dragon, Fiery Phoenix & courtyard crisp */}
        <div className="pointer-events-none absolute inset-y-0 right-0 z-0 h-full aspect-video">
          {hiddenVideoDecoderEl}
          <img
            src={TET_POSTER_SRC}
            alt={canvasReady ? "" : alt}
            aria-hidden={canvasReady || undefined}
            width={STAGE_WIDTH}
            height={STAGE_HEIGHT}
            draggable={false}
            fetchPriority={fetchPriority}
            className={`${mediaPositionClass} ${mediaClassName} pointer-events-none relative z-0 select-none`}
          />
          {canvasSurfaceEl}
          {/* Silky left edge feather blending seamlessly into #190507 imperial crimson velvet */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-y-0 left-0 z-30 w-[30%]"
            style={{
              background:
                "linear-gradient(90deg, #190507 0%, rgba(25, 5, 7, 0.86) 28%, rgba(25, 5, 7, 0.32) 64%, rgba(25, 5, 7, 0) 100%)",
            }}
          />
        </div>
        {touchShieldEl}
      </div>
    );
  }

  return (
    <div
      ref={stageRef}
      data-testid="sf-tet-dragon-phoenix-mobile"
      data-loop-wraps="0"
      data-max-wrap-gap-ms="0"
      data-canvas-frames="0"
      className={`pointer-events-none isolate relative z-0 h-full w-full overflow-hidden ${surfaceClassName ?? "bg-[#190507]"} ${
        paused ? "sf-seasonal-paused" : ""
      }`}
    >
      {hiddenVideoDecoderEl}
      <img
        src={TET_POSTER_SRC}
        alt={canvasReady ? "" : alt}
        aria-hidden={canvasReady || undefined}
        width={STAGE_WIDTH}
        height={STAGE_HEIGHT}
        draggable={false}
        fetchPriority={fetchPriority}
        className={`${mediaPositionClass} ${mediaClassName} pointer-events-none relative z-0 select-none`}
      />
      {canvasSurfaceEl}
      {touchShieldEl}
    </div>
  );
}
