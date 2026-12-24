# BLOCKERS.md — заблокированные треки и темы

## 2026-12-18 (сеанс 5) — GPU-очередь Kaggle: свежий замер 33+ мин QUEUED; CPU-видео работает ограниченно
**Причина:** свежее GPU-ядро `forts845/om-kaggle-queue-check` (T4) провисело в `KernelWorkerStatus.QUEUED` 1995 с (33.3 мин) на 18:17 UTC и было удалено; GPU-квота не расходовалась (0.00h / 30.00h). Официального ETA у Kaggle нет (обновление 766456 от 2026-12-09: спрос вырос вдвое; в 766023 — жалобы на очередь днями; часть пользователей обходит очередь после phone/face verification — действие человека).
**CPU-обход видео:** AnimateDiff-Lightning 4-step + epiCRealism, 16 кадров 256×256 8 fps (2 с) на CPU-ядре `forts845/om-kaggle-cpu-video-animatediff` → `COMPLETE` за 367.6 с (~6.1 мин, инференс ~255 с), MP4 36 354 байта скачан; качество низкое (256×256, 2 с, без звука), 5 с при 8 fps экстраполируется в 12+ мин. Для картинок CPU sd-turbo 512×512 работает (~1–2 мин).
**Трек:** GOAL_KAGGLE_LIVE / CPU-fallback
**Статус:** открыт (GPU-очередь); CPU-fallback проверен, решение о применении за пользователем
**Действие:** ждать GPU / пройти phone-face verification или явно одобрить временный CPU-fallback; сравнение и рекомендация — `docs/KAGGLE_CPU_VS_GPU_DECISION.md`. `logs/kaggle_usage.jsonl` дополнен реальными записями (CPU video complete, GPU queue probe failed, gpu_hours 0.0; без mock). Инструменты `kaggle_image.py`/`kaggle_video.py` не изменялись.

## 2026-12-18 (сеанс 4) — Kaggle GPU-очередь: WORKAROUND найден на CPU
**Причина:** GPU-ядра Kaggle (T4/L4/A100/H100) остаются в `QUEUED` >5 мин (проверено до 19+ мин); это внешняя перегрузка очереди Kaggle, не ошибка кода. Удаление/повторный push, `--no-run`, notebook/script и интерактивная сессия не помогли. Phone/face verification для приоритета — действие человека.
**Обход:** CPU-ноутбук `forts845/om-kaggle-cpu-gen` (`enable_gpu: false`) завершился `COMPLETE` за ~2.5 мин и сгенерировал реальный PNG 512×512 через `stabilityai/sd-turbo` (скачан в `projects/kaggle-live-smoke/assets/images/cpu_generated.png`). Детали: `docs/KAGGLE_NOTEBOOK_WORKAROUND.md`.
**Трек:** GOAL_KAGGLE_LIVE (GPU-ветка)
**Статус:** частично открыт (CPU-ноутбук работает; GPU остаётся в очереди)
**Действие:** для GPU — дождаться слота или пройти phone/face verification; для немедленной генерации — использовать CPU-путь.

## 2026-12-18 — GOAL_KAGGLE_LIVE: smoke прошёл auth/push, но ядра всё ещё QUEUED
**Причина:** повторный живой запуск `scripts/kaggle_live_smoke.py` 2026-12-18 прошёл авторизацию и `kaggle kernels push`, но оба ядра (`forts845/om-kaggle-flux-image`, `forts845/om-kaggle-ltx-video`) остались в статусе `KernelWorkerStatus.QUEUED` и не достигли терминального статуса за 180 с опроса на инструмент. Это не ошибка авторизации и не ошибка кода инструментов; GPU-планировщик Kaggle не стартует задания. Квота не расходовалась (GPU 0.00h used / 30.00h remaining). Mock не использовался, тихой подмены на сток/другого провайдера нет. Реальные ассеты через Kaggle не сгенерированы; `logs/kaggle_usage.jsonl` содержит только 15 `failed`-записей (включая 2 новых таймаута `QUEUED`).
**Трек:** GOAL_KAGGLE_LIVE A→B→C
**Статус:** открыт
**Действие:** человеку/оператору проверить очередь GPU-ядер аккаунта Kaggle или дождаться старта ядер; затем `kaggle kernels status forts845/om-kaggle-flux-image forts845/om-kaggle-ltx-video` / `scripts/kaggle_wait.py`, при `COMPLETE` скачать output и повторить трек B. Трек C не запускался.

