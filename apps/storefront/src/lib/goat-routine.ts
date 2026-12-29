/**
 * How the goat of the year bounds over the lucky envelope stage. The goat itself is a set of poses drawn
 * ahead of time. This file says, for any moment of the round, which pose it is in and where it is, so both
 * can follow one clock: a late frame shows the right pose for its moment instead of a jump.
 */

/** Poses 0-63 are one bounding stride that closes on itself; the others are listed in the clips below. */
const STRIDE_POSES = 64;
/** In the stride: the hind legs push off, the front legs land again, the pose the walk follows on, the pose it springs into. */
const TAKE_OFF = 34;
const LANDING = 54;
const INTO_WALK = 56;
const OUT_OF_SPRING = 24;

const range = (from: number, to: number) => Array.from({ length: to - from + 1 }, (_, i) => from + i);
const STRIDE = range(0, STRIDE_POSES - 1);
const SLOW_DOWN = [INTO_WALK, ...range(64, 68), ...range(75, 103)];
const LOOK = range(103, 133);
const SPRING = [103, ...range(69, 74), OUT_OF_SPRING];
export const GOAT_POSE_COUNT = 134;

/** Seconds. */
const STRIDE_TIME = 0.56;
const AIR_TIME = 0.46;
const ENTRY_TIME = 0.2;
const SLOW_TIME = 1;
const LOOK_TIME = 1.7;
const HOLD_TIME = 0.3;
const LOOK_AWAY_TIME = 1.1;
const SPRING_TIME = 0.12;
/** How long it needs to reach full speed again. */
const GATHER_TIME = 0.35;

type Side = "left" | "right";
/** A place on the stage: a share of its width, and a share of the goat's own width that is added to it. */
type Place = { stage: number; self: number };
/** Height of the ground above (-) or below (+) its usual line, in stage heights, and the size of the goat. */
type Track = { ground: number; scale: number };
type Beat = { from: number; to: number; clip: readonly number[]; first: number; last: number; pace: (share: number) => number };
type Leg = { from: number; to: number; start: Place; finish: Place; track: Track; facing: 1 | -1; easing: string };
type Leap = { up: number; down: number };
export type GoatRoutine = { seconds: number; beats: Beat[]; legs: Leg[]; leaps: Leap[] };

const EDGE: Record<Side, Place> = { left: { stage: 0, self: -110 }, right: { stage: 100, self: 10 } };
const NEAR: Track = { ground: 0, scale: 1 };
/** Exact parabolas, so that speeds meet where one leg follows another. */
const SLOWING = "cubic-bezier(0.3333, 0.6667, 0.6667, 1)";
const GATHERING = "cubic-bezier(0.3333, 0, 0.6667, 0.3333)";

const other = (side: Side): Side => (side === "left" ? "right" : "left");
const between = (a: Place, b: Place, share: number): Place => ({
  stage: a.stage + (b.stage - a.stage) * share,
  self: a.self + (b.self - a.self) * share,
});

const steady = (share: number) => share;
const gentle = (share: number) => share * share * (3 - 2 * share);
const tiring = (share: number) => share * (1.5 - 0.5 * share);
/** Hangs in the air stretched out, and leaves and lands at the speed of the run. */
const RUN_SPEED = ((STRIDE_POSES / STRIDE_TIME) * AIR_TIME) / (LANDING - TAKE_OFF);
const hanging = (share: number) =>
  share * (RUN_SPEED + share * (3 - 3 * RUN_SPEED + share * (2 * RUN_SPEED - 2)));

