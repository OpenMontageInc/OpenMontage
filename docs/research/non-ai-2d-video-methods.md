# 2D-видео без генеративного ИИ: инструменты, headless-рендер, легальные ассеты и практика каналов

Дата сбора: 2026-12-18. Ветка: `track/non-ai-video-research`.
Это исследование для принятия решения, **не юридическая консультация** и не изменение пайплайна.
В рамках задачи менялись только файлы в `docs/research/`; `tools/`, `lib/`,
`skills/pipelines/`, `schemas/`, `pipeline_defs/`, `styles/` не трогались.

**Что понимается под «без генеративных ИИ-моделей»:** отказ от диффузии и AI-генерации
изображений/видео (FLUX/Imagen/Midjourney/Sora/Veo/LTX и т.п.). Разрешены программная/
процедурная 2D-анимация, SVG/вектор, шрифты, кодирование в FFmpeg, легальные стоковые/
архивные материалы и стандартные инструменты монтажа/композитинга. AI-ассистент может
помогать писать код/сценарий/проверять факты, но **картинка/видео не генерируются моделью**.
Цены и лицензии проверены на 2026-12-18 и могут меняться; оценки времени/затрат ниже явно
помечены как **оценка (синтез)**.

## 0. Краткий вывод

- **Для headless/CI в Codespaces практически безальтернативны два зрелых пути:**
  **HyperFrames** (Apache 2.0, Node ≥22.19 + FFmpeg + headless Chrome, локальный рендер без
  watermark и per-render fees) и **Remotion** (React + Chrome Headless Shell + встроенный
  FFmpeg; бесплатно для частных лиц/команд до 3 человек, дальше компания-лицензия). Оба
  рендерят HTML/CSS/SVG/шрифты и дают сильную типографику/моушн-графику.
- **Motion Canvas не подходит для автоматического CI-рендера:** у него рендер запускается
  кнопкой в браузерном редакторе; headless-PR не доведён, issue открыт. MIT-лицензия это не
  компенсирует. Это подтверждает ранее сделанный вывод «не годится».
- **Manim** (MIT) — отличный Python/headless-инструмент для математических/технических
  вставок (формулы, графики, геометрия), но не для всей бизнес-документалки с типографикой
  и монтажом. **p5.js** (LGPL-2.1) + Playwright/Puppeteer (Apache 2.0) — нишевый путь для
  процедурных текстур/частиц/генеративной графики; требует браузера и покадрового захвата.
- **Rive** (рантаймы MIT, но free-экспорт со splash и платный cloud video render) и
  **Lottie** (плееры MIT; контент/редакторы имеют отдельные ограничения) — вспомогательные
  форматы для векторных ассетов/интерактива, а не основа длинного документального видео.
  **Processing** (LGPL-2.1 core) в headless требует Xvfb и не имеет нативного экспорта MP4 —
  хуже p5.js/FFmpeg для CI.
- **Классический Ken Burns из легальных статичных ассетов + FFmpeg `zoompan`** — самый
  дешёвый способ получить «живой» документальный видеоряд без ИИ: лицензии Pexels/Pixabay/
  Wikimedia/LOC/NARA/CC0 + локальный рендер. Ключевые технические ловушки — целочисленный
  шаг `zoompan` (нужен pre-upscale) и права на людей/логотипы/бренды на фото.
- **Профессиональные каналы (Kurzgesagt, Wendover, Business Casual, Johnny Harris,
  PolyMatter) строят визуал вручную/шаблонно-дизайнерски:** исследование → сценарий →
  иллюстрации/графика/карты/архив → озвучка → анимация под озвучку → звук → QA. Ни один из
  открытых разборов не описывает диффузию как основу производства; масштаб достигается
  командой, библиотекой ассетов, шаблонами карт/графики и жёстким пайплайном.
- **Рекомендуемый стек для corporate-falls без Kaggle/AI:** HyperFrames (композиция,
  типографика, SVG, GSAP) + FFmpeg (Ken Burns для архивных/стоковых стиллов, сборка) +
  легальные SVG-иконки/CC0-иллюстрации + опционально Manim для математических вставок.
  Remotion — равноценная альтернатива, если выполнены условия бесплатной лицензии (≤3
  человека) или оплачена компания-лицензия. Ориентир: **6–14 ч** авторской работы на
  2–3-минутный выпуск после сборки дизайн-системы (первый выпуск 16–30 ч), **2–10 мин**
  рендера на 4 vCPU, **$0** лицензий при HyperFrames (кроме труда/озвучки/ассетов).

---

## 1. Инструменты процедурной 2D-анимации для headless/CI

### 1.1 Remotion (React + headless Chrome + FFmpeg)

