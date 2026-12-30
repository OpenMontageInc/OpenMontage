"""VoiceStudio TTS — unit tests (no network, no VoiceStudio process required).

Covers:
- Speech requests: URL, headers, payload, and the audio file written
- pcm_* output is wrapped in a WAV container
- with_timestamps: /with-timestamps endpoint, word timings of the input text,
  the .alignment.json sidecar, and failures when no alignment comes back
- Metadata: offline/local claims only for loopback servers, honest model name
- get_status and error paths
"""

from __future__ import annotations

import base64
import json
import wave
from unittest.mock import Mock

import pytest

from tools.audio.voicestudio_tts import ACTIVE_ENGINE, VoiceStudioTTS
from tools.base_tool import ToolRuntime


FAKE_MP3 = b"ID3\x03\x00\x00\x00fake-mp3-bytes"


@pytest.fixture(autouse=True)
def _default_server(monkeypatch):
    monkeypatch.delenv("VOICESTUDIO_URL", raising=False)
    monkeypatch.delenv("OMNIVOICE_API_KEY", raising=False)


def _ok_tts_response(audio: bytes = FAKE_MP3) -> Mock:
    r = Mock()
    r.ok = True
    r.content = audio
    return r


def _alignment(text: str, step: float = 0.1) -> dict:
    return {
        "characters": list(text),
        "character_start_times_seconds": [round(i * step, 3) for i in range(len(text))],
        "character_end_times_seconds": [round((i + 1) * step, 3) for i in range(len(text))],
    }


def _timed_response(alignment, audio: bytes = FAKE_MP3, method: str = "recognized") -> Mock:
    r = Mock()
    r.ok = True
    r.headers = {"X-OmniVoice-Alignment": method}
    r.json.return_value = {
        "audio_base64": base64.b64encode(audio).decode("ascii"),
        "alignment": alignment,
        "normalized_alignment": alignment,
    }
    return r


def _err_response(status: int, detail) -> Mock:
    r = Mock()
    r.ok = False
    r.status_code = status
    r.json.return_value = {"detail": detail}
    return r


# ---------------------------------------------------------------------------
# get_status
# ---------------------------------------------------------------------------


def test_get_status_available_when_health_ok(monkeypatch):
    monkeypatch.setattr("requests.get", Mock(return_value=Mock(ok=True)))
    assert VoiceStudioTTS().get_status().name == "AVAILABLE"


def test_get_status_unavailable_when_connection_error(monkeypatch):
    import requests as req
    monkeypatch.setattr("requests.get", Mock(side_effect=req.exceptions.ConnectionError))
    assert VoiceStudioTTS().get_status().name == "UNAVAILABLE"


def test_get_status_unavailable_when_health_not_ok(monkeypatch):
    monkeypatch.setattr("requests.get", Mock(return_value=Mock(ok=False)))
    assert VoiceStudioTTS().get_status().name == "UNAVAILABLE"


def test_get_status_uses_custom_base_url(monkeypatch):
    monkeypatch.setenv("VOICESTUDIO_URL", "http://10.0.0.5:3900/elevenlabs")
    captured = {}

    def fake_get(url, **kw):
        captured["url"] = url
        return Mock(ok=True)

    monkeypatch.setattr("requests.get", fake_get)
    VoiceStudioTTS().get_status()
    assert captured["url"] == "http://10.0.0.5:3900/.well-known/voicestudio-speech"


@pytest.mark.parametrize(
    ("url", "root"),
    [
        ("http://gpu-box:3900", "http://gpu-box:3900"),
        ("http://gpu-box:3900/", "http://gpu-box:3900"),
        ("http://gpu-box:3900/elevenlabs/", "http://gpu-box:3900"),
        ("https://elevenlabs.example.com", "https://elevenlabs.example.com"),
        ("https://elevenlabs.example.com/elevenlabs", "https://elevenlabs.example.com"),
        ("https://example.com/voice/elevenlabs", "https://example.com/voice"),
    ],
)
@pytest.mark.parametrize("with_timestamps", [False, True])
def test_health_and_speech_use_the_same_server(monkeypatch, tmp_path, url, root, with_timestamps):
    monkeypatch.setenv("VOICESTUDIO_URL", url)
    get = Mock(return_value=Mock(ok=True))
    post = Mock(
        return_value=_timed_response(_alignment("Hi")) if with_timestamps else _ok_tts_response()
    )
    monkeypatch.setattr("requests.get", get)
    monkeypatch.setattr("requests.post", post)

    VoiceStudioTTS().get_status()
    result = VoiceStudioTTS().execute({
        "text": "Hi",
        "with_timestamps": with_timestamps,
        "output_path": str(tmp_path / "a.mp3"),
    })

    assert result.success, result.error
    assert get.call_args.args[0] == f"{root}/.well-known/voicestudio-speech"
    suffix = "/with-timestamps" if with_timestamps else ""
    assert post.call_args.args[0] == f"{root}/elevenlabs/v1/text-to-speech/default{suffix}"


