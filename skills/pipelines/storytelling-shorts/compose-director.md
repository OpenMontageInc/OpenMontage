# Compose Director — Storytelling Shorts Pipeline

## When To Use

You have `edit_decisions` and `asset_manifest`. This stage mixes the final `48kHz` stereo audio track via `short_audio_mixer` and assembles `output/<project>/final.mp4` according to `render_runtime` and `visual_mode`.

## Runtime Routing (MANDATORY)

Read `render_runtime` from `brief.metadata` / `decision_log`:
- **`render_runtime = "remotion"` (default):**
  - **`cartoon-3d`:** Concatenate the rendered scene MP4s via `cartoon3d_renderer` (`mode="concat_scenes"`, which runs `concat_scenes_safe` with normalized timestamps) to an intermediate video-only file `projects/<project>/renders/concat_video.mp4`, then mux it with the mixed `48kHz` stereo AAC track (`projects/<project>/audio/final_mix.m4a`) via FFmpeg to produce `output/<project>/final.mp4`.
  - **`hybrid-2d`:** Composite scenes, `words.json` Vietnamese word-level captions, and mixed audio (`projects/<project>/audio/final_mix.m4a`) through Remotion `StoryShort916` via `story_short_renderer` -> `output/<project>/final.mp4`.
- **`render_runtime = "hyperframes"`:** If the user explicitly selected `HyperFrames` at `idea`, render the HTML/GSAP composition with the mixed `48kHz` stereo audio (`projects/<project>/audio/final_mix.m4a`) to `output/<project>/final.mp4` (note: `DioramaShort`/`StoryShort916` parity requires custom HTML/Three.js scenes).

## Process

### 1. Mix Audio at `48kHz` Stereo (`short_audio_mixer`)

Combine VoiceStudio `voice.wav`, mood-matched `assets/bgm/<bgm_mood>/`, and per-scene `sfx_cues` using `short_audio_mixer` (outputs AAC `.m4a`):

```python
short_audio_mixer.execute({
    "total_duration": total_duration_sec,
    "output_path": "projects/<project>/audio/final_mix.m4a",
    "mood": bgm_mood,
    "voice_path": "projects/<project>/audio/voice.wav",
    "sfx_cues": sfx_cues_list,
})
```

### 2. Assemble `output/<project>/final.mp4`

- **`cartoon-3d`:** Run `cartoon3d_renderer` (`mode="concat_scenes"`) to invoke `concat_scenes_safe` -> `projects/<project>/renders/concat_video.mp4` (video-only), then mux `final_mix.m4a` with FFmpeg:

```python
cartoon3d_renderer.execute({
    "mode": "concat_scenes",
    "scene_paths": rendered_scene_paths,
    "output_path": "projects/<project>/renders/concat_video.mp4",
    "work_dir": "projects/<project>/work/concat",
})
```

```powershell
ffmpeg -y -i projects/<project>/renders/concat_video.mp4 -i projects/<project>/audio/final_mix.m4a -map 0:v:0 -map 1:a:0 -c:v copy -c:a copy -shortest -movflags +faststart output/<project>/final.mp4
```

- **`hybrid-2d`:** Run `story_short_renderer` (`StoryShort916`) with `scenes`, `words`, and `audio_path="projects/<project>/audio/final_mix.m4a"` -> `output/<project>/final.mp4`:

```python
story_short_renderer.execute({
    "scenes": hybrid_scenes,
    "words": aligned_words,
    "audio_path": "projects/<project>/audio/final_mix.m4a",
    "captions_enabled": True,
    "output_path": "output/<project>/final.mp4",
})
```

### 3. Quality Gate

- `output/<project>/final.mp4` exists, is non-empty, and has `48kHz` stereo audio.
- Write `render_report` artifact and auto-proceed (`human_approval_default: false`) to `review`.
