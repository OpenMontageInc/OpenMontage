# Офлайн-бенчмарк подбора футажа и журнал решений

Дата: 2026-12-18. Реализация отложенного п. 8 из
[`footage-selection-proposals.md`](footage-selection-proposals.md) (без платных API,
без сети и без изменения production-поведения селекторов).

## Что запускается

- Скрипт: `scripts/footage_eval.py`.
- Набор кейсов: `tests/fixtures/footage_eval/cases.json` — 15 синтетических кейсов
  (4 сцены: офис ночью, пустая парковка, цех, дождь на окне).
- Кандидат порогов для демонстрации diff:
  `tests/fixtures/footage_eval/candidate_thresholds.json` (`max_hamming: 8`).
- Используются реальные классы инструментов `tools/graphics/pexels_image.py`,
  `tools/graphics/pixabay_image.py`, `tools/video/pexels_video.py`,
  `tools/video/pixabay_video.py`, но их HTTP-вызовы обслуживает встроенный
  `OfflineStockTransport`: он отдаёт синтетические JSON-ответы поиска и
  сгенерированные Pillow/ffmpeg PNG/MP4. Любой неизвестный URL немедленно
  выбрасывает ошибку — сетевой запрос невозможен.
- Политика исполнения та же, что у `image_selector` / `video_selector`:
  `lib/footage_execution.execute_provider_with_footage_policy`, затем
  `lib/footage_safety` и `lib/footage_dedup`. Production-код селекторов не менялся.
- API-ключи не нужны и не печатаются: внутри прогона подставляются фиктивные
  значения-заглушки и восстанавливаются после запуска; стоимость = `$0.00`.

Команды:

```bash
python scripts/footage_eval.py
python scripts/footage_eval.py --baseline --candidate
python scripts/footage_eval.py --baseline <config.json>
```

Артефакты прогона (`decision_log.json`, `metrics.json`, `comparison.json`,
синтетические медиа) пишутся в `projects/footage-eval/artifacts/` (каталог
`projects/` в `.gitignore`; медиа не коммитятся). Тесты:
`tests/tools/test_footage_eval.py` (`pytest -q tests/tools/test_footage_eval.py`).

## Синтетический набор и журнал решений (baseline, `max_hamming=6`)

Все 15 кейсов совпали с ожиданием: `decision_accuracy = 1.0000`.
В журнале по каждому кейсу фиксируются `query_variants`, `attempted_queries`,
`query_used`, `provider`, `scores` (`ranker: null`, т.к. ранжирующий слой п. 2
ещё не внедрён), `decision`, `reject_reason`, `selected_clip`, `visual_mode`
(`real_stock`), `fallback_used`, `safety`, `dedup`, `downloads`, `duration_ms`,
`cost_usd` и ожидаемые/фактические коды.

