# Kaggle bridge — пакетная GPU-генерация на Kaggle (трек B)

Мост между OpenMontage и Kaggle kernels (2×T4). Тяжёлая генерация изображений
(FLUX) и видео (LTX-Video) уходит на Kaggle; всё остальное считается в Codespace.
Ниша не выбрана — все инструменты нишево не привязаны.

## Файлы

| Путь | Назначение |
|---|---|
| `tools/graphics/kaggle_image.py` | Инструмент `kaggle_image` (BaseTool, FLUX, `capability=image_generation`, `provider=kaggle`) |
| `tools/graphics/kaggle_video.py` | Инструмент `kaggle_video` (BaseTool, LTX-Video, `capability=video_generation`, `provider=kaggle`) |
| `tools/graphics/_kaggle_bridge.py` | Транспорт: push → опрос статуса → скачивание output (общий для обоих инструментов) |
| `tools/graphics/_kaggle_kernel.py` | Рендер kernel-скрипта из шаблона |
| `kaggle/kernel_template.py` | Шаблон kernel-скрипта, который запускается на Kaggle GPU (один процесс, fp16, offload) |
| `tests/contracts/test_kaggle_image.py` | Контрактные тесты изображения (без ключей, без сети) |
| `tests/contracts/test_kaggle_video.py` | Контрактные тесты видео (без ключей, без сети) |
| `scripts/kaggle_live_test.py` | Живой тест (запускать только при наличии ключей Kaggle) |
| `docs/KAGGLE_BRIDGE.md` | Этот документ |

## Переменные окружения (.env)

Никаких секретов в коде и коммитах. Ключи только в `.env` / переменных окружения:

```
KAGGLE_USERNAME=<ваше имя пользователя Kaggle>
KAGGLE_KEY=<API-токен с https://www.kaggle.com/account>
# Опционально: директория для рабочих файлов ядер
OPENMONTAGE_KAGGLE_WORK_DIR=<путь>
# Опционально: включить offline-макет для тестов
OPENMONTAGE_KAGGLE_MOCK=1
```

Установить kaggle CLI: `pip install kaggle`, затем `kaggle config` или положить
`kaggle.json` в `~/.kaggle/`.

## Как работает транспорт

1. **Push** — из шаблона `kaggle/kernel_template.py` рендится kernel-скрипт с
   встроенными параметрами (промпт, размер, шаги, seed, модель). Скрипт +
   `kernel-metadata.json` (один GPU, T4, приватно) отправляются через
   `kaggle kernels push -p <dir>`.
2. **Опрос статуса** — `kaggle kernels status <slug>` с интервалом (по умолчанию
   30 с) до терминального статуса (completed / failed) или таймаута.
   **Повторный опрос не отправляет задание повторно** — квота не расходуется
   дважды.
3. **Скачивание** — `kaggle kernels output <slug> -p <out_dir>`; первый
   подходящий файл (изображение или mp4) копируется в `output_path` вызывающего
   инструмента.
4. **Manifest** — kernel пишет `/kaggle/working/manifest.json` с происхождением
   каждого ассета (kind, модель, seed, размер, precision fp16, offload).

## Режим mock (офлайн-тесты, без ключей)

Передавайте `mock: true` в inputs или задайте `OPENMONTAGE_KAGGLE_MOCK=1`.
Инструмент пишет заглушку-файл (PNG для изображения, MP4 через ffmpeg для видео)
и честно помечает metadata:

```json
"mock": true, "provider": "kaggle-mock", "mode": "mock"
```

Mock **не является** тихой подменой: note в metadata прямо говорит, что это
placeholder без Kaggle GPU. Реальная генерация без ключей невозможна — инструмент
падает с понятной ошибкой (см. ниже).

## Обработка сбоев (обязательное правило)

Инструмент Kaggle при сбое **ДОЛЖЕН падать с понятной ошибкой**. Тихая подмена
на сток или другой провайдер запрещена:

- нет ключей `KAGGLE_USERNAME`/`KAGGLE_KEY` и нет mock →
  `ToolResult(success=False, error=...)` с указанием, какие переменные задать
  и где взять токен;
- нет kaggle CLI → ошибка с указанием `pip install kaggle`;
- push/poll/download не удался → текст ошибки Kaggle поверхнётся verbatim;
- ядро завершилось, но не produced файлов → ошибка со списком того, что есть.

## Лимиты и особенности T4

- Один процесс на GPU (один kernel за раз).
- T4 **не поддерживает bf16** — ядра работают в fp16; текстовый энкодер и VAE
  offload'ятся на CPU через `enable_model_cpu_offload()`.
- VRAM экономно: attention slicing, cpu offload.
- Таймауты настраиваются inputs-ом: `poll_timeout_seconds` (по умолчанию 1800 с),
  `poll_interval_seconds` (30 с).

## Отладка

- `registry.discover()` должен показывать `kaggle_image` и `kaggle_video`
  в соответствующих能力х (статус `unavailable` без ключей — это норма).
- `make test-contracts` прогоняет контрактные тесты в mock-режиме, ключи не
  требуются.
- Живой тест `scripts/kaggle_live_test.py` — запускайте только при наличии
  ключей и только после согласия на расход квоты Kaggle; по умолчанию он не
  запускается в CI.

## Пример вызова (mock)

```python
from tools.graphics.kaggle_image import KaggleImage
from tools.graphics.kaggle_video import KaggleVideo

img = KaggleImage().execute({
    "prompt": "a harbor at dawn", "output_path": "projects/t/assets/img.png",
    "seed": 7, "mock": True,
})
vid = KaggleVideo().execute({
    "prompt": "a harbor at dawn", "output_path": "projects/t/assets/clip.mp4",
    "duration_seconds": 5, "seed": 7, "mock": True,
})
# img.data["mock"] is True, vid.data["mock"] is True
```

## Пример вызова (реальный Kaggle — нужны ключи)

Те же inputs без `"mock": True` и с заданными `KAGGLE_USERNAME`/`KAGGLE_KEY`
Те же inputs без `"mock": True` и с заданными `KAGGLE_USERNAME`/`KAGGLE_KEY` отправят ядро на Kaggle, отслеживают status и скачают результат.

## Что проверить перед слиянием

- `make test-contracts` проходит (включая новые тесты).
- `registry.discover()` находит `kaggle_image` и `kaggle_video`.
- Mock-генерация одной сцены создаёт файлы и metadata с `mock: true`.
- Секреты не попадают в дифф: `grep -R "KAGGLE_KEY\|KAGGLE_USERNAME" ` не должен
  находить реальных значений в отслеживаемых файлах.
