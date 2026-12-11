# Idea Director — research the ad, then brief the product

## Job

Two things, in this order:

1. **Learn from what already worked.** Tear down 3–5 real high-view ads in the
   product's category. Use `python -m montage_dz research <file.mp4>` on any ad
   you can legitimately download/export, or fill `docs/RESEARCH-DZ.md`'s brief
   template from TikTok Creative Center / Meta Ad Library **web UI**.
2. **Brief the product honestly.** Read `product.json` and decide what the ad is
   allowed to say.

## What to extract from a reference ad

| Measure (from `dz_ad_research`) | What it tells you | Rule |
|---|---|---|
| `first_cut_seconds` | Whether the hook is visual or verbal | ≤1.2s is elite; >3s means the audio must carry it |
| `avg_shot_seconds` | Editing language | Match the category, never exceed 4.5s |
| `cuts_per_second` | Energy | Higher for impulse products, lower for considered ones |
| audio envelope | Where the ad breathes | Copy the *shape*, not the sound |
| `strengths` / `weaknesses` | What to keep, what to drop | Each entry becomes a planner note |

## Brief fields to fill (from `product.json` only)

- `pain` — say it in the customer's words, in Darja, as a single sentence.
- `benefit` — one sentence, observable, no adjectives stacking.
- `features[]` — 3 maximally different specifics (each becomes a "reason").
- `price` — display form (`3.900`) and words (`ثلاثة آلاف وتسعمية`) come from the code.
- `guarantee`, `delivery`, `lifespan` — only if true; they become objection answers.
- `keyword` — the comment keyword the CTA asks for (`سبيكر`, `خلاط`…).

## Quality bar for the brief

- No claim without a source in `product.json`.
- No superlatives (`الأول`, `أرخص`, `مضمون 100%`) unless it is literally in the file.
- The pain and benefit must be understandable to someone who has never seen the product.

## Output

`product_brief` (JSON) + optional `ad_teardowns`, written under the run directory.

## Composition runtime — `render_runtime` (governance contract)

This pipeline renders its frames itself (Pillow-designed Arabic typography
composited over FFmpeg motion), so there is **one supported runtime** and the
agent must still record the choice explicitly in `decision_log` with
`category: "render_runtime_selection"` and `subject: "Composition runtime"`.

The contract (see `AGENT_GUIDE.md` → "Present Both Composition Runtimes"):

1. **Present both** composition runtimes to the user before the first render
   (the `render_runtime` field, logged under `render_runtime_selection`):
   - `render_runtime: ffmpeg` — Montage DZ's native path (product card motion +
     designed typography). Default for this pipeline, and the only path that
     guarantees shaped Arabic text and deterministic CI renders.
   - `render_runtime: hyperframes` — HTML/CSS composition run through
     `hyperframes_compose`. Choose this only if the user explicitly wants a
     bespoke web-styled motion piece (kinetic typography-heavy spots, brand
     takeover frames). It is available in the repo but **not** wired to the
     Darja frame designer, so a HyperFrames variant is hand-authored.
2. Record the decision and the rejected alternative with `rejected_because`.
3. Never switch runtime silently mid-run. If the user changes their mind, append
   a new `decision_log` entry with the same category and subject.
4. If the user does not care, default to `ffmpeg` and say so in the brief.
