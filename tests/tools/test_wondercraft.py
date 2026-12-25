"""Contract coverage for the Wondercraft tools. No key, no network: HTTP is faked."""

from __future__ import annotations

import json

import pytest
import requests

import tools.wondercraft_tool as base
from tools.audio.wondercraft_music import WondercraftMusic
from tools.audio.wondercraft_sfx import WondercraftSfx
from tools.base_tool import ToolStatus
from tools.graphics.wondercraft_image import WondercraftImage
from tools.provider_pricing import PriceQuoteRequired
from tools.video.wondercraft_video import WondercraftVideo

KEY = "wc-secret-key-123"
JOB, IMAGE, VIDEO = (f"{n}0000000-0000-4000-8000-000000000000" for n in "123")
RATIOS = ["16:9", "9:16", "1:1"]


def video_model(name, rate, **extra):
    return {
        "id": name, "modes": ["text", "image", "frames", "references", "video_to_video"],
        "resolutions": [{"resolution": "720p", "credits_per_second": rate},
                        {"resolution": "1080p", "credits_per_second": rate * 2}],
        "default_resolution": "720p", "durations": [5, 10], "default_duration": 5,
        "aspect_ratios": RATIOS, "max_reference_images": 3,
        "output_duration_follows_source": True, "bills_source_video_seconds": False, **extra,
    }


def music_model(name, unit, minute=None, flat=None, **extra):
    return {"id": name, "billing_unit": unit, "credits_per_minute": minute,
            "credits_per_generation": flat, "is_default": False, **extra}


def catalogue():
    return {
        "video": [video_model("vid-b", 3.5), video_model("vid-a", 2, modes=["text"])],
        "image": [{"id": "img", "resolutions": ["1080p", "2k"], "default_resolution": "1080p",
                   "aspect_ratios": RATIOS, "supports_reference_images": True, "max_reference_images": None,
                   "credits_by_resolution": {"1080p": 4, "2k": 6.5}}],
        "music": [music_model("sec", "second", 30, is_default=True), music_model("min", "started_minute", 30),
                  music_model("flat", "generation", None, 25), music_model("fixed", "second", 30, fixed_duration_seconds=30)],
        "sound-effect": [{"id": "sfx", "credits_per_sound": 3, "is_default": True}],
    }


def reply(status=200, body=None, content=None, **headers):
    response = requests.Response()
    response.status_code = status
    response._content = content if content is not None else json.dumps(body).encode()
    response.headers.update({k.replace("_", "-"): v for k, v in headers.items()})
    return response


class FakeApi:
    def __init__(self):
        self.calls, self.models, self.start = [], catalogue(), None
        self.states = ["processing", "succeeded"]
        self.done = {"url": "https://cdn.test/a", "duration_ms": 5034, "video_id": VIDEO}
        self.media = {"Content_Type": "video/mp4"}
        self.clip_ms = 5034

    def __call__(self, method, url, **kw):
        self.calls.append((method, url, kw))
        assert kw["allow_redirects"] is False
        assert kw["headers"]["User-Agent"] == "wondercraft-openmontage/0.1"
        if not url.startswith(base.BASE_URL):
            assert "X-API-KEY" not in kw["headers"]
            return reply(content=b"media", **self.media)
        assert kw["headers"]["X-API-KEY"] == KEY
        path = url.removeprefix(base.BASE_URL)
        if path.endswith("/models"):
            return reply(body={"models": self.models[path.split("/")[1]]})
        if path.endswith("/upload"):
            kind = path.split("/")[1]
            assert list(kw["files"]) == [kind]
            return reply(body={"image_id": IMAGE} if kind == "image" else {"video_id": VIDEO, "duration_ms": self.clip_ms})
        if method == "POST":
            if isinstance(self.start, Exception):
                raise self.start
            if self.start is None:
                return reply(body={"job_id": JOB, "estimated_credits": 17.5})
            return self.start
        state = self.states.pop(0) if self.states else "processing"
        return state if isinstance(state, requests.Response) else reply(
            body={"job_id": JOB, "status": state, **(self.done if state != "processing" else {})})

    def posts(self, uploads=False):
        return [c for c in self.calls if c[0] == "POST" and (uploads or not c[1].endswith("/upload"))]


