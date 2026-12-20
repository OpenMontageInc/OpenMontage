# Phase 2 (`openmontage-cooking`) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Upgrade `openmontage-cooking` from Phase 1 (`cooking-asmr` zero-TTS) to a 100% self-contained, `$0` external API short-form production system with reference-video blueprint reuse + 10 Vietnamese scored scripts (2A), typed `video_metadata` + 2-phase `publish` packaging with post-approval Vietnamese thumbnail compositing (2B), and the `storytelling-shorts` (`beta`) pipeline with VoiceStudio TTS + `cartoon3d-composer/` + `hybrid-2d` (2C).

**Architecture:** Track all work on a clean git branch `feat/phase2-blueprint-storytelling-package` off `main`, verify GTX 1660 SUPER 6GB rendering & Vietnamese alignment first via a short Mốc 0 Spike, then build in value order `Bước 0 -> Mốc 0 -> Mốc 2A -> Mốc 2B -> Mốc 2C`. Keep `remotion-composer/` untouched on React 18 (adding only `StoryShort916.tsx` without modifying `CookingShort916.tsx`) and isolate the React 19 + Three.js + R3F v9 + `n8ao` stack in `cartoon3d-composer/`. Reuse OpenMontage core contracts (`video_analysis_brief`, `video_metadata`, `decision_log`, `cost_log`, `lib/checkpoint.py`, Backlot, and all existing `tests/contracts/*`).

**Tech Stack:** Python 3.11+, `pytest`, `jsonschema`, `Pillow`, `faster-whisper`, `ffmpeg`/`ffprobe`, local loopback HTTP (`muse2api :18610`, `VoiceStudio :3900`), Node >= 22, Remotion 4 + React 18 (`remotion-composer/`), Remotion 4 + React 19 + Three.js + `@react-three/fiber@9` + `@react-three/postprocessing@3` + `n8ao` + `zod` (`cartoon3d-composer/`).

**Spec:** [`docs/superpowers/specs/2026-12-20-phase2-architecture-design.md`](../specs/2026-12-20-phase2-architecture-design.md)

## Global Constraints

- **100% self-contained in `openmontage-cooking`:** ZERO file paths, imports, or `.env` references pointing outside the repo (never reference `../video-factory` or `../.agents/skills`). Only loopback HTTP to `muse2api` (`127.0.0.1:18610`) and `VoiceStudio` (`127.0.0.1:3900`).
- **Zero external paid API cost (`0đ` default):** `budget_default_usd: 0.0`. Every `muse2api_*`, `voicestudio_tts`, `cartoon3d_renderer`, `remotion_overlay`, and `story_short_renderer` call records `cost_usd: 0.0` in `cost_log` with `metadata.compute_duration_sec` and `metadata.device`.
- **Dual-language rule (Hard Rule):** User-facing copy, `ideas.json` (10 scripts), hooks, scripts, descriptions, and `thumbnail_text` are in Vietnamese (or user-selected language). **100% of prompts sent to `muse2api_image` and `muse2api_video` MUST be in English.**
- **Branch & untracked hygiene:** Work exclusively on `feat/phase2-blueprint-storytelling-package` branched from `main`. Never stage or commit `_e2e_run/`, `assets/bgm/chill/temp_chill_bgm.wav`, or `assets/sfx/*/temp_*.wav`.
- **React 18 preservation:** Do not upgrade React/Remotion in `remotion-composer/package.json` and do not modify `remotion-composer/src/CookingShort916.tsx`.
- **OpenMontage contract compliance:** Every new `BaseTool` uses PascalCase without a `Tool` suffix, declares only existing Layer 3 skill names in `agent_skills` (`tests/contracts/test_agent_skill_pointers.py`), uses explicit `encoding="utf-8"` on all `open()` calls (`tests/contracts/test_utf8_file_io.py`), and matches `input_schema["properties"]` in all skill docs (`tests/contracts/test_skill_execute_examples.py`).
- **Governance & Backlot:** Append-only `decision_log` re-logging reuses exact `(category, subject)` pairs; both Remotion and HyperFrames are presented in planning skills (`tests/contracts/test_runtime_presentation_contract.py`); gated stages cannot be written `completed` without `human_approved=True`.
- **VRAM (6GB) & C: drive safety:** Call `POST /system/flush-memory` on VoiceStudio after TTS batch; set `REMOTION_TMP`/`TMP`/`TEMP` inside `projects/<id>/_remotion_tmp` during 3D renders and clean up afterward; fallback `--gl angle` -> `--gl swangle` when `mean_luma < 5.0`.
- **Windows test runner:** Use `.venv\Scripts\pytest.exe` (or `.venv\Scripts\python.exe -m pytest`) in PowerShell 5.1; avoid bash `&&` chaining.

## Review Focus

1. **Unicode Vietnamese edge cases in scoring (`hook_scorer`, `title_scorer`):** Mixed Vietnamese + English tokens, NFD vs NFC normalization, short ALL-CAPS acronyms (`"AI"`, `"CEO"` <= 2–3 chars vs shouting), currency/percent tokens (`"3.5 triệu"`, `"90%"`), and empty/punctuation-only input must never crash or misclassify — pinned in **Task 3** and **Task 6**.
2. **Whisper ASR drift, dropped words, and diacritic corruption (`vi_alignment`):** When `faster-whisper` drops >5% of words, outputs empty segments, or mangles Vietnamese tone marks, alignment must preserve 100% accurate source Vietnamese diacritics (`<= 5%` drift remaps source tokens onto Whisper timestamps; `> 5%` drift falls back to syllable-proportional timing over real audio duration) — pinned in **Task 8**.
3. **Mixed `angle` + `swangle` stream mismatch on 3D concat (`cartoon3d_renderer`):** When one scene renders via `angle` and a neighbor falls back to `swangle` with mismatched codec profile/pix_fmt/fps, naive `concat -c:v copy` produces frozen/corrupt frames; `ffprobe` stream inspection must trigger controlled x264 `yuv420p` re-encode automatically — pinned in **Task 11**.
4. **Windows paths, UTF-8 I/O, and `REMOTION_TMP` cleanup (`blueprint_enricher`, `thumbnail_compositor`, `cartoon3d_renderer`, `story_short_renderer`):** Windows backslashes in Remotion props, non-UTF-8 file reads/writes, or temp files leaking on render failure must be prevented — pinned in **Tasks 4, 6, 11, 12**.
5. **Gate & escalation bypass prevention (`publish`, `voicestudio_tts`):** Attempting to call `muse2api_image` before Phase 1 approval, completing `publish` without `human_approved=True`, or silently falling back to `piper_tts` / mixing 2 voices when VoiceStudio `:3900` is unreachable must be rejected loudly — pinned in **Tasks 7, 8**.

---

## File Structure Overview

- **Bước 0 (Foundation):**
  - Modify: `CLAUDE.md`, `AGENTS.md`, `CODEX.md`, `COPILOT.md`, `CURSOR.md`, `AGENT_GUIDE.md`, `.env.example`, `schemas/artifacts/decision_log.schema.json`
- **Mốc 0 (Spike):**
  - Create: minimal `cartoon3d-composer/` (`package.json`, `tsconfig.json`, `src/{index.ts,Root.tsx}`, `src/components/CaptionOverlay.tsx`, `src/compositions/DioramaShort.tsx`, `scripts/render.mjs`), spike benchmark report `docs/superpowers/plans/<date>-moc0-spike-report.md`
- **Mốc 2A (Blueprint + 10 VI Scripts + Hook Scorer):**
  - Create: `tools/analysis/hook_formulas.json`, `tools/analysis/hook_scorer.py`, `tools/analysis/blueprint_enricher.py`, `tests/fixtures/vietnamese_hooks_golden.json`, `tests/test_hook_scorer.py`, `tests/test_blueprint_enricher.py`
  - Modify: `skills/meta/video-reference-analyst.md`, `skills/INDEX.md`
- **Mốc 2B (`video_metadata` + Title Scorer + Thumbnail Compositor + 2-Phase `publish`):**
  - Create: `schemas/artifacts/video_metadata.schema.json`, `tools/analysis/title_scorer.py`, `tools/graphics/thumbnail_compositor.py`, `skills/core/youtube-packaging.md`, `skills/pipelines/cooking-asmr/publish-director.md`, `tests/test_video_metadata_schema.py`, `tests/test_title_scorer.py`, `tests/test_thumbnail_compositor.py`, `tests/test_publish_packaging_contract.py`
  - Modify: `schemas/artifacts/__init__.py`, `lib/checkpoint.py`, `pipeline_defs/cooking-asmr.yaml`, `skills/pipelines/cooking-asmr/{compose,review}-director.md`, `skills/INDEX.md`, `tests/test_cooking_pipeline_schema.py`
- **Mốc 2C (`storytelling-shorts` `beta`):**
  - Create: `tools/audio/tts_normalizer_vi.py`, `tools/audio/voicestudio_tts.py`, `tools/audio/vi_alignment.py`, `tools/audio/short_audio_mixer.py`, `assets/voices/voice_catalog.json`, `assets/voices/sample_vi_ref.wav`, `cartoon3d-composer/src/lib/{schema,toon,rig,characters}.ts`, `cartoon3d-composer/src/compositions/{PaintedShort,CourtPBRShort}.tsx`, `assets/3d/README.md`, `skills/cartoon-3d/SKILL.md`, `tools/video/cartoon3d_renderer.py`, `remotion-composer/src/StoryShort916.tsx`, `tools/video/story_short_renderer.py`, `pipeline_defs/storytelling-shorts.yaml`, `skills/pipelines/storytelling-shorts/{idea,script,scene-plan,assets,edit,compose,review,publish}-director.md`, `tests/test_{voicestudio_tts,vi_alignment,short_audio_mixer,cartoon3d_renderer,story_short_renderer,storytelling_pipeline_schema}.py`
  - Modify: `tools/audio/cooking_audio_mixer.py`, `remotion-composer/src/Root.tsx`, `skills/INDEX.md`

