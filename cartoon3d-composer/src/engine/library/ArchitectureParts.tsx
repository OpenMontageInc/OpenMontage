import React, { useLayoutEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { getPbrTextureSet } from "../pbrTextures.ts";
import { METRIC_SCALE } from "../scale.ts";
import type { LibraryBuilderProps } from "./index.ts";

export const HangingLampV3: React.FC<LibraryBuilderProps & { glow?: number }> = ({
  position = [0, 0, 0],
  scale = 1,
  glow = 1.6,
}) => (
  <group position={position} scale={[scale, scale, scale]}>
    <mesh position={[0, 0.14, 0]}>
      <cylinderGeometry args={[0.025, 0.025, 0.28, 10]} />
      <meshStandardMaterial color="#b45309" metalness={0.7} roughness={0.3} />
    </mesh>
    <mesh position={[0, 0.02, 0]}>
      <cylinderGeometry args={[0.08, 0.12, 0.06, 12]} />
      <meshStandardMaterial color="#d97706" metalness={0.72} roughness={0.28} />
    </mesh>
    <mesh position={[0, -0.1, 0]}>
      <sphereGeometry args={[0.13, 16, 16]} />
      <meshStandardMaterial
        color="#fef9c3"
        emissive="#fbbf24"
        emissiveIntensity={glow}
        roughness={0.2}
      />
    </mesh>
  </group>
);

const SLEEPER_COUNT = 56;

export const TrackBedV3: React.FC<LibraryBuilderProps & { switchSnap?: number }> = ({
  position = [0, 0, 0],
  scale = 1,
  switchSnap = 0,
}) => {
  const gravelPbr = useMemo(() => getPbrTextureSet("gravel_ballast", "#64748b", 6, 32), []);
  const woodPbr = useMemo(() => getPbrTextureSet("wood_plank", "#5c3a21", 2, 1), []);
  const sleeperRef = useRef<THREE.InstancedMesh>(null);
  const plateRef = useRef<THREE.InstancedMesh>(null);

  useLayoutEffect(() => {
    const sleeperMesh = sleeperRef.current;
    const plateMesh = plateRef.current;
    if (!sleeperMesh || !plateMesh) return;
    const dummy = new THREE.Object3D();
    for (let i = 0; i < SLEEPER_COUNT; i++) {
      const z = -22 + i * 0.85;
      dummy.position.set(0, 0.09, z);
      dummy.rotation.set(0, 0, 0);
      dummy.scale.set(1, 1, 1);
      dummy.updateMatrix();
      sleeperMesh.setMatrixAt(i, dummy.matrix);

      dummy.position.set(-1.15, 0.16, z);
      dummy.updateMatrix();
      plateMesh.setMatrixAt(i * 2, dummy.matrix);

      dummy.position.set(1.15, 0.16, z);
      dummy.updateMatrix();
      plateMesh.setMatrixAt(i * 2 + 1, dummy.matrix);
    }
    sleeperMesh.instanceMatrix.needsUpdate = true;
    plateMesh.instanceMatrix.needsUpdate = true;
  }, []);

  const bladeAngle = THREE.MathUtils.lerp(-0.14, 0.03, switchSnap);

  return (
    <group position={position} scale={[scale, scale, scale]}>
      {/* Sloped pebbled gravel ballast berm */}
      <mesh position={[0, 0.03, 0]} receiveShadow>
        <boxGeometry args={[4.4, 0.1, 52]} />
        <meshStandardMaterial
          map={gravelPbr.map}
          bumpMap={gravelPbr.bumpMap}
          roughnessMap={gravelPbr.roughnessMap}
          bumpScale={gravelPbr.defaultBumpScale}
          roughness={0.88}
        />
      </mesh>
      <mesh position={[-2.35, -0.01, 0]} rotation={[0, 0, 0.38]} receiveShadow>
        <boxGeometry args={[0.7, 0.08, 52]} />
        <meshStandardMaterial map={gravelPbr.map} bumpMap={gravelPbr.bumpMap} bumpScale={0.1} roughness={0.9} />
      </mesh>
      <mesh position={[2.35, -0.01, 0]} rotation={[0, 0, -0.38]} receiveShadow>
        <boxGeometry args={[0.7, 0.08, 52]} />
        <meshStandardMaterial map={gravelPbr.map} bumpMap={gravelPbr.bumpMap} bumpScale={0.1} roughness={0.9} />
      </mesh>

      {/* Instanced beveled timber sleepers & iron tie-plates */}
      <instancedMesh ref={sleeperRef} args={[undefined, undefined, SLEEPER_COUNT]} castShadow receiveShadow>
        <boxGeometry args={[2.8, 0.12, 0.24]} />
        <meshStandardMaterial map={woodPbr.map} bumpMap={woodPbr.bumpMap} bumpScale={0.07} roughness={0.85} />
      </instancedMesh>
      <instancedMesh ref={plateRef} args={[undefined, undefined, SLEEPER_COUNT * 2]}>
        <boxGeometry args={[0.24, 0.025, 0.2]} />
        <meshStandardMaterial color="#334155" metalness={0.7} roughness={0.4} />
      </instancedMesh>

      {/* Metallic I-profile twin rails */}
      {([-1.15, 1.15] as const).map((rx, idx) => (
        <group key={idx} position={[rx, 0.22, 0]}>
          <mesh castShadow>
            <boxGeometry args={[0.09, 0.12, 52]} />
            <meshStandardMaterial color="#cbd5e1" metalness={0.82} roughness={0.24} />
          </mesh>
          <mesh position={[0, -0.055, 0]}>
            <boxGeometry args={[0.16, 0.03, 52]} />
            <meshStandardMaterial color="#64748b" metalness={0.75} roughness={0.35} />
          </mesh>
        </group>
      ))}

      {/* Animated tapered switch blades */}
      <group position={[-1.15, 0.23, 2.0]} rotation={[0, bladeAngle, 0]}>
        <mesh position={[0, 0, -2.5]} castShadow>
          <boxGeometry args={[0.075, 0.1, 5.2]} />
          <meshStandardMaterial color="#e2e8f0" metalness={0.84} roughness={0.22} />
        </mesh>
      </group>
      <group position={[1.15, 0.23, 2.0]} rotation={[0, bladeAngle, 0]}>
        <mesh position={[0, 0, -2.5]} castShadow>
          <boxGeometry args={[0.075, 0.1, 5.2]} />
          <meshStandardMaterial color="#e2e8f0" metalness={0.84} roughness={0.22} />
        </mesh>
      </group>
    </group>
  );
};

export const StationCanopyV3: React.FC<LibraryBuilderProps> = ({
  position = [4.0, 0, 0],
  scale = 1,
}) => {
  const stonePbr = useMemo(() => getPbrTextureSet("stone_tile", "#94a3b8", 4, 16), []);
  const woodPbr = useMemo(() => getPbrTextureSet("wood_plank", "#7c2d12", 4, 2), []);

  return (
    <group position={position} scale={[scale, scale, scale]}>
      {/* Elevated 1.05m stone-tiled platform */}
      <mesh position={[0, METRIC_SCALE.PLATFORM_HEIGHT * 0.5, 0]} castShadow receiveShadow>
        <boxGeometry args={[4.4, METRIC_SCALE.PLATFORM_HEIGHT, 24]} />
        <meshStandardMaterial
          map={stonePbr.map}
          bumpMap={stonePbr.bumpMap}
          roughnessMap={stonePbr.roughnessMap}
          bumpScale={0.08}
          roughness={0.82}
        />
      </mesh>
      {/* Yellow safety edge strip */}
      <mesh position={[-2.08, METRIC_SCALE.PLATFORM_HEIGHT + 0.008, 0]}>
        <boxGeometry args={[0.22, 0.02, 24]} />
        <meshStandardMaterial color="#facc15" roughness={0.6} />
      </mesh>

      {/* Fluted iron columns with arched knee-braces */}
      {([-8, 0, 8] as const).map((z, idx) => (
        <group key={idx} position={[0, METRIC_SCALE.PLATFORM_HEIGHT, z]}>
          <mesh position={[0, 1.8, 0]} castShadow>
            <cylinderGeometry args={[0.11, 0.15, 3.6, 12]} />
            <meshStandardMaterial color="#334155" metalness={0.65} roughness={0.38} />
          </mesh>
          <mesh position={[-0.65, 3.1, 0]} rotation={[0, 0, -0.65]} castShadow>
            <boxGeometry args={[0.1, 1.4, 0.1]} />
            <meshStandardMaterial color="#334155" metalness={0.65} roughness={0.38} />
          </mesh>
          <mesh position={[0.65, 3.1, 0]} rotation={[0, 0, 0.65]} castShadow>
            <boxGeometry args={[0.1, 1.4, 0.1]} />
            <meshStandardMaterial color="#334155" metalness={0.65} roughness={0.38} />
          </mesh>
          <HangingLampV3 position={[-1.4, 3.25, 0]} />
          <pointLight position={[-1.4, 3.0, 0]} color="#fbbf24" intensity={3.2} distance={10} />
        </group>
      ))}

      {/* Timber canopy roof */}
      <mesh position={[0, METRIC_SCALE.PLATFORM_HEIGHT + 3.65, 0]} rotation={[0, 0, -0.08]} castShadow>
        <boxGeometry args={[4.4, 0.18, 24.4]} />
        <meshStandardMaterial map={woodPbr.map} bumpMap={woodPbr.bumpMap} bumpScale={0.07} roughness={0.8} />
      </mesh>

      {/* Vintage framed station signboard */}
      <group position={[-1.75, METRIC_SCALE.PLATFORM_HEIGHT + 2.8, 4.0]} rotation={[0, -Math.PI / 2, 0]}>
        <mesh castShadow>
          <boxGeometry args={[2.1, 0.68, 0.1]} />
          <meshStandardMaterial color="#1e293b" roughness={0.7} />
        </mesh>
        <mesh position={[0, 0, 0.055]}>
          <boxGeometry args={[1.9, 0.52, 0.02]} />
          <meshStandardMaterial color="#fef3c7" roughness={0.65} />
        </mesh>
      </group>
    </group>
  );
};

export const SignalTowerV3: React.FC<LibraryBuilderProps & {
  signalState?: "red" | "green" | "flicker" | "blackout";
}> = ({
  position = [-3.2, 0, -6.5],
  scale = 1,
  signalState = "red",
  frame = 0,
}) => {
  const isFlickerOn = signalState === "flicker" ? Math.floor(frame / 4) % 2 === 0 : true;
  const activeColor =
    signalState === "blackout"
      ? "#1e293b"
      : signalState === "green"
      ? "#22c55e"
      : "#ef4444";
  const emissiveIntensity = signalState === "blackout" ? 0 : isFlickerOn ? 2.4 : 0.25;

  return (
    <group position={position} scale={[scale, scale, scale]}>
      {/* Concrete plinth */}
      <mesh position={[0, 0.25, 0]} castShadow receiveShadow>
        <boxGeometry args={[0.7, 0.5, 0.7]} />
        <meshStandardMaterial color="#64748b" roughness={0.9} />
      </mesh>
      {/* Steel mast */}
      <mesh position={[0, 2.5, 0]} castShadow>
        <cylinderGeometry args={[0.09, 0.13, 4.4, 12]} />
        <meshStandardMaterial color="#475569" metalness={0.65} roughness={0.38} />
      </mesh>
      {/* Ladder rungs */}
      {[1.0, 1.5, 2.0, 2.5, 3.0, 3.5].map((ry, i) => (
        <mesh key={i} position={[0.14, ry, 0]}>
          <boxGeometry args={[0.16, 0.04, 0.28]} />
          <meshStandardMaterial color="#334155" metalness={0.7} roughness={0.4} />
        </mesh>
      ))}
      {/* Hooded signal head */}
      <mesh position={[0, 4.4, 0]} castShadow>
        <boxGeometry args={[0.62, 1.15, 0.48]} />
        <meshStandardMaterial color="#1e293b" metalness={0.5} roughness={0.45} />
      </mesh>
      {/* Red & green hooded lenses */}
      <mesh position={[0, 4.65, 0.25]}>
        <sphereGeometry args={[0.16, 16, 16]} />
        <meshStandardMaterial
          color={signalState === "red" || signalState === "flicker" ? activeColor : "#3f1d1d"}
          emissive={signalState === "red" || signalState === "flicker" ? activeColor : "#000000"}
          emissiveIntensity={emissiveIntensity}
        />
      </mesh>
      <mesh position={[0, 4.15, 0.25]}>
        <sphereGeometry args={[0.16, 16, 16]} />
        <meshStandardMaterial
          color={signalState === "green" ? "#22c55e" : "#143322"}
          emissive={signalState === "green" ? "#22c55e" : "#000000"}
          emissiveIntensity={signalState === "green" ? 2.4 : 0}
        />
      </mesh>
      {emissiveIntensity > 0 && (
        <pointLight position={[0, 4.4, 0.8]} color={activeColor} intensity={3.0} distance={9} />
      )}
    </group>
  );
};

export const SwitchLeverV3: React.FC<LibraryBuilderProps & { leverAngleDeg?: number }> = ({
  position = [2.4, 0, 2.0],
  scale = 1,
  leverAngleDeg = -32,
}) => {
  const ironPbr = useMemo(() => getPbrTextureSet("rusted_iron", "#57534e", 2, 2), []);
  const woodPbr = useMemo(() => getPbrTextureSet("wood_plank", "#78350f", 2, 1), []);
  const rad = THREE.MathUtils.degToRad(leverAngleDeg);

  return (
    <group position={position} scale={[scale, scale, scale]}>
      {/* Cast-iron base */}
      <mesh position={[0, 0.22, 0]} castShadow receiveShadow>
        <boxGeometry args={[0.62, 0.44, 0.56]} />
        <meshStandardMaterial
          map={ironPbr.map}
          bumpMap={ironPbr.bumpMap}
          roughnessMap={ironPbr.roughnessMap}
          bumpScale={0.09}
          metalness={0.55}
          roughness={0.68}
        />
      </mesh>
      {/* Curved notched quadrant guide */}
      <mesh position={[0, 0.56, 0]} rotation={[0, Math.PI / 2, 0]}>
        <torusGeometry args={[0.38, 0.035, 8, 18, Math.PI * 0.72]} />
        <meshStandardMaterial color="#334155" metalness={0.72} roughness={0.35} />
      </mesh>
      {/* Pivoting forged steel lever rod + wooden grip + counterweight */}
      <group position={[0, 0.44, 0]} rotation={[rad, 0, 0]}>
        <mesh position={[0, 0.52, 0]} castShadow>
          <cylinderGeometry args={[0.038, 0.044, 1.04, 12]} />
          <meshStandardMaterial color="#cbd5e1" metalness={0.8} roughness={0.25} />
        </mesh>
        <mesh position={[0, 0.92, 0]} castShadow>
          <cylinderGeometry args={[0.052, 0.052, 0.24, 12]} />
          <meshStandardMaterial map={woodPbr.map} bumpMap={woodPbr.bumpMap} bumpScale={0.05} roughness={0.78} />
        </mesh>
        {/* Red-and-white counter-ball positioned cleanly above grip */}
        <mesh position={[0, 1.12, 0]} castShadow>
          <sphereGeometry args={[0.13, 18, 18]} />
          <meshStandardMaterial color="#dc2626" roughness={0.38} metalness={0.2} />
        </mesh>
        <mesh position={[0, 1.12, 0]}>
          <cylinderGeometry args={[0.132, 0.132, 0.045, 18]} />
          <meshStandardMaterial color="#f8fafc" roughness={0.45} />
        </mesh>
      </group>
    </group>
  );
};

export const CabinSeatBenchV3: React.FC<LibraryBuilderProps & { cushionColor?: string }> = ({
  position = [0, 0, 0],
  rotationY = 0,
  scale = 1,
  cushionColor = "#14532d",
}) => {
  const fabricPbr = useMemo(() => getPbrTextureSet("fabric_plush", cushionColor, 2, 2), [cushionColor]);
  const woodPbr = useMemo(() => getPbrTextureSet("wood_plank", "#78350f", 2, 2), []);

  return (
    <group position={position} rotation={[0, rotationY, 0]} scale={[scale, scale, scale]}>
      {/* Timber seat base frame */}
      <mesh position={[0, 0.22, 0]} castShadow receiveShadow>
        <boxGeometry args={[0.92, 0.44, 0.62]} />
        <meshStandardMaterial map={woodPbr.map} bumpMap={woodPbr.bumpMap} bumpScale={0.06} roughness={0.78} />
      </mesh>
      {/* Upholstered plush seat cushion */}
      <mesh position={[0, 0.47, 0.02]} castShadow receiveShadow>
        <boxGeometry args={[0.9, 0.12, 0.6]} />
        <meshStandardMaterial
          map={fabricPbr.map}
          bumpMap={fabricPbr.bumpMap}
          roughnessMap={fabricPbr.roughnessMap}
          bumpScale={0.05}
          roughness={0.92}
        />
      </mesh>
      {/* Tall upholstered backrest */}
      <mesh position={[0, 0.84, -0.24]} rotation={[-0.08, 0, 0]} castShadow receiveShadow>
        <boxGeometry args={[0.9, 0.66, 0.14]} />
        <meshStandardMaterial
          map={fabricPbr.map}
          bumpMap={fabricPbr.bumpMap}
          roughnessMap={fabricPbr.roughnessMap}
          bumpScale={0.05}
          roughness={0.92}
        />
      </mesh>
      {/* Polished wooden top grab-rail */}
      <mesh position={[0, 1.19, -0.26]} castShadow>
        <boxGeometry args={[0.94, 0.065, 0.17]} />
        <meshStandardMaterial map={woodPbr.map} bumpMap={woodPbr.bumpMap} bumpScale={0.05} roughness={0.62} />
      </mesh>
    </group>
  );
};
