# OpenChatCut → Backlot edit handoff

This first handoff imports an OpenChatCut rough cut into the active OpenMontage
`edit` approval gate. It does not create another project or advance the pipeline.

## User flow

1. Export the editor project from OpenChatCut as `.ccproj`.
2. In the matching Backlot project, open the `edit` checkpoint while it says
   `awaiting_human`, choose **Chọn file OpenChatCut**, and select that `.ccproj`.
3. Backlot reads only the package's first manifest line; media chunks, chat,
   API keys, and other package records are not uploaded. Review the JSON and
   choose **Lưu vào bước edit**.
4. Backlot converts the supported timeline, validates `edit_decisions`, and
   writes it with optimistic version checking. The checkpoint stays
   `awaiting_human`; the normal approval action is still required to proceed.

## Supported conversion

- One active timeline, one contiguous video track (`V1`), no gaps, overlap, or
  transitions.
- Video, image, GIF, and SVG clips.
- Clip source must resolve to an existing asset in Montage's
  `asset_manifest.json`, first by asset ID and then by a unique source filename.
- The existing proposal-locked render runtime and other edit metadata are kept.

Audio, text/graphics, multiple video tracks, transitions, ambiguous/missing
media, and unsupported clip types are rejected instead of silently dropped.
This adapter does not copy media: the source assets must already belong to the
Montage project. The API accepts only same-origin authenticated Backlot writes,
checks project ownership, schema, the edit approval gate, and the current
artifact hash. It also preserves proposal-locked render/runtime fields during
manual JSON edits and rejects symlinked artifact paths.
