# docs/PROGRESS.md — прогресс реализации GOAL_FULL.md

Формат записи (одна запись на сеанс/трек, добавлять в начало):

```
## <дата> — <трек> (коммит <короткий хеш>)

### Сделано
- ...

### Далее
- ...

### Заблокировано
- ... (или «нет»)
```

---

## 2026-12-09 (сеанс 3) — завершение GOAL_FULL (track/P)

### Сделано
- P0.5 new_niche.py + NICHE_PACK.md (track/I); P0.6 factory.yaml/factory-run/results.csv (track/J);
  P0.7 учёт квоты Kaggle + usage_report.py (track/K); P1.8 thumbnail_gen (track/L);
  P1.9 youtube_publish dry-run + PUBLISH.md (track/M); P1.10 субтитры ru/kk + кириллические шрифты (track/N);
  P1.11 kaggle live smoke — заблокирован авторизацией Kaggle (track/O, BLOCKERS.md).
- P2: Makefile-цели (factory-doctor, e2e, new-niche, usage), ANALYTICS.md, единая инструкция в FACTORY.md.
- factory_doctor: реальная проверка авторизации Kaggle (warn при отказе).
- Итоговый отчёт: docs/GOAL_FULL_REPORT.md.

### Далее
- Человеку: выбрать нишу → `new_niche.py`; при необходимости выдать `KAGGLE_API_TOKEN` для живого Kaggle.

### Заблокировано
- Живой Kaggle smoke: нужен `KAGGLE_API_TOKEN`/OAuth от человека (BLOCKERS.md).


## 2026-12-09 (сеанс 2) — track/H: e2e без ключей

### Сделано
- P0.1: docs/PROGRESS.md, scripts/resume_check.sh, раздел «продолжение в новом аккаунте» в docs/FACTORY.md (слито в main).
- P0.2: scripts/factory_doctor.py + make factory-doctor (слито в main).
- P0.3: tools/audio/edge_tts.py (ru/kk/en, бесплатно) + docs/VOICES.md (слито в main).
- P0.4: scripts/e2e_demo.sh <id> работает: pass на валидном, fail на подменённом ассете. По пути исправлен баг qa_check.py (blackdetect искался как «black_detect», а ffmpeg пишет «blackdetect»).

### Далее
- Слить track/H в main.
- P0.5: scripts/new_niche.py + docs/NICHE_PACK.md.
- P0.6: factory-run.md, factory.yaml, queue/results.csv.
- P0.7: учёт квоты Kaggle + usage_report.py.
- P1: thumbnail_gen, youtube_publish, субтитры ru/kk, живой Kaggle smoke.

### Заблокировано
нет


## 2026-12-09 (сеанс 1) — track/E: возобновляемость (коммит 048318a)

### Сделано
- GOAL_FULL.md создан (полный текст с Git-правилами G1–G7, P0/P1/P2).
- .gitignore дополнен: .kaggle/, kaggle.json, .kaggle-work/, logs/, *.wav, *.mp3 (ч runtime-артефакты и секреты не попадают в коммиты).
- Создана ветка track/E, коммит запушен в origin.

### Далее
- scripts/resume_check.sh (git status, git log -1, непушнутые коммиты, незавершённое из PROGRESS.md).
- Раздел в docs/FACTORY.md: как продолжить в новом аккаунте.
- track/F: scripts/factory_doctor.py + make factory-doctor.

### Заблокировано
нет
