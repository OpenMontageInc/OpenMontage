"""Offline routing and contract checks for MAGI-2 on fal (no network)."""

import json

import pytest
from jsonschema import Draft202012Validator, ValidationError

from tools.video.magi2_fal_video import Magi2FalVideo
from tools.video.video_selector import VideoSelector

PREFIX = "sand-ai/magi-2/"


def test_public_schema_and_metadata():
    tool = Magi2FalVideo()
    Draft202012Validator.check_schema(tool.input_schema)
    assert tool.agent_skills and tool.retry_policy.max_retries == 0
    assert tool.input_schema["properties"]["model"]["enum"] == ["magi-2"]
    info = tool.get_info()
    assert info["hosting_provider"] == "fal.ai"
    assert info["model_catalog"]["magi-2"]["verified_on"] == "2026-12-15"
    with pytest.raises(Exception):
        tool.estimate_cost({"model": "magi-2", "prompt": "x"})


def test_each_operation_routes_to_its_exact_endpoint():
    tool = Magi2FalVideo()
    _, op, endpoint, payload = tool.build_request(
        {"model": "magi-2", "prompt": "Waves on black rocks", "duration": 30, "generate_audio": False}
    )
    assert op == "text_to_video"
    assert endpoint == PREFIX + "text-to-video"
    assert payload == {"prompt": "Waves on black rocks", "duration": 30, "generate_audio": False}

    _, op, endpoint, payload = tool.build_request(
        {
            "model": "magi-2",
            "prompt": "Slow push in",
            "image_url": "https://example.com/first.png",
            "end_image_url": "https://example.com/last.png",
        }
    )
    assert op == "image_to_video"
    assert endpoint == PREFIX + "image-to-video"
    assert payload["image_url"] == "https://example.com/first.png"
    assert payload["end_image_url"] == "https://example.com/last.png"

    _, op, endpoint, payload = tool.build_request(
        {
            "model": "magi-2",
            "operation": "reference_to_video",
            "prompt": "The dog from the reference image runs",
            "reference_image_urls": ["https://example.com/ref.png"],
            "reference_audio_urls": ["https://example.com/voice.mp3"],
        }
    )
    assert endpoint == PREFIX + "reference-to-video"
    assert payload["reference_audio_urls"] == ["https://example.com/voice.mp3"]


def test_local_first_frame_is_sent_as_data_uri(tmp_path):
    image = tmp_path / "first.png"
    image.write_bytes(b"frame")
    _, op, _, payload = Magi2FalVideo().build_request(
        {"model": "magi-2", "image_path": str(image)}
    )
    assert op == "image_to_video"
    assert payload["image_url"].startswith("data:image/png;base64,")


def test_contract_limits_are_enforced():
    tool = Magi2FalVideo()
    for bad in (
        {"duration": 3},
        {"duration": 31},
        {"aspect_ratio": "adaptive"},
        {"resolution": "720p"},  # always 1080p; no resolution control
    ):
        with pytest.raises((ValidationError, ValueError)):
            tool.build_request({"model": "magi-2", "prompt": "x", "provider_params": bad})
    with pytest.raises(ValidationError):
        tool.build_request(
            {
                "model": "magi-2",
                "operation": "reference_to_video",
                "reference_image_urls": [f"https://example.com/{i}.png" for i in range(11)],
            }
        )
    with pytest.raises(ValueError):
        # Reference URLs belong to reference_to_video, not text_to_video.
        tool.build_request(
            {
                "model": "magi-2",
                "operation": "text_to_video",
                "prompt": "x",
                "reference_image_urls": ["https://example.com/r.png"],
            }
        )
    with pytest.raises(ValueError):
        tool.build_request({"model": "magi-1", "prompt": "x"})


def test_execute_submits_polls_and_downloads(monkeypatch, tmp_path):
    import tools.fal_media as fal_media

    monkeypatch.setenv("FAL_KEY", "test")
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs.get("json")))
        if method == "POST":
            return {
                "request_id": "r1",
                "status_url": "https://queue.fal.run/sand-ai/magi-2/requests/r1/status",
                "response_url": "https://queue.fal.run/sand-ai/magi-2/requests/r1",
            }
        if url.endswith("/status"):
            return {"status": "COMPLETED"}
        return {"video": {"url": "https://v3.fal.media/out.mp4"}, "seed": 7}

    def fake_download(url, path):
        path.write_bytes(b"mp4")
        return str(path)

    monkeypatch.setattr(fal_media, "request_json", fake_request)
    monkeypatch.setattr(fal_media, "download", fake_download)
    monkeypatch.setattr(fal_media, "poll", lambda fn, **kw: fn())
    job_path = tmp_path / "job.json"
    result = Magi2FalVideo().execute(
        {
            "model": "magi-2",
            "prompt": "x",
            "aspect_ratio": "9:16",
            "output_path": str(tmp_path / "out.mp4"),
            "job_path": str(job_path),
        }
    )
    assert result.success, result.error
    assert calls[0][1] == "https://queue.fal.run/sand-ai/magi-2/text-to-video"
    assert calls[0][2] == {"prompt": "x", "aspect_ratio": "9:16"}
    assert result.cost_usd is None and result.data["cost_status"] == "unquoted"
    assert json.loads(job_path.read_text())["tool"] == "magi2_fal_video"


def test_exact_model_routes_through_video_selector(monkeypatch):
    monkeypatch.setenv("FAL_KEY", "test")
    selector = VideoSelector()
    candidates = selector._filter_candidates(
        {"model": "magi-2", "prompt": "x"}, selector._providers()
    )
    assert [t.name for t in candidates] == ["magi2_fal_video"]