@pytest.fixture
def api(monkeypatch, tmp_path):
    fake = FakeApi()
    monkeypatch.setenv("WONDERCRAFT_API_KEY", KEY)
    monkeypatch.setattr(base.requests, "request", fake)
    monkeypatch.setattr(base.time, "sleep", lambda s: None)
    monkeypatch.setattr(base, "probe_duration", lambda path: 5.034)
    monkeypatch.chdir(tmp_path)
    for name in ("a.png", "b.png", "clip.mp4"):
        (tmp_path / name).write_bytes(name.encode())
    return fake


def run(tool, inputs, **extra):
    """Quote, say yes, execute."""
    plan = tool.dry_run(inputs)
    assert "approval" in plan, plan["quote_reason"]
    return tool.execute({**inputs, "approval": plan["approval"], **extra})


def test_discovery_status_and_cost(monkeypatch):
    from tools.tool_registry import ToolRegistry

    registry = ToolRegistry()
    registry.discover()
    found = {t.name: t.capability for t in registry.get_by_provider("wondercraft")}
    assert found == {"wondercraft_video": "video_generation", "wondercraft_image": "image_generation",
                     "wondercraft_music": "music_generation", "wondercraft_sfx": "sound_effects"}
    for name in found:
        tool = registry.get(name)
        monkeypatch.delenv("WONDERCRAFT_API_KEY", raising=False)
        assert tool.get_status() == ToolStatus.UNAVAILABLE
        assert "WONDERCRAFT_API_KEY is not set" in tool.execute({"prompt": "x"}).error
        monkeypatch.setenv("WONDERCRAFT_API_KEY", KEY)
        assert tool.get_status() == ToolStatus.AVAILABLE
        assert tool.retry_policy.max_retries == 0
        with pytest.raises(PriceQuoteRequired):
            tool.estimate_cost({"prompt": "x"})


# Field names and limits below are the ones published in the API's request schemas.
@pytest.mark.parametrize("tool, inputs, path, body, credits", [
    (WondercraftVideo, {"duration": "10"}, "/video",
     {"model_id": "vid-a", "resolution": "720p", "duration": 10}, 20),
    (WondercraftVideo, {"model": "vid-b", "resolution": "1080p", "aspect_ratio": "9:16"}, "/video",
     {"model_id": "vid-b", "resolution": "1080p", "duration": 5, "aspect_ratio": "9:16"}, 35),
    (WondercraftVideo, {"operation": "image_to_video", "reference_image_path": "a.png"}, "/video",
     {"model_id": "vid-b", "resolution": "720p", "duration": 5, "start_frame_image_id": IMAGE}, 17.5),
    (WondercraftVideo, {"reference_image_path": "a.png", "last_image_path": "b.png"}, "/video",
     {"model_id": "vid-b", "resolution": "720p", "duration": 5, "start_frame_image_id": IMAGE,
      "end_frame_image_id": IMAGE}, 17.5),
    (WondercraftVideo, {"reference_image_paths": ["a.png", IMAGE]}, "/video",
     {"model_id": "vid-b", "resolution": "720p", "duration": 5, "reference_image_ids": [IMAGE, IMAGE]}, 17.5),
    (WondercraftVideo, {"operation": "video_edit", "video_path": "clip.mp4"}, "/video",
     {"model_id": "vid-b", "resolution": "720p", "source_video_id": VIDEO}, 21),
    (WondercraftImage, {"resolution": "2k", "number_of_images": 3, "image_path": "a.png"}, "/image",
     {"model_id": "img", "resolution": "2k", "number_of_images": 3, "reference_image_ids": [IMAGE]}, 19.5),
    (WondercraftMusic, {"duration_seconds": 61}, "/music", {"model_id": "sec", "duration_seconds": 61}, 30.5),
    (WondercraftMusic, {"model": "min", "duration_seconds": 61}, "/music",
     {"model_id": "min", "duration_seconds": 61}, 60),
    (WondercraftMusic, {"model": "flat"}, "/music", {"model_id": "flat"}, 25),
    (WondercraftMusic, {"model": "fixed"}, "/music", {"model_id": "fixed"}, 15),
    (WondercraftSfx, {"duration_seconds": 2.5}, "/sound-effect", {"model_id": "sfx", "duration_seconds": 2.5}, 3),
])
def test_price_and_request_body(api, tool, inputs, path, body, credits):
    inputs = {"prompt": "a red kite", **inputs}
    if tool is WondercraftImage:
        api.done = {"images": [{"image_id": IMAGE, "url": "https://cdn.test/i"}] * 3}
        api.media = {"Content_Type": "image/webp"}
    plan = tool().dry_run(inputs)
    assert plan["estimated_credits"] == plan["approval"]["credits"] == pytest.approx(credits)
    assert plan["would_execute"] is False and plan["estimated_cost_usd"] is None
    waiting = tool().execute(inputs)
    again = waiting.data["approval"]
    assert not waiting.success and {**again, "id": ""} == {**plan["approval"], "id": ""}
    assert again["id"] != plan["approval"]["id"]
    assert "about" in waiting.error and waiting.cost_usd == 0.0
    assert api.posts(uploads=True) == []

    result = tool().execute({**inputs, "approval": json.loads(json.dumps(plan["approval"]))})
    assert result.success, result.error
    [(_, url, sent)] = api.posts()
    assert url == base.BASE_URL + path
    assert sent["json"] == {"prompt": "a red kite", **body}
    assert result.cost_usd is None and result.data["cost_status"] == "unquoted"
    if tool is WondercraftImage:
        assert result.artifacts == ["wondercraft_image.webp", "wondercraft_image_2.webp", "wondercraft_image_3.webp"]


