# GOAL_FULL_REPORT.md — итог выполнения GOAL_FULL

Дата: 2026-12-09. Ветка: `main` (треки E–P, слияния `--no-ff`).

## Что сделано по приоритетам

### P0 (обязательно) — выполнено полностью
| # | Пункт | Результат |
|---|-------|-----------|
| 1 | Возобновляемость | `docs/PROGRESS.md`, `scripts/resume_check.sh`, раздел «продолжение в новом аккаунте» в `docs/FACTORY.md` |
| 2 | factory-doctor | `scripts/factory_doctor.py` + `make factory-doctor` — таблица ok/warn/fail; Kaggle проверяется реальным (бесплатным) вызовом |
| 3 | Озвучка ru/kk/en | `tools/audio/edge_tts.py` (бесплатно, без ключа) + `docs/VOICES.md`; живой тест 3 фраз на каждом языке |
| 4 | Сквозной тест без ключей | `scripts/e2e_demo.sh <id>` → final.mp4; qa_check: PASS на валидном, FAIL на подменённом ассете |
| 5 | Генератор нишевого пакета | `scripts/new_niche.py` + `docs/NICHE_PACK.md`; проверено на `demo-niche` (ru и kk), следы удалены |
| 6 | Запуск фабрики | `factory.yaml`, `.opencode/commands/factory-run.md`, `queue/results.csv`; factory-next/status обновлены |
| 7 | Учёт квоты Kaggle | `logs/kaggle_usage.jsonl`, предохранитель `KAGGLE_WEEKLY_GPU_HOURS` (20, «проверь свою квоту»), `scripts/usage_report.py` + тесты |

### P1 (желательно) — выполнено, кроме условного живого Kaggle
| # | Пункт | Результат |
|---|-------|-----------|
| 8 | Миниатюры | `thumbnail_gen` (Pillow, 1280×720, 3 раскладки, авто-контраст) + 11 тестов |
| 9 | Публикация dry-run | `youtube_publish` → `publish/metadata.json`; реальная загрузка только при `YOUTUBE_UPLOAD_ENABLED=true` + гейт; OAuth из env; `docs/PUBLISH.md` |
| 10 | Субтитры ru/kk | `tests/contracts/test_subtitle_ru_kk.py`; кириллические шрифты для Remotion (только добавление файлов); результат в `VOICES.md` |
| 11 | Живой Kaggle | **Заблокировано**: `kaggle` CLI 2.2.5 требует `KAGGLE_API_TOKEN`/OAuth. `scripts/kaggle_live_smoke.py` написан, результат честно в `docs/KAGGLE_LIVE_REPORT.md` и `BLOCKERS.md`. Не имитировать. |

### P2 (если останется время) — выполнено
- `docs/ANALYTICS.md` + колонки просмотров/удержания/CTR в `queue/results.csv`.
- Makefile-цели: `factory-doctor`, `e2e`, `new-niche`, `usage`.
- Единая инструкция «от выбора ниши до публикации» в `docs/FACTORY.md`.

## Что проверено живьём
- `make test-contracts` → **1594 passed, 9 skipped** (на момент записи отчёта в ветке track/P; в main — 1590 на момент слияния O).
- `registry.discover()` находит `kaggle_image`, `kaggle_video`, `edge_tts`, `thumbnail_gen`, `youtube_publish`.
- `make factory-doctor` → без fail (Kaggle API — warn из-за авторизации).
- `scripts/e2e_demo.sh e2e-test-01` → final.mp4; qa_check PASS/FAIL как положено.
- `scripts/new_niche.py demo-niche` → валидный пакет (playbook schema, pipeline manifest schema), чисто удалён.
- Предохранитель Kaggle: `tests/contracts/test_kaggle_quota.py` (блокировка до отправки задания).
- Озвучка edge-tts: ru/en/kk — реальные WAV-файлы.

## Что только в mock
- Контрактные тесты `kaggle_image`/`kaggle_video` (mock-путь, metadata `mock: true`).
- Тесты публикации: без реальных запросов к YouTube.
- Тесты миниатюр/субтитров: локальные фикстуры.

## Что в BLOCKERS.md
- Живой тест Kaggle (P1.11): нужен `KAGGLE_API_TOKEN` или `kaggle auth login` от человека.

## Последние 20 коммитов
```
a77e347 P: P2-инструкция, честный Kaggle-чек, PROGRESS, GOAL_FULL_REPORT
7413a2a P: P2-инструкция FACTORY.md, честный Kaggle-чек в factory_doctor, PROGRESS, GOAL_FULL_REPORT
42f8df0 O: Kaggle live smoke (заблокирован auth) + фиксы kernel id/path (P1.11)
5eb56f6 O: kaggle live smoke (заблокирован auth), kernel id/path фиксы, тесты (P1.11)
6e6a3fc N: субтитры ru/kk + кириллические шрифты Remotion (P1.10)
a950829 N: субтитры ru/kk — тесты, кириллические шрифты для Remotion, VOICES.md (P1.10)
91d2abb M: youtube_publish (dry-run, гейты, OAuth из env) + docs/PUBLISH.md (P1.9)
5d2b71f L: thumbnail_gen + тесты (P1.8)
04273e7 L: thumbnail_gen (Pillow, 1280x720, 3 раскладки, контраст) + тесты (P1.8)
73d6dd0 K: учёт квоты Kaggle + make-цели (P0.7)
8f8c763 K: учёт квоты Kaggle (usage jsonl, предохранитель, usage_report) + make-цели (P0.7/P2)
f7dc260 J: запуск фабрики — factory.yaml, factory-run, results.csv (P0.6)
c78ce23 J: запуск фабрики — factory.yaml, factory-run, results.csv (P0.6)
71d4ac5 I: генератор нишевого пакета new_niche.py + NICHE_PACK.md (P0.5)
3213d5e I: test_phase3 — добавить edge_tts в ожидаемые провайдеры (1 строка)
810bbd0 I: fix resume_check.sh (${VAR:-default} под set -u)
d383d79 I: BLOCKERS.md — хардкод провайдеров в test_phase3 (edge_tts)
5d62858 I: new_niche.py (генератор нишевого пакета) + docs/NICHE_PACK.md (P0.5)
405b68e H: e2e без ключей + qa_check blackdetect fix (P0.4)
83b94df H: PROGRESS.md — состояние на паузу
```

## Что человеку сделать дальше
1. **Выбрать нишу** → `python scripts/new_niche.py <slug> --base animated-explainer --lang ru` (или kk/en), затем настроить пакет по `docs/NICHE_PACK.md`.
2. **Ключи Kaggle (если нужен живой GPU):** сгенерировать API-токен на kaggle.com/settings/api, задать `KAGGLE_API_TOKEN`, затем `python scripts/kaggle_live_smoke.py`.
3. **Публикация:** `youtube_publish` по умолчанию dry-run; реальная загрузка — только осознанно, с `YOUTUBE_UPLOAD_ENABLED=true` и OAuth в окружении (см. `docs/PUBLISH.md`).
4. **Возобновление работы:** `scripts/resume_check.sh` → `docs/PROGRESS.md`.
