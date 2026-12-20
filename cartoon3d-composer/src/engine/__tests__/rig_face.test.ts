import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { evaluateStickmanPose } from "../springRig.ts";
import { SUPPORTED_EXPRESSIONS } from "../faceCanvas.ts";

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
  assert.ok(pull.torsoLeanX < -0.15, "pull_lever should lean torso back under strain");
  assert.equal(pull.sweatActive, true);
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
  for (const rel of ["../springRig.ts", "../faceCanvas.ts"]) {
    const src = fs.readFileSync(path.resolve(import.meta.dirname, rel), "utf8");
    assert.equal(src.includes("Math.random"), false, `${rel} must not use Math.random`);
  }
});
