"""Regression test: chromakey fallback must composite onto bg_color.

When the primary compositing ffmpeg call raised, _process_chromakey built a
cmd_retry composite but never ran it. It ran a keyed-only chromakey command
instead, leaving transparency that _reconstruct_video's yuv420p encode turned
black, while still counting the frame as processed and reporting success.
"""

from pathlib import Path

from tools.video.green_screen_processor import GreenScreenProcessor


class _Result:
    returncode = 0
    stdout = ""
    stderr = ""


def _setup_dirs(tmp_path):
    frames = tmp_path / "frames"
    processed = tmp_path / "processed"
    frames.mkdir()
    processed.mkdir()
    (frames / "frame_0000.png").write_bytes(b"stub")
    return frames, processed


def test_failed_primary_reruns_composite_onto_background(tmp_path, monkeypatch):
    frames, processed = _setup_dirs(tmp_path)
    calls = []

    def fake_run(self, cmd, **kwargs):
        calls.append([str(part) for part in cmd])
        if len(calls) == 1:
            raise RuntimeError("primary composite failed")
        Path(cmd[-1]).write_bytes(b"png")
        return _Result()

    monkeypatch.setattr(GreenScreenProcessor, "run_command", fake_run)

    ok = GreenScreenProcessor()._process_chromakey(
        frames, processed, "#0E172A", 1, 320, 240
    )

    assert ok is True
    assert len(calls) == 2
    retry = " ".join(calls[1])
    assert "color=c=0x0E172A:size=320x240" in retry
    assert "overlay=" in retry
    for call in calls:
        joined = " ".join(call)
        assert "color=c=0x0E172A" in joined, "fallback dropped the background"
        assert "-vf" not in call, "keyed-only chromakey command must not be used"
    assert (processed / "frame_0000.png").exists()


def test_failed_retry_does_not_accept_keyed_only_or_stale_output(tmp_path, monkeypatch):
    frames, processed = _setup_dirs(tmp_path)
    out_path = processed / "frame_0000.png"

    def fake_run(self, cmd, **kwargs):
        # Simulate a half-written file from the failed primary attempt.
        out_path.write_bytes(b"partial")
        raise RuntimeError("ffmpeg failed")

    monkeypatch.setattr(GreenScreenProcessor, "run_command", fake_run)

    ok = GreenScreenProcessor()._process_chromakey(
        frames, processed, "#0E172A", 1, 320, 240
    )

    assert ok is False
    assert not out_path.exists()
