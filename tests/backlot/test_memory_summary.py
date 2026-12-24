"""Memory/performance guardrails for the Backlot library summary."""

from __future__ import annotations

import json
import time
from pathlib import Path

from backlot import state as state_mod
from backlot.state import load_board_state, summarize_project


def _write(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")


def _make_rich_project(root: Path) -> Path:
    project = root / "film"
    (project / "artifacts").mkdir(parents=True)
    (project / "assets" / "images").mkdir(parents=True)
    (project / "snapshots").mkdir(parents=True)
    (project / "renders").mkdir(parents=True)

    _write(project / "project.json", {
        "title": "Memory Film",
        "pipeline_type": "cinematic",
        "series": "mem",
    })
    _write(project / "artifacts" / "scene_plan.json", {
        "version": "1.0",
        "scenes": [
            {"id": "sc1", "start_seconds": 0, "end_seconds": 2},
            {"id": "sc2", "start_seconds": 2, "end_seconds": 4},
        ],
    })
    _write(project / "artifacts" / "script.json", {
        "sections": [{"id": "s1", "text": "hello"}],
    })
    image = project / "assets" / "images" / "sc1.png"
    image.write_bytes(b"\x89PNG")
    _write(project / "artifacts" / "asset_manifest.json", {
        "assets": [
            {"id": "a1", "type": "image", "path": "assets/images/sc1.png", "scene_id": "sc1"},
        ],
    })
    _write(project / "checkpoint_script.json", {
        "stage": "script",
        "pipeline_type": "cinematic",
        "status": "completed",
        "timestamp": "2026-01-01T00:00:00Z",
        "artifacts": {},
    })
    _write(project / "checkpoint_assets.json", {
        "stage": "assets",
        "pipeline_type": "cinematic",
        "status": "in_progress",
        "timestamp": "2026-01-01T00:01:00Z",
        "artifacts": {},
    })
    _write(project / "history" / "checkpoint_script_20260101.json", {
        "stage": "script",
        "status": "awaiting_human",
        "timestamp": "2025-12-31T23:00:00Z",
        "artifacts": {"huge": "x" * 10000},
    })
    (project / "renders" / "final.mp4").write_bytes(b"video")
    return project


def test_summary_matches_full_state_fields(tmp_path):
    project = _make_rich_project(tmp_path)

    summary = summarize_project(project)
    full = load_board_state(project)

    for key in (
        "project_id", "title", "series", "has_pipeline_state", "poster",
        "last_activity",
    ):
        assert summary[key] == full[key], key
    full_active = next(
        (s for s in full["stages"] if s["status"] in ("in_progress", "awaiting_human")),
        None,
    )
    assert summary["active_stage"] == (full_active["name"] if full_active else None)
    assert summary["awaiting_human"] == bool(
        full_active and full_active["status"] == "awaiting_human"
    )
    assert summary["completed_count"] == len(
        [s for s in full["stages"] if s["status"] == "completed"]
    )
    assert summary["render_count"] == len(full["media"]["renders"])
    assert summary["scene_count"] == len((full["storyboard"] or {}).get("scenes", []))
    assert summary["pipeline_type"] == full["pipeline"]["pipeline_type"]
    assert summary["stage_states"] == [
        {"name": s["name"], "status": s["status"]}
        for s in full["stages"] if not s.get("undeclared")
    ]


def test_summary_avoids_full_artifacts_events_and_history(tmp_path, monkeypatch):
    project = _make_rich_project(tmp_path)
    # Large files the library card must not parse.
    (project / "events.jsonl").write_text(
        '{"event":"start"}\n' * 5000, encoding="utf-8"
    )
    (project / "artifacts" / "decision_log.json").write_text(
        '{"decisions": [' + "{}," * 10000 + "{}]}", encoding="utf-8"
    )
    (project / "artifacts" / "script.json").write_text(
        '{"sections": [' + '{"text":"x"},' * 10000 + "{}]}", encoding="utf-8"
    )
    for index in range(50):
        _write(project / "history" / f"checkpoint_script_{index:03d}.json", {
            "status": "awaiting_human",
            "timestamp": index,
            "artifacts": {"blob": "x" * 5000},
        })

    read_paths = []
    real_read_json = state_mod._read_json

    def tracking_read_json(path):
        read_paths.append(Path(path).name)
        return real_read_json(path)

    monkeypatch.setattr(state_mod, "_read_json", tracking_read_json)
    monkeypatch.setattr(
        state_mod, "load_board_state",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("full state parsed")),
    )

    summary = summarize_project(project)

    assert summary["project_id"] == "film"
    assert "events.jsonl" not in read_paths
    assert "decision_log.json" not in read_paths
    assert "script.json" not in read_paths
    assert not any(name.startswith("checkpoint_script_") for name in read_paths)


def test_summary_ignores_huge_decision_log_latency(tmp_path):
    project = _make_rich_project(tmp_path)
    (project / "artifacts" / "decision_log.json").write_text(
        '{"decisions": [' + "{}," * 50000 + "{}]}", encoding="utf-8"
    )
    (project / "events.jsonl").write_text(
        '{"event":"start","payload":"' + "x" * 1000 + '"}\n' * 5000,
        encoding="utf-8",
    )
    started = time.perf_counter()
    summary = summarize_project(project)
    assert summary["project_id"] == "film"
    assert time.perf_counter() - started < 2.0
