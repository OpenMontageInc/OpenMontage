"""Offline routing and contract checks for Meta Muse Image 2 on fal (no network)."""

import json

import pytest
from jsonschema import Draft202012Validator, ValidationError

from tools.graphics.image_selector import ImageSelector
from tools.graphics.muse_fal_image import MuseFalImage


def test_public_schema_and_metadata():
    tool = MuseFalImage()
    Draft202012Validator.check_schema(tool.input_schema)
    assert tool.agent_skills and tool.retry_policy.max_retries == 0
    assert tool.input_schema["properties"]["model"]["enum"] == ["muse-image-2"]
    catalog = tool.get_info()["model_catalog"]["muse-image-2"]
    assert catalog["verified_on"] == "2026-12-23"
    assert catalog["pricing_status"] == "quote_required"
    with pytest.raises(Exception):
        tool.estimate_cost({"prompt": "x"})


def test_generate_route_and_controls():
    model, op, endpoint, payload = MuseFalImage().build_request(
        {
            "prompt": "A poster that says OPEN LATE in neon",
            "aspect_ratio": "1920:1200",
            "n": 4,
            "output_format": "png",
        }
    )
    assert (model, op, endpoint) == ("muse-image-2", "generate", "meta/muse-image-2")
    assert payload["aspect_ratio"] == "1920:1200"
    assert payload["num_images"] == 4 and payload["output_format"] == "png"

    _, _, _, payload = MuseFalImage().build_request(
        {"prompt": "x", "image_size": {"width": 2560, "height": 1792}}
    )
    assert payload["image_size"] == {"width": 2560, "height": 1792}


def test_edit_route_with_url_and_local_references(tmp_path):
    image = tmp_path / "ref.png"
    image.write_bytes(b"ref")
    _, op, endpoint, payload = MuseFalImage().build_request(
        {
            "prompt": "Put the mug from image 1 on the desk from image 2",
            "image_url": "https://example.com/mug.png",
            "image_paths": [str(image)],
            "image_size": "landscape_4_3",
        }
    )
    assert op == "edit" and endpoint == "meta/muse-image-2/edit"
    assert payload["image_urls"][0] == "https://example.com/mug.png"
    assert payload["image_urls"][1].startswith("data:image/png;base64,")


def test_contract_limits_are_enforced():
    tool = MuseFalImage()
    with pytest.raises(ValidationError):
        tool.build_request({"prompt": "x", "n": 11})
    with pytest.raises(ValidationError):
        tool.build_request({"prompt": "x", "aspect_ratio": "wide"})
    with pytest.raises(ValidationError):
        tool.build_request({"prompt": "x", "output_format": "gif"})
    with pytest.raises(ValidationError):
        tool.build_request(
            {"prompt": "x", "image_urls": [f"https://e.com/{i}.png" for i in range(11)]}
        )
    with pytest.raises(ValidationError):
        tool.build_request({"prompt": "x", "provider_params": {"invented_field": 1}})
    with pytest.raises(ValueError):
        # Muse Image 2 has no mask input.
        tool.build_request(
            {"prompt": "x", "image_url": "https://e.com/a.png", "mask_path": "m.png"}
        )
    with pytest.raises(ValueError):
        tool.build_request({"model": "muse-image-1", "prompt": "x"})


def test_execute_submits_polls_and_downloads(monkeypatch, tmp_path):
    import tools.fal_media as fal_media

    monkeypatch.setenv("FAL_KEY", "test")
    calls = []

    def fake_request(method, url, **kwargs):
        calls.append((method, url, kwargs.get("json")))
        if method == "POST":
            return {
                "request_id": "r1",
                "status_url": "https://queue.fal.run/meta/muse-image-2/requests/r1/status",
                "response_url": "https://queue.fal.run/meta/muse-image-2/requests/r1",
            }
        if url.endswith("/status"):
            return {"status": "COMPLETED"}
        return {"images": [{"url": "https://v3.fal.media/out.webp"}]}

    def fake_download(url, path):
        path.write_bytes(b"img")
        return str(path)

    monkeypatch.setattr(fal_media, "request_json", fake_request)
    monkeypatch.setattr(fal_media, "download", fake_download)
    monkeypatch.setattr(fal_media, "poll", lambda fn, **kw: fn())
    job_path = tmp_path / "job.json"
    result = MuseFalImage().execute(
        {
            "prompt": "x",
            "output_path": str(tmp_path / "out.webp"),
            "job_path": str(job_path),
        }
    )
    assert result.success, result.error
    assert calls[0][1] == "https://queue.fal.run/meta/muse-image-2"
    assert result.cost_usd is None
    assert json.loads(job_path.read_text())["tool"] == "muse_fal_image"


def test_exact_model_routes_through_image_selector(monkeypatch):
    monkeypatch.setenv("FAL_KEY", "test")
    selector = ImageSelector()
    candidates = selector._filter_candidates(
        {"model": "muse-image-2", "prompt": "x"}, selector._providers()
    )
    assert [t.name for t in candidates] == ["muse_fal_image"]
