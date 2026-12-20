# Publish Director — Cooking ASMR Pipeline

## When To Use

You have `render_report`, `final_review`, and `video_metadata` (`output/<project>/metadata.json`). This is a human-gated stage (`human_approval_default: true`).

## Process

Follow `skills/core/youtube-packaging.md` verbatim for the 2-phase YouTube packaging workflow:

1. **Phase 1 (Text Package + Approval Gate):**
   - Load `video_metadata` (`dish_name`, `ingredients`, `text_overlay_mode`, `duration_sec`, `scenes`, `title_candidates`).
   - Run `title_scorer` on 10 cooking/ASMR title candidates and present Top 3.
   - Front-load dish name, key cooking method/ASMR hook, and primary search keywords in the first `<= 120` chars of the description before listing exact `ingredients` with quantities.
   - Separate `hashtags` (`<= 3`, e.g. `#cooking #asmr #shorts`) from YouTube Studio `tags` (`<= 500` chars total).
   - Propose a `9:16` Shorts Thumbnail Brief highlighting the hero dish texture (golden sear, glossy glaze, steam/crunch) + `<= 3`-word `thumbnail_text`.
   - Write `publish` checkpoint (`status="awaiting_human"`, `publish_log`) and ask *"ship it, or change it?"*.

2. **Phase 2 (Thumbnail Render & Export — ONLY after approval):**
   - Translate the approved Thumbnail Brief to 100% English and call `muse2api_image` -> `output/<project>/thumbnail_bg.png` (`cost_usd: 0.0`).
   - Call `thumbnail_compositor` -> `output/<project>/thumbnail.png`.
   - Write `output/<project>/publish_package.json` & `publish_package.md` and complete the `publish` checkpoint (`publish_log`, `status="completed"`, `human_approved=True`).
