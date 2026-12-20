# Environment & Metric Scale Bible (`1 unit = 1 meter`)

## 1. Real-World Metric Scale Table (`METRIC_SCALE`)
Every world kit in `cartoon3d-composer/src/engine/worlds/` shares `1 unit = 1 meter`:

| Asset | Real-World Dimension | Ratio vs. Adult (`1.70m`) |
|---|---|---|
| Adult `Stickman3D` | `1.70m` tall | `1.0×` |
| Baby (held in cabin) | `0.45m` tall | `0.26×` |
| Switch Lever Box + Handle | `1.35m` tall | `0.80×` (chest height for two-hand pull) |
| Station Platform | `1.05m` above track bed | `0.62×` |
| Locomotive / Carriage | `3.85m` tall × `2.90m` wide × `11.0m` long | `2.26×` |
| Station Canopy | `4.60m` tall | `2.70×` |
| Signal Tower Pole | `5.20m` tall | `3.05×` |
| Pine / Forest Trees | `5.50m – 8.50m` tall | `3.2× – 5.0×` |
| Landslide Mud & Boulders | `3.50m` tall across Track 2 | `2.06×` |

## 2. Grounding & Sight-Line Rules
- **No floating or sinking:** `SolidsRegistry.groundAt(x, z)` resolves exact surface elevation (e.g. `1.05m` on station platform, `0.0m` on ballast/tracks).
- **Three depth layers:** Every exterior shot composes foreground framing elements, midground action, and distant silhouettes/trees/fog.
- **No giant cut-off blobs:** Keep foreground props `>= 1.8m` from the camera lens or cleanly framed at edges.
- **Custom Set Slot (`customSetId`):** Built-in `WorldPreset` kits (`railway_station`, `railway_track`, `railway_switch`, `railway_landslide`, `train_cabin`, `diorama_stage`, `courtroom`) cover standard sets; unique episode sets register via `registerCustomSet(id, Component)` and `worldPreset: "custom"`.
