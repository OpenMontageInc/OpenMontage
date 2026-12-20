# Design Spec: Cartoon 3D Storytelling Engine v3 — Visual Fidelity Upgrade & Lookup-First Asset Library

- **Date:** 2026-12-21
- **Author:** Antigravity + User
- **Status:** Ready for User Approval (Builder Check Completed 2026-12-21)
- **Target Workspace:** `openmontage-cooking` (`cartoon3d-composer/`, `skills/cartoon-3d/`, `skills/pipelines/storytelling-shorts/`, `tools/video/cartoon3d_renderer.py`)
- **Channel Scope:** All future `cartoon-3d` episodes across the channel
- **Validation Showcase:** Re-render `projects/nguoi-gac-ghi-300-hanh-khach/` -> `output/nguoi-gac-ghi-300-hanh-khach/final.mp4` (reusing existing `56.90s` audio)

---

## 1. Intent & Why

Engine v2 (`docs/superpowers/specs/2026-12-20-cartoon3d-engine-v2-design.md`) successfully delivered a deterministic single-`<ThreeCanvas>` multi-shot pipeline (`StoryShort3D`), real-world metric scale (`1u = 1m`), word-synced acting, and fast `--gl angle` rendering. However, side-by-side inspection of v2 rendered stills (`projects/nguoi-gac-ghi-300-hanh-khach/renders/stills_v2/{contact_sheet,sh03,sh05,sh06,sh09}.png`) against the channel reference (`blueprints/yt-cartoon3d-ref/keyframes/frame_0000.jpg` and `frame_0001.jpg`) reveals why v2 still looks primitive:

1. **Wrong visual formula on environments:** The reference video does **not** use flat toon shading everywhere. It pairs **tactile, soft-shaded PBR 3D environments** (bumpy soil/gravel with relief shadows, metallic spoked train wheels, recessed window frames, wood-planked cabins with upholstered backrests & luggage rails, soft crevice AO) with **smooth 3D cartoon characters** wearing **2D-illustrated outfits + clean, uniform black ink outlines**.
2. **Primitive geometry & wireframe striping:** `InkBox`/`InkCylinder` draw `EdgesGeometry(28°)` polygon stripes down curved trunks, pine cones, and switch levers; `Stickman3D` uses low-segment `20×20` spheres with 4-step `MeshToonMaterial` showing flat triangular facets; trees are 3 sharp cones; landslides are 3 tilted boxes; the cabin lacks backrests, windows, and an end-wall (showing a black void).
3. **Flat textures & missing GPU caching:** `paintedTextures.ts` draws 256px flat `fillRect` squares with zero `bumpMap` or `roughnessMap`. Meanwhile `RailwayParts.tsx` allocates fresh `EdgesGeometry` and `createToonGradientTexture` per component mount instead of sharing cached GPU resources.
4. **Unused GPU headroom & no reusable asset catalog:** `StoryShort3D` omits `N8AO` and sky/horizon depth even though Mốc 0 (`docs/superpowers/plans/2026-12-20-moc0-spike-report.md`) measured only `3,511 MiB` peak VRAM (`12.09s` / 5s) with `N8AO` active on GTX 1660 SUPER (`6,144 MiB`). Furthermore, there is no searchable asset catalog for future episodes to look up existing parts before building new ones.

**Primary Goal:** Upgrade `cartoon3d-composer/` into **Engine v3** — raising 3D silhouettes, PBR materials, character illustration quality, lighting/atmosphere, and introducing a **Lookup-First Unified Asset Library + 2-Tier Cache** (supporting procedural builders by default plus optional local `.glb` drop-in overrides) so every future channel episode gets faster and visually richer while staying comfortably under `6 GB` VRAM on `--gl angle`.

---

## 2. Goals, Non-Goals, and Anti-Goals

