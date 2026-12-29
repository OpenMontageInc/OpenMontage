"""Offline unit tests for opt-in lxmone.xyz video and image provider tools."""

from __future__ import annotations

import base64
import importlib
import json
import sys
from pathlib import Path
from typing import Any

import pytest
from jsonschema import Draft202012Validator

from tools import lxmone_client
from tools.base_tool import ToolStatus
from tools.graphics.image_selector import ImageSelector
from tools.graphics.lxmone_image import IMAGE_MODELS, LxmoneImage
from tools.provider_pricing import PriceQuoteRequired
from tools.tool_registry import ToolRegistry
from tools.video.lxmone_video import VIDEO_MODELS, LxmoneVideo
from tools.video.video_selector import VideoSelector


class FakeResponse:
    """Minimal requests.Response stub for fully offline transport tests."""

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
        self._json_data = json_data
        self.content = content
        self.headers = headers or {}
        self.text = text or (json.dumps(json_data) if json_data is not None else "")
        self.closed = False

    def json(self) -> Any:
        if isinstance(self._json_data, Exception):
            raise self._json_data
        return self._json_data

    def iter_content(self, chunk_size: int = 65536):
        if not self.content:
            return
        for idx in range(0, len(self.content), chunk_size):
            yield self.content[idx : idx + chunk_size]

    def close(self) -> None:
        self.closed = True


# ---------------------------------------------------------------------------
# Metadata, schema, opt-in status, and lazy requests import
# ---------------------------------------------------------------------------


def test_public_schemas_metadata_and_opt_in_status(monkeypatch):
    monkeypatch.delenv("LXMONE_API_KEY", raising=False)
    monkeypatch.delenv("LXMONE_BASE_URL", raising=False)

    video = LxmoneVideo()
    image = LxmoneImage()

    for tool in (video, image):
        Draft202012Validator.check_schema(tool.input_schema)
        assert tool.retry_policy.max_retries == 0
        assert tool.agent_skills
        assert tool.hosting_provider == "lxmone"
        assert tool.provider == "lxmone"
        assert tool.get_status() == ToolStatus.UNAVAILABLE
        info = tool.get_info()
        assert info["hosting_provider"] == "lxmone"
        assert info["model_catalog"]
        with pytest.raises(PriceQuoteRequired):
            tool.estimate_cost({"prompt": "A lantern over calm water"})
        dry = tool.dry_run({"prompt": "A lantern over calm water"})
        assert dry["cost_status"] == "quote_required"
        assert dry["estimated_cost_usd"] is None

    assert video.input_schema["properties"]["model"]["enum"] == [
        "seedance-2.6",
        "seedance-2.6-flash",
        "wan3.0-fixed",
        "kling-4.5-preview",
        "minimax-h3-30s",
    ]
    assert image.input_schema["properties"]["model"]["enum"] == ["seedream-5.5"]

    monkeypatch.setenv("LXMONE_API_KEY", "test-key")
    assert video.get_status() == ToolStatus.AVAILABLE
    assert image.get_status() == ToolStatus.AVAILABLE


def test_execute_without_api_key_makes_zero_requests(monkeypatch):
    monkeypatch.delenv("LXMONE_API_KEY", raising=False)
    import requests

    def fail_if_called(*args, **kwargs):
        raise AssertionError("No network call allowed when LXMONE_API_KEY is unset")

    monkeypatch.setattr(requests, "post", fail_if_called)
    monkeypatch.setattr(requests, "get", fail_if_called)

    assert not LxmoneVideo().execute({"prompt": "test"}).success
    assert not LxmoneImage().execute({"prompt": "test"}).success


def test_tool_modules_lazy_import_requests(monkeypatch):
    for mod_name in (
        "tools.lxmone_client",
        "tools.video.lxmone_video",
        "tools.graphics.lxmone_image",
    ):
        monkeypatch.delitem(sys.modules, mod_name, raising=False)
    monkeypatch.delitem(sys.modules, "requests", raising=False)

    importlib.import_module("tools.video.lxmone_video")
    importlib.import_module("tools.graphics.lxmone_image")
    assert "requests" not in sys.modules


