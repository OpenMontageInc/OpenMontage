import React, { useMemo } from "react";
import { InkBox, InkCylinder, PineTreeCluster } from "./RailwayParts.tsx";
import { getPaintedSurfaceTexture } from "../paintedTextures.ts";
import type { WorldRenderProps } from "./RailwayWorld.tsx";

export const DioramaStageWorld: React.FC<WorldRenderProps> = ({
  globalFrame,
  fps,
  styleMode,
}) => {
  const inkOutline = styleMode === "painted";
  const floorTex = useMemo(
    () => getPaintedSurfaceTexture("#d6c7b2", "wood", 8, 8),
    []
  );
  return (
    <group>
      {/* Grounded warm oak tabletop floor */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]} receiveShadow>
        <planeGeometry args={[26, 26]} />
        <meshStandardMaterial map={floorTex} roughness={0.85} />
      </mesh>
      {/* Architectural backdrop wall & warm arch */}
      <InkBox
        args={[14, 6.2, 0.45]}
        position={[0, 3.1, -4.2]}
        color="#334155"
        inkOutline={inkOutline}
        pattern="plaster"
        patternRepeat={[6, 3]}
      />
      <InkBox
        args={[4.2, 4.4, 0.35]}
        position={[0, 2.2, -3.9]}
        color="#f97316"
        inkOutline={inkOutline}
        pattern="plaster"
        patternRepeat={[3, 3]}
      />
      {/* Real-scale 5.5m-6.8m trees */}
      <PineTreeCluster
        trees={[
          { x: -4.8, z: -2.8, height: 5.8 },
          { x: 4.9, z: -3.0, height: 6.4 },
        ]}
        windStrength={0.3}
        frame={globalFrame}
        fps={fps}
        inkOutline={inkOutline}
      />
    </group>
  );
};

export const CourtroomWorld: React.FC<WorldRenderProps> = ({ styleMode }) => {
  const inkOutline = styleMode === "painted";
  const marbleTex = useMemo(
    () => getPaintedSurfaceTexture("#e2e8f0", "stone", 8, 8),
    []
  );
  return (
    <group>
      {/* Marble courtroom floor */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, 0, 0]} receiveShadow>
        <planeGeometry args={[24, 24]} />
        <meshStandardMaterial map={marbleTex} roughness={0.45} />
      </mesh>
      {/* Back wood paneling wall */}
      <InkBox
        args={[14, 6.5, 0.4]}
        position={[0, 3.25, -4.5]}
        color="#451a03"
        inkOutline={inkOutline}
        pattern="wood"
        patternRepeat={[6, 3]}
      />
      {/* 4.5m fluted pillars */}
      {[-3.8, 3.8].map((px, i) => (
        <InkCylinder
          key={i}
          args={[0.32, 0.38, 4.5, 14]}
          position={[px, 2.25, -3.6]}
          color="#cbd5e1"
          inkOutline={inkOutline}
        />
      ))}
      {/* 1.15m judge bench */}
      <InkBox
        args={[4.6, 1.15, 1.2]}
        position={[0, 0.575, -1.8]}
        color="#78350f"
        inkOutline={inkOutline}
      />
    </group>
  );
};
