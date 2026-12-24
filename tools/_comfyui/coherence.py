"""Warn when a generated clip may be a strobe of unrelated frames.

A video workflow fed an image latent returns independent stills in a valid MP4:
ffprobe reports nothing wrong, and only the change between consecutive frames
shows it. This is a hint for review, not a verdict: a continuous clip with
regular lighting changes, or a fast uniform pan, gives the same numbers.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

WIDTH, HEIGHT = 104, 60
# Mean difference between neighboring frames (0-255 gray levels) and its
# coefficient of variation. Unrelated stills differ a lot, and evenly.
MEAN_ABOVE = 25.0
CV_BELOW = 0.35


def assess_coherence(path: Path) -> dict[str, Any] | None:
    """Frame-difference statistics of a clip; None when they cannot be measured."""
    try:
        import numpy as np
    except ImportError:
        return None
    try:
        proc = subprocess.run(
            ["ffmpeg", "-v", "error", "-i", str(path),
             "-vf", f"scale={WIDTH}:{HEIGHT},format=gray", "-f", "rawvideo", "-"],
            capture_output=True, check=False, timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    pixels = np.frombuffer(proc.stdout, dtype=np.uint8)
    count = pixels.size // (WIDTH * HEIGHT)
    if count < 3:
        return None
    frames = pixels[: count * WIDTH * HEIGHT].reshape(count, HEIGHT, WIDTH).astype(np.int16)
    diffs = np.abs(np.diff(frames, axis=0)).mean(axis=(1, 2))
    mean = float(diffs.mean())
    cv = float(diffs.std() / mean) if mean else 0.0
    return {
        "frames_analyzed": int(count),
        "mean_abs_diff": round(mean, 2),
        "cv": round(cv, 3),
        "possible_strobing": mean > MEAN_ABOVE and cv < CV_BELOW,
    }


def coherence_warning(coherence: dict[str, Any]) -> str | None:
    """Review note for a flagged clip."""
    if not coherence["possible_strobing"]:
        return None
    return (
        "Review this clip: consecutive frames differ as much as unrelated stills "
        f"would (mean {coherence['mean_abs_diff']:.1f}, coefficient of variation "
        f"{coherence['cv']:.2f}). Regular lighting changes or a fast pan give the same "
        "numbers, so the render was kept. If it does flicker between unrelated "
        "images, check that the workflow uses a video latent, with `length` as the "
        "frame count and `batch_size` 1."
    )
