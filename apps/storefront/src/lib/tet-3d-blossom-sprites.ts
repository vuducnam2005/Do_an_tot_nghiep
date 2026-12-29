/**
 * Peach and apricot blossoms, gold leaf and lucky coins, painted once into offscreen canvases.
 * Animation loops only stamp them with `drawImage`: no gradient or blur work ever runs per frame.
 */

const PETAL_PX = 96;
const BLOSSOM_PX = 128;
const FLAKE_PX = 56;
const COIN_PX = 128;
const BLUR_TAPS = 24;

export type BlossomKind = "maiPetal" | "daoPetal" | "maiBlossom" | "daoBlossom" | "goldFoilFlake";

export interface BlossomSprite {
  front: HTMLCanvasElement;
  /** The shaded underside, seen while the petal is turned away. */
  back: HTMLCanvasElement;
  /** The same shape out of focus, for petals that pass close to the lens. */
  bokeh: HTMLCanvasElement;
}

type Paint = (ctx: CanvasRenderingContext2D, size: number) => void;

interface PetalTone {
  tip: string;
  body: string;
  base: string;
  vein: string;
  edge: string;
  shade: string;
  /** Wavy tip for apricot petals, a small notch for peach petals. */
  notch: number;
}

const MAI: PetalTone = {
  tip: "#FEF9C3",
  body: "#FACC15",
  base: "#D97706",
  vein: "rgba(161, 82, 6, 0.3)",
  edge: "rgba(180, 95, 6, 0.62)",
  shade: "rgba(146, 64, 14, 0.3)",
  notch: 0.03,
};

const DAO: PetalTone = {
  tip: "#FFF1F2",
  body: "#FB7185",
  base: "#E11D48",
  vein: "rgba(159, 18, 57, 0.24)",
  edge: "rgba(190, 40, 80, 0.55)",
  shade: "rgba(136, 19, 55, 0.26)",
  notch: 0.09,
};

function paintCanvas(size: number, paint: Paint): HTMLCanvasElement {
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");
  if (ctx) paint(ctx, size);
  return canvas;
}

/** One petal standing on its base at (0, 0) and growing up to (0, -length). */
function tracePetal(ctx: CanvasRenderingContext2D, length: number, width: number, notch: number) {
  const half = width / 2;
  ctx.beginPath();
  ctx.moveTo(0, 0);
  ctx.bezierCurveTo(-half * 0.55, -length * 0.16, -half * 1.12, -length * 0.42, -half, -length * 0.7);
  ctx.bezierCurveTo(-half * 0.92, -length * 0.93, -half * 0.42, -length * 1.03, 0, -length * (1 - notch));
  ctx.bezierCurveTo(half * 0.46, -length * 1.02, half * 0.98, -length * 0.9, half * 0.98, -length * 0.66);
  ctx.bezierCurveTo(half * 1.06, -length * 0.4, half * 0.5, -length * 0.14, 0, 0);
  ctx.closePath();
}

function paintPetal(ctx: CanvasRenderingContext2D, length: number, width: number, tone: PetalTone) {
  tracePetal(ctx, length, width, tone.notch);
  const body = ctx.createRadialGradient(0, 0, length * 0.04, 0, -length * 0.2, length * 0.92);
  body.addColorStop(0, tone.base);
  body.addColorStop(0.3, tone.body);
  body.addColorStop(0.68, tone.body);
  body.addColorStop(1, tone.tip);
  ctx.fillStyle = body;
  ctx.fill();

  ctx.save();
  ctx.clip();
  // Light from the upper left, so the petal looks cupped rather than flat.
  const sheen = ctx.createLinearGradient(-width / 2, -length, width / 2, 0);
  sheen.addColorStop(0, "rgba(255, 255, 255, 0.6)");
  sheen.addColorStop(0.4, "rgba(255, 255, 255, 0.08)");
  sheen.addColorStop(1, "rgba(120, 30, 20, 0.16)");
  ctx.fillStyle = sheen;
  ctx.fillRect(-width, -length * 1.1, width * 2, length * 1.2);
  ctx.strokeStyle = tone.vein;
  ctx.lineWidth = Math.max(0.8, length * 0.012);
  for (const lean of [-0.62, -0.32, 0, 0.32, 0.62]) {
    ctx.beginPath();
    ctx.moveTo(0, -length * 0.06);
    ctx.quadraticCurveTo(lean * width * 0.3, -length * 0.42, lean * width * 0.62, -length * (0.86 - Math.abs(lean) * 0.14));
    ctx.stroke();
  }
  ctx.restore();

  tracePetal(ctx, length, width, tone.notch);
  ctx.strokeStyle = tone.edge;
  ctx.lineWidth = Math.max(1, length * 0.018);
  ctx.stroke();
}