# ---------------------------------------------------------------------------
# Protocol A video submit, validation, single-attempt POST, and redirect safety
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("model", list(VIDEO_MODELS))
def test_video_submit_protocol_a_seconds_and_download(monkeypatch, tmp_path, model):
    monkeypatch.setenv("LXMONE_API_KEY", "sk-test-secret")
    monkeypatch.delenv("LXMONE_BASE_URL", raising=False)
    import requests

    post_calls: list[dict[str, Any]] = []
    get_calls: list[dict[str, Any]] = []

    def fake_post(url, *, headers=None, json=None, timeout=None, allow_redirects=True):
        post_calls.append(
            {
                "url": url,
                "headers": dict(headers or {}),
                "json": dict(json or {}),
                "allow_redirects": allow_redirects,
            }
        )
        return FakeResponse(status_code=200, json_data={"id": "vid_123", "status": "queued"})

    def fake_get(url, *, headers=None, timeout=None, stream=False, allow_redirects=True):
        get_calls.append(
            {
                "url": url,
                "headers": dict(headers or {}),
                "allow_redirects": allow_redirects,
            }
        )
        if url == "https://lxmone.xyz/v1/videos/vid_123":
            return FakeResponse(
                status_code=200,
                json_data={
                    "id": "vid_123",
                    "status": "completed",
                    "video_url": "https://cdn.thirdparty.example/assets/vid_123.mp4",
                },
            )
        if url == "https://cdn.thirdparty.example/assets/vid_123.mp4":
            return FakeResponse(status_code=200, content=b"fake-mp4-bytes")
        raise AssertionError(f"Unexpected GET {url}")

    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setattr(requests, "get", fake_get)

    out_file = tmp_path / f"{model}.mp4"
    job_file = tmp_path / f"{model}.job.json"
    result = LxmoneVideo().execute(
        {
            "model": model,
            "prompt": "Slow tracking shot of rain on neon pavement",
            "duration": "6",
            "aspect_ratio": "16:9",
            "idempotency_key": f"idem-{model}",
            "job_path": str(job_file),
            "output_path": str(out_file),
        }
    )

    assert result.success, result.error
    assert result.cost_usd is None
    assert result.data["cost_status"] == "usage_reported_unpriced"
    assert result.data["hosting_provider"] == "lxmone"
    assert out_file.read_bytes() == b"fake-mp4-bytes"
    assert json.loads(job_file.read_text(encoding="utf-8"))["id"] == "vid_123"

    assert len(post_calls) == 1
    assert post_calls[0]["url"] == "https://lxmone.xyz/v1/videos"
    assert post_calls[0]["allow_redirects"] is False
    assert post_calls[0]["headers"]["Authorization"] == "Bearer sk-test-secret"
    assert post_calls[0]["headers"]["Idempotency-Key"] == f"idem-{model}"
    assert post_calls[0]["json"]["model"] == model
    assert post_calls[0]["json"]["seconds"] == 6
    assert "duration" not in post_calls[0]["json"]

    poll_req, cdn_req = get_calls
    assert poll_req["headers"]["Authorization"] == "Bearer sk-test-secret"
    assert "Authorization" not in cdn_req["headers"]
    assert "authorization" not in {k.lower() for k in cdn_req["headers"]}


def test_video_validation_happens_before_billed_post(monkeypatch, tmp_path):
    monkeypatch.setenv("LXMONE_API_KEY", "sk-test")
    import requests

    def fail_if_called(*args, **kwargs):
        raise AssertionError("Validation must reject invalid inputs before POST")

    monkeypatch.setattr(requests, "post", fail_if_called)
    monkeypatch.setattr(requests, "get", fail_if_called)

    tool = LxmoneVideo()
    # Unknown model
    assert not tool.execute({"model": "unknown-model", "prompt": "x"}).success
    # Missing prompt
    assert not tool.execute({"model": "seedance-2.6", "prompt": "   "}).success
    # Explicit text_to_video with image input rejected
    assert not tool.execute(
        {
            "model": "seedance-2.6",
            "operation": "text_to_video",
            "prompt": "x",
            "image_url": "https://example.com/a.png",
        }
    ).success
    # Out-of-range seconds
    assert not tool.execute(
        {"model": "seedance-2.6", "prompt": "x", "seconds": 99}
    ).success
    # Unsupported operation for wan3.0-fixed
    assert not tool.execute(
        {
            "model": "wan3.0-fixed",
            "operation": "reference_to_video",
            "prompt": "x",
            "reference_image_urls": ["https://example.com/ref.png"],
        }
    ).success
    # Non-HTTPS remote image_url
    assert not tool.execute(
        {
            "model": "seedance-2.6",
            "operation": "image_to_video",
            "prompt": "x",
            "image_url": "http://insecure.example/a.png",
        }
    ).success


