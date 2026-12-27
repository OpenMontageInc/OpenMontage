"""Fractional video durations must produce nonempty, fitting audio windows."""
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from tools.analysis.audio_energy import AudioEnergy


def analyze(tmp_path, video_duration, loudness, audio_duration, *, timestamps=None):
    source = tmp_path / "audio.wav"
    source.touch()
    probe = SimpleNamespace(stdout=json.dumps({"format": {"duration": str(audio_duration)}}))
    if timestamps is None:
        timestamps = [i + 0.1 for i in range(len(loudness))]
    meter = SimpleNamespace(stderr="\n".join(
        f"t: {t} M: {value}" for t, value in zip(timestamps, loudness, strict=True)
    ))
    with patch("tools.analysis.audio_energy.shutil.which", return_value="ffmpeg"), patch("tools.analysis.audio_energy.subprocess.run", side_effect=[probe, meter]):
        return AudioEnergy().execute({"input_path": str(source), "video_duration_seconds": video_duration})


def test_profile_averages_non_silent_readings_and_keeps_empty_seconds(tmp_path):
    result = analyze(tmp_path, 1, [-50, -120, -10, -45, -120.7], 4,
                     timestamps=[0.1, 0.2, 0.999, 1.0, 3.5])
    assert result.success, result.error
    assert result.data["energy_profile"] == [
        {"time_seconds": 0, "loudness_lufs": -30.0, "active": True},
        {"time_seconds": 1, "loudness_lufs": -45.0, "active": False},
        {"time_seconds": 2, "loudness_lufs": -120.0, "active": False},
        {"time_seconds": 3, "loudness_lufs": -120.0, "active": False},
    ]


def test_silence_is_distinct_from_missing_meter_output(tmp_path):
    result = analyze(tmp_path, 1, [-120, -120.7], 2)
    assert result.success, result.error
    assert result.data["analysis"]["total_seconds"] == 2
    assert result.data["analysis"]["active_seconds"] == 0


def test_subsecond_video_uses_one_analysis_bucket(tmp_path):
    result = analyze(tmp_path, 0.5, [-30, -10, -20], 3)
    assert result.success, result.error
    assert result.data["recommended_offset_seconds"] == 1


def test_fractional_window_covers_the_full_video(tmp_path):
    result = analyze(tmp_path, 1.5, [-10, -50, -20, -20], 4)
    assert result.success, result.error
    assert result.data["recommended_offset_seconds"] == 2
    assert not result.data["needs_loop"]


def test_partial_final_bucket_cannot_force_unnecessary_loop(tmp_path):
    result = analyze(tmp_path, 0.5, [-30, -20, -10], 2.2)
    assert result.success, result.error
    assert result.data["recommended_offset_seconds"] == 1
    assert not result.data["needs_loop"]


@pytest.mark.parametrize("duration", [0, -1, float("nan"), float("inf")])
def test_invalid_duration_returns_tool_error(tmp_path, duration):
    result = analyze(tmp_path, duration, [-30, -20], 2)
    assert not result.success
    assert "duration" in result.error.lower()
