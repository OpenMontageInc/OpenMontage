"""Arabic/RTL text shaping and drawing helpers.

Pillow is frequently built without libraqm, so `direction="rtl"` raises and
Arabic letters come out disconnected. Montage DZ therefore shapes text itself:
arabic_reshaper converts letters to their contextual presentation forms, and
the bidi algorithm reorders the run for display. Every text overlay in the
studio goes through this module so on-screen Darja always reads correctly.

The fonts shipped in `montage_dz/brand/fonts/` cover the full Arabic
presentation-form blocks, so shaping works without ligature gaps.
"""

from __future__ import annotations

import functools
import re
from pathlib import Path
from typing import Optional, Sequence

from PIL import Image, ImageDraw, ImageFont

from montage_dz.settings import DEFAULT_FONT, DISPLAY_FONT, FONTS_DIR

try:  # pragma: no cover - import guard for minimal environments
    import arabic_reshaper
    from bidi.algorithm import get_display

    _HAS_SHAPER = True
except Exception:  # pragma: no cover
    arabic_reshaper = None
    get_display = None
    _HAS_SHAPER = False


ARABIC_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]")

# Weights exposed by the variable fonts (Cairo: 200..1000, Noto Kufi: 100..900).
_WEIGHT_ALIASES = {
    "thin": "Light",
    "light": "Light",
    "regular": "Regular",
    "normal": "Regular",
    "medium": "Medium",
    "semibold": "SemiBold",
    "bold": "Bold",
    "extrabold": "ExtraBold",
    "black": "Black",
    "heavy": "Black",
}


def has_arabic(text: str) -> bool:
    return bool(ARABIC_RE.search(text or ""))


def shape(text: str) -> str:
    """Shape + bidi-reorder a string for rendering with a simple rasterizer."""
    if not text:
        return ""
    if not _HAS_SHAPER or not has_arabic(text):
        return text
    return get_display(arabic_reshaper.reshape(text))


_COVERAGE_CACHE: dict[str, set[int]] = {}


def _font_covers(path: str) -> set[int]:
    """Codepoints a font actually has, so we never draw a tofu box.

    Optional dependency: when fontTools is unavailable we trust the vendored
    choice (Noto Kufi covers the presentation forms) instead of failing.
    """
    if path in _COVERAGE_CACHE:
        return _COVERAGE_CACHE[path]
    try:
        from fontTools.ttLib import TTFont

        with TTFont(path, lazy=True) as font:
            cmap = set(font.getBestCmap() or {})
    except Exception:  # pragma: no cover - fontTools is optional
        cmap = set()
    _COVERAGE_CACHE[path] = cmap
    return cmap


def font_supports(path: str | Path, text: str) -> bool:
    """True when the font can draw every non-space glyph in the shaped text."""
    cmap = _font_covers(str(path))
    if not cmap:
        return True
    shaped = shape(text)
    return all(ord(ch) in cmap for ch in shaped if ch.strip())


def pick_font_for(text: str, *, display: bool = False) -> str:
    """Choose a face that can actually render `text` (presentation forms included)."""
    ordered = [DISPLAY_FONT, DEFAULT_FONT] if display else [DEFAULT_FONT, DISPLAY_FONT]
    seen: list[str] = []
    for path in ordered:
        if str(path) in seen or not Path(path).exists():
            continue
        seen.append(str(path))
        if font_supports(path, text):
            return str(path)
    return str(ordered[0])


@functools.lru_cache(maxsize=256)
def load_font(size: int, weight: str = "bold", display: bool = False) -> ImageFont.FreeTypeFont:
    """Load a shipped Arabic font at a given pixel size and weight."""
    path = DISPLAY_FONT if display else DEFAULT_FONT
    if not Path(path).exists():  # pragma: no cover - repo always ships fonts
        raise FileNotFoundError(
            f"Arabic font missing: {path}. Restore montage_dz/brand/fonts/ "
            f"(OFL-licensed, see {FONTS_DIR}/OFL-Cairo.txt)."
        )
    font = ImageFont.truetype(str(path), size)
    name = _WEIGHT_ALIASES.get(str(weight).lower(), weight)
    try:
        font.set_variation_by_name(name)
    except Exception:
        pass  # static font or unsupported axis: keep default instance
    return font


def measure(text: str, font: ImageFont.FreeTypeFont) -> int:
    return int(font.getlength(shape(text)))


def wrap(text: str, font: ImageFont.FreeTypeFont, max_width: int, max_lines: int = 0) -> list[str]:
    """Greedy word wrap measured on the shaped run (RTL safe)."""
    words = (text or "").split()
    lines: list[str] = []
    current = ""
    for word in words:
        candidate = f"{current} {word}".strip()
        if measure(candidate, font) <= max_width or not current:
            current = candidate
        else:
            lines.append(current)
            current = word
        if max_lines and len(lines) == max_lines:
            break
    if current and (not max_lines or len(lines) < max_lines):
        lines.append(current)
    if max_lines and len(lines) > max_lines:
        lines = lines[:max_lines]
    return lines


