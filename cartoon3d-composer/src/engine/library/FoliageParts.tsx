import React, { useLayoutEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { getPbrTextureSet } from "../pbrTextures.ts";
import { createDisplacedClusterGeometry } from "./foliageMath.ts";
import type { LibraryBuilderProps } from "./index.ts";

export interface PineTreeProps extends LibraryBuilderProps {
  height?: number;
  windStrength?: number;
  seed?: number;
}

export const OrganicPineTree: React.FC<PineTreeProps> = ({
  position = [0, 0, 0],
  rotationY = 0,
  height,
  heightM,
  scale = 1,
  windStrength = 0.2,
  frame = 0,
  fps = 30,
  seed = 1,
}) => {
  const h = (height ?? heightM ?? 7.0) * scale;
  const t = frame / Math.max(1, fps);
  const sway = Math.sin(t * 2.2 + seed * 1.3) * 0.028 * windStrength;
  const barkPbr = useMemo(() => getPbrTextureSet("wood_plank", "#5c3a21", 2, 4), []);

  const tier0 = useMemo(() => createDisplacedClusterGeometry(1.18, 1, seed * 3 + 1, 0.56), [seed]);
  const tier1 = useMemo(() => createDisplacedClusterGeometry(0.98, 1, seed * 3 + 2, 0.58), [seed]);
  const tier2 = useMemo(() => createDisplacedClusterGeometry(0.78, 1, seed * 3 + 3, 0.62), [seed]);
  const tier3 = useMemo(() => createDisplacedClusterGeometry(0.56, 1, seed * 3 + 4, 0.68), [seed]);
  const tier4 = useMemo(() => createDisplacedClusterGeometry(0.36, 1, seed * 3 + 5, 0.85), [seed]);

  const trunkH = h * 0.42;

  return (
    <group position={position} rotation={[0, rotationY, sway]}>
      {/* Flared root base */}
      <mesh position={[0, h * 0.04, 0]} castShadow receiveShadow>
        <cylinderGeometry args={[h * 0.042, h * 0.075, h * 0.08, 10]} />
        <meshStandardMaterial
          map={barkPbr.map}
          bumpMap={barkPbr.bumpMap}
          bumpScale={barkPbr.defaultBumpScale}
          roughness={0.88}
        />
      </mesh>
      {/* Tapered bark trunk */}
      <mesh position={[0, trunkH * 0.5, 0]} castShadow receiveShadow>
        <cylinderGeometry args={[h * 0.028, h * 0.048, trunkH, 10]} />
        <meshStandardMaterial
          map={barkPbr.map}
          bumpMap={barkPbr.bumpMap}
          bumpScale={barkPbr.defaultBumpScale}
          roughness={0.86}
        />
      </mesh>
      {/* Overlapping ruffled foliage tiers */}
      <mesh geometry={tier0} position={[0, h * 0.34, 0]} scale={[h * 0.15, h * 0.15, h * 0.15]} castShadow receiveShadow>
        <meshStandardMaterial color="#14532d" roughness={0.88} />
      </mesh>
      <mesh geometry={tier1} position={[0.04, h * 0.47, -0.03]} scale={[h * 0.15, h * 0.15, h * 0.15]} castShadow receiveShadow>
        <meshStandardMaterial color="#166534" roughness={0.86} />
      </mesh>
      <mesh geometry={tier2} position={[-0.03, h * 0.60, 0.04]} scale={[h * 0.15, h * 0.15, h * 0.15]} castShadow receiveShadow>
        <meshStandardMaterial color="#15803d" roughness={0.84} />
      </mesh>
      <mesh geometry={tier3} position={[0.02, h * 0.72, 0]} scale={[h * 0.15, h * 0.15, h * 0.15]} castShadow receiveShadow>
        <meshStandardMaterial color="#16a34a" roughness={0.82} />
      </mesh>
      <mesh geometry={tier4} position={[0, h * 0.83, 0]} scale={[h * 0.15, h * 0.16, h * 0.15]} castShadow receiveShadow>
        <meshStandardMaterial color="#22c55e" roughness={0.8} />
      </mesh>
    </group>
  );
};

export const BroadleafTree: React.FC<LibraryBuilderProps> = ({
  position = [0, 0, 0],
  rotationY = 0,
  heightM = 5.5,
  scale = 1,
  windStrength = 0.2,
  frame = 0,
  fps = 30,
  color = "#2f855a",
}) => {
  const h = heightM * scale;
  const t = frame / Math.max(1, fps);
  const sway = Math.sin(t * 1.9 + position[0]) * 0.025 * windStrength;
  const barkPbr = useMemo(() => getPbrTextureSet("wood_plank", "#6b4423", 2, 4), []);
  const puffA = useMemo(() => createDisplacedClusterGeometry(1.0, 1, 17, 0.82), []);
  const puffB = useMemo(() => createDisplacedClusterGeometry(0.85, 1, 23, 0.85), []);

  return (
    <group position={position} rotation={[0, rotationY, sway]}>
      <mesh position={[0, h * 0.26, 0]} castShadow receiveShadow>
        <cylinderGeometry args={[h * 0.036, h * 0.068, h * 0.52, 10]} />
        <meshStandardMaterial
          map={barkPbr.map}
          bumpMap={barkPbr.bumpMap}
          bumpScale={barkPbr.defaultBumpScale}
          roughness={0.88}
        />
      </mesh>
      <mesh position={[h * 0.08, h * 0.44, 0]} rotation={[0, 0, -0.45]} castShadow>
        <cylinderGeometry args={[h * 0.02, h * 0.03, h * 0.22, 8]} />
        <meshStandardMaterial map={barkPbr.map} roughness={0.88} />
      </mesh>
      <group position={[0, h * 0.66, 0]} scale={[h * 0.22, h * 0.2, h * 0.22]}>
        <mesh geometry={puffA} position={[0, 0.15, 0]} castShadow receiveShadow>
          <meshStandardMaterial color={color} roughness={0.84} />
        </mesh>
        <mesh geometry={puffB} position={[-0.75, -0.1, 0.35]} castShadow receiveShadow>
          <meshStandardMaterial color="#276749" roughness={0.86} />
        </mesh>
        <mesh geometry={puffB} position={[0.72, 0.02, -0.3]} castShadow receiveShadow>
          <meshStandardMaterial color="#38a169" roughness={0.82} />
        </mesh>
        <mesh geometry={puffB} position={[0.1, 0.58, 0.25]} castShadow receiveShadow>
          <meshStandardMaterial color="#48bb78" roughness={0.8} />
        </mesh>
      </group>
    </group>
  );
};

export const BoulderCluster: React.FC<LibraryBuilderProps> = ({
  position = [0, 0, 0],
  rotationY = 0,
  heightM = 1.6,
  scale = 1,
  color = "#64748b",
}) => {
  const s = (heightM / 1.6) * scale;
  const rockPbr = useMemo(() => getPbrTextureSet("stone_tile", color, 2, 2), [color]);
  const rockA = useMemo(() => createDisplacedClusterGeometry(0.72, 1, 41, 0.72), []);
  const rockB = useMemo(() => createDisplacedClusterGeometry(0.52, 1, 43, 0.68), []);

  return (
    <group position={position} rotation={[0, rotationY, 0]} scale={[s, s, s]}>
      <mesh geometry={rockA} position={[0, 0.45, 0]} castShadow receiveShadow>
        <meshStandardMaterial
          map={rockPbr.map}
          bumpMap={rockPbr.bumpMap}
          bumpScale={0.11}
          roughness={0.88}
        />
      </mesh>
      <mesh geometry={rockB} position={[0.58, 0.28, 0.26]} rotation={[0.2, 0.8, 0.1]} castShadow receiveShadow>
        <meshStandardMaterial
          map={rockPbr.map}
          bumpMap={rockPbr.bumpMap}
          bumpScale={0.1}
          roughness={0.9}
        />
      </mesh>
      <mesh geometry={rockB} position={[-0.48, 0.24, -0.22]} rotation={[-0.1, 1.4, 0.2]} castShadow receiveShadow>
        <meshStandardMaterial
          map={rockPbr.map}
          bumpMap={rockPbr.bumpMap}
          bumpScale={0.1}
          roughness={0.9}
        />
      </mesh>
    </group>
  );
};

export const PineForestCluster: React.FC<{
  trees: ReadonlyArray<{ x: number; z: number; height: number }>;
  windStrength: number;
  frame: number;
  fps: number;
}> = ({ trees, windStrength, frame, fps }) => (
  <group>
    {trees.map((t, idx) => (
      <OrganicPineTree
        key={idx}
        position={[t.x, 0, t.z]}
        height={t.height}
        windStrength={windStrength}
        frame={frame}
        fps={fps}
        seed={idx + 1}
      />
    ))}
  </group>
);

const SCATTER_BOULDERS = [
  [-1.9, 0.28, 0.9, 0.48],
  [-1.2, 0.65, -0.4, 0.62],
  [-0.3, 0.35, 1.15, 0.42],
  [0.6, 0.88, -0.7, 0.7],
  [1.4, 0.42, 0.85, 0.52],
  [2.1, 0.25, 0.3, 0.38],
  [-0.8, 1.25, -1.2, 0.65],
  [0.9, 1.35, -1.1, 0.58],
] as const;

export const LandslideMoundV3: React.FC<LibraryBuilderProps> = ({
  position = [0, 0, 0],
  rotationY = 0,
  scale = 1,
}) => {
  const mudPbr = useMemo(() => getPbrTextureSet("mud_wet", "#5c3d28", 3, 3), []);
  const soilPbr = useMemo(() => getPbrTextureSet("soil_bumpy", "#4b3621", 3, 3), []);
  const woodPbr = useMemo(() => getPbrTextureSet("wood_plank", "#6b4423", 2, 1), []);
  const rockGeom = useMemo(() => createDisplacedClusterGeometry(0.6, 1, 91, 0.74), []);
  const moundGeom = useMemo(() => createDisplacedClusterGeometry(1.7, 2, 55, 0.55), []);
  const bouldersRef = useRef<THREE.InstancedMesh>(null);

  useLayoutEffect(() => {
    const mesh = bouldersRef.current;
    if (!mesh) return;
    const dummy = new THREE.Object3D();
    SCATTER_BOULDERS.forEach(([x, y, z, s], idx) => {
      dummy.position.set(x, y, z);
      dummy.rotation.set(idx * 0.4, idx * 1.1, idx * 0.25);
      dummy.scale.set(s, s * 0.82, s * 0.9);
      dummy.updateMatrix();
      mesh.setMatrixAt(idx, dummy.matrix);
    });
    mesh.instanceMatrix.needsUpdate = true;
  }, []);

  return (
    <group position={position} rotation={[0, rotationY, 0]} scale={[scale, scale, scale]}>
      {/* Sculpted wet mud & soil embankment */}
      <mesh geometry={moundGeom} position={[0, 0.48, 0]} scale={[1.35, 1.0, 1.0]} castShadow receiveShadow>
        <meshStandardMaterial
          map={mudPbr.map}
          bumpMap={mudPbr.bumpMap}
          roughnessMap={mudPbr.roughnessMap}
          bumpScale={0.12}
          roughness={0.62}
        />
      </mesh>
      <mesh geometry={moundGeom} position={[-1.4, 0.68, -0.45]} scale={[0.95, 1.15, 0.85]} castShadow receiveShadow>
        <meshStandardMaterial
          map={soilPbr.map}
          bumpMap={soilPbr.bumpMap}
          bumpScale={0.12}
          roughness={0.86}
        />
      </mesh>
      <mesh geometry={moundGeom} position={[1.5, 0.42, 0.25]} scale={[0.82, 0.72, 0.8]} castShadow receiveShadow>
        <meshStandardMaterial
          map={mudPbr.map}
          bumpMap={mudPbr.bumpMap}
          bumpScale={0.11}
          roughness={0.6}
        />
      </mesh>

      {/* Instanced displaced boulders */}
      <instancedMesh
        ref={bouldersRef}
        args={[rockGeom, undefined, SCATTER_BOULDERS.length]}
        castShadow
        receiveShadow
      >
        <meshStandardMaterial color="#57534e" roughness={0.88} />
      </instancedMesh>

      {/* Snapped wooden sleeper */}
      <mesh position={[-0.75, 0.56, 0.68]} rotation={[0.25, 0.35, -0.42]} castShadow>
        <boxGeometry args={[1.45, 0.14, 0.22]} />
        <meshStandardMaterial map={woodPbr.map} bumpMap={woodPbr.bumpMap} bumpScale={0.07} roughness={0.85} />
      </mesh>

      {/* Tilted red-and-white warning barricade */}
      <group position={[0.45, 0.82, 0.95]} rotation={[0.18, -0.25, -0.22]}>
        <mesh position={[-0.45, -0.4, 0]} castShadow>
          <cylinderGeometry args={[0.04, 0.045, 0.85, 8]} />
          <meshStandardMaterial color="#334155" roughness={0.7} />
        </mesh>
        <mesh position={[0.45, -0.4, 0]} castShadow>
          <cylinderGeometry args={[0.04, 0.045, 0.85, 8]} />
          <meshStandardMaterial color="#334155" roughness={0.7} />
        </mesh>
        <mesh castShadow>
          <boxGeometry args={[1.25, 0.28, 0.06]} />
          <meshStandardMaterial color="#dc2626" roughness={0.55} />
        </mesh>
        <mesh position={[-0.3, 0, 0.032]}>
          <boxGeometry args={[0.24, 0.28, 0.008]} />
          <meshStandardMaterial color="#f8fafc" roughness={0.6} />
        </mesh>
        <mesh position={[0.3, 0, 0.032]}>
          <boxGeometry args={[0.24, 0.28, 0.008]} />
          <meshStandardMaterial color="#f8fafc" roughness={0.6} />
        </mesh>
      </group>
    </group>
  );
};
