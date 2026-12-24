"""Contract tests for the sync. lipsync provider (sync-3 by default).

Every HTTP call is faked; the suite's network guard would block a real one.

Run: pytest tests/contracts/test_sync_lipsync.py -v
"""

from __future__ import annotations

import json
from collections import deque
from pathlib import Path

import pytest
from requests.exceptions import ConnectionError

from tools.avatar import sync_lipsync as module
from tools.avatar.lip_sync import LipSync
from tools.avatar.sync_lipsync import DEFAULT_MODEL, MODELS, SyncLipSync
from tools.base_tool import ResumeSupport, ToolRuntime, ToolStatus
from tools.provider_pricing import PriceQuoteRequired

REPO_ROOT = Path(__file__).resolve().parents[2]
BASE = "https://api.sync.so/v2"
GEN_ID = "6533643b-aceb-4c40-967e-d9ba9baac39e"
OUTPUT_URL = "https://cdn.sync.so/outputs/6533643b.mp4"


# ------------------------------------------------------------------
# Fake HTTP
# ------------------------------------------------------------------

class FakeResponse:
    def __init__(self, status_code=200, json_data=None, headers=None, reason="OK"):
        self.status_code = status_code
        self._json = json_data
        self.headers = headers or {}
        self.text = json.dumps(json_data) if json_data is not None else ""
        self.content = self.text.encode()
        self.reason = reason

    def json(self):
        if self._json is None:
            raise ValueError("no json")
        return self._json

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class FakeRequests:
    """Routes (method, url-substring) to queued responses and records every call."""

    def __init__(self):
        self.calls: list[dict] = []
        self._routes: list[tuple[str, str, deque]] = []

    def add(self, method, contains, *responses):
        wrapped = [r if isinstance(r, (FakeResponse, Exception)) else FakeResponse(200, r) for r in responses]
        self._routes.append((method.upper(), contains, deque(wrapped)))

    def _respond(self, method, url, **kwargs):
        self.calls.append({"method": method.upper(), "url": url, **kwargs})
        for route_method, contains, queue in self._routes:
            if route_method == method.upper() and contains in url:
                response = queue.popleft() if len(queue) > 1 else queue[0]
                if isinstance(response, Exception):
                    raise response
                return response
        raise AssertionError(f"Unexpected request {method} {url}")

    def request(self, method, url, headers=None, timeout=None, json=None, params=None):
        return self._respond(method, url, headers=headers or {}, json=json, params=params)

    def put(self, url, data=None, headers=None, timeout=None):
        return self._respond("PUT", url, headers=headers or {}, data=data)

    def posts_to(self, path):
        return [c for c in self.calls if c["method"] == "POST" and c["url"] == BASE + path]


@pytest.fixture
def fake(monkeypatch):
    fake = FakeRequests()
    monkeypatch.setattr(module.requests, "request", fake.request)
    monkeypatch.setattr(module.requests, "put", fake.put)
    monkeypatch.setenv("SYNC_API_KEY", "sk-test")
    monkeypatch.delenv("SYNC_API_BASE_URL", raising=False)

    def fake_download(url, path):
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        Path(path).write_bytes(b"mp4")
        return str(path)

    monkeypatch.setattr(module, "download", fake_download)
    return fake


@pytest.fixture
def media(tmp_path):
    video = tmp_path / "speaker.mp4"
    video.write_bytes(b"video")
    audio = tmp_path / "dub_es.wav"
    audio.write_bytes(b"audio")
    image = tmp_path / "portrait.png"
    image.write_bytes(b"image")
    return {"video": video, "audio": audio, "image": image}


def add_upload_routes(fake):
    fake.add("POST", "/assets/upload",
             {"uploadUrl": "https://uploads.sync.so/put/1", "url": "https://assets.sync.so/org/speaker.mp4"},
             {"uploadUrl": "https://uploads.sync.so/put/2", "url": "https://assets.sync.so/org/dub_es.wav"})
    fake.add("PUT", "uploads.sync.so", FakeResponse(200, {}))
    fake.add("POST", "/assets", {"id": "asset-video"}, {"id": "asset-audio"})


