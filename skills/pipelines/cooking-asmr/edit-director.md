# Edit Director — Cooking ASMR Pipeline

## When To Use

You have an approved `scene_plan` and `asset_manifest` (with confirmed per-clip `keep_clip_audio` flags). This is an automated execution stage (`human_approval_default: false`). Your job is to trim every clip to its planned `duration_sec`, normalize all clips from `720p/24fps` to `1080x1920 @ 30fps` (`yuv420p`), and produce `edited_video.mp4` plus `base_audio.wav` (when any clip has `keep_clip_audio: true`).

## Prerequisites

| Layer | Resource | Purpose |
|-------|----------|---------|
| Schema | `schemas/artifacts/edit_decisions.schema.json` | Validate `edit_decisions` artifact |
| Prior Artifacts | `state.artifacts["scene_plan"]["scene_plan"]`, `state.artifacts["assets"]["asset_manifest"]` | Scene timings, clip paths, `keep_clip_audio` flags |
| Tool | `cooking_editor` (`tools/video/cooking_editor.py`) | Timeline trim, `1080x1920 @ 30fps` normalization, optional `base_audio.wav` extraction |

## Process

### 1. Build Exact Clip Timeline List

Assemble the ordered `clips` array from `scene_plan` + `asset_manifest`:
- `path`: Local generated clip path (`scene_XX.mp4`)
- `duration_sec`: Exact planned duration in `(0, 10.0]` (`<= 10s` enforced by `cooking_editor`)
- `keep_clip_audio`: Per-clip boolean confirmed in `assets` (`false` by default)

### 2. Execute `cooking_editor`

Run `cooking_editor` (`prepare_cooking_timeline`):
- `clips`: Ordered list of `{path, duration_sec, keep_clip_audio}`
- `output_video_path`: `projects/<project_id>/renders/edited_video.mp4`
- `output_base_audio_path`: `projects/<project_id>/renders/base_audio.wav`
- `target_fps`: `30`

`cooking_editor` trims each clip to `duration_sec`, scales & center-crops from source `720p/24fps` to `1080x1920` (`setsar=1`), converts to `30fps` `yuv420p` (`libx264`, `-an`), and concatenates into `edited_video.mp4`.
- If **any** clip has `keep_clip_audio: true`, `cooking_editor` also writes `base_audio.wav` (`48kHz stereo`, `pcm_s16le`) preserving audio only for opted-in clips and inserting exact-duration silence for muted clips.
- If **all** clips have `keep_clip_audio: false`, `base_audio_path` is `None`.

### 3. Verify Outputs & Record `edit_decisions`

- Verify `edited_video.mp4` exists and matches `total_duration` at `1080x1920`, `30fps`, `yuv420p`.
- If `base_audio_path` was produced, verify `base_audio.wav` exists and matches `total_duration`.
- Persist `edit_decisions` conforming strictly to `schemas/artifacts/edit_decisions.schema.json` (`additionalProperties: false` at root):
  - Top-level required keys: `version: "1.0"`, `cuts` (ordered list of `{id, source, in_seconds: 0, out_seconds: duration_sec}`), and `render_runtime` (carried from `brief.metadata.render_runtime`, e.g. `"remotion"` or `"ffmpeg"`).
  - Store all cooking-specific outputs inside `edit_decisions.metadata`: `total_duration`, `edited_video_path`, `base_audio_path` (or `null`), `fps: 30`, and `clips`.
- Checkpoint `edit` with `status="completed"`.

### 4. Quality Gate

- Every clip trimmed accurately to `duration_sec <= 10.0`.
- `edited_video.mp4` normalized to `1080x1920 @ 30fps` (`yuv420p`).
- `base_audio.wav` generated whenever at least one clip has `keep_clip_audio: true`.
