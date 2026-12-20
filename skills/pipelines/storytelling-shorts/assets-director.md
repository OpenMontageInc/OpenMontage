# Assets Director — Storytelling Shorts Pipeline

## When To Use

You have an approved `scene_plan` with `10–16` TTS-aligned scenes. Build all visual assets according to the locked `visual_mode` (`cartoon-3d` or `hybrid-2d`).

## Mode A: `cartoon-3d` (Default)

No `muse2api` calls are required for scenes. Author and validate deterministic scene specs:

1. **Read `skills/cartoon-3d/SKILL.md`** for style cards (`DioramaShort`, `PaintedShort`, `CourtPBRShort`), Shorts safe-zone (`x in [0.04, 0.84]`, `y in [0.08, 0.75]`), camera recipes, and `character_bible` fields.
2. **Build `C3DSceneSpec` JSON** for each of the `10–16` scenes (`projects/<project>/scenes/scene_XX.json`), matching each scene's `durationInFrames = round(duration_sec * 30)` and `fps = 30`.
3. Validate every `C3DSceneSpec` against `C3DSceneSpecSchema` (`cartoon3d-composer/src/lib/schema.ts`) before completing the stage.

## Mode B: `hybrid-2d`

1. **Pre-flight `muse2api`:** Verify `muse2api` (`http://127.0.0.1:18610`) is ready before generating. Keep generation concurrency `<= 2`.
2. **English-Only Prompt Rule (STRICT):** 100% of prompts passed to `muse2api_image` and `muse2api_video` MUST be written in English.
3. **Character Sheet First:** Generate a `9:16` or `1:1` **Character Sheet** (`projects/<project>/assets/character_sheet.png`) using `muse2api_image` to lock character identity across all scenes:

```python
muse2api_image.execute({
    "prompt": "Character turnaround sheet, consistent style, front and 3/4 view, clean neutral background, ...",
    "output_path": "projects/<project>/assets/character_sheet.png",
    "aspect_ratio": "9:16",
})
```

4. **Generate Scene Stills / Clips (`<= 2` concurrent):** Pass `reference_image_path` to `muse2api_image` / `muse2api_video` for character consistency:

```python
muse2api_video.execute({
    "prompt": "9:16 vertical cinematic scene in English, character from reference...",
    "output_path": "projects/<project>/assets/scene_01.mp4",
    "duration_seconds": 5,
    "aspect_ratio": "9:16",
    "reference_image_path": "projects/<project>/assets/character_sheet.png",
})
```

## Quality Gate

- `cartoon-3d`: all `10–16` `C3DSceneSpec` JSON files exist and pass schema validation.
- `hybrid-2d`: Character Sheet + all scene images/clips exist on disk, generated with `<= 2` concurrency and 100% English prompts.

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). Write the `asset_manifest` checkpoint with `status="awaiting_human"`, present the asset summary / preview to the user, and **END YOUR TURN**.
