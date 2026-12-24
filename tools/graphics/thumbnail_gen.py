"""Thumbnail generator (Pillow) — 1280x720 миниатюры с текстом и цветами плейбука.

Возможности:
  - фоны: сплошной цвет, градиент или изображение;
  - текст заголовка/подзаголовка;
  - 3 раскладки: ``left`` (текст слева + акцентная полоса), ``center``
    (центрированный), ``band`` (нижняя плашка);
  - цвета из плейбука (styles/<playbook>.yaml) или явные;
  - проверка контраста WCAG: если текст на фоне ниже 4.5:1, цвет текста
    автоматически меняется на чёрный/белый, коэффициент возвращается в data.

Только локальная работа (Pillow), без сети и ключей.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

from tools.base_tool import (
    BaseTool,
    Determinism,
    ExecutionMode,
    ResourceProfile,
    ToolResult,
    ToolRuntime,
    ToolStability,
    ToolTier,
)

WIDTH = 1280
HEIGHT = 720
MIN_CONTRAST = 4.5


def _hex_to_rgb(color: str) -> tuple[int, int, int]:
    color = color.strip().lstrip("#")
    if len(color) == 3:
        color = "".join(c * 2 for c in color)
    return int(color[0:2], 16), int(color[2:4], 16), int(color[4:6], 16)


def _relative_luminance(rgb: tuple[int, int, int]) -> float:
    def channel(c: int) -> float:
        s = c / 255.0
        return s / 12.92 if s <= 0.03928 else ((s + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(v) for v in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast_ratio(fg: str, bg: str) -> float:
    """WCAG контраст между двумя hex-цветами."""
    l1 = _relative_luminance(_hex_to_rgb(fg))
    l2 = _relative_luminance(_hex_to_rgb(bg))
    lighter, darker = max(l1, l2), min(l1, l2)
    return (lighter + 0.05) / (darker + 0.05)


def _pick_text_color(bg: str, preferred: str) -> tuple[str, float]:
    """Выбирает цвет текста: preferred, если контраст ≥ 4.5, иначе чёрный/белый."""
    ratio = contrast_ratio(preferred, bg)
    if ratio >= MIN_CONTRAST:
        return preferred, ratio
    best = preferred
    best_ratio = ratio
    for candidate in ("#000000", "#FFFFFF"):
        candidate_ratio = contrast_ratio(candidate, bg)
        if candidate_ratio > best_ratio:
            best, best_ratio = candidate, candidate_ratio
    return best, best_ratio


def _resolve_font(font_path: str | None, size: int):
    from PIL import ImageFont

    candidates = []
    if font_path:
        candidates.append(font_path)
    candidates += [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "arialbd.ttf",
        "arial.ttf",
    ]
    for candidate in candidates:
        try:
            return ImageFont.truetype(candidate, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _wrap_text(draw, text: str, font, max_width: int) -> list[str]:
    """Простой перенос по словам под max_width."""
    words = text.split()
    if not words:
        return [""]
    lines: list[str] = []
    current = words[0]
    for word in words[1:]:
        trial = f"{current} {word}"
        if draw.textlength(trial, font=font) <= max_width:
            current = trial
        else:
            lines.append(current)
            current = word
    lines.append(current)
    return lines


def _load_playbook_colors(playbook: str | None) -> dict[str, str]:
    """Достаёт цвета из styles/<playbook>.yaml (или значения по умолчанию)."""
    defaults = {
        "background": "#0F172A",
        "primary": "#38BDF8",
        "accent": "#F59E0B",
        "text": "#FFFFFF",
    }
    if not playbook:
        return defaults
    try:
        import yaml

        root = Path(__file__).resolve().parent.parent.parent
        path = root / "styles" / f"{playbook}.yaml"
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        palette = (data.get("visual_language") or {}).get("color_palette") or {}
        out = dict(defaults)
        bg = palette.get("background")
        if isinstance(bg, str):
            out["background"] = bg
        text = palette.get("text")
        if isinstance(text, str):
            out["text"] = text
        primary = palette.get("primary")
        if isinstance(primary, list) and primary:
            out["primary"] = primary[0]
        elif isinstance(primary, str):
            out["primary"] = primary
        accent = palette.get("accent")
        if isinstance(accent, list) and accent:
            out["accent"] = accent[0]
        elif isinstance(accent, str):
            out["accent"] = accent
        return out
    except Exception:
        return defaults


class ThumbnailGen(BaseTool):
    name = "thumbnail_gen"
    version = "0.1.0"
    tier = ToolTier.GENERATE
    capability = "thumbnail_generation"
    provider = "openmontage"
    stability = ToolStability.EXPERIMENTAL
    execution_mode = ExecutionMode.SYNC
    determinism = Determinism.DETERMINISTIC
    runtime = ToolRuntime.LOCAL

    dependencies = ["python:PIL"]
    install_instructions = "Установите Pillow: pip install Pillow"
    agent_skills = ["visual-style"]

    capabilities = ["generate_thumbnail", "overlay_text"]
    supports = {
        "custom_size": False,
        "playbook_colors": True,
        "contrast_check": True,
        "offline": True,
    }
    best_for = ["миниатюры 1280x720 для YouTube/соцсетей из текста и цветов плейбука"]
    not_good_for = ["фотореалистичные миниатюры без фонового изображения"]

    input_schema = {
        "type": "object",
        "required": ["title"],
        "properties": {
            "title": {"type": "string", "description": "Заголовок миниатюры"},
            "subtitle": {"type": "string", "default": ""},
            "background_color": {"type": "string", "description": "Hex-цвет фона (иначе из плейбука)"},
            "text_color": {"type": "string", "description": "Hex-цвет текста (иначе авто по контрасту)"},
            "accent_color": {"type": "string", "description": "Hex-акцент (иначе из плейбука)"},
            "playbook": {"type": "string", "description": "Имя плейбука styles/<name>.yaml для цветов"},
            "background_image": {"type": "string", "description": "Путь к фоновому изображению (опционально)"},
            "layout": {
                "type": "string",
                "enum": ["left", "center", "band"],
                "default": "left",
                "description": "Раскладка текста",
            },
            "output_path": {"type": "string", "description": "Путь к PNG (по умолчанию thumbnail.png)"},
        },
    }

    output_schema = {
        "type": "object",
        "properties": {
            "output": {"type": "string"},
            "width": {"type": "integer"},
            "height": {"type": "integer"},
            "layout": {"type": "string"},
            "contrast_ratio": {"type": "number"},
            "text_color": {"type": "string"},
        },
    }

    resource_profile = ResourceProfile(
        cpu_cores=1, ram_mb=256, vram_mb=0, disk_mb=50, network_required=False
    )
    idempotency_key_fields = [
        "title", "subtitle", "background_color", "text_color",
        "accent_color", "playbook", "background_image", "layout",
    ]
    side_effects = ["writes PNG thumbnail to output_path"]
    user_visible_verification = ["Открыть миниатюру и проверить читаемость текста"]

    def execute(self, inputs: dict[str, Any]) -> ToolResult:
        start = time.time()
        try:
            result = self._render(inputs)
        except Exception as exc:  # noqa: BLE001
            return ToolResult(success=False, error=f"thumbnail generation failed: {exc}")
        result.duration_seconds = round(time.time() - start, 2)
        return result

    def _render(self, inputs: dict[str, Any]) -> ToolResult:
        from PIL import Image, ImageDraw

        title = str(inputs["title"])
        subtitle = str(inputs.get("subtitle", ""))
        layout = inputs.get("layout", "left")
        if layout not in ("left", "center", "band"):
            return ToolResult(success=False, error=f"неизвестная раскладка: {layout}")

        colors = _load_playbook_colors(inputs.get("playbook"))
        bg_color = inputs.get("background_color") or colors["background"]
        accent = inputs.get("accent_color") or colors["accent"]
        preferred_text = inputs.get("text_color") or colors["text"]

        # Фон: изображение (растянуто/кроп) или сплошной цвет.
        bg_image = inputs.get("background_image")
        if bg_image and Path(bg_image).is_file():
            img = Image.open(bg_image).convert("RGB")
            img = img.resize((WIDTH, HEIGHT), Image.LANCZOS)
            # Затемнение для читаемости.
            overlay = Image.new("RGB", (WIDTH, HEIGHT), _hex_to_rgb(bg_color))
            img = Image.blend(img, overlay, 0.55)
        else:
            img = Image.new("RGB", (WIDTH, HEIGHT), _hex_to_rgb(bg_color))

        draw = ImageDraw.Draw(img)

        # Акцентная полоса/плашка по раскладке.
        if layout == "left":
            draw.rectangle([0, 0, 18, HEIGHT], fill=_hex_to_rgb(accent))
        elif layout == "band":
            draw.rectangle([0, HEIGHT - 260, WIDTH, HEIGHT], fill=_hex_to_rgb(bg_color))

        text_color, ratio = _pick_text_color(bg_color, preferred_text)

        title_font = _resolve_font(None, 84)
        sub_font = _resolve_font(None, 40)

        if layout == "left":
            margin, max_w = 70, WIDTH - 140
            y = 120
            for line in _wrap_text(draw, title, title_font, max_w):
                draw.text((margin, y), line, font=title_font, fill=_hex_to_rgb(text_color))
                y += 100
            if subtitle:
                y += 10
                for line in _wrap_text(draw, subtitle, sub_font, max_w):
                    draw.text((margin, y), line, font=sub_font, fill=_hex_to_rgb(accent))
                    y += 52
        elif layout == "center":
            y = HEIGHT // 2 - 90
            for line in _wrap_text(draw, title, title_font, WIDTH - 160):
                w = draw.textlength(line, font=title_font)
                draw.text(((WIDTH - w) / 2, y), line, font=title_font, fill=_hex_to_rgb(text_color))
                y += 100
            if subtitle:
                y += 10
                for line in _wrap_text(draw, subtitle, sub_font, WIDTH - 160):
                    w = draw.textlength(line, font=sub_font)
                    draw.text(((WIDTH - w) / 2, y), line, font=sub_font, fill=_hex_to_rgb(accent))
                    y += 52
        else:  # band
            y = HEIGHT - 240
            for line in _wrap_text(draw, title, title_font, WIDTH - 140):
                draw.text((70, y), line, font=title_font, fill=_hex_to_rgb(text_color))
                y += 100
            if subtitle:
                for line in _wrap_text(draw, subtitle, sub_font, WIDTH - 140):
                    draw.text((70, y), line, font=sub_font, fill=_hex_to_rgb(accent))
                    y += 52

        output_path = Path(inputs.get("output_path", "thumbnail.png"))
        output_path.parent.mkdir(parents=True, exist_ok=True)
        img.save(output_path, format="PNG")

        return ToolResult(
            success=True,
            data={
                "output": str(output_path),
                "width": WIDTH,
                "height": HEIGHT,
                "format": "png",
                "layout": layout,
                "background_color": bg_color,
                "text_color": text_color,
                "accent_color": accent,
                "contrast_ratio": round(ratio, 2),
                "contrast_ok": ratio >= MIN_CONTRAST,
                "playbook": inputs.get("playbook") or "(defaults)",
            },
            artifacts=[str(output_path)],
        )
