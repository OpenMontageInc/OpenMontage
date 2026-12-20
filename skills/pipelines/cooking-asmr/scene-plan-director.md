# Scene Plan Director — Cooking ASMR Pipeline

## When To Use

You have an approved `script` and `brief`. Your job is to turn the culinary beats into a concrete `scene_plan` ready for `muse2api_image` / `muse2api_video`, `cooking_editor`, `cooking_audio_mixer`, and `remotion_overlay`.

## Prerequisites

| Layer | Resource | Purpose |
|-------|----------|---------|
| Schema | `schemas/artifacts/scene_plan.schema.json` | Validate `scene_plan` artifact |
| Prior Artifacts | `state.artifacts["script"]["script"]`, `state.artifacts["idea"]["brief"]` | Beats, ingredients, `text_overlay_mode`, `bgm_mood` |
| Optional Reference | `style_blueprint.json` (or `video_analysis_brief`) | Pacing, lighting, and camera DNA from Video A |

## Process

### 1. Check Optional `style_blueprint.json`

If `style_blueprint.json` exists in the project directory (produced from a Video A reference analysis), read it and apply its:
- color temperature & lighting style,
- camera angles & movement vocabulary,
- cut pacing & transition rhythm.

If `style_blueprint.json` does not exist, proceed cleanly using `brief.metadata.visual_style`.

### 2. Enforce Scene Count & Hard Duration Bounds

- Divide the reel into **6–12 scenes**.
- Total runtime across all scenes MUST be **30–60s**.
- **HARD LIMIT: Every single scene MUST have `duration_sec <= 10s`** (recommended `3s–8s` per scene). `muse-video` (`muse2api_video`) supports `1–10s` per clip and `cooking_editor` rejects any clip with `duration_sec > 10.0`.
- Compute `start_sec` cumulatively for every scene so `remotion_overlay` and `cooking_audio_mixer` stay frame-accurate.

### 3. Plan Audio Layer Metadata (`sfx_cues`, `bgm_mood`, `keep_clip_audio`)

For the timeline and each scene:
- **`bgm_mood`**: Carry forward from `brief` (matching a directory in `assets/bgm/<bgm_mood>/`).
- **`keep_clip_audio`**: Default to **`false`** for every scene (`keep_clip_audio: false`). Keep raw AI video audio muted by default so unwanted AI hiss/music never leaks into the mix; the user may opt in on specific clips during the `assets` review gate.
- **`sfx_cues`**: Map concrete ASMR actions from `assets/sfx/` (`chop`, `sizzle`, `boil`, `pour`, `plate`) with exact timeline `start_sec` and `gain_db` (e.g., `0.0` to `+3.0` dB).

### 4. Mandatory Clean-Audio Prompt Rule for `muse-video`

When writing `video_prompt` for `muse-video` (`muse2api_video`) on **every** scene, you **MUST** explicitly declare the audio layer so the video model does not hallucinate background music or speech:
- If the scene is intended to be silent/SFX-replaced (`keep_clip_audio: false`): include `"silent video, no background music, no narration, no speech"` in the prompt.
- If the scene may optionally retain raw cooking foley: include `"natural cooking foley only, no background music, no voiceover, no speech"` in the prompt.

Never omit the clean-audio constraint from any `muse-video` prompt.

### 5. Include Overlay & Visual Details per Scene (`scene_plan.scenes[]` vs `scene_plan.metadata.scenes`)

Because `schemas/artifacts/scene_plan.schema.json` enforces `additionalProperties: false` on `scene_plan.scenes[]` items:
- **`scene_plan.scenes[]`**: Keep ONLY standard OpenMontage schema keys (`id`, `type: "generated"`, `description`, `start_seconds`, `end_seconds`, `script_section_id`, `framing`, `movement`, `overlay_notes`).
- **`scene_plan.metadata.scenes`**: Store the full cooking-specific scene objects here (plus `scene_plan.metadata.bgm_mood` and `scene_plan.metadata.text_overlay_mode`). Each item in `scene_plan.metadata.scenes` must include:
  - `scene_id` (e.g. `"scene_01"`)
  - `start_sec` (float >= 0)
  - `duration_sec` (float in `(0, 10]`)
  - `aspect_ratio`: `"9:16"`
  - `camera_framing` (e.g., top-down macro, 45° close-up, slow push-in)
  - `image_prompt` (optional keyframe prompt for `muse2api_image` I2V anchor)
  - `video_prompt` (9:16 motion prompt for `muse2api_video`, ending with clean-audio directive)
  - `step_label` (string, `""` if `text_overlay_mode == "none"`)
  - `ingredients` (list of strings, `[]` if `text_overlay_mode == "none"`)
  - `keep_clip_audio`: `false` (default)
  - `sfx_cues`: list of `{"action": "...", "start_sec": ..., "gain_db": ...}`

### 6. Quality Gate

- `6–12` scenes, total duration `30–60s`, every scene `duration_sec <= 10s`.
- `style_blueprint.json` respected if present.
- `bgm_mood`, `sfx_cues`, and `keep_clip_audio: false` default set.
- Every `muse-video` prompt contains explicit clean-audio directives (`no background music`, no speech/voiceover).

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). After self-review passes, write the checkpoint with `status="awaiting_human"`, present the scene-by-scene table (durations, prompts, SFX cues, overlay labels) to the user, and **END YOUR TURN**. Do not start `assets` until approved.
