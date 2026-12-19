"""Tests for Remotion 9:16 cooking overlay tool and props builder."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from tools.tool_registry import ToolRegistry
from tools.video.remotion_overlay import (
    RemotionOverlay,
    build_overlay_props,
    render_cooking_overlay,
)


def test_none_mode_skips_remotion_and_returns_video(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    src = tmp_path / "raw.mp4"
    src.write_bytes(b"video")
    mock_run = Mock()
    monkeypatch.setattr("subprocess.run", mock_run)

    out = render_cooking_overlay(src, [], "none", tmp_path / "final.mp4")
    assert out == tmp_path / "final.mp4"
    assert out.read_bytes() == b"video"
    mock_run.assert_not_called()


def test_build_overlay_props_computes_30fps_frames_and_preserves_utf8() -> None:
    scenes = [
        {
            "start_sec": 0.0,
            "duration_sec": 2.5,
            "step_label": "Phi thơm tỏi băm",
            "ingredients": ["2 muỗng dầu ăn"],
        },
        {
            "start_sec": 2.5,
            "duration_sec": 3.5,
            "step_label": "Đổ trứng đánh tan",
            "ingredients": ["3 quả trứng gà"],
        },
    ]
    props = build_overlay_props("_staging/test.mp4", scenes, "vi", fps=30)
    assert props["videoFile"] == "_staging/test.mp4"
    assert props["textOverlayMode"] == "vi"
    assert props["fps"] == 30
    assert props["durationInFrames"] == 180
    assert props["scenes"][0]["startFrame"] == 0
    assert props["scenes"][0]["durationInFrames"] == 75
    assert props["scenes"][0]["stepLabel"] == "Phi thơm tỏi băm"
    assert props["scenes"][0]["ingredients"] == ["2 muỗng dầu ăn"]
    assert props["scenes"][1]["startFrame"] == 75
    assert props["scenes"][1]["durationInFrames"] == 105
    dumped = json.dumps(props, ensure_ascii=False)
    assert "Phi thơm tỏi băm" in dumped and "\\u" not in dumped


def test_render_stages_video_writes_utf8_props_and_cleans_up_on_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    remotion_dir = tmp_path / "remotion-composer"
    (remotion_dir / "public").mkdir(parents=True)
    src = tmp_path / "input.mp4"
    src.write_bytes(b"mp4data")

    captured: dict[str, object] = {}

    def fake_run(cmd, cwd, check, capture_output, text, **kwargs):
        captured["cmd"] = cmd
        captured["cwd"] = cwd
        props_arg = next(a for a in cmd if str(a).endswith(".json"))
        props_path = props_arg.split("=", 1)[1] if str(props_arg).startswith("--props=") else props_arg
        captured["props_path"] = Path(props_path)
        captured["props_raw"] = Path(props_path).read_text(encoding="utf-8")
        props_obj = json.loads(str(captured["props_raw"]))
        captured["staged_exists_during_render"] = (remotion_dir / "public" / props_obj["videoFile"]).exists()
        assert "/" in props_obj["videoFile"] and "\\" not in props_obj["videoFile"]
        raise subprocess.CalledProcessError(1, cmd, stderr="render boom")

    monkeypatch.setattr(
        "shutil.which",
        lambda name: r"C:\Program Files\nodejs\npx.cmd" if name == "npx" else None,
    )
    monkeypatch.setattr("subprocess.run", fake_run)

    with pytest.raises(subprocess.CalledProcessError):
        render_cooking_overlay(
            src,
            [
                {
                    "start_sec": 0.0,
                    "duration_sec": 2.0,
                    "step_label": "Trứng chiên nước mắm",
                    "ingredients": ["1 muỗng nước mắm"],
                }
            ],
            "vi",
            tmp_path / "out.mp4",
            remotion_dir=remotion_dir,
        )

    assert "Trứng chiên nước mắm" in str(captured["props_raw"])
    assert captured["staged_exists_during_render"] is True
    assert captured["cwd"] == remotion_dir
    cmd = captured["cmd"]
    assert isinstance(cmd, list)
    assert cmd[0] == r"C:\Program Files\nodejs\npx.cmd"
    assert "CookingShort916" in cmd
    assert "--codec=h264" in cmd
    assert "--audio-codec=aac" in cmd
    staging_dir = remotion_dir / "public" / "_staging"
    assert not list(staging_dir.glob("*")) if staging_dir.exists() else True
    assert not Path(captured["props_path"]).exists()


def test_render_raises_clear_error_when_npx_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = tmp_path / "input.mp4"
    src.write_bytes(b"mp4data")
    monkeypatch.setattr("shutil.which", lambda _: None)
    with pytest.raises(RuntimeError, match="npx"):
        render_cooking_overlay(src, [], "en", tmp_path / "out.mp4", remotion_dir=tmp_path)


def test_tool_registry_discovers_remotion_overlay(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    registry = ToolRegistry()
    discovered = registry.discover("tools")
    assert "remotion_overlay" in discovered

    tool = registry.get("remotion_overlay")
    assert isinstance(tool, RemotionOverlay)
    assert tool.capability == "video_post"

    src = tmp_path / "raw.mp4"
    src.write_bytes(b"video")
    out = tmp_path / "final.mp4"
    mock_run = Mock()
    monkeypatch.setattr("subprocess.run", mock_run)

    result = tool.execute(
        {
            "video_path": str(src),
            "scenes": [],
            "text_overlay_mode": "none",
            "output_path": str(out),
        }
    )
    assert result.success is True
    assert result.artifacts == [str(out)]
    assert out.read_bytes() == b"video"
    mock_run.assert_not_called()

    missing_result = tool.execute(
        {
            "video_path": str(tmp_path / "missing.mp4"),
            "scenes": [],
            "text_overlay_mode": "vi",
            "output_path": str(out),
        }
    )
    assert missing_result.success is False
    assert missing_result.error and "not found" in missing_result.error.lower()


def test_build_overlay_props_sanitizes_none_step_label_and_ingredients() -> None:
    props = build_overlay_props(
        "_staging/test.mp4",
        [
            {
                "start_sec": 0.0,
                "duration_sec": 1.0,
                "step_label": None,
                "ingredients": [None, "1 tsp salt", "  "],
            }
        ],
        "en",
        fps=30,
    )
    assert len(props["scenes"]) == 1
    assert props["scenes"][0]["stepLabel"] == ""
    assert props["scenes"][0]["ingredients"] == ["1 tsp salt"]


def test_remotion_overlay_execute_surfaces_called_process_error_stderr(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    src = tmp_path / "raw.mp4"
    src.write_bytes(b"video")
    remotion_dir = tmp_path / "remotion-composer"
    (remotion_dir / "public").mkdir(parents=True)

    monkeypatch.setattr(
        "shutil.which",
        lambda name: r"C:\Program Files\nodejs\npx.cmd" if name == "npx" else None,
    )

    def _boom(*args, **kwargs):
        raise subprocess.CalledProcessError(
            1, ["npx", "remotion"], stderr="remotion render stderr boom"
        )

    monkeypatch.setattr("subprocess.run", _boom)

    res = RemotionOverlay().execute(
        {
            "video_path": str(src),
            "scenes": [],
            "text_overlay_mode": "en",
            "output_path": str(tmp_path / "out.mp4"),
            "remotion_dir": str(remotion_dir),
        }
    )
    assert res.success is False
    assert res.error and "remotion render stderr boom" in res.error
