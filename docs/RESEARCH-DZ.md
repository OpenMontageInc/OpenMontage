# Research — what real Algerian-audience ads do

Two ways to research, both feeding the same planner:

1. **Measured teardowns** (automated): run any legitimately downloaded ad through
   `python -m montage_dz research <file.mp4>`. You get shot rhythm, first-cut
   time, loudness shape, and derived strengths/weaknesses. Recorded in
   `montage_dz/knowledge/observed-teardowns.json`.
2. **Collected briefs** (manual): TikTok Creative Center and Meta Ad Library's
   **web UI** expose top ads with view counts; their APIs do **not** expose
   Algerian commercial ads. Fill the brief template below, save as
   `montage_dz_data/research/dz-top-ads.json` via `research.creative_center_brief`.

---

## A. Finding candidate ads

| Source | What it gives | How to use |
|---|---|---|
| TikTok Creative Center → Top Ads (region: any, category: your product) | 7/30/120-day rankings, CTR, duration, first-frame thumbnails | Pick 5 ads in the category; screen-record or export them |
| TikTok "search by product name in Darja" | Organic Algerians selling the same product | Note the hook line and the first 3 seconds |
| Meta Ad Library (web UI only) | Active ads, launch date, platforms | Duration of a running ad is a proxy for performance |
| YouTube Shorts search in Darja | Longer 60s ads, comment sentiment | Read the comments: they reveal objections in real Darja |

> API limits worth remembering: Meta's Ad Library **API** returns commercial ads
> only for EU/UK delivery; Algerian commercial ads are browse-only. TikTok has no
> public "top ads" API. Anything claiming otherwise is scraping — keep it optional
> and legal.

## B. Teardown template (machine ingestible)

```json
{
  "version": 1,
  "collected_at": "2026-12-10T00:00:00+00:00",
  "entries": [
    {
      "title": "خلاط محمول — إعلان 45 ثانية",
      "advertiser": "متجر ...",
      "platform": "tiktok",
      "views": 2400000,
      "duration": 45,
      "hook_type": "problem_reveal",
      "structure": ["hook", "pain", "demo", "price", "cta"],
      "first_cut_seconds": 0.8,
      "avg_shot_seconds": 1.9,
      "voice": "دارجة جزائرية، راجل، سريع",
      "note": "بدا بالمشكل في frame الأولى، السومة في الثانية 12، CTA مرتين",
      "url": "https://www.tiktok.com/@.../video/..."
    }
  ]
}
```

## C. What the measured corpus has shown so far

Aggregated from the curated sources plus local teardowns
(`montage_dz/knowledge/ads-research.md` has the full write-up):

| Finding | Number | Consequence in the studio |
|---|---|---|
| Strong hook retention at 3s | 55%+ | Hook beat capped at 4s, question-shaped |
| Best CTR cluster | 15–25s (short ads) | Short variants are available via `--seconds 30` |
| Native vs studio | +44% conversion (Spark/UGC) | Phone-like framing, no TV gloss |
| Nothing holds past | ~4.5s | `MAX_SHOT_SECONDS = 4.2` |
| First frame decides | 70% by 3s | Hook line + ribbon + motion in shot 1 |
| Long-form collapse | after 25s | Re-hook at every archetype boundary |
| Darja vs MSA | immediate tell | MSA markers block the render |

## D. The Algerian context (numbers to design against)

| Metric | Value (late 2025 → late 2026) | Source |
|---|---|---|
| Internet users | 37.8M → 41.0M | DataReportal Digital 2026 / 2027 (Algeria) |
| TikTok reach (18+) | 24.8M (+22.6% YoY) | DataReportal Digital 2026 |
| Facebook reach | 27.5M | DataReportal Digital 2026 |
| YouTube reach | 25.4M → 27.8M | DataReportal |
| Instagram reach | 13.5M | DataReportal |
| Mobile speed | 41.2 Mbps average | DataReportal Digital 2026 |

Implications:
- TikTok is where the attention is for short-form commerce; Facebook is still
  where family/delivery trust lives. Keep the videos TikTok-first, reuse for Reels.
- Data cost still matters in rural wilayas: 2-minute 1080p is fine on Wi-Fi,
  but avoid >25 MB per video when possible (the studio's exports land ~15–25 MB).
- 62.9% of TikTok's adult ad audience is male — for products sold to women,
  the CTA/delivery-trust beats matter more than the price beat.

## E. Turning research into variants

`research.learned_preferences()` exposes:

```json
{
  "teardowns": 12,
  "median_avg_shot_seconds": 1.9,
  "median_first_cut_seconds": 0.9,
  "recommended_max_shot_seconds": 2.2
}
```

Use it when the user asks for a specific energy ("make it faster than the
competitor"). The default plan already sits at ≤4.2s shots; a research-informed
plan can tighten to the category median.
