"""A presenter edit (renderer_family "presenter") renders through video_compose.

TalkingHead plays footage it is handed, not `cuts`. video_compose used to pass it the edit as is,
so it looked for a video with an empty name and every presenter render failed.
"""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from schemas.artifacts import validate_artifact
from tools.video.video_compose import VideoCompose

COMPOSER = Path(__file__).resolve().parents[2] / "remotion-composer"


def _edit(cuts: list[dict], **extra) -> dict:
    return {"version": "1.0", "renderer_family": "presenter", "render_runtime": "remotion", "cuts": cuts, **extra}


def _cut(id_: str, start: float, end: float, source: str = "host.mp4", **extra) -> dict:
    return {"id": id_, "source": source, "in_seconds": start, "out_seconds": end, **extra}


def _footage(path: Path, size: str = "640x360", *, rotate: int = 0) -> Path:
    """Three seconds with sound: one red, one green, one blue."""
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        pytest.skip("FFmpeg is not installed")
    colors = [arg for c in ("red", "lime", "blue") for arg in ("-f", "lavfi", "-i", f"color={c}:s={size}:r=30:d=1")]
    plain = path.with_name(f"plain-{path.name}")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", *colors, "-f", "lavfi", "-i", "sine=f=440:d=3",
         "-filter_complex", "[0][1][2]concat=n=3[v]", "-map", "[v]", "-map", "3:a",
         "-pix_fmt", "yuv420p", str(plain)],
        check=True,
    )
    if not rotate:
        return plain.rename(path)
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-display_rotation", str(rotate), "-i", str(plain), "-c", "copy", str(path)],
        check=True,
    )
    return path


@pytest.fixture
def remotion_call(monkeypatch, tmp_path) -> dict:
    """Stub the Remotion CLI and record its command, props and timeout. FFmpeg still runs."""
    seen: dict = {}
    real = VideoCompose.run_command

    def run(self, command, **kwargs):
        if command[0] != "npx":
            return real(self, command, **kwargs)
        props = next(arg for arg in command if arg.startswith("--props="))
        seen.update(command=command, timeout=kwargs["timeout"], props=json.loads(Path(props[8:]).read_text()))
        (tmp_path / "out.mp4").write_bytes(b"rendered")

    monkeypatch.setattr(VideoCompose, "run_command", run)
    monkeypatch.setattr("tools.video.video_compose.shutil.which", lambda name: name)
    return seen


def test_cuts_become_back_to_back_clips() -> None:
    clips = VideoCompose._cuts_to_talking_head_clips([
        _cut("a", 2, 6),
        _cut("b", 10, 14, speed=2),
        _cut("c", 0, 3, source_in_seconds=30),
    ])

    assert clips == [
        {"src": "host.mp4", "startSeconds": 0.0, "durationSeconds": 4.0, "trimBeforeSeconds": 2.0, "playbackRate": 1.0},
        {"src": "host.mp4", "startSeconds": 4.0, "durationSeconds": 2.0, "trimBeforeSeconds": 10.0, "playbackRate": 2.0},
        {"src": "host.mp4", "startSeconds": 6.0, "durationSeconds": 3.0, "trimBeforeSeconds": 30.0, "playbackRate": 1.0},
    ]


@pytest.mark.parametrize("cut", [
    _cut("bad", 0, 2, source="", type="text_card", text="Hi"),
    _cut("bad", 0, 2, source="slide.png"),
    _cut("bad", 0, 2, source=""),
    _cut("bad", 0, 2, layer="overlay"),
    _cut("bad", 2, 2),
], ids=["component", "still", "no source", "overlay layer", "no duration"])
def test_a_cut_it_cannot_play_is_an_error_not_a_gap(remotion_call, cut, tmp_path) -> None:
    result = VideoCompose()._remotion_render({
        "edit_decisions": _edit([_cut("ok", 0, 2), cut]), "output_path": str(tmp_path / "out.mp4"),
    })

    assert not result.success
    assert "bad" in result.error and "overlays" in result.error
    assert not remotion_call


