"""loudnorm resamples to 192 kHz internally; the delivered audio must stay at 48 kHz."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tools.audio.audio_enhance import AudioEnhance

pytestmark = pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg required",
)


def _sample_rate(path: Path) -> int:
    info = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0",
         "-show_entries", "stream=sample_rate", "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout)
    return int(info["streams"][0]["sample_rate"])


@pytest.mark.parametrize("preset", ["clean_speech", "normalize_only"])
def test_loudnorm_video_keeps_48k_audio(tmp_path: Path, preset: str) -> None:
    source = tmp_path / "selfie.mp4"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y",
         "-f", "lavfi", "-i", "color=c=gray:s=64x64:r=24:d=1",
         "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=1",
         "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", "-shortest", str(source)],
        check=True, capture_output=True,
    )
    result = AudioEnhance().execute({"input_path": str(source), "preset": preset})
    assert result.success, result.error
    assert _sample_rate(Path(result.data["output"])) == 48000