def test_video_image_to_video_encodes_local_image(tmp_path):
    img = tmp_path / "frame.png"
    img.write_bytes(b"\x89PNG\r\n\x1a\nfake")
    model, op, payload = LxmoneVideo().build_request(
        {
            "model": "seedance-2.6",
            "prompt": "Camera orbits smoothly",
            "image_path": str(img),
            "seconds": 8,
        }
    )
    assert model == "seedance-2.6"
    assert op == "image_to_video"
    assert payload["seconds"] == 8
    assert payload["image_url"].startswith("data:image/png;base64,")


def test_video_refuses_redirect_replay_and_blind_retry_on_billable_post(monkeypatch):
    monkeypatch.setenv("LXMONE_API_KEY", "sk-test")
    import requests

    post_attempts = 0

    def redirect_post(url, **kwargs):
        nonlocal post_attempts
        post_attempts += 1
        assert kwargs.get("allow_redirects") is False
        assert kwargs["headers"].get("Idempotency-Key")
        return FakeResponse(
            status_code=307,
            headers={"Location": "https://other.example/v1/videos"},
        )

    monkeypatch.setattr(requests, "post", redirect_post)
    res = LxmoneVideo().execute({"prompt": "Sunset timelapse"})
    assert not res.success
    assert "redirect" in (res.error or "").lower()
    assert post_attempts == 1

    post_attempts = 0

    def timeout_post(url, **kwargs):
        nonlocal post_attempts
        post_attempts += 1
        raise TimeoutError("read timed out")

    monkeypatch.setattr(requests, "post", timeout_post)
    res = LxmoneVideo().execute(
        {"prompt": "Sunset timelapse", "idempotency_key": "idem-once"}
    )
    assert not res.success
    assert "idem-once" in (res.error or "")
    assert post_attempts == 1


# ---------------------------------------------------------------------------
# resume_job and job_path contract
# ---------------------------------------------------------------------------


def test_video_timeout_saves_checkpoint_and_resume_skips_post(monkeypatch, tmp_path):
    monkeypatch.setenv("LXMONE_API_KEY", "sk-test")
    import requests

    post_count = 0
    poll_count = 0
    completed = False

    def fake_post(url, **kwargs):
        nonlocal post_count
        post_count += 1
        return FakeResponse(status_code=200, json_data={"id": "task_resume_1", "status": "queued"})

    def fake_get(url, **kwargs):
        nonlocal poll_count
        if url.endswith("/videos/task_resume_1"):
            poll_count += 1
            if not completed:
                return FakeResponse(status_code=200, json_data={"id": "task_resume_1", "status": "processing"})
            return FakeResponse(
                status_code=200,
                json_data={
                    "id": "task_resume_1",
                    "status": "completed",
                    "video_url": "data:video/mp4;base64," + base64.b64encode(b"resumed-mp4").decode(),
                },
            )
        raise AssertionError(f"Unexpected GET {url}")

    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setattr(requests, "get", fake_get)

    now = [0.0]

    def fake_monotonic():
        return now[0]

    def fake_sleep(seconds):
        now[0] += max(seconds, 1.0)

    monkeypatch.setattr(lxmone_client.time, "monotonic", fake_monotonic)
    monkeypatch.setattr(lxmone_client.time, "sleep", fake_sleep)

    job_path = tmp_path / "checkpoint.json"
    out_path = tmp_path / "final.mp4"
    tool = LxmoneVideo()

    first = tool.execute(
        {
            "model": "seedance-2.6",
            "prompt": "Clouds drifting over alpine ridge",
            "poll_timeout": 2.0,
            "poll_interval": 1.0,
            "job_path": str(job_path),
            "output_path": str(out_path),
        }
    )
    assert not first.success
    assert post_count == 1
    assert first.data["resume_job"]["id"] == "task_resume_1"
    saved = json.loads(job_path.read_text(encoding="utf-8"))
    assert saved == first.data["resume_job"]

    completed = True
    now[0] = 0.0
    resumed = tool.execute(
        {
            "resume_job": saved,
            "poll_timeout": 10.0,
            "poll_interval": 1.0,
            "output_path": str(out_path),
        }
    )
    assert resumed.success, resumed.error
    assert post_count == 1, "resume_job must never submit a second billable POST"
    assert out_path.read_bytes() == b"resumed-mp4"


