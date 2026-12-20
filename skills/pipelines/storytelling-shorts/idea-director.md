# Idea Director — Storytelling Shorts Pipeline

## When To Use

You are starting an audio-first vertical `9:16` Vietnamese storytelling short (`storytelling-shorts`). This pipeline produces `45–90s` (`1080x1920 @ 30fps`, `48kHz` stereo) narrated shorts with local VoiceStudio clone TTS (`voicestudio_tts`), `faster-whisper` word-level alignment, and either deterministic 3D stages (`cartoon-3d`, default) or Character Sheet 2D scenes (`hybrid-2d`).

Your job in this stage is to lock the story concept, present and log `visual_mode_selection`, lock the VoiceStudio clone voice and `bgm_mood`, and present both composition runtimes and authoring modes before any script or generation begins.

## Visual Mode Selection (MANDATORY — `cartoon-3d` default vs `hybrid-2d`)

Present both `production_modes` to the user and recommend **`cartoon-3d` (default, `--gl angle`)**:

- **`cartoon-3d` (Default, `--gl angle`):** Renders stylized 3D diorama (`DioramaShort`), cel/toon (`PaintedShort`), or PBR courtroom (`CourtPBRShort`) stages with 2D paper-cutout characters and built-in Vietnamese `CaptionOverlay` in `cartoon3d-composer/`. Zero `muse2api` image/video latency, deterministic frame-exact rendering, and verified GPU-accelerated `--gl angle` render path.
- **`hybrid-2d`:** Generates an English-only Character Sheet + scene stills/clips via `muse2api_image` / `muse2api_video` and composites them in Remotion `StoryShort916`. Best when the story demands illustrated 2D anime/cinematic art rather than stylized 3D stages.

Record a `visual_mode_selection` entry in `decision_log` with both `cartoon-3d` and `hybrid-2d` in `options_considered`.

## Runtime Selection & Composition Mode (MANDATORY)

Per `AGENT_GUIDE.md` → "Present Both Composition Runtimes (HARD RULE)": do NOT silently pick `render_runtime`. Present both runtimes to the user:

> "For composition, both `remotion` (`cartoon3d-composer` / `StoryShort916`) and `hyperframes` are available on this machine. For `storytelling-shorts`, `remotion` is recommended because our Vietnamese `CaptionOverlay`, `DioramaShort`/`PaintedShort`/`CourtPBRShort` 3D stages, and `StoryShort916` 2D compositing run natively on Remotion with zero parity gaps — OK to proceed with `remotion` (or would you prefer `hyperframes`)?"

Record a `render_runtime_selection` entry in `decision_log` listing both `remotion` and `hyperframes` in `options_considered` (when `remotion` is chosen, note why `hyperframes` was not selected in `rejected_because`).

Also present and log `composition_mode` in `decision_log` (`category: "composition_mode"`):
- **`templated` (Default):** Uses the pipeline's battle-tested `DioramaShort`/`PaintedShort`/`CourtPBRShort` (`cartoon-3d`) or `StoryShort916` (`hybrid-2d`) templates with Shorts safe-zone captions.
- **`atelier`:** Hand-authored one-off composition (higher token/iteration cost; only when explicitly requested).

## Prerequisites

| Layer | Resource | Purpose |
|---|---|---|
| Schema | `schemas/artifacts/brief.schema.json` | Validate `brief` artifact |
| Schema | `schemas/artifacts/decision_log.schema.json` | Record `visual_mode_selection`, `render_runtime_selection`, `composition_mode` |
| Local Voices | `assets/voices/voice_catalog.json` | Available VoiceStudio `clone` voice presets |
| Local Audio | `assets/bgm/` | Available `bgm_mood` folders |
| Optional Input | `blueprints/<ref-slug>/` (`video_analysis_brief`, `ideas.json`) | Reference blueprint & selected Vietnamese concept from Video A |

## Process

### 1. Lock Concept & Reference Blueprint (if any)

- If `blueprints/<ref-slug>/ideas.json` or `video_analysis_brief` exists, carry forward the user-selected concept, hook, and pacing profile.
- Otherwise, confirm the Vietnamese topic, target audience, emotional arc, and `45–90s` target duration.

### 2. Lock VoiceStudio Voice & `bgm_mood`

- Inspect `assets/voices/voice_catalog.json` and select a local VoiceStudio `clone` voice for `voicestudio_tts` (zero paid cloud TTS).
- Inspect `assets/bgm/` subdirectories and lock `bgm_mood` to match the story tone.

### 3. Build `brief` & `decision_log`

Store in `brief.metadata`:
- `visual_mode` (`"cartoon-3d"` | `"hybrid-2d"`, default `"cartoon-3d"`)
- `style_card` (for `cartoon-3d`: `"diorama"` | `"painted"` | `"pbr"`)
- `voice` (VoiceStudio clone voice id)
- `bgm_mood`
- `aspect_ratio`: `"9:16"`
- `target_duration_range`: `"45-90s"`
- `render_runtime`: `"remotion"` | `"hyperframes"`
- `composition_mode`: `"templated"` | `"atelier"`

### 4. Quality Gate

- `visual_mode_selection`, `render_runtime_selection`, and `composition_mode` are all logged in `decision_log`.
- Local VoiceStudio `clone` voice and `bgm_mood` are locked (`budget_default_usd: 0.0`).

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). After self-review passes, write the checkpoint with `status="awaiting_human"`, present the brief summary to the user, and **END YOUR TURN**. Do not start `script` until the user approves.
