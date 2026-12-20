import * as THREE from "three";
import { getCachedTexture } from "./cache.ts";

export const PBR_SURFACE_PATTERNS = [
  "gravel_ballast",
  "soil_bumpy",
  "wood_plank",
  "stone_tile",
  "mud_wet",
  "painted_metal",
  "rusted_iron",
  "fabric_plush",
  "plaster_wall",
  "asphalt_wet",
] as const;

export type PbrSurfacePattern = (typeof PBR_SURFACE_PATTERNS)[number];

export interface PbrTextureSet {
  map: THREE.CanvasTexture;
  bumpMap: THREE.CanvasTexture;
  roughnessMap: THREE.CanvasTexture;
  defaultBumpScale: number;
  defaultRoughness: number;
  defaultMetalness: number;
}

const PBR_SET_CACHE = new Map<string, PbrTextureSet>();

function hash2d(x: number, y: number, seed: number): number {
  const n = Math.sin(x * 127.1 + y * 311.7 + seed * 74.7) * 43758.5453123;
  return n - Math.floor(n);
}

export function getPbrMaterialDefaults(pattern: PbrSurfacePattern): {
  defaultBumpScale: number;
  defaultRoughness: number;
  defaultMetalness: number;
} {
  switch (pattern) {
    case "gravel_ballast":
      return { defaultBumpScale: 0.12, defaultRoughness: 0.88, defaultMetalness: 0.04 };
    case "soil_bumpy":
      return { defaultBumpScale: 0.11, defaultRoughness: 0.90, defaultMetalness: 0.02 };
    case "wood_plank":
      return { defaultBumpScale: 0.07, defaultRoughness: 0.78, defaultMetalness: 0.03 };
    case "stone_tile":
      return { defaultBumpScale: 0.08, defaultRoughness: 0.80, defaultMetalness: 0.04 };
    case "mud_wet":
      return { defaultBumpScale: 0.10, defaultRoughness: 0.55, defaultMetalness: 0.06 };
    case "painted_metal":
      return { defaultBumpScale: 0.03, defaultRoughness: 0.42, defaultMetalness: 0.35 };
    case "rusted_iron":
      return { defaultBumpScale: 0.09, defaultRoughness: 0.72, defaultMetalness: 0.58 };
    case "fabric_plush":
      return { defaultBumpScale: 0.05, defaultRoughness: 0.94, defaultMetalness: 0.0 };
    case "plaster_wall":
      return { defaultBumpScale: 0.04, defaultRoughness: 0.86, defaultMetalness: 0.0 };
    case "asphalt_wet":
      return { defaultBumpScale: 0.08, defaultRoughness: 0.48, defaultMetalness: 0.08 };
  }
}

