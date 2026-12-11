# Scene Director — a shot list, not a slideshow

## Job

Turn spoken beats into **shots**. A two-minute ad is ~30 shots; a 30-second ad is
~10. The voice keeps its sentences; the picture cuts underneath them.

## Rules

| Constraint | Value | Why |
|---|---|---|
| Max shot | 4.2s (2.8s inside the first 10s) | Retention curves collapse on static frames |
| Visual changes in first 10s | ≥ 3 (target 5) | The fold is where the decision happens |
| Adjacent shot treatment | Must differ | Two identical frame treatments in a row read as a slideshow |
| Shot grammar per beat | `product → zoom → product`, `demo → zoom → product`, … | Variety without losing the product |
| Photo reuse | Never same photo twice in a row | Phone-shot ads still vary angle |

## Grammar

- **kinetic** — full-bleed typography on a blurred product atmosphere. Use for
  the hook, objections, urgency. Max 2 in a row.
- **product** — the photo in a rounded card with a slow Ken-Burns/pan. The
  workhorse; every claim gets one.
- **zoom / demo** — macro detail with a punch-in. Use where the script says
  "شوف" (look) or names a specific feature.
- **comparison** — split frame, product on the right half. Use once, mid-ad.
- **price** — the price card. One per ad. Never two.
- **cta** — no photo, big type, keyword pill. Always last.

## Output

`shot_lists` — one entry per shot with `start`, `seconds`, `kind`, `motion`,
`transition`, and the parent beat index.
