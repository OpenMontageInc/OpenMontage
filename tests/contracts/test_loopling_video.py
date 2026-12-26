"""Contract tests for the loopling video provider.

Every HTTP call is faked; the suite's network guard would block a real one.
Response bodies follow https://loopling.ai/developers/docs.

Run: pytest tests/contracts/test_loopling_video.py -v
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from requests.exceptions import ConnectionError, Timeout

from tools.base_tool import ToolStatus
from tools.provider_routing import filter_explicit_route
from tools.video import loopling_video as module
from tools.video.loopling_video import MODELS, LooplingVideo
from tools.video.video_selector import VideoSelector

API = "https://loopling.ai/v1"
JOB_ID = "vgen_01J9X6K3M8Q2"
JOB_URL = f"{API}/video/generations/{JOB_ID}"
CLIP_URL = "https://media.loopling.ai/clip.mp4?sig=abc"
MP4 = b"\x00\x00\x00\x18ftypmp42"


class FakeResponse:
    def __init__(self, status_code=200, body=None, headers=None, content=b""):
        self.status_code = status_code
        self._body = body
        self.headers = headers or {}
        self.content = content

    def json(self):
        if self._body is None:
            raise ValueError("no json")
        return self._body

    def raise_for_status(self):
        if self.status_code >= 400:
            raise ConnectionError(f"HTTP {self.status_code}")


class FakeRequests:
    """Answers each (method, url) from its queue; the last answer repeats. Records every call."""

    def __init__(self):
        self.calls: list[dict] = []
        self.routes: dict[tuple[str, str], list] = {}

    def add(self, method, url, *answers):
        self.routes[(method, url)] = list(answers)

    def request(self, method, url, headers=None, timeout=None, json=None, files=None):
        sent = {name: (part[0], part[1].read(), part[2]) for name, part in files.items()} if files else None
        self.calls.append({"method": method, "url": url, "headers": headers, "json": json, "files": sent})
        queue = self.routes[(method, url)]
        answer = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(answer, Exception):
            raise answer
        return answer

    def get(self, url, timeout=None):
        return self.request("GET", url)

    def posts(self):
        return [call for call in self.calls if call["method"] == "POST" and call["url"].endswith("/generations")]


def generation(status, **extra):
    body = {"id": JOB_ID, "object": "video.generation", "status": status, "model": "seedance-2.5",
            "created_at": "2026-12-23T08:00:00Z", "seed": 7, **extra}
    if status in {"queued", "running"}:
        body = {"estimated_seconds": 138, "deadline_at": "2026-12-23T08:30:00Z", **body}
    if status == "succeeded":
        body = {"usd_payg_charged": 0.88, "video": {
            "url": CLIP_URL, "duration_seconds": 5, "resolution": "720p", "aspect_ratio": "16:9"}, **body}
    return FakeResponse(202 if status == "queued" else 200, body)


def refusal(status, code, message, headers=None, **extra):
    return FakeResponse(status, {"error": {"type": "error", "code": code, "message": message, **extra}}, headers)


@pytest.fixture()
def clock(monkeypatch):
    """A clock that only sleep() moves."""
    now = {"t": 1000.0, "sleeps": []}

    def sleep(seconds):
        now["sleeps"].append(seconds)
        now["t"] += seconds

    monkeypatch.setattr(module.time, "sleep", sleep)
    monkeypatch.setattr(module.time, "monotonic", lambda: now["t"])
    return now


@pytest.fixture()
def http(monkeypatch, clock):
    fake = FakeRequests()
    monkeypatch.setattr(module, "requests", fake)
    monkeypatch.setattr("tools.provider_jobs.requests", fake)
    monkeypatch.setenv("LOOPLING_API_KEY", "test-key")
    fake.add("POST", f"{API}/video/generations", generation("queued"))
    fake.add("GET", JOB_URL, generation("running"), generation("succeeded"))
    fake.add("GET", CLIP_URL, FakeResponse(content=MP4))
    return fake


@pytest.fixture()
def tool():
    return LooplingVideo()


# ------------------------------------------------------------------
# Discovery and selection
# ------------------------------------------------------------------

@pytest.mark.parametrize("key,status", [(None, ToolStatus.UNAVAILABLE), ("", ToolStatus.UNAVAILABLE),
                                        ("test-key", ToolStatus.AVAILABLE)])
def test_status_follows_the_key(monkeypatch, tool, key, status):
    monkeypatch.delenv("LOOPLING_API_KEY", raising=False)
    if key is not None:
        monkeypatch.setenv("LOOPLING_API_KEY", key)
    assert tool.get_status() == status


def test_missing_key_is_a_failed_result(monkeypatch, tool):
    monkeypatch.delenv("LOOPLING_API_KEY", raising=False)
    result = tool.execute({"prompt": "x"})
    assert not result.success and "LOOPLING_API_KEY" in result.error


def test_registry_discovers_the_tool():
    assert "loopling_video" in [t.name for t in VideoSelector()._providers()]


def test_only_a_prefixed_model_routes_here():
    providers = VideoSelector()._providers()
    ours = filter_explicit_route({"model": "loopling/happywan", "prompt": "x"}, providers)
    bare = filter_explicit_route({"model": "happywan", "prompt": "x"}, providers)
    assert [t.name for t in ours] == ["loopling_video"]
    assert "loopling_video" not in [t.name for t in bare]


@pytest.mark.parametrize("key", ["FAL_KEY", "PIKA_API_KEY", "HEYGEN_API_KEY", "PEXELS_API_KEY"])
def test_adding_the_key_keeps_the_current_pick(monkeypatch, key):
    monkeypatch.setenv(key, "test-key")
    selector = VideoSelector()
    inputs = {"prompt": "a harbour at night", "operation": "text_to_video"}

    def pick():
        return selector._select_best_tool(inputs, selector._providers(), selector._prepare_task_context(inputs))[0].name

    monkeypatch.delenv("LOOPLING_API_KEY", raising=False)
    before = pick()
    monkeypatch.setenv("LOOPLING_API_KEY", "test-key")
    assert pick() == before


def test_selector_runs_image_to_video_without_a_third_party_upload(http, tmp_path, monkeypatch):
    monkeypatch.setattr("tools.video._shared.upload_image_fal", lambda *_: pytest.fail("uploaded to fal"))
    frame = tmp_path / "frame.png"
    frame.write_bytes(b"png")
    http.add("POST", f"{API}/files", FakeResponse(201, {"id": "file_1"}))
    result = VideoSelector().execute({
        "prompt": "x", "preferred_tool": "loopling_video", "duration": "5",
        "reference_image_path": str(frame), "output_path": str(tmp_path / "clip.mp4"),
    })
    assert result.success, result.error
    assert result.data["selected_tool"] == "loopling_video"
    assert http.posts()[0]["json"]["first_frame_url"] == "file_1"


# ------------------------------------------------------------------
# Requests
# ------------------------------------------------------------------

def test_text_to_video(http, tool, tmp_path):
    job_path = tmp_path / "job.json"
    result = tool.execute({
        "prompt": "a harbour", "model": "loopling/seedance-2.5", "duration": "5", "aspect_ratio": "16:9",
        "seed": 7, "generate_audio": False, "output_path": str(tmp_path / "clip.mp4"), "job_path": str(job_path),
    })
    assert result.success, result.error
    assert Path(result.artifacts[0]).read_bytes() == MP4
    assert result.cost_usd == 0.88 and result.data["cost_status"] == "settled"
    assert (result.model, result.seed) == ("loopling/seedance-2.5", 7)

    (post,) = http.posts()
    assert post["json"] == {
        "model": "seedance-2.5", "prompt": "a harbour", "resolution": "720p", "duration": 5,
        "aspect_ratio": "16:9", "seed": 7, "generate_audio": False, "metadata": {"client": "openmontage"},
    }
    assert post["headers"]["Authorization"] == "Bearer test-key"
    saved = json.loads(job_path.read_text())
    assert saved["id"] == JOB_ID and saved["idempotency_key"] == post["headers"]["Idempotency-Key"]
    # The signed clip link is fetched without the key, and the key is never written down.
    assert http.calls[-1]["url"] == CLIP_URL and http.calls[-1]["headers"] is None
    assert "test-key" not in job_path.read_text() + json.dumps(result.data)


def test_first_and_last_frame(http, tool, tmp_path):
    last = tmp_path / "last.jpg"
    last.write_bytes(b"jpg")
    http.add("POST", f"{API}/files", FakeResponse(201, {"id": "file_2"}))
    result = tool.execute({
        "prompt": "x", "reference_image_url": "https://example.com/first.png", "last_image_path": str(last),
        "output_path": str(tmp_path / "clip.mp4"),
    })
    assert result.success, result.error
    assert result.data["operation"] == "image_to_video"
    assert http.calls[0]["files"] == {"file": ("last.jpg", b"jpg", "image/jpeg")}
    body = http.posts()[0]["json"]
    assert (body["first_frame_url"], body["last_frame_url"]) == ("https://example.com/first.png", "file_2")
    assert "aspect_ratio" not in body


@pytest.mark.parametrize("field", ["model", "model_id", "model_name"])
@pytest.mark.parametrize("value", ["loopling/kling-4.5", "kling-4.5"])
def test_every_model_field_is_honoured(tool, field, value):
    _, payload, _ = tool._build_request({"prompt": "x", field: value})
    assert (payload["model"], payload["resolution"]) == ("kling-4.5", "480p")


@pytest.mark.parametrize("inputs,message", [
    ({"prompt": " "}, "prompt is required"),
    ({"model": "loopling/nope"}, "Unknown model"),
    ({"duration": 3}, "4 to 30 seconds"),
    ({"duration": 5.5}, "whole number"),
    ({"duration": "soon"}, "whole number"),
    ({"duration": float("inf")}, "whole number"),
    ({"resolution": "2k"}, "takes resolution"),
    ({"aspect_ratio": "2:3"}, "takes aspect_ratio"),
    ({"poll_timeout": 0}, "poll_timeout"),
    ({"generate_audio": "no"}, "true or false"),
    ({"model": "loopling/magi-2", "generate_audio": False}, "always generates sound"),
    ({"model": "loopling/magi-2", "reference_image_url": "https://example.com/a.png"}, "first frame"),
    ({"model": "loopling/muse-video-2", "reference_image_url": "https://example.com/a.png",
      "last_image_url": "https://example.com/b.png"}, "last frame"),
    ({"last_image_url": "https://example.com/b.png"}, "needs a first frame"),
    ({"operation": "image_to_video"}, "needs a first frame"),
    ({"operation": "text_to_video", "reference_image_url": "https://example.com/a.png"}, "does not take frames"),
    ({"operation": "video_edit"}, "operation must be one of"),
    ({"reference_image_url": "file:///etc/passwd"}, "http(s) URL"),
])
def test_bad_input_fails_before_any_request(http, tool, inputs, message):
    result = tool.execute({"prompt": "x", **inputs})
    assert not result.success and message in result.error
    assert http.calls == [] and result.cost_usd == 0.0


# Selector inputs that steer the routing or belong to one other provider. A new selector input fails the
# test below until loopling_video takes it, refuses it, or it is listed here.
NOT_FOR_THIS_TOOL = {
    "preferred_tool", "preferred_provider", "preferred_provider_gap", "allowed_providers", "hosting_provider",
    "target_operation", "api_family", "model_name", "model_variant", "mode", "sound", "shot_type", "watermark",
    "callback_url", "external_task_id", "workflow_json", "workflow_path", "workflow_name", "workflow_model",
    "workflow_model_stack", "output_node",
}
SELECTOR_INPUTS = set(VideoSelector().input_schema["properties"])


@pytest.mark.parametrize("key", [
    *sorted(SELECTOR_INPUTS - set(LooplingVideo.input_schema["properties"]) - NOT_FOR_THIS_TOOL - {"image_url"}),
    # Names other video tools here use.
    "end_image_url", "end_image_path", "first_frame_url", "last_frame_path", "last_frame_image", "image_urls",
    "video_urls", "reference_images", "reference_tail_image_url", "references", "keyframes", "mask_path",
])
def test_an_input_this_tool_cannot_send_is_refused_not_dropped(http, tool, key):
    result = tool.execute({
        "prompt": "x", "reference_image_url": "https://example.com/a.png", key: ["https://example.com/b.png"],
    })
    assert not result.success and result.error.endswith(f"it does not take {key}")
    assert http.calls == [] and result.cost_usd == 0.0


def test_settings_of_other_tools_do_not_stop_the_call(tool):
    _, payload, _ = tool._build_request({"prompt": "x", "num_frames": 81, "return_last_frame": True, "sound": "on"})
    assert payload["duration"] == 5


@pytest.mark.parametrize("job", ["x", {"tool": "pika_video", "id": "x"}, {"tool": "loopling_video", "id": "x"}])
def test_a_foreign_job_is_not_resumed(http, tool, job):
    result = tool.execute({"prompt": "x", "resume_job": job})
    assert not result.success and "does not belong" in result.error
    assert http.calls == []


def test_only_images_of_a_sane_size_are_uploaded(http, tool, tmp_path, monkeypatch):
    secret = tmp_path / ".env"
    secret.write_text("KEY=1")
    big = tmp_path / "big.png"
    big.write_bytes(b"12345")
    monkeypatch.setattr(module, "UPLOAD_MAX_BYTES", 4)
    for path, message in ((secret, "must be a JPEG"), (big, "over 20 MiB"), (tmp_path / "no.png", "not found")):
        result = tool.execute({"prompt": "x", "reference_image_path": str(path)})
        assert not result.success and message in result.error
    assert http.calls == []


# ------------------------------------------------------------------
# Cost
# ------------------------------------------------------------------

def test_estimates_round_up_to_the_cent_without_a_request(http, tool, tmp_path):
    frame = tmp_path / "a.png"
    frame.write_bytes(b"png")
    assert tool.estimate_cost({"prompt": "x"}) == 0.89  # 5 s x $0.1779
    assert tool.estimate_cost({"prompt": "x", "model": "happywan", "resolution": "480p", "duration": 2}) == 0.08
    assert tool.estimate_cost({"prompt": "x", "reference_image_path": str(frame)}) == 0.89
    assert tool.estimate_cost({"prompt": "x", "resume_job": {"id": "a", "estimated_cost_usd": 0.4}}) == 0.4
    assert http.calls == []


def test_every_model_has_a_rate_for_every_resolution(tool):
    for model, spec in MODELS.items():
        for resolution in spec["usd_per_second"]:
            inputs = {"prompt": "x", "model": model, "resolution": resolution, "duration": spec["duration"][0]}
            assert tool.estimate_cost(inputs) > 0


def test_an_unreported_charge_is_unknown_not_zero(http, tool, tmp_path):
    http.add("GET", JOB_URL, generation("succeeded", usd_payg_charged=None))
    result = tool.execute({"prompt": "x", "output_path": str(tmp_path / "clip.mp4")})
    assert result.success and result.cost_usd is None and result.data["cost_status"] == "unavailable"


def test_an_unconfirmed_submission_has_an_unknown_cost(http, tool):
    http.add("POST", f"{API}/video/generations", Timeout("slow"))
    result = tool.execute({"prompt": "x"})
    assert not result.success and result.cost_usd is None


@pytest.mark.parametrize("answer", [generation("running"), ConnectionError("gone"),
                                    refusal(401, "invalid_api_key", "This key was revoked.")])
def test_a_generation_left_running_has_an_unknown_cost(http, tool, answer):
    http.add("GET", JOB_URL, answer)
    result = tool.execute({"prompt": "x", "poll_timeout": 60})
    assert not result.success and result.cost_usd is None


@pytest.mark.parametrize("charged", [0.88, None])
def test_a_failed_download_reports_what_the_clip_cost(http, tool, tmp_path, charged):
    http.add("GET", JOB_URL, generation("succeeded", usd_payg_charged=charged))
    http.add("GET", CLIP_URL, FakeResponse(503))
    result = tool.execute({"prompt": "x", "output_path": str(tmp_path / "clip.mp4")})
    assert not result.success and result.cost_usd == charged
    assert result.data["retryable"] and result.data["resume_job"]["id"] == JOB_ID


@pytest.mark.parametrize("source", ["result", "checkpoint"])
def test_a_charge_is_reported_once_across_a_resume(http, tool, tmp_path, source):
    job_path = tmp_path / "job.json"
    http.add("GET", CLIP_URL, FakeResponse(503), FakeResponse(content=MP4))
    failed = tool.execute({"prompt": "x", "job_path": str(job_path), "output_path": str(tmp_path / "clip.mp4")})
    job = failed.data["resume_job"] if source == "result" else json.loads(job_path.read_text())
    resumed = tool.execute({"prompt": "x", "resume_job": job, "output_path": str(tmp_path / "clip.mp4")})
    assert (failed.cost_usd, resumed.success, resumed.cost_usd) == (0.88, True, None)
    assert (resumed.data["cost_status"], resumed.data["charged_usd"]) == ("already_reported", 0.88)


def test_a_bad_wait_on_a_resumed_job_does_not_call_it_free(http, tool):
    job = tool.execute({"prompt": "x", "poll_timeout": 1}).data["resume_job"]
    result = tool.execute({"prompt": "x", "resume_job": job, "poll_timeout": 0})
    assert not result.success and result.cost_usd is None


# ------------------------------------------------------------------
# Waiting, failures and resume
# ------------------------------------------------------------------

def test_waits_past_a_deadline_that_moves(http, tool, tmp_path, clock):
    late = generation("running", deadline_at="2026-12-23T10:00:00Z")
    http.add("GET", JOB_URL, *[late] * 300, generation("succeeded"))
    result = tool.execute({"prompt": "x", "output_path": str(tmp_path / "clip.mp4")})
    assert result.success, result.error
    assert clock["t"] - 1000 > 30 * 60
    assert min(clock["sleeps"]) >= 138 / 10  # no faster than estimated_seconds / 10


def test_timeout_returns_a_job_that_resumes_without_a_second_submission(http, tool, tmp_path):
    http.add("GET", JOB_URL, generation("running"))
    result = tool.execute({"prompt": "x", "poll_timeout": 60})
    assert not result.success and result.data["retryable"]
    assert result.data["resume_job"]["id"] == JOB_ID

    http.add("GET", JOB_URL, generation("succeeded"))
    resumed = tool.execute({
        "prompt": "x", "resume_job": result.data["resume_job"], "output_path": str(tmp_path / "clip.mp4"),
    })
    assert resumed.success and resumed.cost_usd == 0.88
    assert len(http.posts()) == 1


@pytest.mark.parametrize("lost", [Timeout("slow"), ConnectionError("gone"), FakeResponse(504), FakeResponse(200),
                                  refusal(500, "internal_error", "Something broke.")])
def test_a_lost_submission_is_continued_under_the_same_key(http, tool, tmp_path, lost):
    http.add("POST", f"{API}/video/generations", lost, generation("queued"))
    job_path = tmp_path / "job.json"
    result = tool.execute({"prompt": "x", "job_path": str(job_path)})
    assert not result.success and result.data["error_code"] == "submission_unknown"
    assert len(http.posts()) == 1  # never sent again on its own
    job = json.loads(job_path.read_text())
    assert job == result.data["resume_job"] and job["id"] is None

    resumed = tool.execute({"prompt": "x", "resume_job": job, "output_path": str(tmp_path / "clip.mp4")})
    assert resumed.success, resumed.error
    first, second = http.posts()
    assert first["json"] == second["json"]
    assert first["headers"]["Idempotency-Key"] == second["headers"]["Idempotency-Key"]


def test_a_refused_resume_keeps_the_unconfirmed_job(http, tool):
    http.add("POST", f"{API}/video/generations", Timeout("slow"), refusal(429, "rate_limited", "Too many requests."))
    job = tool.execute({"prompt": "x"}).data["resume_job"]
    result = tool.execute({"prompt": "x", "resume_job": job})
    assert not result.success and result.data["retryable"]
    assert result.data["resume_job"] == job and result.cost_usd is None


@pytest.mark.parametrize("answer,retryable,expected", [
    (refusal(400, "invalid_duration", "duration must be 4 to 30."), False, "duration must be 4 to 30."),
    (refusal(401, "invalid_api_key", "This key was revoked."), False, "This key was revoked."),
    (refusal(402, "insufficient_ink", "Needs $0.89.", top_up_url="https://loopling.ai/developers/billing?add=30"),
     False, "https://loopling.ai/developers/billing?add=30"),
    (refusal(429, "rate_limited", "Too many requests.", {"Retry-After": "12"}), True, "Too many requests."),
    (refusal(503, "provider_unavailable", "Try again in a few minutes.", {"Retry-After": "12"}), True, "Try again"),
])
def test_a_refusal_shows_its_own_message(http, tool, answer, retryable, expected):
    http.add("POST", f"{API}/video/generations", answer)
    result = tool.execute({"prompt": "x"})
    assert not result.success and expected in result.error
    assert result.data["retryable"] is retryable
    assert result.data.get("retry_after") == answer.headers.get("Retry-After")
    assert "resume_job" not in result.data and len(http.posts()) == 1
    assert result.cost_usd == 0.0


def test_a_failed_generation_shows_its_reason_and_costs_nothing(http, tool):
    http.add("GET", JOB_URL, generation("failed", usd_payg_charged=0, error={
        "code": "content_rejected", "message": "The prompt was refused.", "retryable": False}))
    result = tool.execute({"prompt": "x"})
    assert not result.success and "The prompt was refused." in result.error
    assert result.data["error_code"] == "content_rejected" and result.data["retryable"] is False
    assert result.cost_usd == 0.0 and "resume_job" not in result.data


def test_status_reads_survive_a_short_outage(http, tool, tmp_path):
    http.add("GET", JOB_URL, Timeout("slow"), FakeResponse(502), refusal(429, "rate_limited", "Slow down."),
             generation("succeeded"))
    assert tool.execute({"prompt": "x", "output_path": str(tmp_path / "clip.mp4")}).success


@pytest.mark.parametrize("answer,retryable", [(ConnectionError("gone"), True),
                                              (refusal(401, "invalid_api_key", "This key was revoked."), False)])
def test_unreadable_status_keeps_the_job(http, tool, answer, retryable):
    http.add("GET", JOB_URL, answer)
    result = tool.execute({"prompt": "x"})
    assert not result.success and result.data["retryable"] is retryable
    assert result.data["resume_job"]["id"] == JOB_ID and len(http.posts()) == 1
