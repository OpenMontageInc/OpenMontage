#!/usr/bin/env python3
"""scripts/qa_check.py <project_id>

Проверка качества и происхождения ассетов проекта (трек D).

Проверяет:
  1. projects/<project_id>/renders/final.mp4 существует.
  2. ffprobe: длительность > 0, разрешение задано, есть аудиопоток, кадры не чёрные.
  3. projects/<project_id>/artifacts/asset_manifest.json существует.
  4. У каждого ассета указано происхождение (provider / model).
  5. Ассеты, где ожидалась генерация на Kaggle (expected_source == "kaggle"),
     но помечены mock/сток — ошибка.

Возвращает словарь {"passed", "failed", "failures", "error"}.
Никаких секретов в выводе и логах. Ключи только в .env / переменных окружения.
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

PROJECTS_DIR = Path("projects")


class QaError(Exception):
    pass


def _run(cmd: list[str], *, timeout: int = 120) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
        )
    except FileNotFoundError as exc:
        raise QaError(f"Command not found: {cmd[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        raise QaError(f"Command timed out: {' '.join(cmd)}") from exc


def _ffprobe_json(final_mp4: Path) -> dict[str, Any]:
    proc = _run(
        [
            "ffprobe",
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(final_mp4),
        ]
    )
    if proc.returncode != 0:
        raise QaError(f"ffprobe failed on {final_mp4}: {(proc.stderr or '').strip()}")
    return json.loads(proc.stdout or "{}")


def _has_black_segments(final_mp4: Path, threshold_seconds: float = 0.5) -> bool:
    proc = _run(
        [
            "ffmpeg",
            "-v",
            "info",
            "-i",
            str(final_mp4),
            "-vf",
            f"blackdetect=d={threshold_seconds}:pix_th=0.10",
            "-an",
            "-f",
            "null",
            "-",
        ]
    )
    stderr = (proc.stderr or "").strip()
    return any("blackdetect" in line.lower() for line in stderr.splitlines())


def _visual_diversity(project_dir: Path) -> dict[str, Any] | None:
    """Блокирующая проверка визуального разнообразия, если есть scene_plan."""
    plan_path = project_dir / "artifacts" / "scene_plan.json"
    if not plan_path.is_file():
        return None
    plan = json.loads(plan_path.read_text(encoding="utf-8"))
    repo_root = Path(__file__).resolve().parent.parent
    if str(repo_root) not in sys.path:
        sys.path.insert(0, str(repo_root))
    from lib.visual_diversity import check_visual_diversity

    scenes = plan.get("scenes") or []
    meta = plan.get("metadata") or {}
    transitions = [
        str(s.get("transition_in")) for s in scenes
        if isinstance(s, dict) and s.get("transition_in")
    ]
    if not transitions and meta.get("transitions_sequence"):
        transitions = [str(x) for x in meta["transitions_sequence"]]
    report = check_visual_diversity(
        scenes,
        meta.get("visual_types") or {},
        transitions=transitions,
        focus_changes=meta.get("focus_changes") or {},
    )
    return {
        key: report[key]
        for key in ("passed", "unique_types", "counts_seconds", "shares", "failures")
    }


def _load_manifest(project_dir: Path) -> dict[str, Any] | None:
    path = project_dir / "artifacts" / "asset_manifest.json"
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def _asset_has_provenance(asset: dict[str, Any]) -> bool:
    return bool(asset.get("provider") or asset.get("model") or asset.get("source_tool"))


def _is_mock_or_stock(asset: dict[str, Any]) -> bool:
    text = " ".join(
        str(asset.get(k, "")) for k in ("provider", "model", "source_tool", "kind", "subtype", "mode", "generation_summary")
    ).lower()
    return any(marker in text for marker in ("mock", "stock", "placeholder", "kaggle-mock"))


def qa_check(project_id: str) -> dict[str, Any]:
    project_dir = PROJECTS_DIR / project_id
    failures: list[str] = []
    error: str | None = None

    if not project_dir.is_dir():
        return {
            "passed": False,
            "failed": 1,
            "failures": [f"проект не найден: {project_dir}"],
            "error": f"project not found: {project_dir}",
        }

    final_mp4 = project_dir / "renders" / "final.mp4"

    # 1. final.mp4 exists
    if not final_mp4.is_file():
        failures.append("final.mp4 не найден: renders/final.mp4")
    else:
        # 2. ffprobe checks
        try:
            info = _ffprobe_json(final_mp4)
        except QaError as exc:
            failures.append(f"ffprobe не прошёл: {exc}")
            info = {}

        streams = info.get("streams", []) if isinstance(info, dict) else []
        video_streams = [s for s in streams if s.get("codec_type") == "video"]
        audio_streams = [s for s in streams if s.get("codec_type") == "audio"]
        fmt = info.get("format", {}) if isinstance(info, dict) else {}

        duration = fmt.get("duration")
        if not duration:
            failures.append("длительность не определена")
        else:
            try:
                if float(duration) <= 0:
                    failures.append(f"длительность <= 0: {duration}")
            except (TypeError, ValueError):
                failures.append(f"некорректная длительность: {duration}")

        if not video_streams:
            failures.append("видеопоток не найден")
        else:
            vs = video_streams[0]
            if not (vs.get("width") and vs.get("height")):
                failures.append("разрешение не задано")

        if not audio_streams:
            failures.append("аудиопоток не найден")

        if _has_black_segments(final_mp4):
            failures.append("обнаружены чёрные сегменты кадра")

    # 3, 4, 5. asset_manifest + provenance + mock/stock where Kaggle expected
    manifest = _load_manifest(project_dir)
    if manifest is None:
        failures.append("asset_manifest не найден: artifacts/asset_manifest.json")
    else:
        expected_source = manifest.get("expected_source")
        assets = manifest.get("assets", [])
        if not isinstance(assets, list):
            assets = []
        for asset in assets:
            aid = asset.get("path") or asset.get("id") or "<без id>"
            if not _asset_has_provenance(asset):
                failures.append(f"ассет {aid} без происхождения (provider/model/source_tool)")
            if expected_source == "kaggle" and _is_mock_or_stock(asset):
                failures.append(
                    f"ассет {aid} помечен как mock/сток, но ожидалась генерация Kaggle"
                )

    # 6. Блокирующая проверка визуального разнообразия (если есть scene_plan).
    visual = None
    try:
        visual = _visual_diversity(project_dir)
    except Exception as exc:  # noqa: BLE001 - ошибка гейта должна быть видима
        failures.append(f"visual diversity: ошибка проверки: {exc}")
    if visual is not None and not visual["passed"]:
        failures.extend(f"visual diversity: {f}" for f in visual["failures"])

    passed = len(failures) == 0
    return {
        "passed": passed,
        "failed": len(failures),
        "failures": failures,
        "error": error,
        "visual_diversity": visual,
    }


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("Использование: python scripts/qa_check.py <project_id>", file=sys.stderr)
        return 2
    report = qa_check(argv[1])
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