### Goals
1. **Reference-Aligned Hybrid Visual Look as New Default:** Transition `StoryShort3D` worlds to tactile soft-lit PBR (`MeshStandardMaterial` with procedural `map` + `bumpMap` + `roughnessMap`, soft shadows, `N8AO`, gradient `SkyDome` + distant horizon silhouettes) while upgrading `Stickman3D` to smooth-mesh 3D cartoon characters with 2D-illustrated outfits and crisp smooth-normal ink outlines. Retire `EdgesGeometry` wireframe lines completely across all v3 world geometry (replacing wireframe box outlines with real 3D recessed trim/mullions, `N8AO` crevice shadows, and subtle dark seam lines baked into `pbrTextures.ts`). *(Proposed Call — see Section 5.5 for `styleMode` behavior.)*
2. **Lookup-First Asset Library + 2-Tier Cache (`src/engine/library/` + `catalog.json`):**
   - **Authoring-time Lookup & Reuse:** A machine-readable `catalog.json` indexes all channel assets (vehicles, foliage, rocks, furniture, architectural modules, lighting/material kits). Future episode directors query `catalog.json` first: reuse an existing `.glb` or procedural builder by ID, and only create & register a new procedural builder when missing.
   - **Optional `.glb` Priority Slot:** Wire Three.js's built-in `GLTFLoader` (`three/examples/jsm/loaders/GLTFLoader.js`, zero new npm packages) with Remotion `staticFile()` + `delayRender()`/`continueRender()` so any user-provided `.glb` placed in `cartoon3d-composer/public/assets/glb/` and referenced in `catalog.json` overrides or extends procedural assets automatically (auto-scaled to meters, bottom-grounded at `y = 0`, shadow-enabled, RAM-cached).
   - **Runtime RAM Cache (`cache.ts`):** Deduplicate `BufferGeometry`, 512×512 PBR texture triplets (`map`, `bumpMap`, `roughnessMap`), 512×512 character outfit/face textures, `THREE.Material`, and parsed `GLTF` scenes across all shots and actors to prevent VRAM leaks and redundant allocations.
3. **Channel-Wide Character Upgrade (`Stickman3D` v3):**
   - Smooth high-subdivision head (`32×32`) and torso capsule (`24×24`) with zero visible polygon facets.
   - Procedural 512×512 Canvas2D **illustrated outfit textures** (`outfitCanvas.ts`) mapped cleanly onto the 3D torso (`coat`, `jacket`, `vest`, `dress`), drawing lapels, buttons, pockets, scarf/tie, belt, seam lines, and stylized cloth folds dynamically from `StickmanCast` colors.
   - Crisp uniform dark-ink outlines via smooth-normal vertex-extruded shader (`BackSide`) instead of uneven scaling or wireframe lines, plus glossy cartoon highlight arcs on hair caps (`frame_0001.jpg` reference) and clean rounded limbs/boots with improved seated and lever-grip alignment.
4. **High-Detail Procedural Library Builders (Proven on Railway & Train Cabin):**
   - Organic multi-cluster foliage (`tree_pine`, `tree_broadleaf`) and sculpted terrain/rock mounds (`boulder_cluster`, `landslide_mound`) using displaced organic meshes & `InstancedMesh` instead of sharp cones and tilted boxes.
   - Detailed mechanical & architectural builders: `express_locomotive` & `passenger_carriage` (recessed windows with frames/glass, metallic spoked wheels with axles/bogies/springs, brass trim & rivet rows, front buffer beam/cowcatcher, headlamp bezel), `train_cabin` (enclosed end-wall & corridor door, recessed side windows with mullions & passing night scenery, upholstered backrest benches with wooden top rails, overhead chrome luggage racks, brass-mounted ceiling globes), `station_canopy`, `signal_tower`, `switch_lever`, and `track_bed` (beveled sleepers, rail clips, metallic I-profile rails on pebbled ballast).
5. **Atmosphere & Post-Processing Under 6 GB VRAM:**
   - Add procedural `SkyDome` (horizon gradient, soft moon/storm clouds, distant silhouetted treeline/mountains).
   - Enable `halfRes` `N8AO` + subtle tone mapping inside `StoryShort3D`'s single `<ThreeCanvas>` (`dpr={1}` at native `1080×1920`, `EffectComposer multisampling={0}`) with a configurable `qualityTier` (`"high" | "lite"`) safeguard.
6. **Skills & Pipeline Integration + Full Verification:**
   - Update `skills/cartoon-3d/` and `skills/pipelines/storytelling-shorts/` with the Lookup-First Asset Library workflow and `.glb` drop-in specification.
   - Preserve 100% backwards compatibility with v2 `C3DStorySpec`, legacy compositions (`DioramaShort`, `PaintedShort`, `CourtPBRShort`), and all existing Python/TS tests.
   - Re-render `output/nguoi-gac-ghi-300-hanh-khach/final.mp4` on `--gl angle` and verify VRAM (`< 5,500 MiB` target / `< 6,144 MiB` hard ceiling) and visual fidelity across all 12 shots.

