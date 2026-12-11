# Asset Director — the voice is the brand

## Job

Produce narration in the single registered Darja voice, plus the music bed, so
every video sounds like the same creator made it.

## Voice

```
python -m montage_dz voice-register --ref sample1.wav sample2.wav \
  --speaker "الاسم" --rights "release" --source "self-recorded"
```

| Requirement | Why |
|---|---|
| 45–180s of clean speech (70–120s ideal) | Instant cloning needs timbre, not length |
| One speaker, no music, no reverb | Artefacts become permanent |
| Natural Darja, not read from a page | The clone learns cadence |
| Written consent + evidence path | Legal, and ElevenLabs requires it |

Delivery settings live in the profile (`stability 0.38`, `similarity 0.82`,
`style 0.28`, `speed 1.04`) — fixed so the voice is recognisable. Do **not**
tune them per video.

## Narration

- Synthesize **one clip per beat**, then assemble on the beat timeline
  (`voice.narrate`). This lets one line be retaken without shifting the video.
- Prefer real word timings for captions; fall back to beat estimates without one.
- Normalize to −14 LUFS before mixing, then again after mixing.

## Music

- Generated locally with FFmpeg inside the mood's BPM (no licence risk).
- Sits at −19 dB under the voice. If you can hear the bed on a phone speaker,
  it is too loud.
- Silence is a valid choice for the first second; loudness must not dip.

## Blockers

| Missing | Behaviour |
|---|---|
| No profile | `blocked_no_profile`, nothing renders for production |
| No API key | `blocked_missing_voice` |
| Preview only (`MONTAGE_DZ_ALLOW_SILENT_VOICE=1`) | Correctly timed silence; status `silent_placeholder` |
