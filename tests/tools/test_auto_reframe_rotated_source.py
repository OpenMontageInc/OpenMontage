"""Phones store portrait video as landscape frames plus a rotation."""

import json
import shutil
import subprocess
from types import SimpleNamespace

import pytest

from tools.video.auto_reframe import AutoReframe


def can_write_rotation():
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        return False
    options = subprocess.run(["ffmpeg", "-h", "long"], capture_output=True, text=True)
    return "-display_rotation" in options.stdout


needs_rotation = pytest.mark.skipif(
    not can_write_rotation(), reason="FFmpeg with -display_rotation (6.0+) required"
)

LOSSLESS = ["-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv420p"]


def run(*command):
    return subprocess.run(command, check=True, capture_output=True, timeout=30).stdout


def ffmpeg(*arguments):
    return run("ffmpeg", "-v", "error", "-y", *map(str, arguments))


def make_pair(tmp_path, rotation, sar="1"):
    """Return the same portrait picture stored upright and stored on its side."""
    upright, sideways, rotated = (
        tmp_path / f"{name}.mp4" for name in ("upright", "sideways", "rotated")
    )
    ffmpeg(
        "-f", "lavfi", "-i", "testsrc2=s=72x128:r=4:d=0.5", "-vf", f"setsar={sar}",
        *LOSSLESS, upright,
    )
    turn = {90: "transpose=clock", -90: "transpose=cclock"}[rotation]
    ffmpeg("-i", upright, "-vf", turn, *LOSSLESS, sideways)
    ffmpeg("-display_rotation", rotation, "-i", sideways, "-c", "copy", rotated)
    return upright, rotated


def stored_stream(path):
    return json.loads(
        run(
            "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
            "stream=width,height,sample_aspect_ratio:stream_side_data_list",
            "-of", "json", str(path),
        )
    )["streams"][0]


def frames(path):
    return ffmpeg("-i", path, "-f", "rawvideo", "-pix_fmt", "rgb24", "-")


def reframe(source, output, **inputs):
    inputs.setdefault("face_tracking_json", str(source.parent / "faces.json"))
    result = AutoReframe().execute(
        {"input_path": str(source), "output_path": str(output), **inputs}
    )
    assert result.success, result.error
    return result


@pytest.fixture(autouse=True)
def no_faces(tmp_path):
    (tmp_path / "faces.json").write_text('{"faces": []}', encoding="utf-8")


@needs_rotation
@pytest.mark.parametrize("rotation", [90, -90])
@pytest.mark.parametrize("sar", ["1", "4/3"])
@pytest.mark.parametrize(
    "size", [(128, 72), (64, 64), (64, 80)], ids=["landscape", "square", "4_5"]
)
def test_rotated_clip_is_framed_like_the_upright_one(tmp_path, rotation, sar, size):
    upright, rotated = make_pair(tmp_path, rotation, sar)
    stored = stored_stream(rotated)
    assert (stored["width"], stored["height"]) == (128, 72)
    assert abs(stored["side_data_list"][0]["rotation"]) == 90

    target = {"target_width": size[0], "target_height": size[1]}
    expected = reframe(upright, tmp_path / "expected.mp4", **target)
    actual = reframe(rotated, tmp_path / "actual.mp4", **target)

    assert actual.artifacts == [str(tmp_path / "actual.mp4")]
    assert frames(actual.artifacts[0]) == frames(expected.artifacts[0])
    assert actual.data["source_resolution"] == "72x128"
    assert actual.data["crop_resolution"] == expected.data["crop_resolution"]


@needs_rotation
def test_rotated_clip_follows_the_face(tmp_path):
    upright, rotated = make_pair(tmp_path, 90)
    faces = tmp_path / "low_face.json"
    box = {"x": 0.4, "y": 0.7, "width": 0.2, "height": 0.1}
    faces.write_text(
        json.dumps({"faces": [{"timestamp_seconds": 0, "bbox": box}]}), encoding="utf-8"
    )
    target = {"target_width": 72, "target_height": 72, "face_tracking_json": str(faces)}

    result = reframe(rotated, tmp_path / "actual.mp4", **target)

    # Face centre y = 0.75 * 128 = 96, placed 35% down a 72 px crop: 96 - 25.2,
    # held inside the frame at 128 - 72 = 56.
    ffmpeg(
        "-i", upright, "-vf", "crop=72:72:0:56,scale=72:72,setsar=1",
        "-c:v", "libx264", "-crf", "18", "-preset", "fast", tmp_path / "oracle.mp4",
    )
    assert result.data["method"] == "face_tracked"
    assert frames(tmp_path / "actual.mp4") == frames(tmp_path / "oracle.mp4")


@needs_rotation
def test_rotated_clip_with_the_target_shape_keeps_the_whole_picture(tmp_path):
    upright, rotated = make_pair(tmp_path, 90)

    result = reframe(rotated, tmp_path / "actual.mp4", target_aspect="portrait")

    # Written out upright, so later steps that read the stored size get it right.
    stream = stored_stream(tmp_path / "actual.mp4")
    assert result.artifacts == [str(tmp_path / "actual.mp4")]
    assert result.data["crop_resolution"] == "72x128"
    assert (stream["width"], stream["height"]) == (1080, 1920)
    assert "side_data_list" not in stream
    ffmpeg(
        "-i", upright, "-vf", "scale=1080:1920,setsar=1",
        "-c:v", "libx264", "-crf", "18", "-preset", "fast", tmp_path / "oracle.mp4",
    )
    assert frames(tmp_path / "actual.mp4") == frames(tmp_path / "oracle.mp4")


@needs_rotation
def test_upside_down_clip_keeps_its_stored_shape(tmp_path):
    upright, _ = make_pair(tmp_path, 90)
    flipped = tmp_path / "flipped.mp4"
    ffmpeg("-display_rotation", 180, "-i", upright, "-c", "copy", flipped)

    result = reframe(flipped, tmp_path / "actual.mp4", target_width=72, target_height=72)

    assert result.data["source_resolution"] == "72x128"
    assert result.data["crop_resolution"] == "72x72"


@needs_rotation
def test_rotated_square_clip_is_still_returned_unchanged(tmp_path):
    plain, rotated = tmp_path / "plain.mp4", tmp_path / "rotated.mp4"
    ffmpeg("-f", "lavfi", "-i", "testsrc2=s=72x72:r=4:d=0.5", *LOSSLESS, plain)
    ffmpeg("-display_rotation", 90, "-i", plain, "-c", "copy", rotated)

    result = reframe(rotated, tmp_path / "actual.mp4", target_aspect="square")

    assert result.data["output"] == str(rotated)
    assert not (tmp_path / "actual.mp4").exists()


def test_rotation_is_found_behind_other_side_data(monkeypatch):
    stream = {
        "width": 1920, "height": 1080, "r_frame_rate": "30/1", "sample_aspect_ratio": "4:3",
        "side_data_list": [
            {"side_data_type": "DOVI configuration record"},
            {"side_data_type": "Display Matrix", "rotation": -90},
        ],
    }
    probe = SimpleNamespace(stdout=json.dumps({"streams": [stream]}))
    monkeypatch.setattr(AutoReframe, "run_command", lambda *args, **kwargs: probe)

    assert AutoReframe()._get_video_info("phone.mov") == (1080, 1920, 30.0, 0.75, True)


def test_renders_cached_with_the_wrong_crop_are_not_reused():
    inputs = {"input_path": "phone.mp4", "target_aspect": "portrait"}
    before = AutoReframe()
    before.version = "0.1.1"

    assert AutoReframe().cache_key(inputs) != before.cache_key(inputs)
