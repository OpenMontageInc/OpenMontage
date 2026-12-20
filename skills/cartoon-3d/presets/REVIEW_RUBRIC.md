# Cartoon 3D Review Rubric (`StoryShort3D`)

Use this rubric to inspect `story_still_sheet` (`sh01..sh12` + baseline stills) before full video render, and spot frames from `final.mp4`.

## Pass Threshold
- **Minimum score:** Every category `>= 8.5 / 10`.
- **Hard fail:** Any black frame, frozen character, floating/clipping feet, trees/trains smaller than humans, or caption/callout outside the Shorts safe-zone (`x in [0.04, 0.84]`, `y in [0.08, 0.75]`).

## Categories (0–10)
1. **Camera & Motion:** Smooth glides, appropriate Dutch roll/zoom, no static dead holds, no wall clipping.
2. **Characters & Crowds Alive:** Volumetric `Stickman3D` with crisp ink outlines, continuous breathing/blinking, staggered crowd motion, clear facial expressions at mobile size.
3. **Metric Scale & Grounding:** `1u = 1m` proportions (trees `5.5–8.5m`, train `3.85m`, character `1.70m`), soles planted cleanly on `groundAt(x, z)`.
4. **Word-Sync & Story Clarity:** Visual beat matches narration within `0–3` frames; props and world state (`blackout`, `landslide`, `pull_lever`, `sparks`) read clearly without audio.
5. **Shorts Safe-Zone & Captions:** Faces, `stat_callout` pills, and `CaptionOverlay` (`bottomOffset = 340`) never overlap or collide with YouTube Shorts UI chrome.
6. **Look & Lighting:** Rich `painted` toon shading + dark ink edges, readable night contrast (`mean_luma >= 5.0`, `luma_contrast >= 20.0`), zero muddy or flat grey frames.
