# Phase 2 Architecture Design (v2) — `openmontage-cooking`

**Ngày:** 2026-12-20  
**Trạng thái:** v2 — Ready for Final Approval (đã tích hợp đầy đủ Phase 2 Design Review R0–R7 và chốt phương án 1A–5A)  
**Phạm vi:** Nâng cấp `openmontage-cooking` từ Phase 1 (`cooking-asmr` 9:16 không thoại) sang hệ thống sản xuất video ngắn đa dòng khép kín (`0đ` phí API ngoài, độc lập 100% trong repo) theo lộ trình **Bước 0 → Mốc 0 (Spike) → Mốc 2A → Mốc 2B → Mốc 2C**:
- **Bước 0 (Foundation):** Tạo branch mới từ `main` (`feat/phase2-blueprint-storytelling-package`), nâng cấp đồng bộ 6 file chỉ dẫn root (`CLAUDE.md`, `AGENTS.md`, `CODEX.md`, `COPILOT.md`, `CURSOR.md`, `AGENT_GUIDE.md`) với bản đồ kiến trúc, cây thư mục và 4 quy tắc hành vi từ `multica-ai/andrej-karpathy-skills`.
- **Mốc 0 (Hardware & Alignment Spike):** Đo thực tế trên GTX 1660 SUPER 6GB (1 cảnh 5s 3D + sub tiếng Việt + 1 câu VoiceStudio + alignment) để chốt ngưỡng `max_wall_time_minutes` và xác nhận `cartoon-3d` vs `hybrid-2d` làm mặc định thực tế.
- **Mốc 2A:** Mở rộng hạ tầng Reference Video sẵn có (`video_analysis_brief` + wrapper mỏng trên `video_analyzer` + `skills/meta/video-reference-analyst.md`) để lưu tái sử dụng tại `blueprints/<slug>/`, chấm điểm hook tiếng Việt (`hook_scorer` + golden fixture 20 hook) và sinh 10 kịch bản tiếng Việt có gate chọn/tạo lại hook.
- **Mốc 2B:** Chuẩn hóa `schemas/artifacts/video_metadata.schema.json` (`output/<project>/metadata.json`) + stage `publish` 2 pha theo convention 11 pipeline sẵn có (`publish-director.md` trỏ về `skills/core/youtube-packaging.md`) — Pha 1 chấm 10→3 title, description (≤ 120 ký tự đầu phủ từ khóa), `hashtags` (≤ 3) + `tags` (≤ 500 ký tự), thumbnail brief → duyệt → Pha 2 sinh `thumbnail_bg.png` (prompt tiếng Anh) + ghép chữ tiếng Việt ra `thumbnail.png` (`9:16` mặc định, `16:9` tùy chọn).
- **Mốc 2C:** Pipeline `storytelling-shorts` (`stability: beta`, audio-first bằng VoiceStudio local + `faster-whisper` có validator đối chiếu text gốc TTS, phụ đề chạy từng chữ, 2 chế độ hình ảnh: `cartoon-3d` xây mới độc lập trong `cartoon3d-composer/` và `hybrid-2d` giữ nguyên `muse2api_image`/`muse2api_video`).

---

## 1. Mục tiêu & Lý do (Intent & Why)

Phase 1 đã chứng minh `openmontage-cooking` có thể xuất video dọc `9:16` (`1080x1920 @ 30fps`, `48kHz stereo`) với chi phí cloud API `0đ` qua `muse2api` local, FFmpeg và Remotion (`CookingShort916`). Tuy nhiên, để vận hành sản xuất nội dung thực tế hàng ngày, hệ thống còn 3 nút thắt:

1. **Nhân bản "vỏ" Video A thành kho 10 kịch bản tiếng Việt:** OpenMontage đã có `video_analyzer`, `video_analysis_brief` và `skills/meta/video-reference-analyst.md`, nhưng chưa lưu kho tái sử dụng cho series 10 tập, chưa có chấm điểm hook tiếng Việt và chưa có vòng gate chọn/tạo lại hook.
2. **Dòng video kể chuyện có thoại + sub chạy từng chữ + nhân vật đồng nhất:** `cooking-asmr` là zero-TTS (`30–60s`). Dòng storytelling (`45–90s`) cần giọng đọc tiếng Việt tự nhiên (VoiceStudio local `clone`-only), timing audio-first được kiểm chứng bằng text gốc TTS, nhân vật đồng nhất qua 10–16 cảnh (`cartoon-3d` procedural hoặc `hybrid-2d` Character Sheet), và phụ đề chạy từng chữ chuẩn Shorts.
3. **Đóng gói đầu ra sẵn đăng:** `metadata.json` chưa có schema cứng, chưa nối vào stage `publish` để chấm title, tách đúng `hashtags` vs `tags`, viết description tối ưu search và sinh thumbnail ghép chữ tiếng Việt sau khi người dùng duyệt.

---

## 2. Goals, Non-Goals & Anti-Goals

### Goals
- **Tái sử dụng trọn vẹn hạ tầng lõi của OpenMontage:** Mọi artifact mới đều có JSON schema, đi qua `lib/checkpoint.py`, hiển thị được trên **Backlot**, ghi đủ `decision_log` append-only và `cost_log`.
- **Tái sử dụng 1 Video A cho cả series 10 tập:** Phân tích 1 lần bằng `video_analyzer` mở rộng → lưu `blueprints/<ref-slug>/video_analysis_brief.json` + `ideas.json` (10 kịch bản tiếng Việt có điểm hook + gate chọn/tạo lại).
- **Hỗ trợ 3 dòng video thành phẩm (`1080x1920 @ 30fps`, `48kHz stereo`):**
  1. `cooking-asmr` (giữ nguyên 100% `muse2api_image`/`muse2api_video` + `CookingShort916`).
  2. `storytelling-shorts` mode `cartoon-3d` (thế giới 3D Diorama/Painted/PBR với nhân vật 2D paper-cutout procedural đồng nhất 100%, chuyển động khớp giọng nói tiếng Việt, burn word-by-word captions trong 1 pass render).
  3. `storytelling-shorts` mode `hybrid-2d` (Character Sheet + `muse2api_image` neo `reference_image` + `muse2api_video` chọn lọc cho 2–3 cảnh hero hoặc bật per-scene đến toàn bộ video).
- **Đóng gói sẵn đăng có kiểm soát (`publish` 2 pha):** Duyệt chữ ở Pha 1 rồi mới gọi `muse2api_image` + `thumbnail_compositor` xuất `thumbnail_bg.png` & `thumbnail.png` (`9:16` mặc định, `16:9` tùy chọn) ở Pha 2.
- **Độc lập 100% trong `openmontage-cooking`:** Mọi engine, assets, voice catalog, skill, scorer đều nằm gọn trong repo; không trỏ sang `../video-factory` hay `../.agents/skills`.