function petalPaint(tone: PetalTone): Paint {
  return (ctx, size) => {
    ctx.translate(size / 2, size * 0.93);
    paintPetal(ctx, size * 0.86, size * 0.72, tone);
  };
}

function blossomPaint(tone: PetalTone, heart: string, pollen: string): Paint {
  return (ctx, size) => {
    const reach = size * 0.45;
    ctx.translate(size / 2, size / 2);
    for (let i = 0; i < 5; i++) {
      ctx.save();
      ctx.rotate((Math.PI * 2 * i) / 5);
      ctx.translate(0, -size * 0.03);
      paintPetal(ctx, reach, reach * 0.94, tone);
      ctx.restore();
    }
    const glow = ctx.createRadialGradient(0, 0, 0, 0, 0, size * 0.12);
    glow.addColorStop(0, heart);
    glow.addColorStop(1, "rgba(180, 40, 30, 0)");
    ctx.fillStyle = glow;
    ctx.fillRect(-size / 2, -size / 2, size, size);
    ctx.lineWidth = size * 0.011;
    for (let i = 0; i < 15; i++) {
      const angle = (Math.PI * 2 * i) / 15;
      const far = size * (i % 2 === 0 ? 0.17 : 0.125);
      const x = Math.cos(angle) * far;
      const y = Math.sin(angle) * far;
      ctx.strokeStyle = pollen;
      ctx.beginPath();
      ctx.moveTo(Math.cos(angle) * size * 0.03, Math.sin(angle) * size * 0.03);
      ctx.lineTo(x, y);
      ctx.stroke();
      ctx.fillStyle = i % 3 === 0 ? "#FFFBEB" : pollen;
      ctx.beginPath();
      ctx.arc(x, y, size * 0.017, 0, Math.PI * 2);
      ctx.fill();
    }
  };
}

const flakePaint: Paint = (ctx, size) => {
  const leaf = ctx.createLinearGradient(0, 0, size, size);
  leaf.addColorStop(0, "#FFF7D6");
  leaf.addColorStop(0.32, "#FCD34D");
  leaf.addColorStop(0.55, "#FFFBEB");
  leaf.addColorStop(0.72, "#D97706");
  leaf.addColorStop(1, "#FBBF24");
  ctx.fillStyle = leaf;
  ctx.strokeStyle = "rgba(161, 82, 6, 0.6)";
  ctx.lineWidth = 1.4;
  ctx.beginPath();
  // A torn scrap of leaf, not a neat square.
  const corners = [
    [0.18, 0.3],
    [0.44, 0.1],
    [0.62, 0.2],
    [0.86, 0.26],
    [0.78, 0.54],
    [0.9, 0.78],
    [0.56, 0.84],
    [0.34, 0.92],
    [0.24, 0.66],
    [0.1, 0.52],
  ];
  corners.forEach(([x, y], i) => (i === 0 ? ctx.moveTo(x * size, y * size) : ctx.lineTo(x * size, y * size)));
  ctx.closePath();
  ctx.fill();
  ctx.stroke();
};

function shadeOf(front: HTMLCanvasElement, shade: string): HTMLCanvasElement {
  return paintCanvas(front.width, (ctx, size) => {
    ctx.drawImage(front, 0, 0);
    ctx.globalCompositeOperation = "source-atop";
    ctx.fillStyle = shade;
    ctx.fillRect(0, 0, size, size);
  });
}

/** Lens blur made of many faint copies, because Safari has no blur filter on canvases. */
function blurOf(front: HTMLCanvasElement): HTMLCanvasElement {
  return paintCanvas(front.width, (ctx, size) => {
    const inner = size * 0.8;
    ctx.globalCompositeOperation = "lighter";
    ctx.globalAlpha = 1 / BLUR_TAPS;
    for (let i = 0; i < BLUR_TAPS; i++) {
      const angle = i * 2.4;
      const r = size * 0.09 * Math.sqrt((i + 0.5) / BLUR_TAPS);
      ctx.drawImage(
        front,
        (size - inner) / 2 + Math.cos(angle) * r,
        (size - inner) / 2 + Math.sin(angle) * r,
        inner,
        inner,
      );
    }
  });
}