---

## Milestone 0 — Bước 0: Foundation

### Task 1: Branch Setup, 6 Root Agent Docs + Karpathy Rules, `.env.example`, and `decision_log` Categories

**Files:**
- Modify: `CLAUDE.md`
- Modify: `AGENTS.md`
- Modify: `CODEX.md`
- Modify: `COPILOT.md`
- Modify: `CURSOR.md`
- Modify: `AGENT_GUIDE.md`
- Modify: `.env.example`
- Modify: `schemas/artifacts/decision_log.schema.json:27-46`
- Test: `tests/test_phase2_foundation_contracts.py`

**Interfaces:**
- Consumes: `schemas/artifacts/decision_log.schema.json`, `tests/contracts/{test_agent_instruction_integrity,test_env_example,test_skill_reference_paths,test_skill_execute_examples}.py`
- Produces:
  - Git branch `feat/phase2-blueprint-storytelling-package` off `main`
  - Valid `decision_log` categories extended with `"hook_selection"`, `"visual_mode_selection"`, `"title_selection"`
  - Blank `.env.example` keys: `VOICESTUDIO_BASE_URL`, `VOICESTUDIO_MODEL`, `VOICESTUDIO_VOICE_VI`, `VOICESTUDIO_NUM_STEP`, `VOICESTUDIO_VOICES_DIR`, `VOICESTUDIO_TIMEOUT_SEC`

- [ ] **Step 1: Create branch `feat/phase2-blueprint-storytelling-package` from `main`**

Run (PowerShell):
```powershell
git checkout -b feat/phase2-blueprint-storytelling-package
git status --short
```
Expected: Switched to new branch `feat/phase2-blueprint-storytelling-package`; untracked `_e2e_run/` and `assets/**/temp_*.wav` remain unstaged.

- [ ] **Step 2: Write failing foundation contract test**

Create `tests/test_phase2_foundation_contracts.py`:
```python
from pathlib import Path
from dotenv import dotenv_values
from schemas.artifacts import validate_artifact

REPO_ROOT = Path(__file__).resolve().parent.parent

def test_root_agent_docs_synced_with_karpathy_and_dual_language_rules() -> None:
    for rel in ("CLAUDE.md", "AGENTS.md"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        for token in (
            "AGENT_GUIDE.md",
            "Think Before Coding",
            "Simplicity First",
            "Surgical Changes",
            "Goal-Driven Execution",
            "Trivial Tasks Exemption",
            "storytelling-shorts",
            "cartoon3d-composer/",
            "muse2api",
        ):
            assert token in text, f"{rel} missing {token!r}"
    for rel in ("CODEX.md", "COPILOT.md", "CURSOR.md"):
        text = (REPO_ROOT / rel).read_text(encoding="utf-8")
        assert "AGENT_GUIDE.md" in text
        assert "openmontage-cooking" in text

def test_env_example_declares_blank_voicestudio_keys() -> None:
    values = dotenv_values(REPO_ROOT / ".env.example")
    for key in (
        "VOICESTUDIO_BASE_URL",
        "VOICESTUDIO_MODEL",
        "VOICESTUDIO_VOICE_VI",
        "VOICESTUDIO_NUM_STEP",
        "VOICESTUDIO_VOICES_DIR",
        "VOICESTUDIO_TIMEOUT_SEC",
    ):
        assert key in values, f".env.example missing {key}"
        assert values[key] in (None, ""), f".env.example key {key} must be blank"

def test_decision_log_accepts_phase2_categories() -> None:
    for category, subject in (
        ("hook_selection", "Hook 3 giây đầu"),
        ("visual_mode_selection", "Storytelling visual mode"),
        ("title_selection", "YouTube title"),
    ):
        validate_artifact("decision_log", {
            "version": "1.0",
            "project_id": "phase2-test",
            "decisions": [{
                "decision_id": f"d-{category}",
                "stage": "idea",
                "category": category,
                "subject": subject,
                "options_considered": [{"option_id": "a", "label": "A", "score": 1.0, "reason": "best"}],
                "selected": "a",
                "reason": "chosen",
            }],
        })
```

- [ ] **Step 3: Run test to verify it fails**

Run: `pytest tests/test_phase2_foundation_contracts.py -v`
Expected: FAIL (all 3 assertions fail).

- [ ] **Step 4: Update `schemas/artifacts/decision_log.schema.json`, `.env.example`, and the 6 root docs**

1. `schemas/artifacts/decision_log.schema.json`: append `"hook_selection"`, `"visual_mode_selection"`, `"title_selection"` to `category.enum`.
2. `.env.example`: append a `# Local VoiceStudio TTS (Phase 2 storytelling-shorts, loopback http://127.0.0.1:3900)` section with all 6 `VOICESTUDIO_*=` keys set blank (no inline `#` comments after `=`).
3. `CLAUDE.md` & `AGENTS.md`: preserve the mandatory `AGENT_GUIDE.md` Rule Zero banner at top; add Phase 1+2 architecture summary, full workspace directory tree (from Spec §5.1), dual-language VI/EN rule (`muse2api_*` prompts strictly English), and all 4 Karpathy behavioral rules (`Think Before Coding`, `Simplicity First`, `Surgical Changes`, `Goal-Driven Execution`) + `Trivial Tasks Exemption` referencing `https://github.com/multica-ai/andrej-karpathy-skills`.
4. `CODEX.md`, `COPILOT.md`, `CURSOR.md`: keep `AGENT_GUIDE.md` + `PROJECT_CONTEXT.md` pointers and add a concise `openmontage-cooking` Phase 1+2 workspace pointer referencing `CLAUDE.md` / `AGENTS.md`.
5. `AGENT_GUIDE.md`: add `storytelling-shorts` (`beta`) row to the Available Pipelines table and mention the `blueprints/<slug>/` + 10 Vietnamese concepts + `hook_scorer` extension under Reference Video Entry Point.

- [ ] **Step 5: Run foundation + contract tests**

Run: `pytest tests/test_phase2_foundation_contracts.py tests/contracts/test_agent_instruction_integrity.py tests/contracts/test_env_example.py tests/lib/test_checkpoint_decision_validation.py tests/contracts/test_skill_reference_paths.py tests/contracts/test_skill_execute_examples.py -v`
Expected: PASS (0 failures).

- [ ] **Step 6: Commit Bước 0**

```powershell
git add CLAUDE.md AGENTS.md CODEX.md COPILOT.md CURSOR.md AGENT_GUIDE.md .env.example schemas/artifacts/decision_log.schema.json tests/test_phase2_foundation_contracts.py docs/superpowers/specs/2026-12-20-phase2-architecture-design.md docs/superpowers/plans/2026-12-20-phase2-implementation-plan.md
git commit -m "chore(phase2): branch foundation, sync 6 agent docs with Karpathy rules, extend decision_log categories"
```

---

## Milestone 1 — Mốc 0: Hardware & Alignment Spike (GTX 1660 SUPER 6GB)

### Task 2: Minimal `cartoon3d-composer/` Spike Render & Vietnamese VoiceStudio/Whisper Benchmark

**Files:**
- Create: `cartoon3d-composer/package.json`
- Create: `cartoon3d-composer/tsconfig.json`
- Create: `cartoon3d-composer/src/index.ts`
- Create: `cartoon3d-composer/src/Root.tsx`
- Create: `cartoon3d-composer/src/components/CaptionOverlay.tsx`
- Create: `cartoon3d-composer/src/compositions/DioramaShort.tsx`
- Create: `cartoon3d-composer/scripts/render.mjs`
- Create: `docs/superpowers/plans/<date>-moc0-spike-report.md` (actual file: `2026-12-20-moc0-spike-report.md`)

**Interfaces:**
- Consumes: local `npx`/Node >= 22, GTX 1660 SUPER 6GB, local `VoiceStudio :3900` (if running), local `faster-whisper`, `ffmpeg`/`ffprobe`
- Produces:
  - Working minimal `cartoon3d-composer/` workspace on React 19 + Remotion 4 + Three.js + `@react-three/fiber@9` + `@react-three/postprocessing@3` + `n8ao` + `zod`
  - Measured benchmark report locking `max_wall_time_minutes` and confirming `cartoon-3d` vs `hybrid-2d` default for Task 13 (`pipeline_defs/storytelling-shorts.yaml`)

- [ ] **Step 1: Scaffold `cartoon3d-composer/package.json` and `tsconfig.json` (isolated from `remotion-composer/`)**

Pin React `19.x`, Remotion `4.x`, `@remotion/three`, `three`, `@types/three`, `@react-three/fiber@^9`, `@react-three/postprocessing@^3`, `n8ao`, `zod`, `typescript`. Add `"typecheck": "tsc --noEmit"` script. Install dependencies inside `cartoon3d-composer/`.

