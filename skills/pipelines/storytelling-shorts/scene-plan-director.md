# Scene Plan Director — Storytelling Shorts Pipeline

## When To Use

You have an approved `script` (`45–90s`, `10–16` narrative beats). This pipeline is **audio-first**: you MUST generate the VoiceStudio narration audio and extract word-level timestamps BEFORE finalizing scene durations and visual plans.

## Process

### 1. Audio-First TTS Generation (`voicestudio_tts`)

Generate the full Vietnamese narration via local VoiceStudio (`http://127.0.0.1:3900`, `clone`-only) and free VRAM immediately with `flush_after=True` (`/api/flush-memory`):

```python
voicestudio_tts.execute({
    "text": full_narration_text,
    "output_path": "projects/<project>/audio/voice.wav",
    "voice": locked_voice_id,
    "language": "vi",
    "flush_after": True,
})
```

### 2. Word-Level Alignment (`faster-whisper` + `vi_alignment`)

Run `faster-whisper` transcription on `voice.wav` and validate word-level timestamps against the normalized Vietnamese script using `vi_alignment` (`lib/vi_alignment.py` / `skills/core/subtitle-sync.md`).
- Confirm every beat's exact `start_sec` and `end_sec` from the aligned word timestamps.
- Save aligned `words` JSON to `projects/<project>/audio/words.json`.

### 3. Plan `10–16` Beat-Synced Scenes

Map the aligned beats into `10–16` scenes whose durations sum to the exact `voice.wav` duration (plus optional `0.5–1.5s` tail pad):
- **`cartoon-3d` mode:** First inspect `cartoon3d-composer/src/engine/library/catalog.json` (Lookup-First Asset Library) to reuse existing `.glb` or procedural `assetId`s. Specify per-shot `StoryShort3D` plan (`story_spec.json` with `worldPreset` / `customSetId`, `lightingPreset`, `shots[].props[]`, camera recipe, `Stickman3D` action/expression, `vfxEvents`, and `sfx_cues`; legacy `DioramaShort` / `PaintedShort` / `CourtPBRShort` remains available for single-scene tests).
- **`hybrid-2d` mode:** Specify per-scene `asset_type` (`image` or `video`), `duration_sec`, `sfx_cues`, and **100% English visual prompts** (Dual-Language Rule: every prompt sent to `muse2api_image` / `muse2api_video` MUST be written in English, even though the narration is Vietnamese).

### 4. Quality Gate

- `voicestudio_tts` ran with `flush-memory` (`flush_after=True`) and `voice.wav` exists on disk.
- `faster-whisper` + `vi_alignment` produced verified word timestamps.
- `10–16` scenes align to TTS beat boundaries; all `hybrid-2d` prompts are in English.

---

## Gate Reminder (Binding)

This stage gates on human approval (`human_approval_default: true`). Write the `scene_plan` checkpoint with `status="awaiting_human"`, present the audio duration + scene timeline to the user, and **END YOUR TURN**.
