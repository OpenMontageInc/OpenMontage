# Review Director — Cooking ASMR Pipeline

## When To Use

You have `render_report` and `output/<project>/final.mp4`. This is an automated QA & metadata stage (`human_approval_default: false`). Your job is to run technical `ffprobe` validation, inspect visual/audio/overlay quality, produce `final_review` and `video_metadata`, and write `output/<project>/metadata.json` for the `publish` stage.

## Prerequisites

| Layer | Resource | Purpose |
|-------|----------|---------|
| Schema | `schemas/artifacts/final_review.schema.json` | Final QA record |
| Schema | `schemas/artifacts/video_metadata.schema.json` | Normalized `video_metadata` artifact (`schema_version: "2.0"`) |
| Prior Artifacts | `state.artifacts["compose"]["render_report"]`, `brief`, `script`, `scene_plan` | Output path, dish details, ingredients, scenes |
| Tool | `ffprobe` / `ffmpeg` (via shell) | Technical stream verification & spotcheck frame sampling |

## Process

### 1. Technical Verification via `ffprobe`

Run `ffprobe` on `output/<project>/final.mp4` (`-v error -show_format -show_streams -of json`) and assert **all** technical specs pass:
- **Resolution**: `1080x1920` (`width == 1080`, `height == 1920`)
- **Frame rate**: `30fps` (`r_frame_rate` / `avg_frame_rate` resolves to `30/1`)
- **Audio stream**: present, `48kHz` (`sample_rate == 48000`), `stereo` (`channels == 2`)
- **Duration**: within `30–60s` (`30.0 <= duration_sec <= 60.0`) and matching planned timeline
- **Container / Pixel format**: `h264`, `yuv420p`, `aac`, non-empty file

If any check fails, fail review (`status: "revise"` or `"fail"`), report exact `ffprobe` mismatch, and route back to `edit` or `compose` before presenting to the user.

### 2. Visual, Pacing & Text Overlay Review

Sample at least 4 frames across opening, prep, cooking climax, and plating (`ffmpeg`) and review:
- **Visual quality**: Appetizing vertical `9:16` framing, no black opening frame, no clipped crops or generation artifacts.
- **Rhythm & pacing**: Smooth cuts (`<= 10s` per scene), hook lands in the opening seconds, energy peaks during sear/pour/plate.
- **Audio balance**: BGM ducks smoothly under ASMR SFX / opted-in clip audio, no clipping, no unintended AI background music bleed.
- **Overlay legibility** (when `text_overlay_mode` is `"vi"` or `"en"`): Vietnamese diacritics or English labels render cleanly inside mobile safe areas without overlapping key food action.

Update `final_review` with `status: "pass"` only when every check passes.

### 3. Export `output/<project>/metadata.json` & `video_metadata` Artifact

Write `output/<project>/metadata.json` (UTF-8 JSON, `ensure_ascii=False`) conforming to `schemas/artifacts/video_metadata.schema.json` (`schema_version: "2.0"`):
```json
{
  "schema_version": "2.0",
  "project_id": "<project_id>",
  "pipeline_type": "cooking-asmr",
  "language": "vi",
  "duration_sec": 45.0,
  "aspect_ratio": "9:16",
  "title_candidates": [
    "3–5 hook-led Shorts/Reels title options matching the dish and language"
  ],
  "dish_name": "<approved dish_name>",
  "ingredients": [
    "<ingredient with exact quantity>"
  ],
  "text_overlay_mode": "vi",
  "final_video_path": "output/<project>/final.mp4",
  "scenes": [
    {
      "scene_id": "scene_01",
      "start_sec": 0.0,
      "duration_sec": 5.0,
      "step_label": "...",
      "ingredients": ["..."]
    }
  ]
}
```
Verify `metadata.json` parses cleanly and validates against `schemas/artifacts/video_metadata.schema.json` (non-empty `title_candidates`, `dish_name`, `ingredients`, `text_overlay_mode` in `"vi" | "en" | "none"`, numeric `duration_sec`, `aspect_ratio`, `language`, and full `scenes` list) so the `publish` stage (`skills/core/youtube-packaging.md`) can consume it directly.

### 4. Finalize & Checkpoint

Checkpoint `review` with `status="completed"`, `artifacts={"final_review": final_review, "video_metadata": video_metadata}`, and present the QA summary + `output/<project>/metadata.json` path before advancing to `publish`.

### 5. Quality Gate

- `ffprobe` passed (`1080x1920`, `30fps`, `48kHz stereo`, `30–60s`).
- Visual, pacing, audio, and overlay QA passed (`final_review.status == "pass"`).
- `video_metadata` artifact and `output/<project>/metadata.json` written matching `schemas/artifacts/video_metadata.schema.json` (`schema_version: "2.0"`).