- **Что это:** создание видео как React-композиций; CLI `npx remotion render` и Node/Bun
  SSR API рендерят кадры через **Chrome Headless Shell** и кодируют видео; с v4 в комплекте
  идёт облегчённый FFmpeg с кодеками H.264/H.265/VP8/VP9/ProRes, отдельная установка
  FFmpeg не нужна. Поддерживается GitHub Actions (workflow с `npx remotion render`):
  [CLI render](https://www.remotion.dev/docs/cli/render),
  [SSR/GitHub Actions](https://www.remotion.dev/docs/ssr),
  [FFmpeg](https://www.remotion.dev/docs/cli/ffmpeg).
- **Headless/Codespaces:** полностью headless; Chrome Headless Shell скачивается при первом
  рендере (`npx remotion browser ensure`) в `node_modules/.remotion`, на Linux нужны
  системные библиотеки (glibc ≥2.35; Ubuntu 22.04/24.04 — пакеты `libnss3`, `libgbm-dev`,
  `libcairo2`, `libpango-1.0-0` и др.), Alpine/nixOS не поддерживаются:
  [Chrome Headless Shell](https://www.remotion.dev/docs/miscellaneous/chrome-headless-shell),
  [Linux dependencies](https://www.remotion.dev/docs/miscellaneous/linux-dependencies).
  По независимому замеру (README шаблона) Linux-сборка Chrome Headless Shell — ~108 МБ
  (≈460 МБ распакованной); по документации Puppeteer Chrome для Linux — ~282 МБ:
  [narrated-video-kit](https://github.com/GoodHand-Off/narrated-video-kit),
  [Puppeteer installation](https://pptr.dev/guides/installation). Вывод: Node + браузер +
  системные libs; для Codespaces это средняя по сложности настройка (обычно один apt-get +
  `npx remotion browser ensure`), без GUI. Полноценный headless-рендер в CI подтверждён
  официальным примером GitHub Actions.
- **Лицензия/стоимость:** **Free License** для частных лиц, некоммерческих организаций и
  компаний/команд **до 3 человек** — все функции, коммерческое использование и автоматизация
  разрешены. Для организаций 4+ человек: **Remotion for Creators** — $25/мес за место;
  **Remotion for Automators** — $0.01 за рендер при минимуме $100/мес (10 000 рендеров);
  Enterprise — от $500/мес. Это не MIT: исходники открыты, но лицензия двухуровневая:
  [License & Pricing](https://www.remotion.dev/docs/license/pricing),
  [License FAQ](https://www.remotion.dev/docs/license/faq),
  [Terms](https://www.remotion.dev/docs/terms).
- **Typography/motion-graphics:** очень сильные — React/JSX, CSS, SVG, шрифты, вёрстка,
  компоненты, `spring()`, `interpolate()`, таймлайны, субтитры; подходит для kinetic
  typography, диаграмм, data-viz, шаблонных и atelier-сцен. В OpenMontage уже есть
  Remotion-рантайм и скиллы; наш прототип kinetic typography — пример того же класса.
- **Примеры видео/каналов:** официальный [Showcase](https://www.remotion.dev/showcase)
  (GitHub Unwrapped, Next.js tutorial, Mux, Submagic и др. — в основном продуктовые/
  объясняющие/данные-видео); на YouTube есть разборы документальных/объясняющих роликов,
  собранных на Remotion: documentary-style reel (MoSidd, 2026) —
  [YouTube](https://www.youtube.com/watch?v=xOhh274Ayac), Vox-style motion graphics —
  [YouTube](https://www.youtube.com/watch?v=7wuYBfE131U); проект `paper2video` показывает
  два объясняющих YouTube-видео на Remotion:
  [GitHub](https://github.com/Lunamos/paper2video). Это примеры формата/моушна; часть
  авторов использует AI для озвучки/ассистента, но визуал в Remotion — код/SVG, не
  диффузия.
- **Вердикт:** отличный вариант для React-команды; главный риск — лицензия при росте
  команды >3 человек и необходимость ставить Chrome libs в CI. Headless-зрелость высокая.

### 1.2 HyperFrames (HTML/CSS/JS + GSAP, headless Chrome + FFmpeg)

- **Что это:** открытый фреймворк HeyGen для видео из HTML-композиций; тайминг через
  `data-*`-атрибуты, анимация — GSAP или другой JS-рантайм; CLI `npx hyperframes init /
  lint / check / render`; локальный рендер в MP4/MOV/WebM/GIF/PNG sequence/HLS; есть
  Docker-режим для детерминированного рендера:
  [HyperFrames CLI](https://hyperframes.heygen.com/packages/cli),
  [Rendering guide](https://hyperframes.heygen.com/guides/rendering),
  [HyperFrames FAQ](https://hyperframes.heygen.com/faq).
- **Headless/Codespaces:** требует **Node.js ≥22.19 и FFmpeg**, рендер идёт через headless
  browser; локальный рендер бесплатен, без watermark и без аккаунта; `npx hyperframes
  doctor` проверяет окружение. Официальный FAQ приводит замер: 300 кадров 1920×1080
  отрендерились за **9.8 с** (и 25 с при одной «дорогой» CSS-декларации); это ориентир,
  а не гарантия для любой сцены. Для 3-минутного видео 30 fps (5400 кадров) линейная
  экстраполяция даёт порядка ~3 минут чистого рендера без тяжёлых эффектов (**оценка**).
  В Codespaces нужно поставить Node 22+, FFmpeg и браузерные зависимости — средняя
  сложность, GUI не нужен; Docker-режим доступен как запасной вариант:
  [FAQ](https://hyperframes.heygen.com/faq),
  [CLI README](https://github.com/heygen-com/hyperframes/blob/main/packages/cli/README.md).
- **Лицензия/стоимость:** **Apache 2.0** на GitHub (`heygen-com/hyperframes`), коммерческое
  использование разрешено, локальные рендеры бесплатны и без лимитов/роялти; платные
  опции относятся к HeyGen Cloud/Studio (кредиты, AI-модели, голоса) и нам не нужны:
  [LICENSE](https://github.com/heygen-com/hyperframes/blob/main/LICENSE),
  [FAQ](https://hyperframes.heygen.com/faq).
- **Typography/motion-graphics:** очень сильные для HTML/CSS/SVG/GSAP: кинетическая
  типографика, data-viz, диаграммы, переходы, слои, вёрстка; есть встроенные проверки
  `lint`/`check` (layout, motion, media, contrast), preview и скриншоты. В OpenMontage
  HyperFrames уже используется как один из рантаймов.
- **Примеры видео:** официальный [Showcase](https://hyperframes.heygen.com/showcase)
  (HyperFrames launch, SpaceX explainer, website-to-video, продуктовые ролики; часть с
  исходниками в GitHub); на YouTube — официальный обзор
  [How to Make a Video Using Only Code](https://www.youtube.com/watch?v=Z2xK0L-YDb0),
  туториал [Full Tutorial: Make Professional Launch Videos](https://www.youtube.com/watch?v=iqb5Rd6KKr8).
  Это в основном промо/эксплейнеры, а не длинные документалки; для corporate-falls нужен
  собственный аналитический дизайн-язык.
- **Вердикт:** **лучший бесплатный/легальный выбор по умолчанию для нашего масштаба**:
  Apache 2.0 без порога по числу сотрудников, headless/CI, сильная типографика/GSAP,
  хорошая скорость рендера. Риски — молодой проект/зависимость от Node 22 и FFmpeg,
  необходимость своей дизайн-системы и контроль версии (pinning).

### 1.3 Motion Canvas (TypeScript + браузерный редактор)

- **Что это:** TypeScript-библиотека для векторных анимаций с генераторами и браузерный
  редактор с live-preview; позиционируется как инструмент для информативных векторных
  анимаций и синхронизации с озвучкой, а не замена видеоредактору:
  [GitHub](https://github.com/motion-canvas/motion-canvas).
- **Headless/Codespaces:** **не подходит для автоматического CI.** Официальная документация
  описывает рендер кнопкой `RENDER` в редакторе; экспорт в MP4 — через плагин
  `@motion-canvas/ffmpeg`; встроенной CLI-рендер-команды нет:
  [Rendering docs](https://motioncanvas.io/docs/rendering). Headless-PR #1055 (2024) не был
  доведён до мейнлайна, а issue «Help needed: Headless rendering without browser» открыт с
  октября 2025 (обновлялся в апреле 2026); в нём прямо описана проблема: `npm run serve`
  открывает браузерный UI, документированного CLI-рендера нет:
  [PR #1055](https://github.com/motion-canvas/motion-canvas/pull/1055),
  [Issue #1218](https://github.com/motion-canvas/motion-canvas/issues/1218). Существует
  обходной путь «открыть `localhost:9000/?render` в headless-браузере», но это хрупкая
  зависимость от редактора, а не поддерживаемый API. Есть сторонний/community-форк
  Revideo с headless-рендером, но это уже другой инструмент и отдельная зависимость.
- **Лицензия/стоимость:** **MIT** ([LICENSE](https://github.com/motion-canvas/motion-canvas/blob/main/LICENSE));
  бесплатно, но бесплатность не решает проблему отсутствия headless-CLI.
- **Typography/motion-graphics:** хорошие для векторных объяснялок с текстом, генераторами,
  синхронизацией с VO; примеры — видео автора aarthificial и примеры в репозитории
  ([examples](https://github.com/motion-canvas/examples),
  [YouTube «Animating with Code»](https://www.youtube.com/watch?v=WTUafAwrunE)). Для
  длинного бизнес-выпуска с таблицами/данными/шаблонами и CI-пайплайном менее удобен, чем
  HTML/React-подходы.
- **Вердикт:** **отклонить для headless-пайплайна** (подтверждает ранее сделанную
  проверку). Рассматривать только как ручной редактор для отдельных анимаций, если человек
  готов рендерить из GUI; для CI/Codespaces он не подходит.

### 1.4 p5.js + Puppeteer/Playwright (процедурный canvas через headless Chromium)

- **Что это:** p5.js — клиентская JS-библиотека creative coding (canvas/WebGL, звук, DOM);
  для видео нужен внешний harness: запустить скетч в headless Chromium (Playwright или
  Puppeteer), детерминированно выставлять время/кадр, сохранять скриншоты и кодировать
  FFmpeg. p5.js лицензирован **LGPL-2.1**, Playwright и Puppeteer — **Apache 2.0**:
  [p5.js GitHub](https://github.com/processing/p5.js),
  [p5.js license.txt](https://github.com/processing/p5.js/blob/main/license.txt),
  [Playwright LICENSE](https://github.com/microsoft/playwright/blob/main/LICENSE),
  [Puppeteer GitHub](https://github.com/puppeteer/puppeteer).
- **Headless/Codespaces:** Node + браузер; Playwright ставит браузеры через
  `npx playwright install --with-deps chromium`, есть облегчённый `--only-shell` для
  headless:
  [Playwright Browsers](https://playwright.dev/docs/browsers). Puppeteer при установке
  скачивает Chrome for Testing (~282 МБ Linux) и `chrome-headless-shell` в
  `$HOME/.cache/puppeteer`: [Puppeteer Installation](https://pptr.dev/guides/installation).
  Захват кадров — `page.screenshot()`:
  [Playwright Screenshots](https://playwright.dev/docs/screenshots),
  [Puppeteer Screenshots](https://pptr.dev/guides/screenshots). Сложность **средняя/высокая**:
  нужно писать свой frame-stepper, следить за детерминизмом (отключить `loop`, управлять
  `redraw()`/временем), каждый кадр — отдельный screenshot; на 1080p/30fps для 3 минут это
  5400 скриншотов, что медленнее многопоточных движков вроде Remotion/HyperFrames.
  Зато для коротких генеративных вставок (5–15 с) это приемлемо.
- **Typography/motion-graphics:** сильные процедурные/частицы/шейдеры/генеративные
  паттерны и интерактивные скетчи; типографика возможна (text/opentype/шрифты), но вёрстка
  и таблицы/диаграммы требуют ручного кода; для аналитической инфографики и текста это не
  первый выбор. Примеры: The Coding Train (p5.js/Processing) —
  [о канале](https://thecodingtrain.com/about), [треки](https://thecodingtrain.com/tracks);
  это учебные/creative-coding видео, не документалки.
- **Вердикт:** оставить как **нишевый инструмент** для процедурных фонов/частиц/уникальных
  эффектов, если понадобится; не делать основой corporate-falls.

### 1.5 Rive (headless runtime/CLI)

- **Что это:** Rive — редактор/формат интерактивной 2D-анимации со state machines; официальные
  рантаймы (web/mobile/desktop) — **MIT**, бесплатны для коммерческих приложений:
  [Rive Runtimes](https://rive.app/docs/runtimes/getting-started). В 2026 появился
  официальный **Rive CLI**: сборка `.riv` из RML-текста, `--screenshot` (один кадр без окна),
  `--bench`, `--headless-serve`, локальные сборки без логина:
  [CLI Overview](https://rive.app/docs/cli/overview),
  [CLI Examples — headless](https://rive.app/docs/cli/examples).
- **Headless/Codespaces:** для **видео** официальный CLI даёт покадровый screenshot, но не
  потоковый MP4-рендер; официальный экспорт видео/GIF/PNG-sequences идёт через **Cloud
  Renderer**, который доступен только на **платных планах**:
  [Exporting Videos & Images](https://rive.app/docs/editor/exporting/exporting-for-video-and-static-design).
  Есть сторонний `rive-render` (Apache 2.0, C++ CLI + Node API) — headless MP4/WebM/GIF
  через Rive PLS Renderer, на Linux использует Vulkan (GPU-путь, требующий проверки в
  Codespaces):
  [breakawaydata/rive-render](https://github.com/breakawaydata/rive-render). Бесплатный
  экспорт `.riv` на Free-плане воспроизводит Rive splash screen; для чистого экспорта —
  платный план; локальные сборки/скриншоты бесплатны:
  [Rive Pricing](https://rive.app/pricing). Сложность для видео в CI — **высокая**:
  нужен либо платный cloud render, либо сторонний C++/Vulkan-рендерер, либо headless
  Chromium + захват canvas, плюс отдельный энкодер.
- **Typography/motion-graphics:** сильные интерактивные/игровые/UI-сцены, state machines,
  персонажи, вектор; для длинной линейной документалки с большим объёмом текста и таблиц
  менее удобен, чем HTML/React. YouTube-примеры — в основном туториалы/интерактивные
  showcase (например, [Build interactive hero animations](https://www.youtube.com/watch?v=_s1zuX7hn_U),
  [Rive Community files](https://www.youtube.com/watch?v=xcGVzr4mRUY)); документальных
  каналов на Rive не найдено.
- **Вердикт:** опционально для интерактивных hero-вставок/персонажей, **не основной**
  инструмент для линейного видео corporate-falls.

### 1.6 Lottie (headless Chromium через lottie-web/dotLottie)

- **Что это:** Lottie — JSON-формат векторной анимации; `lottie-web` (MIT) умеет
  `goToAndStop(value, isFrame)` и `setSubframe(false)` для детерминированного кадра, но не
  поддерживает видео/аудио/image sequences; `dotlottie-web` (MIT) — плеер для
  `.lottie`/Lottie: [lottie-web](https://github.com/airbnb/lottie-web),
  [dotlottie-web](https://github.com/LottieFiles/dotlottie-web).
- **Headless/Codespaces:** Node + headless Chromium (Playwright/Puppeteer) + FFmpeg: грузить
  страницу с `lottie-web`, покадрово вызывать `goToAndStop(frame, true)`, снимать
  `page.screenshot()` и кодировать. Сложность **средняя/высокая**: зависит от числа
  кадров/сложности векторных сцен, нужен свой harness; зато это тот же браузерный стек,
  что уже нужен для Remotion/HyperFrames. Альтернатива для авторства — бесплатный
  **Glaxnimate** (GPLv3+, KDE) с экспортом Lottie/SVG/GIF/WebP:
  [Glaxnimate](https://glaxnimate.org/). After Effects + Bodymovin — платный AE, MIT-плагин.
- **Лицензия/контент:** плееры MIT; **бесплатные публичные анимации LottieFiles** —
  Lottie Simple License (коммерческое использование разрешено, но есть same-terms/запрет
  компиляции в конкурирующий сервис); сервисы LottieFiles на Starter/Individual **нельзя**
  использовать для коммерческого создания/редактирования, нужен Team/Enterprise:
  [Lottie Simple License](https://lottiefiles.com/page/license),
  [Commercial Use](https://help.lottiefiles.com/commercial-use-guide). Поэтому лучше
  создавать свои Lottie (Glaxnimate/код) или брать только проверенные ассеты с записью
  лицензии.
- **Typography/motion-graphics:** хорош для векторных иконок/лупов/иллюстраций; длинная
  типографика и сложные таблицы/графики в Lottie менее практичны, чем HTML/CSS/React.
  YouTube-примеры — в основном туториалы/UI-анимации:
  [Lottie real-world examples](https://lottiefiles.com/tutorials/general/real-world-examples-of-motion-designs-and-lottie-animations-OHrMGHkpKtk),
  [LottieFiles Demo](https://www.youtube.com/watch?v=7oSTTCYFEO8). Документальных каналов
  на Lottie не найдено.
- **Вердикт:** вспомогательный формат для оригинальных векторных лупов/иконок; не основа
  всего видео. Для рендера — только покадровый headless-захват, не `autoplay`.

### 1.7 Manim (Python, математическая/техническая анимация)

- **Что это:** Python-библиотека программной анимации для объяснительной математики;
  сообщество поддерживает **Manim Community Edition (ManimCE)**, есть также оригинальный
  **ManimGL** Гранта Сандерсона (3Blue1Brown); оба используют разные API:
  [Manim Community](https://www.manim.community/),
  [ManimCE FAQ](https://docs.manim.community/en/latest/faq/installation.html).
- **Headless/Codespaces:** **полностью CLI/headless**, без браузера: `pip install manim`
  (рекомендуется `uv`), рендер сценария командой `manim ...` в MP4; с v0.19 внешний
  FFmpeg заменён на `pyav` с бинарными wheels — отдельная установка FFmpeg больше не
  обязательна; LaTeX нужен только для `Tex`/`MathTex` (полный TeX Live — тяжёлый, но
  опционален):
  [Installation](https://docs.manim.community/en/latest/installation.html),
  [v0.19 changelog](https://docs.manim.community/en/stable/changelog/0.19.0-changelog.html),
  [Install via uv](https://docs.manim.community/en/latest/installation/uv.html). Сложность
  в Codespaces — **низкая/средняя**: Python-зависимости + опционально TeX; GUI не нужен.
- **Лицензия/стоимость:** **MIT** (ManimCE):
  [LICENSE](https://github.com/ManimCommunity/manim/blob/main/LICENSE); видео, созданные
  с помощью Manim, можно свободно распространять, атрибуция не требуется:
  [ManimCE docs](https://docs.manim.community/en/stable/).
- **Typography/motion-graphics:** отлично для формул, геометрии, графиков функций,
  трансформаций чисел/графиков, технических схем; типографика ограничена шрифтами/Latex и
  требует настройки, а вёрстка «журнальной» инфографики/сложных таблиц менее удобна, чем
  HTML/CSS. Примеры: 3Blue1Brown (ManimGL; код всех видео —
  [3b1b/videos](https://github.com/3b1b/videos), демо
  [How I animate 3Blue1Brown](https://www.youtube.com/watch?v=rbu7Zu5X1zI)), галерея
  примеров [ManimCE](https://docs.manim.community/en/stable/examples.html) и
  [Made with Manim](https://www.manim.community/awesome).
- **Вердикт:** **специализированный модуль** для математических/экономических вставок
  (например, «как работает сложный процент/долговой снежный ком»), а не весь corporate-falls.

### 1.8 Processing / p5.js batch render (сравнение с п. 1.4)

- **Processing 4:** Java-скетчбук; core — **LGPL-2.1**, IDE/PDE — **GPL-2.0**:
  [processing4 license](https://github.com/processing/processing4). В Processing 4.4.3
  `processing-java` переименован в `processing cli`; CLI умеет `--build`/`--run`/`--export`:
  [Command Line wiki](https://github.com/processing/processing4/wiki/Command-Line).
  **Headless требует Xvfb** и не-headless JRE (`xvfb-run processing cli --sketch=... --run`),
  т.к. Processing рассчитан на дисплей:
  [Running without a Display](https://github.com/processing/processing/wiki/Running-without-a-Display).
  Нативного экспорта MP4 нет: `saveFrame()` сохраняет PNG/TIFF/TGA/JPEG-последовательность,
  а склейка — через GUI Movie Maker или внешний FFmpeg:
  [saveFrame reference](https://processing.org/reference/saveFrame_.html). Сложность для
  CI — **средняя/высокая** (Java + Xvfb + внешний энкодер); для новых проектов
  предпочтительнее p5.js в headless-браузере или HTML-рантайм.
- **Лицензия/стоимость:** бесплатно (LGPL core/GPL PDE); ограничения LGPL при
  распространении модифицированного core.
- **Typography/motion-graphics:** сильные генеративные/процедурные скетчи; для
  бизнес-типографики/диаграмм/длинного видео неудобно. Примеры — The Coding Train
  (Processing track), но это обучение creative coding, не документалки:
  [The Coding Train tracks](https://thecodingtrain.com/tracks).

### 1.9 Сводная таблица инструментов

| Инструмент | Лицензия/цена для нас | Headless в Codespaces | Сложность/вес | Typography / motion-graphics | Роль для corporate-falls |
|---|---|---|---|---|---|
| **HyperFrames** | Apache 2.0, $0 | Да: Node≥22.19 + FFmpeg + headless browser | Средняя (Node/FFmpeg/Chromium; 300 кадров 1080p ≈9.8 с по FAQ) | Очень сильная: HTML/CSS/SVG/GSAP, диаграммы, kinetic type | **Основной кандидат** |
| **Remotion** | Free ≤3 чел.; иначе $25/мес/место или $0.01/рендер ($100/мес min) | Да: Node + Chrome Headless Shell + встроенный FFmpeg | Средняя (~108 МБ бинарник / ~460 МБ распак. + libs) | Очень сильная: React/CSS/SVG/типографика | **Альтернатива/если React-стек** |
| **Motion Canvas** | MIT, $0 | **Нет штатного CLI**: рендер из браузерного редактора; issue открыт | Высокая (обход через headless-браузер хрупок) | Хорошая для векторных explainer'ов | Отклонить для CI |
| **p5.js + Playwright/Puppeteer** | LGPL-2.1 + Apache 2.0, $0 | Да: Node + Chromium, свой frame-stepper | Средняя/высокая (~280 МБ браузер; 5400 скриншотов на 3 мин) | Сильная процедурная графика; слабее вёрстка/таблицы | Нишевые вставки/фоны |
| **Rive** | Рантаймы MIT; free-экспорт со splash; cloud video — платно | Частично: CLI `--screenshot`; видео — сторонний `rive-render` (Vulkan) или платный cloud | Высокая (GPU/сторонний рантайм/лицензия) | Сильный интерактив/UI/персонажи; слабее длинный текст | Опционально, не основа |
| **Lottie (headless Chromium)** | `lottie-web` MIT; контент LSL/premium отдельно; редакторы ограничены | Да: headless Chromium + screenshot + FFmpeg | Средняя/высокая (покадровый захват) | Векторные иконки/лупы; не длинная типографика | Вспомогательные ассеты |
| **ManimCE** | MIT, $0 | Да: Python CLI, без браузера; FFmpeg через `pyav`; LaTeX опционален | Низкая/средняя (TeX Live тяжёлый) | Математика/графики/геометрия/LaTeX | Спец-вставки |
| **Processing 4** | LGPL-2.1 core / GPL-2.0 PDE, $0 | Да, но через Xvfb; без нативного MP4 | Средняя/высокая (Java + Xvfb + FFmpeg) | Процедурные скетчи; слабая вёрстка | Не рекомендуется |

---

## 2. Видеоряд из статичных легальных ассетов + Ken Burns (FFmpeg)

### 2.1 Легальные источники статики

- **Pexels:** лицензия Pexels — бесплатно для личного и коммерческого использования,
  атрибуция не обязательна, можно изменять; запрещены продажа неизменённых копий как
  standalone, намёк на endorsement, использование как товарного знака, перепродажа на
  других стоковых площадках; узнаваемые люди/бренды/логотипы требуют отдельной проверки
  (нельзя использовать в порочащем/вводящем в заблуждение контексте):
  [Pexels License](https://www.pexels.com/license/),
  [Pexels Terms](https://www.pexels.com/terms-of-service),
  [Pexels Help](https://help.pexels.com/hc/en-us/articles/360042295174-What-is-the-license-of-the-photos-and-videos-on-Pexels).
- **Pixabay:** Content License разрешает бесплатное коммерческое использование и
  модификацию без атрибуции; запрещены standalone-продажа/распространение, использование
  как товарного знака, введение в заблуждение, а также коммерческое использование
  изображений с узнаваемыми товарными знаками/логотипами; узнаваемые люди могут требовать
  model release:
  [Pixabay Content License](https://pixabay.com/service/license/),
  [Pixabay Terms](https://pixabay.com/service/terms),
  [Pixabay FAQ](https://pixabay.com/service/faq/).
- **Wikimedia Commons / Library of Congress / NARA / Internet Archive:** лицензия у
  каждого файла/items своя (public domain, CC BY/CC BY-SA и т.д.); проверять страницу
  файла, права на людей/логотипы, сохранять автора/лицензию/дату; госработы США обычно
  public domain, но не автоматически всё в архиве. Подробный протокол уже собран в
  [`source-material-guide.md`](source-material-guide.md) (Commons, LOC, NARA, Internet
  Archive, пресс-киты, SEC EDGAR).
- **Открытые SVG/CC0-ассеты:** Lucide (ISC), Tabler/Phosphor/Heroicons/Feather/Iconoir/
  Line MD (MIT), Material Symbols/Carbon (Apache 2.0), Open Doodles/Open Peeps/Humaaans
  (CC0 1.0); конкретный allowlist для corporate-falls —
  [`../2d-animation-allowlist.yaml`](../2d-animation-allowlist.yaml), обоснование —
  [`2d-animation-resources.md`](2d-animation-resources.md). unDraw автоматизированно не
  использовать (запрет AI/ML и автоматизированного ingest), бренд-логотипы не копировать.
- **Правило ниши corporate-falls:** никаких реальных фото/портретов живых людей и копий
  логотипов; для архивной съёмки — нейтральные кадры без узнаваемых лиц и крупных
  логотипов, иначе 2D/абстрактная графика ([`../NICHE_corporate-falls.md`](../NICHE_corporate-falls.md)).

### 2.2 Ken Burns через FFmpeg `zoompan`

- **Что это:** классический приём документального кино — медленные pan/zoom по статичным
  фото/иллюстрациям, часто с переходами и звуком; назван по имени Кена Бёрнса, применён в
  «The Civil War» (1990) и др.: [Ken Burns effect — Wikipedia](https://en.wikipedia.org/wiki/Ken_Burns_effect).
- **Техническая реализация:** фильтр `zoompan` в FFmpeg принимает выражения `z` (зум),
  `x`/`y` (окно), `d` (число кадров на входное изображение), `s` (выходной размер, по
  умолчанию 1280×720), `fps` (по умолчанию 25); вход обычно `-loop 1 -t ...` или
  последовательность кадров. Официальная документация:
  [FFmpeg filters: zoompan](https://ffmpeg.org/ffmpeg-filters.html#zoompan). Примеры
  выражений/подходов: [mko.re: Ken Burns with FFmpeg](https://mko.re/blog/ken-burns-ffmpeg),
  [Bannerbear tutorial](https://www.bannerbear.com/blog/how-to-do-a-ken-burns-style-effect-with-ffmpeg).
- **Лицензия FFmpeg:** LGPL-2.1+ по умолчанию; сборка с `--enable-gpl`/`--enable-nonfree`
  делает применимой GPL/другие условия; FFmpeg нельзя лицензировать проприетарно:
  [FFmpeg Legal](https://www.ffmpeg.org/legal.html). Для нашего использования достаточно
  стандартной LGPL-сборки без GPL-компонентов (проверять конкретный билд).
- **Практические ловушки (важно для качества):**
  - `zoompan` округляет окно до целых пикселей; на медленном движении это даёт ступеньки/
    дрожание. Решение — предварительно апскейлить изображение (например, `scale=7680:-2`
    или 3–4×) перед `zoompan`, либо использовать `perspective`/субпиксельный подход:
    [ReelSDK guide](https://reelsdk.com/guides/ffmpeg-ken-burns),
    [FFmpegMicro guide](https://www.ffmpeg-micro.com/blog/ffmpeg-zoompan-filter-ken-burns-zoom-and-pan-without-the-jitter). Это сторонние практические
    материалы, но они совпадают с описанием алгоритма `zoompan` в исходниках FFmpeg.
  - Явно задавать `s=1920x1080` и `fps=30` (иначе дефолт 1280×720/25); `d` — это кадры,
    а не секунды; `scale/crop` приводить к целевому aspect ratio до `zoompan`, иначе
    картинка растягивается (см. те же гайды и официальную документацию).
  - Не превышать разумный зум (обычно 1.05–1.25×) на исходнике низкого разрешения; для
    мелких деталей/лиц (если это разрешено) нужен высокий исходник.
  - Собирать один клип на изображение с одинаковыми настройками, затем склеивать через
    concat/demuxer или `xfade` (практика из ReelSDK/FFmpeg tutorial; проверять на своём
    билде).
- **Типичный воркфлоу без ИИ:** сценарий → список визуальных битов → подбор легальных
  фото/архивных кадров/иллюстраций (с записью provenance) → подготовка PNG/JPEG (кроп,
  апскейл, цветокор под палитру) → FFmpeg `zoompan`-клипы 4–8 с + `xfade` → типографика/
  подписи/диаграммы в HyperFrames/Remotion или FFmpeg overlay → озвучка/музыка/звук →
  финальный энкод H.264/AAC. Важно чередовать статику с 2D-графикой и не растягивать один
  кадр без смены фокуса дольше 8 с (требование визуального гейта).

### 2.3 Сравнение: Ken Burns/легальная статика vs AI-генерация

| Критерий | Ken Burns + легальные ассеты/2D | AI-генерация (диффузия/видео-модели) |
|---|---|---|
| **Лицензии/права** | Понятны, если проверены Pexels/Pixabay/Commons/LOC/CC0-правила; риск — люди/логотипы на фото и товарные знаки; нужен provenance | Права на выход модели зависят от провайдера/тарифа; риск сходства с чужими персонажами/брендами/стилями; труднее доказать происхождение; для документалки высок риск фактических/визуальных ошибок |
| **Деньги** | $0 лицензий; локальный рендер; основные затраты — время на поиск/проверку/монтаж | Переменная стоимость за каждый проход и ретрай. Официальный ориентир Google Vertex AI (2026-12): Veo 3.1 — $0.20/с (видео) / $0.40/с (с аудио), Veo 3.1 Fast — $0.10/с / $0.15/с; для 3-минутного видео (180 с) один проход ≈ $18–$72, 2–5 ретраев ≈ $36–$360; плюс изображения/озвучка/LLM. Цены меняются: [Vertex AI Pricing](https://cloud.google.com/vertex-ai/generative-ai/pricing). Для сравнения OpenAI GPT Image 2.5 — $30/1M выходных image-токенов (стоимость 1 изображения зависит от размера/качества): [OpenAI pricing](https://developers.openai.com/api/docs/pricing); сторонние сводки дают для 1024² ~$0.006–$0.21 за изображение: [Developers Digest](https://www.developersdigest.tech/blog/image-video-generation-api-pricing-2026) (сторонняя оценка). |
| **Время** | Поиск/проверка ассетов 1–4 ч + монтаж/рендер; Ken Burns-клипы рендерятся быстро локально (один клип 5 с — секунды; зависит от CPU). Нет очереди/ретраев | Генерация клипа/изображения — секунды/минуты + очередь; но ретраи и отбор занимают время; для 2–3 минут видео с десятками сцен и текстом/цифрами — высокий риск переделок |
| **Качество/контроль** | Полный контроль над текстом, цифрами, фактами, стилем и правами; движение ограничено статикой/2D; шедевр зависит от дизайна и монтажа | Может дать фотореализм/невозможные сцены, но типичны артефакты текста/лиц/логики, нестабильность между сценами, «AI-слоп»; для графиков/цифр и юридически чувствительных тем опасна |
| **Воспроизводимость** | Детерминирована: тот же исходник + фильтр = тот же кадр; легко версионировать | Недетерминирована/зависит от seed/модели; сложнее аудит и повторяемость |
| **Масштаб** | Ограничен скоростью аниматора/дизайнера, но шаблоны/дизайн-система ускоряют | Быстрый черновик, но контроль качества/фактов/лицензий требует человека и ретраев |

**Вывод (синтез):** для corporate-falls, где ценность — факт, объяснение и узнаваемый
аналитический стиль, Ken Burns + 2D/SVG-графика даёт лучшее соотношение контроль/цена/права,
чем генеративные видео. AI-генерация может быть полезна только для черновых mood-кадров
или сложных фотореалистичных реконструкций, но в этой нише такие реконструкции запрещены
правилами (реальные люди/логотипы) и не окупают риски.

---

## 3. Как профессиональные каналы строят визуал без диффузионных моделей

### 3.1 Kurzgesagt — In a Nutshell

- **Открытый производственный процесс:** официальное видео «How to Make a Kurzgesagt
  Video in 1200 Hours» и страница «What we do»:
  [YouTube](https://www.youtube.com/watch?v=uFk0mgljtns),
  [kurzgesagt.org — video process](https://kurzgesagt.org/what-we-do?visit=videos).
  По видео (субтитры/расшифровка): исследование книг/научных статей и консультации с
  экспертами; сценарий переписывается много раз (от недель до лет); ~200 панелей
  иллюстрируются в **Adobe Illustrator** (2–3 иллюстратора, 8–12 недель, большинство — с
  нуля, несмотря на библиотеку); озвучка в студии (Neumann TLM 103/Pro Tools); анимация в
  **Adobe After Effects** (плюс эксперименты с **Cinema 4D**), 2–3 аниматора, 8–10 недель,
  персонажи риггуются, почти всё движение делается вручную; оригинальная музыка/звук;
  параллельно 2–4 видео; постоянные ревью; итого ≥1200 часов на видео. Текстовая
  расшифровка: [Archive.org VTT](https://archive.org/download/kurzgesagt-archive-2022/How%20to%20Make%20a%20Kurzgesagt%20Video%20in%201200%20Hours%20%5BuFk0mgljtns%5D.en.vtt).
- **QA/фактчекинг:** отдельная статья команды о research/fact-checking: исследовательский
  документ 10+ страниц, экспертная проверка, QA-чек-листы после скетчей/сторибордов/первого
  рендера; один QA-раунд на YouTube-видео — минимум ~2 часа, минимум 2 человека:
  [Medium: How research and factchecking work at Kurzgesagt](https://medium.com/@Kurzgesagt/how-research-and-factchecking-work-at-kurzgesagt-f5b239188255).
- **Вывод:** это не «AI-пайплайн», а тяжёлый ремесленный конвейер «исследование → сценарий
  → дизайн/иллюстрация → озвучка → ручная анимация → звук → QA». Для небольшой команды
  масштаб Kurzgesagt недостижим по часам; но принципы (библиотека ассетов + единый стиль +
  раскадровка + анимация под озвучку + QA) переносимы.

### 3.2 Wendover Productions (Sam Denby)

- **Команда и разделение труда:** в интервью Oxford Union (2026) Сэм Денби говорит, что
  плох в постпродакшне и особенно в motion graphics/After Effects, поэтому нанимал людей;
  писатели/редакторы/продюсеры; на 2023 год — команда из ~7 человек (Publish Press), а в
  AMA 2020 — 3 человека в компании + ротация 10–15 внешних продакшн-специалистов:
  [Oxford Union interview](https://www.youtube.com/watch?v=_q8k3qV8Aqg),
  [Publish Press profile](https://publishpress.squarespace.com/staffpicks23-samdenby),
  [Reddit AMA](https://www.reddit.com/r/watchnebula/comments/ge1zxm/sam_from_wendover_here_ama).
- **Процесс:** в старом AMA (2016, ответы автора) описан двухнедельный цикл: 1–5 дни —
  research/script, 6–7 — запись озвучки и отправка саунд-дизайнеру, 8–12 — анимация/монтаж;
  тогда использовались Final Cut Pro + элементы в Photoshop и стоковые видео
  (VideoBlocks/Shutterstock):
  [AskWendover 2016](https://www.reddit.com/r/WendoverProductions/comments/5dugll/askwendover_advice_for_total_beginners_trying_to/).
  В 2021 команда выпустила отдельный behind-the-scenes фильм на Nebula:
  [Behind the Scenes at Wendover Productions](https://nebula.tv/videos/wendover-productions-behind-the-scenes-at-wendover-productions).
- **Инфраструктура:** Wendover работает с **Nebula Studios** — внутренней/партнёрской
  продакшн-командой (редакторы, motion graphics, 3D, звук, цвет); в отзыве на сайте Nebula
  Studios говорится об аудио-редактировании, motion graphics и графическом дизайне для
  каждого видео: [Nebula Studios](https://studios.nebula.tv/). Стиль Wendover —
  карты/графики/стоковые кадры/диаграммы и закадровый голос, а не генерация сцен.
- **Вывод:** масштаб достигается делегированием постпродакшна, библиотекой карт/графики и
  предсказуемым двухнедельным конвейером; открытые источники не указывают диффузию как
  часть производства.

### 3.3 Business Casual

- **Публичные источники ограничены:** у канала есть официальный сайт/Substack и видео, но
  подробных интервью о софте мало. В собственном видео «Why I'm Suing YouTube» (2022) есть
  глава **«How Are BC's 3-D Visuals Made?» (22:32)**, а также глава «Proof YouTube Knows
  How BC Videos Are Made» (30:11) — то есть канал сам публично рассказывает о создании
  3D-визуала: [Why I'm Suing YouTube](https://www.youtube.com/watch?v=4IaOeVgZ-wc).
  Официальный канал/Substack: [YouTube](https://www.youtube.com/@BusinessCasual),
  [Substack](https://businesscasualhq.substack.com/about).
- **Формат по независимым разборам:** 10-минутные (в среднем ~11–25 мин) анимированно-
  архивные бизнес-документалки о компаниях/династиях/кризисах; сочетание исследования,
  сценария, motion graphics, архивных фото и 3D-визуалов; нет лиц ведущих:
  [OutlierKit: Business Casual](https://outlierkit.com/channel/businesscasual),
  [Influtrend overview](https://influtrend.com/youtube/businesscasual) (вторичные
  аналитические сайты; использовать как описание формата, а не как подтверждение софта).
- **Что можно утверждать уверенно:** Business Casual использует исследовательский
  сценарий + собственные 2D/3D-визуалы + архивные материалы; публичных подтверждений
  диффузионного пайплайна не найдено. Конкретный софт (After Effects/Blender и т.п.) в
  проверенных первоисточниках не зафиксирован — не додумывать.
- **Вывод для нас:** даже при закрытости деталей формат воспроизводим через
  архив + оригинальную 2D/3D-графику + сценарий; это ближайший аналог corporate-falls по
  теме и стилю.

### 3.4 Похожие каналы: Johnny Harris, PolyMatter, Nebula Studios

- **Johnny Harris:** в интервью Дэвиду Перреллу (2025) описывает «art ingredients» —
  отдельную art direction на каждое видео: как обрабатывается архив, какие карты, какая
  типографика/анимация, как снимается A/B cam; делает ~30 видео в год; карты — отдельный
  визуальный язык; в видео «How I Make My Maps» (2020) показывает пайплайн
  GEOlayers/After Effects/Google Earth Studio:
  [Interview](https://www.youtube.com/watch?v=zq4b96m1AvM),
  [How I Make My Maps](https://www.youtube.com/watch?v=GsojLuJpe_0),
  [aescripts: How Johnny Harris Makes Maps](https://aescripts.com/learn/post/how-johnny-harris-makes-maps).
  Архив/документы/карты + ручная графика/анимация; не диффузия.
- **PolyMatter:** автор Evan сам пишет, исследует, рисует графику (Affinity Designer) и
  анимирует; в Skillshare-классе и ответах на Reddit говорит, что графика
  подготавливается до записи VO, а движение начинается после озвучки; экспортирует
  отдельные объекты и анимирует в ScreenFlow/After Effects:
  [Behind the scenes](https://polymatter.yt/),
  [Skillshare class](https://www.skillshare.com/en/classes/make-animated-youtube-videos/1143408374),
  [Reddit comment](https://www.reddit.com/r/PolyMatter/comments/jta2gk/hey_evan_so_you_first_record_your_script_and_then/).
  Это соло-процесс «research → script → vector graphics → VO → keyframe motion» без
  генеративных моделей.
- **Nebula Studios:** продакшн-подразделение Nebula помогает авторам (Wendover, PolyMatter
  и др.) редактурой, motion graphics, 3D, звуком и цветокоррекцией; в услугах прямо указаны
  motion graphics/3D/animation: [Nebula Studios](https://studios.nebula.tv/).

### 3.5 Общие черты рабочих процессов (синтез)

1. **Исследование и сценарий — до картинки.** У Kurzgesagt, Wendover, Johnny Harris,
   PolyMatter сначала создаётся текст/фактчек/раскадровка; графика иллюстрирует уже
   проверенные тезисы.
2. **Собственная графика/карты/иллюстрации + легальный архив/сток.** Карты, диаграммы,
   типографика и персонажи создаются дизайнерами/аниматорами; архивные фото/видео —
   лицензированные/публичные.
3. **Озвучка задаёт тайминг.** PolyMatter прямо говорит: графика до VO, движение — после;
   Kurzgesagt записывает голос до анимации; монтаж синхронизируется по словам.
4. **Многослойный звук и QA.** Музыка/звук/ревью/фактчек — часть конвейера, а не
   постскриптум.
5. **Шаблоны и библиотеки, но не безликие.** Успешные каналы узнаваемы за счёт единого
   стиля (палитра, шрифты, карты, переходы), а не за счёт генерации «случайного» визуала;
   шаблоны ускоряют производство, но каждый выпуск имеет свою art direction.

---

## 4. Итоговое сравнение для corporate-falls без Kaggle/AI-генерации

### 4.1 Что даёт сопоставимое/лучшее качество

Для ниши corporate-falls (аналитическая бизнес-документалка, 2–4 минуты, факты и цифры,
запрет фото живых людей/копий логотипов, нужна визуальная разнородность 4 типов) **отказ
от диффузии не ухудшает качество, а скорее повышает управляемость**:

- **Типографика и цифры** в HTML/CSS/SVG/React/GSAP точнее и читаемее, чем у
  видео-моделей; текст не «плывёт», шрифты и подписи контролируются, диаграммы строятся
  по реальным данным.
- **Стилистическая цельность:** единая палитра/сетка/типографика/переходы; никаких
  артефактов «ИИ-слопа» и случайных искажений логотипов/лиц.
- **Права и провенанс:** SVG-иконки/CC0-иллюстрации/лицензированные фото и архив с
  записанной лицензией; легче пройти юридический и редакционный контроль.
- **Детерминизм и повторяемость:** один код/исходник/версия = один результат; легко
  перерендерить правку факта или цифры.
- **Слабое место:** фотореалистичные реконструкции конкретных событий/людей/зданий и
  «дорогие» 3D-сцены без 3D-художника; ручная анимация/дизайн требуют времени и навыка.
  Для corporate-falls это приемлемо: ниша уже строится на оригинальной 2D-графике,
  диаграммах, типографике и нейтральном архиве/стоке.

### 4.2 Рекомендуемый стек (варианты)

**Основной (рекомендуется): HyperFrames + GSAP + SVG/CC0 + FFmpeg + легальный сток/архив.**

- Композиция/типографика/диаграммы/переходы — HTML/CSS/SVG + GSAP внутри HyperFrames
  (Apache 2.0, headless/CI, локальный рендер без watermark).
- Архив/фото — FFmpeg `zoompan` (Ken Burns) с предварительным апскейлом/кропом, либо
  статичные кадры как слои в HyperFrames; переходы `xfade`/CSS.
- Иконки/иллюстрации — [`../2d-animation-allowlist.yaml`](../2d-animation-allowlist.yaml)
  (Lucide/Tabler/Phosphor/Line MD/Open Doodles и др.); шрифты — только с открытой
  лицензией (OFL/Apache) или собственные.
- Математические/экономические вставки (если нужны) — ManimCE (MIT) как отдельные
  рендеры-вставки; p5.js/Playwright — только для процедурных фонов/эффектов; Lottie — для
  готовых векторных лупов; Rive — не дефолт.
- Звук/озвучка/монтаж — существующий аудио-стек OpenMontage/FFmpeg; QA — визуальный
  diversity gate, фактчек, права.

**Альтернатива: Remotion + GSAP/Motion + те же ассеты и FFmpeg.**

- Если команда ≤3 человека (или готова платить $25/мес/место либо $100/мес min за
  автоматизацию), Remotion даёт React-компоненты, типизацию, удобный preview/Studio;
  headless-зрелость высокая. Для компании >3 человек бесплатного Remotion нет — это
  ключевое отличие от HyperFrames.

**Специализированные добавки (по необходимости):**
- ManimCE — формулы/графики/геометрические доказательства (15–30 с вставки).
- p5.js + Playwright — генеративные текстуры/частицы/необычные фоны (короткие вставки).
- Lottie (Glaxnimate/код) — векторные иконки/лупы, если нужен переносимый формат.
- Rive — только если нужен интерактивный/игровой компонент, не для линейного видео.
- Motion Canvas — не использовать в CI.

### 4.3 Оценка времени и затрат на одно видео (синтез; проверить на пилоте)

Допущения: 2–3-минутный corporate-falls выпуск (180 с, 30 fps, 1920×1080), сценарий и
фактчек уже есть или считаются отдельно; озвучка — существующий TTS/запись; работа
выполняется в Codespaces/локально на 4 vCPU, без платных облачных рендеров. Цифры —
**редакционная оценка**, не измерение конкретного пайплайна.

| Этап/стек | Время на 2–3-мин видео | Деньги (лицензии/API) | Комментарий |
|---|---|---|---|
| **HyperFrames + GSAP + SVG + FFmpeg** | Первый выпуск/дизайн-система: 16–30 ч; повторяемый выпуск: 6–14 ч; рендер 2–10 мин | $0 лицензий (Apache 2.0); $0 API; compute в рамках Codespaces/локальной машины | Быстрый рендер (ориентир FAQ: 300 кадров 1080p ≈9.8 с); нужны Node 22+/FFmpeg/Chromium; основной труд — раскадровка/дизайн/анимация |
| **Remotion + GSAP/Motion** | Сопоставимо: 6–14 ч повторяемый, 16–30 ч первый; рендер 2–10 мин | $0 при ≤3 чел.; иначе $25/мес/место или $100/мес min (Automators); + compute | Больше готовых React-паттернов/интеграций; лицензия зависит от размера организации |
| **Ken Burns/сток/архив (часть видео)** | Поиск/проверка прав 1–4 ч; подготовка/рендер клипов 0.5–2 ч | $0 (Pexels/Pixabay/Commons/LOC/CC0) или стоимость премиум-стока | Локальный рендер быстрый; качество зависит от исходников и монтажа; не заменяет 2D-графику полностью |
| **Manim-вставка (15–30 с)** | 2–6 ч на сложную сцену; рендер минуты | $0 (MIT); TeX Live — место на диске | Только если нужна математика/точные графики |
| **p5.js/Playwright-вставка (5–15 с)** | 3–8 ч на эффект; рендер дольше (покадровые скриншоты) | $0 (LGPL/APACHE); браузер ~280 МБ | Нишево; не для всего видео |
| **AI-генерация (для сравнения)** | Промптинг/отбор/ретраи 2–6 ч + генерация/очередь; правки/фактчек | 180 с видео: Veo 3.1 Fast $18–$27/проход, Veo 3.1 $36–$72/проход (720p/1080p, видео/с аудио, Vertex AI); 2–5 ретраев → $36–$360+; плюс изображения/LLM/озвучка | Переменные затраты и нестабильность; юридические/фактические риски; в corporate-falls запрещены реальные люди/логотипы, так что выигрыш сомнителен |

**Итог:** для corporate-falls без AI оптимален **HyperFrames + FFmpeg + открытые
SVG/CC0 + легальный сток/архив**; Remotion — равноправная альтернатива при подходящей
лицензии. По качеству для этой ниши стек не уступает AI-генерации (а по контролю текста,
фактов, прав и повторяемости — превосходит); по времени первый выпуск потребует
дизайн-инвестиции, зато последующие дешевеют за счёт переиспользуемой дизайн-системы.

---

## 5. Источники

Все ссылки проверялись на доступность 2026-12-18 (часть сайтов может отдавать 403
ботам; содержание проверялось через браузерный fetch/поиск).

**Инструменты и лицензии**
- [Remotion — License & Pricing](https://www.remotion.dev/docs/license/pricing)
- [Remotion — License FAQ](https://www.remotion.dev/docs/license/faq)
- [Remotion — Terms](https://www.remotion.dev/docs/terms)
- [Remotion — CLI render](https://www.remotion.dev/docs/cli/render)
- [Remotion — SSR / GitHub Actions](https://www.remotion.dev/docs/ssr)
- [Remotion — Chrome Headless Shell](https://www.remotion.dev/docs/miscellaneous/chrome-headless-shell)
- [Remotion — Linux dependencies](https://www.remotion.dev/docs/miscellaneous/linux-dependencies)
- [Remotion — FFmpeg](https://www.remotion.dev/docs/cli/ffmpeg)
- [Remotion — Showcase](https://www.remotion.dev/showcase)
- [HyperFrames — FAQ](https://hyperframes.heygen.com/faq)
- [HyperFrames — CLI](https://hyperframes.heygen.com/packages/cli)
- [HyperFrames — Rendering guide](https://hyperframes.heygen.com/guides/rendering)
- [HyperFrames — Showcase](https://hyperframes.heygen.com/showcase)
- [HyperFrames — GitHub LICENSE (Apache 2.0)](https://github.com/heygen-com/hyperframes/blob/main/LICENSE)
- [HyperFrames — CLI README](https://github.com/heygen-com/hyperframes/blob/main/packages/cli/README.md)
- [Motion Canvas — GitHub](https://github.com/motion-canvas/motion-canvas)
- [Motion Canvas — LICENSE (MIT)](https://github.com/motion-canvas/motion-canvas/blob/main/LICENSE)
- [Motion Canvas — Rendering docs](https://motioncanvas.io/docs/rendering)
- [Motion Canvas — PR #1055 headless rendering](https://github.com/motion-canvas/motion-canvas/pull/1055)
- [Motion Canvas — Issue #1218 headless rendering](https://github.com/motion-canvas/motion-canvas/issues/1218)
- [Motion Canvas — examples](https://github.com/motion-canvas/examples)
- [p5.js — GitHub](https://github.com/processing/p5.js)
- [p5.js — license.txt (LGPL-2.1)](https://github.com/processing/p5.js/blob/main/license.txt)
- [Playwright — LICENSE (Apache 2.0)](https://github.com/microsoft/playwright/blob/main/LICENSE)
- [Playwright — Browsers](https://playwright.dev/docs/browsers)
- [Playwright — Screenshots](https://playwright.dev/docs/screenshots)
- [Puppeteer — Installation](https://pptr.dev/guides/installation)
- [Puppeteer — GitHub (Apache 2.0)](https://github.com/puppeteer/puppeteer)
- [Puppeteer — Screenshots](https://pptr.dev/guides/screenshots)
- [The Coding Train — About](https://thecodingtrain.com/about)
- [The Coding Train — Tracks](https://thecodingtrain.com/tracks)
- [Rive — Runtimes (MIT)](https://rive.app/docs/runtimes/getting-started)
- [Rive — CLI Overview](https://rive.app/docs/cli/overview)
- [Rive — CLI Examples (headless)](https://rive.app/docs/cli/examples)
- [Rive — Exporting Videos & Images](https://rive.app/docs/editor/exporting/exporting-for-video-and-static-design)
- [Rive — Pricing](https://rive.app/pricing)
- [rive-render — GitHub](https://github.com/breakawaydata/rive-render)
- [lottie-web — GitHub](https://github.com/airbnb/lottie-web)
- [dotlottie-web — GitHub](https://github.com/LottieFiles/dotlottie-web)
- [Glaxnimate](https://glaxnimate.org/)
- [Lottie Simple License](https://lottiefiles.com/page/license)
- [LottieFiles — Commercial Use](https://help.lottiefiles.com/commercial-use-guide)
- [Manim Community](https://www.manim.community/)
- [ManimCE — Installation](https://docs.manim.community/en/latest/installation.html)
- [ManimCE — Install via uv](https://docs.manim.community/en/latest/installation/uv.html)
- [ManimCE — v0.19 changelog](https://docs.manim.community/en/stable/changelog/0.19.0-changelog.html)
- [ManimCE — LICENSE (MIT)](https://github.com/ManimCommunity/manim/blob/main/LICENSE)
- [ManimCE — Examples](https://docs.manim.community/en/stable/examples.html)
- [Made with Manim](https://www.manim.community/awesome)
- [3b1b/videos — GitHub](https://github.com/3b1b/videos)
- [Processing 4 — GitHub](https://github.com/processing/processing4)
- [Processing 4 — Command Line wiki](https://github.com/processing/processing4/wiki/Command-Line)
- [Processing — Running without a Display](https://github.com/processing/processing/wiki/Running-without-a-Display)
- [Processing — saveFrame()](https://processing.org/reference/saveFrame_.html)

**Видео/примеры на YouTube**
- [How to Make a Kurzgesagt Video in 1200 Hours](https://www.youtube.com/watch?v=uFk0mgljtns)
- [Remotion — documentary-style reel (MoSidd)](https://www.youtube.com/watch?v=xOhh274Ayac)
- [Remotion — Vox-style motion graphics](https://www.youtube.com/watch?v=7wuYBfE131U)
- [HyperFrames — official code-only video](https://www.youtube.com/watch?v=Z2xK0L-YDb0)
- [HyperFrames — full tutorial](https://www.youtube.com/watch?v=iqb5Rd6KKr8)
- [Motion Canvas — Animating with Code](https://www.youtube.com/watch?v=WTUafAwrunE)
- [3Blue1Brown — How I animate 3Blue1Brown (Manim demo)](https://www.youtube.com/watch?v=rbu7Zu5X1zI)
- [Wendover — Oxford Union interview](https://www.youtube.com/watch?v=_q8k3qV8Aqg)
- [Business Casual — Why I'm Suing YouTube (chapter: How Are BC's 3-D Visuals Made?)](https://www.youtube.com/watch?v=4IaOeVgZ-wc)
- [Johnny Harris — how he writes videos (interview)](https://www.youtube.com/watch?v=zq4b96m1AvM)
- [Johnny Harris — How I Make My Maps](https://www.youtube.com/watch?v=GsojLuJpe_0)
- [Rive — interactive hero animation tutorial](https://www.youtube.com/watch?v=_s1zuX7hn_U)
- [Rive — Community files showcase](https://www.youtube.com/watch?v=xcGVzr4mRUY)
- [LottieFiles — LottieFiles Demo](https://www.youtube.com/watch?v=7oSTTCYFEO8)

**Легальные ассеты, FFmpeg, Ken Burns**
- [Pexels License](https://www.pexels.com/license/)
- [Pexels Terms of Service](https://www.pexels.com/terms-of-service)
- [Pexels Help — License](https://help.pexels.com/hc/en-us/articles/360042295174-What-is-the-license-of-the-photos-and-videos-on-Pexels)
- [Pixabay Content License](https://pixabay.com/service/license/)
- [Pixabay Terms](https://pixabay.com/service/terms)
- [Pixabay FAQ](https://pixabay.com/service/faq/)
- [FFmpeg — Legal / License](https://www.ffmpeg.org/legal.html)
- [FFmpeg filters — zoompan](https://ffmpeg.org/ffmpeg-filters.html#zoompan)
- [Ken Burns effect — Wikipedia](https://en.wikipedia.org/wiki/Ken_Burns_effect)
- [FFmpeg Ken Burns tutorial — mko.re](https://mko.re/blog/ken-burns-ffmpeg)
- [Bannerbear — Ken Burns with FFmpeg](https://www.bannerbear.com/blog/how-to-do-a-ken-burns-style-effect-with-ffmpeg)
- [ReelSDK — FFmpeg Ken Burns guide (jitter/upscale)](https://reelsdk.com/guides/ffmpeg-ken-burns)
- [FFmpegMicro — zoompan jitter guide](https://www.ffmpeg-micro.com/blog/ffmpeg-zoompan-filter-ken-burns-zoom-and-pan-without-the-jitter)

**Практика каналов и экономика**
- [Kurzgesagt — What we do / video process](https://kurzgesagt.org/what-we-do?visit=videos)
- [Kurzgesagt — How research and factchecking work](https://medium.com/@Kurzgesagt/how-research-and-factchecking-work-at-kurzgesagt-f5b239188255)
- [Kurzgesagt video transcript — Archive.org VTT](https://archive.org/download/kurzgesagt-archive-2022/How%20to%20Make%20a%20Kurzgesagt%20Video%20in%201200%20Hours%20%5BuFk0mgljtns%5D.en.vtt)
- [Wendover — Behind the Scenes at Wendover Productions (Nebula)](https://nebula.tv/videos/wendover-productions-behind-the-scenes-at-wendover-productions)
- [Wendover — AskWendover 2016 (Reddit)](https://www.reddit.com/r/WendoverProductions/comments/5dugll/askwendover_advice_for_total_beginners_trying_to/)
- [Wendover — Sam Denby AMA 2020 (Reddit)](https://www.reddit.com/r/watchnebula/comments/ge1zxm/sam_from_wendover_here_ama)
- [Publish Press — Staff Picks 2023: Sam Denby](https://publishpress.squarespace.com/staffpicks23-samdenby)
- [Nebula Studios](https://studios.nebula.tv/)
- [Business Casual — YouTube channel](https://www.youtube.com/@BusinessCasual)
- [Business Casual — Substack About](https://businesscasualhq.substack.com/about)
- [OutlierKit — Business Casual analysis](https://outlierkit.com/channel/businesscasual)
- [Influtrend — Business Casual overview](https://influtrend.com/youtube/businesscasual)
- [PolyMatter — Behind the Scenes](https://polymatter.yt/)
- [PolyMatter — Skillshare class](https://www.skillshare.com/en/classes/make-animated-youtube-videos/1143408374)
- [PolyMatter — Reddit workflow comment](https://www.reddit.com/r/PolyMatter/comments/jta2gk/hey_evan_so_you_first_record_your_script_and_then/)
- [aescripts — How Johnny Harris Makes Maps](https://aescripts.com/learn/post/how-johnny-harris-makes-maps)
- [Google Cloud Vertex AI — Pricing (Veo)](https://cloud.google.com/vertex-ai/generative-ai/pricing)
- [Google Cloud Model Garden — Pricing](https://cloud.google.com/model-garden/pricing)
- [OpenAI API — Pricing (image tokens)](https://developers.openai.com/api/docs/pricing)
- [Developers Digest — image/video API pricing (third-party estimate)](https://www.developersdigest.tech/blog/image-video-generation-api-pricing-2026)
- [Paper2Video — Remotion explainer workflow](https://github.com/Lunamos/paper2video)
- [narrated-video-kit — Chrome download size measurement](https://github.com/GoodHand-Off/narrated-video-kit)
