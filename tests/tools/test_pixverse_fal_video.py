"""Offline routing and contract checks for PixVerse V7 on fal (no network)."""

import json

import pytest
from jsonschema import Draft202012Validator, ValidationError

from tools.video.pixverse_fal_video import PixVerseFalVideo
from tools.video.video_selector import VideoSelector


def test_public_schema_and_metadata():
    tool = PixVerseFalVideo()
    Draft202012Validator.check_schema(tool.input_schema)
    assert tool.agent_skills and tool.retry_policy.max_retries == 0
    assert tool.input_schema["properties"]["model"]["enum"] == ["pixverse-v7"]
    info = tool.get_info()
    assert info["hosting_provider"] == "fal.ai"
    assert info["model_catalog"]["pixverse-v7"]["verified_on"] == "2026-12-23"
    with pytest.raises(Exception):
        tool.estimate_cost({"model": "pixverse-v7", "prompt": "x"})


def test_text_to_video_routes_and_maps_audio():
    _, op, endpoint, payload = PixVerseFalVideo().build_request(
        {
            "prompt": "Two friends argue about pizza on a rooftop",
            "duration": 60,
            "resolution": "2k",
            "aspect_ratio": "9:16",
            "generate_audio": True,
        }
    )
    assert op == "text_to_video"
    assert endpoint == "pixverse/v7/text-to-video"
    assert payload["duration"] == 60 and payload["resolution"] == "2k"
    assert payload["generate_audio_switch"] is True
    assert "generate_audio" not in payload


def test_image_to_video_takes_url_or_local_path(tmp_path):
    tool = PixVerseFalVideo()
    _, op, endpoint, payload = tool.build_request(
        {"prompt": "Slow push in", "image_url": "https://example.com/first.png"}
    )
    assert op == "image_to_video"
    assert endpoint == "pixverse/v7/image-to-video"
    assert payload["image_url"] == "https://example.com/first.png"

    image = tmp_path / "first.png"
    image.write_bytes(b"frame")
    _, op, _, payload = tool.build_request({"image_path": str(image)})
    assert op == "image_to_video"
    assert payload["image_url"].startswith("data:image/png;base64,")


def test_contract_limits_are_enforced():
    tool = PixVerseFalVideo()
    with pytest.raises(ValidationError):
        tool.build_request({"prompt": "x", "duration": 61})
    with pytest.raises(ValidationError):
        tool.build_request({"prompt": "x", "duration": 2})
    with pytest.raises(ValidationError):
        tool.build_request({"prompt": "x", "resolution": "4k"})
    with pytest.raises(ValueError):
        # The input image decides the aspect ratio on image_to_video.
        tool.build_request(
            {"prompt": "x", "image_url": "https://e.com/a.png", "aspect_ratio": "1:1"}
        )
    with pytest.raises(ValueError):
        tool.build_request(
            {"prompt": "x", "reference_image_urls": ["https://e.com/r.png"]}
        )
    with pytest.raises(ValueError):
        tool.build_request({"model": "pixverse-v6", "prompt": "x"})


def test_execute_submits_polls_and_downloads(monkeypatch, tmp_path):
    import tools.fal_media as fal_media

    monkeypatch.setenv("FAL_KEY", "test")
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs.get("json")))
        if method == "POST":
            return {
                "request_id": "r1",
                "status_url": "https://queue.fal.run/pixverse/v7/requests/r1/status",
                "response_url": "https://queue.fal.run/pixverse/v7/requests/r1",
            }
        if url.endswith("/status"):
            return {"status": "COMPLETED"}
        return {"video": {"url": "https://v3.fal.media/out.mp4"}}

    def fake_download(url, path):
        path.write_bytes(b"mp4")
        return str(path)

    monkeypatch.setattr(fal_media, "request_json", fake_request)
    monkeypatch.setattr(fal_media, "download", fake_download)
    monkeypatch.setattr(fal_media, "poll", lambda fn, **kw: fn())
    job_path = tmp_path / "job.json"
    result = PixVerseFalVideo().execute(
        {
            "model": "pixverse-v7",
            "prompt": "x",
            "resolution": "720p",
            "output_path": str(tmp_path / "out.mp4"),
            "job_path": str(job_path),
        }
    )
    assert result.success, result.error
    assert calls[0][1] == "https://queue.fal.run/pixverse/v7/text-to-video"
    assert result.cost_usd is None and result.data["cost_status"] == "unquoted"
    assert json.loads(job_path.read_text())["tool"] == "pixverse_fal_video"


def test_exact_model_routes_through_video_selector(monkeypatch):
    monkeypatch.setenv("FAL_KEY", "test")
    selector = VideoSelector()
    candidates = selector._filter_candidates(
        {"model": "pixverse-v7", "prompt": "x"}, selector._providers()
    )
    assert [t.name for t in candidates] == ["pixverse_fal_video"]
