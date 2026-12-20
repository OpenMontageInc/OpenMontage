# Cartoon 3D Engine v3 (Visual Fidelity Upgrade & Lookup-First Asset Library) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade `cartoon3d-composer/` to Engine v3 — tactile procedural PBR environments + `N8AO` + `SkyDome`, smooth-mesh illustrated-outfit `Stickman3D` v3, high-detail organic/mechanical procedural builders, and a Lookup-First Unified Asset Library (`catalog.json` + optional `.glb` priority slot + RAM cache) — proven by re-rendering `output/nguoi-gac-ghi-300-hanh-khach/final.mp4` under `6 GB` VRAM on `--gl angle`.

**Architecture:** All channel assets resolve through a unified `catalog.json` + `src/engine/library/` layer in Lookup-First order (optional local `.glb` in `public/assets/glb/` normalized to `1u = 1m` via Remotion `staticFile()` + `delayRender()` → parametric procedural builder backed by module-level RAM caches in `cache.ts` → author & register new builder only if missing). `StoryShort3D` renders a single `dpr={1}` `<ThreeCanvas>` with `<EffectComposer multisampling={0}>` (`N8AO halfRes` + `ToneMapping ACES_FILMIC`), zero `EdgesGeometry` wireframes on v3 worlds, and declarative `shots[].props[]` placement validated pre-render by `tools/video/cartoon3d_renderer.py`.

**Tech Stack:** React 19, Three.js `0.174` (`GLTFLoader` built-in), `@react-three/fiber` v9, `@react-three/postprocessing` v3 + `n8ao` + `postprocessing`, Remotion `4.0.484`, Zod `3.24`, TypeScript `5.7` (`node:test`), Python `3.12` (`python -m pytest`).

**Spec:** `docs/superpowers/specs/2026-12-21-cartoon3d-engine-v3-visual-upgrade-design.md`

---

## Global Constraints

- **Zero New Dependencies:** Use only packages already in `cartoon3d-composer/package.json` and Python 3.12 stdlib + Pillow (no `vitest`, `jsdom`, `canvas`, or extra 3D packages).
- **Hardware & VRAM Ceiling:** Windows PowerShell 5.1, Node `v24.22.1`, GTX 1660 SUPER (`6,144 MiB` hard VRAM ceiling; target `<= 5,200 MiB`; full `56.9s` render `<= 6 min` on `--gl angle`).
- **Determinism:** Zero `Math.random()` anywhere in `cartoon3d-composer/src/engine/**`; every texture, noise displacement, pose, and motion must be deterministic from explicit seeds and `useCurrentFrame()`.
- **Shadow Acne Prevention:** Key directional light in `LightingRig.tsx` MUST set `shadow-normalBias={0.03}` and `shadow-bias={-0.0003}`.
- **`.glb` Guardrails:** Local only under `cartoon3d-composer/public/assets/glb/`, `<= 3 MB` (`3,145,728` bytes), `<= 30,000` triangles, normalized to metric `targetHeightM` (`1u = 1m`) with bottom at `y = 0`.
- **JSON Import Standard:** `tsconfig.json` enables `"resolveJsonModule": true`; import `catalog.json` via `import catalogJson from "./catalog.json" with { type: "json" }` (verified across Node 24, `tsc`, and `@remotion/bundler`).
- **Backwards Compatibility:** Legacy `DioramaShort`, `PaintedShort`, `CourtPBRShort`, existing v2 `story_spec.json`, `getPaintedSurfaceTexture()`, and all 23 existing Python tests + 14 existing TS tests MUST remain green.
- **Test Commands:** TS typecheck via `npm run typecheck`, TS unit tests via `node --test src/engine/__tests__/*.test.ts`, Python tests via `python -m pytest tests/test_cartoon3d_renderer.py -q`.

## Review Focus

1. **Path traversal or malformed `.glb` filename** (e.g. `../../evil.glb` or truncated non-glTF binary) in `catalog.json` or `shots[].props[].glbOverride` → rejected cleanly by `sanitizeGlbFileName()` (Task 2) and `inspect_glb_budget()` (Task 6) before Chromium spawns.
2. **Oversized (`> 3 MB` or `> 30,000` tris) or missing `.glb`** → falls back cleanly to procedural `builderId` with structured warning when `builderId` exists; fails fast in Tier 1 static QA when `builderId` is `null` (Task 6).
3. **Degenerate/empty `.glb` bounding box** (`size.y <= 0` or non-finite bounds) → `computeGlbNormalizationTransform()` returns safe finite `{ scale: 1, offset: [0, 0, 0] }` without `NaN`/`Infinity` (Task 2).
4. **Non-indexed primitives (`attributes.POSITION` without `indices`) and multi-mesh `.glb` files** → Python `inspect_glb_budget()` accurately sums triangles across both indexed and non-indexed primitives (Task 6).
5. **Existing v2 `story_spec.json` omitting v3 fields** (`qualityTier` and `shots[].props` absent) → parses cleanly with defaults `qualityTier: "high"` and `props: []` in both Zod schema (Task 2) and Python Tier 1 QA (Task 6).

---

## File Structure

