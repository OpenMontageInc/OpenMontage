import React from "react";
import { resolveAssetSource } from "./catalogRegistry.ts";
import { GlbAsset } from "./GlbAsset.tsx";

export interface LibraryBuilderProps {
  position?: [number, number, number];
  rotationY?: number;
  heightM?: number;
  scale?: number;
  color?: string;
  frame?: number;
  fps?: number;
  windStrength?: number;
  [key: string]: unknown;
}

const PROCEDURAL_BUILDERS = new Map<string, React.FC<LibraryBuilderProps>>();

export function registerProceduralBuilder(
  builderId: string,
  component: React.FC<LibraryBuilderProps>
): void {
  PROCEDURAL_BUILDERS.set(builderId, component);
}

export function getRegisteredBuilderIds(): string[] {
  return Array.from(PROCEDURAL_BUILDERS.keys());
}

export interface LibraryAssetProps extends LibraryBuilderProps {
  id: string;
  glbOverride?: string | null;
  disableGlbIds?: ReadonlySet<string>;
}

export const LibraryAsset: React.FC<LibraryAssetProps> = ({
  id,
  glbOverride,
  disableGlbIds,
  position = [0, 0, 0],
  rotationY = 0,
  heightM,
  scale = 1,
  ...rest
}) => {
  const resolved = resolveAssetSource(id, { glbOverride, disableGlbIds });
  const targetHeight = heightM ?? resolved.entry.defaultHeightM;

  if (resolved.kind === "glb") {
    const FallbackBuilder = resolved.fallbackBuilderId
      ? PROCEDURAL_BUILDERS.get(resolved.fallbackBuilderId)
      : undefined;
    const fallbackNode = FallbackBuilder
      ? React.createElement(FallbackBuilder, {
          position,
          rotationY,
          heightM: targetHeight,
          scale,
          ...rest,
        })
      : null;

    return React.createElement(GlbAsset, {
      file: resolved.glbFile,
      targetHeightM: targetHeight,
      position,
      rotationY,
      scale,
      fallback: fallbackNode,
    });
  }

  const Builder = PROCEDURAL_BUILDERS.get(resolved.builderId);
  if (!Builder) {
    return null;
  }
  return React.createElement(Builder, {
    position,
    rotationY,
    heightM: targetHeight,
    scale,
    ...rest,
  });
};