### Non-Goals
- No Blender rendering pipeline or cloud AI 3D generation APIs.
- No custom furniture rebuild for `diorama_stage` and `courtroom` in this milestone (they automatically inherit `Stickman3D` v3, `pbrTextures`, `SkyDome`, `N8AO`, and organic `tree_pine`).
- No shipping third-party downloaded `.glb` files in git (only the loader infrastructure, budget validation, and a tiny generated test `.glb` fixture for automated verification).
- No re-generating audio (`voice.wav`, `word_timestamps.json`, `final_mix.m4a`) or modifying `remotion-composer/`.
- No redesign of `CaptionOverlay` typography or `RemotionVfxLayer` pacing/badges.

### Anti-Goals (Failure Conditions Even If Render Succeeds)
- Peak GPU VRAM exceeding `6,144 MiB` or triggering `--gl angle` OOM / render time exceeding `6 minutes` for a 57s clip.
- Any `EdgesGeometry` polygon wireframe lines appearing on v3 world geometry, trees, cylinders, levers, or characters.
- Remotion capturing frames before an async `.glb` finishes loading (missing `delayRender`/`continueRender`).
- Per-frame geometry/texture allocations leaking VRAM across a 1,700-frame render.
- Exporting procedural Three.js code to disk `.glb` as a fake "speed cache" (procedural builds stay parametric and cached in RAM).
- Visual regressions or breaking changes to v2 `story_spec.json` or legacy single-scene tests.

---

## 3. Constraints

- **Hardware & Runtime:** Windows + PowerShell 5.1, Node.js `>= 22`, FFmpeg/ffprobe on PATH, NVIDIA GTX 1660 SUPER (`6,144 MiB` VRAM ceiling; target peak `<= 5,200 MiB`).
  - **Pre-Plan Throwaway GPU Spike Verified (2026-12-21):** Rendered 5s (`150 frames @ 1080×1920`, `30fps`, `--gl angle`, `dpr={1}`, `EffectComposer multisampling={0}` + `N8AO halfRes aoSamples=8 denoiseSamples=4` + `ToneMapping ACES_FILMIC` + `2048×2048` shadow map + 18× 512px PBR textures + 6 smooth `32×32` outlined characters + metallic spoked wheels + 12 organic multi-cluster pines):
    - Idle VRAM: `1,220 MiB` -> **Peak VRAM: `3,173 MiB` / `6,144 MiB`** (delta `+1,953 MiB`, nearly `3.0 GB` headroom remaining).
    - 5s render wall time: **`18.79s`** (`~8.0 fps` -> projects to **`~3.5 min`** for full `56.9s` / 1,707-frame render, well under the `6 min` ceiling).
    - Visual takeaway applied below: `directionalLight` MUST set `shadow-normalBias={0.03}` (with `shadow-bias={-0.0003}`) to prevent shadow-acne striping on bump-mapped PBR walls.
  - **Pre-Plan Throwaway `.glb` Pipeline & Heavy Stress Spikes Verified (2026-12-21):**
    - *Minimal `.glb` (`1,508 B`, `12` tris):* Bundled via `bundle({ publicDir })`, loaded on Frame 0 via `staticFile()` + `GLTFLoader` + `delayRender()`/`continueRender()` (`--gl angle`, `N8AO halfRes` + `ToneMapping` + `shadow-normalBias={0.03}`): auto-scaled to `1.8m`, grounded cleanly at `y = 0`, zero shadow acne.
    - *Heavy textured `.glb` stress test (`2.14 MB`, embedded `1.43 MB` `1024×1024` PNG texture, `28,800` tris/instance × 3 instances = `86,400` scene tris sharing `GLTF_PROMISE_CACHE`):* Peak VRAM **`3,462 MiB` / `6,144 MiB`** (`+1,909 MiB` from `1,553 MiB` idle, `2.68 GB` headroom), 5s (`150 frames @ 1080×1920`) rendered in **`14.34s`** (`~10.5 fps`), pure Python stdlib header parser accurately reported `magic=0x46546c67 bytes=2245388 mb=2.14 tris=28800 images=1`.
