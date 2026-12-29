"""Tests for GreenScreenComposite workspace isolation and probe/input validation."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pytest
from PIL import Image

from tools.video.green_screen_composite import GreenScreenComposite


def test_parse_hex_color_supports_short_and_full_and_rejects_invalid():
    tool = GreenScreenComposite()
    assert np.array_equal(tool._parse_hex_color("#0E172A"), np.array([14, 23, 42]))
    assert np.array_equal(tool._parse_hex_color("#0f8"), np.array([0, 255, 136]))
    assert np.array_equal(tool._parse_hex_color("fff"), np.array([255, 255, 255]))

    for bad in ("", "#12", "#12345", "#zzzzzz", "not-a-color"):
        with pytest.raises(ValueError, match="Invalid bg_color_hex"):
            tool._parse_hex_color(bad)


@pytest.mark.parametrize("bad_scale", [0, -0.5, float("nan"), float("inf"), True])
def test_execute_rejects_invalid_speaker_scale(tmp_path, bad_scale):
    sp = tmp_path / "speaker.mp4"
    bg = tmp_path / "bg.mp4"
    sp.write_bytes(b"s")
    bg.write_bytes(b"b")
    res = GreenScreenComposite().execute({
        "speaker_path": str(sp),
        "background_path": str(bg),
        "output_path": str(tmp_path / "out.mp4"),
        "speaker_scale": bad_scale,
    })
    assert not res.success
    assert "speaker_scale" in (res.error or "")


def test_execute_rejects_invalid_hex_cleanly(tmp_path):
    sp = tmp_path / "speaker.mp4"
    bg = tmp_path / "bg.mp4"
    sp.write_bytes(b"s")
    bg.write_bytes(b"b")
    res = GreenScreenComposite().execute({
        "speaker_path": str(sp),
        "background_path": str(bg),
        "output_path": str(tmp_path / "out.mp4"),
        "bg_color_hex": "#badhex",
    })
    assert not res.success
    assert "bg_color_hex" in (res.error or "")


def test_probe_video_handles_na_container_duration_with_stream_fallback(tmp_path):
    tool = GreenScreenComposite()
    fake_probe = json.dumps({
        "format": {"duration": "N/A"},
        "streams": [
            {
                "codec_type": "video",
                "width": 640,
                "height": 360,
                "r_frame_rate": "30/1",
                "duration": "4.25",
            }
        ],
    })
    proc = subprocess.CompletedProcess(args=["ffprobe"], returncode=0, stdout=fake_probe, stderr="")
    with patch.object(tool, "run_command", return_value=proc):
        info = tool._probe_video(tmp_path / "clip.mp4")

    assert info is not None
    assert info["duration"] == pytest.approx(4.25)
    assert info["fps"] == pytest.approx(30.0)


def test_probe_video_handles_all_na_durations_without_crashing(tmp_path):
    tool = GreenScreenComposite()
    fake_probe = json.dumps({
        "format": {"duration": "N/A"},
        "streams": [
            {
                "codec_type": "video",
                "width": 640,
                "height": 360,
                "r_frame_rate": "25",
                "duration": "N/A",
            }
        ],
    })
    proc = subprocess.CompletedProcess(args=["ffprobe"], returncode=0, stdout=fake_probe, stderr="")
    with patch.object(tool, "run_command", return_value=proc):
        info = tool._probe_video(tmp_path / "clip.mp4")

    assert info is not None
    assert info["duration"] == 0.0
    assert info["fps"] == pytest.approx(25.0)


def test_overlapping_composites_use_isolated_temp_dirs(tmp_path):
    sp = tmp_path / "speaker.mp4"
    bg = tmp_path / "bg.mp4"
    sp.write_bytes(b"s")
    bg.write_bytes(b"b")
    # Pre-existing legacy temp dir must never be touched or removed.
    legacy_dir = tmp_path / ".greenscreen_composite_tmp"
    legacy_dir.mkdir()
    sentinel = legacy_dir / "keep.txt"
    sentinel.write_text("keep", encoding="utf-8")

    tool = GreenScreenComposite()
    seen_workspaces: list[Path] = []
    probe_data = {"fps": 10.0, "duration": 1.0, "width": 32, "height": 32}

    def fake_extract(video_path: Path, output_dir: Path, fps: float) -> None:
        ws = output_dir.parent
        if ws not in seen_workspaces:
            seen_workspaces.append(ws)
            if len(seen_workspaces) == 1:
                inner = tool.execute({
                    "speaker_path": str(sp),
                    "background_path": str(bg),
                    "output_path": str(tmp_path / "inner.mp4"),
                })
                assert inner.success, inner.error
        Image.new("RGB", (32, 32), (10, 20, 30)).save(output_dir / "frame_000001.png")

    def fake_encode(frames_dir: Path, output_path: Path, fps: float, w: int, h: int) -> None:
        assert (frames_dir / "frame_000000.png").is_file()
        output_path.write_bytes(b"mp4-bytes")

    with (
        patch.object(tool, "_probe_video", return_value=probe_data),
        patch.object(tool, "_extract_frames", side_effect=fake_extract),
        patch.object(tool, "_encode_frames", side_effect=fake_encode),
    ):
        outer = tool.execute({
            "speaker_path": str(sp),
            "background_path": str(bg),
            "output_path": str(tmp_path / "outer.mp4"),
        })

    assert outer.success, outer.error
    assert len(seen_workspaces) == 2
    assert seen_workspaces[0] != seen_workspaces[1]
    assert all(not ws.exists() for ws in seen_workspaces)
    assert sentinel.read_text(encoding="utf-8") == "keep"
