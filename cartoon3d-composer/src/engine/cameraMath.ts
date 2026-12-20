import type { ShotCamera, VfxEvent } from "../lib/schema.ts";

export interface CameraState {
  position: [number, number, number];
  lookAt: [number, number, number];
  fov: number;
  rollRad: number;
}

function clamp01(v: number): number {
  return Math.min(1, Math.max(0, v));
}

function applyEase(t: number, ease: ShotCamera["ease"]): number {
  const c = clamp01(t);
  if (ease === "linear") return c;
  if (ease === "easeOut") return 1 - Math.pow(1 - c, 3);
  // smooth (smootherstep)
  return c * c * c * (c * (c * 6 - 15) + 10);
}

function lerp(a: number, b: number, t: number): number {
  return a + (b - a) * t;
}

export function computeCameraState(
  camera: ShotCamera,
  shotLocalFrame: number,
  shotDurationFrames: number,
  fps: number,
  vfxEvents: VfxEvent[],
  globalSec: number
): CameraState {
  const denom = Math.max(1, shotDurationFrames - 1);
  const rawT = shotDurationFrames <= 1 ? 0 : clamp01(shotLocalFrame / denom);
  const t = applyEase(rawT, camera.ease ?? "smooth");

  let px = lerp(camera.from[0], camera.to[0], t);
  let py = lerp(camera.from[1], camera.to[1], t);
  let pz = lerp(camera.from[2], camera.to[2], t);

  // Subtle Shorts safeCenter bias on lookAt so lead stays inside x=[0.04..0.84], y=[0.08..0.75]
  const safeOffsetX = (0.5 - camera.safeCenter[0]) * 1.1;
  const safeOffsetY = (camera.safeCenter[1] - 0.5) * 0.9;
  let lx = lerp(camera.lookFrom[0], camera.lookTo[0], t) + safeOffsetX;
  let ly = lerp(camera.lookFrom[1], camera.lookTo[1], t) + safeOffsetY;
  const lz = lerp(camera.lookFrom[2], camera.lookTo[2], t);

  const baseFov = lerp(camera.fovFrom ?? 42, camera.fovTo ?? 40, t);
  const zoom = Math.max(0.5, camera.zoom ?? 1);
  const fov = Math.max(14, Math.min(95, baseFov / zoom));

  let rollRad = ((camera.rollDeg ?? 0) * Math.PI) / 180;

  // Deterministic high-frequency kick-shake from active camera_shake events
  for (const ev of vfxEvents) {
    if (ev.type !== "camera_shake") continue;
    if (globalSec >= ev.start_sec && globalSec <= ev.end_sec) {
      const span = Math.max(0.05, ev.end_sec - ev.start_sec);
      const prog = clamp01((globalSec - ev.start_sec) / span);
      const decay = 1 - prog * 0.7;
      const frameIdx = Math.round(globalSec * Math.max(1, fps));
      const sign = frameIdx % 2 === 0 ? 1 : -1;
      const amp = (ev.intensity ?? 0.8) * 0.09 * decay;
      px += sign * amp;
      py += Math.cos(frameIdx * 2.3) * amp * 0.65;
      lx += sign * amp * 0.45;
      rollRad += sign * amp * 0.14;
    }
  }

  return {
    position: [px, py, pz],
    lookAt: [lx, ly, lz],
    fov,
    rollRad,
  };
}
