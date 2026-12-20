import test from "node:test";
import assert from "node:assert/strict";
import { C3DStorySpecSchema } from "../../lib/schema.ts";
import {
  computeGlbNormalizationTransform,
  findCatalogAsset,
  getCatalogEntries,
  resolveAssetSource,
  sanitizeGlbFileName,
  searchCatalogAssets,
} from "../library/catalogRegistry.ts";

test("catalog.json loads cleanly with required channel assets and tag search", () => {
  const entries = getCatalogEntries();
  assert.ok(entries.length >= 13);
  for (const id of [
    "tree_pine",
    "tree_broadleaf",
    "boulder_cluster",
    "landslide_mound",
    "spoked_wheel",
    "express_locomotive",
    "passenger_carriage",
    "track_bed_detailed",
    "station_canopy_detailed",
    "signal_tower_detailed",
    "switch_lever_detailed",
    "cabin_seat_bench",
    "hanging_lamp",
  ]) {
    assert.ok(findCatalogAsset(id), `Missing catalog entry: ${id}`);
  }
  const foliage = searchCatalogAssets({ category: "foliage" });
  assert.ok(foliage.some((e) => e.id === "tree_pine"));
});

test("resolveAssetSource prioritizes valid .glb override, rejects traversal, and honors disableGlbIds fallback", () => {
  assert.equal(sanitizeGlbFileName("pine_hero.glb"), "pine_hero.glb");
  assert.equal(sanitizeGlbFileName("../../secret.glb"), null);
  assert.equal(sanitizeGlbFileName("sub/dir.glb"), null);
  assert.equal(sanitizeGlbFileName("not_a_glb.png"), null);

  const proc = resolveAssetSource("tree_pine");
  assert.equal(proc.kind, "procedural");
  assert.equal(proc.builderId, "tree_pine");

  const glb = resolveAssetSource("tree_pine", { glbOverride: "custom_pine.glb" });
  assert.equal(glb.kind, "glb");
  assert.equal(glb.glbFile, "custom_pine.glb");
  assert.equal(glb.fallbackBuilderId, "tree_pine");

  const fallback = resolveAssetSource("tree_pine", {
    glbOverride: "custom_pine.glb",
    disableGlbIds: new Set(["tree_pine"]),
  });
  assert.equal(fallback.kind, "procedural");
});

test("computeGlbNormalizationTransform scales to targetHeightM, grounds min.y to 0, and guards degenerate boxes", () => {
  const norm = computeGlbNormalizationTransform([-0.25, 0.5, -0.25], [0.25, 1.0, 0.25], 2.0);
  assert.equal(norm.scale, 4);
  assert.deepEqual(norm.offset, [0, -2, 0]);

  const deg = computeGlbNormalizationTransform([0, 0, 0], [0, 0, 0], 2.0);
  assert.equal(deg.scale, 1);
  assert.deepEqual(deg.offset, [0, 0, 0]);

  const inf = computeGlbNormalizationTransform([Infinity, Infinity, Infinity], [-Infinity, -Infinity, -Infinity], 2.0);
  assert.equal(inf.scale, 1);
  assert.deepEqual(inf.offset, [0, 0, 0]);
});

test("C3DStorySpecSchema stays backwards-compatible when v3 qualityTier and shots[].props are omitted, and parses them when provided", () => {
  const v2 = C3DStorySpecSchema.parse({
    shots: [{
      id: "sh01",
      start_sec: 0,
      end_sec: 3,
      camera: { from: [0, 2, 5], to: [0, 2, 4], lookFrom: [0, 1, 0], lookTo: [0, 1, 0] },
    }],
  });
  assert.equal(v2.qualityTier, "high");
  assert.deepEqual(v2.shots[0].props, []);

  const v3 = C3DStorySpecSchema.parse({
    qualityTier: "lite",
    shots: [{
      id: "sh01",
      start_sec: 0,
      end_sec: 3,
      camera: { from: [0, 2, 5], to: [0, 2, 4], lookFrom: [0, 1, 0], lookTo: [0, 1, 0] },
      props: [{ assetId: "tree_pine", position: [2, 0, -4], heightM: 7.5 }],
    }],
  });
  assert.equal(v3.qualityTier, "lite");
  assert.equal(v3.shots[0].props[0].assetId, "tree_pine");
});