# ------------------------------------------------------------------
# Metadata and discovery
# ------------------------------------------------------------------

def test_contract_metadata():
    tool = SyncLipSync()
    assert tool.name == "sync_lipsync"
    assert tool.capability == "avatar"
    assert tool.provider == "sync"
    assert tool.runtime == ToolRuntime.API
    assert tool.resume_support == ResumeSupport.FROM_CHECKPOINT
    assert DEFAULT_MODEL == "sync-3"
    assert tool.input_schema["properties"]["model"]["default"] == "sync-3"
    assert MODELS == ("sync-3", "lipsync-2-pro", "lipsync-2")
    assert "env:SYNC_API_KEY" in tool.dependencies
    assert any("upload" in effect for effect in tool.side_effects)


def test_local_wav2lip_tool_is_unchanged():
    assert LipSync().provider == "wav2lip"
    assert LipSync().runtime.value == "local_gpu"


def test_registry_discovers_sync_lipsync(monkeypatch, isolated_tool_registry):
    monkeypatch.delenv("SYNC_API_KEY", raising=False)
    isolated_tool_registry.discover("tools")
    tool = isolated_tool_registry.get("sync_lipsync")
    assert tool is not None
    assert tool.capability == "avatar"
    assert tool.get_status() == ToolStatus.UNAVAILABLE


def test_status_follows_api_key(monkeypatch):
    monkeypatch.delenv("SYNC_API_KEY", raising=False)
    assert SyncLipSync().get_status() == ToolStatus.UNAVAILABLE
    monkeypatch.setenv("SYNC_API_KEY", "sk-test")
    assert SyncLipSync().get_status() == ToolStatus.AVAILABLE


def test_agent_skill_exists():
    for skill in SyncLipSync.agent_skills:
        assert (REPO_ROOT / ".agents" / "skills" / skill / "SKILL.md").exists()


def test_pipelines_offer_sync_lipsync_next_to_lip_sync():
    import yaml

    for name in ("localization-dub", "avatar-spokesperson"):
        spec = yaml.safe_load((REPO_ROOT / "pipeline_defs" / f"{name}.yaml").read_text())
        stages = [s for s in spec["stages"] if "lip_sync" in (s.get("tools_available") or [])]
        assert stages, name
        for stage in stages:
            assert "sync_lipsync" in stage["tools_available"]
            assert "sync_lipsync" in stage["optional_tools"]
            assert "sync_lipsync" not in (stage.get("required_tools") or [])


def test_estimate_requires_quote_but_resume_is_free():
    tool = SyncLipSync()
    with pytest.raises(PriceQuoteRequired):
        tool.estimate_cost({"video_url": "https://x/v.mp4", "audio_url": "https://x/a.wav"})
    assert tool.estimate_cost({"resume_job": {"idempotency_key": "k", "quoted_cost_usd": 0.4}}) == 0.4
    assert tool.dry_run({"video_url": "https://x/v.mp4"})["cost_status"] == "quote_required"


# ------------------------------------------------------------------
# Request building
# ------------------------------------------------------------------

def test_default_request_uses_sync3_and_bounce():
    body = SyncLipSync().build_request(
        {"video_url": "https://example.com/v.mp4", "audio_url": "https://example.com/a.wav"}
    )
    assert body == {
        "model": "sync-3",
        "input": [
            {"type": "video", "url": "https://example.com/v.mp4"},
            {"type": "audio", "url": "https://example.com/a.wav"},
        ],
        "options": {"sync_mode": "bounce"},
    }


