# docs/NICHE_PACK.md — нишевый пакет: что генерируется и что менять руками

Ниша — параметр (`NICHE`), конкретная ниша не выбрана. Пакет создаётся командой:

```
scripts/new_niche.py <slug> --base <пайплайн> --lang <ru|kk|en>
```

Пример:

```
python scripts/new_niche.py demo-niche --base animated-explainer --lang ru
```

## Что создаётся

| Файл | Назначение |
|------|------------|
| `styles/<slug>.yaml` | Плейбук на основе первого рекомендованного плейбука базового пайплайна (обычно `clean-professional`) |
| `pipeline_defs/<slug>.yaml` | Копия базового манифеста с `name: <slug>` и новым плейбуком в `compatible_playbooks.recommended` |
| `templates/brief.<slug>.yaml` | Бриф с плейсхолдерами ниши, голосом по языку и музыкой |
| `queue/topics.yaml` | Новая запись темы `<slug>-topic-01` со статусом `pending` (идемпотентно) |

Все файлы валидируются загрузчиками репозитория:
`styles.playbook_loader.validate_playbook`, `lib.pipeline_loader.load_pipeline`,
yaml-структура брифа и наличие темы в очереди.

## Что менять руками после генерации

1. **`styles/<slug>.yaml`**
   - `identity.mood` / `identity.best_for` — заменить плейсхолдер на реальное описание ниши.
   - `visual_language.color_palette` — цвета под нишу (проверить контраст: `validate_contrast`).
   - `typography` — шрифты (для ru/kk нужна кириллица, см. `docs/VOICES.md`).
   - `audio.voice_style` / `audio.music_mood` — голос и музыка.
   - `asset_generation.image_prompt_prefix` — стиль изображений (сейчас с префиксом `[ПЛЕЙСХОЛДЕР]`).

2. **`pipeline_defs/<slug>.yaml`**
   - `description` — убрать плейсхолдер.
   - `compatible_playbooks.recommended/also_works` — привести к вашим плейбукам.
   - Этапы/инструменты обычно не трогаются (копия базового пайплайна).

3. **`templates/brief.<slug>.yaml`**
   - `brief.niche.description` — заполнить.
   - `brief.audio.voice` (по умолчанию edge-tts по языку) и `brief.audio.music_source`.
   - `brief.visual.style_playbook` / `render_runtime`.

4. **`queue/topics.yaml`**
   - Заменить `тема` плейсхолдер на реальную тему, проверить `язык`, `длительность`, `формат`.

## Проверка и чистка

```
# Проверить пакет
python scripts/new_niche.py demo-niche --base animated-explainer --lang ru
python -m pytest tests/contracts/test_pipeline_catalog.py tests/styles/ -q

# Убрать за собой (demo-niche)
rm -f styles/demo-niche.yaml pipeline_defs/demo-niche.yaml templates/brief.demo-niche.yaml
git checkout -- queue/topics.yaml
```

## Правила

- Ядро OpenMontage не правится — генерируются только новые файлы.
- Нишевые сценарии и плейбуки не пишутся, пока ниша не выбрана.
- Происхождение ассетов всегда явное: `mock`, `stock`, `kaggle`, `local`.
