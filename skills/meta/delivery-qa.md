# Delivery QA — Meta Skill

## When to Use

Before presenting any rendered video as final, and again before release. It complements `skills/meta/reviewer.md`, which reviews *stage artifacts*; this skill checks the *delivered files* against an explicit delivery profile, then runs an independent multimodal review.

Why it exists. In a field production (Dec 2026, 5 short episodes) the executing agent's frame-based self-review missed every one of the following, and an independent reviewer of a different model found them:

- a TTS tail: an extra clipped syllable after the last aligned word;
- dialogue loudness spread (LRA 11 LU, one character 6–10 dB quieter than the other);
- a black first frame, which is the thumbnail in messengers;
- untagged color matrix (bt470bg instead of bt709);
- hands cut by the round video-note mask;
- i2v degradation between the sampled frames.

Fixing them after the fact meant re-rendering all five episodes. The agent also lost an approved music bed when it replaced the mix step without a regression check. Check 9 below exists because of that.

## 1. Delivery profile: define it at the brief

Write `projects/<id>/artifacts/delivery_profile.json` (or a `delivery_profile` block in the brief) **before production**, and have the user confirm it. Minimum fields:

```json
{
  "outputs": [
    {"id": "note", "use": "messenger round video note", "size": [640, 640], "mask": "circle",
     "max_seconds": 60, "max_bytes": 8000000},
    {"id": "portrait", "use": "messenger video 4:5", "size": [1080, 1350], "max_bytes": 5000000}
  ],
  "video": {"codec": "h264", "pix_fmt": "yuv420p", "color": "bt709", "range": "tv", "faststart": true},
  "audio": {"integrated_lufs": -16, "lufs_tolerance": 1.0, "max_lra": 6, "max_true_peak": -1.5,
            "per_line_spread_db": 3, "required_stems": ["dialogue", "music"]},
  "first_frame": {"min_mean_luma": 0.12, "note": "first frame is the thumbnail; no fade from black"},
  "captions": {"burned": true, "must_match_spoken": true},
  "safe_zones": {"note": "circle r=0.5·width for video notes; captions above bottom 10%"}
}
```

Loudness target. Platforms that normalize (YouTube, TikTok, Reels) commonly use about −14 LUFS; see `skills/creative/short-form.md`. For messengers that play files as-is, a dialogue-led target around −16 LUFS with LRA ≤ 6 is a safe phone default. Whether a given messenger normalizes is **unverified**: confirm on a device.

Messenger example (Telegram, field use Dec 2026, re-verify):
- Round video notes (`sendVideoNote`) are square MPEG-4 up to 1 minute; 640×640 worked.
- Regular videos (`sendVideo`) 4:5 1080×1350 H.264/AAC with faststart worked.
- Chats autoplay muted, so burn captions in.
- The bot upload limit and any client-side size limits change; check the current Bot API docs.

## 2. Automated checks: run on every final render

Run them as a script (keep it in the project), not by memory. Commands are ffmpeg/ffprobe; `F` is the file.

| # | Check | How | Fail when |
|---|---|---|---|
| 1 | Container, codec, size, fps, duration | `ffprobe -v error -show_entries stream=codec_name,width,height,pix_fmt,color_space,color_primaries,color_transfer,color_range,r_frame_rate:format=duration,size -of compact F` | outside the profile |
| 2 | **Color tags** | same probe | `color_space` ≠ profile (encoders default to bt470bg/unknown; pass `-colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv` and `scale=...:out_color_matrix=bt709:out_range=tv`) |
| 3 | **Program loudness** | `ffmpeg -i F -af ebur128=peak=true -f null -`, read I, LRA, true peak from the Summary | outside tolerance |
| 4 | **Per-line loudness** | volumedetect (speech-only, with `silenceremove`) on each narration line **before** mixing | spread between lines > `per_line_spread_db`. Fix by per-line gain, then two-pass `loudnorm` on the program |
| 5 | **TTS tails** | `silencedetect` on each line; compare the last non-silent sample with the end of the last aligned word | sound continues > 0.1 s after the last word. Trim with a short fade |
| 6 | **First frame** | `ffmpeg -i F -frames:v 1 -vf signalstats,metadata=print:key=lavfi.signalstats.YAVG -f null -` | mean luma below threshold (black or fade-in start) |
| 7 | **Mask / safe zone** | contact sheet of the final file with the platform mask applied (circle for video notes), ≥ 2 frames/s | faces, hands, captions or text touching the mask edge |
| 8 | **Captions = spoken** | transcribe the final mix (word timestamps) and diff it with on-screen caption text | the caption says something else ("Hooray-ay-ay!" when the line is "Hooray!"), or is mistimed > 0.3 s |
| 9 | **Stem composition (regression)** | the mix recipe lists stems (dialogue, music, SFX); check each approved stem is present by measuring the level in dialogue gaps (a music bed sits around −50…−30 dB, pure silence below −70 dB) | an approved stem is missing. **Run this whenever the mix or encode step is replaced** |
| 10 | **Overlay timing** | for every overlay event, assert its time falls inside its scene window (same time base as the composition) | an event can never fire |
| 11 | Duration and size budget | probe | over the profile; prefer two-pass bitrate encoding to hit a byte budget |

Keep the measured values in the render report (`render_report.metadata.delivery_qa`) so the next agent can see what passed.

## 3. Self-review by the executing agent (visual)

- Use dense contact sheets (≥ 4 frames/s) on every motion-generated segment, not 4–6 evenly spaced frames. Defects live between samples.
- Crop faces for mouth checks: speaking only during own lines (`skills/creative/character-shot-production.md` §5).
- Watch transitions between sources (avatar ↔ i2v, take A ↔ take B) for jumps in expression, lighting and snow/particles.
- **An agent that cannot hear audio must say so** and rely on checks 3–5 and 8, plus the independent reviewer.

## 4. Independent multimodal review (different model)

Use a reviewer that can **watch and listen** (for example a Gemini-based agent such as Antigravity), at two points:
1. the first fully assembled episode, to calibrate standards before the rest of the series;
2. the release candidate.

**Give it context**, or it misattributes. In the field it blamed an avatar model for an i2v take, and flagged a deliberate font choice. Hand it:

- the delivered files and the delivery profile;
- a provenance table: shot → source (model, take, in/out);
- the art direction and the list of accepted compromises;
- what was already fixed.

**Ask for structured output** (`qa_findings.json`): `id`, `severity` (high/medium/low), `file`, `timecode`, `shot`, `category`, `evidence`, `suggested_fix`. The reviewer is **read-only**. The lead agent triages every finding (fix / compromise / false positive), shows the summary to the user, and applies fixes.

**Series regression:** a finding about a standard (loudness, color, first frame, mask) is checked across *all* episodes, not only the one where it was found.

## 5. Release checklist

- [ ] All automated checks pass for every output, with values recorded.
- [ ] Independent review findings triaged; high-severity ones fixed or explicitly accepted by the user.
- [ ] Approved creative elements present (music, SFX, end card) — compared against `decision_log`, not memory.
- [ ] Files played on a real device in the target app, sound on and off.
- [ ] Hand-off notes: which send method per file, caption/message text, thumbnail if the first frame is not representative.

## Common Pitfalls

- Reporting only integrated loudness ("about −16 LUFS, fine") while LRA is 11 LU.
- Fading in from black on platforms where the first frame is the thumbnail.
- Trusting encoder color defaults.
- Checking the round mask only for overlays, not for moving characters.
- Replacing a pipeline step (mix, encode) without comparing the new output's stems and metrics with the old one.
- Treating the independent review as instructions; it is evidence to triage.
