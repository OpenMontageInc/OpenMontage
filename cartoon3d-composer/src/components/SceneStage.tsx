import React, { useMemo } from "react";
import * as THREE from "three";
import { interpolate } from "remotion";
import { getCharacterCutoutTexture } from "../lib/characters";
import { evaluateRigPose } from "../lib/rig";
import { createPaperEdgeMaterial, createToonGradientTexture } from "../lib/toon";
import type { C3DSceneProps, LayerItem } from "../lib/schema";

export type StageStyle = "diorama" | "painted" | "pbr";

interface MaterialSpec {
  color: string;
  roughness?: number;
  metalness?: number;
}

const StageMaterial: React.FC<{
  styleMode: StageStyle;
  spec: MaterialSpec;
  toonMap: THREE.DataTexture | null;
}> = ({ styleMode, spec, toonMap }) => {
  if (styleMode === "painted" && toonMap) {
    return <meshToonMaterial color={spec.color} gradientMap={toonMap} />;
  }
  return (
    <meshStandardMaterial
      color={spec.color}
      roughness={spec.roughness ?? (styleMode === "pbr" ? 0.32 : 0.78)}
      metalness={spec.metalness ?? (styleMode === "pbr" ? 0.28 : 0.06)}
    />
  );
};

const LayerFallbackMesh: React.FC<{
  item: LayerItem;
  defaultColor: string;
  defaultZ: number;
  styleMode: StageStyle;
  toonMap: THREE.DataTexture | null;
}> = ({ item, defaultColor, defaultZ, styleMode, toonMap }) => {
  if (item.primitive === "none") {
    return null;
  }

  const color = item.color ?? defaultColor;
  const [px, py, pz] = item.position;
  const pos: [number, number, number] = [px, py, pz === 0 ? defaultZ : pz];
  const s = item.scale;

  switch (item.primitive) {
    case "pillars":
      return (
        <group position={pos} scale={[s, s, s]}>
          {[-2.2, 2.2].map((x) => (
            <mesh key={x} position={[x, 1.3, 0]} castShadow receiveShadow>
              <cylinderGeometry args={[0.28, 0.32, 4.8, 16]} />
              <StageMaterial
                styleMode={styleMode}
                spec={{ color, roughness: 0.45, metalness: 0.15 }}
                toonMap={toonMap}
              />
            </mesh>
          ))}
        </group>
      );
    case "arch":
      return (
        <group position={pos} scale={[s, s, s]}>
          <mesh position={[-1.8, 0.7, 0]} castShadow receiveShadow>
            <boxGeometry args={[0.55, 3.6, 0.55]} />
            <StageMaterial
              styleMode={styleMode}
              spec={{ color }}
              toonMap={toonMap}
            />
          </mesh>
          <mesh position={[1.8, 0.7, 0]} castShadow receiveShadow>
            <boxGeometry args={[0.55, 3.6, 0.55]} />
            <StageMaterial
              styleMode={styleMode}
              spec={{ color }}
              toonMap={toonMap}
            />
          </mesh>
          <mesh position={[0, 2.45, 0]} castShadow receiveShadow>
            <boxGeometry args={[4.2, 0.55, 0.6]} />
            <StageMaterial
              styleMode={styleMode}
              spec={{ color }}
              toonMap={toonMap}
            />
          </mesh>
        </group>
      );
    case "desk":
    case "bench":
      return (
        <group position={pos} scale={[s, s, s]}>
          <mesh position={[0, -0.55, 0]} castShadow receiveShadow>
            <boxGeometry args={[2.8, 0.9, 1.1]} />
            <StageMaterial
              styleMode={styleMode}
              spec={{ color, roughness: 0.38, metalness: 0.18 }}
              toonMap={toonMap}
            />
          </mesh>
        </group>
      );
    case "trees":
      return (
        <group position={pos} scale={[s, s, s]}>
          {[-2.0, 2.0].map((x) => (
            <group key={x} position={[x, -0.2, 0]}>
              <mesh position={[0, -0.35, 0]} castShadow receiveShadow>
                <cylinderGeometry args={[0.14, 0.18, 1.1, 10]} />
                <StageMaterial
                  styleMode={styleMode}
                  spec={{ color: "#78350f" }}
                  toonMap={toonMap}
                />
              </mesh>
              <mesh position={[0, 0.6, 0]} castShadow receiveShadow>
                <coneGeometry args={[0.75, 1.5, 12]} />
                <StageMaterial
                  styleMode={styleMode}
                  spec={{ color }}
                  toonMap={toonMap}
                />
              </mesh>
            </group>
          ))}
        </group>
      );
    case "backdrop":
    default:
      return (
        <mesh position={[pos[0], pos[1] + 1.4, pos[2]]} receiveShadow>
          <boxGeometry args={[8.5 * s, 5.6 * s, 0.35]} />
          <StageMaterial
            styleMode={styleMode}
            spec={{ color, roughness: 0.85, metalness: 0.04 }}
            toonMap={toonMap}
          />
        </mesh>
      );
  }
};

