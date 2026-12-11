---
name: openrouter-media
description: Generate and edit images and synthesize narration speech via OpenRouter (`openrouter_image` and `openrouter_tts`).
---

# OpenRouter Media Tools (`openrouter_image`, `openrouter_tts`)

Both tools are opt-in and require `OPENROUTER_API_KEY`. When `FAL_KEY` is also configured, selectors keep `flux_image` and `fal_elevenlabs_tts` ranked first unless you pin `preferred_tool` (`"openrouter_image"` / `"openrouter_tts"`) or `hosting_provider: "openrouter"`.

## Image generation & edits (`openrouter_image`)

- Endpoint: `POST https://openrouter.ai/api/v1/images`
- Default model: `black-forest-labs/flux.2-pro`
- Supports `aspect_ratio`, `resolution`, `size`, `quality`, `background`, `output_format`, `n`, `seed`, and `provider_routing`.
- Reference images (`image_path`, `image_paths`, `image_url`, `image_urls`) are forwarded via `input_references` (local files are encoded inline as base64 data URLs).
- Paid requests are never retried (`max_retries=0`).

## Speech synthesis (`openrouter_tts`)

- Endpoint: `POST https://openrouter.ai/api/v1/audio/speech`
- Default model / voice: `hexgrad/kokoro-82m` / `af_heart`
- Supports `model_id`, `voice_id`, `instructions`, `speed`, `output_format` (`mp3`, `wav`, `pcm`), `with_timestamps` (writes `<output>.alignment.json`), and `provider_routing`.
