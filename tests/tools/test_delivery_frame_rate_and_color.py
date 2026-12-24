"""Talking-head delivery: keep the source frame rate and deliver tagged BT.709.

- ``video_compose`` ``encode`` with a profile must not force 30 fps onto 24 or
  25 fps footage, and must write yuv420p, BT.709 tags and a faststart moov.
- ``remotion_caption_burn`` must render at the source frame rate.
- Remotion writes untagged-looking yuvj420p (BT.601, full range). Its output
  must be converted to yuv420p BT.709 limited range, with the colours kept.
"""

from __future__ import annotations

import json
import math
import shutil
import subprocess
from pathlib import Path

import pytest

from tools.video.remotion_caption_burn import RemotionCaptionBurn
from tools.video.video_compose import VideoCompose

pytestmark = pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"),
    reason="native FFmpeg and FFprobe required",
)

COLOUR = (60, 120, 180)  # a mid skin-to-sky tone, away from the range limits


def _run(args: list[str]) -> bytes:
    return subprocess.run(args, check=True, capture_output=True).stdout


def _clip(path: Path, fps: str, seconds: float = 1.0, audio: bool = True) -> Path:
    args = ["ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", f"testsrc2=s=64x64:r={fps}:d={seconds}"]
    if audio:
        args += ["-f", "lavfi", "-i", f"sine=frequency=440:sample_rate=48000:duration={seconds}"]
    args += ["-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p"]
    args += ["-c:a", "aac", "-shortest"] if audio else []
    _run(args + [str(path)])
    return path


def _remotion_like(path: Path, fps: str = "24", seconds: float = 1.0) -> Path:
    """What `npx remotion render` writes by default: yuvj420p, BT.601, full range.

    Its audio is a re-encode of the source's (here: a different tone), which
    Remotion delays by two AAC frames (42.7 ms at 48 kHz).
    """
    hex_colour = "0x%02X%02X%02X" % COLOUR
    _run([
        "ffmpeg", "-v", "error", "-y",
        "-f", "lavfi", "-i", f"color=c={hex_colour}:s=64x64:r={fps}:d={seconds}",
        "-f", "lavfi", "-i", f"sine=frequency=880:sample_rate=48000:duration={seconds}",
        "-vf", "scale=out_color_matrix=bt601:out_range=pc,format=yuvj420p",
        "-c:v", "libx264", "-preset", "ultrafast",
        "-colorspace", "bt470bg", "-color_range", "pc",
        "-c:a", "aac", "-shortest", str(path),
    ])
    return path


def _video_stream(path: Path) -> dict:
    info = json.loads(_run([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "stream=width,height,pix_fmt,r_frame_rate,color_range,color_space,"
        "color_transfer,color_primaries", "-of", "json", str(path),
    ]))
    return info["streams"][0]


def _assert_bt709_delivery(path: Path) -> None:
    stream = _video_stream(path)
    assert stream["pix_fmt"] == "yuv420p", stream
    assert stream.get("color_range") == "tv", stream
    for key in ("color_space", "color_transfer", "color_primaries"):
        assert stream.get(key) == "bt709", stream


