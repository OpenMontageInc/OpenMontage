"""Jump cuts must keep sound and picture in sync, however many cuts there are.

Encoding each kept segment on its own pads every AAC segment past its
picture, so a stream copy of the pieces drifts further with each cut
(about 0.2 s after 15 cuts on a 65 s selfie). The source here flashes the
picture and bursts the tone on the same frame, after six silences; the cut
must keep them on the same frame.
"""

from __future__ import annotations

import array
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

FPS = 24
RATE = 48000
MARK_FRAME = 180  # 7.5 s, inside the 7th speech window
DURATION = 8.4


def _make_source(path: Path, mark_frame: int = MARK_FRAME, late_frames: int = 0) -> None:
    # Speech for 0.7 s of every 1.2 s, silence otherwise; a louder burst
    # and a white frame mark the same instant. ``late_frames`` drops the
    # first frames without moving the others, so the picture starts after
    # the sound, as in FFmpeg trims of phone footage.
    mark = mark_frame / FPS
    speech = "lt(mod(t,1.2),0.7)"
    burst = f"between(t,{mark},{mark + 1 / FPS - 1e-4})"
    audio = f"0.3*sin(2*PI*440*t)*{speech}+0.6*sin(2*PI*440*t)*{burst}"
    video = f"drawbox=x=0:y=0:w=iw:h=ih:color=white:t=fill:enable='eq(n,{mark_frame})'"
    if late_frames:
        video += f",trim=start_frame={late_frames}"
    subprocess.run(
        [
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", f"color=c=0x202020:s=64x64:r={FPS}:d={DURATION}",
            "-f", "lavfi", "-i", f"aevalsrc=exprs='{audio}':s={RATE}:d={DURATION}",
            "-vf", video, "-fps_mode", "passthrough",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-shortest", str(path),
        ],
        check=True, capture_output=True,
    )


def _probe(path: Path, *args: str) -> dict:
    return json.loads(subprocess.run(
        ["ffprobe", "-v", "error", *args, "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout)


def _flash_time(path: Path) -> float:
    """Presentation time of the white frame (what a player shows, gaps included)."""
    pts = [float(f["pts_time"]) for f in _probe(
        path, "-select_streams", "v:0", "-show_entries", "frame=pts_time")["frames"]]
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-vf", "scale=1:1", "-fps_mode", "passthrough",
         "-f", "rawvideo", "-pix_fmt", "gray", "-"],
        check=True, capture_output=True,
    ).stdout
    assert len(raw) == len(pts)
    return pts[next(i for i, luma in enumerate(raw) if luma > 200)]


def _burst_time(path: Path) -> float:
    stream = _probe(path, "-select_streams", "a:0", "-show_entries", "stream=start_time")
    start = float(stream["streams"][0].get("start_time") or 0)
    raw = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", str(RATE),
         "-f", "s16le", "-acodec", "pcm_s16le", "-"],
        check=True, capture_output=True,
    ).stdout
    samples = array.array("h", raw)
    return start + next(i for i, s in enumerate(samples) if abs(s) > 0.6 * 32767) / RATE


def _stream_durations(path: Path) -> dict[str, float]:
    info = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,duration,r_frame_rate",
         "-of", "json", str(path)],
        check=True, capture_output=True, text=True,
    ).stdout)
    return {s["codec_type"]: float(s["duration"]) for s in info["streams"]}


@pytest.fixture
def cut(tmp_path: Path) -> Path:
    source = tmp_path / "selfie.mp4"
    _make_source(source)
    assert abs(_flash_time(source) - _burst_time(source)) < 0.01
    out = tmp_path / "cut.mp4"
    result = SilenceCutter().execute({
        "input_path": str(source), "output_path": str(out), "mode": "remove",
        "min_silence_duration": 0.3, "padding_seconds": 0.05,
    })
    assert result.success, result.error
    assert result.data["silence_segments"] >= 6
    return out


def test_jump_cut_keeps_picture_and_sound_on_the_same_frame(cut: Path) -> None:
    flash, burst = _flash_time(cut), _burst_time(cut)
    assert flash < DURATION - 2.0  # silences really were removed
    assert abs(burst - flash) < 0.04, f"sound {burst:.3f}s vs picture {flash:.3f}s"


def test_jump_cut_sound_and_picture_last_equally_long(cut: Path) -> None:
    durations = _stream_durations(cut)
    assert abs(durations["audio"] - durations["video"]) < 0.04, durations


def test_jump_cut_keeps_sync_when_picture_starts_after_sound(tmp_path: Path) -> None:
    source = tmp_path / "late.mp4"
    _make_source(source, mark_frame=11, late_frames=1)  # mark in the first piece
    start = _probe(source, "-select_streams", "v:0", "-show_entries", "stream=start_time")
    assert float(start["streams"][0]["start_time"]) == pytest.approx(1 / FPS, abs=1e-3)
    assert abs(_flash_time(source) - _burst_time(source)) < 0.01
    out = tmp_path / "cut.mp4"
    result = SilenceCutter().execute({
        "input_path": str(source), "output_path": str(out), "mode": "remove",
        "min_silence_duration": 0.3, "padding_seconds": 0.05,
    })
    assert result.success, result.error
    flash, burst = _flash_time(out), _burst_time(out)
    assert abs(burst - flash) < 0.02, f"sound {burst:.3f}s vs picture {flash:.3f}s"
