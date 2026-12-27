"""Caption colors can be any CSS color, not only #RRGGBB.

Source-text assertions, same idiom as test_caption_rtl_direction_contract.py.
"""

import re
from pathlib import Path

CAPTION = Path(__file__).resolve().parents[2] / "remotion-composer/src/components/CaptionOverlay.tsx"


def test_no_hex_alpha_is_appended_to_a_color_prop():
    """"white" + "99" is not a color, and words not yet spoken were then drawn in black."""
    src = CAPTION.read_text(encoding="utf-8")
    assert not re.search(r"olor\}[0-9a-f]{2}\b", src)
    assert "color-mix(in srgb, ${color} 60%, transparent)" in src
    assert "color-mix(in srgb, ${highlightColor} 40%, transparent)" in src
