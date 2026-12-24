# ENV-отчёт: окружение и разведка (трек A)

Дата: Tue Dec 08 2026. Сборка: Codespaces, работа с телефона. Тяжёлая GPU-генерация уходит на Kaggle (2×T4); всё остальное считается в Codespace.

## Версии (проверено живьём)

| Инструмент | Версия | Требование | Статус |
|---|---|---|---|
| Python | 3.14.2 | >= 3.10 (Makefile PYTHON_VERSION) | ✅ OK |
| Node.js | v24.22.2 | >= 22.23.4 | ✅ OK |
| npx | 11.19.1 | — | ✅ OK |
| FFmpeg | 4.4 | — | ✅ OK |
| ffprobe | 4.4 | — | ✅ OK |

## make setup

✅ Успешно. Создан `.venv`, установлены `requirements.txt`, `remotion-composer` (`npm install`), `piper-tts`, кэш HyperFrames через `npx --yes hyperframes --version` (CLI закэширован), `.env` скопирован из `.env.example` (ключи не добавлены — платные API не вызываем).

Параметры HyperFrames runtime: `runtime_available=True`, npm-пакет `hyperframes` v0.10.23.

## make test-contracts

✅ `pytest tests/contracts/` — **1515 passed, 9 skipped** (запущено в `.venv`).

## make demo

✅ Рендер нулевого-ключ демо `animated-reel-20s` через Remotion прошёл:
`/workspaces/OpenMontage/projects/demos/renders/animated-reel-20s.mp4` (2.0 MB, 630 кадров).

## npx --yes hyperframes doctor

⚠️ Частично. Основное OK (Node, CPU, память, диск, frames cache, unzip, ffmpeg/ffprobe, Docker).

Предупреждения (не блокируют ядро, но стоит знать):
- `/dev/shm` 64 МБ — Chrome нуждается в ≥256 МБ (для HyperFrames-Chrome рендеров).
- `whisper-cpp` не найден (опционально, транскрипция).
- TTS (Kokoro) не установлен (опционально, локальный голосовой фолбэк).
- BGM (MusicGen) не установлен (опционально, локальная музыка).
- Права на `~/.cache` групповые/прочие — HyperFrames не будет ставить код из него; при необходимости задать `HYPERFRAMES_CACHE_DIR`.
- 2 навыка HyperFrames устарели/отсутствуют (`npx hyperframes skills update`).
- `diagram_gen`: Mermaid CLI (mmdc) недоступен.

## Preflight-сводка (registry.provider_menu_summary())

✅ Получено через `registry.discover()`. Ключевые моменты:

- Композиционные рантаймы: `ffmpeg` доступен; `remotion`/`hyperframes` — через `video_compose.get_info()`.
- Капспособности: `video_generation` — несколько провайдеров (seedance, veo, и др.), но **все требуют API-ключ** (FAL_KEY, REPLICATE_API_TOKEN, GOOGLE_APPLICATION_CREDENTIALS и т.д.); ключей в `.env` нет, платные API не вызываются.
- `setup_offers` — недоступные инструменты, чинятся одной env-переменной (例如 `jimeng_video` нужен `VOLC_ACCESSKEY`/`VOLC_SECRETKEY`, `heygen_voice_convert` нужен `HEYGEN_API_KEY` и т.д.).
- `runtime_warnings`:
  - `diagram_gen: Mermaid CLI (mmdc) is unavailable; install with npm install -g @mermaid-js/mermaid-cli`
  - `comfyui_video: ...资源ный профиль — не обещание, что каждый воркфлоу влезает в 8GB VRAM.`

## Итог treка A

Окружение рабочее для офлайн/zero-key пайплайна: Python, Node, FFmpeg, Remotion, HyperFrames (CLI), pytest. Все make-команды (`setup`, `test-contracts`, `demo`) проходят. `npx hyperframes doctor` проходит с опциональными предупреждениями.

**Блокеры:** нет.

**Следующий шаг:** трек B — мост на Kaggle (`tools/graphics/kaggle_image.py`, `kaggle_video.py`, `kaggle/`, тесты, `docs/KAGGLE_BRIDGE.md`).
