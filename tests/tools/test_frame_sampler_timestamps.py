"""A sampled frame shows the moment that its timestamp_seconds names."""
import shutil
import subprocess

import pytest

from tools.analysis.frame_sampler import FrameSampler

Image = pytest.importorskip("PIL.Image")

pytestmark = pytest.mark.skipif(
    not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="FFmpeg required"
)


@pytest.fixture(scope="module")
def ramp(tmp_path_factory):
    """12 s that get 20 levels brighter every second, so a frame shows its own time."""
    video = tmp_path_factory.mktemp("ramp") / "ramp.mp4"
    subprocess.run(
        ["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi",
         "-i", "color=black:s=32x32:r=10:d=12,format=gray,geq=lum='16+floor(T)*18'",
         "-c:v", "libx264", "-crf", "1", "-pix_fmt", "yuv420p", str(video)],
        check=True, capture_output=True,
    )
    return video


def _shown_seconds(video, tmp_path, **inputs):
    def level(path):
        return Image.open(path).convert("L").getpixel((16, 16))

    tool = FrameSampler()

    def sample(**kwargs):
        result = tool.execute({
            "input_path": str(video), "output_dir": str(tmp_path / "frames"), "format": "png", **kwargs,
        })
        assert result.success, result.error
        return result.data["frames"]

    seconds = {level(f["path"]): f["index"] for f in sample(strategy="timestamps", timestamps=list(range(12)))}
    frames = sample(**inputs)
    return [(f["timestamp_seconds"], seconds[level(f["path"])]) for f in frames]


def test_interval_frames_show_their_timestamp(ramp, tmp_path):
    assert _shown_seconds(ramp, tmp_path, strategy="interval", interval_seconds=5) == [(0, 0), (5, 5), (10, 10)]


def test_count_frames_show_their_timestamp(ramp, tmp_path):
    assert _shown_seconds(ramp, tmp_path, strategy="count", count=4) == [(0, 0), (3, 3), (6, 6), (9, 9)]
