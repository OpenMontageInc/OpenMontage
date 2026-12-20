import React, { useMemo } from "react";
import type { StickmanCast } from "../../lib/schema.ts";
import { getPbrTextureSet } from "../pbrTextures.ts";
import { Stickman3D } from "../Stickman3D.tsx";
import { CabinSeatBenchV3, HangingLampV3 } from "../library/ArchitectureParts.tsx";
import type { WorldRenderProps } from "./RailwayWorld.tsx";

const PASSENGER_CASTS: StickmanCast[] = [
  {
    id: "p_sleep",
    name: "Hành khách ngủ",
    heightM: 1.68,
    build: "regular",
    skinColor: "#fcd5b5",
    hairStyle: "short",
    hairColor: "#1f2937",
    hat: "flat_cap",
    outfitPrimary: "#334155",
    outfitSecondary: "#94a3b8",
    pantsColor: "#1e293b",
    vestStyle: "jacket",
    glasses: false,
  },
  {
    id: "p_mother",
    name: "Mẹ bế con",
    heightM: 1.64,
    build: "slim",
    skinColor: "#fde68a",
    hairStyle: "bun",
    hairColor: "#0f172a",
    hat: "none",
    outfitPrimary: "#be185d",
    outfitSecondary: "#fbcfe8",
    pantsColor: "#312e81",
    vestStyle: "dress",
    glasses: false,
  },
  {
    id: "p_man",
    name: "Khách tàu",
    heightM: 1.72,
    build: "stout",
    skinColor: "#fcd5b5",
    hairStyle: "short",
    hairColor: "#374151",
    hat: "none",
    outfitPrimary: "#047857",
    outfitSecondary: "#fcd34d",
    pantsColor: "#1e293b",
    vestStyle: "vest",
    glasses: true,
  },
];

