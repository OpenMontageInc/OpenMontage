# Edit Director - Avatar Spokesperson Pipeline

## When To Use

Turn the planned presenter scenes and produced assets into a coherent spokesperson timeline. The quality bar is steady delivery, readable support layers, and a clear CTA landing.

## Process

### 1. Cut The Presenter Track First

Assemble the core spokesperson performance before adding support layers. If the presenter cut is weak, extra graphics will not rescue it.

### 2. Add Support Layers Sparingly

Use overlays only where they help:

- short proof points,
- product names,
- pricing or feature cards,
- CTA reinforcement,
- subtitles.

With `renderer_family: presenter`, `cuts` is only the presenter footage: a card or a still there stops the render. Cards go in `edit_decisions.overlays`, timed on the final video:

- `section_title`: a proof point or product name (`text`, `subtitle`), with `"position": "upper_third"`
- `stat_reveal`: a price or figure (`text`, with its label in `subtitle`), with `"position": "upper_third"`
- `hero_title`: the CTA (`text`, `subtitle`), with `"position": "full_overlay"`, which fills the frame

Always set `position`. The default, `lower_third`, is laid out for 1080x1920: in a frame under 800 px tall, such as 1280x720, its top is outside the picture. The positions above fit from 500 px of height; for smaller footage, render with a `profile`.

For a CTA hold, let the overlay end after the last cut: the presenter's last frame stays under it.

This render does not draw `subtitles.source`. Burn it into the rendered file with `video_compose` operation `burn_subtitles`.

On the no-avatar path there is no presenter footage: images and cards are the cuts, with an `explainer-*` family instead of `presenter`.

### 3. Respect Spoken Rhythm

Keep pauses where they help emphasis. Do not trim so tightly that the avatar feels rushed or robotic.

### 4. Plan Deliverables Clearly

Recommended metadata keys:

- `hero_cut_order`
- `cta_frame_range`
- `overlay_timing_map`
- `variant_decisions`

### 5. Quality Gate

- the presenter remains the anchor,
- overlays are timed cleanly,
- scene transitions are calm and intentional,
- the CTA lands once and clearly.

## Common Pitfalls

- Overcutting to simulate energy.
- Letting captions, side panels, and lower thirds compete for the same area.
- Ending without a clean CTA hold.
