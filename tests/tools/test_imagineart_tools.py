"""Mocked contract tests for the ImagineArt tools (no network, no live generation)."""

import pytest
from jsonschema import Draft202012Validator

import tools.imagineart_client as client
from tools.graphics.imagineart_image import ImagineArtImage
from tools.provider_pricing import PriceQuoteRequired
from tools.video.imagineart_video import ImagineArtVideo


def test_schemas_are_valid_and_cost_is_unquoted():
    for tool in (ImagineArtImage(), ImagineArtVideo()):
        Draft202012Validator.check_schema(tool.input_schema)
        assert tool.retry_policy.max_retries == 0
        with pytest.raises(PriceQuoteRequired):
            tool.estimate_cost({"prompt": "x"})


def test_unavailable_without_key(monkeypatch):
    monkeypatch.delenv("IMAGINE_API_KEY", raising=False)
    assert not ImagineArtImage().execute({"prompt": "x"}).success
    assert not ImagineArtVideo().execute({"prompt": "x"}).success


def _mock_api(monkeypatch, tmp_path, statuses):
    calls = []

    def fake_request(method, url, headers=None, json=None):
        calls.append((method, url, headers, json))
        if method == "POST":
            return {"status": "success", "data": {"id": "gen-1", "status": "queued"}}
        return {"status": "success", "data": statuses.pop(0)}

    def fake_download(url, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"media")
        return str(path)

    monkeypatch.setenv("IMAGINE_API_KEY", "test-key")
    monkeypatch.setattr(client, "request_json", fake_request)
    monkeypatch.setattr(client, "download", fake_download)
    return calls


def test_image_submits_polls_and_downloads(monkeypatch, tmp_path):
    calls = _mock_api(
        monkeypatch,
        tmp_path,
        [
            {"status": "processing"},
            {"status": "completed", "output": {"url": "https://cdn.example.com/a.png"}},
        ],
    )
    out = tmp_path / "a.png"
    result = ImagineArtImage().execute(
        {"prompt": "a lighthouse", "aspect_ratio": "16:9", "output_path": str(out),
         "poll_interval": 0.01}
    )
    assert result.success, result.error
    assert out.read_bytes() == b"media"
    assert calls[0][0] == "POST"
    assert calls[0][1] == "https://api.imagine.art/v1/image/generate"
    assert calls[0][2]["Authorization"] == "Bearer test-key"
    assert calls[0][3] == {
        "model": "imagineart-2.0",
        "prompt": "a lighthouse",
        "aspect_ratio": "16:9",
    }
    assert calls[1][1] == "https://api.imagine.art/v1/generations/gen-1/status"
    assert result.cost_usd is None and result.data["cost_status"] == "unquoted"


def test_video_sends_only_declared_fields(monkeypatch, tmp_path):
    calls = _mock_api(
        monkeypatch,
        tmp_path,
        [{"status": "completed", "outputs": [{"url": "https://cdn.example.com/v.mp4"}]}],
    )
    result = ImagineArtVideo().execute(
        {"prompt": "waves", "resolution": "720P", "duration": 5,
         "output_path": str(tmp_path / "v.mp4")}
    )
    assert result.success, result.error
    assert calls[0][1] == "https://api.imagine.art/v1/video/generate"
    assert calls[0][3] == {
        "model": "happy-wan",
        "prompt": "waves",
        "resolution": "720P",
        "duration": 5,
    }


def test_failed_job_surfaces_error(monkeypatch, tmp_path):
    _mock_api(monkeypatch, tmp_path, [{"status": "failed", "error": "moderated"}])
    result = ImagineArtImage().execute(
        {"prompt": "x", "output_path": str(tmp_path / "a.png")}
    )
    assert not result.success
    assert "moderated" in result.error


def test_invalid_inputs_never_submit(monkeypatch, tmp_path):
    calls = _mock_api(monkeypatch, tmp_path, [])
    assert not ImagineArtImage().execute({"prompt": "  "}).success
    assert not ImagineArtImage().execute(
        {"prompt": "x", "aspect_ratio": "7:5"}
    ).success
    assert not ImagineArtVideo().execute(
        {"prompt": "x", "resolution": "4K"}
    ).success
    assert calls == []
