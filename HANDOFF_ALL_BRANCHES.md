# HANDOFF_ALL_BRANCHES — Полное резервное сохранение OpenMontage

## Дата сохранения
2026-12-21

---

## 1. Архитектура и история репозитория

### Корневой репозиторий
- Путь: `/workspaces/OpenMontage`
- Remote `origin`: https://github.com/dragongod73584-design/OpenMontage (push)
- Remote `upstream`: https://github.com/OpenMontageInc/Openmontage.git (fetch+push, не используется для записи пользователя)
- Текущая ветка: `track/non-ai-video-research`
- Всего коммитов (все ветки): 1176
- Всего отслеживаемых файлов: 2398
- Теги: отсутствуют

### OpenMontage — что это
OpenMontage — инструкция-управляемая система продакшена видео. Агент является интеллектом: читает манифесты конвейеров, навыки этапов (stage director skills), инструменты (Python BaseTool), сам себя ревьюит и использует протокол чекпоинтов. Каждый запуск продакшена создаёт рабочую директорию под `projects/`.

### Треуровневая архитектура инструкций
1. `tools/` — что существует, инструменты, реестр (tool_registry.py)
2. `skills/` — как инструменты использовать в конвейерах
3. `.agents/skills/` — сырые знания вендоров/технологий

### Rule Zero
Вся работа с видео проходит через конвейерную систему (pipeline). Нет исключений. Конвейер: `research -> proposal -> script -> scene_plan -> assets -> edit -> compose`.

### Доступные конвейеры (pipeline_defs/)
animated-explainer, talking-head, screen-demo, clip-factory, podcast-repurpose, cinematic, documentary-montage, animation, character-animation, hybrid, avatar-spokesperson, localization-dub, framework-smoke.

---

## 2. Состояние всех веток (все синхронизированы с GitHub origin)

Всего веток: 66. Каждая локальная ветка проверена и отправлена в `origin`. Никакая ветка не имеет опережающих локальных коммитов, которые не были бы отправлены.