export const SceneStage: React.FC<{
  props: C3DSceneProps;
  frame: number;
  styleMode: StageStyle;
}> = ({ props, frame, styleMode }) => {
  const {
    durationInFrames,
    fps,
    palette,
    lighting,
    camera,
    layers,
    hero_prop,
    character_bible,
    beats,
    rigTuples,
  } = props;

  const toonMap = useMemo(
    () => (styleMode === "painted" ? createToonGradientTexture(4) : null),
    [styleMode]
  );

  const paperEdgeMat = useMemo(
    () =>
      styleMode === "painted"
        ? createPaperEdgeMaterial(character_bible.paperEdgeColor, 0.045)
        : null,
    [styleMode, character_bible.paperEdgeColor]
  );

  const pose = evaluateRigPose(frame, fps, rigTuples, beats);

  const charTexture = getCharacterCutoutTexture(
    character_bible,
    pose.mouthOpen,
    pose.activeExpression
  );

  const propRotY = interpolate(frame, [0, durationInFrames], [0.25, Math.PI * 1.25]);
  const propBob = Math.sin((frame / Math.max(1, fps)) * Math.PI * 2) * 0.08;

  // Map normalized Shorts safe-zone camera.center [0..1] to subtle world X/Y offset
  const safeX = (camera.center[0] - 0.5) * 1.6;
  const safeY = (0.5 - camera.center[1]) * 0.8;

  const baseCharPos = character_bible.position ?? [0.35, -0.05, 0.25];
  const charPos: [number, number, number] = [
    baseCharPos[0] + safeX,
    baseCharPos[1] + safeY + pose.headBobY,
    baseCharPos[2],
  ];

  return (
    <>
      <color attach="background" args={[palette.background]} />
      <ambientLight intensity={lighting.ambientIntensity} />
      <hemisphereLight args={["#dbeafe", "#292524", 0.5]} />
      <directionalLight
        position={lighting.keyPosition}
        intensity={lighting.keyIntensity}
        color={lighting.keyColor}
        castShadow={lighting.shadowEnabled}
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
        shadow-camera-near={1}
        shadow-camera-far={22}
        shadow-camera-left={-5}
        shadow-camera-right={5}
        shadow-camera-top={5}
        shadow-camera-bottom={-5}
      />
      <directionalLight
        position={lighting.rimPosition}
        intensity={lighting.rimIntensity}
        color={lighting.rimColor}
      />

      {/* 3D Floor receiving shadows */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -1.1, 0]} receiveShadow>
        <planeGeometry args={[12, 12]} />
        <StageMaterial
          styleMode={styleMode}
          spec={{
            color: palette.floor,
            roughness: styleMode === "pbr" ? 0.24 : 0.82,
            metalness: styleMode === "pbr" ? 0.18 : 0.04,
          }}
          toonMap={toonMap}
        />
      </mesh>

      {/* Layer 1: Background */}
      <LayerFallbackMesh
        item={layers.background}
        defaultColor={palette.wall}
        defaultZ={-2.8}
        styleMode={styleMode}
        toonMap={toonMap}
      />

      {/* Layer 2: Midground */}
      <LayerFallbackMesh
        item={layers.midground}
        defaultColor={palette.primary}
        defaultZ={-1.4}
        styleMode={styleMode}
        toonMap={toonMap}
      />

      {/* Layer 3: Foreground */}
      <LayerFallbackMesh
        item={layers.foreground}
        defaultColor={palette.secondary}
        defaultZ={1.35}
        styleMode={styleMode}
        toonMap={toonMap}
      />

      {/* Hero Prop */}
      {hero_prop.type !== "none" && (
        <group
          position={[
            hero_prop.position[0],
            hero_prop.position[1] + propBob,
            hero_prop.position[2],
          ]}
          rotation={[0.25, propRotY, 0.1]}
          scale={[hero_prop.scale, hero_prop.scale, hero_prop.scale]}
        >
          <mesh castShadow receiveShadow>
            {hero_prop.type === "lantern" ? (
              <cylinderGeometry args={[0.42, 0.42, 0.9, 12]} />
            ) : hero_prop.type === "cup" ? (
              <cylinderGeometry args={[0.35, 0.26, 0.65, 16]} />
            ) : (
              <boxGeometry args={[0.85, 0.85, 0.85]} />
            )}
            <StageMaterial
              styleMode={styleMode}
              spec={{
                color: hero_prop.color || palette.accent,
                roughness: styleMode === "pbr" ? 0.22 : 0.4,
                metalness: styleMode === "pbr" ? 0.35 : 0.1,
              }}
              toonMap={toonMap}
            />
          </mesh>
          {paperEdgeMat && (
            <mesh material={paperEdgeMat}>
              <boxGeometry args={[0.85, 0.85, 0.85]} />
            </mesh>
          )}
        </group>
      )}

      {/* Procedural 2D Paper-Cutout Character casting shadow onto 3D floor */}
      <mesh
        position={charPos}
        rotation={[0, 0, pose.headTiltZ + pose.bodySwayZ]}
        scale={[
          (character_bible.scale ?? 1.0) * pose.scaleX,
          (character_bible.scale ?? 1.0) * pose.scaleY,
          1,
        ]}
        castShadow
        receiveShadow
      >
        <planeGeometry args={[2.0, 2.5]} />
        <meshStandardMaterial
          map={charTexture}
          transparent
          alphaTest={0.45}
          roughness={0.65}
          metalness={0.02}
          side={THREE.DoubleSide}
        />
      </mesh>
    </>
  );
};