- **Zero New Dependencies:** Use already-installed `three@0.174.0` (includes `three/examples/jsm/loaders/GLTFLoader.js`), `@react-three/fiber@9`, `@react-three/postprocessing@3`, `n8ao@1.9.0`, `remotion@4.0.484`, `zod@3.24.0`.
- **Determinism:** Every procedural texture, rock displacement, foliage cluster, animation, and particle MUST be deterministic from explicit seeds and `useCurrentFrame()` — zero `Math.random()`.
- **Remotion Static Asset Serving:** `cartoon3d-composer/scripts/render.mjs` MUST pass `publicDir: path.join(PROJECT_ROOT, "public")` to `bundle()` so `staticFile("assets/glb/<file>.glb")` resolves reliably in both headless render and Remotion Studio.
- **`.glb` Guardrails & Pre-Render Enforcement *(Proposed Call)*:** Any `.glb` registered in `catalog.json` or referenced in `shots[].props` MUST be local under `cartoon3d-composer/public/assets/glb/`, `<= 3 MB` file size, `<= 30,000` triangles, and normalized at load time to metric height (`1u = 1m`) with bottom resting at `y = 0`.
  - **Pre-render Tier 1 check (`tools/video/cartoon3d_renderer.py`):** Before invoking Remotion/Chromium, Tier 1 static QA validates every referenced `.glb` path (no directory traversal outside `public/assets/glb/`), checks file size (`<= 3 MB`), and parses the lightweight JSON chunk of the `.glb` binary header (no heavy 3D library needed in Python) to sum primitive triangle count (`<= 30,000`).
  - **Violation Policy:** If a `.glb` is missing or violates budget and its catalog entry has a procedural `builderId`, Tier 1 logs a structured warning and passes an override flag (or skips the `.glb`) so rendering falls back safely to the procedural builder without touching GPU memory. If a `.glb`-only entry (`builderId: null`) is missing or violates budget, Tier 1 **fails fast** before launching Chromium. Runtime `GlbAsset.tsx` retains graceful fallback to `builderId` if a network/parse error occurs.
- **TypeScript / Node Compatibility:** Enable `"resolveJsonModule": true` in `cartoon3d-composer/tsconfig.json` and import `catalog.json` using standard ESM JSON import (`with { type: "json" }`) compatible with Node 22, `tsc --noEmit`, `node --test`, and Remotion's bundler.

---

## 4. Approaches Considered

| Approach | Summary | Tradeoffs | Verdict |
|---|---|---|---|
| **A. 100% Procedural Library + RAM Cache** | Every prop, vehicle, tree, and material is a parametric TS procedural builder indexed in `catalog.json`, backed by a RAM geometry/texture cache. | 100% visual cohesion and full parametric animation, but cannot drop in pre-made `.glb` models later without engine rework. | Rejected (no `.glb` extension path) |
| **B. Lookup-First Hybrid Library (Procedural Core + Optional `.glb` Priority Slot + 2-Tier Cache)** | Unified `AssetLibrary` + `catalog.json` resolves assets in order: (1) optional local `.glb` in `public/assets/glb/` if registered, (2) high-detail parametric procedural builder in `src/engine/library/` with RAM cache, (3) agent builds & registers a new procedural builder only if missing. | Adds ~100 lines for Remotion-safe `GlbAsset` loader + `.glb` budget rules, but delivers a 100% autonomous procedural channel engine on Day 1 while allowing drop-in `.glb` upgrades anytime without touching engine internals. | **Selected** |
| **C. `.glb`-First Asset Pipeline** | Source/curate `.glb` files as the primary world assets; Three.js handles layout, lighting, and stickman actors. | High risk of style clash across mixed sources, rigid static meshes hard to animate (wheels, levers, signals), and stalls autonomous production whenever a script needs a novel setting. | Rejected (hurts channel autonomy & cohesion) |

---

## 5. System Architecture

### 5.1 Two-Tier Cache & Lookup-First Library (`cartoon3d-composer/src/engine/`)

```text
cartoon3d-composer/
├── public/
│   └── assets/
│       └── glb/                     # Optional user drop-in .glb assets (<= 3MB, <= 30k tris)
└── src/engine/
    ├── cache.ts                     # Tier-2 Runtime RAM Cache (Geometry, Material, CanvasTexture, GLTF Promises)
    ├── pbrTextures.ts               # Procedural 512x512 PBR packs: { map, bumpMap, roughnessMap } (cached)
    ├── outfitCanvas.ts              # Procedural 512x512 illustrated 2D comic outfit textures for Stickman3D
    ├── SkyDome.tsx                  # Gradient sky sphere + distant horizon mountain/treeline silhouette
    └── library/
        ├── catalog.json             # Channel-wide Asset Registry (lookup-first index for runtime & agents)
        ├── index.ts                 # resolveAssetSpec(), listCatalog(), registerProceduralBuilder()
        ├── GlbAsset.tsx             # Remotion-safe GLTFLoader (delayRender/continueRender, RAM cache, 1m auto-scale, y=0 grounding)
        ├── FoliageParts.tsx         # Organic tree_pine, tree_broadleaf, boulder_cluster, landslide_mound (InstancedMesh)
        ├── VehicleParts.tsx         # spoked_wheel, express_locomotive, passenger_carriage
        └── ArchitectureParts.tsx    # track_bed_detailed, station_canopy_detailed, signal_tower_detailed, switch_lever_detailed, cabin_* parts
```

