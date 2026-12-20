import React, { useMemo } from "react";
import * as THREE from "three";
import { createToonGradientTexture } from "../../lib/toon.ts";
import { METRIC_SCALE } from "../scale.ts";
import { computeTrainWheelAngle } from "../worldMath.ts";
import { getPaintedSurfaceTexture, type SurfacePattern } from "../paintedTextures.ts";

const INK = "#0f172a";

export const InkBox: React.FC<{
  args: [number, number, number];
  position?: [number, number, number];
  rotation?: [number, number, number];
  color: string;
  inkOutline?: boolean;
  emissive?: string;
  emissiveIntensity?: number;
  roughness?: number;
  pattern?: SurfacePattern;
  patternRepeat?: [number, number];
}> = ({
  args,
  position = [0, 0, 0],
  rotation = [0, 0, 0],
  color,
  inkOutline = true,
  emissive,
  emissiveIntensity = 0,
  roughness = 0.7,
  pattern,
  patternRepeat = [4, 4],
}) => {
  const toonMap = useMemo(() => createToonGradientTexture(4), []);
  const surfaceTex = useMemo(
    () =>
      pattern
        ? getPaintedSurfaceTexture(color, pattern, patternRepeat[0], patternRepeat[1])
        : null,
    [color, pattern, patternRepeat]
  );
  const edges = useMemo(
    () => new THREE.EdgesGeometry(new THREE.BoxGeometry(...args), 28),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [args[0], args[1], args[2]]
  );

  return (
    <group position={position} rotation={rotation}>
      <mesh castShadow receiveShadow>
        <boxGeometry args={args} />
        {emissive ? (
          <meshStandardMaterial
            color={color}
            emissive={emissive}
            emissiveIntensity={emissiveIntensity}
            roughness={roughness}
          />
        ) : inkOutline ? (
          <meshToonMaterial
            color={surfaceTex ? "#ffffff" : color}
            map={surfaceTex ?? undefined}
            gradientMap={toonMap}
          />
        ) : (
          <meshStandardMaterial
            color={surfaceTex ? "#ffffff" : color}
            map={surfaceTex ?? undefined}
            roughness={roughness}
          />
        )}
      </mesh>
      {inkOutline && (
        <lineSegments geometry={edges}>
          <lineBasicMaterial color={INK} />
        </lineSegments>
      )}
    </group>
  );
};

export const InkCylinder: React.FC<{
  args: [number, number, number, number?];
  position?: [number, number, number];
  rotation?: [number, number, number];
  color: string;
  inkOutline?: boolean;
  emissive?: string;
  emissiveIntensity?: number;
}> = ({
  args,
  position = [0, 0, 0],
  rotation = [0, 0, 0],
  color,
  inkOutline = true,
  emissive,
  emissiveIntensity = 0,
}) => {
  const toonMap = useMemo(() => createToonGradientTexture(4), []);
  const edges = useMemo(
    () =>
      new THREE.EdgesGeometry(
        new THREE.CylinderGeometry(args[0], args[1], args[2], args[3] ?? 12),
        28
      ),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [args[0], args[1], args[2], args[3] ?? 12]
  );

  return (
    <group position={position} rotation={rotation}>
      <mesh castShadow receiveShadow>
        <cylinderGeometry args={args} />
        {emissive ? (
          <meshStandardMaterial
            color={color}
            emissive={emissive}
            emissiveIntensity={emissiveIntensity}
          />
        ) : inkOutline ? (
          <meshToonMaterial color={color} gradientMap={toonMap} />
        ) : (
          <meshStandardMaterial color={color} roughness={0.65} />
        )}
      </mesh>
      {inkOutline && (
        <lineSegments geometry={edges}>
          <lineBasicMaterial color={INK} />
        </lineSegments>
      )}
    </group>
  );
};

