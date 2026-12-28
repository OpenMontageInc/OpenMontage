"""Seedance 2.6 and 2.6 Flash on fal through seedance_video (mocked, no network)."""

from __future__ import annotations

import pytest
import requests
from jsonschema import Draft202012Validator

from tools.fal_media import CONTRACTS
from tools.video.seedance_video import SeedanceVideo


class _Response:
    def __init__(self, payload=None, content=b"video", status_code=200):
        self.payload = payload or {}
        self.content = content
        self.status_code = status_code
        self.ok = status_code < 400

    def json(self):
        return self.payload

    def raise_for_status(self):
        if not self.ok:
            raise RuntimeError(f"HTTP {self.status_code}")


@pytest.fixture
def fal(monkeypatch):
    calls = {"posts": []}

    def post(url, headers=None, json=None, timeout=None):
        calls["posts"].append((url, json))
        return _Response({"status_url": "https://status", "response_url": "https://result"})

    def get(url, headers=None, timeout=None, params=None):
        if url == "https://status":
            return _Response({"status": "COMPLETED"})
        if url == "https://result":
            return _Response({"video": {"url": "https://video"}, "seed": 7})
        return _Response(content=b"fake mp4")

    monkeypatch.setenv("FAL_KEY", "test")
    monkeypatch.setattr(requests, "post", post)
    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr("time.sleep", lambda _: None)
    monkeypatch.setattr("tools.video._shared.probe_output", lambda path: {})
    return calls


def _endpoint(url: str) -> str:
    return url.removeprefix("https://queue.fal.run/")


def _assert_matches_contract(url: str, payload: dict) -> None:
    schema = CONTRACTS[_endpoint(url)]["input_schema"]
    errors = sorted(Draft202012Validator(schema).iter_errors(payload), key=str)
    assert not errors, [e.message for e in errors]


@pytest.mark.parametrize(
    "variant, operation, extra, endpoint",
    [
        ("standard", "text_to_video", {}, "bytedance/seedance-2.6/text-to-video"),
        (
            "standard",
            "image_to_video",
            {"image_url": "https://start", "end_image_url": "https://end"},
            "bytedance/seedance-2.6/image-to-video",
        ),
        (
            "standard",
            "reference_to_video",
            {"reference_image_urls": ["https://hero"], "reference_video_urls": ["https://motion"]},
            "bytedance/seedance-2.6/reference-to-video",
        ),
        ("flash", "text_to_video", {}, "bytedance/seedance-2.6/flash/text-to-video"),
        (
            "flash",
            "image_to_video",
            {"image_url": "https://start"},
            "bytedance/seedance-2.6/flash/image-to-video",
        ),
        (
            "flash",
            "reference_to_video",
            {"reference_image_urls": ["https://hero"], "reference_audio_urls": ["https://voice"]},
            "bytedance/seedance-2.6/flash/reference-to-video",
        ),
    ],
)
def test_routes_to_exact_endpoint_and_payload_matches_fal_contract(
    fal, tmp_path, variant, operation, extra, endpoint
):
    result = SeedanceVideo().execute(
        {
            "prompt": "A lighthouse keeper turns as the storm breaks, @Image1 as the keeper",
            "model_version": "2.6",
            "model_variant": variant,
            "operation": operation,
            "duration": "8",
            "aspect_ratio": "16:9",
            "resolution": "1080p",
            "generate_audio": True,
            "seed": 42,
            "output_path": str(tmp_path / "out.mp4"),
            **extra,
        }
    )
    assert result.success, result.error
    url, payload = fal["posts"][0]
    assert _endpoint(url) == endpoint
    assert result.data["model"] == endpoint
    assert payload["resolution"] == "1080p"
    _assert_matches_contract(url, payload)
    if operation == "reference_to_video":
        assert payload["seed"] == 42
        assert "reference_image_urls" not in payload
    else:
        # fal's 2.6 text/image-to-video schemas have no seed field.
        assert "seed" not in payload
    if operation == "image_to_video":
        assert payload["aspect_ratio"] == "auto"


def test_reference_task_is_sent_as_fal_task(fal, tmp_path):
    result = SeedanceVideo().execute(
        {
            "prompt": "Extend @Video1 by eight seconds as the car exits the tunnel",
            "model_version": "2.6",
            "operation": "reference_to_video",
            "reference_task": "extension",
            "reference_video_urls": ["https://clip"],
            "output_path": str(tmp_path / "ext.mp4"),
        }
    )
    assert result.success, result.error
    url, payload = fal["posts"][0]
    assert payload["task"] == "extension"
    assert payload["video_urls"] == ["https://clip"]
    _assert_matches_contract(url, payload)


