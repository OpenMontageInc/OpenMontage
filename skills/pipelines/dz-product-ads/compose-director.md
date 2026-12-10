# Compose Director — deterministic render

## Job

Render each variant to a platform-ready MP4 and write the artifacts a reviewer
needs.

## Runtime routing (`render_runtime`)

Route by the value locked in `edit_decisions.render_runtime`:

| `render_runtime` | Path | Status here |
|---|---|---|
| `ffmpeg` | `montage_dz.render.render_video` — designed Arabic frames + Ken-Burns product motion | **Default and supported** |
| `hyperframes` | `tools/video/hyperframes_compose.py` (HTML/CSS/GSAP) | Available in the repo, **not** connected to the Darja frame designer; only for hand-authored bespoke spots |
| `remotion` | `video_compose` Remotion path | Not used by this pipeline: no Remotion scene component renders shaped Darja typography inside this studio's safe-zone system |

If the locked runtime is unavailable, surface a blocker and re-ask the user — do
**not** silently substitute another engine. HyperFrames is named here so the
choice is visible at review time rather than implied.

## Spec

| Item | Value |
|---|---|
| Resolution | 1080×1920 |
| FPS | 30 |
| Video | H.264 High, CRF 16 final / 18 intermediate, faststart |
| Audio | AAC 192 kbps, 48 kHz |
| Loudness | −14 LUFS integrated, true peak ≤ −1 dBTP |
| Duration | target ±10% |

## Command

```
python -m montage_dz produce <slug> --variants 3 --seconds 120
```

## Artifacts per variant

```
jobs/<run>/<variant>/
  final.mp4          the deliverable
  final.srt          caption track
  voice.wav          narration (if generated)
  qa.json            the judge's verdict
  render_report.json ffprobe metrics + shot count
  contact_sheet.png  one thumbnail per shot (review in 5 seconds)
```

## Rules

- Text is rasterised by Pillow and composited over motion; never use `drawtext`
  for Arabic (it cannot shape).
- The product photo must move for the whole shot (zoompan), even for stills.
- Never upscale a 600px photo to 1080 without blurring its backdrop; the card is
  the sharp element.
- Re-render only the variant that failed a gate.
