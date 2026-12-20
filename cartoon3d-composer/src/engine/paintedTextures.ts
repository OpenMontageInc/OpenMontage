import * as THREE from "three";
import { getPbrTextureSet, type PbrSurfacePattern } from "./pbrTextures.ts";

export type SurfacePattern = "gravel" | "wood" | "stone" | "mud" | "plaster";

const LEGACY_TO_PBR: Record<SurfacePattern, PbrSurfacePattern> = {
  gravel: "gravel_ballast",
  wood: "wood_plank",
  stone: "stone_tile",
  mud: "mud_wet",
  plaster: "plaster_wall",
};

export function getPaintedSurfaceTexture(
  baseColor: string,
  pattern: SurfacePattern,
  repeatX = 4,
  repeatY = 4
): THREE.CanvasTexture {
  return getPbrTextureSet(LEGACY_TO_PBR[pattern], baseColor, repeatX, repeatY).map;
}
