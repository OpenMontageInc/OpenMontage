# docs/VOICES.md — озвучка: язык × инструмент × голоса × проверено/не проверено

Ниша не выбрана — голоса и инструменты указаны как плейсхолдеры, привязка к нише отсутствует.
Реальная загрузка/оплата платных API не производилась.

## Легенда столбцов

- **язык** — код языка (ru / kk / en)
- **инструмент** — имя BaseTool в реестре (`registry.discover()`)
- **тип** — `free` (без ключа, локальный/Edge TTS) или `api` (требует API-ключ, платный)
- **голоса** — примеры ShortName / модели
- **проверено** — `✅` живой тест пройден, `—` не проверено (нет сети / нет ключа / нет голоса для языка)

## Таблица

| язык | инструмент | тип | голоса | проверено |
|------|------------|-----|--------|-----------|
| ru | `edge_tts` | free | ru-RU-DmitryNeural, ru-RU-SvetlanaNeural | ✅ (3 фразы, WAV + тайминги) |
| kk | `edge_tts` | free | kk-KZ-AigulNeural, kk-KZ-DauletNeural | ✅ (3 фразы, WAV) |
| en | `edge_tts` | free | en-US-EmmaNeural, en-US-AriaNeural, en-US-BrianNeural | ✅ (3 фразы, WAV) |
| ru | `piper_tts` | free (offline) | только en-* модели (multilingual=False) | — (нет голосов ru/kk) |
| kk | `piper_tts` | free (offline) | только en-* модели | — (нет голосов ru/kk) |
| en | `piper_tts` | free (offline) | en_US-lessac-medium, en_US-amy-low | — (не проверялось в этом сеансе) |
| ru/kk/en | `elevenlabs_tts` | api | по каталогу ElevenLabs | — (нужен ELEVENLABS_API_KEY) |
| ru/kk/en | `google_tts` | api | Chirp3 HD, Neural2, Studio | — (нужен GOOGLE_API_KEY) |
| ru/kk/en | `azure_tts` | api | нейронные голоса Azure | — (нужен AZURE_SPEECH_KEY) |
| ru/kk/en | `fish_audio_tts` | api | клоны голосов | — (нужен FISH_AUDIO_API_KEY) |
| ru/kk/en | `heygen_tts` / `heygen_catalog_tts` | api | голоса каталога HeyGen | — (нужен HEYGEN_API_KEY) |
| ru/kk/en | `cartesia_tts` | api | модели Cartesia | — (нужен CARTESIA_API_KEY) |
| ru/kk/en | `grok_tts` | api | модели xAI | — (нужен XAI_API_KEY) |
| ru/kk/en | `dashscope_tts` | api | модели Alibaba DashScope | — (нужен DASHSCOPE_API_KEY) |
| ru/kk/en | `doubao_tts` | api | модели Volcengine Doubao | — (нужен DOUBAO_SPEECH_API_KEY) |
| ru/kk/en | `inworld_tts` | api | модели Inworld | — (нужен INWORLD_API_KEY) |
| ru/kk/en | `kling_tts` | api | голоса Kling | — (нужен KLING_API_KEY) |
| ru/kk/en | `mai_tts` | api | модели MAI | — (нужен MAI_API_KEY) |

## Примечания

- `edge_tts` — бесплатный, без API-ключа, сеть к Microsoft Edge TTS. Тайминги слов возвращаются через `include_word_timings: true` (WordBoundary события; для некоторых языков сервис не отдаёт события — список таймингов может быть пуст, аудио при этом корректно).
- `piper_tts` — локальный, офлайн, но только английские голоса (`multilingual: False`). Не подходит для ru/kk без сторонних моделей.
- Все `api`-инструменты требуют соответствующий ключ в `.env` (имя переменной только, значения не коммитить). Платные API не вызывались (rule 3).
- Выбор голоса для конкретного языка/пола/возраста остаётся на усмотрение человека после выбора ниши (`scripts/new_niche.py <lang>` записывает голос-плейсхолдер в `templates/brief.<slug>.yaml`).

## Живой тест (выполнено в этом сеансе)

| язык | фразы | результат |
|------|-------|-----------|
| ru | «Привет. Это тестовая фраза. Третья фраза для проверки.» | ✅ `ru-RU-DmitryNeural`, WAV 21 КБ |
| en | «Hello. This is a test. Third phrase.» | ✅ `en-US-EmmaNeural`, WAV 21 КБ |
| kk | «Сәлеметсіз бе. Бұл тексеру сөзі.» | ✅ `kk-KZ-AigulNeural`, WAV 23 КБ |

## Субтитры ru / kk (P1.10)

| проверка | результат |
|----------|-----------|
| `subtitle_gen` ru (SRT/VTT, кириллица) | ✅ текст без потерь, тайминги из word-level |
| `subtitle_gen` kk (SRT/VTT, казахские буквы ә ұ қ ң ө і) | ✅ текст без потерь, тайминги `00:00:02,500 --> …` |
| Remotion: встроенные шрифты | ⚠️ latin-only (`unicodeRange: LATIN` в `localFonts.ts`) — кириллица идёт системным fallback |
| Системный fallback на этом хосте | ✅ DejaVu Sans покрывает ru и kk (`fc-list :charset=04d9` → DejaVu Sans) |
| Портативная гарантия | ✅ добавлены `remotion-composer/src/fonts/cyrillic/DejaVuSans(-Bold).ttf` + README для ателье-композиций (ядро не менялось) |
| Тесты | ✅ `tests/contracts/test_subtitle_ru_kk.py` (4 passed) |

Исправления выполнены только добавлением файлов (шрифты + README), как требует GOAL_FULL.
