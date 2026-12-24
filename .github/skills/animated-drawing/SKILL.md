---
name: animated-drawing
description: Animate a supplied drawing or photo of a character with real mocap (Meta AnimatedDrawings) as a raster GIF or MP4; use ink-art to create a vector doodle from scratch.
disable-model-invocation: true
---

Read `skills/creative/animated-drawing.md`, then set up and run Meta's open-source **AnimatedDrawings** to animate the user's supplied drawing with the requested motion (dance / walk / jump / wave).

- Only for animating an *existing* humanoid drawing/photo. To create a vector doodle from scratch that draws itself → use `/ink-art`.
- Output is **raster** (the original drawing warped) — no vector, no draw-on reveal.
- Prefer the turnkey bundled-character path; the auto-rig path needs Docker + ~670 MB models.
