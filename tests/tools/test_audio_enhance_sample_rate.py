"""Preset enhancement must not leave loudnorm's 192 kHz output in the file."""

import shutil
import subprocess

import pytest

from tools.audio.audio_enhance import PRESETS, AudioEnhance

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="FFmpeg required")


@pytest.fixture
def voice(tmp_path):
    path = tmp_path / "voice.wav"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
         "sine=frequency=440:sample_rate=48000:duration=0.4", "-c:a", "pcm_s16le", str(path)],
        capture_output=True, check=True, timeout=15,
    )
    return str(path)


def _enhanced_sample_rate(**inputs):
    result = AudioEnhance().execute(inputs)
    assert result.success, result.error
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate",
         "-of", "csv=p=0", result.data["output"]],
        capture_output=True, text=True, check=True, timeout=10,
    )
    return int(probe.stdout)


@pytest.mark.parametrize("preset", PRESETS)
def test_presets_write_48_khz(voice, preset):
    assert _enhanced_sample_rate(input_path=voice, audio_codec="pcm_s16le", preset=preset) == 48000


def test_default_aac_output_is_48_khz(voice):
    assert _enhanced_sample_rate(input_path=voice) == 48000


def test_custom_filter_controls_its_own_sample_rate(voice):
    assert _enhanced_sample_rate(
        input_path=voice, audio_codec="pcm_s16le", custom_af="aresample=44100"
    ) == 44100
