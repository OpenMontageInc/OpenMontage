import React from "react";
import { Composition } from "remotion";
import { DioramaShort } from "./compositions/DioramaShort";
import { PaintedShort } from "./compositions/PaintedShort";
import { CourtPBRShort } from "./compositions/CourtPBRShort";
import { StoryShort3D } from "./compositions/StoryShort3D";
import {
  C3DScenePropsSchema,
  C3DStorySpecSchema,
  type C3DSceneProps,
  type C3DStorySpec,
} from "./lib/schema";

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

const calculateStoryMetadata = ({ props }: { props: C3DStorySpec }) => {
  const parsed = C3DStorySpecSchema.parse(props);
  return {
    durationInFrames: parsed.durationInFrames,
    fps: parsed.fps,
    props: parsed,
  };
};

const STORY_DEFAULT_PROPS = C3DStorySpecSchema.parse({
  comp: "StoryShort3D",
  durationInFrames: 150,
  fps: 30,
  styleMode: "painted",
  cast: {
    minh: { id: "minh", name: "Ông Minh", hat: "rail_cap" },
  },
  shots: [
    {
      id: "sh01",
      start_sec: 0,
      end_sec: 5,
      worldPreset: "railway_station",
      lightingPreset: "storm_night",
      camera: {
        from: [0.3, 1.4, 5.4],
        to: [0.2, 1.5, 4.2],
        lookFrom: [0, 1.2, 0],
        lookTo: [0, 1.3, 0],
        safeCenter: [0.44, 0.44],
      },
      actors: [
        {
          castId: "minh",
          position: [0, 0, 2.2],
          rotationY: 0,
          action: "talk",
          expression: "serious",
          prop: "lantern",
          isSpeaking: true,
        },
      ],
    },
  ],
});

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="StoryShort3D"
        component={StoryShort3D}
        durationInFrames={150}
        fps={30}
        width={1080}
        height={1920}
        schema={C3DStorySpecSchema}
        defaultProps={STORY_DEFAULT_PROPS}
        calculateMetadata={calculateStoryMetadata}
      />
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
