"""Tests for cooking timeline normalizer and two-branch cooking audio mixer."""

from __future__ import annotations

import json
import logging
import subprocess
from pathlib import Path

import pytest

from tools.audio.cooking_audio_mixer import (
    CookingAudioMixer,
    mix_cooking_audio,
    select_bgm,
)
from tools.base_tool import ToolStatus
from tools.tool_registry import ToolRegistry
from tools.video.cooking_editor import CookingEditor, prepare_cooking_timeline


def _make_tone(path: Path, seconds: float, freq: int = 440) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"sine=frequency={freq}:duration={seconds}",
            "-ar",
            "44100",
            "-ac",
            "1",
            str(path),
        ],
        check=True,
        capture_output=True,
    )


def _make_clip(
    path: Path,
    seconds: float,
    width: int = 720,
    height: int = 1280,
    fps: int = 24,
    with_audio: bool = True,
) -> None:
    cmd = [
        "ffmpeg",
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"color=c=orange:s={width}x{height}:r={fps}:d={seconds}",
    ]
    if with_audio:
        cmd.extend(
            [
                "-f",
                "lavfi",
                "-i",
                f"sine=frequency=520:duration={seconds}",
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-shortest",
                str(path),
            ]
        )
    else:
        cmd.extend(
            [
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                str(path),
            ]
        )
    subprocess.run(cmd, check=True, capture_output=True)


def _probe(path: Path) -> dict:
    res = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_format",
            "-show_streams",
            "-of",
            "json",
            str(path),
        ],
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(res.stdout)


def test_select_bgm_picks_file_matching_mood(tmp_path):
    (tmp_path / "chill").mkdir()
    track = tmp_path / "chill" / "lofi.mp3"
    track.write_bytes(b"fake")
    assert select_bgm("chill", tmp_path) == track


def test_select_bgm_raises_when_missing_mood_or_empty(tmp_path):
    with pytest.raises(FileNotFoundError):
        select_bgm("missing-mood", tmp_path)


def test_mix_cooking_audio_loops_short_bgm_branch_without_sidechain(tmp_path):
    bgm = tmp_path / "short_bgm.wav"
    _make_tone(bgm, 2.0)
    out = mix_cooking_audio(
        total_duration=5.0,
        bgm_path=bgm,
        sfx_cues=[],
        sfx_root=tmp_path / "sfx",
        output_path=tmp_path / "mixed.m4a",
    )
    info = _probe(out)
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert abs(float(info["format"]["duration"]) - 5.0) <= 0.15
    assert int(audio["sample_rate"]) == 48000
    assert int(audio["channels"]) == 2


def test_mix_cooking_audio_with_sfx_and_keep_clip_audio(tmp_path):
    bgm = tmp_path / "bgm.wav"
    base = tmp_path / "base.wav"
    _make_tone(bgm, 4.0, freq=220)
    _make_tone(base, 4.0, freq=660)
    sfx_dir = tmp_path / "sfx" / "sizzle"
    sfx_dir.mkdir(parents=True)
    _make_tone(sfx_dir / "pan.wav", 1.0, freq=880)

    out = mix_cooking_audio(
        total_duration=4.0,
        bgm_path=bgm,
        sfx_cues=[{"action": "sizzle", "start_sec": 1.0, "gain_db": 0.0}],
        sfx_root=tmp_path / "sfx",
        output_path=tmp_path / "mixed.m4a",
        base_audio_path=base,
        keep_clip_audio=True,
    )
    info = _probe(out)
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert abs(float(info["format"]["duration"]) - 4.0) <= 0.15
    assert int(audio["sample_rate"]) == 48000
    assert int(audio["channels"]) == 2


def test_mix_cooking_audio_missing_sfx_action_warns_or_raises(tmp_path, caplog):
    bgm = tmp_path / "bgm.wav"
    _make_tone(bgm, 3.0)
    with caplog.at_level(logging.WARNING):
        out = mix_cooking_audio(
            total_duration=3.0,
            bgm_path=bgm,
            sfx_cues=[{"action": "nonexistent_action", "start_sec": 0.5, "gain_db": 0.0}],
            sfx_root=tmp_path / "sfx",
            output_path=tmp_path / "mixed.m4a",
            strict_sfx=False,
        )
    assert out.exists() and "nonexistent_action" in caplog.text

    with pytest.raises(FileNotFoundError, match="nonexistent_action"):
        mix_cooking_audio(
            total_duration=3.0,
            bgm_path=bgm,
            sfx_cues=[{"action": "nonexistent_action", "start_sec": 0.5, "gain_db": 0.0}],
            sfx_root=tmp_path / "sfx",
            output_path=tmp_path / "mixed_strict.m4a",
            strict_sfx=True,
        )


