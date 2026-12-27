"""Regression test: eye_enhance must honor the requested output codec.

The mediapipe path read the requested codec into an unused variable and
hardcoded libx264 in the mux command; the OpenCV-only and ffmpeg-fallback
paths also ignored the codec input.
"""

from tools.enhancement.eye_enhance import EyeEnhance


class _Result:
    returncode = 0
    stdout = ""
    stderr = ""


def test_ffmpeg_fallback_uses_requested_codec(tmp_path, monkeypatch):
    source = tmp_path / "in.mp4"
    output = tmp_path / "out.mp4"
    source.write_bytes(b"stub")
    captured = []

    def fake_run(self, cmd, **kwargs):
        captured.append([str(part) for part in cmd])
        return _Result()

    monkeypatch.setattr(EyeEnhance, "run_command", fake_run)
    result = EyeEnhance()._enhance_ffmpeg_fallback(
        source, output, {"codec": "libx265", "crf": 20}
    )

    assert result.success
    cmd = captured[0]
    codec_index = cmd.index("-c:v") + 1
    assert cmd[codec_index] == "libx265"
    assert "-crf" in cmd and cmd[cmd.index("-crf") + 1] == "20"
