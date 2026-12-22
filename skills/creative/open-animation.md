# Open Animation Bridge

## When to Use

Use this skill when a production needs an open, local, or engine-native animation
path instead of a proprietary motion workflow.

Supported entry points:

| Need | Engine | Skill / Tool |
|------|--------|--------------|
| Inspect local open runtimes | Unified route table | `open_animation` with `operation="capabilities"` |
| Render an approved composition | Remotion / HyperFrames / FFmpeg | `open_animation` with `operation="render_composition"`; requires matching proposal and edit runtime locks |
| Hand-drawn doodles and walking characters | Ink Theater / Ink Puppet | `skills/creative/ink-theater.md`, `ink-theater/README.md` |
| Synthetic terminal and CLI scenes | Remotion TerminalScene | `tools/video/video_compose.py`, `.agents/skills/synthetic-screen-recording/SKILL.md` |
| Kinetic typography and HTML/CSS motion | HyperFrames | `.agents/skills/hyperframes/SKILL.md`, `.agents/skills/hyperframes-animation/SKILL.md` |
| React-based chart and layout animation | Remotion | `.agents/skills/remotion-best-practices/SKILL.md` |
| Interactive 3D worlds | HyperFrames + Three.js | `open_animation` with `operation="build_world"`; `skills/creative/3d-world-generation.md` |
| Mathematical/scientific animation | Manim | `open_animation` with `operation="render_math"`; `.agents/skills/manim-composer/SKILL.md` |

## Selection Process

1. Start with the visual promise and authoring constraints.
2. Use the existing animation-runtime selector; do not add an ad hoc renderer.
3. Reuse only mechanics; in atelier work, do not reuse frozen components.
4. Record `composition_mode` and `render_runtime` decisions before production.
5. Keep source assets and canonical artifacts under `projects/<project-id>/`.

The bridge delegates to the existing tools; it does not introduce a new renderer.
It preserves the approved `render_runtime` for compositions. Manim scene code runs
locally through MathAnimate's existing safety checks; never bypass those checks.

## Quality Gate

- The selected engine supports the required motion.
- Required Layer 3 skills are read before prompting or authoring.
- The result is deterministic or seeded where replay matters.
- The composition is not a static-image fallback unless explicitly approved.
