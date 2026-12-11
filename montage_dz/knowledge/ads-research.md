# Montage DZ — Ad Research Corpus (what actually works)

This file is the studio's *memory of the internet*. It records what real,
high-view product ads on TikTok / Reels / YouTube Shorts / Facebook actually do,
why they work, where they break, and how Montage DZ applies the finding.

Every entry ends with a **rule the planner or QA enforces**, so the knowledge is
not decoration — it changes the build. Sources are listed at the bottom with the
date they were read. Re-read this file whenever a campaign under-performs
(see `docs/PLAYBOOK-DZ.md` → "when a video flops").

---

## 1. The retention curve is the product

Across TikTok Creative Center's top-CTR ads (21 industries, 180 days), the best
performers clustered at **15–25 seconds** and lost viewers in a predictable
shape: ~20% scroll away in the first second, retention roughly 75–85% at 1s,
50–60% at 3s, 40–50% at 6s, 25–35% by 15s. The benchmark: **55%+ retained at
second 3 = strong hook**; below 40% the hook is broken, not "improvable".

Archetype data that matters just as much: the same corpus shows **Spark Ads /
native-looking posts converting at ~2.6% vs ~1.8%** for studio-built in-feed
(-44% lift), completion **78.3% vs 33.5%**, and **engagement 6.1% vs 2.5%**.
Polished brand video *loses* to native phone-camera energy on TikTok.

**Rules enforced:**
- Fold the brief's ~2 minutes into a **stacked structure**: at least 5 distinct
  visual changes in the first 10 seconds, then no shot longer than 4.5s.
- Every video carries a hard **3-second hook** cut *before* the 3s mark.
- Nine variants per product look *native*, not like a TV spot: hand-held jitter,
  imperfect framing, a visible real-world surface — never a clean gradient-only
  frame for more than 1.2s.

## 2. The five hook archetypes (and what they are for)

1. **Problem Reveal** — show the painful moment in frame one. Cleaning, kitchen,
   organisation, beauty.