### Non-Goals
- Không tự động upload/đăng video lên YouTube/TikTok/Facebook API (`publish` chỉ xuất gói sẵn copy-paste + `thumbnail.png`, kết thúc bằng *"ship it, or change it?"*).
- Không dùng cloud TTS / cloud video API trả phí làm mặc định (vẫn tương thích `ToolRegistry`/`tts_selector` khi người dùng tự nạp key).
- Không hỗ trợ HyperFrames cho `cooking-asmr` hay `storytelling-shorts` trong Phase 2 (nhưng vẫn **bắt buộc present cả Remotion và HyperFrames** ở stage `idea` theo HARD RULE của `AGENT_GUIDE.md`).
- Không bao gồm việc nạp kho BGM/SFX thương mại hoàn chỉnh (Gap 4 vận hành nội dung chạy song song, **trừ 1 voice sample fixture tối giản** bắt buộc commit trong `assets/voices/` để smoke-test 2C).

### Anti-Goals
- Làm gãy bất kỳ test nào trong toàn bộ suite hiện có (`218` test files, đặc biệt `tests/contracts/*` và `remotion-composer/` React 18).
- Tạo đường ống phân tích/metadata song song không qua schema, checkpoint, Backlot hay `decision_log`.
- Trỏ đường dẫn cứng sang repo ngoài (`../video-factory`, `../.agents/skills`).
- Gửi prompt tiếng Việt sang `muse2api_image` hoặc `muse2api_video`.
- Sinh `thumbnail_bg.png` / `thumbnail.png` trước khi người dùng chốt Pha 1.
- Dùng voice `design` trên VoiceStudio hoặc trộn 2 giọng TTS trong cùng 1 video.
- Render 3D làm tràn ổ C: (thiếu `REMOTION_TMP`) hoặc trả clip đen mà không fallback `angle` → `swangle`.

---

## 3. Ràng buộc cứng, Governance & Chiến lược Git Branch

### 3.1. Chiến lược Git Branch & Tracking
- **Giữ `main` sạch ở trạng thái Phase 1.**
- **Bước 0:** Tách nhánh mới trực tiếp từ `main`: `feat/phase2-blueprint-storytelling-package`.
- Commit sạch theo từng mốc (`Bước 0` → `Mốc 0` → `2A` → `2B` → `2C`). Không commit file rác untracked hiện có (`_e2e_run/`, `assets/sfx/*/temp_*.wav`, `assets/bgm/chill/temp_chill_bgm.wav`).
- Chỉ merge vào `main` sau khi toàn bộ test suite + contract tests + E2E smoke tests xanh và được người dùng duyệt.

### 3.2. Ràng buộc kỹ thuật & Ngôn ngữ
- **Chi phí API ngoài: `0đ` mặc định.** Chỉ gọi HTTP loopback tới `muse2api` (`http://127.0.0.1:18610`) và `VoiceStudio` (`http://127.0.0.1:3900`).
- **Tách bạch ngôn ngữ 2 lớp (Hard Rule):**
  - Giao tiếp người dùng, `ideas.json` (10 kịch bản), hooks, `script`, `publish_package.md`, `thumbnail_text` hiển thị bằng **tiếng Việt** (hoặc ngôn ngữ user chọn).
  - **100% prompt gửi sang `muse2api_image` và `muse2api_video`** (ảnh cảnh, Character Sheet, clip video, `thumbnail_bg.png`) **bắt buộc viết bằng tiếng Anh**.
- **Bảo vệ VRAM (GTX 1660 SUPER 6GB) & Ổ C::**
  - Luôn gọi `POST /system/flush-memory` tới VoiceStudio sau batch TTS, trước `faster-whisper` và Remotion WebGL.
  - Mọi lệnh render 3D bắt buộc đặt `REMOTION_TMP` / `TMP` / `TEMP` vào `projects/<id>/_remotion_tmp` (ổ D:) và dọn sạch sau render.

### 3.3. Tuân thủ Luật cứng `AGENT_GUIDE.md` & Backlot Integration
1. **Present Both Composition Runtimes (HARD RULE):** `storytelling-shorts/idea-director.md` áp dụng đúng mẫu đã pass contract test của `cooking-asmr/idea-director.md`: trình bày cả Remotion và HyperFrames, ghi `render_runtime_selection` vào `decision_log` với `options_considered` chứa cả hai (nêu `rejected_because` cho HyperFrames: chưa có parity cho `cartoon3d-composer` / `StoryShort916` word-caption burn).
2. **`composition_mode` cho `cartoon-3d`:** Khóa rõ `composition_mode: "templated"` trong `decision_log` (biến thể từng tập qua `C3DSceneSpec`: palette, lighting, camera recipe, props, nhân vật — phù hợp sản xuất series/batch ổn định theo ngoại lệ batch output của `AGENT_GUIDE.md`).
3. **Append-only `decision_log` theo cặp `(category, subject)` chuẩn:** Khi người dùng thay đổi lựa chọn giữa run, bắt buộc append entry mới dùng **chính xác cùng `(category, subject)`** (đẩy lựa chọn cũ sang `options_considered` + `rejected_because`):
   | Gate đổi quyết định | `category` | `subject` |
   | :--- | :--- | :--- |
   | Chọn / tạo lại hook (2A & `script`) | `hook_selection` | `"Hook 3 giây đầu"` |
   | Chọn / đổi visual mode (`cartoon-3d` ↔ `hybrid-2d`) | `visual_mode_selection` | `"Storytelling visual mode"` |
   | Khóa runtime / fallback `angle` → `swangle` | `render_runtime_selection` | `"Composition runtime"` |
   | Chọn `templated` cho 3D look | `composition_mode` | `"Composition authoring mode"` |
   | Chọn / sửa title ở `publish` Pha 1 | `title_selection` | `"YouTube title"` |