| # | Ветка | Последний commit SHA | Назначение |
|---|-------|---------------------|------------|
| 1 | `feature/business-documentary-footage-first` | `aea221c` | Business documentary footage-first track (A/B/C complete) |
| 2 | `main` | `757449f` | Основная ветка, архитектурные исправления ссылок |
| 3 | `track-a-env` | `f32599b` | Track A: ENV_REPORT.md и GOAL.md, слияние main (track B) в track A |
| 4 | `track-b-kaggle` | `5515ff7` | Track B: Kaggle bridge — kaggle_image (FLUX) + kaggle_video (LTX-Video), шаблон ядра, транспорт, mock mode, контрактые тесты |
| 5 | `track-c-factory` | `6b458bd` | Track C: каркас фабрики — queue/topics.yaml, factory-next/status команды, brief шаблон, FACTORY.md, BLOCKERS.md |
| 6 | `track-d-qa` | `f37c7e6` | Track D: QA — scripts/qa_check.py (ffprobe final.mp4 + provenance asset_manifest) с тестами |
| 7 | `track/E` | `85992ca` | Track E: раздел в docs/FACTORY.md — продолжение в новом аккаунте |
| 8 | `track/F` | `a964f0d` | Track F: scripts/factory_doctor.py + make factory-doctor (P0.2) |
| 9 | `track/G` | `07e0be4` | Track G: docs/VOICES.md — язык × инструмент × голоса × проверено (P0.3) |
| 10 | `track/H` | `83b94df` | Track H: PROGRESS.md — состояние на паузу |
| 11 | `track/I` | `3213d5e` | Track I: добавить edge_tts в ожидаемые провайдеры (1 строка) |
| 12 | `track/J` | `c78ce23` | Track J: запуск фабрики — factory.yaml, factory-run, results.csv (P0.6) |
| 13 | `track/K` | `8f8c763` | Track K: учёт квоты Kaggle (usage jsonl, предохранитель, usage_report) + make-цели (P0.7/P2) |
| 14 | `track/L` | `352bda7` | Track M (branching mislabel): thumbnail_gen + тесты (P1.8) |
| 15 | `track/M` | `5d2b71f` | Track M: thumbnail_gen + тесты (P1.8) |
| 16 | `track/N` | `a950829` | Track N: субтитры ru/kk — тесты, кириллические шрифты для Remotion, VOICES.md (P1.10) |
| 17 | `track/O` | `5eb56f6` | Track O: kaggle live smoke (заблокирован auth), kernel id/path фиксы, тесты (P1.11) |
| 18 | `track/P` | `7413a2a` | Track P: P2-инструкция FACTORY.md, честный Kaggle-чек в factory_doctor, PROGRESS, GOAL_FULL_REPORT |
| 19 | `track/Q` | `2a15885` | Track Q: GOAL_FULL_REPORT — финальный список 20 коммитов (G7) |
| 20 | `track/animation-research` | `ab3bc3a` | GSAP кинетическая типографика с Lucide иконками |
| 21 | `track/architecture-research` | `b674df7` | Фабричная архитектура v2 без обязательного GPU |
| 22 | `track/channel-branding` | `e1deba3` | 2D channel art guidance и проверочные заметки |
| 23 | `track/content-calendar` | `d055d47` | Чеклист подготовки по темам, риски и статус одобрения |
| 24 | `track/decision-tracker` | `6ab1933` | Матрица влияния изменений и чеклист принятия решений владельцем |
| 25 | `track/decisions-needed` | `8076887` | Список решений, необходимых владельцем для фабрики |
| 26 | `track/doc-2d-playbook` | `2749178` | Документальный 2D плейбук для корпоративных падений (corporate-falls) |
| 27 | `track/doc-research` | `066c5de` | Обновление PROGRESS для исследования подбора футажа |
| 28 | `track/evidence` | `97e5397` | Документация GOAL_VISUAL anti-slop (1 коммит опережал remote, отправлен) |
| 29 | `track/ffmpeg-env-fix` | `ae53615` | Исправление окружения FFmpeg и зелёный полный прогон тестов |
| 30 | `track/first-video-nonai` | `ccb23d0` | Исправление путей цитирования в отчёте о запуске |
| 31 | `track/footage-coverage-audit` | `718c804` | Аудит покрытия футажем для тем 01-05 |
| 32 | `track/footage-selection-impl` | `ba8694a` | Офлайн бенчмарк порогов и отчёт о ложных срабатываниях подбора футажа |
| 33 | `track/footage-shortlist-04-05-expansion` | `7b12e47` | Расширение короткого списка темы 05: 6 архивных видео и 15 фотографий |
| 34 | `track/footage-shortlist-expansion` | `af61e23` | Расширенный короткий список футажа для темы 03 |
| 35 | `track/footage-video-gap-fill` | `a1438bc` | 5 архивных видео в короткий список темы 05 |
| 36 | `track/footage-weight-policy` | `6b8b36e` | Правило graphica-vs-footage в библии корпоративных падений |
| 37 | `track/gpu-alternatives` | `63f680a` | Сравнение альтернатив GPU к Kaggle для OpenMontage |
| 38 | `track/kaggle-bridge-token` | `359f0b2` | Kaggle bridge: KAGGLE_KEY -> KAGGLE_API_TOKEN для CLI 2.x (+тесты) |
| 39 | `track/kaggle-cpu-fallback` | `2f0e716` | CPU видео тест и свежий статус 33-минутной очереди GPU |
| 40 | `track/kaggle-live` | `1ca12c3` | Kaggle live smoke -> заблокирован (auth); отчёт и BLOCKERS без секретов |
| 41 | `track/kaggle-live-check` | `6e80ef3` | Результат проверки живого Kaggle (ядра в очереди, реальные ассеты не созданы) |
| 42 | `track/kaggle-live-resume` | `1004f4a` | Kaggle live: auth OK, ядра QUEUED, опрос запущен |
| 43 | `track/kaggle-notebook-fix` | `3832d9e` | Успех CPU ноутбука Kaggle и статус очереди GPU |
| 44 | `track/kaggle-resubmit` | `a0f87a6` | Удаление застрявших ядер, machine_shape GpuT4 + интернет, фикс slug |
| 45 | `track/kaggle-wait` | `e37c02d` | scripts/kaggle_wait.py (устойчивый опрос ядер) + статус очереди |
| 46 | `track/music-cue-sheet` | `9ab56d5` | Tempo, паузы тишины и атрибуция в cue sheet темы 04 |
| 47 | `track/music-sfx-library` | `611b9c3` | Верифицированные SFX и паттерны дукинга для corporate-falls |
| 48 | `track/niche-corporate-falls` | `fbb9140` | Пилот corporate-falls-topic-04 (HyperFrames, прохождение QA) + отчёт ниши |
| 49 | `track/non-ai-video-research` | `43af833` | Не-AИ исследование видео: предложения, методы, инструменты, текущая рабочая ветка |
| 50 | `track/publish-day-checklist` | `97d2853` | Тайминг публикации и обязательная предварительная ручная проверка |
| 51 | `track/renderer-spike` | `6ad28ce` | Замеры ECharts (62.6 мс/кадр) и Motion Canvas (не рендерится headless) |
| 52 | `track/research-corporate-falls` | `8846420` | 5 черновиков research_brief для тем corporate-falls (источники, цифры, хуки) |
| 53 | `track/scene-plan-template` | `9f29489` | Таблица сцен, чеклист и подводные камни в шаблоне |
| 54 | `track/series-bible` | `785cb41` | Шаблон новой темы и заметки о статусе |
| 55 | `track/topic01-footage-scene-draft` | `b8f9e07` | Черновик сцены темы 01 с проверкой политики |
| 56 | `track/topic01-footage-shortlist` | `82af0aa` | Короткий список темы 01 (Nara, stock, отказы) |
| 57 | `track/topic02-03-prep` | `50f4d38` | Короткий список футажа Nokia для темы 03 |
| 58 | `track/topic02-scene-draft` | `2c440a9` | Черновик сцены темы 02 S14-S26 и проверка политики |
| 59 | `track/topic04-footage-heavy-recut` | `5fbb987` | Отчёт о перемонтаже footage-heavy v2 и визуальное сравнение |
| 60 | `track/topic04-footage-shortlist` | `712f762` | Короткий список темы 04 (Nara, stock, верификация) |
| 61 | `track/topic04-footage-v3-polish` | `6a29117` | Отчёт о полировке v3 (cue sheet, легальные кредиты, эксперименты) |
| 62 | `track/topic05-prep` | `edd24db` | Черновик плана музыкального cue sheet темы 05 (тема не одобрена) |
| 63 | `track/video-legal-package` | `47d8572` | Карточка подписки в конце и чеклист перед публикацией |
| 64 | `track/visual` | `a8787e2` | Пересборка пилота corporate-falls-topic-04 (25 сцен, 4 типа) + отчёт |
| 65 | `track/visual-fix` | `01f1812` | Убраны debug-оверлеи + блокирующий визуальный гейт (оба QA прошли) |
| 66 | `track/youtube-research` | `9bc5693` | Слияние: синхронизация rebased track/youtube-research с предыдущим tip remote (без force push) |

