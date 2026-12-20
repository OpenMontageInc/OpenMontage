# Cartoon 3D Composer Skill (`cartoon-3d`)

`cartoon3d-composer/` is an isolated React 19 + Three.js + React Three Fiber v9 + `n8ao` Remotion 4 workspace for deterministic `9:16` (`1080x1920 @ 30fps`) storytelling shorts with 1-pass Vietnamese-safe captions.

## 0. Engine v3 (`StoryShort3D` Multi-Shot) vs Legacy Single-Scene

- **Production Default (`StoryShort3D`, `C3DStorySpec`):** Single `dpr={1}` `<ThreeCanvas>` multi-shot composition driven by `story_spec.json` (`shots[]`, `cast`, `vfxEvents`, `captions`, optional `qualityTier: "high" | "lite"`). Renders smooth-mesh `Stickman3D` v3 actors (`32×32` head, `outfitCanvas` 2D-illustrated outfits, smooth-normal extruded `#0f172a` ink outlines), tactile `1u = 1m` PBR 3D worlds (`pbrTextures` 512px `map + bumpMap + roughnessMap`, `SkyDome`, `N8AO halfRes` + `ToneMapping ACES_FILMIC`, zero `EdgesGeometry`), `CameraRig` glides/zoom/kick-shakes, and `RemotionVfxLayer` atmospheric transitions.
- **Lookup-First Asset Library (`catalog.json` + `.glb` Priority Slot):** Before authoring a new episode's `story_spec.json` or `customSetId`, always read `cartoon3d-composer/src/engine/library/catalog.json` first. Reuse existing procedural builders or `.glb` assets by `assetId` via `shots[].props[]` or `<LibraryAsset>`, and only build & register a new procedural builder under `src/engine/library/` when missing. Drop-in `.glb` files live in `cartoon3d-composer/public/assets/glb/` (`<= 3 MB`, `<= 30,000` triangles, auto-scaled to `1u = 1m` and grounded at `y = 0`).
- **Knowledge Pack:** Read `bible/{characters,camera,environment,style}.md`, `presets/{acting_presets,camera_recipes,vfx_recipes}.json`, `presets/REVIEW_RUBRIC.md`, and `references/STYLE_BIBLE.md` before authoring `story_spec.json`.
- **Legacy Single-Scene (`C3DSceneSpec`):** `DioramaShort`, `PaintedShort`, `CourtPBRShort` remain 100% supported for backwards-compatible single-scene clips.

## 1. Style Cards (`comp` / `styleMode`)

| Style Card | Composition ID | Visual Signature | Best For |
|---|---|---|---|
| `diorama` | `DioramaShort` | Warm tabletop miniature stage, `N8AO` ambient occlusion, soft key shadows | Cozy explainers, slice-of-life, fables |
| `painted` | `PaintedShort` | Stylized cel/toon shading (`createToonGradientTexture`), `paperEdge` outlines, painterly palette | Folk tales, expressive comedy, illustrated stories |
| `pbr` | `CourtPBRShort` | Crisp PBR architectural/courtroom stage (`MeshStandardMaterial` roughness/metalness contrast + rim light) | Debates, legal/drama stories, investigative hooks |

## 2. Shorts Safe-Zone (`9:16` Vertical `1080x1920`)

All primary subjects (`character_bible`, `hero_prop`) and `camera.center` MUST stay inside the YouTube Shorts / TikTok / Reels safe-zone:

- **Horizontal:** `x in [0.04, 0.84]` (leaves right-side margin for Like/Comment/Share/Subscribe icons)
- **Vertical:** `y in [0.08, 0.75]` (leaves top margin for status/search and bottom 25% for channel handle + `CaptionOverlay` at `bottomOffset = 340`)

## 3. Camera Recipes

