# Фабрика видео — каркас и запуск (трек C)

Общая инфраструктура видеофабрики OpenMontage без привязки к нише. Ниша не
выбрана — все нишевые поля являются плейсхолдерами.

## Состав

| Путь | Назначение |
|---|---|
| `queue/topics.yaml` | Очередь тем: схема `(id, тема, язык, длительность, формат, статус, project_id)` + 2–3 примера-плейсхолдера |
| `.opencode/commands/factory-next.md` | Команда: взять следующую `pending`-тему, создать `projects/<id>/`, вести пайплайн с гейтами, обновить статус |
| `.opencode/commands/factory-status.md` | Команда: краткий отчёт по очереди и проектам |
| `templates/brief.template.yaml` | Шаблон брифа с плейсхолдерами ниши |
| `projects/<id>/` | Рабочая директория проекта (по правилам `AGENT_GUIDE.md > Project Directory Convention`) |
| `docs/KAGGLE_BRIDGE.md` | Мост на Kaggle (GPU-генерация картинок и клипов) |
| `BLOCKERS.md` | Заблокированные треки/темы с причинами |

## Устройство проекта

Каждая тема из очереди становится проектом в `projects/<kebab-id>/`:

```
projects/<project_id>/
├── artifacts/          # brief.yaml, script, scene_plan, asset_manifest, edit_decisions
├── assets/
│   ├── images/         # сгенерированные картинки (PNG)
│   ├── video/          # сгенерированные клипы (MP4)
│   ├── audio/          # narration + микс
│   └── music/          # фоновая музыка
├── renders/
│   └── final.mp4       # итоговый ролик
└── checkpoint_*.json   # чекпоинты этапов (lib/checkpoint.py)
```

`project_id = id` темы из `queue/topics.yaml` (kebab-case). Директорию не
перезаписывать, если она уже существует — продолжить с текущего этапа.

## Пайплайн с гейтами

Этапы (по `AGENT_GUIDE.md > Rule Zero`):

```
idea -> script -> scene_plan -> assets -> edit -> compose -> publish
```

На каждом этапе агент:
1. пишет `in_progress` чекпоинт через `lib/checkpoint.py`;
2. выполняет этап, записывает канонический артефакт в `artifacts/`;
3. если для этапа `human_approval_default: true` (из манифеста пайплайна) —
   пишет чекпоинт `awaiting_human` и **завершает ход**, дожидаясь одобрения
   пользователя;
4. после одобрения — пишет `completed` с артефактом и переходит к следующему этапу.

Оркестрация не пишется в Python: решения этапов принимает агент по скиллам;
Python — только инструменты и сервисные скрипты.

## Очередь тем

`queue/topics.yaml` (схема версии 1):

```yaml
version: 1
topics:
  - id: <kebab-id>
    тема: <название / плейсхолдер>
    язык: ru | en | ...
    длительность: <строка, например "60s">
    формат: shorts | reels | tiktok | yt | ...
    статус: pending | in_progress | completed | blocked
    project_id: <имя проекта или пусто>
```

Статусы:
- `pending` — тема ждёт обработки (то, что берёт `/factory-next`);
- `in_progress` — пайплайн läuft;
- `completed` — собран `renders/final.mp4`;
- `blocked` — этап не пройден, причина записана в `BLOCKERS.md`, агент переходит
  к следующей теме.

## Бриф

`templates/brief.template.yaml` копируется в
`projects/<id>/artifacts/brief.yaml` и заполняется полями темы. Поля ниши
оставляются плейсхолдерами — конкретная ниша не выбирается, нишевые плейбуки и
сценарии не пишутся.

## Ассеты и происхождение

Каждый ассет в `asset_manifest` должен указывать происхождение (`provider`,
`model`, `mock`). Источники:
- `kaggle` — генерация на Kaggle GPU (см. `docs/KAGGLE_BRIDGE.md`);
- `mock` — офлайн-заглушка для тестов, честно помечена в metadata;
- сток — плейсхолдер (реальный сток не подключается без ключей).

Mock- и сток-файлы там, где ожидался Kaggle, считаются ошибкой (проверка
`scripts/qa_check.py`, трек D).

## Бюджет

