"""Tests for StoryShort916 Remotion renderer (hybrid-2d) and props builder."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import Mock

import pytest

from tools.base_tool import ToolRuntime
from tools.tool_registry import ToolRegistry
from tools.video.story_short_renderer import (
    StoryShortRenderer,
    build_story_short_props,
    render_story_short,
)


def test_build_story_short_props_mixed_scenes_and_vietnamese_words() -> None:
    scenes = [
        {
            "kind": "image",
            "file": r"_staging\tok\scene_000.png",
            "start_sec": 0.0,
            "duration_sec": 2.5,
            "zoom": 1.08,
        },
        {
            "kind": "video",
            "file": r"_staging\tok\scene_001.mp4",
            "start_sec": 2.5,
            "duration_sec": 3.0,
        },
    ]
    words = [
        {"word": "Ngày", "start_sec": 0.1, "end_sec": 0.45},
        {"word": "xưa,", "start_sec": 0.45, "end_sec": 0.9, "page_break_after": True},
        {"word": "có", "start_sec": 1.0, "end_sec": 1.3},
    ]

    props = build_story_short_props(
        scenes=scenes,
        words=words,
        audio_file=r"_staging\tok\audio.wav",
        captions_enabled=True,
        fps=30,
    )

    assert props["fps"] == 30
    assert props["durationInFrames"] == 165
    assert props["captionsEnabled"] is True
    assert props["audioFile"] == "_staging/tok/audio.wav"

    assert len(props["scenes"]) == 2
    assert props["scenes"][0] == {
        "kind": "image",
        "file": "_staging/tok/scene_000.png",
        "startFrame": 0,
        "durationInFrames": 75,
        "zoom": 1.08,
    }
    assert props["scenes"][1] == {
        "kind": "video",
        "file": "_staging/tok/scene_001.mp4",
        "startFrame": 75,
        "durationInFrames": 90,
    }

    assert props["words"] == [
        {"word": "Ngày", "startMs": 100, "endMs": 450},
        {"word": "xưa,", "startMs": 450, "endMs": 900, "pageBreakAfter": True},
        {"word": "có", "startMs": 1000, "endMs": 1300},
    ]
    dumped = json.dumps(props, ensure_ascii=False)
    assert "Ngày" in dumped and "xưa," in dumped and "\\u" not in dumped


def test_render_stages_assets_sets_remotion_tmp_and_cleans_up_on_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    remotion_dir = tmp_path / "remotion-composer"
    (remotion_dir / "public").mkdir(parents=True)
    work_dir = tmp_path / "work"
    work_dir.mkdir(parents=True)

    img_src = tmp_path / "panel_01.png"
    img_src.write_bytes(b"pngdata")
    vid_src = tmp_path / "hero_02.mp4"
    vid_src.write_bytes(b"mp4data")
    audio_src = tmp_path / "narration.wav"
    audio_src.write_bytes(b"wavdata")

    captured: dict[str, object] = {}

    def fake_run(cmd, cwd, env, check, capture_output, text, **kwargs):
        captured["cmd"] = cmd
        captured["cwd"] = cwd
        captured["env"] = env
        props_arg = next(a for a in cmd if str(a).endswith(".json"))
        props_path = (
            props_arg.split("=", 1)[1]
            if str(props_arg).startswith("--props=")
            else props_arg
        )
        captured["props_path"] = Path(props_path)
        captured["props_raw"] = Path(props_path).read_text(encoding="utf-8")
        props_obj = json.loads(str(captured["props_raw"]))
        captured["scene0_exists"] = (
            remotion_dir / "public" / props_obj["scenes"][0]["file"]
        ).exists()
        captured["scene1_exists"] = (
            remotion_dir / "public" / props_obj["scenes"][1]["file"]
        ).exists()
        captured["audio_exists"] = (
            remotion_dir / "public" / props_obj["audioFile"]
        ).exists()
        captured["remotion_tmp_exists"] = Path(env["REMOTION_TMP"]).exists()
        assert "\\" not in props_obj["scenes"][0]["file"]
        assert "\\" not in props_obj["audioFile"]
        raise subprocess.CalledProcessError(1, cmd, stderr="render boom")

    monkeypatch.setattr(
        "shutil.which",
        lambda name: r"C:\Program Files\nodejs\npx.cmd" if name == "npx" else None,
    )
    monkeypatch.setattr("subprocess.run", fake_run)

    with pytest.raises(subprocess.CalledProcessError):
        render_story_short(
            scenes=[
                {
                    "kind": "image",
                    "file": str(img_src),
                    "start_sec": 0.0,
                    "duration_sec": 2.0,
                },
                {
                    "kind": "video",
                    "file": str(vid_src),
                    "start_sec": 2.0,
                    "duration_sec": 3.0,
                },
            ],
            words=[{"word": "Xin", "start_sec": 0.0, "end_sec": 0.5}],
            audio_path=audio_src,
            captions_enabled=True,
            output_path=tmp_path / "out.mp4",
            work_dir=work_dir,
            remotion_dir=remotion_dir,
        )

    assert captured["scene0_exists"] is True
    assert captured["scene1_exists"] is True
    assert captured["audio_exists"] is True
    assert captured["remotion_tmp_exists"] is True
    assert captured["cwd"] == remotion_dir

    env = captured["env"]
    assert isinstance(env, dict)
    expected_tmp = str((work_dir / "_remotion_tmp").resolve())
    assert env["REMOTION_TMP"] == expected_tmp
    assert env["TMP"] == expected_tmp
    assert env["TEMP"] == expected_tmp

    cmd = captured["cmd"]
    assert isinstance(cmd, list)
    assert cmd[0] == r"C:\Program Files\nodejs\npx.cmd"
    assert "StoryShort916" in cmd
    assert "--codec=h264" in cmd
    assert "--audio-codec=aac" in cmd

    staging_dir = remotion_dir / "public" / "_staging"
    assert not list(staging_dir.glob("*")) if staging_dir.exists() else True
    assert not (work_dir / "_remotion_tmp").exists()


def test_tool_registry_discovers_story_short_renderer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    registry = ToolRegistry()
    discovered = registry.discover("tools")
    assert "story_short_renderer" in discovered

    tool = registry.get("story_short_renderer")
    assert isinstance(tool, StoryShortRenderer)
    assert tool.capability == "video_post"
    assert tool.provider == "remotion"
    assert tool.runtime == ToolRuntime.LOCAL
    assert tool.agent_skills == ["remotion", "video-toolkit"]

    img_src = tmp_path / "scene.png"
    img_src.write_bytes(b"pngdata")
    out = tmp_path / "final.mp4"

    monkeypatch.setattr(
        "shutil.which",
        lambda name: r"C:\Program Files\nodejs\npx.cmd" if name == "npx" else None,
    )

    def fake_ok_run(cmd, cwd, env, check, capture_output, text, **kwargs):
        out.write_bytes(b"rendered-mp4")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr("subprocess.run", fake_ok_run)

    result = tool.execute(
        {
            "scenes": [
                {
                    "kind": "image",
                    "file": str(img_src),
                    "start_sec": 0.0,
                    "duration_sec": 2.0,
                }
            ],
            "words": [{"word": "Chào", "start_sec": 0.0, "end_sec": 0.5}],
            "captions_enabled": True,
            "output_path": str(out),
            "work_dir": str(tmp_path),
        }
    )
    assert result.success is True
    assert result.cost_usd == 0.0
    assert "compute_duration_sec" in result.data
    assert result.artifacts == [str(out)]
    assert out.read_bytes() == b"rendered-mp4"