#### Lookup Order (`catalog.json` & `library/index.ts`)
Each entry in `catalog.json` follows a validated schema:
```json
{
  "id": "tree_pine",
  "category": "foliage",
  "tags": ["forest", "mountain", "storm", "outdoor"],
  "defaultHeightM": 7.0,
  "source": "procedural",
  "builderId": "tree_pine",
  "glbFile": null,
  "animated": true,
  "maxTriangles": 1200
}
```
At runtime, when a world or custom set requests `<LibraryAsset id="tree_pine" heightM={7.2} ... />`:
1. Look up `id` in `catalog.json`.
2. If `entry.glbFile` is non-null (and `source === "glb"` or override enabled): render `<GlbAsset file={entry.glbFile} targetHeightM={heightM ?? entry.defaultHeightM} ... />`.
   - `GlbAsset` calls `delayRender("Loading GLB ...")`, loads via `GLTFLoader` from `staticFile("assets/glb/" + file)` (cached in `cache.ts` as a shared `Promise<THREE.Group>` so a `.glb` is fetched & parsed once across all frames/shots), clones the scene graph for the instance, computes `THREE.Box3` to normalize scale to `targetHeightM` and translate `min.y` to `0`, enables `castShadow`/`receiveShadow`, and calls `continueRender()`.
   - If the `.glb` fails to load or is missing, gracefully falls back to `entry.builderId` (if present) and logs a clear warning instead of crashing the render.
3. Otherwise, render the registered procedural builder (`entry.builderId`) with full parametric props (`heightM`, `color`, `windStrength`, `frame`, `leverAngleDeg`, etc.).

#### Declarative `story_spec.json` Props & TSX Usage *(Proposed Call)*
Support **both** TSX composition (`<LibraryAsset>` inside built-in/custom worlds) AND declarative placement directly in `story_spec.json` so future channel episodes can dress existing worlds with any catalog asset or `.glb` without writing new TSX:
- Extend `StoryShotSchema` (`src/lib/schema.ts`) with optional `props: z.array(ShotPropSchema).default([])`:
  - `ShotPropSchema`: `{ assetId: string, position: [x, y, z], rotationY?: number, heightM?: number, scale?: number, color?: string, glbOverride?: string }`
- `StoryShort3D.tsx` renders each shot's `props[]` via `<LibraryAsset>` grounded at `getWorldGroundY(activeShot.worldPreset, prop.position[0], prop.position[2]) + prop.position[1]`.
- `tools/video/cartoon3d_renderer.py` Tier 1 static QA validates that every `shots[].props[].assetId` exists in `catalog.json` and runs `.glb` budget checks on any `glbOverride` or catalog-linked `.glb`.

#### Authoring-Time Lookup Rule (For Future Channel Episodes)
Documented in `skills/cartoon-3d/SKILL.md` and `skills/pipelines/storytelling-shorts/{scene-plan,assets}-director.md`:
1. Before authoring a new episode's `story_spec.json` or `customSetId`, the agent reads `cartoon3d-composer/src/engine/library/catalog.json`.
2. For every required prop/environment element, **reuse existing catalog IDs** (`.glb` or procedural) by passing scale/color/position parameters.
3. Only when an element has no suitable match in `catalog.json` does the agent add a new reusable procedural builder under `src/engine/library/` and append its entry to `catalog.json` (never one-off throwaway boxes inside a single shot).

### 5.2 Procedural PBR Material System (`pbrTextures.ts` + `cache.ts`)

Upgrade `paintedTextures.ts` (preserving `getPaintedSurfaceTexture` as a thin compatibility wrapper) with `getPbrTextureSet(pattern, baseColor, repeatX, repeatY)`:
- Generates deterministic **512×512** Canvas2D textures cached in `cache.ts`:
  - `map` (`SRGBColorSpace`): Rich layered painterly brushwork, planks, pebbles, stone joints, subtle color variation, and dark crevice accents.
  - `bumpMap` (`NoColorSpace`): Matching grayscale height map (raised pebbles/bark/wood planks, recessed grout/seams) driving `bumpScale` (`0.04–0.14`) so directional light creates tactile surface relief matching `frame_0000.jpg`.
  - `roughnessMap` (`NoColorSpace`): Per-pixel roughness contrast (e.g., wet stone/gravel specular puddles in storm scenes vs matte soil/wood).
