import * as THREE from "three";
import type { CharacterBible, CharacterExpression } from "./schema";

const TEXTURE_CACHE = new Map<string, THREE.CanvasTexture>();

function drawRoundedRect(
  ctx: CanvasRenderingContext2D,
  x: number,
  y: number,
  w: number,
  h: number,
  r: number
): void {
  const radius = Math.min(r, w / 2, h / 2);
  ctx.beginPath();
  ctx.moveTo(x + radius, y);
  ctx.lineTo(x + w - radius, y);
  ctx.quadraticCurveTo(x + w, y, x + w, y + radius);
  ctx.lineTo(x + w, y + h - radius);
  ctx.quadraticCurveTo(x + w, y + h, x + w - radius, y + h);
  ctx.lineTo(x + radius, y + h);
  ctx.quadraticCurveTo(x, y + h, x, y + h - radius);
  ctx.lineTo(x, y + radius);
  ctx.quadraticCurveTo(x, y, x + radius, y);
  ctx.closePath();
}

function drawCharacterLayer(
  ctx: CanvasRenderingContext2D,
  bible: CharacterBible,
  expression: CharacterExpression,
  mouthStep: number,
  isOutlinePass: boolean,
  outlineExtraPx: number
): void {
  const cx = 256;
  const headY = bible.silhouette === "tall" ? 150 : 175;
  const headR = bible.silhouette === "chibi" ? 86 : 72;
  const torsoTop = headY + headR - 14;
  const torsoH = bible.silhouette === "tall" ? 210 : 165;
  const torsoW =
    bible.silhouette === "round"
      ? 168
      : bible.silhouette === "judge"
      ? 160
      : 136;

  const pad = isOutlinePass ? outlineExtraPx : 0;

  // Torso / outfit
  ctx.fillStyle = isOutlinePass ? bible.paperEdgeColor : bible.outfitPrimary;
  drawRoundedRect(
    ctx,
    cx - torsoW / 2 - pad,
    torsoTop - pad,
    torsoW + pad * 2,
    torsoH + pad * 2,
    36 + pad
  );
  ctx.fill();

  if (!isOutlinePass) {
    // Secondary collar / sash
    ctx.fillStyle = bible.outfitSecondary;
    drawRoundedRect(ctx, cx - 34, torsoTop + 8, 68, 38, 12);
    ctx.fill();

    // Subtle paper-cutout fold shadow
    ctx.fillStyle = "rgba(15, 23, 42, 0.12)";
    drawRoundedRect(ctx, cx, torsoTop + 4, torsoW / 2 - 4, torsoH - 8, 28);
    ctx.fill();
  }

  // Arms
  const armW = 32;
  const armH = 112;
  ctx.fillStyle = isOutlinePass ? bible.paperEdgeColor : bible.outfitPrimary;
  drawRoundedRect(
    ctx,
    cx - torsoW / 2 - armW + 10 - pad,
    torsoTop + 18 - pad,
    armW + pad * 2,
    armH + pad * 2,
    16 + pad
  );
  ctx.fill();
  drawRoundedRect(
    ctx,
    cx + torsoW / 2 - 10 - pad,
    torsoTop + 18 - pad,
    armW + pad * 2,
    armH + pad * 2,
    16 + pad
  );
  ctx.fill();

  // Legs
  const legW = 36;
  const legH = 92;
  const legY = torsoTop + torsoH - 18;
  ctx.fillStyle = isOutlinePass ? bible.paperEdgeColor : "#1e293b";
  drawRoundedRect(
    ctx,
    cx - 46 - pad,
    legY - pad,
    legW + pad * 2,
    legH + pad * 2,
    14 + pad
  );
  ctx.fill();
  drawRoundedRect(
    ctx,
    cx + 10 - pad,
    legY - pad,
    legW + pad * 2,
    legH + pad * 2,
    14 + pad
  );
  ctx.fill();

  // Head
  ctx.fillStyle = isOutlinePass ? bible.paperEdgeColor : bible.skinColor;
  ctx.beginPath();
  ctx.arc(cx, headY, headR + pad, 0, Math.PI * 2);
  ctx.fill();

  // Hair / hat
  ctx.fillStyle = isOutlinePass ? bible.paperEdgeColor : bible.hairColor;
  ctx.beginPath();
  ctx.arc(cx, headY - 12, headR + 4 + pad, Math.PI, Math.PI * 2);
  ctx.fill();

  if (bible.hairStyle === "bun") {
    ctx.beginPath();
    ctx.arc(cx, headY - headR - 14, 28 + pad, 0, Math.PI * 2);
    ctx.fill();
  } else if (bible.hairStyle === "spiky") {
    ctx.beginPath();
    ctx.moveTo(cx - 56 - pad, headY - headR + 12);
    ctx.lineTo(cx - 20, headY - headR - 36 - pad);
    ctx.lineTo(cx + 8, headY - headR - 8);
    ctx.lineTo(cx + 38, headY - headR - 32 - pad);
    ctx.lineTo(cx + 58 + pad, headY - headR + 14);
    ctx.closePath();
    ctx.fill();
  } else if (bible.hairStyle === "cap") {
    ctx.fillStyle = isOutlinePass ? bible.paperEdgeColor : bible.outfitSecondary;
    drawRoundedRect(
      ctx,
      cx - headR - 8 - pad,
      headY - headR * 0.62 - pad,
      headR * 2 + 24 + pad * 2,
      24 + pad * 2,
      10
    );
    ctx.fill();
  }

  // Optional handheld prop
  if (bible.prop !== "none") {
    const propX = cx + torsoW / 2 + 12;
    const propY = torsoTop + 72;
    ctx.fillStyle = isOutlinePass ? bible.paperEdgeColor : bible.outfitSecondary;
    if (bible.prop === "book") {
      drawRoundedRect(ctx, propX - 24 - pad, propY - 26 - pad, 48 + pad * 2, 60 + pad * 2, 6);
      ctx.fill();
    } else if (bible.prop === "gavel") {
      drawRoundedRect(ctx, propX - 8 - pad, propY - 36 - pad, 16 + pad * 2, 54 + pad * 2, 4);
      ctx.fill();
      drawRoundedRect(ctx, propX - 26 - pad, propY - 46 - pad, 52 + pad * 2, 22 + pad * 2, 6);
      ctx.fill();
    } else if (bible.prop === "mic") {
      drawRoundedRect(ctx, propX - 6 - pad, propY - 12 - pad, 12 + pad * 2, 44 + pad * 2, 4);
      ctx.fill();
      ctx.beginPath();
      ctx.arc(propX, propY - 20, 14 + pad, 0, Math.PI * 2);
      ctx.fill();
    } else {
      drawRoundedRect(ctx, propX - 18 - pad, propY - 20 - pad, 36 + pad * 2, 42 + pad * 2, 8);
      ctx.fill();
    }
  }

  if (isOutlinePass) return;

  // Facial features
  const eyeY = headY + 4;
  ctx.fillStyle = "#111827";
  ctx.beginPath();
  ctx.arc(cx - 26, eyeY, 8, 0, Math.PI * 2);
  ctx.arc(cx + 26, eyeY, 8, 0, Math.PI * 2);
  ctx.fill();

  // Eye highlights
  ctx.fillStyle = "#ffffff";
  ctx.beginPath();
  ctx.arc(cx - 23, eyeY - 3, 2.8, 0, Math.PI * 2);
  ctx.arc(cx + 29, eyeY - 3, 2.8, 0, Math.PI * 2);
  ctx.fill();

  // Eyebrows based on expression
  ctx.strokeStyle = "#111827";
  ctx.lineWidth = 4.5;
  ctx.lineCap = "round";
  ctx.beginPath();
  if (expression === "serious") {
    ctx.moveTo(cx - 38, eyeY - 18);
    ctx.lineTo(cx - 14, eyeY - 11);
    ctx.moveTo(cx + 38, eyeY - 18);
    ctx.lineTo(cx + 14, eyeY - 11);
  } else if (expression === "surprised") {
    ctx.moveTo(cx - 38, eyeY - 22);
    ctx.lineTo(cx - 14, eyeY - 24);
    ctx.moveTo(cx + 14, eyeY - 24);
    ctx.lineTo(cx + 38, eyeY - 22);
  } else {
    ctx.moveTo(cx - 36, eyeY - 15);
    ctx.lineTo(cx - 16, eyeY - 16);
    ctx.moveTo(cx + 16, eyeY - 16);
    ctx.lineTo(cx + 36, eyeY - 15);
  }
  ctx.stroke();

  // Mouth driven by quantized mouthStep (0..3) and expression
  const mouthY = headY + 34;
  ctx.fillStyle = "#991b1b";
  if (mouthStep === 0) {
    ctx.strokeStyle = "#111827";
    ctx.lineWidth = 4.5;
    ctx.beginPath();
    if (expression === "happy") {
      ctx.arc(cx, mouthY - 4, 15, 0.15 * Math.PI, 0.85 * Math.PI);
    } else if (expression === "surprised") {
      ctx.arc(cx, mouthY + 2, 7, 0, Math.PI * 2);
    } else {
      ctx.moveTo(cx - 14, mouthY);
      ctx.lineTo(cx + 14, mouthY);
    }
    ctx.stroke();
  } else {
    const openH = 6 + mouthStep * 5;
    ctx.beginPath();
    ctx.ellipse(cx, mouthY + 2, 14, openH, 0, 0, Math.PI * 2);
    ctx.fill();
  }
}

