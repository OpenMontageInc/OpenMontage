"""Offline contract tests for openrouter_image, openrouter_tts, and selectors."""

from __future__ import annotations

import base64
import json
import os
from pathlib import Path
from typing import Any

import pytest

from tools import openrouter_media
from tools.audio.openrouter_tts import OpenRouterTTS
from tools.audio.tts_selector import TTSSelector
from tools.base_tool import ToolStatus
from tools.graphics.image_selector import ImageSelector
from tools.graphics.openrouter_image import OpenRouterImage

_VALID_PNG = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)
_VALID_JPEG = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00\xff\xd9"


class _FakeResp:
    def __init__(
        self,
        *,
        status_code: int = 200,
        json_data: Any = None,
        content: bytes = b"",
        headers: dict[str, str] | None = None,
        text: str = "",
    ) -> None:
        self.status_code = status_code
        self.ok = 200 <= status_code < 300
        self._json = json_data
        self.content = content
        self.headers = headers or {}
        self.text = text or (json.dumps(json_data) if json_data is not None else "")

    def json(self) -> Any:
        return self._json

    def raise_for_status(self) -> None:
        if not self.ok:
            raise RuntimeError(f"HTTP {self.status_code}")


def test_openrouter_tools_opt_in_status(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    img = OpenRouterImage()
    tts = OpenRouterTTS()
    assert img.get_status() == ToolStatus.UNAVAILABLE
    assert tts.get_status() == ToolStatus.UNAVAILABLE

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    assert img.get_status() == ToolStatus.AVAILABLE
    assert tts.get_status() == ToolStatus.AVAILABLE


def test_default_selector_ranking_keeps_fal_first(monkeypatch):
    monkeypatch.setenv("FAL_KEY", "fal-test")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")

    img_sel = ImageSelector()
    img_rank = img_sel.execute({"prompt": "cinematic lighthouse", "operation": "rank"})
    assert img_rank.success
    img_names = [r["tool_name"] for r in img_rank.data["rankings"]]
    assert "flux_image" in img_names
    assert "openrouter_image" in img_names
    assert img_names.index("flux_image") < img_names.index("openrouter_image")

    tts_sel = TTSSelector()
    tts_rank = tts_sel.execute({"text": "Hello world", "operation": "rank"})
    assert tts_rank.success
    tts_names = [r["tool_name"] for r in tts_rank.data["rankings"]]
    assert "fal_elevenlabs_tts" in tts_names
    assert "openrouter_tts" in tts_names
    assert tts_names.index("fal_elevenlabs_tts") < tts_names.index("openrouter_tts")


def test_attribution_headers_and_env_overrides(monkeypatch):
    monkeypatch.delenv("OPENROUTER_HTTP_REFERER", raising=False)
    monkeypatch.delenv("OPENROUTER_APP_TITLE", raising=False)
    monkeypatch.delenv("OPENROUTER_BASE_URL", raising=False)

    assert openrouter_media.get_base_url() == "https://openrouter.ai/api/v1"
    assert openrouter_media.auth_headers("sk-or-1") == {
        "Authorization": "Bearer sk-or-1",
        "HTTP-Referer": "https://github.com/OpenMontageInc/OpenMontage",
        "X-Title": "OpenMontage",
    }

    monkeypatch.setenv("OPENROUTER_BASE_URL", "https://eu.openrouter.ai/api/v1/")
    monkeypatch.setenv("OPENROUTER_HTTP_REFERER", "https://custom.example")
    monkeypatch.setenv("OPENROUTER_APP_TITLE", "CustomTitle")
    assert openrouter_media.get_base_url() == "https://eu.openrouter.ai/api/v1"
    assert openrouter_media.attribution_headers() == {
        "HTTP-Referer": "https://custom.example",
        "X-Title": "CustomTitle",
    }


def test_openrouter_image_payload_headers_refs_and_cost(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    ref_file = tmp_path / "ref.png"
    ref_file.write_bytes(_VALID_PNG)
    captured: dict[str, Any] = {}

    def _fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        return _FakeResp(
            json_data={
                "data": [{"b64_json": base64.b64encode(_VALID_PNG).decode("ascii")}],
                "usage": {"cost": 0.014},
            }
        )

    monkeypatch.setattr("tools.graphics.openrouter_image.requests.post", _fake_post)

    tool = OpenRouterImage()
    assert tool.retry_policy.max_retries == 0
    out_file = tmp_path / "poster.png"
    res = tool.execute(
        {
            "prompt": "red lighthouse at dusk",
            "model": "black-forest-labs/flux.2-klein-4b",
            "aspect_ratio": "16:9",
            "seed": 42,
            "n": 1,
            "image_path": str(ref_file),
            "image_url": "https://example.com/style.png",
            "provider_routing": {"order": ["bfl"]},
            "output_path": str(out_file),
        }
    )

    assert res.success, res.error
    assert res.cost_usd == pytest.approx(0.014)
    assert res.data["cost_status"] == "settled"
    assert out_file.read_bytes() == _VALID_PNG
    assert captured["url"] == "https://openrouter.ai/api/v1/images"
    assert captured["headers"]["Authorization"] == "Bearer sk-or-test"
    assert captured["headers"]["HTTP-Referer"] == "https://github.com/OpenMontageInc/OpenMontage"
    assert captured["headers"]["X-Title"] == "OpenMontage"
    assert captured["json"]["aspect_ratio"] == "16:9"
    assert captured["json"]["seed"] == 42
    assert captured["json"]["provider"] == {"order": ["bfl"]}
    assert captured["json"]["input_references"][0]["image_url"]["url"].startswith("data:image/png;base64,")
    assert captured["json"]["input_references"][1]["image_url"]["url"] == "https://example.com/style.png"


def test_openrouter_image_multi_output_and_true_extension(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")

    def _fake_post(url, headers=None, json=None, timeout=None):
        return _FakeResp(
            json_data={
                "data": [
                    {"b64_json": base64.b64encode(_VALID_JPEG).decode("ascii"), "media_type": "image/jpeg"},
                    {"url": "https://cdn.example/second.png"},
                ]
            }
        )

    dl_calls: list[dict[str, Any]] = []

    def _fake_get(url, headers=None, timeout=None):
        dl_calls.append({"url": url, "headers": headers})
        return _FakeResp(content=_VALID_PNG)

    monkeypatch.setattr("tools.graphics.openrouter_image.requests.post", _fake_post)
    monkeypatch.setattr("tools.graphics.openrouter_image.requests.get", _fake_get)

    res = OpenRouterImage().execute(
        {"prompt": "two variants", "n": 2, "output_path": str(tmp_path / "shot.png")}
    )
    assert res.success, res.error
    assert len(res.data["outputs"]) == 2
    first = Path(res.data["outputs"][0])
    second = Path(res.data["outputs"][1])
    assert first.suffix == ".jpg"
    assert second.suffix == ".png"
    assert first.read_bytes() == _VALID_JPEG
    assert second.read_bytes() == _VALID_PNG
    # Signed CDN download must not forward Authorization.
    assert dl_calls == [{"url": "https://cdn.example/second.png", "headers": None}]


def test_openrouter_image_readable_error_without_secret_leak(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-secret-xyz")

    def _fake_post(url, headers=None, json=None, timeout=None):
        return _FakeResp(
            status_code=402,
            json_data={"error": {"message": "Insufficient credits"}},
        )

    monkeypatch.setattr("tools.graphics.openrouter_image.requests.post", _fake_post)
    res = OpenRouterImage().execute({"prompt": "cube", "output_path": str(tmp_path / "out.png")})
    assert res.success is False
    assert "402" in (res.error or "")
    assert "Insufficient credits" in (res.error or "")
    assert "sk-or-secret-xyz" not in (res.error or "")


def test_image_selector_pins_openrouter_by_tool_and_host(monkeypatch, tmp_path):
    monkeypatch.setenv("FAL_KEY", "fal-test")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    monkeypatch.setattr(
        "tools.graphics.openrouter_image.requests.post",
        lambda *a, **kw: _FakeResp(
            json_data={"data": [{"b64_json": base64.b64encode(_VALID_PNG).decode("ascii")}]}
        ),
    )

    sel = ImageSelector()
    r1 = sel.execute(
        {
            "prompt": "beacon",
            "preferred_tool": "openrouter_image",
            "output_path": str(tmp_path / "pinned.png"),
        }
    )
    assert r1.success, r1.error
    assert r1.data["selected_tool"] == "openrouter_image"

    r2 = sel.execute(
        {
            "prompt": "beacon",
            "hosting_provider": "openrouter",
            "output_path": str(tmp_path / "hosted.png"),
        }
    )
    assert r2.success, r2.error
    assert r2.data["selected_tool"] == "openrouter_image"


def test_openrouter_tts_stream_and_headers(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    captured: dict[str, Any] = {}

    def _fake_post(url, headers=None, json=None, timeout=None):
        captured["url"] = url
        captured["headers"] = headers
        captured["json"] = json
        return _FakeResp(content=b"ID3fake-mp3", headers={"content-type": "audio/mpeg"})

    monkeypatch.setattr("tools.audio.openrouter_tts.requests.post", _fake_post)

    out_mp3 = tmp_path / "line.mp3"
    res = OpenRouterTTS().execute(
        {"text": "Hello from OpenMontage", "output_path": str(out_mp3)}
    )
    assert res.success, res.error
    assert out_mp3.read_bytes() == b"ID3fake-mp3"
    assert captured["url"] == "https://openrouter.ai/api/v1/audio/speech"
    assert captured["headers"]["Authorization"] == "Bearer sk-or-test"
    assert captured["headers"]["HTTP-Referer"] == "https://github.com/OpenMontageInc/OpenMontage"
    assert captured["headers"]["X-Title"] == "OpenMontage"
    assert captured["json"] == {
        "model": "hexgrad/kokoro-82m",
        "input": "Hello from OpenMontage",
        "voice": "af_heart",
        "response_format": "mp3",
    }


def test_openrouter_tts_json_timestamps_writes_alignment(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")

    def _fake_post(url, headers=None, json=None, timeout=None):
        assert json["timestamp_granularities"] == ["word"]
        return _FakeResp(
            headers={"content-type": "application/json"},
            json_data={
                "audio_base64": base64.b64encode(b"ID3mp3").decode("ascii"),
                "words": [
                    {"word": "Hello", "start": 0.0, "end": 0.4},
                    {"word": "world", "start": 0.45, "end": 0.9},
                ],
                "usage": {"cost": 0.0012},
            },
        )

    monkeypatch.setattr("tools.audio.openrouter_tts.requests.post", _fake_post)
    out_mp3 = tmp_path / "timed.mp3"
    res = OpenRouterTTS().execute(
        {
            "text": "Hello world",
            "model_id": "elevenlabs/eleven-flash-v2.5",
            "voice_id": "george",
            "with_timestamps": True,
            "output_path": str(out_mp3),
        }
    )
    assert res.success, res.error
    assert res.cost_usd == pytest.approx(0.0012)
    alignment_path = Path(res.data["alignment_path"])
    assert alignment_path.exists()
    assert res.data["word_timestamps"][0]["word"] == "Hello"


def test_openrouter_tts_validates_extension_and_missing_key(monkeypatch, tmp_path):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    res_missing = OpenRouterTTS().execute(
        {"text": "hi", "output_path": str(tmp_path / "a.mp3")}
    )
    assert res_missing.success is False
    assert "OPENROUTER_API_KEY" in (res_missing.error or "")

    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    res_ext = OpenRouterTTS().execute(
        {"text": "hi", "output_format": "mp3", "output_path": str(tmp_path / "a.wav")}
    )
    assert res_ext.success is False
    assert ".mp3" in (res_ext.error or "")


def test_tts_selector_pins_openrouter_by_tool_and_host(monkeypatch, tmp_path):
    monkeypatch.setenv("FAL_KEY", "fal-test")
    monkeypatch.setenv("OPENROUTER_API_KEY", "sk-or-test")
    monkeypatch.setattr(
        "tools.audio.openrouter_tts.requests.post",
        lambda *a, **kw: _FakeResp(content=b"ID3mp3", headers={"content-type": "audio/mpeg"}),
    )

    sel = TTSSelector()
    r1 = sel.execute(
        {
            "text": "Hello",
            "preferred_tool": "openrouter_tts",
            "output_path": str(tmp_path / "pinned.mp3"),
        }
    )
    assert r1.success, r1.error
    assert r1.data["selected_tool"] == "openrouter_tts"

    r2 = sel.execute(
        {
            "text": "Hello",
            "hosting_provider": "openrouter",
            "output_path": str(tmp_path / "hosted.mp3"),
        }
    )
    assert r2.success, r2.error
    assert r2.data["selected_tool"] == "openrouter_tts"


@pytest.mark.live_api
@pytest.mark.skipif(
    os.getenv("OPENMONTAGE_ALLOW_NETWORK") != "1" or not os.getenv("OPENROUTER_API_KEY"),
    reason="Live OpenRouter API test requires OPENMONTAGE_ALLOW_NETWORK=1 and OPENROUTER_API_KEY",
)
def test_openrouter_live_image_and_tts(tmp_path):
    img_res = OpenRouterImage().execute(
        {
            "prompt": "minimalist red lighthouse on calm sea",
            "model": "black-forest-labs/flux.2-klein-4b",
            "output_path": str(tmp_path / "live.png"),
        }
    )
    assert img_res.success, img_res.error

    tts_res = OpenRouterTTS().execute(
        {
            "text": "Hello from OpenMontage.",
            "output_path": str(tmp_path / "live.mp3"),
        }
    )
    assert tts_res.success, tts_res.error
