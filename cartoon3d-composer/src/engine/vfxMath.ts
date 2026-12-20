import type { StoryShot, TransitionType, VfxEvent } from "../lib/schema.ts";

export interface ActiveShotResult {
  shot: StoryShot;
  index: number;
  localSec: number;
}

export function resolveActiveShot(
  shots: readonly StoryShot[],
  globalSec: number
): ActiveShotResult {
  if (shots.length === 0) {
    throw new Error("C3DStorySpec.shots cannot be empty");
  }
  const t = Math.max(0, globalSec);
  for (let i = 0; i < shots.length; i++) {
    const s = shots[i];
    if (t >= s.start_sec && t < s.end_sec) {
      return { shot: s, index: i, localSec: t - s.start_sec };
    }
    // If there's a tiny gap before the next shot, clamp to the earlier shot
    if (i < shots.length - 1 && t >= s.end_sec && t < shots[i + 1].start_sec) {
      return { shot: s, index: i, localSec: Math.max(0, s.end_sec - s.start_sec) };
    }
  }
  // Beyond last shot end_sec -> clamp to last shot
  if (t < shots[0].start_sec) {
    return { shot: shots[0], index: 0, localSec: 0 };
  }
  const lastIdx = shots.length - 1;
  const last = shots[lastIdx];
  return {
    shot: last,
    index: lastIdx,
    localSec: Math.max(0, last.end_sec - last.start_sec),
  };
}

export function computeTransitionOverlay(
  transitionType: TransitionType,
  localFrame: number,
  durationFrames: number
): { color: string; opacity: number } {
  if (transitionType === "cut" || durationFrames <= 0 || localFrame >= durationFrames) {
    return { color: "#000000", opacity: 0 };
  }
  const f = Math.max(0, localFrame);
  const progress = Math.min(1, f / durationFrames);
  const opacity = Number(((1 - progress) * (transitionType === "flash" ? 0.92 : 0.88)).toFixed(4));
  const color =
    transitionType === "flash"
      ? "#ffffff"
      : transitionType === "dip_warm"
      ? "#fbbf24"
      : "#020617";
  return { color, opacity };
}

export function computeLightningBoost(
  vfxEvents: readonly VfxEvent[],
  globalSec: number
): number {
  let maxBoost = 0;
  for (const ev of vfxEvents) {
    if (ev.type !== "lightning_flash" && ev.type !== "impact_flash") continue;
    if (globalSec >= ev.start_sec && globalSec <= ev.end_sec) {
      const span = Math.max(0.05, ev.end_sec - ev.start_sec);
      const u = (globalSec - ev.start_sec) / span;
      // Double-flicker lightning envelope
      const flicker =
        u < 0.25
          ? 1 - u * 2.2
          : u < 0.45
          ? 0.35
          : u < 0.7
          ? 0.9 - (u - 0.45) * 2.0
          : Math.max(0, 1 - (u - 0.7) / 0.3) * 0.4;
      const val = Math.max(0, Math.min(1, flicker * (ev.intensity ?? 0.9)));
      if (val > maxBoost) maxBoost = val;
    }
  }
  return maxBoost;
}
