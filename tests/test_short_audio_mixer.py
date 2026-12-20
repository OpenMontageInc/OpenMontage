"""Tests for shared short_audio_mixer (voice + BGM + SFX ducking) and ShortAudioMixer tool."""

from __future__ import annotations

import json
import logging
import math
import struct
import subprocess
import wave
from pathlib import Path

import pytest

from tools.audio.short_audio_mixer import (
    ShortAudioMixer,
    mix_short_audio,
    select_bgm,
)
from tools.base_tool import ToolRuntime, ToolStatus
from tools.tool_registry import ToolRegistry


def _write_sine_wav(
    path: Path,
    seconds: float,
    freq: float = 440.0,
    sample_rate: int = 24000,
    channels: int = 1,
    amplitude: float = 0.5,
) -> None:
    """Generate a synthetic PCM-16 WAV file using Python's wave module."""
    path.parent.mkdir(parents=True, exist_ok=True)
    n_frames = int(round(seconds * sample_rate))
    max_int = int(32767 * amplitude)
    frames = bytearray()
    for i in range(n_frames):
        sample = int(max_int * math.sin(2.0 * math.pi * freq * i / sample_rate))
        packed = struct.pack("<h", sample)
        frames.extend(packed * channels)

    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(channels)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        wf.writeframes(bytes(frames))


