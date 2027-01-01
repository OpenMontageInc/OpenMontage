from __future__ import annotations

import io
import sys
import tarfile
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT_ROOT))

from tools.video.video_compose import VideoCompose  # noqa: E402


class _Response:
    def __init__(self, status: int = 200, content_type: str = "video/mp4", body: bytes = b"fake-mp4"):
        self.status = status
        self._content_type = content_type
        self._body = io.BytesIO(body)

    def getheader(self, name: str, default: str = "") -> str:
        return self._content_type if name.lower() == "content-type" else default

    def read(self, size: int = -1) -> bytes:
        return self._body.read(size)


class _Connection:
    def __init__(self, response: _Response):
        self.response = response
        self.headers: dict[str, str] = {}
        self.sent = bytearray()
        self.request = None
        self.closed = False

    def putrequest(self, method: str, path: str) -> None:
        self.request = (method, path)

    def putheader(self, name: str, value: str) -> None:
        self.headers[name.lower()] = value

    def endheaders(self) -> None:
        pass

    def send(self, data: bytes) -> None:
        self.sent.extend(data)

    def getresponse(self) -> _Response:
        return self.response

    def close(self) -> None:
        self.closed = True


def test_remote_render_streams_archive_and_persists_mp4(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    props = tmp_path / "props.json"
    props.write_text('{"title":"test"}', encoding="utf-8")
    public = tmp_path / "public"
    public.mkdir()
    (public / "asset.txt").write_text("asset", encoding="utf-8")
    output = tmp_path / "result.mp4"
    connection = _Connection(_Response())
    monkeypatch.setattr("http.client.HTTPSConnection", lambda *args, **kwargs: connection)

    VideoCompose._remote_gpu_render(
        "https://worker.example.test/base", "secret-header-only", "HeroTitle", props, public, output,
    )

    assert output.read_bytes() == b"fake-mp4"
    assert connection.request == ("POST", "/base/v1/render?composition_id=HeroTitle")
    assert connection.headers["x-worker-token"] == "secret-header-only"
    assert "secret-header-only" not in connection.request[1]
    assert connection.headers["transfer-encoding"] == "chunked"
    assert connection.closed is True
    framed = io.BytesIO(connection.sent)
    archive_bytes = bytearray()
    while True:
        line = framed.readline().strip()
        size = int(line, 16)
        if size == 0:
            break
        archive_bytes.extend(framed.read(size))
        assert framed.read(2) == b"\r\n"
    archive = tarfile.open(fileobj=io.BytesIO(archive_bytes), mode="r:")
    assert set(archive.getnames()) == {"props.json", "public/asset.txt"}


@pytest.mark.parametrize("url", [
    "http://worker.example.test",
    "https://user:password@worker.example.test",
    "https://worker.example.test?token=leak",
    "https://worker.example.test#fragment",
])
def test_remote_render_rejects_unsafe_worker_urls(url: str, tmp_path: Path) -> None:
    props = tmp_path / "props.json"
    props.write_text("{}", encoding="utf-8")

    with pytest.raises(ValueError, match="HTTPS"):
        VideoCompose._remote_gpu_render(url, "hidden", "HeroTitle", props, None, tmp_path / "out.mp4")


def test_remote_render_rejects_wrong_response_and_cleans_partial_output(monkeypatch, tmp_path: Path) -> None:
    props = tmp_path / "props.json"
    props.write_text("{}", encoding="utf-8")
    output = tmp_path / "result.mp4"
    response = _Response(content_type="text/plain", body=b"not a video")
    connection = _Connection(response)
    monkeypatch.setattr("http.client.HTTPSConnection", lambda *args, **kwargs: connection)

    with pytest.raises(RuntimeError, match="unexpected content type"):
        VideoCompose._remote_gpu_render(
            "https://worker.example.test", "hidden", "HeroTitle", props, None, output,
        )
    assert not output.exists()


def test_remote_render_rejects_non_200_without_exposing_response_headers(monkeypatch, tmp_path: Path) -> None:
    props = tmp_path / "props.json"
    props.write_text("{}", encoding="utf-8")
    connection = _Connection(_Response(status=502, content_type="application/json", body=b"worker failed"))
    monkeypatch.setattr("http.client.HTTPSConnection", lambda *args, **kwargs: connection)

    with pytest.raises(RuntimeError, match="HTTP 502: worker failed"):
        VideoCompose._remote_gpu_render(
            "https://worker.example.test", "hidden", "HeroTitle", props, None, tmp_path / "out.mp4",
        )