| Path | Action | Responsibility |
|---|---|---|
| `cartoon3d-composer/tsconfig.json` | Modify | Enable `"resolveJsonModule": true` for ESM JSON imports |
| `cartoon3d-composer/src/engine/cache.ts` | Create | Tier-2 RAM cache (`BufferGeometry`, `Material`, `CanvasTexture`, `GLTF` promises) + `clearEngineCaches()` |
| `cartoon3d-composer/src/engine/pbrTextures.ts` | Create | Deterministic 512×512 `{ map, bumpMap, roughnessMap }` procedural PBR packs for 10 channel patterns + injectable 2D-context helpers |
| `cartoon3d-composer/src/engine/paintedTextures.ts` | Modify | Backwards-compatible wrapper delegating to `pbrTextures.ts` |
| `cartoon3d-composer/src/lib/schema.ts` | Modify | Add `ShotPropSchema`, `shots[].props`, `qualityTier`, `CatalogAssetSchema` |
| `cartoon3d-composer/scripts/render.mjs` | Modify | Pass `publicDir: path.join(PROJECT_ROOT, "public")` to `bundle()` |
| `cartoon3d-composer/public/assets/glb/.gitkeep` | Create | Local drop-in `.glb` directory served via Remotion `staticFile()` |
| `cartoon3d-composer/src/engine/library/catalog.json` | Create | Machine-readable channel asset catalog (Lookup-First index) |
| `cartoon3d-composer/src/engine/library/catalogRegistry.ts` | Create | Pure TS catalog query/resolution, `sanitizeGlbFileName()`, `computeGlbNormalizationTransform()` |
| `cartoon3d-composer/src/engine/library/GlbAsset.tsx` | Create | Remotion-safe `GLTFLoader` + `delayRender()`/`continueRender()` + RAM promise cache + fallback |
| `cartoon3d-composer/src/engine/library/index.ts` | Create | Procedural builder registry + `<LibraryAsset>` lookup component |
| `cartoon3d-composer/src/engine/outfitCanvas.ts` | Create | Deterministic 512×512 illustrated 2D comic outfit textures (`coat`, `jacket`, `vest`, `dress`) |
| `cartoon3d-composer/src/engine/faceCanvas.ts` | Modify | Crisp comic expression refinements |
| `cartoon3d-composer/src/engine/springRig.ts` | Modify | Seated (`sit_calm`, `sit_sleeping`, `hold_baby`) and `pull_lever` anti-clipping angle/height tuning |
| `cartoon3d-composer/src/engine/Stickman3D.tsx` | Modify | `32×32` head + lit face decal (`polygonOffset`), `16×24` outfit-mapped torso, smooth-normal extruded `#0f172a` ink outline, hair highlights |
| `cartoon3d-composer/src/engine/library/foliageMath.ts` | Create | Pure TS deterministic displaced foliage/boulder geometry builder (`createDisplacedClusterGeometry`) testable in `node:test` |
| `cartoon3d-composer/src/engine/library/FoliageParts.tsx` | Create | Organic `tree_pine`, `tree_broadleaf`, `boulder_cluster`, `landslide_mound` (zero `EdgesGeometry`) |
| `cartoon3d-composer/src/engine/library/VehicleParts.tsx` | Create | `spoked_wheel`, `express_locomotive`, `passenger_carriage` (recessed windows, rivets, bogies, headlamp) |
| `cartoon3d-composer/src/engine/library/ArchitectureParts.tsx` | Create | `track_bed_detailed`, `station_canopy_detailed`, `signal_tower_detailed`, `switch_lever_detailed`, `cabin_seat_bench`, `hanging_lamp` |
| `cartoon3d-composer/src/engine/skyMath.ts` | Create | Pure TS `getSkyPalette(preset)` sky/horizon palette table testable in `node:test` |
| `cartoon3d-composer/src/engine/SkyDome.tsx` | Create | Gradient sky sphere + deterministic cloud wisps + silhouetted horizon mountain/treeline ring |
| `cartoon3d-composer/src/engine/LightingRig.tsx` | Modify | PBR-calibrated presets + `shadow-normalBias={0.03}` + `shadow-bias={-0.0003}` |
| `cartoon3d-composer/src/engine/worlds/RailwayWorld.tsx` | Modify | Compose railway sets from `library/` builders + `SkyDome` |
| `cartoon3d-composer/src/engine/worlds/TrainCabinWorld.tsx` | Modify | Enclosed carriage with end-wall & glass door, recessed side windows, upholstered backrest seats, luggage racks |
| `cartoon3d-composer/src/engine/worlds/StandardWorlds.tsx` | Modify | Upgrade `diorama_stage` & `courtroom` to `pbrTextures`, `OrganicPineTree`, `SkyDome`, zero `EdgesGeometry` |
| `cartoon3d-composer/src/compositions/StoryShort3D.tsx` | Modify | `dpr={1}`, `<EffectComposer multisampling={0}>` (`N8AO halfRes` + `ToneMapping ACES_FILMIC`), render declarative `activeShot.props[]` |
| `tools/video/cartoon3d_renderer.py` | Modify | `load_asset_catalog()`, `inspect_glb_budget()`, Tier 1 `shots[].props[]` & `.glb` budget/fallback enforcement |
| `skills/cartoon-3d/{SKILL.md,bible/style.md,bible/environment.md}` | Modify | Document Engine v3 PBR + Illustrated Look, Lookup-First `catalog.json`, `shots[].props[]`, `.glb` drop-in rules |
| `skills/pipelines/storytelling-shorts/{scene-plan,assets}-director.md` | Modify | Require `catalog.json` lookup before authoring specs/sets; fix stale Quality Gate line in `assets-director.md` |

---

### Task 1: Runtime Cache (`cache.ts`), Procedural PBR Packs (`pbrTextures.ts`), and `tsconfig` JSON Support

**Files:**
- Modify: `cartoon3d-composer/tsconfig.json:1-15`
- Create: `cartoon3d-composer/src/engine/cache.ts`
- Create: `cartoon3d-composer/src/engine/pbrTextures.ts`
- Modify: `cartoon3d-composer/src/engine/paintedTextures.ts:1-102`
- Test: `cartoon3d-composer/src/engine/__tests__/pbr_cache.test.ts`

**Interfaces:**
- Consumes: `three` (`BufferGeometry`, `Material`, `CanvasTexture`, `Group`, `SRGBColorSpace`, `NoColorSpace`, `RepeatWrapping`)
- Produces:
  - `cache.ts`: `getCachedGeometry<T extends THREE.BufferGeometry>(key: string, factory: () => T): T`, `getCachedMaterial<T extends THREE.Material>(key: string, factory: () => T): T`, `getCachedTexture<T extends THREE.Texture>(key: string, factory: () => T): T`, `getCachedGlbPromise(url: string, loader: () => Promise<THREE.Group>): Promise<THREE.Group>`, `getEngineCacheStats(): { geometries: number; materials: number; textures: number; glbs: number }`, `clearEngineCaches(): void`
  - `pbrTextures.ts`: `export type PbrSurfacePattern = "gravel_ballast" | "soil_bumpy" | "wood_plank" | "stone_tile" | "mud_wet" | "painted_metal" | "rusted_iron" | "fabric_plush" | "plaster_wall" | "asphalt_wet"`, `export const PBR_SURFACE_PATTERNS: readonly PbrSurfacePattern[]`, `export interface PbrTextureSet { map: THREE.CanvasTexture; bumpMap: THREE.CanvasTexture; roughnessMap: THREE.CanvasTexture; defaultBumpScale: number; defaultRoughness: number; defaultMetalness: number }`, `getPbrMaterialDefaults(pattern: PbrSurfacePattern): { defaultBumpScale: number; defaultRoughness: number; defaultMetalness: number }`, `drawPbrSurfaceMaps(albedoCtx: CanvasRenderingContext2D, bumpCtx: CanvasRenderingContext2D, roughCtx: CanvasRenderingContext2D, pattern: PbrSurfacePattern, baseColor: string, size?: number): void`, `getPbrTextureSet(pattern: PbrSurfacePattern, baseColor: string, repeatX?: number, repeatY?: number): PbrTextureSet`
  - `paintedTextures.ts`: preserves `SurfacePattern` and `getPaintedSurfaceTexture(baseColor, pattern, repeatX, repeatY): THREE.CanvasTexture` mapped to `getPbrTextureSet().map`.

- [ ] **Step 1: Write the failing test in `cartoon3d-composer/src/engine/__tests__/pbr_cache.test.ts`**