| Recipe | `camera.position` | `camera.fov` | `camera.center` | Use Case |
|---|---|---|---|---|
| **Standard Storytelling** | `[0, 2.0, 5.8]` | `42` | `[0.44, 0.44]` | Balanced character + stage + captions |
| **Dramatic Low-Angle** | `[0.4, 1.35, 5.0]` | `46` | `[0.42, 0.40]` | Courtroom / confrontation / authority |
| **Tabletop Miniature** | `[-0.8, 2.8, 6.2]` | `38` | `[0.46, 0.46]` | Diorama overview showing depth layers |

## 4. Character Bible Fields (`character_bible`)

- `id` (`string`): Character identifier (e.g. `"narrator"`)
- `name` (`string`): Display name
- `silhouette`: `"round" | "tall" | "chibi" | "scholar" | "judge"`
- `skinColor`, `hairColor`, `outfitPrimary`, `outfitSecondary`, `paperEdgeColor`: Hex colors
- `hairStyle`: `"bob" | "spiky" | "bun" | "cap" | "short"`
- `expression`: `"neutral" | "happy" | "surprised" | "serious" | "thinking"`
- `prop`: `"none" | "book" | "mic" | "gavel" | "coffee" | "pointer"`
- `paperEdgeWidth` (`0..24`, default `10`): White paper-cutout border thickness in canvas px
- `position` (`[x, y, z]`), `scale` (`number`)

All character animation is deterministic from `useCurrentFrame()` via `evaluateRigPose(frame, fps, rigTuples, beats)` (`src/lib/rig.ts`) — **zero `Math.random()`**.

## 5. `C3DSceneSpec` JSON Contract

Validated by `C3DSceneSpecSchema` (`cartoon3d-composer/src/lib/schema.ts`):

```json
{
  "comp": "DioramaShort",
  "durationInFrames": 150,
  "fps": 30,
  "palette": {
    "background": "#1c2333",
    "floor": "#e5dccb",
    "wall": "#334155",
    "accent": "#f97316",
    "primary": "#2563eb",
    "secondary": "#f59e0b",
    "ink": "#0f172a"
  },
  "lighting": {
    "ambientIntensity": 0.5,
    "keyIntensity": 2.4,
    "keyPosition": [4.5, 7.5, 5.0],
    "keyColor": "#fff7ed",
    "rimIntensity": 1.2,
    "rimColor": "#93c5fd",
    "rimPosition": [-4.0, 4.5, -3.5],
    "shadowEnabled": true
  },
  "camera": {
    "position": [0, 2.0, 5.8],
    "fov": 42,
    "center": [0.44, 0.44]
  },
  "layers": {
    "background": { "primitive": "backdrop", "scale": 1, "position": [0, 0, 0] },
    "midground": { "primitive": "arch", "scale": 1, "position": [0, 0, 0] },
    "foreground": { "primitive": "none", "scale": 1, "position": [0, 0, 0] }
  },
  "hero_prop": {
    "type": "box",
    "color": "#f97316",
    "position": [-1.25, -0.35, 0.5],
    "scale": 0.85
  },
  "character_bible": {
    "id": "narrator",
    "name": "Nhân vật",
    "silhouette": "chibi",
    "expression": "happy",
    "prop": "mic"
  },
  "beats": [
    { "start_sec": 0, "end_sec": 2.5, "action": "talk", "expression": "happy" }
  ],
  "rigTuples": [[10, 12, 0.8], [28, 10, 0.6]],
  "captions": {
    "enabled": true,
    "words": [
      { "word": "Xin", "start_sec": 0.0, "end_sec": 0.4 },
      { "word": "chào!", "start_sec": 0.4, "end_sec": 0.9 }
    ]
  }
}
```

## 6. CLI Render Contract (`scripts/render.mjs`)

```powershell
node scripts/render.mjs --comp DioramaShort --props scene.json --out out.mp4 --gl angle --scale 1
node scripts/render.mjs --comp PaintedShort --props scene.json --out preview.png --gl swangle --still-frame 15
```