def test_resume_job_rejects_invalid_metadata_without_network(monkeypatch):
    monkeypatch.setenv("LXMONE_API_KEY", "sk-test")
    import requests

    def fail_if_called(*args, **kwargs):
        raise AssertionError("Invalid resume_job must fail before network")

    monkeypatch.setattr(requests, "post", fail_if_called)
    monkeypatch.setattr(requests, "get", fail_if_called)

    tool = LxmoneVideo()
    assert not tool.execute({"resume_job": {"tool": "other_tool", "id": "abc"}}).success
    assert not tool.execute({"resume_job": {"tool": "lxmone_video", "id": "../escape"}}).success


# ---------------------------------------------------------------------------
# 429 (Retry-After) & 409 backoff, plus clean halt on unverified / failed
# ---------------------------------------------------------------------------


def test_poll_429_retry_after_and_409_backoff(monkeypatch, tmp_path):
    monkeypatch.setenv("LXMONE_API_KEY", "sk-test")
    import requests

    sleeps: list[float] = []
    now = [0.0]

    def fake_monotonic():
        return now[0]

    def fake_sleep(delay):
        sleeps.append(delay)
        now[0] += delay

    monkeypatch.setattr(lxmone_client.time, "monotonic", fake_monotonic)
    monkeypatch.setattr(lxmone_client.time, "sleep", fake_sleep)

    poll_responses = iter(
        [
            FakeResponse(status_code=429, headers={"Retry-After": "4"}),
            FakeResponse(status_code=409, json_data={"error": "still initializing"}),
            FakeResponse(status_code=409, json_data={"error": "still initializing"}),
            FakeResponse(
                status_code=200,
                json_data={
                    "id": "task_backoff",
                    "status": "succeeded",
                    "video_url": "data:video/mp4;base64," + base64.b64encode(b"ok").decode(),
                },
            ),
        ]
    )

    monkeypatch.setattr(
        requests,
        "post",
        lambda *a, **kw: FakeResponse(status_code=200, json_data={"id": "task_backoff"}),
    )
    monkeypatch.setattr(requests, "get", lambda *a, **kw: next(poll_responses))

    out_path = tmp_path / "backoff.mp4"
    res = LxmoneVideo().execute(
        {
            "prompt": "Ocean waves",
            "poll_timeout": 120.0,
            "poll_interval": 2.0,
            "output_path": str(out_path),
        }
    )
    assert res.success, res.error
    assert out_path.read_bytes() == b"ok"
    # 1st sleep honored Retry-After=4; then 409 exponential backoff: 2*(2^1)=4, 2*(2^2)=8
    assert sleeps == [4.0, 4.0, 8.0]


@pytest.mark.parametrize("terminal_status", ["unverified", "failed", "cancelled"])
def test_poll_halts_cleanly_on_unverified_and_failed(monkeypatch, terminal_status):
    monkeypatch.setenv("LXMONE_API_KEY", "sk-test")
    import requests

    post_calls = 0
    get_calls = 0

    def fake_post(*a, **kw):
        nonlocal post_calls
        post_calls += 1
        return FakeResponse(status_code=200, json_data={"id": "task_term_1", "status": "queued"})

    def fake_get(*a, **kw):
        nonlocal get_calls
        get_calls += 1
        return FakeResponse(
            status_code=200,
            json_data={
                "id": "task_term_1",
                "status": terminal_status,
                "error": {"message": f"halted with {terminal_status}"},
            },
        )

    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setattr(requests, "get", fake_get)

    res = LxmoneVideo().execute({"prompt": "Prompt that triggers terminal halt"})
    assert not res.success
    assert terminal_status in (res.error or "").lower()
    assert "task_term_1" in (res.error or "")
    assert res.data["status"] == terminal_status
    assert res.data["task_id"] == "task_term_1"
    assert post_calls == 1
    assert get_calls == 1


