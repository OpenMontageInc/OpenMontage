# Предложения по улучшению автоматического подбора визуала (без применения)

Дата: 2026-12-18. Основано на
[`footage-selection-automation.md`](footage-selection-automation.md).
Это **только предложения для отдельного `/goal`**: в рамках текущей задачи
код, `pipeline_defs/`, `skills/`, `styles/`, `schemas/` и `lib/` не менялись.

Контекст текущего состояния OpenMontage (прочитан, но не изменён):
- `tools/graphics/image_selector.py` и `tools/video/video_selector.py` — это
  роутеры провайдеров (генерация/сток), а не ранжировщики кандидатов;
- `tools/graphics/pexels_image.py` берёт первый результат поиска;
- `tools/video/stock_sources/*` и `corpus_builder.py` + `clip_search.py`
  умеют CLIP visual+tag ranking, `exclude_ids`, motion filter и MMR
  `diversify`, но это пока отдельная ветка для `documentary-montage`, а
  `corporate-falls`/explainer работает через `image_selector`/`video_selector`;
- `skills/pipelines/explainer/asset-director.md` описывает генерацию и
  промпты, но не содержит единого протокола stock-поиска, ранжирования,
  дедупликации, safety-проверки и provenance-квитанций.

## 1. Ввести script-aware «visual beat» и мульти-запросы на уровне сцены

**Что предлагается сделать в следующем `/goal`:**
- В `scene_plan` (и в `skills/pipelines/explainer/scene-director.md`) для
  каждой сцены/бита добавить поля:
  `visual_beat.subject`, `action`, `setting`, `must_show`, `must_avoid`,
  `query_variants[]` (2–4 запроса), `negative_query`, `locale`
  (если сцена географически привязана), `script_line_ids[]`.
- В `skills/pipelines/explainer/asset-director.md` — перед вызовом
  `image_selector`/`video_selector` или `direct_clip_search` строить запросы
  из `visual_beat`, а не из общего `prompt` сцены; при пустом/слабом результате
  пробовать `query_variants` по очереди, а не первый запрос.
- Не менять схему ядра без отдельного решения: на первом этапе можно хранить
  поля в `metadata` сцены и валидировать отдельным скриптом.