4. **`cost_log` (0đ vẫn ghi đủ):** Mọi call `muse2api_*`, `voicestudio_tts`, `cartoon3d_renderer`, `remotion_overlay` đều ghi entry vào `cost_log` với `cost_usd: 0.0` kèm `metadata.compute_duration_sec` và `metadata.device` để đo chi phí thời gian/GPU thực tế.
5. **Escalate Blockers 5 bước (`VoiceStudio` tắt port `:3900`):** Khi preflight `GET /profiles` thất bại → dừng ngay và báo theo đủ 5 bước của `AGENT_GUIDE.md` (1. đã thử gì, 2. lỗi gì, 3. phân loại lỗi dịch vụ local chưa chạy, 4. các lựa chọn: bật app VoiceStudio Electron **hoặc** chọn degraded path local `piper_tts` cho cả video, 5. khuyến nghị mở VoiceStudio để giữ chất lượng giọng tiếng Việt clone). **Tuyệt đối không tự fallback và không trộn 2 giọng trong cùng 1 video.**
6. **Backlot Integration:** Tất cả stage mới (`storytelling-shorts`, `publish`), artifact chuẩn (`video_analysis_brief`, `video_metadata`, `publish_log`), `partial_progress` trong `assets`/`edit`, và các `(category, subject)` ở `decision_log` đều ghi đúng đường dẫn chuẩn trong `projects/<project-id>/` để Backlot living storyboard (`backlot/` + `tests/contracts/test_backlot_contract.py`) hiển thị đầy đủ không mất trạng thái.

---

## 4. Các phương án đã cân nhắc (Approaches)

| Phương án | Kiến trúc | Đánh đổi | Quyết định |
| :--- | :--- | :--- | :--- |
| **Phương án A (Đã chọn)** | Giữ nguyên `remotion-composer/` (React 18) cho Phase 1 + `StoryShort916`; dựng mới **`cartoon3d-composer/`** (React 19 + Remotion + Three.js + R3F v9 + postprocessing v3 + `n8ao` + bản nội bộ `CaptionOverlay.tsx` render 1 pass). Chèn **Mốc 0 Spike** để gỡ rủi ro phần cứng 6GB VRAM trước, rồi triển khai theo giá trị **`2A → 2B → 2C`**. | Tốn thêm ~300MB ổ D: cho `node_modules` riêng của `cartoon3d-composer/`, đổi lại **0 rủi ro vỡ Phase 1**, 0 conflict `upstream`, có đủ `n8ao` + R3F v9, và đo thật phần cứng trước khi chốt mặc định 2C. | **CHỌN** |
| **Phương án B** | Tách `cartoon3d-composer/` giống A nhưng build toàn bộ `2C` trước `2A`/`2B`. | `cooking-asmr` phải chờ lâu mới có tự động phân tích Video A và stage `publish`. | Loại |
| **Phương án C / C-Safe** | Gộp Three.js vào `remotion-composer/` (React 19 gây vỡ Phase 1 & conflict `upstream`; React 18 R3F v8 mất `n8ao` v3 và vẫn chạm `remotion-composer/package.json`). | Ít hơn 1 thư mục `node_modules` nhưng rủi ro bảo trì cao hơn. | Loại |

---

## 5. Kiến trúc chi tiết (`Bước 0 → Mốc 0 → 2A → 2B → 2C`)

```mermaid
flowchart TB
    VA["Video A (URL / .mp4)"] --> EX["Mốc 2A: blueprint_enricher (wrapper mỏng trên video_analyzer)<br/>+ Vision Agent (skills/meta/video-reference-analyst.md)"]
    EX --> VAB["video_analysis_brief (artifact chuẩn + cache blueprints/<slug>/)"]
    VAB --> ID10["10 Kịch bản Tiếng Việt + hook_scorer (ideas.json)"]
    ID10 --> HG{"Gate: Chọn hook này hay tạo lại?<br/>(re-log decision_log)"}
    HG -- "Tạo lại" --> ID10
    HG -- "Chốt 1 kịch bản" --> RT{"speech_ratio 3 vùng"}

    RT -- "< 0.10" --> P1["Pipeline: cooking-asmr<br/>(Giữ nguyên Phase 1: muse2api + CookingShort916)"]
    RT -- "0.10 - 0.35 (Vùng xám)" --> ASK["Hỏi người dùng chọn pipeline"]
    ASK --> P1
    ASK --> P2
    RT -- "> 0.35" --> P2["Mốc 2C: storytelling-shorts (beta)<br/>VoiceStudio + Whisper + Text Ground-Truth Validator"]

    P2 --> VM{"visual_mode (chốt mặc định sau Mốc 0 Spike)"}
    VM -- "cartoon-3d" --> C3D["cartoon3d-composer/ (React 19 + Three.js + n8ao)<br/>Per-scene 1-pass 3D + CaptionOverlay"]
    VM -- "hybrid-2d" --> H2D["Character Sheet -> muse2api_image<br/>+ muse2api_video (hero/per-scene) -> StoryShort916"]

    P1 --> REV["review: ffprobe QA -> final_review<br/>+ video_metadata (output/<project>/metadata.json)"]
    C3D --> REV
    H2D --> REV

    REV --> PKG1["Mốc 2B: Stage publish — Pha 1<br/>title_scorer (10->3) + Description (<=120 chars)<br/>+ hashtags (<=3) + tags (<=500 chars) + Thumbnail Brief"]
    PKG1 --> PG{"Gate: Chọn title & duyệt brief<br/>(re-log decision_log)"}
    PG -- "Chỉnh sửa" --> PKG1
    PG -- "Chốt" --> PKG2["Stage publish — Pha 2<br/>Prompt EN -> muse2api_image (thumbnail_bg.png)<br/>-> thumbnail_compositor (VI <=3 từ, 9:16/16:9) -> thumbnail.png<br/>+ publish_package.md/.json + publish_log"]
```

---

### 5.1. Bước 0 (Foundation) — Branch mới + Đồng bộ 6 file Agent Docs + Karpathy Rules

