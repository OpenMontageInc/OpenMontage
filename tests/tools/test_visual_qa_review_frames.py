"""Review frames taken close together must not overwrite each other."""
from pathlib import Path
from types import SimpleNamespace

from tools.analysis.visual_qa import VisualQA


def _review(monkeypatch, tmp_path, timestamps):
    tool = VisualQA()
    video = tmp_path / "video.mp4"
    video.touch()

    def fake_ffmpeg(cmd, **kwargs):
        Path(cmd[-1]).write_text(cmd[cmd.index("-ss") + 1])
        return SimpleNamespace(stdout="", stderr="")

    monkeypatch.setattr(tool, "run_command", fake_ffmpeg)
    result = tool.execute({
        "operation": "review", "input_path": str(video),
        "output_dir": str(tmp_path), "timestamps": timestamps,
    })
    assert result.success, result.error
    return result.data["frames"]


def test_frames_within_a_tenth_of_a_second_keep_their_own_file(monkeypatch, tmp_path):
    frames = _review(monkeypatch, tmp_path, [5.0, 5.04, 5.08])
    assert [Path(f["path"]).read_text() for f in frames] == ["5.0", "5.04", "5.08"]


def test_frame_names_with_one_decimal_stay_the_same(monkeypatch, tmp_path):
    frames = _review(monkeypatch, tmp_path, [0, 1.5, 12.0])
    assert [Path(f["path"]).name for f in frames] == ["frame_0_0s.jpg", "frame_1_5s.jpg", "frame_12_0s.jpg"]