export const TrackBed: React.FC<{
  length?: number;
  zOffset?: number;
  switchAngleRad?: number;
  inkOutline?: boolean;
}> = ({
  length = 80,
  zOffset = 0,
  switchAngleRad = 0,
  inkOutline = true,
}) => {
  const sleeperCount = Math.floor(length / 0.85);
  const sleepers = useMemo(
    () =>
      Array.from({ length: sleeperCount }, (_, i) => -length / 2 + i * 0.85),
    [length, sleeperCount]
  );

  const groundTex = useMemo(
    () => getPaintedSurfaceTexture("#1f2937", "gravel", 28, 28),
    []
  );

  return (
    <group position={[0, 0, zOffset]}>
      {/* Ground plane */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.08, 0]} receiveShadow>
        <planeGeometry args={[120, 120]} />
        <meshStandardMaterial map={groundTex} roughness={0.95} />
      </mesh>
      {/* Gravel ballast embankment */}
      <InkBox
        args={[length, 0.16, 2.8]}
        position={[0, -0.02, 0]}
        color="#475569"
        inkOutline={false}
        pattern="gravel"
        patternRepeat={[24, 2]}
      />
      {/* Wooden sleepers */}
      {sleepers.map((x, idx) => (
        <mesh key={idx} position={[x, 0.08, 0]} receiveShadow>
          <boxGeometry args={[0.24, 0.1, 2.2]} />
          <meshStandardMaterial color="#451a03" roughness={0.9} />
        </mesh>
      ))}
      {/* Twin parallel steel rails */}
      <InkBox
        args={[length, 0.12, 0.1]}
        position={[0, 0.16, -0.72]}
        color="#94a3b8"
        inkOutline={inkOutline}
      />
      <InkBox
        args={[length, 0.12, 0.1]}
        position={[0, 0.16, 0.72]}
        color="#94a3b8"
        inkOutline={inkOutline}
      />
      {/* Animated switch blades when switchAngleRad != 0 */}
      {Math.abs(switchAngleRad) > 0.001 && (
        <group position={[0, 0.17, 0]} rotation={[0, switchAngleRad, 0]}>
          <InkBox
            args={[4.2, 0.12, 0.09]}
            position={[0, 0, -0.68]}
            color="#cbd5e1"
            inkOutline={inkOutline}
          />
          <InkBox
            args={[4.2, 0.12, 0.09]}
            position={[0, 0, 0.68]}
            color="#cbd5e1"
            inkOutline={inkOutline}
          />
        </group>
      )}
    </group>
  );
};

