"""Cut stitches must keep narration when some clips have no audio track."""

import json
import shutil
import subprocess

import pytest

from tools.video.video_stitch import VideoStitch

pytestmark = pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg required"
)


def _clip(path, with_audio):
    cmd = ["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=size=64x48:rate=25:duration=2"]
    if with_audio:
        cmd += ["-f", "lavfi", "-i", "sine=frequency=440:duration=2", "-c:a", "aac", "-shortest"]
    cmd += ["-c:v", "libx264", "-pix_fmt", "yuv420p", str(path)]
    subprocess.run(cmd, check=True, capture_output=True)
    return str(path)


def _audio_duration(path):
    probe = subprocess.run([
        "ffprobe", "-v", "error", "-select_streams", "a",
        "-show_entries", "stream=duration", "-of", "json", str(path),
    ], check=True, capture_output=True, text=True)
    streams = json.loads(probe.stdout)["streams"]
    return float(streams[0]["duration"]) if streams else None


def test_silent_first_clip_needs_normalization(tmp_path):
    clips = [_clip(tmp_path / "title.mp4", False), _clip(tmp_path / "talk.mp4", True)]
    result = VideoStitch().execute({
        "operation": "stitch", "clips": clips,
        "output_path": str(tmp_path / "out.mp4"), "transition": "cut",
    })
    assert not result.success
    assert "auto_normalize" in result.error


@pytest.mark.parametrize("layout", [(False, True), (True, False, True)])
def test_cut_keeps_audio_when_some_clips_are_silent(tmp_path, layout):
    clips = [_clip(tmp_path / f"clip{i}.mp4", has_audio) for i, has_audio in enumerate(layout)]
    output = tmp_path / "out.mp4"
    result = VideoStitch().execute({
        "operation": "stitch", "clips": clips, "output_path": str(output),
        "transition": "cut", "auto_normalize": True,
    })
    assert result.success, result.error
    audio = _audio_duration(output)
    assert audio is not None
    assert audio == pytest.approx(2 * len(layout), abs=0.2)