1. **Tạo branch:** `git checkout -b feat/phase2-blueprint-storytelling-package` từ `main`.
2. **Đồng bộ đầy đủ 6 file chỉ dẫn root (`R2-2`):**
   - `CLAUDE.md` (Claude Code) & `AGENTS.md` (Codex): giữ nguyên dòng bắt buộc đọc `AGENT_GUIDE.md` (Rule Zero) ở đầu file; bổ sung **Bản đồ Kiến trúc Phase 1+2**, **Cây cấu trúc thư mục đầy đủ**, quy tắc ngôn ngữ 2 lớp VI/EN, và **4 quy tắc hành vi từ `https://github.com/multica-ai/andrej-karpathy-skills`**:
     1. **Think Before Coding:** Không đoán ngầm; nêu rõ giả định; trình bày nhiều cách hiểu khi yêu cầu mơ hồ; góp ý khi có cách đơn giản hơn; dừng hỏi ngay khi chưa rõ.
     2. **Simplicity First:** Code tối thiểu giải quyết đúng yêu cầu; không speculative engineering / abstraction sớm cho code dùng 1 lần / nhánh xử lý tình huống bất khả thi; vượt qua *Senior Engineer Test*.
     3. **Surgical Changes:** Chỉ chạm đúng file/dòng phục vụ yêu cầu; giữ nguyên style repo; dọn import/biến/hàm thừa do *chính mình* sinh ra, không tự ý đụng dead code có sẵn; mọi dòng diff truy ngược được về yêu cầu.
     4. **Goal-Driven Execution:** Biến mọi task thành tiêu chí kiểm chứng được (test lỗi trước → làm pass; refactor → test pass trước và sau); chia bước rõ `Step -> verify: [check]`.
     5. **Trivial Tasks Exemption:** Sửa nhỏ hiển nhiên (typo/1 dòng) dùng phán đoán linh hoạt, không rườm rà.
   - `CODEX.md`, `COPILOT.md`, `CURSOR.md`: rà soát và đồng bộ pointer/tóm tắt workspace `openmontage-cooking` khớp `CLAUDE.md` & `AGENTS.md` để không lệch nhau.
   - `AGENT_GUIDE.md`: cập nhật bảng **Available Pipelines** (thêm `storytelling-shorts` `beta`), cập nhật mục **Reference Video Entry Point** nối tới quy trình 10 kịch bản + `hook_scorer`.
   - `.env.example`: khai báo đủ 6 biến `VOICESTUDIO_*` với **giá trị rỗng** để pass `tests/contracts/test_env_example.py`.
3. **Cây cấu trúc thư mục chuẩn (được ghi vào `CLAUDE.md` & `AGENTS.md` và cập nhật lại sau mỗi mốc):**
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

---

### 5.2. Mốc 0 (Spike) — Đo phần cứng GTX 1660 SUPER 6GB & Alignment tiếng Việt

Chạy trước khi chốt mặc định 2C (và trước khi đặt `max_wall_time_minutes` cho `storytelling-shorts.yaml`):
1. **Phạm vi đo (throwaway benchmark nhỏ trong 1 ngày):**
   - Khởi tạo tối thiểu `cartoon3d-composer/` (`DioramaShort` + `n8ao` + `CaptionOverlay` tiếng Việt) và render **1 cảnh 5 giây (`1080x1920 @ 30fps`)** trên máy thật với `--gl angle` (và đo thêm `--gl swangle` nếu `angle` ra frame đen).
   - Chạy **1 câu tiếng Việt** qua VoiceStudio `:3900` (`clone`) + `flush-memory` + `faster-whisper` + validator đối chiếu text gốc.
2. **Số liệu phải thu:** thời gian render 5s (`angle` vs `swangle`), đỉnh VRAM (MB), `mean_luma`, độ trôi word-timestamps so với text gốc.
3. **Quy tắc Go/No-Go sau Spike:**
   - Nếu `angle` chạy mượt (**≤ 60 giây cho 1 cảnh 5s**, không OOM, `mean_luma >= 5.0`) → giữ **`cartoon-3d` làm mặc định** cho `storytelling-shorts`, đặt `max_wall_time_minutes` thực tế từ số đo (VD: `30–45` phút cho 14 cảnh).
   - Nếu bắt buộc rơi xuống `swangle` và mất quá lâu (**> 120 giây cho 1 cảnh 5s**) → đảo **`hybrid-2d` làm mặc định** cho `storytelling-shorts` và giữ `cartoon-3d` là tùy chọn (hoặc tắt `n8ao` nặng trên profile 6GB) sau khi báo người dùng chốt.

---

### 5.3. Mốc 2A — Mở rộng `video_analysis_brief` + 10 Kịch bản Tiếng Việt + `hook_scorer`

#### A. Mở rộng `video_analysis_brief` & Wrapper mỏng `tools/analysis/blueprint_enricher.py`
- **Không tạo định dạng `style_blueprint.json` ngoài hệ** (`R1-1A`): sử dụng trực tiếp artifact chuẩn **`video_analysis_brief`** (`schemas/artifacts/video_analysis_brief.schema.json`, đã nằm trong `SUPPLEMENTARY_ARTIFACTS`, Backlot và `cooking-asmr.yaml`).
- Bổ sung vào nhánh `metadata` của `video_analysis_brief`:
  - `blueprint_slug`, `cut_timestamps[]`, `scene_durations[]`, `audio_energy_peaks[]`, `speech_ratio` (`0.0–1.0`), `routing_decision` (`"cooking-asmr"` | `"storytelling-shorts"` | `"ask_user"`), `hook_pattern`, `text_timing` (`has_on_screen_text` — **suy luận bởi Vision agent từ keyframes**, `text_style_notes`, `suggested_overlay_mode`), `ideas_backlog_path`.
- **Wrapper orchestration mỏng (`R1-2`):** `tools/analysis/blueprint_enricher.py` (`BaseTool`, `name = "blueprint_enricher"`, `capability = "analysis"`) **không viết lại** `video_downloader`, `scene_detect`, `frame_sampler`, `transcriber`, `audio_energy`, `audio_probe`. Nó gọi trực tiếp `video_analyzer` (đã điều phối các tool trên), bổ sung tính `speech_ratio` 3 vùng và lưu cache tái sử dụng tại `blueprints/<ref-slug>/video_analysis_brief.json` + `keyframes/`.
  - Nếu `source` là URL bị chặn (VD Facebook Reels yêu cầu login) → báo lỗi có cấu trúc theo 5 bước yêu cầu file `.mp4` local.
- **Phân loại pipeline theo dải 3 vùng (`R4-4`):**
  - `speech_ratio < 0.10` → tự đề xuất `cooking-asmr`.
  - `speech_ratio > 0.35` → tự đề xuất `storytelling-shorts`.
  - **`0.10 <= speech_ratio <= 0.35` (vùng xám)** → đặt `routing_decision = "ask_user"`, bắt buộc hỏi người dùng chọn pipeline.

#### B. Cửa vào duy nhất: Mở rộng `skills/meta/video-reference-analyst.md` (`R1-3`)
- Không tạo cửa vào song song thứ 2. Giữ `skills/meta/video-reference-analyst.md` là cửa vào duy nhất từ `AGENT_GUIDE.md` → **Reference Video Entry Point**, mở rộng thêm bước nối tiếp:
  1. Gọi `blueprint_enricher` → lấy `video_analysis_brief` + `keyframes/`.
  2. Agent dùng Vision đọc keyframes, điền `style_profile`, `content_analysis.hook_technique`, `metadata.text_timing.has_on_screen_text` (ghi rõ suy luận Vision) và `replication_guidance`.
  3. Sinh **10 kịch bản mới bằng tiếng Việt** (giữ "vỏ", 100% khác "ruột") lưu vào `blueprints/<ref-slug>/ideas.json`, mỗi kịch bản chạy qua `hook_scorer` kèm điểm + điểm yếu nhất.
  4. **Gate bắt buộc hỏi người dùng:** chọn `#1..#10` để vào pipeline, và **chốt hook của ý đó hay tạo lại bộ 5–10 hook mới?** (nếu tạo lại hoặc đổi hook → re-log `decision_log` với `("hook_selection", "Hook 3 giây đầu")`).
  5. Khi chốt → truyền `video_analysis_brief` + ý tưởng đã chọn vào stage `idea` của `cooking-asmr` hoặc `storytelling-shorts`, đánh dấu `status: "in_progress"` → `"produced"` trong `ideas.json`.

