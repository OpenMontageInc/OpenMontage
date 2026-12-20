import React from "react";
import type { LightingPreset } from "../lib/schema.ts";

export interface LightingRigProps {
  preset: LightingPreset;
  frame: number;
  fps: number;
  lightningIntensity?: number;
}

interface PresetConfig {
  bg: string;
  fogColor: string;
  fogNear: number;
  fogFar: number;
  ambient: number;
  hemiSky: string;
  hemiGround: string;
  hemiIntensity: number;
  keyColor: string;
  keyIntensity: number;
  keyPos: [number, number, number];
  rimColor: string;
  rimIntensity: number;
  rimPos: [number, number, number];
}

const PRESETS: Record<LightingPreset, PresetConfig> = {
  storm_night: {
    bg: "#111b2e",
    fogColor: "#16243d",
    fogNear: 14,
    fogFar: 62,
    ambient: 0.72,
    hemiSky: "#47699e",
    hemiGround: "#1e293b",
    hemiIntensity: 0.75,
    keyColor: "#cbd5e1",
    keyIntensity: 2.3,
    keyPos: [7, 12, 8],
    rimColor: "#60a5fa",
    rimIntensity: 1.5,
    rimPos: [-7, 6, -8],
  },
  warm_station: {
    bg: "#182338",
    fogColor: "#1e293b",
    fogNear: 16,
    fogFar: 68,
    ambient: 0.78,
    hemiSky: "#64748b",
    hemiGround: "#332920",
    hemiIntensity: 0.8,
    keyColor: "#fed7aa",
    keyIntensity: 2.6,
    keyPos: [5, 10, 7],
    rimColor: "#93c5fd",
    rimIntensity: 1.3,
    rimPos: [-6, 6, -6],
  },
  cabin_warm: {
    bg: "#1a1412",
    fogColor: "#241914",
    fogNear: 10,
    fogFar: 32,
    ambient: 0.95,
    hemiSky: "#fde68a",
    hemiGround: "#451a03",
    hemiIntensity: 0.85,
    keyColor: "#ffedd5",
    keyIntensity: 2.5,
    keyPos: [0, 3.2, 2.5],
    rimColor: "#fb923c",
    rimIntensity: 1.1,
    rimPos: [-2.5, 2.4, -4],
  },
  golden_relief: {
    bg: "#2d2538",
    fogColor: "#5c4a5e",
    fogNear: 18,
    fogFar: 75,
    ambient: 0.9,
    hemiSky: "#fdba74",
    hemiGround: "#3b2f4a",
    hemiIntensity: 0.95,
    keyColor: "#ffedd5",
    keyIntensity: 2.9,
    keyPos: [9, 8, 6],
    rimColor: "#fbbf24",
    rimIntensity: 1.7,
    rimPos: [-7, 5, -7],
  },
  day_bright: {
    bg: "#7dd3fc",
    fogColor: "#bae6fd",
    fogNear: 20,
    fogFar: 85,
    ambient: 1.0,
    hemiSky: "#e0f2fe",
    hemiGround: "#78716c",
    hemiIntensity: 0.95,
    keyColor: "#fffbeb",
    keyIntensity: 2.8,
    keyPos: [8, 14, 9],
    rimColor: "#93c5fd",
    rimIntensity: 1.0,
    rimPos: [-8, 6, -7],
  },
  dramatic_court: {
    bg: "#18181b",
    fogColor: "#27272a",
    fogNear: 14,
    fogFar: 55,
    ambient: 0.72,
    hemiSky: "#e4e4e7",
    hemiGround: "#292524",
    hemiIntensity: 0.7,
    keyColor: "#fef3c7",
    keyIntensity: 2.9,
    keyPos: [4, 11, 6],
    rimColor: "#60a5fa",
    rimIntensity: 1.5,
    rimPos: [-5, 5, -6],
  },
};

export const LightingRig: React.FC<LightingRigProps> = ({
  preset,
  lightningIntensity = 0,
}) => {
  const cfg = PRESETS[preset] ?? PRESETS.storm_night;
  const boost = Math.max(0, lightningIntensity) * 2.2;

  return (
    <>
      <color attach="background" args={[cfg.bg]} />
      <fog attach="fog" args={[cfg.fogColor, cfg.fogNear, cfg.fogFar]} />
      <ambientLight intensity={cfg.ambient + boost * 0.45} />
      <hemisphereLight
        args={[cfg.hemiSky, cfg.hemiGround, cfg.hemiIntensity + boost * 0.3]}
      />
      <directionalLight
        position={cfg.keyPos}
        intensity={cfg.keyIntensity + boost}
        color={lightningIntensity > 0.25 ? "#e0f2fe" : cfg.keyColor}
        castShadow
        shadow-mapSize-width={2048}
        shadow-mapSize-height={2048}
        shadow-camera-near={0.5}
        shadow-camera-far={45}
        shadow-camera-left={-12}
        shadow-camera-right={12}
        shadow-camera-top={12}
        shadow-camera-bottom={-12}
        shadow-normalBias={0.03}
        shadow-bias={-0.0003}
      />
      <directionalLight
        position={cfg.rimPos}
        intensity={cfg.rimIntensity}
        color={cfg.rimColor}
      />
    </>
  );
};
