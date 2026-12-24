"""Tests for scripts/qa_check.py.

Fixtures build temporary projects under ``projects/`` with a real ffmpeg-rendered
clip and an ``asset_manifest``.  No network, no Kaggle keys.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

PROJECTS_DIR_NAME = "projects"


def _make_video(path: Path, *, black: bool = False, seconds: float = 3.0) -> None:
    """Render a short MP4 (test pattern, with audio) via ffmpeg."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if black:
        vf = f"color=c=black:size=640x360:duration={seconds}"
    else:
        vf = f"testsrc2=duration={seconds}:size=640x360:rate=24"
    subprocess.run(
        [
            "ffmpeg", "-y", "-f", "lavfi", "-i", vf,
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
            "-c:v", "libx264", "-c:a", "aac", "-shortest",
            str(path),
        ],
        capture_output=True, check=True, timeout=60,
    )


def _write_manifest(project_dir: Path, expected_source: str | None,
                    assets: list[dict]) -> None:
    (project_dir / "artifacts").mkdir(parents=True, exist_ok=True)
    manifest = {}
    if expected_source:
        manifest["expected_source"] = expected_source
    manifest["assets"] = assets
    (project_dir / "artifacts" / "asset_manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )


@pytest.fixture()
def project(tmp_path, monkeypatch):
    """Chdir into a temp dir so ``scripts/qa_check.py`` reads ``projects/`` there."""
    monkeypatch.chdir(tmp_path)
    return tmp_path / PROJECTS_DIR_NAME


def _run_qa(project_id: str) -> dict:
    from scripts import qa_check
    return qa_check.qa_check(project_id)


# ------------------------------------------------------------------
# Passing project
# ------------------------------------------------------------------


class TestPass:
    def test_valid_project_passes(self, project):
        proj = project / "demo-01"
        _make_video(proj / "renders" / "final.mp4")
        _write_manifest(
            proj,
            expected_source="kaggle",
            assets=[
                {"path": "assets/video/clip.mp4", "provider": "kaggle",
                 "model": "ltx-video", "kind": "video"},
                {"path": "assets/images/frame.png", "provider": "kaggle",
                 "model": "flux-dev", "kind": "image"},
            ],
        )
        report = _run_qa("demo-01")
        assert report["passed"] is True
        assert report["failed"] == 0, report["failures"]

    def test_manifest_without_expected_source_allows_mock(self, project):
        """Without an expected Kaggle source, a mock asset is not an error."""
        proj = project / "demo-02"
        _make_video(proj / "renders" / "final.mp4")
        _write_manifest(
            proj,
            expected_source=None,
            assets=[{"path": "assets/video/clip.mp4", "provider": "kaggle-mock",
                     "model": "ltx-video (mock)", "kind": "video", "mock": True}],
        )
        report = _run_qa("demo-02")
        assert report["passed"] is True, report["failures"]


# ------------------------------------------------------------------
# Failing project
# ------------------------------------------------------------------


class TestFail:
    def test_mock_asset_where_kaggle_expected_fails(self, project):
        proj = project / "demo-03"
        _make_video(proj / "renders" / "final.mp4")
        _write_manifest(
            proj,
            expected_source="kaggle",
            assets=[{"path": "assets/video/clip.mp4", "provider": "kaggle-mock",
                     "model": "ltx-video (mock)", "kind": "video", "mock": True}],
        )
        report = _run_qa("demo-03")
        assert report["passed"] is False
        assert report["failed"] >= 1
        assert any("mock" in f.lower() or "kaggle" in f.lower() for f in report["failures"])

    def test_stock_asset_where_kaggle_expected_fails(self, project):
        proj = project / "demo-04"
        _make_video(proj / "renders" / "final.mp4")
        _write_manifest(
            proj,
            expected_source="kaggle",
            assets=[{"path": "assets/video/clip.mp4", "provider": "pexels",
                     "model": "stock-clip", "kind": "video"}],
        )
        report = _run_qa("demo-04")
        assert report["passed"] is False

    def test_missing_asset_provenance_fails(self, project):
        proj = project / "demo-05"
        _make_video(proj / "renders" / "final.mp4")
        _write_manifest(
            proj,
            expected_source="kaggle",
            assets=[{"path": "assets/video/clip.mp4"}],  # no provider/model
        )
        report = _run_qa("demo-05")
        assert report["passed"] is False

    def test_no_asset_manifest_fails(self, project):
        proj = project / "demo-06"
        _make_video(proj / "renders" / "final.mp4")
        report = _run_qa("demo-06")
        assert report["passed"] is False
        assert report["failed"] >= 1

    def test_no_final_mp4_fails(self, project):
        proj = project / "demo-07"
        proj.mkdir(parents=True)
        (proj / "artifacts").mkdir()
        _write_manifest(
            proj,
            expected_source="kaggle",
            assets=[{"path": "assets/video/clip.mp4", "provider": "kaggle",
                     "model": "ltx-video"}],
        )
        report = _run_qa("demo-07")
        assert report["passed"] is False
        assert any("final.mp4" in f.lower() for f in report["failures"])

    def test_unknown_project_fails(self, project):
        report = _run_qa("does-not-exist")
        assert report["passed"] is False
        assert "error" in report
