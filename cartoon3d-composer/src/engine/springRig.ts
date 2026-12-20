import type { RigTuple, StoryAction, StoryExpression } from "../lib/schema.ts";

export interface ArmPose {
  shoulderX: number;
  shoulderZ: number;
  elbowX: number;
}

export interface LegPose {
  hipX: number;
  kneeX: number;
}

export interface ArticulatedPose {
  headBobY: number;
  headPitchX: number;
  headYawY: number;
  headTiltZ: number;
  torsoLeanX: number;
  torsoSwayZ: number;
  torsoBreathScaleY: number;
  leftArm: ArmPose;
  rightArm: ArmPose;
  leftLeg: LegPose;
  rightLeg: LegPose;
  mouthOpen: number;
  isBlinking: boolean;
  sweatActive: boolean;
  groundedOffsetY: number;
}

export interface EvaluateStickmanPoseParams {
  frame: number;
  fps: number;
  action: StoryAction;
  expression: StoryExpression;
  seed: number;
  rigTuples?: RigTuple[];
  isSpeaking?: boolean;
  leverProgress?: number;
}

function computeSpeechEnvelope(
  frame: number,
  rigTuples: RigTuple[],
  isSpeaking: boolean
): number {
  if (!isSpeaking || rigTuples.length === 0) return 0;
  let maxEnv = 0;
  for (const [startFrame, lenFrames, stress] of rigTuples) {
    if (lenFrames <= 0) continue;
    if (frame >= startFrame && frame < startFrame + lenFrames) {
      const t = (frame - startFrame) / lenFrames;
      const env = 0.5 * (1 - Math.cos(2 * Math.PI * t)) * Math.min(1.5, Math.max(0.2, stress));
      if (env > maxEnv) maxEnv = env;
    }
  }
  return Math.min(1, maxEnv);
}

