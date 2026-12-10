# Script Director — Darja that sounds spoken, not written

## Job

Turn the brief into `N` variant plans with different archetypes and hooks, every
line in Algerian Darja, every number traced to a fact.

## Tool

```
python -m montage_dz plan <slug> --variants 3 --seconds 120 --out plans.json
```

## Rules

1. **One archetype per variant, one hook per variant.** `choose_variants()`
   already enforces uniqueness; if you hand-edit, keep it.
2. **Hook ≤ 10 words, ≤ 4 seconds.** It must name a situation, a question or a
   contrast — not the product alone.
3. **Sentence length follows the mouth, not the page.** 6–12 words per beat;
   the voice reads them in one breath.
4. **Objections are answered in Darja, in order of frequency:** price → delivery
   → trust → "I don't need it".
5. **No MSA.** Run `darja.to_darja()` then `darja.lint_script()`; zero
   `msa_lines` is the bar.
6. **Numbers are spelled.** `darja.speakable()` converts `2500 دج` into
   `ألفين وخمسمية دينار` before TTS.
7. **Diarization of claims.** Percentages, guarantees and reach claims must be in
   `product.json`, otherwise delete them. There is no "soft" claim.

## Darja signals to keep

`راه، درك، بزاف، بصح، واش، شحال، علاش، كيفاش، خاطر، ماشي، كاين، تانيت، غير، هاد`

## Anti-patterns

- `سوف`, `أريد`, `الذي`, `الآن`, `جداً`, `لكن` — these are MSA tells.
- Formal ad-speak: `نقدم لكم`, `منتج مميز`, `بأسعار مناسبة` — nobody says this.
- Long lists of features in one line; one benefit per sentence.
- Asking for the sale three times in a row; CTA lands once, then repeats at outro.

## Output

`variant_plans` with `beats[]`, `shots[]`, `captions[]`, `darja`, `claims`, `facts`.
