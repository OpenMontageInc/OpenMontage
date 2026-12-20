# Review Director — Storytelling Shorts Pipeline

## When To Use

You have `render_report` and `output/<project>/final.mp4`. Verify all technical, audio, caption, and safe-zone quality bars, then emit `final_review` and `video_metadata` (`output/<project>/metadata.json`) for the `publish` stage.

## Process

### 1. Technical Inspection (`ffprobe`)

Run `ffprobe` on `output/<project>/final.mp4` and verify:
- Resolution: `1080x1920` (`9:16` vertical)
- Frame rate: `30fps` (`yuv420p`)
- Audio: `48kHz` stereo, non-clipped, clear voiceover over ducked BGM
- Duration: `45–90` seconds (matching `voice.wav` + tail pad)

### 2. Visual & Caption QA

Sample key frames and inspect:
- Vietnamese `CaptionOverlay` legibility (diacritics intact, no clipping, inside Shorts safe-zone above `bottomOffset = 340`)
- Word-level caption sync against `voice.wav`
- Smooth scene transitions with zero black frames or audio pops

### 3. Emit `final_review` & `video_metadata` (`output/<project>/metadata.json`)

Write `output/<project>/metadata.json` (UTF-8, matching `schemas/artifacts/video_metadata.schema.json`) containing:
- `project`, `pipeline`: `"storytelling-shorts"`, `visual_mode`
- `title_candidates`, `hook_text`, `duration_sec`, `scenes`, `bgm_mood`, `language`: `"vi"`

Record both `final_review` (`status="pass"`) and `video_metadata` artifacts at the `review` checkpoint (`human_approval_default: false`).
