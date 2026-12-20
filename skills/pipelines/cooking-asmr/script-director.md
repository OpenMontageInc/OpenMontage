# Script Director — Cooking ASMR Pipeline

## When To Use

You have an approved `brief` with `dish_name`, `text_overlay_mode` (`vi` | `en` | `none`), `9:16` visual style, and `bgm_mood`. Your job is to write a culinary beat script for a 30–60 second ASMR cooking reel.

**HARD RULE: NO VOICEOVER / NO TTS.** Never write spoken narration, dialogue, or TTS cues. This pipeline has zero voice generation.

## Prerequisites

| Layer | Resource | Purpose |
|-------|----------|---------|
| Schema | `schemas/artifacts/script.schema.json` | Validate `script` artifact |
| Prior Artifact | `state.artifacts["idea"]["brief"]` | Approved dish, `text_overlay_mode`, and `bgm_mood` |

## Process

### 1. Enforce Zero-Voiceover / Zero-TTS Structure

- Do **NOT** generate or plan any TTS audio, voiceover lines, or speaker tracks.
- Every beat is expressed through:
  1. **Visual action beat** (what the hands, knife, pan, steam, or sauce are doing)
  2. **Sensory ASMR sound intent** (chop, sizzle, boil, pour, plate)
  3. **Short on-screen text metadata** (`step_label` and `ingredients`)

### 2. Lock Exact Ingredients & Quantities

Compile the complete recipe ingredient list with accurate measurements (grams, ml, tbsp, tsp, pieces) in `script.metadata.ingredients`:
- Use the language matching `text_overlay_mode` (`vi` -> Vietnamese culinary terms, e.g. `"200g thịt bò"`, `"1 muỗng canh bơ lạt"`; `en` -> English terms, e.g. `"200g ribeye steak"`, `"1 tbsp unsalted butter"`).
- Even when `text_overlay_mode == "none"`, still populate `script.metadata.ingredients` accurately so Phase 2 `metadata.json` (`youtube-agent-skills`) has complete recipe metadata!

### 3. Write Step Beats (`script.sections[]` vs `script.metadata.beats`)

Structure 6–12 tight culinary beats covering:
1. **Hook / Hero Prep** (0–5s): Immediate sensory hook (crisp chop, hot pan sizzle, or glossy pour).
2. **Prep & Seasoning** (5–20s): Ingredient prep, marination, or sauce whisking.
3. **Heat & Transformation** (20–42s): Searing, tossing, simmering, caramelizing, cheese melt.
4. **Plating & Money Shot** (42–60s): Garnish, cross-section cut, steam rise, fork/chopstick lift.

Because `schemas/artifacts/script.schema.json` sets `additionalProperties: false` on `script.sections[]` items:
- **`script.sections[]`**: Keep ONLY standard OpenMontage schema keys (`id`, `label`, `text`, `start_seconds`, `end_seconds`), where `text` describes the silent visual/ASMR action (never spoken narration).
- **`script.metadata.beats`**: Store the cooking-specific beat objects here (alongside `script.metadata.ingredients`). For each beat in `script.metadata.beats`, populate:
  - `id`: Matching section ID (e.g. `"beat_01"`)
  - `visual_beat`: Concrete physical action & texture focus
  - `step_label`: Short, punchy label (max 3–5 words, e.g. `"Áp chảo lửa lớn"` or `"Sear on high heat"`). **Set `step_label: ""` when `text_overlay_mode == "none"`.**
  - `ingredients`: Short list of ingredient callouts introduced in that beat (max 2–3 items per beat, with exact quantities). **Set `ingredients: []` for on-screen overlay when `text_overlay_mode == "none"`.**
  - `sfx_intent`: Primary kitchen sound (`chop`, `sizzle`, `boil`, `pour`, `plate`).

### 4. Quality Gate

- Zero TTS / voiceover / narration lines anywhere in `script`.
- Full `ingredients` list with exact quantities recorded in `script.metadata.ingredients`.
- Per-beat `step_label` and `ingredients` obey `text_overlay_mode` (`vi` / `en` / empty for `none`).
- Beat count and estimated runtime fit `30–60s` (`6–12` beats, no single beat > `10s`).

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). After self-review passes, write the checkpoint with `status="awaiting_human"`, present the script & ingredient table to the user, and **END YOUR TURN**. Do not start `scene_plan` until approved.
