# Compose Director — Cooking ASMR Pipeline

## When To Use

You have `edit_decisions` (`edited_video.mp4` and optional `base_audio.wav`) and `asset_manifest`. This is an automated execution stage (`human_approval_default: false`). Your job is to select BGM, mix `48kHz stereo` audio with `cooking_audio_mixer`, mux audio onto `edited_video.mp4`, and render `output/<project>/final.mp4` via `remotion_overlay`.

## Runtime Routing (HARD CONSTRAINT)

This pipeline routes through `render_runtime="remotion"` (using `remotion_overlay` / `CookingShort916` for `text_overlay_mode` in `"vi"` | `"en"`) or `render_runtime="ffmpeg"` pass-through (when `text_overlay_mode == "none"`). **HyperFrames is NOT a valid runtime on `cooking-asmr` in Phase 1** because `CookingShort916` Vietnamese/English step-and-ingredient overlays have no HyperFrames parity.

- Verify `edit_decisions.render_runtime` matches the runtime locked at `idea` (`remotion` or `ffmpeg`). If `edit_decisions.render_runtime == "hyperframes"`, STOP and surface the governance conflict rather than silently switching runtimes.

## Prerequisites

| Layer | Resource | Purpose |
|-------|----------|---------|
| Schema | `schemas/artifacts/render_report.schema.json` | Validate `render_report` artifact |
| Schema | `schemas/artifacts/final_review.schema.json` | Initial post-render record |
| Prior Artifacts | `state.artifacts["edit"]["edit_decisions"]`, `state.artifacts["scene_plan"]["scene_plan"]`, `state.artifacts["idea"]["brief"]` | Normalized video, `base_audio.wav`, `sfx_cues`, `bgm_mood`, `text_overlay_mode` |
| Tool | `cooking_audio_mixer` (`tools/audio/cooking_audio_mixer.py`) | `select_bgm()` + two-branch `48kHz` stereo audio mix |
| Tool | `remotion_overlay` (`tools/video/remotion_overlay.py`) | `CookingShort916` `vi` / `en` / `none` overlay render -> `final.mp4` |

## Process

### 1. Select BGM & Mix Audio (`48kHz stereo`)

1. Read `bgm_mood` and `text_overlay_mode` from `brief.metadata` (`brief.metadata.bgm_mood`, `brief.metadata.text_overlay_mode`), and read `total_duration`, `edited_video_path`, and `base_audio_path` from `edit_decisions.metadata` (`edit_decisions.metadata.total_duration`, `edit_decisions.metadata.edited_video_path`, `edit_decisions.metadata.base_audio_path`).
2. Pick a deterministic local BGM track using `select_bgm(bgm_mood, "assets/bgm")` (or pass `mood` + `bgm_root="assets/bgm"` directly to `cooking_audio_mixer`).
3. Run `cooking_audio_mixer` (`mix_cooking_audio`) with:
   - `total_duration`: `edit_decisions.metadata.total_duration`
   - `mood` / `bgm_root` (or resolved `bgm_path`)
   - `sfx_cues`: Scene SFX cues from `scene_plan.metadata.scenes`
   - `sfx_root`: `"assets/sfx"`
   - `base_audio_path`: `edit_decisions.metadata.base_audio_path` (if not `None`)
   - `keep_clip_audio`: `True` if `edit_decisions.metadata.base_audio_path` is present, else `False`
   - `output_path`: `projects/<project_id>/renders/mixed_audio.m4a`
4. `cooking_audio_mixer` automatically chooses:
   - **Branch 1 (BGM-only)**: when no valid SFX cues exist and `base_audio_path` is inactive — loops BGM with smooth fade-in/out and no `sidechaincompress`.
   - **Branch 2 (Foreground ducking)**: layers SFX cues and/or `base_audio.wav` as foreground and ducks BGM via `sidechaincompress`.
   The mixer verifies `48kHz` (`48000Hz`) stereo output and duration match via `ffprobe`.

### 2. Mux Mixed Audio onto `edited_video.mp4`

Combine `edit_decisions.metadata.edited_video_path` (`edited_video.mp4`, video stream) and `mixed_audio.m4a` (audio stream) cleanly with FFmpeg (`-c:v copy -c:a copy` or `-c:a aac -b:a 192k`, `-map 0:v:0 -map 1:a:0 -shortest -movflags +faststart`) to produce `projects/<project_id>/renders/muxed_video.mp4`.

### 3. Render Overlays via `remotion_overlay`

Call `remotion_overlay` (`render_cooking_overlay`):
- `video_path`: `projects/<project_id>/renders/muxed_video.mp4`
- `scenes`: Ordered list of `{start_sec, duration_sec, step_label, ingredients}` from `scene_plan.metadata.scenes`
- `text_overlay_mode`: Locked mode from `brief.metadata.text_overlay_mode` (`"vi"` | `"en"` | `"none"`)
- `fps`: `30`
- `output_path`: `output/<project>/final.mp4`

Note: When `text_overlay_mode == "none"`, `remotion_overlay` performs a direct copy to `output/<project>/final.mp4` without launching Remotion; when `"vi"` or `"en"`, it stages media safely and renders `CookingShort916` at `1080x1920 @ 30fps` (`h264` + `aac`).

### 4. Persist `render_report` & `final_review`

Write `render_report` pointing to `output/<project>/final.mp4` and checkpoint `compose` with `status="completed"`.

### 5. Quality Gate

- `select_bgm()` and `cooking_audio_mixer` produced `48kHz` stereo audio matching timeline duration.
- Audio muxed cleanly with `edited_video.mp4`.
- `remotion_overlay` produced `output/<project>/final.mp4` in the approved `text_overlay_mode` (`vi` | `en` | `none`).
