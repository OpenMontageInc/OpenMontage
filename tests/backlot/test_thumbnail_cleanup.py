"""Backlot thumbnail cache must not leak temp files on failed conversions."""

from __future__ import annotations

import subprocess

from backlot import server as server_mod


def test_failed_video_thumbnail_removes_temp_file(tmp_path, monkeypatch):
    thumb_dir = tmp_path / "thumbs"
    monkeypatch.setattr(server_mod, "THUMB_CACHE_DIR", thumb_dir)
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"not a real video")

    def failing_ffmpeg(cmd, **_kwargs):
        # Simulate ffmpeg creating a partial temp output before failing.
        for arg in cmd:
            if str(arg).endswith(".tmp.jpg"):
                from pathlib import Path
                Path(arg).write_bytes(b"partial")
        return subprocess.CompletedProcess(cmd, returncode=1, stdout=b"", stderr=b"boom")

    monkeypatch.setattr(subprocess, "run", failing_ffmpeg)

    assert server_mod._thumbnail_for(source, 320) is None
    leftovers = list(thumb_dir.iterdir()) if thumb_dir.exists() else []
    assert leftovers == []
