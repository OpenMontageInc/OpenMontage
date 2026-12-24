from __future__ import annotations

from pathlib import Path

import pytest

import tools.video.stock_sources as stock_sources
from tools.video.direct_clip_search import DirectClipSearch
from tools.video.stock_sources.base import Candidate


class RecordingSource:
    """Stock source stub that writes wherever the tool asks it to."""

    name = "stub"

    def __init__(self, source_ids: list[str]) -> None:
        self.source_ids = source_ids
        self.download_paths: list[Path] = []

    def is_available(self) -> bool:
        return True

    def search(self, query, filters):
        return [
            Candidate(
                source=self.name,
                source_id=source_id,
                source_url="http://localhost/item",
                download_url="http://localhost/item.mp4",
                kind="video",
            )
            for source_id in self.source_ids
        ]

    def download(self, candidate, out_path: Path) -> Path:
        self.download_paths.append(out_path)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(b"0" * 2048)
        return out_path


def _run(monkeypatch, output_dir: Path, source: RecordingSource):
    monkeypatch.setattr(stock_sources, "available_sources", lambda: [source])
    return DirectClipSearch().execute(
        {
            "output_dir": str(output_dir),
            "queries": [{"query": "harbor"}],
            "extract_thumbnails": False,
        }
    )


@pytest.mark.parametrize(
    "source_id",
    [
        "x/../../../escaped",
        "/../../../escaped",
        "..\\..\\escaped",
        "nested/escaped",
    ],
)
def test_unsafe_clip_id_is_not_downloaded(monkeypatch, tmp_path, source_id):
    output_dir = tmp_path / "project" / "raw"
    source = RecordingSource([source_id, "good-1"])

    result = _run(monkeypatch, output_dir, source)

    assert result.success
    clips_dir = output_dir / "clips"
    assert source.download_paths == [clips_dir / "stub_good-1.mp4"]
    written = [p for p in tmp_path.rglob("*") if p.is_file()]
    assert written == [clips_dir / "stub_good-1.mp4"]
    assert [clip["clip_id"] for clip in result.data["clips"]] == ["stub_good-1"]
    assert len(result.data["errors"]) == 1
    assert result.data["errors"][0]["clip_id"] == f"stub_{source_id}"
    assert "Unsafe clip_id" in result.data["errors"][0]["error"]


def test_unsafe_clip_id_does_not_reuse_file_outside_clips_dir(monkeypatch, tmp_path):
    output_dir = tmp_path / "project" / "raw"
    # skip_existing looks the path up before any download, so the directory that
    # makes the traversal resolvable has to exist already.
    (output_dir / "clips" / "stub_x").mkdir(parents=True)
    outside = tmp_path / "private.mp4"
    outside.write_bytes(b"1" * 4096)

    source = RecordingSource(["x/../../../../private"])
    result = _run(monkeypatch, output_dir, source)

    assert result.data["clips"] == []
    assert result.data["clips_reused"] == 0
    assert source.download_paths == []
    assert outside.read_bytes() == b"1" * 4096
