# Kaggle live smoke report

- дата: 2026-12-18T13:13:01.531881+00:00
- ключи: заданы (KAGGLE_USERNAME / KAGGLE_KEY; значения не пишутся)

- kaggle_image: FAIL (Kaggle kernel 'forts845/om-kaggle-flux-image' did not reach a terminal status within 180s. Last observed: forts845/om-kaggle-flux-image has status "KernelWorkerStatus.QUEUED")
- kaggle_video: FAIL (Kaggle kernel 'forts845/om-kaggle-ltx-video' did not reach a terminal status within 180s. Last observed: forts845/om-kaggle-ltx-video has status "KernelWorkerStatus.QUEUED")

- итог: FAIL

## Примечание (2026-12-18)
- Повторный живой запуск `scripts/kaggle_live_smoke.py`: авторизация и `kaggle kernels push` прошли, mock не использовался.
- Опрос ограничен 180 с на инструмент (вместо 1800 с), чтобы зафиксировать текущее состояние очереди без часового ожидания; оба ядра остались `KernelWorkerStatus.QUEUED`.
- Квота Kaggle не расходовалась: GPU 0.00h использовано, 30.00h осталось.
- Реальные ассеты через Kaggle не сгенерированы; тихой подмены на сток/другого провайдера нет.
