#!/usr/bin/env python3
"""scripts/originality_check.py <project_id> [--threshold 0.6] [--json]

Channel Originality Report (GOAL_EVIDENCE трек C).

Сравнивает proposal/script нового проекта с последними 10 проектами того же NICHE:
  - editorial_thesis (из proposal/brief),
  - central_question,
  - hook (первые строки/заголовок),
  - структура сцен (последовательность типов/длительностей).

Формула — простая эвристика (пересечение ключевых слов Jaccard + структура
SequenceMatcher), не ML. Если схожесть выше порога, proposal-гейт требует
явного подтверждения человека.

Код возврата: 1 если схожесть выше порога (флаг), иначе 0.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from difflib import SequenceMatcher
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROJECTS_DIR = REPO_ROOT / "projects"
DEFAULT_THRESHOLD = 0.6
COMPARE_WINDOW = 10

# Веса компонентов (простая эвристика).
WEIGHTS = {
    "editorial_thesis": 0.40,
    "central_question": 0.25,
    "hook": 0.15,
    "structure": 0.20,
}

_STOPWORDS = {
    "и", "в", "во", "не", "что", "он", "на", "я", "с", "со", "как", "а", "то",
    "все", "она", "так", "его", "но", "да", "ты", "к", "у", "же", "вы", "за",
    "бы", "по", "только", "ее", "мне", "было", "вот", "от", "меня", "еще",
    "нет", "о", "из", "ему", "теперь", "когда", "даже", "ну", "вдруг", "ли",
    "если", "уже", "или", "ни", "быть", "был", "него", "до", "вас", "нибудь",
    "опять", "уж", "вам", "ведь", "там", "потом", "себя", "ничего", "ей",
    "может", "они", "тут", "где", "есть", "надо", "ней", "для", "мы", "тебя",
    "их", "чем", "была", "сам", "чтоб", "без", "будто", "чего", "раз", "тоже",
    "себе", "под", "будет", "ж", "тогда", "кто", "этот", "того", "потому",
    "этого", "какой", "совсем", "ним", "здесь", "этом", "один", "почти",
    "мой", "тем", "чтобы", "нее", "сейчас", "были", "куда", "зачем", "всех",
    "никогда", "можно", "при", "наконец", "два", "об", "другой", "хоть",
    "после", "над", "больше", "тот", "через", "эти", "нас", "про", "всего",
    "них", "какая", "много", "разве", "три", "эту", "моя", "впрочем", "хорошо",
    "свою", "этой", "перед", "иногда", "лучше", "чуть", "том", "нельзя",
    "такой", "им", "более", "всегда", "конечно", "всю", "между", "the", "a",
    "an", "and", "or", "of", "to", "in", "on", "for", "with", "is", "was",
    "were", "by", "at", "from", "that", "this", "it", "as", "its",
}


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-zа-яё0-9]+", (text or "").lower())
    return {w for w in words if len(w) > 2 and w not in _STOPWORDS}


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 0.0
    return len(a & b) / max(1, len(a | b))


def _load_yaml_or_json(path: Path) -> dict[str, Any] | None:
    try:
        text = path.read_text(encoding="utf-8")
        if path.suffix.lower() in (".yaml", ".yml"):
            import yaml

            data = yaml.safe_load(text)
        else:
            data = json.loads(text)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def load_project_features(project_dir: Path) -> dict[str, Any] | None:
    """Собирает признаки проекта: thesis, question, hook, структура, niche."""
    artifacts = project_dir / "artifacts"
    if not artifacts.is_dir():
        return None

    proposal = None
    brief = None
    script = None
    for name, target in (
        ("proposal_packet.json", "proposal"),
        ("proposal_packet.yaml", "proposal"),
        ("brief.yaml", "brief"),
        ("brief.json", "brief"),
        ("script.yaml", "script"),
        ("script.json", "script"),
    ):
        path = artifacts / name
        if not path.is_file():
            continue
        data = _load_yaml_or_json(path)
        if data is None:
            continue
        if target == "proposal" and proposal is None:
            proposal = data
        elif target == "brief" and brief is None:
            brief = data
        elif target == "script" and script is None:
            script = data

    if proposal is None and brief is None and script is None:
        return None

    proposal = proposal or {}
    brief = brief or {}
    script = script or {}
    brief_body = brief.get("brief") if isinstance(brief.get("brief"), dict) else brief

    thesis = (
        proposal.get("editorial_thesis")
        or brief_body.get("editorial_thesis")
        or proposal.get("selected_concept", {}).get("rationale")
        or ""
    )
    question = proposal.get("central_question") or brief_body.get("central_question") or ""
    hook = ""
    options = proposal.get("concept_options") or []
    selected = proposal.get("selected_concept") or {}
    selected_id = selected.get("concept_id")
    for option in options:
        if isinstance(option, dict) and (selected_id is None or option.get("id") == selected_id):
            hook = option.get("hook") or ""
            break
    if not hook:
        hook = brief_body.get("title") or ""
    if not hook and script.get("sections"):
        hook = str(script["sections"][0].get("text", ""))[:200]

    structure: list[str] = []
    for section in script.get("sections") or []:
        if isinstance(section, dict):
            structure.append(str(section.get("id") or section.get("type") or "section"))
    if not structure:
        for option in options[:1]:
            for kp in (option or {}).get("key_points") or []:
                structure.append(str(kp)[:40])

    niche_raw = proposal.get("metadata", {}).get("niche")
    if not niche_raw:
        brief_niche = brief_body.get("niche")
        niche_raw = brief_niche.get("id") if isinstance(brief_niche, dict) else brief_niche
    niche = str(niche_raw or "")

    return {
        "project_id": project_dir.name,
        "niche": str(niche or ""),
        "editorial_thesis": str(thesis),
        "central_question": str(question),
        "hook": str(hook),
        "structure": structure,
    }


def _recent_projects(projects_dir: Path, exclude: str) -> list[Path]:
    dirs = [
        p for p in projects_dir.iterdir()
        if p.is_dir() and p.name != exclude and (p / "artifacts").is_dir()
    ]
    dirs.sort(key=lambda p: (p / "artifacts").stat().st_mtime, reverse=True)
    return dirs


def compare_features(new: dict[str, Any], old: dict[str, Any]) -> dict[str, Any]:
    """Схожесть двух проектов по 4 компонентам + взвешенный итог."""
    thesis = _jaccard(_tokens(new["editorial_thesis"]), _tokens(old["editorial_thesis"]))
    question = _jaccard(_tokens(new["central_question"]), _tokens(old["central_question"]))
    hook = _jaccard(_tokens(new["hook"]), _tokens(old["hook"]))
    structure = SequenceMatcher(
        None, new["structure"], old["structure"]
    ).ratio() if (new["structure"] or old["structure"]) else 0.0
    total = (
        WEIGHTS["editorial_thesis"] * thesis
        + WEIGHTS["central_question"] * question
        + WEIGHTS["hook"] * hook
        + WEIGHTS["structure"] * structure
    )
    return {
        "project_id": old["project_id"],
        "similarity": round(total, 3),
        "components": {
            "editorial_thesis": round(thesis, 3),
            "central_question": round(question, 3),
            "hook": round(hook, 3),
            "structure": round(structure, 3),
        },
    }


def check_originality(
    project_id: str,
    *,
    projects_dir: Path | None = None,
    threshold: float = DEFAULT_THRESHOLD,
) -> dict[str, Any]:
    """Сравнивает проект с последними 10 проектами того же NICHE.

    Возвращает {"project_id", "threshold", "flagged", "matches": [...], "gate"}.
    """
    base = Path(projects_dir) if projects_dir is not None else DEFAULT_PROJECTS_DIR
    project_dir = base / project_id
    if not project_dir.is_dir():
        raise FileNotFoundError(f"проект не найден: {project_dir}")

    new = load_project_features(project_dir)
    if new is None:
        raise FileNotFoundError(f"нет артефактов (proposal/brief/script) в {project_dir / 'artifacts'}")

    matches: list[dict[str, Any]] = []
    for other_dir in _recent_projects(base, exclude=project_id):
        old = load_project_features(other_dir)
        if old is None:
            continue
        # Сравниваем только проекты того же NICHE (если ниша указана у обоих).
        if new["niche"] and old["niche"] and new["niche"] != old["niche"]:
            continue
        matches.append(compare_features(new, old))
        if len(matches) >= COMPARE_WINDOW:
            break

    matches.sort(key=lambda m: m["similarity"], reverse=True)
    top = matches[0]["similarity"] if matches else 0.0
    flagged = top >= threshold
    return {
        "project_id": project_id,
        "niche": new["niche"],
        "threshold": threshold,
        "flagged": flagged,
        "max_similarity": top,
        "matches": matches,
        "gate": (
            "proposal-гейт: схожесть выше порога — требуется явное подтверждение человека"
            if flagged
            else "proposal-гейт: схожесть в норме, можно авто-проход"
        ),
    }


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Channel Originality Report")
    parser.add_argument("project_id")
    parser.add_argument("--threshold", type=float, default=DEFAULT_THRESHOLD)
    parser.add_argument("--projects-dir", type=str, default=None)
    parser.add_argument("--json", action="store_true", help="вывести только JSON")
    args = parser.parse_args(argv[1:])

    try:
        report = check_originality(
            args.project_id,
            projects_dir=Path(args.projects_dir) if args.projects_dir else None,
            threshold=args.threshold,
        )
    except FileNotFoundError as exc:
        print(f"ОШИБКА: {exc}", file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"Channel Originality Report: {report['project_id']} (niche={report['niche'] or '-'})")
        print(f"  порог: {report['threshold']}  макс. схожесть: {report['max_similarity']}")
        for match in report["matches"]:
            print(f"  - {match['project_id']}: {match['similarity']} {match['components']}")
        print(f"  {report['gate']}")
    return 1 if report["flagged"] else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
