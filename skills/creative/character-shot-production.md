# Character Shot Production — Keyframe → i2v / Avatar → Edit

## When to Use

Read this before the scene-plan and asset stages of any production where **recurring generated characters act and speak** across shots or episodes: mascots, brand characters, animated series, explainer hosts. It covers the path that no single pipeline director owns end to end:

```
character bible → keyframes → motion takes (avatar for speech, i2v for action) → edit-level repair → composition
```

It is provider-neutral. Model names below are field observations with dates, not defaults; re-verify availability and price at preflight (see `skills/meta/capability-extension.md` → "Hosted-model gaps").

Evidence base: one field production in Dec 2026 (stylized 3D, two characters, 5 short episodes, 25 keyframes, 20 i2v takes, 11 avatar takes, 5 lip-sync trials). Rules marked **[1 observation]** were seen once and should be re-tested.

---

## 1. Decide the speech plan at proposal, not at assets

The most expensive mistake in the field production was deciding late whether characters visibly speak: shots were generated with an i2v model, then regenerated with an avatar model once lip-sync turned out to be available. That was about 35% of the budget.

For **every shot with dialogue** record in the scene plan (`scene.metadata.speech` or equivalent):

| Field | Values | Meaning |
|---|---|---|
| `speaker` | character id or `none` | who speaks during the shot |
| `on_screen` | `true` / `false` | is the speaker in frame |
| `mouth` | `visible` / `hidden` / `n/a` | will the mouth be seen (beard, prop, back to camera, out of frame) |
| `method` | `avatar` / `i2v_mouth_hidden` / `offscreen` / `composite` | how the shot is produced |

Rules:

- `on_screen && mouth == visible` → `avatar` (lip-synced from the line) or `composite`. **Do not plan i2v for a visible speaking mouth.** i2v models animate mouths on address gestures (pointing at camera, raising an object, laughing) even when told not to; a "same first and last frame" retake did not fix it **[seen on 2 shots]**.
- `mouth == hidden` must be physically true in the keyframe (beard covering lips, object in front of the mouth, back to camera). A negative prompt alone does not keep a mouth still.
- `composite` = avatar for the spoken part, then cut to an i2v tail for the action the avatar cannot perform (handing an object to camera, big gestures, interaction with props).
- **Before declaring lip-sync unavailable**, search the catalogs of hosting providers that are already configured (for example the fal model search). A registry that shows "lip-sync 0/N" only knows wrapped tools.

## 2. Character bible and reference chain

- Approved character sheets (turnaround, expressions, height comparison) are canonical. When text and sheet disagree, the sheet wins; say so in the bible.
- **Every keyframe gets references in a fixed, numbered order**: location reference, an *approved keyframe from the same set and lighting*, then the character's turnaround and expression sheets. Refer to them in the prompt by number ("image 2 = an approved frame from this same window").
  Result in the field: 25 keyframes, zero regenerated for identity drift.
- Describe the costume in words as well, with the details that drift (glasses shape, button style, accessories), and add "must match the reference sheets exactly".
- Height ratio between characters comes from a duo/scale sheet, not from prose.

## 3. Keyframe rules

| Rule | Why (observed failure) |
|---|---|
| Never mention the final crop shape or mask (circle, round video note) in an image prompt. Say "full-bleed square image, no vignette, no circular mask" and "keep faces inside the central circle" | The model drew the character inside a black-cornered circle |
| Generate in the aspect ratio the i2v model accepts (often 1:1 / 16:9 / 9:16) and crop to delivery (4:5, circle) later; keep important content in the central 80% | i2v aspect limits |
| **Crop or tighten the keyframe before i2v, not the video after** | i2v output resolution (e.g. 960 px) loses quality when cropped afterwards |
| Reserve overlay space numerically: "the top of the hat is at about 50% of frame height; the whole upper half is calm background" | "Generous headroom" produced head-under-the-sign framings twice; titles would have covered the face |
| Measure the title zone on the actual plate (where the sign, shutter and windows are) before writing title positions | A title placed over a roller shutter had to be moved |
| Models tend to frame wider than asked; plan a crop rather than a retry | Repeated on several frames |
| Sample one keyframe, get it approved, then batch | Standard sample-before-batch |

## 4. Motion takes

