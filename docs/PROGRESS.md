# docs/PROGRESS.md — прогресс реализации GOAL_FULL.md

Формат записи (одна запись на сеанс/трек, добавлять в начало):

```
## <дата> — <трек> (коммит <короткий хеш>)

### Сделано
- ...

### Далее
- ...

### Заблокировано
- ... (или «нет»)
```

---

## 2026-12-19 — track/ffmpeg-env-fix: зелёное FFmpeg-окружение без правок кода/тестов

### Сделано
- Установлен системный FFmpeg `6.1.1-3ubuntu5` из официального Ubuntu-репозитория (`apt-get install ffmpeg`): есть `libopus`, `libvorbis`, `subtitles` (libass), `drawtext` (libfreetype/fontconfig). Старый `/opt/conda/bin/ffmpeg` 4.4 без этих возможностей затенял системный бинарник; исправлено symlink'ами `~/.local/bin/ffmpeg` → `/usr/bin/ffmpeg` и `~/.local/bin/ffprobe` → `/usr/bin/ffprobe` (эта директория раньше в PATH Codespace).
- Установлен свободный шрифт Noto Sans (пакет `fonts-noto-core`, лицензия OFL, есть кириллица). В `~/.config/fontconfig/conf.d/60-openmontage-segoe-fallback.conf` задан alias `Segoe UI` → `Noto Sans`; проприетарный Segoe UI не скачивался и не копировался. FFmpeg 6.1 через fontconfig использует Noto Sans для `FontName=Segoe UI` и отсутствующего относительного `fontfile=segoeuib.ttf`.
- Добавлен воспроизводимый скрипт `scripts/setup_ffmpeg_env.sh`: только apt-пакеты дистрибутива, symlink'и для приоритета системного FFmpeg и fontconfig alias; логика тестов и production-код не изменялись.
- 5 ранее падавших файлов (`test_audio_enhance_default_container.py`, `test_audio_mixer_cache_inputs.py`, `test_caption_workspace_isolation.py`, `test_local_video_cache_inputs.py`, `test_showcase_card_security.py`): `55 passed in 56.06s`.
- Полный `make test`: `3141 passed, 17 skipped, 0 failed, 1 subtest passed in 300.11s (0:05:00)`.

### Далее
- нет

### Заблокировано
- нет

## 2026-12-18 (сеанс 5) — последовательный мерж четырёх веток в main

### Сделано
- Смержены по порядку через `git merge --no-ff` с пушем в `origin/main` после каждого мержа:
  1. `track/footage-selection-impl` → merge-коммит `052887b`;
  2. `track/youtube-research` → merge-коммит `0865cca`;
  3. `track/animation-research` → merge-коммит `5be89a2`;
  4. `track/non-ai-video-research` → merge-коммит `2617d2d`.
- Конфликт при первых двух мержах был только в `docs/PROGRESS.md` (обе стороны добавляли записи в начало); разрешён сохранением обеих записей без потери контента. Остальные мержи прошли чисто, только `docs/research/`.
- `make test-contracts` после первого мержа: `1700 passed, 9 skipped, 0 failed`. Для изоляции тестов от живого вызова `kaggle_image` запускалось с `env -u KAGGLE_KEY -u KAGGLE_USERNAME` (иначе `test_image_selector_no_provider` зависает на внешнем Kaggle-вызове).
- Финальный полный `make test`: `3122 passed, 20 skipped, 14 failed`. Все 14 падений — ffmpeg-зависимые тесты в `test_audio_enhance_default_container.py`, `test_audio_mixer_cache_inputs.py`, `test_caption_workspace_isolation.py`, `test_local_video_cache_inputs.py`, `test_showcase_card_security.py`; причина в окружении FFmpeg 4.4 (нет `libopus`/`libvorbis`, шрифтов `Segoe UI`/`segoeuib.ttf`, несовместимый filter graph), не в изменениях смерженных веток. Повторный прогон этих файлов: `14 failed, 41 passed`.
- `make factory-doctor` (также с отключёнными `KAGGLE_KEY`/`KAGGLE_USERNAME` для изоляции встроенного `test-contracts`): exit `0`, `make test-contracts` — `[ok] 1704 passed, 9 skipped`, визуальный гейт — `[ok]`, Kaggle API — `[warn]` (учётные данные не заданы в тестовом окружении). Без отключения ключей `factory-doctor` падал по таймауту 600 с на том же живом вызове `kaggle_image`.
- Перед каждым коммитом и push выполнялся секрет-скан изменённых строк и имён файлов: `0 findings`; секреты не печатались и не коммитились. Force push не использовался.
- SHA финального merge-коммита main (до docs-коммита с этой записью): `2617d2d76c1029c9a11f951edb8f5bb26d9de513`.

