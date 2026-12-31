"""yt-dlp executable fallback. Offline: the executable and subprocess are simulated."""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from tools.analysis.video_downloader import VideoDownloader
from tools.base_tool import ToolCommandError, ToolStatus


def test_configured_executable_makes_tool_available(monkeypatch, tmp_path):
    exe = tmp_path / "yt-dlp.exe"
    exe.write_bytes(b"")
    monkeypatch.setitem(sys.modules, "yt_dlp", None)  # import raises ImportError
    monkeypatch.setenv("YT_DLP_PATH", str(exe))

    assert VideoDownloader().get_status() == ToolStatus.AVAILABLE


@pytest.fixture
def exe_backend(monkeypatch, tmp_path):
    """No Python module; a fake executable whose invocations are recorded."""
    exe = tmp_path / "yt-dlp.exe"
    exe.write_bytes(b"")
    monkeypatch.setitem(sys.modules, "yt_dlp", None)
    monkeypatch.setenv("YT_DLP_PATH", str(exe))
    calls = []

    def fake_run(self, cmd, **kwargs):
        calls.append(cmd)
        if "--output" in cmd and "--skip-download" not in cmd:  # leave a file, as yt-dlp would
            out = cmd[cmd.index("--output") + 1]
            Path(out.replace("%(ext)s", "wav" if "--extract-audio" in cmd else "mp4")).write_bytes(b"x")
        return subprocess.CompletedProcess(cmd, 0, stdout='{"title": "T", "duration": 5}', stderr="")

    monkeypatch.setattr(VideoDownloader, "run_command", fake_run)
    return str(exe), calls


def test_metadata_comes_from_executable(exe_backend, tmp_path):
    exe, calls = exe_backend

    result = VideoDownloader().execute(
        {"url": "https://example.com/v", "output_dir": str(tmp_path / "o"), "format": "metadata_only"}
    )

    assert result.success, result.error
    assert result.data["metadata"]["title"] == "T"
    assert calls[0][0] == exe
    assert calls[0][-2:] == ["--", "https://example.com/v"]


@pytest.mark.parametrize(
    "dl_format, expected",
    [
        ("video", ["--format", "--merge-output-format", "mp4", "--no-playlist"]),
        ("audio_only", ["--extract-audio", "--audio-format", "wav", "--audio-quality", "0"]),
        ("subtitles_only", ["--write-subs", "--write-auto-subs", "--sub-langs", "en", "--skip-download"]),
    ],
)
def test_downloads_go_through_executable(exe_backend, tmp_path, dl_format, expected):
    exe, calls = exe_backend

    result = VideoDownloader().execute(
        {"url": "https://example.com/v", "output_dir": str(tmp_path / "o"), "format": dl_format}
    )

    assert result.success, result.error
    download = calls[1]
    assert download[0] == exe
    assert set(expected) <= set(download)
    assert "--output" in download
    assert download[-2:] == ["--", "https://example.com/v"]


@pytest.mark.parametrize("configured", ["missing.exe", ""])
def test_no_backend_gives_explicit_error(monkeypatch, tmp_path, configured):
    monkeypatch.setitem(sys.modules, "yt_dlp", None)
    monkeypatch.setenv("YT_DLP_PATH", configured)
    monkeypatch.setattr(shutil, "which", lambda name: None)

    tool = VideoDownloader()
    result = tool.execute({"url": "https://example.com/v", "output_dir": str(tmp_path / "o")})

    assert tool.get_status() == ToolStatus.UNAVAILABLE
    assert not result.success
    assert "YT_DLP_PATH" in result.error


def test_executable_failure_is_reported(exe_backend, monkeypatch, tmp_path):
    def fail(self, cmd, **kwargs):
        raise ToolCommandError(1, cmd, detail="ERROR: unsupported URL")

    monkeypatch.setattr(VideoDownloader, "run_command", fail)

    result = VideoDownloader().execute(
        {"url": "https://example.com/v", "output_dir": str(tmp_path / "o")}
    )

    assert not result.success
    assert "unsupported URL" in result.error