Run:
```powershell
Set-Location cartoon3d-composer; npm install; Set-Location ..
```
Expected: `cartoon3d-composer/node_modules` installed cleanly; `git status remotion-composer/` shows zero modifications.

- [ ] **Step 2: Create minimal spike `DioramaShort.tsx`, `CaptionOverlay.tsx`, `Root.tsx`, `index.ts`, and `scripts/render.mjs`**

- `DioramaShort.tsx`: `1080x1920 @ 30fps`, 150 frames (5s), ThreeCanvas with simple 3-layer diorama floor/wall/hero cube, directional shadow light, `<EffectComposer><N8AO /></EffectComposer>`, overlaid with `CaptionOverlay` rendering sample Vietnamese text `"Thử nghiệm phụ đề tiếng Việt có dấu"`.
- `scripts/render.mjs`: accepts `--comp`, `--props`, `--out`, `--gl` (`angle` | `swangle`), `--scale`, `--still-frame <N>`; forces deterministic x264 flags (`--pixel-format=yuv420p`, `--codec=h264`, `--crf=18`, `--x264-preset=medium`, `-profile:v high -level:v 4.1`, closed GOP) and reads `REMOTION_TMP`.

Run: `Set-Location cartoon3d-composer; npm run typecheck; Set-Location ..`
Expected: Exit code 0 (zero TypeScript errors).

- [ ] **Step 3: Run 5s GPU benchmark (`--gl angle`, plus `--gl swangle` if needed) with `REMOTION_TMP` on D:**

Run a one-off benchmark command targeting `projects/_spike_moc0/_remotion_tmp` and `projects/_spike_moc0/spike_5s.mp4`, measuring wall-clock seconds, `nvidia-smi` peak VRAM MB, `ffprobe` (`1080x1920`, `30fps`, `yuv420p`), and Pillow `mean_luma` of frame 75.

- [ ] **Step 4: Run 1-sentence Vietnamese VoiceStudio (`:3900` clone) + `flush-memory` + `faster-whisper` alignment check**

If `http://127.0.0.1:3900/profiles` is reachable, synthesize 1 Vietnamese sentence (`~5s`), call `POST /system/flush-memory`, transcribe with `faster-whisper`, and measure word-count drift % against source text. If `:3900` is stopped, record status clearly and test `faster-whisper` against a generated/local WAV sample so alignment measurement is still captured.

- [ ] **Step 5: Write Mốc 0 Spike Report and apply Go/No-Go rule**

Write `2026-12-20-moc0-spike-report.md` under `docs/superpowers/plans/` with:
- Exact wall-clock time (`angle` vs `swangle`), peak VRAM (MB), `mean_luma`, alignment drift %.
- Go/No-Go decision per Spec §5.2:
  - `angle <= 60s` for 5s clip, no OOM, `mean_luma >= 5.0` -> lock `cartoon-3d` as default and compute `max_wall_time_minutes` (`30–45`).
  - `swangle > 120s` for 5s clip -> pause and notify user to flip `hybrid-2d` to default (or disable heavy `n8ao` on 6GB profile).
- Clean up `projects/_spike_moc0/`.

- [ ] **Step 6: Commit Mốc 0**

```powershell
git add cartoon3d-composer/package.json cartoon3d-composer/package-lock.json cartoon3d-composer/tsconfig.json cartoon3d-composer/src cartoon3d-composer/scripts docs/superpowers/plans/2026-12-20-moc0-spike-report.md
git commit -m "feat(phase2): moc 0 hardware spike and minimal cartoon3d-composer scaffold"
```

---

## Milestone 2 — Mốc 2A: Reference Video → `video_analysis_brief` Cache + 10 VI Scripts + `hook_scorer`

### Task 3: `tools/analysis/hook_scorer.py`, `hook_formulas.json`, and 20-Hook Vietnamese Golden Fixture

**Files:**
- Create: `tools/analysis/hook_formulas.json`
- Create: `tools/analysis/hook_scorer.py`
- Create: `tests/fixtures/vietnamese_hooks_golden.json`
- Test: `tests/test_hook_scorer.py`

**Interfaces:**
- Consumes: `tools.base_tool.BaseTool`
- Produces:
  - `score_hook(hook: str, language: str = "auto") -> dict[str, Any]` returning `{score, verdict, weakest_axis, axes: {specificity, address, stakes, curiosity, brevity}, unit_count, unit_type, language, matched_formulas, suggestions}`
  - `HookScorer(BaseTool)` (`name = "hook_scorer"`, `capability = "analysis"`, `provider = "local"`, `runtime = ToolRuntime.LOCAL`, `agent_skills = []`) with `input_schema` accepting `hook` (or `hooks: list[str]`) and `language` (`"auto" | "vi" | "en"`).

- [ ] **Step 1: Create `tests/fixtures/vietnamese_hooks_golden.json` (20 labeled Vietnamese hooks) and failing `tests/test_hook_scorer.py`**

`tests/fixtures/vietnamese_hooks_golden.json`: 20 real-world Vietnamese Shorts hooks across cooking & storytelling, split into `"strong"` (7 hooks, expected `verdict == "STRONG"` / `score >= 72`), `"workable"` (7 hooks, expected `55 <= score <= 71` or strictly below mean of strong and above mean of weak), and `"weak"` (6 hooks, expected `verdict == "WEAK"` / `score < 55`).

`tests/test_hook_scorer.py` asserts:
```python
def test_score_hook_golden_fixture_ranking() -> None:
    # Loads tests/fixtures/vietnamese_hooks_golden.json (20 items)
    # Asserts every strong hook >= 72, every weak hook < 55, and min(strong) > max(weak)

def test_score_hook_vietnamese_syllable_brevity_band() -> None:
    # 10-28 space-separated syllables scores 100 on brevity;
    # <10 penalizes -11/syllable floored at 30; >28 penalizes -7/syllable floored at 10

def test_score_hook_english_word_brevity_and_verdict_formula() -> None:
    # Verifies round(0.6 * mean(5 axes) + 0.4 * min(5 axes)) exactly

def test_score_hook_edge_cases_review_focus() -> None:
    # Empty string, punctuation-only "???", NFD-decomposed Vietnamese, mixed VI+EN ("Bạn mất 3 triệu vì lỗi ChatGPT này?")
    # Never raises; mixed VI+EN detects vi and credits specificity (+22 number) + address (+30 in first 6)

def test_hook_scorer_tool_registered_in_registry() -> None:
    # registry.discover(); tool = registry.get("hook_scorer"); payload = {"hook": "...", "language": "vi"}; res = tool.execute(payload)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_hook_scorer.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'tools.analysis.hook_scorer'`.

- [ ] **Step 3: Implement `tools/analysis/hook_formulas.json` and `tools/analysis/hook_scorer.py`**

Implement the exact Spec §5.3.C formula:
- Normalize Unicode with `unicodedata.normalize("NFC", hook)` before tokenization.
- `SPECIFICITY`: base `34`, `+22` per numeric/time/`%`/currency cue (capped), `+6` per proper noun / concrete entity (max `+18`), `-16` vague filler phrases, `-5` weak hedge words.
- `ADDRESS`: base `26`, `+20` direct address (`bạn/mình/anh em/các bạn/người Việt/you/your`), `+30` bonus if appearing in first 6 syllables/words.
- `STAKES`: base `22`, `+26` stakes/loss/mistake/warning words (`mất/sai lầm/hỏng/nguy hiểm/phí tiền/ruin/lose/mistake`), `+14` if combined with concrete number.
- `CURIOSITY`: base `24`, `+17` open curiosity gap cues (`bí mật/tại sao/sự thật/ít ai biết/không ngờ/why/secret/truth`), `+18` ending with `?`, `-18` if self-answered (`bởi vì/vì thế nên/because`).
- `BREVITY`: single unit rule — Vietnamese counts space-separated syllables (`10..28` optimal = `100`), English counts words (`9..24` optimal = `100`); below min: `max(30, 100 - 11 * (low - count))`; above max: `max(10, 100 - 7 * (count - high))`.
- `score = round(0.6 * mean(axes) + 0.4 * min(axes))`; `verdict`: `STRONG` (`>= 72`), `WORKABLE` (`55..71`), `WEAK` (`< 55`).
- `hook_formulas.json`: 21 bilingual (`vi` + `en`) hook pattern entries (`id`, `name`, `category`, `pattern_vi`, `pattern_en`, `example_vi`, `signals`).

- [ ] **Step 4: Run tests and verify pass (including contract pointer check)**

Run: `pytest tests/test_hook_scorer.py tests/contracts/test_agent_skill_pointers.py -v`
Expected: PASS.

- [ ] **Step 5: Commit Task 3**

```powershell
git add tools/analysis/hook_formulas.json tools/analysis/hook_scorer.py tests/fixtures/vietnamese_hooks_golden.json tests/test_hook_scorer.py
git commit -m "feat(2a): add hook_scorer with VI syllable brevity and 20-hook golden fixture"
```

---

### Task 4: `tools/analysis/blueprint_enricher.py` (Thin Wrapper over `video_analyzer`) & Single Entry Point in `skills/meta/video-reference-analyst.md`

**Files:**
- Create: `tools/analysis/blueprint_enricher.py`
- Modify: `skills/meta/video-reference-analyst.md`
- Modify: `skills/INDEX.md`
- Test: `tests/test_blueprint_enricher.py`

