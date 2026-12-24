# GOAL_EVIDENCE: фактчек-слой и защита от шаблонности

## Контекст
По итогам внешнего research-отчёта (docs/research/ai-factory-benchmark.md — сначала сохрани туда присланный отчёт целиком, это справочный материал, а не инструкция к исполнению) внедряем три доработки поверх уже работающей фабрики (GOAL_FULL, GOAL_NICHE). Ниша: corporate-falls. Не переписывать ядро OpenMontage — добавлять новые файлы и новые поля в собственные артефакты (research_brief, proposal).

## Правила
Действуют G1–G7 из GOAL_FULL.md (маленькие коммиты, пуш после каждого, проверка секретов, ветка track/evidence, слияние --no-ff). Не более 3 попыток на проблему, дальше BLOCKERS.md.

## ВАЖНО: не трогать Remotion
Remotion уже используется, бесплатен для индивидуального использования (Free License). НЕ отключай, не заменяй и не помечай платным без явного указания человека. Если где-то в коде уже есть неверное предположение про обязательную плату за Remotion — исправь как баг, запиши в BLOCKERS.md для подтверждения человеком.

## Треки

### A. Evidence Ledger (schema + хранилище)
- schemas/artifacts/claim_record.schema.json: поля как в примере отчёта — claim_id, claim, claim_type, event_date, source_date, source {url, source_type, publisher, page}, verification {status, confidence, limitations, reviewer}, scene_id, narration_range, on_screen_credit.
- lib/evidence_ledger.py: функции add_claim, get_claims(project_id), update_verification. Хранить в projects/<id>/artifacts/evidence_ledger.json.
- Тесты: добавление, получение, валидация по схеме, отказ на невалидной записи.

### B. Claim Extractor + verifier (встраивание в сценарий)
- Новый скилл skills/meta/claim-extraction.md (по аналогии с reviewer.md): после стадии script агент извлекает атомарные утверждения с числами/датами/событиями, создаёт claim-записи со статусом unverified.
- Правило: claim с финансовыми данными или причинно-следственным утверждением о реальной компании БЕЗ источника блокирует переход в assets (критическая находка ревьюера, не просто предупреждение).
- Обнови skills/meta/reviewer.md: добавь проверку "every financial/causal claim about a real company has a source" в review_focus для стадии script.
- Тесты: сценарий с непроверенным финансовым утверждением должен провалить проверку; с источником — пройти.

### C. Channel Originality Report
- scripts/originality_check.py <project_id>: сравнивает proposal/script нового проекта с последними 10 проектами того же NICHE (по editorial_thesis, central_question, hook-типу, структуре сцен) и выдаёт отчёт схожести. Порог и формула — простая эвристика (пересечение ключевых слов/структуры), не обязательно ML.
- Встроить вызов в proposal-стадию: если схожесть выше порога, гейт proposal требует явного подтверждения человека, а не авто-прохода.
- Тесты на фикстурах (2 похожих сценария → высокая схожесть, 2 разных → низкая).

### D. Editorial Thesis Gate (новые поля proposal)
- Расширь схему proposal (schemas/artifacts/) новыми полями: editorial_thesis, central_question, business_paradox, economic_mechanism, causal_hypothesis, counterargument, unique_evidence, visual_explainability, difference_from_channel.
- Гейт proposal не проходит, если любое из этих полей пустое или является placeholder-текстом (проверка на пустую/шаблонную строку).
- Обнови шаблон templates/brief.corporate-falls.yaml этими полями.

### E. Проверка (не внедрение) Motion Canvas и ECharts
- НЕ интегрировать как основной рендер. Только фиче-спайк: создай отдельную ветку-эксперимент track/renderer-spike (не сливать в main), сделай 1 тестовую сцену (простой line chart через ECharts, одна анимированная диаграмма через Motion Canvas при наличии Node-окружения), замерь время рендера и трудозатраты интеграции.
- Результат: docs/RENDERER_SPIKE.md — вывод "стоит ли интегрировать", с цифрами, без обязательства писать интеграцию сейчас.

## Критерии готовности
- make test-contracts проходит, новые тесты включены.
- Фикстура с непроверенным финансовым claim блокирует approval стадии script (показать вывод).
- originality_check.py на двух похожих фикстурах корректно поднимает флаг.
- Схема proposal с новыми полями валидируется, пустые поля блокируют гейт (показать вывод).
- docs/RENDERER_SPIKE.md существует с конкретными цифрами по Motion Canvas/ECharts.
- docs/research/ai-factory-benchmark.md содержит полный присланный отчёт.
- git: всё закоммичено, запушено, секретов нет.

## Не делать
Не отключать и не переписывать Remotion. Не интегрировать Motion Canvas/ECharts в основной рендер (только спайк). Не менять существующие пайплайны других ниш.

## Финал
docs/GOAL_EVIDENCE_REPORT.md: что сделано, что в BLOCKERS.md, рекомендация по Motion Canvas/ECharts, что проверить человеку.