def fit_font(
    text: str,
    max_width: int,
    max_lines: int,
    start_size: int,
    weight: str = "bold",
    display: bool = False,
    min_size: int = 22,
    max_height: int = 0,
) -> tuple[ImageFont.FreeTypeFont, list[str]]:
    """Find the largest font size that fits `text` in a box.

    Both width and height are honored: an optional ``max_height`` caps the total
    block height (lines x line-height), which is what stops a 4-line headline
    from sliding under the caption band on product frames.
    """
    size = start_size
    while size > min_size:
        font = load_font(size, weight, display)
        lines = wrap(text, font, max_width)
        widest = max((measure(line, font) for line in lines), default=0)
        ascent, descent = font.getmetrics()
        height = len(lines) * int((ascent + descent) * 1.18)
        fits_height = not max_height or height <= max_height
        if len(lines) <= max_lines and widest <= max_width and fits_height:
            return font, lines
        size -= 4
    font = load_font(min_size, weight, display)
    return font, wrap(text, font, max_width, max_lines=max_lines)


def draw_block(
    draw: ImageDraw.ImageDraw,
    text: str,
    box: tuple[int, int, int, int],
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, ...],
    align: str = "right",
    line_spacing: float = 1.18,
    stroke_width: int = 0,
    stroke_fill: Optional[tuple[int, ...]] = None,
    max_lines: int = 0,
) -> int:
    """Draw wrapped RTL text inside ``box`` = (x0, y0, x1, y1). Returns height used."""
    x0, y0, x1, y1 = box
    width = x1 - x0
    lines = wrap(text, font, width, max_lines=max_lines)
    ascent, descent = font.getmetrics()
    line_h = int((ascent + descent) * line_spacing)
    y = y0
    for line in lines:
        shaped = shape(line)
        if align == "center":
            x, anchor = x0 + width // 2, "ma"
        elif align == "left":
            x, anchor = x0, "la"
        else:
            x, anchor = x1, "ra"
        # Always paint the first line (an empty block is worse than a tight fit);
        # only refuse *additional* lines that would spill past the box.
        if lines.index(line) > 0 and y + line_h > y1 + line_h * 0.15:
            break
        draw.text(
            (x, y),
            shaped,
            font=font,
            fill=fill,
            anchor=anchor,
            stroke_width=stroke_width,
            stroke_fill=stroke_fill,
        )
        y += line_h
    return y - y0


def draw_pill(
    draw: ImageDraw.ImageDraw,
    text: str,
    position: tuple[int, int],
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, ...],
    text_fill: tuple[int, ...],
    padding: tuple[int, int] = (34, 18),
    anchor: str = "ra",
    radius: int = 28,
) -> tuple[int, int, int, int]:
    """Draw a rounded label with centered text. Anchor is the pill's own anchor."""
    shaped = shape(text)
    tw = int(font.getlength(shaped))
    th = font.size
    pad_x, pad_y = padding
    w, h = tw + pad_x * 2, th + pad_y * 2
    x, y = position
    if anchor == "ra":
        x0 = x - w
    elif anchor == "ma":
        x0 = x - w // 2
    else:
        x0 = x
    if anchor in ("ra", "ma", "la"):
        y0 = y
    else:
        y0 = y - h
    draw.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=radius, fill=fill)
    draw.text((x0 + w // 2, y0 + h // 2), shaped, font=font, fill=text_fill, anchor="mm")
    return (x0, y0, x0 + w, y0 + h)


def draw_pill_block(
    draw: ImageDraw.ImageDraw,
    text: str,
    center: tuple[int, int],
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, ...],
    text_fill: tuple[int, ...],
    max_width: int,
    padding: tuple[int, int] = (34, 20),
    radius: int = 28,
    line_spacing: float = 1.2,
) -> tuple[int, int, int, int]:
    """A rounded caption pill that wraps to several lines instead of clipping."""
    lines = wrap(text, font, max_width - padding[0] * 2, max_lines=3) or [text]
    ascent, descent = font.getmetrics()
    line_h = int((ascent + descent) * line_spacing)
    widest = max((int(font.getlength(shape(line))) for line in lines), default=0)
    w = widest + padding[0] * 2
    h = line_h * len(lines) + padding[1] * 2
    x = center[0] - w // 2
    y = center[1] - h
    draw.rounded_rectangle((x, y, x + w, y + h), radius=radius, fill=fill)
    for i, line in enumerate(lines):
        draw.text(
            (center[0], y + padding[1] + line_h // 2 + i * line_h),
            shape(line),
            font=font,
            fill=text_fill,
            anchor="mm",
        )
    return (x, y, x + w, y + h)


def gradient(size: tuple[int, int], top: tuple[int, ...], bottom: tuple[int, ...]) -> Image.Image:
    """Vertical gradient image, used for kinetic backdrops."""
    w, h = size
    base = Image.new("RGB", (1, h))
    for y in range(h):
        t = y / max(h - 1, 1)
        base.putpixel(
            (0, y),
            tuple(int(top[i] + (bottom[i] - top[i]) * t) for i in range(3)),
        )
    return base.resize((w, h))


def even_spacing(total: int, count: int, start: float = 0.0) -> Sequence[float]:
    if count <= 0:
        return []
    step = max(total / count, 1)
    return [start + i * step for i in range(count)]
