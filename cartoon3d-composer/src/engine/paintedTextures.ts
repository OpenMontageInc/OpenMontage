import * as THREE from "three";

export type SurfacePattern = "gravel" | "wood" | "stone" | "mud" | "plaster";

const TEX_CACHE = new Map<string, THREE.CanvasTexture>();

function hash2d(x: number, y: number, seed: number): number {
  const n = Math.sin(x * 127.1 + y * 311.7 + seed * 74.7) * 43758.5453123;
  return n - Math.floor(n);
}

export function getPaintedSurfaceTexture(
  baseColor: string,
  pattern: SurfacePattern,
  repeatX = 4,
  repeatY = 4
): THREE.CanvasTexture {
  const key = `${baseColor}|${pattern}|${repeatX}|${repeatY}`;
  const cached = TEX_CACHE.get(key);
  if (cached) return cached;

  const size = 256;
  const canvas = document.createElement("canvas");
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext("2d");

  if (ctx) {
    ctx.fillStyle = baseColor;
    ctx.fillRect(0, 0, size, size);

    if (pattern === "wood") {
      for (let y = 0; y < size; y += 32) {
        ctx.fillStyle = "rgba(15, 23, 42, 0.22)";
        ctx.fillRect(0, y, size, 3);
        ctx.fillStyle =
          (y / 32) % 2 === 0
            ? "rgba(255, 255, 255, 0.06)"
            : "rgba(0, 0, 0, 0.06)";
        ctx.fillRect(0, y + 3, size, 29);
      }
      for (let i = 0; i < 45; i++) {
        const gx = Math.floor(hash2d(i, 1, 7) * size);
        const gy = Math.floor(hash2d(i, 2, 7) * size);
        const gw = 18 + Math.floor(hash2d(i, 3, 7) * 40);
        ctx.fillStyle = "rgba(69, 26, 3, 0.16)";
        ctx.fillRect(gx, gy, gw, 2);
      }
    } else if (pattern === "stone") {
      for (let y = 0; y < size; y += 64) {
        const offset = (y / 64) % 2 === 0 ? 0 : 32;
        ctx.fillStyle = "rgba(15, 23, 42, 0.2)";
        ctx.fillRect(0, y, size, 3);
        for (let x = offset; x < size; x += 64) {
          ctx.fillRect(x, y, 3, 64);
        }
      }
      for (let i = 0; i < 120; i++) {
        const sx = Math.floor(hash2d(i, 5, 3) * size);
        const sy = Math.floor(hash2d(i, 9, 3) * size);
        ctx.fillStyle =
          i % 2 === 0 ? "rgba(255,255,255,0.08)" : "rgba(15,23,42,0.10)";
        ctx.fillRect(sx, sy, 6, 4);
      }
    } else if (pattern === "gravel" || pattern === "mud") {
      const count = pattern === "gravel" ? 360 : 240;
      for (let i = 0; i < count; i++) {
        const px = Math.floor(hash2d(i, 1, 13) * size);
        const py = Math.floor(hash2d(i, 2, 13) * size);
        const r = 3 + Math.floor(hash2d(i, 3, 13) * 7);
        ctx.fillStyle =
          i % 3 === 0
            ? "rgba(255, 255, 255, 0.10)"
            : i % 3 === 1
            ? "rgba(15, 23, 42, 0.18)"
            : "rgba(0, 0, 0, 0.10)";
        ctx.fillRect(px, py, r, r - 1);
      }
    } else {
      // plaster
      for (let i = 0; i < 160; i++) {
        const px = Math.floor(hash2d(i, 4, 19) * size);
        const py = Math.floor(hash2d(i, 8, 19) * size);
        const w = 10 + Math.floor(hash2d(i, 12, 19) * 26);
        ctx.fillStyle =
          i % 2 === 0
            ? "rgba(255, 255, 255, 0.08)"
            : "rgba(15, 23, 42, 0.07)";
        ctx.fillRect(px, py, w, 6);
      }
    }
  }

  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = THREE.RepeatWrapping;
  tex.wrapT = THREE.RepeatWrapping;
  tex.repeat.set(repeatX, repeatY);
  tex.needsUpdate = true;
  TEX_CACHE.set(key, tex);
  return tex;
}
