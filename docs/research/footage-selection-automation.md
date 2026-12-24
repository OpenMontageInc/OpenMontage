# Автоматический подбор B-roll: пайплайны, релевантность, дедупликация, safety-фильтры и API

Дата сбора: 2026-12-18. Все утверждения ниже опираются на реально открытые
источники (README/код GitHub-репозиториев, официальную документацию API и
сервисов, статьи, препринты). Коммерческие сервисы обычно не раскрывают
внутренние модели ранжирования — их поведение описано по официальным docs/help,
без домыслов. Платные API не вызывались, ключи не использовались.

Обозначения:
- **open-source** — код/README репозитория;
- **commercial docs** — официальная документация коммерческого продукта;
- **paper** — статья/препринт;
- **observation** — вывод из сравнения источников (помечен явно).

## 1. Как устроены автоматические видео-фабрики и AI-агенты (open-source)

### 1.1 MoneyPrinterTurbo

Репозиторий: [harry0703/MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo),
описание возможностей — [README-en.md](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/README-en.md).

- **Сценарий → поисковые термины → футаж.** Из темы/ключа LLM пишет сценарий,
  затем извлекает поисковые термины; при включённом `match_materials_to_script`
  термины генерируются в порядке сценария (8 терминов вместо 5), а кандидаты
  скачиваются round-robin по группам терминов, чтобы картинка не «убегала»
  вперёд текста ([`app/services/task.py`](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/task.py),
  [`app/services/material.py`](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/material.py)).
- **Семантическое переранжирование терминов.** Опциональный TwelveLabs Marengo:
  эмбеддинг темы видео и эмбеддинги терминов сравниваются по cosine, и наиболее
  близкие к теме термины идут первыми; при отключённом ключе функция no-op
  ([`app/services/twelvelabs.py`](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/twelvelabs.py)).
  Там же есть опциональная проверка клипа через Pegasus (video understanding)
  как QA-шаг.
- **Источники футажа.** Pexels (бесплатный API), Pixabay (бесплатный API),
  Coverr, Aigei Open Platform, а также локальные файлы и генеративные
  video-провайдеры (Metaso MiniMax H3, Seedance/Volcano Engine Ark, WaveSpeed,
  Infistar, Jalapeno, Modelflare, HiAPI и др.) — см. раздел «Footage and Images»
  в [README-en.md](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/README-en.md).
- **Фильтры кандидатов.** В адаптерах Pexels/Pixabay/Coverr проверяются
  минимальная длительность, ориентация/соотношение сторон, наличие подходящего
  rendition; выбирается наименьший файл, закрывающий целевое разрешение
  ([`app/providers/material/pexels.py`](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/providers/material/pexels.py),
  [`pixabay.py`](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/providers/material/pixabay.py),
  [`coverr.py`](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/providers/material/coverr.py)).
- **Повторы.** Внутри одного термина дедупликация по URL; между раундами
  используется `picked_urls`; при батче нескольких видео один и тот же исходник
  может переиспользоваться осознанно, и в отчёт пишется
  `batch_materials_reused` / `reused_sources` ([`task.py`](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/task.py),
  [`material.py`](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/material.py)).