| Кейс | Инструмент | Что проверяет | Решение | Код |
| --- | --- | --- | --- | --- |
| `office_clean_pexels` | `pexels_image` | чистый кадр + валидный `safety_review` | selected | `OK` |
| `office_near_duplicate_pexels` | `pexels_image` | почти-дубль (dHash distance=2) после чистого | blocked | `FOOTAGE_DUPLICATE_BLOCKED` |
| `office_person_alt_pexels` | `pexels_image` | люди в `alt` (`businessman`, `portrait`) | blocked | `FOOTAGE_SAFETY_BLOCKED` |
| `office_logo_tags_pixabay` | `pixabay_image` | лого/бренд в `tags` | blocked | `FOOTAGE_SAFETY_BLOCKED` |
| `office_watermark_pexels_video` | `pexels_video` | водяной знак в `pexels_url` (`watermarked`) | blocked | `FOOTAGE_SAFETY_BLOCKED` |
| `office_unverified_pixabay` | `pixabay_image` | чистые метаданные, но нет `safety_review` | blocked | `FOOTAGE_SAFETY_UNVERIFIED` |
| `parking_clean_pixabay` | `pixabay_image` | чистый кадр | selected | `OK` |
| `parking_bad_review_flag_pixabay` | `pixabay_image` | `safety_review.contains_identifiable_people=true` | blocked | `FOOTAGE_SAFETY_BLOCKED` |
| `parking_query_variant_fallback_pixabay` | `pixabay_image` | 1-й query variant пуст, 2-й даёт чистый кадр | selected | `OK` |
| `factory_clean_pexels_video` | `pexels_video` | чистый видео-клип (3-кадровый dHash) | selected | `OK` |
| `factory_near_duplicate_pexels_video` | `pexels_video` | перекодированный почти-дубль (distance=1) | blocked | `FOOTAGE_DUPLICATE_BLOCKED` |
| `factory_exact_duplicate_pixabay_video` | `pixabay_video` | тот же файл от другого провайдера (SHA-256) | blocked | `FOOTAGE_DUPLICATE_BLOCKED` |
| `factory_person_query_pixabay_video` | `pixabay_video` | люди в query/tags (`workers`) | blocked | `FOOTAGE_SAFETY_BLOCKED` |
| `rain_clean_pixabay_video` | `pixabay_video` | чистый второй видео-клип | selected | `OK` |
| `rain_logo_query_pexels_video` | `pexels_video` | логотип в query (`logo`) | blocked | `FOOTAGE_SAFETY_BLOCKED` |

Проверено по журналу: у всех 10 заблокированных кейсов скачанный файл удалён
(`blocked_asset_removed=true`, `output_file_exists=false`), выполнена ровно одна
попытка запроса (нет тихой подмены другим кандидатом); у 5 выбранных файл на
месте и записан fingerprint. В кейсе с `query_variants` зафиксирован
`fallback_used=true` и две попытки (`empty office` → `empty parking lot`) — это
разрешённый перебор поисковых запросов до получения результата, а не подмена
заблокированного клипа.

## Метрики baseline

| Метрика | Значение |
| --- | --- |
| Кейсов | 15 |
| `decision_accuracy` | 1.0000 |
| Safety positive blocked | 6/6 (FN = 0, FNR = 0.0) |
| Safety false positives на чистых кейсах | 0/8 (FPR = 0.0) |
| Unverified fail-closed | 1/1 (`FOOTAGE_SAFETY_UNVERIFIED`) |
| Dedup duplicates blocked | 3/3 (FN = 0, FNR = 0.0) |
| Dedup false positives | 0 |
| `precision@1` (выбранные чистые / все выбранные) | 1.0 |
| `precision@3`, `nDCG@k` | `null` — тулы отдают первый результат, ранжирующего слоя нет |
| Среднее запросов на кейс | 1.07 |
| Среднее скачиваний на кейс | 1.00 |
| Средняя латентность (синтетика, локально) | ~32 ms |
| Стоимость | `$0.00` |
| Тихие подмены | 0 |

## Пороги срабатывания

### Safety-gate (fail-closed)

Порог срабатывания — **любая положительная находка = блокировка**; численного
confidence-порога у бесплатного лексического/аттестационного гейта нет:

1. любой флаг `contains_identifiable_people`, `contains_logos_or_trademarks`,
   `contains_watermark_or_foreign_text` в метаданных/`safety_review` равен `true`
   или не равен явно `false` → `FOOTAGE_SAFETY_BLOCKED`;
2. любое совпадение запрещённого термина (people / logo / brand / watermark /
   text) в query, tags, alt, title, description, URL, имени файла и др.
   метаданных → `FOOTAGE_SAFETY_BLOCKED` (совпадение по границе слова для
   латиницы, подстрока для кириллицы);
3. любой положительный результат детектора (`people_count > 0`, `logo_count > 0`,
   `watermark_count > 0`, `text_detected=true` и т.п.) → `FOOTAGE_SAFETY_BLOCKED`;