def test_image_input_is_sync3_only(media):
    body = SyncLipSync().build_request({"image_path": str(media["image"]), "audio_url": "https://x/a.wav"})
    assert body["input"][0]["type"] == "image"
    assert "options" not in body  # sync_mode is ignored for images
    with pytest.raises(ValueError, match="requires sync-3"):
        SyncLipSync().build_request(
            {"image_url": "https://x/p.png", "audio_url": "https://x/a.wav", "model": "lipsync-2"}
        )
    with pytest.raises(ValueError, match="not supported for image"):
        SyncLipSync().build_request(
            {"image_url": "https://x/p.png", "audio_url": "https://x/a.wav",
             "active_speaker_detection": {"auto_detect": True}}
        )


@pytest.mark.parametrize("option", ["temperature", "occlusion_detection_enabled", "reasoning_enabled"])
def test_sync3_rejects_options_it_manages_itself(option):
    inputs = {"video_url": "https://x/v.mp4", "audio_url": "https://x/a.wav", "options": {option: True}}
    with pytest.raises(ValueError, match="sync-3 manages"):
        SyncLipSync().build_request(inputs)
    body = SyncLipSync().build_request({**inputs, "model": "lipsync-2-pro"})
    assert body["options"][option] is True


def test_active_speaker_and_sync_mode_pass_through():
    body = SyncLipSync().build_request({
        "video_url": "https://x/v.mp4",
        "audio_url": "https://x/a.wav",
        "model": "lipsync-2",
        "sync_mode": "remap",
        "active_speaker_detection": {"auto_detect": True},
    })
    assert body["model"] == "lipsync-2"
    assert body["options"] == {"sync_mode": "remap", "active_speaker_detection": {"auto_detect": True}}


@pytest.mark.parametrize(
    "inputs, message",
    [
        ({"audio_url": "https://x/a.wav"}, "exactly one of video_path"),
        ({"video_url": "https://x/v.mp4", "image_url": "https://x/p.png", "audio_url": "https://x/a.wav"},
         "exactly one of video_path"),
        ({"video_url": "https://x/v.mp4"}, "exactly one of audio_path"),
        ({"video_url": "http://x/v.mp4", "audio_url": "https://x/a.wav"}, "HTTPS"),
        ({"video_path": "/nope/missing.mp4", "audio_url": "https://x/a.wav"}, "not found"),
        ({"video_url": "https://x/v.mp4", "audio_url": "https://x/a.wav", "model": "wav2lip"}, "Unsupported"),
        ({"video_url": "https://x/v.mp4", "audio_url": "https://x/a.wav", "sync_mode": "stretch"}, "sync_mode"),
    ],
)
def test_invalid_inputs_are_rejected(inputs, message):
    with pytest.raises(ValueError, match=message):
        SyncLipSync().build_request(inputs)


# ------------------------------------------------------------------
# Lifecycle
# ------------------------------------------------------------------

def test_local_files_upload_then_generate_then_download(fake, media, tmp_path):
    add_upload_routes(fake)
    fake.add("POST", "/generate", FakeResponse(201, {"id": GEN_ID, "status": "PENDING"}))
    fake.add("GET", f"/generate/{GEN_ID}",
             {"id": GEN_ID, "status": "PROCESSING"},
             {"id": GEN_ID, "status": "COMPLETED", "outputUrl": OUTPUT_URL, "outputDuration": 4.2})
    job_path = tmp_path / "job.json"

    result = SyncLipSync().execute({
        "video_path": str(media["video"]),
        "audio_path": str(media["audio"]),
        "job_path": str(job_path),
        "poll_interval": 0.01,
    })

    assert result.success, result.error
    assert result.data["generation_id"] == GEN_ID
    assert result.data["model"] == "sync-3"
    assert result.data["output"] == str(media["video"].with_name("speaker_sync.mp4"))
    assert result.artifacts == [result.data["output"]]

    # Presigned PUTs never carry the API key.
    puts = [c for c in fake.calls if c["method"] == "PUT"]
    assert len(puts) == 2 and all("x-api-key" not in c["headers"] for c in puts)
    assert [c["json"]["type"] for c in fake.posts_to("/assets")] == ["VIDEO", "AUDIO"]

    submit = fake.posts_to("/generate")[0]
    assert submit["headers"]["x-api-key"] == "sk-test"
    assert submit["headers"]["Idempotency-Key"]
    assert submit["json"]["input"] == [
        {"type": "video", "assetId": "asset-video"},
        {"type": "audio", "assetId": "asset-audio"},
    ]
    saved = json.loads(job_path.read_text())
    assert saved["id"] == GEN_ID
    assert saved["idempotency_key"] == submit["headers"]["Idempotency-Key"]


