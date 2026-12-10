# Executive Producer — Algerian Darja Product Ads (Montage DZ)

## When to use

The user wants short-form product ads in **Algerian Darja** for a **TikTok-first,
Algeria-only audience**, built from product photos — typically 3 videos a day on
the same product, each one visually different, published at Algerian peak hours.

Pipeline: `pipeline_defs/dz-product-ads.yaml` · Code: `montage_dz/` · Playbook:
`docs/PLAYBOOK-DZ.md`.

## The five non-negotiables

1. **Darja, not MSA.** If a line could be read by a news anchor, it is wrong.
   Run `montage_dz.darja.to_darja()` on every line and let the QA gate re-check.
2. **One voice, forever.** Every video uses the registered `dz-narrator-v1`
   profile. Never pick a different TTS voice "for variety" — variety comes from
   the script, pacing, palette and edit, never from the narrator.
3. **Facts or silence.** Any price, guarantee, lifespan or demand claim must be
   in `product.json`. The claim judge blocks the rest.
4. **Cut before the scroll.** No shot longer than 4.5s, ≥3 visual changes in the
   first 10 seconds, hook finished inside 4 seconds.
5. **Ship through the gate.** `dz_quality_gate` is the judge. A blocked video is
   fixed or dropped; it is never published "because the schedule is due".

## Cumulative state

```
EP_STATE:
  pipeline: dz-product-ads
  product_slug:
  variants_requested: 3            # daily cadence
  target_seconds: 120
  voice_profile: dz-narrator-v1
  publish_mode: auto               # direct | draft | queue
  artifacts:
    ad_teardowns: null             # optional research input
    product_brief: null
    variant_plans: null
    shot_lists: null
    asset_manifest: null
    edit_decisions: null
    render_report: null
    qa_verdict: null
    publish_log: null
```

## Run order (and the one command that does it)

```
python -m montage_dz doctor                       # fail fast on missing pieces
python -m montage_dz produce <slug> --variants 3  # intake → publish
python -m montage_dz daily                        # newest product, 3 videos
```

The studio is deterministic: same seed → same plans; different seed → different
videos. For "same product, completely different look", keep the seed free so each
day draws a new archetype/hook/palette combination, and verify
`unique_signatures: true` in `campaign_plan.json`.

## Decision rules

| Situation | Decision |
|---|---|
| No voice profile registered | Stop. Report "voice not ready" — do **not** render with a placeholder voice for production |
| No `ELEVENLABS_API_KEY` | Queue everything; still complete the visual pass |
| QA verdict `block` | Fix the named finding; re-run the affected variant only |
| QA verdict `review` | Publish allowed, but surface warnings to the human in the run summary |
| TikTok unaudited | Expect `draft` mode; tell the user the audit is what unlocks public direct posts |
| Product has no price | Price beats use the offer text only; never invent a number |
| Photos are 1 only | `photos_for_beats` reuses one image; keep montage motion, avoid 3+ consecutive identical shots |
| Same product, new day | New seed; require 3 distinct hooks in the set |

## Hand-off contract

Hand `publish_log` plus the **contact sheet** per video to the human. The contact
sheet is the fastest way to see a 2-minute ad: if the sheet looks repetitive, the
video is repetitive.

## Failure modes to watch

- **MSA creep** from an LLM rewrite — always re-lint after any model-assisted edit.
- **Nine-second shots** — the QA gate blocks them, but plan them out earlier.
- **Light palettes with white type** — `_type_colors()` handles it; never hardcode white.
- **A voice that "sounds AI"** — check the reference audio, not the model settings.
