import React from "react";
import { Composition } from "remotion";
import { DioramaShort, DioramaShortSchema } from "./compositions/DioramaShort";

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="DioramaShort"
      component={DioramaShort}
      durationInFrames={150}
      fps={30}
      width={1080}
      height={1920}
      schema={DioramaShortSchema}
      defaultProps={{
        captionText: "Thử nghiệm phụ đề tiếng Việt có dấu",
      }}
    />
  );
};