def test_cooking_editor_normalizes_720p_24fps_to_1080x1920_30fps_and_per_clip_audio(tmp_path):
    c1, c2 = tmp_path / "c1.mp4", tmp_path / "c2.mp4"
    _make_clip(c1, seconds=3.0, width=720, height=1280, fps=24)
    _make_clip(c2, seconds=3.0, width=720, height=1280, fps=24)

    res = prepare_cooking_timeline(
        clips=[
            {"path": c1, "duration_sec": 2.0, "keep_clip_audio": True},
            {"path": c2, "duration_sec": 2.0, "keep_clip_audio": False},
        ],
        output_video_path=tmp_path / "edited.mp4",
        output_base_audio_path=tmp_path / "base_audio.wav",
        target_fps=30,
    )
    v_info = _probe(res["video_path"])
    v_stream = next(s for s in v_info["streams"] if s["codec_type"] == "video")
    assert int(v_stream["width"]) == 1080 and int(v_stream["height"]) == 1920
    assert v_stream["r_frame_rate"] == "30/1"
    assert abs(float(v_info["format"]["duration"]) - 4.0) <= 0.15
    assert not any(s["codec_type"] == "audio" for s in v_info["streams"])

    assert res["base_audio_path"] is not None and res["base_audio_path"].exists()
    a_info = _probe(res["base_audio_path"])
    a_stream = next(s for s in a_info["streams"] if s["codec_type"] == "audio")
    assert int(a_stream["sample_rate"]) == 48000 and int(a_stream["channels"]) == 2
    assert abs(float(a_info["format"]["duration"]) - 4.0) <= 0.15


def test_cooking_editor_all_false_audio_returns_none_and_handles_silent_clip(tmp_path):
    c1 = tmp_path / "silent.mp4"
    _make_clip(c1, seconds=2.0, width=720, height=1280, fps=24, with_audio=False)

    res_no_audio = prepare_cooking_timeline(
        clips=[{"path": c1, "duration_sec": 1.5, "keep_clip_audio": False}],
        output_video_path=tmp_path / "edited_no_audio.mp4",
        output_base_audio_path=tmp_path / "should_not_exist.wav",
        target_fps=30,
    )
    assert res_no_audio["base_audio_path"] is None
    assert not (tmp_path / "should_not_exist.wav").exists()

    res_silent_keep = prepare_cooking_timeline(
        clips=[{"path": c1, "duration_sec": 1.5, "keep_clip_audio": True}],
        output_video_path=tmp_path / "edited_silent_keep.mp4",
        output_base_audio_path=tmp_path / "silent_keep.wav",
        target_fps=30,
    )
    assert res_silent_keep["base_audio_path"] is not None
    a_info = _probe(res_silent_keep["base_audio_path"])
    assert abs(float(a_info["format"]["duration"]) - 1.5) <= 0.15


def test_cooking_editor_validates_clip_duration(tmp_path):
    c1 = tmp_path / "c1.mp4"
    _make_clip(c1, seconds=1.0)

    with pytest.raises(ValueError, match="duration_sec"):
        prepare_cooking_timeline(
            clips=[{"path": c1, "duration_sec": 10.5, "keep_clip_audio": False}],
            output_video_path=tmp_path / "bad.mp4",
        )

    with pytest.raises(ValueError, match="duration_sec"):
        prepare_cooking_timeline(
            clips=[{"path": c1, "duration_sec": 0.0, "keep_clip_audio": False}],
            output_video_path=tmp_path / "bad2.mp4",
        )


def test_cooking_editor_rejects_clip_shorter_than_requested_duration(tmp_path):
    c1 = tmp_path / "short.mp4"
    _make_clip(c1, seconds=1.0)

    with pytest.raises(ValueError, match=r"short\.mp4.*1\.0.*2\.5"):
        prepare_cooking_timeline(
            clips=[{"path": c1, "duration_sec": 2.5, "keep_clip_audio": False}],
            output_video_path=tmp_path / "drift.mp4",
        )