4. отсутствие валидной аттестации `safety_review` (`reviewed_by`, `reviewed_at`,
   `method`, три флага явно `false`) при отсутствии полного локального детектора →
   `FOOTAGE_SAFETY_UNVERIFIED` (тоже блокировка).

На синтетическом наборе ложных срабатываний safety-гейта нет: 0 из 8 чистых
кейсов (включая 3 дубликата чистого контента и 1 непроверенный) заблокированы
ошибочно; все 6 позитивных (люди/лого/водяной знак/флаг ревью) остановлены.
Ограничение: синтетические метаданные не проверяют визуальный детектор лиц/
логотипов на реальных кадрах — локальные детекторы (YOLO/PaddleOCR) в окружении
не установлены, поэтому реальные кадры по-прежнему требуют `safety_review`.

### Дедупликация

- Exact duplicate: SHA-256, порог — любое совпадение → `FOOTAGE_DUPLICATE_BLOCKED`.
- Near duplicate: 64-битный dHash (1 кадр для изображения, 3 кадра для видео),
  Hamming-порог `dedup_max_hamming`, baseline = **6**.

Калибровка на 60 синтетических PNG (1770 пар различных шаблонов) и 5
near-дублях (лёгкая яркость/шум):

- дистанции между различными шаблонами: минимум **12**, медиана **31**;
- дистанции near-дублей: `[2, 1, 1, 0, 1]`, максимум **2**;
- безопасный зазор: `2..11`; baseline `6` попадает в середину зазора.

| `max_hamming` | near-дубли пропущены | near recall | ложные дубли среди различных пар |
| --- | --- | --- | --- |
| 0 | 4/5 | 0.20 | 0/1770 (0.000000) |
| 2 | 0/5 | 1.00 | 0/1770 (0.000000) |
| 4 | 0/5 | 1.00 | 0/1770 (0.000000) |
| **6 (baseline)** | **0/5** | **1.00** | **0/1770 (0.000000)** |
| 8 | 0/5 | 1.00 | 0/1770 (0.000000) |
| 10 | 0/5 | 1.00 | 0/1770 (0.000000) |
| 12 | 0/5 | 1.00 | 1/1770 (0.000565) |
| 16 | 0/5 | 1.00 | 6/1770 (0.003390) |

Вывод: порог `0` слишком строгий (пропускает почти-дубли), `12+` даёт первые
ложные срабатывания; `6` оставляет запас в обе стороны и подтверждён на кейсах
(картинка distance=2, видео distance=1). Это калибровка на синтетике; перед
изменением порога на реальном футаже нужен golden set с реальными
перекодировками.

## Baseline vs candidate

`python scripts/footage_eval.py --baseline --candidate` печатает таблицу и diff
(`comparison.json`). Кандидат `candidate_hamming8` меняет только `max_hamming`
6→8:

- `decision_accuracy`: 1.0 → 1.0;
- safety/dedup FN и FP: 0 → 0;
- `decision_changes`: 0;
- `precision@1`: 1.0 → 1.0;
- `avg_queries`, `avg_downloads`, `total_cost_usd`: без изменений.

По правилу «изменение порогов не принимается без улучшения метрик» кандидат
отклонён: baseline `max_hamming=6` оставлен по умолчанию.

## Ограничения и что отложено

- В наборе только синтетические шаблоны, а не реальные превью Pexels/Pixabay;
  поэтому бенчмарк проверяет логику гейтов и порогов, но не качество
  семантического соответствия «сценарий ↔ кадр».
- `precision@3` и `nDCG@k` не считаются: текущие тулы возвращают первый
  результат, а ранжированный слой `preview → rank → top-k` (п. 2) и VLM/CLIP
  relevance (п. 3) не внедрялись из-за запрета платных API.
- Визуальные детекторы людей/логотипов/OCR не запускались (нет локальных
  моделей); safety-гейт проверяет метаданные, query, флаги и аттестацию
  `safety_review`.
- Production-селекторы и их поведение не изменялись; бенчмарк вызывает тот же
  policy-слой `execute_provider_with_footage_policy` напрямую.
