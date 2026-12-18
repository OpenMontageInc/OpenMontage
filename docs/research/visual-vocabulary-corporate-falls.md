# Визуальный словарь corporate-falls: 4 типа подачи, легальные референсы движения и стиля

Дата: 2026-12-18. Ветка: `track/animation-research`.
Основано на [`2d-animation-resources.md`](2d-animation-resources.md),
[`2d-animation-proposals.md`](2d-animation-proposals.md),
[`../NICHE_corporate-falls.md`](../NICHE_corporate-falls.md) и гейте разнообразия из
[`GOAL_VISUAL_FIX.md`](../../GOAL_VISUAL_FIX.md) (типы: `diagram/chart`, `abstract 2D scene`,
`kinetic typography`, `before/after comparison`).

Это **справочник и референс-описание**, а не код и не изменение стиля/пайплайна. В рамках
задачи не менялись `styles/`, `tools/`, `lib/`, `skills/`, `schemas/`, `pipeline_defs/`.

## 0. Как пользоваться словарём

- Для каждой сцены `corporate-falls` выбирается один из 4 типов подачи и **один конкретный
  референс движения** из списка ниже; референс адаптируется под факт/цифру сцены, а не
  копируется как готовый ролик.
- Все движения строятся **оригинально** по описанию паттерна из документации Motion/GSAP
  или по исходникам open-source иконок. Не копировать showcase/CodePen-демо и не использовать
  чужие Lottie-анимации/кадры без отдельной проверки лицензии.
- Иконки и SVG брать только из [`../../2d-animation-allowlist.yaml`](../../2d-animation-allowlist.yaml)
  (или создавать собственные векторы). Один набор иконок и одна толщина stroke на сцену.
- Запрещены реальные фото/портреты живых людей и копии логотипов (правило ниши). Люди —
  только текстом/абстрактной иконкой/силуэтом; компании — названием и оригинальной графикой.
- Каждая сцена с цифрой/графиком имеет источник в `research_brief`/ledger и подпись
  «период + источник»; анимация не искажает масштаб/пропорции ради драмы.
- Гейт разнообразия: минимум 4 типа визуала за видео, ни один тип не >40% хронологии, не
  больше 2 одинаковых переходов подряд, максимум 8 секунд на сцену без смены визуального
  фокуса. Референсы ниже нужны, чтобы типы различались не только подписью, но и характером
  движения.

### Лицензии референсов (легенда)