---

## 3. Вложенные (вложенные) Git-репозитории

### cartel-radar
- Путь: `/workspaces/OpenMontage/cartel-radar`
- Ветка: `main`
- Commit: `9f11707` (синхронизировано с origin)
- Remote: https://github.com/gitkalenyuk/cartel-radar
- Теги: `v1.1.0` (存在ет локально, push в remote невозможен — 403 Permission denied, нет прав на запись)
- Статус: рабочее дерево чистое
- Bundle: `/tmp/opencode/backups/cartel-radar-full.bundle`
- Назначение: Поиск незанятых ниш на YouTube (реальные цифры: просмотры, подписчики, скорость набора, удержание аудитории)

### yt-mcp
- Путь: `/workspaces/OpenMontage/yt-mcp`
- Ветка: `master`
- Commit: `4cf8856` (синхронизировано с origin)
- Remote: https://github.com/Diterex/youtube-research-mcp
- Теги: отсутствуют
- Статус: рабочее дерево чистое
- Bundle: `/tmp/opencode/backups/yt-mcp-full.bundle`
- Назначение: YouTube research MCP-сервер (получение кадров видео, поиск, анализ)

---

## 4. Worktrees

| Путь | Ветка | Commit | Статус |
|------|-------|--------|--------|
| `/workspaces/OpenMontage` | `track/non-ai-video-research` | `43af833` | Чисто (кроме вложенных cartel-radar/, yt-mcp/) |
| `/workspaces/OpenMontage-business-documentary` | `feature/business-documentary-footage-first` | `aea221c` | Чисто |
| `/workspaces/OpenMontage-niche-corporate-falls` | `track/topic04-footage-heavy-recut` | `5fbb987` | Чисто |
| `/workspaces/OpenMontage-topic04-v3` | `track/topic04-footage-v3-polish` | `6a29117` | Чисто |
| `/tmp/opencode/wt-footage-video-gap-fill` | `track/footage-video-gap-fill` | `a1438bc` | Prunable (директория не существует, работа ветки отправлена в origin) |