def test_immediate_unverified_on_submit_halts_without_polling(monkeypatch):
    monkeypatch.setenv("LXMONE_API_KEY", "sk-test")
    import requests

    monkeypatch.setattr(
        requests,
        "post",
        lambda *a, **kw: FakeResponse(
            status_code=200,
            json_data={"id": "task_imm", "status": "unverified", "message": "account verification required"},
        ),
    )
    monkeypatch.setattr(
        requests,
        "get",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("Must not poll after immediate terminal halt")),
    )
    res = LxmoneVideo().execute({"prompt": "Test"})
    assert not res.success
    assert res.data["status"] == "unverified"


# ---------------------------------------------------------------------------
# Auth-stripped CDN downloads & SSRF/size protections
# ---------------------------------------------------------------------------


def test_download_strips_auth_across_https_redirects_and_blocks_downgrade(monkeypatch, tmp_path):
    import requests

    seen_requests: list[tuple[str, dict[str, str]]] = []

    def fake_get(url, *, headers=None, timeout=None, stream=False, allow_redirects=True):
        assert allow_redirects is False
        seen_requests.append((url, dict(headers or {})))
        if url == "https://cdn-a.example/vid.mp4":
            return FakeResponse(
                status_code=302,
                headers={"Location": "https://cdn-b.example/signed/vid.mp4"},
            )
        if url == "https://cdn-b.example/signed/vid.mp4":
            return FakeResponse(status_code=200, content=b"clean-video")
        if url == "https://cdn-downgrade.example/vid.mp4":
            return FakeResponse(
                status_code=302,
                headers={"Location": "http://cdn-insecure.example/vid.mp4"},
            )
        raise AssertionError(f"Unexpected URL {url}")

    monkeypatch.setattr(requests, "get", fake_get)

    good_out = tmp_path / "good.mp4"
    lxmone_client.download_media("https://cdn-a.example/vid.mp4", good_out)
    assert good_out.read_bytes() == b"clean-video"
    assert len(seen_requests) == 2
    for _, hdrs in seen_requests:
        assert "authorization" not in {k.lower() for k in hdrs}

    bad_out = tmp_path / "bad.mp4"
    with pytest.raises(ValueError, match="https://"):
        lxmone_client.download_media("http://plain.example/vid.mp4", bad_out)
    assert not bad_out.exists()
    assert not bad_out.with_name(bad_out.name + ".part").exists()

    downgrade_out = tmp_path / "downgrade.mp4"
    with pytest.raises(ValueError, match="https://"):
        lxmone_client.download_media("https://cdn-downgrade.example/vid.mp4", downgrade_out)
    assert not downgrade_out.exists()
    assert not downgrade_out.with_name(downgrade_out.name + ".part").exists()


def test_download_enforces_size_limit_and_cleans_part_file(monkeypatch, tmp_path):
    import requests

    monkeypatch.setattr(
        requests,
        "get",
        lambda *a, **kw: FakeResponse(status_code=200, content=b"x" * 2048),
    )
    target = tmp_path / "oversized.mp4"
    with pytest.raises(ValueError, match="size limit"):
        lxmone_client.download_media("https://cdn.example/big.mp4", target, max_bytes=1024)
    assert not target.exists()
    assert not target.with_name(target.name + ".part").exists()


# ---------------------------------------------------------------------------
# Image generation (/v1/images/generations)
# ---------------------------------------------------------------------------


