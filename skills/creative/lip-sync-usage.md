# Lip Sync Usage for OpenMontage

> Sources: Wav2Lip paper (Prajwal et al. 2020), Wav2Lip-GAN documentation, OpenMontage
> `tools/lip_sync.py` implementation

## Quick Reference Card

```
DEFAULT MODEL:    wav2lip (faster, good sync accuracy)
HIGHER QUALITY:   wav2lip_gan (better visual quality, slower)
FACE PADDING:     [0, 10, 0, 0] (top, bottom, left, right)
INPUT:            Video with visible face + audio to sync to
RESIZE FACTOR:    1 = full res (best), 2 = half res (recommended for drafts)
KEY RULE:         Use lip_sync for VIDEO input; use talking_head for PHOTO input
```

## When to Use lip_sync

Lip sync is a **post-production** step. Use it after generating replacement audio.

- **Dubbing / localization** -- replace original speech with translated audio and match lips
- **Audio replacement** -- re-record narration and sync to existing video
- **Voice-over correction** -- fix mismatched audio/video timing
- **NOT for photo-to-video** -- use the `talking_head` tool instead

## CRITICAL DISTINCTION -- lip_sync vs talking_head

| | `lip_sync` | `talking_head` |
|---|---|---|
| **Input** | Existing VIDEO + new audio | Still PHOTO + audio |
| **Output** | Video with synced lips | New video from photo |
| **Use Case** | Dubbing, audio replacement | Avatar generation, spokesperson |

**Decision rule:** If you already have video footage of the person speaking, use `lip_sync`. If you only have a photograph and want to make it talk, use `talking_head`.

## Model Selection Guide

| Model | Quality | Speed | Best For |
|-------|---------|-------|----------|
| `wav2lip` | Good lip sync, may blur chin | Faster | Quick dubbing, drafts |
| `wav2lip_gan` | Better visual quality around mouth | Slower | Final renders, close-ups |

**Decision rule:** Use `wav2lip` for iteration and drafts. Switch to `wav2lip_gan` for final renders or any shot where the face is prominent (close-ups, medium shots). The quality difference is most visible in the mouth and chin region.

## Input Requirements

- Video must contain a clearly visible face throughout
- Face should be front-facing or at most 30-degree angle
- Minimum face size: ~100px across
- Audio should be clean speech (not music or noise)
- Audio length should roughly match video length (within 10%)

## Face Padding

Face padding controls how much area around the detected face is included in the sync region. Format: `[top, bottom, left, right]`.

| Scenario | Padding | Reason |
|----------|---------|--------|
| Default talking-head shot | `[0, 10, 0, 0]` | Works for 90% of footage |
| Chin being cut off | Increase index 1 (bottom) | Extends the mask below the chin |
| Forehead getting cropped | Increase index 0 (top) | Extends the mask above the forehead |
| Face off-center in frame | Adjust indices 2, 3 (left, right) | Compensates for lateral offset |

Keep left/right at 0 unless the face is noticeably off-center in the frame.

## Resize Factor

| Value | Resolution | Quality | Speed | Use Case |
|-------|-----------|---------|-------|----------|
| 1 | Full | Best | Slowest | Final renders |
| 2 | Half | Good | Faster | Drafts, iteration |
| 3+ | Reduced | Degraded | Fastest | Quick previews only |

**Recommendation:** Use `resize_factor=2` during iteration, `resize_factor=1` for final output.

## Common Workflows

### 1. Localization Dubbing

Translate a video into another language with matched lip movements.

```
transcriber(video) --> transcript
  --> translate script to target language
--> tts_selector(translated_script, target_language_voice)
  --> lip_sync(original_video, translated_audio)
```

### 2. Audio Re-Record

Replace narration audio and re-sync the speaker's lips.

```
new_audio_recording
  --> lip_sync(original_video, new_audio)
  --> face_enhance (post-sync cleanup)
  --> compose
```

### 3. Multi-Language Output

Produce multiple language versions from a single source video.

```
source_video
  --> lip_sync(source_video, english_audio)   --> english_output
  --> lip_sync(source_video, spanish_audio)   --> spanish_output
  --> lip_sync(source_video, french_audio)    --> french_output
```

Keep the original video as the source for each language -- do not chain lip_sync outputs.

## Quality Checklist

