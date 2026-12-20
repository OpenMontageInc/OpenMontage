import test from "node:test";
import assert from "node:assert/strict";
import {
  createWorldRegistry,
  getWorldGroundY,
  computeTrainWheelAngle,
} from "../worldMath.ts";
import { METRIC_SCALE } from "../scale.ts";

test("world registry resolves built-ins, registers custom sets, and throws on unknown customSetId", () => {
  const reg = createWorldRegistry({
    railway_station: "station",
    railway_track: "track",
    railway_switch: "switch",
    railway_landslide: "landslide",
    train_cabin: "cabin",
    diorama_stage: "diorama",
    courtroom: "court",
  });
  assert.equal(reg.resolve("railway_station"), "station");
  assert.throws(() => reg.resolve("custom", "nonexistent_set"), /nonexistent_set/);
  reg.registerCustomSet("test_volcano", "volcano");
  assert.equal(reg.resolve("custom", "test_volcano"), "volcano");
});

test("getWorldGroundY returns platform elevation at station and 0 on tracks, and wheel rotation is deterministic", () => {
  assert.equal(getWorldGroundY("railway_station", 0, 3.2), METRIC_SCALE.PLATFORM_HEIGHT);
  assert.equal(getWorldGroundY("railway_station", 0, 0), 0);
  assert.equal(getWorldGroundY("train_cabin", 0, 0), 0);

  const a1 = computeTrainWheelAngle(10, 0.55);
  const a2 = computeTrainWheelAngle(10, 0.55);
  assert.equal(a1, a2);
  assert.ok(Math.abs(a1 - 10 / 0.55) < 1e-6);
});
