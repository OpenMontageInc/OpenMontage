#!/usr/bin/env python3
"""scripts/new_niche.py <slug> --base <pipeline> --lang <ru|kk|en>

Генерирует нишевый пакет для фабрики видео (ниша = параметр, конкретная ниша не
выбирается). Создаёт:
  - styles/<slug>.yaml          (плейбук на основе плейбука базового пайплайна)
  - pipeline_defs/<slug>.yaml   (копия базового пайплайна с именем <slug>)
  - templates/brief.<slug>.yaml (бриф с плейсхолдерами ниши, голоса и музыки)
  - запись темы в queue/topics.yaml

и валидирует результат схемами/загрузчиками репозитория.

Пример:
    python scripts/new_niche.py demo-niche --base animated-explainer --lang ru

Использование:
    scripts/new_niche.py <slug> --base <pipeline> --lang <ru|kk|en> [--force]
"""

from __future__ import annotations

import argparse
import copy
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

import yaml  # noqa: E402

SLUG_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
LANG_RE = re.compile(r"^(ru|kk|en)$")

# Голос-плейсхолдер по языку (edge-tts, бесплатный; см. docs/VOICES.md).
VOICE_PLACEHOLDER = {
    "ru": "ru-RU-DmitryNeural",
    "kk": "kk-KZ-AigulNeural",
    "en": "en-US-EmmaNeural",
}
# Музыка-плейсхолдер (ниша не выбрана).
MUSIC_PLACEHOLDER = "[ПЛЕЙСХОЛДЕР] музыка не выбрана"

TOPIC_MARKER = "# --- темы, добавленные new_niche.py ---"


class NicheError(Exception):
    """Ошибка генерации нишевого пакета."""


def _load_yaml(path: Path) -> dict:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


def _dump_yaml(data: dict) -> str:
    return yaml.safe_dump(data, allow_unicode=True, sort_keys=False, default_flow_style=False)


def _base_playbook_name(manifest: dict) -> str:
    """Первый рекомендованный плейбук базового пайплайна (или clean-professional)."""
    compatible = manifest.get("compatible_playbooks") or {}
    recommended = compatible.get("recommended") or []
    if recommended:
        return recommended[0]
    also = compatible.get("also_works") or []
    if also:
        return also[0]
    return "clean-professional"


def build_playbook(slug: str, base_playbook_name: str) -> dict:
    """Собирает styles/<slug>.yaml из базового плейбука с плейсхолдерами ниши."""
    base_path = REPO_ROOT / "styles" / f"{base_playbook_name}.yaml"
    if not base_path.is_file():
        raise NicheError(f"базовый плейбук не найден: styles/{base_playbook_name}.yaml")
    playbook = copy.deepcopy(_load_yaml(base_path))

    identity = playbook.setdefault("identity", {})
    identity["name"] = f"{slug} (niche placeholder)"
    identity["category"] = "custom"
    identity["mood"] = "[ПЛЕЙСХОЛДЕР] настроение ниши не выбрано"
    identity["pace"] = identity.get("pace", "moderate")
    identity["best_for"] = (
        f"[ПЛЕЙСХОЛДЕР] ниша '{slug}' не выбрана — плейбук унаследован от "
        f"'{base_playbook_name}', настройте под свою нишу"
    )

    audio = playbook.setdefault("audio", {})
    audio["voice_style"] = "[ПЛЕЙСХОЛДЕР] голос ниши не выбран (см. docs/VOICES.md)"
    audio["music_mood"] = MUSIC_PLACEHOLDER

    asset_gen = playbook.setdefault("asset_generation", {})
    asset_gen["image_prompt_prefix"] = (
        f"[ПЛЕЙСХОЛДЕР] стиль изображений для ниши '{slug}', "
        + str(asset_gen.get("image_prompt_prefix", ""))
    ).strip()

    quality = playbook.setdefault("quality_rules", [])
    if not isinstance(quality, list):
        quality = []
    quality.append(
        f"[NICHE={slug}] происхождение каждого ассета явное "
        "(mock/stock/kaggle/local) — тихая подмена запрещена"
    )
    playbook["quality_rules"] = quality

    return playbook


