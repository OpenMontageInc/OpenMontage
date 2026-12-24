"""Offline routing and contract checks for FLUX 3.1 Video on fal (no network)."""

import json

import pytest
from jsonschema import Draft202012Validator, ValidationError

from tools.video.flux3_video import Flux3Video
from tools.video.video_selector import VideoSelector

PREFIX = "blackforestlabs/flux-3.1"


def test_public_schema_and_metadata():
    tool = Flux3Video()
    Draft202012Validator.check_schema(tool.input_schema)
    # flux-3-max stays the default model.
    assert tool.input_schema["properties"]["model"]["enum"] == ["flux-3-max", "flux-3.1"]
    assert tool.input_schema["properties"]["model"]["default"] == "flux-3-max"
    catalog = tool.get_info()["model_catalog"]
    assert catalog["flux-3.1"]["verified_on"] == "2026-12-23"
    assert set(catalog["flux-3.1"]["routes"]) == {
        "text_to_video",
        "image_to_video",
        "reference_to_video",
    }
    with pytest.raises(Exception):
        tool.estimate_cost({"model": "flux-3.1", "prompt": "x"})


def test_each_operation_routes_to_its_exact_endpoint():
    tool = Flux3Video()
    _, op, endpoint, payload = tool.build_request(
        {"model": "flux-3.1", "prompt": "A lighthouse at dusk", "duration": 20,
         "resolution": "2160p", "aspect_ratio": "9:21"}
    )
    assert (op, endpoint) == ("text_to_video", f"{PREFIX}/text-to-video")
    assert payload["duration"] == 20 and payload["resolution"] == "2160p"

    _, op, endpoint, payload = tool.build_request(
        {"model": "flux-3.1", "prompt": "Slow push in",
         "image_url": "https://example.com/first.png"}
    )
    assert (op, endpoint) == ("image_to_video", f"{PREFIX}/image-to-video")
    assert payload["image_url"] == "https://example.com/first.png"

    _, op, endpoint, payload = tool.build_request(
        {
            "model": "flux-3.1",
            "prompt": "image 1 walks through video 1 while audio 1 plays",
            "reference_image_urls": ["https://example.com/ref.png"],
            "reference_video_urls": ["https://example.com/clip.mp4"],
            "audio_urls": ["https://example.com/voice.mp3"],
        }
    )
    assert (op, endpoint) == ("reference_to_video", f"{PREFIX}/reference-to-video")
    assert payload["image_urls"] == ["https://example.com/ref.png"]
    assert payload["video_urls"] == ["https://example.com/clip.mp4"]
    assert payload["audio_urls"] == ["https://example.com/voice.mp3"]
    assert not any(k.startswith("reference_") for k in payload)


def test_reference_request_without_model_uses_flux31():
    _, _, endpoint, _ = Flux3Video().build_request(
        {"prompt": "x", "operation": "reference_to_video",
         "image_urls": ["https://example.com/ref.png"]}
    )
    assert endpoint == f"{PREFIX}/reference-to-video"
    # Without a model, plain requests still go to flux-3-max.
    _, _, endpoint, _ = Flux3Video().build_request({"prompt": "x"})
    assert endpoint == "blackforestlabs/flux-3-max/text-to-video"


def test_local_first_frame_is_sent_as_data_uri(tmp_path):
    image = tmp_path / "first.png"
    image.write_bytes(b"frame")
    _, op, _, payload = Flux3Video().build_request(
        {"model": "flux-3.1", "prompt": "x", "image_path": str(image)}
    )
    assert op == "image_to_video"
    assert payload["image_url"].startswith("data:image/png;base64,")


def test_contract_limits_are_enforced():
    tool = Flux3Video()
    with pytest.raises(ValidationError):
        tool.build_request({"model": "flux-3.1", "prompt": "x", "duration": 4})
    with pytest.raises(ValidationError):
        tool.build_request({"model": "flux-3.1", "prompt": "x", "resolution": "4K"})
    with pytest.raises(ValidationError):
        # FLUX 3.1 image_to_video requires a prompt.
        tool.build_request({"model": "flux-3.1", "image_url": "https://e.com/a.png"})
    with pytest.raises(ValueError, match="always returns audio"):
        tool.build_request({"model": "flux-3.1", "prompt": "x", "generate_audio": False})
    with pytest.raises(ValueError, match="1-8 references"):
        tool.build_request({"model": "flux-3.1", "prompt": "x",
                            "operation": "reference_to_video"})
    with pytest.raises(ValueError, match="1-8 references"):
        tool.build_request(
            {
                "model": "flux-3.1",
                "prompt": "x",
                "reference_image_urls": [f"https://e.com/{i}.png" for i in range(5)],
                "reference_audio_urls": [f"https://e.com/{i}.mp3" for i in range(4)],
            }
        )
    with pytest.raises(ValueError):
        # flux-3-max has no reference route.
        tool.build_request({"model": "flux-3-max", "prompt": "x",
                            "operation": "reference_to_video"})


def test_execute_submits_polls_and_downloads(monkeypatch, tmp_path):
    import tools.fal_media as fal_media

    monkeypatch.setenv("FAL_KEY", "test")
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs.get("json")))
        if method == "POST":
            return {
                "request_id": "r1",
                "status_url": f"https://queue.fal.run/{PREFIX}/requests/r1/status",
                "response_url": f"https://queue.fal.run/{PREFIX}/requests/r1",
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
    result = Flux3Video().execute(
        {
            "model": "flux-3.1",
            "prompt": "x",
            "output_path": str(tmp_path / "out.mp4"),
            "job_path": str(job_path),
        }
    )
    assert result.success, result.error
    assert calls[0][1] == f"https://queue.fal.run/{PREFIX}/text-to-video"
    assert result.cost_usd is None and result.data["cost_status"] == "unquoted"
    assert json.loads(job_path.read_text())["tool"] == "flux3_video"


def test_exact_model_routes_through_video_selector(monkeypatch):
    monkeypatch.setenv("FAL_KEY", "test")
    selector = VideoSelector()
    candidates = selector._filter_candidates(
        {"model": "flux-3.1", "prompt": "x", "operation": "reference_to_video"},
        selector._providers(),
    )
    assert [t.name for t in candidates] == ["flux3_video"]
