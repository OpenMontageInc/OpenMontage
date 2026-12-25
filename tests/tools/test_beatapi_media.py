"""Mocked execution, idempotency, resume_job, and secret-redaction tests for BeatAPI tools."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tools import beatapi_client
from tools.graphics.beatapi_image import BeatAPIImage
from tools.video.beatapi_video import BeatAPIVideo


class _FakeResponse:
    def __init__(
        self,
        status_code: int = 200,
        json_body: Any = None,
        text: str = "",
        content: bytes = b"",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status_code = status_code
        self._json_body = json_body
        self.text = text or (json.dumps(json_body) if json_body is not None else "")
        self.content = content
        self.headers = headers or {}
        self.reason = "OK" if status_code < 400 else "Error"

    def json(self) -> Any:
        if self._json_body is None:
            raise ValueError("No JSON body")
        return self._json_body

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


@pytest.fixture(autouse=True)
def _set_fake_key(monkeypatch):
    monkeypatch.setenv("BEATAPI_API_KEY", "sk-beatapi-super-secret-token-999")
    monkeypatch.delenv("BEATAPI_BASE_URL", raising=False)
    monkeypatch.setattr("time.sleep", lambda *_args, **_kwargs: None)


class TestBeatAPIVideoLifecycleAndIdempotency:
    def test_video_dry_run_never_uploads_or_posts(self, monkeypatch, tmp_path):
        import requests

        def _forbid(*args, **kwargs):
            raise AssertionError("dry_run must not make any network call")

        monkeypatch.setattr(requests, "post", _forbid)
        monkeypatch.setattr(requests, "get", _forbid)
        local_ref = tmp_path / "ref.png"
        local_ref.write_bytes(b"\x89PNG\r\n\x1a\nfake")

        res = BeatAPIVideo().execute(
            {
                "prompt": "neon skyline drone shot",
                "model": "muse-video-2",
                "duration": 8,
                "reference_image_paths": [str(local_ref)],
                "dry_run": True,
            }
        )
        assert res.success is True
        assert res.cost_usd == 0.0
        assert res.data["dry_run"] is True
        assert res.data["estimated_cost_usd"] == pytest.approx(0.08)
        assert res.data["request"]["reference_images"] == ["https://dry-run.invalid/ref.png"]
        assert res.data["local_files"] == [str(local_ref)]

    def test_video_full_submit_upload_poll_download_and_provenance(self, monkeypatch, tmp_path):
        import requests

        calls: list[tuple[str, str]] = []
        frame = tmp_path / "start.png"
        frame.write_bytes(b"\x89PNG\r\n\x1a\nframe-bytes")
        out_file = tmp_path / "shot.mp4"
        job_file = tmp_path / "shot.job.json"

        def fake_post(url, headers=None, json=None, files=None, timeout=None):
            calls.append(("POST", url))
            assert headers["Authorization"] == "Bearer sk-beatapi-super-secret-token-999"
            if url.endswith("/v1/files"):
                assert "file" in files
                return _FakeResponse(201, {"data": {"id": "file_1", "url": "https://files.beatapi.io/u/start.png"}})
            if url.endswith("/v1/videos/tasks"):
                assert headers.get("Idempotency-Key")
                assert json["model"] == "seedance-2.6"
                assert json["images"] == ["https://files.beatapi.io/u/start.png"]
                assert json["duration"] == 8
                return _FakeResponse(
                    201,
                    {"data": {"id": "task_vid_001", "status": "queued", "request_id": "req_create_1"}},
                )
            raise AssertionError(f"Unexpected POST {url}")

        poll_states = iter(
            [
                _FakeResponse(200, {"data": {"id": "task_vid_001", "status": "processing", "poll_after_seconds": 1}}),
                _FakeResponse(
                    200,
                    {
                        "data": {
                            "id": "task_vid_001",
                            "status": "succeeded",
                            "request_id": "req_poll_2",
                            "output": {
                                "url": "https://files.beatapi.io/out/vid1.mp4",
                                "media": [{"type": "video", "url": "https://files.beatapi.io/out/vid1.mp4", "mime_type": "video/mp4"}],
                            },
                            "usage": {
                                "credits_reserved": 1.570248,
                                "credits_charged": 1.570248,
                                "credits_settled": 1.570248,
                                "credits_refunded": 0,
                            },
                        }
                    },
                ),
            ]
        )

        def fake_get(url, headers=None, timeout=None):
            calls.append(("GET", url))
            if "/v1/tasks/task_vid_001" in url:
                return next(poll_states)
            if url == "https://files.beatapi.io/out/vid1.mp4":
                return _FakeResponse(200, content=b"\x00\x00\x00\x18ftypmp42fakevideo")
            raise AssertionError(f"Unexpected GET {url}")

        monkeypatch.setattr(requests, "post", fake_post)
        monkeypatch.setattr(requests, "get", fake_get)
        monkeypatch.setattr("tools.video._shared.probe_output", lambda _p: {"width": 1280, "height": 720, "duration": 8.0})

        res = BeatAPIVideo().execute(
            {
                "prompt": "camera glides forward from the doorway",
                "model": "seedance-2.6",
                "duration": 8,
                "resolution": "720p",
                "reference_image_path": str(frame),
                "output_path": str(out_file),
                "job_path": str(job_file),
            }
        )
        assert res.success is True
        assert res.artifacts == [str(out_file)]
        assert out_file.read_bytes().startswith(b"\x00\x00\x00\x18ftyp")
        assert res.cost_usd == pytest.approx(1.570248)
        assert res.data["cost_status"] == "settled"
        assert res.data["task_id"] == "task_vid_001"
        assert res.data["request_id"] == "req_poll_2"
        assert res.data["resume_job"]["task_id"] == "task_vid_001"
        assert job_file.is_file()
        assert json.loads(job_file.read_text(encoding="utf-8"))["task_id"] == "task_vid_001"
        assert sum(1 for m, u in calls if m == "POST" and u.endswith("/v1/videos/tasks")) == 1

    def test_p1_create_timeout_never_resubmits_and_reports_outcome_unknown(self, monkeypatch, tmp_path):
        import requests

        post_count = 0

        def fake_post(url, **kwargs):
            nonlocal post_count
            post_count += 1
            raise requests.exceptions.ReadTimeout("timed out after reading 60s with sk-beatapi-super-secret-token-999")

        monkeypatch.setattr(requests, "post", fake_post)
        res = BeatAPIVideo().execute(
            {
                "prompt": "slow ocean waves",
                "model": "muse-video-2",
                "duration": 6,
                "output_path": str(tmp_path / "waves.mp4"),
            }
        )
        assert res.success is False
        assert post_count == 1
        assert res.cost_usd == 0.0
        assert res.data["outcome_unknown"] is True
        assert res.data["retryable"] is False
        assert res.data["idempotency_key"]
        assert "sk-beatapi-super-secret-token-999" not in (res.error or "")
        assert "[REDACTED]" in (res.error or "")

    def test_p1_create_504_html_and_201_missing_id_report_outcome_unknown(self, monkeypatch, tmp_path):
        import requests

        # 504 HTML gateway timeout -> outcome_unknown, retryable=False, zero retry
        posts = 0

        def fake_post_504(url, **kwargs):
            nonlocal posts
            posts += 1
            return _FakeResponse(504, json_body=None, text="<html>504 Gateway Time-out</html>")

        monkeypatch.setattr(requests, "post", fake_post_504)
        res_504 = BeatAPIVideo().execute({"prompt": "storm clouds", "output_path": str(tmp_path / "a.mp4")})
        assert res_504.success is False
        assert posts == 1
        assert res_504.data["outcome_unknown"] is True
        assert res_504.data["retryable"] is False
        assert res_504.data["status"] == 504
        assert res_504.data["idempotency_key"]

        # 201 missing or whitespace-only data.id -> outcome_unknown, retryable=False
        def fake_post_missing_id(url, **kwargs):
            nonlocal posts
            posts += 1
            return _FakeResponse(201, {"data": {"status": "queued"}})

        monkeypatch.setattr(requests, "post", fake_post_missing_id)
        res_noid = BeatAPIVideo().execute({"prompt": "storm clouds", "output_path": str(tmp_path / "b.mp4")})
        assert res_noid.success is False
        assert posts == 2
        assert res_noid.data["outcome_unknown"] is True
        assert res_noid.data["retryable"] is False
        assert res_noid.data["idempotency_key"]

        def fake_post_blank_id(url, **kwargs):
            nonlocal posts
            posts += 1
            return _FakeResponse(201, {"data": {"id": "   ", "status": "queued"}})

        monkeypatch.setattr(requests, "post", fake_post_blank_id)
        res_blank = BeatAPIVideo().execute({"prompt": "storm clouds", "output_path": str(tmp_path / "b2.mp4")})
        assert res_blank.success is False
        assert posts == 3
        assert res_blank.data["outcome_unknown"] is True
        assert res_blank.data["retryable"] is False
        assert res_blank.data["idempotency_key"]

        # 409 idempotency_conflict -> propagates idempotency_key
        def fake_post_409(url, **kwargs):
            return _FakeResponse(
                409,
                {"error": {"code": "idempotency_conflict", "message": "Request still running", "retryable": False}},
            )

        monkeypatch.setattr(requests, "post", fake_post_409)
        res_409 = BeatAPIVideo().execute({"prompt": "storm clouds", "output_path": str(tmp_path / "c.mp4")})
        assert res_409.success is False
        assert res_409.data["code"] == "idempotency_conflict"
        assert res_409.data["idempotency_key"]

    def test_p1_execute_does_not_swallow_price_quote_required_or_empty_resume_job(self, monkeypatch, tmp_path):
        import requests

        def _forbid(*args, **kwargs):
            raise AssertionError("Must fail closed before any upload or POST")

        monkeypatch.setattr(requests, "post", _forbid)
        monkeypatch.setattr(requests, "get", _forbid)

        # Missing reference_video_seconds on seedance-2.6 v2v -> fail closed, zero POST
        res_quote = BeatAPIVideo().execute(
            {
                "prompt": "follow the reference camera",
                "model": "seedance-2.6",
                "duration": 8,
                "resolution": "720p",
                "reference_videos": ["https://files.example.com/in.mp4"],
                "output_path": str(tmp_path / "v2v.mp4"),
            }
        )
        assert res_quote.success is False
        assert res_quote.data["code"] == "price_quote_required"
        assert res_quote.cost_usd == 0.0

        # Explicit empty or None resume_job must fail closed, never resubmit POST
        res_empty = BeatAPIVideo().execute(
            {"prompt": "should not submit", "resume_job": {}, "output_path": str(tmp_path / "x.mp4")}
        )
        assert res_empty.success is False
        assert "resume_job" in (res_empty.error or "")

        res_none = BeatAPIVideo().execute(
            {"prompt": "should not submit", "resume_job": None, "output_path": str(tmp_path / "x2.mp4")}
        )
        assert res_none.success is False
        assert "resume_job" in (res_none.error or "")

    def test_p2_poll_respects_server_poll_after_seconds_and_deadline_boundary(self, monkeypatch):
        import requests

        slept: list[float] = []
        monkeypatch.setattr("time.sleep", lambda s: slept.append(s))

        responses = iter(
            [
                _FakeResponse(200, {"data": {"id": "task_p1", "status": "processing", "poll_after_seconds": 8}}),
                _FakeResponse(200, {"data": {"id": "task_p1", "status": "processing", "poll_after_seconds": True}}),
                _FakeResponse(200, {"data": {"id": "task_p1", "status": "succeeded", "output": {"url": "https://files.beatapi.io/o.mp4"}}}),
            ]
        )
        monkeypatch.setattr(requests, "get", lambda *a, **kw: next(responses))
        result = beatapi_client.poll_task("task_p1", "sk-beatapi-super-secret-token-999", timeout=60.0, interval=3.0)
        assert result["status"] == "succeeded"
        # First poll used server's 8s (NOT min(8, 3)=3s); second ignored bool True and fell back to 3s.
        assert slept[0] == pytest.approx(8.0)
        assert slept[1] == pytest.approx(3.0)

        # Deadline boundary & per-GET timeout budget capping:
        # 1) get_task receives timeout capped to remaining deadline (<= 1.0s when poll_timeout=1.0s)
        # 2) once monotonic reaches deadline, do NOT issue an extra GET.
        seen_timeouts: list[float] = []

        def fake_get_once(*a, **kw):
            seen_timeouts.append(kw["timeout"])
            return _FakeResponse(200, {"data": {"id": "task_p2", "status": "processing", "poll_after_seconds": 5}})

        ticks = iter([0.0, 0.25, 1.0])
        monkeypatch.setattr("time.monotonic", lambda: next(ticks, 1.0))
        monkeypatch.setattr(requests, "get", fake_get_once)
        with pytest.raises(TimeoutError, match="task_p2"):
            beatapi_client.poll_task("task_p2", "sk-beatapi-super-secret-token-999", timeout=1.0, interval=2.0, request_timeout=30.0)
        assert len(seen_timeouts) == 1
        assert seen_timeouts[0] == pytest.approx(0.75)
        assert seen_timeouts[0] <= 1.0

        # Non-finite or boolean timeout/interval rejected fail-closed.
        with pytest.raises(ValueError, match="finite positive"):
            beatapi_client.poll_task("task_p2", "sk-beatapi-super-secret-token-999", timeout=float("nan"), interval=1.0)

    def test_p1_poll_timeout_preserves_task_id_and_resume_job_polls_without_post(self, monkeypatch, tmp_path):
        import requests

        post_calls = 0
        get_calls = 0
        job_file = tmp_path / "checkpoint.json"
        out_file = tmp_path / "recovered.mp4"

        def fake_post(url, **kwargs):
            nonlocal post_calls
            post_calls += 1
            return _FakeResponse(201, {"data": {"id": "task_resume_42", "status": "queued"}})

        def fake_get_timeout(url, **kwargs):
            nonlocal get_calls
            get_calls += 1
            return _FakeResponse(200, {"data": {"id": "task_resume_42", "status": "processing", "poll_after_seconds": 1}})

        # Make monotonic advance past poll_timeout on second check.
        ticks = iter([0.0, 0.0, 999.0])
        monkeypatch.setattr("time.monotonic", lambda: next(ticks, 999.0))
        monkeypatch.setattr(requests, "post", fake_post)
        monkeypatch.setattr(requests, "get", fake_get_timeout)

        first = BeatAPIVideo().execute(
            {
                "prompt": "sunrise over alpine ridge",
                "model": "muse-video-2",
                "duration": 10,
                "poll_timeout": 5.0,
                "poll_interval": 1.0,
                "job_path": str(job_file),
                "output_path": str(out_file),
            }
        )
        assert first.success is False
        assert post_calls == 1
        assert first.data["task_id"] == "task_resume_42"
        assert first.data["retryable"] is True
        resume_job = first.data["resume_job"]
        assert resume_job["task_id"] == "task_resume_42"
        assert json.loads(job_file.read_text(encoding="utf-8"))["task_id"] == "task_resume_42"

        # Now resume: POST must NOT be called at all!
        def _forbid_post(*args, **kwargs):
            raise AssertionError("resume_job must NEVER resubmit POST /v1/videos/tasks")

        def fake_get_resume(url, **kwargs):
            if "/v1/tasks/task_resume_42" in url:
                return _FakeResponse(
                    200,
                    {
                        "data": {
                            "id": "task_resume_42",
                            "status": "succeeded",
                            "output": {"url": "https://files.beatapi.io/out/42.mp4", "media": [{"type": "video", "url": "https://files.beatapi.io/out/42.mp4"}]},
                            "usage": {"credits_settled": 0.10, "credits_charged": 0.10, "credits_reserved": 0.10, "credits_refunded": 0},
                        }
                    },
                )
            if url == "https://files.beatapi.io/out/42.mp4":
                return _FakeResponse(200, content=b"mp4-recovered-bytes")
            raise AssertionError(f"Unexpected GET {url}")

        ticks2 = iter([0.0, 0.1, 0.2])
        monkeypatch.setattr("time.monotonic", lambda: next(ticks2, 0.3))
        monkeypatch.setattr(requests, "post", _forbid_post)
        monkeypatch.setattr(requests, "get", fake_get_resume)
        monkeypatch.setattr("tools.video._shared.probe_output", lambda _p: {})

        # Notice: no prompt needed on resume_job!
        second = BeatAPIVideo().execute(
            {
                "resume_job": resume_job,
                "output_path": str(out_file),
            }
        )
        assert second.success is True
        assert post_calls == 1
        assert second.data["task_id"] == "task_resume_42"
        assert out_file.read_bytes() == b"mp4-recovered-bytes"
        assert second.cost_usd == pytest.approx(0.10)

    def test_p1_interrupted_download_preserves_resume_job_and_recovers_without_post(self, monkeypatch, tmp_path):
        import requests

        out_file = tmp_path / "dl.mp4"
        post_calls = 0

        def fake_post(url, **kwargs):
            nonlocal post_calls
            post_calls += 1
            return _FakeResponse(201, {"data": {"id": "task_dl_7", "status": "queued"}})

        def fake_get_broken_dl(url, **kwargs):
            if "/v1/tasks/task_dl_7" in url:
                return _FakeResponse(
                    200,
                    {
                        "data": {
                            "id": "task_dl_7",
                            "status": "succeeded",
                            "output": {"url": "https://files.beatapi.io/out/dl7.mp4", "media": []},
                            "usage": {"credits_settled": 0.08},
                        }
                    },
                )
            raise requests.exceptions.ConnectionError("connection reset mid-download")

        monkeypatch.setattr(requests, "post", fake_post)
        monkeypatch.setattr(requests, "get", fake_get_broken_dl)

        failed_dl = BeatAPIVideo().execute(
            {"prompt": "city timelapse", "model": "muse-video-2", "duration": 8, "output_path": str(out_file)}
        )
        assert failed_dl.success is False
        assert post_calls == 1
        assert failed_dl.data["task_id"] == "task_dl_7"
        assert failed_dl.data["resume_job"]["task_id"] == "task_dl_7"

        def _forbid_post(*args, **kwargs):
            raise AssertionError("resume after download interruption must not POST")

        def fake_get_ok(url, **kwargs):
            if "/v1/tasks/task_dl_7" in url:
                return _FakeResponse(
                    200,
                    {
                        "data": {
                            "id": "task_dl_7",
                            "status": "succeeded",
                            "output": {"url": "https://files.beatapi.io/out/dl7.mp4", "media": []},
                            "usage": {"credits_settled": 0.08},
                        }
                    },
                )
            return _FakeResponse(200, content=b"video-ok")

        monkeypatch.setattr(requests, "post", _forbid_post)
        monkeypatch.setattr(requests, "get", fake_get_ok)
        monkeypatch.setattr("tools.video._shared.probe_output", lambda _p: {})

        recovered = BeatAPIVideo().execute({"resume_job": failed_dl.data["resume_job"], "output_path": str(out_file)})
        assert recovered.success is True
        assert out_file.read_bytes() == b"video-ok"
        assert recovered.cost_usd == pytest.approx(0.08)

    def test_api_key_is_redacted_in_http_and_task_errors(self, monkeypatch, tmp_path):
        import requests

        secret = "sk-beatapi-super-secret-token-999"

        def fake_post_401(url, **kwargs):
            return _FakeResponse(
                401,
                {
                    "error": {
                        "code": "invalid_api_key",
                        "message": f"Rejected Authorization: Bearer {secret}",
                        "retryable": False,
                        "request_id": "req_401",
                    }
                },
            )

        monkeypatch.setattr(requests, "post", fake_post_401)
        res = BeatAPIVideo().execute({"prompt": "test", "output_path": str(tmp_path / "x.mp4")})
        assert res.success is False
        assert secret not in (res.error or "")
        assert "[REDACTED]" in (res.error or "")
        assert secret not in json.dumps(res.data)


class TestBeatAPIImageLifecycleAndLayers:
    def test_image_decompose_fails_closed_with_price_quote_required_and_zero_network(self, monkeypatch, tmp_path):
        import requests

        src = tmp_path / "poster.png"
        src.write_bytes(b"\x89PNG\r\n\x1a\nposter")
        out = tmp_path / "layers.png"

        def _forbid(*args, **kwargs):
            raise AssertionError("decompose execute() must fail closed on PriceQuoteRequired without uploading or POSTing")

        monkeypatch.setattr(requests, "post", _forbid)
        monkeypatch.setattr(requests, "get", _forbid)

        res = BeatAPIImage().execute(
            {
                "prompt": "separate subject and backdrop",
                "model": "nano-banana-3",
                "generation_mode": "decompose",
                "resolution": "1K",
                "image_path": str(src),
                "output_path": str(out),
            }
        )
        assert res.success is False
        assert res.cost_usd == 0.0
        assert res.data["code"] == "price_quote_required"
        assert res.data["retryable"] is False

    def test_image_multi_layer_resume_downloads_all_artifacts(self, monkeypatch, tmp_path):
        import requests

        out = tmp_path / "layers.png"
        monkeypatch.setattr(requests, "post", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("resume must not POST")))

        def fake_get(url, **kwargs):
            if "/v1/tasks/task_img_layers" in url:
                return _FakeResponse(
                    200,
                    {
                        "data": {
                            "id": "task_img_layers",
                            "status": "succeeded",
                            "output": {
                                "url": "https://files.beatapi.io/out/bg.png",
                                "media": [
                                    {"type": "image", "url": "https://files.beatapi.io/out/bg.png", "mime_type": "image/png"},
                                    {"type": "image", "url": "https://files.beatapi.io/out/fg.png", "mime_type": "image/png"},
                                ],
                            },
                            "usage": {"credits_settled": 0.045},
                        }
                    },
                )
            if url.endswith("bg.png"):
                return _FakeResponse(200, content=b"bg-png-bytes")
            if url.endswith("fg.png"):
                return _FakeResponse(200, content=b"fg-png-bytes")
            raise AssertionError(url)

        monkeypatch.setattr(requests, "get", fake_get)

        res = BeatAPIImage().execute(
            {
                "resume_job": {
                    "id": "task_img_layers",
                    "task_id": "task_img_layers",
                    "tool": "beatapi_image",
                    "model": "nano-banana-3",
                    "generation_mode": "decompose",
                    "request": {"model": "nano-banana-3", "layers": True, "resolution": "1K"},
                },
                "output_path": str(out),
            }
        )
        assert res.success is True
        assert len(res.artifacts) == 2
        assert Path(res.artifacts[0]).read_bytes() == b"bg-png-bytes"
        assert Path(res.artifacts[1]).read_bytes() == b"fg-png-bytes"
        assert res.cost_usd == pytest.approx(0.045)
        assert res.data["cost_status"] == "settled"

    def test_image_task_failed_surfaces_error_and_redacts_secret(self, monkeypatch, tmp_path):
        import requests

        secret = "sk-beatapi-super-secret-token-999"

        def fake_post(url, **kwargs):
            return _FakeResponse(201, {"data": {"id": "task_img_fail", "status": "queued"}})

        def fake_get(url, **kwargs):
            return _FakeResponse(
                200,
                {
                    "data": {
                        "id": "task_img_fail",
                        "status": "failed",
                        "error_code": "content_policy_violation",
                        "error_message": f"Blocked input for key {secret}",
                        "usage": {"credits_reserved": 0.008, "credits_settled": 0.0, "credits_refunded": 0.008, "credits_charged": 0.0},
                    }
                },
            )

        monkeypatch.setattr(requests, "post", fake_post)
        monkeypatch.setattr(requests, "get", fake_get)

        res = BeatAPIImage().execute(
            {"prompt": "blocked prompt", "model": "muse-image-2", "output_path": str(tmp_path / "fail.png")}
        )
        assert res.success is False
        assert res.data["code"] == "content_policy_violation"
        assert res.data["task_id"] == "task_img_fail"
        assert res.data["usage"]["credits_refunded"] == pytest.approx(0.008)
        assert res.cost_usd == pytest.approx(0.0)
        assert secret not in (res.error or "")
        assert "[REDACTED]" in (res.error or "")

    def test_image_failed_token_billed_task_reports_actual_settled_cost(self, monkeypatch, tmp_path):
        import requests

        monkeypatch.setattr(requests, "post", lambda *a, **kw: _FakeResponse(201, {"data": {"id": "task_nb3_mod", "status": "queued"}}))
        monkeypatch.setattr(
            requests,
            "get",
            lambda *a, **kw: _FakeResponse(
                200,
                {
                    "data": {
                        "id": "task_nb3_mod",
                        "status": "failed",
                        "error_code": "content_policy_violation",
                        "error_message": "Blocked by moderation",
                        "usage": {"credits_reserved": 0.022848, "credits_settled": 0.0042, "credits_charged": 0.0042, "credits_refunded": 0.0},
                    }
                },
            ),
        )
        res = BeatAPIImage().execute(
            {"prompt": "blocked", "model": "nano-banana-3", "output_path": str(tmp_path / "mod.png")}
        )
        assert res.success is False
        assert res.cost_usd == pytest.approx(0.0042)
        assert res.data["cost_status"] == "settled"

    def test_image_default_extension_prefers_response_mime_type_for_nb3_8k_jpeg(self, monkeypatch, tmp_path):
        import requests

        monkeypatch.chdir(tmp_path)
        monkeypatch.setattr(requests, "post", lambda *a, **kw: _FakeResponse(201, {"data": {"id": "task_8k_jpg", "status": "queued"}}))

        def fake_get(url, **kwargs):
            if "/v1/tasks/task_8k_jpg" in url:
                return _FakeResponse(
                    200,
                    {
                        "data": {
                            "id": "task_8k_jpg",
                            "status": "succeeded",
                            "output": {
                                "url": "https://files.beatapi.io/out/8k.jpg",
                                "media": [{"type": "image", "url": "https://files.beatapi.io/out/8k.jpg", "mime_type": "image/jpeg"}],
                            },
                            "usage": {"credits_settled": 0.231336},
                        }
                    },
                )
            return _FakeResponse(200, content=b"\xff\xd8\xff\xe0fake-jpeg")

        monkeypatch.setattr(requests, "get", fake_get)
        res = BeatAPIImage().execute({"prompt": "architectural detail", "model": "nano-banana-3", "resolution": "8K"})
        assert res.success is True
        assert res.artifacts == ["beatapi_task_8k_jpg.jpg"]
        assert (tmp_path / "beatapi_task_8k_jpg.jpg").read_bytes().startswith(b"\xff\xd8\xff")

    def test_image_empty_or_none_resume_job_fails_closed_without_post(self, monkeypatch, tmp_path):
        import requests

        monkeypatch.setattr(requests, "post", lambda *a, **kw: (_ for _ in ()).throw(AssertionError("no POST")))
        res = BeatAPIImage().execute({"prompt": "x", "resume_job": {}, "output_path": str(tmp_path / "x.png")})
        assert res.success is False
        assert "resume_job" in (res.error or "")

        res_none = BeatAPIImage().execute({"prompt": "x", "resume_job": None, "output_path": str(tmp_path / "x2.png")})
        assert res_none.success is False
        assert "resume_job" in (res_none.error or "")

    def test_image_create_timeout_outcome_unknown_never_resubmits(self, monkeypatch, tmp_path):
        import requests

        posts = 0

        def fake_post(url, **kwargs):
            nonlocal posts
            posts += 1
            raise requests.exceptions.Timeout("read timed out")

        monkeypatch.setattr(requests, "post", fake_post)
        res = BeatAPIImage().execute({"prompt": "ceramic bowl", "output_path": str(tmp_path / "bowl.png")})
        assert res.success is False
        assert posts == 1
        assert res.data["outcome_unknown"] is True
        assert res.data["retryable"] is False
        assert res.data["idempotency_key"]