def test_cooking_tools_surface_called_process_error_stderr(tmp_path, monkeypatch):
    c1 = tmp_path / "c1.mp4"
    c1.write_bytes(b"fake")
    bgm = tmp_path / "bgm.wav"
    bgm.write_bytes(b"fake")

    def _boom_editor(*args, **kwargs):
        raise subprocess.CalledProcessError(
            1, ["ffmpeg"], stderr="ffmpeg editor diagnostic stderr"
        )

    monkeypatch.setattr(
        "tools.video.cooking_editor.prepare_cooking_timeline", _boom_editor
    )
    ed_res = CookingEditor().execute(
        {
            "clips": [{"path": str(c1), "duration_sec": 1.0}],
            "output_video_path": str(tmp_path / "out.mp4"),
        }
    )
    assert ed_res.success is False
    assert ed_res.error and "ffmpeg editor diagnostic stderr" in ed_res.error

    def _boom_mixer(*args, **kwargs):
        raise subprocess.CalledProcessError(
            1, ["ffmpeg"], stderr="ffmpeg mixer diagnostic stderr"
        )

    monkeypatch.setattr(
        "tools.audio.cooking_audio_mixer.mix_cooking_audio", _boom_mixer
    )
    mix_res = CookingAudioMixer().execute(
        {
            "total_duration": 2.0,
            "bgm_path": str(bgm),
            "output_path": str(tmp_path / "out.m4a"),
        }
    )
    assert mix_res.success is False
    assert mix_res.error and "ffmpeg mixer diagnostic stderr" in mix_res.error


def test_tool_registry_discovers_cooking_tools_without_affecting_originals(tmp_path):
    reg = ToolRegistry()
    reg.discover()

    editor = reg.get("cooking_editor")
    mixer = reg.get("cooking_audio_mixer")
    orig_mixer = reg.get("audio_mixer")
    orig_stitch = reg.get("video_stitch")

    assert isinstance(editor, CookingEditor)
    assert isinstance(mixer, CookingAudioMixer)
    assert editor.capability == "video_post"
    assert mixer.capability == "audio_processing"
    assert editor.get_status() == ToolStatus.AVAILABLE
    assert mixer.get_status() == ToolStatus.AVAILABLE
    assert orig_mixer is not None and orig_mixer is not mixer
    assert orig_stitch is not None and orig_stitch is not editor

    c1 = tmp_path / "c1.mp4"
    _make_clip(c1, seconds=2.0)
    bgm = tmp_path / "bgm.wav"
    _make_tone(bgm, 2.0)

    ed_res = editor.execute(
        {
            "clips": [{"path": str(c1), "duration_sec": 1.5, "keep_clip_audio": True}],
            "output_video_path": str(tmp_path / "tl.mp4"),
            "output_base_audio_path": str(tmp_path / "base.wav"),
        }
    )
    assert ed_res.success is True
    assert str(tmp_path / "tl.mp4") in ed_res.artifacts
    assert str(tmp_path / "base.wav") in ed_res.artifacts

    mix_res = mixer.execute(
        {
            "total_duration": ed_res.data["total_duration"],
            "bgm_path": str(bgm),
            "sfx_cues": [],
            "sfx_root": str(tmp_path / "sfx"),
            "output_path": str(tmp_path / "out.m4a"),
            "base_audio_path": ed_res.data["base_audio_path"],
            "keep_clip_audio": True,
        }
    )
    assert mix_res.success is True
    assert mix_res.artifacts == [str(tmp_path / "out.m4a")]


@pytest.mark.parametrize(
    ("probe_payload", "match"),
    [
        (
            {
                "streams": [{"codec_type": "audio", "sample_rate": "48000", "channels": 2}],
                "format": {"duration": "1.0"},
            },
            "duration mismatch",
        ),
        (
            {
                "streams": [{"codec_type": "audio", "sample_rate": "44100", "channels": 2}],
                "format": {"duration": "3.0"},
            },
            "48000Hz/2ch",
        ),
        (
            {
                "streams": [{"codec_type": "audio", "sample_rate": "48000", "channels": 1}],
                "format": {"duration": "3.0"},
            },
            "48000Hz/2ch",
        ),
        (
            {"streams": [], "format": {"duration": "3.0"}},
            "no audio stream",
        ),
    ],
)
def test_mix_cooking_audio_raises_runtime_error_on_post_mix_probe_mismatch(
    tmp_path, monkeypatch, probe_payload, match
):
    bgm = tmp_path / "bgm.wav"
    _make_tone(bgm, 2.0)

    real_run = subprocess.run

    def _fake_run(cmd, *args, **kwargs):
        if cmd and Path(cmd[0]).name.lower().startswith("ffprobe"):
            return subprocess.CompletedProcess(
                args=cmd, returncode=0, stdout=json.dumps(probe_payload), stderr=""
            )
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr("tools.audio.cooking_audio_mixer.subprocess.run", _fake_run)

    with pytest.raises(RuntimeError, match=match):
        mix_cooking_audio(
            total_duration=3.0,
            bgm_path=bgm,
            sfx_cues=[],
            sfx_root=tmp_path / "sfx",
            output_path=tmp_path / "mixed_bad.m4a",
        )