**Interfaces:**
- Consumes: `tools.analysis.video_analyzer.VideoAnalyzer`, `schemas.artifacts.validate_artifact("video_analysis_brief", ...)`
- Produces:
  - `classify_speech_ratio(speech_ratio: float) -> str` returning `"cooking-asmr"` (`< 0.10`), `"ask_user"` (`0.10 <= r <= 0.35`), `"storytelling-shorts"` (`> 0.35`)
  - `BlueprintEnricher(BaseTool)` (`name = "blueprint_enricher"`, `capability = "analysis"`, `provider = "local"`, `runtime = ToolRuntime.LOCAL`, `agent_skills = ["video-understand", "ffmpeg"]`) accepting `{source, slug?, analysis_depth?, max_keyframes?, blueprints_root?}` and writing `blueprints/<slug>/video_analysis_brief.json` + `blueprints/<slug>/keyframes/`.

- [ ] **Step 1: Write failing `tests/test_blueprint_enricher.py`**

Tests to include:
```python
def test_classify_speech_ratio_three_bands() -> None:
    assert classify_speech_ratio(0.0) == "cooking-asmr"
    assert classify_speech_ratio(0.099) == "cooking-asmr"
    assert classify_speech_ratio(0.10) == "ask_user"
    assert classify_speech_ratio(0.22) == "ask_user"
    assert classify_speech_ratio(0.35) == "ask_user"
    assert classify_speech_ratio(0.351) == "storytelling-shorts"

def test_blueprint_enricher_wraps_video_analyzer_and_caches_valid_brief(tmp_path, monkeypatch) -> None:
    # Mocks VideoAnalyzer.execute to return a minimal valid video_analysis_brief with scenes + transcript segments
    # Runs BlueprintEnricher().execute(payload) with blueprints_root=str(tmp_path)
    # Asserts blueprints/<slug>/video_analysis_brief.json written with UTF-8, validates against video_analysis_brief schema,
    # contains metadata keys: blueprint_slug, cut_timestamps, scene_durations, audio_energy_peaks,
    # speech_ratio, routing_decision, text_timing, ideas_backlog_path

def test_blueprint_enricher_blocked_url_returns_5_step_blocker(tmp_path, monkeypatch) -> None:
    # Mocks VideoAnalyzer.execute failing with download/login error on facebook.com/reel/...
    # Asserts ToolResult(success=False) and error contains structured 5-step escalation asking for local .mp4
```

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_blueprint_enricher.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `tools/analysis/blueprint_enricher.py`**

- Thin wrapper calling `VideoAnalyzer().execute(analyzer_inputs)` with `output_dir = blueprints_root / slug` (never re-implementing downloader/scene/frame/whisper/energy logic).
- Compute `speech_ratio` from `narration_transcript.segments` speaking duration divided by `source.duration_seconds` (clamped `0.0..1.0`).
- Populate `brief["metadata"]` with `blueprint_slug`, `cut_timestamps`, `scene_durations`, `audio_energy_peaks`, `speech_ratio`, `routing_decision`, `hook_pattern` (placeholder for Vision step), `text_timing` (`has_on_screen_text: None` to be filled by Vision agent, `text_style_notes: ""`, `suggested_overlay_mode`), and `ideas_backlog_path` (`blueprints/<slug>/ideas.json`).
- Normalize all cached file paths with POSIX `/` and write JSON with explicit `encoding="utf-8"`.
- If URL download fails (e.g., Facebook Reels / TikTok login wall), return `ToolResult(success=False)` with structured 5-step blocker instructions requesting a local `.mp4`.

- [ ] **Step 4: Extend `skills/meta/video-reference-analyst.md` & `skills/INDEX.md`**

- Keep `skills/meta/video-reference-analyst.md` as the **single entry point** for Reference Video requests.
- Add Phase 2 continuation workflow:
  1. Call `blueprint_enricher` (using exact `input_schema` keys!) -> `blueprints/<ref-slug>/video_analysis_brief.json` + `keyframes/`.
  2. Vision step: inspect keyframes and fill `style_profile`, `content_analysis.hook_technique`, `metadata.text_timing.has_on_screen_text` (explicitly marked as Vision inference), and `replication_guidance`.
  3. Generate **10 original Vietnamese scripts/concepts** keeping the reference "shell" (pacing/cuts/structure) with 100% original "content", saved to `blueprints/<ref-slug>/ideas.json`, each scored via `hook_scorer`.
  4. Mandatory user gate: choose `#1..#10` and confirm hook vs regenerate 5–10 new hooks; re-log changed hook choices to `decision_log` with `("hook_selection", "Hook 3 giây đầu")`.
  5. Route by 3-band `speech_ratio` (`<0.10` `cooking-asmr`, `0.10–0.35` ask user, `>0.35` `storytelling-shorts`) and mark chosen idea `status: "in_progress"` -> `"produced"`.
- Update `skills/INDEX.md` entry for `video-reference-analyst`.

- [ ] **Step 5: Run tests & contract suite**

Run: `pytest tests/test_blueprint_enricher.py tests/contracts/test_skill_execute_examples.py tests/contracts/test_agent_skill_pointers.py tests/contracts/test_skill_reference_paths.py -v`
Expected: PASS.

- [ ] **Step 6: Commit Task 4**

```powershell
git add tools/analysis/blueprint_enricher.py skills/meta/video-reference-analyst.md skills/INDEX.md tests/test_blueprint_enricher.py
git commit -m "feat(2a): add blueprint_enricher wrapper and extend video-reference-analyst for 10 VI scripts"
```

---

## Milestone 3 — Mốc 2B: `video_metadata` Schema + `title_scorer` + `thumbnail_compositor` + 2-Phase `publish`

### Task 5: `schemas/artifacts/video_metadata.schema.json` + Checkpoint & Schema Registry Integration

**Files:**
- Create: `schemas/artifacts/video_metadata.schema.json`
- Modify: `schemas/artifacts/__init__.py:14-35`
- Modify: `lib/checkpoint.py:42-48`
- Test: `tests/test_video_metadata_schema.py`

**Interfaces:**
- Consumes: `schemas.artifacts.validate_artifact`, `lib.checkpoint.write_checkpoint`
- Produces:
  - Schema `video_metadata` registered in `ARTIFACT_NAMES` and `SUPPLEMENTARY_ARTIFACTS`
  - Mirrors `output/<project>/metadata.json` with 100% backward compatibility for Phase 1 `cooking-asmr` fields plus Phase 2 normalized fields (`schema_version: "2.0"`, `project_id`, `pipeline_type`, `visual_mode`, `language`, `hook`, `summary`, `aspect_ratio`, optional `transcript`).

- [ ] **Step 1: Write failing `tests/test_video_metadata_schema.py`**

Tests assert:
- `validate_artifact("video_metadata", cooking_payload)` passes (with `dish_name`, `ingredients`, `text_overlay_mode`, `title_candidates`, `duration_sec`, `scenes`, plus `schema_version="2.0"`, `project_id`, `pipeline_type="cooking-asmr"`, `language="vi"`, `aspect_ratio="9:16"`).
- `validate_artifact("video_metadata", storytelling_payload)` passes (with `visual_mode="cartoon-3d"`, `hook`, `summary`, `transcript`).
- Missing `project_id` or invalid `aspect_ratio` fails `jsonschema.ValidationError`.
- `"video_metadata"` is in `ARTIFACT_NAMES` and `SUPPLEMENTARY_ARTIFACTS`.

- [ ] **Step 2: Run test to verify it fails**

Run: `pytest tests/test_video_metadata_schema.py -v`
Expected: FAIL (`Schema not found: .../video_metadata.schema.json`).

- [ ] **Step 3: Create `schemas/artifacts/video_metadata.schema.json` and register in `__init__.py` and `lib/checkpoint.py`**

Required fields: `schema_version` (`const: "2.0"`), `project_id`, `pipeline_type`, `language`, `duration_sec`, `aspect_ratio` (`enum: ["9:16", "16:9", "1:1"]`), `title_candidates` (`array` of `string`), `scenes` (`array`). Optional fields: `visual_mode`, `hook`, `summary`, `transcript`, `dish_name`, `ingredients`, `text_overlay_mode`, `final_video_path`, `metadata`.

- [ ] **Step 4: Run schema & checkpoint contract tests**

Run: `pytest tests/test_video_metadata_schema.py tests/contracts/test_utf8_file_io.py tests/contracts/test_backlot_contract.py -v`
Expected: PASS.

- [ ] **Step 5: Commit Task 5**

```powershell
git add schemas/artifacts/video_metadata.schema.json schemas/artifacts/__init__.py lib/checkpoint.py tests/test_video_metadata_schema.py
git commit -m "feat(2b): add video_metadata artifact schema and register in checkpoint system"
```

---

### Task 6: `tools/analysis/title_scorer.py` & `tools/graphics/thumbnail_compositor.py`

**Files:**
- Create: `tools/analysis/title_scorer.py`
- Create: `tools/graphics/thumbnail_compositor.py`
- Test: `tests/test_title_scorer.py`
- Test: `tests/test_thumbnail_compositor.py`