export const ExpressTrain: React.FC<{
  positionX: number;
  positionZ?: number;
  distanceM: number;
  headlightIntensity?: number;
  inkOutline?: boolean;
  carriages?: number;
}> = ({
  positionX,
  positionZ = 0,
  distanceM,
  headlightIntensity = 2.5,
  inkOutline = true,
  carriages = 2,
}) => {
  const wheelAngle = computeTrainWheelAngle(distanceM, 0.55);
  const wheelOffsets = [-4.0, -2.0, 2.0, 4.0];

  const renderCarriage = (idx: number, xOffset: number) => (
    <group key={idx} position={[xOffset, 0, 0]}>
      {/* Main carriage body (3.85m top height) */}
      <InkBox
        args={[METRIC_SCALE.TRAIN_CAR_LENGTH - 0.5, 2.75, METRIC_SCALE.TRAIN_WIDTH]}
        position={[0, 2.25, 0]}
        color="#dc2626"
        inkOutline={inkOutline}
      />
      {/* Cream stripe */}
      <InkBox
        args={[METRIC_SCALE.TRAIN_CAR_LENGTH - 0.45, 0.65, METRIC_SCALE.TRAIN_WIDTH + 0.04]}
        position={[0, 2.35, 0]}
        color="#fef3c7"
        inkOutline={inkOutline}
      />
      {/* Roof */}
      <InkCylinder
        args={[1.45, 1.45, METRIC_SCALE.TRAIN_CAR_LENGTH - 0.6, 12]}
        position={[0, 3.55, 0]}
        rotation={[0, 0, Math.PI / 2]}
        color="#334155"
        inkOutline={inkOutline}
      />
      {/* Warm lit passenger windows */}
      {[-3.4, -1.7, 0, 1.7, 3.4].map((wx, wi) => (
        <mesh key={wi} position={[wx, 2.45, 0]}>
          <boxGeometry args={[1.05, 0.72, METRIC_SCALE.TRAIN_WIDTH + 0.07]} />
          <meshStandardMaterial
            color="#fef08a"
            emissive="#f59e0b"
            emissiveIntensity={1.35}
          />
        </mesh>
      ))}
      {/* Rotating spoked steel wheels */}
      {wheelOffsets.map((wx, wi) => (
        <group key={wi} position={[wx, 0.55, 0]}>
          <group rotation={[0, 0, -wheelAngle]}>
            <InkCylinder
              args={[0.52, 0.52, 0.14, 14]}
              position={[0, 0, 0.76]}
              rotation={[Math.PI / 2, 0, 0]}
              color="#64748b"
              inkOutline={inkOutline}
            />
            <InkCylinder
              args={[0.52, 0.52, 0.14, 14]}
              position={[0, 0, -0.76]}
              rotation={[Math.PI / 2, 0, 0]}
              color="#64748b"
              inkOutline={inkOutline}
            />
          </group>
        </group>
      ))}
    </group>
  );

  return (
    <group position={[positionX, 0.22, positionZ]}>
      {/* Locomotive */}
      <group>
        <InkBox
          args={[10.8, 2.75, METRIC_SCALE.TRAIN_WIDTH]}
          position={[0, 2.25, 0]}
          color="#b91c1c"
          inkOutline={inkOutline}
        />
        <InkBox
          args={[10.84, 0.55, METRIC_SCALE.TRAIN_WIDTH + 0.04]}
          position={[0, 2.05, 0]}
          color="#facc15"
          inkOutline={inkOutline}
        />
        {/* Locomotive cab roof */}
        <InkCylinder
          args={[1.45, 1.45, 10.6, 12]}
          position={[0, 3.55, 0]}
          rotation={[0, 0, Math.PI / 2]}
          color="#1e293b"
          inkOutline={inkOutline}
        />
        {/* Front nose + Headlight */}
        <InkBox
          args={[0.5, 1.6, 2.4]}
          position={[5.45, 1.9, 0]}
          color="#1e293b"
          inkOutline={inkOutline}
        />
        <mesh position={[5.72, 2.3, 0]} rotation={[0, 0, Math.PI / 2]}>
          <cylinderGeometry args={[0.32, 0.32, 0.16, 16]} />
          <meshStandardMaterial
            color="#fef9c3"
            emissive="#fde047"
            emissiveIntensity={headlightIntensity * 1.6}
          />
        </mesh>
        {/* Translucent headlight cone */}
        {headlightIntensity > 0.2 && (
          <mesh
            position={[13.2, 2.0, 0]}
            rotation={[0, 0, Math.PI / 2]}
          >
            <coneGeometry args={[2.6, 15.0, 18, 1, true]} />
            <meshBasicMaterial
              color="#fef08a"
              transparent
              opacity={Math.min(0.24, headlightIntensity * 0.08)}
              side={THREE.DoubleSide}
              depthWrite={false}
            />
          </mesh>
        )}
        <pointLight
          position={[6.2, 2.3, 0]}
          color="#fef08a"
          intensity={headlightIntensity * 3.5}
          distance={26}
        />
        {/* Locomotive wheels */}
        {wheelOffsets.map((wx, wi) => (
          <group key={wi} position={[wx, 0.55, 0]}>
            <group rotation={[0, 0, -wheelAngle]}>
              <InkCylinder
                args={[0.55, 0.55, 0.15, 14]}
                position={[0, 0, 0.76]}
                rotation={[Math.PI / 2, 0, 0]}
                color="#475569"
                inkOutline={inkOutline}
              />
              <InkCylinder
                args={[0.55, 0.55, 0.15, 14]}
                position={[0, 0, -0.76]}
                rotation={[Math.PI / 2, 0, 0]}
                color="#475569"
                inkOutline={inkOutline}
              />
            </group>
          </group>
        ))}
      </group>
      {/* Coupled carriages */}
      {Array.from({ length: carriages }, (_, i) =>
        renderCarriage(i, -(i + 1) * (METRIC_SCALE.TRAIN_CAR_LENGTH + 0.3))
      )}
    </group>
  );
};