def test_idempotency_key_is_saved_before_submit(fake, tmp_path):
    job_path = tmp_path / "job.json"
    fake.add("POST", "/generate", ConnectionError("connection reset"))

    result = SyncLipSync().execute({
        "video_url": "https://x/v.mp4", "audio_url": "https://x/a.wav", "job_path": str(job_path),
    })

    assert not result.success
    assert result.data["retryable"] is True
    saved = json.loads(job_path.read_text())
    assert saved["idempotency_key"] == result.data["resume_job"]["idempotency_key"]
    assert "id" not in saved


def test_resume_without_id_replays_same_key_and_body(fake, tmp_path):
    job = {
        "tool": "sync_lipsync",
        "model": "sync-3",
        "idempotency_key": "key-123",
        "request": {"model": "sync-3", "input": [{"type": "video", "url": "https://x/v.mp4"},
                                                 {"type": "audio", "url": "https://x/a.wav"}]},
        "output_path": "out.mp4",
    }
    fake.add("POST", "/generate", FakeResponse(201, {"id": GEN_ID, "status": "PENDING"}))
    fake.add("GET", f"/generate/{GEN_ID}", {"id": GEN_ID, "status": "COMPLETED", "outputUrl": OUTPUT_URL})

    result = SyncLipSync().execute({"resume_job": job, "poll_interval": 0.01, "output_path": str(tmp_path / "out.mp4")})

    assert result.success, result.error
    submit = fake.posts_to("/generate")[0]
    assert submit["headers"]["Idempotency-Key"] == "key-123"
    assert submit["json"] == job["request"]
    assert not fake.posts_to("/assets/upload")


def test_resume_with_id_only_polls(fake, tmp_path):
    job = {"tool": "sync_lipsync", "model": "sync-3", "idempotency_key": "k", "id": GEN_ID,
           "request": {}, "output_path": "out.mp4"}
    fake.add("GET", f"/generate/{GEN_ID}", {"id": GEN_ID, "status": "COMPLETED", "outputUrl": OUTPUT_URL})
    result = SyncLipSync().execute({"resume_job": job, "poll_interval": 0.01, "output_path": str(tmp_path / "out.mp4")})
    assert result.success
    assert not fake.posts_to("/generate")


def test_foreign_resume_job_is_rejected(fake):
    result = SyncLipSync().execute({"resume_job": {"tool": "heygen_avatar", "video_id": "x"}})
    assert not result.success
    assert "does not belong" in result.error


def test_poll_timeout_returns_resume_job(fake):
    fake.add("POST", "/generate", FakeResponse(201, {"id": GEN_ID, "status": "PENDING"}))
    fake.add("GET", f"/generate/{GEN_ID}", {"id": GEN_ID, "status": "PROCESSING"})
    result = SyncLipSync().execute({
        "video_url": "https://x/v.mp4", "audio_url": "https://x/a.wav",
        "poll_timeout": 0.05, "poll_interval": 0.01,
    })
    assert not result.success
    assert result.data["retryable"] is True
    assert result.data["resume_job"]["id"] == GEN_ID


