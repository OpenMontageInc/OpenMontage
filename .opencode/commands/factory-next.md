# Команда: /factory-next

Назначение: взять следующую тему со статусом `pending` из `queue/topics.yaml`, создать проект
`projects/<kebab-id>/` по правилам `AGENT_GUIDE.md`, вести пайплайн с гейтами и обновить статус в очереди.

Ниша не выбрана — команда не пишет нишевые плейбуки и сценарии, только инфраструктуру проекта.

## Шаги выполнения

1. **Прочитать очередь.** Загрузить `queue/topics.yaml`. Найти первую запись со статусом `pending`.
   Если таких нет — завершиться с сообщением "очередь пуста, нет тем со статусом pending".

2. **Выбрать project_id.** Возьми `id` темы (kebab-case). project_id = `id`.

3. **Создать workspace проекта** (по правилу `AGENT_GUIDE.md > Project Directory Convention`):
   ```
   projects/<project_id>/
   ├── artifacts/          # JSON артефакты этапов (brief, script, scene_plan, asset_manifest, edit_decisions)
   ├── assets/
   │   ├── images/
   │   ├── video/
   │   ├── audio/
   │   └── music/
   ├── renders/
   │   └── final.mp4
   └── checkpoint_*.json   # чекпоинты этапов (lib/checkpoint.py)
   ```
   Если директория уже существует — не перезаписывать, продолжить с текущего этапа.

4. **Записать бриф.** Скопировать `templates/brief.template.yaml` в
   `projects/<project_id>/artifacts/brief.yaml` и заполнить поля из темы (topic_id, title, language,
   duration, format, pipeline). Поля ниши оставить плейсхолдерами.

5. **Провести пайплайн с гейтами** (`idea -> script -> scene_plan -> assets -> edit -> compose -> publish`):
   - политики гейтов — из `factory.yaml`: `script` и `publish` всегда ручные;
     остальные авто-одобрять только через явную запись `approval_policy` в decision_log;
   - перед утверждением proposal запустить `scripts/originality_check.py <project_id>`:
     если схожесть с последними 10 проектами ниши выше порога, гейт proposal требует
     явного подтверждения человека (не авто-проход);
   - На каждом этапе записать `in_progress` чекпоинт через `lib/checkpoint.py`.
   - Выполнить этап, написать канонический артефакт в `artifacts/`.
   - Если для этапа `human_approval_default: true` (manifest пайплайна) — записать чекпоинт
     `awaiting_human` и **завершить ход**, дождаться одобрения пользователя.
   - После одобрения — записать `completed` с артефактом и перейти к следующему этапу.
   - Оркестрация не пишется в Python: решения этапов принимает агент по скиллам; Python — только инструменты.

6. **Обновить очередь.** В `queue/topics.yaml` установить статус темы:
   - `in_progress` — пока пайплайн läuft;
   - `completed` — после этапа `compose` (final.mp4 собран);
   - `blocked` — если этап не пройден (причину записать в `BLOCKERS.md` и перейти к следующей теме).

7. **Записать итог в results.csv.** Добавить строку в `queue/results.csv`
   (`id,дата,длительность,стоимость,qa,путь,просмотры,удержание,ctr`):
   результат `scripts/qa_check.py <project_id>`, суммарная стоимость
   инструментов, путь к `renders/final.mp4`. Колонки просмотров/удержания/ctr
   оставить пустыми (ручное заполнение после публикации, см. docs/ANALYTICS.md).

8. **Отчитаться.** Кратко: project_id, этап, статус, путь к final.mp4 (если есть).

## Правила
- Ядро OpenMontage не править. Только новые файлы (tools/, scripts/, docs/, .opencode/commands/, kaggle/, queue/).
- Секреты не печатать, не коммитить. Только .env / переменные окружения.
- Платные API не вызывать. Деньги не тратить.
- Каждый трек в своей ветке; перед слиянием пройти make test-contracts.
