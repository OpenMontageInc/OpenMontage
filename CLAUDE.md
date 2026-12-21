# OpenMontage (`openmontage-cooking`)

**MANDATORY: Read [`AGENT_GUIDE.md`](AGENT_GUIDE.md) before responding to ANY user message.**

Do not act on the user's request until you have read `AGENT_GUIDE.md`.
It contains routing rules (including **Rule Zero — All Production Goes Through a Pipeline**) that determine your first action based on what the user asked.
Skipping it WILL cause you to take the wrong action.

## Phase 1 + Phase 2 Architecture (`openmontage-cooking`)

This workspace extends OpenMontage into a self-contained, zero-cloud-API-cost vertical `9:16` short-video production system:

- **Phase 1 (`cooking-asmr`):** Zero-TTS vertical `9:16` cooking ASMR recipes & food reels (`pipeline_defs/cooking-asmr.yaml`, `skills/pipelines/cooking-asmr/`) backed by local `muse2api` (`http://127.0.0.1:18610`), local `assets/bgm/` & `assets/sfx/` + FFmpeg, and `remotion-composer/` (React 18).
- **Phase 2 (`storytelling-shorts`, `beta` + Blueprint + Packaging):**
  - **Reference Video → Reusable Blueprint (`blueprints/<ref-slug>/`):** Extends `video_analysis_brief` via `blueprint_enricher` (thin wrapper on `video_analyzer`) + `hook_scorer` to extract reusable style/timing blueprints, generate 10 Vietnamese scripts (`ideas.json`), and run an explicit hook selection/regeneration gate.
  - **Storytelling Pipeline (`pipeline_defs/storytelling-shorts.yaml`):** Audio-first Vietnamese storytelling via local VoiceStudio (`http://127.0.0.1:3900`, `clone`-only) + `faster-whisper` + TTS ground-truth alignment validator, with two visual modes: `cartoon-3d` (`cartoon3d-composer/`, React 19 + Three.js + R3F v9 + `n8ao`) and `hybrid-2d` (Character Sheet + `muse2api_image` / `muse2api_video` + `remotion-composer/` `StoryShort916`).
  - **2-Phase `publish` Stage:** `skills/core/youtube-packaging.md` + `title_scorer` + `video_metadata` (`output/<project>/metadata.json`) — Phase 1 approves title/description/hashtags/tags/thumbnail brief; Phase 2 generates `thumbnail_bg.png` (English prompt) and `thumbnail.png` (Vietnamese text overlay via `thumbnail_compositor`).

## Dual-Language Rule (VI / EN)

- **Vietnamese (or user's chosen language):** User conversation, `ideas.json` (10 concepts), hooks, `script`, `publish_package.md`, and `thumbnail_text` overlays.
- **English ONLY (`muse2api_*`):** 100% of prompts sent to `muse2api_image` and `muse2api_video` (scene images, Character Sheet, video clips, `thumbnail_bg.png`) MUST be written in English.

## Code Navigation via graphify

Trước khi đọc nhiều file để tìm định nghĩa, caller/callee, hoặc luồng gọi xuyên file: kiểm tra `graphify-out/graph.json` có tồn tại chưa.
- Nếu có: ưu tiên `graphify def/callers/callees/chain/outline/tests` (tra cứu chính xác, vài dòng `file:line`) thay vì đọc nguyên file; dùng `graphify query "<câu hỏi>"` cho câu hỏi rộng kiểu "feature này chạy qua những file nào".
- Nếu chưa có hoặc đã cũ sau khi sửa nhiều code: chạy `/graphify . --update` (re-extract phần đổi, rẻ hơn build lại từ đầu).
- Graph hiện tại scope ở `tools/`, `skills/`, `schemas/`, `remotion-composer/`, `cartoon3d-composer/`, `tests/`, `pipeline_defs/` (không gồm `.agents/`, `.claude/` — các thư viện skill đóng gói sẵn).

## Workspace Directory Tree

```text
openmontage-cooking/
├── CLAUDE.md / AGENTS.md / CODEX.md / COPILOT.md / CURSOR.md / AGENT_GUIDE.md
├── docs/superpowers/{specs,plans}/
├── schemas/artifacts/           # video_analysis_brief (mở rộng metadata), video_metadata.schema.json, ...
├── pipeline_defs/               # cooking-asmr.yaml, storytelling-shorts.yaml (beta)
├── skills/
│   ├── INDEX.md                 # Đăng ký mọi skill mới Layer 2
│   ├── meta/                    # video-reference-analyst.md (mở rộng), reviewer.md, checkpoint-protocol.md
│   ├── core/                    # youtube-packaging.md (lõi chung cho stage publish), subtitle-sync.md
│   ├── cartoon-3d/              # Bible, acting/camera presets, style cards nội bộ cho 3D Cartoon
│   └── pipelines/
│       ├── cooking-asmr/        # idea..review + publish-director.md
│       └── storytelling-shorts/ # idea..review + publish-director.md
├── tools/
│   ├── analysis/                # blueprint_enricher.py (wrapper mỏng), hook_scorer.py (+ hook_formulas.json), title_scorer.py
│   ├── audio/                   # voicestudio_tts.py, tts_normalizer_vi.py, short_audio_mixer.py, cooking_audio_mixer.py
│   ├── graphics/                # muse2api_image.py, thumbnail_compositor.py
│   └── video/                   # muse2api_video.py, cooking_editor.py, remotion_overlay.py, cartoon3d_renderer.py
├── remotion-composer/           # React 18 — CookingShort916.tsx, StoryShort916.tsx, CaptionOverlay.tsx (GIỮ REACT 18)
├── cartoon3d-composer/          # React 19 + Three.js + R3F v9 + n8ao — DioramaShort/PaintedShort/CourtPBRShort
├── assets/
│   ├── bgm/  sfx/               # Kho nhạc & SFX local
│   ├── voices/                  # voice_catalog.json + 1 voice fixture tối giản để smoke-test 2C
│   └── 3d/                      # Props .glb / textures nội bộ cho cartoon3d-composer
├── blueprints/                  # Cache Video A tái sử dụng: <ref-slug>/{video_analysis_brief.json, ideas.json, keyframes/}
├── projects/                    # Workspace chạy pipeline & checkpoints (Backlot đọc từ đây)
├── output/                      # <project>/{final.mp4, metadata.json, publish_package.md/.json, thumbnail_bg.png, thumbnail.png}
└── tests/                       # Full suite (218+ files, contracts, fixtures/vietnamese_hooks_golden.json)
```

## Behavioral Rules (`https://github.com/multica-ai/andrej-karpathy-skills`)

1. **Think Before Coding:** Do not assume silently; state assumptions explicitly; present multiple interpretations when requirements are ambiguous; push back with simpler alternatives when appropriate; stop and ask immediately when uncertain.
2. **Simplicity First:** Write the minimum code that solves the exact requirement; avoid speculative engineering, premature abstractions for one-off code, or impossible-edge-case scaffolding; pass the Senior Engineer Test.
3. **Surgical Changes:** Touch only files and lines required by the task; match existing repo style; clean up unused imports/variables/helpers introduced by your own changes without modifying unrelated existing dead code; every diff line must trace back to the request.
4. **Goal-Driven Execution:** Convert every task into verifiable criteria (write failing test first → implement to pass; refactor → tests pass before and after); break work into `Step -> verify: [check]`.
5. **Trivial Tasks Exemption:** For obvious small fixes (typos, single-line tweaks), use common sense instead of heavy ceremony.

There are no workflow instructions in this file. All production workflow instructions are in `AGENT_GUIDE.md`.
