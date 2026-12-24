# HANDOFF — track/non-ai-video-research

## Состояние на момент сохранения

- Ветка: `track/non-ai-video-research`
- Последний коммит: `10ad7e7` (`chore: save track/non-ai-video-research working state`)
- Коммит отправлен в GitHub: `origin/track/non-ai-video-research` (удалённый ref совпадает с локальным HEAD)
- Remote: `origin` = https://github.com/dragongod73584-design/OpenMontage
- `upstream` = https://github.com/OpenMontageInc/OpenMontage.git (не используется для push этой ветки)
- `git status`: рабочее дерево чистое, кроме untracked `cartel-radar/` и `yt-mcp/`

## Что сохранено

37 файлов в коммите `10ad7e7`:

- **Документация/отчёты:** `BLOCKERS.md`, `docs/PROGRESS.md`, `docs/KAGGLE_LIVE_REPORT.md`,
  `docs/KAGGLE_CPU_VS_GPU_DECISION.md`, `docs/KAGGLE_NOTEBOOK_WORKAROUND.md`,
  `docs/MEMORY_OPTIMIZATION.md`, `docs/research/footage-benchmark.md`,
  `GOAL_KAGGLE_LIVE.md`, `GOAL_VISUAL_FIX.md`.
- **Исправления памяти/безопасности:** `backlot/server.py`, `backlot/state.py`,
  `lib/asset_cache.py`, `lib/clip_embedder.py`, `lib/events.py`, `lib/evidence_ledger.py`,
  `tools/analysis/face_tracker.py`, `tools/analysis/video_analyzer.py`,
  `tools/analysis/video_understand.py`, `tools/enhancement/eye_enhance.py`,
  `tools/graphics/math_animate.py`, `tools/graphics/diagram_gen.py`,
  `tools/video/corpus_builder.py`, `tools/video/clip_cache.py`,
  `tools/video/green_screen_composite.py`, `tools/_kling/account.py`, `Makefile`.
- **Новые тесты:** `tests/backlot/test_memory_summary.py`,
  `tests/backlot/test_thumbnail_cleanup.py`, `tests/lib/test_clip_embedder_cleanup.py`,
  `tests/lib/test_events_tail.py`, `tests/tools/test_footage_eval.py`,
  `tests/tools/test_kling_account_cache.py`, `tests/tools/test_math_animate_cleanup.py`,
  `tests/tools/test_video_understand_quality.py`, `tests/fixtures/footage_eval/*`,
  `scripts/footage_eval.py`.

Не содержат секретов: проверено сканированием staged-файлов на API-ключи/токены/пароли — ничего реального не найдено (только имена env-переменных и dummy-ключи в тестах).

## Что осталось несохранённым (untracked, намеренно)

- `cartel-radar/` — отдельный вложенный git-репозиторий (проект "Cartel Radar", поиск ниш на YouTube). Его файлы не добавлены в коммит OpenMontage, чтобы не создавать сломанную git-ссылку (gitlink) и не потерять свою историю. Директория нетронута, `.git` цел.
- `yt-mcp/` — отдельный вложенный git-репозиторий (YouTube research MCP-сервер). Аналогично — оставлен нетронутым со своей историей.

Если нужно сохранить их содержимое в этом репозитории — добавить файлы поштучно (не whole-dir, иначе получится gitlink) либо оформить как `git submodule`.

## Что осталось незавершённым

- **Kaggle GPU-очередь:** ядра `om-kaggle-flux-image` / `om-kaggle-ltx-video` по-прежнему в статусе `QUEUED` (см. `BLOCKERS.md`, запись 2026-12-18). CPU-fallback для видео проверен (Animatediff-Lightning, 256×256, ~6 мин) и работает; решение о применении — за пользователем (`docs/KAGGLE_CPU_VS_GPU_DECISION.md`).
- `scripts/kaggle_live_smoke.py` проходит auth и push, но ядра не достигают терминального статуса за лимит опроса.

## Как продолжить после потери контекста

1. Переключиться на ветку: `git checkout track/non-ai-video-research` (локально она уже равна `origin/...`).
2. Проверить、`git status` — должно быть чисто (кроме `cartel-radar/`, `yt-mcp/`).
3. Продолжить трек `GOAL_KAGGLE_LIVE`: дождаться запуска Kaggle-ядер или одобрить CPU-fallback; затем `scripts/kaggle_wait.py` / `kaggle kernels status ...` и при `COMPLETE` скачать output, повторить трек B.
4. Продолжить трек `GOAL_VISUAL_FIX` — см. `GOAL_VISUAL_FIX.md`.
5. Основные изменения уже в коммите `10ad7e7` на GitHub — ничего не потеряно.