export function evaluateStickmanPose(
  params: EvaluateStickmanPoseParams
): ArticulatedPose {
  const {
    frame,
    fps,
    action,
    expression,
    seed,
    rigTuples = [],
    isSpeaking = false,
    leverProgress = 0.5,
  } = params;

  const t = frame / Math.max(1, fps);
  const phase = seed * 1.37;

  // Continuous life layer (never frozen)
  const breath = Math.sin(t * 2.4 + phase);
  const torsoBreathScaleY = 1 + 0.025 * breath;
  const torsoSwayZ = 0.022 * Math.sin(t * 1.15 + phase * 0.7);
  const headBobY = 0.012 * Math.sin(t * 2.4 + phase - 0.5);
  const isBlinking =
    expression === "sleeping" || ((frame + Math.abs(seed) * 37) % 108) < 4;

  const mouthOpen = computeSpeechEnvelope(frame, rigTuples, isSpeaking);
  const speechNod = mouthOpen * 0.09 * Math.sin(t * 16 + phase);

  let headPitchX = speechNod;
  let headYawY = 0.04 * Math.sin(t * 0.9 + phase);
  let headTiltZ = 0.035 * Math.cos(t * 1.1 + phase);
  let torsoLeanX = 0.02 * breath;
  let groundedOffsetY = 0;

  let leftArm: ArmPose = {
    shoulderX: 0.08 + 0.05 * Math.sin(t * 2.1 + phase),
    shoulderZ: 0.14,
    elbowX: -0.22,
  };
  let rightArm: ArmPose = {
    shoulderX: 0.08 - 0.05 * Math.sin(t * 2.1 + phase),
    shoulderZ: -0.14,
    elbowX: -0.22,
  };
  let leftLeg: LegPose = { hipX: 0, kneeX: 0 };
  let rightLeg: LegPose = { hipX: 0, kneeX: 0 };

  switch (action) {
    case "talk": {
      const gesture = Math.sin(t * 5.2 + phase) * (0.25 + mouthOpen * 0.45);
      rightArm = { shoulderX: -0.55 + gesture, shoulderZ: -0.22, elbowX: -0.75 };
      leftArm = { shoulderX: -0.2 + 0.12 * Math.cos(t * 3.1), shoulderZ: 0.18, elbowX: -0.45 };
      torsoLeanX = 0.06 + mouthOpen * 0.05;
      break;
    }
    case "point": {
      rightArm = { shoulderX: -1.35 + 0.06 * Math.sin(t * 4), shoulderZ: -0.1, elbowX: -0.12 };
      leftArm = { shoulderX: 0.1, shoulderZ: 0.18, elbowX: -0.3 };
      torsoLeanX = 0.14;
      headYawY = -0.12;
      break;
    }
    case "walk": {
      const stride = Math.sin(t * 6.5 + phase);
      leftLeg = { hipX: 0.42 * stride, kneeX: Math.max(0, -0.45 * stride) };
      rightLeg = { hipX: -0.42 * stride, kneeX: Math.max(0, 0.45 * stride) };
      leftArm = { shoulderX: -0.38 * stride, shoulderZ: 0.16, elbowX: -0.35 };
      rightArm = { shoulderX: 0.38 * stride, shoulderZ: -0.16, elbowX: -0.35 };
      torsoLeanX = 0.08;
      groundedOffsetY = Math.abs(Math.cos(t * 6.5 + phase)) * 0.03;
      break;
    }
    case "run": {
      const stride = Math.sin(t * 13.5 + phase);
      leftLeg = { hipX: 0.85 * stride, kneeX: Math.max(0.1, -0.95 * stride) };
      rightLeg = { hipX: -0.85 * stride, kneeX: Math.max(0.1, 0.95 * stride) };
      leftArm = { shoulderX: -0.9 * stride, shoulderZ: 0.2, elbowX: -1.1 };
      rightArm = { shoulderX: 0.9 * stride, shoulderZ: -0.2, elbowX: -1.1 };
      torsoLeanX = 0.26;
      headPitchX = -0.12 + 0.05 * Math.sin(t * 27);
      groundedOffsetY = Math.abs(Math.cos(t * 13.5 + phase)) * 0.08;
      break;
    }
    case "pull_lever": {
      const strain = Math.sin(t * 14 + phase) * 0.04;
      const pullBias = Math.min(1, Math.max(0, leverProgress));
      torsoLeanX = -0.22 - pullBias * 0.18 + strain;
      headPitchX = 0.14 + strain;
      leftArm = { shoulderX: -1.15 + pullBias * 0.22, shoulderZ: 0.12, elbowX: -0.32 };
      rightArm = { shoulderX: -1.15 + pullBias * 0.22, shoulderZ: -0.12, elbowX: -0.32 };
      leftLeg = { hipX: -0.28, kneeX: 0.36 };
      rightLeg = { hipX: 0.32, kneeX: 0.22 };
      break;
    }
    case "wave": {
      rightArm = {
        shoulderX: -2.35,
        shoulderZ: -0.35 + 0.32 * Math.sin(t * 8.5 + phase),
        elbowX: -0.45 + 0.25 * Math.cos(t * 8.5 + phase),
      };
      leftArm = { shoulderX: 0.12, shoulderZ: 0.18, elbowX: -0.25 };
      headTiltZ = 0.08 * Math.sin(t * 4.2 + phase);
      break;
    }
    case "sit_calm": {
      leftLeg = { hipX: -1.42, kneeX: 1.42 };
      rightLeg = { hipX: -1.42, kneeX: 1.42 };
      leftArm = { shoulderX: -0.25, shoulderZ: 0.14, elbowX: -0.85 };
      rightArm = { shoulderX: -0.25, shoulderZ: -0.14, elbowX: -0.85 };
      groundedOffsetY = -0.22;
      break;
    }
    case "sit_sleeping": {
      leftLeg = { hipX: -1.42, kneeX: 1.42 };
      rightLeg = { hipX: -1.42, kneeX: 1.42 };
      leftArm = { shoulderX: -0.18, shoulderZ: 0.1, elbowX: -1.05 };
      rightArm = { shoulderX: -0.18, shoulderZ: -0.1, elbowX: -1.05 };
      headPitchX = 0.26 + 0.09 * Math.sin(t * 1.4 + phase);
      headTiltZ = 0.12 * Math.sin(t * 0.8 + phase);
      groundedOffsetY = -0.22;
      break;
    }
    case "hold_baby": {
      leftLeg = { hipX: -1.42, kneeX: 1.42 };
      rightLeg = { hipX: -1.42, kneeX: 1.42 };
      const rock = 0.06 * Math.sin(t * 2.2 + phase);
      leftArm = { shoulderX: -0.78 + rock, shoulderZ: 0.24, elbowX: -1.05 };
      rightArm = { shoulderX: -0.78 - rock, shoulderZ: -0.24, elbowX: -1.05 };
      headPitchX = 0.16;
      groundedOffsetY = -0.22;
      break;
    }
    case "panicked": {
      const tremble = Math.sin(t * 22 + phase) * 0.08;
      leftArm = { shoulderX: -2.1 + tremble, shoulderZ: 0.42, elbowX: -0.65 };
      rightArm = { shoulderX: -2.1 - tremble, shoulderZ: -0.42, elbowX: -0.65 };
      torsoLeanX = -0.12 + tremble * 0.5;
      headYawY = 0.22 * Math.sin(t * 7.5 + phase);
      break;
    }
    case "relieved": {
      torsoLeanX = -0.06 + 0.03 * Math.sin(t * 1.8 + phase);
      headPitchX = -0.08;
      leftArm = { shoulderX: 0.05, shoulderZ: 0.22, elbowX: -0.35 };
      rightArm = { shoulderX: -0.45 + 0.1 * Math.sin(t * 2.2), shoulderZ: -0.22, elbowX: -0.55 };
      break;
    }
    case "look_up": {
      headPitchX = -0.48 + 0.04 * Math.sin(t * 2.6 + phase);
      torsoLeanX = -0.08;
      leftArm = { shoulderX: -0.45, shoulderZ: 0.26, elbowX: -0.9 };
      rightArm = { shoulderX: -0.45, shoulderZ: -0.26, elbowX: -0.9 };
      break;
    }
    case "idle":
    default:
      break;
  }

  const sweatActive = expression === "straining" || expression === "panicked";

  return {
    headBobY,
    headPitchX,
    headYawY,
    headTiltZ,
    torsoLeanX,
    torsoSwayZ,
    torsoBreathScaleY,
    leftArm,
    rightArm,
    leftLeg,
    rightLeg,
    mouthOpen,
    isBlinking,
    sweatActive,
    groundedOffsetY,
  };
}
