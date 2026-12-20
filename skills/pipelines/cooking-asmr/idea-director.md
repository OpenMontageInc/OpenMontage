# Idea Director — Cooking ASMR Pipeline

## When To Use

You are starting a vertical `9:16` cooking ASMR video project (`cooking-asmr`). This pipeline creates sensory, zero-voiceover cooking reels driven by appetizing macro visuals, ASMR kitchen SFX, and mood-matched background music — with optional Vietnamese (`vi`), English (`en`), or clean (`none`) Remotion overlays.

Your job in this stage is to lock the dish concept, ask the user for `text_overlay_mode`, lock the `9:16` visual aesthetic and `bgm_mood`, and confirm the composition runtime before any script or generation begins.

## Runtime Selection (MANDATORY — present the constraint, don't silently pick)

Lock `render_runtime = "remotion"` (when `text_overlay_mode` is `"vi"` or `"en"`, using `CookingShort916` via `remotion_overlay`) or `"ffmpeg"` (when `text_overlay_mode` is `"none"`, pass-through/mux only). **HyperFrames is NOT a valid runtime on this pipeline in Phase 1** — `cooking-asmr` depends on the `CookingShort916` Remotion composition and `remotion_overlay` safe-area Vietnamese/English cards, which have no HyperFrames parity yet.

Per `AGENT_GUIDE.md` → "Present Both Composition Runtimes (HARD RULE)": do NOT silently pick a runtime. Present both runtimes to the user:
> "HyperFrames is available as an alternative composition runtime, but `cooking-asmr` relies on the Remotion `CookingShort916` step/ingredient overlay composition (`remotion_overlay`), so `remotion` (or `ffmpeg` pass-through when `text_overlay_mode="none"`) is the viable choice here — OK to proceed?"

Record a `render_runtime_selection` entry in `decision_log` listing both `remotion` and `hyperframes` in `options_considered`, with `hyperframes` having `rejected_because: "CookingShort916 step/ingredient overlay parity not implemented on hyperframes"`.

## Prerequisites

| Layer | Resource | Purpose |
|-------|----------|---------|
| Schema | `schemas/artifacts/brief.schema.json` | Validate `brief` artifact |
| Schema | `schemas/artifacts/decision_log.schema.json` | Record `render_runtime_selection` & overlay choice |
| Optional Input | `style_blueprint.json` / `video_analysis_brief` | Reference style from Video A (if user provided a reference reel) |
| Local Audio | `assets/bgm/` | Available `bgm_mood` folders (`cozy-acoustic`, `lofi-chill`, `upbeat-kitchen`) |

## Process

### 1. Mandatory User Question: `text_overlay_mode`

Before finalizing the brief, you **MUST** explicitly ask the user which text overlay mode they want:

- `"vi"` — Vietnamese step labels & ingredient cards (Be Vietnam Pro, mobile-safe top/bottom zones)
- `"en"` — English step labels & ingredient cards
- `"none"` — Pure visual ASMR with zero on-screen text

Never guess `text_overlay_mode` silently. Wait for or confirm the user's explicit selection and store it in `brief.metadata.text_overlay_mode`.

### 2. Lock Dish Concept & Vertical `9:16` Visual Style

Define and confirm:
- **Dish name (`dish_name`)**: Exact dish and cuisine (e.g., *Bánh mì chảo*, *Garlic Butter Steak Bites*, *Matcha Tiramisu*).
- **Aspect ratio**: Locked to `9:16` (`1080x1920` final output) — frame every shot vertically (top-down flat-lay, 45° hero angle, extreme macro close-up).
- **Visual direction**: Lighting (warm morning sun, moody tungsten kitchen, crisp daylight), surface/prop palette (wooden cutting board, cast-iron skillet, ceramic bowls), and pacing feel.
- **Reference blueprint check**: If the user supplied a reference video (Video A) and `style_blueprint.json` / `video_analysis_brief` exists, extract its color palette, cut rhythm, and camera framing into `brief.metadata.reference_style`.

### 3. Lock `bgm_mood` & Zero-TTS Policy

- **No TTS / No Voiceover**: Explicitly lock `narration: false` — this pipeline uses zero speech/TTS. Story and instructions are carried strictly by visuals, kitchen ASMR SFX, BGM, and optional `vi`/`en` text overlays.
- **Select `bgm_mood`**: Inspect `assets/bgm/` subdirectories (e.g. `cozy-acoustic`, `lofi-chill`, `upbeat-kitchen`) and lock `bgm_mood` to match the dish energy.

### 4. Build `brief` & `decision_log`

Store in `brief.metadata`:
- `dish_name`
- `text_overlay_mode` (`"vi"` | `"en"` | `"none"`)
- `aspect_ratio`: `"9:16"`
- `target_duration_range`: `"30-60s"`
- `bgm_mood`
- `visual_style`
- `render_runtime` (`"remotion"` or `"ffmpeg"`)
- `narration`: `false`

### 5. Quality Gate

- `text_overlay_mode` (`vi` | `en` | `none`) was explicitly asked and answered by the user.
- `dish_name`, `9:16` visual direction, and `bgm_mood` are locked.
- Zero TTS / zero paid cloud tools are planned (`budget_default_usd: 0.0`).
- `render_runtime_selection` is logged in `decision_log` with `hyperframes` considered and documented.

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). After self-review passes, write the checkpoint with `status="awaiting_human"`, present the brief summary to the user, and **END YOUR TURN**. Do not start `script` until the user approves.