export const SignalTower: React.FC<{
  position: [number, number, number];
  signalState: "red" | "green" | "flicker" | "blackout";
  frame: number;
  inkOutline?: boolean;
}> = ({ position, signalState, frame, inkOutline = true }) => {
  const isFlickerOn = signalState === "flicker" && frame % 6 < 3;
  const redLit = signalState === "red" || isFlickerOn;
  const greenLit = signalState === "green";

  return (
    <group position={position}>
      {/* Concrete base */}
      <InkBox
        args={[0.7, 0.4, 0.7]}
        position={[0, 0.2, 0]}
        color="#64748b"
        inkOutline={inkOutline}
      />
      {/* 5.2m steel mast */}
      <InkCylinder
        args={[0.1, 0.15, METRIC_SCALE.SIGNAL_HEIGHT, 10]}
        position={[0, METRIC_SCALE.SIGNAL_HEIGHT / 2, 0]}
        color="#475569"
        inkOutline={inkOutline}
      />
      {/* Signal head box */}
      <InkBox
        args={[0.45, 1.15, 0.55]}
        position={[0, METRIC_SCALE.SIGNAL_HEIGHT - 0.5, 0.16]}
        color="#1e293b"
        inkOutline={inkOutline}
      />
      {/* Red lamp */}
      <mesh position={[0, METRIC_SCALE.SIGNAL_HEIGHT - 0.25, 0.45]}>
        <sphereGeometry args={[0.15, 12, 12]} />
        <meshStandardMaterial
          color={redLit ? "#ef4444" : "#3f1d1d"}
          emissive={redLit ? "#ef4444" : "#000000"}
          emissiveIntensity={redLit ? 2.4 : 0}
        />
      </mesh>
      {/* Green lamp */}
      <mesh position={[0, METRIC_SCALE.SIGNAL_HEIGHT - 0.72, 0.45]}>
        <sphereGeometry args={[0.15, 12, 12]} />
        <meshStandardMaterial
          color={greenLit ? "#22c55e" : "#143321"}
          emissive={greenLit ? "#22c55e" : "#000000"}
          emissiveIntensity={greenLit ? 2.2 : 0}
        />
      </mesh>
      {redLit && (
        <pointLight
          position={[0, METRIC_SCALE.SIGNAL_HEIGHT - 0.25, 0.7]}
          color="#ef4444"
          intensity={2.2}
          distance={8}
        />
      )}
    </group>
  );
};

export const SwitchLeverBox: React.FC<{
  position: [number, number, number];
  leverAngleDeg: number;
  inkOutline?: boolean;
}> = ({ position, leverAngleDeg, inkOutline = true }) => {
  const rad = ((leverAngleDeg - 35) * Math.PI) / 180;
  return (
    <group position={position}>
      {/* Rusted iron base */}
      <InkBox
        args={[0.55, 0.55, 0.45]}
        position={[0, 0.275, 0]}
        color="#78350f"
        inkOutline={inkOutline}
      />
      {/* Pivot lever arm */}
      <group position={[0, 0.48, 0]} rotation={[0, 0, rad]}>
        <InkCylinder
          args={[0.04, 0.045, METRIC_SCALE.LEVER_HEIGHT - 0.35, 10]}
          position={[0, (METRIC_SCALE.LEVER_HEIGHT - 0.35) / 2, 0]}
          color="#94a3b8"
          inkOutline={inkOutline}
        />
        {/* Heavy red counterweight ball */}
        <mesh position={[0, METRIC_SCALE.LEVER_HEIGHT - 0.32, 0]} castShadow>
          <sphereGeometry args={[0.14, 14, 14]} />
          <meshStandardMaterial color="#dc2626" roughness={0.45} />
        </mesh>
      </group>
    </group>
  );
};

export const PineTreeCluster: React.FC<{
  trees: Array<{ x: number; z: number; height: number }>;
  windStrength: number;
  frame: number;
  fps: number;
  inkOutline?: boolean;
}> = ({ trees, windStrength, frame, fps, inkOutline = true }) => {
  const t = frame / Math.max(1, fps);
  return (
    <group>
      {trees.map((tree, idx) => {
        const sway =
          Math.sin(t * 2.1 + idx * 1.4) * 0.045 * Math.max(0.1, windStrength);
        const h = tree.height;
        return (
          <group
            key={idx}
            position={[tree.x, 0, tree.z]}
            rotation={[sway * 0.5, 0, sway]}
          >
            {/* Trunk */}
            <InkCylinder
              args={[0.18, 0.28, h * 0.28, 8]}
              position={[0, h * 0.14, 0]}
              color="#451a03"
              inkOutline={inkOutline}
            />
            {/* Three lush pine tiers */}
            <InkCylinder
              args={[0.05, h * 0.24, h * 0.38, 9]}
              position={[0, h * 0.42, 0]}
              color="#14532d"
              inkOutline={inkOutline}
            />
            <InkCylinder
              args={[0.05, h * 0.19, h * 0.34, 9]}
              position={[0, h * 0.64, 0]}
              color="#166534"
              inkOutline={inkOutline}
            />
            <InkCylinder
              args={[0.02, h * 0.14, h * 0.28, 9]}
              position={[0, h * 0.84, 0]}
              color="#15803d"
              inkOutline={inkOutline}
            />
          </group>
        );
      })}
    </group>
  );
};