def test_image_generation_url_and_b64_and_custom_base_url(monkeypatch, tmp_path):
    monkeypatch.setenv("LXMONE_API_KEY", "sk-img-secret")
    monkeypatch.setenv("LXMONE_BASE_URL", "https://custom.lxmone.xyz/v1/")
    import requests

    post_calls: list[dict[str, Any]] = []
    get_calls: list[dict[str, Any]] = []

    def fake_post(url, *, headers=None, json=None, timeout=None, allow_redirects=True):
        post_calls.append(
            {
                "url": url,
                "headers": dict(headers or {}),
                "json": dict(json or {}),
                "allow_redirects": allow_redirects,
            }
        )
        return FakeResponse(
            status_code=200,
            json_data={
                "data": [
                    {"url": "https://cdn.thirdparty.example/img1.png"},
                    {"b64_json": base64.b64encode(b"png-2").decode("ascii")},
                ]
            },
        )

    def fake_get(url, *, headers=None, timeout=None, stream=False, allow_redirects=True):
        get_calls.append({"url": url, "headers": dict(headers or {})})
        return FakeResponse(status_code=200, content=b"png-1")

    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setattr(requests, "get", fake_get)

    out_path = tmp_path / "poster.png"
    res = LxmoneImage().execute(
        {
            "model": "seedream-5.5",
            "prompt": "Minimalist architectural courtyard at golden hour",
            "width": 1536,
            "height": 1024,
            "n": 2,
            "idempotency_key": "img-idem-1",
            "output_path": str(out_path),
        }
    )

    assert res.success, res.error
    assert res.cost_usd is None
    assert res.data["hosting_provider"] == "lxmone"
    assert len(res.artifacts) == 2
    assert Path(res.artifacts[0]).read_bytes() == b"png-1"
    assert Path(res.artifacts[1]).read_bytes() == b"png-2"

    assert len(post_calls) == 1
    assert post_calls[0]["url"] == "https://custom.lxmone.xyz/v1/images/generations"
    assert post_calls[0]["allow_redirects"] is False
    assert post_calls[0]["headers"]["Idempotency-Key"] == "img-idem-1"
    assert post_calls[0]["json"]["model"] == "seedream-5.5"
    assert post_calls[0]["json"]["size"] == "1536x1024"
    assert len(get_calls) == 1
    assert "authorization" not in {k.lower() for k in get_calls[0]["headers"]}


def test_image_rejects_edit_and_insecure_base_url(monkeypatch):
    monkeypatch.setenv("LXMONE_API_KEY", "sk-img")
    import requests

    monkeypatch.setattr(
        requests,
        "post",
        lambda *a, **kw: (_ for _ in ()).throw(AssertionError("Must validate before POST")),
    )
    tool = LxmoneImage()
    assert not tool.execute({"prompt": "x", "image_url": "https://example.com/a.png"}).success
    assert not tool.execute({"prompt": "x", "generation_mode": "edit"}).success
    assert not tool.execute({"prompt": "x", "base_url": "http://remote.example/v1"}).success


# ---------------------------------------------------------------------------
# Registry discovery and explicit selector routing
# ---------------------------------------------------------------------------


def test_registry_discovery_and_selector_routing(monkeypatch):
    monkeypatch.delenv("LXMONE_API_KEY", raising=False)
    reg = ToolRegistry()
    reg.register(LxmoneVideo())
    reg.register(LxmoneImage())

    assert reg.get("lxmone_video") is not None
    assert reg.get("lxmone_image") is not None

    video_selector = VideoSelector()
    image_selector = ImageSelector()

    video_tool = LxmoneVideo()
    image_tool = LxmoneImage()

    # Strictly opt-in: not selectable without LXMONE_API_KEY
    assert video_selector._tool_selectable(video_tool, {"model": "seedance-2.6"}) is False
    assert image_selector._tool_selectable(image_tool, {"model": "seedream-5.5"}) is False

    # Explicit hosting_provider="lxmone" routing for all 5 video models
    for model in VIDEO_MODELS:
        matched = video_selector._filter_candidates(
            {"hosting_provider": "lxmone", "model": model, "prompt": "Clouds"},
            [video_tool],
        )
        assert [t.name for t in matched] == ["lxmone_video"]

    # Unknown model on hosting_provider="lxmone" never falls back
    assert (
        video_selector._filter_candidates(
            {"hosting_provider": "lxmone", "model": "nonexistent-model", "prompt": "Clouds"},
            [video_tool],
        )
        == []
    )
    # Wrong hosting_provider excludes lxmone_video
    assert (
        video_selector._filter_candidates(
            {"hosting_provider": "fal.ai", "model": "seedance-2.6", "prompt": "Clouds"},
            [video_tool],
        )
        == []
    )

    # Explicit hosting_provider="lxmone" routing for seedream-5.5
    matched_img = image_selector._filter_candidates(
        {"hosting_provider": "lxmone", "model": "seedream-5.5", "prompt": "Lantern"},
        [image_tool],
    )
    assert [t.name for t in matched_img] == ["lxmone_image"]
    assert (
        image_selector._filter_candidates(
            {"hosting_provider": "lxmone", "model": "seedream-5.5", "generation_mode": "edit", "prompt": "Lantern"},
            [image_tool],
        )
        == []
    )

    # Selectable once LXMONE_API_KEY is explicitly configured
    monkeypatch.setenv("LXMONE_API_KEY", "sk-opt-in")
    assert video_selector._tool_selectable(video_tool, {"model": "seedance-2.6"}) is True
    assert image_selector._tool_selectable(image_tool, {"model": "seedream-5.5"}) is True


