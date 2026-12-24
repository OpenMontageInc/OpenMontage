# Skill Changelog: Field-Evidence Changes

Changes to agent instructions (skills, `AGENT_GUIDE.md`) that come from production evidence rather than design. Each entry says what changed, the evidence, and the root-cause class:

- **S**: instruction gap;
- **I**: tool or infrastructure defect;
- **E**: executor decision;
- **M**: model limitation.

Project-specific details stay in the project's own retrospective; this file keeps only what generalizes.

## 2026-12-19: `kling_video` aligned with the live fal schema

**Source.** The four `kling_video` defects listed under "Found but not changed here" in the 2026-12-18 entry. Each Kling route was checked against fal's live OpenAPI (`https://fal.ai/api/openapi/queue/openapi.json?endpoint_id=<endpoint>`) before the change.

| # | Change | Files | Evidence | Class |
|---|---|---|---|---|
| 1 | v3 image-to-video sends the start frame as `start_image_url`; v2.1 variants keep `image_url`, as their schemas still require | `tools/video/kling_video.py` | v3 i2v schema requires `start_image_url` and has no `image_url` | I |
| 2 | New `generate_audio` input, default `false`, always sent explicitly on v3; rejected on v2.1, which has no audio | `tools/video/kling_video.py` | fal defaults `generate_audio` to `true` and bills audio-on clips about 1.5× higher | I |
| 3 | Durations follow each variant's schema: `"3"`–`"15"` on v3, `"5"`/`"10"` on v2.1; unsupported values are rejected before submission | `tools/video/kling_video.py` | v3 schema enum is 3–15; v2.1 is 5/10 | I |
| 4 | `estimate_cost` uses per-second prices per variant and audio setting: v3 standard $0.084/s off, $0.126/s on (5 s ≈ $0.42 off) | `tools/video/kling_video.py` | Billed $0.084/s in production, against $0.10 per 5 s estimated | I |
| 5 | Added v3 pro ($0.112/s audio off, $0.168/s on; same fields and durations as v3 standard) | `tools/video/kling_video.py` | v3 pro schema and model page, checked 2026-12-19 | — |
| 6 | Also fixed from the same schema check: `aspect_ratio` is sent only to text-to-video (image-to-video schemas lack it); text-to-video on v2.1 pro/standard is rejected because fal has no such endpoint (404); image-to-video without an image is rejected | `tools/video/kling_video.py` | Live schemas; 404 on both missing endpoints | I |
| 7 | Contract tests check payload field names, required fields, duration enums, audio defaults and costs against a snapshot of fal's input schemas | `tests/contracts/test_kling_fal_video.py`, `tests/fixtures/fal_kling_video_input_schemas.json` (new) | — | — |

**Prices are a dated table, not fetched.** fal's `/v1/models/pricing` API returns one flat `unit_price` per endpoint: $0.14/s for both v3 standard and v3 pro, which cannot express the audio split and matches no published tier. Its v2.1 prices agree with the model pages. The table therefore comes from each model page's pricing note; re-check both sources and the schema snapshot when refreshing.

## 2026-12-18: Character-driven generative series (retrospective)

**Source production.** A 5-episode messenger series (≈ 100 s total) with two recurring stylized 3D characters and dialogue. The production path was keyframes, then i2v and avatar models, then atelier Remotion composition, then messenger delivery. It took about 5 hours across 2 agent sessions:

| Item | Count / cost |
|---|---|
| keyframes | 27 |
| i2v takes | 20, 55% used in the final cut |
| avatar takes | 11, all used |
| lip-sync trials | 5 |
| spend | ≈ $15 |
| avoidable spend | ≈ 34%, 84% of it from one late capability decision |

An independent multimodal reviewer found 4 high-severity defects the executing agent's self-review had missed.