export const StationCanopy: React.FC<{
  inkOutline?: boolean;
}> = ({ inkOutline = true }) => (
  <group position={[0, 0, 5.4]}>
    {/* Elevated 1.05m platform */}
    <InkBox
      args={[28, METRIC_SCALE.PLATFORM_HEIGHT, 7.2]}
      position={[0, METRIC_SCALE.PLATFORM_HEIGHT / 2, 0]}
      color="#94a3b8"
      inkOutline={inkOutline}
      pattern="stone"
      patternRepeat={[14, 4]}
    />
    {/* 4.6m pitched roof canopy (posts kept clear of x=0 center sightline) */}
    {[-6.5, -3.2, 3.2, 6.5].map((px, i) => (
      <InkCylinder
        key={i}
        args={[0.12, 0.14, METRIC_SCALE.CANOPY_HEIGHT - METRIC_SCALE.PLATFORM_HEIGHT, 10]}
        position={[px, METRIC_SCALE.PLATFORM_HEIGHT + 1.75, 0.6]}
        color="#334155"
        inkOutline={inkOutline}
      />
    ))}
    <InkBox
      args={[16, 0.28, 4.8]}
      position={[0, METRIC_SCALE.CANOPY_HEIGHT, -0.5]}
      rotation={[0.08, 0, 0]}
      color="#475569"
      inkOutline={inkOutline}
    />
    {/* Warm hanging globe lamps */}
    {[-4.2, 4.2].map((lx, i) => (
      <group key={i} position={[lx, METRIC_SCALE.CANOPY_HEIGHT - 0.55, -0.8]}>
        <mesh>
          <sphereGeometry args={[0.24, 12, 12]} />
          <meshStandardMaterial
            color="#fef08a"
            emissive="#f59e0b"
            emissiveIntensity={2.0}
          />
        </mesh>
        <pointLight color="#fbbf24" intensity={2.4} distance={10} />
      </group>
    ))}
    {/* Station nameboard */}
    <InkBox
      args={[3.2, 0.72, 0.16]}
      position={[0, METRIC_SCALE.CANOPY_HEIGHT - 0.45, -2.1]}
      color="#1e3a8a"
      inkOutline={inkOutline}
    />
  </group>
);

export const LandslideMound: React.FC<{
  position?: [number, number, number];
  inkOutline?: boolean;
}> = ({ position = [0, 0, -3.2], inkOutline = true }) => (
  <group position={position}>
    {/* Massive 3.5m mud & boulder wall burying Track 2 */}
    <InkBox
      args={[8.5, 2.2, 4.6]}
      position={[0, 1.1, 0]}
      rotation={[0.06, 0.04, -0.05]}
      color="#78350f"
      inkOutline={inkOutline}
      pattern="mud"
      patternRepeat={[4, 2]}
    />
    <InkBox
      args={[5.4, 2.8, 3.6]}
      position={[-1.2, 1.9, -0.4]}
      rotation={[-0.12, 0.18, 0.08]}
      color="#57534e"
      inkOutline={inkOutline}
      pattern="mud"
      patternRepeat={[3, 2]}
    />
    <InkBox
      args={[4.2, 3.4, 3.2]}
      position={[1.4, 1.7, -0.6]}
      rotation={[0.08, -0.15, -0.1]}
      color="#44403c"
      inkOutline={inkOutline}
      pattern="mud"
      patternRepeat={[3, 2]}
    />
    {/* Broken warning barricade */}
    <InkBox
      args={[2.4, 0.22, 0.12]}
      position={[2.4, 0.65, 2.1]}
      rotation={[0, -0.35, 0.22]}
      color="#ef4444"
      inkOutline={inkOutline}
    />
  </group>
);

export const Sparks3D: React.FC<{
  origin: [number, number, number];
  active: boolean;
  frame: number;
}> = ({ origin, active, frame }) => {
  if (!active) return null;
  return (
    <group position={origin}>
      {Array.from({ length: 18 }, (_, i) => {
        const angle = (i / 18) * Math.PI * 2 + (frame % 7) * 0.2;
        const dist = 0.25 + ((i * 17 + frame * 3) % 10) * 0.14;
        const up = Math.abs(Math.sin(i * 1.9 + frame * 0.4)) * 1.1;
        return (
          <mesh
            key={i}
            position={[Math.cos(angle) * dist, up, Math.sin(angle) * dist]}
          >
            <sphereGeometry args={[0.055, 6, 6]} />
            <meshBasicMaterial color={i % 2 === 0 ? "#fde047" : "#fb923c"} />
          </mesh>
        );
      })}
      <pointLight color="#fb923c" intensity={4.0} distance={7} />
    </group>
  );
};