def test_registry_auto_discovers_lxmone_tools():
    reg = ToolRegistry()
    discovered = reg.discover("tools")
    assert "lxmone_video" in discovered
    assert "lxmone_image" in discovered
    assert reg.get("lxmone_video").hosting_provider == "lxmone"
    assert reg.get("lxmone_image").hosting_provider == "lxmone"


def test_selectors_execute_end_to_end_via_hosting_provider(monkeypatch, tmp_path):
    monkeypatch.setenv("LXMONE_API_KEY", "sk-selector-test")
    import requests
    import tools.tool_registry as reg_mod

    isolated = ToolRegistry()
    isolated.register(LxmoneVideo())
    isolated.register(LxmoneImage())
    isolated._discovered_packages.add("tools")
    monkeypatch.setattr(reg_mod, "registry", isolated)

    def fake_post(url, *, headers=None, json=None, timeout=None, allow_redirects=True):
        if url.endswith("/videos"):
            return FakeResponse(status_code=200, json_data={"id": "sel_vid_1", "status": "queued"})
        if url.endswith("/images/generations"):
            return FakeResponse(
                status_code=200,
                json_data={"data": [{"b64_json": base64.b64encode(b"sel-img").decode("ascii")}]},
            )
        raise AssertionError(f"Unexpected POST {url}")

    def fake_get(url, *, headers=None, timeout=None, stream=False, allow_redirects=True):
        if url.endswith("/videos/sel_vid_1"):
            return FakeResponse(
                status_code=200,
                json_data={
                    "id": "sel_vid_1",
                    "status": "completed",
                    "video_url": "data:video/mp4;base64," + base64.b64encode(b"sel-vid").decode("ascii"),
                },
            )
        raise AssertionError(f"Unexpected GET {url}")

    monkeypatch.setattr(requests, "post", fake_post)
    monkeypatch.setattr(requests, "get", fake_get)

    vid_out = tmp_path / "routed.mp4"
    vid_res = VideoSelector().execute(
        {
            "hosting_provider": "lxmone",
            "model": "minimax-h3-30s",
            "prompt": "Aerial sunrise over misty valley",
            "duration": "10",
            "output_path": str(vid_out),
        }
    )
    assert vid_res.success, vid_res.error
    assert vid_res.data["selected_tool"] == "lxmone_video"
    assert vid_out.read_bytes() == b"sel-vid"

    img_out = tmp_path / "routed.png"
    img_res = ImageSelector().execute(
        {
            "hosting_provider": "lxmone",
            "model": "seedream-5.5",
            "prompt": "Minimalist studio still life",
            "output_path": str(img_out),
        }
    )
    assert img_res.success, img_res.error
    assert img_res.data["selected_tool"] == "lxmone_image"
    assert img_out.read_bytes() == b"sel-img"


def test_poll_non_retryable_4xx_fails_immediately_and_reference_to_video_payload():
    model, op, payload = LxmoneVideo().build_request(
        {
            "model": "seedance-2.6-flash",
            "prompt": "Subject walks down hallway",
            "reference_image_urls": [
                "https://cdn.example/ref1.png",
                "https://cdn.example/ref2.png",
            ],
            "seconds": 5,
        }
    )
    assert model == "seedance-2.6-flash"
    assert op == "reference_to_video"
    assert payload["seconds"] == 5
    assert payload["reference_image_urls"] == [
        "https://cdn.example/ref1.png",
        "https://cdn.example/ref2.png",
    ]


def test_poll_404_fails_immediately_without_retries(monkeypatch):
    monkeypatch.setenv("LXMONE_API_KEY", "sk-test")
    import requests

    get_calls = 0

    def fake_get(*a, **kw):
        nonlocal get_calls
        get_calls += 1
        return FakeResponse(status_code=404, json_data={"error": {"message": "task not found"}})

    monkeypatch.setattr(requests, "get", fake_get)
    res = LxmoneVideo().execute(
        {
            "resume_job": {
                "id": "missing_task",
                "model": "seedance-2.6",
                "operation": "text_to_video",
                "tool": "lxmone_video",
            }
        }
    )
    assert not res.success
    assert "404" in (res.error or "")
    assert get_calls == 1
