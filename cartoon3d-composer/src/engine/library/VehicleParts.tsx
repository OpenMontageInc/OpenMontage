import React, { useLayoutEffect, useMemo, useRef } from "react";
import * as THREE from "three";
import { getPbrTextureSet } from "../pbrTextures.ts";
import { computeTrainWheelAngle } from "../worldMath.ts";
import { METRIC_SCALE } from "../scale.ts";
import type { LibraryBuilderProps } from "./index.ts";

export interface SpokedWheelProps extends LibraryBuilderProps {
  radius?: number;
  wheelAngle?: number;
}

const SPOKE_ANGLES = [0, 1, 2, 3, 4, 5, 6, 7].map((i) => (i * Math.PI) / 4);

export const SpokedWheel: React.FC<SpokedWheelProps> = ({
  position = [0, 0, 0],
  rotationY = 0,
  radius = 0.46,
  wheelAngle = 0,
}) => {
  return (
    <group position={position} rotation={[0, rotationY, wheelAngle]}>
      {/* Outer metallic beveled tire rim */}
      <mesh rotation={[Math.PI / 2, 0, 0]} castShadow>
        <cylinderGeometry args={[radius, radius, 0.14, 24]} />
        <meshStandardMaterial color="#94a3b8" metalness={0.8} roughness={0.26} />
      </mesh>
      {/* Inner flange */}
      <mesh position={[0, 0, -0.06]} rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[radius * 1.08, radius * 1.08, 0.03, 24]} />
        <meshStandardMaterial color="#64748b" metalness={0.82} roughness={0.28} />
      </mesh>
      {/* Recessed dark wheel web */}
      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[radius * 0.84, radius * 0.84, 0.15, 20]} />
        <meshStandardMaterial color="#1e293b" metalness={0.65} roughness={0.4} />
      </mesh>
      {/* 8 radial steel spokes */}
      {SPOKE_ANGLES.map((ang, i) => (
        <mesh key={i} rotation={[0, 0, ang]} position={[0, 0, 0.015]} castShadow>
          <boxGeometry args={[radius * 1.62, 0.045, 0.135]} />
          <meshStandardMaterial color="#cbd5e1" metalness={0.78} roughness={0.28} />
        </mesh>
      ))}
      {/* Central hubcap */}
      <mesh rotation={[Math.PI / 2, 0, 0]}>
        <cylinderGeometry args={[radius * 0.24, radius * 0.24, 0.19, 14]} />
        <meshStandardMaterial color="#e2e8f0" metalness={0.82} roughness={0.22} />
      </mesh>
    </group>
  );
};

const RIVET_COUNT = 18;

const BogieUnit: React.FC<{ z: number; wheelAngle: number }> = ({ z, wheelAngle }) => (
  <group position={[0, 0.46, z]}>
    {/* Axle rods */}
    <mesh position={[0, 0, -0.75]} rotation={[0, 0, Math.PI / 2]}>
      <cylinderGeometry args={[0.06, 0.06, 2.5, 10]} />
      <meshStandardMaterial color="#334155" metalness={0.7} roughness={0.35} />
    </mesh>
    <mesh position={[0, 0, 0.75]} rotation={[0, 0, Math.PI / 2]}>
      <cylinderGeometry args={[0.06, 0.06, 2.5, 10]} />
      <meshStandardMaterial color="#334155" metalness={0.7} roughness={0.35} />
    </mesh>
    {/* Bogie side frames & coil springs */}
    {([-1.08, 1.08] as const).map((x, idx) => (
      <group key={idx} position={[x, 0.08, 0]}>
        <mesh castShadow>
          <boxGeometry args={[0.14, 0.24, 2.1]} />
          <meshStandardMaterial color="#1e293b" metalness={0.6} roughness={0.45} />
        </mesh>
        <mesh position={[0, 0.16, 0]}>
          <cylinderGeometry args={[0.08, 0.08, 0.2, 10]} />
          <meshStandardMaterial color="#475569" metalness={0.75} roughness={0.35} />
        </mesh>
      </group>
    ))}
    {/* 4 Spoked wheels */}
    <SpokedWheel position={[-1.24, 0, -0.75]} rotationY={Math.PI / 2} wheelAngle={wheelAngle} />
    <SpokedWheel position={[1.24, 0, -0.75]} rotationY={Math.PI / 2} wheelAngle={wheelAngle} />
    <SpokedWheel position={[-1.24, 0, 0.75]} rotationY={Math.PI / 2} wheelAngle={wheelAngle} />
    <SpokedWheel position={[1.24, 0, 0.75]} rotationY={Math.PI / 2} wheelAngle={wheelAngle} />
  </group>
);

