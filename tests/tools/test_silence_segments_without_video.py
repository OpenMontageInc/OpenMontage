"""Segments past the end of the video stream must not corrupt the output."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tools.video.silence_cutter import SilenceCutter

pytestmark = pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
    reason="native FFmpeg and FFprobe required",
)

# Tone, one second of silence, then a short tone.
AUDIO = "aevalsrc=if(between(t\\,1\\,2)\\,0\\,0.3*sin(2*PI*440*t)):s=48000:d={duration}"


def run(*args: str) -> str:
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def streams(path: Path) -> dict[str, float]:
    data = json.loads(run(
        "ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration",
        "-of", "json", str(path),
    ))
    return {s["codec_type"]: float(s["duration"]) for s in data["streams"]}


def make_video(path: Path, video: float, audio: float) -> Path:
    run(
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", f"color=red:s=64x64:r=50:d={video}",
        "-f", "lavfi", "-i", AUDIO.format(duration=audio),
        "-c:v", "libx264", "-c:a", "aac", str(path),
    )
    return path


def cut(source: Path, output: Path, mode: str):
    return SilenceCutter().execute({
        "input_path": str(source), "output_path": str(output), "mode": mode,
        "padding_seconds": 0.08, "min_silence_duration": .3,
    })


@pytest.mark.parametrize("mode", ["remove", "speed_up"])
def test_audio_longer_than_video_keeps_streams_aligned(tmp_path: Path, mode: str) -> None:
    # Video ends inside the silence, so the last speech segment has no frames.
    source = make_video(tmp_path / "source.mkv", video=1.5, audio=2.3)
    output = tmp_path / "out.mp4"

    result = cut(source, output, mode)

    assert result.success, result.error
    assert result.data["dropped_segments_without_video"] == 1
    durations = streams(output)
    assert abs(durations["video"] - durations["audio"]) < .15, durations


@pytest.mark.parametrize("mode", ["remove", "speed_up"])
def test_matching_streams_drop_nothing(tmp_path: Path, mode: str) -> None:
    source = make_video(tmp_path / "source.mkv", video=3, audio=3)
    output = tmp_path / "out.mp4"

    result = cut(source, output, mode)

    assert result.success, result.error
    assert result.data["dropped_segments_without_video"] == 0


@pytest.mark.parametrize("mode", ["remove", "speed_up"])
def test_audio_only_source_keeps_every_segment(tmp_path: Path, mode: str) -> None:
    source = tmp_path / "source.m4a"
    run("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
        AUDIO.format(duration=3), "-c:a", "aac", str(source))
    output = tmp_path / "out.m4a"

    result = cut(source, output, mode)

    assert result.success, result.error
    assert result.data["dropped_segments_without_video"] == 0
    assert streams(output)["audio"] > 2


def test_removed_output_duration_excludes_dropped_segments(tmp_path: Path) -> None:
    source = make_video(tmp_path / "source.mkv", video=1.5, audio=2.3)
    output = tmp_path / "out.mp4"

    result = cut(source, output, "remove")

    assert result.success, result.error
    assert result.data["output_duration"] == pytest.approx(
        streams(output)["video"], abs=.1,
    )


def test_cover_art_is_not_treated_as_video(tmp_path: Path) -> None:
    cover = tmp_path / "cover.png"
    run("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
        "color=red:s=64x64:d=1", "-frames:v", "1", str(cover))
    source = tmp_path / "source.m4a"
    run("ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", AUDIO.format(duration=3),
        "-i", str(cover), "-map", "0:a", "-map", "1:v", "-c:a", "aac", "-c:v", "png",
        "-disposition:v:0", "attached_pic", str(source))

    assert not SilenceCutter()._has_video_stream(source)
