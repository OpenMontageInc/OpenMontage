import React, { useMemo } from "react";
import * as THREE from "three";
import type {
  HandProp,
  RigTuple,
  ShotActor,
  StickmanCast,
} from "../lib/schema.ts";
import { createToonGradientTexture } from "../lib/toon.ts";
import { evaluateStickmanPose } from "./springRig.ts";
import { getStickmanFaceTexture } from "./faceCanvas.ts";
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

const PropMesh: React.FC<{ prop: HandProp; inkOutline: boolean }> = ({
  prop,
  inkOutline,
}) => {
  if (prop === "none") return null;
  if (prop === "lantern") {
    return (
      <group position={[0, -0.14, 0.06]}>
        <mesh castShadow>
          <cylinderGeometry args={[0.075, 0.09, 0.19, 10]} />
          <meshStandardMaterial
            color="#fef08a"
            emissive="#f59e0b"
            emissiveIntensity={1.6}
          />
        </mesh>
        <mesh position={[0, 0.11, 0]}>
          <cylinderGeometry args={[0.05, 0.095, 0.05, 10]} />
          <meshStandardMaterial color="#334155" />
        </mesh>
        <mesh position={[0, -0.11, 0]}>
          <cylinderGeometry args={[0.095, 0.095, 0.03, 10]} />
          <meshStandardMaterial color="#334155" />
        </mesh>
        <pointLight color="#fbbf24" intensity={1.8} distance={5.5} />
      </group>
    );
  }
  if (prop === "baby_bundle") {
    return (
      <group position={[0.16, 0.02, 0.14]} rotation={[0.15, 0, -0.35]}>
        <mesh castShadow>
          <capsuleGeometry args={[0.11, 0.24, 8, 12]} />
          <meshStandardMaterial color="#f9a8d4" roughness={0.7} />
        </mesh>
        {inkOutline && (
          <mesh scale={[1.07, 1.07, 1.07]}>
            <capsuleGeometry args={[0.11, 0.24, 8, 12]} />
            <meshBasicMaterial color={INK_COLOR} side={THREE.BackSide} />
          </mesh>
        )}
        <mesh position={[0.12, 0.08, 0.02]} castShadow>
          <sphereGeometry args={[0.085, 14, 14]} />
          <meshStandardMaterial color="#fcd5b5" />
        </mesh>
      </group>
    );
  }
  if (prop === "paper_notice" || prop === "book") {
    return (
      <mesh position={[0, 0.02, 0.08]} rotation={[-0.3, 0, 0]} castShadow>
        <boxGeometry args={[0.18, 0.24, 0.025]} />
        <meshStandardMaterial color={prop === "book" ? "#b45309" : "#f8fafc"} />
      </mesh>
    );
  }
  if (prop === "gavel" || prop === "wrench" || prop === "mic" || prop === "flag") {
    return (
      <group position={[0, 0.08, 0.05]}>
        <mesh castShadow>
          <cylinderGeometry args={[0.02, 0.02, 0.34, 8]} />
          <meshStandardMaterial color="#475569" />
        </mesh>
        {prop === "flag" && (
          <mesh position={[0.14, 0.12, 0]}>
            <boxGeometry args={[0.26, 0.16, 0.015]} />
            <meshStandardMaterial color="#ef4444" />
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
  const toonMap = useMemo(() => createToonGradientTexture(4), []);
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

  const inkOutline = styleMode === "painted";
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

  const renderLimbMaterial = (color: string) =>
    styleMode === "painted" ? (
      <meshToonMaterial color={color} gradientMap={toonMap} />
    ) : (
      <meshStandardMaterial color={color} roughness={0.65} />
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
          <cylinderGeometry args={[0.028, 0.026, 0.3, 10]} />
          {renderLimbMaterial(cast.outfitPrimary)}
        </mesh>
        <group position={[0, -0.3, 0]} rotation={[armPose.elbowX, 0, 0]}>
          <mesh>
            <sphereGeometry args={[0.032, 10, 10]} />
            {renderLimbMaterial(INK_COLOR)}
          </mesh>
          <mesh position={[0, -0.14, 0]} castShadow>
            <cylinderGeometry args={[0.025, 0.022, 0.28, 10]} />
            {renderLimbMaterial(INK_COLOR)}
          </mesh>
          <group position={[0, -0.29, 0]}>
            <mesh castShadow>
              <sphereGeometry args={[0.045, 10, 10]} />
              {renderLimbMaterial(cast.skinColor)}
            </mesh>
            {withProp && <PropMesh prop={actor.prop} inkOutline={inkOutline} />}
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
          <cylinderGeometry args={[0.035, 0.03, 0.36, 10]} />
          {renderLimbMaterial(cast.pantsColor)}
        </mesh>
        <group position={[0, -0.36, 0]} rotation={[legPose.kneeX, 0, 0]}>
          <mesh>
            <sphereGeometry args={[0.034, 10, 10]} />
            {renderLimbMaterial(INK_COLOR)}
          </mesh>
          <mesh position={[0, -0.17, 0]} castShadow>
            <cylinderGeometry args={[0.03, 0.026, 0.34, 10]} />
            {renderLimbMaterial(INK_COLOR)}
          </mesh>
          {/* Boot resting at y=0 */}
          <mesh position={[0, -0.33, 0.045]} castShadow>
            <boxGeometry args={[0.09, 0.07, 0.17]} />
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
      {/* Legs */}
      {renderLeg("L", pose.leftLeg)}
      {renderLeg("R", pose.rightLeg)}

      {/* Upper body pivoting at hips (y=0.72) */}
      <group
        position={[0, 0.72, 0]}
        rotation={[pose.torsoLeanX, 0, pose.torsoSwayZ]}
      >
        <group position={[0, -0.72, 0]}>
          {/* Volumetric capsule torso */}
          <group
            position={[0, 1.0, 0]}
            scale={[widthFactor, pose.torsoBreathScaleY, 1]}
          >
            <mesh castShadow receiveShadow>
              <capsuleGeometry args={[0.17, 0.28, 10, 16]} />
              {renderLimbMaterial(cast.outfitPrimary)}
            </mesh>
            {inkOutline && (
              <mesh scale={[1.07, 1.04, 1.08]}>
                <capsuleGeometry args={[0.17, 0.28, 10, 16]} />
                <meshBasicMaterial color={INK_COLOR} side={THREE.BackSide} />
              </mesh>
            )}
            {/* Collar / Scarf accent */}
            <mesh position={[0, 0.23, 0.03]} rotation={[0.12, 0, 0]}>
              <torusGeometry args={[0.13, 0.042, 8, 16]} />
              {renderLimbMaterial(cast.outfitSecondary)}
            </mesh>
            {/* Brass coat buttons */}
            <mesh position={[0, 0.08, 0.175]}>
              <sphereGeometry args={[0.018, 8, 8]} />
              <meshStandardMaterial color="#facc15" metalness={0.5} roughness={0.3} />
            </mesh>
            <mesh position={[0, -0.04, 0.175]}>
              <sphereGeometry args={[0.018, 8, 8]} />
              <meshStandardMaterial color="#facc15" metalness={0.5} roughness={0.3} />
            </mesh>
          </group>

          {/* Arms */}
          {renderArm("L", pose.leftArm, actor.prop === "baby_bundle")}
          {renderArm("R", pose.rightArm, actor.prop !== "baby_bundle")}

          {/* Head */}
          <group
            position={[0, 1.48 + pose.headBobY, 0]}
            rotation={[pose.headPitchX, pose.headYawY, pose.headTiltZ]}
          >
            <group scale={[1.06, 0.98, 0.92]}>
              <mesh castShadow>
                <sphereGeometry args={[0.24, 20, 20]} />
                {renderLimbMaterial(cast.skinColor)}
              </mesh>
              {inkOutline && (
                <mesh scale={[1.065, 1.065, 1.065]}>
                  <sphereGeometry args={[0.24, 20, 20]} />
                  <meshBasicMaterial color={INK_COLOR} side={THREE.BackSide} />
                </mesh>
              )}
              {/* Curved front face decal panel centered on +Z */}
              <mesh position={[0, 0, 0.008]}>
                <sphereGeometry
                  args={[
                    0.244,
                    20,
                    20,
                    Math.PI * 0.5 - Math.PI * 0.32,
                    Math.PI * 0.64,
                    Math.PI * 0.25,
                    Math.PI * 0.5,
                  ]}
                />
                <meshBasicMaterial map={faceTex} />
              </mesh>
            </group>

            {/* Hair / Hats */}
            {cast.hairStyle === "bun" && (
              <mesh position={[0, 0.12, -0.24]} castShadow>
                <sphereGeometry args={[0.1, 12, 12]} />
                {renderLimbMaterial(cast.hairColor)}
              </mesh>
            )}
            {cast.hairStyle !== "bald" && cast.hat === "none" && (
              <mesh position={[0, 0.14, -0.02]} castShadow>
                <sphereGeometry args={[0.23, 16, 16, 0, Math.PI * 2, 0, Math.PI * 0.42]} />
                {renderLimbMaterial(cast.hairColor)}
              </mesh>
            )}
            {(cast.hat === "rail_cap" || cast.hat === "conductor_cap") && (
              <group position={[0, 0.18, 0]}>
                <mesh castShadow>
                  <cylinderGeometry args={[0.24, 0.22, 0.11, 16]} />
                  {renderLimbMaterial(
                    cast.hat === "rail_cap" ? "#1e3a8a" : "#0f172a"
                  )}
                </mesh>
                <mesh position={[0, -0.04, 0.17]} rotation={[0.18, 0, 0]}>
                  <boxGeometry args={[0.28, 0.025, 0.18]} />
                  {renderLimbMaterial("#0f172a")}
                </mesh>
                <mesh position={[0, 0.01, 0.225]}>
                  <sphereGeometry args={[0.026, 8, 8]} />
                  <meshStandardMaterial color="#facc15" metalness={0.6} roughness={0.2} />
                </mesh>
              </group>
            )}
            {cast.hat === "flat_cap" && (
              <group position={[0, 0.19, 0.02]}>
                <mesh scale={[1.1, 0.45, 1.25]} castShadow>
                  <sphereGeometry args={[0.23, 14, 14]} />
                  {renderLimbMaterial("#475569")}
                </mesh>
              </group>
            )}
            {cast.hat === "bowler" && (
              <group position={[0, 0.2, 0]}>
                <mesh castShadow>
                  <cylinderGeometry args={[0.29, 0.29, 0.025, 18]} />
                  {renderLimbMaterial("#1e293b")}
                </mesh>
                <mesh position={[0, 0.11, 0]} castShadow>
                  <sphereGeometry args={[0.2, 16, 16, 0, Math.PI * 2, 0, Math.PI * 0.6]} />
                  {renderLimbMaterial("#1e293b")}
                </mesh>
              </group>
            )}
          </group>
        </group>
      </group>
    </group>
  );
};
