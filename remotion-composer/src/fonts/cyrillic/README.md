# Кириллические шрифты для Remotion (ru / kk)

`DejaVuSans.ttf` и `DejaVuSans-Bold.ttf` скопированы из системного пакета
(DejaVu Fonts, лицензия Bitstream Vera / DejaVu — свободная, разрешает
распространение).

## Зачем

Встроенные в композиции шрифты (`SpaceGrotesk-latin.woff2`, `PlayfairDisplay-latin.woff2`)
регистрируются с `unicodeRange: LATIN` (см. `../lib/localFonts.ts`), поэтому
кириллица (ru: а-я; kk: ә ғ қ ң ө ұ ү һ і) рендерится системным fallback-шрифтом.
На Linux-хостах с DejaVu это работает, но на машине без кириллического шрифта
возможен tofu (□).

## Как использовать

Этот каталог — **дополнительный** ресурс: ничего в ядре не меняется. Ателье-
композиция может импортировать шрифты напрямую:

```tsx
import dejavuUrl from "../fonts/cyrillic/DejaVuSans.ttf";
import dejavuBoldUrl from "../fonts/cyrillic/DejaVuSans-Bold.ttf";

const face = new FontFace("DejaVu Sans", `url(${dejavuUrl})`, { weight: "400" });
await face.load();
document.fonts.add(face);
```

и указать `fontFamily: "DejaVu Sans, sans-serif"` в стилях.

## Проверено

- Покрытие казахских букв (ә U+04D9, қ U+049B): `fc-list :charset=04d9` → DejaVu Sans.
- `subtitle_gen` сохраняет ru/kk текст в SRT/VTT без потерь.
- Результаты и тайминги субтитров: см. `docs/VOICES.md`.
