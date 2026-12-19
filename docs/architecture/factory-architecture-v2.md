# Архитектура видео-фабрики OpenMontage v2

**Статус:** целевая архитектура (только документация; код, skills, schemas, pipeline_defs, styles не менялись).
**Дата:** 2026-12-19.
**Ветка:** `track/architecture-research` (worktree от `origin/main`, потому что основной checkout занят чужими незакоммиченными изменениями).
**Область:** фабрика видео **без обязательной GPU-генерации**. Основной путь — воспроизводимый локальный/CPU-стек; GPU-генерация — только явно одобренное дополнение.

Документ опирается на уже проведённые исследования и не повторяет их:

- [`documentary-craft.md`](../research/documentary-craft.md) — хук 5–15 c, структура rise-and-fall, темп/длина плана, анти-слоп.
- [`source-material-guide.md`](../research/source-material-guide.md) — архивы, сток, лицензии, fair use, фактчекинг, карточка происхождения.
- [`footage-selection-automation.md`](../research/footage-selection-automation.md) и [`footage-selection-proposals.md`](../research/footage-selection-proposals.md) — подбор B-roll, дедупликация, safety.
- [`non-ai-2d-video-methods.md`](../research/non-ai-2d-video-methods.md) и [`non-ai-2d-video-proposals.md`](../research/non-ai-2d-video-proposals.md) — стек без диффузии, HyperFrames/Remotion/FFmpeg, Ken Burns, оценки времени.
- [`2d-animation-resources.md`](../research/2d-animation-resources.md), [`2d-animation-proposals.md`](../research/2d-animation-proposals.md), [`../2d-animation-allowlist.yaml`](../2d-animation-allowlist.yaml) — лицензии и allowlist SVG/иконок.
- [`visual-vocabulary-corporate-falls.md`](../research/visual-vocabulary-corporate-falls.md) — 4 типа подачи и легальные motion-референсы.
- [`youtube-growth-policy.md`](../research/youtube-growth-policy.md) и [`youtube-growth-proposals.md`](../research/youtube-growth-proposals.md) — упаковка, первые 30 c, A/B, AI disclosure, политика faceless-каналов.
- [`proposed-changes.md`](../research/proposed-changes.md) — приоритетные предложения по фактчеку, правам, темпу и анти-слопу.
- Текущее устройство: [`../ARCHITECTURE.md`](../ARCHITECTURE.md), [`../FACTORY.md`](../FACTORY.md), [`../../pipeline_defs/corporate-falls.yaml`](../../pipeline_defs/corporate-falls.yaml), [`../NICHE_corporate-falls.md`](../NICHE_corporate-falls.md).

---

## 1. Принципы и границы

1. **Текст, факт и право — раньше картинки.** Сначала `research → proposal → script → scene_plan`, затем ассеты и рендер.
2. **CPU-first.** Выпуск должен собираться без GPU, платных API и доступа к закрытым моделям: HyperFrames (HTML/CSS/GSAP) + FFmpeg + легальный сток/архив + allowlist SVG + `edge-tts`.
3. **Никаких тихих подмен.** Смена рантайма, TTS-провайдера, источника визуала, генеративного пути или обещанного визуального типа — только через явное решение и запись в `decision_log`; при блокере — остановка и вопрос человеку.
4. **Всё воспроизводимо и проверяемо.** У каждого ассета есть происхождение и права; у каждого факта — claim в ledger; у каждой сцены — тип, длительность, фокус и режим источника.
5. **GPU-генерация опциональна.** По умолчанию выключена; включается только для конкретных сцен по явному согласию, с бюджетом, раскрытием AI и без права незаметно заменить ею проблемный сток/2D.
6. **Публикация — dry-run по умолчанию.** Реальная загрузка только после ручного гейта и при явно включённых флагах/секретах в окружении.

Вне рамок этого документа: реализация кода, выбор ниши за владельца, платные вызовы, юридические консультации.

---

## 2. Целевой поток

```mermaid
flowchart TD
    Q["Очередь тем / бриф"] --> R["research<br/>research_brief + источники"]
    R --> P["proposal<br/>proposal_packet + decision_log<br/>hook_15s + editorial thesis"]
    P -->|"human gate: концепция, runtime, бюджет"| S["script<br/>script + evidence_ledger"]
    S -->|"human gate: сценарий и фактчек"| SP["scene_plan<br/>scene_plan: visual_modes, visual_beats"]
    SP -->|"human gate: раскадровка"| A["assets<br/>asset_manifest + rights registry + safety"]
    A -->|"human gate: ассеты и права"| E["edit<br/>edit_decisions"]
    E --> C["compose<br/>HyperFrames / FFmpeg<br/>render_report + final_review"]
    C --> QA["QA<br/>qa_check + visual_diversity + права/факты"]
    QA -->|"fail: revise/fix"| C
    QA -->|"pass"| PUB["publish (dry-run)<br/>publish_log + metadata.json"]
    PUB -->|"human gate: approve"| DONE["Готово к ручной загрузке"]

    R -. "claim ledger" .-> S
    P -. "hook_15s / thesis gate" .-> S
    S -. "editorial beats" .-> SP
    SP -. "safety/dedup gate" .-> A
    A -. "rights + provenance" .-> QA
    QA -. "AI disclosure / packaging" .-> PUB
```

