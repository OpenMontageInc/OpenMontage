---
name: voiceover-director
description: Write, generate, verify (listen), duck-mix and preview a French voice-over for any OpenMontage video. Use whenever a video needs narration or a voice-over ("voix off", "VO", "narration", "fais-moi écouter"), before the compose/export step. Enforces word budget, scene-locked timing, a faster-whisper listening check of every file, ffprobe duration checks, music ducking and −14 LUFS.
---

# Voice-over Director

Every voice-over follows the five steps below, in order, through `scripts/generate_vo.py`. A step that fails sends you back to the script text, not on to the next step.

Read `skills/meta/voice-performance-director.md` too: its performance intent and delivery cues are the brief for step 1.

## 1. Write the text: for the ear, locked to the scenes

- **Budget**: at most **32–36 words for 15 s** (about 2.3 words/s at an ad pace). Scale it for other lengths: `words ≤ 2.3 × seconds`. Remove words; don't speed up the voice to make room.
- **One segment per scene**, using the scene_plan's `start`/`end`. A line must never cross a cut. The script leaves 0.12 s of air after the cut and makes the voice finish 0.20 s before the next one.
- **Spoken French, not written French**: short sentences, "tu", elisions, verbs up front. No parentheses, no abbreviations ("50/30/20" → « cinquante, trente, vingt »).
- **Numbers and prices**: `text` is what the viewer must hear; `tts_text` is the spelling the engine reads. Always spell out prices (« dix-huit euros quarante », never "18,40 €"). Add an `expect` regex per segment for every figure that must be heard (`"18|dix-huit"`).
- **Don't repeat the on-screen text word for word**: the voice carries the emotion, the screen carries the figure. They must still never contradict each other.
- **Energy curve for an ad**: punchy hook → lively demo → reassuring proof → clear CTA.

Write the spec to `projects/<id>/vo/vo_spec.json` (format: the docstring of `scripts/generate_vo.py`).

## 2. Generate

```bash
.venv/bin/python scripts/generate_vo.py generate projects/<id>/vo/vo_spec.json
```

- `provider: "auto"` uses **ElevenLabs** if `ELEVENLABS_API_KEY` is set in `.env`, otherwise **OpenAI** if `OPENAI_API_KEY` is, otherwise **edge-tts** (free, no key; the text is sent to Microsoft's online voice service).
- French edge voices: `fr-FR-HenriNeural` (male, warm and energetic: ads), `fr-FR-DeniseNeural` (female, clear: tutorials), `fr-FR-VivienneMultilingualNeural`, `fr-FR-RemyMultilingualNeural` (more natural). Start ads at `rate` +5 to +10 %.
- When a segment overflows its scene, the script raises the rate in steps of +5 %, up to +25 %. Beyond that it stops: **shorten the line**.
- Announce the provider and voice before generating (AGENT_GUIDE, Decision Communication Contract), and log them in `decision_log` (`category: voice_selection`).

## 3. Listen before editing (mandatory)

```bash
.venv/bin/python scripts/generate_vo.py verify projects/<id>/vo/vo_spec.json
```

- **faster-whisper** (`small` model, CPU int8) transcribes each MP3. The check fails if the transcript drifts from the script (similarity < 0.70) or if an `expect` token is missing. A failing `expect` usually means a figure was mispronounced: fix `tts_text`, then regenerate.
- **ffprobe + silencedetect** measure the actual speech length against the scene window.
- The report goes to `vo/vo_report.json`. **No mix while the report shows `passed: false`.**
- Show the user what was "heard" (transcript, durations) in your report.

## 4. Mix

```bash
.venv/bin/python scripts/generate_vo.py mix projects/<id>/vo/vo_spec.json --export projects/<id>/renders/final_vo.mp4
```

- Voice: high-pass at 80 Hz, light compression, −16 LUFS.
- Music: **ducked by −24 dB** while the voice speaks (80 ms attack, 300 ms release; `--duck-db` to adjust). Give `music` and `sfx` as **separate stems** when you can: SFX are never ducked (`--sfx-db`, −4 dB by default).
- Master: `loudnorm` to **−14 LUFS**, true peak −1 dBTP. The video stream is copied untouched, and the audio is re-encoded to AAC 192k.
- Check the export afterwards: `ffprobe` duration equal to the video's, measured LUFS, and one frame per scene.

## 5. Preview on the Mac speakers

Only when the user asks to listen:

```bash
.venv/bin/python scripts/generate_vo.py play projects/<id>/vo/vo_track_norm.wav   # voice alone
.venv/bin/python scripts/generate_vo.py play projects/<id>/vo/mix_vo.wav          # final mix
```

Run `afplay` in the foreground (15 s), then ask the user whether the voice, the pace and the figures are right before you export.

## Output files (`projects/<id>/vo/`)
`vo_spec.json` · `<scene>.mp3` · `generated.json` · `vo_report.json` · `vo_track.wav` · `vo_track_norm.wav` · `mix_vo.wav`
