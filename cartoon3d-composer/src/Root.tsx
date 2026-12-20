import React from "react";
import { Composition } from "remotion";
import { DioramaShort } from "./compositions/DioramaShort";
import { PaintedShort } from "./compositions/PaintedShort";
import { CourtPBRShort } from "./compositions/CourtPBRShort";
import { C3DScenePropsSchema, type C3DSceneProps } from "./lib/schema";

const DEFAULT_BASE_PROPS = C3DScenePropsSchema.parse({
  captionText: "Thử nghiệm phụ đề tiếng Việt có dấu",
});

const PAINTED_DEFAULT_PROPS = C3DScenePropsSchema.parse({
  comp: "PaintedShort",
  palette: {
    background: "#1e1b4b",
    floor: "#fef3c7",
    wall: "#312e81",
    accent: "#ec4899",
    primary: "#6366f1",
    secondary: "#f59e0b",
    ink: "#0f172a",
  },
  layers: {
    background: { primitive: "backdrop" },
    midground: { primitive: "trees" },
    foreground: { primitive: "none" },
  },
  captionText: "Phong cách cel-shaded vẽ tay",
});

const COURT_PBR_DEFAULT_PROPS = C3DScenePropsSchema.parse({
  comp: "CourtPBRShort",
  palette: {
    background: "#0f172a",
    floor: "#cbd5e1",
    wall: "#1e293b",
    accent: "#eab308",
    primary: "#334155",
    secondary: "#b45309",
    ink: "#020617",
  },
  layers: {
    background: { primitive: "backdrop" },
    midground: { primitive: "pillars" },
    foreground: { primitive: "desk" },
  },
  hero_prop: { type: "gavel", color: "#d97706" },
  character_bible: { silhouette: "judge", prop: "gavel", outfitPrimary: "#1e293b" },
  captionText: "Phòng xử án PBR ánh sáng sắc nét",
});

const calculateMetadata = ({ props }: { props: C3DSceneProps }) => {
  const parsed = C3DScenePropsSchema.parse(props);
  return {
    durationInFrames: parsed.durationInFrames,
    fps: parsed.fps,
    props: parsed,
  };
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="DioramaShort"
        component={DioramaShort}
        durationInFrames={150}
        fps={30}
        width={1080}
        height={1920}
        schema={C3DScenePropsSchema}
        defaultProps={DEFAULT_BASE_PROPS}
        calculateMetadata={calculateMetadata}
      />
      <Composition
        id="PaintedShort"
        component={PaintedShort}
        durationInFrames={150}
        fps={30}
        width={1080}
        height={1920}
        schema={C3DScenePropsSchema}
        defaultProps={PAINTED_DEFAULT_PROPS}
        calculateMetadata={calculateMetadata}
      />
      <Composition
        id="CourtPBRShort"
        component={CourtPBRShort}
        durationInFrames={150}
        fps={30}
        width={1080}
        height={1920}
        schema={C3DScenePropsSchema}
        defaultProps={COURT_PBR_DEFAULT_PROPS}
        calculateMetadata={calculateMetadata}
      />
    </>
  );
};
