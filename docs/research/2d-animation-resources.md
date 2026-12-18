# 2D-анимация в видео-пайплайне: бесплатные и легальные инструменты, ассеты, паттерны и принципы

Дата сбора: 2026-12-18. Ветка: `track/animation-research`.
Это исследование и памятка по лицензиям/практикам, **не юридическая консультация**. Каждый
факт ниже сопровождается ссылкой на первоисточник; выводы и редакционные эвристики помечены
как **синтез**. В рамках задачи код, `tools/`, `lib/`, `skills/pipelines/` и ядро не менялись.

Фокус: оригинальная 2D-анимация для бизнес-эксплейнеров (kinetic typography, диаграммы,
переходы, метрики) и абстрактные 2D-метафоры для документалок.

## 0. Главные выводы

1. **«Бесплатно» ≠ «без обязательств».** CC0/public domain не требует атрибуции, но MIT/ISC/
   Apache 2.0 требуют сохранять copyright/license notice в исходниках и существенных копиях;
   Lottie Simple License — отдельная лицензия с share-alike-подобным условием для самих Files;
   GSAP — бесплатная, но не MIT-лицензия с запретом на no-code visual animation builders,
   конкурирующие с Webflow. См. разделы 1–4.
2. **Lottie как формат и плееры — открытые, но контент из маркетплейса лицензируется отдельно.**
   Спецификация Lottie — Community Specification License 1.0; `lottie-web` и `dotlottie-web` —
   MIT. Бесплатные публичные анимации LottieFiles — Lottie Simple License (коммерческое
   использование разрешено, атрибуция не обязательна, но производные и распространение Files
   должны оставаться под теми же условиями); премиальные — под своим premium license.
3. **Важная ловушка LottieFiles (данные на 10.11.2026):** использование **сервисов** LottieFiles
   (редактор/создание/кастомизация) на планах Starter и Individual **не разрешено для
   коммерческих работ**; коммерческое использование сервисов требует Team/Enterprise. При этом
   лицензия самих бесплатных публичных анимаций действует на любом плане. Для коммерческого
   видео лучше не зависеть от бесплатного веб-редактора LottieFiles: использовать оригинальную
   анимацию в коде/Remotion/HyperFrames или свободный редактор Glaxnimate (GPLv3+).
4. **Для оригинальной анимации safest-path — собственные векторы + CC0/public-domain или
   MIT/ISC/Apache-иконки с ведением notice-файла.** CC0-иллюстрации: Open Doodles, Open Peeps,
   Humaaans. Иконки: Lucide (ISC), Tabler/Phosphor/Heroicons/Feather/Iconoir/Bootstrap (MIT),
   Material Symbols/Carbon (Apache 2.0). Remix Icon с января 2026 — собственный Remix Icon
   License v1.0, а не Apache 2.0.
5. **AI-пайплайн должен учитывать ограничения на AI/ML и автоматизацию.** unDraw разрешает
   коммерческое использование без атрибуции, но **запрещает** использование ассетов для
   обучения/файнтюнинга/оценки AI/ML-моделей и автоматизированные способы массового
   скачивания/встраивания; Lordicon запрещает использовать иконки/метаданные для обучения
   AI/ML и автоматизированного копирования библиотеки. Такие источники не подходят для
   автоматического ingest в пайплайн без ручного/юридического контроля.
6. **Disney 12 принципов переносимы на kinetic typography и абстрактные метафоры, но с
   поправкой на читаемость и документальную достоверность.** Для текста главные ограничения —
   скорость чтения, hold-время, отсутствие стробинга (WCAG 2.3.1: не более 3 вспышек/с или
   ниже порога) и reduced-motion для веб-превью. Для документалки — принцип «сначала факт,
   потом метафора»: графика должна объяснять причинно-следственную связь, не подменять
   доказательство красивой абстракцией и не выбивать зрителя из эмоции сцены.

---

## 1. Lottie и LottieFiles: формат, плееры, лицензии анимаций

### 1.1 Формат и открытые реализации