### Далее
- Для зелёного полного `make test` обновить окружение FFmpeg (добавить `libopus`, `libvorbis`, шрифты Segoe UI) или адаптировать тесты под FFmpeg 4.4 — вне рамок этой задачи мержа.

### Заблокировано
- 14 падений полного набора тестов в текущем окружении FFmpeg 4.4 (не связаны со смерженными ветками).

## 2026-12-18 (сеанс 4) — Kaggle GPU QUEUED: исследование и рабочий CPU-ноутбук (ветка `track/kaggle-notebook-fix`)

### Сделано
- Изучены причины `QUEUED` (Kaggle Product Feedback 766456/766023): глобальная перегрузка очереди GPU; для API-ядер `Queued` — ожидание VM. Проверены удаление/переотправка, разные GPU (`NvidiaTeslaT4`, `NvidiaL4`, `NvidiaL4X1`, `A100/H100/RtxPro6000`), notebook vs script, интерактивная сессия — всё остаётся `QUEUED` >5 мин (до 19+ мин).
- Получен рабочий ноутбук на CPU: ядро `forts845/om-kaggle-cpu-gen` завершилось `COMPLETE` (ожидание ~24 с, выполнение ~2.5 мин), сгенерировало реальное изображение 512×512 через `stabilityai/sd-turbo` (1 шаг) и манифест. Артефакт скачан в `projects/kaggle-live-smoke/assets/images/cpu_generated.png` (388 933 байта, 512×512 RGB).
- Подробности и ссылки: `docs/KAGGLE_NOTEBOOK_WORKAROUND.md`.
- GPU `kaggle_image`/`kaggle_video` по-прежнему упираются в очередь Kaggle; для GPU-пути нужно дождаться слота или phone/face verification (действие человека).

### Далее
- При освобождении GPU-очереди повторить `scripts/kaggle_live_smoke.py`; для немедленной генерации использовать CPU-путь (sd-turbo).

### Заблокировано
- GPU-очередь Kaggle (`QUEUED` >5 мин), см. `BLOCKERS.md`.

## 2026-12-18 (сеанс 3) — GOAL_KAGGLE_LIVE: проверка статуса (ветка `track/kaggle-live-check`)

### Сделано
- Проверено выполнение `scripts/kaggle_live_smoke.py`: запуск 2026-12-11 завершился `FAIL` (Kaggle CLI отклонил авторизацию), затем 2026-12-16 после исправления auth ядра были переотправлены и оставались `QUEUED`.
- `scripts/kaggle_live_smoke.py` запущен повторно 2026-12-18: авторизация и `kaggle kernels push` прошли, mock не использовался, но оба ядра (`forts845/om-kaggle-flux-image`, `forts845/om-kaggle-ltx-video`) остались в статусе `KernelWorkerStatus.QUEUED` и не достигли терминального статуса за 180 с опроса на инструмент → `FAIL` по таймауту очереди. Квота Kaggle не расходовалась (GPU 0.00h used / 30.00h remaining).
- `logs/kaggle_usage.jsonl`: 15 записей, все `failed` (13 старых от 2026-12-09 с пустым slug + 2 новых от 2026-12-18 со slug `forts845/om-kaggle-flux-image` и `forts845/om-kaggle-ltx-video`, причина — таймаут `QUEUED`). Записей `mock` и успешных (`complete`) нет; реальные ассеты через Kaggle не сгенерированы.
- `docs/KAGGLE_LIVE_REPORT.md` обновлён; причина отказа без секретов зафиксирована в `BLOCKERS.md`.
- Трек B (тестовая генерация) не выполнялся, так как smoke не прошёл; следующая тема из `queue/topics.yaml` не запускалась.
- Коммиты (ветка `track/kaggle-live-check`, запушены): `c30bd34` (smoke report) + коммит с этим обновлением PROGRESS/BLOCKERS.

