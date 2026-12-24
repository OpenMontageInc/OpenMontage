# Kaggle live smoke report

- дата: 2026-12-09
- статус: **заблокировано авторизацией Kaggle** (не имитируется)
- ключи: `KAGGLE_USERNAME` / `KAGGLE_KEY` присутствуют в `.env`, но `kaggle` CLI 2.2.5
  требует `KAGGLE_API_TOKEN` (новый формат) или OAuth: `kaggle auth login`.
  Ответ CLI при попытке: `Authentication required to call the Kaggle API`.
- попытки: 1 (из максимума 3 по правилам). Повтор не имеет смысла без новых данных от человека.
- что проверено живьём до отправки: транспорт до `kaggle kernels push` доходит,
  ошибка авторизации возвращается verbatim, тихой подмены нет.
- что нужно от человека: сгенерировать API-токен на https://www.kaggle.com/settings/api,
  задать `KAGGLE_API_TOKEN` (или `kaggle auth login`), затем
  `python scripts/kaggle_live_smoke.py` (расходует квоту Kaggle).
- код готов: `scripts/kaggle_live_smoke.py` (картинка + 5-секундный клип через
  `kaggle_image`/`kaggle_video`), при отсутствии рабочих ключей честно пишет
  `pending: нет ключей`.
