"""Tests for muse2api client and auto-discovered BaseTool wrappers."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import pytest
import requests

from tools.muse2api_client import (
    check_ready,
    generate_image,
    generate_video,
    normalize_base_url,
)


def test_normalize_base_url_strips_trailing_v1_and_slashes():
    assert normalize_base_url("http://127.0.0.1:18610/v1/") == "http://127.0.0.1:18610"
    assert normalize_base_url("http://127.0.0.1:18610/v1") == "http://127.0.0.1:18610"
    assert normalize_base_url("http://127.0.0.1:18610/") == "http://127.0.0.1:18610"


def test_check_ready_raises_clear_error_when_unreachable(monkeypatch):
    monkeypatch.setattr(
        "requests.get", Mock(side_effect=requests.ConnectionError("refused"))
    )
    with pytest.raises(RuntimeError, match="start_all.py"):
        check_ready("http://127.0.0.1:18610")


def test_check_ready_raises_admin_hint_when_no_account(monkeypatch):
    resp = Mock(status_code=200)
    resp.json.return_value = {
        "status": "no_account",
        "accounts": 0,
        "browser_running": False,
    }
    monkeypatch.setattr("requests.get", Mock(return_value=resp))
    with pytest.raises(RuntimeError, match="http://127.0.0.1:18610/admin"):
        check_ready("http://127.0.0.1:18610")


def test_generate_image_sends_base64_reference_auth_header_and_retries_429(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("MUSE2API_BASE_URL", "http://127.0.0.1:18610/v1")
    monkeypatch.setenv("MUSE2API_KEY", "secret_key")

    ref_img = tmp_path / "ref.png"
    ref_img.write_bytes(b"\x89PNG\r\n\x1a\nfake")

    busy_resp = Mock(status_code=429, text="Image queue is full; retry later")
    submit_resp = Mock(status_code=202)
    submit_resp.json.return_value = {"task_id": "img-1", "status": "queued"}
    poll_resp = Mock(status_code=200)
    poll_resp.json.return_value = {"status": "completed", "url": "/v1/media/pic.png"}
    dl_resp = Mock(status_code=200, content=b"pngbytes")

    post_mock = Mock(side_effect=[busy_resp, submit_resp])
    get_mock = Mock(side_effect=[poll_resp, dl_resp])
    monkeypatch.setattr("requests.post", post_mock)
    monkeypatch.setattr("requests.get", get_mock)
    monkeypatch.setattr("time.sleep", Mock())

    out = generate_image("garlic pan", tmp_path / "out.png", reference_image=ref_img)
    assert out.read_bytes() == b"pngbytes"
    # Verify Authorization header on submit, poll, and download
    assert (
        post_mock.call_args.kwargs["headers"]["Authorization"] == "Bearer secret_key"
    )
    assert post_mock.call_args.kwargs["json"]["reference_image"].startswith(
        "data:image/png;base64,"
    )
    assert (
        get_mock.call_args_list[0].kwargs["headers"]["Authorization"]
        == "Bearer secret_key"
    )
    assert get_mock.call_args_list[1].args[0] == "http://127.0.0.1:18610/v1/media/pic.png"
    assert (
        get_mock.call_args_list[1].kwargs["headers"]["Authorization"]
        == "Bearer secret_key"
    )


def test_generate_video_resolves_relative_media_url_and_downloads(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("MUSE2API_KEY", "secret_key")
    post_resp = Mock(status_code=200)
    post_resp.json.return_value = {"task_id": "vid-123"}
    poll_resp = Mock(status_code=200)
    poll_resp.json.return_value = {"status": "completed", "url": "/v1/media/out.mp4"}
    dl_resp = Mock(status_code=200, content=b"mp4bytes")

    monkeypatch.setattr("requests.post", Mock(return_value=post_resp))
    get_mock = Mock(side_effect=[poll_resp, dl_resp])
    monkeypatch.setattr("requests.get", get_mock)
    monkeypatch.setattr("time.sleep", Mock())

    out = generate_video(
        "sizzling pan", tmp_path / "clip.mp4", duration=5, aspect_ratio="9:16"
    )
    assert out.read_bytes() == b"mp4bytes"
    assert (
        get_mock.call_args_list[1].kwargs["headers"]["Authorization"]
        == "Bearer secret_key"
    )


def test_generate_video_omits_auth_header_for_external_media_url(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("MUSE2API_BASE_URL", "http://127.0.0.1:18610")
    monkeypatch.setenv("MUSE2API_KEY", "secret_key")

    post_resp = Mock(status_code=200)
    post_resp.json.return_value = {"task_id": "vid-ext"}
    poll_resp = Mock(status_code=200)
    poll_resp.json.return_value = {
        "status": "completed",
        "url": "https://cdn.example.com/out.mp4",
    }
    dl_resp = Mock(status_code=200, content=b"cdn-mp4")

    monkeypatch.setattr("requests.post", Mock(return_value=post_resp))
    get_mock = Mock(side_effect=[poll_resp, dl_resp])
    monkeypatch.setattr("requests.get", get_mock)
    monkeypatch.setattr("time.sleep", Mock())

    out = generate_video("sizzling pan", tmp_path / "ext.mp4")
    assert out.read_bytes() == b"cdn-mp4"
    assert (
        get_mock.call_args_list[0].kwargs["headers"]["Authorization"]
        == "Bearer secret_key"
    )
    assert get_mock.call_args_list[1].args[0] == "https://cdn.example.com/out.mp4"
    assert "Authorization" not in get_mock.call_args_list[1].kwargs["headers"]

    # Relative same-origin path still receives Authorization header
    poll_rel = Mock(status_code=200)
    poll_rel.json.return_value = {"status": "completed", "url": "/v1/media/out.mp4"}
    dl_rel = Mock(status_code=200, content=b"local-mp4")
    get_mock_rel = Mock(side_effect=[poll_rel, dl_rel])
    monkeypatch.setattr("requests.get", get_mock_rel)

    out_rel = generate_video("sizzling pan", tmp_path / "rel.mp4")
    assert out_rel.read_bytes() == b"local-mp4"
    assert (
        get_mock_rel.call_args_list[1].kwargs["headers"]["Authorization"]
        == "Bearer secret_key"
    )


def test_generate_video_raises_on_failed_status(tmp_path, monkeypatch):
    post_resp = Mock(status_code=200)
    post_resp.json.return_value = {"task_id": "vid-fail"}
    poll_resp = Mock(status_code=200)
    poll_resp.json.return_value = {"status": "failed", "error": "quota exceeded"}

    monkeypatch.setattr("requests.post", Mock(return_value=post_resp))
    monkeypatch.setattr("requests.get", Mock(return_value=poll_resp))
    monkeypatch.setattr("time.sleep", Mock())

    with pytest.raises(RuntimeError, match="vid-fail"):
        generate_video("chop", tmp_path / "clip.mp4")


def test_generate_video_raises_on_poll_timeout(tmp_path, monkeypatch):
    post_resp = Mock(status_code=200)
    post_resp.json.return_value = {"task_id": "vid-slow"}
    poll_resp = Mock(status_code=200)
    poll_resp.json.return_value = {"status": "processing", "progress": 20}

    monkeypatch.setattr("requests.post", Mock(return_value=post_resp))
    monkeypatch.setattr("requests.get", Mock(return_value=poll_resp))
    monkeypatch.setattr("time.sleep", Mock())
    ticks = iter([0.0, 5.0, 12.0])
    monkeypatch.setattr("time.monotonic", lambda: next(ticks, 100.0))

    with pytest.raises(TimeoutError, match="vid-slow"):
        generate_video(
            "slow sim", tmp_path / "clip.mp4", poll_timeout=10, poll_interval=1.0
        )


def test_generate_video_validates_duration_range(tmp_path):
    with pytest.raises(ValueError, match="duration"):
        generate_video("too short", tmp_path / "clip.mp4", duration=0)
    with pytest.raises(ValueError, match="duration"):
        generate_video("too long", tmp_path / "clip.mp4", duration=11)


def test_tool_registry_auto_discovers_muse2api_image_and_video(tmp_path, monkeypatch):
    from tools.base_tool import ToolStatus
    from tools.tool_registry import ToolRegistry

    monkeypatch.setenv("MUSE2API_KEY", "secret_key")

    reg = ToolRegistry()
    reg.discover()

    img_tool = reg.get("muse2api_image")
    vid_tool = reg.get("muse2api_video")
    assert img_tool is not None
    assert vid_tool is not None
    assert img_tool.capability == "image_generation"
    assert img_tool.provider == "muse2api"
    assert img_tool.get_status() == ToolStatus.AVAILABLE
    assert vid_tool.capability == "video_generation"
    assert vid_tool.provider == "muse2api"
    assert vid_tool.get_status() == ToolStatus.AVAILABLE

    post_resp = Mock(status_code=200)
    post_resp.json.return_value = {"task_id": "t-1"}
    poll_img = Mock(status_code=200)
    poll_img.json.return_value = {"status": "completed", "url": "/v1/media/i.png"}
    dl_img = Mock(status_code=200, content=b"img-bytes")
    poll_vid = Mock(status_code=200)
    poll_vid.json.return_value = {"status": "completed", "result": {"url": "/v1/media/v.mp4"}}
    dl_vid = Mock(status_code=200, content=b"vid-bytes")

    monkeypatch.setattr("requests.post", Mock(return_value=post_resp))
    monkeypatch.setattr("requests.get", Mock(side_effect=[poll_img, dl_img, poll_vid, dl_vid]))
    monkeypatch.setattr("time.sleep", Mock())

    img_out = tmp_path / "img.png"
    img_res = img_tool.execute({"prompt": "pan", "output_path": str(img_out)})
    assert img_res.success is True
    assert img_res.artifacts == [str(img_out)]
    assert img_out.read_bytes() == b"img-bytes"

    vid_out = tmp_path / "vid.mp4"
    vid_res = vid_tool.execute({"prompt": "pan sizzle", "duration": 5, "output_path": str(vid_out)})
    assert vid_res.success is True
    assert vid_res.artifacts == [str(vid_out)]
    assert vid_out.read_bytes() == b"vid-bytes"


def test_concurrency_semaphore_clamped_to_max_two(monkeypatch):
    from tools.muse2api_client import _get_semaphore

    monkeypatch.setenv("MUSE2API_MAX_CONCURRENCY", "10")
    assert _get_semaphore()._value <= 2
    monkeypatch.setenv("MUSE2API_MAX_CONCURRENCY", "1")
    assert _get_semaphore()._value == 1


def test_tools_return_error_result_on_failure(tmp_path, monkeypatch):
    from tools.graphics.muse2api_image import Muse2ApiImageTool
    from tools.video.muse2api_video import Muse2ApiVideoTool

    monkeypatch.setattr(
        "requests.post", Mock(side_effect=requests.ConnectionError("down"))
    )
    monkeypatch.setattr("time.sleep", Mock())

    img_res = Muse2ApiImageTool().execute(
        {"prompt": "pan", "output_path": str(tmp_path / "fail.png")}
    )
    assert img_res.success is False
    assert img_res.error and "muse2api image generation failed" in img_res.error

    vid_res = Muse2ApiVideoTool().execute(
        {"prompt": "pan", "duration": 99, "output_path": str(tmp_path / "fail.mp4")}
    )
    assert vid_res.success is False
    assert vid_res.error and "duration must be between 1 and 10" in vid_res.error
