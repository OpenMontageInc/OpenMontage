import React from "react";
import type { StickmanCast } from "../../lib/schema.ts";
import { Stickman3D } from "../Stickman3D.tsx";
import { InkBox } from "./RailwayParts.tsx";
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
  const inkOutline = styleMode === "painted";
  const t = globalFrame / Math.max(1, fps);
  // Gentle deterministic cabin sway
  const swayZ = Math.sin(t * 3.8) * 0.014;

  return (
    <group rotation={[0, 0, swayZ]}>
      {/* Wooden floor (2.9m wide x 11m long) */}
      <InkBox
        args={[2.9, 0.14, 12.0]}
        position={[0, -0.07, -1.5]}
        color="#78350f"
        inkOutline={inkOutline}
        pattern="wood"
        patternRepeat={[2, 8]}
      />
      {/* Side walls with window framing */}
      <InkBox
        args={[0.14, 1.15, 12.0]}
        position={[-1.45, 0.58, -1.5]}
        color="#92400e"
        inkOutline={inkOutline}
        pattern="wood"
        patternRepeat={[8, 1]}
      />
      <InkBox
        args={[0.14, 1.15, 12.0]}
        position={[1.45, 0.58, -1.5]}
        color="#92400e"
        inkOutline={inkOutline}
        pattern="wood"
        patternRepeat={[8, 1]}
      />
      {/* Upper walls & ceiling */}
      <InkBox
        args={[0.14, 0.65, 12.0]}
        position={[-1.45, 2.38, -1.5]}
        color="#78350f"
        inkOutline={inkOutline}
      />
      <InkBox
        args={[0.14, 0.65, 12.0]}
        position={[1.45, 2.38, -1.5]}
        color="#78350f"
        inkOutline={inkOutline}
      />
      <InkBox
        args={[3.0, 0.16, 12.0]}
        position={[0, 2.75, -1.5]}
        color="#451a03"
        inkOutline={inkOutline}
      />

      {/* Glowing warm ceiling globe lamps */}
      {[-3.8, -1.4, 1.0].map((lz, idx) => (
        <group key={idx} position={[0, 2.52, lz]}>
          <mesh>
            <sphereGeometry args={[0.16, 12, 12]} />
            <meshStandardMaterial
              color="#fef9c3"
              emissive="#fbbf24"
              emissiveIntensity={2.0}
            />
          </mesh>
          <pointLight color="#fed7aa" intensity={2.2} distance={6.5} />
        </group>
      ))}

      {/* Two rows of upholstered passenger benches */}
      {[-4.2, -2.4, -0.6, 1.2].map((sz, i) => (
        <group key={i} position={[0, 0, sz]}>
          <InkBox
            args={[0.92, 0.44, 0.55]}
            position={[-0.88, 0.22, 0]}
            color="#991b1b"
            inkOutline={inkOutline}
          />
          <InkBox
            args={[0.92, 0.44, 0.55]}
            position={[0.88, 0.22, 0]}
            color="#991b1b"
            inkOutline={inkOutline}
          />
        </group>
      ))}

      {/* Animated Stickman3D passenger crowd */}
      <Stickman3D
        cast={PASSENGER_CASTS[0]}
        actor={{
          castId: "p_sleep",
          position: [-0.85, 0, 1.15],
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
          position: [0.85, 0, -0.65],
          rotationY: -0.35,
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
          position: [-0.88, 0, -2.45],
          rotationY: 0.3,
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
          position: [0.88, 0, -4.2],
          rotationY: -0.25,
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
