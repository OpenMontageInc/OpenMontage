# Visual Style & Lighting Bible (`painted` / `diorama` / `pbr`)

## 1. Default Production Style: `painted` (Engine v3 Reference Hybrid Look)
`StoryShort3D` defaults to `styleMode: "painted"` (with `qualityTier: "high"`), pairing tactile PBR 3D environments with smooth 2D-illustrated cartoon characters:
- **Characters (`Stickman3D` v3):** Smooth `32×32` head + lit face decal (`polygonOffset`), `16×24` torso mapped with 512px `outfitCanvas.ts` 2D-illustrated comic clothing (`coat`, `jacket`, `vest`, `dress`), and uniform smooth-normal vertex-extruded `#0f172a` ink outlines (`createInkOutlineMaterial`, `BackSide`). (`diorama` / `pbr` modes disable character outlines while keeping PBR worlds and `N8AO`.)
- **Tactile PBR Worlds (`pbrTextures.ts` + `library/`):** 512×512 procedural `{ map, bumpMap, roughnessMap }` packs cached in `cache.ts` (`gravel_ballast`, `soil_bumpy`, `wood_plank`, `stone_tile`, `mud_wet`, `painted_metal`, `rusted_iron`, `fabric_plush`, `plaster_wall`, `asphalt_wet`), organic displaced foliage/boulders, spoked metallic wheels, recessed window frames, and enclosed cabins — **zero `EdgesGeometry` wireframe lines**.
- **Atmosphere, Shadows & Post-Processing:** `SkyDome` horizon gradient + silhouetted treeline/mountains, `2048×2048` soft shadows with `shadow-normalBias={0.03}` and `shadow-bias={-0.0003}`, and `<EffectComposer multisampling={0}>` hosting `<N8AO halfRes />` (when `qualityTier !== "lite"`) + `<ToneMapping mode={ToneMappingMode.ACES_FILMIC} />`.

## 2. Named Lighting Presets (`LightingRig.tsx`)
| Preset | Mood | Key & Rim Signature |
|---|---|---|
| `storm_night` | Tense night storm | Deep slate-indigo sky/fog, cool moonlight key + warm practical lanterns/headlights |
| `warm_station` | Cozy/nostalgic night station | Warm amber canopy globes + cool blue night shadows |
| `cabin_warm` | Safe enclosed train interior | Warm tungsten ceiling globes (`#ffedd5`) + dark rain windows outside |
| `golden_relief` | Emotional payoff / dawn | Warm golden-peach key + violet-blue shadow fill |
| `day_bright` | Crisp daylight | High-key sun + soft sky blue horizon fog |
| `dramatic_court` | High-contrast drama | Tight warm spotlight key + cool rim separation |

## 3. Remotion Event VFX (`RemotionVfxLayer.tsx`)
Screen-space deterministic overlays (`useCurrentFrame()`):
- `rainIntensity` slanted SVG rain streaks, `lightning_flash` / `impact_flash`, `speed_lines`, `vignette_pulse`, and Vietnamese `stat_callout` / `countdown_badge` pills placed strictly inside the Shorts safe-zone (`top: 150..280px`, `left: 56px`, `maxWidth: 74%`) clear of `CaptionOverlay` (`bottomOffset = 340`).
