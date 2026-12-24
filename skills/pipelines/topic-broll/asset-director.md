# Asset Director — Topic B-roll Pipeline

## Goal

Find, inspect and document usable footage for every storyboard scene.

## Process

1. Run preflight and inspect `direct_clip_search.get_info()` / `source_summary()` in the isolated runner. Public adapters (Archive.org, Wikimedia Commons, NASA, NARA, Library of Congress, and other available no-key sources) count as configured sources; user-uploaded footage is optional whenever at least one video adapter is available. If the tool registry cannot load, report the concrete import/permission error instead of concluding that the customer must upload footage. A failed search for one topic is a scene-level coverage gap, not proof that no source is configured.
2. Search the approved scene queries with direct clip search. For a named person or event, try exact-name/event queries first; then try a clearly labeled contextual alternative only if the scene plan permits illustrative B-roll. Keep candidate counts small for the first pass and save under the project workspace.
3. Run `scene_detect` on each downloaded candidate, then `video_understand` with `model=qwen3-vl`, `mode=describe`, and at most 3 scene-guided sample frames per candidate to summarize visible content. Sampling chooses frames from different detected shots; it does not inspect every frame continuously. Search text or a model caption is not proof that a clip depicts a named person/event; flag uncertain matches and never label generic context footage as Trump footage, for example.
4. For clips with speech, run `transcriber` on the clip using the local Whisper small model and preserve segment timestamps. Use transcript timing to align narration/captions and flag useful spoken quotes; Whisper transcribes speech, it does not classify all non-speech sounds or verify visual identity.
5. Present candidates with thumbnail, source, original URL, license/provenance, duration, detected scenes, transcript excerpts and scene mapping. Wait at the asset approval gate.
6. For uploaded user footage, use `video_understand`, `transcriber`, `video_analyzer`, `scene_detect` and `frame_sampler`; retain scene timecodes and user-provided rights declaration.
7. Do not download arbitrary YouTube/TikTok clips or use them as assets. A reference URL may guide style analysis only. Require explicit permission or an appropriate license before using a third-party source.
8. If no suitable footage exists, mark the scene as a gap and offer: customer upload, a source with appropriate rights, or an explicitly approved non-literal visual. Never silently substitute. Do not proceed to render with required scenes empty.
9. Store selected source IDs/URLs, transcript timestamps and license details in the asset manifest.

## Quality Bar

- Every final scene has an approved clip or a recorded approved fallback.
- Scene-to-footage matching is driven by the approved narration and storyboard; it is not a general video-understanding model.
- The rights/provenance record travels with the asset.
- Specific people, places and events are human-verified before the edit is approved.