| # | Change | Files | Evidence | Class |
|---|---|---|---|---|
| 1 | **New skill: character shot production.** Speech plan per shot (speaker, on screen, mouth visible, method `avatar` / `i2v_mouth_hidden` / `offscreen` / `composite`); reference chain (character sheets plus an approved keyframe of the same set); keyframe rules (no crop-shape words in prompts, numeric title headroom, crop before i2v); avatar audio prep (tempo plus pad to beat); multi-speaker time windows in i2v prompts; immutable takes with sidecars; per-take QA on dense contact sheets; repair-in-edit ladder; bake-off model selection | `skills/creative/character-shot-production.md` (new) | Speech shots generated with i2v were regenerated with an avatar model after lip-sync turned out to be available (≈ 1/3 of the budget). 25 keyframes needed no identity regeneration with the reference chain. A crop-shape word in a prompt produced a masked image. Missing numeric headroom caused 2 regenerations. 4+ retakes were avoided by in/out offsets, composites and retiming | S, M |
| 2 | **New meta skill: delivery QA.** A delivery profile written at the brief. Eleven automated checks with commands: color tags, program and per-line loudness, TTS tails, first frame, masks, captions = speech, stem regression, overlay timing, budget. An independent multimodal reviewer with a provenance table and structured, triaged findings | `skills/meta/delivery-qa.md` (new) | The reviewer found a TTS tail, LRA 11 LU, a black first frame (the messenger thumbnail), bt470bg tags, hands cut by the round mask, and i2v degradation between sampled frames. Fixing them meant re-rendering all episodes. Without a provenance table the same reviewer misattributed a defect to the wrong model | S, I |
| 3 | Stylized lip-sync section made generic. The ref-video avatar mode is now recorded as **rejected by the provider** for stylized characters (it was listed as "untested"). Added avatar audio prep and "decide early" | `skills/creative/lip-sync-usage.md` | Identity-verification rejection observed. A ranking by correlation metric was wrong; the human eye picked the avatar model | S, M |
| 4 | Animation proposal: an avatar/lip-sync preflight row; **search hosted catalogs before "0 of N"**; character productions route to the new skill; delivery profile at the proposal; character voice pace changes durations | `skills/pipelines/animation/proposal-director.md` | The registry showed lip-sync 0/5 while three endpoints were reachable through a configured key. Clip durations were wrong twice (14 s → 20–22 s) because they were set before voice casting | S, I |
| 5 | Animation assets: bake-off model selection; recurring-character summary; keep the manifest in sync in the same turn; mix recipe as a script from the first preview; check TTS beyond STT | `skills/pipelines/animation/asset-director.md` | Sequential one-by-one model trials. The manifest lagged the disk by 3 episodes after a context reset. A TTS tail was invisible to STT | S, E |
| 6 | Animation compose: a mandatory **delivery QA** step (8b); recipes as project scripts; pitfalls for mixed time bases, fade from black, integrated-only loudness, color defaults | `skills/pipelines/animation/compose-director.md` | An overlay never fired because scene-local frames were compared with clip seconds. The other items are the same evidence as #2 | S |
| 7 | Capability extension: a **Hosted-Model Gaps** protocol. Search the catalog, read the live schema, price from the provider and reconcile billed units, persisted scripts (no inline heredocs), job record before fetch, log `capability_extension`, promote what generalizes | `skills/meta/capability-extension.md` | A stale i2v wrapper sent the start frame to the wrong field, left paid audio on, allowed only 5/10 s and under-estimated cost about 4×. Generation code for 3 of 5 episodes existed only as inline heredocs in a chat log | S, I, E |
| 8 | Checkpoint protocol: **Step 7b, resuming after context loss**. Reconcile artifacts with disk, re-read the decision log against files, reconstruct recipes into scripts before changing them, refresh memory | `skills/meta/checkpoint-protocol.md` | After a `/clear` during a batch: scene plan missing 2 episodes, manifest missing 3 episodes' assets, decision log frozen, stale memory rule. A replaced mix step silently dropped the approved music bed | S, E |
| 9 | Reviewer: stage guidance covers the delivery profile and speech plan (proposal), manifest-disk sync (assets), delivery QA (compose) | `skills/meta/reviewer.md` | Same as #2, #4, #8 | S |
| 10 | Agent guide: the registry only knows wrapped tools, so follow Hosted-Model Gaps before declaring a capability missing. Delivery QA and an independent reviewer before presenting finals | `AGENT_GUIDE.md` | Same as #4, #2 | S |
| 11 | Index rows for the new and extended skills | `skills/INDEX.md` | — | — |

### Found but not changed here (tool code, needs separate work)

- ~~`tools/video/kling_video.py` — four confirmed defects~~ (start-frame field, paid audio left on, 5/10 s only, cost under-estimate). **Fixed 2026-12-19**, see the entry above.
- The registry has no wrappers for several fal-hosted models used successfully in production: an image-edit model (Nano Banana 3), an avatar image-to-video model (HeyGen Avatar 6 turbo), LatentSync. The provider menu therefore under-reports the avatar/lip-sync and image-edit capabilities.
- `video_compose` final review always skips `transcript_comparison` unless a narration transcript is passed, so a caption/speech mismatch went unnoticed.
- No audio tool combines per-line gain matching, TTS-tail trimming, a music bed with fades, and two-pass loudnorm into one reproducible mix step.
