# Character Bible (`Stickman3D` & `springRig`)

## 1. Volumetric 3D Construction (`Stickman3D.tsx`)
Never use flat `planeGeometry` paper-cutouts as the lead character look in `StoryShort3D`. Every character is a volumetric 3D articulated stickman at real-world metric scale (`1 unit = 1 meter`, default adult `heightM = 1.70`):
- **Feet at `y = 0`:** Local origin sits at the soles so `position.y = getWorldGroundY(preset, x, z)` always plants boots cleanly on floors/platforms.
- **Head (`radius = 0.24m`, ovoid `[1.06, 0.98, 0.92]`):** 3D sphere with inverted-hull ink outline (`THREE.BackSide`, `#0f172a`) in `painted` mode, plus a curved front face panel mapped to a crisp `512x512` Canvas2D face (`faceCanvas.ts`) and 3D hats (`rail_cap`, `conductor_cap`, `flat_cap`, `bowler`) or hair (`short`, `bob`, `bun`, `spiky`, `bald`).
- **Torso (`0.72m..1.28m`):** 3D rounded capsule/jacket with collar/scarf, buttons, vest lapels, and inverted-hull ink outline.
- **Articulated Limbs (`radius = 0.028m–0.032m`):** Cylindrical upperArm/forearm + spherical elbow/hand, thigh/shin + spherical knee/boot, plus 3D handheld props (`lantern`, `paper_notice`, `whistle`, `baby_bundle`, `flag`, `wrench`, `gavel`, `mic`, `book`).

## 2. Never-Frozen Rule
Every `Stickman3D` (lead or crowd extra) MUST stay alive at all times:
- Continuous deterministic sinusoidal chest breathing (`torsoBreathScaleY`) and subtle weight sway.
- Deterministic periodic blink (`((frame + seed * 37) % 108) < 4`, always closed for `sleeping`).
- Crowd extras stagger phases by `seed` so no two passengers/waiters move in lockstep.

## 3. Face v3.3 Expressions (`SUPPORTED_EXPRESSIONS`)
Push expressions past natural so they read at mobile Shorts size (`1080x1920`):
`neutral`, `happy`, `surprised`, `serious`, `worried`, `panicked`, `straining`, `relieved`, `sleeping`, `angry`, `proud`, `thinking`.
- `straining` / `panicked` automatically activate comic sweat drops (`sweatActive = true`).
- `rigTuples` (`[startFrame, durationFrames, stress]`) drive quantized 4-step lip-sync (`mouthOpen`), while silent pauses keep `mouthOpen === 0`.

## 4. Acting Presets (`StoryAction`)
`idle`, `talk`, `point`, `walk`, `run`, `pull_lever` (two-hand grip + torso lean-back under strain), `wave`, `sit_calm`, `sit_sleeping` (gentle head nod), `hold_baby`, `panicked`, `relieved`, `look_up`.
- Every reaction lands **0–3 frames before** its stressed word in `word_timestamps.json`.
