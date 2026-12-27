"""Regression tests: style bridge must read the palette keys the playbook schema allows.

The schema allows only primary, accent, background, text and muted in
visual_language.color_palette. The bridge read surface / muted_text instead,
so muted colors were ignored, --color-surface stayed hardcoded dark even for
light themes, and --color-secondary always fell back to a fixed green.
"""

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from lib.hyperframes_style_bridge import _FALLBACK_CSS_VARS, style_bridge


def _playbook(palette: dict) -> dict:
    return {"name": "palette-test", "visual_language": {"color_palette": palette}}


def test_schema_muted_key_is_used():
    css, _ = style_bridge(_playbook({
        "primary": ["#111111"], "accent": ["#222222"],
        "background": "#FFFFFF", "text": "#1F2937", "muted": "#8B9A7E",
    }))
    assert css["--color-muted"] == "#8B9A7E"


def test_schema_muted_key_wins_over_legacy_muted_text():
    css, _ = style_bridge(_playbook({"muted": "#8B9A7E", "muted_text": "#000000"}))
    assert css["--color-muted"] == "#8B9A7E"


def test_legacy_muted_text_still_supported():
    css, _ = style_bridge(_playbook({"muted_text": "#123456"}))
    assert css["--color-muted"] == "#123456"


def test_light_theme_surface_is_derived_not_hardcoded_dark():
    css, _ = style_bridge(_playbook({
        "background": "#F9FAFB", "text": "#1F2937",
    }))
    surface = css["--color-surface"]
    assert surface != _FALLBACK_CSS_VARS["--color-surface"]
    rgb = tuple(int(surface[i:i + 2], 16) for i in (1, 3, 5))
    assert all(channel >= 220 for channel in rgb), f"light surface expected, got {surface}"


def test_secondary_uses_second_accent_or_explicit_value():
    from_second_accent, _ = style_bridge(_playbook({"accent": ["#F59E0B", "#10B981"]}))
    assert from_second_accent["--color-secondary"] == "#10B981"

    explicit, _ = style_bridge(_playbook({"accent": ["#F59E0B", "#10B981"], "secondary": "#ABCDEF"}))
    assert explicit["--color-secondary"] == "#ABCDEF"


def test_missing_palette_keeps_fallback_surface():
    css, _ = style_bridge(None)
    assert css["--color-surface"] == _FALLBACK_CSS_VARS["--color-surface"]
    assert css["--color-secondary"] == _FALLBACK_CSS_VARS["--color-secondary"]
