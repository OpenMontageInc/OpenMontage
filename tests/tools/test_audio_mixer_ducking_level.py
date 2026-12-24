"""full_mix ducking: the music level and the mix length, measured in real mixes.

The sidechain compressor made the ducking depth follow the level of the voice
instead of ``music_volume_during_speech``, scaled the music by that parameter
where nobody speaks too, and could end the mix with the speech.

Speech is a 1 kHz tone and music a 200 Hz tone, so the music can be measured
under the speech with a single-frequency DFT.
"""

import math
import shutil
import subprocess
import wave

import numpy as np
import pytest

from tools.audio.audio_mixer import AudioMixer

pytestmark = pytest.mark.skipif(
    shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
    reason="ffmpeg and ffprobe are required",
)

SPEECH_HZ, MUSIC_HZ, SFX_HZ = 1000, 200, 4000
MUSIC_AMPLITUDE = 0.1


def _write(path, samples, rate=48000):
    with wave.open(str(path), "wb") as handle:
        handle.setnchannels(1)
        handle.setsampwidth(2)
        handle.setframerate(rate)
        handle.writeframes((samples * 32767).astype("<i2").tobytes())
    return str(path)


def _tone(path, frequency, duration, amplitude=MUSIC_AMPLITUDE, rate=48000):
    t = np.arange(int(duration * rate)) / rate
    return _write(path, amplitude * np.sin(2 * np.pi * frequency * t), rate)


def _mix(tmp_path, tracks, ducking=None, **extra):
    """Run full_mix and return its samples and rate. FFmpeg gets 60 s at most."""
    mixer = AudioMixer()
    run_command = mixer.run_command
    mixer.run_command = lambda cmd, **kwargs: run_command(cmd, **{**kwargs, "timeout": 60})
    output = tmp_path / "mix.wav"
    result = mixer.execute({
        "operation": "full_mix",
        "tracks": tracks,
        "ducking": {"enabled": True} if ducking is None else ducking,
        "normalize": False,
        "output_path": str(output),
        **extra,
    })
    assert result.success, result.error
    with wave.open(str(output), "rb") as handle:
        rate, channels = handle.getframerate(), handle.getnchannels()
        samples = np.frombuffer(handle.readframes(handle.getnframes()), "<i2")
    return samples.reshape(-1, channels).mean(axis=1) / 32768, rate


def _music_db(mix, start, end):
    """Gain of the music in [start, end), in dB relative to its source file."""
    samples, rate = mix
    window = samples[int(start * rate):int(end * rate)]
    assert len(window), f"the mix ends before {start} s"
    n = np.arange(len(window))
    amplitude = 2 * abs(np.mean(window * np.exp(-2j * np.pi * MUSIC_HZ * n / rate)))
    return 20 * math.log10(max(amplitude, 1e-6) / MUSIC_AMPLITUDE)


def _seconds(mix):
    return len(mix[0]) / mix[1]


def _speech_at_3s(tmp_path, **track):
    path = _tone(tmp_path / "speech.wav", SPEECH_HZ, 2, 0.25)
    return {"path": path, "role": "speech", "start_seconds": 3, **track}


@pytest.fixture
def music(tmp_path):
    return {"path": _tone(tmp_path / "music.wav", MUSIC_HZ, 10), "role": "music"}


def test_music_lasts_after_the_speech_without_target_duration(tmp_path):
    speech = _tone(tmp_path / "speech.wav", SPEECH_HZ, 2)
    tracks = [
        {"path": speech, "role": "speech"},
        {"path": speech, "role": "speech", "start_seconds": 1},
        {"path": _tone(tmp_path / "music.wav", MUSIC_HZ, 6), "role": "music"},
        {"path": _tone(tmp_path / "sfx.wav", SFX_HZ, 1), "role": "sfx"},
    ]
    for _ in range(5):
        mix = _mix(tmp_path, tracks)
        assert _seconds(mix) == pytest.approx(6, abs=0.05)
        assert _music_db(mix, 4, 5.5) == pytest.approx(0, abs=0.3)


@pytest.mark.parametrize("voice", [0.01, 0.1, 0.9])
@pytest.mark.parametrize("level", [0.15, 0.5, 1])
def test_music_level_is_the_requested_one_for_any_voice_level(tmp_path, music, voice, level):
    speech = _speech_at_3s(tmp_path)
    speech["path"] = _tone(tmp_path / "voice.wav", SPEECH_HZ, 2, voice)
    mix = _mix(tmp_path, [speech, music], {"music_volume_during_speech": level}, target_duration=10)
    assert _music_db(mix, 3.1, 4.9) == pytest.approx(20 * math.log10(level), abs=0.3)
    assert _music_db(mix, 1, 2.5) == pytest.approx(0, abs=0.3)
    assert _music_db(mix, 6, 9) == pytest.approx(0, abs=0.3)