export function goatRoutine(wide: boolean): GoatRoutine {
  const beats: Beat[] = [];
  const legs: Leg[] = [];
  const leaps: Leap[] = [];
  let now = 0;

  const beat = (seconds: number, clip: readonly number[], first: number, last: number, pace = steady) => {
    beats.push({ from: now, to: now + seconds, clip, first, last, pace });
    now += seconds;
  };
  const run = (first: number, last: number) => beat(((last - first) / STRIDE_POSES) * STRIDE_TIME, STRIDE, first, last);
  const bound = (first = 0) => {
    run(first, TAKE_OFF);
    leaps.push({ up: now, down: now + AIR_TIME });
    beat(AIR_TIME, STRIDE, TAKE_OFF, LANDING, hanging);
    run(LANDING, STRIDE_POSES);
  };
  const go = (from: number, to: number, start: Place, finish: Place, track: Track, facing: 1 | -1, easing = "linear") => {
    legs.push({ from, to, start, finish, track, facing, easing });
  };

  /** Straight across, a bound for every `true`. */
  const cross = (side: Side, track: Track, strides: readonly boolean[]) => {
    const from = now;
    strides.forEach((leaps) => (leaps ? bound() : run(0, STRIDE_POSES)));
    go(from, now, EDGE[side], EDGE[other(side)], track, side === "left" ? 1 : -1);
  };

  /** Comes in, slows to a stop, looks at the shopper and springs away. */
  const visit = (side: Side) => {
    const track: Track = wide ? { ground: 6, scale: 1.12 } : { ground: 0, scale: 1.08 };
    const share = wide ? 17 : 46;
    const spot: Place = { stage: side === "left" ? share : 100 - share, self: -50 };
    const facing = side === "left" ? 1 : -1;

    const enters = now;
    run(INTO_WALK - (ENTRY_TIME / STRIDE_TIME) * STRIDE_POSES, INTO_WALK);
    const slows = now;
    beat(SLOW_TIME, SLOW_DOWN, 0, SLOW_DOWN.length - 1, tiring);
    const mark = between(EDGE[side], spot, ENTRY_TIME / (ENTRY_TIME + SLOW_TIME / 2));
    go(enters, slows, EDGE[side], mark, track, facing);
    go(slows, now, mark, spot, track, facing, SLOWING);

    const stands = now;
    beat(LOOK_TIME, LOOK, 0, LOOK.length - 1, gentle);
    beat(HOLD_TIME, LOOK, LOOK.length - 1, LOOK.length - 1);
    beat(LOOK_AWAY_TIME, LOOK, LOOK.length - 1, 0, gentle);
    go(stands, now, spot, spot, track, facing);

    const leaves = now;
    beat(SPRING_TIME, SPRING, 0, SPRING.length - 1);
    bound(OUT_OF_SPRING);
    run(0, STRIDE_POSES);
    if (wide) run(0, STRIDE_POSES);
    const atSpeed = between(spot, EDGE[other(side)], GATHER_TIME / 2 / (now - leaves - GATHER_TIME / 2));
    go(leaves, leaves + GATHER_TIME, spot, atSpeed, track, facing, GATHERING);
    go(leaves + GATHER_TIME, now, atSpeed, EDGE[other(side)], track, facing);
  };

  const far: Track = wide ? { ground: -15, scale: 0.66 } : { ground: 40, scale: 0.92 };
  const nearStrides = wide ? [true, false, true] : [false, true];
  const farStrides = wide ? [false, true, false, true] : [true, false];
  cross("left", NEAR, nearStrides);
  cross("right", far, farStrides);
  visit("left");
  cross("right", far, farStrides);
  cross("left", NEAR, nearStrides);
  visit("right");
  return { seconds: now, beats, legs, leaps };
}

/** The two poses around a moment of the round and how far it is from the first to the second. */
export function goatPose(routine: GoatRoutine, seconds: number): { pose: number; next: number; mix: number } {
  const { beats } = routine;
  const { from, to, clip, first, last, pace } = beats.find((beat) => seconds < beat.to) ?? beats[beats.length - 1];
  const at = first + (last - first) * pace(Math.min(1, Math.max(0, (seconds - from) / (to - from))));
  const pose = Math.floor(at);
  const pick = (i: number) => (clip === STRIDE ? clip[(i + STRIDE_POSES) % STRIDE_POSES] : clip[Math.min(i, clip.length - 1)]);
  return { pose: pick(pose), next: pick(pose + 1), mix: at - pose };
}

const css = ({ stage, self }: Place) => `calc(${stage.toFixed(3)}vw + ${self.toFixed(3)}%)`;

/** The path across the stage for one round, as Web Animations keyframes. */
export function goatPath({ seconds, legs }: GoatRoutine): Keyframe[] {
  return legs.flatMap(({ from, to, start, finish, track, facing, easing }) => {
    const at = (place: Place) =>
      `translate3d(${css(place)}, ${track.ground}vh, 0) scale(${track.scale * facing}, ${track.scale})`;
    return [
      { offset: from / seconds, transform: at(start), easing },
      { offset: Math.min(1, to / seconds), transform: at(finish), easing: "linear" },
    ];
  });
}

/** The leaps for one round: `lifted` at the top of each, `still` on the ground. */
export function goatLeaps({ seconds, leaps }: GoatRoutine, still: Keyframe, lifted: Keyframe): Keyframe[] {
  return [
    { ...still, offset: 0 },
    ...leaps.flatMap(({ up, down }) => [
      { ...still, offset: up / seconds, easing: SLOWING },
      { ...lifted, offset: (up + down) / 2 / seconds, easing: GATHERING },
      { ...still, offset: down / seconds },
    ]),
    { ...still, offset: 1 },
  ];
}

/** Where and when gold dust flies up: under the front hooves at every landing. */
export function goatLandings({ seconds, legs, leaps }: GoatRoutine): { offset: number; transform: string }[] {
  return leaps.map(({ down }) => {
    const { from, to, start, finish, track, facing } = legs.find((leg) => down > leg.from && down <= leg.to) ?? legs[0];
    const place = between(start, finish, (down - from) / (to - from));
    return {
      offset: down / seconds,
      transform: `translate3d(${css({ ...place, self: place.self + 18 * facing })}, ${track.ground}vh, 0) scale(${track.scale})`,
    };
  });
}