# ---------------------------------------------------------------------------
# TTS pass — no timestamps
# ---------------------------------------------------------------------------


def test_basic_tts_writes_audio_file(monkeypatch, tmp_path):
    monkeypatch.setattr("requests.post", Mock(return_value=_ok_tts_response()))
    out = tmp_path / "voice.mp3"

    result = VoiceStudioTTS().execute({"text": "Hello world", "output_path": str(out)})

    assert result.success, result.error
    assert out.read_bytes() == FAKE_MP3
    assert result.data["provider"] == "voicestudio"
    assert result.data["cost_usd"] == 0.0
    assert "word_timestamps" not in result.data
    assert not (tmp_path / "voice.mp3.alignment.json").exists()


def test_tts_posts_to_correct_url(monkeypatch, tmp_path):
    post = Mock(return_value=_ok_tts_response())
    monkeypatch.setattr("requests.post", post)

    VoiceStudioTTS().execute({"text": "Hi", "output_path": str(tmp_path / "a.mp3")})

    url = post.call_args.args[0]
    assert url == "http://127.0.0.1:3900/elevenlabs/v1/text-to-speech/default"


def test_tts_passes_optional_fields(monkeypatch, tmp_path):
    post = Mock(return_value=_ok_tts_response())
    monkeypatch.setattr("requests.post", post)

    VoiceStudioTTS().execute({
        "text": "Hi",
        "voice_id": "my-clone",
        "model_id": "voxcpm2",
        "speed": 1.2,
        "language_code": "fr-FR",
        "seed": 42,
        "output_path": str(tmp_path / "a.mp3"),
    })

    payload = post.call_args.kwargs["json"]
    assert payload["model_id"] == "voxcpm2"
    assert payload["voice_settings"] == {"speed": 1.2}
    assert "speed" not in payload  # VoiceStudio ignores a top-level speed
    assert payload["language_code"] == "fr-FR"
    assert payload["seed"] == 42
    assert "with_timestamps" not in payload  # tool option, not an API field


def test_tts_sends_api_key_header_when_env_set(monkeypatch, tmp_path):
    monkeypatch.setenv("OMNIVOICE_API_KEY", "secret-key")
    post = Mock(return_value=_ok_tts_response())
    monkeypatch.setattr("requests.post", post)

    VoiceStudioTTS().execute({"text": "Hi", "output_path": str(tmp_path / "a.mp3")})

    assert post.call_args.kwargs["headers"]["xi-api-key"] == "secret-key"


def test_tts_no_api_key_header_when_env_unset(monkeypatch, tmp_path):
    monkeypatch.delenv("OMNIVOICE_API_KEY", raising=False)
    post = Mock(return_value=_ok_tts_response())
    monkeypatch.setattr("requests.post", post)

    VoiceStudioTTS().execute({"text": "Hi", "output_path": str(tmp_path / "a.mp3")})

    assert "xi-api-key" not in post.call_args.kwargs["headers"]


def test_tts_output_format_in_query_params(monkeypatch, tmp_path):
    post = Mock(return_value=_ok_tts_response())
    monkeypatch.setattr("requests.post", post)

    VoiceStudioTTS().execute({
        "text": "Hi",
        "output_format": "pcm_24000",
        "output_path": str(tmp_path / "a.wav"),
    })

    assert post.call_args.kwargs["params"]["output_format"] == "pcm_24000"


@pytest.mark.parametrize("rate", [16000, 24000, 44100])
@pytest.mark.parametrize("with_timestamps", [False, True])
def test_pcm_is_written_in_a_wav_container(monkeypatch, tmp_path, rate, with_timestamps):
    samples = b"\x01\x00\x02\x00" * 50
    response = (
        _timed_response(_alignment("Hi"), samples)
        if with_timestamps
        else _ok_tts_response(samples)
    )
    monkeypatch.setattr("requests.post", Mock(return_value=response))
    out = tmp_path / "voice.wav"

    result = VoiceStudioTTS().execute({
        "text": "Hi",
        "output_format": f"pcm_{rate}",
        "with_timestamps": with_timestamps,
        "output_path": str(out),
    })

    assert result.success, result.error
    with wave.open(str(out), "rb") as wav:
        assert (wav.getnchannels(), wav.getsampwidth(), wav.getframerate()) == (1, 2, rate)
        assert wav.readframes(wav.getnframes()) == samples