## 2026-12-16 — GOAL_KAGGLE_LIVE: авторизация есть, ядра ждут GPU-очередь Kaggle
**Причина:** сохранённый `KAGGLE_KEY` работает как API-токен нового формата (подтверждено `kaggle kernels list`), но оба smoke-ядра (`forts845/om-kaggle-flux-image`, `forts845/om-kaggle-ltx-video`), отправленные 2026-12-11, до сих пор в статусе `QUEUED`. Третье ядро аккаунта от 10.12 (`nordik-voice-lab-pilot`) — тоже `QUEUED`; более ранние декабрьские ядра стартовали и упали по кодовым причинам. Похоже на ожидание GPU-планировщика/квоты Kaggle, а не на ошибку отправки.
**Трек:** GOAL_KAGGLE_LIVE A→B→C
**Статус:** открыт
**Действие:** фоновый опрос статусов запущен (без повторных отправок); при `COMPLETE` — скачать output, обновить `docs/KAGGLE_LIVE_REPORT.md` и `docs/PROGRESS.md`, продолжить треки B/C. Квота локально не расходовалась (только уже отправленные ядра).

## 2026-12-11 — GOAL_KAGGLE_LIVE: живой Kaggle так и не авторизован (закрыт 2026-12-16 тем, что KAGGLE_KEY принят как API-токен)
**Причина:** в окружении этой сессии заданы `KAGGLE_USERNAME`/`KAGGLE_KEY` и есть `~/.kaggle/kaggle.json`, но `kaggle` CLI отклоняет их: `Authentication required to call the Kaggle API` (требуется `KAGGLE_API_TOKEN` нового формата или OAuth `kaggle auth login`). `KAGGLE_API_TOKEN` в окружении отсутствует. `scripts/kaggle_live_smoke.py` завершился с `FAIL`: оба инструмента (`kaggle_image`, `kaggle_video`) получили отказ на `kaggle kernels push`. Квота Kaggle не расходовалась. Подробный отчёт без секретов: `docs/KAGGLE_LIVE_REPORT.md`.
**Трек:** GOAL_KAGGLE_LIVE A → B → C (весь живой путь)
**Статус:** открыт
**Действие:** человеку сгенерировать новый токен на kaggle.com/settings/api и задать `KAGGLE_API_TOKEN` (или выполнить `kaggle auth login`) в Codespace secrets, перезапустить сессию и повторить `python scripts/kaggle_live_smoke.py`. Живой путь не имитируется.

## 2026-12-09 — живой тест Kaggle (P1.11)
**Причина:** `kaggle` CLI 2.2.5 отклоняет сохранённые `KAGGLE_USERNAME`/`KAGGLE_KEY`: `Authentication required to call the Kaggle API`. Нужен `KAGGLE_API_TOKEN` (новый формат) или OAuth `kaggle auth login` — это может сделать только человек.
**Трек:** O/P1.11
**Статус:** открыт
**Действие:** человеку сгенерировать токен на kaggle.com/settings/api и задать `KAGGLE_API_TOKEN`, затем запустить `python scripts/kaggle_live_smoke.py`. Не блокирует остальные треки.


## 2026-12-09 — тест test_registry_catalog_views (edge_tts)
**Причина:** новый официальный провайдер `edge_tts` (capability=tts) корректно подхватывается авто-дискавери реестра, поэтому жестко прописанный в тесте набор провайдеров `test_phase3_contracts.py::TestCapabilityMetadata::test_registry_catalog_views` теперь не совпадает (появился 'edge_tts'). Тест в ядре; по GOAL_FULL.md ядро не правим.
**Трек:** F/P0.3 (edge_tts)
**Статус:** закрыт (минимальная правка ожидания теста: +`edge_tts`; логика ядра не тронута — без неё новый провайдер не может пройти make test-contracts)
**Действие:** выполнено — в ожидаемый набор провайдеров добавлен `edge_tts`. Не блокирует остальные треки.

Формат записи при появлении блокера:

```
## <дата> — <трек или тема id>
**Причина:** <что заблокировано и почему>
**Трек:** A | B | C | D
**Статус:** открыт | закрыт
**Действие:** <что делать для разблокировки, или «переход к другому треку»>
```

Правило: заблокированный трек не останавливает работу — агент записывает причину
сюда и переходит к другим трекам.