@pytest.mark.parametrize("tool, inputs, reason", [
    (WondercraftVideo, {"video_path": VIDEO}, "length of the clip"),
    (WondercraftVideo, {"video_path": "clip.mp4", "duration": 5}, "leave out duration"),
    (WondercraftVideo, {"reference_video_paths": ["clip.mp4"]}, "bill reference clips"),
    (WondercraftVideo, {"reference_image_url": "https://x.test/a.png"}, "links are not supported"),
    (WondercraftVideo, {"last_image_path": "a.png"}, "needs reference_image_path"),
    (WondercraftVideo, {"operation": "image_to_video"}, "do not match"),
    (WondercraftVideo, {"reference_image_path": "gone.png"}, "not found"),
    (WondercraftVideo, {"duration": 7}, "7 is not offered"),
    (WondercraftVideo, {"model": "nope"}, "vid-b, vid-a"),
    (WondercraftMusic, {}, "pass duration_seconds"),
    (WondercraftMusic, {"model": "fixed", "duration_seconds": 30}, "always makes 30 s"),
])
def test_no_price_means_a_reason_and_no_start(api, tool, inputs, reason):
    inputs = {"prompt": "x", **inputs}
    assert reason in tool().dry_run(inputs)["quote_reason"]
    assert reason in tool().execute({**inputs, "approval": {"credits": 1, "fingerprint": "x"}}).error
    assert api.posts(uploads=True) == []


def test_edit_price_counts_the_clip_when_the_model_bills_it(api):
    tool, inputs = WondercraftVideo(), {"prompt": "x", "video_path": "clip.mp4"}
    api.models["video"] = [
        video_model("cheap", 1, output_duration_follows_source=False, bills_source_video_seconds=True),
        video_model("keeps", 8),
    ]
    # Without a duration, only the model that keeps the clip's length fits.
    assert tool.dry_run(inputs)["credits_by_model"] == {"keeps": 48}
    plan = tool.dry_run({**inputs, "duration": 5})
    assert plan["credits_by_model"] == {"cheap": pytest.approx(10.034)}
    assert plan["request"]["duration"] == 5
    assert "length of the clip" in tool.dry_run({**inputs, "video_path": VIDEO, "duration": 5})["quote_reason"]
    del api.models["video"][0]["bills_source_video_seconds"]
    assert "incomplete" in tool.dry_run({**inputs, "model": "cheap", "duration": 5})["quote_reason"]


def test_missing_price_and_missing_ffprobe_are_refused(api, monkeypatch):
    monkeypatch.setattr(base, "probe_duration", lambda path: None)
    assert "ffprobe" in WondercraftVideo().dry_run({"prompt": "x", "video_path": "clip.mp4"})["quote_reason"]
    api.models["sound-effect"][0]["credits_per_sound"] = None
    assert "no price" in WondercraftSfx().dry_run({"prompt": "x"})["quote_reason"]


def test_changed_request_file_or_price_does_not_start(api, tmp_path):
    tool, inputs = WondercraftVideo(), {"prompt": "x", "reference_image_path": "a.png"}
    approved = {**inputs, "approval": tool.dry_run(inputs)["approval"]}
    assert "not the one" in tool.execute({**approved, "prompt": "y"}).error
    assert "bill" in tool.execute({**approved, "reference_video_paths": ["clip.mp4"]}).error
    assert tool.execute({**approved, "dry_run": True}).data["approval_required"]
    assert tool.execute({**approved, "approval": True}).data["approval_required"]
    (tmp_path / "a.png").write_bytes(b"other")
    assert "not the one" in tool.execute(approved).error
    (tmp_path / "a.png").write_bytes(b"a.png")
    api.models["video"][0]["resolutions"][0]["credits_per_second"] = 4
    changed = tool.execute(approved)
    assert "price changed from 17.5" in changed.error and changed.data["approval"]["credits"] == 20
    assert api.posts(uploads=True) == []


