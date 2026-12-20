import * as THREE from "three";
import type { StoryExpression } from "../lib/schema.ts";

export const SUPPORTED_EXPRESSIONS: readonly StoryExpression[] = [
  "neutral",
  "happy",
  "surprised",
  "serious",
  "worried",
  "panicked",
  "straining",
  "relieved",
  "sleeping",
  "angry",
  "proud",
  "thinking",
] as const;

export interface FaceDrawOptions {
  expression: StoryExpression;
  skinColor: string;
  mouthStep: 0 | 1 | 2 | 3;
  isBlinking: boolean;
  mustacheColor?: string;
  glasses?: boolean;
  sweatActive?: boolean;
}

const FACE_CACHE = new Map<string, THREE.CanvasTexture>();

export function drawComicFace(
  ctx: CanvasRenderingContext2D,
  opts: FaceDrawOptions
): void {
  const W = 512;
  const H = 512;
  const ink = "#0f172a";

  // Solid skin background so decal/cap never has alpha halo
  ctx.fillStyle = opts.skinColor;
  ctx.fillRect(0, 0, W, H);

  // Subtle comic cheek blush on warm/relieved/happy/straining
  if (
    opts.expression === "happy" ||
    opts.expression === "relieved" ||
    opts.expression === "straining"
  ) {
    ctx.fillStyle =
      opts.expression === "straining"
        ? "rgba(239, 68, 68, 0.28)"
        : "rgba(244, 114, 182, 0.24)";
    ctx.beginPath();
    ctx.ellipse(135, 305, 34, 18, 0, 0, Math.PI * 2);
    ctx.ellipse(377, 305, 34, 18, 0, 0, Math.PI * 2);
    ctx.fill();
  }

  // Eyebrows
  ctx.strokeStyle = ink;
  ctx.lineCap = "round";
  ctx.lineWidth = 16;

  const browY = 162;
  if (opts.expression === "angry" || opts.expression === "serious") {
    ctx.beginPath();
    ctx.moveTo(125, browY - 10);
    ctx.lineTo(205, browY + 14);
    ctx.moveTo(387, browY - 10);
    ctx.lineTo(307, browY + 14);
    ctx.stroke();
  } else if (opts.expression === "worried" || opts.expression === "panicked") {
    ctx.beginPath();
    ctx.moveTo(125, browY + 18);
    ctx.lineTo(205, browY - 12);
    ctx.moveTo(387, browY + 18);
    ctx.lineTo(307, browY - 12);
    ctx.stroke();
  } else if (opts.expression === "surprised") {
    ctx.beginPath();
    ctx.arc(165, browY - 4, 38, Math.PI * 1.15, Math.PI * 1.85);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(347, browY - 4, 38, Math.PI * 1.15, Math.PI * 1.85);
    ctx.stroke();
  } else if (opts.expression === "thinking") {
    ctx.beginPath();
    ctx.moveTo(125, browY + 6);
    ctx.lineTo(205, browY + 6);
    ctx.moveTo(307, browY - 16);
    ctx.lineTo(387, browY - 6);
    ctx.stroke();
  } else {
    ctx.beginPath();
    ctx.moveTo(125, browY);
    ctx.lineTo(205, browY - 4);
    ctx.moveTo(307, browY - 4);
    ctx.lineTo(387, browY);
    ctx.stroke();
  }

  // Eyes
  const eyeY = 232;
  const eyeLX = 172;
  const eyeRX = 340;
  ctx.strokeStyle = ink;
  ctx.lineWidth = 14;

  if (opts.expression === "straining") {
    // Tightly squeezed "> <"
    ctx.beginPath();
    ctx.moveTo(eyeLX - 34, eyeY - 22);
    ctx.lineTo(eyeLX + 24, eyeY);
    ctx.lineTo(eyeLX - 34, eyeY + 22);
    ctx.moveTo(eyeRX + 34, eyeY - 22);
    ctx.lineTo(eyeRX - 24, eyeY);
    ctx.lineTo(eyeRX + 34, eyeY + 22);
    ctx.stroke();
  } else if (opts.isBlinking || opts.expression === "sleeping") {
    // Closed curved eyes
    ctx.beginPath();
    ctx.arc(eyeLX, eyeY + 4, 32, 0.1 * Math.PI, 0.9 * Math.PI);
    ctx.stroke();
    ctx.beginPath();
    ctx.arc(eyeRX, eyeY + 4, 32, 0.1 * Math.PI, 0.9 * Math.PI);
    ctx.stroke();
  } else {
    const rx = opts.expression === "panicked" || opts.expression === "surprised" ? 38 : 30;
    const ry = opts.expression === "panicked" || opts.expression === "surprised" ? 44 : 34;

    for (const ex of [eyeLX, eyeRX]) {
      ctx.fillStyle = "#ffffff";
      ctx.beginPath();
      ctx.ellipse(ex, eyeY, rx, ry, 0, 0, Math.PI * 2);
      ctx.fill();
      ctx.lineWidth = 10;
      ctx.stroke();

      const pupilR = opts.expression === "panicked" ? 11 : 16;
      const lookY = opts.expression === "thinking" ? -8 : 0;
      ctx.fillStyle = ink;
      ctx.beginPath();
      ctx.arc(ex, eyeY + lookY, pupilR, 0, Math.PI * 2);
      ctx.fill();

      ctx.fillStyle = "#ffffff";
      ctx.beginPath();
      ctx.arc(ex - 6, eyeY + lookY - 6, 5, 0, Math.PI * 2);
      ctx.fill();
    }
  }

  // Optional glasses
  if (opts.glasses) {
    ctx.strokeStyle = "#1e293b";
    ctx.lineWidth = 9;
    ctx.strokeRect(eyeLX - 50, eyeY - 40, 100, 76);
    ctx.strokeRect(eyeRX - 50, eyeY - 40, 100, 76);
    ctx.beginPath();
    ctx.moveTo(eyeLX + 50, eyeY - 6);
    ctx.lineTo(eyeRX - 50, eyeY - 6);
    ctx.stroke();
  }

  // Optional mustache (above mouth)
  if (opts.mustacheColor) {
    ctx.fillStyle = opts.mustacheColor;
    ctx.strokeStyle = ink;
    ctx.lineWidth = 6;
    ctx.beginPath();
    ctx.moveTo(256, 310);
    ctx.quadraticCurveTo(210, 295, 178, 326);
    ctx.quadraticCurveTo(218, 336, 256, 324);
    ctx.quadraticCurveTo(294, 336, 334, 326);
    ctx.quadraticCurveTo(302, 295, 256, 310);
    ctx.fill();
    ctx.stroke();
  }

  // Mouth (4-step lip sync + expression shape)
  const mouthY = 365;
  ctx.strokeStyle = ink;
  ctx.lineWidth = 12;
  ctx.fillStyle = "#7f1d1d";

  if (opts.mouthStep > 0) {
    const openH = 14 + opts.mouthStep * 13;
    const openW = opts.expression === "surprised" || opts.expression === "panicked" ? 36 : 46;
    ctx.beginPath();
    ctx.ellipse(256, mouthY, openW, openH, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    // Teeth band on wide open / straining
    if (opts.mouthStep >= 2) {
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(256 - openW * 0.55, mouthY - openH + 5, openW * 1.1, 12);
    }
  } else {
    switch (opts.expression) {
      case "happy":
      case "proud":
      case "relieved":
        ctx.beginPath();
        ctx.arc(256, mouthY - 12, 46, 0.15 * Math.PI, 0.85 * Math.PI);
        ctx.stroke();
        break;
      case "straining":
        // Gritted teeth rectangle
        ctx.fillStyle = "#ffffff";
        ctx.beginPath();
        ctx.roundRect(204, mouthY - 18, 104, 36, 12);
        ctx.fill();
        ctx.stroke();
        ctx.beginPath();
        ctx.moveTo(208, mouthY);
        ctx.lineTo(304, mouthY);
        ctx.stroke();
        break;
      case "panicked":
      case "worried":
        ctx.beginPath();
        ctx.arc(256, mouthY + 26, 40, 1.2 * Math.PI, 1.8 * Math.PI);
        ctx.stroke();
        break;
      case "surprised":
        ctx.beginPath();
        ctx.ellipse(256, mouthY, 22, 28, 0, 0, Math.PI * 2);
        ctx.fill();
        ctx.stroke();
        break;
      case "sleeping":
        ctx.beginPath();
        ctx.arc(256, mouthY, 14, 0, Math.PI);
        ctx.stroke();
        break;
      default:
        ctx.beginPath();
        ctx.moveTo(214, mouthY);
        ctx.lineTo(298, mouthY);
        ctx.stroke();
        break;
    }
  }

  // Comic sweat drop
  if (opts.sweatActive) {
    ctx.fillStyle = "#38bdf8";
    ctx.strokeStyle = ink;
    ctx.lineWidth = 7;
    ctx.beginPath();
    ctx.moveTo(415, 118);
    ctx.quadraticCurveTo(445, 165, 415, 185);
    ctx.quadraticCurveTo(385, 165, 415, 118);
    ctx.fill();
    ctx.stroke();
  }
}

export function getStickmanFaceTexture(
  opts: FaceDrawOptions
): THREE.CanvasTexture {
  const key = JSON.stringify([
    opts.expression,
    opts.skinColor,
    opts.mouthStep,
    opts.isBlinking,
    opts.mustacheColor ?? "",
    Boolean(opts.glasses),
    Boolean(opts.sweatActive),
  ]);
  const cached = FACE_CACHE.get(key);
  if (cached) return cached;

  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 512;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    drawComicFace(ctx, opts);
  }
  const tex = new THREE.CanvasTexture(canvas);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.needsUpdate = true;
  FACE_CACHE.set(key, tex);
  return tex;
}