const RECIPES: Record<BlossomKind, { size: number; paint: Paint; shade: string }> = {
  maiPetal: { size: PETAL_PX, paint: petalPaint(MAI), shade: MAI.shade },
  daoPetal: { size: PETAL_PX, paint: petalPaint(DAO), shade: DAO.shade },
  maiBlossom: { size: BLOSSOM_PX, paint: blossomPaint(MAI, "#B45309", "#C2410C"), shade: MAI.shade },
  daoBlossom: { size: BLOSSOM_PX, paint: blossomPaint(DAO, "#BE123C", "#FACC15"), shade: DAO.shade },
  goldFoilFlake: { size: FLAKE_PX, paint: flakePaint, shade: "rgba(120, 53, 15, 0.34)" },
};

const sprites = new Map<BlossomKind, BlossomSprite>();

export function blossomSprite(kind: BlossomKind): BlossomSprite {
  const hit = sprites.get(kind);
  if (hit) return hit;
  const { size, paint, shade } = RECIPES[kind];
  const front = paintCanvas(size, paint);
  const sprite = { front, back: shadeOf(front, shade), bokeh: blurOf(front) };
  sprites.set(kind, sprite);
  return sprite;
}

let coinFace: HTMLCanvasElement | null = null;

/** A struck gold coin with a raised rim and the word "Lộc". */
function coinFaceSprite(): HTMLCanvasElement {
  coinFace ??= paintCanvas(COIN_PX, (ctx, size) => {
    const c = size / 2;
    const disc = (radius: number, fill: string | CanvasGradient) => {
      ctx.fillStyle = fill;
      ctx.beginPath();
      ctx.arc(c, c, radius, 0, Math.PI * 2);
      ctx.fill();
    };
    const rim = ctx.createLinearGradient(0, 0, size, size);
    rim.addColorStop(0, "#FFF3C4");
    rim.addColorStop(0.45, "#F5B93A");
    rim.addColorStop(1, "#A85B08");
    disc(c - 1, rim);
    const well = ctx.createLinearGradient(size, size, 0, 0);
    well.addColorStop(0, "#FDE68A");
    well.addColorStop(0.5, "#F2AE27");
    well.addColorStop(1, "#C97A0E");
    disc(c * 0.82, well);
    ctx.strokeStyle = "rgba(146, 64, 14, 0.6)";
    ctx.lineWidth = 1.6;
    ctx.beginPath();
    ctx.arc(c, c, c * 0.82, 0, Math.PI * 2);
    ctx.stroke();
    ctx.setLineDash([2, 5]);
    ctx.beginPath();
    ctx.arc(c, c, c * 0.9, 0, Math.PI * 2);
    ctx.stroke();
    ctx.font = `700 ${Math.round(size * 0.36)}px Georgia, "Times New Roman", serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillStyle = "rgba(255, 247, 214, 0.95)";
    ctx.fillText("Lộc", c - 1, c - 0.5);
    ctx.fillStyle = "#92400E";
    ctx.fillText("Lộc", c + 0.5, c + 1.5);
  });
  return coinFace;
}

/**
 * A coin turning around its upright axis. Edge on, its milled rim is all that shows, which is what
 * makes it read as a thick piece of metal instead of a flat disc.
 */
export function drawSpinningCoin(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  size: number,
  angle: number,
) {
  const cos = Math.cos(angle);
  const halfThickness = (Math.sin(angle) * size * 0.14) / 2;
  const halfWidth = (Math.abs(cos) * size) / 2;
  const towards = cos >= 0 ? halfThickness : -halfThickness;
  const r = size / 2;

  ctx.fillStyle = "#B4690E";
  ctx.beginPath();
  ctx.ellipse(x - towards, y, Math.max(0.6, halfWidth), r, 0, 0, Math.PI * 2);
  ctx.rect(x - Math.abs(towards), y - r, Math.abs(towards) * 2, size);
  ctx.fill();
  // A bright line down the rim where it catches the light.
  ctx.fillStyle = "#FCD34D";
  ctx.fillRect(x - Math.abs(towards) * 0.35, y - r * 0.94, Math.max(0.5, Math.abs(towards) * 0.5), size * 0.94);
  if (halfWidth > 0.8) {
    ctx.drawImage(coinFaceSprite(), x + towards - halfWidth, y - r, halfWidth * 2, size);
  }
}

/** Paints everything while the page is idle, one sprite at a time. */
export function warmBlossomSprites(): () => void {
  const jobs: Array<() => void> = (Object.keys(RECIPES) as BlossomKind[]).map((kind) => () => blossomSprite(kind));
  jobs.push(coinFaceSprite);
  let timer = window.setTimeout(function next() {
    jobs.shift()?.();
    if (jobs.length > 0) timer = window.setTimeout(next, 24);
  }, 200);
  return () => window.clearTimeout(timer);
}