2. **Curiosity Gap** — a claim that demands an answer ("I stopped doing X and
   it got better").
3. **Before / After** — hard cut between states, transformation visible by 3s.
4. **Native Reaction** — honest first reaction, mimics organic UGC.
5. **Pattern Interrupt** — reverse footage, colour flash, unexpected sound for
   products that aren't visually distinctive.

Price anchoring **inside the first 5 seconds** correlates with higher conversion,
but only when framed as a comparison ("this is the 2500 DZD version of the 9000
DZD one"), not as a naked number.

**Rules enforced:** `montage_dz/knowledge/hooks.json` holds 9 Darja hooks mapped
to these archetypes; the planner must pick **distinct hook ids across the
variant set**, and QA rejects a set where two variants open with the same hook.

## 3. Structure: Hook → Value → Proof → CTA, stretched honestly

Short product ads collapse to four beats; a ~2-minute ad survives only if it
keeps re-opening loops. The working long-form product structure:

| Beat | Seconds | Job |
|---|---|---|
| Hook | 0–4 | Stop the scroll, promise a specific payoff |
| Pain | 4–14 | Name the viewer's exact annoyance in their words |
| Agitate | 14–20 | Show the cost of leaving it unsolved |
| Solution | 20–32 | Product reveal, one benefit per sentence |
| Demo | 32–48 | Show it working; cut on each new claim |
| Proof | 48–62 | Result, texture, real-world detail |
| Comparison | 62–74 | Cheaper alternative vs this product |
| Objection | 74–86 | Price, delivery, trust — answered in Darja |
| Price / Offer | 86–98 | Frame price, stack the offer |
| Urgency | 98–108 | Scarcity with an honest basis |
| CTA | 108–118 | One action, said twice |
| Outro | 118–125 | Brand, handle, re-state CTA |

**Rules enforced:** archetype beat maps in `archetypes.json` sum to 100–125s;
the planner rescales to the requested duration and QA checks that no beat is
under 4s or over 18s.

## 4. Why most AI ads die: the "slideshow risk"

OpenMontage's own `lib/slideshow_risk.py` names the failure: static frames,
decorative motion, weak intent, repeated layouts, cinematic claims the footage
cannot pay off. On TikTok this reads as "AI slop" and dies at 3s.

**Rules enforced (QA hard-fail):**
- At least 45% of runtime is product footage (still motion counts only if it
  actually moves).
- No two consecutive beats share the same layout + same zoom direction.
- Caption must never sit in the bottom 360px (TikTok UI) or top 220px.
- Loudness −14 LUFS, true peak ≤ −1 dBTP. Quiet audio is the #1 silent killer.

## 5. Voice: the Darja test

The single thing viewers in Algeria forgive is imperfect lighting. They do not
forgive **MSA or a foreign accent in a Darja script**. ElevenLabs' own docs warn
that Instant clones struggle with uncommon accents, and that a clone's accent
cannot be changed after creation — the recordings decide. The fix is: clone from
**real Algerian Darja speech**, then write scripts *in* Darja (not MSA with a
Darja flavour).

**Rules enforced:**
- A single fixed voice profile (`dz-narrator-v1`) is used across every video;
  QA blocks unknown voice ids.
- Scripts are linted: MSA markers (هذا، الذي، سوف، أريد، الآن، كثيراً…) are
  replaced with Darja (هذا→هاد، الذي→لي، سوف→راح، أريد→نبغي، الآن→درك، كثيراً→بزاف).
- Numbers are spelled per Algerian phone-speech habits (2.500 دج → "ألفين
  وخمسمية دينار" when a price is spoken), so TTS does not read digits in English.
- No audio tag directions are sent to the model for Darja; emphasis comes from
  punctuation and sentence length, which clone voices handle far better.

## 6. Publishing windows for Algeria

Algeria's platforms now reach most adults: TikTok ad reach ≈ **24.8M (18+) in
late 2025**, +22.6% YoY, 80.1% of adults; Facebook ≈27.5M; YouTube ≈25.4M. Peak
scroll is the evening: **18:00–23:00 local**, Friday/Saturday nights strongest,
post-Isha (~21:00–22:30) the single best window; 00:30–05:30 is a dead zone and
lunch hours underperform.

**Rules enforced:** `timing.json` slots + `montage_dz/audience.py` scorer; the
scheduler never places two posts of one product closer than 210 minutes apart,
caps at 3 posts/day, shifts evening slots later in Ramadan, and every chosen
slot is written to the audit log with its score and reason.

## 7. Volume is a creative strategy

Accounts that win in 2026 ship many distinct creatives rather than polishing
one. Recommended creative testing: 3–5 hooks per product, 2–3 demonstration
styles, test with and without overlays. Montage DZ answers this with
**variant families**: for each product, five videos that differ in archetype,
hook, palette, motion language, caption style and music bed — never five crops
of the same edit.

**Rules enforced:** `variant_planner` produces a `variant_signature` per video
(archetype, hook id, palette, motion, caption style, music id, voice pace) and
QA rejects a set with duplicate signatures.

## 8. Policy reality check (so we never promise what an API won't do)

- **TikTok Content Posting API**: `video.publish` scope, app review can take
  days to two weeks, and *unaudited* clients may only post `SELF_ONLY` to
  private accounts (≤5 creators/24h). Audit lift requires a public-facing app
  with a consent UX — not "upload to my own account" tooling. Practical path to
  public, fully automated daily posting: **audit the app**, or post via an
  approved scheduler. The code supports both: direct API when credentials+
  audit exist, and a scheduler bridge that hands the finished MP4 to a
  permitted tool.
- **Meta Ad Library API** only archives commercial ads delivered to the EU/UK;
  Algerian commercial ads are *browsable* on the web UI but not queryable. Our
  research monitor therefore uses public Creative Center rankings, the Ad
  Library web UI exports (manual/CSV), and Apify-class scrapers when a key is
  supplied — never a fake "official" call.
- **AI disclosure**: TikTok exposes `is_aigc`; we set it true on AI-heavy
  videos. It labels the post but does not reduce reach.

---

## Sources read for this corpus

- TikTok Creative Center top-CTR analysis, 21 industries / 180 days (SociaVault, 2026-06-12)
- Spark Ads vs in-feed performance (ecommercecircle.com.au, 2026-09-06)
- Five hook archetypes + Hook/Value/Proof/CTA (mbadv.agency, 2026-05-29)
- UGC > polished studio ads, ROAS notes (stackmatix.com, 2026-02-19)
- TikTok Content Posting API guidelines & audit limits (developers.tiktok.com, updated 2026-08-04; postzen.dev 2026-10-06; reeling.app 2026-11-26)
- Meta Ad Library API scope limits (dev.to/odeeb 2026-06-13; skaler.app 2026-11-17)
- DataReportal Digital 2026/2027 Algeria (datareportal.com)
- Best-time-to-post studies for Africa/Algiers (thetabber.com 2026-01-22; buffer.com 2026-07-14; photta.app 2026-11-26)
- ElevenLabs Arabic cloning + Darja limits (voclalabs.com 2026-11-01; grokipedia.com 2026-11-19)
