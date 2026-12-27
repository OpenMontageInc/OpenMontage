"""Regression tests: auto-reframe crop updates must use real face timestamps.

_compute_face_tracked_crop discarded each face's timestamp_seconds, and
_render_dynamic_crop rebuilt sendcmd times as i * (1 / (fps / int(fps/5))) —
hardcoded to ~5 samples/s. Any other sample_fps or precomputed tracking JSON
at a different rate produced a trajectory running at the wrong speed.
"""

from pathlib import Path

from tools.video.auto_reframe import AutoReframe


class _Result:
    returncode = 0
    stdout = ""
    stderr = ""


def _moving_faces(timestamps):
    return [
        {
            "timestamp_seconds": ts,
            "bbox": {"x": 0.2 + 0.15 * i, "y": 0.45, "width": 0.1, "height": 0.1},
        }
        for i, ts in enumerate(timestamps)
    ]


def test_face_timestamps_are_preserved_for_dynamic_crop():
    tool = AutoReframe()
    x, y = tool._compute_face_tracked_crop(
        _moving_faces([0.0, 1.2, 2.4, 5.0]),
        1000, 1000, 500, 500,
        30.0, 1, 0.4,
    )
    assert isinstance(x, list) and isinstance(y, list)
    assert tool._last_face_timestamps == [0.0, 1.2, 2.4, 5.0]


def test_stable_face_timestamps_are_cleared():
    tool = AutoReframe()
    faces = [
        {"timestamp_seconds": 0.0, "bbox": {"x": 0.45, "y": 0.45, "width": 0.1, "height": 0.1}},
        {"timestamp_seconds": 1.0, "bbox": {"x": 0.46, "y": 0.45, "width": 0.1, "height": 0.1}},
    ]
    x, y = tool._compute_face_tracked_crop(faces, 1000, 1000, 500, 500, 30.0, 1, 0.4)
    assert isinstance(x, int) and isinstance(y, int)
    assert tool._last_face_timestamps is None


def _capture_sendcmd(tmp_path, monkeypatch, timestamps):
    captured = {}

    def fake_run(self, cmd, **kwargs):
        cmd = [str(part) for part in cmd]
        vf = cmd[cmd.index("-vf") + 1]
        start = vf.index("sendcmd=f='") + len("sendcmd=f='")
        end = vf.index("':flags=enter")
        captured["sendcmd"] = Path(vf[start:end]).read_text(encoding="utf-8")
        return _Result()

    monkeypatch.setattr(AutoReframe, "run_command", fake_run)
    tool = AutoReframe()
    result = tool._render_dynamic_crop(
        tmp_path / "in.mp4", tmp_path / "out.mp4",
        [10, 20, 30], [5, 15, 25],
        500, 500, 1080, 1080,
        30.0, "libx264", 18,
        timestamps=timestamps,
    )
    assert result.success
    return captured["sendcmd"]


def test_sendcmd_uses_actual_face_timestamps(tmp_path, monkeypatch):
    content = _capture_sendcmd(tmp_path, monkeypatch, [0.2, 2.5, 4.8])
    assert "0.200 [enter] crop x 10;" in content
    assert "2.500 [enter] crop x 20;" in content
    assert "4.800 [enter] crop y 25;" in content
    assert "0.400 [enter]" not in content


def test_sendcmd_falls_back_when_timestamps_absent(tmp_path, monkeypatch):
    content = _capture_sendcmd(tmp_path, monkeypatch, None)
    assert "0.000 [enter] crop x 10;" in content
    assert "0.200 [enter] crop x 20;" in content
    assert "0.400 [enter] crop y 25;" in content
