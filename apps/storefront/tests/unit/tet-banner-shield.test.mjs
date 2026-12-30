import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolve } from "node:path";

const ROOT = resolve(import.meta.dirname, "../..");
const stageSrc = readFileSync(
  resolve(ROOT, "src/components/tet-dragon-phoenix-stage.tsx"),
  "utf8",
);
const bannerSrc = readFileSync(
  resolve(ROOT, "src/components/tet-2027-season-banner.tsx"),
  "utf8",
);
const carouselSrc = readFileSync(
  resolve(ROOT, "src/components/home-hero-carousel.tsx"),
  "utf8",
);

const stageCode = stageSrc
  .replace(/\/\*[\s\S]*?\*\//g, "")
  .replace(/^\s*\/\/.*$/gm, "");

test("Layer 1: hidden 2x2px z-[-1] hardware video decoder never uses full-size hit target or display:none", () => {
  assert.match(stageCode, /width:\s*"2px"/);
  assert.match(stageCode, /height:\s*"2px"/);
  assert.match(stageCode, /opacity:\s*0\.001/);
  assert.match(stageCode, /zIndex:\s*-1/);
  assert.match(stageCode, /pointerEvents:\s*"none"/);
  assert.match(stageCode, /webkit-playsinline/);
  assert.match(stageCode, /x5-playsinline/);
  assert.match(stageCode, /x5-video-player-type",\s*"h5-page"/);
  assert.match(stageCode, /nodownload nofullscreen noremoteplayback noplaybackrate/);
  assert.match(stageCode, /webkitbeginfullscreen/);
  assert.match(stageCode, /fullscreenchange/);
  assert.match(stageCode, /webkitExitFullscreen/);
  assert.match(stageCode, /aria-hidden="true"/);
  assert.match(stageCode, /tabIndex=\{-1\}/);
  assert.doesNotMatch(stageCode, /display:\s*["']none["']/);
  assert.doesNotMatch(stageCode, /visibility:\s*["']hidden["']/);
  assert.doesNotMatch(stageCode, /-9999px/);
  // Video tag must not be styled full-bleed across the banner
  const videoBlock = stageCode.match(/<video\r?\n[\s\S]*?\/>/);
  assert.ok(videoBlock, "Expected hidden <video /> element");
  assert.doesNotMatch(videoBlock[0], /inset-0|w-full|h-full|aria-label=/);
});

test("Layer 2: GPU canvas surface paints decoded frames with rVFC + rAF fallback", () => {
  const canvasBlock = stageCode.match(/<canvas\r?\n[\s\S]*?\/>/);
  assert.ok(canvasBlock, "Expected <canvas /> element");
  assert.match(canvasBlock[0], /role="img"/);
  assert.match(canvasBlock[0], /aria-label=\{alt\}/);
  assert.match(canvasBlock[0], /pointer-events-none/);
  assert.match(canvasBlock[0], /z-10/);
  assert.match(stageCode, /requestVideoFrameCallback/);
  assert.match(stageCode, /requestAnimationFrame/);
  assert.match(stageCode, /drawImage\(vid,\s*0,\s*0,\s*STAGE_WIDTH,\s*STAGE_HEIGHT\)/);
});

test("Layer 3: transparent touch-pan-y shield sits above media and strictly beneath CTA layers", () => {
  assert.match(stageCode, /data-testid="sf-tet-banner-touch-shield"/);
  assert.match(stageCode, /touch-pan-y/);
  assert.match(stageCode, /pointer-events-auto/);
  assert.match(stageCode, /WebkitTouchCallout:\s*"none"/);
  assert.match(stageCode, /onContextMenu=\{blockMediaEvent\}/);
  assert.match(stageCode, /isolate relative z-0/);
  // Both desktop consumers isolate the stage at z-0 below z-20 CTAs
  assert.match(bannerSrc, /<div className="absolute inset-0 z-0">\s*<TetDragonPhoenixStage/);
  assert.match(carouselSrc, /<div className="absolute inset-0 z-0">\s*<TetDragonPhoenixStage/);
});
