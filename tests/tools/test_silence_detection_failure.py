"""Silence detection must distinguish failed decoding from a clean recording."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tools.video.silence_cutter import SilenceCutter


@pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
    reason="native FFmpeg and FFprobe required",
)
def test_mark_clean_recording_writes_empty_silence_report(tmp_path: Path) -> None:
    source = tmp_path / "tone.wav"
    subprocess.run([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=duration=1", str(source),
    ], check=True)
    original = source.read_bytes()
    cutter = SilenceCutter()
    inputs = {"input_path": str(source), "mode": "mark"}
    output = tmp_path / "reports" / "marks.json"
    result = cutter.execute({**inputs, "output_path": str(output)})

    assert result.success, result.error
    assert result.artifacts == [str(output)]
    report = json.loads(output.read_text(encoding="utf-8"))
    assert report["silences"] == []
    assert report["speech_segments"] == [{"start": 0, "end": 1}]
    assert report["total_duration"] == report["speech_duration"] == 1
    assert report["silence_duration"] == 0

    assert not cutter.execute({**inputs, "output_path": str(source)}).success
    assert source.read_bytes() == original


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="native FFmpeg required")
@pytest.mark.parametrize("mode", ["remove", "speed_up", "mark"])
def test_invalid_media_reports_detection_failure(tmp_path: Path, mode: str) -> None:
    source = tmp_path / "invalid.mp4"
    source.write_bytes(b"not a media file")
    output = tmp_path / "result.mp4"

    result = SilenceCutter().execute({
        "input_path": str(source), "output_path": str(output), "mode": mode,
    })

    assert not result.success
    assert "silence detection failed" in result.error.lower()
    assert not output.exists()
    assert source.read_bytes() == b"not a media file"


def test_detection_timeout_is_not_reported_as_no_silence(tmp_path: Path, monkeypatch) -> None:
    source = tmp_path / "source.mp4"
    source.write_bytes(b"placeholder")
    cutter = SilenceCutter()

    def fail(*_args, **_kwargs):
        raise TimeoutError("detection timed out")

    monkeypatch.setattr(cutter, "run_command", fail)
    result = cutter.execute({"input_path": str(source)})

    assert not result.success
    assert "detection timed out" in result.error