/**
 * Generates (and caches) a 2D paper-cutout character CanvasTexture
 * with a crisp white paperEdge border and transparent background
 * so Three.js shadow maps cast the exact silhouette onto the 3D floor.
 */
export function getCharacterCutoutTexture(
  bible: CharacterBible,
  mouthOpen: number,
  expressionOverride?: CharacterExpression
): THREE.CanvasTexture {
  const expression = expressionOverride ?? bible.expression;
  const mouthStep = Math.max(0, Math.min(3, Math.round(mouthOpen * 3)));
  const cacheKey = JSON.stringify({
    s: bible.silhouette,
    sk: bible.skinColor,
    hc: bible.hairColor,
    hs: bible.hairStyle,
    op: bible.outfitPrimary,
    os: bible.outfitSecondary,
    pr: bible.prop,
    ec: bible.paperEdgeColor,
    ew: bible.paperEdgeWidth,
    ex: expression,
    ms: mouthStep,
  });

  const existing = TEXTURE_CACHE.get(cacheKey);
  if (existing) {
    return existing;
  }

  const canvas = document.createElement("canvas");
  canvas.width = 512;
  canvas.height = 640;
  const ctx = canvas.getContext("2d");
  if (ctx) {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (bible.paperEdgeWidth > 0) {
      drawCharacterLayer(
        ctx,
        bible,
        expression,
        mouthStep,
        true,
        bible.paperEdgeWidth
      );
    }
    drawCharacterLayer(ctx, bible, expression, mouthStep, false, 0);
  }

  const texture = new THREE.CanvasTexture(canvas);
  texture.colorSpace = THREE.SRGBColorSpace;
  texture.needsUpdate = true;
  TEXTURE_CACHE.set(cacheKey, texture);
  return texture;
}