def test_level_zero_mutes_the_music_only_under_speech(tmp_path, music):
    mix = _mix(tmp_path, [_speech_at_3s(tmp_path), music], {"music_volume_during_speech": 0})
    assert _music_db(mix, 3.1, 4.9) < -60
    assert _music_db(mix, 6, 9) == pytest.approx(0, abs=0.3)


@pytest.mark.parametrize("rate", [8000, 48000])
def test_ramps_last_attack_and_release(tmp_path, rate):
    music = {"path": _tone(tmp_path / "music.wav", MUSIC_HZ, 10, rate=rate), "role": "music"}
    ducking = {"music_volume_during_speech": 0, "attack_ms": 400, "release_ms": 800}
    mix = _mix(tmp_path, [_speech_at_3s(tmp_path), music], ducking)

    def gain(at):
        return 10 ** (_music_db(mix, at - 0.01, at + 0.01) / 20)

    # Half-way through each ramp the music is at half its level.
    assert gain(2.55) == pytest.approx(1, abs=0.05)
    assert gain(2.8) == pytest.approx(0.5, abs=0.1)
    assert gain(3.05) < 0.05 and gain(4.95) < 0.05
    assert gain(5.4) == pytest.approx(0.5, abs=0.1)
    assert gain(5.85) == pytest.approx(1, abs=0.05)


def test_zero_attack_and_release(tmp_path, music):
    mix = _mix(tmp_path, [_speech_at_3s(tmp_path), music], {"attack_ms": 0, "release_ms": 0})
    assert _music_db(mix, 2.7, 2.95) == pytest.approx(0, abs=0.3)
    assert _music_db(mix, 3.05, 4.95) == pytest.approx(-16.5, abs=0.3)
    assert _music_db(mix, 5.05, 5.3) == pytest.approx(0, abs=0.3)


def test_overlapping_speech_is_ducked_once(tmp_path, music):
    speech = _speech_at_3s(tmp_path)
    mix = _mix(tmp_path, [speech, {**speech, "start_seconds": 4}, music])
    assert _music_db(mix, 3.1, 5.9) == pytest.approx(-16.5, abs=0.3)


@pytest.mark.parametrize("noise_db", [-60, -50, -36])
def test_pauses_and_background_noise_are_not_speech(tmp_path, music, noise_db):
    rate = 48000
    t = np.arange(8 * rate) / rate
    speaking = ((t >= 1) & (t < 2)) | ((t >= 2.1) & (t < 3))
    noise = np.random.default_rng(1).standard_normal(len(t)) * 10 ** (noise_db / 20)
    samples = 0.5 * np.sin(2 * np.pi * SPEECH_HZ * t) * speaking + noise
    speech = {"path": _write(tmp_path / "noisy.wav", samples), "role": "speech"}
    mix = _mix(tmp_path, [speech, music], {"attack_ms": 20, "release_ms": 20})
    # The 0.1 s pause between words does not let the music pump.
    assert _music_db(mix, 1.1, 2.9) == pytest.approx(-16.5, abs=0.3)
    assert _music_db(mix, 4, 8) == pytest.approx(0, abs=0.3)


@pytest.mark.parametrize("kind", ["silent", "muted", "empty"])
@pytest.mark.parametrize("ducking", [True, False])
@pytest.mark.parametrize("extra", [{}, {"target_duration": 12}], ids=["free", "target"])
def test_speech_with_nothing_audible_leaves_the_music_alone(tmp_path, music, kind, ducking, extra):
    speech = _speech_at_3s(tmp_path)
    if kind == "muted":
        speech["volume"] = 0
    else:
        speech["path"] = _write(tmp_path / "quiet.wav", np.zeros(0 if kind == "empty" else 96000))
    mix = _mix(tmp_path, [speech, music], ducking, **extra)
    assert _seconds(mix) == pytest.approx(extra.get("target_duration", 10), abs=0.05)
    assert _music_db(mix, 1, 9.5) == pytest.approx(0, abs=0.3)


