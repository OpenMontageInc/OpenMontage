"""Behavioral tests for Orvado video and image tools with a faked `requests` module.

Covers async video submission (with Idempotency-Key), polling, immediate
completion, checkpoint resume, timeouts, failure statuses, image generation
(URL and base64), multipart image editing, and HTTP error handling without
touching the network.
"""

from __future__ import annotations

import base64
import json
import sys
import types

import pytest

from tools import orvado_client
from tools.graphics.orvado_image import OrvadoImage
from tools.video.orvado_video import OrvadoVideo


class FakeResponse:
    def __init__(
        self,
        payload=None,
        content: bytes = b"",
        status_code: int = 200,
        text: str = "",
        headers: dict[str, str] | None = None,
    ):
        self._payload = payload if payload is not None else {}
        self.content = content
        self.status_code = status_code
        self.text = text or (
            json.dumps(self._payload) if isinstance(self._payload, dict) else str(self._payload)
        )
        self.headers = headers or {}

    def json(self):
        if isinstance(self._payload, Exception):
            raise self._payload
        return self._payload


@pytest.fixture
def fake_requests(monkeypatch):
    """Install a fake `requests` module and record every HTTP call."""
    calls = {"post": [], "get": []}
    queues = {"post": [], "get": []}

    def fake_post(url, **kwargs):
        calls["post"].append({"url": url, **kwargs})
        if not queues["post"]:
            raise AssertionError(f"Unexpected POST to {url}")
        nxt = queues["post"].pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    def fake_get(url, **kwargs):
        calls["get"].append({"url": url, **kwargs})
        if not queues["get"]:
            raise AssertionError(f"Unexpected GET to {url}")
        nxt = queues["get"].pop(0)
        if isinstance(nxt, Exception):
            raise nxt
        return nxt

    module = types.ModuleType("requests")
    module.post = fake_post
    module.get = fake_get
    monkeypatch.setitem(sys.modules, "requests", module)
    monkeypatch.setenv("ORVADO_API_KEY", "orvado-test-key")
    monkeypatch.delenv("ORVADO_BASE_URL", raising=False)
    monkeypatch.setattr(orvado_client.time, "sleep", lambda _s: None)
    return types.SimpleNamespace(calls=calls, queues=queues)


