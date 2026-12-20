import test from "node:test";
import assert from "node:assert/strict";
import * as THREE from "three";
import {
  clearEngineCaches,
  getCachedGeometry,
  getCachedMaterial,
  getEngineCacheStats,
} from "../cache.ts";
import {
  PBR_SURFACE_PATTERNS,
  drawPbrSurfaceMaps,
  getPbrMaterialDefaults,
} from "../pbrTextures.ts";

function makeRecordingCtx() {
  const ops: string[] = [];
  let fillStyle = "";
  let strokeStyle = "";
  let lineWidth = 1;
  const ctx = {
    get fillStyle() { return fillStyle; },
    set fillStyle(v: string) { fillStyle = v; },
    get strokeStyle() { return strokeStyle; },
    set strokeStyle(v: string) { strokeStyle = v; },
    get lineWidth() { return lineWidth; },
    set lineWidth(v: number) { lineWidth = v; },
    fillRect: (x: number, y: number, w: number, h: number) => ops.push(`fr:${fillStyle}:${x},${y},${w},${h}`),
    strokeRect: (x: number, y: number, w: number, h: number) => ops.push(`sr:${strokeStyle}:${x},${y},${w},${h}`),
    beginPath: () => ops.push("bp"),
    closePath: () => ops.push("cp"),
    moveTo: (x: number, y: number) => ops.push(`mt:${x.toFixed(1)},${y.toFixed(1)}`),
    lineTo: (x: number, y: number) => ops.push(`lt:${x.toFixed(1)},${y.toFixed(1)}`),
    arc: (x: number, y: number, r: number) => ops.push(`ar:${x.toFixed(1)},${y.toFixed(1)},${r.toFixed(1)}`),
    ellipse: (x: number, y: number, rx: number, ry: number) => ops.push(`el:${x.toFixed(1)},${y.toFixed(1)},${rx.toFixed(1)},${ry.toFixed(1)}`),
    fill: () => ops.push(`fl:${fillStyle}`),
    stroke: () => ops.push(`st:${strokeStyle}:${lineWidth}`),
  } as unknown as CanvasRenderingContext2D;
  return { ctx, ops };
}

test("cache deduplicates identical geometry/material keys and reports stats", () => {
  clearEngineCaches();
  let calls = 0;
  const g1 = getCachedGeometry("box:1:1:1", () => { calls++; return new THREE.BoxGeometry(1, 1, 1); });
  const g2 = getCachedGeometry("box:1:1:1", () => { calls++; return new THREE.BoxGeometry(1, 1, 1); });
  assert.strictEqual(g1, g2);
  assert.equal(calls, 1);

  const m1 = getCachedMaterial("mat:red", () => new THREE.MeshStandardMaterial({ color: "#dc2626" }));
  const m2 = getCachedMaterial("mat:red", () => new THREE.MeshStandardMaterial({ color: "#dc2626" }));
  assert.strictEqual(m1, m2);
  assert.deepEqual(getEngineCacheStats(), { geometries: 1, materials: 1, textures: 0, glbs: 0 });
  clearEngineCaches();
});

test("pbrTextures covers all 10 channel patterns deterministically across albedo, bump, and roughness", () => {
  assert.equal(PBR_SURFACE_PATTERNS.length, 10);
  for (const pattern of PBR_SURFACE_PATTERNS) {
    const a1 = makeRecordingCtx(), b1 = makeRecordingCtx(), r1 = makeRecordingCtx();
    const a2 = makeRecordingCtx(), b2 = makeRecordingCtx(), r2 = makeRecordingCtx();
    drawPbrSurfaceMaps(a1.ctx, b1.ctx, r1.ctx, pattern, "#7c5c3e", 512);
    drawPbrSurfaceMaps(a2.ctx, b2.ctx, r2.ctx, pattern, "#7c5c3e", 512);
    assert.deepEqual(a1.ops, a2.ops, `${pattern} albedo must be deterministic`);
    assert.deepEqual(b1.ops, b2.ops, `${pattern} bump must be deterministic`);
    assert.deepEqual(r1.ops, r2.ops, `${pattern} roughness must be deterministic`);
    assert.ok(a1.ops.length > 10 && b1.ops.length > 10 && r1.ops.length > 5);
    const defs = getPbrMaterialDefaults(pattern);
    assert.ok(defs.defaultBumpScale >= 0.02 && defs.defaultBumpScale <= 0.16);
    assert.ok(defs.defaultRoughness >= 0.15 && defs.defaultRoughness <= 1.0);
  }
});