- **Lottie** — JSON-формат для анимированной векторной графики; формальная спецификация
  опубликована Lottie Animation Community: [Lottie Specs 1.0](https://lottie.github.io/lottie-spec/1.0/).
  Спецификация в репозитории `lottie/lottie-spec` распространяется под **Community
  Specification License 1.0** (атрибуция Working Group требуется для производных от
  спецификации, но не для реализаций): [Lottie Specs — License](https://lottie.github.io/lottie-spec/latest/governance/License).
- **dotLottie (`.lottie`)** — открытый контейнер-архив для одной или нескольких Lottie-анимаций
  и ресурсов; спецификация: [dotLottie Spec 1.0](https://dotlottie.io/spec/1.0).
- **`lottie-web`** — MIT, рендерер SVG/Canvas/HTML для веба; метод
  `goToAndStop(value, isFrame)` позволяет детерминированно выставлять кадр/время, а
  `setSubframe(false)` — уважать исходный fps анимации. В README прямо указано, что
  image sequences, видео и **аудио не поддерживаются**: [airbnb/lottie-web](https://github.com/airbnb/lottie-web),
  [LICENSE.md](https://github.com/airbnb/lottie-web/blob/master/LICENSE.md).
- **`dotlottie-web`** — MIT, веб-плеер для Lottie/dotLottie на Rust+WASM: [LottieFiles/dotlottie-web](https://github.com/LottieFiles/dotlottie-web).
- **Практический вывод для видео-пайплайна (синтез):** Lottie — визуальный слой. Для
  offline-рендера в видео не полагаться на `requestAnimationFrame`/`autoplay`; выставлять
  кадры покадрово (`goToAndStop(frame, true)` или эквивалент в целевом рантайме), рендерить
  кадры в последовательность и отдельно муксить звук/озвучку. Проверять поддержку фич
  конкретным плеером: `lottie-web` не поддерживает видео/аудио и image sequences, а
  интерактивные/некоторые продвинутые фичи могут вести себя по-разному в разных рантаймах.

### 1.2 Лицензии анимаций LottieFiles

- **Бесплатные публичные анимации** на LottieFiles покрываются
  [Lottie Simple License (FL 9.13.21)](https://lottiefiles.com/page/license). Ключевые условия
  первоисточника:
  - разрешено скачивать, воспроизводить, модифицировать, публиковать, распространять,
    публично показывать и исполнять Files, **включая коммерческие цели**;
  - любое отображение/публикация/исполнение/распространение Files должно содержать и быть
    subject to тем же условиям; модификации считаются производными и должны распространяться
    на тех же условиях;
  - нельзя навязывать дополнительные ограничения или технические меры защиты;
  - запрещено собирать/компилировать Files с LottieFiles для воспроизведения или разработки
    похожего/конкурирующего сервиса;
  - атрибуция автора **не обязательна**, но приветствуется; если указана — должна быть видна
    конечному пользователю;
  - ПО предоставляется «as is», без гарантий.
- **Премиальные анимации** приходят со своим premium license, который разрешает коммерческое
  использование; лицензии библиотеки применяются на любом плане: [LottieFiles Help:
  Commercial Use of LottieFiles Services](https://help.lottiefiles.com/commercial-use-guide)
  (обновлено 10.11.2026).
- **Сервисы LottieFiles:** на планах **Starter и Individual коммерческое использование
  сервисов LottieFiles запрещено** (работы, созданные/отредактированные/кастомизированные с
  помощью сервисов для рекламы, продажи, монетизируемого контента, корпоративных материалов,
  broadcast/streaming, клиентских работ); коммерческое использование сервисов разрешено
  только на **Team/Enterprise**: [Commercial Use of LottieFiles Services](https://help.lottiefiles.com/commercial-use-guide).
  При этом лицензии самих анимаций (LSL для бесплатных, premium для премиальных) действуют
  отдельно на любом плане.

**Из этого следуют практические правила (синтез, не юридическое заключение):**

- Бесплатную публичную Lottie-анимацию можно использовать в коммерческом видео, если
  соблюдены условия LSL; но из-за требования «same terms» и запрета на compilation для
  клиентских проектов с требованием исключительных прав/закрытой лицензии безопаснее
  заменять её на **оригинальную анимацию** или ассеты CC0/MIT/ISC. Если LSL-анимация
  используется — фиксировать URL, автора, дату скачивания, текст LSL и не собирать коллекцию
  Files в продукт, похожий на библиотеку анимаций.
- Не использовать бесплатный редактор/сервисы LottieFiles (Starter/Individual) для
  коммерческого клиентского видео; для коммерческого использования сервисов нужен Team/
  Enterprise.
- Проверять каждую анимацию отдельно: «бесплатная» карточка может содержать бренд-логотипы,
  узнаваемых персонажей или иные третьи права; LSL покрывает авторские права на File, но не
  отменяет права на товарные знаки/изображения людей (общее правило, см. также
  [OpenMontage: source-material-guide](source-material-guide.md)).

### 1.3 Чем легально и бесплатно создавать собственную Lottie-анимацию

| Инструмент | Лицензия/условия | Что даёт | Ограничения/замечания |
|---|---|---|---|
| **Glaxnimate** | GPLv3+ (KDE); исходники на GitHub/KDE GitLab | Бесплатный кросс-платформенный векторный редактор: Lottie, Animated GIF/WebP, Animated SVG, Python-скрипты/плагины | GPL — это лицензия самого редактора; собственные созданные ассеты не обязаны быть GPL. Проверить, не встраивается ли редактор в распространяемый продукт как библиотека. [Glaxnimate](https://glaxnimate.org/), [KDE/glaxnimate](https://github.com/KDE/glaxnimate) |
| **Код/SVG + рантайм** (Remotion primitives, Motion, GSAP, HyperFrames) | Зависит от библиотеки (см. раздел 3) | Оригинальная анимация без импорта чужих Lottie-файлов; полный контроль над текстом/цветами/структурой | Если нужен именно файл `.lottie/.json` для внешнего плеера, потребуется генерация Lottie или экспорт из редактора; проверять лицензию сторонних ассетов, из которых собрана графика |
| **After Effects + Bodymovin** | After Effects — платный продукт Adobe; плагин Bodymovin/`lottie-web` — MIT | Стандартный индустриальный путь экспорта Lottie | Не «бесплатный стек»: лицензия After Effects оплачивается отдельно. Для полностью бесплатного пути — Glaxnimate или код. [lottie-web](https://github.com/airbnb/lottie-web) |
| **Lottielab** | Freemium: Free — unlimited files, import Figma, export GIF/MP4; экспорт Lottie, HD/4K видео — Pro | Онлайн-редактор с бесплатным экспортом GIF/MP4 | Lottie-экспорт требует Pro; условия коммерческого использования/вотермарки проверять на дату использования. [Lottielab Pricing](https://lottielab.com/pricing) |
| **LottieFiles Editor/сервисы** | Starter/Individual: коммерческое использование сервисов запрещено; Team/Enterprise — разрешено | Хостинг/редактор/плагины LottieFiles | Для коммерческого видео на бесплатном плане не использовать; см. [Commercial Use of LottieFiles Services](https://help.lottiefiles.com/commercial-use-guide) |
| **SVGator** | Free: только статические SVG; анимированные экспорты (SVG/Lottie/GIF/видео) — платные планы Starter/Pro | Онлайн-редактор SVG/Lottie | Не бесплатный инструмент для анимированного экспорта. [SVGator Pricing](https://svgator.com/pricing) |

### 1.4 Rive как альтернатива для интерактивной/сложной 2D-анимации

- Официальные рантаймы Rive — **MIT**, бесплатны для коммерческих приложений: [Rive
  Runtimes — Getting Started](https://rive.app/docs/runtimes/getting-started).
- Файлы Rive Marketplace распространяются под **CC BY 4.0** (нужна атрибуция): [Rive
  Marketplace Overview](https://rive.app/docs/community/marketplace-overview).
- Редактор и CLI: Free-план включает редактор и CLI с безлимитными локальными сборками, но
  **бесплатные экспорты воспроизводят splash screen Rive**; планы Cadet/Voyager/Enterprise
  снимают splash и добавляют лимиты/команду. Для offline-видео это не основной бесплатный
  путь; если использовать Rive — проверить, попадает ли splash в рендер, и учитывать
  лицензию/план: [Rive Pricing](https://rive.app/pricing).

---

## 2. Framer Motion / Motion и GSAP: лицензии и паттерны для бизнес-эксплейнеров

### 2.1 Лицензии

- **Motion (ранее Framer Motion)** — MIT, бесплатно для коммерческого использования при
  сохранении copyright/license notice: [motiondivision/motion](https://github.com/motiondivision/motion),
  [Motion docs](https://motion.dev/docs/react-animation).
- **GSAP** — с версии 3.13 (29.04.2025) весь тулкит, включая бывшие Club-плагины
  (`SplitText`, `MorphSVG`, `DrawSVG`, `MotionPath`, `Flip`, `ScrollTrigger` и др.), бесплатен,
  в том числе для коммерческого использования: [GSAP 3.13 release](https://gsap.com/blog/3-13).
  Но это **не MIT/OSS-лицензия**, а собственный «Standard "No Charge" GSAP License»:
  - разрешено коммерческое использование на сайтах/в приложениях/цифровых интерфейсах;
  - **запрещено** использовать GSAP в no-code/no-code-like инструментах для визуального
    создания анимаций, которые конкурируют с Webflow visual animation capabilities;
  - нельзя удалять проприетарные уведомления/брендинг, нельзя reverse-engineer для создания
    конкурирующих продуктов;
  - в FAQ прямо сказано, что **AI-сгенерированный GSAP-код не является Prohibited Use**:
    [GSAP Standard License](https://gsap.com/community/standard-license/).
  - npm-метаданные пакета также указывают `license: "Standard 'no charge' license"`:
    [gsap@3.15.1](https://registry.npmjs.org/gsap/latest).
- **Смежная ловушка рантайма — Remotion** (используется в OpenMontage): лицензия не MIT.
  Free License разрешена частным лицам и компаниям **до 3 человек**; для остальных нужна
  Company License, а для автоматизированных video-продуктов/пакетного рендера действует
  тариф «Remotion for Automators» ($0.01/рендер, минимум $100/мес) либо Creator-места:
  [Remotion Licensing](https://remotion.dev/license). Это не относится к Motion/GSAP, но
  критично для легальности коммерческого видео-пайплайна в целом; лицензия HyperFrames в
  этом исследовании не оценивалась.

### 2.2 Паттерны Motion для бизнес-эксплейнеров

Официальные возможности и их применение (ссылки на docs Motion):

| Паттерн | Что даёт | Где уместен в бизнес-эксплейнере |
|---|---|---|
| `variants` + `stagger`/`delayChildren` + `when` | Декларативная оркестрация группы элементов: список/сетка появляются последовательно, родитель управляет детьми | Пошаговые списки, этапы процесса, преимущества, сравнение «было/стало», появление KPI-карточек |
| `transition` (`tween`/`spring`, `duration`, `bounce`, `stiffness`, `damping`, `mass`, `visualDuration`) | Единый контроль тайминга/инерции; пружины для «живых» акцентов, tween для точных синхронизаций с VO | Пружины — для карточек/акцентов; tween/easing — для синхронизации с озвучкой и диаграммами |
| `AnimatePresence` + `exit` | Анимированное удаление из DOM | Смена шагов, закрытие панелей, переходы между состояниями продукта |
| `layout` / `layoutId` | Автоанимация layout-изменений и shared-element переходы через transform | Переход «карточка → крупный график», перестройка сетки, сравнение сценариев |
| `arc()` в `transition.path` | Изгиб траектории движения | Перемещение плашки/иконки между узлами процесса, «перетекание» метрики в график |
| SVG `pathLength` / `pathOffset` / анимация атрибутов | Рисование линии по пути, анимация SVG-атрибутов, viewBox | Построение графика/схемы, «прорисовка» иконки, zoom по диаграмме |
| `MotionConfig reducedMotion="user"` / `useReducedMotion` | Автоотключение transform/layout-анимаций, сохранение opacity/цвета; ручной fallback | Веб-превью/интерактивные эксплейнеры; для видео — QA-ориентир на менее агрессивную альтернативу |

Источники: [React animation](https://motion.dev/docs/react-animation),
[Transitions](https://motion.dev/docs/react-transitions),
[Layout animations](https://motion.dev/docs/react-layout-animations),
[SVG animation](https://motion.dev/docs/react-svg-animation),
[Accessibility / reduced motion](https://motion.dev/docs/react-accessibility).

**Практика для видео (синтез):** в Remotion важна детерминированность — Motion-анимации
должны быть привязаны к кадру/времени (не к реальному таймеру). Простые fade/slide/scale
лучше делать примитивами Remotion; Motion — когда нужен богатый layout/shared-element/
variants-паттерн или React-состояние.

### 2.3 Паттерны GSAP для бизнес-эксплейнеров

| Паттерн/плагин | Что даёт (по официальной документации) | Применение | Важные ограничения |
|---|---|---|---|
| Timeline + position parameter | Точная временная шкала, вложенные последовательности, `seek()`/`progress()` | Сцена эксплейнера: заголовок → диаграмма → вывод; синхронизация с VO | Для offline-рендера не запускать rAF-цикл; использовать paused timeline/seek (см. внутренний `skills/meta/animation-runtime-selector.md`) |
| `stagger` (`each`/`amount`/`from`/`grid`/`ease`) | Последовательное появление элементов, в т.ч. из центра/края/grid | Списки, сетки иконок, волны по столбцам диаграммы | Не превращать каждый список в «карусель»: motion должен иметь смысл (см. Carbon ниже) |
| **SplitText** | Разбивает HTML-текст на chars/words/lines; `mask` для reveal, `autoSplit`, `onSplit`, встроенная ARIA-разметка | Kinetic typography: строчный/словесный/посимвольный reveal, emphasis | Не для SVG `<text>`; splitting chars теряет kerning (совет документации — `font-kerning: none`); не разбивать тысячи элементов; ждать загрузки шрифтов/`document.fonts.ready`; `mask` — только один тип (lines/words/chars) |
| **DrawSVG** | Прогрессивно рисует/прячет **stroke** у path/line/polyline/polygon/rect/ellipse через `stroke-dashoffset/dasharray` | Прорисовка схем, линий графика, контуров иконок, underline | Не анимирует fill; на сложных multi-segment path лучше разбить путь; Firefox-баг с длиной пути — допустим небольшой overshoot |
| **MorphSVG** | Морфинг SVG `<path>` по `d`, даже при разном числе/типе точек; `shapeIndex`, `type`, `smooth`, `render` | Превращение иконки/метафоры (например, «завод → деньги → график»), morph диаграмм | Только path/polyline/polygon (другие фигуры конвертируются через `convertToPath`); подбирать `shapeIndex`; сложные морфы могут требовать precompile |
| **MotionPath** | Движение объекта вдоль SVG path/массива координат, `autoRotate`, `align`, `start/end` | Поток денег/товара по схеме, стрелка по этапам процесса, «камера» по маршруту | `align` рассчитывается на старте и не адаптируется к resize; для видео задавать фиксированный кадр/композицию |
| **gsap.matchMedia()** | Контекст с media queries; автоматический revert; поддержка `prefers-reduced-motion` | Адаптивные веб-версии и доступное reduced-motion поведение | Для видео не заменяет ручную проверку контраста/вспышек |

Источники: [SplitText](https://gsap.com/docs/v3/Plugins/SplitText/),
[DrawSVG](https://gsap.com/docs/v3/Plugins/DrawSVGPlugin/),
[MorphSVG](https://gsap.com/docs/v3/Plugins/MorphSVGPlugin/),
[MotionPath](https://gsap.com/docs/v3/Plugins/MotionPathPlugin/),
[Staggers](https://gsap.com/resources/getting-started/Staggers),
[gsap.matchMedia()](https://gsap.com/docs/v3/GSAP/gsap.matchMedia()).

### 2.4 Как выбрать инструмент (сводка)

| Задача | Рекомендуемый базовый путь | Почему |
|---|---|---|
| Fade/slide/scale, простой count-up, синхронизация с кадром | Remotion primitives (`interpolate`, `spring`, `Sequence`) | Минимум зависимостей, детерминированность |
| React-состояния, layout/shared-element переходы, variants-оркестрация, reduced-motion в вебе | Motion (`motion/react`, MIT) | Декларативно, сильные layout/variants API |
| Кинетическая типографика со SplitText/mask, SVG line draw, morph, движение по пути, кастомные easing | GSAP 3.13+ (Standard License) в paused/seek-режиме | Готовые специализированные плагины; но проверить запрет на no-code visual builders |
| Внешняя векторная анимация, готовая Lottie-сцена | `lottie-web`/`dotlottie-web` (MIT) + покадровый seek; ассет только с проверенной лицензией | Открытый формат/плееры; лицензия контента отдельно |
| Полностью бесплатное создание собственной Lottie | Glaxnimate (GPLv3+) или оригинальная анимация в коде/рантайме | Нет платного редактора и нет ограничений LottieFiles Free-плана на коммерческое использование сервисов |
| Интерактивные/игровые 2D-сцены с состояними | Rive (рантайм MIT; редактор/экспорт по плану) | Сильные state machines, но free-экспорт со splash; проверять сценарий видео отдельно |

---

## 3. Готовые open-source иконки, иллюстрации и анимированные SVG

### 3.1 Иконки: проверенные лицензии (по состоянию на 2026-12-18)

| Набор | Лицензия | Сильные стороны/стиль | Что помнить |
|---|---|---|---|
| **Lucide** | ISC (часть иконок — MIT как производные Feather) | Большой набор, 24px stroke, единый современный стиль | Сохранять notice; часть иконок имеет Feather MIT-условия: [Lucide License](https://lucide.dev/license) |
| **Feather** | MIT | Минималистичные 24px stroke-иконки | Небольшой набор; Lucide — фактический наследник/расширение: [feathericons/feather](https://github.com/feathericons/feather) |
| **Tabler Icons** | MIT | Очень широкий набор, 24×24, 2px stroke, хорошо для UI/бизнес-схем | Копирайт-нотис в исходниках/существенных копиях: [tabler/tabler-icons](https://github.com/tabler/tabler-icons) |
| **Phosphor Icons** | MIT | Несколько весов (thin/light/regular/bold/fill/duotone), гибкая стилизация | Не смешивать веса в одной сцене без причины: [phosphor-icons/core](https://github.com/phosphor-icons/core) |
| **Heroicons** | MIT | Outline/solid/mini, Tailwind-экосистема | Компактный набор, хорош для UI-паттернов: [tailwindlabs/heroicons](https://github.com/tailwindlabs/heroicons) |
| **Iconoir** | MIT | Большой набор line-иконок, редакционный стиль | Проверять единообразие с другими наборами: [iconoir-icons/iconoir](https://github.com/iconoir-icons/iconoir) |
| **Bootstrap Icons** | MIT | Практичные UI-иконки | Не путать с бренд-логотипами: [twbs/icons](https://github.com/twbs/icons) |
| **Material Symbols / Material Icons** | Apache 2.0 | Официальный набор Google, несколько стилей/заливок | Сохранять LICENSE/NOTICE, указывать изменения при распространении: [google/material-design-icons](https://github.com/google/material-design-icons) |
| **Carbon Icons** | Apache 2.0 | Корпоративный/IBM-стиль, продуктовая иконографика | Apache notice: [carbon-design-system/carbon](https://github.com/carbon-design-system/carbon) |
| **Remix Icon** | **Remix Icon License v1.0** (с января 2026; не Apache 2.0) | Большой набор, коммерческое использование разрешено | Собственная лицензия: нельзя продавать как standalone icon pack, нельзя делать конкурирующий icon set, нельзя использовать как логотип/бренд-идентичность; для бренд-иконок — только репрезентация соответствующего бренда. Сохранять notices при распространении библиотеки/существенной части: [Remix Icon License](https://github.com/Remix-Design/RemixIcon/blob/master/License) |
| **Simple Icons** | CC0 1.0 | SVG бренд-логотипов | CC0 снимает copyright на SVG, но **не даёт прав на товарные знаки/бренды**; использовать только для номинативного обозначения/редакционной ссылки и не выдавать за свой бренд: [Simple Icons License](https://github.com/simple-icons/simple-icons/blob/develop/LICENSE.md) |

**Общее правило (синтез):** MIT/ISC/Apache не означают «без копирайта» — нужны notice-файлы
в исходниках/проекте и, при распространении библиотек, текст лицензии. Для финального видео
безопаснее вести `NOTICE`/credits в артефактах проекта; для CC0 атрибуция не требуется, но
проверять товарные знаки и права на изображение людей/персонажей.

### 3.2 Бесплатные иллюстрации и персонажи

| Набор | Лицензия | Коммерческое использование | Ограничения/примечания |
|---|---|---|---|
| **Open Doodles** (Pablo Stanley) | CC0 1.0 | Да, без атрибуции | Официально: «Free for Commercial and Personal Use. No need to credit, license, or anything» + CC0 badge: [Open Doodles](https://www.opendoodles.com/) |
| **Open Peeps** (Pablo Stanley) | CC0 1.0 | Да, без атрибуции | Микс-компоненты людей/поз/эмоций; библиотека в public domain: [Open Peeps](https://www.openpeeps.com/) |
| **Humaaans** (Pablo Stanley) | CC0 1.0 | Да, без атрибуции | Mix-and-match людей/одежды/поз: [Humaaans](https://www.humaaans.com/) |
| **unDraw** | Собственная лицензия unDraw | Да, без атрибуции | **Нельзя** компилировать/распространять паками, автоматизированно скачивать/встраивать/скрапить без согласия; **запрещено** использовать для обучения/файнтюнинга/оценки AI/ML и автоматизированной обработки для AI/ML. Для AI-пайплайна — не автоматизировать ingest; знаки брендов в сценах — товарные знаки владельцев: [unDraw License](https://undraw.co/license) |

### 3.3 Анимированные иконки и SVG-анимации

- **Line MD (Material Line Icons)** — MIT, анимированные SVG-иконки в нескольких форматах
  (SVG-анимации/CSS/покадрово), автор Vjacheslav Trushkin: [cyberalien/line-md](https://github.com/cyberalien/line-md).
  Хороший вариант для бесплатных оригинальных анимированных иконок при сохранении MIT notice.
- **LottieFiles free public animations** — Lottie Simple License (см. раздел 1.2):
  коммерчески допустимо, но с условиями same-terms/без компиляции; не путать с платными
  анимациями и не использовать бесплатный редактор LottieFiles для коммерческого сервиса.
- **Rive Marketplace** — файлы под CC BY 4.0 (атрибуция обязательна); рантаймы MIT, но
  free-экспорт со splash: [Rive Marketplace Overview](https://rive.app/docs/community/marketplace-overview),
  [Rive Pricing](https://rive.app/pricing).
- **Lordicon (free)** — лицензия основана на CC BY-ND 4.0 с модификациями: коммерческое
  использование разрешено, **атрибуция обязательна**, доступно ~20% библиотеки; запрещено
  выдавать за standalone-файлы/пак, использовать как ядро продукта, обучать AI/ML, массово
  скачивать/копировать библиотеку. ND-основа означает ограничения на производные — для
  оригинальной переработки анимации плохой выбор; на дату 2026-12-18 действует версия
  лицензии v2026-12-09 (новая версия публикуется с эффектом с 01.01.2027 — перепроверять):
  [Lordicon Licenses](https://lordicon.com/licenses),
  [Lordicon Free License](https://lordicon.com/docs/license/free).
- **SVGator free** — анимированного экспорта на Free нет (только статический SVG); Starter/
  Pro платные: [SVGator Pricing](https://svgator.com/pricing). Не включать в бесплатный путь.
- **Открытые JS-библиотеки для оригинальной SVG-анимации** (лицензии проверены по
  репозиториям): `anime.js` — MIT ([juliangarnier/anime](https://github.com/juliangarnier/anime)),
  `Vivus` — MIT ([maxwellito/vivus](https://github.com/maxwellito/vivus)),
  `SVG.js` — MIT ([svgdotjs/svg.js](https://github.com/svgdotjs/svg.js)),
  Motion — MIT, GSAP — Standard License. Для OpenMontage уже есть слой GSAP/Motion/Remotion;
  отдельные библиотеки имеют смысл только если их API реально закрывает задачу.

### 3.4 «Без копирайта» — что это значит на практике (синтез)

- **CC0/public domain** — автор отказался от прав (насколько позволяет закон); атрибуция не
  требуется, но товарные знаки, права на образ человека и моральные права могут сохраняться.
- **MIT/ISC/Apache 2.0** — свободные лицензии с условием сохранения notice; Apache 2.0 также
  требует отмечать изменения и содержит патентную оговорку.
- **CC BY / CC BY-ND** — требуют атрибуции; ND запрещает распространение производных
  (для Lordicon free это ограничивает переработку анимации).
- **Lottie Simple License / Remix Icon License / GSAP Standard License / unDraw License** —
  собственные условия; их нужно читать целиком и хранить копию/дату версии, а не
  экстраполировать с «open-source» на «делай что хочешь».

---

## 4. Motion principles (Disney 12) для kinetic typography и абстрактных 2D-метафор

### 4.1 Первоисточник и список принципов

12 принципов анимации сформулированы Олли Джонстоном и Фрэнком Томасом в книге *The Illusion
of Life: Disney Animation* (1981) на основе практики Disney 1930-х: [Adobe: Understanding the
12 principles of animation](https://www.adobe.com/uk/creativecloud/animation/discover/principles-of-animation.html).
Список (по Adobe): squash & stretch; anticipation; staging; straight ahead action / pose to
pose; follow through & overlapping action; ease in/ease out (slow in/slow out); arcs;
secondary action; timing; exaggeration; solid drawing; appeal.

### 4.2 Перенос на kinetic typography (синтез на основе первоисточников)

| Принцип | Как применять к тексту/титрам (не к персонажу) | Риски/границы |
|---|---|---|
| Squash & stretch | Лёгкое сжатие/растяжение плашки или строки при «ударе»/появлении, сохраняя площадь/читаемость; для текста — очень умеренно | На длинных строках деформация ухудшает читаемость; не искажать логотипы/цифры |
| Anticipation | Короткий контр-движение/подскок перед главным появлением ключевого слова или панели | Не тратить на anticipation больше, чем на само чтение |
| Staging | Одна смысловая единица/фраза в фокусе; фон/второстепенные элементы приглушены; ничего лишнего в кадре | Не бороться за внимание с озвучкой и графиком |
| Straight ahead / pose to pose | Pose-to-pose для синхронизации с VO/битами; straight-ahead — для органичных акцентов/частиц | Для инфографики pose-to-pose предсказуемее и проще проверять по кадрам |
| Follow through & overlap | Задержка на 1–3 кадра у подчёркивания/акцента/тени; вложенные элементы приходят с микро-задержкой | Суммарные задержки не должны съедать hold-время |
| Slow in / slow out | Easing на входе/выходе; для интерфейсного/делового motion — «productive» кривые, для эмоциональных акцентов — «expressive» | Линейное движение выглядит механически; но перебор с bounce делает корпоративный эксплейнер инфантильным (см. Carbon ниже) |
| Arcs | Дуговые траектории для перелета плашек/иконок между узлами; не для каждой строки подряд | Траектория не должна пересекать текст/график в момент чтения |
| Secondary action | Подчёркивание ключевого слова, лёгкая пульсация маркера, появление соединительной линии/стрелки после основного действия | Вторичное не должно спорить с главным; иначе это шум |
| Timing | Ритм привязан к речи/битам; у ключевых фраз есть пауза на чтение; быстрые серии — только для коротких акцентов | Скорость чтения важнее «красоты»; см. исследование ниже и WCAG по вспышкам |
| Exaggeration | Усиление акцента: масштаб/цвет/толщина/подложка для ключевого слова или цифры | Не искажать факты и не делать нечитаемый контраст; медицинские/финансовые дисклеймеры не анимировать агрессивно |
| Solid drawing | Типографская дисциплина: сетка, поля, кернинг, контраст, consistent stroke width, безопасные зоны | Особенно важно при русском тексте/длинных словах: проверять переносы и ширину строк |
| Appeal | Единый визуальный язык, приятные пропорции, характерная типографика/палитра, аккуратный ритм | Appeal не равен украшательствам; для документалки — соответствие тону фильма |

Дополнительные опоры:

- **Внимание и читаемость.** Эксперимент с айтрекингом (Kuraitytė, Bessemans, Nuyts, Visible
  Language 54(1–2), 2020) сравнивал подвиды kinetic typography с serial presentation и выявил
  значимые различия длительности фиксации для Fluid Typography vs Serial Presentation;
  результат — отправная точка для понимания внимания, а не готовый норматив таймингов:
  [Impact of Kinetic Typography on Readers' Attention](https://journals.uc.edu/index.php/vl/article/view/4632).
  **Вывод (синтез):** проверять каждый тип анимации на реальной скорости чтения; не
  переносить выразительность с короткого заголовка на длинный текст.
- **Productive vs expressive motion.** IBM Carbon различает *productive* (эффективно,
  ненавязчиво, для фокуса на задаче) и *expressive* (заметно, эмоционально, для значимых
  моментов) motion; даёт кривые standard/entrance/exit и шкалу длительностей (fast 70–110ms,
  moderate 150–240ms, slow 400–700ms), а также правило: чем больше расстояние/масштаб, тем
  длиннее анимация: [Carbon Motion Overview](https://carbondesignsystem.com/building-blocks/foundations/motion/overview/).
  **Синтез:** в бизнес-эксплейнере база — productive motion; expressive — 1–3 акцента на
  смысловые повороты, а не каждый слайд.
- **Accessibility motion.** Для веб-превью/интерактивных версий: Motion
  `MotionConfig reducedMotion="user"`/`useReducedMotion` отключает transform/layout и
  оставляет opacity ([Motion Accessibility](https://motion.dev/docs/react-accessibility));
  GSAP `matchMedia()` умеет `prefers-reduced-motion` ([GSAP matchMedia](https://gsap.com/docs/v3/GSAP/gsap.matchMedia())).
- **Фотосенситивная безопасность.** WCAG 2.2 SC 2.3.1: контент не должен содержать вспышек
  чаще 3 раз в секунду, либо вспышка должна быть ниже general/red flash thresholds; описание
  включает пороги по яркости/площади и особую чувствительность к насыщенному красному:
  [Understanding SC 2.3.1](https://w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold).
  Для видео это применять как ориентир к монтажу/анимации (быстрые вспышки, стробоскопы,
  резкие инверсии фона), даже если норма формально сформулирована для web-страниц.

### 4.3 Абстрактные 2D-метафоры для документалок: что говорят практики

- **Анимация как способ говорить об абстрактном/субъективном.** IDA: анимация и «abstract and
  connotative forms» давно используются в документалистике; она позволяет работать с
  памятью, сновидениями, эмоциями и субъективным опытом, а также закрывать дефицит
  архивного материала. В материале приведены примеры «Chicago 10», «Waltz with Bashir»,
  «Operation Homecoming»: режиссёр Ричард Роббинс отмечает, что буквальные репрезентации
  насилия могут отвлекать, тогда как абстрактные/графические образы позволяют звучать
  голосу героя; анимация также сигнализирует зрителю «это не реальная съёмка» и делает
  свидетельство прозрачным: [When Documentaries Get Graphic: Animation Meets Actuality](https://documentary.org/feature/when-documentaries-get-graphic-animation-meets-actuality).
- **Простота и уменьшение.** IDA «5 Tips for Using Graphics in Your Documentary» (по панели с
  участниками *Inequality for All* и *Blackfish*): привлекать графику/анимацию на стадии
  rough cut, доверять художнику/дизайнеру, обсуждать бюджет заранее, **упрощать концепцию**
  («reduce and reduce», пример — объяснить Гегеля за 30 секунд), работать с roughs. Авторы
  советуют сводить идею к самым простым и иконическим элементам: [5 Tips for Using Graphics
  in Your Documentary](https://documentary.org/blog/5-tips-using-graphics-your-documentary).
- **Правдивость и встроенность в фильм.** Filmmaker Magazine о data visualization в
  документальном кино (2014): «Every single pixel should testify directly to content»
  (Эдвард Тафти); главный вопрос — хорошие/точные данные, а графика должна быть частью
  фильма, а не «перерывом»; дизайнеры подчёркивают важность хореографии движения, соответствия
  стилю и эмоции сцены. Примеры: *Mission Blue* (сжатие кадра до текста/тьмы), *Rebel, María*
  (оживление текста мемуаров и документов), *Life Itself* (слои анимированных e-mail поверх
  видео). Источник: [Charting the Course: Data Visualization in Documentary Film](https://filmmakermagazine.com/87983-charting-the-course-data-visualization-in-documentary-film/).
- **Визуалы + наррация как complement.** Motionographer о Джонатане Джарвисе и «How the Economic
  Machine Works»: motion design вынуждает к дистилляции; простые графические «персонажи»
  представляют концепты, а важны **отношения** между ними («this-makes-that-happen»), не
  детали персонажей; визуал держит детали ясными, а наррация — большую картину:
  [Jonathan Jarvis and Ray Dalio: How the Economic Machine Works](https://dev.motionographer.com/2013/10/17/jonathan-jarvis-and-ray-dalio-how-the-economic-machine-works).
- **Метафора через материал/текстуру.** Разбор *Little Empty Boxes*: коллажная анимация с
  состаренными текстурами, вырезанными фрагментами и текучим движением превращает горе,
  надежду и фрагментарную память в визуальные метафоры; рукотворная эстетика удерживает
  историю в человеческом масштабе: [BlinkMyBrain | Little Empty Boxes](https://motionographer.com/quickie/blinkmybrain-little-empty-boxes).

### 4.4 Рабочие правила для документальной абстрактной 2D-метафоры (синтез)

1. **Сначала факт/источник, потом метафора.** Абстракция должна объяснять уже проверенную
   причинно-следственную связь или документированное свидетельство; не выдумывать данные/
   цитаты ради красивой схемы (ср. Filmmaker Magazine/Тафти).
2. **Одна причинная связь на beat.** Простая иконическая метафора лучше перегруженной
   инфографики; уменьшать до сути (IDA, Motionographer).
3. **Метафора публично расшифровывается.** Зритель должен за 1–2 движения понять, что во что
   превращается/откуда течет; если нужна легенда длиннее фразы — метафора не работает
   (синтез на основе Jarvis/IDA).
4. **Визуал дополняет наррацию, а не дублирует её.** Narration держит контекст, графика —
   отношения/детали; не перегружать экран текстом одновременно с озвучкой (Jarvis).
5. **Стиль метафоры — из фильма, а не из шаблона.** Текстура, палитра, типографика, характер
   движения наследуются из архивных материалов/съёмки; «деловой» глянец поверх личной истории
   выглядит чужеродно (Filmmaker Magazine, Little Empty Boxes).
6. **Читаемость и пауза.** Даже документальная графика должна давать время прочитать
   подписи/цифры и не мерцать (WCAG 2.3.1 + исследование kinetic typography); особенно это
   важно для имён, дат и цифр.
7. **Прозрачность.** Если графика реконструирует/иллюстрирует гипотезу, подписывать это
   визуально/словами; не имитировать архивный документ как подлинный (синтез; ср. IDA о
   прозрачности анимации).

---

## 5. Быстрый чек-лист легального 2D-анимационного ассета

- [ ] Источник, автор, URL, дата скачивания и лицензия зафиксированы.
- [ ] Лицензия проверена на дату использования; сохранена копия/ссылка на версию лицензии.
- [ ] Для MIT/ISC/Apache/CC BY: понятно, где будет notice/attribution (исходники, credits,
  описание видео).
- [ ] Для LSL: не собираем библиотеку/конкурирующий сервис; проверяем требование same terms
  к Files/производным; при исключительных правах заказчика — не используем.
- [ ] Для LottieFiles-сервисов: план Team/Enterprise, если работа коммерческая и создаётся/
  редактируется в сервисе.
- [ ] Для unDraw/Lordicon и подобных: нет нарушения AI/ML/automation/ND-ограничений.
- [ ] Товарные знаки, бренд-логотипы, узнаваемые люди/персонажи проверены отдельно от
  copyright-лицензии; бренд-иконки не используются как собственный логотип.
- [ ] Проверка вспышек/стробинга (ориентир WCAG 2.3.1), читаемости и reduced-motion (для
  веб-превью).
- [ ] Lottie/видео: покадровый детерминированный seek; звук отдельно; проверен рендер
  финального кадра.

---

## 6. Источники

Все ссылки проверялись на доступность 2026-12-18.

**Lottie / LottieFiles / анимационные редакторы**
- [Lottie Specs 1.0](https://lottie.github.io/lottie-spec/1.0/)
- [Lottie Specs — License](https://lottie.github.io/lottie-spec/latest/governance/License)
- [dotLottie Spec 1.0](https://dotlottie.io/spec/1.0)
- [Lottie Simple License](https://lottiefiles.com/page/license)
- [LottieFiles Help — Commercial Use of LottieFiles Services](https://help.lottiefiles.com/commercial-use-guide)
- [airbnb/lottie-web](https://github.com/airbnb/lottie-web)
- [LottieFiles/dotlottie-web](https://github.com/LottieFiles/dotlottie-web)
- [Glaxnimate](https://glaxnimate.org/) · [KDE/glaxnimate](https://github.com/KDE/glaxnimate)
- [Lottielab Pricing](https://lottielab.com/pricing)
- [SVGator Pricing](https://svgator.com/pricing)
- [Rive Runtimes — Getting Started](https://rive.app/docs/runtimes/getting-started)
- [Rive Marketplace Overview](https://rive.app/docs/community/marketplace-overview)
- [Rive Pricing](https://rive.app/pricing)

**Motion / GSAP / Remotion**
- [motiondivision/motion](https://github.com/motiondivision/motion)
- [Motion: React animation](https://motion.dev/docs/react-animation)
- [Motion: Transitions](https://motion.dev/docs/react-transitions)
- [Motion: Layout animations](https://motion.dev/docs/react-layout-animations)
- [Motion: SVG animation](https://motion.dev/docs/react-svg-animation)
- [Motion: Accessibility / reduced motion](https://motion.dev/docs/react-accessibility)
- [GSAP 3.13 release — GSAP is now 100% FREE](https://gsap.com/blog/3-13)
- [GSAP Standard License](https://gsap.com/community/standard-license/)
- [GSAP SplitText](https://gsap.com/docs/v3/Plugins/SplitText/)
- [GSAP DrawSVG](https://gsap.com/docs/v3/Plugins/DrawSVGPlugin/)
- [GSAP MorphSVG](https://gsap.com/docs/v3/Plugins/MorphSVGPlugin/)
- [GSAP MotionPath](https://gsap.com/docs/v3/Plugins/MotionPathPlugin/)
- [GSAP Staggers](https://gsap.com/resources/getting-started/Staggers)
- [GSAP matchMedia()](https://gsap.com/docs/v3/GSAP/gsap.matchMedia())
- [Remotion Licensing](https://remotion.dev/license)

**Иконки / иллюстрации / open-source анимация**
- [Lucide License](https://lucide.dev/license)
- [Feather](https://github.com/feathericons/feather)
- [Tabler Icons](https://github.com/tabler/tabler-icons)
- [Phosphor Core](https://github.com/phosphor-icons/core)
- [Heroicons](https://github.com/tailwindlabs/heroicons)
- [Iconoir](https://github.com/iconoir-icons/iconoir)
- [Bootstrap Icons](https://github.com/twbs/icons)
- [Google Material Design Icons](https://github.com/google/material-design-icons)
- [IBM Carbon](https://github.com/carbon-design-system/carbon)
- [Remix Icon License v1.0](https://github.com/Remix-Design/RemixIcon/blob/master/License)
- [Simple Icons License](https://github.com/simple-icons/simple-icons/blob/develop/LICENSE.md)
- [Line MD](https://github.com/cyberalien/line-md)
- [Open Doodles](https://www.opendoodles.com/)
- [Open Peeps](https://www.openpeeps.com/)
- [Humaaans](https://www.humaaans.com/)
- [unDraw License](https://undraw.co/license)
- [Lordicon Licenses](https://lordicon.com/licenses) · [Lordicon Free License](https://lordicon.com/docs/license/free)
- [anime.js](https://github.com/juliangarnier/anime)
- [Vivus](https://github.com/maxwellito/vivus)
- [SVG.js](https://github.com/svgdotjs/svg.js)

**Motion principles, документалка, доступность**
- [Adobe: 12 principles of animation](https://www.adobe.com/uk/creativecloud/animation/discover/principles-of-animation.html)
- [Visible Language: Impact of Kinetic Typography on Readers' Attention](https://journals.uc.edu/index.php/vl/article/view/4632)
- [IBM Carbon Motion Overview](https://carbondesignsystem.com/building-blocks/foundations/motion/overview/)
- [W3C WCAG 2.2 SC 2.3.1](https://w3.org/WAI/WCAG22/Understanding/three-flashes-or-below-threshold)
- [IDA: When Documentaries Get Graphic](https://documentary.org/feature/when-documentaries-get-graphic-animation-meets-actuality)
- [IDA: 5 Tips for Using Graphics in Your Documentary](https://documentary.org/blog/5-tips-using-graphics-your-documentary)
- [Filmmaker Magazine: Charting the Course — Data Visualization in Documentary Film](https://filmmakermagazine.com/87983-charting-the-course-data-visualization-in-documentary-film/)
- [Motionographer: Jonathan Jarvis and Ray Dalio — How the Economic Machine Works](https://dev.motionographer.com/2013/10/17/jonathan-jarvis-and-ray-dalio-how-the-economic-machine-works)
- [Motionographer: BlinkMyBrain — Little Empty Boxes](https://motionographer.com/quickie/blinkmybrain-little-empty-boxes)

**Внутренний контекст OpenMontage (прочитан, не изменялся)**
- `skills/meta/animation-runtime-selector.md`
- `skills/meta/bespoke-composition.md`
- `.agents/skills/lottie-bodymovin/SKILL.md`
- `.agents/skills/framer-motion/SKILL.md`
- `docs/research/source-material-guide.md`
