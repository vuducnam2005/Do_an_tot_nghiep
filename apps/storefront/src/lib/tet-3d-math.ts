/**
 * The small 3D engine behind the Tet effects: one pinhole camera, Euler rotations and point sets.
 * Pure functions only, so the maths can be tested without a browser.
 */

/** Focal length of the camera in CSS pixels. z < 0 is in front of the page, z > 0 behind it. */
export const CAMERA_FOCAL = 620;
/** A face turned at least this far towards the light throws a glint. */
export const GLINT_FROM_NZ = 0.86;
const NEAREST = CAMERA_FOCAL * 0.18;

export interface Vec3 {
  x: number;
  y: number;
  z: number;
}

/** How large a point at depth `z` looks. Points that pass the lens stop growing at about 5.5x. */
export function perspectiveScale(z: number): number {
  return CAMERA_FOCAL / Math.max(NEAREST, CAMERA_FOCAL + z);
}

/** Brightness by depth: full in front of the burst, fading to 35% behind it. */
export function depthAlpha(z: number): number {
  return Math.max(0.35, Math.min(1, 0.82 * perspectiveScale(z) ** 1.4));
}

/** `count` unit vectors spread evenly over a sphere (golden-angle spiral). */
export function fibonacciSphere(count: number): Vec3[] {
  const golden = Math.PI * (3 - Math.sqrt(5));
  return Array.from({ length: count }, (_, i) => {
    const y = 1 - (2 * (i + 0.5)) / count;
    const r = Math.sqrt(1 - y * y);
    return { x: Math.cos(golden * i) * r, y, z: Math.sin(golden * i) * r };
  });
}

/** A flat ring seen from the side, tipped towards the viewer by `tilt` and leaning by `lean`. */
export function tiltedRing(count: number, tilt: number, lean = 0): Vec3[] {
  return Array.from({ length: count }, (_, i) => {
    const a = (Math.PI * 2 * i) / count;
    const flatX = Math.cos(a);
    const y = Math.sin(a) * Math.sin(tilt);
    return {
      x: flatX * Math.cos(lean) - y * Math.sin(lean),
      y: flatX * Math.sin(lean) + y * Math.cos(lean),
      z: Math.sin(a) * Math.cos(tilt),
    };
  });
}

export interface Facing {
  /** Canvas transform of a flat sprite after the rotation: setTransform(a, b, c, d, ...). */
  a: number;
  b: number;
  c: number;
  d: number;
  /** Where the sprite's own "towards the viewer" axis points on screen; used to fold a petal. */
  e: number;
  f: number;
  /** How far the face looks at the viewer: 1 front, 0 edge on, -1 back. */
  nz: number;
}

/**
 * Turns a flat sprite by pitch (over its top edge), yaw (over its side) and roll (in the plane).
 * Writes into `out`, because the petal loop calls it dozens of times per frame.
 */
export function faceSprite(pitch: number, yaw: number, roll: number, out: Facing): Facing {
  const cp = Math.cos(pitch);
  const sp = Math.sin(pitch);
  const cy = Math.cos(yaw);
  const sy = Math.sin(yaw);
  const cr = Math.cos(roll);
  const sr = Math.sin(roll);
  out.a = cr * cy;
  out.b = sr * cy;
  out.c = cr * sy * sp - sr * cp;
  out.d = sr * sy * sp + cr * cp;
  out.e = cr * sy * cp + sr * sp;
  out.f = sr * sy * cp - cr * sp;
  out.nz = cp * cy;
  return out;
}

/** 0 until the face catches the light, then a smooth rise to 1 when it looks straight at us. */
export function glintStrength(nz: number): number {
  const t = Math.max(0, Math.min(1, (nz - GLINT_FROM_NZ) / (1 - GLINT_FROM_NZ)));
  return t * t * (3 - 2 * t);
}

/** Stereo position of something at `x`: -0.85 at the left edge, 0.85 at the right edge. */
export function panForX(x: number, viewportWidth: number): number {
  if (!(viewportWidth > 0) || !Number.isFinite(x)) return 0;
  return Math.max(-0.85, Math.min(0.85, (x / viewportWidth) * 1.7 - 0.85));
}