```ts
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `node --test cartoon3d-composer/src/engine/__tests__/pbr_cache.test.ts`
Expected: FAIL with module not found (`../cache.ts` / `../pbrTextures.ts`).

- [ ] **Step 3: Implement `tsconfig.json`, `cache.ts`, `pbrTextures.ts`, and update `paintedTextures.ts`**

- In `cartoon3d-composer/tsconfig.json`, add `"resolveJsonModule": true` inside `compilerOptions`.
- In `cartoon3d-composer/src/engine/cache.ts`, implement the 4 module-level `Map` caches (`geometries`, `materials`, `textures`, `glbs`) and exported helpers (`getCachedGeometry`, `getCachedMaterial`, `getCachedTexture`, `getCachedGlbPromise`, `getEngineCacheStats`, `clearEngineCaches`).
- In `cartoon3d-composer/src/engine/pbrTextures.ts`, implement deterministic hash-based 512×512 procedural painters for all 10 patterns (`gravel_ballast`, `soil_bumpy`, `wood_plank`, `stone_tile`, `mud_wet`, `painted_metal`, `rusted_iron`, `fabric_plush`, `plaster_wall`, `asphalt_wet`), `getPbrMaterialDefaults(pattern)`, and `getPbrTextureSet(pattern, baseColor, repeatX = 4, repeatY = 4)` backed by `getCachedTexture(...)` with `SRGBColorSpace` on `map`, `NoColorSpace` on `bumpMap`/`roughnessMap`, `RepeatWrapping`, `generateMipmaps = true`, `anisotropy = 4`. Zero `Math.random()`.
- In `cartoon3d-composer/src/engine/paintedTextures.ts`, map legacy `SurfacePattern` (`gravel -> gravel_ballast`, `wood -> wood_plank`, `stone -> stone_tile`, `mud -> mud_wet`, `plaster -> plaster_wall`) to `getPbrTextureSet(...).map`.

- [ ] **Step 4: Run tests & typecheck to verify they pass**

Run: `Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking\cartoon3d-composer; npm run typecheck; node --test src/engine/__tests__/*.test.ts`
Expected: `tsc --noEmit` exits `0`, all tests pass (including 2 new tests in `pbr_cache.test.ts`).

- [ ] **Step 5: Commit**

```powershell
Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking
git add cartoon3d-composer/tsconfig.json cartoon3d-composer/src/engine/cache.ts cartoon3d-composer/src/engine/pbrTextures.ts cartoon3d-composer/src/engine/paintedTextures.ts cartoon3d-composer/src/engine/__tests__/pbr_cache.test.ts
git commit -m "feat(cartoon3d): add RAM GPU resource cache and 512px procedural PBR texture packs"
```

---

### Task 2: Schema Extensions (`ShotPropSchema`, `qualityTier`), `catalog.json`, Lookup Registry & `GlbAsset` Loader

**Files:**
- Modify: `cartoon3d-composer/src/lib/schema.ts:340-409`
- Modify: `cartoon3d-composer/scripts/render.mjs:95-106`
- Create: `cartoon3d-composer/public/assets/glb/.gitkeep`
- Create: `cartoon3d-composer/src/engine/library/catalog.json`
- Create: `cartoon3d-composer/src/engine/library/catalogRegistry.ts`
- Create: `cartoon3d-composer/src/engine/library/GlbAsset.tsx`
- Create: `cartoon3d-composer/src/engine/library/index.ts`
- Test: `cartoon3d-composer/src/engine/__tests__/library_catalog.test.ts`

**Interfaces:**
- Consumes: `getCachedGlbPromise` from `../cache.ts`; `StoryShotSchema`, `C3DStorySpecSchema` from `../../lib/schema.ts`
- Produces:
  - `schema.ts`: `ShotPropSchema`, `ShotProp`, `CatalogAssetEntrySchema`, `CatalogAssetEntry`, `QualityTierSchema` (`"high" | "lite"`), `StoryShotSchema.props` (default `[]`), `C3DStorySpecSchema.qualityTier` (default `"high"`)
  - `catalogRegistry.ts`: `getCatalogEntries(): CatalogAssetEntry[]`, `findCatalogAsset(id: string): CatalogAssetEntry | undefined`, `searchCatalogAssets(query: { category?: string; tag?: string }): CatalogAssetEntry[]`, `sanitizeGlbFileName(file: string): string | null`, `resolveAssetSource(id: string, opts?: { glbOverride?: string | null; disableGlbIds?: ReadonlySet<string> }): { kind: "glb"; glbFile: string; fallbackBuilderId: string | null; entry: CatalogAssetEntry } | { kind: "procedural"; builderId: string; entry: CatalogAssetEntry }`, `computeGlbNormalizationTransform(boxMin: [number, number, number], boxMax: [number, number, number], targetHeightM: number): { scale: number; offset: [number, number, number] }`
  - `GlbAsset.tsx`: `GlbAsset: React.FC<{ file: string; targetHeightM: number; fallback?: React.ReactNode }>`
  - `library/index.ts`: `registerProceduralBuilder(builderId: string, component: React.FC<LibraryBuilderProps>): void`, `getRegisteredBuilderIds(): string[]`, `LibraryAsset: React.FC<LibraryAssetProps>`

- [ ] **Step 1: Write the failing test in `cartoon3d-composer/src/engine/__tests__/library_catalog.test.ts`**

```ts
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `node --test cartoon3d-composer/src/engine/__tests__/library_catalog.test.ts`
Expected: FAIL with missing module `../library/catalogRegistry.ts`.

- [ ] **Step 3: Implement schema extensions, `render.mjs` `publicDir`, `catalog.json`, `catalogRegistry.ts`, `GlbAsset.tsx`, and `library/index.ts`**

- In `cartoon3d-composer/src/lib/schema.ts`:
  - Add `ShotPropSchema = z.object({ assetId: z.string(), position: z.tuple([z.number(), z.number(), z.number()]), rotationY: z.number().default(0), heightM: z.number().positive().optional(), scale: z.number().positive().default(1), color: z.string().optional(), glbOverride: z.string().optional() })`.
  - Add `props: z.array(ShotPropSchema).default([])` to `StoryShotSchema`.
  - Add `qualityTier: z.enum(["high", "lite"]).default("high")` and optional `disabledGlbAssetIds: z.array(z.string()).default([])` to `C3DStorySpecSchema`.
  - Export `CatalogAssetEntrySchema` (`id`, `category`, `tags`, `defaultHeightM`, `source: "glb" | "procedural"`, `builderId: string | null`, `glbFile: string | null`, `animated`, `maxTriangles`).
- In `cartoon3d-composer/scripts/render.mjs`: pass `publicDir: path.join(PROJECT_ROOT, "public")` inside `bundle({ entryPoint, publicDir, onProgress: () => {} })` (creating `public` dir if missing or checking `fs.existsSync`).
- Create `cartoon3d-composer/public/assets/glb/.gitkeep`.
- Create `cartoon3d-composer/src/engine/library/catalog.json` with all 13 initial channel assets (`source: "procedural"`, `glbFile: null`, accurate `defaultHeightM` and `maxTriangles`).
- Create `cartoon3d-composer/src/engine/library/catalogRegistry.ts` importing `catalog.json` with `with { type: "json" }`, enforcing `sanitizeGlbFileName` (`^[a-zA-Z0-9._-]+\.glb$` with no `..`, `/`, or `\`), implementing `resolveAssetSource` and `computeGlbNormalizationTransform` (guarding `sizeY <= 1e-4` or non-finite values).
- Create `cartoon3d-composer/src/engine/library/GlbAsset.tsx` using `GLTFLoader` (`three/examples/jsm/loaders/GLTFLoader.js`), `staticFile("assets/glb/" + file)`, `delayRender()`/`continueRender()`, `getCachedGlbPromise()`, `.clone(true)`, `computeGlbNormalizationTransform()`, `castShadow`/`receiveShadow = true`, and rendering `fallback` on error.
- Create `cartoon3d-composer/src/engine/library/index.ts` exposing `registerProceduralBuilder` and `<LibraryAsset>` (resolves via `resolveAssetSource`, mounts `<GlbAsset>` with procedural fallback if `kind === "glb"`, or procedural builder directly).

- [ ] **Step 4: Run tests & typecheck to verify they pass**

Run: `Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking\cartoon3d-composer; npm run typecheck; node --test src/engine/__tests__/*.test.ts`
Expected: `tsc --noEmit` exits `0`, all tests pass.

- [ ] **Step 5: Commit**

```powershell
Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking
git add cartoon3d-composer/src/lib/schema.ts cartoon3d-composer/scripts/render.mjs cartoon3d-composer/public/assets/glb/.gitkeep cartoon3d-composer/src/engine/library/ cartoon3d-composer/src/engine/__tests__/library_catalog.test.ts
git commit -m "feat(cartoon3d): add lookup-first asset catalog, GlbAsset loader, and shot props schema"
```

---

### Task 3: `Stickman3D` v3 — Illustrated 2D Outfit Canvas, Smooth Meshes, Normal-Extruded Ink Outlines & Pose Fixes

**Files:**
- Create: `cartoon3d-composer/src/engine/outfitCanvas.ts`
- Modify: `cartoon3d-composer/src/engine/faceCanvas.ts:1-286`
- Modify: `cartoon3d-composer/src/engine/springRig.ts:125-205`
- Modify: `cartoon3d-composer/src/engine/Stickman3D.tsx:1-382`
- Test: `cartoon3d-composer/src/engine/__tests__/rig_face.test.ts`

**Interfaces:**
- Consumes: `getCachedMaterial`, `getCachedTexture` from `./cache.ts`; `StickmanCast` from `../lib/schema.ts`
- Produces:
  - `outfitCanvas.ts`: `export interface OutfitDrawOptions { vestStyle: StickmanCast["vestStyle"]; primaryColor: string; secondaryColor: string; pantsColor: string }`, `drawComicOutfit(ctx: CanvasRenderingContext2D, opts: OutfitDrawOptions, size?: number): void`, `getStickmanOutfitTexture(opts: OutfitDrawOptions): THREE.CanvasTexture`
  - `Stickman3D.tsx`: `createInkOutlineMaterial(thickness?: number, color?: string): THREE.ShaderMaterial` (cached via `getCachedMaterial`), updated `<Stickman3D>` with `32×32` smooth head, lit face decal (`MeshStandardMaterial` + `polygonOffset`), `16×24` outfit-mapped capsule torso, uniform smooth-normal extruded `#0f172a` outline when `styleMode === "painted"`, glossy hair highlight arcs, sculpted cap brims, and smooth rounded limbs/boots.

- [ ] **Step 1: Extend `cartoon3d-composer/src/engine/__tests__/rig_face.test.ts` with failing tests for `outfitCanvas`, seated/lever pose refinements, and engine-wide `Math.random` ban**

Add tests verifying:
1. `drawComicOutfit` produces deterministic, distinct draw commands across all 4 `vestStyle` variants (`coat`, `jacket`, `vest`, `dress`) with zero `Math.random()`.
2. `sit_calm`, `sit_sleeping`, and `hold_baby` keep `groundedOffsetY` calibrated for upholstered cabin seats (`>= -0.26` and `<= -0.16`, preventing torso/hips sinking into bench cushions) and `pull_lever` keeps arm reach forward (`shoulderX <= -0.95` and `elbowX >= -0.35`) with torso leaning back (`torsoLeanX <= -0.18`).
3. Zero `Math.random` across `springRig.ts`, `faceCanvas.ts`, `outfitCanvas.ts`, `pbrTextures.ts`, `cache.ts`, and `library/catalogRegistry.ts`.

- [ ] **Step 2: Run test to verify it fails**

Run: `node --test cartoon3d-composer/src/engine/__tests__/rig_face.test.ts`
Expected: FAIL (`../outfitCanvas.ts` not found and seated `groundedOffsetY` currently `-0.34`).

- [ ] **Step 3: Implement `outfitCanvas.ts` and update `springRig.ts`, `faceCanvas.ts`, and `Stickman3D.tsx`**

- In `cartoon3d-composer/src/engine/outfitCanvas.ts`, draw crisp 512×512 illustrated comic clothing mapped to capsule UV (`u ∈ [0,1]` wrapping horizontally with front centered at `u = 0.25` / aligned via `rotation={[0, -Math.PI/2, 0]}` or UV alignment verified on still): lapels/collar, scarf or tie (`secondaryColor`), vertical placket & painted brass buttons with dark ink outlines, stitched chest/side pockets, belt/waistband, subtle cel-shadow shading at sides/hem, and fabric fold accents. Cache via `getCachedTexture`.
- In `cartoon3d-composer/src/engine/springRig.ts`, adjust `sit_calm` / `sit_sleeping` / `hold_baby` (`groundedOffsetY = -0.22`, legs angled cleanly over front cushion edge) and `pull_lever` (arms reaching cleanly to lever shaft without head clipping counterweight sphere).
- In `cartoon3d-composer/src/engine/faceCanvas.ts`, add crisp eye-highlight & cheek/mouth polish matching `frame_0000.jpg` / `frame_0001.jpg` while preserving all 12 `SUPPORTED_EXPRESSIONS`.
- In `cartoon3d-composer/src/engine/Stickman3D.tsx`:
  - Upgrade head to `sphereGeometry args={[0.24, 32, 32]}` (`MeshStandardMaterial`, `roughness={0.78}`) and face decal to `MeshStandardMaterial` (`map={faceTex}`, `roughness={0.78}`, `polygonOffset`, `polygonOffsetFactor={-1}`) so face blends seamlessly with 3D head lighting.
  - Upgrade torso to `capsuleGeometry args={[0.17, 0.28, 16, 24]}` (`MeshStandardMaterial`, `map={outfitTex}`, `roughness={0.82}`), removing floating sphere buttons (now illustrated cleanly in `outfitCanvas`).
  - Use cached smooth-normal vertex-extrusion `ShaderMaterial` (`createInkOutlineMaterial(0.018, "#0f172a")`, `BackSide`) on head, torso, hair, and hats ONLY when `styleMode === "painted"`.
  - Add glossy highlight arcs on 3D hair caps (`frame_0001.jpg` look), sculpted peaked cap brim + brass band/emblem, and smooth 14-segment limbs with rounded capsule/sphere boots.

- [ ] **Step 4: Run tests & typecheck to verify they pass**

Run: `Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking\cartoon3d-composer; npm run typecheck; node --test src/engine/__tests__/*.test.ts`
Expected: `tsc --noEmit` exits `0`, all tests pass.

- [ ] **Step 5: Commit**

```powershell
Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking
git add cartoon3d-composer/src/engine/outfitCanvas.ts cartoon3d-composer/src/engine/faceCanvas.ts cartoon3d-composer/src/engine/springRig.ts cartoon3d-composer/src/engine/Stickman3D.tsx cartoon3d-composer/src/engine/__tests__/rig_face.test.ts
git commit -m "feat(cartoon3d): upgrade Stickman3D v3 with illustrated outfits, smooth meshes, and extruded ink outlines"
```

---

### Task 4: High-Detail Procedural Library Builders (`FoliageParts`, `VehicleParts`, `ArchitectureParts`)

**Files:**
- Create: `cartoon3d-composer/src/engine/library/foliageMath.ts`
- Create: `cartoon3d-composer/src/engine/library/FoliageParts.tsx`
- Create: `cartoon3d-composer/src/engine/library/VehicleParts.tsx`
- Create: `cartoon3d-composer/src/engine/library/ArchitectureParts.tsx`
- Modify: `cartoon3d-composer/src/engine/library/index.ts`
- Test: `cartoon3d-composer/src/engine/__tests__/library_builders.test.ts`

**Interfaces:**
- Consumes: `getCachedGeometry`, `getCachedMaterial` from `../cache.ts`; `getPbrTextureSet` from `../pbrTextures.ts`; `METRIC_SCALE` from `../scale.ts`; `computeTrainWheelAngle` from `../worldMath.ts`; `registerProceduralBuilder` from `./index.ts`
- Produces:
  - `foliageMath.ts`: `createDisplacedClusterGeometry(radius: number, detail: number, seed: number, yScale?: number): THREE.BufferGeometry`
  - `FoliageParts.tsx`: `OrganicPineTree`, `BroadleafTree`, `BoulderCluster`, `LandslideMoundV3`, plus `PineForestCluster` (accepts array of `{ x, z, height }`)
  - `VehicleParts.tsx`: `SpokedWheel`, `ExpressLocomotiveV3`, `PassengerCarriageV3`, `ExpressTrainV3` (locomotive + coupled carriages)
  - `ArchitectureParts.tsx`: `TrackBedV3` (uses `InstancedMesh` for sleepers & tie plates), `StationCanopyV3`, `SignalTowerV3`, `SwitchLeverV3`, `CabinSeatBenchV3`, `HangingLampV3`
  - `library/index.ts`: auto-registers all 13 catalog `builderId`s so `<LibraryAsset id="..." />` renders any catalog asset out of the box (exports `BUILDER_IDS` / `getRegisteredBuilderIds()`).

- [ ] **Step 1: Write the failing test in `cartoon3d-composer/src/engine/__tests__/library_builders.test.ts`**

*(Pure `.ts` imports only — Node 24's built-in type stripping runs `.ts` directly without JSX transform; `.tsx` files are validated via `tsc --noEmit` and source scans.)*

```ts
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
```

- [ ] **Step 2: Run test to verify it fails**

Run: `node --test cartoon3d-composer/src/engine/__tests__/library_builders.test.ts`
Expected: FAIL (`../library/foliageMath.ts` not found).

- [ ] **Step 3: Implement `FoliageParts.tsx`, `VehicleParts.tsx`, `ArchitectureParts.tsx`, and register all 13 builders in `library/index.ts`**

- **`FoliageParts.tsx`:**
  - `createDisplacedClusterGeometry(radius, detail, seed, yScale)` cached via `getCachedGeometry`, deterministically displacing vertices with trig hash (no `Math.random`) and calling `computeVertexNormals()`.
  - `OrganicPineTree`: tapered bark trunk (`wood_plank` PBR) with flared root base + 5–6 overlapping ruffled displaced foliage clusters shaded dark emerald underneath to richer pine green at crown (`<= 1,200` tris total). Deterministic wind sway.
  - `BroadleafTree`: forked bark trunk + 5 clustered leafy canopy puffs (`<= 1,200` tris).
  - `BoulderCluster` & `LandslideMoundV3`: sculpted jagged boulders + wet mud embankment (`mud_wet` + `soil_bumpy` PBR) + snapped wooden sleepers + tilted red-and-white warning barricade.
- **`VehicleParts.tsx`:**
  - `SpokedWheel`: metallic beveled rim (`torusGeometry`, `metalness: 0.78, roughness: 0.25`), recessed inner flange, 8 radial spokes, central hubcap, and axle rod.
  - `ExpressLocomotiveV3` (`<= 15k` tris) & `PassengerCarriageV3` (`<= 10k` tris): `painted_metal` PBR body with raised cream/gold waist trim, instanced brass rivet strip (`InstancedMesh`), recessed window bays with wooden/cream frames & warm glowing interior panes, curved ribbed roof with roof vents/smokestack, front nose with buffer beam, twin round buffers, angled cowcatcher, recessed headlamp housing + warm volumetric cone, bogie side-frames with coil springs, and rotating `SpokedWheel` sets.
- **`ArchitectureParts.tsx`:**
  - `TrackBedV3`: sloped trapezoidal pebbled ballast berm (`gravel_ballast` PBR with bumpScale `0.12`), `InstancedMesh` beveled timber sleepers (`wood_plank` PBR) + iron tie plates, metallic twin I-profile steel rails (`metalness: 0.8, roughness: 0.24`), and animated tapered switch blades.
  - `StationCanopyV3`: elevated `1.05m` stone-tiled platform (`stone_tile` PBR) with yellow safety edge strip, fluted iron columns with curved arched knee-braces, timber roof rafters/fascia, ornate `HangingLampV3` lanterns, and framed painted station signboard.
  - `SignalTowerV3`: concrete plinth, steel mast with ladder rungs & maintenance grating, hooded signal head with sun-visors over red/green lenses.
  - `SwitchLeverV3`: cast-iron base (`rusted_iron` PBR) with curved notched quadrant guide, forged steel lever rod, wooden grip handle, and weighted red-and-white counter-ball positioned cleanly at chest pull height (`METRIC_SCALE.LEVER_HEIGHT`).
  - `CabinSeatBenchV3`: upholstered `fabric_plush` seat cushion + tall angled backrest + polished `wood_plank` top grab-rail & side armrests (matching `frame_0001.jpg`).
- **`library/index.ts`:** Register all 13 builders and export `getRegisteredBuilderIds(): string[]`.

- [ ] **Step 4: Run tests & typecheck to verify they pass**

Run: `Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking\cartoon3d-composer; npm run typecheck; node --test src/engine/__tests__/*.test.ts`
Expected: `tsc --noEmit` exits `0`, all tests pass.

- [ ] **Step 5: Commit**

```powershell
Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking
git add cartoon3d-composer/src/engine/library/ cartoon3d-composer/src/engine/__tests__/library_builders.test.ts
git commit -m "feat(cartoon3d): add high-detail procedural foliage, vehicle, and architecture library builders"
```

---

### Task 5: `SkyDome`, Upgraded Worlds (`Railway`, `TrainCabin`, `Standard`), `LightingRig` & `StoryShort3D` Post-Processing

**Files:**
- Create: `cartoon3d-composer/src/engine/skyMath.ts`
- Create: `cartoon3d-composer/src/engine/SkyDome.tsx`
- Modify: `cartoon3d-composer/src/engine/LightingRig.tsx:1-164`
- Modify: `cartoon3d-composer/src/engine/worlds/RailwayWorld.tsx:1-150`
- Modify: `cartoon3d-composer/src/engine/worlds/TrainCabinWorld.tsx:1-217`
- Modify: `cartoon3d-composer/src/engine/worlds/StandardWorlds.tsx:1-96`
- Modify: `cartoon3d-composer/src/compositions/StoryShort3D.tsx:1-129`
- Test: `cartoon3d-composer/src/engine/__tests__/worlds_registry.test.ts`

**Interfaces:**
- Consumes: `LibraryAsset`, `FoliageParts`, `VehicleParts`, `ArchitectureParts` from `../library/`; `getPbrTextureSet` from `../pbrTextures.ts`; `getWorldGroundY` from `../worldMath.ts`
- Produces:
  - `skyMath.ts`: `getSkyPalette(preset: LightingPreset): { zenith: string; mid: string; horizon: string; silhouette: string; showMoon: boolean }`
  - `SkyDome.tsx`: `SkyDome: React.FC<{ preset: LightingPreset; frame: number; fps: number }>`
  - `StoryShort3D.tsx`: mounts single `dpr={1}` `<ThreeCanvas>`, `<EffectComposer multisampling={0}>` with conditional `<N8AO halfRes ... />` (skipped only when `qualityTier === "lite"`) + `<ToneMapping mode={ToneMappingMode.ACES_FILMIC} />`, and renders `activeShot.props[]` via `<LibraryAsset>` grounded at `getWorldGroundY(...) + prop.position[1]`.

- [ ] **Step 1: Extend `cartoon3d-composer/src/engine/__tests__/worlds_registry.test.ts` with failing tests**

Add tests (importing `getSkyPalette` from `../skyMath.ts`) verifying:
1. `getSkyPalette(preset)` returns valid hex colors for all 6 `LightingPreset`s (`storm_night`, `warm_station`, `cabin_warm`, `golden_relief`, `day_bright`, `dramatic_court`).
2. `RailwayWorld.tsx`, `TrainCabinWorld.tsx`, and `StandardWorlds.tsx` contain zero `EdgesGeometry` / `InkBox` / `InkCylinder` usage.
3. `LightingRig.tsx` sets `shadow-normalBias` on its directional light and `StoryShort3D.tsx` mounts `ToneMapping` inside `EffectComposer` with `dpr={1}`.

- [ ] **Step 2: Run test to verify it fails**

Run: `node --test cartoon3d-composer/src/engine/__tests__/worlds_registry.test.ts`
Expected: FAIL (`../skyMath.ts` not found and `StandardWorlds.tsx` still imports `InkBox`).

- [ ] **Step 3: Implement `SkyDome.tsx` and update `LightingRig.tsx`, `RailwayWorld.tsx`, `TrainCabinWorld.tsx`, `StandardWorlds.tsx`, and `StoryShort3D.tsx`**

- **`SkyDome.tsx`:** Inverted sphere (`radius = 88m`, `depthWrite: false`) with 3-stop vertical gradient + deterministic subtle storm/evening cloud bands in fragment shader, optional soft moon disc for night presets, and a low-poly silhouetted mountain/treeline ring (`radius = 62m`) blending cleanly into scene fog.
- **`LightingRig.tsx`:** Calibrate preset intensities for PBR `MeshStandardMaterial` + ACESFilmic tone mapping, and add `shadow-normalBias={0.03}` and `shadow-bias={-0.0003}` on the shadow-casting directional light.
- **`RailwayWorld.tsx`:** Compose `TrackBedV3`, `PineForestCluster`, `StationCanopyV3`, `SignalTowerV3`, `SwitchLeverV3`, `LandslideMoundV3`, `ExpressTrainV3`, `Sparks3D`, and `<SkyDome>` (no `EdgesGeometry`). Note: keep `Sparks3D` in `ArchitectureParts.tsx` or `RailwayParts.tsx` (legacy `RailwayParts.tsx` may stay untouched or re-export if anything imports it, without being used by v3 worlds).
- **`TrainCabinWorld.tsx`:** Enclosed vintage wooden carriage:
  - Wood-planked floor (`wood_plank` PBR) + wainscoting + upper timber walls + arched wood ceiling.
  - **Front & back bulkhead end-walls with framed glass corridor door** (eliminates the black void in `sh06.png`).
  - Recessed side window bays with wooden mullions & dark-blue scrolling night/treeline backdrop strips outside.
  - Overhead chrome luggage racks (`cylinderGeometry` rails + brackets) and brass-mounted glowing ceiling globes (`HangingLampV3`).
  - Two rows of `CabinSeatBenchV3` (dark-green plush cushions + backrests + wooden top grab-bars matching `frame_0001.jpg`) with seated `Stickman3D` passengers cleanly aligned on seat cushions (`y = 0` with `springRig` seated offset, zero clipping).
- **`StandardWorlds.tsx`:** Upgrade `DioramaStageWorld` and `CourtroomWorld` to use `getPbrTextureSet` (`wood_plank`, `plaster_wall`, `stone_tile`), `OrganicPineTree`, `<SkyDome>`, and smooth PBR architectural walls/pillars/bench with zero `EdgesGeometry`.
- **`StoryShort3D.tsx`:**
  - `<ThreeCanvas width={width} height={height} shadows dpr={1}>`
  - Render declarative `activeShot.props` via `<LibraryAsset>` grounded with `getWorldGroundY(activeShot.worldPreset, prop.position[0], prop.position[2]) + prop.position[1]` and forwarding `disabledGlbAssetIds`.
  - Mount `<EffectComposer multisampling={0}>` containing `{props.qualityTier !== "lite" && <N8AO halfRes aoRadius={props.styleMode === "diorama" ? 0.85 : 0.65} intensity={props.styleMode === "diorama" ? 1.85 : 1.6} distanceFalloff={1.0} aoSamples={8} denoiseSamples={4} />}` and `<ToneMapping mode={ToneMappingMode.ACES_FILMIC} />`.

- [ ] **Step 4: Run tests & typecheck to verify they pass**

Run: `Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking\cartoon3d-composer; npm run typecheck; node --test src/engine/__tests__/*.test.ts`
Expected: `tsc --noEmit` exits `0`, all tests pass.

- [ ] **Step 5: Commit**

```powershell
Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking
git add cartoon3d-composer/src/engine/skyMath.ts cartoon3d-composer/src/engine/SkyDome.tsx cartoon3d-composer/src/engine/LightingRig.tsx cartoon3d-composer/src/engine/worlds/ cartoon3d-composer/src/compositions/StoryShort3D.tsx cartoon3d-composer/src/engine/__tests__/worlds_registry.test.ts
git commit -m "feat(cartoon3d): add SkyDome, upgraded PBR worlds, enclosed cabin, and N8AO + ToneMapping in StoryShort3D"
```

---

### Task 6: Python Tier 1 Catalog Lookup & `.glb` Budget Guardrails (`cartoon3d_renderer.py`)

**Files:**
- Modify: `tools/video/cartoon3d_renderer.py:1-165, 380-460, 740-805`
- Test: `tests/test_cartoon3d_renderer.py:390-547`

**Interfaces:**
- Consumes: `cartoon3d-composer/src/engine/library/catalog.json` and `cartoon3d-composer/public/assets/glb/`
- Produces:
  - `load_asset_catalog(composer_dir: Path | None = None) -> dict[str, dict[str, Any]]`
  - `inspect_glb_budget(glb_path: Path, max_bytes: int = 3_145_728, max_triangles: int = 30_000) -> dict[str, Any]` returning `{ "ok": bool, "bytes": int, "triangles": int, "issues": list[str] }` (handles both indexed and non-indexed glTF 2.0 primitives across all meshes, rejects non-glTF magic / truncated buffers)
  - `validate_story_spec_static(spec: dict[str, Any], composer_dir: Path | None = None, warnings_out: list[str] | None = None, disabled_glb_ids_out: set[str] | None = None) -> list[str]`: validates `shots[].props[].assetId` against `catalog.json`, checks path containment (`public/assets/glb/`), runs `inspect_glb_budget()` on any catalog `.glb` or `glbOverride`: adds to `warnings_out` + `disabled_glb_ids_out` when `builderId` exists (procedural fallback), or appends hard error to returned `issues` when `builderId` is `null` or filename has path traversal.
  - `_prepare_story_props()` injects `disabledGlbAssetIds` into the rendered props JSON when Tier 1 flagged a fallback `.glb`.

- [ ] **Step 1: Write the failing tests in `tests/test_cartoon3d_renderer.py`**

Add a `TestV3CatalogAndGlbGuardrails` test class covering:
1. `test_valid_shot_props_pass_static_qa`: `shots[0]["props"] = [{"assetId": "tree_pine", "position": [2, 0, -4]}]` passes `validate_story_spec_static`.
2. `test_unknown_asset_id_and_glb_path_traversal_fail_fast`: unknown `assetId: "spaceship_99"` and `glbOverride: "../../secret.glb"` return Tier 1 errors.
3. `test_inspect_glb_budget_counts_indexed_and_non_indexed_primitives`: builds two tiny valid `.glb` buffers in `tmp_path` (one indexed 12-tri mesh, one non-indexed 6-tri multi-primitive mesh) and asserts exact triangle counts + `ok == True`; also tests truncated bytes (`ok == False`).
4. `test_oversized_glb_falls_back_when_procedural_builder_exists_and_fails_fast_when_glb_only`: using a temporary `composer_dir` with a `catalog.json` containing one hybrid entry (`builderId: "tree_pine"`) and one `.glb`-only entry (`builderId: null`) pointing to a `> 3 MB` dummy `.glb`, asserts the hybrid entry records a warning + adds `"tree_pine"` to `disabled_glb_ids_out` with zero hard errors, while the `.glb`-only entry returns a hard Tier 1 error.

- [ ] **Step 2: Run test to verify it fails**

Run: `Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking; python -m pytest tests/test_cartoon3d_renderer.py -k TestV3CatalogAndGlbGuardrails -v`
Expected: FAIL (`ImportError: cannot import name 'inspect_glb_budget'`).

- [ ] **Step 3: Implement `load_asset_catalog`, `inspect_glb_budget`, and Tier 1 integration in `tools/video/cartoon3d_renderer.py`**

- Use pure Python stdlib (`struct`, `json`, `re`, `pathlib`) for `.glb` binary validation (`magic == 0x46546C67`, `version == 2`, JSON chunk type `0x4E4F534A`).
- Count triangles across every `meshes[].primitives[]`: if `"indices"` in primitive, `accessors[indices]["count"] // 3`; else if `"POSITION"` in `attributes`, `accessors[pos]["count"] // 3`.
- Wire `warnings_out` & `disabled_glb_ids_out` into `_execute_story_mode()` so `props["disabledGlbAssetIds"]` is passed to Remotion and warnings are returned in `ToolResult.data["tier1_warnings"]`.
- Preserve default signature `validate_story_spec_static(spec)` so all 23 existing tests remain 100% compatible.

- [ ] **Step 4: Run full Python test suite to verify it passes**

Run: `Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking; python -m pytest tests/test_cartoon3d_renderer.py -v`
Expected: All existing 23 tests + new `TestV3CatalogAndGlbGuardrails` tests pass (`100%`).

- [ ] **Step 5: Commit**

```powershell
Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking
git add tools/video/cartoon3d_renderer.py tests/test_cartoon3d_renderer.py
git commit -m "feat(cartoon3d_renderer): add Tier 1 catalog lookup and binary GLB budget guardrails"
```

---

### Task 7: Channel Skills & Pipeline Documentation Update

**Files:**
- Modify: `skills/cartoon-3d/SKILL.md`
- Modify: `skills/cartoon-3d/bible/style.md`
- Modify: `skills/cartoon-3d/bible/environment.md`
- Modify: `skills/pipelines/storytelling-shorts/scene-plan-director.md`
- Modify: `skills/pipelines/storytelling-shorts/assets-director.md`

**Interfaces:**
- Consumes: Final `catalog.json` structure, `shots[].props[]` schema, `qualityTier`, and `.glb` guardrails from Tasks 1–6.
- Produces: Accurate Layer 2 documentation so every future channel episode follows the Lookup-First Library workflow.

- [ ] **Step 1: Update `skills/cartoon-3d/SKILL.md`, `bible/style.md`, and `bible/environment.md`**

- Document Engine v3's Reference Hybrid Look (`painted` = tactile PBR worlds with `pbrTextures` + `N8AO halfRes` + `SkyDome` + zero `EdgesGeometry` + smooth `Stickman3D` v3 illustrated outfits & extruded black ink outlines; `diorama` / `pbr` toggle character outline).
- Document the **Lookup-First Asset Library workflow**: read `cartoon3d-composer/src/engine/library/catalog.json` first → reuse existing `.glb` or procedural `assetId` via `shots[].props[]` or `<LibraryAsset>` → only build & register a new procedural builder under `src/engine/library/` when missing.
- Document `.glb` drop-in rules (`cartoon3d-composer/public/assets/glb/<name>.glb`, `<= 3 MB`, `<= 30,000` tris, `1u = 1m` auto-scaling, Tier 1 fallback vs fail-fast).

- [ ] **Step 2: Update `skills/pipelines/storytelling-shorts/scene-plan-director.md` and `assets-director.md`**

- Add explicit Lookup-First `catalog.json` check step in `cartoon-3d` mode for both directors.
- Fix the stale Quality Gate line in `assets-director.md` (`10–16 C3DSceneSpec JSON files`) to reflect unified `story_spec.json` (`C3DStorySpec`) + `catalog.json` validation + `story_still_sheet` visual check.

- [ ] **Step 3: Verify documentation consistency**

Run: `Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking; Select-String -Path skills/cartoon-3d/SKILL.md, skills/pipelines/storytelling-shorts/assets-director.md -Pattern "catalog.json|EdgesGeometry|10–16.*C3DSceneSpec"`
Expected: `catalog.json` present in both files; zero stale `10–16 C3DSceneSpec` gate text or recommendations to add `EdgesGeometry` to v3 worlds.

- [ ] **Step 4: Commit**

```powershell
Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking
git add skills/cartoon-3d/ skills/pipelines/storytelling-shorts/
git commit -m "docs(skills): document Engine v3 PBR visual standard and lookup-first asset library workflow"
```

---

### Task 8: End-to-End Verification — `.glb` Smoke Test, 12-Shot Still-Sheet QA, and Full Re-Render + VRAM Gate

**Files:**
- Modify (only if camera micro-tuning improves framing): `projects/nguoi-gac-ghi-300-hanh-khach/story_spec.json`
- Produce: `projects/nguoi-gac-ghi-300-hanh-khach/renders/stills_v3/{contact_sheet,sh01..sh12,diorama_stage,courtroom}.png`
- Produce: `output/nguoi-gac-ghi-300-hanh-khach/final.mp4`

**Interfaces:**
- Consumes: Complete Engine v3 stack (`cartoon3d-composer/` + `tools/video/cartoon3d_renderer.py`) and existing untouched audio (`projects/nguoi-gac-ghi-300-hanh-khach/assets/audio/{final_mix.m4a,word_timestamps.json}`).
- Produces: Verified `output/nguoi-gac-ghi-300-hanh-khach/final.mp4` (`1080×1920`, `30fps`, `yuv420p`, `48kHz` stereo AAC, `~56.9s`) + measured peak VRAM log.

- [ ] **Step 1: Run full TypeScript + Node + Python regression suites**

Run:
```powershell
Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking\cartoon3d-composer; npm run typecheck; node --test src/engine/__tests__/*.test.ts
Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking; python -m pytest tests/test_cartoon3d_renderer.py -q
```
Expected: `0` TypeScript errors, all Node tests pass, all Python tests pass.

- [ ] **Step 2: Run end-to-end synthetic `.glb` override still smoke test through `StoryShort3D` + `render.mjs`**

Create a temporary `12`-tri synthetic `.glb` in `cartoon3d-composer/public/assets/glb/_qa_smoke.glb`, render 1 frame of `StoryShort3D` with a `shots[0].props` entry using `glbOverride: "_qa_smoke.glb"`, verify `evaluate_still_image_qa()` passes with non-black frame, visually inspect the PNG, then delete `_qa_smoke.glb` and the temp PNG.

- [ ] **Step 3: Render `story_still_sheet` for all 12 shots of `nguoi-gac-ghi-300-hanh-khach` + smoke stills for `diorama_stage` and `courtroom`**

Run `cartoon3d_renderer` (`mode="story_still_sheet"`, `--gl angle`) outputting to `projects/nguoi-gac-ghi-300-hanh-khach/renders/stills_v3/contact_sheet.png`, plus 1 still each for `diorama_stage` and `courtroom`.
Visually inspect `contact_sheet.png` and individual key shots (`sh01`, `sh03`, `sh05`, `sh06`, `sh07`, `sh09`, `sh11`, `sh12`, `diorama_stage`, `courtroom`) confirming:
- Zero `EdgesGeometry` polygon stripes on trees/levers/architecture.
- Smooth un-faceted `Stickman3D` heads + crisp illustrated outfits + uniform black ink outlines.
- Organic multi-cluster pines and sculpted landslide boulders.
- Metallic spoked train wheels, recessed windows, brass rivets/trim.
- Enclosed `train_cabin` with bulkhead end-wall, corridor door, recessed windows, upholstered backrest benches, and zero passenger clipping.
- Clean lever grip without counterweight clipping in `sh09`/`sh10`.
- Visible `N8AO` crevice shadows and `SkyDome` horizon depth.
If any framing or pose clip appears in a shot, refine the relevant builder/camera and re-run `story_still_sheet` until all 12 shots pass cleanly.

- [ ] **Step 4: Render full `output/nguoi-gac-ghi-300-hanh-khach/final.mp4` (`--gl angle`) while polling `nvidia-smi` for peak VRAM**

Invoke `cartoon3d_renderer` (`mode="render_story"`, `gl="angle"`, `audio_path="projects/nguoi-gac-ghi-300-hanh-khach/assets/audio/final_mix.m4a"`, `output_path="output/nguoi-gac-ghi-300-hanh-khach/final.mp4"`) while polling `nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits` every 500ms.
Expected:
- Exit status `0`, `ToolResult.success == True` (all 3-point Tier 2 probes pass).
- Peak VRAM **`< 6,144 MiB`** (target `<= 5,200 MiB`).
- Render duration `<= 6 minutes`.

- [ ] **Step 5: Verify `ffprobe` stream integrity + extract & visually inspect 4 frames (`2s`, `25s`, `39s`, `54s`) from final MP4**

Run `ffprobe` on `output/nguoi-gac-ghi-300-hanh-khach/final.mp4` confirming: `h264`, `High@4.1`, `1080×1920`, `30fps`, `yuv420p`, `aac` `48000 Hz` stereo, duration `~56.9s`. Extract and inspect frames at `2s`, `25s`, `39s`, `54s` to confirm audio-synced final output matches stills.

- [ ] **Step 6: Commit any final `story_spec.json` tuning**

```powershell
Set-Location d:\Phat\Ferb-claude-code\openmontage-cooking
git status --short
# Commit only tracked source/spec/story_spec changes if modified
```
