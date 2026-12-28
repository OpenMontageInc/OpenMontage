"""Mureka V9.6 on fal through fal_mureka_music (mocked, no network)."""

from __future__ import annotations

import pytest
import requests
from jsonschema import Draft202012Validator

from tools.audio.fal_mureka_music import FalMurekaMusic
from tools.base_tool import ToolStatus
from tools.fal_media import CONTRACTS
from tools.tool_registry import ToolRegistry


class _Response:
    def __init__(self, payload=None, content=b""):
        self.payload = payload or {}
        self.content = content

    def json(self):
        return self.payload

    def raise_for_status(self):
        return None


def _track(n: int, *, wav: bool = False) -> dict:
    return {
        "audio": {"url": f"https://media/{n}.mp3"},
        "wav_audio": {"url": f"https://media/{n}.wav"} if wav else None,
        "flac_audio": None,
        "song_id": f"song-{n}",
        "duration": 150_000 + n,
    }


@pytest.fixture
def fal(monkeypatch):
    calls = {"posts": [], "downloads": [], "result": None}

    def post(url, headers=None, json=None, timeout=None):
        calls["posts"].append((url, json))
        return _Response({"status_url": "https://status", "response_url": "https://result"})

    def get(url, headers=None, timeout=None, params=None):
        if url == "https://status":
            return _Response({"status": "COMPLETED"})
        if url == "https://result":
            return _Response(calls["result"])
        calls["downloads"].append(url)
        return _Response(content=f"audio:{url}".encode())

    monkeypatch.setenv("FAL_KEY", "test-key")
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr("time.sleep", lambda _: None)
    return calls


def _endpoint(url: str) -> str:
    return url.removeprefix("https://queue.fal.run/")


def _assert_matches_contract(url: str, payload: dict) -> None:
    schema = CONTRACTS[_endpoint(url)]["input_schema"]
    errors = sorted(Draft202012Validator(schema).iter_errors(payload), key=str)
    assert not errors, [e.message for e in errors]


def test_registry_discovers_provider(monkeypatch):
    monkeypatch.setenv("FAL_KEY", "test-key")
    registry = ToolRegistry()
    registry.discover()
    tool = registry.get("fal_mureka_music")
    assert tool is not None
    assert tool.get_status() == ToolStatus.AVAILABLE
    info = tool.get_info()
    assert info["capability"] == "music_generation"
    assert info["provider"] == "fal.ai"


def test_unavailable_without_key(monkeypatch):
    monkeypatch.delenv("FAL_KEY", raising=False)
    monkeypatch.delenv("FAL_AI_API_KEY", raising=False)
    tool = FalMurekaMusic()
    assert tool.get_status() == ToolStatus.UNAVAILABLE
    result = tool.execute({"prompt": "calm piano"})
    assert not result.success
    assert "FAL_KEY" in result.error


def test_instrumental_submits_once_and_downloads(fal, tmp_path):
    fal["result"] = {**_track(1), "songs": [_track(1)]}
    out = tmp_path / "bed.mp3"
    result = FalMurekaMusic().execute(
        {"prompt": "warm lo-fi piano with brushed drums", "duration_seconds": 150, "output_path": str(out)}
    )
    assert result.success, result.error
    assert len(fal["posts"]) == 1
    url, payload = fal["posts"][0]
    assert _endpoint(url) == "mureka/v9.6/generate/instrumental"
    assert payload == {
        "prompt": "warm lo-fi piano with brushed drums",
        "duration": 150,
        "num_outputs": 1,
        "output_format": "mp3",
    }
    _assert_matches_contract(url, payload)
    assert out.read_bytes() == b"audio:https://media/1.mp3"
    assert result.cost_usd == 0.15
    assert result.data["song_id"] == "song-1"
    assert result.data["duration_seconds"] == pytest.approx(150.001)
    assert result.artifacts == [str(out)]


def test_song_from_lyrics_writes_every_track_and_prefers_lossless(fal, tmp_path):
    fal["result"] = {**_track(1, wav=True), "songs": [_track(1, wav=True), _track(2, wav=True)]}
    out = tmp_path / "anthem.wav"
    result = FalMurekaMusic().execute(
        {
            "mode": "song",
            "lyrics": "[Verse]\nCity lights are calling\n[Chorus]\nWe run tonight",
            "prompt": "driving synth-pop, bright female vocal",
            "gender": "female",
            "num_outputs": 2,
            "output_format": "wav",
            "output_path": str(out),
        }
    )
    assert result.success, result.error
    url, payload = fal["posts"][0]
    assert _endpoint(url) == "mureka/v9.6/generate/song"
    assert payload["lyrics"].startswith("[Verse]")
    assert payload["gender"] == "female"
    assert "styles" not in payload
    _assert_matches_contract(url, payload)
    assert fal["downloads"] == ["https://media/1.wav", "https://media/2.wav"]
    second = tmp_path / "anthem_2.wav"
    assert second.read_bytes() == b"audio:https://media/2.wav"
    assert result.artifacts == [str(out), str(second)]
    assert [t["song_id"] for t in result.data["tracks"]] == ["song-1", "song-2"]
    assert result.cost_usd == 0.30