def _plane_means(path: Path) -> tuple[float, float, float]:
    stream = _video_stream(path)
    w, h = stream["width"], stream["height"]
    raw = _run(["ffmpeg", "-v", "error", "-i", str(path), "-frames:v", "1",
                "-f", "rawvideo", "-pix_fmt", "yuv420p", "-"])
    y, u, v = raw[: w * h], raw[w * h: w * h * 5 // 4], raw[w * h * 5 // 4:]
    return tuple(sum(p) / len(p) for p in (y, u, v))


def _bt709_limited(rgb: tuple[int, int, int]) -> tuple[float, float, float]:
    r, g, b = (c / 255 for c in rgb)
    kr, kb = 0.2126, 0.0722
    ey = kr * r + (1 - kr - kb) * g + kb * b
    return (16 + 219 * ey,
            128 + 224 * (b - ey) / (2 * (1 - kb)),
            128 + 224 * (r - ey) / (2 * (1 - kr)))


def _assert_colour_kept(path: Path) -> None:
    got, want = _plane_means(path), _bt709_limited(COLOUR)
    assert all(abs(g - w) <= 2 for g, w in zip(got, want)), (got, want)


def _has_faststart(path: Path) -> bool:
    data = path.read_bytes()
    return 0 <= data.find(b"moov") < data.find(b"mdat")


# ---------------------------------------------------------------- encode --

@pytest.mark.parametrize("source_fps,expected", [("24", "24/1"), ("25", "25/1"), ("60", "30/1")])
def test_encode_profile_keeps_source_rate_under_cap(tmp_path, source_fps, expected):
    source = _clip(tmp_path / "in.mp4", source_fps)
    out = tmp_path / "reel.mp4"
    result = VideoCompose().execute({
        "operation": "encode", "input_path": str(source), "output_path": str(out),
        "profile": "instagram_reels", "preset": "ultrafast",
    })
    assert result.success, result.error
    assert _video_stream(out)["r_frame_rate"] == expected


def test_encode_profile_writes_tagged_bt709_faststart(tmp_path):
    source = _clip(tmp_path / "in.mp4", "24")
    out = tmp_path / "reel.mp4"
    result = VideoCompose().execute({
        "operation": "encode", "input_path": str(source), "output_path": str(out),
        "profile": "instagram_reels", "preset": "ultrafast",
    })
    assert result.success, result.error
    _assert_bt709_delivery(out)
    assert _has_faststart(out)


def test_encode_converts_remotion_colours_to_bt709(tmp_path):
    source = _remotion_like(tmp_path / "remotion.mp4")
    out = tmp_path / "final.mp4"
    result = VideoCompose().execute({
        "operation": "encode", "input_path": str(source), "output_path": str(out),
        "preset": "ultrafast",
    })
    assert result.success, result.error
    _assert_bt709_delivery(out)
    _assert_colour_kept(out)


# ---------------------------------------------------- remotion caption burn --

def _caption_burn(tmp_path, monkeypatch, source: Path, remotion_output: Path | None = None):
    composer = tmp_path / "remotion-composer"
    (composer / "node_modules").mkdir(parents=True)
    (composer / "package.json").write_text("{}", encoding="utf-8")
    tool = RemotionCaptionBurn()
    monkeypatch.setattr(tool, "_find_remotion_root", lambda: composer)
    monkeypatch.setattr(tool, "_remotion_available", lambda: True)
    real_run = tool.run_command
    renders: list[list[str]] = []

    def run(cmd, *args, **kwargs):
        if "remotion" in cmd:
            renders.append(list(cmd))
            out = next(a.split("=", 1)[1] for a in cmd if a.startswith("--output="))
            shutil.copy(remotion_output or _remotion_like(tmp_path / "raw.mp4"), out)
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(tool, "run_command", run)
    out = tmp_path / "captioned.mp4"
    result = tool.execute({
        "input_path": str(source), "output_path": str(out),
        "segments": [{"start": 0.0, "end": 0.9, "text": "bonjour",
                      "words": [{"word": "bonjour", "start": 0.0, "end": 0.9}]}],
    })
    assert result.success, result.error
    assert len(renders) == 1
    return result, renders[0], out


@pytest.mark.parametrize("fps", ["24", "25"])
def test_caption_burn_renders_at_source_rate(tmp_path, monkeypatch, fps):
    source = _clip(tmp_path / "selfie.mp4", fps, seconds=2.0, audio=False)
    result, cmd, _ = _caption_burn(tmp_path, monkeypatch, source)
    frames = math.ceil(2.0 * int(fps))
    assert f"--fps={fps}" in cmd
    assert f"--frames=0-{frames - 1}" in cmd
    assert result.data["total_frames"] == frames


def _audio_packets(path: Path) -> list[tuple[str, str]]:
    info = json.loads(_run([
        "ffprobe", "-v", "error", "-select_streams", "a:0", "-show_packets",
        "-show_data_hash", "sha256", "-show_entries", "packet=pts,data_hash",
        "-of", "json", str(path),
    ]))
    return [(p["pts"], p["data_hash"]) for p in info["packets"]]


def test_caption_burn_delivers_tagged_bt709(tmp_path, monkeypatch):
    source = _clip(tmp_path / "selfie.mp4", "24")
    _, _, out = _caption_burn(tmp_path, monkeypatch, source)
    _assert_bt709_delivery(out)
    _assert_colour_kept(out)


def test_caption_burn_keeps_the_source_audio_in_sync(tmp_path, monkeypatch):
    """Captions only draw over the picture: the source sound comes back untouched,
    not Remotion's re-encode, which lands two AAC frames late."""
    source = _clip(tmp_path / "selfie.mp4", "24")
    _, _, out = _caption_burn(tmp_path, monkeypatch, source)
    assert _audio_packets(out) == _audio_packets(source)


# ------------------------------------------------- video_compose remotion --

def test_remotion_render_delivers_tagged_bt709(tmp_path, monkeypatch):
    raw = _remotion_like(tmp_path / "raw.mp4")
    out = tmp_path / "explainer.mp4"
    monkeypatch.setattr("tools.video.video_compose.shutil.which", lambda _: "/usr/bin/npx")
    tool = VideoCompose()
    real_run = tool.run_command

    def run(cmd, *args, **kwargs):
        if cmd[:3] == ["npx", "remotion", "render"]:
            shutil.copy(raw, cmd[5])
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(tool, "run_command", run)
    result = tool._remotion_render({"composition_data": {"cuts": []}, "output_path": str(out)})
    assert result.success, result.error
    _assert_bt709_delivery(out)
    _assert_colour_kept(out)
