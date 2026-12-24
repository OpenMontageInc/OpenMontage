# docs/PUBLISH.md — публикация (только dry-run по умолчанию)

Ниша не выбрана. Публикация сейчас безопасна: инструмент `youtube_publish`
по умолчанию **не загружает** видео, а готовит метаданные.

## Что происходит по умолчанию

`youtube_publish` пишет `projects/<id>/publish/metadata.json`:

```json
{
  "platform": "youtube",
  "project_id": "...",
  "title": "...",
  "description": "...\\n\\nГлавы:\\n0:00 Вступление\\n1:05 Основное",
  "tags": ["..."],
  "chapters": [{"time": "0:00", "seconds": 0.0, "title": "Вступление"}],
  "thumbnail_path": "...",
  "video_path": "...",
  "visibility": "private",
  "scheduled_time": "",
  "generated_at": "...",
  "upload_enabled": false,
  "human_approved": false,
  "mode": "dry_run"
}
```

Реальных запросов к YouTube в dry-run **нет**, секреты в файл не пишутся.

## Реальная загрузка (гейты)

Загрузка возможна только при одновременно:

1. `YOUTUBE_UPLOAD_ENABLED=true` в окружении;
2. явном гейте publish: `human_approved: true` в inputs (гейт `publish` в `factory.yaml` по умолчанию ручной);
3. OAuth-данных **только из окружения**: `YOUTUBE_CLIENT_ID`, `YOUTUBE_CLIENT_SECRET`, `YOUTUBE_REFRESH_TOKEN`;
4. установленных `google-api-python-client` и `google-auth-oauthlib`.

Если что-то из этого отсутствует при запрошенной загрузке — инструмент падает
с понятной ошибкой, а не подменяет загрузку dry-run'ом.

## Ограничения YouTube Data API (проверьте актуальные правила)

- **API-проекты без пройденного аудита** (unverified API clients) ограничены:
  загруженные через API видео могут быть доступны только как **приватные**,
  пока проект не пройдёт проверку YouTube. Планируйте `visibility: private`.
- Квота Data API по умолчанию ~10 000 единиц в день; одна загрузка видео
  стоит дорого (~1600 единиц), т.е. примерно 6 загрузок в день на проект.
- Лимиты и политику YouTube меняет; сверяйтесь с официальной документацией
  (developers.google.com/youtube) перед включением загрузки.
- Загрузка в тестах не выполняется: тесты проверяют dry-run и гейты без сети.

## Как пользоваться

```
# dry-run (по умолчанию)
python -c "
from tools.publishers.youtube_publish import YoutubePublish
r = YoutubePublish().execute({'project_id': '<id>', 'title': 'Название'})
print(r.data['mode'], r.data['metadata_path'])
"

# реальная загрузка (только осознанно, с ключами и гейтом)
#   YOUTUBE_UPLOAD_ENABLED=true \
#   YOUTUBE_CLIENT_ID=... YOUTUBE_CLIENT_SECRET=... YOUTUBE_REFRESH_TOKEN=... \
#   python -c "... execute({'project_id': '<id>', 'human_approved': True, 'video_path': 'projects/<id>/renders/final.mp4'})"
```
