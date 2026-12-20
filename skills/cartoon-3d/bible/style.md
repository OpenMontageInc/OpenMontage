# Visual Style & Lighting Bible (`painted` / `diorama` / `pbr`)

## 1. Default Production Style: `painted`
`StoryShort3D` defaults to `styleMode: "painted"` to match the reference channel look without heavy screen-space post-processing:
- **Characters (`Stickman3D`):** 2-tone cel/toon shading (`createToonGradientTexture`) + lightweight inverted-hull ink outlines (`THREE.BackSide`, `#0f172a`) on curved head/hat/torso + crisp `512x512` outlined Canvas2D face.
- **Architecture & Vehicles (`RailwayParts`, `TrainCabinWorld`):** Crisp `EdgesGeometry` (`thresholdAngle = 28°`) dark ink `<lineSegments>` so train bodies, windows, wheels, canopies, and cabin furniture have clean comic linework without normal-splitting artifacts.
- **Shadows:** Key directional light casts `2048x2048` shadow maps onto real-scale floors and props.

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
