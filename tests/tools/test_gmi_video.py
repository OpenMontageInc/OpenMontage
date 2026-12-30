"""GMI Cloud video tool: every HTTP call is faked, so nothing is billed."""

import pytest
import requests

from tools.base_tool import ToolStatus
from tools.provider_pricing import PriceQuoteRequired
from tools.tool_registry import ToolRegistry
from tools.video import gmi_video
from tools.video.gmi_video import GmiVideo
from tools.video.video_selector import VideoSelector

QUEUE = "https://console.gmicloud.ai/api/v1/ie/requestqueue/apikey/requests"
VIDEO_URL = "https://storage.example/clip.mp4"
KEY = "test-key-not-real"


class Response:
    def __init__(self, body=None, status=200, content=b""):
        self.body, self.status_code, self.content = body, status, content
        self.text = str(body)

    def json(self):
        if self.body is None:
            raise ValueError("not JSON")
        return self.body


SUBMITTED = Response({"request_id": "job-1", "status": "queued"})
SUCCESS = Response({"status": "success", "outcome": {"video_url": VIDEO_URL}})
CLIP = Response(content=b"clip")


@pytest.fixture
def http(monkeypatch):
    """Queue of replies; records each call as (method, url, kwargs)."""

    class Http:
        def __init__(self):
            self.replies, self.calls = [], []

    fake = Http()

    def send(method):
        def call(url, **kwargs):
            fake.calls.append((method, url, kwargs))
            reply = fake.replies.pop(0)
            if isinstance(reply, Exception):
                raise reply
            return reply

        return call

    monkeypatch.setenv("GMI_API_KEY", KEY)
    monkeypatch.setattr(requests, "post", send("POST"))
    monkeypatch.setattr(requests, "get", send("GET"))
    monkeypatch.setattr(gmi_video.time, "sleep", lambda _: None)
    return fake


def run(tmp_path, **inputs):
    return GmiVideo().execute({"prompt": "Ocean waves", "output_path": str(tmp_path / "out" / "clip.mp4"), **inputs})


def test_registry_discovers_tool_as_unavailable_without_key(monkeypatch, http):
    monkeypatch.delenv("GMI_API_KEY")
    registry = ToolRegistry()
    registry.discover("tools.video")
    tool = registry.get("gmi_video")
    assert tool.get_status() == ToolStatus.UNAVAILABLE
    result = tool.execute({"prompt": "Ocean waves"})
    assert not result.success and "GMI_API_KEY" in result.error
    assert http.calls == []


def test_available_with_key(http):
    assert GmiVideo().get_status() == ToolStatus.AVAILABLE


def test_submit_poll_download(http, tmp_path):
    http.replies = [
        SUBMITTED, Response({"status": "queued"}), Response({"status": "processing"}), SUCCESS, CLIP,
    ]
    result = run(tmp_path, duration="5", payload={"negative_prompt": "blurry"})

    assert result.success, result.error
    assert (tmp_path / "out" / "clip.mp4").read_bytes() == b"clip"
    assert result.artifacts == [str(tmp_path / "out" / "clip.mp4")]
    assert result.model == "kling-3.0-turbo-t2v"
    assert result.cost_usd == pytest.approx(0.56)
    assert "resume_job" not in result.data

    assert [(method, url) for method, url, _ in http.calls] == [
        ("POST", QUEUE), *[("GET", f"{QUEUE}/job-1")] * 3, ("GET", VIDEO_URL),
    ]
    assert http.calls[0][2]["json"] == {
        "model": "kling-3.0-turbo-t2v",
        "payload": {
            "prompt": "Ocean waves", "duration": "5", "aspect_ratio": "16:9",
            "resolution": "720p", "negative_prompt": "blurry",
        },
    }
    assert all(call[2]["headers"]["Authorization"] == f"Bearer {KEY}" for call in http.calls[:-1])
    assert "headers" not in http.calls[-1][2], "the API key must not reach the storage host"


def test_media_urls_outcome(http, tmp_path):
    outcome = {"media_urls": [{"id": "0", "url": VIDEO_URL}]}
    http.replies = [SUBMITTED, Response({"status": "success", "outcome": outcome}), CLIP]
    assert run(tmp_path).success
    assert http.calls[-1][1] == VIDEO_URL


@pytest.mark.parametrize("model, inputs, expected", [
    ("wan3.0-video", {}, {"duration": 5, "ratio": "16:9", "resolution": "720P"}),
    ("veo-3.1-generate-001", {"duration": "8", "aspect_ratio": "9:16"},
     {"durationSeconds": 8, "aspectRatio": "9:16", "resolution": "720p"}),
    ("dreamina-seedance-2-6-261215", {"resolution": "1080p"},
     {"duration": 5, "ratio": "16:9", "resolution": "1080p"}),
    ("some-new-model", {"payload": {"seconds": 7}}, {"seconds": 7}),
])
def test_payload_uses_each_models_parameter_names(model, inputs, expected):
    payload = GmiVideo._build_payload({"prompt": "p", **inputs}, model)
    assert payload == {"prompt": "p", **expected}