Before moving to the compose stage, verify each lip_sync output:

- [ ] **Lip movements match the new audio naturally** -- no desync or lag
- [ ] **No visual artifacts around the mouth/chin area** -- no blurring, smearing, or color mismatch
- [ ] **Face region blends seamlessly with the rest of the frame** -- no visible boundary
- [ ] **No temporal flickering between frames** -- smooth frame-to-frame transitions
- [ ] **Audio-visual sync is tight** -- no perceptible delay between mouth movement and sound

## Applying to OpenMontage

When using the `lip_sync` tool in post-production:

1. **Generate the replacement audio FIRST** (`tts_selector`, `elevenlabs_tts`, `openai_tts`, or `piper_tts`), then lip sync -- lip_sync requires finished audio as input
2. **Use `wav2lip` for drafts and iteration, `wav2lip_gan` for final renders** -- save processing time during the creative loop
3. **Apply `face_enhance` AFTER lip_sync, not before** -- lip_sync modifies the face region, so enhancing before sync is wasted work
4. **For localization workflows, keep the original video as source** and sync each language separately -- never chain lip_sync outputs
5. **Check that audio length matches video length before syncing** -- trim or pad audio if needed to stay within 10% of video duration
6. **Face padding `[0, 10, 0, 0]` works for 90% of talking-head footage** -- only adjust if you see cropping artifacts
7. **For close-up shots, always use `wav2lip_gan`** -- the quality difference is visible at this framing

## Stylized / Animated Characters via fal.ai (field-tested 2026-12-18)

Tested on a stylized 3D character with a full beard and thick moustache, on one 4-second close-up line that includes a chuckle, then used for 11 production shots. All endpoints run through an existing `FAL_KEY`. They were not wrapped as registry tools at the time of testing, which is why a registry preflight reported lip-sync as unavailable (see `skills/meta/capability-extension.md` → "Hosted-model gaps"). Video and audio inputs must be HTTPS URLs: upload local files to fal storage first, because data URIs are rejected for video. Re-check prices with the fal pricing API before use.

| Endpoint | Price (fal pricing API, Dec 2026) | Result |
|---|---|---|
| `heygen/avatar-6/turbo/image-to-video` | $0.05/s at 1080p | **Best by eye; used for all 11 on-screen speech shots.** Generated from a still keyframe plus speech audio. Clear, articulated mouth movement and a natural laugh; identity, set and lighting preserved. Does not perform prop actions or large gestures: plan an i2v tail for those (`composite` method in `skills/creative/character-shot-production.md`). |
| `heygen/avatar-6/turbo/ref-video-to-video` | same | **Rejected by the provider** for a stylized character: it was classified as a "real person" and identity verification was required, which this mode does not offer. Use image-to-video. |
| `fal-ai/latentsync` | $0.005/s, ~$0.20 minimum per call | Good. Visible mouth movement on an existing video, mostly in time. |
| `fal-ai/heygen/v3/lipsync/precision` | $0.10/s | **Poor for this use**: the mouth barely moves under the moustache. Built for dubbing: the input video must contain an audio track *with speech* (it returns 422 otherwise). The workaround is to mux the target line into the input video. |
| `fal-ai/sync-lipsync/v2` (lipsync-2) | ~$0.05/s | Weak: tiny, unsynced movement. |
| `fal-ai/kling-video/lipsync/audio-to-video` | $0.014/s, rounded up to 5 s | Weak: the mouth keeps moving in pauses and drifts from the text. |

**Audio prep for avatar shots.** Feed the *final* line: apply the same tempo change as the edit (for example `atempo=1.05`) and pad with silence to the beat length (`apad=whole_dur=<beat seconds>`). The avatar clip then drops into the timeline without retiming.

**Decide early.** Whether a character speaks on screen with a visible mouth belongs in the proposal and scene plan, not the asset stage. In the field test, speech shots first generated with an i2v model (which mouths words on its own) were regenerated with Avatar 6 once lip-sync turned out to be available. That cost about a third of the budget.

**Measurement caveat.** A frame-by-frame correlation between mouth darkness and audio loudness measures *timing*, not *visibility*. HeyGen precision scored the highest correlation (0.76) while its mouth barely moved. Always also check how far the mouth opens during speech compared with silence, compare all candidates on the same keyframe and audio in one batch, and let the human judge the final pick by eye.
