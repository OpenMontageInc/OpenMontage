# Publish Director — Storytelling Shorts Pipeline

## When To Use

You have `render_report`, `final_review`, and `video_metadata` (`output/<project>/metadata.json`). This is a human-gated stage (`human_approval_default: true`).

## Process

Follow `skills/core/youtube-packaging.md` verbatim for the 2-phase YouTube packaging workflow:

1. **Phase 1 (Text Package + Approval Gate):**
   - Load `video_metadata` (`hook_text`, `duration_sec`, `scenes`, `title_candidates`, `visual_mode`).
   - Run `title_scorer` on 10 Vietnamese storytelling Shorts title candidates, present Top 3, and log `title_selection` in `decision_log`:

```python
title_scorer.execute({
    "titles": [
        "Title candidate 1 in Vietnamese",
        "Title candidate 2 in Vietnamese",
    ],
    "thumbnail_text": "3 TỪ HOOK",
    "language": "vi",
})
```

   - Front-load the story hook and primary search keywords in the first `<= 120` chars of the description.
   - Separate `hashtags` (`<= 3`, e.g. `#storytelling #shorts #vietnam`) from YouTube Studio `tags` (`<= 500` chars total).
   - Propose a `9:16` Shorts Thumbnail Brief + `<= 3`-word `thumbnail_text`.
   - Write `publish` checkpoint (`status="awaiting_human"`, `publish_log`) and ask *"ship it, or change it?"*. Do NOT call `muse2api_image` before Phase 1 approval.

2. **Phase 2 (Thumbnail Render & Export — ONLY after approval):**
   - Translate the approved Thumbnail Brief to 100% English and call `muse2api_image` -> `output/<project>/thumbnail_bg.png` (`cost_usd: 0.0`).
   - Call `thumbnail_compositor` -> `output/<project>/thumbnail.png`:

```python
thumbnail_compositor.execute({
    "bg_image_path": "output/<project>/thumbnail_bg.png",
    "thumbnail_text": "3 TỪ HOOK",
    "output_path": "output/<project>/thumbnail.png",
    "aspect_ratio": "9:16",
})
```

   - Write `output/<project>/publish_package.json` & `publish_package.md` (UTF-8) and complete the `publish` checkpoint (`publish_log`, `status="completed"`, `human_approved=True`).
