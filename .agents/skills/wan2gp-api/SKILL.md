---
name: wan2gp-api
description: Discover the live Wan2GP model catalog/schema and generate a video into a Backlot project through the server-side authenticated Wan2GP API.
---

# Wan2GP API

## Safety and readiness

- This tool only becomes available when the Backlot server explicitly sets `MONTAGE_WANGP_DIRECT_RENDER_ENABLED=1`, `WANGP_API_BASE_URL`, and `WANGP_API_TOKEN`. The token is server-only.
- The tool does **not** create, start, stop, or bill a RunPod Pod. Only use it when the user-selected GPU worker/session is ready and its time/cost controls are active. Do not treat the existing Studio template or a manually running Pod as an automatically managed Montage lease.
- Never retry `/generate` after an uncertain response. First inspect the returned job ID/status; duplicate generations can cost money.
- Never claim a final deliverable until the MP4 has been returned and the Montage project board can serve it.

## Model discovery

1. Call `wan2gp_api_video` with `operation="catalog"` and review the live model IDs and families.
2. Choose a model matching the approved pipeline and user-selected quality/speed settings; do not assume a model exists based on a previous Pod or documentation.
3. Call with `operation="schema"` and the exact `model_type` before building generation settings.
4. Use only supported setting names and values from that schema. The API performs final validation.

## Generation and artifact delivery

1. Confirm the prompt and media inputs have passed the pipeline's approval gate.
2. Call with `operation="generate"`, exact `model_type`, approved prompt, schema-backed settings, and an explicit MP4 `output_path` under the exact project folder. Prefer `projects/<project-id>/assets/video/<clip>.mp4` for intermediate shots and `projects/<project-id>/renders/final.mp4` only when the final edit is approved.
3. The API call is submitted once. Poll the returned Wan2GP job; do not create a second job on timeout.
4. On completion, the tool downloads and atomically writes the MP4 into the project. Verify the returned artifact path and technical playback/codec before advancing the pipeline checkpoint.
5. If the job fails, record the provider error and stage checkpoint. Do not silently switch model, provider, or CPU fallback.

## Boundaries

- RunPod API provisions infrastructure; Wan2GP API performs media generation. This tool only handles the Wan2GP part.
- Global Network Volume is model/checkpoint/runtime cache only. Customer source media, intermediate outputs, and final exports stay inside owner/project storage.
- GPU cost is controlled by the separate RunPod session/job controller. This skill does not imply that the GPU mode is production-ready.
