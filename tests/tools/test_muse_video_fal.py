"""Offline routing and contract checks for Meta Muse Video 2 on fal (no network)."""

import json
import re

import pytest
from jsonschema import Draft202012Validator, ValidationError

from tools.video.happywan_fal_video import HappyWanFalVideo
from tools.video.muse_video_fal import MuseVideoFal
from tools.video.video_selector import VideoSelector

PREFIX = "meta/muse-video-2/"


def test_public_schema_and_metadata():
    tool = MuseVideoFal()
    Draft202012Validator.check_schema(tool.input_schema)
    assert tool.agent_skills and tool.retry_policy.max_retries == 0
    assert tool.input_schema["properties"]["model"]["enum"] == ["muse-video-2"]
    info = tool.get_info()
    assert info["hosting_provider"] == "fal.ai"
    assert info["model_catalog"]["muse-video-2"]["verified_on"] == "2026-12-25"
    with pytest.raises(Exception):
        tool.estimate_cost({"model": "muse-video-2", "prompt": "x"})


def test_each_operation_routes_to_its_exact_endpoint():
    tool = MuseVideoFal()
    _, op, endpoint, payload = tool.build_request(
        {"prompt": "A red apple rolls across a table", "duration": 30, "aspect_ratio": "9:16"}
    )
    assert op == "text_to_video"
    assert endpoint == PREFIX + "text-to-video"
    assert payload["duration"] == 30 and payload["aspect_ratio"] == "9:16"

    _, op, endpoint, payload = tool.build_request(
        {"prompt": "Slow push in", "image_url": "https://example.com/first.png"}
    )
    assert op == "image_to_video"
    assert endpoint == PREFIX + "image-to-video"
    assert payload["image_url"] == "https://example.com/first.png"

    _, op, endpoint, payload = tool.build_request(
        {
            "operation": "reference_to_video",
            "prompt": 'The man from @Image1 says "Just black, please." in the voice of @Audio1',
            "reference_image_urls": ["https://example.com/ref.png"],
            "reference_audio_urls": ["https://example.com/voice.mp3"],
        }
    )
    assert endpoint == PREFIX + "reference-to-video"
    assert payload["reference_audio_urls"] == ["https://example.com/voice.mp3"]

    _, op, endpoint, payload = tool.build_request(
        {
            "operation": "video_to_video",
            "prompt": "Turn @Video1 into a snowy winter night",
            "video_urls": ["https://example.com/in.mp4"],
        }
    )
    assert endpoint == PREFIX + "video-to-video"
    assert payload["video_urls"] == ["https://example.com/in.mp4"]


def test_local_first_frame_is_sent_as_data_uri(tmp_path):
    image = tmp_path / "first.png"
    image.write_bytes(b"frame")
    _, op, _, payload = MuseVideoFal().build_request(
        {"prompt": "x", "image_path": str(image)}
    )
    assert op == "image_to_video"
    assert payload["image_url"].startswith("data:image/png;base64,")


def test_contract_limits_are_enforced():
    tool = MuseVideoFal()
    assert tool.build_request({"prompt": "x" * 32000})[1] == "text_to_video"
    with pytest.raises(ValidationError):
        tool.build_request({"prompt": "x" * 32001})
    with pytest.raises(ValidationError):
        tool.build_request({"prompt": "x", "duration": 31})
    with pytest.raises(ValidationError):
        tool.build_request({"prompt": "x", "duration": 3})
    with pytest.raises(ValidationError):
        tool.build_request({"prompt": "x", "resolution": "1080p"})
    with pytest.raises(ValidationError):
        # video_to_video needs at least one source video.
        tool.build_request({"operation": "video_to_video", "prompt": "x"})
    with pytest.raises(ValueError):
        # Source videos belong to video_to_video, never silently dropped.
        tool.build_request(
            {"operation": "text_to_video", "prompt": "x", "video_urls": ["https://example.com/v.mp4"]}
        )
    with pytest.raises(ValueError):
        # reference_to_video takes reference_image_urls, not a first-frame image_url.
        tool.build_request(
            {
                "operation": "reference_to_video",
                "prompt": "x",
                "image_url": "https://example.com/r.png",
            }
        )
    with pytest.raises(ValueError):
        tool.build_request({"model": "muse-video", "prompt": "x"})


