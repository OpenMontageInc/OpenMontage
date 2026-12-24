"""Network-free Pixel Router tool and selector contracts."""

import json
from copy import deepcopy
from unittest.mock import Mock
from uuid import UUID

import pytest
import requests

from tools.base_tool import ToolStatus
from tools.graphics.image_selector import ImageSelector
from tools.graphics.pixelrouter_image import PixelRouterImage
from tools.video.pixelrouter_video import PixelRouterVideo
from tools.video.video_selector import VideoSelector

KEY = "pr_live_" + "a" * 64
IMAGE = "bytedance/seedream-5-5"
VIDEO = "alibaba/wan-3-0-video"
JOB = "live_12345678-1234-4567-8111-123456789012"
FRAME = "https://cdn.example.org/frame.jpg"
OUTPUT = "https://cdn.example.org/result?private=signature"
FUNDS = {"sandbox": False, "available_usd": 2, "key_remaining_usd": 1, "frozen": False}


def quote(kind="image", model=IMAGE, price=0.04):
    return {"sandbox": False, "type": kind, "model": model, "cost_usd": price}


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("PIXEL_ROUTER_LIVE_KEY", KEY)
    monkeypatch.setenv("PIXEL_ROUTER_IMAGE_MAX_USD", "0.25")
    monkeypatch.setenv("PIXEL_ROUTER_VIDEO_MAX_USD", "1")
    calls, replies = [], []

    def request(method, url, **kwargs):
        assert url.startswith("https://pixelrouter.ai/v1/")
        assert kwargs["headers"]["Authorization"] == "Bearer " + KEY
        assert kwargs["allow_redirects"] is False
        calls.append((method, url.split("/v1/")[1], deepcopy(kwargs)))
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return Mock(status_code=reply if isinstance(reply, int) else 200, json=lambda: reply)

    monkeypatch.setattr(requests, "request", request)
    return calls, replies


def test_registry_status_and_offline_estimation(api, isolated_tool_registry, monkeypatch):
    names = isolated_tool_registry.discover()
    assert {"pixelrouter_image", "pixelrouter_video"} <= set(names)
    for medium in ("image", "video"):
        tool = isolated_tool_registry.get("pixelrouter_" + medium)
        assert tool.get_status() == ToolStatus.AVAILABLE
        assert tool.get_info()["capability"] == medium + "_generation"
        assert tool.get_info()["resource_profile"]["network_required"]
        assert tool.dry_run({})["cost_status"] == "quote_required"
    monkeypatch.setenv("PIXEL_ROUTER_IMAGE_MAX_USD", "nan")
    assert PixelRouterImage().get_status() == ToolStatus.UNAVAILABLE
    assert PixelRouterVideo().get_status() == ToolStatus.AVAILABLE
    monkeypatch.setenv("PIXEL_ROUTER_LIVE_KEY", "pr_test_" + "0" * 48)
    assert PixelRouterVideo().get_status() == ToolStatus.UNAVAILABLE
    assert not api[0]


@pytest.mark.parametrize(
    "selector,provider,model,extra,expected",
    [
        (
            ImageSelector,
            PixelRouterImage,
            IMAGE,
            {"generation_mode": "edit", "image_urls": [FRAME], "resolution": "2K"},
            {"reference_images": [FRAME], "resolution": "2k"},
        ),
        (
            VideoSelector,
            PixelRouterVideo,
            VIDEO,
            {
                "reference_image_url": FRAME,
                "last_image_url": FRAME,
                "duration": "5",
                "aspect_ratio": "9:16",
            },
            {"first_frame": FRAME, "last_frame": FRAME, "duration": 5},
        ),
        (
            VideoSelector,
            PixelRouterVideo,
            VIDEO,
            {
                "operation": "reference_to_video",
                "reference_image_urls": [FRAME],
                "reference_audio_urls": ["https://cdn.example.org/song.mp3"],
            },
            {"reference_images": [FRAME], "reference_audio": ["https://cdn.example.org/song.mp3"]},
        ),
    ],
)
def test_selector_routes_and_quotes_only(api, monkeypatch, selector, provider, model, extra, expected):
    tool = provider()
    calls, replies = api
    replies.append(quote(tool.kind, model))
    route = selector()
    monkeypatch.setattr(route, "_providers", lambda: [tool])
    result = route.execute(
        dict(
            prompt="A lake",
            preferred_tool=tool.name,
            model=model,
            quote_only=True,
            max_cost=0.1,
            **extra,
        )
    )
    assert result.success, result.error
    assert result.data["selected_provider"] == "pixelrouter"
    assert result.data["quote_usd"] == 0.04 and result.cost_usd == 0
    assert len(calls) == 1 and calls[0][1] == "quotes"
    assert calls[0][2]["json"] == dict(
        prompt="A lake",
        type=tool.kind,
        model=model,
        max_cost=0.1,
        **expected,
    )


def test_auto_pins_price_and_downloads_without_credentials(api, monkeypatch, tmp_path):
    calls, replies = api
    replies.extend([quote(), quote(), FUNDS, dict(quote(), id=JOB, status="completed", output=OUTPUT)])
    download = Mock(return_value=Mock(content=b"image bytes"))
    monkeypatch.setattr(requests, "get", download)
    path = tmp_path / "test.png"
    result = PixelRouterImage().execute({"prompt": "A lake", "output_path": str(path), "max_cost": 4})
    assert result.success and result.cost_usd == 0.04 and result.model == IMAGE
    assert result.artifacts == [str(path)] and path.read_bytes() == b"image bytes"
    assert [c[1] for c in calls] == ["quotes", "quotes", "balance", "generations"]
    assert calls[0][2]["json"]["model"] == "auto"
    assert calls[0][2]["json"]["max_cost"] == 0.25
    assert calls[1][2]["json"]["model"] == IMAGE
    assert calls[-1][2]["json"] == dict(calls[1][2]["json"], max_cost=0.04)
    assert UUID(calls[-1][2]["headers"]["Idempotency-Key"]).version == 4
    download.assert_called_once_with(OUTPUT, timeout=120)
    assert "signature" not in str(result)


