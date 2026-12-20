# Review Director — Cooking ASMR Pipeline

## When To Use

You have `render_report` and `output/<project>/final.mp4`. This is an automated QA & packaging stage (`human_approval_default: false`). Your job is to run technical `ffprobe` validation, inspect visual/audio/overlay quality, and write `output/<project>/metadata.json` ready for Phase 2 `youtube-agent-skills`.

## Prerequisites

| Layer | Resource | Purpose |
|-------|----------|---------|
| Schema | `schemas/artifacts/final_review.schema.json` | Final QA record |
| Schema | `schemas/artifacts/publish_log.schema.json` | Publish-ready summary artifact |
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

### 3. Export `output/<project>/metadata.json` for Phase 2 (`youtube-agent-skills`)

Write `output/<project>/metadata.json` (UTF-8 JSON, `ensure_ascii=False`) containing all required fields:
```json
{
  "title_candidates": [
    "3–5 hook-led Shorts/Reels title options matching the dish and language"
  ],
  "dish_name": "<approved dish_name>",
  "ingredients": [
    "<ingredient with exact quantity>"
  ],
  "text_overlay_mode": "vi | en | none",
  "duration_sec": 45.0,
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
Verify `metadata.json` parses cleanly, has non-empty `title_candidates`, `dish_name`, `ingredients`, `text_overlay_mode` (`"vi"` | `"en"` | `"none"`), numeric `duration_sec`, and the full `scenes` list so Phase 2 `youtube-agent-skills` can consume it directly.

### 4. Finalize & Checkpoint

Record `publish_log` referencing `output/<project>/final.mp4` and `output/<project>/metadata.json`, checkpoint `review` with `status="completed"`, and present the final video path + metadata summary to the user.

### 5. Quality Gate

- `ffprobe` passed (`1080x1920`, `30fps`, `48kHz stereo`, `30–60s`).
- Visual, pacing, audio, and overlay QA passed (`final_review.status == "pass"`).
- `output/<project>/metadata.json` written with `title_candidates`, `dish_name`, `ingredients`, `text_overlay_mode`, `duration_sec`, `scenes` for `youtube-agent-skills`.
