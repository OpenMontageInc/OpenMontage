# GOAL_EVIDENCE_REPORT — фактчек-слой и защита от шаблонности

Дата: 2026-12-09. Ветки: `track/evidence` (треки A–D, слито в main), `track/renderer-spike` (трек E, не слито).

## Что сделано

### A. Evidence Ledger
- `schemas/artifacts/claim_record.schema.json` — claim_id, claim, claim_type, event_date, source_date,
  source {url, source_type, publisher, page}, verification {status, confidence, limitations, reviewer},
  scene_id, narration_range, on_screen_credit.
- `lib/evidence_ledger.py` — `add_claim`, `get_claims(project_id)`, `update_verification`, плюс гейтовые
  `unverified_risky_claims` и `script_approval_blocked`. Хранение: `projects/<id>/artifacts/evidence_ledger.json`
  (атомарная запись, валидация по схеме, отказ на невалидной записи и дубликате claim_id).
- Тесты: `tests/contracts/test_evidence_ledger.py` (18 тестов: добавление, получение, схема, отказ).

### B. Claim Extractor + verifier
- `skills/meta/claim-extraction.md` — новый скилл: извлечь атомарные claim-ы после script, создать записи
  `unverified`, верифицировать, гейт перед assets, on-screen credits.
- `skills/meta/reviewer.md` — раздел «Claim Ledger Review» и проверка
  «every financial/causal claim about a real company has a source» для стадии script.
- Правило в коде: финансовый/причинный claim о реальной компании без источника блокирует переход в assets
  (критическая находка, не предупреждение). Демонстрация:
  ```
  BEZ ISTOCHNIKA: allowed = False | критическая находка: финансовые/причинно-следственные claim-ы
  о реальной компании без источника: clm-001. Переход script → assets заблокирован.
  S ISTOCHNIKOM: allowed = True | все рискованные claim-ы имеют источник/верификацию
  ```

### C. Channel Originality Report
- `scripts/originality_check.py <project_id> [--threshold 0.6] [--json]` — сравнивает editorial_thesis,
  central_question, hook и структуру сцен с последними 10 проектами той же ниши; взвешенная эвристика
  (Jaccard + SequenceMatcher), отчёт в JSON/тексте, exit 1 при флаге.
- Гейт proposal: при схожести выше порога требуется явное подтверждение человека (записано в
  `.opencode/commands/factory-next.md`).
- Демонстрация на фикстурах:
  ```
  похожий:  макс. схожесть: 0.843 → proposal-гейт: требуется явное подтверждение человека (exit 1)
  разный:   макс. схожесть: 0.0   → proposal-гейт: схожесть в норме (exit 0)
  ```
- Тесты: `tests/contracts/test_originality_check.py` (4 теста на фикстурах).

### D. Editorial Thesis Gate
- `schemas/artifacts/proposal_packet.schema.json` расширен 9 полями: editorial_thesis, central_question,
  business_paradox, economic_mechanism, causal_hypothesis, counterargument, unique_evidence,
  visual_explainability, difference_from_channel (опциональны в схеме — другие ниши не ломаются).
- `lib/editorial_thesis_gate.py` — `validate_editorial_thesis(packet)` / `assert_editorial_thesis`:
  пустые и placeholder-значения блокируют гейт.
- `templates/brief.corporate-falls.yaml` — шаблон с этими полями.
- Демонстрация:
  ```
  ПОЛНЫЙ ПАКЕТ: passed = True
  PLACEHOLDER:  passed = False | placeholder: ['causal_hypothesis']
  ПУСТОЕ ПОЛЕ:  passed = False | пусто: ['unique_evidence']
  ```
- Тесты: `tests/contracts/test_editorial_thesis_gate.py` (16 тестов, включая валидацию схемы).

### E. Спайк Motion Canvas и ECharts (не интеграция)
- Ветка `track/renderer-spike` (не слита): docs/RENDERER_SPIKE.md с замерами.
- ECharts 6.1.0: установка 2.7 с; SSR-рендер 1280×720 line chart — **62.6 мс/кадр** (SVG 4801 байт);
  экстраполяция: 3 с @30fps ≈ 5.6 с. Работает в чистом Node без браузера.
- Motion Canvas 3.17.2: установка 13.3 с; в Node не импортируется (directory imports), в браузере через
  Vite+puppeteer (ещё 45 с установки) узлы требуют полного контекста сцены/плеера
  (`The scene is not available in the current context`) → headless-рендер без полного пайплайна невозможен (оценка 1–2 дня, хрупко).

### Remotion
Не отключался и не заменялся. Поиск по коду неверных предположений об «обязательной плате» ничего не нашёл:
единственные упоминания лицензии — корректное «компании *могут* нуждаться в коммерческой лицензии»
в вендорных skill-файлах. Исправлять нечего.

## Тесты
- `make test-contracts` → **1643 passed, 9 skipped** (1605 базовых + 38 новых: 18 ledger, 16 editorial gate, 4 originality).

## Что в BLOCKERS.md
- `docs/research/ai-factory-benchmark.md` — внешний research-отчёт **не был прислан** в этой сессии; файл не создан, чтобы не выдумывать содержимое. Нужен от человека (прислать отчёт целиком).
- Живой тест Kaggle (из прошлой цели) — по-прежнему требует `KAGGLE_API_TOKEN`.

## Рекомендация по Motion Canvas / ECharts
- **ECharts** — рекомендуется для графиков/data-driven сцен: быстрый детерминированный SSR (62.6 мс/кадр),
  без браузера, интеграция низкая.
- **Motion Canvas** — не интегрировать сейчас: headless-рендер упирается в браузерный плеер, высокая
  стоимость и хрупкость при отсутствии явной задачи на его уникальные возможности.
- Оба не заменяют Remotion как основной рендер.

## Что проверить человеку
1. Пересмотр гейтовой политики: script approval теперь блокируется при рискованных claim-ах без источника
   (это меняет поведение пайплайна для ниши corporate-falls).
2. Прислать `ai-factory-benchmark` отчёт → `docs/research/ai-factory-benchmark.md`.
3. Подтвердить порог оригинальности (0.6) и веса компонентов на реальных выпусках.
4. При наличии токена Kaggle — прогнать `scripts/kaggle_live_smoke.py`.