class TestOrvadoVideoExecute:
    def test_text_to_video_submit_poll_and_download(self, fake_requests, tmp_path):
        out = tmp_path / "clip.mp4"
        job_file = tmp_path / "job.json"
        fake_requests.queues["post"] = [
            FakeResponse(
                {
                    "id": "at_task/1",
                    "object": "video.task",
                    "model": "kling-4.0",
                    "status": "queued",
                    "billing_status": "held",
                }
            )
        ]
        fake_requests.queues["get"] = [
            FakeResponse({"id": "at_task/1", "model": "kling-4.0", "status": "queued"}),
            FakeResponse({"id": "at_task/1", "model": "kling-4.0", "status": "running"}),
            FakeResponse(
                {
                    "id": "at_task/1",
                    "model": "kling-4.0",
                    "status": "completed",
                    "billing_status": "settled",
                    "result": {"videos": [{"url": "https://cdn.orvado.dev/out.mp4"}]},
                }
            ),
            FakeResponse(content=b"MP4BYTES", headers={"content-type": "video/mp4"}),
        ]

        result = OrvadoVideo().execute(
            {
                "prompt": "Slow dolly shot of a ceramic cup",
                "model": "kling-4.0",
                "duration": 5,
                "resolution": "720p",
                "aspect_ratio": "16:9",
                "job_path": str(job_file),
                "output_path": str(out),
            }
        )

        assert result.success is True, result.error
        assert out.read_bytes() == b"MP4BYTES"
        assert result.data["provider"] == "orvado"
        assert result.data["model"] == "kling-4.0"
        assert result.data["task_id"] == "at_task/1"
        assert result.data["billing_status"] == "settled"
        assert result.cost_usd == pytest.approx(0.535)

        post_call = fake_requests.calls["post"][0]
        assert post_call["url"] == "https://orvado.dev/v1/async/videos"
        assert post_call["headers"]["Authorization"] == "Bearer orvado-test-key"
        assert post_call["headers"]["Idempotency-Key"].startswith("openmontage-")
        assert post_call["json"] == {
            "model": "kling-4.0",
            "prompt": "Slow dolly shot of a ceramic cup",
            "duration": 5,
            "resolution": "720p",
            "aspect_ratio": "16:9",
        }
        # Task IDs with slashes must be percent-encoded in the poll path.
        assert fake_requests.calls["get"][0]["url"] == (
            "https://orvado.dev/v1/async/videos/at_task%2F1"
        )
        saved_job = json.loads(job_file.read_text(encoding="utf-8"))
        assert saved_job["task_id"] == "at_task/1"
        assert saved_job["tool"] == "orvado_video"

    def test_immediate_completed_submit_skips_polling(self, fake_requests, tmp_path):
        out = tmp_path / "fast.mp4"
        fake_requests.queues["post"] = [
            FakeResponse(
                {
                    "id": "at_fast",
                    "model": "kling-4.0",
                    "status": "completed",
                    "billing_status": "settled",
                    "result": {"videos": [{"url": "https://cdn.orvado.dev/fast.mp4"}]},
                }
            )
        ]
        fake_requests.queues["get"] = [FakeResponse(content=b"FASTMP4")]

        result = OrvadoVideo().execute(
            {"prompt": "sunset over mountains", "output_path": str(out)}
        )

        assert result.success is True, result.error
        assert out.read_bytes() == b"FASTMP4"
        assert len(fake_requests.calls["get"]) == 1
        assert fake_requests.calls["get"][0]["url"] == "https://cdn.orvado.dev/fast.mp4"

    def test_resume_job_skips_post_and_polls_existing_task(self, fake_requests, tmp_path):
        out = tmp_path / "resumed.mp4"
        fake_requests.queues["get"] = [
            FakeResponse(
                {
                    "id": "at_existing",
                    "model": "seedance-2.6",
                    "status": "completed",
                    "billing_status": "settled",
                    "result": {"videos": [{"url": "https://cdn.orvado.dev/resumed.mp4"}]},
                }
            ),
            FakeResponse(content=b"RESUMED"),
        ]

        result = OrvadoVideo().execute(
            {
                "prompt": "ignored on resume",
                "resume_job": {
                    "task_id": "at_existing",
                    "model": "seedance-2.6",
                    "operation": "text_to_video",
                    "estimated_cost_usd": 1.11,
                },
                "output_path": str(out),
            }
        )

        assert result.success is True, result.error
        assert not fake_requests.calls["post"]
        assert out.read_bytes() == b"RESUMED"
        assert result.data["task_id"] == "at_existing"
        assert result.cost_usd == pytest.approx(1.11)

    def test_poll_timeout_returns_resume_job_and_saves_checkpoint(self, fake_requests, tmp_path):
        job_file = tmp_path / "timeout_job.json"
        fake_requests.queues["post"] = [
            FakeResponse({"id": "at_slow", "model": "kling-4.0", "status": "queued"})
        ]
        fake_requests.queues["get"] = [
            FakeResponse({"id": "at_slow", "model": "kling-4.0", "status": "running"}),
        ]

        result = OrvadoVideo().execute(
            {
                "prompt": "slow clip",
                "poll_interval": 5.0,
                "poll_timeout": 5.0,
                "job_path": str(job_file),
                "output_path": str(tmp_path / "clip.mp4"),
            }
        )

        assert result.success is False
        assert result.cost_usd is None
        assert "at_slow" in (result.error or "")
        assert result.data["resume_job"]["task_id"] == "at_slow"
        assert json.loads(job_file.read_text(encoding="utf-8"))["task_id"] == "at_slow"

    @pytest.mark.parametrize(
        "status",
        ["failed", "cancelled", "submission_unknown", "reconciliation_required"],
    )
    def test_terminal_failure_statuses_surface_error(self, fake_requests, tmp_path, status):
        fake_requests.queues["post"] = [
            FakeResponse({"id": "at_err", "model": "kling-4.0", "status": "queued"})
        ]
        fake_requests.queues["get"] = [
            FakeResponse(
                {
                    "id": "at_err",
                    "model": "kling-4.0",
                    "status": status,
                    "error": {"code": "upstream_error", "message": "provider rejected prompt"},
                }
            )
        ]

        result = OrvadoVideo().execute(
            {"prompt": "bad prompt", "output_path": str(tmp_path / "err.mp4")}
        )
        assert result.success is False
        assert "upstream_error" in (result.error or "")
        assert "provider rejected prompt" in (result.error or "")
        assert result.data["task_id"] == "at_err"

    def test_http_error_and_transient_poll_recovery(self, fake_requests, tmp_path):
        fake_requests.queues["post"] = [
            FakeResponse(
                {"error": {"code": "invalid_api_key", "message": "Unauthorized"}},
                status_code=401,
            )
        ]
        auth_fail = OrvadoVideo().execute(
            {"prompt": "p", "output_path": str(tmp_path / "a.mp4")}
        )
        assert auth_fail.success is False
        assert "401" in (auth_fail.error or "")
        assert "Unauthorized" in (auth_fail.error or "")

        out = tmp_path / "recovered.mp4"
        fake_requests.queues["post"] = [
            FakeResponse({"id": "at_retry", "model": "kling-4.0", "status": "queued"})
        ]
        fake_requests.queues["get"] = [
            ConnectionError("temporary reset"),
            FakeResponse({"error": {"message": "gateway busy"}}, status_code=503),
            FakeResponse(
                {
                    "id": "at_retry",
                    "model": "kling-4.0",
                    "status": "completed",
                    "result": {"videos": [{"url": "https://cdn.orvado.dev/ok.mp4"}]},
                }
            ),
            FakeResponse(content=b"OKMP4"),
        ]
        recovered = OrvadoVideo().execute({"prompt": "p", "output_path": str(out)})
        assert recovered.success is True, recovered.error
        assert out.read_bytes() == b"OKMP4"

    def test_base_url_override_and_custom_idempotency_key(
        self, fake_requests, monkeypatch, tmp_path
    ):
        monkeypatch.setenv("ORVADO_BASE_URL", "https://proxy.orvado.example/v1/")
        fake_requests.queues["post"] = [
            FakeResponse(
                {
                    "id": "at_custom",
                    "model": "magi-2",
                    "status": "completed",
                    "result": {"videos": [{"url": "https://cdn.orvado.dev/m.mp4"}]},
                }
            )
        ]
        fake_requests.queues["get"] = [FakeResponse(content=b"MAGI")]

        result = OrvadoVideo().execute(
            {
                "prompt": "kinetic typography",
                "model": "magi-2",
                "duration": 6,
                "resolution": "1080p",
                "reference_video_urls": ["https://cdn.example.com/ref.mp4"],
                "idempotency_key": "custom-idem-42",
                "output_path": str(tmp_path / "magi.mp4"),
            }
        )
        assert result.success is True, result.error
        post = fake_requests.calls["post"][0]
        assert post["url"] == "https://proxy.orvado.example/v1/async/videos"
        assert post["headers"]["Idempotency-Key"] == "custom-idem-42"
        assert post["json"]["content"] == [
            {
                "type": "video_url",
                "video_url": {"url": "https://cdn.example.com/ref.mp4"},
                "role": "reference_video",
            }
        ]

    def test_dry_run_makes_no_http_calls(self, fake_requests):
        result = OrvadoVideo().execute(
            {"prompt": "dry run check", "model": "kling-4.0", "duration": 5, "dry_run": True}
        )
        assert result.success is True
        assert result.cost_usd == 0.0
        assert result.data["dry_run"] is True
        assert result.data["estimated_cost_usd"] == pytest.approx(0.535)
        assert not fake_requests.calls["post"]
        assert not fake_requests.calls["get"]


