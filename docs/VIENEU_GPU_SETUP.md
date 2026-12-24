# VieNeu-TTS GPU integration handoff

## What is wired in Montage

- `tools/audio/vieneu_tts.py` calls VieNeu v3 Turbo's OpenAI-compatible `POST /v1/audio/speech` endpoint and writes WAV into the project output path.
- The Backlot form offers VieNeu as a voice choice. The server-side preflight requires a healthy `/health` endpoint before queueing a Topic B-roll job.
- The worker only exposes `vieneu_tts` when VieNeu is selected. It does not quietly switch to Piper.
- `VIENEU_API_BASE_URL` and optional `VIENEU_API_KEY` are server-side settings. Never pass them from the browser or store them in project artifacts.

## What still needs a GPU/server

VieNeu v3 Turbo is a separate TTS service, not a Wan2GP model or a replacement for Wan2GP's LTX/Z-Image/ACE-Step models. On a GPU worker, the upstream repository documents either starting `python -m apps.openai_speech` from a source checkout or using its Docker Compose `api-gpu` profile. Montage then calls that service over a private network URL. Upstream API endpoints include `/health` and `/v1/audio/speech`.

The image/version, GPU template startup command, persistent model/cache path, Global Volume mount, private networking/auth, and shutdown lifecycle have not been configured or validated yet. Do not claim the shared volume contains VieNeu weights just because it exists. Before any Pod is rented, confirm the RunPod template and the service cache path, persist the model cache on the Global Volume, and set these two env values only in the private Backlot server environment.

## Model and voice defaults

- Model: `vieneu-v3-turbo` (open-source v3 Turbo; Apache-2.0 upstream).
- Preset voice: `Hải Đăng` by default. Select only a preset voice name confirmed by the deployed service.
- Do not use v4 as a self-hosted model: upstream marks it proprietary/API-only.
- The adapter currently emits full WAV responses; streaming/batching are not yet integrated into Montage's asset pipeline.
- GPU costs are owned by the GPU job/lease manager. The TTS adapter does not invent a zero-cost estimate.

## Verification required after deployment

1. Health check works from the Backlot worker over the private network.
2. `/v1/audio/speech` accepts the pinned model, selected preset voice, and `response_format: wav`.
3. Generated WAV is valid, 48 kHz as expected, and saved under the current project's audio assets.
4. Listen for Vietnamese pronunciation, clipped or silent audio, timing, and subtitle sync.
5. Measure cold-start/download time, warm inference time, peak VRAM, and lease cost before enabling customer-facing GPU jobs.
