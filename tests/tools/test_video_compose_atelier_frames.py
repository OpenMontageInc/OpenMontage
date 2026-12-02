import json
from pathlib import Path

import jsonschema
import pytest

from tools.video.video_compose import VideoCompose


SCHEMA_PATH = Path(__file__).resolve().parents[2] / "schemas/artifacts/edit_decisions.schema.json"


def test_edit_decisions_schema_accepts_and_rejects_bespoke_frames() -> None:
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    base = {
        "version": "1.0",
        "cuts": [],
        "render_runtime": "remotion",
        "composition_mode": "atelier",
        "bespoke": {
            "entry": "projects/demo/index.tsx",
            "composition_id": "Demo",
            "art_direction": "Clean editorial motion",
            "frames": "90-299",
        },
    }
    jsonschema.validate(base, schema)

    bad = json.loads(json.dumps(base))
    bad["bespoke"]["frames"] = "invalid"
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(bad, schema)


def test_render_via_atelier_passes_frames_flag(monkeypatch, tmp_path) -> None:
    composer_dir = Path(__file__).resolve().parents[2] / "remotion-composer"
    fake_entry = tmp_path / "index.tsx"
    fake_entry.write_text("export {};\n", encoding="utf-8")
    out_file = tmp_path / "out.mp4"

    created_nm = False
    nm_dir = composer_dir / "node_modules"
    if not nm_dir.exists():
        nm_dir.mkdir(parents=True, exist_ok=True)
        created_nm = True

    captured_cmds = []

    def fake_run_command(self, cmd, timeout=1800, cwd=None):
        captured_cmds.append(cmd)
        out_file.write_bytes(b"mp4")
        return ""

    monkeypatch.setattr(VideoCompose, "_stage_atelier_project", lambda self, e, c: e)
    monkeypatch.setattr(VideoCompose, "_append_remotion_browser_executable", lambda self, cmd, inp: None)
    monkeypatch.setattr(VideoCompose, "run_command", fake_run_command)
    monkeypatch.setattr(
        VideoCompose,
        "_run_atelier_checks",
        lambda self, *args, **kwargs: {"issues": [], "stock_reuse_detected": False},
    )
    monkeypatch.setattr(
        VideoCompose,
        "_run_final_review",
        lambda self, *args, **kwargs: {"status": "pass", "checks": {}, "issues_found": []},
    )

    try:
        res = VideoCompose()._render_via_atelier(
            inputs={"output_path": str(out_file)},
            edit_decisions={
                "bespoke": {
                    "entry": str(fake_entry),
                    "composition_id": "Demo",
                    "art_direction": "Clean editorial motion",
                    "frames": "90-299",
                }
            },
        )
    finally:
        if created_nm:
            nm_dir.rmdir()

    assert res.success, res.error
    assert len(captured_cmds) == 1
    assert "--frames=90-299" in captured_cmds[0]
