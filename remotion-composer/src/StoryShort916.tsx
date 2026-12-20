import React from "react";
import {
  AbsoluteFill,
  Audio,
  CalculateMetadataFunction,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
} from "remotion";
import { CaptionOverlay, WordCaption } from "./components/CaptionOverlay";

export type StorySceneKind = "image" | "video";

export interface StorySceneItem {
  kind: StorySceneKind;
  file: string;
  startFrame: number;
  durationInFrames: number;
  zoom?: number;
}

export interface StoryShort916Props {
  [key: string]: unknown;
  scenes: StorySceneItem[];
  words: WordCaption[];
  audioFile?: string;
  captionsEnabled: boolean;
  fps: number;
  durationInFrames: number;
}

const VIETNAMESE_FONT_STACK =
  "'Be Vietnam Pro', 'Inter', 'Segoe UI', 'Noto Sans', sans-serif";

export const calculateStoryShortMetadata: CalculateMetadataFunction<
  StoryShort916Props
> = async ({ props }) => {
  const fps =
    typeof props.fps === "number" && Number.isFinite(props.fps) && props.fps > 0
      ? Math.round(props.fps)
      : 30;

  let durationInFrames =
    typeof props.durationInFrames === "number" &&
    Number.isFinite(props.durationInFrames) &&
    props.durationInFrames > 0
      ? Math.round(props.durationInFrames)
      : 0;

  if (durationInFrames <= 0 && Array.isArray(props.scenes) && props.scenes.length > 0) {
    durationInFrames = props.scenes.reduce((maxEnd, scene) => {
      const start = Number.isFinite(scene.startFrame) ? scene.startFrame : 0;
      const dur = Number.isFinite(scene.durationInFrames)
        ? scene.durationInFrames
        : 0;
      return Math.max(maxEnd, start + dur);
    }, 0);
  }

  return {
    fps,
    durationInFrames: Math.max(1, durationInFrames || 150),
    width: 1080,
    height: 1920,
  };
};

const SceneVisual: React.FC<{
  scene: StorySceneItem;
  sceneIndex: number;
}> = ({ scene, sceneIndex }) => {
  const frame = useCurrentFrame();

  if (!scene.file || !scene.file.trim()) {
    return null;
  }

  const src = staticFile(scene.file);

  if (scene.kind === "video") {
    return (
      <AbsoluteFill style={{ backgroundColor: "#000000", overflow: "hidden" }}>
        <OffthreadVideo
          src={src}
          muted
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
          }}
        />
      </AbsoluteFill>
    );
  }

  const duration = Math.max(1, Math.round(scene.durationInFrames || 1));
  const targetZoom =
    typeof scene.zoom === "number" && Number.isFinite(scene.zoom)
      ? scene.zoom
      : 1.06;
  const scale = interpolate(frame, [0, duration], [1.0, targetZoom], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const panDirection = sceneIndex % 2 === 0 ? 1 : -1;
  const translateX = interpolate(
    frame,
    [0, duration],
    [0, 12 * panDirection],
    {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }
  );

  return (
    <AbsoluteFill style={{ backgroundColor: "#000000", overflow: "hidden" }}>
      <Img
        src={src}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          transform: `scale(${scale}) translateX(${translateX}px)`,
          transformOrigin: "center center",
        }}
      />
    </AbsoluteFill>
  );
};

export const StoryShort916: React.FC<StoryShort916Props> = ({
  scenes = [],
  words = [],
  audioFile,
  captionsEnabled = true,
}) => {
  const safeScenes = Array.isArray(scenes) ? scenes : [];
  const safeWords = Array.isArray(words) ? words : [];

  return (
    <AbsoluteFill style={{ backgroundColor: "#000000" }}>
      {safeScenes.map((scene, idx) => (
        <Sequence
          key={`${scene.file}-${idx}`}
          from={Math.max(0, Math.round(scene.startFrame || 0))}
          durationInFrames={Math.max(1, Math.round(scene.durationInFrames || 1))}
        >
          <SceneVisual scene={scene} sceneIndex={idx} />
        </Sequence>
      ))}

      {audioFile && audioFile.trim() ? (
        <Audio src={staticFile(audioFile)} />
      ) : null}

      {captionsEnabled && safeWords.length > 0 ? (
        <CaptionOverlay
          words={safeWords}
          wordsPerPage={4}
          bottomOffset={360}
          fontSize={52}
          fontFamily={VIETNAMESE_FONT_STACK}
          color="#F8FAFC"
          highlightColor="#FACC15"
          backgroundColor="rgba(15, 23, 42, 0.78)"
        />
      ) : null}
    </AbsoluteFill>
  );
};
