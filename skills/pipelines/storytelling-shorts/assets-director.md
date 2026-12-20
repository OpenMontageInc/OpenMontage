# Assets Director — Storytelling Shorts Pipeline

## When To Use

You have an approved `scene_plan` with `10–16` TTS-aligned scenes. Build all visual assets according to the locked `visual_mode` (`cartoon-3d` or `hybrid-2d`).

## Mode A: `cartoon-3d` (Default)

No `muse2api` calls are required for scenes. Author and validate the unified `story_spec.json` (`StoryShort3D` / `C3DStorySpecSchema`):

1. **Read `skills/cartoon-3d/SKILL.md`** plus `bible/{characters,camera,environment,style}.md`, `presets/*.json`, and **`cartoon3d-composer/src/engine/library/catalog.json`** (Lookup-First: reuse existing `.glb` or procedural `assetId`s via `shots[].props[]` before building new library builders; any drop-in `.glb` in `cartoon3d-composer/public/assets/glb/` must be `<= 3 MB` and `<= 30,000` triangles).
2. **Build `story_spec.json`** (`projects/<project>/story_spec.json`) mapping all `10–16` aligned beats into non-overlapping `shots[]` (with `props[]` where needed), `cast`, `vfxEvents`, and full-video `captions.words` from `word_timestamps.json`.
3. **Render & Inspect Still Contact Sheet (`story_still_sheet`):** Run `cartoon3d_renderer` (`mode="story_still_sheet"`) to generate per-shot mid-frames + `contact_sheet.png` and verify against `skills/cartoon-3d/presets/REVIEW_RUBRIC.md` before full video render.
(Legacy per-scene `C3DSceneSpec` JSONs remain supported for single-scene workflows.)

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

- `cartoon-3d`: unified `story_spec.json` (`C3DStorySpec`) passes Tier 1 static QA (`catalog.json` `assetId` + `.glb` budget validation), and `story_still_sheet` `contact_sheet.png` passes `REVIEW_RUBRIC.md` visual inspection.
- `hybrid-2d`: Character Sheet + all scene images/clips exist on disk, generated with `<= 2` concurrency and 100% English prompts.

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). Write the `asset_manifest` checkpoint with `status="awaiting_human"`, present the asset summary / preview to the user, and **END YOUR TURN**.