### Avatar (speech on screen)

- Input = approved keyframe + the **final** line audio: the same tempo change as the edit (e.g. atempo 1.05) and padded with silence to the beat length (`apad=whole_dur=<beat>`). The avatar clip then lines up with the mix without retiming.
- Avatar models keep identity, set and lighting very well and lip-sync convincingly, but do not perform prop actions or large gestures. Plan `composite` for those.
- Image-to-video avatars may reject stylized characters in reference-video mode (identity verification for "real person"). Plan for image mode **[1 observation]**.

### i2v (action, no visible speech)

- Duration: set it to the beat (+0.5–1 s handle) when the model supports arbitrary lengths; don't default to 5/10 s.
- Disable generated audio when you have your own mix (it can cost extra).
- Hold the background still: "static camera", explicit "lanterns stay dark / lighting does not change"; for stubborn drift, use the same keyframe as first and last frame.
- **Multiple speakers in one i2v shot:** give each a time window: "for the first two seconds only, the elf asks a short question; then he falls completely silent, lips closed in a small smile". This fixed a listener who kept mouthing words during the other character's line **[1 observation]**.
- Expect degradation on fast motion after about 1 s (smeared hands, objects popping in and out). Plan to use the clean head of the take.

### Take management

- Takes are immutable: `<shot>_take1.mp4`, `_take2.mp4`, … plus a sidecar JSON with endpoint, prompt, inputs, request id, cost (estimate and billed units).
- Selection is recorded in the asset manifest (which take, in/out seconds, why), never by overwriting files.
- Every paid retake changes one thing and says what.

## 5. Per-take QA (before it reaches the edit)

Check on a **dense contact sheet** (≥ 4 frames/s on risky segments, timestamps burned in), not on 4–6 spaced frames:

- identity, costume details, hands, object continuity;
- background changes the plan did not ask for (lights switching on, signage changes);
- **mouth activity windows** compared with the dialogue windows from the word alignment: a non-speaking character must not mouth words during another character's line;
- the event times you will sync to (sneeze, wink, hand landing on a head);
- the usable segment (in/out), marked in the manifest.

Crop to the face before judging mouths; find the face on the full frame first (random crops wasted three attempts in the field).

## 6. Repair ladder: fix in edit before regenerating

| Step | Technique | Cost |
|---|---|---|
| 0 | Accept as a logged compromise | 0 |
| 1 | In/out point, offset to an event, crop, scale, hold last frame, composite (avatar speech → i2v action tail) | 0 |
| 2 | Retime: slow down a **calm** segment (motion-interpolated slow-mo ghosts on fast motion, so keep it to low-motion phases) | 0 |
| 3 | Retake with one specific prompt change (time window for speech, first = last frame, static camera) | 1 call |
| 4 | Switch method or model for the shot (i2v → avatar) | 1–2 calls |

Field result: steps 1–2 replaced at least four paid retakes (event sync by in-point offset, avatar + i2v tail, slow-mo of the clean jump peak plus a hold, scale-up to push hands out of a round crop).

## 7. Choosing between models: bake-off, then human eye

- Run all candidates on **the same keyframe and the same audio** in one batch; do not chain one model after another.
- Metrics are hints. For lip-sync, a mouth-darkness ↔ loudness correlation measures timing, not visibility; a model scored highest on correlation while its mouth barely moved. Always report mouth-opening amplitude during speech compared with silence, and let the human choose by eye (see `skills/creative/lip-sync-usage.md`).

## 8. Composition notes (atelier)

- Use **one time base**. Overlay events computed in global clip seconds must not be compared with a scene-local `frame / fps` (a handwritten-text reveal never appeared because of this). Either pass the scene start offset into components or convert all events to scene-local time when building props.
- Drive overlay events from word timestamps of the approved narration (the text writes itself as the line is spoken), not from hand-typed seconds.
- Keep the edit recipe (props builder) as a project script so every render is reproducible.

## Common Pitfalls

- Planning i2v for a character who speaks on screen with a visible mouth.
- Declaring a capability missing from the registry alone, without checking hosted catalogs.
- Judging takes on a handful of frames; defects live between them.
- Regenerating before trying in/out, offset, crop, composite or retime.
- Overwriting takes or selecting them only in conversation.