`config.yaml` не меняется. Бюджетные пороги описаны только в документации:
- `budget.total_usd: 10.00`, `budget.mode: warn` (см. `config.yaml`);
- оценочная стоимость одного Kaggle-задания фиксируется в `ToolResult.cost_usd`
  (Kaggle оплачивается со стороны пользователя, OpenMontage не списывает средства);
- платные API не вызываются без явного согласия пользователя (rule 5).

## Как запустить

1. Убедиться, что `make setup` выполнен (окружение, `.venv`, Remotion,
   HyperFrames, `.env`).
2. Проверить `make test-contracts` — зелёный.
3. Запустить `/factory-next` — агент возьмёт первую `pending`-тему из
   `queue/topics.yaml`, создаст проект и пройдёт этапы с гейтами.
4. Запустить `/factory-status` — краткий отчёт по очереди и проектам.
5. Перед публикацией — `scripts/qa_check.py <project_id>` (трек D) и чек-лист
   ниже.

## Чек-лист перед публикацией (трек D)

См. раздел «Чек-лист перед публикацией» в этом же документе (раздел QA,
`scripts/qa_check.py`):

- `final.mp4` существует и проходит `ffprobe` (длительность, разрешение, звук,
  кадры не чёрные);
- `asset_manifest` учтён; у каждого ассета указано происхождение;
- mock/сток не подменяют ожидаемый Kaggle-ассет;
- geen секретов в коммитах и логах.

## Продолжение работы в новом аккаунте (после остановки Codespace)

Работа передаётся между аккаунтами только через закоммиченное и запушенное в `origin/main`. Незакоммиченное в старом Codespace недоступно новому.

1. Открыть репозиторий на GitHub → «Code» → «Create codespace» (New codespace на том же репозитории).
2. В Codespace запустить OpenCode / opencode.
3. Выполнить `scripts/resume_check.sh` — проверить `git status` (всё закоммичено), последний коммит и непушнутые изменения.
4. Выполнить `git pull --rebase origin main` — подтянуть коммиты из предыдущего сеанса. При конфликте — не угадывать: записать в `BLOCKERS.md` и остановиться на треке.
5. Прочитать `docs/PROGRESS.md` — посмотреть, что сделано, что дальше, что заблокировано.
6. Продолжить с ближайшего незавершённого пункта P0/P1/P2 из `GOAL_FULL.md`.
7. Перед концом сеанса обновить `docs/PROGRESS.md` (сделано / дальше / заблокировано, последний коммит), закоммитить и запушить (см. G6, G7).

## Единая инструкция: от выбора ниши до публикации

1. **Выбор ниши.** Решите нишу (человек) → `scripts/new_niche.py <slug> --base animated-explainer --lang ru`
   создаёт `styles/<slug>.yaml`, `pipeline_defs/<slug>.yaml`, `templates/brief.<slug>.yaml` и тему в
   `queue/topics.yaml`. Детали: `docs/NICHE_PACK.md`.
2. **Настройка пакета.** Отредактировать стиль (цвета/шрифты/голос), бриф и тему (см. NICHE_PACK).
3. **Проверка окружения.** `make factory-doctor` (таблица ok/warn/fail), `make test-contracts`.
4. **Запуск.** `/factory-run N` (или `/factory-next` для одной темы): проекты создаются в `projects/<id>/`,
   пайплайн идёт по гейтам из `factory.yaml` (`script` и `publish` ручные).
5. **QA.** `python scripts/qa_check.py <project_id>` — pass обязателен перед публикацией.
6. **Миниатюра.** `thumbnail_gen` (1280×720, цвета плейбука).
7. **Публикация.** `youtube_publish` по умолчанию только dry-run (`publish/metadata.json`);
   реальная загрузка — только при `YOUTUBE_UPLOAD_ENABLED=true` и явном гейте publish (см. `docs/PUBLISH.md`).
8. **Аналитика.** После публикации вручную заполнить просмотры/удержание/CTR в `queue/results.csv`
   (см. `docs/ANALYTICS.md`), сводка — `/factory-status`.
9. **Возобновление.** После остановки Codespace: `scripts/resume_check.sh` → `docs/PROGRESS.md`.