@pytest.mark.parametrize("dl_format", ["metadata_only", "video"])
def test_secrets_are_not_returned_in_errors(exe_backend, monkeypatch, tmp_path, dl_format):
    def fail(self, cmd, **kwargs):
        detail = "ERROR: HTTPS://u:SECRET@h.example/p?t=SECRET\nAuthorization: Bearer SECRET"
        raise ToolCommandError(1, cmd, detail=detail)

    monkeypatch.setattr(VideoDownloader, "run_command", fail)

    result = VideoDownloader().execute(
        {"url": "https://example.com/v?token=SECRET", "output_dir": str(tmp_path / "o"), "format": dl_format}
    )

    returned = f"{result.error} {result.data}"
    assert "SECRET" not in returned
    assert "<redacted>" in returned


def test_query_secret_without_a_scheme_is_redacted(exe_backend, monkeypatch, tmp_path):
    def fail(self, cmd, **kwargs):  # what yt-dlp's generic extractor prints
        raise ToolCommandError(1, cmd, detail="ERROR: [generic] v?token=SECRET: Unable to download webpage")

    monkeypatch.setattr(VideoDownloader, "run_command", fail)

    result = VideoDownloader().execute(
        {"url": "https://example.com/v", "output_dir": str(tmp_path / "o"), "format": "video"}
    )

    assert "SECRET" not in f"{result.error} {result.data}"


def test_every_executable_call_has_a_timeout(exe_backend, monkeypatch, tmp_path):
    timeouts = []

    def fake_run(self, cmd, **kwargs):
        timeouts.append(kwargs.get("timeout"))
        return subprocess.CompletedProcess(cmd, 0, stdout='{"title": "T"}', stderr="")

    monkeypatch.setattr(VideoDownloader, "run_command", fake_run)

    VideoDownloader().execute(
        {"url": "https://example.com/v", "output_dir": str(tmp_path / "o"), "format": "audio_only"}
    )

    assert len(timeouts) == 2 and all(timeouts)


def test_metadata_only_reports_executable_failure(exe_backend, monkeypatch, tmp_path):
    def fail(self, cmd, **kwargs):
        raise subprocess.TimeoutExpired(cmd, 120)

    monkeypatch.setattr(VideoDownloader, "run_command", fail)

    result = VideoDownloader().execute(
        {"url": "https://example.com/v", "output_dir": str(tmp_path / "o"), "format": "metadata_only"}
    )

    assert not result.success
    assert "timed out" in result.error


@pytest.mark.parametrize("dl_format", ["video", "audio_only"])
def test_download_without_an_output_file_fails(exe_backend, monkeypatch, tmp_path, dl_format):
    def writes_nothing(self, cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, stdout='{"title": "T"}', stderr="")

    monkeypatch.setattr(VideoDownloader, "run_command", writes_nothing)

    result = VideoDownloader().execute(
        {"url": "https://example.com/v", "output_dir": str(tmp_path / "o"), "format": dl_format}
    )

    assert not result.success
    assert "no file" in result.error


def test_failed_subtitle_download_is_not_a_success(exe_backend, monkeypatch, tmp_path):
    def fail(self, cmd, **kwargs):
        raise ToolCommandError(1, cmd, detail="ERROR: HTTP 429")

    monkeypatch.setattr(VideoDownloader, "run_command", fail)

    result = VideoDownloader().execute(
        {"url": "https://example.com/v", "output_dir": str(tmp_path / "o"), "format": "subtitles_only"}
    )

    assert not result.success
    assert "429" in result.error


def test_metadata_only_fails_without_backend(monkeypatch, tmp_path):
    monkeypatch.setitem(sys.modules, "yt_dlp", None)
    monkeypatch.setenv("YT_DLP_PATH", "missing.exe")

    result = VideoDownloader().execute(
        {"url": "https://example.com/v", "output_dir": str(tmp_path / "o"), "format": "metadata_only"}
    )

    assert not result.success
    assert "YT_DLP_PATH" in result.error
