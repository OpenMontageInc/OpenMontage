"""Offline unit and contract tests for HotAPI video and image provider tools."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock

import pytest
from jsonschema import ValidationError

from tools import hotapi_media
from tools.base_tool import ToolStatus
from tools.graphics.hotapi_image import HotapiImage
from tools.provider_pricing import PriceQuoteRequired
from tools.provider_routing import filter_explicit_route
from tools.tool_registry import ToolRegistry
from tools.video.hotapi_video import HotapiVideo


class TestHotapiDiscoveryAndRouting:
    def test_registry_discovers_hotapi_tools(self) -> None:
        reg = ToolRegistry()
        reg.discover()
        video = reg.get("hotapi_video")
        image = reg.get("hotapi_image")
        assert isinstance(video, HotapiVideo)
        assert isinstance(image, HotapiImage)

        catalog = reg.capability_catalog()
        video_names = {entry["name"] for entry in catalog["video_generation"]}
        image_names = {entry["name"] for entry in catalog["image_generation"]}
        assert "hotapi_video" in video_names
        assert "hotapi_image" in image_names

        summary = reg.provider_menu_summary()
        assert summary is not None

    def test_filter_explicit_route_by_provider_and_model(self) -> None:
        video = HotapiVideo()
        image = HotapiImage()

        assert filter_explicit_route(
            {"preferred_provider": "hotapi", "model": "seedance-2.6-spicy"},
            [video],
        ) == [video]
        assert filter_explicit_route(
            {"model": "flashvsr-spicy", "operation": "video_upscale"},
            [video],
        ) == [video]
        assert filter_explicit_route(
            {"model": "seedream-5.5-spicy", "operation": "image_to_image"},
            [image],
        ) == [image]
        assert filter_explicit_route(
            {"model": "z-image-spicy-pro", "operation": "image_to_image"},
            [image],
        ) == []

    def test_availability_and_missing_key_fail_closed(self, monkeypatch) -> None:
        monkeypatch.delenv("HOTAPI_API_KEY", raising=False)
        video = HotapiVideo()
        image = HotapiImage()
        assert video.get_status() == ToolStatus.UNAVAILABLE
        assert image.get_status() == ToolStatus.UNAVAILABLE

        res = video.execute({"prompt": "test", "duration_seconds": 5})
        assert res.success is False
        assert res.cost_usd == 0.0
        assert "HOTAPI_API_KEY" in (res.error or "")

        monkeypatch.setenv("HOTAPI_API_KEY", "hk-test-key")
        assert video.get_status() == ToolStatus.AVAILABLE
        assert image.get_status() == ToolStatus.AVAILABLE

    def test_estimate_cost_raises_price_quote_required(self) -> None:
        with pytest.raises(PriceQuoteRequired):
            HotapiVideo().estimate_cost({"model": "seedance-2.6-spicy"})
        with pytest.raises(PriceQuoteRequired):
            HotapiImage().estimate_cost({"model": "seedream-5.5-spicy"})


class TestHotapiContracts:
    def test_all_declared_routes_have_contracts(self) -> None:
        for tool in (HotapiVideo(), HotapiImage()):
            info = tool.get_info()
            assert info["hosting_provider"] == "hotapi"
            assert set(info["model_catalog"]) == set(tool.models)
            for endpoint in tool.endpoints:
                assert endpoint in tool.contracts
                schema = tool.contracts[endpoint]["input_schema"]
                assert schema["type"] == "object"
                assert "properties" in schema

    def test_video_request_mapping_and_validation(self) -> None:
        tool = HotapiVideo()
        model, op, ep, payload = tool.build_request(
            {
                "model": "seedance-2.6-spicy",
                "prompt": "ocean waves at dusk",
                "duration": 5,
                "aspect_ratio": "16:9",
                "resolution": "1080p",
                "generate_audio": False,
            }
        )
        assert (model, op, ep) == (
            "seedance-2.6-spicy",
            "text_to_video",
            "seedance-2.6-spicy/text-to-video",
        )
        assert payload == {
            "prompt": "ocean waves at dusk",
            "duration_seconds": 5,
            "ratio": "16:9",
            "resolution": "1080p",
            "generate_audio": False,
        }

        with pytest.raises(ValidationError):
            tool.build_request({"model": "seedance-2.6-spicy", "prompt": "no duration"})

        with pytest.raises(ValidationError):
            tool.build_request(
                {
                    "model": "w3.0-spicy",
                    "prompt": "missing resolution",
                    "duration_seconds": 5,
                }
            )

    def test_image_request_mapping_and_validation(self) -> None:
        tool = HotapiImage()
        model, op, ep, payload = tool.build_request(
            {
                "model": "seedream-5.5-spicy",
                "prompt": "minimal architectural lamp",
                "image_urls": [
                    "https://example.com/a.png",
                    "https://example.com/b.png",
                ],
                "size": "2K",
            }
        )
        assert (model, op, ep) == (
            "seedream-5.5-spicy",
            "image_to_image",
            "seedream-5.5-spicy/image-edit",
        )
        assert payload["image"] == [
            "https://example.com/a.png",
            "https://example.com/b.png",
        ]

        with pytest.raises(ValueError, match="single source image"):
            tool.build_request(
                {
                    "model": "qwen-image-3.0-spicy",
                    "prompt": "edit",
                    "image_urls": [
                        "https://example.com/a.png",
                        "https://example.com/b.png",
                    ],
                }
            )

    def test_base_url_rejects_non_loopback_http(self, monkeypatch) -> None:
        monkeypatch.setenv("HOTAPI_BASE_URL", "http://example.com")
        with pytest.raises(ValueError, match="HOTAPI_BASE_URL"):
            hotapi_media._resolve_base_url()

        monkeypatch.setenv("HOTAPI_BASE_URL", "http://127.0.0.1:4000/")
        assert hotapi_media._resolve_base_url() == "http://127.0.0.1:4000"

    def test_extract_output_urls_prefers_primary_assets(self) -> None:
        urls = hotapi_media._extract_output_urls(
            {
                "assets": [
                    {"role": "video", "url": "https://cdn.hotapi.ai/out.mp4"},
                    {"role": "last_frame", "url": "https://cdn.hotapi.ai/last.jpg"},
                ]
            }
        )
        assert urls == ["https://cdn.hotapi.ai/out.mp4"]


class TestHotapiExecution:
    def test_video_submit_upload_checkpoint_poll_and_cost(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        monkeypatch.setenv("HOTAPI_API_KEY", "hk-test-key")
        monkeypatch.delenv("HOTAPI_BASE_URL", raising=False)

        img_file = tmp_path / "frame.png"
        img_file.write_bytes(b"\x89PNG\r\n\x1a\n")
        job_file = tmp_path / "job.json"
        out_file = tmp_path / "clip.mp4"

        calls: list[tuple[str, str, dict[str, Any]]] = []

        mock_upload_resp = MagicMock()
        mock_upload_resp.raise_for_status.return_value = None
        mock_upload_resp.json.return_value = {"url": "https://cdn.hotapi.ai/in.png"}
        monkeypatch.setattr(
            hotapi_media.requests, "post", lambda *a, **kw: mock_upload_resp
        )

        poll_responses = iter(
            [
                {"id": "task_123", "status": "processing"},
                {
                    "id": "task_123",
                    "status": "succeeded",
                    "actual_credits_cost": 1640,
                    "output": {"video_url": "https://cdn.hotapi.ai/out.mp4"},
                },
            ]
        )

        def fake_request_json(method, url, *, headers=None, **kwargs):
            calls.append((method, url, {"headers": headers, **kwargs}))
            if method == "POST":
                return {"id": "task_123", "status": "queued"}
            return next(poll_responses)

        def fake_download(url, path: Path) -> str:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"mp4-bytes")
            return str(path)

        monkeypatch.setattr(hotapi_media, "request_json", fake_request_json)
        monkeypatch.setattr(hotapi_media, "download", fake_download)
        monkeypatch.setattr(hotapi_media, "poll", lambda fetch, **kw: _run_poll(fetch))

        result = HotapiVideo().execute(
            {
                "model": "seedance-2.6-flash-spicy",
                "image_path": str(img_file),
                "prompt": "slow dolly forward",
                "duration_seconds": 10,
                "resolution": "720p",
                "job_path": str(job_file),
                "output_path": str(out_file),
            }
        )

        assert result.success is True
        assert result.cost_usd == pytest.approx(1.64)
        assert result.artifacts == [str(out_file)]
        assert out_file.read_bytes() == b"mp4-bytes"

        # Verify POST submission used Bearer auth and deterministic Idempotency-Key
        method, url, meta = calls[0]
        assert method == "POST"
        assert url == "https://api.hotapi.ai/v1/seedance-2.6-flash-spicy/image-to-video"
        assert meta["headers"]["Authorization"] == "Bearer hk-test-key"
        assert meta["headers"]["Idempotency-Key"].startswith("om-")
        assert meta["json"]["image_url"] == "https://cdn.hotapi.ai/in.png"

        saved = json.loads(job_file.read_text(encoding="utf-8"))
        assert saved["task_id"] == "task_123"
        assert saved["status"] == "succeeded"

    def test_resume_job_skips_post(self, monkeypatch, tmp_path: Path) -> None:
        monkeypatch.setenv("HOTAPI_API_KEY", "hk-test-key")
        out_file = tmp_path / "resumed.png"
        methods: list[str] = []

        def fake_request_json(method, url, *, headers=None, **kwargs):
            methods.append(method)
            assert method == "GET"
            assert url == "https://api.hotapi.ai/v1/tasks/task_resume"
            return {
                "id": "task_resume",
                "status": "succeeded",
                "estimated_credits_cost": 60,
                "output": {"image_url": "https://cdn.hotapi.ai/out.png"},
            }

        monkeypatch.setattr(hotapi_media, "request_json", fake_request_json)
        monkeypatch.setattr(hotapi_media, "download", lambda url, p: str(p))

        result = HotapiImage().execute(
            {
                "resume_job": {
                    "id": "task_resume",
                    "tool": "hotapi_image",
                    "model": "seedream-5.5-spicy",
                    "operation": "text_to_image",
                    "endpoint": "seedream-5.5-spicy/text-to-image",
                },
                "output_path": str(out_file),
            }
        )
        assert result.success is True
        assert result.cost_usd == pytest.approx(0.06)
        assert methods == ["GET"]

    def test_flashvsr_upscale_and_expired_status(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        monkeypatch.setenv("HOTAPI_API_KEY", "hk-test-key")

        monkeypatch.setattr(
            hotapi_media,
            "request_json",
            lambda method, url, **kw: (
                {"id": "task_exp", "status": "queued"}
                if method == "POST"
                else {"id": "task_exp", "status": "expired"}
            ),
        )

        result = HotapiVideo().execute(
            {
                "model": "flashvsr-spicy",
                "video_url": "https://example.com/in.mp4",
                "resolution": "4k",
                "output_path": str(tmp_path / "up.mp4"),
            }
        )
        assert result.success is False
        assert result.cost_usd == 0.0
        assert "expired" in (result.error or "").lower()
        assert result.data["resume_job"]["task_id"] == "task_exp"

    def test_failed_and_timeout_preserve_resume_job_with_zero_cost(
        self, monkeypatch, tmp_path: Path
    ) -> None:
        monkeypatch.setenv("HOTAPI_API_KEY", "hk-test-key")

        def fake_submit_then_fail(method, url, **kw):
            if method == "POST":
                return {"id": "task_fail", "status": "queued"}
            return {
                "id": "task_fail",
                "status": "failed",
                "error": {"code": "generation_failed", "message": "upstream error"},
            }

        monkeypatch.setattr(hotapi_media, "request_json", fake_submit_then_fail)
        failed = HotapiImage().execute(
            {
                "model": "z-image-spicy-pro",
                "prompt": "studio portrait",
                "output_path": str(tmp_path / "fail.png"),
            }
        )
        assert failed.success is False
        assert failed.cost_usd == 0.0
        assert failed.data["resume_job"]["id"] == "task_fail"

        def fake_submit_then_pending(method, url, **kw):
            if method == "POST":
                return {"id": "task_slow", "status": "queued"}
            return {"id": "task_slow", "status": "processing"}

        monkeypatch.setattr(hotapi_media, "request_json", fake_submit_then_pending)
        timed_out = HotapiImage().execute(
            {
                "model": "z-image-spicy-pro",
                "prompt": "studio portrait",
                "poll_timeout": 0.01,
                "poll_interval": 0.005,
                "output_path": str(tmp_path / "slow.png"),
            }
        )
        assert timed_out.success is False
        assert timed_out.cost_usd == 0.0
        assert timed_out.data["resume_job"]["id"] == "task_slow"


def _run_poll(fetch):
    while True:
        res = fetch()
        if str(res.get("status", "")).lower() in {"succeeded", "failed", "cancelled"}:
            return res
