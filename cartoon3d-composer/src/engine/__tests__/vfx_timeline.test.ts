import test from "node:test";
import assert from "node:assert/strict";
import {
  computeTransitionOverlay,
  computeLightningBoost,
  resolveActiveShot,
} from "../vfxMath.ts";
import { C3DStorySpecSchema } from "../../lib/schema.ts";

const SAMPLE = C3DStorySpecSchema.parse({
  comp: "StoryShort3D",
  durationInFrames: 300,
  fps: 30,
  cast: { m: { id: "m", name: "Minh" } },
  shots: [
    {
      id: "sh01",
      start_sec: 0,
      end_sec: 5,
      worldPreset: "railway_station",
      camera: { from: [0, 2, 6], to: [0, 2, 5], lookFrom: [0, 1, 0], lookTo: [0, 1, 0], safeCenter: [0.44, 0.44] },
      actors: [],
    },
    {
      id: "sh02",
      start_sec: 5,
      end_sec: 10,
      worldPreset: "train_cabin",
      transitionIn: { type: "flash", durationFrames: 8 },
      camera: { from: [0, 1.5, 4], to: [0, 1.5, 3], lookFrom: [0, 1.2, 0], lookTo: [0, 1.2, 0], safeCenter: [0.44, 0.44] },
      actors: [],
    },
  ],
});

test("resolveActiveShot clamps cleanly at boundaries and gaps without returning undefined", () => {
  assert.equal(resolveActiveShot(SAMPLE.shots, 0).shot.id, "sh01");
  assert.equal(resolveActiveShot(SAMPLE.shots, 5.0).shot.id, "sh02");
  assert.equal(resolveActiveShot(SAMPLE.shots, 12.0).shot.id, "sh02");
});

test("computeTransitionOverlay peaks at cut start and decays to 0 by durationFrames", () => {
  const f0 = computeTransitionOverlay("flash", 0, 8);
  const f4 = computeTransitionOverlay("flash", 4, 8);
  const f8 = computeTransitionOverlay("flash", 8, 8);
  assert.ok(f0.opacity > 0.7);
  assert.ok(f4.opacity > 0 && f4.opacity < f0.opacity);
  assert.equal(f8.opacity, 0);
  assert.equal(computeTransitionOverlay("cut", 0, 8).opacity, 0);
});

test("computeLightningBoost spikes inside event window and returns 0 outside", () => {
  const events = [{ type: "lightning_flash" as const, start_sec: 1.0, end_sec: 1.4, intensity: 1.0 }];
  assert.equal(computeLightningBoost(events, 0.5), 0);
  assert.ok(computeLightningBoost(events, 1.1) > 0.2);
  assert.equal(computeLightningBoost(events, 1.5), 0);
});