- **Supported Reusable Patterns (Channel-Wide):**
  `gravel_ballast`, `soil_bumpy`, `wood_plank`, `stone_tile`, `mud_wet`, `painted_metal`, `rusted_iron`, `fabric_plush`, `plaster_wall`, `asphalt_wet`.
- **VRAM Guardrail:** Strictly 512×512 textures, deduplicated by canonical cache key, `generateMipmaps = true`, `anisotropy = 4`. Total texture RAM across a full 12-shot story stays under `~40 MB`.

### 5.3 Character Upgrade (`Stickman3D` v3 + `outfitCanvas.ts` + `faceCanvas.ts`)

- **Smooth Volumetric Meshes & Seamless Face Blending:**
  - Head: `sphereGeometry` upgraded from `20×20` to `32×32` (`MeshStandardMaterial` with soft roughness `0.78`, subtle warm hemisphere fill — eliminating all visible triangular facets). The curved front face decal panel uses a matching lit `MeshStandardMaterial` (same roughness `0.78`, `polygonOffset` to prevent z-fighting) instead of unlit `MeshBasicMaterial`, so the face blends invisibly into the 3D head shading without an edge seam.
  - Torso: `capsuleGeometry` upgraded to `16×24` segments, UV-mapped with a cached **512×512 `outfitCanvas.ts` texture** instead of flat solid color + floating sphere buttons.
- **2D Illustrated Outfit Canvas (`outfitCanvas.ts`):**
  - Draws crisp comic ink details directly onto the torso wrap based on `cast.vestStyle` (`coat`, `jacket`, `vest`, `dress`), `cast.outfitPrimary`, and `cast.outfitSecondary`:
    - Collar/lapels, tie or draped scarf, buttoned placket, stitched chest/side pockets, belt/waistband seam, subtle cel-shadow gradient along the lower torso and sides, and fabric fold strokes.
- **Clean Uniform Ink Outlines:**
  - Replace uneven `scale={[1.07, 1.04, 1.08]}` inverted-hull meshes with a cached smooth-normal vertex-extrusion `ShaderMaterial` (`createInkOutlineMaterial(thickness, "#0f172a")`, reusing the extrusion technique already proven in `src/lib/toon.ts`) applied cleanly to head, torso, hair, and hats — giving consistent comic line weight from every camera distance without polygon seams.
- **Hair, Hats & Limbs:**
  - Add glossy cartoon highlight arcs on 3D hair caps (matching `frame_0001.jpg`), sculpted peaked cap brims with gold band & emblem, and slightly thicker, smoothly rounded dark ink stick limbs (`radius = 0.030m`, 14 segments) with seamless spherical elbows/knees and rounded cartoon boots.
  - Tune `sit_calm`, `sit_sleeping`, `hold_baby`, and `pull_lever` rig offsets in `springRig.ts` so seated characters rest cleanly against upholstered backrests (never clipping into solid cubes) and hands grip the switch lever shaft cleanly without colliding with the counterweight sphere (`sh09.png` fix).

### 5.4 Organic Foliage, Vehicles & Architectural Library Builders

1. **Organic Foliage & Rocks (`FoliageParts.tsx`):**
   - `tree_pine`: Tapered bark-textured trunk (`wood_plank` bump) with root flare + 5–6 overlapping organic foliage tiers built from deterministically noise-displaced low-poly clusters (`IcosahedronGeometry(detail=1)` deformed into ruffled drooping boughs, vertex-shaded dark underneath to rich forest green on tips) — **zero `EdgesGeometry` stripes**.
   - `tree_broadleaf`: Reusable channel deciduous tree (sculpted forked trunk + clustered organic foliage puffs) ready for future urban/park/school episodes.
   - `boulder_cluster` & `landslide_mound`: Deterministic noise-displaced jagged rock formations + layered wet mud embankment (`mud_wet` + `soil_bumpy` PBR) + snapped wooden sleepers, scattered boulders (`InstancedMesh`), and tilted striped warning barricade.
