import React from "react";
import { ThreeCanvas } from "@remotion/three";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import type { C3DStorySpec, RigTuple } from "../lib/schema.ts";
import { CaptionOverlay } from "../components/CaptionOverlay.tsx";
import { LightingRig } from "../engine/LightingRig.tsx";
import { CameraRig } from "../engine/CameraRig.tsx";
import { Stickman3D } from "../engine/Stickman3D.tsx";
import { RemotionVfxLayer } from "../engine/RemotionVfxLayer.tsx";
import { computeLightningBoost, resolveActiveShot } from "../engine/vfxMath.ts";
import { getWorldGroundY, resolveWorldComponent } from "../engine/worlds/index.ts";

function sliceShotRigTuples(
  spec: C3DStorySpec,
  shotStartSec: number,
  shotEndSec: number,
  fps: number
): RigTuple[] {
  const tuples: RigTuple[] = [];
  for (const w of spec.captions.words) {
    if (w.end_sec < shotStartSec || w.start_sec > shotEndSec) continue;
    const clean = w.word.replace(/[^\p{L}\p{N}]/gu, "");
    if (!clean) continue;
    const relStartFrame = Math.max(0, Math.round((w.start_sec - shotStartSec) * fps));
    const lenFrames = Math.max(1, Math.round((w.end_sec - w.start_sec) * fps));
    const stress = /[!?]/.test(w.word) ? 1.2 : 0.85;
    tuples.push([relStartFrame, lenFrames, stress]);
  }
  return tuples;
}

export const StoryShort3D: React.FC<C3DStorySpec> = (props) => {
  const frame = useCurrentFrame();
  const { width, height, fps } = useVideoConfig();
  const globalSec = frame / Math.max(1, fps);

  const { shot: activeShot, localSec } = resolveActiveShot(props.shots, globalSec);
  const shotStartFrame = Math.round(activeShot.start_sec * fps);
  const shotEndFrame = Math.max(
    shotStartFrame + 1,
    Math.round(activeShot.end_sec * fps)
  );
  const shotDurationFrames = shotEndFrame - shotStartFrame;
  const shotLocalFrame = Math.max(
    0,
    Math.min(shotDurationFrames - 1, frame - shotStartFrame)
  );
  const shotProgress =
    shotDurationFrames <= 1 ? 0 : shotLocalFrame / (shotDurationFrames - 1);

  const lightningIntensity = computeLightningBoost(props.vfxEvents, globalSec);
  const WorldComponent = resolveWorldComponent(
    activeShot.worldPreset,
    activeShot.customSetId
  );

  const rigTuples =
    activeShot.rigTuples.length > 0
      ? activeShot.rigTuples
      : sliceShotRigTuples(props, activeShot.start_sec, activeShot.end_sec, fps);

  const leverProgress =
    activeShot.worldState?.leverAngle !== undefined
      ? Math.min(1, Math.max(0, shotProgress))
      : 0.5;

  return (
    <AbsoluteFill style={{ backgroundColor: "#0f172a" }}>
      <ThreeCanvas width={width} height={height} shadows dpr={[1, 2]}>
        <LightingRig
          preset={activeShot.lightingPreset}
          frame={frame}
          fps={fps}
          lightningIntensity={lightningIntensity}
        />
        <CameraRig
          camera={activeShot.camera}
          shotLocalFrame={shotLocalFrame}
          shotDurationFrames={shotDurationFrames}
          fps={fps}
          vfxEvents={props.vfxEvents}
          globalSec={globalSec}
        />
        <WorldComponent
          shot={activeShot}
          shotLocalFrame={shotLocalFrame}
          shotDurationFrames={shotDurationFrames}
          globalFrame={frame}
          fps={fps}
          styleMode={props.styleMode}
        />
        {activeShot.actors.map((actor, idx) => {
          const castDef = props.cast[actor.castId];
          if (!castDef) return null;
          const groundY = getWorldGroundY(
            activeShot.worldPreset,
            actor.position[0],
            actor.position[2]
          );
          return (
            <Stickman3D
              key={`${activeShot.id}-${actor.castId}-${idx}`}
              cast={castDef}
              actor={actor}
              frame={shotLocalFrame}
              fps={fps}
              styleMode={props.styleMode}
              rigTuples={rigTuples}
              leverProgress={leverProgress}
              groundY={groundY}
              shotProgress={shotProgress}
              seed={idx + 1 + Math.round(localSec * 0)}
            />
          );
        })}
      </ThreeCanvas>

      <RemotionVfxLayer
        activeShot={activeShot}
        shotLocalFrame={shotLocalFrame}
        globalFrame={frame}
        fps={fps}
        vfxEvents={props.vfxEvents}
      />

      <CaptionOverlay captions={props.captions} />
    </AbsoluteFill>
  );
};