export const TrainCabinWorld: React.FC<WorldRenderProps> = ({
  globalFrame,
  fps,
  styleMode,
}) => {
  const t = globalFrame / Math.max(1, fps);
  const swayZ = Math.sin(t * 3.8) * 0.012;
  const floorWood = useMemo(() => getPbrTextureSet("wood_plank", "#78350f", 2, 8), []);
  const wallWood = useMemo(() => getPbrTextureSet("wood_plank", "#92400e", 8, 1), []);
  const creamWall = useMemo(() => getPbrTextureSet("plaster_wall", "#fef3c7", 6, 2), []);

  return (
    <group rotation={[0, 0, swayZ]}>
      {/* Wood-planked floor (2.9m wide x 12m long) */}
      <mesh position={[0, -0.07, -1.5]} receiveShadow>
        <boxGeometry args={[2.9, 0.14, 12.0]} />
        <meshStandardMaterial
          map={floorWood.map}
          bumpMap={floorWood.bumpMap}
          roughnessMap={floorWood.roughnessMap}
          bumpScale={0.07}
          roughness={0.78}
        />
      </mesh>

      {/* Lower wainscoting side walls */}
      <mesh position={[-1.45, 0.56, -1.5]} receiveShadow>
        <boxGeometry args={[0.14, 1.12, 12.0]} />
        <meshStandardMaterial map={wallWood.map} bumpMap={wallWood.bumpMap} bumpScale={0.06} roughness={0.76} />
      </mesh>
      <mesh position={[1.45, 0.56, -1.5]} receiveShadow>
        <boxGeometry args={[0.14, 1.12, 12.0]} />
        <meshStandardMaterial map={wallWood.map} bumpMap={wallWood.bumpMap} bumpScale={0.06} roughness={0.76} />
      </mesh>

      {/* Upper cream-panel walls & window pillars/mullions */}
      <mesh position={[-1.45, 2.38, -1.5]}>
        <boxGeometry args={[0.14, 0.68, 12.0]} />
        <meshStandardMaterial map={creamWall.map} bumpMap={creamWall.bumpMap} bumpScale={0.03} roughness={0.82} />
      </mesh>
      <mesh position={[1.45, 2.38, -1.5]}>
        <boxGeometry args={[0.14, 0.68, 12.0]} />
        <meshStandardMaterial map={creamWall.map} bumpMap={creamWall.bumpMap} bumpScale={0.03} roughness={0.82} />
      </mesh>

      {/* Window mullions & passing night-sky backdrop outside */}
      {[-5.2, -3.2, -1.2, 0.8, 2.8].map((wz, idx) => (
        <group key={idx} position={[0, 1.58, wz]}>
          <mesh position={[-1.44, 0, 0]}>
            <boxGeometry args={[0.18, 0.96, 0.24]} />
            <meshStandardMaterial map={wallWood.map} roughness={0.72} />
          </mesh>
          <mesh position={[1.44, 0, 0]}>
            <boxGeometry args={[0.18, 0.96, 0.24]} />
            <meshStandardMaterial map={wallWood.map} roughness={0.72} />
          </mesh>
        </group>
      ))}
      <mesh position={[-1.62, 1.58, -1.5]}>
        <boxGeometry args={[0.04, 1.0, 12.0]} />
        <meshBasicMaterial color="#0f172a" />
      </mesh>
      <mesh position={[1.62, 1.58, -1.5]}>
        <boxGeometry args={[0.04, 1.0, 12.0]} />
        <meshBasicMaterial color="#0f172a" />
      </mesh>

      {/* Arched ceiling */}
      <mesh position={[0, 2.75, -1.5]}>
        <boxGeometry args={[3.0, 0.16, 12.0]} />
        <meshStandardMaterial map={creamWall.map} roughness={0.85} />
      </mesh>

      {/* Enclosed rear bulkhead end-wall & glass corridor door (eliminates black void) */}
      <group position={[0, 1.38, -7.2]}>
        <mesh receiveShadow>
          <boxGeometry args={[2.9, 2.76, 0.18]} />
          <meshStandardMaterial map={wallWood.map} bumpMap={wallWood.bumpMap} bumpScale={0.06} roughness={0.78} />
        </mesh>
        <mesh position={[0, -0.18, 0.1]}>
          <boxGeometry args={[0.88, 2.15, 0.06]} />
          <meshStandardMaterial color="#451a03" roughness={0.72} />
        </mesh>
        <mesh position={[0, 0.28, 0.13]}>
          <boxGeometry args={[0.58, 0.88, 0.02]} />
          <meshStandardMaterial color="#1e293b" metalness={0.2} roughness={0.2} />
        </mesh>
      </group>

      {/* Overhead chrome luggage racks */}
      {([-1.18, 1.18] as const).map((rx, idx) => (
        <mesh key={idx} position={[rx, 2.12, -1.5]} rotation={[Math.PI / 2, 0, 0]}>
          <cylinderGeometry args={[0.025, 0.025, 11.4, 8]} />
          <meshStandardMaterial color="#cbd5e1" metalness={0.82} roughness={0.24} />
        </mesh>
      ))}

      {/* Brass-mounted glowing ceiling globes */}
      {[-4.2, -1.6, 1.0].map((lz, idx) => (
        <group key={idx} position={[0, 2.52, lz]}>
          <HangingLampV3 glow={1.8} />
          <pointLight color="#fed7aa" intensity={2.4} distance={6.5} />
        </group>
      ))}

      {/* Upholstered passenger seats with backrests & wooden top rails */}
      {[-4.2, -2.4, -0.6, 1.2].map((sz, i) => (
        <group key={i} position={[0, 0, sz]}>
          <CabinSeatBenchV3 position={[-0.88, 0, 0]} cushionColor="#14532d" />
          <CabinSeatBenchV3 position={[0.88, 0, 0]} cushionColor="#14532d" />
        </group>
      ))}

      {/* Animated Stickman3D passenger crowd */}
      <Stickman3D
        cast={PASSENGER_CASTS[0]}
        actor={{
          castId: "p_sleep",
          position: [-0.85, 0, 1.28],
          rotationY: Math.PI,
          action: "sit_sleeping",
          expression: "sleeping",
          prop: "none",
          isSpeaking: false,
          lookAtCamera: false,
        }}
        frame={globalFrame}
        fps={fps}
        styleMode={styleMode}
        seed={11}
      />
      <Stickman3D
        cast={PASSENGER_CASTS[1]}
        actor={{
          castId: "p_mother",
          position: [0.85, 0, -0.52],
          rotationY: -0.25,
          action: "hold_baby",
          expression: "relieved",
          prop: "baby_bundle",
          isSpeaking: false,
          lookAtCamera: false,
        }}
        frame={globalFrame}
        fps={fps}
        styleMode={styleMode}
        seed={23}
      />
      <Stickman3D
        cast={PASSENGER_CASTS[2]}
        actor={{
          castId: "p_man",
          position: [-0.88, 0, -2.32],
          rotationY: 0.25,
          action: "sit_calm",
          expression: "happy",
          prop: "none",
          isSpeaking: false,
          lookAtCamera: false,
        }}
        frame={globalFrame}
        fps={fps}
        styleMode={styleMode}
        seed={31}
      />
      <Stickman3D
        cast={PASSENGER_CASTS[0]}
        actor={{
          castId: "p_sleep2",
          position: [0.88, 0, -4.08],
          rotationY: -0.2,
          action: "sit_calm",
          expression: "neutral",
          prop: "book",
          isSpeaking: false,
          lookAtCamera: false,
        }}
        frame={globalFrame}
        fps={fps}
        styleMode={styleMode}
        seed={47}
      />
    </group>
  );
};
