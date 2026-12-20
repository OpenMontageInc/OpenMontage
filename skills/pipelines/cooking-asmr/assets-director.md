# Assets Director — Cooking ASMR Pipeline

## When To Use

You have an approved `scene_plan` with 6–12 vertical `9:16` scenes (`<= 10s` each). Your job is to verify `muse2api` readiness, generate the visual clips (and optional anchor keyframes) within strict concurrency limits, and let the user preview clips and decide whether to enable `keep_clip_audio: true` on any clip.

## Prerequisites

| Layer | Resource | Purpose |
|-------|----------|---------|
| Schema | `schemas/artifacts/asset_manifest.schema.json` | Validate `asset_manifest` artifact |
| Prior Artifacts | `state.artifacts["scene_plan"]["scene_plan"]` | Scene prompts, durations, SFX cues |
| Tool | `muse2api_image` (`tools/graphics/muse2api_image.py`) | Optional `9:16` hero/keyframe stills (I2V anchors) |
| Tool | `muse2api_video` (`tools/video/muse2api_video.py`) | Required `9:16` video clip generation (`1–10s`) |
| Readiness | `tools.muse2api_client.check_ready()` | Verify local `muse2api` gateway & active account |

## Process

### 1. Mandatory Pre-Generation Readiness Check (`check_ready()`)

Before calling `muse2api_image` or `muse2api_video`, **ALWAYS** run `check_ready()` from `tools.muse2api_client`:
- If `check_ready()` fails because the server is unreachable, stop and instruct the user to start it via `python start_all.py` in `moonreel-studio`.
- If `check_ready()` reports zero active accounts / cookies invalid, stop and instruct the user to open `http://127.0.0.1:18610/admin` to verify or refresh account cookies.
- Do **NOT** fall back to paid cloud providers (`video_selector`, `image_selector`, etc.).

### 2. Enforce Concurrency & Clean Audio Prompts

- **Concurrency `<= 2`**: Never run more than 2 concurrent `muse2api` generation calls (enforced both by client semaphore and your batching schedule).
- **Clean Audio Prompt Enforcement**: Verify every `muse2api_video` prompt carries the clean-audio suffix from `scene_plan` (`"silent video, no background music, no narration, no speech"` or `"natural cooking foley only, no background music, no voiceover"`).
- **9:16 & Duration Clamp**: Pass `aspect_ratio="9:16"` and `duration` in `1..10` matching the scene's `duration_sec`.

### 3. Generate Keyframes (Optional) & Video Clips

Following standard OpenMontage asset discipline:
1. **Hero scene sample first**: Generate scene 1 (or the climax hero scene) first and confirm visual style/consistency before generating the rest of the batch (or use a generated `muse2api_image` still as `reference_image` for `muse2api_video` I2V continuity).
2. **Batch generation**: Generate remaining scenes sequentially or in pairs (`<= 2` concurrent) into `projects/<project_id>/assets/video/scene_XX.mp4`.
3. Verify each downloaded file exists on disk and is non-empty (`ffprobe` confirms valid video stream, duration, and resolution).

### 4. User Preview & `keep_clip_audio` Confirmation

After all clips are generated, present the clip list (file paths, durations, visual summaries, and whether `ffprobe` found an audio stream) to the user for preview/listening:
- By default every clip has `keep_clip_audio: false`.
- **Ask the user explicitly** whether they want to set `keep_clip_audio: true` on any specific clip where the generated ASMR foley sounds clean and music-free.
- Record the confirmed per-clip `keep_clip_audio` booleans in `asset_manifest.metadata.clips`.

### 5. Build `asset_manifest`

Store in `asset_manifest`:
- `assets[]`: all generated image/video paths (`projects/<project_id>/assets/...`), each with per-item `cost_usd: 0.0`
- `metadata.clips`: ordered list of `{"scene_id", "path", "duration_sec", "keep_clip_audio"}`
- `metadata.bgm_mood` and `metadata.sfx_cues` carried forward for `edit` and `compose`
- `total_cost_usd: 0.0` at the root

### 6. Quality Gate

- `check_ready()` succeeded before generation.
- Concurrency remained `<= 2`.
- Every scene has a valid `.mp4` on disk (`<= 10s` planned duration).
- User reviewed clips and confirmed per-clip `keep_clip_audio` settings.

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). After self-review passes, write the checkpoint with `status="awaiting_human"`, present the generated clips and ask the user to confirm approval and any `keep_clip_audio: true` choices, then **END YOUR TURN**. Do not start `edit` until approved.