#### C. Chấm điểm Hook tiếng Việt & Anh: `tools/analysis/hook_scorer.py`
- Kế thừa `BaseTool` (`name = "hook_scorer"`, `capability = "analysis"`, `runtime = ToolRuntime.LOCAL`), kèm bảng 21 mẫu hook song ngữ nội bộ `tools/analysis/hook_formulas.json`.
- **Công thức 5 trục (hỗ trợ Unicode `vi` & `en`):**
  - `SPECIFICITY` (khởi điểm `34`, `+22`/số liệu-thời gian-`%`, `+6`/danh từ riêng tối đa `+18`, `-16`/từ mơ hồ, `-5`/từ đệm).
  - `ADDRESS` (khởi điểm `26`, `+20`/từ xưng hô trực tiếp, `+30` nếu nằm trong 6 từ/âm tiết đầu).
  - `STAKES` (khởi điểm `22`, `+26`/từ rủi ro-mất mát, `+14` nếu kèm số liệu cụ thể).
  - `CURIOSITY` (khởi điểm `24`, `+17`/từ mở tò mò, `+18` kết thúc `?`, `-18` nếu tự đóng bằng *"bởi vì/because..."*).
  - `BREVITY` (**R5-2 — chốt 1 đơn vị duy nhất:** đếm **âm tiết tách theo khoảng trắng** cho tiếng Việt, dải tối ưu **`10–28` âm tiết** tương ứng 3–5 giây đọc; tiếng Anh `9–24` từ; ngắn hơn `-11`/đơn vị sàn `30`, dài hơn `-7`/đơn vị sàn `10`).
  - `verdict = round(0.6 * mean(5 trục) + 0.4 * min(5 trục))` → `STRONG (>= 72)`, `WORKABLE (55–71)`, `WEAK (< 55)`.
- **Hiệu chuẩn bằng Golden Fixture (`R5-1`):** Tạo bộ **`tests/fixtures/vietnamese_hooks_golden.json`** gồm **20 hook tiếng Việt** đã gán nhãn (tốt / trung bình / kém — mình tạo bản nháp để bạn duyệt/chỉnh nhãn trong quá trình implement 2A) và viết test kiểm chứng `hook_scorer` xếp hạng khớp thứ tự nhãn (không để điểm số thành magic number trang trí).

---

### 5.4. Mốc 2B — Schema `video_metadata` + Stage `publish` 2 pha + `thumbnail_compositor`

#### A. Schema có kiểu `schemas/artifacts/video_metadata.schema.json` (`R1-6A`)
- Định nghĩa schema chính thức (đăng ký trong `schemas/artifacts/__init__.py`) cho dữ liệu bàn giao từ `review` sang `publish`, đồng thời ghi bản mirror JSON UTF-8 ra `output/<project>/metadata.json` để công cụ ngoài đọc trực tiếp:
  - Giữ tương thích ngược 100% các trường Phase 1 (`title_candidates`, `dish_name`, `ingredients`, `text_overlay_mode`, `duration_sec`, `scenes`).
  - Bổ sung chuẩn hóa: `schema_version: "2.0"`, `project_id`, `pipeline_type`, `visual_mode`, `language`, `hook`, `summary`, `aspect_ratio`, `transcript` (optional).
- **Chốt phân quyền artifact sạch (`R7-6`):** Trong cả `cooking-asmr.yaml` và `storytelling-shorts.yaml`:
  - `compose` → `produces: [render_report]`
  - `review` → `produces: [final_review, video_metadata]` (và xuất `output/<project>/metadata.json`)
  - `publish` → `required_artifacts_in: [render_report, final_review, video_metadata]`, `produces: [publish_log]`
  - Bật `extensions.custom_tools: true` trên `cooking-asmr.yaml` (`R1-5`).

#### B. Tool chấm điểm Title & Thumbnail pairing: `tools/analysis/title_scorer.py`
- Kế thừa `BaseTool` (`name = "title_scorer"`, `capability = "analysis"`, `runtime = ToolRuntime.LOCAL`).
- **Luật chấm (Unicode `vi` & `en`):**
  - Ngưỡng độ dài: `HARD = 100`, `DESKTOP = 60`, `MOBILE = 40` ký tự (trả preview phần 40 ký tự đầu mobile).
  - `shouting`: phạt nếu `> 2` từ (> 2 ký tự) VIẾT HOA TOÀN BỘ.
  - `vague`, `no-number`, `front-load` (3 âm tiết/từ đầu không phải toàn stopwords), câu hỏi mở `?`.
  - **Ghép cặp `thumbnail_text` (`R5-3`):**
    - `thumb-length`: phạt nếu `> 3` từ trên thumbnail.
    - `duplicate`: đổi thành phân mức thông minh — **trùng 1 từ thực = cảnh báo mềm (warning, không trừ điểm nặng)** để giữ keyword nhận diện cho Shorts tiếng Việt; **trùng ≥ 2 từ thực = phạt lỗi (`issue`)**.
  - `score = max(0, min(100, 100 - 14 * len(issues) + 4 * len(good)))`.

#### C. Convention Skill & Quy trình `publish` 2 pha (`R1-4A`, `R6-1`, `R6-2`, `R0-1`)
- **Đúng convention 11 pipeline sẵn có:**
  - `skills/core/youtube-packaging.md` (lõi nghiệp vụ dùng chung, đăng ký vào `skills/INDEX.md`).
  - `skills/pipelines/cooking-asmr/publish-director.md` & `skills/pipelines/storytelling-shorts/publish-director.md` đều trỏ về `skills/core/youtube-packaging.md` + bổ sung ngữ cảnh riêng từng pipeline.
  - Hỗ trợ chạy độc lập cho project cũ đã có `output/<project>/metadata.json`.
