"""comfyui_video warns about clips that may strobe, and never rejects them."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tools._comfyui.coherence import HEIGHT, WIDTH, assess_coherence, coherence_warning
from tools.video.comfyui_video import ComfyUIVideo

pytest.importorskip("numpy")
needs_ffmpeg = pytest.mark.skipif(shutil.which("ffmpeg") is None, reason="ffmpeg is required")

NOISE = "nullsrc=s=104x60:r=24:d=1,geq=lum='random(0)*255':cb=128:cr=128"
MOTION = "testsrc2=s=320x180:r=24:d=1"
# One continuous moving pattern whose lighting flips on every frame.
FLASHING_MOTION = (
    "nullsrc=s=208x120:r=24:d=1,"
    "geq=lum='if(mod(N,2),235-mod(X+4*N,40),16+mod(X+4*N,40))':cb=128:cr=128"
)


def _clip(path: Path, source: str) -> Path:
    subprocess.run(
        ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", source,
         "-c:v", "libx264", "-crf", "1", "-pix_fmt", "yuv420p", str(path)],
        check=True, timeout=60,
    )
    return path


def _frames_with_steps(steps: list[int]) -> bytes:
    """Gray frames whose difference from the previous one is exactly each step."""
    level, levels = 0, [0]
    for step in steps:
        level = level - step if level >= step else level + step
        levels.append(level)
    return b"".join(bytes([value]) * (WIDTH * HEIGHT) for value in levels)


@pytest.mark.parametrize(
    "steps, flagged",
    [
        ([30] * 12, True),  # High and even, like unrelated stills.
        ([60, 5] * 6, False),  # High but uneven: cuts between held shots.
        ([10] * 12, False),  # Even but small: ordinary motion.
        ([0] * 12, False),  # A static clip must not divide by zero.
    ],
)
def test_needs_a_high_and_even_difference(tmp_path, monkeypatch, steps, flagged) -> None:
    done = subprocess.CompletedProcess([], 0, stdout=_frames_with_steps(steps))
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_k: done)
    result = assess_coherence(tmp_path / "x.mp4")
    assert result["possible_strobing"] is flagged
    assert bool(coherence_warning(result)) is flagged


def test_a_failed_decode_is_not_judged_on_its_partial_output(tmp_path, monkeypatch) -> None:
    failed = subprocess.CompletedProcess([], 1, stdout=_frames_with_steps([30] * 12))
    monkeypatch.setattr(subprocess, "run", lambda *_a, **_k: failed)
    assert assess_coherence(tmp_path / "x.mp4") is None


@pytest.mark.parametrize("error", [OSError("no ffmpeg"), subprocess.TimeoutExpired("ffmpeg", 120)])
def test_no_result_when_ffmpeg_cannot_run(tmp_path, monkeypatch, error) -> None:
    def fail(*_args, **_kwargs):
        raise error

    monkeypatch.setattr(subprocess, "run", fail)
    assert assess_coherence(tmp_path / "x.mp4") is None


class _FakeClient:
    """Stands in for a ComfyUI server that returns a ready-made file."""

    last_timing: dict = {}

    def __init__(self, source: str | None) -> None:
        self.source = source

    def is_available(self) -> bool:
        return True

    def generate(self, _workflow, *, dest: Path, **_kwargs) -> list[Path]:
        if self.source is None:
            dest.write_bytes(b"not a video")
            return [dest]
        return [_clip(dest, self.source)]


def _render(tmp_path: Path, source: str | None):
    tool = ComfyUIVideo()
    tool._client = _FakeClient(source)
    return tool.execute({
        "prompt": "test",
        "workflow_json": json.dumps({"1": {"class_type": "SaveVideo", "inputs": {}}}),
        "output_node": "1",
        "output_path": str(tmp_path / "clip.mp4"),
    })


@needs_ffmpeg
@pytest.mark.parametrize(
    "source, flagged",
    [
        (NOISE, True),
        (FLASHING_MOTION, True),  # Known false positive: this is why it only warns.
        (MOTION, False),
    ],
    ids=["unrelated_frames", "continuous_clip_with_flashing_light", "ordinary_motion"],
)
def test_the_render_is_kept_and_a_suspicious_one_carries_a_warning(tmp_path, source, flagged) -> None:
    result = _render(tmp_path, source)
    assert result.success, result.error
    assert result.artifacts == [str(tmp_path / "clip.mp4")]
    assert result.data["coherence"]["possible_strobing"] is flagged
    assert ("coherence_warning" in result.data) is flagged


@needs_ffmpeg
def test_an_unreadable_file_gets_no_coherence_result(tmp_path) -> None:
    result = _render(tmp_path, None)
    assert result.success, result.error
    assert "coherence" not in result.data
    assert "coherence_warning" not in result.data
