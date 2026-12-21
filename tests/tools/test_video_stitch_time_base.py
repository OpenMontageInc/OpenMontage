"""Stream-copy stitching requires the input video time bases to match."""

import json
import shutil
import subprocess

import pytest

from tools.video.video_stitch import VideoStitch


pytestmark = pytest.mark.skipif(
    not shutil.which("ffmpeg") or not shutil.which("ffprobe"), reason="FFmpeg required"
)


@pytest.fixture
def mismatched_clips(tmp_path):
    clips = []
    for timescale in ("15360", "90000"):
        clip = tmp_path / f"{timescale}.mp4"
        subprocess.run([
            "ffmpeg", "-v", "error", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=64x48:rate=30:duration=2",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-bf", "0",
            "-video_track_timescale", timescale, str(clip),
        ], check=True, capture_output=True)
        clips.append(str(clip))
    return clips


def test_validate_reports_the_mismatched_video_time_base(mismatched_clips):
    result = VideoStitch().execute({"operation": "validate", "clips": mismatched_clips})

    assert result.success, result.error
    assert not result.data["compatible"]
    assert result.data["mismatches"][0]["differences"] == [
        "video time base: clip[0]=1/15360 vs clip[1]=1/90000",
    ]


def test_cut_requires_normalization_for_mismatched_video_time_bases(tmp_path, mismatched_clips):
    output = tmp_path / "stitched.mp4"
    inputs = {"operation": "stitch", "clips": mismatched_clips, "output_path": str(output)}

    result = VideoStitch().execute(inputs)
    assert not result.success
    assert "auto_normalize=true" in result.error
    assert not output.exists()

    normalized = VideoStitch().execute({**inputs, "auto_normalize": True})
    assert normalized.success, normalized.error
    probe = subprocess.run([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-count_frames",
        "-show_entries", "stream=nb_read_frames,duration", "-of", "json", str(output),
    ], check=True, capture_output=True, text=True)
    stream = json.loads(probe.stdout)["streams"][0]
    assert int(stream["nb_read_frames"]) == 120
    assert float(stream["duration"]) == pytest.approx(4, abs=1 / 30)
