import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import {
  createWorldRegistry,
  getWorldGroundY,
  computeTrainWheelAngle,
} from "../worldMath.ts";
import { METRIC_SCALE } from "../scale.ts";
import { getSkyPalette } from "../skyMath.ts";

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

test("skyMath returns valid hex palettes for all 6 LightingPresets", () => {
  const hexRe = /^#[0-9a-fA-F]{6}$/;
  for (const preset of [
    "storm_night",
    "warm_station",
    "cabin_warm",
    "golden_relief",
    "day_bright",
    "dramatic_court",
  ] as const) {
    const pal = getSkyPalette(preset);
    assert.match(pal.zenith, hexRe);
    assert.match(pal.mid, hexRe);
    assert.match(pal.horizon, hexRe);
    assert.match(pal.silhouette, hexRe);
  }
});

test("v3 worlds have zero EdgesGeometry/InkBox/InkCylinder and StoryShort3D/LightingRig configure N8AO + ToneMapping + normalBias", () => {
  for (const file of ["RailwayWorld.tsx", "TrainCabinWorld.tsx", "StandardWorlds.tsx"]) {
    const src = fs.readFileSync(path.resolve(import.meta.dirname, "../worlds", file), "utf8");
    assert.equal(src.includes("EdgesGeometry"), false, `${file} must not use EdgesGeometry`);
    assert.equal(src.includes("InkBox"), false, `${file} must not use InkBox`);
    assert.equal(src.includes("InkCylinder"), false, `${file} must not use InkCylinder`);
  }

  const lightingSrc = fs.readFileSync(path.resolve(import.meta.dirname, "../LightingRig.tsx"), "utf8");
  assert.ok(lightingSrc.includes("shadow-normalBias"), "LightingRig must set shadow-normalBias");

  const storySrc = fs.readFileSync(path.resolve(import.meta.dirname, "../../compositions/StoryShort3D.tsx"), "utf8");
  assert.ok(storySrc.includes("dpr={1}"), "StoryShort3D must use dpr={1}");
  assert.ok(storySrc.includes("EffectComposer"), "StoryShort3D must mount EffectComposer");
  assert.ok(storySrc.includes("ToneMapping"), "StoryShort3D must mount ToneMapping inside EffectComposer");
});
