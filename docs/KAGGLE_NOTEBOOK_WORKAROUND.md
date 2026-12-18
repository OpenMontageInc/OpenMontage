# Kaggle QUEUED error — исследование и рабочий обходной путь (2026-12-18)

## Симптом
`kaggle kernels push` для GPU-ядра (T4/L4) принимается, но `kaggle kernels status`
остаётся `KernelWorkerStatus.QUEUED` дольше 5 минут (в проверке — 9–19+ минут).
CPU-ядра при этом стартуют и завершаются.

## Что нашлось в интернете
- Kaggle Product Feedback, `[Product update] Update on Queue Times`
  (https://www.kaggle.com/discussions/product-feedback/766456, 2026-12-09):
  спрос вырос вдвое, очередь длинная; для non-interactive/API-запусков баннер
  очереди не показывается, `Queued` — это ожидание VM, а не ошибка кода.
  Рекомендация Kaggle: если GPU не обязателен — запускать на CPU; для сохранения
  кода без прогона — Quick Save (`--no-run`).
- `[Bug] T4 x2 GPU sessions stuck in queued since ~3 Dec — allocation failure`
  (https://www.kaggle.com/discussions/product-feedback/766023, 2026-12-08):
  GPU-ядра через API висят в `queued` днями; квота при этом не расходуется.
- В комментариях к 766456 (2026-12-17) пользователи отмечают, что очередь
  пропадает после прохождения phone/face verification (ручное действие в аккаунте).
- Совет из r/kaggle: перед новым push удалить зависшее ядро
  (`kaggle kernels delete -y <user>/<slug>`), подождать ~30 с и отправить заново.

## Что проверено 2026-12-18
- Удаление старых queued-ядер и повторный push: не помогло.
- Свежие GPU-ядра: `NvidiaTeslaT4` (script и notebook), `NvidiaL4`,
  `NvidiaL4X1` — все оставались `QUEUED` >5 мин (T4 9 мин, L4X1 19 мин).
- A100/H100/RtxPro6000 — push принимается, но также `QUEUED`.
- Интерактивная сессия через `CreateKernelSession` (kagglesdk) — операция
  зависает в ожидании, отменена.
- CPU-ядро `forts845/om-kaggle-probe-cpu` — `COMPLETE` (ожидание ~3.5 мин).

## Рабочий ноутбук (CPU)
Создано ядро `forts845/om-kaggle-cpu-gen` (`enable_gpu: false`,
`enable_internet: true`): загружает `stabilityai/sd-turbo` и генерирует
изображение 512×512 на CPU за 1 шаг.

- Статус: `KernelWorkerStatus.COMPLETE` (ожидание ~24 с, выполнение ~2.5 мин).
- Лог: `CPU_GEN_OK ... "output": "/kaggle/working/outputs/cpu_generated.png"`.
- Артефакт скачан через `kaggle kernels output`:
  `projects/kaggle-live-smoke/assets/images/cpu_generated.png`
  (388 933 байта, 512×512 RGB, не пустой/не заглушка).
- Манифест: `projects/kaggle-live-smoke/assets/images/cpu_generated_manifest.json`.

## Практический вывод
- Для «просто запустить ноутбук и получить реальный ассет» сейчас работает
  CPU-путь (sd-turbo), без mock и без тихой подмены.
- `kaggle_image`/`kaggle_video` (FLUX/LTX на GPU) остаются заблокированы
  внешней GPU-очередью Kaggle; для них нужно либо дождаться слота, либо
  пройти phone/face verification в аккаунте Kaggle (действие человека).
