---
name: beatapi
description: Generate or edit videos and images through BeatAPI (`beatapi_video` and `beatapi_image`). Use for Muse Video 2 ($0.01/s 720p with native audio, scenes, and up to 20 multimodal references), Seedance 2.6 (up to 4K), HappyWan (4-45s), Muse Image 2 ($0.008/image), and Nano Banana 3 (1K-8K, transparent PNG, upscale, and layer decomposition) with one BEATAPI_API_KEY.
---

# BeatAPI

Use `image_selector` or `video_selector` in full pipelines, or call
`beatapi_image` / `beatapi_video` directly when the user requests BeatAPI or an
exact BeatAPI model. Never silently substitute another provider when BeatAPI
fails or is unconfigured.

Set `BEATAPI_API_KEY` (get one at https://beatapi.io/dashboard/apikeys).
Optional: set `BEATAPI_BASE_URL=https://api-asia.beatapi.io` if requests to
`https://api.beatapi.io` time out from Asia.

## Preflight every paid call

1. Read `tool.get_info()["model_catalog"]` before selecting a model or parameter.
   Do not guess model IDs, resolutions, aspect ratios, or duration limits.
2. Run `tool.estimate_cost(inputs)` or pass `dry_run: true` to validate the
   merged request (including any `provider_params`) without uploading files or
   creating a billable task.
3. Announce the tool (`beatapi_video` / `beatapi_image`), exact `model`,
   request count, and estimated USD cost to the user before spending money.
   Reconfirm live rates at https://beatapi.io/pricing before large batches.
4. Pass local file paths via `*_path` / `*_paths` inputs when convenient; the
   tool uploads them natively to BeatAPI `POST /v1/files`.
5. Save generated outputs inside the active `projects/<project-id>/` directory
   and inspect every delivered file before advancing the pipeline.

## Video models (`beatapi_video`)

| Model | Operations | Limits | Published rate (USD) |
|---|---|---|---|
| `muse-video-2` (default) | `text_to_video`, `reference_to_video`, `video_edit`, `video_extend` | 720p; 4–30s (or up to 10 `scenes` totaling ≤300s); native audio; up to 20 total refs (20 images / 5 videos / 5 audios); no first/last frames | $0.01/sec |
| `seedance-2.6` | `text_to_video`, `image_to_video`, `first_last_frame_to_video`, `reference_to_video`, `video_edit`, `video_extend` | 720p / 1080p / 4K; 4–30s; native audio; up to 2 frames or 30 images / 10 videos / 10 audios | 720p $0.196281/s; 1080p $0.484623/s; 4K $0.78165/s (v2v adds reference video seconds) |
| `happywan` | `text_to_video`, `image_to_video`, `first_last_frame_to_video`, `reference_to_video`, `video_edit`, `video_extend` | 480p / 720p / 1080p; 4–45s; native audio; up to 2 frames or 50 images / 10 videos / 10 audios | 480p $0.0353/s; 720p $0.0706/s; 1080p $0.1412/s (output + reference video seconds) |

Example call:

```python
beatapi_video.execute({
    "prompt": "Slow dolly-in across a rain-slick Tokyo alley at dusk, warm lantern reflections, soft rain ambience.",
    "model": "muse-video-2",
    "duration": 8,
    "aspect_ratio": "16:9",
    "resolution": "720p",
    "job_path": "projects/demo/jobs/shot_01.json",
    "output_path": "projects/demo/clips/shot_01.mp4",
})
```

For `seedance-2.6` and `happywan` calls that include `reference_videos`, pass
`reference_video_seconds` so preflight `estimate_cost()` includes input video
seconds.

Do not clamp invalid `duration`, `resolution`, or `aspect_ratio`. Invalid values
fail closed before billing with the model's allowed choices.

## Image models (`beatapi_image`)

| Model | Modes | Limits | Published rate (USD) |
|---|---|---|---|
| `muse-image-2` (default) | `generate`, `edit` | Fixed size (`auto`, `1:1`, `16:9`, `9:16`, `4:3`, `3:4`); up to 10 reference images | $0.008/image |
| `nano-banana-3` | `generate`, `edit`, `upscale`, `decompose` | 1K / 2K / 4K / 8K; up to 14 images; `background: "transparent"` (PNG); `upscale: true` (2K/4K/8K, no prompt); `layers: true` (1K/2K PNG layers) | Token-billed; estimated 1K $0.022848, 2K $0.034272, 4K $0.077112, 8K $0.231336/image |

Example call:

```python
beatapi_image.execute({
    "prompt": "Editorial studio product photo of a matte ceramic pour-over kettle on travertine stone.",
    "model": "muse-image-2",
    "aspect_ratio": "16:9",
    "output_path": "projects/demo/frames/hero.png",
})
```

## Paid-job idempotency and resume

- Both tools set `RetryPolicy(max_retries=0)` and never retry a paid `POST`.
- If a submission POST times out without a response, the tool returns
  `data.outcome_unknown = true` with `data.idempotency_key`. Do not resubmit
  blindly; check BeatAPI task history first.
- If polling times out or downloading fails after the task was accepted, the
  result includes `data.task_id` and `data.resume_job` (and writes `job_path`
  when set). Recover without paying twice by calling the same tool with
  `resume_job`:

```python
beatapi_video.execute({
    "resume_job": previous_result.data["resume_job"],
    "poll_timeout": 1200,
    "output_path": "projects/demo/clips/shot_01.mp4",
})
```

## Provenance

Every successful `ToolResult` records `data.provider`, `data.model`,
`data.task_id`, `data.request_id`, `data.request`, `data.source_url`,
`data.usage`, `data.cost_status`, `data.estimated_cost_usd`, `data.resume_job`,
and `artifacts`. Preserve these fields in project manifests for reproducibility
and billing reconciliation.