def test_pcm_default_filename_is_wav(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("requests.post", Mock(return_value=_ok_tts_response(b"\x00\x00")))

    result = VoiceStudioTTS().execute({"text": "Hi", "output_format": "pcm_24000"})

    assert result.success, result.error
    assert result.data["output"] == "tts_output.wav"


def test_empty_audio_fails(monkeypatch, tmp_path):
    monkeypatch.setattr("requests.post", Mock(return_value=_ok_tts_response(b"")))
    out = tmp_path / "a.mp3"

    result = VoiceStudioTTS().execute({"text": "Hi", "output_path": str(out)})

    assert not result.success
    assert "empty audio" in result.error
    assert not out.exists()


# ---------------------------------------------------------------------------
# Provenance: the engine that ran
# ---------------------------------------------------------------------------


def test_no_model_id_is_sent_or_claimed_by_default(monkeypatch, tmp_path):
    post = Mock(return_value=_ok_tts_response())
    monkeypatch.setattr("requests.post", post)

    result = VoiceStudioTTS().execute({"text": "Hi", "output_path": str(tmp_path / "a.mp3")})

    assert "model_id" not in post.call_args.kwargs["json"]
    assert result.model == result.data["model"] == ACTIVE_ENGINE


def test_requested_engine_is_sent_and_reported(monkeypatch, tmp_path):
    post = Mock(return_value=_ok_tts_response())
    monkeypatch.setattr("requests.post", post)

    result = VoiceStudioTTS().execute({
        "text": "Hi", "model_id": "voxcpm2", "output_path": str(tmp_path / "a.mp3"),
    })

    assert post.call_args.kwargs["json"]["model_id"] == "voxcpm2"
    assert result.model == result.data["model"] == "voxcpm2"


def test_elevenlabs_model_ids_are_rejected_before_http(monkeypatch, tmp_path):
    post = Mock()
    monkeypatch.setattr("requests.post", post)

    result = VoiceStudioTTS().execute({
        "text": "Hi",
        "model_id": "eleven_multilingual_v2",
        "output_path": str(tmp_path / "a.mp3"),
    })

    assert not result.success
    assert "VoiceStudio engine ID" in result.error
    post.assert_not_called()


def test_schema_does_not_advertise_elevenlabs_model_ids():
    """tts_selector routes eleven_* IDs to the paid elevenlabs_tts."""
    model_id = VoiceStudioTTS.input_schema["properties"]["model_id"]
    assert "eleven_" not in json.dumps(model_id)


# ---------------------------------------------------------------------------
# Metadata: discoverability and honest offline claims
# ---------------------------------------------------------------------------


def test_metadata_is_discoverable():
    info = VoiceStudioTTS().get_info()
    assert info["agent_skills"] == ["text-to-speech"]
    assert info["supports"]["timestamps"] is True


@pytest.mark.parametrize(
    "url",
    [
        "",
        "http://localhost:3900/elevenlabs",
        "http://127.0.0.1:3900/elevenlabs",
        "http://[::1]:3900/elevenlabs",
    ],
)
def test_loopback_server_is_local_and_offline(monkeypatch, url):
    monkeypatch.setenv("VOICESTUDIO_URL", url)
    info = VoiceStudioTTS().get_info()
    assert info["supports"]["offline"] is True
    assert info["runtime"] == ToolRuntime.LOCAL.value
    assert info["resource_profile"]["network_required"] is False


@pytest.mark.parametrize(
    "url",
    [
        "https://voice.example.com/elevenlabs",
        "http://10.0.0.5:3900/elevenlabs",
        "http://localhost.example.com/elevenlabs",
    ],
)
def test_remote_server_makes_no_offline_or_privacy_claim(monkeypatch, url):
    monkeypatch.setenv("VOICESTUDIO_URL", url)
    info = VoiceStudioTTS().get_info()
    assert info["supports"]["offline"] is False
    assert info["runtime"] == ToolRuntime.API.value
    assert info["resource_profile"]["network_required"] is True
    assert not any("offline" in b or "privacy" in b for b in info["best_for"])
    assert any("remote" in effect for effect in info["side_effects"])


# ---------------------------------------------------------------------------
# Error paths
# ---------------------------------------------------------------------------


def test_text_over_4096_chars_fails_before_http(monkeypatch, tmp_path):
    post = Mock()
    monkeypatch.setattr("requests.post", post)

    result = VoiceStudioTTS().execute({
        "text": "x" * 4097,
        "output_path": str(tmp_path / "a.mp3"),
    })

    assert not result.success
    assert "4096" in result.error
    post.assert_not_called()


def test_tts_http_error_returns_failure(monkeypatch, tmp_path):
    monkeypatch.setattr("requests.post", Mock(return_value=_err_response(404, {"status": "voice_not_found", "message": "no such voice"})))

    result = VoiceStudioTTS().execute({"text": "Hi", "output_path": str(tmp_path / "a.mp3")})

    assert not result.success
    assert "404" in result.error
    assert "voice_not_found" in result.error


def test_tts_connection_error_returns_failure(monkeypatch, tmp_path):
    import requests as req
    monkeypatch.setattr("requests.post", Mock(side_effect=req.exceptions.ConnectionError("refused")))

    result = VoiceStudioTTS().execute({"text": "Hi", "output_path": str(tmp_path / "a.mp3")})

    assert not result.success
    assert "not reachable" in result.error


# ---------------------------------------------------------------------------
# with_timestamps
# ---------------------------------------------------------------------------


def _timed(monkeypatch, tmp_path, text, response, **inputs):
    post = Mock(return_value=response)
    monkeypatch.setattr("requests.post", post)
    out = tmp_path / "voice.mp3"
    result = VoiceStudioTTS().execute(
        {"text": text, "with_timestamps": True, "output_path": str(out), **inputs}
    )
    return result, post, out


def test_with_timestamps_makes_one_request_to_the_timestamps_endpoint(monkeypatch, tmp_path):
    result, post, out = _timed(
        monkeypatch, tmp_path, "Hello world", _timed_response(_alignment("Hello world")),
        voice_id="my-clone",
    )

    assert result.success, result.error
    assert post.call_count == 1
    assert post.call_args.args[0] == (
        "http://127.0.0.1:3900/elevenlabs/v1/text-to-speech/my-clone/with-timestamps"
    )
    assert out.read_bytes() == FAKE_MP3


def test_word_timestamps_line_up_with_the_script(monkeypatch, tmp_path):
    text = "OpenMontage ships 3 tools."
    result, _, _ = _timed(monkeypatch, tmp_path, text, _timed_response(_alignment(text)))

    words = result.data["word_timestamps"]
    assert [w["word"] for w in words] == text.split()
    assert words[0] == {"word": "OpenMontage", "start": 0.0, "end": 1.1}
    assert result.data["alignment_matches_text"] is True


def test_alignment_matches_text_is_computed(monkeypatch, tmp_path):
    result, _, _ = _timed(
        monkeypatch, tmp_path, "3 tools", _timed_response(_alignment("three tools"))
    )

    assert result.success, result.error
    assert result.data["alignment_matches_text"] is False


@pytest.mark.parametrize("method", ["recognized", "estimated"])
def test_alignment_method_is_reported(monkeypatch, tmp_path, method):
    result, _, _ = _timed(
        monkeypatch, tmp_path, "Hi", _timed_response(_alignment("Hi"), method=method)
    )

    assert result.data["alignment_method"] == method


@pytest.mark.parametrize("alignment", [None, {}, _alignment("")])
def test_missing_alignment_fails_without_writing_files(monkeypatch, tmp_path, alignment):
    result, _, _ = _timed(monkeypatch, tmp_path, "Hello", _timed_response(alignment))

    assert not result.success
    assert "no alignment" in result.error
    assert list(tmp_path.iterdir()) == []


def test_with_timestamps_writes_alignment_json(monkeypatch, tmp_path):
    alignment = _alignment("Hello world")
    result, _, _ = _timed(monkeypatch, tmp_path, "Hello world", _timed_response(alignment))

    alignment_path = tmp_path / "voice.mp3.alignment.json"
    saved = json.loads(alignment_path.read_text(encoding="utf-8"))
    assert saved == {
        "text": "Hello world",
        "alignment": alignment,
        "words": result.data["word_timestamps"],
    }
    assert result.data["alignment_path"] == str(alignment_path)
    assert str(alignment_path) in result.artifacts


@pytest.mark.parametrize("status", [404, 405])
def test_old_voicestudio_without_the_endpoint_says_so(monkeypatch, tmp_path, status):
    result, _, _ = _timed(monkeypatch, tmp_path, "Hi", _err_response(status, "Not Found"))

    assert not result.success
    assert "update VoiceStudio" in result.error


def test_with_timestamps_unknown_voice_is_not_mistaken_for_an_old_version(monkeypatch, tmp_path):
    result, _, _ = _timed(
        monkeypatch, tmp_path, "Hi",
        _err_response(404, {"status": "voice_not_found", "message": "no such voice"}),
    )

    assert not result.success
    assert "voice_not_found" in result.error
    assert "update VoiceStudio" not in result.error
