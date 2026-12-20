# YouTube Packaging — Shared 2-Phase Publish Skill

## When To Use

Use this skill during the `publish` stage of `cooking-asmr` or `storytelling-shorts`, or when invoked standalone from `output/<project>/metadata.json` to package a finished video for YouTube / YouTube Shorts.

## Core Rules (Non-Negotiable)

1. **Strict 2-Phase Gate:** NEVER call `muse2api_image` in Phase 1. Phase 1 outputs text metadata + Thumbnail Brief and stops at `awaiting_human` until the user approves.
2. **English-Only Image Prompts:** 100% of prompts sent to `muse2api_image` MUST be in English (`no text, no typography, no watermark`) with a clean high-contrast negative-space zone for the overlay.
3. **Vietnamese/Target-Language Text Package:** Titles, description, hashtags, tags, `publish_package.md`, and `thumbnail_text` use the video's language (Vietnamese by default for VI projects).
4. **Zero-Cost Accounting:** Record `cost_log` with `cost_usd: 0.0` for `muse2api_image` calls.

## Prerequisites

| Layer | Resource | Purpose |
|-------|----------|---------|
| Schema | `schemas/artifacts/video_metadata.schema.json` | Input metadata (`title_candidates`, `scenes`, `duration_sec`, `aspect_ratio`, `language`, optional `dish_name`/`ingredients`/`hook`/`summary`) |
| Schema | `schemas/artifacts/publish_log.schema.json` | Output checkpoint artifact (`publish_log`) |
| Tool | `title_scorer` (`tools/analysis/title_scorer.py`) | Deterministic title & `thumbnail_text` scoring |
| Tool | `muse2api_image` (`tools/graphics/muse2api_image.py`) | Clean background generation (`thumbnail_bg.png`, Phase 2 only) |
| Tool | `thumbnail_compositor` (`tools/graphics/thumbnail_compositor.py`) | Vietnamese/English text overlay (`thumbnail.png`, Phase 2 only) |

---

## Phase 1 — Text Package & Human Approval Gate (ZERO `muse2api_image` calls)

1. **Load Metadata:**
   - Pipeline mode: read `video_metadata` from `state.artifacts["review"]["video_metadata"]` (and fallback to `output/<project>/metadata.json`).
   - Standalone mode: read `output/<project>/metadata.json` directly and validate against `schemas/artifacts/video_metadata.schema.json`.

2. **Generate 10 Titles & Score with `title_scorer`:**
   - Draft 10 hook-led, search-friendly candidate titles (expanding on `video_metadata.title_candidates`) paired with a `<= 3`-word `thumbnail_text` hook.
   - Run `title_scorer` in batch:
     ```python
     title_scorer.execute({
         "titles": candidate_titles_10,
         "thumbnail_text": proposed_thumbnail_text,
         "language": video_metadata["language"],
     })
     ```
   - Rank candidates and present the **Top 3** to the user with score, character count, 40-char mobile preview, `issues`, and `warnings`.

3. **Draft Description (`120`-char Lead Rule):**
   - The **first `<= 120` characters** of the description MUST front-load the primary search keywords and core value proposition before any detailed recipe steps, story summary, or ingredient list.
   - Keep `hashtags` (`<= 3` items, e.g. `["#cooking", "#asmr", "#shorts"]`) at the very end of the description.
   - Keep `tags` as a **separate** YouTube Studio Tags list whose combined character length is `<= 500` characters.

4. **Verify 3 Target Search Queries:**
   - List 3 realistic YouTube search queries viewers would type to find this video.
   - Confirm each query's core keywords appear naturally in the recommended title and within the first `120` characters of the description.

5. **Draft Thumbnail Brief & `thumbnail_text`:**
   - Aspect ratio: **`9:16` default** for YouTube Shorts cover (`1080x1920`); **`16:9` optional** (`1280x720`) only if the user requests a landscape thumbnail.
   - `thumbnail_text`: **`<= 3` words** in Vietnamese (or video language) that complement the title without duplicating it verbatim.
   - Describe the visual composition, lighting, focal subject, and clean negative-space zone in a Thumbnail Brief for user review.

6. **Write `awaiting_human` Checkpoint & Ask Gate Question:**
   - Write `publish` checkpoint with `status="awaiting_human"` and `publish_log` (`entries[0].status = "pending_review"`).
   - Present the Top 3 titles, description (highlighting the `<= 120`-char lead), `<= 3` hashtags, `<= 500`-char tags, 3 search queries, Thumbnail Brief, and `thumbnail_text` (`<= 3` words).
   - End your turn by asking: **"ship it, or change it?"**
   - **On any title change or selection:** re-log `decision_log` entry `("title_selection", "YouTube title")` with `selected_title`, `rejected_alternatives`, and `rationale`.

---

## Phase 2 — Thumbnail Generation & Export (ONLY after Phase 1 approval)

Do NOT enter Phase 2 until the user explicitly approves Phase 1 (e.g., "ship it" or approved edits).

1. **Translate Approved Thumbnail Brief to 100% English Prompt:**
   - Write an English-only prompt for `muse2api_image` describing the approved visual, framing, lighting, and a clean unobstructed zone for text overlay.
   - Explicitly include `no text, no typography, no watermark, clean background area for overlay`.

2. **Generate Clean Background (`thumbnail_bg.png`):**
   ```python
   muse2api_image.execute({
       "prompt": english_thumbnail_prompt,
       "output_path": f"output/{project_id}/thumbnail_bg.png",
       "aspect_ratio": approved_aspect_ratio,  # "9:16" default or "16:9" optional
   })
   ```
   - Record `cost_log` entry with `cost_usd: 0.0`.

3. **Composite Overlay Text (`thumbnail.png`):**
   ```python
   thumbnail_compositor.execute({
       "bg_image_path": f"output/{project_id}/thumbnail_bg.png",
       "thumbnail_text": approved_thumbnail_text,
       "output_path": f"output/{project_id}/thumbnail.png",
       "aspect_ratio": approved_aspect_ratio,  # "9:16" or "16:9"
   })
   ```
   - Inspect `output/<project>/thumbnail.png` visually to verify crisp diacritics, contrast, and safe-zone placement.

4. **Write Final Publish Package & Complete Checkpoint:**
   - Write `output/<project>/publish_package.json` and `output/<project>/publish_package.md` (UTF-8, `encoding="utf-8"`) containing the approved title, description, hashtags (`<= 3`), tags (`<= 500` chars), 3 target search queries, `thumbnail_text`, `thumbnail_bg.png`, and `thumbnail.png`.
   - Complete the `publish` checkpoint with `publish_log` (`entries[0].status = "exported"`, `export_path = f"output/{project_id}/publish_package.json"`), `status="completed"`, and `human_approved=True`.