Основной рантайм композиции фиксируется на `proposal` (`render_runtime: hyperframes`, `composition_mode: atelier` для corporate-falls) и не меняется по ходу пайплайна.

---

## 3. Основной стек и запасной путь

| Слой | Основной выбор | Запасной / опция | Лицензия и проверка |
|---|---|---|---|
| Композиция | **HyperFrames** (HTML/CSS/SVG/GSAP, headless, локальный рендер) | **Remotion** только если выбран на proposal и позволяет лицензия | HyperFrames: Apache 2.0, локальный рендер бесплатен без аккаунта; FAQ проверен 2026-12-19: [hyperframes FAQ](https://hyperframes.heygen.com/faq). Ориентир из FAQ: 300 кадров 1920×1080 ≈ 9.8 с (зависит от композиции). |
| Пост/сборка/Ken Burns | **FFmpeg** (`zoompan`, `xfade`, concat, аудио, энкод) | HyperFrames-слои для движения по стиллам | FFmpeg: LGPL-2.1+ по умолчанию, GPL-части опциональны; для стандартной сборки не включать `--enable-gpl`/`--enable-nonfree`; проверено 2026-12-19: [FFmpeg legal](https://www.ffmpeg.org/legal.html). |
| Реальный визуал | Легальный сток/архив (Pexels, Pixabay, Coverr, Wikimedia Commons, LOC, NARA, Internet Archive, NASA/ESA с их ограничениями) | Собственные нейтральные съёмки | Условия и подводные камни — в [`source-material-guide.md`](../research/source-material-guide.md), проверка источников 2026-12-18; сток не лицензирует автоматически людей и товарные знаки. |
| 2D/SVG | Собственные SVG + allowlist [`2d-animation-allowlist.yaml`](../2d-animation-allowlist.yaml) (Lucide ISC, Tabler/Phosphor/Line MD MIT, Open Doodles CC0 и т.д.) | ManimCE для 15–30 с математических вставок; p5/Lottie нишево | Allowlist проверен 2026-12-18; MIT/ISC требуют сохранения notice, CC0 — нет. unDraw в авто-ingest запрещён. |
| Озвучка | **`edge-tts`** (`tools/audio/edge_tts.py`, ru-RU-DmitryNeural / en-US-BrianNeural по стилю) | Piper/local, запись человека или другой TTS — только по approval | По коду (проверено 2026-12-19): бесплатно, без API-ключа, но требует сети к внешнему endpoint; доступность сервиса не гарантирована. |
| Музыка/звук | `music_library/` или royalty-free (например, Pixabay Music) | Генерация музыки — только явно одобренная опция | Проверять лицензию трека и сохранять provenance; без тихой подмены на другой источник. |
| Графика/данные | `diagram_gen`, `math_animate`, собственные SVG/HTML | `code_snippet` для точных данных | Данные пересобираются из первоисточника с on-screen credit; не копировать дизайн чужих графиков. |

### Remotion как запасной путь: лицензия

По [Remotion License & Pricing](https://www.remotion.dev/docs/license/pricing) (проверено 2026-12-19):

- Free License — для физлиц и компаний **до 3 человек**, включая автоматизацию и коммерческое использование;
- Company License — `$0.01` за рендер (пакетами по 1000, минимум `$100/мес`) и/или `$25/мес/место` для creators;
- Enterprise — от `$500/мес`.

Правило: если организация не проходит под Free License, Remotion нельзя использовать без оплаченной лицензии. Выбор Remotion допустим только на `proposal` (или после явного одобрения смены рантайма), с фиксацией в `decision_log` и `proposal_packet.production_plan.render_runtime`. Тихо переключаться с HyperFrames на Remotion при сбое нельзя.

---

## 4. Стадии: входы, выходы, инструменты, гейты, роли

Манифест `pipeline_defs/corporate-falls.yaml` — источник правды по `human_approval_default` и `required_tools`; таблица ниже описывает целевую v2 и явно отмечает, где QA вынесена в отдельную стадию.

| Стадия | Входы | Выходы (канонические артефакты) | Инструменты | Гейты (блокирующие) | Делает агент | Решаю я (человек) |
|---|---|---|---|---|---|---|
| **research** | тема/бриф, очередь, допустимые источники | `research_brief`; черновые записи в `evidence_ledger` | веб-поиск/чтение; `video_analyzer`/транскрипт для референса; SEC EDGAR и архивы | ≥5 источников с URL, ≥3 data_points, статус компании на дату, красные флаги темы; risky-claims имеют источник | собирает первичные и вторичные источники, проверяет даты/единицы, фиксирует разногласия, предлагает 3+ угла | утверждает тему или отправляет в `blocked`/«отложить» при красном флаге; решает спорные рамки |
| **proposal** | `research_brief` | `proposal_packet`, `decision_log`; целевые `metadata.hook_15s`, editorial thesis | `editorial_gate` (`validate_proposal`), `lib/editorial_thesis_gate.py` (цель — подключить как гейт), registry preflight | `hook_15s` (`beat_0_5`, `beat_5_15`, `source_claim_id`) без запрещённых интро-фраз; непустые `central_question` и editorial thesis; `render_runtime` и `composition_mode` зафиксированы; 3 разных концепции; честная смета; «оба рантайма предложены, если оба доступны» | пишет 3 концепции, хук, тезис, контраргумент, план стадий, смету, риски, вариант без GPU | **выбирает концепцию**, рантайм и режим (atelier/templated), музыку, бюджет, разрешает/запрещает GPU-опцию; одобряет пакет |
| **script** | `proposal_packet`, `research_brief`, `evidence_ledger` | `script`; обновлённый `evidence_ledger.json` | claim extraction skill + `lib/evidence_ledger.py`; при необходимости `script_pacing_check` (план) | Каждый фактический тезис — claim; financial/causal о реальной компании без источника/verified блокируют переход; disputed подан как факт — блок; WPM и паузы в целевой вилке; editorial thesis/central_question отражены; causal beat sheet (план) | извлекает атомарные claim’ы, ищет подтверждение/опровержение, пишет сценарий с паузами и on-screen credit | **одобряет сценарий и фактчек** или возвращает на правку; решает, как подать спорный факт |
| **scene_plan** | `script`, `proposal_packet`, `evidence_ledger` | `scene_plan` (+ `metadata.visual_modes`, `visual_types`, `visual_beats`, `focus_changes`, `ai_disclosure`) | `editorial_gate` (`validate_scene_plan`), `visual_diversity_check.py`, `diagram_gen`/`math_animate` как доступные инструменты | ≥4 типов подачи на >90 c, ни один ≤40%; B-roll/архив 2.5–6.0 c; сцена ≥1.0 c (кроме `dramatic_flashes`); смена фокуса ≤6 c; ≤2 одинаковых перехода подряд; `generated_ai` требует `ai_disclosure`; каждый ассет реализуем заявленным инструментом | раскладывает сценарий на сцены, выбирает тип подачи/режим источника, пишет visual_beat и источники, проверяет ритм и разнообразие | **одобряет раскадровку**; решает, допустима ли абстрактная метафора/архивная вставка в спорном месте |
| **assets** | `scene_plan`, `script`, `proposal_packet`, `evidence_ledger` | `asset_manifest`, `rights_registry.json` (цель), sidecar `.safety.json`, аудио/музыка/сабтитры, `assets/**` | `tts_selector` (приоритет `edge_tts`), `image_selector`/`video_selector` с `visual_beat`, сток/архив, allowlist SVG, `diagram_gen`, `math_animate`, `audio_mixer`/`subtitle_gen` | safety-gate fail-closed на людей/логотипы/водяные знаки/чужой текст; dedup по SHA-256/dHash; provenance и лицензия у 100% ассетов; бюджет; никаких неподтверждённых замен заблокированного футажа; AI-ассеты только при одобрении + disclosure | генерирует озвучку, диаграммы, SVG; ищет и проверяет сток (контакт-лист/кадры), заполняет права, запускает gating | **одобряет ассеты поштучно/по сценам** (filmstrip), права, голос и траты; решает судьбу заблокированных кандидатов |
| **edit** | `scene_plan`, `asset_manifest`, `script` | `edit_decisions` | `video_compose`-подготовка, `audio_mixer`, `subtitle_gen`, `editorial_gate.validate_scene_plan` | Все cut’ы ссылаются на существующие ассеты; нет дыр/перекрытий; `render_runtime` совпадает с proposal; сабтитры и ducking настроены; ритм/переходы соблюдены; нет debug-оверлеев в плане | собирает таймлайн, назначает Ken Burns/переходы, расставляет паузы, сабтитры, музыку и ducking | обычно авто; вмешивается при спорном монтаже или смене ритма |
| **compose** | `edit_decisions`, `asset_manifest`, `scene_plan`, `proposal_packet` | `render_report`, `final_review`, `renders/final.mp4` | `video_compose` → `hyperframes_compose` (`lint`/`validate`/render) или FFmpeg; `audio_mixer` | `hyperframes lint/validate` проходят; нет тихой смены runtime; ffprobe/длительность/аудио; `final_review` проверяет реальные кадры; нет debug HUD/скрабберов | рендерит, проверяет кадры/звук/субтитры, фиксирует фактический runtime | обычно авто; утверждает только при запросе/исключении |
| **QA** | `renders/final.mp4`, `final_review`, все артефакты, `asset_manifest`, `rights_registry`, `evidence_ledger` | `qa_report` (цель; сейчас результаты в `final_review`/`qa_check`) | `scripts/qa_check.py`, `scripts/visual_diversity_check.py`, `editorial_gate`, проверка прав/секретов | Блокирующие: ffprobe/чёрные кадры/аудио; visual diversity; права и provenance 100%; нет людей/лого; claim ledger покрывает цифры; AI disclosure; детерминизм; секреты не в артефактах | прогоняет все проверки, собирает отчёт, при fail возвращает на правку | **спот-чек финального кадра/звука и отчёта QA** перед публикацией |
| **publish (dry-run)** | `render_report`, `final_review`, `qa_report`, `proposal_packet`, `script` | `publish_log`, `publish/metadata.json`, exports package | `youtube_publish` (dry-run по умолчанию), `export_bundle` | `human_approved=true` на гейте; `mode=dry_run` пока `YOUTUBE_UPLOAD_ENABLED` не true; метаданные/главы/превью; AI disclosure; проверка политики канала/faceless; секреты не в файлах | готовит название/описание/главы/теги/превью-концепт, пишет `publish_log`, ничего не загружает без флагов | **единственный, кто одобряет публикацию**; решает, включать ли реальную загрузку и когда |

### Пояснения к ключевым гейтам

- **Claim ledger.** `projects/<id>/artifacts/evidence_ledger.json`, схема `schemas/artifacts/claim_record.schema.json`. `financial`/`causal` claim’ы о реальной компании требуют источник; текущий `lib/evidence_ledger.py` умеет `script_approval_blocked()`, но целевой гейт v2 дополнительно требует: 2 независимых источника для спорных/обвинительных утверждений, статус `disputed`, право на ответ для обвинений (см. [`proposed-changes.md`](../research/proposed-changes.md) §6).
- **Editorial thesis / `hook_15s`.** `lib/editorial_gates.py` проверяет `central_question` и `hook_15s`; `lib/editorial_thesis_gate.py` проверяет 9 редакционных полей. В v2 оба обязаны блокировать `proposal`-чекпоинт. `source_claim_id` хука должен существовать в ledger/research_brief.
- **Safety.** `lib/footage_safety.py` fail-closed: позитивные флаги людей/лого/водяных знаков/чужого текста или отсутствие attestation `safety_review` → `FOOTAGE_SAFETY_BLOCKED`/`UNVERIFIED`; заблокированный файл удаляется, тихая замена другим кандидатом запрещена. Люди/логотипы запрещены правилами ниши; для NASA/ESA учитывать их отдельные ограничения ([`source-material-guide.md`](../research/source-material-guide.md) §2).
- **Visual diversity.** `lib/visual_diversity.py` и `scripts/visual_diversity_check.py`: для >90 c минимум 4 типа из `{diagram, abstract_2d, kinetic_type, comparison, archival}`, доля каждого ≤40%, ≤2 одинаковых перехода подряд, ≤8 c без смены фокуса. Политика v2 ужесточает фокус до ≤6 c и B-roll до 2.5–6.0 c через `editorial_gate.validate_scene_plan`.
- **AI disclosure.** Любая сцена `generated_ai` требует `metadata.ai_disclosure` и записи в `decision_log`; для публикации — соответствующая пометка по правилам YouTube ([`youtube-growth-policy.md`](../research/youtube-growth-policy.md) §6).

---

## 5. Модель сцены

### 5.1 Четыре типа визуала + архивные вставки

| Тип | Что это | Основной инструмент | Типовой хронометраж | Ограничения |
|---|---|---|---|---|
| `diagram` | График, схема, причинная цепочка, таймлайн по реальным данным | HyperFrames HTML/SVG/GSAP, `diagram_gen`, `math_animate` (15–30 c вставки) | 3–6 c на смысловой блок; длинная сцена дробится сменой фокуса | Цифры только из ledger; пересобирать график из данных, не копировать чужой дизайн; on-screen credit |
| `abstract_2d` | Абстрактная 2D-сцена/метафора (пустеющий офис, поток капитала) | HyperFrames + GSAP/SVG, Open Doodles/Line MD из allowlist | 3–6 c; движение сдержанное | Без реалистичных людей и логотипов; не декоративная «заливка» — у сцены есть `information_role`/`narrative_role` |
| `kinetic_type` | Кинетическая типографика: ключевая цифра/цитата/термин | HyperFrames `text_card`-логика / GSAP SplitText (по allowlist) | Ключевой факт 1.5–3 c крупно; обычный титр 3.5–4 c | Текст не дублирует слово в слово VO; контраст ≥4.5:1; без вспышек >3/с |
| `comparison` | «До/после», две колонки, дельта показателей | HyperFrames + SVG/Flip/shared element | 3–6 c | Обе стороны подписаны источником; не упрощать до ложной дихотомии |
| `archival` (вставка) | Нейтральные сток/архивные кадры без узнаваемых людей/логотипов | `image_selector`/`video_selector`, FFmpeg Ken Burns для стиллов, HyperFrames для слоёв | **2.5–6.0 c** на сегмент; средний план ~4 c (ориентир [`documentary-craft.md`](../research/documentary-craft.md) §3) | Не единственный тип визуала; safety-gate обязателен; лицензия и provenance; не >40% хронометража |

Правила ритма (сводка, детали и источники — в исследованиях):

- Для видео >90 c: ≥4 разных типа подачи, ни один не >40%.
- Сцена короче 1.0 c запрещена, кроме явно обоснованного `dramatic_flashes`.
- B-roll/архив: 2.5–6.0 c; смена визуального фокуса не реже чем каждые 6 c (старый гейт допускал 8 c; целевой — 6 c).
- Не более 2 одинаковых переходов подряд; переходы сдержанные (fade/slide/wipe/cut/dissolve), длительность ~0.5 c.
- Средняя длина плана ~4 c — ориентир, а не догма; важнее перемена темпа на пике/раскрытии и паузы (после ключевой цифры 0.4–0.8 c, перед сменой акта 0.6–1.0 c).
- Первые 15 c: 0–5 c — конкретный факт/кадр/противоречие; 5–15 c — ставка и главный вопрос; без логотипа, приветствия, «в этом видео», без спойлера развязки. К 30 c главный вопрос сформулирован, обещание упаковки оплачено.
- Русская озвучка: стартовая вилка 130–160 слов/мин (калибровать по фактическому аудио; подробнее — [`documentary-craft.md`](../research/documentary-craft.md) §3 и [`proposed-changes.md`](../research/proposed-changes.md) §3).
- Ken Burns: медленный zoom 1.05–1.25× и/или pan, `fps=30`, явный `s=1920x1080`, предварительный апскейл 3–4× против целочисленного дрожания `zoompan`; соседние планы не повторяют одно движение; не единственный визуальный приём.

---

## 6. Схема данных `projects/<id>/`

Целевая раскладка (совместима с текущим `init_project` и добавляет реестры прав/QA):

```text
projects/<project-id>/
├── project.json                         # marker проекта (существует)
├── checkpoint_<stage>.json              # состояние стадий (существует)
├── history/                             # архив вытесненных чекпоинтов (существует)
├── artifacts/
│   ├── research_brief.json              # research
│   ├── proposal_packet.json             # proposal
│   ├── decision_log.json                # все решения, включая runtime/TTS/GPU
│   ├── script.json                      # script
│   ├── evidence_ledger.json             # claim ledger (источники, статусы)
│   ├── scene_plan.json                  # scene_plan + visual_modes/beats/focus
│   ├── asset_manifest.json              # assets + provenance
│   ├── rights_registry.json             # [цель] отдельный реестр прав
│   ├── edit_decisions.json              # edit
│   ├── render_report.json               # compose
│   ├── final_review.json                # compose self-review
│   ├── qa_report.json                   # [цель] отчёт QA-стадии
│   ├── publish_log.json                 # publish
│   └── .footage_dedup_registry.json     # реестр хешей/dHash (существует)
├── assets/
│   ├── images/                          # сток/стиллы/2D-экспорт
│   ├── video/                           # сток/архив/клипы
│   ├── audio/                           # озвучка и финальный микс
│   ├── music/                           # музыка
│   ├── fonts/                           # OFL/Apache шрифты + лицензии
│   ├── svg/                             # allowlist/собственные SVG + notices
│   └── subtitles.srt                    # субтитры
├── publish/
│   └── metadata.json                    # dry-run метаданные
├── exports/<project-name>/              # export_bundle
└── renders/
    └── final.mp4                        # финальный ролик
```

`projects/` в `.gitignore`; секреты и токены не попадают ни в `projects/`, ни в артефакты, ни в коммиты — только окружение/`.env`.

### 6.1 Ledger источников (claims)

`artifacts/evidence_ledger.json` хранит `claims[]` по схеме `claim_record.schema.json`:

| Поле | Назначение |
|---|---|
| `claim_id` | стабильный id (`clm-...`), на него ссылаются сценарий, `hook_15s.source_claim_id`, on-screen credit |
| `claim`, `claim_type`, `event_date`, `source_date` | атомарное утверждение и его тип/даты |
| `source{url, source_type, publisher, page}` | первоисточник (для risky-claims обязателен) |
| `verification{status, confidence, limitations, reviewer}` | `unverified/verified/disputed/rejected` |
| `scene_id`, `narration_range`, `on_screen_credit` | привязка к сцене и титр |

Целевые расширения (пока не в схеме): `independent_sources[]` (минимум 2 для спорных), `dispute{...}`, `right_of_reply{...}`, `accessed_at`.

### 6.2 Реестр прав на ассеты

Каждый ассет в `asset_manifest` и/или `rights_registry.json` содержит:

| Поле | Зачем |
|---|---|
| `asset_id`, `path`, `sha256`, `scene_ids` | идентификация, дедупликация, привязка к сценам |
| `source_kind` (`stock/archive/generated_2d/generated_ai/tts/music/font/svg`) | режим происхождения; `generated_ai` отдельно и только с disclosure |
| `source_url`, `author`, `publisher` | точная страница/автор для проверки и атрибуции |
| `license_name`, `license_url`, `legal_basis` | `public_domain` / `cc_license` / `stock_license` / `press_license` / `fair_use` / `permission` / `own_work` |
| `retrieved_at`, `modifications`, `attribution_text` | дата скачивания, изменения (кроп/цвет/блюр), готовая строка кредита |
| `contains_identifiable_people`, `contains_logos_or_trademarks`, `contains_watermark_or_foreign_text` | обязательные флаги; для corporate-falls все `false` (или ассет отклонён) |
| `safety_review{reviewed_by, reviewed_at, method, ...}` | fail-closed attestation для стока/архива |
| `reviewed_by`, `reviewed_at`, `notes` | кто/когда проверил и исключения |

Для генеративных ассетов (если разрешены): `provider`, `model`, `prompt`, `seed`, `cost_usd`, `ai_disclosure=true`. Для TTS: `provider`, `voice`, `rate/pitch`, `script_section_id`. Для SVG/шрифтов: `source`, `license`, `notice_required`, сохранённый текст notice.

Правила: лицензия не отменяет права на изображение людей и товарные знаки; кредит не заменяет лицензию; fair use — только осознанное исключение с обоснованием по 4 факторам; неизвестный статус = fail. Подробности — [`source-material-guide.md`](../research/source-material-guide.md).

---

## 7. Политика GPU-генерации и «никаких тихих подмен»

**Базовая конфигурация GPU = off.** Kaggle/FLUX/LTX/облачные видео- и image-модели не являются обязательной зависимостью. Если сцена не реализуема без генерации, это явно указывается в `scene_plan` (`visual_mode: generated_ai`) и proposal.

Условия включения GPU/платной генерации:

1. Явное решение человека на `proposal`: инструмент, провайдер, модель, объём (sample/batch), оценка стоимости; запись в `decision_log` (`category: "generation_policy"`).
2. В `proposal_packet` есть itemized cost estimate и альтернативный путь без GPU.
3. В `scene_plan` у сцен стоит `generated_ai` и `metadata.ai_disclosure`.
4. В `assets` — отдельный бюджет-резерв, provenance (`provider/model/prompt/seed`), проверка на людей/логотипы/фейковые «документальные» события.
5. Никакой генерации реальных людей, логотипов, фейковых новостных/судебных сцен.

| Ситуация | Запрещено | Что делать |
|---|---|---|
| HyperFrames недоступен/падает | Тихо рендерить в Remotion или FFmpeg | Остановиться, показать блокер, предложить варианты; смена рантайма только после approval + новая запись `render_runtime_selection` |
| Сток не прошёл safety/relevance | Автоматически заменить на непроверенный клип или тихо включить AI | Сообщить; предложить другой чистый кандидат или одобренную 2D/text-замену |
| `edge-tts` недоступен | Сменить голос/провайдера TTS молча (или подменить голос) | Блокер; альтернативы (Piper/запись/другой TTS) только по approval с записью `voice_selection` |
| GPU-очередь/квота недоступна | Тихо подменить `generated_ai` на сток/2D или наоборот | Если утверждённый путь заблокирован — стоп и согласование fallback; по умолчанию фабрика и так работает без GPU |
| Нет лицензии Remotion | Использовать Remotion в компании >3 человек | Только HyperFrames/FFmpeg или оплаченная лицензия; зафиксировать лицензию в provenance |
| Заблокированный факт/спорный claim | «Смягчить» тип claim, чтобы обойти гейт | Исправить источник или убрать утверждение; спорное подать как спорное с ответом стороны |
| Публикация | Автозагрузка при `mode=dry_run` или без approval | Dry-run; реальная загрузка только при явных флагах, approval и секретах в окружении |

---

## 8. Риски

| Риск | Вероятность/эффект | Раннее обнаружение | Митигация / гейт |
|---|---|---|---|
| Нарушение прав (лицензия, люди, логотипы, товарные знаки) | средняя / высокий | `assets`, `QA` | Safety-gate fail-closed, права/credits, запрет людей/лого в нише, ручная проверка контакт-листа |
| Фактическая ошибка / неподтверждённое обвинение | средняя / высокий | `research`, `script`, `QA` | Claim ledger, ≥2 источника для спорного, `disputed`, право на ответ, on-screen credit; фактчек-гейт |
| Тихий своп runtime/провайдера/модели | низкая / высокий | `proposal`, `compose`, `QA` | `render_runtime` и `composition_mode` фиксируются в proposal и сверяются в `final_review`; `decision_log` append-only |
| «AI-слоп» и однообразие (шаблонные карточки/переходы) | высокая / средний | `scene_plan`, `compose`, `QA` | Visual diversity ≥4 типов/≤40%, distinctness-ревью, анти-слоп-чек-лист, atelier для corporate-falls, лимит 6 c без смены фокуса |
| Ошибки текста/чисел в AI-графике | средняя / высокий | `assets`, `QA` | Текст/цифры — только нативно HTML/SVG; `generated_ai` не для точного текста |
| Зависимость от Node 22/Chromium/FFmpeg | средняя / средний | preflight/`doctor` | Проверка doctor до рендера; запиненная версия; fallback только по approval; не считать HyperFrames вечной гарантией |
| Лицензия Remotion при росте команды | средняя / средний | `proposal` | Проверять размер команды на дату; Free ≤3 чел.; бюджет $25/мес/место или $100/мес min (проверено 2026-12-19) |
| FFmpeg GPL-загрязнение сборки | низкая / средний | сборка/CI | Стандартная LGPL-сборка без `--enable-gpl`/`--enable-nonfree` (проверено 2026-12-19) |
| Недоступность `edge-tts` / смена внешнего endpoint | средняя / средний | `assets` | Проверка на пилоте; заранее одобренный резерв (Piper/запись); не менять голос молча |
| Изменение лицензий стоков/архивов со временем | средняя / средний | `assets`, аудит | Фиксировать `retrieved_at`, URL, скриншот/условия; перепроверять перед выпуском |
| Секреты в артефактах/логах/коммитах | низкая / высокий | перед push/QA | Секреты только в env; secret scan диффа перед каждым push; `.env` не коммитить |
| Разрастание стоимости при включённой GPU-генерации | средняя / средний | `proposal`, `assets` | GPU off по умолчанию; itemized смета и бюджет-резерв; sample→batch только с approval |
| Конфликт при `git pull --rebase` | низкая / низкий | старт сессии | Не force push; конфликт → `docs/BLOCKERS.md` и остановка |

### Ориентиры по ценам (с датой проверки)

- HyperFrames: Apache 2.0, локальный рендер бесплатен без аккаунта; облачные/HeyGen-функции тарифицируются отдельно — [FAQ](https://hyperframes.heygen.com/faq), проверено **2026-12-19**.
- Remotion: Free ≤3 чел.; `$0.01/рендер` (минимум `$100/мес`) и/или `$25/мес/место`; Enterprise от `$500/мес` — [Pricing](https://www.remotion.dev/docs/license/pricing), проверено **2026-12-19**.
- FFmpeg: LGPL-2.1+ (GPL-части опциональны, не включать для стандартного пути) — [Legal](https://www.ffmpeg.org/legal.html), проверено **2026-12-19**.
- Veo (только как сравнение для опциональной GPU-генерации): по [`non-ai-2d-video-methods.md`](../research/non-ai-2d-video-methods.md) со ссылкой на [Vertex AI Pricing](https://cloud.google.com/vertex-ai/generative-ai/pricing), проверено **2026-12-18**: Veo 3.1 `$0.20/с` (видео) / `$0.40/с` (с аудио), Fast `$0.10/с` / `$0.15/с`; 180 c ≈ $18–$72 за проход, 2–5 ретраев ≈ $36–$360+. Цены меняются — перепроверять перед любым платным запуском.
- Сток/архивы: Pexels/Pixabay/Coverr бесплатны с ограничениями; Wikimedia/LOC/NARA/Internet Archive — по лицензии каждого файла; NASA/ESA — особые ограничения ([`source-material-guide.md`](../research/source-material-guide.md), проверено **2026-12-18**).

---

## 9. Оценка времени и стоимости на выпуск

Допущения: 2–3-минутный ролик (180 c, 1920×1080, 30 fps), ru-озвучка `edge-tts`, локальный рендер на CPU (Codespaces/4 vCPU), сток/архив и SVG без платных API, сценарий/фактчек считаются в рамках этапов. Это **редакционная оценка для пилота**, а не измерение конкретного прогона; базовые цифры — из [`non-ai-2d-video-methods.md`](../research/non-ai-2d-video-methods.md) §4.3.

| Этап | Первый выпуск (с дизайн-системой) | Повторяемый выпуск | Деньги |
|---|---:|---:|---|
| research + claim ledger | 1.5–3 ч | 1–2 ч | $0 |
| proposal + выбор концепции/рантайма | 0.5–1.5 ч | 0.5–1 ч | $0 |
| script + фактчек/паузы | 1–2.5 ч | 1–2 ч | $0 |
| scene_plan + visual beats | 1–2 ч | 0.5–1.5 ч | $0 |
| assets: сток/архив, права, safety, SVG/графика, озвучка | 3–6 ч | 1.5–3.5 ч | $0 лицензий/API (локальный compute) |
| edit + HyperFrames-анимация/sound | 6–12 ч | 1.5–4 ч | $0 |
| compose/render | 2–10 мин | 2–10 мин | $0 |
| QA + правки | 1–2 ч | 0.5–1 ч | $0 |
| packaging/publish dry-run | 0.5–1 ч | 0.3–0.5 ч | $0 |
| **Итого** | **~16–30 ч** (включая дизайн-инвестицию) | **~6–14 ч** | **$0** при основном стеке; лицензия Remotion/GPU/платные API — только если явно включены |

Примеры дополнительных опций (не основа): Manim-вставка 2–6 ч; p5-вставка 3–8 ч; генеративный путь — переменные $ по прайсу провайдера + ретраи (см. ориентиры выше); Remotion для компании >3 человек — `$25/мес/место` или `$100/мес` минимум.

После пилота заменить оценки фактическими таймингами по стадиям и стоимостью compute — это отдельная задача, не часть данной документации.

---

## 10. Чего не хватает в коде (список пробелов, без реализации)

Проверено по текущему дереву `origin/main` (2026-12-19). Ничего из перечисленного здесь не менялось.

1. **Отдельная стадия QA и артефакт `qa_report`.** В `pipeline_defs/corporate-falls.yaml` нет стадии `qa`; проверки зашиты в `compose`/`final_review`. `scripts/qa_check.py` не проверяет права/лицензии, safety-gate манифеста и claim ledger. Нет JSON-схемы `qa_report`.
2. **Реестр прав и полнота provenance.** `asset_manifest.schema.json` имеет только `provider/license/original_url`; нет обязательных `source_url`, `author`, `license_url`, `retrieved_at`, `attribution_text`, `legal_basis`, `modifications`, `reviewed_by/at`, `sha256`. Нет `scripts/asset_rights_check.py`, нет отдельного `rights_registry.json` и его схемы; `qa_check.py` проверяет лишь наличие `provider/model/source_tool`.
3. **Фактчек-гейт v2.** `schemas/artifacts/claim_record.schema.json` не содержит `independent_sources`, `dispute`, `right_of_reply`, `accessed_at`; нет `scripts/factcheck_gate.py`; проверка ledger остаётся инструкцией/ревьюером, а не блокирующим вызовом на `script`/`assets`. `hook_15s.source_claim_id` не сверяется с `evidence_ledger.json`/`research_brief`.
4. **Editorial thesis gate не подключён как блокер.** `lib/editorial_thesis_gate.py` существует и покрыт тестами, но не вызывается из `tools/analysis/editorial_gate.py`, скиллов или `lib/checkpoint.py`; 9 редакционных полей не проверяются автоматически в `proposal`-гейте. `hook_15s` живёт в свободном `metadata`, а не в схеме `proposal_packet`.
5. **Ken Burns-пайплайн FFmpeg.** Нет стандартизированных пресетов `zoompan`/`xfade` (апскейл 3–4×, `fps=30`, `s=1920x1080`, набор push-in/pull-out/pan/drift, защита от дрожания); в `tools/`, `lib/`, `scripts/` нет реализации Ken Burns. Есть только поле `edit_decisions.cuts[].transform.animation` и общий `video_compose`.
6. **Явный TTS-лок и `edge-tts` в пайплайне.** `tools/audio/edge_tts.py` есть, стиль corporate-falls указывает голоса `edge_tts`, но манифест требует общий `tts_selector`; нет гейта «голос/провайдер канала зафиксирован, смена только по approval», нет проверки доступности `edge-tts` на preflight corporate-falls и явного fallback-порядка.
7. **Ритм/темп и анти-слоп-линтер.** Нет `scripts/script_pacing_check.py` (WPM/паузы по фактическому аудио), `scripts/editorial_slop_check.py` (штампы, одинаковые открытия между выпусками), causal beat sheet-валидатора, проверки средней длины плана и вспышек <1 c (частично закрыто `MIN_FLASH_SECONDS` в `editorial_gates`, но не в `qa_check`).
8. **Упаковка и policy-гейты YouTube.** Нет артефакта `packaging_pack` и схемы, нет правил заголовков/превью 1280×720/мобильной читаемости, нет `editorial disclosure`/YPP/faceless policy-гейта в коде; `metadata.ai_disclosure` проверяется только для сцен `generated_ai` в `scene_plan`, но не переносится автоматически в `publish`.
9. **Проверка safety в QA и локальные детекторы.** `lib/footage_safety.py` опирается на лексические правила и ручную attestation (локальные детекторы возвращают `None`, если не установлены OpenCV/модели); `qa_check.py` не вызывает `validate_asset_manifest_policy` повторно для финального манифеста. Нет ранжированного stock-поиска preview→top-k и VLM-relevance (это требует провайдера/платного API).
10. **Секрет-скан перед push.** В репозитории нет автоматического скрипта secret scan (есть только ручная практика/`resume_check.sh`); в v2 нужен воспроизводимый локальный скан диффа перед каждым push.
11. **Очередь/фабричные гейты расходятся с манифестом.** `factory.yaml` задаёт `assets: auto`, `scene_plan: auto`, тогда как `corporate-falls.yaml` — `human_approval_default: true`; приоритет манифеста зафиксирован в `AGENT_GUIDE.md`, но единого места, где это валидируется, нет — легко получить путаницу при запуске `/factory-next`.
12. **Оценка времени/стоимости не измеряется автоматически.** `CostTracker` считает API-траты, но нет отчёта фактических таймингов по стадиям/рендеру для проверки оценки из §9 на пилоте.

---

## 11. Что дальше (вне рамок этой задачи)

Отдельные задачи после решения владельца: (1) подключить editorial thesis + claim hook-линк + фактчек-гейт; (2) вынести QA-стадию и `qa_report`; (3) добавить `rights_registry`/`asset_rights_check`; (4) реализовать Ken Burns-пресеты и TTS-лок; (5) закрыть packaging/AI-disclosure/YPP policy; (6) прогнать пилот без GPU и заменить оценки §9 фактическими замерами.