- **Pha 1 — Gói chữ & Gate duyệt (KHÔNG gọi `muse2api_image`):**
  1. Đọc `video_metadata` / `output/<project>/metadata.json`.
  2. Sinh **10 title**, chạy `title_scorer` → trình bày **Top 3** kèm điểm, issues, warnings.
  3. Viết **Description (`R6-2`)**: **≤ 120 ký tự đầu tiên** (phần hiển thị trước nút *…xem thêm*) bắt buộc phủ từ khóa tìm kiếm chính (có assertion kiểm được), sau đó mới tới nội dung chi tiết/nguyên liệu.
  4. **Tách đôi rõ ràng (`R6-1`):**
     - `hashtags`: **tối đa 3 hashtag** (đặt ở cuối description, vì YouTube chỉ hiển thị 3 hashtag đầu và bỏ qua nếu > 15).
     - `tags`: danh sách tag riêng cho ô YouTube Studio Tags, **tổng độ dài ≤ 500 ký tự**.
  5. Kiểm tra **3 search query** mục tiêu khớp với title và 120 ký tự đầu description.
  6. Soạn **Thumbnail Brief** (`9:16` mặc định cho Shorts cover, hỗ trợ `16:9` tùy chọn — `R0-1`) + `thumbnail_text` tiếng Việt **≤ 3 từ**.
  7. Ghi checkpoint `publish` trạng thái `awaiting_human` → dừng hỏi người dùng chốt (*"ship it, or change it?"*). Mọi thay đổi title sau khi duyệt đều re-log `decision_log` `("title_selection", "YouTube title")`.
- **Pha 2 — Sinh nền & Ghép chữ tiếng Việt (CHỈ chạy sau khi người dùng chọn xong Pha 1):**
  1. Dịch thumbnail brief đã chốt sang prompt **100% tiếng Anh** không có chữ (`no text, no typography, no watermark`, vùng trống tương phản cao cho text overlay).
  2. Gọi `muse2api_image` → lưu ảnh nền sạch tại `output/<project>/thumbnail_bg.png` (ghi `cost_log` `cost_usd: 0.0`).
  3. Gọi `tools/graphics/thumbnail_compositor.py` (`BaseTool`, Pillow + font `Be Vietnam Pro` ExtraBold / `Noto Sans` Bold nội bộ repo, safe-zone mặc định `9:16` `1080x1920`, hỗ trợ `16:9`, viền đen đậm + đổ bóng) ghép `thumbnail_text` tiếng Việt có dấu sắc nét lên `thumbnail_bg.png` → xuất `output/<project>/thumbnail.png`.
  4. Ghi `output/<project>/publish_package.json` & `publish_package.md` + hoàn tất checkpoint `publish` (`publish_log`, `status: "completed"`).

---

### 5.5. Mốc 2C — Pipeline `storytelling-shorts` (`stability: beta`, Độc lập 100% trong repo)

#### A. VoiceStudio TTS + Alignment Validator (`tools/audio/`)
1. **`tools/audio/tts_normalizer_vi.py`:** Chuẩn hóa số, `%`, tiền tệ, đơn vị, viết tắt tiếng Việt trước khi gửi OmniVoice.
2. **`tools/audio/voicestudio_tts.py`** (`BaseTool`, `name = "voicestudio_tts"`, `capability = "tts"`, `provider = "voicestudio"`, `runtime = ToolRuntime.LOCAL` — phải xuất hiện trong `provider_menu()` cho `tts` để pass `test_preflight_capability_coverage.py`):
   - Đọc `.env`: `VOICESTUDIO_BASE_URL`, `VOICESTUDIO_MODEL`, `VOICESTUDIO_VOICE_VI`, `VOICESTUDIO_NUM_STEP`, `VOICESTUDIO_VOICES_DIR`, `VOICESTUDIO_TIMEOUT_SEC` (khai báo trống trong `.env.example`, fallback default trong code: `http://127.0.0.1:3900`, `omnivoice`, `Quang-Toan`, `32`, `./assets/voices`, `180`).
   - **Wire contract chính xác (loopback, KHÔNG gửi `Authorization`):**
     - `GET {base_url}/profiles` → JSON list `[{"id", "name", "kind": "clone"|"design", "ref_text", ...}]`.
     - `POST {base_url}/profiles` → `multipart/form-data` (`name`, `kind="clone"`, `ref_text`, `ref_audio` binary) → JSON `{"id": "..."}`.
     - `POST {base_url}/v1/audio/speech` → JSON `{"model", "voice": "<profile_id>", "input": "<normalized>", "response_format": "wav", "language": "vi", "num_step": 32}` → **raw WAV bytes** (xác thực bằng `wave`).
     - `POST {base_url}/system/flush-memory` → POST rỗng best-effort (trả `bool`).
   - **4 Guardrail + Escalation 5 bước:** (1) preflight `GET /profiles` — nếu chết port thì escalate đúng 5 bước kèm gợi ý `piper_tts` như degraded path do người dùng tự quyết (`R3-5A`), không tự fallback; (2) `ensure_clone_voice_profile` cấm tuyệt đối `kind == "design"`, tự đăng ký `clone` từ `assets/voices/voice_catalog.json`; (3) `normalize_for_tts`; (4) `flush_voicestudio_vram` sau batch.
   - **Fixture tối giản cho smoke test (`R7-4`):** Commit 1 file mẫu giọng tối giản + `assets/voices/voice_catalog.json` nội bộ để 2C có thể smoke-test ngay trên repo sạch.
3. **Word-level Timestamps + Ground-Truth Text Validator (`R4-1`):**
   - Sau `flush_voicestudio_vram`, chạy `faster-whisper` trên `voice.wav` (tham khảo `skills/core/subtitle-sync.md`).
   - **Validator bắt buộc:** đối chiếu số lượng/chuỗi từ Whisper trả về với **text gốc đã gửi TTS** (ground truth):
     - Nếu sai lệch số từ `<= 5%`: map chính xác text gốc (đủ dấu tiếng Việt chuẩn 100%) vào mốc `start_sec`/`end_sec` của Whisper để chống lỗi chính tả dấu thanh.
     - Nếu sai lệch `> 5%` (hoặc Whisper thiếu đoạn): fallback chia thời lượng từng đoạn âm thanh thực tế theo **tỉ lệ số âm tiết/ký tự của text gốc** → đảm bảo `CaptionOverlay` và `rigTuples` không bao giờ mất từ hay sai dấu.