def build_pipeline(slug: str, base_pipeline: str) -> dict:
    """Собирает pipeline_defs/<slug>.yaml как копию базового манифеста."""
    base_path = REPO_ROOT / "pipeline_defs" / f"{base_pipeline}.yaml"
    if not base_path.is_file():
        raise NicheError(f"базовый пайплайн не найден: pipeline_defs/{base_pipeline}.yaml")
    manifest = copy.deepcopy(_load_yaml(base_path))
    manifest["name"] = slug
    manifest["description"] = (
        f"[ПЛЕЙСХОЛДЕР] ниша '{slug}' не выбрана. Копия пайплайна "
        f"'{base_pipeline}' с нишей-параметром. Настройте под свою нишу."
    )
    compatible = manifest.setdefault("compatible_playbooks", {})
    recommended = list(compatible.get("recommended") or [])
    if slug not in recommended:
        recommended.insert(0, slug)
    compatible["recommended"] = recommended
    compatible["custom_allowed"] = True
    return manifest


def build_brief(slug: str, lang: str) -> dict:
    """Собирает templates/brief.<slug>.yaml из общего шаблона."""
    template_path = REPO_ROOT / "templates" / "brief.template.yaml"
    if template_path.is_file():
        brief = copy.deepcopy(_load_yaml(template_path))
    else:
        brief = {"brief": {}}
    section = brief.setdefault("brief", {})
    section["topic_id"] = ""
    section["title"] = f"[ПЛЕЙСХОЛДЕР] {slug}"
    section["language"] = lang
    section["duration"] = section.get("duration", "60s")
    section["format"] = section.get("format", "shorts")
    section["platform"] = ""
    niche = section.setdefault("niche", {})
    niche["id"] = slug
    niche["description"] = "[ПЛЕЙСХОЛДЕР] ниша не выбрана — заполните после выбора"
    audio = section.setdefault("audio", {})
    audio["tts_provider"] = "edge_tts"
    audio["voice"] = VOICE_PLACEHOLDER[lang]
    audio["music_source"] = MUSIC_PLACEHOLDER
    pipeline = section.setdefault("pipeline", {})
    if isinstance(pipeline, str):
        section["pipeline"] = slug
    else:
        pipeline["name"] = slug
    section["status"] = "pending"
    return brief


def append_topic(slug: str, lang: str) -> None:
    """Добавляет тему в queue/topics.yaml (идемпотентно)."""
    topics_path = REPO_ROOT / "queue" / "topics.yaml"
    data = _load_yaml(topics_path) if topics_path.is_file() else {"version": 1, "topics": []}
    topics = data.setdefault("topics", [])
    if not isinstance(topics, list):
        raise NicheError("queue/topics.yaml: поле topics должно быть списком")
    topic_id = f"{slug}-topic-01"
    for t in topics:
        if isinstance(t, dict) and t.get("id") == topic_id:
            return  # уже есть
    topics.append(
        {
            "id": topic_id,
            "тема": f"[ПЛЕЙСХОЛДЕР] ниша '{slug}' не выбрана",
            "язык": lang,
            "длительность": "60s",
            "формат": "shorts",
            "статус": "pending",
            "project_id": "",
        }
    )
    header = (
        "# queue/topics.yaml — очередь фабрики видео (ниша = параметр)\n"
        "# Схема записи: id, тема, язык, длительность, формат, статус, project_id\n"
    )
    topics_path.parent.mkdir(parents=True, exist_ok=True)
    topics_path.write_text(header + _dump_yaml(data), encoding="utf-8")


