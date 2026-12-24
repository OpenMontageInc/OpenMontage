"""A cut with no media in its range must fail, not leave an empty file."""
import shutil
import subprocess

import pytest

from tools.video.video_trimmer import VideoTrimmer


@pytest.mark.skipif(not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg required")
@pytest.mark.parametrize("start,end", [(5, 6), (1.5, 0.5), (1, 1)])
def test_empty_range_is_an_error(tmp_path, start, end):
    source = tmp_path / "source.mp4"
    subprocess.run([
        "ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=64x64:r=25:d=2",
        "-c:v", "libx264", "-pix_fmt", "yuv420p", str(source),
    ], check=True, timeout=30)
    output = tmp_path / "cut.mp4"

    result = VideoTrimmer().execute({
        "operation": "cut", "input_path": str(source), "output_path": str(output),
        "start_seconds": start, "end_seconds": end,
    })

    assert not result.success
    assert "Nothing to cut" in result.error
    assert not output.exists()
