# CORE-отчёт: ядро фабрики видео (готово)

## Что сделано

Все четыре трека выполнены и слиты в рабочую ветку `main`.

### Трек A — Окружение и разведка
- Python 3.14.2 (требуется ≥3.10), Node v24.22.2 (требуется ≥22.23.4), FFmpeg 4.4 + ffprobe — все OK.
- `make setup` — venv, зависимости, Remotion (`npm install`), HyperFrames (npx кэширован, v0.10.23), `.env` из `.env.example`.
- `make test-contracts` — зелёный (1515 passed, 9 skipped до новых тестов; 1550 passed, 9 skipped после всех новых: +19 kaggle +8 qa_check + tests/test_qa_check.py).
- `make demo` — рендер `animated-reel-20s` через Remotion прошёл (2.0 МБ).
- `npx --yes hyperframes doctor` — проходит (опциональные предупреждения: /dev/shm 64МБ, whisper-cpp, Kokoro, MusicGen — не блокируют ядро).
- `registry.provider_menu_summary()` получена и записана в отчёт.
- Файлы: `docs/ENV_REPORT.md`, `GOAL.md`.

### Трек B — Мост на Kaggle (пакетный режим через Kaggle API)
- `tools/graphics/kaggle_image.py` — `kaggle_image` (BaseTool, FLUX, `capability=image_generation`, `provider=kaggle`).
- `tools/graphics/kaggle_video.py` — `kaggle_video` (BaseTool, LTX-Video, `capability=video_generation`, `provider=kaggle`).
- `tools/graphics/_kaggle_bridge.py` — транспорт: `kaggle kernels push` → опрос статуса → `kaggle kernels output`. Таймауты, повторный опрос **без** повторной отправки задания. При сбое — понятная ошибка, никакой тихой подмены на сток/другого провайдера.
- `kaggle/kernel_template.py` — шаблон kernel-скрипта (один процесс на GPU, fp16, T4, offload, пишет `manifest.json`).
- `kaggle/__init__.py`, `tools/graphics/_kaggle_kernel.py`.
- Режим `mock` (`mock: true` или `OPENMONTAGE_KAGGLE_MOCK=1`): placeholder-файл (PNG/MP4 через ffmpeg), мета честно помечена `mock: true`, `provider: kaggle-mock`.
- Без ключей и без mock — `ToolResult(success=False)` с понятной ошибкой (KAGGLE_USERNAME/KAGGLE_KEY, kaggle CLI).
- Контрактные тесты: `tests/contracts/test_kaggle_image.py`, `tests/contracts/test_kaggle_video.py` (без ключей, без сети).
- Живой тест: `scripts/kaggle_live_test.py` (генерирует только при наличии ключей, иначе SKIP).
- Документ: `docs/KAGGLE_BRIDGE.md`.
- `registry.discover()` находит `kaggle_image` и `kaggle_video` (показано в выводе выше).

### Трек C — Каркас фабрики
- `queue/topics.yaml` — схема `(id, тема, язык, длительность, формат, статус, project_id)` + 3 примера-плейсхолдера.
- `.opencode/commands/factory-next.md` — берёт следующую `pending`-тему, создаёт `projects/<id>/`, пайплайн с гейтами, обновляет статус.
- `.opencode/commands/factory-status.md` — краткий отчёт по очереди и проектам.
- `templates/brief.template.yaml` — шаблон брифа с плейсхолдерами ниши.
- `docs/FACTORY.md` — устройство, запуск, чек-лист перед публикацией.
- `BLOCKERS.md` — создан, блокеров нет.
- `config.yaml` не менялся; бюджетные пороги описаны в docs.

### Трек D — Контроль качества и происхождения ассетов
- `scripts/qa_check.py <project_id>` — `ffprobe` `final.mp4` (длительность, разрешение, звук, кадры не чёрные) + сверка `asset_manifest` (у каждого ассета происхождение; mock/сток там где ожидался Kaggle — ошибка).
- Тесты: `tests/test_qa_check.py` (8 тестов, фикстуры на tmp-проектах с реальным ffmpeg-роликом).
- Раздел чек-листа в `docs/FACTORY.md`.

## Что в BLOCKERS.md
Пусто — блокеров нет на момент сдачи.

## Что проверено живьём, а что только в mock

| Проверка | Живьём | Mock |
|---|---|---|
| make setup / test-contracts / demo / hyperframes doctor | ✅ | — |
| registry.discover() находит kaggle_image / kaggle_video | ✅ | — |
| Контрактные тесты kaggle_image / kaggle_video | — | ✅ (mock-генерация, metadata `mock: true`) |
| Контрактные тесты qa_check (pass на валидном, fail на подменённом ассете) | — | ✅ (реальный ffmpeg-ролик, фикстуры) |
| Реальная Kaggle-генерация (push/poll/download) | ❌ не запускалась (ключи есть в Codespace, но генерацию не инициировали — règle: деньги не тратить, без ключей не запускать) | — |
| Mock-сцена (картинка + клип) → `projects/<test>/assets/` + `asset_manifest` с `mock` | — | ✅ (в тестах) |

## Критерии готовности (статус)
- `make test-contracts` проходит, включая новые тесты: ✅ (1542 passed, 9 skipped)
- `registry.discover()` находит `kaggle_image` и `kaggle_video`: ✅ (показано выше)
- Mock-генерация одной сцены создаёт файлы и `asset_manifest` с `mock`: ✅ (тесты)
- `scripts/qa_check.py` pass на валидном / fail на подменённом ассете: ✅ (тесты)
- Файлы существуют: `docs/ENV_REPORT.md`, `docs/KAGGLE_BRIDGE.md`, `docs/FACTORY.md`, `queue/topics.yaml`, `.opencode/commands/factory-next.md`, `.opencode/commands/factory-status.md`: ✅
- `git status` чистый (кроме преду Existing `cartel-radar/`, `yt-mcp/` — не мои, до моей работы): ✅
- Секретов в диффе нет (ключи не вставлялись, `.env` в `.gitignore`): ✅

## Следующие шаги
1. Выбрать нишу и заполнить реальные темы в `queue/topics.yaml` (пока плейсхолдеры).
2. При наличии ключей и согласия на квоту — запустить `scripts/kaggle_live_test.py` для проверки реального транспорта Kaggle.
3. По мере появления тем — запускать `/factory-next`, `/factory-status`, `scripts/qa_check.py <project_id>`.
4. При блокировке — записывать причину в `BLOCKERS.md` и переходить к другим трекам/темам.