@pytest.mark.parametrize(
    "inputs, message",
    [
        ({"model_version": "2.6", "model_variant": "fast"}, "no fast endpoint"),
        ({"model_version": "2.5", "model_variant": "flash"}, "Seedance 2.6 only"),
        ({"model_version": "2.0", "model_variant": "flash"}, "Seedance 2.6 only"),
        ({"model_version": "2.6", "resolution": "480p"}, "supports resolution"),
        ({"model_version": "2.6", "model_variant": "flash", "resolution": "4k"}, "supports resolution"),
        ({"model_version": "2.5", "resolution": "1080p"}, "480p or 720p"),
        ({"model_version": "2.0", "resolution": "4k"}, "480p or 720p"),
        ({"model_version": "2.5", "reference_task": "editing"}, "reference_task applies"),
        ({"model_version": "2.6", "reference_task": "editing"}, "reference_task applies"),
        (
            {"model_version": "2.6", "operation": "reference_to_video", "reference_audio_urls": ["https://a"]},
            "at least one reference image or video",
        ),
        (
            {
                "model_version": "2.6",
                "model_variant": "flash",
                "operation": "reference_to_video",
                "reference_image_urls": [f"https://img/{i}" for i in range(11)],
            },
            "at most 10 reference images",
        ),
        (
            {
                "model_version": "2.6",
                "operation": "reference_to_video",
                "reference_image_urls": [f"https://img/{i}" for i in range(30)],
                "reference_video_urls": [f"https://vid/{i}" for i in range(10)],
                "reference_audio_urls": [f"https://aud/{i}" for i in range(10)],
                "reference_task": "reference",
            },
            None,
        ),
        (
            {
                "model_version": "2.6",
                "operation": "reference_to_video",
                "reference_image_urls": [f"https://img/{i}" for i in range(30)],
                "reference_video_urls": [f"https://vid/{i}" for i in range(11)],
            },
            "at most 10 reference videos",
        ),
    ],
)
def test_rejects_unsupported_combinations_before_submit(fal, tmp_path, inputs, message):
    result = SeedanceVideo().execute(
        {"prompt": "test", "output_path": str(tmp_path / "x.mp4"), **inputs}
    )
    if message is None:
        assert result.success, result.error
        return
    assert not result.success
    assert message in result.error
    assert fal["posts"] == []


def test_fifty_reference_files_is_the_total_cap(fal, tmp_path):
    # 30 + 10 + 10 = 50 is accepted (above); the per-modality caps make 51 unreachable
    # on standard, so check the total guard directly with a patched limit.
    import tools.video.seedance_video as mod

    original = mod._SEEDANCE_26_REFERENCE_LIMITS["standard"]
    mod._SEEDANCE_26_REFERENCE_LIMITS["standard"] = (31, 10, 10)
    try:
        result = SeedanceVideo().execute(
            {
                "prompt": "test",
                "model_version": "2.6",
                "operation": "reference_to_video",
                "reference_image_urls": [f"https://img/{i}" for i in range(31)],
                "reference_video_urls": [f"https://vid/{i}" for i in range(10)],
                "reference_audio_urls": [f"https://aud/{i}" for i in range(10)],
                "output_path": str(tmp_path / "x.mp4"),
            }
        )
    finally:
        mod._SEEDANCE_26_REFERENCE_LIMITS["standard"] = original
    assert not result.success
    assert "at most 50 reference files" in result.error
    assert fal["posts"] == []


@pytest.mark.parametrize(
    "inputs, expected",
    [
        # 1280*720*5*24/1024 = 108,000 tokens at $0.0234 / 1k
        ({"model_version": "2.6", "duration": "5", "resolution": "720p"}, 2.53),
        # 1920*1080*10*24/1024 = 486,000 tokens at $0.0256 / 1k
        ({"model_version": "2.6", "duration": "10", "resolution": "1080p"}, 12.44),
        # 3840*2160*4*24/1024 = 777,600 tokens at $0.0104 / 1k
        ({"model_version": "2.6", "duration": "4", "resolution": "4k"}, 8.09),
        # Flash 720p, 5 s: 108,000 tokens at $0.0094 / 1k
        ({"model_version": "2.6", "model_variant": "flash", "duration": "5", "resolution": "720p"}, 1.02),
        # auto is estimated as 5 s, like 2.0 and 2.5
        ({"model_version": "2.6", "duration": "auto"}, 2.53),
        # reference video: output + 30.2 s cap at the with-video rate ($0.0140 / 1k at 720p)
        (
            {
                "model_version": "2.6",
                "operation": "reference_to_video",
                "duration": "5",
                "reference_video_urls": ["https://clip"],
            },
            10.64,
        ),
    ],
)
def test_estimate_cost_follows_fal_token_pricing(inputs, expected):
    assert SeedanceVideo().estimate_cost(inputs) == pytest.approx(expected, abs=0.01)


def test_existing_versions_keep_their_estimates():
    tool = SeedanceVideo()
    assert tool.estimate_cost({"model_version": "2.5", "duration": "10"}) == 3.0
    assert tool.estimate_cost({"model_version": "2.0", "duration": "5"}) == 1.52
    assert tool.estimate_cost({"model_version": "2.0", "model_variant": "fast", "duration": "5"}) == 1.21


def test_schema_exposes_26_options_without_changing_defaults():
    props = SeedanceVideo.input_schema["properties"]
    assert "2.6" in props["model_version"]["enum"]
    assert props["model_version"]["default"] == "2.0"
    assert "flash" in props["model_variant"]["enum"]
    assert props["model_variant"]["default"] == "standard"
    assert {"1080p", "4k"} <= set(props["resolution"]["enum"])
    assert props["resolution"]["default"] == "720p"


def test_video_selector_forwards_26_request_to_seedance_video(fal, tmp_path):
    from tools.video.video_selector import VideoSelector

    selector = VideoSelector()
    selector._providers = lambda: [SeedanceVideo()]  # type: ignore[assignment]
    result = selector.execute(
        {
            "prompt": "A paper boat sails down a rain-soaked street",
            "preferred_provider": "seedance",
            "allowed_providers": ["seedance"],
            "model_version": "2.6",
            "model_variant": "flash",
            "resolution": "1080p",
            "duration": "6",
            "output_path": str(tmp_path / "sel.mp4"),
        }
    )
    assert result.success, result.error
    assert result.data["selected_tool"] == "seedance_video"
    url, payload = fal["posts"][0]
    assert _endpoint(url) == "bytedance/seedance-2.6/flash/text-to-video"
    _assert_matches_contract(url, payload)
