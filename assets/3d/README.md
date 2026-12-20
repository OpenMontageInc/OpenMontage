# Internal 3D Assets (`assets/3d/`)

This directory holds optional local `.glb` props, environment stages, and textures for `cartoon3d-composer/` (`DioramaShort`, `PaintedShort`, `CourtPBRShort`).

## Procedural Fallback Guarantee

`cartoon3d-composer/` is 100% self-contained:
- When `layers.{background,midground,foreground}.glbPath` or `hero_prop.glbPath` is omitted (or no `.glb` files are placed here), `SceneStage` renders deterministic procedural Three.js geometry fallbacks (`backdrop`, `arch`, `pillars`, `bench`, `trees`, `desk`, and hero primitives `box`, `book`, `gavel`, `lantern`, `scroll`, `cup`).
- Characters are rendered 100% procedurally as 2D paper-cutout `CanvasTexture` meshes (`src/lib/characters.ts`) with crisp `paperEdge` outlines and `castShadow` enabled onto the 3D floor — zero `muse2api` calls required.

## Recommended Layout (Optional `.glb` Overrides)

```text
assets/3d/
├── README.md
├── stages/          # Optional backdrop/arch/courtroom .glb stages
├── props/           # Optional hero_prop .glb models (low-poly, < 50k tris)
└── textures/        # Optional tiling floor/wall PBR maps
```

## Asset Rules

1. Keep `.glb` assets self-contained (embedded textures) and normalized to unit scale (`1.0` = ~1 meter in Three.js world space).
2. Center pivot at bottom-center (`y = 0`) so floor contact aligns with `y = -1.1` stage floor.
3. Never commit large binary `.glb` files (> 5 MB) without verifying repo policy.