- **Кэш.** Скачанный файл идентифицируется по URL (md5-хэш URL) и
  переиспользуется из кэша; для Pixabay в проекте также учитывается требование
  кэширования ответов API ([`material.py`](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/material.py),
  [Pixabay API docs](https://pixabay.com/api/docs/)).

### 1.2 ShortGPT

Репозиторий: [RayVentura/ShortGPT](https://github.com/RayVentura/ShortGPT).
README прямо указывает, что футаж и изображения подтягиваются из интернета с
использованием Pexels API ([README](https://github.com/RayVentura/ShortGPT/blob/stable/README.md)).

- **Таймированные image-запросы.** Редактирующий движок вызывает
  `gpt_editing.getImageQueryPairs`, чтобы получить пары «время/запрос» для
  вставки изображений по ходу озвучки
  ([`content_short_engine.py`](https://github.com/RayVentura/ShortGPT/blob/stable/shortGPT/engine/content_short_engine.py)).
- **Простой отбор видео.** `getBestVideo` ищет Pexels с `per_page=15`,
  фильтрует по 1920×1080 / 1080×1920 и точному соотношению 16:9, сортирует по
  близости длительности к 15 секундам, затем выбирает ссылку, которой нет в
  `used_vids` ([`pexels_api.py`](https://github.com/RayVentura/ShortGPT/blob/stable/shortGPT/api_utils/pexels_api.py)).
  Это наглядный «минимальный» baseline: ключевые слова + разрешение + длительность
  + список использованных URL, без семантического ранжирования.
- **Память/состояние.** В README заявлена персистентность переменных
  редактирования через TinyDB ([README](https://github.com/RayVentura/ShortGPT/blob/stable/README.md)).

### 1.3 Documentary-style automated-video-pipeline (alpvatansever8)

Репозиторий: [alpvatansever8/automated-video-pipeline](https://github.com/alpvatansever8/automated-video-pipeline).

- Скрипт делится на секции и абзацы; длительность распределяется по числу
  символов; для каждого абзаца LLM (локальный Ollama или Gemini) придумывает
  поисковые запросы по конкретным объектам текста и **принудительно добавляет
  локацию** в запрос.
- Цепочка fallback: Pexels video → Pixabay video → Wikimedia Commons →
  Pexels photos → Pixabay photos.
- Результаты **оцениваются моделью на релевантность**, а географический фильтр
  отбрасывает кандидатов, называющих другую страну.
- Дедупликация — по URL и хэшу файла; лицензии Wikimedia с NC/ND пропускаются;
  для каждого скачанного элемента пишется `attribution.txt`; если футажа не
  хватило, пайплайн сообщает о пробелах, а не подменяет молча.
  Источник: [README](https://github.com/alpvatansever8/automated-video-pipeline).

### 1.4 Rights-First Footage Collector

Репозиторий: [Rebelzxr/rights-first-footage-collector](https://github.com/Rebelzxr/rights-first-footage-collector).

- Сначала ищет в собственной лицензированной медиатеке (local catalog), затем
  идёт в официальные Pexels/Pixabay API только для незакрытых visual beats.
- Требует минимум 1920×1080 landscape и длительность ≥4 с; сохраняет
  source URL, creator, provider ID и лицензионные «квитанции».
- **Дедупликация:** SHA-256 файла + три покадровых perceptual dHash с
  настраиваемым Hamming-порогом.
- Для каждого кандидата делает 3 контрольных кадра (start/middle/end) и
  contact sheet; файл остаётся `CANDIDATE_NEEDS_REVIEW` — автоматического
  одобрения в продакшн нет.
- API-ответы Pixabay кэшируются приватно минимум на 24 часа; редиректы и
  домены проверяются до скачивания; в манифесты не попадают секреты/URL с
  токенами.
  Источник: [README](https://github.com/Rebelzxr/rights-first-footage-collector).

### 1.5 Automated-Video-Generator (itsPremkumar)

Репозиторий: [itsPremkumar/Automated-Video-Generator](https://github.com/itsPremkumar/Automated-Video-Generator).

- Источники без ключа: Openverse, Wikimedia Commons, Internet Archive; с
  ключами — Pexels и Pixabay для «higher relevance»; можно задавать
  `[Visual: ...]`-теги в сценарии для покадрового контроля.
- Заявлены beat-sync, CLIP semantic matching и storyboard-генерация.
- **Визуальная верификация:** после загрузки кадр/изображение отправляется в
  локальную VLM (Ollama `moondream`) или Gemini Vision с JSON-вердиктом;
  совпадения ниже порога 6/10 отклоняются, кэшируются как отказ, файл удаляется,
  и пайплайн переходит к следующему источнику.
- В MCP-сервере есть отдельные инструменты `search_free_video`,
  `download_free_video`, `agentic_verify_all`, `approve_asset`, `reject_asset`,
  `agentic_gate` — то есть предусмотрен человек/агент в контуре приёмки.
  Источники: [README](https://github.com/itsPremkumar/Automated-Video-Generator).

### 1.6 AI Shorts Generator (match-then-generate)

Репозиторий: [AbdullahNaveed/ai-shorts-generator](https://github.com/AbdullahNaveed/ai-shorts-generator).

- Два режима визуала: реальный сток Pexels/Pixabay и генерация (Flux image →
  Wan motion через fal.ai), плюс **переиспользуемая семантическая библиотека
  клипов** (`library/index.db`).
- Логика сцены: `match clip library` → при достаточно близком совпадении
  переиспользовать клип; при промахе сгенерировать и добавить в библиотеку.
  Порог матча настраивается через `MATCH_THRESHOLD`.
- В дашборде можно посмотреть, какой клип выбран для сцены, и заменить его;
  библиотека хранит эмбеддинги и статистику использования.
  Источник: [README](https://github.com/AbdullahNaveed/ai-shorts-generator).

### 1.7 NovaClip

Репозиторий: [samolubukun/NovaClip](https://github.com/samolubukun/NovaClip).

- Режим **Stock B-Roll**: поиск по ключевым словам в Pexels и Pixabay (Pinterest
  scraper как fallback), скачивание HD видео/фото и нарезка под сегменты
  озвучки.
- Режим **AI B-Roll**: Seedance генерирует по одному клипу на предложение;
  Pexels используется как fallback, чёрные кадры — как last resort.
- Nova Edit: индексирует загруженные материалы через транскрипт + vision-анализ
  репрезентативных кадров и строит footage index для агентного монтажа.
  Источник: [README](https://github.com/samolubukun/NovaClip).

### 1.8 FootageFlow (поиск и проверка дублей)

Репозиторий: [xcslys99/FootageFlow](https://github.com/xcslys99/FootageFlow).

- Мультипровайдерный поиск по 22 источникам (Pexels, Pixabay, Wikimedia,
  Internet Archive, NASA, ESA, LoC, NARA, Videvo, Coverr, Mixkit и др.) с
  изоляцией сбоев провайдеров и матрицей возможностей (у каждого провайдера
  свои search/preview/metadata/rights/pagination/download capabilities).
- **Compound-search relevance:** для составного запроса (например, «Xi'an
  food») сохраняются все обязательные части запроса; в Balanced-режиме каждый
  обязательный концепт должен подтверждаться метаданными провайдера, Broad —
  явный opt-in для «широкого» поиска.
- **Smart Duplicate Review:** сравнение канонических source ID/URL, согласованных
  метаданных и ограниченных отпечатков превью (без скачивания полного видео);
  группировка «вероятно один и тот же футаж» с сохранением лицензии каждого
  источника.
- Лицензия никогда не угадывается: при отсутствии данных — `Rights / License
  unknown`; рядом с каждым скачиванием сохраняются `.source.txt`/`.source.json`.
  Источник: [README](https://github.com/xcslys99/FootageFlow).

### 1.9 Внутренний векторный поиск: clip-retrieval и локальный OpenMontage

- **clip-retrieval** ([rom1504/clip-retrieval](https://github.com/rom1504/clip-retrieval)):
  набор утилит `clip inference` (быстрое вычисление CLIP-эмбеддингов),
  `clip index` (индексация), `clip filter`, `clip back`/`clip front` (сервис и
  UI запросов); README заявляет обработку 100M text+image эмбеддингов за ~20 ч
  на одной RTX 3080 и 1500 samples/s при inference. В Related projects указан
  `CLIP_benchmark` для оценки моделей.
- **Локальный OpenMontage (контекст для предложений):**
  [`tools/video/corpus_builder.py`](../../tools/video/corpus_builder.py) скачивает кандидатов из нескольких stock-адаптеров,
  извлекает N равномерных кадров, считает motion score и CLIP-эмбеддинги
  (визуальный канал + канал тегов `source_tags`), после чего
  [`tools/video/clip_search.py`](../../tools/video/clip_search.py) / [`lib/corpus.py`](../../lib/corpus.py) делают fused ranking
  `(1-w)*visual + w*tag`, поддерживают `exclude_ids`, `motion_min` и MMR
  `diversify`. [`tools/video/direct_clip_search.py`](../../tools/video/direct_clip_search.py) — быстрый путь без CLIP:
  скачать 1–3 кандидата на запрос и выбрать вручную по превью.
  [`tools/graphics/image_selector.py`](../../tools/graphics/image_selector.py) и [`tools/video/video_selector.py`](../../tools/video/video_selector.py) — это
  роутеры провайдеров (генерация vs stock), а не ранжировщики конкретных
  кандидатов; например, [`tools/graphics/pexels_image.py`](../../tools/graphics/pexels_image.py) сейчас берёт первый
  результат поиска. Это важный разрыв, который стоит закрыть (см. proposals).

## 2. Коммерческие пайплайны и AI-видео-сервисы

### 2.1 VidNext

Документация: [Clips & footage sources](https://docs.vidnext.ai/docs/creating-videos/clips-and-sources),
[Copyright and your videos](https://docs.vidnext.ai/docs/creating-videos/copyright).

- Сцена планируется как «что должно быть на экране»; затем сцена заполняется
  одним из пяти типов визуала: **Video Clips** (реальные web-клипы), **Search
  Images** (фото с Ken Burns/пан/зум), **Motion Design** (шаблоны карточек,
  рейтингов, цитат, stat cards), **Stock Video** (лицензированный B-roll),
  **Generated Images** (AI-картинки там, где реальных кадров нет).
- **Stock Video:** сначала отбираются кандидаты по **preview frames**, и только
  лучшие несколько на сцену скачиваются и оцениваются уже как видео — это
  дешёвый двухступенчатый отбор.
- **Video Search:** «searches, scores candidates against the scene description,
  the line being spoken and the video's subject, filters out low-quality and
  watermarked sources, and picks the best match». То есть релевантность
  считается не только по описанию сцены, но и по конкретной произносимой
  строке и теме всего видео.
- **Строгая проверка соответствия:** кандидат должен показывать именно то, о чём
  строка, а не «что-то из той же категории»: футбольный мяч не подходит к
  строке про теннисный мяч, другая картина того же художника — к строке про
  конкретную картину, цветник — к строке про стрижку газона. При несоответствии
  сцена идёт к следующему источнику.
- **Fallback:** альтернативные клипы → сток → изображения → motion design; если
  клип оказался только концевой заставкой, титрами или логотипом — он
  заменяется другим клипом сцены до того, как рассматривать фото.
- **Водяные знаки/лого/чужие метки:** в Pro-режиме каждый клип проверяется на
  логотип другого канала, чужие субтитры/водяной знак, preview-водяной знак
  стокового сайта, логотип приложения-редактора; клип с меткой заменяется на
  чистый, а маленький угловой логотип может быть обрезан только если есть
  чистый дубль. В Mini-режиме preview-водяной знак стокового сайта и логотип
  редактора тоже отбрасываются.
- **Правовой контекст:** web-клипы не лицензируются VidNext; используются
  короткие куски (обычно ≤6 с, в Shorts ≤4 с), под собственную озвучку, с
  ограничением доли одного источника; Creative Commons/public domain кредиты
  собираются в Stock credits. Сами авторы подчёркивают, что это помогает
  аргументу fair use, но не гарантирует его.

### 2.2 Pictory

- KB: «Pictory's AI automatically assigns visuals to your text»; при поиске
  альтернатив предлагаются **suggested keywords based on your scene's text**;
  библиотека включает Getty Images, Storyblocks, Unsplash, Pixabay
  ([How to search stock visuals](https://kb.pictory.ai/en/articles/10627052-how-to-search-stock-visuals-and-add-them-to-the-video)).
- API поиска медиа: `GET https://api.pictory.ai/pictoryapis/v1/media/search`,
  параметры `keyword`, `category`, `language`, `media_type` (video/image),
  `page`; ответ содержит `duration`, `searchLibrary` (`story_blocks` и др.),
  preview URL и метаданные. По документации результаты приходят из StoryBlocks
  и Getty Images, а preview-URL содержат водяные знаки для защиты прав
  ([Search Videos and Images](https://docs.pictory.ai/api-reference/media-management/search-media)).
- Preview-водяные знаки Storyblocks/Getty объяснены в KB: в preview они видны,
  но исчезают в скачанном/финальном видео
  ([Why are there stock library watermarks...](https://kb.pictory.ai/en/articles/8468941-why-are-there-stock-library-watermarks-or-audio-issues-in-the-preview)).
- Storyboard API поддерживает `aiStoryboard.enabled` и массив сцен — то есть
  визуалы подбираются на этапе генерации storyboard-превью
  ([Create Storyboard Preview](https://docs.pictory.ai/api-reference/videos/create-storyboard-preview)).
- Для собственных загрузок есть **Visual Indexing**: AI анализирует и
  индексирует видео/изображения, после чего по ним можно искать по ключевым
  словам (индексация может занимать до 24 часов)
  ([Explore visual search for your uploads](https://kb.pictory.ai/en/articles/9923233-explore-visual-search-for-your-uploads)).

### 2.3 InVideo AI

Официальная справка: [Licensing and commercial use](https://help.invideo.io/account/commercial-use.md).

- Агент ищет сток через инструмент `search_library` в библиотеках `stock_video`,
  `stock_image`, `stock_music`; поиск и просмотр бесплатны. Каждый результат
  содержит `id` и **low-resolution preview**.
- Далее агент может вызвать `media` со `stock` id, чтобы **посмотреть кадры или
  звук** (по preview, не по чистому файлу) — тоже бесплатно. Только `add_media`
  списывает стоимость (лицензия iStock или небольшой кредит за Storyblocks,
  Shutterstock, Pexels, Pixabay). На таймлайне платный сток помечается stock
  mark, который убирается только при export.
- В терминах разделены uploads / generated media / stock media: generated
  можно использовать коммерчески, но нельзя генерировать реального человека,
  его голос или чужой логотип/персонажа без прав; сток остаётся под своей
  лицензией и не даёт эксклюзивных прав.

### 2.4 Kapwing AI B-Roll Generator

Страница продукта: [Kapwing AI B-Roll Generator](https://www.kapwing.com/ai/b-roll-generator).

- AI анализирует транскрипт видео, выделяет ключевые темы, темы и визуальные
  моменты, затем автоматически подбирает и расставляет B-roll, синхронизируя его
  с нарративом.
- Стоковый пул — iStock, Pexels и Pixabay; для специфичных кадров можно
  сгенерировать видео/изображение/анимацию через Magi 2, HappyWan, MiniMax, Veo,
  Seedance. Маркетинговая формула сервиса: «Stock footage for speed. Custom
  generation for precision. Choose the approach that fits each moment».

### 2.5 Storyblocks API и Shutterstock API (поиск/лицензирование)

- **Storyblocks API** ([documentation.storyblocks.com](https://documentation.storyblocks.com/)):
  единый домен `api.storyblocks.com`, аутентификация по HMAC-SHA256
  (`APIKEY`, `EXPIRES`, `HMAC`), поиск/лицензирование/скачивание через API;
  тестовые ключи ограничены, лимиты задаются на уровне endpoint и клиента;
  для всех search/download обязательны `user_id` и `project_id`, что помогает
  Storyblocks улучшать поиск и считать выплаты авторам. Есть отдельная
  страница [Stock Media API](https://www.storyblocks.com/resources/business-solutions/api).
- **Shutterstock API** ([api-reference.shutterstock.com](https://api-reference.shutterstock.com/)):
  поиск, preview, лицензирование и скачивание медиа; OAuth для всех endpoint и
  HTTP Basic для части; лимиты смотреть в заголовках ответа. Отдельный
  [tutorial по computer vision](https://tech.shutterstock.com/2020/07/13/computer-vision-tutorial)
  показывает reverse image search (загрузить своё изображение и найти похожие)
  и CV keyword suggestion (автоматически предложить ключевые слова для
  изображения); на бесплатном аккаунте — 5 CV-запросов в минуту.

## 3. Как решают проблему релевантности кадра тексту

Сводка приёмов, которые реально встречаются в пайплайнах:

1. **Извлечение ключевых слов/запросов из сценария на уровне абзаца/сцены.**
   MoneyPrinterTurbo генерирует термины в порядке сценария
   ([task.py](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/task.py)),
   ShortGPT — таймированные пары «время/запрос»
   ([content_short_engine.py](https://github.com/RayVentura/ShortGPT/blob/stable/shortGPT/engine/content_short_engine.py)),
   alpvatansever8 — запросы по каждому абзацу с принудительной локацией
   ([README](https://github.com/alpvatansever8/automated-video-pipeline)).
   Pictory предлагает ключевые слова по тексту сцены
   ([KB](https://kb.pictory.ai/en/articles/10627052-how-to-search-stock-visuals-and-add-them-to-the-video)),
   Kapwing анализирует транскрипт
   ([страница](https://www.kapwing.com/ai/b-roll-generator)).
2. **Семантическое переранжирование терминов/кандидатов.** MoneyPrinterTurbo
   опционально переранжирует термины по cosine-близости к теме через TwelveLabs
   Marengo ([twelvelabs.py](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/twelvelabs.py)).
   CLIP учит image-text соответствие и допускает zero-shot перенос на видео и
   другие задачи ([CLIP, Radford et al., 2021](https://arxiv.org/abs/2103.00020));
   CLIP4Clip переносит CLIP на end-to-end video-text retrieval и исследует
   temporal-зависимости между кадрами
   ([CLIP4Clip, Luo et al., 2021](https://arxiv.org/abs/2104.08860)).
3. **Двухступенчатый отбор «дешёвое превью → дорогой клип».** VidNext сначала
   смотрит preview frames и только лучших кандидатов скачивает и оценивает как
   видео ([docs](https://docs.vidnext.ai/docs/creating-videos/clips-and-sources));
   InVideo даёт агенту low-res preview и возможность бесплатно посмотреть кадры
   через `media`, а платит только `add_media`
   ([docs](https://help.invideo.io/account/commercial-use.md)); Pictory
   возвращает preview-URL с водяными знаками
   ([API docs](https://docs.pictory.ai/api-reference/media-management/search-media)).
4. **Проверка VLM/vision-моделью после скачивания.** itsPremkumar отправляет
   кадр/изображение в moondream/Gemini Vision, требует оценку ≥6/10 и при
   отказе удаляет файл и идёт к следующему источнику
   ([README](https://github.com/itsPremkumar/Automated-Video-Generator)).
   VidNext формулирует более строгий критерий: «показывать именно то, о чём
   строка», а не объект того же класса
   ([docs](https://docs.vidnext.ai/docs/creating-videos/clips-and-sources)).
   MoneyPrinterTurbo имеет опциональный QA клипа через TwelveLabs Pegasus
   ([twelvelabs.py](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/twelvelabs.py)).
5. **Сценарная/географическая/негативная проверка.** alpvatansever8 отбрасывает
   кандидатов, называющих другую страну, и оценивает релевантность LLM
   ([README](https://github.com/alpvatansever8/automated-video-pipeline));
   FootageFlow требует, чтобы все обязательные концепты составного запроса были
   подтверждены метаданными в Balanced-режиме
   ([README](https://github.com/xcslys99/FootageFlow)).
6. **Локализация нужного момента внутри длинного архива.** Для длинных
   архивных клипов запрос «что должно быть в кадре» — это задача moment
   retrieval: QVHighlights/Moment-DETR предсказывает координаты момента и
   saliency score по свободному текстовому запросу
   ([QVHighlights, Lei et al., 2021](https://arxiv.org/abs/2107.09609)).
   Это важно, если брать не весь ролик, а вырезать 3–6-секундный фрагмент,
   соответствующий конкретной фразе сценария.
7. **Мультимодальные эмбеддинги видео, а не только кадров.** TwelveLabs Marengo
   кладёт видео (сегментами по времени), аудио, изображения и текст в одно
   векторное пространство; Qdrant/Milvus-туториалы сохраняют эмбеддинги
   сегментов вместе с `start_sec`/`end_sec`, модальностью и метаданными и ищут
   по cosine similarity
   ([Qdrant: TwelveLabs](https://qdrant.tech/documentation/embeddings/twelvelabs/),
   [Milvus: TwelveLabs video search](https://milvus.io/docs/video_search_with_twelvelabs_and_milvus.md),
   [TwelveLabs blog](https://www.twelvelabs.io/blog/twelve-labs-and-qdrant)).
   Локальный аналог попроще — CLIP по кадрам + тегам в `clip_search`, но он не
   моделирует звук и точные границы момента.

## 4. Как избегают повторов одного и того же клипа

- **Exclude-list по идентификатору/URL.** ShortGPT передаёт `used_vids` и не
  возвращает уже использованную ссылку
  ([pexels_api.py](https://github.com/RayVentura/ShortGPT/blob/stable/shortGPT/api_utils/pexels_api.py));
  MoneyPrinterTurbo ведёт `picked_urls`/`valid_video_urls` и сообщает о
  переиспользовании в батче
  ([material.py](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/material.py),
  [task.py](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/task.py)).
  В локальном OpenMontage `clip_search.rank_for_slot` уже принимает
  `exclude_ids` — «Clip ids to skip (already used in this edit)», а `diversify`
  делает MMR-разнообразие
  [`tools/video/clip_search.py`](../../tools/video/clip_search.py),
  [`lib/corpus.py`](../../lib/corpus.py)).
- **Хэши файлов и перцептивные хэши.** Rights-first коллектор проверяет SHA-256
  и три dHash-кадра с Hamming-порогом
  ([README](https://github.com/Rebelzxr/rights-first-footage-collector));
  alpvatansever8 — URL + file hash
  ([README](https://github.com/alpvatansever8/automated-video-pipeline)).
  `videohash` считает 64-битный перцептивный хэш видео и устойчив к
  resize/transcode/watermark/color change/crop/letterbox; позиционируется как
  основа near-duplicate video retrieval
  ([akamhy/videohash](https://github.com/akamhy/videohash)).
  `imagededup` поддерживает pHash/dHash/wHash/aHash и CNN-эмбеддинги для поиска
  точных и near-duplicates изображений
  ([idealo/imagededup](https://github.com/idealo/imagededup)).
- **Группировка дублей по метаданным и превью.** FootageFlow сравнивает
  канонические source ID/URL, согласованные метаданные и ограниченные
  thumbnail-отпечатки, не скачивая полное видео; группа сохраняет карточки и
  лицензии всех источников
  ([README](https://github.com/xcslys99/FootageFlow)).
- **Различать «повтор внутри видео» и «переиспользование между видео».**
  ai-shorts-generator намеренно переиспользует удачный клип из библиотеки между
  выпусками, если эмбеддинг сцены близок (`MATCH_THRESHOLD`)
  ([README](https://github.com/AbdullahNaveed/ai-shorts-generator));
  это не то же самое, что запрет двух одинаковых клипов в одном ролике. Для
  канала стоит задавать разные политики: внутри видео — 0 повторов; между
  выпусками — лимит/окно свежести или повтор только для осознанно одобренных
  library-клипов.
- **Ограничение доли одного источника.** VidNext ограничивает использование
  одного источника (≤45 с и ≤5 сцен на видео, spaced apart, не более 1/10
  длины исходника) — одновременно анти-повтор и правовой предохранитель
  ([copyright docs](https://docs.vidnext.ai/docs/creating-videos/copyright)).

## 5. Автоматическая проверка людей, логотипов, водяных знаков и текста

### 5.1 Готовые облачные детекторы (commercial API)

- Google Cloud Video Intelligence предоставляет отдельные фичи: **logo
  recognition**, **person detection**, **face detection**, **text detection**,
  **shot change detection**, label/object tracking
  ([Features](https://docs.cloud.google.com/video-intelligence/docs/features),
  [Recognize logos](https://docs.cloud.google.com/video-intelligence/docs/feature-logo-recognition),
  [Detect people](https://docs.cloud.google.com/video-intelligence/docs/feature-person-detection),
  [Recognize text](https://docs.cloud.google.com/video-intelligence/docs/feature-text-detection),
  [Shot change detection](https://docs.cloud.google.com/video-intelligence/docs/feature-shot-change)).
  Это позволяет построить пайплайн: кадры/клип → person/logo/text/face
  detection → решение reject/allow с координатами и уверенностью.
- Shutterstock API сам предлагает CV-инструменты для reverse image search и
  keyword suggestion (см. §2.5), но это про метаданные/похожесть, а не про
  детекцию людей в клипе.

### 5.2 Open-source детекторы (локально, без платных API)

- **Person detection:** Ultralytics YOLO (класс `person` в COCO-моделях)
  ([ultralytics/ultralytics](https://github.com/ultralytics/ultralytics)).
  В NovaClip уже используется YOLO11n-seg/MediaPipe/OpenCV для subject tracking
  ([README](https://github.com/samolubukun/NovaClip)) — тот же стек можно
  применить для предпроверки кадров.
- **Open-vocabulary детекция логотипов/водяных знаков/текста:** YOLO-World
  позволяет задавать текстовые промпты вроде `logo`, `brand mark`, `watermark`,
  `text` и детектировать их zero-shot; лицензия репозитория — GPLv3, это нужно
  учитывать при интеграции
  ([AILab-CVC/YOLO-World](https://github.com/AILab-CVC/YOLO-World)).
- **OCR/текст на кадре:** PaddleOCR — открытый OCR-тулкит для текста на
  изображениях/видео; им можно ловить водяные знаки, чужие субтитры, названия
  каналов, вывески и логотипы-надписи
  ([PaddlePaddle/PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)).
  В исследовании CI-VID PaddleOCR используется для text detection в видео
  ([arXiv:2507.01938](https://arxiv.org/html/2507.01938v1)).
- **Практическая архитектура:** дешёвый проход по 3–5 превью-кадрам
  (YOLO person + YOLO-World logo/watermark + OCR) до скачивания полного файла;
  после скачивания — проверка по нескольким равномерным кадрам и/или облачный
  Video Intelligence, если локальной уверенности мало. Это повторяет логику
  VidNext/Pictory/InVideo (сначала preview frames, потом полный клип) и
  rights-first коллектора (3 контрольных кадра + contact sheet + ручная
  приёмка).

### 5.3 Что делают коммерческие пайплайны

- **VidNext:** Pro проверяет логотип другого канала, чужие captions/watermark,
  preview-watermark стокового сайта и логотип редактора; клип с меткой
  заменяется, маленький угловой логотип можно обрезать только при наличии
  чистого дубля; клипы, состоящие только из end screen/credits/logo card,
  заменяются ([docs](https://docs.vidnext.ai/docs/creating-videos/clips-and-sources)).
- **Pictory:** preview-водяные знаки Storyblocks/Getty присутствуют в preview и
  исчезают в скачанном видео; API preview URLs помечены watermarks
  ([KB](https://kb.pictory.ai/en/articles/8468941-why-are-there-stock-library-watermarks-or-audio-issues-in-the-preview),
  [API docs](https://docs.pictory.ai/api-reference/media-management/search-media)).
- **InVideo:** платный сток на таймлайне помечается stock mark, clean export
  только после `add_media`/export; preview низкого разрешения
  ([docs](https://help.invideo.io/account/commercial-use.md)).
- **Лицензионные ограничения на людей/логотипы:** Pexels запрещает использовать
  узнаваемых людей в оскорбительном/негативном контексте и подразумевать
  endorsement ([Pexels License](https://www.pexels.com/license/)); Pixabay
  прямо пишет, что при узнаваемых товарных знаках/логотипах/брендах нельзя
  использовать контент коммерчески в связи с товарами и услугами
  ([Pixabay Content License](https://pixabay.com/service/license-summary/)).
  Поэтому автоматическая детекция — не замена лицензионной проверке, а фильтр
  до неё.
- **Ограничение детекторов:** ложные срабатывания/пропуски возможны (особенно
  мелкий полупрозрачный watermark, стилизованный логотип, силуэт человека).
  Поэтому зрелые пайплайны оставляют contact sheet/ручную приёмку
  ([rights-first](https://github.com/Rebelzxr/rights-first-footage-collector))
  и логируют решение/причину отказа; в VidNext «clean footage at hand» —
  условие для замены/кропа.

## 6. API и базы для поиска: сводная таблица

| Провайдер/база | Что даёт | Ключевые ограничения/детали | Источник |
|---|---|---|---|
| **Pexels API** | REST JSON; поиск фото/видео; видео-ресурс: `id`, `url`, `image`, `duration`, `user`, `video_files` (quality/width/height/fps/link), `video_pictures`; фильтры `orientation`, `size`, `min_duration`, `max_duration` | По умолчанию **200 req/hour** и **20 000 req/month**; нужна заметная ссылка на Pexels и кредит авторам; старые `/videos/` заменяются на `/v1/videos/` | [Pexels API docs](https://www.pexels.com/api/documentation/) |
| **Pixabay API** | `GET /api/videos/`: `q`, `lang`, `video_type` (`all/film/animation`), `category`, `min_width`, `min_height`, `editors_choice`, `safesearch`, `order`, `page`, `per_page` 3–200; ответ содержит `tags`, `duration`, `videos` (large/medium/small/tiny), `views`, `downloads`, `likes`, `user` | **100 запросов / 60 сек**; обязательное кэширование ответов **24 часа**; максимум 500 видео на запрос; нельзя массово скачивать; при показе результатов указать Pixabay | [Pixabay API docs](https://pixabay.com/api/docs/) |
| **Coverr API** | Бесплатный API стоковых видео; поиск, категории/коллекции; demo-tier требует видимую ссылку «Videos by Coverr», production-план — без неё; в коде MoneyPrinterTurbo используются `query`, `page_size`, `urls=true`, `sort`, `filter=is_vertical:*` | Нельзя перепродавать файлы библиотеки отдельно; проверить актуальные условия | [Coverr API docs](https://api.coverr.co/docs/), [Coverr License](https://coverr.co/license) |
| **Storyblocks API** | Поиск, preview, лицензирование и скачивание из библиотеки; v2; HMAC-аутентификация | Нужны ключи (тестовые ограничены), `user_id` и `project_id` на всех search/download, лимиты endpoint/клиент | [Storyblocks API docs](https://documentation.storyblocks.com/) |
| **Shutterstock API** | Поиск медиа, preview, лицензирование/скачивание; OAuth/Basic; CV: reverse image search и keyword suggestion | Платный аккаунт для лицензирования; бесплатный API ограничен free media; CV на free — 5 запросов/мин; rate limit в заголовках | [API reference](https://api-reference.shutterstock.com/), [CV tutorial](https://tech.shutterstock.com/2020/07/13/computer-vision-tutorial) |
| **Videvo** | Ранее публичный сток; в коде OpenMontage есть адаптер `videvo` | **На 2026-12-18 `videvo.net` редиректит на `magnific.com/videos` / `freepik.com/videos`**; актуальной публичной developer-документации не найдено, старые help-страницы отдают 301/блокируются. Не полагаться на старый API без перепроверки | [videvo.net](https://www.videvo.net/) (live redirect), [Magnific Terms](https://www.magnific.com/legal/terms-of-use) |
| **Внутренний векторный поиск** | CLIP/clip-retrieval: embed → index → query; Qdrant/Milvus + TwelveLabs Marengo: сегменты видео/аудио/текста в одном пространстве с payload `start/end`, `embedding_option`; локальный `corpus_builder` + `clip_search` (CLIP visual+tag, exclude_ids, MMR) | Нужна инфраструктура и калибровка порогов; CLIP по кадрам не понимает звук; TwelveLabs/Marengo — платный внешний API; Qdrant/Milvus можно держать локально | [clip-retrieval](https://github.com/rom1504/clip-retrieval), [Qdrant TwelveLabs](https://qdrant.tech/documentation/embeddings/twelvelabs/), [Milvus tutorial](https://milvus.io/docs/video_search_with_twelvelabs_and_milvus.md), [`clip_search.py`](../../tools/video/clip_search.py) |
| **Открытые архивы/CC** | Wikimedia Commons, Internet Archive, NASA, Library of Congress, Openverse, NARA и др. часто используются как бесплатный fallback в open-source пайплайнах | Лицензия/права проверяются по каждому item; в пайплайнах alpvatansever8/itsPremkumar/FootageFlow есть фильтры NC/ND и правила атрибуции | [alpvatansever8](https://github.com/alpvatansever8/automated-video-pipeline), [itsPremkumar](https://github.com/itsPremkumar/Automated-Video-Generator), [FootageFlow](https://github.com/xcslys99/FootageFlow) |

## 7. Как комбинируют реальный футаж, генерацию и 2D/абстрактные сцены

### 7.1 Паттерны пайплайнов

- **Match-then-generate.** ai-shorts-generator сначала ищет семантическое
  совпадение в собственной библиотеке клипов; при попадании переиспользует
  клип, при промахе генерирует (Flux image → Wan motion) и добавляет результат
  в библиотеку для будущих видео; сток Pexels/Pixabay — отдельный бесплатный
  режим ([README](https://github.com/AbdullahNaveed/ai-shorts-generator)).
- **Явная матрица типов сцены.** VidNext делит визуал на real clips, search
  images, motion design (chapter/ranking/quote/stat cards), licensed stock и
  generated images; стоковый слайдер — «верхний предел», сток применяется там,
  где generic-картинка действительно показывает сказанное, а строка про
  конкретного человека/событие/продукт получает реальный клип или фото; AI
  изображения — для сцен, где реальных кадров нет; при неудаче — fallback по
  типам, а не пустой кадр
  ([docs](https://docs.vidnext.ai/docs/creating-videos/clips-and-sources)).
- **«Stock for speed, generation for precision».** Kapwing: сток iStock/Pexels/
  Pixabay для типовых моментов, генерация Magi/HappyWan/MiniMax/Veo/Seedance —
  для специфичных кадров, выбор под конкретный момент
  ([страница](https://www.kapwing.com/ai/b-roll-generator)).
- **Переключаемый источник видео.** MoneyPrinterTurbo поддерживает локальные
  файлы, сток Pexels/Pixabay/Coverr/Aigei и генеративные видео-провайдеры
  (MiniMax H3, Seedance, WaveSpeed и др.), а также image-фоллбэк с движением
  ([README](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/README-en.md)).
- **Два режима явно.** NovaClip: Stock B-Roll (Pexels/Pixabay по ключевым
  словам) и AI B-Roll (Seedance по одному клипу на предложение, Pexels
  fallback, black frames last resort)
  ([README](https://github.com/samolubukun/NovaClip)).

### 7.2 Редакционные ограничения для гибридного подхода

- YouTube требует раскрывать реалистичный AI-контент, который заставляет
  реального человека говорить/делать несуществующее, меняет реальные события/
  места или создаёт реалистичную сцену, которой не было; для нереалистичного
  или косметического AI-контента раскрытие не требуется отдельно, но политики
  о вводящем в заблуждение контенте и «inauthentic content» продолжают
  действовать
  ([YouTube: Disclosing use of GenAI content](https://support.google.com/youtube/answer/14328491),
  [YouTube channel monetization policies](https://support.google.com/youtube/answer/1311392)).
- BBC в guidance по AI требует активного человеческого надзора, прозрачности и
  соответствия принципам accuracy/impartiality/fairness/privacy
  ([BBC: The use of Artificial Intelligence](https://www.bbc.co.uk/editorialguidelines/guidance/use-of-artificial-intelligence)).
  В guidance по stills/images: любая цифровая манипуляция, включая CGI/AI, не
  должна искажать смысл событий, менять впечатление от подлинного материала или
  вводить аудиторию в заблуждение
  ([BBC: Stills, photographs and images](https://www.bbc.co.uk/editorialguidelines/guidance/stills)).
- InVideo отдельно оговаривает: generated media нельзя использовать для
  реального лица/голоса или чужого логотипа/персонажа без прав; сток живёт по
  своей лицензии, generated — по условиям сервиса
  ([docs](https://help.invideo.io/account/commercial-use.md)).

**Практический вывод (observation):** зрелые пайплайны не выбирают «либо сток,
либо генерация» глобально — они принимают решение на уровне сцены/бита:
реальный верифицируемый объект/место/событие → сток/архив, если есть чистый
кадр; абстрактная идея, цифра, метафора, таймлайн, схема → 2D/графика; нет
подходящего реального кадра → генерация с раскрытием, если она не имитирует
реальное событие/человека/логотип; иначе — нативная типографика/карточка.

## 8. Что общего у зрелых пайплайнов и где слабые места

1. **Script-first.** Сначала сценарий/сцена/бит, потом запросы; запросы
   привязаны к порядку и конкретным сущностям текста, а не к одной теме ролика
   ([MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo/blob/main/app/services/task.py),
   [alpvatansever8](https://github.com/alpvatansever8/automated-video-pipeline),
   [Kapwing](https://www.kapwing.com/ai/b-roll-generator)).
2. **Многоисточниковая абстракция + fallback.** Pexels/Pixabay/Coverr/архивы/
   платные API за одним интерфейсом, с матрицей возможностей, лимитами и
   кэшированием ([FootageFlow](https://github.com/xcslys99/FootageFlow),
   [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo),
   [`tools/video/stock_sources/base.py`](../../tools/video/stock_sources/base.py)).
3. **Дешёвый preview → дорогой download + verify.** Сначала превью/эмбеддинг/
   VLM, затем скачивание только финалистов
   ([VidNext](https://docs.vidnext.ai/docs/creating-videos/clips-and-sources),
   [InVideo](https://help.invideo.io/account/commercial-use.md),
   [itsPremkumar](https://github.com/itsPremkumar/Automated-Video-Generator)).
4. **Комбинация lexical + semantic + vision.** Ключевые слова/метаданные,
   CLIP/мультимодальные эмбеддинги и VLM-проверка кадров дополняют друг друга;
   ни один сигнал не идеален
   ([CLIP4Clip](https://arxiv.org/abs/2104.08860),
   [FootageFlow](https://github.com/xcslys99/FootageFlow),
   [itsPremkumar](https://github.com/itsPremkumar/Automated-Video-Generator)).
5. **Дедуп на нескольких уровнях.** Source ID/URL → хэш файла → perceptual
   hash/thumbnail fingerprint → MMR/разнообразие → лимит доли источника
   ([rights-first](https://github.com/Rebelzxr/rights-first-footage-collector),
   [videohash](https://github.com/akamhy/videohash),
   [imagededup](https://github.com/idealo/imagededup),
   [FootageFlow](https://github.com/xcslys99/FootageFlow),
   [VidNext](https://docs.vidnext.ai/docs/creating-videos/copyright)).
6. **Provenance и права как first-class данные.** source URL, автор, лицензия,
   дата, атрибуция, «unknown» вместо угадывания, receipts/contact sheet
   ([rights-first](https://github.com/Rebelzxr/rights-first-footage-collector),
   [FootageFlow](https://github.com/xcslys99/FootageFlow),
   [Pexels API guidelines](https://www.pexels.com/api/documentation/),
   [Pixabay API docs](https://pixabay.com/api/docs/)).
7. **Safety-фильтр до и после скачивания.** preview-кадры + OCR/logo/person
   детекторы + ручная приёмка для спорных случаев
   ([VidNext](https://docs.vidnext.ai/docs/creating-videos/clips-and-sources),
   [Google Video Intelligence](https://docs.cloud.google.com/video-intelligence/docs/features),
   [YOLO-World](https://github.com/AILab-CVC/YOLO-World),
   [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR)).
8. **Ограничения источников.** Коммерческие страницы — маркетинг и help, а не
   независимые бенчмарки; open-source проекты разного качества; лицензии и
   API-условия меняются (пример Videvo → Magnific); детекторы людей/лого/воды
   дают ложные срабатывания; CLIP-порог зависит от модели/языка/домена.
   Поэтому нужны собственные фикстуры/замеры и журнал отказов, а не вера в
   «магический порог».

## 9. Источники (основные)

- Open-source: [MoneyPrinterTurbo](https://github.com/harry0703/MoneyPrinterTurbo),
  [ShortGPT](https://github.com/RayVentura/ShortGPT),
  [automated-video-pipeline](https://github.com/alpvatansever8/automated-video-pipeline),
  [rights-first-footage-collector](https://github.com/Rebelzxr/rights-first-footage-collector),
  [Automated-Video-Generator](https://github.com/itsPremkumar/Automated-Video-Generator),
  [ai-shorts-generator](https://github.com/AbdullahNaveed/ai-shorts-generator),
  [NovaClip](https://github.com/samolubukun/NovaClip),
  [FootageFlow](https://github.com/xcslys99/FootageFlow),
  [clip-retrieval](https://github.com/rom1504/clip-retrieval),
  [imagededup](https://github.com/idealo/imagededup),
  [videohash](https://github.com/akamhy/videohash),
  [YOLO-World](https://github.com/AILab-CVC/YOLO-World),
  [PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR),
  [Ultralytics](https://github.com/ultralytics/ultralytics).
- Commercial docs/help: [Pexels API](https://www.pexels.com/api/documentation/),
  [Pixabay API](https://pixabay.com/api/docs/),
  [Coverr API](https://api.coverr.co/docs/),
  [Storyblocks API](https://documentation.storyblocks.com/),
  [Shutterstock API](https://api-reference.shutterstock.com/),
  [Pictory](https://kb.pictory.ai/en/articles/10627052-how-to-search-stock-visuals-and-add-them-to-the-video),
  [InVideo](https://help.invideo.io/account/commercial-use.md),
  [VidNext](https://docs.vidnext.ai/docs/creating-videos/clips-and-sources),
  [Kapwing](https://www.kapwing.com/ai/b-roll-generator),
  [Google Cloud Video Intelligence](https://docs.cloud.google.com/video-intelligence/docs/features).
- Papers: [CLIP](https://arxiv.org/abs/2103.00020),
  [CLIP4Clip](https://arxiv.org/abs/2104.08860),
  [QVHighlights/Moment-DETR](https://arxiv.org/abs/2107.09609).
- Editorial/AI policy: [YouTube GenAI disclosure](https://support.google.com/youtube/answer/14328491),
  [BBC AI guidance](https://www.bbc.co.uk/editorialguidelines/guidance/use-of-artificial-intelligence),
  [BBC stills guidance](https://www.bbc.co.uk/editorialguidelines/guidance/stills).
