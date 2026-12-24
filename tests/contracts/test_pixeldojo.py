"""Offline contract tests. No live credentials or generated media required."""

from unittest.mock import Mock

import pytest
from PIL import Image

from tools.base_tool import ToolStatus
from tools.pixeldojo import PixelDojoImage, PixelDojoVideo
from tools.pixeldojo_client import PixelDojo, PixelDojoError

URL = "https://cdn.example/reference.jpg"


@pytest.fixture
def api(monkeypatch):
    monkeypatch.setenv("PIXELDOJO_API_KEY", "fixture-only")
    client = Mock()
    client.submit.return_value = {"jobId": "job_one", "priceUsd": 0.1}
    client.upload_bytes.return_value = URL
    client.wait.return_value = "https://cdn.example/out"

    def download(url, path):
        if client.submit.called and client.submit.call_args.args[0] == "p-video":
            path.write_bytes(b"\x00\x00\x00\x18ftypisom")
        else:
            Image.new("RGB", (16, 9)).save(path, "JPEG")

    client.download.side_effect = download
    monkeypatch.setattr("tools.pixeldojo.PixelDojo", lambda: client)
    return client


def test_registry_and_dry_run(api, isolated_tool_registry, monkeypatch):
    names = isolated_tool_registry.discover()
    for name in ("pixeldojo_image", "pixeldojo_video"):
        assert name in names
        tool = isolated_tool_registry.get(name)
        assert tool.get_status() == ToolStatus.AVAILABLE
        assert tool.dry_run({})["cost_status"] == "quote_required"
        assert tool.estimate_cost({"job_id": "job_one"}) == 0
    monkeypatch.delenv("PIXELDOJO_API_KEY")
    assert PixelDojoImage().get_status() == ToolStatus.UNAVAILABLE
    assert not api.mock_calls


@pytest.mark.parametrize(
    "kind,model,options,expected",
    [
        ("image", "p-image", {}, {}),
        (
            "image",
            "p-image-edit",
            {"generation_mode": "edit", "image_urls": [URL]},
            {"images": [URL]},
        ),
        ("video", "p-video", {"duration": "3"}, {"duration": 3, "resolution": "720p"}),
        (
            "video",
            "p-video",
            {"reference_image_url": URL, "resolution": "1080p"},
            {"image": URL, "duration": 5, "resolution": "1080p"},
        ),
    ],
)
def test_selector(
    api, isolated_tool_registry, tmp_path, kind, model, options, expected
):
    isolated_tool_registry.discover()
    selector = isolated_tool_registry.get(kind + "_selector")
    path = tmp_path / "asset"
    result = selector.execute(
        dict(
            prompt="Boat",
            output_path=str(path),
            preferred_tool="pixeldojo_" + kind,
            allowed_providers=["pixeldojo"],
            model=model,
            **options,
        )
    )
    assert result.success, result.error
    assert result.data["selected_provider"] == "pixeldojo"
    assert result.artifacts == [str(path)] and path.exists()
    assert result.cost_usd == 0.1
    api.submit.assert_called_once_with(
        model, prompt="Boat", aspect_ratio="16:9", **expected
    )


@pytest.mark.parametrize(
    "kind,field", [("image", "image_path"), ("video", "reference_image_path")]
)
def test_local_reference_upload(api, isolated_tool_registry, tmp_path, kind, field):
    isolated_tool_registry.discover()
    path = tmp_path / "frame.png"
    Image.new("RGB", (16, 9)).save(path)
    result = isolated_tool_registry.get(kind + "_selector").execute(
        {
            "prompt": "Boat",
            field: str(path),
            "preferred_tool": "pixeldojo_" + kind,
            "output_path": str(tmp_path / "out"),
            "allowed_providers": ["pixeldojo"],
        }
    )
    assert result.success, result.error
    api.upload_bytes.assert_called_once_with("reference.png", path.read_bytes())
    assert URL in (
        api.submit.call_args.kwargs.get("images")
        or [api.submit.call_args.kwargs["image"]]
    )


def test_resume_without_billing_or_overwrite(api, tmp_path):
    api.status.return_value = {"jobId": "job_one", "apiId": "p-image"}
    args = {"job_id": "job_one", "output_path": str(tmp_path / "out.jpg")}
    assert not PixelDojoVideo().execute(args).success
    result = PixelDojoImage().execute(args)
    assert result.success and result.cost_usd == 0
    assert not PixelDojoImage().execute(args).success
    api.submit.assert_not_called()


@pytest.mark.parametrize(
    "tool,args",
    [
        (PixelDojoVideo, {"duration": 21}),
        (PixelDojoVideo, {"operation": "image_to_video"}),
        (PixelDojoImage, {"generation_mode": "edit"}),
        (PixelDojoImage, {"image_url": "http://example.org/image.jpg"}),
        (PixelDojoImage, {"image_urls": [URL, URL]}),
        (PixelDojoImage, {"job_id": "job_one"}),
    ],
)
def test_invalid_inputs_before_billing(api, tmp_path, tool, args):
    assert (
        not tool()
        .execute(dict(prompt="Boat", output_path=str(tmp_path / "out"), **args))
        .success
    )
    assert not api.mock_calls


def test_failed_download_preserves_job_id(api, tmp_path):
    api.download.side_effect = lambda url, path: path.write_bytes(b"HTML error")
    path = tmp_path / "out.jpg"
    result = PixelDojoImage().execute({"prompt": "Boat", "output_path": str(path)})
    assert not result.success and result.data["job_id"] == "job_one"
    assert not path.exists()


def test_no_replay_on_ambiguous_submission():
    api = PixelDojo("fixture")
    api.http.open = Mock(side_effect=OSError("connection interrupted"))
    with pytest.raises(PixelDojoError):
        api.submit("p-image", prompt="Boat")
    api.http.open.assert_called_once()
    request = api.http.open.call_args.args[0]
    assert request.full_url == "https://pixeldojo.ai/api/v1/models/p-image/run"
    assert request.get_header("Idempotency-key")


def test_poll_rejects_another_job(monkeypatch):
    api = PixelDojo("fixture")
    monkeypatch.setattr(
        api, "status", lambda job_id: {"jobId": "job_other", "status": "completed"}
    )
    with pytest.raises(PixelDojoError, match="Unexpected"):
        api.wait({"jobId": "job_one", "status": "pending"}, interval=0)


def test_poll_uses_same_job_and_handles_cancelled(monkeypatch):
    api = PixelDojo("fixture")
    poll = Mock(
        return_value={
            "jobId": "job_one",
            "status": "completed",
            "output": {"images": [URL]},
        }
    )
    monkeypatch.setattr(api, "status", poll)
    assert api.wait({"jobId": "job_one", "status": "completed"}) == URL
    poll.assert_called_once_with("job_one")
    with pytest.raises(PixelDojoError, match="ended"):
        api.wait({"jobId": "job_one", "status": "cancelled"})


def test_image_output_matches_requested_extension(api, tmp_path):
    path = tmp_path / "out.png"
    result = PixelDojoImage().execute({"prompt": "Boat", "output_path": str(path)})
    assert result.success
    with Image.open(path) as image:
        assert image.format == "PNG"
