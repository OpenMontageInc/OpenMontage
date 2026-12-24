# GOAL_FULL: законченная фабрика видео (ниша = параметр)

## Контекст
Форк OpenMontage в Codespaces. Тяжёлая GPU-генерация идёт на Kaggle (2×T4), остальное в Codespace. Ядро (мост на Kaggle в mock, очередь, qa_check) уже сделано, см. docs/CORE_REPORT.md. Не переделывай, расширяй. Ниша НЕ выбрана: используй параметр NICHE и плейсхолдеры. После выбора ниши человек запустит scripts/new_niche.py.

Работа может продолжаться в другом аккаунте GitHub (другой Codespace на том же репозитории). Единственный способ передать работу: закоммиченное и запушенное. Незакоммиченное в старом Codespace недоступно новому аккаунту.

## Правила
1. Перед кодом прочитай AGENT_GUIDE.md, PROJECT_CONTEXT.md, tools/base_tool.py, tools/tool_registry.py и 1–2 существующих инструмента-образца. Контракт не угадывать.
2. Ядро OpenMontage не править, только добавлять файлы. Если без правки никак: запись в BLOCKERS.md и дальше.
3. Секреты не печатать, не коммитить, не писать в логи. В отчётах только имена переменных, не значения. Платные API не вызывать, деньги не тратить.
4. Не более 3 попыток на одну проблему, потом BLOCKERS.md и следующий трек.
5. До 3 параллельных треков (субагенты, если есть; иначе по очереди).
6. Происхождение ассетов всегда явное: mock, stock, kaggle, local. Тихая подмена запрещена.
7. Гейты script и publish ручные. Остальные авто-одобрять только через явную запись approval_policy в decision_log.

## Git-правила (обязательно)
G1. Перед началом работы в каждом сеансе:
   - git config user.name и user.email: если не заданы, используй имя и email текущего аккаунта GitHub (из `gh api user`). Не выдумывай чужие данные.
   - git status: если есть незакоммиченные изменения от предыдущего сеанса, сначала закоммить их (см. G3).
   - git pull --rebase origin main: подтянуть коммиты из другого аккаунта. Если конфликт, не угадывай: запиши в BLOCKERS.md и остановись на этом треке.
G2. Коммиты маленькие: один коммит на законченный шаг (инструмент, тест, документ), а не один на трек. Формат сообщения: `<трек>: <что сделано>`, например `B: kaggle_image tool + contract tests`.
G3. Перед каждым коммитом:
   - git add только нужные файлы, не git add -A вслепую.
   - Проверь индекс: git diff --cached | grep -iE "(api[_-]?key|secret|token|password|BEGIN [A-Z ]*PRIVATE KEY)" должен быть пустым. Если нет, убери файл из индекса, запиши в BLOCKERS.md и не коммить.
   - Не коммить: .env, .kaggle/, kaggle.json, .kaggle-work/, logs/, projects/, *.mp4, *.wav, *.mp3, кэш весов моделей. Если этих путей нет в .gitignore, добавь их отдельным коммитом `chore: gitignore runtime artifacts`.
G4. После каждого коммита сразу git push origin HEAD. Не копить коммиты до конца трека.
   - Не делай force push, git reset --hard на чужих коммитах и git rebase опубликованной истории.
   - Если push отклонён, выполни git pull --rebase, затем push. Если снова ошибка, запиши в BLOCKERS.md и продолжай локальные коммиты, пуш повтори в следующем сеансе.
G5. Ветки: каждый трек в ветке track/<буква>, например track/E. Когда трек готов и make test-contracts проходит, слей в main через git merge --no-ff, запушь main. Старую ветку не удалять.
G6. Перед тем как закончить сеанс (или при приближении к лимиту 12 часов): обнови docs/PROGRESS.md (сделано / дальше / заблокировано, последний коммит), закоммить и запушь. Это точка передачи другому аккаунту.
G7. В конце: git status должен быть чистым, git log --oneline -20 вставить в docs/GOAL_FULL_REPORT.md, всё запушено.

## P0 (обязательно)

### 1. Возобновляемость
- docs/PROGRESS.md (формат + первая запись), scripts/resume_check.sh: git status, git log -1, непушнутые коммиты (git log origin/main..HEAD), незавершённое из PROGRESS.md.
- Раздел в docs/FACTORY.md: как продолжить в новом аккаунте (открыть репозиторий, New codespace, opencode, /goal resume).

### 2. factory-doctor
- scripts/factory_doctor.py и make factory-doctor: версии Python/Node/FFmpeg, свободное место, заданные переменные окружения (только имена), доступность Kaggle API, результат make test-contracts. Таблица ok/warn/fail.

