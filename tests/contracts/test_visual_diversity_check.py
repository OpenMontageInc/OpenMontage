"""Тесты визуальной квоты corporate-falls (GOAL_VISUAL_FIX, трек B)."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from lib.visual_diversity import (
    VISUAL_MODES,
    VisualDiversityError,
    check_visual_diversity,
    infer_visual_type,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "visual_diversity_check.py"


def _scenes(durations: list[float], scene_type: str = "animation") -> list[dict]:
    scenes, t = [], 0.0
    for i, dur in enumerate(durations, 1):
        scenes.append({
            "id": f"s{i:02d}",
            "type": scene_type,
            "start_seconds": round(t, 3),
            "end_seconds": round(t + dur, 3),
            "transition_in": ["fade", "slide", "wipe", "cut"][(i - 1) % 4],
        })
        t += dur
    return scenes


def _balanced_mapping(scenes: list[dict]) -> dict[str, str]:
    return {s["id"]: VISUAL_MODES[i % 4] for i, s in enumerate(scenes)}


def _base() -> list[dict]:
    return _scenes([8.0] * 13)  # 104 s


def test_all_charts_fails() -> None:
    scenes = _scenes([8.0] * 13, "diagram")
    report = check_visual_diversity(scenes)
    assert report["passed"] is False
    assert report["unique_types"] == 1
    assert any("типов визуальной подачи" in f for f in report["failures"])
    assert any("diagram" in f and "> 40%" in f for f in report["failures"])


def test_four_types_passes() -> None:
    scenes = _base()
    report = check_visual_diversity(scenes, _balanced_mapping(scenes))
    assert report["passed"] is True
    assert report["unique_types"] == 4
    assert max(report["shares"].values()) <= 0.40


def test_five_types_balanced_passes() -> None:
    scenes = _base()
    mapping = {s["id"]: VISUAL_MODES[i % 5] for i, s in enumerate(scenes)}
    report = check_visual_diversity(scenes, mapping)
    assert report["passed"] is True
    assert report["unique_types"] == 5


def test_dominant_type_fails() -> None:
    scenes = _scenes([8.0] * 12)  # 96 s
    mapping = {s["id"]: VISUAL_MODES[i % 4] for i, s in enumerate(scenes)}
    other = [m for m in VISUAL_MODES if m != "diagram"]
    for i, s in enumerate(scenes[:8]):
        mapping[s["id"]] = "diagram"  # 64 s = 66.7%
    for i, s in enumerate(scenes[8:]):
        mapping[s["id"]] = other[i % len(other)]
    report = check_visual_diversity(scenes, mapping)
    assert report["passed"] is False
    assert any("diagram" in f and "66.7%" in f for f in report["failures"])
    assert not any("типов визуальной подачи" in f for f in report["failures"])


def test_short_video_quota_not_applied() -> None:
    scenes = _scenes([8.0] * 8)  # 64 s
    mapping = {s["id"]: ("diagram" if i % 2 else "kinetic_type") for i, s in enumerate(scenes)}
    report = check_visual_diversity(scenes, mapping)
    assert report["passed"] is True
    assert report["unique_types"] == 2
    assert any("квота" in w for w in report["warnings"])


def test_boundary_exactly_90s_not_checked() -> None:
    scenes = _scenes([8.0] * 11 + [2.0])  # 90.0 s
    mapping = {s["id"]: ("diagram" if i % 2 else "kinetic_type") for i, s in enumerate(scenes)}
    report = check_visual_diversity(scenes, mapping)
    assert report["total_seconds"] == pytest.approx(90.0)
    assert report["passed"] is True


def test_inference_from_scene_type() -> None:
    scenes = _scenes([8.0] * 4)
    for scene, scene_type in zip(scenes, ["text_card", "animation", "diagram", "broll"]):
        scene["type"] = scene_type
    report = check_visual_diversity(scenes)
    assert report["unique_types"] == 4
    assert any("тип выведен" in w for w in report["warnings"])


def test_transition_scene_ignored() -> None:
    scenes = _scenes([8.0] * 13)
    scenes[1]["type"] = "transition"
    mapping = {
        s["id"]: VISUAL_MODES[i % 3]
        for i, s in enumerate(sc for sc in scenes if sc["type"] != "transition")
    }
    report = check_visual_diversity(scenes, mapping)
    assert report["total_seconds"] == pytest.approx(96.0)
    assert report["unique_types"] == 3
    assert report["passed"] is False


def test_unknown_mode_raises() -> None:
    with pytest.raises(VisualDiversityError):
        check_visual_diversity(_scenes([8.0]), {"s01": "motion_graphics"})


def test_infer_unknown_scene_type_raises() -> None:
    with pytest.raises(VisualDiversityError):
        infer_visual_type("hologram")


def test_three_identical_transitions_fail() -> None:
    scenes = _base()
    report = check_visual_diversity(
        scenes, _balanced_mapping(scenes),
        transitions=["fade", "fade", "fade", "slide"],
    )
    assert report["passed"] is False
    assert any("подряд" in f for f in report["transition_failures"])


def test_two_identical_transitions_pass() -> None:
    scenes = _base()
    report = check_visual_diversity(
        scenes, _balanced_mapping(scenes),
        transitions=["fade", "fade", "slide", "wipe"],
    )
    assert report["passed"] is True
    assert report["transition_failures"] == []


def test_scene_over_8s_without_focus_fails() -> None:
    scenes = _scenes([10.0] + [8.0] * 12)  # 106 s
    report = check_visual_diversity(scenes, _balanced_mapping(scenes))
    assert report["passed"] is False
    assert any("без смены визуального фокуса" in f for f in report["focus_failures"])


def test_scene_over_8s_with_focus_passes() -> None:
    scenes = _scenes([10.0] + [8.0] * 12)  # 106 s
    report = check_visual_diversity(
        scenes, _balanced_mapping(scenes), focus_changes={"s01": [5.0]}
    )
    assert report["passed"] is True
    assert report["focus_failures"] == []


def test_focus_too_late_fails() -> None:
    scenes = _scenes([12.0] + [8.0] * 12)
    report = check_visual_diversity(
        scenes, _balanced_mapping(scenes), focus_changes={"s01": [9.0]}
    )
    assert report["passed"] is False
    assert any("s01" in f for f in report["focus_failures"])


def test_self_test_mode_passes() -> None:
    proc = subprocess.run([sys.executable, str(SCRIPT), "--self-test"], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    assert "self-test OK" in proc.stdout


def test_cli_pass_and_fail(tmp_path: Path) -> None:
    def write(name: str, mapping: dict) -> Path:
        scenes = _scenes([8.0] * len(mapping))
        payload = {"version": "1.0", "scenes": scenes, "metadata": {"visual_types": mapping}}
        path = tmp_path / name
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        return path

    scenes = _base()
    good = write("good.json", _balanced_mapping(scenes))
    bad = write("bad.json", {s["id"]: "diagram" for s in scenes})

    ok = subprocess.run([sys.executable, str(SCRIPT), "--scene-plan", str(good), "--json"],
                        capture_output=True, text=True)
    assert ok.returncode == 0, ok.stderr + ok.stdout
    assert json.loads(ok.stdout)["passed"] is True

    fail = subprocess.run([sys.executable, str(SCRIPT), "--scene-plan", str(bad)],
                          capture_output=True, text=True)
    assert fail.returncode == 1
    assert "FAIL" in fail.stdout
