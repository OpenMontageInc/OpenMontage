import React, { useMemo } from "react";
import * as THREE from "three";
import type {
  HandProp,
  RigTuple,
  ShotActor,
  StickmanCast,
} from "../lib/schema.ts";
import { createPaperEdgeMaterial } from "../lib/toon.ts";
import { getCachedMaterial } from "./cache.ts";
import { evaluateStickmanPose } from "./springRig.ts";
import { getStickmanFaceTexture } from "./faceCanvas.ts";
import { getStickmanOutfitTexture } from "./outfitCanvas.ts";
import { METRIC_SCALE } from "./scale.ts";

export interface Stickman3DProps {
  cast: StickmanCast;
  actor: ShotActor;
  frame: number;
  fps: number;
  styleMode: "painted" | "diorama" | "pbr";
  rigTuples?: RigTuple[];
  leverProgress?: number;
  groundY?: number;
  shotProgress?: number;
  seed?: number;
}

const INK_COLOR = "#0f172a";

export function createInkOutlineMaterial(
  thickness = 0.018,
  color = INK_COLOR
): THREE.ShaderMaterial {
  return getCachedMaterial(`ink_outline:${color}:${thickness}`, () =>
    createPaperEdgeMaterial(color, thickness)
  );
}

const PropMesh: React.FC<{ prop: HandProp; inkMat: THREE.ShaderMaterial | null }> = ({
  prop,
  inkMat,
}) => {
  if (prop === "none") return null;
  if (prop === "lantern") {
    return (
      <group position={[0, -0.14, 0.06]}>
        <mesh castShadow>
          <cylinderGeometry args={[0.075, 0.09, 0.19, 14]} />
          <meshStandardMaterial
            color="#fef08a"
            emissive="#f59e0b"
            emissiveIntensity={1.6}
            roughness={0.3}
          />
        </mesh>
        <mesh position={[0, 0.11, 0]}>
          <cylinderGeometry args={[0.05, 0.095, 0.05, 14]} />
          <meshStandardMaterial color="#334155" metalness={0.45} roughness={0.45} />
        </mesh>
        <mesh position={[0, -0.11, 0]}>
          <cylinderGeometry args={[0.095, 0.095, 0.03, 14]} />
          <meshStandardMaterial color="#334155" metalness={0.45} roughness={0.45} />
        </mesh>
        <pointLight color="#fbbf24" intensity={1.8} distance={5.5} />
      </group>
    );
  }
  if (prop === "baby_bundle") {
    return (
      <group position={[0.16, 0.02, 0.14]} rotation={[0.15, 0, -0.35]}>
        <mesh castShadow>
          <capsuleGeometry args={[0.11, 0.24, 12, 18]} />
          <meshStandardMaterial color="#f9a8d4" roughness={0.78} />
        </mesh>
        {inkMat && (
          <mesh material={inkMat}>
            <capsuleGeometry args={[0.11, 0.24, 12, 18]} />
          </mesh>
        )}
        <mesh position={[0.12, 0.08, 0.02]} castShadow>
          <sphereGeometry args={[0.085, 20, 20]} />
          <meshStandardMaterial color="#fcd5b5" roughness={0.76} />
        </mesh>
      </group>
    );
  }
  if (prop === "paper_notice" || prop === "book") {
    return (
      <mesh position={[0, 0.02, 0.08]} rotation={[-0.3, 0, 0]} castShadow>
        <boxGeometry args={[0.18, 0.24, 0.025]} />
        <meshStandardMaterial color={prop === "book" ? "#b45309" : "#f8fafc"} roughness={0.75} />
      </mesh>
    );
  }
  if (prop === "gavel" || prop === "wrench" || prop === "mic" || prop === "flag") {
    return (
      <group position={[0, 0.08, 0.05]}>
        <mesh castShadow>
          <cylinderGeometry args={[0.02, 0.02, 0.34, 12]} />
          <meshStandardMaterial color="#475569" metalness={0.5} roughness={0.4} />
        </mesh>
        {prop === "flag" && (
          <mesh position={[0.14, 0.12, 0]}>
            <boxGeometry args={[0.26, 0.16, 0.015]} />
            <meshStandardMaterial color="#ef4444" roughness={0.7} />
          </mesh>
        )}
      </group>
    );
  }
  return null;
};