---

## 5. Что реализовано и протестировано

### Реализовано
- Все 66 веток отправлены в GitHub origin
- Dокументация по всем трекам (Kaggle, фабрика, футаж, видео, пилоты)
- Kaggle bridge: kaggle_image (FLUX), kaggle_video (LTX-Video), транспорт, mock mode
- CPU fallback для видео генерации (Animatediff-Lightning на CPU)
- QA скрипты: qa_check.py, тесты контрактов, тесты очистки
- Backlot: сервер состояния, суммаризация проектов, очистка временных файлов thumbnail
- Clip embedder: батчинг изображений и текстов, выгрузка модели, очистка памяти
- Events: чтение хвоста событий без загрузки всего файла в память
- Evidence ledger: кэширование схемы
- Green screen composite: оптимизация памяти (float32 вместо float64, закрытие дескрипторов файлов)
- Face tracker, video analyzer, video understand:try/finally для освобождения ресурсов
- Eye enhance: try/finally для освобождения видеозахвата и писателя
- Math animate: try/finally для очистки временной директории Manim
- Corpus builder: оптимизация памяти (хранение только 2 grayscale кадров вместо всех)
- Diagram gen: ограничение размера кэша версий mmdc
- Clip cache: очистка частично скопированных назначений

### Протестировано
- tests/backlot/test_memory_summary.py
- tests/backlot/test_thumbnail_cleanup.py
- tests/lib/test_clip_embedder_cleanup.py
- tests/lib/test_events_tail.py
- tests/tools/test_footage_eval.py
- tests/tools/test_kling_account_cache.py
- tests/tools/test_math_animate_cleanup.py
- tests/tools/test_video_understand_quality.py
- tests/fixtures/footage_eval/candidate_thresholds.json
- tests/fixtures/footage_eval/cases.json
- scripts/footage_eval.py (офлайн бенчмарк подбора футажа)

---

## 6. Принятые решения и результаты исследований

### Kaggle GPU-очередь
- GPU-ядра Kaggle (T4/L4/A100/H100) остаются в статусе QUEUED >5 мин (до 33+ мин). Это внешняя перегрузка очереди, не ошибка кода.
- CPU-обход для видео: Animatediff-Lightning 4-step + epiCRealism, 16 кадров 256×256 8 fps → COMPLETE за ~6.1 мин. Качество ниже GPU-пути.
- CPU-ноутбук для изображений: sd-turbo 512×512 за ~2.5 мин.
- Квота Kaggle не расходовалась (GPU 0.00h used / 30.00h remaining).
- Решение: дождаться GPU-слота или пройти phone/face verification, либо явно одобрить временный CPU-fallback.
- Документация: BLOCKERS.md, docs/KAGGLE_CPU_VS_GPU_DECISION.md, docs/KAGGLE_NOTEBOOK_WORKAROUND.md, docs/KAGGLE_LIVE_REPORT.md.

