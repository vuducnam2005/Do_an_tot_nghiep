"use client";

import { useEffect, useRef, useState, useSyncExternalStore } from "react";
import { isPageInSight, watchPageInSight } from "@/lib/page-in-sight";

const ASSET_VER = "20261229-optflow";
const TET_VIDEO_SRC = "/videos/tet-2027-dragon-phoenix-loop.mp4?v=20261229-light";
const TET_POSTER_SRC = `/images/banners/tet-2027-hero-poster.webp?v=${ASSET_VER}`;

interface VideoFrameMetadata {
  presentationTime: number;
  expectedDisplayTime: number;
  width: number;
  height: number;
  mediaTime: number;
  presentedFrames: number;
}

type VideoWithFrameCallback = HTMLVideoElement & {
  requestVideoFrameCallback?: (cb: (now: number, meta: VideoFrameMetadata) => void) => number;
  cancelVideoFrameCallback?: (handle: number) => void;
};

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
 * Zero-Stutter Single-Decoder RAM-Cached Looping Stage for the Tet 2027 "Rồng Bay Phượng Múa" Hero.
 *
 * Pairs an optical-flow morphed, zero-B-frame (`-bf 0`) H.264 loop with an in-memory `blob:` URL
 * so the browser hardware decoder wraps `duration -> 0` straight from RAM in a single frame cadence
 * with zero HTTP 206 range round-trips, zero dual-decoder contention, and zero double-crossfade ghosting.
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

  const [internalPaused, setInternalPaused] = useState(false);
  const [videoFailed, setVideoFailed] = useState(false);
  const [videoSrc, setVideoSrc] = useState<string | null>(() => cachedBlobUrl);
  const [videoVisible, setVideoVisible] = useState(false);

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
    const vid = videoRef.current as VideoWithFrameCallback | null;
    if (!vid) return;

    if (paused) {
      vid.pause();
      return;
    }

    const playPromise = vid.play();
    if (playPromise && typeof playPromise.catch === "function") {
      playPromise.catch(() => {
        // Strict autoplay policy: crisp frame-0 WebP poster stays visible underneath.
      });
    }

    // Measure actual wrap continuity in real time via requestVideoFrameCallback
    if (typeof vid.requestVideoFrameCallback !== "function") return;
    let handle = 0;
    let prevMediaTime = -1;
    let prevNow = 0;
    let wraps = 0;
    let maxWrapGapMs = 0;

    const onFrame = (now: number, meta: VideoFrameMetadata) => {
      if (prevMediaTime >= 0 && meta.mediaTime + 1.0 < prevMediaTime) {
        wraps += 1;
        const gap = Math.round(now - prevNow);
        if (gap > maxWrapGapMs) maxWrapGapMs = gap;
        stageRef.current?.setAttribute("data-loop-wraps", String(wraps));
        stageRef.current?.setAttribute("data-max-wrap-gap-ms", String(maxWrapGapMs));
      }
      prevMediaTime = meta.mediaTime;
      prevNow = now;
      handle = vid.requestVideoFrameCallback?.(onFrame) ?? 0;
    };

    handle = vid.requestVideoFrameCallback(onFrame);
    return () => {
      if (handle && typeof vid.cancelVideoFrameCallback === "function") {
        vid.cancelVideoFrameCallback(handle);
      }
    };
  }, [shouldPlayVideo, videoSrc, paused]);

  const mediaPositionClass = isMobile
    ? "h-full w-full object-cover object-[72%_50%]"
    : "h-full w-full object-cover object-center";

  const videoEl =
    shouldPlayVideo && videoSrc ? (
      <video
        ref={videoRef}
        data-testid={isMobile ? "sf-tet-video-mobile" : "sf-tet-video-desktop"}
        src={videoSrc}
        aria-label={alt}
        width={1280}
        height={720}
        autoPlay
        loop
        muted
        playsInline
        preload="auto"
        disablePictureInPicture
        disableRemotePlayback
        onPlaying={() => setVideoVisible(true)}
        onError={() => setVideoFailed(true)}
        className={`${mediaPositionClass} ${mediaClassName} absolute inset-0 z-10 transition-opacity duration-300 ease-out ${
          videoVisible ? "opacity-100" : "opacity-0"
        }`}
      />
    ) : null;

  if (!isMobile) {
    return (
      <div
        ref={stageRef}
        data-testid="sf-tet-dragon-phoenix-desktop"
        data-loop-wraps="0"
        data-max-wrap-gap-ms="0"
        className={`pointer-events-none relative h-full w-full overflow-hidden ${surfaceClassName ?? "bg-[#190507]"} ${
          paused ? "sf-seasonal-paused" : ""
        }`}
      >
        {/* Right-anchored 16:9 cinema viewport keeps the full Golden Dragon, Fiery Phoenix & courtyard crisp */}
        <div className="absolute inset-y-0 right-0 h-full aspect-video">
          <img
            src={TET_POSTER_SRC}
            alt={alt}
            width={1280}
            height={720}
            fetchPriority={fetchPriority}
            className={`${mediaPositionClass} ${mediaClassName} relative z-0`}
          />
          {videoEl}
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
      </div>
    );
  }

  return (
    <div
      ref={stageRef}
      data-testid="sf-tet-dragon-phoenix-mobile"
      data-loop-wraps="0"
      data-max-wrap-gap-ms="0"
      className={`pointer-events-none relative h-full w-full overflow-hidden ${surfaceClassName ?? "bg-[#190507]"} ${
        paused ? "sf-seasonal-paused" : ""
      }`}
    >
      <img
        src={TET_POSTER_SRC}
        alt={alt}
        width={1280}
        height={720}
        fetchPriority={fetchPriority}
        className={`${mediaPositionClass} ${mediaClassName} relative z-0`}
      />
      {videoEl}
    </div>
  );
}
