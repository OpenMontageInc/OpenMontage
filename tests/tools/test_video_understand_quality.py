"""Memory-oriented behavior of video_understand quality analysis."""

from __future__ import annotations

from PIL import Image

from tools.analysis.video_understand import VideoUnderstand


def test_quality_metrics_run_without_scipy_and_report_fields(tmp_path, monkeypatch):
    # The optimized implementation must not depend on scipy being installed.
    import sys
    monkeypatch.setitem(sys.modules, "scipy", None)
    monkeypatch.setitem(sys.modules, "scipy.signal", None)

    image = Image.new("RGB", (64, 48), (200, 200, 200))
    results = VideoUnderstand()._analyze_quality([image])

    assert len(results) == 1
    result = results[0]
    assert result["resolution"] == "64x48"
    assert result["brightness"] == 200.0
    assert result["contrast"] == 0.0
    assert result["blur_score"] == 0.0
    assert "blurry" in result["issues"]


def test_execute_closes_frames_and_releases_on_success(tmp_path):
    closed = {"value": False}

    class Frame:
        width = 10
        height = 10

        def __array__(self, dtype=None, copy=None):
            import numpy as np
            return np.full((10, 10, 3), 120, dtype=dtype or np.uint8)

        def close(self):
            closed["value"] = True

    tool = VideoUnderstand()
    tool._load_frames = lambda *a, **k: [Frame()]  # type: ignore[method-assign]
    source = tmp_path / "image.png"
    source.write_bytes(b"x")

    result = tool.execute({"input_path": str(source), "mode": "quality"})

    assert result.success is True
    assert closed["value"] is True