### Далее
- Дождаться, пока GPU-планировщик Kaggle запустит ядра (или проверить очередь/аккаунт на стороне Kaggle); затем `scripts/kaggle_wait.py` / `kaggle kernels status` и при `COMPLETE` повторить трек B.

### Заблокировано
- Живой Kaggle: ядра smoke остаются `QUEUED` (см. `BLOCKERS.md`, запись 2026-12-18).
## 2026-12-18 (сеанс 3) — внедрение выбранных предложений по подбору футажа и редакционным гейтам

Ветка `track/footage-selection-impl` (коммиты `b99394a`, `cc6915a`, `3805c37`, запушены).
Ядро (`schemas/`, `pipeline_defs/`, `styles/`, `lib/visual_diversity.py`, существующие
провайдеры) не переписывалось — только новые файлы и аддитивные правки `image_selector.py`,
`video_selector.py` и explainer-скиллов.

### Сделано
- **visual_beat / мульти-запросы** (`lib/footage_selection.py`,
  `lib/footage_execution.py`): нормализация `visual_beat` (`subject/action/setting/must_show/
  must_avoid/query_variants/negative_query/locale/script_line_ids`), упорядоченные
  дедуплицированные запросы, последовательный перебор вариантов для стоковых/архивных
  провайдеров в `image_selector`/`video_selector`, relevance-guard по `must_avoid`.
  Генеративные/нестоковые провайдеры работают как раньше.
- **Блокирующий safety-gate** (`lib/footage_safety.py`): fail-closed проверка стоковых и
  архивных кадров на людей/логотипы/водяные знаки/чужой текст — флаги метаданных, лексические
  запреты в query/tags/alt/title/url, опциональные локальные детекторы и обязательная
  аттестация `safety_review` (`reviewed_by`, `reviewed_at`, `method`, три флага явно `false`;
  поддерживается sidecar `<asset>.safety.json`). Позитивная находка →
  `FOOTAGE_SAFETY_BLOCKED`, отсутствие проверки → `FOOTAGE_SAFETY_UNVERIFIED`; селектор
  возвращает `success=False`, удаляет заблокированный файл и не подменяет его тихо другим
  кандидатом.
- **Дедупликация футажей** (`lib/footage_dedup.py`): SHA-256 + 64-битный dHash изображения и
  3-кадровый dHash видео (ffmpeg/ffprobe), Hamming-порог, персистентный JSON-реестр
  `projects/<id>/artifacts/.footage_dedup_registry.json` (или явный `dedup_registry_path`).
  Повтор/почти-повтор → `FOOTAGE_DUPLICATE_BLOCKED` с указанием исходного ассета, файл
  удаляется. Проверка манифеста дополнительно ловит дубликаты внутри одного видео.
- **Обязательные `hook_15s` и `central_question`** (`lib/editorial_gates.py`,
  `tools/analysis/editorial_gate.py`): `validate_proposal` требует непустой
  `central_question` и `hook_15s` (`beat_0_5`, `beat_5_15`, `source_claim_id`) в
  schema-совместимом `metadata.hook_15s` (принимаются также варианты в `selected_concept`/
  concept options), отклоняет запрещённые интро-фразы (`в этом видео`, `давайте разберёмся`,
  `in this video`, `hey guys` и др.) и плейсхолдеры.
- **Лимиты B-roll/фокуса и гибридная политика сцен**: `validate_scene_plan` требует
  `metadata.visual_modes` для каждой сцены (`real_stock`, `real_archive`, `generated_2d`,
  `generated_ai`, `text_card`), B-roll/архив 2.5–6.0 с, сцену ≥1.0 с (кроме
  `metadata.dramatic_flashes`), смену фокуса не реже 6.0 с (`metadata.focus_changes`),
  `metadata.ai_disclosure` для `generated_ai`; `validate_asset_manifest`/`check_footage`
  проверяют safety/provenance и дубликаты ассетов. Ошибки — с явными кодами
  `PROPOSAL_GATE_FAILED`, `SCENE_PLAN_GATE_FAILED`, `ASSET_MANIFEST_GATE_FAILED` и др.