def test_empty_music_keeps_the_target_duration(tmp_path):
    empty = {"path": _write(tmp_path / "empty.wav", np.zeros(0)), "role": "music"}
    for _ in range(5):
        mix = _mix(tmp_path, [_speech_at_3s(tmp_path), empty], target_duration=12)
        assert _seconds(mix) == pytest.approx(12, abs=0.05)


def test_long_narration_with_hundreds_of_phrases(tmp_path):
    # FFmpeg rejects one volume expression with about a hundred dips.
    rate, phrases, period = 16000, 240, 2
    t = np.arange(phrases * period * rate) / rate
    speech = _write(tmp_path / "speech.wav", 0.5 * np.sin(2 * np.pi * SPEECH_HZ * t) * (t % period < 0.8), rate)
    music = _tone(tmp_path / "music.wav", MUSIC_HZ, phrases * period, rate=rate)
    mix = _mix(tmp_path, [{"path": speech, "role": "speech"}, {"path": music, "role": "music"}])
    for phrase in (0, 49, 50, 150, phrases - 2):
        start = phrase * period
        assert _music_db(mix, start + 0.1, start + 0.7) == pytest.approx(-16.5, abs=0.3)
        assert _music_db(mix, start + 1.4, start + 1.7) == pytest.approx(0, abs=0.3)


@pytest.mark.parametrize("speech_rate, music_rate, start, target", [
    (22050, 44100, 1, 12), (16000, 48000, 1, 6), (22050, None, 3, 7.7),
])
def test_normalized_mix_of_mixed_sample_rates_reaches_the_target(
    tmp_path, speech_rate, music_rate, start, target
):
    # Numbering the premix with unrounded timestamps lost the last 0.1 s.
    speech = _tone(tmp_path / "speech.wav", SPEECH_HZ, 2.37, rate=speech_rate)
    tracks = [{"path": speech, "role": "speech", "start_seconds": start}]
    if music_rate:
        music = _tone(tmp_path / "music.wav", MUSIC_HZ, 20, rate=music_rate)
        tracks.append({"path": music, "role": "music"})
    mix = _mix(tmp_path, tracks, normalize=True, target_duration=target)
    assert _seconds(mix) == pytest.approx(target, abs=0.01)


@pytest.mark.parametrize("late", ["speech", "music"])
def test_audio_stream_that_starts_late_in_its_file(tmp_path, music, late):
    # amix drops the initial offset of a stream, so the ducking has to as well.
    tracks = {"speech": _speech_at_3s(tmp_path), "music": music}
    video = tmp_path / "late.mp4"
    subprocess.run(
        ["ffmpeg", "-y", "-f", "lavfi", "-i", "color=d=4:s=64x64:r=10", "-itsoffset", "2",
         "-i", tracks[late]["path"], "-map", "0:v", "-map", "1:a", "-c:a", "aac", str(video)],
        capture_output=True, check=True, timeout=30,
    )
    tracks[late]["path"] = str(video)
    mix = _mix(tmp_path, list(tracks.values()), target_duration=9)
    assert _music_db(mix, 1, 2.5) == pytest.approx(0, abs=0.3)
    assert _music_db(mix, 3.1, 4.9) == pytest.approx(-16.5, abs=0.3)
    assert _music_db(mix, 6, 8.5) == pytest.approx(0, abs=0.3)


def test_negative_start_seconds_ducks_where_the_speech_plays(tmp_path, music):
    mix = _mix(tmp_path, [_speech_at_3s(tmp_path, start_seconds=-1.5), music])
    assert _music_db(mix, 0.1, 1.9) == pytest.approx(-16.5, abs=0.3)
    assert _music_db(mix, 3, 9) == pytest.approx(0, abs=0.3)


def test_quiet_speech_is_ducked_after_a_click_or_a_loud_line(tmp_path, music):
    t = np.arange(10 * 48000) / 48000
    tone = np.sin(2 * np.pi * SPEECH_HZ * t) * ((t >= 5) & (t < 7))
    click = 0.03 * tone
    click[4800:4805] = 0.95
    loud_line = 0.9 * np.sin(2 * np.pi * SPEECH_HZ * t) * ((t >= 1) & (t < 3))
    for samples in (click, loud_line + 0.9 * 10 ** (-28 / 20) * tone):
        speech = {"path": _write(tmp_path / "quiet.wav", samples), "role": "speech"}
        mix = _mix(tmp_path, [speech, music])
        assert _music_db(mix, 5.1, 6.9) == pytest.approx(-16.5, abs=0.3)
        assert _music_db(mix, 8, 9.5) == pytest.approx(0, abs=0.3)