export const Stickman3D: React.FC<Stickman3DProps> = ({
  cast,
  actor,
  frame,
  fps,
  styleMode,
  rigTuples = [],
  leverProgress = 0.5,
  groundY = 0,
  shotProgress = 0,
  seed = 1,
}) => {
  const pose = evaluateStickmanPose({
    frame,
    fps,
    action: actor.action,
    expression: actor.expression,
    seed,
    rigTuples,
    isSpeaking: actor.isSpeaking,
    leverProgress,
  });

  const mouthStep: 0 | 1 | 2 | 3 =
    pose.mouthOpen < 0.08
      ? 0
      : pose.mouthOpen < 0.35
      ? 1
      : pose.mouthOpen < 0.7
      ? 2
      : 3;

  const faceTex = useMemo(
    () =>
      getStickmanFaceTexture({
        expression: actor.expression,
        skinColor: cast.skinColor,
        mouthStep,
        isBlinking: pose.isBlinking,
        mustacheColor: cast.mustacheColor,
        glasses: cast.glasses,
        sweatActive: pose.sweatActive,
      }),
    [
      actor.expression,
      cast.skinColor,
      mouthStep,
      pose.isBlinking,
      cast.mustacheColor,
      cast.glasses,
      pose.sweatActive,
    ]
  );

  const outfitTex = useMemo(
    () =>
      getStickmanOutfitTexture({
        vestStyle: cast.vestStyle,
        primaryColor: cast.outfitPrimary,
        secondaryColor: cast.outfitSecondary,
        pantsColor: cast.pantsColor,
      }),
    [cast.vestStyle, cast.outfitPrimary, cast.outfitSecondary, cast.pantsColor]
  );

  const useOutline = styleMode === "painted";
  const headInkMat = useMemo(
    () => (useOutline ? createInkOutlineMaterial(0.017, INK_COLOR) : null),
    [useOutline]
  );
  const bodyInkMat = useMemo(
    () => (useOutline ? createInkOutlineMaterial(0.016, INK_COLOR) : null),
    [useOutline]
  );

  const scaleFactor = cast.heightM / METRIC_SCALE.CHARACTER_HEIGHT;
  const widthFactor =
    cast.build === "stout" ? 1.22 : cast.build === "slim" ? 0.86 : 1.0;

  const posX = actor.moveTo
    ? actor.position[0] + (actor.moveTo[0] - actor.position[0]) * shotProgress
    : actor.position[0];
  const posZ = actor.moveTo
    ? actor.position[2] + (actor.moveTo[2] - actor.position[2]) * shotProgress
    : actor.position[2];
  const baseY = groundY + actor.position[1] + pose.groundedOffsetY;

  const renderLimbMaterial = (color: string) => (
    <meshStandardMaterial color={color} roughness={0.76} metalness={0.04} />
  );

  const renderArm = (
    side: "L" | "R",
    armPose: typeof pose.leftArm,
    withProp: boolean
  ) => {
    const xOffset = side === "L" ? 0.21 * widthFactor : -0.21 * widthFactor;
    return (
      <group
        position={[xOffset, 1.18, 0]}
        rotation={[armPose.shoulderX, 0, armPose.shoulderZ]}
      >
        <mesh position={[0, -0.15, 0]} castShadow>
          <cylinderGeometry args={[0.03, 0.028, 0.3, 14]} />
          {renderLimbMaterial(cast.outfitPrimary)}
        </mesh>
        <group position={[0, -0.3, 0]} rotation={[armPose.elbowX, 0, 0]}>
          <mesh>
            <sphereGeometry args={[0.034, 14, 14]} />
            {renderLimbMaterial(INK_COLOR)}
          </mesh>
          <mesh position={[0, -0.14, 0]} castShadow>
            <cylinderGeometry args={[0.027, 0.024, 0.28, 14]} />
            {renderLimbMaterial(INK_COLOR)}
          </mesh>
          <group position={[0, -0.29, 0]}>
            <mesh castShadow>
              <sphereGeometry args={[0.046, 14, 14]} />
              {renderLimbMaterial(cast.skinColor)}
            </mesh>
            {withProp && <PropMesh prop={actor.prop} inkMat={bodyInkMat} />}
          </group>
        </group>
      </group>
    );
  };

  const renderLeg = (side: "L" | "R", legPose: typeof pose.leftLeg) => {
    const xOffset = side === "L" ? 0.1 * widthFactor : -0.1 * widthFactor;
    return (
      <group position={[xOffset, 0.72, 0]} rotation={[legPose.hipX, 0, 0]}>
        <mesh position={[0, -0.18, 0]} castShadow>
          <cylinderGeometry args={[0.036, 0.031, 0.36, 14]} />
          {renderLimbMaterial(cast.pantsColor)}
        </mesh>
        <group position={[0, -0.36, 0]} rotation={[legPose.kneeX, 0, 0]}>
          <mesh>
            <sphereGeometry args={[0.035, 14, 14]} />
            {renderLimbMaterial(INK_COLOR)}
          </mesh>
          <mesh position={[0, -0.17, 0]} castShadow>
            <cylinderGeometry args={[0.031, 0.027, 0.34, 14]} />
            {renderLimbMaterial(INK_COLOR)}
          </mesh>
          {/* Rounded cartoon boot resting cleanly at y=0 */}
          <mesh position={[0, -0.33, 0.045]} rotation={[Math.PI / 2, 0, 0]} castShadow>
            <capsuleGeometry args={[0.042, 0.085, 8, 14]} />
            {renderLimbMaterial("#1e293b")}
          </mesh>
        </group>
      </group>
    );
  };

  return (
    <group
      position={[posX, baseY, posZ]}
      rotation={[0, actor.rotationY, 0]}
      scale={[scaleFactor, scaleFactor, scaleFactor]}
    >
      {renderLeg("L", pose.leftLeg)}
      {renderLeg("R", pose.rightLeg)}

      {/* Upper body pivoting at hips (y=0.72) */}
      <group
        position={[0, 0.72, 0]}
        rotation={[pose.torsoLeanX, 0, pose.torsoSwayZ]}
      >
        <group position={[0, -0.72, 0]}>
          {/* Smooth volumetric capsule torso with 2D illustrated outfit */}
          <group
            position={[0, 1.0, 0]}
            scale={[widthFactor, pose.torsoBreathScaleY, 1]}
          >
            <mesh rotation={[0, -Math.PI / 2, 0]} castShadow receiveShadow>
              <capsuleGeometry args={[0.17, 0.28, 16, 24]} />
              <meshStandardMaterial map={outfitTex} roughness={0.82} metalness={0.04} />
            </mesh>
            {bodyInkMat && (
              <mesh rotation={[0, -Math.PI / 2, 0]} material={bodyInkMat}>
                <capsuleGeometry args={[0.17, 0.28, 16, 24]} />
              </mesh>
            )}
            {/* Collar / Scarf accent */}
            <mesh position={[0, 0.23, 0.025]} rotation={[0.12, 0, 0]}>
              <torusGeometry args={[0.13, 0.04, 12, 24]} />
              {renderLimbMaterial(cast.outfitSecondary)}
            </mesh>
          </group>

          {/* Arms */}
          {renderArm("L", pose.leftArm, actor.prop === "baby_bundle")}
          {renderArm("R", pose.rightArm, actor.prop !== "baby_bundle")}

          {/* Smooth 32x32 Head */}
          <group
            position={[0, 1.48 + pose.headBobY, 0]}
            rotation={[pose.headPitchX, pose.headYawY, pose.headTiltZ]}
          >
            <group scale={[1.06, 0.98, 0.92]}>
              <mesh castShadow receiveShadow>
                <sphereGeometry args={[0.24, 32, 32]} />
                <meshStandardMaterial color={cast.skinColor} roughness={0.78} metalness={0.02} />
              </mesh>
              {headInkMat && (
                <mesh material={headInkMat}>
                  <sphereGeometry args={[0.24, 32, 32]} />
                </mesh>
              )}
              {/* Curved front face decal panel with matching lit shading */}
              <mesh position={[0, 0, 0.002]}>
                <sphereGeometry
                  args={[
                    0.242,
                    32,
                    32,
                    Math.PI * 0.5 - Math.PI * 0.32,
                    Math.PI * 0.64,
                    Math.PI * 0.25,
                    Math.PI * 0.5,
                  ]}
                />
                <meshStandardMaterial
                  map={faceTex}
                  roughness={0.78}
                  metalness={0.02}
                  polygonOffset
                  polygonOffsetFactor={-1}
                />
              </mesh>
            </group>

            {/* Hair / Hats */}
            {cast.hairStyle === "bun" && (
              <group position={[0, 0.14, -0.23]}>
                <mesh castShadow>
                  <sphereGeometry args={[0.1, 20, 20]} />
                  {renderLimbMaterial(cast.hairColor)}
                </mesh>
                {headInkMat && (
                  <mesh material={headInkMat}>
                    <sphereGeometry args={[0.1, 20, 20]} />
                  </mesh>
                )}
              </group>
            )}
            {cast.hairStyle !== "bald" && cast.hat === "none" && (
              <group position={[0, 0.13, -0.02]}>
                <mesh castShadow>
                  <sphereGeometry args={[0.234, 24, 24, 0, Math.PI * 2, 0, Math.PI * 0.44]} />
                  {renderLimbMaterial(cast.hairColor)}
                </mesh>
                {headInkMat && (
                  <mesh material={headInkMat}>
                    <sphereGeometry args={[0.234, 24, 24, 0, Math.PI * 2, 0, Math.PI * 0.44]} />
                  </mesh>
                )}
                {/* Glossy cartoon hair highlight arc */}
                <mesh position={[0, 0.085, 0.09]} rotation={[0.45, 0, 0]}>
                  <torusGeometry args={[0.125, 0.014, 8, 20, Math.PI * 0.65]} />
                  <meshStandardMaterial color="#ffffff" roughness={0.3} opacity={0.38} transparent />
                </mesh>
              </group>
            )}
            {(cast.hat === "rail_cap" || cast.hat === "conductor_cap") && (
              <group position={[0, 0.18, 0]}>
                <mesh castShadow>
                  <cylinderGeometry args={[0.245, 0.22, 0.115, 24]} />
                  {renderLimbMaterial(
                    cast.hat === "rail_cap" ? "#1e3a8a" : "#0f172a"
                  )}
                </mesh>
                {headInkMat && (
                  <mesh material={headInkMat}>
                    <cylinderGeometry args={[0.245, 0.22, 0.115, 24]} />
                  </mesh>
                )}
                {/* Gold cap band */}
                <mesh position={[0, -0.032, 0]}>
                  <cylinderGeometry args={[0.228, 0.224, 0.026, 24]} />
                  <meshStandardMaterial color="#facc15" metalness={0.55} roughness={0.3} />
                </mesh>
                {/* Sculpted curved visor brim */}
                <mesh position={[0, -0.045, 0.16]} rotation={[0.2, 0, 0]} scale={[1.1, 0.22, 0.72]} castShadow>
                  <cylinderGeometry args={[0.21, 0.23, 0.08, 20, 1, false, -Math.PI * 0.5, Math.PI]} />
                  {renderLimbMaterial("#0f172a")}
                </mesh>
                <mesh position={[0, 0.012, 0.23]}>
                  <sphereGeometry args={[0.026, 12, 12]} />
                  <meshStandardMaterial color="#facc15" metalness={0.6} roughness={0.22} />
                </mesh>
              </group>
            )}
            {cast.hat === "flat_cap" && (
              <group position={[0, 0.19, 0.02]}>
                <mesh scale={[1.1, 0.45, 1.25]} castShadow>
                  <sphereGeometry args={[0.23, 20, 20]} />
                  {renderLimbMaterial("#475569")}
                </mesh>
                {headInkMat && (
                  <mesh scale={[1.1, 0.45, 1.25]} material={headInkMat}>
                    <sphereGeometry args={[0.23, 20, 20]} />
                  </mesh>
                )}
              </group>
            )}
            {cast.hat === "bowler" && (
              <group position={[0, 0.2, 0]}>
                <mesh castShadow>
                  <cylinderGeometry args={[0.29, 0.29, 0.025, 24]} />
                  {renderLimbMaterial("#1e293b")}
                </mesh>
                <mesh position={[0, 0.11, 0]} castShadow>
                  <sphereGeometry args={[0.2, 24, 24, 0, Math.PI * 2, 0, Math.PI * 0.6]} />
                  {renderLimbMaterial("#1e293b")}
                </mesh>
                {headInkMat && (
                  <mesh position={[0, 0.11, 0]} material={headInkMat}>
                    <sphereGeometry args={[0.2, 24, 24, 0, Math.PI * 2, 0, Math.PI * 0.6]} />
                  </mesh>
                )}
              </group>
            )}
          </group>
        </group>
      </group>
    </group>
  );
};
