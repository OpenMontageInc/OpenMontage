"""Tests for VideoTrimmer speed operation (video-only clips, audio clips, validation)."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tools.video.video_trimmer import VideoTrimmer


def _require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        pytest.skip("ffmpeg/ffprobe not installed")


def _probe_streams_and_duration(path: Path) -> tuple[list[str], float]:
    out = subprocess.check_output(
        [
            "ffprobe", "-v", "quiet",
            "-show_entries", "stream=codec_type:format=duration",
            "-of", "json", str(path),
        ],
        text=True,
    )
    data = json.loads(out)
    types = [s["codec_type"] for s in data.get("streams", [])]
    duration = float(data["format"]["duration"])
    return types, duration


def test_speed_supports_video_only_clip_and_creates_parent_dir(tmp_path):
    _require_ffmpeg()
    src = tmp_path / "silent_ai_clip.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=red:s=160x90:d=2:r=20",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            str(src),
        ],
        check=True,
    )

    out = tmp_path / "nested" / "sub" / "fast.mp4"
    result = VideoTrimmer().execute({
        "operation": "speed",
        "input_path": str(src),
        "output_path": str(out),
        "speed_factor": 2.0,
    })

    assert result.success, result.error
    assert out.is_file()
    stream_types, duration = _probe_streams_and_duration(out)
    assert "video" in stream_types
    assert "audio" not in stream_types
    assert 0.7 <= duration <= 1.3


def test_speed_preserves_audio_when_present(tmp_path):
    _require_ffmpeg()
    src = tmp_path / "av_clip.mp4"
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-f", "lavfi", "-i", "color=c=green:s=160x90:d=2:r=20",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest",
            str(src),
        ],
        check=True,
    )

    out = tmp_path / "fast_av.mp4"
    result = VideoTrimmer().execute({
        "operation": "speed",
        "input_path": str(src),
        "output_path": str(out),
        "speed_factor": 2.0,
    })

    assert result.success, result.error
    assert out.is_file()
    stream_types, duration = _probe_streams_and_duration(out)
    assert "video" in stream_types
    assert "audio" in stream_types
    assert 0.7 <= duration <= 1.3


@pytest.mark.parametrize("bad_factor", [0, -1.5, float("nan"), float("inf"), True])
def test_speed_rejects_invalid_speed_factor(tmp_path, bad_factor):
    src = tmp_path / "clip.mp4"
    src.write_bytes(b"stub")
    result = VideoTrimmer().execute({
        "operation": "speed",
        "input_path": str(src),
        "output_path": str(tmp_path / "out.mp4"),
        "speed_factor": bad_factor,
    })
    assert not result.success
    assert "speed_factor" in (result.error or "")