@pytest.mark.parametrize("profile, rotate, expected", [
    (None, 0, ["640", "360"]),
    (None, 90, ["360", "640"]),
    ("tiktok", 0, ["1080", "1920"]),
], ids=["footage", "rotated phone footage", "profile"])
def test_frame_size(remotion_call, tmp_path, profile, rotate, expected) -> None:
    host = _footage(tmp_path / "my host.mp4", rotate=rotate)
    result = VideoCompose()._remotion_render({
        "edit_decisions": _edit([_cut("a", 0, 3, host.as_uri())]),
        "output_path": str(tmp_path / "out.mp4"), "profile": profile,
    })

    assert result.success, result.error
    command = remotion_call["command"]
    assert [command[command.index(flag) + 1] for flag in ("--width", "--height")] == expected
    assert remotion_call["props"]["clips"][0]["src"].endswith("my host.mp4")
    assert "cuts" not in remotion_call["props"]


def test_the_time_limit_grows_with_the_number_of_cuts(remotion_call, tmp_path) -> None:
    cuts = [_cut(str(i), i, i + 1) for i in range(120)]
    result = VideoCompose()._remotion_render({"edit_decisions": _edit(cuts), "output_path": str(tmp_path / "out.mp4")})

    assert result.success, result.error
    assert remotion_call["timeout"] == 120 * 15


def test_props_that_already_name_the_video_are_left_alone(remotion_call, tmp_path) -> None:
    data = {"renderer_family": "presenter", "videoSrc": "talking-head/host.mp4", "captions": []}
    result = VideoCompose()._remotion_render({"composition_data": data, "output_path": str(tmp_path / "out.mp4")})

    assert result.success, result.error
    assert remotion_call["props"]["videoSrc"] == "talking-head/host.mp4" and "clips" not in remotion_call["props"]


def test_a_presenter_edit_renders(tmp_path) -> None:
    """Real render: the footage's last second, then its first two at double speed under a title."""
    if not (shutil.which("npx") and (COMPOSER / "node_modules").exists()):
        pytest.skip("Remotion is not installed")
    Image = pytest.importorskip("PIL.Image")
    _footage(tmp_path / "host.mp4")
    edit = _edit(
        [_cut("end", 2, 3, "host"), _cut("start", 0, 2, "host", speed=2)],
        overlays=[{"type": "section_title", "text": "TITLE", "in_seconds": 1, "out_seconds": 2, "position": "upper_third"}],
    )
    validate_artifact("edit_decisions", edit)
    output = tmp_path / "out.mp4"
    asset = {"id": "host", "type": "video", "path": str(tmp_path / "host.mp4"), "source_tool": "camera", "scene_id": "s"}

    result = VideoCompose().execute({
        "operation": "render", "edit_decisions": edit, "output_path": str(output),
        "asset_manifest": {"version": "1.0", "assets": [asset]},
    })

    assert result.success, result.error
    video = json.loads(subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_streams", "-of", "json", str(output)],
        check=True, capture_output=True, text=True,
    ).stdout)["streams"][0]
    assert (video["width"], video["height"], video["nb_frames"]) == (640, 360, "60")
    volume = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(output), "-af", "volumedetect", "-f", "null", "-"],
        check=True, capture_output=True, text=True,
    ).stderr
    assert float(volume.split("mean_volume:")[1].split("dB")[0]) > -40, "the presenter's voice is missing"

    def frame(seconds: float):
        png = tmp_path / "frame.png"
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-ss", str(seconds), "-i", str(output), "-frames:v", "1", str(png)],
            check=True,
        )
        return Image.open(png).convert("RGB")

    def footage(seconds: float) -> str:
        red, green, blue = frame(seconds).getpixel((20, 40))
        return max((red, "red"), (green, "green"), (blue, "blue"))[1]

    def title(seconds: float) -> bool:
        panel = frame(seconds).crop((40, 80, 600, 360)).convert("L")
        low, high = panel.getextrema()
        return high - low > 60

    assert [footage(t) for t in (0.5, 1.25, 1.75)] == ["blue", "red", "green"]
    assert [title(t) for t in (0.5, 1.4)] == [False, True]
