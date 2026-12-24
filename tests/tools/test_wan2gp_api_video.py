import pytest
from io import BytesIO
from urllib.error import HTTPError

from tools.provider_pricing import PriceQuoteRequired
from tools.video.wan2gp_api_video import Wan2GPApiVideo, Wan2GPTransientPollError


def test_wan2gp_endpoint_comes_from_active_gpu_lease_not_static_url(monkeypatch):
    monkeypatch.setenv("WANGP_API_BASE_URL", "https://stale-pod.example.invalid")
    tool = Wan2GPApiVideo()
    monkeypatch.setattr(Wan2GPApiVideo, "_active_lease", staticmethod(lambda: {"pod_id": "pod-123", "state": "running"}))
    assert tool._base_url() == "https://pod-123-7862.proxy.runpod.net/wangp-api/v1"


def test_wan2gp_refuses_without_active_lease(monkeypatch):
    monkeypatch.setenv("WANGP_API_TOKEN", "secret")
    monkeypatch.setenv("MONTAGE_WANGP_DIRECT_RENDER_ENABLED", "1")
    tool = Wan2GPApiVideo()
    monkeypatch.setattr(Wan2GPApiVideo, "_active_lease", staticmethod(lambda: None))
    assert tool.get_status().value == "unavailable"
    with pytest.raises(PriceQuoteRequired):
        tool.estimate_cost({"operation": "generate"})


def test_wan2gp_generation_estimate_includes_confirmed_gpu_rate(monkeypatch):
    tool = Wan2GPApiVideo()
    monkeypatch.setattr(Wan2GPApiVideo, "_active_lease", staticmethod(lambda: {
        "pod_id": "pod-123", "state": "running", "rate_usd_per_hour": 1.2,
    }))
    assert tool.estimate_cost({"operation": "generate", "max_wait_seconds": 600}) == 0.2


def test_wan2gp_http_error_records_redacted_upstream_validation_detail(monkeypatch):
    monkeypatch.setenv("WANGP_API_TOKEN", "do-not-log-this-token")
    monkeypatch.setattr(Wan2GPApiVideo, "_active_lease", staticmethod(lambda: {"pod_id": "pod-123", "state": "running"}))
    monkeypatch.setattr(
        "tools.video.wan2gp_api_video.urlopen",
        lambda *_args, **_kwargs: (_ for _ in ()).throw(HTTPError(
            "https://example.invalid/generate", 400, "Bad Request", {},
            BytesIO(b'{"detail":"Invalid resolution; do-not-log-this-token"}'),
        )),
    )

    with pytest.raises(RuntimeError) as error:
        Wan2GPApiVideo()._request("POST", "/generate", {"prompt": "private prompt"})

    assert "HTTP 400" in str(error.value)
    assert "Invalid resolution" in str(error.value)
    assert "do-not-log-this-token" not in str(error.value)
    assert "private prompt" not in str(error.value)


def test_wan2gp_catalog_and_schema_are_zero_cost_api_calls():
    tool = Wan2GPApiVideo()
    assert tool.estimate_cost({"operation": "catalog"}) == 0.0
    assert tool.estimate_cost({"operation": "schema"}) == 0.0


