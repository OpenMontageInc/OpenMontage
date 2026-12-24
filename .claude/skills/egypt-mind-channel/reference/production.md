# Production playbook — OpenMontage with the creator's voice and Arabic captions

Everything here sits **inside** the normal OpenMontage flow (`AGENT_GUIDE.md`: Rule Zero, preflight + provider menu,
both composition runtimes presented at proposal, director skills per stage, decision log, checkpoints, approval gates).
Where this file and a director skill seem to conflict, follow the director skill's process and apply this file's
channel-specific choices inside it; log the choice in `decision_log`.

## Defaults per episode
- **Pipeline:** usually `animated-explainer` (see the format → pipeline table in `episode-backlog.md`).
- **Output:** 1080×1920 (Reels/Shorts). Long YouTube: 1920×1080.
- **Runtime:** present Remotion and HyperFrames (hard rule). Recommend **Remotion** for explainers because its
  `CaptionOverlay` already supports RTL word-level captions; HyperFrames is a fit for kinetic-typography formats (One
  Sentence) once Arabic shaping is confirmed in a test frame.
- **Authoring mode:** templated is fine for the first technical test; propose atelier for hero episodes (creator opts in
  knowingly — more tokens).

## Stage notes

### research / proposal
- Research = the episode's verified facts in `research.md` + the script's fact-check block; do not re-research what is
  already verified unless something is flagged "verify".
- Proposal must include: narration = creator's recording (no TTS), caption plan (RTL + Arabic font), visual sources and
  licensing, music plan (per AGENT_GUIDE), runtime options.

### script
- The approved `channel/episodes/<NN-slug>/script-ar.md` **is** the script. Convert each beat into the pipeline's
  `script` artifact sections (narration text = the Arabic `الصوت` lines without reading marks; keep marks in
  `delivery_cues` for reference; visuals = `الشاشة` lines). Do not rewrite wording; if the schema needs changes, ask.

### assets — narration from the creator's recording (replaces TTS generation)
1. **Get the recording.** Either the creator attaches the audio file in chat, or uploads it to
   `channel/recordings/<NN-slug>.<ext>` on GitHub (Add file → Upload files) and you `git pull`. Copy it to
   `projects/<project-id>/assets/audio/narration_raw.<ext>`.
2. **Inspect it** with `lib/source_media_review.review_source_media()` (the reviewer treats skipping this as critical).
3. **Clean it** with the pipeline's audio tools / ffmpeg: convert to WAV 48 kHz mono, trim leading/trailing silence,
   light noise reduction if needed, loudness-normalize for social (~ −14 to −16 LUFS). Keep the raw file.
4. **Transcribe for timing** with `transcriber` (`language: "ar"`, `model_size`: `medium` or larger — `base` is weak on
   Egyptian Arabic). Use word timestamps.
5. **Caption words come from the script, timings from the recording.** Whisper spells dialect inconsistently, so align the
   script's words, in order, onto the transcript's word timings. If counts differ in a stretch, distribute that stretch's
   script words evenly across its segment time. Show the creator a short caption proof before rendering.
6. **Scene timing follows the voice.** Derive each beat's duration from where its lines fall in the recording, not from
   the script's estimated times.
7. **Decision log:** `category: "voice_selection"`, `subject: "Narration source"` → creator's own recording; list TTS
   providers in `options_considered` with `rejected_because: "channel rule: creator narrates in own voice"`.
8. Skip the TTS sample step; instead present the cleaned recording (duration, loudness) for approval.
9. If the take runs over ~95 s for a Reel: tell the creator which lines to cut and ask for a re-record, rather than
   speeding up audio.

### assets — visuals
- Prefer open/licensed images: Wikimedia Commons, open archives and other registry stock sources. Record source URL,
  author and license in the `asset_manifest`; collect credit lines for the video description.
- No film/TV/football-match footage or logos (animate instead). AI image generation only if configured **and** approved
  by the creator; AI images are illustrations — never present them as real photos or artifacts.
- On-screen labels in Arabic, Arabic-Indic digits; keep labels short (2–3 words).

### edit / compose — Arabic captions
- `CaptionOverlay`: `direction: "rtl"` (explicit, even though `auto` detects Arabic), `wordsPerPage` 3–4,
  `bottomOffset` ≈ 35% of frame height (above Reels UI), `wordSeparator: " "`.
- **Font:** the default caption font (Space Grotesk/Inter) has no Arabic glyphs. Load an Arabic font with
  `@remotion/google-fonts` (already a dependency) — candidates: Cairo, Tajawal, Noto Kufi Arabic, Readex Pro; the creator
  picks once (record in `channel/STATUS.md`) and it stays the channel font. Apply it to captions and on-screen labels.
- After the first render, sample frames and check: letters connected (not isolated), words in right-to-left order,
  nothing clipped, captions clear of platform UI. Fix before presenting.
- Music: subtle, instrumental, ducked under the voice; follow the AGENT_GUIDE music plan. The creator may choose no music.

### delivery
- The cloud container is temporary and `projects/` is gitignored: as soon as `renders/final.mp4` passes review, send it
  to the creator in chat. Also give the Arabic caption/hashtags and the image credit lines (for the description).
- Update `channel/STATUS.md` and the backlog status; commit + push the channel files (not `projects/`).

## Cloud-session notes
- Fresh containers need setup each time unless the environment has a setup script. After the first successful
  `make setup`, offer to save it as the environment's setup script (environment tools; the creator approves).
- Hosts this channel may need (request via the environment tools only when a request is actually blocked):
  `commons.wikimedia.org`, `upload.wikimedia.org` (images), `fonts.googleapis.com`, `fonts.gstatic.com` (Arabic font),
  `archive.org` (open footage), `www.julianjaynes.org` (to verify the 1979 essay), plus whatever the registry's stock
  tools list.
- Never put API keys in files; use the environment's credential flow if a paid provider is ever wanted.