#### B. Workspace `cartoon3d-composer/` (Độc lập — React 19 + Three.js + Remotion)
- Đặt tại `openmontage-cooking/cartoon3d-composer/` (tách biệt hoàn toàn khỏi `remotion-composer/` React 18).
- **Stack:** Node `>= 22`, React `19`, Remotion `4.x`, `@remotion/three`, `three`, `@react-three/fiber` v9, `@react-three/postprocessing` v3 + `n8ao`, `zod`, TypeScript.
- **100% JSON-driven (`composition_mode: "templated"`):** Sinh JSON `C3DSceneSpec` → `C3DSceneProps` (validate bằng `zod`) truyền vào 3 composition cố định `DioramaShort`, `PaintedShort`, `CourtPBRShort`.
- **100% Procedural 2D Paper-Cutout Characters (0 gọi `muse2api`):** `src/lib/characters.ts` + `src/lib/toon.ts` vẽ nhân vật 2D paper-cutout (viền trắng `paperEdge`, biểu cảm, trang phục, đạo cụ từ `character_bible`, bóng đổ thật trên sàn 3D) + `src/lib/rig.ts` (nhịp thở liên tục + phản ứng theo `rigTuples`).
- **1-pass 3D + Sub tiếng Việt:** Chứa bản nội bộ `src/components/CaptionOverlay.tsx` (~220 dòng, font `Be Vietnam Pro`, safe-zone Shorts dưới-giữa, cờ `captionsEnabled`).
- **Tài nguyên & Skills nội bộ:** `assets/3d/` (procedural fallback sẵn + `.glb` nội bộ) và `skills/cartoon-3d/` (đăng ký vào `skills/INDEX.md`).
- `scripts/render.mjs`: nhận `--comp`, `--props`, `--out`, `--gl` (`angle` | `swangle`), `--scale`, `--still-frame <N>`, và pin cứng encoder x264 giống hệt nhau (`pix_fmt=yuv420p`, `profile=high`, `level=4.1`, closed GOP, keyframe đầu cảnh) giữa mọi lần render.

#### C. Tool Python `tools/video/cartoon3d_renderer.py`
- Kế thừa `BaseTool` (`name = "cartoon3d_renderer"`, `capability = "video_post"`, `runtime = ToolRuntime.LOCAL`).
- **QA 2 tầng:**
  - *Tầng 1 (Pre-render static QA trên `C3DSceneSpec`):* 3 lớp (`foreground/midground/background`), `hero_prop`, non-empty `beats`, `camera.center` (tọa độ 2D chuẩn hóa màn hình) nằm trong Shorts Safe-Zone (`x ∈ [0.04, 0.84]`, `y ∈ [0.08, 0.75]`).
  - *Tầng 2 (Post-still pixel QA trên PNG still preview bằng Pillow):* `mean_luma >= 5.0` (dưới 5.0 tự fallback `--gl swangle`), `luma_contrast >= 20.0`, `flat_area_ratio <= 0.65` (trượt → báo lỗi QA có cấu trúc để sửa spec tối đa 2 vòng).
- **`words_to_rig_tuples`:** Quy đổi `word_timestamps.json` (tiếng Việt chuẩn hóa) sang `[frame, len, stress]` cho `rig.ts`.
- **Render per-scene + `REMOTION_TMP` + Concat an toàn (`R4-3`):**
  - Đặt `REMOTION_TMP`/`TMP`/`TEMP` vào `projects/<id>/_remotion_tmp` và dọn sau render.
  - Nếu cảnh lẻ phải fallback sang `--gl swangle` → re-log `decision_log` `("render_runtime_selection", "Composition runtime")`.
  - Trước khi ghép các `scene_XX.mp4` ở `compose`: dùng `ffprobe` kiểm tra đồng bộ stream (`codec`, `pix_fmt`, `width`, `height`, `fps`, `profile`). **Khớp 100% → `concat -c:v copy` (mục tiêu 0 re-encode lần 2); nếu phát hiện sai lệch thông số giữa `angle` và `swangle` → tự chuyển sang controlled re-encode x264 `yuv420p` để không bao giờ vỡ ghép cảnh.**

#### D. Chế độ `hybrid-2d` (Giữ nguyên đường `muse2api_image` + `muse2api_video`)
- Duyệt **Character Sheet** (`muse2api_image`, prompt tiếng Anh) → sinh ảnh mọi cảnh qua `muse2api_image(..., reference_image=character_sheet)` (prompt 100% tiếng Anh, concurrency ≤ 2) → chạy `muse2api_video(..., reference_image=scene_frame)` cho các cảnh gắn `motion: "video"` (mặc định 2–3 cảnh hero/hook, linh hoạt bật per-scene tới 100% video, kèm chỉ thị clean-audio) → ghép bằng `remotion-composer/src/StoryShort916.tsx` (React 18, tái dùng `CaptionOverlay.tsx`, không đụng `CookingShort916.tsx`).

#### E. Shared Audio Mixer (`48kHz stereo` ducking)
- Tạo lõi chung `tools/audio/short_audio_mixer.py` (mà `cooking_audio_mixer.py` tái sử dụng để bảo toàn 100% Phase 1): hỗ trợ `voice_track` (`voice.wav` foreground) + `sfx_cues[]` (`-6 dB`) + `bgm_path` (`sidechaincompress` ducking mượt), verify `48kHz stereo` bằng `ffprobe`.

#### F. Manifest `pipeline_defs/storytelling-shorts.yaml` (`stability: beta`, 8 stages)
Tuân thủ 100% `schemas/pipelines/pipeline_manifest.schema.json` (`additionalProperties: false`, `production_modes: [cartoon-3d, hybrid-2d]`, `max_wall_time_minutes` chốt từ số đo Mốc 0 Spike):

