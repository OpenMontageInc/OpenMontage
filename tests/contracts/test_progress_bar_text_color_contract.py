"""Explainer gives ProgressBar the theme's text color, like every other scene component."""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]


def test_progress_bar_labels_use_the_theme_text_color() -> None:
    """The component's own default is dark gray, which can't be read on a dark theme."""
    source = (REPO_ROOT / "remotion-composer/src/Explainer.tsx").read_text(encoding="utf-8")
    start = source.index("<ProgressBar")
    assert "textColor={textColor}" in source[start : source.index("/>", start)]
