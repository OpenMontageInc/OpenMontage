# Edit Director — Storytelling Shorts Pipeline

## When To Use

You have approved `scene_plan` and `asset_manifest`. This stage renders per-scene video clips (`cartoon-3d`) or normalizes/trims generated clips (`hybrid-2d`) to `1080x1920 @ 30fps` (`yuv420p`) while honoring the locked `render_runtime_selection` from `decision_log`.

## Mode A: `cartoon-3d` (Sequential Scene Render via `cartoon3d_renderer`)

Render each `C3DSceneSpec` sequentially using `cartoon3d_renderer` (`mode="render_scene"`) with the Mốc 0 Spike defaults:
- **GL backend:** Default `gl="angle"` (hardware-accelerated ANGLE). Only fall back to `gl="swangle"` if GPU/ANGLE initialization fails, and log any fallback in `decision_log`.
- **Temp isolation:** `cartoon3d_renderer` isolates `REMOTION_TMP` per render to prevent Windows `TEMP` collisions; do not run parallel Remotion renders against the same `work_dir`.
- **Resolution:** `1080x1920 @ 30fps` (`scale=1`).
- **`scene_spec` is an object/dict:** Load the scene JSON into a Python dict before passing it to `cartoon3d_renderer`, along with `words` and `scene_start_sec` when driving `words_to_rig_tuples`.

```python
import json
from pathlib import Path

scene_spec = json.loads(
    Path("projects/<project>/scenes/scene_01.json").read_text(encoding="utf-8")
)

cartoon3d_renderer.execute({
    "mode": "render_scene",
    "scene_spec": scene_spec,
    "words": scene_words,
    "scene_start_sec": 0.0,
    "output_path": "projects/<project>/renders/scene_01.mp4",
    "work_dir": "projects/<project>/work/scene_01",
    "gl": "angle",
    "scale": 1,
})
```

## Mode B: `hybrid-2d` (Trim & Normalize Clips)

For `hybrid-2d`, trim and normalize each generated video clip (`muse2api_video`) or still image (`muse2api_image`) to its exact TTS-aligned `duration_sec` at `1080x1920 @ 30fps` (`yuv420p`, matching `render_runtime_selection` for downstream `StoryShort916` compositing).

## Quality Gate

- Every scene clip exists on disk at `1080x1920 @ 30fps` (`yuv420p`) with exact planned duration.
- `edit_decisions` artifact records every rendered/normalized scene path and duration.
- Auto-proceeds (`human_approval_default: false`) once self-review passes.
