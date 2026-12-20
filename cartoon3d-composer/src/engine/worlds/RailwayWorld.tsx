import React, { useMemo } from "react";
import type { StoryShot } from "../../lib/schema.ts";
import { getPbrTextureSet } from "../pbrTextures.ts";
import { SkyDome } from "../SkyDome.tsx";
import { LandslideMoundV3, PineForestCluster } from "../library/FoliageParts.tsx";
import { ExpressTrainV3 } from "../library/VehicleParts.tsx";
import {
  SignalTowerV3,
  StationCanopyV3,
  SwitchLeverV3,
  TrackBedV3,
} from "../library/ArchitectureParts.tsx";
import { Sparks3D } from "./RailwayParts.tsx";

export interface WorldRenderProps {
  shot: StoryShot;
  shotLocalFrame: number;
  shotDurationFrames: number;
  globalFrame: number;
  fps: number;
  styleMode: "painted" | "diorama" | "pbr";
}

const STATION_TREES = [
  { x: -12, z: -8, height: 6.5 },
  { x: -7, z: -10, height: 7.8 },
  { x: 0, z: -11, height: 8.2 },
  { x: 7, z: -9, height: 6.8 },
  { x: 13, z: -8, height: 7.4 },
  { x: -15, z: 11, height: 6.0 },
  { x: 15, z: 11, height: 7.0 },
];

export const RailwayWorld: React.FC<WorldRenderProps> = ({
  shot,
  shotLocalFrame,
  shotDurationFrames,
  globalFrame,
  fps,
}) => {
  const prog =
    shotDurationFrames <= 1
      ? 0
      : Math.min(1, Math.max(0, shotLocalFrame / (shotDurationFrames - 1)));
  const globalSec = globalFrame / Math.max(1, fps);
  const ws = shot.worldState ?? {};
  const soilPbr = useMemo(() => getPbrTextureSet("soil_bumpy", "#263322", 16, 16), []);

  const trainRange = ws.trainProgress ?? [-38, -38];
  const trainX = trainRange[0] + (trainRange[1] - trainRange[0]) * prog;
  const speedKmh = ws.trainSpeedKmh ?? 80;
  const showTrain =
    ws.trainProgress !== undefined || shot.worldPreset === "railway_track";

  let signalState = ws.signalState ?? "red";
  if (
    ws.signalBlackoutAtSec !== undefined &&
    globalSec >= ws.signalBlackoutAtSec
  ) {
    signalState = "blackout";
  }

  const leverRange = ws.leverAngle ?? [0, 0];
  const leverAngleDeg =
    leverRange[0] + (leverRange[1] - leverRange[0]) * prog;
  const switchSnap =
    ws.switchTrack === "safe" ||
    (ws.switchSnapAtSec !== undefined && globalSec >= ws.switchSnapAtSec)
      ? 1
      : 0;

  const sparksActive =
    ws.sparksAtSec !== undefined &&
    Math.abs(globalSec - ws.sparksAtSec) <= 0.45;
  const sparksOrigin: [number, number, number] =
    shot.worldPreset === "railway_station" ? [-3.5, 4.4, -2.5] : [0.2, 0.28, 0];

  return (
    <group>
      <SkyDome preset={shot.lightingPreset} frame={globalFrame} fps={fps} />

      {/* Ground terrain plane */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -0.02, 0]} receiveShadow>
        <planeGeometry args={[120, 120]} />
        <meshStandardMaterial
          map={soilPbr.map}
          bumpMap={soilPbr.bumpMap}
          roughnessMap={soilPbr.roughnessMap}
          bumpScale={soilPbr.defaultBumpScale}
          roughness={0.92}
        />
      </mesh>

      {/* Main Track 1 (safe, along X) and Track 2 (landslide track, along X) */}
      <group position={[0, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
        <TrackBedV3 switchSnap={switchSnap} />
      </group>
      <group position={[0, 0, -3.6]} rotation={[0, Math.PI / 2, 0]}>
        <TrackBedV3 switchSnap={0} />
      </group>

      {/* Organic 6-8.5m forest pines */}
      <PineForestCluster
        trees={STATION_TREES}
        windStrength={shot.weather.windStrength}
        frame={globalFrame}
        fps={fps}
      />

      {/* Station canopy & signal tower */}
      {shot.worldPreset === "railway_station" && (
        <>
          <group position={[0, 0, 5.4]} rotation={[0, -Math.PI / 2, 0]}>
            <StationCanopyV3 position={[0, 0, 0]} />
          </group>
          <SignalTowerV3
            position={[-3.5, 0, -2.5]}
            signalState={signalState}
            frame={globalFrame}
          />
        </>
      )}

      {/* Switch lever box */}
      {shot.worldPreset === "railway_switch" && (
        <SwitchLeverV3
          position={[-0.9, 0, 1.55]}
          leverAngleDeg={leverAngleDeg - 35}
        />
      )}

      {/* Landslide mound on Track 2 */}
      {(shot.worldPreset === "railway_landslide" ||
        (ws.landslideSeverity ?? 0) > 0) && (
        <LandslideMoundV3 position={[2.0, 0, -3.6]} />
      )}

      {/* Express Train oriented along +X */}
      {showTrain && (
        <group position={[trainX, 0, 0]} rotation={[0, Math.PI / 2, 0]}>
          <ExpressTrainV3
            trainZ={0}
            headlightIntensity={ws.headlightIntensity ?? 2.6}
            speedKmh={speedKmh}
            frame={globalFrame}
            fps={fps}
          />
        </group>
      )}

      {/* 3D Sparks burst */}
      <Sparks3D
        origin={sparksOrigin}
        active={sparksActive}
        frame={globalFrame}
      />
    </group>
  );
};
