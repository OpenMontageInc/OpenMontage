import React from "react";
import type { StoryShot } from "../../lib/schema.ts";
import {
  ExpressTrain,
  LandslideMound,
  PineTreeCluster,
  SignalTower,
  Sparks3D,
  StationCanopy,
  SwitchLeverBox,
  TrackBed,
} from "./RailwayParts.tsx";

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
  styleMode,
}) => {
  const inkOutline = styleMode === "painted";
  const prog =
    shotDurationFrames <= 1
      ? 0
      : Math.min(1, Math.max(0, shotLocalFrame / (shotDurationFrames - 1)));
  const globalSec = globalFrame / Math.max(1, fps);
  const ws = shot.worldState ?? {};

  // Train position & wheel distance
  const trainRange = ws.trainProgress ?? [-38, -38];
  const trainX = trainRange[0] + (trainRange[1] - trainRange[0]) * prog;
  const distanceM = Math.abs(trainX - trainRange[0]) + globalSec * 2;
  const showTrain =
    ws.trainProgress !== undefined || shot.worldPreset === "railway_track";

  // Signal state (supports blackout at timestamp)
  let signalState = ws.signalState ?? "red";
  if (
    ws.signalBlackoutAtSec !== undefined &&
    globalSec >= ws.signalBlackoutAtSec
  ) {
    signalState = "blackout";
  }

  // Switch lever angle & blade rotation
  const leverRange = ws.leverAngle ?? [0, 0];
  const leverAngleDeg =
    leverRange[0] + (leverRange[1] - leverRange[0]) * prog;
  const switchAngleRad =
    ws.switchTrack === "safe" ||
    (ws.switchSnapAtSec !== undefined && globalSec >= ws.switchSnapAtSec)
      ? 0.09
      : 0;

  // Sparks window (around sparksAtSec +/- 0.45s)
  const sparksActive =
    ws.sparksAtSec !== undefined &&
    Math.abs(globalSec - ws.sparksAtSec) <= 0.45;
  const sparksOrigin: [number, number, number] =
    shot.worldPreset === "railway_station" ? [-3.5, 4.4, -2.5] : [0.2, 0.28, 0];

  return (
    <group>
      {/* Main Track 1 (safe) and Track 2 (landslide track) */}
      <TrackBed
        length={90}
        zOffset={0}
        switchAngleRad={switchAngleRad}
        inkOutline={inkOutline}
      />
      <TrackBed length={90} zOffset={-3.6} inkOutline={inkOutline} />

      {/* Tall 6-8.5m forest pines */}
      <PineTreeCluster
        trees={STATION_TREES}
        windStrength={shot.weather.windStrength}
        frame={globalFrame}
        fps={fps}
        inkOutline={inkOutline}
      />

      {/* Station canopy & signal tower */}
      {shot.worldPreset === "railway_station" && (
        <>
          <StationCanopy inkOutline={inkOutline} />
          <SignalTower
            position={[-3.5, 0, -2.5]}
            signalState={signalState}
            frame={globalFrame}
            inkOutline={inkOutline}
          />
        </>
      )}

      {/* Switch lever box */}
      {shot.worldPreset === "railway_switch" && (
        <SwitchLeverBox
          position={[-0.9, 0, 1.55]}
          leverAngleDeg={leverAngleDeg}
          inkOutline={inkOutline}
        />
      )}

      {/* Landslide mound on Track 2 */}
      {(shot.worldPreset === "railway_landslide" ||
        (ws.landslideSeverity ?? 0) > 0) && (
        <LandslideMound position={[2.0, 0, -3.6]} inkOutline={inkOutline} />
      )}

      {/* Express Train */}
      {showTrain && (
        <ExpressTrain
          positionX={trainX}
          positionZ={0}
          distanceM={distanceM}
          headlightIntensity={ws.headlightIntensity ?? 2.4}
          inkOutline={inkOutline}
          carriages={2}
        />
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
