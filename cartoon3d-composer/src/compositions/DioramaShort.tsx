import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";
import { ThreeCanvas } from "@remotion/three";
import { EffectComposer, N8AO } from "@react-three/postprocessing";
import { z } from "zod";
import { CaptionOverlay } from "../components/CaptionOverlay";

export const DioramaShortSchema = z.object({
  captionText: z.string().default("Thử nghiệm phụ đề tiếng Việt có dấu"),
});

export type DioramaShortProps = z.infer<typeof DioramaShortSchema>;

const DioramaScene: React.FC<{ frame: number; durationInFrames: number }> = ({
  frame,
  durationInFrames,
}) => {
  const rotY = interpolate(frame, [0, durationInFrames], [0.35, Math.PI * 1.35]);
  const bobY = Math.sin((frame / 30) * Math.PI * 2) * 0.12;

  return (
    <>
      <color attach="background" args={["#1c2333"]} />
      <ambientLight intensity={0.45} />
      <hemisphereLight args={["#dbeafe", "#292524", 0.55]} />
      <directionalLight
        position={[4.5, 7.5, 5.0]}
        intensity={2.4}
        castShadow
        shadow-mapSize-width={1024}
        shadow-mapSize-height={1024}
        shadow-camera-near={1}
        shadow-camera-far={20}
        shadow-camera-left={-5}
        shadow-camera-right={5}
        shadow-camera-top={5}
        shadow-camera-bottom={-5}
      />

      {/* Layer 1: Diorama floor */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -1.1, 0]} receiveShadow>
        <planeGeometry args={[10, 10]} />
        <meshStandardMaterial color="#e5dccb" roughness={0.82} metalness={0.05} />
      </mesh>

      {/* Layer 2: Diorama back wall */}
      <mesh position={[0, 1.4, -2.6]} receiveShadow>
        <boxGeometry args={[8, 5.2, 0.3]} />
        <meshStandardMaterial color="#334155" roughness={0.75} metalness={0.08} />
      </mesh>

      {/* Layer 3: Hero cube */}
      <mesh
        position={[0, 0.15 + bobY, 0]}
        rotation={[0.35, rotY, 0.15]}
        castShadow
        receiveShadow
      >
        <boxGeometry args={[1.6, 1.6, 1.6]} />
        <meshStandardMaterial color="#f97316" roughness={0.35} metalness={0.12} />
      </mesh>

      <EffectComposer>
        <N8AO aoRadius={0.8} intensity={1.8} distanceFalloff={1.0} />
      </EffectComposer>
    </>
  );
};

export const DioramaShort: React.FC<DioramaShortProps> = ({ captionText }) => {
  const frame = useCurrentFrame();
  const { width, height, durationInFrames } = useVideoConfig();

  return (
    <AbsoluteFill style={{ backgroundColor: "#1c2333" }}>
      <ThreeCanvas
        width={width}
        height={height}
        shadows
        camera={{ position: [0, 2.0, 5.8], fov: 42 }}
      >
        <DioramaScene frame={frame} durationInFrames={durationInFrames} />
      </ThreeCanvas>
      <CaptionOverlay text={captionText} />
    </AbsoluteFill>
  );
};
