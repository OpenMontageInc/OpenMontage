import React from "react";
import { AbsoluteFill, useCurrentFrame, useVideoConfig } from "remotion";
import { ThreeCanvas } from "@remotion/three";
import { CaptionOverlay } from "../components/CaptionOverlay";
import { SceneStage } from "../components/SceneStage";
import type { C3DSceneProps } from "../lib/schema";

export const PaintedShort: React.FC<C3DSceneProps> = (props) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();

  return (
    <AbsoluteFill style={{ backgroundColor: props.palette.background }}>
      <ThreeCanvas
        width={width}
        height={height}
        shadows
        camera={{ position: props.camera.position, fov: props.camera.fov }}
      >
        <SceneStage props={props} frame={frame} styleMode="painted" />
      </ThreeCanvas>
      <CaptionOverlay captions={props.captions} fallbackText={props.captionText} />
    </AbsoluteFill>
  );
};
