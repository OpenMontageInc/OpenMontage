"""Regression tests: source_media_review must not call a file "reviewed" without a probe.

review_source_media set reviewed=True before running any probe. When ffprobe
was missing or exited non-zero (corrupt/unsupported media), the artifact still
listed the file as reviewed with an empty technical_probe and a 0.0s summary.
Since the schema pins reviewed to true, an unprobeable file must be skipped
instead, and a non-zero ffprobe exit must be surfaced as a quality risk.
"""

import json
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from lib import source_media_review as smr
from schemas.artifacts import validate_artifact


class _NoTools:
    def get(self, name):
        return None


def _failed_run(cmd, **kwargs):
    return subprocess.CompletedProcess(cmd, 1, "", "ffprobe: invalid data")


def test_unprobeable_files_are_not_reported_as_reviewed(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _failed_run)
    video = tmp_path / "fake.mp4"
    audio = tmp_path / "fake.mp3"
    video.write_bytes(b"not a video")
    audio.write_bytes(b"not audio")

    art = smr.review_source_media([video, audio], {}, tool_registry=_NoTools())

    assert art["files"] == []
    validate_artifact("source_media_review", art)
    assert any("Could not review fake.mp4" in implication
               for implication in art["planning_implications"])
    assert any("Could not review fake.mp3" in implication
               for implication in art["planning_implications"])
    # A failed probe does not mean no source media was supplied.
    assert "No source media available — production is fully generated." not in art[
        "planning_implications"
    ]
    assert "fake.mp4" in art["summary"]
    assert "fake.mp3" in art["summary"]


def test_no_supplied_files_keeps_fully_generated_implication():
    art = smr.review_source_media([], {}, tool_registry=_NoTools())

    assert art["files"] == []
    validate_artifact("source_media_review", art)
    assert "No source media available — production is fully generated." in art[
        "planning_implications"
    ]


def test_svg_is_probed_from_root_dimensions(tmp_path):
    svg = tmp_path / "logo.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="600"></svg>',
        encoding="utf-8",
    )

    art = smr.review_source_media([svg], {}, tool_registry=_NoTools())

    assert len(art["files"]) == 1
    entry = art["files"][0]
    assert entry["reviewed"] is True
    assert entry["media_type"] == "image"
    assert entry["technical_probe"]["file_size_bytes"] == svg.stat().st_size
    assert entry["technical_probe"]["resolution"] == "800x600"
    validate_artifact("source_media_review", art)


def test_svg_viewbox_provides_resolution(tmp_path):
    svg = tmp_path / "icon.svg"
    svg.write_text(
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1024 768"></svg>',
        encoding="utf-8",
    )

    art = smr.review_source_media([svg], {}, tool_registry=_NoTools())

    assert len(art["files"]) == 1
    assert art["files"][0]["technical_probe"]["resolution"] == "1024x768"
    validate_artifact("source_media_review", art)


def test_nonzero_ffprobe_exit_records_a_quality_risk(tmp_path, monkeypatch):
    monkeypatch.setattr(subprocess, "run", _failed_run)
    video = tmp_path / "corrupt.mp4"
    audio = tmp_path / "corrupt.mp3"
    video.write_bytes(b"x")
    audio.write_bytes(b"x")

    video_probe = smr._probe_video(video, _NoTools())
    audio_probe = smr._probe_audio(audio, _NoTools())

    assert video_probe["technical_probe"] == {}
    assert any("exited with code 1" in risk for risk in video_probe["quality_risks"])
    assert audio_probe["technical_probe"] == {}
    assert any("exited with code 1" in risk for risk in audio_probe["quality_risks"])


def test_successful_probe_still_marks_file_reviewed(tmp_path, monkeypatch):
    payload = {
        "format": {"duration": "5.0", "size": "1000", "bit_rate": "200000"},
        "streams": [
            {"codec_type": "video", "width": 1920, "height": 1080,
             "r_frame_rate": "30/1", "codec_name": "h264"},
            {"codec_type": "audio", "codec_name": "aac",
             "sample_rate": "48000", "channels": 2},
        ],
    }

    def _ok_run(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 0, json.dumps(payload), "")

    monkeypatch.setattr(subprocess, "run", _ok_run)
    video = tmp_path / "real.mp4"
    video.write_bytes(b"stub")

    art = smr.review_source_media([video], {}, tool_registry=_NoTools())

    assert len(art["files"]) == 1
    entry = art["files"][0]
    assert entry["reviewed"] is True
    assert entry["technical_probe"]["resolution"] == "1920x1080"
    validate_artifact("source_media_review", art)
