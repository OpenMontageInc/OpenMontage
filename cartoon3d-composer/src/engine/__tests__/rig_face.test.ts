import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { evaluateStickmanPose } from "../springRig.ts";
import { SUPPORTED_EXPRESSIONS } from "../faceCanvas.ts";
import { drawComicOutfit } from "../outfitCanvas.ts";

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
    quadraticCurveTo: (cx: number, cy: number, x: number, y: number) => ops.push(`qc:${cx.toFixed(1)},${cy.toFixed(1)},${x.toFixed(1)},${y.toFixed(1)}`),
    fill: () => ops.push(`fl:${fillStyle}`),
    stroke: () => ops.push(`st:${strokeStyle}:${lineWidth}`),
  } as unknown as CanvasRenderingContext2D;
  return { ctx, ops };
}

test("evaluateStickmanPose is 100% deterministic and never frozen during idle", () => {
  const p1 = evaluateStickmanPose({ frame: 15, fps: 30, action: "idle", expression: "neutral", seed: 7 });
  const p2 = evaluateStickmanPose({ frame: 15, fps: 30, action: "idle", expression: "neutral", seed: 7 });
  assert.deepEqual(p1, p2);

  const p3 = evaluateStickmanPose({ frame: 35, fps: 30, action: "idle", expression: "neutral", seed: 7 });
  assert.notEqual(p1.torsoBreathScaleY, p3.torsoBreathScaleY, "idle character must breathe continuously");
});

test("silent pauses keep mouthOpen === 0 while active rigTuple opens mouth", () => {
  const silent = evaluateStickmanPose({
    frame: 50,
    fps: 30,
    action: "talk",
    expression: "serious",
    seed: 1,
    isSpeaking: true,
    rigTuples: [[0, 10, 1.0]],
  });
  assert.equal(silent.mouthOpen, 0);

  const speaking = evaluateStickmanPose({
    frame: 5,
    fps: 30,
    action: "talk",
    expression: "serious",
    seed: 1,
    isSpeaking: true,
    rigTuples: [[0, 10, 1.2]],
  });
  assert.ok(speaking.mouthOpen > 0.15);
});

test("run and pull_lever produce distinct articulated limb angles and sweat drops when straining", () => {
  const runA = evaluateStickmanPose({ frame: 0, fps: 30, action: "run", expression: "panicked", seed: 2 });
  const runB = evaluateStickmanPose({ frame: 7, fps: 30, action: "run", expression: "panicked", seed: 2 });
  assert.notEqual(runA.leftLeg.hipX, runB.leftLeg.hipX);
  assert.ok(Math.abs(runA.leftArm.elbowX) > 0.4);

  const pull = evaluateStickmanPose({
    frame: 20,
    fps: 30,
    action: "pull_lever",
    expression: "straining",
    seed: 2,
    leverProgress: 0.6,
  });
  assert.ok(pull.torsoLeanX <= -0.18, "pull_lever should lean torso back under strain");
  assert.ok(pull.leftArm.shoulderX <= -0.95 && pull.leftArm.elbowX >= -0.35);
  assert.equal(pull.sweatActive, true);
});

test("seated poses keep groundedOffsetY calibrated for upholstered cabin seats without clipping", () => {
  for (const action of ["sit_calm", "sit_sleeping", "hold_baby"] as const) {
    const pose = evaluateStickmanPose({ frame: 10, fps: 30, action, expression: "neutral", seed: 1 });
    assert.ok(
      pose.groundedOffsetY >= -0.26 && pose.groundedOffsetY <= -0.16,
      `${action} groundedOffsetY=${pose.groundedOffsetY} must sit cleanly on cushion`
    );
  }
});

test("outfitCanvas draws deterministic distinct comic outfits across all 4 vestStyle variants", () => {
  const styles = ["coat", "jacket", "vest", "dress"] as const;
  const signatures = new Set<string>();
  for (const vestStyle of styles) {
    const r1 = makeRecordingCtx();
    const r2 = makeRecordingCtx();
    drawComicOutfit(r1.ctx, {
      vestStyle,
      primaryColor: "#1d4ed8",
      secondaryColor: "#f59e0b",
      pantsColor: "#1e293b",
    });
    drawComicOutfit(r2.ctx, {
      vestStyle,
      primaryColor: "#1d4ed8",
      secondaryColor: "#f59e0b",
      pantsColor: "#1e293b",
    });
    assert.deepEqual(r1.ops, r2.ops);
    assert.ok(r1.ops.length > 12);
    signatures.add(r1.ops.join("|"));
  }
  assert.equal(signatures.size, 4);
});

test("SUPPORTED_EXPRESSIONS covers all 12 core Face v3.3 expressions and zero Math.random in engine files", () => {
  for (const expr of [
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
  ]) {
    assert.ok(SUPPORTED_EXPRESSIONS.includes(expr as never), `Missing expression: ${expr}`);
  }
  for (const rel of [
    "../springRig.ts",
    "../faceCanvas.ts",
    "../outfitCanvas.ts",
    "../pbrTextures.ts",
    "../cache.ts",
    "../library/catalogRegistry.ts",
  ]) {
    const src = fs.readFileSync(path.resolve(import.meta.dirname, rel), "utf8");
    assert.equal(src.includes("Math.random"), false, `${rel} must not use Math.random`);
  }
});