### 3. Озвучка ru / kk / en
- Проверь существующие TTS-инструменты. Если нет бесплатного на edge-tts, добавь как BaseTool (язык, голос, текст, выход в projects/<id>/assets/audio/). Тайминги слов, если их требует subtitle_gen.
- docs/VOICES.md: язык × инструмент × голоса × проверено/не проверено. Живой тест (3 фразы на язык), если есть сеть, иначе «не проверено».

### 4. Сквозной тест без ключей
- scripts/e2e_demo.sh <project-id>: 30–45 секунд видео от темы до renders/final.mp4 бесплатным путём (озвучка, Remotion/HyperFrames, открытые архивы или карточки). Без Kaggle и платных ключей, mock там, где нужен GPU.
- qa_check.py: pass на результате. Затем подмени ассет, qa_check должен дать fail.

### 5. Генератор нишевого пакета
- scripts/new_niche.py <slug> --base <пайплайн> --lang <ru|kk|en>: styles/<slug>.yaml, pipeline_defs/<slug>.yaml (копия базового), templates/brief.<slug>.yaml, плейсхолдеры голоса и музыки, запись в queue/topics.yaml. Валидация схемами и тестами.
- Проверь на demo-niche и удали следы. docs/NICHE_PACK.md: что менять руками.

### 6. Запуск фабрики
- .opencode/commands/factory-run.md: берёт N тем со статусом pending, создаёт проекты, ведёт пайплайн по гейтам, обновляет статус и пишет queue/results.csv (id, дата, длительность, стоимость, qa pass/fail, путь).
- factory-next.md и factory-status.md обновить под results.csv. Настройки гейтов в factory.yaml, по умолчанию script и publish ручные.

### 7. Учёт квоты Kaggle
- Инструменты моста пишут logs/kaggle_usage.jsonl (время GPU, задание, статус). Предохранитель: если за неделю сумма больше KAGGLE_WEEKLY_GPU_HOURS (в factory.yaml, по умолчанию 20, пометь «проверь свою квоту»), задание не отправляется, понятная ошибка.
- scripts/usage_report.py: сводка за неделю.

## P1 (желательно)

### 8. Миниатюры
- thumbnail_gen (BaseTool, Pillow): 1280×720, фон + текст + цвета из плейбука, 2–3 раскладки. Тесты на размер, формат, контраст.

### 9. Публикация (только dry-run)
- youtube_publish: по умолчанию пишет projects/<id>/publish/metadata.json. Реальная загрузка только при YOUTUBE_UPLOAD_ENABLED=true и после явного гейта publish. OAuth только из окружения. В тестах без реальных запросов.
- docs/PUBLISH.md: ограничения YouTube API (проверь актуальные правила; непроверенные проекты могут загружать только приватные видео).

### 10. Субтитры для ru и kk
- Кириллица, шрифты в Remotion. Исправления только добавлением файлов. Результат в docs/VOICES.md.

### 11. Живой тест Kaggle (условный)
- Если заданы KAGGLE_USERNAME и KAGGLE_KEY: scripts/kaggle_live_smoke.py (картинка + 4–5-секундный клип), результат в docs/KAGGLE_LIVE_REPORT.md. Если ключей нет: «pending: нет ключей», не имитировать.

## P2 (если останется время)
- docs/ANALYTICS.md и колонки для ручной записи просмотров, удержания, CTR в queue/results.csv.
- Цели Makefile: factory-doctor, e2e, new-niche, usage.
- docs/FACTORY.md: единая инструкция «от выбора ниши до публикации».

## Критерии готовности (проверяются командами)
- make test-contracts проходит, число тестов выведено.
- registry.discover() находит kaggle_image, kaggle_video, TTS-инструмент (или обоснование), thumbnail_gen, youtube_publish (вывод показать).
- make factory-doctor: без fail для окружения Codespace.
- e2e_demo.sh создаёт final.mp4; qa_check: pass на нём, fail на подменённом ассете.
- new_niche.py на demo-niche создаёт валидный пакет и чисто удаляется.
- Предохранитель Kaggle блокирует задание при превышении лимита (тест).
- Файлы есть: docs/PROGRESS.md, VOICES.md, NICHE_PACK.md, PUBLISH.md, FACTORY.md, GOAL_FULL_REPORT.md; queue/results.csv; три команды в .opencode/commands/.
- git status чист, все коммиты запушены в origin, в main есть слияния треков, grep по секретам в истории последних коммитов пуст.

## Не делать
Не выбирать нишу и не писать нишевые сценарии. Не включать реальную загрузку на YouTube. Не тратить деньги. Не запускать реальный Kaggle без ключей. Не делать force push.

## Финал
docs/GOAL_FULL_REPORT.md: что сделано по P0/P1/P2, что проверено живьём, что только в mock, что в BLOCKERS.md, последние 20 коммитов, что человеку сделать дальше (ключи, выбор ниши, new_niche).
