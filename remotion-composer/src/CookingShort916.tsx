import React from "react";
import {
  AbsoluteFill,
  CalculateMetadataFunction,
  OffthreadVideo,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
} from "remotion";

export type CookingOverlayMode = "vi" | "en" | "none";

export interface CookingSceneOverlay {
  startFrame: number;
  durationInFrames: number;
  stepLabel: string;
  ingredients: string[];
}

export interface CookingShort916Props {
  [key: string]: unknown;
  videoFile: string;
  scenes: CookingSceneOverlay[];
  textOverlayMode: CookingOverlayMode;
  fps: number;
  durationInFrames: number;
}

const FONT_STACK =
  "'Be Vietnam Pro', 'Inter', 'Segoe UI', 'Noto Sans', sans-serif";

export const calculateCookingShortMetadata: CalculateMetadataFunction<
  CookingShort916Props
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
      const dur = Number.isFinite(scene.durationInFrames) ? scene.durationInFrames : 0;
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

const SceneOverlayCard: React.FC<{
  scene: CookingSceneOverlay;
  stepIndex: number;
  mode: CookingOverlayMode;
}> = ({ scene, stepIndex, mode }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();

  const fadeFramesIn = Math.min(8, Math.max(1, Math.floor(durationInFrames / 4)));
  const fadeFramesOut = Math.min(6, Math.max(1, Math.floor(durationInFrames / 4)));

  const fadeIn =
    durationInFrames <= 2
      ? 1
      : interpolate(frame, [0, fadeFramesIn], [0, 1], {
          extrapolateLeft: "clamp",
          extrapolateRight: "clamp",
        });

  const fadeOut =
    durationInFrames <= 2
      ? 1
      : interpolate(
          frame,
          [durationInFrames - fadeFramesOut, durationInFrames],
          [1, 0],
          {
            extrapolateLeft: "clamp",
            extrapolateRight: "clamp",
          }
        );

  const opacity = fadeIn * fadeOut;

  const translateY = interpolate(frame, [0, fadeFramesIn], [18, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const stepPrefix = mode === "vi" ? `BƯỚC ${stepIndex + 1}` : `STEP ${stepIndex + 1}`;
  const hasStepLabel = Boolean(scene.stepLabel && scene.stepLabel.trim());
  const ingredients = Array.isArray(scene.ingredients)
    ? scene.ingredients.filter((item) => Boolean(item && item.trim()))
    : [];

  if (!hasStepLabel && ingredients.length === 0) {
    return null;
  }

  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      {/* Safe-area card: avoids bottom ~22% (432px) and right ~12% (136px) UI zones */}
      <div
        style={{
          position: "absolute",
          left: 48,
          right: 136,
          bottom: 432,
          maxWidth: "85%",
          opacity,
          transform: `translateY(${translateY}px)`,
          fontFamily: FONT_STACK,
        }}
      >
        <div
          style={{
            background: "rgba(15, 23, 42, 0.76)",
            border: "1px solid rgba(255, 255, 255, 0.18)",
            borderRadius: 22,
            padding: "24px 28px",
            boxShadow: "0 14px 36px rgba(0, 0, 0, 0.45)",
            backdropFilter: "blur(8px)",
          }}
        >
          <div
            style={{
              display: "inline-flex",
              alignItems: "center",
              gap: 10,
              marginBottom: hasStepLabel ? 12 : 0,
              padding: "6px 14px",
              borderRadius: 999,
              background: "rgba(245, 158, 11, 0.2)",
              border: "1px solid rgba(251, 191, 36, 0.55)",
              color: "#FCD34D",
              fontSize: 22,
              fontWeight: 700,
              letterSpacing: "0.06em",
            }}
          >
            {stepPrefix}
          </div>

          {hasStepLabel ? (
            <div
              style={{
                color: "#FFFFFF",
                fontSize: 44,
                fontWeight: 700,
                lineHeight: 1.24,
                whiteSpace: "normal",
                overflowWrap: "break-word",
                wordBreak: "break-word",
                textShadow: "0 2px 12px rgba(0, 0, 0, 0.65)",
              }}
            >
              {scene.stepLabel}
            </div>
          ) : null}

          {ingredients.length > 0 ? (
            <div
              style={{
                marginTop: 16,
                display: "flex",
                flexDirection: "column",
                gap: 8,
              }}
            >
              {ingredients.map((item, idx) => (
                <div
                  key={`${idx}-${item}`}
                  style={{
                    display: "flex",
                    alignItems: "flex-start",
                    gap: 12,
                    color: "#F1F5F9",
                    fontSize: 31,
                    fontWeight: 500,
                    lineHeight: 1.3,
                    whiteSpace: "normal",
                    overflowWrap: "break-word",
                    wordBreak: "break-word",
                  }}
                >
                  <span
                    style={{
                      width: 10,
                      height: 10,
                      borderRadius: 999,
                      backgroundColor: "#FBBF24",
                      marginTop: 14,
                      flexShrink: 0,
                    }}
                  />
                  <span>{item}</span>
                </div>
              ))}
            </div>
          ) : null}
        </div>
      </div>
    </AbsoluteFill>
  );
};

export const CookingShort916: React.FC<CookingShort916Props> = ({
  videoFile,
  scenes,
  textOverlayMode,
}) => {
  const showOverlays = textOverlayMode === "vi" || textOverlayMode === "en";

  return (
    <AbsoluteFill style={{ backgroundColor: "#09090B" }}>
      {videoFile ? (
        <OffthreadVideo
          src={staticFile(videoFile)}
          style={{ width: "100%", height: "100%", objectFit: "cover" }}
        />
      ) : (
        <AbsoluteFill
          style={{
            background: "linear-gradient(180deg, #18181B 0%, #09090B 100%)",
          }}
        />
      )}

      {showOverlays &&
        Array.isArray(scenes) &&
        scenes.map((scene, index) => {
          const duration = Math.max(1, Math.round(scene.durationInFrames || 0));
          const from = Math.max(0, Math.round(scene.startFrame || 0));
          return (
            <Sequence
              key={`cooking-scene-${index}-${from}`}
              from={from}
              durationInFrames={duration}
            >
              <SceneOverlayCard
                scene={scene}
                stepIndex={index}
                mode={textOverlayMode}
              />
            </Sequence>
          );
        })}
    </AbsoluteFill>
  );
};