def test_song_from_prompt_with_styles(fal, tmp_path):
    fal["result"] = {**_track(1), "songs": []}  # falls back to the top-level track
    result = FalMurekaMusic().execute(
        {
            "mode": "song",
            "prompt": "an upbeat summer road-trip song about old friends",
            "styles": ["pop", "folk"],
            "output_path": str(tmp_path / "song.mp3"),
        }
    )
    assert result.success, result.error
    url, payload = fal["posts"][0]
    assert payload["styles"] == ["pop", "folk"]
    _assert_matches_contract(url, payload)
    assert result.cost_usd == 0.50
    assert fal["downloads"] == ["https://media/1.mp3"]


@pytest.mark.parametrize(
    "inputs, message",
    [
        ({}, "prompt is required"),
        ({"prompt": "x" * 1025}, "at most 1,024"),
        ({"prompt": "x", "lyrics": "la la"}, "mode='song' only"),
        ({"prompt": "x", "duration_seconds": 60}, "between 120 and 300"),
        ({"prompt": "x", "duration_seconds": 301}, "between 120 and 300"),
        ({"prompt": "x", "num_outputs": 4}, "between 1 and 3"),
        ({"prompt": "x", "output_format": "ogg"}, "mp3, wav or flac"),
        ({"mode": "song"}, "lyrics or a prompt"),
        ({"mode": "song", "lyrics": "la", "styles": ["pop"]}, "prompt-only songs"),
        ({"mode": "song", "prompt": "x", "gender": "male"}, "songs from lyrics"),
        ({"mode": "song", "prompt": "x", "styles": ["polka"]}, "unsupported styles"),
        ({"mode": "song", "lyrics": "x" * 5001}, "at most 5,000"),
        ({"mode": "song", "prompt": "x" * 2001}, "at most 2,000"),
        ({"mode": "podcast", "prompt": "x"}, "mode must be"),
    ],
)
def test_rejects_invalid_requests_before_submit(fal, tmp_path, inputs, message):
    result = FalMurekaMusic().execute({"output_path": str(tmp_path / "x.mp3"), **inputs})
    assert not result.success
    assert message in result.error
    assert fal["posts"] == []


def test_failed_job_reports_without_download(fal, monkeypatch, tmp_path):
    def get(url, headers=None, timeout=None, params=None):
        return _Response({"status": "FAILED"})

    monkeypatch.setattr(requests, "get", get)
    result = FalMurekaMusic().execute({"prompt": "x", "output_path": str(tmp_path / "x.mp3")})
    assert not result.success
    assert "failed" in result.error
    assert not (tmp_path / "x.mp3").exists()


def test_errors_never_leak_the_key(fal, monkeypatch, tmp_path):
    def post(url, headers=None, json=None, timeout=None):
        raise RuntimeError(f"boom with {headers['Authorization']}")

    monkeypatch.setattr(requests, "post", post)
    result = FalMurekaMusic().execute({"prompt": "x", "output_path": str(tmp_path / "x.mp3")})
    assert not result.success
    assert "test-key" not in result.error
    assert "[REDACTED]" in result.error


@pytest.mark.parametrize(
    "inputs, expected",
    [
        ({"prompt": "x"}, 0.15),
        ({"prompt": "x", "num_outputs": 3}, 0.45),
        ({"mode": "song", "lyrics": "la"}, 0.15),
        ({"mode": "song", "prompt": "x", "num_outputs": 2}, 1.00),
    ],
)
def test_estimate_cost_matches_fal_list_price(inputs, expected):
    assert FalMurekaMusic().estimate_cost(inputs) == expected


def test_schema_styles_match_fal_contract():
    from tools.audio.fal_mureka_music import STYLES

    song = CONTRACTS["mureka/v9.6/generate/song"]["input_schema"]["properties"]["styles"]
    enum = next(branch["items"]["enum"] for branch in song["anyOf"] if branch.get("type") == "array")
    assert sorted(STYLES) == sorted(enum)
