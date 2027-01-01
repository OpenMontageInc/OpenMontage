---
name: orvado
description: Generate or edit images and videos through the Orvado gateway. Use for Kling 4.0/4.5, Seedance 2.0/2.5/2.6, MAGI-2, Runway Gen-4.5, GPT Image 2.5/2.6, or Nano Banana 2/2.1/3/Pro when one ORVADO_API_KEY should access multiple media model families.
---

# Orvado

Route complete productions through `image_selector` or `video_selector` with
`hosting_provider="orvado"` (or `preferred_tool="orvado_video"` /
`"orvado_image"`). Call `orvado_video` or `orvado_image` directly when the user
names Orvado or an exact Orvado model.

Set `ORVADO_API_KEY` (get one at https://orvado.dev/dashboard). Optionally set
`ORVADO_BASE_URL` to override the default `https://orvado.dev/v1`.

## Preflight every paid call

1. Read `tool.get_info()["model_catalog"]` for exact model IDs, durations,
   resolutions, and per-second/per-image rates.
2. Verify current pricing at https://orvado.dev/v1/pricing before a large batch.
3. Run with `dry_run=True` when you want local payload validation and a cost
   estimate before spending credits.
4. Pass `job_path` on long video runs so a polling timeout returns a resumable
   `resume_job` checkpoint instead of resubmitting a paid task.

## Video routes (`orvado_video`)

All video calls use `POST /v1/async/videos` with an `Idempotency-Key` header and
poll `GET /v1/async/videos/{id}` until completion.

| Family | Model IDs | Operations | Notes |
|---|---|---|---|
| Kling 4.0 | `kling-4.0`, `kling-4.0-flash` | text, image (first/last on `kling-4.0`) | 720p/1080p (`kling-4.0`), 720p (`kling-4.0-flash`, text-only) |
| Kling 4.5 | `kling-4.5-preview`, `kling-4.5-multi` | text, image (first/last) | 480p, 3-15s |
| Seedance 2.6 | `seedance-2.6`, `seedance-2.6-flash` | text, image, reference | 720p/1080p/4k (`2.6`), 4-30s, native audio, up to 4 images or 1 video + 1 audio |
| Seedance 2.5 | `seedance-2.5` | text, image (first/last) | 480p/720p/1080p, 4-30s, native audio |
| Seedance 2.0 | `seedance-2.0`, `seedance-2.0-fast`, `seedance-2.0-mini` | text, image (first/last) | 480p/720p (1080p/4k on `2.0`), native audio |
| MAGI-2 | `magi-2` | text, image, reference | 1080p, 4-30s, native audio, up to 4 images or 1 reference video |
| Runway | `runway-gen-4.5`, `runway-gen-4-turbo` | text/image (`4.5`), image-only (`4-turbo`) | 720p; `runway-gen-4-turbo` requires `reference_image_url` |

Dreamina-prefixed Seedance aliases (`dreamina-seedance-2-6-261215`, etc.) are
also accepted with identical specs.

Video reference inputs must be public `https://` URLs (`reference_image_url`,
`last_image_url`, `reference_image_urls`, `reference_video_urls`,
`reference_audio_urls`). Local file paths are rejected before network calls.

```python
orvado_video.execute({
    "prompt": "Slow dolly shot of a ceramic cup on linen, morning window light",
    "model": "kling-4.0",
    "duration": 5,
    "resolution": "720p",
    "aspect_ratio": "16:9",
    "job_path": "projects/demo/orvado_job.json",
    "output_path": "projects/demo/clip.mp4",
})
```

If polling times out, resume with the returned `resume_job` object instead of
submitting a new task.

## Image routes (`orvado_image`)

Generate uses `POST /v1/images/generations`; edit uses multipart
`POST /v1/images/edits` with `image[]` parts (up to 4 reference images, local
paths or `https://` URLs).

| Family | Model IDs | Controls |
|---|---|---|
| GPT Image 2.6 | `gpt-image-2.6-sunburst`, `gpt-image-2.6-flare` | `size` (e.g. `1024x1024`, `2048x2048`), `quality` (`auto`, `low`, `medium`, `high`), `n` (1-4) |
| GPT Image 2.5 | `gpt-image-2.5-sunburst`, `gpt-image-2.5-flare` | `size`, `quality`, `n` (1-4); token-billed |
| Nano Banana | `nano-banana-3`, `nano-banana-pro`, `nano-banana-2.1`, `nano-banana-2`, `nano-banana-2-lite` | `aspect_ratio`, `resolution` (`1k`, `2k`, `4k`), `output_format` (`png`), `n` (1-4) |

```python
orvado_image.execute({
    "prompt": "Studio product photo of matte ceramic tableware on warm stone",
    "model": "nano-banana-3",
    "aspect_ratio": "16:9",
    "resolution": "2k",
    "output_path": "projects/demo/frame.png",
})
```

## Result and failure contract

Invalid model IDs, unsupported operations, out-of-range durations/resolutions,
non-HTTPS video inputs, and over-limit edit references fail locally before any
API request is made. Never retry a paid submission automatically.
