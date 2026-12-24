# Аудит и оптимизация памяти OpenMontage

Дата: 2026-12-18. Область: `tools/`, `lib/`, `backlot/`, `scripts/`, `tests/`, `Makefile`, runtime-кэши и сгенерированные артефакты.

## Что было найдено

1. **Backlot перечитывал весь проект для каждой карточки библиотеки.**
   `backlot.state.summarize_project()` вызывал `load_board_state()`, то есть
   парсил все артефакты, всю историю чекпоинтов, 250 событий и строил
   storyboard ради `project_id/title/status/poster`. На проекта с большим
   `events.jsonl` это давало пик RSS ~185 МБ на один вызов.
2. **`lib.events.read_events(..., limit=250)` читал весь `events.jsonl` в
   список**, хотя нужен только хвост. Для файла 39 МБ (200 000 событий) это
   ~1 с и десятки МБ лишних объектов на каждый запрос состояния.
3. **`_collect_history()` держал в памяти полные архивные чекпоинты** вместе с
   вложенными артефактами, хотя рельсу стадий нужны только `status` и
   `timestamp`.
4. **`video_understand._analyze_quality()`** делал `float64`-копию RGB-кадра
   (1920×1080) и `scipy.signal.convolve2d` поверх неё. Пик на один кадр 1080p
   составлял ~127 МБ; scipy при этом не входил в обязательные зависимости.
5. **`lib.clip_embedder.embed_images()`** декодировал все изображения пачки в
   RAM одновременно и не имел способа выгрузить общий CLIP-модель.
6. **Обработка видео удерживала лишние кадры/ресурсы:** `video_analyzer` не
   освобождал `VideoCapture` при исключении; `face_tracker` и `eye_enhance` —
   `VideoCapture`/`VideoWriter`; `corpus_builder._extract_video_thumbs()`
   хранил все полноразмерные цветные кадры ради оценки движения;
   `green_screen_composite._composite_frame()` создавал несколько `float64`
   массивов на кадр 1080p.
7. **Временные файлы и кэши:** `backlot.server._thumbnail_for()` мог оставлять
   `.tmp.jpg` при ошибке ffmpeg/Pillow; `math_animate._render()` не удалял
   `mkdtemp`-воркспейс при неожиданном исключении; `_summary_cache` не
   очищал записи удалённых проектов; `diagram_gen._mmdc_major_version` и
   `tools._kling.account._CACHE` росли без ограничения; при неудачном
   `shutil.copy2` в `asset_cache`/`clip_cache` мог остаться частичный blob.
8. **Дисковые кэши среды:** `~/.npm/_cacache` (3.7 ГБ), `~/.cache/pip`
   (454 МБ), `~/.cache/hyperframes/node-compile-cache` (16 МБ), временные
   каталоги pytest (45 МБ) и `__pycache__`/`.pytest_cache` в репозитории.

## Что изменено

- `backlot/state.py`: `summarize_project()` теперь читает только заголовок
  маркера, компактные заголовки чекпоинтов, `scene_plan` и метаданные ФС;
  `_collect_history()` хранит только `status/timestamp`; `_summary_poster()`
  повторяет приоритет постера без построения полного storyboard.
- `lib/events.py`: хвостовое чтение `events.jsonl` блоками по 64 КБ в
  обратном порядке; память O(`limit`), некорректные строки пропускаются.
- `backlot/server.py`: очистка stale-записей `_summary_cache`, обновление
  `live` по времени, гарантированное удаление временного thumbnail-файла.
- `tools/analysis/video_understand.py`: качество считается в `float32` без
  `float64`-копии RGB и без scipy; кадры закрываются в `finally`, после
  одноразовой VLM-загрузки очищается кэш CUDA/MPS.
- `lib/clip_embedder.py`: пакетное декодирование/кодирование изображений
  (16 шт.) и текстов (64 шт.), закрытие PIL-хэндлов, `unload_model()`.
- `tools/video/green_screen_composite.py`: in-place `float32` маска вместо
  нескольких `float64` промежуточных массивов; закрытие исходных кадров.
- `tools/video/corpus_builder.py`: сохраняются только два grayscale-кадра для
  оценки движения; `VideoCapture` освобождается в `finally`.
- `tools/analysis/video_analyzer.py`, `tools/analysis/face_tracker.py`,
  `tools/enhancement/eye_enhance.py`: освобождение `VideoCapture` /
  `VideoWriter` в `finally`.
- `tools/graphics/math_animate.py`: `mkdtemp`-воркспейс удаляется в `finally`.
- `tools/graphics/diagram_gen.py`: `lru_cache(maxsize=8)` вместо
  `maxsize=None`.
- `tools/_kling/account.py`: LRU-ограничение кэша 32 записями.
- `lib/asset_cache.py`, `tools/video/clip_cache.py`: удаление частичного
  файла при сбое копирования; `lib/evidence_ledger.py`: кэш JSON-схемы.
- `Makefile clean`: дополнительно удаляет `.pytest_cache`, `.mypy_cache`,
  `.ruff_cache`, `.backlot`.

## Замеры до/после

Синтетический проект с `events.jsonl` 39 МБ (200 000 строк), холодный процесс:

| Операция | До | После |
|---|---|---|
| `summarize_project()` RSS | ~184 832 КБ | **22 816 КБ** |
| `summarize_project()` время | 1.09 с | **0.243 с** |
| `load_board_state()` время | 0.839 с | **0.003 с** |
| `read_events(limit=250)` RSS | — | **15 100 КБ**, 0.0016 с |

`video_understand._analyze_quality()` на одном кадре 1920×1080:

| Реализация | Пик traced memory |
|---|---|
| Исходная (`float64` RGB) | 127.4 МБ |
| Новая (`uint8` RGB + `float32` gray) | **29.7 МБ** |

## Очистка памяти/диска

Выполнено:

- удалены `~/.npm/_cacache`, `~/.npm/_logs`, `~/.cache/pip`,
  `~/.cache/hyperframes/node-compile-cache`, `~/.cache/hyperframes/history`,
  `/tmp/pytest-of-codespace`;
- выполнен `make clean` (удалены `__pycache__`, `*.pyc`, `.pytest_cache`).

Результат `df -h /workspaces`: свободно **2.5 ГБ → 6.6 ГБ**
(использование **92% → 79%**, освобождено ~4.1 ГБ). Рабочие runtime-кэши
(Puppeteer/Chrome для Remotion/HyperFrames, torch-модели, `.venv`,
`node_modules`) сохранены намеренно — они нужны для рендера и тестов.

## Проверка

- `tests/lib/test_events_tail.py`, `tests/backlot/test_memory_summary.py`,
  `tests/backlot/test_thumbnail_cleanup.py`,
  `tests/tools/test_video_understand_quality.py`,
  `tests/tools/test_kling_account_cache.py`,
  `tests/tools/test_math_animate_cleanup.py`,
  `tests/lib/test_clip_embedder_cleanup.py` — проходят.
- `tests/backlot`, `tests/lib`, `tests/tools` (полный прогон):
  `1371 passed, 9 skipped`; 14 падений — только средозависимые FFmpeg-тесты
  (в установленном FFmpeg 4.4 нет `libopus`/`libvorbis`/`subtitles`/шрифтов
  `drawtext`), не связаны с изменениями памяти.
- `tests/contracts` + `tests/backlot` + `tests/lib` + новые тесты:
  `1086 passed, 8 skipped` до остановки на средозависимом ожидании сети в
  `tools/graphics/_kaggle_bridge.py:166` (не связано с изменениями).
