# Edit Director — legibility at phone scale

## Job

Decide what appears on screen at any moment and where. Every frame is a 1080×1920
Arabic composition; nothing important may be hidden by platform UI.

## Safe zones (1080×1920)

| Zone | Pixels | Rule |
|---|---|---|
| Top dead | 0–220 | Only the progress bar and brand chip |
| Bottom dead | 1560–1920 | Nothing but captions (if burned) |
| Side margin | 90 each | Headlines never touch the edge |
| Caption band | above 1560 | Reserved; headlines end 200px above it |

## Typography

- Display face: Noto Kufi Arabic (Black/Bold) for headlines; Cairo for body.
- Headline: max 2 lines on product frames, 4 on kinetic; height-bounded so it
  never eats the caption band.
- Always shaped (`arabic_reshaper` + bidi) and drawn with an explicit anchor.
- Contrast: dark type on light palettes, white + stroke on dark palettes
  (`_type_colors()`); never hardcode white.

## Captions

- Burned captions are **off by default**: the headline already is the on-screen
  text. A second pill of the same words is clutter.
- An SRT is always written with the render (`final.srt`), so the platform's
  caption track can be used when desired.
- If asked to burn: max 2 lines, ≤6 words, inside the caption band.

## Transitions

`cut` dominant, `whip`/`flash` on the hook and between archetype beats, never
`slide` twice in a row.
