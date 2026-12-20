# Camera & Motion Bible (`CameraRig`)

## 1. Shorts Safe-Zone (`1080x1920` Vertical `9:16`)
Keep all lead subjects, faces, and key props inside the YouTube Shorts / TikTok / Reels safe-zone:
- **Horizontal:** `x in [0.04, 0.84]` (leaves right 16% clear for Like/Comment/Share/Subscribe icons).
- **Vertical:** `y in [0.08, 0.75]` (leaves top 8% clear for status/search and bottom 25% clear for handle + `CaptionOverlay` at `bottomOffset = 340`).

## 2. Camera Grammar
- **Never hold a dead-static frame:** Every shot glides smoothly between `from -> to` and `lookFrom -> lookTo` (e.g. subtle push-in `fovFrom -> fovTo`, lateral glide, or crane).
- **Word-anchored timing:** Visual reactions and camera emphasis land **0–3 frames before** the stressed word onset.
- **Dutch roll (`rollDeg`):** Use `3°–5°` tilt during climax/strain/danger shots (`pull_lever`, landslide reveal).
- **Camera zoom (`zoom`):** Narrows effective FOV (`fov / zoom`) deterministically; `zoom > 1.0` tightens framing on faces/props.
- **Impact kick-shake (`camera_shake`):** High-frequency deterministic alternating-sign damped shake over 6–12 frames on lightning, switch snap, or passing train.

## 3. Single-`<ThreeCanvas>` Transitions (`RemotionVfxLayer`)
To respect the 6 GB VRAM ceiling (GTX 1660 SUPER), `StoryShort3D` mounts **one** `<ThreeCanvas>`. Shot transitions are rendered in screen-space by `RemotionVfxLayer`:
- `cut`: crisp hard cut (`opacity = 0`).
- `flash`: bright white impact flash decaying from `1.0 -> 0.0` over `durationFrames` (`4–8f`).
- `dip_black`: brief atmospheric black dip across location/time jumps.
- `dip_warm`: warm amber/golden dissolve for emotional relief/payoff beats.
