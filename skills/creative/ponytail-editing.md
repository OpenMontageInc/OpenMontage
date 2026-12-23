# Ponytail Editing - Low-Cost Clip Cuts

## When to Use

Use this skill for fast, repeatable short-form cuts from long-form source footage.
Ponytail editing prioritizes the hook, clean boundaries, and low-cost local post.

## Workflow

### 1. Extract Candidate Segments

Use `transcriber` for speech timestamps and `scene_detect` for visual boundaries.
Rank candidates only if they meet all conditions:

- the clip starts with a complete, immediate hook;
- the clip makes sense without prior context;
- the clip has a single clear takeaway;
- the end lands on an outcome or clean sentence.

### 2. Tighten The Cut

Use `ponytail_cut` to render the approved transcript-timed candidates as a batch.
Provide a stable `clip_id`, `start_seconds`, and `end_seconds` for every approved
candidate; the tool writes one MP4 per candidate and reports partial failures.
It does not invent clip choices or claim virality.

Use the lower-level tools for cases the batch cutter does not cover:

- `video_trimmer` for exact in/out cuts;
- `silence_cutter` to remove pauses or mark silence-only segments;
- `subtitle_gen` for clip-relative word captions;
- `video_compose` for vertical reframing and overlays.

### 3. Optimize Cost

Before cutting:

- prefer 30-60 second self-contained clips;
- cut at transcript boundaries, never in the middle of a word;
- batch shared subtitle and brand assets;
- use local FFmpeg tools before paid editing services.

### 4. Produce Variants

For each winner, produce only the required platform variants:

- 9:16 for Shorts/Reels/TikTok;
- 1:1 or 4:5 for feed posts;
- 16:9 for YouTube or desktop delivery.

## Quality Gate

- hook appears in the first 2-3 seconds;
- no setup longer than necessary;
- words are not clipped;
- no trailing silence;
- subtitles and safe zones are readable on mobile;
- every rendered file is independently watchable.
