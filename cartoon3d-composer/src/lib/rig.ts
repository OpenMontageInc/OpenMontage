import type { Beat, CharacterExpression, RigTuple } from "./schema";

export interface RigPose {
  headBobY: number;
  headTiltZ: number;
  scaleX: number;
  scaleY: number;
  gestureImpulse: number;
  mouthOpen: number;
  bodySwayZ: number;
  bounceY: number;
  activeExpression?: CharacterExpression;
  cameraZoom: number;
}

function clamp01(value: number): number {
  if (value <= 0) return 0;
  if (value >= 1) return 1;
  return value;
}

function raisedCosine(t: number): number {
  if (t <= 0 || t >= 1) return 0;
  return 0.5 * (1 - Math.cos(Math.PI * 2 * t));
}

/**
 * Computes deterministic per-frame rig pose from `useCurrentFrame()`,
 * `rigTuples` ([frame, len, stress][]), and optional `beats`.
 * Zero Math.random() calls.
 */
export function evaluateRigPose(
  frame: number,
  fps: number,
  rigTuples: RigTuple[],
  beats: Beat[] = []
): RigPose {
  const safeFps = fps > 0 ? fps : 30;
  const timeSec = frame / safeFps;

  // Baseline deterministic breathing cycle
  const breath = Math.sin(timeSec * Math.PI * 1.4);
  const idleSway = Math.sin(timeSec * Math.PI * 0.75) * 0.025;

  // Evaluate active speech impulses from rigTuples: [startFrame, lenFrames, stress]
  let speechEnergy = 0;
  let maxStress = 0;

  for (let i = 0; i < rigTuples.length; i++) {
    const [startFrame, rawLen, rawStress] = rigTuples[i];
    const len = rawLen > 1 ? rawLen : 1;
    if (frame >= startFrame && frame <= startFrame + len) {
      const localT = (frame - startFrame) / len;
      const env = raisedCosine(localT);
      const stress = Math.max(0, Math.min(2, rawStress));
      const energy = env * stress;
      if (energy > speechEnergy) {
        speechEnergy = energy;
      }
      if (stress > maxStress) {
        maxStress = stress;
      }
    }
  }

  // Evaluate active beat at current timestamp
  let activeBeat: Beat | undefined;
  for (let i = 0; i < beats.length; i++) {
    const b = beats[i];
    if (timeSec >= b.start_sec && timeSec < b.end_sec) {
      activeBeat = b;
      break;
    }
  }

  let beatBounce = 0;
  let beatTilt = 0;
  let beatImpulse = 0;
  if (activeBeat) {
    const beatLen = Math.max(0.1, activeBeat.end_sec - activeBeat.start_sec);
    const beatT = clamp01((timeSec - activeBeat.start_sec) / beatLen);
    switch (activeBeat.action) {
      case "jump":
        beatBounce = Math.abs(Math.sin(beatT * Math.PI * 2)) * 0.16;
        beatImpulse = 0.7;
        break;
      case "nod":
        beatBounce = -Math.abs(Math.sin(beatT * Math.PI * 3)) * 0.05;
        beatImpulse = 0.45;
        break;
      case "point":
        beatTilt = 0.06 * Math.sin(beatT * Math.PI);
        beatImpulse = 0.85;
        break;
      case "lean":
        beatTilt = 0.08 * Math.sin(beatT * Math.PI);
        beatImpulse = 0.4;
        break;
      case "talk":
        beatImpulse = 0.35;
        break;
      case "idle":
      default:
        break;
    }
  }

  const speechWave = Math.abs(Math.sin(frame * 0.72));
  const mouthOpen = clamp01(speechEnergy * (0.45 + 0.55 * speechWave));
  const gestureImpulse = clamp01(Math.max(speechEnergy * 0.85, beatImpulse));

  // Volume-preserving squash & stretch
  const stretch = breath * 0.015 + speechEnergy * 0.055 + beatBounce * 0.18;
  const scaleY = 1 + stretch;
  const scaleX = 1 / Math.max(0.85, scaleY);

  const headBobY = breath * 0.02 + speechEnergy * 0.045 + beatBounce;
  const headTiltZ =
    idleSway +
    Math.sin(frame * 0.25) * 0.03 * clamp01(maxStress) +
    beatTilt;

  return {
    headBobY,
    headTiltZ,
    scaleX,
    scaleY,
    gestureImpulse,
    mouthOpen,
    bodySwayZ: idleSway * 0.8,
    bounceY: beatBounce,
    activeExpression: activeBeat?.expression,
    cameraZoom: activeBeat?.cameraZoom ?? 1,
  };
}