def test_wan2gp_retries_transient_status_timeout_without_resubmitting_paid_job(monkeypatch, tmp_path):
    tool = Wan2GPApiVideo()
    requests = []
    events = []
    poll_count = 0

    def request(method, path, payload=None, timeout=30):
        nonlocal poll_count
        requests.append((method, path, timeout))
        if path == "/generate":
            return {"job_id": "remote-123", "status": "queued"}
        if path == "/jobs/remote-123":
            poll_count += 1
            if poll_count == 1:
                raise Wan2GPTransientPollError("temporary timeout")
            return {"status": "completed", "output_count": 1}
        raise AssertionError(f"Unexpected request: {method} {path}")

    output = tmp_path / "render.mp4"
    output.write_bytes(b"mp4")
    monkeypatch.setattr(tool, "_request", request)
    monkeypatch.setattr(tool, "_project_output_dir", lambda _: tmp_path)
    monkeypatch.setattr(tool, "_download_output", lambda *_args: (output, "video/mp4"))
    monkeypatch.setattr("tools.video.wan2gp_api_video.time.sleep", lambda _seconds: None)

    result = tool.execute({
        "operation": "generate",
        "model_type": "test-model",
        "prompt": "test prompt",
        "max_wait_seconds": 600,
        "output_path": str(tmp_path),
        "_event_callback": lambda event, **fields: events.append((event, fields)),
    })

    assert result.success is True
    assert result.data["job_id"] == "remote-123"
    assert sum(path == "/generate" for _, path, _ in requests) == 1
    assert next(timeout for method, path, timeout in requests if method == "POST" and path == "/generate") == 660
    assert poll_count == 2
    assert any(event == "wan2gp_status_poll_retry" for event, _ in events)
    assert any(event == "wan2gp_status_poll_recovered" for event, _ in events)


def test_wan2gp_queue_alias_encodes_local_image_and_audio(monkeypatch, tmp_path):
    tool = Wan2GPApiVideo()
    monkeypatch.setenv("BACKLOT_INTERNAL_TOKEN", "test-token")
    image = tmp_path / "face.jpg"
    image.write_bytes(b"jpeg-bytes")
    audio = tmp_path / "voice.wav"
    audio.write_bytes(b"wav-bytes")
    submitted = {}

    def queue_request(method, path, payload=None, timeout=30):
        if method == "POST" and path == "/api/wan2gp/jobs":
            submitted.update(payload or {})
            return {"job_id": "queue-123", "status": "queued"}
        if method == "GET" and path == "/api/wan2gp/jobs/queue-123":
            return {"status": "completed", "output_count": 1}
        raise AssertionError(f"Unexpected queue request: {method} {path}")

    output = tmp_path / "out.mp4"
    output.write_bytes(b"mp4")
    monkeypatch.setattr(tool, "_queue_request", queue_request)
    monkeypatch.setattr(tool, "_project_output_dir", lambda _: tmp_path)
    monkeypatch.setattr(tool, "_download_queue_output", lambda *_args: (output, "video/mp4"))
    monkeypatch.setattr("tools.video.wan2gp_api_video.time.sleep", lambda _seconds: None)

    result = tool.execute({
        "operation": "audio_to_video",
        "model_type": "hunyuan_avatar",
        "prompt": "presenter speaking",
        "image_path": str(image),
        "reference_image_path": str(image),
        "audio_path": str(audio),
        "settings": {"audio_prompt_type": "A", "video_prompt_type": "KI"},
        "output_path": str(tmp_path),
        "_queue_submit": True,
        "dispatch_now": True,
        "client_request_id": "avatar-test-001",
        "max_wait_seconds": 600,
    })

    assert result.success is True
    assert submitted["model_type"] == "hunyuan_avatar"
    assert submitted["dispatch_now"] is True
    assert submitted["settings"]["image_start"].startswith("data:image/jpeg;base64,")
    assert submitted["settings"]["image_refs"][0].startswith("data:image/jpeg;base64,")
    assert submitted["settings"]["audio_source"].startswith("data:audio/")
    assert submitted["settings"]["audio_source"].endswith("base64,d2F2LWJ5dGVz")
    assert submitted["settings"]["audio_prompt_type"] == "A"


def test_wan2gp_missing_local_media_fails_before_submit(monkeypatch, tmp_path):
    tool = Wan2GPApiVideo()
    monkeypatch.setattr(tool, "_project_output_dir", lambda _: tmp_path)
    result = tool.execute({
        "operation": "image_to_video",
        "model_type": "ltx2_25_22B",
        "prompt": "animate",
        "image_path": str(tmp_path / "missing.png"),
        "output_path": str(tmp_path),
    })
    assert result.success is False
    assert "Không tìm thấy file media" in result.error