def test_the_same_approval_never_pays_twice(api, tmp_path):
    tool, inputs = WondercraftSfx(), {"prompt": "door", "output_path": "out/door.mp3"}
    approved = {**inputs, "approval": tool.dry_run(inputs)["approval"]}
    first = tool.execute(approved)
    api.states = ["succeeded"]
    second = tool.execute(approved)
    assert first.success and second.success and second.data["job_id"] == first.data["job_id"]
    assert len(api.posts()) == 1

    moved = tool.execute({**approved, "output_path": "out/other.mp3"})
    assert moved.data["approval_required"] and "output path" in moved.error
    no_id = {k: v for k, v in approved["approval"].items() if k != "id"}
    assert tool.execute({**approved, "approval": no_id}).data["approval_required"]
    assert len(api.posts()) == 1

    api.states = ["succeeded"]
    assert run(tool, inputs).success  # another take, after another yes
    assert len(api.posts()) == 2


def test_approval_after_an_unclear_or_a_refused_start(api, tmp_path):
    tool, inputs = WondercraftSfx(), {"prompt": "door"}
    approved = {**inputs, "approval": tool.dry_run(inputs)["approval"]}
    api.start = requests.ReadTimeout("slow")
    tool.execute(approved)
    api.start = None
    blocked = tool.execute(approved)
    assert "used before" in blocked.error and blocked.data["may_have_started"] is True
    assert len(api.posts()) == 1

    approved["approval"] = tool.dry_run(inputs)["approval"]
    api.start = reply(429, {"detail": "slow down"})
    assert not tool.execute(approved).data["may_have_started"]
    # The refused one can be sent again; the unclear one before it still can't.
    used = json.loads((tmp_path / "wondercraft_sfx.mp3.job.json").read_text())["used"]
    assert approved["approval"]["id"] not in used and len(used) == 1
    api.start = None
    assert tool.execute(approved).success  # a refused start costs nothing, so the yes still holds
    assert len(api.posts()) == 3


def test_no_place_for_the_job_file_means_no_start(api, tmp_path):
    (tmp_path / "a_file").write_text("x")
    result = run(WondercraftSfx(), {"prompt": "door", "output_path": "a_file/door.mp3"})
    assert "nothing was started" in result.error and api.posts() == [] and result.cost_usd == 0.0


def test_clip_read_at_another_length_does_not_start(api):
    api.clip_ms = 9000
    result = run(WondercraftVideo(), {"prompt": "x", "video_path": "clip.mp4"})
    assert "9 s" in result.error and api.posts() == [] and result.cost_usd == 0.0


@pytest.mark.parametrize("answer", [
    requests.ReadTimeout(f"X-API-KEY {KEY}"), requests.ConnectionError("reset"), reply(502, content=b"<html>"),
    reply(200, content=b"not json"), reply(200, {"ok": True}), reply(307, {}, Location="https://x.test"),
])
def test_unclear_start_is_sent_once_and_says_so(api, answer):
    api.start = answer
    result = run(WondercraftSfx(), {"prompt": "door"})
    assert not result.success and len(api.posts()) == 1
    assert "may have started" in result.error and "Wondercraft library" in result.error
    assert result.data["may_have_started"] is True and result.cost_usd is None
    assert KEY not in repr(result)


@pytest.mark.parametrize("status, detail, words", [
    (401, "bad key", "WONDERCRAFT_API_KEY"), (403, "no", "refused access"),
    (402, "needs 40 credits", "Not enough credits, or the plan"),
    (400, f"bad ratio {KEY}", "refused the request"),
    (422, [{"loc": ["body", "duration"], "msg": "too long", "type": "x"}], "duration: too long"),
])
def test_refused_start_is_plain_and_free(api, status, detail, words):
    api.start = reply(status, {"detail": detail})
    result = run(WondercraftSfx(), {"prompt": "door"})
    assert words in result.error and len(api.posts()) == 1
    assert isinstance(detail, list) or detail.replace(KEY, "[hidden]") in result.error
    assert result.cost_usd == 0.0 and "may have started" not in result.error
    assert KEY not in repr(result)


