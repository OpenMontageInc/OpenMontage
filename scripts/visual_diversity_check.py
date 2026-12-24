#!/usr/bin/env python3
"""scripts/visual_diversity_check.py <project_id>

Проверяет визуальную квоту ниши corporate-falls (GOAL_VISUAL, трек B):
- видео длиннее 90 секунд: минимум 4 разных типа подачи;
- ни один тип не занимает больше 40% хронометража.

Типы берутся из `metadata.visual_types` в scene_plan (или edit_decisions):
  {scene_id: diagram|abstract_2d|kinetic_type|comparison|archival}
Если классификации нет, тип выводится из scene.type и попадает в warnings.

Примеры:
  python scripts/visual_diversity_check.py corporate-falls-topic-04
  python scripts/visual_diversity_check.py --scene-plan path/to/scene_plan.json --json
  python scripts/visual_diversity_check.py --edit-decisions path/to/edit_decisions.json

Exit code: 0 = pass, 1 = fail, 2 = ошибка входа.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from lib.visual_diversity import (  # noqa: E402
    VISUAL_MODES,
    VisualDiversityError,
    check_visual_diversity,
    format_report,
)


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise VisualDiversityError(f"Файл не найден: {path}")
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise VisualDiversityError(f"Некорректный JSON в {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise VisualDiversityError(f"Ожидался JSON-объект: {path}")
    return data


def _visual_types(artifact: dict) -> dict[str, str]:
    meta = artifact.get("metadata") or {}
    mapping = meta.get("visual_types") or {}
    if not isinstance(mapping, dict):
        raise VisualDiversityError("metadata.visual_types должен быть объектом {scene_id: type}")
    return {str(k): str(v) for k, v in mapping.items()}


def _scenes_from_edit_decisions(artifact: dict) -> list[dict]:
    scenes = []
    for cut in artifact.get("cuts") or []:
        if not isinstance(cut, dict):
            continue
        scenes.append({
            "id": cut.get("id"),
            "type": cut.get("scene_type") or "animation",
            "start_seconds": cut.get("in_seconds"),
            "end_seconds": cut.get("out_seconds"),
        })
    return scenes


def _self_test() -> int:
    """Проверяет, что гейт действительно блокирует плохой набор."""
    scenes = [
        {"id": f"s{i:02d}", "type": "animation", "start_seconds": (i - 1) * 5.0, "end_seconds": i * 5.0}
        for i in range(1, 21)
    ]
    bad = check_visual_diversity(scenes, {s["id"]: "diagram" for s in scenes})
    good = check_visual_diversity(
        scenes, {s["id"]: VISUAL_MODES[(i - 1) % 4] for i, s in enumerate(scenes, 1)}
    )
    bad_transitions = check_visual_diversity(
        scenes,
        {s["id"]: VISUAL_MODES[(i - 1) % 4] for i, s in enumerate(scenes, 1)},
        transitions=["fade", "fade", "fade"],
    )
    ok = (not bad["passed"]) and good["passed"] and (not bad_transitions["passed"])
    print("self-test OK: only-charts=fail, 4-types=pass, 3x-fade=fail" if ok
          else "self-test FAILED")
    return 0 if ok else 1


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description="Проверка визуального разнообразия (corporate-falls).")
    parser.add_argument("--self-test", action="store_true", help="проверить сам гейт на фикстурах")
    parser.add_argument("project_id", nargs="?", help="id проекта в projects/")
    parser.add_argument("--scene-plan", help="путь к scene_plan.json")
    parser.add_argument("--edit-decisions", help="путь к edit_decisions.json (если нет scene_plan)")
    parser.add_argument("--visual-types", help="JSON-файл с {scene_id: visual_type} (переопределение)")
    parser.add_argument("--min-types", type=int, default=4)
    parser.add_argument("--max-share", type=float, default=0.40)
    parser.add_argument("--threshold", type=float, default=90.0, help="порог длительности в секундах")
    parser.add_argument("--max-scene-seconds", type=float, default=8.0, help="лимит сцены без смены фокуса")
    parser.add_argument("--json", action="store_true", help="машиночитаемый вывод")
    args = parser.parse_args(argv[1:])

    if args.self_test:
        return _self_test()

    try:
        if args.scene_plan:
            artifact_path = Path(args.scene_plan)
            artifact = _load_json(artifact_path)
            scenes = artifact.get("scenes") or []
        elif args.edit_decisions:
            artifact_path = Path(args.edit_decisions)
            artifact = _load_json(artifact_path)
            scenes = _scenes_from_edit_decisions(artifact)
        elif args.project_id:
            base = REPO_ROOT / "projects" / args.project_id / "artifacts"
            sp = base / "scene_plan.json"
            ed = base / "edit_decisions.json"
            artifact_path = sp if sp.is_file() else ed
            artifact = _load_json(artifact_path)
            scenes = artifact.get("scenes") or _scenes_from_edit_decisions(artifact)
        else:
            parser.error("нужен project_id или --scene-plan/--edit-decisions")

        visual_types = _visual_types(artifact)
        if args.visual_types:
            visual_types = _visual_types(_load_json(Path(args.visual_types)))
        meta = artifact.get("metadata") or {}
        transitions = [str(s.get("transition_in")) for s in scenes if s.get("transition_in")]
        if not transitions and meta.get("transitions_sequence"):
            transitions = [str(x) for x in meta["transitions_sequence"]]
        focus_changes = meta.get("focus_changes") or {}

        report = check_visual_diversity(
            scenes,
            visual_types,
            min_types=args.min_types,
            max_share=args.max_share,
            threshold_seconds=args.threshold,
            transitions=transitions,
            focus_changes=focus_changes,
            max_scene_seconds=args.max_scene_seconds,
        )
        report["artifact"] = str(artifact_path)
        output = json.dumps(report, ensure_ascii=False, indent=2) if args.json else format_report(report)
        print(output)
        return 0 if report["passed"] else 1
    except VisualDiversityError as exc:
        print(f"ОШИБКА: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