| Источник | Лицензия | Коммерческое использование и обязательства |
|---|---|---|
| **Motion (Framer Motion)** | **MIT** | Разрешено; сохранять copyright/license notice в исходниках/существенных копиях. [Motion repo](https://github.com/motiondivision/motion) |
| **GSAP 3.13+** | **Standard "No Charge" GSAP License** (не MIT) | Бесплатно, включая коммерческое использование и плагины SplitText/DrawSVG/MorphSVG/MotionPath/Flip; запрещено использовать в no-code visual animation builders, конкурирующих с Webflow; AI-сгенерированный код разрешён; нельзя удалять проприетарные уведомления. [GSAP License](https://gsap.com/community/standard-license/), [3.13 release](https://gsap.com/blog/3-13) |
| **Lucide** | **ISC** (часть производных Feather — MIT) | Разрешено; сохранять notice. [Lucide License](https://lucide.dev/license) |
| **Tabler Icons** | **MIT** | Разрешено; сохранять notice. [Tabler](https://github.com/tabler/tabler-icons) |
| **Phosphor Icons** | **MIT** | Разрешено; сохранять notice. [Phosphor](https://github.com/phosphor-icons/core) |
| **Line MD (Material Line Icons)** | **MIT** | Разрешено; сохранять notice. [Line MD](https://github.com/cyberalien/line-md) |
| **Open Doodles** | **CC0 1.0** | Разрешено без атрибуции; товарные знаки/образы людей не покрываются CC0 (но здесь это абстрактные рисунки). [Open Doodles](https://www.opendoodles.com/) |

> **Осторожно с GSAP:** лицензия бесплатна, но это не open-source MIT. Референсы ниже —
> паттерны из документации; для OpenMontage использование GSAP допустимо, пока продукт не
> позиционируется как no-code визуальный конструктор анимаций. Для рендера в видео таймлайн
> должен быть paused/seek (детерминированно), без `requestAnimationFrame`-зависимости.

---

## 1. `diagram/chart` — схема, график, причинная цепочка

Цель типа: показать **механику** (кто/что на что влияет, откуда пришли деньги/тираж/доля
рынка и куда ушли), а не просто вывести красивую карточку с числом. Базовое движение —
«productive»: быстро, по делу, с паузой на чтение данных.

### 1.1 DrawSVG: прорисовка причинной стрелки или линии графика

- **Источник/референс:** GSAP `DrawSVGPlugin` — прогрессивное раскрытие/скрытие stroke у
  `<path>/<line>/<polyline>` через `stroke-dasharray/dashoffset`, в т.ч. из центра или с
  задержкой (`stagger`) по нескольким линиям:
  [GSAP DrawSVG](https://gsap.com/docs/v3/Plugins/DrawSVGPlugin/).
- **Лицензия:** GSAP Standard "No Charge" License (см. легенду); иконки — Lucide ISC /
  Tabler MIT.
- **Движение/стиль:** линия или стрелка прорисовывается слева направо/от причины к
  следствию за 0.5–1.2 с с ease-out; в конце — короткая вспышка-маркер (без стробинга) и
  статичный hold с подписью. Для графика сначала рисуется ось/сетка, затем линия данных, в
  последнюю очередь появляются подписи.
- **Для corporate-falls:** цепочка «рекламные доходы → редакция → тираж»; прорисовка
  падающей кривой тиража/выручки по реальным точкам; стрелка от «долг» к «закрытие
  типографии».
- **Ассеты из allowlist:** Lucide `newspaper`, `factory`, `trending-down`, `arrow-right`
  (ISC); альтернатива Tabler `news`, `building-factory-2`, `chart-line` (MIT).
- **Границы:** DrawSVG работает только со stroke, не с fill; сложный multi-segment path
  разбивать на отдельные пути; не рисовать вымышленные точки графика.

### 1.2 MorphSVG: превращение столбца/иконки в метрику

- **Источник/референс:** GSAP `MorphSVGPlugin` — морфинг SVG `<path>` по `d`, включая
  разные наборы точек (`shapeIndex`, `type: "rotational"`, `smooth`):
  [GSAP MorphSVG](https://gsap.com/docs/v3/Plugins/MorphSVGPlugin/).
- **Лицензия:** GSAP Standard "No Charge" License; иконки — Lucide ISC / Tabler MIT.
- **Движение/стиль:** заранее подготовленные оригинальные path-формы; морф 0.6–1.0 с
  `easeInOut`, затем hold. Например, стопка газет/лист бумаги превращается в столбец
  графика или в монету; стрелка вверх плавно перестраивается в стрелку вниз.
- **Для corporate-falls:** метафора «бумажный тираж → цифровая выручка», «газетная
  полоса → рекламный баннер», «полный зал редакции → пустой стол».
- **Ассеты из allowlist:** Lucide `newspaper`, `file-text`, `chart-column`, `circle-dollar-sign`
  (ISC) как исходные иконки-доноры для собственных path-вариаций.
- **Границы:** морфинг только path/polyline/polygon (фигуры конвертируются заранее);
  избегать морфов, где промежуточная форма выглядит как случайный шум; не морфить логотипы.

### 1.3 Motion SVG: `pathLength` + `viewBox` zoom для сборки схемы и приближения к узлу

- **Источник/референс:** Motion для React — `pathLength`/`pathOffset` для рисования линии,
  анимация `viewBox` для pan/zoom, анимация атрибутов SVG:
  [Motion SVG animation](https://motion.dev/docs/react-svg-animation).
- **Лицензия:** Motion **MIT**; иконки — Lucide ISC / Phosphor MIT.
- **Движение/стиль:** диаграмма собирается по слоям: контейнеры/узлы появляются fade/scale
  с задержкой, затем `pathLength` прорисовывает связи; камера `viewBox` плавно
  приближается к проблемному узлу (например, к упавшей доле рынка), после чего следует
  статичный hold с цифрой и источником.
- **Для corporate-falls:** карта издательского/производственного контура; «смотрим на
  один цех/один канал», где произошёл обвал; сравнение долей рынка на общей схеме.
- **Ассеты из allowlist:** Lucide `factory`, `store`, `globe`, `users`, `package` (ISC);
  альтернатива Phosphor `buildings`, `storefront`, `truck` (MIT).
- **Границы:** `viewBox`/zoom не должен делать подписи нечитаемыми; после zoom оставлять
  hold; не совмещать zoom с быстрым движением текста в тот же момент.

### 1.4 Stagger-появление столбцов/карточек с данными

- **Источник/референс:** Motion `variants` + `transition.delayChildren`/`stagger` (оркестрация
  группы) — [Motion Transitions](https://motion.dev/docs/react-transitions); GSAP `stagger`
  с `each`/`amount`/`from`/`grid` — [GSAP Staggers](https://gsap.com/resources/getting-started/Staggers).
- **Лицензия:** Motion MIT или GSAP Standard "No Charge" License (выбрать один инструмент
  на сцену); иконки — Lucide ISC / Tabler MIT.
- **Движение/стиль:** столбцы диаграммы вырастают из общей базовой линии последовательно
  (слева направо или от центра, но не случайно), 0.04–0.08 с между столбцами, ease-out;
  подписи/проценты появляются после остановки столбцов. Один короткий акцент на последнем
  или минимальном столбце.
- **Для corporate-falls:** динамика тиража по годам, выручка по сегментам, число редакций
  до/после кризиса; подходит для 3–7 столбцов, а не для 30+ значений (для длинного ряда —
  линия DrawSVG/`pathLength`).
- **Ассеты из allowlist:** Lucide `chart-column`, `trending-down`, `calendar` (ISC);
  альтернатива Tabler `chart-bar`, `report-money` (MIT).
- **Границы:** не анимировать высоту столбцов от случайного значения — только от нулевой
  базы; финальные значения совпадают с источником; подписи не мельче safe area.

### 1.5 MotionPath: маркер/деньги/товар движутся по цепочке

- **Источник/референс:** GSAP `MotionPathPlugin` — движение по SVG-path/координатам,
  `autoRotate`, `align`, `start/end` — [GSAP MotionPath](https://gsap.com/docs/v3/Plugins/MotionPathPlugin/).
- **Лицензия:** GSAP Standard "No Charge" License; иконки — Lucide ISC / Tabler MIT.
- **Движение/стиль:** сначала прорисовывается или появляется путь (DrawSVG или статичная
  линия), затем по нему за 2–4 с движется небольшой маркер/иконка (`banknote`, `package`,
  `megaphone`), с остановкой в ключевых узлах и подписью этапа; в конце — hold.
- **Для corporate-falls:** путь рекламного доллара от рекламодателя через агентство к
  издателю; цепочка поставок бумаги/типографии; «деньги ушли из печати в digital».
- **Ассеты из allowlist:** Lucide `banknote`, `package`, `megaphone`, `store`, `truck` (ISC);
  альтернатива Phosphor `coins`, `megaphone`, `truck`, `bank` (MIT).
- **Границы:** `align` в MotionPath рассчитывается на старте и не адаптируется к resize —
  для видео фиксировать композицию; не пускать маркер поверх читаемого текста; не делать
  больше 1–2 движущихся маркеров одновременно.

---

## 2. `abstract 2D scene/metaphor` — абстрактная 2D-сцена/метафора

Цель типа: объяснить **нематериальное** (доверие, долг, потеря аудитории, инерция
корпорации) через простой визуальный объект и превращение. Стиль — аналитическая
документальная графика, не corporate-stock и не мультфильм; допускаются сдержанные
абстрактные фигуры Open Doodles и оригинальные геометрические формы.

### 2.1 Open Doodles + медленный дрейф/параллакс: «человек в пустеющем офисе»

- **Источник/референс:** официальные SVG Open Doodles (`reading.svg`, `sitting.svg`,
  `coffee.svg`, `plant.svg`, `jumping.svg`, `running.svg`) —
  [Open Doodles](https://www.opendoodles.com/); движение — Motion keyframes/`repeat`
  ([Motion animation](https://motion.dev/docs/react-animation)) или GSAP tween.
- **Лицензия:** иллюстрации Open Doodles — **CC0 1.0** (атрибуция не требуется);
  Motion — MIT; GSAP — Standard "No Charge" License.
- **Движение/стиль:** фигура остаётся статичной или слегка покачивается (1–2 px, 4–6 с
  цикл), вокруг медленно дрейфуют 1–2 абстрактных объекта (лист бумаги/монета/растение),
  фон — однотонная бумажная текстура; без прыжков и комических squash/stretch.
- **Для corporate-falls:** «редакция, которая ещё работает, но людей всё меньше»;
  «читатель, который ушёл в телефон»; «основатель, который не заметил долг».
- **Ассеты из allowlist:** Open Doodles CC0 `reading.svg`, `sitting.svg`, `coffee.svg`,
  `plant.svg`; акценты — Lucide `newspaper`, `circle-dollar-sign` (ISC) или Line MD
  `document-report` (MIT).
- **Границы:** не использовать как портрет конкретного живого человека; не делать
  эстетику «милых людей» для трагических сцен — держать сдержанный масштаб и палитру ниши.

### 2.2 Motion `layoutId` + `AnimatePresence`: shared-element метафора

- **Источник/референс:** Motion layout animations и shared layout (`layout`, `layoutId`,
  `AnimatePresence`) — [Motion Layout animations](https://motion.dev/docs/react-layout-animations).
- **Лицензия:** Motion **MIT**; иконки — Lucide ISC / Tabler MIT.
- **Движение/стиль:** один и тот же объект-якорь перелетает/превращается между двумя
  смысловыми состояниями: газетная страница → стопка бумаги → монета → график; переход
  через общий bounding-box/позицию, 0.6–1.0 с ease-in-out, с короткой паузой в конечной
  точке.
- **Для corporate-falls:** «подписка на газету превращается в подписку на streaming»;
  «тираж превращается в остаток на счету»; «рекламная полоса сжимается до баннера».
- **Ассеты из allowlist:** Lucide `newspaper`, `file-text`, `circle-dollar-sign`,
  `trending-down` (ISC); альтернатива Tabler `news`, `receipt`, `report-money` (MIT).
- **Границы:** shared element должен оставаться узнаваемым; не превращать всё в безликий
  morph без текстовой подписи; следить за контрастом в промежуточном кадре.

### 2.3 GSAP MorphSVG + DrawSVG: «печатный станок → падающая линия»

- **Источник/референс:** GSAP MorphSVG + DrawSVG (последовательность в timeline) —
  [MorphSVG](https://gsap.com/docs/v3/Plugins/MorphSVGPlugin/),
  [DrawSVG](https://gsap.com/docs/v3/Plugins/DrawSVGPlugin/).
- **Лицензия:** GSAP Standard "No Charge" License; исходные иконки — Lucide ISC / Tabler MIT
  (или собственные оригинальные path-формы).
- **Движение/стиль:** оригинальная абстрактная конструкция из 3–5 геометрических форм:
  валы/листы печатного станка сжимаются, одна линия вытягивается вниз и превращается в
  нисходящий график; одновременно DrawSVG дорисовывает ось/подпись. Длительность 1.5–2.5 с,
  затем hold и короткая подпись «что это значит».
- **Для corporate-falls:** кризис печатной прессы; падение спроса/рекламных доходов;
  «машина, которая продолжала печатать, когда читатели уже ушли».
- **Ассеты из allowlist:** Lucide `printer`, `factory`, `newspaper`, `trending-down` (ISC);
  альтернатива Tabler `printer`, `building-factory-2`, `chart-line` (MIT).
- **Границы:** метафора должна читаться без длинной легенды; не копировать реальные
  промышленные чертежи/логотипы; после морфа оставлять статичный кадр для чтения.

### 2.4 Motion `pathOffset`/`pathLength` + `arc()`: поток внимания/капитала

- **Источник/референс:** Motion SVG `pathLength`/`pathOffset` для бегущей точки/сегмента
  по линии ([Motion SVG](https://motion.dev/docs/react-svg-animation)) и `arc()` для
  изогнутой траектории перехода ([Motion animation — Motion along a path](https://motion.dev/docs/react-animation)).
- **Лицензия:** Motion **MIT**; иконки — Lucide ISC / Phosphor MIT.
- **Движение/стиль:** тонкая дуга/петля соединяет аудиторию, редакцию и рекламодателя;
  по ней с разной скоростью движутся маленькие точки/иконки; при смене адресата дуга
  изгибается через `arc()`, а не по ломаной. Цикл/spin не дольше 2–3 проходов, затем
  статичный итоговый кадр с подписью.
- **Для corporate-falls:** «внимание читателей уходит из печати в digital»; «рекламный
  бюджет перетекает к платформам»; «деньги идут на обслуживание долга, а не на редакцию».
- **Ассеты из allowlist:** Lucide `users`, `newspaper`, `megaphone`, `circle-dollar-sign`
  (ISC); альтернатива Phosphor `users-three`, `newspaper`, `coins` (MIT).
- **Границы:** не превращать в бесконечную GIF-анимацию; движение не должно пересекать
  читаемый заголовок; ограничить число simult. движущихся объектов.

### 2.5 Line MD animated icon как «самоотрисовывающийся» абстрактный мотив

- **Источник/референс:** Line MD (Material Line Icons) — MIT, анимированные SVG-иконки,
  где штрих/icons отрисовываются последовательно (rendering animation), с версиями
  `loop`/`twotone`; [cyberalien/line-md](https://github.com/cyberalien/line-md).
- **Лицензия:** Line MD **MIT** (сохранять copyright/license notice).
- **Движение/стиль:** иконка отрисовывается штрих за штрихом за ~0.4–0.8 с, затем
  замирает (для видео лучше использовать не-loop версию или останавливать на нужном
  кадре); можно комбинировать с Motion/GSAP `opacity`/`scale` для появления подписи.
- **Для corporate-falls:** `document-report` — отчёт/долговая нагрузка; `cloud-alt-print-loop`
  — метафора печати/облака; `briefcase` — корпорация; `close-circle` — закрытие;
  `alert-circle` — предупреждение; `calendar` — дедлайн.
- **Ассеты из allowlist:** Line MD `document-report`, `cloud-alt-print-loop`, `briefcase`,
  `close-circle`, `check-list-3`, `alert-circle`, `calendar`, `loading-twotone-loop` (MIT).
- **Границы:** одна-две анимированные иконки на сцену; не ставить их в ряд как «стоковые
  иконки подряд» (анти-слоп); не использовать как замену факту/цифре.

---

## 3. `kinetic typography` — кинетическая типографика

Цель типа: сделать **тезис/цифру** событием кадра, не ломая чтение и не дублируя
закадровый голос слово в слово. База — спокойные продуктовые/аналитические кривые;
expressive-акцент — только на смысловом пике (пик компании, обвал, приговор/итог).
Проверять hold-время и WCAG 2.2 SC 2.3.1 (не более 3 вспышек/с или ниже порога).

### 3.1 GSAP SplitText: строчный mask-reveal заголовка

- **Источник/референс:** GSAP `SplitText` — разбиение HTML-текста на lines/words/chars,
  `mask: "lines"|"words"`, `autoSplit`, `onSplit`, встроенная ARIA-разметка:
  [GSAP SplitText](https://gsap.com/docs/v3/Plugins/SplitText/).
- **Лицензия:** GSAP Standard "No Charge" License; шрифты — только с собственной
  лицензией (OFL/Apache/собственные).
- **Движение/стиль:** заголовок в 2–3 строки: строки выезжают из-под маски снизу вверх с
  небольшим overlap (0.05–0.1 с), ease-out, затем hold. Ключевое слово можно выделить
  color/underline, но не дёргать всю строку. Никаких посимвольных «дождей» для длинных
  фраз.
- **Для corporate-falls:** титульные карточки глав «ПИК», «ОБВАЛ», «ДОЛГ», «ПОСЛЕДСТВИЯ»;
  цитата из отчёта/новости с короткой строкой-источником.
- **Ассеты из allowlist:** не требуются; допустима маленькая иконка-маркер Lucide
  `newspaper`/`trending-down` (ISC) или Tabler `news` (MIT).
- **Границы:** SplitText не работает с SVG `<text>`; при splitting chars теряется kerning
  (документация советует `font-kerning: none`); ждать загрузку шрифтов/`autoSplit`;
  держать фразу столько, чтобы её можно было прочитать.

### 3.2 Motion variants + stagger по словам/строкам

- **Источник/референс:** Motion `variants`, `delayChildren`, `stagger` и propagation:
  [Motion React animation](https://motion.dev/docs/react-animation),
  [Motion Transitions — Orchestration](https://motion.dev/docs/react-transitions).
- **Лицензия:** Motion **MIT**.
- **Движение/стиль:** каждое слово/строка — отдельный `motion.span` с fade+подъёмом
  (8–16 px), общий stagger 0.04–0.08 с; после появления последнего слова пауза на
  чтение. Для акцентного слова — короткий scale 1.0→1.04→1.0 с ease-out.
- **Для corporate-falls:** спокойное объяснение причины («тираж упал на 40% за 10 лет»),
  подписи к диаграммам, короткие тезисы «почему это произошло».
- **Ассеты из allowlist:** не требуются; при необходимости — Lucide `calendar`, `percent`,
  `arrow-down-right` (ISC).
- **Границы:** не анимировать одновременно больше одной смысловой единицы; при избытке
  слов перейти на построчный reveal или статичный титр.

### 3.3 Motion keyframes/spring: anticipation + акцент на ключевом слове/цифре

- **Источник/референс:** Motion keyframes с `times` и easing, spring-переходы
  (`type: "spring"`, `visualDuration`, `bounce`, `stiffness`, `damping`):
  [Motion Transitions](https://motion.dev/docs/react-transitions),
  [Motion React animation — Keyframes](https://motion.dev/docs/react-animation).
- **Лицензия:** Motion **MIT**.
- **Движение/стиль:** ключевое слово/цифра делает короткий anticipation (лёгкое
  уменьшение/сдвиг на 2–3 кадра), затем масштабный/цветовой акцент и мягкий settle
  (bounce 0–0.15, не «пружина-игрушка»). Для числа можно применить короткий overshoot
  underline-маркера.
- **Для corporate-falls:** «−73%», «$12 млрд», «25 000 сотрудников», слово «банкротство»
  на пике драматургии; один expressive-акцент на 1–2 сцены, не на каждый титр.
- **Ассеты из allowlist:** Lucide `circle-dollar-sign`, `users`, `trending-down` (ISC);
  альтернатива Phosphor `coins`, `users-three`, `trend-down` (MIT).
- **Границы:** не искажать буквы/цифры squash-деформацией; проверять контраст и
  читаемость на финальном кадре; избегать полноэкранных вспышек.

### 3.4 SplitText mask + DrawSVG underline: «цифра + подчёркивание»

- **Источник/референс:** связка GSAP SplitText + DrawSVG в timeline:
  [SplitText](https://gsap.com/docs/v3/Plugins/SplitText/),
  [DrawSVG](https://gsap.com/docs/v3/Plugins/DrawSVGPlugin/).
- **Лицензия:** GSAP Standard "No Charge" License.
- **Движение/стиль:** крупная цифра/фраза появляется через mask-reveal; после её
  остановки DrawSVG прорисовывает короткое подчёркивание/линию-акцент слева направо
  (0.3–0.5 с), затем пауза. Подпись источника/периода появляется статично, не мигает.
- **Для corporate-falls:** ключевые метрики падения/пика, «дно» графика, итоговая
  прибыль/убыток; подчёркивание связывает график и число.
- **Ассеты из allowlist:** Lucide `trending-down`, `chart-line`, `receipt` (ISC);
  альтернатива Tabler `report-money`, `chart-line` (MIT).
- **Границы:** подчёркивание не должно пересекать текст; не запускать DrawSVG на
  заполненной (fill) фигуре; проверять, что цифра не дублирует VO дословно, а уточняет его.

### 3.5 Motion `MotionValue` count-up: число как главный герой

- **Источник/референс:** раздел «Animate content» в Motion (анимация `MotionValue` и
  рендер значения через `motion`-компонент; без платного Motion+ `AnimateNumber`):
  [Motion React animation](https://motion.dev/docs/react-animation).
- **Лицензия:** Motion **MIT**.
- **Движение/стиль:** число растёт/падает от 0 до целевого значения за 0.8–1.6 с с
  ease-out; рядом/под ним статично стоит единица измерения и период; после остановки
  пауза 1–2 с. Для отрицательной динамики — цветовой акцент, но без красного стробинга.
- **Для corporate-falls:** выручка/капитализация/тираж/доля рынка/число сотрудников;
  подходит для сцены-«удара» после диаграммы.
- **Ассеты из allowlist:** Lucide `percent`, `users`, `calendar` (ISC) для статичных
  подписей-иконок; альтернатива Phosphor `percent`, `users-three` (MIT).
- **Границы:** не анимировать числа, которые являются юридически значимыми без
  источника; не делать count-up с ложной точностью (округление до заявленной точности);
  всегда оставлять финальное число на экране достаточно для чтения.

---

## 4. `before/after comparison` — сравнение «до/после»

Цель типа: сделать **сдвиг во времени/состоянии** очевидным через общую геометрию:
один и тот же объект/место/метрика в двух состояниях, с акцентом на дельту. Это не
два независимых слайда, а один кадр с общей осью/якорем.

### 4.1 Motion `layout` + `layoutId`: одна карточка/колонка меняет состояние

- **Источник/референс:** Motion layout animations (`layout`, `layoutId`, shared layout):
  [Motion Layout animations](https://motion.dev/docs/react-layout-animations).
- **Лицензия:** Motion **MIT**; иконки — Lucide ISC / Tabler MIT.
- **Движение/стиль:** слева «ДО», справа «ПОСЛЕ» на общей сетке; общий элемент (полоса
  газеты, столбец выручки, иконка редакции) перестраивается/перетекает из левого
  состояния в правое, остальные элементы приглушаются; в конце — подпись дельты
  («−62%» / «−18 лет»).
- **Для corporate-falls:** «печатная редакция → цифровая редакция»; «выручка от печати →
  выручка от digital»; «долг до реструктуризации → после».
- **Ассеты из allowlist:** Lucide `newspaper`, `tv`, `circle-dollar-sign`, `arrow-left-right`
  (ISC); альтернатива Tabler `news`, `device-tv`, `arrows-left-right` (MIT).
- **Границы:** обе стороны должны использовать одинаковые единицы/масштаб; подписи
  периодов и источников — на экране; не прятать «до» до появления «после».

### 4.2 GSAP Flip: перестройка компоновки «старая модель → новая модель»

- **Источник/референс:** GSAP `Flip` — `getState()`, изменение DOM/layout, `Flip.from()`
  c `absolute`, `fade`, `scale`, `stagger`:
  [GSAP Flip](https://gsap.com/docs/v3/Plugins/Flip/).
- **Лицензия:** GSAP Standard "No Charge" License; иконки — Lucide ISC / Tabler MIT.
- **Движение/стиль:** сцена-таблица/сетка карточек: в состоянии «ДО» — много газетных
  полос/сотрудников/типографий; после смены состояния (класс/структура) элементы
  перестраиваются в компактную сетку «ПОСЛЕ»; Flip анимирует переход позиций/размеров
  через transforms, 0.6–1.0 с, с лёгким stagger и финальным hold.
- **Для corporate-falls:** сокращение числа редакций/типографий; сравнение структуры
  расходов; «сколько осталось после оптимизации».
- **Ассеты из allowlist:** Lucide `factory`, `printer`, `users`, `receipt` (ISC);
  альтернатива Tabler `building-factory-2`, `printer`, `users`, `receipt` (MIT).
- **Границы:** Flip не поддерживает 3D-трансформы; для видео с фиксированным viewport
  проверить, что `absolute` не ломает финальную раскладку; числа/подписи обновляются
  синхронно с перестройкой.

### 4.3 Motion `AnimatePresence`: последовательная смена панелей «до» → «после»

- **Источник/референс:** Motion `AnimatePresence` + `exit`:
  [Motion React animation — Exit animations](https://motion.dev/docs/react-animation).
- **Лицензия:** Motion **MIT**; иконки — Lucide ISC.
- **Движение/стиль:** split-screen: старая панель уходит влево/растворяется, новая
  приходит справа/проявляется с коротким overlap (0.15–0.25 с), разделитель/стрелка
  остаётся на месте как якорь; никакого одновременного движения всех элементов.
- **Для corporate-falls:** сравнение модели до/после интернет-революции; переход от
  «бумажного» интерфейса к «цифровому» без показа реальных логотипов.
- **Ассеты из allowlist:** Lucide `arrow-left-right`, `newspaper`, `tv`, `globe` (ISC);
  альтернатива Phosphor `arrows-left-right`, `newspaper`, `globe` (MIT).
- **Границы:** не делать быстрый whip/zoom на границе (риск вспышки/дезориентации);
  удерживать каждую панель достаточно для чтения; сохранять общий масштаб.

### 4.4 GSAP stagger + SplitText + DrawSVG: сравнительная таблица с дельтой

- **Источник/референс:** GSAP `stagger` + `SplitText` + `DrawSVG` в одном timeline:
  [Staggers](https://gsap.com/resources/getting-started/Staggers),
  [SplitText](https://gsap.com/docs/v3/Plugins/SplitText/),
  [DrawSVG](https://gsap.com/docs/v3/Plugins/DrawSVGPlugin/).
- **Лицензия:** GSAP Standard "No Charge" License.
- **Движение/стиль:** две колонки «ДО/ПОСЛЕ»: строки левой колонки появляются stagger,
  затем DrawSVG вертикальный разделитель, затем строки правой; элементы, которые
  изменились, подсвечиваются цветом/подложкой, неизменные — остаются нейтральными; в
  конце — короткая дельта-плашка.
- **Для corporate-falls:** таблица «было/стало» по выручке, тиражу, сотрудникам,
  каналам дистрибуции; сравнение отраслевых метрик по годам.
- **Ассеты из allowlist:** Lucide `chart-column`, `arrow-right`, `percent`, `calendar`
  (ISC); альтернатива Tabler `chart-bar`, `arrow-right`, `discount`, `calendar` (MIT).
- **Границы:** не превращать в портянку из 20 строк — максимум 3–5 строк на кадр; все
  цифры с источником; не использовать цвет как единственное различие (добавлять подпись).

### 4.5 Motion SVG `pathLength`/`viewBox`: два графика на одной базе + zoom к дельте

- **Источник/референс:** Motion SVG `pathLength`/`pathOffset` и анимация `viewBox`:
  [Motion SVG animation](https://motion.dev/docs/react-svg-animation).
- **Лицензия:** Motion **MIT**; иконки — Lucide ISC / Tabler MIT.
- **Движение/стиль:** на общих осях прорисовываются две линии/две группы столбцов
  (например, «печать» и «digital»), затем `viewBox` плавно приближается к области
  расхождения/пересечения; в приближении появляется статичная подпись дельты. Возврат
  камеры — только если нужна следующая мысль.
- **Для corporate-falls:** доля печатной и digital-выручки; тираж vs онлайн-аудитория;
  сравнение скорости падения разных сегментов.
- **Ассеты из allowlist:** Lucide `chart-line`, `chart-column`, `trending-down` (ISC);
  альтернатива Phosphor `chart-line-up`, `chart-line-down`, `chart-bar` (MIT).
- **Границы:** одинаковые оси/масштаб обязательны; при zoom не терять подписи оси;
  не использовать 3D-эффекты и перспективу (для аналитического стиля — плоско).

---

## 5. Сводная матрица «тип → лицензионный инструмент → ассеты»

| Тип из гейта | Основной бесплатный паттерн | Лицензия движения | Ассеты из allowlist (лицензии) |
|---|---|---|---|
| `diagram/chart` | DrawSVG / MorphSVG / MotionPath (GSAP) или `pathLength`/`viewBox` (Motion) | GSAP Standard или Motion MIT | Lucide ISC / Tabler MIT / Phosphor MIT |
| `abstract 2D scene` | Open Doodles + Motion drift / `layoutId`; MorphSVG+DrawSVG; Line MD | CC0 + Motion MIT / GSAP Standard / Line MD MIT | Open Doodles CC0; Lucide ISC; Line MD MIT |
| `kinetic typography` | SplitText mask (GSAP); Motion variants/keyframes; Motion count-up | GSAP Standard или Motion MIT | Lucide ISC / Tabler MIT / Phosphor MIT |
| `before/after comparison` | Motion layout/`layoutId`/`AnimatePresence`; GSAP Flip/stagger; SVG `pathLength` | Motion MIT или GSAP Standard | Lucide ISC / Tabler MIT / Phosphor MIT |

## 6. Анти-слоп и согласованность с нишей

- **Не более 2 одинаковых переходов подряд** и **не более 8 с без смены визуального
  фокуса**: чередовать типы подачи и внутри типа — разные объекты/масштаб/композицию.
- **Ни одна сцена не должна быть «такой же, как у любого другого канала»**: у каждой
  сцены свой главный визуальный объект; проверять distinctness review.
- **Единый визуальный язык ниши:** аналитическая документальная графика, бумажная/
  архивная фактура, сдержанная палитра с одним сигнальным акцентом; запрещены дефолтные
  «AI-синие/фиолетовые» градиенты и ряд одинаковых стоковых иконок.
- **Читаемость:** заголовки/цифры/подписи источников держат hold; вспышки — по
  ориентиру WCAG 2.2 SC 2.3.1 (≤3/с или ниже порога); для веб-превью — reduced-motion
  через Motion/GSAP.
- **Права:** все иконки/SVG — из allowlist или собственные; для MIT/ISC/Apache сохранять
  notice в `ATTRIBUTION`/артефактах проекта; для GSAP соблюдать Standard License; не
  использовать бренд-логотипы и фото реальных людей.
- **Детерминизм:** Motion/GSAP-анимации в видео привязаны к кадру/времени (paused/seek),
  без зависимости от случайного rAF; повторный рендер даёт тот же кадр.
