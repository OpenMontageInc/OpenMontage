---
name: montage-dz-darja-ads
description: Produce short-form TikTok product ads in Algerian Darja (DZ) from product photos — Darja script linting, a fixed cloned narrator voice, 1080x1920 designed Arabic frames, a measured quality gate, Algerian peak-hour scheduling and TikTok publishing. Use when the request is an Algerian/Arabic-dialect product ad, an إعلان بالدارجة, or a daily DZ ad cadence.
---

# Montage DZ — Algerian Darja product ads

Pipeline manifest: `pipeline_defs/dz-product-ads.yaml`
Stage skills: `skills/pipelines/dz-product-ads/*-director.md`
Code: `montage_dz/` · Operating manual: `docs/PLAYBOOK-DZ.md` · Keys: `docs/API-KEYS.md`

## What this skill is for

A seller hands over product photos and facts; the studio returns vertical
(~2-minute) ads in **Algerian Darja**, narrated by one licensed cloned voice,
each one visually different from the last, gated by measured QA, then scheduled
into Algerian peak hours and published (or queued) on TikTok.

## Hard rules

1. **Darja, never MSA.** `montage_dz.darja.lint_script()` must report zero MSA
   lines. Any marker lowers the score to ≤0.42 and the QA gate blocks the video.
2. **One voice.** Always the registered profile (`dz-narrator-v1` by default).
   Never vary the narrator for variety, and never ship a placeholder voice.
3. **Facts only.** Prices, guarantees, percentages and superlatives must exist in
   `product.json`. `creative.check_claims()` and the QA `claims` judge enforce it.
4. **Short shots.** ≤4.2s (≤2.8s in the first 10s), ≥3 visual changes in the first
   10 seconds, nothing adjacent that looks identical.
5. **Gate before publish.** `quality.gate_passed()` false → fix or drop.

## Commands

```bash
python -m montage_dz doctor                        # environment + readiness
python -m montage_dz init                          # first-time studio folders
python -m montage_dz new-product <slug> --name ""  # scaffold product folder
python -m montage_dz plan <slug> --variants 5      # plans only
python -m montage_dz produce <slug> --variants 3   # plan → voice → render → QA → schedule
python -m montage_dz daily --per-product 3         # CI entry point
python -m montage_dz qa <video> --plan plans.json  # re-run the judge
python -m montage_dz schedule --count 3            # peak-hour plan
python -m montage_dz voice-register --ref a.wav b.wav --speaker "" --rights ""
python -m montage_dz research <ad.mp4>             # teardown a real ad
```

## Tool adapters

| Tool | Purpose |
|---|---|
| `dz_intake` | Validate a product folder, photos, facts and brand kit |
| `dz_creative_plan` | Plan N variants (archetype × hook × palette, Darja + claims) |
| `dz_voice_narrate` | Narrate with the registered Darja profile, beat-aligned |
| `dz_render` | Render a variant to 1080x1920 MP4 + SRT + contact sheet |
| `dz_quality_gate` | Measured QA: technical, loudness, hook, pacing, Darja, claims, variety, safe zone |
| `dz_schedule` | Algerian peak-hour slots (21:00 / 19:00 / 17:00, Fri/Sat weighted) |
| `dz_publish` | TikTok post, inbox draft, or complete queue package |
| `dz_ad_research` | Teardown a reference ad into numbers |

## Reporting to the user

Always report, per variant: QA verdict + score, duration, shot count, longest
shot, publish status (published / draft / queued **with the reason**), and the
artifact folder. Never claim a post went public when it was queued.
