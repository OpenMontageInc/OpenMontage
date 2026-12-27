"""Offline unit tests for GenMagic image and video tools."""

from __future__ import annotations

import base64
import json
from pathlib import Path
from typing import Any

import pytest

from tools.base_tool import ToolStatus
from tools.graphics.genmagic_image import GenMagicImage
from tools.video.genmagic_video import GenMagicVideo

PNG_BYTES = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
MP4_BYTES = b"\x00\x00\x00\x18ftypmp42\x00\x00\x00\x00mp42isom"


class _FakeResponse:
    def __init__(
        self,
        *,
        status_code: int = 200,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
        content: bytes = b"",
        text: str = "",
    ):
        self.status_code = status_code
        self._json_body = json_body
        self.headers = headers or {}
        self._content = content
        self.text = text or (json.dumps(json_body) if json_body is not None else "")
        self.reason = "OK" if status_code < 400 else "Error"

    def json(self) -> Any:
        if self._json_body is None:
            raise ValueError("no json")
        return self._json_body

    def iter_content(self, chunk_size: int = 65536):
        yield self._content


class TestGenMagicImage:

    def test_status_reflects_api_key(self, monkeypatch):
        monkeypatch.delenv("GENMAGIC_API_KEY", raising=False)
        assert GenMagicImage().get_status() == ToolStatus.UNAVAILABLE
        monkeypatch.setenv("GENMAGIC_API_KEY", "gm_test_key")
        assert GenMagicImage().get_status() == ToolStatus.AVAILABLE

    def test_generates_image_from_b64_and_reads_cost_header(self, monkeypatch, tmp_path):
        monkeypatch.setenv("GENMAGIC_API_KEY", "gm_live_secret_key")
        captured: dict[str, Any] = {}

        def fake_post(url, headers=None, json=None, timeout=None, allow_redirects=True):
            captured["url"] = url
            captured["headers"] = headers
            captured["json"] = json
            captured["allow_redirects"] = allow_redirects
            return _FakeResponse(
                status_code=200,
                json_body={
                    "data": [{
                        "b64_json": base64.b64encode(PNG_BYTES).decode("ascii"),
                        "revised_prompt": "Warm oak coffee dripper",
                    }]
                },
                headers={"X-Cost-Cents": "5.8"},
            )

        import requests
        monkeypatch.setattr(requests, "post", fake_post)

        ref = tmp_path / "ref.png"
        ref.write_bytes(PNG_BYTES)
        out = tmp_path / "out.png"

        result = GenMagicImage().execute({
            "prompt": "Coffee dripper on warm oak",
            "model": "black-forest-labs/flux-3-image-klein",
            "size": "1536x1024",
            "image_path": str(ref),
            "output_path": str(out),
        })

        assert result.success is True
        assert out.read_bytes() == PNG_BYTES
        assert result.cost_usd == pytest.approx(0.058)
        assert captured["url"] == "https://genmagic.co/api/v1/images/generations"
        assert captured["allow_redirects"] is False
        assert captured["headers"]["Authorization"] == "Bearer gm_live_secret_key"
        assert captured["headers"]["X-GenMagic-Client"] == "openmontage/1.0.0"
        assert captured["json"]["image"].startswith("data:image/png;base64,")

    def test_redacts_api_key_from_error_messages(self, monkeypatch, tmp_path):
        monkeypatch.setenv("GENMAGIC_API_KEY", "gm_secret_value_123")

        def fake_post(*args, **kwargs):
            return _FakeResponse(
                status_code=401,
                json_body={"error": {"message": "Rejected key gm_secret_value_123"}},
            )

        import requests
        monkeypatch.setattr(requests, "post", fake_post)

        result = GenMagicImage().execute({
            "prompt": "A mountain lake",
            "output_path": str(tmp_path / "out.png"),
        })
        assert result.success is False
        assert result.cost_usd == 0.0
        assert "gm_secret_value_123" not in (result.error or "")
        assert "[redacted]" in (result.error or "")


class TestGenMagicVideo:

    def test_starts_polls_saves_checkpoint_and_downloads_mp4(self, monkeypatch, tmp_path):
        monkeypatch.setenv("GENMAGIC_API_KEY", "gm_live_video_key")
        polls = [
            _FakeResponse(json_body={"id": "vid_99", "status": "processing", "model": "google/veo-3.1-lite"}),
            _FakeResponse(json_body={
                "id": "vid_99",
                "status": "completed",
                "model": "google/veo-3.1-lite",
                "url": "https://genmagic.co/media/vid_99.mp4",
                "cost_cents": 30,
            }),
        ]

        def fake_post(url, headers=None, json=None, timeout=None, allow_redirects=True):
            assert url == "https://genmagic.co/api/v1/videos"
            assert allow_redirects is False
            assert json["duration"] == 6
            assert json["generate_audio"] is True
            return _FakeResponse(
                status_code=202,
                json_body={"id": "vid_99", "status": "queued", "model": "google/veo-3.1-lite"},
            )

        def fake_get(url, headers=None, timeout=None, allow_redirects=True, stream=False):
            if stream:
                assert url == "https://genmagic.co/media/vid_99.mp4"
                return _FakeResponse(status_code=200, content=MP4_BYTES)
            assert url == "https://genmagic.co/api/v1/videos/vid_99"
            return polls.pop(0)

        import requests
        monkeypatch.setattr(requests, "post", fake_post)
        monkeypatch.setattr(requests, "get", fake_get)

        out = tmp_path / "clip.mp4"
        job_file = tmp_path / "job.json"
        result = GenMagicVideo().execute({
            "prompt": "Slow drone shot over coastal cliffs at sunrise",
            "duration": 6,
            "aspect_ratio": "16:9",
            "resolution": "720p",
            "generate_audio": True,
            "poll_interval": 0.01,
            "job_path": str(job_file),
            "output_path": str(out),
        })

        assert result.success is True
        assert out.read_bytes() == MP4_BYTES
        assert result.cost_usd == pytest.approx(0.30)
        assert json.loads(job_file.read_text(encoding="utf-8")) == {
            "job_id": "vid_99",
            "model": "google/veo-3.1-lite",
        }

    def test_resumes_existing_job_without_resubmitting(self, monkeypatch, tmp_path):
        monkeypatch.setenv("GENMAGIC_API_KEY", "gm_live_video_key")

        def fail_post(*args, **kwargs):
            raise AssertionError("resume_job must never POST /videos again")

        def fake_get(url, headers=None, timeout=None, allow_redirects=True, stream=False):
            if stream:
                return _FakeResponse(status_code=200, content=MP4_BYTES)
            return _FakeResponse(json_body={
                "id": "vid_existing",
                "status": "completed",
                "model": "alibaba/wan-3.0",
                "url": "https://genmagic.co/media/vid_existing.mp4",
                "cost_cents": 45,
            })

        import requests
        monkeypatch.setattr(requests, "post", fail_post)
        monkeypatch.setattr(requests, "get", fake_get)

        out = tmp_path / "resumed.mp4"
        result = GenMagicVideo().execute({
            "prompt": "Ignored on resume",
            "resume_job": {"job_id": "vid_existing", "model": "alibaba/wan-3.0"},
            "output_path": str(out),
        })

        assert result.success is True
        assert out.read_bytes() == MP4_BYTES
        assert result.cost_usd == pytest.approx(0.45)
        assert result.model == "alibaba/wan-3.0"
