# Mốc 0 Hardware & Alignment Spike Report

**Date:** 2026-12-20  
**Hardware:** NVIDIA GeForce GTX 1660 SUPER (6,144 MiB VRAM, 5,045 MiB free at idle), Node `v24.22.1`, Python `3.12.10`  
**Composer:** `cartoon3d-composer/` (React 19 + Remotion `4.0.484` + `@remotion/three` + `@react-three/fiber@9` + `@react-three/postprocessing@3` + `n8ao` + `zod`)

## 1. Benchmark Measurements

### 1.1 `cartoon3d-composer/` 5s Render (`DioramaShort`, 1080×1920 @ 30fps, 150 frames)

| Metric | `--gl angle` | `--gl swangle` | Threshold / Target |
| :--- | :--- | :--- | :--- |
| Exit Status | `0` (success) | Cancelled at `180s` (timeout) | `0` |
| Wall-Clock Time | **12.09s** (Node render: `11.06s`) | `> 180s` | `<= 60s` (`angle`), `<= 120s` (`swangle` No-Go gate) |
| Peak GPU VRAM (`nvidia-smi`) | **3,511 MiB** / 6,144 MiB | N/A (CPU software WebGL) | `< 6,144 MiB` (no OOM) |
| Frame 75 `mean_luma` (Pillow `L`) | **112.226** | N/A | `>= 5.0` |

### 1.2 `ffprobe` Stream Info (`spike_5s_angle.mp4`)

- `codec_name`: `h264`
- `profile`: `High`
- `level`: `41` (`4.1`)
- `width` × `height`: `1080` × `1920`
- `pix_fmt`: `yuvj420p`
- `r_frame_rate`: `30/1`
- `nb_frames`: `150`
- `duration`: `5.000000`

### 1.3 Vietnamese VoiceStudio (`:3900`) + `faster-whisper` Alignment Check

- **VoiceStudio Endpoint:** `http://127.0.0.1:3900/generate` (`omnivoice` / `k2-fsa/OmniVoice` on CUDA), `clone` profile `a4081e70` (`QuangToan_test`, `Vietnamese`)
- **Source Text (18 words):** `"Hôm nay chúng ta cùng thử nghiệm hệ thống dựng video tự động bằng trí tuệ nhân tạo."`
- **Synthesized Audio:** `272,380` bytes (`audio/wav`), `5.67s` @ `24,000 Hz` mono
- **TTS + `POST /system/flush-memory` Time:** `77.93s` (includes initial model load; `flush-memory` returned `200`, `vram_after: 1.89 GB`)
- **Whisper Model:** `faster-whisper 1.2.1` (`small`, CPU `int8`), runtime `7.21s`
- **ASR Output (18 words):** `"Hôm nay chúng ta cùng thử nghiệm hệ thống dựng video tự động bằng chí tuệ nhân tạo."`
- **Word-Count Drift:** **0.00%** (`18` ASR words vs `18` source words)
- **Compatibility Note:** `faster-whisper 1.2.1` with `av 19.1.0` raises `TypeError: open() got an unexpected keyword argument 'metadata_errors'` when passing a file path directly to `model.transcribe()`. Passing a decoded 16 kHz `float32` NumPy array (or pinning `av<17`) avoids this cleanly.

## 2. Go / No-Go Decision

**Decision: GO — Lock `cartoon-3d` as default visual mode (`--gl angle`)**

- `--gl angle` rendered the 5s 3D diorama + `N8AO` + Vietnamese caption composition in **12.09s** (well under the `60s` gate), with **3,511 MiB** peak VRAM (no OOM) and **112.226** `mean_luma` (`>= 5.0`).
- `--gl swangle` exceeded `180s` (`> 120s`), so software WebGL fallback MUST NOT be used for production renders.
- `cartoon3d-composer/` is cleanly isolated on React 19; `remotion-composer/` (React 18) remains 100% untouched.
- **Locked `max_wall_time_minutes` for Task 13 (`pipeline_defs/storytelling-shorts.yaml`):** `30` minutes (within the `30–45` spec range; ~12s per 5s clip on `angle` scales to ~2.5–6 min for a 45–60s render, leaving ample margin for TTS, alignment, and multi-pass renders).