@pytest.mark.parametrize("status", ["FAILED", "REJECTED"])
def test_terminal_failures_surface_error_code(fake, status):
    fake.add("POST", "/generate", FakeResponse(201, {"id": GEN_ID, "status": "PENDING"}))
    fake.add("GET", f"/generate/{GEN_ID}",
             {"id": GEN_ID, "status": status, "error": "No face detected", "errorCode": "no_face_detected"})
    result = SyncLipSync().execute({
        "video_url": "https://x/v.mp4", "audio_url": "https://x/a.wav", "poll_interval": 0.01,
    })
    assert not result.success
    assert result.data["error_code"] == "no_face_detected"
    assert "No face detected" in result.error


def test_no_op_is_not_reported_as_a_lipsync(fake):
    fake.add("POST", "/generate", FakeResponse(201, {"id": GEN_ID, "status": "PENDING"}))
    fake.add("GET", f"/generate/{GEN_ID}",
             {"id": GEN_ID, "status": "NO_OP", "outputUrl": OUTPUT_URL, "error": "No face found"})
    result = SyncLipSync().execute({
        "video_url": "https://x/v.mp4", "audio_url": "https://x/a.wav", "poll_interval": 0.01,
    })
    assert not result.success
    assert "NO_OP" in result.error
    assert not result.artifacts


def test_concurrency_limit_is_retryable_with_same_job(fake):
    fake.add("POST", "/generate", FakeResponse(
        429, {"errorCode": "concurrency_limit_reached", "message": "Too many", "retryAfterSeconds": 30}))
    result = SyncLipSync().execute({"video_url": "https://x/v.mp4", "audio_url": "https://x/a.wav"})
    assert not result.success
    assert result.data["retryable"] is True
    assert result.data["resume_job"]["idempotency_key"]
    assert "30s" in result.error


def test_plan_errors_need_the_user(fake):
    fake.add("POST", "/generate", FakeResponse(402, {"errorCode": "insufficient_credits", "message": "No credits"}))
    result = SyncLipSync().execute({"video_url": "https://x/v.mp4", "audio_url": "https://x/a.wav"})
    assert not result.success
    assert result.data["retryable"] is False
    assert result.data["needs_user_action"] is True
    assert "sync.so/billing" in result.error


def test_missing_api_key(monkeypatch):
    monkeypatch.delenv("SYNC_API_KEY", raising=False)
    result = SyncLipSync().execute({"video_url": "https://x/v.mp4", "audio_url": "https://x/a.wav"})
    assert not result.success
    assert "SYNC_API_KEY" in result.error


def test_dry_run_quotes_without_uploading(fake, media, monkeypatch):
    monkeypatch.setattr(SyncLipSync, "_speech_seconds", staticmethod(lambda inputs: 12.5))
    fake.add("POST", "/generations/estimate", {"estimatedGenerationCost": 1.23, "estimatedFrameCount": 300})
    result = SyncLipSync().execute({
        "video_path": str(media["video"]), "audio_path": str(media["audio"]), "dry_run": True,
    })
    assert result.success
    assert result.data["quoted_cost_usd"] == 1.23
    assert result.data["cost_status"] == "quoted"
    assert fake.posts_to("/generations/estimate")[0]["json"] == {"model": "sync-3", "duration": 12.5}
    assert [c["url"] for c in fake.calls] == [BASE + "/generations/estimate"]


def test_dry_run_without_duration_asks_for_one(fake):
    result = SyncLipSync().execute({"video_url": "https://x/v.mp4", "audio_url": "https://x/a.wav", "dry_run": True})
    assert result.success
    assert result.data["cost_status"] == "quote_required"
    assert not fake.calls


def test_base_url_override(fake, monkeypatch):
    monkeypatch.setenv("SYNC_API_BASE_URL", "https://staging.sync.so/v2/")
    fake.add("POST", "/generate", FakeResponse(402, {"errorCode": "insufficient_credits", "message": "x"}))
    SyncLipSync().execute({"video_url": "https://x/v.mp4", "audio_url": "https://x/a.wav"})
    assert fake.calls[0]["url"] == "https://staging.sync.so/v2/generate"
