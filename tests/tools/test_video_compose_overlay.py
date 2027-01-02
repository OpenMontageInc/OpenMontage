"""Timed video overlays should play from their first frame when they appear."""

import shutil
import subprocess

import pytest

from tools.video.video_compose import VideoCompose


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg required")
def test_delayed_overlay_starts_at_its_first_frame(tmp_path):
    base = tmp_path / "base.mp4"
    overlay = tmp_path / "overlay.mp4"
    output = tmp_path / "output.mp4"
    for path, source in [
        (base, "color=black:s=64x64:r=4:d=3"),
        (overlay, "color=white:s=64x64:r=4:d=2,drawbox=color=gray:t=fill:enable='gte(t,1)'"),
    ]:
        subprocess.run([
            "ffmpeg", "-v", "error", "-f", "lavfi", "-i", source,
            "-c:v", "libx264", str(path),
        ], check=True, capture_output=True)

    result = VideoCompose().execute({
        "operation": "overlay", "input_path": str(base), "output_path": str(output),
        "overlays": [{"asset_path": str(overlay), "start_seconds": 1, "end_seconds": 2.5}],
    })
    assert result.success, result.error

    # Decode one luminance sample per frame, allowing for codec rounding.
    frames = subprocess.check_output([
        "ffmpeg", "-v", "error", "-i", str(output), "-vf", "scale=1:1",
        "-pix_fmt", "gray", "-f", "rawvideo", "-",
    ])
    assert frames[3] < 20  # base
    assert frames[4] > 230  # first overlay frame
    assert 105 < frames[8] < 150  # second half of overlay
    assert frames[11] < 20  # back to base
