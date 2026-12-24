"""Offline checks for Ideogram 4.6 on the direct API and on fal (no network)."""

import pytest
from jsonschema import ValidationError

import tools.graphics.ideogram_image as direct
from tools.graphics.ideogram_fal_image import IdeogramFalImage
from tools.graphics.image_selector import ImageSelector


def _capture(monkeypatch, response=None):
    monkeypatch.setenv("IDEOGRAM_API_KEY", "test")
    calls = []

    def request(method, url, **kw):
        calls.append((method, url, kw))
        return response if response is not None else {"price": 0.06}

    monkeypatch.setattr(direct, "request_json", request)
    return calls


def test_direct_default_model_is_unchanged():
    schema = direct.IdeogramImage().input_schema["properties"]["model"]
    assert schema["enum"] == ["ideogram-4.5", "ideogram-4.6"]
    assert schema["default"] == "ideogram-4.5"


def test_direct_4_6_generate_uses_its_endpoint_and_background(monkeypatch):
    calls = _capture(monkeypatch)
    result = direct.IdeogramImage().execute(
        {
            "model": "ideogram-4.6",
            "prompt": "A sticker of a fox",
            "background": "transparent",
            "size": "auto_4k",
            "dry_run": True,
        }
    )
    assert result.success, result.error
    method, url, kw = calls[0]
    assert url == "https://api.ideogram.ai/v2/image/generate/ideogram-4-6"
    assert kw["json"]["background"] == "transparent"
    assert kw["json"]["size"] == "auto_4k"
    assert kw["params"] == {"dry_run": "true"}


def test_direct_4_6_precise_edit_endpoint(monkeypatch, tmp_path):
    source = tmp_path / "source.png"
    source.write_bytes(b"image")
    calls = _capture(monkeypatch)
    result = direct.IdeogramImage().execute(
        {
            "model": "ideogram-4.6",
            "prompt": "Make the shoes blue",
            "generation_mode": "precise_edit",
            "image_path": str(source),
            "dry_run": True,
        }
    )
    assert result.success, result.error
    assert calls[0][1].endswith("/precise-edit/ideogram-4-6")
    assert calls[0][2]["files"][0][0] == "image"


def test_direct_4_5_requests_still_hit_4_5(monkeypatch):
    calls = _capture(monkeypatch)
    assert direct.IdeogramImage().execute({"prompt": "x", "dry_run": True}).success
    assert calls[0][1].endswith("/generate/ideogram-4-5")


@pytest.mark.parametrize(
    "inputs",
    [
        {"prompt": "x", "background": "transparent"},  # 4.5 has no background
        {
            "model": "ideogram-4.6",
            "prompt": "x",
            "generation_mode": "precise_edit",
            "image_path": "unused.png",
            "background": "opaque",
        },
    ],
)
def test_direct_background_is_rejected_where_unsupported(monkeypatch, inputs):
    calls = _capture(monkeypatch)
    result = direct.IdeogramImage().execute(inputs)
    assert not result.success and "background" in result.error
    assert calls == []


def test_direct_result_reports_the_model_used(monkeypatch, tmp_path):
    _capture(
        monkeypatch,
        {"generation_id": "g1", "data": [{"url": "https://x/1.png", "is_image_safe": True}]},
    )
    monkeypatch.setattr(direct, "download", lambda url, path: str(path))
    result = direct.IdeogramImage().execute(
        {"model": "ideogram-4.6", "prompt": "x", "output_path": str(tmp_path / "o.png")}
    )
    assert result.success, result.error
    assert result.data["model"] == "ideogram-4.6" and result.model == "ideogram-4.6"


def test_fal_4_6_is_exposed_without_changing_default():
    tool = IdeogramFalImage()
    schema = tool.input_schema["properties"]["model"]
    assert "ideogram-4.6" in schema["enum"] and schema["default"] == "ideogram-4.5"
    catalog = tool.get_info()["model_catalog"]["ideogram-4.6"]
    assert catalog["verified_on"] == "2026-12-15"


def test_fal_4_6_routes_and_new_controls(tmp_path):
    model, op, endpoint, payload = IdeogramFalImage().build_request(
        {
            "model": "ideogram-4.6",
            "prompt": "A logo",
            "quality": "very_low",
            "background": "transparent",
        }
    )
    assert (op, endpoint) == ("generate", "ideogram/v4.6")
    assert payload["quality"] == "very_low" and payload["background"] == "transparent"

    image = tmp_path / "src.png"
    image.write_bytes(b"src")
    _, op, endpoint, payload = IdeogramFalImage().build_request(
        {
            "model": "ideogram-4.6",
            "prompt": "Swap the sky",
            "generation_mode": "precise_edit",
            "image_path": str(image),
        }
    )
    assert (op, endpoint) == ("precise_edit", "ideogram/v4.6/edit")
    assert payload["edit_precision"] == "high"
    assert payload["image_url"].startswith("data:image/png;base64,")


def test_fal_4_6_rejects_values_outside_its_contract():
    with pytest.raises(ValidationError):
        IdeogramFalImage().build_request(
            {"model": "ideogram-4.6", "prompt": "x", "quality": "ultra"}
        )
    with pytest.raises(ValidationError):
        IdeogramFalImage().build_request(
            {"model": "ideogram-4.6", "prompt": "x", "provider_params": {"invented": 1}}
        )


def test_exact_model_routes_through_image_selector(monkeypatch):
    monkeypatch.setenv("FAL_KEY", "test")
    monkeypatch.setenv("IDEOGRAM_API_KEY", "test")
    selector = ImageSelector()
    candidates = selector._filter_candidates(
        {"model": "ideogram-4.6", "prompt": "x"}, selector._providers()
    )
    assert sorted(t.name for t in candidates) == ["ideogram_fal_image", "ideogram_image"]