def test_execute_submits_polls_and_downloads(monkeypatch, tmp_path):
    import tools.fal_media as fal_media

    monkeypatch.setenv("FAL_KEY", "test")
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs.get("json")))
        if method == "POST":
            return {
                "request_id": "r1",
                "status_url": "https://queue.fal.run/meta/muse-video-2/requests/r1/status",
                "response_url": "https://queue.fal.run/meta/muse-video-2/requests/r1",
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
    result = MuseVideoFal().execute(
        {
            "prompt": "x",
            "duration": 8,
            "output_path": str(tmp_path / "out.mp4"),
            "job_path": str(job_path),
        }
    )
    assert result.success, result.error
    assert calls[0][1] == "https://queue.fal.run/meta/muse-video-2/text-to-video"
    assert calls[0][2] == {"prompt": "x", "duration": 8}
    assert result.cost_usd is None and result.data["cost_status"] == "unquoted"
    assert json.loads(job_path.read_text())["tool"] == "muse_video_fal"


def test_exact_model_routes_through_video_selector(monkeypatch):
    monkeypatch.setenv("FAL_KEY", "test")
    selector = VideoSelector()
    candidates = selector._filter_candidates(
        {"model": "muse-video-2", "prompt": "x"}, selector._providers()
    )
    assert [t.name for t in candidates] == ["muse_video_fal"]


@pytest.mark.parametrize("tool_class", [MuseVideoFal, HappyWanFalVideo])
@pytest.mark.parametrize(
    "operation, media",
    [
        ("reference_to_video", {"reference_image_paths": ["hero.png"]}),
        ("reference_to_video", {"reference_image_path": "hero.png"}),
        ("reference_to_video", {"reference_image_url": "https://example.com/hero.png"}),
        ("reference_to_video", {"reference_audio_paths": ["voice.mp3"]}),
        ("reference_to_video", {"reference_video_paths": ["clip.mp4"]}),
        ("reference_to_video", {"reference_video_url": "https://example.com/clip.mp4"}),
        ("image_to_video", {"reference_image_path": "second.png"}),
        ("image_to_video", {"last_image_url": "https://example.com/last.png"}),
        ("image_to_video", {"last_image_path": "last.png"}),
        ("image_to_video", {"end_image_path": "last.png"}),
        ("reference_to_video", {"end_image_url": "https://example.com/last.png"}),
        ("reference_to_video", {"refers": [{"url": "https://example.com/hero.png", "type": "image"}]}),
        ("reference_to_video", {"video_clips": [{"url": "https://example.com/clip.mp4"}]}),
        ("text_to_video", {"video_url": "https://example.com/clip.mp4"}),
    ],
)
def test_unsupported_media_is_rejected_not_dropped(tool_class, operation, media):
    inputs = {"operation": operation, "prompt": "@Image1 walks in", **media}
    if operation == "image_to_video":
        inputs["image_url"] = "https://example.com/first.png"
    with pytest.raises(ValueError, match=f"does not accept {next(iter(media))}"):
        tool_class().build_request(inputs)


@pytest.mark.parametrize("tool_class", [MuseVideoFal, HappyWanFalVideo])
def test_every_selector_media_input_is_sent_or_rejected(tool_class):
    """A media input added to video_selector later must not be dropped silently."""
    media_inputs = {
        key: spec
        for key, spec in VideoSelector.input_schema["properties"].items()
        if re.search(r"image|video|audio|refers", key) or key == "element_list"
    }
    assert {"refers", "video_clips", "last_image_url", "reference_image_path"} <= set(media_inputs)
    first = "https://example.com/first"
    tool = tool_class()
    for operation in tool.capabilities:
        base = {"operation": operation, "prompt": "x"}
        if operation == "image_to_video":
            base["image_url"] = first
        if operation == "video_to_video":
            base["video_urls"] = [first]
        tool.build_request(base)  # valid without the extra media
        for key, spec in media_inputs.items():
            if key in base:
                continue
            marker = "https://example.com/marker"
            value = marker
            if spec["type"] == "array":
                value = [{"url": marker}] if spec.get("items") != {"type": "string"} else [marker]
            try:
                payload = tool.build_request({**base, key: value})[3]
            except ValueError:
                continue
            assert marker in json.dumps(payload), f"{operation} silently dropped {key}"


def test_end_frame_is_rejected_only_where_the_contract_lacks_it():
    inputs = {
        "operation": "image_to_video",
        "prompt": "x",
        "image_url": "https://example.com/first.png",
        "end_image_url": "https://example.com/last.png",
    }
    with pytest.raises(ValueError, match="does not accept end_image_url"):
        MuseVideoFal().build_request(inputs)
    payload = HappyWanFalVideo().build_request(inputs)[3]
    assert payload["end_image_url"] == "https://example.com/last.png"


def test_rejected_reference_never_submits_a_paid_job(monkeypatch):
    import tools.fal_media as fal_media

    monkeypatch.setenv("FAL_KEY", "test")
    monkeypatch.setattr(
        fal_media, "request_json", lambda *a, **kw: pytest.fail("job was submitted")
    )
    result = VideoSelector().execute(
        {
            "preferred_tool": "muse_video_fal",
            "operation": "reference_to_video",
            "prompt": "@Image1 walks in",
            "reference_image_paths": ["hero.png"],
        }
    )
    assert not result.success
    assert "does not accept reference_image_paths" in result.error


def _capture_submissions(monkeypatch):
    """Run jobs offline; returns the list of (url, payload) submissions."""
    import tools.fal_media as fal_media

    monkeypatch.setenv("FAL_KEY", "test")
    submitted = []

    def fake_request(method, url, **kwargs):
        if method == "POST":
            submitted.append((url, kwargs["json"]))
            base = "https://queue.fal.run/meta/muse-video-2/requests/r1"
            return {"request_id": "r1", "status_url": base + "/status", "response_url": base}
        return {"video": {"url": "https://v3.fal.media/out.mp4"}}

    monkeypatch.setattr(fal_media, "request_json", fake_request)
    monkeypatch.setattr(fal_media, "download", lambda url, path: str(path))
    monkeypatch.setattr(fal_media, "poll", lambda fn, **kw: fn())
    return submitted


def test_selector_uploaded_first_frame_still_works(monkeypatch):
    submitted = _capture_submissions(monkeypatch)
    monkeypatch.setattr(
        "tools.video._shared.upload_image_fal", lambda path: "https://example.com/up.png"
    )
    result = VideoSelector().execute(
        {
            "preferred_tool": "muse_video_fal",
            "operation": "image_to_video",
            "prompt": "Slow push in",
            "reference_image_path": "first.png",
        }
    )
    assert result.success, result.error
    assert submitted[0][0].endswith(PREFIX + "image-to-video")
    assert submitted[0][1]["image_url"] == "https://example.com/up.png"


def test_selector_rejects_two_first_frames(monkeypatch):
    submitted = _capture_submissions(monkeypatch)
    result = VideoSelector().execute(
        {
            "preferred_tool": "muse_video_fal",
            "operation": "image_to_video",
            "prompt": "Slow push in",
            "image_url": "https://example.com/first.png",
            "reference_image_path": "second.png",
        }
    )
    assert not result.success and not submitted
    assert "does not accept reference_image_path" in result.error


def test_video_edit_reaches_video_to_video_through_selector(monkeypatch):
    submitted = _capture_submissions(monkeypatch)
    result = VideoSelector().execute(
        {
            "model": "muse-video-2",
            "operation": "video_edit",
            "prompt": "Turn @Video1 into a snowy night",
            "video_url": "https://example.com/in.mp4",
        }
    )
    assert result.success, result.error
    assert result.data["selected_tool"] == "muse_video_fal"
    assert result.data["operation"] == "video_to_video"
    url, payload = submitted[0]
    assert url.endswith(PREFIX + "video-to-video")
    assert payload["video_urls"] == ["https://example.com/in.mp4"]
    assert "video_url" not in payload


def test_video_edit_source_clip_rules():
    tool = MuseVideoFal()
    edit = {"operation": "video_edit", "prompt": "x"}
    with pytest.raises(ValueError, match="not both"):
        tool.build_request(
            {**edit, "video_url": "https://example.com/a.mp4", "video_urls": ["https://example.com/b.mp4"]}
        )
    with pytest.raises(ValueError, match="does not accept video_path"):
        tool.build_request({**edit, "video_path": "in.mp4", "video_urls": ["https://example.com/b.mp4"]})