export const ExpressLocomotiveV3: React.FC<LibraryBuilderProps & {
  headlightIntensity?: number;
  wheelAngle?: number;
}> = ({
  position = [0, 0, 0],
  rotationY = 0,
  scale = 1,
  headlightIntensity = 2.8,
  wheelAngle = 0,
}) => {
  const redMetal = useMemo(() => getPbrTextureSet("painted_metal", "#b91c1c", 3, 1), []);
  const creamMetal = useMemo(() => getPbrTextureSet("painted_metal", "#fef3c7", 3, 1), []);
  const rivetRef = useRef<THREE.InstancedMesh>(null);

  useLayoutEffect(() => {
    const mesh = rivetRef.current;
    if (!mesh) return;
    const dummy = new THREE.Object3D();
    let idx = 0;
    for (const side of [-1.46, 1.46]) {
      for (let i = 0; i < RIVET_COUNT / 2; i++) {
        dummy.position.set(side, 2.08, -4.4 + i * 1.1);
        dummy.updateMatrix();
        mesh.setMatrixAt(idx++, dummy.matrix);
      }
    }
    mesh.instanceMatrix.needsUpdate = true;
  }, []);

  return (
    <group position={position} rotation={[0, rotationY, 0]} scale={[scale, scale, scale]}>
      {/* Underframe chassis */}
      <mesh position={[0, 1.0, 0]} castShadow receiveShadow>
        <boxGeometry args={[2.75, 0.36, 10.6]} />
        <meshStandardMaterial color="#0f172a" metalness={0.6} roughness={0.45} />
      </mesh>

      {/* Main lower red steel body */}
      <mesh position={[0, 1.65, 0]} castShadow receiveShadow>
        <boxGeometry args={[2.88, 1.02, 10.4]} />
        <meshStandardMaterial
          map={redMetal.map}
          bumpMap={redMetal.bumpMap}
          roughnessMap={redMetal.roughnessMap}
          bumpScale={0.03}
          metalness={0.35}
          roughness={0.42}
        />
      </mesh>

      {/* Upper cream cabin band */}
      <mesh position={[0, 2.75, 0]} castShadow receiveShadow>
        <boxGeometry args={[2.84, 1.12, 10.2]} />
        <meshStandardMaterial
          map={creamMetal.map}
          bumpMap={creamMetal.bumpMap}
          bumpScale={0.025}
          metalness={0.22}
          roughness={0.45}
        />
      </mesh>

      {/* Gold waist trim */}
      <mesh position={[0, 2.18, 0]}>
        <boxGeometry args={[2.94, 0.14, 10.46]} />
        <meshStandardMaterial color="#facc15" metalness={0.65} roughness={0.28} />
      </mesh>

      {/* Instanced brass rivets */}
      <instancedMesh ref={rivetRef} args={[undefined, undefined, RIVET_COUNT]}>
        <sphereGeometry args={[0.028, 6, 6]} />
        <meshStandardMaterial color="#fbbf24" metalness={0.7} roughness={0.25} />
      </instancedMesh>

      {/* Curved ribbed roof + exhaust vents */}
      <mesh position={[0, 3.45, 0]} rotation={[Math.PI / 2, 0, 0]} scale={[1.45, 1.0, 0.36]} castShadow>
        <cylinderGeometry args={[1.0, 1.0, 10.3, 16]} />
        <meshStandardMaterial color="#334155" metalness={0.5} roughness={0.42} />
      </mesh>
      {([-2.5, 0, 2.5] as const).map((vz, idx) => (
        <mesh key={idx} position={[0, 3.84, vz]} castShadow>
          <cylinderGeometry args={[0.24, 0.3, 0.22, 12]} />
          <meshStandardMaterial color="#1e293b" metalness={0.6} roughness={0.4} />
        </mesh>
      ))}

      {/* Recessed side windows with frames, mullions & warm interior glow */}
      {([-3.2, -1.1, 1.1, 3.2] as const).map((wz, idx) => (
        <group key={idx} position={[0, 2.74, wz]}>
          {/* Outer frame */}
          <mesh>
            <boxGeometry args={[2.89, 0.72, 1.32]} />
            <meshStandardMaterial color="#78350f" roughness={0.7} />
          </mesh>
          {/* Warm lit interior window pane */}
          <mesh>
            <boxGeometry args={[2.91, 0.58, 1.16]} />
            <meshStandardMaterial
              color="#fef08a"
              emissive="#f59e0b"
              emissiveIntensity={0.75}
              roughness={0.2}
            />
          </mesh>
          {/* Center vertical mullion */}
          <mesh>
            <boxGeometry args={[2.93, 0.62, 0.08]} />
            <meshStandardMaterial color="#78350f" roughness={0.7} />
          </mesh>
        </group>
      ))}

      {/* Front buffer beam + twin round buffers + angled cowcatcher */}
      <mesh position={[0, 1.08, 5.38]} castShadow>
        <boxGeometry args={[2.92, 0.32, 0.22]} />
        <meshStandardMaterial color="#991b1b" metalness={0.4} roughness={0.45} />
      </mesh>
      {([-0.85, 0.85] as const).map((bx, idx) => (
        <group key={idx} position={[bx, 1.08, 5.56]}>
          <mesh rotation={[Math.PI / 2, 0, 0]}>
            <cylinderGeometry args={[0.1, 0.12, 0.24, 12]} />
            <meshStandardMaterial color="#1e293b" metalness={0.75} roughness={0.3} />
          </mesh>
          <mesh position={[0, 0, 0.12]} rotation={[Math.PI / 2, 0, 0]}>
            <cylinderGeometry args={[0.18, 0.18, 0.05, 14]} />
            <meshStandardMaterial color="#475569" metalness={0.8} roughness={0.25} />
          </mesh>
        </group>
      ))}
      <mesh position={[0, 0.52, 5.45]} rotation={[0.45, 0, 0]} castShadow>
        <boxGeometry args={[2.4, 0.68, 0.22]} />
        <meshStandardMaterial color="#1e293b" metalness={0.65} roughness={0.4} />
      </mesh>

      {/* Front recessed headlamp + volumetric cone */}
      <group position={[0, 2.15, 5.26]}>
        <mesh rotation={[Math.PI / 2, 0, 0]}>
          <cylinderGeometry args={[0.3, 0.34, 0.22, 16]} />
          <meshStandardMaterial color="#0f172a" metalness={0.7} roughness={0.3} />
        </mesh>
        <mesh position={[0, 0, 0.08]} rotation={[Math.PI / 2, 0, 0]}>
          <cylinderGeometry args={[0.24, 0.24, 0.08, 16]} />
          <meshStandardMaterial
            color="#fef9c3"
            emissive="#fef08a"
            emissiveIntensity={headlightIntensity}
          />
        </mesh>
        {headlightIntensity > 0.2 && (
          <>
            <mesh position={[0, -0.35, 6.2]} rotation={[Math.PI / 2 + 0.06, 0, 0]}>
              <coneGeometry args={[2.6, 12.2, 18, 1, true]} />
              <meshBasicMaterial
                color="#fef08a"
                transparent
                opacity={0.07}
                depthWrite={false}
                side={THREE.DoubleSide}
              />
            </mesh>
            <pointLight position={[0, 0, 2.5]} color="#fef08a" intensity={headlightIntensity * 2.2} distance={22} />
          </>
        )}
      </group>

      {/* Bogies & Spoked Wheels */}
      <BogieUnit z={-3.1} wheelAngle={wheelAngle} />
      <BogieUnit z={3.1} wheelAngle={wheelAngle} />
    </group>
  );
};