def validate(slug: str) -> list[str]:
    """Валидирует созданный пакет загрузчиками/схемами репозитория."""
    checks: list[str] = []

    from styles.playbook_loader import load_playbook, validate_playbook

    playbook = load_playbook(slug)
    validate_playbook(playbook)
    checks.append(f"styles/{slug}.yaml: VALID (playbook schema)")

    from lib.pipeline_loader import load_pipeline

    manifest = load_pipeline(slug)
    if manifest.get("name") != slug:
        raise NicheError(f"pipeline_defs/{slug}.yaml: name != {slug}")
    checks.append(f"pipeline_defs/{slug}.yaml: VALID (pipeline manifest schema)")

    brief_path = REPO_ROOT / "templates" / f"brief.{slug}.yaml"
    brief = _load_yaml(brief_path)
    if not isinstance(brief, dict) or "brief" not in brief:
        raise NicheError(f"templates/brief.{slug}.yaml: неверная структура")
    checks.append(f"templates/brief.{slug}.yaml: VALID (yaml с brief)")

    topics = _load_yaml(REPO_ROOT / "queue" / "topics.yaml")
    ids = [t.get("id") for t in topics.get("topics", []) if isinstance(t, dict)]
    if f"{slug}-topic-01" not in ids:
        raise NicheError("queue/topics.yaml: тема не добавлена")
    checks.append(f"queue/topics.yaml: тема {slug}-topic-01 добавлена")
    return checks


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        description="Генератор нишевого пакета (ниша = параметр).",
    )
    parser.add_argument("slug", help="kebab-case идентификатор ниши, например demo-niche")
    parser.add_argument("--base", required=True, help="базовый пайплайн, например animated-explainer")
    parser.add_argument("--lang", required=True, choices=["ru", "kk", "en"], help="язык озвучки")
    parser.add_argument("--force", action="store_true", help="перезаписать существующие файлы")
    args = parser.parse_args(argv[1:])

    slug, base, lang = args.slug, args.base, args.lang
    if not SLUG_RE.match(slug):
        print(f"ОШИБКА: slug должен быть kebab-case: {slug!r}", file=sys.stderr)
        return 2

    playbook_path = REPO_ROOT / "styles" / f"{slug}.yaml"
    pipeline_path = REPO_ROOT / "pipeline_defs" / f"{slug}.yaml"
    brief_path = REPO_ROOT / "templates" / f"brief.{slug}.yaml"

    if not args.force:
        existing = [p for p in (playbook_path, pipeline_path, brief_path) if p.exists()]
        if existing:
            print(
                "ОШИБКА: уже существует (используйте --force): "
                + ", ".join(str(p.relative_to(REPO_ROOT)) for p in existing),
                file=sys.stderr,
            )
            return 1

    try:
        base_manifest = _load_yaml(REPO_ROOT / "pipeline_defs" / f"{base}.yaml")
    except FileNotFoundError:
        print(f"ОШИБКА: нет pipeline_defs/{base}.yaml", file=sys.stderr)
        return 2
    base_playbook = _base_playbook_name(base_manifest)

    try:
        playbook = build_playbook(slug, base_playbook)
        pipeline = build_pipeline(slug, base)
        brief = build_brief(slug, lang)

        playbook_path.write_text(_dump_yaml(playbook), encoding="utf-8")
        pipeline_path.write_text(_dump_yaml(pipeline), encoding="utf-8")
        brief_path.write_text(_dump_yaml(brief), encoding="utf-8")
        append_topic(slug, lang)

        checks = validate(slug)
    except NicheError as exc:
        print(f"ОШИБКА: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001
        print(f"ОШИБКА валидации: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1

    print(f"Нишевый пакет '{slug}' создан (base={base}, playbook={base_playbook}, lang={lang}):")
    for c in checks:
        print(f"  ✅ {c}")
    print()
    print("Дальше руками: настроить стиль, голос и музыку в созданных файлах (см. docs/NICHE_PACK.md).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
