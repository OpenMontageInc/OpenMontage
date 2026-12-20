import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { createDisplacedClusterGeometry } from "../library/foliageMath.ts";
import { getCatalogEntries } from "../library/catalogRegistry.ts";

test("all procedural catalog.json entries are registered in library/index.ts", () => {
  const indexSrc = fs.readFileSync(path.resolve(import.meta.dirname, "../library/index.ts"), "utf8");
  for (const entry of getCatalogEntries()) {
    if (entry.builderId) {
      assert.ok(indexSrc.includes(`"${entry.builderId}"`), `Missing builder registration in library/index.ts: ${entry.builderId}`);
    }
  }
});

test("createDisplacedClusterGeometry is deterministic and stays within organic triangle budget", () => {
  const g1 = createDisplacedClusterGeometry(1.0, 1, 7, 0.78);
  const g2 = createDisplacedClusterGeometry(1.0, 1, 7, 0.78);
  assert.deepEqual(
    Array.from(g1.attributes.position.array),
    Array.from(g2.attributes.position.array)
  );
  const triCount = g1.index ? g1.index.count / 3 : g1.attributes.position.count / 3;
  assert.ok(triCount <= 200, `Single foliage cluster should stay <= 200 tris, got ${triCount}`);
});

test("v3 library builders contain zero EdgesGeometry wireframes and zero Math.random", () => {
  for (const file of ["foliageMath.ts", "FoliageParts.tsx", "VehicleParts.tsx", "ArchitectureParts.tsx", "GlbAsset.tsx"]) {
    const src = fs.readFileSync(path.resolve(import.meta.dirname, "../library", file), "utf8");
    assert.equal(src.includes("EdgesGeometry"), false, `${file} must not use EdgesGeometry`);
    assert.equal(src.includes("Math.random"), false, `${file} must not use Math.random`);
  }
});
