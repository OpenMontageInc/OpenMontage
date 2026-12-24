---
name: pixeldojo
description: Generate and edit images or make short videos through PixelDojo in OpenMontage.
---

# PixelDojo

Check [provider setup](../../../docs/PROVIDERS.md#pixeldojo) and the user's
credit budget. Local references are uploaded to PixelDojo. Only use source
media the user has approved for upload.

Pass the following to `image_selector` for a still.

```json
{"preferred_tool":"pixeldojo_image","prompt":"A van by a lake at sunrise","output_path":"lake.jpg"}
```

For editing, add `"generation_mode":"edit"` and `"image_path":"lake.jpg"`,
change the prompt to describe the edit and choose a new filename.

Pass the following to `video_selector` to animate the still.

```json
{"preferred_tool":"pixeldojo_video","prompt":"The lake ripples","reference_image_path":"lake.jpg","duration":"3","output_path":"lake.mp4"}
```

Omit the reference for text-to-video. Verify the selected provider and
preview the file. Keep the returned job ID for recovery. To resume, call
the original provider tool with just `job_id` and a new `output_path`.