def test_poll_timeout_then_resume_posts_once(api, tmp_path):
    tool, inputs = WondercraftVideo(), {"prompt": "x", "duration": 5, "output_path": "out/clip.mp4"}
    api.states = [reply(503, {}), "processing"]
    waiting = run(tool, inputs, poll_timeout=0)
    assert not waiting.success and waiting.cost_usd is None
    job = waiting.data["resume_job"]
    assert job["job_id"] == JOB
    saved = json.loads((tmp_path / "out/clip.mp4.job.json").read_text())
    assert saved.pop("used") == {job["approval_id"]: job} and saved == job

    api.states = [reply(429, {}, Retry_After="1"), "processing", "succeeded"]
    assert tool.estimate_cost({"resume_job": job}) == 0.0
    done = tool.execute({"resume_job": job, "output_path": "out/clip.mp4"})
    assert done.success, done.error
    assert len(api.posts()) == 1
    assert done.data["duration_seconds"] == 5.034  # a 5 s request
    assert (done.data["approved_credits"], done.data["estimated_credits"]) == (10, 17.5)
    assert "credits_note" in done.data
    saved = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    assert KEY not in repr((waiting, done)) and KEY.encode() not in saved
    assert "is not a wondercraft_sfx job" in WondercraftSfx().execute({"resume_job": job}).error


def test_failed_job_and_unsafe_link(api):
    api.states, api.done = ["failed"], {"error": "blocked by the model"}
    failed = run(WondercraftSfx(), {"prompt": "door"})
    assert "blocked by the model" in failed.error and "resume_job" not in failed.data
    api.states, api.done = ["succeeded"], {"url": "http://cdn.test/a"}
    unsafe = run(WondercraftSfx(), {"prompt": "door"})
    assert "not https" in unsafe.error and unsafe.data["resume_job"]["job_id"] == JOB


def test_selectors_find_the_tools_and_get_the_price(api):
    from lib.scoring import score_provider
    from tools.graphics.image_selector import ImageSelector
    from tools.video.video_selector import VideoSelector

    for selector, tool in ((VideoSelector(), WondercraftVideo()), (ImageSelector(), WondercraftImage())):
        ranked = selector.execute({"prompt": "a red kite", "operation": "rank"})
        assert tool.name in [r["tool_name"] for r in ranked.data["rankings"]]
        result = selector.execute({"prompt": "a red kite", "preferred_tool": tool.name, "aspect_ratio": "16:9"})
        assert result.data["approval_required"] is True
        assert score_provider(tool, {}).cost_efficiency == 0.0  # unknown is not free
    result = VideoSelector().execute({"prompt": "x", "operation": "image_to_video", "duration": "5",
                                      "preferred_tool": "wondercraft_video", "reference_image_path": "a.png"})
    assert result.data["approval"]["model"] == "vid-b"
    assert api.posts(uploads=True) == []


def test_used_approval_stays_used_after_another_one(api):
    """Approve, approve another take at the same place, then send the first approval again."""
    tool, ask = WondercraftImage(), {"prompt": "x", "output_path": "out.png"}
    first, second = tool.dry_run(ask)["approval"], tool.dry_run(ask)["approval"]
    for approval in (first, second):
        api.states = ["succeeded"]
        assert tool.execute({**ask, "approval": approval}).success
    assert len(api.posts()) == 2
    api.states = ["succeeded"]
    tool.execute({**ask, "approval": first})
    assert len(api.posts()) == 2


def test_refused_start_keeps_the_earlier_approval_used(api):
    """A refused second start must not wipe what the job file knew about the first."""
    tool, ask = WondercraftImage(), {"prompt": "x", "output_path": "out.png"}
    first = tool.dry_run(ask)["approval"]
    api.states = ["succeeded"]
    assert tool.execute({**ask, "approval": first}).success
    second = tool.dry_run(ask)["approval"]
    api.start = reply(402, {"detail": "no credits"})
    assert not tool.execute({**ask, "approval": second}).success
    assert len(api.posts()) == 2
    api.start, api.states = None, ["succeeded"]
    tool.execute({**ask, "approval": first})
    assert len(api.posts()) == 2


def test_file_that_is_no_picture_is_not_uploaded(api, tmp_path):
    (tmp_path / "id_rsa").write_text("secret")
    plan = WondercraftImage().dry_run({"prompt": "x", "image_path": "id_rsa"})
    assert "approval" not in plan and "id_rsa" in plan["quote_reason"]
    assert not api.posts(uploads=True)
