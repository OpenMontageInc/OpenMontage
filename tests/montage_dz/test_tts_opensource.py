"""Keyless open-source speech: engine selection, synthesis, graceful failure."""

from __future__ import annotations

import wave
from pathlib import Path

import pytest

from montage_dz import tts_opensource as tts

DARJA = "علاش تستنى؟ بلوتوث يربط زوج هواتف، وبطارية تدوم اثناش ساعة."

needs_espeak = pytest.mark.skipif(
    not tts.espeak_available(), reason="espeakng-loader not installed"
)


def test_engine_list_is_documented():
    assert set(tts.ENGINES) == {"auto", "espeak", "piper"}


def test_unknown_engine_is_rejected():
    with pytest.raises(tts.TTSError, match="unknown voice engine"):
        tts.resolve_engine("nope")


@needs_espeak
def test_arabic_voice_is_listed():
    voices = tts.espeak_voices()
    assert any("Arabic" in v for v in voices), voices


@needs_espeak
def test_synthesis_produces_audio_and_word_timings(tmp_path):
    out = tmp_path / "line.wav"
    result = tts.synthesize(DARJA, out, engine="espeak", target_seconds=6.0)
    assert Path(result.path).exists()
    assert result.engine == "espeak"
    assert result.seconds > 1.0
    with wave.open(str(out), "rb") as handle:
        assert handle.getnchannels() == 1
        assert handle.getframerate() == tts.SAMPLE_RATE
        assert handle.getnframes() > 0
    # Words are timed, ordered and cover the whole utterance.
    assert len(result.words) == len(DARJA.split())
    starts = [w["start"] for w in result.words]
    assert starts == sorted(starts)
    assert result.words[-1]["end"] <= result.seconds + 0.05


@needs_espeak
def test_rate_follows_the_requested_beat_length(tmp_path):
    short = tts.synthesize(DARJA, tmp_path / "short.wav", target_seconds=4.0)
    long = tts.synthesize(DARJA, tmp_path / "long.wav", target_seconds=9.0)
    # A shorter beat must be spoken faster, not just truncated.
    assert short.seconds < long.seconds


@needs_espeak
def test_auto_engine_never_needs_an_api_key(monkeypatch, tmp_path):
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    monkeypatch.setenv("MONTAGE_DZ_VOICE_ENGINE", "auto")
    assert tts.resolve_engine() in {"espeak", "piper"}
    result = tts.synthesize(DARJA, tmp_path / "auto.wav", target_seconds=5.0)
    assert Path(result.path).stat().st_size > 1000


def test_missing_piper_model_fails_with_actionable_message(monkeypatch):
    monkeypatch.setenv("MONTAGE_DZ_PIPER_MODEL", "/nonexistent/model.onnx")
    with pytest.raises(tts.TTSError, match="No Piper model found"):
        tts.synthesize_piper("مرحبا", "/tmp/should_not_exist.wav")


def test_narration_is_not_blocked_by_a_missing_profile(monkeypatch, tmp_path):
    """The studio must voice a plan with zero API keys and zero voice profile."""
    from montage_dz import voice

    monkeypatch.setattr(voice, "load_profile", lambda *a, **k: None)
    monkeypatch.delenv("ELEVENLABS_API_KEY", raising=False)
    plan = {
        "variant_id": "unit-test",
        "actual_seconds": 8.0,
        "beats": [
            {"index": 0, "line": "علاش تستنى؟", "seconds": 4.0, "start": 0.0},
            {"index": 1, "line": "التوصيل لكل الولايات.", "seconds": 4.0, "start": 4.0},
        ],
    }
    result = voice.narrate(plan, output_path=tmp_path / "voice.wav")
    if not tts.espeak_available():
        assert result.ok is False and result.status == "blocked_no_profile"
        return
    assert result.ok, result.error
    assert result.voice_id.startswith("opensource:")
    assert Path(result.audio_path).exists()
    assert result.duration > 6.0
