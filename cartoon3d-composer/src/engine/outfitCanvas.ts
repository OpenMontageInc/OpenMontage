import * as THREE from "three";
import { getCachedTexture } from "./cache.ts";
import type { StickmanCast } from "../lib/schema.ts";

export interface OutfitDrawOptions {
  vestStyle: StickmanCast["vestStyle"];
  primaryColor: string;
  secondaryColor: string;
  pantsColor: string;
}

export function drawComicOutfit(
  ctx: CanvasRenderingContext2D,
  opts: OutfitDrawOptions,
  size = 512
): void {
  const cx = size * 0.5;
  const ink = "#0f172a";

  // Base fabric fill
  ctx.fillStyle = opts.primaryColor;
  ctx.fillRect(0, 0, size, size);

  // Subtle cel-shadow band at sides and bottom hem
  ctx.fillStyle = "rgba(15, 23, 42, 0.16)";
  ctx.fillRect(0, 0, size * 0.16, size);
  ctx.fillRect(size * 0.84, 0, size * 0.16, size);
  ctx.fillRect(0, size * 0.78, size, size * 0.22);

  // Top shoulder highlight
  ctx.fillStyle = "rgba(255, 255, 255, 0.10)";
  ctx.fillRect(size * 0.2, size * 0.08, size * 0.6, size * 0.12);

  if (opts.vestStyle === "coat") {
    // Collar & lapels
    ctx.fillStyle = opts.secondaryColor;
    ctx.beginPath();
    ctx.moveTo(cx - 56, size * 0.16);
    ctx.lineTo(cx, size * 0.34);
    ctx.lineTo(cx + 56, size * 0.16);
    ctx.closePath();
    ctx.fill();

    ctx.strokeStyle = ink;
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.moveTo(cx - 64, size * 0.17);
    ctx.lineTo(cx - 12, size * 0.37);
    ctx.lineTo(cx, size * 0.78);
    ctx.moveTo(cx + 64, size * 0.17);
    ctx.lineTo(cx + 12, size * 0.37);
    ctx.stroke();

    // Brass buttons
    for (const by of [size * 0.44, size * 0.56, size * 0.68]) {
      ctx.fillStyle = "#facc15";
      ctx.beginPath();
      ctx.arc(cx + 16, by, 9, 0, Math.PI * 2);
      ctx.fill();
      ctx.strokeStyle = ink;
      ctx.lineWidth = 3;
      ctx.beginPath();
      ctx.arc(cx + 16, by, 9, 0, Math.PI * 2);
      ctx.stroke();
    }

    // Stitched side pockets
    ctx.strokeStyle = ink;
    ctx.lineWidth = 4;
    ctx.strokeRect(cx - 88, size * 0.54, 48, 36);
    ctx.strokeRect(cx + 40, size * 0.54, 48, 36);
  } else if (opts.vestStyle === "jacket") {
    // Open jacket with inner shirt & zipper/seam
    ctx.fillStyle = opts.secondaryColor;
    ctx.fillRect(cx - 34, size * 0.18, 68, size * 0.58);
    ctx.strokeStyle = ink;
    ctx.lineWidth = 5;
    ctx.beginPath();
    ctx.moveTo(cx - 34, size * 0.18);
    ctx.lineTo(cx - 34, size * 0.76);
    ctx.moveTo(cx + 34, size * 0.18);
    ctx.lineTo(cx + 34, size * 0.76);
    ctx.stroke();

    // Jacket collar & pocket flaps
    ctx.fillStyle = "rgba(255,255,255,0.12)";
    ctx.fillRect(cx - 84, size * 0.52, 38, 12);
    ctx.fillRect(cx + 46, size * 0.52, 38, 12);
    ctx.strokeStyle = ink;
    ctx.lineWidth = 4;
    ctx.strokeRect(cx - 84, size * 0.52, 38, 32);
    ctx.strokeRect(cx + 46, size * 0.52, 38, 32);
  } else if (opts.vestStyle === "vest") {
    // Shirt sleeves/chest V-neck + tie
    ctx.fillStyle = "#f8fafc";
    ctx.beginPath();
    ctx.moveTo(cx - 48, size * 0.16);
    ctx.lineTo(cx, size * 0.40);
    ctx.lineTo(cx + 48, size * 0.16);
    ctx.closePath();
    ctx.fill();

    // Tie
    ctx.fillStyle = opts.secondaryColor;
    ctx.beginPath();
    ctx.moveTo(cx - 12, size * 0.22);
    ctx.lineTo(cx + 12, size * 0.22);
    ctx.lineTo(cx + 16, size * 0.48);
    ctx.lineTo(cx, size * 0.54);
    ctx.lineTo(cx - 16, size * 0.48);
    ctx.closePath();
    ctx.fill();
    ctx.strokeStyle = ink;
    ctx.lineWidth = 4;
    ctx.stroke();

    // Vest seam & buttons
    for (const by of [size * 0.46, size * 0.58, size * 0.68]) {
      ctx.fillStyle = ink;
      ctx.beginPath();
      ctx.arc(cx, by, 7, 0, Math.PI * 2);
      ctx.fill();
    }
  } else {
    // dress: sash belt + pleated skirt folds
    ctx.fillStyle = opts.secondaryColor;
    ctx.fillRect(0, size * 0.54, size, 26);
    ctx.strokeStyle = ink;
    ctx.lineWidth = 4;
    ctx.beginPath();
    ctx.moveTo(0, size * 0.54);
    ctx.lineTo(size, size * 0.54);
    ctx.moveTo(0, size * 0.54 + 26);
    ctx.lineTo(size, size * 0.54 + 26);
    ctx.stroke();

    for (let x = cx - 96; x <= cx + 96; x += 48) {
      ctx.beginPath();
      ctx.moveTo(x, size * 0.61);
      ctx.lineTo(x + (x < cx ? -10 : 10), size * 0.84);
      ctx.stroke();
    }
  }

  // Waistband / pants transition at bottom
  ctx.fillStyle = opts.pantsColor;
  ctx.fillRect(0, size * 0.78, size, size * 0.22);
  ctx.strokeStyle = ink;
  ctx.lineWidth = 5;
  ctx.beginPath();
  ctx.moveTo(0, size * 0.78);
  ctx.lineTo(size, size * 0.78);
  ctx.stroke();

  // Fabric fold arcs on chest
  ctx.strokeStyle = "rgba(15, 23, 42, 0.32)";
  ctx.lineWidth = 3;
  ctx.beginPath();
  ctx.moveTo(cx - 72, size * 0.38);
  ctx.quadraticCurveTo(cx - 48, size * 0.44, cx - 64, size * 0.50);
  ctx.moveTo(cx + 72, size * 0.38);
  ctx.quadraticCurveTo(cx + 48, size * 0.44, cx + 64, size * 0.50);
  ctx.stroke();
}

export function getStickmanOutfitTexture(
  opts: OutfitDrawOptions
): THREE.CanvasTexture {
  const key = `outfit:${opts.vestStyle}|${opts.primaryColor}|${opts.secondaryColor}|${opts.pantsColor}`;
  return getCachedTexture(key, () => {
    const size = 512;
    const canvas = document.createElement("canvas");
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext("2d");
    if (ctx) {
      drawComicOutfit(ctx, opts, size);
    }
    const tex = new THREE.CanvasTexture(canvas);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 4;
    tex.needsUpdate = true;
    return tex;
  });
}