export function drawPbrSurfaceMaps(
  albedoCtx: CanvasRenderingContext2D,
  bumpCtx: CanvasRenderingContext2D,
  roughCtx: CanvasRenderingContext2D,
  pattern: PbrSurfacePattern,
  baseColor: string,
  size = 512
): void {
  albedoCtx.fillStyle = baseColor;
  albedoCtx.fillRect(0, 0, size, size);

  bumpCtx.fillStyle = "#808080";
  bumpCtx.fillRect(0, 0, size, size);

  const defaults = getPbrMaterialDefaults(pattern);
  const baseRoughGray = Math.round(defaults.defaultRoughness * 255);
  roughCtx.fillStyle = `rgb(${baseRoughGray},${baseRoughGray},${baseRoughGray})`;
  roughCtx.fillRect(0, 0, size, size);

  if (pattern === "wood_plank") {
    const plankH = size / 8;
    for (let row = 0; row < 8; row++) {
      const y = row * plankH;
      albedoCtx.fillStyle = row % 2 === 0 ? "rgba(255,255,255,0.05)" : "rgba(0,0,0,0.07)";
      albedoCtx.fillRect(0, y, size, plankH);
      albedoCtx.fillStyle = "rgba(15,23,42,0.38)";
      albedoCtx.fillRect(0, y, size, 4);

      bumpCtx.fillStyle = row % 2 === 0 ? "#8a8a8a" : "#787878";
      bumpCtx.fillRect(0, y + 4, size, plankH - 4);
      bumpCtx.fillStyle = "#2a2a2a";
      bumpCtx.fillRect(0, y, size, 4);

      roughCtx.fillStyle = row % 2 === 0 ? "#c8c8c8" : "#bdbdbd";
      roughCtx.fillRect(0, y + 4, size, plankH - 4);

      const jointX = Math.floor(hash2d(row, 1, 5) * (size - 40)) + 20;
      albedoCtx.fillStyle = "rgba(15,23,42,0.35)";
      albedoCtx.fillRect(jointX, y, 4, plankH);
      bumpCtx.fillStyle = "#282828";
      bumpCtx.fillRect(jointX, y, 4, plankH);
    }
    for (let i = 0; i < 110; i++) {
      const gx = Math.floor(hash2d(i, 1, 11) * size);
      const gy = Math.floor(hash2d(i, 2, 11) * size);
      const gw = 24 + Math.floor(hash2d(i, 3, 11) * 70);
      albedoCtx.fillStyle = i % 2 === 0 ? "rgba(69,26,3,0.16)" : "rgba(255,255,255,0.05)";
      albedoCtx.fillRect(gx, gy, gw, 2);
      bumpCtx.fillStyle = i % 2 === 0 ? "#727272" : "#929292";
      bumpCtx.fillRect(gx, gy, gw, 2);
    }
    return;
  }

  if (pattern === "stone_tile") {
    const tile = size / 4;
    for (let row = 0; row < 4; row++) {
      const y = row * tile;
      const offset = row % 2 === 0 ? 0 : tile / 2;
      albedoCtx.fillStyle = "rgba(15,23,42,0.32)";
      albedoCtx.fillRect(0, y, size, 5);
      bumpCtx.fillStyle = "#262626";
      bumpCtx.fillRect(0, y, size, 5);
      roughCtx.fillStyle = "#efefef";
      roughCtx.fillRect(0, y, size, 5);
      for (let x = offset; x < size; x += tile) {
        albedoCtx.fillRect(x, y, 5, tile);
        bumpCtx.fillRect(x, y, 5, tile);
      }
    }
    for (let i = 0; i < 180; i++) {
      const sx = Math.floor(hash2d(i, 4, 21) * size);
      const sy = Math.floor(hash2d(i, 5, 21) * size);
      const r = 4 + Math.floor(hash2d(i, 6, 21) * 10);
      albedoCtx.fillStyle = i % 2 === 0 ? "rgba(255,255,255,0.07)" : "rgba(15,23,42,0.09)";
      albedoCtx.fillRect(sx, sy, r, r - 1);
      bumpCtx.fillStyle = i % 2 === 0 ? "#9c9c9c" : "#6c6c6c";
      bumpCtx.fillRect(sx, sy, r, r - 1);
      roughCtx.fillStyle = i % 4 === 0 ? "#909090" : "#cfcfcf";
      roughCtx.fillRect(sx, sy, r, r);
    }
    return;
  }

  if (pattern === "gravel_ballast" || pattern === "soil_bumpy" || pattern === "mud_wet" || pattern === "asphalt_wet") {
    const count = pattern === "gravel_ballast" ? 520 : pattern === "soil_bumpy" ? 420 : 340;
    const seed = pattern === "gravel_ballast" ? 31 : pattern === "soil_bumpy" ? 37 : pattern === "mud_wet" ? 41 : 47;
    for (let i = 0; i < count; i++) {
      const px = hash2d(i, 1, seed) * size;
      const py = hash2d(i, 2, seed) * size;
      const rx = 3 + hash2d(i, 3, seed) * (pattern === "gravel_ballast" ? 9 : 14);
      const ry = 2.5 + hash2d(i, 4, seed) * (pattern === "gravel_ballast" ? 7 : 10);
      albedoCtx.fillStyle =
        i % 3 === 0 ? "rgba(255,255,255,0.12)" : i % 3 === 1 ? "rgba(15,23,42,0.22)" : "rgba(0,0,0,0.10)";
      albedoCtx.beginPath();
      albedoCtx.ellipse(px, py, rx, ry, 0, 0, Math.PI * 2);
      albedoCtx.fill();

      const hVal = i % 3 === 0 ? "#c8c8c8" : i % 3 === 1 ? "#484848" : "#9a9a9a";
      bumpCtx.fillStyle = hVal;
      bumpCtx.beginPath();
      bumpCtx.ellipse(px, py, rx, ry, 0, 0, Math.PI * 2);
      bumpCtx.fill();

      if (i % 5 === 0) {
        roughCtx.fillStyle = i % 2 === 0 ? "#b8b8b8" : "#ececec";
        roughCtx.fillRect(px - rx * 0.5, py - ry * 0.5, rx, ry);
      }
    }
    if (pattern === "mud_wet" || pattern === "asphalt_wet") {
      for (let p = 0; p < 18; p++) {
        const px = hash2d(p, 7, seed + 2) * size;
        const py = hash2d(p, 8, seed + 2) * size;
        const pr = 18 + hash2d(p, 9, seed + 2) * 38;
        albedoCtx.fillStyle = "rgba(15,23,42,0.14)";
        albedoCtx.beginPath();
        albedoCtx.ellipse(px, py, pr, pr * 0.65, 0, 0, Math.PI * 2);
        albedoCtx.fill();
        roughCtx.fillStyle = "#363636";
        roughCtx.beginPath();
        roughCtx.ellipse(px, py, pr, pr * 0.65, 0, 0, Math.PI * 2);
        roughCtx.fill();
      }
    }
    return;
  }

  if (pattern === "painted_metal" || pattern === "rusted_iron") {
    const step = size / 4;
    for (let x = 0; x < size; x += step) {
      albedoCtx.fillStyle = "rgba(15,23,42,0.24)";
      albedoCtx.fillRect(x, 0, 3, size);
      bumpCtx.fillStyle = "#404040";
      bumpCtx.fillRect(x, 0, 3, size);
    }
    for (let i = 0; i < 140; i++) {
      const px = Math.floor(hash2d(i, 2, 61) * size);
      const py = Math.floor(hash2d(i, 3, 61) * size);
      const w = 8 + Math.floor(hash2d(i, 4, 61) * 24);
      albedoCtx.fillStyle =
        pattern === "rusted_iron"
          ? i % 2 === 0 ? "rgba(146,64,14,0.24)" : "rgba(15,23,42,0.18)"
          : i % 2 === 0 ? "rgba(255,255,255,0.06)" : "rgba(15,23,42,0.06)";
      albedoCtx.fillRect(px, py, w, 4);
      bumpCtx.fillStyle = pattern === "rusted_iron" ? "#606060" : "#868686";
      bumpCtx.fillRect(px, py, w, 4);
      roughCtx.fillStyle = pattern === "rusted_iron" ? "#c4c4c4" : "#6c6c6c";
      roughCtx.fillRect(px, py, w, 4);
    }
    return;
  }

  if (pattern === "fabric_plush") {
    for (let y = 0; y < size; y += 8) {
      albedoCtx.fillStyle = y % 16 === 0 ? "rgba(255,255,255,0.04)" : "rgba(0,0,0,0.05)";
      albedoCtx.fillRect(0, y, size, 4);
      bumpCtx.fillStyle = y % 16 === 0 ? "#969696" : "#6e6e6e";
      bumpCtx.fillRect(0, y, size, 4);
      roughCtx.fillStyle = y % 16 === 0 ? "#e6e6e6" : "#f4f4f4";
      roughCtx.fillRect(0, y, size, 4);
    }
    for (let x = 0; x < size; x += 8) {
      albedoCtx.fillStyle = x % 16 === 0 ? "rgba(255,255,255,0.03)" : "rgba(0,0,0,0.04)";
      albedoCtx.fillRect(x, 0, 4, size);
      bumpCtx.fillStyle = x % 16 === 0 ? "#8e8e8e" : "#747474";
      bumpCtx.fillRect(x, 0, 4, size);
    }
    return;
  }

  // plaster_wall
  for (let i = 0; i < 200; i++) {
    const px = Math.floor(hash2d(i, 4, 73) * size);
    const py = Math.floor(hash2d(i, 8, 73) * size);
    const w = 14 + Math.floor(hash2d(i, 12, 73) * 34);
    albedoCtx.fillStyle = i % 2 === 0 ? "rgba(255,255,255,0.07)" : "rgba(15,23,42,0.06)";
    albedoCtx.fillRect(px, py, w, 8);
    bumpCtx.fillStyle = i % 2 === 0 ? "#8e8e8e" : "#747474";
    bumpCtx.fillRect(px, py, w, 8);
    roughCtx.fillStyle = i % 2 === 0 ? "#dedede" : "#d0d0d0";
    roughCtx.fillRect(px, py, w, 8);
  }
}

