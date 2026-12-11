# Playbook — Algerian Darja Product Ads (Montage DZ)

The operating manual for the `dz-product-ads` pipeline: how a photo folder becomes
three published videos a day, what each number means, and what to do when a video
under-performs.

---

## 1. The daily loop

```
                  ┌─────────────────────────────────────────────────┐
 photos + facts → │ intake → plan → voice → render → QA → schedule  │ → TikTok
                  └─────────────────────────────────────────────────┘
```

| Step | Command | Time (CI runner) |
|---|---|---|
| Health check | `python -m montage_dz doctor` | 2s |
| First-time setup | `python -m montage_dz init` | 1s |
| New product | `python -m montage_dz new-product <slug>` | 1s |
| Plan only | `python -m montage_dz plan <slug> --variants 5` | 2s |
| Produce | `python -m montage_dz produce <slug> --variants 3` | 6–10 min |
| Fast preview | `python -m montage_dz produce <slug> --sample --seconds 30` | 1–2 min |
| Daily (CI) | `python -m montage_dz daily` | 6–10 min |

A 2-minute 1080×1920 render is ~30–40 shots. On a 2-core GitHub runner plan for
~3 minutes of pure encode per video; three videos in one job is fine.

## 2. What goes in a product folder

```
montage_dz_data/products/<slug>/
  photos/01.jpg 02.jpg 03.jpg     ← 3–8 photos, product clearly visible
  product.json                    ← facts only
  notes.md                        ← optional
```

`product.json` fields that change the ad:

| Field | Effect |
|---|---|
| `price` | Price beat + spoken words (`3.900` → `ثلاثة آلاف وتسعمية`) |
| `pain` | The hook and the "before" state use the seller's own words |
| `benefit` | Sub-headline on product frames and the result beat |
| `features[]` | Become the three "reasons" and demo beats |
| `guarantee`, `delivery`, `lifespan` | Answer objections |
| `keyword` | The CTA comment keyword |
| `demand_evidence` | Only used if true; enables social-proof hooks |

**Anything not in this file cannot appear as a number or a claim.** The claim
judge blocks the video.

## 3. Why the videos are shaped the way they are

Every structural decision traces to a measured finding (see
`montage_dz/knowledge/ads-research.md` for sources):

| Decision | Evidence |
|---|---|
| Hook ≤ 4s, question/contrast shaped | 70%+ decide within 3s; strong hooks retain 55%+ at second 3 |
| Cut every ≤4.2s, 5 changes in first 10s | Top ads change picture every 1–3s early, nothing holds past ~4.5s |
| 2-minute runtime with re-hooks | Long-form works only when each beat re-opens a loop; completion collapses after 25s otherwise |
| Native, phone-like framing | Spark/UGC-style ads convert ~44% better than studio spots |
| One fixed voice | A brand is recognised by voice; changing it per video resets recognition |
| Price inside the first 40% of runtime, framed as comparison | Price anchoring early correlates with conversion |
| One CTA, said twice (CTA beat + outro) | Repeated action beats a list of actions |

## 4. Reading the quality report

```
🟡 product-v2: REVIEW (score 93.0)
   - [warn] darja: 1 line(s) still read as MSA: ...
```

| Verdict | Meaning | Action |
|---|---|---|
| `ship` | Nothing to fix | Publish |
| `review` | Warnings only | Publish allowed; read the warnings, fix tomorrow |
| `block` | At least one hard failure | Fix and re-render; never publish |

| Check | Blocks when | Fix |
|---|---|---|
| `technical` | wrong resolution, no audio, unreadable | re-render |
| `loudness` | outside −17…−11.5 LUFS | re-run the loudnorm pass |
| `hook` | empty hook line | rewrite beat 1 |
| `pacing` | a shot > 4.5s, <3 changes in first 10s | split the beat into shots |
| `darja` | any MSA marker survives, or score < 0.55 | `darja.to_darja()` and review |
| `claims` | unverified number/claim, forbidden brand claim | delete it or add the fact |
| `variety` | duplicate variant signatures | regenerate with a new seed |
| `safe_zone` | captions in the top band | change caption style |

The report is written to `montage_dz_data/qa/<variant>.json` and copied next to
each render as `qa.json`. The publish step refuses a `block`.

## 5. Publishing reality (read this before promising "automatic posting")

| Situation | What the studio does |
|---|---|
| `TIKTOK_ACCESS_TOKEN` set, app **audited**, creator authorized | Direct public post |
| Token set, app **not audited** | TikTok forces `SELF_ONLY`; the studio falls back to **inbox draft** and says so |
| No token | Complete **queue package** (`publishing/queue/<variant>/`) with caption, hashtags, cover frame and the exact publish time |

