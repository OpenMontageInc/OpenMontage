"""A presenter edit (renderer_family "presenter") renders through video_compose.

TalkingHead plays footage it is handed, not `cuts`. video_compose used to pass it the edit as is,
so it looked for a video with an empty name and every presenter render failed.
"""
from __future__ import annotations

import json
import re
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


def test_an_asset_overlay_is_an_error_that_names_it(remotion_call, tmp_path) -> None:
    logo = {"asset_id": "logo", "start_seconds": 0, "end_seconds": 1, "position": {"x": 0, "y": 0}}
    edit = _edit([_cut("a", 0, 2)], overlays=[logo])
    validate_artifact("edit_decisions", edit)
    result = VideoCompose()._remotion_render({"edit_decisions": edit, "output_path": str(tmp_path / "out.mp4")})

    assert not result.success and "logo" in result.error
    assert not remotion_call


def test_the_overlays_the_error_and_the_guides_name_validate() -> None:
    """They send cards to edit_decisions.overlays, so the edit checkpoint must accept those types."""
    with pytest.raises(ValueError) as error:
        VideoCompose._cuts_to_talking_head_clips([_cut("card", 0, 2, type="text_card")])
    skills = Path(__file__).resolve().parents[2] / "skills" / "pipelines"
    named = set(re.findall(r"section_title|stat_reveal|hero_title|text_card|stat_card", str(error.value).split("overlays")[1]))

    assert named == {"section_title", "stat_reveal", "hero_title"}
    for type_ in named:
        overlay = {"type": type_, "text": "Hi", "in_seconds": 1, "out_seconds": 2}
        validate_artifact("edit_decisions", _edit([_cut("a", 0, 2)], overlays=[overlay]))
        for pipeline in ("talking-head", "avatar-spokesperson"):
            assert f"`{type_}`" in (skills / pipeline / "edit-director.md").read_text(encoding="utf-8")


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


@pytest.mark.parametrize("profile, probes", [("tiktok", 0), (None, 1)])
def test_the_footage_is_probed_only_when_its_size_is_used(remotion_call, monkeypatch, tmp_path, profile, probes) -> None:
    calls: list = []
    stubbed = VideoCompose.run_command

    def run(self, command, **kwargs):
        if command[0] != "ffprobe":
            return stubbed(self, command, **kwargs)
        calls.append(kwargs.get("timeout"))
        raise subprocess.TimeoutExpired(command, kwargs.get("timeout") or 0)

    monkeypatch.setattr(VideoCompose, "run_command", run)
    result = VideoCompose()._remotion_render({
        "edit_decisions": _edit([_cut("a", 0, 3, "https://example.com/host.mp4")]),
        "output_path": str(tmp_path / "out.mp4"), "profile": profile,
    })

    assert result.success, result.error  # an unreadable size falls back to the composition's own
    assert len(calls) == probes and all(calls), "every probe needs a time limit"


@pytest.mark.parametrize("cuts", [
    [_cut(str(i), i, i + 1) for i in range(120)],
    [_cut("one take", 0, 120)],
    [_cut("double speed", 0, 240, speed=2)],
], ids=["many cuts", "one long cut", "speed"])
def test_the_time_limit_grows_with_the_length(remotion_call, tmp_path, cuts) -> None:
    result = VideoCompose()._remotion_render({"edit_decisions": _edit(cuts), "output_path": str(tmp_path / "out.mp4")})

    assert result.success, result.error
    assert remotion_call["timeout"] == 120 * 15


@pytest.mark.parametrize("extra, warned", [
    ({"subtitles": {"enabled": True, "source": "subs.srt"}}, True),
    ({"subtitles": {"enabled": False, "source": "subs.srt"}}, False),
    ({"subtitles": {"enabled": True}, "captions": [{"word": "Hi", "startMs": 0, "endMs": 500}]}, False),
    ({}, False),
], ids=["enabled", "disabled", "word captions are drawn", "none"])
def test_subtitles_it_does_not_draw_are_a_warning(remotion_call, tmp_path, extra, warned) -> None:
    result = VideoCompose()._remotion_render({
        "edit_decisions": _edit([_cut("a", 0, 3)], **extra), "output_path": str(tmp_path / "out.mp4"),
    })

    assert result.success, result.error
    assert any("burn_subtitles" in warning for warning in result.data["warnings"]) == warned


def test_props_that_already_name_the_video_are_left_alone(remotion_call, tmp_path) -> None:
    data = {"renderer_family": "presenter", "videoSrc": "talking-head/host.mp4", "captions": []}
    result = VideoCompose()._remotion_render({"composition_data": data, "output_path": str(tmp_path / "out.mp4")})

    assert result.success, result.error
    assert remotion_call["props"]["videoSrc"] == "talking-head/host.mp4" and "clips" not in remotion_call["props"]


def test_a_presenter_edit_renders(tmp_path) -> None:
    """Real render: the footage's last second, then its first two at double speed, under a title that ends 1 s later."""
    if not (shutil.which("npx") and (COMPOSER / "node_modules").exists()):
        pytest.skip("Remotion is not installed")
    Image = pytest.importorskip("PIL.Image")
    _footage(tmp_path / "host.mp4")
    edit = _edit(
        [_cut("end", 2, 3, "host"), _cut("start", 0, 2, "host", speed=2)],
        overlays=[{"type": "section_title", "text": "TITLE", "in_seconds": 1, "out_seconds": 3, "position": "upper_third"}],
        subtitles={"enabled": True, "source": str(tmp_path / "subs.srt")},
    )
    (tmp_path / "subs.srt").write_text("1\n00:00:00,000 --> 00:00:01,000\nHi\n")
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
    assert (video["width"], video["height"], video["nb_frames"]) == (640, 360, "90")
    review = result.data["final_review"]
    assert not review["checks"]["subtitle_check"]["subtitles_present"]
    assert result.data["warnings"][0] in review["issues_found"]

    def volume(start: float, end: float) -> float:
        log = subprocess.run(
            ["ffmpeg", "-hide_banner", "-i", str(output), "-af", f"atrim={start}:{end},volumedetect", "-f", "null", "-"],
            check=True, capture_output=True, text=True,
        ).stderr
        return float(log.split("mean_volume:")[1].split("dB")[0])

    assert volume(0, 1.9) > -40, "the presenter's voice is missing"
    assert volume(2.1, 2.9) < -60, "the held frame has sound"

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
        low, high = frame(seconds).crop((10, 10, 630, 350)).convert("L").getextrema()
        return high - low > 60

    assert [footage(t) for t in (0.5, 1.25, 1.75, 2.1, 2.9)] == ["blue", "red", "green", "green", "green"]
    assert [title(t) for t in (0.5, 1.4, 2.5)] == [False, True, True]