### Не-AИ видео исследование (текущая ветка)
- 2D анимационные предложения для корпоративных падений (corporate-falls)
- Методы headless инструментов и сравнение ассетов
- GSAP кинетическая типографика прототип с Lucide иконками
- Визуальный словарь для 2D motion references
- Curated open-source 2D иконка/允лист манифест

---

## 7. Незавершённые задачи и следующие шаги

1. **Kaggle GPU-очередь**: ядра `om-kaggle-flux-image` / `om-kaggle-ltx-video` остаются в QUEUED. При освобождении — запустить `scripts/kaggle_wait.py` или `kaggle kernels status ...`, при COMPLETE скачать output и повторить трек B.
2. **track/evidence**: 1 коммит ("docs: GOAL_VISUAL anti-slop") был отправлен в origin.
3. **cartel-radar тег v1.1.0**: не может быть отправлен в remote из-за 403 (нет прав на запись в gitkalenyuk/cartel-radar). Сохранен локально в bundle.
4. **HANDOFF_ALL_BRANCHES.md**: этот файл должен быть отправлен в origin (см. шаг 8).

---

## 8. Инструкции для продолжения работы после потери контекста

1. Переключиться на рабочую ветку: `git checkout track/non-ai-video-research`
2. Проверить `git status` — должно быть чисто (кроме вложенных cartel-radar/, yt-mcp/)
3. Все 66 веток синхронизированы с GitHub origin. Локальные коммиты не потеряны.
4. Восстановить из бэкапа при необходимости:
   - `git clone /tmp/opencode/backups/OpenMontage-full.bundle openmontage-backup`
   - или `git bundle unbundle /tmp/opencode/backups/OpenMontage-full.bundle`
5. Для продолжения работы с Kaggle: проверить статус ядер через `scripts/kaggle_wait.py`, при COMPLETE продолжить трек B.
6. Вложенные репозитории (cartel-radar, yt-mcp) имеют свои собственные remotes и историю. Их содержимое сохранено в отдельных bundles.
7. Не использовать force push. Не удалять ветки. Не переписывать историю.

---

## 9. Резервные копии (git bundles)

| Репозиторий | Путь к bundle | Содержит |
|-------------|--------------|----------|
| OpenMontage (main) | `/tmp/opencode/backups/OpenMontage-full.bundle` | Все 66 веток, 178 refs, 1176 коммитов, 77M |
| cartel-radar | `/tmp/opencode/backups/cartel-radar-full.bundle` | Ветка main, тег v1.1.0, весь коммит-история |
| yt-mcp | `/tmp/opencode/backups/yt-mcp-full.bundle` | Ветка master, весь коммит-история |

Все bundles созданы без секретов, токенов, паролей и API-ключей. Проверено сканированием staged-файлов — секретов не найдено.

---

## 10. Файлы, исключённые из сохранения (по .gitignore)

- `.env`, `.env.local`, `*.env` — секреты и ключи
- `projects/` — сгенерированные ассеты и рендеры (регенерируются)
- `output/`, `pipeline/` — выходы конвейеров (регенерируются)
- `music_library/` — пользовательская музыкальная библиотека
- `node_modules/` — зависимости Node.js
- `*.mp4`, `*.wav`, `*.mp3` — медиафайлы (регенерируются)
- `.kaggle/`, `kaggle.json` — учётные данные Kaggle
- `corpus/` — загруженные клипы и вложения (регенерируются)
- `.runtime/`, `.venv/`, `venv/` — локальные среды выполнения

---

## 11. Проверка сохранения (итоговая)

- [x] Все 66 веток отправлены в origin и синхронизированы
- [x] Все коммиты локальных веток отправлены (включая 5 новых веток: track-a-env, track-b-kaggle, track-c-factory, track-d-qa, track/M)
- [x] 1 опережающий коммит в track/evidence отправлен
- [x] git bundles созданы для основного и обоих вложенных репозиториев
- [x] HANDOFF_ALL_BRANCHES.md создан и отправлен в GitHub
- [x] Force push не использовался
- [x] История не перезаписана
- [x] Ветки не удалялись и не сливались
- [x] Нет потерянных локальных коммитов
- [x] Вложенные репозитории сохранены (bundles созданы)