class TestOrvadoImageExecute:
    def test_generate_images_from_url_and_multi_output(self, fake_requests, tmp_path):
        out = tmp_path / "frame.png"
        fake_requests.queues["post"] = [
            FakeResponse(
                {
                    "data": [
                        {
                            "url": "https://cdn.orvado.dev/img1.png",
                            "revised_prompt": "clean studio",
                        },
                        {"url": "https://cdn.orvado.dev/img2.png"},
                    ]
                }
            )
        ]
        fake_requests.queues["get"] = [
            FakeResponse(content=b"PNG1"),
            FakeResponse(content=b"PNG2"),
        ]

        result = OrvadoImage().execute(
            {
                "prompt": "minimal ceramic mug",
                "model": "gpt-image-2.6-sunburst",
                "n": 2,
                "size": "2048x2048",
                "quality": "high",
                "output_path": str(out),
            }
        )

        assert result.success is True, result.error
        assert out.read_bytes() == b"PNG1"
        second = tmp_path / "frame_2.png"
        assert second.read_bytes() == b"PNG2"
        assert result.artifacts == [str(out), str(second)]
        assert result.cost_usd == pytest.approx(0.13)
        assert result.data["revised_prompts"] == ["clean studio"]

        post = fake_requests.calls["post"][0]
        assert post["url"] == "https://orvado.dev/v1/images/generations"
        assert post["headers"]["Authorization"] == "Bearer orvado-test-key"
        assert post["json"] == {
            "model": "gpt-image-2.6-sunburst",
            "prompt": "minimal ceramic mug",
            "n": 2,
            "response_format": "url",
            "size": "2048x2048",
            "quality": "high",
        }

    def test_generate_nano_banana_with_b64_json_response(self, fake_requests, tmp_path):
        out = tmp_path / "nb.png"
        raw = b"\x89PNG\r\n\x1a\nFAKEPNG"
        fake_requests.queues["post"] = [
            FakeResponse({"data": [{"b64_json": base64.b64encode(raw).decode("ascii")}]})
        ]

        result = OrvadoImage().execute(
            {
                "prompt": "perfume bottle on velvet",
                "model": "nano-banana-3",
                "aspect_ratio": "16:9",
                "resolution": "2K",
                "output_format": "png",
                "output_path": str(out),
            }
        )

        assert result.success is True, result.error
        assert out.read_bytes() == raw
        assert result.cost_usd == pytest.approx(0.03)
        assert not fake_requests.calls["get"]
        assert fake_requests.calls["post"][0]["json"] == {
            "model": "nano-banana-3",
            "prompt": "perfume bottle on velvet",
            "n": 1,
            "response_format": "url",
            "aspect_ratio": "16:9",
            "resolution": "2k",
            "output_format": "png",
        }

    def test_edit_images_sends_multipart_local_and_remote_references(
        self, fake_requests, tmp_path
    ):
        local_ref = tmp_path / "source.png"
        local_ref.write_bytes(b"LOCALPNG")
        out = tmp_path / "edited.png"

        fake_requests.queues["get"] = [
            FakeResponse(content=b"REMOTEJPG", headers={"content-type": "image/jpeg"}),
            FakeResponse(content=b"EDITEDPNG"),
        ]
        fake_requests.queues["post"] = [
            FakeResponse({"data": [{"url": "https://cdn.orvado.dev/edited.png"}]})
        ]

        result = OrvadoImage().execute(
            {
                "prompt": "add warm sunset lighting",
                "model": "nano-banana-2.1",
                "aspect_ratio": "4:3",
                "resolution": "1k",
                "image_paths": [str(local_ref)],
                "image_urls": ["https://cdn.example.com/ref.jpg"],
                "output_path": str(out),
            }
        )

        assert result.success is True, result.error
        assert out.read_bytes() == b"EDITEDPNG"
        post = fake_requests.calls["post"][0]
        assert post["url"] == "https://orvado.dev/v1/images/edits"
        assert post["data"]["model"] == "nano-banana-2.1"
        assert post["data"]["aspect_ratio"] == "4:3"
        assert post["data"]["resolution"] == "1k"
        assert [part[0] for part in post["files"]] == ["image[]", "image[]"]
        assert post["files"][0][1] == ("ref.jpg", b"REMOTEJPG", "image/jpeg")
        assert post["files"][1][1] == ("source.png", b"LOCALPNG", "image/png")

    def test_image_error_handling_and_dry_run(self, fake_requests, tmp_path):
        fake_requests.queues["post"] = [
            FakeResponse({"error": {"code": "rate_limited", "message": "slow down"}}, status_code=429)
        ]
        err = OrvadoImage().execute(
            {"prompt": "p", "output_path": str(tmp_path / "err.png")}
        )
        assert err.success is False
        assert "429" in (err.error or "")
        assert "rate_limited" in (err.error or "")

        fake_requests.queues["post"] = [FakeResponse({"data": []})]
        empty = OrvadoImage().execute(
            {"prompt": "p", "output_path": str(tmp_path / "empty.png")}
        )
        assert empty.success is False
        assert "did not include generated image data" in (empty.error or "")

        dry = OrvadoImage().execute(
            {"prompt": "p", "model": "gpt-image-2.5-sunburst", "dry_run": True}
        )
        assert dry.success is True
        assert dry.data["cost_status"] == "quote_required"
        assert dry.data["estimated_cost_usd"] is None