@pytest.mark.parametrize("inputs, error", [
    ({"prompt": " "}, "prompt is required"),
    ({"operation": "image_to_video"}, "operation"),
    ({"duration": 2}, "duration"),
    ({"duration": 5.5}, "duration"),
    ({"aspect_ratio": "21:9"}, "aspect_ratio"),
    ({"resolution": "4k"}, "resolution"),
    ({"payload": "x"}, "payload must be an object"),
    ({"payload": {"duration": "15"}}, "top-level"),
    ({"model": "some-new-model", "duration": 5}, "payload"),
    ({"resume_job": {"id": "other"}}, "resume_job"),
])
def test_invalid_input_is_rejected_before_any_request(http, tmp_path, inputs, error):
    result = run(tmp_path, **inputs)
    assert not result.success and error in result.error
    assert http.calls == []


@pytest.mark.parametrize("status", ["failed", "cancelled"])
def test_ended_job_reports_detail_and_is_not_resumable(http, tmp_path, status):
    http.replies = [SUBMITTED, Response({"status": status, "logs": "content policy"})]
    result = run(tmp_path)
    assert not result.success
    assert status in result.error and "content policy" in result.error
    assert "resume_job" not in result.data


def test_rejected_submission_redacts_key(http, tmp_path):
    http.replies = [Response({"error": f"bad key {KEY}"}, status=401)]
    result = run(tmp_path)
    assert "HTTP 401" in result.error and KEY not in result.error
    assert len(http.calls) == 1


@pytest.mark.parametrize("reply", [requests.Timeout("slow"), Response({"status": "queued"})])
def test_unconfirmed_submission_is_never_resent(http, tmp_path, reply):
    http.replies = [reply]
    result = run(tmp_path)
    assert not result.success and "before resubmitting" in result.error
    assert len(http.calls) == 1


def test_polling_survives_transient_errors(http, tmp_path):
    http.replies = [SUBMITTED, requests.ConnectionError("x"), Response({}, status=503), SUCCESS, CLIP]
    assert run(tmp_path).success


def test_lost_job_can_be_resumed_without_paying_again(http, tmp_path):
    http.replies = [SUBMITTED, *[Response({}, status=503)] * 5]
    lost = run(tmp_path)
    assert not lost.success and "job-1" in lost.error
    job = lost.data["resume_job"]
    assert GmiVideo().estimate_cost({"resume_job": job}) == 0

    http.calls.clear()
    http.replies = [SUCCESS, CLIP]
    resumed = GmiVideo().execute({"resume_job": job, "output_path": str(tmp_path / "clip.mp4")})
    assert resumed.success and resumed.data["prompt"] == "Ocean waves"
    assert [method for method, *_ in http.calls] == ["GET", "GET"]


def test_timeout_keeps_job_resumable(http, tmp_path, monkeypatch):
    monkeypatch.setattr(gmi_video, "_POLL_TIMEOUT", 0)
    http.replies = [SUBMITTED]
    result = run(tmp_path)
    assert "did not finish" in result.error and result.data["resume_job"]["request_id"] == "job-1"


@pytest.mark.parametrize("bad", [requests.ConnectionError(VIDEO_URL), Response(status=403), Response(content=b"")])
def test_failed_download_keeps_job_resumable(http, tmp_path, bad):
    http.replies = [SUBMITTED, SUCCESS, bad]
    result = run(tmp_path)
    assert not result.success and VIDEO_URL not in result.error
    assert result.data["resume_job"]["request_id"] == "job-1"
    assert not (tmp_path / "out" / "clip.mp4").exists()


def test_cost_is_priced_or_needs_a_quote_never_free():
    tool = GmiVideo()
    assert tool.estimate_cost({"model": "wan3.0-video", "duration": 10, "resolution": "1080p"}) == pytest.approx(2.0)
    for model in ("veo-3.1-generate-001", "some-new-model"):
        with pytest.raises(PriceQuoteRequired):
            tool.estimate_cost({"model": model})


def test_unpriced_success_reports_unknown_cost(http, tmp_path):
    http.replies = [SUBMITTED, SUCCESS, CLIP]
    result = run(tmp_path, model="veo-3.1-generate-001")
    assert result.success and result.cost_usd is None
    assert result.data["cost_status"] == "unavailable"


def test_selector_routes_by_model_and_only_for_text_to_video(http):
    tool, selector = GmiVideo(), VideoSelector()
    pinned = {"prompt": "p", "model": "wan3.0-video"}
    assert selector._filter_candidates(pinned, [tool]) == [tool]
    for operation in ("image_to_video", "reference_to_video", "video_edit"):
        assert selector._filter_candidates({**pinned, "operation": operation}, [tool]) == []