export const PassengerCarriageV3: React.FC<LibraryBuilderProps & { wheelAngle?: number }> = ({
  position = [0, 0, 0],
  rotationY = 0,
  scale = 1,
  wheelAngle = 0,
}) => {
  const redMetal = useMemo(() => getPbrTextureSet("painted_metal", "#b91c1c", 3, 1), []);
  const creamMetal = useMemo(() => getPbrTextureSet("painted_metal", "#fef3c7", 3, 1), []);

  return (
    <group position={position} rotation={[0, rotationY, 0]} scale={[scale, scale, scale]}>
      <mesh position={[0, 1.0, 0]} castShadow receiveShadow>
        <boxGeometry args={[2.75, 0.34, 10.6]} />
        <meshStandardMaterial color="#0f172a" metalness={0.6} roughness={0.45} />
      </mesh>
      <mesh position={[0, 1.65, 0]} castShadow receiveShadow>
        <boxGeometry args={[2.86, 1.0, 10.4]} />
        <meshStandardMaterial
          map={redMetal.map}
          bumpMap={redMetal.bumpMap}
          bumpScale={0.03}
          metalness={0.32}
          roughness={0.44}
        />
      </mesh>
      <mesh position={[0, 2.72, 0]} castShadow receiveShadow>
        <boxGeometry args={[2.82, 1.1, 10.2]} />
        <meshStandardMaterial
          map={creamMetal.map}
          bumpMap={creamMetal.bumpMap}
          bumpScale={0.025}
          metalness={0.2}
          roughness={0.45}
        />
      </mesh>
      <mesh position={[0, 2.16, 0]}>
        <boxGeometry args={[2.92, 0.12, 10.45]} />
        <meshStandardMaterial color="#facc15" metalness={0.65} roughness={0.28} />
      </mesh>
      <mesh position={[0, 3.4, 0]} rotation={[Math.PI / 2, 0, 0]} scale={[1.44, 1.0, 0.34]} castShadow>
        <cylinderGeometry args={[1.0, 1.0, 10.3, 16]} />
        <meshStandardMaterial color="#334155" metalness={0.5} roughness={0.42} />
      </mesh>

      {([-3.4, -1.15, 1.15, 3.4] as const).map((wz, idx) => (
        <group key={idx} position={[0, 2.72, wz]}>
          <mesh>
            <boxGeometry args={[2.87, 0.72, 1.35]} />
            <meshStandardMaterial color="#78350f" roughness={0.7} />
          </mesh>
          <mesh>
            <boxGeometry args={[2.89, 0.58, 1.18]} />
            <meshStandardMaterial
              color="#fef08a"
              emissive="#f59e0b"
              emissiveIntensity={0.65}
              roughness={0.2}
            />
          </mesh>
          <mesh>
            <boxGeometry args={[2.91, 0.62, 0.08]} />
            <meshStandardMaterial color="#78350f" roughness={0.7} />
          </mesh>
        </group>
      ))}

      <BogieUnit z={-3.1} wheelAngle={wheelAngle} />
      <BogieUnit z={3.1} wheelAngle={wheelAngle} />
    </group>
  );
};

export const ExpressTrainV3: React.FC<{
  trainZ: number;
  headlightIntensity: number;
  speedKmh: number;
  frame: number;
  fps: number;
}> = ({ trainZ, headlightIntensity, speedKmh, frame, fps }) => {
  const distanceM = (speedKmh / 3.6) * (frame / Math.max(1, fps));
  const wheelAngle = computeTrainWheelAngle(distanceM, 0.46);
  return (
    <group position={[0, 0, trainZ]}>
      <ExpressLocomotiveV3 position={[0, 0, 0]} headlightIntensity={headlightIntensity} wheelAngle={wheelAngle} />
      <PassengerCarriageV3 position={[0, 0, -METRIC_SCALE.TRAIN_CAR_LENGTH - 0.5]} wheelAngle={wheelAngle} />
      <PassengerCarriageV3 position={[0, 0, -(METRIC_SCALE.TRAIN_CAR_LENGTH + 0.5) * 2]} wheelAngle={wheelAngle} />
    </group>
  );
};