def _probe(path: Path) -> dict:
    proc = subprocess.run(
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
    return json.loads(proc.stdout)


def test_mix_short_audio_voice_bgm_and_sfx_to_48k_stereo(tmp_path: Path) -> None:
    bgm = tmp_path / "bgm.wav"
    voice = tmp_path / "voice.wav"
    sfx_dir = tmp_path / "sfx" / "whoosh"
    sfx_dir.mkdir(parents=True)
    _write_sine_wav(bgm, seconds=3.0, freq=180.0, sample_rate=44100, channels=2, amplitude=0.6)
    _write_sine_wav(voice, seconds=3.5, freq=420.0, sample_rate=24000, channels=1, amplitude=0.7)
    _write_sine_wav(sfx_dir / "hit.wav", seconds=0.6, freq=880.0, sample_rate=44100, channels=1, amplitude=0.7)

    out = mix_short_audio(
        total_duration=4.5,
        output_path=tmp_path / "mixed_story.m4a",
        bgm_path=bgm,
        voice_path=voice,
        sfx_cues=[{"action": "whoosh", "start_sec": 1.0}],
        sfx_root=tmp_path / "sfx",
    )

    assert out.is_file()
    info = _probe(out)
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert int(audio["sample_rate"]) == 48000
    assert int(audio["channels"]) == 2
    assert abs(float(info["format"]["duration"]) - 4.5) <= 0.15


def test_mix_short_audio_voice_only_without_bgm(tmp_path: Path) -> None:
    voice = tmp_path / "voice_only.wav"
    _write_sine_wav(voice, seconds=2.5, freq=330.0, sample_rate=22050, channels=1)

    out = mix_short_audio(
        total_duration=3.0,
        output_path=tmp_path / "voice_only.m4a",
        bgm_path=None,
        voice_path=voice,
    )

    assert out.is_file()
    info = _probe(out)
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert int(audio["sample_rate"]) == 48000
    assert int(audio["channels"]) == 2
    assert abs(float(info["format"]["duration"]) - 3.0) <= 0.15


def test_mix_short_audio_bgm_only_delegates_without_sidechain(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bgm = tmp_path / "short_bgm.wav"
    _write_sine_wav(bgm, seconds=1.5, freq=220.0, sample_rate=44100, channels=2)

    ffmpeg_cmds: list[list[str]] = []
    real_run = subprocess.run

    def _spy_run(cmd, *args, **kwargs):
        if cmd and Path(cmd[0]).name.lower().startswith("ffmpeg"):
            ffmpeg_cmds.append(list(cmd))
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr("tools.audio.short_audio_mixer.subprocess.run", _spy_run)

    out = mix_short_audio(
        total_duration=4.0,
        output_path=tmp_path / "bgm_only.m4a",
        bgm_path=bgm,
    )

    assert out.is_file()
    assert len(ffmpeg_cmds) == 1
    filter_idx = ffmpeg_cmds[0].index("-filter_complex") + 1
    assert "sidechaincompress" not in ffmpeg_cmds[0][filter_idx]

    info = _probe(out)
    audio = next(s for s in info["streams"] if s["codec_type"] == "audio")
    assert int(audio["sample_rate"]) == 48000
    assert int(audio["channels"]) == 2
    assert abs(float(info["format"]["duration"]) - 4.0) <= 0.15


def test_mix_short_audio_uses_voice_ducking_and_default_gains(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bgm = tmp_path / "bgm.wav"
    voice = tmp_path / "voice.wav"
    sfx_dir = tmp_path / "sfx"
    sfx_dir.mkdir()
    _write_sine_wav(bgm, seconds=3.0, freq=200.0)
    _write_sine_wav(voice, seconds=3.0, freq=440.0)
    _write_sine_wav(sfx_dir / "pop.wav", seconds=0.4, freq=900.0)

    ffmpeg_cmds: list[list[str]] = []
    real_run = subprocess.run

    def _spy_run(cmd, *args, **kwargs):
        if cmd and Path(cmd[0]).name.lower().startswith("ffmpeg"):
            ffmpeg_cmds.append(list(cmd))
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr("tools.audio.short_audio_mixer.subprocess.run", _spy_run)

    out = mix_short_audio(
        total_duration=3.0,
        output_path=tmp_path / "ducked.m4a",
        bgm_path=bgm,
        voice_path=voice,
        sfx_cues=[{"action": "pop", "start_sec": 0.5}],
        sfx_root=sfx_dir,
    )

    assert out.is_file()
    assert len(ffmpeg_cmds) == 1
    fc = ffmpeg_cmds[0][ffmpeg_cmds[0].index("-filter_complex") + 1]
    assert "sidechaincompress=" in fc
    assert "volume=-12.00dB" in fc or "volume=-12dB" in fc
    assert "volume=-6.00dB" in fc or "volume=-6dB" in fc


def test_mix_short_audio_validates_inputs_and_missing_sfx(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with pytest.raises(ValueError, match="total_duration"):
        mix_short_audio(total_duration=0.0, output_path=tmp_path / "bad.m4a")

    with pytest.raises(ValueError, match="audio source"):
        mix_short_audio(total_duration=2.0, output_path=tmp_path / "empty.m4a")

    with pytest.raises(FileNotFoundError):
        mix_short_audio(
            total_duration=2.0,
            output_path=tmp_path / "missing_voice.m4a",
            voice_path=tmp_path / "nope.wav",
        )

    voice = tmp_path / "voice.wav"
    _write_sine_wav(voice, seconds=2.0)
    with caplog.at_level(logging.WARNING):
        out = mix_short_audio(
            total_duration=2.0,
            output_path=tmp_path / "skip_sfx.m4a",
            voice_path=voice,
            sfx_cues=[{"action": "missing_boom", "start_sec": 0.5}],
            sfx_root=tmp_path / "sfx",
            strict_sfx=False,
        )
    assert out.is_file()
    assert "missing_boom" in caplog.text

    with pytest.raises(FileNotFoundError, match="missing_boom"):
        mix_short_audio(
            total_duration=2.0,
            output_path=tmp_path / "strict_sfx.m4a",
            voice_path=voice,
            sfx_cues=[{"action": "missing_boom", "start_sec": 0.5}],
            sfx_root=tmp_path / "sfx",
            strict_sfx=True,
        )


def test_short_audio_mixer_registered_in_tool_registry(tmp_path: Path) -> None:
    reg = ToolRegistry()
    reg.discover()

    mixer = reg.get("short_audio_mixer")
    assert isinstance(mixer, ShortAudioMixer)
    assert mixer.name == "short_audio_mixer"
    assert mixer.capability == "audio_processing"
    assert mixer.provider == "ffmpeg"
    assert mixer.runtime == ToolRuntime.LOCAL
    assert mixer.agent_skills == ["ffmpeg", "video-toolkit"]
    assert mixer.get_status() == ToolStatus.AVAILABLE
    assert mixer in reg.get_by_capability("audio_processing")

    bgm_root = tmp_path / "bgm"
    (bgm_root / "tense").mkdir(parents=True)
    bgm_file = bgm_root / "tense" / "pulse.wav"
    _write_sine_wav(bgm_file, seconds=2.0, freq=150.0)
    assert select_bgm("tense", bgm_root) == bgm_file

    voice_file = tmp_path / "narration.wav"
    _write_sine_wav(voice_file, seconds=2.5, freq=400.0)

    res = mixer.execute(
        {
            "total_duration": 3.0,
            "mood": "tense",
            "bgm_root": str(bgm_root),
            "voice_path": str(voice_file),
            "output_path": str(tmp_path / "final_audio.m4a"),
        }
    )
    assert res.success is True
    assert res.artifacts == [str(tmp_path / "final_audio.m4a")]
    assert res.data["bgm_path"] == str(bgm_file)
    assert res.data["voice_path"] == str(voice_file)
    assert res.data["total_duration"] == 3.0
