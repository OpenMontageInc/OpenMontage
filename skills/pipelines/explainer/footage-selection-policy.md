# Footage Selection & Editorial Gates (Explainer / Corporate-Falls)

Additive policy skill for script-aware stock footage selection, blocking safety
checks, hash de-duplication, hybrid visual modes, and pacing limits. All checks
are local and free: no paid API is required. The implementation lives in
`lib/footage_selection.py`, `lib/footage_safety.py`, `lib/footage_dedup.py`,
`lib/footage_execution.py`, `lib/editorial_gates.py` and the
`editorial_gate` tool.

Research basis: `docs/research/footage-selection-automation.md` and the
proposals in `docs/research/footage-selection-proposals.md`.

## 1. Proposal stage (mandatory fields)

Every `proposal_packet` for corporate-falls / explainer that uses stock or
script-driven visuals MUST contain:

```json
{
  "central_question": "Один центральный вопрос, на который отвечает видео?",
  "metadata": {
    "hook_15s": {
      "beat_0_5": "Конкретный факт/кадр/противоречие в первые 0–5 секунд.",
      "beat_5_15": "Ставка и главный вопрос в 5–15 секунд.",
      "source_claim_id": "id утверждения из research_brief/ledger"
    }
  }
}
```

- `central_question` is a non-empty string (not a placeholder).
- `hook_15s` is an object with `beat_0_5`, `beat_5_15`, `source_claim_id`.
  Forbidden phrases: «в этом видео», «давайте разберёмся», «здравствуйте»,
  «in this video», «hey guys», «let me explain», «welcome back».
- `hook_15s` lives in `metadata` so it remains valid against the existing
  `proposal_packet` JSON schema (which has `additionalProperties: false`
  inside `concept_options`). `metadata` is already a free-form object in that
  schema.
- Before writing the proposal checkpoint, run:

```python
editorial_gate.execute({"operation": "validate_proposal", "proposal_packet": packet})
```

A failure returns `success=False` with `PROPOSAL_GATE_FAILED: ...`; do not
checkpoint an incomplete proposal.

## 2. Scene plan stage (visual_beat, hybrid visual_mode, pacing)

`scene_plan.metadata` MUST contain:

```json
{
  "visual_modes": {
    "scene-01": "generated_2d",
    "scene-02": "real_stock"
  },
  "visual_beats": {
    "scene-02": {
      "subject": "пустой офис ночью",
      "action": "выключенный свет",
      "setting": "стеклянный коридор",
      "must_show": ["пустые столы", "тёмные окна"],
      "must_avoid": ["люди", "логотипы", "водяные знаки"],
      "query_variants": ["empty office night", "abandoned cubicles"],
      "negative_query": "people, logo, watermark",
      "locale": "",
      "script_line_ids": ["s03"]
    }
  }
}
```

Allowed `visual_modes`: `real_stock`, `real_archive`, `generated_2d`,
`generated_ai`, `text_card`.

Hybrid policy rules:
- `real_stock` / `real_archive` — only for verified real places/objects/events
  with clean rights and a passed safety gate; use `visual_beat` + query
  variants for stock search.
- `generated_2d` — default for corporate-falls: charts, timelines, diagrams,
  abstract metaphors, original 2D graphics.
- `generated_ai` — only for metaphors/abstract visuals or places with no real
  footage; never for real people, logos, or fake documentary events. Requires
  `metadata.ai_disclosure` (`true` or `{scene_id: true}`).
- `text_card` — native typography for exact text/numbers/quotes.
- If real footage fails the safety/relevance gate: use another clean candidate
  or fall back to 2D/text_card (for `generated_ai` require disclosure). Never
  silently substitute an unverified clip.

Pacing limits:
- b-roll/archive (`type: broll`, `real_stock`, `real_archive`, `archival`)
  segment hold: **2.5–6.0 s**;
- no scene shorter than **1.0 s** unless listed in `metadata.dramatic_flashes`;
- focus changes not more than **6 s** apart (stored in `metadata.focus_changes`,
  offsets in seconds from scene start); for scenes longer than 6 s add offsets;
- run before the scene_plan checkpoint:

```python
editorial_gate.execute({"operation": "validate_scene_plan", "scene_plan": plan})
```

## 3. Asset stage (selectors, safety gate, dedup)

Always call `image_selector` / `video_selector` (do not call concrete stock
providers such as `pexels_image` directly). Pass:
- `visual_beat` (and/or `query_variants`) so the selector tries the script-aware
  queries in order;
- `must_avoid` terms as a relevance guard;
- `dedup_registry_path` — one shared path per project, normally
  `projects/<id>/artifacts/.footage_dedup_registry.json`;
- `safety_review` for every stock/archive asset **after** reviewing extracted
  frames/contact sheet:

```json
{
  "reviewed_by": "agent:asset-director / human",
  "reviewed_at": "2026-12-18T12:00:00Z",
  "method": "contact_sheet_review",
  "contains_identifiable_people": false,
  "contains_logos_or_trademarks": false,
  "contains_watermark_or_foreign_text": false
}
```

Alternatively place the same JSON in a sidecar `<asset>.safety.json`.

Blocking behavior (no warnings, no silent replacement):
- safety gate checks metadata flags, query/tags/alt text for banned
  people/logo/watermark/text terms, optional local detectors, and requires a
  valid `safety_review` attestation; without it the gate fails closed with
  `FOOTAGE_SAFETY_UNVERIFIED`;
- a positive finding fails with `FOOTAGE_SAFETY_BLOCKED: ...`, the offending
  downloaded file is removed and the selector returns `success=False`;
- a duplicate hash/near-duplicate fails with `FOOTAGE_DUPLICATE_BLOCKED: ...`
  and the duplicate file is removed; do not retry with another query as a
  silent substitute for a blocked clip; report the error to the EP/human.

Before the assets checkpoint run:

```python
editorial_gate.execute({
    "operation": "validate_asset_manifest",
    "asset_manifest": manifest,
    "project_dir": "projects/<id>",
})
```

and, for a single asset:

```python
editorial_gate.execute({"operation": "check_footage", "asset_path": "...", "metadata": {...}, "safety_review": {...}})
```

## 4. Edit stage

- Keep existing `scripts/visual_diversity_check.py` gate (≥4 visual types, no
  type >40%, ≤8 s without focus change, ≤2 identical transitions in a row).
- Additionally enforce b-roll/archive cuts 2.5–6.0 s, no sub-1 s flashes unless
  justified, and focus changes ≤6 s apart; validate with
  `editorial_gate.validate_scene_plan` before editing.