**Обоснование.** Зрелые пайплайны извлекают запросы из сценария на уровне
абзаца/сцены и сохраняют порядок повествования: MoneyPrinterTurbo генерирует
термины в порядке сценария и скачивает кандидатов round-robin
([task.py](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/task.py),
[material.py](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/material.py));
alpvatansever8 строит запросы по каждому абзацу, принудительно добавляет
локацию и отбрасывает чужие страны
([README](https://github.com/alpvatansever8/automated-video-pipeline));
VidNext оценивает кандидатов против описания сцены, произносимой строки и темы
видео ([docs](https://docs.vidnext.ai/docs/creating-videos/clips-and-sources));
Pictory предлагает ключевые слова по тексту сцены
([KB](https://kb.pictory.ai/en/articles/10627052-how-to-search-stock-visuals-and-add-them-to-the-video));
Kapwing анализирует транскрипт и привязывает B-roll к моментам
([страница](https://www.kapwing.com/ai/b-roll-generator)).
Сейчас `image_selector`/`video_selector` получают один `prompt`, а stock-адаптер
Pexels Image берёт первый результат — этого мало для точного попадания в смысл
строки.

**Проверка после внедрения:** фикстура из 10 сцен; для каждой есть
`query_variants` и `must_avoid`; сцена без `visual_beat` не проходит проверку
`scene_plan`; для русскоязычного сценария запросы не остаются только на
английском, если провайдер поддерживает язык (см. `lang` в Pixabay API).

## 2. Добавить единый слой ранжированного stock-поиска (preview → rank → top-k)

**Что предлагается сделать:**
- Ввести отдельный скрипт/скилл (например,
  `scripts/footage_rank.py` или новый инструмент `visual_search`) **вне ядра**:
  он принимает `visual_beat`, `providers[]`, `filters` и возвращает
  пронумерованных кандидатов с оценками и превью.
- Поток: поиск по нескольким провайдерам (Pexels/Pixabay/Coverr/архивы) →
  нормализация в общий `Candidate`-формат (уже есть протокол
  `tools/video/stock_sources/base.py`) → дешёвый отбор по метаданным
  (ориентация, разрешение, длительность, лицензия) → эмбеддинг/скоринг
  превью-кадров → top-2…3 кандидата на сцену → скачивание только финалистов.
- Для семантического скоринга переиспользовать существующие
  `corpus_builder` + `clip_search` (fused `(1-w)*visual + w*tag`, CLIP) или
  лёгкий вариант CLIP по thumbnail-кадрам; предусмотреть `exclude_ids`,
  `motion_min`, `top_k`, `score_threshold`, `tag_weight`.
- `image_selector`/`video_selector` не переписывать в рамках первого шага:
  добавить в `asset-director` явный выбор — «stock через ranked search» либо
  «генерация через selector»; затем, отдельным решением, подключить ранжирование
  к `video_selector`/`pexels_image` вместо первого результата.

**Обоснование.** Двухступенчатый отбор «сначала preview frames, потом
скачивание/оценка видео» использует VidNext
([docs](https://docs.vidnext.ai/docs/creating-videos/clips-and-sources));
InVideo даёт агенту low-res preview и бесплатный просмотр кадров, а списывает
кредит только при `add_media`
([docs](https://help.invideo.io/account/commercial-use.md));
Pictory возвращает preview URL и метаданные, а водяные знаки в preview
исчезают только в финале
([API docs](https://docs.pictory.ai/api-reference/media-management/search-media),
[KB](https://kb.pictory.ai/en/articles/8468941-why-are-there-stock-library-watermarks-or-audio-issues-in-the-preview)).
`clip-retrieval` показывает промышленный паттерн embed → index → query
([README](https://github.com/rom1504/clip-retrieval)); CLIP и CLIP4Clip дают
основу для text-image/video similarity
([CLIP](https://arxiv.org/abs/2103.00020),
[CLIP4Clip](https://arxiv.org/abs/2104.08860)). Локальный
`clip_search.rank_for_slot` уже умеет fused ranking и `diversify`
(`tools/video/clip_search.py`), но не подключён к stock-поиску explainer-ниши.

**Проверка:** на фикстуре из 20 сцен `top-1` не выбирается «слепо»: в отчёте
есть `score`, `query_used`, `provider`, `preview_path`, `reject_reason`;
сцена без кандидата выше порога уходит в fallback-режим (см. п. 7), а не
получает случайный клип.

## 3. Ввести двухступенчатый relevance/safety-gate с VLM и негативными правилами

**Что предлагается сделать:**
- После дешёвого top-k (п. 2) для 2–3 финалистов извлечь 3 кадра
  (start/middle/end) и прогнать:
  1) CLIP/эмбеддинг-близость к `visual_beat`;
  2) локальную VLM-проверку (например, Ollama moondream или иной доступный
     локальный vision-провайдер) с JSON-вердиктом «совпадает/не совпадает +
     причина» и порогом confidence (например, 6/10 — как в
     `itsPremkumar`);
  3) проверку негативных условий `must_avoid` (другая страна/бренд/предмет)
     и, при необходимости, OCR/лого/people-фильтр (см. п. 5).
- При отказе: записать `reject_reason`, перейти к следующему кандидату, при
  исчерпании — перегенерировать 1–2 запроса (`query_variants`) и повторить,
  затем fallback (п. 7). Максимум попыток — настраиваемый лимит.
- Для длинных архивных клипов добавить извлечение лучшего фрагмента
  (moment retrieval): искать не «весь ролик», а сегмент 3–6 с; на первом шаге
  можно резать по эмбеддингам кадров/субтитрам, в перспективе — Moment-DETR
  или сегментные эмбеддинги.

**Обоснование.** itsPremkumar после скачивания проверяет кадр локальной
VLM/ Gemini Vision, отклоняет совпадения ниже 6/10, удаляет файл и переходит к
следующему источнику
([README](https://github.com/itsPremkumar/Automated-Video-Generator)).
VidNext требует, чтобы кадр показывал именно то, о чём строка, а не «объект
того же класса» (футбольный мяч vs теннисный, другая картина, цветник vs
стрижка газона), и иначе идёт к следующему источнику
([docs](https://docs.vidnext.ai/docs/creating-videos/clips-and-sources)).
alpvatansever8 использует AI relevance scoring и geo-фильтр
([README](https://github.com/alpvatansever8/automated-video-pipeline));
MoneyPrinterTurbo опционально переранжирует термины через TwelveLabs Marengo и
делает QA клипа через Pegasus
([twelvelabs.py](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/twelvelabs.py)).
QVHighlights/Moment-DETR формализует поиск нужного момента в длинном видео по
текстовому запросу
([arXiv:2107.09609](https://arxiv.org/abs/2107.09609)).
Пороговое значение и модель должны калиброваться на собственной фикстуре
(п. 8), а не задаваться «на веру».

**Проверка:** на 30 размеченных сценах считать `precision@1`, долю
ложноположительных «нерелевантных» сцен и число ручных переопределений;
отказ VLM обязан содержать причину; повторный прогон с тем же seed/входом даёт
тот же результат.

## 4. Ввести многоуровневую дедупликацию и diversity-контроль

**Что предлагается сделать:**
- Добавить в пайплайн отдельный модуль (например,
  `scripts/footage_dedup_check.py`, не трогая `lib/`), который проверяет:
  1) `clip_id`/`source_id`/canonical URL;
  2) SHA-256 скачанного файла;
  3) перцептивные хэши (3 кадра dHash/pHash + Hamming-порог; для видео —
     видеохэш/покадровые хэши);
  4) похожесть превью-эмбеддингов/CLIP на уже выбранные сцены (near-duplicate
     даже при разных source_id у разных провайдеров);
  5) MMR/`diversify` на этапе выбора набора клипов.
- Ввести **две разные политики**:
  - внутри одного видео — 0 повторов клипа/визуального дубля, если сцена не
    является осознанным возвратом;
  - между выпусками — лимит/окно свежести (например, не повторять один и тот
    же клип N последних роликов) и отдельный allowlist для собственной
    библиотеки/архива.
- Добавить в `asset_manifest` поля `dedup_fingerprint`, `dedup_group`,
  `reused_from`, `source_reuse_count`, `reject_reason`; хранить историю
  использованных клипов на уровне канала/проекта.

**Обоснование.** Rights-First Footage Collector делает SHA-256 + 3-frame dHash
с Hamming-порогом и catalog-first поиск
([README](https://github.com/Rebelzxr/rights-first-footage-collector));
alpvatansever8 — URL + file hash
([README](https://github.com/alpvatansever8/automated-video-pipeline));
FootageFlow группирует дубли по source ID/URL, метаданным и thumbnail
fingerprints, не скачивая полные файлы
([README](https://github.com/xcslys99/FootageFlow)).
`videohash` устойчив к resize/transcode/watermark/crop/letterbox и подходит для
near-duplicate video retrieval
([akamhy/videohash](https://github.com/akamhy/videohash));
`imagededup` реализует pHash/dHash/wHash/aHash и CNN-похожесть
([idealo/imagededup](https://github.com/idealo/imagededup)).
В ShortGPT уже есть простой `used_vids`, в MoneyPrinterTurbo — `picked_urls` и
`batch_materials_reused`
([pexels_api.py](https://github.com/RayVentura/ShortGPT/blob/stable/shortGPT/api_utils/pexels_api.py),
[material.py](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/material.py)),
а в локальном `clip_search` уже есть `exclude_ids` и `diversify`
(`tools/video/clip_search.py`). Важно не путать переиспользование библиотеки
между выпусками (`ai-shorts-generator` делает это намеренно по
`MATCH_THRESHOLD`) с запретом дублей внутри одного ролика
([README](https://github.com/AbdullahNaveed/ai-shorts-generator)).

**Проверка:** фикстуры: один и тот же клип из Pexels и перекодированный из
Pixabay → fail; два разных клипа с одной сцены → pass; одинаковый клип в двух
сценах одного видео → fail; повтор в соседних выпусках → предупреждение/фейл
по политике; отчёт содержит группы дублей и причины.

## 5. Ввести обязательный pre-download/post-download safety-фильтр людей, лого и водяных знаков

**Что предлагается сделать:**
- Новый локальный скрипт/скилл проверки кадров (например,
  `scripts/frame_safety_check.py`):
  - **people/faces:** детектор person (Ultralytics YOLO или аналогичный
    локальный) + face/person detector; для корпоративной ниши — жёсткий
    reject при любом обнаружении узнаваемого человека/лица/силуэта в фокусе;
  - **logo/watermark:** open-vocabulary детектор (YOLO-World с промптами
    `logo`, `brand mark`, `watermark`, `channel bug`, `text overlay`) и/или
    облачный logo recognition (Google Video Intelligence — только как
    опциональный путь, если политика разрешает extern API);
  - **text/OCR:** PaddleOCR/OCR по кадрам; отбраковывать читаемые названия
    брендов, чужие субтитры, водяные знаки, end-screen/credits-карточки;
  - **проверка на превью до скачивания:** 3–5 миниатюр/превью-кадров; после
    скачивания — 3–5 равномерных кадров; при сомнении — contact sheet и ручное
    подтверждение (`reviewed_by`, `reviewed_at`).
- В `styles/corporate-falls.yaml` и `asset-director` (в следующем `/goal`, не
  сейчас) закрепить политику: `contains_identifiable_people=false`,
  `contains_logos_or_trademarks=false`, `contains_watermark_or_foreign_text=false`;
  неизвестный статус = reject, а не «надеемся, что чисто».
- Логировать `safety_flags` и координаты/уверенность детекторов в
  `asset_manifest`/отчёте.

**Обоснование.** VidNext в Pro проверяет логотип другого канала, чужие
субтитры/водяной знак, preview-водяной знак стокового сайта и логотип
редактора; клип с меткой заменяется, а end screen/credits/logo card
отбрасывается
([docs](https://docs.vidnext.ai/docs/creating-videos/clips-and-sources)).
Pictory и InVideo явно разделяют preview-водяные знаки/stock mark и чистый
финальный экспорт
([Pictory KB](https://kb.pictory.ai/en/articles/8468941-why-are-there-stock-library-watermarks-or-audio-issues-in-the-preview),
[InVideo docs](https://help.invideo.io/account/commercial-use.md)).
Google Cloud Video Intelligence предоставляет logo/person/face/text/shot-change
детекцию
([features](https://docs.cloud.google.com/video-intelligence/docs/features)),
YOLO-World — open-vocabulary детекцию по текстовым промптам
([README](https://github.com/AILab-CVC/YOLO-World), лицензия GPLv3 — проверить
совместимость), PaddleOCR — открытый OCR
([README](https://github.com/PaddlePaddle/PaddleOCR)).
Rights-First делает 3 контрольных кадра и contact sheet с обязательным
`CANDIDATE_NEEDS_REVIEW`
([README](https://github.com/Rebelzxr/rights-first-footage-collector)).
Лицензии Pexels/Pixabay также ограничивают использование узнаваемых людей и
товарных знаков ([Pexels License](https://www.pexels.com/license/),
[Pixabay Content License](https://pixabay.com/service/license-summary/)).

**Проверка:** фикстуры с человеком в кадре, читаемым логотипом, водяным знаком,
текстом-титром и «чистым» кадром; все запрещённые классы → reject с причиной;
чистый → pass; отдельный тест на ложные срабатывания; ручной аудит 3 случайных
кадров из каждого принятого архивного/стокового файла.

## 6. Ввести provider-capability слой, квоты/кэш и provenance-квитанции

**Что предлагается сделать:**
- Расширить существующий протокол `tools/video/stock_sources/base.py` (или
  обёртку вокруг него, не ломая адаптеры) полями:
  `provider`, `provider_id`, `source_url`, `author`, `license_name`,
  `license_url`, `attribution_text`, `retrieved_at`, `preview_url`,
  `download_url`, `query_used`, `language`, `rights_status`
  (`known`/`unknown`), `provider_capabilities` (search/preview/download/
  license/pagination).
- Ввести кэш/учёт лимитов на провайдера: Pexels — 200 req/hour и 20k/month,
  заметная ссылка на Pexels; Pixabay — 100 req/60 сек, обязательное кэширование
  ответов 24 часа и лимит 500 результатов на запрос; Storyblocks — HMAC,
  `user_id`/`project_id`, endpoint-лимиты; Shutterstock — OAuth/Basic и
  rate-limit headers; Coverr — demo-атрибуция «Videos by Coverr»; Videvo сейчас
  редиректит на Magnific, поэтому адаптер должен проверять актуальный домен и
  условия, а не считать старый API рабочим.
- Сохранять «квитанцию» по каждому ассету (как в Rights-First Footage
  Collector) и не скачивать платный/лимитированный контент без явного решения
  пользователя.

**Обоснование.** Официальные условия:
[Pexels API](https://www.pexels.com/api/documentation/) (200/hour, 20k/month,
атрибуция), [Pixabay API](https://pixabay.com/api/docs/) (100/60s, 24h cache,
500 max), [Coverr API](https://api.coverr.co/docs/),
[Storyblocks API](https://documentation.storyblocks.com/) (HMAC, user/project
IDs, endpoint limits), [Shutterstock API](https://api-reference.shutterstock.com/)
(OAuth/Basic, rate limits), [Videvo live redirect](https://www.videvo.net/) и
[Magnific Terms](https://www.magnific.com/legal/terms-of-use).
Rights-First хранит source/creator/license receipts, SHA/хэши, contact sheet и
не автоматически одобряет кандидатов
([README](https://github.com/Rebelzxr/rights-first-footage-collector));
FootageFlow ведёт матрицу возможностей провайдеров и `Rights / License unknown`
вместо угадывания ([README](https://github.com/xcslys99/FootageFlow)).
Локальный `StockSource` уже возвращает `Candidate` с `source_url`, `license`,
`creator`, `source_tags`
(`tools/video/stock_sources/base.py`), но `image_selector`/`video_selector`
не сохраняют единый provenance-пакет для каждого выбора.

**Проверка:** фикстура с Pexels-клипом без лицензии/source_url → fail; с
полной квитанцией → pass; тест кэша Pixabay (повторный запрос в течение 24 ч не
идёт в сеть); тест исчерпания квоты Pexels → падение в fallback без утечки
ключей в лог; проверка, что в манифест не попали API-ключи и временные URL.

## 7. Зафиксировать гибридную политику «реальный футаж / генерация / 2D» на уровне сцены

**Что предлагается сделать:**
- В `proposal`/`scene_plan` (следующим `/goal`, не сейчас) добавить
  обязательное поле `visual_mode` с перечислением:
  - `real_stock` — реальный клип/фото из стока/архива (только если прошёл
    права + safety + relevance);
  - `real_archive` — архивный/документальный кадр с атрибуцией;
  - `generated_2d` — собственная 2D/векторная графика, диаграмма, таймлайн,
    типографика (для `corporate-falls` — основной режим);
  - `generated_ai` — генеративное изображение/видео для метафор/абстракций или
    мест, где нет реального материала; с раскрытием AI, если контент
    реалистичный;
  - `text_card` — нативная типографика для цифр/цитат/дисклеймеров.
- Задать детерминированные правила выбора:
  1) если строка про верифицируемое реальное место/событие/объект и есть чистый
     лицензированный кадр → `real_stock`/`real_archive`;
  2) если сцена про цифры/данные/абстрактную метафору/структуру → `generated_2d`
     или `diagram`/`text_card` (для corporate-falls — приоритет 2D);
  3) если реального чистого кадра нет или он не проходит safety/relevance →
     fallback: другой клип/источник → собственная 2D-графика → при явном
     разрешении `generated_ai`; **не** генерировать выдуманное событие/лицо/
     логотип как «документальный факт»;
  4) `generated_ai` не использовать для реальных людей, логотипов и
     псевдодокументальных событий; для реалистичного AI-контента — раскрытие
     по правилам YouTube.
- В `styles/corporate-falls.yaml` и `asset-director` закрепить, что для
  corporate-falls дефолт — 2D/графика, а реальный сток/архив допускается
  только как нейтральный атмосферный/архивный кадр после safety-фильтра.

**Обоснование.** ai-shorts-generator делает match-then-generate: библиотека
клипов → генерация при промахе → добавление в библиотеку
([README](https://github.com/AbdullahNaveed/ai-shorts-generator)).
VidNext явно разделяет real clips, stock, search images, motion design и
generated images; сток — «верхний предел», а строка про конкретного человека/
событие/продукт получает реальный клип/фото; при отсутствии материала —
fallback по типам, а не пустой кадр
([docs](https://docs.vidnext.ai/docs/creating-videos/clips-and-sources)).
Kapwing формулирует «stock for speed, generation for precision» и выбирает
подход под момент ([страница](https://www.kapwing.com/ai/b-roll-generator)).
InVideo различает лицензии generated/stock и запрещает генерировать реальное
лицо/логотип без прав
([docs](https://help.invideo.io/account/commercial-use.md)).
YouTube требует раскрывать реалистичный AI-контент, меняющий реальные события/
места или создающий несуществующие реалистичные сцены, и применяет политику
inauthentic content
([YouTube GenAI disclosure](https://support.google.com/youtube/answer/14328491),
[monetization policies](https://support.google.com/youtube/answer/1311392)).
BBC требует человеческого надзора/прозрачности и запрещает AI/CGI-манипуляции,
искажающие смысл событий
([BBC AI guidance](https://www.bbc.co.uk/editorialguidelines/guidance/use-of-artificial-intelligence),
[BBC stills](https://www.bbc.co.uk/editorialguidelines/guidance/stills)).

**Проверка:** фикстуры сцен: «конкретный завод/город» без подходящего чистого
кадра → `generated_2d`/text card, а не случайный сток; «цифра выручки» →
диаграмма/графика; «конкретный человек» → абстрактный силуэт/подпись, не
портрет; реалистичный `generated_ai` сцена → пометка AI disclosure; каждая
сцена имеет `visual_mode`, обоснование и fallback-цепочку.

## 8. Добавить офлайн-бенчмарк и журнал решений для калибровки порогов

**Что предлагается сделать:**
- Создать небольшой воспроизводимый датасет (30–50 сцен из 3–5 сценариев
  corporate-falls): для каждой сцены — эталонный `visual_beat`, 5–10 кандидатов
  (реальные превью/клипы из Pexels/Pixabay/архивов/собственной библиотеки) и
  ручная метка `good / acceptable / bad / safety_reject`.
- Новый скрипт `scripts/footage_eval.py` (не ядро) прогоняет пайплайн
  `query → retrieve → rank → safety` и считает:
  `precision@1`, `precision@3`, `nDCG@k`, долю `safety` false negative,
  долю дублей, среднее число запросов/скачиваний на сцену, стоимость/время.
- Логировать по каждой сцене: `query_variants`, `provider`, `scores`,
  `reject_reason`, `selected_clip`, `visual_mode`, `fallback_used`.
  Пороги `score_threshold`, `tag_weight`, `MATCH_THRESHOLD`, `safety`
  confidence и Hamming-порог подбирать по этому датасету, а не «на глаз».
- Использовать `CLIP_benchmark` (упомянут в Related projects clip-retrieval)
  или собственные метрики для сравнения CLIP-моделей/эмбеддингов.

**Обоснование.** Зрелые пайплайны подчёркивают, что простое совпадение
ключевых слов/«объект той же категории» недостаточно: VidNext проверяет
конкретное соответствие строке и отбрасывает похожие-но-не-те кадры
([docs](https://docs.vidnext.ai/docs/creating-videos/clips-and-sources)),
itsPremkumar имеет настраиваемый порог 6/10 и удаляет низкоуверенные кадры
([README](https://github.com/itsPremkumar/Automated-Video-Generator)),
FootageFlow требует подтверждения всех обязательных концептов в Balanced-режиме
([README](https://github.com/xcslys99/FootageFlow)).
При этом метрики просмотров/кликов в исследовании AI-слопа не коррелировали с
качеством, и авторы прямо пишут, что слоп нельзя надёжно определить по
количественным метаданным без просмотра
([JMIR Med Educ, 2025](https://mededu.jmir.org/2025/1/e80084)).
`clip-retrieval` указывает `CLIP_benchmark` для оценки моделей
([README](https://github.com/rom1504/clip-retrieval)), а CLIP/CLIP4Clip
показывают, что качество text-video retrieval зависит от модели и данных
([CLIP](https://arxiv.org/abs/2103.00020),
[CLIP4Clip](https://arxiv.org/abs/2104.08860)).
Без собственного golden set нельзя понять, улучшил ли новый рангер точность
или просто стал чаще брать «красивые» клипы.

**Проверка:** `footage_eval.py --baseline` и `--candidate` печатают таблицу
метрик и diff; PR/изменение порогов не принимается без улучшения `precision@3`
или снижения safety false negative; артефакты прогона сохраняются в
`projects/<eval>/` и не коммитятся с медиа.

## Сводная таблица приоритетов

| # | Предложение | Основные будущие файлы (после отдельного `/goal`) | Проверяемость |
|---|---|---|---|
| 1 | `visual_beat` + мульти-запросы | `skills/pipelines/explainer/scene-director.md`, `asset-director.md`, метаданные scene_plan | валидатор/фикстура сцен |
| 2 | Ранжированный stock-поиск preview→top-k | `scripts/footage_rank.py` (новый), адаптеры `stock_sources` | отчёт кандидатов/score |
| 3 | Relevance/safety gate с VLM + moment retrieval | `scripts/footage_rank.py`/`frame_safety_check.py`, skill asset-director | golden set + reject reasons |
| 4 | Дедуп ID/URL/хэш/perceptual + MMR | `scripts/footage_dedup_check.py` (новый), asset_manifest | unit-фикстуры дублей |
| 5 | Safety-фильтр людей/лого/водяных знаков/текста | `scripts/frame_safety_check.py` (новый), `styles/corporate-falls.yaml` | фикстуры + ручной аудит |
| 6 | Provider-provenance, лимиты и кэш | `tools/video/stock_sources/base.py`/обёртка, схема/шаблон, skill | тесты квот/кэша/квитанций |
| 7 | Гибридная политика real/2D/generated | `scene_plan`/proposal skills, `styles/corporate-falls.yaml` | фикстуры visual_mode/disclosure |
| 8 | Офлайн-бенчмарк и журнал решений | `scripts/footage_eval.py` (новый), `tests/` фикстуры | метрики precision@k/nDCG/safety |

## Что НЕ делалось в этом `/goal`

- Не изменялись `tools/`, `pipeline_defs/`, `skills/`, `styles/`, `schemas/`,
  `lib/`, `scripts/` (только добавлены два новых файла в `docs/research/` и
  обновлён `docs/PROGRESS.md`).
- Не вызывались платные API, не тратились деньги, секреты не печатались и не
  коммитились.
- Реальный пайплайн `corporate-falls` не пересобирался — все пункты выше ждут
  отдельного `/goal` и решения человека.
