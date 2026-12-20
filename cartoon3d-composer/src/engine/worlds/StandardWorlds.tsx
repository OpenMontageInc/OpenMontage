import React, { useMemo } from "react";
import { getPbrTextureSet } from "../pbrTextures.ts";
import { SkyDome } from "../SkyDome.tsx";
import { PineForestCluster } from "../library/FoliageParts.tsx";
import type { WorldRenderProps } from "./RailwayWorld.tsx";

export const DioramaStageWorld: React.FC<WorldRenderProps> = ({
  shot,
  globalFrame,
  fps,
}) => {
  const floorPbr = useMemo(() => getPbrTextureSet("wood_plank", "#d6c7b2", 8, 8), []);
  const wallPbr = useMemo(() => getPbrTextureSet("plaster_wall", "#334155", 6, 3), []);
  const archPbr = useMemo(() => getPbrTextureSet("plaster_wall", "#f97316", 3, 3), []);

  return (
    <group>
      <SkyDome preset={shot.lightingPreset} frame={globalFrame} fps={fps} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]} receiveShadow>
        <planeGeometry args={[26, 26]} />
        <meshStandardMaterial
          map={floorPbr.map}
          bumpMap={floorPbr.bumpMap}
          roughnessMap={floorPbr.roughnessMap}
          bumpScale={floorPbr.defaultBumpScale}
          roughness={0.84}
        />
      </mesh>
      <mesh position={[0, 3.1, -4.2]} castShadow receiveShadow>
        <boxGeometry args={[14, 6.2, 0.45]} />
        <meshStandardMaterial
          map={wallPbr.map}
          bumpMap={wallPbr.bumpMap}
          bumpScale={wallPbr.defaultBumpScale}
          roughness={0.86}
        />
      </mesh>
      <mesh position={[0, 2.2, -3.9]} castShadow receiveShadow>
        <boxGeometry args={[4.2, 4.4, 0.35]} />
        <meshStandardMaterial
          map={archPbr.map}
          bumpMap={archPbr.bumpMap}
          bumpScale={archPbr.defaultBumpScale}
          roughness={0.82}
        />
      </mesh>
      <PineForestCluster
        trees={[
          { x: -4.8, z: -2.8, height: 5.8 },
          { x: 4.9, z: -3.0, height: 6.4 },
        ]}
        windStrength={0.3}
        frame={globalFrame}
        fps={fps}
      />
    </group>
  );
};

export const CourtroomWorld: React.FC<WorldRenderProps> = ({
  shot,
  globalFrame,
  fps,
}) => {
  const marblePbr = useMemo(() => getPbrTextureSet("stone_tile", "#e2e8f0", 8, 8), []);
  const woodPbr = useMemo(() => getPbrTextureSet("wood_plank", "#451a03", 6, 3), []);
  const benchPbr = useMemo(() => getPbrTextureSet("wood_plank", "#78350f", 4, 2), []);

  return (
    <group>
      <SkyDome preset={shot.lightingPreset} frame={globalFrame} fps={fps} />
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]} receiveShadow>
        <planeGeometry args={[24, 24]} />
        <meshStandardMaterial
          map={marblePbr.map}
          bumpMap={marblePbr.bumpMap}
          roughnessMap={marblePbr.roughnessMap}
          bumpScale={0.04}
          roughness={0.42}
        />
      </mesh>
      <mesh position={[0, 3.25, -4.5]} castShadow receiveShadow>
        <boxGeometry args={[14, 6.5, 0.4]} />
        <meshStandardMaterial
          map={woodPbr.map}
          bumpMap={woodPbr.bumpMap}
          bumpScale={0.06}
          roughness={0.78}
        />
      </mesh>
      {[-3.8, 3.8].map((px, i) => (
        <mesh key={i} position={[px, 2.25, -3.6]} castShadow receiveShadow>
          <cylinderGeometry args={[0.32, 0.38, 4.5, 20]} />
          <meshStandardMaterial
            map={marblePbr.map}
            bumpMap={marblePbr.bumpMap}
            bumpScale={0.03}
            roughness={0.5}
          />
        </mesh>
      ))}
      <mesh position={[0, 0.575, -1.8]} castShadow receiveShadow>
        <boxGeometry args={[4.6, 1.15, 1.2]} />
        <meshStandardMaterial
          map={benchPbr.map}
          bumpMap={benchPbr.bumpMap}
          bumpScale={0.06}
          roughness={0.72}
        />
      </mesh>
    </group>
  );
};