**Interfaces:**
- Consumes: `tools.base_tool.BaseTool`, `PIL` (Pillow)
- Produces:
  - `score_title(title: str, thumbnail_text: str | None = None, language: str = "auto") -> dict[str, Any]` returning `{score, char_count, mobile_preview, issues, warnings, good}`
  - `TitleScorer(BaseTool)` (`name = "title_scorer"`, `capability = "analysis"`, `provider = "local"`, `runtime = ToolRuntime.LOCAL`, `agent_skills = []`) accepting `{title? , titles?: list[str], thumbnail_text?, language?}`
  - `composite_thumbnail(bg_image_path: Path | str, thumbnail_text: str, output_path: Path | str, aspect_ratio: str = "9:16", font_path: Path | str | None = None) -> Path`
  - `ThumbnailCompositor(BaseTool)` (`name = "thumbnail_compositor"`, `capability = "graphics"`, `provider = "pillow"`, `runtime = ToolRuntime.LOCAL`, `agent_skills = []`) accepting `{bg_image_path, thumbnail_text, output_path, aspect_ratio?, font_path?}`.

- [ ] **Step 1: Write failing `tests/test_title_scorer.py` and `tests/test_thumbnail_compositor.py`**

`tests/test_title_scorer.py` asserts:
- Length checks: `> 100` hard issue, `> 60` desktop warning/issue, `mobile_preview == title[:40]`.
- `shouting`: `> 2` ALL-CAPS words with length `> 2` triggers issue; short acronyms `"AI"` / `"3D"` do NOT trigger `shouting` (Review Focus #1).
- `thumbnail_text`: `> 3` words triggers `thumb-length` issue; **1 shared content word** appends to `warnings` (no `-14` penalty); **>= 2 shared content words** appends to `issues` (`-14` penalty).
- Exact score formula: `max(0, min(100, 100 - 14 * len(issues) + 4 * len(good)))`.
- Unicode NFC/NFD Vietnamese + empty string do not crash.

`tests/test_thumbnail_compositor.py` asserts:
- Given a synthetic solid-color `thumbnail_bg.png` (`1080x1920` for `9:16` and `1280x720` for `16:9`) and Vietnamese diacritics `"CƠM CHIÊN GIÒN"`:
  - Output `thumbnail.png` exists with exact target dimensions (`1080x1920` or `1280x720`).
  - Pixel diff against `thumbnail_bg.png` confirms non-empty rendered text inside safe-zone.
  - `thumbnail_bg.png` remains byte-for-byte untouched on disk.
  - Rejects `thumbnail_text` with `> 3` words (`ValueError` / `ToolResult(success=False)`).

- [ ] **Step 2: Run tests to verify failure**

Run: `pytest tests/test_title_scorer.py tests/test_thumbnail_compositor.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `tools/analysis/title_scorer.py` and `tools/graphics/thumbnail_compositor.py`**

- `title_scorer.py`: implement Spec §5.4.B rules verbatim with bilingual Vietnamese + English stopwords & vague-word lists.
- `thumbnail_compositor.py`:
  - Validate `len(thumbnail_text.split()) <= 3` (non-empty).
  - Resolve bold Vietnamese-capable TrueType font in order: explicit `font_path` -> repo `assets/fonts/BeVietnamPro-ExtraBold.ttf` or `NotoSans-Bold.ttf` -> Windows system `arialbd.ttf` / `segoeuib.ttf` / `tahoma.ttf` (supports full Vietnamese Latin Extended Additional).
  - Resize/center-crop bg to exact `1080x1920` (`9:16` default) or `1280x720` (`16:9`), render high-contrast white/gold text with thick black stroke (`stroke_width`) + soft drop shadow inside platform safe-zone (top-center / upper-middle band for `9:16` Shorts cover; lower-third / center-left for `16:9`), save PNG without modifying `bg_image_path`.

- [ ] **Step 4: Run tests and verify pass**

Run: `pytest tests/test_title_scorer.py tests/test_thumbnail_compositor.py tests/contracts/test_agent_skill_pointers.py -v`
Expected: PASS.

- [ ] **Step 5: Commit Task 6**

```powershell
git add tools/analysis/title_scorer.py tools/graphics/thumbnail_compositor.py tests/test_title_scorer.py tests/test_thumbnail_compositor.py
git commit -m "feat(2b): add title_scorer and Pillow Vietnamese thumbnail_compositor"
```

---

### Task 7: Shared `skills/core/youtube-packaging.md` & Wire 2-Phase `publish` Stage into `cooking-asmr`

**Files:**
- Create: `skills/core/youtube-packaging.md`
- Create: `skills/pipelines/cooking-asmr/publish-director.md`
- Modify: `pipeline_defs/cooking-asmr.yaml`
- Modify: `skills/pipelines/cooking-asmr/compose-director.md`
- Modify: `skills/pipelines/cooking-asmr/review-director.md`
- Modify: `skills/INDEX.md`
- Modify: `tests/test_cooking_pipeline_schema.py`
- Test: `tests/test_publish_packaging_contract.py`

**Interfaces:**
- Consumes: `title_scorer`, `muse2api_image`, `thumbnail_compositor`, `schemas/artifacts/video_metadata.schema.json`, `schemas/artifacts/publish_log.schema.json`
- Produces:
  - Clean stage artifact ownership in `cooking-asmr.yaml`: `compose -> [render_report]`, `review -> [final_review, video_metadata]`, `publish -> [publish_log]` (`human_approval_default: true`), `extensions.custom_tools: true`.
  - Shared `skills/core/youtube-packaging.md` reused by both `cooking-asmr` and `storytelling-shorts` (Task 13), plus standalone invocation from `output/<project>/metadata.json`.

- [ ] **Step 1: Write failing `tests/test_publish_packaging_contract.py` and update `tests/test_cooking_pipeline_schema.py`**

`tests/test_publish_packaging_contract.py` asserts:
- `cooking-asmr.yaml` has 8 stages ending in `publish` with `human_approval_default: true`, `extensions.custom_tools: true`, no duplicate artifact production across `compose`/`review`/`publish`.
- `skills/core/youtube-packaging.md` enforces: Phase 1 before Phase 2 (no `muse2api_image` before user approval), `120` leading chars description rule, `hashtags` (`<= 3`) separated from `tags` (`<= 500`), `9:16` default + `16:9` optional, `thumbnail_text` `<= 3`, English-only prompt for `muse2api_image`, `thumbnail_bg.png` -> `thumbnail.png`, `title_selection` `decision_log` re-log, and *"ship it, or change it?"*.
- Checkpoint gate test (Review Focus #5): calling `write_checkpoint(..., stage="publish", status="completed", pipeline_type="cooking-asmr", human_approved=False)` raises `CheckpointValidationError("GATE VIOLATION")`, while `status="awaiting_human"` succeeds and `status="completed", human_approved=True` succeeds.

- [ ] **Step 2: Run tests to verify failure**

Run: `pytest tests/test_publish_packaging_contract.py tests/test_cooking_pipeline_schema.py -v`
Expected: FAIL.

- [ ] **Step 3: Author `skills/core/youtube-packaging.md`, `skills/pipelines/cooking-asmr/publish-director.md`, and update `cooking-asmr` manifest & directors**

1. `skills/core/youtube-packaging.md`: full 2-phase packaging SOP (Phase 1 text package + gate -> Phase 2 English `muse2api_image` `thumbnail_bg.png` -> `thumbnail_compositor` `thumbnail.png` + `publish_package.json/.md` + `publish_log`), standalone mode from `output/<project>/metadata.json`. Ensure any tool `.execute()` examples use exact `input_schema` keys.
2. `skills/pipelines/cooking-asmr/publish-director.md`: delegates to `skills/core/youtube-packaging.md` with cooking-ASMR search/ingredient notes.
3. `pipeline_defs/cooking-asmr.yaml`: set `extensions.custom_tools: true`, split `compose` (`produces: [render_report]`), `review` (`produces: [final_review, video_metadata]`), add `publish` (`required_artifacts_in: [render_report, final_review, video_metadata]`, `produces: [publish_log]`, `tools_available: [title_scorer, muse2api_image, thumbnail_compositor]`, `human_approval_default: true`), update `required_skills`.
4. Update `skills/pipelines/cooking-asmr/compose-director.md` & `review-director.md` to match the split artifact ownership and `video_metadata.schema.json`.
5. Register `skills/core/youtube-packaging.md` and `skills/pipelines/cooking-asmr/publish-director.md` in `skills/INDEX.md`.

- [ ] **Step 4: Run tests & all manifest/skill contracts**

Run: `pytest tests/test_publish_packaging_contract.py tests/test_cooking_pipeline_schema.py tests/contracts/test_pipeline_catalog.py tests/contracts/test_skill_execute_examples.py tests/contracts/test_skill_reference_paths.py tests/contracts/test_backlot_contract.py -v`
Expected: PASS.

- [ ] **Step 5: Commit Task 7**

```powershell
git add skills/core/youtube-packaging.md skills/pipelines/cooking-asmr/publish-director.md skills/pipelines/cooking-asmr/compose-director.md skills/pipelines/cooking-asmr/review-director.md pipeline_defs/cooking-asmr.yaml skills/INDEX.md tests/test_cooking_pipeline_schema.py tests/test_publish_packaging_contract.py
git commit -m "feat(2b): wire 2-phase publish stage and shared youtube-packaging skill into cooking-asmr"
```

---

## Milestone 4 — Mốc 2C: `storytelling-shorts` Pipeline (`beta`, Self-Contained)

### Task 8: VoiceStudio TTS (`tts_normalizer_vi.py`, `voicestudio_tts.py`, `assets/voices/`) & Ground-Truth Alignment Validator (`vi_alignment.py`)

**Files:**
- Create: `tools/audio/tts_normalizer_vi.py`
- Create: `tools/audio/voicestudio_tts.py`
- Create: `tools/audio/vi_alignment.py`
- Create: `assets/voices/voice_catalog.json`
- Create: `assets/voices/sample_vi_ref.wav` (minimal valid 16kHz/24kHz mono WAV fixture for smoke test)
- Test: `tests/test_voicestudio_tts.py`
- Test: `tests/test_vi_alignment.py`

**Interfaces:**
- Consumes: `tools.base_tool.BaseTool`, `.env` `VOICESTUDIO_*` vars, `assets/voices/voice_catalog.json`
- Produces:
  - `normalize_for_tts(text: str) -> str`
  - `VoiceStudioTTS(BaseTool)` (`name = "voicestudio_tts"`, `capability = "tts"`, `provider = "voicestudio"`, `runtime = ToolRuntime.LOCAL`, `agent_skills = []`)
    - Methods: `check_ready() -> tuple[bool, str]`, `ensure_clone_voice_profile(voice_name: str) -> str`, `flush_voicestudio_vram() -> bool`, `execute(inputs) -> ToolResult`
    - `input_schema` keys: `text`, `output_path`, `voice?`, `language?`, `num_step?`, `flush_after?`
  - `align_whisper_to_ground_truth(source_text: str, whisper_words: list[dict[str, Any]], audio_duration_sec: float, max_drift_ratio: float = 0.05) -> dict[str, Any]` returning `{words: [{word, start_sec, end_sec}], alignment_mode: "whisper_mapped" | "syllable_proportional_fallback", drift_ratio: float}`.

- [ ] **Step 1: Write failing `tests/test_voicestudio_tts.py` and `tests/test_vi_alignment.py`**

`tests/test_voicestudio_tts.py` asserts:
- `normalize_for_tts("Giảm 50% chỉ còn 100k VND")` expands `%`, numbers/units cleanly into speakable Vietnamese.
- Wire contract (mocked HTTP):
  - `GET /profiles` sends NO `Authorization` header.
  - `ensure_clone_voice_profile` rejects `kind == "design"` loudly (`ValueError`), auto-registers missing clone profile via multipart `POST /profiles` (`name`, `kind="clone"`, `ref_text`, `ref_audio`).
  - `POST /v1/audio/speech` posts exact JSON `{"model", "voice", "input", "response_format": "wav", "language": "vi", "num_step": 32}`, verifies returned raw bytes are valid WAV via `wave`, writes to `output_path`.
  - `POST /system/flush-memory` called when `flush_after=True`.
- **Port `:3900` down (Review Focus #5):** returns `ToolResult(success=False)` containing structured 5-step blocker message naming VoiceStudio Electron startup AND optional degraded `piper_tts` opt-in (NEVER auto-calls `piper_tts`).
- `registry.discover()` exposes `voicestudio_tts` under `capability="tts"` and in `provider_menu()`.

`tests/test_vi_alignment.py` asserts (Review Focus #2):
- `<= 5%` drift: Whisper outputs corrupted diacritics (`"ban mat ba trieu"`) -> `alignment_mode == "whisper_mapped"`, output `words` have exact source diacritics (`"Bạn"`, `"mất"`, `"ba"`, `"triệu"`) mapped to Whisper `start_sec`/`end_sec`.
- `> 5%` drift (Whisper drops 20% of words) or empty Whisper list -> `alignment_mode == "syllable_proportional_fallback"`, all source words preserved monotonically within `[0.0, audio_duration_sec]`.

- [ ] **Step 2: Run tests to verify failure**

Run: `pytest tests/test_voicestudio_tts.py tests/test_vi_alignment.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `tts_normalizer_vi.py`, `voicestudio_tts.py`, `vi_alignment.py`, and minimal `assets/voices/` fixture**

- Generate a clean, valid ~1s PCM WAV fixture at `assets/voices/sample_vi_ref.wav` and register it in `assets/voices/voice_catalog.json` (plus documented slot for `"Quang-Toan"` clone voice).
- Implement `voicestudio_tts.py` following the exact loopback wire contract from Spec §5.5.A, recording `cost_usd=0.0` and `metadata: {compute_duration_sec, device: "local_gpu_or_cpu"}`.
- Implement `vi_alignment.py` using `difflib.SequenceMatcher` / proportional index mapping for `<= 5%` drift and character/syllable-length weighting for `> 5%` fallback.

- [ ] **Step 4: Run tests + preflight capability coverage**

Run: `pytest tests/test_voicestudio_tts.py tests/test_vi_alignment.py tests/test_preflight_capability_coverage.py tests/contracts/test_agent_skill_pointers.py -v`
Expected: PASS.

- [ ] **Step 5: Commit Task 8**

```powershell
git add tools/audio/tts_normalizer_vi.py tools/audio/voicestudio_tts.py tools/audio/vi_alignment.py assets/voices/voice_catalog.json assets/voices/sample_vi_ref.wav tests/test_voicestudio_tts.py tests/test_vi_alignment.py
git commit -m "feat(2c): add local voicestudio_tts, vi_normalizer, voice fixture, and ground-truth alignment validator"
```

---

### Task 9: Shared `tools/audio/short_audio_mixer.py` & Non-Breaking Refactor of `cooking_audio_mixer.py`

**Files:**
- Create: `tools/audio/short_audio_mixer.py`
- Modify: `tools/audio/cooking_audio_mixer.py`
- Test: `tests/test_short_audio_mixer.py`

**Interfaces:**
- Consumes: `ffmpeg`, `ffprobe`
- Produces:
  - `mix_short_audio(total_duration: float, output_path: Path | str, bgm_path: Path | str | None = None, voice_path: Path | str | None = None, sfx_cues: list[dict[str, Any]] | None = None, sfx_root: Path | str = "assets/sfx", base_audio_path: Path | str | None = None, keep_clip_audio: bool = False, strict_sfx: bool = False, bgm_volume_db: float = -12.0, sfx_default_gain_db: float = -6.0) -> Path`
  - `ShortAudioMixer(BaseTool)` (`name = "short_audio_mixer"`, `capability = "audio_processing"`, `provider = "ffmpeg"`, `runtime = ToolRuntime.LOCAL`, `agent_skills = ["ffmpeg", "video-toolkit"]`)
  - `cooking_audio_mixer.py` preserves 100% of its public functions (`select_bgm`, `mix_cooking_audio`, `CookingAudioMixer`) while reusing shared probe/filter helpers from `short_audio_mixer.py`.

- [ ] **Step 1: Write failing `tests/test_short_audio_mixer.py`**

Tests generate synthetic WAVs via Python `wave`:
- Voice + BGM + SFX cue mixes to `48kHz stereo` AAC/M4A matching `total_duration` (`±0.15s`) verified by `ffprobe`.
- Voice-only (no BGM) produces clean `48kHz stereo` output.
- BGM-only delegates cleanly without `sidechaincompress`.

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/test_short_audio_mixer.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `tools/audio/short_audio_mixer.py` and refactor `tools/audio/cooking_audio_mixer.py`**

Extract shared `select_bgm`, `_resolve_sfx_cues`, `_probe_audio_metadata`, `_verify_mixed_audio`, and FFmpeg ducking branch builders into `short_audio_mixer.py`, adding `voice_path` as primary foreground trigger for `sidechaincompress` ducking over BGM (`-12dB` base, SFX default `-6dB`). Keep `cooking_audio_mixer.py` behavior and signatures identical.

- [ ] **Step 4: Run both new and Phase 1 audio mixer tests**

Run: `pytest tests/test_short_audio_mixer.py tests/test_cooking_audio_mixer.py -v`
Expected: PASS (zero Phase 1 regression).

- [ ] **Step 5: Commit Task 9**

```powershell
git add tools/audio/short_audio_mixer.py tools/audio/cooking_audio_mixer.py tests/test_short_audio_mixer.py
git commit -m "feat(2c): add shared short_audio_mixer with voice ducking and reuse in cooking_audio_mixer"
```

---

### Task 10: Complete `cartoon3d-composer/` (3 Compositions, Procedural 2D Paper-Cutout Rig, 1-Pass Captions, Internal Assets & Skills)

**Files:**
- Create: `cartoon3d-composer/src/lib/schema.ts`
- Create: `cartoon3d-composer/src/lib/toon.ts`
- Create: `cartoon3d-composer/src/lib/rig.ts`
- Create: `cartoon3d-composer/src/lib/characters.ts`
- Create: `cartoon3d-composer/src/compositions/PaintedShort.tsx`
- Create: `cartoon3d-composer/src/compositions/CourtPBRShort.tsx`
- Modify: `cartoon3d-composer/src/compositions/DioramaShort.tsx`
- Modify: `cartoon3d-composer/src/components/CaptionOverlay.tsx`
- Modify: `cartoon3d-composer/src/Root.tsx`
- Modify: `cartoon3d-composer/scripts/render.mjs`
- Create: `assets/3d/README.md`
- Create: `skills/cartoon-3d/SKILL.md`

**Interfaces:**
- Consumes: `cartoon3d-composer/` scaffold from Task 2
- Produces:
  - `C3DSceneSpec` / `C3DSceneProps` validated via `zod` (`comp`, `durationInFrames`, `fps`, `palette`, `lighting`, `camera`, `layers: {background, midground, foreground}`, `hero_prop`, `character_bible`, `beats`, `rigTuples: [number, number, number][]`, `captions: {enabled: boolean, words: WordCaption[]}`)
  - 3 registered Remotion compositions (`1080x1920 @ 30fps`): `DioramaShort`, `PaintedShort`, `CourtPBRShort`
  - 100% procedural 2D paper-cutout characters (`characters.ts` + `toon.ts` + `rig.ts`) casting shadows onto 3D floor (0 `muse2api` calls)
  - `scripts/render.mjs` CLI contract: `node scripts/render.mjs --comp <id> --props <json> --out <mp4|png> --gl <angle|swangle> [--scale 1] [--still-frame N]`

- [ ] **Step 1: Implement `schema.ts`, `toon.ts`, `rig.ts`, and `characters.ts`**

- `schema.ts`: strict `zod` validation for `C3DSceneSpec` and `C3DSceneProps` (including Shorts Safe-Zone `camera.center` normalized `[0..1]`).
- `toon.ts`: procedural toon gradient texture + crisp white `paperEdge` outline shader/helper.
- `rig.ts`: deterministic per-frame breathing sine + speech reactivity driven by `rigTuples: [frame, len, stress][]` (head bob, squash/stretch, gesture impulse — zero `Math.random()`).
- `characters.ts`: draws 2D paper-cutout characters on an offscreen/CanvasTexture from `character_bible` (silhouette, outfit colors, expression state, prop, `paperEdge` border) mounted on a 3D plane with `castShadow`.

- [ ] **Step 2: Upgrade `DioramaShort.tsx`, `CaptionOverlay.tsx`, and add `PaintedShort.tsx` & `CourtPBRShort.tsx`**

- All 3 compositions accept `C3DSceneProps`, render 3 spatial layers (`background`, `midground`, `foreground`) with procedural fallbacks when no `.glb` is present in `assets/3d/`, mount procedural characters driven by `rig.ts`, and render 1-pass `CaptionOverlay` (`Be Vietnam Pro`, Shorts lower-center safe-zone, `captions.enabled`).
- Register all 3 in `cartoon3d-composer/src/Root.tsx` with dynamic `calculateMetadata` driven by `props.durationInFrames`.
- Ensure `scripts/render.mjs` supports both MP4 render and `--still-frame <N>` PNG still preview with pinned x264 parameters (`yuv420p`, `high`, `level 4.1`, closed GOP).

- [ ] **Step 3: Add `assets/3d/README.md` and `skills/cartoon-3d/SKILL.md`**

Document the 3 style cards (`diorama`, `painted`, `pbr`), Shorts safe-zone (`x in [0.04, 0.84]`, `y in [0.08, 0.75]`), camera recipes, character bible fields, and `C3DSceneSpec` JSON contract.

- [ ] **Step 4: Verify TypeScript compilation + 1 still & 1 short render**

Run:
```powershell
Set-Location cartoon3d-composer; npm run typecheck; Set-Location ..
```
Expected: Exit code 0; `git status remotion-composer/` clean.

- [ ] **Step 5: Commit Task 10**

```powershell
git add cartoon3d-composer/ assets/3d/README.md skills/cartoon-3d/SKILL.md
git commit -m "feat(2c): build DioramaShort/PaintedShort/CourtPBRShort procedural 3D compositions and 1-pass captions"
```

---

### Task 11: `tools/video/cartoon3d_renderer.py` (2-Tier QA, `words_to_rig_tuples`, `REMOTION_TMP`, `angle`→`swangle`, `ffprobe` Concat)

**Files:**
- Create: `tools/video/cartoon3d_renderer.py`
- Test: `tests/test_cartoon3d_renderer.py`

**Interfaces:**
- Consumes: `cartoon3d-composer/scripts/render.mjs`, `PIL` (Pillow), `ffmpeg`/`ffprobe`, `tools.base_tool.BaseTool`
- Produces:
  - `validate_scene_spec_static(spec: dict[str, Any]) -> list[str]` (Tier 1 QA: 3 layers, `hero_prop`, non-empty `beats`, `camera.center` inside `x in [0.04, 0.84]`, `y in [0.08, 0.75]`)
  - `evaluate_still_image_qa(image_path: Path | str) -> dict[str, Any]` (Tier 2 QA: `mean_luma >= 5.0`, `luma_contrast >= 20.0`, `flat_area_ratio <= 0.65`, `needs_swangle_fallback: bool`)
  - `words_to_rig_tuples(words: list[dict[str, Any]], fps: int = 30, scene_start_sec: float = 0.0) -> list[list[float]]` (`[frame, len, stress]`)
  - `concat_scenes_safe(scene_paths: list[Path | str], output_path: Path | str) -> dict[str, Any]` (`ffprobe` parity check -> `concat -c:v copy` if 100% identical, else controlled x264 `yuv420p` re-encode)
  - `Cartoon3DRenderer(BaseTool)` (`name = "cartoon3d_renderer"`, `capability = "video_post"`, `provider = "remotion_threejs"`, `runtime = ToolRuntime.LOCAL`, `agent_skills = ["remotion", "threejs-fundamentals", "threejs-lighting", "threejs-postprocessing"]`)

- [ ] **Step 1: Write failing `tests/test_cartoon3d_renderer.py`**

Tests assert:
- Tier 1 static QA catches missing layer, missing `hero_prop`, empty `beats`, and out-of-safe-zone `camera.center` (`x=0.92` or `y=0.85`).
- Tier 2 pixel QA (synthetic Pillow PNGs):
  - Black image (`mean_luma < 5.0`) sets `needs_swangle_fallback=True`.
  - Flat grey image fails `luma_contrast >= 20.0` / `flat_area_ratio <= 0.65`.
  - High-contrast textured image passes all 3 checks.
- `words_to_rig_tuples`: converts Vietnamese `[{word, start_sec, end_sec}]` to scene-relative `[frame, len, stress]` with higher stress on emphasized/punctuated words.
- `REMOTION_TMP` isolation (Review Focus #4): mocked `subprocess.run` receives `env["REMOTION_TMP"]`, `env["TMP"]`, `env["TEMP"]` inside `work_dir/_remotion_tmp` and directory is removed even on exception.
- `angle` -> `swangle` fallback: when `--gl angle` still fails `mean_luma < 5.0`, renderer retries with `--gl swangle` and returns `gl_backend_used="swangle"`, `gl_fallback_used=True` so director re-logs `decision_log`.
- `concat_scenes_safe` (Review Focus #3): mocked `ffprobe` returning identical stream specs invokes `-c:v copy`; mismatched `profile` or `pix_fmt` between `angle` and `swangle` clips invokes controlled `-c:v libx264 -pix_fmt yuv420p`.

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/test_cartoon3d_renderer.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `tools/video/cartoon3d_renderer.py`**

Implement all 5 functions and `Cartoon3DRenderer(BaseTool)` supporting modes `"still_preview"`, `"render_scene"`, and `"concat_scenes"`. Ensure explicit `encoding="utf-8"` on props JSON writes, forward-slash paths on Windows, and `cost_usd=0.0` + `compute_duration_sec` metadata.

- [ ] **Step 4: Run tests & agent_skills contract**

Run: `pytest tests/test_cartoon3d_renderer.py tests/contracts/test_agent_skill_pointers.py -v`
Expected: PASS.

- [ ] **Step 5: Commit Task 11**

```powershell
git add tools/video/cartoon3d_renderer.py tests/test_cartoon3d_renderer.py
git commit -m "feat(2c): add cartoon3d_renderer with 2-tier QA, angle-to-swangle fallback, and ffprobe-checked concat"
```

---

### Task 12: `remotion-composer/src/StoryShort916.tsx` & `tools/video/story_short_renderer.py` (`hybrid-2d`)

**Files:**
- Create: `remotion-composer/src/StoryShort916.tsx`
- Modify: `remotion-composer/src/Root.tsx` (register `StoryShort916` only; leave `CookingShort916` untouched)
- Create: `tools/video/story_short_renderer.py`
- Test: `tests/test_story_short_renderer.py`

**Interfaces:**
- Consumes: `remotion-composer/src/components/CaptionOverlay.tsx`, `remotion-composer/package.json` (React 18 unchanged), `tools.base_tool.BaseTool`
- Produces:
  - Remotion composition `StoryShort916` (`1080x1920 @ 30fps`) accepting `{scenes: [{kind: "image" | "video", file: string, startFrame: number, durationInFrames: number, zoom?: number}], words: WordCaption[], audioFile?: string, captionsEnabled: boolean, fps: number, durationInFrames: number}`
  - `build_story_short_props(...) -> dict[str, Any]`
  - `StoryShortRenderer(BaseTool)` (`name = "story_short_renderer"`, `capability = "video_post"`, `provider = "remotion"`, `runtime = ToolRuntime.LOCAL`, `agent_skills = ["remotion", "video-toolkit"]`)

- [ ] **Step 1: Write failing `tests/test_story_short_renderer.py`**

Tests assert:
- `build_story_short_props` converts second-based mixed `image` + `video` scenes and `word_timestamps` (`start_sec`/`end_sec` -> `startMs`/`endMs`) into frame-accurate POSIX-path props (Review Focus #4).
- Windows-safe staging copies scene assets + audio into `remotion-composer/public/_staging/<token>/`, invokes `npx remotion render StoryShort916 ...`, and cleans up `_staging/<token>/` in `finally` even when subprocess raises.
- `remotion-composer/src/CookingShort916.tsx` is unchanged.

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/test_story_short_renderer.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `StoryShort916.tsx`, register in `Root.tsx`, and implement `story_short_renderer.py`**

- `StoryShort916.tsx`: renders each scene in a `<Sequence>` (`<Img>` with gentle deterministic zoom/pan or `<OffthreadVideo muted>` for `muse2api_video` hero clips), optional `<Audio src={staticFile(audioFile)} />`, and reuses `CaptionOverlay` with Shorts lower-center safe-zone (`bottomOffset={360}`, `wordsPerPage={4}`, Vietnamese font stack).
- `story_short_renderer.py`: follows the exact Windows-safe staging pattern of `tools/video/remotion_overlay.py`, setting `REMOTION_TMP` cleanly inside project temp dir.

- [ ] **Step 4: Run Python tests + `remotion-composer` TypeScript check**

Run:
```powershell
pytest tests/test_story_short_renderer.py tests/contracts/test_agent_skill_pointers.py -v
Set-Location remotion-composer; npx tsc --noEmit; Set-Location ..
```
Expected: PASS and 0 TypeScript errors.

- [ ] **Step 5: Commit Task 12**

```powershell
git add remotion-composer/src/StoryShort916.tsx remotion-composer/src/Root.tsx tools/video/story_short_renderer.py tests/test_story_short_renderer.py
git commit -m "feat(2c): add StoryShort916 React 18 composition and story_short_renderer for hybrid-2d"
```

---

### Task 13: `pipeline_defs/storytelling-shorts.yaml`, 8 Stage Director Skills, & `skills/INDEX.md`

**Files:**
- Create: `pipeline_defs/storytelling-shorts.yaml`
- Create: `skills/pipelines/storytelling-shorts/idea-director.md`
- Create: `skills/pipelines/storytelling-shorts/script-director.md`
- Create: `skills/pipelines/storytelling-shorts/scene-plan-director.md`
- Create: `skills/pipelines/storytelling-shorts/assets-director.md`
- Create: `skills/pipelines/storytelling-shorts/edit-director.md`
- Create: `skills/pipelines/storytelling-shorts/compose-director.md`
- Create: `skills/pipelines/storytelling-shorts/review-director.md`
- Create: `skills/pipelines/storytelling-shorts/publish-director.md`
- Modify: `skills/INDEX.md`
- Test: `tests/test_storytelling_pipeline_schema.py`

**Interfaces:**
- Consumes: all Phase 2 tools (`blueprint_enricher`, `hook_scorer`, `voicestudio_tts`, `cartoon3d_renderer`, `story_short_renderer`, `short_audio_mixer`, `muse2api_image`, `muse2api_video`, `title_scorer`, `thumbnail_compositor`), Mốc 0 Spike `max_wall_time_minutes` & default `visual_mode`
- Produces:
  - Schema-valid `storytelling-shorts` (`stability: beta`, `production_modes: [cartoon-3d, hybrid-2d]`, 8 stages `idea -> script -> scene_plan -> assets -> edit -> compose -> review -> publish`, `budget_default_usd: 0.0`, `extensions.custom_tools: true`)
  - Complete director skill set passing all repository contract tests.

- [ ] **Step 1: Write failing `tests/test_storytelling_pipeline_schema.py`**

Mirrors `tests/test_cooking_pipeline_schema.py` and asserts:
- `load_pipeline("storytelling-shorts")` succeeds, `stability == "beta"`, `budget_default_usd == 0.0`, `extensions.custom_tools is True`, `production_modes` contains `cartoon-3d` and `hybrid-2d`.
- Exact 8-stage order and `human_approval_default` gates (`idea: True`, `script: True`, `scene_plan: True`, `assets: True`, `edit: False`, `compose: False`, `review: False`, `publish: True`).
- Every declared tool is registered in `ToolRegistry` (and zero paid cloud APIs required).
- All 8 director skill files exist and contain mandatory governance tokens:
  - `idea`: `render_runtime`, `hyperframes`, `Present both`, `render_runtime_selection`, `composition_mode`, `templated`, `visual_mode_selection`, `cartoon-3d`, `hybrid-2d`, `voicestudio_tts`.
  - `script`: `hook_scorer`, `hook_selection`, `45–90`.
  - `scene_plan`: `voicestudio_tts`, `flush-memory`, `faster-whisper`, `vi_alignment`, `10–16`, English-only prompt rule for `hybrid-2d`.
  - `assets`: `C3DSceneSpec`, `Character Sheet`, `muse2api_image`, `muse2api_video`, `<= 2`, English-only prompt rule.
  - `edit`: `cartoon3d_renderer`, `REMOTION_TMP`, `swangle`, `render_runtime_selection`.
  - `compose`: `render_runtime`, `HyperFrames`, `short_audio_mixer`, `48kHz`, `StoryShort916`, `concat_scenes_safe`, `final.mp4`.
  - `review`: `ffprobe`, `1080x1920`, `30fps`, `48kHz`, `video_metadata`, `metadata.json`.
  - `publish`: `youtube-packaging.md`, `title_scorer`, `thumbnail_compositor`, `title_selection`.

- [ ] **Step 2: Run test to verify failure**

Run: `pytest tests/test_storytelling_pipeline_schema.py -v`
Expected: FAIL (`FileNotFoundError: pipeline_defs/storytelling-shorts.yaml`).

- [ ] **Step 3: Author `pipeline_defs/storytelling-shorts.yaml`, the 8 director skills, and update `skills/INDEX.md`**

- Set `orchestration.max_wall_time_minutes` and default `visual_mode` in `idea-director.md` using the recorded Mốc 0 Spike decision.
- Ensure every tool `.execute()` snippet in all 8 director skills uses exact `input_schema["properties"]` keys.
- Ensure `publish-director.md` points cleanly to `skills/core/youtube-packaging.md`.
- Register `skills/cartoon-3d/SKILL.md` and `skills/pipelines/storytelling-shorts/*` in `skills/INDEX.md`.

- [ ] **Step 4: Run storytelling tests + all repo contract tests**

Run: `pytest tests/test_storytelling_pipeline_schema.py tests/contracts/test_pipeline_catalog.py tests/contracts/test_runtime_presentation_contract.py tests/contracts/test_skill_execute_examples.py tests/contracts/test_skill_reference_paths.py tests/contracts/test_backlot_contract.py -v`
Expected: PASS.

- [ ] **Step 5: Commit Task 13**

```powershell
git add pipeline_defs/storytelling-shorts.yaml skills/pipelines/storytelling-shorts/ skills/INDEX.md tests/test_storytelling_pipeline_schema.py
git commit -m "feat(2c): add storytelling-shorts beta manifest and 8 stage director skills"
```

---

## Milestone 5 — Final Verification & E2E Smoke Renders

### Task 14: Real E2E Smoke Renders (`cartoon-3d` & `hybrid-2d`) + Full Repo Test Suite Gate

**Files:**
- Test: `tests/test_phase2_e2e_smoke.py` (opt-in or local-deps-aware E2E smoke verifying `cartoon-3d` + `hybrid-2d` vertical outputs with `ffprobe`)

**Interfaces:**
- Consumes: `cartoon3d_renderer`, `story_short_renderer`, `short_audio_mixer`, `thumbnail_compositor`, `ffprobe`
- Produces: verified real MP4 deliverables for both `cartoon-3d` and `hybrid-2d` (`1080x1920 @ 30fps`, `48kHz stereo` audio, Vietnamese word-by-word captions) + green full repository `pytest` run.

- [ ] **Step 1: Run real `cartoon-3d` E2E smoke render**

Render a 2-scene (`~6s` total) `DioramaShort` clip with procedural 2D paper-cutout character + Vietnamese word-by-word captions + `short_audio_mixer` (`48kHz stereo`) + `concat_scenes_safe` into a temporary test output directory; verify with `ffprobe` (`1080x1920`, `30fps`, `yuv420p`, `48000Hz`, `2ch`, non-zero duration) and Pillow (`mean_luma >= 5.0`). Clean temporary files after check.

- [ ] **Step 2: Run real `hybrid-2d` (`StoryShort916`) E2E smoke render**

Render a 2-scene (`~6s` total: 1 synthetic PNG image + 1 synthetic FFmpeg MP4 clip) `StoryShort916` video with Vietnamese word-by-word captions + `48kHz stereo` audio via `story_short_renderer`; verify with `ffprobe` (`1080x1920`, `30fps`, `48000Hz`, `2ch`). Clean temporary files after check.

- [ ] **Step 3: Run full repository `pytest` suite (all 218+ test files)**

Run: `pytest`
Expected: ALL tests PASS (zero regressions in Phase 1, contracts, Backlot, or checkpoint tests).

- [ ] **Step 4: Verify git branch hygiene & `CLAUDE.md`/`AGENTS.md` directory tree accuracy**

Run:
```powershell
git status --short
git diff main --stat
```
Expected:
- On branch `feat/phase2-blueprint-storytelling-package`.
- Zero untracked Phase 2 files left uncommitted; `_e2e_run/` and `assets/**/temp_*.wav` are NOT staged or committed.
- `CLAUDE.md` and `AGENTS.md` directory trees match the actual files created in Phase 2.

- [ ] **Step 5: Commit any final verification test (`tests/test_phase2_e2e_smoke.py`)**

```powershell
git add tests/test_phase2_e2e_smoke.py
git commit -m "test(phase2): add E2E smoke verification for cartoon-3d and hybrid-2d renders"
```