function makeTexture(
  canvas: HTMLCanvasElement,
  colorSpace: THREE.ColorSpace,
  repeatX: number,
  repeatY: number
): THREE.CanvasTexture {
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = colorSpace;
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(repeatX, repeatY);
  tex.generateMipmaps = true;
  tex.anisotropy = 4;
  tex.needsUpdate = true;
  return tex;
}

export function getPbrTextureSet(
  pattern: PbrSurfacePattern,
  baseColor: string,
  repeatX = 4,
  repeatY = 4
): PbrTextureSet {
  const key = `pbr:${pattern}|${baseColor}|${repeatX}|${repeatY}`;
  const cachedSet = PBR_SET_CACHE.get(key);
  if (cachedSet) return cachedSet;

  const size = 512;
  const albedoCanvas = document.createElement("canvas");
  const bumpCanvas = document.createElement("canvas");
  const roughCanvas = document.createElement("canvas");
  albedoCanvas.width = albedoCanvas.height = size;
  bumpCanvas.width = bumpCanvas.height = size;
  roughCanvas.width = roughCanvas.height = size;

  const aCtx = albedoCanvas.getContext("2d");
  const bCtx = bumpCanvas.getContext("2d");
  const rCtx = roughCanvas.getContext("2d");
  if (aCtx && bCtx && rCtx) {
    drawPbrSurfaceMaps(aCtx, bCtx, rCtx, pattern, baseColor, size);
  }

  const map = getCachedTexture(`${key}:map`, () =>
    makeTexture(albedoCanvas, THREE.SRGBColorSpace, repeatX, repeatY)
  );
  const bumpMap = getCachedTexture(`${key}:bump`, () =>
    makeTexture(bumpCanvas, THREE.NoColorSpace, repeatX, repeatY)
  );
  const roughnessMap = getCachedTexture(`${key}:rough`, () =>
    makeTexture(roughCanvas, THREE.NoColorSpace, repeatX, repeatY)
  );

  const defaults = getPbrMaterialDefaults(pattern);
  const set: PbrTextureSet = {
    map,
    bumpMap,
    roughnessMap,
    ...defaults,
  };
  PBR_SET_CACHE.set(key, set);
  return set;
}