TikTok's own rules, verified in their docs (Aug–Nov 2026):

- `video.publish` scope + app approval + per-creator authorisation are all required.
- Unaudited clients: `SELF_ONLY` only, private accounts, ≤5 creators/24h.
- Per creator: ~15 direct posts/24h, shared across clients.
- `PULL_FROM_URL` needs a domain you verified in the app.
- App review "may take several days to two weeks"; the audit lifts the private-only cap.
- `is_aigc: true` labels AI content; it does not reduce reach. The studio sets it.

So "3 videos a day, fully automatic, public" needs **the audit**. Until then the
workflow produces and queues, and a human taps post (or an approved scheduler
does it). The workflows are built for exactly that transition.

## 6. Audience timing

| Window (Africa/Algiers) | Why |
|---|---|
| 21:00–22:30 | Post-Isha scroll — the strongest window |
| 19:00–20:30 | Prime after dinner |
| 17:00–18:30 | Commute/home-return scroll |
| Friday / Saturday | Weekend weighting |
| 00:30–05:30 | Never (dead zone) |
| 12:00–13:30 | Avoided (lunch) |

Rules: max 3/day, ≥210 minutes between posts of the same product, one video per
window, Ramadan shifts evening slots +90 minutes.

Drop a TikTok Studio "most active times" export into
`montage_dz_data/analytics/` (CSV or JSON) and the scheduler blends it with the
national prior (70% observed once present).

## 7. When a video flops

Diagnose in this order — each step is cheap:

1. **First 3 seconds** — open the contact sheet. If shot 1 looks like every other
   video you posted, that is the problem. Change the archetype + hook id.
2. **Retention curve from TikTok Studio** — if the drop is at 0–3s, it is the hook;
   at 3–10s, it is the promise (the pain/benefit does not match the audience);
   after 30s, the middle is too thin (add a comparison or objection beat earlier).
3. **Voice** — if comments say "هذا صوت روبوت", you are hearing eSpeak-ng. Install
   a Piper Arabic model (`MONTAGE_DZ_PIPER_MODEL`) or set `ELEVENLABS_API_KEY`
   plus a licensed voice profile; both take over automatically. Also check the
   script: eSpeak-ng pronounces French loanwords (بلوتوث، بطارية) letter by letter,
   so a Darija rewrite can matter more than the engine.
4. **Claims** — if comments challenge a number, check `product.json`. An invented
   number destroys trust faster than a weak hook.
5. **Timing** — compare the first-48h views of each slot in the audit log. If a
   slot consistently underperforms, bias the signal with real analytics.

Then re-run with a different seed and **ingest the teardown** of the flop so the
corpus learns:

```
python -m montage_dz research <path-to-flop.mp4> --title "flop-2026-12-10"
```

## 8. What "completely different" means across days

Same product, three days, nine videos — the planner enforces diversity on:

| Axis | Values |
|---|---|
| Archetype | 8 (problem/solution, UGC, unboxing, listicle, price reveal, story, comparison, myth) |
| Hook | 9 Darja hooks, never repeated within a set |
| Palette | 5 presets (night, sand, mint, paper, deep red) |
| Caption style | 5 treatments |
| Music mood | 4 beds at different BPMs |
| Voice pace | calm / conversational / fast |
| Motion | 7 camera moves, no repeats back to back |

The QA `variety` judge blocks any duplicate signature, so the set cannot collapse
into nine crops of one edit.

## 9. Cost and time per video

| Item | Cost |
|---|---|
| Planning, frames, render, QA, scheduling | $0 (local CPU + FFmpeg) |
| Voice-over — eSpeak-ng (default) | $0 |
| Voice-over — ElevenLabs clone (optional, if a key is set) | ≈ $0.06–0.15 |
| Music | $0 (generated) |

Three videos a day ≈ $0.20–0.45/day in voice credits plus runner minutes.

## 10. Legal and platform hygiene

- **Voice consent**: never clone a voice without written permission. The profile
  stores speaker, rights, date, source and an evidence path. The default
  eSpeak-ng voice is synthetic and carries no consent question.
- **Music**: generated locally, no third-party licence.
- **AI disclosure**: `is_aigc: true`.
- **Claims**: only what the seller can prove. Medical, absolute and superlative
  claims are blocked by design.
- **Copyright of reference ads**: teardown analysis is for learning structure.
  Never re-upload someone else's footage or audio.
