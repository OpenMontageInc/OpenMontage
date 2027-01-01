"""Transitions must join clips whose audio and video differ in length, through native FFmpeg."""

import json
import shutil
import subprocess

import numpy as np
import pytest

from tools.video.video_stitch import VideoStitch

pytestmark = pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg required"
)

RATE = 8000


def _clip(path, color, video_seconds, audio_seconds, *options):
    subprocess.run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", f"color={color}:size=64x48:rate=10:duration={video_seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=440:duration={audio_seconds}",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", *options, str(path),
    ], check=True, capture_output=True)
    return str(path)


def _stitch(tmp_path, clips, transition):
    output = tmp_path / "stitched.mp4"
    result = VideoStitch().execute({
        "operation": "stitch", "clips": clips, "output_path": str(output),
        "transition": transition, "transition_duration": 0.5, "preset": "ultrafast",
    })
    assert result.success, result.error
    return output


def _stream_seconds(path):
    probe = subprocess.run([
        "ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration",
        "-of", "json", str(path),
    ], check=True, capture_output=True, text=True)
    return {s["codec_type"]: float(s["duration"]) for s in json.loads(probe.stdout)["streams"]}


def _sounds(path, start, end):
    """Whether the tone plays between two times of the stitched file."""
    pcm = subprocess.run([
        "ffmpeg", "-v", "error", "-i", str(path), "-vn", "-ac", "1", "-ar", str(RATE),
        "-f", "f32le", "-",
    ], check=True, capture_output=True).stdout
    window = np.frombuffer(pcm, dtype=np.float32)[int(start * RATE):int(end * RATE)]
    assert window.size, f"no audio at all between {start}s and {end}s"
    return bool(np.abs(window).max() > 0.01)


def _is_blue(path, at):
    """Whether the frame shown at a time comes from the second or third clip."""
    r, g, b = subprocess.run([
        "ffmpeg", "-v", "error", "-ss", str(at), "-i", str(path), "-frames:v", "1",
        "-vf", "scale=1:1", "-pix_fmt", "rgb24", "-f", "rawvideo", "-",
    ], check=True, capture_output=True).stdout
    return b > 200 and r < 50


@pytest.mark.parametrize("transition, count", [("crossfade", 2), ("fade", 2), ("crossfade", 3)])
def test_next_clip_keeps_its_picture_and_sound_together(tmp_path, transition, count):
    # The first clip shows 4 s of picture but only its first second has sound.
    clips = [_clip(tmp_path / "first.mp4", "red", 4, 1)]
    clips += [_clip(tmp_path / f"next{i}.mp4", "blue", 3, 3) for i in range(count - 1)]

    output = _stitch(tmp_path, clips, transition)

    # The transition runs from 3.5 s to 4 s.
    assert _sounds(output, 0.2, 0.8)
    assert not _sounds(output, 1.5, 3.4)
    assert _sounds(output, 4.1, 5.0)
    expected = 4 + (count - 1) * 2.5
    lengths = _stream_seconds(output)
    assert lengths["video"] == pytest.approx(expected, abs=0.15)
    assert lengths["audio"] == pytest.approx(expected, abs=0.15)


@pytest.mark.parametrize("transition, count", [("crossfade", 2), ("fade", 2), ("crossfade", 3)])
def test_sound_longer_than_the_picture_keeps_the_following_clips(tmp_path, transition, count):
    clips = [_clip(tmp_path / "first.mp4", "red", 2, 4)]
    clips += [_clip(tmp_path / f"next{i}.mp4", "blue", 3, 3) for i in range(count - 1)]

    output = _stitch(tmp_path, clips, transition)

    expected = 4 + (count - 1) * 2.5
    lengths = _stream_seconds(output)
    assert lengths["video"] == pytest.approx(expected, abs=0.15)
    assert lengths["audio"] == pytest.approx(expected, abs=0.15)
    # The last frame of the first clip is held until its sound is over.
    assert not _is_blue(output, 3.2)
    assert _is_blue(output, 4.5)


# FFmpeg before 9 decodes the padding of the last AAC frame, so equal lengths
# drift; FFmpeg 9 drops it, so sound that is slightly shorter drifts.
@pytest.mark.parametrize("audio_seconds", [1, 0.98])
def test_sound_does_not_drift_over_many_clips(tmp_path, audio_seconds):
    clips = [_clip(tmp_path / f"clip{i}.mp4", "red", 1, audio_seconds) for i in range(6)]

    lengths = _stream_seconds(_stitch(tmp_path, clips, "crossfade"))

    assert lengths["video"] == pytest.approx(3.5, abs=0.04)
    assert lengths["audio"] == pytest.approx(lengths["video"], abs=0.04)


def test_clip_without_a_duration_in_its_container_is_kept(tmp_path):
    first = _clip(tmp_path / "first.mkv", "red", 3, 3, "-live", "1")
    clips = [first, _clip(tmp_path / "next.mp4", "blue", 3, 3)]

    output = _stitch(tmp_path, clips, "crossfade")

    assert _stream_seconds(output)["video"] == pytest.approx(5.5, abs=0.15)
    assert not _is_blue(output, 2.0)