| # | Stage | Artifact (`produces`) | Gate (`human_approval_default`) | Công việc chính |
| :--- | :--- | :--- | :---: | :--- |
| 1 | `idea` | `brief`, `decision_log` | `true` | Nhận chủ đề / `video_analysis_brief` + `ideas.json`; present cả Remotion & HyperFrames (HARD RULE); chọn `visual_mode`, look (`diorama`/`painted`/`pbr`), giọng VoiceStudio (`clone`), `captions`, `bgm_mood`; log `composition_mode: "templated"`. |
| 2 | `script` | `script` | `true` | Viết kịch bản tiếng Việt (`45–90s`), chạy `hook_scorer`, hỏi gate chốt/tạo lại hook (re-log `decision_log` nếu đổi). |
| 3 | `scene_plan` | `scene_plan` | `true` | **Audio-First:** `voicestudio_tts` sinh `voice.wav` → `flush-memory` → `faster-whisper` + ground-truth text validator ra `word_timestamps.json` → chia 10–16 cảnh khớp audio thật (`C3DSceneSpec` targets hoặc prompt **100% tiếng Anh** + nhãn `motion`). |
| 4 | `assets` | `asset_manifest` | `true` | **`cartoon-3d`:** Sinh & QA 2 tầng `C3DSceneSpec` + PNG still preview để duyệt.<br/>**`hybrid-2d`:** Duyệt Character Sheet → ảnh mọi cảnh → clip `muse2api_video` cho cảnh `motion: video`. |
| 5 | `edit` | `edit_decisions` | `false` | **`cartoon-3d`:** Render từng cảnh 1-pass (3D + `CaptionOverlay`) với WebGL fallback `angle`→`swangle`.<br/>**`hybrid-2d`:** Chuẩn hóa media `1080x1920 @ 30fps`, lập timeline `edit_decisions`. |
| 6 | `compose` | `render_report` | `false` | Mix audio `48kHz stereo` (`short_audio_mixer`). **`cartoon-3d`:** `ffprobe` verify stream → `concat -c:v copy` (hoặc controlled re-encode fallback) + mux audio.<br/>**`hybrid-2d`:** Render `StoryShort916.tsx` + audio. Xuất `output/<project>/final.mp4`. |
| 7 | `review` | `final_review`, `video_metadata` | `false` | `ffprobe` QA (`1080x1920`, `30fps`, `48kHz stereo`, `30–95s`), spot-check frames/sub tiếng Việt, xuất `output/<project>/metadata.json` khớp `video_metadata.schema.json`. |
| 8 | `publish` | `publish_log` | `true` | **Pha 1:** `title_scorer` (10→3), description (`≤ 120` ký tự đầu ăn search), `hashtags` (`≤ 3`) + `tags` (`≤ 500` chars), thumbnail brief (`9:16`/`16:9`, `≤ 3` từ) → dừng duyệt.<br/>**Pha 2 (sau khi chọn):** Prompt EN → `muse2api_image` (`thumbnail_bg.png`) → `thumbnail_compositor` → `thumbnail.png` + `publish_package.md/.json`. |

---

## 6. Quyết định để lại cho Builder (Builder Calls)

1. **Tổ chức helper chung `short_audio_mixer.py`:** Chia sẻ logic FFmpeg ducking với `cooking_audio_mixer.py` mà không thay đổi chữ ký hay hành vi Phase 1.
2. **Bảng từ khóa tiếng Việt chi tiết** cho `hook_scorer.py` & `title_scorer.py` (hiệu chuẩn vượt qua golden fixture 20 hook tiếng Việt).
3. **Chi tiết hình học/vật liệu procedural** bên trong `DioramaShort`, `PaintedShort`, `CourtPBRShort` (bảo đảm chạy được kể cả khi `assets/3d/` chưa có thêm `.glb` bên ngoài).
4. **Cập nhật các test `cooking-asmr`** (như `test_cooking_pipeline_schema.py`) sạch sẽ khi bổ sung stage `publish` và tách `compose`/`review`/`publish` không trùng artifact.

---

## 7. Tiêu chí nghiệm thu (Verification Criteria)

- **Toàn bộ test suite & Contract tests xanh (KHÔNG chỉ chạy lẻ vài file):**
  - Toàn bộ suite `pytest` hiện có của repo (`218` file test) + các test Phase 2 mới đều PASS.
  - Bắt buộc xanh toàn bộ nhóm contract tests chịu ảnh hưởng:
    - `tests/contracts/test_pipeline_catalog.py` (`storytelling-shorts.yaml` & `cooking-asmr.yaml` pass `pipeline_manifest.schema.json`)
    - `tests/contracts/test_agent_instruction_integrity.py` (6 file root đồng bộ, không rò secret)
    - `tests/contracts/test_env_example.py` (6 biến `VOICESTUDIO_*` có mặt và để trống trong `.env.example`)
    - `tests/contracts/test_skill_reference_paths.py` & `skills/INDEX.md` (mọi skill và path tham chiếu đều tồn tại thật)
    - `tests/test_preflight_capability_coverage.py` (`voicestudio_tts` xuất hiện trong capability `tts`)
    - `tests/contracts/test_runtime_presentation_contract.py` (present cả Remotion & HyperFrames ở `storytelling-shorts/idea-director.md`)
    - `tests/contracts/test_backlot_contract.py` (Backlot đọc được pipeline, checkpoint, Decisions rail mới)
    - `tests/lib/test_checkpoint_decision_validation.py`, `test_decision_log_approval_policy.py`, `test_checkpoint_noncanonical_stage.py`
- **Branch isolation:** Toàn bộ thay đổi nằm trên `feat/phase2-blueprint-storytelling-package` tách từ `main`; `git diff main` sạch, không chứa `_e2e_run/` hay `temp_*.wav`.
- **Mốc 0 (Spike):** Có báo cáo số đo thật trên GTX 1660 SUPER 6GB (thời gian 5s, VRAM, luma, alignment drift) trước khi khóa mặc định 2C.
- **Mốc 2A:** Unit tests cho `blueprint_enricher` (wrapper mỏng gọi `video_analyzer`, 3 vùng `speech_ratio`, fallback URL) và `hook_scorer` (tiếng Việt âm tiết + tiếng Anh + **pass golden fixture 20 hook tiếng Việt**).
- **Mốc 2B:** Unit tests cho `title_scorer` (warning 1 từ trùng, phạt ≥ 2 từ trùng, ≤ 3 từ thumbnail, 40/60/100 ký tự), `video_metadata.schema.json`, kiểm tra description ≤ 120 ký tự đầu & `hashtags <= 3` / `tags <= 500 chars`, `thumbnail_compositor` (`9:16` & `16:9` có dấu tiếng Việt + giữ `thumbnail_bg.png`), và test gate 2 pha (không gọi `muse2api_image` trước khi duyệt Pha 1).
- **Mốc 2C:**
  - Unit tests cho `voicestudio_tts` (wire contract, cấm `design`, auto-register `clone`, `normalize_for_tts`, `flush-memory`, escalate 5 bước khi tắt port `:3900`), ground-truth alignment validator, `cartoon3d_renderer` (`words_to_rig_tuples`, QA 2 tầng tĩnh + pixel, `angle`→`swangle`, `REMOTION_TMP`, `ffprobe` concat compatibility check), và `short_audio_mixer`.
  - E2E smoke render thật với `cartoon3d-composer/` ra clip dọc `1080x1920 @ 30fps` có nhân vật 3D procedural + word-by-word captions tiếng Việt + audio `48kHz stereo` (verified bằng `ffprobe`).
  - E2E smoke render thật với `StoryShort916.tsx` (`hybrid-2d`) ra clip dọc `1080x1920 @ 30fps` có sub tiếng Việt + audio `48kHz stereo`.