2. **Detailed Vehicles (`VehicleParts.tsx`):**
   - `spoked_wheel`: Metallic beveled tire rim (`metalness: 0.75, roughness: 0.28`), recessed wheel web, 8 radial spokes, central hubcap, and steel flange (matching `frame_0000.jpg`).
   - `express_locomotive` & `passenger_carriage`: Multi-part riveted steel body (`painted_metal` PBR), recessed cream-trimmed window frames with dark wooden mullions & warm illuminated interior planes, raised brass waist trim with instanced rivet dots, curved ribbed roof with vents/smokestack, front nose with buffer beam, twin round buffers, angled cowcatcher, recessed headlamp bezel + warm volumetric light cone, underframe bogies with coil springs, and rotating `spoked_wheel` sets.
3. **Detailed Architecture & Cabin (`ArchitectureParts.tsx` + `TrainCabinWorld.tsx`):**
   - `track_bed_detailed`: Sloped trapezoidal gravel ballast berm (`gravel_ballast` PBR with strong bump), instanced beveled timber sleepers (`wood_plank` PBR) with iron tie-plates, metallic I-beam twin rails (`metalness: 0.8, roughness: 0.25`), and tapered animated switch blades.
   - `station_canopy_detailed`: Beveled stone platform edge with yellow safety stripe, fluted iron columns with decorative arched knee-braces, timber roof rafters/fascia, ornate hanging globe lanterns with warm glow, and framed vintage station signboard.
   - `signal_tower_detailed`: Concrete plinth, steel mast with ladder rungs & maintenance platform, hooded signal box with sun-visors over red/green glass lenses.
   - `switch_lever_detailed`: Cast-iron base (`rusted_iron` PBR) with curved notched quadrant arc, forged steel lever rod, wooden grip handle, and weighted red-and-white counter-ball (positioned cleanly for two-hand pull).
   - `TrainCabinWorld` upgrade: Enclosed wooden carriage with **front/back bulkhead wall & glass corridor door** (fixes `sh06.png` black void), recessed side windows with wooden frames & moving night-forest/starlight backdrop planes outside, plush dark-green/burgundy **seats with tall cushioned backrests, wooden top grab-bars, and seat frames** (matching `frame_0001.jpg`), overhead metallic luggage racks, planked wood floor with bump seams, and brass-mounted glowing ceiling globes.

### 5.5 SkyDome, Lighting & Post-Processing (`StoryShort3D.tsx`, `LightingRig.tsx`, `SkyDome.tsx`)

- **`SkyDome.tsx`:** Large inverted sphere (`radius = 95m`, `depthWrite = false`) using a lightweight 2-color/3-stop vertical gradient shader (`zenith -> mid -> horizon`) per `lightingPreset`, subtle drifting cloud wisps (deterministic from `globalFrame`), and a surrounding low-poly silhouetted mountain/treeline horizon ring (`radius = 65m`) that blends seamlessly into scene fog.
- **`LightingRig.tsx`:** Keep existing 6 named presets (`storm_night`, `warm_station`, `cabin_warm`, `golden_relief`, `day_bright`, `dramatic_court`), calibrated for PBR `MeshStandardMaterial` (balanced hemisphere fill + warm/cool key-rim separation + `2048×2048` PCFSoftShadowMap with tight shadow frustum, `shadow-normalBias={0.03}`, and `shadow-bias={-0.0003}` for crisp, acne-free character & wheel contact shadows on bumped surfaces).
- **Post-Processing & `styleMode` Semantics (`StoryShort3D.tsx`) *(Proposed Call)*:**
  - Set `<ThreeCanvas width={width} height={height} shadows dpr={1}>` (at native `1080×1920`, `dpr={1}` renders crisp full-resolution pixels without unnecessary 4K VRAM spikes).
  - Mount a single lightweight `<EffectComposer multisampling={0}>` containing:
    - `<N8AO halfRes aoRadius={0.65} intensity={1.6} distanceFalloff={1.0} aoSamples={8} denoiseSamples={4} />` when `qualityTier !== "lite"` (default `"high"`), and
    - `<ToneMapping mode={ToneMappingMode.ACES_FILMIC} />` (from `@react-three/postprocessing` + `postprocessing`) inside `<EffectComposer>`, because `<EffectComposer>` overrides `<ThreeCanvas gl.toneMapping>` to `NoToneMapping`.
  - **`styleMode` in `StoryShort3D` (all modes share v3 tactile PBR worlds, `SkyDome`, `N8AO`, and zero `EdgesGeometry` wireframes):**
    - `"painted"` *(default — Reference Hybrid Look)*: Tactile PBR worlds + `Stickman3D` smooth-normal thick black ink outlines + comic-illustrated outfits.
    - `"diorama"`: Warm tabletop PBR worlds + slightly stronger `N8AO` (`aoRadius={0.85}`) + soft un-outlined `Stickman3D` miniature finish.
    - `"pbr"`: Crisp architectural PBR worlds + `N8AO` + clean un-outlined `Stickman3D`.
  - Add optional `qualityTier?: "high" | "lite"` to `C3DStorySpecSchema` (default `"high"` — backwards-compatible with all existing specs).

