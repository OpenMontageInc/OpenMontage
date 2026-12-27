"""Regression tests: theme pace covers all schema values and overlay opacity applies.

_build_theme_from_playbook handled only fast/slow, so the schema-valid
rapid/deliberate paces fell back to moderate motion. _overlay read opacity
into an unused local, silently ignoring it.
"""

from styles import playbook_loader
from tools.video.video_compose import VideoCompose

PALETTE = {
    "primary": ["#111111"],
    "accent": ["#222222"],
    "background": "#FFFFFF",
    "text": "#000000",
}


def _theme(monkeypatch, pace):
    playbook = {"identity": {"pace": pace}, "visual_language": {"color_palette": PALETTE}}
    monkeypatch.setattr(playbook_loader, "load_playbook", lambda name: playbook)
    return VideoCompose._build_theme_from_playbook("x", {})


def test_every_pace_enum_value_changes_motion_from_default(monkeypatch):
    themes = {
        pace: _theme(monkeypatch, pace)
        for pace in ("rapid", "fast", "moderate", "deliberate", "slow")
    }
    durations = {pace: theme["transitionDuration"] for pace, theme in themes.items()}
    assert durations["rapid"] < durations["fast"] < durations["moderate"]
    assert durations["moderate"] < durations["deliberate"] < durations["slow"]
    for pace in ("rapid", "deliberate"):
        assert themes[pace]["springConfig"] != themes["moderate"]["springConfig"]


def test_overlay_applies_requested_opacity(tmp_path, monkeypatch):
    base = tmp_path / "base.mp4"
    asset = tmp_path / "logo.png"
    base.write_bytes(b"base")
    asset.write_bytes(b"asset")
    captured = []

    class _Result:
        returncode = 0
        stdout = ""
        stderr = ""

    def fake_run(self, cmd, **kwargs):
        captured.append([str(part) for part in cmd])
        return _Result()

    monkeypatch.setattr(VideoCompose, "run_command", fake_run)
    result = VideoCompose()._overlay({
        "input_path": str(base),
        "output_path": str(tmp_path / "out.mp4"),
        "overlays": [{"asset_path": str(asset), "opacity": 0.5}],
    })

    assert result.success
    filter_complex = captured[0][captured[0].index("-filter_complex") + 1]
    assert "colorchannelmixer=aa=0.5" in filter_complex

    captured.clear()
    VideoCompose()._overlay({
        "input_path": str(base),
        "output_path": str(tmp_path / "out2.mp4"),
        "overlays": [{"asset_path": str(asset)}],
    })
    filter_complex = captured[0][captured[0].index("-filter_complex") + 1]
    assert "colorchannelmixer" not in filter_complex
