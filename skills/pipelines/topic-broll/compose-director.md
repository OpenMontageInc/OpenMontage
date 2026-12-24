# Compose Director — Topic B-roll Pipeline

## Goal

Render and verify the approved short-form edit.

## Process

1. Read the approved `edit_decisions`, asset manifest and script. Use the configured `video_compose` runtime; do not silently switch composition engines.
2. Render at the approved vertical profile (default 9:16) and include narration, captions and approved music.
3. Save all outputs inside `projects/<project-id>/renders/` and write the canonical `render_report`.
4. Verify the output exists, duration and dimensions match the brief, and media can be decoded. Inspect a preview for caption clipping, black gaps and audio sync.
5. If validation fails, report the concrete failure and retry only after correcting the cause. Never mark a missing output complete.

## Quality Bar

- Render is playable, correctly framed, captioned and intelligible.
- The report lists warnings and the exact output path.