---

## 6. What's Left to the Builder (Implementation Discretion)

- Exact Canvas2D noise/brushwork formulas and `bumpScale` values inside `pbrTextures.ts` and `outfitCanvas.ts` (tuned visually on test stills).
- Exact segment counts and vertex-displacement math in `FoliageParts.tsx`, `VehicleParts.tsx`, and `ArchitectureParts.tsx`, provided every builder stays lightweight (`tree_pine <= 1,200` tris, `express_locomotive <= 15,000` tris, `passenger_carriage <= 10,000` tris).
- Exact `springRig.ts` joint angle refinements for `pull_lever`, `sit_calm`, `sit_sleeping`, and `hold_baby` to eliminate clipping in `sh06`, `sh09`, and `sh10`.
- Exact camera micro-tweaks in `projects/nguoi-gac-ghi-300-hanh-khach/story_spec.json` if upgraded cabin/lever geometry benefits from slightly adjusted framing (while preserving exact shot durations, audio sync, and Shorts safe-zone compliance).
- Unit test file layout in `cartoon3d-composer/src/engine/__tests__/` and `tests/test_cartoon3d_renderer.py`.

---

## 7. Verification Criteria

1. **TypeScript & Unit Tests (`node:test`, Zero New Dependencies):**
   - `npm run typecheck` (`tsc --noEmit`) exits `0`.
   - `node --test src/engine/__tests__/*.test.ts` (matching existing `node:test` + `node:assert/strict` suite with zero new packages) verifies: `catalog.json` schema & lookup priority (`.glb` -> procedural -> fallback), RAM cache deduplication (identical keys return same reference), `pbrTextures` & `outfitCanvas` deterministic pixel/draw-command generation (via injectable mock 2D context / pure procedural buffer helpers so tests run cleanly in plain Node without `jsdom`/`canvas`), `StoryShotSchema` `props[]` parsing, and `GlbAsset` bounding-box `1u = 1m` normalization + `y = 0` grounding math.
2. **Python Regression & `.glb` Guardrail Suite:**
   - `pytest tests/test_cartoon3d_renderer.py` passes 100% (legacy single-scene + `StoryShort3D` + new Tier 1 `catalog.json` ID lookup & `.glb` size/triangle budget & fallback/fail-fast tests).
3. **Synthetic `.glb` End-to-End Smoke Test:**
   - Generate a minimal valid `.glb` test fixture (e.g. via a tiny Node script using `GLTFExporter` into a temporary test entry or test asset), render a 1-frame Remotion still verifying `bundle({ publicDir })` + `staticFile()` + `delayRender()` + `GlbAsset` loads, scales to metric height, and renders cleanly without race conditions or black frames.
4. **Still-Sheet Visual QA (All 12 Shots + Legacy Worlds):**
   - `story_still_sheet` renders all 12 shots of `nguoi-gac-ghi-300-hanh-khach` plus smoke stills for `diorama_stage` and `courtroom`.
   - Visual inspection confirms: zero `EdgesGeometry` stripes on trees/levers, smooth un-faceted character heads, detailed illustrated outfits, organic trees & landslide boulders, metallic spoked train wheels & recessed windows, enclosed cabin with backrests & end-wall, visible `N8AO` crevice depth & sky horizon, zero clipping on lever/seats.
5. **Full Video Render & VRAM Benchmark (`--gl angle`):**
   - Render `output/nguoi-gac-ghi-300-hanh-khach/final.mp4` (`1080×1920`, `30fps`, `yuv420p`, `48kHz` stereo AAC, `~56.9s` matching `final_mix.m4a`) via `render_story` on `--gl angle`.
   - Measure and record peak GPU VRAM via `nvidia-smi` (**hard ceiling `< 6,144 MiB`**, **target `<= 5,200 MiB`**) and wall-clock render duration (**target `<= 6 minutes`**).
