---
name: vieneu-tts
description: Generate Vietnamese narration using the configured self-hosted VieNeu-TTS v3 Turbo API. Use only when the user selected VieNeu or the GPU profile explicitly routed narration to it.
---

# VieNeu-TTS narration

- Use the `vieneu_tts` tool and the configured private `VIENEU_API_BASE_URL`; never expose its URL or optional bearer credential in browser code or artifacts.
- Use the open-source v3 Turbo model identifier `vieneu-v3-turbo` and a preset voice (default `Hải Đăng`) unless the user selected another available preset. Do not describe proprietary v4 as self-hosted.
- Send only the approved narration text. Save the response as WAV under the current project's audio assets and inspect/listen for pronunciation, clipping, silence, and duration before accepting it.
- Do not request or use voice cloning in this tool. A custom voice requires a separate rights/consent workflow.
- If the health check or API call fails, report VieNeu as unavailable and stop that route. Do not silently substitute Piper, another provider, or a different model.
- The GPU worker/server must provide its own model cache and deployment lifecycle. A configured API URL does not prove model weights are cached or that GPU inference has been benchmarked.