- **Скиллы и тесты**: `skills/pipelines/explainer/footage-selection-policy.md` +
  аддитивные обязательные секции в `proposal-director.md`, `scene-director.md`,
  `asset-director.md`, `edit-director.md`; `tests/tools/test_footage_selection_policy.py`
  (16 тестов: visual_beat/мульти-запросы, блокировка людей/лого/воды/непроверенного
  футажа, sidecar-review, SHA/dHash-дубликаты для image/video, proposal/scene/manifest
  гейты). Проходят также существующие selector/contract-тесты (72 + 71 passed).
- **Проверка на пилоте `corporate-falls-topic-04`**: `qa_check.py` — pass
  (`failed: 0`, `visual_diversity.passed: true`), `visual_diversity_check.py` — PASS
  (166.3 с, 4 типа, максимальная доля 31.2%). Статус публикации не менялся —
  `checkpoint_publish.json` остаётся `awaiting_human`, `human_approved: false`.
- Платные API не вызывались, секреты не печатались и не коммитились; посторонние
  незакоммиченные изменения рабочего дерева не трогались.

### Отложено и почему
- **Ранжированный stock-поиск preview→top-k и VLM relevance/safety-gate**
  (footage-selection #2, #3): требует списка кандидатов от провайдера и/или платной VLM —
  текущие провайдеры отдают первый результат, платные API запрещены.
- **Provider-capability слой, квоты/кэш, полный provenance ledger** (footage-selection #6):
  частично покрыто записью provider/source_url/query в реестр дедупликации; полноценный слой
  и квоты потребовали бы менять ядро/провайдеров.
- **Офлайн-бенчмарк и журнал решений по футажу** (footage-selection #8): нужны размеченные
  примеры и отдельный прогон, отложено как следующий этап.
- **Проверка `source_claim_id` хука по `research_brief`/claim ledger** (proposed-changes #1,
  часть): гейт проверяет наличие и непустоту id; кросс-проверка с ledger отложена, чтобы не
  связывать новый гейт с форматами ядра.
- **Causal beat sheet, TTS-темп/паузы, ИИ-слоп-линтер, фактчек-гейт по 2 источникам,
  права/on-screen credit для data-сцен, «дыхание» на пике** (proposed-changes #2, #3, #5,
  #6, #7, #9, #10): вне выбранного приоритета и/или требуют правок `templates/`,
  `pipeline_defs/`, `styles/`, `scripts/` ядра, что запрещено рамками задачи; оставлены
  кандидатами на отдельный `/goal`.
- **`git pull --rebase origin main`**: попытка заблокирована чужими незакоммиченными
  изменениями рабочего дерева (не трогались); проверено, что `origin/main` (`79b8753`) уже
  является предком HEAD, поэтому rebase не требовался.

### Далее
- Прогнать `editorial_gate` на новых проектах и при необходимости подключить локальные
  детекторы (YOLO/PaddleOCR) как бесплатный backend к `lib/footage_safety.py`.
- Решить судьбу отложенных пунктов и при необходимости выделить отдельный `/goal` с
  разрешением на правки `schemas/`/`templates/`/`pipeline_defs/`.

### Заблокировано
- нет (живые платные API и правки ядра изначально вне рамок).

## 2026-12-18 (сеанс 2) — GOAL: автоматический подбор футажа (footage selection automation)

### Сделано
- `docs/research/footage-selection-automation.md` — исследование с источниками:
  open-source видео-фабрики и агенты (MoneyPrinterTurbo, ShortGPT, Documentary
  automated-video-pipeline, Rights-First Footage Collector, Automated-Video-Generator,
  AI Shorts Generator, NovaClip, FootageFlow, clip-retrieval), коммерческие пайплайны
  (VidNext, Pictory, InVideo, Kapwing, Storyblocks/Shutterstock API), способы решения
  релевантности «текст сценария ↔ кадр» (LLM-запросы, CLIP/CLIP4Clip, TwelveLabs
  Marengo, QVHighlights/Moment-DETR, preview→VLM), дедупликация (URL/ID, SHA-256,
  dHash/pHash, videohash/imagededup, MMR), авто-детекция людей/лого/водяных знаков
  (Google Video Intelligence, YOLO/YOLO-World, PaddleOCR, проверки VidNext/Pictory/
  InVideo), обзор API (Pexels, Pixabay, Coverr, Storyblocks, Shutterstock, Videvo →
  Magnific) и гибридные стратегии real/stock/2D/generated с редакционными
  ограничениями (YouTube, BBC, InVideo).
- `docs/research/footage-selection-proposals.md` — 8 пронумерованных предложений для
  отдельного `/goal`: visual beat + мульти-запросы; ранжированный stock-поиск
  preview→top-k; relevance/safety-gate с VLM; дедупликация и diversity; safety-фильтр
  людей/лого/воды/текста; provider-capability/provenance/квоты/кэш; гибридная политика
  real/2D/generated; офлайн-бенчмарк и журнал решений. Ничего не применялось.
- Коммиты (ветка `track/doc-research`, запушены): `476af13`, `fe2e92f` (+ этот коммит
  с PROGRESS). В `pipeline_defs/`, `skills/`, `styles/`, `schemas/`, `tools/`, `lib/`
  изменений нет; платные API не вызывались; секреты не печатались.
- `git pull --rebase origin main` не потребовался: `origin/main` уже был предком HEAD;
  посторонние незакоммиченные изменения в рабочем дереве не трогались.

### Далее
- Человеку выбрать пункты из `docs/research/footage-selection-proposals.md` и запустить
  отдельный `/goal` на внедрение (приоритет: пп. 1–3, затем 4–6).

### Заблокировано
- нет.


## 2026-12-18 — GOAL_DOC_RESEARCH: документальное мастерство и легальные источники

### Сделано
- Создан `GOAL_DOC_RESEARCH.md` (точный текст цели).
- Трек A: `docs/research/documentary-craft.md` — хуки 5–15 с, rise-and-fall структуры
  (three-act, Save the Cat для нон-фикшна, central question / causal chain), WPM и длина
  плана (~4 с), паузы, признаки AI-слопа, разбор каналов ниши; все утверждения со ссылками,
  битые на 2026-12-18 URL удалены/заменены.
- Трек B: `docs/research/source-material-guide.md` — Wikimedia Commons, Internet Archive,
  Library of Congress, NARA, пресс-киты, SEC EDGAR; лицензии Pexels/Pixabay/Coverr/Videvo
  (редирект на Magnific)/NASA/ESA; fair use; политика пересборки графиков из сырых данных;
  фактчекинг (PBS/IFCN/BBC/SPJ/CMSI) и формулы честной пометки спорных фактов.
- Трек C: `docs/research/proposed-changes.md` — 10 пронумерованных предложений с файлами,
  обоснованием и проверкой; **ничего не применено**, pipeline_defs/skills/styles/schemas не
  изменялись.
- Коммиты (ветка `track/doc-research`, запушены): `11582f8`, `bde7b5d`, `112a2d0`, `2e1db8e`
  (+ этот коммит с PROGRESS).

### Далее
- Человеку выбрать пункты из `docs/research/proposed-changes.md` и запустить отдельный `/goal`
  на внедрение выбранных (приоритет 1: пп. 1–4).
- Перед внедрением решить, какие пункты требуют правок ядра (`schemas/`, `lib/`) и оформить их
  как отдельный разрешённый scope.

### Заблокировано
- нет (все три трека выполнены; платные API не вызывались).

## 2026-12-16 (сеанс 7) — GOAL_KAGGLE_LIVE возобновлён: auth OK, ядра QUEUED

### Сделано
- Подтверждено: сохранённый `KAGGLE_KEY` принимается Kaggle CLI 2.x как API-токен (`KAGGLE_API_TOKEN` в окружении отсутствует, отдельное имя не требуется).
- Оба smoke-ядра от 2026-12-11 (`om-kaggle-flux-image`, `om-kaggle-ltx-video`) всё ещё `QUEUED`; ядро аккаунта от 10.12 тоже `QUEUED`. Повторные отправки не делались.
- Запущен фоновый опрос статусов с автоматическим скачиванием output при завершении.
- Повторная проверка 2026-12-16 06:00 UTC (после рестарта сервера): оба ядра и `nordik-voice-lab-pilot` всё ещё `QUEUED`; опросник перенесён в `scripts/kaggle_wait.py` и перезапущен.
- По указанию пользователя старые queued-ядра удалены (`om-kaggle-flux-image`, `om-kaggle-ltx-video` от 11.12 — delete подтверждён), отправлены новые ноутбуки с исправленными метаданными (`machine_shape: GpuT4`, интернет включён для загрузки моделей). Оба — `QUEUED` от 2026-12-16 06:12/06:15 UTC. Чужое ядро `nordik-voice-lab-pilot` не трогалось.

### Далее
- При `COMPLETE`: зафиксировать smoke PASS, проверить `logs/kaggle_usage.jsonl`/`usage_report.py`, затем треки B/C.
- При `ERROR`: скачать лог ядра и зафиксировать точную причину.

### Заблокировано
- Ожидание GPU-очереди Kaggle (`BLOCKERS.md`, запись 2026-12-16).

## 2026-12-11 (сеанс 6) — GOAL_KAGGLE_LIVE: заблокирован авторизацией Kaggle

### Сделано
- Проверено наличие учётных данных: `KAGGLE_USERNAME`/`KAGGLE_KEY` и `~/.kaggle/kaggle.json` присутствуют, `KAGGLE_API_TOKEN` отсутствует (значения не выводились).
- `kaggle` CLI отклоняет оба способа: `Authentication required to call the Kaggle API` (нужен новый `KAGGLE_API_TOKEN` или OAuth).
- `scripts/kaggle_live_smoke.py` → FAIL: `kaggle kernels push` отклонён для `kaggle_image` и `kaggle_video`; квота не расходовалась. Отчёт без секретов: `docs/KAGGLE_LIVE_REPORT.md`.

### Далее
- Получить `KAGGLE_API_TOKEN`/OAuth, перезапустить сессию и повторить smoke → треки B и C.

### Заблокировано
- Живой Kaggle: нужен новый токен или OAuth от человека (`BLOCKERS.md`).

## 2026-12-11 (сеанс 5) — track/visual-fix: debug-оверлеи + блокирующий visual gate

### Сделано
- Из финального рендера убраны служебные элементы: таймлайн-скраббер 2000–2025 с маркером и счётчик `NN/25`. Проверено по всем 25 сценам: максимум яркости в нижней полосе кадра 47 (фон), ярких пикселей нет.
- `scripts/visual_diversity_check.py` расширен: ≥4 типа подачи, ≤40% на тип, ≤2 одинаковых перехода подряд, ≤8 с на сцену без смены визуального фокуса.
- Гейт блокирующий: встроен в `scripts/qa_check.py` (поле `visual_diversity`, влияет на `passed`) и в `make factory-doctor` (self-test).
- `composition_mode: atelier` зафиксирован; distinctness review добавлен в proposal/scene_plan.
- Пилот corporate-falls-topic-04 пересобран под правила. Типы визуала:

  | тип | секунды | доля |
  |---|---:|---:|
  | кинетическая типографика | 51,9 | 31,2% |
  | диаграмма/график | 48,5 | 29,1% |
  | абстрактная 2D-сцена/метафора | 38,5 | 23,2% |
  | сравнительная раскладка | 27,4 | 16,4% |
  | архивная съёмка | 0 | 0% (не обязательна) |

- QA: `qa_check.py` → pass (exit 0); `visual_diversity_check.py` → PASS (exit 0). Публикация не выполнялась: `publish` — awaiting_human.

### Далее
- Утвердить публикацию пилота (ручной гейт).
- При желании добавить нейтральную архивную съёмку после ручного отбора кадров.

### Заблокировано
- нет

## 2026-12-09 (сеанс 4) — track/visual: анти-слоп пересборка пилота corporate-falls

### Сделано
- `composition_mode: atelier` зафиксирован в стиле, пайплайне, шаблоне брифа и docs/NICHE_corporate-falls.md.
- `scripts/visual_diversity_check.py` (+ `lib/visual_diversity.py`, 11 тестов): квота ≥4 типов, доля ≤40%.
- Пилот corporate-falls-topic-04 пересобран: 25 авторских сцен, 4 типа подачи (31,2% / 29,1% / 23,2% / 16,4%), переходы fade/slide/wipe/cut чередуются, сцены ≤8 с.
- Источники архивных кадров проверены; ручной чек-лист отбора описан (source_media_review не классифицирует людей/логотипы).
- QA: `qa_check.py` pass, `visual_diversity_check.py` pass; publish остаётся awaiting_human.
- Отчёт: docs/GOAL_VISUAL_REPORT.md.

### Далее
- Утвердить публикацию пилота (ручной гейт).
- При желании добавить архивную атмосферную съёмку после ручного отбора кадров.

### Заблокировано
- нет

## 2026-12-09 (сеанс 3) — завершение GOAL_FULL (track/P)

### Сделано
- P0.5 new_niche.py + NICHE_PACK.md (track/I); P0.6 factory.yaml/factory-run/results.csv (track/J);
  P0.7 учёт квоты Kaggle + usage_report.py (track/K); P1.8 thumbnail_gen (track/L);
  P1.9 youtube_publish dry-run + PUBLISH.md (track/M); P1.10 субтитры ru/kk + кириллические шрифты (track/N);
  P1.11 kaggle live smoke — заблокирован авторизацией Kaggle (track/O, BLOCKERS.md).
- P2: Makefile-цели (factory-doctor, e2e, new-niche, usage), ANALYTICS.md, единая инструкция в FACTORY.md.
- factory_doctor: реальная проверка авторизации Kaggle (warn при отказе).
- Итоговый отчёт: docs/GOAL_FULL_REPORT.md.

### Далее
- Человеку: выбрать нишу → `new_niche.py`; при необходимости выдать `KAGGLE_API_TOKEN` для живого Kaggle.

### Заблокировано
- Живой Kaggle smoke: нужен `KAGGLE_API_TOKEN`/OAuth от человека (BLOCKERS.md).


## 2026-12-09 (сеанс 3) — niche-corporate-falls (ветка track/niche-corporate-falls)

### Сделано
- Нишевый пакет «Взлёты и падения»: styles/pipeline/templates (треки A–C), 5 черновых тем (D), docs/NICHE_corporate-falls.md (E).
- База: animated-explainer (documentary-montage отклонён из-за реальных кадров, cinematic — из-за слабой фактологии).
- Пилот corporate-falls-topic-04 (кризис печатной прессы): HyperFrames-рендер 166,3 с, qa_check pass, publish оставлен ручным.
- Озвучка: локальный Silero TTS (edge_tts недоступен из сети), музыка — локальный ffmpeg-дрон.
- Отчёт: docs/GOAL_NICHE_REPORT.md.

### Далее
- Утвердить конкретные компании для тем 01–05 и голос канала.
- Пройти гейт publish вручную, если пилот одобрен.

### Заблокировано
- нет


## 2026-12-09 (сеанс 2) — track/H: e2e без ключей (коммит 18fd032, ветка track/H)

### Сделано
- P0.1: docs/PROGRESS.md, scripts/resume_check.sh, раздел «продолжение в новом аккаунте» в docs/FACTORY.md (слито в main).
- P0.2: scripts/factory_doctor.py + make factory-doctor (слито в main).
- P0.3: tools/audio/edge_tts.py (ru/kk/en, бесплатно) + docs/VOICES.md (слито в main).
- P0.4: scripts/e2e_demo.sh <id> работает: pass на валидном, fail на подменённом ассете. По пути исправлен баг qa_check.py (blackdetect искался как «black_detect», а ffmpeg пишет «blackdetect»).

### Далее
- Слить track/H в main.
- P0.5: scripts/new_niche.py + docs/NICHE_PACK.md.
- P0.6: factory-run.md, factory.yaml, queue/results.csv.
- P0.7: учёт квоты Kaggle + usage_report.py.
- P1: thumbnail_gen, youtube_publish, субтитры ru/kk, живой Kaggle smoke.

### Заблокировано
нет


## 2026-12-09 (сеанс 1) — track/E: возобновляемость (коммит 048318a)

### Сделано
- GOAL_FULL.md создан (полный текст с Git-правилами G1–G7, P0/P1/P2).
- .gitignore дополнен: .kaggle/, kaggle.json, .kaggle-work/, logs/, *.wav, *.mp3 (ч runtime-артефакты и секреты не попадают в коммиты).
- Создана ветка track/E, коммит запушен в origin.

### Далее
- scripts/resume_check.sh (git status, git log -1, непушнутые коммиты, незавершённое из PROGRESS.md).
- Раздел в docs/FACTORY.md: как продолжить в новом аккаунте.
- track/F: scripts/factory_doctor.py + make factory-doctor.

### Заблокировано
нет
