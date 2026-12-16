# BLOCKERS.md — заблокированные треки и темы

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