def test_resume_with_get_only_after_timeout(api, monkeypatch, tmp_path):
    calls, replies = api
    q = quote("video", VIDEO, 0.4)
    job = dict(q, id=JOB, status="unknown", retry_after_seconds=8)
    replies.extend([q, FUNDS, job, dict(job, status="completed", output=OUTPUT)])
    checkpoint = tmp_path / "job.json"
    tool = PixelRouterVideo()
    result = tool.execute(
        {
            "prompt": "A lake",
            "duration": 5,
            "model": VIDEO,
            "job_path": str(checkpoint),
            "poll_timeout": 1,
        }
    )
    assert not result.success and "resume_job" in result.error
    saved = json.loads(checkpoint.read_text())
    assert (
        saved
        == result.data["resume_job"]
        == {
            "provider": "pixelrouter",
            "type": "video",
            "model": VIDEO,
            "id": JOB,
            "quote_usd": 0.4,
        }
    )
    assert not PixelRouterImage().execute({"resume_job": saved}).success
    assert not tool.execute({"resume_job": dict(saved, id="../balance")}).success
    assert not tool.execute({"resume_job": {}, "prompt": "Don't regenerate"}).success
    monkeypatch.setattr(requests, "get", Mock(return_value=Mock(content=b"movie bytes")))
    result = tool.execute({"resume_job": saved, "output_path": str(tmp_path / "clip.mp4")})
    assert result.success and result.cost_usd == result.data["receipt_cost_usd"] == 0.4
    assert [(m, path) for m, path, _ in calls] == [
        ("POST", "quotes"),
        ("GET", "balance"),
        ("POST", "generations"),
        ("GET", "generations/" + JOB),
    ]


@pytest.mark.parametrize(
    "reply",
    [
        [quote(price=0.3)],
        [quote(price=float("nan"))],
        [quote(model=VIDEO)],
        [dict(quote(), sandbox=True)],
        [quote(), dict(FUNDS, frozen=True)],
        [quote(), dict(FUNDS, key_remaining_usd=0)],
        [quote(), dict(FUNDS, available_usd=0)],
        [401],
        [402],
        [422],
    ],
)
def test_declines_before_submitting(api, reply):
    calls, replies = api
    replies.extend(reply)
    assert not PixelRouterImage().execute({"prompt": "A lake", "model": IMAGE}).success
    assert all(c[1] != "generations" for c in calls)


@pytest.mark.parametrize(
    "reply",
    [
        requests.Timeout(KEY),
        503,
        dict(quote(), id=JOB, status="failed", error=KEY),
        dict(quote(), id=JOB, status="completed", output="http://localhost/result"),
    ],
)
def test_no_paid_retry_or_sensitive_errors(api, reply):
    calls, replies = api
    replies.extend([quote(), FUNDS, reply])
    result = PixelRouterImage().execute({"prompt": "A lake", "model": IMAGE})
    assert not result.success and KEY not in str(result)
    assert [c[1] for c in calls].count("generations") == 1


@pytest.mark.parametrize(
    "tool,inputs",
    [
        (PixelRouterImage, {"generation_mode": "edit"}),
        (PixelRouterImage, {"image_path": "/private/local.png"}),
        (PixelRouterImage, {"image_urls": ["https://127.0.0.1/photo.jpg"]}),
        (PixelRouterVideo, {"reference_image_path": "/private/local.png"}),
        (PixelRouterVideo, {"last_image_url": FRAME}),
        (PixelRouterVideo, {"operation": "reference_to_video"}),
        (PixelRouterVideo, {"duration": 61}),
    ],
)
def test_invalid_controls_never_reach_api(api, tool, inputs):
    assert not tool().execute({"prompt": "A lake", **inputs}).success
    assert not api[0]


def test_poll_obeys_delay_without_repeating_the_submission(api, monkeypatch, tmp_path):
    calls, replies = api
    q = quote("video", VIDEO, 0.32)
    pending = dict(q, id=JOB, status="pending", retry_after_seconds=7)
    replies.extend([q, FUNDS, pending, dict(pending, status="completed", output=OUTPUT)])
    monkeypatch.setattr(requests, "get", Mock(return_value=Mock(content=b"movie bytes")))
    pause = Mock()
    monkeypatch.setattr("tools._pixelrouter.time.sleep", pause)
    result = PixelRouterVideo().execute(
        {
            "prompt": "A lake",
            "model": VIDEO,
            "output_path": str(tmp_path / "shot.mp4"),
        }
    )
    pause.assert_called_once_with(7)
    assert result.success and result.cost_usd == 0.32
    assert [c[1] for c in calls] == ["quotes", "balance", "generations", "generations/" + JOB]


def test_auto_requote_honors_lower_request_limit(api):
    calls, replies = api
    replies.extend([quote(price=0.04), quote(price=0.06)])
    result = PixelRouterImage().execute({"prompt": "A lake", "max_cost": 0.05})
    assert not result.success
    assert [c[1] for c in calls] == ["quotes", "quotes"]
    assert all(c[2]["json"]["max_cost"] == 0.05 for c in calls)
